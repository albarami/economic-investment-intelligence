"""Disabled public computations, exercised on invented source-shaped bytes only."""

import json
from dataclasses import replace
from fractions import Fraction

import pytest
import yaml
from custodian.tests.test_year_figures import transit_rows
from custodian.tests.worldgen.test_hotel_figures import (
    CLASSES,
    export_rows,
    hotel_entry,
)
from custodian.tests.worldgen.test_sealed_world_manifest import anchor
from hypothesis import example, given
from hypothesis import strategies as st

from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.worldgen.calibration import computed, public_entries
from eii_custodian.worldgen.calibration.manifest import ManifestError, validate_manifest
from eii_custodian.worldgen.computed_run import run_computed
from eii_custodian.worldgen.sealed import canonical

KEYS = ("mob.hotel_occupancy", "mob.summer_discretionary_proxy")
READY = (
    *KEYS,
    "mob.visitor_share_by_municipality",
    "mob.visitor_month_shape",
    "mob.weekly_hours_by_activity",
    "mob.split_anchor.population_age_sex",
    "weather.hourly_profile_by_season",
    "mob.hourly_shape_by_category",
    "mob.split_anchor.visitor_arrivals",
)
SOURCES = ("hotel_segment", "transit_monthly")
MARKS = ("S36", "S15")
UNITS = (
    "occupied room-nights per available room-night",
    "July and August monthly mean per annual monthly mean",
)
REVIEWED = json.dumps(sorted(CLASSES)).encode()


def files_for(index):
    entry = (
        hotel_entry()
        if index == 0
        else next(row for row in load_registry() if row.key == "transit_monthly")
    )
    body = json.dumps(export_rows() if index == 0 else transit_rows()).encode()
    source = replace(anchor(SOURCES[index]), payload=body, sha256=sha256_hex(body))
    return ((entry, source),)


def manifest_for(index):
    # Independent expected metadata: swapping the declared sources must refuse.
    row = {
        "status": "ANCHORED",
        "computed_by": ("mean_hotel_occupancy", "summer_rider_ratio")[index],
        "computed_version": "v1",
        "source_keys": [SOURCES[index]],
        "source_ids": [MARKS[index]],
        "unit": UNITS[index],
        "rule": "Compute the invented source-shaped example.",
    }
    return yaml.safe_dump({KEYS[index]: row}).encode()


def test_closed_rows():
    rows = public_entries.PUBLIC_ENTRIES
    assert type(rows) is tuple
    assert tuple(row.key for row in rows) == READY
    assert tuple(row.computed_by for row in rows) == (
        "mean_hotel_occupancy",
        "summer_rider_ratio",
        "municipal_hotel_shares",
        "museum_month_shape",
        "weekly_hours_by_section",
        "population_by_age_and_sex",
        "hourly_weather_by_season",
        "pool_venue_shapes",
        "visitor_arrivals",
    )
    assert tuple(row.function for row in rows) == (
        public_entries.hotel_occupancy,
        public_entries.summer_discretionary_proxy,
        public_entries.hotel_share_by_municipality,
        public_entries.visitor_month_shape,
        public_entries.weekly_hours_by_section,
        public_entries.population_by_age_and_sex,
        public_entries.hourly_weather_by_season,
        public_entries.hourly_shape_by_category,
        public_entries.visitor_arrivals,
    )
    for index, row in enumerate(rows[:2]):
        assert row.version == "v1"
        assert row.source_keys == (SOURCES[index],)
        assert row.source_ids == (MARKS[index],)
        assert row.unit == UNITS[index]
        assert row.result == "number"
        assert row.needs_complete_years is False
    share = rows[2]
    assert share.version == "v1"
    assert share.source_keys == ("hotels_muni",)
    assert share.source_ids == ("S39",)
    assert share.unit == (
        "share of facilities (hotels and hotel apartments), not rooms or guests"
    )
    assert share.result[0] == "municipality_code"
    assert share.needs_complete_years is False
    months = rows[3]
    assert months.version == "v1"
    assert months.source_keys == ("visits_museum",)
    assert months.source_ids == ("S37",)
    assert months.unit == "share of the visits of a year"
    assert months.result[0] == "month"
    assert months.needs_complete_years is True
    hours = rows[4]
    assert hours.version == "v1"
    assert hours.source_keys == ("work_hours_act",)
    assert hours.source_ids == ("S14",)
    assert hours.unit == "average actual hours in a week for each employed person"
    assert hours.result[0] == "isic_section"
    assert hours.needs_complete_years is False


@pytest.mark.parametrize("index", [0, 1])
def test_invented_manifest_accepts_explicit_table(index):
    result = validate_manifest(
        manifest_for(index), (anchor(SOURCES[index]),), public_entries.PUBLIC_ENTRIES
    )
    assert len(result.computed_entries) == 1
    assert result.computed_entries[0].key == KEYS[index]
    assert result.computed_entries[0].complete_years == ()
    assert result.parameters == ()


@pytest.mark.parametrize("index", [0, 1])
def test_entries_remain_off_and_default_manifest_refuses(index):
    assert computed.COMPUTED == ()
    with pytest.raises(ManifestError, match=r"^MANIFEST_SHAPE$"):
        validate_manifest(manifest_for(index), (anchor(SOURCES[index]),))


@pytest.mark.parametrize(
    "index,expected", [(0, Fraction(98, 331)), (1, Fraction(15, 13))]
)
def test_exact_number(index, expected):
    # Hotel: (11*(2+20)+150)/(11*(2+100)+202) = 392/1324 = 98/331.
    # Metro: ((7+8)/2)/((1+2+...+12)/12) = (15/2)/(78/12) = 15/13.
    result = public_entries.PUBLIC_ENTRIES[index].function(
        files_for(index), (), REVIEWED if index == 0 else None
    )
    assert type(result) is Fraction
    assert result == expected


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("count", [0, 2])
def test_number_of_files(index, count):
    with pytest.raises(ValueError, match=r"^public_files$"):
        public_entries.PUBLIC_ENTRIES[index].function(
            files_for(index) * count, (), REVIEWED if index == 0 else None
        )


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("files", [None, [], (None,), ((None, None),), ((),)])
def test_file_shape(index, files):
    with pytest.raises(ValueError, match=r"^public_files$"):
        public_entries.PUBLIC_ENTRIES[index].function(
            files, (), REVIEWED if index == 0 else None
        )


@pytest.mark.parametrize("index", [0, 1])
def test_file_pair_has_exactly_two_members(index):
    pair = (*files_for(index)[0], "SYN-extra")
    with pytest.raises((ValueError, TypeError)) as caught:
        public_entries.PUBLIC_ENTRIES[index].function(
            (pair,), (), REVIEWED if index == 0 else None
        )
    assert type(caught.value) is ValueError
    assert caught.value.args == ("public_files",)


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("years", [(2031,), [], None])
def test_years_refused(index, years):
    with pytest.raises(ValueError, match=r"^public_years$"):
        public_entries.PUBLIC_ENTRIES[index].function(
            files_for(index), years, REVIEWED if index == 0 else None
        )


def test_reviewed_classes_are_not_inferred_from_rows():
    reviewed = json.dumps(["SYN-small"]).encode()
    with pytest.raises(ValueError, match=r"^public_computation$"):
        public_entries.hotel_occupancy(files_for(0), (), reviewed)


@pytest.mark.parametrize(
    "reviewed",
    [
        None,
        REVIEWED.decode(),
        b"[]",
        b"{}",
        b"[null]",
        b"[1]",
        b"[true]",
        b'[""]',
        b'[" "]',
        json.dumps([*sorted(CLASSES), sorted(CLASSES)[0]]).encode(),
        b"[",
        b"[\xff]",
        b"[NaN]",
        b"[" * 2000 + b"]" * 2000,
    ],
    ids=[
        "missing",
        "text",
        "empty",
        "object",
        "null",
        "integer",
        "boolean",
        "blank",
        "whitespace",
        "duplicate",
        "json",
        "encoding",
        "nonfinite",
        "deep",
    ],
)
def test_reviewed_list_form(reviewed):
    with pytest.raises(ValueError, match=r"^public_reviewed$") as caught:
        public_entries.hotel_occupancy(files_for(0), (), reviewed)
    assert caught.value.__cause__ is caught.value.__context__ is None


@pytest.mark.parametrize("reviewed", [REVIEWED, b"[]", b"", "SYN-list"])
def test_riders_refuse_unneeded_reviewed_list(reviewed):
    with pytest.raises(ValueError, match=r"^public_reviewed$"):
        public_entries.summer_discretionary_proxy(files_for(1), (), reviewed)


@pytest.mark.parametrize("index", [0, 1])
def test_anchor_hash_is_used(index):
    ((entry, source),) = files_for(index)
    with pytest.raises(ValueError, match=r"^public_computation$"):
        public_entries.PUBLIC_ENTRIES[index].function(
            ((entry, replace(source, sha256="cd" * 32)),),
            (),
            REVIEWED if index == 0 else None,
        )


@pytest.mark.parametrize("index", [0, 1])
def test_function_refusal_is_value_free(index, monkeypatch):
    def refuse(*args):
        raise ValueError("SYN-private-label 392 1324")

    monkeypatch.setattr(
        public_entries, ("mean_hotel_occupancy", "summer_rider_ratio")[index], refuse
    )
    with pytest.raises(ValueError, match=r"^public_computation$") as caught:
        public_entries.PUBLIC_ENTRIES[index].function(
            files_for(index), (), REVIEWED if index == 0 else None
        )
    assert caught.value.args == ("public_computation",)
    assert repr(caught.value) == "ValueError('public_computation')"
    assert caught.value.__cause__ is caught.value.__context__ is None


@given(
    st.lists(
        st.text(alphabet="abcXYZ-أ", min_size=1, max_size=12),
        min_size=1,
        max_size=6,
        unique=True,
    )
)
@example(["SYN-small", "SYN-large"])
def test_generated_reviewed_class_names_are_exact_and_duplicates_refuse(labels):
    rows = [dict(row, segment=label) for row in export_rows()[::2] for label in labels]
    ((entry, source),) = files_for(0)
    body = json.dumps(rows).encode()
    files = ((entry, replace(source, payload=body, sha256=sha256_hex(body))),)
    assert public_entries.hotel_occupancy(
        files, (), json.dumps(labels).encode()
    ) == Fraction(11, 12)
    with pytest.raises(ValueError, match=r"^public_reviewed$"):
        public_entries.hotel_occupancy(
            files, (), json.dumps([*labels, labels[0]]).encode()
        )


@pytest.mark.parametrize("index", [0, 1])
@pytest.mark.parametrize("place", [0, 1])
def test_each_member_of_the_pair_has_its_own_type(index, place):
    pair = list(files_for(index)[0])
    pair[place] = "SYN-other"
    with pytest.raises(ValueError, match=r"^public_files$"):
        public_entries.PUBLIC_ENTRIES[index].function(
            (tuple(pair),), (), REVIEWED if index == 0 else None
        )


def test_a_reviewed_class_with_spaces_around_it_is_another_class():
    reviewed = json.dumps([f" {label} " for label in sorted(CLASSES)]).encode()
    with pytest.raises(ValueError, match=r"^public_computation$"):
        public_entries.hotel_occupancy(files_for(0), (), reviewed)


def bound_files():
    """Each invented file with the name, publisher and title of its entry."""
    files = []
    for index in (0, 1):
        ((entry, source),) = files_for(index)
        fields = {
            "source_id": entry.source_id,
            "file_key": entry.key,
            "publisher": entry.publisher,
            "dataset": entry.title_en,
            "url": source.url,
            "licence": source.licence,
            "retrieved_on": source.retrieved_on,
            "sha256": source.sha256,
        }
        files.append((entry, replace(source, **fields, receipt=canonical(fields))))
    return tuple(files)


def test_both_entries_run_through_the_runner_when_the_table_is_handed_in():
    files = bound_files()
    manifest = validate_manifest(
        manifest_for(0) + manifest_for(1),
        tuple(source for _, source in files),
        public_entries.PUBLIC_ENTRIES,
    )
    results = run_computed(
        manifest,
        files[::-1],
        {"mean_hotel_occupancy": REVIEWED},
        public_entries.PUBLIC_ENTRIES,
    )
    assert [item.value for item in results] == [Fraction(98, 331), Fraction(15, 13)]
    assert [item.record.key for item in results] == list(KEYS)
    assert [item.record.unit for item in results] == list(UNITS)
    assert [item.record.sources for item in results] == [
        (source,) for _, source in files
    ]
    assert results[0].record.reviewed_list_sha256 == sha256_hex(REVIEWED)
    assert results[1].record.reviewed_list_sha256 == "absent"
