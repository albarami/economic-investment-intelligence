"""S4-T01, DAT-10: set four kinds of faulty rows aside, up to one in a hundred."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import stat
import traceback
import tracemalloc
from collections.abc import Callable, Iterator
from contextlib import ExitStack, contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from builders import (
    CELL,
    ESTABLISHMENT,
    GROUPS,
    LEGAL,
    MAIN_NUMBER,
    PERSON,
    SALARY_FILE,
    employment_row,
    ident,
    person,
    write_bundle,
)
from feed_builders import (
    activity,
    catalogue,
    establishment,
    legal_entity,
    parquet_feed,
    registers,
    residence_feed,
    residence_row,
)

from eii_custodian.conformance import key_log
from eii_custodian.conformance import set_aside as step
from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.feed_hash import feed_sha256
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.conformance.report import Report
from eii_custodian.conformance.set_aside import (
    SetAsideRefusal,
    admit_set_aside,
    set_aside,
)
from eii_custodian.release import pinned

PASSING = Report(verdict="pass", entries=(), evidence_class="feed")
PRIVATE_PLACE_REQUIRED = "These tests need a place that only this account may write in."


def _require_private_place(folder: Path) -> None:
    with pinned.root(folder, "SET_ASIDE_REFUSED") as held:
        try:
            step._only_this_user(held)
        except SetAsideRefusal as error:
            if error.reason != "PLACE_OPEN_TO_OTHERS":
                raise
        else:
            return
        pytest.fail(PRIVATE_PLACE_REQUIRED, pytrace=False)


@pytest.fixture(autouse=True)
def _case_environment(tmp_path: Path) -> Iterator[None]:
    caller = os.umask(0o022)
    try:
        _require_private_place(tmp_path)
        yield
    finally:
        os.umask(caller)


def test_case_place_refuses_an_open_folder(tmp_path: Path) -> None:
    folder = tmp_path / "open"
    folder.mkdir()
    folder.chmod(0o775)
    error = _caught(lambda: _require_private_place(folder))
    assert isinstance(error, pytest.fail.Exception)
    assert str(error) == PRIVATE_PLACE_REQUIRED


def test_case_place_accepts_a_closed_folder(tmp_path: Path) -> None:
    folder = tmp_path / "closed"
    folder.mkdir()
    folder.chmod(0o700)
    assert _require_private_place(folder) is None


@pytest.mark.parametrize(
    "failure", (SetAsideRefusal("SET_ASIDE_REFUSED"), OSError(5, "invented failure"))
)
def test_case_place_preserves_other_errors(tmp_path: Path, failure: Exception) -> None:
    with patch.object(step, "_only_this_user", side_effect=failure):
        error = _caught(lambda: _require_private_place(tmp_path))
    assert error is failure


def test_case_mask_is_022() -> None:
    current = os.umask(0o022)
    try:
        assert current == 0o022
    finally:
        os.umask(current)


def test_case_mask_is_restored_after_failure(tmp_path: Path) -> None:
    caller = os.umask(0o077)
    try:

        def failed_case() -> None:
            with contextmanager(_case_environment.__wrapped__)(tmp_path):
                raise AssertionError("invented case failure")

        error = _caught(failed_case)
        assert isinstance(error, AssertionError)
        assert str(error) == "invented case failure"
        restored = os.umask(0o077)
        assert restored == 0o077
    finally:
        os.umask(caller)


def _folder_digest(folder: Path) -> str:
    digest = hashlib.sha256()
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            digest.update(path.relative_to(folder).as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


class _Present(dict[str, Any]):
    """An expected output read by key: the key is asserted to be there first."""

    def __getitem__(self, key: str) -> Any:
        assert key in self, f"key not there: {key}"
        return super().__getitem__(key)


def _rows(path: Path) -> list[dict[str, Any]]:
    assert path.is_file(), f"file not there: {path.name}"
    with path.open(newline="", encoding="utf-8") as handle:
        return [_Present(row) for row in csv.DictReader(handle)]


def _document(path: Path) -> dict[str, Any]:
    assert path.is_file(), f"file not there: {path.name}"
    loaded = json.loads(path.read_text(encoding="utf-8"), object_hook=_Present)
    assert isinstance(loaded, dict)
    return loaded


def _report(destination: Path) -> dict[str, Any]:
    return _document(destination / "set_aside_report.json")


def _employment_deps() -> FeedDependencies:
    return FeedDependencies(
        register_months=(
            RegisterMonth(
                month="2026-01", establishment_ids=frozenset({ESTABLISHMENT})
            ),
        ),
        occupation_release=(("stand in title", "unmapped"),),
    )


def _wage_deps(*establishments: str) -> FeedDependencies:
    known = frozenset(establishments or (ESTABLISHMENT,))
    return FeedDependencies(
        register_months=(
            RegisterMonth(
                month="2026-01",
                establishment_ids=known,
                legal_entity_establishments=((LEGAL, known),),
            ),
        )
    )


def _register_deps(*months: str) -> FeedDependencies:
    names = months or ("2026-01",)
    return FeedDependencies(
        register_months=tuple(
            RegisterMonth(month=month, establishment_ids=frozenset({ESTABLISHMENT}))
            for month in names
        )
    )


def _register_file(directory: Path, bundle: Path) -> tuple[Path, Path]:
    directory.mkdir(parents=True, exist_ok=True)
    main, centre = registers(directory)
    numbers = {MAIN_NUMBER}
    establishment_csv = bundle / "establishment.csv"
    if establishment_csv.is_file():
        for row in _rows(establishment_csv):
            value = row.get("registration_number", "")
            if value:
                numbers.add(value)
    from builders import write_register

    write_register(main, tuple(sorted(numbers)))
    return main, centre


def _call(
    bundle: Path,
    destination: Path,
    contract: str,
    tmp_path: Path,
    dependencies: FeedDependencies | None = None,
    catalogue_path: Path | None = None,
) -> None:
    main, centre = _register_file(tmp_path / "regs", bundle)
    set_aside(
        bundle,
        destination,
        contract,
        main,
        centre,
        catalogue_path,
        dependencies,
        GROUPS if contract == "employment.v1" else None,
    )


def _admit(
    destination: Path,
    contract: str,
    tmp_path: Path,
    dependencies: FeedDependencies | None = None,
    catalogue_path: Path | None = None,
) -> None:
    main, centre = _register_file(tmp_path / "regs-admit", destination / "as_it_came")
    admit_set_aside(
        destination,
        contract,
        main,
        centre,
        catalogue_path,
        dependencies,
        GROUPS if contract == "employment.v1" else None,
    )


def _refused(reason: str) -> Any:
    return pytest.raises(SetAsideRefusal, match=f"^{reason}$")


def _residence_people(count: int, **overrides: str) -> list[dict[str, str]]:
    return [
        residence_row(person_id=person(index), **overrides) for index in range(count)
    ]


def _employment_feed(directory: Path, rows: list[dict[str, str]]) -> Path:
    return write_bundle(directory, "employment.v1", {"employment_spell": rows})


def _wage_record(sequence: int, person_id: str, net: str = "3000.00") -> dict[str, str]:
    return {
        "file_id": SALARY_FILE,
        "record_sequence": str(sequence),
        "person_id": person_id,
        "payment_frequency": "M",
        "working_days": "22",
        "net_salary": net,
        "basic_salary": "2500.00",
        "extra_hours": "0",
        "extra_income": "0",
        "deductions": "0",
        "payment_type": "normal",
    }


def _wage_file(
    file_id: str = SALARY_FILE,
    *,
    count: str = "1",
    total: str = "3000.00",
    employer: str = ESTABLISHMENT,
) -> dict[str, str]:
    return {
        "file_id": file_id,
        "employer_establishment_id": employer,
        "salary_month": "2026-01",
        "file_created_at": "2026-01-31T00:00:00Z",
        "total_salaries": total,
        "record_count": count,
        "sif_version": "1",
    }


def _wages(
    directory: Path,
    files: list[dict[str, str]],
    records: list[dict[str, str]],
) -> Path:
    return write_bundle(
        directory, "wages.v1", {"salary_file": files, "salary_record": records}
    )


def _left_people(destination: Path) -> list[str]:
    return [row["person_id"] for row in _rows(destination / "feed" / "residence.csv")]


def test_t1_clean_feed_keeps_every_row(tmp_path: Path) -> None:
    bundle = residence_feed(tmp_path / "in", [residence_row()])
    destination = tmp_path / "out"
    before = _folder_digest(bundle)
    _call(
        bundle,
        destination,
        "residence.v1",
        tmp_path,
        catalogue_path=catalogue(tmp_path),
    )
    assert _folder_digest(bundle) == before
    report = _report(destination)
    table = report["tables"]["residence"]
    assert table["rows_as_they_came"] == 1
    assert table["affected"] == 0
    assert table["hanging_only"] == 0
    assert table["rows_left"] == 1
    assert _left_people(destination) == [PERSON]


def test_t1_below_one_in_a_hundred_is_taken_in(tmp_path: Path) -> None:
    rows = _residence_people(200)
    rows[0] = residence_row(person_id="N/A")
    bundle = residence_feed(tmp_path / "in", rows)
    destination = tmp_path / "out"
    _call(
        bundle,
        destination,
        "residence.v1",
        tmp_path,
        catalogue_path=catalogue(tmp_path),
    )
    table = _report(destination)["tables"]["residence"]
    assert table["rows_as_they_came"] == 200
    assert table["affected"] == 1
    assert table["by_fault"]["PLACEHOLDER"] == 1
    assert table["rows_left"] == 199
    assert "N/A" not in _left_people(destination)


def test_t2_exactly_one_in_a_hundred_passes_at_100_and_1000(tmp_path: Path) -> None:
    for count, faults in ((100, 1), (1000, 10)):
        rows = _residence_people(count)
        for index in range(faults):
            rows[index] = residence_row(person_id="N/A")
        bundle = residence_feed(tmp_path / f"in{count}", rows)
        destination = tmp_path / f"out{count}"
        _call(
            bundle,
            destination,
            "residence.v1",
            tmp_path,
            catalogue_path=catalogue(tmp_path / f"cat{count}"),
        )
        table = _report(destination)["tables"]["residence"]
        assert table["affected"] == faults
        assert table["rows_left"] == count - faults


def test_t2_one_row_more_than_one_in_a_hundred_refuses(tmp_path: Path) -> None:
    rows = _residence_people(100)
    rows[0] = residence_row(person_id="N/A")
    rows[1] = residence_row(person_id="NULL")
    bundle = residence_feed(tmp_path / "in", rows)
    destination = tmp_path / "out"
    with _refused("QUARANTINE_THRESHOLD"):
        _call(
            bundle,
            destination,
            "residence.v1",
            tmp_path,
            catalogue_path=catalogue(tmp_path),
        )
    assert not destination.exists()
    rows = _residence_people(1000)
    for index in range(11):
        rows[index] = residence_row(person_id="N/A" if index % 2 == 0 else "NULL")
    bundle = residence_feed(tmp_path / "in1000", rows)
    destination = tmp_path / "out1000"
    with _refused("QUARANTINE_THRESHOLD"):
        _call(
            bundle,
            destination,
            "residence.v1",
            tmp_path,
            catalogue_path=catalogue(tmp_path / "cat1000"),
        )
    assert not destination.exists()


def test_t2_ninety_nine_rows_with_one_fault_refuse(tmp_path: Path) -> None:
    rows = _residence_people(99)
    rows[0] = residence_row(person_id="N/A")
    bundle = residence_feed(tmp_path / "in", rows)
    destination = tmp_path / "out"
    with _refused("QUARANTINE_THRESHOLD"):
        _call(
            bundle,
            destination,
            "residence.v1",
            tmp_path,
            catalogue_path=catalogue(tmp_path),
        )
    assert not destination.exists()


def test_t2_limit_in_one_table_only(tmp_path: Path) -> None:
    files = [_wage_file(count="100", total="300000.00")]
    records = [_wage_record(index + 1, person(index)) for index in range(100)]
    records[0]["person_id"] = "N/A"
    records[1]["person_id"] = "NULL"
    bundle = _wages(tmp_path / "in", files, records)
    destination = tmp_path / "out"
    with _refused("QUARANTINE_THRESHOLD"):
        _call(bundle, destination, "wages.v1", tmp_path, _wage_deps())
    assert not destination.exists()


def _lid(index: int) -> str:
    return ident("L", f"A{index:03d}ZZ")


def _eid(index: int) -> str:
    return ident("E", f"B{index:03d}ZZ")


def test_t2_hanging_rows_alone_carry_the_share_over(tmp_path: Path) -> None:
    cells = catalogue(tmp_path)
    tables = {
        "legal_entity": [
            legal_entity(legal_entity_id=_lid(index)) for index in range(100)
        ],
        "establishment": [
            establishment(
                establishment_id=_eid(index),
                legal_entity_id=_lid(index),
                registration_number=f"MAIN-REG-{index:04d}",
            )
            for index in range(100)
        ],
        "establishment_activity": [
            activity(establishment_id=_eid(index), activity_text=f"stand in {index}")
            for index in range(100)
        ],
    }
    tables["establishment"][0]["registration_number"] = "N/A"
    tables["establishment_activity"].append(
        activity(
            establishment_id=_eid(0),
            activity_text="stand in extra",
            is_primary="false",
        )
    )
    bundle = write_bundle(tmp_path / "in", "business_register.v1", tables)
    destination = tmp_path / "out"
    with _refused("SHARE_EXCEEDED"):
        _call(
            bundle,
            destination,
            "business_register.v1",
            tmp_path,
            _register_deps(),
            cells,
        )
    assert not destination.exists()


@pytest.mark.parametrize(
    ("table", "field"),
    (
        ("legal_entity", "legal_entity_id"),
        ("establishment", "registration_number"),
        ("establishment_activity", "establishment_id"),
    ),
)
def test_t3_placeholder_in_each_register_table(
    tmp_path: Path, table: str, field: str
) -> None:
    cells = catalogue(tmp_path)
    tables = {
        "legal_entity": [
            legal_entity(legal_entity_id=_lid(index)) for index in range(100)
        ],
        "establishment": [
            establishment(
                establishment_id=_eid(index),
                legal_entity_id=_lid(index),
                registration_number=f"MAIN-REG-{index:04d}",
            )
            for index in range(100)
        ],
        "establishment_activity": [
            activity(establishment_id=_eid(index)) for index in range(100)
        ],
    }
    tables[table][0][field] = "N/A"
    if table == "legal_entity":
        tables["establishment"][0]["legal_entity_id"] = "N/A"
    if table == "establishment_activity":
        tables["establishment"].append(
            establishment(
                establishment_id="N/A",
                legal_entity_id=_lid(0),
                registration_number="MAIN-REG-NACT",
            )
        )
        tables["establishment_activity"].append(
            activity(establishment_id=_eid(0), activity_text="stand in kept")
        )
    bundle = write_bundle(tmp_path / "in", "business_register.v1", tables)
    destination = tmp_path / "out"
    _call(
        bundle, destination, "business_register.v1", tmp_path, _register_deps(), cells
    )
    report = _report(destination)["tables"]
    assert report[table]["by_fault"]["PLACEHOLDER"] == 1
    if table == "establishment":
        for name, body in report.items():
            if name != table and body["hanging_only"] == 0:
                assert body["affected"] == 0


def test_t3_placeholder_in_employment(tmp_path: Path) -> None:
    rows = [employment_row(person_id=person(index)) for index in range(100)]
    rows[0]["person_id"] = "N/A"
    bundle = _employment_feed(tmp_path / "in", rows)
    destination = tmp_path / "out"
    _call(bundle, destination, "employment.v1", tmp_path, _employment_deps())
    table = _report(destination)["tables"]["employment_spell"]
    assert table["affected"] == 1
    assert table["by_fault"]["PLACEHOLDER"] == 1


def test_t3_placeholder_in_wage_file_and_record(tmp_path: Path) -> None:
    files = [
        _wage_file(ident("F", f"FF{index:04d}ZZ"), count="1", total="3000.00")
        for index in range(100)
    ]
    records = []
    for index in range(100):
        record = _wage_record(1, person(index))
        record["file_id"] = ident("F", f"FF{index:04d}ZZ")
        records.append(record)
    files[0]["file_id"] = "N/A"
    records[0]["file_id"] = "N/A"
    bundle = _wages(tmp_path / "in-file", files, records)
    destination = tmp_path / "out-file"
    _call(bundle, destination, "wages.v1", tmp_path, _wage_deps())
    assert _report(destination)["tables"]["salary_file"]["by_fault"]["PLACEHOLDER"] == 1

    files = [_wage_file(count="100", total="300000.00")]
    records = [_wage_record(index + 1, person(index)) for index in range(100)]
    records[0]["person_id"] = "N/A"
    bundle = _wages(tmp_path / "in-record", files, records)
    destination = tmp_path / "out-record"
    _call(bundle, destination, "wages.v1", tmp_path, _wage_deps())
    assert (
        _report(destination)["tables"]["salary_record"]["by_fault"]["PLACEHOLDER"] == 1
    )


def test_t3_activity_both_null(tmp_path: Path) -> None:
    cells = catalogue(tmp_path)
    tables = {
        "legal_entity": [legal_entity()],
        "establishment": [establishment()],
        "establishment_activity": [
            activity(
                activity_text=f"stand in {index}",
                is_primary="true" if index == 0 else "false",
            )
            for index in range(100)
        ],
    }
    tables["establishment_activity"][1] = activity(
        activity_code="", activity_text="", is_primary="false"
    )
    bundle = write_bundle(tmp_path / "in", "business_register.v1", tables)
    destination = tmp_path / "out"
    _call(
        bundle, destination, "business_register.v1", tmp_path, _register_deps(), cells
    )
    table = _report(destination)["tables"]["establishment_activity"]
    assert table["by_fault"]["ACTIVITY_BOTH_NULL"] == 1
    assert table["affected"] == 1
    assert table["rows_left"] == 99


def test_t3_duplicate_person_file(tmp_path: Path) -> None:
    files = [_wage_file(count="200", total="600000.00")]
    records = [_wage_record(index + 1, person(index)) for index in range(200)]
    records[1]["person_id"] = records[0]["person_id"]
    bundle = _wages(tmp_path / "in", files, records)
    destination = tmp_path / "out"
    _call(bundle, destination, "wages.v1", tmp_path, _wage_deps())
    table = _report(destination)["tables"]["salary_record"]
    assert table["by_fault"]["DUPLICATE_PERSON_FILE"] == 2
    assert table["affected"] == 2
    left = _rows(destination / "feed" / "salary_record.csv")
    assert len(left) == 198
    file_row = _rows(destination / "feed" / "salary_file.csv")[0]
    assert file_row["record_count"] == "198"
    assert Decimal(file_row["total_salaries"]) == Decimal("594000.00")


def test_t3_duplicate_person_month(tmp_path: Path) -> None:
    rows = _residence_people(100)
    rows.append(residence_row(person_id=person(0)))
    bundle = residence_feed(tmp_path / "in", rows)
    destination = tmp_path / "out"
    _call(
        bundle,
        destination,
        "residence.v1",
        tmp_path,
        catalogue_path=catalogue(tmp_path),
    )
    table = _report(destination)["tables"]["residence"]
    assert table["rows_as_they_came"] == 101
    assert table["affected"] == 1
    assert table["by_fault"]["DUPLICATE_PERSON_MONTH"] == 1
    assert table["rows_left"] == 100


def test_t4_one_row_with_two_faults_counts_once(tmp_path: Path) -> None:
    rows = _residence_people(200)
    rows[0] = residence_row(person_id="N/A")
    rows.append(residence_row(person_id="N/A"))
    bundle = residence_feed(tmp_path / "in", rows)
    destination = tmp_path / "out"
    _call(
        bundle,
        destination,
        "residence.v1",
        tmp_path,
        catalogue_path=catalogue(tmp_path),
    )
    table = _report(destination)["tables"]["residence"]
    assert table["affected"] == 2
    assert table["by_fault"]["PLACEHOLDER"] == 2
    assert table["by_fault"]["DUPLICATE_PERSON_MONTH"] == 2
    assert table["rows_left"] == 199


def test_t4_hanging_row_with_its_own_fault_counts_once(tmp_path: Path) -> None:
    cells = catalogue(tmp_path)
    tables = {
        "legal_entity": [
            legal_entity(legal_entity_id=_lid(index)) for index in range(100)
        ],
        "establishment": [
            establishment(
                establishment_id=_eid(index),
                legal_entity_id=_lid(index),
                registration_number=f"MAIN-REG-{index:04d}",
            )
            for index in range(100)
        ],
        "establishment_activity": [
            activity(establishment_id=_eid(index)) for index in range(100)
        ],
    }
    tables["legal_entity"][0]["legal_entity_id"] = "N/A"
    tables["establishment"][0]["legal_entity_id"] = "N/A"
    tables["establishment"][0]["establishment_id"] = "NULL"
    tables["establishment_activity"][0]["establishment_id"] = "NULL"
    bundle = write_bundle(tmp_path / "in", "business_register.v1", tables)
    destination = tmp_path / "out"
    _call(
        bundle, destination, "business_register.v1", tmp_path, _register_deps(), cells
    )
    establishment_report = _report(destination)["tables"]["establishment"]
    assert establishment_report["affected"] == 1
    assert establishment_report["by_fault"]["PLACEHOLDER"] == 1
    assert establishment_report["hanging_only"] == 0


def test_t5_equal_rows_keep_one_in_both_orders(tmp_path: Path) -> None:
    kept = []
    for order in ((0, 1), (1, 0)):
        rows = _residence_people(100)
        pair = [residence_row(person_id=person(0)), residence_row(person_id=person(0))]
        rows[0] = pair[order[0]]
        rows.append(pair[order[1]])
        bundle = residence_feed(tmp_path / f"in{order[0]}", rows)
        destination = tmp_path / f"out{order[0]}"
        _call(
            bundle,
            destination,
            "residence.v1",
            tmp_path,
            catalogue_path=catalogue(tmp_path / f"c{order[0]}"),
        )
        table = _report(destination)["tables"]["residence"]
        assert table["affected"] == 1
        assert table["rows_left"] == 100
        kept.append(sorted(_left_people(destination)))
    assert kept[0] == kept[1]


@pytest.mark.parametrize("field", ("residence_cell", "cell_status", "housing_class"))
@pytest.mark.parametrize("order", ((0, 1), (1, 0)))
def test_t5_rows_that_differ_in_one_field_both_go(
    tmp_path: Path, field: str, order: tuple[int, int]
) -> None:
    first = residence_row(person_id=person(0))
    second = residence_row(person_id=person(0))
    if field == "residence_cell":
        second["residence_cell"] = "43"
    elif field == "cell_status":
        second["cell_status"] = "unresolved"
        second["residence_cell"] = ""
    else:
        second["housing_class"] = "institution"
    rows = _residence_people(200)
    pair = [first, second]
    rows[0] = pair[order[0]]
    rows.append(pair[order[1]])
    bundle = residence_feed(tmp_path / "in", rows)
    destination = tmp_path / "out"
    cat = catalogue(tmp_path, ((CELL, "9", "true"), ("43", "9", "true")))
    _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    table = _report(destination)["tables"]["residence"]
    assert table["affected"] == 2
    assert person(0) not in _left_people(destination)


def test_t5_person_id_written_with_a_space_both_go(tmp_path: Path) -> None:
    rows = _residence_people(200)
    rows[0] = residence_row(person_id=person(0))
    rows.append(residence_row(person_id=person(0) + " "))
    bundle = residence_feed(tmp_path / "in", rows)
    destination = tmp_path / "out"
    _call(
        bundle,
        destination,
        "residence.v1",
        tmp_path,
        catalogue_path=catalogue(tmp_path),
    )
    table = _report(destination)["tables"]["residence"]
    assert table["affected"] == 2
    assert person(0) not in _left_people(destination)


@pytest.mark.parametrize(
    "order", ((0, 1, 2), (0, 2, 1), (1, 0, 2), (1, 2, 0), (2, 0, 1), (2, 1, 0))
)
def test_t5_three_rows_two_equal_one_not_all_go(
    tmp_path: Path, order: tuple[int, int, int]
) -> None:
    equal = residence_row(person_id=person(0), housing_class="family_housing")
    other = residence_row(person_id=person(0), housing_class="institution")
    trio = [equal, dict(equal), other]
    rows = _residence_people(300)
    rows[0] = trio[order[0]]
    rows.append(trio[order[1]])
    rows.append(trio[order[2]])
    bundle = residence_feed(tmp_path / "in", rows)
    destination = tmp_path / "out"
    _call(
        bundle,
        destination,
        "residence.v1",
        tmp_path,
        catalogue_path=catalogue(tmp_path),
    )
    table = _report(destination)["tables"]["residence"]
    assert table["affected"] == 3
    assert person(0) not in _left_people(destination)


def test_t6_listed_fault_beside_unlisted_refuses(tmp_path: Path) -> None:
    rows = _residence_people(100)
    rows[0] = residence_row(person_id="N/A")
    rows[1] = residence_row(person_id=person(1), housing_class="not-a-class")
    bundle = residence_feed(tmp_path / "in", rows)
    destination = tmp_path / "out"
    with _refused("CHECK_UNLISTED"):
        _call(
            bundle,
            destination,
            "residence.v1",
            tmp_path,
            catalogue_path=catalogue(tmp_path),
        )
    assert not destination.exists()
    leftover = [
        path.name
        for path in tmp_path.iterdir()
        if path.name.startswith(".") or path.name.endswith(".scratch")
    ]
    assert leftover == []


def test_t6_hanging_row_with_unlisted_fault_refuses(tmp_path: Path) -> None:
    cells = catalogue(tmp_path)
    tables = {
        "legal_entity": [legal_entity(legal_entity_id="N/A")]
        + [legal_entity(legal_entity_id=_lid(index)) for index in range(1, 100)],
        "establishment": [
            establishment(
                establishment_id=_eid(index),
                legal_entity_id="N/A" if index == 0 else _lid(index),
                registration_number=f"MAIN-REG-{index:04d}",
                address_status="resolved" if index else "not-a-status",
            )
            for index in range(100)
        ],
        "establishment_activity": [
            activity(establishment_id=_eid(index)) for index in range(100)
        ],
    }
    bundle = write_bundle(tmp_path / "in", "business_register.v1", tables)
    destination = tmp_path / "out"
    with _refused("CHECK_UNLISTED"):
        _call(
            bundle,
            destination,
            "business_register.v1",
            tmp_path,
            _register_deps(),
            cells,
        )
    assert not destination.exists()


def test_n9_listed_reason_under_another_rule_refuses(tmp_path: Path) -> None:
    bundle = residence_feed(tmp_path / "in", _residence_people(100))
    destination = tmp_path / "out"
    fake = Report(
        verdict="refuse",
        entries=(
            __import__("eii_custodian.conformance.report", fromlist=["refuse"]).refuse(
                "DAT-99", "PLACEHOLDER", 1
            ),
        ),
        evidence_class="feed",
    )

    def fake_check(*_args: object, **_kwargs: object) -> Report:
        return fake

    with patch("eii_custodian.conformance.set_aside.check_feed", fake_check):
        with _refused("CHECK_UNLISTED"):
            _call(
                bundle,
                destination,
                "residence.v1",
                tmp_path,
                catalogue_path=catalogue(tmp_path),
            )
    assert not destination.exists()


def test_t7_new_fault_after_taking_out_refuses(tmp_path: Path) -> None:
    cells = catalogue(tmp_path)
    tables = {
        "legal_entity": [legal_entity()],
        "establishment": [establishment()],
        "establishment_activity": [
            activity(activity_code="", activity_text="", is_primary="true"),
            *[
                activity(is_primary="false", activity_text=f"stand in {index}")
                for index in range(99)
            ],
        ],
    }
    bundle = write_bundle(tmp_path / "in", "business_register.v1", tables)
    destination = tmp_path / "out"
    calls = {"n": 0}
    real = check_feed

    def counted(*args: object, **kwargs: object) -> Report:
        calls["n"] += 1
        return real(*args, **kwargs)

    with patch("eii_custodian.conformance.set_aside.check_feed", counted):
        with _refused("SECOND_CHECK"):
            _call(
                bundle,
                destination,
                "business_register.v1",
                tmp_path,
                _register_deps(),
                cells,
            )
    assert calls["n"] == 2
    assert not destination.exists()


def test_t8_wage_file_count_and_total_fit_the_rows_left(tmp_path: Path) -> None:
    files = [_wage_file(count="100", total="300500.00")]
    records = [
        _wage_record(index + 1, person(index), "3000.00") for index in range(100)
    ]
    records[0]["net_salary"] = "3500.00"
    records[1]["person_id"] = "N/A"
    records[1]["net_salary"] = "3000.00"
    records[2]["person_id"] = person(2).lower()
    bundle = _wages(tmp_path / "in", files, records)
    original = {
        (row["file_id"], row["record_sequence"]): dict(row)
        for row in _rows(bundle / "salary_record.csv")
    }
    destination = tmp_path / "out"
    _call(bundle, destination, "wages.v1", tmp_path, _wage_deps())
    left = _rows(destination / "feed" / "salary_record.csv")
    assert len(left) == 99
    file_row = _rows(destination / "feed" / "salary_file.csv")[0]
    assert file_row["record_count"] == "99"
    assert Decimal(file_row["total_salaries"]) == Decimal("297500.00")
    for row in left:
        before = original[(row["file_id"], row["record_sequence"])]
        assert row == before


def test_t8_file_that_loses_its_last_record_says_zero(tmp_path: Path) -> None:
    files = [
        _wage_file(SALARY_FILE, count="1", total="3000.00"),
        *[
            _wage_file(ident("F", f"FF{index:04d}ZZ"), count="1", total="3000.00")
            for index in range(1, 100)
        ],
    ]
    records = [_wage_record(1, person(0))]
    records[0]["person_id"] = "N/A"
    for index in range(1, 100):
        record = _wage_record(1, person(index))
        record["file_id"] = ident("F", f"FF{index:04d}ZZ")
        records.append(record)
    bundle = _wages(tmp_path / "in", files, records)
    destination = tmp_path / "out"
    _call(bundle, destination, "wages.v1", tmp_path, _wage_deps())
    files_left = {
        row["file_id"]: row for row in _rows(destination / "feed" / "salary_file.csv")
    }
    assert files_left[SALARY_FILE]["record_count"] == "0"
    assert Decimal(files_left[SALARY_FILE]["total_salaries"]) == Decimal("0")
    assert _rows(destination / "feed" / "salary_record.csv")
    assert all(
        row["file_id"] != SALARY_FILE
        for row in _rows(destination / "feed" / "salary_record.csv")
    )


def test_t8_file_whose_two_numbers_did_not_fit_before_refuses(tmp_path: Path) -> None:
    files = [_wage_file(count="100", total="1.00")]
    records = [_wage_record(index + 1, person(index)) for index in range(100)]
    records[0]["person_id"] = "N/A"
    bundle = _wages(tmp_path / "in", files, records)
    destination = tmp_path / "out"
    with _refused("CHECK_UNLISTED"):
        _call(bundle, destination, "wages.v1", tmp_path, _wage_deps())
    assert not destination.exists()


def test_t9_three_levels_in_that_month_only(tmp_path: Path) -> None:
    cells = catalogue(tmp_path)
    tables = {
        "legal_entity": [
            legal_entity("2026-01-31", legal_entity_id="N/A"),
            legal_entity("2026-02-28", legal_entity_id=LEGAL),
            *[
                legal_entity("2026-01-31", legal_entity_id=_lid(index))
                for index in range(1, 100)
            ],
            *[
                legal_entity("2026-02-28", legal_entity_id=_lid(index))
                for index in range(1, 100)
            ],
        ],
        "establishment": [
            establishment(
                "2026-01-31",
                establishment_id=ESTABLISHMENT,
                legal_entity_id="N/A",
                registration_number=MAIN_NUMBER,
            ),
            establishment(
                "2026-02-28",
                establishment_id=ESTABLISHMENT,
                legal_entity_id=LEGAL,
                registration_number=MAIN_NUMBER,
            ),
            *[
                establishment(
                    "2026-01-31",
                    establishment_id=_eid(index),
                    legal_entity_id=_lid(index),
                    registration_number=f"MAIN-REG-{index:04d}",
                )
                for index in range(1, 100)
            ],
            *[
                establishment(
                    "2026-02-28",
                    establishment_id=_eid(index),
                    legal_entity_id=_lid(index),
                    registration_number=f"MAIN-REG-{index:04d}",
                )
                for index in range(1, 100)
            ],
        ],
        "establishment_activity": [
            activity("2026-01-31", establishment_id=ESTABLISHMENT),
            activity("2026-02-28", establishment_id=ESTABLISHMENT),
            *[
                activity("2026-01-31", establishment_id=_eid(index))
                for index in range(1, 100)
            ],
            *[
                activity("2026-02-28", establishment_id=_eid(index))
                for index in range(1, 100)
            ],
        ],
    }
    bundle = write_bundle(
        tmp_path / "in",
        "business_register.v1",
        tables,
        reference_period="2026-01/2026-02",
    )
    destination = tmp_path / "out"
    _call(
        bundle,
        destination,
        "business_register.v1",
        tmp_path,
        _register_deps("2026-01", "2026-02"),
        cells,
    )
    left_legal = _rows(destination / "feed" / "legal_entity.csv")
    left_est = _rows(destination / "feed" / "establishment.csv")
    left_act = _rows(destination / "feed" / "establishment_activity.csv")
    assert all(
        not (row["as_of_date"] == "2026-01-31" and row["legal_entity_id"] == "N/A")
        for row in left_legal
    )
    assert any(
        row["as_of_date"] == "2026-02-28" and row["legal_entity_id"] == LEGAL
        for row in left_legal
    )
    assert all(
        not (
            row["as_of_date"] == "2026-01-31"
            and row["establishment_id"] == ESTABLISHMENT
        )
        for row in left_est
    )
    assert any(
        row["as_of_date"] == "2026-02-28" and row["establishment_id"] == ESTABLISHMENT
        for row in left_est
    )
    assert all(
        not (
            row["as_of_date"] == "2026-01-31"
            and row["establishment_id"] == ESTABLISHMENT
        )
        for row in left_act
    )
    report = _report(destination)["tables"]
    assert report["establishment"]["affected"] == 1
    assert report["establishment_activity"]["hanging_only"] == 1


def test_t10_kept_feed_and_source_are_unchanged(tmp_path: Path) -> None:
    rows = _residence_people(100)
    rows[0] = residence_row(person_id="N/A")
    bundle = residence_feed(tmp_path / "in", rows)
    before = _folder_digest(bundle)
    destination = tmp_path / "out"
    _call(
        bundle,
        destination,
        "residence.v1",
        tmp_path,
        catalogue_path=catalogue(tmp_path),
    )
    assert _folder_digest(bundle) == before
    kept = destination / "as_it_came"
    for path in bundle.iterdir():
        assert (kept / path.name).read_bytes() == path.read_bytes()
    assert (destination / "feed").is_dir()
    assert (destination / "set_aside_report.json").is_file()


def test_t10_refusal_leaves_nothing(tmp_path: Path) -> None:
    rows = _residence_people(100)
    rows[0] = residence_row(person_id="N/A")
    rows[1]["housing_class"] = "not-a-class"
    bundle = residence_feed(tmp_path / "in", rows)
    destination = tmp_path / "out"
    with _refused("CHECK_UNLISTED"):
        _call(
            bundle,
            destination,
            "residence.v1",
            tmp_path,
            catalogue_path=catalogue(tmp_path),
        )
    assert not destination.exists()
    names = {path.name for path in tmp_path.iterdir()}
    assert "out" not in names
    assert "out.scratch" not in names
    assert not any(name.startswith(".") or name.endswith(".scratch") for name in names)


def test_t11_admission_and_changed_bytes(tmp_path: Path) -> None:
    rows = _residence_people(100)
    rows[0] = residence_row(person_id="N/A")
    bundle = residence_feed(tmp_path / "in", rows)
    destination = tmp_path / "out"
    cat = catalogue(tmp_path)
    _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    _admit(destination, "residence.v1", tmp_path, catalogue_path=cat)

    manifest_path = destination / "feed" / "feed_manifest.json"
    document = _document(manifest_path)
    original_link = document["set_aside_from"]
    document["set_aside_from"] = "0" * 64
    manifest_path.write_text(json.dumps(document), encoding="utf-8")
    with _refused("ADMIT_LINK"):
        _admit(destination, "residence.v1", tmp_path, catalogue_path=cat)
    document["set_aside_from"] = original_link
    del document["set_aside_from"]
    manifest_path.write_text(json.dumps(document), encoding="utf-8")
    with _refused("ADMIT_LINK"):
        _admit(destination, "residence.v1", tmp_path, catalogue_path=cat)
    document["set_aside_from"] = original_link
    manifest_path.write_text(json.dumps(document), encoding="utf-8")

    kept = destination / "as_it_came" / "residence.csv"
    kept.write_bytes(kept.read_bytes() + b"x")
    with _refused("HASH_MISMATCH"):
        _admit(destination, "residence.v1", tmp_path, catalogue_path=cat)
    kept.write_bytes((bundle / "residence.csv").read_bytes())

    second = destination / "feed" / "residence.csv"
    second.write_bytes(second.read_bytes() + b"x")
    with _refused("HASH_MISMATCH"):
        _admit(destination, "residence.v1", tmp_path, catalogue_path=cat)
    # restore by re-running from a fresh destination
    destination2 = tmp_path / "out2"
    _call(bundle, destination2, "residence.v1", tmp_path, catalogue_path=cat)
    report_path = destination2 / "set_aside_report.json"
    document = _document(report_path)
    document["feed_sha256"] = "0" * 64
    report_path.write_text(json.dumps(document), encoding="utf-8")
    with _refused("ADMIT_REPORT"):
        _admit(destination2, "residence.v1", tmp_path, catalogue_path=cat)


def test_t12_report_with_an_identifier_is_dropped(tmp_path: Path) -> None:
    rows = _residence_people(100)
    bundle = residence_feed(tmp_path / "in", rows)
    destination = tmp_path / "out"
    from eii_custodian.conformance import set_aside as module

    original = module._report_document

    def leaky(*args: object, **kwargs: object) -> dict[str, Any]:
        document = original(*args, **kwargs)
        document["leak"] = PERSON
        return document

    with patch.object(module, "_report_document", leaky):
        with _refused("REPORT_VALUE_SUPPRESSED"):
            _call(
                bundle,
                destination,
                "residence.v1",
                tmp_path,
                catalogue_path=catalogue(tmp_path),
            )
    assert not destination.exists()


def test_n17_first_check_counts_must_agree(tmp_path: Path) -> None:
    rows = _residence_people(100)
    rows[0] = residence_row(person_id="N/A")
    bundle = residence_feed(tmp_path / "in", rows)
    destination = tmp_path / "out"
    real = check_feed

    def bumped(*args: object, **kwargs: object) -> Report:
        report = real(*args, **kwargs)
        entries = []
        for entry in report.entries:
            if entry.reason == "PLACEHOLDER":
                entries.append(
                    type(entry)(
                        rule_id=entry.rule_id,
                        reason=entry.reason,
                        count=entry.count + 1,
                        verdict=entry.verdict,
                    )
                )
            else:
                entries.append(entry)
        return Report(
            verdict=report.verdict,
            entries=tuple(entries),
            evidence_class=report.evidence_class,
        )

    with patch("eii_custodian.conformance.set_aside.check_feed", bumped):
        with _refused("COUNT_MISMATCH"):
            _call(
                bundle,
                destination,
                "residence.v1",
                tmp_path,
                catalogue_path=catalogue(tmp_path),
            )
    assert not destination.exists()


def _row_key(row: dict[str, str]) -> tuple[tuple[str, str], ...]:
    return tuple(sorted(row.items()))


def _expected_residence_left(rows: list[dict[str, str]]) -> list[str]:
    """Independent of the module: which person_id values stay."""
    marks = {"N/A", "NULL"}
    groups: dict[tuple[str, str], list[int]] = {}
    drop = [False] * len(rows)
    for index, row in enumerate(rows):
        if row.get("person_id", "") in marks:
            drop[index] = True
        key = (row.get("person_id", ""), row.get("as_of_date", ""))
        groups.setdefault(key, []).append(index)
    for members in groups.values():
        if len(members) < 2:
            continue
        writings = {_row_key(rows[index]) for index in members}
        if len(writings) == 1:
            keep = min(members)
            for index in members:
                if index != keep:
                    drop[index] = True
        else:
            for index in members:
                drop[index] = True
    return [rows[index]["person_id"] for index in range(len(rows)) if not drop[index]]


def _draw_residence_rows(rng: Any, size: int) -> list[dict[str, str]]:
    rows = _residence_people(size)
    kind = rng.choice(
        ("none", "placeholder", "equal2", "unequal2", "equal3", "unequal3")
    )
    if kind == "placeholder":
        rows[0] = residence_row(person_id="N/A")
    elif kind.startswith("equal") or kind.startswith("unequal"):
        count = 3 if kind.endswith("3") else 2
        base = dict(rows[1])
        for offset in range(count):
            copy = dict(base)
            copy["person_id"] = rows[1]["person_id"]
            if kind.startswith("unequal") and offset == count - 1:
                copy["housing_class"] = "labour_accommodation"
            rows[1 + offset] = copy
    rng.shuffle(rows)
    return rows


def test_t13_drawn_feeds_keep_the_count_identity(tmp_path: Path) -> None:
    rng = __import__("random").Random(7)
    cat = catalogue(tmp_path)
    for draw in range(8):
        size = rng.choice((100, 120, 200))
        rows = _draw_residence_rows(rng, size)
        expected = _expected_residence_left(rows)
        affected = size - len(expected)
        if affected * 100 > size:
            continue
        bundle = residence_feed(tmp_path / f"in{draw}", rows)
        destination = tmp_path / f"out{draw}"
        _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
        table = _report(destination)["tables"]["residence"]
        assert table["rows_as_they_came"] == table["rows_left"] + table["affected"]
        assert table["affected"] == affected
        assert sorted(_left_people(destination)) == sorted(expected)
        shuffled = list(rows)
        rng.shuffle(shuffled)
        expected2 = _expected_residence_left(shuffled)
        bundle2 = residence_feed(tmp_path / f"in{draw}b", shuffled)
        destination2 = tmp_path / f"out{draw}b"
        _call(bundle2, destination2, "residence.v1", tmp_path, catalogue_path=cat)
        table2 = _report(destination2)["tables"]["residence"]
        assert table2["affected"] == table["affected"]
        assert table2["rows_left"] == table["rows_left"]
        assert sorted(_left_people(destination2)) == sorted(expected2)


def test_t13_drawn_wage_hanging_rows(tmp_path: Path) -> None:
    files = [
        _wage_file(SALARY_FILE, count="1", total="3000.00"),
        *[
            _wage_file(ident("F", f"HH{index:04d}ZZ"), count="1", total="3000.00")
            for index in range(1, 100)
        ],
    ]
    files[0]["file_id"] = "N/A"
    records = [_wage_record(1, person(0))]
    records[0]["file_id"] = "N/A"
    for index in range(1, 100):
        record = _wage_record(1, person(index))
        record["file_id"] = ident("F", f"HH{index:04d}ZZ")
        records.append(record)
    bundle = _wages(tmp_path / "in2", files, records)
    destination = tmp_path / "out2"
    _call(bundle, destination, "wages.v1", tmp_path, _wage_deps())
    left_files = {
        row["file_id"] for row in _rows(destination / "feed" / "salary_file.csv")
    }
    left_records = _rows(destination / "feed" / "salary_record.csv")
    assert "N/A" not in left_files
    assert all(row["file_id"] != "N/A" for row in left_records)
    report = _report(destination)["tables"]
    assert report["salary_file"]["affected"] == 1
    assert report["salary_record"]["affected"] == 1


def _write_memory_residence(path: Path) -> None:
    path.mkdir()
    header = [
        "as_of_date",
        "person_id",
        "residence_cell",
        "cell_status",
        "housing_class",
        "origin",
        "generator_name",
        "generator_version",
    ]
    csv_path = path / "residence.csv"
    with csv_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        for index in range(200_000):
            writer.writerow(
                [
                    "2026-01-31",
                    person(index),
                    CELL,
                    "resolved",
                    "family_housing",
                    "synthetic",
                    "worldgen",
                    "va",
                ]
            )
    payload = csv_path.read_bytes()
    manifest = {
        "origin": "synthetic",
        "generator_name": "worldgen",
        "generator_version": "va",
        "contract": "residence.v1",
        "contract_revision": "1",
        "reference_period": "2026-01/2026-01",
        "adapter": "synthetic",
        "produced_at": "2026-02-01T00:00:00Z",
        "seed": "stand-in",
        "tables": [
            {
                "name": "residence",
                "file": "residence.csv",
                "origin": "synthetic",
                "generator_name": "worldgen",
                "generator_version": "va",
                "format": "csv",
                "row_count": 200_000,
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
        ],
    }
    (path / "feed_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (path / "coverage.json").write_text(
        json.dumps(
            {
                "origin": "synthetic",
                "generator_name": "worldgen",
                "generator_version": "va",
                "contract": "residence.v1",
                "reference_period": "2026-01/2026-01",
                "in_scope": "Invented stand-in coverage for the conformance suite.",
                "exclusions": [
                    {
                        "code": "outside",
                        "description": "Not in the stand-in.",
                        "estimated_share": None,
                    }
                ],
                "exclusions_none_reason": None,
                "known_gaps": [],
                "months": [{"month": "2026-01", "status": "complete"}],
            }
        ),
        encoding="utf-8",
    )


def test_t14_memory_two_hundred_thousand_rows(tmp_path: Path) -> None:
    path = tmp_path / "in"
    _write_memory_residence(path)
    live = {"now": 0, "peak": 0}

    class Live(list[str]):
        def __init__(self, row: list[str]) -> None:
            super().__init__(row)
            live["now"] += 1
            live["peak"] = max(live["peak"], live["now"])

        def __del__(self) -> None:
            live["now"] -= 1

    real_reader = csv.reader

    def tracking(handle: Any, *args: object, **kwargs: object) -> Any:
        reader = real_reader(handle, *args, **kwargs)
        for row in reader:
            yield Live(list(row))

    destination = tmp_path / "out"
    with (
        patch("eii_custodian.conformance.set_aside.check_feed", return_value=PASSING),
        patch("eii_custodian.conformance.set_aside.csv.reader", tracking),
    ):
        _call(
            path,
            destination,
            "residence.v1",
            tmp_path,
            catalogue_path=catalogue(tmp_path),
        )
    # Held: one CSV row wrapper at a time, the duplicate-group map of one
    # person, and the lists the feed check itself keeps. Flag lists are read
    # line by line and are not held whole. File bytes are hashed in pieces.
    assert live["peak"] < 50
    table = _report(destination)["tables"]["residence"]
    assert table["rows_as_they_came"] == 200_000
    assert table["rows_left"] == 200_000


def test_parquet_table_refuses(tmp_path: Path) -> None:
    bundle = parquet_feed(
        tmp_path / "in",
        "residence.v1",
        {},
        {"residence": [residence_row()]},
    )
    destination = tmp_path / "out"
    with _refused("PARQUET_TABLE"):
        _call(
            bundle,
            destination,
            "residence.v1",
            tmp_path,
            catalogue_path=catalogue(tmp_path),
        )
    assert not destination.exists()


def test_destination_that_exists_refuses(tmp_path: Path) -> None:
    bundle = residence_feed(tmp_path / "in", [residence_row()])
    destination = tmp_path / "out"
    destination.mkdir()
    with _refused("DESTINATION_PRESENT"):
        _call(
            bundle,
            destination,
            "residence.v1",
            tmp_path,
            catalogue_path=catalogue(tmp_path),
        )


def test_second_feed_names_the_hash_of_the_feed_as_it_came(tmp_path: Path) -> None:
    rows = _residence_people(100)
    rows[0] = residence_row(person_id="N/A")
    bundle = residence_feed(tmp_path / "in", rows)
    destination = tmp_path / "out"
    _call(
        bundle,
        destination,
        "residence.v1",
        tmp_path,
        catalogue_path=catalogue(tmp_path),
    )
    manifest = _document(destination / "feed" / "feed_manifest.json")
    source = feed_sha256(bundle, "residence.v1")
    assert manifest["set_aside_from"] == source
    report = _report(destination)
    assert report["as_it_came_sha256"] == source
    assert report["feed_sha256"] == feed_sha256(destination / "feed", "residence.v1")
    main, centre = registers(tmp_path / "final-regs")
    checked = check_feed(
        destination / "feed",
        "residence.v1",
        main,
        centre,
        catalogue(tmp_path / "final-cat"),
        None,
        None,
    )
    assert checked.verdict == "pass"
    assert all(entry.verdict == "pass" for entry in checked.entries)


def _ready_residence(tmp_path: Path, name: str = "in") -> tuple[Path, Path, Path]:
    rows = _residence_people(100)
    rows[0] = residence_row(person_id="N/A")
    bundle = residence_feed(tmp_path / name, rows)
    cat = catalogue(tmp_path / f"cat-{name}")
    return bundle, cat, tmp_path / f"out-{name}"


def test_t15_old_scratch_name_is_untouched(tmp_path: Path) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    planted = destination.with_name(destination.name + ".scratch")
    planted.mkdir()
    marker = planted / "keep.txt"
    marker.write_text("keep", encoding="utf-8")
    _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    assert marker.read_text(encoding="utf-8") == "keep"
    rows = _residence_people(100)
    rows[0] = residence_row(person_id="N/A")
    rows[1]["housing_class"] = "not-a-class"
    bad = residence_feed(tmp_path / "bad", rows)
    destination2 = tmp_path / "out-bad"
    planted2 = destination2.with_name(destination2.name + ".scratch")
    planted2.mkdir()
    marker2 = planted2 / "keep.txt"
    marker2.write_text("keep", encoding="utf-8")
    with _refused("CHECK_UNLISTED"):
        _call(bad, destination2, "residence.v1", tmp_path, catalogue_path=cat)
    assert marker2.read_text(encoding="utf-8") == "keep"


def test_t15_admission_old_scratch_name_is_untouched(tmp_path: Path) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    planted = destination.with_name(destination.name + ".admit-scratch")
    planted.mkdir()
    marker = planted / "keep.txt"
    marker.write_text("keep", encoding="utf-8")
    _admit(destination, "residence.v1", tmp_path, catalogue_path=cat)
    assert marker.read_text(encoding="utf-8") == "keep"
    report = destination / "set_aside_report.json"
    document = _document(report)
    document["feed_sha256"] = "0" * 64
    report.write_text(json.dumps(document), encoding="utf-8")
    with _refused("ADMIT_REPORT"):
        _admit(destination, "residence.v1", tmp_path, catalogue_path=cat)
    assert marker.read_text(encoding="utf-8") == "keep"


def test_t15_destination_made_between_look_and_publish(tmp_path: Path) -> None:
    from eii_custodian.conformance import set_aside as module

    bundle, cat, destination = _ready_residence(tmp_path, "empty")
    real = module._run

    def plant_empty(*args: object, **kwargs: object) -> None:
        real(*args, **kwargs)
        destination.mkdir()

    with patch.object(module, "_run", plant_empty):
        with _refused("DESTINATION_PRESENT"):
            _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    assert destination.is_dir()
    assert list(destination.iterdir()) == []

    bundle2, cat2, destination2 = _ready_residence(tmp_path, "filled")

    def plant_file(*args: object, **kwargs: object) -> None:
        real(*args, **kwargs)
        destination2.mkdir()
        (destination2 / "held.txt").write_text("held", encoding="utf-8")

    with patch.object(module, "_run", plant_file):
        with _refused("DESTINATION_PRESENT"):
            _call(bundle2, destination2, "residence.v1", tmp_path, catalogue_path=cat2)
    assert (destination2 / "held.txt").read_text(encoding="utf-8") == "held"


def test_t15_dangling_link_at_destination_refuses(tmp_path: Path) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    destination.symlink_to(tmp_path / "nowhere")
    with _refused("DESTINATION_PRESENT"):
        _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    assert destination.is_symlink()


def _inventory(folder: Path) -> str:
    pairs = [
        [path.name, hashlib.sha256(path.read_bytes()).hexdigest()]
        for path in sorted(folder.iterdir(), key=lambda item: item.name)
        if path.is_file() and not path.is_symlink()
    ]
    payload = json.dumps(
        pairs, ensure_ascii=False, separators=(",", ":"), sort_keys=True
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def test_t16_report_holds_bundle_digests(tmp_path: Path) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    report = _report(destination)
    assert report["as_it_came_digest"] == _inventory(destination / "as_it_came")
    assert report["feed_digest"] == _inventory(destination / "feed")
    rendered = json.dumps(report)
    for path in (destination / "as_it_came").iterdir():
        assert path.name not in rendered
    _admit(destination, "residence.v1", tmp_path, catalogue_path=cat)


def _admit_refuses_after(tmp_path: Path, mutate: Any, word: str) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    mutate(destination)
    with _refused(word):
        _admit(destination, "residence.v1", tmp_path, catalogue_path=cat)


def test_t16_changed_report_count_refuses(tmp_path: Path) -> None:
    def mutate(destination: Path) -> None:
        path = destination / "set_aside_report.json"
        document = _document(path)
        document["tables"]["residence"]["affected"] = 0
        path.write_text(json.dumps(document), encoding="utf-8")

    _admit_refuses_after(tmp_path, mutate, "ADMIT_REPORT")


def test_t16_new_report_field_refuses(tmp_path: Path) -> None:
    def mutate(destination: Path) -> None:
        path = destination / "set_aside_report.json"
        document = _document(path)
        document["extra"] = 1
        path.write_text(json.dumps(document), encoding="utf-8")

    _admit_refuses_after(tmp_path, mutate, "ADMIT_REPORT")


def test_t16_changed_report_digest_refuses(tmp_path: Path) -> None:
    def mutate_kept(destination: Path) -> None:
        path = destination / "set_aside_report.json"
        document = _document(path)
        document["as_it_came_digest"] = "0" * 64
        path.write_text(json.dumps(document), encoding="utf-8")

    def mutate_feed(destination: Path) -> None:
        path = destination / "set_aside_report.json"
        document = _document(path)
        document["feed_digest"] = "0" * 64
        path.write_text(json.dumps(document), encoding="utf-8")

    _admit_refuses_after(tmp_path / "kept", mutate_kept, "ADMIT_KEPT")
    _admit_refuses_after(tmp_path / "feedd", mutate_feed, "ADMIT_FEED")


def test_t16_changed_second_manifest_row_count_refuses(tmp_path: Path) -> None:
    def mutate(destination: Path) -> None:
        path = destination / "feed" / "feed_manifest.json"
        document = _document(path)
        document["tables"][0]["row_count"] = 0
        path.write_text(json.dumps(document), encoding="utf-8")

    _admit_refuses_after(tmp_path, mutate, "ADMIT_FEED")


def test_t16_changed_second_manifest_key_refuses(tmp_path: Path) -> None:
    def mutate(destination: Path) -> None:
        path = destination / "feed" / "feed_manifest.json"
        document = _document(path)
        document["seed"] = "changed"
        path.write_text(json.dumps(document), encoding="utf-8")

    _admit_refuses_after(tmp_path, mutate, "ADMIT_FEED")


def test_t16_changed_second_coverage_refuses(tmp_path: Path) -> None:
    def mutate(destination: Path) -> None:
        path = destination / "feed" / "coverage.json"
        document = _document(path)
        document["in_scope"] = "changed"
        path.write_text(json.dumps(document), encoding="utf-8")

    _admit_refuses_after(tmp_path, mutate, "ADMIT_FEED")


def test_t16_changed_kept_manifest_refuses(tmp_path: Path) -> None:
    def mutate(destination: Path) -> None:
        path = destination / "as_it_came" / "feed_manifest.json"
        document = _document(path)
        document["seed"] = "changed"
        path.write_text(json.dumps(document), encoding="utf-8")

    _admit_refuses_after(tmp_path, mutate, "ADMIT_KEPT")


def test_t16_changed_kept_coverage_refuses(tmp_path: Path) -> None:
    def mutate(destination: Path) -> None:
        path = destination / "as_it_came" / "coverage.json"
        document = _document(path)
        document["in_scope"] = "changed"
        path.write_text(json.dumps(document), encoding="utf-8")

    _admit_refuses_after(tmp_path, mutate, "ADMIT_KEPT")


def test_t16_extra_file_at_each_place_refuses(tmp_path: Path) -> None:
    def extra_dest(destination: Path) -> None:
        (destination / "extra.txt").write_text("x", encoding="utf-8")

    def extra_feed(destination: Path) -> None:
        (destination / "feed" / "extra.txt").write_text("x", encoding="utf-8")

    def extra_kept(destination: Path) -> None:
        (destination / "as_it_came" / "extra.txt").write_text("x", encoding="utf-8")

    _admit_refuses_after(tmp_path / "d", extra_dest, "ADMIT_HASH")
    _admit_refuses_after(tmp_path / "f", extra_feed, "ADMIT_FEED")
    _admit_refuses_after(tmp_path / "k", extra_kept, "ADMIT_KEPT")


def test_t16_extra_file_at_destination_refuses(tmp_path: Path) -> None:
    def extra_dest(destination: Path) -> None:
        (destination / "extra.txt").write_text("x", encoding="utf-8")

    _admit_refuses_after(tmp_path, extra_dest, "ADMIT_HASH")


def test_t16_extra_file_in_feed_refuses(tmp_path: Path) -> None:
    def extra_feed(destination: Path) -> None:
        (destination / "feed" / "extra.txt").write_text("x", encoding="utf-8")

    _admit_refuses_after(tmp_path, extra_feed, "ADMIT_FEED")


def test_t16_extra_file_in_kept_refuses(tmp_path: Path) -> None:
    def extra_kept(destination: Path) -> None:
        (destination / "as_it_came" / "extra.txt").write_text("x", encoding="utf-8")

    _admit_refuses_after(tmp_path, extra_kept, "ADMIT_KEPT")


def test_t17_wage_tables_named_otherwise_lose_a_record(tmp_path: Path) -> None:
    files = [_wage_file(count="100", total="300000.00")]
    records = [_wage_record(index + 1, person(index)) for index in range(100)]
    records[0]["person_id"] = "N/A"
    bundle = write_bundle(
        tmp_path / "in",
        "wages.v1",
        {"salary_file": files, "salary_record": records},
        file_override={"salary_file": "files.csv", "salary_record": "records.csv"},
    )
    destination = tmp_path / "out"
    _call(bundle, destination, "wages.v1", tmp_path, _wage_deps())
    left = _rows(destination / "feed" / "records.csv")
    assert len(left) == 99
    file_row = _rows(destination / "feed" / "files.csv")[0]
    assert file_row["record_count"] == "99"
    total = sum(Decimal(row["net_salary"]) for row in left)
    assert Decimal(file_row["total_salaries"]) == total
    assert not (destination / "feed" / "salary_record.csv").exists()
    assert not (destination / "feed" / "salary_file.csv").exists()


def _closed_traceback(error: BaseException, banned: tuple[str, ...]) -> None:
    assert error.__cause__ is None
    assert error.__context__ is None
    text = "".join(traceback.format_exception(error))
    for item in banned:
        assert item not in text


def test_t18_unreadable_path_closed_word(tmp_path: Path) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    target = bundle / "residence.csv"
    target.chmod(0)
    try:
        with _refused("SET_ASIDE_REFUSED") as caught:
            _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    finally:
        target.chmod(0o644)
    _closed_traceback(caught.value, (str(tmp_path), "residence.csv", PERSON))


def test_t18_broken_json_closed_word(tmp_path: Path) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    (bundle / "feed_manifest.json").write_text("{", encoding="utf-8")
    with _refused("MANIFEST_INVALID") as caught:
        _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    _closed_traceback(caught.value, (str(tmp_path), "{", "feed_manifest.json"))


def test_t18_cleanup_error_closed_word(tmp_path: Path) -> None:
    rows = _residence_people(100)
    rows[0] = residence_row(person_id="N/A")
    rows[1]["housing_class"] = "not-a-class"
    bundle = residence_feed(tmp_path / "in", rows)
    destination = tmp_path / "out"
    cat = catalogue(tmp_path)

    def boom(*_args: object, **_kwargs: object) -> None:
        raise OSError("cleanup-failed")

    with patch.object(step, "_unlink_files", boom):
        with _refused("CHECK_UNLISTED") as caught:
            _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    assert caught.value.reason == "CHECK_UNLISTED"
    _closed_traceback(caught.value, (str(tmp_path), "cleanup-failed"))


def test_t18_scratch_make_error_closed_word(tmp_path: Path) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    main, centre = _register_file(tmp_path / "regs", bundle)
    tmp_path.chmod(0o555)
    try:
        with _refused("SET_ASIDE_REFUSED") as caught:
            set_aside(
                bundle,
                destination,
                "residence.v1",
                main,
                centre,
                cat,
                None,
                None,
            )
    finally:
        tmp_path.chmod(0o755)
    _closed_traceback(caught.value, (str(tmp_path), "Permission denied"))


def _watch_opens(target: Path) -> tuple[list[Path], Any]:
    seen: list[Path] = []
    real_open = open
    real_path_open = Path.open
    real_os_open = os.open

    def tracked_open(file: Any, *args: object, **kwargs: object) -> Any:
        seen.append(Path(file))
        return real_open(file, *args, **kwargs)

    def tracked_path_open(self: Path, *args: object, **kwargs: object) -> Any:
        seen.append(self)
        return real_path_open(self, *args, **kwargs)

    def tracked_os_open(path: Any, *args: object, **kwargs: object) -> Any:
        seen.append(Path(path))
        return real_os_open(path, *args, **kwargs)

    return seen, (tracked_open, tracked_path_open, tracked_os_open)


def _assert_unopened(seen: list[Path], target: Path) -> None:
    resolved = target.resolve()
    for item in seen:
        try:
            if item.resolve() == resolved:
                raise AssertionError("opened")
        except OSError:
            continue
    assert all(item != target for item in seen)


def test_t19_link_folder_pipe_and_table_link_refuse(tmp_path: Path) -> None:
    cat = catalogue(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("secret-bytes", encoding="utf-8")

    def run_case(label: str, plant: Any, watched: Path) -> None:
        bundle, _, destination = _ready_residence(tmp_path, label)
        plant(bundle)
        seen, trackers = _watch_opens(watched)
        with (
            patch("builtins.open", trackers[0]),
            patch.object(Path, "open", trackers[1]),
            patch("os.open", trackers[2]),
        ):
            with _refused("SET_ASIDE_REFUSED"):
                _call(
                    bundle,
                    destination,
                    "residence.v1",
                    tmp_path,
                    catalogue_path=cat,
                )
        _assert_unopened(seen, watched)

    def plant_out(bundle: Path) -> None:
        (bundle / "extra").symlink_to(outside)

    def plant_in(bundle: Path) -> None:
        (bundle / "extra").symlink_to(bundle / "residence.csv")

    def plant_dir(bundle: Path) -> None:
        (bundle / "extra").mkdir()

    def plant_pipe(bundle: Path) -> None:
        os.mkfifo(bundle / "extra")

    def plant_table(bundle: Path) -> None:
        table = bundle / "residence.csv"
        held = tmp_path / "held-residence.csv"
        held.write_bytes(table.read_bytes())
        table.unlink()
        table.symlink_to(held)

    run_case("out", plant_out, outside)
    run_case("inn", plant_in, tmp_path / "inn" / "residence.csv")
    bundle_dir, _, dest_dir = _ready_residence(tmp_path, "dir")
    plant_dir(bundle_dir)
    with _refused("SET_ASIDE_REFUSED"):
        _call(bundle_dir, dest_dir, "residence.v1", tmp_path, catalogue_path=cat)
    bundle_pipe, _, dest_pipe = _ready_residence(tmp_path, "pipe")
    plant_pipe(bundle_pipe)
    with _refused("SET_ASIDE_REFUSED"):
        _call(bundle_pipe, dest_pipe, "residence.v1", tmp_path, catalogue_path=cat)
    held = tmp_path / "held-residence.csv"
    run_case("tbl", plant_table, held)


def test_t19_admission_link_and_report_refuse(tmp_path: Path) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    outside = tmp_path / "outside-admit.txt"
    outside.write_text("secret-bytes", encoding="utf-8")
    (destination / "extra").symlink_to(outside)
    seen, trackers = _watch_opens(outside)
    with (
        patch("builtins.open", trackers[0]),
        patch.object(Path, "open", trackers[1]),
        patch("os.open", trackers[2]),
    ):
        with _refused("ADMIT_HASH"):
            _admit(destination, "residence.v1", tmp_path, catalogue_path=cat)
    _assert_unopened(seen, outside)
    (destination / "extra").unlink()
    report = destination / "set_aside_report.json"
    held = tmp_path / "held-report.json"
    held.write_bytes(report.read_bytes())
    report.unlink()
    report.symlink_to(held)
    seen, trackers = _watch_opens(held)
    with (
        patch("builtins.open", trackers[0]),
        patch.object(Path, "open", trackers[1]),
        patch("os.open", trackers[2]),
    ):
        with _refused("ADMIT_REPORT"):
            _admit(destination, "residence.v1", tmp_path, catalogue_path=cat)
    _assert_unopened(seen, held)


def _identity_of(path: Path) -> tuple[int, int]:
    info = os.lstat(path)
    return info.st_dev, info.st_ino


def _whole(path: Path) -> tuple[tuple[int, int], Any]:
    """The identity of a name and everything it holds, a link read not followed."""
    assert os.path.lexists(path)
    if path.is_symlink():
        return _identity_of(path), os.readlink(path)
    return _identity_of(path), {
        item.name: item.read_bytes() for item in sorted(path.iterdir())
    }


def _caught(call: Callable[[], None]) -> BaseException | None:
    try:
        call()
    except BaseException as error:
        return error
    return None


def _refusal(call: Callable[[], None], word: str) -> SetAsideRefusal:
    """The call ends in a fresh refusal with exactly this closed word."""
    error = _caught(call)
    assert isinstance(error, SetAsideRefusal), type(error).__name__
    assert error.reason == word
    assert str(error) == word
    return error


def _nothing_left(folder: Path) -> None:
    assert [item.name for item in folder.iterdir() if "setaside-" in item.name] == []


def _only_empty_folders(
    folder: Path, error: SetAsideRefusal, *, itself: bool = True
) -> None:
    """The own folder that somebody moved: no file in it, and every folder counted."""
    inner = list(folder.rglob("*"))
    assert [item for item in inner if item.is_symlink() or not item.is_dir()] == []
    assert error.folders_left == len(inner) + itself


def _files_gone(folder: Path, error: SetAsideRefusal) -> None:
    """After a refusal no file of the step is left, only its own empty folders,
    and the refusal says how many."""
    left = [
        item
        for top in folder.iterdir()
        if top.name.startswith("setaside-")
        for item in (top, *top.rglob("*"))
    ]
    assert [item for item in left if item.is_symlink() or not item.is_dir()] == []
    assert error.folders_left == len(left)


@contextmanager
def _watching(outside: Path) -> Iterator[list[str]]:
    """Every opening whose descriptor is the outside file, however it is named."""
    info = os.stat(outside)
    wanted = (info.st_dev, info.st_ino)
    opened: list[str] = []
    real_os_open, real_open, real_path_open = os.open, open, Path.open

    def note(descriptor: int) -> None:
        seen = os.fstat(descriptor)
        if (seen.st_dev, seen.st_ino) == wanted:
            opened.append("opened")

    def os_open(*args: Any, **kwargs: Any) -> int:
        descriptor = real_os_open(*args, **kwargs)
        note(descriptor)
        return descriptor

    def plain_open(*args: Any, **kwargs: Any) -> Any:
        handle = real_open(*args, **kwargs)
        note(handle.fileno())
        return handle

    def path_open(self: Path, *args: Any, **kwargs: Any) -> Any:
        handle = real_path_open(self, *args, **kwargs)
        note(handle.fileno())
        return handle

    with (
        patch("os.open", os_open),
        patch("builtins.open", plain_open),
        patch.object(Path, "open", path_open),
    ):
        yield opened


@contextmanager
def _moment(
    moment: str,
    folder: Path,
    exchange: Callable[[], None],
    done: list[str],
    trigger: str = "residence.csv",
) -> Iterator[None]:
    """Run the exchange once at a named moment of the copying of one folder:
    listed (after the listing and before the opening), opened (after the
    opening of the trigger and before the end of the copying) or copied."""
    wanted = _identity_of(folder)
    poured = _identity_of(folder / trigger)
    real_pin, real_pour, real_check = step._pin_members, step._pour, step.check_feed

    def pin_members(own: Any, pin: Any, names: Any, word: str) -> Any:
        leaves = real_pin(own, pin, names, word)
        info = os.fstat(pin.parent)
        if not done and (info.st_dev, info.st_ino) == wanted:
            exchange()
        return leaves

    def pour(incoming: Any, outgoing: Any = None) -> str:
        info = os.fstat(incoming.fileno())
        if not done and outgoing is not None and (info.st_dev, info.st_ino) == poured:
            exchange()
        return real_pour(incoming, outgoing)

    def check(*args: Any, **kwargs: Any) -> Report:
        if not done:
            exchange()
        return real_check(*args, **kwargs)

    name, replacement = {
        "listed": ("_pin_members", pin_members),
        "opened": ("_pour", pour),
        "opened-later": ("_pour", pour),
        "copied": ("check_feed", check),
    }[moment]
    with patch.object(step, name, replacement):
        yield


@pytest.mark.parametrize("other", ("empty", "filled", "dangling"))
def test_t20_what_stands_at_the_destination_before_the_rename_stays(
    tmp_path: Path, other: str
) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    real = step._put_in_place
    before: list[Any] = []

    def late(own: Any, name: str) -> None:
        if other == "dangling":
            destination.symlink_to(tmp_path / "nowhere")
        else:
            destination.mkdir()
        if other == "filled":
            (destination / "held.txt").write_text("held", encoding="utf-8")
        before.append(_whole(destination))
        real(own, name)

    with patch.object(step, "_put_in_place", late):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "DESTINATION_PRESENT",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert len(before) == 1
    assert _whole(destination) == before[0]
    _files_gone(tmp_path, error)


def test_t20_no_empty_destination_is_made_first(tmp_path: Path) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    real = step._put_in_place
    present: list[bool] = []
    made: list[tuple[int, int]] = []

    def watch(own: Any, name: str) -> None:
        present.append(os.path.lexists(destination))
        made.append(_identity_of(own.path))
        real(own, name)

    with patch.object(step, "_put_in_place", watch):
        _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    assert present == [False]
    assert [_identity_of(destination)] == made
    assert sorted(os.listdir(destination)) == sorted(step.DEST_MEMBERS)
    _nothing_left(tmp_path)


def test_t20_a_system_without_the_rename_refuses_with_no_fallback(
    tmp_path: Path,
) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    plain: list[str] = []

    def never(*_args: Any, **_kwargs: Any) -> None:
        plain.append("plain rename")

    with (
        patch.object(pinned, "_LIBC", object()),
        patch("os.rename", never),
        patch("os.replace", never),
    ):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "SET_ASIDE_REFUSED",
        )
    assert plain == []
    assert not os.path.lexists(destination)
    _files_gone(tmp_path, error)


@pytest.mark.parametrize("how", ("refusal", "interruption"))
@pytest.mark.parametrize("other", ("empty", "filled"))
def test_t21_another_folder_under_the_own_name_survives_the_clearing(
    tmp_path: Path, how: str, other: str
) -> None:
    rows = _residence_people(100)
    rows[0] = residence_row(person_id="N/A")
    if how == "refusal":
        rows[1]["housing_class"] = "not-a-class"
    bundle = residence_feed(tmp_path / "in", rows)
    cat = catalogue(tmp_path)
    destination = tmp_path / "out"
    real = step._clear
    state: dict[str, Any] = {}

    def exchanged(own: Any, refused: bool) -> bool:
        if not state:
            os.rename(own.path, tmp_path / "moved-away")
            own.path.mkdir()
            if other == "filled":
                (own.path / "theirs.txt").write_text("theirs", encoding="utf-8")
            state["path"] = own.path
            state["whole"] = _whole(own.path)
        return real(own, refused)

    with ExitStack() as stack:
        stack.enter_context(patch.object(step, "_clear", exchanged))
        if how == "interruption":
            stack.enter_context(
                patch.object(step, "check_feed", side_effect=KeyboardInterrupt)
            )
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "CHECK_UNLISTED" if how == "refusal" else "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert "path" in state and "whole" in state
    assert _whole(state["path"]) == state["whole"]
    _only_empty_folders(tmp_path / "moved-away", error)
    assert not os.path.lexists(destination)


@pytest.mark.parametrize("kind", ("link", "file"))
@pytest.mark.parametrize("moment", ("listed", "opened", "opened-later", "copied"))
def test_t22_a_member_exchanged_refuses_and_nothing_outside_is_opened(
    tmp_path: Path, kind: str, moment: str
) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("secret-bytes", encoding="utf-8")
    victim = bundle / ("coverage.json" if moment == "opened-later" else "residence.csv")
    done: list[str] = []

    def exchange() -> None:
        os.rename(victim, tmp_path / "taken-away")
        if kind == "link":
            victim.symlink_to(outside)
        else:
            victim.write_bytes(b"other-bytes")
        done.append(moment)

    with _moment(moment, bundle, exchange, done), _watching(outside) as opened:
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "SOURCE_CHANGED" if moment == "copied" else "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert done == [moment]
    assert opened == []
    assert not os.path.lexists(destination)
    _files_gone(tmp_path, error)


@pytest.mark.parametrize("which", ("folder", "above"))
@pytest.mark.parametrize("moment", ("listed", "opened", "copied"))
def test_t23_the_folder_that_came_or_the_one_above_it_exchanged(
    tmp_path: Path, which: str, moment: str
) -> None:
    rows = _residence_people(100)
    rows[0] = residence_row(person_id="N/A")
    (tmp_path / "above").mkdir()
    bundle = residence_feed(tmp_path / "above" / "in", rows)
    cat = catalogue(tmp_path / "cat")
    destination = tmp_path / "out"
    victim = bundle if which == "folder" else bundle.parent
    done: list[str] = []

    def exchange() -> None:
        os.rename(victim, tmp_path / "taken-away")
        shutil.copytree(tmp_path / "taken-away", victim)
        done.append(moment)

    with _moment(moment, bundle, exchange, done):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "SOURCE_CHANGED" if moment == "copied" else "MISSING_FILE",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert done == [moment]
    assert not os.path.lexists(destination)
    _files_gone(tmp_path, error)


@pytest.mark.parametrize("which", ("destination", "as_it_came", "feed"))
@pytest.mark.parametrize("moment", ("listed", "opened", "copied"))
def test_t23_the_admitted_destination_or_one_of_its_folders_exchanged(
    tmp_path: Path, which: str, moment: str
) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    victim = destination if which == "destination" else destination / which
    done: list[str] = []

    def exchange() -> None:
        os.rename(victim, tmp_path / "taken-away")
        shutil.copytree(tmp_path / "taken-away", victim)
        inner = victim if which != "destination" else victim / "feed"
        changed = inner / "coverage.json"
        assert changed.is_file()
        changed.write_bytes(changed.read_bytes() + b" ")
        done.append(moment)

    trigger = "set_aside_report.json" if which == "destination" else "residence.csv"
    with _moment(moment, victim, exchange, done, trigger):
        error = _refusal(
            lambda: _admit(destination, "residence.v1", tmp_path, catalogue_path=cat),
            "SOURCE_CHANGED" if moment == "copied" else "ADMIT_HASH",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert done == [moment]
    _files_gone(tmp_path, error)


SLOTS = ("register", "centre", "catalogue", "activity", "occupation")


def _other_inputs(tmp_path: Path, bundle: Path) -> dict[str, Path]:
    main, centre = _register_file(tmp_path / "regs", bundle)
    maps = tmp_path / "maps"
    maps.mkdir()
    paths = {
        "register": main,
        "centre": centre,
        "catalogue": catalogue(tmp_path / "cat-other"),
        "activity": maps / "activity.csv",
        "occupation": maps / "occupation.csv",
    }
    paths["activity"].write_text("invented,activity,map\n", encoding="utf-8")
    paths["occupation"].write_text("invented,occupation,map\n", encoding="utf-8")
    return paths


def _dependencies(paths: dict[str, Path]) -> FeedDependencies:
    return FeedDependencies(
        activity_map=paths["activity"], occupation_map=paths["occupation"]
    )


def _run_with(bundle: Path, destination: Path, paths: dict[str, Path]) -> None:
    set_aside(
        bundle,
        destination,
        "residence.v1",
        paths["register"],
        paths["centre"],
        paths["catalogue"],
        _dependencies(paths),
        None,
    )


def _handed(arguments: tuple[Any, ...]) -> dict[str, Path]:
    assert len(arguments) == 7
    return {
        "register": arguments[2],
        "centre": arguments[3],
        "catalogue": arguments[4],
        "activity": arguments[5].activity_map,
        "occupation": arguments[5].occupation_map,
    }


@pytest.mark.parametrize("slot", SLOTS)
@pytest.mark.parametrize("place", ("link", "vault"))
def test_t24_other_input_as_a_link_or_in_the_vault_refuses_unopened(
    tmp_path: Path, slot: str, place: str
) -> None:
    bundle, _cat, destination = _ready_residence(tmp_path)
    paths = _other_inputs(tmp_path, bundle)
    if place == "link":
        held = tmp_path / f"held-{slot}"
        os.rename(paths[slot], held)
        paths[slot].symlink_to(held)
    else:
        (tmp_path / "data" / "vault").mkdir(parents=True)
        held = tmp_path / "data" / "vault" / paths[slot].name
        os.rename(paths[slot], held)
        paths[slot] = held
    with _watching(held) as opened:
        error = _refusal(
            lambda: _run_with(bundle, destination, paths), "SET_ASIDE_REFUSED"
        )
    _closed_traceback(error, (str(tmp_path),))
    assert opened == []
    assert not os.path.lexists(destination)
    _files_gone(tmp_path, error)


@pytest.mark.parametrize("slot", SLOTS)
def test_t24_other_input_exchanged_after_it_was_copied(
    tmp_path: Path, slot: str
) -> None:
    bundle, _cat, destination = _ready_residence(tmp_path)
    paths = _other_inputs(tmp_path, bundle)
    original = paths[slot].read_bytes()
    real = step.check_feed
    facts: dict[str, Any] = {}

    def check(*arguments: Any, **named: Any) -> Report:
        if not facts:
            os.rename(paths[slot], tmp_path / "taken-away")
            paths[slot].write_bytes(b"exchanged\n")
            handed = _handed(arguments)[slot]
            facts["handed"] = handed
            facts["bytes"] = handed.read_bytes() if handed.is_file() else None
        return real(*arguments, **named)

    with patch.object(step, "check_feed", check):
        _run_with(bundle, destination, paths)
    assert "handed" in facts and "bytes" in facts
    assert facts["handed"] != paths[slot]
    assert facts["bytes"] == original
    assert destination.is_dir()
    _nothing_left(tmp_path)


@pytest.mark.parametrize("slot", SLOTS)
def test_t24_other_input_absent_stays_absent(tmp_path: Path, slot: str) -> None:
    bundle, _cat, destination = _ready_residence(tmp_path)
    paths = _other_inputs(tmp_path, bundle)
    paths[slot].unlink()
    today = check_feed(
        bundle,
        "residence.v1",
        paths["register"],
        paths["centre"],
        paths["catalogue"],
        _dependencies(paths),
        None,
    )
    real = step.check_feed
    facts: dict[str, Any] = {}

    def check(*arguments: Any, **named: Any) -> Report:
        report = real(*arguments, **named)
        if not facts:
            handed = _handed(arguments)[slot]
            facts["handed"] = handed
            facts["there"] = os.path.lexists(handed)
            facts["report"] = report
        return report

    with patch.object(step, "check_feed", check):
        error = _caught(lambda: _run_with(bundle, destination, paths))
    assert "handed" in facts and "there" in facts and "report" in facts
    assert facts["handed"] != paths[slot]
    assert facts["there"] is False
    assert facts["report"] == today
    unlisted = any(
        entry.verdict == "refuse" and (entry.rule_id, entry.reason) not in step.LISTED
        for entry in today.entries
    )
    if unlisted:
        assert isinstance(error, SetAsideRefusal)
        assert error.reason == "CHECK_UNLISTED"
        _files_gone(tmp_path, error)
    else:
        assert error is None
        _nothing_left(tmp_path)


def test_t24_a_path_that_is_not_given_stays_not_given(tmp_path: Path) -> None:
    bundle, _cat, destination = _ready_residence(tmp_path)
    paths = _other_inputs(tmp_path, bundle)
    real = step.check_feed
    seen: list[tuple[Any, ...]] = []

    def check(*arguments: Any, **named: Any) -> Report:
        seen.append(arguments)
        return real(*arguments, **named)

    with patch.object(step, "check_feed", check):
        error = _caught(
            lambda: set_aside(
                bundle,
                destination,
                "residence.v1",
                paths["register"],
                paths["centre"],
                None,
                FeedDependencies(),
                None,
            )
        )
    assert error is None or isinstance(error, SetAsideRefusal)
    assert seen
    assert seen[0][4] is None
    assert seen[0][5].activity_map is None
    assert seen[0][5].occupation_map is None
    _files_gone(tmp_path, error)


@pytest.mark.parametrize("stop", (KeyboardInterrupt, SystemExit))
@pytest.mark.parametrize("where", ("work", "clearing", "rename"))
@pytest.mark.parametrize("entry", ("set_aside", "admit"))
def test_t25_an_interruption_ends_in_a_closed_word(
    tmp_path: Path, stop: type[BaseException], where: str, entry: str
) -> None:
    rows = _residence_people(100)
    rows[0] = residence_row(person_id="N/A")
    if entry == "set_aside" and where == "clearing":
        rows[1]["housing_class"] = "not-a-class"
    bundle = residence_feed(tmp_path / "in", rows)
    cat = catalogue(tmp_path / "cat")
    destination = tmp_path / "out"
    if entry == "admit":
        _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
        before = _folder_digest(destination)
    real_clear = step._clear
    hits: list[str] = []

    def work(*_arguments: Any, **_named: Any) -> Report:
        hits.append("work")
        raise stop()

    def clearing(own: Any, refused: bool) -> bool:
        if not hits:
            hits.append("clearing")
            raise stop()
        return real_clear(own, refused)

    def failed_rename(_own: Any, _name: str) -> None:
        raise FileExistsError(17, "planted", str(tmp_path))

    patches = {
        "work": [patch.object(step, "check_feed", work)],
        "clearing": [patch.object(step, "_clear", clearing)],
        "rename": [
            patch.object(step, "_put_in_place", failed_rename),
            patch.object(step, "_clear", clearing),
        ],
    }[where]
    word = {
        "work": "SET_ASIDE_REFUSED",
        "clearing": "CHECK_UNLISTED" if entry == "set_aside" else "SET_ASIDE_REFUSED",
        # the admission publishes nothing, so there only its clearing is stopped
        "rename": (
            "DESTINATION_PRESENT" if entry == "set_aside" else "SET_ASIDE_REFUSED"
        ),
    }[where]

    def call() -> None:
        if entry == "admit":
            _admit(destination, "residence.v1", tmp_path, catalogue_path=cat)
        else:
            _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)

    with ExitStack() as stack:
        for item in patches:
            stack.enter_context(item)
        error = _refusal(call, word)
    _closed_traceback(error, (str(tmp_path),))
    assert len(hits) == 1
    _files_gone(tmp_path, error)
    if entry == "admit":
        assert _folder_digest(destination) == before
    else:
        assert not os.path.lexists(destination)


def test_t25_a_second_interruption_while_clearing_ends_the_same_way(
    tmp_path: Path,
) -> None:
    rows = _residence_people(100)
    rows[0] = residence_row(person_id="N/A")
    rows[1]["housing_class"] = "not-a-class"
    bundle = residence_feed(tmp_path / "in", rows)
    cat = catalogue(tmp_path)
    destination = tmp_path / "out"
    real_clear = step._clear
    hits: list[str] = []

    def clearing(own: Any, refused: bool) -> bool:
        if len(hits) < 2:
            hits.append("clearing")
            raise KeyboardInterrupt
        return real_clear(own, refused)

    with patch.object(step, "_clear", clearing):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "CHECK_UNLISTED",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert hits == ["clearing", "clearing"]
    assert not os.path.lexists(destination)
    _files_gone(tmp_path, error)


def test_t26_fifty_megabytes_are_copied_and_compared_in_pieces(
    tmp_path: Path,
) -> None:
    came = tmp_path / "came"
    came.mkdir()
    table = came / "table.csv"
    expected = hashlib.sha256()
    with table.open("wb") as handle:
        for index in range(50):
            piece = bytes([index]) * (1024 * 1024)
            expected.update(piece)
            handle.write(piece)
    del piece
    assert table.stat().st_size == 50 * 1024 * 1024
    held = tmp_path / "held"
    held.mkdir()
    into = os.open(held, os.O_RDONLY | os.O_DIRECTORY)
    limit = 8 * 1024 * 1024
    tracemalloc.start()
    try:
        with ExitStack() as stack:
            folder = stack.enter_context(pinned.root(came, "MISSING_FILE"))
            leaf = stack.enter_context(pinned.target(folder, "table.csv", create=False))
            own = step._Own()
            stack.enter_context(own.stack)
            place = step._Folder(-1, "held", into, _identity_of(held))
            copied = step._copy_member(own, folder, leaf, place, "SET_ASIDE_REFUSED")
        copy_peak = tracemalloc.get_traced_memory()[1]
        tracemalloc.reset_peak()
        same = step._same_bytes(table, held / "table.csv")
        compare_peak = tracemalloc.get_traced_memory()[1]
    finally:
        tracemalloc.stop()
        os.close(into)
    assert copied == expected.hexdigest()
    assert (held / "table.csv").stat().st_size == 50 * 1024 * 1024
    assert same is True
    assert copy_peak < limit
    assert compare_peak < limit
    with (held / "table.csv").open("r+b") as handle:
        handle.seek(-1, os.SEEK_END)
        handle.write(b"\x00")
    assert step._same_bytes(table, held / "table.csv") is False


@pytest.mark.parametrize("inside", ("filled", "open to others", "empty and closed"))
def test_t27_a_folder_put_under_the_name_before_the_opening_is_not_touched(
    tmp_path: Path, inside: str
) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    real_open = os.open
    theirs: list[Path] = []
    before: list[Any] = []

    def exchanged(path: Any, *args: Any, **kwargs: Any) -> int:
        if not theirs and str(path).startswith("setaside-"):
            place = tmp_path / str(path)
            os.rename(place, tmp_path / "moved-away")
            place.mkdir(0o700)
            if inside == "filled":
                (place / "theirs.txt").write_text("theirs", encoding="utf-8")
            elif inside == "open to others":
                place.chmod(0o755)
            theirs.append(place)
            before.append((_identity_of(place), _whole(place)))
        return real_open(path, *args, **kwargs)

    with patch("os.open", exchanged):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert len(theirs) == 1
    assert (_identity_of(theirs[0]), _whole(theirs[0])) == before[0]
    assert not os.path.lexists(destination)


@pytest.mark.parametrize("what", ("filled", "open to others"))
def test_t27_the_very_folder_changed_before_its_opening_is_not_taken(
    tmp_path: Path, what: str
) -> None:
    """The identity still fits; what stands in it, or its rights, does not."""
    bundle, cat, destination = _ready_residence(tmp_path)
    real_open = os.open
    before: list[tuple[Path, Any]] = []

    def changed(path: Any, *args: Any, **kwargs: Any) -> int:
        if not before and str(path).startswith("setaside-"):
            place = tmp_path / str(path)
            if what == "filled":
                (place / "theirs.txt").write_text("theirs", encoding="utf-8")
            else:
                place.chmod(0o755)
            before.append((place, _whole(place)))
        return real_open(path, *args, **kwargs)

    with patch("os.open", changed):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    ((place, stood),) = before
    assert _whole(place) == stood
    assert not os.path.lexists(destination)


def test_t27_a_run_that_would_pass_never_takes_away_an_empty_folder_of_another(
    tmp_path: Path,
) -> None:
    """The admission clears its own folder at its good end as well."""
    bundle, cat, destination = _ready_residence(tmp_path)
    _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    real_open = os.open
    theirs: list[tuple[Path, tuple[int, int]]] = []

    def exchanged(path: Any, *args: Any, **kwargs: Any) -> int:
        if not theirs and str(path).startswith("setaside-"):
            place = tmp_path / str(path)
            os.rename(place, tmp_path / "moved-away")
            place.mkdir(0o700)
            theirs.append((place, _identity_of(place)))
        return real_open(path, *args, **kwargs)

    with patch("os.open", exchanged):
        error = _refusal(
            lambda: _admit(destination, "residence.v1", tmp_path, catalogue_path=cat),
            "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    ((place, identity),) = theirs
    assert _identity_of(place) == identity


@pytest.mark.parametrize("name", ("as_it_came", "feed"))
def test_t27_an_inner_folder_exchanged_before_its_opening_refuses(
    tmp_path: Path, name: str
) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    real_open = os.open
    theirs: list[Path] = []

    def exchanged(path: Any, *args: Any, **kwargs: Any) -> int:
        if not theirs and path == name and kwargs.get("dir_fd") is not None:
            (own,) = tmp_path.glob("setaside-*")
            os.rename(own / name, tmp_path / "moved-away")
            (own / name).mkdir(0o700)
            theirs.append(own / name)
        return real_open(path, *args, **kwargs)

    with patch("os.open", exchanged):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert len(theirs) == 1
    assert not os.path.lexists(destination)


@pytest.mark.parametrize("when", ("before the rename", "after the rename"))
def test_t28_a_parent_exchanged_at_the_publication_refuses(
    tmp_path: Path, when: str
) -> None:
    """The rename goes through the held parent, which no longer has its name."""
    bundle, cat, _unused = _ready_residence(tmp_path)
    place = tmp_path / "place"
    place.mkdir(0o755)
    away = tmp_path / "moved-away"
    destination = place / "out"
    real = step._put_in_place
    before: list[Any] = []

    def exchange() -> None:
        os.rename(place, away)
        place.mkdir(0o755)
        (place / "theirs.txt").write_text("theirs", encoding="utf-8")
        before.append((_identity_of(place), _whole(place)))

    def exchanged(own: Any, name: str) -> None:
        if when == "before the rename":
            exchange()
        real(own, name)
        if when == "after the rename":
            exchange()

    with patch.object(step, "_put_in_place", exchanged):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert len(before) == 1
    assert (_identity_of(place), _whole(place)) == before[0]
    assert not os.path.lexists(destination)
    _only_empty_folders(away, error, itself=False)


def test_t28_a_folder_exchanged_before_the_publication_refuses_and_stands(
    tmp_path: Path,
) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    real = step._put_in_place
    before: list[Any] = []

    def exchanged(own: Any, name: str) -> None:
        os.rename(own.path, tmp_path / "moved-away")
        own.path.mkdir(0o700)
        (own.path / "theirs.txt").write_text("theirs", encoding="utf-8")
        before.append(_whole(own.path))
        real(own, name)

    with patch.object(step, "_put_in_place", exchanged):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert len(before) == 1
    assert _whole(destination) == before[0]
    _only_empty_folders(tmp_path / "moved-away", error)


@pytest.mark.parametrize("kind", ("link", "file"))
def test_t29_the_report_is_made_new_and_never_through_a_link(
    tmp_path: Path, kind: str
) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    outside = tmp_path / "outside.txt"
    outside.write_text("theirs", encoding="utf-8")
    real = step._scrubbed_report
    planted: list[Path] = []
    stood: list[tuple[int, int]] = []

    def plant(kept: Path, feed_dir: Path, contract: str, stats: Any) -> Any:
        document = real(kept, feed_dir, contract, stats)
        name = feed_dir.parent / "set_aside_report.json"
        if kind == "link":
            name.symlink_to(outside)
        else:
            os.link(outside, name)
        planted.append(name)
        stood.append(_identity_of(name))
        return document

    with patch.object(step, "_scrubbed_report", plant):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert len(planted) == 1
    assert outside.read_text(encoding="utf-8") == "theirs"
    assert not os.path.lexists(destination)
    assert [_identity_of(planted[0])] == stood
    planted[0].unlink()
    _files_gone(tmp_path, error)


@pytest.mark.parametrize("folder", ("as_it_came", "feed"))
def test_t30_the_inner_folders_come_from_the_held_destination(
    tmp_path: Path, folder: str
) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    other = tmp_path / "other"
    shutil.copytree(destination, other)
    outside = other / folder / "residence.csv"
    assert outside.is_file()
    real = step._take_members
    done: list[str] = []

    def exchanged(*args: Any, **kwargs: Any) -> Any:
        came = real(*args, **kwargs)
        if not done:
            assert list(came.leaves) == ["set_aside_report.json"]
            os.rename(destination, tmp_path / "taken-away")
            os.rename(other, destination)
            done.append("exchanged")
        return came

    with patch.object(step, "_take_members", exchanged), _watching(outside) as opened:
        error = _refusal(
            lambda: _admit(destination, "residence.v1", tmp_path, catalogue_path=cat),
            "ADMIT_HASH",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert done == ["exchanged"]
    assert opened == []
    _files_gone(tmp_path, error)


def test_t30_the_second_inner_folder_comes_from_the_held_destination(
    tmp_path: Path,
) -> None:
    """The exchange comes after `as_it_came` was copied, before `feed` is held."""
    bundle, cat, destination = _ready_residence(tmp_path)
    _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    other = tmp_path / "other"
    shutil.copytree(destination, other)
    outside = other / "feed" / "residence.csv"
    assert outside.is_file()
    real = step._pin_inner
    asked: list[str] = []

    def exchanged(own: Any, root: Any, name: str, word: str) -> Any:
        asked.append(name)
        if name == "feed":
            (seen,) = tmp_path.glob("setaside-*/seen/as_it_came")
            assert (seen / "residence.csv").is_file()
            os.rename(destination, tmp_path / "taken-away")
            os.rename(other, destination)
        return real(own, root, name, word)

    with patch.object(step, "_pin_inner", exchanged), _watching(outside) as opened:
        error = _refusal(
            lambda: _admit(destination, "residence.v1", tmp_path, catalogue_path=cat),
            "ADMIT_HASH",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert asked == ["as_it_came", "feed"]
    assert opened == []
    _files_gone(tmp_path, error)


@pytest.mark.parametrize(
    ("place", "above", "word"),
    (
        (0o775, 0o755, "PLACE_OPEN_TO_OTHERS"),
        (0o757, 0o755, "PLACE_OPEN_TO_OTHERS"),
        (0o1777, 0o755, "PLACE_OPEN_TO_OTHERS"),
        (0o755, 0o777, "PLACE_OPEN_TO_OTHERS"),
        (0o755, 0o775, "PLACE_OPEN_TO_OTHERS"),
        (0o755, 0o1777, None),
        (0o700, 0o755, None),
    ),
)
def test_t31_a_place_that_others_may_write_in_refuses_at_once(
    tmp_path: Path, place: int, above: int, word: str | None
) -> None:
    bundle, cat, _unused = _ready_residence(tmp_path)
    parent = tmp_path / "above" / "place"
    parent.mkdir(parents=True)
    parent.chmod(place)
    parent.parent.chmod(above)
    destination = parent / "out"

    def call() -> None:
        _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)

    if word is None:
        call()
        assert sorted(os.listdir(destination)) == sorted(step.DEST_MEMBERS)
        return
    with patch.object(step, "_make_own", side_effect=AssertionError("too late")):
        error = _refusal(call, word)
    _closed_traceback(error, (str(tmp_path),))
    assert list(parent.iterdir()) == []


@pytest.mark.parametrize(
    ("which", "owner"),
    (
        ("place", "another"),
        ("above", "another"),
        ("above", "unmapped"),
        ("place", "root"),
    ),
)
def test_t31_a_place_of_another_account_refuses(
    tmp_path: Path, which: str, owner: str
) -> None:
    parent = tmp_path / "above" / "place"
    parent.mkdir(parents=True)
    foreign = _identity_of(parent if which == "place" else parent.parent)
    numbers = {"another": os.geteuid() + 1, "unmapped": 65534, "root": 0}
    real = os.fstat

    def owned(descriptor: int) -> os.stat_result:
        info = real(descriptor)
        if (info.st_dev, info.st_ino) != foreign:
            return info
        fields = list(info)
        fields[stat.ST_UID] = numbers[owner]
        return os.stat_result(fields)

    with pinned.root(parent, "SET_ASIDE_REFUSED") as held, patch("os.fstat", owned):
        error = _refusal(lambda: step._only_this_user(held), "PLACE_OPEN_TO_OTHERS")
    _closed_traceback(error, (str(tmp_path),))


@pytest.mark.parametrize("place", ("the feed itself", "beneath it"))
def test_t32_a_destination_inside_the_feed_refuses(tmp_path: Path, place: str) -> None:
    bundle, cat, _unused = _ready_residence(tmp_path)
    before = _whole(bundle)
    destination = bundle if place == "the feed itself" else bundle / "out"
    with patch.object(step, "_pin_above") as reached:
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert reached.call_count == 0
    assert _whole(bundle) == before
    assert not (bundle / "out").exists()


def test_t32_a_destination_that_cannot_be_looked_at_counts_as_present(
    tmp_path: Path,
) -> None:
    real = os.stat
    intended = _identity_of(tmp_path)
    denied_at: list[tuple[int, int]] = []

    def denied(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
        descriptor = kwargs.get("dir_fd")
        if path == "out" and descriptor is not None:
            info = os.fstat(descriptor)
            identity = info.st_dev, info.st_ino
            if identity == intended:
                denied_at.append(identity)
                raise PermissionError(13, "denied", str(path))
        return real(path, *args, **kwargs)

    bundle, cat, _unused = _ready_residence(tmp_path)
    destination = tmp_path / "out"
    with patch("os.stat", denied):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "DESTINATION_PRESENT",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert denied_at == [intended]
    assert not os.path.lexists(destination)
    _files_gone(tmp_path, error)


def test_t32_a_contract_that_the_step_does_not_know_refuses(tmp_path: Path) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    error = _refusal(
        lambda: _call(bundle, destination, "movement.v1", tmp_path, catalogue_path=cat),
        "CONTRACT_UNKNOWN",
    )
    _closed_traceback(error, (str(tmp_path),))
    assert not os.path.lexists(destination)
    _files_gone(tmp_path, error)


def test_t32_an_own_folder_of_another_account_is_not_taken(tmp_path: Path) -> None:
    real_open, real_fstat = os.open, os.fstat
    made: list[int] = []

    def noted(path: Any, *args: Any, **kwargs: Any) -> int:
        descriptor = real_open(path, *args, **kwargs)
        if str(path).startswith("setaside-"):
            made.append(descriptor)
        return descriptor

    def owned(descriptor: int) -> os.stat_result:
        info = real_fstat(descriptor)
        if descriptor not in made:
            return info
        fields = list(info)
        fields[stat.ST_UID] = os.geteuid() + 1
        return os.stat_result(fields)

    bundle, cat, destination = _ready_residence(tmp_path)
    with patch("os.open", noted), patch("os.fstat", owned):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert len(made) == 1
    assert not os.path.lexists(destination)
    assert len(list(tmp_path.glob("setaside-*"))) == 1


def test_t32_the_own_folder_exchanged_in_the_middle_of_the_work(
    tmp_path: Path,
) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    real = step._count_faults
    before: list[tuple[Path, tuple[int, int], str]] = []

    def exchanged(kept: Path, *args: Any) -> Any:
        found = real(kept, *args)
        place = kept.parent
        os.rename(place, tmp_path / "moved-away")
        shutil.copytree(tmp_path / "moved-away", place)
        before.append((place, _identity_of(place), _folder_digest(place)))
        return found

    with patch.object(step, "_count_faults", exchanged):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert len(before) == 1
    place, identity, digest = before[0]
    assert os.path.lexists(place)
    assert (_identity_of(place), _folder_digest(place)) == (identity, digest)
    assert not os.path.lexists(destination)


@pytest.mark.parametrize(
    ("when", "word"), (("listing", "ADMIT_HASH"), ("pinning", "ADMIT_REPORT"))
)
def test_t32_a_destination_that_cannot_be_listed_or_loses_its_report(
    tmp_path: Path, when: str, word: str
) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    target = _identity_of(destination)
    real_list, real_pin = os.listdir, step._pin_members

    def denied(folder: Any = ".") -> list[str]:
        if isinstance(folder, int):
            info = os.fstat(folder)
            if (info.st_dev, info.st_ino) == target:
                raise PermissionError(13, "denied", str(destination))
        return real_list(folder)

    def gone(own: Any, folder: Any, names: Any, reason: str) -> Any:
        if list(names) == ["set_aside_report.json"]:
            (destination / "set_aside_report.json").unlink()
        return real_pin(own, folder, names, reason)

    planted = (
        patch("os.listdir", denied)
        if when == "listing"
        else patch.object(step, "_pin_members", gone)
    )
    with planted:
        error = _refusal(
            lambda: _admit(destination, "residence.v1", tmp_path, catalogue_path=cat),
            word,
        )
    _closed_traceback(error, (str(tmp_path),))
    _files_gone(tmp_path, error)


def test_t32_a_held_folder_that_is_not_the_known_one_is_never_emptied(
    tmp_path: Path,
) -> None:
    """The descriptor leads to another folder than the one that was proved."""
    other = tmp_path / "other"
    other.mkdir()
    (other / "theirs.txt").write_text("theirs", encoding="utf-8")
    bundle, cat, destination = _ready_residence(tmp_path)
    before = _whole(other)
    real = step._clear
    done: list[bool] = []

    def turned(own: Any, refused: bool) -> bool:
        descriptor = os.open(other, os.O_RDONLY | os.O_DIRECTORY)
        os.dup2(descriptor, own.folder.descriptor)
        os.close(descriptor)
        done.append(real(own, refused))
        return done[-1]

    _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    with patch.object(step, "_clear", turned):
        error = _refusal(
            lambda: _admit(destination, "residence.v1", tmp_path, catalogue_path=cat),
            "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert done[-1] is False
    assert _whole(other) == before


def test_t32_a_place_whose_rights_cannot_be_read_refuses(tmp_path: Path) -> None:
    real = step._only_this_user
    asked: list[str] = []

    def denied(_descriptor: int) -> os.stat_result:
        asked.append("asked")
        raise PermissionError(13, "denied", str(tmp_path))

    def looked(above: Any) -> None:
        with patch("os.fstat", denied):
            real(above)

    bundle, cat, destination = _ready_residence(tmp_path)
    with patch.object(step, "_only_this_user", looked):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert asked == ["asked"]
    assert not os.path.lexists(destination)
    _files_gone(tmp_path, error)


@pytest.mark.parametrize("which", ("setaside-", "as_it_came"))
def test_t32_a_folder_of_the_work_that_cannot_be_made_refuses(
    tmp_path: Path, which: str
) -> None:
    real = os.mkdir
    asked: list[str] = []

    def denied(path: Any, *args: Any, **kwargs: Any) -> None:
        if str(path).startswith(which) and kwargs.get("dir_fd") is not None:
            asked.append(which)
            raise PermissionError(13, "denied", str(tmp_path))
        real(path, *args, **kwargs)

    bundle, cat, destination = _ready_residence(tmp_path)
    with patch("os.mkdir", denied):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert asked == [which]
    assert not os.path.lexists(destination)
    _files_gone(tmp_path, error)


# ---- T33: after a refusal only files that the step made are taken away ----


def _tree(top: Path) -> dict[str, tuple[tuple[int, int], bytes | None]]:
    """Every name beneath a folder and the folder itself: identity and bytes."""
    return {
        str(item.relative_to(top)): (
            _identity_of(item),
            None if item.is_dir() else item.read_bytes(),
        )
        for item in (top, *top.rglob("*"))
    }


def _put_another(place: Path, away: Path, what: str) -> dict[str, Any]:
    """Move the step's folder away and put another one under its name."""
    os.rename(place, away)
    place.mkdir(0o700)
    if what == "filled":
        (place / "theirs.txt").write_text("theirs", encoding="utf-8")
        (place / "residence.csv").write_text("theirs too", encoding="utf-8")
        (place / "inner").mkdir()
        (place / "inner" / "deep.txt").write_text("deep", encoding="utf-8")
    return _tree(place)


@pytest.mark.parametrize("what", ("empty", "filled"))
@pytest.mark.parametrize("moment", ("before", "during", "after"))
@pytest.mark.parametrize("which", ("own", "as_it_came", "feed"))
def test_t33_another_folder_stays_whole_and_the_own_files_are_gone(
    tmp_path: Path, which: str, moment: str, what: str
) -> None:
    """The folder of another stands under the name of the step's own folder or
    of one inside it, before the first file, between two files or after the last."""
    bundle, cat, destination = _ready_residence(tmp_path)
    away = tmp_path / "moved-away"
    stood: list[tuple[Path, dict[str, Any]]] = []
    real_open, real_new = os.open, step._new_file
    real_report = step._scrubbed_report
    made: list[str] = []

    def exchange() -> None:
        (own,) = tmp_path.glob("setaside-*")
        place = own if which == "own" else own / which
        stood.append((place, _put_another(place, away, what)))

    def opened(path: Any, *args: Any, **kwargs: Any) -> int:
        name = str(path)
        wanted = name.startswith("setaside-") if which == "own" else name == which
        if moment == "before" and not stood and wanted and "dir_fd" in kwargs:
            exchange()
        return real_open(path, *args, **kwargs)

    def written(own: Any, folder: Any, name: str) -> int:
        inside = folder.name == ("as_it_came" if which == "own" else which)
        if moment == "during" and not stood and inside and made:
            exchange()
        if inside:
            made.append(name)
        return real_new(own, folder, name)

    def reported(*arguments: Any) -> Any:
        document = real_report(*arguments)
        if moment == "after" and not stood:
            exchange()
        return document

    with (
        patch("os.open", opened),
        patch.object(step, "_new_file", written),
        patch.object(step, "_scrubbed_report", reported),
    ):
        error = _caught(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            )
        )
    assert isinstance(error, SetAsideRefusal)
    _closed_traceback(error, (str(tmp_path),))
    ((place, before),) = stood
    assert _tree(place) == before
    assert not os.path.lexists(destination)
    theirs = {identity for identity, _bytes in before.values()}
    left = [
        item
        for top in (away, *tmp_path.glob("setaside-*"))
        for item in (top, *top.rglob("*"))
        if _identity_of(item) not in theirs
    ]
    assert [item for item in left if not item.is_dir()] == []
    # a folder that could not be proved at its making is not counted as an own one
    assert error.folders_left == len(left) - (moment == "before")


@pytest.mark.parametrize("entry", ("set_aside", "admit"))
@pytest.mark.parametrize("kind", ("beside", "under an own name"))
def test_t33_a_file_of_another_in_an_own_folder_refuses_and_stays(
    tmp_path: Path, entry: str, kind: str
) -> None:
    """A run that would end well: the folder for the work is not empty then, or
    a name of the step holds another file. Neither is taken away."""
    bundle, cat, destination = _ready_residence(tmp_path)
    if entry == "admit":
        _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    real = step._scrubbed_report
    stood: list[tuple[Path, dict[str, Any]]] = []

    def plant(*arguments: Any) -> Any:
        document = real(*arguments)
        work = arguments[1].parent / "work"
        place = work / ("theirs.txt" if kind == "beside" else "residence.flags")
        if kind != "beside":
            place.unlink()
        place.write_text("theirs", encoding="utf-8")
        stood.append((place, _tree(place)))
        return document

    with patch.object(step, "_scrubbed_report", plant):
        error = _refusal(
            lambda: (_admit if entry == "admit" else _call)(
                *(() if entry == "admit" else (bundle,)),
                destination,
                "residence.v1",
                tmp_path,
                catalogue_path=cat,
            ),
            "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    ((place, before),) = stood
    assert _tree(place) == before
    assert os.path.lexists(destination) is (entry == "admit")
    place.unlink()
    left = [item for top in tmp_path.glob("setaside-*") for item in top.rglob("*")]
    assert [item for item in left if not item.is_dir()] == []


@pytest.mark.parametrize("which", ("feed", "as_it_came"))
def test_t33_a_file_exchanged_before_the_publication_is_not_published(
    tmp_path: Path, which: str
) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    real = step._scrubbed_report
    stood: list[tuple[Path, dict[str, Any]]] = []

    def plant(*arguments: Any) -> Any:
        document = real(*arguments)
        place = arguments[1].parent / which / "coverage.json"
        held = place.read_bytes()
        os.rename(place, tmp_path / "taken.json")
        place.write_bytes(held)
        stood.append((place, _tree(place)))
        return document

    with patch.object(step, "_scrubbed_report", plant):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    ((place, before),) = stood
    assert _tree(place) == before
    assert not os.path.lexists(destination)


def test_t33_a_good_end_leaves_no_folder_and_no_file(tmp_path: Path) -> None:
    bundle, cat, destination = _ready_residence(tmp_path)
    _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    before = _folder_digest(destination)
    _admit(destination, "residence.v1", tmp_path, catalogue_path=cat)
    _nothing_left(tmp_path)
    assert _folder_digest(destination) == before
    assert {item.name for item in destination.iterdir()} == step.DEST_MEMBERS


def test_t33_after_a_refusal_the_own_folders_stand_empty(tmp_path: Path) -> None:
    """No folder is removed, and the refusal gives their number."""
    rows = _residence_people(100)
    rows[0] = residence_row(person_id="N/A")
    rows[1]["housing_class"] = "not-a-class"
    bundle = residence_feed(tmp_path / "in", rows)
    cat = catalogue(tmp_path)
    error = _refusal(
        lambda: _call(
            bundle, tmp_path / "out", "residence.v1", tmp_path, catalogue_path=cat
        ),
        "CHECK_UNLISTED",
    )
    owns = list(tmp_path.glob("setaside-*"))
    assert len(owns) == 1
    own = owns[0]
    assert sorted(str(item.relative_to(own)) for item in own.rglob("*")) == [
        "as_it_came",
        "in-catalogue",
        "in-centre",
        "in-register",
        "work",
    ]
    assert error.folders_left == 6
    _files_gone(tmp_path, error)


def test_t33_an_empty_folder_of_another_stays_at_a_good_end(tmp_path: Path) -> None:
    """It stands under the name of an own folder when the admission clears."""
    bundle, cat, destination = _ready_residence(tmp_path)
    _call(bundle, destination, "residence.v1", tmp_path, catalogue_path=cat)
    real = step._clear
    stood: list[tuple[Path, dict[str, Any]]] = []

    def exchanged(own: Any, refused: bool) -> bool:
        if not stood:
            place = own.path / "out" / "work"
            before = _put_another(place, tmp_path / "moved-away", "empty")
            stood.append((place, before))
        return real(own, refused)

    with patch.object(step, "_clear", exchanged):
        error = _refusal(
            lambda: _admit(destination, "residence.v1", tmp_path, catalogue_path=cat),
            "SET_ASIDE_REFUSED",
        )
    ((place, before),) = stood
    assert _tree(place) == before
    assert list((tmp_path / "moved-away").rglob("*")) == []
    assert error.folders_left > 0


def _open_descriptors() -> int:
    return len(os.listdir("/proc/self/fd"))


def _untouched(place: Path, before: dict[str, Any]) -> None:
    """Nothing in it differs, and no name came into it or went, not for a moment:
    either would have moved the time of the folder away from the start of all time."""
    assert _tree(place) == before
    assert place.stat().st_mtime_ns == 0


@pytest.mark.parametrize("what", ("empty", "filled", "link"))
@pytest.mark.parametrize("moment", ("before", "during", "reading"))
@pytest.mark.parametrize("which", ("the count", "the groups"))
def test_t34_no_run_of_a_key_log_reaches_a_folder_in_place_of_the_work(
    tmp_path: Path, which: str, moment: str, what: str
) -> None:
    """The folder for the work is exchanged before the first run of a key log is
    written, between two runs, or before the runs are read. Every opening of a run
    is recorded where it happens, with the place that it really led to; what stands
    there now is looked at after every single run; and the step refuses."""
    bundle, cat, destination = _ready_residence(tmp_path)
    foreign, moved = tmp_path / "foreign", tmp_path / "moved"
    foreign.mkdir(0o777)
    (foreign / "theirs.txt").write_text("theirs", encoding="utf-8")
    real_open, real_write = os.open, key_log.KeyLog._write_run
    real_lines = key_log.KeyLog.lines
    turn = {"the count": 1, "the groups": 2}[which]
    logs: list[Any] = []
    stood: list[tuple[Path, dict[str, Any]]] = []
    opened: list[Path] = []

    def small(folder: Any) -> Any:
        logs.append(key_log.KeyLog(folder, 400))
        return logs[-1]

    def exchange() -> None:
        (own,) = tmp_path.glob("setaside-*")
        place = own / "work"
        if what == "link":
            place.rename(moved)
            place.symlink_to(foreign)
            place, before = foreign, _tree(foreign)
        else:
            before = _put_another(place, moved, what)
        os.utime(place, ns=(0, 0))
        stood.append((place, before))

    def recorded(path: Any, *words: Any, **more: Any) -> int:
        descriptor = real_open(path, *words, **more)
        if stood and any(path in log._runs or log._name in str(path) for log in logs):
            opened.append(Path(os.readlink(f"/proc/self/fd/{descriptor}")))
        return descriptor

    def written(log: Any) -> None:
        if len(logs) == turn and not stood and moment != "reading":
            if bool(log._runs) == (moment == "during"):
                exchange()
        real_write(log)
        if stood:
            _untouched(*stood[0])

    def read(log: Any) -> Any:
        if len(logs) == turn and not stood and moment == "reading":
            assert log._runs
            exchange()
        return real_lines(log)

    with (
        patch.object(step, "KeyLog", small),
        patch.object(key_log.KeyLog, "_write_run", written),
        patch.object(key_log.KeyLog, "lines", read),
        patch.object(os, "open", recorded),
    ):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    assert opened
    assert {path.parent for path in opened} == {moved}
    _untouched(*stood[0])
    assert not os.path.lexists(destination)
    assert [item.name for item in moved.iterdir()] == []


@pytest.mark.parametrize("moment", ("before", "during"))
def test_t37_no_work_is_begun_or_taken_on_an_exchanged_inner_folder(
    tmp_path: Path, moment: str
) -> None:
    """One own folder inside the own one no longer stands under its name."""
    place = tmp_path / "work"
    place.mkdir(0o700)
    above = os.open(tmp_path, os.O_RDONLY | os.O_DIRECTORY)
    held = os.open(place, os.O_RDONLY | os.O_DIRECTORY)
    own = step._Own()
    own.folders.append(step._Folder(above, "work", held, _identity_of(place)))
    called: list[bool] = []

    def exchange() -> None:
        place.rename(tmp_path / "moved")
        place.symlink_to(tmp_path / "moved")

    def work() -> str:
        called.append(True)
        if moment == "during":
            exchange()
        return "taken"

    if moment == "before":
        exchange()
    try:
        with patch.object(step, "_still_own", lambda _own: None):
            _refusal(lambda: step._on_own(own, work), "SET_ASIDE_REFUSED")
    finally:
        os.close(held)
        os.close(above)
    assert called == [True] * (moment == "during")


@pytest.mark.parametrize("fault", (OSError, KeyboardInterrupt))
@pytest.mark.parametrize("refused", (False, True))
def test_t35_a_removal_that_always_fails_is_counted_and_lets_go(
    tmp_path: Path, fault: type[BaseException], refused: bool
) -> None:
    """Every round fails: the folders that are left are counted all the same, no
    descriptor stays open, and an earlier word of refusal stays the first."""
    rows = _residence_people(100)
    rows[0] = residence_row(person_id="N/A")
    if refused:
        rows[1]["housing_class"] = "not-a-class"
    bundle = residence_feed(tmp_path / "in", rows)
    cat = catalogue(tmp_path)
    tries: list[str] = []

    def never(*_args: object, **_kwargs: object) -> None:
        tries.append("unlink")
        raise fault("an invented fault")

    before = _open_descriptors()
    with patch.object(step, "_unlink_files", never):
        error = _refusal(
            lambda: _call(
                bundle, tmp_path / "out", "residence.v1", tmp_path, catalogue_path=cat
            ),
            "CHECK_UNLISTED" if refused else "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path), "an invented fault"))
    assert len(tries) >= step.ENDING_ROUNDS
    (own,) = tmp_path.glob("setaside-*")
    folders = [item for item in (own, *own.rglob("*")) if item.is_dir()]
    assert error.folders_left == len(folders) > 0
    assert _open_descriptors() == before


@pytest.mark.parametrize("what", ("file", "folder"))
@pytest.mark.parametrize("which", ("feed", "as_it_came"))
def test_t36_a_name_beside_the_own_files_is_not_published(
    tmp_path: Path, which: str, what: str
) -> None:
    """Something of another is put into a feed folder after the report was made."""
    bundle, cat, destination = _ready_residence(tmp_path)
    real = step._scrubbed_report
    stood: list[tuple[Path, dict[str, Any]]] = []

    def plant(*arguments: Any) -> Any:
        document = real(*arguments)
        place = arguments[1].parent / which / "theirs"
        if what == "file":
            place.write_text("theirs", encoding="utf-8")
        else:
            place.mkdir()
        stood.append((place, _tree(place)))
        return document

    with patch.object(step, "_scrubbed_report", plant):
        error = _refusal(
            lambda: _call(
                bundle, destination, "residence.v1", tmp_path, catalogue_path=cat
            ),
            "SET_ASIDE_REFUSED",
        )
    _closed_traceback(error, (str(tmp_path),))
    ((place, before),) = stood
    assert _tree(place) == before
    assert not os.path.lexists(destination)
