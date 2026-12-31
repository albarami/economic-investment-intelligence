"""Planted violations for the pooled shape, weather, gap and cache guards."""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests.hourly_fixtures import (
    busyness_rows,
    cache_bytes,
    history_rule,
    links,
    weather_constants,
    weather_payload,
)
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.mobility.hourly import (
    POOLED_LINEAGE,
    hourly_gap,
    pool_hourly_shape,
    pooled_shape_weights,
    typical_weather_profiles,
    weather_factors,
)
from eii_custodian.mobility.inputs import (
    admit_busyness_rows,
    admit_weather_input,
    read_cache_member,
    read_weather_constants,
    require_cache_membership,
)
from eii_custodian.mobility.models import (
    BusynessRow,
    CacheEntry,
    MobilityRefusal,
    PooledDayShape,
    PooledShapes,
    SeasonalProfiles,
    ValidatedWeather,
    VenueGroupLink,
    WeatherHourly,
    WeatherInput,
    WeatherUnits,
)


def test_plant_raw_index_averaging_is_caught() -> None:
    """A plant averaging the C26 raw indices does not produce the pooled shares."""
    rows = busyness_rows("venue-a", (20, 40, 40)) + busyness_rows(
        "venue-b", (10, 10, 30)
    )
    link = links(("venue-a", "retail"), ("venue-b", "retail"))

    def planted_average(rs, lk, minimum, *, hours=24):
        del lk, minimum
        totals = [0] * hours
        for row in rs:
            totals[row.hour] += row.busyness_index
        total = sum(totals)
        shares = tuple(Fraction(t, total) for t in totals)
        return shares

    planted = planted_average(rows, link, 2, hours=3)
    real = pool_hourly_shape(rows, link, 2, hours=3).day("retail", "weekday")
    assert planted == (Fraction(1, 5), Fraction(1, 3), Fraction(7, 15))
    assert planted != real.shares
    assert real.shares == (Fraction(1, 5), Fraction(3, 10), Fraction(1, 2))


def test_plant_wrong_rows_and_link_type_refuse() -> None:
    """Non-row values passed to the pooling boundary refuse person_row."""
    with pytest.raises(MobilityRefusal) as rows:
        admit_busyness_rows(({"place_id": "p"},), ())
    assert rows.value.reason == "person_row"
    with pytest.raises(MobilityRefusal) as link:
        admit_busyness_rows((), (("p", "retail"),))
    assert link.value.reason == "person_row"


def test_row_field_plants_refuse() -> None:
    """Out-of-range hour, index and day name refuse invalid_probability."""
    for bad in (
        BusynessRow("venue-f", "monday", 25, 1, "2025-12-01", None, "busy_besttime"),
        BusynessRow("venue-f", "monday", -1, 1, "2025-12-01", None, "busy_besttime"),
        BusynessRow("venue-f", "monday", 0, 101, "2025-12-01", None, "busy_besttime"),
        BusynessRow("venue-f", "fundday", 0, 1, "2025-12-01", None, "busy_besttime"),
        BusynessRow("", "monday", 0, 1, "2025-12-01", None, "busy_besttime"),
    ):
        with pytest.raises(MobilityRefusal) as caught:
            admit_busyness_rows((bad,), links(("venue-f", "retail")))
        assert caught.value.reason == "invalid_probability"


def test_wrong_weather_units_refuse() -> None:
    """A payload whose units are not UTC stamps and Celsius refuses."""
    wrong = replace(weather_payload(), hourly_units=WeatherUnits("local", "°C"))
    with pytest.raises(MobilityRefusal) as caught:
        typical_weather_profiles(wrong, history_rule(), ((6, 1), (9, 15)), hours=24)
    assert caught.value.reason == "missing_calibration"


def test_a_dated_value_at_the_weather_interface_refuses() -> None:
    """A raw dated payload at the cube's weather seam refuses weather_datetime."""
    dated = weather_payload()
    with pytest.raises(MobilityRefusal) as caught:
        admit_weather_input(dated)
    assert caught.value.reason == "weather_datetime"
    with pytest.raises(MobilityRefusal) as string:
        admit_weather_input("2025-06-15")
    assert string.value.reason == "weather_datetime"


def test_a_path_outside_the_cache_root_refuses_before_reading(tmp_path: Path) -> None:
    """An escaping member name refuses cache_identity_mismatch without a read."""
    root = tmp_path / "cache"
    root.mkdir()
    entry = CacheEntry("../escape.bin", "0" * 64)
    with pytest.raises(MobilityRefusal) as caught:
        read_cache_member(root, entry)
    assert caught.value.reason == "cache_identity_mismatch"


def test_a_byte_hash_mismatch_refuses(tmp_path: Path) -> None:
    """Bytes not matching the declared hash refuse cache_identity_mismatch."""
    root = tmp_path / "cache"
    root.mkdir()
    (root / "member.bin").write_bytes(b"real bytes")
    entry = CacheEntry("member.bin", "0" * 64)
    with pytest.raises(MobilityRefusal) as caught:
        read_cache_member(root, entry)
    assert caught.value.reason == "cache_identity_mismatch"


def test_membership_of_the_supplied_set_is_required(tmp_path: Path) -> None:
    """A named input absent from the supplied entry set refuses."""
    entries = (cache_bytes("weather.bin", b"w"),)
    with pytest.raises(MobilityRefusal) as caught:
        require_cache_membership(entries, ("weather.bin", "busyness.bin"))
    assert caught.value.reason == "cache_identity_mismatch"
    require_cache_membership(entries, ("weather.bin",))


def test_weather_factor_range_plants_refuse() -> None:
    """Out-of-range threshold and reduction refuse invalid_probability."""
    weights = (Decimal(1),) * 4
    temps = (Decimal(30), Decimal(40), Decimal(40), Decimal(30))
    with pytest.raises(MobilityRefusal) as high:
        weather_factors(weights, temps, weather_constants("45", "0.5"))
    assert high.value.reason == "invalid_probability"
    with pytest.raises(MobilityRefusal) as reduction:
        weather_factors(weights, temps, weather_constants("35", "0.9"))
    assert reduction.value.reason == "invalid_probability"
    with pytest.raises(MobilityRefusal) as short:
        weather_factors(weights[:2], temps, weather_constants())
    assert short.value.reason == "missing_calibration"


def test_a_zero_total_or_mismatched_shape_refuses_the_gap() -> None:
    """Non-partition shapes and length mismatch refuse, never report success."""
    sim = (Fraction(1, 2), Fraction(1, 2))
    with pytest.raises(MobilityRefusal) as length:
        hourly_gap(sim, (Fraction(1),), Fraction(5))
    assert length.value.reason == "invalid_probability"
    with pytest.raises(MobilityRefusal) as negative:
        hourly_gap((Fraction(-1), Fraction(2)), (Fraction(1), Fraction(0)), Fraction(5))
    assert negative.value.reason == "invalid_probability"


def test_main_shapes_feed_the_typed_seams() -> None:
    """BusynessRow(**build_busyness keys) and validate_weather floats pass."""
    row = {
        "place_id": "venue-main-a",
        "day_of_week": "monday",
        "hour": 0,
        "busyness_index": 7,
        "retrieved_on": "2025-12-01",
        "provider_updated_on": "2025-11-30",
        "source_id": "busy_besttime",
    }
    typed = BusynessRow(**row)
    assert typed.provider_updated_on == "2025-11-30"
    link = VenueGroupLink(place_id="venue-main-a", category_group="retail")
    assert link.category_group == "retail"
    times = tuple(f"2020-06-15T{hour:02d}:00:00Z" for hour in range(24)) + tuple(
        f"2020-01-15T{hour:02d}:00:00Z" for hour in range(24)
    )
    temps = tuple(float(hour) for hour in range(24)) + tuple(
        float(30 + hour) for hour in range(24)
    )
    weather = ValidatedWeather(
        source_id="weather_openmeteo",
        requested_coordinates=(25.5, 51.5),
        provider_coordinates=(25.5, 51.5),
        hourly=WeatherHourly(times, temps),
        hourly_units=WeatherUnits("UTC", "°C"),
        timezone="Asia/Qatar",
        utc_offset_seconds=0,
        attribution="Open-Meteo (CC-BY 4.0) — invented fixture",
        licence_basis="provider_terms",
        release_tables=(),
    )
    profiles = typical_weather_profiles(
        weather, history_rule(), ((6, 1), (8, 31)), hours=24
    )
    assert profiles.summer == tuple(Decimal(h) for h in range(24))
    assert profiles.regular == tuple(Decimal(30 + h) for h in range(24))


def test_missing_weather_manifest_entries_refuse(tmp_path: Path) -> None:
    """A manifest without the weather entries refuses missing_calibration."""
    manifest = tmp_path / "manifest.yaml"
    manifest.write_text('sched.block_late_start:\n  value: "22:00"\n', encoding="utf-8")
    with pytest.raises(MobilityRefusal) as caught:
        read_weather_constants(manifest)
    assert caught.value.reason == "missing_calibration"
    partial = tmp_path / "partial.yaml"
    partial.write_text(
        '"weather.heat_threshold":\n'
        '  value: "35"\n  range: "30 to 40"\n  sweep: ["30", "35", "40"]\n',
        encoding="utf-8",
    )
    with pytest.raises(MobilityRefusal) as second:
        read_weather_constants(partial)
    assert second.value.reason == "missing_calibration"


def test_an_out_of_range_declared_weather_value_refuses(tmp_path: Path) -> None:
    """A declared value outside its declared range refuses invalid_probability."""
    manifest = tmp_path / "manifest.yaml"
    manifest.write_text(
        '"weather.heat_threshold":\n'
        '  value: "45"\n  range: "30 to 40"\n  sweep: ["30", "35", "40"]\n'
        '"weather.heat_outdoor_reduction":\n'
        '  value: "0.5"\n  range: "0 to 0.8"\n  sweep: ["0", "0.5", "0.8"]\n',
        encoding="utf-8",
    )
    with pytest.raises(MobilityRefusal) as caught:
        read_weather_constants(manifest)
    assert caught.value.reason == "invalid_probability"


def test_single_venue_shape_cannot_enter_cube() -> None:
    """A fabricated or one-venue PooledShapes refuses at the generator seam."""
    own = PooledDayShape(
        "retail",
        "weekday",
        (Fraction(1, 2), Fraction(1, 4), Fraction(1, 4)),
        (Fraction(3, 2), Fraction(3, 4), Fraction(3, 4)),
        1,
        True,
    )
    entry = cache_bytes("busyness.bin", b"invented-single-venue")
    for fabricated in (
        PooledShapes(
            (own,), 1, ("busy_besttime",), POOLED_LINEAGE, entry, ("2025-12-01",)
        ),
        PooledShapes(
            (own,), 2, ("busy_besttime",), POOLED_LINEAGE, entry, ("2025-12-01",)
        ),
        PooledShapes((own,), 2, ("busy_besttime",), (), entry, ("2025-12-01",)),
        PooledShapes(
            (own,), 2, ("busy_besttime",), POOLED_LINEAGE, None, ("2025-12-01",)
        ),
    ):
        with pytest.raises(MobilityRefusal) as caught:
            pooled_shape_weights(fabricated)
        assert caught.value.reason == "missing_calibration"
    rows = busyness_rows("venue-a", (1, 1, 2)) + busyness_rows("venue-b", (1, 1, 2))
    pooled = pool_hourly_shape(
        rows,
        links(("venue-a", "retail"), ("venue-b", "retail")),
        2,
        hours=3,
        entry=entry,
    )
    assert pooled_shape_weights(pooled)


def test_single_venue_level_path_refused() -> None:
    """A venue's raw index as level breaks the equal-attraction oracle."""
    rows = busyness_rows("venue-solo", (2, 4, 6), day="monday") + busyness_rows(
        "venue-peer", (1, 2, 3), day="wednesday"
    )
    pooled = pool_hourly_shape(
        rows,
        links(("venue-solo", "retail"), ("venue-peer", "retail")),
        2,
        hours=3,
        entry=cache_bytes("busyness.bin", b"invented-retail-rows"),
    )
    day = pooled.day("retail", "weekday")
    assert day is not None and day.pooled
    manifest_level = Fraction(6)
    weight_sum = sum(day.weights)
    assert manifest_level * weight_sum == Fraction(18)
    raw_index = Fraction(sum((2, 4, 6)))
    assert raw_index * weight_sum != Fraction(18)


def test_minimum_one_is_refused_and_the_flat_fallback_still_enters() -> None:
    """minimum 1 refuses at pooling; a below-minimum group pools flat."""
    rows = busyness_rows("venue-solo", (1, 1, 2), day="monday")
    with pytest.raises(MobilityRefusal) as caught:
        pool_hourly_shape(rows, links(("venue-solo", "retail")), 1, hours=3)
    assert caught.value.reason == "missing_calibration"
    pooled = pool_hourly_shape(
        rows,
        links(("venue-solo", "retail")),
        3,
        hours=3,
        entry=cache_bytes("busyness.bin", b"invented-fallback"),
    )
    day = pooled.day("retail", "weekday")
    assert day is not None and not day.pooled
    assert pooled_shape_weights(pooled)


def test_a_reviewed_other_link_is_accepted() -> None:
    """A venue linked to the reviewed group 'other' pools like any group."""
    rows = busyness_rows("venue-x", (20, 40, 40), day="monday") + busyness_rows(
        "venue-y", (10, 10, 30), day="wednesday"
    )
    pooled = pool_hourly_shape(
        rows,
        links(("venue-x", "other"), ("venue-y", "other")),
        2,
        hours=3,
    )
    day = pooled.day("other", "weekday")
    assert day is not None and day.pooled
    assert day.shares == (Fraction(1, 5), Fraction(3, 10), Fraction(1, 2))


@given(missing=st.integers(min_value=0, max_value=23))
def test_a_missing_hour_never_counts_as_a_zero(missing: int) -> None:
    """An explicit zero counts. Removing that one observation loses the venue."""
    observed = busyness_rows("fixture-a", tuple(int(h != missing) for h in range(24)))
    peer = busyness_rows("fixture-b", (1,) * 24)
    groups = links(("fixture-a", "retail"), ("fixture-b", "retail"))
    control = pool_hourly_shape(observed + peer, groups, 2).day("retail", "weekday")
    assert control.pooled and control.kept_venues == 2
    assert control.shares[missing] == Fraction(1, 48)
    incomplete = observed[:missing] + observed[missing + 1 :]
    fallback = pool_hourly_shape(incomplete + peer, groups, 2).day("retail", "weekday")
    assert not fallback.pooled and fallback.kept_venues == 1
    assert fallback.shares == (Fraction(1, 24),) * 24


def test_pool_checks_rows_and_links_even_without_prior_admission() -> None:
    rows = busyness_rows("fixture-a", (1, 2))
    groups = links(("fixture-a", "retail"))
    with pytest.raises(MobilityRefusal, match=r"^person_row$"):
        pool_hourly_shape((vars(rows[0]),), groups, 2, hours=2)
    with pytest.raises(MobilityRefusal, match=r"^person_row$"):
        pool_hourly_shape(rows, (vars(groups[0]),), 2, hours=2)
    with pytest.raises(MobilityRefusal, match=r"^invalid_probability$"):
        pool_hourly_shape((replace(rows[0], hour=True),), groups, 2, hours=2)
    with pytest.raises(MobilityRefusal, match=r"^invalid_probability$"):
        pool_hourly_shape(rows, groups, 2, hours=1)
    with pytest.raises(MobilityRefusal, match=r"^invalid_probability$"):
        admit_busyness_rows(rows, links(("fixture-a", "")))


def test_only_a_partition_can_become_weights() -> None:
    rows = busyness_rows("fixture-a", (1, 2)) + busyness_rows("fixture-b", (2, 1))
    pooled = pool_hourly_shape(
        rows,
        links(("fixture-a", "retail"), ("fixture-b", "retail")),
        2,
        hours=2,
        entry=cache_bytes("invented.bin", b"fixture"),
    )
    day = pooled.days[0]
    assert day.pooled and pooled_shape_weights(pooled)
    for changed in (
        replace(pooled, lineage=()),
        replace(pooled, input_entry=None),
        replace(pooled, days=(replace(day, weights=(Fraction(1), Fraction(2))),)),
        replace(pooled, days=(replace(day, kept_venues=1),)),
    ):
        with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
            pooled_shape_weights(changed)


HALF = Fraction(1, 2)
FLAT = PooledDayShape("retail", "weekday", (HALF, HALF), (Fraction(1),) * 2, 1, False)
UNEVEN = replace(
    FLAT,
    shares=(Fraction(1, 4), Fraction(3, 4)),
    weights=(HALF, Fraction(3, 2)),
)


@pytest.mark.parametrize(
    "day",
    [
        pytest.param(replace(FLAT, shares=(), weights=()), id="no hour"),
        pytest.param(replace(FLAT, shares=(Fraction(1),)), id="an hour missing"),
        pytest.param(replace(FLAT, kept_venues=-1), id="fewer than no venue"),
        pytest.param(replace(FLAT, kept_venues=2), id="flat with enough venues"),
        pytest.param(UNEVEN, id="flat by name and uneven"),
        pytest.param(
            replace(UNEVEN, shares=(HALF, HALF), pooled=True, kept_venues=2),
            id="weights of other shares",
        ),
        pytest.param(
            PooledDayShape(
                "retail",
                "weekday",
                (HALF, Fraction(1, 4)),
                (Fraction(1), HALF),
                2,
                True,
            ),
            id="shares below one",
        ),
    ],
)
def test_a_day_that_contradicts_itself_becomes_no_weight(day: PooledDayShape) -> None:
    """Each bad day breaks at least one rule; the flat and the pooled one are good."""

    def shapes(one: PooledDayShape) -> PooledShapes:
        entry = cache_bytes("invented.bin", b"fixture")
        return PooledShapes((one,), 2, ("invented",), POOLED_LINEAGE, entry, ())

    assert pooled_shape_weights(shapes(FLAT))
    assert pooled_shape_weights(shapes(replace(UNEVEN, pooled=True, kept_venues=2)))
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        pooled_shape_weights(shapes(day))


def test_profiles_expose_only_two_typical_days() -> None:
    profiles = typical_weather_profiles(
        weather_payload(), history_rule(), ((6, 1), (8, 31))
    )
    assert set(vars(profiles)) == {"regular", "summer"}
    assert profiles.regular == (Decimal(5),) * 24
    assert profiles.summer == (Decimal(20),) * 24


def test_only_complete_validated_history_is_averaged() -> None:
    weather = weather_payload()
    hours = weather.hourly
    window = ((6, 1), (8, 31))
    with pytest.raises(MobilityRefusal, match=r"^weather_datetime$"):
        typical_weather_profiles("2020-06-15", history_rule(), window)
    with pytest.raises(MobilityRefusal, match=r"^weather_datetime$"):
        bad = replace(hours, time=("invalid", *hours.time[1:]))
        typical_weather_profiles(replace(weather, hourly=bad), history_rule(), window)
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        short = replace(hours, temperature_2m=hours.temperature_2m[:-1])
        typical_weather_profiles(replace(weather, hourly=short), history_rule(), window)
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        typical_weather_profiles(weather, history_rule(years=(2021,)), window)


def test_weighted_weather_requires_positive_mass() -> None:
    hot = (Decimal(40),)
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        weather_factors((Decimal(0),), hot, weather_constants())
    all_removed = replace(
        weather_constants(reduction="1"), reduction_range=(Decimal(0), Decimal(1))
    )
    with pytest.raises(MobilityRefusal, match=r"^impossible_margin$"):
        weather_factors((Decimal(1),), hot, all_removed)


def test_weather_input_checks_each_field() -> None:
    values = (Decimal(20),) * 24
    profiles = SeasonalProfiles(values, values)
    constants = weather_constants()
    weather = WeatherInput(profiles, constants.heat_threshold, constants.heat_reduction)
    assert admit_weather_input(None) is None
    assert admit_weather_input(weather, constants) is weather
    for bad in (weather_payload(), replace(profiles, summer=values[:-1])):
        with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
            admit_weather_input(replace(weather, profiles=bad))
    with pytest.raises(MobilityRefusal, match=r"^invalid_probability$"):
        admit_weather_input(replace(weather, heat_threshold=35))
    with pytest.raises(MobilityRefusal, match=r"^invalid_probability$"):
        admit_weather_input(weather, vars(constants))
    with pytest.raises(MobilityRefusal, match=r"^invalid_probability$"):
        admit_weather_input(replace(weather, heat_reduction=Decimal(1)), constants)


@pytest.mark.parametrize(
    ("field", "value", "reason"),
    [
        ("value", 35, "missing_calibration"),
        ("value", "wrong", "missing_calibration"),
        ("value", "Infinity", "missing_calibration"),
        ("range", "30-40", "missing_calibration"),
        ("range", "40 to 30", "missing_calibration"),
        ("sweep", [], "missing_calibration"),
        ("sweep", ["30", "35", "41"], "invalid_probability"),
    ],
)
def test_weather_manifest_field_refusals(tmp_path: Path, field, value, reason) -> None:
    import yaml

    path = tmp_path / "manifest.yaml"
    manifest = {
        "weather.heat_threshold": {
            "value": "35",
            "range": "30 to 40",
            "sweep": ["30", "35", "40"],
        },
        "weather.heat_outdoor_reduction": {
            "value": "0.2",
            "range": "0 to 1",
            "sweep": ["0", "0.2", "1"],
        },
    }
    manifest["weather.heat_threshold"][field] = value
    path.write_text(yaml.safe_dump(manifest), encoding="utf-8")
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        read_weather_constants(path)


def test_cache_name_and_missing_file_refusals(tmp_path: Path) -> None:
    entry = cache_bytes("absent.bin", b"invented")
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        read_cache_member(tmp_path, replace(entry, name=""))
    with pytest.raises(MobilityRefusal, match=r"^input_unreadable$"):
        read_cache_member(tmp_path, entry)


def test_cache_member_rejects_a_url_even_when_local_bytes_exist(tmp_path: Path) -> None:
    entry = cache_bytes("local://fixture.bin", b"fixture")
    path = tmp_path / entry.name
    path.parent.mkdir()
    path.write_bytes(b"fixture")
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        read_cache_member(tmp_path, entry)


def test_an_unknown_group_does_not_inherit_a_shape() -> None:
    pools = pool_hourly_shape(
        busyness_rows("fixture-a", (1, 2)), links(("fixture-a", "retail")), 2, hours=2
    )
    assert pools.day("retail", "weekday") is not None
    assert pools.day("unknown", "weekday") is None
