"""The five assumed settings of decision 0334, read from the real manifest (S4-T07)."""

import inspect
import re
from collections.abc import Callable
from decimal import Decimal
from fractions import Fraction
from math import isqrt
from pathlib import Path

import pytest
import yaml

from eii_custodian.conformance.constants import AGE_BANDS as RELEASED_BANDS
from eii_custodian.mobility import presence_settings, visitors
from eii_custodian.mobility.models import AGE_BANDS, S1_UNWRITTEN, MobilityRefusal
from eii_custodian.mobility.presence_settings import (
    read_age_bands,
    read_min_venues,
    read_range_multiple,
)
from eii_custodian.mobility.visitors import read_room_guest

ROOT = Path(__file__).resolve().parents[2]
MANIFEST = ROOT / "custodian/worldgen/calibration_manifest.yaml"
DOCUMENT = ROOT / "docs/05_SYNTHETIC_WORLD_AND_SIMULATION.md"
ROOMS, GUESTS = "mob.rooms_per_hotel_facility", "mob.guests_per_occupied_room"
VENUES, AGES = "mob.hourly_shape_min_venues", "mob.movement_age_bands"
MULTIPLE = "mob.range_multiple"
WORD = "six_bands_from_15"


def rooms_and_guests(path: Path) -> tuple[Fraction, Fraction]:
    found = read_room_guest(path)
    return found.rooms, found.guests


READER: dict[str, Callable[[Path], object]] = {
    ROOMS: rooms_and_guests,
    GUESTS: rooms_and_guests,
    VENUES: read_min_venues,
    AGES: read_age_bands,
    MULTIPLE: read_range_multiple,
}


def changed(tmp_path: Path, key: str, **fields: object) -> Path:
    """The real manifest with one entry changed, or without it when no field is given."""
    body = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
    if fields:
        body[key] = {**body[key], **fields}
    else:
        del body[key]
    path = tmp_path / "manifest.yaml"
    path.write_text(yaml.safe_dump(body), encoding="utf-8")
    return path


def test_the_five_values_by_hand() -> None:
    # The rooms and the properties of the twelve months, as the record gives them.
    assert round(Fraction(480_153, 2_366)) == 203
    assert rooms_and_guests(MANIFEST) == (Fraction(203), Fraction(7, 5))
    assert read_min_venues(MANIFEST) == 3
    multiple = read_range_multiple(MANIFEST)
    body = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
    each = 1 / Fraction(body["mob.panel_penetration"]["value"])
    spread = isqrt(int(1000 * each))
    assert (each, spread) == (10, 100)
    assert (1000 - multiple * spread, 1000 + multiple * spread) == (800, 1200)


def test_the_age_word_names_the_bands_of_the_code_and_of_the_document() -> None:
    row = next(
        line
        for line in DOCUMENT.read_text(encoding="utf-8").splitlines()
        if line.startswith(f"| `{AGES}` |")
    )
    assert WORD in row
    written = re.search(r"closed list ([^;]+);", row)
    assert written is not None
    named = tuple(re.findall(r"`([^`]+)`", written[1]))
    assert named == read_age_bands(MANIFEST)
    assert named == ("15-24", "25-34", "35-44", "45-54", "55-64", "65+")
    assert named == AGE_BANDS
    assert RELEASED_BANDS - {*named} == {"other"}


@pytest.mark.parametrize("key", READER)
def test_a_missing_entry_refuses_the_step_that_needs_it(
    key: str, tmp_path: Path
) -> None:
    READER[key](MANIFEST)
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        READER[key](changed(tmp_path, key))


@pytest.mark.parametrize(
    ("key", "fields"),
    [
        (ROOMS, {"value": "179"}),
        (ROOMS, {"value": "241"}),
        (ROOMS, {"value": "204"}),
        # In the sweep, and still outside the range.
        (ROOMS, {"value": "241", "sweep": ["180", "203", "241"]}),
        (ROOMS, {"value": "179", "sweep": ["179", "203", "240"]}),
        (GUESTS, {"value": "0.9"}),
        (GUESTS, {"value": "2.1"}),
        (GUESTS, {"value": "1.5"}),
        (VENUES, {"value": "2"}),
        (VENUES, {"value": "6"}),
        (VENUES, {"value": "2", "range": "2 to 5", "sweep": ["2", "3", "5"]}),
        (VENUES, {"value": "7/2", "sweep": ["3", "7/2", "5"]}),
        (MULTIPLE, {"value": "4"}),
        (MULTIPLE, {"value": "0", "range": "0 to 3", "sweep": ["0", "2", "3"]}),
        (MULTIPLE, {"value": "1.5"}),
        (AGES, {"value": "seven_bands_from_15"}),
        (AGES, {"range": [WORD, "seven_bands_from_15"]}),
        (AGES, {"sweep": [WORD, "seven_bands_from_15"]}),
        *((key, {"status": "ANCHORED"}) for key in READER),
    ],
)
def test_a_value_outside_its_range_or_its_sweep_refuses(
    key: str, fields: dict[str, object], tmp_path: Path
) -> None:
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        READER[key](changed(tmp_path, key, **fields))


def test_rooms_and_guests_exchanged_refuse(tmp_path: Path) -> None:
    body = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
    rooms, guests = body[ROOMS]["value"], body[GUESTS]["value"]
    for key, value in ((ROOMS, guests), (GUESTS, rooms)):
        with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
            rooms_and_guests(changed(tmp_path, key, value=value))


def test_the_programs_still_refuse_what_no_record_has_fixed(tmp_path: Path) -> None:
    for read in READER.values():
        assert read(MANIFEST)
    assert frozenset({"emp.municipal_share_census_weight"}) == S1_UNWRITTEN
    for key in (*sorted(S1_UNWRITTEN), "event.match_day.attendance"):
        path = tmp_path / "blocked.yaml"
        path.write_text(
            MANIFEST.read_text(encoding="utf-8") + f'\n"{key}":\n  value: "1"\n',
            encoding="utf-8",
        )
        for read in READER.values():
            with pytest.raises(MobilityRefusal, match=r"^s1_value_written$"):
                read(path)


def test_no_default_stands_in_the_program() -> None:
    """No written value may answer when the manifest is silent."""
    for module in (presence_settings, visitors):
        text = inspect.getsource(module)
        assert not re.search(r"(?<![\w.])(?:203|480_?153|2_?366)(?![\w.])", text)
        assert "1.4" not in text and "7, 5" not in text
    for read in (read_min_venues, read_range_multiple, read_age_bands):
        given = inspect.signature(read).parameters
        assert list(given) == ["path", "refused_keys"]
        assert given["refused_keys"].default == S1_UNWRITTEN


def test_the_sweep_moves_only_the_guests_of_hotels(tmp_path: Path) -> None:
    """Guests rise with both settings, and nothing else of the manifest moves."""
    body = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
    ends = []
    for index in (0, -1):
        rooms, guests = (Decimal(body[k]["sweep"][index]) for k in (ROOMS, GUESTS))
        ends.append(rooms * guests)
    assert ends == [Decimal(180), Decimal(480)]
    assert round(ends[1] / ends[0], 1) == Decimal("2.7")
