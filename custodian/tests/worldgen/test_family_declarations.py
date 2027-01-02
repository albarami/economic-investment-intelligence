"""Written family declarations before the fit reads a value (S4-T11)."""

from dataclasses import fields, replace
from decimal import Decimal
from fractions import Fraction

import pytest
from custodian.tests.test_calibration_fit import cell, declaration
from custodian.tests.test_calibration_fit_guards import evaluate
from custodian.tests.worldgen.test_fit_inputs import (
    GRANT,
    MOUNTS,
    ROLE,
    _complete_run,
)
from custodian.tests.worldgen.test_sealed_world_fidelity import history

from eii_custodian.worldgen import family_declarations as families
from eii_custodian.worldgen import fidelity
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.calibration.selection import (
    Anchor,
    PrivateCheck,
    Selection,
    SourceChain,
)
from eii_custodian.worldgen.fit_inputs import fit_inputs
from eii_custodian.worldgen.wages.check_declarations import declare_pay_checks
from eii_custodian.worldgen.wages.levels import MeanAdmission

# Every figure below is invented for this test file.
INVENTED_CLASSES = tuple("invented_" + letter for letter in "abcdefg")
INVENTED_PERIOD = "2025-12"
INVENTED_POPULATION = "invented_covered_private"
INVENTED_SIZE_POPULATION = "invented_source_establishments"
INVENTED_MEAN = MeanAdmission(
    "wage_occ",
    "invented_occ",
    "net",
    "covered_private",
    INVENTED_PERIOD,
    "occupation",
    ("invented_occ",),
    True,
)


def _size(**changes):
    values = dict(
        source_classes=INVENTED_CLASSES,
        measure="establishments",
        population=INVENTED_SIZE_POPULATION,
        period=INVENTED_PERIOD,
        world_measure="establishments",
    )
    values.update(changes)
    return families.declare_public_size(**values)


def _mean(**changes):
    declared = families.declare_public_mean(INVENTED_MEAN)
    return replace(declared, **changes) if changes else declared


def _nationality(**changes):
    declared = families.declare_nationality_draw()
    if "declaration" in changes or any(
        key in {field.name for field in fields(declared.declaration)} for key in changes
    ):
        inner = {
            key: changes.pop(key)
            for key in list(changes)
            if key in {field.name for field in fields(declared.declaration)}
        }
        declared = replace(declared, declaration=replace(declared.declaration, **inner))
    return replace(declared, **changes) if changes else declared


def _plan(**handed):
    return fit.prepare_fit(fit.load_roster(), **handed)


def _complete():
    return dict(
        nationality_draw=families.declare_nationality_draw(),
        public_size_declaration=families.declare_public_size(
            source_classes=INVENTED_CLASSES,
            measure="establishments",
            population=INVENTED_SIZE_POPULATION,
            period=INVENTED_PERIOD,
            world_measure="establishments",
        ),
        public_means=(families.declare_public_mean(INVENTED_MEAN),),
    )


def _summary(plan, **handed):
    return evaluate(plan, fit.FitInputs(**handed))


def test_nationality_declaration_describes_one_mix_for_all_activities():
    declared = families.declare_nationality_draw()
    assert declared.name == "inputs.nationality_mix"
    inner = declared.declaration
    assert fit.declaration_gap(inner) is None
    assert inner.mechanism == "iid_equal_weight"
    assert inner.weights == "equal"
    assert inner.unit == "workers"
    assert "one mix" in inner.target_population
    assert "activity" in inner.conditional_independence
    assert declared.public_grain == "activity"
    assert declared.period == "2025-12"
    assert families.nationality_draw_outcome(declared) == "MISMATCHED_POPULATION"
    assert families.nationality_draw_outcome(declared) != fit.PASS


def test_nationality_against_public_activity_share_is_never_a_pass():
    handed = _complete()
    plan = _plan(**handed)
    # Invented counts that would sit inside a binomial band if the populations matched.
    summary = _summary(
        plan,
        shares=(("NATIONALITY", ((120, 280),)),),
        **handed,
    )
    gaps = {row.check_id: row.gap_reason for row in summary.gaps}
    assert gaps["NATIONALITY"] == "MISMATCHED_POPULATION"
    assert "NATIONALITY" not in {row.check_id for row in summary.checks}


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
def test_nationality_missing_field_is_missing_declarations(field):
    declared = _nationality(**{field: ""})
    assert families.nationality_draw_outcome(declared) == "MISSING_DECLARATIONS"


def test_nationality_missing_mechanism_is_missing_method():
    declared = _nationality(mechanism=None)
    assert families.nationality_draw_outcome(declared) == "MISSING_METHOD"


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"denominator": "invented other denominator"}, "MISSING_DECLARATIONS"),
        ({"target_population": "invented activity grain"}, "MISMATCHED_POPULATION"),
        ({"period": "invented-other-period"}, "MISMATCHED_PERIOD"),
    ],
)
def test_nationality_wrong_grain_is_a_named_gap(change, expected):
    declared = _nationality(**change)
    outcome = families.nationality_draw_outcome(declared)
    assert outcome == expected
    assert outcome != fit.PASS


def test_size_declaration_keeps_the_source_classes_and_measure():
    declared = _size()
    assert declared.name == "inputs.public_size.compatibility"
    assert declared.source_classes == INVENTED_CLASSES
    assert declared.measure == "establishments"
    assert declared.world_measure == declared.measure
    assert declared.numerator
    assert declared.denominator
    assert declared.population == INVENTED_SIZE_POPULATION
    assert declared.period == INVENTED_PERIOD
    assert (
        families.public_size_declaration_outcome(
            declared,
            source_classes=INVENTED_CLASSES,
            source_measure="establishments",
            source_population=INVENTED_SIZE_POPULATION,
            source_period=INVENTED_PERIOD,
        )
        is None
    )


def test_size_and_mean_methods_are_the_estimators_of_their_roster_rows():
    rows = {entry.check_id: entry for entry in fit.load_roster()}
    assert _size().method == rows["SIZE"].estimator
    assert _mean().method == rows["MEANS"].estimator


@pytest.mark.parametrize("method", ["", None, "invented other method"])
def test_size_without_its_method_is_missing_method(method):
    handed = _complete()
    declared = replace(handed["public_size_declaration"], method=method)
    outcome = families.public_size_declaration_outcome(
        declared,
        source_classes=INVENTED_CLASSES,
        source_measure="establishments",
        source_population=INVENTED_SIZE_POPULATION,
        source_period=INVENTED_PERIOD,
    )
    assert outcome == "MISSING_METHOD"
    handed["public_size_declaration"] = declared
    plan = _plan(**handed)
    for values in ({}, {"public_size": _size_evidence()}):
        summary = _summary(plan, **values, **handed)
        gaps = {row.check_id: row.gap_reason for row in summary.gaps}
        assert gaps["SIZE"] == "MISSING_METHOD"
        assert "SIZE" not in {row.check_id for row in summary.checks}


def test_size_world_measure_must_match_the_source_measure():
    declared = _size(world_measure="employees")
    outcome = families.public_size_declaration_outcome(
        declared,
        source_classes=INVENTED_CLASSES,
        source_measure="establishments",
        source_population=INVENTED_SIZE_POPULATION,
        source_period=INVENTED_PERIOD,
    )
    assert outcome == "MISSING_DECLARATIONS"
    assert outcome != fit.PASS


@pytest.mark.parametrize(
    "field",
    [
        "source_classes",
        "measure",
        "numerator",
        "denominator",
        "population",
        "period",
        "world_measure",
    ],
)
def test_size_missing_field_is_missing_declarations(field):
    empty = () if field == "source_classes" else ""
    declared = replace(_size(), **{field: empty})
    assert (
        families.public_size_declaration_outcome(
            declared,
            source_classes=INVENTED_CLASSES,
            source_measure="establishments",
            source_population=INVENTED_SIZE_POPULATION,
            source_period=INVENTED_PERIOD,
        )
        == "MISSING_DECLARATIONS"
    )


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        ({"source_measure": "employees"}, "MISSING_DECLARATIONS"),
        ({"source_population": "invented_other_population"}, "MISMATCHED_POPULATION"),
        ({"source_period": "invented-other-period"}, "MISMATCHED_PERIOD"),
        ({"source_classes": INVENTED_CLASSES[:4]}, "FIT_PUBLIC_SIZE_REBANDING"),
    ],
)
def test_size_wrong_source_grain_is_a_gap_or_refusal(kwargs, expected):
    declared = _size()
    source = dict(
        source_classes=INVENTED_CLASSES,
        source_measure="establishments",
        source_population=INVENTED_SIZE_POPULATION,
        source_period=INVENTED_PERIOD,
    )
    source.update(kwargs)
    outcome = families.public_size_declaration_outcome(declared, **source)
    assert outcome == expected
    assert outcome != fit.PASS


def test_census_tolerance_stays_a_named_gap_after_the_size_declaration():
    handed = _complete()
    plan = _plan(**handed)
    summary = _summary(plan, **handed)
    gaps = {row.check_id: row.gap_reason for row in summary.gaps}
    entry = next(row for row in plan.roster if row.check_id == "CENSUS")
    assert entry.tolerance_ref is None
    assert gaps["CENSUS"] == "MISSING_DECLARATIONS"
    assert "CENSUS" not in {row.check_id for row in summary.checks}


def test_mean_declaration_holds_the_admission_and_adds_the_missing_fields():
    declared = families.declare_public_mean(INVENTED_MEAN)
    assert declared.name == "inputs.public_mean.admissions"
    assert declared.admission is INVENTED_MEAN
    assert declared.admission.source_id == INVENTED_MEAN.source_id
    assert declared.numerator
    assert declared.denominator
    assert declared.method
    assert (
        families.public_mean_declaration_outcome(
            declared,
            source_population=INVENTED_MEAN.population,
            source_period=INVENTED_MEAN.period,
            source_denominator=declared.denominator,
        )
        is None
    )


@pytest.mark.parametrize("field", ["numerator", "denominator", "method"])
def test_mean_missing_added_field(field):
    declared = _mean(**{field: ""})
    expected = "MISSING_METHOD" if field == "method" else "MISSING_DECLARATIONS"
    assert (
        families.public_mean_declaration_outcome(
            declared,
            source_population=INVENTED_MEAN.population,
            source_period=INVENTED_MEAN.period,
            source_denominator="covered workers of the admitted category",
        )
        == expected
    )


@pytest.mark.parametrize(
    ("kwargs", "expected"),
    [
        (
            {"source_denominator": "invented other denominator"},
            "MISSING_DECLARATIONS",
        ),
        (
            {"source_population": "invented_other_population"},
            "MISMATCHED_POPULATION",
        ),
        ({"source_period": "invented-other-period"}, "MISMATCHED_PERIOD"),
    ],
)
def test_mean_wrong_source_grain_is_a_named_gap(kwargs, expected):
    declared = families.declare_public_mean(INVENTED_MEAN)
    source = dict(
        source_population=INVENTED_MEAN.population,
        source_period=INVENTED_MEAN.period,
        source_denominator=declared.denominator,
    )
    source.update(kwargs)
    outcome = families.public_mean_declaration_outcome(declared, **source)
    assert outcome == expected
    assert outcome != fit.PASS


def test_mean_does_not_rewrite_admission_fields():
    declared = families.declare_public_mean(INVENTED_MEAN)
    held = {field.name for field in fields(declared)}
    admission_fields = {field.name for field in fields(INVENTED_MEAN)}
    assert admission_fields.isdisjoint(held - {"admission"})
    assert declared.admission.basis == INVENTED_MEAN.basis
    assert declared.admission.category == INVENTED_MEAN.category


def test_plan_holds_the_three_declarations_before_values():
    handed = _complete()
    plan = _plan(**handed)
    assert plan.nationality_draw == handed["nationality_draw"]
    assert plan.public_size_declaration == handed["public_size_declaration"]
    assert plan.public_means == handed["public_means"]
    assert families.undeclared_families(plan) == frozenset()


def test_a_declaration_changed_after_the_plan_is_refused():
    handed = _complete()
    plan = _plan(**handed)
    changed = replace(handed["nationality_draw"], period="invented-other-period")
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        _summary(plan, **{**handed, "nationality_draw": changed})
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        _summary(plan, **{**handed, "public_size_declaration": None})
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        _summary(_plan(), **handed)


def test_no_family_falls_back_to_another_declaration():
    nationality = families.declare_nationality_draw()
    size = _size()
    mean = families.declare_public_mean(INVENTED_MEAN)
    assert families.nationality_draw_outcome(size) == "MISSING_DECLARATIONS"
    assert families.nationality_draw_outcome(mean) == "MISSING_DECLARATIONS"
    assert (
        families.public_size_declaration_outcome(
            nationality,
            source_classes=INVENTED_CLASSES,
            source_measure="establishments",
            source_population=INVENTED_SIZE_POPULATION,
            source_period=INVENTED_PERIOD,
        )
        == "MISSING_DECLARATIONS"
    )
    assert (
        families.public_mean_declaration_outcome(
            size,
            source_population=INVENTED_MEAN.population,
            source_period=INVENTED_MEAN.period,
            source_denominator=mean.denominator,
        )
        == "MISSING_DECLARATIONS"
    )


def test_declarations_and_outcomes_hold_no_count_share_or_pay():
    declared = (
        families.declare_nationality_draw(),
        _size(),
        families.declare_public_mean(INVENTED_MEAN),
    )
    for item in declared:
        text = repr(item) + str(item)
        # Period labels may carry a year; counts, shares and pay may not.
        assert "count" not in text.casefold()
        for field in fields(item):
            value = getattr(item, field.name)
            if isinstance(value, str) and field.name != "period":
                assert not any(char.isdigit() for char in value)
    inner = declared[0].declaration
    for field in fields(inner):
        value = getattr(inner, field.name)
        if isinstance(value, str):
            assert not any(char.isdigit() for char in value)


def test_existing_nationality_share_path_without_the_producer_declaration():
    # Today's answer: a NATIONALITY family with a missing method stays a gap.
    family = fit.ShareFamily("NATIONALITY", None, (cell(),))
    plan = fit.prepare_fit(fit.load_roster(), (family,))
    result = evaluate(plan, fit.FitInputs(shares=(("NATIONALITY", None),)))
    assert fit.FitGapRow("NATIONALITY", "MISSING_METHOD") in result.gaps


def _shares(plan, counts=(120, 280), **handed):
    """The outcome of a complete generic nationality family inside its limits."""
    summary = _summary(plan, shares=(("NATIONALITY", (counts,)),), **handed)
    assert "NATIONALITY" not in {row.check_id for row in summary.checks}
    return {row.check_id: row.gap_reason for row in summary.gaps}["NATIONALITY"]


def test_a_valid_generic_nationality_family_never_replaces_the_draw_declaration():
    family = fit.ShareFamily("NATIONALITY", declaration(), (cell(),))
    roster = fit.load_roster()
    assert _shares(fit.prepare_fit(roster, (family,))) == "MISSING_DECLARATIONS"
    draw = dict(nationality_draw=families.declare_nationality_draw())
    plan = fit.prepare_fit(roster, (family,), **draw)
    assert _shares(plan, **draw) == "MISMATCHED_POPULATION"
    # Far outside the limits: a count of another population proves no failure.
    assert _shares(plan, (400, 0), **draw) == "MISMATCHED_POPULATION"


def test_a_refusal_of_the_nationality_family_stands_before_the_gap():
    draw = dict(nationality_draw=families.declare_nationality_draw())
    family = fit.ShareFamily("NATIONALITY", declaration(), (cell(),))
    plan = fit.prepare_fit(fit.load_roster(), (family,), **draw)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_REQUIRED_CHECK_MISSING$"):
        _summary(plan, shares=(("NATIONALITY", ()),), **draw)


@pytest.mark.parametrize("order", [1, -1])
def test_an_out_of_limits_nationality_count_hides_no_refusal(order):
    draw = dict(nationality_draw=families.declare_nationality_draw())
    family = fit.ShareFamily("NATIONALITY", declaration(), (cell(), cell()))
    plan = fit.prepare_fit(fit.load_roster(), (family,), **draw)
    # The first is far outside its limits; the second does not sum to 400.
    counts = ((400, 0), (5, 5))[::order]
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_UNDEFINED$"):
        _summary(plan, shares=(("NATIONALITY", counts),), **draw)


@pytest.mark.parametrize("other", [families.SIZE_NUMERATOR, "invented other"])
def test_a_mean_with_the_numerator_of_another_family_is_a_named_gap(other):
    def wrong(admissions):
        return tuple(replace(item, numerator=other) for item in _written(admissions))

    assert _means_gap(wrong) == "MISSING_DECLARATIONS"


@pytest.mark.parametrize("other", [families.MEAN_NUMERATOR, "invented other"])
def test_a_size_with_the_numerator_of_another_family_is_a_named_gap(other):
    outcome = families.public_size_declaration_outcome(
        replace(_size(), numerator=other),
        source_classes=INVENTED_CLASSES,
        source_measure="establishments",
        source_population=INVENTED_SIZE_POPULATION,
        source_period=INVENTED_PERIOD,
    )
    assert outcome == "MISSING_DECLARATIONS"


@pytest.mark.parametrize(
    ("field", "expected"),
    [("population", "MISMATCHED_POPULATION"), ("period", "MISMATCHED_PERIOD")],
)
def test_a_mean_declared_for_another_population_or_period_is_named(field, expected):
    def other(admissions):
        return _written(replace(item, **{field: "invented"}) for item in admissions)

    assert _means_gap(other) == expected


def _match(value="1000"):
    """An invented public and private mean of one kind, equal to each other."""
    chain = SourceChain(
        source_id="wage_occ",
        publisher="invented publisher",
        dataset="invented dataset",
        licence="invented licence",
        retrieved="2026-01-01",
        sha256="a" * 64,
        period=INVENTED_PERIOD,
        method="invented method",
        method_version="v1",
    )
    public = Anchor(
        consumer="pay",
        source_id="wage_occ",
        origin="public",
        population="invented_population",
        period=INVENTED_PERIOD,
        class_label="invented_class",
        activity="invented_activity",
        group="invented_group",
        measure="monthly_average_wage",
        value=Decimal(value),
        chain=chain,
    )
    return public, replace(public, origin="private_missing_detail")


@pytest.mark.parametrize("declared", [False, True])
def test_a_passing_match_alone_never_passes_the_means(declared):
    handed = dict(pay_checks=declare_pay_checks())
    if declared:
        handed["public_means"] = _written((INVENTED_MEAN,))
    public, private = _match()
    policy = fit.SourcePolicy()
    assert fit.matched_outcome(public, private, "MEANS", policy=policy) == fit.PASS
    matches = ((public, private, "MEANS", policy),)
    summary = _summary(_plan(**handed), matches=matches, **handed)
    assert fit.FitGapRow("MEANS", "MISSING_DECLARATIONS") in summary.gaps


def test_the_families_without_a_declaration_are_named():
    assert families.undeclared_families(_plan()) == {"NATIONALITY", "SIZE", "MEANS"}
    for left_out, name in (
        ("nationality_draw", "NATIONALITY"),
        ("public_size_declaration", "SIZE"),
        ("public_means", "MEANS"),
    ):
        handed = _complete()
        del handed[left_out]
        assert families.undeclared_families(_plan(**handed)) == {name}


def _fidelity(tmp_path, reader, **handed):
    root = tmp_path / "repo"
    _, head = history(root)
    frozen = fidelity.prepare_fidelity(root, head, (), **handed)
    return fidelity.evaluate_fidelity(
        root,
        frozen,
        reader,
        tmp_path / "fit.json",
        grant=GRANT,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
    )


def test_the_reader_knows_what_is_not_declared_before_it_reads(tmp_path):
    def size():
        raise AssertionError("the size values were read before their declaration")

    handed = _complete()
    del handed["public_size_declaration"]
    asked = []

    def reader(undeclared):
        asked.append(undeclared)
        values = {} if "SIZE" in undeclared else dict(public_size=size())
        return fit.FitInputs(**values, **handed)

    summary = _fidelity(tmp_path, reader, **handed)
    assert asked == [{"SIZE"}]
    gaps = {row.check_id: row.gap_reason for row in summary.gaps}
    assert gaps["SIZE"] == "MISSING_DECLARATIONS"


@pytest.mark.parametrize(
    "values",
    [
        dict(shares=(("NATIONALITY", ((120, 280),)),)),
        dict(public_size="without anchors"),
        dict(matches=((*_match(), "MEANS", fit.SourcePolicy()),)),
        dict(pay="with admissions"),
        dict(fixed=(fit.FixedEvidence("SIZE", (Fraction(1),), (Fraction(1),)),)),
    ],
    ids=["nationality", "size", "match", "pay", "fixed"],
)
def test_values_of_a_family_without_declaration_stop_the_run(tmp_path, values):
    if "pay" in values:
        values = dict(pay=fit_inputs(**_complete_run()).pay)
    if "public_size" in values:
        values = dict(public_size=_size_evidence())
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        _fidelity(tmp_path, lambda _undeclared: fit.FitInputs(**values))
    assert not (tmp_path / "fit.json").exists()


def _pay_run(*undeclared):
    """The complete invented run without the values of the named families."""
    return fit_inputs(**_complete_run(), undeclared=frozenset(undeclared))


def _only(**changes):
    """Pay evidence of the spread alone, with one thing put back."""
    bare = _pay_run("NATIONALITY", "SIZE", "MEANS").pay
    return fit.FitInputs(pay=replace(bare, **changes))


def _size_evidence(*anchors):
    entry = next(row for row in fit.load_roster() if row.check_id == "SIZE")
    selection = Selection(anchors, (), "not_drawn")
    return fit.SizeEvidence(selection, (), INVENTED_CLASSES, "establishments", entry)


def _figure(consumer, source, measure, **changes):
    """The invented figure as a producer of this consumer would write it."""
    figure = _match()[0]
    chain = replace(figure.chain, source_id=source)
    known = dict(consumer=consumer, source_id=source, measure=measure, chain=chain)
    return replace(figure, **{**known, **changes})


def _size_figure():
    return _figure("size", "sec_hr_size", "establishments")


def _size_check(public, private):
    evidence = _size_evidence()
    checks = (PrivateCheck(public, private),)
    return replace(evidence, selection=replace(evidence.selection, checks=checks))


def _with_the_mean_rows():
    further = _pay_run("NATIONALITY").further
    assert any(row["basis"] == "mean" for row in further.salary.rows)
    return further


def _all_of_the_run():
    return fit_inputs(**_complete_run())


# What the reader hands in, and the declarations that the plan holds.
WAYS_ROUND = {
    "a wage pair under another name": (
        lambda: fit.FitInputs(matches=((*_match(), "F15", fit.SourcePolicy()),)),
        ("public_means",),
    ),
    "a wage anchor in the size evidence": (
        lambda: fit.FitInputs(public_size=_size_evidence(_match()[0])),
        ("public_size_declaration",),
    ),
    "a size anchor in the pay evidence": (
        lambda: _only(
            selection=Selection(
                (replace(_match()[0], consumer="size"),), (), "not_drawn"
            )
        ),
        (),
    ),
    "a wage check in the pay evidence": (
        lambda: _only(
            selection=Selection((), (), "not_drawn", (PrivateCheck(*_match()),))
        ),
        (),
    ),
    "an admission alone in the pay evidence": (
        lambda: _only(admissions=(INVENTED_MEAN,)),
        (),
    ),
    "an anchor of an unlisted consumer": (
        lambda: _only(
            selection=Selection(
                (replace(_match()[0], consumer="unlisted"),), (), "not_drawn"
            )
        ),
        (),
    ),
    "a wage anchor under the consumer of the size": (
        lambda: fit.FitInputs(
            public_size=_size_evidence(replace(_match()[0], consumer="size"))
        ),
        ("public_size_declaration",),
    ),
    "a wage behind a size check of the size evidence": (
        lambda: fit.FitInputs(public_size=_size_check(*_match())),
        ("public_size_declaration",),
    ),
    "the private side of a check alone": (
        lambda: fit.FitInputs(public_size=_size_check(_size_figure(), _match()[1])),
        ("public_size_declaration",),
    ),
    "the public side of a check alone": (
        lambda: fit.FitInputs(public_size=_size_check(_match()[0], _size_figure())),
        ("public_size_declaration",),
    ),
    "a mean row of the salary table": (
        lambda: fit.FitInputs(further=_with_the_mean_rows()),
        (),
    ),
    "a mean row of the salary table beside the pay": (
        lambda: _only(further=_with_the_mean_rows()),
        (),
    ),
    "the nationality table": (
        lambda: fit.FitInputs(further=_all_of_the_run().further),
        ("public_means",),
    ),
    "the nationality table beside the pay": (
        lambda: _only(further=_all_of_the_run().further),
        ("public_means",),
    ),
}


@pytest.mark.parametrize("way", WAYS_ROUND)
def test_no_other_field_carries_values_of_an_undeclared_family(tmp_path, way):
    values, held = WAYS_ROUND[way]
    declared = {name: _complete()[name] for name in held}
    handed = replace(values(), **declared)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        _fidelity(tmp_path, lambda _undeclared: handed, **declared)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["repo"]


def test_the_spread_and_the_gender_state_pass_without_the_three_families(tmp_path):
    declared = dict(pay_checks=declare_pay_checks())
    summary = _fidelity(
        tmp_path,
        lambda undeclared: replace(_pay_run(*undeclared), **declared),
        **declared,
    )
    assert {row.check_id: row.passed for row in summary.checks}["SPREAD"] is True
    assert fit.FitGapRow("MEANS", "MISSING_DECLARATIONS") in summary.gaps
    whole, rest = _all_of_the_run(), _pay_run(*families.FAMILIES)
    assert rest.further == rest.pay.further
    assert rest.further.gender == whole.further.gender
    kept = tuple(row for row in whole.further.salary.rows if row["basis"] != "mean")
    assert rest.further.salary.rows == kept
    assert {row["basis"] for row in kept} == {"basic", "net"}


@pytest.mark.parametrize(
    ("name", "family"),
    [
        ("nationality_draw", "NATIONALITY"),
        ("public_size_declaration", "SIZE"),
        ("public_means", "MEANS"),
    ],
)
def test_a_family_is_not_declared_and_left_out_at_once(name, family):
    declared = {name: _complete()[name]}
    others = families.FAMILIES - {family}
    fit_inputs(**_complete_run(), **declared, undeclared=others)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        fit_inputs(**_complete_run(), **declared, undeclared=frozenset({family}))


def test_an_unknown_family_is_never_left_out():
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        fit_inputs(**_complete_run(), undeclared=frozenset({"SPREAD"}))


class _Text(str):
    """A text that is not the plain type."""


class _Shares(tuple):
    """A tuple that is not the plain type."""


NOT_PLAIN = {
    "a match that is a list": lambda: dict(
        matches=([*_match(), "MEANS", fit.SourcePolicy()],)
    ),
    "a cell of another type": lambda: dict(further=_salary_rows(({"pay": _Text()},))),
    "the values of a share once": lambda: dict(shares=(("NATIONALITY", iter(())),)),
    "a share of another type": lambda: dict(shares=(_Shares(("F5", ())),)),
    "a check with a name of another type": lambda: dict(shares=((_Text("F5"), ()),)),
    "anchors once": lambda: dict(
        public_size=replace(
            _size_evidence(), selection=Selection(iter(()), (), "not_drawn")
        )
    ),
    "checks once": lambda: dict(
        public_size=replace(
            _size_evidence(), selection=Selection((), (), "not_drawn", iter(()))
        )
    ),
    "rows once": lambda: dict(further=_salary_rows(iter(()))),
    "an unknown object": lambda: dict(attached=object()),
}


def _salary_rows(rows):
    further = _all_of_the_run().further
    return replace(further, salary=replace(further.salary, rows=rows))


@pytest.mark.parametrize("form", NOT_PLAIN)
def test_the_whole_evidence_holds_plain_values_only(tmp_path, form):
    handed = _complete()
    inputs = fit.FitInputs(**NOT_PLAIN[form](), **handed)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        _fidelity(tmp_path, lambda _undeclared: inputs, **handed)
    assert sorted(path.name for path in tmp_path.iterdir()) == ["repo"]


def test_every_field_of_the_evidence_was_looked_at_for_the_three_families():
    """A new field turns this red: does it carry one of the three families?"""
    looked_into = {"fixed", "shares", "further", "pay", "matches", "public_size"}
    declarations = {"nationality_draw", "public_size_declaration", "public_means"}
    of_other_checks = {
        "movement",
        "hourly_shape_weather",
        "public_cache_identity",
        "residence_rank",
        "people",
        "attached",
        "home_checks",
        "pay_checks",
        "visitor_months",
        "health_presence",
        "visitor_municipal_shares",
    }
    assert {field.name for field in fields(fit.FitInputs)} == (
        looked_into | declarations | of_other_checks
    )


@pytest.mark.parametrize("field", ["fixed", "shares", "movement", "matches"])
def test_a_collection_that_can_be_read_only_once_is_refused(tmp_path, field):
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        _fidelity(tmp_path, lambda _undeclared: fit.FitInputs(**{field: iter(())}))


def test_a_failing_match_in_a_one_use_collection_never_leaves_a_pass(tmp_path):
    evidence = _all_of_the_run().pay
    handed = {
        **_complete(),
        "public_means": _written(evidence.admissions),
        "pay_checks": declare_pay_checks(),
    }
    public, private = _match()
    private = replace(private, value=Decimal(5000))
    policy = fit.SourcePolicy()
    assert fit.matched_outcome(public, private, "MEANS", policy=policy) == fit.OUT
    match = (public, private, "MEANS", policy)

    def outcome(name, matches):
        (tmp_path / name).mkdir()
        inputs = fit.FitInputs(pay=evidence, matches=matches, **handed)
        return _fidelity(tmp_path / name, lambda _undeclared: inputs, **handed)

    assert fit.FitCheckRow("MEANS", "fit.public_mean.tolerance", True) in (
        outcome("without", ()).checks
    )
    failed = {row.check_id: row.passed for row in outcome("with", (match,)).checks}
    assert failed["MEANS"] is False
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        outcome("once", iter((match,)))


def test_a_complete_plan_asks_the_reader_once_and_for_everything(tmp_path):
    handed = _complete()
    asked = []
    _fidelity(
        tmp_path, lambda names: asked.append(names) or fit.FitInputs(**handed), **handed
    )
    assert asked == [frozenset()]


def test_an_error_of_the_reader_never_shows_a_pay(tmp_path):
    handed = _complete()
    asked = []

    def reader(undeclared):
        asked.append(undeclared)
        raise ValueError("invented pay 7350")

    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$") as caught:
        _fidelity(tmp_path, reader, **handed)
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    assert asked == [frozenset()]


def test_gender_declaration_is_not_reused_for_these_families():
    gender = declaration()
    assert families.nationality_draw_outcome(gender) == "MISSING_DECLARATIONS"
    plan = _plan(**_complete())
    assert plan.employment_gender is None


def _means_gap(declared):
    """The named gap of MEANS for a run whose pay evidence admits one mean."""
    evidence = fit_inputs(**_complete_run()).pay
    assert fit.pay_outcomes(evidence)["MEANS"] == fit.PASS
    handed = dict(
        public_means=declared(evidence.admissions), pay_checks=declare_pay_checks()
    )
    plan = fit.prepare_fit(fit.load_roster(), **handed)
    summary = evaluate(plan, fit.FitInputs(pay=evidence, **handed))
    return {row.check_id: row.gap_reason for row in summary.gaps}.get("MEANS")


def _written(admissions):
    return tuple(families.declare_public_mean(item) for item in admissions)


def test_an_admitted_mean_without_its_written_declaration_is_a_named_gap():
    assert _means_gap(_written) is None
    assert _means_gap(lambda _items: ()) == "MISSING_DECLARATIONS"


def test_a_mean_declared_for_another_source_is_a_named_gap():
    def another(admissions):
        return _written(replace(item, source_id="wage_ann") for item in admissions)

    assert _means_gap(another) == "MISSING_DECLARATIONS"


def _means_state(evidence, declared, matches=()):
    """The passed flag of MEANS, or the name of its gap."""
    handed = dict(public_means=declared, pay_checks=declare_pay_checks())
    inputs = fit.FitInputs(pay=evidence, matches=matches, **handed)
    summary = evaluate(fit.prepare_fit(fit.load_roster(), **handed), inputs)
    found = [row.passed for row in summary.checks if row.check_id == "MEANS"]
    found += [row.gap_reason for row in summary.gaps if row.check_id == "MEANS"]
    assert len(found) == 1
    return found[0]


def _far(evidence, *sources):
    """The same evidence with the public means of these sources far outside."""
    anchors = tuple(
        replace(item, value=item.value * 9)
        if item.consumer == "pay" and item.source_id in sources
        else item
        for item in evidence.selection.anchors
    )
    return replace(evidence, selection=replace(evidence.selection, anchors=anchors))


def _other(declared, **change):
    return tuple(
        replace(item, admission=replace(item.admission, **change)) for item in declared
    )


def test_a_failed_mean_declared_for_another_source_is_a_gap_and_no_failure():
    evidence = fit_inputs(**_complete_run()).pay
    (admission,) = evidence.admissions
    far = _far(evidence, admission.source_id)
    written = _written(evidence.admissions)
    assert fit.pay_outcomes(far)["MEANS"] == fit.OUT
    assert _means_state(far, written) is False
    another = _other(written, source_id="wage_ann")
    assert _means_state(far, another) == "MISSING_DECLARATIONS"


def test_a_mismatch_of_the_pay_rows_is_no_failure_of_an_undeclared_mean(monkeypatch):
    evidence = fit_inputs(**_complete_run()).pay
    code = {"SPREAD": "FIT_EXACT_MISMATCH", "MEANS": "FIT_EXACT_MISMATCH"}
    monkeypatch.setattr(fit, "pay_outcomes", lambda _evidence: code)
    written = _written(evidence.admissions)
    assert _means_state(evidence, written) is False
    another = _other(written, source_id="wage_ann")
    assert _means_state(evidence, another) == "MISSING_DECLARATIONS"


def test_a_refusal_of_the_means_stands_beside_the_gap(monkeypatch):
    evidence = fit_inputs(**_complete_run()).pay
    code = {"SPREAD": fit.PASS, "MEANS": "FIT_SOURCE_PRIORITY"}
    monkeypatch.setattr(fit, "pay_outcomes", lambda _evidence: code)
    another = _other(_written(evidence.admissions), source_id="wage_ann")
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SOURCE_PRIORITY$"):
        _means_state(evidence, another)


def test_a_declared_mean_that_failed_is_not_hidden_by_an_undeclared_one():
    evidence = fit_inputs(**_complete_run()).pay
    (first,) = evidence.admissions
    second = replace(first, source_id="invented_second")
    (anchor,) = (
        item
        for item in evidence.selection.anchors
        if item.source_id == first.source_id
        and item.group == first.category
        and item.consumer == "pay"
    )
    chain = replace(anchor.chain, source_id=second.source_id)
    twin = replace(anchor, source_id=second.source_id, chain=chain)
    selection = replace(evidence.selection, anchors=(*evidence.selection.anchors, twin))
    both = replace(evidence, admissions=(first, second), selection=selection)
    one = _written((first,))
    assert _means_state(both, _written((first, second))) is True
    assert _means_state(both, one) == "MISSING_DECLARATIONS"
    assert _means_state(_far(both, second.source_id), one) == "MISSING_DECLARATIONS"
    assert _means_state(_far(both, first.source_id), one) is False


def test_a_failed_match_counts_only_for_a_declared_mean():
    evidence = fit_inputs(**_complete_run()).pay
    (admission,) = evidence.admissions
    public, private = _match()
    private = replace(private, value=Decimal(5000))
    policy = fit.SourcePolicy()

    def match(source, period=admission.period, **change):
        chain = replace(public.chain, source_id=source, period=period)
        held = dict(group=admission.category, population=admission.population)
        sides = (
            replace(side, source_id=source, chain=chain, period=period, **held | change)
            for side in (public, private)
        )
        return ((*sides, "MEANS", policy),)

    own, other = match(admission.source_id), match("wage_ann")
    assert fit.matched_outcome(*own[0][:3], policy=policy) == fit.OUT
    written = _written(evidence.admissions)
    more = _written((*evidence.admissions, INVENTED_MEAN))
    another = _other(written, source_id="wage_ann")
    assert _means_state(evidence, written, own) is False
    assert _means_state(evidence, more, own) is False
    assert _means_state(evidence, more, other) == "MISSING_DECLARATIONS"
    assert _means_state(evidence, another, own) == "MISSING_DECLARATIONS"
    # The two sides agree with each other, but not with the mean that is declared.
    for wrong in (
        match(admission.source_id, period="invented-other"),
        match(admission.source_id, population="invented_other"),
        match(admission.source_id, group="invented_other"),
    ):
        assert fit.matched_outcome(*wrong[0][:3], policy=policy) == fit.OUT
        assert _means_state(evidence, more, wrong) == "MISSING_DECLARATIONS"


def test_a_match_that_fits_two_declared_means_is_no_failure_of_either():
    evidence = fit_inputs(**_complete_run()).pay
    (first,) = evidence.admissions
    second = replace(first, basis="basic" if first.basis == "net" else "net")
    both = (first, second)
    more = _written((*both, INVENTED_MEAN))
    public, private = _match()
    chain = replace(public.chain, source_id=first.source_id, period=first.period)
    held = dict(
        source_id=first.source_id,
        group=first.category,
        population=first.population,
        period=first.period,
        chain=chain,
    )
    failed = replace(private, value=Decimal(5000), **held)
    match = ((replace(public, **held), failed, "MEANS", fit.SourcePolicy()),)
    code = {"SPREAD": fit.PASS, "MEANS": fit.PASS}
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(fit, "pay_outcomes", lambda _evidence: code)
        two = replace(evidence, admissions=both)
        assert _means_state(two, more, match) == "MISSING_DECLARATIONS"
        assert _means_state(evidence, _written((first, second)), match) is False
        # The gap may also come from a third mean of the run that nobody declared.
        three = replace(evidence, admissions=(*both, INVENTED_MEAN))
        assert _means_state(three, _written(both), match) == "MISSING_DECLARATIONS"
        lone = replace(evidence, admissions=(first, INVENTED_MEAN))
        assert _means_state(lone, _written((first,)), match) is False


def test_a_refusal_that_only_the_declared_mean_shows_stands_before_the_gap():
    evidence = fit_inputs(**_complete_run()).pay
    (first,) = evidence.admissions
    second = replace(first, source_id="invented_second", confirmed=False)
    anchors = tuple(
        item
        for item in evidence.selection.anchors
        if not (item.consumer == "pay" and item.source_id == first.source_id)
    )
    bare = replace(evidence.selection, anchors=anchors)
    both = replace(evidence, admissions=(first, second), selection=bare)
    alone = replace(both, admissions=(first,))
    assert fit.pay_outcomes(both)["MEANS"] == "MISSING_DECLARATIONS"
    assert fit.pay_outcomes(alone)["MEANS"] == "FIT_SOURCE_PRIORITY"
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SOURCE_PRIORITY$"):
        _means_state(both, _written((first,)))


def test_one_mean_more_or_twice_the_same_mean_is_a_named_gap():
    def more(admissions):
        return _written((*admissions, INVENTED_MEAN))

    def twice(admissions):
        return _written((*admissions, *admissions))

    assert _means_gap(more) == "MISSING_DECLARATIONS"
    assert _means_gap(twice) == "MISSING_DECLARATIONS"


@pytest.mark.parametrize(
    ("field", "expected"),
    [("denominator", "MISSING_DECLARATIONS"), ("method", "MISSING_METHOD")],
)
def test_a_wrong_denominator_or_method_reaches_the_fit(field, expected):
    def wrong(admissions):
        return tuple(
            replace(item, **{field: "invented other"}) for item in _written(admissions)
        )

    assert _means_gap(wrong) == expected


@pytest.mark.parametrize(
    "handed",
    [
        {"nationality_draw": "invented"},
        {"public_size_declaration": "invented"},
        {"public_means": ("invented",)},
        {"public_means": ["invented"]},
    ],
)
def test_a_declaration_of_another_type_never_enters_the_plan(handed):
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        _plan(**handed)


def test_mean_declarations_changed_after_the_plan_are_refused():
    handed = _complete()
    plan = _plan(**handed)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        _summary(plan, **{**handed, "public_means": ()})


def test_a_declared_mean_that_the_run_does_not_admit_is_a_named_gap():
    evidence = replace(fit_inputs(**_complete_run()).pay, admissions=())
    handed = dict(
        public_means=(families.declare_public_mean(INVENTED_MEAN),),
        pay_checks=declare_pay_checks(),
    )
    summary = evaluate(_plan(**handed), fit.FitInputs(pay=evidence, **handed))
    assert fit.FitGapRow("MEANS", "MISSING_DECLARATIONS") in summary.gaps


def test_size_evidence_without_its_declaration_never_reaches_the_size_check(
    monkeypatch,
):
    asked = []
    monkeypatch.setattr(fit, "size_outcome", lambda item: asked.append(item))
    summary = _summary(_plan(), public_size=object())
    assert asked == []
    assert fit.FitGapRow("SIZE", "MISSING_DECLARATIONS") in summary.gaps


@pytest.mark.parametrize("declared_twice", [True, False])
def test_one_mean_twice_never_hides_another_one(declared_twice):
    other = replace(INVENTED_MEAN, source_id="another_source")
    twice, both = (INVENTED_MEAN, INVENTED_MEAN), (INVENTED_MEAN, other)
    held, admitted = (twice, both) if declared_twice else (both, twice)
    declared = tuple(map(families.declare_public_mean, held))
    assert families.public_means_gap(declared, admitted) == "MISSING_DECLARATIONS"


def test_the_same_mean_twice_on_both_sides_is_a_named_gap():
    twice = (INVENTED_MEAN, INVENTED_MEAN)
    assert families.public_means_gap(_written(twice), twice) == "MISSING_DECLARATIONS"
    assert families.public_means_gap(_written(twice[:1]), twice) == (
        "MISSING_DECLARATIONS"
    )
    assert families.public_means_gap(_written(twice[:1]), twice[:1]) is None


def test_an_admission_changed_in_any_other_field_is_a_named_gap():
    run = (replace(INVENTED_MEAN, confirmed=False),)
    declared = _written((INVENTED_MEAN,))
    assert families.public_means_gap(declared, run) == "MISSING_DECLARATIONS"


def test_one_admission_in_two_forms_is_a_named_gap():
    other = replace(INVENTED_MEAN, period="invented-other-period")
    both = (INVENTED_MEAN, other)
    assert families.public_means_gap(_written(both), both) == "MISSING_DECLARATIONS"


def test_no_mean_on_either_side_is_a_named_gap():
    assert families.public_means_gap((), ()) == "MISSING_DECLARATIONS"
