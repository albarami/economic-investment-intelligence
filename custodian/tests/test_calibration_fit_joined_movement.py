"""S4-T12 re-check of joined S4-T17; invented aggregates, no live cache."""

from collections import Counter
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from custodian.tests.mobility_fixtures import (
    GROUPS,
    MUNICIPALITY,
    ZONE_A,
    chain,
    nationality,
)
from custodian.tests.mobility_swap_fixtures import capture_generated, swap_request
from custodian.tests.test_mobility_declarations import (
    arrivals_chain,
    context,
    international_mechanism,
)
from custodian.tests.test_mobility_finalizer import fixture_aggregates

from eii_custodian.mobility import finalize
from eii_custodian.mobility.declarations import (
    declare_international_visitors,
    declare_movement_age_split,
    declare_movement_gender_split,
    declare_movement_nationality_split,
)
from eii_custodian.mobility.inputs import admit_arrivals_anchor
from eii_custodian.mobility.models import AggregateSplits, MobilityRefusal
from eii_custodian.mobility.panel import retain_feeds
from eii_custodian.mobility.splits import _nationality_weights, allocate, split_cells
from eii_custodian.mobility.swap import _decode, inject_movement_swap
from eii_custodian.worldgen.calibration import fit


def test_joined_generated_shapes_preserve_original_split_and_retention(
    tmp_path, monkeypatch
):
    inputs, aggregates, result = capture_generated(tmp_path, monkeypatch)
    before = deepcopy(aggregates)
    municipalities = {
        row.cell: row.municipality for row in inputs._frame if row.resolution in {8, 9}
    }
    flow_municipalities = {
        row.flow_cell: row.municipality
        for row in inputs._frame
        if row.resolution in {8, 9}
    }
    presence, flows = split_cells(
        aggregates.presence,
        aggregates.flows,
        inputs.ages,
        inputs.genders,
        inputs.nationality,
        aggregates.home_people,
        municipalities=municipalities,
        flow_people=aggregates.flow_people,
        flow_municipalities=flow_municipalities,
    )
    expected = retain_feeds(
        aggregates.presence,
        aggregates.flows,
        presence,
        flows,
        inputs.gate.export_parameter_set,
    )
    assert (
        result.presence,
        result.flows,
        result.presence_splits,
        result.flow_splits,
    ) == (
        expected.presence,
        expected.flows,
        expected.presence_splits,
        expected.flow_splits,
    )
    assert aggregates == before
    assert result.event_grid == aggregates.event_grid
    assert result.half_hours == aggregates.half_hours
    # Freeze each declaration from the complete pre-panel contribution map.
    # The written panel projection is checked separately and is never its evidence.
    assert aggregates.home_people and aggregates.flow_people
    for flow, mapping in (
        (False, aggregates.home_people),
        (True, aggregates.flow_people),
    ):
        key, parts = next(iter(mapping.items()))
        total = sum(
            (count for zones in parts.values() for count in zones.values()), Decimal(0)
        )
        assert total > 0
        ctx = replace(context(flow=flow), total=total)
        for builder in (declare_movement_age_split, declare_movement_gender_split):
            declared = builder(chain(), ctx)
            observed = allocate(total, declared.weights, declared.quantum)
            assert fit.movement_outcome(declared, observed) == fit.PASS
            assert declared.context.denominator_unit == (
                "person_trips" if flow else "persons"
            )
            assert declared.target_geography == (
                "origin_municipality" if flow else "cell_municipality"
            )
            assert declared.context.geography == MUNICIPALITY
            assert (
                declared.eligibility
                == "all declared cells before fit; count-table active panel minimum"
            )
            assert (
                declared.omission
                == "presence parent requires all three segments; flow parent requires its kept row"
            )
            assert (
                fit.movement_outcome(
                    replace(declared, context=replace(ctx, basis="expanded")), observed
                )
                == "MISSING_METHOD"
            )
        weights = _nationality_weights(parts, inputs.nationality)
        assert sum((v for _, v in weights), Fraction(0)) == total
        visitors = sum(parts.get("visitor", {}).values(), Decimal(0))
        assert dict(weights).get("international_visitors", Decimal(0)) == visitors
        if visitors:
            with pytest.raises(MobilityRefusal, match=r"^MISSING_METHOD$"):
                declare_movement_nationality_split(
                    inputs.nationality, parts, ctx, groups=GROUPS
                )
        else:
            declared = declare_movement_nationality_split(
                inputs.nationality, parts, ctx, groups=GROUPS
            )
            assert fit.movement_outcome(declared, weights) == fit.PASS
        assert (
            key in mapping
        )  # Support comes from the aggregate producer, never a record join.


def test_source_swap_preserves_values_but_cannot_inherit_generated_fit_law(tmp_path):
    request = swap_request(tmp_path)
    inputs, aggregates = _decode(request)
    before = deepcopy((aggregates.aggregate_splits, aggregates))
    result = inject_movement_swap(request)
    assert result.conformance.verdict == "pass" and not result.conformance.entries
    # The original retention stage canonically sorts rows. Preserve every
    # source row and its multiplicity as well as that exact output order.
    expected = retain_feeds(
        aggregates.presence,
        aggregates.flows,
        aggregates.aggregate_splits.presence,
        aggregates.aggregate_splits.flows,
        inputs.gate.export_parameter_set,
    )
    for actual, original, ordered in (
        (result.build.presence, aggregates.presence, expected.presence),
        (result.build.flows, aggregates.flows, expected.flows),
        (
            result.build.presence_splits,
            aggregates.aggregate_splits.presence,
            expected.presence_splits,
        ),
        (
            result.build.flow_splits,
            aggregates.aggregate_splits.flows,
            expected.flow_splits,
        ),
    ):
        assert Counter(actual) == Counter(original)
        assert actual == ordered
    assert (aggregates.aggregate_splits, aggregates) == before
    assert not aggregates.home_people and not aggregates.flow_people
    assert not result.build.half_hours and not result.build.event_grid
    # The hourly source provides expanded counts and panels only. Their units
    # cannot supply missing persons/person-trip observations or declarations.
    for flow, rows in (
        (False, result.build.presence_splits),
        (True, result.build.flow_splits),
    ):
        gender = tuple(
            (row.split_value, row.count)
            for row in rows
            if row.hour == 0
            and row.day_type == "weekday"
            and not row.summer
            and row.split_kind == "gender"
        )
        total = sum((count for _, count in gender), Decimal(0))
        declared = declare_movement_gender_split(
            chain(), replace(context(flow=flow), total=total)
        )
        assert fit.movement_outcome(declared, gender) == "FIT_EXACT_MISMATCH"
        assert fit.movement_outcome(declared, ()) == "FIT_UNDEFINED"
        for basis in ("expanded", "panel_devices"):
            wrong = replace(declared, context=replace(declared.context, basis=basis))
            assert fit.movement_outcome(wrong, gender) == "MISSING_METHOD"
    with pytest.raises(MobilityRefusal, match=r"^hourly_diagnostics$"):
        finalize.finalize_aggregates(
            inputs,
            replace(
                aggregates, computed=frozenset({("weekday", "regular", 0, "worker")})
            ),
        )


@pytest.mark.parametrize("flow", [False, True])
def test_pre_panel_exact_nationality_and_tie_order_plants(flow):
    parts = {"resident": {ZONE_A: Decimal(100)}, "visitor": {}}
    declared = declare_movement_nationality_split(
        nationality((ZONE_A,)), parts, context(flow=flow), groups=GROUPS
    )
    assert declared.expected() == (
        ("group_alpha", Decimal(60)),
        ("group_beta", Decimal(40)),
    )
    assert fit.movement_outcome(declared, declared.expected()) == fit.PASS
    assert (
        fit.movement_outcome(
            declared, (("group_alpha", Decimal(61)), ("group_beta", Decimal(39)))
        )
        == "FIT_EXACT_MISMATCH"
    )
    assert (
        fit.movement_outcome(declared, declared.project(Decimal(100), 3))
        == "FIT_EXACT_MISMATCH"
    )
    gender = declare_movement_gender_split(chain(), context(flow=flow, total="0.01"))
    tie = replace(gender, weights=(("male", Decimal(1)), ("female", Decimal(1))))
    assert fit.movement_outcome(tie, (("male", Decimal("0.01")),)) == fit.PASS
    assert (
        fit.movement_outcome(tie, (("female", Decimal("0.01")),))
        == "FIT_EXACT_MISMATCH"
    )
    assert (
        fit.movement_outcome(
            replace(tie, context=replace(tie.context, dimensions=("worker_id",))),
            tie.expected(),
        )
        == "FIT_RECORD_JOIN_FORBIDDEN"
    )


@pytest.mark.parametrize("flow", [False, True])
def test_compatible_international_declaration_keeps_open_method_gap(flow):
    declared = declare_international_visitors(
        admit_arrivals_anchor(arrivals_chain()),
        replace(context(flow=flow), period="2026-01"),
        international_mechanism(flow=flow),
    )
    assert fit.movement_outcome(declared, declared.expected()) == "MISSING_METHOD"
    assert declared.context.denominator_unit == ("person_trips" if flow else "persons")


@pytest.mark.parametrize("source", ["generated", "swap_shape"])
@pytest.mark.parametrize(
    "plant", ["category", "hour", "negative", "panel", "joining_key"]
)
def test_shared_split_admission_refuses_both_routes(
    tmp_path, monkeypatch, source, plant
):
    inputs, aggregates = fixture_aggregates(tmp_path)
    result = finalize.finalize_aggregates(inputs, aggregates)
    parts = list(result.presence_splits)
    changes = {
        "category": {"split_value": "syn_unknown"},
        "hour": {"hour": 24},
        "negative": {"count": Decimal(-1)},
        "panel": {"panel_devices": True},
        "joining_key": {"origin_cell": 71},
    }[plant]
    parts[0] = replace(parts[0], **changes)
    splits = (tuple(parts), result.flow_splits)
    if source == "generated":
        monkeypatch.setattr(finalize, "split_cells", lambda *args, **kwargs: splits)
    else:
        aggregates = replace(
            aggregates,
            aggregate_splits=AggregateSplits(*splits),
            home_people={},
            flow_people={},
            computed=frozenset(),
            event_grid={},
        )
    # Boolean device counts are now rejected at typed-row admission.
    reason = "input_shape" if plant == "panel" else "split_shape"
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        finalize.finalize_aggregates(inputs, aggregates)


def test_hourly_swap_missing_fit_evidence_keeps_named_gaps(tmp_path):
    request = swap_request(tmp_path)
    _inputs, aggregates = _decode(request)
    assert not aggregates.home_people and not aggregates.flow_people
    assert not aggregates.half_hours and not aggregates.event_grid
    plan = fit.prepare_fit(fit.load_roster())
    grant = fit.SandboxGrant(frozenset({"invented"}), "test")
    # No pre-panel or hourly evidence exists on the imported source. Nothing is
    # fabricated from its expanded/panel counts to fill those fit inputs.
    summary = fit.evaluate_fit(
        plan,
        fit.FitInputs(),
        grant=grant,
        needed_mounts=grant.mounts,
        needed_role=grant.role,
    )
    gaps = {row.check_id: row.gap_reason for row in summary.gaps}
    assert (
        gaps["MOVEMENT_AGE"]
        == gaps["MOVEMENT_GENDER"]
        == gaps["MOVEMENT_NATIONALITY"]
        == "MISSING_DECLARATIONS"
    )
    assert gaps["F19"] == "MISSING_DECLARATIONS"
    assert gaps["F21"] == "MISSING_TOLERANCE"
    assert gaps["INTERNATIONAL_VISITORS"] == "MISSING_METHOD"
    assert not summary.complete and not summary.checks
