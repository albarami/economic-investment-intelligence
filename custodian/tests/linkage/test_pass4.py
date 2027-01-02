"""Plants for the fourth pass of the linkage (S4-T03, Part A1)."""

import csv
import hashlib
import json
from pathlib import Path

import pytest
from linkage_fixtures import (
    INVENTED_LINK_KEY,
    WORKER_NATIONALITIES,
    link_work,
    one_establishment_world,
)

from eii_custodian.conformance.identifiers import normalise
from eii_custodian.linkage import LinkageRefusal, guard, link
from eii_custodian.linkage.link_report import LinkageReport
from eii_custodian.linkage.publish import OUTPUT_NAMES, write_outputs
from eii_custodian.linkage.spells import covers_month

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
DAY_COUNT = "20"
TEXT_CELL = "invented_group_alpha"


def _job(**overrides: str) -> dict[str, str]:
    row = {
        "month": "2026-01",
        "person_token": TOKEN,
        "group_token": TOKEN,
        "legal_entity_token": TOKEN,
        "establishment_token": TOKEN,
        "registered_cell": "42",
        "occupation_code": "1112",
        "nationality_group": TEXT_CELL,
        "net_salary": "1.00",
        "basic_salary": "1.00",
        "extra_income": "0.00",
        "deductions": "0.00",
        "working_days": DAY_COUNT,
        "wage_status": "linked",
    }
    row.update(overrides)
    return row


def _report() -> LinkageReport:
    return LinkageReport(0, 0, (), 0, 0, 0, 0)


def _set_hash(bundle: Path, file_name: str) -> None:
    path = bundle / file_name
    manifest_path = bundle / "feed_manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    for item in manifest["tables"]:
        if item["file"] == file_name:
            item["sha256"] = digest
    manifest_path.write_text(json.dumps(manifest), encoding="utf-8")


def _set_column(bundle: Path, file_name: str, column: str, value: str) -> None:
    path = bundle / file_name
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.reader(handle))
    index = rows[0].index(column)
    for row in rows[1:]:
        row[index] = value
    with path.open("w", encoding="utf-8", newline="") as handle:
        csv.writer(handle, lineterminator="\n").writerows(rows)
    _set_hash(bundle, file_name)


def _no_outputs(output: Path) -> None:
    for name in OUTPUT_NAMES:
        assert not (output / name).exists()
    assert not any(path.name.endswith(".staging") for path in output.iterdir())


def test_registration_number_equal_to_a_day_count_links(tmp_path: Path) -> None:
    """A day count equal to a registration number still links and writes."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    _set_column(
        bundles["business_register.v1"],
        "establishment.csv",
        "registration_number",
        DAY_COUNT,
    )
    output = tmp_path / "out"
    link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        output,
        WORKER_NATIONALITIES,
        work_parent=link_work(output),
    )
    for name in OUTPUT_NAMES:
        assert (output / name).is_file()
    with (output / "linked_job_month.csv").open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == 1
    assert rows[0]["working_days"] == DAY_COUNT


def test_text_cell_equal_to_a_registration_number_is_refused(tmp_path: Path) -> None:
    """A text cell equal to a registration number refuses at link."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    _set_column(
        bundles["business_register.v1"],
        "establishment.csv",
        "registration_number",
        TEXT_CELL,
    )
    with pytest.raises(LinkageRefusal) as caught:
        link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            tmp_path / "out",
            WORKER_NATIONALITIES,
            work_parent=link_work(tmp_path / "out"),
        )
    assert caught.value.reason == "RAW_IDENTIFIER"


def test_registration_number_with_outer_space_refuses_the_trimmed_cell() -> None:
    """A registration number with outer space matches the trimmed text cell."""
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            JOB_HEADER,
            [_job(occupation_code="REG-ALPHA")],
            RESIDENT_HEADER,
            [],
            frozenset(),
            frozenset({"  REG-ALPHA  "}),
            WORKER_NATIONALITIES,
        )
    assert caught.value.reason == "RAW_IDENTIFIER"


def test_unkeyed_hash_of_a_registration_number_is_refused() -> None:
    """A token equal to the plain hash of a registration number refuses."""
    number = "REG-ALPHA"
    bare = hashlib.sha256(normalise(number).encode()).hexdigest()
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            JOB_HEADER,
            [_job(person_token=bare)],
            RESIDENT_HEADER,
            [],
            frozenset(),
            frozenset({number}),
            WORKER_NATIONALITIES,
        )
    assert caught.value.reason == "UNKEYED_HASH"


def _fail_second_write(error: BaseException) -> object:
    from eii_custodian.linkage import publish as publish_module

    calls = {"n": 0}
    real = publish_module._write_csv

    def fail_second(made: object, header: tuple[str, ...], rows: object) -> None:
        calls["n"] += 1
        if calls["n"] == 2:
            made.path.write_text("partial\n", encoding="utf-8")
            raise error
        real(made, header, rows)

    return fail_second


def test_write_of_the_second_table_oserror_leaves_no_staging_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second-table write that raises OSError leaves no name and no staging file."""
    from eii_custodian.linkage import publish as publish_module

    monkeypatch.setattr(
        publish_module,
        "_write_csv",
        _fail_second_write(OSError("invented write failure")),
    )
    output = tmp_path / "out"
    with pytest.raises(LinkageRefusal) as caught:
        write_outputs(
            output, ("month",), [{"month": "2026-01"}], ("month",), [], _report()
        )
    assert caught.value.reason == "IO_FAILURE"
    assert "invented write failure" not in str(caught.value)
    assert caught.value.__cause__ is None
    assert caught.value.__suppress_context__
    _no_outputs(output)


def test_write_of_the_second_table_runtimeerror_leaves_no_staging_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second-table write that raises RuntimeError leaves no name and no staging file."""
    from eii_custodian.linkage import publish as publish_module

    monkeypatch.setattr(
        publish_module,
        "_write_csv",
        _fail_second_write(RuntimeError("invented write failure")),
    )
    output = tmp_path / "out"
    with pytest.raises(RuntimeError, match="invented write failure"):
        write_outputs(
            output, ("month",), [{"month": "2026-01"}], ("month",), [], _report()
        )
    _no_outputs(output)


def test_unpaid_row_with_working_days_filled_is_refused() -> None:
    """A no_wage row with working days filled and the pay fields empty refuses."""
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            JOB_HEADER,
            [
                _job(
                    wage_status="no_wage",
                    net_salary="",
                    basic_salary="",
                    extra_income="",
                    deductions="",
                    working_days=DAY_COUNT,
                )
            ],
            RESIDENT_HEADER,
            [],
            frozenset(),
            frozenset(),
            WORKER_NATIONALITIES,
        )
    assert caught.value.reason == "UNPAID_PAY_FILLED"


def test_end_date_of_a_wrong_shape_is_refused() -> None:
    """An end the calendar rejects reaches the value check and refuses."""
    with pytest.raises(LinkageRefusal) as caught:
        covers_month("2026-01-15", "2026-02-31", "2026-01")
    assert caught.value.reason == "PERIOD_SHAPE"


def test_compact_date_is_refused() -> None:
    """A date with no hyphens reaches the shape check and refuses."""
    compact = "2026" + "0115"
    with pytest.raises(LinkageRefusal) as caught:
        covers_month(compact, None, "2026-01")
    assert caught.value.reason == "PERIOD_SHAPE"
