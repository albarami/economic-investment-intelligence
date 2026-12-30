"""S4-T15 Part A: invented wages through the existing checker and linker.

ASSUMPTION (OI-n1): raw tables use the wages.v1 contract fields;
missing sif_version/payment_type are normalised per DAT-43. extra_income
represents allowances plus overtime, without double counting. Only a fully
supplied component breakdown can be checked; missing components remain unknown.
Volume ceilings are caller-declared invented-fixture limits, not real volumes.

The adapter manifest identifies the fixture. The wage feed states its own
contract marker at every level (DAT-173). No calibration is read. Generated
feed parity and deterministic CPU fallback are outside this swap.
"""

import csv
import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal, InvalidOperation
from pathlib import Path

from eii_custodian.conformance.constants import SYNTHETIC_ADAPTER
from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.conformance.models import (
    FeedDependencies,
    NationalityList,
    RegisterMonth,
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
from eii_custodian.worldgen.adapters.staged_output import staged_output

CONTRACT = "wages.v1"
PRODUCED_AT = "2026-02-01T00:00:00Z"
RawRow = Mapping[str, str | None]


@dataclass(frozen=True)
class RawWageFixture:
    """Two invented raw tables, including explicit missing source values."""

    salary_files: tuple[RawRow, ...]
    salary_records: tuple[RawRow, ...]


@dataclass(frozen=True)
class WageSwapRequest:
    """Closed inputs; companions and coverage are supplied, never inferred."""

    raw: RawWageFixture
    reference_period: str
    coverage: Mapping[str, object]
    release_window: tuple[str, ...] | None
    seed: str
    marker: OriginMarker
    lineage: SwapLineage
    file_ceiling: int
    record_ceiling: int
    output_dir: Path
    bundles: Mapping[str, Path]
    register_file: Path
    fc_register_file: Path
    cell_catalogue: Path
    register_months: tuple[RegisterMonth, ...]
    link_key: bytes
    link_output: Path
    nationality_groups: NationalityList


@dataclass(frozen=True)
class WageSwapResult:
    """Existing stage reports and paths; no claim of generator or release parity."""

    bundle: Path
    adapter_manifest: Path
    conformance: Report
    linkage_report: LinkageReport
    link_output: Path


def inject_wage_swap(request: WageSwapRequest) -> WageSwapResult:
    """Normalise two source defaults, then use unchanged conformance and linkage."""
    _guard_metadata(request)
    _guard_raw(request.raw.salary_files, "salary_file", request.file_ceiling)
    _guard_raw(request.raw.salary_records, "salary_record", request.record_ceiling)
    files, sif_count = _normalise(request.raw.salary_files, "sif_version", "0")
    records, payment_count = _normalise(
        request.raw.salary_records, "payment_type", "normal"
    )

    def build(output: Path, links: Path) -> WageSwapResult:
        staged = replace(request, output_dir=output, link_output=links)
        bundle = _write_bundle(staged, files, records)
        report: Report | None
        try:
            report = check_feed(
                bundle,
                CONTRACT,
                request.register_file,
                request.fc_register_file,
                request.cell_catalogue,
                FeedDependencies(
                    register_months=request.register_months,
                    release_window=request.release_window,
                    normalisation_sif=sif_count,
                    normalisation_payment=payment_count,
                ),
                request.nationality_groups.values,
            )
        except InvalidOperation:
            # Some wage predicates parse rejected decimals before the checker
            # can return a report. No rule list was returned in that case.
            report = None
        if report is None:
            raise SwapRefusal("FEED_REFUSED")
        if report.verdict != "pass":
            raise SwapRefusal(
                "FEED_REFUSED",
                tuple(
                    entry.rule_id
                    for entry in report.entries
                    if entry.verdict == "refuse"
                ),
            )
        _guard_pay(records)
        bundles = dict(request.bundles)
        bundles[CONTRACT] = bundle
        linked = link(
            bundles,
            request.register_months,
            request.link_key,
            links,
            request.nationality_groups,
        )
        counts = dict(linked.unlinked)
        if counts.get("WAGE_WITHOUT_SPELL", 0) != 0:
            raise SwapRefusal("LINKAGE_COVERAGE")
        if counts.get("MONTH_OUTSIDE_SPELL", 0) != 0:
            raise SwapRefusal("LINKAGE_COVERAGE")
        manifest = _write_adapter_manifest(staged, bundle)
        return WageSwapResult(
            request.output_dir / bundle.name,
            request.output_dir / manifest.name,
            report,
            linked,
            request.link_output,
        )

    return staged_output(request.output_dir, request.link_output, CONTRACT, build)


def _normalise(
    rows: Sequence[RawRow], field: str, default: str
) -> tuple[tuple[dict[str, str], ...], int]:
    result = []
    count = 0
    for raw in rows:
        row = {name: value or "" for name, value in raw.items()}
        if row.get(field, "") == "":
            row[field] = default
            count += 1
        result.append(row)
    return tuple(result), count


def _write_bundle(
    request: WageSwapRequest,
    files: Sequence[Mapping[str, str]],
    records: Sequence[Mapping[str, str]],
) -> Path:
    bundle = request.output_dir / "bundle"
    bundle.mkdir(parents=True, exist_ok=True)
    marks = CONTRACT_MARKERS[CONTRACT]
    tables = []
    for table, rows in (("salary_file", files), ("salary_record", records)):
        header = header_names(load_schema(CONTRACT, table))
        path = bundle / f"{table}.csv"
        with path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=header, lineterminator="\n")
            writer.writeheader()
            for row in rows:
                marked = {**marks, **row}
                writer.writerow({name: marked.get(name, "") for name in header})
        tables.append(
            {
                **marks,
                "name": table,
                "file": path.name,
                "format": "csv",
                "row_count": len(rows),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            }
        )
    manifest = {
        **marks,
        "adapter": SYNTHETIC_ADAPTER,
        "contract": CONTRACT,
        "contract_revision": "1",
        "produced_at": PRODUCED_AT,
        "reference_period": request.reference_period,
        "seed": request.seed,
        "tables": tables,
    }
    (bundle / "feed_manifest.json").write_text(_dump(manifest), encoding="utf-8")
    (bundle / "coverage.json").write_text(
        _dump({**marks, **request.coverage}), encoding="utf-8"
    )
    return bundle


def _write_adapter_manifest(request: WageSwapRequest, bundle: Path) -> Path:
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
            table: hashlib.sha256((bundle / f"{table}.csv").read_bytes()).hexdigest()
            for table in ("salary_file", "salary_record")
        },
    }
    path = request.output_dir / "adapter_manifest.json"
    path.write_text(_dump(payload), encoding="utf-8")
    return path


def _dump(payload: object) -> str:
    return json.dumps(payload, sort_keys=True) + "\n"


def _guard_metadata(request: WageSwapRequest) -> None:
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


def _guard_raw(rows: Sequence[RawRow], table: str, ceiling: int) -> None:
    if len(rows) > ceiling:
        raise SwapRefusal("VOLUME_ENVELOPE")
    header = header_names(load_schema(CONTRACT, table))
    for row in rows:
        if set(row) - set(header):
            raise SwapRefusal("RAW_FIELD_REJECTED")


def _guard_pay(records: Sequence[Mapping[str, str]]) -> None:
    components = (
        "housing_allowance",
        "food_allowance",
        "transport_allowance",
        "overtime_allowance",
    )
    for row in records:
        if Decimal(row["net_salary"]) != (
            Decimal(row["basic_salary"])
            + Decimal(row["extra_income"])
            - Decimal(row["deductions"])
        ):
            raise SwapRefusal("PAY_IDENTITY")
        if all(row.get(name, "") != "" for name in components):
            if sum((Decimal(row[name]) for name in components), Decimal(0)) != Decimal(
                row["extra_income"]
            ):
                raise SwapRefusal("PAY_IDENTITY")
