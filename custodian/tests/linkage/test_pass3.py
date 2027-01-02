"""Plants for the third pass of the linkage (S4-T03, Part A1)."""

import ast
import hashlib
import json
from datetime import date
from pathlib import Path

import pytest
from linkage_fixtures import (
    E_A,
    INVENTED_LINK_KEY,
    P_STAYER,
    WORKER_NATIONALITIES,
    link_work,
    one_establishment_world,
    spell,
)

from eii_custodian.linkage import LinkageRefusal, guard, link
from eii_custodian.linkage.link_report import LinkageReport
from eii_custodian.linkage.publish import OUTPUT_NAMES, write_outputs
from eii_custodian.linkage.refusals import REASONS
from eii_custodian.linkage.spells import covers_month

TOKEN = "ab" * 32
OUTSIDE = "linkage refusal reason is outside the closed set"
JOB_HEADER = (
    "month",
    "person_token",
    "group_token",
    "legal_entity_token",
    "establishment_token",
    "registered_cell",
    "occupation_code",
    "nationality_group",
    "net_salary",
    "basic_salary",
    "extra_income",
    "deductions",
    "working_days",
    "wage_status",
)
RESIDENT_HEADER = (
    "month",
    "person_token",
    "residence_cell",
    "cell_status",
    "housing_class",
    "group_token",
    "establishment_token",
    "net_salary",
)


def _job(**overrides: str) -> dict[str, str]:
    row = {
        "month": "2026-01",
        "person_token": TOKEN,
        "group_token": TOKEN,
        "legal_entity_token": TOKEN,
        "establishment_token": TOKEN,
        "registered_cell": "42",
        "occupation_code": "1111",
        "nationality_group": "invented_group_alpha",
        "net_salary": "1.00",
        "basic_salary": "1.00",
        "extra_income": "0.00",
        "deductions": "0.00",
        "working_days": "20",
        "wage_status": "linked",
    }
    row.update(overrides)
    return row


def _guard(job_rows: list[dict[str, str]], seen: frozenset[str]) -> None:
    guard(
        JOB_HEADER,
        job_rows,
        RESIDENT_HEADER,
        [],
        seen,
        frozenset(),
        WORKER_NATIONALITIES,
    )


def _reason(
    tmp_path: Path, bundles: dict[str, Path], structure: tuple[object, ...]
) -> str:
    output = tmp_path / "out"
    output.mkdir()
    with pytest.raises(LinkageRefusal) as caught:
        link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            work_parent=link_work(output),
        )
    return caught.value.reason


def _set_hash(bundle: Path, file_name: str) -> None:
    path = bundle / file_name
    manifest_path = bundle / "feed_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    for item in manifest["tables"]:
        if item["file"] == file_name:
            item["sha256"] = digest
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")


def _reference_loop(value: str, bodies: frozenset[str]) -> bool:
    """The containment loop this pass replaces. It is the reference, not the guard."""
    folded = value.casefold()
    return any(body.casefold() in folded for body in bodies)


def test_window_lookup_matches_the_body_loop_on_invented_cells() -> None:
    """Window lookup and the old loop agree on invented cells and bodies."""
    from eii_custodian.linkage.guard import contains_body

    bodies = frozenset({"AbC", "zz", "longerbody", "abcdef", ""})
    cells = (
        "",
        "abc",
        "zz",
        "ZZ",
        "xxabcdefyy",
        "LONGERBODY",
        "no-match-here",
        "aaa",
        "abcdef",
        "ab" * 32,
        "prefix longerbody suffix",
        "short",
    )
    for cell in cells:
        assert contains_body(cell, bodies) is _reference_loop(cell, bodies)
    without_empty = frozenset({"abcdef", "Q"})
    for cell in cells:
        assert contains_body(cell, without_empty) is _reference_loop(
            cell, without_empty
        )


def test_body_inside_a_non_token_cell_is_still_refused() -> None:
    """A body inside a longer non-token cell still refuses."""
    seen = "SYN-E-ABCDEF"
    body = "abcdef"
    with pytest.raises(LinkageRefusal) as caught:
        _guard([_job(nationality_group=f"xx{body}yy")], frozenset({seen}))
    assert caught.value.reason == "RAW_IDENTIFIER"


def test_token_that_contains_a_body_passes() -> None:
    """A well-formed token that contains a body by construction passes."""
    seen = "SYN-E-ABCDEF"
    token = ("ab" * 29) + "abcdef"
    assert len(token) == 64
    assert "abcdef" in token
    _guard([_job(person_token=token)], frozenset({seen}))


def test_token_that_is_not_64_hexadecimal_characters_is_refused() -> None:
    """A token column cell that is not 64 hexadecimal characters still refuses."""
    with pytest.raises(LinkageRefusal) as caught:
        _guard([_job(person_token="abc")], frozenset())
    assert caught.value.reason == "TOKEN_LENGTH"


def test_seen_value_not_of_the_three_part_form_is_refused() -> None:
    """A cell equal to a seen value refuses when that value is not SYN-K-BODY."""
    raw = "aaaa-bbbb-cccc-dddd"
    for cell in (raw.upper(), raw):
        with pytest.raises(LinkageRefusal) as caught:
            _guard([_job(nationality_group=cell)], frozenset({raw}))
        assert caught.value.reason == "RAW_IDENTIFIER"


def test_seen_value_on_an_integer_column_is_refused() -> None:
    """Equality with a seen identifier refuses on every column, including an integer."""
    raw = "quiet-nomark"
    with pytest.raises(LinkageRefusal) as caught:
        _guard([_job(working_days="QUIET-NOMARK")], frozenset({raw}))
    assert caught.value.reason == "RAW_IDENTIFIER"


def test_body_of_a_four_part_value_is_refused() -> None:
    """The third segment of a four-part identifier refuses inside a non-token cell."""
    four = "SYN-E-ABCDEF-EXTRA"
    body = "abcdef"
    assert "syn-" not in body
    with pytest.raises(LinkageRefusal) as caught:
        _guard([_job(nationality_group=f"xx{body}yy")], frozenset({four}))
    assert caught.value.reason == "RAW_IDENTIFIER"


def test_normalised_seen_value_is_refused_when_the_cell_differs_in_case() -> None:
    """Raw and normalised forms refuse, both case-folded."""
    raw = "  quiet nomark  "
    for cell in ("  QUIET NOMARK  ", "QUIETNOMARK"):
        with pytest.raises(LinkageRefusal) as caught:
            _guard([_job(nationality_group=cell)], frozenset({raw}))
        assert caught.value.reason == "RAW_IDENTIFIER"


def _removed_last_day(month: str) -> str:
    """The hand-written calendar this pass removes, kept here as the reference."""
    year = int(month[:4])
    mon = int(month[5:7])
    leap = year % 4 == 0 and (year % 100 != 0 or year % 400 == 0)
    days = (0, 31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)
    day = 29 if mon == 2 and leap else days[mon]
    return f"{month}-{day:02d}"


def _removed_covers(start: str, end: str | None, month: str) -> bool:
    if start > _removed_last_day(month):
        return False
    return not (end is not None and end < f"{month}-01")


def test_open_month_matches_the_removed_calendar_on_invented_dates() -> None:
    """The seven-character rule matches the removed calendar on invented dates."""
    cases = (
        ("2026-01-31", None, "2026-01"),
        ("2026-02-01", None, "2026-01"),
        ("2026-01-01", "2026-01-31", "2026-02"),
        ("2026-01-15", "2026-02-01", "2026-02"),
        ("2024-02-29", None, "2024-02"),
        ("2024-03-01", None, "2024-02"),
        ("2024-02-01", "2024-02-29", "2024-02"),
        ("2026-02-28", None, "2026-02"),
        ("2026-03-01", None, "2026-02"),
        ("2026-02-01", "2026-02-28", "2026-02"),
        ("1900-02-28", None, "1900-02"),
        ("1900-03-01", None, "1900-02"),
        ("2000-02-29", None, "2000-02"),
        ("2000-02-01", "2000-02-29", "2000-02"),
    )
    for start, end, month in cases:
        assert covers_month(start, end, month) is _removed_covers(start, end, month)
        date.fromisoformat(start)
        date.fromisoformat(f"{month}-01")


def test_thirteenth_month_is_refused() -> None:
    """A reference month the calendar does not have refuses by PERIOD_SHAPE."""
    with pytest.raises(LinkageRefusal) as caught:
        covers_month("2026-01-01", None, "2026-13")
    assert caught.value.reason == "PERIOD_SHAPE"


def test_impossible_date_is_refused() -> None:
    """A date the calendar does not have refuses by PERIOD_SHAPE."""
    with pytest.raises(LinkageRefusal) as caught:
        covers_month("2026-02-31", None, "2026-02")
    assert caught.value.reason == "PERIOD_SHAPE"


def test_overlapping_rows_outside_their_month_are_not_a_merged_spell(
    tmp_path: Path,
) -> None:
    """Two overlapping rows that are both outside their month are not a merge."""
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        spells=[
            spell(
                "2026-01",
                P_STAYER,
                E_A,
                start="2025-01-01",
                end="2025-06-30",
            ),
            spell(
                "2026-01",
                P_STAYER,
                E_A,
                start="2025-03-01",
                end="2025-08-31",
                occupation="2222",
            ),
        ],
    )
    output = tmp_path / "out"
    report = link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        output,
        WORKER_NATIONALITIES,
        work_parent=link_work(output),
    )
    assert report.merged_spells == 0
    assert dict(report.unlinked)["MONTH_OUTSIDE_SPELL"] == 2


def _report() -> LinkageReport:
    return LinkageReport(0, 0, (), 0, 0, 0, 0)


def test_rename_failure_on_the_second_file_leaves_none_of_the_three_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A publish that fails on the second file leaves none of the three names."""
    import os

    calls = {"n": 0}
    real = os.link

    def fail_second(source: str, destination: str) -> None:
        calls["n"] += 1
        if calls["n"] == 2:
            raise OSError("invented rename failure")
        real(source, destination)

    monkeypatch.setattr(os, "link", fail_second)
    output = tmp_path / "out"
    with pytest.raises(LinkageRefusal) as caught:
        write_outputs(
            output, ("month",), [{"month": "2026-01"}], ("month",), [], _report()
        )
    assert caught.value.reason == "IO_FAILURE"
    assert "invented rename failure" not in str(caught.value)
    for name in OUTPUT_NAMES:
        assert not (output / name).exists()


def test_rename_failure_that_is_not_an_oserror_leaves_none_of_the_three_names(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A publish that fails with a non-OSError leaves none of the three names."""
    import os

    calls = {"n": 0}
    real = os.link

    def fail_second(source: str, destination: str) -> None:
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("invented rename failure")
        real(source, destination)

    monkeypatch.setattr(os, "link", fail_second)
    output = tmp_path / "out"
    with pytest.raises(RuntimeError, match="invented rename failure"):
        write_outputs(
            output, ("month",), [{"month": "2026-01"}], ("month",), [], _report()
        )
    for name in OUTPUT_NAMES:
        assert not (output / name).exists()


def test_long_row_is_refused(tmp_path: Path) -> None:
    """A data row longer than its header is ROW_SHAPE."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    path = bundles["wages.v1"] / "salary_record.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[-1] = lines[-1] + ",extra"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _set_hash(bundles["wages.v1"], "salary_record.csv")
    assert _reason(tmp_path, bundles, structure) == "ROW_SHAPE"


def test_empty_table_file_is_refused(tmp_path: Path) -> None:
    """A table file with no header and no row is ROW_SHAPE."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    path = bundles["wages.v1"] / "salary_record.csv"
    path.write_text("", encoding="utf-8")
    _set_hash(bundles["wages.v1"], "salary_record.csv")
    assert _reason(tmp_path, bundles, structure) == "ROW_SHAPE"


def test_blank_line_is_refused(tmp_path: Path) -> None:
    """A blank line is an empty record, shorter than the header, so it is ROW_SHAPE."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    path = bundles["wages.v1"] / "salary_record.csv"
    text = path.read_text(encoding="utf-8")
    path.write_text(text + "\n", encoding="utf-8")
    _set_hash(bundles["wages.v1"], "salary_record.csv")
    assert _reason(tmp_path, bundles, structure) == "ROW_SHAPE"


def test_linkage_refusal_rejects_a_reason_outside_the_closed_set() -> None:
    """A reason outside REASONS is a programming error, not a silent fallback."""
    with pytest.raises(ValueError) as caught:
        LinkageRefusal("NOT_A_REASON")
    assert str(caught.value) == OUTSIDE


def _forwarded_index(function: ast.FunctionDef) -> int | None:
    params = [arg.arg for arg in function.args.args]
    for node in ast.walk(function):
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
            continue
        if node.func.id != "LinkageRefusal" or not node.args:
            continue
        if isinstance(node.args[0], ast.Name) and node.args[0].id in params:
            return params.index(node.args[0].id)
    return None


def _raised_literals(root: Path) -> set[str]:
    found: set[str] = set()
    for path in sorted(root.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        forwarded: dict[str, int] = {}
        for node in tree.body:
            if isinstance(node, ast.FunctionDef):
                index = _forwarded_index(node)
                if index is not None:
                    forwarded[node.name] = index
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
                continue
            if node.func.id == "LinkageRefusal" and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    found.add(arg.value)
            if node.func.id in forwarded:
                index = forwarded[node.func.id]
                if len(node.args) > index and isinstance(
                    node.args[index], ast.Constant
                ):
                    value = node.args[index].value
                    if isinstance(value, str):
                        found.add(value)
    return found


def test_raised_reason_literals_match_the_closed_set_both_ways() -> None:
    """Every literal reason raised is in REASONS, and every REASONS member is raised."""
    from eii_custodian.linkage import refusals

    root = Path(refusals.__file__).resolve().parent
    assert _raised_literals(root) == set(REASONS)


def test_linked_row_with_an_empty_pay_field_is_refused() -> None:
    """A linked row with one empty pay field is refused by name."""
    with pytest.raises(LinkageRefusal) as caught:
        _guard([_job(net_salary="")], frozenset())
    assert caught.value.reason == "LINKED_PAY_EMPTY"


def test_unpaid_row_with_a_pay_field_filled_is_refused() -> None:
    """An unpaid row with one pay field filled is refused by name."""
    with pytest.raises(LinkageRefusal) as caught:
        _guard(
            [
                _job(
                    wage_status="no_wage",
                    net_salary="1.00",
                    basic_salary="",
                    extra_income="",
                    deductions="",
                    working_days="",
                )
            ],
            frozenset(),
        )
    assert caught.value.reason == "UNPAID_PAY_FILLED"
