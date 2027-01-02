"""Custodian-only calibration fit; decision 0062 and SYN-91.

The reviewed declarations are frozen before numerator access. Numerical helpers
are production ports of the accepted exact derivations, with closed refusals.
No private input or internal statistic is logged or serialized here.
"""

from __future__ import annotations

import hashlib
import math
from collections import Counter
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from functools import lru_cache
from itertools import pairwise
from pathlib import Path
from statistics import median
from types import MappingProxyType
from typing import TypeGuard

import yaml

from eii_custodian.conformance.locate import repository_root
from eii_custodian.mobility.cache_admission import (
    HourlyShapeWeatherDeclaration,
    WeatherSource,
)
from eii_custodian.mobility.declarations import MovementDeclaration
from eii_custodian.mobility.hourly import SHA_HEX
from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.mobility.models import SourceChain as MovementSourceChain
from eii_custodian.mobility.year_declarations import (
    HealthPresenceDeclaration,
    MunicipalShareDeclaration,
    VisitorMonthDeclaration,
    health_presence_outcome,
    municipal_share_outcome,
    visitor_month_outcome,
)
from eii_custodian.worldgen.calibration.further import (
    FurtherInputs,
    FurtherTable,
    GenderState,
)
from eii_custodian.worldgen.calibration.private_detail import _private_chain
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant, require_grant
from eii_custodian.worldgen.calibration.selection import Anchor, Selection, SourceChain
from eii_custodian.worldgen.calibration.table import load_table
from eii_custodian.worldgen.calibration.values import (
    CalibrationError,
    CalibrationTable,
    DeclaredFormat,
    WorkforceCell,
    rounded_median,
)
from eii_custodian.worldgen.employment.constants import (
    FIT_ALPHA_DENOMINATOR,
    FIT_F15_BAND,
    FIT_H1_THRESHOLD,
    FIT_H2_THRESHOLD,
    FIT_H3_BAND,
    FIT_HALF,
    FIT_MEAN_BAND,
    FIT_MIN_SHAPE_ROWS,
    FIT_OCCUPATION_GROUPS,
    FIT_PAIR,
    FIT_PERCENT_SCALE,
    FIT_PUBLIC_CLASS_COUNT,
    FIT_RESOLVED_MIN,
    FIT_RESTAURANT_BAND,
    FIT_SIZE_FLOOR,
    FIT_SIZE_POINTS,
    FIT_UNKNOWN_LIMIT,
    FIT_ZONE_SHARE_BAND,
    STOCK_PERIOD,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.stock import StockResult, _band, _bands
from eii_custodian.worldgen.family_declarations import (
    NationalityDrawDeclaration,
    PublicMeanDeclaration,
    PublicSizeDeclaration,
    nationality_draw_outcome,
    public_means_gap,
    public_size_declaration_outcome,
)
from eii_custodian.worldgen.input_record import (
    UnsignedInputRecord,
    _identity,
    calibration_digest,
    to_bytes,
)
from eii_custodian.worldgen.isic import load_isic
from eii_custodian.worldgen.register.reader import RegisterCompany, RegisterInputs
from eii_custodian.worldgen.residence.check_declarations import (
    HOME_CHECK_IDS,
    HomeCheckDeclaration,
    declare_home_checks,
)
from eii_custodian.worldgen.residence.margins import KINDS
from eii_custodian.worldgen.residence.parameters import HomesParameters
from eii_custodian.worldgen.residence.people import PeopleTable
from eii_custodian.worldgen.residents import (
    LEVEL_YEAR,
    SHARE_YEAR,
    level_targets,
    municipal_part,
)
from eii_custodian.worldgen.sealed import json_object
from eii_custodian.worldgen.wages.check_declarations import (
    PAY_CHECK_IDS,
    PayCheckDeclaration,
    declare_pay_checks,
)
from eii_custodian.worldgen.wages.coverage import (
    CoveragePolicy,
    Employer,
    classify_coverage,
    spread_memberships,
)
from eii_custodian.worldgen.wages.levels import (
    FitSpec,
    MeanAdmission,
    PayFormat,
    Series,
    exact_median,
    interpolate,
    remeasure_means,
    spread_series,
)
from eii_custodian.worldgen.wages.reference import PayResult
from eii_custodian.worldgen.zone_stock import _residents

PASS = "PASS"
OUT = "FIT_OUT_OF_TOLERANCE"
# The codes that judge a value; every other code is a gap or a refusal.
JUDGED = frozenset({PASS, OUT, "FIT_EXACT_MISMATCH"})
UNDEFINED = "FIT_UNDEFINED"
ANNUAL_AS_MONTHLY = "ANNUAL_AS_MONTHLY"
UNSUPPORTED_COVERAGE = "UNSUPPORTED_COVERAGE"
GAPS = frozenset(
    {
        "MISSING_TOLERANCE",
        "MISSING_INPUT",
        "MISSING_METHOD",
        "MISSING_DECLARATIONS",
        "NOT_DRAWN",
        "MISMATCHED_POPULATION",
        "MISMATCHED_PERIOD",
        "ANNUAL_AS_MONTHLY",
        "SPANNING_CLASS",
        "INCOMPATIBLE_CLASS",
        "UNCONFIRMED_MAPPING",
        "UNRESOLVED_PAY",
        "UNSUPPORTED_COVERAGE",
    }
)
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
# F3 stays withheld until the dated confirmation of the census table and the
# question of residence against presence on the night (decision 0219). F4, F5
# and F20 stay withheld for want of rows. Decision 0062 leaves the other
# methods or tolerances open even for perfect observations.
WITHHELD = frozenset(
    {
        "F3",
        "F4",
        "F5",
        "F19",
        "F20",
        "F21",
        "X1",
        "INTERNATIONAL_VISITORS",
        "OTHER_CORRELATIONS",
    }
)
# These pass only on PeopleEvidence, which holds the published rows.
PEOPLE_CHECKS = ("F1", "F2", "F3")
# F16 passes only on AttachedEvidence, which holds the first table itself.
ATTACHED_CHECKS = ("F16",)
SIZE_BANDS_FILE = "custodian/worldgen/register/size_bands.csv"
ISIC_FILE = "custodian/worldgen/isic_rev4.toml"
STOCK_TABLE = "december_stock.csv"
TARGET_TABLE = "december_salary_targets.csv"
PEOPLE_SOURCE = "pop_muni"
CENSUS_SOURCE = "census_hh_type_2020"
DRAWN_FAMILIES = (
    "NATIONALITY",
    "EMPLOYMENT_GENDER",
    "MOVEMENT_AGE",
    "MOVEMENT_GENDER",
    "JOINERS",
    "LEAVERS",
    "ACCOMMODATION",
    "STALENESS",
)
MECHANISMS = frozenset(
    {
        "iid_equal_weight",
        "weighted_independent",
        "without_replacement",
        "deterministic_allocation",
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


@dataclass(frozen=True, slots=True, repr=False)
class CheckEntry:
    check_id: str
    role: str
    method: str
    version: str
    population: str
    period: str
    denominator: str
    units: str
    source_classes: str
    mapping: str
    estimator: str
    tolerance_ref: str | None
    required_declaration: tuple[str, ...]
    tolerance_source: str = "roster"
    gap: str = "MISSING_DECLARATIONS"


@dataclass(frozen=True, repr=False)
class ShareDeclaration:
    numerator: str | None = None
    denominator: str | None = None
    target_population: str | None = None
    unit: str | None = None
    weights: str | None = None
    conditional_independence: str | None = None
    eligibility: str | None = None
    mechanism: str | None = None
    rounding: str | None = None
    categories: tuple[str, ...] = ()


@dataclass(frozen=True, repr=False)
class ShareCellSpec:
    # All quantities here precede category observations; n is in statistic units.
    n: int
    targets: tuple[Fraction, ...]
    units: tuple[tuple[int, tuple[Fraction, ...]], ...] = ()
    population: int = 0
    marked: tuple[int, ...] = ()
    weighted_computable: bool = False
    eligible: bool = True


@dataclass(frozen=True, repr=False)
class ShareFamily:
    check_id: str
    declaration: ShareDeclaration | None
    cells: tuple[ShareCellSpec, ...]


@dataclass(frozen=True, repr=False)
class GenderFitCell:
    occupation: str
    activity: str
    n: int


@dataclass(frozen=True, repr=False)
class EmploymentGenderSpec:
    """Private admission and occupation/activity mapping, never external targets."""

    state: GenderState
    declaration: ShareDeclaration | None
    cells: tuple[GenderFitCell, ...]
    categories: tuple[str, ...]
    population: str
    period: str
    origin: str = "private"
    record_join: bool = False


@dataclass(frozen=True, repr=False)
class FitPlan:
    roster: tuple[CheckEntry, ...]
    shares: tuple[ShareFamily, ...]
    family_size: int
    movement: tuple[MovementDeclaration, ...] = ()
    hourly_shape_weather: HourlyShapeWeatherDeclaration | None = None
    employment_gender: EmploymentGenderSpec | None = None
    weather_snapshot_sha256: str = ""
    visitor_months: VisitorMonthDeclaration | None = None
    health_presence: HealthPresenceDeclaration | None = None
    visitor_municipal_shares: MunicipalShareDeclaration | None = None
    pay_checks: tuple[PayCheckDeclaration, ...] | None = None
    nationality_draw: NationalityDrawDeclaration | None = None
    public_size_declaration: PublicSizeDeclaration | None = None
    public_means: tuple[PublicMeanDeclaration, ...] = ()
    home_checks: tuple[HomeCheckDeclaration, ...] | None = None


@dataclass(frozen=True, slots=True, repr=False)
class FitCheckRow:
    check_id: str
    tolerance_ref: str | None
    passed: bool


@dataclass(frozen=True, slots=True, repr=False)
class FitGapRow:
    check_id: str
    gap_reason: str


@dataclass(frozen=True, slots=True, repr=False)
class FitSummary:
    checks: tuple[FitCheckRow, ...]
    gaps: tuple[FitGapRow, ...]

    @property
    def complete(self) -> bool:
        return not self.gaps and bool(self.checks)


@dataclass(frozen=True, repr=False)
class SourcePolicy:
    selected_origin: str = "public"
    subdivide_nationality: bool = False
    reband_public_size: bool = False
    record_join: bool = False
    protected_join: bool = False
    public_sex_worker_anchor: bool = False


def check_source_policy(policy: SourcePolicy) -> None:
    if type(policy) is not SourcePolicy:
        raise CalibrationFitError("FIT_INPUT")
    if any(
        type(flag) is not bool
        for flag in (
            policy.subdivide_nationality,
            policy.reband_public_size,
            policy.record_join,
            policy.protected_join,
            policy.public_sex_worker_anchor,
        )
    ):
        raise CalibrationFitError("FIT_INPUT")
    if policy.selected_origin != "public":
        raise CalibrationFitError("FIT_SOURCE_PRIORITY")
    for condition, code in (
        (policy.subdivide_nationality, "FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION"),
        (policy.reband_public_size, "FIT_PUBLIC_SIZE_REBANDING"),
        (policy.record_join or policy.protected_join, "FIT_RECORD_JOIN_FORBIDDEN"),
        (policy.public_sex_worker_anchor, "PUBLIC_SEX_JOIN_FORBIDDEN"),
    ):
        if condition:
            raise CalibrationFitError(code)


@dataclass(frozen=True, repr=False)
class Compatibility:
    population: bool = True
    period: bool = True
    mapping: bool = True
    classes: bool = True
    pay_resolved: bool = True


def compatibility_gap(value: Compatibility) -> str | None:
    if type(value) is not Compatibility or any(
        type(flag) is not bool
        for flag in (
            value.population,
            value.period,
            value.mapping,
            value.classes,
            value.pay_resolved,
        )
    ):
        raise CalibrationFitError("FIT_INPUT")
    for valid, reason in (
        (value.population, "MISMATCHED_POPULATION"),
        (value.period, "MISMATCHED_PERIOD"),
        (value.mapping, "UNCONFIRMED_MAPPING"),
        (value.classes, "INCOMPATIBLE_CLASS"),
        (value.pay_resolved, "UNRESOLVED_PAY"),
    ):
        if not valid:
            return reason
    return None


def control_bytes(name: str) -> bytes:
    if name not in CONTROL_DIGESTS:
        raise CalibrationFitError("FIT_CONTROL_CHANGED")
    try:
        path = repository_root() / name
        if path.is_symlink():
            raise CalibrationFitError("FIT_CONTROL_CHANGED")
        return path.read_bytes()
    except OSError:
        raise CalibrationFitError("FIT_CONTROL_CHANGED") from None


def verify_controls(*, read_bytes: Callable[[str], bytes] = control_bytes) -> None:
    """Pinned stock implementation/config bytes; there is no refresh API."""
    try:
        for name, digest in CONTROL_DIGESTS.items():
            if hashlib.sha256(read_bytes(name)).hexdigest() != digest:
                raise CalibrationFitError("FIT_CONTROL_CHANGED")
    except OSError:
        raise CalibrationFitError("FIT_CONTROL_CHANGED") from None


def load_roster() -> tuple[CheckEntry, ...]:
    """Use the same immutable, hash-checked declaration throughout the fit."""
    try:
        path = repository_root() / "custodian/worldgen/calibration_fit_roster.yaml"
        info = path.stat()
        return _pinned_roster(path, info.st_ino, info.st_ctime_ns, info.st_size)
    except OSError:
        raise CalibrationFitError("FIT_SPEC_MISSING") from None


@lru_cache(maxsize=1)
def _pinned_roster(
    path: Path, inode: int, changed_ns: int, size: int
) -> tuple[CheckEntry, ...]:
    # Only the static specification is reused. Control bytes are checked afresh.
    try:
        body = path.read_bytes()
        if hashlib.sha256(body).hexdigest() != ROSTER_DIGEST:
            raise CalibrationFitError("FIT_SPEC_MISSING")
        rows = yaml.safe_load(body)["checks"]
        return tuple(
            CheckEntry(
                **{**row, "required_declaration": tuple(row["required_declaration"])}
            )
            for row in rows
        )
    except (OSError, ValueError, TypeError, KeyError, yaml.YAMLError):
        raise CalibrationFitError("FIT_SPEC_MISSING") from None


def declaration_gap(decl: ShareDeclaration | None) -> str | None:
    if decl is None or decl.mechanism not in MECHANISMS:
        return "MISSING_METHOD"
    if any(
        not getattr(decl, key)
        for key in (
            "numerator",
            "denominator",
            "target_population",
            "unit",
            "weights",
            "conditional_independence",
            "eligibility",
        )
    ):
        return "MISSING_DECLARATIONS"
    if decl.mechanism == "deterministic_allocation" and decl.rounding != "half_even":
        return "MISSING_DECLARATIONS"
    return None


def tests_in_cell(categories: int) -> int:
    if type(categories) is not int or categories < FIT_PAIR:
        raise CalibrationFitError("FIT_UNDEFINED")
    return 1 if categories == FIT_PAIR else categories


def fit_family_size(families: Sequence[ShareFamily]) -> int:
    """No numerator argument: one Bonferroni family across every drawn share."""
    return sum(
        tests_in_cell(len(cell.targets))
        for family in families
        if family.declaration is not None
        and declaration_gap(family.declaration) is None
        and family.declaration.mechanism
        in {"iid_equal_weight", "weighted_independent", "without_replacement"}
        for cell in family.cells
        if cell.eligible and cell.n > 0
    )


def nationality_guard(family: ShareFamily) -> None:
    """Decision 0062 item 2: only Qatari versus all non-Qatari workers."""
    if family.check_id == "NATIONALITY" and (
        (
            family.declaration is not None
            and family.declaration.categories != ("qatari", "non_qatari")
        )
        or any(len(cell.targets) != FIT_PAIR for cell in family.cells)
    ):
        raise CalibrationFitError("FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION")


def employment_gender_family(spec: EmploymentGenderSpec) -> ShareFamily | str:
    """Derive targets from the admitted private table before observations exist.

    Column kinds supply the declared format; cells supply the complete lawful
    occupation/activity mapping and denominators. Neither is inferred from a
    candidate row. Public sources and record joins never enter this adapter.
    """
    if type(spec) is not EmploymentGenderSpec:
        raise CalibrationFitError("PUBLIC_SEX_JOIN_FORBIDDEN")
    if (
        spec.origin != "private"
        or type(spec.record_join) is not bool
        or spec.record_join
    ):
        raise CalibrationFitError("PUBLIC_SEX_JOIN_FORBIDDEN")
    if type(spec.state) is not GenderState:
        return "MISSING_DECLARATIONS"
    if spec.state.status == "not_drawn" and spec.state.table is None:
        return "NOT_DRAWN"
    table = spec.state.table
    if spec.state.status != "drawn" or type(table) is not FurtherTable:
        return "MISSING_DECLARATIONS"
    if table.role != "gender_mix":
        raise CalibrationFitError("PUBLIC_SEX_JOIN_FORBIDDEN")
    if (
        not spec.population
        or not table.population
        or not spec.period
        or not table.period
    ):
        return "MISSING_DECLARATIONS"
    if spec.population != table.population:
        return "MISMATCHED_POPULATION"
    if spec.period != table.period:
        return "MISMATCHED_PERIOD"
    if not SHA_HEX.fullmatch(table.sha256) or spec.state.chain != (
        _private_chain(table, spec.period),
    ):
        return "MISSING_DECLARATIONS"
    gap = declaration_gap(spec.declaration)
    if gap is not None:
        return gap
    assert spec.declaration is not None
    if spec.declaration.target_population != spec.population:
        return "MISMATCHED_POPULATION"
    if (
        type(spec.cells) is not tuple
        or not spec.cells
        or any(type(c) is not GenderFitCell for c in spec.cells)
        or type(spec.categories) is not tuple
        or len(spec.categories) < FIT_PAIR
        or any(type(c) is not str or not c for c in spec.categories)
        or len(set(spec.categories)) != len(spec.categories)
    ):
        return "MISSING_DECLARATIONS"
    columns: dict[str, str] = {}
    for column in table.columns:
        if column.kind in columns:
            return "MISSING_DECLARATIONS"
        columns[column.kind] = column.name
    dimensions = {"occupation_group", "activity", "category"}
    if "period" in columns:
        dimensions.add("period")
    if set(columns) not in (dimensions | {"share"}, dimensions | {"whole"}):
        return "MISSING_DECLARATIONS"
    if "period" in columns:
        # Bind the sole source period to both metadata and specification before
        # reading weights or candidate observations. Missing metadata stays a gap.
        try:
            periods = {row[columns["period"]] for row in table.rows}
        except (KeyError, TypeError):
            return "MISSING_DECLARATIONS"
        if not periods or any(type(p) is not str or not p for p in periods):
            return "MISSING_DECLARATIONS"
        if periods != {table.period}:
            return "MISMATCHED_PERIOD"
    measure = "share" if "share" in columns else "whole"
    grouped: dict[tuple[str, str], dict[str, Fraction]] = {}
    try:
        for row in table.rows:
            if set(row) != set(columns.values()):
                return "MISSING_DECLARATIONS"
            key = (row[columns["occupation_group"]], row[columns["activity"]])
            category = row[columns["category"]]
            amounts = grouped.setdefault(key, {})
            raw = row[columns[measure]]
            if (
                category not in spec.categories
                or category in amounts
                or type(raw) is not str
                or (measure == "whole" and not raw.isdecimal())
            ):
                return "MISSING_DECLARATIONS"
            amount = Fraction(raw)
            if amount < 0 or (measure == "share" and amount > 1):
                return "MISSING_DECLARATIONS"
            amounts[category] = amount
        keys = tuple((c.occupation, c.activity) for c in spec.cells)
        if len(set(keys)) != len(keys) or set(keys) != set(grouped):
            return "UNCONFIRMED_MAPPING"
        cells = []
        for cell in spec.cells:
            amounts = grouped[cell.occupation, cell.activity]
            if set(amounts) != set(spec.categories):
                return "MISSING_DECLARATIONS"
            values = tuple(amounts[c] for c in spec.categories)
            if measure == "share" and sum(values) != 1:
                return "MISSING_DECLARATIONS"
            targets = shares(values)
            _check_share(cell.n, targets[0])
            cells.append(ShareCellSpec(cell.n, targets))
    except (KeyError, ValueError, TypeError, ArithmeticError):
        return "MISSING_DECLARATIONS"
    return ShareFamily(
        "EMPLOYMENT_GENDER",
        replace(spec.declaration, categories=spec.categories),
        tuple(cells),
    )


def prepare_fit(
    roster: tuple[CheckEntry, ...],
    shares: tuple[ShareFamily, ...] = (),
    *,
    movement: tuple[MovementDeclaration, ...] = (),
    hourly_shape_weather: HourlyShapeWeatherDeclaration | None = None,
    employment_gender: EmploymentGenderSpec | None = None,
    weather_snapshot_sha256: str = "",
    visitor_months: VisitorMonthDeclaration | None = None,
    health_presence: HealthPresenceDeclaration | None = None,
    visitor_municipal_shares: MunicipalShareDeclaration | None = None,
    pay_checks: tuple[PayCheckDeclaration, ...] | None = None,
    nationality_draw: NationalityDrawDeclaration | None = None,
    public_size_declaration: PublicSizeDeclaration | None = None,
    public_means: tuple[PublicMeanDeclaration, ...] = (),
    home_checks: tuple[HomeCheckDeclaration, ...] | None = None,
) -> FitPlan:
    """Bind every specification before candidate values are accessible."""
    if type(roster) is not tuple or roster != load_roster():
        raise CalibrationFitError("FIT_SPEC_MISSING")
    if (
        type(shares) is not tuple
        or any(type(f) is not ShareFamily for f in shares)
        or len({f.check_id for f in shares}) != len(shares)
    ):
        raise CalibrationFitError("FIT_SPEC_MISSING")
    for family in shares:
        if family.check_id not in DRAWN_FAMILIES:
            raise CalibrationFitError("FIT_SPEC_MISSING")
        if family.check_id == "EMPLOYMENT_GENDER":
            raise CalibrationFitError("PUBLIC_SEX_JOIN_FORBIDDEN")
        nationality_guard(family)
        if type(family.cells) is not tuple or not family.cells:
            raise CalibrationFitError("FIT_UNDEFINED")
        for cell in family.cells:
            _check_share(cell.n, cell.targets[0] if cell.targets else Fraction(-1))
            if (
                type(cell.targets) is not tuple
                or len(cell.targets) < FIT_PAIR
                or any(type(t) is not Fraction or not 0 <= t <= 1 for t in cell.targets)
                or sum(cell.targets) != 1
            ):
                raise CalibrationFitError("FIT_SPEC_MISSING")
    if employment_gender is not None:
        gender_family = employment_gender_family(employment_gender)
        if type(gender_family) is ShareFamily:
            shares = (*shares, gender_family)
    verify_controls()
    if type(movement) is not tuple or any(
        type(d) is not MovementDeclaration for d in movement
    ):
        raise CalibrationFitError("FIT_SPEC_MISSING")
    if (
        hourly_shape_weather is not None
        and type(hourly_shape_weather) is not HourlyShapeWeatherDeclaration
    ):
        raise CalibrationFitError("FIT_SPEC_MISSING")
    if (
        visitor_months is not None
        and type(visitor_months) is not VisitorMonthDeclaration
    ):
        raise CalibrationFitError("FIT_SPEC_MISSING")
    if (
        health_presence is not None
        and type(health_presence) is not HealthPresenceDeclaration
    ):
        raise CalibrationFitError("FIT_SPEC_MISSING")
    if (
        visitor_municipal_shares is not None
        and type(visitor_municipal_shares) is not MunicipalShareDeclaration
    ):
        raise CalibrationFitError("FIT_SPEC_MISSING")
    if pay_checks is not None:
        if (
            type(pay_checks) is not tuple
            or pay_checks != declare_pay_checks()
            or any(type(item) is not PayCheckDeclaration for item in pay_checks)
        ):
            raise CalibrationFitError("FIT_SPEC_MISSING")
    if home_checks is not None and (
        type(home_checks) is not tuple
        or any(type(item) is not HomeCheckDeclaration for item in home_checks)
        or home_checks != declare_home_checks()
    ):
        raise CalibrationFitError("FIT_SPEC_MISSING")
    if (
        nationality_draw is not None
        and type(nationality_draw) is not NationalityDrawDeclaration
    ):
        raise CalibrationFitError("FIT_SPEC_MISSING")
    if (
        public_size_declaration is not None
        and type(public_size_declaration) is not PublicSizeDeclaration
    ):
        raise CalibrationFitError("FIT_SPEC_MISSING")
    if type(public_means) is not tuple or any(
        type(item) is not PublicMeanDeclaration for item in public_means
    ):
        raise CalibrationFitError("FIT_SPEC_MISSING")
    return FitPlan(
        roster,
        shares,
        fit_family_size(shares),
        movement,
        hourly_shape_weather,
        employment_gender,
        weather_snapshot_sha256,
        visitor_months,
        health_presence,
        visitor_municipal_shares,
        pay_checks,
        nationality_draw,
        public_size_declaration,
        public_means,
        home_checks,
    )


def _cell_outcome(
    decl: ShareDeclaration, spec: ShareCellSpec, observed: tuple[int, ...], k: int
) -> str:
    if not spec.eligible:
        return "UNSUPPORTED_COVERAGE"
    if (
        type(observed) is not tuple
        or len(observed) != len(spec.targets)
        or any(type(v) is not int or v < 0 for v in observed)
        or sum(observed) != spec.n
    ):
        return "FIT_UNDEFINED"
    method = decl.mechanism
    if method == "deterministic_allocation":
        if len(spec.targets) != FIT_PAIR:
            return "MISSING_METHOD"
        expected = round(spec.n * spec.targets[0])
        return (
            PASS if observed == (expected, spec.n - expected) else "FIT_EXACT_MISMATCH"
        )
    if method in {"iid_equal_weight", "weighted_independent"} and spec.units:
        if sum(w for w, _ in spec.units) != spec.n or any(
            type(w) is not int
            or w < 1
            or len(ps) != len(spec.targets)
            or any(type(p) is not Fraction or not 0 <= p <= 1 for p in ps)
            or sum(ps) != 1
            for w, ps in spec.units
        ):
            return "MISSING_DECLARATIONS"
        if any(
            sum(w * ps[i] for w, ps in spec.units) != spec.n * t
            for i, t in enumerate(spec.targets)
        ):
            return "MISSING_METHOD"
        if method == "iid_equal_weight" and any(
            w != 1 or ps != spec.targets for w, ps in spec.units
        ):
            return "MISSING_METHOD"
    if method == "weighted_independent" and (
        not spec.units or not spec.weighted_computable
    ):
        return "MISSING_METHOD"
    if method == "without_replacement" and (
        type(spec.population) is not int
        or spec.population < spec.n
        or len(spec.marked) != len(spec.targets)
        or sum(spec.marked) != spec.population
        or any(
            type(m) is not int or m < 0 or Fraction(m, spec.population) != t
            for m, t in zip(spec.marked, spec.targets, strict=True)
        )
    ):
        return "MISSING_DECLARATIONS"
    indexes = range(1) if len(spec.targets) == FIT_PAIR else range(len(spec.targets))
    cutoff = tail_level(k)
    for i in indexes:
        if method == "iid_equal_weight":
            lo, hi = binomial_limits(spec.n, spec.targets[i], cutoff)
            passed = lo <= observed[i] <= hi
        elif method == "without_replacement":
            passed = pmf_tail_pass(
                hypergeometric_pmf(spec.population, spec.marked[i], spec.n),
                observed[i],
                cutoff,
            )
        else:
            passed = pmf_tail_pass(
                weighted_bernoulli_pmf(tuple((w, ps[i]) for w, ps in spec.units)),
                observed[i],
                cutoff,
            )
        if not passed:
            return OUT
    return PASS


def share_outcome(
    plan: FitPlan, check_id: str, observed: tuple[tuple[int, ...], ...]
) -> str:
    families = [f for f in plan.shares if f.check_id == check_id]
    if check_id == "EMPLOYMENT_GENDER":
        if plan.employment_gender is None:
            return "PUBLIC_SEX_JOIN_FORBIDDEN" if families else "NOT_DRAWN"
        bound = employment_gender_family(plan.employment_gender)
        if type(bound) is str:
            return bound
        if families != [bound]:
            return "PUBLIC_SEX_JOIN_FORBIDDEN"
    for family in families:
        try:
            nationality_guard(family)
        except CalibrationFitError as exc:
            return str(exc.args[0])
    if len(families) != 1:
        return "MISSING_DECLARATIONS"
    family = families[0]
    gap = declaration_gap(family.declaration)
    if gap is not None:
        return gap
    assert family.declaration is not None
    allowed = {
        "NATIONALITY": {
            "iid_equal_weight",
            "without_replacement",
            "deterministic_allocation",
        },
        "EMPLOYMENT_GENDER": {"iid_equal_weight", "deterministic_allocation"},
        "MOVEMENT_AGE": {
            "iid_equal_weight",
            "weighted_independent",
            "deterministic_allocation",
        },
        "MOVEMENT_GENDER": {
            "iid_equal_weight",
            "weighted_independent",
            "deterministic_allocation",
        },
        "JOINERS": {"iid_equal_weight", "deterministic_allocation"},
        "LEAVERS": {
            "iid_equal_weight",
            "weighted_independent",
            "deterministic_allocation",
        },
        "ACCOMMODATION": {
            "iid_equal_weight",
            "weighted_independent",
            "deterministic_allocation",
        },
        "STALENESS": {"iid_equal_weight", "deterministic_allocation"},
    }
    if family.declaration.mechanism not in allowed[check_id]:
        return "MISSING_METHOD"
    if len(observed) != len(family.cells):
        return "FIT_REQUIRED_CHECK_MISSING"
    outcomes = tuple(
        _cell_outcome(family.declaration, spec, values, plan.family_size)
        for spec, values in zip(family.cells, observed, strict=True)
    )
    return aggregate_outcomes(outcomes)


def _declared_mean_failures(
    declared: tuple[PublicMeanDeclaration, ...], inputs: FitInputs
) -> list[str]:
    """The failures and refusals of the declared means, when another is not.

    A match counts only when exactly one of these means has its source, its
    category, its population and its period.
    """
    if inputs.pay is None:
        return []
    held = tuple(
        item
        for item in inputs.pay.admissions
        if public_means_gap(tuple(d for d in declared if d.admission == item), (item,))
        is None
    )
    if not held:
        return []
    keys = Counter(
        (item.source_id, item.category, item.population, item.period) for item in held
    )
    codes = [pay_outcomes(replace(inputs.pay, admissions=held))["MEANS"]]
    codes += [
        matched_outcome(public, private, check_id, policy=policy)
        for public, private, check_id, policy in inputs.matches
        if check_id == "MEANS"
        and keys[public.source_id, public.group, public.population, public.period] == 1
    ]
    return [code for code in codes if code != PASS and code not in GAPS]


def aggregate_outcomes(outcomes: Sequence[str]) -> str:
    if not outcomes:
        return "FIT_UNDEFINED"
    # A refusal says that a value may not be judged at all, so a judgement that
    # failed never hides it. A missing stratum in turn never masks a failure.
    failed = (OUT, "FIT_EXACT_MISMATCH")
    for code in outcomes:
        if code in REFUSALS and code not in failed:
            return code
    for code in outcomes:
        if code in failed:
            return code
    for code in outcomes:
        if code in GAPS:
            return code
    return PASS if all(code == PASS for code in outcomes) else "FIT_INPUT"


def spread_check(values: Sequence[Fraction], series: Series, quantum: Fraction) -> str:
    if not values or not series:
        return "FIT_UNDEFINED"
    if (
        type(quantum) is not Fraction
        or quantum <= 0
        or any(type(v) is not Fraction or v <= 0 for v in values)
        or any(
            type(p) is not Fraction
            or type(q) is not Fraction
            or not 0 <= p <= 1
            or q <= 0
            for p, q in series
        )
        or any(p >= q or a > b for (p, a), (q, b) in pairwise(series))
    ):
        return "PAY_FIT_SPEC_MISSING"
    return (
        PASS
        if all(
            abs(hf7(values, p) - predicted_hf7(series, len(values), p))
            <= quantum / FIT_PAIR
            for p, _ in series
        )
        else OUT
    )


def shape_check(
    simulated: Sequence[Fraction],
    rows: Sequence[Sequence[Fraction]],
    tolerance: Fraction | None,
) -> str:
    if tolerance is None:
        return "MISSING_TOLERANCE"
    if len(rows) < FIT_MIN_SHAPE_ROWS:
        return "UNSUPPORTED_COVERAGE"
    if (
        not simulated
        or any(
            len(row) != len(simulated) or sum(row) != 1 or any(v < 0 for v in row)
            for row in rows
        )
        or sum(simulated) != 1
    ):
        return "FIT_UNDEFINED"
    anchor = mean_rows(rows)
    if tolerance != loo_median_gap(rows):
        return "FIT_SPEC_MISSING"
    flat = (Fraction(1, len(anchor)),) * len(anchor)
    if max_gap(flat, anchor) <= tolerance:
        return "UNSUPPORTED_COVERAGE"
    return PASS if max_gap(simulated, anchor) <= tolerance else OUT


def x1_check(presence: Sequence[Fraction], visits: Sequence[Fraction]) -> str:
    # Accepted default of decision 0062 open point 9: no minimum is active.
    return "MISSING_TOLERANCE"


def additional_correlations(target_sources: Sequence[str]) -> str:
    return "FIT_SPEC_MISSING" if target_sources else "MISSING_METHOD"


def unknown_housing_check(resolved: Fraction, unknown: Fraction) -> str:
    if not 0 <= resolved <= 1 or not 0 <= unknown <= 1:
        return "FIT_UNDEFINED"
    return PASS if resolved >= FIT_RESOLVED_MIN and unknown < FIT_UNKNOWN_LIMIT else OUT


def fixed_outcome(
    check_id: str,
    observed: tuple[Fraction, ...],
    target: tuple[Fraction, ...],
    denominator: int = 1,
) -> str:
    if (
        not observed
        or len(observed) != len(target)
        or any(type(v) is not Fraction for v in (*observed, *target))
    ):
        return "FIT_UNDEFINED"
    if check_id == "CENSUS":
        return "MISSING_DECLARATIONS"
    if check_id == "UNKNOWN_HOUSING":
        if target != (FIT_RESOLVED_MIN, FIT_UNKNOWN_LIMIT):
            return "FIT_SPEC_MISSING"
        return unknown_housing_check(observed[0], observed[1])
    if check_id in {"F6", "F9", "F10", "F14"} and any(value != 0 for value in target):
        return "FIT_SPEC_MISSING"
    if check_id in {
        "F1",
        "F2",
        "F3",
        "F4",
        "F5",
        "F6",
        "F9",
        "F10",
        "F14",
        "F16",
        "F20",
    }:
        return PASS if observed == target else "FIT_EXACT_MISMATCH"
    if check_id == "F12":
        if (
            len(observed) != FIT_OCCUPATION_GROUPS
            or len(target) != FIT_OCCUPATION_GROUPS
        ):
            return "FIT_EXACT_MISMATCH"
        order = sorted(range(len(target)), key=lambda i: target[i])
        return (
            PASS
            if all(
                target[a] < target[b] and observed[a] < observed[b]
                for a, b in pairwise(order)
            )
            else "FIT_EXACT_MISMATCH"
        )
    if check_id in {"F7", "F8"}:
        if any(not 0 <= value <= 1 for value in (*observed, *target)):
            return "FIT_UNDEFINED"
        if denominator < FIT_SIZE_FLOOR:
            return "UNSUPPORTED_COVERAGE"
        return (
            PASS
            if all(
                abs(a - b) <= FIT_ZONE_SHARE_BAND
                for a, b in zip(observed, target, strict=True)
            )
            else OUT
        )
    if check_id in {"F11", "F13", "H3", "MEANS"}:
        rel = {
            "F11": FIT_MEAN_BAND,
            "F13": FIT_RESTAURANT_BAND,
            "H3": FIT_H3_BAND,
            "MEANS": FIT_MEAN_BAND,
        }[check_id]
        if any(v <= 0 for v in target):
            return "FIT_UNDEFINED"
        return (
            PASS
            if all(abs(a / b - 1) <= rel for a, b in zip(observed, target, strict=True))
            else OUT
        )
    if check_id in {"H1", "H2"}:
        if (
            len(observed) < FIT_PAIR
            or len(set(observed)) < FIT_PAIR
            or len(set(target)) < FIT_PAIR
        ):
            return "FIT_UNDEFINED"
        threshold = FIT_H1_THRESHOLD if check_id == "H1" else FIT_H2_THRESHOLD
        return PASS if spearman_cmp(observed, target, threshold) >= 0 else OUT
    return "FIT_SPEC_MISSING"


def movement_outcome(
    declaration: MovementDeclaration,
    observed: tuple[tuple[str, Decimal | Fraction], ...],
) -> str:
    """Use the producer's exact pre-panel check, never reconstruct from people."""
    if type(declaration) is not MovementDeclaration:
        return "FIT_RECORD_JOIN_FORBIDDEN"
    if not observed:
        return "FIT_UNDEFINED"
    context = declaration.context
    if context.table != "movement" or context.dimensions:
        return "FIT_RECORD_JOIN_FORBIDDEN"
    if context.basis != "pre_panel" or context.denominator_unit != (
        "person_trips" if context.flow else "persons"
    ):
        return "MISSING_METHOD"
    if declaration.written_unit != (
        "expanded_person_trips" if context.flow else "expanded_persons"
    ):
        return "MISSING_METHOD"
    if not all(
        (
            declaration.numerator,
            declaration.denominator,
            declaration.target_population,
            declaration.unit_weights,
            declaration.independence,
            declaration.eligibility,
            declaration.omission,
            declaration.method,
            declaration.version,
            context.period,
        )
    ):
        return "MISSING_DECLARATIONS"
    if declaration.name == "inputs.international_visitors":
        if declaration.source is not None:
            source_gap = movement_source_gap(declaration.source)
            if source_gap is not None:
                return source_gap
        conversion = declaration.international_mechanism
        if conversion is not None:
            choice = conversion.source_choice
            if not choice or conversion.mechanism != declaration.mechanism:
                return "MISSING_DECLARATIONS"
            if (
                declaration.source is None
                or choice[0] != declaration.source.source_id
                or choice[-1] != declaration.source_period
            ):
                return "MISSING_DECLARATIONS"
        return "MISSING_METHOD"
    if declaration.name not in {
        "inputs.movement_age_split",
        "inputs.movement_gender_split",
        "inputs.movement_nationality_split",
    }:
        return "MISSING_METHOD"
    if declaration.rule not in {"A", "exact"}:
        return "MISSING_METHOD"
    if declaration.rule == "A" and (
        declaration.source is None
        or not declaration.source_period
        or declaration.source_period != context.period
        or not declaration.rounding
    ):
        return "MISSING_DECLARATIONS"
    if declaration.source is not None:
        source_gap = movement_source_gap(declaration.source)
        if source_gap is not None:
            return source_gap
    try:
        declaration.check_pre_panel(observed)
    except MobilityRefusal as exc:
        return str(exc.args[0]) if exc.args and exc.args[0] in REFUSALS else "FIT_INPUT"
    return PASS


def hourly_outcome(
    declaration: HourlyShapeWeatherDeclaration,
    cache_identity: str,
    *,
    weather_snapshot_sha256: str = "",
) -> str:
    if type(declaration) is not HourlyShapeWeatherDeclaration:
        return "MISSING_DECLARATIONS"
    if (
        declaration.name != "inputs.hourly_shape_weather"
        or declaration.source_id != "busy_besttime"
    ):
        return "FIT_SPEC_MISSING"
    if (
        declaration.comparison_treatment != "post_rules_weather_off"
        or declaration.public_cache_identity != cache_identity
    ):
        return "FIT_INPUT"
    if not all(
        (
            declaration.publisher,
            declaration.dataset,
            declaration.licence,
            declaration.retrieval_date,
            declaration.sha256,
            declaration.public_cache_identity,
            declaration.method,
            declaration.version,
            declaration.numerator,
            declaration.denominator,
            declaration.population,
        )
    ):
        return "MISSING_DECLARATIONS"
    if not declaration.eligibility or not any(
        eligible for _, _, eligible in declaration.eligibility
    ):
        return "UNSUPPORTED_COVERAGE"
    weather = declaration.weather_source
    if weather is not None:
        # The producer retains the dated hours. Compare its lineage with the
        # admitted snapshot pin bound before candidate access.
        if (
            type(weather) is not WeatherSource
            or not _source_complete(weather)
            or not weather_snapshot_sha256
        ):
            return "MISSING_DECLARATIONS"
        if weather.sha256 != weather_snapshot_sha256 or not SHA_HEX.fullmatch(
            weather.sha256
        ):
            return "FIT_INPUT"
    if declaration.production_tolerance_gap != "MISSING_TOLERANCE":
        return "FIT_SPEC_MISSING"
    return "MISSING_TOLERANCE"


def _source_complete(source: MovementSourceChain | WeatherSource) -> bool:
    return all(
        (
            source.publisher,
            source.dataset,
            source.licence,
            source.retrieval_date,
            source.basis,
            source.source_id,
            source.sha256,
        )
    )


def movement_source_gap(source: MovementSourceChain) -> str | None:
    """Verify the handoff's immutable lineage, without recomputing its declarations."""
    if type(source) is not MovementSourceChain or not _source_complete(source):
        return "MISSING_DECLARATIONS"
    if (
        type(source.payload) is not bytes
        or hashlib.sha256(source.payload).hexdigest() != source.sha256
    ):
        return "FIT_INPUT"
    return None


@dataclass(frozen=True, repr=False)
class FixedEvidence:
    check_id: str
    observed: tuple[Fraction, ...]
    target: tuple[Fraction, ...]
    denominator: int = 1
    compatibility: Compatibility = Compatibility()
    policy: SourcePolicy = SourcePolicy()
    declaration: CheckEntry | None = None


@dataclass(frozen=True, repr=False)
class FitInputs:
    fixed: tuple[FixedEvidence, ...] = ()
    shares: tuple[tuple[str, tuple[tuple[int, ...], ...]], ...] = ()
    movement: tuple[
        tuple[MovementDeclaration, tuple[tuple[str, Decimal | Fraction], ...]], ...
    ] = ()
    hourly_shape_weather: HourlyShapeWeatherDeclaration | None = None
    public_cache_identity: str = ""
    further: FurtherInputs | None = None
    pay: PayEvidence | None = None
    matches: tuple[tuple[Anchor, Anchor, str, SourcePolicy], ...] = ()
    residence_rank: RankEvidence | None = None
    public_size: SizeEvidence | None = None
    people: PeopleEvidence | None = None
    attached: AttachedEvidence | None = None
    visitor_months: VisitorMonthDeclaration | None = None
    health_presence: HealthPresenceDeclaration | None = None
    visitor_municipal_shares: MunicipalShareDeclaration | None = None
    pay_checks: tuple[PayCheckDeclaration, ...] | None = None
    nationality_draw: NationalityDrawDeclaration | None = None
    public_size_declaration: PublicSizeDeclaration | None = None
    public_means: tuple[PublicMeanDeclaration, ...] = ()
    home_checks: tuple[HomeCheckDeclaration, ...] | None = None


def evaluate_fit(
    plan: FitPlan,
    inputs: FitInputs,
    *,
    grant: SandboxGrant | None,
    needed_mounts: frozenset[str],
    needed_role: str,
) -> FitSummary:
    try:
        require_grant(grant, needed_mounts=needed_mounts, needed_role=needed_role)
        if type(plan) is not FitPlan or type(inputs) is not FitInputs:
            raise CalibrationFitError("FIT_INPUT")
        raw_shares = tuple(f for f in plan.shares if f.check_id != "EMPLOYMENT_GENDER")
        if plan.employment_gender is None and raw_shares != plan.shares:
            raise CalibrationFitError("PUBLIC_SEX_JOIN_FORBIDDEN")
        if plan != prepare_fit(
            plan.roster,
            raw_shares,
            movement=plan.movement,
            hourly_shape_weather=plan.hourly_shape_weather,
            employment_gender=plan.employment_gender,
            weather_snapshot_sha256=plan.weather_snapshot_sha256,
            visitor_months=plan.visitor_months,
            health_presence=plan.health_presence,
            visitor_municipal_shares=plan.visitor_municipal_shares,
            pay_checks=plan.pay_checks,
            nationality_draw=plan.nationality_draw,
            public_size_declaration=plan.public_size_declaration,
            public_means=plan.public_means,
            home_checks=plan.home_checks,
        ):
            raise CalibrationFitError("FIT_SPEC_MISSING")
        if tuple(d for d, _values in inputs.movement) != plan.movement:
            raise CalibrationFitError("FIT_REQUIRED_CHECK_MISSING")
        if inputs.hourly_shape_weather != plan.hourly_shape_weather:
            raise CalibrationFitError("FIT_SPEC_MISSING")
        if inputs.visitor_months != plan.visitor_months:
            raise CalibrationFitError("FIT_SPEC_MISSING")
        if inputs.pay_checks != plan.pay_checks:
            raise CalibrationFitError("FIT_SPEC_MISSING")
        if inputs.home_checks != plan.home_checks:
            raise CalibrationFitError("FIT_SPEC_MISSING")
        if inputs.health_presence != plan.health_presence:
            raise CalibrationFitError("FIT_SPEC_MISSING")
        if inputs.visitor_municipal_shares != plan.visitor_municipal_shares:
            raise CalibrationFitError("FIT_SPEC_MISSING")
        if inputs.nationality_draw != plan.nationality_draw:
            raise CalibrationFitError("FIT_SPEC_MISSING")
        if inputs.public_size_declaration != plan.public_size_declaration:
            raise CalibrationFitError("FIT_SPEC_MISSING")
        if inputs.public_means != plan.public_means:
            raise CalibrationFitError("FIT_SPEC_MISSING")
        draw_state = inputs.further.gender if inputs.further is not None else None
        gender_result = "NOT_DRAWN"
        if plan.employment_gender is not None:
            if draw_state != plan.employment_gender.state:
                raise CalibrationFitError("PUBLIC_SEX_JOIN_FORBIDDEN")
            bound_gender = employment_gender_family(plan.employment_gender)
            gender_result = (
                bound_gender if type(bound_gender) is str else "MISSING_INPUT"
            )
        elif draw_state is not None and draw_state.status != "not_drawn":
            # A drawn state alone supplies no lawful target binding.
            gender_result = "MISSING_DECLARATIONS"
        results: dict[str, list[str]] = {}
        ids = {e.check_id for e in plan.roster}
        for evidence in inputs.fixed:
            if evidence.check_id not in ids or evidence.check_id in results:
                raise CalibrationFitError("FIT_SPEC_MISSING")
            check_source_policy(evidence.policy)
            code = compatibility_gap(evidence.compatibility)
            entry = next(e for e in plan.roster if e.check_id == evidence.check_id)
            # A raw target is no substitute for the admitted public mean.
            if (
                evidence.declaration != entry
                or entry.check_id in WITHHELD
                or entry.check_id in PEOPLE_CHECKS
                or entry.check_id in ATTACHED_CHECKS
                or entry.check_id == "MEANS"
            ):
                code = entry.gap
            results[evidence.check_id] = [
                code
                or fixed_outcome(
                    evidence.check_id,
                    evidence.observed,
                    evidence.target,
                    evidence.denominator,
                )
            ]
        for check_id, values in inputs.shares:
            if check_id not in DRAWN_FAMILIES or check_id in results:
                raise CalibrationFitError("FIT_SPEC_MISSING")
            if check_id == "EMPLOYMENT_GENDER" and gender_result != "MISSING_INPUT":
                results[check_id] = [gender_result]
            else:
                code = share_outcome(plan, check_id, values)
                # Only the declared draw says what a nationality count can prove.
                if check_id == "NATIONALITY" and code in {PASS, OUT}:
                    code = nationality_draw_outcome(plan.nationality_draw)
                results[check_id] = [code]
        movement_names = {
            "inputs.movement_age_split": "MOVEMENT_AGE",
            "inputs.movement_gender_split": "MOVEMENT_GENDER",
            "inputs.movement_nationality_split": "MOVEMENT_NATIONALITY",
            "inputs.international_visitors": "INTERNATIONAL_VISITORS",
        }
        for decl, movement_values in inputs.movement:
            movement_id = movement_names.get(decl.name)
            if movement_id is None:
                raise CalibrationFitError("FIT_SPEC_MISSING")
            results.setdefault(movement_id, []).append(
                movement_outcome(decl, movement_values)
            )
        if inputs.pay is not None:
            for pay_id, pay_code in pay_outcomes(inputs.pay).items():
                if inputs.pay.spec is None and pay_code == "PAY_FIT_SPEC_MISSING":
                    pay_code = "MISSING_DECLARATIONS"
                results.setdefault(pay_id, []).append(pay_code)
        for public, private, match_id, policy in inputs.matches:
            if match_id not in ids:
                raise CalibrationFitError("FIT_SPEC_MISSING")
            results.setdefault(match_id, []).append(
                matched_outcome(public, private, match_id, policy=policy)
            )
        if inputs.residence_rank is not None:
            results.setdefault("F15", []).append(rank_outcome(inputs.residence_rank))
        if plan.nationality_draw is not None:
            # First, so that its gap is the one named; a refusal still stands.
            results.setdefault("NATIONALITY", []).insert(
                0, nationality_draw_outcome(plan.nationality_draw)
            )
        if inputs.public_size is not None:
            declared = plan.public_size_declaration
            if declared is None:
                results.setdefault("SIZE", []).append("MISSING_DECLARATIONS")
            else:
                size_evidence = inputs.public_size
                anchors = tuple(
                    a for a in size_evidence.selection.anchors if a.consumer == "size"
                )
                source_period = anchors[0].period if anchors else declared.period
                source_population = (
                    anchors[0].population if anchors else declared.population
                )
                gap = public_size_declaration_outcome(
                    declared,
                    source_classes=size_evidence.source_classes,
                    source_measure=size_evidence.measure,
                    source_population=source_population,
                    source_period=source_period,
                )
                results.setdefault("SIZE", []).append(
                    gap if gap is not None else size_outcome(size_evidence)
                )
        elif plan.public_size_declaration is not None:
            declared = plan.public_size_declaration
            gap = public_size_declaration_outcome(
                declared,
                source_classes=declared.source_classes,
                source_measure=declared.measure,
                source_population=declared.population,
                source_period=declared.period,
            )
            if gap is not None:
                results.setdefault("SIZE", []).append(gap)
        if "MEANS" in results:
            admitted = inputs.pay.admissions if inputs.pay is not None else ()
            gap = public_means_gap(plan.public_means, admitted)
            if gap is not None:
                results["MEANS"] = [
                    *(gap if code in JUDGED else code for code in results["MEANS"]),
                    *_declared_mean_failures(plan.public_means, inputs),
                    gap,
                ]
        if inputs.people is not None:
            for people_id, people_code in people_outcomes(inputs.people).items():
                if people_id in results:
                    raise CalibrationFitError("FIT_SPEC_MISSING")
                results[people_id] = [people_code]
        if inputs.attached is not None:
            for attached_id, attached_code in attached_outcomes(
                inputs.attached
            ).items():
                if attached_id in results:
                    raise CalibrationFitError("FIT_SPEC_MISSING")
                results[attached_id] = [attached_code]
        if inputs.hourly_shape_weather is not None:
            results["F21"] = [
                hourly_outcome(
                    inputs.hourly_shape_weather,
                    inputs.public_cache_identity,
                    weather_snapshot_sha256=plan.weather_snapshot_sha256,
                )
            ]
        if inputs.visitor_months is not None:
            results["F19"] = [
                visitor_month_outcome(
                    inputs.visitor_months, minimum_years=FIT_MIN_SHAPE_ROWS
                )
            ]
        if inputs.health_presence is not None:
            results["X1"] = [health_presence_outcome(inputs.health_presence)]
        if inputs.visitor_municipal_shares is not None:
            results["F20"] = [municipal_share_outcome(inputs.visitor_municipal_shares)]
        results.setdefault("EMPLOYMENT_GENDER", [gender_result])
        for held, names in (
            (plan.pay_checks, PAY_CHECK_IDS),
            (plan.home_checks, HOME_CHECK_IDS),
        ):
            for name in names if held is None else ():
                # A judgement needs its declaration; a refusal beside it stands.
                if codes := results.get(name):
                    results[name] = [
                        "MISSING_DECLARATIONS" if code in JUDGED else code
                        for code in codes
                    ]
        checks, gaps = [], []
        for entry in plan.roster:
            outcome = (
                aggregate_outcomes(results.get(entry.check_id, ()))
                if entry.check_id in results
                else entry.gap
            )
            if outcome in GAPS:
                gaps.append(FitGapRow(entry.check_id, outcome))
            elif outcome == PASS or outcome in {OUT, "FIT_EXACT_MISMATCH"}:
                checks.append(
                    FitCheckRow(entry.check_id, entry.tolerance_ref, outcome == PASS)
                )
            else:
                raise CalibrationFitError(outcome)
        return FitSummary(tuple(checks), tuple(gaps))
    except CalibrationFitError:
        raise
    except CalibrationError as exc:
        raise CalibrationFitError(exc.args[0] if exc.args else "FIT_INPUT") from None
    except (ValueError, TypeError, KeyError, AttributeError, ArithmeticError, OSError):
        raise CalibrationFitError("FIT_INPUT") from None


def require_fit_acceptance(summary: FitSummary) -> None:
    from eii_custodian.worldgen.calibration.fit_report import report_document

    report_document(summary)
    if any(not row.passed for row in summary.checks):
        raise CalibrationFitError("FIT_OUT_OF_TOLERANCE")
    if not summary.complete:
        raise CalibrationFitError("FIT_REQUIRED_CHECK_MISSING")


# Frozen from the joined input before implementation; never refresh to pass.
ROSTER_DIGEST = "8a20405eb6d885b92d0ce5f232b46b2b14a5803749dcdd66d89bdc188ee3df7b"
CONTROL_DIGESTS = MappingProxyType(
    {
        "core/src/eii_core/calc/exact.py": "59cbce165016f2aca9b0d7a9a1b294efd3679b64881751a45019e0b0909b10f9",
        "custodian/src/eii_custodian/privacy/rules.toml": "59949eea6416c9b03d95087413c26b5a616bd1cf2badee01fc0ac2ea40bbed80",
        "custodian/src/eii_custodian/privacy/rules_config.py": "54e0ed61fe006699a4ac5871721274137375e3e39a796cc11ecd831ebc3d268d",
        "custodian/src/eii_custodian/worldgen/employment/allocation.py": "5fd4de8fe860654d0fafc2831b159b12c1b31067e61e6435cf2a65478bfb4144",
        "custodian/src/eii_custodian/worldgen/employment/stock.py": "c9a150fb37ac075b61d63da6d626434e6a3012db27596454dd8f20f6a1614e59",
        "custodian/src/eii_custodian/worldgen/calibration/table.py": "2efb64a66a92a32d2bf8ff008b308cd35396e26ef87e49bdd6614c461f35b684",
        "custodian/src/eii_custodian/worldgen/wages/levels.py": "a8b6e0cc49f1fb64034017db87b3a45c0a36c65973e8e3e7469e0f347411b519",
        "custodian/src/eii_custodian/worldgen/wages/reference.py": "e58cda9f0262cc737f09f6f0c5628e1eb2e4e081814705464263de51014165b9",
        "custodian/src/eii_custodian/mobility/finalize.py": "d69dd0f3d74730d70e4009cebaf41301faf28ff0b10b8d14c2b35e1663d21a40",
        "custodian/src/eii_custodian/mobility/panel.py": "28431764294a61a92bbd57d6027a799c71df89fb9441397b4e56e097f8f69d88",
        "custodian/src/eii_custodian/mobility/visitors.py": "73d6849b2dd5ed0412b919333dea479b09b5d514ea1f60de1d2d05d02486fca5",
        "custodian/src/eii_custodian/mobility/declarations.py": "66f9361332df905a0c062add468d5c362bc1adb2de496b0fac3f8b2a165cd5e9",
        "custodian/src/eii_custodian/mobility/cache_admission.py": "6cf412a595d309a770e714a31073650c4f0f409ec9c5528dccb1e64e6aedf8b0",
    }
)


def _complete_chain(
    chain: SourceChain | None, source_id: str | None = None
) -> TypeGuard[SourceChain]:
    return (
        type(chain) is SourceChain
        and chain.complete()
        and SHA_HEX.fullmatch(chain.sha256) is not None
        and (source_id is None or chain.source_id == source_id)
    )


def matched_outcome(
    public: Anchor,
    private: Anchor,
    check_id: str,
    *,
    policy: SourcePolicy | None = None,
) -> str:
    """Admitted aggregate anchors only; Public stays the leading target.

    This does not select a source or invent a mapping. Unsupported readers and
    incompatible classes keep their existing selection gaps.
    """
    try:
        check_source_policy(policy if policy is not None else SourcePolicy())
        if type(public) is not Anchor or type(private) is not Anchor:
            return "FIT_INPUT"
        if public.origin != "public" or private.origin != "private_missing_detail":
            return "FIT_SOURCE_PRIORITY"
        if not _complete_chain(public.chain, public.source_id) or not _complete_chain(
            private.chain, private.source_id
        ):
            return "MISSING_DECLARATIONS"
        if public.population != private.population:
            return "MISMATCHED_POPULATION"
        if (
            public.period != private.period
            or public.chain.period != public.period
            or private.chain.period != private.period
        ):
            return "MISMATCHED_PERIOD"
        if public.class_label != private.class_label:
            return "INCOMPATIBLE_CLASS"
        if public.activity != private.activity or public.group != private.group:
            return "UNCONFIRMED_MAPPING"
        if public.measure != private.measure:
            return (
                "ANNUAL_AS_MONTHLY"
                if "annual" in {public.measure, private.measure}
                or "annual_compensation" in {public.measure, private.measure}
                else "MISSING_DECLARATIONS"
            )
        if check_id == "MEANS" and public.measure == "monthly_average_wage":
            return mean_check(Fraction(public.value), Fraction(private.value))
        # Share and size cross-checks require the producer's denominator/mapping,
        # not an inferred one from an amount or the number of private rows.
        return "MISSING_DECLARATIONS"
    except CalibrationFitError as exc:
        return str(exc.args[0])
    except (ValueError, TypeError, ArithmeticError):
        return "FIT_INPUT"


@dataclass(frozen=True, repr=False)
class PayEvidence:
    pay: PayResult
    stock: StockResult
    employers: tuple[Employer, ...]
    policy: CoveragePolicy | None
    further: FurtherInputs
    pay_format: PayFormat
    spec: FitSpec | None
    selection: Selection
    admissions: tuple[MeanAdmission, ...]
    declared: DeclaredFormat


def pay_outcomes(evidence: PayEvidence) -> dict[str, str]:
    """Remeasure final floor/rounding/median-repaired candidates, every group.

    PayResult's pending checks are intentionally left intact. No raw amount,
    residual, stratum label or input exception enters the returned projection.
    """
    try:
        spec = evidence.spec
        if spec is None or (
            spec.estimator != "hyndman_fan_type7"
            or spec.population != "covered_private"
            or spec.period != "2025-12"
            or spec.ratio_definition != "Qhat(p)/Qstar(p)"
            or spec.tolerance_ref != "fit.salary_spread.tolerance"
        ):
            return {"SPREAD": "PAY_FIT_SPEC_MISSING", "MEANS": "MISSING_DECLARATIONS"}
        expected_coverage = classify_coverage(
            evidence.stock.stock, evidence.employers, evidence.policy
        )
        membership = spread_memberships(evidence.stock.stock, evidence.employers)
        rows = evidence.pay.reference
        people = [r["person_id"] for r in rows]
        if (
            len(set(people)) != len(people)
            or set(people) != set(membership)
            or evidence.pay.coverage != expected_coverage
        ):
            return {"SPREAD": "FIT_EXACT_MISMATCH", "MEANS": "FIT_EXACT_MISMATCH"}
        pairs = {(r["person_id"], r["establishment_id"]) for r in evidence.stock.stock}
        if {(r["person_id"], r["establishment_id"]) for r in rows} != pairs or any(
            r["reference_month"] != "2025-12" for r in rows
        ):
            return {"SPREAD": "FIT_EXACT_MISMATCH", "MEANS": "FIT_EXACT_MISMATCH"}
        values = {
            r["person_id"]: {
                basis: Fraction(r["reference_" + basis + "_qar"])
                for basis in ("basic", "net")
            }
            for r in rows
        }
        manifest = yaml.safe_load(
            (
                repository_root() / "custodian/worldgen/calibration_manifest.yaml"
            ).read_bytes()
        )
        floor = manifest["wage.minimum"]
        if (
            floor["status"] != "ANCHORED"
            or floor["unit"] != "QAR/month"
            or type(floor["value"]) is not str
        ):
            return {"SPREAD": "FIT_INPUT", "MEANS": "FIT_INPUT"}
        minimum = Fraction(floor["value"])
        if minimum <= 0:
            return {"SPREAD": "FIT_INPUT", "MEANS": "FIT_INPUT"}
        if any(v["basic"] < minimum or v["net"] <= 0 for v in values.values()):
            return {"SPREAD": "FIT_EXACT_MISMATCH", "MEANS": "FIT_EXACT_MISMATCH"}
        original: dict[tuple[str, ...], list[str]] = {}
        target_people = [r["person_id"] for r in evidence.stock.targets]
        if len(set(target_people)) != len(target_people) or set(target_people) != set(
            values
        ):
            return {"SPREAD": "FIT_EXACT_MISMATCH", "MEANS": "FIT_EXACT_MISMATCH"}
        for row in evidence.stock.targets:
            key = tuple(
                row[k]
                for k in (
                    "occupation_group",
                    "activity",
                    "size_band",
                    "salary_target_qar",
                )
            )
            original.setdefault(key, []).append(row["person_id"])
        for key, members in original.items():
            final_nets = tuple(values[p]["net"] for p in members)
            if exact_median(final_nets, require_pinned=True) != Fraction(
                key[-1]
            ) or rounded_median(
                [
                    Decimal(rows_by_person["reference_net_qar"])
                    for rows_by_person in rows
                    if rows_by_person["person_id"] in members
                ],
                evidence.declared,
            ) != Decimal(key[-1]):
                return {"SPREAD": "FIT_EXACT_MISMATCH", "MEANS": "FIT_EXACT_MISMATCH"}
        groups = set(membership.values())
        series = spread_series(evidence.further.salary, evidence.pay_format, groups)
        outcomes = []
        for key in sorted(groups):
            spread_people = tuple(p for p, g in membership.items() if g == key)
            for basis in ("basic", "net"):
                targets = series[key, basis]
                if basis == "basic" and targets[0][1] < minimum:
                    outcomes.append(OUT)
                outcomes.append(
                    spread_check(
                        tuple(values[p][basis] for p in spread_people),
                        targets,
                        Fraction(evidence.pay_format.quantum),
                    )
                )
        mean_outcomes = []
        admissions = tuple(
            sorted(
                evidence.admissions, key=lambda a: (a.source_id, a.category, a.basis)
            )
        )
        if admissions:
            if any(
                not a.confirmed
                or a.period != "2025-12"
                or a.population != "covered_private"
                or a.basis not in {"basic", "net"}
                or a.dimension not in {"activity", "occupation"}
                for a in admissions
            ):
                mean_outcomes.append("MISSING_DECLARATIONS")
            else:
                measured = remeasure_means(values, admissions, membership)
                for admission, mean in zip(admissions, measured, strict=True):
                    anchors = [
                        a
                        for a in evidence.selection.anchors
                        if a.source_id == admission.source_id
                        and a.group == admission.category
                        and a.consumer == "pay"
                    ]
                    if len(anchors) != 1 or anchors[0].origin != "public":
                        mean_outcomes.append("FIT_SOURCE_PRIORITY")
                        continue
                    anchor = anchors[0]
                    if (
                        anchor.period != admission.period
                        or anchor.population != admission.population
                        or not _complete_chain(anchor.chain, anchor.source_id)
                        or anchor.chain.period != anchor.period
                    ):
                        mean_outcomes.append("MISSING_DECLARATIONS")
                        continue
                    mean_outcomes.append(
                        mean_check(
                            Fraction(anchor.value),
                            mean,
                            "monthly"
                            if anchor.measure == "monthly_average_wage"
                            else "annual",
                            "monthly",
                        )
                    )
        return {
            "SPREAD": aggregate_outcomes(outcomes),
            "MEANS": aggregate_outcomes(mean_outcomes)
            if mean_outcomes
            else "MISSING_DECLARATIONS",
        }
    except WorldRefusal:
        return {"SPREAD": "FIT_INPUT", "MEANS": "FIT_INPUT"}
    except (
        ValueError,
        TypeError,
        KeyError,
        AttributeError,
        ArithmeticError,
        OSError,
        yaml.YAMLError,
    ):
        return {"SPREAD": "FIT_INPUT", "MEANS": "FIT_INPUT"}


@dataclass(frozen=True, repr=False)
class HousingRows:
    """Census rows, their source chain and the homes parameters. No target."""

    rows: tuple[Mapping[str, object], ...]
    source: SourceChain | None
    parameters: HomesParameters


@dataclass(frozen=True, repr=False)
class PeopleEvidence:
    """The people table of the world and the published rows that judge it."""

    table: PeopleTable
    population_rows: tuple[Mapping[str, object], ...]
    zone_rows: tuple[Mapping[str, object], ...]
    source: SourceChain | None
    declarations: tuple[CheckEntry, ...]
    compatibility: Compatibility = Compatibility()
    housing: HousingRows | None = None


def people_outcomes(evidence: PeopleEvidence) -> dict[str, str]:
    """F1, F2 and F3 from the rows. F3 proves the arithmetic and is no independent check of the split."""
    if type(evidence) is not PeopleEvidence:
        raise CalibrationFitError("FIT_INPUT")
    housing = evidence.housing
    if housing is not None and type(housing) is not HousingRows:
        raise CalibrationFitError("FIT_INPUT")
    gap = compatibility_gap(evidence.compatibility)
    if not _complete_chain(evidence.source, PEOPLE_SOURCE):
        gap = "MISSING_DECLARATIONS"
    elif evidence.source.period != LEVEL_YEAR:
        gap = "MISMATCHED_PERIOD"
    if gap is not None:
        outcomes = dict.fromkeys(("F1", "F2"), gap)
        if housing is not None:
            outcomes["F3"] = "UNCONFIRMED_MAPPING" if "F3" in WITHHELD else gap
        return outcomes
    rows = evidence.population_rows
    if (
        type(evidence.table) is not PeopleTable
        or type(rows) is not tuple
        or any(row["source_id"] != PEOPLE_SOURCE for row in rows)
    ):
        raise CalibrationFitError("FIT_INPUT")
    residents, employed, zones = level_targets(rows, evidence.zone_rows)
    living, working = dict.fromkeys(residents, 0), dict.fromkeys(employed, 0)
    housed = {(place, kind): 0 for place in residents for kind in KINDS}
    for cell in _residents(evidence.table, set(zones)):
        place = zones[cell.zone]
        living[place] += cell.people
        housed[place, cell.housing] += cell.people
        if cell.activity == "employed":
            working[place] += cell.people
    entries = {e.check_id: e for e in load_roster()}
    outcomes = {}
    for check_id, seen, target in (
        ("F1", living, residents),
        ("F2", working, employed),
    ):
        outcomes[check_id] = (
            fixed_outcome(
                check_id,
                tuple(Fraction(seen[place]) for place in target),
                tuple(Fraction(value) for value in target.values()),
            )
            if entries[check_id] in evidence.declarations
            else entries[check_id].gap
        )
    if housing is not None:
        outcomes["F3"] = _housing_outcome(evidence, housing, housed, entries)
    return outcomes


def _housing_outcome(
    evidence: PeopleEvidence,
    housing: HousingRows,
    housed: dict[tuple[str, str], int],
    entries: dict[str, CheckEntry],
) -> str:
    """Work the F3 target out from the census rows, the drift and the 2025 residents."""
    rows = housing.rows
    if (
        type(rows) is not tuple
        or type(housing.parameters) is not HomesParameters
        or any(row["source_id"] != CENSUS_SOURCE for row in rows)
    ):
        raise CalibrationFitError("FIT_INPUT")
    if "F3" in WITHHELD:
        return "UNCONFIRMED_MAPPING"
    if not _complete_chain(housing.source, CENSUS_SOURCE):
        return "MISSING_DECLARATIONS"
    if housing.source.period != SHARE_YEAR:
        return "MISMATCHED_PERIOD"
    part = municipal_part(
        evidence.population_rows,
        rows,
        housing.parameters.housing_split_drift,
    )
    if entries["F3"] not in evidence.declarations:
        return entries["F3"].gap
    places = tuple(part.capacities)
    return fixed_outcome(
        "F3",
        tuple(Fraction(housed[place, kind]) for place in places for kind in KINDS),
        tuple(
            Fraction(part.capacities[place][kind]) for place in places for kind in KINDS
        ),
    )


@dataclass(frozen=True, repr=False)
class AttachedEvidence:
    """The first table, the December stock, the register and the December pay.

    This check proves that the build holds the table; it is no independent
    evidence that the world is like the country.
    """

    companies: bytes
    workforce: bytes
    declared: bytes
    stock: StockResult
    registers: RegisterInputs
    pay: PayResult | None
    declarations: tuple[CheckEntry, ...]
    input_record: UnsignedInputRecord
    compatibility: Compatibility = Compatibility()


def attached_outcomes(evidence: AttachedEvidence) -> dict[str, str]:
    """F16 from the first table and the December attached records."""
    if type(evidence) is not AttachedEvidence:
        raise CalibrationFitError("FIT_INPUT")
    if (
        type(evidence.input_record) is not UnsignedInputRecord
        or type(evidence.companies) is not bytes
        or type(evidence.workforce) is not bytes
        or type(evidence.declared) is not bytes
        or type(evidence.stock) is not StockResult
        or type(evidence.registers) is not RegisterInputs
        or (evidence.pay is not None and type(evidence.pay) is not PayResult)
        or type(evidence.declarations) is not tuple
        or any(type(entry) is not CheckEntry for entry in evidence.declarations)
    ):
        raise CalibrationFitError("FIT_INPUT")
    gap = compatibility_gap(evidence.compatibility)
    if gap is not None:
        return {"F16": gap}
    entries = {entry.check_id: entry for entry in load_roster()}
    if entries["F16"] not in evidence.declarations:
        return {"F16": entries["F16"].gap}
    _require_same_run(evidence)
    if evidence.stock.sidecar.get("month") != STOCK_PERIOD:
        return {"F16": "MISMATCHED_PERIOD"}
    if evidence.pay is None:
        return {"F16": "MISSING_INPUT"}
    if any(
        row.get("reference_month") != STOCK_PERIOD for row in evidence.pay.reference
    ):
        return {"F16": "MISMATCHED_PERIOD"}
    return {"F16": _attached_compare(evidence)}


def _digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _require_same_run(evidence: AttachedEvidence) -> None:
    record = evidence.input_record
    try:
        body = to_bytes(record)
        if type(body) is not bytes:
            raise CalibrationFitError("FIT_INPUT")
        document = json_object(body, "RECORD_SHAPE")
        if (
            document.get("build_identity_sha256") != record.build_identity_sha256
            or _identity(document) != record.build_identity_sha256
        ):
            raise CalibrationFitError("FIT_INPUT")
    except (ValueError, AttributeError):
        raise CalibrationFitError("FIT_INPUT") from None
    sidecar = evidence.stock.sidecar
    if sidecar.get("input_record") != {
        "build_identity_sha256": record.build_identity_sha256
    }:
        raise CalibrationFitError("FIT_INPUT")
    hashes = sidecar.get("input_hashes")
    tables = sidecar.get("tables")
    if not isinstance(hashes, Mapping) or not isinstance(tables, Mapping):
        raise CalibrationFitError("FIT_INPUT")
    handed = {
        "companies": evidence.companies,
        "workforce": evidence.workforce,
        "declaration": evidence.declared,
    }
    try:
        for role, data in handed.items():
            if _digest(data) != calibration_digest(record, role):
                raise CalibrationFitError("FIT_INPUT")
    except WorldRefusal:
        raise CalibrationFitError("FIT_INPUT") from None
    if any(
        name in hashes for name in ("companies.csv", "workforce.csv", "declared_format")
    ):
        raise CalibrationFitError("FIT_INPUT")
    if hashes.get("size_mapping") != _digest(
        (repository_root() / SIZE_BANDS_FILE).read_bytes()
    ):
        raise CalibrationFitError("FIT_INPUT")
    _require_register_hashes(evidence.registers, hashes)
    if evidence.pay is None:
        return
    pay_hashes = evidence.pay.metadata.get("input_hashes")
    if not isinstance(pay_hashes, Mapping):
        raise CalibrationFitError("FIT_INPUT")
    if pay_hashes.get("stock") != tables.get(STOCK_TABLE) or pay_hashes.get(
        "targets"
    ) != tables.get(TARGET_TABLE):
        raise CalibrationFitError("FIT_INPUT")
    if tables.get(STOCK_TABLE) is None or tables.get(TARGET_TABLE) is None:
        raise CalibrationFitError("FIT_INPUT")


def _require_register_hashes(
    registers: RegisterInputs, hashes: Mapping[str, object]
) -> None:
    required = {"pin", "pub_register_company", "activity_map", "frame", "manifest"}
    if not required.issubset(registers.hashes):
        raise CalibrationFitError("FIT_INPUT")
    if registers.frame_hash != registers.hashes["frame"]:
        raise CalibrationFitError("FIT_INPUT")
    # sidecar input_hashes merges register digests first and settings after.
    # Both have a key manifest, and the settings win, so registers.hashes
    # ["manifest"] is not in the sidecar.
    for name, digest in registers.hashes.items():
        if name == "manifest":
            continue
        if name not in hashes or hashes[name] != digest:
            raise CalibrationFitError("FIT_INPUT")


def _attached_compare(evidence: AttachedEvidence) -> str:
    try:
        table = load_table(
            evidence.companies,
            evidence.workforce,
            evidence.declared,
            load_isic(repository_root() / ISIC_FILE),
        )
        bands = _bands(repository_root() / SIZE_BANDS_FILE)
    except (CalibrationError, WorldRefusal, OSError):
        raise CalibrationFitError("FIT_INPUT") from None
    rows = _attached_rows(table)
    companies = _attached_companies(evidence.registers)
    if not _attached_ids_match(evidence):
        return "FIT_EXACT_MISMATCH"
    grouped = _attached_group_values(evidence, rows, companies, bands)
    if grouped is None:
        return "FIT_EXACT_MISMATCH"
    return _attached_totals(table, rows, grouped)


def _attached_ids_match(evidence: AttachedEvidence) -> bool:
    pay = evidence.pay
    assert pay is not None
    stock_ids = [row["person_id"] for row in evidence.stock.stock]
    claim_ids = [row["person_id"] for row in evidence.stock.targets]
    pay_ids = [row["person_id"] for row in pay.reference]
    if (
        len(stock_ids) != len(set(stock_ids))
        or len(claim_ids) != len(set(claim_ids))
        or len(pay_ids) != len(set(pay_ids))
        or set(stock_ids) != set(claim_ids)
        or set(stock_ids) != set(pay_ids)
    ):
        return False
    return True


def _attached_companies(registers: RegisterInputs) -> dict[str, RegisterCompany]:
    seen = set()
    companies = {}
    for row in registers.rows:
        identity = (row.source, row.key)
        if identity in seen:
            raise CalibrationFitError("FIT_INPUT")
        seen.add(identity)
        if row.source == "biz_register":
            companies[row.key] = row
    return companies


_AttachedKey = tuple[str, str, str, Decimal]


def _attached_rows(table: CalibrationTable) -> dict[_AttachedKey, WorkforceCell]:
    rows = {}
    for cell in table.workforce:
        key = (
            cell.occupation_group,
            cell.activity,
            cell.size_band,
            cell.salary_level_qar,
        )
        if key in rows:
            raise CalibrationFitError("FIT_INPUT")
        rows[key] = cell
    return rows


def _attached_claim_holds(
    person: Mapping[str, str],
    key: _AttachedKey,
    section: str,
    band: str,
    named: set[tuple[str, str, str]],
) -> bool:
    occupation, activity, claimed_band, _level = key
    return (
        occupation == person["occupation_group"]
        and claimed_band in {band, "*"}
        and (
            activity == section
            or (activity == "*" and (occupation, section, band) not in named)
        )
    )


def _attached_group_values(
    evidence: AttachedEvidence,
    rows: dict[_AttachedKey, WorkforceCell],
    companies: dict[str, RegisterCompany],
    bands: tuple[tuple[str, int, int | None, str], ...],
) -> dict[_AttachedKey, list[Decimal]] | None:
    pay = evidence.pay
    assert pay is not None
    heads: dict[str, int] = {}
    for row in evidence.stock.stock:
        heads[row["registration_number"]] = heads.get(row["registration_number"], 0) + 1
    claims = {row["person_id"]: row for row in evidence.stock.targets}
    nets = {
        row["person_id"]: Decimal(row["reference_net_qar"]) for row in pay.reference
    }
    named = {
        (cell.occupation_group, cell.activity, cell.size_band)
        for cell in rows.values()
        if cell.activity != "*"
    }
    grouped: dict[_AttachedKey, list[Decimal]] = {key: [] for key in rows}
    sections = load_isic(repository_root() / ISIC_FILE).sections
    for person in evidence.stock.stock:
        company = companies.get(person["registration_number"])
        if (
            company is None
            or company.section is None
            or company.section not in sections
        ):
            return None
        try:
            band = _band(heads[person["registration_number"]], bands)
        except WorldRefusal:
            raise CalibrationFitError("FIT_INPUT") from None
        claim = claims[person["person_id"]]
        key = (
            claim["occupation_group"],
            claim["activity"],
            claim["size_band"],
            Decimal(claim["salary_target_qar"]),
        )
        if key not in rows:
            return None
        if not _attached_claim_holds(person, key, company.section, band, named):
            return None
        grouped[key].append(nets[person["person_id"]])
    return grouped


def _attached_totals(
    table: CalibrationTable,
    rows: dict[_AttachedKey, WorkforceCell],
    grouped: dict[_AttachedKey, list[Decimal]],
) -> str:
    observed: list[Fraction] = []
    target: list[Fraction] = []
    for key, cell in rows.items():
        values = grouped[key]
        observed.append(Fraction(len(values)))
        target.append(Fraction(cell.employees))
        if not values:
            observed.append(Fraction(0))
            target.append(Fraction(cell.salary_level_qar))
            continue
        observed.append(Fraction(rounded_median(values, table.declared_format)))
        target.append(Fraction(cell.salary_level_qar))
    return fixed_outcome("F16", tuple(observed), tuple(target))


@dataclass(frozen=True, repr=False)
class RankEvidence:
    wages: tuple[Fraction, ...]
    prices: tuple[Fraction, ...]
    target: Fraction
    declaration: CheckEntry | None
    published_district_medians: bool
    compatibility: Compatibility = Compatibility()
    source: SourceChain | None = None


def rank_outcome(evidence: RankEvidence) -> str:
    entry = next(e for e in load_roster() if e.check_id == "F15")
    if evidence.declaration != entry:
        return "MISSING_DECLARATIONS"
    if not _complete_chain(evidence.source):
        return "MISSING_DECLARATIONS"
    gap = compatibility_gap(evidence.compatibility)
    if gap is not None:
        return gap
    if evidence.published_district_medians is not True:
        return "UNSUPPORTED_COVERAGE"
    return f15_check(evidence.wages, evidence.prices, evidence.target)


@dataclass(frozen=True, repr=False)
class SizeEvidence:
    selection: Selection
    world: tuple[tuple[str, Fraction], ...]
    source_classes: tuple[str, ...]
    measure: str
    declaration: CheckEntry | None
    compatibility: Compatibility = Compatibility()
    policy: SourcePolicy = SourcePolicy()


def size_outcome(evidence: SizeEvidence) -> str:
    entry = next(e for e in load_roster() if e.check_id == "SIZE")
    if evidence.declaration != entry:
        return "MISSING_DECLARATIONS"
    check_source_policy(evidence.policy)
    gap = compatibility_gap(evidence.compatibility)
    if gap is not None:
        return gap
    if (
        len(evidence.source_classes) != FIT_PUBLIC_CLASS_COUNT
        or len(set(evidence.source_classes)) != FIT_PUBLIC_CLASS_COUNT
    ):
        return "FIT_PUBLIC_SIZE_REBANDING"
    anchors = tuple(a for a in evidence.selection.anchors if a.consumer == "size")
    if not anchors or any(
        a.origin != "public" or not _complete_chain(a.chain, "sec_hr_size")
        for a in anchors
    ):
        return "MISSING_DECLARATIONS"
    if any(a.source_id != "sec_hr_size" for a in anchors):
        return "MISSING_METHOD"
    if any(a.chain is not None and a.chain.period != a.period for a in anchors):
        return "MISMATCHED_PERIOD"
    if any(a.measure != evidence.measure for a in anchors) or evidence.measure not in {
        "employees",
        "establishments",
    }:
        return "MISSING_DECLARATIONS"
    # One declared source activity cell at a time; never aggregate activities,
    # source periods, measures or source populations to manufacture coverage.
    if len({(a.source_id, a.period, a.population, a.activity) for a in anchors}) != 1:
        return "MISSING_DECLARATIONS"
    public = {a.class_label: Fraction(a.value) for a in anchors}
    world = dict(evidence.world)
    if (
        len(public) != len(anchors)
        or len(world) != len(evidence.world)
        or set(public) != set(evidence.source_classes)
        or set(world) != set(public)
    ):
        return "FIT_PUBLIC_SIZE_REBANDING"
    require_fractions(tuple(world.values()))
    public_units = sum(public.values(), Fraction())
    world_units = sum(world.values(), Fraction())
    if public_units.denominator != 1 or world_units.denominator != 1:
        return "FIT_UNDEFINED"
    return size_check(
        tuple(public[name] for name in evidence.source_classes),
        tuple(world[name] for name in evidence.source_classes),
        int(public_units),
        int(world_units),
    )
