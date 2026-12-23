"""S3-T06 part A: the Comtrade reporter-row binding on a fixture-only inventory.

Every row is invented. The inventory under ``fixtures/comtrade_inventory`` is a
fixture, not the production contract: its decimal(20,4) bound and the unit map
below are invented, and the production read stays gated on S2-T23 box 1.
"""

import re
from datetime import date
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from product.tests.sector_fixture import IDENTITY

from eii_core.facts import QUALIFIER_KEYS, fact_id, validate_chain
from eii_product.store.normalise import normalise
from eii_product.store.protocol import StoreRefusal
from eii_product.store.registry import PACKAGED, checked_result, load_inventory
from eii_product.tools import sector_facts as sf

FIXTURE = load_inventory(Path(__file__).parent / "fixtures" / "comtrade_inventory")
# Fixture only: an invented measure in an invented QAR unit, mapped to qar.
FIXTURE_UNITS = {("SYN-value", "SYN-qar"): "qar"}
TABLE = "pub_comtrade_trade"
REQUEST = dict(flow="SYN-M", product_scope="TOTAL")


def row(**change):
    base = dict(
        source_id="SYN-comtrade",
        series_role="reporter",
        reporter_code="QAT",
        partner_code="SYN-world",
        partner2_code="",
        frequency="annual",
        period="2024",
        flow_code="SYN-M",
        classification="SYN-HS",
        classification_revision="SYN-rev",
        product_code="TOTAL",
        aggregation_level=0,
        customs_code="SYN-customs",
        transport_mode_code="SYN-mode",
        valuation_basis="SYN-basis",
        measure="SYN-value",
        unit="SYN-qar",
        value=Decimal("1000.5000"),
    )
    base.update(change)
    return base


def lineage(**change):
    line = dict(
        lineage_id="lin_" + TABLE,
        table_name=TABLE,
        source_id="SYN-comtrade",
        input_class="public",
        transform="eii_product.tools.sector_facts.comtrade_reporter@v1",
    )
    line.update(change)
    return line


def source(**change):
    item = dict(
        source_id="SYN-comtrade",
        kind="public",
        publisher="SYN-publisher",
        title="SYN-comtrade",
        url="https://example.invalid/SYN-comtrade",
        licence="SYN-provider-terms",
        retrieved_on=date(2025, 1, 1),
        sha256=sha256(b"SYN-comtrade").hexdigest(),
    )
    item.update(change)
    return item


class SpyStore:
    """Serves invented rows by query name; checks them against the header."""

    engine = "embedded"
    release_id = IDENTITY

    def __init__(self, rows=(), lines=None, sources=None):
        self.data = {
            "sector_facts_comtrade": list(rows),
            "sector_facts_lineage": [lineage()] if lines is None else lines,
            "sector_facts_sources": [source()] if sources is None else sources,
        }
        self.reads = []

    def fetch(self, query, params):
        self.reads.append((query.name, dict(params)))
        spec = FIXTURE.get(query.name) or PACKAGED.get(query.name)
        names = tuple(r.name for r in spec.returns)
        rows = [tuple(r.get(n) for n in names) for r in self.data[query.name]]
        return checked_result(spec, names, rows)


def run(store, request=REQUEST, units=FIXTURE_UNITS, inventory=FIXTURE):
    inputs = sf.Inputs(
        activity="SYN-a", topic="trade", geography="national", trade=request
    )
    ctx = sf.Context(store, inputs)
    sf.trade_reporter(ctx, inventory, units)
    return ctx


def facts_of(ctx):
    return list(ctx.facts.values())


def test_reporter_cell_returns_its_stored_decimal_exactly():
    ctx = run(SpyStore([row()]))
    (fact,) = facts_of(ctx)
    # The value is the store's normalised Decimal, passed through unchanged.
    assert type(fact.value) is Decimal and str(fact.value) == "1000.500000"
    assert fact.value == normalise(row()["value"])
    assert fact.unit == "qar" and fact.period == "2024"
    assert fact.geography == {"kind": "national"}
    assert fact.label_en and fact.lineage_ref == "lin_" + TABLE
    assert ctx.blocks == [
        dict(block="trade_reporter", status="OK", fact_ids=[fact.fact_id])
    ]


def test_request_parameters_are_bound_verbatim():
    store = SpyStore([row(partner_code="SYN-p")])
    run(store, dict(flow="SYN-M", product_scope="TOTAL", partner="SYN-p"))
    assert store.reads[0] == (
        "sector_facts_comtrade",
        dict(flow="SYN-M", product_code="TOTAL", partner="SYN-p"),
    )
    store = SpyStore([row()])
    run(store)
    assert store.reads[0][1] == dict(flow="SYN-M", product_code="TOTAL", partner="")


def test_gated_production_read_returns_no_data_and_reads_nothing():
    store = SpyStore([row()])
    ctx = run(store, inventory=PACKAGED, units=sf.TRADE_UNITS)
    assert store.reads == [] and ctx.facts == {}
    assert ctx.blocks == [dict(block="trade_reporter", status="NO_DATA", fact_ids=[])]
    assert sf.TRADE_UNITS == {}
    assert PACKAGED.get(sf.COMTRADE_QUERY) is None


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (dict(series_role="mirror"), "trade_series_role"),
        (dict(reporter_code="SYN-other"), "trade_reporter_invalid"),
        (dict(source_id="SYN-elsewhere"), "source_missing"),
        (dict(value=None), "trade_coverage_gap"),
        (dict(unit="SYN-usd"), "trade_unit_unmapped"),
        (dict(measure="SYN-quantity"), "trade_unit_unmapped"),
        (dict(aggregation_level="0"), "trade_qualifier_invalid"),
        (dict(customs_code=7), "trade_qualifier_invalid"),
    ],
)
def test_row_refusals_name_their_reason_and_emit_no_fact(change, reason):
    planted = row(**change)
    assert sf.comtrade_refusal(planted, {"SYN-comtrade"}, FIXTURE_UNITS) == reason
    assert sf.comtrade_refusal(row(), {"SYN-comtrade"}, FIXTURE_UNITS) is None
    ctx = run(SpyStore([]))
    assert sf.comtrade_fact(ctx, planted, FIXTURE_UNITS) is None
    assert sf.comtrade_fact(ctx, row(), FIXTURE_UNITS) is not None


@pytest.mark.parametrize(
    "value", [1000.5, True, "1000.5"], ids=["float", "bool", "text"]
)
def test_non_decimal_value_is_refused(value):
    planted = dict(row(), value=value)
    assert sf.comtrade_refusal(planted, {"SYN-comtrade"}, FIXTURE_UNITS) == (
        "number_required"
    )


def test_null_value_gives_coverage_gap_never_zero():
    ctx = run(SpyStore([row(value=None)]))
    assert ctx.facts == {}
    assert ctx.blocks == [
        dict(
            block="trade_reporter",
            status="NO_DATA",
            fact_ids=[],
            reason_key="trade_coverage_gap",
        )
    ]


def test_absent_cell_gives_coverage_gap_and_no_sum_of_chapters():
    store = SpyStore([])
    ctx = run(store)
    assert ctx.facts == {}
    assert ctx.blocks[0]["reason_key"] == "trade_coverage_gap"
    # A chapter row returned for a total request is outside the request.
    with pytest.raises(ValueError, match=r"^trade_row_outside_request$"):
        run(SpyStore([row(product_code="01", aggregation_level=2)]))


@pytest.mark.parametrize(
    "change",
    [dict(flow_code="SYN-X"), dict(product_code="02"), dict(partner_code="SYN-q")],
)
def test_row_outside_request_is_refused(change):
    request = dict(flow="SYN-M", product_scope="TOTAL", partner="SYN-world")
    with pytest.raises(ValueError, match=r"^trade_row_outside_request$"):
        run(SpyStore([row(**change)]), request)


def test_duplicate_full_key_refuses_the_block():
    ctx = run(SpyStore([row(), row(value=Decimal("2.0000"))]))
    assert ctx.facts == {}
    assert ctx.blocks == [
        dict(
            block="trade_reporter",
            status="NO_DATA",
            fact_ids=[],
            reason_key="duplicate_row_key",
        )
    ]


@pytest.mark.parametrize(
    ("lines", "sources", "reason"),
    [
        ([], None, "lineage_missing"),
        ([lineage(table_name="pub_trade_wr")], None, "lineage_table_mismatch"),
        (None, [source(url="")], "source_url_missing"),
        (None, [source(licence="")], "source_licence_missing"),
        (None, [source(sha256="SYN-bad")], "source_hash_missing"),
    ],
)
def test_broken_source_chain_is_never_repaired(lines, sources, reason):
    store = SpyStore([row()], lines, sources)
    ctx = run(store)
    ref, found_lines, found_sources = ctx.chain(TABLE)
    assert validate_chain(ref, found_lines, found_sources) == reason
    assert ctx.facts == {}


def test_trade_unit_map_refuses_the_fdi_locked_unit():
    planted = {("SYN-value", "SYN-qar"): "usd_million"}
    assert sf.comtrade_refusal(row(), {"SYN-comtrade"}, planted) == "trade_unit_locked"
    ctx = run(SpyStore([row()]), units=planted)
    assert ctx.facts == {}
    # Even with the FDI caveat attached, the reviewed map is what refuses it.
    assert sf.trade_unit(row(), planted) is None
    assert sf.trade_unit(row(), {("SYN-value", "SYN-qar"): "SYN-unit"}) is None
    assert sf.trade_unit(row(), FIXTURE_UNITS) == "qar"


def test_fdi_caveat_cannot_carry_a_trade_value_in_usd_million():
    planted = {("SYN-value", "SYN-qar"): "usd_million"}
    ctx = run(SpyStore([row()]), units=planted)
    built = sf.comtrade_fact(ctx, row(), planted, caveats=("fdi_estimates",))
    assert built is None and ctx.facts == {}


def test_distinct_native_rows_keep_distinct_fact_ids():
    rows = [row()] + [
        row(**{key: "SYN-alt"})
        for key in sf.COMTRADE_QUALIFIERS
        if key
        not in {
            "series_role",
            "reporter_code",
            "flow_code",
            "product_code",
            "partner_code",
            "aggregation_level",
            "measure",
        }
    ]
    rows += [row(aggregation_level=1), row(period="2023"), row(frequency="monthly")]
    ctx = run(SpyStore(rows))
    assert len(ctx.facts) == len(rows)


def test_every_comtrade_key_column_is_a_named_qualifier_and_period_is_not():
    assert set(sf.COMTRADE_QUALIFIERS) <= QUALIFIER_KEYS
    assert "period" not in sf.COMTRADE_QUALIFIERS
    with pytest.raises(ValueError, match=r"^qualifier_unknown$"):
        fact_id(
            release_id=IDENTITY,
            metric_key="trade_reporter_measure",
            geography={"kind": "national"},
            period="2024",
            qualifiers={"syn_unknown": "x"},
        )


def test_removed_qualifier_key_refuses_the_fact(monkeypatch):
    import eii_core.facts as facts

    monkeypatch.setattr(facts, "QUALIFIER_KEYS", QUALIFIER_KEYS - {"customs_code"})
    assert run(SpyStore([row()])).facts == {}


def test_tool_routes_trade_and_refuses_bad_trade_inputs_before_a_read():
    store = SpyStore([row()])
    good = dict(
        activity="SYN-a", topic="trade", geography="national", trade=dict(REQUEST)
    )
    result = sf.sector_facts(store, good)
    assert result["status"] == "NO_DATA" and store.reads == []
    for change in [
        dict(trade=None),
        dict(trade={**REQUEST, "year": "2024"}),
        dict(trade={**REQUEST, "flow": 1}),
        dict(trade={**REQUEST, "product_scope": 1.0}),
        dict(trade={**REQUEST, "product_scope": "total "}),
        dict(trade={**REQUEST, "product_scope": "123"}),
        dict(trade={**REQUEST, "flow": "M;"}),
        dict(trade={**REQUEST, "partner": "SYN p"}),
        dict(geography="municipality:SYN-local"),
        dict(topic="licences"),
    ]:
        with pytest.raises(ValueError, match=r"^INVALID_ARGUMENT$"):
            sf.sector_facts(store, {**good, **change})
    assert store.reads == []


codes = st.sampled_from(["SYN-a", "SYN-b", "SYN-c"])
rows_strategy = st.lists(
    st.fixed_dictionaries(
        dict(
            partner_code=codes,
            customs_code=codes,
            period=st.sampled_from(["2023", "2024", "2024-01"]),
            aggregation_level=st.integers(0, 6),
            value=st.one_of(
                st.none(),
                st.decimals(
                    min_value=-(10**15),
                    max_value=10**15,
                    places=4,
                    allow_nan=False,
                    allow_infinity=False,
                ),
            ),
            series_role=st.sampled_from(["reporter", "mirror"]),
        )
    ),
    max_size=12,
)


@settings(max_examples=150, deadline=None)
@given(rows_strategy, st.randoms(use_true_random=False))
def test_property_values_pass_byte_for_byte_and_ids_ignore_order(changes, rng):
    rows = [row(**change) for change in changes]
    keys = [tuple(r[k] for k in (*sf.COMTRADE_QUALIFIERS, "period")) for r in rows]
    ctx = run(SpyStore(rows))
    shuffled = list(rows)
    rng.shuffle(shuffled)
    again = run(SpyStore(shuffled))
    assert set(ctx.facts) == set(again.facts)
    if len(keys) != len(set(keys)):
        assert ctx.facts == {} and ctx.blocks[0]["reason_key"] == "duplicate_row_key"
        return
    kept = [
        r for r in rows if r["series_role"] == "reporter" and r["value"] is not None
    ]
    assert len(ctx.facts) == len(kept)
    stored = sorted(repr(normalise(r["value"])) for r in kept)
    assert sorted(repr(f.value) for f in ctx.facts.values()) == stored
    if any(r["value"] is None for r in rows):
        assert ctx.blocks[0].get("reason_key") == "trade_coverage_gap"


def test_tool_input_admits_the_trade_object_and_store_params_stay_scalar():
    from typing import get_args

    from eii_product.store.protocol import Param, ToolInput
    from eii_product.store.registry import bind

    assert dict[str, str] in get_args(ToolInput.__value__)
    assert all(
        getattr(item, "__origin__", item) is not dict
        for item in get_args(Param.__value__)
    )
    spec = FIXTURE.get(sf.COMTRADE_QUERY)
    with pytest.raises(StoreRefusal, match=r"^parameter types invalid$"):
        bind(spec, dict(flow={"x": "y"}, product_code="TOTAL", partner=""), "embedded")


json_leaf = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(),
    st.floats(),
    st.text(max_size=6),
    st.sampled_from(["SYN-M", "TOTAL", "01", "99", "SYN-world"]),
)
trade_objects = st.dictionaries(
    st.sampled_from(["flow", "product_scope", "partner", "year", "period"]),
    json_leaf,
    max_size=4,
)


@settings(max_examples=300, deadline=None)
@given(trade_objects, st.sampled_from(["national", "municipality:SYN-a"]))
def test_property_trade_input_is_refused_unread_or_valid(trade, geography):
    store = SpyStore([row()])
    raw = dict(activity="SYN-a", topic="trade", geography=geography, trade=trade)
    valid = (
        geography == "national"
        and set(trade) <= {"flow", "product_scope", "partner"}
        and {"flow", "product_scope"} <= set(trade)
        and type(trade["flow"]) is str
        and re.fullmatch(r"[A-Za-z0-9_-]+", trade["flow"]) is not None
        and type(trade["product_scope"]) is str
        and re.fullmatch(r"TOTAL|[0-9]{2}", trade["product_scope"]) is not None
        and (
            trade.get("partner") is None
            or (
                type(trade["partner"]) is str
                and re.fullmatch(r"[A-Za-z0-9_-]+", trade["partner"]) is not None
            )
        )
    )
    if valid:
        assert sf.sector_facts(store, raw)["status"] == "NO_DATA"
    else:
        with pytest.raises(ValueError, match=r"^INVALID_ARGUMENT$"):
            sf.sector_facts(store, raw)
    assert store.reads == []


# A separate, invented dictionary. Neither the release key nor the read has a year.
BACI_QUERY = "sector_facts_baci_country"
BACI_TABLE = "pub_baci_country"
BACI_REF = "lin_" + BACI_TABLE
BACI_SOURCE = "SYN-baci-country"
BACI_CODES = dict(exporter_code="SYN-A", importer_code="SYN-A")
BACI_REQUEST = dict(
    activity="SYN-a", geography="national", topic="baci_v1", baci=BACI_CODES
)


@pytest.fixture
def country_inventory(tmp_path, monkeypatch):
    (tmp_path / "__init__.py").touch()
    (tmp_path / f"{BACI_QUERY}.sql").write_text(
        """-- name: sector_facts_baci_country
-- params: exporter_code text, importer_code text
-- returns: source_version text, country_code text, source_id text, source_name text, iso3 text
-- order: source_version, country_code
SELECT c.source_version, c.country_code, c.source_id, c.source_name, c.iso3
FROM pub_baci_country AS c
WHERE c.country_code IN (:exporter_code, :importer_code)
ORDER BY c.source_version, c.country_code
"""
    )
    (tmp_path / f"{BACI_QUERY}.toml").write_text(
        """[[tables]]
name = "pub_baci_country"
anchor = "BACI columns and source chain (S2-T24)"
key = ["source_version", "country_code"]
columns = [
    {name = "source_version", type = "string", nullable = false},
    {name = "country_code", type = "string", nullable = false},
    {name = "source_id", type = "string", nullable = false},
    {name = "source_name", type = "string", nullable = false},
    {name = "iso3", type = "string", nullable = true},
]
"""
    )
    inventory = load_inventory(tmp_path)
    monkeypatch.setattr(sf, "BACI_COUNTRY_INVENTORY", inventory, raising=False)
    monkeypatch.setattr(sf, "BACI_COUNTRY_PERIODS", {"SYN-v1": None}, raising=False)
    return inventory


def country(**change):
    row = dict(
        source_version="SYN-v1",
        country_code="SYN-A",
        source_id=BACI_SOURCE,
        source_name="SYN Amber",
        iso3="SYN-Group",
    )
    return row | change


class CountryStore(SpyStore):
    def __init__(self, inventory, *rows, source_ids=(BACI_SOURCE,)):
        super().__init__(
            lines=[
                lineage(
                    lineage_id=BACI_REF,
                    table_name=BACI_TABLE,
                    source_id=key,
                    transform="fixture.country@v1",
                )
                for key in source_ids
            ],
            sources=[
                source(
                    source_id=key,
                    title=key,
                    url="https://example.invalid/" + key,
                    sha256=sha256(key.encode()).hexdigest(),
                )
                for key in source_ids
            ],
        )
        self.inventory = inventory
        self.rows = rows

    def fetch(self, query, params):
        from eii_product.store.registry import bind, require_query

        if query.name != BACI_QUERY:
            return super().fetch(query, params)
        spec = require_query(self.inventory, query)
        _, bound = bind(spec, params, self.engine)
        self.reads.append((query.name, bound))
        columns = tuple(column.name for column in spec.returns)
        return checked_result(
            spec, columns, [tuple(r[c] for c in columns) for r in self.rows]
        )


def assert_country_refused(result, reason):
    assert result["blocks"] == [
        dict(block="baci_country", status="NO_DATA", fact_ids=[], reason_key=reason)
    ]
    assert result["status"] == "NO_DATA" and result["facts"] == []
    assert result["payload"] == {}


def test_baci_country_lineage_table_mismatch(country_inventory):
    store = CountryStore(country_inventory, country())
    store.data["sector_facts_lineage"][0]["table_name"] = "pub_baci_trade"
    try:
        result = sf.sector_facts(store, BACI_REQUEST)
    finally:
        assert (BACI_QUERY, BACI_CODES) in store.reads
    assert_country_refused(result, "lineage_table_mismatch")


def test_baci_country_label_without_period(country_inventory):
    store = CountryStore(country_inventory, country())
    result = sf.sector_facts(store, BACI_REQUEST)
    assert result["facts"] == []
    assert result["payload"]["baci_country"] == [
        dict(country(), role=role, lineage_ref=BACI_REF)
        for role in ("exporter", "importer")
    ]
    assert store.reads == [
        (BACI_QUERY, BACI_CODES),
        ("sector_facts_lineage", {"lineage": BACI_REF}),
        ("sector_facts_sources", {"sources": [BACI_SOURCE]}),
    ]


@pytest.fixture
def country_text_slot(monkeypatch):
    import eii_core.facts as facts
    from eii_product.tools import fact_builder

    # Invented closed slot for digit-bearing names, with the same explicit
    # period for both editions. The packaged catalogue has no such slot.
    metric = "baci_country_name"
    monkeypatch.setattr(facts, "METRIC_KEYS", frozenset({metric}))
    keys = frozenset({"source_version", "country_code", "series_role"})
    monkeypatch.setattr(facts, "QUALIFIER_KEYS", keys)
    monkeypatch.setattr(fact_builder, "LABELS", {metric: ("Country", "البلد")})
    periods = {"SYN-v1": "2021", "SYN-v2": "2021"}
    monkeypatch.setattr(sf, "BACI_COUNTRY_PERIODS", periods)
    return metric


def test_baci_country_roles_and_lineage(country_inventory, country_text_slot):
    sources = {"SYN-v1": BACI_SOURCE, "SYN-v2": "SYN-baci-revised"}
    rows = [
        country(
            source_version=version,
            country_code=code,
            source_name=name,
            source_id=sources[version],
            iso3=group,
        )
        for version, code, name, group in (
            ("SYN-v1", "SYN-A", "SYN Amber 1", "SYN-Group"),
            ("SYN-v2", "SYN-A", "SYN Amber 2", "SYN-Group"),
            ("SYN-v1", "SYN-00b", "SYN Birch 1", None),
            ("SYN-v2", "SYN-00b", "SYN Birch 2", None),
        )
    ]
    codes = dict(exporter_code="SYN-A", importer_code="SYN-00b")
    request = dict(BACI_REQUEST, baci=codes)
    store = CountryStore(country_inventory, *rows, source_ids=sources.values())
    result = sf.sector_facts(store, request)
    assert store.reads == [
        (BACI_QUERY, codes),
        ("sector_facts_lineage", {"lineage": BACI_REF}),
        ("sector_facts_sources", {"sources": list(sources.values())}),
    ]
    assert result["release_id"] == IDENTITY and result["status"] == "OK"
    by_id = {fact.fact_id: fact for fact in result["facts"]}
    links = result["payload"]["baci_country"]
    by_role = {(a["source_version"], a["role"]): a for a in links}
    for expected in rows:
        version, code = expected["source_version"], expected["country_code"]
        role = "exporter" if code == "SYN-A" else "importer"
        link = by_role[version, role]
        fact = by_id[link["fact_id"]]
        assert fact.value == expected["source_name"]
        assert link["country_code"] == code and link["iso3"] == expected["iso3"]
        assert link["source_id"] == sources[version] and "source_name" not in link
        assert link["lineage_ref"] == fact.lineage_ref == BACI_REF
        assert fact.unit == "published_text" and fact.period == "2021"
        assert fact.geography == {"kind": "national"} and fact.release_id == IDENTITY
        assert fact.fact_id == fact_id(
            release_id=IDENTITY,
            metric_key=country_text_slot,
            geography={"kind": "national"},
            period="2021",
            qualifiers=dict(
                source_version=version, country_code=code, series_role=role
            ),
        )
    assert len(links) == len(by_id) == len({a["fact_id"] for a in links}) == 4
    reverse = CountryStore(
        country_inventory, *reversed(rows), source_ids=sources.values()
    )
    again = sf.sector_facts(reverse, request)
    assert again["payload"] == result["payload"]
    assert again["facts"] == result["facts"]


def test_baci_country_duplicate_row_key(country_inventory):
    store = CountryStore(country_inventory, country(), country(source_name="SYN Other"))
    assert_country_refused(sf.sector_facts(store, BACI_REQUEST), "duplicate_row_key")


def test_baci_country_lineage_missing(country_inventory):
    store = CountryStore(country_inventory, country())
    store.data["sector_facts_lineage"] = []
    assert_country_refused(sf.sector_facts(store, BACI_REQUEST), "lineage_missing")


@pytest.mark.parametrize(
    "change",
    [
        dict(baci=dict(BACI_CODES, query=BACI_QUERY)),
        dict(baci=dict(BACI_CODES, source_version="SYN-v1")),
        dict(baci=dict(BACI_CODES, importer_code=1)),
        dict(baci=dict(BACI_CODES, importer_code=b"SYN-A")),
        dict(baci=dict(BACI_CODES, exporter_code="")),
        dict(baci=dict(BACI_CODES, importer_code="SYN-A ")),
        dict(baci=None),
        dict(topic="licences"),
        dict(geography="zone:SYN-a"),
    ],
)
def test_baci_country_invalid_argument(country_inventory, change):
    store = CountryStore(country_inventory, country())
    with pytest.raises(ValueError, match=r"^INVALID_ARGUMENT$"):
        sf.sector_facts(store, BACI_REQUEST | change)
    assert store.reads == []


@settings(max_examples=80, deadline=None)
@given(st.sampled_from(["exporter_code", "importer_code"]), json_leaf)
def test_baci_country_closed_codes(field, value):
    store = SpyStore()
    raw = dict(BACI_REQUEST, baci=BACI_CODES | {field: value})
    if type(value) is str and re.fullmatch(r"[A-Za-z0-9_-]+", value):
        assert sf.sector_facts(store, raw)["status"] == "NO_DATA"
    else:
        with pytest.raises(ValueError, match=r"^INVALID_ARGUMENT$"):
            sf.sector_facts(store, raw)
    assert store.reads == []


def test_baci_country_packaged_unread(monkeypatch):
    assert PACKAGED.get(BACI_QUERY) is None
    assert sf.BACI_COUNTRY_INVENTORY is PACKAGED and sf.BACI_COUNTRY_PERIODS == {}
    store = SpyStore()
    # Isolate the inventory gate even with an application version selected.
    monkeypatch.setattr(sf, "BACI_COUNTRY_PERIODS", {"SYN-v1": None})
    result = sf.sector_facts(store, BACI_REQUEST)
    assert result["blocks"] == [
        dict(block="baci_country", status="NO_DATA", fact_ids=[])
    ]
    assert result["facts"] == [] and result["payload"] == {} and store.reads == []


def test_baci_country_unselected_version_unread(country_inventory, monkeypatch):
    monkeypatch.setattr(sf, "BACI_COUNTRY_PERIODS", {})
    store = CountryStore(country_inventory, country())
    assert sf.sector_facts(store, BACI_REQUEST)["status"] == "NO_DATA"
    assert store.reads == []


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (dict(source_version="SYN-v2"), "trade_coverage_gap"),
        (dict(country_code="SYN-a"), "trade_coverage_gap"),
        (dict(source_id="SYN-other"), "source_missing"),
        (dict(source_name=" "), "missing_input"),
        (dict(source_name="SYN Amber 1"), "missing_input"),
    ],
)
def test_baci_country_row_refusals(country_inventory, change, reason):
    store = CountryStore(country_inventory, country(**change))
    assert_country_refused(sf.sector_facts(store, BACI_REQUEST), reason)


def test_baci_country_name_needs_a_slot(country_inventory, monkeypatch):
    monkeypatch.setattr(sf, "BACI_COUNTRY_PERIODS", {"SYN-v1": "2021"})
    store = CountryStore(country_inventory, country(source_name="SYN Amber 1"))
    assert_country_refused(sf.sector_facts(store, BACI_REQUEST), "fact_invalid")


def test_baci_country_table_prefix_is_not_the_dictionary(country_inventory):
    store = CountryStore(country_inventory, country())
    store.data["sector_facts_lineage"][0]["table_name"] = "pub_baci"
    assert_country_refused(
        sf.sector_facts(store, BACI_REQUEST), "lineage_table_mismatch"
    )


def test_baci_country_bad_dictionary_source(country_inventory):
    store = CountryStore(country_inventory, country())
    store.data["sector_facts_sources"][0]["sha256"] = "SYN-bad"
    assert_country_refused(sf.sector_facts(store, BACI_REQUEST), "source_hash_missing")


def test_baci_country_source_on_another_lineage_does_not_count(country_inventory):
    store = CountryStore(
        country_inventory, country(), source_ids=("SYN-other", BACI_SOURCE)
    )
    store.data["sector_facts_lineage"][1]["lineage_id"] = "lin_pub_baci_trade"
    assert_country_refused(sf.sector_facts(store, BACI_REQUEST), "source_missing")


def test_baci_country_cannot_extend_a_trade_selection(country_inventory):
    store = CountryStore(country_inventory, country())
    trade = dict(activity="SYN-a", topic="trade", geography="national", trade=REQUEST)
    with pytest.raises(ValueError, match=r"^INVALID_ARGUMENT$"):
        sf.sector_facts(store, dict(trade, baci=BACI_CODES))
    assert store.reads == []


PRODUCT_QUERY = "sector_facts_baci_product"
PRODUCT_TABLE = "pub_baci_product"
PRODUCT_REF = "lin_" + PRODUCT_TABLE
PRODUCT_SOURCE = "SYN-baci-product"
EDITION = ("SYN-v1", "SYN-first")
PRODUCT_REQUEST = dict(BACI_REQUEST, baci={"hs_code": "00SYN-A"})
PRODUCT = dict(
    source_version=EDITION[0],
    hs_revision=EDITION[1],
    hs_code="00SYN-A",
    source_id=PRODUCT_SOURCE,
    source_description="SYN Amber, unworked",
)


@pytest.fixture
def product_inventory(tmp_path, monkeypatch):
    (tmp_path / "__init__.py").touch()
    (tmp_path / f"{PRODUCT_QUERY}.sql").write_text(
        """-- name: sector_facts_baci_product
-- params: hs_code text
-- returns: source_version text, hs_revision text, hs_code text, source_id text, source_description text
-- order: source_version, hs_revision, hs_code
SELECT p.source_version, p.hs_revision, p.hs_code, p.source_id, p.source_description
FROM pub_baci_product AS p
WHERE p.hs_code = :hs_code
ORDER BY p.source_version, p.hs_revision, p.hs_code
"""
    )
    (tmp_path / f"{PRODUCT_QUERY}.toml").write_text(
        """[[tables]]
name = "pub_baci_product"
anchor = "BACI columns and source chain (S2-T24)"
key = ["source_version", "hs_revision", "hs_code"]
columns = [
    {name = "source_version", type = "string", nullable = false},
    {name = "hs_revision", type = "string", nullable = false},
    {name = "hs_code", type = "string", nullable = false},
    {name = "source_id", type = "string", nullable = false},
    {name = "source_description", type = "string", nullable = false},
]
"""
    )
    inventory = load_inventory(tmp_path)
    # SpyStore checks the returned columns and types against this test's inventory.
    monkeypatch.setitem(globals(), "FIXTURE", inventory)
    monkeypatch.setattr(sf, "BACI_PRODUCT_INVENTORY", inventory, raising=False)
    monkeypatch.setattr(sf, "BACI_PRODUCT_PERIODS", {EDITION: None}, raising=False)


def product_store(*rows):
    line = lineage(
        lineage_id=PRODUCT_REF,
        table_name=PRODUCT_TABLE,
        source_id=PRODUCT_SOURCE,
        transform="fixture.product@v1",
    )
    registry = source(
        source_id=PRODUCT_SOURCE,
        title=PRODUCT_SOURCE,
        url="https://example.invalid/" + PRODUCT_SOURCE,
        sha256=sha256(PRODUCT_SOURCE.encode()).hexdigest(),
    )
    store = SpyStore(lines=[line], sources=[registry])
    store.data[PRODUCT_QUERY] = list(rows)
    return store


def assert_product_refused(result, reason):
    assert result["blocks"] == [
        dict(block="baci_product", status="NO_DATA", fact_ids=[], reason_key=reason)
    ]
    assert result["status"] == "NO_DATA" and result["facts"] == []
    assert result["payload"] == {}


def test_baci_product_source_hash_missing(product_inventory):
    store = product_store(PRODUCT)
    store.data["sector_facts_sources"][0]["sha256"] = "SYN-not-hex"
    try:
        result = sf.sector_facts(store, PRODUCT_REQUEST)
    finally:
        assert (PRODUCT_QUERY, {"hs_code": "00SYN-A"}) in store.reads
    assert_product_refused(result, "source_hash_missing")


def test_baci_product_revision_and_hash(product_inventory, monkeypatch):
    second = dict(PRODUCT, hs_revision="SYN-second", source_description="SYN Resin")
    rows = [PRODUCT, second]
    editions = {EDITION: None, ("SYN-v1", "SYN-second"): None}
    monkeypatch.setattr(sf, "BACI_PRODUCT_PERIODS", editions)
    other = dict(PRODUCT, source_version="SYN-v2", source_description="SYN Other")
    store = product_store(*rows, other)
    result = sf.sector_facts(store, PRODUCT_REQUEST)
    assert store.reads == [
        (PRODUCT_QUERY, {"hs_code": "00SYN-A"}),
        ("sector_facts_lineage", {"lineage": PRODUCT_REF}),
        ("sector_facts_sources", {"sources": [PRODUCT_SOURCE]}),
    ]
    assert result["release_id"] == IDENTITY and result["status"] == "OK"
    assert result["payload"] == {
        "baci_product": [dict(item, lineage_ref=PRODUCT_REF) for item in rows]
    }
    assert result["blocks"] == [dict(block="baci_product", status="OK", fact_ids=[])]
    assert result["facts"] == []
    again = sf.sector_facts(product_store(other, *reversed(rows)), PRODUCT_REQUEST)
    assert again["payload"] == result["payload"]
    assert again["blocks"] == result["blocks"] and again["facts"] == []


def test_baci_product_unmatched_revision_unbound(product_inventory):
    other = dict(PRODUCT, hs_revision="SYN-second")
    result = sf.sector_facts(product_store(other), PRODUCT_REQUEST)
    assert result["payload"].get("baci_product", []) == []
    assert other["source_description"] not in repr(result["payload"])
    assert_product_refused(result, "trade_coverage_gap")


def test_baci_product_duplicate_row_key(product_inventory):
    store = product_store(PRODUCT, dict(PRODUCT, source_description="SYN Other"))
    assert_product_refused(sf.sector_facts(store, PRODUCT_REQUEST), "duplicate_row_key")


def test_baci_product_lineage_missing(product_inventory):
    store = product_store(PRODUCT)
    store.data["sector_facts_lineage"] = []
    assert_product_refused(sf.sector_facts(store, PRODUCT_REQUEST), "lineage_missing")


@pytest.mark.parametrize("table", ["pub_baci_trade", "pub_baci"])
def test_baci_product_lineage_table_mismatch(product_inventory, table):
    store = product_store(PRODUCT)
    store.data["sector_facts_lineage"][0]["table_name"] = table
    assert_product_refused(
        sf.sector_facts(store, PRODUCT_REQUEST), "lineage_table_mismatch"
    )


def test_baci_product_source_on_another_lineage(product_inventory):
    store = product_store(dict(PRODUCT, source_id="SYN-unrelated"))
    line = store.data["sector_facts_lineage"][0]
    store.data["sector_facts_lineage"].append(
        dict(line, lineage_id=PRODUCT_REF + "_other", source_id="SYN-unrelated")
    )
    store.data["sector_facts_sources"].append(source(source_id="SYN-unrelated"))
    assert_product_refused(sf.sector_facts(store, PRODUCT_REQUEST), "source_missing")


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        (dict(source_version="SYN-v2"), "trade_coverage_gap"),
        (dict(hs_code="00SYN-a"), "trade_coverage_gap"),
        (dict(source_id="SYN-elsewhere"), "source_missing"),
        (dict(source_description=" "), "missing_input"),
        (dict(source_description=None), "missing_input"),
        (dict(source_description="SYN Resin 2"), "missing_input"),
        (dict(source_description="SYN Resin ٢"), "missing_input"),
    ],
)
def test_baci_product_row_refusals(product_inventory, change, reason):
    store = product_store(PRODUCT | change)
    assert_product_refused(sf.sector_facts(store, PRODUCT_REQUEST), reason)


def test_baci_product_checks_every_source(product_inventory):
    other = dict(PRODUCT, hs_revision="SYN-second", source_id="SYN-elsewhere")
    store = product_store(PRODUCT, other)
    assert_product_refused(sf.sector_facts(store, PRODUCT_REQUEST), "source_missing")


def test_baci_product_no_partial_associations(product_inventory, monkeypatch):
    monkeypatch.setattr(
        sf, "BACI_PRODUCT_PERIODS", {EDITION: None, ("SYN-v1", "SYN-second"): None}
    )
    store = product_store(PRODUCT)
    assert_product_refused(
        sf.sector_facts(store, PRODUCT_REQUEST), "trade_coverage_gap"
    )


def test_baci_product_description_needs_slot(product_inventory, monkeypatch):
    monkeypatch.setattr(sf, "BACI_PRODUCT_PERIODS", {EDITION: "2021"})
    store = product_store(dict(PRODUCT, source_description="SYN Resin 2"))
    assert_product_refused(sf.sector_facts(store, PRODUCT_REQUEST), "fact_invalid")


def test_baci_product_contracted_text(product_inventory, monkeypatch):
    import eii_core.facts as facts
    from eii_product.tools import fact_builder

    # An invented slot with a supplied period, independent of the retrieval date.
    metric = "baci_product_description"
    fields = ("source_version", "hs_revision", "hs_code")
    monkeypatch.setattr(facts, "METRIC_KEYS", frozenset({metric}))
    monkeypatch.setattr(facts, "QUALIFIER_KEYS", frozenset(fields))
    monkeypatch.setattr(fact_builder, "LABELS", {metric: ("Product", "المنتج")})
    editions = {EDITION: "2021", ("SYN-v1", "SYN-second"): "2021"}
    monkeypatch.setattr(sf, "BACI_PRODUCT_PERIODS", editions)
    rows = [
        dict(PRODUCT, source_description="SYN Resin 1"),
        dict(PRODUCT, hs_revision="SYN-second", source_description="SYN Resin 2"),
    ]
    result = sf.sector_facts(product_store(*rows), PRODUCT_REQUEST)
    links = result["payload"]["baci_product"]
    assert len({link["fact_id"] for link in links}) == 2
    for item, link, fact in zip(rows, links, result["facts"], strict=True):
        key = {field: item[field] for field in fields}
        assert link == dict(
            key, source_id=PRODUCT_SOURCE, lineage_ref=PRODUCT_REF, fact_id=fact.fact_id
        )
        assert fact.value == item["source_description"]
        assert fact.unit == "published_text"
        assert fact.period == "2021" and fact.lineage_ref == PRODUCT_REF
        assert fact.geography == {"kind": "national"} and fact.release_id == IDENTITY
        assert fact.fact_id == fact_id(
            release_id=IDENTITY,
            metric_key=metric,
            geography={"kind": "national"},
            period="2021",
            qualifiers=key,
        )
    again = sf.sector_facts(product_store(*reversed(rows)), PRODUCT_REQUEST)
    assert again["payload"] == result["payload"] and again["facts"] == result["facts"]


@pytest.mark.parametrize(
    "change",
    [
        dict(hs_revision="SYN-first"),
        dict(source_version="SYN-v1"),
        dict(query=PRODUCT_QUERY),
        dict(table=PRODUCT_TABLE),
        dict(method="SYN-method"),
        dict(unit="published_text"),
        dict(lineage_ref=PRODUCT_REF),
        dict(hs_code=1),
        dict(hs_code=b"00SYN-A"),
        dict(hs_code=""),
        dict(hs_code="00SYN-A "),
    ],
)
def test_baci_product_invalid_argument(product_inventory, change):
    store = product_store(PRODUCT)
    raw = dict(PRODUCT_REQUEST, baci=PRODUCT_REQUEST["baci"] | change)
    with pytest.raises(ValueError, match=r"^INVALID_ARGUMENT$"):
        sf.sector_facts(store, raw)
    assert store.reads == []


@settings(max_examples=80, deadline=None)
@given(
    st.from_regex(r"[A-Za-z0-9_-]+", fullmatch=True), st.sampled_from([" ", ".", "\n"])
)
def test_baci_product_closed_code(code, separator):
    store = SpyStore()
    request = dict(PRODUCT_REQUEST, baci={"hs_code": code})
    assert sf.sector_facts(store, request)["status"] == "NO_DATA"
    for invalid in (code + separator, separator + code, code + separator + code):
        with pytest.raises(ValueError, match=r"^INVALID_ARGUMENT$"):
            sf.sector_facts(store, dict(request, baci={"hs_code": invalid}))
    assert store.reads == []


def test_baci_product_packaged_unread(monkeypatch):
    assert PACKAGED.get(PRODUCT_QUERY) is None
    assert getattr(sf, "BACI_PRODUCT_INVENTORY", None) is PACKAGED
    assert sf.BACI_PRODUCT_PERIODS == {}
    monkeypatch.setattr(sf, "BACI_PRODUCT_PERIODS", {EDITION: None})
    store = SpyStore()
    result = sf.sector_facts(store, PRODUCT_REQUEST)
    assert result["blocks"] == [
        dict(block="baci_product", status="NO_DATA", fact_ids=[])
    ]
    assert result["facts"] == [] and result["payload"] == {} and store.reads == []


def test_baci_product_unselected_version_unread(product_inventory, monkeypatch):
    monkeypatch.setattr(sf, "BACI_PRODUCT_PERIODS", {})
    store = product_store(PRODUCT)
    result = sf.sector_facts(store, PRODUCT_REQUEST)
    assert result["status"] == "NO_DATA" and store.reads == []
    assert result["facts"] == [] and result["payload"] == {}


# Invented native cells. Only the customs table stores decimal columns.
BACI_TRADE = "pub_baci_trade"
GRAVITY = "pub_gravity_bilateral"
CUSTOMS = "pub_customs_import"
ANNUAL_KEY = ("source_version", "hs_revision", "year")
NATIVE_KEYS = {
    BACI_TRADE: (*ANNUAL_KEY, "exporter_code", "importer_code", "hs_code"),
    GRAVITY: (*ANNUAL_KEY, "origin_code", "destination_code"),
    CUSTOMS: ("tariff_code", "origin_iso3", "period"),
}
NATIVE_CODES = {
    BACI_TRADE: dict(exporter_code="SYN-A", importer_code="SYN-B", hs_code="00SYN-A"),
    GRAVITY: dict(origin_code="SYN-A", destination_code="SYN-B"),
    CUSTOMS: dict(tariff_code="SYN-T1", origin_iso3="SYN"),
}
ANNUAL = dict(source_version="SYN-v1", hs_revision="SYN-R1", year=2025)
NATIVE_ROWS = {
    BACI_TRADE: dict(
        **ANNUAL,
        **NATIVE_CODES[BACI_TRADE],
        source_id="SYN-baci-trade",
        value="170.300",
        value_unit="SYN-value-unit",
        quantity="6.400",
        quantity_unit="SYN-quantity-unit",
    ),
    GRAVITY: dict(
        **ANNUAL,
        **NATIVE_CODES[GRAVITY],
        source_id="SYN-gravity",
        distance="301.75",
        distance_unit="SYN-distance-unit",
        gdp_origin="85.7",
        gdp_origin_unit="SYN-gdp-unit",
        gdp_destination="91.3",
        gdp_destination_unit="SYN-gdp-unit",
        contig="0",
        common_language="1",
        colonial_link="0",
        trade_agreement="1",
    ),
    CUSTOMS: dict(
        **NATIVE_CODES[CUSTOMS],
        source_id="SYN-customs",
        period="2025-01",
        value_qar=Decimal("430.20"),
        weight_kg=Decimal("71.10"),
        quantity=Decimal("29.50"),
        quantity_unit="SYN-box",
    ),
}
NATIVE_PERIODS = {
    BACI_TRADE: {("SYN-v1", "SYN-R1", 2025), ("SYN-v1", "SYN-R2", 2025)},
    GRAVITY: {("SYN-v1", "SYN-R1", 2025), ("SYN-v1", "SYN-R2", 2025)},
    CUSTOMS: {"2025-01", "2025-02"},
}


def native_request(table, **codes):
    return dict(
        activity="SYN-a",
        geography="national",
        topic=table.removeprefix("pub_") + "_v1",
        native_trade=NATIVE_CODES[table] | codes,
    )


def native_query(table):
    return "sector_facts_" + table.removeprefix("pub_")


def write_native_inventory(folder, table, row):
    name = native_query(table)
    codes = NATIVE_CODES[table]
    key = NATIVE_KEYS[table]
    types = {"year": ("bigint", "int"), "period": ("text", "month")}
    if table == CUSTOMS:
        for field in ("value_qar", "weight_kg", "quantity"):
            types[field] = ("numeric", "decimal(18,2)")
    returns, columns = [], []
    for field in row:
        sql_type, logical = types.get(field, ("text", "string"))
        returns.append(f"{field} {sql_type}")
        nullable = field not in (*key, "source_id", "value", "value_qar")
        columns.append(
            f'{{name = "{field}", type = "{logical}", '
            f"nullable = {str(nullable or field == 'origin_iso3').lower()}}}"
        )
    predicates = [f"t.{field} = :{field}" for field in codes]
    if table == CUSTOMS:
        predicates[-1] = "(:origin_iso3 = '' OR t.origin_iso3 = :origin_iso3)"
    (folder / f"{name}.sql").write_text(
        f"-- name: {name}\n"
        f"-- params: {', '.join(f'{field} text' for field in codes)}\n"
        f"-- returns: {', '.join(returns)}\n"
        f"-- order: {', '.join(key)}\n"
        f"SELECT {', '.join('t.' + field for field in row)} FROM {table} AS t\n"
        f"WHERE {' AND '.join(predicates)}\n"
        f"ORDER BY {', '.join('t.' + field for field in key)}\n"
    )
    (folder / f"{name}.toml").write_text(
        f'[[tables]]\nname = "{table}"\nanchor = "7.3 Columns"\n'
        f"key = {list(key)!r}\ncolumns = [{', '.join(columns)}]\n"
    )


@pytest.fixture
def native_inventory(tmp_path, monkeypatch):
    (tmp_path / "__init__.py").touch()
    for table, row in NATIVE_ROWS.items():
        write_native_inventory(tmp_path, table, row)
    inventory = load_inventory(tmp_path)
    monkeypatch.setitem(globals(), "FIXTURE", inventory)
    monkeypatch.setattr(sf, "NATIVE_TRADE_INVENTORY", inventory, raising=False)
    monkeypatch.setattr(sf, "NATIVE_TRADE_PERIODS", NATIVE_PERIODS, raising=False)


def native_store(table, *rows):
    key = NATIVE_ROWS[table]["source_id"]
    store = SpyStore(
        lines=[
            lineage(
                lineage_id="lin_" + table,
                table_name=table,
                source_id=key,
                transform=f"fixture.{table}@v1",
            )
        ],
        sources=[
            source(
                source_id=key,
                title=key,
                url="https://example.invalid/" + key,
                sha256=sha256(key.encode()).hexdigest(),
            )
        ],
    )
    store.data[native_query(table)] = list(rows)
    return store


def assert_native_refused(store, table, reason):
    try:
        result = sf.sector_facts(store, native_request(table))
    finally:
        assert (native_query(table), NATIVE_CODES[table]) in store.reads
    assert result["blocks"] == [
        dict(
            block=table.removeprefix("pub_"),
            status="NO_DATA",
            fact_ids=[],
            reason_key=reason,
        )
    ]
    assert result["status"] == "NO_DATA" and result["facts"] == []
    assert result["payload"] == {}


def test_baci_trade_source_outside_lineage(native_inventory):
    row = dict(NATIVE_ROWS[BACI_TRADE], source_id=PRODUCT_SOURCE)
    store = native_store(BACI_TRADE, row)
    assert_native_refused(store, BACI_TRADE, "source_missing")


def test_gravity_source_licence_missing(native_inventory):
    store = native_store(GRAVITY, NATIVE_ROWS[GRAVITY])
    store.data["sector_facts_sources"][0]["licence"] = ""
    assert_native_refused(store, GRAVITY, "source_licence_missing")


def test_portal_import_origin_outside_request(native_inventory):
    store = native_store(CUSTOMS, dict(NATIVE_ROWS[CUSTOMS], origin_iso3="SYX"))
    with pytest.raises(ValueError, match=r"^trade_row_outside_request$"):
        sf.sector_facts(store, native_request(CUSTOMS))
    assert store.reads[0] == (native_query(CUSTOMS), NATIVE_CODES[CUSTOMS])


def native_result(table, *rows, **codes):
    from eii_product.store.registry import bind

    store = native_store(table, *rows)
    raw = native_request(table, **codes)
    result = sf.sector_facts(store, raw)
    params = {k: v or "" for k, v in raw["native_trade"].items()}
    _, bound = bind(FIXTURE.get(native_query(table)), params, store.engine)
    assert store.reads == [
        (native_query(table), bound),
        ("sector_facts_lineage", {"lineage": "lin_" + table}),
        ("sector_facts_sources", {"sources": [NATIVE_ROWS[table]["source_id"]]}),
    ]
    assert result["release_id"] == IDENTITY
    return result


def directed_cells(table):
    first = NATIVE_ROWS[table]
    start, end = NATIVE_KEYS[table][3:5]
    for pair in ({}, {start: "SYN-B", end: "SYN-A"}):
        forward = first | pair
        other = dict(forward, hs_revision="SYN-R2")
        if table == BACI_TRADE:
            other["quantity"] = None
        else:
            other["gdp_destination"] = None
        for rows in ((forward, other), (other, forward)):
            result = native_result(table, *rows, **pair)
            links = result["payload"][table.removeprefix("pub_")]
            assert len(links) == 2
            for link, row in zip(links, rows, strict=True):
                assert {k: link[k] for k in NATIVE_KEYS[table]} == {
                    k: str(row[k]) for k in NATIVE_KEYS[table]
                }
                assert link["source_id"] == first["source_id"]
                assert link["lineage_ref"] == "lin_" + table
                yield row, link
            assert result["status"] == "NO_DATA" and result["facts"] == []
            assert result["blocks"][0]["reason_key"] == "trade_unit_unmapped"


def test_baci_trade_directed_cells_withheld_without_unit(native_inventory):
    assert sf.TRADE_UNITS == {}
    for row, link in directed_cells(BACI_TRADE):
        assert link["withheld"] == {
            "value": "trade_unit_unmapped",
            "quantity": "trade_coverage_gap"
            if row["quantity"] is None
            else "trade_unit_unmapped",
        }
        assert set(link) == {
            *NATIVE_KEYS[BACI_TRADE],
            "source_id",
            "lineage_ref",
            "withheld",
        }


def test_gravity_direction_and_withheld_measures(native_inventory):
    for row, link in directed_cells(GRAVITY):
        assert link["withheld"] == {
            "distance": "trade_unit_unmapped",
            "gdp_origin": "trade_unit_unmapped",
            "gdp_destination": "trade_coverage_gap"
            if row["gdp_destination"] is None
            else "trade_unit_unmapped",
        }
        assert set(link) == {
            *NATIVE_KEYS[GRAVITY],
            "source_id",
            "lineage_ref",
            "withheld",
        }


def test_portal_import_month_and_origin_stay_separate(native_inventory):
    jan = NATIVE_ROWS[CUSTOMS]
    rows = [
        jan,
        dict(jan, period="2025-02", value_qar=Decimal("31.09"), quantity_unit=None),
        dict(jan, origin_iso3="SYX", value_qar=Decimal("5.55")),
        dict(jan, origin_iso3=None, value_qar=Decimal("0.00")),
    ]
    for order in (rows, list(reversed(rows))):
        result = native_result(CUSTOMS, *order, origin_iso3=None)
        links = result["payload"]["customs_import"]
        facts = {f.fact_id: f for f in result["facts"]}
        assert len(facts) == len(rows)
        assert result["blocks"] == [
            dict(block="customs_import", status="OK", fact_ids=list(facts))
        ]
        for item, link in zip(order, links, strict=True):
            qualifiers = dict(
                source_table=CUSTOMS, product_code="SYN-T1", measure="value_qar"
            )
            if item["origin_iso3"] is not None:
                qualifiers["origin"] = item["origin_iso3"]
            expected = fact_id(
                release_id=IDENTITY,
                metric_key="trade_reporter_measure",
                geography={"kind": "national"},
                period=item["period"],
                qualifiers=qualifiers,
            )
            assert link == dict(
                {k: item[k] for k in NATIVE_KEYS[CUSTOMS] if item[k] is not None},
                source_id="SYN-customs",
                lineage_ref="lin_pub_customs_import",
                fact_id=expected,
                withheld=dict(
                    weight_kg="trade_unit_unmapped", quantity="trade_unit_unmapped"
                ),
            )
            fact = facts[expected]
            stored = normalise(item["value_qar"])
            assert type(fact.value) is type(stored) and str(fact.value) == str(stored)
            assert fact.unit == "qar" and fact.period == item["period"]
            assert fact.release_id == IDENTITY and fact.geography == {
                "kind": "national"
            }
            assert (
                fact.lineage_ref == link["lineage_ref"] and fact.provenance == "public"
            )


@pytest.mark.parametrize("table", NATIVE_ROWS)
def test_native_duplicate_row_key(native_inventory, table):
    row = NATIVE_ROWS[table]
    field = {BACI_TRADE: "value", GRAVITY: "distance", CUSTOMS: "value_qar"}[table]
    other = row | {field: Decimal("1.25") if table == CUSTOMS else "1.25"}
    assert_native_refused(native_store(table, row, other), table, "duplicate_row_key")


@pytest.mark.parametrize("table", NATIVE_ROWS)
def test_native_lineage_missing(native_inventory, table):
    store = native_store(table, NATIVE_ROWS[table])
    store.data["sector_facts_lineage"] = []
    assert_native_refused(store, table, "lineage_missing")


@pytest.mark.parametrize("table", NATIVE_ROWS)
@pytest.mark.parametrize("wrong_table", [PRODUCT_TABLE, "pub"])
def test_native_lineage_table_mismatch(native_inventory, table, wrong_table):
    store = native_store(table, NATIVE_ROWS[table])
    store.data["sector_facts_lineage"][0]["table_name"] = wrong_table
    assert_native_refused(store, table, "lineage_table_mismatch")


@pytest.mark.parametrize("table", NATIVE_ROWS)
def test_native_source_on_different_lineage(native_inventory, table):
    store = native_store(table, dict(NATIVE_ROWS[table], source_id="SYN-other"))
    lines = store.data["sector_facts_lineage"]
    lines.append(
        dict(lines[0], lineage_id="lin_" + table + "_other", source_id="SYN-other")
    )
    store.data["sector_facts_sources"].append(source(source_id="SYN-other"))
    assert_native_refused(store, table, "source_missing")


@pytest.mark.parametrize("table", NATIVE_ROWS)
def test_native_bad_second_source_refuses_all_cells(native_inventory, table):
    first = NATIVE_ROWS[table]
    second = dict(period="2025-02") if table == CUSTOMS else dict(hs_revision="SYN-R2")
    rows = [first, dict(first, **second, source_id="SYN-other")]
    assert_native_refused(native_store(table, *rows), table, "source_missing")


@pytest.mark.parametrize("table", NATIVE_ROWS)
def test_native_checks_other_lineage_tables_too(native_inventory, table):
    store = native_store(table, NATIVE_ROWS[table])
    lines = store.data["sector_facts_lineage"]
    lines.append(dict(lines[0], lineage_id=PRODUCT_REF, table_name=PRODUCT_TABLE))
    assert_native_refused(store, table, "lineage_table_mismatch")


@pytest.mark.parametrize(
    ("table", "field"),
    [
        (BACI_TRADE, "value"),
        (BACI_TRADE, "quantity"),
        (GRAVITY, "distance"),
        (GRAVITY, "gdp_origin"),
        (GRAVITY, "gdp_destination"),
        (CUSTOMS, "weight_kg"),
        (CUSTOMS, "quantity"),
    ],
)
def test_native_unit_unmapped(native_inventory, table, field):
    result = native_result(table, NATIVE_ROWS[table])
    (link,) = result["payload"][table.removeprefix("pub_")]
    assert link["withheld"].get(field) == "trade_unit_unmapped"
    assert [f.unit for f in result["facts"]] == (["qar"] if table == CUSTOMS else [])


# Only the six source identity fields are real. All cells and sources are invented.
BACI_EDITION = (BACI_TRADE, "cepii_baci", "202601", "HS17")
GRAVITY_EDITION = (GRAVITY, "cepii_gravity", "202211", "not_applicable")
REVIEWED_UNITS = {
    (*BACI_EDITION, "value", "thousand USD"): "usd_thousand",
    (*BACI_EDITION, "quantity", "metric tons"): "metric_tons",
    (*GRAVITY_EDITION, "distance", "km"): "kilometres",
    (*GRAVITY_EDITION, "gdp_origin", "current thousands US$"): "usd_current_thousand",
    (
        *GRAVITY_EDITION,
        "gdp_destination",
        "current thousands US$",
    ): "usd_current_thousand",
}


def reviewed_row(key):
    table, source_id, version, revision, field, text = key
    row = dict(
        NATIVE_ROWS[table],
        source_id=source_id,
        source_version=version,
        hs_revision=revision,
    )
    row[field + "_unit"] = text
    return row


def reviewed_result(monkeypatch, table, row):
    # Keep lineage and the selected period valid even for a one-part near miss.
    monkeypatch.setitem(NATIVE_ROWS[table], "source_id", row["source_id"])
    if table != CUSTOMS:
        period = tuple(row[k] for k in ANNUAL_KEY)
        monkeypatch.setitem(NATIVE_PERIODS, table, {period})
    result = native_result(table, row)
    (link,) = result["payload"][table.removeprefix("pub_")]
    return result, link


@pytest.mark.parametrize("key", REVIEWED_UNITS)
def test_public_trade_unit_map_uses_full_reviewed_key(key):
    units = getattr(sf, "PUBLIC_TRADE_UNITS", {})
    assert units.get(key) == REVIEWED_UNITS[key]


@pytest.mark.parametrize(
    "table",
    ["pub_atlas_country_product_year", "pub_atlas_country_partner_product_year"],
)
@pytest.mark.parametrize("measure", ["export_value", "import_value"])
def test_atlas_trade_unit_requires_exact_key(table, measure):
    key = (table, "atlas_complexity", "18", "HS92", measure, "current USD")
    assert sf.PUBLIC_TRADE_UNITS.get(key) == "usd_current"
    for index, other in (
        (0, BACI_TRADE),
        (1, "cepii_baci"),
        (2, "17"),
        (2, 18),
        (3, "HS17"),
        (4, "global_market_share"),
        (5, "current usd"),
        (5, "current  USD"),
        (5, "current USD "),
    ):
        changed = (*key[:index], other, *key[index + 1 :])
        assert sf.PUBLIC_TRADE_UNITS.get(changed) is None


@pytest.mark.parametrize("key", REVIEWED_UNITS)
def test_exact_source_text_maps_and_near_miss_is_unmapped(
    native_inventory, monkeypatch, key
):
    table, _, _, _, field, text = key
    row = reviewed_row(key)
    result, link = reviewed_result(monkeypatch, table, row)
    assert link["withheld"].get(field) is None
    assert [fact.unit for fact in result["facts"]] == [REVIEWED_UNITS[key]]

    def unmapped(changed):
        result, link = reviewed_result(monkeypatch, table, changed)
        assert link["withheld"].get(field) == "trade_unit_unmapped"
        assert result["facts"] == []

    for name in ("source_id", "source_version", "hs_revision"):
        unmapped(row | {name: "SYN-other"})
    for miss in (text[0].swapcase() + text[1:], text + " ", text[:-1] + "X"):
        unmapped(row | {field + "_unit": miss})
    # Table and measure come from the closed request. Vary just the map side.
    for index in (0, 4):
        changed = list(key)
        changed[index] = "SYN-other"
        monkeypatch.setattr(
            sf, "PUBLIC_TRADE_UNITS", {tuple(changed): REVIEWED_UNITS[key]}
        )
        unmapped(row)


@pytest.mark.parametrize("key", REVIEWED_UNITS)
def test_each_mapped_measure_passes_stored_decimal_unchanged(
    native_inventory, monkeypatch, key
):
    table, _, _, _, field, _ = key
    row = reviewed_row(key)
    row[field] = "17.300"
    result, link = reviewed_result(monkeypatch, table, row)
    assert result["status"] == "OK", link["withheld"]
    (fact,) = result["facts"]
    assert fact.unit == REVIEWED_UNITS[key]
    assert fact.value == Decimal(row[field])
    assert repr(fact.value) == repr(Decimal(row[field]))
    assert fact.lineage_ref == "lin_" + table
    assert fact.period == str(row["year"])
    assert link["fact_ids"] == {field: fact.fact_id}


@pytest.mark.parametrize("table", [BACI_TRADE, GRAVITY])
def test_reviewed_measures_keep_distinct_links(native_inventory, monkeypatch, table):
    keys = [key for key in REVIEWED_UNITS if key[0] == table]
    row = reviewed_row(keys[0])
    for *_, field, text in keys:
        row[field + "_unit"] = text
    if table == GRAVITY:
        row["distance"] = "301"
    result, link = reviewed_result(monkeypatch, table, row)
    assert link["withheld"] == {}
    facts = {fact.fact_id: fact for fact in result["facts"]}
    assert len(facts) == len(keys)
    for key in keys:
        field = key[4]
        fact = facts[link["fact_ids"][field]]
        assert fact.unit == REVIEWED_UNITS[key]
        assert repr(fact.value) == repr(Decimal(row[field]))


@pytest.mark.parametrize("key", REVIEWED_UNITS)
def test_native_row_refusals_name_their_reason_and_emit_no_fact(
    native_inventory, monkeypatch, key
):
    monkeypatch.setattr(sf, "PUBLIC_TRADE_UNITS", {}, raising=False)
    result, link = reviewed_result(monkeypatch, key[0], reviewed_row(key))
    assert link["withheld"].get(key[4]) == "trade_unit_unmapped"
    assert result["blocks"][0]["reason_key"] == "trade_unit_unmapped"
    assert result["facts"] == []


@pytest.mark.parametrize("source_id", ["cus_imp_2025", "cus_imp_2019"])
@pytest.mark.parametrize("quantity_unit", ["kg", "SYN-box", None])
def test_customs_weight_and_quantity_stay_unmapped(
    native_inventory, monkeypatch, source_id, quantity_unit
):
    row = dict(NATIVE_ROWS[CUSTOMS], source_id=source_id, quantity_unit=quantity_unit)
    result, link = reviewed_result(monkeypatch, CUSTOMS, row)
    assert link["withheld"] == {
        "weight_kg": "trade_unit_unmapped",
        "quantity": "trade_unit_unmapped",
    }
    assert [fact.unit for fact in result["facts"]] == ["qar"]
    assert not any(key[0] == CUSTOMS for key in getattr(sf, "PUBLIC_TRADE_UNITS", {}))


def test_invalid_annual_decimal_is_withheld(native_inventory, monkeypatch):
    row = reviewed_row((*BACI_EDITION, "value", "thousand USD"))
    row["value"] = "17e3"
    result, link = reviewed_result(monkeypatch, BACI_TRADE, row)
    assert link["withheld"].get("value") == "fact_invalid"
    assert result["facts"] == []


@pytest.mark.parametrize("table", NATIVE_ROWS)
@pytest.mark.parametrize(
    "field",
    [
        "table",
        "query",
        "method",
        "unit",
        "lineage_ref",
        "source_id",
        "source_version",
        "hs_revision",
        "year",
        "period",
        "measures",
    ],
)
def test_native_closed_selection(native_inventory, table, field):
    store = native_store(table, NATIVE_ROWS[table])
    raw = native_request(table)
    raw["native_trade"][field] = "SYN-extra"
    with pytest.raises(ValueError, match=r"^INVALID_ARGUMENT$"):
        sf.sector_facts(store, raw)
    assert store.reads == []


@pytest.mark.parametrize("table", NATIVE_ROWS)
@pytest.mark.parametrize("field", ["topic", "geography"])
def test_native_mismatched_request(native_inventory, table, field):
    store = native_store(table, NATIVE_ROWS[table])
    raw = native_request(table)
    other = GRAVITY if table == CUSTOMS else CUSTOMS
    raw[field] = native_request(other)["topic"] if field == "topic" else "zone:SYN-a"
    with pytest.raises(ValueError, match=r"^INVALID_ARGUMENT$"):
        sf.sector_facts(store, raw)
    assert store.reads == []


@pytest.mark.parametrize("table", NATIVE_ROWS)
def test_native_packaged_unread(table, monkeypatch):
    assert sf.NATIVE_TRADE_INVENTORY is PACKAGED
    assert PACKAGED.get(native_query(table)) is None and sf.NATIVE_TRADE_PERIODS == {}
    monkeypatch.setattr(sf, "NATIVE_TRADE_PERIODS", NATIVE_PERIODS)
    store = SpyStore()
    result = sf.sector_facts(store, native_request(table))
    assert result["blocks"] == [
        dict(block=table.removeprefix("pub_"), status="NO_DATA", fact_ids=[])
    ]
    assert result["facts"] == [] and result["payload"] == {} and store.reads == []


@pytest.mark.parametrize("table", NATIVE_ROWS)
def test_native_no_enabled_period_unread(native_inventory, table, monkeypatch):
    monkeypatch.setattr(sf, "NATIVE_TRADE_PERIODS", {table: set()})
    store = native_store(table, NATIVE_ROWS[table])
    result = sf.sector_facts(store, native_request(table))
    assert result["status"] == "NO_DATA" and store.reads == []
    assert result["facts"] == [] and result["payload"] == {}


@pytest.mark.parametrize(
    ("table", "field"),
    [(table, k) for table, fields in NATIVE_KEYS.items() for k in fields],
)
def test_native_row_outside_selection(native_inventory, table, field):
    changed = {
        "year": 2024,
        "period": "2025-03",
        "origin_iso3": "SYX",
        "hs_revision": "SYN-R3",
    }.get(field, "SYN-other")
    store = native_store(table, NATIVE_ROWS[table] | {field: changed})
    with pytest.raises(ValueError, match=r"^trade_row_outside_request$"):
        sf.sector_facts(store, native_request(table))
    assert store.reads[0] == (native_query(table), NATIVE_CODES[table])


@pytest.mark.parametrize("table", NATIVE_ROWS)
def test_native_empty_read(native_inventory, table):
    result = native_result(table)
    assert result["blocks"][0]["reason_key"] == "trade_coverage_gap"
    assert result["status"] == "NO_DATA" and result["facts"] == []


def test_native_fact_invalid(native_inventory, monkeypatch):
    import eii_core.facts as facts

    monkeypatch.setattr(facts, "QUALIFIER_KEYS", QUALIFIER_KEYS - {"origin"})
    result = native_result(CUSTOMS, NATIVE_ROWS[CUSTOMS])
    assert result["blocks"][0]["reason_key"] == "fact_invalid"
    assert (
        result["facts"] == []
        and "fact_id" not in result["payload"]["customs_import"][0]
    )


@pytest.mark.parametrize(
    ("table", "field"),
    [(BACI_TRADE, "quantity"), (GRAVITY, "gdp_origin"), (CUSTOMS, "value_qar")],
)
def test_native_missing_measure(native_inventory, table, field):
    result = native_result(table, NATIVE_ROWS[table] | {field: None})
    (link,) = result["payload"][table.removeprefix("pub_")]
    assert link["withheld"][field] == "trade_coverage_gap"
    assert result["facts"] == [] and "fact_id" not in link


@settings(max_examples=60, deadline=None)
@given(
    st.sampled_from(tuple(NATIVE_CODES)),
    st.one_of(st.integers(), st.binary(), st.booleans()),
)
def test_native_selector_types(table, wrong):
    store = SpyStore()
    raw = native_request(table)
    for field in NATIVE_CODES[table]:
        with pytest.raises(ValueError, match=r"^INVALID_ARGUMENT$"):
            sf.sector_facts(store, native_request(table, **{field: wrong}))
    for change in (
        dict(topic="licences"),
        dict(geography="zone:SYN-a"),
        dict(native_trade=None),
    ):
        with pytest.raises(ValueError, match=r"^INVALID_ARGUMENT$"):
            sf.sector_facts(store, raw | change)
    assert store.reads == []


@pytest.mark.parametrize(
    ("table", "field"),
    [(table, k) for table, codes in NATIVE_CODES.items() for k in codes],
)
def test_native_malformed_code(native_inventory, table, field):
    store = native_store(table, NATIVE_ROWS[table])
    for code in ("", NATIVE_CODES[table][field] + " "):
        with pytest.raises(ValueError, match=r"^INVALID_ARGUMENT$"):
            sf.sector_facts(store, native_request(table, **{field: code}))
        assert store.reads == []
