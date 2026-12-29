"""Separate invented plants for adapter guards; shared checks are regressions."""

from dataclasses import replace
from pathlib import Path

import pytest
from wage_swap_fixture import base_request, change_row

from eii_custodian.conformance.constants import WAGE_DENY_COLUMNS
from eii_custodian.worldgen.adapters.residence_swap import SwapRefusal
from eii_custodian.worldgen.adapters.wage_swap import WageSwapRequest, inject_wage_swap


def refused(request: WageSwapRequest, reason: str) -> SwapRefusal:
    with pytest.raises(SwapRefusal) as caught:
        inject_wage_swap(request)
    assert caught.value.reason == reason
    assert str(caught.value) == reason
    return caught.value


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("seed", "", "MISSING_SEED"),
        ("seed", "NON_SEEDABLE", "NON_SEEDABLE"),
        ("origin", "", "MISSING_ORIGIN"),
        ("origin", "public", "ORIGIN_REJECTED"),
        ("origin", "simulated", "ORIGIN_REJECTED"),
        ("generator_name", "", "MISSING_GENERATOR_NAME"),
        ("generator_version", "", "MISSING_GENERATOR_VERSION"),
        ("provenance", "Public", "LINEAGE_BREAK"),
        ("method", "", "LINEAGE_BREAK"),
        ("method_version", "", "LINEAGE_BREAK"),
        ("fixture_name", "", "LINEAGE_BREAK"),
    ],
)
def test_metadata_guard(tmp_path: Path, field: str, value: str, reason: str) -> None:
    request = base_request(tmp_path)
    if field == "seed":
        request = replace(request, seed=value)
    elif field in {"origin", "generator_name", "generator_version"}:
        request = replace(request, marker=replace(request.marker, **{field: value}))
    else:
        request = replace(request, lineage=replace(request.lineage, **{field: value}))
    refused(request, reason)
    assert not request.output_dir.exists()


@pytest.mark.parametrize("table", ["salary_files", "salary_records"])
@pytest.mark.parametrize(
    "field",
    [
        "gender",
        "sex",
        "age",
        "nationality",
        "unknown_column",
        *sorted(WAGE_DENY_COLUMNS),
    ],
)
def test_raw_field_guard(tmp_path: Path, table: str, field: str) -> None:
    request = change_row(base_request(tmp_path), table, **{field: "INVENTED"})
    refused(request, "RAW_FIELD_REJECTED")
    assert not request.output_dir.exists()


@pytest.mark.parametrize("field", ["file_ceiling", "record_ceiling"])
def test_volume_guard(tmp_path: Path, field: str) -> None:
    request = replace(base_request(tmp_path), **{field: 0})
    refused(request, "VOLUME_ENVELOPE")
    assert not request.output_dir.exists()


@pytest.mark.parametrize(
    "field,value",
    [
        ("extra_income", "999.49"),
        ("overtime_allowance", "99.99"),
        ("basic_salary", "4000.01"),
    ],
)
def test_pay_identity_guard(tmp_path: Path, field: str, value: str) -> None:
    request = change_row(base_request(tmp_path), "salary_records", **{field: value})
    refused(request, "PAY_IDENTITY")
    assert not request.link_output.exists()


def test_feed_guard(tmp_path: Path) -> None:
    request = change_row(
        base_request(tmp_path), "salary_files", total_salaries="4997.00"
    )
    caught = refused(request, "FEED_REFUSED")
    assert caught.rule_ids == ("DAT-47", "DAT-10")
    assert not request.link_output.exists()


def test_wage_without_spell_guard(tmp_path: Path) -> None:
    from builders import person

    request = change_row(base_request(tmp_path), "salary_records", person_id=person(2))
    refused(request, "LINKAGE_COVERAGE")
    assert not (request.output_dir / "adapter_manifest.json").exists()


def test_month_outside_spell_guard(tmp_path: Path) -> None:
    from builders import person
    from linkage_fixtures import E_A, P_STAYER, one_establishment_world, spell

    request = base_request(tmp_path)
    bundles, structure = one_establishment_world(
        tmp_path / "outside",
        spells=[
            spell("2026-01", P_STAYER, E_A),
            spell("2026-01", person(2), E_A, start="2026-02-01"),
        ],
    )
    refused(
        replace(request, bundles=bundles, register_months=structure), "LINKAGE_COVERAGE"
    )


def feed_reasons(request: WageSwapRequest) -> set[str]:
    """Inspect the unchanged checker after an adapter refusal; regression evidence."""
    from eii_custodian.conformance.feed import check_feed
    from eii_custodian.conformance.models import FeedDependencies

    refused(request, "FEED_REFUSED")
    report = check_feed(
        request.output_dir / "bundle",
        "wages.v1",
        request.register_file,
        request.fc_register_file,
        request.cell_catalogue,
        FeedDependencies(
            register_months=request.register_months,
            release_window=request.release_window,
        ),
    )
    return {entry.reason for entry in report.entries if entry.verdict == "refuse"}


@pytest.mark.parametrize(
    "table,field,value,reason",
    [
        ("salary_files", "record_count", "2", "RECORD_COUNT"),
        ("salary_files", "total_salaries", "4997.00", "WAGE_TOTAL"),
        ("salary_records", "basic_salary", "0.00", "BASIC_NOT_POSITIVE"),
        ("salary_records", "basic_salary", "999.00", "QUALITY_SHARE_MISMATCH"),
        ("salary_records", "deductions", "1.00", "DEDUCTION_REASON"),
        ("salary_records", "extra_hours", "invalid", "SCHEMA_REJECTED"),
        ("salary_records", "net_salary", "4999.501", "DECIMAL_SCALE"),
        ("salary_records", "payment_frequency", "X", "SCHEMA_REJECTED"),
        ("salary_records", "payment_type", "X", "SCHEMA_REJECTED"),
        ("salary_records", "working_days", "100", "WORKING_DAYS_RANGE"),
        ("salary_records", "extra_hours", "1000.00", "EXTRA_HOURS_RANGE"),
        ("salary_records", "basic_salary", None, "SCHEMA_REJECTED"),
        ("salary_records", "person_id", "INVENTED-PERSON", "IDENTIFIER_KIND"),
        ("salary_files", "file_id", "INVENTED-FILE", "IDENTIFIER_KIND"),
    ],
)
def test_shared_row_refusals(
    tmp_path: Path, table: str, field: str, value: str | None, reason: str
) -> None:
    assert reason in feed_reasons(
        change_row(base_request(tmp_path), table, **{field: value})
    )


@pytest.mark.parametrize("length", [8, 11])
@pytest.mark.parametrize("prefixed", [False, True])
@pytest.mark.parametrize(
    "table,field,kind",
    [("salary_records", "person_id", "P"), ("salary_files", "file_id", "F")],
)
def test_shared_identifier_digit_refusals(
    tmp_path: Path, length: int, prefixed: bool, table: str, field: str, kind: str
) -> None:
    from eii_custodian.conformance.identifiers import classify

    digits = "1234" * 3
    value = digits[:length]
    if prefixed:
        value = "SYN-" + kind + "-" + value
    reason = classify(kind, value)
    assert reason is not None
    assert reason in feed_reasons(
        change_row(base_request(tmp_path), table, **{field: value})
    )


@pytest.mark.parametrize(
    "case,reason",
    [
        ("file", "DUPLICATE_FILE"),
        ("orphan", "ORPHAN_RECORD"),
        ("sequence", "DUPLICATE_SEQUENCE"),
        ("person", "DUPLICATE_PERSON_FILE"),
    ],
)
def test_shared_key_refusals(tmp_path: Path, case: str, reason: str) -> None:
    from builders import person
    from linkage_fixtures import file_id

    request = base_request(tmp_path)
    raw = request.raw
    if case == "file":
        raw = replace(raw, salary_files=raw.salary_files + raw.salary_files)
    elif case == "orphan":
        raw = replace(
            raw, salary_records=({**raw.salary_records[0], "file_id": file_id(2)},)
        )
    else:
        second = dict(raw.salary_records[0])
        if case == "sequence":
            second["person_id"] = person(2)
        else:
            second["record_sequence"] = "2"
        raw = replace(
            raw,
            salary_files=(
                {
                    **raw.salary_files[0],
                    "total_salaries": "9999.00",
                    "record_count": "2",
                },
            ),
            salary_records=(*raw.salary_records, second),
        )
    assert reason in feed_reasons(replace(request, raw=raw))


@pytest.mark.parametrize(
    "case,reason",
    [
        ("snapshot", "MISSING_REGISTER_SNAPSHOT"),
        ("month", "WRONG_MONTH"),
        ("employer", "ESTABLISHMENT_ABSENT"),
        ("ambiguous", "AMBIGUOUS_REGISTRATION"),
    ],
)
def test_shared_register_refusals(tmp_path: Path, case: str, reason: str) -> None:
    from linkage_fixtures import E_A, E_B, L_TWO

    from eii_custodian.conformance.models import RegisterMonth

    request = base_request(tmp_path)
    if case == "snapshot":
        request = replace(request, register_months=())
    elif case == "month":
        request = replace(
            request,
            register_months=(replace(request.register_months[0], month="2026-02"),),
        )
    elif case == "employer":
        request = change_row(request, "salary_files", employer_establishment_id=E_B)
    else:
        request = replace(
            request,
            register_months=(
                RegisterMonth(
                    "2026-01", frozenset({E_A, E_B}), ((L_TWO, frozenset({E_A, E_B})),)
                ),
            ),
        )
        request = change_row(request, "salary_files", employer_establishment_id=L_TWO)
    assert reason in feed_reasons(request)


@pytest.mark.parametrize(
    "case,reason",
    [
        ("missing", "WAGE_PERIOD_UNCOVERED"),
        ("outside", "WAGE_MONTH_UNCOVERED"),
        ("incomplete", "INCOMPLETE_MONTH_IN_WINDOW"),
        ("window", "MISSING_RELEASE_WINDOW"),
        ("period", "WAGE_PERIOD_UNCOVERED"),
    ],
)
def test_shared_coverage_refusals(tmp_path: Path, case: str, reason: str) -> None:
    request = base_request(tmp_path)
    if case == "missing":
        request = replace(request, coverage={**request.coverage, "months": []})
    elif case == "outside":
        request = change_row(request, "salary_files", salary_month="2026-02")
    elif case == "period":
        request = replace(request, reference_period="2026-01/2026-02")
    else:
        request = replace(
            request,
            coverage={
                **request.coverage,
                "months": [{"month": "2026-01", "status": "incomplete"}],
            },
        )
        if case == "window":
            request = replace(request, release_window=None)
    assert reason in feed_reasons(request)


@pytest.mark.parametrize(
    "case,reason",
    [
        ("hash", "HASH_MISMATCH"),
        ("count", "ROW_COUNT_MISMATCH"),
        ("header", "HEADER_MISSING"),
        ("order", "HEADER_MISMATCH"),
    ],
)
def test_written_bundle_regressions(tmp_path: Path, case: str, reason: str) -> None:
    import json

    from eii_custodian.conformance.feed import check_feed
    from eii_custodian.conformance.models import FeedDependencies

    request = base_request(tmp_path)
    result = inject_wage_swap(request)
    path = result.bundle / "feed_manifest.json"
    manifest = json.loads(path.read_text())
    if case == "hash":
        manifest["tables"][0]["sha256"] = "invalid"
    elif case == "count":
        manifest["tables"][0]["row_count"] = 2
    else:
        csv_path = result.bundle / "salary_record.csv"
        lines = csv_path.read_text().splitlines()
        header = lines[0].split(",")
        if case == "header":
            header[0] = "unknown"
        else:
            header.reverse()
        lines[0] = ",".join(header)
        csv_path.write_text("\n".join(lines) + "\n")
    path.write_text(json.dumps(manifest))
    report = check_feed(
        result.bundle,
        "wages.v1",
        request.register_file,
        request.fc_register_file,
        request.cell_catalogue,
        FeedDependencies(register_months=request.register_months),
    )
    assert report.verdict == "refuse"
    assert reason in {entry.reason for entry in report.entries}


@pytest.mark.parametrize(
    "case,message",
    [
        ("identical", "values"),
        ("order", "schema"),
        ("column", "schema"),
        ("volume", "shape"),
        ("key", "keys"),
        ("status", "coverage"),
        ("exclusion", "coverage"),
        ("counter", "report"),
        ("job", "linked-keys"),
        ("resident", "linked-keys"),
        ("wage_status", "linked-keys"),
    ],
)
def test_comparison_counterexamples(tmp_path: Path, case: str, message: str) -> None:
    from copy import deepcopy

    from wage_swap_fixture import assert_swap_invariants, baseline, comparison_view

    request = base_request(tmp_path)
    left = comparison_view(inject_wage_swap(baseline(request)))
    right = comparison_view(inject_wage_swap(request))
    assert_swap_invariants(left, right)
    right = deepcopy(right)
    if case == "identical":
        right = deepcopy(left)
    elif case == "order":
        right["salary_record"][0] = dict(
            reversed(tuple(right["salary_record"][0].items()))
        )
    elif case == "column":
        right["salary_record"][0]["unknown"] = "invented"
    elif case == "volume":
        right["salary_record"].append(right["salary_record"][0].copy())
    elif case == "key":
        right["salary_record"][0]["record_sequence"] = "2"
    elif case == "status":
        right["coverage"]["months"][0]["status"] = "incomplete"
    elif case == "exclusion":
        right["coverage"]["exclusions"] = []
    elif case == "counter":
        right["report"] = replace(right["report"], linked_job_months=2)
    elif case == "job":
        right["jobs"][0]["month"] = "2026-02"
    elif case == "resident":
        right["residents"][0]["month"] = "2026-02"
    else:
        right["jobs"][0]["wage_status"] = "no_wage"
    with pytest.raises(AssertionError, match=message):
        assert_swap_invariants(left, right)


@pytest.mark.parametrize(
    "table,field",
    [
        ("salary_file", "file_id"),
        ("salary_file", "employer_establishment_id"),
        ("salary_file", "salary_month"),
        ("salary_record", "file_id"),
        ("salary_record", "person_id"),
        ("salary_record", "record_sequence"),
        ("jobs", "month"),
        ("jobs", "person_token"),
        ("jobs", "group_token"),
        ("jobs", "establishment_token"),
        ("jobs", "wage_status"),
        ("residents", "month"),
        ("residents", "person_token"),
        ("residents", "establishment_token"),
    ],
)
def test_each_comparison_key(tmp_path: Path, table: str, field: str) -> None:
    from wage_swap_fixture import assert_swap_invariants, baseline, comparison_view

    request = base_request(tmp_path)
    left = comparison_view(inject_wage_swap(baseline(request)))
    right = comparison_view(inject_wage_swap(request))
    right[table][0][field] = "invented-change"
    with pytest.raises(AssertionError, match="keys"):
        assert_swap_invariants(left, right)


@pytest.mark.parametrize(
    "field",
    [
        "linked_job_months",
        "linked_resident_months",
        "merged_spells",
        "combined_biweekly",
        "deduplicated_rows",
        "rejected_identifiers",
    ],
)
def test_each_linkage_counter(tmp_path: Path, field: str) -> None:
    from wage_swap_fixture import assert_swap_invariants, baseline, comparison_view

    request = base_request(tmp_path)
    left = comparison_view(inject_wage_swap(baseline(request)))
    right = comparison_view(inject_wage_swap(request))
    right["report"] = replace(right["report"], **{field: 3})
    with pytest.raises(AssertionError, match="report"):
        assert_swap_invariants(left, right)


def test_unlinked_counter_comparison(tmp_path: Path) -> None:
    from wage_swap_fixture import assert_swap_invariants, baseline, comparison_view

    request = base_request(tmp_path)
    left = comparison_view(inject_wage_swap(baseline(request)))
    right = comparison_view(inject_wage_swap(request))
    right["report"] = replace(right["report"], unlinked=(("WAGE_WITHOUT_SPELL", 1),))
    with pytest.raises(AssertionError, match="report"):
        assert_swap_invariants(left, right)


@pytest.mark.parametrize("table", ["jobs", "residents"])
@pytest.mark.parametrize("side", ["left", "right"])
def test_empty_linked_comparison(tmp_path: Path, table: str, side: str) -> None:
    from wage_swap_fixture import assert_swap_invariants, baseline, comparison_view

    request = base_request(tmp_path)
    left = comparison_view(inject_wage_swap(baseline(request)))
    right = comparison_view(inject_wage_swap(request))
    if side == "left":
        left[table] = []
    else:
        right[table] = []
    with pytest.raises(AssertionError, match="nonempty"):
        assert_swap_invariants(left, right)


@pytest.mark.parametrize(
    "table,level",
    [
        (table, level)
        for table in ("residence", "salary_file", "salary_record")
        for level in ("bundle", "table", "record", "coverage")
        if table != "salary_record" or level in ("table", "record")
    ],
)
def test_origin_at_each_written_level(tmp_path: Path, table: str, level: str) -> None:
    """A passing written feed must fail on a change at just this level."""
    from feed_builders import change_marker
    from residence_swap_fixture import base_request as residence_request

    from eii_custodian.conformance.feed import check_feed
    from eii_custodian.conformance.marker import MARKER_KEYS
    from eii_custodian.conformance.models import FeedDependencies
    from eii_custodian.worldgen.adapters import residence_swap, wage_swap

    if table == "residence":
        request = residence_request(tmp_path)
        contract = residence_swap.CONTRACT
        bundle = residence_swap._write_bundle(
            request, residence_swap._screen_rows(request)
        )
    else:
        request = base_request(tmp_path)
        contract = wage_swap.CONTRACT
        coverage = {k: v for k, v in request.coverage.items() if k not in MARKER_KEYS}
        files, _ = wage_swap._normalise(request.raw.salary_files, "sif_version", "0")
        rows, _ = wage_swap._normalise(
            request.raw.salary_records, "payment_type", "normal"
        )
        bundle = wage_swap._write_bundle(
            replace(request, coverage=coverage), files, rows
        )

    def check():
        return check_feed(
            bundle,
            contract,
            request.register_file,
            request.fc_register_file,
            request.cell_catalogue,
            FeedDependencies(register_months=request.register_months),
            request.nationality_groups.values,
        )

    control = check()
    assert control.verdict == "pass", control.text()
    change_marker(bundle, level, "origin", "simulated", table=table)
    defect = check()
    assert defect.verdict == "refuse"
    assert ("DAT-173", "MARKER_DIFFERS") in {
        (entry.rule_id, entry.reason) for entry in defect.entries
    }


@pytest.mark.parametrize("location", ["salary_files", "salary_records", "coverage"])
def test_supplied_wrong_origin_is_not_repaired(tmp_path: Path, location: str) -> None:
    request = base_request(tmp_path)
    if location == "coverage":
        request = replace(request, coverage={**request.coverage, "origin": "simulated"})
    else:
        request = change_row(request, location, origin="simulated")
    assert "MARKER_DIFFERS" in feed_reasons(request)
    assert not request.link_output.exists()
