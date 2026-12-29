"""Both invented stores answer the three country-question cards alike."""

from product.tests.market_reads_support import InventedStore, base_tables, context

from eii_product.tools.public_context_tools import CARD_MODELS, run_card
from eii_product.tools.registry import public_card_descriptors, tool_keys


def _answer(store: InventedStore, tool: str, args: dict) -> tuple:
    parsed = CARD_MODELS[tool].model_validate(args).model_dump(exclude_none=True)
    result = run_card(store, tool, parsed, context())
    facts = tuple(
        (fact.fact_id, str(fact.value), fact.unit, fact.period) for fact in result.facts
    )
    return result.status, result.payload, facts


def test_two_invented_stores_agree_on_each_card() -> None:
    left = InventedStore(base_tables(), engine="embedded")
    right = InventedStore(base_tables(), engine="postgres")
    cases = (
        ("imports_sheet", {"goods": "medical_equipment"}),
        ("licence_table", {"trade": "medical_equipment"}),
        ("hotel_sheet", {"indicator": "occupancy"}),
        ("licence_changes", {"trade": "medical_equipment"}),
    )
    for tool, args in cases:
        assert tool in CARD_MODELS
        assert _answer(left, tool, args) == _answer(right, tool, args)


def test_closed_reads_and_descriptors_name_the_new_queries() -> None:
    assert {"imports_sheet", "licence_table", "hotel_sheet", "licence_changes"} <= set(
        tool_keys()
    )
    owned = {item.key: item.queries for item in public_card_descriptors(context())}
    assert set(owned) >= {
        "imports_sheet",
        "licence_table",
        "hotel_sheet",
        "licence_changes",
    }
    assert "public_lineage_for_table" in owned["imports_sheet"]
    assert "market_reads_hotel_facilities" in owned["hotel_sheet"]


def test_the_stored_query_reads_the_asked_headings_alone(tmp_path) -> None:
    """The customs table is large: a card reads its own goods and no other row."""
    import duckdb

    from eii_product.store.embedded import EmbeddedStore
    from eii_product.store.registry import PACKAGED

    path = tmp_path / "release.duckdb"
    with duckdb.connect(str(path)) as made:
        made.execute(
            "CREATE TABLE pub_customs_import (tariff_code VARCHAR, origin_iso3 "
            "VARCHAR, period VARCHAR, value_qar DECIMAL(18, 2), source_id VARCHAR)"
        )
        made.executemany(
            "INSERT INTO pub_customs_import VALUES (?, 'USA', '2024-01', 1, 'src')",
            [["9018-01"], ["9022-90"], ["9017-01"], ["1901-80"], ["9018"], ["9023"]],
        )
    store = EmbeddedStore(path, "a" * 64, PACKAGED)
    try:
        read = store.fetch(
            PACKAGED.lookup("market_reads_customs"),
            {"first": "9018", "beyond": "9023"},
        )
    finally:
        store.close()
    assert [row[0] for row in read.rows] == ["9018", "9018-01", "9022-90"]
