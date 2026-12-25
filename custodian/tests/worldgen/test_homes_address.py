"""H6: invented addresses, the versioned map, and the cell-only resolver."""

from __future__ import annotations

import json
import re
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
    handed = AddressMap(
        built.version,
        built.sha256,
        (
            *built.rows,
            AddressRow(first.zone, first.street, first.building, second.cell),
        ),
    )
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
    handed = AddressMap(
        built.version,
        built.sha256,
        (
            *built.rows,
            AddressRow(first.zone, first.street, first.building, second.cell),
        ),
    )
    outcomes = [
        resolve_home(_raw(other), handed).outcome,
        resolve_home(_raw(first), handed).outcome,
        resolve_home(RawHome("", "", ""), handed).outcome,
    ]
    receipt = address_receipt(SOURCE, handed, outcomes)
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
    receipt = address_receipt(SOURCE, built, outcomes)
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
    with pytest.raises(WorldRefusal, match=r"^address_collision$"):
        build_address_map(
            reference_points(CELLS, SEED),
            STORED,
            TAKEN | {built.rows[0].zone},
            VERSION,
            SEED,
        )
    with pytest.raises(WorldRefusal, match=r"^address_collision$"):
        build_address_map(
            reference_points(CELLS, SEED),
            STORED,
            TAKEN | {built.rows[0].street},
            VERSION,
            SEED,
        )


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
    changed = AddressMap(
        built.version,
        built.sha256,
        (*built.rows, *twins),
    )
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
    handed = AddressMap(built.version, built.sha256, (*built.rows, twin))
    resolved = resolve_home(_raw(twin), handed)
    assert resolved.outcome == "matched"
    assert resolved.cell == first.cell
    receipt = address_receipt(SOURCE, handed, [resolved.outcome])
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
    handed = AddressMap(
        built.version,
        built.sha256,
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
    receipt = address_receipt(SOURCE, built, ["matched"])
    assert list(receipt) == [
        "source",
        "version",
        "sha256",
        "matched",
        "ambiguous",
        "unresolved",
    ]
    with pytest.raises(WorldRefusal, match=r"^address_receipt_keys$"):
        address_receipt(SOURCE, built, ["matched"], extra={"cell": 1})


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
