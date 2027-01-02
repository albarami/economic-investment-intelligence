"""S4-T14: invented employment spells through the existing checker and linker.

ASSUMPTION (OI-n2): raw rows use the employment.v1 contract fields, and the row
ceiling is the caller's own declared envelope, never a production volume.

The fixture has its own lineage beside the bundle. Each feed level carries
the employment contract marker (DAT-173). A supplied gender cell or its
absence passes through unchanged (decision 0037). The adapter reads no
calibration and makes no draw. Release coverage belongs to a later stage.
"""

import csv
import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import get_args

from eii_custodian.conformance.constants import (
    IDENTIFIER_COLUMNS,
    SYNTHETIC_ADAPTER,
)
from eii_custodian.conformance.coverage_check import GENDER_GAP
from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.identifiers import DIGIT_RUN, normalise
from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.conformance.models import (
    FeedDependencies,
    GenderStatus,
    NationalityList,
)
from eii_custodian.conformance.report import Report
from eii_custodian.conformance.schema_check import header_names, load_schema
from eii_custodian.linkage.link import link
from eii_custodian.linkage.link_report import LinkageReport
from eii_custodian.worldgen.adapters.feed_binding import feed_binding
from eii_custodian.worldgen.adapters.residence_swap import (
    OriginMarker,
    SwapLineage,
    SwapRefusal,
)
from eii_custodian.worldgen.adapters.staged_output import staged_output, unwritable
from eii_custodian.worldgen.employment.constants import (
    BARE_EIGHT_LENGTH,
    BARE_ELEVEN_LENGTH,
)

CONTRACT = "employment.v1"
TABLE = "employment_spell"
SPELL_ORDER = (
    "reference_month",
    "person_id",
    "establishment_id",
    "spell_start",
    "spell_end",
)
RawRow = Mapping[str, str | None]


@dataclass(frozen=True)
class EmploymentSwapRequest:
    """Closed inputs; companions, coverage and the envelope are declared."""

    raw_rows: tuple[RawRow, ...]
    reference_period: str
    coverage: Mapping[str, object]
    row_ceiling: int | None
    seed: str
    marker: OriginMarker
    lineage: SwapLineage
    output_dir: Path
    link_output: Path
    produced_at: str
    bundles: Mapping[str, Path]
    register_file: Path
    fc_register_file: Path
    cell_catalogue: Path
    dependencies: FeedDependencies
    link_key: bytes
    nationality_groups: NationalityList
    work_parent: Path


@dataclass(frozen=True)
class EmploymentSwapResult:
    """Reports and paths from the ordinary employment stages."""

    bundle: Path
    adapter_manifest: Path
    conformance: Report
    linkage_report: LinkageReport
    link_output: Path


def inject_employment_swap(request: EmploymentSwapRequest) -> EmploymentSwapResult:
    """Write the supplied spells as one feed, then use unchanged stages."""
    _guard_metadata(request)
    _guard_envelope(request)
    _guard_raw(request.raw_rows)
    _guard_keys(request.raw_rows)

    def build(output: Path, links: Path) -> EmploymentSwapResult:
        staged = replace(request, output_dir=output, link_output=links)
        bundle = _write_bundle(staged)
        report = check_feed(
            bundle,
            CONTRACT,
            request.register_file,
            request.fc_register_file,
            request.cell_catalogue,
            request.dependencies,
            request.nationality_groups.values,
        )
        if report.verdict != "pass":
            raise SwapRefusal(
                "FEED_REFUSED",
                tuple(
                    entry.rule_id
                    for entry in report.entries
                    if entry.verdict == "refuse"
                ),
            )
        bundles = dict(request.bundles)
        bundles[CONTRACT] = bundle
        linked = link(
            bundles,
            request.dependencies.register_months,
            request.link_key,
            links,
            request.nationality_groups,
            work_parent=request.work_parent,
        )
        manifest = _write_adapter_manifest(staged, bundle)
        return EmploymentSwapResult(
            request.output_dir / bundle.name,
            request.output_dir / manifest.name,
            report,
            linked,
            request.link_output,
        )

    return staged_output(request.output_dir, request.link_output, CONTRACT, build)


def _guard_metadata(request: EmploymentSwapRequest) -> None:
    if request.seed == "":
        raise SwapRefusal("MISSING_SEED")
    if request.seed == "NON_SEEDABLE":
        raise SwapRefusal("NON_SEEDABLE")
    if request.marker.origin == "":
        raise SwapRefusal("MISSING_ORIGIN")
    if request.marker.origin != "synthetic":
        raise SwapRefusal("ORIGIN_REJECTED")
    if request.marker.generator_name == "":
        raise SwapRefusal("MISSING_GENERATOR_NAME")
    if request.marker.generator_version == "":
        raise SwapRefusal("MISSING_GENERATOR_VERSION")
    if request.lineage.provenance != "Synthetic":
        raise SwapRefusal("LINEAGE_BREAK")
    if request.lineage.method == "":
        raise SwapRefusal("LINEAGE_BREAK")
    if request.lineage.method_version == "":
        raise SwapRefusal("LINEAGE_BREAK")
    if request.lineage.fixture_name == "":
        raise SwapRefusal("LINEAGE_BREAK")


def _guard_envelope(request: EmploymentSwapRequest) -> None:
    """The declared ceiling is a whole count; a row past it is refused."""
    ceiling: object = request.row_ceiling
    if isinstance(ceiling, bool) or not isinstance(ceiling, int):
        raise SwapRefusal("VOLUME_DECLARATION_INVALID")
    if ceiling < 0:
        raise SwapRefusal("VOLUME_DECLARATION_INVALID")
    if len(request.raw_rows) > ceiling:
        raise SwapRefusal("VOLUME_ENVELOPE")


def _guard_raw(rows: Sequence[object]) -> None:
    """Exactly the contract fields, each a text or an explicit absence."""
    header = set(header_names(load_schema(CONTRACT, TABLE)))
    for row in rows:
        if not isinstance(row, Mapping):
            raise SwapRefusal("RAW_FIELD_REJECTED")
        if set(row) != header:
            raise SwapRefusal("RAW_FIELD_REJECTED")
        for value in row.values():
            if value is not None and not isinstance(value, str):
                raise SwapRefusal("RAW_FIELD_REJECTED")
            if unwritable(value):
                raise SwapRefusal("RAW_FIELD_REJECTED")
        title = row["occupation_text"]
        if title and any(
            len(run.group()) in (BARE_EIGHT_LENGTH, BARE_ELEVEN_LENGTH)
            for run in DIGIT_RUN.finditer(title)
        ):
            raise SwapRefusal("OCCUPATION_DIGIT_RUN")


def _guard_keys(rows: Sequence[RawRow]) -> None:
    """One spell key held by two different rows is refused.

    The key is the spell order. Its identifiers compare as the unchanged
    stages normalise them (DAT-02), so two spellings of one identifier are
    one key. Two rows equal under it but different elsewhere are a conflict,
    never a repeat: an identical repeat passes and the unchanged linker
    absorbs it (DAT-04/DAT-32).
    """
    seen: dict[tuple[str, ...], dict[str, str]] = {}
    for row in _canonical(rows, header_names(load_schema(CONTRACT, TABLE))):
        compared = {
            name: normalise(value) if name in IDENTIFIER_COLUMNS else value
            for name, value in row.items()
        }
        key = tuple(compared[name] for name in SPELL_ORDER)
        if key in seen and seen[key] != compared:
            raise SwapRefusal("KEY_NOT_UNIQUE")
        seen[key] = compared


def _canonical(rows: Sequence[RawRow], header: Sequence[str]) -> list[dict[str, str]]:
    """Every supplied cell as text, an absent value as empty, in spell order."""
    written = [{name: row.get(name) or "" for name in header} for row in rows]
    return sorted(written, key=lambda row: tuple(row[name] for name in SPELL_ORDER))


def _write_bundle(request: EmploymentSwapRequest) -> Path:
    bundle = request.output_dir / "bundle"
    bundle.mkdir(parents=True, exist_ok=True)
    marks = CONTRACT_MARKERS[CONTRACT]
    _write_coverage(
        bundle, {**marks, **request.coverage}, request.dependencies.gender_status
    )
    header = header_names(load_schema(CONTRACT, TABLE))
    rows = _canonical(request.raw_rows, header)
    path = bundle / f"{TABLE}.csv"
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    manifest = {
        **marks,
        "adapter": SYNTHETIC_ADAPTER,
        "contract": CONTRACT,
        "contract_revision": "1",
        "produced_at": request.produced_at,
        "reference_period": request.reference_period,
        "seed": request.seed,
        "tables": [
            {
                **marks,
                "name": TABLE,
                "file": path.name,
                "format": "csv",
                "row_count": len(rows),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        ],
    }
    (bundle / "feed_manifest.json").write_text(_dump(manifest), encoding="utf-8")
    return bundle


def _write_coverage(bundle: Path, document: dict[str, object], status: str) -> None:
    """Only the gender gap is added; a malformed declaration goes on unrepaired.

    The coverage writer needs a list of gaps. Any other declaration is written
    as supplied, so the unchanged checker refuses it by its own name.
    """
    if status not in get_args(GenderStatus):
        raise ValueError("GENDER_STATE_INVALID")
    gaps = document.get("known_gaps")
    if isinstance(gaps, list) and status == "not_drawn" and GENDER_GAP not in gaps:
        document["known_gaps"] = [*gaps, GENDER_GAP]
    (bundle / "coverage.json").write_text(_dump(document), encoding="utf-8")


def _write_adapter_manifest(request: EmploymentSwapRequest, bundle: Path) -> Path:
    payload = {
        "seed": request.seed,
        "origin": request.marker.origin,
        "generator_name": request.marker.generator_name,
        "generator_version": request.marker.generator_version,
        "provenance": request.lineage.provenance,
        "method": request.lineage.method,
        "method_version": request.lineage.method_version,
        "fixture_name": request.lineage.fixture_name,
        **feed_binding(bundle, CONTRACT),
        "tables": {
            TABLE: hashlib.sha256((bundle / f"{TABLE}.csv").read_bytes()).hexdigest()
        },
    }
    path = request.output_dir / "adapter_manifest.json"
    path.write_text(_dump(payload), encoding="utf-8")
    return path


def _dump(payload: object) -> str:
    return json.dumps(payload, sort_keys=True) + "\n"
