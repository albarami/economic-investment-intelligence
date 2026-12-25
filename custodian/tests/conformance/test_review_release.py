"""Planted release defects from the internal review. Each refusal names its own reason."""

from pathlib import Path

from builders import token, write_release

from eii_custodian.conformance import check_release
from eii_custodian.conformance.models import ReleaseDependencies
from eii_custodian.conformance.report import Report

NUMBER = token("MAIN", "REG", "TOKEN")


def _reasons(report: Report) -> set[str]:
    return {entry.reason for entry in report.entries}


def _presence(
    status: str = "published",
    estimate: str = "2",
    segment: str = "resident",
) -> dict[str, str]:
    return {
        "unit_id": "unit-alpha",
        "day_type": "weekday",
        "hour": "8",
        "summer": "false",
        "segment": segment,
        "status": status,
        "estimate": "" if status == "withheld" else estimate,
        "low": "" if status == "withheld" else "1",
        "high": "" if status == "withheld" else "3",
        "suppression_reason_code": "BELOW_PANEL_MINIMUM"
        if status == "withheld"
        else "",
    }


def _group(status: str = "published") -> list[dict[str, str]]:
    estimate = "" if status == "withheld" else "2"
    return [
        _presence(status, estimate, segment)
        for segment in ("resident", "worker", "visitor")
    ]


def _split(
    kind: str,
    value: str,
    *,
    status: str = "published",
    count: str = "4",
    code: str = "",
    flow: bool = False,
) -> dict[str, str]:
    row = {
        "day_type": "weekday",
        "hour": "8",
        "summer": "false",
        "split_kind": kind,
        "split_value": value,
        "status": status,
        "count": count,
        "suppression_reason_code": code,
    }
    if flow:
        row["origin_unit_id"] = "unit-origin"
        row["destination_unit_id"] = "unit-destination"
    else:
        row["unit_id"] = "unit-alpha"
    return row


def test_release_split_values_outside_the_closed_lists_are_refused(
    tmp_path: Path,
) -> None:
    cases = (
        ("presence_split", "gender", "nonbinary", False),
        ("presence_split", "gender", "male|15-24", False),
        ("presence_split", "age_band", "0-14", False),
        ("presence_split", "age_band", "worker:25-34", False),
        ("flow_split", "gender", "nonbinary", True),
    )
    for index, (table, kind, value, flow) in enumerate(cases):
        release = write_release(
            tmp_path / f"case-{index}",
            "protected",
            {
                "presence_count": _group(),
                table: [_split(kind, value, flow=flow)],
            },
        )
        assert "SPLIT_VALUE_NOT_IN_LIST" in _reasons(check_release(release))


def test_a_split_kind_outside_the_three_kinds_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "presence_count": _group(),
            "presence_split": [_split("income_band", "other")],
        },
    )
    assert "SPLIT_KIND" in _reasons(check_release(release))


def test_a_withheld_split_with_a_count_still_present_is_refused(
    tmp_path: Path,
) -> None:
    rows = [
        _split(
            "gender",
            "male",
            status="withheld",
            count="7",
            code="BELOW_PANEL_MINIMUM",
        ),
        _split(
            "gender",
            "female",
            status="withheld",
            count="33",
            code="BELOW_PANEL_MINIMUM",
        ),
    ]
    release = write_release(
        tmp_path / "release",
        "protected",
        {"presence_count": _group("withheld"), "presence_split": rows},
    )
    assert "WITHHELD_SPLIT" in _reasons(check_release(release))


def test_a_mixed_flow_split_status_is_refused(tmp_path: Path) -> None:
    rows = [
        _split("gender", "male", status="published", count="40", flow=True),
        _split(
            "gender",
            "female",
            status="withheld",
            count="0",
            code="BELOW_PANEL_MINIMUM",
            flow=True,
        ),
    ]
    release = write_release(tmp_path / "release", "protected", {"flow_split": rows})
    assert "MIXED_SPLIT_STATUS" in _reasons(check_release(release))


def test_a_presence_status_outside_the_two_values_is_refused(tmp_path: Path) -> None:
    row = _presence("published", "5")
    row["status"] = "suppressed"
    release = write_release(
        tmp_path / "release", "protected", {"presence_count": [row]}
    )
    assert "STATUS_VALUE" in _reasons(check_release(release))


def test_a_company_code_and_employee_count_do_not_coexist(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "register_company_list": [
                {
                    "registration_number": NUMBER,
                    "period": "2026-01",
                    "employee_count": "3",
                    "suppression_reason_code": "CARRIED_FORWARD",
                }
            ]
        },
    )
    report = check_release(
        release, ReleaseDependencies(register_numbers=frozenset({NUMBER}))
    )
    assert "COUNT_AND_CODE" in _reasons(report)


def test_a_published_presence_row_with_a_code_is_refused(tmp_path: Path) -> None:
    rows = _group("published")
    for row in rows:
        row["suppression_reason_code"] = "BELOW_PANEL_MINIMUM"
    release = write_release(tmp_path / "release", "protected", {"presence_count": rows})
    assert "PUBLISHED_HAS_CODE" in _reasons(check_release(release))


def test_a_median_column_on_resident_pay_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "resident_pay": [
                {
                    "unit_id": "unit-alpha",
                    "period": "2026-01",
                    "measure": "net",
                    "housing_class": "all",
                    "band_from": "B01",
                    "band_to": "B01",
                    "earner_count": "4",
                    "median_wage": "10",
                }
            ]
        },
    )
    assert "COLUMN_NOT_ALLOWED" in _reasons(check_release(release))


def test_a_stayer_wage_bill_on_month_change_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "month_change": [
                {
                    "unit_id": "unit-alpha",
                    "period": "2026-01/2026-02",
                    "table_name": "worker_pay",
                    "measure": "net",
                    "status": "published",
                    "stayer_wage_bill": "10",
                }
            ]
        },
    )
    assert "COLUMN_NOT_ALLOWED" in _reasons(check_release(release))


def test_a_second_count_column_on_the_company_list_is_refused(
    tmp_path: Path,
) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "register_company_list": [
                {
                    "registration_number": NUMBER,
                    "period": "2026-01",
                    "employee_count": "4",
                    "suppression_reason_code": "",
                    "earner_count": "4",
                }
            ]
        },
    )
    report = check_release(
        release, ReleaseDependencies(register_numbers=frozenset({NUMBER}))
    )
    assert "COLUMN_NOT_ALLOWED" in _reasons(report)


def test_worker_gender_on_resident_pay_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "resident_pay": [
                {
                    "unit_id": "unit-alpha",
                    "period": "2026-01",
                    "measure": "net",
                    "housing_class": "all",
                    "band_from": "B01",
                    "band_to": "B01",
                    "earner_count": "4",
                    "worker_gender": "female",
                }
            ]
        },
    )
    assert "SEX_OR_GENDER_COLUMN" in _reasons(check_release(release))


def test_trip_purpose_on_flow_hourly_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "flow_hourly": [
                {
                    "origin_unit_id": "unit-origin",
                    "destination_unit_id": "unit-destination",
                    "day_type": "weekday",
                    "hour": "8",
                    "summer": "false",
                    "estimate": "4",
                    "trip_purpose": "commute",
                }
            ]
        },
    )
    assert "MOVEMENT_IDENTIFIER" in _reasons(check_release(release))


def test_one_published_segment_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {"presence_count": [_presence("published", "2", "resident")]},
    )
    assert "SEGMENT_MISSING" in _reasons(check_release(release))


def test_two_segments_of_a_group_are_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "presence_count": [
                _presence("published", "2", "resident"),
                _presence("published", "2", "worker"),
            ]
        },
    )
    assert "SEGMENT_MISSING" in _reasons(check_release(release))


def test_a_split_published_under_a_withheld_parent_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "presence_count": _group("withheld"),
            "presence_split": [
                _split("gender", "male", count="40"),
                _split("gender", "female", count="40"),
            ],
        },
    )
    assert "SPLIT_PARENT_WITHHELD" in _reasons(check_release(release))
