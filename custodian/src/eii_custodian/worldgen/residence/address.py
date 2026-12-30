"""Invented home addresses, a versioned map, and the cell-only resolver."""

from __future__ import annotations

import math
import string
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from random import Random

import h3
from eii_custodian.conformance.constants import ADDRESS_TOKEN_PREFIXES
from eii_custodian.conformance.identifiers import holds_identifier
from eii_custodian.publicdata.frame.checks import FrameError
from eii_custodian.publicdata.frame.grid import atoms, point_cell
from eii_custodian.worldgen.employment.constants import (
    HOMES_ADDRESS_POINTS,
    HOMES_CELL_RESOLUTIONS,
    HOMES_HALFWAY_PARTS,
    HOMES_RECEIPT_VERSION_DIGITS,
    HOMES_TOKEN_LETTERS,
    HOMES_TOKEN_REDRAW_LIMIT,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.streams import stream
from eii_custodian.worldgen.sealed import canonical, sha256

ADDRESS_STREAM = "homes.v1.address"
ZONE_PREFIX, STREET_PREFIX, BUILDING_PREFIX = ADDRESS_TOKEN_PREFIXES
RECEIPT_SOURCE = "invented_homes_address"
RECEIPT_SOURCES = frozenset({RECEIPT_SOURCE})
MATCHED = "matched"
AMBIGUOUS = "ambiguous"
UNRESOLVED = "unresolved"
RESOLVED = "resolved"
STATUS_UNRESOLVED = "unresolved"
ADDRESS_INPUT = "address_input"
VERSION_PREFIX = "homes.address.v"


@dataclass(frozen=True, repr=False)
class RawHome:
    """One invented zone, street and building. The text form names the type only."""

    zone: str
    street: str
    building: str

    def __repr__(self) -> str:
        return "RawHome()"


@dataclass(frozen=True, repr=False)
class AddressRow:
    """One map row: three tokens and the cell that `point_cell` assigned."""

    zone: str
    street: str
    building: str
    cell: int

    def __repr__(self) -> str:
        return "AddressRow()"


@dataclass(frozen=True, repr=False)
class AddressMap:
    """A versioned map of tokens to cells. Points do not survive the build."""

    version: str
    sha256: str
    rows: tuple[AddressRow, ...]

    def __repr__(self) -> str:
        return f"AddressMap(rows={len(self.rows)})"


@dataclass(frozen=True, repr=False)
class Resolved:
    """The cell of one lookup, or an empty cell with a closed outcome."""

    cell: int | None
    outcome: str

    def __repr__(self) -> str:
        return "Resolved()"

    @property
    def status(self) -> str:
        """Contract status for this lookup, as on the generator path."""
        return _status(self.outcome)


@dataclass(frozen=True, repr=False)
class HomePoint:
    """One invented reference point. The text form names the type only."""

    lon: float
    lat: float

    def __repr__(self) -> str:
        return "HomePoint()"

    def __iter__(self) -> Iterator[float]:
        yield self.lon
        yield self.lat

    def __getitem__(self, index: int) -> float:
        return (self.lon, self.lat)[index]


class HomePoints(tuple[HomePoint, ...]):
    """The invented reference points. The text form names the type and a count."""

    def __repr__(self) -> str:
        return f"HomePoints({tuple.__len__(self)})"

    def __str__(self) -> str:
        return self.__repr__()


@dataclass(frozen=True, repr=False)
class HomeResult:
    """One cell-only resolver result. The text form names the type only."""

    cell: int | None
    status: str

    def __repr__(self) -> str:
        return "HomeResult()"

    def __iter__(self) -> Iterator[int | str | None]:
        yield self.cell
        yield self.status

    def __getitem__(self, index: int) -> int | str | None:
        return (self.cell, self.status)[index]

    def __eq__(self, other: object) -> bool:
        if isinstance(other, HomeResult):
            return (self.cell, self.status) == (other.cell, other.status)
        if isinstance(other, tuple):
            return (self.cell, self.status) == other
        return NotImplemented


class HomeResults(tuple[HomeResult, ...]):
    """The resolver results. The text form names the type and a count."""

    def __repr__(self) -> str:
        return f"HomeResults({tuple.__len__(self)})"

    def __str__(self) -> str:
        return self.__repr__()


def _read(handed: object) -> tuple[object, ...]:
    failed = isinstance(handed, str | bytes)
    items: tuple[object, ...] = ()
    try:
        items = tuple(handed)  # type: ignore[arg-type]
    except Exception:
        failed = True
    if failed:
        raise WorldRefusal(ADDRESS_INPUT)
    return items


def _text(value: object) -> str:
    if type(value) is not str:
        raise WorldRefusal(ADDRESS_INPUT)
    return value


def _whole(value: object) -> int:
    if type(value) is not int:
        raise WorldRefusal(ADDRESS_INPUT)
    return value


def _cell(value: object) -> int:
    """One base cell: a real index of a resolution that the frame stores."""
    whole = _whole(value)
    known = False
    try:
        # The library refuses a number that is no cell before it gives a resolution.
        known = h3.get_resolution(h3.int_to_str(whole)) in HOMES_CELL_RESOLUTIONS
    except Exception:
        known = False
    if not known:
        raise WorldRefusal(ADDRESS_INPUT)
    return whole


def _coord(value: object) -> float:
    if type(value) is not float or not math.isfinite(value):
        raise WorldRefusal(ADDRESS_INPUT)
    return value


def _point(item: object) -> tuple[float, float]:
    if type(item) is HomePoint:
        return (_coord(item.lon), _coord(item.lat))
    pair = _read(item)
    if len(pair) != HOMES_HALFWAY_PARTS:
        raise WorldRefusal(ADDRESS_INPUT)
    return (_coord(pair[0]), _coord(pair[1]))


def _part(text: object, prefix: str) -> bool:
    if type(text) is not str or not text.startswith(prefix):
        return False
    body = text[len(prefix) :]
    if len(body) != HOMES_TOKEN_LETTERS:
        return False
    return all("A" <= character <= "Z" for character in body)


def _keyed(seed: str, *parts: object) -> str:
    return sha256(canonical([seed, *parts]))


def _candidates(cell: int) -> list[tuple[float, float]]:
    found: list[tuple[float, float]] = []
    seen: set[tuple[float, float]] = set()
    for atom in atoms(h3.int_to_str(cell)):
        lat, lon = h3.cell_to_latlng(atom)
        corners = h3.cell_to_boundary(atom)
        points = [(lon, lat)]
        for corner_lat, corner_lon in corners:
            points.append(
                (
                    (lon + corner_lon) / HOMES_HALFWAY_PARTS,
                    (lat + corner_lat) / HOMES_HALFWAY_PARTS,
                )
            )
        for point in points:
            if point not in seen:
                seen.add(point)
                found.append(point)
    return found


def reference_points(cells: Iterable[int], seed: str) -> HomePoints:
    """Three invented points for each base cell, in keyed order."""
    seed_text = _text(seed)
    chosen: list[HomePoint] = []
    used: set[tuple[float, float]] = set()
    owned = [_cell(cell) for cell in _read(cells)]
    for cell in sorted(set(owned)):
        ordered = sorted(
            _candidates(cell),
            key=lambda point: _keyed(seed_text, cell, point[0], point[1]),
        )
        taken = 0
        for lon, lat in ordered:
            point = (lon, lat)
            if point in used:
                continue
            used.add(point)
            chosen.append(HomePoint(lon, lat))
            taken += 1
            if taken == HOMES_ADDRESS_POINTS:
                break
        if taken != HOMES_ADDRESS_POINTS:
            raise WorldRefusal("address_point_outside")
    return HomePoints(chosen)


def _token_body(rng: Random) -> str:
    """Six capital letters drawn from the handed stream."""
    return "".join(
        rng.choice(string.ascii_uppercase) for _ in range(HOMES_TOKEN_LETTERS)
    )


def _fresh_token(prefix: str, rng: Random, seen: set[str], taken: set[str]) -> str:
    for _ in range(HOMES_TOKEN_REDRAW_LIMIT):
        token = prefix + _token_body(rng)
        if any(character.isdigit() for character in token):
            raise WorldRefusal("address_collision")
        if (
            token in seen
            or token in taken
            or not token.startswith(prefix)
            or len(token) != len(prefix) + HOMES_TOKEN_LETTERS
        ):
            continue
        seen.add(token)
        return token
    raise WorldRefusal("address_collision")


def _row_payload(row: AddressRow) -> dict[str, object]:
    return {
        "building": row.building,
        "cell": row.cell,
        "street": row.street,
        "zone": row.zone,
    }


def _ordered_rows(rows: Sequence[AddressRow]) -> tuple[AddressRow, ...]:
    return tuple(
        sorted(rows, key=lambda row: (row.zone, row.street, row.building, row.cell))
    )


def _digest(version: str, rows: Sequence[AddressRow]) -> str:
    ordered = [_row_payload(row) for row in _ordered_rows(rows)]
    return sha256(canonical({"rows": ordered, "version": version}))


def _copy_row(row: object) -> AddressRow:
    if type(row) is not AddressRow:
        raise WorldRefusal(ADDRESS_INPUT)
    zone = row.zone
    street = row.street
    building = row.building
    cell = row.cell
    if (
        not _part(zone, ZONE_PREFIX)
        or not _part(street, STREET_PREFIX)
        or not _part(building, BUILDING_PREFIX)
    ):
        raise WorldRefusal(ADDRESS_INPUT)
    return AddressRow(zone, street, building, _cell(cell))


def _copy_map(address_map: object) -> AddressMap:
    if type(address_map) is not AddressMap:
        raise WorldRefusal(ADDRESS_INPUT)
    version = _text(address_map.version)
    digest = _text(address_map.sha256)
    rows = tuple(_copy_row(row) for row in _read(address_map.rows))
    return AddressMap(version, digest, rows)


def _owner(lon: float, lat: float, stored: frozenset[int]) -> int:
    """The one stored cell of a point. Two owners or a failed lookup refuse."""
    failed = False
    cell: int | None = None
    try:
        cell = point_cell(lon, lat, stored)
    except (FrameError, ValueError, OverflowError):
        failed = True
    if failed:
        raise WorldRefusal(ADDRESS_INPUT)
    if cell is None:
        raise WorldRefusal("address_point_outside")
    return cell


def build_address_map(
    points: Sequence[tuple[float, float]],
    stored: frozenset[int],
    taken: Iterable[str],
    version: str,
    seed: str,
) -> AddressMap:
    """Assign tokens and cells. The points end in this function."""
    version_text = _text(version)
    seed_text = _text(seed)
    names = {_text(name) for name in _read(taken)}
    owned = frozenset(_cell(cell) for cell in _read(stored))
    copied = [_point(item) for item in _read(points)]
    if len(copied) != len(set(copied)):
        raise WorldRefusal("address_collision")
    rng = stream(seed_text, ADDRESS_STREAM)
    seen: set[str] = set()
    located: list[tuple[int, float, float]] = []
    for lon, lat in copied:
        located.append((_owner(lon, lat, owned), lon, lat))
    rows: list[AddressRow] = []
    for cell, _lon, _lat in sorted(located):
        rows.append(
            AddressRow(
                _fresh_token(ZONE_PREFIX, rng, seen, names),
                _fresh_token(STREET_PREFIX, rng, seen, names),
                _fresh_token(BUILDING_PREFIX, rng, seen, names),
                cell,
            )
        )
    ordered = _ordered_rows(rows)
    return AddressMap(version_text, _digest(version_text, ordered), ordered)


def _map_indexes(
    address_map: AddressMap,
) -> tuple[dict[tuple[str, str, str], set[int]], dict[int, list[AddressRow]]]:
    by_address: dict[tuple[str, str, str], set[int]] = {}
    by_cell: dict[int, list[AddressRow]] = {}
    for row in address_map.rows:
        key = (row.zone, row.street, row.building)
        by_address.setdefault(key, set()).add(row.cell)
        by_cell.setdefault(row.cell, []).append(row)
    for cell, group in by_cell.items():
        by_cell[cell] = sorted(
            group, key=lambda row: (row.zone, row.street, row.building)
        )
    return by_address, by_cell


def resolve_homes(
    homes: Iterable[RawHome], address_map: AddressMap
) -> tuple[tuple[Resolved, ...], dict[str, object]]:
    """Resolve a batch and bind its receipt to the same checked map snapshot."""
    copied = _copy_map(address_map)
    index, _ = _map_indexes(copied)
    handed = _read(homes)
    results = tuple(_lookup(raw, index) for raw in handed)
    outcomes = tuple(result.outcome for result in results)
    return results, _receipt(RECEIPT_SOURCE, copied, outcomes, len(handed), None)


def resolve_home(raw: RawHome, address_map: AddressMap) -> Resolved:
    """Match one invented address. Ambiguous and unresolved stay unlocated."""
    return _lookup(raw, _map_indexes(_copy_map(address_map))[0])


def _lookup(raw: object, index: Mapping[tuple[str, str, str], set[int]]) -> Resolved:
    if type(raw) is not RawHome:
        raise WorldRefusal(ADDRESS_INPUT)
    zone, street, building = raw.zone, raw.street, raw.building
    if type(zone) is not str or type(street) is not str or type(building) is not str:
        raise WorldRefusal(ADDRESS_INPUT)
    if (
        not _part(zone, ZONE_PREFIX)
        or not _part(street, STREET_PREFIX)
        or not _part(building, BUILDING_PREFIX)
    ):
        return Resolved(None, UNRESOLVED)
    cells = index.get((zone, street, building))
    if not cells:
        return Resolved(None, UNRESOLVED)
    if len(cells) > 1:
        return Resolved(None, AMBIGUOUS)
    return Resolved(next(iter(cells)), MATCHED)


def address_of(
    cell: int, address_map: AddressMap, person_id: str, seed: str
) -> RawHome:
    """Pick one of the cell's rows by the homes address stream."""
    owned = _cell(cell)
    person = _text(person_id)
    seed_text = _text(seed)
    copied = _copy_map(address_map)
    rows = _map_indexes(copied)[1].get(owned, [])
    if not rows:
        raise WorldRefusal("address_round_trip")
    pick = stream(seed_text, f"{ADDRESS_STREAM}:{person}").randrange(len(rows))
    row = rows[pick]
    return RawHome(row.zone, row.street, row.building)


def _status(outcome: str) -> str:
    return RESOLVED if outcome == MATCHED else STATUS_UNRESOLVED


def _person_pair(item: object) -> tuple[str, int]:
    pair = _read(item)
    if len(pair) != HOMES_HALFWAY_PARTS:
        raise WorldRefusal(ADDRESS_INPUT)
    return (_text(pair[0]), _cell(pair[1]))


def homes_through_the_resolver(
    persons: Sequence[tuple[str, int]],
    address_map: AddressMap,
    seed: str,
) -> HomeResults:
    """Resolve each person's pick once. A changed cell is refused."""
    seed_text = _text(seed)
    copied = _copy_map(address_map)
    handed = [_person_pair(item) for item in _read(persons)]
    seen: set[str] = set()
    for person_id, _cell in handed:
        if person_id in seen:
            raise WorldRefusal("homes_person_duplicate")
        seen.add(person_id)
    by_address, by_cell = _map_indexes(copied)
    pairs: list[HomeResult] = []
    for person_id, cell in handed:
        rows = by_cell.get(cell, [])
        if not rows:
            raise WorldRefusal("address_round_trip")
        pick = stream(seed_text, f"{ADDRESS_STREAM}:{person_id}").randrange(len(rows))
        row = rows[pick]
        cells = by_address.get((row.zone, row.street, row.building), set())
        if len(cells) != 1:
            raise WorldRefusal("address_round_trip")
        found = next(iter(cells))
        if found != cell:
            raise WorldRefusal("address_round_trip")
        pairs.append(HomeResult(found, _status(MATCHED)))
    return HomeResults(pairs)


def _version_label(value: str) -> bool:
    """Only the label of a map: the closed prefix and a short plain number."""
    number = value.removeprefix(VERSION_PREFIX)
    return (
        value != number
        and 0 < len(number) <= HOMES_RECEIPT_VERSION_DIGITS
        and number[0] != "0"
        and all("0" <= character <= "9" for character in number)
    )


def address_receipt(
    source: str,
    address_map: AddressMap,
    outcomes: Sequence[str],
    records: int,
    extra: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Source, version, hash and the three counts. No other key is accepted."""
    return _receipt(_text(source), _copy_map(address_map), outcomes, records, extra)


def _receipt(
    source_text: str,
    copied: AddressMap,
    outcomes: Sequence[str],
    records: int,
    extra: Mapping[str, object] | None,
) -> dict[str, object]:
    """Both callers supply the owned copy, never a second read of the input."""
    counted = _whole(records)
    names = [_text(outcome) for outcome in _read(outcomes)]
    if extra is not None:
        if not isinstance(extra, Mapping):
            raise WorldRefusal(ADDRESS_INPUT)
        if _read(extra):
            raise WorldRefusal("address_receipt_keys")
    if source_text not in RECEIPT_SOURCES or not _version_label(copied.version):
        raise WorldRefusal("address_receipt_keys")
    if copied.sha256 != _digest(copied.version, copied.rows):
        raise WorldRefusal("address_receipt_keys")
    matched = sum(1 for outcome in names if outcome == MATCHED)
    ambiguous = sum(1 for outcome in names if outcome == AMBIGUOUS)
    unresolved = sum(1 for outcome in names if outcome == UNRESOLVED)
    if matched + ambiguous + unresolved != counted or counted != len(names):
        raise WorldRefusal("address_receipt_keys")
    return {
        "source": source_text,
        "version": copied.version,
        "sha256": copied.sha256,
        "matched": matched,
        "ambiguous": ambiguous,
        "unresolved": unresolved,
    }


def refuse_raw_address(text: str) -> None:
    """Refuse a text that holds an invented address token."""
    if holds_identifier(_text(text)):
        raise WorldRefusal("address_in_output")
