"""The national bulk-month flag of the cancelled licences, stage to release."""

from __future__ import annotations

from decimal import Decimal

import pytest
from custodian.data_tests.test_pinned_methods import EXPECTED_C2_BULK_MONTHS
from custodian.tests.test_public_series import series_cache
from licence_release_fixture import (
    LOCAL_SPIKE,
    MUNICIPALITIES,
    PINNED_BULK_MONTHS,
    UNDATED_COUNT,
    cancelled_rows,
    prepare_inputs,
    undated_row_reviewed,
)
from public_assembly_fixture import approve

from eii_core.calc.public_series import bulk_months
from eii_custodian.publicdata.series.figures import build_series, contract_rows
from eii_custodian.publicdata.series.parse import Municipality
from eii_custodian.release import assembly, producer

TABLE = "pub_licence_cancelled"
FRAME = tuple(Municipality(code, name) for code, name in MUNICIPALITIES)


@pytest.fixture(autouse=True)
def _undated_row_reviewed():
    with undated_row_reviewed():
        yield


def emitted():
    return contract_rows("lic_cancelled", cancelled_rows(), municipalities=FRAME)


def test_the_invented_series_reuses_the_nine_pinned_months() -> None:
    assert PINNED_BULK_MONTHS == EXPECTED_C2_BULK_MONTHS
    assert len(set(PINNED_BULK_MONTHS)) == 9


@pytest.mark.parametrize("code", [code for code, _ in MUNICIPALITIES])
def test_a_flag_is_national_and_marks_every_municipality(code) -> None:
    rows = [row for row in emitted() if row["municipality_code"] == code]
    flagged = {row["period"] for row in rows if row.get("bulk_month") is True}
    assert flagged == set(PINNED_BULK_MONTHS)
    # Flags from this municipality's own totals would give another list.
    local: dict[str, Decimal] = {}
    for row in rows:
        if row["period"] is not None:
            count = Decimal(str(row["cancelled_count"]))
            local[str(row["period"])] = (
                local.get(str(row["period"]), Decimal(0)) + count
            )
    assert set(bulk_months(local)) != flagged
    assert LOCAL_SPIKE not in flagged


def test_every_row_holds_a_boolean_and_an_undated_row_is_never_flagged() -> None:
    rows = emitted()
    assert {type(row.get("bulk_month")) for row in rows} == {bool}
    undated = [row for row in rows if row["period"] is None]
    assert [(row["cancelled_count"], row["bulk_month"]) for row in undated] == [
        (UNDATED_COUNT, False)
    ]


def test_the_flag_changes_no_other_value() -> None:
    source = cancelled_rows()
    rows = emitted()
    assert [row["cancelled_count"] for row in rows] == [
        row["number_of_canceled_certificates"] for row in source
    ]
    assert [set(row) for row in rows] == [
        {
            "municipality_code",
            "activity_code",
            "period",
            "cancelled_count",
            "bulk_month",
        }
    ] * len(source)


def test_a_month_outside_the_calendar_is_refused() -> None:
    row = dict(cancelled_rows()[0], year="2025", month=6)
    with pytest.raises(ValueError, match="outside the C2 calendar: 2025-06"):
        contract_rows("lic_cancelled", [row], municipalities=FRAME)


def _stage(tmp_path, **changes):
    row = dict(cancelled_rows()[0], **changes)
    entry, digest = series_cache(tmp_path, "lic_cancelled", [row])
    return build_series(tmp_path, [entry], {entry.key: digest}, municipalities=FRAME)


def test_the_stage_names_a_month_outside_the_calendar_and_writes_no_row(
    tmp_path,
) -> None:
    result = _stage(tmp_path, year="2025", month=6)
    assert result["mismatch"] == "PUB-68"
    assert result["blocked"]["lic_cancelled"] == (
        "regression: lic_cancelled period outside the C2 calendar: 2025-06",
    )
    assert not list((tmp_path / "series").rglob(TABLE + ".json"))


def test_the_stage_does_not_swallow_another_conversion_error(tmp_path) -> None:
    with pytest.raises(ValueError, match="invalid cancellation month/count"):
        _stage(tmp_path, number_of_canceled_certificates=-1)


def test_the_built_candidate_carries_the_pinned_flags(tmp_path) -> None:
    prepare_inputs(tmp_path)
    document = producer.prepare(tmp_path)
    (table,) = (item for item in document["tables"] if item["name"] == TABLE)
    columns = {item["name"]: item for item in table["columns"]}
    assert "bulk_month" in columns
    column = columns["bulk_month"]
    assert (column["logical_type"], column["nullable"]) == ("bool", False)
    assert {row["period"] for row in table["rows"] if row["bulk_month"]} == set(
        PINNED_BULK_MONTHS
    )


def _drop(rows):
    for row in rows:
        row.pop("bulk_month", None)


def _null(rows):
    rows[0]["bulk_month"] = None


def _all_false(rows):
    for row in rows:
        row["bulk_month"] = False


def _one_month_missing(rows):
    for row in rows:
        if row["period"] == PINNED_BULK_MONTHS[0]:
            row["bulk_month"] = False


def _undated_flagged(rows):
    for row in rows:
        if row["period"] is None:
            row["bulk_month"] = True


def _text(rows):
    for row in rows:
        row["bulk_month"] = "true" if row.get("bulk_month") else "false"


FAULTS = {
    "dropped": (_drop, "column_mismatch"),
    "null": (_null, "null_not_allowed"),
    "all_false": (_all_false, "bulk_month_mismatch"),
    "one_month_missing": (_one_month_missing, "bulk_month_mismatch"),
    "undated_flagged": (_undated_flagged, "bulk_month_mismatch"),
    "text": (_text, "bulk_month_mismatch"),
}


@pytest.mark.parametrize("fault", FAULTS)
def test_the_producer_refuses_a_faulty_flag(tmp_path, fault) -> None:
    plant, reason = FAULTS[fault]
    prepare_inputs(tmp_path, change=lambda record: plant(record["tables"][TABLE]))
    with pytest.raises(ValueError, match="^" + reason + "$"):
        producer.prepare(tmp_path)
    assert not (tmp_path / "assembly/release_candidate.json").exists()


@pytest.mark.parametrize("fault", ["dropped", "all_false"])
def test_the_release_build_refuses_an_older_approved_envelope(
    tmp_path, monkeypatch, fault
) -> None:
    # An envelope approved before the producer held these checks.
    plant, reason = FAULTS[fault]
    prepare_inputs(tmp_path, change=lambda record: plant(record["tables"][TABLE]))
    with monkeypatch.context() as older:
        older.setattr(producer, "refuse_cancelled_faults", lambda table: None)
        older.setattr(producer, "refuse_key_faults", lambda table: None)
        approve(tmp_path)
        producer.produce(tmp_path)
    destination = tmp_path / "INVENTED-release"
    destination.mkdir()
    with pytest.raises(ValueError, match="^" + reason + "$"):
        assembly.build(tmp_path, destination)
    assert not list(destination.iterdir())
