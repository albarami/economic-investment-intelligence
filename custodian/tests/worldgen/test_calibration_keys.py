"""S4-T07, SYN-02: every key of the starting table has an entry or a stated reason."""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.test_mobility_settings_named import UNWRITTEN
from custodian.tests.worldgen import calibration_table
from custodian.tests.worldgen.calibration_table import (
    NOT_BUILT,
    READ_ELSEWHERE,
    RETIRED,
    TABLE_HEADING,
    Where,
    check_keys,
    keys_of,
    matches,
    resolve,
    table_rows,
)
from custodian.tests.worldgen.test_wage_realism_keys import NOT_CARRIED
from hypothesis import given, settings
from hypothesis import strategies as st

ROOT = repository_root(Path(__file__))
DOCUMENT = ROOT / "docs/05_SYNTHETIC_WORLD_AND_SIMULATION.md"
MANIFEST = ROOT / "custodian/worldgen/calibration_manifest.yaml"
PREFIXES = (
    "pop",
    "emp",
    "wage",
    "res",
    "feed",
    "mob",
    "sched",
    "event",
    "weather",
    "name",
)
WITH_ENTRIES = ("pop", "emp", "wage", "res", "feed", "mob", "sched", "weather")
RULE = "|---|---|---|---|\n"
NEXT_SECTION = "\n## 4. The frame\n"
FRAMES = ("| {}", "|{}", "|  {}", "|\t{}", "  | {}", "{}", "| **{}**")

_PEOPLE = (
    "people_table of worldgen/residence/people.py takes it from its caller "
    "(PeopleInputs.{}); no reader and no entry gives it"
)
_REGISTER = "the establishments are those of the public register"
_ADDRESS = "the address type is the register's own; no value is read"
_ENTITY = "a legal entity is the register's main registration with its branches"
_GROUP = "no group links two real companies"
_DATES = "openings and closures are the register's own dates"
_DEPLOYED = (
    "no code reads it; whether the real records carry the deployed flag is "
    "open (document 05 Q20) and is settled in this task"
)
_CONFIGURED = "load_events reads it from the open event configuration"
_LOAD = (
    "the movement request takes it typed (EventNumbers) and refuses without "
    "it; load_split_rule refuses an event key in the manifest"
)
_EVENT_LOAD = ("attendance", "start", "end", "arrival_slots", "departure_slots")
# The members of the family row, as section 12.7 of the document names them.
FAMILIES = {
    "event.national_day.*": tuple(
        f"event.national_day.{part}"
        for part in ("base_day_type", "trip_factor", *_EVENT_LOAD)
    ),
    "event.match_day.*": tuple(
        f"event.match_day.{part}" for part in ("base_day_type", *_EVENT_LOAD)
    ),
}
# Each key of the table without an entry: its state, the place that proves it, why.
# The wage and the movement keys stand in the lists of their own tests.
WAITING = {
    "pop.employed_total": Where(NOT_BUILT, "S4-T03", _PEOPLE.format("employed")),
    "pop.zone_share_2020": Where(
        NOT_BUILT, "S4-T03", _PEOPLE.format("population_2020")
    ),
    "pop.zone_scaling_exponent": Where(NOT_BUILT, "S4-T03", _PEOPLE.format("exponent")),
    "pop.within_zone_shape": Where(
        NOT_BUILT,
        "S4-T03",
        "no code reads the constrained grid; decision 0243 item 5 says that "
        "its reader does not exist yet",
    ),
    "pop.sector_by_zone": Where(NOT_BUILT, "S4-T03", _PEOPLE.format("sectors_2020")),
    "pop.mixed_sector_coverage": Where(
        RETIRED, "0023 item 12", "no employment outside the private sector"
    ),
    "emp.size_class_shares": Where(
        RETIRED, "0022 item 2", "the totals by size band follow the calibration table"
    ),
    "emp.municipal_share_census_2015": Where(RETIRED, "0022 item 1", _REGISTER),
    "emp.municipal_share_licences_2025": Where(RETIRED, "0022 item 1", _REGISTER),
    "emp.municipal_share_census_weight": Where(RETIRED, "0022 item 1", _REGISTER),
    "emp.growth_2020_2025": Where(RETIRED, "0022 item 1", _REGISTER),
    "emp.activity_mix": Where(RETIRED, "0022 item 1", _REGISTER),
    "emp.activity_isic": Where(
        READ_ELSEWHERE,
        "eii_custodian.publicdata.review.activity:build_spine",
        "the activity spine of the public pack, with its not_mappable statuses",
    ),
    "emp.address_own_premises_share": Where(RETIRED, "0023 item 12", _ADDRESS),
    "emp.address_office_tower_share": Where(RETIRED, "0023 item 12", _ADDRESS),
    "emp.address_shared_centre_share": Where(RETIRED, "0023 item 12", _ADDRESS),
    "emp.deployed_share.construction": Where(NOT_BUILT, "S4-T02", _DEPLOYED),
    "emp.deployed_share.cleaning": Where(NOT_BUILT, "S4-T02", _DEPLOYED),
    "emp.deployed_share.security": Where(NOT_BUILT, "S4-T02", _DEPLOYED),
    "emp.deployed_share.logistics": Where(NOT_BUILT, "S4-T02", _DEPLOYED),
    "emp.deployed_share.other": Where(NOT_BUILT, "S4-T02", _DEPLOYED),
    "emp.multi_establishment_share": Where(RETIRED, "0023 item 12", _ENTITY),
    "emp.establishments_per_multi_entity": Where(RETIRED, "0023 item 12", _ENTITY),
    "emp.group_share": Where(RETIRED, "0023 item 12", _GROUP),
    "emp.legal_entities_per_group": Where(RETIRED, "0023 item 12", _GROUP),
    "emp.monthly_open_rate": Where(RETIRED, "0023 item 12", _DATES),
    "emp.monthly_close_rate": Where(RETIRED, "0023 item 12", _DATES),
    "event.national_day.base_day_type": Where(
        READ_ELSEWHERE, "eii_custodian.mobility.inputs:load_events", _CONFIGURED
    ),
    "event.national_day.trip_factor": Where(
        NOT_BUILT,
        "S4-T07",
        "the movement request takes it typed (Calibration."
        "national_day_trip_factor) and refuses without it",
    ),
    **{
        f"event.national_day.{part}": Where(NOT_BUILT, "S4-T07", _LOAD)
        for part in _EVENT_LOAD
    },
    "event.match_day.base_day_type": Where(
        READ_ELSEWHERE, "eii_custodian.mobility.inputs:load_events", _CONFIGURED
    ),
    **{
        f"event.match_day.{part}": Where(NOT_BUILT, "S4-T07", _LOAD)
        for part in _EVENT_LOAD
    },
    "name.min_edit_distance": Where(
        NOT_BUILT,
        "S4-T07",
        "worldgen/build.py and worldgen/register/labels.py read it from the "
        "manifest and refuse without it, and load_split_rule of the movement "
        "refuses a manifest that holds it",
    ),
}
# Each entry of the manifest that no row of the table names, with what brought it.
_PART_A = "eii_custodian.worldgen.employment.inputs:read_parameters"
_RULES = "eii_custodian.mobility.published_rules:load_published_rules"
BROUGHT = {
    "emp.financial_centre_jobs": _PART_A,
    "emp.pooled_spread": _PART_A,
    "emp.input_activity_mix": _PART_A,
    "sched.government_arrival": _RULES,
    "sched.government_work": _RULES,
    "sched.metro": _RULES,
    "sched.metro_friday": _RULES,
    "sched.tram": _RULES,
    "sched.tram_friday": _RULES,
    "sched.outdoor_ban": _RULES,
    "sched.doha_bus_passengers_over": _RULES,
    "sched.doha_morning": _RULES,
    "sched.doha_midday": _RULES,
    "sched.doha_evening": _RULES,
    "sched.ramadan_work_year": _RULES,
    "sched.ramadan_government": _RULES,
    "sched.ramadan_private_daily_hours": _RULES,
    "sched.ramadan_private_weekly_hours": _RULES,
    "sched.ramadan_rail_year": _RULES,
    "sched.ramadan_metro": _RULES,
    "sched.ramadan_metro_friday_start": _RULES,
    "sched.ramadan_tram_friday": _RULES,
}
BORROWED = frozenset(NOT_CARRIED) | frozenset(UNWRITTEN)


@cache
def document() -> str:
    return DOCUMENT.read_text(encoding="utf-8")


def loaded() -> dict:
    return yaml.safe_load(MANIFEST.read_bytes())


def check(text: str | None = None, raw: dict | None = None, **lists) -> None:
    """The real table, manifest and lists, less whatever a case changes."""
    given_lists = {
        "waiting": WAITING,
        "borrowed": BORROWED,
        "brought": BROUGHT,
        "families": FAMILIES,
        **lists,
    }
    check_keys(
        document() if text is None else text,
        loaded() if raw is None else raw,
        **given_lists,
    )


def with_row(text: str, row: str) -> str:
    """The text with one more row, written first in the table of section 3.1."""
    at = text.index(RULE, text.index(TABLE_HEADING)) + len(RULE)
    return text[:at] + row + "\n" + text[at:]


def new_row(first_cell: str) -> str:
    return f"| {first_cell} | ASSUMED | 1 (0 to 2; sweep 0/1/2) | invented |"


def first_row(prefix: str) -> str:
    """The first row of the real table whose first key has this prefix."""
    return next(
        line for line in document().splitlines() if line.startswith(f"| `{prefix}.")
    )


def key_text(row: str) -> str:
    return row.split("|")[1].replace("`", "").strip()


def refusal(message: str):
    return pytest.raises(AssertionError, match=re.escape(message))


def test_t1_the_real_table_and_manifest_pass_with_the_two_lists() -> None:
    check()
    plain, patterns = keys_of(table_rows(document()))
    assert patterns == set(FAMILIES)
    assert len(table_rows(document())) == len(plain) + 1
    assert {key.split(".")[0] for key in plain | patterns} == set(PREFIXES)
    carried = {key.split(".")[0] for key in loaded() if key in plain}
    assert carried == set(WITH_ENTRIES)


def test_t1_the_lists_hold_one_reason_for_each_key_and_copy_none() -> None:
    assert not set(WAITING) & BORROWED
    assert not [key for key in WAITING if key.startswith(("wage.", "mob."))]
    assert {where.state for where in WAITING.values()} == {
        READ_ELSEWHERE,
        RETIRED,
        NOT_BUILT,
    }
    for pattern, named in FAMILIES.items():
        assert [name for name in named if not matches(pattern, name)] == []
    members = {name for named in FAMILIES.values() for name in named}
    assert members == {key for key in WAITING if key.startswith("event.")}
    for name in sorted(members):
        part = name.rsplit(".", 1)[1]
        written = f"`{name}`" in document() or f"`event.<day>.{part}`" in document()
        assert written, f"section 12.7 does not name {name}"


@pytest.mark.parametrize("prefix", PREFIXES)
def test_t2_a_new_row_is_named(prefix: str) -> None:
    key = f"{prefix}.invented_setting"
    with refusal(f"no entry and no reason: ['{key}']"):
        check(with_row(document(), new_row(f"`{key}`")))
    check(with_row(document(), new_row(f"`{key}`")), {**loaded(), key: {}})


@pytest.mark.parametrize("prefix", WITH_ENTRIES)
def test_t2_an_entry_taken_out_is_named(prefix: str) -> None:
    raw = loaded()
    plain, _patterns = keys_of(table_rows(document()))
    key = next(key for key in raw if key.startswith(f"{prefix}.") and key in plain)
    raw.pop(key)
    with refusal(f"no entry and no reason: ['{key}']"):
        check(raw=raw)


@pytest.mark.parametrize(
    "key",
    [
        "pop.employed_total",
        "emp.activity_isic",
        "name.min_edit_distance",
        "event.match_day.attendance",
        "wage.heap_below",
        "mob.range_multiple",
    ],
)
def test_t3_a_listed_key_that_gains_an_entry_refuses(key: str) -> None:
    raw = loaded()
    with refusal(f"listed, and it has an entry: ['{key}']"):
        check(raw={**raw, key: raw["pop.housing_split_drift"]})


@pytest.mark.parametrize(
    "key", ["pop.employed_total", "name.min_edit_distance", "wage.heap_below"]
)
def test_t3_a_listed_key_that_leaves_the_table_refuses(key: str) -> None:
    row = next(line for line in document().splitlines() if f"| `{key}` |" in line)
    assert document().count(row + "\n") == 1
    with refusal(f"listed, and no row names it: ['{key}']"):
        check(document().replace(row + "\n", ""))


def test_t3_a_key_copied_from_the_list_of_another_test_refuses() -> None:
    for key in ("wage.heap_below", "mob.range_multiple"):
        with refusal(f"copied from another list: ['{key}']"):
            check(waiting={**WAITING, key: Where(NOT_BUILT, "S4-T07", "invented")})


def test_t6_a_reason_for_a_member_that_its_family_does_not_name_refuses() -> None:
    key = "event.match_day.attendance"
    named = tuple(name for name in FAMILIES["event.match_day.*"] if name != key)
    with refusal(f"a member too many of event.match_day.*: ['{key}']"):
        check(families={**FAMILIES, "event.match_day.*": named})


@pytest.mark.parametrize(
    ("place", "message"),
    [
        ("eii_custodian.mobility.inputs:load_no_such_events", "no function"),
        ("eii_custodian.mobility.no_such_module:load_events", "no function"),
        ("json:loads", "no known place"),
    ],
)
def test_t4_a_named_function_that_does_not_exist_refuses(
    place: str, message: str
) -> None:
    key = "event.match_day.base_day_type"
    assert WAITING[key].state == READ_ELSEWHERE
    assert resolve(WAITING[key].place) == "function"
    with refusal(f"{message} {place}"):
        check(waiting={**WAITING, key: WAITING[key]._replace(place=place)})
    with refusal(f"{message} {place}"):
        check(brought={**BROUGHT, "emp.financial_centre_jobs": place})


@pytest.mark.parametrize(
    ("place", "message"),
    [
        ("9999 item 1", "no record"),
        ("0023 item 99", "no item"),
        ("0023", "no known place"),
    ],
)
def test_t4_a_named_record_that_does_not_exist_refuses(
    place: str, message: str
) -> None:
    key = "pop.mixed_sector_coverage"
    assert WAITING[key].state == RETIRED
    assert resolve(WAITING[key].place) == "record"
    with refusal(f"{message} {place}"):
        check(waiting={**WAITING, key: WAITING[key]._replace(place=place)})
    with refusal(f"{message} {place}"):
        check(brought={**BROUGHT, "emp.financial_centre_jobs": place})


@pytest.mark.parametrize(
    "other",
    [
        "inputs:S1_UNWRITTEN",
        "inputs:Path",
        "inputs:read_yaml",
        "models:MobilityRefusal",
    ],
)
def test_t4_a_name_that_is_no_function_of_that_module_refuses(other: str) -> None:
    with refusal(f"no function eii_custodian.mobility.{other}"):
        resolve(f"eii_custodian.mobility.{other}")


def test_t4_a_function_outside_the_repository_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    place = "eii_custodian.mobility.inputs:load_events"
    assert resolve(place) == "function"
    monkeypatch.setattr(calibration_table, "ROOT", tmp_path)
    with refusal(f"no function {place}"):
        resolve(place)


def test_t4_a_named_task_that_does_not_exist_refuses() -> None:
    key = "name.min_edit_distance"
    assert WAITING[key].state == NOT_BUILT
    assert resolve(WAITING[key].place) == "task"
    with refusal("no task S4-T99"):
        check(waiting={**WAITING, key: WAITING[key]._replace(place="S4-T99")})


@pytest.mark.parametrize(
    ("state", "place"),
    [
        (RETIRED, "S4-T07"),
        (NOT_BUILT, "0023 item 12"),
        (READ_ELSEWHERE, "0023 item 12"),
        ("WAITING", "S4-T07"),
    ],
)
def test_t4_a_state_that_its_place_does_not_prove_refuses(
    state: str, place: str
) -> None:
    key = "name.min_edit_distance"
    with refusal(f"{key}: {state} is not proved by {place}"):
        check(waiting={**WAITING, key: Where(state, place, "invented")})


def test_t4_a_reason_without_words_and_a_task_as_bringer_refuse() -> None:
    key = "name.min_edit_distance"
    with refusal(f"{key}: no reason"):
        check(waiting={**WAITING, key: WAITING[key]._replace(why=" ")})
    with refusal("emp.financial_centre_jobs: not brought by S4-T04"):
        check(brought={**BROUGHT, "emp.financial_centre_jobs": "S4-T04"})


def test_t5_an_entry_without_a_row_refuses() -> None:
    raw = loaded()
    more = {**raw, "pop.invented_entry": raw["pop.housing_split_drift"]}
    with refusal("entry without a row: ['pop.invented_entry']"):
        check(raw=more)
    for key in BROUGHT:
        less = {name: place for name, place in BROUGHT.items() if name != key}
        with refusal(f"entry without a row: ['{key}']"):
            check(brought=less)


def test_t5_a_listed_entry_that_is_gone_or_gains_a_row_refuses() -> None:
    raw = loaded()
    key = "emp.pooled_spread"
    with refusal(f"listed entry is gone: ['{key}']"):
        check(raw={name: entry for name, entry in raw.items() if name != key})
    with refusal(f"listed entry has a row: ['{key}']"):
        check(with_row(document(), new_row(f"`{key}`")))


def test_t6_one_member_missing_is_named() -> None:
    for key in ("event.national_day.start", "event.match_day.base_day_type"):
        pattern = key.rsplit(".", 1)[0] + ".*"
        less = {name: where for name, where in WAITING.items() if name != key}
        with refusal(f"member of {pattern} without an entry and a reason: ['{key}']"):
            check(waiting=less)


def test_t6_a_member_too_many_is_named() -> None:
    raw = loaded()
    key = "event.national_day.invented"
    assert matches("event.national_day.*", key)
    with refusal(f"a member too many of event.national_day.*: ['{key}']"):
        check(raw={**raw, key: raw["pop.housing_split_drift"]})
    named = (*FAMILIES["event.match_day.*"], "event.national_day.trip_factor")
    with refusal("no member of event.match_day.*: ['event.national_day.trip_factor']"):
        check(families={**FAMILIES, "event.match_day.*": named})


def test_t6_a_family_matches_one_part_for_each_star_or_named_part() -> None:
    assert matches("event.match_day.*", "event.match_day.start")
    assert matches("event.<day>.start", "event.match_day.start")
    assert not matches("event.match_day.*", "event.match_day")
    assert not matches("event.match_day.*", "event.match_day.start.slot")
    assert not matches("event.match_day.*", "event.national_day.start")
    assert not matches("event.<day>.start", "event.match_day.end")
    assert not matches("event.match_day.*", "event.match_day.")


@pytest.mark.parametrize(
    "first_cell", ["`event.<day>.attendance`", "`res.*`", "`pop.a.*`, `pop.<b>.c`"]
)
def test_t6_a_new_family_row_is_read_and_named(first_cell: str) -> None:
    text = with_row(document(), new_row(first_cell))
    key = first_cell.replace("`", "")
    assert table_rows(text)[key][0] == first_cell
    _plain, patterns = keys_of(table_rows(text))
    assert patterns == set(FAMILIES) | set(key.split(", "))
    with refusal(f"families changed: {sorted(key.split(', '))}"):
        check(text)
    with refusal("families changed: ['event.match_day.*']"):
        check(families={"event.national_day.*": FAMILIES["event.national_day.*"]})


@pytest.mark.parametrize(
    "first_cell",
    [
        "pop municipal total",
        "`pop`",
        "",
        "`event.{day}.attendance`",
        "`pop.one` and `pop.two`",
        "`pop.one`; `pop.two`",
        "`pop.one`,",
        "`Pop.one`",
        "see `pop.one`",
        "`pop.<day`",
        "`pop.<a>b`",
        "`pop.*x`",
        "---",
    ],
)
def test_t7_a_first_cell_that_is_no_key_refuses(first_cell: str) -> None:
    text = with_row(document(), new_row(first_cell))
    line = text.splitlines().index(new_row(first_cell)) + 1
    with refusal(f"first cell is no key in line {line}: {first_cell}"):
        table_rows(text)
    with refusal(f"first cell is no key in line {line}: {first_cell}"):
        check(text)


def test_t7_a_line_without_a_bar_inside_the_table_refuses() -> None:
    text = with_row(document(), "The table goes on below.")
    with refusal("first cell is no key in line"):
        table_rows(text)
    with refusal("form of the row pop.one"):
        table_rows(with_row(document(), "`pop.one`"))
    assert "`pop.one`" not in document()
    assert table_rows(document() + "\n`pop.one`\n") == table_rows(document())


@pytest.mark.parametrize("taken_out", [True, False])
@pytest.mark.parametrize("place", ["fence", "section", "before"])
@pytest.mark.parametrize("prefix", PREFIXES)
def test_t8_a_row_of_any_prefix_outside_the_table_refuses(
    prefix: str, place: str, taken_out: bool
) -> None:
    text, row = document(), first_row(prefix)
    left = text.replace(row + "\n", "") if taken_out else text
    moved = {
        "fence": f"{left}\n```text\n{row}\n```\n",
        "section": left.replace(NEXT_SECTION, f"\n{row}\n{NEXT_SECTION}"),
        "before": left.replace(TABLE_HEADING, f"{row}\n\n{TABLE_HEADING}"),
    }[place]
    assert moved.count(row) == (1 if taken_out else 2)
    with refusal(f"row outside the table {key_text(row)}"):
        table_rows(moved)
    with refusal(f"row outside the table {key_text(row)}"):
        check(moved)


@pytest.mark.parametrize("prefix", PREFIXES)
def test_t8_a_doubled_row_of_any_prefix_refuses(prefix: str) -> None:
    row = first_row(prefix)
    with refusal(f"doubled row {key_text(row).split(', ')[0]}"):
        table_rows(document().replace(row, row + "\n" + row))


def test_t8_a_key_doubled_inside_a_family_cell_refuses() -> None:
    again = new_row("`event.match_day.*`")
    with refusal("doubled row event.match_day.*"):
        table_rows(with_row(document(), again))
    with refusal("doubled row pop.one"):
        table_rows(with_row(document(), new_row("`pop.one`, `pop.one`")))


@pytest.mark.parametrize("prefix", PREFIXES)
def test_t8_a_row_with_another_number_of_cells_refuses(prefix: str) -> None:
    row = first_row(prefix)
    key = key_text(row)
    assert len(table_rows(document())[key]) == 4
    for other in (row + " one more |", row.rsplit("|", 2)[0] + "|"):
        with refusal(f"form of the row {key}"):
            table_rows(document().replace(row, other))


def test_t8_the_one_wider_row_of_the_document_is_named_and_stays_true() -> None:
    key = "pop.mixed_sector_coverage"
    row = next(line for line in document().splitlines() if f"`{key}` |" in line)
    wide = {name for name, cells in table_rows(document()).items() if len(cells) != 4}
    assert wide == {key}
    assert len(table_rows(document())[key]) == 5
    repaired = row.replace(" | former value", "; former value")
    assert repaired != row
    with refusal(f"form of the row {key}"):
        table_rows(document().replace(row, repaired))
    with refusal(f"form of the row {key}"):
        table_rows(document().replace(row, row + " one more |"))


def test_t8_a_missing_heading_refuses() -> None:
    with refusal("heading of the table"):
        table_rows(document().replace(TABLE_HEADING, "### 3.1 Another table"))


def test_t8_a_doubled_heading_refuses() -> None:
    with refusal("heading of the table"):
        table_rows(document() + "\n" + TABLE_HEADING + "\n")


def test_t8_a_missing_head_refuses() -> None:
    text = document()
    renamed = text.replace("| Key | Status |", "| Name | Status |")
    assert renamed != text
    with refusal("head of the table"):
        table_rows(renamed)
    with refusal("head of the table"):
        table_rows(f"{renamed}\n## 99. More\n\n| Key | Status |\n|---|---|\n")


@settings(deadline=None)
@given(
    prefix=st.sampled_from(PREFIXES),
    parts=st.lists(
        st.from_regex(r"[a-z0-9_]{1,8}", fullmatch=True), min_size=1, max_size=3
    ),
    frame=st.sampled_from(FRAMES),
    place=st.sampled_from(("fence", "section")),
)
def test_property_a_row_is_read_inside_the_table_and_refused_outside(
    prefix: str, parts: list[str], frame: str, place: str
) -> None:
    key = f"{prefix}.zz_invented." + ".".join(parts)
    row = frame.format(f"`{key}`") + " | ASSUMED | 1 (0 to 2; sweep 0/1/2) | none |"
    rows = table_rows(with_row(document(), row))
    assert rows[key][1:] == ["ASSUMED", "1 (0 to 2; sweep 0/1/2)", "none"]
    assert set(rows) == set(table_rows(document())) | {key}
    moved = {
        "fence": f"{document()}\n```text\n{row}\n```\n",
        "section": document().replace(NEXT_SECTION, f"\n{row}\n{NEXT_SECTION}"),
    }[place]
    with refusal(f"row outside the table {key}"):
        table_rows(moved)
