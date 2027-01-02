"""Swap an invented raw residence fixture into residence.v1.

ASSUMPTION: docs/03 section 6.4 ``residence.v1`` declares the emitted fields
and says the address itself is never in the contract. It does not declare a
raw input shape for this stand-in. The raw fields
``person_id``, ``raw_address_text``, ``property_type``, ``region`` (an
invented cell code, not a place name) and ``as_of_date``, plus any extra
columns, are therefore an assumption. Open item: declared raw residence
shape (data owner).

Decision 0137 also admits invented zone, street and building fields. They end
at the resolver. Only the adapter manifest carries the aggregate map receipt.

The adapter manifest identifies the fixture. The generated feed independently
states the residence contract marker at every level (DAT-173).

No residence generator or protection entry point exists on this base. The
adapter stops after the residence feed check and linkage. It does not claim
the deterministic CPU fallback or the same pipeline as generated residence.
"""

import csv
import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from eii_custodian.conformance.constants import (
    RESIDENCE_DENY_COLUMNS,
    SEX_GENDER_COLUMNS,
    SYNTHETIC_ADAPTER,
)
from eii_custodian.conformance.coverage_check import span_months
from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.identifiers import DIGIT_RUN, classify
from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.conformance.models import NationalityList, RegisterMonth
from eii_custodian.conformance.schema_check import (
    header_names,
    load_schema,
    value_matches,
)
from eii_custodian.linkage.link import link
from eii_custodian.linkage.link_report import LinkageReport
from eii_custodian.worldgen.adapters.feed_binding import feed_binding
from eii_custodian.worldgen.adapters.staged_output import staged_output, unwritable
from eii_custodian.worldgen.employment.constants import (
    BARE_EIGHT_LENGTH,
    BARE_ELEVEN_LENGTH,
    CELL_TEXT_DIGITS,
    FIELD_PAIR,
    STOCK_PERIOD,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.residence import address

CONTRACT = "residence.v1"
TABLE = "residence"
FORBIDDEN_ADDRESS_SENTINEL = "REAL_ADDRESS_SENTINEL_123"
NON_SEEDABLE = "NON_SEEDABLE"
ALLOWED_ORIGINS = frozenset({"synthetic", "simulated"})
INVENTED_ADDRESS = "INVENTED BLOCK LABEL"
PRODUCED_AT = "2026-02-01T00:00:00Z"
HOUSING_BY_PROPERTY = {
    "family": "family_housing",
    "labour": "labour_accommodation",
    "institution": "institution",
    "unknown": "unknown",
}


class SwapRefusal(Exception):
    """A residence-swap guard refused the input. The reason is a closed code."""

    def __init__(self, reason: str, rule_ids: tuple[str, ...] = ()) -> None:
        """Store the reason and, for a feed refusal, the rule identifiers."""
        super().__init__(reason)
        self.reason = reason
        self.rule_ids = rule_ids


@dataclass(frozen=True)
class RawResidence:
    """One invented raw residence record. The field list is an assumption.

    See the module docstring. ``extra`` holds planted columns that must be
    refused before a contract row is written.
    """

    person_id: str
    raw_address_text: str
    property_type: str
    region: str
    as_of_date: str
    extra: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True, repr=False, slots=True)
class RawAddressResidence:
    """One invented address at intake. Only the resolved cell can go onward."""

    person_id: str
    zone: str
    street: str
    building: str
    property_type: str
    as_of_date: str
    extra: tuple[tuple[str, str], ...] = ()

    def __repr__(self) -> str:
        return "RawAddressResidence()"


@dataclass(frozen=True)
class OriginMarker:
    """Origin fields written only to the adapter manifest."""

    origin: str
    generator_name: str
    generator_version: str


@dataclass(frozen=True)
class SwapLineage:
    """Synthetic lineage of the invented fixture. Not a public-source chain."""

    provenance: str
    method: str
    method_version: str
    fixture_name: str


@dataclass(frozen=True)
class SwapRequest:
    """One swap through the feed check and linkage. Companions stay unchanged."""

    raw_rows: tuple[RawResidence | RawAddressResidence, ...]
    seed: str
    reference_period: str
    marker: OriginMarker
    lineage: SwapLineage
    volume_envelope: int
    output_dir: Path
    bundles: Mapping[str, Path]
    register_file: Path
    fc_register_file: Path
    cell_catalogue: Path
    register_months: tuple[RegisterMonth, ...]
    link_key: bytes
    link_output: Path
    nationality_groups: NationalityList
    work_parent: Path
    address_map: address.AddressMap | None = None


@dataclass(frozen=True)
class SwapResult:
    """Paths and the linkage count copied from the linkage report."""

    bundle: Path
    adapter_manifest: Path
    feed_verdict: str
    linked_resident_months: int
    link_output: Path


@dataclass(frozen=True)
class ShapeComparison:
    """Schema, shape and value comparison of two residence tables."""

    same_schema: bool
    same_shape: bool
    records_differ: bool


def default_marker() -> OriginMarker:
    """The swap fixture's own origin marker."""
    return OriginMarker(
        origin="synthetic",
        generator_name="residence_swap",
        generator_version="1",
    )


def default_lineage() -> SwapLineage:
    """Lineage of the invented fixture, provenance class Synthetic."""
    return SwapLineage(
        provenance="Synthetic",
        method="residence_swap",
        method_version="1",
        fixture_name="invented_residence_swap",
    )


def compare_generated_and_swap(
    generated: Sequence[Mapping[str, str]],
    swap: Sequence[Mapping[str, str]],
) -> ShapeComparison:
    """Compare a contract-shaped table with the swap table.

    The generated side is supplied by the caller. This function does not
    call a residence generator, because none exists on this base.
    """
    generated_names = _field_names(generated)
    swap_names = _field_names(swap)
    same_names = generated_names == swap_names
    same_width = _uniform(generated, generated_names) and _uniform(swap, swap_names)
    same_schema = same_names and same_width
    same_shape = same_schema and len(generated) == len(swap)
    records_differ = _values(generated, generated_names) != _values(swap, swap_names)
    return ShapeComparison(
        same_schema=same_schema,
        same_shape=same_shape,
        records_differ=records_differ,
    )


def inject_residence_swap(request: SwapRequest) -> SwapResult:
    """Screen the raw fixture, write residence.v1, and run the existing stages.

    ``check_feed`` and ``link`` are called unchanged. The adapter manifest
    is separate from the feed manifest.
    """
    _guard_seed(request.seed)
    _guard_marker(request.marker)
    _guard_lineage(request.lineage)
    matches, receipt = _resolve_rows(request)
    rows = _screen_rows(request, matches)
    request = replace(request, raw_rows=(), address_map=None)

    def build(output: Path, links: Path) -> SwapResult:
        staged = replace(request, output_dir=output, link_output=links)
        bundle = _write_bundle(staged, rows)
        report = check_feed(
            bundle,
            CONTRACT,
            request.register_file,
            request.fc_register_file,
            request.cell_catalogue,
        )
        if report.verdict != "pass":
            rule_ids = tuple(
                entry.rule_id for entry in report.entries if entry.verdict == "refuse"
            )
            raise SwapRefusal("FEED_REFUSED", rule_ids)
        linked = _link(staged, bundle)
        manifest = _write_adapter_manifest(staged, bundle, receipt)
        return SwapResult(
            bundle=request.output_dir / bundle.name,
            adapter_manifest=request.output_dir / manifest.name,
            feed_verdict=report.verdict,
            linked_resident_months=linked.linked_resident_months,
            link_output=request.link_output,
        )

    return staged_output(request.output_dir, request.link_output, CONTRACT, build)


def _guard_seed(seed: str) -> None:
    if seed == "":
        raise SwapRefusal("MISSING_SEED")
    if seed == NON_SEEDABLE:
        raise SwapRefusal("NON_SEEDABLE")


def _guard_marker(marker: OriginMarker) -> None:
    if marker.generator_name == "":
        raise SwapRefusal("MISSING_GENERATOR_NAME")
    if marker.generator_version == "":
        raise SwapRefusal("MISSING_GENERATOR_VERSION")
    if marker.origin == "":
        raise SwapRefusal("MISSING_ORIGIN")
    if marker.origin not in ALLOWED_ORIGINS:
        raise SwapRefusal("ORIGIN_REJECTED")


def _guard_lineage(lineage: SwapLineage) -> None:
    if lineage.provenance != "Synthetic":
        raise SwapRefusal("LINEAGE_BREAK")
    if lineage.method == "":
        raise SwapRefusal("LINEAGE_BREAK")
    if lineage.method_version == "":
        raise SwapRefusal("LINEAGE_BREAK")
    if lineage.fixture_name == "":
        raise SwapRefusal("LINEAGE_BREAK")


def _screen_rows(
    request: SwapRequest, matches: tuple[address.Resolved, ...] = ()
) -> tuple[dict[str, str], ...]:
    header = header_names(load_schema(CONTRACT, TABLE))
    screened: list[dict[str, str]] = []
    resolved = iter(matches)
    for raw in request.raw_rows:
        _guard_identifier(raw.person_id)
        if isinstance(raw, RawAddressResidence):
            match = next(resolved)
            cell = "" if match.cell is None else str(match.cell)
            composed = _contract_row(
                raw, _housing(raw.property_type), cell, match.status
            )
        else:
            _guard_address(raw.raw_address_text)
            composed = _compose(raw, _housing(raw.property_type))
        _guard_emitted(composed)
        if raw.extra:
            raise SwapRefusal("RAW_FIELD_REJECTED")
        screened.append({name: composed.get(name, "") for name in header})
    _guard_keys(screened)
    _guard_months(screened, request.reference_period)
    _guard_volume(screened, request.volume_envelope)
    screened.sort(key=lambda row: (row["as_of_date"], row["person_id"]))
    return tuple(screened)


def _resolve_rows(
    request: SwapRequest,
) -> tuple[tuple[address.Resolved, ...], dict[str, object] | None]:
    """One form per request. Keep address tokens out of the free-text metadata."""
    # Both passes must see the same people in the same order.
    if request.address_map is not None and type(request.raw_rows) is not tuple:
        raise SwapRefusal("RAW_FIELD_REJECTED")
    expected = RawResidence if request.address_map is None else RawAddressResidence
    homes: list[address.RawHome] = []
    for raw in request.raw_rows:
        if type(raw) is not expected:
            raise SwapRefusal("RAW_FIELD_REJECTED")
        if isinstance(raw, RawAddressResidence):
            homes.append(_screen_home(raw))
    if request.address_map is None:
        return (), None

    try:
        for text in (
            request.seed,
            request.marker.generator_name,
            request.marker.generator_version,
            request.lineage.fixture_name,
            request.lineage.method,
            request.lineage.method_version,
        ):
            address.refuse_raw_address(text)
        return address.resolve_homes(homes, request.address_map)
    except WorldRefusal as refusal:
        raise SwapRefusal(str(refusal)) from refusal


def _screen_home(raw: RawAddressResidence) -> address.RawHome:
    parts = (raw.zone, raw.street, raw.building)
    fields = (raw.person_id, *parts, raw.property_type, raw.as_of_date)
    if (
        any(type(value) is not str for value in fields)
        or type(raw.extra) is not tuple
        or any(
            type(item) is not tuple
            or len(item) != FIELD_PAIR
            or any(type(value) is not str for value in item)
            for item in raw.extra
        )
    ):
        raise SwapRefusal("RAW_FIELD_REJECTED")
    for part in parts:
        _guard_address(part)
    date = load_schema(CONTRACT, TABLE)["properties"]["as_of_date"]
    if not value_matches(date, raw.as_of_date):
        raise SwapRefusal("MONTH_COVERAGE")
    return address.RawHome(*parts)


def _guard_identifier(value: str) -> None:
    if value.isdigit() and len(value) == BARE_EIGHT_LENGTH:
        raise SwapRefusal("BARE_EIGHT_DIGIT")
    if value.isdigit() and len(value) == BARE_ELEVEN_LENGTH:
        raise SwapRefusal("BARE_ELEVEN_DIGIT")
    if classify("P", value) is not None:
        raise SwapRefusal("REALISTIC_PERSON")


def _guard_address(raw_address_text: str) -> None:
    if raw_address_text == FORBIDDEN_ADDRESS_SENTINEL:
        raise SwapRefusal("ADDRESS_SENTINEL")
    for run in DIGIT_RUN.finditer(raw_address_text):
        if len(run.group()) in (BARE_EIGHT_LENGTH, BARE_ELEVEN_LENGTH):
            raise SwapRefusal("ADDRESS_DIGIT_RUN")


def _housing(property_type: str) -> str:
    housing = HOUSING_BY_PROPERTY.get(property_type)
    if housing is None:
        raise SwapRefusal("PROPERTY_TYPE")
    return housing


def _compose(raw: RawResidence, housing: str) -> dict[str, str]:
    cell = load_schema(CONTRACT, TABLE)["properties"]["residence_cell"]
    # A resolved cell needs a positive, canonical spelling. Bound the
    # text before the shared schema checker converts it to a signed int64.
    if not (
        type(raw.region) is str
        and 1 <= len(raw.region) <= CELL_TEXT_DIGITS
        and raw.region[0] in "123456789"
        and value_matches(cell, raw.region)
    ):
        raise SwapRefusal("CELL_FORM")
    return _contract_row(raw, housing, raw.region, "resolved")


def _contract_row(
    raw: RawResidence | RawAddressResidence, housing: str, cell: str, status: str
) -> dict[str, str]:
    row = {
        **CONTRACT_MARKERS[CONTRACT],
        "as_of_date": raw.as_of_date,
        "person_id": raw.person_id,
        "residence_cell": cell,
        "cell_status": status,
        "housing_class": housing,
        "address_updated_on": "",
    }
    for key, value in raw.extra:
        row[key] = value
    return row


def _guard_emitted(row: Mapping[str, str]) -> None:
    if any(unwritable(value) for value in row.values()):
        raise SwapRefusal("RAW_FIELD_REJECTED")
    for name in row:
        if any(part in SEX_GENDER_COLUMNS for part in name.split("_")):
            raise SwapRefusal("GENDER_ATTRIBUTE")
        if name in RESIDENCE_DENY_COLUMNS:
            raise SwapRefusal("DAT50_EMITTED")


def _guard_keys(rows: Sequence[Mapping[str, str]]) -> None:
    seen: set[tuple[str, str]] = set()
    for row in rows:
        key = (row.get("person_id", ""), row.get("as_of_date", ""))
        if key in seen:
            raise SwapRefusal("KEY_NOT_UNIQUE")
        seen.add(key)


def _guard_months(rows: Sequence[Mapping[str, str]], period: str) -> None:
    expected = span_months(period)
    present = {row.get("as_of_date", "")[: len(STOCK_PERIOD)] for row in rows}
    if not expected or any(month not in present for month in expected):
        raise SwapRefusal("MONTH_COVERAGE")


def _guard_volume(rows: Sequence[Mapping[str, str]], envelope: int) -> None:
    if len(rows) > envelope:
        raise SwapRefusal("VOLUME_ENVELOPE")


def _write_bundle(request: SwapRequest, rows: Sequence[Mapping[str, str]]) -> Path:
    bundle = request.output_dir / "bundle"
    bundle.mkdir(parents=True, exist_ok=True)
    header = header_names(load_schema(CONTRACT, TABLE))
    path = bundle / f"{TABLE}.csv"
    _write_csv(path, header, rows)
    payload = path.read_bytes()
    manifest = {
        **CONTRACT_MARKERS[CONTRACT],
        "adapter": SYNTHETIC_ADAPTER,
        "contract": CONTRACT,
        "contract_revision": "1",
        "produced_at": PRODUCED_AT,
        "reference_period": request.reference_period,
        "seed": request.seed,
        "tables": [
            {
                **CONTRACT_MARKERS[CONTRACT],
                "file": path.name,
                "format": "csv",
                "name": TABLE,
                "row_count": len(rows),
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
        ],
    }
    (bundle / "feed_manifest.json").write_text(_dump(manifest), encoding="utf-8")
    (bundle / "coverage.json").write_text(
        _dump(_coverage(request.reference_period)),
        encoding="utf-8",
    )
    return bundle


def _coverage(period: str) -> dict[str, object]:
    months = span_months(period)
    return {
        **CONTRACT_MARKERS[CONTRACT],
        "contract": CONTRACT,
        "exclusions": [
            {
                "code": "outside",
                "description": "Not in the stand-in.",
                "estimated_share": None,
            }
        ],
        "exclusions_none_reason": None,
        "in_scope": "Invented stand-in coverage for the residence swap.",
        "known_gaps": [],
        "months": [{"month": month, "status": "complete"} for month in months],
        "reference_period": period,
    }


def _link(request: SwapRequest, bundle: Path) -> LinkageReport:
    bundles = dict(request.bundles)
    bundles[CONTRACT] = bundle
    return link(
        bundles,
        request.register_months,
        request.link_key,
        request.link_output,
        request.nationality_groups,
        work_parent=request.work_parent,
    )


def _write_adapter_manifest(
    request: SwapRequest, bundle: Path, receipt: dict[str, object] | None
) -> Path:
    payload = {
        "seed": request.seed,
        "origin": request.marker.origin,
        "provenance": request.lineage.provenance,
        **feed_binding(bundle, CONTRACT),
        "fixture_name": request.lineage.fixture_name,
        "generator_name": request.marker.generator_name,
        "generator_version": request.marker.generator_version,
        "method": request.lineage.method,
        "method_version": request.lineage.method_version,
    }
    if receipt is not None:
        payload["address_receipt"] = receipt
    path = request.output_dir / "adapter_manifest.json"
    path.write_text(_dump(payload), encoding="utf-8")
    return path


def _write_csv(
    path: Path, header: Sequence[str], rows: Sequence[Mapping[str, str]]
) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in header})


def _dump(payload: object) -> str:
    return json.dumps(payload, sort_keys=True) + "\n"


def _field_names(rows: Sequence[Mapping[str, str]]) -> tuple[str, ...]:
    if not rows:
        return ()
    return tuple(rows[0].keys())


def _uniform(rows: Sequence[Mapping[str, str]], names: tuple[str, ...]) -> bool:
    return all(tuple(row.keys()) == names for row in rows)


def _values(
    rows: Sequence[Mapping[str, str]], names: tuple[str, ...]
) -> tuple[tuple[str, ...], ...]:
    return tuple(tuple(row.get(name, "") for name in names) for row in rows)
