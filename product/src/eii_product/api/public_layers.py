"""Fixed Public layer reads. Classes and hero eligibility come only from core."""

import hashlib
import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import Decimal
from functools import cached_property
from types import MappingProxyType
from typing import Any, Literal, cast

from pydantic import ValidationError

from eii_core.calc.facts import CalculationFact, NoData, SourceChain
from eii_core.calc.firms_per_tower import CLASS_KEYS
from eii_core.calc.layer_classes import (
    LayerClasses,
    equal_count_classes,
    positive_count,
)
from eii_core.calc.public_methods import (
    SQUARE_METRES_PER_SQUARE_FOOT,
    AnnualEnergy,
    metre_price_class_key,
    price_per_square_metre,
    reliability,
    zone_momentum,
)
from eii_core.calc.scan_places import latest_verification, place_is_shown
from eii_core.calc.source_geometry import validate_source_geometry
from eii_core.facts import Fact, fact_id, validate_chain
from eii_core.layer_text import _OPAQUE_PROBE as _OPAQUE_PROBE
from eii_core.layer_text import (
    _PUBLISHED_TEXT_WITHHELD_REASONS,
    FDI_FIELDS,
    _key_published_text_refusal,
    _published_text_quarantine,
    _published_text_reason,
)
from eii_core.reasons import closed_code, reason
from eii_product.api.results import wire_fact
from eii_product.store.protocol import Param, ReleaseStore
from eii_product.store.registry import PACKAGED, require_query
from eii_product.tools.make_area import PublicPoint
from eii_product.tools.public_context_tools import chain, read
from eii_product.tools.sector_facts import Context, Inputs
from eii_product.tools.withdrawn_places import WITHDRAWN_PLACES

MONTH_KEY = re.compile(r"[1-9][0-9]{3}-(0[1-9]|1[0-2])")

PUBLIC_LAYER_KEYS = (
    "public_places",
    "land_prices",
    "rail_plan",
    "health_centres",
    "zoning",
    "commercial_points",
    "address_points",
    "parcels",
    "landmarks",
    "fdi_projects",
    "property_prices",
    "construction_pipeline",
    "night_lights",
    "zone_electricity_growth",
    "company_points",
    "accidents",
)
# The same closed point/listing set the browser filters. Source-geography
# layers (including point-shaped rail features) never enter this snapshot.
PUBLIC_POINT_LAYER_KEYS = (
    "public_places",
    "commercial_points",
    "address_points",
    "landmarks",
    "fdi_projects",
)
# A null display context is unreviewed, not broken (decision 0223 item 1).
CONTEXT_UNPROVEN = "display_context_unproven"
_SNAPSHOT_LEAVES_OUT = _PUBLISHED_TEXT_WITHHELD_REASONS | {CONTEXT_UNPROVEN}
# Hex digits become letters so a refused key's token holds no digit run.
_OPAQUE_HEX = str.maketrans("0123456789", "ghijklmnop")
# Listed places left out while the source states no category (decision 0233).
LISTED_PLACES_LEFT_OUT = frozenset(
    {"minlhdmplplmdalglpnoekmldlbdimfalnekdljlegkfbckbgfjjoncnlkppnoof"}
)
# Each place directory of the layer: its table, its read and its key column.
PLACE_DIRECTORIES = (
    ("pub_place", "layer_public_places", "place_id"),
    ("pub_place_fsq", "layer_public_places_fsq", "fsq_place_id"),
)


def listed_place_key(place_id: str) -> str:
    """One-way key of a source place id; no name and no id is kept here."""
    return hashlib.sha256(place_id.encode()).hexdigest().translate(_OPAQUE_HEX)


def context_unproven(table: str, row: Mapping[str, Any]) -> bool:
    """The one rule of an unproven display context, for the map and each count.

    A ``pub_place`` row whose display context is null is unreviewed (decision
    0223 item 1), and so is the one listed place of ``pub_place_fsq`` without a
    category (decision 0233). A row without the column is not a null:
    place_is_shown refuses it. A row that was judged and left out is not
    unproven.
    """
    if table == "pub_place":
        return "display_context" in row and row["display_context"] is None
    return (
        table == "pub_place_fsq"
        and not row["category_ids"]
        and listed_place_key(row["fsq_place_id"]) in LISTED_PLACES_LEFT_OUT
    )


def count_unknown(table: str, rows: Iterable[Mapping[str, Any]]) -> bool:
    """Whether a count of these rows of one directory is unknown: one of them
    is withheld as unproven, so the number of the others would be too low."""
    return any(context_unproven(table, row) for row in rows)


def unproven_place_points(
    store: ReleaseStore,
) -> Mapping[str, tuple[PublicPoint, ...]]:
    """The published positions of the unproven rows of each place directory.

    The map shows none of them and the snapshot holds none of them, so a
    reader that counts what the map shows asks here whether one lies inside
    its reach. The serving process reads this once, as it reads the snapshot.
    """
    ctx = LayerRead(store, "public_places")
    return MappingProxyType(
        {
            table: tuple(
                (str(row[key]), Decimal(str(row["lat"])), Decimal(str(row["lon"])))
                for row in ctx.rows(table, query)
                if context_unproven(table, row)
            )
            for table, query, key in PLACE_DIRECTORIES
        }
    )


def public_point_snapshot(store: ReleaseStore) -> Mapping[str, tuple[PublicPoint, ...]]:
    """Use the serving release's fixed reads and exact emitted feature IDs.

    Called only after successful make_area validation/geometry. No request may
    supply these points, and a read refusal propagates through the result boundary.
    The rows that the layer withholds for their published text or for a null
    display context are left out, as the map leaves them out; any other withheld
    reason refuses the whole snapshot. The caller cannot change the result.
    """
    result: dict[str, tuple[PublicPoint, ...]] = {}
    for key in PUBLIC_POINT_LAYER_KEYS:
        body = read_layer(store, key)
        refused = [
            entry["reason_key"]
            for entry in body["payload"].get("withheld", [])
            if entry["reason_key"] not in _SNAPSHOT_LEAVES_OUT
        ]
        if refused:
            raise ValueError(closed_code(refused[0], "chain_refused"))
        features = body["payload"]["layers"][0]["features"]
        result[key] = tuple(
            (
                feature["feature_id"],
                Decimal(str(feature["position"][1])),
                Decimal(str(feature["position"][0])),
            )
            for feature in features
            if feature["geometry_kind"] == "point" and "position" in feature
        )
    return MappingProxyType(result)


TABLES = {
    "public_places": "pub_place",
    "land_prices": "pub_land_price",
    "rail_plan": "pub_rail_plan",
    "health_centres": "pub_health_centre",
    "zoning": "pub_zoning",
    "commercial_points": "pub_poi_comm",
    "address_points": "pub_address_point",
    "parcels": "pub_parcel",
    "landmarks": "gazetteer",
    "fdi_projects": "fdi_projects",
    "property_prices": "pub_property_sale",
    "construction_pipeline": "pub_building_permits",
    "night_lights": "pub_night_lights",
    "zone_electricity_growth": "pub_zone_utility",
    "company_points": "pub_register_company",
    "accidents": "pub_accident_zone",
}
# Closed family-parent policy. Each table keeps one independently removable line.
DISPLACED_CHILD_POLICY = (
    ("pub_night_lights", "ntl_blackmarble"),
    ("pub_place_fsq", "places_fsq"),
)
METRICS = {
    "public_places": "place_listing",
    "land_prices": "guide_price_class",
    "rail_plan": "rail_feature",
    "health_centres": "health_centre_name",
    "zoning": "permitted_use",
    "commercial_points": "poi_category",
    "address_points": "address_zone",
    "parcels": "parcel_area",
    "landmarks": "landmark_name",
    "fdi_projects": "fdi_company",
    "property_prices": "district_sale",
    "construction_pipeline": "building_permits",
    "night_lights": "radiance_class",
    "zone_electricity_growth": "electricity_growth_class",
    "company_points": "register_company_point",
    "accidents": "accident_count",
}

# The contract columns that travel as Fact chips rather than published words.
FDI_FACT_FIELDS = ("capex_value", "jobs", "announced", "lat", "lng")
FDI_CONTRACT_FIELDS = frozenset(FDI_FIELDS + FDI_FACT_FIELDS)


def _night_file_child(source_id: str, parent: str) -> bool:
    """True for family, slash, and one nonempty file segment."""
    prefix = parent + "/"
    if not source_id.startswith(prefix):
        return False
    tail = source_id[len(prefix) :]
    return tail != "" and "/" not in tail


def _policy_parent(table: str) -> str | None:
    """The registered family parent of a closed policy table, if any."""
    for actual, parent in DISPLACED_CHILD_POLICY:
        if actual == table:
            return parent
    return None


def own_month_sources(
    table: str, cited: Iterable[str], period: str, named: str | None = None
) -> list[str]:
    """The checked sources of one figure, without the files of other months.

    For the table of monthly files alone, and only after its whole chain is
    checked. The file of the figure's month is found among the cited keys,
    never built from the month; every other contributor stays, in its order,
    and so does a chain under the bare family word. A month with neither has
    no source, and neither has a row that names the file of another month.
    """
    keys = list(cited)
    parent = _policy_parent(table)
    if table != "pub_night_lights" or parent is None:
        return keys
    files = [key for key in keys if _night_file_child(key, parent)]
    own = [key for key in files if key.removeprefix(parent + "/") == period]
    kept = [key for key in keys if key in own or key not in files]
    if not own and parent not in keys:
        raise ValueError("source_missing")
    if named is not None and not (named in own or (named == parent and parent in keys)):
        raise ValueError("source_missing")
    return kept


def cited_family_parent(table: str, contributing: Iterable[str]) -> bool:
    """True when this table's registered family parent is among the contributors."""
    parent = _policy_parent(table)
    return parent is not None and parent in set(contributing)


def displaced_child(
    table: str, contributing: Iterable[str], held: Iterable[str]
) -> bool:
    """Refuse a credited family parent while this release holds its child key."""
    parent = _policy_parent(table)
    cited = set(contributing)
    if parent is None or parent not in cited:
        return False
    inventory = set(held)
    if table == "pub_night_lights":
        return any(_night_file_child(key, parent) for key in inventory)
    if table == "pub_place_fsq":
        return "places_fsq/copy" in inventory
    return False


def submitted_displaced_child(
    body: dict[str, Any],
    registry: Mapping[str, Mapping[str, object]],
    lines: Sequence[Mapping[str, object]],
) -> bool:
    """True when a submitted layer credit displaces a held child key."""
    held = set(registry)
    sources = body["payload"].get("sources") or []
    submitted = [item["sourceId"] for item in sources]
    tables_for: dict[str, set[str]] = {}
    by_ref: dict[str, list[Mapping[str, object]]] = {}
    for line in lines:
        by_ref.setdefault(str(line["lineage_id"]), []).append(line)
    for fact in body.get("facts") or []:
        held_lines = by_ref.get(fact["lineage_ref"], [])
        tables = {str(line["table_name"]) for line in held_lines}
        for line in held_lines:
            tables_for.setdefault(str(line["source_id"]), set()).update(tables)
    for layer in body["payload"]["layers"]:
        if layer["key"] == "night_lights" and displaced_child(
            "pub_night_lights", submitted, held
        ):
            return True
        if layer["key"] != "public_places":
            continue
        copy_ids = [item["sourceId"] for item in sources if "sourceRelease" in item]
        if displaced_child("pub_place_fsq", copy_ids, held):
            return True
        parent = _policy_parent("pub_place_fsq")
        if (
            parent is not None
            and parent in submitted
            and tables_for.get(parent, set()) != {"pub_place"}
        ):
            if displaced_child("pub_place_fsq", (parent,), held):
                return True
    return False


def fdi_field_problem(row: dict[str, Any]) -> str | None:
    """S3-T12: a row holds every contract column and no column the route leaves off."""
    keys = set(row) - {"source_id"}
    if FDI_CONTRACT_FIELDS - keys:
        return "fdi_field_dropped"
    if keys - FDI_CONTRACT_FIELDS:
        return "fdi_field_unexpected"
    return None


def segments(value: str, record: str) -> list[dict[str, str]]:
    # Published strings with digits are references, never silently stripped names.
    if any(c.isdecimal() for c in value):
        return [
            {
                "kind": "reference",
                "referenceKind": "published_text",
                "value": value,
                "recordId": record,
            }
        ]
    return [{"kind": "plain", "text": value}]


ARABIC_NAMED_LAYERS = frozenset({"health_centres", "rail_plan"})


def _arabic_name(row: Mapping[str, Any], record: str) -> list[dict[str, str]] | None:
    """The row's own Arabic name as segments, or None.

    None where the row publishes none, and where a name that holds a digit
    cannot travel as published text (DAT-155): the feature keeps its other name.
    """
    name = row.get("name_ar")
    if not isinstance(name, str) or not name.replace("\ufeff", "").strip():
        return None
    if any(c.isdigit() and not c.isdecimal() for c in name):
        return None
    try:
        if _key_published_text_refusal(name) is not None:
            return None
    except ValidationError:
        return None
    return segments(name, record)


def _opaque_identity(key: str) -> str:
    """Stable digit-free token; SHA-256 is not reversible to the key."""
    digest = hashlib.sha256(key.encode()).hexdigest().translate(_OPAQUE_HEX)
    return "opaque-" + digest


def _suffix_letters(index: int) -> str:
    """Digit-free suffix: a, b, … z, aa, ab, …"""
    letters = "abcdefghijklmnopqrstuvwxyz"
    width = len(letters)
    out = ""
    remaining = index
    while remaining + 1:
        out = letters[remaining % width] + out
        remaining = remaining // width - 1
    return out


def _free_token(token: str, occupied: set[str]) -> str:
    """Keep token, or the first digit-free suffixed form that is not occupied."""
    if token not in occupied:
        return token
    index = 0
    while True:
        candidate = token + "-" + _suffix_letters(index)
        if candidate not in occupied:
            return candidate
        index += 1


def _identity_map(keys: list[str]) -> dict[str, str]:
    """Bind each key once: accepted keys first, then generated tokens."""
    unique: list[str] = []
    seen: set[str] = set()
    for key in keys:
        if key not in seen:
            seen.add(key)
            unique.append(key)
    mapping: dict[str, str] = {}
    occupied: set[str] = set()
    for key in unique:
        if _key_published_text_refusal(key) is None:
            mapping[key] = key
            occupied.add(key)
    for key in sorted(item for item in unique if item not in mapping):
        token = _free_token(_opaque_identity(key), occupied)
        mapping[key] = token
        occupied.add(token)
    return mapping


def _fdi_place_keys(ctx: Any, rows: list[tuple[str, dict[str, Any]]]) -> list[str]:
    """Place keys, plus gazetteer keys that occupy a generated candidate."""
    keys = [
        str(row["place_key"]) for _, row in rows if row.get("place_key") is not None
    ]
    seen = set(keys)
    for key in list(keys):
        if _key_published_text_refusal(key) is None:
            continue
        token = _opaque_identity(key)
        candidate = token
        index = 0
        while True:
            hits = ctx.rows("gazetteer", "layer_fdi_gazetteer", place_key=candidate)
            if hits and candidate not in seen:
                keys.append(candidate)
                seen.add(candidate)
            if not hits and candidate not in seen:
                break
            candidate = token + "-" + _suffix_letters(index)
            index += 1
    return keys


def _union_place_keys(ctx: Any, rows: list[tuple[str, dict[str, Any]]]) -> list[str]:
    """Landmark keys, FDI place keys, and gazetteer occupants of candidates."""
    union_rows = list(rows)
    if ctx.key == "landmarks":
        union_rows.extend(
            ("fdi_projects", row)
            for row in ctx.rows("fdi_projects", "layer_fdi_projects")
        )
    return _fdi_place_keys(ctx, union_rows)


def announced_kind(value: str) -> str:
    """Copy the source precision; do not invent a missing month or day."""
    patterns = (
        ("calendar_year", r"[1-9][0-9]{3}"),
        ("calendar_month", r"[1-9][0-9]{3}-(?:0[1-9]|1[0-2])"),
        (
            "calendar_date",
            r"[1-9][0-9]{3}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])",
        ),
    )
    for kind, pattern in patterns:
        if re.fullmatch(pattern, value):
            return kind
    raise ValueError("announced_invalid")


def source_geometry(value: str, *, rail_plan: bool = False) -> dict[str, Any]:
    """Decode without dropping, reordering or simplifying source vertices."""
    import shapely

    shape = shapely.from_wkb(bytes.fromhex(value))
    interface = shape.__geo_interface__

    def lists(item: Any) -> Any:
        return (
            [lists(child) for child in item]
            if isinstance(item, (tuple, list))
            else item
        )

    geometry = {
        "type": interface["type"],
        "coordinates": lists(interface["coordinates"]),
    }
    if rail_plan and geometry["type"] == "MultiLineString" and geometry["coordinates"]:
        for path in geometry["coordinates"]:
            validate_source_geometry({"type": "LineString", "coordinates": path})
        return geometry
    return validate_source_geometry(geometry)


def polygon_fields(value: str) -> dict[str, Any]:
    geometry = source_geometry(value)
    # Keep the existing simple-ring wire shape byte-identical. The closed
    # geometry member represents holes and every part when a ring cannot.
    if geometry["type"] == "Polygon":
        ring, *holes = geometry["coordinates"]
        if not holes:
            return {"ring": ring}
    if geometry["type"] not in ("Polygon", "MultiPolygon"):
        raise ValueError("source_geometry_invalid")
    return {"geometry": geometry}


class NightLayerBody(dict[str, Any]):
    """Outgoing keys only; the complete first credit read stays in the process."""

    def __init__(
        self, body: dict[str, Any], whole_sources: list[dict[str, Any]]
    ) -> None:
        super().__init__(body)
        self.whole_sources = whole_sources


class LayerRead:
    def __init__(self, store: ReleaseStore, key: str):
        self.store = store
        self.key = key
        self.withheld: list[dict[str, str]] = []
        self.facts: dict[str, Fact] = {}
        self.sources: dict[str, dict[str, Any]] = {}
        self.whole_sources: dict[str, dict[str, Any]] = {}
        self._chains: dict[
            str,
            tuple[SourceChain, list[dict[str, Any]], list[dict[str, Any]]] | ValueError,
        ] = {}

    def table_chain(
        self, table: str
    ) -> tuple[SourceChain, list[dict[str, Any]], list[dict[str, Any]]] | ValueError:
        """The first chain read of this table in this request, success or refusal."""
        held = self._chains.get(table)
        if held is None:
            try:
                held = chain(self.store, table)
            except ValueError as error:
                held = error
            self._chains[table] = held
        return held

    @cached_property
    def declared(self) -> set[str]:
        """Read the sealed table list on first use, after construction."""
        return {
            row["table_name"] for row in read(self.store, "public_release_manifest")
        }

    @cached_property
    def held_source_ids(self) -> set[str]:
        """Loaded registry keys for this request; a failed read stays closed."""
        return {row["source_id"] for row in read(self.store, "layer_source_ids")}

    def rows(self, table: str, query: str, **params: Param) -> list[dict[str, Any]]:
        """A sealed omission has no table to query; present reads still fail closed."""
        if table not in self.declared:
            return []
        return read(self.store, query, **params)

    def checked(
        self, table: str, source_id: str | None
    ) -> tuple[SourceChain, list[dict[str, Any]]] | str:
        """The table's complete chain, holding the named source; else its reason."""
        held = self.table_chain(table)
        if isinstance(held, ValueError):
            return reason(held)
        source, lines, sources = held
        broken = validate_chain(source.lineage_ref, lines, sources, require_credit=True)
        if broken is not None:
            return closed_code(broken, "chain_refused")
        if source_id is not None and source_id not in {
            line["source_id"] for line in lines if line["table_name"] == table
        }:
            return "source_missing"
        cited = tuple(item["source_id"] for item in sources)
        if table == "pub_property_resi" and set(cited) != {
            "prop_resi_units/weekly-residential-units-sales-bulletin"
        }:
            return "source_missing"
        inventory = self.held_source_ids if cited_family_parent(table, cited) else ()
        if displaced_child(table, cited, inventory):
            return "chain_refused"
        return source, sources

    def verified(
        self, table: str, source_id: str | None
    ) -> tuple[SourceChain, list[dict[str, Any]]] | None:
        """The table's complete chain, holding the named source; else None."""
        checked = self.checked(table, source_id)
        return None if isinstance(checked, str) else checked

    def fact(
        self,
        table: str,
        metric: str,
        value: Any,
        unit: str,
        period: str,
        code: str,
        qualifiers: Mapping[str, str] | None = None,
        caveats: tuple[str, ...] = (),
        source_id: str | None = None,
        evidence_status: str = "observed",
        labels: tuple[str, str] = ("Published layer value", "قيمة الطبقة المنشورة"),
    ) -> Fact | None:
        checked = self.checked(table, source_id)
        if isinstance(checked, str):
            self.withheld.append({"reason_key": checked})
            return None
        source, sources = checked
        try:
            kept = own_month_sources(
                table, [item["source_id"] for item in sources], period, source_id
            )
        except ValueError as error:
            self.withheld.append({"reason_key": reason(error)})
            return None
        geography = {"kind": "public", "public_code": code}
        identifier = fact_id(
            release_id=self.store.release_id,
            metric_key=metric,
            geography=geography,
            period=period,
            qualifiers=qualifiers or {},
        )
        fact = Fact.model_validate(
            dict(
                fact_id=identifier,
                value=value,
                unit=unit,
                period=period,
                geography=geography,
                provenance="public",
                input_classes=["public"],
                evidence_status=evidence_status,
                reliability=reliability(None),
                coverage_keys=[],
                caveat_keys=list(caveats),
                label_en=labels[0],
                label_ar=labels[1],
                lineage_ref=source.lineage_ref,
                release_id=self.store.release_id,
            )
        )
        self.facts[fact.fact_id] = fact
        if table == "pub_night_lights":
            self.credit(sources, into=self.whole_sources)
        self.credit([item for item in sources if item["source_id"] in kept])
        return fact

    def credit(
        self,
        sources: list[dict[str, Any]],
        *,
        into: dict[str, dict[str, Any]] | None = None,
    ) -> None:
        """Include the registry credit for a checked value or geometry."""
        target = self.sources if into is None else into
        for src in sources:
            target.setdefault(
                src["source_id"],
                {
                    "sourceId": src["source_id"],
                    "attribution": segments(src["title"], src["source_id"]),
                    "publisher": segments(src["publisher"], src["source_id"]),
                    "datasetOrPage": src["title"],
                    "licenceOrTerms": src["licence"],
                    "licenceBasis": src["licence_basis"],
                    "termsWords": src["terms_words"],
                    "termsReadOn": src["terms_read_on"],
                    "retrievalDate": str(src["retrieved_on"]),
                },
            )

    def feature(
        self, identifier: str, fact: Fact, metric: str, **fields: Any
    ) -> dict[str, Any]:
        return dict(
            feature_id=identifier,
            metric_key=metric,
            provenance="public",
            fact_id=fact.fact_id,
            subject="statistic",
            geometry_kind="fill",
            **fields,
        )

    def response(self, features: list[dict[str, Any]], **fields: Any) -> dict[str, Any]:
        """One layer. A ``source_id`` field names the source of the drawn rows."""
        if self.key in {"night_lights", "land_prices", "zone_electricity_growth"}:
            if any(feature.get("class_id") not in CLASS_KEYS for feature in features):
                raise ValueError("class_missing")
            for group in fields.get("class_breaks", []):
                if set(group) != {"group_key", "breaks"} or any(
                    set(band) != {"class_id", "fact_id"} for band in group["breaks"]
                ):
                    raise ValueError("class_break_invalid")
        named = fields.pop("source_id", None)
        layer = dict(
            key=self.key,
            visible=True,
            source_chain_fact_id=next(iter(self.facts), ""),
            source_id=next(iter(self.sources), "") if named is None else named,
            features=features,
            **fields,
        )
        payload: dict[str, Any] = {
            "layers": [layer],
            "sources": list(self.sources.values()),
            "gazetteer_points": [],
        }
        if self.withheld:
            payload["withheld"] = self.withheld
        return {
            "status": "ok" if features else "NO_DATA",
            "facts": [wire_fact(f) for f in self.facts.values()],
            "coverage_report": {"counts": {}},
            "payload": payload,
        }


def class_group(
    features: list[dict[str, Any]],
    facts: Mapping[str, Fact],
    group: str | None,
    scales: dict[str, LayerClasses] | None = None,
) -> dict[str, Any]:
    # Compare published amounts, never the rounded labels on the boundaries.
    pairs = []
    for feature in features:
        source = feature.get("published_price_fact_id", feature["fact_id"])
        value = cast(Decimal | int, facts[source].value)
        if feature.get("price_basis") == "per_m2":
            value = metre_price_class_key(value)
        pairs.append((feature["feature_id"], value))
    classes = equal_count_classes(pairs)
    if scales is not None and group is not None:
        scales[group] = classes
    by = {f["feature_id"]: f for f in features}
    for f in features:
        f["class_id"] = classes.classes[f["feature_id"]]
    return {
        "group_key": group,
        "breaks": [
            {"class_id": b.class_key, "fact_id": by[b.boundary_key]["fact_id"]}
            for b in classes.breaks
        ],
    }


def read_layer(
    store: ReleaseStore,
    key: str,
    month_key: str | None = None,
    *,
    area: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    ctx = LayerRead(store, key)
    if key == "construction_pipeline":
        from eii_product.api.construction_pipeline import permit_layer

        return permit_layer(ctx, month_key, area)
    if key == "company_points":
        return seal_company_points(company_points(ctx), store)
    if key == "zone_electricity_growth":
        return hero(ctx)
    if key == "land_prices":
        return land(ctx)
    if key == "property_prices":
        return property_sales(ctx)
    if key == "accidents":
        return accidents(ctx)
    if key == "night_lights":
        months = ctx.rows("pub_night_lights", "layer_night_lights_months")
        if month_key is None:
            # Queries return key order; the latest published string is the declared default.
            month_key = months[-1]["period"] if months else None
        rows = (
            ctx.rows("pub_night_lights", "layer_night_lights", month_key=month_key)
            if month_key
            else []
        )
        features = []
        # The key names the file drawn; the credits hold that file of the month.
        named: str | None = None
        from h3 import get_resolution, int_to_str

        for row in rows:
            if row["radiance"] is None:
                continue
            f = ctx.fact(
                "pub_night_lights",
                "radiance_class",
                row["radiance"],
                "radiance_nw_cm2_sr",
                row["period"],
                "cell:" + str(row["cell"]),
                caveats=("night_lights_not_activity",),
                source_id=row["source_id"],
            )
            if f:
                feature = ctx.feature(
                    "night:" + str(row["cell"]),
                    f,
                    "radiance_class",
                    cell=int_to_str(row["cell"]),
                    resolution=get_resolution(int_to_str(row["cell"])),
                )
                feature["geometry_kind"] = "hex"
                features.append(feature)
                named = named or row["source_id"]
        body = ctx.response(
            features,
            source_id=named,
            **(
                {"class_breaks": [class_group(features, ctx.facts, None)]}
                if features
                else {}
            ),
        )
        if features:
            body["payload"]["night"] = {
                "month": month_key,
                "direction": "higher",
                "class_id": features[0]["class_id"],
                "unit": "radiance_nw_cm2_sr",
                "caveat_key": "night_lights_not_activity",
            }
        return NightLayerBody(body, list(ctx.whole_sources.values()))
    return ordinary(ctx)


def property_sales(ctx: LayerRead) -> dict[str, Any]:
    table = TABLES[ctx.key]
    rows = ctx.rows(table, "layer_property_prices")
    districts = {
        r["district_key"]: r for r in ctx.rows("district", "layer_district_geometry")
    }
    disputed = {
        r["district_key"]
        for r in ctx.rows("pub_land_price", "layer_land_prices")
        if r["outline_relation"] == "disjoint"
    }
    for key in sorted(disputed.intersection(districts)):
        del districts[key]
        ctx.withheld.append({"reason_key": "district_outlines_disagree"})
    rows.sort(key=lambda r: (r["property_type"], -int(r["period"]), r["district_key"]))
    features = _sale_features(ctx, districts, table, rows)
    features.extend(residential_unit_sales(ctx, districts))
    return ctx.response(features)


def residential_unit_sales(
    ctx: LayerRead, districts: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    table = "pub_property_resi"
    rows = ctx.rows(table, "layer_property_resi")
    rows.sort(
        key=lambda r: (
            r["unit_type"],
            -int(r["period"].replace("-", "")),
            r["district_key"],
        )
    )
    return _sale_features(ctx, districts, table, rows)


def _sale_features(
    ctx: LayerRead,
    districts: dict[str, dict[str, Any]],
    table: str,
    rows: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    monthly = table == "pub_property_resi"
    features = []
    for row in rows:
        value = row["median_price" if monthly else "median_price_per_m2"]
        if value is None:
            continue
        use = row["unit_type" if monthly else "property_type"]
        qualifiers = {"use_category": use, "source_table": table}
        unit = "qar_per_m2"
        if monthly:
            basis = row["price_basis"]
            if basis == "per_unit":
                unit = "qar"
            elif basis != "per_m2":
                ctx.withheld.append({"reason_key": "price_basis_unknown"})
                continue
            qualifiers["price_basis"] = basis
        deals = row["deal_count"]
        if not positive_count(deals):
            ctx.withheld.append({"reason_key": "sale_count_missing"})
            continue
        key = row["district_key"]
        district = districts.get(key)
        if district is None or not district["geometry"]:
            continue
        period = row["period"]
        code = "district:" + key
        source_id = row["source_key" if monthly else "source_id"]
        price = ctx.fact(
            table,
            "district_sale",
            value,
            unit,
            period,
            code,
            qualifiers,
            source_id=source_id,
            labels=("Median sale price", "وسيط سعر البيع"),
        )
        if price is None:
            continue
        count = ctx.fact(
            table,
            "district_sale_count",
            deals,
            "count",
            period,
            code,
            qualifiers,
            source_id=source_id,
            labels=("Deal count", "عدد الصفقات"),
        )
        if count is None:
            del ctx.facts[price.fact_id]
            continue
        identifier = ":".join((table, use, key, period))
        features.append(
            ctx.feature(
                identifier,
                price,
                "district_sale",
                deal_count_fact_id=count.fact_id,
                class_group=use,
                series="residential_unit_sales" if monthly else "property_sales",
                **{"month" if monthly else "year": period},
                source_id=source_id,
                name_segments=segments(district["name_en"], identifier),
                **polygon_fields(district["geometry"]),
            )
        )
    return features


# Each end has its own identity even when the rounded metre prices coincide.
GUIDE_BOUNDS = (
    (
        "low_fact_id",
        "guide_price_low",
        "published_low_fact_id",
        "guide_price_low_published",
    ),
    (
        "high_fact_id",
        "guide_price_high",
        "published_high_fact_id",
        "guide_price_high_published",
    ),
)


def _guide_price(
    ctx: LayerRead,
    row: Mapping[str, Any],
    price: Decimal | int,
    metric: str,
    published_metric: str,
    labels: tuple[str, str],
) -> tuple[Fact, Fact | None] | None:
    """One QAR/m² fact, with its published QAR/ft² companion only on conversion."""
    basis = row["price_basis"]
    code = "district:" + row["district_key"]
    qualifiers = {"use_category": row["use_category"], "price_basis": basis}
    main = ctx.fact(
        "pub_land_price",
        metric,
        price_per_square_metre(Decimal(price), basis),
        "qar_per_m2",
        row["period"],
        code,
        qualifiers,
        caveats=("calculated",) if basis == "per_ft2" else (),
        source_id=row["source_id"],
        labels=labels,
    )
    if main is None:
        return None
    if basis == "per_m2":
        return main, None
    published = ctx.fact(
        "pub_land_price",
        published_metric,
        price,
        "qar_per_ft2",
        row["period"],
        code,
        qualifiers,
        source_id=row["source_id"],
    )
    if published is None:
        del ctx.facts[main.fact_id]
        return None
    return main, published


def guide_range(ctx: LayerRead, row: Mapping[str, Any]) -> dict[str, str] | None:
    """Bind one verified range atomically, without creating a class or a feature."""
    ids: dict[str, str] = {}
    labels = (
        ("Lower guide price", "الحدّ الأدنى للسعر الاسترشادي"),
        ("Upper guide price", "الحدّ الأعلى للسعر الاسترشادي"),
    )
    for (slot, metric, original, published_metric), label in zip(
        GUIDE_BOUNDS, labels, strict=True
    ):
        pair = _guide_price(ctx, row, row[metric], metric, published_metric, label)
        if pair is None:
            for identifier in ids.values():
                del ctx.facts[identifier]
            return None
        main, published = pair
        ids[slot] = main.fact_id
        if published:
            ids[original] = published.fact_id
    if row["price_basis"] == "per_ft2":
        ids["price_divisor"] = str(SQUARE_METRES_PER_SQUARE_FOOT)
    return {"price_basis": row["price_basis"], **ids}


def _guide_state(
    ctx: LayerRead, row: Mapping[str, Any], scale: LayerClasses | None
) -> dict[str, str]:
    use = row["use_category"]
    if row["guide_price"] is None and row["price_basis"] in ("per_ft2", "per_m2"):
        bounds = guide_range(ctx, row)
        if bounds:
            for end in ("low", "high"):
                value = row["guide_price_" + end]
                if row["price_basis"] == "per_m2":
                    value = metre_price_class_key(value)
                bounds[end + "_position"] = (
                    scale.position(value) if scale else "unscaled"
                )
            return {"use_category": use, "reason_key": "range_published", **bounds}
    return {"use_category": use, "reason_key": "price_withheld"}


def _missing_outline(
    rows: Mapping[str, dict[str, Any]], uses: Sequence[str]
) -> dict[str, Any]:
    """Place uses without a row once, preferring the first range in use order."""
    for use in uses:
        if use in rows and rows[use]["guide_price"] is None:
            return rows[use]
    return next(iter(rows.values()))


def _guide_groups(
    ctx: LayerRead,
    features: list[dict[str, Any]],
    rows: Mapping[str, dict[str, dict[str, Any]]],
    priced: Mapping[str, set[str]],
) -> tuple[list[str], list[dict[str, Any]], dict[tuple[str, str], dict[str, str]]]:
    """Keep the exact scales of the single prices to locate each verified limit."""
    uses = sorted({f["class_group"] for f in features})
    scales: dict[str, LayerClasses] = {}
    groups = [
        class_group(
            [f for f in features if f["class_group"] == use], ctx.facts, use, scales
        )
        for use in uses
    ]
    states = {
        (key, use): _guide_state(ctx, row, scales.get(use))
        for key, district_rows in rows.items()
        for use, row in district_rows.items()
        if use not in priced[key]
    }
    # Append verified range-only uses so existing groups and outline IDs stay stable.
    unscaled = sorted(
        {
            use
            for (_, use), state in states.items()
            if use not in scales and state["reason_key"] == "range_published"
        }
    )
    if unscaled:
        ctx.withheld.append({"reason_key": "no_class_for_use"})
    uses.extend(unscaled)
    groups.extend({"group_key": use, "breaks": []} for use in unscaled)
    return uses, groups, states


def land(ctx: LayerRead) -> dict[str, Any]:
    geometry = {
        r["district_key"]: r
        for r in ctx.rows("district", "layer_district_geometry")
        if r["geometry"]
    }
    outlines: dict[str, dict[str, Any]] = {}

    def fields(row: Mapping[str, Any]) -> dict[str, Any]:
        shape = row["geometry"]
        if shape not in outlines:
            outlines[shape] = polygon_fields(shape)
        return outlines[shape]

    def names(
        district: Mapping[str, Any], record: str
    ) -> dict[str, list[dict[str, str]]]:
        result = {"name_segments": segments(district["name_en"], record)}
        arabic = _arabic_name(district, record)
        # An Arabic name that holds a digit travels whole, as a reference of the
        # same record; `_arabic_name` leaves out what the rule does not admit.
        if arabic is not None:
            result["name_ar"] = arabic
        return result

    priced: dict[str, set[str]] = {}
    rows: dict[str, dict[str, dict[str, Any]]] = {}
    features = []
    for row in ctx.rows("pub_land_price", "layer_land_prices"):
        key, use = row["district_key"], row["use_category"]
        district = geometry.get(key)
        if district is None:
            continue
        rows.setdefault(key, {})[use] = row
        priced.setdefault(key, set())
        if row["price_basis"] not in ("per_ft2", "per_m2"):
            ctx.withheld.append({"reason_key": "price_basis_unknown"})
            continue
        if row["guide_price"] is None:
            continue
        pair = _guide_price(
            ctx,
            row,
            row["guide_price"],
            "guide_price_class",
            "guide_price_published",
            ("Guide price", "سعر استرشادي"),
        )
        if pair is None:
            continue
        main, published = pair
        identifier = "land:" + use + ":" + key.removeprefix("INVENTED-district-")
        companion = {}
        if published:
            companion = {
                "published_price_fact_id": published.fact_id,
                "price_divisor": str(SQUARE_METRES_PER_SQUARE_FOOT),
            }
        features.append(
            ctx.feature(
                identifier,
                main,
                "guide_price_class",
                class_group=use,
                price_basis=row["price_basis"],
                **companion,
                **fields(row),
                **names(district, identifier),
            )
        )
        priced[key].add(use)
    uses, groups, states = _guide_groups(ctx, features, rows, priced)
    if not uses:
        return ctx.response(features)
    missing = []
    for key, district in geometry.items():
        if key not in rows or len(priced[key]) == len(uses):
            continue
        code = "district:" + key
        fallback = _missing_outline(rows[key], uses)
        by_outline: dict[str, list[str]] = {}
        for use in uses:
            if use not in priced[key]:
                row = rows[key].get(use, fallback)
                by_outline.setdefault(row["geometry"], []).append(use)
        for group in by_outline.values():
            missing.append(
                dict(
                    feature_id=code + ":" + group[0],
                    district_code=code,
                    **names(district, code),
                    **fields(rows[key].get(group[0], fallback)),
                    reason_key="no_single_price_here",
                    available_uses=sorted(priced[key]),
                    use_states=[
                        states.get(
                            (key, use),
                            {
                                "use_category": use,
                                "reason_key": "no_price_for_this_use",
                            },
                        )
                        for use in group
                    ],
                )
            )
    answer = ctx.response(features, class_breaks=groups, not_ranked=missing)
    # A verified pair is drawable even when the entire guide lacks single prices.
    answer["status"] = "ok"
    return answer


# S3-T12 / decision 0047: recorded accidents on the source's own zones. The
# closed NO_DATA reasons of the absence matrix (document 03, accident read).
ACCIDENT_REASONS = (
    "accident_source_missing",
    "accident_measure_unconfirmed",
    "accident_geography_missing",
)
ACCIDENT_LABELS = ("accident_count_context",)
_ACCIDENT_COVERAGE = ("counted", "measure_unconfirmed", "geography_missing")
_ACCIDENT_FEATURE_KEYS = frozenset(
    {
        "caveat_keys",
        "evidence_status",
        "fact_id",
        "feature_id",
        "geography_code",
        "geometry",
        "geometry_kind",
        "label_key",
        "metric_key",
        "name_segments",
        "provenance",
        "ring",
        "source_id",
        "source_zone",
        "source_zone_fact_id",
        "subject",
        "year",
    }
)


def accident_no_data(
    ctx: LayerRead, reason: str, counts: Mapping[str, int]
) -> dict[str, Any]:
    """The one closed Public-layer NO_DATA envelope: no fact, no feature."""
    if reason not in ACCIDENT_REASONS:
        raise ValueError("accident_reason_unknown")
    ctx.facts.clear()
    body = ctx.response([])
    body["reason"] = reason
    body["coverage_report"] = {"counts": dict(counts)}
    return body


def accident_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Refuse a corrupt table; return the rows of the latest source year."""
    if not rows:
        raise ValueError("accident_table_empty")
    keys: set[tuple[str, str]] = set()
    for row in rows:
        state, count = row["coverage_key"], row["accident_count"]
        if state not in _ACCIDENT_COVERAGE:
            raise ValueError("accident_coverage_invalid")
        if (state == "counted") != (count is not None) or (
            state != "measure_unconfirmed"
            and (state == "counted") != (row["zone_code"] is not None)
        ):
            raise ValueError("accident_coverage_invalid")
        # Text shape, not a numeric compare: route modules compare no number.
        if count is not None and (
            type(count) is not int or re.fullmatch(r"0|[1-9][0-9]*", str(count)) is None
        ):
            raise ValueError("accident_count_invalid")
        if re.fullmatch(r"[1-9][0-9]{3}", str(row["period"])) is None:
            raise ValueError("accident_period_invalid")
        if re.fullmatch(r"0|[1-9][0-9]*", str(row["source_zone"])) is None:
            raise ValueError("accident_zone_invalid")
        key = (row["source_zone"], row["period"])
        if key in keys:
            raise ValueError("accident_row_duplicate")
        keys.add(key)
    unconfirmed = {row["coverage_key"] == "measure_unconfirmed" for row in rows}
    if unconfirmed not in ({True}, {False}):
        raise ValueError("accident_coverage_invalid")
    # Queries return period order; the latest published year is the default.
    latest = [row for row in rows if row["period"] == rows[-1]["period"]]
    codes = [row["zone_code"] for row in latest if row["zone_code"] is not None]
    if len(codes) != len(set(codes)):
        raise ValueError("accident_geography_allocation")
    return latest


def seal_accident_feature(feature: Mapping[str, Any]) -> None:
    """Refuse a key the accident feature does not declare."""
    if set(feature) - _ACCIDENT_FEATURE_KEYS:
        raise ValueError("fields_refused")


def accidents(ctx: LayerRead) -> dict[str, Any]:
    tables = ctx.declared
    if "pub_accident_zone" not in tables:
        # Sealed absence: the release holds no table, so none is queried.
        return accident_no_data(ctx, "accident_source_missing", {})
    rows = ctx.rows("pub_accident_zone", "layer_accidents")
    latest = accident_rows(rows)
    # A present table's chain holds every row's source before any absence.
    for source_id in sorted({row["source_id"] for row in rows}):
        if ctx.verified("pub_accident_zone", source_id) is None:
            raise ValueError("accident_lineage_broken")
    if latest[0]["coverage_key"] == "measure_unconfirmed":
        return accident_no_data(
            ctx, "accident_measure_unconfirmed", {"measure_unconfirmed": len(latest)}
        )
    zones = {r["zone_code"]: r for r in ctx.rows("zone", "layer_zone_geometry")}
    features = []
    for row in latest:
        zone = zones.get(row["zone_code"])
        if zone is None:
            continue
        code = "zone:" + row["zone_code"]
        fact = ctx.fact(
            "pub_accident_zone",
            "accident_count",
            row["accident_count"],
            "count",
            row["period"],
            code,
            caveats=("accidents_recorded_not_risk",),
            source_id=row["source_id"],
            evidence_status="inferred",
            labels=("Recorded accidents", "الحوادث المسجلة"),
        )
        # The zone reference is a fact of the same release row as the count.
        zone_fact = ctx.fact(
            "pub_accident_zone",
            "accident_source_zone",
            row["source_zone"],
            "published_text",
            row["period"],
            code,
            source_id=row["source_id"],
        )
        if fact is None or zone_fact is None:
            raise ValueError("accident_lineage_broken")
        feature = ctx.feature(
            "accidents:" + row["source_zone"] + ":" + row["period"],
            fact,
            "accident_count",
            source_id=row["source_id"],
            geography_code=code,
            source_zone=row["source_zone"],
            source_zone_fact_id=zone_fact.fact_id,
            year=row["period"],
            label_key=ACCIDENT_LABELS[0],
            evidence_status="inferred",
            caveat_keys=["accidents_recorded_not_risk"],
            **polygon_fields(zone["geometry"]),
            name_segments=segments(zone["name_en"], code),
        )
        feature["geometry_kind"] = "outline"
        seal_accident_feature(feature)
        features.append(feature)
    counts = {
        "counted": len(features),
        "geography_missing": len(latest) - len(features),
    }
    if not features:
        return accident_no_data(ctx, "accident_geography_missing", counts)
    body = ctx.response(features)
    body["coverage_report"] = {"counts": counts}
    return body


UtilityRows = tuple[list[dict[str, Any]], list[dict[str, Any]]]


def zone_utility_rows(store: Any) -> UtilityRows:
    """The electricity rows of the two C9 years, and their national totals."""
    rows = read(store, "sector_facts_utility", periods=["2021", "2025"])
    totals = read(store, "sector_facts_utility_national", periods=["2021", "2025"])
    return rows, totals


def zone_momentum_result(
    store: Any, held: UtilityRows | None = None
) -> tuple[dict[str, Any], Context]:
    """The C9 result of the published utility series, shared by the hero and the pin.

    The pin has looked at the rows before it asks; the hero reads them here.
    """
    calc_ctx = Context(
        store,
        Inputs(activity="INVENTED", topic="zone_momentum", geography="national"),
    )
    rows, totals = zone_utility_rows(store) if held is None else held

    def energy(row: Mapping[str, Any], national: bool = False) -> AnnualEnergy:
        code = "national" if national else "zone:" + row["zone_code"]
        reading = calc_ctx.measure(row, "pub_zone_utility", "value", "kwh", code)
        return AnnualEnergy(
            code,
            {"2021": 2021, "2025": 2025}[row["period"]],
            reading.value,
            national or row["completeness"] == "complete",
            reading,
        )

    national = {r["period"]: energy(r, True) for r in totals}
    result = cast(
        dict[str, Any],
        zone_momentum([energy(r) for r in rows], national["2021"], national["2025"]),
    )
    return result, calc_ctx


def hero(ctx: LayerRead) -> dict[str, Any]:
    if "pub_zone_utility" not in ctx.declared:
        return ctx.response([])
    result, calc_ctx = zone_momentum_result(ctx.store)
    features = []
    not_ranked = []
    for zone in ctx.rows("zone", "layer_zone_geometry"):
        key = "zone:" + zone["zone_code"]
        values = result["zones"].get(key)
        ratio = values.get("ranked_ratio") if isinstance(values, dict) else None
        geometry = polygon_fields(zone["geometry"])
        name = segments(zone["name_en"], key)
        if isinstance(values, dict) and values["ranked_unrounded"] is True:
            built = calc_ctx.calculated(
                cast(CalculationFact, ratio),
                qualifiers={"utility": "electricity"},
                caveats=("activity_proxy_not_population",),
            )
            if built:
                # Register its verified chain and preserve the calculator's fact unchanged.
                registered = ctx.fact(
                    "pub_zone_utility",
                    "ranked_ratio",
                    built.value,
                    built.unit,
                    built.period,
                    key,
                    {"utility": "electricity"},
                )
                if registered:
                    ctx.facts.pop(registered.fact_id)
                ctx.facts[built.fact_id] = built
                features.append(
                    ctx.feature(
                        key,
                        built,
                        "electricity_growth_class",
                        **geometry,
                        name_segments=name,
                    )
                )
        else:
            reason = (
                "below_ranking_floor"
                if isinstance(ratio, CalculationFact)
                else (
                    "missing_input"
                    if values is None
                    else getattr(values, "reason", "no_denominator")
                )
            )
            not_ranked.append(
                dict(feature_id=key, **geometry, reason_key=reason, name_segments=name)
            )
    return ctx.response(
        features,
        not_ranked=not_ranked,
        **(
            {"class_breaks": [class_group(features, ctx.facts, None)]}
            if features
            else {}
        ),
    )


def _fdi_dashboard_url(ctx: LayerRead) -> str:
    """The FDI source URL from this request's held chain."""
    held = ctx.table_chain("fdi_projects")
    if isinstance(held, ValueError):
        raise held
    return held[0].url


def _showcase_checks(
    ctx: LayerRead, rows: list[tuple[str, dict[str, Any]]]
) -> dict[str, dict[str, Any] | None]:
    """Only showcase IDs need status. The fixed read also accepts an empty batch."""
    grouped: dict[str, list[dict[str, Any]]] = {
        row["place_id"]: []
        for _, row in rows
        if row.get("display_context") == "showcase"
    }
    for check in ctx.rows(
        "pub_place_verification", "scan_places_verification", places=list(grouped)
    ):
        grouped[check["place_id"]].append(check)
    return {key: latest_verification(history) for key, history in grouped.items()}


def ordinary_fact(
    ctx: LayerRead,
    table: str,
    row: dict[str, Any],
    identifier: str,
    check: dict[str, Any] | None = None,
) -> Fact | None:
    """One shown-row decision and name fact for the layer and place cards."""
    key = ctx.key
    if context_unproven(table, row):
        ctx.withheld.append({"reason_key": CONTEXT_UNPROVEN})
        return None
    if table == "pub_place":
        status = None
        if check is not None:
            verified = ctx.checked("pub_place_verification", check["source_id"] or "")
            if isinstance(verified, str):
                ctx.withheld.append({"reason_key": verified})
                return None
            status = check["status"]
        try:
            if not place_is_shown(
                row.get("display_context"),
                confidence=row["confidence"],
                status=status,
            ):
                return None
        except ValueError as error:
            ctx.withheld.append({"reason_key": reason(error, "release_point_refused")})
            return None
    period = row.get("period") or "published"
    value = row.get("name") or row.get("name_en") or row.get("company") or identifier
    unit = "published_text"
    if key == "parcels":
        value, unit = row["area_m2"], "square_metre"
    if value is None:
        return None
    if unit == "published_text" and not any(c.isdecimal() for c in str(value)):
        held = ctx.table_chain(table)
        if isinstance(held, ValueError):
            raise held
        source, _, _ = held
        value, unit = source.retrieved, "calendar_date"
    try:
        fact = ctx.fact(
            table,
            METRICS[key],
            value,
            unit,
            period,
            (
                "place:"
                if key
                in {
                    "public_places",
                    "commercial_points",
                    "landmarks",
                    "health_centres",
                }
                else "feature:"
            )
            + identifier,
            source_id=row["source_id"],
        )
    except ValidationError as error:
        code = _published_text_reason(error)
        field_key = (
            table + ".name"
            if table in {"pub_place", "pub_place_fsq"}
            else "gazetteer_landmark.name_en"
            if key == "landmarks" and row.get("kind") == "landmark"
            else None
        )
        if (
            unit == "published_text"
            and code not in _PUBLISHED_TEXT_WITHHELD_REASONS
            and field_key is not None
            and _published_text_quarantine(field_key, str(value))
        ):
            return None
        if unit != "published_text" or code not in _PUBLISHED_TEXT_WITHHELD_REASONS:
            raise
        ctx.withheld.append({"reason_key": code})
        return None
    if fact is None:
        return None
    return fact


def ordinary(ctx: LayerRead) -> dict[str, Any]:
    key = ctx.key
    table = TABLES[key]
    rows = [
        (table, r)
        for r in ctx.rows(table, "layer_" + key)
        if key != "landmarks" or r["place_key"] not in WITHDRAWN_PLACES
    ]
    checks: dict[str, dict[str, Any] | None] = {}
    if key == "public_places":
        checks = _showcase_checks(ctx, rows)
        rows.extend(
            ("pub_place_fsq", r)
            for r in ctx.rows("pub_place_fsq", "layer_public_places_fsq")
        )
    features = []
    gazetteer_points: list[str] = []
    filter_options: dict[str, list[dict[str, Any]]] = {
        name: [] for name in ("sector", "source_country", "period", "stated_location")
    }
    identities: dict[str, str] = {}
    place_identities: dict[str, str] = {}
    if key == "fdi_projects":
        identities = _identity_map([str(row["project_key"]) for _, row in rows])
        place_identities = _identity_map(_union_place_keys(ctx, rows))
    elif key == "landmarks":
        identities = _identity_map(_union_place_keys(ctx, rows))
    for table, row in rows:
        identifier = (
            row["project_key"]
            if key == "fdi_projects"
            else str(
                next(
                    row[k]
                    for k in (
                        "place_id",
                        "fsq_place_id",
                        "feature_key",
                        "place_key",
                        "project_key",
                        "district_key",
                    )
                    if k in row
                )
            )
        )
        raw_identifier = identifier
        if key == "fdi_projects" or (key == "landmarks" and "place_key" in row):
            identifier = identities[str(identifier)]
        fact = ordinary_fact(
            ctx, table, row, identifier, checks.get(row.get("place_id", ""))
        )
        if fact is None:
            continue
        if key == "landmarks" and identifier != raw_identifier:
            refusal = _key_published_text_refusal(str(raw_identifier))
            if refusal is not None:
                ctx.withheld.append({"reason_key": refusal})
        feature = ctx.feature(
            identifier if key == "fdi_projects" else key + ":" + identifier,
            fact,
            METRICS[key],
            source_id=row["source_id"],
            name_segments=segments(
                str(
                    row.get("name")
                    or row.get("name_en")
                    or row.get("company")
                    or identifier
                ),
                identifier,
            ),
        )
        if key in ARABIC_NAMED_LAYERS:
            arabic = _arabic_name(row, identifier)
            if arabic is not None:
                feature["name_ar"] = arabic
        if key == "fdi_projects":
            fdi_fields(
                ctx, row, feature, gazetteer_points, filter_options, place_identities
            )
            features.append(feature)
            continue
        if table == "pub_place_fsq":
            release = row["source_release"]
            source_entry = ctx.sources[row["source_id"]]
            previous = source_entry.get("sourceRelease")
            # The response holds only validated dates. Validate a changed value
            # before reporting a conflict, just as for the first row.
            conflict = previous is not None and previous["value"] != release
            if previous is None or conflict:
                Fact.model_validate(
                    {**fact.model_dump(), "unit": "calendar_date", "value": release}
                )
            if conflict:
                raise ValueError("source_release_conflict")
            source_entry["sourceRelease"] = {
                "referenceKind": "calendar_date",
                "value": release,
                "recordId": row["source_id"] + "-release",
            }
        if "geometry" in row:
            geometry = source_geometry(row["geometry"], rail_plan=key == "rail_plan")
            if geometry["type"] == "MultiLineString":
                for index, path in enumerate(geometry["coordinates"]):
                    part = {**feature, "geometry_kind": "line", "path": path}
                    if index:
                        part["feature_id"] += f":part-{index + 1}"
                    features.append(part)
                continue
            if geometry["type"] == "Point":
                feature.update(
                    geometry_kind="point",
                    subject="place",
                    position=geometry["coordinates"],
                )
            elif geometry["type"] == "LineString":
                feature.update(geometry_kind="line", path=geometry["coordinates"])
            else:
                feature.update(
                    geometry_kind="outline", **polygon_fields(row["geometry"])
                )
        else:
            feature.update(
                geometry_kind="point",
                subject="place",
                position=[
                    float(row["lon"]),
                    float(row["lat"]),
                ],
            )
        if key == "rail_plan" and feature["geometry_kind"] == "point":
            feature["status_key"] = "planned"
        if key == "zoning":
            feature["words"] = {"permitted_use": row["permitted_uses"]}
        if key == "address_points":
            feature["address"] = {
                k: row[k + "_number"] for k in ("zone", "street", "building")
            }
        features.append(feature)
    body = ctx.response(features)
    if key == "fdi_projects" and ctx.sources:
        body["payload"]["gazetteer_points"] = gazetteer_points
        body["payload"]["filter_options"] = filter_options
        src = next(iter(ctx.sources.values()))
        body["payload"]["credits"] = {
            "publisher": src["publisher"],
            "gatherer": src["attribution"],
            "read_on": src["retrievalDate"],
            "dashboard_url": _fdi_dashboard_url(ctx),
        }
    return body


def fdi_fields(
    ctx: LayerRead,
    row: dict[str, Any],
    feature: dict[str, Any],
    gazetteer_points: list[str],
    filter_options: dict[str, list[dict[str, Any]]],
    place_identities: dict[str, str],
) -> None:
    """Copy the closed published columns. Never infer a field or a location."""
    problem = fdi_field_problem(row)
    if problem:
        raise ValueError(problem)
    identifier = str(feature["feature_id"])
    year = row["announced"][:4] if row["announced"] else str(row["project_year"] or "")
    raw_place_key = row["place_key"]
    feature.update(
        subject="fdi_project",
        geometry_kind="point",
        year=year,
        place_key=(
            None if raw_place_key is None else place_identities[str(raw_place_key)]
        ),
        caveat_keys=["fdi_estimates"],
    )

    def fact(field: str, value: Any, unit: str, metric: str = "fdi_field") -> Fact:
        built = ctx.fact(
            "fdi_projects",
            metric,
            value,
            unit,
            year or "undated",
            "feature:" + identifier,
            {"field": field},
            caveats=("fdi_estimates",) if metric in {"fdi_capex", "fdi_jobs"} else (),
            source_id=row["source_id"],
        )
        if built is None:
            raise ValueError("fdi_field_unbound")
        return built

    def text_field(field: str, value: str) -> list[dict[str, str]]:
        parts = segments(value, identifier)
        if parts[0]["kind"] == "reference":
            try:
                parts[0]["recordId"] = fact(field, value, "published_text").fact_id
            except ValidationError as error:
                code = _published_text_reason(error)
                if code not in _PUBLISHED_TEXT_WITHHELD_REASONS:
                    if field == "description" and _published_text_quarantine(
                        "fdi_projects.description", value
                    ):
                        return []
                    raise
                ctx.withheld.append({"reason_key": code})
                return []
        return parts

    feature["field_segments"] = {
        field: parts
        for field in FDI_FIELDS
        if row[field] is not None and (parts := text_field(field, str(row[field])))
    }
    feature["words"] = {
        field: parts[0]["text"]
        for field, parts in feature["field_segments"].items()
        if parts[0]["kind"] == "plain"
    }
    if row["announced"] is not None:
        kind = announced_kind(row["announced"])
        announced = fact("announced", row["announced"], kind)
        feature["announced"] = dict(
            referenceKind=kind, value=row["announced"], recordId=announced.fact_id
        )
    for field, slot, metric, unit in (
        ("capex_value", "capex_fact_id", "fdi_capex", "usd_million"),
        ("jobs", "jobs_fact_id", "fdi_jobs", "announced_jobs"),
        ("lng", "lon_fact_id", "fdi_location", "decimal_degree"),
        ("lat", "lat_fact_id", "fdi_location", "decimal_degree"),
    ):
        if row[field] is not None:
            if field == "capex_value" and (
                row["capex_unit"],
                row["capex_currency"],
            ) != ("Mn USD", "USD"):
                raise ValueError("fdi_capex_unit_invalid")
            feature[slot] = fact(field, row[field], unit, metric).fact_id
    supported = (
        ctx.rows("gazetteer", "layer_fdi_gazetteer", place_key=raw_place_key)
        if raw_place_key and raw_place_key not in WITHDRAWN_PLACES
        else []
    )
    if supported:
        point = supported[0]
        emitted_place = place_identities[str(point["place_key"])]
        if emitted_place not in gazetteer_points:
            gazetteer_points.append(emitted_place)
        feature["position"] = [float(point["lon"]), float(point["lat"])]
    if row["lng"] is not None and row["lat"] is not None:
        feature["position"] = [float(row["lng"]), float(row["lat"])]
    feature["filter"] = {}
    for key, field, value in (
        ("sector", "sector", row["sector"]),
        ("source_country", "source_country", row["source_country"]),
        ("period", "project_year", year or None),
        ("stated_location", "location_text", row["location_text"]),
    ):
        if value is None:
            continue
        if (
            field in FDI_FIELDS
            and row[field] is not None
            and field not in feature["field_segments"]
        ):
            continue
        value = str(value)
        if not any(option["key"] == value for option in filter_options[key]):
            label = text_field("filter_" + field, value)
            if not label:
                continue
            filter_options[key].append(dict(key=value, label=label))
        feature["filter"][key] = value


# S3-T12 box 12: the commerce register's establishment points. A point is the
# centre of the company's registered base cell and carries no origin meaning
# (decision 0035 item 1). The card holds the register's published fields that
# the release contract carries (docs/03 section 7.3), person names excluded.
# Both name columns describe the company. Person and owner names stay
# excluded even if a future query contract adds such a column (BRF-63).
COMPANY_PERSON_NAMES = (
    "person_name",
    "person_name_ar",
    "person_name_en",
    "owner_name",
    "owner_name_ar",
    "owner_name_en",
)
REGISTER_COMPANY_CARD_FIELDS = tuple(
    column.name
    for column in require_query(PACKAGED, PACKAGED.lookup("layer_company_points"))
    .tables[0]
    .columns
)
# The application serves public_only releases only (release.py `Summary`), and
# `register_company_list` is Protected: the count is absent, never a zero.
COMPANY_ABSENT_REASON = "protected_not_in_public_release"
COMPANY_CARD_KEYS = frozenset({"feature_id", "row_id", "fields", "employee_count"})
# The card is closed at every nesting level: a field, a segment and the count
# each hold exactly these keys, and every leaf is a string.
COMPANY_FIELD_KEYS = frozenset({"key", "segments"})
COMPANY_SEGMENT_KEYS = {
    "plain": frozenset({"kind", "text"}),
    "reference": frozenset({"kind", "referenceKind", "value", "recordId"}),
}
COMPANY_FEATURE_KEYS = frozenset(
    {
        "feature_id",
        "metric_key",
        "provenance",
        "fact_id",
        "subject",
        "geometry_kind",
        "source_id",
        "position",
    }
)


class CompanyPointRefusal(ValueError):
    """A labour, residence, Simulated or Synthetic detail on a register company."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def _company_token(registration: str) -> str:
    """Keep the register key off the point and out of fact identities."""
    import hashlib

    return hashlib.sha256(registration.encode()).hexdigest()[:16]


def _company_field(
    ctx: LayerRead, point: Fact, key: str, value: object
) -> dict[str, Any]:
    """A digit-bearing lexeme inherits its point's verified Public chain."""
    text = str(value)
    parts = segments(text, point.fact_id)
    if parts[0]["kind"] == "reference":
        geography = {
            "kind": "public",
            "public_code": point.geography["public_code"] + ":" + key,
        }
        identifier = fact_id(
            release_id=point.release_id,
            metric_key=METRICS["company_points"],
            geography=geography,
            period=point.period,
            qualifiers={},
        )
        try:
            ctx.facts[identifier] = Fact.model_validate(
                {
                    **point.model_dump(),
                    "fact_id": identifier,
                    "geography": geography,
                    "unit": "published_text",
                    "value": text,
                }
            )
        except ValueError:
            # Never expose a rejected lexeme in a validation diagnostic.
            raise CompanyPointRefusal("card_reference_unbound") from None
        parts[0]["recordId"] = identifier
    return {"key": key, "segments": parts}


def company_points(ctx: LayerRead) -> dict[str, Any]:
    from h3 import cell_to_latlng, int_to_str

    features: list[dict[str, Any]] = []
    cards: list[dict[str, Any]] = []
    declared = ctx.declared
    try:
        if "pub_register_company" not in declared:
            # Sealed absence: the release declares no table, so none is queried.
            raise ValueError("missing_input")
        source, _, _ = chain(ctx.store, "pub_register_company")
    except ValueError as error:
        ctx.withheld.append({"reason_key": reason(error)})
        # A broken source chain draws no point (rule 7).
        rows: list[dict[str, Any]] = []
    else:
        rows = ctx.rows("pub_register_company", "layer_company_points")
    for row in rows:
        if row["registered_cell"] is None:
            continue
        token = _company_token(str(row["registration_number"]))
        fact = ctx.fact(
            "pub_register_company",
            "register_company_point",
            source.retrieved,
            "calendar_date",
            "published",
            "feature:company-" + token,
            source_id=row["source_id"],
        )
        if fact is None:
            continue
        lat, lon = cell_to_latlng(int_to_str(int(row["registered_cell"])))
        identifier = "company_points:" + token
        feature = ctx.feature(
            identifier,
            fact,
            "register_company_point",
            source_id=row["source_id"],
        )
        feature.update(geometry_kind="point", subject="business", position=[lon, lat])
        features.append(feature)
        cards.append(
            {
                "feature_id": identifier,
                "row_id": "company-" + token,
                # Contract order, omitting nulls without inventing a value.
                "fields": [
                    _company_field(ctx, fact, name, row[name])
                    for name in REGISTER_COMPANY_CARD_FIELDS
                    if row[name] is not None
                ],
                "employee_count": {
                    "state": "absent",
                    "reason_key": COMPANY_ABSENT_REASON,
                },
            }
        )
    body = ctx.response(features)
    body["payload"]["company_cards"] = cards
    return body


def seal_company_points(body: dict[str, Any], store: ReleaseStore) -> dict[str, Any]:
    """Refuse the response if any point, label or card holds anything else.

    Only Public facts of `pub_register_company` may bind a point; a wage, a
    wage bill or any other labour or residence detail, a Simulated figure and a
    Synthetic figure (the permitted `employee_count` is absent in public_only)
    each refuse the whole response (FE-103, FE-115, DAT-140). A card is closed
    at every nesting level, and a point's fact and a card reference each bind a
    carried fact of the `company_points` entry's own table and metric (`TABLES`,
    `METRICS`).
    """
    for fact in body["facts"]:
        if fact["provenance"] != "public" or fact["input_classes"] != ["public"]:
            raise CompanyPointRefusal("not_public")
    facts = {fact["fact_id"]: fact for fact in body["facts"]}
    try:
        lineage: str | None = chain(store, TABLES["company_points"])[0].lineage_ref
    except ValueError:
        # A broken source chain binds no point and no reference (rule 7).
        lineage = None
    for layer in body["payload"]["layers"]:
        for feature in layer["features"]:
            if set(feature) - COMPANY_FEATURE_KEYS:
                raise CompanyPointRefusal("detail_on_point")
            position = feature["position"]
            if (
                not all(
                    isinstance(value, str)
                    for key, value in feature.items()
                    if key != "position"
                )
                or not isinstance(position, list)
                or not all(type(value) is float for value in position)
            ):
                raise CompanyPointRefusal("detail_on_point")
            try:
                _lon, _lat = position
            except (ValueError, TypeError) as exc:
                raise CompanyPointRefusal(reason(exc, "detail_on_point")) from None
            if (
                feature["provenance"] != "public"
                or feature["metric_key"] != "register_company_point"
                or feature["subject"] != "business"
                or feature["geometry_kind"] != "point"
            ):
                raise CompanyPointRefusal("not_public")
    # Check the point binding before its derived field facts. If the root
    # chain disappears, the point itself is unbound.
    field_facts: list[dict[str, Any]] = []
    for card in body["payload"]["company_cards"]:
        if not isinstance(card, dict) or set(card) != COMPANY_CARD_KEYS:
            raise CompanyPointRefusal("detail_on_card")
        if not isinstance(card["feature_id"], str) or not isinstance(
            card["row_id"], str
        ):
            raise CompanyPointRefusal("detail_on_card")
        if not isinstance(card["fields"], list):
            raise CompanyPointRefusal("detail_on_card")
        for field in card["fields"]:
            _seal_company_field(
                field, card, facts, lineage, store.release_id, field_facts
            )
        if card["employee_count"] != {
            "state": "absent",
            "reason_key": COMPANY_ABSENT_REASON,
        }:
            raise CompanyPointRefusal("employee_count_not_released")
    # No point without its fact (rules 7 and 19): the fact a point names is
    # carried here and is the entry's own, as for a card reference.
    for layer in body["payload"]["layers"]:
        for feature in layer["features"]:
            if not _company_entry_fact(
                facts.get(feature.get("fact_id")), lineage, store.release_id
            ):
                raise CompanyPointRefusal("point_fact_unbound")
    for bound in field_facts:
        if not _company_entry_fact(bound, lineage, store.release_id):
            raise CompanyPointRefusal("card_reference_unbound")
    return body


def _seal_company_field(
    field: Any,
    card: Mapping[str, Any],
    facts: Mapping[str, Any],
    lineage: str | None,
    release_id: str,
    field_facts: list[dict[str, Any]],
) -> None:
    """One card field: exactly its keys, typed segments, no unbound numeral."""
    if not isinstance(field, dict) or set(field) != COMPANY_FIELD_KEYS:
        raise CompanyPointRefusal("detail_on_card")
    key = field["key"]
    if key in COMPANY_PERSON_NAMES or key not in REGISTER_COMPANY_CARD_FIELDS:
        raise CompanyPointRefusal("detail_on_card")
    parts = field["segments"]
    if not isinstance(parts, list) or not parts:
        raise CompanyPointRefusal("detail_on_card")
    for part in parts:
        if not isinstance(part, dict) or not all(
            isinstance(value, str) for value in part.values()
        ):
            raise CompanyPointRefusal("detail_on_card")
        keys = COMPANY_SEGMENT_KEYS.get(part.get("kind", ""))
        if keys is None or frozenset(part) != keys:
            raise CompanyPointRefusal("detail_on_card")
        if part["kind"] == "plain":
            if any(c.isdigit() for c in part["text"]):
                raise CompanyPointRefusal("numeral_in_plain_segment")
            continue
        # No number without its fact (rules 7 and 23): a reference names a
        # fact this response carries, of the same unit and the same value.
        bound = facts.get(part["recordId"])
        if (
            bound is None
            or bound["unit"] != part["referenceKind"]
            or bound["value"] != part["value"]
        ):
            raise CompanyPointRefusal("card_reference_unbound")
        if bound["unit"] == "published_text":
            if bound["geography"] != {
                "kind": "public",
                "public_code": f"feature:{card['row_id']}:{key}",
            }:
                raise CompanyPointRefusal("card_reference_unbound")
            field_facts.append(bound)
        elif not _company_entry_fact(bound, lineage, release_id):
            raise CompanyPointRefusal("card_reference_unbound")
    if key == "registration_number":
        number = "".join(
            part["text"] if part["kind"] == "plain" else part["value"] for part in parts
        )
        if card["feature_id"] != "company_points:" + _company_token(number):
            raise CompanyPointRefusal("card_reference_unbound")


def _company_entry_fact(bound: Any, lineage: str | None, release_id: str) -> bool:
    """Whether a carried fact is of the `company_points` entry's table and metric.

    The wire fact names no table and no metric. Its table is the one its
    lineage belongs to, and its identifier holds its metric key (DAT-93): both
    are the entry's own (`TABLES`, `METRICS`). A point and a card reference
    are held to this one test.
    """
    if bound is None or lineage is None or bound["lineage_ref"] != lineage:
        return False
    return bool(
        bound["fact_id"]
        == fact_id(
            release_id=release_id,
            metric_key=METRICS["company_points"],
            geography=bound["geography"],
            period=bound["period"],
            qualifiers={},
        )
    )


# S3-T09 box 2 step 1. The stored FC identity is the assembled registry key.
# Nothing here is mounted on a served response.
FC_COMPANY_TABLE = "pub_register_company"
FC_COMPANY_QUERY = "layer_fc_company_fields"
FC_NAME_METRIC = "register_company_name"
FC_NAME_PERIOD = "published"
FC_NAME_COLUMNS = {"en": "name_en", "ar": "name_ar"}
FC_NAME_LABELS = ("Register company name", "اسم الشركة في السجل")
FC_SELECTED_NAME_ABSENT = "selected_name_absent"


@dataclass(frozen=True)
class FcCompanyField:
    """One FC company field: a bound name, a label, or a closed absence."""

    kind: Literal["fact", "label", "unavailable", "no_data", "refused"]
    reason_key: str | None
    registration_number: str
    source_id: str | None
    column: str | None
    lang: str
    text: str | None
    fact: Fact | None


def _fc_field(
    kind: Literal["fact", "label", "unavailable", "no_data", "refused"],
    registration_number: str,
    language: str,
    *,
    reason_key: str | None = None,
    source_id: str | None = None,
    column: str | None = None,
    text: str | None = None,
    fact: Fact | None = None,
) -> FcCompanyField:
    return FcCompanyField(
        kind,
        reason_key,
        registration_number,
        source_id,
        column,
        language,
        text,
        fact,
    )


def _fc_activity(registration_number: str, language: str) -> FcCompanyField:
    """Decision 0033 item 5: the FC register publishes no activity.

    That sentence explains the absence. The reason is the admitted
    ``missing_input``, so an unknown reason raises from ``NoData``.
    """
    absence = NoData("missing_input")
    return _fc_field(
        "no_data",
        registration_number,
        language,
        reason_key=absence.reason,
    )


def _fc_text_has_digit(text: str) -> bool:
    """True for the digit domain ``Fact.contract`` checks with ``str.isdigit``."""
    return any(character.isdigit() for character in text)


def _one_contract_reason(args: tuple[object, ...]) -> str | None:
    """The contract message when it is the only argument, with no numeric compare."""
    message: str | None = None
    for arg in args:
        if message is not None or type(arg) is not str:
            return None
        message = arg
    return message


def _fc_contract_reason(error: ValueError) -> str:
    """``Fact.contract``'s own reason, including a code the closed set omits."""
    errors = getattr(error, "errors", None)
    if not callable(errors):
        return reason(error)
    for detail in errors():
        ctx = detail.get("ctx") if isinstance(detail, dict) else None
        nested = ctx.get("error") if isinstance(ctx, dict) else None
        if isinstance(nested, ValueError):
            message = _one_contract_reason(nested.args)
            if message is not None:
                return message
    return reason(error)


def _fc_code(source_id: str, registration_number: str) -> str:
    return "feature:" + source_id + ":" + registration_number


def _fc_digit_name(
    ctx: LayerRead,
    registration_number: str,
    language: str,
    source_id: str,
    column: str,
    text: str,
) -> FcCompanyField:
    """One digit-bearing name through ``LayerRead.fact`` and ``Fact.contract``."""
    try:
        fact = ctx.fact(
            FC_COMPANY_TABLE,
            FC_NAME_METRIC,
            text,
            "published_text",
            FC_NAME_PERIOD,
            _fc_code(source_id, registration_number),
            {"field": column, "language": language},
            source_id=source_id,
            labels=FC_NAME_LABELS,
        )
    except ValueError as error:
        return _fc_field(
            "refused",
            registration_number,
            language,
            reason_key=_fc_contract_reason(error),
            source_id=source_id,
            column=column,
        )
    if fact is None:
        reason_key = ctx.withheld[-1]["reason_key"] if ctx.withheld else "missing_input"
        return _fc_field(
            "refused",
            registration_number,
            language,
            reason_key=reason_key,
            source_id=source_id,
            column=column,
        )
    return _fc_field(
        "fact",
        registration_number,
        language,
        source_id=source_id,
        column=column,
        text=text,
        fact=fact,
    )


def read_fc_company_field(
    ctx: LayerRead,
    registration_number: str,
    language: str,
    slot: str,
) -> FcCompanyField:
    """One FC company and one language: a name fact, a label, or a closed absence.

    Activity is the admitted no-data reason ``missing_input``. A blank
    selected-language name does not fall back to the other column. A
    digit-bearing name that ``Fact.contract`` refuses is that refusal, never a
    label. The caller does not mount this result.
    """
    if slot == "activity":
        return _fc_activity(registration_number, language)
    if slot != "name":
        return _fc_field(
            "refused", registration_number, language, reason_key="field_refused"
        )
    if language not in FC_NAME_COLUMNS:
        return _fc_field(
            "refused", registration_number, language, reason_key="language_refused"
        )
    rows = ctx.rows(FC_COMPANY_TABLE, FC_COMPANY_QUERY)
    matched = [row for row in rows if row["registration_number"] == registration_number]
    if not matched:
        return _fc_field(
            "refused", registration_number, language, reason_key="company_absent"
        )
    if matched[1:]:
        return _fc_field(
            "refused", registration_number, language, reason_key="company_ambiguous"
        )
    row = matched[0]
    source_id = row["source_id"]
    column = FC_NAME_COLUMNS[language]
    text = row[column]
    if not isinstance(text, str) or text.strip() == "":
        return _fc_field(
            "unavailable",
            registration_number,
            language,
            reason_key=FC_SELECTED_NAME_ABSENT,
            source_id=source_id,
            column=column,
        )
    checked = ctx.checked(FC_COMPANY_TABLE, source_id)
    if isinstance(checked, str):
        return _fc_field(
            "refused",
            registration_number,
            language,
            reason_key=checked,
            source_id=source_id,
            column=column,
        )
    if _fc_text_has_digit(text):
        return _fc_digit_name(
            ctx, registration_number, language, source_id, column, text
        )
    return _fc_field(
        "label",
        registration_number,
        language,
        source_id=source_id,
        column=column,
        text=text,
    )
