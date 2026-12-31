"""Typical hourly weather by season as a computed entry; invented degrees (S4-T07)."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import datetime, timedelta
from decimal import Decimal, localcontext
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.test_sealed_world_manifest import anchor

from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.worldgen.calibration import (
    computed,
    public_entries,
    weather_profiles,
)
from eii_custodian.worldgen.calibration.manifest import validate_manifest
from eii_custodian.worldgen.computed_run import run_computed
from eii_custodian.worldgen.sealed import canonical

ROOT = repository_root(Path(__file__))
MANIFEST = ROOT / "custodian/worldgen/calibration_manifest.yaml"
LINE = "weather.hourly_profile_by_season"
KEY = "weather_openmeteo/2024-2025/point"
REGISTRY = {entry.key: entry for entry in load_registry()}
WINDOW = b'{"end":"15 September","start":"1 June"}'
# Invented: a regular hour h has 10 + h degrees and a summer hour 30 + h.
# The two years hold 731 days: 2 * 107 = 214 of summer and 517 of the rest.
# The days beside the window carry more, so that a moved border moves a mean:
# 1 June and 15 September 10.7 each, (2 * 10.7 + 2 * 10.7) / 214 = 0.2;
# 31 May 51.7, 2 * 51.7 / 517 = 0.2; 16 September 103.4, 2 * 103.4 / 517 = 0.4.
MORE = {(6, 1): 10.7, (9, 15): 10.7, (5, 31): 51.7, (9, 16): 103.4}
EXPECTED = tuple(
    (f"{season} {hour:02d}", Decimal(low) + hour)
    for season, low in (("regular", "10.6"), ("summer", "30.2"))
    for hour in range(24)
)


def table():
    times, degrees = [], []
    now = datetime(2024, 1, 1)
    while now < datetime(2026, 1, 1):
        day = (now.month, now.day)
        low = 30 if (6, 1) <= day <= (9, 15) else 10
        times.append(now.isoformat(timespec="minutes"))
        degrees.append(round(low + now.hour + MORE.get(day, 0), 1))
        now += timedelta(hours=1)
    return {
        "latitude": 25.25,
        "longitude": 51.5,
        "utc_offset_seconds": 10800,
        "timezone": "Asia/Qatar",
        "hourly_units": {"time": "iso8601", "temperature_2m": "°C"},
        "hourly": {"time": times, "temperature_2m": degrees},
    }


BODY = json.dumps(table()).encode()


def files_for(body=BODY, *, digest=None, **changed):
    entry = replace(REGISTRY[KEY], **changed)
    held = replace(
        anchor("weather_openmeteo"),
        publisher=entry.publisher,
        dataset=entry.title_en,
        url=entry.url,
        payload=body,
        sha256=digest or sha256_hex(body),
    )
    fields = ("source_id", "publisher", "dataset", "url", "licence")
    receipt = {
        name: getattr(held, name) for name in (*fields, "retrieved_on", "sha256")
    }
    return ((entry, replace(held, receipt=canonical(receipt))),)


def compute(files=None, years=(), reviewed=WINDOW):
    return weather_profiles.hourly_weather_by_season(
        files_for() if files is None else files, years, reviewed
    )


def refuse(word, **given):
    with pytest.raises(ValueError, match=rf"^{word}$") as caught:
        compute(**given)
    assert caught.value.__context__ is None


def test_w1_the_means_by_hand_with_both_borders_of_the_window():
    assert compute() == EXPECTED


def test_w2_the_window_is_the_handed_one():
    later = dict(compute(reviewed=b'{"end":"15 September","start":"2 June"}'))
    # 1 June leaves the summer: (214 * 30.2 - 2 * 40.7) / 212 degrees at hour 0.
    with localcontext(weather_profiles.DECIMAL_CONTEXT):
        assert later["summer 00"] == Decimal("6381.4") / 212
        assert later["regular 00"] == Decimal("5561.6") / 519


def test_w3_the_caller_context_changes_no_digit():
    body = table()
    body["hourly"]["temperature_2m"][0] += 1
    files = files_for(json.dumps(body).encode())
    held = compute(files)
    with localcontext() as context:
        context.prec = 6
        assert compute(files) == held
    with localcontext(weather_profiles.DECIMAL_CONTEXT):
        assert held[0] == ("regular 00", Decimal("5481.2") / 517)


@pytest.mark.parametrize(
    "change",
    [
        lambda b: b["hourly"]["time"].pop(),
        lambda b: b["hourly"]["temperature_2m"].pop(),
        lambda b: b["hourly"]["temperature_2m"].__setitem__(5, None),
        lambda b: b["hourly"]["temperature_2m"].__setitem__(5, "20.1"),
        lambda b: b["hourly"]["time"].__setitem__(5, "2024-01-01T04:00"),
        lambda b: b["hourly_units"].__setitem__("temperature_2m", "°F"),
        lambda b: b.__setitem__("timezone", "GMT"),
        lambda b: b.__setitem__("utc_offset_seconds", 0),
        lambda b: b.__setitem__("error", True),
        lambda b: b.pop("latitude"),
        lambda b: b.pop("hourly"),
    ],
    ids=(
        "hour-missing value-missing null text hour-twice fahrenheit zone offset "
        "error no-place no-table"
    ).split(),
)
def test_w4_a_file_that_is_not_whole_refuses(change):
    body = table()
    change(body)
    refuse("public_computation", files=files_for(json.dumps(body).encode()))


def test_w5_a_changed_hash_and_a_foreign_form_refuse():
    refuse("public_computation", files=files_for(digest="0" * 63 + "1"))
    twice = BODY[:-1] + b',"timezone":"Asia/Qatar"}'
    not_finite = BODY.replace(b"[10, ", b"[NaN, ", 1)
    assert not_finite != BODY
    for body in (b"[]", b"{}", b"x", twice, not_finite):
        refuse("public_computation", files=files_for(body))


def test_w6_one_file_of_the_registered_period_and_place():
    ((entry, source),) = files_for()
    for files in ((), ((entry, source),) * 2, [(entry, source)], ((entry, 1),), 1):
        refuse("public_files", files=files)
    for changed in (
        {"key": "weather_openmeteo"},
        {"source_id": "transit_monthly"},
        {"period_first": "2025-01-01T00:00"},
        {"period_last": "2025-12-30T23:00"},
        {"variables": ("temperature_2m", "rain")},
        {"point": None},
    ):
        refuse("public_files", files=files_for(**changed))


@pytest.mark.parametrize("years", [(2024, 2025), [], None])
def test_w7_no_years_are_taken(years):
    refuse("public_years", years=years)


@pytest.mark.parametrize(
    "reviewed",
    [
        None,
        "text",
        b"",
        b"[]",
        b'{"start":"1 June"}',
        b'{"end":"15 September","more":"1 May","start":"1 June"}',
        b'{"end":"1 June","start":"15 September"}',
        b'{"end":"31 September","start":"1 June"}',
        b'{"end":"15 September","start":"1 June 2025"}',
        b'{"end":"15 September","start":1}',
    ],
)
def test_w8_the_window_has_one_form(reviewed):
    refuse("public_reviewed", reviewed=reviewed)


def test_w9_the_window_comes_from_two_anchored_entries(tmp_path):
    assert weather_profiles.weather_reviewed_bytes(MANIFEST) == WINDOW
    path = tmp_path / "manifest.yaml"
    rows = {
        f"sched.summer_{name}": {"status": "ANCHORED", "value": day}
        for name, day in (("start", "1 June"), ("end", "15 September"))
    }
    path.write_text(yaml.safe_dump(rows))
    assert weather_profiles.weather_reviewed_bytes(path) == WINDOW
    for change in ("assumed", "absent", "value"):
        held = json.loads(json.dumps(rows))
        if change == "assumed":
            held["sched.summer_end"]["status"] = "ASSUMED"
        elif change == "absent":
            del held["sched.summer_start"]
        else:
            held["sched.summer_start"]["value"] = "summer"
        path.write_text(yaml.safe_dump(held))
        with pytest.raises(ValueError, match=r"^public_reviewed$"):
            weather_profiles.weather_reviewed_bytes(path)
    with pytest.raises(ValueError, match=r"^public_reviewed$"):
        weather_profiles.weather_reviewed_bytes(tmp_path / "none.yaml")


def test_w10_the_row_runs_the_whole_way_and_stays_off():
    table_of = public_entries.PUBLIC_ENTRIES
    row = next(row for row in table_of if row.key == LINE)
    assert row.function is weather_profiles.hourly_weather_by_season
    assert row.file_keys == (KEY,)
    assert row.source_ids == ("S43",)
    assert row.needs_complete_years is False
    assert computed.COMPUTED == ()
    files = files_for()
    manifest = validate_manifest(
        yaml.safe_dump(
            {
                LINE: {
                    "status": "ANCHORED",
                    "computed_by": "hourly_weather_by_season",
                    "computed_version": "v1",
                    "source_keys": ["weather_openmeteo"],
                    "source_ids": ["S43"],
                    "unit": "degrees Celsius",
                    "rule": "Mean of each local hour over the days of a season.",
                }
            }
        ).encode(),
        (files[0][1],),
        table_of,
    )
    reviewed = {"hourly_weather_by_season": WINDOW}
    (result,) = run_computed(manifest, files, reviewed, table_of)
    assert result.value == EXPECTED
    assert result.record.sources[0].sha256 == files[0][1].sha256
    assert result.record.reviewed_list_sha256 == sha256_hex(WINDOW)
