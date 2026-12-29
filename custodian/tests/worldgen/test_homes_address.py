"""H6: invented addresses, the versioned map, and the cell-only resolver."""

from __future__ import annotations

import io
import json
import logging
import re
import sys
from collections.abc import Mapping
from pathlib import Path

import pytest
from builders import write_register
from feed_builders import catalogue, residence_feed, residence_row
from hypothesis import given, settings
from hypothesis import strategies as st

import h3
from eii_custodian.conformance.feed import check_feed
from eii_custodian.publicdata.frame.grid import atoms, point_cell
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.streams import RNG_STREAMS
from eii_custodian.worldgen.residence.address import (
    AddressMap,
    AddressRow,
    RawHome,
    Resolved,
    address_of,
    address_receipt,
    build_address_map,
    homes_through_the_resolver,
    reference_points,
    refuse_raw_address,
    resolve_home,
)
from eii_custodian.worldgen.sealed import canonical, sha256

SEED = "invented-homes-seed"
OTHER_SEED = "invented-homes-other"
VERSION = "homes.address.v1"
OTHER_VERSION = "homes.address.v2"
SOURCE = "invented_homes_address"
TAKEN = frozenset({"ZINV-A", "ZINV-B", "District Invented"})
TOKEN = re.compile(r"^(INVZ|INVS|INVB)-[A-Z]{6}$")
SCHEMA = (
    Path(__file__).resolve().parents[3] / "contracts/residence.v1/residence.schema.json"
)
SEEDS = st.text(alphabet="inventedabcdefgh", min_size=1, max_size=12)
POINT_ORDERS = st.randoms(use_true_random=False)


def _cells() -> tuple[int, ...]:
    """Twenty-four invented cells of both resolutions, never a real frame."""
    centre = h3.latlng_to_cell(1, 1, 9)
    fine = [h3.str_to_int(cell) for cell in sorted(h3.grid_disk(centre, 4))]
    coarse_home = h3.latlng_to_cell(2.5, 2.5, 8)
    coarse = [h3.str_to_int(cell) for cell in sorted(h3.grid_disk(coarse_home, 3))]
    chosen = tuple(fine[:12] + coarse[:12])
    assert len(chosen) == 24
    assert {h3.get_resolution(h3.int_to_str(cell)) for cell in chosen} == {8, 9}
    return chosen


CELLS = _cells()
STORED = frozenset(CELLS)


def _map(seed: str = SEED, version: str = VERSION, points=None) -> AddressMap:
    chosen = reference_points(CELLS, seed) if points is None else points
    return build_address_map(chosen, STORED, TAKEN, version, seed)


def _raw(row: AddressRow) -> RawHome:
    return RawHome(row.zone, row.street, row.building)


def _digest(version: str, rows: tuple[AddressRow, ...]) -> str:
    ordered = sorted(
        (
            {
                "building": row.building,
                "cell": row.cell,
                "street": row.street,
                "zone": row.zone,
            }
            for row in rows
        ),
        key=lambda item: (item["zone"], item["street"], item["building"], item["cell"]),
    )
    return sha256(canonical({"rows": ordered, "version": version}))


def _handed(built: AddressMap, rows: tuple[AddressRow, ...]) -> AddressMap:
    return AddressMap(built.version, _digest(built.version, rows), rows)


def _leaked(text: str, tokens: tuple[str, ...], cells: tuple[int, ...]) -> bool:
    folded = text.upper()
    if any(prefix in folded for prefix in ("INVZ-", "INVS-", "INVB-")):
        return True
    if any(token and token in text for token in tokens):
        return True
    return any(str(cell) in text for cell in cells)


def test_same_input_and_version_same_cell() -> None:
    points = reference_points(CELLS, SEED)
    first = build_address_map(points, STORED, TAKEN, VERSION, SEED)
    shuffled = tuple(reversed(points))
    second = build_address_map(shuffled, STORED, TAKEN, VERSION, SEED)
    other = build_address_map(points, STORED, TAKEN, OTHER_VERSION, SEED)
    assert first.sha256 == second.sha256
    assert sorted(
        (row.zone, row.street, row.building, row.cell) for row in first.rows
    ) == sorted((row.zone, row.street, row.building, row.cell) for row in second.rows)
    assert first.sha256 != other.sha256
    for row in first.rows:
        left = resolve_home(_raw(row), first)
        right = resolve_home(_raw(row), second)
        assert left.outcome == "matched"
        assert left.cell == right.cell == row.cell


@given(order=POINT_ORDERS, seed=SEEDS)
@settings(deadline=None, max_examples=8)
def test_same_input_and_version_same_cell_any_order(order, seed: str) -> None:
    points = list(reference_points(CELLS, seed))
    order.shuffle(points)
    left = build_address_map(tuple(points), STORED, TAKEN, VERSION, seed)
    right = build_address_map(tuple(reversed(points)), STORED, TAKEN, VERSION, seed)
    assert left.sha256 == right.sha256


def test_points_on_an_edge() -> None:
    cell = CELLS[0]
    atom = atoms(h3.int_to_str(cell))[0]
    boundary = h3.cell_to_boundary(atom)
    samples = list(boundary)
    for index, (lat, lon) in enumerate(boundary):
        nlat, nlon = boundary[(index + 1) % len(boundary)]
        samples.append(((lat + nlat) / 2, (lon + nlon) / 2))
    checked = 0
    for lat, lon in samples:
        expected = point_cell(lon, lat, STORED)
        if expected is None:
            continue
        checked += 1
        built = build_address_map(((lon, lat),), STORED, TAKEN, VERSION, SEED)
        again = build_address_map(((lon, lat),), STORED, TAKEN, VERSION, SEED)
        assert len(built.rows) == 1
        assert built.rows[0].cell == expected
        assert again.rows[0].cell == expected
    assert checked > 0


def test_ambiguous_tuple() -> None:
    built = _map()
    first = built.rows[0]
    second = next(row for row in built.rows if row.cell != first.cell)
    assert first.cell != second.cell
    rows = (
        *built.rows,
        AddressRow(first.zone, first.street, first.building, second.cell),
    )
    handed = _handed(built, rows)
    resolved = resolve_home(_raw(first), handed)
    assert resolved.outcome == "ambiguous"
    assert resolved.cell is None


def test_exchanged_or_missing_part() -> None:
    row = _map().rows[0]
    cases = (
        RawHome(row.street, row.zone, row.building),
        RawHome(row.building, row.street, row.zone),
        RawHome(row.zone, row.building, row.street),
        RawHome("", row.street, row.building),
        RawHome(row.zone, "", row.building),
        RawHome(row.zone, row.street, ""),
    )
    for raw in cases:
        resolved = resolve_home(raw, _map())
        assert resolved.outcome == "unresolved"
        assert resolved.cell is None


def test_exchanged_zone_and_street() -> None:
    row = _map().rows[0]
    resolved = resolve_home(RawHome(row.street, row.zone, row.building), _map())
    assert resolved.outcome == "unresolved"
    assert resolved.cell is None


def test_exchanged_zone_and_building() -> None:
    row = _map().rows[0]
    resolved = resolve_home(RawHome(row.building, row.street, row.zone), _map())
    assert resolved.outcome == "unresolved"
    assert resolved.cell is None


def test_exchanged_street_and_building() -> None:
    row = _map().rows[0]
    resolved = resolve_home(RawHome(row.zone, row.building, row.street), _map())
    assert resolved.outcome == "unresolved"
    assert resolved.cell is None


def test_missing_zone() -> None:
    row = _map().rows[0]
    resolved = resolve_home(RawHome("", row.street, row.building), _map())
    assert resolved.outcome == "unresolved"
    assert resolved.cell is None


def test_missing_street() -> None:
    row = _map().rows[0]
    resolved = resolve_home(RawHome(row.zone, "", row.building), _map())
    assert resolved.outcome == "unresolved"
    assert resolved.cell is None


def test_missing_building() -> None:
    row = _map().rows[0]
    resolved = resolve_home(RawHome(row.zone, row.street, ""), _map())
    assert resolved.outcome == "unresolved"
    assert resolved.cell is None


def test_counts_add_up() -> None:
    built = _map()
    first = built.rows[0]
    second = next(row for row in built.rows if row.cell != first.cell)
    other = next(row for row in built.rows if row.cell not in {first.cell, second.cell})
    rows = (
        *built.rows,
        AddressRow(first.zone, first.street, first.building, second.cell),
    )
    handed = _handed(built, rows)
    outcomes = [
        resolve_home(_raw(other), handed).outcome,
        resolve_home(_raw(first), handed).outcome,
        resolve_home(RawHome("", "", ""), handed).outcome,
    ]
    receipt = address_receipt(SOURCE, handed, outcomes, len(outcomes))
    matched = receipt["matched"]
    ambiguous = receipt["ambiguous"]
    unresolved = receipt["unresolved"]
    assert matched + ambiguous + unresolved == len(outcomes)
    assert ambiguous == 1
    assert unresolved == 1
    assert matched == 1


@given(seed=SEEDS)
@settings(deadline=None, max_examples=6)
def test_counts_add_up_over_seeds(seed: str) -> None:
    built = _map(seed=seed)
    outcomes = [resolve_home(_raw(row), built).outcome for row in built.rows]
    receipt = address_receipt(SOURCE, built, outcomes, len(outcomes))
    assert receipt["matched"] + receipt["ambiguous"] + receipt["unresolved"] == len(
        outcomes
    )


def test_token_form_and_collision() -> None:
    built = _map()
    tokens = [
        part for row in built.rows for part in (row.zone, row.street, row.building)
    ]
    assert tokens
    assert all(TOKEN.fullmatch(token) for token in tokens)
    assert len(tokens) == len(set(tokens))
    taken_zone = built.rows[0].zone
    taken_street = built.rows[0].street
    redrawn_zone = build_address_map(
        reference_points(CELLS, SEED),
        STORED,
        TAKEN | {taken_zone},
        VERSION,
        SEED,
    )
    redrawn_street = build_address_map(
        reference_points(CELLS, SEED),
        STORED,
        TAKEN | {taken_street},
        VERSION,
        SEED,
    )
    zone_names = {
        part
        for row in redrawn_zone.rows
        for part in (row.zone, row.street, row.building)
    }
    street_names = {
        part
        for row in redrawn_street.rows
        for part in (row.zone, row.street, row.building)
    }
    assert taken_zone not in zone_names
    assert taken_street not in street_names


def test_token_digit_is_a_collision(monkeypatch: pytest.MonkeyPatch) -> None:
    from eii_custodian.worldgen.residence import address as module

    monkeypatch.setattr(module, "_token_body", lambda rng: "ABCDE1")
    with pytest.raises(WorldRefusal, match=r"^address_collision$"):
        _map()


def test_token_repeat_is_a_collision(monkeypatch: pytest.MonkeyPatch) -> None:
    from eii_custodian.worldgen.residence import address as module

    monkeypatch.setattr(module, "_token_body", lambda rng: "ABCDEF")
    with pytest.raises(WorldRefusal, match=r"^address_collision$"):
        _map()


def test_point_outside_the_frame() -> None:
    with pytest.raises(WorldRefusal, match=r"^address_point_outside$"):
        build_address_map(((0.0, 0.0),), STORED, TAKEN, VERSION, SEED)


def test_two_routes_one_row() -> None:
    built = _map()
    cell = CELLS[0]
    person = "invented-person-aa"
    raw = address_of(cell, built, person, SEED)
    generated = homes_through_the_resolver(((person, cell),), built, SEED)[0]
    future = resolve_home(raw, built)
    status = "resolved" if future.outcome == "matched" else "unresolved"
    future_pair = (future.cell, status)
    assert generated == future_pair
    left = json.dumps(
        {"residence_cell": generated[0], "cell_status": generated[1]},
        separators=(",", ":"),
        sort_keys=True,
    )
    right = json.dumps(
        {"residence_cell": future_pair[0], "cell_status": future_pair[1]},
        separators=(",", ":"),
        sort_keys=True,
    )
    assert left == right


def test_round_trip_is_checked() -> None:
    built = _map()
    cell = CELLS[0]
    other = next(item.cell for item in built.rows if item.cell != cell)
    twins = tuple(
        AddressRow(item.zone, item.street, item.building, other)
        for item in built.rows
        if item.cell == cell
    )
    changed = _handed(built, (*built.rows, *twins))
    with pytest.raises(WorldRefusal, match=r"^address_round_trip$"):
        homes_through_the_resolver((("invented-person-bb", cell),), changed, SEED)


def test_raw_part_in_the_normalized_feed(tmp_path: Path) -> None:
    write_register(tmp_path / "a.csv", ())
    write_register(tmp_path / "b.csv", ())
    cells = catalogue(tmp_path / "cells")
    for column in ("street", "building", "lon"):
        bundle = residence_feed(
            tmp_path / column,
            [residence_row() | {column: "invented"}],
            extra_columns={"residence": (column,)},
        )
        report = check_feed(
            bundle, "residence.v1", tmp_path / "a.csv", tmp_path / "b.csv", cells
        )
        assert any(entry.reason == "ADDRESS_COLUMN" for entry in report.entries)
        assert any(entry.rule_id == "DAT-50" for entry in report.entries)
    built = _map()
    token = built.rows[0].zone
    with pytest.raises(WorldRefusal, match=r"^address_in_output$"):
        refuse_raw_address(f"residence_cell,{token}")


def test_no_tuple_leaves() -> None:
    built = _map()
    tokens = tuple(
        part for row in built.rows for part in (row.zone, row.street, row.building)
    )
    cells = tuple(row.cell for row in built.rows)
    receipt = address_receipt(
        SOURCE,
        built,
        [resolve_home(_raw(row), built).outcome for row in built.rows],
        len(built.rows),
    )
    texts = [
        repr(built),
        repr(built.rows[0]),
        repr(RawHome("x", "y", "z")),
        repr(Resolved(None, "unresolved")),
        json.dumps(receipt, sort_keys=True),
    ]
    try:
        resolve_home(RawHome("", "", ""), built)
    except WorldRefusal as error:
        texts.append(str(error))
    try:
        refuse_raw_address(built.rows[0].zone)
    except WorldRefusal as error:
        texts.append(str(error))
    try:
        build_address_map(((0.0, 0.0),), STORED, TAKEN, VERSION, SEED)
    except WorldRefusal as error:
        texts.append(str(error))
    blob = "\n".join(texts)
    assert not _leaked(blob, tokens, cells)
    assert "invented-person" not in blob
    assert set(receipt) == {
        "source",
        "version",
        "sha256",
        "matched",
        "ambiguous",
        "unresolved",
    }


def test_reference_points_belong_to_their_cell() -> None:
    points = reference_points(CELLS, SEED)
    assert len(points) == 72
    assert len(set(points)) == 72
    by_cell: dict[int, int] = {cell: 0 for cell in CELLS}
    for lon, lat in points:
        found = point_cell(lon, lat, STORED)
        assert found in by_cell
        by_cell[found] += 1
    assert set(by_cell.values()) == {3}


def test_two_rows_with_one_cell() -> None:
    built = _map()
    first = built.rows[0]
    twin = AddressRow("INVZ-AAAAAA", "INVS-BBBBBB", "INVB-CCCCCC", first.cell)
    handed = _handed(built, (*built.rows, twin))
    resolved = resolve_home(_raw(twin), handed)
    assert resolved.outcome == "matched"
    assert resolved.cell == first.cell
    receipt = address_receipt(SOURCE, handed, [resolved.outcome], 1)
    assert receipt["matched"] == 1
    assert receipt["ambiguous"] == 0
    assert receipt["unresolved"] == 0


def test_empty_cell_status() -> None:
    allowed = json.loads(SCHEMA.read_text(encoding="utf-8"))["properties"][
        "cell_status"
    ]["enum"]
    built = _map()
    first = built.rows[0]
    second = next(row for row in built.rows if row.cell != first.cell)
    other = next(row for row in built.rows if row.cell not in {first.cell, second.cell})
    handed = _handed(
        built,
        (
            *built.rows,
            AddressRow(first.zone, first.street, first.building, second.cell),
        ),
    )
    matched = resolve_home(_raw(other), handed)
    ambiguous = resolve_home(_raw(first), handed)
    unresolved = resolve_home(RawHome("", "", ""), handed)
    pairs = {
        "matched": (
            matched.cell,
            "resolved" if matched.outcome == "matched" else "unresolved",
        ),
        "ambiguous": (
            ambiguous.cell,
            "resolved" if ambiguous.outcome == "matched" else "unresolved",
        ),
        "unresolved": (
            unresolved.cell,
            "resolved" if unresolved.outcome == "matched" else "unresolved",
        ),
    }
    assert pairs["matched"][0] is not None
    assert pairs["matched"][1] == "resolved"
    assert pairs["ambiguous"] == (None, "unresolved")
    assert pairs["unresolved"] == (None, "unresolved")
    assert set(allowed) == {"resolved", "unresolved"}
    generated = homes_through_the_resolver(
        (("invented-person-cc", first.cell),), built, SEED
    )[0]
    assert generated[1] in allowed


def test_stream_name_stays_out() -> None:
    assert RNG_STREAMS == (
        "establishment_ids",
        "legal_ids",
        "person_ids",
        "dormancy",
        "allocation",
        "nationality",
        "gender",
    )
    assert "homes.v1.address" not in RNG_STREAMS


def test_seed_changes_the_map() -> None:
    left = _map(seed=SEED)
    right = _map(seed=OTHER_SEED)
    assert left.sha256 != right.sha256


def test_receipt_keys_are_closed() -> None:
    built = _map()
    receipt = address_receipt(SOURCE, built, ["matched"], 1)
    assert list(receipt) == [
        "source",
        "version",
        "sha256",
        "matched",
        "ambiguous",
        "unresolved",
    ]
    with pytest.raises(WorldRefusal, match=r"^address_receipt_keys$"):
        address_receipt(SOURCE, built, ["matched"], 1, extra={"cell": 1})


def test_text_forms_say_nothing() -> None:
    built = _map()
    raw = _raw(built.rows[0])
    resolved = resolve_home(raw, built)
    assert repr(raw) == "RawHome()"
    assert repr(built.rows[0]) == "AddressRow()"
    assert repr(resolved) == "Resolved()"
    assert repr(built) == f"AddressMap(rows={len(built.rows)})"
    blob = repr(raw) + repr(built) + repr(resolved) + repr(built.rows[0])
    tokens = (built.rows[0].zone, built.rows[0].street, built.rows[0].building)
    assert not _leaked(blob, tokens, (built.rows[0].cell,))


def test_address_of_returns_a_row_of_the_cell() -> None:
    built = _map()
    cell = CELLS[0]
    raw = address_of(cell, built, "invented-person-dd", SEED)
    resolved = resolve_home(raw, built)
    assert resolved.outcome == "matched"
    assert resolved.cell == cell


def test_homes_unbuilt_is_not_the_green_path() -> None:
    """A remaining stub refusal is not a passing resolver."""
    built = _map()
    assert built.rows
    assert resolve_home(_raw(built.rows[0]), built).outcome == "matched"


class _OwnInt(int):
    """A whole-number class of its own, never the built-in int."""


class _OwnStr(str):
    """A text class of its own, never the built-in str."""


class _Raising:
    """A collection that raises with a value in the error text while it is read."""

    def __init__(self, held: str) -> None:
        self._held = held

    def __iter__(self):
        raise ValueError(self._held)

    def __len__(self) -> int:
        raise ValueError(self._held)


def _closed(call) -> WorldRefusal:
    with pytest.raises(WorldRefusal, match=r"^address_input$") as caught:
        call()
    error = caught.value
    assert error.__cause__ is None
    assert error.__context__ is None
    blob = str(error) + repr(error)
    assert "INVZ-" not in blob
    assert "invented-person" not in blob
    return error


def _held_map() -> AddressMap:
    return _map()


def test_results_stand_in_the_order_of_the_input() -> None:
    built = _held_map()
    first = CELLS[0]
    second = next(cell for cell in CELLS if cell != first)
    persons = (("invented-person-bb", second), ("invented-person-aa", first))
    results = homes_through_the_resolver(persons, built, SEED)
    assert len(results) == 2
    assert results[0][0] == second
    assert results[1][0] == first
    assert results[0][0] != results[1][0]


def test_a_person_twice_is_refused() -> None:
    built = _held_map()
    cell = CELLS[0]
    with pytest.raises(WorldRefusal, match=r"^homes_person_duplicate$"):
        homes_through_the_resolver(
            (("invented-person-aa", cell), ("invented-person-aa", cell)),
            built,
            SEED,
        )


@given(order=POINT_ORDERS)
@settings(deadline=None, max_examples=8)
def test_the_place_in_the_list_changes_no_home(order) -> None:
    built = _held_map()
    persons = [
        ("invented-person-aa", CELLS[0]),
        ("invented-person-bb", CELLS[1]),
        ("invented-person-cc", CELLS[2]),
    ]
    baseline = {
        person: homes_through_the_resolver(((person, cell),), built, SEED)[0]
        for person, cell in persons
    }
    shuffled = list(persons)
    order.shuffle(shuffled)
    results = homes_through_the_resolver(tuple(shuffled), built, SEED)
    assert len(results) == len(shuffled)
    for index, (person, _cell) in enumerate(shuffled):
        assert results[index] == baseline[person]


def test_the_door_reference_points_raising_collection() -> None:
    _closed(lambda: reference_points(_Raising("cell INVZ-ABCDEF"), SEED))


def test_the_door_reference_points_own_number_class() -> None:
    _closed(lambda: reference_points((_OwnInt(CELLS[0]),), SEED))


def test_the_door_reference_points_own_text_class() -> None:
    _closed(lambda: reference_points(CELLS, _OwnStr(SEED)))


def test_the_door_reference_points_coordinate_not_a_number() -> None:
    _closed(lambda: reference_points((1.5,), SEED))


def test_the_door_build_address_map_raising_collection() -> None:
    points = reference_points(CELLS[:1], SEED)
    _closed(
        lambda: build_address_map(
            _Raising("point INVZ-ABCDEF"), STORED, TAKEN, VERSION, SEED
        )
    )
    _closed(lambda: build_address_map(points, _Raising("stored"), TAKEN, VERSION, SEED))


def test_the_door_build_address_map_own_number_class() -> None:
    points = reference_points(CELLS[:1], SEED)
    lon, lat = points[0]
    _closed(
        lambda: build_address_map(
            points, frozenset({_OwnInt(CELLS[0])}), TAKEN, VERSION, SEED
        )
    )
    _closed(
        lambda: build_address_map(((_OwnInt(1), lat),), STORED, TAKEN, VERSION, SEED)
    )
    del lon


def test_the_door_build_address_map_own_text_class() -> None:
    points = reference_points(CELLS[:1], SEED)
    _closed(lambda: build_address_map(points, STORED, TAKEN, _OwnStr(VERSION), SEED))


def test_the_door_build_address_map_coordinate_not_a_number() -> None:
    _closed(lambda: build_address_map((("west", 1.0),), STORED, TAKEN, VERSION, SEED))


def test_the_door_resolve_home_raising_collection() -> None:
    built = _held_map()
    handed = AddressMap(built.version, built.sha256, _Raising("INVZ-ABCDEF"))
    _closed(lambda: resolve_home(_raw(built.rows[0]), handed))


def test_the_door_resolve_home_own_number_class() -> None:
    built = _held_map()
    row = built.rows[0]
    handed = AddressMap(
        built.version,
        built.sha256,
        (AddressRow(row.zone, row.street, row.building, _OwnInt(row.cell)),),
    )
    _closed(lambda: resolve_home(_raw(row), handed))


def test_the_door_resolve_home_own_text_class() -> None:
    built = _held_map()
    row = built.rows[0]
    raw = RawHome(_OwnStr(row.zone), row.street, row.building)
    _closed(lambda: resolve_home(raw, built))


def test_the_door_resolve_home_coordinate_not_a_number() -> None:
    built = _held_map()
    row = built.rows[0]
    handed = AddressMap(
        built.version,
        built.sha256,
        (AddressRow(row.zone, row.street, row.building, 1.5),),
    )
    _closed(lambda: resolve_home(_raw(row), handed))


def test_the_door_address_of_raising_collection() -> None:
    built = _held_map()
    handed = AddressMap(built.version, built.sha256, _Raising("INVZ-ABCDEF"))
    _closed(lambda: address_of(CELLS[0], handed, "invented-person-aa", SEED))


def test_the_door_address_of_own_number_class() -> None:
    built = _held_map()
    _closed(lambda: address_of(_OwnInt(CELLS[0]), built, "invented-person-aa", SEED))


def test_the_door_address_of_own_text_class() -> None:
    built = _held_map()
    _closed(lambda: address_of(CELLS[0], built, _OwnStr("invented-person-aa"), SEED))


def test_the_door_address_of_coordinate_not_a_number() -> None:
    built = _held_map()
    _closed(lambda: address_of(1.5, built, "invented-person-aa", SEED))


def test_the_door_homes_through_the_resolver_raising_collection() -> None:
    built = _held_map()
    _closed(
        lambda: homes_through_the_resolver(_Raising("invented-person-aa"), built, SEED)
    )


def test_the_door_homes_through_the_resolver_own_number_class() -> None:
    built = _held_map()
    _closed(
        lambda: homes_through_the_resolver(
            (("invented-person-aa", _OwnInt(CELLS[0])),), built, SEED
        )
    )


def test_the_door_homes_through_the_resolver_own_text_class() -> None:
    built = _held_map()
    _closed(
        lambda: homes_through_the_resolver(
            ((_OwnStr("invented-person-aa"), CELLS[0]),), built, SEED
        )
    )


def test_the_door_homes_through_the_resolver_coordinate_not_a_number() -> None:
    built = _held_map()
    _closed(
        lambda: homes_through_the_resolver((("invented-person-aa", 1.5),), built, SEED)
    )


def test_the_door_address_receipt_raising_collection() -> None:
    built = _held_map()
    _closed(lambda: address_receipt(SOURCE, built, _Raising("matched"), records=1))


def test_the_door_address_receipt_own_number_class() -> None:
    built = _held_map()
    _closed(lambda: address_receipt(SOURCE, built, ["matched"], records=_OwnInt(1)))


def test_the_door_address_receipt_own_text_class() -> None:
    built = _held_map()
    _closed(lambda: address_receipt(_OwnStr(SOURCE), built, ["matched"], records=1))


def test_the_door_address_receipt_coordinate_not_a_number() -> None:
    built = _held_map()
    _closed(lambda: address_receipt(SOURCE, built, ["matched"], records=1.5))


def test_points_say_only_their_count() -> None:
    points = reference_points(CELLS, SEED)
    text = repr(points) + str(points)
    assert "72" in text
    for lon, lat in points:
        assert str(lon) not in text
        assert str(lat) not in text
    assert "HomePoint" in type(points[0]).__name__ or "Point" in type(points).__name__


def test_results_say_only_their_count() -> None:
    built = _held_map()
    results = homes_through_the_resolver(
        (("invented-person-aa", CELLS[0]),), built, SEED
    )
    text = repr(results) + str(results)
    assert "1" in text
    assert str(CELLS[0]) not in text
    assert "invented-person-aa" not in text
    assert str(results[0][0]) not in text


def test_one_point_says_only_its_type() -> None:
    point = reference_points(CELLS[:1], SEED)[0]
    text = repr(point) + str(point)
    lon, lat = point
    assert str(lon) not in text
    assert str(lat) not in text
    assert type(point).__name__ in text


def test_one_result_says_only_its_type() -> None:
    built = _held_map()
    result = homes_through_the_resolver(
        (("invented-person-aa", CELLS[0]),), built, SEED
    )[0]
    text = repr(result) + str(result)
    assert str(CELLS[0]) not in text
    assert "resolved" not in text
    assert type(result).__name__ in text


def test_a_whole_run_holds_no_token_person_point_or_cell(caplog) -> None:
    caplog.set_level(logging.DEBUG)
    stdout = io.StringIO()
    stderr = io.StringIO()
    old_out, old_err = sys.stdout, sys.stderr
    sys.stdout, sys.stderr = stdout, stderr
    try:
        points = reference_points(CELLS, SEED)
        built = build_address_map(points, STORED, TAKEN, VERSION, SEED)
        homes_through_the_resolver((("invented-person-aa", CELLS[0]),), built, SEED)
        address_receipt(
            SOURCE,
            built,
            [resolve_home(_raw(row), built).outcome for row in built.rows],
            records=len(built.rows),
        )
    finally:
        sys.stdout, sys.stderr = old_out, old_err
    blob = stdout.getvalue() + stderr.getvalue() + caplog.text
    tokens = tuple(
        part for row in built.rows for part in (row.zone, row.street, row.building)
    )
    cells = tuple(row.cell for row in built.rows)
    assert not _leaked(blob, tokens, cells)
    assert "invented-person-aa" not in blob
    for lon, lat in points:
        assert str(lon) not in blob
        assert str(lat) not in blob


def test_the_same_point_twice() -> None:
    points = reference_points(CELLS[:1], SEED)
    doubled = (points[0], points[0], *points[1:])
    with pytest.raises(WorldRefusal, match=r"^address_collision$"):
        build_address_map(doubled, STORED, TAKEN, VERSION, SEED)


def test_reversed_points_give_an_equal_map() -> None:
    points = reference_points(CELLS, SEED)
    first = build_address_map(points, STORED, TAKEN, VERSION, SEED)
    second = build_address_map(tuple(reversed(points)), STORED, TAKEN, VERSION, SEED)
    assert first == second
    assert first.rows == second.rows
    assert first.sha256 == second.sha256


def test_a_token_drawn_twice_is_drawn_again(monkeypatch: pytest.MonkeyPatch) -> None:
    from eii_custodian.worldgen.residence import address as module

    draws = iter(
        ["ABCDEF", "ABCDEF"]
        + [
            f"{chr(65 + (index % 26))}{chr(65 + ((index // 26) % 26))}CDEF"
            for index in range(400)
        ]
    )
    monkeypatch.setattr(module, "_token_body", lambda rng: next(draws))
    built = _map()
    tokens = [
        part for row in built.rows for part in (row.zone, row.street, row.building)
    ]
    assert tokens
    assert len(tokens) == len(set(tokens))


def test_a_taken_name_never_stands_in_the_map() -> None:
    built = _map()
    taken_zone = built.rows[0].zone
    again = build_address_map(
        reference_points(CELLS, SEED),
        STORED,
        TAKEN | {taken_zone},
        VERSION,
        SEED,
    )
    names = {
        part for row in again.rows for part in (row.zone, row.street, row.building)
    }
    assert taken_zone not in names


def test_the_draw_gives_up_after_its_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    from eii_custodian.worldgen.residence import address as module

    monkeypatch.setattr(module, "_token_body", lambda rng: "ABCDEF")
    with pytest.raises(WorldRefusal, match=r"^address_collision$"):
        _map()


def test_a_map_of_three_thousand_cells_has_distinct_tokens() -> None:
    centre = h3.latlng_to_cell(1.0, 1.0, 9)
    cells = tuple(h3.str_to_int(cell) for cell in sorted(h3.grid_disk(centre, 32)))[
        :3000
    ]
    assert len(cells) == 3000
    stored = frozenset(cells)
    points = reference_points(cells, SEED)
    built = build_address_map(points, stored, TAKEN, VERSION, SEED)
    tokens = [
        part for row in built.rows for part in (row.zone, row.street, row.building)
    ]
    assert len(tokens) == 27000
    assert len(set(tokens)) == 27000


def test_a_missing_part_in_both_never_matches() -> None:
    built = _held_map()
    row = built.rows[0]
    handed = AddressMap(
        built.version,
        built.sha256,
        (AddressRow("", row.street, row.building, row.cell),),
    )
    with pytest.raises(WorldRefusal, match=r"^address_input$"):
        resolve_home(RawHome("", row.street, row.building), handed)


def test_exchanged_parts_in_both_never_match() -> None:
    built = _held_map()
    row = built.rows[0]
    handed = AddressMap(
        built.version,
        built.sha256,
        (AddressRow(row.street, row.zone, row.building, row.cell),),
    )
    with pytest.raises(WorldRefusal, match=r"^address_input$"):
        resolve_home(RawHome(row.street, row.zone, row.building), handed)


def test_a_row_with_an_empty_cell_is_refused() -> None:
    built = _held_map()
    row = built.rows[0]
    handed = AddressMap(
        built.version,
        built.sha256,
        (AddressRow(row.zone, row.street, row.building, ""),),
    )
    with pytest.raises(WorldRefusal, match=r"^address_input$"):
        resolve_home(_raw(row), handed)


def test_the_same_row_twice_is_matched() -> None:
    built = _held_map()
    row = built.rows[0]
    handed = AddressMap(built.version, built.sha256, (row, row))
    resolved = resolve_home(_raw(row), handed)
    assert resolved.outcome == "matched"
    assert resolved.cell == row.cell


def test_a_matched_other_cell_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    from eii_custodian.worldgen.residence import address as module

    built = _held_map()
    cell = CELLS[0]
    other = next(item.cell for item in built.rows if item.cell != cell)
    real = getattr(module, "_map_indexes", None)
    assert real is not None

    def shifted(address_map: AddressMap):
        by_address, by_cell = real(address_map)
        rewritten = {
            key: ({other} if cells == {cell} else set(cells))
            for key, cells in by_address.items()
        }
        return rewritten, by_cell

    monkeypatch.setattr(module, "_map_indexes", shifted)
    with pytest.raises(WorldRefusal, match=r"^address_round_trip$"):
        homes_through_the_resolver((("invented-person-bb", cell),), built, SEED)


def test_one_index_for_the_whole_call(monkeypatch: pytest.MonkeyPatch) -> None:
    from eii_custodian.worldgen.residence import address as module

    built = _held_map()
    helper = getattr(module, "_map_indexes", None)
    assert helper is not None
    calls = {"n": 0}

    def counted(address_map):
        calls["n"] += 1
        return helper(address_map)

    monkeypatch.setattr(module, "_map_indexes", counted)
    persons = tuple(
        (f"invented-person-{index:02d}", CELLS[index % len(CELLS)])
        for index in range(200)
    )
    homes_through_the_resolver(persons, built, SEED)
    assert calls["n"] == 1


def test_the_index_changes_no_result() -> None:
    built = _held_map()
    persons = tuple(
        (f"invented-person-{index:02d}", CELLS[index % len(CELLS)])
        for index in range(24)
    )
    indexed = homes_through_the_resolver(persons, built, SEED)
    plain = []
    for person_id, cell in persons:
        rows = sorted(
            (row for row in built.rows if row.cell == cell),
            key=lambda row: (row.zone, row.street, row.building),
        )
        pick = (
            __import__("eii_custodian.worldgen.employment.streams", fromlist=["stream"])
            .stream(SEED, f"homes.v1.address:{person_id}")
            .randrange(len(rows))
        )
        row = rows[pick]
        cells = {
            item.cell
            for item in built.rows
            if item.zone == row.zone
            and item.street == row.street
            and item.building == row.building
        }
        plain.append((next(iter(cells)), "resolved"))
    assert tuple(plain) == tuple((item[0], item[1]) for item in indexed)


def test_receipt_refuses_a_token_as_the_source() -> None:
    built = _held_map()
    with pytest.raises(WorldRefusal, match=r"^address_receipt_keys$"):
        address_receipt(built.rows[0].zone, built, ["matched"], records=1)


def test_receipt_refuses_a_person_as_the_version() -> None:
    built = _held_map()
    handed = AddressMap("invented-person-aa", built.sha256, built.rows)
    with pytest.raises(WorldRefusal, match=r"^address_receipt_keys$"):
        address_receipt(SOURCE, handed, ["matched"], records=1)


def test_receipt_refuses_another_hash() -> None:
    built = _held_map()
    handed = AddressMap(built.version, "00" * 32, built.rows)
    with pytest.raises(WorldRefusal, match=r"^address_receipt_keys$"):
        address_receipt(SOURCE, handed, ["matched"], records=1)


def test_receipt_refuses_a_wrong_number_of_records() -> None:
    built = _held_map()
    with pytest.raises(WorldRefusal, match=r"^address_receipt_keys$"):
        address_receipt(SOURCE, built, ["matched"], records=2)


@pytest.mark.parametrize(
    "version",
    [
        "invented-person-aa",
        "invz-abcdef",
        "homes.address.v",
        "homes.address.v0",
        "homes.address.v01",
        "homes.address.v1000",
        "homes.address.v1a",
        "homes.address.v\u0661",
        "homes.address.v1 invented-person-aa",
        "xhomes.address.v1",
        "1",
        "",
    ],
)
def test_receipt_gives_back_only_the_label_of_a_map(version: str) -> None:
    handed = _map(version=version)
    assert handed.sha256 == _digest(version, handed.rows)
    with pytest.raises(WorldRefusal, match=r"^address_receipt_keys$") as caught:
        address_receipt(SOURCE, handed, ["matched"], records=1)
    assert caught.value.__context__ is None


@pytest.mark.parametrize(
    "version", ["homes.address.v1", "homes.address.v12", "homes.address.v999"]
)
def test_receipt_gives_back_the_label_of_a_map(version: str) -> None:
    receipt = address_receipt(SOURCE, _map(version=version), ["matched"], records=1)
    assert receipt["version"] == version


class _RaisingMapping(Mapping):
    """A mapping that raises with a held text at its length or at its keys."""

    def __init__(self, held: str, at_length: bool) -> None:
        self._held = held
        self._at_length = at_length

    def __getitem__(self, key: str) -> object:
        raise KeyError(self._held)

    def __iter__(self):
        if self._at_length:
            return iter(("cell",))
        raise ValueError(self._held)

    def __len__(self) -> int:
        if self._at_length:
            raise ValueError(self._held)
        return 1


@pytest.mark.parametrize(
    "extra",
    [
        _RaisingMapping("INVZ-ABCDEF", at_length=False),
        0,
        False,
        "",
        [],
        ["cell"],
    ],
)
def test_the_door_address_receipt_other_keys(extra: object) -> None:
    built = _held_map()
    _closed(lambda: address_receipt(SOURCE, built, ["matched"], records=1, extra=extra))


def test_receipt_never_asks_the_length_of_the_other_keys() -> None:
    extra = _RaisingMapping("INVZ-ABCDEF", at_length=True)
    with pytest.raises(WorldRefusal, match=r"^address_receipt_keys$") as caught:
        address_receipt(SOURCE, _held_map(), ["matched"], records=1, extra=extra)
    assert (caught.value.__cause__, caught.value.__context__) == (None, None)


def test_receipt_takes_an_empty_mapping() -> None:
    built = _held_map()
    assert address_receipt(SOURCE, built, ["matched"], records=1, extra={}) == (
        address_receipt(SOURCE, built, ["matched"], records=1)
    )


NO_BASE_CELLS = [
    1,
    0,
    -1,
    2**63,
    2**70,
    h3.str_to_int(h3.latlng_to_cell(1, 1, 7)),
    h3.str_to_int(h3.latlng_to_cell(1, 1, 10)),
    # Resolution nine in form, but its base cell number does not exist.
    h3.str_to_int(h3.latlng_to_cell(1, 1, 9)) | (127 << 45),
]


@pytest.mark.parametrize("cell", NO_BASE_CELLS)
def test_a_number_that_is_no_base_cell_is_refused(cell: int) -> None:
    built = _held_map()
    row = built.rows[0]
    rows = (AddressRow(row.zone, row.street, row.building, cell),)
    handed = AddressMap(VERSION, _digest(VERSION, rows), rows)
    points = reference_points(CELLS[:1], SEED)
    calls = (
        lambda: reference_points((cell,), SEED),
        lambda: build_address_map(points, STORED | {cell}, TAKEN, VERSION, SEED),
        lambda: resolve_home(_raw(row), handed),
        lambda: address_of(cell, handed, "invented-person-aa", SEED),
        lambda: address_of(cell, built, "invented-person-aa", SEED),
        lambda: homes_through_the_resolver(
            (("invented-person-aa", cell),), handed, SEED
        ),
        lambda: homes_through_the_resolver(
            (("invented-person-aa", cell),), built, SEED
        ),
        lambda: address_receipt(SOURCE, handed, ["matched"], records=1),
    )
    for call in calls:
        error = _closed(call)
        assert str(cell) not in str(error)


def test_a_point_with_two_owners_is_refused() -> None:
    fine = h3.latlng_to_cell(1, 1, 9)
    both = frozenset({h3.str_to_int(fine), h3.str_to_int(h3.cell_to_parent(fine, 8))})
    lat, lon = h3.cell_to_latlng(fine)
    _closed(lambda: build_address_map(((lon, lat),), both, TAKEN, VERSION, SEED))


def test_a_point_outside_keeps_its_own_refusal() -> None:
    with pytest.raises(WorldRefusal, match=r"^address_point_outside$") as caught:
        build_address_map(((20.5, 20.5),), STORED, TAKEN, VERSION, SEED)
    assert caught.value.__context__ is None


def test_one_text_is_no_collection_of_names() -> None:
    points = reference_points(CELLS[:1], SEED)
    _closed(lambda: build_address_map(points, STORED, "INVZ-ABCDEF", VERSION, SEED))
    _closed(lambda: address_receipt(SOURCE, _held_map(), "matched", records=7))


def test_the_last_draw_before_the_limit_still_counts(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from eii_custodian.worldgen.residence import address as module

    drawn = iter(["ABCDEF"] * 63 + ["GHIJKL", "MNOPQR", "STUVWX"])
    monkeypatch.setattr(module, "_token_body", lambda rng: next(drawn))
    points = reference_points(CELLS[:1], SEED)[:1]
    built = build_address_map(points, STORED, {"INVZ-ABCDEF"}, VERSION, SEED)
    assert built.rows[0].zone == "INVZ-GHIJKL"
