"""Invented stores, fixed reads and closed ownership of the residents card."""

from product.tests.market_reads_support import M1, context
from product.tests.residents_reads_support import ResidentsStore, answer

from eii_product.store.registry import PACKAGED
from eii_product.tools.public_context_tools import CARD_MODELS
from eii_product.tools.registry import public_card_descriptors, tool_keys


def test_t9_both_invented_stores_and_owned_reads():
    assert "residents_sheet" in CARD_MODELS
    left = ResidentsStore(engine="embedded")
    right = ResidentsStore(engine="postgres")
    for args in ({}, {"municipality_code": M1}):
        assert answer(left, **args) == answer(right, **args)
    assert "residents_sheet" in tool_keys()
    owned = {d.key: d for d in public_card_descriptors(context())}
    assert set(owned["residents_sheet"].queries) == {
        "public_release_manifest",
        "market_reads_municipalities",
        "sector_facts_residents_all",
        "residents_reads_age",
        "residents_reads_age_sex",
        "public_lineage_for_table",
        "sector_facts_sources",
    }
    from eii_product.tools.residents_reads import residents_parity_cases

    assert [dict(c.inputs) for c in residents_parity_cases(M1)] == [
        {},
        {"municipality_code": M1},
    ]


def test_t6_t9_packaged_age_queries_keep_residents_only(tmp_path):
    assert "residents_sheet" in CARD_MODELS
    import duckdb

    from eii_product.store.embedded import EmbeddedStore

    path = tmp_path / "invented.duckdb"
    with duckdb.connect(str(path)) as made:
        for table, sex in (
            ("pub_population_age", ""),
            ("pub_population_age_sex", ", sex VARCHAR"),
        ):
            made.execute(
                "CREATE TABLE "
                + table
                + " (municipality_code VARCHAR, period VARCHAR, age_group VARCHAR, indicator VARCHAR, value DECIMAL(18,4), unit VARCHAR"
                + sex
                + ", source_id VARCHAR"
                + ")"
            )
            for indicator in ("residents", "employed"):
                made.execute(
                    "INSERT INTO "
                    + table
                    + " VALUES ('SYN-m1', '2024', '0', ?, 7, 'persons'"
                    + (", 'female'" if sex else "")
                    + ", 'SYN-age-file'"
                    + ")",
                    [indicator],
                )
    store = EmbeddedStore(path, "a" * 64, PACKAGED)
    try:
        for name in ("residents_reads_age", "residents_reads_age_sex"):
            spec = PACKAGED.lookup(name)
            result = store.fetch(spec, {})
            assert len(result.rows) == 1
            assert result.rows[0][result.columns.index("indicator")] == "residents"
            assert "source_id" in result.columns
            assert result.rows[0][result.columns.index("source_id")] == "SYN-age-file"
    finally:
        store.close()
