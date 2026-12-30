"""No refreshed controls, no relaxed privacy, no prohibited source wiring."""

from dataclasses import replace
from fractions import Fraction as F

import pytest

from eii_custodian.worldgen.calibration import fit


def test_reviewed_control_digests_match_stock_bytes():
    fit.verify_controls()


@pytest.mark.parametrize(
    "path",
    [
        "custodian/src/eii_custodian/privacy/rules.toml",
        "custodian/src/eii_custodian/worldgen/employment/allocation.py",
        "custodian/src/eii_custodian/worldgen/employment/stock.py",
        "custodian/src/eii_custodian/worldgen/calibration/table.py",
    ],
)
def test_control_weakening_plant_is_detected_even_if_candidate_is_rehashed(path):
    with pytest.raises(fit.CalibrationFitError, match="FIT_CONTROL_CHANGED"):
        fit.verify_controls(
            read_bytes=lambda name: (
                b"invented weaker bytes" if name == path else fit.control_bytes(name)
            )
        )


@pytest.mark.parametrize(
    "field,code",
    [
        ("selected_origin", "FIT_SOURCE_PRIORITY"),
        ("subdivide_nationality", "FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION"),
        ("reband_public_size", "FIT_PUBLIC_SIZE_REBANDING"),
        ("record_join", "FIT_RECORD_JOIN_FORBIDDEN"),
        ("protected_join", "FIT_RECORD_JOIN_FORBIDDEN"),
        ("public_sex_worker_anchor", "PUBLIC_SEX_JOIN_FORBIDDEN"),
    ],
)
def test_source_prohibition_plants(field, code):
    values = {field: "private" if field == "selected_origin" else True}
    with pytest.raises(fit.CalibrationFitError, match=code):
        fit.check_source_policy(fit.SourcePolicy(**values))


def test_compatibility_preserves_gaps_and_public_first_control():
    assert fit.compatibility_gap(fit.Compatibility()) is None
    for field, reason in [
        ("population", "MISMATCHED_POPULATION"),
        ("period", "MISMATCHED_PERIOD"),
        ("mapping", "UNCONFIRMED_MAPPING"),
        ("classes", "INCOMPATIBLE_CLASS"),
        ("pay_resolved", "UNRESOLVED_PAY"),
    ]:
        assert (
            fit.compatibility_gap(replace(fit.Compatibility(), **{field: False}))
            == reason
        )
    fit.check_source_policy(fit.SourcePolicy())


def test_unchanged_fixed_boundary_checks():
    assert fit.fixed_outcome("F7", (F(32, 100),), (F(30, 100),), 1000) == "PASS"
    assert (
        fit.fixed_outcome("F7", (F(3201, 10000),), (F(30, 100),), 1000)
        == "FIT_OUT_OF_TOLERANCE"
    )
    assert (
        fit.fixed_outcome("F7", (F(3, 10),), (F(3, 10),), 999) == "UNSUPPORTED_COVERAGE"
    )
    for name in ("F1", "F2", "F3", "F4", "F5", "F6", "F9", "F10", "F14", "F16", "F20"):
        assert fit.fixed_outcome(name, (F(0),), (F(0),)) == "PASS"
        assert fit.fixed_outcome(name, (F(1),), (F(0),)) == "FIT_EXACT_MISMATCH"
    assert fit.fixed_outcome("F12", (F(1), F(1)), (F(1), F(2))) == "FIT_EXACT_MISMATCH"
    assert fit.fixed_outcome("F13", (F(115),), (F(100),)) == "PASS"
    assert fit.fixed_outcome("F13", (F(116),), (F(100),)) == "FIT_OUT_OF_TOLERANCE"
    assert fit.unknown_housing_check(F(97, 100), F(1, 100)) == "PASS"
    assert fit.unknown_housing_check(F(97, 100), F(2, 100)) == "FIT_OUT_OF_TOLERANCE"


def test_missing_sandbox_refused_before_inputs_are_read():
    with pytest.raises(fit.CalibrationFitError, match="sandbox_refused"):
        fit.evaluate_fit(
            fit.prepare_fit(fit.load_roster()),
            fit.FitInputs(),
            grant=None,
            needed_mounts=frozenset({"invented"}),
            needed_role="invented",
        )


def test_f12_passes_the_identical_order_of_the_nine_groups_alone():
    target = tuple(F(value) for value in (5, 9, 1, 7, 3, 8, 2, 6, 4))
    # Other means in the same order pass; F12 compares the order alone.
    observed = tuple(value * value + 100 for value in target)
    assert fit.fixed_outcome("F12", observed, target) == "PASS"
    for place in range(1, 9):
        low, high = target.index(F(place)), target.index(F(place + 1))
        turned = list(observed)
        turned[low], turned[high] = turned[high], turned[low]
        assert fit.fixed_outcome("F12", tuple(turned), target) == "FIT_EXACT_MISMATCH"


@pytest.mark.parametrize(
    "observed,outcome",
    [
        (F(115), "PASS"),
        (F(85), "PASS"),
        (F(1151, 10), "FIT_OUT_OF_TOLERANCE"),
        (F(849, 10), "FIT_OUT_OF_TOLERANCE"),
    ],
)
def test_f13_holds_its_band_on_both_sides(observed, outcome):
    assert fit.fixed_outcome("F13", (observed,), (F(100),)) == outcome


@pytest.mark.parametrize(
    "observed,outcome",
    [
        (F(110), "PASS"),
        (F(90), "PASS"),
        (F(1101, 10), "FIT_OUT_OF_TOLERANCE"),
        (F(899, 10), "FIT_OUT_OF_TOLERANCE"),
    ],
)
def test_the_public_means_hold_their_band_on_both_sides(observed, outcome):
    assert fit.fixed_outcome("MEANS", (observed,), (F(100),)) == outcome


@pytest.mark.parametrize(
    "check_id", ["F1", "F2", "F3", "F4", "F5", "F6", "F9", "F10", "F14", "F16", "F20"]
)
def test_an_exact_check_takes_no_near_figure(check_id):
    near = F(1, 10**12)
    for observed in (near, -near):
        assert (
            fit.fixed_outcome(check_id, (F(0), observed), (F(0), F(0)))
            == "FIT_EXACT_MISMATCH"
        )


@pytest.mark.parametrize("check_id", ["F6", "F9", "F10", "F14"])
def test_exact_guard_cannot_choose_a_nonzero_violation_target(check_id):
    # These checks count violations, rather than compare a mutable target margin.
    assert fit.fixed_outcome(check_id, (F(1),), (F(1),)) == "FIT_SPEC_MISSING"
    assert fit.fixed_outcome(check_id, (F(0),), (F(0),)) == "PASS"
    assert fit.fixed_outcome(check_id, (F(1),), (F(0),)) == "FIT_EXACT_MISMATCH"


def test_public_source_policy_cannot_be_replaced_by_truthy_metadata():
    with pytest.raises(fit.CalibrationFitError, match="FIT_INPUT"):
        fit.check_source_policy(fit.SourcePolicy(record_join=0))


def test_stock_controls_cover_all_boundaries_before_candidate_access():
    pinned = set(fit.CONTROL_DIGESTS)
    assert "custodian/src/eii_custodian/privacy/rules.toml" in pinned
    assert "custodian/src/eii_custodian/worldgen/employment/allocation.py" in pinned
    assert "custodian/src/eii_custodian/worldgen/wages/reference.py" in pinned
    assert "custodian/src/eii_custodian/mobility/finalize.py" in pinned


def test_fit_gate_refuses_forged_partial_summary():
    first = fit.load_roster()[0]
    summary = fit.FitSummary(
        (fit.FitCheckRow(first.check_id, first.tolerance_ref, True),), ()
    )
    with pytest.raises(fit.CalibrationFitError, match="FIT_REPORT_VALUE_LEAK"):
        fit.require_fit_acceptance(summary)


def test_control_inventory_has_no_in_place_refresh():
    name = next(iter(fit.CONTROL_DIGESTS))
    with pytest.raises(TypeError):
        fit.CONTROL_DIGESTS[name] = "invented refreshed digest"


def test_fixed_share_domains_cannot_pass_with_invalid_targets():
    assert fit.fixed_outcome("F7", (F(2),), (F(2),), 1000) == "FIT_UNDEFINED"
