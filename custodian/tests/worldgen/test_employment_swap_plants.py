"""Separate invented plants for the employment adapter's own guards (rule 37).

Each plant changes one thing on an otherwise valid invented request and must
reach its own fixed refusal name; the unchanged request passes beside it.
"""

from dataclasses import replace
from pathlib import Path

import pytest
from employment_swap_fixture import (
    ALIAS_WAYS,
    base_request,
    change_row,
    drop_field,
    identifier_alias,
)

from eii_custodian.conformance.schema_check import header_names, load_schema
from eii_custodian.worldgen.adapters.employment_swap import (
    EmploymentSwapRequest,
    inject_employment_swap,
)
from eii_custodian.worldgen.adapters.residence_swap import SwapRefusal

HEADER = header_names(load_schema("employment.v1", "employment_spell"))


def refused(request: EmploymentSwapRequest, reason: str) -> SwapRefusal:
    """The refusal is the fixed name alone: no value, row or cell label."""
    with pytest.raises(SwapRefusal) as caught:
        inject_employment_swap(request)
    assert caught.value.reason == reason
    assert str(caught.value) == reason
    assert caught.value.args == (reason,)
    return caught.value


def nothing_written(request: EmploymentSwapRequest) -> None:
    assert not request.output_dir.exists()
    assert not request.link_output.exists()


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
        ("origin", "Synthetic", "ORIGIN_REJECTED"),
        ("provenance", "Public", "LINEAGE_BREAK"),
        ("provenance", "Simulated", "LINEAGE_BREAK"),
        ("provenance", "Suppressed", "LINEAGE_BREAK"),
        ("provenance", "synthetic", "LINEAGE_BREAK"),
        ("provenance", "", "LINEAGE_BREAK"),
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
    nothing_written(request)


@pytest.mark.parametrize(
    "ceiling",
    [None, True, False, -1, 2.0, "2", (2,)],
    ids=["absent", "true", "false", "negative", "float", "text", "tuple"],
)
def test_volume_declaration_guard(tmp_path: Path, ceiling: object) -> None:
    request = replace(base_request(tmp_path), row_ceiling=ceiling)
    refused(request, "VOLUME_DECLARATION_INVALID")
    nothing_written(request)


def test_volume_envelope_guard(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    over = replace(request, row_ceiling=len(request.raw_rows) - 1)
    refused(over, "VOLUME_ENVELOPE")
    nothing_written(over)


def test_volume_envelope_boundary_is_inclusive(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    exact = replace(request, row_ceiling=len(request.raw_rows))
    assert inject_employment_swap(exact).conformance.verdict == "pass"


def test_zero_ceiling_is_a_valid_declaration_for_no_rows(tmp_path: Path) -> None:
    """No volume guard answers; the unchanged checker refuses the empty table."""
    request = replace(base_request(tmp_path), row_ceiling=0, raw_rows=())
    refused(request, "FEED_REFUSED")
    assert (request.output_dir / "bundle" / "employment_spell.csv").exists()
    assert not request.link_output.exists()


def test_volume_envelope_zero_ceiling_refuses_any_row(tmp_path: Path) -> None:
    request = replace(base_request(tmp_path), row_ceiling=0)
    refused(request, "VOLUME_ENVELOPE")
    nothing_written(request)


@pytest.mark.parametrize(
    "field",
    ["sex", "age", "age_band", "nationality", "worksite", "wage", "unknown_column"],
)
@pytest.mark.parametrize("index", [0, 1])
def test_raw_unknown_field_guard(tmp_path: Path, field: str, index: int) -> None:
    request = change_row(base_request(tmp_path), index, **{field: "INVENTED"})
    refused(request, "RAW_FIELD_REJECTED")
    nothing_written(request)


@pytest.mark.parametrize("field", HEADER)
@pytest.mark.parametrize("index", [0, 1])
def test_raw_missing_field_guard(tmp_path: Path, field: str, index: int) -> None:
    request = drop_field(base_request(tmp_path), field, index)
    refused(request, "RAW_FIELD_REJECTED")
    nothing_written(request)


@pytest.mark.parametrize("field", HEADER)
@pytest.mark.parametrize("value", [1, 0, True, False, 1.5, b"x", ("x",)])
def test_raw_non_text_value_guard(tmp_path: Path, field: str, value: object) -> None:
    request = change_row(base_request(tmp_path), 1, **{field: value})
    refused(request, "RAW_FIELD_REJECTED")
    nothing_written(request)


def test_raw_row_that_is_no_mapping_guard(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    planted = replace(request, raw_rows=(*request.raw_rows[:1], HEADER))
    refused(planted, "RAW_FIELD_REJECTED")
    nothing_written(planted)


@pytest.mark.parametrize(
    "field,value",
    [
        ("occupation_text", "invented other title"),
        ("occupation_code", "9999"),
        ("worksite_basis", "deployed_elsewhere"),
        ("nationality_group", "invented_group_beta"),
    ],
)
def test_conflicting_duplicate_key_guard(
    tmp_path: Path, field: str, value: str
) -> None:
    """One spell key claimed with different values; an identical repeat is not this."""
    request = base_request(tmp_path)
    conflict = {**request.raw_rows[0], field: value}
    planted = replace(request, raw_rows=(*request.raw_rows, conflict))
    refused(planted, "KEY_NOT_UNIQUE")
    nothing_written(planted)


def test_guard_order_metadata_then_declaration_then_envelope_then_fields(
    tmp_path: Path,
) -> None:
    """Each earlier guard answers first, so each later plant is reached alone."""
    request = change_row(base_request(tmp_path), 0, unknown_column="INVENTED")
    refused(replace(request, row_ceiling=0), "VOLUME_ENVELOPE")
    refused(replace(request, row_ceiling=None), "VOLUME_DECLARATION_INVALID")
    refused(replace(request, row_ceiling=None, seed=""), "MISSING_SEED")
    nothing_written(request)


def test_key_guard_answers_after_the_field_and_envelope_guards(
    tmp_path: Path,
) -> None:
    """A conflicting key alone reaches its guard; earlier guards still answer first."""
    request = base_request(tmp_path)
    conflict = {**request.raw_rows[0], "occupation_text": "invented other title"}
    planted = replace(request, raw_rows=(*request.raw_rows, conflict))
    refused(replace(planted, row_ceiling=2), "VOLUME_ENVELOPE")
    refused(drop_field(planted, "gender", 2), "RAW_FIELD_REJECTED")


@pytest.mark.parametrize("way", ALIAS_WAYS)
@pytest.mark.parametrize("field", ["person_id", "establishment_id"])
def test_conflicting_key_under_an_identifier_alias(
    tmp_path: Path, field: str, way: str
) -> None:
    """Two spellings of one identifier are one key (DAT-02): the conflict refuses."""
    request = base_request(tmp_path)
    identifier = request.raw_rows[0][field]
    assert isinstance(identifier, str)
    conflict = {
        **request.raw_rows[0],
        field: identifier_alias(identifier, way),
        "occupation_text": "invented other title",
    }
    planted = replace(request, raw_rows=(*request.raw_rows, conflict))
    refused(planted, "KEY_NOT_UNIQUE")
    nothing_written(planted)


def test_conflicting_key_answers_before_the_shared_sector_check(
    tmp_path: Path,
) -> None:
    """A conflict on a non-private-sector row is a precedence case, not an
    otherwise-valid plant: the unchanged checker would refuse the sector by its
    own name, and the key guard answers first."""
    request = base_request(tmp_path)
    conflict = {**request.raw_rows[0], "employer_sector": "domestic"}
    planted = replace(request, raw_rows=(*request.raw_rows, conflict))
    refused(planted, "KEY_NOT_UNIQUE")
    nothing_written(planted)
    assert "EMPLOYER_SECTOR" in feed_reasons(
        change_row(request, 0, employer_sector="domestic")
    )


def test_conflicting_key_with_a_confirmed_drawn_gender_cell(
    tmp_path: Path,
) -> None:
    """On the drawn path a conflict changes one confirmed code for another."""
    from employment_swap_fixture import drawn_request

    request = drawn_request(tmp_path)
    declaration = request.dependencies.gender_declaration
    assert declaration is not None
    other = next(
        code for code in declaration.codes if code != request.raw_rows[0]["gender"]
    )
    conflict = {**request.raw_rows[0], "gender": other}
    planted = replace(request, raw_rows=(*request.raw_rows, conflict))
    refused(planted, "KEY_NOT_UNIQUE")
    nothing_written(planted)


# Shared checks: the adapter adds no rule here. Each plant reaches a line of the
# unchanged checker or linker through the adapter, and the adapter refuses.


def feed_reasons(request: EmploymentSwapRequest) -> set[str]:
    """Ask the unchanged checker why, after the adapter refused the feed."""
    from eii_custodian.conformance.feed import check_feed

    caught = refused(request, "FEED_REFUSED")
    assert caught.rule_ids
    assert not request.link_output.exists()
    assert not (request.output_dir / "adapter_manifest.json").exists()
    report = check_feed(
        request.output_dir / "bundle",
        "employment.v1",
        request.register_file,
        request.fc_register_file,
        request.cell_catalogue,
        request.dependencies,
        request.nationality_groups.values,
    )
    assert {
        entry.rule_id for entry in report.entries if entry.verdict == "refuse"
    } == set(caught.rule_ids)
    return {entry.reason for entry in report.entries if entry.verdict == "refuse"}


@pytest.mark.parametrize(
    "index,field,value,reason",
    [
        (0, "spell_start", "2026-02-30", "IMPOSSIBLE_DATE"),
        (1, "spell_end", "2026-01-32", "IMPOSSIBLE_DATE"),
        (1, "spell_end", "2025-12-31", "SPELL_REVERSED"),
        (1, "spell_start", "2026-02-01", "SPELL_OUTSIDE_MONTH"),
        (0, "spell_end", "2025-12-20", "SPELL_OUTSIDE_MONTH"),
        (0, "reference_month", "2026-03", "PERIOD_OUTSIDE"),
        (0, "reference_month", "2026-13", "SCHEMA_REJECTED"),
        (0, "employer_sector", "public", "EMPLOYER_SECTOR"),
        (1, "worksite_basis", "invented_elsewhere", "SCHEMA_REJECTED"),
        (
            0,
            "nationality_group",
            "international_visitors",
            "INTERNATIONAL_VISITORS_ON_WORKER",
        ),
        (1, "nationality_group", "invented_group_gamma", "NATIONALITY_NOT_IN_LIST"),
        (0, "gender", "invented_g1", "GENDER_COVERAGE_MISMATCH"),
        (0, "person_id", "INVENTED-PERSON", "IDENTIFIER_KIND"),
        (1, "establishment_id", "INVENTED-PLACE", "IDENTIFIER_KIND"),
        (0, "reference_month", None, "SCHEMA_REJECTED"),
        (0, "person_id", None, "SCHEMA_REJECTED"),
        (0, "establishment_id", None, "SCHEMA_REJECTED"),
        (0, "spell_start", None, "SCHEMA_REJECTED"),
        (0, "employer_sector", None, "SCHEMA_REJECTED"),
        (0, "worksite_basis", None, "SCHEMA_REJECTED"),
        (0, "nationality_group", None, "SCHEMA_REJECTED"),
    ],
)
def test_shared_row_refusals(
    tmp_path: Path, index: int, field: str, value: str | None, reason: str
) -> None:
    request = change_row(base_request(tmp_path), index, **{field: value})
    assert reason in feed_reasons(request)


def test_shared_establishment_absent_from_register(tmp_path: Path) -> None:
    from linkage_fixtures import E_ABSENT

    request = change_row(base_request(tmp_path), 1, establishment_id=E_ABSENT)
    assert "ESTABLISHMENT_ABSENT" in feed_reasons(request)


def test_shared_establishment_in_another_month_only(tmp_path: Path) -> None:
    from employment_swap_fixture import MONTH, NEXT_MONTH, coverage_document

    from eii_custodian.conformance.models import RegisterMonth

    request = base_request(tmp_path, months=(MONTH, NEXT_MONTH))
    january, february = request.dependencies.register_months
    emptied = RegisterMonth(february.month, frozenset())
    planted = replace(
        change_row(request, 1, reference_month=NEXT_MONTH, spell_end=None),
        coverage=coverage_document(request.reference_period, (MONTH, NEXT_MONTH)),
        dependencies=replace(request.dependencies, register_months=(january, emptied)),
    )
    assert "WRONG_MONTH" in feed_reasons(planted)


def test_shared_missing_register_snapshot(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    planted = replace(
        request, dependencies=replace(request.dependencies, register_months=())
    )
    assert "MISSING_REGISTER_SNAPSHOT" in feed_reasons(planted)


@pytest.mark.parametrize("length", [8, 11])
@pytest.mark.parametrize("prefixed", [False, True])
@pytest.mark.parametrize("field,kind", [("person_id", "P"), ("establishment_id", "E")])
def test_shared_identifier_digit_refusals(
    tmp_path: Path, length: int, prefixed: bool, field: str, kind: str
) -> None:
    """The digit runs are made here, never written in a file (rule 9)."""
    from eii_custodian.conformance.identifiers import classify

    value = ("1234" * 3)[:length]
    if prefixed:
        value = "SYN-" + kind + "-" + value
    reason = classify(kind, value)
    assert reason is not None
    request = change_row(base_request(tmp_path), 0, **{field: value})
    assert reason in feed_reasons(request)


def test_shared_occupation_quality(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    for index in range(len(request.raw_rows)):
        request = change_row(request, index, occupation_text=None, occupation_code=None)
    assert "QUALITY_SHARE_MISMATCH" in feed_reasons(request)


@pytest.mark.parametrize(
    "plant,reason",
    [
        ("no_list", "NATIONALITY_LIST_ABSENT"),
        ("empty_list", "NATIONALITY_NOT_IN_LIST"),
    ],
)
def test_shared_nationality_list(tmp_path: Path, plant: str, reason: str) -> None:
    from eii_custodian.conformance.models import NationalityList

    supplied = NationalityList() if plant == "no_list" else NationalityList(values=())
    request = replace(base_request(tmp_path), nationality_groups=supplied)
    assert reason in feed_reasons(request)


@pytest.mark.parametrize(
    "plant,reason",
    [
        ("months_empty", "COVERAGE_PERIOD"),
        ("month_other", "COVERAGE_PERIOD"),
        ("status", "COVERAGE_STATUS"),
        ("contract", "COVERAGE_CONTRACT"),
        ("period", "COVERAGE_PERIOD"),
        ("field_missing", "COVERAGE_INVALID"),
        ("gaps_missing", "COVERAGE_INVALID"),
        ("gaps_text", "COVERAGE_INVALID"),
        ("gaps_none", "COVERAGE_INVALID"),
        ("reversed", "PERIOD_REVERSED"),
    ],
)
def test_shared_coverage_and_period(tmp_path: Path, plant: str, reason: str) -> None:
    request = base_request(tmp_path)
    document = dict(request.coverage)
    if plant == "months_empty":
        document["months"] = []
    elif plant == "month_other":
        document["months"] = [{"month": "2026-03", "status": "complete"}]
    elif plant == "status":
        document["months"] = [{"month": "2026-01", "status": "invented"}]
    elif plant == "contract":
        document["contract"] = "wages.v1"
    elif plant == "period":
        document["reference_period"] = "2026-03/2026-03"
    elif plant == "field_missing":
        del document["in_scope"]
    elif plant == "gaps_missing":
        del document["known_gaps"]
    elif plant == "gaps_text":
        document["known_gaps"] = "invented gap"
    elif plant == "gaps_none":
        document["known_gaps"] = None
    planted = replace(request, coverage=document)
    if plant == "reversed":
        planted = replace(request, reference_period="2026-02/2026-01")
    assert reason in feed_reasons(planted)


@pytest.mark.parametrize(
    "plant,reason",
    [
        ("supplied_while_not_drawn", "GENDER_COVERAGE_MISMATCH"),
        ("null_while_drawn", "GENDER_COVERAGE_MISMATCH"),
        ("unconfirmed_code", "GENDER_CODE_UNCONFIRMED"),
        ("no_declaration", "GENDER_DECLARATION_REQUIRED"),
        ("unconfirmed_declaration", "GENDER_DECLARATION_REQUIRED"),
    ],
)
def test_shared_gender_refusals(tmp_path: Path, plant: str, reason: str) -> None:
    from employment_swap_fixture import drawn_request

    request = drawn_request(tmp_path)
    declaration = request.dependencies.gender_declaration
    assert declaration is not None
    if plant == "supplied_while_not_drawn":
        request = replace(
            request,
            dependencies=replace(
                request.dependencies, gender_status="not_drawn", gender_declaration=None
            ),
        )
    elif plant == "null_while_drawn":
        request = change_row(request, 1, gender=None)
    elif plant == "unconfirmed_code":
        request = change_row(request, 1, gender="invented_g9")
    elif plant == "no_declaration":
        request = replace(
            request, dependencies=replace(request.dependencies, gender_declaration=None)
        )
    else:
        request = replace(
            request,
            dependencies=replace(
                request.dependencies,
                gender_declaration=replace(declaration, confirmed=False),
            ),
        )
    assert reason in feed_reasons(request)


def test_shared_gender_state_refusal_writes_no_table(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    planted = replace(
        request,
        dependencies=replace(request.dependencies, gender_status="invented_state"),
    )
    with pytest.raises(ValueError) as caught:
        inject_employment_swap(planted)
    assert caught.value.args == ("GENDER_STATE_INVALID",)
    assert list((planted.output_dir / "bundle").iterdir()) == []
    assert not (planted.output_dir / "adapter_manifest.json").exists()
    assert not planted.link_output.exists()


def _rewrite_table(bundle: Path, text: str) -> None:
    """Replace the table and keep the manifest digest and count true to it."""
    import hashlib
    import json

    table = bundle / "employment_spell.csv"
    table.write_text(text, encoding="utf-8")
    manifest_path = bundle / "feed_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["tables"][0]["sha256"] = hashlib.sha256(table.read_bytes()).hexdigest()
    manifest["tables"][0]["row_count"] = len(text.splitlines()) - 1
    manifest_path.write_text(json.dumps(manifest, sort_keys=True) + "\n")


@pytest.mark.parametrize(
    "plant,reason",
    [
        ("byte", "HASH_MISMATCH"),
        ("row_count", "ROW_COUNT_MISMATCH"),
        ("extra_file", "EXTRA_FILE"),
        ("header_order", "HEADER_MISMATCH"),
        ("header_gone", "HEADER_MISSING"),
        ("sex", "SEX_OR_GENDER_COLUMN"),
        ("age", "SEX_OR_GENDER_COLUMN"),
        ("nationality", "NATIONALITY_COLUMN"),
        ("worksite", "WORKSITE_COLUMN"),
        ("worksite_cell", "WORKSITE_COLUMN"),
        ("worksite_id", "WORKSITE_COLUMN"),
        ("gap_removed", "GENDER_COVERAGE_MISMATCH"),
    ],
)
def test_shared_tamper_after_the_adapter(
    tmp_path: Path, plant: str, reason: str
) -> None:
    """A written bundle changed afterwards is refused by the same checker."""
    import json

    from eii_custodian.conformance.feed import check_feed

    request = base_request(tmp_path)
    bundle = inject_employment_swap(request).bundle
    table = bundle / "employment_spell.csv"
    lines = table.read_text(encoding="utf-8").splitlines()
    if plant == "byte":
        table.write_bytes(table.read_bytes().replace(b"private", b"privatE"))
    elif plant == "row_count":
        manifest = json.loads((bundle / "feed_manifest.json").read_text())
        manifest["tables"][0]["row_count"] += 1
        (bundle / "feed_manifest.json").write_text(json.dumps(manifest))
    elif plant == "extra_file":
        (bundle / "adapter_manifest.json").write_text("{}\n")
    elif plant == "header_order":
        names = lines[0].split(",")
        order = [1, 0, *range(2, len(names))]
        swapped = [",".join(line.split(",")[i] for i in order) for line in lines]
        _rewrite_table(bundle, "\n".join(swapped) + "\n")
    elif plant == "header_gone":
        _rewrite_table(bundle, "\n".join(lines[1:]) + "\n")
    elif plant == "gap_removed":
        coverage = json.loads((bundle / "coverage.json").read_text())
        coverage["known_gaps"] = ["invented gap"]
        (bundle / "coverage.json").write_text(json.dumps(coverage))
    else:
        widened = [lines[0] + "," + plant, *(line + ",INVENTED" for line in lines[1:])]
        _rewrite_table(bundle, "\n".join(widened) + "\n")
    report = check_feed(
        bundle,
        "employment.v1",
        request.register_file,
        request.fc_register_file,
        request.cell_catalogue,
        request.dependencies,
        request.nationality_groups.values,
    )
    assert report.verdict == "refuse"
    assert reason in {entry.reason for entry in report.entries}


@pytest.mark.parametrize(
    "plant,reason",
    [
        ("byte", "HASH_MISMATCH"),
        ("output", "OUTPUT_NOT_EMPTY"),
        ("companion", "MISSING_BUNDLE"),
    ],
)
def test_shared_linker_refusals_pass_through_unchanged(
    tmp_path: Path, plant: str, reason: str
) -> None:
    """A linker refusal leaves the adapter as the linker raised it."""
    from eii_custodian.linkage.refusals import LinkageRefusal

    request = base_request(tmp_path)
    if plant == "byte":
        path = request.bundles["wages.v1"] / "salary_record.csv"
        path.write_bytes(path.read_bytes() + b"\n")
    elif plant == "output":
        request.link_output.mkdir(parents=True)
        (request.link_output / "invented.txt").write_text("invented\n")
    else:
        kept = {
            name: path for name, path in request.bundles.items() if name != "wages.v1"
        }
        request = replace(request, bundles=kept)
    with pytest.raises(LinkageRefusal) as caught:
        inject_employment_swap(request)
    assert caught.value.reason == reason
    assert not (request.output_dir / "adapter_manifest.json").exists()
