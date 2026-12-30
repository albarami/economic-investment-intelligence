"""Licence issues and cancellations side by side: invented tables only."""

from __future__ import annotations

import json
import logging
import re
from typing import Any

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from product.tests.market_reads_support import (
    M1,
    M2,
    RELEASE,
    InventedStore,
    base_tables,
    context,
    facts_by_id,
    licence_row,
    lineage_row,
    source_row,
)
from pydantic import ValidationError

from eii_core.calc.market_reads import months_between
from eii_core.facts import validate_chain
from eii_product.api.release import Binding, MountedRelease
from eii_product.api.results import error_response
from eii_product.tools.public_context_tools import CARD_MODELS, run_card
from eii_product.tools.registry import public_card_descriptors, tool_keys

SOURCE_ISS = "SYN-iss"
SOURCE_CAN = "SYN-can"
ACT_A = "4649501"
ACT_B = "4773032"
ACT_REST = "5610101"
AR_A = "اختبار-أ"
AR_B = "اختبار-ب"
LAST = "2025-05"
FIRST = "2023-06"
WINDOW = months_between(FIRST, LAST)
T1_MONTHS = ("2025-03", "2025-04", "2025-05")
FORBIDDEN = (
    "difference",
    "net",
    "growth",
    "rate",
    "share",
    "opening",
    "closure",
    "balance",
)


def card(store: InventedStore, args: dict[str, Any]) -> Any:
    assert "licence_changes" in CARD_MODELS
    parsed = (
        CARD_MODELS["licence_changes"]
        .model_validate(args)
        .model_dump(exclude_none=True)
    )
    return run_card(store, "licence_changes", parsed, context())


def mount_for(store: InventedStore) -> MountedRelease:
    mount = MountedRelease.__new__(MountedRelease)
    mount.store = store
    mount.citations = {}
    mount.emitted = {}
    mount.answered = {}
    mount.artefact_lineages = {}
    mount.rows = {
        "fact_lineage": store.tables["fact_lineage"],
        "source_registry": store.tables["source_registry"],
    }
    mount.summary = lambda: {  # type: ignore[method-assign]
        "tables": [
            {"tableName": name} for name in store.tables if name != "release_manifest"
        ]
    }
    return mount


def issued_row(
    activity: str, municipality: str, period: str, count: int
) -> dict[str, Any]:
    return {
        "municipality_code": municipality,
        "activity_code": activity,
        "period": period,
        "issued_count": count,
        "source_id": SOURCE_ISS,
    }


def cancelled_row(
    activity: str,
    municipality: str,
    period: str,
    count: int,
    bulk: bool = False,
) -> dict[str, Any]:
    return {
        "municipality_code": municipality,
        "activity_code": activity,
        "period": period,
        "cancelled_count": count,
        "bulk_month": bulk,
        "source_id": SOURCE_CAN,
    }


def _manifest(tables: dict[str, list[dict[str, Any]]]) -> list[dict[str, Any]]:
    return [
        {
            "release_id": RELEASE,
            "table_name": name,
            "provenance_class": "public",
            "file": name + ".parquet",
            "sha256": "77" * 32,
            "row_count": len(rows),
            "schema_sha256": "88" * 32,
            "release_kind": "public_only",
            "release_contract_version": "v1",
            "build_id": "SYN-build",
            "built_at": "2026-01-02T00:00:00Z",
            "code_version": "v1",
            "rules_version_id": "v1",
            "engine_versions": "invented",
            "fc_register_sha256": None,
        }
        for name, rows in sorted(tables.items())
        if name != "release_manifest"
    ]


class ChangeStore(InventedStore):
    """Invented store that also answers the issued and cancelled queries."""

    def fetch(self, query: object, params: dict[str, Any]) -> Any:
        from eii_product.store.protocol import QueryResult
        from eii_product.store.registry import PACKAGED, require_query

        spec = require_query(PACKAGED, query)
        name = spec.name
        if name == "market_reads_licence_issued":
            codes = set(params["activity_codes"])
            rows = [
                row
                for row in self.tables.get("pub_licence_issued", [])
                if row["activity_code"] in codes
            ]
            rows.sort(
                key=lambda row: (
                    row["activity_code"],
                    row["municipality_code"],
                    row["period"],
                )
            )
        elif name == "market_reads_licence_cancelled":
            codes = set(params["activity_codes"])
            rows = [
                {
                    **row,
                    "bulk_month": "true" if row["bulk_month"] else "false",
                }
                for row in self.tables.get("pub_licence_cancelled", [])
                if row["activity_code"] in codes
            ]
            rows.sort(
                key=lambda row: (
                    row["activity_code"],
                    row["municipality_code"],
                    # The stored query orders an undated row last.
                    row["period"] is None,
                    row["period"] or "",
                )
            )
        elif name == "market_reads_licence_issued_span":
            rows = [
                {
                    "municipality_code": str(row["municipality_code"]),
                    "activity_code": str(row["activity_code"]),
                    "period": str(row["period"]),
                }
                for row in self.tables.get("pub_licence_issued", [])
            ]
            rows.sort(
                key=lambda row: (
                    row["municipality_code"],
                    row["activity_code"],
                    row["period"],
                )
            )
        elif name == "market_reads_licence_cancelled_span":
            rows = [
                {
                    "municipality_code": str(row["municipality_code"]),
                    "activity_code": str(row["activity_code"]),
                    "period": str(row["period"]),
                }
                for row in self.tables.get("pub_licence_cancelled", [])
            ]
            rows.sort(
                key=lambda row: (
                    row["municipality_code"],
                    row["activity_code"],
                    row["period"],
                )
            )
        else:
            return super().fetch(query, params)
        names = tuple(column.name for column in spec.returns)
        projected = tuple(tuple(row[column] for column in names) for row in rows)
        return QueryResult(names, projected)


def change_tables(
    issued: list[dict[str, Any]],
    cancelled: list[dict[str, Any]],
    *,
    active: list[dict[str, Any]] | None = None,
) -> dict[str, list[dict[str, Any]]]:
    tables = base_tables()
    tables["pub_licence_issued"] = issued
    tables["pub_licence_cancelled"] = cancelled
    if active is not None:
        tables["pub_licence_active"] = active
    tables["fact_lineage"] = [
        *tables["fact_lineage"],
        lineage_row("pub_licence_issued", SOURCE_ISS),
        lineage_row("pub_licence_cancelled", SOURCE_CAN),
    ]
    tables["source_registry"] = [
        *tables["source_registry"],
        source_row(SOURCE_ISS, "aa" * 32),
        source_row(SOURCE_CAN, "bb" * 32),
    ]
    tables["release_manifest"] = _manifest(tables)
    return tables


def t1_tables() -> dict[str, list[dict[str, Any]]]:
    issued = [
        issued_row(ACT_A, M1, "2025-03", 3),
        issued_row(ACT_A, M1, "2025-04", 0),
        issued_row(ACT_A, M1, "2025-05", 5),
        issued_row(ACT_B, M1, "2025-05", 2),
    ]
    cancelled = [
        cancelled_row(ACT_A, M1, "2025-03", 2),
        cancelled_row(ACT_A, M1, "2025-04", 4),
        cancelled_row(ACT_A, M1, "2025-05", 1),
        cancelled_row(ACT_B, M1, "2025-05", 3),
    ]
    active = [
        licence_row(ACT_A, AR_A, M1, LAST, 11),
        licence_row(ACT_B, AR_B, M1, LAST, 7),
    ]
    return change_tables(issued, cancelled, active=active)


def walk_values(node: object) -> list[object]:
    if isinstance(node, dict):
        out: list[object] = []
        for key, value in node.items():
            out.append(key)
            out.extend(walk_values(value))
        return out
    if isinstance(node, (list, tuple)):
        out = []
        for item in node:
            out.extend(walk_values(item))
        return out
    return [node]


def test_t1_c22_fixture_eight_and_seven_side_by_side() -> None:
    result = card(ChangeStore(t1_tables()), {"trade": "medical_equipment"})
    assert result.payload["trade"] == "medical_equipment"
    assert result.payload["first"] == FIRST
    assert result.payload["last"] == LAST
    issued = next(
        row
        for row in result.payload["entries"]
        if row["kind"] == "issued_total"
        and row["activity_code"] == ACT_A
        and row["municipality_code"] == M1
    )
    cancelled = next(
        row
        for row in result.payload["entries"]
        if row["kind"] == "cancelled_total"
        and row["activity_code"] == ACT_A
        and row["municipality_code"] == M1
    )
    facts = facts_by_id(result)
    assert issued["status"] == "OK"
    assert cancelled["status"] == "OK"
    assert facts[issued["fact_id"]].value == 8
    assert facts[cancelled["fact_id"]].value == 7
    held = (
        walk_values(result.payload)
        + [fact.value for fact in result.facts]
        + [key for fact in result.facts for key in fact.caveat_keys]
    )
    assert 1 not in held
    assert "1" not in {str(item) for item in held}
    blob = json.dumps(result.payload, ensure_ascii=False).lower()
    for word in FORBIDDEN:
        token = re.compile(rf"(?<![a-z]){word}(?![a-z])")
        assert token.search(blob) is None
        for fact in result.facts:
            assert token.search(fact.label_en.lower()) is None
            assert token.search(fact.label_ar.lower()) is None


def test_t2_shared_months_and_missing_partition() -> None:
    tables = t1_tables()
    tables["pub_licence_issued"].append(issued_row(ACT_A, M1, "2025-02", 9))
    tables["pub_licence_cancelled"].append(cancelled_row(ACT_A, M1, "2025-01", 6))
    tables["release_manifest"] = _manifest(tables)
    result = card(ChangeStore(tables), {"trade": "medical_equipment"})
    issued = next(
        row
        for row in result.payload["entries"]
        if row["kind"] == "issued_total"
        and row["activity_code"] == ACT_A
        and row["municipality_code"] == M1
    )
    cancelled = next(
        row
        for row in result.payload["entries"]
        if row["kind"] == "cancelled_total"
        and row["activity_code"] == ACT_A
        and row["municipality_code"] == M1
    )
    assert issued["months"] == cancelled["months"] == list(T1_MONTHS)
    assert "2025-02" in issued["missing"]
    assert "2025-01" in issued["missing"]
    assert issued["missing"] == cancelled["missing"]
    assert set(issued["months"]) | set(issued["missing"]) == set(WINDOW)
    assert set(issued["months"]) & set(issued["missing"]) == set()
    facts = facts_by_id(result)
    assert facts[issued["fact_id"]].value == 8
    assert facts[cancelled["fact_id"]].value == 7


@given(
    issued_months=st.lists(
        st.sampled_from(list(WINDOW)), min_size=0, max_size=8, unique=True
    ),
    cancelled_months=st.lists(
        st.sampled_from(list(WINDOW)), min_size=0, max_size=8, unique=True
    ),
)
@settings(max_examples=20, deadline=None)
def test_t2_property_months_equal_and_partition_the_window(
    issued_months: list[str], cancelled_months: list[str]
) -> None:
    issued = [issued_row(ACT_A, M1, month, 2) for month in issued_months]
    cancelled = [cancelled_row(ACT_A, M1, month, 3) for month in cancelled_months]
    if not issued:
        issued = [issued_row(ACT_A, M2, LAST, 1)]
    if not cancelled:
        cancelled = [cancelled_row(ACT_A, M2, LAST, 1)]
    result = card(
        ChangeStore(change_tables(issued, cancelled)),
        {"trade": "medical_equipment", "municipality_code": M1},
    )
    issued_total = next(
        row
        for row in result.payload["entries"]
        if row["kind"] == "issued_total" and row["activity_code"] == ACT_A
    )
    cancelled_total = next(
        row
        for row in result.payload["entries"]
        if row["kind"] == "cancelled_total" and row["activity_code"] == ACT_A
    )
    if issued_total.get("basis") == "cancelled_only":
        return
    assert issued_total["months"] == cancelled_total["months"]
    assert issued_total["missing"] == cancelled_total["missing"]
    window = months_between(result.payload["first"], result.payload["last"])
    assert set(issued_total["months"]) | set(issued_total["missing"]) == set(window)


def test_t3_window_year_turn_undated_and_earlier_table() -> None:
    issued = [
        issued_row(ACT_A, M1, "2024-12", 2),
        issued_row(ACT_A, M1, "2025-01", 3),
        issued_row(ACT_A, M1, "2025-03", 4),
    ]
    cancelled = [
        cancelled_row(ACT_A, M1, "2024-12", 1),
        cancelled_row(ACT_A, M1, "2025-01", 1),
        cancelled_row(ACT_A, M1, "UNDATED", 9),
        cancelled_row(ACT_A, M1, "2025-05", 8),
    ]
    result = card(
        ChangeStore(change_tables(issued, cancelled)),
        {"trade": "medical_equipment"},
    )
    assert result.payload["last"] == "2025-03"
    assert result.payload["first"] == "2023-04"
    window = months_between("2023-04", "2025-03")
    assert len(window) == 24
    issued_total = next(
        row
        for row in result.payload["entries"]
        if row["kind"] == "issued_total"
        and row["activity_code"] == ACT_A
        and row["municipality_code"] == M1
    )
    assert "UNDATED" not in issued_total["months"]
    assert "UNDATED" not in issued_total["missing"]
    assert "2025-05" not in issued_total["months"]
    facts = facts_by_id(result)
    cancelled_total = next(
        row
        for row in result.payload["entries"]
        if row["kind"] == "cancelled_total"
        and row["activity_code"] == ACT_A
        and row["municipality_code"] == M1
    )
    assert facts[issued_total["fact_id"]].value == 5
    assert facts[cancelled_total["fact_id"]].value == 2


def test_t4_missing_month_is_not_nought_published_nought_is() -> None:
    issued = [
        issued_row(ACT_A, M1, "2025-04", 0),
        issued_row(ACT_A, M1, "2025-05", 5),
    ]
    cancelled = [
        cancelled_row(ACT_A, M1, "2025-04", 0),
        cancelled_row(ACT_A, M1, "2025-05", 1),
    ]
    result = card(
        ChangeStore(change_tables(issued, cancelled)),
        {"trade": "medical_equipment", "municipality_code": M1},
    )
    months = [
        row
        for row in result.payload["entries"]
        if row["kind"] == "issued_month" and row["activity_code"] == ACT_A
    ]
    hole = next(row for row in months if row["period"] == "2025-03")
    nought = next(row for row in months if row["period"] == "2025-04")
    assert hole["status"] == "NO_DATA"
    assert hole["reason_key"] == "not_published"
    assert "fact_id" not in hole
    assert nought["status"] == "OK"
    assert facts_by_id(result)[nought["fact_id"]].value == 0


def test_t5_unpublished_activity_no_shared_month_and_bulk() -> None:
    issued = [
        issued_row(ACT_A, M1, "2025-04", 3),
        issued_row(ACT_A, M1, "2025-05", 5),
        issued_row(ACT_B, M1, "2025-03", 2),
    ]
    cancelled = [
        cancelled_row(ACT_A, M1, "2025-04", 4, bulk=True),
        cancelled_row(ACT_A, M1, "2025-05", 1),
        cancelled_row(ACT_A, M1, "2025-02", 7, bulk=True),
        cancelled_row(ACT_B, M1, "2025-04", 6),
        cancelled_row(ACT_REST, M1, "2025-04", 9, bulk=True),
        cancelled_row(ACT_REST, M1, "2025-05", 2),
    ]
    tables = change_tables(issued, cancelled)
    medical = card(ChangeStore(tables), {"trade": "medical_equipment"})
    issued_a = next(
        row
        for row in medical.payload["entries"]
        if row["kind"] == "issued_total"
        and row["activity_code"] == ACT_A
        and row["municipality_code"] == M1
    )
    cancelled_a = next(
        row
        for row in medical.payload["entries"]
        if row["kind"] == "cancelled_total"
        and row["activity_code"] == ACT_A
        and row["municipality_code"] == M1
    )
    without = next(
        row
        for row in medical.payload["entries"]
        if row["kind"] == "cancelled_without_bulk"
        and row["activity_code"] == ACT_A
        and row["municipality_code"] == M1
    )
    facts = facts_by_id(medical)
    assert facts[issued_a["fact_id"]].value == 8
    assert facts[cancelled_a["fact_id"]].value == 5
    assert without["bulk_months"] == ["2025-04"]
    assert facts[without["fact_id"]].value == 1
    assert "2025-02" not in without["bulk_months"]
    shared_b = next(
        row
        for row in medical.payload["entries"]
        if row["kind"] == "issued_total"
        and row["activity_code"] == ACT_B
        and row["municipality_code"] == M1
    )
    cancelled_b = next(
        row
        for row in medical.payload["entries"]
        if row["kind"] == "cancelled_total"
        and row["activity_code"] == ACT_B
        and row["municipality_code"] == M1
    )
    assert shared_b["status"] == "NO_DATA"
    assert shared_b["reason_key"] == "no_shared_month"
    assert cancelled_b["status"] == "NO_DATA"
    assert cancelled_b["reason_key"] == "no_shared_month"
    restaurants = card(ChangeStore(tables), {"trade": "restaurants"})
    issued_r = next(
        row
        for row in restaurants.payload["entries"]
        if row["kind"] == "issued_total" and row["municipality_code"] == M1
    )
    cancelled_r = next(
        row
        for row in restaurants.payload["entries"]
        if row["kind"] == "cancelled_total" and row["municipality_code"] == M1
    )
    assert issued_r["status"] == "NO_DATA"
    assert issued_r["reason_key"] == "openings_not_published_for_activity"
    assert issued_r["basis"] == "cancelled_only"
    assert cancelled_r["status"] == "OK"
    assert cancelled_r["basis"] == "cancelled_only"
    assert facts_by_id(restaurants)[cancelled_r["fact_id"]].value == 11
    without_r = [
        row
        for row in restaurants.payload["entries"]
        if row["kind"] == "cancelled_without_bulk" and row["municipality_code"] == M1
    ]
    assert len(without_r) == 1
    assert without_r[0]["status"] == "OK"
    assert without_r[0]["basis"] == "cancelled_only"
    assert without_r[0]["bulk_months"] == ["2025-04"]
    assert without_r[0]["months"] == ["2025-05"]
    assert facts_by_id(restaurants)[without_r[0]["fact_id"]].value == 2
    assert "fact_id" not in issued_r


def test_t6_two_activities_stay_apart_and_months_need_a_municipality() -> None:
    result = card(ChangeStore(t1_tables()), {"trade": "medical_equipment"})
    kinds = [row["kind"] for row in result.payload["entries"]]
    assert "issued_month" not in kinds
    assert "cancelled_month" not in kinds
    activities = {
        row["activity_code"]
        for row in result.payload["entries"]
        if row["kind"] == "issued_total"
    }
    assert activities == {ACT_A, ACT_B}
    facts = facts_by_id(result)
    a = next(
        row
        for row in result.payload["entries"]
        if row["kind"] == "issued_total"
        and row["activity_code"] == ACT_A
        and row["municipality_code"] == M1
    )
    b = next(
        row
        for row in result.payload["entries"]
        if row["kind"] == "issued_total"
        and row["activity_code"] == ACT_B
        and row["municipality_code"] == M1
    )
    assert facts[a["fact_id"]].value == 8
    assert facts[b["fact_id"]].value == 2
    assert all(
        row.get("municipality_code") != "national" for row in result.payload["entries"]
    )
    one = card(
        ChangeStore(t1_tables()),
        {"trade": "medical_equipment", "municipality_code": M1},
    )
    months = [row for row in one.payload["entries"] if row["kind"] == "issued_month"]
    assert months
    assert {row["municipality_code"] for row in one.payload["entries"]} == {M1}


def test_t7_bars_use_each_series_own_scale() -> None:
    issued = [
        issued_row(ACT_A, M1, "2025-03", 3),
        issued_row(ACT_A, M1, "2025-04", 0),
        issued_row(ACT_A, M1, "2025-05", 5),
    ]
    cancelled = [
        cancelled_row(ACT_A, M1, "2025-03", 2),
        cancelled_row(ACT_A, M1, "2025-04", 4),
        cancelled_row(ACT_A, M1, "2025-05", 1),
    ]
    result = card(
        ChangeStore(change_tables(issued, cancelled)),
        {"trade": "medical_equipment", "municipality_code": M1},
    )
    issued_months = [
        row
        for row in result.payload["entries"]
        if row["kind"] == "issued_month"
        and row["activity_code"] == ACT_A
        and row["status"] == "OK"
    ]
    cancelled_months = [
        row
        for row in result.payload["entries"]
        if row["kind"] == "cancelled_month"
        and row["activity_code"] == ACT_A
        and row["status"] == "OK"
    ]
    facts = facts_by_id(result)
    issued_bars = {row["period"]: row["bar"] for row in issued_months}
    cancelled_bars = {row["period"]: row["bar"] for row in cancelled_months}
    assert issued_bars["2025-05"] == 1000
    assert issued_bars["2025-03"] == 600
    assert issued_bars["2025-04"] == 0
    assert cancelled_bars["2025-04"] == 1000
    assert cancelled_bars["2025-03"] == 500
    assert cancelled_bars["2025-05"] == 250
    by_value = sorted(
        zip(
            [facts[row["fact_id"]].value for row in issued_months],
            [row["bar"] for row in issued_months],
            strict=True,
        )
    )
    assert [bar for _, bar in by_value] == sorted(bar for _, bar in by_value)
    noughts = change_tables(
        [issued_row(ACT_A, M1, LAST, 0)],
        [cancelled_row(ACT_A, M1, LAST, 0)],
    )
    zero = card(
        ChangeStore(noughts),
        {"trade": "medical_equipment", "municipality_code": M1},
    )
    zero_month = next(
        row
        for row in zero.payload["entries"]
        if row["kind"] == "issued_month" and row["period"] == LAST
    )
    assert zero_month["bar"] == 0


def test_t8_fact_caveats_chain_prepare_and_cut_one_series() -> None:
    store = ChangeStore(t1_tables())
    result = card(store, {"trade": "medical_equipment"})
    issued = next(
        row
        for row in result.payload["entries"]
        if row["kind"] == "issued_total"
        and row["activity_code"] == ACT_A
        and row["municipality_code"] == M1
    )
    cancelled = next(
        row
        for row in result.payload["entries"]
        if row["kind"] == "cancelled_total"
        and row["activity_code"] == ACT_A
        and row["municipality_code"] == M1
    )
    facts = facts_by_id(result)
    issued_fact = facts[issued["fact_id"]]
    cancelled_fact = facts[cancelled["fact_id"]]
    assert issued_fact.provenance == "public"
    assert issued_fact.geography == {
        "kind": "public",
        "public_code": "municipality:" + M1,
    }
    assert "calculated" in issued_fact.caveat_keys
    assert "licence_activity_not_firm" in issued_fact.caveat_keys
    assert "openings_incomplete" in issued_fact.caveat_keys
    assert "openings_incomplete" not in cancelled_fact.caveat_keys
    assert "licence_activity_not_firm" in cancelled_fact.caveat_keys
    lines = [
        row
        for row in store.tables["fact_lineage"]
        if row["lineage_id"] == issued_fact.lineage_ref
    ]
    sources = [
        row
        for row in store.tables["source_registry"]
        if row["source_id"] in {line["source_id"] for line in lines}
    ]
    assert validate_chain(issued_fact.lineage_ref, lines, sources) is None
    assert {row["table_name"] for row in lines} == {"pub_licence_issued"}
    cancel_lines = [
        row
        for row in store.tables["fact_lineage"]
        if row["lineage_id"] == cancelled_fact.lineage_ref
    ]
    assert {row["table_name"] for row in cancel_lines} == {"pub_licence_cancelled"}
    mount = mount_for(store)
    mount.prepare_card(result)()
    chain = mount.project(issued_fact, Binding(metricKey="issued_total", qualifiers={}))
    assert chain["lineage"]["sourceIds"]
    cut = ChangeStore(t1_tables())
    cut.tables["source_registry"] = [
        row for row in cut.tables["source_registry"] if row["source_id"] != SOURCE_ISS
    ]
    withheld = card(cut, {"trade": "medical_equipment"})
    issued_cut = next(
        row
        for row in withheld.payload["entries"]
        if row["kind"] == "issued_total"
        and row["activity_code"] == ACT_A
        and row["municipality_code"] == M1
    )
    cancelled_kept = next(
        row
        for row in withheld.payload["entries"]
        if row["kind"] == "cancelled_total"
        and row["activity_code"] == ACT_A
        and row["municipality_code"] == M1
    )
    assert issued_cut["status"] == "NO_DATA"
    assert issued_cut["reason_key"] == "chain_refused"
    assert cancelled_kept["status"] == "OK"


def test_t9_missing_tables_and_missing_lineage() -> None:
    for table in ("pub_licence_issued", "pub_licence_cancelled"):
        store = ChangeStore(t1_tables())
        store.tables["release_manifest"] = [
            row
            for row in store.tables["release_manifest"]
            if row["table_name"] != table
        ]
        gone = card(store, {"trade": "medical_equipment"})
        assert gone.status == "NO_DATA"
        assert gone.payload["entries"][0]["reason_key"] == "missing_input"
    bare_active = ChangeStore(t1_tables())
    bare_active.tables["release_manifest"] = [
        row
        for row in bare_active.tables["release_manifest"]
        if row["table_name"] != "pub_licence_active"
    ]
    named = card(bare_active, {"trade": "medical_equipment"})
    issued = next(
        row
        for row in named.payload["entries"]
        if row["kind"] == "issued_total" and row["activity_code"] == ACT_A
    )
    assert issued["name_ar"] == ""
    bare = ChangeStore(t1_tables())
    bare.tables["fact_lineage"] = [
        row
        for row in bare.tables["fact_lineage"]
        if row["table_name"] != "pub_licence_issued"
    ]
    with pytest.raises(ValueError, match="missing_input"):
        card(bare, {"trade": "medical_equipment"})


def test_t10_refusals_do_not_repeat_the_sent_value(
    caplog: pytest.LogCaptureFixture,
) -> None:
    store = ChangeStore(t1_tables())
    cases = [
        {"trade": "spaceships"},
        {"trade": "cafes", "extra": "SECRET-VALUE"},
        {"trade": 12},
        {"trade": "cafes", "municipality_code": "SYN-absent"},
        {"trade": "cafes", "municipality_code": 3},
    ]
    caplog.set_level(logging.DEBUG)
    for args in cases:
        assert "licence_changes" in CARD_MODELS
        with pytest.raises((ValidationError, ValueError)) as caught:
            try:
                parsed = CARD_MODELS["licence_changes"].model_validate(args)
            except ValidationError:
                raise ValueError("INVALID_ARGUMENT") from None
            run_card(
                store,
                "licence_changes",
                parsed.model_dump(exclude_none=True),
                context(),
            )
        text = str(caught.value) + caplog.text
        for value in args.values():
            if isinstance(value, str) and value not in {"cafes"}:
                assert value not in text


def test_t11_both_stores_and_closed_lists() -> None:
    left = ChangeStore(t1_tables(), engine="embedded")
    right = ChangeStore(t1_tables(), engine="postgres")
    args = {"trade": "medical_equipment"}
    assert "licence_changes" in CARD_MODELS

    def answer(store: ChangeStore) -> tuple:
        result = card(store, args)
        facts = tuple(
            (fact.fact_id, str(fact.value), fact.unit, fact.period)
            for fact in result.facts
        )
        return result.status, result.payload, facts

    assert answer(left) == answer(right)
    assert "licence_changes" in tool_keys()
    owned = {item.key: item.queries for item in public_card_descriptors(context())}
    assert "licence_changes" in owned
    assert "market_reads_licence_issued" in owned["licence_changes"]
    assert "market_reads_licence_cancelled" in owned["licence_changes"]


@pytest.mark.parametrize("tool", ["licence_changes", "licence_table"])
def test_an_unknown_municipality_is_a_refusal_and_no_server_error(tool: str) -> None:
    store = ChangeStore(t1_tables())
    args = {"trade": "cafes", "municipality_code": "SYN-absent"}
    with pytest.raises(ValueError) as caught:
        run_card(store, tool, args, context())
    answer = error_response(caught.value)
    assert answer.status_code == 422
    assert b"SYN-absent" not in bytes(answer.body)
