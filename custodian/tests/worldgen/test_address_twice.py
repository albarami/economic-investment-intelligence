"""S4-T05: the same invented addresses in two processes give the same files."""

from __future__ import annotations

import csv
import json
import os
import subprocess
import sys
from collections import Counter
from functools import cache
from pathlib import Path
from typing import NoReturn

import pytest
from address_build import UNKNOWN, combined_tables, door_label
from builders import person

import h3
from eii_custodian.publicdata.frame.grid import atoms, point_cell
from eii_custodian.worldgen.reproduce import compare_builds, require_empty_destinations
from eii_custodian.worldgen.residence.address import AddressRow
from eii_custodian.worldgen.sealed import SealedWorldError

REPO = Path(__file__).resolve().parents[3]
PROGRAM = Path(__file__).resolve().parent / "fixtures" / "address_build.py"
PYTHONPATH = os.pathsep.join(
    (
        str(REPO / "custodian" / "src"),
        str(REPO / "core" / "src"),
        str(REPO / "custodian" / "tests" / "conformance"),
        str(REPO / "custodian" / "tests" / "linkage"),
        str(REPO / "custodian" / "tests" / "worldgen" / "fixtures"),
    )
)
# Seeds 1 and 5: on this interpreter hash("invented-owner-shift") is even under
# 1 and odd under 5, so a billionth-of-a-degree plant takes two directions.
# Seeds 1 and 7 are both even here, and the hash-order of located points differs
# between 1 and 5.
HASH_A = "1"
HASH_B = "5"
ZONE_A = "UTC"
ZONE_B = "Asia/Qatar"
PUBLISHED = (
    "link/linkage_report.json",
    "link/linked_job_month.csv",
    "link/linked_resident_month.csv",
    "swap/adapter_manifest.json",
    "swap/bundle/coverage.json",
    "swap/bundle/feed_manifest.json",
    "swap/bundle/residence.csv",
)
LINK_NAMES = tuple(name for name in PUBLISHED if name.startswith("link/"))
SWAP_NAMES = tuple(name for name in PUBLISHED if name.startswith("swap/"))
BORDER_PEOPLE = 12
PEOPLE = 69
UNKNOWN_PERSON = 68
AMBIGUOUS_PERSON = 69
RESOLVED_MINIMUM = 0.97
INNER_LAT = 1.0
INNER_LON = 1.0
INNER_RES = 9
DISK = 2
SIDES = 6
HALVES = 2
TOKEN_PREFIX = 5
LETTER_PLACES = (5, 6, 7)
WHOLE_TOKEN_KIND = "whole-token"
LETTERS_KIND = "six-letters"
LONGITUDE_KIND = "longitude-six"
UNKNOWN_KIND = "unknown-token"
UNKNOWN_LETTERS_KIND = "unknown-letters"


INNER_TESTS = """
import test_address_twice as outer
from address_build import LOUD


def test_child_that_prints(tmp_path):
    outer._clean_pair(tmp_path, plant=LOUD)


def test_child_that_fails(tmp_path):
    outer._clean_pair(tmp_path, plant="no such plant")


def test_border():
    point = outer._borders(outer._inner(outer._cells()))[0]
    outer._finer_cell("border point 1", *point, frozenset())


def test_tables(monkeypatch):
    def broken(reverse):
        raise ValueError(str(outer.UNKNOWN))

    monkeypatch.setattr(outer, "combined_tables", broken)
    outer._needles.cache_clear()
    outer._needles()
"""
INNER_CODES = (
    "right: child_printed_raw",
    "right: child_failed",
    "border point 1: border_owner",
    "needle_tables",
)


def _settings(
    dest: Path, inputs: Path, *, reverse: bool, plant: str
) -> dict[str, object]:
    return {
        "dest": str(dest),
        "inputs": str(inputs),
        "reverse_points": reverse,
        "reverse_people": reverse,
        "reverse_rows": reverse,
        "plant": plant,
    }


def _closed_env(hashseed: str, zone: str) -> dict[str, str]:
    path = os.environ.get("PATH", "")
    return {
        "PATH": path,
        "PYTHONPATH": PYTHONPATH,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": hashseed,
        "TZ": zone,
        "LANG": "C",
        "LC_ALL": "C",
    }


def _run(
    dest: Path,
    inputs: Path,
    cwd: Path,
    *,
    reverse: bool,
    plant: str,
    hashseed: str,
    zone: str,
) -> subprocess.CompletedProcess[str]:
    cwd.mkdir(parents=True, exist_ok=True)
    inputs.mkdir(parents=True, exist_ok=True)
    return subprocess.run(
        [
            sys.executable,
            "-P",
            str(PROGRAM),
            json.dumps(_settings(dest, inputs, reverse=reverse, plant=plant)),
        ],
        cwd=cwd,
        env=_closed_env(hashseed, zone),
        capture_output=True,
        text=True,
        check=False,
    )


def _refuse(code: str) -> NoReturn:
    """End a test with a closed code alone: no traceback, so no argument is shown."""
    pytest.fail(code, pytrace=False)


def _judge(side: str, done: subprocess.CompletedProcess[str]) -> None:
    """Search what a build printed first; then say only the side and a closed code."""
    if _holds((done.stdout + done.stderr).encode(), _needles()):
        _refuse(f"{side}: child_printed_raw")
    if done.returncode != 0:
        _refuse(f"{side}: child_failed")


def _clean_pair(root: Path, plant: str = "") -> tuple[Path, Path, str, str]:
    left = root / "left"
    right = root / "right"
    require_empty_destinations(left, right)
    first = _run(
        left,
        root / "inputs-left",
        root / "cwd-left",
        reverse=False,
        plant="",
        hashseed=HASH_A,
        zone=ZONE_A,
    )
    second = _run(
        right,
        root / "inputs-right",
        root / "cwd-right",
        reverse=True,
        plant=plant,
        hashseed=HASH_B,
        zone=ZONE_B,
    )
    _judge("left", first)
    _judge("right", second)
    return left, right, first.stdout + first.stderr, second.stdout + second.stderr


def _names(root: Path) -> tuple[str, ...]:
    found = [
        path.relative_to(root).as_posix() for path in root.rglob("*") if path.is_file()
    ]
    return tuple(sorted(found))


def _differs(left: Path, right: Path) -> tuple[str, ...]:
    names = set(_names(left)) | set(_names(right))
    changed = []
    for name in sorted(names):
        a = left / name
        b = right / name
        if not a.is_file() or not b.is_file() or a.read_bytes() != b.read_bytes():
            changed.append(name)
    return tuple(changed)


def _cells() -> tuple[int, ...]:
    centre = h3.latlng_to_cell(INNER_LAT, INNER_LON, INNER_RES)
    return tuple(h3.str_to_int(cell) for cell in sorted(h3.grid_disk(centre, DISK)))


def _inner(cells: tuple[int, ...]) -> int:
    return h3.str_to_int(h3.latlng_to_cell(INNER_LAT, INNER_LON, INNER_RES))


def _borders(cell: int) -> tuple[tuple[float, float], ...]:
    boundary = h3.cell_to_boundary(h3.int_to_str(cell))
    corners = tuple((lon, lat) for lat, lon in boundary)
    middles = []
    for index, (lat, lon) in enumerate(boundary):
        nlat, nlon = boundary[(index + 1) % SIDES]
        middles.append(((lon + nlon) / HALVES, (lat + nlat) / HALVES))
    return corners + tuple(middles)


def _finer_cell(place: str, lon: float, lat: float, stored: frozenset[int]) -> int:
    """The finer-grid owner, from atoms and point_cell, not from address.py."""
    try:
        fine = h3.latlng_to_cell(lat, lon, 9)
        owners = [cell for cell in stored if fine in atoms(h3.int_to_str(cell))]
        found = point_cell(lon, lat, stored)
    except Exception:
        owners, found = [], None
    if found is None or owners != [found]:
        _refuse(f"{place}: border_owner")
    return found


def _residence(root: Path) -> list[dict[str, str]]:
    path = root / "swap" / "bundle" / "residence.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _receipt(root: Path) -> dict[str, object]:
    text = (root / "swap" / "adapter_manifest.json").read_text(encoding="utf-8")
    return dict(json.loads(text)["address_receipt"])


def _tokens(rows: tuple[AddressRow, ...]) -> tuple[str, ...]:
    names: list[str] = []
    for row in rows:
        names.extend((row.zone, row.street, row.building))
    return tuple(names)


def _cut(value: float, places: int) -> str:
    text = format(value, ".16f")
    whole, frac = text.split(".", 1)
    return f"{whole}.{frac[:places]}"


def _coord_forms(value: float) -> tuple[str, ...]:
    forms = [str(value)]
    for places in LETTER_PLACES:
        forms.append(_cut(value, places))
        forms.append(format(value, f".{places}f"))
    unique: list[str] = []
    for form in forms:
        if form not in unique:
            unique.append(form)
    return tuple(unique)


@cache
def _needles() -> tuple[str, ...]:
    """Every address and coordinate of the same tables, rebuilt in this process."""
    texts: list[str] = []
    try:
        _cells_used, _stored, _borders_used, points, built, border_rows, _chosen, _t = (
            combined_tables(False)
        )
        for token in (*_tokens(built.rows), *_tokens(border_rows), *UNKNOWN):
            texts.extend((token, token[TOKEN_PREFIX:]))
        for lon, lat in points:
            texts.extend((*_coord_forms(lon), *_coord_forms(lat)))
    except (Exception, SystemExit):
        texts = []
    if not texts:
        _refuse("needle_tables")
    return tuple(texts)


def _holds(blob: bytes, needles: tuple[str, ...]) -> bool:
    text = blob.decode("utf-8", "replace")
    return any(needle and needle in text for needle in needles)


def _surfaces(
    left: Path, right: Path, printed_a: str, printed_b: str, evidence: Path
) -> dict[str, bytes]:
    surfaces: dict[str, bytes] = {
        "printed-left": printed_a.encode(),
        "printed-right": printed_b.encode(),
        "first.sha256": (evidence / "first.sha256").read_bytes(),
        "second.sha256": (evidence / "second.sha256").read_bytes(),
    }
    for root, label in ((left, "left"), (right, "right")):
        for name in _names(root):
            surfaces[f"{label}/{name}"] = (root / name).read_bytes()
    return surfaces


def test_t1_two_clean_builds_match(tmp_path: Path) -> None:
    left, right, _out_a, _out_b = _clean_pair(tmp_path)
    assert _names(left) == PUBLISHED
    assert _names(right) == PUBLISHED
    assert set(LINK_NAMES) == {name for name in PUBLISHED if name.startswith("link/")}
    assert set(SWAP_NAMES) == {name for name in PUBLISHED if name.startswith("swap/")}
    assert len(LINK_NAMES) == 3
    assert len(SWAP_NAMES) == 4
    hashes = compare_builds(left, right, tmp_path / "evidence")
    assert tuple(row.name for row in hashes) == PUBLISHED
    assert (tmp_path / "evidence" / "first.sha256").read_bytes() == (
        tmp_path / "evidence" / "second.sha256"
    ).read_bytes()


def test_t2_border_cells_follow_the_finer_grid(tmp_path: Path) -> None:
    left, right, _a, _b = _clean_pair(tmp_path)
    cells = _cells()
    stored = frozenset(cells)
    inner = _inner(cells)
    neighbours = {
        h3.str_to_int(item)
        for item in h3.grid_disk(h3.int_to_str(inner), 1)
        if h3.str_to_int(item) != inner
    }
    assert len(neighbours) == SIDES
    assert neighbours <= stored
    borders = _borders(inner)
    assert len(borders) == BORDER_PEOPLE
    for root in (left, right):
        rows = {row["person_id"]: row for row in _residence(root)}
        for index, (lon, lat) in enumerate(borders, start=1):
            ident = person(index)
            expected = str(_finer_cell(f"border point {index}", lon, lat, stored))
            assert rows[ident]["residence_cell"] == expected, f"border point {index}"
            assert rows[ident]["cell_status"] == "resolved", f"border point {index}"


def test_t2_the_large_table_follows_the_finer_grid() -> None:
    """The cells of all 69 points, inner ones too: the table does not say which."""
    _needles()  # refuses with a closed code when the tables can not be made
    _cells_used, stored, _borders_used, points, built, _rows, _chosen, table = (
        combined_tables(False)
    )
    expected = Counter(
        _finer_cell(f"table point {index}", lon, lat, stored)
        for index, (lon, lat) in enumerate(points, start=1)
    )
    assert Counter(row.cell for row in built.rows) == expected
    assert len(table.rows) == len(points) + BORDER_PEOPLE


@pytest.mark.parametrize(
    "plant,expected",
    [
        ("version", ("swap/adapter_manifest.json",)),
        (
            "row_cell",
            (
                "swap/adapter_manifest.json",
                "swap/bundle/feed_manifest.json",
                "swap/bundle/residence.csv",
            ),
        ),
        (
            "border_cell",
            (
                "link/linked_resident_month.csv",
                "swap/adapter_manifest.json",
                "swap/bundle/feed_manifest.json",
                "swap/bundle/residence.csv",
            ),
        ),
    ],
)
def test_t3_planted_mismatch(
    tmp_path: Path, plant: str, expected: tuple[str, ...]
) -> None:
    left, right, _a, _b = _clean_pair(tmp_path, plant=plant)
    changed = _differs(left, right)
    assert changed == expected
    for root, laid in ((left, ""), (right, plant)):
        receipt = _receipt(root)
        assert (receipt["version"], receipt["sha256"]) == door_label(laid)
    with pytest.raises(SealedWorldError, match=r"^REPRO_BYTES$"):
        compare_builds(left, right, tmp_path / "evidence")
    assert (tmp_path / "evidence" / "first.sha256").is_file()
    assert (tmp_path / "evidence" / "second.sha256").is_file()


def test_t4_unplaced_homes_stay_unlocated(tmp_path: Path) -> None:
    left, right, _a, _b = _clean_pair(tmp_path)
    unknown_id = person(UNKNOWN_PERSON)
    ambiguous_id = person(AMBIGUOUS_PERSON)
    for root in (left, right):
        rows = _residence(root)
        assert len(rows) == PEOPLE
        by_id = {row["person_id"]: row for row in rows}
        unresolved = [row for row in rows if row["cell_status"] == "unresolved"]
        resolved = [row for row in rows if row["cell_status"] == "resolved"]
        assert len(unresolved) == 2
        assert {row["person_id"] for row in unresolved} == {unknown_id, ambiguous_id}
        assert by_id[unknown_id]["residence_cell"] == ""
        assert by_id[ambiguous_id]["residence_cell"] == ""
        assert all(row["residence_cell"] == "" for row in unresolved)
        for ident, row in by_id.items():
            if ident in {unknown_id, ambiguous_id}:
                continue
            assert row["cell_status"] == "resolved"
            assert row["residence_cell"] != ""
        assert len(resolved) / len(rows) > RESOLVED_MINIMUM
        receipt = _receipt(root)
        assert receipt["matched"] == PEOPLE - 2
        assert receipt["ambiguous"] == 1
        assert receipt["unresolved"] == 1
        assert (
            receipt["matched"] + receipt["ambiguous"] + receipt["unresolved"] == PEOPLE
        )
    compare_builds(left, right, tmp_path / "evidence")


def test_t5_no_address_or_coordinate_leaves(tmp_path: Path) -> None:
    left, right, printed_a, printed_b = _clean_pair(tmp_path)
    compare_builds(left, right, tmp_path / "evidence")
    needles = _needles()
    surfaces = _surfaces(left, right, printed_a, printed_b, tmp_path / "evidence")
    leaked = [name for name, data in surfaces.items() if _holds(data, needles)]
    assert leaked == []
    sample = next(iter(surfaces))
    (
        _cells_used,
        _stored,
        _borders_used,
        points,
        _built,
        _border_rows,
        _chosen,
        table,
    ) = combined_tables(False)
    token = table.rows[0].zone
    letters = token[TOKEN_PREFIX:]
    lon_six = format(points[0][0], ".6f")
    proofs = (
        (WHOLE_TOKEN_KIND, token.encode()),
        (LETTERS_KIND, letters.encode()),
        (LONGITUDE_KIND, lon_six.encode()),
        *((f"{UNKNOWN_KIND}-{n}", t.encode()) for n, t in enumerate(UNKNOWN)),
        *(
            (f"{UNKNOWN_LETTERS_KIND}-{n}", t[TOKEN_PREFIX:].encode())
            for n, t in enumerate(UNKNOWN)
        ),
    )
    for kind, laid in proofs:
        planted = dict(surfaces)
        planted[sample] = planted[sample] + laid
        found = [name for name, data in planted.items() if _holds(data, needles)]
        assert found == [sample], kind


def test_t6_a_failure_names_no_address(tmp_path: Path) -> None:
    """Four failures are reported by a real pytest; none of them holds a raw value."""
    (tmp_path / "test_inner.py").write_text(INNER_TESTS, encoding="utf-8")
    (tmp_path / "inner.ini").write_text("[pytest]\n", encoding="utf-8")
    env = _closed_env(HASH_A, ZONE_A)
    env["PYTHONPATH"] = os.pathsep.join((str(Path(__file__).parent), PYTHONPATH))
    done = subprocess.run(
        [
            sys.executable,
            "-P",
            "-m",
            "pytest",
            "-c",
            "inner.ini",
            "--rootdir=.",
            "--basetemp=inner",
            "-p",
            "no:cacheprovider",
            "--tb=long",
            "test_inner.py",
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    reported = done.stdout + done.stderr
    held = _holds(reported.encode(), _needles())
    four = "4 failed" in reported
    missing = [code for code in INNER_CODES if code not in reported]
    assert four
    assert not held
    assert missing == []
