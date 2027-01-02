"""S4-T14: an invented employment specimen through the existing checker and linker.

These tests compare two authored specimens. The contract tests also compare
a generated monthly feed. The ceiling is the fixture's own declaration (OI-n2).
"""

import ast
import copy
import itertools
import json
import tempfile
from dataclasses import fields, replace
from pathlib import Path

import pytest
from custodian.tests.test_worldgen_stock import stock_record
from employment_swap_fixture import (
    JOB_KEYS,
    MONTH,
    NEXT_MONTH,
    RESIDENT_KEYS,
    SPELL_KEYS,
    assert_same_bytes,
    assert_swap_invariants,
    base_request,
    baseline,
    change_row,
    comparison_view,
    drawn_request,
    read_header,
    read_rows,
    run_bytes,
    tree_bytes,
)
from hypothesis import given, settings
from hypothesis import strategies as st
from linkage_fixtures import E_A, P_LEAVER, P_STAYER

import eii_custodian.conformance as conformance_package
import eii_custodian.linkage as linkage_package
from eii_custodian.conformance.constants import SYNTHETIC_ADAPTER
from eii_custodian.conformance.coverage_check import GENDER_GAP
from eii_custodian.conformance.feed_hash import feed_sha256
from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.conformance.schema_check import header_names, load_schema
from eii_custodian.worldgen.adapters import employment_swap
from eii_custodian.worldgen.adapters.employment_swap import (
    EmploymentSwapRequest,
    inject_employment_swap,
)
from eii_custodian.worldgen.adapters.residence_swap import SwapRefusal

from .test_swap_no_trace import observed_feed

HEADER = header_names(load_schema("employment.v1", "employment_spell"))
BUNDLE_FILES = ["coverage.json", "employment_spell.csv", "feed_manifest.json"]
LINK_FILES = [
    "linkage_report.json",
    "linked_job_month.csv",
    "linked_resident_month.csv",
]


def test_employment_swap_contract_and_absent_gender(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    result = inject_employment_swap(request)
    assert result.conformance.verdict == "pass"
    assert result.conformance.entries == ()
    table = result.bundle / "employment_spell.csv"
    assert read_header(table) == HEADER
    rows = read_rows(table)
    assert len(rows) == len(request.raw_rows)
    assert [row["gender"] for row in rows] == ["", ""]
    coverage = json.loads((result.bundle / "coverage.json").read_text())
    assert GENDER_GAP == "Employment gender: not drawn"
    assert coverage["known_gaps"] == ["invented gap", "Employment gender: not drawn"]
    assert coverage["months"] == request.coverage["months"]
    assert result.linkage_report.linked_job_months == 2
    assert result.linkage_report.linked_resident_months == 2
    assert read_rows(result.link_output / "linked_job_month.csv")
    assert read_rows(result.link_output / "linked_resident_month.csv")


def test_written_feed_is_the_supplied_cells_in_canonical_order(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    request = replace(request, raw_rows=tuple(reversed(request.raw_rows)))
    result = inject_employment_swap(request)
    written = read_rows(result.bundle / "employment_spell.csv")
    supplied = [{name: row[name] or "" for name in HEADER} for row in request.raw_rows]
    order = sorted(supplied, key=lambda row: tuple(row[name] for name in SPELL_KEYS))
    assert written == order
    assert written != supplied
    assert sorted(path.name for path in result.bundle.iterdir()) == BUNDLE_FILES
    assert sorted(path.name for path in result.link_output.iterdir()) == LINK_FILES
    assert result.adapter_manifest == request.output_dir / "adapter_manifest.json"
    assert result.bundle == request.output_dir / "bundle"
    assert result.link_output == request.link_output


# Spells: every case is linked by the unchanged linker; the adapter merges nothing.


def test_open_spell_from_an_earlier_month_is_linked(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    result = inject_employment_swap(request)
    rows = read_rows(result.bundle / "employment_spell.csv")
    opened = [row for row in rows if row["person_id"] == P_STAYER]
    assert [(row["spell_start"], row["spell_end"]) for row in opened] == [
        ("2025-11-15", "")
    ]
    assert result.linkage_report.merged_spells == 0
    assert result.linkage_report.linked_job_months == 2


def test_overlapping_spells_are_merged_by_the_linker_only(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    overlap = {**request.raw_rows[0], "spell_start": "2025-12-01"}
    planted = replace(request, raw_rows=(*request.raw_rows, overlap))
    result = inject_employment_swap(planted)
    assert len(read_rows(result.bundle / "employment_spell.csv")) == 3
    assert result.linkage_report.merged_spells == 1
    assert result.linkage_report.linked_job_months == 2


def test_identical_spell_repeated_is_absorbed_by_the_linker_only(
    tmp_path: Path,
) -> None:
    request = base_request(tmp_path)
    planted = replace(request, raw_rows=(*request.raw_rows, dict(request.raw_rows[0])))
    result = inject_employment_swap(planted)
    assert len(read_rows(result.bundle / "employment_spell.csv")) == 3
    assert result.linkage_report.merged_spells == 1
    assert result.linkage_report.linked_job_months == 2


def test_the_same_spell_in_two_months_is_no_overlap(tmp_path: Path) -> None:
    request = base_request(tmp_path, months=(MONTH, NEXT_MONTH))
    stayer, leaver = request.raw_rows
    rows = (
        stayer,
        leaver,
        {**stayer, "reference_month": NEXT_MONTH},
        {
            **leaver,
            "reference_month": NEXT_MONTH,
            "spell_start": "2026-02-01",
            "spell_end": None,
        },
    )
    result = inject_employment_swap(replace(request, raw_rows=rows))
    assert result.linkage_report.merged_spells == 0
    assert result.linkage_report.linked_job_months == 4
    assert result.linkage_report.linked_resident_months == 4


# Distinct records: the swap and an independently authored specimen.


def views(tmp_path: Path, request: EmploymentSwapRequest | None = None) -> tuple:
    swap = base_request(tmp_path) if request is None else request
    return (
        comparison_view(inject_employment_swap(baseline(swap))),
        comparison_view(inject_employment_swap(swap)),
    )


@pytest.mark.parametrize("path", ["not_drawn", "drawn"])
def test_swap_and_independent_specimen_same_shape_distinct_records(
    tmp_path: Path, path: str
) -> None:
    request = base_request(tmp_path) if path == "not_drawn" else drawn_request(tmp_path)
    left, right = views(tmp_path, request)
    assert_swap_invariants(left, right)
    assert [row["occupation_text"] for row in left["spells"]] != [
        row["occupation_text"] for row in right["spells"]
    ]
    assert [row["gender"] for row in left["spells"]] == [
        row["gender"] for row in right["spells"]
    ]
    assert (GENDER_GAP in left["coverage"]["known_gaps"]) == (path == "not_drawn")


def expect(label: str, left: dict, right: dict) -> None:
    with pytest.raises(AssertionError) as caught:
        assert_swap_invariants(left, right)
    assert str(caught.value).splitlines()[0] == label


def test_comparison_refuses_equal_records(tmp_path: Path) -> None:
    right = views(tmp_path)[1]
    expect("values", right, copy.deepcopy(right))


def test_comparison_refuses_a_wider_schema(tmp_path: Path) -> None:
    left, right = views(tmp_path)
    for row in right["spells"]:
        row["invented_column"] = "INVENTED"
    expect("schema", left, right)


def test_comparison_refuses_a_reordered_schema(tmp_path: Path) -> None:
    left, right = views(tmp_path)
    right["spells"] = [dict(reversed(list(row.items()))) for row in right["spells"]]
    assert [sorted(row.items()) for row in right["spells"]] == [
        sorted(row.items()) for row in views(tmp_path / "again")[1]["spells"]
    ]
    expect("schema", left, right)


def test_comparison_refuses_a_ragged_row(tmp_path: Path) -> None:
    left, right = views(tmp_path)
    del right["spells"][0]["occupation_code"]
    expect("schema", left, right)


def test_comparison_refuses_a_changed_count(tmp_path: Path) -> None:
    left, right = views(tmp_path)
    right["spells"].append(dict(right["spells"][0]))
    expect("shape", left, right)


@pytest.mark.parametrize("key", SPELL_KEYS)
def test_comparison_refuses_each_changed_grain_key(tmp_path: Path, key: str) -> None:
    left, right = views(tmp_path)
    right["spells"][0][key] = "INVENTED"
    expect("keys", left, right)


@pytest.mark.parametrize("plant", ["exclusion", "month_status", "gap", "scope"])
def test_comparison_refuses_changed_coverage(tmp_path: Path, plant: str) -> None:
    left, right = views(tmp_path)
    if plant == "exclusion":
        right["coverage"]["exclusions"][0]["code"] = "invented_other"
    elif plant == "month_status":
        right["coverage"]["months"][0]["status"] = "incomplete"
    elif plant == "gap":
        right["coverage"]["known_gaps"].remove(GENDER_GAP)
    else:
        right["coverage"]["in_scope"] = "Invented other scope."
    expect("coverage", left, right)


@pytest.mark.parametrize("table", ["jobs", "residents"])
@pytest.mark.parametrize("side", ["left", "right"])
def test_comparison_refuses_empty_linked_output(
    tmp_path: Path, table: str, side: str
) -> None:
    left, right = views(tmp_path)
    (left if side == "left" else right)[table] = []
    expect("nonempty", left, right)


@pytest.mark.parametrize(
    "table,key",
    [("jobs", key) for key in JOB_KEYS] + [("residents", key) for key in RESIDENT_KEYS],
)
def test_comparison_refuses_each_changed_linked_key(
    tmp_path: Path, table: str, key: str
) -> None:
    left, right = views(tmp_path)
    assert key in right[table][0]
    right[table][0][key] = "INVENTED"
    expect("linked-keys", left, right)


@pytest.mark.parametrize(
    "counter", [field.name for field in fields(employment_swap.LinkageReport)]
)
def test_comparison_refuses_each_changed_report_counter(
    tmp_path: Path, counter: str
) -> None:
    left, right = views(tmp_path)
    value = getattr(right["report"], counter)
    changed = (*value, ("INVENTED", 1)) if isinstance(value, tuple) else value + 1
    right["report"] = replace(right["report"], **{counter: changed})
    expect("report", left, right)


# One path (B2): the swap goes through the stages any employment feed goes through.


def recorded(monkeypatch: pytest.MonkeyPatch) -> list[tuple]:
    """Record each stage call and call through to the real, unchanged stage."""
    calls: list[tuple] = []
    for name in ("_write_coverage", "check_feed", "link"):
        real = getattr(employment_swap, name)

        def through(*args: object, _name: str = name, _real=real, **named: object):
            calls.append((_name, (*args, *named.values())))
            return _real(*args, **named)

        monkeypatch.setattr(employment_swap, name, through)
    return calls


def test_adapter_uses_the_shared_stage_objects_themselves() -> None:
    from eii_custodian.conformance import check_feed as exported
    from eii_custodian.conformance.feed import check_feed
    from eii_custodian.linkage.link import link
    from eii_custodian.worldgen.adapters import (
        feed_binding,
        residence_swap,
        wage_swap,
    )

    assert employment_swap.check_feed is check_feed
    assert employment_swap.check_feed is exported
    assert employment_swap.link is link
    assert employment_swap.GENDER_GAP is GENDER_GAP
    assert feed_binding.feed_sha256 is feed_sha256
    for adapter in (employment_swap, residence_swap, wage_swap):
        assert adapter.feed_binding is feed_binding.feed_binding
    assert wage_swap.check_feed is check_feed
    assert wage_swap.link is link
    assert employment_swap.SwapRefusal is residence_swap.SwapRefusal


def test_both_specimens_call_the_same_stages_in_the_same_order(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = recorded(monkeypatch)
    request = base_request(tmp_path)
    for specimen in (baseline(request), request):
        del calls[:]
        result = inject_employment_swap(specimen)
        assert [name for name, _ in calls] == [
            "_write_coverage",
            "check_feed",
            "link",
        ]
        coverage_args, check_args, link_args = (args for _, args in calls)
        staged = coverage_args[0]
        assert staged.name == result.bundle.name
        assert staged.parent.parent == specimen.output_dir
        assert not staged.parent.exists()
        assert coverage_args[2] == "not_drawn"
        assert check_args[:5] == (
            staged,
            "employment.v1",
            specimen.register_file,
            specimen.fc_register_file,
            specimen.cell_catalogue,
        )
        assert check_args[5] is specimen.dependencies
        assert check_args[6] == specimen.nationality_groups.values
        bundles, months, key, output, nationality, work_parent = link_args
        assert bundles == {**specimen.bundles, "employment.v1": staged}
        assert months is specimen.dependencies.register_months
        assert key == specimen.link_key
        assert output.parent == specimen.link_output
        assert not output.exists()
        assert nationality is specimen.nationality_groups
        assert work_parent is specimen.work_parent


def test_a_refused_feed_never_reaches_the_linker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = recorded(monkeypatch)
    request = change_row(base_request(tmp_path), 0, employer_sector="public")
    with pytest.raises(SwapRefusal) as caught:
        inject_employment_swap(request)
    assert caught.value.reason == "FEED_REFUSED"
    assert "DAT-33" in caught.value.rule_ids
    assert [name for name, _ in calls] == ["_write_coverage", "check_feed"]
    assert not request.link_output.exists()
    assert not (request.output_dir / "adapter_manifest.json").exists()


def test_a_guard_refusal_reaches_no_stage(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = recorded(monkeypatch)
    with pytest.raises(SwapRefusal, match=r"^VOLUME_DECLARATION_INVALID$"):
        inject_employment_swap(replace(base_request(tmp_path), row_ceiling=None))
    assert calls == []


def test_the_bundle_carries_no_origin_marker(tmp_path: Path) -> None:
    """Only the fixture's own origin and lineage live beside the bundle."""
    from builders import employment_row, write_bundle

    request = base_request(tmp_path)
    result = inject_employment_swap(request)
    manifest = json.loads((result.bundle / "feed_manifest.json").read_text())
    other = write_bundle(
        tmp_path / "other", "employment.v1", {"employment_spell": [employment_row()]}
    )
    other_manifest = json.loads((other / "feed_manifest.json").read_text())
    assert CONTRACT_MARKERS["employment.v1"].items() <= manifest.items()
    for payload in tree_bytes(result.bundle).values():
        assert request.marker.generator_name.encode() not in payload
        assert request.lineage.fixture_name.encode() not in payload
    assert sorted(manifest) == sorted(other_manifest)
    assert manifest["adapter"] == other_manifest["adapter"] == SYNTHETIC_ADAPTER
    assert sorted(manifest["tables"][0]) == sorted(other_manifest["tables"][0])
    assert sorted(path.name for path in other.iterdir()) == BUNDLE_FILES
    assert manifest["seed"] == request.seed
    assert manifest["produced_at"] == request.produced_at
    assert manifest["reference_period"] == request.reference_period
    beside = json.loads(result.adapter_manifest.read_text())
    assert sorted(beside) == [
        "declarations",
        "feed_sha256",
        "fixture_name",
        "generator_name",
        "generator_version",
        "method",
        "method_version",
        "origin",
        "provenance",
        "seed",
        "tables",
    ]
    assert beside["feed_sha256"] == feed_sha256(result.bundle, "employment.v1")
    assert beside["origin"] == "synthetic"
    assert beside["provenance"] == "Synthetic"
    assert beside["tables"] == {"employment_spell": manifest["tables"][0]["sha256"]}
    assert result.adapter_manifest.parent == result.bundle.parent


def test_changing_origin_names_changes_no_stage_output(tmp_path: Path) -> None:
    first = base_request(tmp_path / "one")
    second = base_request(tmp_path / "two")
    second = replace(
        second,
        marker=replace(
            second.marker, generator_name="invented_other", generator_version="2"
        ),
        lineage=replace(
            second.lineage,
            method="invented_other",
            method_version="2",
            fixture_name="invented_other_fixture",
        ),
    )
    left = inject_employment_swap(first)
    right = inject_employment_swap(second)
    assert_same_bytes(tree_bytes(left.bundle), tree_bytes(right.bundle))
    assert_same_bytes(tree_bytes(left.link_output), tree_bytes(right.link_output))
    assert left.adapter_manifest.read_bytes() != right.adapter_manifest.read_bytes()


ORIGIN_WORDS = (
    "worldgen.adapters",
    "adapter_manifest",
    "generator_name",
    "generator_version",
    "fixture_name",
    "originmarker",
    "swaplineage",
    "swap",
)


def origin_words(sources: dict[str, str]) -> set[tuple[str, str]]:
    """Allow only the contract key definitions and version checks of DAT-173."""
    sources = dict(sources)
    marker = "eii_custodian.conformance/marker.py"
    for declaration in (
        'MARKER_KEYS = ("origin", "generator_name", "generator_version")',
        'and (key != "generator_version" or _VERSION.fullmatch(value) is not None)',
        'if key == "generator_version":',
    ):
        assert sources[marker].count(declaration) == 1
        sources[marker] = sources[marker].replace(declaration, "", 1)
    return {
        (name, word)
        for name, text in sources.items()
        for word in ORIGIN_WORDS
        if word in text.lower()
    }


def shared_stage_sources() -> dict[str, str]:
    sources = {}
    for package in (conformance_package, linkage_package):
        folder = Path(package.__file__).parent
        for path in sorted(folder.rglob("*.py")):
            sources[package.__name__ + "/" + path.relative_to(folder).as_posix()] = (
                path.read_text(encoding="utf-8")
            )
    return sources


def test_shared_stages_hold_no_swap_only_or_generated_only_branch() -> None:
    sources = shared_stage_sources()
    assert "eii_custodian.conformance/feed.py" in sources
    assert "eii_custodian.conformance/rules_employment.py" in sources
    assert "eii_custodian.conformance/coverage_check.py" in sources
    assert "eii_custodian.linkage/link.py" in sources
    assert origin_words(sources) == set()


@pytest.mark.parametrize("word", ORIGIN_WORDS)
@pytest.mark.parametrize(
    "name", ["eii_custodian.linkage/link.py", "eii_custodian.conformance/marker.py"]
)
def test_planted_origin_branch_in_a_shared_stage_is_found(word: str, name: str) -> None:
    sources = shared_stage_sources()
    planted = {**sources, name: sources[name] + f"\nif origin == {word!r}:\n    pass\n"}
    found = origin_words(planted)
    assert (name, word) in found
    assert {file for file, _ in found} == {name}


def stage_reads(source: str) -> set[str]:
    """Request attributes read by the functions that write the feed."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.FunctionDef) and node.name in (
            "_write_bundle",
            "_write_coverage",
            "_canonical",
        ):
            found.update(
                inner.attr
                for inner in ast.walk(node)
                if isinstance(inner, ast.Attribute)
            )
    return found & {"marker", "lineage", "origin", "provenance"}


def test_the_feed_writer_reads_no_origin_or_lineage() -> None:
    source = Path(employment_swap.__file__).read_text(encoding="utf-8")
    assert "_write_bundle" in source
    assert stage_reads(source) == set()
    planted = source.replace(
        '"seed": request.seed,\n        "tables": [',
        '"seed": request.marker.origin,\n        "tables": [',
    )
    assert planted != source
    assert stage_reads(planted) == {"marker", "origin"}


# Gender (decision 0037): supplied cells and nulls pass through; nothing is drawn.


def test_drawn_gender_passes_through_unchanged(tmp_path: Path) -> None:
    request = drawn_request(tmp_path)
    declaration = request.dependencies.gender_declaration
    assert declaration is not None
    supplied = {row["person_id"]: row["gender"] for row in request.raw_rows}
    assert set(supplied.values()) <= set(declaration.codes)
    result = inject_employment_swap(request)
    assert result.conformance.verdict == "pass"
    rows = read_rows(result.bundle / "employment_spell.csv")
    assert {row["person_id"]: row["gender"] for row in rows} == supplied
    coverage = json.loads((result.bundle / "coverage.json").read_text())
    assert coverage["known_gaps"] == ["invented gap"]
    assert coverage["months"] == request.coverage["months"]


def test_gender_is_no_key_join_or_report_value(tmp_path: Path) -> None:
    """Linked outputs are byte-identical with and without gender cells."""
    null = inject_employment_swap(base_request(tmp_path / "null"))
    request = drawn_request(tmp_path / "drawn")
    declaration = request.dependencies.gender_declaration
    assert declaration is not None
    drawn = inject_employment_swap(request)
    assert_same_bytes(tree_bytes(null.link_output), tree_bytes(drawn.link_output))
    for name in ("linked_job_month.csv", "linked_resident_month.csv"):
        assert "gender" not in read_header(drawn.link_output / name)
    assert null.adapter_manifest.read_bytes() != b""
    outside_the_feed = [
        drawn.adapter_manifest.read_text(),
        (drawn.bundle / "feed_manifest.json").read_text(),
        (drawn.bundle / "coverage.json").read_text(),
        *(path.read_text() for path in sorted(drawn.link_output.iterdir())),
        repr(drawn.conformance),
        repr(drawn.linkage_report),
    ]
    for text in outside_the_feed:
        for code in declaration.codes:
            assert code not in text
    assert "gender" not in SPELL_KEYS
    assert "gender" not in employment_swap.SPELL_ORDER
    assert set(employment_swap.SPELL_ORDER) == set(SPELL_KEYS)


def test_swapping_two_gender_cells_moves_no_row(tmp_path: Path) -> None:
    """Order is set by the spell key alone, so a gender cell cannot move a row."""
    request = drawn_request(tmp_path / "one")
    codes = [row["gender"] for row in request.raw_rows]
    other = drawn_request(tmp_path / "two")
    for index, code in enumerate(reversed(codes)):
        other = change_row(other, index, gender=code)
    left = read_rows(inject_employment_swap(request).bundle / "employment_spell.csv")
    right = read_rows(inject_employment_swap(other).bundle / "employment_spell.csv")
    assert [tuple(row[key] for key in SPELL_KEYS) for row in left] == [
        tuple(row[key] for key in SPELL_KEYS) for row in right
    ]
    assert [row["gender"] for row in right] == [
        row["gender"] for row in sorted(other.raw_rows, key=lambda r: r["person_id"])
    ]


@pytest.mark.parametrize("cell", ["\u2028", "\u2029"], ids=["line", "paragraph"])
@pytest.mark.parametrize("status", ["not_drawn", "drawn"])
def test_supplied_gender_separator_is_preserved_and_feed_refused(
    tmp_path: Path, cell: str, status: str
) -> None:
    request = (
        base_request(tmp_path) if status == "not_drawn" else drawn_request(tmp_path)
    )
    request = change_row(change_row(request, 0, gender=cell), 1, gender=None)
    with observed_feed(employment_swap) as seen:
        with pytest.raises(SwapRefusal) as caught:
            inject_employment_swap(request)
    assert not request.output_dir.exists()
    assert caught.value.args == ("FEED_REFUSED",)
    assert caught.value.reason == "FEED_REFUSED"
    assert caught.value.rule_ids == (
        ("DAT-170", "DAT-10")
        if status == "not_drawn"
        else ("DAT-170", "DAT-170", "DAT-10")
    )
    report = seen.report
    assert report.verdict == "refuse"
    assert [
        (entry.rule_id, entry.reason, entry.count, entry.verdict)
        for entry in report.entries
    ] == (
        [
            ("DAT-170", "GENDER_COVERAGE_MISMATCH", 1, "refuse"),
            ("DAT-10", "QUARANTINE_THRESHOLD", 1, "refuse"),
        ]
        if status == "not_drawn"
        else [
            ("DAT-170", "GENDER_CODE_UNCONFIRMED", 1, "refuse"),
            ("DAT-170", "GENDER_COVERAGE_MISMATCH", 1, "refuse"),
            ("DAT-10", "QUARANTINE_THRESHOLD", 1, "refuse"),
        ]
    )
    rows = seen.rows
    assert {row["person_id"]: row["gender"] for row in rows} == {
        P_STAYER: cell,
        P_LEAVER: "",
    }
    assert not request.link_output.exists()


CELL = st.none() | st.text(
    # The shared reader splits lines before parsing CSV records.
    alphabet=st.characters(blacklist_categories=("Cc", "Cs", "Zl", "Zp")),
    max_size=12,
)


@settings(deadline=None)
@given(first=CELL, second=CELL, status=st.sampled_from(["not_drawn", "drawn"]))
def test_property_any_supplied_gender_cell_is_written_as_supplied(
    first: str | None, second: str | None, status: str
) -> None:
    """Refused or passed, the cell on disk is the supplied text: never recoded."""
    with tempfile.TemporaryDirectory() as folder:
        request = drawn_request(Path(folder))
        if status == "not_drawn":
            request = replace(
                request,
                dependencies=replace(
                    request.dependencies,
                    gender_status="not_drawn",
                    gender_declaration=None,
                ),
            )
        request = change_row(change_row(request, 0, gender=first), 1, gender=second)
        declaration = request.dependencies.gender_declaration
        codes = () if declaration is None else declaration.codes
        valid = all(
            (cell in codes) if status == "drawn" else not cell
            for cell in (first, second)
        )
        if valid:
            result = inject_employment_swap(request)
            assert result.conformance.verdict == "pass"
            rows = read_rows(result.bundle / "employment_spell.csv")
        else:
            with observed_feed(employment_swap) as seen:
                with pytest.raises(SwapRefusal) as caught:
                    inject_employment_swap(request)
            assert caught.value.args == ("FEED_REFUSED",)
            assert "DAT-170" in caught.value.rule_ids
            assert not request.link_output.exists()
            assert not request.output_dir.exists()
            rows = seen.rows
        assert {row["person_id"]: row["gender"] for row in rows} == {
            P_STAYER: first or "",
            P_LEAVER: second or "",
        }


PERSON_ATTRIBUTES = {"gender", "sex", "age", "age_band", "nationality"}
FORBIDDEN_MODULES = ("random", "secrets", "numpy", "eii_custodian.worldgen.employment")
FORBIDDEN_NAMES = ("draw_gender", "prepare_gender", "stream", "nationality", "age")


def draw_reach(source: str) -> set[str]:
    """Anything in a source that could draw, impute or recode a cell."""
    found: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        modules: list[str] = []
        if isinstance(node, ast.Import):
            modules = [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            modules = [node.module or ""]
            found.update(
                alias.name for alias in node.names if alias.name in FORBIDDEN_NAMES
            )
        for module in modules:
            for banned in FORBIDDEN_MODULES:
                if module == banned or module.startswith(banned + "."):
                    found.add(banned)
        if isinstance(node, ast.Name) and node.id in FORBIDDEN_NAMES:
            found.add(node.id)
        if isinstance(node, ast.Constant) and node.value in (
            "gender",
            "nationality_group",
            "age",
            "age_band",
        ):
            found.add(node.value)
    return found


def test_the_adapter_can_draw_impute_or_recode_nothing() -> None:
    """It names no gender, nationality or age field and imports no draw."""
    source = Path(employment_swap.__file__).read_text(encoding="utf-8")
    # The free-text guard shares exactly the two residence length constants.
    lengths = """from eii_custodian.worldgen.employment.constants import (
    BARE_EIGHT_LENGTH,
    BARE_ELEVEN_LENGTH,
)"""
    assert source.count(lengths) == 1
    assert draw_reach(source.replace(lengths, "", 1)) == set()


@pytest.mark.parametrize(
    "plant,found",
    [
        ("import random\n", "random"),
        ("from random import Random\n", "random"),
        ("import numpy.random\n", "numpy"),
        ("import secrets\n", "secrets"),
        (
            "from eii_custodian.worldgen.employment.gender import draw_gender\n",
            "draw_gender",
        ),
        (
            "from eii_custodian.worldgen.employment.streams import stream\n",
            "eii_custodian.worldgen.employment",
        ),
        ('def _impute(row):\n    row["gender"] = "invented_g1"\n', "gender"),
        (
            'def _recode(row):\n    return row["nationality_group"]\n',
            "nationality_group",
        ),
        ('def _add(row):\n    row["age_band"] = ""\n', "age_band"),
    ],
)
def test_a_planted_draw_or_recode_in_the_adapter_is_found(
    plant: str, found: str
) -> None:
    source = Path(employment_swap.__file__).read_text(encoding="utf-8")
    assert found in draw_reach(source + "\n\n" + plant)


def test_no_nationality_or_age_field_is_added(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    result = inject_employment_swap(request)
    header = read_header(result.bundle / "employment_spell.csv")
    assert header == HEADER
    assert [name for name in header if "nationality" in name] == ["nationality_group"]
    assert PERSON_ATTRIBUTES & set(header) == {"gender"}
    rows = read_rows(result.bundle / "employment_spell.csv")
    assert sorted(row["nationality_group"] for row in rows) == sorted(
        str(row["nationality_group"]) for row in request.raw_rows
    )
    for name in ("linked_job_month.csv", "linked_resident_month.csv"):
        linked = read_header(result.link_output / name)
        assert PERSON_ATTRIBUTES & set(linked) == set()


# Repeatability (B6): byte-exact, on both gender paths, with a planted change.


def stock_bytes(directory: Path, path: str) -> dict[str, bytes]:
    """One independent December stock build; every file it wrote, as bytes."""
    from custodian.tests.test_worldgen_stock import stock_inputs
    from custodian.tests.worldgen.test_employment_gender import invented_gender

    from eii_custodian.worldgen.employment.stock import build_december_stock

    directory.mkdir(parents=True)
    extra = {}
    sums = None
    if path == "drawn":
        state, declaration = invented_gender(directory / "gender")
        extra = {"gender": state, "gender_declaration": declaration}
        sums = {"gender_mix": state.table.sha256}
    destination = directory / "stock"
    result = build_december_stock(
        *stock_inputs(directory),
        seed="SYN-seed",
        destination=destination,
        **extra,
        input_record=stock_record(stock_inputs(directory)[1], sums),
    )
    assert result.sidecar["gender"]["status"] == path
    assert all((row["gender"] == "") == (path == "not_drawn") for row in result.stock)
    return tree_bytes(destination)


def adapter_bytes(directory: Path, path: str) -> dict[str, bytes]:
    """One independent adapter run; feed, coverage, manifests and linked files."""
    request = (
        base_request(directory) if path == "not_drawn" else drawn_request(directory)
    )
    files = run_bytes(inject_employment_swap(request))
    assert sorted(files) == ["link/" + name for name in LINK_FILES] + [
        "swap/adapter_manifest.json"
    ] + ["swap/bundle/" + name for name in BUNDLE_FILES]
    return files


@pytest.mark.parametrize("path", ["not_drawn", "drawn"])
def test_repeated_independent_stock_builds_are_byte_identical(
    tmp_path: Path, path: str
) -> None:
    first = stock_bytes(tmp_path / "one", path)
    second = stock_bytes(tmp_path / "two", path)
    assert len(first) > 1
    assert_same_bytes(first, second)


@pytest.mark.parametrize("path", ["not_drawn", "drawn"])
def test_repeated_independent_adapter_runs_are_byte_identical(
    tmp_path: Path, path: str
) -> None:
    first = adapter_bytes(tmp_path / "one", path)
    second = adapter_bytes(tmp_path / "two", path)
    assert_same_bytes(first, second)


def test_the_two_gender_paths_do_not_write_the_same_feed(tmp_path: Path) -> None:
    null = adapter_bytes(tmp_path / "null", "not_drawn")
    drawn = adapter_bytes(tmp_path / "drawn", "drawn")
    with pytest.raises(AssertionError, match="bytes"):
        assert_same_bytes(null, drawn)
    with pytest.raises(AssertionError, match="bytes"):
        assert_same_bytes(
            stock_bytes(tmp_path / "s-null", "not_drawn"),
            stock_bytes(tmp_path / "s-drawn", "drawn"),
        )


@settings(deadline=None)
@given(order=st.permutations(range(4)))
def test_property_row_order_supplied_never_changes_a_byte(order: list[int]) -> None:
    with tempfile.TemporaryDirectory() as folder:
        request = base_request(Path(folder) / "one")
        extra = (
            {**request.raw_rows[0], "spell_start": "2025-12-01"},
            {**request.raw_rows[1], "spell_start": "2026-01-10"},
        )
        rows = (*request.raw_rows, *extra)
        first = replace(request, raw_rows=rows)
        second = replace(
            base_request(Path(folder) / "two"),
            raw_rows=tuple(rows[index] for index in order),
        )
        assert_same_bytes(
            run_bytes(inject_employment_swap(first)),
            run_bytes(inject_employment_swap(second)),
        )


def flip_one_byte(payload: bytes, position: int) -> bytes:
    changed = bytearray(payload)
    changed[position] ^= 1
    return bytes(changed)


@pytest.mark.parametrize("path", ["not_drawn", "drawn"])
@pytest.mark.parametrize("kind", ["stock", "adapter"])
def test_one_planted_byte_in_any_file_is_detected(
    tmp_path: Path, path: str, kind: str
) -> None:
    build = stock_bytes if kind == "stock" else adapter_bytes
    first = build(tmp_path / "one", path)
    second = build(tmp_path / "two", path)
    assert_same_bytes(first, second)
    for name, position in itertools.product(sorted(second), (0, -1)):
        planted = {**second, name: flip_one_byte(second[name], position)}
        assert len(planted[name]) == len(second[name])
        with pytest.raises(AssertionError) as caught:
            assert_same_bytes(first, planted)
        assert str(caught.value).splitlines()[0] == "bytes"


def test_a_missing_or_extra_file_is_detected(tmp_path: Path) -> None:
    first = adapter_bytes(tmp_path / "one", "not_drawn")
    second = adapter_bytes(tmp_path / "two", "not_drawn")
    missing = {name: data for name, data in second.items() if "report" not in name}
    with pytest.raises(AssertionError, match="files"):
        assert_same_bytes(first, missing)
    with pytest.raises(AssertionError, match="files"):
        assert_same_bytes(first, {**second, "swap/invented.txt": b"invented"})
    with pytest.raises(AssertionError, match="empty"):
        assert_same_bytes({}, {})


def test_one_planted_byte_on_disk_is_detected(tmp_path: Path) -> None:
    first = inject_employment_swap(base_request(tmp_path / "one"))
    second = inject_employment_swap(base_request(tmp_path / "two"))
    assert_same_bytes(run_bytes(first), run_bytes(second))
    table = second.bundle / "employment_spell.csv"
    table.write_bytes(flip_one_byte(table.read_bytes(), -2))
    with pytest.raises(AssertionError, match="bytes"):
        assert_same_bytes(run_bytes(first), run_bytes(second))


def test_seed_and_declared_time_reach_the_bytes(tmp_path: Path) -> None:
    """Nothing is read from a clock: the declared values are the only source."""
    base = adapter_bytes(tmp_path / "one", "not_drawn")
    for index, change in enumerate(
        ({"seed": "invented-other-seed"}, {"produced_at": "2026-03-01T00:00:00Z"})
    ):
        request = replace(base_request(tmp_path / f"other{index}"), **change)
        other = run_bytes(inject_employment_swap(request))
        assert (
            other["swap/bundle/feed_manifest.json"]
            != (base["swap/bundle/feed_manifest.json"])
        )
        assert (
            other["swap/bundle/employment_spell.csv"]
            == (base["swap/bundle/employment_spell.csv"])
        )
    assert E_A.encode() in base["swap/bundle/employment_spell.csv"]
