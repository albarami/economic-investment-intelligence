"""Written family declarations before the fit reads a value (S4-T11)."""

from dataclasses import fields, replace

import pytest
from custodian.tests.test_calibration_fit import cell, declaration
from custodian.tests.test_calibration_fit_guards import evaluate
from custodian.tests.worldgen.test_fit_inputs import _complete_run

from eii_custodian.worldgen import family_declarations as families
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.fit_inputs import fit_inputs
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
    assert families.missing_family_declarations(plan) is False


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


def test_value_reader_is_not_asked_while_a_declaration_is_missing():
    plan = _plan()
    asked = []

    def reader():
        asked.append("read")
        raise AssertionError("values read before declaration")

    assert families.missing_family_declarations(plan) is True
    assert families.read_values_after_declarations(plan, reader) == (
        "MISSING_DECLARATIONS"
    )
    assert asked == []
    complete = _plan(**_complete())
    assert families.read_values_after_declarations(complete, lambda: "invented") == (
        "invented"
    )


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


def test_gender_declaration_is_not_reused_for_these_families():
    gender = declaration()
    assert families.nationality_draw_outcome(gender) == "MISSING_DECLARATIONS"
    plan = _plan(**_complete())
    assert plan.employment_gender is None


def _means_gap(declared):
    """The named gap of MEANS for a run whose pay evidence admits one mean."""
    evidence = fit_inputs(**_complete_run()).pay
    assert fit.pay_outcomes(evidence)["MEANS"] == fit.PASS
    handed = dict(public_means=declared(evidence.admissions))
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
    handed = dict(public_means=(families.declare_public_mean(INVENTED_MEAN),))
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
