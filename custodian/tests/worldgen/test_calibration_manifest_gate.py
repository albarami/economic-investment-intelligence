"""Calibration gate oracles. Only the checked-in configuration and invented anchors."""

from dataclasses import replace
from io import BytesIO
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.sealed_world_helpers import canonical, digest
from custodian.tests.worldgen.test_sealed_world_manifest import GOOD, anchor
from hypothesis import example, given
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration import manifest as gate
from eii_custodian.worldgen.calibration.manifest import ManifestError, validate_manifest

POINT = st.integers(-5, 5)
SHAPE = "MANIFEST_SHAPE"
CHAIN = "MANIFEST_SOURCE_CHAIN"
METADATA = "MANIFEST_METADATA_DECLARATION_REQUIRED"
DERIVED = "MANIFEST_DERIVED_DECLARATION_REQUIRED"
PIN = "MANIFEST_CONTRACT_PIN"
DUPLICATE = "MANIFEST_DUPLICATE"
SOURCE = b"test.anchor: {status: ANCHORED, value: ok, source_keys: [test_public], source_ids: [test_public]}\n"
LUNCH = b'sched.block_lunch_start: {status: ASSUMED, value: "12:00", pinned_to: weekday_lunch}\n'

TRACKED_IDS = (
    "census_hh_type_2020",
    "census_zone_lab",
    "census_zone_occ",
    "lic_active",
    "pop_muni",
    "ref_expansion_method",
    "ref_friday_closure",
    "ref_gov_hours",
    "ref_min_wage",
    "ref_ramadan_private_hours",
    "ref_ramadan_public_hours",
    "ref_ramadan_transit_hours",
    "ref_summer_work",
    "ref_transit_hours",
    "ref_truck_hours",
    "ref_wps_report",
    "worldpop_qat_agesex",
)

TRACKED_MARKS = (
    "S1",
    "S5",
    "S6",
    "S8",
    "S10",
    "S14",
    "S15",
    "S17",
    "S22",
    "S23",
    "S24",
    "S25",
    "S26",
    "S27",
    "S28",
    "S29",
    "S36",
    "S37",
    "S39",
    "S41",
    "S43",
    "lic_active",
    "worldpop_qat_agesex",
)


@given(POINT, POINT, POINT, st.lists(POINT, max_size=9))
@example(0, 2, 1, [2, 1, 0])
@example(1, 1, 1, [1])
@example(0, 2, 3, [0, 2, 3])
@example(0, 2, 1, [0, 2])
@example(0, 2, 1, [0, 1, 2, 3])
@example(2, 0, 1, [0, 1, 2])
def test_assumed_interval(low, high, value, sweep):
    """The sweep covers both ends and the default, using only points inside."""
    body = canonical(
        {
            "test.rate": {
                "status": "ASSUMED",
                "range": [low, high],
                "value": value,
                "sweep": sweep,
            }
        }
    )
    if {low, high, value} <= set(sweep) <= set(range(low, high + 1)):
        row = validate_manifest(body, ()).parameter("test.rate")
        assert (row.value, row.sweep) == (value, tuple(sweep))
    else:
        with pytest.raises(ManifestError, match=r"^MANIFEST_SHAPE$"):
            validate_manifest(body, ())


# Hand-read in file order. A status means the entry must pass with that status.
EXPECTED = {
    "emp.dormant_share": "ASSUMED",
    "emp.financial_centre_jobs": "ASSUMED",
    "emp.pooled_spread": "ASSUMED",
    "emp.input_activity_mix": "ANCHORED",
    "wage.joiner_rate": "ASSUMED",
    "wage.leaver_rate": "ASSUMED",
    "wage.mover_share": "ASSUMED",
    "wage.employer_effect_sigma": "ASSUMED",
    "wage.flat_scale_share": "ASSUMED",
    "wage.heap_at_minimum": "ASSUMED",
    "wage.zero_pay_rate": "ASSUMED",
    "wage.late_filing_rate": "ASSUMED",
    "wage.nominal_drift": "ASSUMED",
    "pop.coverage_exclusions": "ANCHORED",
    "pop.within_zone_weight_agesex": "ANCHORED",
    "pop.within_zone_weight_source": "ASSUMED",
    "pop.municipal_total": "ANCHORED",
    "pop.housing_split": "ANCHORED",
    "pop.housing_split_drift": "ASSUMED",
    "pop.labour_zone_weight": "ANCHORED",
    "pop.persons_per_small_gathering": "ASSUMED",
    "pop.persons_per_large_gathering": "ASSUMED",
    "pop.occupation_by_zone": "ANCHORED",
    "pop.residence_not_measured": "ASSUMED",
    "res.employers_per_accommodation": "ASSUMED",
    "res.accommodation_site_size": "ASSUMED",
    "res.labour_accommodation_share.1": "ASSUMED",
    "res.labour_accommodation_share.2": "ASSUMED",
    "res.labour_accommodation_share.3": "ASSUMED",
    "res.labour_accommodation_share.4": "ASSUMED",
    "res.labour_accommodation_share.5": "ASSUMED",
    "res.labour_accommodation_share.6": "ASSUMED",
    "res.labour_accommodation_share.7": "ASSUMED",
    "res.labour_accommodation_share.8": "ASSUMED",
    "res.labour_accommodation_share.9": "ASSUMED",
    "res.labour_accommodation_share.unmapped": "ASSUMED",
    "res.wage_sorting": "ASSUMED",
    "res.address_staleness": "ASSUMED",
    "feed.identifier_noise_rate": "ASSUMED",
    "feed.placeholder_rate": "ASSUMED",
    "feed.unmapped_occupation_rate": "ASSUMED",
    "feed.duplicate_person_rate": "ASSUMED",
    "wage.minimum": "ANCHORED",
    "mob.split_nationality_from_simulated": "ASSUMED",
    "sched.block_morning_start": "ASSUMED",
    "sched.block_afternoon_start": "ASSUMED",
    "sched.block_evening_start": "ASSUMED",
    "sched.block_late_start": "ASSUMED",
    "sched.school_day_start": "ASSUMED",
    "sched.school_day_end": "ASSUMED",
    "sched.friday_prayer_start": "ASSUMED",
    "sched.friday_closure_minutes": "ANCHORED",
    "sched.summer_start": "ANCHORED",
    "sched.summer_end": "ANCHORED",
    "sched.government_work": "ANCHORED",
    "sched.government_arrival": "ANCHORED",
    "sched.metro": "ANCHORED",
    "sched.metro_friday": "ANCHORED",
    "sched.tram": "ANCHORED",
    "sched.tram_friday": "ANCHORED",
    "sched.outdoor_ban": "ANCHORED",
    "sched.doha_bus_passengers_over": "ANCHORED",
    "sched.doha_morning": "ANCHORED",
    "sched.doha_midday": "ANCHORED",
    "sched.doha_evening": "ANCHORED",
    "sched.ramadan_work_year": "ANCHORED",
    "sched.ramadan_government": "ANCHORED",
    "sched.ramadan_private_daily_hours": "ANCHORED",
    "sched.ramadan_private_weekly_hours": "ANCHORED",
    "sched.ramadan_rail_year": "ANCHORED",
    "sched.ramadan_metro": "ANCHORED",
    "sched.ramadan_metro_friday_start": "ANCHORED",
    "sched.ramadan_tram_friday": "ANCHORED",
    "mob.visitor_month_shape": DERIVED,
    "mob.visitor_share_by_municipality": DERIVED,
    "mob.hotel_occupancy": DERIVED,
    "mob.weekly_hours_by_activity": DERIVED,
    "mob.trip_rate.office_worker": "ASSUMED",
    "mob.trip_rate.shift_worker": "ASSUMED",
    "mob.trip_rate.outdoor_worker": "ASSUMED",
    "mob.trip_rate.resident_not_working": "ASSUMED",
    "mob.trip_rate.student": "ASSUMED",
    "mob.trip_rate.visitor": "ASSUMED",
    "mob.trip_rate_friday_factor": "ASSUMED",
    "mob.trip_rate_saturday_factor": "ASSUMED",
    "mob.category_attraction.restaurant": "ASSUMED",
    "mob.category_attraction.cafe": "ASSUMED",
    "mob.category_attraction.grocery": "ASSUMED",
    "mob.category_attraction.retail": "ASSUMED",
    "mob.category_attraction.mall": "ASSUMED",
    "mob.category_attraction.mosque": "ASSUMED",
    "mob.category_attraction.park": "ASSUMED",
    "mob.category_attraction.culture": "ASSUMED",
    "mob.category_attraction.entertainment": "ASSUMED",
    "mob.category_attraction.other": "ASSUMED",
    "mob.work_decay_beta": "ASSUMED",
    "mob.discretionary_decay_beta": "ASSUMED",
    "mob.no_vehicle_share": "ASSUMED",
    "mob.people_per_vehicle": "ASSUMED",
    "mob.pt_share": "ASSUMED",
    "mob.summer_discretionary_proxy": DERIVED,
    "mob.summer_resident_absence": "ASSUMED",
    "mob.ramadan_evening_factor": "ASSUMED",
    "mob.rooms_per_hotel_facility": "ASSUMED",
    "mob.guests_per_occupied_room": "ASSUMED",
    "mob.hourly_shape_by_category": DERIVED,
    "mob.hourly_shape_min_venues": "ASSUMED",
    "mob.movement_age_bands": "ASSUMED",
    "mob.split_anchor.population_age_sex": DERIVED,
    "mob.split_anchor.visitor_arrivals": DERIVED,
    "mob.split_shift_share": "ASSUMED",
    "mob.panel_penetration": "ASSUMED",
    "mob.range_multiple": "ASSUMED",
    "mob.expansion_cap": "ANCHORED",
    "sched.block_early_start": "ASSUMED",
    "sched.block_lunch_start": "ASSUMED",
    "weather.hourly_profile_by_season": DERIVED,
    "weather.heat_threshold": "ASSUMED",
    "weather.heat_outdoor_reduction": "ASSUMED",
    "name.min_edit_distance": "ASSUMED",
}
DERIVED_WAITING = (
    "mob.visitor_month_shape",
    "mob.visitor_share_by_municipality",
    "mob.hotel_occupancy",
    "mob.weekly_hours_by_activity",
    "mob.summer_discretionary_proxy",
    "mob.hourly_shape_by_category",
    "mob.split_anchor.population_age_sex",
    "mob.split_anchor.visitor_arrivals",
    "weather.hourly_profile_by_season",
)


def test_whole_committed_manifest_and_each_entry():
    root = repository_root(Path(__file__))
    body = (root / "custodian/worldgen/calibration_manifest.yaml").read_bytes()
    sources = tuple(anchor(name) for name in TRACKED_IDS)
    assert METADATA not in EXPECTED.values()
    assert tuple(key for key, word in EXPECTED.items() if word == DERIVED) == (
        DERIVED_WAITING
    )
    assert len(EXPECTED) == 120
    assert sum(word not in {METADATA, DERIVED} for word in EXPECTED.values()) == 111
    with pytest.raises(ManifestError, match=f"^{DERIVED}$"):
        validate_manifest(body, sources)

    # Take original YAML slices, without collapsing duplicate keys or coercing values.
    text = body.decode()
    document = yaml.compose(text, Loader=yaml.SafeLoader)
    assert isinstance(document, yaml.MappingNode)
    assert sorted(key.value for key, _ in document.value) == sorted(EXPECTED)
    accepted = {}
    for key, row in document.value:
        part = text[key.start_mark.index : row.end_mark.index].encode()
        expected = EXPECTED[key.value]
        if expected in {METADATA, DERIVED}:
            with pytest.raises(ManifestError, match=f"^{expected}$"):
                validate_manifest(part, sources)
        else:
            result = validate_manifest(part, sources)
            assert [(p.key, p.status) for p in result.parameters] == [
                (key.value, expected)
            ]
            accepted[key.value] = part

    # Also detect an omission or a hidden dependency in a multi-entry document.
    joined = b"\n".join(accepted.values())
    result = validate_manifest(joined, sources)
    assert result.sha256 == digest(joined)
    assert [p.key for p in result.parameters] == sorted(accepted)
    split = result.parameter("mob.split_nationality_from_simulated")
    assert split.status == "ASSUMED"
    planted = accepted["emp.financial_centre_jobs"] + (
        b"\ns4_t04: {mob.split_nationality_from_simulated: description}\n"
    )
    with pytest.raises(ManifestError, match=f"^{METADATA}$"):
        validate_manifest(planted, sources)


def test_closed_manifest_words():
    for unknown in ("unrecognised/input", "WORLD_INPUT", ["MANIFEST_SHAPE"]):
        error = ManifestError(unknown)
        assert error.args == (SHAPE,)
    expected = {
        SHAPE,
        CHAIN,
        METADATA,
        DERIVED,
        PIN,
        DUPLICATE,
        "MANIFEST_MISSING_KEY",
        "MANIFEST_ASSUMED_DEPENDENCY",
    }
    assert gate.REFUSALS == expected
    for word in expected:
        assert ManifestError(word).args == (word,)


def test_refuse_stream_without_reading_it():
    stream = BytesIO(GOOD)
    with pytest.raises(ManifestError, match=r"^MANIFEST_SHAPE$"):
        validate_manifest(stream, ())
    assert stream.tell() == 0


@pytest.mark.parametrize(
    "body,reason",
    [
        (b"{}", SHAPE),
        (b"test.rate: [unclosed", SHAPE),
        (b"\xff", SHAPE),
        (b"[" * 1200 + b"]" * 1200, SHAPE),
        (GOOD + b"  value: other\n", DUPLICATE),
        (GOOD + b'  "<<": {}\n', DUPLICATE),
        (GOOD + b"  <<: {}\n", SHAPE),
        (GOOD + b"  rule: []\n", SHAPE),
        (GOOD + b"  unit: 1\n", SHAPE),
        (GOOD + b"  kind: unknown\n", SHAPE),
        (GOOD + b"  affects: [null]\n", SHAPE),
        (GOOD + b"  pinned_to: weekday_lunch\n", SHAPE),
        (GOOD + b"  source_ids: [test_public]\n", SHAPE),
        (LUNCH.replace(b"}", b", source_ids: [test_public]}"), SHAPE),
        (LUNCH.replace(b"}", b", sweep: []}"), PIN),
        (GOOD.replace(b'"0.5"', b'"NaN"'), SHAPE),
        (GOOD.replace(b'["0", "1"]', b'["1", "0"]'), SHAPE),
        (GOOD.replace(b'["0", "0.5", "1"]', b'["0", "0.5", "1", "2"]'), SHAPE),
        (
            GOOD.replace(b'["0", "1"]', b'["one", "two"]').replace(
                b'["0", "0.5", "1"]', b'["one", "0.5", "two"]'
            ),
            SHAPE,
        ),
        (GOOD.replace(b'"1"', b'"Infinity"'), SHAPE),
        (SOURCE.replace(b"ok", b"[ok]"), SHAPE),
        (SOURCE.replace(b"ok", b"!!float NaN"), SHAPE),
        (SOURCE.replace(b"ok", b".nan"), SHAPE),
        (SOURCE.replace(b"[test_public]", b"[test_public, test_public]"), CHAIN),
        (SOURCE.replace(b"}", b", kind: PRIVATE}"), CHAIN),
        (SOURCE.replace(b"}", b", range: [ok]}"), CHAIN),
        (SOURCE.replace(b"}", b", sweep: [ok]}"), CHAIN),
        (b"s4_t12_fit: {}", METADATA),
    ],
)
def test_closed_refusal(body, reason):
    with pytest.raises(ManifestError, match=f"^{reason}$") as caught:
        validate_manifest(body, (anchor(),))
    assert caught.value.args == (reason,)
    assert caught.value.__cause__ is caught.value.__context__ is None


def test_dial_requires_one_start(monkeypatch):
    assert (
        validate_manifest(LUNCH, ()).parameter("sched.block_lunch_start").value
        == "12:00"
    )
    for dial in ((), (*gate.DIAL, ("weekday_lunch", "weekday", True, (13,)))):
        monkeypatch.setattr(gate, "DIAL", dial)
        with pytest.raises(ManifestError, match=r"^MANIFEST_CONTRACT_PIN$"):
            validate_manifest(LUNCH, ())


def test_duplicate_anchor():
    source = anchor()
    with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$"):
        validate_manifest(SOURCE, (source, source))


def test_anchor_refusal_retains_no_input():
    source = anchor()
    for bad in (
        replace(source, receipt=b'{"unclosed"'),
        replace(source, receipt=source.receipt.decode()),
        replace(source, retrieved_on="invalid-date"),
        replace(source, receipt=b"{}"),
        replace(source, payload=b"wrong"),
    ):
        with pytest.raises(ManifestError, match=r"^MANIFEST_SOURCE_CHAIN$") as caught:
            bad.verify()
        assert caught.value.args == (CHAIN,)
        assert caught.value.__cause__ is caught.value.__context__ is None


def test_dependency_is_a_whole_dotted_key():
    for near in (b"othertest.rate", b"test.rate_limit", b"x.test.rate", b"test.rate.x"):
        body = SOURCE.replace(b"ok", near) + GOOD
        assert (
            validate_manifest(body, (anchor(),)).parameter("test.anchor").value
            == near.decode()
        )
    with pytest.raises(ManifestError, match=r"^MANIFEST_ASSUMED_DEPENDENCY$"):
        validate_manifest(
            SOURCE.replace(b"ok", b'"from (test.rate)"') + GOOD, (anchor(),)
        )
