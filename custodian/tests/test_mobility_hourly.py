"""Pooled hourly shape, typical weather, hourly gap and cache identity."""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests.hourly_fixtures import (
    busyness_rows,
    cache_bytes,
    history_rule,
    links,
    shares,
    weather_constants,
    weather_payload,
)

from eii_custodian.mobility.hourly import (
    hourly_gap,
    pool_hourly_shape,
    pooled_shape_weights,
    public_cache_identity,
    typical_weather_profiles,
    weather_factors,
)
from eii_custodian.mobility.inputs import read_weather_constants
from eii_custodian.mobility.models import (
    CacheEntry,
    CalibrationFit,
    MobilityRefusal,
    ShapeWeight,
)
from eii_custodian.mobility.visitors import (
    calibration_report,
    load_scorecard,
    require_tolerance,
    scorecard_row,
)

MANIFEST = (
    Path(__file__).parents[2] / "custodian" / "worldgen" / "calibration_manifest.yaml"
)


def _day(pooled, category, day_type):
    row = pooled.day(category, day_type)
    assert row is not None
    return row


def test_pool_hourly_shape_reproduces_mth92_fixture() -> None:
    """The MTH-92 fixture: indices 10/15/25 give shares 0.2/0.3/0.5."""
    rows = busyness_rows("venue-mth-a", (10, 15, 25), day="wednesday") + busyness_rows(
        "venue-mth-b", (20, 30, 50), day="wednesday"
    )
    pooled = pool_hourly_shape(
        rows,
        links(("venue-mth-a", "retail"), ("venue-mth-b", "retail")),
        2,
        hours=3,
    )
    day = _day(pooled, "retail", "weekday")
    assert day.shares == (Fraction(1, 5), Fraction(3, 10), Fraction(1, 2))
    assert day.pooled and day.kept_venues == 2


def test_syn86_unequal_shape_and_level_is_not_a_raw_average() -> None:
    """Per-venue normalization, not raw indices with a final normalization.

    The two venues differ in shape and in level. A raw average of their
    indices, normalized once at the end, is a different share vector.
    """
    rows = busyness_rows("venue-syn-unequal-a", (10, 0, 0, 0)) + busyness_rows(
        "venue-syn-unequal-b", (1, 1, 1, 1)
    )
    pooled = pool_hourly_shape(
        rows,
        links(
            ("venue-syn-unequal-a", "mall"),
            ("venue-syn-unequal-b", "mall"),
        ),
        2,
        hours=4,
    )
    day = _day(pooled, "mall", "weekday")
    assert day.shares == (
        Fraction(5, 8),
        Fraction(1, 8),
        Fraction(1, 8),
        Fraction(1, 8),
    )


def test_generator_weights_reproduce_syn86_fixture() -> None:
    """SYN-86: quotients 0.4/0.8/1.2/1.6 are the mean-one generator weights."""
    rows = busyness_rows("venue-syn-a", (10, 20, 30, 40)) + busyness_rows(
        "venue-syn-b", (20, 40, 60, 80)
    )
    pooled = pool_hourly_shape(
        rows, links(("venue-syn-a", "mall"), ("venue-syn-b", "mall")), 2, hours=4
    )
    day = _day(pooled, "mall", "weekday")
    assert day.weights == (
        Fraction(2, 5),
        Fraction(4, 5),
        Fraction(6, 5),
        Fraction(8, 5),
    )
    assert day.shares == (
        Fraction(1, 10),
        Fraction(1, 5),
        Fraction(3, 10),
        Fraction(2, 5),
    )
    assert sum(day.weights) == 4


def test_pooling_is_venue_first_then_day_type() -> None:
    """A venue with two kept weekday days and a one-day venue pool equally."""
    a = busyness_rows("venue-multi-a", (1, 1, 2), day="monday") + busyness_rows(
        "venue-multi-a", (1, 1, 2), day="thursday"
    )
    b = busyness_rows("venue-multi-b", (1, 3, 0), day="monday")
    pooled = pool_hourly_shape(
        a + b, links(("venue-multi-a", "cafe"), ("venue-multi-b", "cafe")), 2, hours=3
    )
    day = _day(pooled, "cafe", "weekday")
    venue_a = (Fraction(1, 4), Fraction(1, 4), Fraction(1, 2))
    venue_b = (Fraction(1, 4), Fraction(3, 4), Fraction(0))
    assert day.shares == tuple(
        (x + y) / 2 for x, y in zip(venue_a, venue_b, strict=True)
    )


def test_incomplete_and_zero_sum_venue_days_are_excluded() -> None:
    """Incomplete and zero-sum venue-days drop out, never filled in."""
    kept = busyness_rows("venue-kept", (1, 1, 2), day="monday") + busyness_rows(
        "venue-kept-b", (2, 2, 4), day="monday"
    )
    short = busyness_rows("venue-short", (1, 1), day="monday")
    zero = busyness_rows("venue-zero", (0, 0, 0), day="monday")
    pooled = pool_hourly_shape(
        kept + short + zero,
        links(
            ("venue-kept", "retail"),
            ("venue-kept-b", "retail"),
            ("venue-short", "retail"),
            ("venue-zero", "retail"),
        ),
        2,
        hours=3,
    )
    day = _day(pooled, "retail", "weekday")
    assert day.kept_venues == 2
    assert day.shares == (Fraction(1, 4), Fraction(1, 4), Fraction(1, 2))


def test_day_types_pool_weekday_friday_and_saturday_separately() -> None:
    """Each base day type gets its own pooled shape."""
    rows = (
        busyness_rows("venue-d", (2, 2, 4), day="monday")
        + busyness_rows("venue-d", (1, 2, 1), day="friday")
        + busyness_rows("venue-d", (0, 4, 0), day="saturday")
        + busyness_rows("venue-e", (2, 2, 4), day="sunday")
        + busyness_rows("venue-e", (1, 2, 1), day="friday")
        + busyness_rows("venue-e", (0, 4, 0), day="saturday")
    )
    pooled = pool_hourly_shape(
        rows, links(("venue-d", "mosque"), ("venue-e", "mosque")), 2, hours=3
    )
    assert _day(pooled, "mosque", "weekday").shares == (
        Fraction(1, 4),
        Fraction(1, 4),
        Fraction(1, 2),
    )
    assert _day(pooled, "mosque", "friday").shares == (
        Fraction(1, 4),
        Fraction(1, 2),
        Fraction(1, 4),
    )
    assert _day(pooled, "mosque", "saturday").shares == (
        Fraction(0),
        Fraction(1),
        Fraction(0),
    )


def test_below_minimum_uses_the_flat_fallback() -> None:
    """A group under the minimum keeps weight one in every hour, unanchored."""
    rows = busyness_rows("venue-one", (1, 2, 1), day="monday")
    pooled = pool_hourly_shape(rows, links(("venue-one", "park")), 3, hours=3)
    day = _day(pooled, "park", "weekday")
    assert not day.pooled
    assert day.weights == (Fraction(1), Fraction(1), Fraction(1))
    assert day.shares == tuple(Fraction(1, 3) for _ in range(3))


def test_the_minimum_counts_kept_venues_not_linked_venues() -> None:
    """Only venues with at least one kept day of the type count."""
    good = busyness_rows("venue-g1", (1, 1, 2)) + busyness_rows("venue-g2", (1, 1, 2))
    dropped = busyness_rows("venue-bad", (0, 0, 0))
    pooled = pool_hourly_shape(
        good + dropped,
        links(
            ("venue-g1", "retail"),
            ("venue-g2", "retail"),
            ("venue-bad", "retail"),
        ),
        2,
        hours=3,
    )
    assert _day(pooled, "retail", "weekday").pooled
    assert _day(pooled, "retail", "weekday").kept_venues == 2


def test_missing_minimum_and_links_refuse() -> None:
    """No minimum or an unlinked venue refuses."""
    rows = busyness_rows("venue-x", (1, 1, 2))
    with pytest.raises(MobilityRefusal) as minimum:
        pool_hourly_shape(rows, links(("venue-x", "retail")), None, hours=3)
    assert minimum.value.reason == "missing_calibration"
    with pytest.raises(MobilityRefusal) as link:
        pool_hourly_shape(rows, links(), 2, hours=3)
    assert link.value.reason == "unmapped_category"


def test_pooled_weights_and_flat_attraction_agree_on_the_daily_total() -> None:
    """Equal level: a pooled and a flat group give the same daily attraction."""
    rows = busyness_rows("venue-p", (1, 3)) + busyness_rows("venue-q", (2, 6))
    pooled = pool_hourly_shape(
        rows,
        links(("venue-p", "retail"), ("venue-q", "retail")),
        2,
        hours=2,
        entry=cache_bytes("busyness.bin", b"invented-retail-rows"),
    )
    level = Fraction(6)
    pooled_total = level * sum(_day(pooled, "retail", "weekday").weights)
    flat_total = level * Fraction(2)
    assert pooled_total == flat_total
    assert pooled_shape_weights(pooled)


def test_shape_weights_carry_the_generator_form() -> None:
    """shape_weights emits ShapeWeight rows with Decimal mean-one weights."""
    rows = busyness_rows("venue-s", (1, 3)) + busyness_rows("venue-t", (1, 3))
    pooled = pool_hourly_shape(
        rows,
        links(("venue-s", "cafe"), ("venue-t", "cafe")),
        2,
        hours=2,
        entry=cache_bytes("busyness.bin", b"invented-cafe-rows"),
    )
    weights = pooled_shape_weights(pooled)
    assert all(isinstance(row, ShapeWeight) for row in weights)
    cafe = [
        row for row in weights if row.category == "cafe" and row.day_type == "weekday"
    ]
    assert len(cafe) == 2
    assert [row.weight for row in cafe] == [Decimal("0.5"), Decimal("1.5")]


def test_typical_weather_means_by_season_and_hour() -> None:
    """Seasonal means use local hours shifted by the payload offset."""
    summer_temps = tuple(Decimal(30 + h) for h in range(24))
    regular_temps = tuple(Decimal(h) for h in range(24))
    payload = weather_payload(
        summer_temps=summer_temps, regular_temps=regular_temps, offset=0
    )
    profiles = typical_weather_profiles(
        payload, history_rule(), ((6, 1), (8, 31)), hours=24
    )
    assert profiles.summer == summer_temps
    assert profiles.regular == regular_temps
    # The offset shifts June-15 UTC hours into June local hours.
    payload = weather_payload(
        summer_temps=summer_temps, regular_temps=regular_temps, offset=10800
    )
    shifted = typical_weather_profiles(
        payload, history_rule(), ((6, 1), (8, 31)), hours=24
    )
    assert shifted.summer[0] == summer_temps[21]
    assert shifted.summer[3] == summer_temps[0]


def test_missing_history_years_and_location_refuse() -> None:
    """Absent history rule or location refuses missing_calibration."""
    payload = weather_payload()
    with pytest.raises(MobilityRefusal) as years:
        typical_weather_profiles(payload, history_rule(years=None), ((6, 1), (8, 31)))
    assert years.value.reason == "missing_calibration"
    with pytest.raises(MobilityRefusal) as location:
        typical_weather_profiles(
            payload, history_rule(location=None), ((6, 1), (8, 31))
        )
    assert location.value.reason == "missing_calibration"


def test_weather_factor_fixture() -> None:
    """SYN-87: (30,40,40,30) at threshold 35, half cut gives 4/3 and 2/3."""
    factors = weather_factors(
        (Decimal(1),) * 4,
        (Decimal(30), Decimal(40), Decimal(40), Decimal(30)),
        weather_constants(),
    )
    assert factors == (Fraction(4, 3), Fraction(2, 3), Fraction(2, 3), Fraction(4, 3))


def test_zero_reduction_is_the_identity() -> None:
    """Reduction zero returns one for every hour exactly."""
    factors = weather_factors(
        (Decimal(1),) * 4,
        (Decimal(30), Decimal(40), Decimal(40), Decimal(30)),
        weather_constants(reduction="0"),
    )
    assert factors == (Fraction(1),) * 4


def test_weighted_normalization_preserves_the_daily_total() -> None:
    """The shape-weighted sum of applied factors equals the shape sum."""
    weights = (Decimal(2), Decimal(1), Decimal(1), Decimal(1))
    factors = weather_factors(
        weights,
        (Decimal(30), Decimal(40), Decimal(40), Decimal(30)),
        weather_constants(),
    )
    assert sum(Fraction(w) * f for w, f in zip(weights, factors, strict=True)) == sum(
        Fraction(w) for w in weights
    )


def test_hourly_gap_compares_shares_at_tolerance() -> None:
    """Equality at the tolerance passes; above fails."""
    sim = shares(20, 30, 50)
    pooled = shares(20, 30, 50)
    fit = hourly_gap(sim, pooled, Fraction(5))
    assert fit.passed and fit.gap == 0
    shifted = shares(25, 30, 45)
    at = hourly_gap(shifted, pooled, Fraction(5))
    assert at.passed and at.gap == Fraction(5)
    over = hourly_gap(shifted, pooled, Fraction(4))
    assert not over.passed


def test_hourly_gap_refuses_a_missing_tolerance_or_zero_total() -> None:
    """No tolerance and a non-partition refuse rather than report success."""
    sim = shares(1, 1, 2)
    with pytest.raises(MobilityRefusal) as missing:
        hourly_gap(sim, sim, None)
    assert missing.value.reason == "missing_calibration"
    with pytest.raises(MobilityRefusal) as zero:
        hourly_gap((Fraction(0),) * 3, sim, Fraction(5))
    assert zero.value.reason == "invalid_probability"


def test_public_cache_identity_orders_and_hashes() -> None:
    """The digest orders entries by name and hashes canonical JSON."""
    one = cache_bytes("b.bin", b"bbb")
    two = cache_bytes("a.bin", b"aaa")
    first = public_cache_identity((one, two))
    second = public_cache_identity((two, one))
    assert first == second
    canonical = json.dumps(
        sorted(
            [{"name": e.name, "sha256": e.sha256} for e in (one, two)],
            key=lambda e: e["name"],
        ),
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    assert first == hashlib.sha256(canonical).hexdigest()
    assert first != public_cache_identity((two,))


def test_cache_identity_refuses_empty_duplicate_or_bad_hash() -> None:
    """Empty sets, duplicate names and malformed hashes refuse."""
    good = cache_bytes("a.bin", b"a")
    with pytest.raises(MobilityRefusal) as empty:
        public_cache_identity(())
    assert empty.value.reason == "cache_identity_mismatch"
    with pytest.raises(MobilityRefusal) as dup:
        public_cache_identity((good, cache_bytes("a.bin", b"b")))
    assert dup.value.reason == "cache_identity_mismatch"
    with pytest.raises(MobilityRefusal) as bad:
        public_cache_identity((CacheEntry("a.bin", "not-hex"),))
    assert bad.value.reason == "cache_identity_mismatch"


def test_manifest_lists_the_hourly_and_weather_anchors() -> None:
    """The manifest carries the pooled shape, weather entries and lineage."""
    text = MANIFEST.read_text(encoding="utf-8")
    assert '"mob.hourly_shape_by_category"' in text
    assert '"weather.hourly_profile_by_season"' in text
    assert '"weather.heat_threshold"' in text
    assert '"weather.heat_outdoor_reduction"' in text
    # The minimum venue count is S1-owned and must not be written.
    assert '"mob.hourly_shape_min_venues"' not in text
    assert "status: ASSUMED" in text
    assert 'value: "35"' in text or "value: 35" in text
    assert 'value: "0.5"' in text or "value: 0.5" in text
    assert "30 to 40" in text
    assert "0 to 0.8" in text
    assert "busy_besttime" in text
    assert "weather_openmeteo" in text


SCORECARD = Path(__file__).parents[2] / "custodian" / "mobility" / "scorecard.yaml"


def test_scorecard_lists_f21() -> None:
    """F21 sits beside F19 and F20, tolerance unwritten, never a hold-out."""
    card = load_scorecard(SCORECARD)
    row = scorecard_row(card, "F21")
    assert row.tolerance is None
    with pytest.raises(MobilityRefusal) as caught:
        require_tolerance(card, "F21")
    assert caught.value.reason == "missing_calibration"
    assert row.classification == "calibration fit, not a hold-out"
    fit = CalibrationFit("retail", "weekday", Fraction(1, 20), Fraction(1, 10), True)
    report = calibration_report(
        card, f19=None, f20=None, fallback_count=None, x1=None, f21=fit
    )
    f21_row = report.calibration[3]
    assert f21_row.classification == "calibration fit, not a hold-out"
    assert f21_row.ran and f21_row.passed is True


def test_weather_sweep_values_change_the_factors() -> None:
    """Every declared sweep value lands inside its range and moves the factor."""
    weights = (Decimal(1),) * 4
    temps = (Decimal(32), Decimal(38), Decimal(42), Decimal(20))
    threshold_factors = {
        threshold: weather_factors(weights, temps, weather_constants(threshold, "0.5"))
        for threshold in ("30", "35", "40")
    }
    assert len(set(threshold_factors.values())) == 3
    reduction_factors = {
        reduction: weather_factors(weights, temps, weather_constants("35", reduction))
        for reduction in ("0", "0.5", "0.8")
    }
    assert len(set(reduction_factors.values())) == 3
    assert reduction_factors["0"] == (Decimal(1),) * 4


def test_weather_constants_come_from_the_manifest() -> None:
    """read_weather_constants returns the manifest values, ranges and sweeps."""
    constants = read_weather_constants(MANIFEST)
    assert constants.heat_threshold == Decimal(35)
    assert constants.threshold_range == (Decimal(30), Decimal(40))
    assert constants.threshold_sweep == (Decimal(30), Decimal(35), Decimal(40))
    assert constants.heat_reduction == Decimal("0.5")
    assert constants.reduction_range == (Decimal(0), Decimal("0.8"))
    assert constants.reduction_sweep == (Decimal(0), Decimal("0.5"), Decimal("0.8"))


def test_c26_hourly_fixture_uses_the_actual_venue_inputs() -> None:
    """C26: V1 (20,40,40) and V2 (10,10,30) pool to shares (0.2, 0.3, 0.5)."""
    rows = busyness_rows("venue-c26-a", (20, 40, 40), day="monday") + busyness_rows(
        "venue-c26-b", (10, 10, 30), day="wednesday"
    )
    pooled = pool_hourly_shape(
        rows,
        links(("venue-c26-a", "retail"), ("venue-c26-b", "retail")),
        2,
        hours=3,
    )
    day = _day(pooled, "retail", "weekday")
    assert day.shares == (Fraction(1, 5), Fraction(3, 10), Fraction(1, 2))
    assert day.kept_venues == 2 and day.pooled
    fit = hourly_gap(shares(25, 25, 50), day.shares, Fraction(6))
    assert fit.gap == Fraction(5)
