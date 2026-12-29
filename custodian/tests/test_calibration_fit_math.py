"""Exact calibration arithmetic on invented inputs, decision 0062."""

from decimal import Decimal
from fractions import Fraction as F
from itertools import permutations, product
from math import prod
from pathlib import Path
from runpy import run_path
from types import SimpleNamespace

import pytest
from custodian.tests.repository_root import repository_root

from eii_custodian.worldgen.calibration import fit, table, values

HALF = F(1, 2)
SERIES = ((F(1, 10), F(3)), (HALF, F(6)), (F(9, 10), F(14)))
PAIR = (F(1), F(2))


@pytest.fixture(scope="module")
def derivation():
    path = repository_root(Path(__file__)) / "docs/decisions/0062/derive_tolerances.py"
    return SimpleNamespace(**run_path(str(path)))


def test_binomial_limits_by_counting_every_outcome():
    targets = (F(0), F(1, 1000), F(1, 40), F(1, 3), HALF, F(39, 40), F(999, 1000), F(1))
    for n, target in product(range(1, 9), targets):
        mass = [F(0)] * (n + 1)
        for bits in product((0, 1), repeat=n):
            mass[sum(bits)] += prod(target if bit else 1 - target for bit in bits)
        assert sum(mass) == 1
        for tests in (1, 8):
            cutoff = F(1, 40 * tests)
            assert fit.tail_level(tests) == cutoff
            lo, hi = fit.binomial_limits(n, target, cutoff)
            for k in range(n + 1):
                assert (lo <= k) == (sum(mass[: k + 1]) >= cutoff)
                assert (hi >= k) == (sum(mass[k:]) >= cutoff)


def test_share_limits_match_derivation(derivation):
    for tests in (1, 3, 1000):
        c = derivation.tail_level(tests)
        assert fit.tail_level(tests) == c
        for n, target in product((1, 7, 20), (F(0), F(1, 40), HALF, F(9, 10), F(1))):
            assert fit._check_share(n, target) is derivation._check_share(n, target)
            assert fit.binomial_limits(n, target, c) == derivation.binomial_limits(
                n, target, c
            )


def test_finite_laws_match_derivation(derivation):
    units = ((1, F(0)), (2, F(1, 3)), (3, HALF), (1, F(1)))
    weighted = derivation.weighted_bernoulli_pmf(units)
    finite = derivation.hypergeometric_pmf(10, 4, 6)
    assert fit.weighted_bernoulli_pmf(units) == weighted
    assert fit.hypergeometric_pmf(10, 4, 6) == finite
    for law, k in product((finite, weighted), range(8)):
        c = derivation.tail_level(1)
        assert fit.pmf_tail_pass(law, k, c) is derivation.pmf_tail_pass(law, k, c)


def test_percentiles_match_derivation(derivation):
    for n, p in product((1, 2, 4, 11), (F(0), F(1, 4), HALF, F(9, 10), F(1))):
        drawn = derivation.construct(SERIES, n)
        observed = fit.hf7(drawn, p)
        assert type(observed) is F
        assert observed == derivation.hf7(drawn, p)
        assert fit.predicted_hf7(SERIES, n, p) == derivation.predicted_hf7(SERIES, n, p)
        assert fit.interpolate(SERIES, p) == derivation._interpolate(SERIES, p)


def test_shape_statistics_match_derivation(derivation):
    counts = ((20, 40, 40), (10, 10, 30), (2, 3, 5), (4, 4, 2))
    rows = []
    for counts_row in counts:
        row = tuple(map(F, counts_row))
        assert fit.shares(row) == tuple(derivation.shares(row))
        rows.append(fit.shares(row))
    for sample in (rows[:3], rows):
        assert fit.mean_rows(sample) == derivation.mean_rows(sample)
        assert fit.max_gap(*sample[:2]) == derivation.max_gap(*sample[:2])
        assert fit.loo_gaps(sample) == derivation.loo_gaps(sample)
        assert fit.loo_median_gap(sample) == derivation.loo_median_gap(sample)
        for ordering in permutations(sample):
            assert fit.loo_median_gap(ordering) == derivation.loo_median_gap(sample)


def test_rank_comparisons_match_derivation(derivation):
    x = tuple(map(F, (1, 3, 3, 9)))
    for y in (x, x[::-1], tuple(map(F, (2, 1, 1, 4)))):
        assert fit.average_ranks(y) == derivation.average_ranks(y)
        moments = derivation._moments(x, y)
        assert fit._moments(x, y) == moments
        for r in (F(-1), -HALF, F(0), F(9, 10), F(1)):
            assert fit.corr_cmp(*moments, r) == derivation.corr_cmp(*moments, r)
            assert fit.spearman_cmp(x, y, r) == derivation.spearman_cmp(x, y, r)
            assert fit.f15_check(x, y, r) == derivation.f15_check(x, y, r)


def test_fixed_bands_match_derivation(derivation):
    anchor = (F(40),) + (F(10),) * 6
    for shift in (F(0), F(2), F(3)):
        world = (F(40) + shift, F(10) - shift, *anchor[2:])
        args = (anchor, world, 1000, 1000)
        assert fit.size_check(*args) == derivation.size_check(*args)
    for wage in (4500, 5500, 5600):
        args = (F(5000), F(wage), "monthly", "monthly")
        assert fit.mean_check(*args) == derivation.mean_check(*args)


def test_permuting_draws_preserves_percentile_median_and_paired_ranks():
    draws = (F(1), F(1), F(5), F(9))
    ranks = (F(3, 2), F(3, 2), F(3), F(4))
    prices = (F(4), F(8), F(2), F(1))
    declared = values.DeclaredFormat(1, 1, Decimal("1"), "a" * 64)
    for order in permutations(range(len(draws))):
        x = tuple(draws[i] for i in order)
        y = tuple(prices[i] for i in order)
        assert fit.hf7(x, F(3, 4)) == 6
        assert fit.hf7(x, HALF) == 3
        assert fit.average_ranks(x) == [ranks[i] for i in order]
        assert fit.spearman_cmp(x, y, -HALF) == -1
        assert table.rounded_median([Decimal(int(v)) for v in x], declared) == 3


def test_table_exposes_the_same_half_even_median():
    assert getattr(table, "rounded_median", None) is values.rounded_median
    declared = values.DeclaredFormat(1, 1, Decimal("2"), "a" * 64)
    assert table.rounded_median([Decimal(4), Decimal(6)], declared) == 4
    assert table.rounded_median([Decimal(8), Decimal(6)], declared) == 8


def test_refusal_carries_only_the_closed_code():
    for bad in ("FIT_UNDEFINED 17", "cell_SYN", 17, []):
        assert fit.CalibrationFitError(bad).args == ("FIT_INPUT",)
    assert fit.CalibrationFitError("FIT_UNDEFINED").args == ("FIT_UNDEFINED",)


@pytest.mark.parametrize(
    "function,args,reason",
    [
        (fit.tail_level, (-1,), "FIT_UNDEFINED"),
        (fit._check_share, (0, HALF), "FIT_UNDEFINED"),
        (fit._check_share, (1, F(2)), "FIT_INPUT"),
        (fit.binomial_limits, (1, F(0), HALF), "FIT_SPEC_MISSING"),
        (fit.hypergeometric_pmf, (4, 5, 2), "FIT_INPUT"),
        (fit.hypergeometric_pmf, (4, 1, 5), "FIT_INPUT"),
        (fit.hypergeometric_pmf, (4, 1, 0), "FIT_UNDEFINED"),
        (fit.weighted_bernoulli_pmf, ((),), "FIT_UNDEFINED"),
        (fit.weighted_bernoulli_pmf, (((0, HALF),),), "FIT_INPUT"),
        (fit.weighted_bernoulli_pmf, (((1, F(2)),),), "FIT_INPUT"),
        (fit.hf7, ((), HALF), "FIT_UNDEFINED"),
        (fit.predicted_hf7, (SERIES, 0, HALF), "FIT_UNDEFINED"),
        (fit.predicted_hf7, ((), 2, HALF), "FIT_UNDEFINED"),
        (fit.mean_rows, ((PAIR, (F(1),)),), "FIT_UNDEFINED"),
        (fit.max_gap, (PAIR, (F(1),)), "FIT_UNDEFINED"),
        (fit.max_gap, ((), ()), "FIT_UNDEFINED"),
        (fit.loo_gaps, ((PAIR, PAIR),), "FIT_UNDEFINED"),
        (fit._moments, (PAIR, (*PAIR, F(3))), "FIT_UNDEFINED"),
        (fit._moments, ((F(1),), (F(2),)), "FIT_UNDEFINED"),
        (fit.corr_cmp, (F(0), F(0), F(1), HALF), "FIT_UNDEFINED"),
        (fit.corr_cmp, (F(0), F(1), F(0), HALF), "FIT_UNDEFINED"),
        (fit.shares, ((F(-1), F(2)),), "FIT_UNDEFINED"),
        (fit.shares, ((F(0),),), "FIT_UNDEFINED"),
    ],
    ids=[
        "tests",
        "count",
        "target",
        "cutoff",
        "marked",
        "drawn",
        "empty-draw",
        "empty-units",
        "weight",
        "probability",
        "empty-values",
        "empty-grid",
        "no-knots",
        "uneven-rows",
        "uneven-pair",
        "empty-pair",
        "few-rows",
        "unpaired",
        "singleton",
        "constant-x",
        "constant-y",
        "negative",
        "zero-sum",
    ],
)
def test_undefined_or_invalid_inputs(function, args, reason):
    with pytest.raises((ValueError, IndexError, ArithmeticError)) as error:
        function(*args)
    assert error.type is fit.CalibrationFitError
    assert error.value.args == (reason,)


@pytest.mark.parametrize(
    "function,args",
    [
        (fit.pmf_tail_pass, ({0: F(1)}, 0.0, HALF)),
        (fit.pmf_tail_pass, ({0.0: F(1)}, 0, HALF)),
        (fit.pmf_tail_pass, ({0: 1.0}, 0, HALF)),
        (fit.pmf_tail_pass, ({0: F(1)}, 0, 0.25)),
        (fit.hypergeometric_pmf, (4.0, 1, 2)),
        (fit.weighted_bernoulli_pmf, (((1, 0.5),),)),
        (fit.hf7, ((F(1), 2.0), HALF)),
        (fit.hf7, (PAIR, 0.5)),
        (fit.predicted_hf7, (SERIES, 1.0, HALF)),
        (fit.predicted_hf7, (SERIES, 2, 0.5)),
        (fit.predicted_hf7, (((HALF, 2.0),), 2, HALF)),
        (fit.mean_rows, ((PAIR, (F(1), 2.0)),)),
        (fit.max_gap, (PAIR, (F(1), 2.0))),
        (fit.average_ranks, ((F(1), 2.0),)),
        (fit._moments, (PAIR, (F(1), 2.0))),
        (fit.corr_cmp, (F(1), F(1), F(1), 0.5)),
        (fit.spearman_cmp, (PAIR, PAIR, 0.5)),
        (fit.f15_check, (PAIR, PAIR, 0.5)),
        (fit.size_check, (PAIR, PAIR, 1000, 1000.0)),
        (fit.mean_check, (F(1), 1.0)),
        (fit.require_fractions, ((F(1), 2.0),)),
    ],
    ids=[
        "observation",
        "support",
        "mass",
        "level",
        "population",
        "chance",
        "draw",
        "percentile",
        "grid-size",
        "grid-rank",
        "knot",
        "rows",
        "gap",
        "ranks",
        "moments",
        "correlation",
        "spearman",
        "f15",
        "units",
        "pay",
        "fraction",
    ],
)
def test_float_is_not_a_decision_input(function, args):
    with pytest.raises((ValueError, TypeError)) as error:
        function(*args)
    assert error.type is fit.CalibrationFitError
    assert error.value.args == ("FIT_INPUT",)


def test_equal_float_cannot_reuse_an_exact_limit():
    c = F(1, 4)
    assert fit.binomial_limits(1, HALF, c) == (0, 1)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_UNDEFINED$"):
        fit.binomial_limits(1.0, HALF, c)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        fit.binomial_limits(1, 0.5, c)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        fit.binomial_limits(1, HALF, 0.25)


def test_non_fraction_share_is_refused_before_summing():
    for invalid in (0.5, object()):
        with pytest.raises((ValueError, TypeError)) as error:
            fit.shares((F(1), invalid))
        assert error.type is fit.CalibrationFitError
        assert error.value.args == ("FIT_UNDEFINED",)


def test_finite_tails_require_support_and_both_inclusive_masses():
    law = {0: F(1, 40), 2: F(19, 20), 4: F(1, 40)}
    assert fit.pmf_tail_pass(law, 0, F(1, 40))
    assert fit.pmf_tail_pass(law, 4, F(1, 40))
    assert not fit.pmf_tail_pass(law, 1, F(1, 40))
    assert not fit.pmf_tail_pass(law, 0, F(1, 39))
    assert not fit.pmf_tail_pass(law, 4, F(1, 39))


@pytest.mark.parametrize(
    "function,args,reason",
    [
        (fit.mean_check, (F(0), F(10)), "FIT_UNDEFINED"),
        (fit.mean_check, (F(-1), F(10)), "FIT_UNDEFINED"),
        (fit.mean_check, (F(10), F(10), "annual"), "ANNUAL_AS_MONTHLY"),
        (fit.mean_check, (F(10), F(10), "monthly", "annual"), "ANNUAL_AS_MONTHLY"),
        (fit.mean_check, (F(10), F(12)), "FIT_OUT_OF_TOLERANCE"),
        (fit.size_check, (PAIR, PAIR, 1000, 999), "UNSUPPORTED_COVERAGE"),
        (fit.f15_check, (PAIR, (F(1), F(1)), HALF), "FIT_UNDEFINED"),
    ],
    ids=[
        "zero",
        "negative",
        "public-basis",
        "world-basis",
        "outside",
        "coverage",
        "flat",
    ],
)
def test_closed_negative_outcomes(function, args, reason):
    assert function(*args) == reason


def test_both_extreme_counts_pass_at_their_exact_mass():
    # Two fair trials give each extreme one of the four equally likely outcomes.
    mass = HALF**2
    assert fit.binomial_limits(2, HALF, mass) == (0, 2)
    assert fit.binomial_limits(2, HALF, mass + F(1, 1000)) == (1, 1)
