"""S4-T03 and S4-T16, decision 0137: each refusal of the address resolver alone.

Each case changes one thing of a good call and names the refusal that answers.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.residence import address

from .test_homes_address import (
    CELLS,
    SEED,
    STORED,
    TAKEN,
    VERSION,
    _handed,
    _held_map,
    _map,
)

PERSON = "invented-person-aa"


def _refused(reason: str, call, *args) -> None:
    with pytest.raises(WorldRefusal) as caught:
        call(*args)
    assert caught.value.args == (reason,)


def test_a_point_of_three_parts_is_refused() -> None:
    lon, lat = address.reference_points(CELLS[:1], SEED)[0]
    address.build_address_map(((lon, lat),), STORED, TAKEN, VERSION, SEED)
    points = ((lon, lat, lat),)
    _refused(
        "address_input", address.build_address_map, points, STORED, TAKEN, VERSION, SEED
    )


def test_a_person_of_three_parts_is_refused() -> None:
    built = _map()
    address.homes_through_the_resolver(((PERSON, CELLS[0]),), built, SEED)
    persons = ((PERSON, CELLS[0], CELLS[0]),)
    _refused("address_input", address.homes_through_the_resolver, persons, built, SEED)


def test_a_row_of_another_type_with_the_same_parts_is_refused() -> None:
    built = _held_map()
    first = built.rows[0]
    parts = ("zone", "street", "building", "cell")
    other = SimpleNamespace(**{part: getattr(first, part) for part in parts})
    raw = address.RawHome(first.zone, first.street, first.building)
    assert address.resolve_home(raw, built).cell == first.cell
    changed = _handed(built, built.rows)
    object.__setattr__(changed, "rows", (other, *built.rows[1:]))
    _refused("address_input", address.resolve_home, raw, changed)


def test_too_few_points_in_a_cell_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    few = address.HOMES_ADDRESS_POINTS - 1
    real = address._candidates
    monkeypatch.setattr(address, "_candidates", lambda cell: real(cell)[:few])
    _refused("address_point_outside", address.reference_points, CELLS[:1], SEED)


def test_each_name_with_a_digit_is_refused_at_once(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Every draw gives a new name, so the limit of the draws cannot answer."""
    asked: list[str] = []

    def body(_rng) -> str:
        asked.append(chr(ord("A") + len(asked)))
        return "ABCD" + asked[-1] + "1"

    monkeypatch.setattr(address, "_token_body", body)
    _refused("address_collision", _map)
    assert len(asked) == 1


def _without(built, cell: int):
    return _handed(built, tuple(row for row in built.rows if row.cell != cell))


def test_a_cell_without_an_address_is_refused_for_one_person() -> None:
    built = _map()
    address.address_of(CELLS[0], built, PERSON, SEED)
    bare = _without(built, CELLS[0])
    _refused("address_round_trip", address.address_of, CELLS[0], bare, PERSON, SEED)


def test_a_cell_without_an_address_is_refused_for_a_batch() -> None:
    bare = _without(_map(), CELLS[0])
    _refused(
        "address_round_trip",
        address.homes_through_the_resolver,
        ((PERSON, CELLS[0]),),
        bare,
        SEED,
    )


def test_an_address_of_two_cells_is_refused_whichever_cell_is_asked() -> None:
    built = _map()
    one = CELLS[0]
    two = next(row.cell for row in built.rows if row.cell != one)
    rows = tuple(row for row in built.rows if row.cell == one)
    twins = tuple(
        address.AddressRow(row.zone, row.street, row.building, two) for row in rows
    )
    both = _handed(built, (*rows, *twins))
    for cell in (one, two):
        _refused(
            "address_round_trip",
            address.homes_through_the_resolver,
            ((PERSON, cell),),
            both,
            SEED,
        )
