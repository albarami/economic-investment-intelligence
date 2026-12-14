"""Invented reader-to-wire source year; retrieval time is a separate field."""

from product.tests.test_public_context import AREA, context, pop_rows, square

from eii_product.tools.public_context import read_population_age_sex


def test_population_source_year_reaches_card_unchanged():
    kwargs = context("pub_pop_agesex_grid")
    result = read_population_age_sex(
        pop_rows(),
        area=square(0, 0, 1, 1),
        area_id=AREA,
        period="2025",
        sex="female",
        age_band="20",
        **kwargs,
    )
    wire = result.wire()
    assert wire["fact"]["period"] == "2025"
    assert kwargs["source"].retrieved == "2026-01-02"
    assert wire["fact"]["lineage_ref"] == kwargs["source"].lineage_ref
    assert kwargs["lineage_rows"][0]["source_id"] == "fixture"
    assert wire["fact"]["provenance"] == "public"
    assert wire["fact"]["evidence_status"] == "observed"
