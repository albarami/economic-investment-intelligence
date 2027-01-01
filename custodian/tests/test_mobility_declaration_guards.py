"""Exact pre-panel totals and closed refusals on invented movement anchors."""

import hashlib
import json
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
import yaml
from custodian.tests.mobility_fixtures import (
    GROUPS,
    ZONE_A,
    ages,
    chain,
    genders,
    nationality,
)
from custodian.tests.repository_root import repository_root
from custodian.tests.test_mobility_declarations import (
    arrivals_chain,
    context,
    international_mechanism,
)
from custodian.tests.test_mobility_door import _refused
from custodian.tests.test_mobility_first_half import _plain_largest_remainder
from hypothesis import example, given
from hypothesis import strategies as st

from eii_custodian.mobility.declarations import (
    declare_international_visitors,
    declare_movement_age_split,
    declare_movement_gender_split,
    declare_movement_nationality_split,
)
from eii_custodian.mobility.inputs import (
    ANCHOR_ROLE,
    ANCHOR_SOURCE_IDS,
    ARRIVALS_DATASETS,
    ARRIVALS_ROLE,
    ARRIVALS_SOURCE_ID,
    admit_anchor,
    admit_arrivals_anchor,
)
from eii_custodian.mobility.models import (
    COUNT_QUANTUM,
    AgeCount,
    ArrivalsAnchor,
    MobilityRefusal,
)
from eii_custodian.publicdata.fetch.registry import load_registry

CALLER = "person-qx7"
MISSING = "MISSING_DECLARATIONS"
METHOD = "MISSING_METHOD"


def _payload(source, **fields):
    body = json.dumps({**json.loads(source.payload), **fields}).encode()
    return replace(source, payload=body, sha256=hashlib.sha256(body).hexdigest())


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("source_id", CALLER, MISSING),
        ("publisher", "", "missing_provenance"),
        ("dataset", " ", "missing_provenance"),
        ("payload", CALLER, "missing_provenance"),
        ("sha256", CALLER, "lineage_altered"),
    ],
)
def test_arrival_chain(field, value, reason):
    source = replace(arrivals_chain(), **{field: value})
    _refused(reason, lambda: admit_arrivals_anchor(source))


def test_arrival_person_row():
    _refused("person_row", lambda: admit_arrivals_anchor({"person_id": CALLER}))


def test_arrival_duplicate_member():
    source = arrivals_chain()
    body = b'{"period":"person-qx7",' + source.payload[1:]
    duplicate = replace(source, payload=body, sha256=hashlib.sha256(body).hexdigest())
    _refused("input_unparsable", lambda: admit_arrivals_anchor(duplicate))


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("worker_id", CALLER, MISSING),
        ("unit", "persons", METHOD),
        ("table", "", MISSING),
        ("period", " ", MISSING),
        ("period_start", "2026-02-01", MISSING),
        ("period_end", CALLER, MISSING),
        ("categories", [], MISSING),
        ("categories", [{"category": "a", "count": "1"}] * 2, MISSING),
    ],
)
def test_arrival_table(field, value, reason):
    source = _payload(arrivals_chain(), **{field: value})
    _refused(reason, lambda: admit_arrivals_anchor(source))


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("person_id", CALLER, MISSING),
        ("category", "", MISSING),
        ("count", 1, MISSING),
        ("count", CALLER, MISSING),
        ("count", "-1", MISSING),
        ("count", "NaN", MISSING),
        ("count", "1e9999999", "negative_count"),
    ],
)
def test_arrival_category(field, value, reason):
    row = {"category": "a", "count": "1", field: value}
    source = _payload(arrivals_chain(), categories=[row])
    _refused(reason, lambda: admit_arrivals_anchor(source))


def test_arrival_total_keeps_all_places():
    small = {"category": "a", "count": "1e-30"}
    large = {"category": "b", "count": "1"}
    source = _payload(arrivals_chain(), categories=[small, large])
    assert admit_arrivals_anchor(source).total == Decimal("1." + "0" * 29 + "1")


@given(
    counts=st.lists(st.integers(0, 10**6), min_size=8, max_size=8),
    units=st.integers(1, 10**14 - 1),
    order=st.permutations(range(8)),
)
@example(counts=[0, 0, 1, 0, 0, 0, 0, 0], units=1, order=list(reversed(range(8))))
def test_total_and_only_declared_ties(counts, units, order):
    # One positive count even when every draw is zero. The example ties 15-24 and other.
    rows = tuple(
        replace(row, count=Decimal(counts[i] + (i == 0)))
        for i, row in enumerate(ages())
    )
    total = Decimal(units) * COUNT_QUANTUM
    ctx = replace(context(), total=total)
    declared = declare_movement_age_split(chain(rows), ctx)
    shuffled = declare_movement_age_split(chain(tuple(rows[i] for i in order)), ctx)
    assert shuffled.weights == declared.weights
    assert shuffled.expected() == declared.expected()
    # Change the declaration order itself. The exhaustive oracle awards tied
    # remainders in that order, regardless of source order.
    for weights in declared.weights, tuple(reversed(declared.weights)):
        parts = replace(declared, weights=weights).expected()
        assert sum(count for _, count in parts) == total
        assert parts == _plain_largest_remainder(total, weights, COUNT_QUANTUM)


def test_age_uses_only_the_declared_municipality():
    elsewhere = "muni-south"
    rows = (*ages(), AgeCount("0-14", Decimal(3), elsewhere))
    source = chain(rows)
    ctx = replace(context(), geography=elsewhere)
    assert declare_movement_age_split(source, ctx).expected() == (("other", ctx.total),)
    assert (
        declare_movement_age_split(source, context()).expected()
        == declare_movement_age_split(chain(), context()).expected()
    )


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("period", "", MISSING),
        ("geography", {"person_id": CALLER}, "input_shape"),
        ("dimensions", [], "FIT_RECORD_JOIN_FORBIDDEN"),
        ("mechanism", CALLER, METHOD),
        ("flow", 0, METHOD),
        ("total", Decimal(0), "FIT_UNDEFINED"),
        ("total", Decimal("NaN"), "FIT_UNDEFINED"),
        ("total", Decimal("0.015"), "FIT_UNDEFINED"),
        ("total", Decimal("1e12"), "negative_count"),
    ],
)
def test_context(field, value, reason):
    ctx = replace(context(), **{field: value})
    _refused(reason, lambda: declare_movement_age_split(chain(), ctx))


def test_person_in_place_of_context():
    row = {"person_id": CALLER}
    _refused("person_row", lambda: declare_movement_age_split(chain(), row))


def test_gender_rejects_a_person():
    row = {"person_id": CALLER}
    _refused("person_row", lambda: declare_movement_gender_split(row, context()))


def test_panel_denominator_must_be_positive():
    declared = declare_movement_age_split(chain(), context())
    _refused("FIT_UNDEFINED", lambda: declared.project(Decimal(1), 0))


def test_population_source_cannot_retain_a_record_table():
    source = _payload(chain(), employment=[{"worker_id": CALLER}])
    _refused("joining_key", lambda: declare_movement_age_split(source, context()))


def test_gender_requires_both_categories_in_the_municipality():
    one = chain(gender_rows=genders()[:1])
    _refused(MISSING, lambda: declare_movement_gender_split(one, context()))


def test_no_other_municipality_fallback():
    ctx = replace(context(), geography="muni-absent")
    _refused(MISSING, lambda: declare_movement_gender_split(chain(), ctx))


def test_exact_simulated_thirds_have_no_public_target():
    a, b = nationality((ZONE_A,))
    rows = (replace(a, count=Decimal(1)), replace(b, count=Decimal(2)))
    parts = {"resident": {ZONE_A: Decimal(1)}}
    for ordered in rows, rows[::-1]:
        declared = declare_movement_nationality_split(
            ordered, parts, context(total="1"), groups=GROUPS
        )
        assert declared.source is None
        assert declared.expected() == (
            (a.group, Fraction(1, 3)),
            (b.group, Fraction(2, 3)),
        )
        assert sum(count for _, count in declared.expected()) == declared.context.total


@pytest.mark.parametrize(
    ("fault", "reason"),
    [
        ("person", "person_row"),
        ("worker_key", "joining_key"),
        ("record_table", "FIT_RECORD_JOIN_FORBIDDEN"),
        ("unknown_group", "nationality_not_in_list"),
        ("duplicate_group", "nationality_not_in_list"),
        ("reserved_group", "nationality_not_in_list"),
        ("not_text", "nationality_not_in_list"),
        ("duplicate_margin", "missing_nationality_margin"),
        ("negative", "negative_count"),
        ("total", "FIT_EXACT_MISMATCH"),
        ("visitor", METHOD),
    ],
)
def test_simulated_contributors(fault, reason):
    rows = nationality((ZONE_A,))
    groups = GROUPS
    ctx = context()
    parts = {"resident": {ZONE_A: ctx.total}}
    if fault == "person":
        rows = ({"person_id": CALLER},)
    elif fault == "worker_key":
        parts["worker_id"] = {CALLER: Decimal(1)}
    elif fault == "record_table":
        ctx = replace(ctx, table="employment")
    elif fault == "unknown_group":
        rows = (replace(rows[0], group=CALLER), rows[1])
    elif fault == "duplicate_group":
        groups = (*groups, groups[0])
    elif fault == "reserved_group":
        groups = (*groups, "other")
    elif fault == "not_text":
        groups = (*groups, {"person_id": CALLER})
    elif fault == "duplicate_margin":
        rows = (*rows, rows[0])
    elif fault == "negative":
        rows = (replace(rows[0], count=Decimal(-1)), rows[1])
    elif fault == "total":
        ctx = context(total="101")
    elif fault == "visitor":
        parts = {"visitor": {ZONE_A: ctx.total}}
    _refused(
        reason,
        lambda: declare_movement_nationality_split(rows, parts, ctx, groups=groups),
    )


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("bounds", (Decimal(1),)),
        ("bounds", (Decimal(-1), Decimal(3))),
        ("value", Decimal("Infinity")),
        ("value", "person-qx7"),
        ("sweep", None),
        ("sweep", (Decimal(1), Decimal(3))),
        ("sweep", tuple(map(Decimal, (1, 2, 3, 4)))),
    ],
)
def test_assumption_range_and_sweep(field, value):
    param = replace(international_mechanism().duration, **{field: value})
    _refused(MISSING, param.checked)


@pytest.mark.parametrize(
    ("fault", "reason"),
    [
        ("anchor_type", "person_row"),
        ("mechanism_type", "person_row"),
        ("altered", "lineage_altered"),
        ("no_share", MISSING),
        ("share_range", MISSING),
        ("no_trips", METHOD),
        ("hidden_person", "person_row"),
        ("excess", "FIT_EXACT_MISMATCH"),
    ],
)
def test_international_inputs(fault, reason):
    flow = fault == "no_trips"
    anchor = admit_arrivals_anchor(arrivals_chain())
    ctx = replace(context(flow=flow), period=anchor.period)
    method = international_mechanism(flow=flow)
    if fault == "anchor_type":
        anchor = {"person_id": CALLER}
    elif fault == "mechanism_type":
        method = {"person_id": CALLER}
    elif fault == "altered":
        anchor = replace(anchor, table=CALLER)
    elif fault == "no_share":
        method = replace(method, cell_share=None)
    elif fault == "share_range":
        share = replace(
            method.cell_share,
            bounds=(Decimal(0), Decimal(2)),
            sweep=tuple(map(Decimal, (0, 1, 2))),
        )
        method = replace(method, cell_share=share)
    elif fault == "no_trips":
        method = replace(method, trips_per_arrival=None)
    elif fault == "hidden_person":
        method = replace(method, trips_per_arrival={"person_id": CALLER})
    elif fault == "excess":
        ctx = replace(ctx, total=Decimal(1))
    _refused(reason, lambda: declare_international_visitors(anchor, ctx, method))


@pytest.mark.parametrize(
    "declare", [declare_movement_age_split, declare_movement_gender_split]
)
def test_missing_chain_is_not_an_aggregate(declare):
    _refused("person_row", lambda: declare(None, context()))


@pytest.mark.parametrize(
    ("expanded", "panel", "reason"),
    [
        (Decimal("Infinity"), 1, "negative_count"),
        (Decimal(100), 2**63, "input_shape"),
    ],
)
def test_projection_admits_only_feed_numbers(expanded, panel, reason):
    declared = declare_movement_gender_split(chain(), context())
    _refused(reason, lambda: declared.project(expanded, panel))


def test_exact_contributions_do_not_round_to_the_panel_quantum():
    parts = {"resident": {ZONE_A: Decimal("0.001")}}
    declared = declare_movement_nationality_split(
        nationality((ZONE_A,)), parts, context(total="0.001"), groups=GROUPS
    )
    assert sum(count for _, count in declared.expected()) == Decimal("0.001")


def test_assumption_cannot_exceed_the_supported_numeric_range():
    param = international_mechanism().duration
    huge = Decimal("1e9999999")
    handed = replace(param, bounds=(Decimal(1), huge), sweep=(*param.sweep, huge))
    _refused("negative_count", handed.checked)


@pytest.mark.parametrize("flow", [False, True])
def test_arrivals_conversion_does_not_create_a_tie(flow):
    # 31 arrivals, one trip per arrival or 31 days per stay in a 31-day month.
    # Just below 0.155 of the cell's 0.31, the later category wins the remainder.
    anchor = admit_arrivals_anchor(arrivals_chain())
    ctx = replace(context(flow=flow, total="0.31"), period=anchor.period)
    method = international_mechanism(flow=flow)
    below = Decimal("0.004" + "9" * 35)
    share = replace(
        method.cell_share, value=below, sweep=(Decimal(0), below, Decimal(1))
    )
    if flow:
        trips = replace(method.trips_per_arrival, value=Decimal(1))
        method = replace(method, trips_per_arrival=trips, cell_share=share)
    else:
        days = Decimal(31)
        duration = replace(
            method.duration,
            value=days,
            bounds=(Decimal(1), days),
            sweep=(Decimal(1), days),
        )
        method = replace(method, duration=duration, cell_share=share)
    declared = declare_international_visitors(anchor, ctx, method)
    assert declared.expected() == (
        ("international_visitors", Decimal("0.15")),
        ("non_international", Decimal("0.16")),
    )


def test_negative_bound_even_when_swept():
    param = international_mechanism().duration
    low = Decimal(-1)
    supplied = replace(param, bounds=(low, Decimal(3)), sweep=(low, *param.sweep))
    _refused(MISSING, supplied.checked)


@pytest.mark.parametrize("index", [0, 1, 2])
def test_each_component_of_arrival_choice(index):
    anchor = admit_arrivals_anchor(arrivals_chain())
    ctx = replace(context(), period=anchor.period)
    method = international_mechanism()
    choice = list(method.source_choice)
    choice[index] = CALLER
    changed = replace(method, source_choice=tuple(choice))
    _refused(MISSING, lambda: declare_international_visitors(anchor, ctx, changed))


@pytest.mark.parametrize("flow", [False, True])
def test_conversion_requires_an_aggregate_parameter(flow):
    from eii_custodian.mobility.declarations import AssumedParameter

    class PersonalParameter(AssumedParameter):
        person_id = CALLER

    anchor = admit_arrivals_anchor(arrivals_chain())
    ctx = replace(context(flow=flow), period=anchor.period)
    method = international_mechanism(flow=flow)
    field = "trips_per_arrival" if flow else "duration"
    param = getattr(method, field)
    personal = PersonalParameter(param.value, param.bounds, param.sweep)
    changed = replace(method, **{field: personal})
    _refused(METHOD, lambda: declare_international_visitors(anchor, ctx, changed))


def test_an_optional_parameter_is_also_checked_before_retention():
    anchor = admit_arrivals_anchor(arrivals_chain())
    ctx = replace(context(), period=anchor.period)
    trips = international_mechanism(flow=True).trips_per_arrival
    method = replace(
        international_mechanism(), trips_per_arrival=replace(trips, sweep=())
    )
    _refused(MISSING, lambda: declare_international_visitors(anchor, ctx, method))


def test_period_cannot_carry_a_record():
    ctx = replace(context(), period={"person_id": CALLER})
    _refused("input_shape", lambda: declare_movement_age_split(chain(), ctx))


def test_invalid_utf8_leaves_no_exception_context():
    body = b"person-qx7\xff"
    source = replace(
        arrivals_chain(), payload=body, sha256=hashlib.sha256(body).hexdigest()
    )
    _refused("input_unparsable", lambda: admit_arrivals_anchor(source))


def test_population_anchor_cannot_anchor_international_arrivals():
    _refused("MISSING_DECLARATIONS", lambda: admit_arrivals_anchor(chain()))


def test_population_payload_cannot_be_relabelled_as_arrivals():
    source = replace(chain(), source_id=arrivals_chain().source_id)
    _refused("MISSING_DECLARATIONS", lambda: admit_arrivals_anchor(source))


@pytest.mark.parametrize("source_id", sorted(ANCHOR_SOURCE_IDS))
def test_arrivals_cannot_use_any_population_anchor_name(source_id):
    source = replace(arrivals_chain(), source_id=source_id)
    _refused("MISSING_DECLARATIONS", lambda: admit_arrivals_anchor(source))


def test_arrivals_cannot_use_another_public_source_name():
    source = replace(arrivals_chain(), source_id="invented_other_public_source")
    _refused("MISSING_DECLARATIONS", lambda: admit_arrivals_anchor(source))


def _registered(source_id):
    return {
        entry.key: entry for entry in load_registry() if entry.source_id == source_id
    }


def test_each_registered_arrivals_file_is_admitted_and_no_other_file_of_its_source():
    """Three files count arrivals; the fourth counts the guests of hotels."""
    admitted = set()
    for key, entry in _registered(ARRIVALS_SOURCE_ID).items():
        name = key.split("/", 1)[1]
        source = replace(arrivals_chain(), source_id=entry.source_id, dataset=name)
        try:
            admit_arrivals_anchor(source)
        except MobilityRefusal as refusal:
            assert refusal.reason == "MISSING_DECLARATIONS"
        else:
            admitted.add(name)
    assert admitted == ARRIVALS_DATASETS
    assert set(_registered(ARRIVALS_SOURCE_ID)) - {
        f"{ARRIVALS_SOURCE_ID}/{name}" for name in admitted
    } == {"visitors_markets/hotel-guests-by-nationality-hotel-rating-and-hotel-stays"}


@pytest.mark.parametrize("name", ["", "Visitor arrivals", "visitor-arrivals"])
def test_an_arrivals_file_without_its_registered_name_refuses(name):
    source = replace(arrivals_chain(), source_id=ARRIVALS_SOURCE_ID, dataset=name)
    _refused(
        "MISSING_DECLARATIONS" if name else "missing_provenance",
        lambda: admit_arrivals_anchor(source),
    )


def test_the_manifest_has_one_anchor_for_the_international_visitors():
    """The share has one key, and the population anchor names no arrivals."""
    text = (
        repository_root(Path(__file__)) / "custodian/worldgen/calibration_manifest.yaml"
    ).read_text(encoding="utf-8")
    entries = yaml.safe_load(text)
    anchored = {
        key
        for key, entry in entries.items()
        if type(entry) is dict
        and entry.get("status") == "ANCHORED"
        and "`international_visitors`" in str(entry.get("rule"))
    }
    assert anchored == {ARRIVALS_ROLE}
    with pytest.raises(MobilityRefusal, match="arrivals_not_a_stock"):
        admit_anchor(ARRIVALS_ROLE, arrivals_chain())
    with pytest.raises(MobilityRefusal, match="non_anchor_sex_split"):
        admit_anchor(ANCHOR_ROLE, arrivals_chain())


@pytest.mark.parametrize(
    "source",
    [
        chain(),
        *(replace(arrivals_chain(), source_id=k) for k in sorted(ANCHOR_SOURCE_IDS)),
    ],
    ids=["population_payload", *sorted(ANCHOR_SOURCE_IDS)],
)
@pytest.mark.parametrize("flow", [False, True])
def test_hand_built_international_anchor_rechecks_its_source(source, flow):
    valid = admit_arrivals_anchor(arrivals_chain())
    handed = ArrivalsAnchor(
        source=source,
        table=valid.table,
        period=valid.period,
        geography=valid.geography,
        period_start=valid.period_start,
        period_end=valid.period_end,
        categories=valid.categories,
    )
    method = replace(
        international_mechanism(flow=flow),
        source_choice=(source.source_id, handed.table, handed.period),
    )
    ctx = replace(context(flow=flow), period=handed.period)
    _refused(
        "MISSING_DECLARATIONS",
        lambda: declare_international_visitors(handed, ctx, method),
    )
