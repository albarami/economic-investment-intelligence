"""Document 05 §12.5, SYN-49. Half hours are numbered from the service day."""

import re
from decimal import Decimal
from itertools import product
from pathlib import Path

import pytest
import yaml
from custodian.tests.mobility_fixtures import EVENTS, MANIFEST
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.mobility import cube, models
from eii_custodian.mobility import published_rules as rules
from eii_custodian.mobility.home_zone import government_slots
from eii_custodian.mobility.inputs import load_schedule
from eii_custodian.mobility.models import MobilityRefusal

DOCUMENT = Path(__file__).parents[2] / "docs/05_SYNTHETIC_WORLD_AND_SIMULATION.md"
THURSDAY = "weekday"  # Document 05 §12.1 groups Sunday through Thursday.
FRIDAY = "friday"
DOHA = {"inside_doha": True, "permit": False}


def test_t2_doha_windows():
    hours = rules.load_published_rules(MANIFEST)
    for first, last in ((12, 15), (24, 29), (34, 39)):
        for slot in (first - 1, first, last, last + 1):
            barred = slot in (first, last)
            assert rules.lorry_barred(slot, hours, **DOHA) is barred
            assert rules.bus_barred(slot, 26, hours, **DOHA) is barred
            assert not rules.bus_barred(slot, 25, hours, **DOHA)
            assert rules.employer_bus_allowed(slot, hours, returning=True) is not barred
    for slot in (0, 11, 12, 16, 47):
        assert rules.employer_bus_allowed(slot, hours, returning=False) is (slot < 12)
    for exception in ({"permit": True}, {"inside_doha": False}):
        assert not rules.lorry_barred(12, hours, **(DOHA | exception))
        assert not rules.bus_barred(12, 26, hours, **(DOHA | exception))


def test_t2_rail_service_day():
    hours = rules.load_published_rules(MANIFEST)
    # The first two slots of calendar Friday belong to Thursday's metro.
    # A Friday service query at its own midnight has not opened yet.
    for day, season, tram, first, following_end in (
        (THURSDAY, "regular", False, 10, 2),
        (FRIDAY, "regular", False, 18, 2),
        (THURSDAY, "regular", True, 10, 3),
        (FRIDAY, "regular", True, 28, 3),
        (THURSDAY, "ramadan", False, 11, 3),
        (FRIDAY, "ramadan", True, 29, 4),
    ):
        for slot in (0, first - 1, first, 47):
            assert rules.rail_service(day, season, slot, hours, tram=tram) is (
                slot >= first
            )
        for slot in range(following_end + 1):
            assert rules.rail_service(
                day, season, slot, hours, tram=tram, next_day=True
            ) is (slot < following_end)
    # S29 states the Friday metro opening only, and no non-Friday tram times.
    for slot, answer in ((18, False), (19, True), (20, None)):
        assert rules.rail_service(FRIDAY, "ramadan", slot, hours, tram=False) is answer
    assert rules.rail_service(THURSDAY, "ramadan", 11, hours, tram=True) is None


def test_t2_the_homes_step_keeps_the_published_government_hours():
    """home_zone holds S22 and S27 as fixed hours; the settings file says the same."""
    hours = rules.load_published_rules(MANIFEST)
    for day, season, slot in product(
        models.ORDINARY_DAYS, models.SEASONS, range(models.HALF_HOURS)
    ):
        fixed = slot in government_slots(day, season)
        assert rules.government_working(day, season, slot, hours) is fixed


def test_t2_work_and_arrival():
    hours = rules.load_published_rules(MANIFEST)
    for season, arrival, first, last in (
        ("regular", False, 14, 27),
        ("regular", True, 13, 16),
        ("ramadan", False, 18, 27),
    ):
        for slot in (first - 1, first, last, last + 1):
            assert rules.government_working(
                THURSDAY, season, slot, hours, arrival=arrival
            ) is (slot in (first, last))
            assert not rules.government_working(
                FRIDAY, season, slot, hours, arrival=arrival
            )
    assert (
        rules.government_working(THURSDAY, "ramadan", 18, hours, arrival=True) is None
    )
    assert rules.ramadan_private_work_allowed(360, 2160, hours)
    assert not rules.ramadan_private_work_allowed(390, 2160, hours)
    assert not rules.ramadan_private_work_allowed(360, 2190, hours)


def test_t2_outdoor_friday_and_school():
    schedule = rules.load_published_rules(MANIFEST).schedule
    for slot in (19, 20, 30, 31):
        expected = "home" if slot in (20, 30) else "job"
        assert (
            cube.outdoor_work_place("summer", slot, "job", "home", schedule) == expected
        )
        assert (
            cube.outdoor_work_place("regular", slot, "job", "home", schedule) == "job"
        )
    for slot in (22, 23, 25, 26):
        for category, day in (
            ("retail", FRIDAY),
            ("park", FRIDAY),
            ("retail", THURSDAY),
        ):
            closed = day == FRIDAY and category == "retail" and slot in (23, 25)
            assert cube.friday_closure_weight(
                category, day, slot, Decimal(3), schedule
            ) == (0 if closed else 3)
    for slot in (12, 13, 26, 27):
        assert cube.schedule_state("student", THURSDAY, "regular", slot, schedule) == (
            "travel" if slot == 12 else "home" if slot == 27 else "work"
        )
    assert cube.work_window("student", FRIDAY, "regular", schedule) is None


# Independent half-hour lists. Slot 48 starts the following calendar day.
RAIL = {
    # Keys are Ramadan, Friday and tram, in that order.
    (False, False, False): range(10, 50),
    (False, True, False): range(18, 50),
    (False, False, True): range(10, 51),
    (False, True, True): range(28, 51),
    (True, False, False): range(11, 51),
    (True, True, True): range(29, 52),
}


def _check_rail(hours, day, season, slot):
    for tram, following in product((False, True), repeat=2):
        index = slot + 48 if following else slot
        window = RAIL.get((season == "ramadan", day == FRIDAY, tram))
        if window is not None:
            expected = index in window
        elif tram or index > 19:
            expected = None
        else:
            expected = index == 19
        assert (
            rules.rail_service(day, season, slot, hours, tram=tram, next_day=following)
            is expected
        )


def _check_work(hours, day, season, slot):
    schedule = hours.schedule
    ramadan = season == "ramadan"
    weekday = day == THURSDAY
    working = range(18, 28) if ramadan else range(14, 28)
    arrival = None if weekday and ramadan else weekday and slot in range(13, 17)
    assert rules.government_working(day, season, slot, hours) is (
        weekday and slot in working
    )
    assert rules.government_working(day, season, slot, hours, arrival=True) is arrival
    assert rules.ramadan_private_work_allowed(slot * 30, 2160, hours) is (slot <= 12)
    assert rules.ramadan_private_work_allowed(0, slot * 60, hours) is (slot <= 36)
    closed = day == FRIDAY and slot in range(23, 26)
    assert cube.friday_closure_weight("retail", day, slot, Decimal(5), schedule) == (
        0 if closed else 5
    )
    summer_ban = season == "summer" and slot in range(20, 31)
    assert cube.outdoor_work_place(season, slot, "job", "home", schedule) == (
        "home" if summer_ban else "job"
    )
    school = cube.schedule_state("student", day, season, slot, schedule)
    assert (school == "work") is (weekday and slot in range(13, 27))
    for activity in ("office_worker", "shift_worker", "outdoor_worker"):
        on_duty = weekday or (activity != "office_worker" and day == "saturday")
        window = range(14, 26) if ramadan else range(14, 28)
        expected = (
            on_duty
            and slot in window
            and not (activity == "outdoor_worker" and summer_ban)
        )
        assert (
            cube.schedule_state(activity, day, season, slot, schedule) == "work"
        ) is expected


@settings(deadline=None)
@given(st.booleans(), st.booleans(), st.sampled_from((0, 24, 25, 26, 40)))
@example(True, False, 26)
def test_t3_every_half_hour(inside, permit, passengers):
    hours = rules.load_published_rules(MANIFEST)
    profiles = list(
        product(("weekday", FRIDAY, "saturday"), ("regular", "summer", "ramadan"))
    )
    # Events use their base schedules (§12.2), with Ramadan in its own season.
    for event, entry in yaml.safe_load(EVENTS.read_text()).items():
        season = "ramadan" if event == "ramadan_day" else "regular"
        profiles.append((entry["base_day_type"], season))
    for (day, season), slot in product(profiles, range(48)):
        _check_rail(hours, day, season, slot)
        _check_work(hours, day, season, slot)
        blocked = slot in (*range(12, 16), *range(24, 30), *range(34, 40))
        barred = inside and not permit and blocked
        assert (
            rules.lorry_barred(slot, hours, inside_doha=inside, permit=permit) is barred
        )
        assert rules.bus_barred(
            slot, passengers, hours, inside_doha=inside, permit=permit
        ) is (barred and passengers > 25)
        assert rules.employer_bus_allowed(slot, hours, returning=False) is (slot < 12)
        assert rules.employer_bus_allowed(slot, hours, returning=True) is not blocked


def test_t4_cube_reads_the_three_numbers(tmp_path):
    schedule = load_schedule(MANIFEST)
    for name in ("OUTDOOR_BAN_START", "OUTDOOR_BAN_END", "RAMADAN_WORK_MINUTES"):
        assert not hasattr(models, name)
    assert (schedule.outdoor_ban_start, schedule.outdoor_ban_end) == (600, 930)
    assert schedule.ramadan_work_minutes == 360
    assert (
        cube.schedule_state("outdoor_worker", THURSDAY, "regular", 13, schedule)
        == "travel"
    )
    document = yaml.safe_load(MANIFEST.read_text())
    document["sched.outdoor_ban"]["value"] = "10:30 to 15:00"
    document["sched.ramadan_private_daily_hours"]["value"] = 5
    path = tmp_path / "schedule.yaml"
    path.write_text(yaml.safe_dump(document))
    changed = load_schedule(path)
    for slot in (20, 30):
        assert (
            cube.outdoor_work_place("summer", slot, "job", "home", schedule) == "home"
        )
        assert cube.outdoor_work_place("summer", slot, "job", "home", changed) == "job"
    for worker in ("office_worker", "shift_worker", "outdoor_worker"):
        assert cube.work_window(worker, THURSDAY, "ramadan", schedule) == (420, 780)
        assert cube.work_window(worker, THURSDAY, "ramadan", changed) == (420, 720)


def test_t5_valid_anchors():
    hours = rules.load_published_rules(MANIFEST)
    assert hours.ramadan_year == 2026
    assert hours.summer == ((6, 1), (9, 15))


@pytest.mark.parametrize(
    "name,field,value,reason",
    [
        ("government_work", "entry", None, "missing_calibration"),
        ("government_work", "entry", [], "missing_calibration"),
        ("government_work", "duplicate", None, "input_unparsable"),
        ("government_work", "alias", None, "repeated_row"),
        ("government_work", "status", "ASSUMED", "missing_calibration"),
        ("government_work", "value", None, "missing_calibration"),
        ("government_work", "extra", "unexpected", "missing_calibration"),
        ("government_work", "source_ids", None, "missing_provenance"),
        ("government_work", "source_ids", [], "missing_provenance"),
        ("government_work", "source_ids", ["S24"], "missing_provenance"),
        ("government_work", "source_ids", "S22", "missing_provenance"),
        ("government_work", "source_ids", ["S22", "S22"], "missing_provenance"),
        ("friday_closure_minutes", "source_ids", None, "missing_provenance"),
        ("summer_end", "source_ids", None, "missing_provenance"),
        ("summer_end", "value", "1 May", "invalid_window"),
        ("summer_start", "value", "31 June", "missing_calibration"),
        ("summer_start", "value", "² June", "missing_calibration"),
        ("outdoor_ban", "value", "unknown", "missing_calibration"),
        ("outdoor_ban", "value", False, "input_shape"),
        ("outdoor_ban", "value", "10:00 to 25:00", "missing_calibration"),
        ("outdoor_ban", "value", "10:00 to 10:00", "invalid_window"),
        ("outdoor_ban", "value", "10:00 to 09:00", "invalid_window"),
        ("outdoor_ban", "value", "10:00 to 09:00 next day", "invalid_window"),
        ("metro", "value", "05:00 to 01:00", "invalid_window"),
        ("metro", "value", "05:00 to 07:00 next day", "invalid_window"),
        ("metro", "value", "05:00 to 05:00 next day", "invalid_window"),
        ("metro", "value", "05:00 to 01:01 next day", "invalid_clock"),
        ("doha_midday", "value", "07:30 to 15:00", "invalid_window"),
        ("doha_evening", "value", "14:00 to 20:00", "invalid_window"),
        ("doha_bus_passengers_over", "value", 0, "invalid_count"),
        ("doha_bus_passengers_over", "value", -1, "negative_count"),
        ("doha_bus_passengers_over", "value", 2**80, "input_shape"),
        ("ramadan_private_daily_hours", "value", True, "input_shape"),
        ("ramadan_private_daily_hours", "value", 25, "invalid_count"),
        ("ramadan_private_weekly_hours", "value", 169, "invalid_count"),
        ("ramadan_private_weekly_hours", "value", 5, "invalid_count"),
        ("ramadan_rail_year", "value", 2025, "invalid_year"),
        ("ramadan_work_year", "value", 10000, "invalid_count"),
        ("ramadan_work_year", "source_ids", ["S27"], "missing_provenance"),
        ("ramadan_metro_friday_start", "value", 570, "input_shape"),
        ("ramadan_metro_friday_start", "value", "9:30", "invalid_clock"),
        ("friday_closure_minutes", "value", "01:30", "input_shape"),
        ("friday_prayer_start", "status", "ANCHORED", "missing_calibration"),
        ("school_day_start", "source_ids", ["S16"], "missing_calibration"),
        ("school_day_end", "status", None, "missing_calibration"),
    ],
)
def test_t5_one_fault(tmp_path, name, field, value, reason):
    rules.load_published_rules(MANIFEST)
    document = yaml.safe_load(MANIFEST.read_text())
    key = "sched." + name
    extra = ""
    if field == "entry":
        if value is None:
            del document[key]
        else:
            document[key] = value
    elif field in ("duplicate", "alias"):
        second = key.upper() if field == "alias" else key
        extra = yaml.safe_dump({second: document[key]})
    elif value is None:
        del document[key][field]
    else:
        document[key][field] = value
    path = tmp_path / "changed.yaml"
    path.write_text(yaml.safe_dump(document) + extra)
    with pytest.raises(MobilityRefusal, match=f"^{reason}$") as caught:
        rules.load_published_rules(path)
    assert caught.value.args == (reason,)
    assert caught.value.__context__ is caught.value.__cause__ is None


# Rule title, named functions and manifest scalars in the order the row gives them.
# A repeated number in the effect column must resolve through the same entry.
ROWS = (
    (
        "Government working hours",
        (rules.government_working,),
        ("government_work", "government_arrival"),
    ),
    (
        "Friday prayer",
        (cube.friday_closure_weight,),
        ("friday_closure_minutes", "friday_prayer_start"),
    ),
    (
        "Metro Saturday",
        (rules.rail_service,),
        ("metro", "metro_friday", "tram", "tram_friday"),
    ),
    (
        "Outdoor work",
        (cube.outdoor_work_place,),
        ("outdoor_ban", "summer_start", "summer_end"),
    ),
    (
        "Trucks and buses",
        (rules.lorry_barred, rules.bus_barred, rules.employer_bus_allowed),
        ("doha_bus_passengers_over", "doha_morning", "doha_midday", "doha_evening"),
    ),
    (
        "Ramadan 2026:",
        (rules.government_working, rules.ramadan_private_work_allowed),
        (
            "ramadan_work_year",
            "ramadan_government",
            "ramadan_private_daily_hours",
            "ramadan_private_weekly_hours",
        ),
    ),
    (
        "Ramadan 2026 rail",
        (rules.ramadan_rail_service,),
        (
            "ramadan_rail_year",
            "ramadan_metro",
            "ramadan_metro_friday_start",
            "ramadan_tram_friday",
        ),
    ),
    ("School day", (cube.work_window,), ("school_day_start", "school_day_end")),
)
ASSUMED = {"friday_prayer_start", "school_day_start", "school_day_end"}


def _numbers(text):
    # Q21, H3 and SYN-18 are references, not rule parameters.
    return re.findall(
        r"(?<![\w-])(?:[0-9]{2}:[0-9]{2}|[0-9]+ (?:June|September)|[0-9]+)", text
    )


def test_t6_table_names_each_function_number_and_source():
    document = yaml.safe_load(MANIFEST.read_text())
    section = DOCUMENT.read_text().split("### 12.5 Published rules built in", 1)[1]
    section = section.split("| ID | Requirement |", 1)[0]
    lines = [
        line.strip() for line in section.splitlines() if line.strip().startswith("|")
    ]
    assert lines[0] == "| Rule | Effect in the cube | Source |"
    assert len(lines[2:]) == len(ROWS), "published row without a named function"
    for line, (title, functions, names) in zip(lines[2:], ROWS, strict=True):
        rule, effect, source = (column.strip() for column in line.strip("|").split("|"))
        assert rule.startswith(title) and functions and all(map(callable, functions))
        ids = re.findall(r"\[(S[0-9]+)\]", source)
        assert ids
        actual = []
        for name in names:
            key = "sched." + name
            assert key in document, key
            entry = document[key]
            if name in ASSUMED:
                assert entry["status"] == "ASSUMED" and not entry.get("source_ids")
                if name.startswith("school_"):
                    assert ids == ["S16"] and "ASSUMPTION" in source
                else:
                    assert "ASSUMED" in effect
            else:
                assert entry["status"] == "ANCHORED"
                expected = ids
                if name == "ramadan_government":
                    expected = ids[:1]
                elif name.startswith("ramadan_private_"):
                    expected = ids[1:]
                assert entry["source_ids"] == expected, key
            actual.extend(_numbers(str(entry["value"])))
        stated = _numbers(rule + " " + effect)
        if "doha_morning" in names:
            actual.append(_numbers(document["sched.doha_morning"]["value"])[0])
        assert actual == stated, title
