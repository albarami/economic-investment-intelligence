"""Unfiltered SYN-20 names handed to the existing world label door.

No acquisition, file reader or name check lives here: the one check is
`publicdata/name_inventory.py`, and this module only hands it the names. The
busyness table holds only place keys: its contribution must carry the resolved
public venue names, not its keys. The two register-file contributions precede
stock projection; the separately verified financial-centre page contribution
remains a distinct required source.
"""

from __future__ import annotations

import csv
import io
from collections.abc import Callable, Iterable, Mapping, Sequence
from functools import wraps
from types import MappingProxyType

from eii_custodian.publicdata.name_inventory import Contribution
from eii_custodian.publicdata.places_fsq.assemble import BuiltPlaces
from eii_custodian.worldgen.sealed import refuse, sha256

# source id -> (contract table, all of its name-bearing columns).
# SYN-20 also requires handed, finished contributions below this mapping.
TABLE_NAME_COLUMNS: Mapping[str, tuple[str, tuple[str, ...]]] = MappingProxyType(
    {
        "biz_register": ("pub_register_company", ("name_en", "name_ar")),
        "fc_register_file": ("pub_register_company", ("name_en", "name_ar")),
        "zone": ("zone", ("name_en", "name_ar")),
        "district": ("district", ("name_en", "name_ar")),
        "municipality": ("municipality", ("name_en", "name_ar")),
        "gazetteer": ("gazetteer", ("name_en", "name_ar", "aliases")),
        "pub_place": ("pub_place", ("name", "name_ar")),
        "pub_place_fsq": ("pub_place_fsq", ("name", "name_ar")),
        "pub_rail_plan": ("pub_rail_plan", ("name_en", "name_ar")),
        "pub_health_centre": ("pub_health_centre", ("name_en", "name_ar")),
        "pub_poi_comm": ("pub_poi_comm", ("name", "name_ar")),
        # A title is not itself a name, but can contain a real place or body.
        # SYN-20 covers every held name; whole-word containment finds it in text.
        "pub_tender": (
            "pub_tender",
            ("buying_entity", "buying_entity_ar", "title", "title_ar"),
        ),
        "pub_venue_visits": ("pub_venue_visits", ("name_en", "name_ar")),
        "fdi_projects": ("fdi_projects", ("company", "parent_company_name")),
        "pub_dated_event": ("pub_dated_event", ("title", "location")),
        "pub_baci_country": ("pub_baci_country", ("source_name",)),
        "pub_gravity_country": ("pub_gravity_country", ("source_name",)),
        "pub_atlas_cpy_country": ("pub_atlas_cpy_country", ("source_name",)),
        "pub_atlas_cppy_country": ("pub_atlas_cppy_country", ("source_name",)),
        "venue_crosswalk": ("venue_crosswalk", ("published_name",)),
    }
)
REQUIRED_NAME_SOURCES = frozenset(TABLE_NAME_COLUMNS) | frozenset(
    {"fc_register", "company_web", "pub_venue_busyness"}
)
_NAMES_FROM: Mapping[str, Mapping[str, object]] = MappingProxyType(
    {
        source: MappingProxyType({"table": table, "columns": columns})
        for source, (table, columns) in TABLE_NAME_COLUMNS.items()
    }
    | {
        "pub_venue_busyness": MappingProxyType(
            {"table": "pub_place", "columns": ("name", "name_ar"), "key": "place_id"}
        )
    }
)


def _screened[**P, T](function: Callable[P, T]) -> Callable[P, T]:
    """Finish unwinding input errors before raising the sole closed refusal."""

    @wraps(function)
    def checked(*args: P.args, **kwargs: P.kwargs) -> T:
        try:
            return function(*args, **kwargs)
        except (ValueError, KeyError, csv.Error):
            pass
        refuse("WORLD_NAME_INVENTORY")

    return checked


def _rows(rows: Iterable[Mapping[str, object]]) -> Iterable[Mapping[str, object]]:
    if not isinstance(rows, Iterable) or isinstance(rows, (str, bytes, Mapping)):
        raise ValueError
    for row in rows:
        if not isinstance(row, Mapping):
            raise ValueError
        yield row


def _place_key(row: Mapping[str, object]) -> str:
    key = row["place_id"]
    if type(key) is not str or not key.strip():
        raise ValueError
    return key


@_screened
def table_names(
    source_id: str,
    rows: Iterable[Mapping[str, object]],
    lineage: Mapping[str, object],
) -> Contribution:
    """Collect every supplied row, retaining spelling, whitespace and repeats."""
    if type(source_id) is not str or not isinstance(lineage, Mapping):
        raise ValueError
    _, columns = TABLE_NAME_COLUMNS[source_id]
    names: list[str] = []
    empty_names = 0  # count of empty/null name slots, not discarded rows
    for row in _rows(rows):
        for column in columns:
            value = row[column]
            if value is not None and type(value) is not str:
                raise ValueError
            # Gazetteer aliases are separate names in a semicolon-delimited
            # contract column; keep each alias's own spelling and whitespace.
            values = (
                value.split(";")
                if column == "aliases" and value is not None
                else (value,)
            )
            for name in values:
                if name is None or not name.strip():
                    empty_names += 1
                else:
                    names.append(name)
    return Contribution(
        source_id,
        tuple(names),
        {
            "input": lineage,
            "empty_names": empty_names,
            "names_from": _NAMES_FROM[source_id],
        },
    )


@_screened
def busyness_names(
    busyness_rows: Iterable[Mapping[str, object]],
    place_rows: Iterable[Mapping[str, object]],
    lineage: Mapping[str, object],
) -> Contribution:
    """Resolve each venue once, in first-hour order, without filtering names."""
    if not isinstance(lineage, Mapping):
        raise ValueError
    places: dict[str, Mapping[str, object]] = {}
    for row in _rows(place_rows):
        key = _place_key(row)
        if key in places:
            raise ValueError
        places[key] = row
    names: list[str] = []
    empty_names = 0  # count of empty name slots, once per distinct venue
    _, columns = TABLE_NAME_COLUMNS["pub_place"]
    seen: set[str] = set()
    for row in _rows(busyness_rows):
        key = _place_key(row)
        if key in seen:
            continue
        place = places[key]
        result = table_names("pub_place", [place], {})
        if not result.names or key in result.names:
            raise ValueError
        names.extend(result.names)
        empty_names += len(columns) - len(result.names)
        seen.add(key)
    return Contribution(
        "pub_venue_busyness",
        tuple(names),
        {
            "input": lineage,
            "empty_names": empty_names,
            "names_from": _NAMES_FROM["pub_venue_busyness"],
        },
    )


@_screened
def places_names(built: BuiltPlaces) -> Contribution:
    """Read all table rows, including closed, duplicate and unmapped places."""
    if type(built) is not BuiltPlaces:
        raise ValueError
    source = "pub_place_fsq"
    _, columns = TABLE_NAME_COLUMNS[source]
    return table_names(
        source,
        ({column: getattr(row, column) for column in columns} for row in built.rows),
        {"method": built.method, "release": built.release},
    )


@_screened
def register_names(body: bytes, source_id: str, expected_sha256: str) -> Contribution:
    """Verify handed register bytes before decoding; read before stock filters."""
    if not isinstance(body, bytes) or type(source_id) is not str:
        raise ValueError
    actual_sha256 = sha256(body)
    if actual_sha256 != expected_sha256:
        raise ValueError
    table, columns = TABLE_NAME_COLUMNS[source_id]
    if table != "pub_register_company":
        raise ValueError
    reader = csv.reader(io.StringIO(body.decode("utf-8"), newline=""), strict=True)
    header = next(reader, None)
    if (
        header is None
        or len(set(header)) != len(header)
        or not set(columns) <= set(header)
    ):
        raise ValueError

    def rows() -> Iterable[Mapping[str, object]]:
        for row in reader:
            if len(row) != len(header):
                raise ValueError
            yield dict(zip(header, row, strict=True))

    result = table_names(source_id, rows(), {"sha256": actual_sha256})
    return Contribution(
        source_id,
        result.names,
        {
            "sha256": actual_sha256,
            "empty_names": result.lineage["empty_names"],
            "names_from": _NAMES_FROM[source_id],
        },
    )


@_screened
def world_names(contributions: Sequence[Contribution]) -> tuple[Contribution, ...]:
    """Require the closed universe exactly once; preserve finished objects."""
    if not isinstance(contributions, Sequence):
        raise ValueError
    by_source: dict[str, Contribution] = {}
    for contribution in contributions:
        if type(contribution) is not Contribution:
            raise ValueError
        source = contribution.source_id
        if (
            type(source) is not str
            or source not in REQUIRED_NAME_SOURCES
            or source in by_source
            or not isinstance(contribution.lineage, Mapping)
        ):
            raise ValueError
        if (
            type(contribution.names) is not tuple
            or any(type(name) is not str for name in contribution.names)
            or not any(name.strip() for name in contribution.names)
        ):
            raise ValueError
        if (
            source in _NAMES_FROM
            and contribution.lineage.get("names_from") != _NAMES_FROM[source]
        ):
            raise ValueError
        by_source[source] = contribution
    if by_source.keys() != REQUIRED_NAME_SOURCES:
        raise ValueError
    return tuple(by_source[source] for source in sorted(REQUIRED_NAME_SOURCES))
