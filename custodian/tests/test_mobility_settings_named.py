"""Document 05 section 3.1 is the oracle for named movement settings (S4-T07)."""

import re
from copy import deepcopy
from dataclasses import dataclass, replace
from datetime import time
from decimal import Decimal
from itertools import pairwise
from pathlib import Path

import pytest
import yaml
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.mobility.inputs import load_split_rule
from eii_custodian.mobility.models import S1_UNWRITTEN, MobilityRefusal
from eii_custodian.mobility.visitors import read_summer_window, visitor_entry_keys
from eii_custodian.worldgen.calibration.computed import COMPUTED

ROOT = Path(__file__).resolve().parents[2]
DOCUMENT = ROOT / "docs/05_SYNTHETIC_WORLD_AND_SIMULATION.md"
MANIFEST = ROOT / "custodian/worldgen/calibration_manifest.yaml"
UNWRITTEN = {
    "mob.rooms_per_hotel_facility": "fixed at slice S1",
    "mob.guests_per_occupied_room": "fixed at slice S1",
    "mob.hourly_shape_min_venues": "range and sweep fixed at slice S1",
    "mob.movement_age_bands": "fixed at slice S1",
    "mob.range_multiple": "fixed at slice S1, before any simulated row is read",
}
SPLIT_KEY = "mob.split_nationality_from_simulated"
SPLIT_VALUE = "simulated_people"
SPLIT_ENTRY = (
    f'"{SPLIT_KEY}":\n'
    "  status: ASSUMED\n"
    f"  value: {SPLIT_VALUE}\n"
    f"  range: [{SPLIT_VALUE}]\n"
    f"  sweep: [{SPLIT_VALUE}]\n"
    "  rule: invented split rule for a test\n"
)


@dataclass(frozen=True)
class Row:
    key: str
    status: str
    value: str
    source: str


def table(text: str) -> dict[str, Row]:
    """Read just the parameter table, stopping at the next section."""
    section = text.split("## 3. The calibration manifest\n", 1)[1]
    section = section.split("## 4. The frame\n", 1)[0]
    rows = {}
    for line in section.splitlines():
        if not line.startswith(("| `mob.", "| `sched.")):
            continue
        key, status, value, source = (part.strip() for part in line.split("|")[1:-1])
        key = key.strip("`")
        assert key not in rows, f"{key}: duplicate document row"
        rows[key] = Row(key, status, value, source)
    assert rows, "movement parameter table missing"
    return rows


ROWS = table(DOCUMENT.read_text())
NUMERIC = re.compile(
    r"(?P<value>[\d.:]+%?) \((?P<low>[\d.:]+%?) to "
    r"(?P<high>[\d.:]+%?); sweep (?P<sweep>[\d.:/]+)\)"
)
ASSUMED = tuple(key for key, row in ROWS.items() if NUMERIC.match(row.value))
ANCHORED = tuple(key for key, row in ROWS.items() if row.status == "ANCHORED")
PINNED = ("sched.block_lunch_start", "sched.block_evening_start")
NEW_ANCHORED = (
    "mob.weekly_hours_by_activity",
    "mob.summer_discretionary_proxy",
    "mob.hourly_shape_by_category",
    "mob.split_anchor.population_age_sex",
    "mob.split_anchor.visitor_arrivals",
    "mob.expansion_cap",
)


def anchored_rule(row: Row) -> str:
    if row.key == "mob.expansion_cap":
        return row.value.split("; ", 1)[1] + "."
    rule = row.value
    if row.key in {
        "mob.weekly_hours_by_activity",
        "mob.split_anchor.population_age_sex",
        "mob.split_anchor.visitor_arrivals",
    }:
        rule += "; " + row.source.split("; ", 1)[1].split(" (SYN-", 1)[0]
    return rule + "; the value is computed at build time from hashed public files."


def quantity(text: str, *, share: bool = False) -> Decimal | time:
    """Shares are fractions; clocks remain times, never decimal hours."""
    if ":" in text:
        return time.fromisoformat(text)
    value = Decimal(text.removesuffix("%"))
    return value / Decimal(100) if share else value


def expected_numbers(row: Row) -> dict:
    match = NUMERIC.match(row.value)
    assert match is not None, f"{row.key}: numeric row missing"
    share = match["value"].endswith("%")
    return {
        "value": quantity(match["value"], share=share),
        "range": [quantity(match[name], share=share) for name in ("low", "high")],
        "sweep": [quantity(item, share=share) for item in match["sweep"].split("/")],
    }


def actual_number(key: str, field: str, value: object) -> Decimal | time:
    assert isinstance(value, str), f"{key}: {field} must be exact text"
    assert "%" not in value, f"{key}: {field} must be a fraction"
    return quantity(value)


def compare_numbers(row: Row, entry: dict) -> None:
    expected = expected_numbers(row)
    assert entry.get("status") == row.status, f"{row.key}: status"
    actual = actual_number(row.key, "value", entry.get("value"))
    assert actual == expected["value"], f"{row.key}: value"
    bounds = entry.get("range")
    if isinstance(bounds, str):
        bounds = bounds.split(" to ")
    assert isinstance(bounds, list) and len(bounds) == 2, f"{row.key}: range shape"
    for index, bound in enumerate(bounds):
        assert actual_number(row.key, "range", bound) == expected["range"][index], (
            f"{row.key}: range[{index}]"
        )
    sweep = entry.get("sweep")
    assert isinstance(sweep, list), f"{row.key}: sweep shape"
    assert [actual_number(row.key, "sweep", item) for item in sweep] == expected[
        "sweep"
    ], f"{row.key}: sweep"


def source_ids(row: Row) -> list[str]:
    ids = re.findall(r"\[(S\d+)\]", row.source)
    if row.source.startswith("as `"):
        return source_ids(ROWS[row.source.split("`")[1]])
    return ids


def compare_source(row: Row, entry: dict) -> None:
    assert entry.get("status") == row.status, f"{row.key}: status"
    assert entry.get("source_ids") == source_ids(row), f"{row.key}: source_ids"


def check_coverage(rows: dict[str, Row], manifest: dict) -> None:
    missing = set(rows) - set(manifest)
    assert missing == set(UNWRITTEN), (
        f"missing entries: {sorted(missing - set(UNWRITTEN))}; "
        f"unexpected entries: {sorted(set(UNWRITTEN) - missing)}"
    )
    for key, row in rows.items():
        if key in manifest:
            assert manifest[key].get("status") == row.status, f"{key}: status"
    for key, reason in UNWRITTEN.items():
        assert reason in rows[key].value, f"{key}: unwritten reason changed"


def check_order(key: str, entry: dict) -> None:
    value = actual_number(key, "value", entry["value"])
    bounds = entry["range"]
    if isinstance(bounds, str):
        bounds = bounds.split(" to ")
    low, high = (actual_number(key, "range", item) for item in bounds)
    sweep = [actual_number(key, "sweep", item) for item in entry["sweep"]]
    assert low <= value <= high, f"{key}: value outside range"
    assert all(low <= item <= high for item in sweep), f"{key}: sweep outside range"
    assert value in sweep, f"{key}: value missing from sweep"
    assert all(a < b for a, b in pairwise(sweep)), f"{key}: sweep not rising"


@pytest.fixture
def manifest() -> dict:
    return yaml.safe_load(MANIFEST.read_text())


@pytest.mark.parametrize("key", ASSUMED)
def test_t1_assumed(key: str, manifest: dict) -> None:
    assert key in manifest, f"{key}: missing entry"
    compare_numbers(ROWS[key], manifest[key])
    check_order(key, manifest[key])


@pytest.mark.parametrize("key", ANCHORED + PINNED)
def test_t2_sourced_and_pinned(key: str, manifest: dict) -> None:
    assert key in manifest, f"{key}: missing entry"
    row, entry = ROWS[key], manifest[key]
    assert entry["status"] == row.status, f"{key}: status"
    if key in PINNED:
        assert entry["value"] == row.value.split(" ")[0], f"{key}: pinned value"
        window = "weekday_lunch" if key.endswith("lunch_start") else "weekday_evening"
        assert window in entry.get("rule", entry.get("pinned_to", "")), f"{key}: pin"
        if key.endswith("lunch_start"):
            assert "release contract" in entry.get("rule", ""), (
                f"{key}: release contract pin"
            )
        assert "range" not in entry and "sweep" not in entry, f"{key}: pin has sweep"
    else:
        compare_source(row, entry)
        if key in NEW_ANCHORED:
            assert entry.get("rule") == anchored_rule(row), f"{key}: rule"
        if key == "mob.expansion_cap":
            assert Decimal(str(entry.get("value"))) == Decimal(
                row.value.split(";")[0]
            ), f"{key}: value"
        elif key == "sched.friday_closure_minutes":
            assert str(entry["value"]) == row.value, f"{key}: value"
        elif key.startswith("sched.summer_"):
            assert entry["value"] == row.value, f"{key}: value"
        else:
            assert "value" not in entry, f"{key}: build-time value must not be pinned"
            assert entry.get("rule"), f"{key}: rule missing"


def test_t3_closed_unwritten_list(manifest: dict) -> None:
    check_coverage(ROWS, manifest)
    appended = [key for key in manifest if key in ROWS and key not in BASE_KEYS]
    ordered = [key for key in appended if key != SPLIT_KEY]
    assert SPLIT_KEY in appended
    assert ordered == [key for key in ROWS if key in ordered], (
        "added entries: table order"
    )


# Existing entries retain their original order and representation.
BASE_KEYS = frozenset(
    {
        "sched.block_morning_start",
        "sched.block_afternoon_start",
        "sched.block_evening_start",
        "sched.block_late_start",
        "sched.school_day_start",
        "sched.school_day_end",
        "sched.friday_prayer_start",
        "sched.friday_closure_minutes",
        "sched.summer_start",
        "sched.summer_end",
        "mob.visitor_month_shape",
        "mob.visitor_share_by_municipality",
        "mob.hotel_occupancy",
    }
)


@pytest.mark.parametrize(
    "fault",
    (
        "value",
        "range[0]",
        "range[1]",
        "sweep",
        "status",
        "source_ids",
        "document status",
    ),
)
def test_t4_changed_field_named(fault: str, manifest: dict) -> None:
    key = (
        "mob.weekly_hours_by_activity"
        if fault in {"source_ids", "document status"}
        else "mob.trip_rate.office_worker"
    )
    assert key in manifest, f"{key}: missing entry for fault {fault}"
    row, entry = ROWS[key], deepcopy(manifest)[key]
    if fault == "document status":
        rows = dict(ROWS)
        rows[key] = replace(row, status="ASSUMED")
        with pytest.raises(AssertionError, match=re.escape(f"{key}: status")):
            check_coverage(rows, manifest)
        return
    if fault == "source_ids":
        compare_source(row, entry)
        entry["source_ids"] = ["S15"]
        check = compare_source
    else:
        compare_numbers(row, entry)
        check = compare_numbers
        if fault.startswith("range"):
            entry["range"][int(fault[6])] = "1.1"
        elif fault == "sweep":
            entry["sweep"] = ["1.0", "2.5"]
        else:
            entry[fault] = "1.6" if fault == "value" else "ANCHORED"
    with pytest.raises(AssertionError, match=re.escape(f"{key}: {fault}")):
        check(row, entry)


@pytest.mark.parametrize(
    "fault",
    (
        "value outside range",
        "value missing from sweep",
        "sweep not rising",
        "sweep outside range",
    ),
)
def test_t5_bad_order_named(fault: str, manifest: dict) -> None:
    key = "mob.trip_rate.office_worker"
    assert key in manifest, f"{key}: missing entry for fault {fault}"
    entry = deepcopy(manifest)[key]
    check_order(key, entry)
    if fault == "value outside range":
        entry["range"][1] = "1.4"
    elif fault == "value missing from sweep":
        entry["sweep"] = ["1.0", "2.5"]
    elif fault == "sweep not rising":
        entry["sweep"] = ["2.5", "1.5", "1.0"]
    else:
        entry["sweep"] = ["1.0", "1.5", "2.6"]
    with pytest.raises(AssertionError, match=re.escape(f"{key}: {fault}")):
        check_order(key, entry)


def test_t6_new_table_row_named() -> None:
    # The counter-case is complete even before the missing manifest entries land.
    manifest = {
        key: {"status": row.status} for key, row in ROWS.items() if key not in UNWRITTEN
    }
    check_coverage(ROWS, manifest)
    text = DOCUMENT.read_text().replace(
        "## 4. The frame\n",
        "| `mob.invented_setting` | ASSUMED | fixed at slice S1 | not sourced |\n\n## 4. The frame\n",
    )
    with pytest.raises(AssertionError, match=re.escape("mob.invented_setting")):
        check_coverage(table(text), manifest)


@pytest.mark.parametrize("key", sorted(S1_UNWRITTEN))
def test_t7_s1_guard_unchanged(key: str, tmp_path: Path) -> None:
    path = tmp_path / "manifest.yaml"
    path.write_text(MANIFEST.read_text() + f'\n"{key}":\n  value: "1"\n')
    with pytest.raises(MobilityRefusal, match="s1_value_written"):
        load_split_rule(path)


def test_readers_keep_existing_answers() -> None:
    assert load_split_rule(MANIFEST) == SPLIT_VALUE
    assert visitor_entry_keys(MANIFEST) == (
        "mob.hotel_occupancy",
        "mob.visitor_month_shape",
        "mob.visitor_share_by_municipality",
        "sched.summer_end",
        "sched.summer_start",
    )
    assert read_summer_window(MANIFEST) == ((6, 1), (9, 15))


def test_split_rule_is_one_assumed_choice(manifest: dict) -> None:
    """The nationality split is one enumerated ASSUMED choice, named in the document."""
    assert SPLIT_KEY not in UNWRITTEN
    entry = manifest[SPLIT_KEY]
    assert entry["status"] == "ASSUMED"
    assert entry["value"] == SPLIT_VALUE
    assert entry["range"] == [SPLIT_VALUE]
    assert entry["sweep"] == [SPLIT_VALUE]
    row = ROWS[SPLIT_KEY]
    assert SPLIT_VALUE in row.value
    assert "only choice" in row.value
    assert "fixed by the task that builds the movement generator" not in row.value
    assert "SYN-89" in row.source
    assert "decision 0023 item 16" in row.source
    assert load_split_rule(MANIFEST) == SPLIT_VALUE
    assert load_split_rule(MANIFEST) != entry["rule"]


def _write_split(path: Path, body: str) -> Path:
    path.write_text(body, encoding="utf-8")
    return path


@pytest.mark.parametrize(
    ("body", "reason", "shown"),
    (
        (
            f"{SPLIT_KEY}: leftover text of the old block\n",
            "missing_calibration",
            "leftover",
        ),
        (
            f'"{SPLIT_KEY}":\n  status: ASSUMED\n  range: [{SPLIT_VALUE}]\n'
            f"  sweep: [{SPLIT_VALUE}]\n",
            "missing_calibration",
            SPLIT_VALUE,
        ),
        (
            SPLIT_ENTRY.replace(f"value: {SPLIT_VALUE}", 'value: ""'),
            "missing_calibration",
            SPLIT_VALUE,
        ),
        (
            SPLIT_ENTRY.replace(f"value: {SPLIT_VALUE}", "value: other_choice"),
            "missing_calibration",
            "other_choice",
        ),
        (
            SPLIT_ENTRY.replace(f"value: {SPLIT_VALUE}", f"value: [{SPLIT_VALUE}]"),
            "missing_calibration",
            SPLIT_VALUE,
        ),
        (
            "left:\n  " + SPLIT_ENTRY.replace("\n", "\n  ").rstrip() + "\n"
            "right:\n  " + SPLIT_ENTRY.replace("\n", "\n  "),
            "repeated_row",
            SPLIT_VALUE,
        ),
        (
            "s4_t04:\n  "
            + f"{SPLIT_KEY}: leftover text of the old block\n"
            + SPLIT_ENTRY,
            "repeated_row",
            "leftover",
        ),
    ),
)
def test_split_rule_refuses_every_other_form(
    tmp_path: Path, body: str, reason: str, shown: str
) -> None:
    good = _write_split(tmp_path / "good.yaml", SPLIT_ENTRY)
    assert load_split_rule(good) == SPLIT_VALUE
    path = _write_split(tmp_path / "manifest.yaml", body)
    with pytest.raises(MobilityRefusal, match=reason) as caught:
        load_split_rule(path)
    assert caught.value.reason == reason
    assert shown not in str(caught.value)
    assert shown not in caught.value.reason


def test_split_rule_reads_the_one_choice_of_an_invented_entry(tmp_path: Path) -> None:
    path = _write_split(tmp_path / "manifest.yaml", SPLIT_ENTRY)
    assert load_split_rule(path) == SPLIT_VALUE


@given(st.integers(min_value=1, max_value=99))
def test_exact_share_scaling(percent: int) -> None:
    fraction = quantity(f"{percent}%", share=True)
    assert fraction * Decimal(100) == Decimal(percent)
    assert quantity(str(fraction)) == fraction


def test_declared_computed_entries_equal_their_closed_rows(manifest: dict) -> None:
    declared = {row.key: row for row in COMPUTED}
    for key, entry in manifest.items():
        if "computed_by" not in entry:
            continue
        assert key in declared
        row = declared[key]
        assert entry["status"] == "ANCHORED"
        assert entry["computed_by"] == row.computed_by
        assert entry["computed_version"] == row.version
        assert entry["source_keys"] == list(row.source_keys)
        assert entry["source_ids"] == list(row.source_ids)
        assert entry["unit"] == row.unit
        assert callable(row.function)
