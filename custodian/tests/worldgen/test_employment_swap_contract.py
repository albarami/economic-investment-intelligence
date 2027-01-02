"""Employment swap against the current coverage, marker and monthly feed contracts."""

import calendar
import json
from dataclasses import replace
from pathlib import Path

import pytest
from custodian.tests.worldgen.test_month_feed import registers, write
from custodian.tests.worldgen.test_month_spells import DEFAULT, GROUPS, SEED, world
from employment_swap_fixture import (
    MARKERS,
    assert_same_bytes,
    base_request,
    change_row,
    drawn_request,
    read_rows,
    tree_bytes,
)
from feed_builders import activity, establishment, legal_entity, residence_row
from linkage_fixtures import link_work, salary_file, salary_record, spell, write_feeds

from eii_custodian.conformance.coverage_check import GENDER_GAP
from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.feed_hash import feed_sha256
from eii_custodian.conformance.marker import bundle_evidence
from eii_custodian.conformance.models import NationalityList
from eii_custodian.linkage.link import link
from eii_custodian.worldgen.adapters.employment_swap import (
    CONTRACT,
    _write_bundle,
    inject_employment_swap,
)
from eii_custodian.worldgen.adapters.residence_swap import compare_generated_and_swap
from eii_custodian.worldgen.employment.spells import derive_spells

from .test_employment_swap_plants import feed_reasons, nothing_written, refused


@pytest.mark.parametrize("make", [base_request, drawn_request])
def test_written_bundle_passes_the_ordinary_checker(tmp_path: Path, make) -> None:
    request = make(tmp_path)
    bundle = _write_bundle(request)
    report = check_feed(
        bundle,
        CONTRACT,
        request.register_file,
        request.fc_register_file,
        request.cell_catalogue,
        request.dependencies,
        request.nationality_groups.values,
    )
    assert report.verdict == "pass", report.text()


def test_contract_markers_cover_each_independent_level(tmp_path: Path) -> None:
    result = inject_employment_swap(base_request(tmp_path))
    evidence = bundle_evidence(result.bundle, CONTRACT)
    assert evidence is not None and not evidence["empty_tables"]
    root = evidence["bundle"]
    (file,) = root["files"]
    (table,) = file["tables"]
    assert len(table["records"]) == 2
    for level in (root, evidence["coverage"], file, table, *table["records"]):
        assert MARKERS.items() <= level.items()


@pytest.mark.parametrize("level", ["row", "coverage"])
def test_supplied_conflicting_marker_reaches_conformance(
    tmp_path: Path, level: str
) -> None:
    request = base_request(tmp_path)
    if level == "row":
        request = change_row(request, origin="simulated")
    else:
        request = replace(request, coverage={**request.coverage, "origin": "simulated"})
    assert "MARKER_DIFFERS" in feed_reasons(request)


def test_adapter_binds_the_verified_feed_hash(tmp_path: Path) -> None:
    result = inject_employment_swap(base_request(tmp_path))
    adapter = json.loads(result.adapter_manifest.read_bytes())
    assert adapter.get("feed_sha256") == feed_sha256(result.bundle, CONTRACT)
    assert adapter["feed_sha256"] != adapter["tables"]["employment_spell"]


def test_absent_gender_gap_is_added_once_without_mutating_input(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    gaps = ["invented gap", GENDER_GAP]
    for supplied in (gaps[:1], gaps.copy()):
        source = supplied.copy()
        request = replace(
            request,
            coverage={**request.coverage, "known_gaps": supplied},
            output_dir=tmp_path / f"swap-{len(source)}",
            link_output=tmp_path / f"link-{len(source)}",
        )
        result = inject_employment_swap(request)
        coverage = json.loads((result.bundle / "coverage.json").read_bytes())
        assert coverage["known_gaps"] == gaps
        assert supplied == source


def test_drawn_feed_cannot_claim_a_gender_gap(tmp_path: Path) -> None:
    request = drawn_request(tmp_path)
    coverage = {**request.coverage, "known_gaps": ["invented gap", GENDER_GAP]}
    assert feed_reasons(replace(request, coverage=coverage)) == {
        "GENDER_COVERAGE_MISMATCH"
    }


@pytest.mark.parametrize(
    "initial,expected",
    [
        ("drawn", {"GENDER_COVERAGE_MISMATCH", "QUARANTINE_THRESHOLD"}),
        ("not_drawn", {"GENDER_DECLARATION_REQUIRED"}),
    ],
)
def test_reverse_only_gender_status(
    tmp_path: Path, initial: str, expected: set[str]
) -> None:
    make = drawn_request if initial == "drawn" else base_request
    request = make(tmp_path)
    assert request.dependencies.gender_status == initial
    control = replace(
        request, output_dir=tmp_path / "control", link_output=tmp_path / "linked"
    )
    assert inject_employment_swap(control).conformance.verdict == "pass"
    status = "drawn" if initial == "not_drawn" else "not_drawn"
    changed = replace(request.dependencies, gender_status=status)
    assert feed_reasons(replace(request, dependencies=changed)) == expected


def test_companions_are_unchanged_by_supplied_gender(tmp_path: Path) -> None:
    request = drawn_request(tmp_path)
    before = {name: tree_bytes(folder) for name, folder in request.bundles.items()}
    assert inject_employment_swap(request).conformance.verdict == "pass"
    for name, folder in request.bundles.items():
        assert_same_bytes(before[name], tree_bytes(folder))


def test_non_mapping_with_valid_cells_is_refused(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    first, second = request.raw_rows

    class PretendRow:
        """Expose all the cells without implementing the mapping contract."""

        __iter__ = first.__iter__
        __getitem__ = first.__getitem__
        get = first.get
        values = first.values

    planted = replace(request, raw_rows=(PretendRow(), second))
    refused(planted, "RAW_FIELD_REJECTED")
    nothing_written(planted)


def test_unknown_field_cannot_replace_an_optional_column(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    first, second = request.raw_rows
    row = dict(second)
    row["unexpected"] = row.pop("gender")
    planted = replace(request, raw_rows=(first, row))
    refused(planted, "RAW_FIELD_REJECTED")
    nothing_written(planted)


@pytest.mark.parametrize("digit", ["4", "٤"])
@pytest.mark.parametrize("length", [7, 8, 9, 10, 11, 12])
def test_occupation_text_checks_whole_digit_runs(
    tmp_path: Path, digit: str, length: int
) -> None:
    title = "invented 1-" + digit * length + "-2"
    request = change_row(base_request(tmp_path), occupation_text=title)
    if length in (8, 11):
        refused(request, "OCCUPATION_DIGIT_RUN")
        nothing_written(request)
    else:
        result = inject_employment_swap(request)
        written = read_rows(result.bundle / "employment_spell.csv")
        assert written[0]["occupation_text"] == title


def monthly_request(tmp_path: Path):
    """Pair one generated worker with separately authored monthly inputs."""
    stock, companies = world(1, late=0, employers=1)
    walk = derive_spells(stock, companies, DEFAULT, GROUPS, seed=SEED)
    generated = write(walk, tmp_path)
    assert generated.report.verdict == "pass"
    original = tmp_path / "feed"
    months = registers(walk)
    assert len(months) == 24
    worker = stock.stock[0]
    person, site = worker["person_id"], worker["establishment_id"]
    # A separately authored spell spans the same months with another title.
    rows = [
        {
            **MARKERS,
            **spell(
                snapshot.month,
                person,
                site,
                start="2024-01-01",
                occupation="",
                nationality=worker["nationality_group"],
            ),
            "worksite_basis": "unknown",
        }
        for snapshot in months
    ]
    dates = [
        f"{year}-{month:02d}-{calendar.monthrange(year, month)[1]}"
        for year in (2024, 2025)
        for month in range(1, 13)
    ]
    period = "2024-01/2025-12"
    companions = write_feeds(
        tmp_path / "monthly",
        legal=[legal_entity(day) for day in dates],
        sites=[establishment(day, establishment_id=site) for day in dates],
        activities=[activity(day, establishment_id=site) for day in dates],
        files=[
            salary_file(i, site, month.month, "3000.00", "1")
            for i, month in enumerate(months, 1)
        ],
        records=[salary_record(i, "1", person) for i in range(1, 25)],
        homes=[residence_row(day, person_id=person) for day in dates],
        spells=rows,
        period=period,
    )
    base = base_request(tmp_path)
    request = replace(
        base,
        raw_rows=tuple(rows),
        row_ceiling=24,
        seed=SEED,
        bundles={**companions, CONTRACT: original},
        reference_period=period,
        coverage=json.loads((original / "coverage.json").read_bytes()),
        dependencies=replace(base.dependencies, register_months=months),
        nationality_groups=NationalityList(values=GROUPS.keys),
    )
    return request, generated, original


def test_generated_monthly_feed_and_swap_share_shape_and_linkage(
    tmp_path: Path,
) -> None:
    request, generated, original = monthly_request(tmp_path)
    months = request.dependencies.register_months
    linked = tmp_path / "generated-link"
    report = link(
        request.bundles,
        months,
        request.link_key,
        linked,
        request.nationality_groups,
        work_parent=link_work(linked),
    )
    assert report.linked_job_months == report.linked_resident_months == 24
    result = inject_employment_swap(request)
    assert result.conformance == generated.report
    assert result.linkage_report == report
    assert_same_bytes(tree_bytes(linked), tree_bytes(result.link_output))
    assert sorted(tree_bytes(original)) == sorted(tree_bytes(result.bundle))
    comparison = compare_generated_and_swap(
        read_rows(original / "employment_spell.csv"),
        read_rows(result.bundle / "employment_spell.csv"),
    )
    assert comparison.same_schema
    assert comparison.same_shape
    assert comparison.records_differ
    for name in ("feed_manifest.json", "coverage.json"):
        source = json.loads((original / name).read_bytes())
        swapped = json.loads((result.bundle / name).read_bytes())
        assert source.keys() == swapped.keys()
        if name == "coverage.json":
            assert swapped == source
        else:
            assert source["tables"][0].keys() == swapped["tables"][0].keys()
