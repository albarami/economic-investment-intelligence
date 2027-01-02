"""Guard and placeholder plants for the second pass."""

import csv
import hashlib
import json
from pathlib import Path

import pytest
from linkage_fixtures import (
    INVENTED_LINK_KEY,
    P_STAYER,
    REG_A,
    WORKER_NATIONALITIES,
    link_work,
    one_establishment_world,
)

from eii_custodian.conformance.identifiers import normalise
from eii_custodian.linkage import LinkageRefusal, guard, link

TOKEN = "ab" * 32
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


def _resident(**overrides: str) -> dict[str, str]:
    row = {
        "month": "2026-01",
        "person_token": TOKEN,
        "residence_cell": "42",
        "cell_status": "resolved",
        "housing_class": "family_housing",
        "group_token": TOKEN,
        "establishment_token": TOKEN,
        "net_salary": "1.00",
    }
    row.update(overrides)
    return row


def _set_hash(bundle: Path, file_name: str) -> None:
    path = bundle / file_name
    manifest_path = bundle / "feed_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    for item in manifest["tables"]:
        if item["file"] == file_name:
            item["sha256"] = digest
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")


def _copy_row(bundle: Path, file_name: str, column: str, value: str) -> None:
    path = bundle / file_name
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    header = rows[0]
    copied = list(rows[1])
    copied[header.index(column)] = value
    rows.append(copied)
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle, lineterminator="\n").writerows(rows)
    _set_hash(bundle, file_name)


def test_header_mismatch_is_refused() -> None:
    """A linked header in the wrong order is refused on its own line."""
    header = list(JOB_HEADER)
    header[0], header[1] = header[1], header[0]
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            header,
            [],
            RESIDENT_HEADER,
            [],
            frozenset(),
            frozenset(),
            WORKER_NATIONALITIES,
        )
    assert caught.value.reason == "HEADER_MISMATCH"


def test_duplicate_resident_month_handed_to_the_guard_is_refused() -> None:
    """The resident-table duplicate reaches its own guard line."""
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            JOB_HEADER,
            [],
            RESIDENT_HEADER,
            [_resident(), _resident()],
            frozenset(),
            frozenset(),
            WORKER_NATIONALITIES,
        )
    assert caught.value.reason == "DUPLICATE_RESIDENT_MONTH"


def test_syn_mark_alone_is_refused() -> None:
    """The mark SYN- refuses with no identifier in the seen set."""
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            JOB_HEADER,
            [_job(nationality_group="note SYN- here")],
            RESIDENT_HEADER,
            [],
            frozenset(),
            frozenset(),
            WORKER_NATIONALITIES,
        )
    assert caught.value.reason == "RAW_IDENTIFIER"


def test_identifier_body_inside_a_cell_is_refused() -> None:
    """The normalised body of a seen identifier refuses inside a longer cell."""
    body = normalise(P_STAYER).split("-")[2]
    cell = f"xx{body.casefold()}yy"
    assert "syn-" not in cell
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            JOB_HEADER,
            [_job(nationality_group=cell)],
            RESIDENT_HEADER,
            [],
            frozenset({P_STAYER}),
            frozenset(),
            WORKER_NATIONALITIES,
        )
    assert caught.value.reason == "RAW_IDENTIFIER"


def test_syn_mark_on_a_resident_cell_is_refused() -> None:
    """A plant on the resident table, and not on a job row, refuses."""
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            JOB_HEADER,
            [],
            RESIDENT_HEADER,
            [_resident(housing_class="SYN-")],
            frozenset(),
            frozenset(),
            WORKER_NATIONALITIES,
        )
    assert caught.value.reason == "RAW_IDENTIFIER"


def test_unkeyed_hash_without_a_separator_is_refused() -> None:
    """A token equal to the unkeyed hash of namespace plus identifier is refused."""
    glued = hashlib.sha256(f"person{normalise(P_STAYER)}".encode()).hexdigest()
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            JOB_HEADER,
            [_job(person_token=glued)],
            RESIDENT_HEADER,
            [],
            frozenset({P_STAYER}),
            frozenset(),
            WORKER_NATIONALITIES,
        )
    assert caught.value.reason == "UNKEYED_HASH"


def test_registration_number_as_a_whole_text_cell_is_refused() -> None:
    """A registration number equal to a trimmed text cell stops the guard."""
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            JOB_HEADER,
            [_job(occupation_code=f"  {REG_A}  ")],
            RESIDENT_HEADER,
            [],
            frozenset(),
            frozenset({REG_A}),
            WORKER_NATIONALITIES,
        )
    assert caught.value.reason == "RAW_IDENTIFIER"


def test_registration_number_inside_a_text_cell_does_not_refuse() -> None:
    """A registration number inside a longer valid cell is not a match."""
    guard(
        JOB_HEADER,
        [_job(net_salary="3000.00")],
        RESIDENT_HEADER,
        [],
        frozenset(),
        frozenset({"300"}),
        WORKER_NATIONALITIES,
    )


@pytest.mark.parametrize(
    "column", ["working_days", "registered_cell", "residence_cell"]
)
def test_registration_number_on_an_integer_column_refuses(column: str) -> None:
    """Without a mark, an integer equal to a registration number refuses."""
    if column == "residence_cell":
        job_rows: list[dict[str, str]] = []
        resident_rows = [_resident(residence_cell="20")]
    elif column == "registered_cell":
        job_rows = [_job(registered_cell="20", working_days="21")]
        resident_rows = []
    else:
        job_rows = [_job(working_days="20", registered_cell="42")]
        resident_rows = []
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            JOB_HEADER,
            job_rows,
            RESIDENT_HEADER,
            resident_rows,
            frozenset(),
            frozenset({"20"}),
            WORKER_NATIONALITIES,
        )
    assert caught.value.reason == "RAW_IDENTIFIER"


@pytest.mark.parametrize(
    ("folder", "file_name", "column"),
    [
        ("business_register.v1", "legal_entity.csv", "legal_entity_id"),
        ("business_register.v1", "establishment.csv", "establishment_id"),
        ("wages.v1", "salary_file.csv", "file_id"),
        ("business_register.v1", "establishment.csv", "registration_number"),
        ("employment.v1", "employment_spell.csv", "person_id"),
    ],
)
def test_placeholder_of_each_identifier_kind(
    tmp_path: Path, folder: str, file_name: str, column: str
) -> None:
    """Each identifier kind rejects one placeholder and does not repair it."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    _copy_row(bundles[folder], file_name, column, "N/A")
    output = tmp_path / "out"
    report = link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        output,
        WORKER_NATIONALITIES,
        work_parent=link_work(output),
    )
    assert report.rejected_identifiers == 1
    for name in (
        "linked_job_month.csv",
        "linked_resident_month.csv",
        "linkage_report.json",
    ):
        assert "N/A" not in (output / name).read_text(encoding="utf-8")
