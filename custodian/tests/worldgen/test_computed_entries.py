"""Proposed computed declarations, with invented rows and anchors only."""

import hashlib
import json
from copy import deepcopy
from dataclasses import FrozenInstanceError, replace
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.test_calibration_manifest_gate import DERIVED_WAITING
from custodian.tests.worldgen.test_sealed_world_manifest import GOOD, anchor
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration.computed import COMPUTED, ComputedRow
from eii_custodian.worldgen.calibration.manifest import ManifestError, validate_manifest
from eii_custodian.worldgen.calibration.sweep import sweep_runs

ROOT = repository_root(Path(__file__))
MANIFEST = ROOT / "custodian/worldgen/calibration_manifest.yaml"
SOURCES = (anchor("invented_first"), anchor("invented_second"))
ENTRY = {
    "status": "ANCHORED",
    "computed_by": "invented_method",
    "computed_version": "v1",
    "source_keys": ["invented_first", "invented_second"],
    "source_ids": ["S-test", "S-other"],
    "unit": "people",
    "rule": "Read the invented public files.",
}


def never_called(*args, **kwargs):
    raise AssertionError("validation called a build function")


def row(*, years=False, shape=False):
    return ComputedRow(
        "test.computed",
        "invented_method",
        "v1",
        never_called,
        ("invented_first", "invented_second"),
        ("S-test", "S-other"),
        "people",
        ("invented_index", ("first", "second")) if shape else "number",
        years,
    )


def check(entry=None, *, sources=SOURCES, table=None, extra=None):
    document = {"test.computed": deepcopy(ENTRY if entry is None else entry)}
    document.update(extra or {})
    return validate_manifest(
        yaml.safe_dump(document).encode(),
        sources,
        computed_table=(row(),) if table is None else table,
    )


@pytest.mark.parametrize("shape", [False, True])
@pytest.mark.parametrize("years", [False, True])
def test_computed_is_separate_and_does_not_call_function(shape, years):
    entry = {**ENTRY, "affects": ["test.output"]}
    if years:
        entry["complete_years"] = [2023, 2024]
    declared = row(shape=shape, years=years)
    result = check(entry, table=(declared,), extra=yaml.safe_load(GOOD))
    assert [p.key for p in result.parameters] == ["test.rate"]
    assert len(result.computed_entries) == 1
    computed = result.computed_entries[0]
    assert computed.key == declared.key
    assert computed.computed_by == declared.computed_by
    assert computed.computed_version == declared.version
    assert computed.source_keys == declared.source_keys
    assert computed.source_ids == declared.source_ids
    assert computed.unit == declared.unit
    assert computed.rule == ENTRY["rule"]
    assert computed.affects == ("test.output",)
    assert computed.complete_years == ((2023, 2024) if years else ())
    with pytest.raises(ManifestError, match=r"^MANIFEST_MISSING_KEY$") as caught:
        result.parameter("test.computed")
    assert caught.value.__cause__ is caught.value.__context__ is None
    with pytest.raises(FrozenInstanceError):
        declared.version = "changed"
    with pytest.raises(FrozenInstanceError):
        computed.unit = "changed"
    assert callable(declared.function)


SHAPE_FAULTS = [
    ("literal", {"value": 3}),
    ("null_literal", {"value": None}),
    ("range", {"range": [1, 3]}),
    ("sweep", {"sweep": [1]}),
    ("pinned", {"pinned_to": "weekday_lunch"}),
    ("kind", {"kind": "Public"}),
    ("assumed", {"status": "ASSUMED"}),
    ("rule_missing", {"rule": None}),
    ("rule_empty", {"rule": ""}),
    ("rule_whitespace", {"rule": " "}),
    ("rule_wrong_type", {"rule": []}),
    ("unit_missing", {"unit": None}),
    ("unit_empty", {"unit": ""}),
    ("unit_whitespace", {"unit": " "}),
    ("unit_wrong_type", {"unit": []}),
    ("unit_mismatch", {"unit": "hours"}),
    ("unknown_field", {"unknown": "private-input-sentinel"}),
    ("unknown_name", {"computed_by": "unknown"}),
    ("import_path", {"computed_by": "os.path:join"}),
    ("name_wrong_type", {"computed_by": []}),
    ("name_empty", {"computed_by": ""}),
    ("version_missing", {"computed_version": None}),
    ("version_mismatch", {"computed_version": "v2"}),
    ("version_wrong_type", {"computed_version": []}),
    ("years_unwanted", {"complete_years": [2023]}),
    ("years_unwanted_empty", {"complete_years": []}),
    ("affects_wrong_type", {"affects": "test.output"}),
    ("affects_wrong_item", {"affects": [None]}),
]


def assert_refusal(entry, reason, **kwargs):
    with pytest.raises(ManifestError, match=f"^{reason}$") as caught:
        check(entry, **kwargs)
    assert caught.value.args == (reason,)
    assert caught.value.__cause__ is caught.value.__context__ is None
    assert "private-input-sentinel" not in str(caught.value)


@pytest.mark.parametrize("name,patch", SHAPE_FAULTS, ids=[p[0] for p in SHAPE_FAULTS])
def test_computed_shape_refusals(name, patch):
    entry = {**ENTRY, **patch}
    if name.endswith("missing"):
        entry.pop(next(iter(patch)))
    assert_refusal(entry, "MANIFEST_SHAPE")


def test_name_of_another_entry_refuses():
    other = replace(row(), key="test.other")
    assert_refusal(ENTRY, "MANIFEST_SHAPE", table=(other,))


@pytest.mark.parametrize(
    "years",
    [None, [], [2023, 2023], ["2023"], [True], [2023.5], [0], [10000], "2023", {}],
)
def test_complete_years_required(years):
    entry = dict(ENTRY)
    if years is not None:
        entry["complete_years"] = years
    assert_refusal(entry, "MANIFEST_SHAPE", table=(row(years=True),))


@given(
    st.lists(
        st.integers(min_value=1, max_value=9999), min_size=1, max_size=10, unique=True
    )
)
def test_complete_years_preserve_the_declared_order(years):
    result = check({**ENTRY, "complete_years": years}, table=(row(years=True),))
    assert result.computed_entries[0].complete_years == tuple(years)


@pytest.mark.parametrize("computed", [False, True])
@pytest.mark.parametrize(
    "keys",
    [
        None,
        [],
        ["invented_first", "invented_first"],
        ["invented_first", "unverified"],
        "invented_first",
        [None],
        [{}],
    ],
)
def test_source_key_refusals(computed, keys):
    entry = (
        dict(ENTRY)
        if computed
        else {"status": "ANCHORED", "value": 3, "source_ids": ["S-test"]}
    )
    if keys is None:
        entry.pop("source_keys", None)
    else:
        entry["source_keys"] = keys
    assert_refusal(entry, "MANIFEST_SOURCE_CHAIN")


@pytest.mark.parametrize("computed", [False, True])
def test_keys_are_verified_instead_of_marks(computed):
    entry = dict(ENTRY)
    if not computed:
        entry = {
            "status": "ANCHORED",
            "value": 3,
            "source_ids": ["S-test", "S-other"],
            "source_keys": ENTRY["source_keys"],
        }
    result = check(entry)
    assert bool(result.computed_entries) is computed
    assert_refusal(
        entry, "MANIFEST_SOURCE_CHAIN", sources=(anchor("S-test"), anchor("S-other"))
    )


@pytest.mark.parametrize(
    "field,values",
    [
        (
            "source_keys",
            [[], ["invented_first"], ["invented_second", "invented_first"]],
        ),
        (
            "source_ids",
            [
                [],
                ["S-test"],
                ["S-other", "S-test"],
                ["S-test", "S-test"],
                [None],
                "S-test",
            ],
        ),
    ],
)
def test_computed_sources_match_the_closed_row(field, values):
    for value in values:
        assert_refusal({**ENTRY, field: value}, "MANIFEST_SOURCE_CHAIN")


def test_assumed_entry_cannot_carry_source_keys():
    for keys in ([], ["invented_first"], None):
        body = yaml.safe_load(GOOD)
        body["test.rate"]["source_keys"] = keys
        with pytest.raises(ManifestError, match=r"^MANIFEST_SHAPE$"):
            validate_manifest(yaml.safe_dump(body).encode(), SOURCES)


@pytest.mark.parametrize(
    "field,value", [("computed_version", "v1"), ("complete_years", [2023])]
)
@pytest.mark.parametrize("status", ["ANCHORED", "ASSUMED"])
def test_computed_fields_without_a_name_refuse(field, value, status):
    entry = {"status": status, "value": 3, "range": [3], "sweep": [3], field: value}
    assert_refusal(entry, "MANIFEST_SHAPE")


def test_computed_rule_cannot_name_an_assumed_key():
    assert_refusal(
        {**ENTRY, "rule": "Read (test.rate)."},
        "MANIFEST_ASSUMED_DEPENDENCY",
        extra=yaml.safe_load(GOOD),
    )
    for near in ("othertest.rate", "test.rate_limit", "x.test.rate", "test.rate.x"):
        assert check(
            {**ENTRY, "rule": near}, extra=yaml.safe_load(GOOD)
        ).computed_entries


@pytest.mark.parametrize("rule", [None, "method"])
def test_undeclared_entry_keeps_first_refusal(rule):
    entry = {"status": "ANCHORED"}
    if rule is not None:
        entry["rule"] = rule
    assert_refusal(entry, "MANIFEST_DERIVED_DECLARATION_REQUIRED")


# Read by hand from proposed record 0313 item 10, independent of implementation.
EXPECTED_KEYS = {
    "emp.input_activity_mix": ["lic_active"],
    "pop.coverage_exclusions": ["ref_wps_report"],
    "pop.within_zone_weight_agesex": ["worldpop_qat_agesex"],
    "pop.municipal_total": ["pop_muni"],
    "pop.housing_split": ["census_hh_type_2020"],
    "pop.occupation_by_zone": ["census_zone_occ"],
    "pop.labour_zone_weight": ["census_zone_lab"],
    "wage.minimum": ["ref_min_wage"],
    "mob.expansion_cap": ["ref_expansion_method"],
    "sched.government_work": ["ref_gov_hours"],
    "sched.government_arrival": ["ref_gov_hours"],
    "sched.friday_closure_minutes": ["ref_friday_closure"],
    "sched.metro": ["ref_transit_hours"],
    "sched.metro_friday": ["ref_transit_hours"],
    "sched.tram": ["ref_transit_hours"],
    "sched.tram_friday": ["ref_transit_hours"],
    "sched.summer_start": ["ref_summer_work"],
    "sched.summer_end": ["ref_summer_work"],
    "sched.outdoor_ban": ["ref_summer_work"],
    "sched.doha_bus_passengers_over": ["ref_truck_hours"],
    "sched.doha_morning": ["ref_truck_hours"],
    "sched.doha_midday": ["ref_truck_hours"],
    "sched.doha_evening": ["ref_truck_hours"],
    "sched.ramadan_government": ["ref_ramadan_public_hours"],
    "sched.ramadan_private_daily_hours": ["ref_ramadan_private_hours"],
    "sched.ramadan_private_weekly_hours": ["ref_ramadan_private_hours"],
    "sched.ramadan_work_year": [
        "ref_ramadan_public_hours",
        "ref_ramadan_private_hours",
    ],
    "sched.ramadan_rail_year": ["ref_ramadan_transit_hours"],
    "sched.ramadan_metro": ["ref_ramadan_transit_hours"],
    "sched.ramadan_metro_friday_start": ["ref_ramadan_transit_hours"],
    "sched.ramadan_tram_friday": ["ref_ramadan_transit_hours"],
}


def test_literal_sources_equal_the_hand_written_registry_keys():
    document = yaml.safe_load(MANIFEST.read_bytes())
    literal = {
        key: entry["source_keys"]
        for key, entry in document.items()
        if entry["status"] == "ANCHORED" and "value" in entry
    }
    assert len(literal) == 31
    assert literal == EXPECTED_KEYS
    registry = yaml.safe_load((ROOT / "custodian/publicdata/sources.yaml").read_bytes())
    registered = {entry["source_id"] for entry in registry["sources"]}
    assert {key for keys in literal.values() for key in keys} <= registered


# Decisions 0334 and 0344 wrote these after the two digests below were taken.
WRITTEN_LATER = (
    "mob.guests_per_occupied_room",
    "mob.hourly_shape_min_venues",
    "mob.movement_age_bands",
    "mob.no_vehicle_share",
    "mob.people_per_vehicle",
    "mob.range_multiple",
    "mob.rooms_per_hotel_facility",
    "name.min_edit_distance",
)


def test_parsed_manifest_without_source_keys_is_unchanged_from_base():
    document = yaml.safe_load(MANIFEST.read_bytes())
    for key in WRITTEN_LATER:
        assert document.pop(key)["status"] == "ASSUMED"
    for entry in document.values():
        entry.pop("source_keys", None)
    # Decision 0332 wrote the years of one entry later.
    assert document["mob.visitor_month_shape"].pop("complete_years")
    # One figure of this text was corrected later; nothing else may differ.
    hours = document["mob.weekly_hours_by_activity"]
    assert hours["rule"].count("accommodation and food 47.89,") == 1
    hours["rule"] = hours["rule"].replace("and food 47.89,", "and food 50,")
    body = json.dumps(
        document, sort_keys=True, separators=(",", ":"), ensure_ascii=True
    ).encode()
    assert (
        hashlib.sha256(body).hexdigest()
        == "0df6dd6367fc291df78da0b5dd9a75b6c11a3ac9b67bbe44a725a5a520f7e786"
    )


def test_production_table_is_empty_and_nine_entries_stay_refused():
    assert COMPUTED == ()
    document = yaml.safe_load(MANIFEST.read_bytes())
    undeclared = tuple(
        key
        for key, entry in document.items()
        if entry["status"] == "ANCHORED" and "value" not in entry
    )
    assert set(undeclared) == set(DERIVED_WAITING)
    assert len(undeclared) == 9
    for key in undeclared:
        with pytest.raises(
            ManifestError, match=r"^MANIFEST_DERIVED_DECLARATION_REQUIRED$"
        ):
            validate_manifest(yaml.safe_dump({key: document[key]}).encode(), ())


def test_sweep_runs_equal_the_base():
    document = yaml.safe_load(MANIFEST.read_bytes())
    assumed = {
        key: entry for key, entry in document.items() if entry["status"] == "ASSUMED"
    }
    runs, pinned = sweep_runs(validate_manifest(yaml.safe_dump(assumed).encode(), ()))
    every = [(r.key, r.place, r.value, r.is_default) for r in runs]
    later = [row for row in every if row[0] in WRITTEN_LATER]
    assert [(key, value) for key, _, value, default in later if default] == [
        ("mob.guests_per_occupied_room", "1.4"),
        ("mob.hourly_shape_min_venues", "3"),
        ("mob.movement_age_bands", "six_bands_from_15"),
        ("mob.no_vehicle_share", "0.1"),
        ("mob.people_per_vehicle", "1.5"),
        ("mob.range_multiple", "2"),
        ("mob.rooms_per_hotel_facility", "203"),
        ("name.min_edit_distance", 3),
    ]
    assert len(later) == 22
    rows = [row for row in every if row[0] not in WRITTEN_LATER]
    assert len(rows) == 204
    assert (
        hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode()).hexdigest()
        == "3170c1248edabb9a51ba7a2d989a8349659b6aba7ba4c037ffd8de046faeaed1"
    )
    assert pinned == ("sched.block_evening_start", "sched.block_lunch_start")


@pytest.mark.parametrize("computed", [False, True])
@pytest.mark.parametrize(
    "marks", [None, [], ["S-test", "S-test"], "S-test", [None], ["S-test", ""]]
)
def test_marks_keep_their_shape_check(computed, marks):
    entry = dict(ENTRY)
    if not computed:
        entry.pop("computed_by")
        entry.pop("computed_version")
        entry["value"] = 3
    if marks is None:
        entry.pop("source_ids")
    else:
        entry["source_ids"] = marks
    assert_refusal(entry, "MANIFEST_SOURCE_CHAIN")


def test_null_source_keys_refuse():
    assert_refusal({**ENTRY, "source_keys": None}, "MANIFEST_SOURCE_CHAIN")


@pytest.mark.parametrize("reader", ["employment", "homes", "published_hours"])
def test_existing_readers_admit_anchored_source_keys(reader):
    from eii_custodian.mobility.published_rules import _anchor
    from eii_custodian.worldgen.employment.inputs import _check_entry
    from eii_custodian.worldgen.residence.parameters import _entry

    entry = {
        "status": "ANCHORED",
        "value": "invented",
        "source_ids": ["S-test"],
        "source_keys": ["invented_first"],
    }
    if reader == "employment":
        _check_entry(entry)
    elif reader == "homes":
        assert _entry({"pop.housing_split": entry}, "pop.housing_split") == entry
    else:
        assert (
            _anchor({"sched.government_work": entry}, "government_work", "S-test")
            == "invented"
        )


@pytest.mark.parametrize("reader", ["employment", "homes"])
def test_existing_readers_still_refuse_assumed_source_keys(reader):
    from eii_custodian.worldgen.employment.inputs import WorldRefusal, _check_entry
    from eii_custodian.worldgen.residence.parameters import _entry

    entry = yaml.safe_load(GOOD)["test.rate"]
    entry["source_keys"] = []
    with pytest.raises(WorldRefusal, match=r"^invalid_calibration$"):
        if reader == "employment":
            _check_entry(entry)
        else:
            _entry({"res.wage_sorting": entry}, "res.wage_sorting")
