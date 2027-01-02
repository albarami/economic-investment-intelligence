"""Guards the fix pass added. Expected numbers are hand-computed literals."""

from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import (
    CELL_A,
    CELL_B,
    EVENTS,
    MANIFEST,
    MUNICIPALITY,
    ZONE_A,
    ZONE_B,
    two_zone_request,
)

from eii_custodian.mobility.events import STEPS, _decay, _transfer
from eii_custodian.mobility.inputs import admit_inputs, load_events, load_split_rule
from eii_custodian.mobility.models import (
    AgeCount,
    GenderCount,
    MobilityRefusal,
    NationalityCount,
    PresenceCount,
)
from eii_custodian.mobility.splits import allocate, split_cells


def test_each_cell_uses_its_own_municipality() -> None:
    """Two municipalities keep two vectors. A cell with none is refused."""
    ages = (
        AgeCount("15-24", Decimal("1"), "muni-a"),
        AgeCount("15-24", Decimal("1"), "muni-b"),
    )
    genders = (
        GenderCount("male", Decimal("80"), "muni-a"),
        GenderCount("female", Decimal("20"), "muni-a"),
        GenderCount("male", Decimal("20"), "muni-b"),
        GenderCount("female", Decimal("80"), "muni-b"),
    )
    presence = (
        PresenceCount(CELL_A, "weekday", False, 0, "resident", 10, Decimal("100")),
        PresenceCount(CELL_B, "weekday", False, 0, "resident", 10, Decimal("100")),
    )
    home = {
        (CELL_A, "weekday", False, 0): {
            "resident": {ZONE_A: Decimal("100")},
            "visitor": {},
        },
        (CELL_B, "weekday", False, 0): {
            "resident": {ZONE_B: Decimal("100")},
            "visitor": {},
        },
    }
    margin = (
        NationalityCount(ZONE_A, "group_alpha", Decimal("1")),
        NationalityCount(ZONE_B, "group_alpha", Decimal("1")),
    )
    rows, _flows = split_cells(
        presence,
        (),
        ages,
        genders,
        margin,
        home,
        municipalities={CELL_A: "muni-a", CELL_B: "muni-b"},
    )
    male = {
        row.cell: (row.count, row.panel_devices)
        for row in rows
        if row.split_kind == "gender" and row.split_value == "male"
    }
    assert male[CELL_A] == (Decimal("80.00"), 8)
    assert male[CELL_B] == (Decimal("20.00"), 2)
    mixed = {
        (CELL_A, "weekday", False, 0): {
            "resident": {ZONE_A: Decimal("90"), ZONE_B: Decimal("10")},
            "visitor": {},
        }
    }
    mixed_margin = (
        NationalityCount(ZONE_A, "group_alpha", Decimal("90")),
        NationalityCount(ZONE_A, "group_beta", Decimal("10")),
        NationalityCount(ZONE_B, "group_alpha", Decimal("10")),
        NationalityCount(ZONE_B, "group_beta", Decimal("90")),
    )
    mixed_rows, _flows = split_cells(
        (PresenceCount(CELL_A, "weekday", False, 0, "resident", 10, Decimal("100")),),
        (),
        ages,
        genders,
        mixed_margin,
        mixed,
        municipalities={CELL_A: "muni-a"},
    )
    alpha = next(
        row
        for row in mixed_rows
        if row.split_kind == "nationality_group" and row.split_value == "group_alpha"
    )
    # Weights are 82 and 18. Panel 10 gives devices 8 and 2, so the count is 80.00.
    assert alpha.count == Decimal("80.00")
    assert alpha.panel_devices == 8


def test_split_devices_precede_counts_and_zero_devices_have_no_row() -> None:
    """Panel 1 and weights 1 and 1000 give the large value the only row, count 100."""
    ages = (
        AgeCount("15-24", Decimal("1")),
        AgeCount("25-34", Decimal("1000")),
    )
    genders = (GenderCount("male", Decimal("1")), GenderCount("female", Decimal("1")))
    presence = (
        PresenceCount(CELL_A, "weekday", False, 0, "resident", 1, Decimal("100.00")),
    )
    home = {
        (CELL_A, "weekday", False, 0): {
            "resident": {ZONE_A: Decimal("100")},
            "visitor": {},
        }
    }
    rows, _flows = split_cells(
        presence,
        (),
        ages,
        genders,
        (NationalityCount(ZONE_A, "group_alpha", Decimal("1")),),
        home,
        municipalities={CELL_A: MUNICIPALITY},
    )
    age_rows = tuple(row for row in rows if row.split_kind == "age_band")
    assert len(age_rows) == 1
    assert age_rows[0].split_value == "25-34"
    assert age_rows[0].panel_devices == 1
    assert age_rows[0].count == Decimal("100.00")
    assert all(row.panel_devices > 0 for row in rows)
    parts = allocate(
        Decimal("0.05"),
        (("a", Decimal("1")), ("b", Decimal("1"))),
        Decimal("0.01"),
    )
    assert parts == (("a", Decimal("0.03")), ("b", Decimal("0.02")))


def test_three_event_cells_keep_the_remainder_on_the_last() -> None:
    """100 does not divide by 3. The last cell takes the remainder and the sum is 100."""
    presence = {
        ("national_day", "regular", 40, "visitor", 1, ZONE_A): Decimal("100"),
    }
    _transfer(
        presence, "national_day", 40, "visitor", ZONE_A, 100 * STEPS, (11, 12, 13)
    )
    third = Decimal("33.333333333333")
    first = presence[("national_day", "regular", 40, "visitor", 11, ZONE_A)]
    second = presence[("national_day", "regular", 40, "visitor", 12, ZONE_A)]
    last = presence[("national_day", "regular", 40, "visitor", 13, ZONE_A)]
    assert first == third
    assert second == third
    assert last == Decimal("100") - third - third
    assert first + second + last == Decimal("100")
    assert ("national_day", "regular", 40, "visitor", 1, ZONE_A) not in presence


def test_the_nearest_event_cell_sets_the_decay(tmp_path: Path) -> None:
    """The drive time is the minimum over the event cells. A cell in the zone is zero."""
    inputs = admit_inputs(two_zone_request(tmp_path))
    assert _decay(inputs, ZONE_A, (CELL_A, CELL_B)) == Decimal(1)


def test_manifest_variants_and_the_empty_event_file(tmp_path: Path) -> None:
    """Quoted, upper-case, list and inline keys are refused. An empty event day is refused."""
    base = MANIFEST.read_text(encoding="utf-8")
    assert load_split_rule(MANIFEST) == "simulated_people"
    plants = {
        "quoted": base + '\n"emp.municipal_share_census_weight": 3\n',
        "upper": base + "\nEMP.MUNICIPAL_SHARE_CENSUS_WEIGHT: 3\n",
        "list": base + "\nextra:\n  - emp.municipal_share_census_weight: 3\n",
        "inline": base + "\nx: {emp.municipal_share_census_weight: 3}\n",
    }
    for name, text in plants.items():
        path = tmp_path / f"{name}.yaml"
        path.write_text(text, encoding="utf-8")
        with pytest.raises(MobilityRefusal, match="s1_value_written"):
            load_split_rule(path)
    comment = tmp_path / "comment.yaml"
    comment.write_text(
        "# mob.split_nationality_from_simulated: not a key\n"
        + base.replace("mob.split_nationality_from_simulated", "mob.note", 1),
        encoding="utf-8",
    )
    with pytest.raises(MobilityRefusal, match="missing_calibration"):
        load_split_rule(comment)
    with pytest.raises(MobilityRefusal, match="event_cell_missing"):
        load_events(EVENTS)
    extra = tmp_path / "events.json"
    extra.write_text(
        '{"national_day": {"base_day_type": "friday", "cells": [101]},'
        ' "match_day": {"base_day_type": "weekday", "cells": [101]},'
        ' "ramadan_day": {"base_day_type": "weekday", "cells": [101]},'
        ' "place_key": "x"}',
        encoding="utf-8",
    )
    with pytest.raises(MobilityRefusal, match="venue_attribute"):
        load_events(extra)
