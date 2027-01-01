"""Pin the distinct Fact unit vocabularies under decisions 0195 and 0200."""

import ast
import json
from pathlib import Path
from typing import Any
from unittest import TestCase

ROOT = Path(__file__).resolve().parents[2]
PRODUCT = "product/src/eii_product"
TRADE = {
    "thousand USD": "usd_thousand",
    "metric tons": "metric_tons",
    "km": "kilometres",
    "current thousands US$": "usd_current_thousand",
    "kg": "kilograms",
}
CORE = set(
    """announced_jobs calendar_date calendar_month calendar_year count decimal_degree
    metres percent published_text qar qar_per_ft2 qar_per_m2 qar_per_month qar_million qar_thousand
    radiance_nw_cm2_sr ratio relative_index size_band square_metre usd_current
    usd_million""".split()
) | set(TRADE.values())
DOCUMENT = CORE | set(
    """covers_per_day direction index kwh minutes people_per_km2 qar_per_kg
    rank riders tonnage volume_band wage_band years""".split()
)
WEB = DOCUMENT - set(
    """calendar_date calendar_month calendar_year direction published_text size_band
    volume_band wage_band""".split()
)
LABELS = set(
    """announced_jobs building_permits buildings count deals decimal_degree employees
    employeesPerSite establishments firms index kilometres metres minutes paidWorkers
    patientVisits percent qar qar_per_ft2 qar_per_m2 qar_per_month radiance_nw_cm2_sr
    ratio residents square_metre usd_million users visitors""".split()
)


def _literal(path: str, name: str) -> Any:
    """Read a module-level literal without importing the product or executing it."""
    for node in ast.parse((ROOT / path).read_text(encoding="utf-8")).body:
        value: ast.expr | None
        if isinstance(node, ast.Assign):
            target, value = node.targets[0], node.value
        elif isinstance(node, ast.AnnAssign):
            target, value = node.target, node.value
        else:
            continue
        if isinstance(target, ast.Name) and target.id == name:
            assert value is not None
            if isinstance(value, ast.Call):
                assert isinstance(value.func, ast.Name) and value.func.id == "frozenset"
                value = value.args[0]
            return ast.literal_eval(value)
    raise AssertionError(f"{name} missing in {path}")


def test_unit_lists_match_reviewed_pins() -> None:
    assert _literal("core/src/eii_core/facts.py", "UNITS") == CORE
    contract = (ROOT / "docs/03_DATA_CONTRACTS.md").read_text(encoding="utf-8")
    section = contract.split("## 9. The fact object", 1)[1]
    schema = json.loads(section.split("```json", 1)[1].split("```", 1)[0])
    assert set(schema["properties"]["unit"]["enum"]) == DOCUMENT
    numeric = next(
        rule["if"]["properties"]["unit"]["enum"]
        for rule in schema["allOf"]
        if rule["then"]["properties"].get("value") == {"type": ["number", "null"]}
    )
    assert set(numeric) == WEB - {"count", "rank", "square_metre"}

    source = (ROOT / "web/src/facts/formatters.ts").read_text(encoding="utf-8")
    units = source.split("const NUMERIC_UNITS = new Set(", 1)[1].split(");", 1)[0]
    assert set(ast.literal_eval(units)) == WEB
    for language in ("en", "ar"):
        path = ROOT / f"web/src/i18n/{language}.json"
        catalogue = json.loads(path.read_text(encoding="utf-8"))
        for group in ("strings", "review") if language == "ar" else ("strings",):
            entries = catalogue[group]
            labels = {k[5:]: v for k, v in entries.items() if k.startswith("unit.")}
            assert set(labels) == LABELS, (language, group)

    assert _literal(f"{PRODUCT}/assistant/catalogue/schema.py", "FACT_UNITS") == (
        DOCUMENT - {"announced_jobs", "decimal_degree", "square_metre"}
    )
    assert _literal(f"{PRODUCT}/tools/fact_builder.py", "STORED_UNITS") == {
        "persons": "count",
        "establishments": "count",
        "count": "count",
        "percent": "percent",
        "ratio": "ratio",
        "QAR": "qar",
        "QAR_thousand": "qar_thousand",
        "qar": "qar",
        "qar_thousand": "qar_thousand",
        **TRADE,
    }
    sector = f"{PRODUCT}/tools/sector_facts.py"
    assert _literal(sector, "TRADE_UNITS") == {}
    public = _literal(sector, "PUBLIC_TRADE_UNITS")
    assert sorted(public.values()) == [
        "kilometres",
        "metric_tons",
        "usd_current",
        "usd_current",
        "usd_current",
        "usd_current",
        "usd_current_thousand",
        "usd_current_thousand",
        "usd_thousand",
    ]


def test_atlas_unit_requires_more_than_stored_text() -> None:
    stored = _literal(f"{PRODUCT}/tools/fact_builder.py", "STORED_UNITS")
    assert "current USD" not in stored
    assert "usd_current" not in stored.values()


class GuidePriceParity(TestCase):
    def test_guide_prices_keep_both_distinct_metric_slots(self) -> None:
        keys = _literal("core/src/eii_core/facts.py", "METRIC_KEYS")
        self.assertEqual(
            {key for key in keys if key.startswith("guide_price_")},
            {
                "guide_price_class",
                "guide_price_published",
                "guide_price_low",
                "guide_price_high",
                "guide_price_low_published",
                "guide_price_high_published",
            },
        )
        answer = json.loads(
            (ROOT / "web/tests/fixtures/land-price-layer.json").read_text()
        )
        units = {fact["fact_id"]: fact["unit"] for fact in answer["facts"]}
        for feature in answer["payload"]["layers"][0]["features"]:
            self.assertEqual(feature["metric_key"], "guide_price_class")
            self.assertEqual(units[feature["fact_id"]], "qar_per_m2")
            self.assertEqual(units[feature["published_price_fact_id"]], "qar_per_ft2")
