"""Hand-worked boundary and refusal cases for exact pay levels."""

import re
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from typing import Any

import pytest
from custodian.tests.test_worldgen_wages_guards import fixture, mean_case

from eii_custodian.worldgen.calibration.table import DeclaredFormat
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.wages.levels import (
    apply_means,
    exact_median,
    interpolate,
    money,
    remeasure_means,
    repair_median,
    require_fit,
    spread_series,
)


def refused(error, expected):
    assert str(error.value) == expected


def wrong(value: Any) -> Any:
    return value


@pytest.mark.parametrize("quantum", [1, Fraction(1), Decimal(".001")])
def test_money_quantum_type_and_domain(quantum):
    with pytest.raises(WorldRefusal) as caught:
        money(Fraction(10), wrong(quantum))
    refused(caught, "PAY_REFERENCE_DOMAIN")


@pytest.mark.parametrize("value", [Fraction(0), Fraction(10**16)])
def test_money_exclusive_limits(value):
    with pytest.raises(WorldRefusal) as caught:
        money(value, Decimal(".01"))
    refused(caught, "PAY_REFERENCE_DOMAIN")


def test_money_smallest_cent():
    assert str(money(Fraction(1, 100), Decimal(".01"))) == "0.01"


def test_empty_median_refusal():
    with pytest.raises(WorldRefusal) as caught:
        exact_median(())
    refused(caught, "PAY_REFERENCE_DOMAIN")


def test_unpinned_median_refusal_and_default():
    assert exact_median((Fraction(1), Fraction(3))) == Fraction(2)
    with pytest.raises(WorldRefusal) as caught:
        exact_median((Fraction(1), Fraction(3)), require_pinned=True)
    refused(caught, "PAY_MEDIAN")


@pytest.mark.parametrize(
    ("values", "target", "rounding", "reason"),
    [
        ([], "1", "1", "PAY_REFERENCE_DOMAIN"),
        ([1], "NaN", "1", "PAY_REFERENCE_DOMAIN"),
        ([1], "0", "1", "PAY_REFERENCE_DOMAIN"),
        ([1], "-1", "1", "PAY_REFERENCE_DOMAIN"),
        ([1], "1.001", "1", "PAY_REFERENCE_DOMAIN"),
        ([1], "1", "100", "PAY_MEDIAN"),
    ],
)
def test_repair_refusals(values, target, rounding, reason):
    with pytest.raises(WorldRefusal) as caught:
        repair_median(
            list(map(Fraction, values)),
            Decimal(target),
            Decimal(".01"),
            DeclaredFormat(1, 1, Decimal(rounding), "a" * 64),
        )
    refused(caught, reason)


def test_repair_unit_target():
    assert repair_median(
        [Fraction(2)],
        Decimal(1),
        Decimal(".01"),
        DeclaredFormat(1, 1, Decimal(1), "a" * 64),
    ) == [Decimal(1)]


@pytest.mark.parametrize(
    "field,value",
    [("estimator", ""), ("period", "2025-11"), ("population", "invented")],
)
def test_fit_requires_each_field(tmp_path, field, value):
    fit = fixture(tmp_path)["fit"]
    with pytest.raises(WorldRefusal) as caught:
        require_fit(replace(fit, **{field: value}))
    refused(caught, "PAY_FIT_SPEC_MISSING")


@pytest.mark.parametrize(
    "plant,reason",
    [
        ("period", "PAY_SPREAD_INVALID"),
        ("population", "PAY_SPREAD_INVALID"),
        ("size_alias", "PAY_CELL_MAPPING"),
        ("pct_prefix", "PAY_SPREAD_INVALID"),
        ("pct_length", "PAY_SPREAD_INVALID"),
        ("pct_end", "PAY_SPREAD_INVALID"),
        ("pct_start", "PAY_SPREAD_INVALID"),
        ("pct_empty", "PAY_SPREAD_INVALID"),
        ("pct_ignored", "PAY_SPREAD_INVALID"),
        ("pct_repeated", "PAY_SPREAD_INVALID"),
        ("columns_missing", "PAY_SPREAD_INVALID"),
        ("columns_duplicate", "PAY_SPREAD_INVALID"),
        ("basis", "PAY_SPREAD_INVALID"),
        ("unknown_measure_extra_row", "PAY_SPREAD_INVALID"),
        ("suppressed", "PAY_SPREAD_UNAVAILABLE"),
        ("zero", "PAY_SPREAD_INVALID"),
        ("bad_amount", "PAY_SPREAD_INVALID"),
    ],
)
def test_spread_refusals(tmp_path, plant, reason):
    inputs = fixture(tmp_path)
    table, spec = inputs["further"].salary, inputs["pay_format"]
    rows = list(table.rows)
    if plant in ("period", "population"):
        table = replace(table, **{plant: "invented"})
    elif plant == "size_alias":
        spec = replace(spec, size_classes={**spec.size_classes, "invented": "micro"})
    elif plant.startswith("pct_"):
        percentiles = {
            "pct_prefix": ("q10", "p50", "p90"),
            "pct_length": ("p010", "p50", "p90"),
            "pct_end": ("p10", "p50", "p80"),
            "pct_start": ("p20", "p50", "p90"),
            "pct_empty": (),
            "pct_ignored": ("p10", "xx", "p50", "p90"),
            "pct_repeated": ("p10", "p50", "p50", "p90"),
        }[plant]
        spec = replace(spec, percentiles=percentiles)
        if plant in ("pct_prefix", "pct_length", "pct_end", "pct_start"):
            rows = [
                {
                    **r,
                    "pct": dict(zip(("p10", "p50", "p90"), percentiles, strict=True))[
                        r["pct"]
                    ],
                }
                for r in rows
            ]
    elif plant == "unknown_measure_extra_row":
        rows.append({**rows[0], "basis": "invented"})
    elif plant == "columns_missing":
        table = replace(table, columns=table.columns[1:])
    elif plant == "columns_duplicate":
        table = replace(table, columns=(*table.columns, table.columns[0]))
    else:
        field, value = {
            "basis": ("basis", "invented"),
            "suppressed": ("pay", "suppressed"),
            "zero": ("pay", "0"),
            "bad_amount": ("pay", "invented"),
        }[plant]
        rows[0] = {**rows[0], field: value}
    table = replace(table, rows=tuple(rows))
    with pytest.raises(WorldRefusal) as caught:
        spread_series(table, spec, {("1", "A", "micro")})
    refused(caught, reason)


def test_spread_skips_mean_and_other_cells_and_accepts_flat_unit(tmp_path):
    inputs = fixture(tmp_path)
    table, spec = inputs["further"].salary, inputs["pay_format"]
    rows = tuple({**r, "pay": "1"} for r in table.rows)
    table = replace(
        table,
        rows=(
            {**rows[0], "basis": "mean"},
            {**rows[0], "occ": "2"},
            *rows,
        ),
    )
    assert spread_series(table, spec, {("1", "A", "micro")}) == {
        (("1", "A", "micro"), "basic"): (
            (Fraction(1, 10), Fraction(1)),
            (Fraction(1, 2), Fraction(1)),
            (Fraction(9, 10), Fraction(1)),
        ),
        (("1", "A", "micro"), "net"): (
            (Fraction(1, 10), Fraction(1)),
            (Fraction(1, 2), Fraction(1)),
            (Fraction(9, 10), Fraction(1)),
        ),
    }


def test_interpolate_endpoint_of_degenerate_series():
    # Direct caller can supply coincident ranks; spread_series rejects these.
    series = (
        (Fraction(1, 10), Fraction(10)),
        (Fraction(1, 10), Fraction(20)),
        (Fraction(9, 10), Fraction(30)),
    )
    assert interpolate(series, Fraction(1, 10)) == Fraction(10)
    series = (
        (Fraction(1, 10), Fraction(10)),
        (Fraction(1, 2), Fraction(20)),
        (Fraction(1, 2), Fraction(30)),
    )
    assert interpolate(series, Fraction(1, 2)) == Fraction(20)


@pytest.mark.parametrize(
    "plant,reason",
    [
        ("duplicate", "PAY_MEAN_INVALID"),
        ("dimension", "PAY_MEAN_COMPATIBILITY"),
        ("members", "PAY_MEAN_COMPATIBILITY"),
        ("anchor_period", "PAY_MEAN_COMPATIBILITY"),
        ("anchor_population", "PAY_MEAN_COMPATIBILITY"),
        ("no_people", "PAY_MEAN_COMPATIBILITY"),
        ("target_zero", "PAY_REFERENCE_DOMAIN"),
        ("mean_zero", "PAY_REFERENCE_DOMAIN"),
    ],
)
def test_mean_refusals(plant, reason):
    values, selection, admissions, memberships = mean_case()
    admission, anchor = admissions[0], selection.anchors[0]
    if plant == "duplicate":
        admissions = (admission, admission)
    elif plant == "dimension":
        admissions = (replace(admission, dimension="invented"),)
    elif plant == "members":
        admissions = (replace(admission, members=()),)
    elif plant == "anchor_period":
        selection = replace(selection, anchors=(replace(anchor, period="2025-11"),))
    elif plant == "anchor_population":
        selection = replace(
            selection, anchors=(replace(anchor, population="invented"),)
        )
    elif plant == "no_people":
        memberships = {}
    elif plant == "target_zero":
        selection = replace(selection, anchors=(replace(anchor, value=Fraction(0)),))
    elif plant == "mean_zero":
        values = {p: {"net": Fraction(0), "basic": Fraction(1)} for p in values}
    with pytest.raises(WorldRefusal) as caught:
        apply_means(values, selection, admissions, memberships)
    refused(caught, reason)


@pytest.mark.parametrize("basis", ["basic", "net"])
def test_mean_unit_boundary(basis):
    values, selection, admissions, memberships = mean_case()
    values = {p: {"net": Fraction(1), "basic": Fraction(1)} for p in values}
    selection = replace(
        selection, anchors=(replace(selection.anchors[0], value=Fraction(1)),)
    )
    admissions = (replace(admissions[0], basis=basis),)
    apply_means(values, selection, admissions, memberships)
    assert values == {
        "syn_a": {"net": Fraction(1), "basic": Fraction(1)},
        "syn_b": {"net": Fraction(1), "basic": Fraction(1)},
    }
    assert remeasure_means(values, admissions, memberships) == (Fraction(1),)


def _raising_function(error):
    traceback = error.value.__traceback__
    while traceback.tb_next is not None:
        traceback = traceback.tb_next
    name = traceback.tb_frame.f_code.co_name
    match = re.fullmatch(r"x_(.+)__mutmut_(?:orig|[0-9]+)", name)
    return match.group(1) if match else name


@pytest.mark.parametrize("candidates,target", [([], "1"), ([Fraction(1)], "0")])
def test_repair_refuses_before_arithmetic(candidates, target):
    with pytest.raises(WorldRefusal) as caught:
        repair_median(
            candidates,
            Decimal(target),
            Decimal(".01"),
            DeclaredFormat(1, 1, Decimal(1), "a" * 64),
        )
    refused(caught, "PAY_REFERENCE_DOMAIN")
    assert _raising_function(caught) == "repair_median"


def test_remeasurement_empty_margin_uses_exact_division():
    _, _, admissions, _ = mean_case()
    with pytest.raises(ZeroDivisionError) as caught:
        remeasure_means({}, admissions, {})
    refused(caught, "Fraction(1, 0)")


@pytest.mark.parametrize(
    "field,value", [("period", "2025-11"), ("population", "invented")]
)
def test_mean_matching_unsupported_source_still_refuses(field, value):
    values, selection, admissions, memberships = mean_case()
    admission = replace(admissions[0], **{field: value})
    anchor = replace(selection.anchors[0], **{field: value})
    if field == "period":
        anchor = replace(anchor, chain=replace(anchor.chain, period=value))
    with pytest.raises(WorldRefusal) as caught:
        apply_means(
            values, replace(selection, anchors=(anchor,)), (admission,), memberships
        )
    refused(caught, "PAY_MEAN_COMPATIBILITY")


def test_mean_integer_inputs_preserve_exact_fraction_results():
    _, selection, admissions, memberships = mean_case()
    values = {"syn_a": {"net": 1, "basic": 1}, "syn_b": {"net": 1, "basic": 1}}
    selection = replace(
        selection, anchors=(replace(selection.anchors[0], value=Fraction(1)),)
    )
    admissions = (replace(admissions[0], basis="net"),)
    apply_means(wrong(values), selection, admissions, memberships)
    assert values == {"syn_a": {"net": 1, "basic": 1}, "syn_b": {"net": 1, "basic": 1}}
    assert type(values["syn_a"]["net"]) is Fraction
    assert type(values["syn_b"]["net"]) is Fraction
