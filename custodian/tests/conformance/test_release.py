"""Release-input validators. Specimens are not engine-generated evidence."""

from pathlib import Path

from builders import ident, token, write_release

from eii_custodian.conformance import check_release
from eii_custodian.conformance.constants import SUPPRESSION_CODES
from eii_custodian.conformance.models import ReleaseDependencies


def _presence(status: str, estimate: str, segment: str = "resident") -> dict[str, str]:
    return {
        "unit_id": "unit-alpha",
        "day_type": "weekday",
        "hour": "8",
        "summer": "false",
        "segment": segment,
        "status": status,
        "estimate": estimate,
        "low": "" if status == "withheld" else "1",
        "high": "" if status == "withheld" else "3",
        "suppression_reason_code": "BELOW_PANEL_MINIMUM"
        if status == "withheld"
        else "",
    }


def test_public_only_refuses_a_simulated_table(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "public_only",
        {"presence_count": [_presence("published", "2")]},
    )
    report = check_release(release)
    assert report.evidence_class == "validator_specimen"
    assert any(
        entry.reason == "PUBLIC_ONLY_FORBIDDEN_TABLE" for entry in report.entries
    )


def test_a_wage_column_on_the_company_list_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "register_company_list": [
                {
                    "registration_number": token("MAIN", "REG", "TOKEN"),
                    "period": "2026-01",
                    "employee_count": "4",
                    "suppression_reason_code": "",
                    "wage_bill": "10",
                }
            ]
        },
    )
    report = check_release(
        release,
        ReleaseDependencies(
            register_numbers=frozenset({token("MAIN", "REG", "TOKEN")})
        ),
    )
    assert any(entry.reason == "COLUMN_NOT_ALLOWED" for entry in report.entries)


def test_a_synthetic_identifier_in_a_release_value_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "presence_count": [
                _presence("published", "2") | {"unit_id": ident("E", "AB7K2Q")}
            ]
        },
    )
    report = check_release(release)
    assert any(entry.reason == "IDENTIFIER_IN_RELEASE" for entry in report.entries)
    assert "SYN-" not in report.text()


def test_a_forbidden_identifier_column_is_refused(tmp_path: Path) -> None:
    row = _presence("published", "2")
    row["person_id"] = ident("P", "K7Q2M9XD")
    release = write_release(
        tmp_path / "release", "protected", {"presence_count": [row]}
    )
    report = check_release(release)
    assert any(
        entry.reason == "FORBIDDEN_IDENTIFIER_COLUMN" for entry in report.entries
    )


def test_withheld_presence_zero_is_an_omission_and_a_null_group_is_uniform(
    tmp_path: Path,
) -> None:
    zero = write_release(
        tmp_path / "zero", "protected", {"presence_count": [_presence("withheld", "0")]}
    )
    zero_report = check_release(zero)
    assert any(entry.reason == "OMISSION_AS_ZERO" for entry in zero_report.entries)
    withheld = [
        _presence("withheld", "", "resident"),
        _presence("withheld", "", "worker"),
        _presence("withheld", "", "visitor"),
    ]
    clean = write_release(tmp_path / "clean", "protected", {"presence_count": withheld})
    clean_report = check_release(clean)
    assert not any(
        entry.reason
        in {"OMISSION_AS_ZERO", "MIXED_SEGMENT_STATUS", "WITHHELD_PRESENCE"}
        for entry in clean_report.entries
    )


def test_mixed_segment_status_is_refused(tmp_path: Path) -> None:
    rows = [
        _presence("published", "2", "resident"),
        _presence("withheld", "", "worker"),
    ]
    release = write_release(tmp_path / "release", "protected", {"presence_count": rows})
    report = check_release(release)
    assert any(entry.reason == "MIXED_SEGMENT_STATUS" for entry in report.entries)


def test_a_bad_month_and_an_unknown_suppression_code_fail(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "register_company_list": [
                {
                    "registration_number": token("MAIN", "REG", "TOKEN"),
                    "period": "2026-1",
                    "employee_count": "4",
                    "suppression_reason_code": "",
                }
            ],
            "suppression_reason": [{"code": "NOT_A_CODE"}],
        },
    )
    report = check_release(
        release,
        ReleaseDependencies(
            register_numbers=frozenset({token("MAIN", "REG", "TOKEN")})
        ),
    )
    assert any(entry.reason == "PERIOD_FORMAT" for entry in report.entries)
    assert any(entry.reason == "SUPPRESSION_SET" for entry in report.entries)
    assert SUPPRESSION_CODES


def test_sex_is_refused_on_a_labour_table_and_accepted_on_the_public_split(
    tmp_path: Path,
) -> None:
    labour = write_release(
        tmp_path / "labour",
        "protected",
        {
            "worker_pay": [
                {
                    "unit_id": "unit-alpha",
                    "period": "2026-01",
                    "measure": "net",
                    "band_from": "B01",
                    "band_to": "B01",
                    "earner_count": "4",
                    "sex": "source-category",
                }
            ]
        },
    )
    public = write_release(
        tmp_path / "public",
        "public_only",
        {
            "pub_labour_sex_municipality": [
                {
                    "municipality_code": "area-alpha",
                    "period": "2026",
                    "sex": "female",
                    "indicator": "employed",
                    "value": "12.5000",
                    "unit": "persons",
                    "source_id": "source-alpha",
                }
            ]
        },
        complete=True,
    )
    labour_report = check_release(labour)
    public_report = check_release(public)
    assert any(
        entry.reason == "SEX_OR_GENDER_COLUMN" for entry in labour_report.entries
    )
    assert public_report.verdict == "pass"


def test_a_split_feed_table_is_not_release_evidence(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "presence_split_hourly": [
                {
                    "cell": "CELL-QD-AAA",
                    "count": "1",
                }
            ]
        },
    )
    report = check_release(release)
    assert any(entry.reason == "SPLIT_FEED_AS_RELEASE" for entry in report.entries)
    assert report.evidence_class == "validator_specimen"


def test_international_visitors_are_accepted_only_on_the_movement_split(
    tmp_path: Path,
) -> None:
    split = write_release(
        tmp_path / "split",
        "protected",
        {
            "presence_count": [
                _presence("published", "2", segment)
                for segment in ("resident", "worker", "visitor")
            ],
            "presence_split": [
                {
                    "unit_id": "unit-alpha",
                    "day_type": "weekday",
                    "hour": "8",
                    "summer": "false",
                    "split_kind": "nationality_group",
                    "split_value": "international_visitors",
                    "status": "published",
                    "count": "4",
                    "suppression_reason_code": "",
                }
            ],
        },
        complete=True,
    )
    report = check_release(split, nationality_groups=("invented_group_alpha",))
    assert not any(
        entry.reason == "INTERNATIONAL_VISITORS_ON_WORKER" for entry in report.entries
    )
    assert report.verdict == "pass"
