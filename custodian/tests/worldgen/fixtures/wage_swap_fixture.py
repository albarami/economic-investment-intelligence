"""Invented contract-shaped wages; ceilings and pay components are fixture-only."""

import csv
import json
from dataclasses import replace
from pathlib import Path

from linkage_fixtures import E_A, P_STAYER, link_work, salary_file, salary_record
from residence_swap_fixture import base_request as residence_request

from eii_custodian.worldgen.adapters.residence_swap import OriginMarker, SwapLineage
from eii_custodian.worldgen.adapters.wage_swap import RawWageFixture, WageSwapRequest

FIXTURE_FILE_CEILING = 4
FIXTURE_RECORD_CEILING = 4
SEED = "invented-wage-swap-seed"


def raw_fixture() -> RawWageFixture:
    """Explicit additions sum to extra_income; no component is counted twice."""
    header = salary_file(1, E_A, "2026-01", "4999.50", "1")
    row = salary_record(
        1, "1", P_STAYER, net="4999.50", basic="4000.00", extra="999.50"
    )
    row.update(
        housing_allowance="500.00",
        food_allowance="200.00",
        transport_allowance="199.50",
        overtime_allowance="100.00",
    )
    return RawWageFixture((header,), (row,))


def base_request(directory: Path) -> WageSwapRequest:
    """Use the sibling's known-covered companion and support builders unchanged."""
    support = residence_request(directory)
    coverage = json.loads((support.bundles["wages.v1"] / "coverage.json").read_text())
    return WageSwapRequest(
        raw=raw_fixture(),
        seed=SEED,
        reference_period=support.reference_period,
        coverage=coverage,
        release_window=("2026-01",),
        marker=OriginMarker("synthetic", "wage_swap", "1"),
        lineage=SwapLineage("Synthetic", "wage_swap", "1", "invented_wage_swap"),
        file_ceiling=FIXTURE_FILE_CEILING,
        record_ceiling=FIXTURE_RECORD_CEILING,
        output_dir=support.output_dir,
        bundles=support.bundles,
        register_file=support.register_file,
        fc_register_file=support.fc_register_file,
        cell_catalogue=support.cell_catalogue,
        register_months=support.register_months,
        link_key=support.link_key,
        link_output=support.link_output,
        nationality_groups=support.nationality_groups,
        work_parent=link_work(support.link_output),
    )


def baseline(request: WageSwapRequest) -> WageSwapRequest:
    """Independently authored stand-in, not output copied and edited from the swap."""
    header = salary_file(1, E_A, "2026-01", "3000.00", "1")
    row = salary_record(1, "1", P_STAYER, basic="2500.00", extra="500.00")
    row.update(
        housing_allowance="200.00",
        food_allowance="100.00",
        transport_allowance="100.00",
        overtime_allowance="100.00",
    )
    return replace(
        request,
        raw=RawWageFixture((header,), (row,)),
        output_dir=request.output_dir.parent / "baseline",
        link_output=request.link_output.parent / "baseline-link",
    )


def change_row(
    request: WageSwapRequest, table: str, **values: str | None
) -> WageSwapRequest:
    """Plant one change without mutating the original request."""
    rows = list(getattr(request.raw, table))
    rows[0] = {**rows[0], **values}
    return replace(request, raw=replace(request.raw, **{table: tuple(rows)}))


def read_rows(path: Path) -> list[dict[str, str]]:
    """Read an invented output table."""
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def comparison_view(result: object) -> dict[str, object]:
    """Read only the outputs used in the Part A invariant assertion."""
    from eii_custodian.worldgen.adapters.wage_swap import WageSwapResult

    assert isinstance(result, WageSwapResult)
    return {
        "salary_file": read_rows(result.bundle / "salary_file.csv"),
        "salary_record": read_rows(result.bundle / "salary_record.csv"),
        "coverage": json.loads((result.bundle / "coverage.json").read_text()),
        "jobs": read_rows(result.link_output / "linked_job_month.csv"),
        "residents": read_rows(result.link_output / "linked_resident_month.csv"),
        "report": result.linkage_report,
    }


def assert_swap_invariants(left: dict, right: dict) -> None:
    """Same shape, keys, declared coverage and linkage; distinct wage records."""
    from eii_custodian.worldgen.adapters.residence_swap import (
        compare_generated_and_swap,
    )

    for table, keys in (
        ("salary_file", ("file_id", "employer_establishment_id", "salary_month")),
        ("salary_record", ("file_id", "person_id", "record_sequence")),
    ):
        compared = compare_generated_and_swap(left[table], right[table])
        assert compared.same_schema, "schema"
        assert compared.same_shape, "shape"
        assert compared.records_differ, "values"
        assert {tuple(row[key] for key in keys) for row in left[table]} == {
            tuple(row[key] for key in keys) for row in right[table]
        }, "keys"
    assert left["coverage"] == right["coverage"], "coverage"
    assert left["report"] == right["report"], "report"
    for table, keys in (
        (
            "jobs",
            (
                "month",
                "person_token",
                "group_token",
                "establishment_token",
                "wage_status",
            ),
        ),
        ("residents", ("month", "person_token", "establishment_token")),
    ):
        assert left[table], "nonempty"
        assert right[table], "nonempty"
        assert {tuple(row[key] for key in keys) for row in left[table]} == {
            tuple(row[key] for key in keys) for row in right[table]
        }, "linked-keys"
