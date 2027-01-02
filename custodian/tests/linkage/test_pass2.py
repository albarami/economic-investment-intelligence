"""Plants for the second pass of the linkage (S4-T03, Part A1)."""

import csv
import hashlib
import json
from pathlib import Path

import pytest
from feed_builders import activity, establishment, legal_entity
from linkage_fixtures import (
    CELL_A,
    E_A,
    INVENTED_LINK_KEY,
    L_ONE,
    L_TWO,
    P_STAYER,
    REG_A,
    WORKER_NATIONALITIES,
    file_id,
    link_work,
    one_establishment_world,
    residence,
    salary_file,
    salary_record,
    spell,
    write_feeds,
)

from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.linkage import LinkageRefusal, link
from eii_custodian.linkage.counts import add_counts, count_linked
from eii_custodian.linkage.refusals import REASONS

OUTPUT_NAMES = (
    "linked_job_month.csv",
    "linked_resident_month.csv",
    "linkage_report.json",
)


def _reason(
    tmp_path: Path, bundles: dict[str, Path], structure: tuple[RegisterMonth, ...]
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
    assert str(caught.value) == caught.value.reason
    assert {path.name for path in output.iterdir()}.isdisjoint(OUTPUT_NAMES)
    return caught.value.reason


def _run(
    tmp_path: Path,
    bundles: dict[str, Path],
    structure: tuple[RegisterMonth, ...],
) -> tuple[object, list[dict[str, str]], list[dict[str, str]]]:
    output = tmp_path / "out"
    report = link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        output,
        WORKER_NATIONALITIES,
        work_parent=link_work(output),
    )
    with (output / "linked_job_month.csv").open(encoding="utf-8", newline="") as handle:
        jobs = list(csv.DictReader(handle))
    with (output / "linked_resident_month.csv").open(
        encoding="utf-8", newline=""
    ) as handle:
        homes = list(csv.DictReader(handle))
    return report, jobs, homes


def _set_hash(bundle: Path, file_name: str) -> None:
    path = bundle / file_name
    manifest_path = bundle / "feed_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    for item in manifest["tables"]:
        if item["file"] == file_name:
            item["sha256"] = digest
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")


def test_count_linked_and_add_counts_match_hand_worked_numbers() -> None:
    """The two pure totals are the lengths and the sums a reader can add."""
    assert count_linked(("one", "two", "three")) == 3
    assert count_linked(()) == 0
    assert add_counts((2, 3, 5)) == 10
    assert add_counts((4,)) == 4
    assert add_counts(()) == 0


def test_unknown_reason_is_not_a_reachable_refusal() -> None:
    """No bundle input reaches a fallback reason, so the branch is not in the set."""
    assert "UNKNOWN_REASON" not in REASONS


def test_headers_of_all_four_are_verified_before_any_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A bank column on wages is refused with no data row read from any bundle."""

    def fail_on_row(_path: Path) -> tuple[dict[str, str], ...]:
        raise AssertionError("row read")

    monkeypatch.setattr("eii_custodian.linkage.parts.iter_rows", fail_on_row)
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        extra_columns={"wages.v1": {"salary_record": ("worker_bank",)}},
    )
    assert _reason(tmp_path, bundles, structure) == "HEADER_OUTSIDE_SCHEMA"
    sound, shown = one_establishment_world(tmp_path / "sound")
    with pytest.raises(AssertionError, match="row read"):
        link(
            sound,
            shown,
            INVENTED_LINK_KEY,
            tmp_path / "sound-out",
            WORKER_NATIONALITIES,
            work_parent=link_work(tmp_path / "sound-out"),
        )


@pytest.mark.parametrize("name", OUTPUT_NAMES)
def test_output_not_empty_is_refused_before_any_row(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str
) -> None:
    """A folder that already holds an output name is refused before a row is read."""

    def fail_on_row(_path: Path) -> tuple[dict[str, str], ...]:
        raise AssertionError("row read")

    monkeypatch.setattr("eii_custodian.linkage.parts.iter_rows", fail_on_row)
    bundles, structure = one_establishment_world(tmp_path / "in")
    output = tmp_path / "out"
    output.mkdir()
    (output / name).write_text("kept\n", encoding="utf-8")
    with pytest.raises(LinkageRefusal) as caught:
        link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            work_parent=link_work(output),
        )
    assert caught.value.reason == "OUTPUT_NOT_EMPTY"
    assert (output / name).read_text(encoding="utf-8") == "kept\n"
    with pytest.raises(AssertionError, match="row read"):
        link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            tmp_path / "sound-out",
            WORKER_NATIONALITIES,
            work_parent=link_work(tmp_path / "sound-out"),
        )


def test_a_foreign_file_in_the_output_folder_is_kept(tmp_path: Path) -> None:
    """Any entry in the output folder refuses the run and leaves that file."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    output = tmp_path / "out"
    output.mkdir()
    (output / "notes.txt").write_text("kept\n", encoding="utf-8")
    with pytest.raises(LinkageRefusal) as caught:
        link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            work_parent=link_work(output),
        )
    assert caught.value.reason == "OUTPUT_NOT_EMPTY"
    assert (output / "notes.txt").read_text(encoding="utf-8") == "kept\n"
    assert not (output / "linked_job_month.csv").exists()


def test_contract_mismatch_is_refused(tmp_path: Path) -> None:
    """A manifest whose contract is not the argument's contract is refused."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    bundles["employment.v1"] = bundles["residence.v1"]
    assert _reason(tmp_path, bundles, structure) == "CONTRACT_MISMATCH"


def test_missing_bundle_is_refused(tmp_path: Path) -> None:
    """A missing contract folder is refused by name."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    del bundles["residence.v1"]
    assert _reason(tmp_path, bundles, structure) == "MISSING_BUNDLE"


def test_missing_manifest_is_refused(tmp_path: Path) -> None:
    """A bundle without feed_manifest.json is refused by name."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    (bundles["wages.v1"] / "feed_manifest.json").unlink()
    assert _reason(tmp_path, bundles, structure) == "MISSING_MANIFEST"


def test_missing_table_is_refused(tmp_path: Path) -> None:
    """A table file named by the manifest and absent on disk is refused."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    (bundles["employment.v1"] / "employment_spell.csv").unlink()
    assert _reason(tmp_path, bundles, structure) == "MISSING_TABLE"


def test_path_outside_bundle_is_refused(tmp_path: Path) -> None:
    """A manifest path that leaves the bundle is refused before the bytes are used."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    manifest_path = bundles["employment.v1"] / "feed_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["tables"][0]["file"] = "../escape.csv"
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
    assert _reason(tmp_path, bundles, structure) == "PATH_OUTSIDE_BUNDLE"


def test_period_shape_is_refused(tmp_path: Path) -> None:
    """An as-of date that is not a calendar month is refused by name."""
    bundles = write_feeds(
        tmp_path / "in",
        legal=[legal_entity("2026-01-31", legal_entity_id=L_ONE)],
        sites=[
            establishment(
                "2026/01/31",
                establishment_id=E_A,
                legal_entity_id=L_ONE,
                registration_number=REG_A,
                registered_cell=CELL_A,
            )
        ],
        activities=[activity("2026-01-31", establishment_id=E_A)],
        spells=[spell("2026-01", P_STAYER, E_A)],
        files=[salary_file(1, E_A, "2026-01", "3000.00", "1")],
        records=[salary_record(1, "1", P_STAYER)],
        homes=[residence("2026-01", P_STAYER, CELL_A)],
        period="2026-01/2026-01",
    )
    structure = (RegisterMonth("2026-01", frozenset({E_A}), (), frozenset()),)
    assert _reason(tmp_path, bundles, structure) == "PERIOD_SHAPE"


def test_legal_entity_absent_is_refused(tmp_path: Path) -> None:
    """An establishment whose legal entity is not in the register bundle stops the run."""
    bundles = write_feeds(
        tmp_path / "in",
        legal=[legal_entity("2026-01-31", legal_entity_id=L_ONE)],
        sites=[
            establishment(
                "2026-01-31",
                establishment_id=E_A,
                legal_entity_id=L_TWO,
                registration_number=REG_A,
                registered_cell=CELL_A,
            )
        ],
        activities=[activity("2026-01-31", establishment_id=E_A)],
        spells=[spell("2026-01", P_STAYER, E_A)],
        files=[salary_file(1, E_A, "2026-01", "3000.00", "1")],
        records=[salary_record(1, "1", P_STAYER)],
        homes=[residence("2026-01", P_STAYER, CELL_A)],
        period="2026-01/2026-01",
    )
    structure = (RegisterMonth("2026-01", frozenset({E_A}), (), frozenset()),)
    assert _reason(tmp_path, bundles, structure) == "LEGAL_ENTITY_ABSENT"


def test_duplicate_register_month_is_refused(tmp_path: Path) -> None:
    """Two caller rows for one month stop the run under a reason that says so."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    doubled = (structure[0], structure[0])
    assert _reason(tmp_path, bundles, doubled) == "DUPLICATE_REGISTER_MONTH"


def test_row_shape_is_refused(tmp_path: Path) -> None:
    """A data row shorter than its header is a named refusal and writes nothing."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    path = bundles["wages.v1"] / "salary_record.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[-1] = "only-one-field"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _set_hash(bundles["wages.v1"], "salary_record.csv")
    assert _reason(tmp_path, bundles, structure) == "ROW_SHAPE"


@pytest.mark.parametrize("text", ["1e2", "1_0", "-1.00", "NaN"])
def test_money_text_is_refused(tmp_path: Path, text: str) -> None:
    """Money that is not plain decimal digits with at most one point is refused."""
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        records=[salary_record(1, "1", P_STAYER, net=text)],
    )
    assert _reason(tmp_path, bundles, structure) == "MONEY_TEXT"


def test_working_days_is_refused(tmp_path: Path) -> None:
    """Working days that are not plain digits are refused by name."""
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        records=[salary_record(1, "1", P_STAYER, days="1e1")],
    )
    assert _reason(tmp_path, bundles, structure) == "WORKING_DAYS"


def test_wage_file_absent_is_counted(tmp_path: Path) -> None:
    """A salary record whose file is not in the bundle is counted and attached to nothing."""
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        records=[
            salary_record(1, "1", P_STAYER),
            {
                **salary_record(2, "1", P_STAYER),
                "file_id": file_id(2),
            },
        ],
    )
    report, jobs, _homes = _run(tmp_path, bundles, structure)
    assert dict(report.unlinked).get("WAGE_FILE_ABSENT", 0) == 1
    assert dict(report.unlinked).get("WAGE_WITHOUT_SPELL", 0) == 0
    assert len(jobs) == 1
    assert jobs[0]["wage_status"] == "linked"


def test_wage_file_rejected_is_counted(tmp_path: Path) -> None:
    """A salary record whose file row was rejected is counted and not attached."""
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        files=[salary_file(1, "NOT-VALID", "2026-01", "3000.00", "1")],
        records=[salary_record(1, "1", P_STAYER)],
    )
    report, jobs, homes = _run(tmp_path, bundles, structure)
    assert dict(report.unlinked).get("WAGE_FILE_ABSENT", 0) == 1
    assert len(jobs) == 1
    assert jobs[0]["wage_status"] == "no_wage"
    assert jobs[0]["net_salary"] == ""
    assert len(homes) == 1
    assert homes[0]["net_salary"] == ""


def test_month_outside_spell_gives_no_job_and_the_wage_is_unlinked(
    tmp_path: Path,
) -> None:
    """A row dated outside its spell is counted, and that month's wage has no spell."""
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        months=("2026-01", "2026-02"),
        spells=[
            spell("2026-01", P_STAYER, E_A, start="2026-01-01", end="2026-01-15"),
            spell("2026-02", P_STAYER, E_A, start="2026-01-01", end="2026-01-15"),
        ],
        files=[
            salary_file(1, E_A, "2026-01", "3000.00", "1"),
            salary_file(2, E_A, "2026-02", "9000.00", "1"),
        ],
        records=[
            salary_record(1, "1", P_STAYER, net="3000.00"),
            salary_record(2, "1", P_STAYER, net="9000.00"),
        ],
        homes=[residence("2026-01", P_STAYER, CELL_A)],
    )
    report, jobs, _homes = _run(tmp_path, bundles, structure)
    assert [row["month"] for row in jobs] == ["2026-01"]
    assert jobs[0]["net_salary"] == "3000.00"
    assert dict(report.unlinked).get("MONTH_OUTSIDE_SPELL", 0) == 1
    assert dict(report.unlinked).get("WAGE_WITHOUT_SPELL", 0) == 1
    assert report.merged_spells == 0


def test_each_open_month_keeps_its_own_occupation_and_nationality(
    tmp_path: Path,
) -> None:
    """A restated spell is not merged, and February keeps February's own row."""
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        months=("2026-01", "2026-02"),
        spells=[
            spell(
                "2026-01",
                P_STAYER,
                E_A,
                occupation="1111",
                nationality="invented_group_alpha",
            ),
            spell(
                "2026-02",
                P_STAYER,
                E_A,
                occupation="2222",
                nationality="invented_group_beta",
            ),
        ],
        files=[
            salary_file(1, E_A, "2026-01", "3000.00", "1"),
            salary_file(2, E_A, "2026-02", "3100.00", "1"),
        ],
        records=[
            salary_record(1, "1", P_STAYER, net="3000.00"),
            salary_record(2, "1", P_STAYER, net="3100.00"),
        ],
        homes=[
            residence("2026-01", P_STAYER, CELL_A),
            residence("2026-02", P_STAYER, CELL_A),
        ],
    )
    report, jobs, _homes = _run(tmp_path, bundles, structure)
    assert report.merged_spells == 0
    by_month = {row["month"]: row for row in jobs}
    assert by_month["2026-01"]["occupation_code"] == "1111"
    assert by_month["2026-01"]["nationality_group"] == "invented_group_alpha"
    assert by_month["2026-02"]["occupation_code"] == "2222"
    assert by_month["2026-02"]["nationality_group"] == "invented_group_beta"
