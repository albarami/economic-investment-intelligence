"""S4-T12 production guards, invented data only (decision 0062)."""

from fractions import Fraction as F
from itertools import product
from math import comb

import pytest

from eii_custodian.worldgen.calibration import fit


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


def test_float_cannot_decide_production_fit():
    with pytest.raises(fit.CalibrationFitError, match="FIT_INPUT"):
        fit.f15_check((1.0, 2.0), (1.0, 2.0), F(1))
    with pytest.raises(fit.CalibrationFitError, match="FIT_INPUT"):
        fit.mean_check(5000.0, 5000.0)


def test_rule_b_endpoint_sparse_and_crossing_fixed_band_plants():
    c = fit.tail_level(1000)
    assert fit.binomial_limits(1000, F(2, 100), c)[0] > 0
    assert fit.binomial_limits(10, F(1, 100), fit.tail_level(1)) == (0, 1)
    lo, hi = fit.binomial_limits(2000, F(12, 100), c)
    assert lo <= 298 <= hi
    lo, hi = fit.binomial_limits(5000, F(4, 100), c)
    assert not lo <= 280 <= hi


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
