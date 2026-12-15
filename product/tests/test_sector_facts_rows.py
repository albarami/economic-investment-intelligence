"""Exact boundary contracts for the sector-facts campaign survivors."""

from decimal import Decimal
from typing import Any
from uuid import UUID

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
from product.tests.test_fact_builder_rows import builder_inputs

from eii_core.calc import reliability
from eii_product.store import QueryResult
from eii_product.tools import sector_facts as module
from eii_product.tools.fact_builder import build_calculated

# The complete caveat list build_calculated emits for a C1 density fact.
DENSITY_CAVEATS = [
    "calculated",
    "licence_activity_not_firm",
    "snapshot_may_2025",
]


def unchecked(value: Any) -> Any:
    return value


def run(topic, data, **changes):
    with release_store(with_lineage(data)) as store:
        return module.sector_facts(
            store,
            dict(
                activity="SYN-restaurant",
                topic=topic,
                geography="municipality:SYN-local",
                **changes,
            ),
        )


def empty(name, **extra):
    return dict(block=name, status="NO_DATA", fact_ids=[], **extra)


def block_fact(result, name):
    blocks = {block["block"]: block for block in result["blocks"]}
    fact_id = blocks[name]["fact_ids"][0]
    return next(fact for fact in result["facts"] if fact.fact_id == fact_id)


def national_activity_count(data):
    """The licence_activity read's stored count, the national density's own count."""
    with release_store(with_lineage(data)) as store:
        rows = module._read(store, "licence_activity", activity="SYN-restaurant")
    assert len(rows) == 1
    count = rows[0]["active_count"]
    assert type(count) is int
    return count


def local_output(result):
    """Local blocks and facts, leaving the national density block out."""
    national_ids: set[str] = set()
    blocks = []
    for block in result["blocks"]:
        if block["block"] == "national_density":
            national_ids.update(block["fact_ids"])
        else:
            blocks.append(block)
    facts = [
        (
            fact.fact_id,
            fact.value,
            fact.reliability,
            tuple(fact.caveat_keys),
            fact.geography,
            fact.period,
            fact.label_en,
        )
        for fact in result["facts"]
        if fact.fact_id not in national_ids
        and not (
            fact.label_en == "Licence density"
            and fact.geography == {"kind": "national"}
        )
    ]
    return blocks, facts


def assert_national_withheld(result, baseline):
    blocks = {block["block"]: block for block in result["blocks"]}
    assert blocks["national_density"] == empty(
        "national_density", reason_key="operation_failed"
    )
    assert not any(
        fact.label_en == "Licence density" and fact.geography == {"kind": "national"}
        for fact in result["facts"]
    )
    assert local_output(result) == local_output(baseline)


def refusal(action, expected):
    with pytest.raises(ValueError) as caught:
        action()
    assert str(caught.value) == expected


@pytest.mark.parametrize("row", [(), (1, 2)])
def test_read_requires_exact_row_width(row):
    class Store:
        def fetch(self, query, params):
            return QueryResult(("value",), (row,))

    with pytest.raises(ValueError):
        module._read(unchecked(Store()), "licence_local")


@pytest.mark.parametrize(
    "plant,message",
    [
        ("lineage", "lineage_missing"),
        ("source", "source_missing"),
        ("number", "number_required"),
    ],
)
def test_measure_refusal_messages(plant, message):
    with release_store(with_lineage(licence_rows())) as store:
        ctx = module.Context(
            store,
            module.Inputs(activity="SYN-a", topic="licences", geography="national"),
        )
        row = dict(period="2025", value=12, source_id="SYN-pub_licence_active")
        if plant == "lineage":
            ctx.chains["lin_pub_licence_active"] = ([], [])
        elif plant == "source":
            row["source_id"] = "SYN-missing"
        else:
            row["value"] = "12"
        refusal(
            lambda: ctx.measure(
                row, "pub_licence_active", "value", "count", "national"
            ),
            message,
        )


def test_block_drops_fact_without_cached_chain():
    result, kwargs = builder_inputs()
    fact = build_calculated(result, **kwargs)
    assert fact is not None
    with release_store({}) as store:
        ctx = module.Context(
            store,
            module.Inputs(activity="SYN-a", topic="licences", geography="national"),
        )
        ctx.block("SYN-block", [fact])
    assert ctx.blocks == [{**empty("SYN-block"), "reason_key": "lineage_missing"}]
    assert ctx.facts == {}


@pytest.mark.parametrize(
    "plant,block",
    [("missing", "licences"), ("duplicate", "licences"), ("invalid", "quotient")],
)
def test_licence_failure_blocks(plant, block):
    data = licence_rows()
    if plant == "missing":
        data["pub_licence_active"] = []
    elif plant == "duplicate":
        data["pub_licence_active"].append(
            dict(data["pub_licence_active"][0], period="2025-04")
        )
    else:
        data["pub_licence_active"][0]["active_count"] = -1
    result = run("licences", data)
    assert result["blocks"] == [empty("national_density"), empty(block)]


@pytest.mark.parametrize("count", [4, 10])
def test_licence_count_reliability_and_density_caveats(count):
    data = licence_rows()
    data["pub_licence_active"][0]["active_count"] = count
    result = run("licences", data)
    blocks = {b["block"]: b for b in result["blocks"]}
    assert blocks["national_density"]["status"] == "OK"
    assert len(blocks["national_density"]["fact_ids"]) == 1
    national = next(
        fact
        for fact in result["facts"]
        if fact.fact_id == blocks["national_density"]["fact_ids"][0]
    )
    assert national.geography == {"kind": "national"}
    assert national.label_en == "Licence density"
    assert blocks["density"]["status"] == "OK"
    local_ids = set(blocks["density"]["fact_ids"])
    if blocks["quotient"]["status"] == "OK":
        local_ids.update(blocks["quotient"]["fact_ids"])
    if "licence_count" in blocks and blocks["licence_count"]["status"] == "OK":
        local_ids.update(blocks["licence_count"]["fact_ids"])
    assert local_ids
    assert all(
        fact.reliability == "low_count"
        for fact in result["facts"]
        if fact.fact_id in local_ids
    )
    assert national.reliability == reliability(national_activity_count(data))
    assert block_fact(result, "density").caveat_keys == DENSITY_CAVEATS
    assert national.caveat_keys == DENSITY_CAVEATS
    if count == 4:
        assert blocks["quotient"] == empty("quotient", reason_key="too_few_licences")
        assert blocks["licence_count"]["status"] == "OK"
    else:
        assert blocks["quotient"]["status"] == "OK"


def cloned(data):
    return {table: [dict(row) for row in rows] for table, rows in data.items()}


def national_control(data):
    """The base read's invented key. A release municipality is never named this."""
    copied = cloned(data)
    copied["pub_population_municipality"].append(
        dict(
            municipality_code="national",
            period="2025",
            indicator="residents",
            value=3219982,
            unit="persons",
            source_id="SYN-pub_population_municipality",
        )
    )
    return copied


def test_missing_municipality_resident_row_withholds_national_density():
    """One licence-frame municipality absent. The old national key must not fill it."""
    baseline = licence_rows()
    data = cloned(baseline)
    data["pub_population_municipality"] = [
        row
        for row in data["pub_population_municipality"]
        if row["municipality_code"] != "SYN-elsewhere"
    ]
    assert any(
        row["municipality_code"] == "SYN-local"
        for row in data["pub_population_municipality"]
    )
    assert_national_withheld(
        run("licences", national_control(data)), run("licences", baseline)
    )
    assert_national_withheld(run("licences", data), run("licences", baseline))


def test_duplicate_municipality_resident_row_withholds_national_density():
    baseline = licence_rows()
    data = cloned(baseline)
    elsewhere = [
        row
        for row in data["pub_population_municipality"]
        if row["municipality_code"] == "SYN-elsewhere"
    ]
    assert len(elsewhere) == 1
    data["pub_population_municipality"].append(dict(elsewhere[0]))
    assert_national_withheld(
        run("licences", national_control(data)), run("licences", baseline)
    )
    assert_national_withheld(run("licences", data), run("licences", baseline))


def test_zero_resident_total_withholds_national_density():
    """A zero sum of municipality residents is a non-positive denominator.

    Every stored resident value is zero, so the local density row is zero too.
    The quotient does not read residents and stays the healthy card's quotient.
    """
    baseline = run("licences", licence_rows())
    data = cloned(licence_rows())
    for row in data["pub_population_municipality"]:
        row["value"] = 0
    controlled = run("licences", national_control(data))
    blocks = {block["block"]: block for block in controlled["blocks"]}
    assert blocks["national_density"] == empty(
        "national_density", reason_key="operation_failed"
    )
    assert not any(
        fact.label_en == "Licence density" and fact.geography == {"kind": "national"}
        for fact in controlled["facts"]
    )
    bare = run("licences", data)
    bare_blocks = {block["block"]: block for block in bare["blocks"]}
    assert bare_blocks["national_density"] == empty(
        "national_density", reason_key="operation_failed"
    )
    assert not any(
        fact.label_en == "Licence density" and fact.geography == {"kind": "national"}
        for fact in bare["facts"]
    )
    base_blocks = {block["block"]: block for block in baseline["blocks"]}
    assert bare_blocks["quotient"] == base_blocks["quotient"]
    assert bare_blocks["national_density"].get("reason_key") == "operation_failed"
    assert bare_blocks["density"].get("reason_key") == "operation_failed"


def test_wrong_period_municipality_resident_row_withholds_national_density():
    baseline = licence_rows()
    data = cloned(baseline)
    seen = 0
    for row in data["pub_population_municipality"]:
        if row["municipality_code"] == "SYN-elsewhere":
            row["period"] = "2024"
            seen += 1
    assert seen == 1
    assert_national_withheld(
        run("licences", national_control(data)), run("licences", baseline)
    )
    assert_national_withheld(run("licences", data), run("licences", baseline))


def zero_licence_municipality(data):
    """One 2025-05 licence row of count zero for a municipality the residents rows omit."""
    copied = cloned(data)
    copied["pub_licence_active"].append(
        dict(
            municipality_code="SYN-frame",
            activity_code="SYN-restaurant",
            period="2025-05",
            active_count=0,
            source_id="SYN-pub_licence_active",
        )
    )
    return copied


def test_zero_count_licence_municipality_without_residents_withholds_national_density():
    """A licence-frame municipality of count zero and no residents row withholds the fact."""
    baseline = licence_rows()
    data = zero_licence_municipality(baseline)
    assert not any(
        row["municipality_code"] == "SYN-frame"
        for row in data["pub_population_municipality"]
    )
    assert any(
        row["municipality_code"] == "SYN-frame" and row["active_count"] == 0
        for row in data["pub_licence_active"]
    )
    assert_national_withheld(run("licences", data), run("licences", baseline))


def test_zero_count_licence_municipality_with_residents_keeps_the_national_fact(
    monkeypatch,
):
    """The same municipality with a residents row leaves the national fact present.

    The residents value is the fixture's stated local count, document 07's
    111,282. The national pair is then no longer the two-municipality worked
    example, so the test names no density.
    """
    import eii_core.calc as calc
    from eii_core.calc.facts import CalculationFact

    baseline = licence_rows()
    data = zero_licence_municipality(baseline)
    stated = next(
        row
        for row in data["pub_population_municipality"]
        if row["municipality_code"] == "SYN-local"
    )
    data["pub_population_municipality"].append(
        dict(stated, municipality_code="SYN-frame")
    )
    seen: list[CalculationFact] = []
    real = calc.licence_density

    def spy(licences, population):
        fact = real(licences, population)
        seen.append(fact)
        return fact

    monkeypatch.setattr(calc, "licence_density", spy)
    result = run("licences", data)
    national = [fact for fact in seen if fact.geography == "national"]
    assert len(national) == 1
    assert {source.table for source in national[0].sources} == {
        "pub_licence_active",
        "pub_population_municipality",
    }
    emitted = [
        fact
        for fact in result["facts"]
        if fact.label_en == "Licence density" and fact.geography == {"kind": "national"}
    ]
    assert len(emitted) == 1
    assert emitted[0].lineage_ref == "lin_pub_licence_active_density"
    blocks = {block["block"]: block for block in result["blocks"]}
    assert blocks["national_density"]["status"] == "OK"
    assert blocks["national_density"]["fact_ids"] == [emitted[0].fact_id]
    assert local_output(result) == local_output(run("licences", baseline))


def test_selected_municipality_count_does_not_change_national_reliability():
    """National reliability follows the national activity count, not the local cell."""
    baseline_data = licence_rows()
    changed_data = licence_rows()
    for row in changed_data["pub_licence_active"]:
        if (
            row["municipality_code"] == "SYN-local"
            and row["activity_code"] == "SYN-restaurant"
        ):
            # The same low count the local-reliability case already uses.
            row["active_count"] = 4
    baseline = run("licences", baseline_data)
    changed = run("licences", changed_data)
    assert (
        block_fact(baseline, "national_density").reliability
        == block_fact(changed, "national_density").reliability
    )
    assert block_fact(changed, "density").reliability == "low_count"
    local_count = next(
        row["active_count"]
        for row in baseline_data["pub_licence_active"]
        if row["municipality_code"] == "SYN-local"
        and row["activity_code"] == "SYN-restaurant"
    )
    assert block_fact(baseline, "density").reliability == reliability(local_count)


def test_local_density_caveat_list():
    result = run("licences", licence_rows())
    assert block_fact(result, "density").caveat_keys == DENSITY_CAVEATS


def test_national_density_caveat_list():
    result = run("licences", licence_rows())
    fact = block_fact(result, "national_density")
    assert fact.geography == {"kind": "national"}
    assert fact.caveat_keys == DENSITY_CAVEATS


def test_national_density_withholds_when_the_licence_snapshot_changes():
    data = licence_rows()
    for row in data["pub_licence_active"]:
        row["period"] = "2024-05"
    result = run("licences", data)
    blocks = {block["block"]: block for block in result["blocks"]}
    assert blocks["national_density"] == empty("national_density")


@pytest.mark.parametrize("plant", ["missing", "duplicate", "stock_year"])
def test_density_requires_one_resident_row_and_snapshot(plant):
    data = licence_rows()
    if plant == "missing":
        data["pub_population_municipality"] = []
    elif plant == "duplicate":
        data["pub_population_municipality"].append(
            dict(data["pub_population_municipality"][0])
        )
    else:
        for row in data["pub_licence_active"]:
            row["period"] = "2024-05"
    result = run("licences", data)
    assert empty("density") in result["blocks"]


def test_envelope_exact_fields():
    result = run("market_context", fixed_rows())
    assert set(result) == {
        "tool",
        "call_id",
        "release_id",
        "engine",
        "status",
        "blocks",
        "facts",
        "payload",
        "caveat_keys",
    }
    assert result["tool"] == "sector_facts"
    assert result["release_id"] == IDENTITY
    assert result["engine"] == "embedded"
    assert result["caveat_keys"] == []
    assert str(UUID(result["call_id"], version=4)) == result["call_id"]


@pytest.mark.parametrize(
    "change",
    [
        dict(activity="!"),
        dict(geography="!"),
        dict(
            topic="churn", scenario_inputs=dict(monthly_rent=1, seats=1, average_bill=1)
        ),
    ],
)
def test_full_invalid_argument_refusal(change):
    with release_store({}) as store:
        args = dict(activity="SYN-a", topic="licences", geography="national")
        args.update(change)
        refusal(
            lambda: module.sector_facts(store, args),
            "scenario" if "scenario_inputs" in change else next(iter(change)),
        )


def test_repository_search_fails_loudly(tmp_path):
    with pytest.raises(FileNotFoundError):
        repository_path("SYN-missing-file", tmp_path / "tests" / "test.py")


@pytest.mark.parametrize(
    "topic,blocks",
    [
        ("employer_scale", ["employer_scale", "census"]),
        ("market_context", ["market_context"]),
        ("visitor_markets", ["hotels", "visitors"]),
    ],
)
def test_fixed_qualifiers_and_caveats(monkeypatch, topic, blocks):
    original = module.build_published
    seen = {}

    def record(**arguments):
        fact = original(**arguments)
        assert fact is not None
        seen[fact.fact_id] = (arguments["metric_key"], arguments["qualifiers"])
        return fact

    monkeypatch.setattr(module, "build_published", record)
    result = run(topic, fixed_rows())
    assert [b["block"] for b in result["blocks"]] == blocks
    specs = {
        "Employees": (
            "employees",
            {
                "table_code": "SYN-size",
                "indicator": "employees",
                "size_class": "s01_09",
            },
        ),
        "Size class": (
            "size_class",
            {
                "table_code": "SYN-size",
                "indicator": "employees",
                "size_class": "s01_09",
            },
        ),
        "Establishments": ("establishments", {"indicator": "establishments"}),
        "Purchases": (
            "purchases",
            {"indicator": "purchases", "trade_type": "SYN-restaurant"},
        ),
        "Sales": ("sales", {"indicator": "sales", "trade_type": "SYN-restaurant"}),
        "Facilities": ("facilities", {"facility_type": "SYN-hotel"}),
        "Arrivals": (
            "arrivals",
            {
                "table_code": "SYN-visitors",
                "indicator": "arrivals",
                "nationality_group": "SYN-group",
                "breakdown_key": "SYN-all",
            },
        ),
        "Guests": (
            "guests",
            {
                "table_code": "SYN-visitors",
                "indicator": "guests",
                "nationality_group": "SYN-group",
                "breakdown_key": "SYN-all",
            },
        ),
    }
    for fact in result["facts"]:
        metric, qualifiers = specs[fact.label_en]
        assert seen[fact.fact_id] == (
            metric,
            dict(qualifiers, activity="SYN-restaurant"),
        )
        assert fact.caveat_keys == (
            ["dated_census"] if fact.label_en == "Establishments" else []
        )


@pytest.mark.parametrize("plant", ["source", "unit"])
def test_fixed_invalid_row_does_not_drop_later_row(plant):
    data = fixed_rows()
    row = data["pub_trade_wr"][0]
    row["source_id" if plant == "source" else "unit"] = "SYN-unknown"
    result = run("market_context", data)
    # The second stored row is 41.73 QAR; no calculation or conversion.
    assert [(f.label_en, f.value) for f in result["facts"]] == [
        ("Sales", Decimal("41.73"))
    ]


@pytest.mark.parametrize("plant", ["outside_period", "missing_cell"])
def test_pay_failure_block(monkeypatch, plant):
    data = pay_rows()
    if plant == "missing_cell":
        data["pub_wage_table"] = [
            r for r in data["pub_wage_table"] if r["indicator"] != "paid_workers"
        ]
    else:
        original = module._read

        def read(store, name, **params):
            rows = original(store, name, **params)
            return [dict(rows[0], period="2019")] if name == "wages" else rows

        monkeypatch.setattr(module, "_read", read)
    assert run("pay_decomposition", data)["blocks"] == [empty("pay_decomposition")]


@pytest.mark.parametrize(
    "topic,builder,names,caveats,qualifiers",
    [
        (
            "pay_decomposition",
            pay_rows,
            ["pay_decomposition"],
            ["calculated", "named_table", "composition_not_wages"],
            {"table_code": "wage_occ"},
        ),
        (
            "zone_momentum",
            utility_rows,
            [
                "national_momentum",
                "zone_momentum",
                "zone_momentum",
                "zone_momentum",
                "zone_momentum",
                "zone_momentum",
            ],
            ["calculated", "activity_proxy_not_population"],
            {"utility": "electricity"},
        ),
        (
            "unit_economics",
            norm_rows,
            [
                "unit_economics",
                "unit_economics",
                "unit_economics",
                "unit_economics",
                "unit_economics",
                "scenario",
            ],
            ["calculated", "national_average", "world_cup_year"],
            {"activity": "SYN-restaurant"},
        ),
    ],
)
def test_calculation_metadata(monkeypatch, topic, builder, names, caveats, qualifiers):
    original = module.build_calculated
    seen = []

    def spy(result, **kwargs):
        assert kwargs["qualifiers"] == qualifiers
        fact = original(result, **kwargs)
        assert fact is not None
        assert fact.caveat_keys == caveats
        seen.append(fact.fact_id)
        return fact

    monkeypatch.setattr(module, "build_calculated", spy)
    result = run(topic, builder())
    assert seen
    assert [b["block"] for b in result["blocks"]] == names


def test_momentum_failure_block():
    data = utility_rows()
    data["pub_zone_utility"][0]["partial_year"] = True
    assert run("zone_momentum", data)["blocks"] == [empty("zone_momentum")]


@pytest.mark.parametrize("plant", ["employees", "unit"])
def test_norm_failure_continues_to_later_years(plant):
    data = norm_rows()
    rows = data["pub_sector_accounts"]
    if plant == "employees":
        data["pub_sector_accounts"] = [
            r
            for r in rows
            if not (r["period"] == "2018" and r["indicator"].startswith("employees:"))
        ]
    else:
        next(
            r
            for r in rows
            if r["period"] == "2018" and r["indicator"] == "compensation"
        )["unit"] = "count"
    result = run("unit_economics", data)
    assert result["blocks"][0] == {
        **empty("unit_economics"),
        "reason_key": "missing_input" if plant == "employees" else "unit mismatch",
    }
    assert [b["block"] for b in result["blocks"]] == ["unit_economics"] * 5 + [
        "scenario"
    ]
    assert {f.period for f in result["facts"]} == {"2019", "2020", "2021", "2022"}


def test_norm_missing_component_keeps_other_components():
    data = norm_rows()
    data["pub_sector_accounts"] = [
        r
        for r in data["pub_sector_accounts"]
        if r["indicator"] != "intermediate_goods:Food%20Stuff"
    ]
    result = run("unit_economics", data)
    assert len(result["facts"]) == 30  # Five years times six retained metrics.
    assert all(b["status"] == "OK" for b in result["blocks"][:-1])
    assert not any(f.label_en == "Food share" for f in result["facts"])


def test_norm_out_of_scope_block():
    assert run("unit_economics", {})["blocks"] == [
        dict(block="unit_economics", status="OUT_OF_SCOPE", fact_ids=[]),
        empty("scenario"),
    ]


def test_churn_exact_metadata(monkeypatch):
    original = module.build_calculated
    seen = []

    def spy(result, **kwargs):
        assert kwargs["lineage_ref"] == (
            "lin_pub_licence_active_churn"
            if result.metric_key == "active_count"
            else "lin_pub_licence_cancelled_churn"
        )
        if result.metric_key in {"undated_count", "bulk_share"}:
            assert kwargs["qualifiers"] == {}
        else:
            if result.metric_key != "active_count":
                assert result.base_period == "2025-05"
                assert result.period in {
                    "2015",
                    "2016",
                    "2017",
                    "2018",
                    "2019",
                    "2020",
                    "2021",
                    "2022",
                    "2023",
                    "2024",
                }
        seen.append(result.metric_key)
        return original(result, **kwargs)

    monkeypatch.setattr(module, "build_calculated", spy)
    result = run("churn", churn_rows())
    assert seen
    assert result["blocks"][-1]["block"] == "churn_national"
    flags = [f for f in result["facts"] if f.unit == "calendar_month"]
    assert flags
    assert all(f.caveat_keys == ["calculated"] for f in flags)


def test_churn_interval_block_names():
    data = churn_rows()
    data["pub_licence_active"][0]["active_count"] = 1
    result = run("churn", data)
    assert (
        empty("churn_2024_including_interval", reason_key="not_coverable")
        in result["blocks"]
    )


def test_churn_bad_measure_continues_all_years():
    data = churn_rows()
    data["pub_licence_active"][0]["active_count"] = -1
    result = run("churn", data)
    assert [b for b in result["blocks"] if b["block"] != "bulk_months"] == [
        empty("churn_" + year)
        for year in [
            "2015",
            "2016",
            "2017",
            "2018",
            "2019",
            "2020",
            "2021",
            "2022",
            "2023",
            "2024",
        ]
    ]


def test_churn_full_refusal_message(monkeypatch):
    original = module._read

    def read(store, name, **params):
        if name == "churn_local":
            return [dict(period="UNDATED")]
        return original(store, name, **params)

    monkeypatch.setattr(module, "_read", read)
    refusal(lambda: run("churn", churn_rows()), "churn_month_outside_request")


def test_internal_unit_refusal_text():
    import sys

    from eii_core.calc.facts import MeasureMismatch

    data = norm_rows()
    for row in data["pub_sector_accounts"]:
        if row["indicator"] == "compensation":
            row["unit"] = "count"
    messages = set()

    def trace(frame, event, arg):
        if event == "exception" and isinstance(arg[1], MeasureMismatch):
            messages.add(str(arg[1]))
        return trace

    previous = sys.gettrace()
    try:
        sys.settrace(trace)
        run("unit_economics", data)
    finally:
        sys.settrace(previous)
    assert messages == {"unit mismatch"}


@pytest.mark.parametrize(
    "change,message",
    [
        (dict(activity="!"), "activity"),
        (dict(geography="!"), "geography"),
        (
            dict(scenario_inputs=dict(monthly_rent=1, seats=1, average_bill=1)),
            "scenario",
        ),
    ],
)
def test_validation_exception_context(change, message):
    with release_store({}) as store:
        args = dict(activity="SYN-a", topic="licences", geography="national")
        args.update(change)
        with pytest.raises(ValueError) as caught:
            module.sector_facts(store, args)
        assert str(caught.value) == message
        assert str(caught.value.__context__) == message
