"""S4-T05: the same invented addresses in two processes give the same files.

Nothing raw may reach a report. Each build gets one root folder, and `_build` alone
starts it: the whole root and both streams are searched before its exit is judged and
before the next build starts. Every test ends through one door, `closed_door.closed`:
what leaves it is a member of one closed list, and nothing else.
"""

from __future__ import annotations

import ast
import csv
import json
import os
import re
import subprocess
import sys
from collections import Counter
from collections.abc import Iterator
from functools import cache
from pathlib import Path

import pytest
from address_build import (
    QUIET_EXIT,
    RECEIPT_EXIT,
    UNKNOWN,
    combined_tables,
    door_label,
)
from builders import person
from closed_door import CLOSED_TESTS, Code, closed, demand, refuse, shielded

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
BORDER_CODES = tuple(Code[f"T2_BORDER_{n:02d}"] for n in range(1, BORDER_PEOPLE + 1))
# The exits of a build that have a code of their own; any other exit is FAILED.
KNOWN_EXITS = {QUIET_EXIT: "QUIET", RECEIPT_EXIT: "RECEIPT_REFUSED"}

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


# Run by a real pytest inside T7. `door` puts a test behind the closed door, or leaves
# it open to show that the plant would speak. Each open way has a token of its own.
INNER_TESTS = """
import logging
import os
import sys
import threading
import warnings

import closed_door
import pytest
import test_address_twice as outer
from address_build import LEAKS, LEAKY, LOUD, QUIET, QUIET_LEAKS
from closed_door import Code

RAW = outer.UNKNOWN[0]
TOKENS = outer._way_tokens()
MANIFEST = ("swap/adapter_manifest.json",)


def door(test):
    return closed_door.closed(test) if os.environ["INNER_DOOR"] == "shut" else test


# The ways out of a build. A failed left build must keep the right one from starting.
LEFT = [*sorted(LEAKS), LOUD, QUIET, *QUIET_LEAKS]


@pytest.mark.parametrize("plant", LEFT)
@door
def test_left_build(tmp_path, plant):
    outer._clean_pair(tmp_path, left_plant=plant)


RIGHT = ["input", "work", LEAKY, LOUD, QUIET, *QUIET_LEAKS]


@pytest.mark.parametrize("plant", RIGHT)
@door
def test_right_build(tmp_path, plant):
    outer._clean_pair(tmp_path, plant=plant)


# The ways out of pytest.
def fail_with(value):
    raise ValueError("no value in this text")


class Dropped:
    def __init__(self, value):
        self.value = value

    def __del__(self):
        raise ValueError(self.value)


@door
def test_way_assertion():
    assert TOKENS["assertion"] == ""


@door
def test_way_error_text():
    raise ValueError(TOKENS["error_text"])


@door
def test_way_error_note():
    error = ValueError("no value in this text")
    error.add_note(TOKENS["error_note"])
    raise error


@door
def test_way_error_cause():
    raise ValueError("no value in this text") from KeyError(TOKENS["error_cause"])


@door
def test_way_error_class():
    raise type(TOKENS["error_class"], (Exception,), {})()


@door
def test_way_file_name():
    exec(compile("raise ValueError", TOKENS["file_name"] + ".py", "exec"))


@door
def test_way_argument():
    fail_with(TOKENS["argument"])


@door
def test_way_fail_traced():
    pytest.fail(TOKENS["fail_traced"], pytrace=True)


@door
def test_way_fail_untraced():
    pytest.fail(TOKENS["fail_untraced"], pytrace=False)


@door
def test_way_fail_traced_empty():
    pytest.fail("", pytrace=True)


@door
def test_way_fail_untraced_empty():
    pytest.fail("", pytrace=False)


@door
def test_way_skip():
    pytest.skip(TOKENS["skip"])


@door
def test_way_xfail():
    pytest.xfail(TOKENS["xfail"])


@door
def test_way_system_exit():
    raise SystemExit(TOKENS["system_exit"])


@door
def test_way_warning():
    warnings.warn(TOKENS["warning"])


@door
def test_way_warning_nested():
    with warnings.catch_warnings():
        warnings.simplefilter("always")
        warnings.warn(TOKENS["warning_nested"])


@door
def test_way_warning_like_a_code():
    # Letters with an underscore: the form that a pattern once took for a code.
    warnings.simplefilter("error")
    warnings.warn("bad_" + TOKENS["warning_like_a_code"][outer.TOKEN_PREFIX :])


@door
def test_way_print():
    print(TOKENS["print"])


@door
def test_way_print_error():
    print(TOKENS["print_error"], file=sys.stderr)


@door
def test_way_print_held_back():
    sys.__stdout__.write(TOKENS["print_held_back"])


@door
def test_way_descriptor():
    os.write(1, TOKENS["descriptor"].encode())


@door
def test_way_log():
    logging.getLogger("inner").error(TOKENS["log"])
    raise ValueError("no value in this text")


@door
def test_way_dropped_object():
    Dropped(TOKENS["dropped_object"])


@door
def test_way_thread():
    thread = threading.Thread(target=fail_with, args=(1,), name=TOKENS["thread"])
    thread.start()
    thread.join()


# What the door takes for a refusal of its own.
@closed_door.closed
def test_refusal_with_a_text():
    raise closed_door._Refusal(RAW)


@closed_door.closed
def test_refusal_with_an_equal_text():
    raise closed_door._Refusal(Code.T4_ROW_COUNT.value)


@closed_door.closed
def test_nothing_wrong():
    pass


# The makers of raw values, called after the search list is held.
def broken(*_args):
    raise ValueError(RAW)


def test_needles(tmp_path, monkeypatch):
    monkeypatch.setattr(outer, "combined_tables", broken)
    outer._needles.cache_clear()
    outer.test_t5_no_address_or_coordinate_leaves(tmp_path)


def test_tables(monkeypatch):
    outer._needles()
    monkeypatch.setattr(outer, "combined_tables", broken)
    outer.test_t2_the_large_table_follows_the_finer_grid()


def test_proofs(tmp_path, monkeypatch):
    outer._needles()
    monkeypatch.setattr(outer, "combined_tables", broken)
    outer.test_t5_no_address_or_coordinate_leaves(tmp_path)


def test_label(tmp_path, monkeypatch):
    monkeypatch.setattr(outer, "door_label", broken)
    outer.test_t3_planted_mismatch(tmp_path, "version", MANIFEST)


def test_owner(monkeypatch):
    monkeypatch.setattr(outer, "point_cell", broken)
    outer.test_t2_the_large_table_follows_the_finer_grid()


def test_receipt(tmp_path, monkeypatch):
    # With the search blinded, the receipt alone finds the leaky build.
    monkeypatch.setattr(outer, "_holds", lambda *_: False)
    outer.test_t3_planted_mismatch(tmp_path, LEAKY, MANIFEST)


# Two neighbouring checks of T4: each is told from the other.
def test_row_count(tmp_path, monkeypatch):
    monkeypatch.setattr(outer, "_residence", lambda _: [{"person_id": RAW}])
    outer.test_t4_unplaced_homes_stay_unlocated(tmp_path)


def test_unresolved_count(tmp_path, monkeypatch):
    rows = [{"person_id": RAW, "cell_status": "resolved"}] * outer.PEOPLE
    monkeypatch.setattr(outer, "_residence", lambda _: rows)
    outer.test_t4_unplaced_homes_stay_unlocated(tmp_path)


@door
def test_way_zz_session_exit():
    # The last one, for with the door open it ends the run.
    pytest.exit(TOKENS["zz_session_exit"])
"""
# Every way of pytest that can show a value. The two empty failures show none.
OPEN_WAYS = (
    "assertion",
    "error_text",
    "error_note",
    "error_cause",
    "error_class",
    "file_name",
    "argument",
    "fail_traced",
    "fail_untraced",
    "skip",
    "xfail",
    "system_exit",
    "warning",
    "warning_nested",
    "warning_like_a_code",
    "print",
    "print_error",
    "print_held_back",
    "descriptor",
    "log",
    "dropped_object",
    "thread",
    "zz_session_exit",
)
# What the door makes of a way that ends the test well; of any other it makes one code.
SOFT_WAYS = {
    "warning": Code.WARNED,
    "warning_nested": Code.WARNED,
    "print": Code.PRINTED,
    "print_error": Code.PRINTED,
    "print_held_back": Code.PRINTED,
    "descriptor": Code.PRINTED,
    "dropped_object": Code.STRAY_ERROR,
    "thread": Code.STRAY_ERROR,
}
# What the report of each inner test says, and nothing else.
INNER_CODES = {
    "test_left_build[stdout]": Code.LEFT_PRINTED_RAW,
    "test_left_build[stderr]": Code.LEFT_PRINTED_RAW,
    "test_left_build[loud]": Code.LEFT_PRINTED_RAW,
    "test_left_build[input]": Code.LEFT_HOLDS_RAW,
    "test_left_build[work]": Code.LEFT_HOLDS_RAW,
    "test_left_build[output]": Code.LEFT_HOLDS_RAW,
    "test_left_build[temp]": Code.LEFT_HOLDS_RAW,
    "test_left_build[home]": Code.LEFT_HOLDS_RAW,
    "test_left_build[file_name]": Code.LEFT_HOLDS_RAW,
    "test_left_build[folder_name]": Code.LEFT_HOLDS_RAW,
    "test_left_build[link_target]": Code.LEFT_HOLDS_RAW,
    "test_left_build[leaky]": Code.LEFT_HOLDS_RAW,
    "test_left_build[quiet_input]": Code.LEFT_HOLDS_RAW,
    "test_left_build[quiet_work]": Code.LEFT_HOLDS_RAW,
    "test_left_build[quiet_output]": Code.LEFT_HOLDS_RAW,
    "test_left_build[link]": Code.LEFT_ODD_ENTRY,
    "test_left_build[beside]": Code.LEFT_OUTSIDE,
    "test_left_build[quiet]": Code.LEFT_QUIET,
    "test_left_build[word]": Code.LEFT_PRINTED,
    "test_right_build[loud]": Code.RIGHT_PRINTED_RAW,
    "test_right_build[input]": Code.RIGHT_HOLDS_RAW,
    "test_right_build[work]": Code.RIGHT_HOLDS_RAW,
    "test_right_build[leaky]": Code.RIGHT_HOLDS_RAW,
    "test_right_build[quiet_input]": Code.RIGHT_HOLDS_RAW,
    "test_right_build[quiet_work]": Code.RIGHT_HOLDS_RAW,
    "test_right_build[quiet_output]": Code.RIGHT_HOLDS_RAW,
    "test_right_build[quiet]": Code.RIGHT_QUIET,
    **{f"test_way_{name}": SOFT_WAYS.get(name, Code.UNEXPECTED) for name in OPEN_WAYS},
    "test_way_fail_traced_empty": Code.UNEXPECTED,
    "test_way_fail_untraced_empty": Code.UNEXPECTED,
    "test_refusal_with_a_text": Code.UNEXPECTED,
    "test_refusal_with_an_equal_text": Code.UNEXPECTED,
    "test_needles": Code.NEEDLES,
    "test_tables": Code.TABLES,
    "test_proofs": Code.TABLES,
    "test_label": Code.LABEL,
    "test_owner": Code["T2_TABLE_OWNER"],
    "test_receipt": Code.RIGHT_RECEIPT,
    "test_row_count": Code["T4_ROW_COUNT"],
    "test_unresolved_count": Code["T4_UNRESOLVED_COUNT"],
}


@cache
def _way_tokens() -> dict[str, str]:
    """A token of the table for each way out of pytest, no two alike."""
    return dict(zip(OPEN_WAYS, _tokens(_tables()[-1].rows), strict=False))


def _environment(root: Path, hashseed: str, zone: str) -> dict[str, str]:
    return {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": PYTHONPATH,
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONHASHSEED": hashseed,
        "TZ": zone,
        "LANG": "C",
        "LC_ALL": "C",
        "HOME": str(root / "home"),
        "TMPDIR": str(root / "temp"),
    }


def _entries(folder: Path) -> Iterator[os.DirEntry[str]]:
    """Every entry below a folder. A folder that can not be read is an error."""
    with os.scandir(folder) as found:
        entries = sorted(found, key=lambda entry: entry.name)
    for entry in entries:
        yield entry
        if entry.is_dir(follow_symlinks=False):
            yield from _entries(Path(entry.path))


def _judge(
    side: str,
    done: subprocess.CompletedProcess[bytes],
    root: Path,
    beside: frozenset[str],
) -> None:
    """Search all that a build printed and left; only then ask how it ended."""
    needles = _needles()
    for printed in (done.stdout, done.stderr):
        demand(not _holds(printed, needles), Code[f"{side}_PRINTED_RAW"])
    plain = True
    # The folder that holds the root, so that nothing beside it is missed either.
    for entry in _entries(root.parent):
        blobs = [entry.name.encode("utf-8", "surrogateescape")]
        if entry.is_symlink():
            blobs.append(os.readlink(entry.path).encode("utf-8", "surrogateescape"))
        elif entry.is_file(follow_symlinks=False):
            blobs.append(Path(entry.path).read_bytes())
        is_plain = entry.is_file(follow_symlinks=False) or entry.is_dir(
            follow_symlinks=False
        )
        plain = plain and is_plain
        for blob in blobs:
            demand(not _holds(blob, needles), Code[f"{side}_HOLDS_RAW"])
    demand(plain, Code[f"{side}_ODD_ENTRY"])
    now = frozenset(path.name for path in root.parent.iterdir())
    demand(now == beside, Code[f"{side}_OUTSIDE"])
    if done.returncode != 0:
        refuse(Code[f"{side}_{KNOWN_EXITS.get(done.returncode, 'FAILED')}"])
    demand(done.stdout + done.stderr == b"", Code[f"{side}_PRINTED"])


def _build(root: Path, *, reverse: bool, plant: str, hashseed: str, zone: str) -> Path:
    """Start one build in a root of its own and judge it; give its output folder."""
    for name in ("work", "temp", "home"):
        (root / name).mkdir(parents=True)
    beside = frozenset(path.name for path in root.parent.iterdir())
    settings = {"root": str(root), "reverse": reverse, "plant": plant}
    done = subprocess.run(
        [sys.executable, "-P", str(PROGRAM), json.dumps(settings)],
        cwd=root / "work",
        env=_environment(root, hashseed, zone),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
    )
    _judge(root.name.upper(), done, root, beside)
    return root / "output"


def _clean_pair(
    folder: Path, plant: str = "", left_plant: str = ""
) -> tuple[Path, Path]:
    left, right = folder / "left", folder / "right"
    require_empty_destinations(left, right)
    first = _build(left, reverse=False, plant=left_plant, hashseed=HASH_A, zone=ZONE_A)
    second = _build(right, reverse=True, plant=plant, hashseed=HASH_B, zone=ZONE_B)
    return first, second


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


def _finer_cell(code: Code, lon: float, lat: float, stored: frozenset[int]) -> int:
    """The finer-grid owner, from atoms and point_cell, not from address.py."""

    def owned() -> tuple[list[int], int | None]:
        fine = h3.latlng_to_cell(lat, lon, 9)
        owners = [cell for cell in stored if fine in atoms(h3.int_to_str(cell))]
        return owners, point_cell(lon, lat, stored)

    owners, found = shielded(code, owned)
    if found is None or owners != [found]:
        refuse(code)
    return found


def _tables() -> Tables:
    """The tables of the builds, made again in this process for a test."""
    return shielded(Code.TABLES, lambda: combined_tables(False))


def _require_receipt(code: Code, output: Path, plant: str) -> None:
    """Version and hash in the receipt are those of the table that this side got."""
    label = shielded(Code.LABEL, lambda: door_label(plant))
    receipt = _receipt(output)
    demand((receipt["version"], receipt["sha256"]) == label, code)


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

    texts = shielded(Code.NEEDLES, made)
    demand(bool(texts) and all(texts), Code.NEEDLES)
    return texts


def _holds(blob: bytes, needles: tuple[str, ...]) -> bool:
    text = blob.decode("utf-8", "replace")
    return any(needle in text for needle in needles)


def _surfaces(left: Path, right: Path, evidence: Path) -> dict[str, bytes]:
    surfaces: dict[str, bytes] = {
        "first.sha256": (evidence / "first.sha256").read_bytes(),
        "second.sha256": (evidence / "second.sha256").read_bytes(),
    }
    for root, label in ((left, "left"), (right, "right")):
        surfaces[f"names-{label}"] = "\n".join(_names(root)).encode()
        for name in _names(root):
            surfaces[f"{label}/{name}"] = (root / name).read_bytes()
    return surfaces


@closed
def test_t1_two_clean_builds_match(tmp_path: Path) -> None:
    left, right = _clean_pair(tmp_path)
    demand(_names(left) == PUBLISHED, Code.T1_LEFT_NAMES)
    demand(_names(right) == PUBLISHED, Code.T1_RIGHT_NAMES)
    demand(len(LINK_NAMES) == 3, Code.T1_LINK_COUNT)
    demand(len(SWAP_NAMES) == 4, Code.T1_SWAP_COUNT)
    evidence = tmp_path / "evidence"
    hashes = shielded(Code.T1_COMPARISON, lambda: compare_builds(left, right, evidence))
    demand(tuple(row.name for row in hashes) == PUBLISHED, Code.T1_HASHED_NAMES)
    first, second = evidence / "first.sha256", evidence / "second.sha256"
    demand(first.read_bytes() == second.read_bytes(), Code.T1_EVIDENCE)


@closed
def test_t2_border_cells_follow_the_finer_grid(tmp_path: Path) -> None:
    left, right = _clean_pair(tmp_path)
    cells = _cells()
    stored = frozenset(cells)
    inner = _inner(cells)
    neighbours = {
        h3.str_to_int(item)
        for item in h3.grid_disk(h3.int_to_str(inner), 1)
        if h3.str_to_int(item) != inner
    }
    demand(len(neighbours) == SIDES, Code.T2_NEIGHBOUR_COUNT)
    demand(neighbours <= stored, Code.T2_NEIGHBOUR_STORED)
    borders = _borders(inner)
    demand(len(borders) == BORDER_PEOPLE, Code.T2_BORDER_COUNT)
    for output in (left, right):
        rows = {row["person_id"]: row for row in _residence(output)}
        for index, (lon, lat) in enumerate(borders, start=1):
            expected = str(_finer_cell(Code.T2_BORDER_OWNER, lon, lat, stored))
            row = rows[person(index)]
            demand(row["residence_cell"] == expected, BORDER_CODES[index - 1])
            demand(row["cell_status"] == "resolved", Code.T2_BORDER_STATUS)


@closed
def test_t2_the_large_table_follows_the_finer_grid() -> None:
    """The cells of all 69 points, inner ones too: the table does not say which."""
    _cells_used, stored, _borders_used, points, built, _rows, _chosen, table = _tables()
    demand(len(points) == TABLE_POINTS, Code.T2_TABLE_POINTS)
    demand(len(table.rows) == TABLE_ROWS, Code.T2_TABLE_ROWS)
    expected = Counter(
        _finer_cell(Code.T2_TABLE_OWNER, lon, lat, stored) for lon, lat in points
    )
    demand(Counter(row.cell for row in built.rows) == expected, Code.T2_TABLE_CELLS)


def _refused_as_unequal(left: Path, right: Path, evidence: Path) -> bool:
    try:
        compare_builds(left, right, evidence)
    except SealedWorldError as error:
        return str(error) == "REPRO_BYTES"
    return False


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
@closed
def test_t3_planted_mismatch(
    tmp_path: Path, plant: str, expected: tuple[str, ...]
) -> None:
    left, right = _clean_pair(tmp_path, plant=plant)
    demand(_differs(left, right) == expected, Code.T3_CHANGED_FILES)
    _require_receipt(Code.LEFT_RECEIPT, left, "")
    _require_receipt(Code.RIGHT_RECEIPT, right, plant)
    evidence = tmp_path / "evidence"
    demand(_refused_as_unequal(left, right, evidence), Code.T3_COMPARISON)
    written = [
        (evidence / name).is_file() for name in ("first.sha256", "second.sha256")
    ]
    demand(all(written), Code.T3_EVIDENCE)


@closed
def test_t4_unplaced_homes_stay_unlocated(tmp_path: Path) -> None:
    left, right = _clean_pair(tmp_path)
    unplaced = {person(UNKNOWN_PERSON), person(AMBIGUOUS_PERSON)}
    for output in (left, right):
        rows = _residence(output)
        demand(len(rows) == PEOPLE, Code.T4_ROW_COUNT)
        by_id = {row["person_id"]: row for row in rows}
        unresolved = [row for row in rows if row["cell_status"] == "unresolved"]
        demand(len(unresolved) == 2, Code.T4_UNRESOLVED_COUNT)
        named = {row["person_id"] for row in unresolved}
        demand(named == unplaced, Code.T4_UNRESOLVED_PEOPLE)
        unknown, ambiguous = (
            by_id[person(UNKNOWN_PERSON)],
            by_id[person(AMBIGUOUS_PERSON)],
        )
        demand(unknown["residence_cell"] == "", Code.T4_UNKNOWN_CELL)
        demand(ambiguous["residence_cell"] == "", Code.T4_AMBIGUOUS_CELL)
        placed = [row for ident, row in by_id.items() if ident not in unplaced]
        states = {row["cell_status"] for row in placed}
        demand(states == {"resolved"}, Code.T4_RESOLVED_STATUS)
        demand(all(row["residence_cell"] for row in placed), Code.T4_RESOLVED_CELL)
        demand(len(placed) / len(rows) > RESOLVED_MINIMUM, Code.T4_RESOLVED_SHARE)
        receipt = _receipt(output)
        demand(receipt["matched"] == PEOPLE - 2, Code.T4_MATCHED)
        demand(receipt["ambiguous"] == 1, Code.T4_AMBIGUOUS)
        demand(receipt["unresolved"] == 1, Code.T4_UNRESOLVED)
    shielded(
        Code.T4_COMPARISON, lambda: compare_builds(left, right, tmp_path / "evidence")
    )


@closed
def test_t5_no_address_or_coordinate_leaves(tmp_path: Path) -> None:
    """The builds are searched by `_build`; here also the hash lists, and the search."""
    left, right = _clean_pair(tmp_path)
    evidence = tmp_path / "evidence"
    shielded(Code.T5_COMPARISON, lambda: compare_builds(left, right, evidence))
    needles = _needles()
    surfaces = _surfaces(left, right, evidence)
    leaked = [name for name, data in surfaces.items() if _holds(data, needles)]
    demand(leaked == [], Code.T5_SURFACES)
    sample = next(iter(surfaces))
    _cells_used, _stored, _borders_used, points, _built, _rows, _chosen, table = (
        _tables()
    )
    token = table.rows[0].zone

    def found_alone(laid: str) -> bool:
        planted = {**surfaces, sample: surfaces[sample] + laid.encode()}
        found = [name for name, data in planted.items() if _holds(data, needles)]
        return found == [sample]

    demand(found_alone(token), Code.T5_PROOF_TOKEN)
    demand(found_alone(token[TOKEN_PREFIX:]), Code.T5_PROOF_LETTERS)
    demand(found_alone(format(points[0][0], ".6f")), Code.T5_PROOF_LONGITUDE)
    for name in UNKNOWN:
        demand(found_alone(name), Code.T5_PROOF_UNKNOWN)
        demand(found_alone(name[TOKEN_PREFIX:]), Code.T5_PROOF_UNKNOWN_LETTERS)


@closed
def test_t6_each_check_has_a_code_of_its_own() -> None:
    """Every test stands behind the door, and no check speaks by itself."""
    own = {name for name in globals() if name.startswith("test_")}
    demand(own == CLOSED_TESTS, Code.T6_NO_DOOR)
    tree = ast.parse(Path(__file__).read_text(encoding="utf-8"))
    used: Counter[str] = Counter()
    foreign = 0
    for node in ast.walk(tree):
        foreign += isinstance(node, ast.Assert)
        if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
            foreign += node.value.id == "pytest" and node.attr != "mark"
            used[node.attr] += node.value.id == "Code"
    demand(foreign == 0, Code.T6_OWN_CHECK)
    single = {code.name for code in Code if re.match(r"T\d_", code.name)}
    single -= {code.name for code in BORDER_CODES}
    demand(all(used[name] == 1 for name in single), Code.T6_SHARED_CODE)


def _inner_run(folder: Path, door: str, only: str) -> tuple[int, str]:
    """Run the inner tests in a real pytest, in the longest form of report."""
    folder.mkdir()
    (folder / "test_inner.py").write_text(INNER_TESTS, encoding="utf-8")
    (folder / "inner.ini").write_text("[pytest]\n", encoding="utf-8")
    env = {
        **_environment(folder, HASH_A, ZONE_A),
        "PYTHONPATH": os.pathsep.join((str(Path(__file__).parent), PYTHONPATH)),
        "TMPDIR": str(folder),
        "COLUMNS": "300",
        "INNER_DOOR": door,
    }
    options = "-c inner.ini --rootdir=. --basetemp=inner -p no:cacheprovider"
    report = "--tb=long --showlocals -rA -k"
    done = subprocess.run(
        [
            *(sys.executable, "-P", "-m", "pytest"),
            *(*options.split(), *report.split(), only, "test_inner.py"),
        ],
        cwd=folder,
        env=env,
        capture_output=True,
        check=False,
    )
    return done.returncode, (done.stdout + done.stderr).decode("utf-8", "replace")


@closed
def test_t7_every_way_out_is_shut(tmp_path: Path) -> None:
    """One plant for each way out of a build and of pytest, in a real pytest run."""
    ended, report = _inner_run(tmp_path / "shut", "shut", "test_")
    demand(not _holds(report.encode(), _needles()), Code.T7_SHUT_RAW)
    demand(ended == 1, Code.T7_SHUT_EXIT)
    said = dict(
        re.findall(r"^FAILED test_inner\.py::(\S+) - Failed: (.+)$", report, re.M)
    )
    asked = {name: code.value for name, code in INNER_CODES.items()}
    demand(said == asked, Code.T7_SHUT_CODES)
    count = f" {len(asked)} failed, 1 passed in "
    demand(count in report, Code.T7_SHUT_COUNT)
    roots = (tmp_path / "shut" / "inner").glob("test_left_*0/*")
    demand({path.name for path in roots} == {"left", "note.txt"}, Code.T7_SECOND_BUILD)
    # The same ways with the door taken off: each one shows the token it was given.
    _ended, report = _inner_run(tmp_path / "open", "open", "test_way_")
    tokens = _way_tokens()
    shown = [name for name in OPEN_WAYS if tokens[name][TOKEN_PREFIX:] in report]
    demand(tuple(shown) == OPEN_WAYS, Code.T7_OPEN_SILENT)
