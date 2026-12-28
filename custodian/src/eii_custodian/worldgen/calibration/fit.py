"""Custodian-only calibration fit arithmetic (decision 0062 and SYN-91)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from fractions import Fraction
from functools import lru_cache
from statistics import median

from eii_custodian.worldgen.employment.constants import (
    FIT_ALPHA_DENOMINATOR,
    FIT_F15_BAND,
    FIT_HALF,
    FIT_MEAN_BAND,
    FIT_MIN_SHAPE_ROWS,
    FIT_PAIR,
    FIT_PERCENT_SCALE,
    FIT_SIZE_FLOOR,
    FIT_SIZE_POINTS,
)
from eii_custodian.worldgen.wages.levels import Series, interpolate

PASS = "PASS"
OUT = "FIT_OUT_OF_TOLERANCE"
UNDEFINED = "FIT_UNDEFINED"
ANNUAL_AS_MONTHLY = "ANNUAL_AS_MONTHLY"
UNSUPPORTED_COVERAGE = "UNSUPPORTED_COVERAGE"
REFUSALS = frozenset(
    {
        "FIT_SPEC_MISSING",
        "FIT_OUT_OF_TOLERANCE",
        "FIT_EXACT_MISMATCH",
        "FIT_UNDEFINED",
        "FIT_REPORT_VALUE_LEAK",
        "FIT_SOURCE_PRIORITY",
        "FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION",
        "FIT_PUBLIC_SIZE_REBANDING",
        "FIT_RECORD_JOIN_FORBIDDEN",
        "FIT_CONTROL_CHANGED",
        "FIT_REQUIRED_CHECK_MISSING",
        "FIT_INPUT",
        "PAY_FIT_SPEC_MISSING",
        "PUBLIC_SEX_JOIN_FORBIDDEN",
        "cell_exactness",
        "salary_median",
        "missing_calibration",
        "sandbox_refused",
    }
)


class CalibrationFitError(ValueError):
    """Only a closed code is ever an exception argument; never repr an input."""

    def __init__(self, code: object = "FIT_INPUT") -> None:
        super().__init__(
            code if type(code) is str and code in REFUSALS else "FIT_INPUT"
        )


def tail_level(tests: int) -> Fraction:
    if type(tests) is not int or tests < 1:
        raise CalibrationFitError("FIT_UNDEFINED")
    return Fraction(1, FIT_PAIR * FIT_ALPHA_DENOMINATOR * tests)


def _check_share(n: int, t: Fraction) -> None:
    if type(n) is not int or n < 1:
        raise CalibrationFitError("FIT_UNDEFINED")
    if type(t) is not Fraction or not 0 <= t <= 1:
        raise CalibrationFitError("FIT_INPUT")


# Equal-valued floats must never bypass the type checks on a cache hit.
@lru_cache(maxsize=None, typed=True)
def binomial_limits(n: int, t: Fraction, c: Fraction) -> tuple[int, int]:
    """Acceptance limits [lo, hi] of Rule B, exact integer arithmetic.

    lo is the smallest k with P(X <= k) >= c and hi the largest k with
    P(X >= k) >= c, for X ~ Bin(n, t). A count k passes iff lo <= k <= hi
    (equality at the level passes). Under the null each tail rejects with
    probability < c, so a cell rejects with probability < 2c = alpha / K.
    """
    _check_share(n, t)
    if type(c) is not Fraction or not 0 < c < FIT_HALF:
        raise CalibrationFitError("FIT_SPEC_MISSING")
    if t == 0:
        return 0, 0
    if t == 1:
        return n, n
    if t > FIT_HALF:  # count the other category: Bin(n, 1 - t)
        reflected_lo, reflected_hi = binomial_limits(n, 1 - t, c)
        return n - reflected_hi, n - reflected_lo
    a, b = t.numerator, t.denominator
    total = b**n  # P(.) * b^n are integers
    need = c.numerator * total  # P >= c  <=>  integer * c.den >= need
    cd = c.denominator
    stop = total * cd - need  # P(X >= i + 1) < c  <=>  cum * cd > stop
    term = (b - a) ** n  # C(n,0) a^0 (b-a)^n
    cum = 0
    lo: int | None = None
    i = 0
    while True:
        cum += term  # cum = b^n * P(X <= i)
        scaled = cum * cd
        if lo is None and scaled >= need:
            lo = i
        if scaled > stop:
            assert lo is not None
            return lo, i
        term = term * ((n - i) * a) // ((i + 1) * (b - a))
        i += 1


def pmf_tail_pass(pmf: dict[int, Fraction], k: int, c: Fraction) -> bool:
    """Exact two-sided tail test on a finite distribution.

    k passes iff k is a possible value and both P(S <= k) and P(S >= k) reach
    c. A count the declared mechanism cannot produce fails.
    """
    if type(k) is not int or any(type(v) is not int for v in pmf):
        raise CalibrationFitError("FIT_INPUT")
    require_fractions((*pmf.values(), c))
    if pmf.get(k, 0) == 0:
        return False
    lower = sum((p for v, p in pmf.items() if v <= k), Fraction(0))
    upper = sum((p for v, p in pmf.items() if v >= k), Fraction(0))
    return lower >= c and upper >= c


def hypergeometric_pmf(population: int, marked: int, drawn: int) -> dict[int, Fraction]:
    """Marked units among ``drawn`` taken without replacement: exact law."""
    if any(type(v) is not int for v in (population, marked, drawn)):
        raise CalibrationFitError("FIT_INPUT")
    if not 0 <= marked <= population or not 0 <= drawn <= population:
        raise CalibrationFitError("FIT_INPUT")
    if drawn == 0:
        raise CalibrationFitError("FIT_UNDEFINED")
    whole = math.comb(population, drawn)
    return {
        x: Fraction(
            math.comb(marked, x) * math.comb(population - marked, drawn - x), whole
        )
        for x in range(max(0, drawn - population + marked), min(marked, drawn) + 1)
    }


def weighted_bernoulli_pmf(
    units: Sequence[tuple[int, Fraction]],
) -> dict[int, Fraction]:
    """Exact law of S = sum w_j B_j, B_j independent Bernoulli(p_j).

    A unit is a person whose w_j trips all carry the person's category, or an
    employer cluster whose w_j workers share one accommodation draw. S is the
    weighted (trip- or worker-weighted) count; its expectation divided by the
    total weight is the declared share only if sum w_j p_j = t * sum w_j.
    """
    if not units:
        raise CalibrationFitError("FIT_UNDEFINED")
    dist: dict[int, Fraction] = {0: Fraction(1)}
    for w, p in units:
        if type(w) is not int or w < 1 or type(p) is not Fraction or not 0 <= p <= 1:
            raise CalibrationFitError("FIT_INPUT")
        nxt: dict[int, Fraction] = {}
        for s, q in dist.items():
            if p < 1:
                nxt[s] = nxt.get(s, Fraction(0)) + q * (1 - p)
            if p > 0:
                nxt[s + w] = nxt.get(s + w, Fraction(0)) + q * p
        dist = nxt
    return dist


def hf7(values: Sequence[Fraction], p: Fraction) -> Fraction:
    """Hyndman-Fan type 7: position (n-1)p, linear between order statistics."""
    if not values:
        raise CalibrationFitError("FIT_UNDEFINED")
    require_fractions((*values, p))
    x = sorted(values)
    h = (len(x) - 1) * p
    j = math.floor(h)
    if j + 1 >= len(x):
        return x[-1]
    return x[j] + (h - j) * (x[j + 1] - x[j])


def predicted_hf7(series: Series, n: int, p: Fraction) -> Fraction:
    """L(p): type 7 of the undisturbed, unrounded construction, in closed form.

    n = 1: the singleton's value, Q*(1/2), at every p. n >= 2: with
    w = 1/(n-1), h = (n-1)p and j = floor(h), L(p) interpolates Q* linearly
    between the rank-grid points j w and (j+1) w. At a grid-aligned knot
    (h an integer) L(p) = Q*(p): the interpolation discrepancy is zero.
    """
    if type(n) is not int:
        raise CalibrationFitError("FIT_INPUT")
    require_fractions((p,))
    for point in series:
        require_fractions(point)
    if n < 1 or not series:
        raise CalibrationFitError("FIT_UNDEFINED")
    if n == 1:
        return interpolate(series, FIT_HALF)
    h = (n - 1) * p
    j = math.floor(h)
    left = interpolate(series, Fraction(j, n - 1))
    if j + 1 >= n:
        return left
    right = interpolate(series, Fraction(j + 1, n - 1))
    return left + (h - j) * (right - left)


def mean_rows(rows: Sequence[Sequence[Fraction]]) -> list[Fraction]:
    for row in rows:
        if len(row) != len(rows[0]):
            raise CalibrationFitError("FIT_UNDEFINED")
        require_fractions(row)
    return [sum(col, Fraction(0)) / len(rows) for col in zip(*rows, strict=True)]


def max_gap(a: Sequence[Fraction], b: Sequence[Fraction]) -> Fraction:
    if not a or len(a) != len(b):
        raise CalibrationFitError("FIT_UNDEFINED")
    require_fractions((*a, *b))
    return max(abs(x - y) for x, y in zip(a, b, strict=True))


def loo_gaps(rows: Sequence[Sequence[Fraction]]) -> list[Fraction]:
    if len(rows) < FIT_MIN_SHAPE_ROWS:
        raise CalibrationFitError("FIT_UNDEFINED")
    return [
        max_gap(row, mean_rows([r for j, r in enumerate(rows) if j != i]))
        for i, row in enumerate(rows)
    ]


def loo_median_gap(rows: Sequence[Sequence[Fraction]]) -> Fraction:
    """Median over rows of the row's largest gap to the mean of the others."""
    return Fraction(median(loo_gaps(rows)))


def average_ranks(values: Sequence[Fraction]) -> list[Fraction]:
    require_fractions(values)
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [Fraction(0)] * len(values)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and values[order[j + 1]] == values[order[i]]:
            j += 1
        mid = Fraction(i + j + FIT_PAIR, FIT_PAIR)
        for k in range(i, j + 1):
            ranks[order[k]] = mid
        i = j + 1
    return ranks


def _moments(
    x: Sequence[Fraction], y: Sequence[Fraction]
) -> tuple[Fraction, Fraction, Fraction]:
    if len(x) != len(y) or len(x) < FIT_PAIR:
        raise CalibrationFitError("FIT_UNDEFINED")
    require_fractions((*x, *y))
    rx, ry = average_ranks(x), average_ranks(y)
    mx, my = sum(rx, Fraction()) / len(rx), sum(ry, Fraction()) / len(ry)
    sxy = sum(((a - mx) * (b - my) for a, b in zip(rx, ry, strict=True)), Fraction())
    sxx = sum(((a - mx) ** FIT_PAIR for a in rx), Fraction())
    syy = sum(((b - my) ** FIT_PAIR for b in ry), Fraction())
    return sxy, sxx, syy


def corr_cmp(sxy: Fraction, sxx: Fraction, syy: Fraction, r: Fraction) -> int:
    """Sign of sxy / sqrt(sxx syy) - r, exactly (no square root taken)."""
    require_fractions((sxy, sxx, syy, r))
    if sxx == 0 or syy == 0:
        raise CalibrationFitError("FIT_UNDEFINED")
    s = sxx * syy
    if sxy >= 0 and r < 0:
        return 1
    if sxy < 0 and r >= 0:
        return -1
    lhs, rhs = sxy * sxy, r * r * s
    if sxy >= 0:  # both non-negative
        return (lhs > rhs) - (lhs < rhs)
    return (rhs > lhs) - (rhs < lhs)  # both negative: larger |.| is smaller


def spearman_cmp(x: Sequence[Fraction], y: Sequence[Fraction], r: Fraction) -> int:
    return corr_cmp(*_moments(x, y), r)


def f15_check(
    wages: Sequence[Fraction],
    prices: Sequence[Fraction],
    target: Fraction,
) -> str:
    """F15 with the proposed estimator: |rho - target| <= tol, exact."""
    require_fractions((*wages, *prices, target))
    tol = FIT_F15_BAND
    if len(set(wages)) < FIT_PAIR or len(set(prices)) < FIT_PAIR:
        return UNDEFINED
    low = spearman_cmp(wages, prices, target - tol)
    high = spearman_cmp(wages, prices, target + tol)
    return PASS if low >= 0 and high <= 0 else OUT


def size_check(
    public: Sequence[Fraction],
    world: Sequence[Fraction],
    units_public: int,
    units_world: int,
) -> str:
    """SIZE: every class share within ``points`` percentage points, own classes."""
    if len(public) != len(world):
        return "FIT_PUBLIC_SIZE_REBANDING"
    if type(units_public) is not int or type(units_world) is not int:
        raise CalibrationFitError("FIT_INPUT")
    if units_public < FIT_SIZE_FLOOR or units_world < FIT_SIZE_FLOOR:
        return UNSUPPORTED_COVERAGE
    gap = max_gap(shares(public), shares(world)) * FIT_PERCENT_SCALE
    return PASS if gap <= FIT_SIZE_POINTS else OUT


def mean_check(
    public: Fraction,
    synthetic: Fraction,
    public_basis: str = "monthly",
    synthetic_basis: str = "monthly",
) -> str:
    """MEANS: |synthetic / public - 1| <= 10%, same monthly basis only."""
    require_fractions((public, synthetic))
    if public_basis != synthetic_basis or public_basis != "monthly":
        return ANNUAL_AS_MONTHLY
    if public <= 0:
        return UNDEFINED
    return PASS if abs(synthetic / public - 1) <= FIT_MEAN_BAND else OUT


def shares(row: Sequence[Fraction]) -> tuple[Fraction, ...]:
    if any(type(v) is not Fraction or v < 0 for v in row):
        raise CalibrationFitError("FIT_UNDEFINED")
    total = sum(row, Fraction())
    if total <= 0:
        raise CalibrationFitError("FIT_UNDEFINED")
    return tuple(v / total for v in row)


def require_fractions(values: Sequence[Fraction]) -> None:
    if any(type(v) is not Fraction for v in values):
        raise CalibrationFitError("FIT_INPUT")
