"""One invented address build in a process of its own. Prints nothing.

It gets one root folder and stays in it: `input` for what it reads, `output` for what
it publishes, `work`, `temp` and `home` for all else. A refusal that a test asks for is
said by an exit number alone. The leaks near the end belong to the control of the search.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from tempfile import NamedTemporaryFile

from builders import person, write_catalogue
from residence_swap_fixture import AS_OF, SEED, base_request

import h3
from eii_custodian.publicdata.frame.grid import point_cell
from eii_custodian.worldgen.adapters.residence_swap import (
    RawAddressResidence,
    SwapRefusal,
    inject_residence_swap,
)
from eii_custodian.worldgen.residence.address import (
    AddressMap,
    AddressRow,
    build_address_map,
    reference_points,
)
from eii_custodian.worldgen.sealed import canonical, sha256

VERSION = "homes.address.v1"
OTHER_VERSION = "homes.address.v2"
TAKEN: tuple[str, ...] = ()
MAP_SEED = "invented-homes-seed"
# Three bodies that stand in no word of a report and in no row of the table.
UNKNOWN = ("INVZ-QVKXJW", "INVS-WJXQZK", "INVB-ZQXVKJ")
PEOPLE = 69
VOLUME = 69
HALVES = 2
SIDES = 6
INNER_LAT = 1.0
INNER_LON = 1.0
INNER_RES = 9
DISK = 2
BORDER_PEOPLE = 12
LARGE_TABLE_ROWS = 57
UNKNOWN_PERSON = 68
AMBIGUOUS_PERSON = 69
TOKEN_PARTS = 3
LETTERS = 6
# A build that ends with a raw address and a raw point in its error text.
LOUD = "loud"
# A build that ends without a word, by an exit that no other failure has.
QUIET = "quiet"
QUIET_EXIT = 7
# The same, with a raw token left in one of its folders.
QUIET_LEAKS = {f"quiet_{name}": name for name in ("input", "work", "output")}
# The door refused version and hash of its table.
RECEIPT_EXIT = 8
RECEIPT_REASON = "address_receipt_keys"
# A build that ends well and holds a raw token in the version of its receipt alone.
LEAKY = "leaky"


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


def invented_cells() -> tuple[int, ...]:
    """Nineteen invented resolution-nine cells: one inner cell and two rings."""
    centre = h3.latlng_to_cell(INNER_LAT, INNER_LON, INNER_RES)
    cells = tuple(h3.str_to_int(cell) for cell in sorted(h3.grid_disk(centre, DISK)))
    if len(cells) != 19:
        raise SystemExit("cell_count")
    return cells


def inner_cell(cells: tuple[int, ...]) -> int:
    centre = h3.str_to_int(h3.latlng_to_cell(INNER_LAT, INNER_LON, INNER_RES))
    if centre not in cells:
        raise SystemExit("inner_cell")
    neighbours = {
        h3.str_to_int(item)
        for item in h3.grid_disk(h3.int_to_str(centre), 1)
        if h3.str_to_int(item) != centre
    }
    if len(neighbours) != SIDES or not neighbours <= set(cells):
        raise SystemExit("inner_neighbours")
    return centre


def border_points(cell: int) -> tuple[tuple[float, float], ...]:
    """Six shared corners and six side middles of one hex, as lon/lat."""
    boundary = h3.cell_to_boundary(h3.int_to_str(cell))
    if len(boundary) != SIDES:
        raise SystemExit("border_shape")
    corners = tuple((lon, lat) for lat, lon in boundary)
    middles = []
    for index, (lat, lon) in enumerate(boundary):
        nlat, nlon = boundary[(index + 1) % SIDES]
        middles.append(((lon + nlon) / HALVES, (lat + nlat) / HALVES))
    return corners + tuple(middles)


def border_seed(index: int) -> str:
    """A seed text of its own for the one-point table of border point index."""
    return f"{MAP_SEED}-border-{index}"


def _tokens(rows: tuple[AddressRow, ...]) -> tuple[str, ...]:
    names: list[str] = []
    for row in rows:
        names.extend((row.zone, row.street, row.building))
    if len(names) != TOKEN_PARTS * len(rows):
        raise SystemExit("token_count")
    return tuple(names)


def all_points(
    reverse: bool,
) -> tuple[
    tuple[int, ...],
    frozenset[int],
    tuple[tuple[float, float], ...],
    tuple[tuple[float, float], ...],
]:
    """The invented cells, stored set, canonical borders and handed points."""
    cells = invented_cells()
    stored = frozenset(cells)
    inner = inner_cell(cells)
    borders = border_points(inner)
    references = tuple(reference_points(cells, MAP_SEED))
    points = tuple(reversed(references + borders)) if reverse else references + borders
    if len(set(points)) != len(points):
        raise SystemExit("point_collision")
    return cells, stored, borders, points


def combined_tables(
    reverse_points: bool,
) -> tuple[
    tuple[int, ...],
    frozenset[int],
    tuple[tuple[float, float], ...],
    tuple[tuple[float, float], ...],
    AddressMap,
    tuple[AddressRow, ...],
    tuple[AddressRow, ...],
    AddressMap,
]:
    """Large table of 69 points, twelve one-point tables, and all their rows."""
    cells, stored, borders, points = all_points(reverse_points)
    built = build_address_map(points, stored, TAKEN, VERSION, MAP_SEED)
    taken = list(TAKEN) + list(_tokens(built.rows))
    border_rows: list[AddressRow] = []
    for index, point in enumerate(borders, start=1):
        one = build_address_map(
            (point,), stored, tuple(taken), VERSION, border_seed(index)
        )
        if len(one.rows) != 1:
            raise SystemExit("border_row")
        row = one.rows[0]
        border_rows.append(row)
        taken.extend(_tokens((row,)))
    chosen = built.rows[:LARGE_TABLE_ROWS]
    if len(border_rows) != BORDER_PEOPLE or len(chosen) != LARGE_TABLE_ROWS:
        raise SystemExit("row_count")
    rows = built.rows + tuple(border_rows)
    if {name[-LETTERS:] for name in UNKNOWN} & {n[-LETTERS:] for n in _tokens(rows)}:
        raise SystemExit("unknown_in_table")
    table = AddressMap(VERSION, _digest(VERSION, rows), rows)
    return cells, stored, borders, points, built, tuple(border_rows), chosen, table


def _plant_map(
    built: AddressMap,
    border_rows: tuple[AddressRow, ...],
    borders: tuple[tuple[float, float], ...],
    plant: str,
    stored: frozenset[int],
) -> AddressMap:
    if plant == "":
        return built
    if plant in ("version", LEAKY):
        rows = built.rows
        return AddressMap(OTHER_VERSION, _digest(OTHER_VERSION, rows), rows)
    rows = list(built.rows)
    if plant == "row_cell":
        target = next(row for row in rows if row.cell != inner_cell(tuple(stored)))
        other = next(cell for cell in sorted(stored) if cell != target.cell)
        rows = [
            AddressRow(row.zone, row.street, row.building, other)
            if row == target
            else row
            for row in rows
        ]
    elif plant == "border_cell":
        row = border_rows[0]
        point = borders[0]
        expected = point_cell(point[0], point[1], stored)
        neighbour = next(
            cell
            for cell in sorted(stored)
            if cell != expected
            and cell
            in {
                h3.str_to_int(item)
                for item in h3.grid_disk(h3.int_to_str(inner_cell(tuple(stored))), 1)
            }
        )
        rows = [
            AddressRow(item.zone, item.street, item.building, neighbour)
            if item == row
            else item
            for item in rows
        ]
    else:
        raise SystemExit("plant")
    ordered = tuple(rows)
    return AddressMap(built.version, _digest(built.version, ordered), ordered)


def _people(
    border_rows: tuple[AddressRow, ...],
    chosen: tuple[AddressRow, ...],
    reverse: bool,
) -> tuple[RawAddressResidence, ...]:
    ordered_rows = list(border_rows) + list(chosen)
    if len(ordered_rows) != PEOPLE:
        raise SystemExit("people_count")
    homes = []
    for index, row in enumerate(ordered_rows, start=1):
        homes.append(
            RawAddressResidence(
                person(index), row.zone, row.street, row.building, "family", AS_OF
            )
        )
    unknown = replace(
        homes[UNKNOWN_PERSON - 1],
        zone=UNKNOWN[0],
        street=UNKNOWN[1],
        building=UNKNOWN[2],
    )
    twin_source = ordered_rows[AMBIGUOUS_PERSON - 1]
    ambiguous = replace(
        homes[AMBIGUOUS_PERSON - 1],
        zone=twin_source.zone,
        street=twin_source.street,
        building=twin_source.building,
    )
    held = [*homes[: UNKNOWN_PERSON - 1], unknown, ambiguous]
    if reverse:
        held.reverse()
    return tuple(held)


def _ambiguous_map(
    built: AddressMap, twin_source: AddressRow, stored: frozenset[int]
) -> AddressMap:
    other = next(cell for cell in sorted(stored) if cell != twin_source.cell)
    rows = (
        *built.rows,
        AddressRow(twin_source.zone, twin_source.street, twin_source.building, other),
    )
    return AddressMap(built.version, _digest(built.version, rows), rows)


def door_label(plant: str) -> tuple[str, str]:
    """Version and hash of the table that the door gets, by the digest of this file."""
    _cells, stored, borders, _points, _built, border_rows, chosen, table = (
        combined_tables(False)
    )
    planted = _plant_map(table, border_rows, borders, plant, stored)
    held = _ambiguous_map(planted, chosen[-1], stored)
    return held.version, held.sha256


def _order_rows(built: AddressMap, reverse: bool) -> AddressMap:
    rows = tuple(reversed(built.rows)) if reverse else built.rows
    return AddressMap(built.version, built.sha256, rows)


def _write(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")


def _leak_temp(_root: Path) -> None:
    with NamedTemporaryFile("w", delete=False) as handle:
        handle.write(UNKNOWN[0])


def _leak_version(root: Path) -> None:
    manifest = root / "output" / "swap" / "adapter_manifest.json"
    text = manifest.read_text(encoding="utf-8")
    _write(manifest, text.replace(OTHER_VERSION, UNKNOWN[0]))


# One way out of a build each; the build ends well, so nothing but a search finds it.
LEAKS: dict[str, Callable[[Path], None]] = {
    "stdout": lambda _: print(UNKNOWN[0]),
    "stderr": lambda _: print(UNKNOWN[0], file=sys.stderr),
    "input": lambda root: _write(root / "input" / "note.txt", UNKNOWN[0]),
    "work": lambda _: _write(Path("note.txt"), UNKNOWN[0]),
    "output": lambda root: _write(root / "output" / "note.txt", UNKNOWN[0]),
    "temp": _leak_temp,
    "home": lambda _: _write(Path.home() / ".note", UNKNOWN[0]),
    "file_name": lambda root: _write(root / "input" / UNKNOWN[0], ""),
    "folder_name": lambda _: Path(UNKNOWN[0]).mkdir(),
    "link_target": lambda root: (root / "output" / "to").symlink_to(UNKNOWN[0]),
    LEAKY: _leak_version,
    # Without a raw value: what a build may not do at all.
    "link": lambda _: Path("link").symlink_to("nowhere"),
    "beside": lambda root: _write(root.parent / "note.txt", ""),
    "word": lambda _: print("word"),
}


def run(settings: dict[str, object]) -> None:
    root = Path(str(settings["root"]))
    reverse = bool(settings["reverse"])
    plant = str(settings["plant"])
    dest = root / "output"
    inputs = root / "input"
    dest.mkdir()
    inputs.mkdir()
    cells, stored, borders, _points, _built, border_rows, chosen, table = (
        combined_tables(reverse)
    )
    if plant in QUIET_LEAKS:
        LEAKS[QUIET_LEAKS[plant]](root)
    if plant == QUIET or plant in QUIET_LEAKS:
        raise SystemExit(QUIET_EXIT)
    if plant == LOUD:
        raise ValueError(f"{UNKNOWN[0]} {chosen[0].street} {borders[0]}")
    changed = "" if plant in LEAKS and plant != LEAKY else plant
    people = _people(border_rows, chosen, reverse)
    planted = _plant_map(table, border_rows, borders, changed, stored)
    held = _order_rows(_ambiguous_map(planted, chosen[-1], stored), reverse)
    request = base_request(inputs)
    write_catalogue(
        request.cell_catalogue,
        tuple(
            (str(cell), str(h3.get_resolution(h3.int_to_str(cell))), "true")
            for cell in cells
        ),
    )
    try:
        inject_residence_swap(
            replace(
                request,
                raw_rows=people,
                address_map=held,
                volume_envelope=VOLUME,
                output_dir=dest / "swap",
                link_output=dest / "link",
                seed=SEED,
            )
        )
    except SwapRefusal as refusal:
        if refusal.reason != RECEIPT_REASON:
            raise
        raise SystemExit(RECEIPT_EXIT) from None
    if plant in LEAKS:
        LEAKS[plant](root)


def main(argv: list[str]) -> None:
    if len(argv) != 2:
        raise SystemExit("settings")
    payload = json.loads(argv[1])
    if type(payload) is not dict:
        raise SystemExit("settings")
    run(payload)


if __name__ == "__main__":
    main(sys.argv)
