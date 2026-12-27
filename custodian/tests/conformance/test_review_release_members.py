"""Release membership, period and identifier plants from the internal review."""

import json
from pathlib import Path

from builders import ident, write_parquet, write_release
from release_builders import table_markers
from test_review_release import _group, _presence, _reasons, _split

from eii_custodian.conformance import check_release


def _manifest(release: Path) -> dict[str, object]:
    return json.loads((release / "manifest.json").read_text(encoding="utf-8"))


def test_an_unknown_release_kind_is_an_invalid_manifest(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "public",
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
                }
            ]
        },
    )
    assert "MANIFEST_INVALID" in _reasons(check_release(release))


def test_a_manifest_without_the_contract_version_is_invalid(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release", "protected", {"presence_count": _group()}
    )
    manifest = _manifest(release)
    del manifest["release_contract_version"]
    (release / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert "MANIFEST_INVALID" in _reasons(check_release(release))


def test_an_unknown_table_and_a_firm_key_are_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {"firm_list": [{"firm_key": ident("E", "AB7K2Q")}]},
    )
    reasons = _reasons(check_release(release))
    assert "UNKNOWN_TABLE" in reasons
    assert "FIRM_KEY" in reasons


def test_an_unlisted_parquet_file_is_an_extra_file(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release", "protected", {"presence_count": _group()}
    )
    write_parquet(
        release / "tables" / "worker_microdata.parquet",
        ("person_id",),
        [{"person_id": ident("P", "K7Q2M9XD")}],
    )
    assert "EXTRA_FILE" in _reasons(check_release(release))


def test_a_forbidden_column_on_an_empty_table_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {"presence_count": []},
        empty_columns={
            "presence_count": (
                "unit_id",
                "day_type",
                "hour",
                "summer",
                "segment",
                "status",
                "estimate",
                "low",
                "high",
                "suppression_reason_code",
                "person_id",
            )
        },
    )
    assert "FORBIDDEN_IDENTIFIER_COLUMN" in _reasons(check_release(release))


def test_an_empty_suppression_table_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {"suppression_reason": []},
        empty_columns={"suppression_reason": ("code",)},
    )
    assert "SUPPRESSION_SET" in _reasons(check_release(release))


def test_a_release_item_without_sha256_or_row_count_is_refused(tmp_path: Path) -> None:
    for field in ("sha256", "row_count"):
        release = write_release(
            tmp_path / field, "protected", {"presence_count": _group()}
        )
        manifest = _manifest(release)
        tables = manifest["tables"]
        assert isinstance(tables, list)
        for item in tables:
            assert isinstance(item, dict)
            del item[field]
        if field == "sha256":
            rewritten = _group()
            rewritten[0]["estimate"] = "9"
            write_parquet(
                release / "tables" / "presence_count.parquet",
                tuple(rewritten[0].keys()),
                rewritten,
                metadata=table_markers("presence_count"),
            )
        (release / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        assert "MANIFEST_INVALID" in _reasons(check_release(release))


def test_month_thirteen_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "worker_pay": [
                {
                    "unit_id": "unit-alpha",
                    "period": "2026-13",
                    "measure": "net",
                    "band_from": "B01",
                    "band_to": "B01",
                    "earner_count": "4",
                }
            ]
        },
    )
    assert "PERIOD_FORMAT" in _reasons(check_release(release))


def test_a_protected_row_outside_the_window_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "worker_pay": [
                {
                    "unit_id": "unit-alpha",
                    "period": "2031-07",
                    "measure": "net",
                    "band_from": "B01",
                    "band_to": "B01",
                    "earner_count": "4",
                }
            ]
        },
        window_period="2026-01/2026-03",
    )
    assert "PERIOD_OUTSIDE_WINDOW" in _reasons(check_release(release))


def test_a_non_adjacent_month_span_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "month_change": [
                {
                    "unit_id": "unit-alpha",
                    "period": "2026-01/2026-03",
                    "table_name": "worker_pay",
                    "measure": "net",
                    "status": "published",
                }
            ]
        },
    )
    assert "SPAN_NOT_ADJACENT" in _reasons(check_release(release))


def test_a_lower_case_identifier_in_a_release_is_refused(tmp_path: Path) -> None:
    rows = _group()
    rows[0]["unit_id"] = "syn-p-k7q2m9xd"
    release = write_release(tmp_path / "release", "protected", {"presence_count": rows})
    assert "IDENTIFIER_IN_RELEASE" in _reasons(check_release(release))


def test_a_space_prefixed_identifier_in_a_release_is_refused(tmp_path: Path) -> None:
    rows = _group()
    rows[0]["unit_id"] = " " + ident("P", "K7Q2M9XD")
    release = write_release(tmp_path / "release", "protected", {"presence_count": rows})
    assert "IDENTIFIER_IN_RELEASE" in _reasons(check_release(release))


def test_an_embedded_identifier_in_a_release_is_refused(tmp_path: Path) -> None:
    rows = _group()
    rows[0]["unit_id"] = "unit-" + ident("P", "K7Q2M9XD").lower()
    release = write_release(tmp_path / "release", "protected", {"presence_count": rows})
    assert "IDENTIFIER_IN_RELEASE" in _reasons(check_release(release))


def test_international_visitors_on_a_labour_table_is_refused(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "release",
        "protected",
        {
            "occupation_pay": [
                {
                    "unit_id": "unit-alpha",
                    "period": "2026-01",
                    "measure": "net",
                    "basis": "workplace",
                    "occupation_group": "1",
                    "band_from": "B01",
                    "band_to": "B01",
                    "earner_count": "4",
                    "nationality_group": "international_visitors",
                }
            ]
        },
    )
    assert "INTERNATIONAL_VISITORS_ON_WORKER" in _reasons(check_release(release))


def test_a_withheld_presence_value_is_refused(tmp_path: Path) -> None:
    rows = _group("withheld")
    rows[0]["estimate"] = "5"
    release = write_release(tmp_path / "release", "protected", {"presence_count": rows})
    assert "WITHHELD_PRESENCE" in _reasons(check_release(release))


def test_a_null_presence_key_and_a_duplicate_key_are_refused(tmp_path: Path) -> None:
    blank = _group()
    blank[0]["unit_id"] = ""
    null_release = write_release(
        tmp_path / "null", "protected", {"presence_count": blank}
    )
    duplicate = [*_group(), _presence("published", "2", "resident")]
    duplicate_release = write_release(
        tmp_path / "duplicate", "protected", {"presence_count": duplicate}
    )
    assert "NULL_KEY" in _reasons(check_release(null_release))
    assert "DUPLICATE_KEY" in _reasons(check_release(duplicate_release))


def test_a_housing_class_and_an_occupation_group_outside_the_lists_are_refused(
    tmp_path: Path,
) -> None:
    housing = write_release(
        tmp_path / "housing",
        "protected",
        {
            "resident_pay": [
                {
                    "unit_id": "unit-alpha",
                    "period": "2026-01",
                    "measure": "net",
                    "housing_class": "villa",
                    "band_from": "B01",
                    "band_to": "B01",
                    "earner_count": "4",
                }
            ]
        },
    )
    occupation = write_release(
        tmp_path / "occupation",
        "protected",
        {
            "occupation_pay": [
                {
                    "unit_id": "unit-alpha",
                    "period": "2026-01",
                    "measure": "net",
                    "basis": "workplace",
                    "occupation_group": "12",
                    "band_from": "B01",
                    "band_to": "B01",
                    "earner_count": "4",
                }
            ]
        },
    )
    assert "HOUSING_CLASS" in _reasons(check_release(housing))
    assert "OCCUPATION_GROUP" in _reasons(check_release(occupation))


def test_a_mixed_presence_split_status_is_refused(tmp_path: Path) -> None:
    rows = [
        _split("gender", "male", status="published", count="40"),
        _split(
            "gender",
            "female",
            status="withheld",
            count="",
            code="BELOW_PANEL_MINIMUM",
        ),
    ]
    release = write_release(
        tmp_path / "release",
        "protected",
        {"presence_count": _group(), "presence_split": rows},
    )
    assert "MIXED_SPLIT_STATUS" in _reasons(check_release(release))
