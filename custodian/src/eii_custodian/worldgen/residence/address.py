"""Invented home addresses, a versioned map, and the cell-only resolver."""

from __future__ import annotations

import hashlib
import json
import string
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from random import Random

import h3
from eii_custodian.conformance.constants import ADDRESS_TOKEN_PREFIXES
from eii_custodian.publicdata.frame.grid import atoms, point_cell
from eii_custodian.worldgen.employment.constants import (
    HOMES_ADDRESS_POINTS,
    HOMES_HALFWAY_PARTS,
    HOMES_TOKEN_LETTERS,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.streams import stream

ADDRESS_STREAM = "homes.v1.address"
ZONE_PREFIX, STREET_PREFIX, BUILDING_PREFIX = ADDRESS_TOKEN_PREFIXES
RECEIPT_KEYS = (
    "source",
    "version",
    "sha256",
    "matched",
    "ambiguous",
    "unresolved",
)
MATCHED = "matched"
AMBIGUOUS = "ambiguous"
UNRESOLVED = "unresolved"
RESOLVED = "resolved"
STATUS_UNRESOLVED = "unresolved"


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


def _keyed(seed: str, *parts: object) -> str:
    payload = json.dumps([seed, *parts], ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode()).hexdigest()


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


def reference_points(
    cells: Iterable[int], seed: str
) -> tuple[tuple[float, float], ...]:
    """Three invented points for each base cell, in keyed order."""
    chosen: list[tuple[float, float]] = []
    used: set[tuple[float, float]] = set()
    for cell in sorted(set(cells)):
        ordered = sorted(
            _candidates(cell), key=lambda point: _keyed(seed, cell, point[0], point[1])
        )
        taken = 0
        for point in ordered:
            if point in used:
                continue
            used.add(point)
            chosen.append(point)
            taken += 1
            if taken == HOMES_ADDRESS_POINTS:
                break
        if taken != HOMES_ADDRESS_POINTS:
            raise WorldRefusal("address_point_outside")
    return tuple(chosen)


def _token_body(rng: Random) -> str:
    """Six capital letters drawn from the handed stream."""
    return "".join(
        rng.choice(string.ascii_uppercase) for _ in range(HOMES_TOKEN_LETTERS)
    )


def _fresh_token(prefix: str, rng: Random, seen: set[str], taken: set[str]) -> str:
    token = prefix + _token_body(rng)
    if (
        any(character.isdigit() for character in token)
        or token in seen
        or token in taken
        or not token.startswith(prefix)
        or len(token) != len(prefix) + HOMES_TOKEN_LETTERS
    ):
        raise WorldRefusal("address_collision")
    seen.add(token)
    return token


def _canonical(version: str, rows: Sequence[AddressRow]) -> str:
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
    return json.dumps(
        {"rows": ordered, "version": version},
        ensure_ascii=True,
        separators=(",", ":"),
        sort_keys=True,
    )


def build_address_map(
    points: Sequence[tuple[float, float]],
    stored: frozenset[int],
    taken: Iterable[str],
    version: str,
    seed: str,
) -> AddressMap:
    """Assign tokens and cells. The points end in this function."""
    names = set(taken)
    rng = stream(seed, ADDRESS_STREAM)
    seen: set[str] = set()
    located: list[tuple[int, float, float]] = []
    for lon, lat in points:
        cell = point_cell(lon, lat, stored)
        if cell is None:
            raise WorldRefusal("address_point_outside")
        located.append((cell, lon, lat))
    assigned: dict[tuple[float, float], AddressRow] = {}
    for cell, lon, lat in sorted(located):
        assigned[(lon, lat)] = AddressRow(
            _fresh_token(ZONE_PREFIX, rng, seen, names),
            _fresh_token(STREET_PREFIX, rng, seen, names),
            _fresh_token(BUILDING_PREFIX, rng, seen, names),
            cell,
        )
    rows = tuple(assigned[(lon, lat)] for _cell, lon, lat in located)
    digest = hashlib.sha256(_canonical(version, rows).encode()).hexdigest()
    return AddressMap(version, digest, rows)


def resolve_home(raw: RawHome, address_map: AddressMap) -> Resolved:
    """Match one invented address. Ambiguous and unresolved stay unlocated."""
    if raw.zone == "" or raw.street == "" or raw.building == "":
        return Resolved(None, UNRESOLVED)
    cells = {
        row.cell
        for row in address_map.rows
        if row.zone == raw.zone
        and row.street == raw.street
        and row.building == raw.building
    }
    if not cells:
        return Resolved(None, UNRESOLVED)
    if len(cells) > 1:
        return Resolved(None, AMBIGUOUS)
    return Resolved(next(iter(cells)), MATCHED)


def address_of(
    cell: int, address_map: AddressMap, person_id: str, seed: str
) -> RawHome:
    """Pick one of the cell's rows by the homes address stream."""
    rows = sorted(
        (row for row in address_map.rows if row.cell == cell),
        key=lambda row: (row.zone, row.street, row.building),
    )
    if not rows:
        raise WorldRefusal("address_round_trip")
    pick = stream(seed, f"{ADDRESS_STREAM}:{person_id}").randrange(len(rows))
    row = rows[pick]
    return RawHome(row.zone, row.street, row.building)


def _status(outcome: str) -> str:
    return RESOLVED if outcome == MATCHED else STATUS_UNRESOLVED


def homes_through_the_resolver(
    persons: Sequence[tuple[str, int]],
    address_map: AddressMap,
    seed: str,
) -> tuple[tuple[int | None, str], ...]:
    """Resolve each person's pick once. A changed cell is refused."""
    pairs: list[tuple[int | None, str]] = []
    for person_id, cell in sorted(persons, key=lambda item: item[0]):
        raw = address_of(cell, address_map, person_id, seed)
        resolved = resolve_home(raw, address_map)
        if resolved.outcome != MATCHED or resolved.cell != cell:
            raise WorldRefusal("address_round_trip")
        pairs.append((resolved.cell, _status(resolved.outcome)))
    return tuple(pairs)


def address_receipt(
    source: str,
    address_map: AddressMap,
    outcomes: Sequence[str],
    extra: Mapping[str, object] | None = None,
) -> dict[str, object]:
    """Source, version, hash and the three counts. No other key is accepted."""
    if extra:
        raise WorldRefusal("address_receipt_keys")
    matched = sum(1 for outcome in outcomes if outcome == MATCHED)
    ambiguous = sum(1 for outcome in outcomes if outcome == AMBIGUOUS)
    unresolved = sum(1 for outcome in outcomes if outcome == UNRESOLVED)
    if matched + ambiguous + unresolved != len(outcomes):
        raise WorldRefusal("address_receipt_keys")
    return {
        "source": source,
        "version": address_map.version,
        "sha256": address_map.sha256,
        "matched": matched,
        "ambiguous": ambiguous,
        "unresolved": unresolved,
    }


def refuse_raw_address(text: str) -> None:
    """Refuse a text that holds an invented address token."""
    folded = text.upper()
    if any(prefix in folded for prefix in ADDRESS_TOKEN_PREFIXES):
        raise WorldRefusal("address_in_output")
