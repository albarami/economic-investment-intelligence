"""Red-first declaration contracts, invented anchors and aggregate-only plants."""

from dataclasses import replace
from decimal import Decimal

import pytest
from custodian.tests.mobility_fixtures import (
    GROUPS,
    MUNICIPALITY,
    ZONE_A,
    ages,
    chain,
    genders,
    nationality,
)

from eii_custodian.mobility.models import AgeCount, MobilityRefusal


def context(*, flow=False, total="100.00"):
    from eii_custodian.mobility.declarations import DeclarationContext

    return DeclarationContext(
        period="fixture-period",
        geography=MUNICIPALITY,
        total=Decimal(total),
        flow=flow,
        denominator_unit="person_trips" if flow else "persons",
    )


def test_age_declaration_matches_allocation():
    from eii_custodian.mobility.declarations import declare_movement_age_split
    from eii_custodian.mobility.splits import allocate

    declaration = declare_movement_age_split(chain(), context())
    assert declaration.name == "inputs.movement_age_split"
    assert declaration.rule == "A"
    assert declaration.anchor_status == "ANCHORED"
    assert declaration.transfer_status == "ASSUMED"
    assert declaration.written_unit == "expanded_persons"
    assert (
        declaration.independence
        == "no_iid_claim; municipal mix independent of activity and clock"
    )
    assert declaration.tie_order == (
        "15-24",
        "25-34",
        "35-44",
        "45-54",
        "55-64",
        "65+",
        "other",
    )
    assert dict(declaration.weights)["other"] == Decimal(20)
    assert dict(declaration.expected())["other"] == Decimal("20.00")
    assert declaration.expected() == allocate(
        Decimal("100.00"), declaration.weights, Decimal("0.01")
    )
    declaration.check_pre_panel(declaration.expected())
    assert (
        declare_movement_age_split(chain(), context(flow=True)).written_unit
        == "expanded_person_trips"
    )
    assert (
        declare_movement_age_split(chain(), context(flow=True)).target_geography
        == "origin_municipality"
    )
    # The feed projection has a separate panel denominator; never certify it as a pre-panel count.
    assert declaration.project(Decimal("100.00"), 3) != declaration.expected()
    with pytest.raises(MobilityRefusal, match="FIT_EXACT_MISMATCH"):
        declaration.check_pre_panel(declaration.project(Decimal("100.00"), 3))
    tie = declare_movement_age_split(
        chain(
            (AgeCount("0-4", Decimal(1)), AgeCount("15-24", Decimal(1))),
        ),
        context(total="0.01"),
    )
    assert tie.expected() == (("15-24", Decimal("0.01")),)
    with pytest.raises(MobilityRefusal, match="FIT_EXACT_MISMATCH"):
        tie.check_pre_panel((("other", Decimal("0.01")),))


@pytest.mark.parametrize(
    "plant",
    [
        "person",
        "split_interval",
        "missing_under15",
        "worldpop",
        "expanded",
        "distinct_flow",
        "missing_period",
        "unsupported_method",
    ],
)
def test_age_declaration_plants(plant):
    from eii_custodian.mobility.declarations import declare_movement_age_split

    source = chain()
    ctx = context(flow=plant == "distinct_flow")
    if plant == "person":
        source = {"person_id": "SYN-person"}
    if plant == "split_interval":
        source = chain((AgeCount("10-19", Decimal(100)),))
    if plant == "missing_under15":
        source = chain(tuple(row for row in ages() if row.label not in {"0-4", "5-9"}))
    if plant == "worldpop":
        source = replace(source, source_id="worldpop_qat_agesex")
    if plant == "expanded":
        ctx = replace(ctx, basis="expanded")
    if plant == "distinct_flow":
        ctx = replace(ctx, denominator_unit="distinct_persons")
    if plant == "missing_period":
        ctx = replace(ctx, period="")
    if plant == "unsupported_method":
        ctx = replace(ctx, mechanism="iid_equal_weight")
    reason = {
        "person": "person_row",
        "split_interval": "unknown_age_category",
        "missing_under15": "MISSING_DECLARATIONS",
        "worldpop": "non_anchor_sex_split",
        "expanded": "MISSING_METHOD",
        "distinct_flow": "MISSING_METHOD",
        "missing_period": "MISSING_DECLARATIONS",
        "unsupported_method": "MISSING_METHOD",
    }[plant]
    with pytest.raises(MobilityRefusal, match=rf"^{reason}$"):
        declare_movement_age_split(source, ctx)


def test_gender_declaration_matches_anchor_allocation():
    from eii_custodian.mobility.declarations import declare_movement_gender_split

    declaration = declare_movement_gender_split(chain(), context())
    assert declaration.name == "inputs.movement_gender_split"
    assert declaration.expected() == (
        ("male", Decimal("60.00")),
        ("female", Decimal("40.00")),
    )
    assert declaration.tie_order == ("male", "female")
    second = "muni-south"
    rows = genders()
    south = tuple(
        replace(row, municipality=second, count=other.count)
        for row, other in zip(rows, reversed(rows), strict=True)
    )
    both = chain(gender_rows=rows + south)
    assert (
        declare_movement_gender_split(both, context()).expected()
        == declaration.expected()
    )
    assert declare_movement_gender_split(
        both, replace(context(), geography=second)
    ).expected() == (("male", Decimal("40.00")), ("female", Decimal("60.00")))
    with pytest.raises(MobilityRefusal, match="FIT_EXACT_MISMATCH"):
        declaration.check_pre_panel(
            (("male", Decimal("50.00")), ("female", Decimal("50.00")))
        )
    assert (
        declare_movement_gender_split(chain(), context(flow=True)).written_unit
        == "expanded_person_trips"
    )


@pytest.mark.parametrize(
    "plant",
    [
        "worker_id",
        "residence_id",
        "company_id",
        "age_gender",
        "segment_gender",
        "employment",
        "residence",
        "company",
    ],
)
def test_gender_record_join_and_cross_plants(plant):
    from eii_custodian.mobility.declarations import declare_movement_gender_split

    ctx = context()
    if plant in {"employment", "residence", "company"}:
        ctx = replace(ctx, table=plant)
    else:
        ctx = replace(ctx, dimensions=(plant,))
    with pytest.raises(MobilityRefusal, match="FIT_RECORD_JOIN_FORBIDDEN"):
        declare_movement_gender_split(chain(), ctx)


def test_nationality_declaration_is_aggregation_identity():
    from eii_custodian.mobility.declarations import declare_movement_nationality_split

    parts = {"resident": {ZONE_A: Decimal(100)}, "visitor": {}}
    declaration = declare_movement_nationality_split(
        nationality((ZONE_A,)), parts, context(), groups=GROUPS
    )
    assert declaration.name == "inputs.movement_nationality_split"
    assert declaration.anchor_status == "ASSUMED"
    assert declaration.rule == "exact"
    assert declaration.expected() == (
        ("group_alpha", Decimal(60)),
        ("group_beta", Decimal(40)),
    )
    assert declaration.contributors == (("resident", ZONE_A, Decimal(100)),)
    assert declaration.project(Decimal("100.00"), 3) == (
        ("group_alpha", Decimal("66.67")),
        ("group_beta", Decimal("33.33")),
    )
    with pytest.raises(MobilityRefusal, match="FIT_EXACT_MISMATCH"):
        declaration.check_pre_panel(
            (("group_alpha", Decimal(61)), ("group_beta", Decimal(39)))
        )
    with pytest.raises(MobilityRefusal, match="FIT_EXACT_MISMATCH"):
        declaration.check_pre_panel(declaration.project(Decimal("100.00"), 3))


@pytest.mark.parametrize(
    "plant",
    [
        "missing_zone",
        "empty",
        "person",
        "key",
        "new_label",
        "arrivals_region",
        "undeclared_international",
    ],
)
def test_nationality_admission_plants(plant):
    from eii_custodian.mobility.declarations import declare_movement_nationality_split
    from eii_custodian.mobility.models import NationalityCount

    rows = nationality((ZONE_A,))
    parts = {"resident": {ZONE_A: Decimal(100)}, "visitor": {}}
    if plant == "missing_zone":
        parts["resident"] = {"missing-zone": Decimal(100)}
    if plant == "empty":
        parts = {}
    if plant == "person":
        rows = ({"person_id": "SYN-person"},)
    if plant == "key":
        parts = {"worker_id": {ZONE_A: Decimal(100)}}
    if plant in {"new_label", "arrivals_region"}:
        rows = (
            NationalityCount(
                ZONE_A,
                "new-nationality" if plant == "new_label" else "arrival-region",
                Decimal(100),
            ),
        )
    if plant == "undeclared_international":
        parts = {"resident": {}, "visitor": {ZONE_A: Decimal(100)}}
    reason = {
        "missing_zone": "missing_nationality_margin",
        "empty": "missing_nationality_margin",
        "person": "person_row",
        "key": "joining_key",
        "new_label": "nationality_not_in_list",
        "arrivals_region": "nationality_not_in_list",
        "undeclared_international": "MISSING_METHOD",
    }[plant]
    with pytest.raises(MobilityRefusal, match=rf"^{reason}$"):
        declare_movement_nationality_split(rows, parts, context(), groups=GROUPS)


def test_no_all_zone_fallback_for_missing_contributors():
    from eii_custodian.mobility.splits import _nationality_weights

    with pytest.raises(MobilityRefusal, match="missing_nationality_margin"):
        _nationality_weights({}, nationality((ZONE_A,)))


def arrivals_chain():
    import hashlib
    import json

    from eii_custodian.mobility.models import SourceChain

    payload = json.dumps(
        dict(
            period="2026-01",
            geography="fixture-country",
            table="fixture-arrivals-region",
            period_start="2026-01-01",
            period_end="2026-01-31",
            unit="arrivals",
            categories=[
                dict(category="fixture-region-a", count="20"),
                dict(category="fixture-region-b", count="11"),
            ],
        ),
        sort_keys=True,
    ).encode()
    return SourceChain(
        "Fixture Publisher",
        "Invented visitor arrivals",
        "fixture",
        "2026-02-01",
        hashlib.sha256(payload).hexdigest(),
        "fixture",
        payload,
        "invented_visitors_markets",
    )


def international_mechanism(*, flow=False):
    from eii_custodian.mobility.declarations import (
        AssumedParameter,
        InternationalMechanism,
    )

    return InternationalMechanism(
        source_choice=(
            "invented_visitors_markets",
            "fixture-arrivals-region",
            "2026-01",
        ),
        cell_share=AssumedParameter(
            Decimal(1), (Decimal(0), Decimal(1)), (Decimal(0), Decimal(1))
        ),
        duration=None
        if flow
        else AssumedParameter(
            Decimal(2), (Decimal(1), Decimal(3)), (Decimal(1), Decimal(2), Decimal(3))
        ),
        trips_per_arrival=AssumedParameter(
            Decimal(3), (Decimal(1), Decimal(4)), (Decimal(1), Decimal(3), Decimal(4))
        )
        if flow
        else None,
    )


def test_international_visitors_requires_compatible_declaration():
    from eii_custodian.mobility.declarations import declare_international_visitors
    from eii_custodian.mobility.inputs import admit_arrivals_anchor

    anchor = admit_arrivals_anchor(arrivals_chain())
    assert anchor.total == Decimal(31)
    for flow, expected in ((False, Decimal(2)), (True, Decimal(93))):
        declaration = declare_international_visitors(
            anchor,
            replace(context(flow=flow), period="2026-01"),
            international_mechanism(flow=flow),
        )
        assert declaration.weights[0] == ("international_visitors", expected)
        assert declaration.denominator == (
            "all pre-panel person_trips of the cell"
            if flow
            else "all pre-panel persons of all three presence segments"
        )
        assert declaration.written_unit == (
            "expanded_person_trips" if flow else "expanded_persons"
        )
        assert (
            declaration.anchor_status == "ANCHORED"
            and declaration.transfer_status == "ASSUMED"
        )
        declaration.check_pre_panel(declaration.expected())
    with pytest.raises(MobilityRefusal, match="MISSING_DECLARATIONS"):
        declare_international_visitors(
            anchor, replace(context(), period="2026-01"), None
        )


@pytest.mark.parametrize(
    "plant",
    [
        "undeclared",
        "arrivals_as_stock",
        "lodging_is_international",
        "source_denominator",
        "vehicle_trips",
        "choice_missing",
        "choice_wrong",
        "duration_unswept",
        "period",
    ],
)
def test_international_compatibility_plants(plant):
    from eii_custodian.mobility.declarations import declare_international_visitors
    from eii_custodian.mobility.inputs import admit_arrivals_anchor

    anchor = admit_arrivals_anchor(arrivals_chain())
    mechanism = international_mechanism()
    ctx = replace(context(), period="2026-01")
    if plant == "undeclared":
        mechanism = None
    if plant == "arrivals_as_stock":
        mechanism = replace(mechanism, duration=None)
    if plant == "lodging_is_international":
        mechanism = replace(mechanism, mechanism="all_lodging_visitors")
    if plant == "source_denominator":
        mechanism = replace(mechanism, source_denominator="national_population")
    if plant == "vehicle_trips":
        ctx = replace(ctx, flow=True, denominator_unit="vehicle_trips")
    if plant == "choice_missing":
        mechanism = replace(mechanism, source_choice=None)
    if plant == "choice_wrong":
        mechanism = replace(
            mechanism, source_choice=("visitors_markets", "other-table", "2026-01")
        )
    if plant == "duration_unswept":
        mechanism = replace(mechanism, duration=replace(mechanism.duration, sweep=()))
    if plant == "period":
        ctx = replace(ctx, period="2026-02")
    reason = (
        "MISSING_METHOD"
        if plant in {"arrivals_as_stock", "lodging_is_international", "vehicle_trips"}
        else "MISSING_DECLARATIONS"
    )
    with pytest.raises(MobilityRefusal, match=rf"^{reason}$"):
        declare_international_visitors(anchor, ctx, mechanism)


def test_population_period_is_bound_to_the_source_before_fit():
    import hashlib
    import json

    from eii_custodian.mobility.declarations import declare_movement_age_split

    source = replace(chain(), source_id="pop_muni_age_sex")
    with pytest.raises(MobilityRefusal, match="MISSING_DECLARATIONS"):
        declare_movement_age_split(source, context())
    payload = json.loads(source.payload)
    payload["period"] = "other-period"
    body = json.dumps(payload, sort_keys=True).encode()
    wrong = replace(source, payload=body, sha256=hashlib.sha256(body).hexdigest())
    with pytest.raises(MobilityRefusal, match="MISMATCHED_PERIOD"):
        declare_movement_age_split(wrong, context())
    payload["period"] = "fixture-period"
    body = json.dumps(payload, sort_keys=True).encode()
    valid = replace(source, payload=body, sha256=hashlib.sha256(body).hexdigest())
    assert (
        declare_movement_age_split(valid, context()).source_period == "fixture-period"
    )


def test_international_assumptions_are_retained_for_the_fit():
    from eii_custodian.mobility.declarations import declare_international_visitors
    from eii_custodian.mobility.inputs import admit_arrivals_anchor

    method = international_mechanism()
    declaration = declare_international_visitors(
        admit_arrivals_anchor(arrivals_chain()),
        replace(context(), period="2026-01"),
        method,
    )
    assert declaration.international_mechanism == method
    assert declaration.international_mechanism.duration.sweep == (
        Decimal(1),
        Decimal(2),
        Decimal(3),
    )


def test_arrivals_invalid_encoding_refuses_without_source_text():
    import hashlib

    from eii_custodian.mobility.inputs import admit_arrivals_anchor

    body = b"\xff"
    source = replace(
        arrivals_chain(), payload=body, sha256=hashlib.sha256(body).hexdigest()
    )
    with pytest.raises(MobilityRefusal, match="input_unparsable"):
        admit_arrivals_anchor(source)
