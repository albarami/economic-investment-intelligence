"""Country-question cards: invented customs, licence and hotel figures."""

from __future__ import annotations

import logging
import random
from decimal import Decimal
from typing import Any

import pytest
from product.tests.market_reads_support import (
    AR_A,
    AR_B,
    M1,
    M2,
    SOURCE_A,
    SOURCE_B,
    InventedStore,
    base_tables,
    context,
    facts_by_id,
)
from pydantic import ValidationError

from eii_core.facts import validate_chain
from eii_product.api.release import Binding, MountedRelease
from eii_product.api.results import wire_fact
from eii_product.tools.public_context_tools import CARD_MODELS, run_card
from eii_product.tools.registry import public_card_descriptors, tool_keys

YEAR_2024 = Decimal("18000000.00")
YEAR_2025 = Decimal("186000000.50")
USA_2025 = Decimal("36000000.50")
OTHERS_2025 = Decimal("15600000.00")
TEN_2025 = Decimal("170400000.50")


def card(store: InventedStore, tool: str, args: dict[str, Any]) -> Any:
    assert tool in CARD_MODELS
    parsed = CARD_MODELS[tool].model_validate(args).model_dump(exclude_none=True)
    return run_card(store, tool, parsed, context())


def mount_for(store: InventedStore) -> MountedRelease:
    mount = MountedRelease.__new__(MountedRelease)
    mount.store = store
    mount.citations = {}
    mount.emitted = {}
    mount.answered = {}
    mount.artefact_lineages = {}
    mount.rows = {
        "fact_lineage": tuple(store.tables["fact_lineage"]),
        "source_registry": tuple(store.tables["source_registry"]),
    }
    mount.summary = lambda: {  # type: ignore[method-assign]
        "tables": [
            {"tableName": name} for name in store.tables if name != "release_manifest"
        ]
    }
    return mount


def test_t1_imports_sheet_hand_sums_years_origins_and_partial() -> None:
    result = card(InventedStore(), "imports_sheet", {"goods": "medical_equipment"})
    payload = result.payload
    assert payload["goods"] == "medical_equipment"
    assert payload["headings"] == ["9018", "9019", "9020", "9021", "9022"]
    assert payload["period"] == "2025"
    entries = payload["entries"]
    years = [row for row in entries if row["kind"] == "year"]
    assert [row["period"] for row in years] == ["2024", "2025"]
    facts = facts_by_id(result)
    assert facts[years[0]["exact_fact_id"]].value == YEAR_2024
    assert facts[years[0]["fact_id"]].value == Decimal("18.0")
    assert facts[years[0]["fact_id"]].unit == "qar_million"
    assert facts[years[0]["exact_fact_id"]].unit == "qar"
    assert facts[years[1]["exact_fact_id"]].value == YEAR_2025
    assert facts[years[1]["fact_id"]].value == Decimal("186.0")
    partial = [row for row in entries if row["kind"] == "partial"]
    assert partial == [
        {
            "kind": "partial",
            "period": "2026",
            "first": "2026-01",
            "last": "2026-08",
            "status": "NO_DATA",
            "reason_key": "period_incomplete",
        }
    ]
    origins = [row for row in entries if row["kind"] == "origin"]
    assert [row["origin"] for row in origins] == [
        "USA",
        "DEU",
        "CHN",
        "MEX",
        "GBR",
        "CHE",
        "JPN",
        "ITA",
        "IRL",
        "KOR",
    ]
    assert facts[origins[0]["exact_fact_id"]].value == USA_2025
    others = next(row for row in entries if row["kind"] == "others")
    assert facts[others["exact_fact_id"]].value == OTHERS_2025
    assert (
        facts[origins[0]["exact_fact_id"]].value
        + sum(facts[row["exact_fact_id"]].value for row in origins[1:])
        + facts[others["exact_fact_id"]].value
        == YEAR_2025
    )
    assert TEN_2025 + OTHERS_2025 == YEAR_2025
    assert years[1]["bar"] == 1000
    assert years[0]["bar"] == 97
    assert origins[0]["bar"] == 194
    assert all(row["status"] == "OK" for row in years + origins + [others])


def test_t2_random_table_origins_bars_and_foreign_heading() -> None:
    rng = random.Random(202612260)
    tables = base_tables()
    rows = []
    origins = [f"S{index:02d}" for index in range(14)]
    for origin in origins:
        value = Decimal(rng.randint(1, 5000)) + Decimal("0.25")
        for month in range(1, 13):
            rows.append(
                {
                    "tariff_code": "902100010",
                    "description_en": "SYN",
                    "description_ar": "س",
                    "origin_iso3": origin,
                    "period": f"2024-{month:02d}",
                    "value_qar": value,
                    "weight_kg": None,
                    "quantity": None,
                    "quantity_unit": None,
                    "source_id": SOURCE_A,
                }
            )
    foreign = dict(rows[0], tariff_code="841800000", value_qar=Decimal("99999.00"))
    tables["pub_customs_import"] = [*rows, foreign]
    tables["fact_lineage"] = [
        row
        for row in tables["fact_lineage"]
        if row["table_name"] != "pub_customs_import"
    ] + [
        {
            "lineage_id": "lin_pub_customs_import",
            "table_name": "pub_customs_import",
            "source_id": SOURCE_A,
            "input_class": "public",
            "transform": "invented.read@v1",
        }
    ]
    tables["source_registry"] = [
        row for row in tables["source_registry"] if row["source_id"] != SOURCE_B
    ]
    result = card(
        InventedStore(tables), "imports_sheet", {"goods": "medical_equipment"}
    )
    facts = facts_by_id(result)
    entries = result.payload["entries"]
    year = next(row for row in entries if row["kind"] == "year")
    origin_rows = [row for row in entries if row["kind"] == "origin"]
    others = next(row for row in entries if row["kind"] == "others")
    year_exact = facts[year["exact_fact_id"]].value
    summed = (
        sum(facts[row["exact_fact_id"]].value for row in origin_rows)
        + facts[others["exact_fact_id"]].value
    )
    assert summed == year_exact
    exacts = [facts[year["exact_fact_id"]].value] + [
        facts[row["exact_fact_id"]].value for row in [*origin_rows, others]
    ]
    bars = [year["bar"], *[row["bar"] for row in origin_rows], others["bar"]]
    assert max(bars) == 1000
    assert year["bar"] == 1000
    assert all(row["bar"] < 1000 for row in origin_rows)
    assert all(0 <= bar <= 1000 for bar in bars)
    ordered = sorted(zip(exacts, bars, strict=True), reverse=True)
    assert [bar for _, bar in ordered] == sorted(bars, reverse=True)
    without = card(
        InventedStore({**tables, "pub_customs_import": rows}),
        "imports_sheet",
        {"goods": "medical_equipment"},
    )
    assert facts_by_id(without)[
        without.payload["entries"][0]["exact_fact_id"]
    ].value == (year_exact)


def test_t3_ties_nought_eleven_months_and_two_files() -> None:
    tables = base_tables()
    rows = []
    for origin, monthly in (("AAA", Decimal("10.00")), ("BBB", Decimal("10.00"))):
        for month in range(1, 13):
            rows.append(
                {
                    "tariff_code": "901800000",
                    "description_en": "SYN",
                    "description_ar": "س",
                    "origin_iso3": origin,
                    "period": f"2023-{month:02d}",
                    "value_qar": monthly,
                    "weight_kg": None,
                    "quantity": None,
                    "quantity_unit": None,
                    "source_id": SOURCE_A if month <= 6 else SOURCE_B,
                }
            )
    for month in range(1, 12):
        rows.append(
            {
                "tariff_code": "901800000",
                "description_en": "SYN",
                "description_ar": "س",
                "origin_iso3": "CCC",
                "period": f"2022-{month:02d}",
                "value_qar": Decimal("1.00"),
                "weight_kg": None,
                "quantity": None,
                "quantity_unit": None,
                "source_id": SOURCE_A,
            }
        )
    rows.append(
        {
            "tariff_code": "901800000",
            "description_en": "SYN",
            "description_ar": "س",
            "origin_iso3": "DDD",
            "period": "2023-01",
            "value_qar": Decimal("0.00"),
            "weight_kg": None,
            "quantity": None,
            "quantity_unit": None,
            "source_id": SOURCE_A,
        }
    )
    tables["pub_customs_import"] = rows
    result = card(
        InventedStore(tables), "imports_sheet", {"goods": "medical_equipment"}
    )
    entries = result.payload["entries"]
    assert result.payload["period"] == "2023"
    origins = [row for row in entries if row["kind"] == "origin"]
    assert [row["origin"] for row in origins] == ["AAA", "BBB", "DDD"]
    facts = facts_by_id(result)
    assert facts[origins[2]["exact_fact_id"]].value == Decimal("0.00")
    partial = next(row for row in entries if row["kind"] == "partial")
    assert partial["period"] == "2022"
    assert partial["reason_key"] == "period_incomplete"
    year = next(row for row in entries if row["kind"] == "year")
    lineage = [
        row
        for row in tables["fact_lineage"]
        if row["lineage_id"] == facts[year["exact_fact_id"]].lineage_ref
    ]
    assert {row["source_id"] for row in lineage} == {SOURCE_A, SOURCE_B}


def test_t4_licence_activities_stay_apart_and_missing_is_not_nought() -> None:
    result = card(InventedStore(), "licence_table", {"trade": "medical_equipment"})
    entries = result.payload["entries"]
    assert result.payload["trade"] == "medical_equipment"
    assert result.payload["period"] == "2025-05"
    first = [row for row in entries if row["activity_code"] == "4649501"]
    second = [row for row in entries if row["activity_code"] == "4773032"]
    assert first and second
    assert all(row["activity_code"] != "4649501+4773032" for row in entries)
    facts = facts_by_id(result)
    published = next(
        row for row in first if row["municipality_code"] == M1 and row["status"] == "OK"
    )
    assert facts[published["fact_id"]].value == 11
    assert published["name_ar"] == AR_A
    assert published["name_ar"].encode("utf-8") == AR_A.encode("utf-8")
    missing = next(row for row in first if row["municipality_code"] == M2)
    assert missing["status"] == "NO_DATA"
    assert missing["reason_key"] == "not_published"
    assert "fact_id" not in missing
    one = card(
        InventedStore(),
        "licence_table",
        {"trade": "medical_equipment", "municipality_code": M1},
    )
    assert {row["municipality_code"] for row in one.payload["entries"]} == {M1}
    assert [row["activity_code"] for row in one.payload["entries"]] == [
        "4649501",
        "4773032",
    ]
    assert facts_by_id(one)[one.payload["entries"][1]["fact_id"]].value == 7
    assert one.payload["entries"][1]["name_ar"] == AR_B


def test_t5_hotel_percent_hole_classes_and_facility_types() -> None:
    occ = card(InventedStore(), "hotel_sheet", {"indicator": "occupancy"})
    months = [row for row in occ.payload["entries"] if row["kind"] == "month"]
    three = [row for row in months if row["star_class"] == "SYN-3star"]
    assert [row["period"] for row in three] == ["2024-01", "2024-02", "2024-03"]
    hole = next(row for row in three if row["period"] == "2024-02")
    assert hole["status"] == "NO_DATA"
    facts = facts_by_id(occ)
    jan = next(row for row in three if row["period"] == "2024-01")
    assert facts[jan["fact_id"]].value == Decimal("55.50")
    assert facts[jan["fact_id"]].unit == "percent"
    five = [row for row in months if row["star_class"] == "SYN-5star"]
    assert [row["period"] for row in five] == ["2024-01"]
    facilities = [row for row in occ.payload["entries"] if row["kind"] == "facilities"]
    types = {(row["municipality_code"], row["facility_type"]) for row in facilities}
    assert (M1, "Hotels") in types and (M1, "Hotel Apartments") in types
    hotels = next(
        row
        for row in facilities
        if row["municipality_code"] == M1 and row["facility_type"] == "Hotels"
    )
    apartments = next(
        row
        for row in facilities
        if row["municipality_code"] == M1 and row["facility_type"] == "Hotel Apartments"
    )
    assert hotels["period"] == apartments["period"] == "2024"
    assert facts[hotels["fact_id"]].value == 12
    assert facts[apartments["fact_id"]].value == 5
    assert jan["bar"] == 555
    adr = card(InventedStore(), "hotel_sheet", {"indicator": "adr"})
    adr_months = [row for row in adr.payload["entries"] if row["kind"] == "month"]
    assert facts_by_id(adr)[adr_months[0]["fact_id"]].unit == "qar"


@pytest.mark.parametrize("engine", ["embedded", "postgres"])
def test_t5_two_months_above_full_occupancy_keep_their_difference(
    engine: Any,
) -> None:
    tables = base_tables()
    template = tables["pub_hotel_monthly"][0]
    tables["pub_hotel_monthly"] = [
        dict(
            template,
            indicator="occupancy",
            period=period,
            star_class="SYN-low",
            value=Decimal(value),
        )
        for period, value in (
            ("2024-01", "100.0"),
            ("2024-02", "102.0"),
            ("2024-03", "102.8"),
        )
    ]
    result = card(
        InventedStore(tables, engine), "hotel_sheet", {"indicator": "occupancy"}
    )
    facts = facts_by_id(result)
    months = [row for row in result.payload["entries"] if row["kind"] == "month"]
    assert [facts[row["fact_id"]].value for row in months] == [
        Decimal("100.0"),
        Decimal("102.0"),
        Decimal("102.8"),
    ]
    assert [row["bar"] for row in months] == [973, 992, 1000]


def test_t6_chain_prepare_card_and_cut_chain_withholds() -> None:
    store = InventedStore()
    result = card(store, "imports_sheet", {"goods": "medical_equipment"})
    year = next(row for row in result.payload["entries"] if row["kind"] == "year")
    fact = facts_by_id(result)[year["exact_fact_id"]]
    lines = [
        row
        for row in store.tables["fact_lineage"]
        if row["lineage_id"] == fact.lineage_ref
    ]
    sources = [
        row
        for row in store.tables["source_registry"]
        if row["source_id"] in {line["source_id"] for line in lines}
    ]
    assert validate_chain(fact.lineage_ref, lines, sources) is None
    assert {row["source_id"] for row in lines} == {SOURCE_A, SOURCE_B}
    mount = mount_for(store)
    mount.prepare_card(result)()
    chain = mount.project(fact, Binding(metricKey="customs_import_qar", qualifiers={}))
    assert set(chain["lineage"]["sourceIds"]) == {SOURCE_A, SOURCE_B}
    cut = InventedStore()
    cut.tables["source_registry"] = [
        row for row in cut.tables["source_registry"] if row["source_id"] != SOURCE_B
    ]
    withheld = card(cut, "imports_sheet", {"goods": "medical_equipment"})
    year_cut = next(
        row
        for row in withheld.payload["entries"]
        if row["kind"] == "year" and row["period"] == "2025"
    )
    assert year_cut["status"] == "NO_DATA"
    assert "fact_id" not in year_cut


def test_t7_missing_table_and_table_without_lineage() -> None:
    missing = InventedStore()
    missing.tables["release_manifest"] = [
        row
        for row in missing.tables["release_manifest"]
        if row["table_name"] != "pub_customs_import"
    ]
    gone = card(missing, "imports_sheet", {"goods": "medical_equipment"})
    assert gone.status == "NO_DATA"
    assert gone.reason == "missing_input" or gone.payload["entries"][0][
        "reason_key"
    ] == ("missing_input")
    bare = InventedStore()
    bare.tables["fact_lineage"] = [
        row
        for row in bare.tables["fact_lineage"]
        if row["table_name"] != "pub_customs_import"
    ]
    with pytest.raises(ValueError, match="missing_input"):
        card(bare, "imports_sheet", {"goods": "medical_equipment"})
    for table, tool, args in (
        ("pub_licence_active", "licence_table", {"trade": "cafes"}),
        ("pub_hotel_monthly", "hotel_sheet", {"indicator": "occupancy"}),
    ):
        store = InventedStore()
        store.tables["release_manifest"] = [
            row
            for row in store.tables["release_manifest"]
            if row["table_name"] != table
        ]
        result = card(store, tool, args)
        assert result.status == "NO_DATA"


def test_t8_refusals_do_not_repeat_the_sent_value(
    caplog: pytest.LogCaptureFixture,
) -> None:
    store = InventedStore()
    cases: list[tuple[str, dict[str, object]]] = [
        ("imports_sheet", {"goods": "not_a_closed_good"}),
        ("imports_sheet", {"goods": "medical_equipment", "extra": "SECRET-VALUE"}),
        ("imports_sheet", {"goods": 12}),
        ("licence_table", {"trade": "spaceships"}),
        ("licence_table", {"trade": "cafes", "municipality_code": "SYN-absent"}),
        ("hotel_sheet", {"indicator": "supply"}),
        ("hotel_sheet", {"indicator": "occupancy", "star_class": "SYN-3star"}),
    ]
    caplog.set_level(logging.DEBUG)
    for tool, args in cases:
        with pytest.raises((ValidationError, ValueError)) as caught:
            if tool not in CARD_MODELS:
                raise AssertionError("card missing")
            try:
                parsed = CARD_MODELS[tool].model_validate(args)
            except ValidationError:
                raise ValueError("INVALID_ARGUMENT") from None
            run_card(store, tool, parsed.model_dump(exclude_none=True), context())
        text = str(caught.value) + caplog.text
        for value in args.values():
            if isinstance(value, str) and value not in {
                "medical_equipment",
                "cafes",
                "occupancy",
            }:
                assert value not in text


def test_t9_closed_lists_hold_the_three_cards() -> None:
    keys = tool_keys()
    assert "imports_sheet" in keys
    assert "licence_table" in keys
    assert "hotel_sheet" in keys
    owned = {item.key: item.queries for item in public_card_descriptors(context())}
    assert "market_reads_customs" in owned["imports_sheet"]
    assert "market_reads_licences" in owned["licence_table"]
    assert "market_reads_hotel_months" in owned["hotel_sheet"]


def test_t10_wire_keeps_exact_sums() -> None:
    result = card(InventedStore(), "imports_sheet", {"goods": "medical_equipment"})
    year = next(
        row
        for row in result.payload["entries"]
        if row["kind"] == "year" and row["period"] == "2025"
    )
    fact = facts_by_id(result)[year["exact_fact_id"]]
    assert fact.value == YEAR_2025
    wired = wire_fact(fact)
    assert Decimal(str(wired["value"])) == YEAR_2025
    million = facts_by_id(result)[year["fact_id"]]
    assert wire_fact(million)["unit"] == "qar_million"
    hotel = card(InventedStore(), "hotel_sheet", {"indicator": "occupancy"})
    month = next(
        row
        for row in hotel.payload["entries"]
        if row["kind"] == "month"
        and row["period"] == "2024-01"
        and row["star_class"] == "SYN-3star"
    )
    assert wire_fact(facts_by_id(hotel)[month["fact_id"]])["value"] == Decimal("55.50")
