"""S4-T05: the same invented addresses in two processes give the same files.

Nothing raw may reach a report. Each build is searched, prints, file names and files,
before the next one starts. Every test ends through one door, `_closed`: a failure of
any kind leaves it as a closed code, without a value, a message or a traceback.
"""

from __future__ import annotations

import csv
import io
import json
import logging
import os
import re
import subprocess
import sys
import traceback
import warnings
from collections import Counter
from collections.abc import Callable
from contextlib import redirect_stderr, redirect_stdout
from functools import cache, wraps
from pathlib import Path
from typing import NoReturn

import pytest
from address_build import QUIET_EXIT, UNKNOWN, combined_tables, door_label
from builders import person

import h3
from eii_custodian.publicdata.frame.grid import atoms, point_cell
from eii_custodian.worldgen.reproduce import compare_builds, require_empty_destinations
from eii_custodian.worldgen.residence.address import AddressMap, AddressRow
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
TABLE_POINTS = 69
TABLE_ROWS = 81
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
# A closed code of the program: letters with an underscore. No address and no
# coordinate has this form, nor has the six-letter body of a token.
CLOSED_WORD = re.compile(r"[A-Za-z]+(?:_[A-Za-z]+)+")

type Tables = tuple[
    tuple[int, ...],
    frozenset[int],
    tuple[tuple[float, float], ...],
    tuple[tuple[float, float], ...],
    AddressMap,
    tuple[AddressRow, ...],
    tuple[AddressRow, ...],
    AddressMap,
]


INNER_TESTS = """
import logging
import warnings

import pytest

pytest.register_assert_rewrite("test_address_twice")

import test_address_twice as outer
from address_build import LEAKY, LOUD, QUIET

RAW = str(outer.UNKNOWN)
MANIFEST = ("swap/adapter_manifest.json",)


def broken(*_args):
    raise ValueError(RAW)


def loud_rows(_root):
    print(RAW)
    logging.getLogger("inner").error(RAW)
    return [{"person_id": RAW}]


def warned_rows(_root):
    warnings.warn(RAW)
    return []


def swap_first_plant(monkeypatch, plant):
    real = outer._run

    def run(dest, *args, **kwargs):
        if dest.name == "left":
            kwargs["plant"] = plant
        return real(dest, *args, **kwargs)

    monkeypatch.setattr(outer, "_run", run)


def test_right_prints(tmp_path):
    outer._clean_pair(tmp_path, plant=LOUD)


def test_right_fails(tmp_path):
    outer._clean_pair(tmp_path, plant=QUIET)


def test_left_prints(tmp_path, monkeypatch):
    swap_first_plant(monkeypatch, LOUD)
    outer._clean_pair(tmp_path)


def test_left_fails(tmp_path, monkeypatch):
    swap_first_plant(monkeypatch, QUIET)
    outer._clean_pair(tmp_path, plant=LOUD)


def test_file_leaks(tmp_path):
    outer.test_t3_planted_mismatch(tmp_path, LEAKY, MANIFEST)


def test_name_leaks(tmp_path):
    (tmp_path / outer.UNKNOWN[0]).mkdir()
    outer._search_files("left", tmp_path)


def test_receipt_leaks(tmp_path, monkeypatch):
    monkeypatch.setattr(outer, "_search_files", lambda *_: None, raising=False)
    outer.test_t3_planted_mismatch(tmp_path, LEAKY, MANIFEST)


def test_border():
    point = outer._borders(outer._inner(outer._cells()))[0]
    outer._finer_cell("border point 1", *point, frozenset())


def test_needles(monkeypatch):
    monkeypatch.setattr(outer, "combined_tables", broken)
    outer._needles.cache_clear()
    outer._needles()


def test_tables_after_needles(monkeypatch):
    outer._needles()
    monkeypatch.setattr(outer, "combined_tables", broken)
    outer.test_t2_the_large_table_follows_the_finer_grid()


def test_proofs_after_needles(tmp_path, monkeypatch):
    outer._needles()
    monkeypatch.setattr(outer, "combined_tables", broken)
    outer.test_t5_no_address_or_coordinate_leaves(tmp_path)


def test_label_after_needles(tmp_path, monkeypatch):
    outer._needles()
    monkeypatch.setattr(outer, "door_label", broken)
    outer.test_t3_planted_mismatch(tmp_path, "version", MANIFEST)


def test_raw_assertion(tmp_path, monkeypatch):
    monkeypatch.setattr(outer, "_residence", loud_rows)
    outer.test_t4_unplaced_homes_stay_unlocated(tmp_path)


def test_raw_warning(tmp_path, monkeypatch):
    monkeypatch.setattr(outer, "_residence", warned_rows)
    outer.test_t4_unplaced_homes_stay_unlocated(tmp_path)


def test_raw_print(monkeypatch):
    real = outer.combined_tables

    def loud(reverse):
        print(RAW)
        return real(reverse)

    outer._needles()
    monkeypatch.setattr(outer, "combined_tables", loud)
    outer.test_t2_the_large_table_follows_the_finer_grid()
"""
# What the report of each inner test says, and nothing else.
INNER_CODES = {
    "test_right_prints": "right: child_printed_raw",
    "test_right_fails": f"right: child_failed exit {QUIET_EXIT}",
    "test_left_prints": "left: child_printed_raw",
    "test_left_fails": f"left: child_failed exit {QUIET_EXIT}",
    "test_file_leaks": "right: file_holds_raw",
    "test_name_leaks": "left: file_holds_raw",
    "test_receipt_leaks": "right: receipt_mismatch",
    "test_border": "border point 1: border_owner",
    "test_needles": "needle_tables",
    "test_tables_after_needles": "combined_tables",
    "test_proofs_after_needles": "combined_tables",
    "test_label_after_needles": "door_label",
    "test_raw_assertion": "AssertionError at test_address_twice.py",
    "test_raw_warning": "UserWarning at test_address_twice.py from test_inner.py",
    "test_raw_print": "test_printed",
}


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
        errors="replace",
        check=False,
    )


def _refuse(code: str) -> NoReturn:
    """End a test with a closed code alone: no traceback, so no argument is shown."""
    pytest.fail(code, pytrace=False)


def _demand(held: bool, code: str) -> None:
    """A check whose failure names the case and never the two values."""
    if not held:
        _refuse(code)


def _shielded[T](code: str, make: Callable[[], T]) -> T:
    """Call a maker of raw values; its error ends here, outside the handler."""
    made: list[T] = []
    try:
        made.append(make())
    except (Exception, SystemExit):
        made.clear()
    if not made:
        _refuse(code)
    return made[0]


def _described(error: BaseException) -> str:
    """Kind, closed code and place of an error; its text and its arguments stay out."""
    parts = [type(error).__name__]
    if CLOSED_WORD.fullmatch(str(error)):
        parts.append(str(error))
    places = [
        f"{Path(frame.f_code.co_filename).name}:{line}"
        for frame, line in traceback.walk_tb(error.__traceback__)
    ]
    own = [place for place in places if place.startswith("test_address_twice.py:")]
    parts.append("at " + own[-1])
    if places[-1] != own[-1]:
        parts.append("from " + places[-1])
    return " ".join(parts)


def _outcome(body: Callable[[], None]) -> str:
    """Run a test with every way into a report shut; give a closed code or nothing."""
    code = ""
    printed = io.StringIO()
    silenced = logging.root.manager.disable
    logging.disable(logging.CRITICAL)
    try:
        with redirect_stdout(printed), redirect_stderr(printed):
            with warnings.catch_warnings():
                warnings.simplefilter("error")
                body()
    except pytest.fail.Exception as error:
        code = str(error.msg) if not error.pytrace else _described(error)
    except (Exception, SystemExit) as error:
        code = _described(error)
    finally:
        logging.disable(silenced)
    if not code and printed.getvalue():
        code = "test_printed"
    return code


CLOSED_TESTS: set[str] = set()


def _closed[**P](test: Callable[P, None]) -> Callable[P, None]:
    """The one door of every test here: what fails inside leaves as a closed code."""

    @wraps(test)
    def shut(*args: P.args, **kwargs: P.kwargs) -> None:
        code = _outcome(lambda: test(*args, **kwargs))
        if code:
            _refuse(code)

    CLOSED_TESTS.add(test.__name__)
    return shut


def _why(done: subprocess.CompletedProcess[str]) -> str:
    """Exit, closed code and place of a failed build, from output already searched."""
    parts = [f"exit {done.returncode}"]
    last = (done.stderr.strip().splitlines() or [""])[-1]
    word = last.rpartition(": ")[2]
    if CLOSED_WORD.fullmatch(word):
        parts.append(word)
    places = re.findall(r'File "[^"]*?(\w+\.py)", line (\d+)', done.stderr)
    if places:
        parts.append("at " + ":".join(places[-1]))
    return " ".join(parts)


def _search_files(side: str, root: Path) -> None:
    """Search the name and the bytes of everything that a build left."""
    needles = _needles()
    for path in sorted(root.rglob("*")):
        blob = path.relative_to(root).as_posix().encode() + b"\n"
        if path.is_file():
            blob += path.read_bytes()
        _demand(not _holds(blob, needles), f"{side}: file_holds_raw")


def _judge(side: str, done: subprocess.CompletedProcess[str], root: Path) -> None:
    """Search all that a build printed and left, before anything else is asked of it."""
    if _holds((done.stdout + done.stderr).encode(), _needles()):
        _refuse(f"{side}: child_printed_raw")
    _search_files(side, root)
    if done.returncode != 0:
        _refuse(f"{side}: child_failed {_why(done)}")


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
    _judge("left", first, left)
    second = _run(
        right,
        root / "inputs-right",
        root / "cwd-right",
        reverse=True,
        plant=plant,
        hashseed=HASH_B,
        zone=ZONE_B,
    )
    _judge("right", second, right)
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

    def owned() -> tuple[list[int], int | None]:
        fine = h3.latlng_to_cell(lat, lon, 9)
        owners = [cell for cell in stored if fine in atoms(h3.int_to_str(cell))]
        return owners, point_cell(lon, lat, stored)

    owners, found = _shielded(f"{place}: border_owner", owned)
    if found is None or owners != [found]:
        _refuse(f"{place}: border_owner")
    return found


def _tables() -> Tables:
    """The tables of the builds, made again in this process for a test."""
    return _shielded("combined_tables", lambda: combined_tables(False))


def _require_receipt(side: str, root: Path, plant: str) -> None:
    """Version and hash in the receipt are those of the table that this side got."""
    label = _shielded("door_label", lambda: door_label(plant))
    receipt = _receipt(root)
    held = (receipt["version"], receipt["sha256"]) == label
    _demand(held, f"{side}: receipt_mismatch")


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

    def made() -> tuple[str, ...]:
        texts: list[str] = []
        _cells_used, _stored, _borders_used, points, built, border_rows, _chosen, _t = (
            combined_tables(False)
        )
        for token in (*_tokens(built.rows), *_tokens(border_rows), *UNKNOWN):
            texts.extend((token, token[TOKEN_PREFIX:]))
        for lon, lat in points:
            texts.extend((*_coord_forms(lon), *_coord_forms(lat)))
        return tuple(texts)

    texts = _shielded("needle_tables", made)
    _demand(bool(texts) and all(texts), "needle_tables")
    return texts


def _holds(blob: bytes, needles: tuple[str, ...]) -> bool:
    text = blob.decode("utf-8", "replace")
    return any(needle in text for needle in needles)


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
        surfaces[f"names-{label}"] = "\n".join(_names(root)).encode()
        for name in _names(root):
            surfaces[f"{label}/{name}"] = (root / name).read_bytes()
    return surfaces


@_closed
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


@_closed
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
    _demand(len(borders) == BORDER_PEOPLE, "border points: count")
    for root in (left, right):
        rows = {row["person_id"]: row for row in _residence(root)}
        for index, (lon, lat) in enumerate(borders, start=1):
            ident = person(index)
            expected = str(_finer_cell(f"border point {index}", lon, lat, stored))
            row = rows[ident]
            _demand(row["residence_cell"] == expected, f"border point {index}: cell")
            _demand(row["cell_status"] == "resolved", f"border point {index}: status")


@_closed
def test_t2_the_large_table_follows_the_finer_grid() -> None:
    """The cells of all 69 points, inner ones too: the table does not say which."""
    _cells_used, stored, _borders_used, points, built, _rows, _chosen, table = _tables()
    _demand(len(points) == TABLE_POINTS, "large table: points")
    _demand(len(table.rows) == TABLE_ROWS, "large table: rows")
    expected = Counter(
        _finer_cell(f"table point {index}", lon, lat, stored)
        for index, (lon, lat) in enumerate(points, start=1)
    )
    _demand(Counter(row.cell for row in built.rows) == expected, "large table: cells")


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
@_closed
def test_t3_planted_mismatch(
    tmp_path: Path, plant: str, expected: tuple[str, ...]
) -> None:
    left, right, _a, _b = _clean_pair(tmp_path, plant=plant)
    changed = _differs(left, right)
    assert changed == expected
    _require_receipt("left", left, "")
    _require_receipt("right", right, plant)
    with pytest.raises(SealedWorldError, match=r"^REPRO_BYTES$"):
        compare_builds(left, right, tmp_path / "evidence")
    assert (tmp_path / "evidence" / "first.sha256").is_file()
    assert (tmp_path / "evidence" / "second.sha256").is_file()


@_closed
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


@_closed
def test_t5_no_address_or_coordinate_leaves(tmp_path: Path) -> None:
    left, right, printed_a, printed_b = _clean_pair(tmp_path)
    compare_builds(left, right, tmp_path / "evidence")
    needles = _needles()
    surfaces = _surfaces(left, right, printed_a, printed_b, tmp_path / "evidence")
    leaked = [name for name, data in surfaces.items() if _holds(data, needles)]
    _demand(leaked == [], "surfaces: raw value")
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
    ) = _tables()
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
        _demand(found == [sample], f"proof: {kind}")


@_closed
def test_t6_a_failure_names_no_address(tmp_path: Path) -> None:
    """A real pytest reports each failure by its own closed code, in the longest form."""
    own = {name for name in globals() if name.startswith("test_")}
    _demand(own == CLOSED_TESTS, "a test without the closed door")
    (tmp_path / "test_inner.py").write_text(INNER_TESTS, encoding="utf-8")
    (tmp_path / "inner.ini").write_text("[pytest]\n", encoding="utf-8")
    env = _closed_env(HASH_A, ZONE_A)
    env["PYTHONPATH"] = os.pathsep.join((str(Path(__file__).parent), PYTHONPATH))
    env["COLUMNS"] = "300"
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
            "--showlocals",
            "-rA",
            "test_inner.py",
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        errors="replace",
        check=False,
    )
    reported = done.stdout + done.stderr
    _demand(not _holds(reported.encode(), _needles()), "inner report: raw value")
    _demand(done.returncode == 1, "inner report: exit is not 1")
    said = dict(
        re.findall(r"^FAILED test_inner\.py::(\w+) - Failed: (.+)$", reported, re.M)
    )
    for name, code in INNER_CODES.items():
        found = re.sub(r"(\.py):\d+", r"\1", said.get(name, ""))
        _demand(found == code, f"inner report: {name}")
    _demand(len(said) == len(INNER_CODES), "inner report: another failure")
    _demand(f" {len(said)} failed in " in reported, "inner report: another outcome")
    started = sorted(
        path.name for path in (tmp_path / "inner").glob("test_left_*0/cwd*")
    )
    _demand(started == ["cwd-left", "cwd-left"], "inner report: a second build ran")
