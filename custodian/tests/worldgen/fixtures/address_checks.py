"""The checks of the address proof. They run in the child of `address_child.py` alone.

Each build gets one root folder, and `_build` alone starts it: the whole root and both
streams are searched before its exit is judged and before the next build starts. A check
ends well or raises a `Refusal` with one code; `address_child` makes a number of it.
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
from collections.abc import Callable, Iterator
from functools import cache
from pathlib import Path
from typing import NoReturn

from address_build import (
    QUIET_EXIT,
    RECEIPT_EXIT,
    UNKNOWN,
    combined_tables,
    door_label,
)
from address_codes import Code
from builders import person

import h3
from eii_custodian.publicdata.frame.grid import atoms, point_cell
from eii_custodian.worldgen.reproduce import compare_builds, require_empty_destinations
from eii_custodian.worldgen.residence.address import AddressMap, AddressRow
from eii_custodian.worldgen.sealed import SealedWorldError

REPO = Path(__file__).resolve().parents[4]
PROGRAM = Path(__file__).resolve().parent / "address_build.py"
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


class Refusal(Exception):
    """A refusal of these checks. No other error is taken for one."""

    def __init__(self, code: Code) -> None:
        super().__init__()
        self.code = code


def refuse(code: Code) -> NoReturn:
    raise Refusal(code)


def demand(held: bool, code: Code) -> None:
    """A check that says which one it is, and never the two values."""
    if not held:
        refuse(code)


def shielded[T](code: Code, make: Callable[[], T]) -> T:
    """Call a maker of raw values; its error ends here, outside the handler."""
    made: list[T] = []
    try:
        made.append(make())
    except BaseException:
        made.clear()
    if not made:
        refuse(code)
    return made[0]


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


def t1_matching(folder: Path) -> None:
    left, right = _clean_pair(folder)
    demand(_names(left) == PUBLISHED, Code.T1_LEFT_NAMES)
    demand(_names(right) == PUBLISHED, Code.T1_RIGHT_NAMES)
    demand(len(LINK_NAMES) == 3, Code.T1_LINK_COUNT)
    demand(len(SWAP_NAMES) == 4, Code.T1_SWAP_COUNT)
    evidence = folder / "evidence"
    hashes = shielded(Code.T1_COMPARISON, lambda: compare_builds(left, right, evidence))
    demand(tuple(row.name for row in hashes) == PUBLISHED, Code.T1_HASHED_NAMES)
    first, second = evidence / "first.sha256", evidence / "second.sha256"
    demand(first.read_bytes() == second.read_bytes(), Code.T1_EVIDENCE)


def t2_borders(folder: Path) -> None:
    left, right = _clean_pair(folder)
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


def t2_large_table(_folder: Path) -> None:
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


# The files that differ after each plant, and no other.
T3_CHANGED: dict[str, tuple[str, ...]] = {
    "version": ("swap/adapter_manifest.json",),
    "row_cell": (
        "swap/adapter_manifest.json",
        "swap/bundle/feed_manifest.json",
        "swap/bundle/residence.csv",
    ),
    "border_cell": (
        "link/linked_resident_month.csv",
        "swap/adapter_manifest.json",
        "swap/bundle/feed_manifest.json",
        "swap/bundle/residence.csv",
    ),
}


def t3_planted(folder: Path, plant: str) -> None:
    left, right = _clean_pair(folder, plant=plant)
    demand(_differs(left, right) == T3_CHANGED[plant], Code.T3_CHANGED_FILES)
    _require_receipt(Code.LEFT_RECEIPT, left, "")
    _require_receipt(Code.RIGHT_RECEIPT, right, plant)
    evidence = folder / "evidence"
    demand(_refused_as_unequal(left, right, evidence), Code.T3_COMPARISON)
    written = [
        (evidence / name).is_file() for name in ("first.sha256", "second.sha256")
    ]
    demand(all(written), Code.T3_EVIDENCE)


def t4_unplaced(folder: Path) -> None:
    left, right = _clean_pair(folder)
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
        Code.T4_COMPARISON, lambda: compare_builds(left, right, folder / "evidence")
    )


def t5_search(folder: Path) -> None:
    """The builds are searched by `_build`; here also the hash lists, and the search."""
    left, right = _clean_pair(folder)
    evidence = folder / "evidence"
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


# The test process. It may use what stands here and nothing else: no module that makes
# a raw value, no pipe, no way to read a file, no name of Python beside these.
PARENT = Path(__file__).resolve().parents[1] / "test_address_twice.py"
PARENT_MODULES = {
    *("__future__", "os", "signal", "subprocess", "sys", "pathlib"),
    *("pytest", "address_codes"),
}
PARENT_ATTRIBUTES = {
    *("resolve", "parents", "parent", "pathsep", "join", "environ", "get"),
    *("open", "Popen", "executable", "DEVNULL", "wait", "TimeoutExpired", "poll"),
    *("killpg", "pid", "SIGKILL", "mark", "parametrize", "HELD", "UNEXPECTED"),
}
PARENT_KEYWORDS = {
    "cwd": "folder",
    "env": "environment",
    "stdin": "subprocess.DEVNULL",
    "stdout": "out",
    "stderr": "err",
    "start_new_session": "True",
}
PARENT_NAMES = {"str", "__file__"}
# The one form of the child's start, and the two places that say which file it runs.
PARENT_STARTS = [["[sys.executable, '-P', str(CHILD), check, str(folder), *plants]"]]
PARENT_PLACES = [
    ("FIXTURES", "Path(__file__).resolve().parent / 'fixtures'"),
    ("CHILD", "FIXTURES / 'address_child.py'"),
]
# Every text of the test process beside its notes on what a function does.
PARENT_TEXTS = {
    *("fixtures", "address_child.py", "custodian", "core", "src", "tests"),
    *("conformance", "linkage", "PATH", "", "PYTHONPATH", "PYTHONDONTWRITEBYTECODE"),
    *("1", "LANG", "C", "HOME", "TMPDIR", "child.out", "child.err", "xb", "-P"),
    *("t1", "t2_borders", "t2_large_table", "t3", "t4", "t5", "t6", "t7"),
    *("plant", "version", "row_cell", "border_cell"),
}
PARENT_ANSWER = "return EXITS.get(number, Code.UNEXPECTED)"
PARENT_FIRST = 'assert _said(tmp_path, "t1") is Code.HELD'
# Each change of the test process brings a value of the child back, or could.
PARENT_PLANTS = (
    ("import signal\n", "import signal\nimport address_build\n"),
    ("import signal\n", "import signal\nfrom address_checks import _needles\n"),
    ("stdin=subprocess.DEVNULL", "stdin=subprocess.PIPE"),
    ("stdout=out", "stdout=None"),
    ("start_new_session=True", "start_new_session=True, text=True"),
    ('"child.out").open("xb")', '"child.out").open("x+b")'),
    ("child.wait(LIMIT)", "child.communicate(LIMIT)"),
    (PARENT_ANSWER, '(folder / "child.err").read_bytes()\n    ' + PARENT_ANSWER),
    (PARENT_ANSWER, 'open(folder / "child.err")\n    ' + PARENT_ANSWER),
    (PARENT_ANSWER, "return number"),
    ("is Code.HELD", "is Code.HELD, tmp_path"),
    ("is Code.HELD", "is not Code.HELD"),
    # Another program, another order, one more argument: each from names that stand here.
    ("str(CHILD), check", "str(FIXTURES), check"),
    ("check, str(folder), *plants", "str(folder), check, *plants"),
    ("*plants],", "*plants], LIMIT,"),
    ('CHILD = FIXTURES / "address_child.py"', "CHILD = Path(__file__)"),
    ("LIMIT = 1800\n", "LIMIT = 1800\nCHILD = FIXTURES\n"),
    ("*plants: str)", "*plants: str, CHILD: Path = FIXTURES)"),
    # A text that nobody expects, and an address in a text that is free otherwise.
    ('"LANG": "C"', '"LANG": "en"'),
    ('"LANG": "C"', '"LANG": b"C"'),
    ("one answer.", f"one answer. {UNKNOWN[0]}"),
    ("import signal\n", f"import signal  # {UNKNOWN[0][TOKEN_PREFIX:]}\n"),
    # An address that no line of the source shows, but the text that Python reads does.
    ('one answer."""', f'one answer.""" " {UNKNOWN[0][:7]}" "{UNKNOWN[0][7:]}"'),
    ("one answer.", f"one answer. {UNKNOWN[0].replace('Q', chr(92) + 'x51')}"),
    (PARENT_FIRST, f'b"{UNKNOWN[0][:7]}" b"{UNKNOWN[0][7:]}"\n    {PARENT_FIRST}'),
    (PARENT_FIRST, f'f"{UNKNOWN[0][:7]}" "{UNKNOWN[0][7:]}"\n    {PARENT_FIRST}'),
    # One more thing with the name of the child: an import, a test, an error, a pattern.
    ("LIMIT = 1800\n", "LIMIT = 1800\nfrom sys import executable as CHILD\n"),
    ("import sys\n", "import sys\nimport sys as FIXTURES\n"),
    ("def test_t1_two_clean_builds_match(", "def CHILD("),
    ("TimeoutExpired:", "TimeoutExpired as CHILD:"),
    ("LIMIT = 1800\n", "LIMIT = 1800\nmatch {}:\n    case {**CHILD}:\n        pass\n"),
)


def _is_a_blind_test(test: ast.FunctionDef) -> bool:
    """One assertion alone: the child, asked for one check, said HELD."""
    body = [node for node in test.body if not isinstance(node, ast.Expr)]
    if len(body) != 1 or not isinstance(body[0], ast.Assert):
        return False
    text = ast.unparse(body[0])
    asked = re.fullmatch(r"assert _said\(tmp_path, ([^()]+)\) is Code\.HELD", text)
    return asked is not None


def _binds(node: ast.AST) -> set[object]:
    """The names that an import, a function, a class, an error or a pattern sets."""
    if isinstance(node, ast.alias):
        return {node.asname or node.name.partition(".")[0]}
    return {getattr(node, "name", None), getattr(node, "rest", None)}


def _starts_the_child_alone(nodes: list[ast.AST]) -> bool:
    """One program, in one form, and no second word on which file that is."""
    starts = [
        [ast.unparse(item) for item in node.args]
        for node in nodes
        if isinstance(node, ast.Call) and ast.unparse(node.func) == "subprocess.Popen"
    ]
    named = {name for name, _value in PARENT_PLACES}
    places = [
        (ast.unparse(target), ast.unparse(node.value))
        for node in nodes
        if isinstance(node, ast.Assign)
        for target in node.targets
        if ast.unparse(target) in named
    ]
    bound = [
        node
        for node in nodes
        if (isinstance(node, ast.arg) and node.arg in named)
        or (
            isinstance(node, ast.Name)
            and isinstance(node.ctx, ast.Store)
            and node.id in named
        )
        or not named.isdisjoint(_binds(node))
    ]
    return (
        starts == PARENT_STARTS
        and places == PARENT_PLACES
        and len(bound) == len(PARENT_PLACES)
    )


def _holds_known_texts(source: str, nodes: list[ast.AST]) -> bool:
    """Each text is expected; a note may say anything, but nowhere stands an address."""
    notes = {
        id(node.body[0].value)
        for node in nodes
        if isinstance(node, ast.Module | ast.FunctionDef)
        and isinstance(node.body[0], ast.Expr)
    }
    texts = {
        node.value
        for node in nodes
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str | bytes)
        and id(node) not in notes
    }
    # As Python reads them, notes too: neighbours are one text, an escape is a letter.
    decoded = [
        value if isinstance(value, bytes) else value.encode("utf-8", "replace")
        for node in nodes
        if isinstance(node, ast.Constant)
        and isinstance(value := node.value, str | bytes)
    ]
    return (
        texts <= PARENT_TEXTS
        and not _holds(source.encode(), _needles())
        and not any(_holds(text, _needles()) for text in decoded)
    )


def _is_blind(source: str) -> bool:
    """The test process reads no file of the child and gets nothing but its number."""
    nodes = list(ast.walk(ast.parse(source)))
    modules = {node.module for node in nodes if isinstance(node, ast.ImportFrom)}
    bound: set[str] = set()
    for node in nodes:
        if isinstance(node, ast.Import):
            modules |= {alias.name for alias in node.names}
        if isinstance(node, ast.Import | ast.ImportFrom):
            bound |= {alias.asname or alias.name for alias in node.names}
        elif isinstance(node, ast.FunctionDef):
            bound.add(node.name)
        elif isinstance(node, ast.arg):
            bound.add(node.arg)
        elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
            bound.add(node.id)
    names = {node.id for node in nodes if isinstance(node, ast.Name)}
    attributes = {node.attr for node in nodes if isinstance(node, ast.Attribute)}
    keywords = [
        (node.arg, ast.unparse(node.value))
        for node in nodes
        if isinstance(node, ast.keyword)
    ]
    opened = [
        [ast.unparse(item) for item in (*node.args, *node.keywords)]
        for node in nodes
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "open"
    ]
    answers = [ast.unparse(node) for node in nodes if isinstance(node, ast.Return)]
    functions = [node for node in nodes if isinstance(node, ast.FunctionDef)]
    tests = [node for node in functions if node.name != "_said"]
    return (
        modules == PARENT_MODULES
        and names - bound <= PARENT_NAMES
        and attributes <= PARENT_ATTRIBUTES
        and sorted(keywords, key=str) == sorted(PARENT_KEYWORDS.items())
        and opened == [["'xb'"], ["'xb'"]]
        and answers == [PARENT_ANSWER]
        and len(functions) == len(tests) + 1
        and all(map(_is_a_blind_test, tests))
        and _starts_the_child_alone(nodes)
        and _holds_known_texts(source, nodes)
    )


def t6_blind_parent(_folder: Path) -> None:
    source = PARENT.read_text(encoding="utf-8")
    demand(_is_blind(source), Code.T6_PARENT)
    for before, after in PARENT_PLANTS:
        planted = source.replace(before, after)
        demand(planted != source and not _is_blind(planted), Code.T6_PLANT)
    own = ast.walk(ast.parse(Path(__file__).read_text(encoding="utf-8")))
    demand(not any(isinstance(node, ast.Assert) for node in own), Code.T6_OWN_CHECK)
    used: Counter[str] = Counter()
    for name in ("address_checks.py", "address_ways.py"):
        text = Path(__file__).with_name(name).read_text(encoding="utf-8")
        for node in ast.walk(ast.parse(text)):
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name):
                used[node.attr] += node.value.id == "Code"
    single = {code.name for code in Code if re.match(r"T\d_", code.name)}
    single -= {code.name for code in BORDER_CODES}
    demand(all(used[name] == 1 for name in single), Code.T6_SHARED_CODE)
