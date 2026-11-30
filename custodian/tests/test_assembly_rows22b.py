"""Production path for sec_hr_size rows on the additions establishment table."""

import json
from pathlib import Path

import pytest
from custodian.tests.test_production_adapters import context
from custodian.tests.test_public_series import series_cache
from custodian.tests.test_source_completeness import entry, receipt

from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.completeness import Pack, check

BULLETIN_KEY = "est_size_act/SYN"
SEVEN = (
    "wage_sector",
    "wage_bands_priv",
    "sec_hr_comp_occ",
    "util_water",
    "hotel_segment",
    "cpi_group",
    "sec_hr_size",
)


def _bulletin_row() -> dict[str, object]:
    return {
        "source_key": BULLETIN_KEY,
        "table_code": "est_size_act",
        "activity_key": "56",
        "size_class": "Establishments with Less than 10 Employees",
        "period": "2021",
        "indicator": "employees",
        "value": 4,
        "unit": "count",
    }


def _shapes() -> dict[str, list[dict[str, object]]]:
    return {
        "wage_sector": [
            {
                "year": "2021",
                "sector": "Private",
                "lqt": "خاص",
                "gender": "Males",
                "lnw": "ذكور",
                "paid_employment_workers": 5,
                "monthly_average_wage_qr": 6,
            }
        ],
        "wage_bands_priv": [
            {
                "year": "2021",
                "wage_group": "1000 Riyals",
                "fy_l_jr": "فئة تجريبية",
                "number_of_occupations": 3,
                "percentage": 1,
            }
        ],
        "sec_hr_comp_occ": [
            {
                "year": "2021",
                "type_of_compensation": "Wages and Salaries",
                "nw_lt_wyd": "الاجور والرواتب",
                "occupation": "Clerks",
                "lmhn": "كتبة",
                "compensation_of_employees_value_in_1_000_qr": 9,
            }
        ],
        "util_water": [{"year": "2025", "zone_number": "7", "value": 15}],
        "hotel_segment": [
            {
                "segment": "Qatar+",
                "date": "2014-01",
                "supply": 10,
                "demand": 4,
                "occupancy_rate": 1,
                "average_daily_rate": 2,
                "revenue_per_available_room": 3,
                "sample_properties": 1,
                "sample_rooms": 2,
                "census_properties": 3,
                "census_rooms": 4,
            }
        ],
        "cpi_group": [
            {
                "year": "2020",
                "month": "Jan",
                "lshhr": "يناير",
                "group_code": "7",
                "group": "Tobacco",
                "lmjmw": "التبغ",
                "cpi_index": 101,
            }
        ],
        "sec_hr_size": [
            {
                "year": "2022",
                "activity_code": 561,
                "main_economic_activity": "invented-activity",
                "lnsht_lqtsdy_lry_ysy": "نشاط تجريبي",
                "size_of_establishment": "Establishments with less than 10 Employees",
                "hjm_lmnsh": "المنشآت التي يعمل بها أقل من 10 المشتغلين",
                "number_of_employees": 11,
                "number_of_establishments": 12,
            }
        ],
    }


def _stub_additions(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from eii_custodian.publicdata.additions import build as additions_build
    from eii_custodian.publicdata.fetch.bounded import file_hash
    from eii_custodian.publicdata.review import cache_fixture

    output = tmp_path / "additions/current"
    table = output / "tables/pub_establishment_size.parquet"
    table.parent.mkdir(parents=True, exist_ok=True)
    table.write_bytes(b"SYN-invented-parquet")
    manifest = {
        "tables": [{"name": "pub_establishment_size", "sha256": file_hash(table)}],
        "pending_slugs": [],
    }
    (output / "manifest.json").write_text(json.dumps(manifest))
    monkeypatch.setattr(additions_build, "build_additions", lambda *_args: output)
    monkeypatch.setattr(cache_fixture, "read_parquet", lambda _body: [_bulletin_row()])


def _failed(build, rows: tuple) -> list[dict[str, str]]:
    keys = {row.key for row in rows}
    record = check(
        entries=rows,
        pack=Pack(
            sources={row.source_id: (row.slug,) for row in rows},
            forbidden=frozenset(),
        ),
        inventory={row.source_id: (row.slug,) for row in rows},
        catalogue=frozenset(table for row in rows for table in row.release_tables),
        receipts={key: build.receipts[key] for key in keys if key in build.receipts},
        outputs={key: build.source_tables.get(key, ()) for key in keys},
        absences={},
        cached_source_ids=[],
    )
    return [item for item in record if item["state"] == "failed" and item["id"] in keys]


def test_sec_hr_size_selected_reaches_both_tables_and_completeness(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bulletin = entry(
        "est_size_act",
        key=BULLETIN_KEY,
        release_tables=("pub_establishment_size",),
    )
    _stub_additions(tmp_path, monkeypatch)
    control = context(tmp_path, (bulletin,))
    control.selected = {bulletin.key: "a" * 64}
    control.receipts = {bulletin.key: receipt(bulletin)}
    control.additions()
    assert control.tables["pub_establishment_size"] == [_bulletin_row()]
    assert "sec_hr_size" not in control.source_tables

    stored = {key: series_cache(tmp_path, key, rows) for key, rows in _shapes().items()}
    series_entries = tuple(item[0] for item in stored.values())
    build = context(tmp_path, (bulletin, *series_entries))
    build.selected = {bulletin.key: "a" * 64}
    build.selected.update({item[0].key: item[1] for item in stored.values()})
    build.receipts = {bulletin.key: receipt(bulletin)}
    build.additions()
    with pytest.raises(AssemblyError, match=r"^assembly_regression_refused$"):
        build.series_stage()
    assert _failed(build, series_entries) == []
    size_rows = [
        row
        for row in build.tables["pub_establishment_size"]
        if row.get("source_key") == "sec_hr_size"
    ]
    assert size_rows == [
        {
            "table_code": "sec_hr_size",
            "activity_key": "561",
            "size_class": "under_10",
            "period": "2022",
            "indicator": "employees",
            "value": 11,
            "unit": "count",
            "source_key": "sec_hr_size",
        },
        {
            "table_code": "sec_hr_size",
            "activity_key": "561",
            "size_class": "under_10",
            "period": "2022",
            "indicator": "establishments",
            "value": 12,
            "unit": "count",
            "source_key": "sec_hr_size",
        },
    ]
    assert build.tables["pub_establishment_size"][0] == _bulletin_row()
    assert set(build.source_tables["sec_hr_size"]) == {
        "pub_establishment_size",
        "pub_sector_accounts",
    }
