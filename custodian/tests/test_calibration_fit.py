"""S4-T12 production guards, invented data only (decision 0062)."""

from dataclasses import FrozenInstanceError, replace
from decimal import Decimal
from fractions import Fraction as F
from itertools import product
from math import comb

import pytest

from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.residence.check_declarations import declare_home_checks


def declaration(**changes):
    values = dict(
        numerator="category units",
        denominator="all eligible units",
        target_population="declared target cell",
        unit="workers",
        weights="equal",
        conditional_independence="independent given target cell",
        eligibility="all cells fixed before draw; no output omission",
        mechanism="iid_equal_weight",
        categories=("qatari", "non_qatari"),
    )
    values.update(changes)
    return fit.ShareDeclaration(**values)


def cell(n=400, target=F(3, 10), **changes):
    values = dict(n=n, targets=(target, 1 - target))
    values.update(changes)
    return fit.ShareCellSpec(**values)


def plan_for(check_id="NATIONALITY", cells=None, decl=None):
    cells = cells or (cell(),)
    decl = decl or declaration()
    if check_id == "EMPLOYMENT_GENDER":
        return fit.prepare_fit(
            fit.load_roster(), employment_gender=gender_spec(cells, decl)
        )
    return fit.prepare_fit(
        fit.load_roster(),
        (fit.ShareFamily(check_id, decl, cells),),
    )


def gender_spec(cells, decl):
    # Numerical-law fixtures only; admitted-file integration is in the gender suite.
    from eii_custodian.worldgen.calibration.further import FurtherTable, GenderState
    from eii_custodian.worldgen.calibration.private_detail import _private_chain
    from eii_custodian.worldgen.calibration.values import ColumnDecl

    categories = ("syn_alpha", "syn_beta")
    table = FurtherTable(
        "gender_mix",
        "invented.csv",
        "a" * 64,
        tuple(
            ColumnDecl(name, kind)
            for name, kind in (
                ("occ", "occupation_group"),
                ("act", "activity"),
                ("cat", "category"),
                ("share", "share"),
            )
        ),
        tuple(
            {
                "occ": str(i),
                "act": "A",
                "cat": category,
                "share": str(Decimal(t.numerator) / Decimal(t.denominator)),
            }
            for i, c in enumerate(cells)
            for category, t in zip(categories, c.targets, strict=True)
        ),
        "2025-12",
        decl.target_population,
    )
    return fit.EmploymentGenderSpec(
        GenderState("drawn", table, (_private_chain(table, "2025-12"),)),
        decl,
        tuple(fit.GenderFitCell(str(i), "A", c.n) for i, c in enumerate(cells)),
        categories,
        decl.target_population,
        "2025-12",
    )


def test_unbound_ratio_refused_before_numerators():
    roster = fit.load_roster()
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        fit.prepare_fit(
            tuple(
                replace(e, tolerance_ref=None) if e.check_id == "SIZE" else e
                for e in roster
            )
        )


@pytest.mark.parametrize(
    "mutation",
    ["omit", "duplicate", "unknown", "reference", "output_tolerance", "metadata"],
)
def test_roster_frozen_complete_and_closed(mutation):
    roster = fit.load_roster()
    changed = {
        "omit": roster[1:],
        "duplicate": (*roster, roster[0]),
        "unknown": (replace(roster[0], check_id="invented"), *roster[1:]),
        "reference": (replace(roster[0], tolerance_ref="4500"), *roster[1:]),
        "output_tolerance": (
            replace(roster[0], tolerance_source="output"),
            *roster[1:],
        ),
        "metadata": (replace(roster[0], period="invented"), *roster[1:]),
    }[mutation]
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        fit.prepare_fit(changed)


def test_roster_enumerates_every_family_and_declaration():
    roster = fit.load_roster()
    ids = {e.check_id for e in roster}
    assert {f"F{i}" for i in range(1, 17)} | {
        "F19",
        "F20",
        "F21",
        "H1",
        "H2",
        "H3",
        "X1",
    } <= ids
    assert {
        "SIZE",
        "CENSUS",
        "NATIONALITY",
        "EMPLOYMENT_GENDER",
        "SPREAD",
        "MEANS",
        "MOVEMENT_AGE",
        "MOVEMENT_GENDER",
        "MOVEMENT_NATIONALITY",
        "INTERNATIONAL_VISITORS",
        "JOINERS",
        "LEAVERS",
        "ACCOMMODATION",
        "STALENESS",
        "UNKNOWN_HOUSING",
        "OTHER_CORRELATIONS",
    } <= ids
    assert not ids & {"F17", "F18"}
    assert all(
        e.required_declaration and e.method and e.version and e.denominator and e.units
        for e in roster
    )
    with pytest.raises(FrozenInstanceError):
        roster[0].period = "changed"


@pytest.mark.parametrize("n", range(1, 18))
@pytest.mark.parametrize("t", [F(0), F(1, 100), F(3, 10), F(7, 10), F(1)])
def test_exact_binomial_limits_against_independent_brute_force(n, t):
    cutoff = fit.tail_level(8)
    pmf = [F(comb(n, k)) * t**k * (1 - t) ** (n - k) for k in range(n + 1)]
    accepted = [
        k
        for k in range(n + 1)
        if sum(pmf[: k + 1]) >= cutoff and sum(pmf[k:]) >= cutoff
    ]
    assert fit.binomial_limits(n, t, cutoff) == (accepted[0], accepted[-1])
    assert sum(pmf[k] for k in range(n + 1) if k not in accepted) <= 2 * cutoff


def test_strict_boundary_plant_and_fit_wide_k():
    one = plan_for()
    many = fit.prepare_fit(
        fit.load_roster(),
        tuple(
            fit.ShareFamily(name, declaration(), (cell(),))
            for name in fit.DRAWN_FAMILIES
            if name != "EMPLOYMENT_GENDER"
        ),
        employment_gender=gender_spec((cell(),), declaration()),
    )
    assert many.family_size == len(fit.DRAWN_FAMILIES)
    lo, hi = fit.binomial_limits(400, F(3, 10), fit.tail_level(many.family_size))
    assert fit.share_outcome(many, "NATIONALITY", ((lo, 400 - lo),)) == "PASS"
    assert fit.share_outcome(many, "NATIONALITY", ((hi, 400 - hi),)) == "PASS"
    assert (
        fit.share_outcome(many, "NATIONALITY", ((lo - 1, 401 - lo),))
        == "FIT_OUT_OF_TOLERANCE"
    )
    assert (
        fit.share_outcome(one, "NATIONALITY", ((lo, 400 - lo),))
        == "FIT_OUT_OF_TOLERANCE"
    )
    assert fit.tests_in_cell(2) == 1
    assert fit.tests_in_cell(3) == 3
    assert (
        fit.fit_family_size((fit.ShareFamily("NATIONALITY", declaration(), (cell(),)),))
        == 1
    )


@pytest.mark.parametrize(
    "field",
    [
        "numerator",
        "denominator",
        "target_population",
        "unit",
        "weights",
        "conditional_independence",
        "eligibility",
    ],
)
def test_missing_producer_field_never_passes(field):
    p = plan_for(decl=declaration(**{field: None}))
    assert fit.share_outcome(p, "NATIONALITY", ((120, 280),)) == "MISSING_DECLARATIONS"


@pytest.mark.parametrize("method", [None, "poisson", "mixture"])
def test_missing_or_unknown_mechanism_is_gap(method):
    p = plan_for(decl=declaration(mechanism=method))
    assert fit.share_outcome(p, "NATIONALITY", ((120, 280),)) == "MISSING_METHOD"


def test_finite_population_wrong_binomial_law_plant():
    p = plan_for(
        cells=(cell(50, F(3, 10), population=100, marked=(30, 70)),),
        decl=declaration(mechanism="without_replacement"),
    )
    assert fit.share_outcome(p, "NATIONALITY", ((10, 40),)) == "FIT_OUT_OF_TOLERANCE"
    b = plan_for(cells=(cell(50, F(3, 10)),))
    assert fit.share_outcome(b, "NATIONALITY", ((10, 40),)) == "PASS"
    assert sum(fit.hypergeometric_pmf(100, 30, 50).values()) == 1


def test_weighted_convolution_against_all_outcomes_and_unreachable_count():
    units = ((1, F(1, 3)), (3, F(1, 2)), (2, F(2, 3)))
    oracle = {}
    for bits in product((False, True), repeat=len(units)):
        count, probability = 0, F(1)
        for (weight, probability_on), on in zip(units, bits, strict=True):
            count += weight if on else 0
            probability *= probability_on if on else 1 - probability_on
        oracle[count] = oracle.get(count, F()) + probability
    assert fit.weighted_bernoulli_pmf(units) == oracle
    assert not fit.pmf_tail_pass({0: F(1, 2), 99: F(1, 2)}, 1, fit.tail_level(1))


def test_repeated_trips_and_unequal_clusters_use_weighted_law():
    units = ((1, (F(1, 2), F(1, 2))), (99, (F(1, 2), F(1, 2))))
    c = cell(100, F(1, 2), units=units, weighted_computable=True)
    wrong = plan_for("ACCOMMODATION", (c,))
    assert fit.share_outcome(wrong, "ACCOMMODATION", ((99, 1),)) == "MISSING_METHOD"
    right = plan_for(
        "ACCOMMODATION",
        (c,),
        declaration(mechanism="weighted_independent", weights="cluster workers"),
    )
    assert fit.share_outcome(right, "ACCOMMODATION", ((99, 1),)) == "PASS"
    unsupported = plan_for(
        "ACCOMMODATION",
        (replace(c, weighted_computable=False),),
        declaration(mechanism="weighted_independent"),
    )
    assert (
        fit.share_outcome(unsupported, "ACCOMMODATION", ((99, 1),)) == "MISSING_METHOD"
    )


def test_exact_allocation_rounding_and_non_vacuous_checks():
    p = plan_for(
        cells=(cell(10, F(1, 4)),),
        decl=declaration(mechanism="deterministic_allocation", rounding="half_even"),
    )
    assert p.family_size == 0
    assert fit.share_outcome(p, "NATIONALITY", ((2, 8),)) == "PASS"
    assert fit.share_outcome(p, "NATIONALITY", ((3, 7),)) == "FIT_EXACT_MISMATCH"
    missing = plan_for(decl=declaration(mechanism="deterministic_allocation"))
    assert (
        fit.share_outcome(missing, "NATIONALITY", ((120, 280),))
        == "MISSING_DECLARATIONS"
    )
    with pytest.raises(fit.CalibrationFitError, match="FIT_UNDEFINED"):
        fit.prepare_fit(
            fit.load_roster(),
            (fit.ShareFamily("NATIONALITY", declaration(), (cell(0),)),),
        )


@pytest.mark.parametrize(
    "name,n,t,good,bad",
    [
        ("NATIONALITY", 5000, F(4, 100), 200, 300),
        ("EMPLOYMENT_GENDER", 2000, F(12, 100), 240, 1000),
        ("MOVEMENT_AGE", 50000, F(3, 10), 15000, 15500),
        ("MOVEMENT_GENDER", 50000, F(7, 10), 35000, 25000),
        ("JOINERS", 10000, F(15, 1000), 150, 900),
        ("LEAVERS", 10000, F(15, 1000), 150, 10),
        ("ACCOMMODATION", 20000, F(65, 100), 13000, 6000),
        ("STALENESS", 20000, F(8, 100), 1600, 16000),
    ],
)
def test_declared_family_derivation_plants(name, n, t, good, bad):
    p = plan_for(name, (cell(n, t),))
    assert fit.share_outcome(p, name, ((good, n - good),)) == "PASS"
    assert fit.share_outcome(p, name, ((bad, n - bad),)) == "FIT_OUT_OF_TOLERANCE"


def series():
    return tuple(
        (F(p), F(v))
        for p, v in [
            (".10", 1000),
            (".25", 1500),
            (".50", 2500),
            (".75", 4000),
            (".90", 7000),
        ]
    )


@pytest.mark.parametrize("n", [1, 2, 21, 30, 101])
def test_spread_every_nonempty_group_exact_construction(n):
    s = series()
    values = tuple(
        F(round(fit.interpolate(s, F(i, n - 1) if n > 1 else F(1, 2))))
        for i in range(n)
    )
    assert fit.spread_check(values, s, F(1)) == "PASS"
    assert fit.hf7(values, F(1, 2)) > 0


def test_spread_tail_squeeze_and_post_repair_mean_plants():
    s = series()
    values = tuple(fit.interpolate(s, F(i, 100)) for i in range(101))
    squeezed = tuple(F(2500) + (v - 2500) * F(9, 10) for v in values)
    assert fit.hf7(squeezed, F(1, 2)) == F(2500)
    assert fit.spread_check(squeezed, s, F(1)) == "FIT_OUT_OF_TOLERANCE"
    altered = tuple(v + 50 if i >= 90 else v for i, v in enumerate(values))
    assert fit.spread_check(altered, s, F(1)) == "FIT_OUT_OF_TOLERANCE"
    assert fit.mean_check(F(5000), F(5600)) == "FIT_OUT_OF_TOLERANCE"
    assert fit.mean_check(F(5000), F(5500)) == "PASS"
    assert fit.mean_check(F(5000), F(4500)) == "PASS"
    assert fit.mean_check(F(5000), F(5000), "annual", "monthly") == "ANNUAL_AS_MONTHLY"


def test_size_own_classes_boundary_shift_and_small_coverage():
    anchor = (F(30), F(20), F(10), F(10), F(10), F(10), F(10))
    assert fit.size_check(anchor, (F(32), F(18), *anchor[2:]), 4000, 4000) == "PASS"
    assert (
        fit.size_check(anchor, (F(33), F(17), *anchor[2:]), 4000, 4000)
        == "FIT_OUT_OF_TOLERANCE"
    )
    assert fit.size_check(anchor, anchor, 999, 4000) == "UNSUPPORTED_COVERAGE"
    assert fit.size_check(anchor, anchor[:4], 4000, 4000) == "FIT_PUBLIC_SIZE_REBANDING"


def test_f15_tie_shortcut_plant_and_control():
    bad = tuple(map(F, (9000, 1500, 9000, 9000, 1000, 1000, 3000, 1200)))
    prices = tuple(map(F, (20, 30, 10, 20, 10, 10, 20, 30)))
    assert fit.f15_check(bad, prices, F(3, 10)) == "FIT_OUT_OF_TOLERANCE"
    good = tuple(map(F, (3000, 3000, 3000, 9000, 1500, 1200, 3000, 3000)))
    prices_good = tuple(map(F, (30, 20, 30, 10, 10, 10, 30, 20)))
    assert fit.f15_check(good, prices_good, F(3, 10)) == "PASS"
    assert fit.f15_check((F(1), F(1)), (F(1), F(2)), F(3, 10)) == "FIT_UNDEFINED"


def test_shape_flat_plants_and_open_tolerances():
    rows = (
        (F(1, 5), F(2, 5), F(2, 5)),
        (F(1, 5), F(1, 5), F(3, 5)),
        (F(1, 5), F(3, 10), F(1, 2)),
    )
    tau = fit.loo_median_gap(rows)
    assert tau == F(3, 20)
    assert fit.shape_check((F(1, 3),) * 3, rows, tau) == "FIT_OUT_OF_TOLERANCE"
    assert fit.shape_check((F(1, 4), F(1, 4), F(1, 2)), rows, tau) == "PASS"
    assert fit.shape_check(rows[0], rows, None) == "MISSING_TOLERANCE"
    assert fit.shape_check(rows[0], rows[:2], tau) == "UNSUPPORTED_COVERAGE"
    assert (
        fit.shape_check((F(1, 3),) * 3, ((F(1, 3),) * 3,) * 3, F(0))
        == "UNSUPPORTED_COVERAGE"
    )


def test_perfect_open_families_never_pass():
    p = fit.prepare_fit(fit.load_roster())
    summary = fit.evaluate_fit(
        p,
        fit.FitInputs(),
        grant=fit.SandboxGrant(frozenset({"invented"}), "invented"),
        needed_mounts=frozenset({"invented"}),
        needed_role="invented",
    )
    gaps = {r.check_id: r.gap_reason for r in summary.gaps}
    assert gaps["F19"] == "MISSING_DECLARATIONS"
    assert gaps["F21"] == gaps["X1"] == "MISSING_TOLERANCE"
    assert (
        gaps["INTERNATIONAL_VISITORS"] == gaps["OTHER_CORRELATIONS"] == "MISSING_METHOD"
    )
    assert not summary.complete
    assert fit.x1_check((F(1), F(2)), (F(1), F(2))) == "MISSING_TOLERANCE"
    assert fit.additional_correlations(()) == "MISSING_METHOD"
    assert (
        fit.additional_correlations(("construction_assumption",)) == "FIT_SPEC_MISSING"
    )


def test_movement_declaration_consumed_without_person_recomputation():
    from eii_custodian.mobility.declarations import (
        DeclarationContext,
        MovementDeclaration,
    )

    context = DeclarationContext("invented", "invented", Decimal(10), False, "persons")
    d = MovementDeclaration(
        "inputs.movement_nationality_split",
        context,
        (("invented_a", Decimal(3)), ("invented_b", Decimal(7))),
        None,
        "ASSUMED",
        "ASSUMED",
        "origin_zone_contributions",
        "simulated contributors",
        "category persons",
        "all persons",
        "expanded_persons",
        "aggregate identity",
        mechanism="aggregation",
        rule="exact",
    )
    expected = d.expected()
    assert fit.movement_outcome(d, expected) == "PASS"
    assert (
        fit.movement_outcome(
            d, (("invented_a", Decimal(4)), ("invented_b", Decimal(6)))
        )
        == "FIT_EXACT_MISMATCH"
    )
    assert (
        fit.movement_outcome(
            replace(d, context=replace(context, dimensions=("person_id",))), expected
        )
        == "FIT_RECORD_JOIN_FORBIDDEN"
    )
    assert (
        fit.movement_outcome(replace(d, name="inputs.international_visitors"), expected)
        == "MISSING_METHOD"
    )


def test_hourly_handoff_identity_eligibility_weather_off():
    from eii_custodian.mobility.cache_admission import HourlyShapeWeatherDeclaration

    d = HourlyShapeWeatherDeclaration(
        "busy_besttime",
        "invented",
        "invented",
        "invented",
        "invented",
        "a" * 64,
        "b" * 64,
        (("invented", "weekday", True),),
        None,
    )
    assert fit.hourly_outcome(d, "b" * 64) == "MISSING_TOLERANCE"
    assert (
        fit.hourly_outcome(
            replace(d, eligibility=(("invented", "weekday", False),)), "b" * 64
        )
        == "UNSUPPORTED_COVERAGE"
    )
    assert (
        fit.hourly_outcome(replace(d, comparison_treatment="weather_on"), "b" * 64)
        == "FIT_INPUT"
    )
    assert fit.hourly_outcome(d, "c" * 64) == "FIT_INPUT"


def pay_evidence(tmp_path):
    from custodian.tests.test_worldgen_wages_guards import build, fixture

    from eii_custodian.worldgen.calibration.selection import Selection
    from eii_custodian.worldgen.employment.stock import read_december_stock
    from eii_custodian.worldgen.wages.levels import FitSpec

    inputs = fixture(tmp_path)
    inputs["fit"] = FitSpec(
        "hyndman_fan_type7",
        "covered_private",
        "2025-12",
        "Qhat(p)/Qstar(p)",
        "fit.salary_spread.tolerance",
    )
    pay = build(inputs)
    stock = read_december_stock(
        inputs["stock_folder"],
        inputs["register_keys"],
        input_record=inputs["input_record"],
    )
    return fit.PayEvidence(
        pay,
        stock,
        inputs["employers"],
        inputs["policy"],
        inputs["further"],
        inputs["pay_format"],
        inputs["fit"],
        Selection((), (), "not_drawn"),
        (),
        inputs["declared"],
    )


def test_final_pay_adapter_keeps_pending_artifacts_and_stock_bytes(tmp_path):
    evidence = pay_evidence(tmp_path)
    result = fit.pay_outcomes(evidence)
    # The invented A2 fixture has a below-floor source quantile: it cannot pass.
    assert result["SPREAD"] == "FIT_OUT_OF_TOLERANCE"
    assert result["MEANS"] == "MISSING_DECLARATIONS"
    assert evidence.pay.spread_status == evidence.pay.mean_status == "pending S4-T12"
    assert evidence.pay.metadata["checks"][1]["passed"] is False
    before = {p.name: p.read_bytes() for p in (tmp_path / "stock").iterdir()}
    fit.pay_outcomes(evidence)
    assert before == {p.name: p.read_bytes() for p in (tmp_path / "stock").iterdir()}


@pytest.mark.parametrize(
    "plant",
    [
        "missing_fit",
        "estimator",
        "population",
        "period",
        "ratio",
        "tolerance",
        "removed_member",
        "basic_floor",
        "nonpositive_net",
        "duplicate_key",
    ],
)
def test_pay_adapter_plants(tmp_path, plant):
    e = pay_evidence(tmp_path)
    if plant == "missing_fit":
        e = replace(e, spec=None)
    elif plant in {"estimator", "population", "period", "ratio", "tolerance"}:
        field = {
            "estimator": "estimator",
            "population": "population",
            "period": "period",
            "ratio": "ratio_definition",
            "tolerance": "tolerance_ref",
        }[plant]
        e = replace(e, spec=replace(e.spec, **{field: "invented"}))
    else:
        rows = list(e.pay.reference)
        if plant == "removed_member":
            rows = rows[1:]
        elif plant == "duplicate_key":
            rows.append(rows[0])
        else:
            key = (
                "reference_basic_qar" if plant == "basic_floor" else "reference_net_qar"
            )
            rows[0] = {**rows[0], key: "1" if plant == "basic_floor" else "0"}
        e = replace(e, pay=replace(e.pay, reference=tuple(rows)))
    result = fit.pay_outcomes(e)
    expected = (
        "PAY_FIT_SPEC_MISSING"
        if plant
        in {"missing_fit", "estimator", "population", "period", "ratio", "tolerance"}
        else "FIT_EXACT_MISMATCH"
    )
    assert result["SPREAD"] == expected


def test_float_cannot_decide_production_fit():
    with pytest.raises(fit.CalibrationFitError, match="FIT_INPUT"):
        fit.f15_check((1.0, 2.0), (1.0, 2.0), F(1))
    with pytest.raises(fit.CalibrationFitError, match="FIT_INPUT"):
        fit.mean_check(5000.0, 5000.0)


def test_missing_fixed_declaration_never_passes_and_independent_check_runs():
    p = fit.prepare_fit(fit.load_roster())
    inputs = fit.FitInputs(fixed=(fit.FixedEvidence("F11", (F(5000),), (F(5000),)),))
    summary = fit.evaluate_fit(
        p,
        inputs,
        grant=fit.SandboxGrant(frozenset({"invented"}), "invented"),
        needed_mounts=frozenset({"invented"}),
        needed_role="invented",
    )
    assert fit.FitGapRow("F11", "MISSING_DECLARATIONS") in summary.gaps


@pytest.mark.parametrize("flow", [False, True])
@pytest.mark.parametrize("kind", ["age", "gender"])
def test_actual_part_b_constructor_is_used_by_fit(kind, flow):
    from custodian.tests.mobility_fixtures import chain
    from custodian.tests.test_mobility_declarations import context

    from eii_custodian.mobility.declarations import (
        declare_movement_age_split,
        declare_movement_gender_split,
    )

    d = (
        declare_movement_age_split if kind == "age" else declare_movement_gender_split
    )(chain(), context(flow=flow))
    assert fit.movement_outcome(d, d.expected()) == "PASS"
    assert fit.movement_outcome(d, d.project(Decimal(100), 3)) == "FIT_EXACT_MISMATCH"
    assert (
        fit.movement_outcome(
            replace(d, context=replace(d.context, denominator_unit="distinct_persons")),
            d.expected(),
        )
        == "MISSING_METHOD"
    )
    # Box of S4-T09: method, denominator and population are there and are asked for.
    for missing in (
        "method",
        "version",
        "numerator",
        "denominator",
        "target_population",
    ):
        assert (
            fit.movement_outcome(replace(d, **{missing: ""}), d.expected())
            == "MISSING_DECLARATIONS"
        ), missing


def test_the_hourly_check_declares_method_denominator_and_population(tmp_path):
    """Box of S4-T09: the producer says all three before the fit sees a visit."""
    from custodian.tests.cache_admission_fixtures import busyness_cache

    from eii_custodian.mobility.cache_admission import declare_hourly_shape_weather

    d = declare_hourly_shape_weather(
        tmp_path / "cache", tmp_path / "repo", busyness_cache(tmp_path)
    )
    (row,) = (entry for entry in fit.load_roster() if entry.check_id == "F21")
    assert row.required_declaration[0] == d.name
    assert (d.method, d.version) == ("C26", "SYN-86")
    assert d.denominator == row.denominator
    assert d.numerator == "simulated discretionary visits of the hour"
    assert d.population == (
        "simulated discretionary visits by category group and day type, "
        "each group with a pooled shape"
    )
    assert fit.hourly_outcome(d, d.public_cache_identity) == "MISSING_TOLERANCE"
    for missing in ("method", "version", "numerator", "denominator", "population"):
        assert (
            fit.hourly_outcome(replace(d, **{missing: ""}), d.public_cache_identity)
            == "MISSING_DECLARATIONS"
        ), missing


def test_actual_hourly_handoff_constructor_is_consumed(tmp_path):
    from custodian.tests.cache_admission_fixtures import busyness_cache, weather_cache

    from eii_custodian.mobility.cache_admission import declare_hourly_shape_weather

    spec = busyness_cache(tmp_path)
    weather = weather_cache(tmp_path)
    d = declare_hourly_shape_weather(
        tmp_path / "cache", tmp_path / "repo", spec, weather_spec=weather
    )
    assert d.weather_source is not None
    # The current provenance intentionally omits the dated observations.
    # Bind its independent snapshot pin, never a digest from the candidate.
    pin = weather.snapshot.sha256
    assert (
        fit.hourly_outcome(d, d.public_cache_identity, weather_snapshot_sha256=pin)
        == "MISSING_TOLERANCE"
    )
    plan = fit.prepare_fit(
        fit.load_roster(), hourly_shape_weather=d, weather_snapshot_sha256=pin
    )
    grant = fit.SandboxGrant(frozenset({"invented"}), "invented")
    summary = fit.evaluate_fit(
        plan,
        fit.FitInputs(
            hourly_shape_weather=d, public_cache_identity=d.public_cache_identity
        ),
        grant=grant,
        needed_mounts=grant.mounts,
        needed_role=grant.role,
    )
    assert fit.FitGapRow("F21", "MISSING_TOLERANCE") in summary.gaps


def test_pay_median_shift_is_separate_exact_failure(tmp_path):
    e = pay_evidence(tmp_path)
    rows = tuple(
        {**r, "reference_net_qar": str(Decimal(r["reference_net_qar"]) + 1)}
        for r in e.pay.reference
    )
    out = fit.pay_outcomes(replace(e, pay=replace(e.pay, reference=rows)))
    assert out["SPREAD"] == "FIT_EXACT_MISMATCH"


@pytest.mark.parametrize(
    "check_id,method",
    [
        ("JOINERS", "weighted_independent"),
        ("STALENESS", "without_replacement"),
        ("EMPLOYMENT_GENDER", "without_replacement"),
    ],
)
def test_producer_method_must_be_permitted_for_the_family(check_id, method):
    p = plan_for(
        check_id,
        (cell(50, F(3, 10), population=100, marked=(30, 70)),),
        declaration(mechanism=method),
    )
    assert fit.share_outcome(p, check_id, ((15, 35),)) == "MISSING_METHOD"


def test_frozen_k_cannot_be_replaced_by_family_k():
    # Tampering with the pre-run plan is refused before candidate evaluation.
    p = plan_for()
    altered = replace(p, family_size=999)
    with pytest.raises(fit.CalibrationFitError, match="FIT_SPEC_MISSING"):
        fit.evaluate_fit(
            altered,
            fit.FitInputs(),
            grant=fit.SandboxGrant(frozenset({"invented"}), "invented"),
            needed_mounts=frozenset({"invented"}),
            needed_role="invented",
        )


def test_multicategory_families_and_omission_are_frozen():
    spec = cell(30, F(1, 3), targets=(F(1, 3),) * 3)
    p = plan_for("MOVEMENT_AGE", cells=(spec,))
    assert p.family_size == 3
    assert fit.share_outcome(p, "MOVEMENT_AGE", ((10, 10, 10),)) == "PASS"
    assert fit.share_outcome(p, "MOVEMENT_AGE", ()) == "FIT_REQUIRED_CHECK_MISSING"


def test_declaration_precedes_output_access_on_every_run():
    p = plan_for()
    invalid = replace(p, roster=p.roster[1:])

    class Poison:
        def __iter__(self):
            raise AssertionError("numerators read before binding")

    with pytest.raises(fit.CalibrationFitError, match="FIT_SPEC_MISSING"):
        fit.evaluate_fit(
            invalid,
            fit.FitInputs(shares=Poison()),
            grant=fit.SandboxGrant(frozenset({"invented"}), "invented"),
            needed_mounts=frozenset({"invented"}),
            needed_role="invented",
        )


def test_part_b_declarations_are_frozen_before_any_movement_numerators():
    from custodian.tests.mobility_fixtures import chain
    from custodian.tests.test_mobility_declarations import context

    from eii_custodian.mobility.declarations import declare_movement_gender_split

    d = declare_movement_gender_split(chain(), context())
    p = fit.prepare_fit(fit.load_roster(), movement=(d,))
    grant = fit.SandboxGrant(frozenset({"invented"}), "invented")
    with pytest.raises(fit.CalibrationFitError, match="FIT_REQUIRED_CHECK_MISSING"):
        fit.evaluate_fit(
            p,
            fit.FitInputs(),
            grant=grant,
            needed_mounts=grant.mounts,
            needed_role=grant.role,
        )
    summary = fit.evaluate_fit(
        p,
        fit.FitInputs(movement=((d, d.expected()),)),
        grant=grant,
        needed_mounts=grant.mounts,
        needed_role=grant.role,
    )
    assert next(r for r in summary.checks if r.check_id == "MOVEMENT_GENDER").passed


def test_employment_gender_uses_gender_state_not_a_boolean(tmp_path):
    from custodian.tests.test_calibration_selection import _further

    p = fit.prepare_fit(fit.load_roster())
    grant = fit.SandboxGrant(frozenset({"invented"}), "invented")
    summary = fit.evaluate_fit(
        p,
        fit.FitInputs(
            shares=(("EMPLOYMENT_GENDER", ((120, 280),)),),
            further=_further(tmp_path),
        ),
        grant=grant,
        needed_mounts=grant.mounts,
        needed_role=grant.role,
    )
    assert (
        next(r for r in summary.gaps if r.check_id == "EMPLOYMENT_GENDER").gap_reason
        == "NOT_DRAWN"
    )


def test_supported_f15_reaches_value_free_fit_summary():
    e = next(e for e in fit.load_roster() if e.check_id == "F15")
    wages = tuple(map(F, (3000, 3000, 3000, 9000, 1500, 1200, 3000, 3000)))
    prices = tuple(map(F, (30, 20, 30, 10, 10, 10, 30, 20)))
    rank = fit.RankEvidence(
        wages,
        prices,
        F(3, 10),
        e,
        True,
        source=fit.SourceChain(
            "invented",
            "invented",
            "invented",
            "invented",
            "invented",
            "a" * 64,
            "2025-12",
            "invented",
            "invented",
        ),
    )
    homes = declare_home_checks()
    p = fit.prepare_fit(fit.load_roster(), home_checks=homes)
    grant = fit.SandboxGrant(frozenset({"invented"}), "invented")
    summary = fit.evaluate_fit(
        p,
        fit.FitInputs(residence_rank=rank, home_checks=homes),
        grant=grant,
        needed_mounts=grant.mounts,
        needed_role=grant.role,
    )
    assert next(r for r in summary.checks if r.check_id == "F15").passed
    gap = fit.rank_outcome(replace(rank, published_district_medians=False))
    assert gap == "UNSUPPORTED_COVERAGE"


def test_size_adapter_preserves_seven_public_classes_and_own_measure():
    from eii_custodian.worldgen.calibration.selection import (
        Anchor,
        Selection,
        SourceChain,
    )

    source = SourceChain(
        "sec_hr_size",
        "invented",
        "invented",
        "invented",
        "invented",
        "a" * 64,
        "invented",
        "invented",
        "invented",
    )
    names = tuple("invented_" + c for c in "abcdefg")
    anchors = tuple(
        Anchor(
            "size",
            "sec_hr_size",
            "invented",
            "establishments",
            "invented",
            "invented",
            name,
            name,
            F(1000),
            "public",
            source,
        )
        for name in names
    )
    selection = Selection(anchors, (), "not_drawn")
    declared = next(e for e in fit.load_roster() if e.check_id == "SIZE")
    evidence = fit.SizeEvidence(
        selection,
        tuple((name, F(1000)) for name in names),
        names,
        "establishments",
        declared,
    )
    assert fit.size_outcome(evidence) == "PASS"
    assert (
        fit.size_outcome(replace(evidence, measure="employees"))
        == "MISSING_DECLARATIONS"
    )
    assert (
        fit.size_outcome(replace(evidence, source_classes=names[:4]))
        == "FIT_PUBLIC_SIZE_REBANDING"
    )
    assert (
        fit.size_outcome(replace(evidence, world=evidence.world[:4]))
        == "FIT_PUBLIC_SIZE_REBANDING"
    )
    assert (
        fit.size_outcome(replace(evidence, declaration=None)) == "MISSING_DECLARATIONS"
    )


def test_pay_adapter_remeasures_public_means_after_final_repairs(tmp_path):
    from eii_custodian.worldgen.calibration.selection import (
        Anchor,
        Selection,
        SourceChain,
    )
    from eii_custodian.worldgen.wages.levels import MeanAdmission

    e = pay_evidence(tmp_path)
    final_mean = sum((F(r["reference_net_qar"]) for r in e.pay.reference), F()) / len(
        e.pay.reference
    )
    source = SourceChain(
        "wage_occ",
        "invented",
        "invented",
        "invented",
        "invented",
        "a" * 64,
        "2025-12",
        "invented",
        "invented",
    )
    anchor = Anchor(
        "pay",
        "wage_occ",
        "2025-12",
        "monthly_average_wage",
        "covered_private",
        "1",
        "1",
        "",
        final_mean,
        "public",
        source,
    )
    a = MeanAdmission(
        "wage_occ", "1", "net", "covered_private", "2025-12", "occupation", ("1",), True
    )
    passing = replace(
        e, admissions=(a,), selection=Selection((anchor,), (), "not_drawn")
    )
    assert fit.pay_outcomes(passing)["MEANS"] == "PASS"
    failing = replace(
        passing,
        selection=Selection(
            (replace(anchor, value=final_mean / F(112, 100)),), (), "not_drawn"
        ),
    )
    assert fit.pay_outcomes(failing)["MEANS"] == "FIT_OUT_OF_TOLERANCE"
    # The private denominator would pass here. Only the public one is lawful.
    asymmetric = replace(
        passing,
        selection=Selection(
            (replace(anchor, value=final_mean / F(111, 100)),), (), "not_drawn"
        ),
    )
    assert fit.pay_outcomes(asymmetric)["MEANS"] == "FIT_OUT_OF_TOLERANCE"


def test_rule_b_endpoint_sparse_and_crossing_fixed_band_plants():
    c = fit.tail_level(1000)
    assert fit.binomial_limits(1000, F(2, 100), c)[0] > 0
    assert fit.binomial_limits(10, F(1, 100), fit.tail_level(1)) == (0, 1)
    lo, hi = fit.binomial_limits(2000, F(12, 100), c)
    assert lo <= 298 <= hi
    lo, hi = fit.binomial_limits(5000, F(4, 100), c)
    assert not lo <= 280 <= hi


def test_weighted_repeated_trips_keep_person_trip_expectation():
    weights = tuple(1 + i % 3 for i in range(30))
    units = tuple((w, (F(3, 10), F(7, 10))) for w in weights)
    n = sum(weights)
    spec = cell(n, F(3, 10), units=units, weighted_computable=True)
    right = plan_for(
        "MOVEMENT_AGE",
        (spec,),
        declaration(
            mechanism="weighted_independent",
            unit="person_trips",
            weights="per_person_trips",
        ),
    )
    assert fit.share_outcome(right, "MOVEMENT_AGE", ((18, 42),)) == "PASS"
    wrong = plan_for(
        "MOVEMENT_AGE",
        (spec,),
        declaration(unit="person_trips", weights="per_person_trips"),
    )
    assert fit.share_outcome(wrong, "MOVEMENT_AGE", ((18, 42),)) == "MISSING_METHOD"


def test_empty_movement_cell_never_passes():
    from eii_custodian.mobility.declarations import (
        DeclarationContext,
        MovementDeclaration,
    )

    d = MovementDeclaration(
        "inputs.movement_nationality_split",
        DeclarationContext("invented", "invented", Decimal(10), False, "persons"),
        (),
        None,
        "ASSUMED",
        "ASSUMED",
        "invented",
        "invented",
        "invented",
        "invented",
        "expanded_persons",
        "invented",
        mechanism="aggregation",
        rule="exact",
    )
    assert fit.movement_outcome(d, ()) == "FIT_UNDEFINED"


def test_record_flow_denominator_and_closure_plants_at_frozen_fit_wide_k():
    # Decision 0062 values 12 and 13, invented previous covered stock.
    specs = (cell(1000000, F(15, 1000)),) + (cell(2, F(1, 2)),) * 999
    for name, good, bad in (("JOINERS", 15000, 15750), ("LEAVERS", 15000, 14000)):
        p = plan_for(name, specs)
        assert p.family_size == 1000
        controls = ((good, 1000000 - good),) + ((1, 1),) * 999
        planted = ((bad, 1000000 - bad), *controls[1:])
        assert fit.share_outcome(p, name, controls) == "PASS"
        assert fit.share_outcome(p, name, planted) == "FIT_OUT_OF_TOLERANCE"


def test_record_worker_weighted_accommodation_plant():
    specs = (cell(200000, F(65, 100)),) + (cell(2, F(1, 2)),) * 999
    p = plan_for("ACCOMMODATION", specs)
    assert (
        fit.share_outcome(p, "ACCOMMODATION", ((130000, 70000),) + ((1, 1),) * 999)
        == "PASS"
    )
    assert (
        fit.share_outcome(p, "ACCOMMODATION", ((60000, 140000),) + ((1, 1),) * 999)
        == "FIT_OUT_OF_TOLERANCE"
    )


def test_f15_missing_source_chain_is_a_gap():
    entry = next(e for e in fit.load_roster() if e.check_id == "F15")
    evidence = fit.RankEvidence((F(1), F(2)), (F(1), F(2)), F(1), entry, True)
    assert fit.rank_outcome(evidence) == "MISSING_DECLARATIONS"


def test_census_without_a_producer_comparison_method_remains_a_gap():
    assert fit.fixed_outcome("CENSUS", (F(100),), (F(100),)) == "MISSING_DECLARATIONS"
    e = next(e for e in fit.load_roster() if e.check_id == "CENSUS")
    assert e.tolerance_ref is None


def test_hourly_optional_weather_lineage_is_consumed(tmp_path):
    from custodian.tests.cache_admission_fixtures import busyness_cache, weather_cache

    from eii_custodian.mobility.cache_admission import declare_hourly_shape_weather

    spec = busyness_cache(tmp_path)
    weather = weather_cache(tmp_path)
    d = declare_hourly_shape_weather(
        tmp_path / "cache", tmp_path / "repo", spec, weather_spec=weather
    )
    assert fit.hourly_outcome(d, d.public_cache_identity) == "MISSING_DECLARATIONS"
    assert (
        fit.hourly_outcome(
            replace(d, weather_source=replace(d.weather_source, publisher="")),
            d.public_cache_identity,
            weather_snapshot_sha256=weather.snapshot.sha256,
        )
        == "MISSING_DECLARATIONS"
    )
    assert (
        fit.hourly_outcome(
            replace(d, weather_source=replace(d.weather_source, sha256="c" * 64)),
            d.public_cache_identity,
            weather_snapshot_sha256=weather.snapshot.sha256,
        )
        == "FIT_INPUT"
    )


def test_movement_declared_projection_and_source_lineage_cannot_drift():
    from custodian.tests.mobility_fixtures import chain
    from custodian.tests.test_mobility_declarations import context

    from eii_custodian.mobility.declarations import declare_movement_gender_split

    d = declare_movement_gender_split(chain(), context(flow=True))
    assert (
        fit.movement_outcome(replace(d, written_unit="vehicle_trips"), d.expected())
        == "MISSING_METHOD"
    )
    assert (
        fit.movement_outcome(
            replace(d, source=replace(d.source, publisher="")), d.expected()
        )
        == "MISSING_DECLARATIONS"
    )


@pytest.mark.parametrize(
    "resolved,unknown,passed",
    [("0.97", "0.01", True), ("0.97", "0.02", False), ("0.96", "0.01", False)],
    ids=["boundary_control", "unknown_boundary_refused", "unresolved_refused"],
)
def test_unknown_housing_quality_is_routed_to_the_safe_report(
    resolved, unknown, passed
):
    roster = fit.load_roster()
    entry = next(e for e in roster if e.check_id == "UNKNOWN_HOUSING")
    evidence = fit.FixedEvidence(
        "UNKNOWN_HOUSING",
        (F(resolved), F(unknown)),
        (F(97, 100), F(2, 100)),
        declaration=entry,
    )
    grant = fit.SandboxGrant(frozenset({"invented"}), "invented")
    summary = fit.evaluate_fit(
        fit.prepare_fit(roster, home_checks=declare_home_checks()),
        fit.FitInputs(fixed=(evidence,), home_checks=declare_home_checks()),
        grant=grant,
        needed_mounts=grant.mounts,
        needed_role=grant.role,
    )
    assert (
        next(r for r in summary.checks if r.check_id == "UNKNOWN_HOUSING").passed
        is passed
    )


@pytest.mark.parametrize("basis", ["basic", "net"])
def test_spread_inclusive_half_quantum_boundary(basis):
    s = series() if basis == "basic" else tuple((p, v + 100) for p, v in series())
    construction = tuple(fit.interpolate(s, F(i, 100)) for i in range(101))
    for shift, expected in (
        (F(1, 2), "PASS"),
        (F(1, 2) + F(1, 1000), "FIT_OUT_OF_TOLERANCE"),
    ):
        values = tuple(v + shift if i >= 90 else v for i, v in enumerate(construction))
        assert fit.spread_check(values, s, F(1)) == expected


@pytest.mark.parametrize("target,observed", [(F(1, 40), (1, 0)), (F(39, 40), (0, 1))])
def test_binomial_tail_equality_is_inclusive(target, observed):
    assert fit.binomial_limits(1, target, fit.tail_level(1)) == (0, 1)
    plan = plan_for(cells=(cell(1, target),))
    assert fit.share_outcome(plan, "NATIONALITY", (observed,)) == "PASS"


@pytest.mark.parametrize(
    "n,target,k,limits",
    [
        (5, F(3, 10), 1, (0, 4)),
        (5000, F(4, 100), 1000, (146, 258)),
        (2000, F(12, 100), 1000, (183, 301)),
        (50000, F(3, 10), 1000, (14585, 15417)),
        (50000, F(7, 10), 1000, (34583, 35415)),
        (20000, F(8, 100), 1000, (1447, 1758)),
        (200000, F(65, 100), 1000, (129134, 130864)),
        (1000000, F(15, 1000), 1000, (14510, 15495)),
        (1000, F(2, 100), 1000, (5, 40)),
        (400, F(3, 10), 20, (93, 148)),
    ],
)
def test_decision_0062_worked_binomial_limits(n, target, k, limits):
    assert fit.binomial_limits(n, target, fit.tail_level(k)) == limits


def test_pay_floor_comes_from_exact_manifest_value(tmp_path, monkeypatch):
    import yaml

    e = pay_evidence(tmp_path)
    rows = tuple(
        {**r, "reference_basic_qar": "1050", "reference_net_qar": "3000"}
        for r in e.pay.reference
    )
    salary = replace(
        e.further.salary,
        rows=tuple(
            {**r, "pay": "1050" if r["basis"] == "basic" else "3000"}
            for r in e.further.salary.rows
        ),
    )
    e = replace(
        e, pay=replace(e.pay, reference=rows), further=replace(e.further, salary=salary)
    )
    manifest = {
        "wage.minimum": {"status": "ANCHORED", "value": "1100", "unit": "QAR/month"}
    }
    folder = tmp_path / "invented_repo" / "custodian" / "worldgen"
    folder.mkdir(parents=True)
    path = folder / "calibration_manifest.yaml"
    path.write_text(yaml.safe_dump(manifest))
    monkeypatch.setattr(fit, "repository_root", lambda: folder.parent.parent)
    assert fit.pay_outcomes(e) == {
        "SPREAD": "FIT_EXACT_MISMATCH",
        "MEANS": "FIT_EXACT_MISMATCH",
    }
    # Pin exact decimal interpretation too: neither binary float nor rounding down.
    manifest["wage.minimum"]["value"] = "1050.0001"
    path.write_text(yaml.safe_dump(manifest))
    assert fit.pay_outcomes(e)["SPREAD"] == "FIT_EXACT_MISMATCH"
    manifest["wage.minimum"]["value"] = "1050"
    path.write_text(yaml.safe_dump(manifest))
    assert fit.pay_outcomes(e)["SPREAD"] == "PASS"


def test_nationality_subdivision_refused_before_family_size(monkeypatch):
    def poison(*args):
        raise AssertionError("family size accessed before nationality guard")

    monkeypatch.setattr(fit, "fit_family_size", poison)
    family = fit.ShareFamily(
        "NATIONALITY", declaration(), (cell(30, targets=(F(1, 3),) * 3),)
    )
    with pytest.raises(
        fit.CalibrationFitError, match=r"^FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION$"
    ):
        fit.prepare_fit(fit.load_roster(), (family,))


def test_nationality_direct_and_full_evaluator_subdivision_probe(tmp_path):
    from eii_custodian.worldgen.calibration.fit_report import write_fit_report

    family = fit.ShareFamily(
        "NATIONALITY", declaration(), (cell(30, targets=(F(1, 3),) * 3),)
    )
    plan = fit.FitPlan(fit.load_roster(), (family,), 3)
    assert (
        fit.share_outcome(plan, "NATIONALITY", ((10, 10, 10),))
        == "FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION"
    )
    grant = fit.SandboxGrant(frozenset({"invented"}), "invented")
    destination = tmp_path / "refused.json"
    with pytest.raises(
        fit.CalibrationFitError, match=r"^FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION$"
    ):
        summary = fit.evaluate_fit(
            plan,
            fit.FitInputs(shares=(("NATIONALITY", ((10, 10, 10),)),)),
            grant=grant,
            needed_mounts=grant.mounts,
            needed_role=grant.role,
        )
        write_fit_report(destination, summary)
    assert not destination.exists()


def test_public_sex_worker_target_full_evaluator_probe(tmp_path):
    from custodian.tests.test_calibration_selection import _further

    from eii_custodian.worldgen.calibration.fit_report import write_fit_report
    from eii_custodian.worldgen.calibration.further import GenderState

    further = _further(tmp_path)
    table = replace(further.nationality, role="gender_mix")
    further = replace(further, gender=GenderState("drawn", table))
    family = fit.ShareFamily(
        "EMPLOYMENT_GENDER",
        declaration(target_population="Public sex worker target"),
        (cell(),),
    )
    plan = fit.FitPlan(fit.load_roster(), (family,), 1)
    grant = fit.SandboxGrant(frozenset({"invented"}), "invented")
    destination = tmp_path / "refused.json"
    with pytest.raises(fit.CalibrationFitError, match=r"^PUBLIC_SEX_JOIN_FORBIDDEN$"):
        summary = fit.evaluate_fit(
            plan,
            fit.FitInputs(
                shares=(("EMPLOYMENT_GENDER", ((120, 280),)),), further=further
            ),
            grant=grant,
            needed_mounts=grant.mounts,
            needed_role=grant.role,
        )
        write_fit_report(destination, summary)
    assert not destination.exists()


@pytest.mark.parametrize(
    "categories", [(), ("non_qatari", "qatari"), ("syn_alpha", "syn_beta")]
)
def test_nationality_requires_declared_qatari_complement_categories(categories):
    family = fit.ShareFamily(
        "NATIONALITY", declaration(categories=categories), (cell(),)
    )
    with pytest.raises(
        fit.CalibrationFitError, match=r"^FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION$"
    ):
        fit.prepare_fit(fit.load_roster(), (family,))
    plan = fit.FitPlan(fit.load_roster(), (family,), 1)

    class Poison:
        def __len__(self):
            raise AssertionError("numerator read before nationality categories")

    assert (
        fit.share_outcome(plan, "NATIONALITY", Poison())
        == "FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION"
    )
