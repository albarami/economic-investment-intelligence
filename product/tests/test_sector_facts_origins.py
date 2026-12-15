"""MTH-01 fixed tested Public reads, exact fields rather than derived values."""

import ast
import re
from decimal import Decimal
from types import SimpleNamespace

import pytest
from product.tests.sector_fixture import (
    IDENTITY,
    churn_rows,
    fixed_rows,
    licence_rows,
    norm_rows,
    pay_rows,
    release_store,
    repository_path,
    utility_rows,
    with_lineage,
)

from eii_core.calc.facts import CalculationFact
from eii_core.facts import fact_id
from eii_product.tools.sector_facts import TOPICS, sector_facts

# Document 03 states this sentence beside sector_facts_lineage and
# sector_facts_sources. The names in it are the fixed reads _fixed may use.
_FIXED_READ_SENTENCE = re.compile(
    r"The fixed reads (?P<body>.*?) return stored published values unchanged under MTH-01\.",
    re.DOTALL,
)


@pytest.mark.parametrize(
    "topic,expected",
    [
        (
            "employer_scale",
            {
                ("2022", "Employees"): 37,
                ("2022", "Size class"): "s01_09",
                ("2015", "Establishments"): 53,
            },
        ),
        (
            "market_context",
            {
                ("2025", "Purchases"): Decimal("17.35"),
                ("2025", "Sales"): Decimal("41.73"),
            },
        ),
        (
            "visitor_markets",
            {
                ("2025", "Facilities"): 71,
                ("2025", "Arrivals"): 89,
                ("2025", "Guests"): 97,
            },
        ),
    ],
)
def test_every_fixed_number_comes_from_a_fixed_tested_read(topic, expected):
    with release_store(with_lineage(fixed_rows())) as store:
        result = sector_facts(
            store,
            dict(
                activity="SYN-restaurant",
                topic=topic,
                geography="municipality:SYN-local",
            ),
        )
    assert {(f.period, f.label_en): f.value for f in result["facts"]} == expected
    assert all("calculated" not in f.caveat_keys for f in result["facts"])
    for fact in result["facts"]:
        if fact.label_en in {"Facilities", "Establishments"}:
            assert fact.geography == {
                "kind": "public",
                "public_code": "municipality:SYN-local",
            }
        else:
            assert fact.geography == {"kind": "national"}
        if fact.period == "2015":
            assert "dated_census" in fact.caveat_keys


def _listed_fixed_reads(document: str) -> set[str]:
    match = _FIXED_READ_SENTENCE.search(document)
    if match is None:
        return set()
    return set(re.findall(r"`(sector_facts_[a-z0-9_]+)`", match.group("body")))


def _names_fixed_reads(source: str) -> set[str]:
    """SQL names _fixed reads: its call-site names, and any literal _read inside it."""
    tree = ast.parse(source)
    names: set[str] = set()
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call) or len(node.args) < 2:
            continue
        func = node.func
        argument = node.args[1]
        if not isinstance(func, ast.Name) or not isinstance(argument, ast.Constant):
            continue
        if func.id != "_fixed" or not isinstance(argument.value, str):
            continue
        names.add("sector_facts_" + argument.value)
    for node in tree.body:
        if not isinstance(node, ast.FunctionDef) or node.name != "_fixed":
            continue
        for sub in ast.walk(node):
            if not isinstance(sub, ast.Call) or len(sub.args) < 2:
                continue
            func = sub.func
            argument = sub.args[1]
            if not isinstance(func, ast.Name) or func.id != "_read":
                continue
            if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
                names.add("sector_facts_" + argument.value)
    return names


def _byte_match(left: object, right: object) -> bool:
    if type(left) is not type(right):
        return False
    if isinstance(left, Decimal) and isinstance(right, Decimal):
        return left.as_tuple() == right.as_tuple()
    return left == right


def _is_numeric(value: object) -> bool:
    return type(value) in (int, Decimal, float)


def _collect_calc_values(value: object, found: list[object]) -> None:
    if isinstance(value, CalculationFact):
        found.append(value.value)
    elif isinstance(value, dict):
        for item in value.values():
            _collect_calc_values(item, found)
    elif isinstance(value, tuple):
        for item in value:
            _collect_calc_values(item, found)


def _change_stored_values_in_place(batches: list[list[dict[str, object]]]) -> None:
    """Replace each stored measure after the read. A snapshot keeps the original."""
    for rows in batches:
        for row in rows:
            for field in ("value", "facility_count"):
                if field in row and _is_numeric(row[field]):
                    row[field] = None


# The fixed-read queries document 03 lists, and the lineage _fixed builds for each.
_FIXED_LINEAGE = {
    "sector_facts_employer_scale": "lin_pub_establishment_size",
    "sector_facts_census": "lin_pub_census_2015_municipality",
    "sector_facts_market_context": "lin_pub_trade_wr",
    "sector_facts_hotels": "lin_pub_hotels_municipality",
    "sector_facts_visitors": "lin_pub_visitor_markets",
}
_REQUEST_GEOGRAPHY = frozenset({"sector_facts_census", "sector_facts_hotels"})
_QUALIFIER_FIELDS = (
    "table_code",
    "indicator",
    "size_class",
    "nationality_group",
    "breakdown_key",
    "facility_type",
    "trade_type",
)


def _fixed_geography(query: str, request_geography: str) -> dict[str, str]:
    if query in _REQUEST_GEOGRAPHY:
        return {"kind": "public", "public_code": request_geography}
    return {"kind": "national"}


def _row_publications(row: dict[str, object]) -> list[tuple[str, object]]:
    """Metric and stored value pairs _fixed can publish from one row."""
    found: list[tuple[str, object]] = []
    if "size_class" in row:
        found.append(("size_class", row["size_class"]))
    metric = row.get("indicator", "facilities")
    if not isinstance(metric, str):
        return found
    found.append((metric, row.get("value", row.get("facility_count"))))
    return found


def _stored_origin(
    fact: object,
    reads: list[tuple[str, list[dict[str, object]]]],
    listed: set[str],
    *,
    activity: str,
    request_geography: str,
) -> bool:
    """True only when one listed row matches metric, period, geography, qualifiers, lineage and value."""
    for query, rows in reads:
        if query not in listed or query not in _FIXED_LINEAGE:
            continue
        if fact.lineage_ref != _FIXED_LINEAGE[query]:
            continue
        geography = _fixed_geography(query, request_geography)
        if fact.geography != geography:
            continue
        for row in rows:
            if row.get("period") != fact.period:
                continue
            qualifiers: dict[str, str] = {}
            qualifiers_ok = True
            for key in _QUALIFIER_FIELDS:
                if key not in row:
                    continue
                value = row[key]
                if type(value) is not str:
                    qualifiers_ok = False
                    break
                qualifiers[key] = value
            if not qualifiers_ok:
                continue
            qualifiers["activity"] = activity
            for metric, stored in _row_publications(row):
                if stored is None or not _byte_match(fact.value, stored):
                    continue
                expected = fact_id(
                    release_id=fact.release_id,
                    metric_key=metric,
                    geography=geography,
                    period=fact.period,
                    qualifiers=qualifiers,
                )
                if fact.fact_id == expected:
                    return True
    return False


def test_fixed_reads_are_the_document_03_list():
    """The names _fixed reads are exactly the fixed reads document 03 lists."""
    source = repository_path(
        "product/src/eii_product/tools/sector_facts.py", __file__
    ).read_text()
    document = repository_path("docs/03_DATA_CONTRACTS.md", __file__).read_text()
    match = _FIXED_READ_SENTENCE.search(document)
    assert match is not None
    listed = set(re.findall(r"`(sector_facts_[a-z0-9_]+)`", match.group("body")))
    assert _names_fixed_reads(source) == listed


def test_every_returned_number_has_a_proved_origin(monkeypatch):
    """Each numeric fact is a calc output from this request, or a listed stored value."""
    import eii_core.calc as calc
    import eii_product.tools.sector_facts as tool

    document = repository_path("docs/03_DATA_CONTRACTS.md", __file__).read_text()
    listed = _listed_fixed_reads(document)
    cases = {
        "licences": (licence_rows, "municipality:SYN-local", "SYN-restaurant", None),
        "churn": (churn_rows, "municipality:SYN-local", "SYN-restaurant", None),
        "zone_momentum": (utility_rows, "national", "SYN-a", None),
        "pay_decomposition": (pay_rows, "national", "SYN-restaurant", None),
        "employer_scale": (
            fixed_rows,
            "municipality:SYN-local",
            "SYN-restaurant",
            None,
        ),
        "market_context": (
            fixed_rows,
            "municipality:SYN-local",
            "SYN-restaurant",
            None,
        ),
        "visitor_markets": (
            fixed_rows,
            "municipality:SYN-local",
            "SYN-restaurant",
            None,
        ),
        "unit_economics": (norm_rows, "national", "SYN-restaurant", None),
        "trade": (
            licence_rows,
            "national",
            "SYN-a",
            {"flow": "SYN-M", "product_scope": "TOTAL"},
        ),
    }
    assert set(cases) == set(TOPICS)
    outputs: list[object] = []

    def wrap(original):
        def spy(*args, **kwargs):
            result = original(*args, **kwargs)
            _collect_calc_values(result, outputs)
            return result

        return spy

    for name in (
        "licence_density",
        "location_quotient",
        "decomposition",
        "zone_momentum",
        "licence_churn",
        "sector_norms",
    ):
        monkeypatch.setattr(calc, name, wrap(getattr(calc, name)))
    reads: list[tuple[str, list[dict[str, object]]]] = []
    returned: list[list[dict[str, object]]] = []
    original_read = tool._read

    def spy_read(store, name, **params):
        rows = original_read(store, name, **params)
        returned.append(rows)
        reads.append(("sector_facts_" + name, [dict(row) for row in rows]))
        return rows

    monkeypatch.setattr(tool, "_read", spy_read)
    unproved: list[str] = []
    for topic, (rows, geography, activity, trade) in cases.items():
        outputs.clear()
        reads.clear()
        returned.clear()
        payload = dict(activity=activity, topic=topic, geography=geography)
        if trade is not None:
            payload["trade"] = trade
        with release_store(with_lineage(rows())) as store:
            result = sector_facts(store, payload)
        _change_stored_values_in_place(returned)
        numeric = [fact for fact in result["facts"] if _is_numeric(fact.value)]
        if topic != "trade":
            assert numeric, topic
        for fact in numeric:
            if any(_byte_match(fact.value, item) for item in outputs):
                continue
            if _stored_origin(
                fact,
                reads,
                listed,
                activity=activity,
                request_geography=geography,
            ):
                continue
            unproved.append(f"{topic}:{fact.label_en}")
    assert unproved == []


def test_national_density_names_the_resident_and_licence_sources(monkeypatch):
    """The national density fact names both inputs, as the local density fact does."""
    from product.tests.test_sector_facts_rows import run

    import eii_core.calc as calc

    seen: list[CalculationFact] = []
    real = calc.licence_density

    def spy(licences, population):
        fact = real(licences, population)
        seen.append(fact)
        return fact

    monkeypatch.setattr(calc, "licence_density", spy)
    result = run("licences", licence_rows())
    national = [fact for fact in seen if fact.geography == "national"]
    assert len(national) == 1
    assert {source.table for source in national[0].sources} == {
        "pub_licence_active",
        "pub_population_municipality",
    }
    assert national[0].value == Decimal(15)
    assert any(
        fact.label_en == "Licence density" and fact.geography == {"kind": "national"}
        for fact in result["facts"]
    )


def test_stored_origin_rejects_a_value_taken_from_another_metric():
    """The sales row's value does not prove the purchases fact."""
    stored = fixed_rows()["pub_trade_wr"]
    purchases = next(row for row in stored if row["indicator"] == "purchases")
    sales = next(row for row in stored if row["indicator"] == "sales")
    geography = {"kind": "national"}
    qualifiers = {
        "indicator": purchases["indicator"],
        "trade_type": purchases["trade_type"],
        "activity": "SYN-restaurant",
    }
    identity = fact_id(
        release_id=IDENTITY,
        metric_key=purchases["indicator"],
        geography=geography,
        period=purchases["period"],
        qualifiers=qualifiers,
    )
    listed = _listed_fixed_reads(
        repository_path("docs/03_DATA_CONTRACTS.md", __file__).read_text()
    )
    reads = [("sector_facts_market_context", [dict(purchases), dict(sales)])]
    common = dict(
        period=purchases["period"],
        geography=geography,
        lineage_ref="lin_pub_trade_wr",
        release_id=IDENTITY,
        fact_id=identity,
    )
    proved = SimpleNamespace(value=purchases["value"], **common)
    taken = SimpleNamespace(value=sales["value"], **common)
    origin = dict(
        activity="SYN-restaurant",
        request_geography="municipality:SYN-local",
    )
    assert _stored_origin(proved, reads, listed, **origin) is True
    assert _stored_origin(taken, reads, listed, **origin) is False
