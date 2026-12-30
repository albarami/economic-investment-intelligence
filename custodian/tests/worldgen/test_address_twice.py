"""S4-T05: the same invented addresses in two processes give the same files.

This process never holds a raw value. Every build, search and comparison runs in one
child, `fixtures/address_child.py`. What the child prints goes to two files of the
test's own folder, opened here for writing only and read by nobody; its exit number,
read by a fixed table, is all that comes back. T6 proves this of the present file.
"""

from __future__ import annotations

import os
import signal
import subprocess
import sys
from pathlib import Path

import pytest
from address_codes import EXITS, Code

REPO = Path(__file__).resolve().parents[3]
FIXTURES = Path(__file__).resolve().parent / "fixtures"
CHILD = FIXTURES / "address_child.py"
PYTHONPATH = os.pathsep.join(
    (
        str(REPO / "custodian" / "src"),
        str(REPO / "core" / "src"),
        str(REPO / "custodian" / "tests" / "conformance"),
        str(REPO / "custodian" / "tests" / "linkage"),
        str(FIXTURES),
    )
)
# Seconds for one child, T7 with all its inner children included.
LIMIT = 1800


def _said(folder: Path, check: str, *plants: str) -> Code:
    """Run one check in the child and read its exit number; nothing else is read."""
    environment = {
        "PATH": os.environ.get("PATH", ""),
        "PYTHONPATH": PYTHONPATH,
        "PYTHONDONTWRITEBYTECODE": "1",
        "LANG": "C",
        "HOME": str(folder),
        "TMPDIR": str(folder),
    }
    number = -1
    with (
        (folder / "child.out").open("xb") as out,
        (folder / "child.err").open("xb") as err,
    ):
        child = subprocess.Popen(
            [sys.executable, "-P", str(CHILD), check, str(folder), *plants],
            cwd=folder,
            env=environment,
            stdin=subprocess.DEVNULL,
            stdout=out,
            stderr=err,
            start_new_session=True,
        )
        try:
            number = child.wait(LIMIT)
        except subprocess.TimeoutExpired:
            number = -1
        finally:
            if child.poll() is None:
                os.killpg(child.pid, signal.SIGKILL)
                child.wait()
    return EXITS.get(number, Code.UNEXPECTED)


def test_t1_two_clean_builds_match(tmp_path: Path) -> None:
    assert _said(tmp_path, "t1") is Code.HELD


def test_t2_border_cells_follow_the_finer_grid(tmp_path: Path) -> None:
    assert _said(tmp_path, "t2_borders") is Code.HELD


def test_t2_the_large_table_follows_the_finer_grid(tmp_path: Path) -> None:
    """The cells of all 69 points, inner ones too: the table does not say which."""
    assert _said(tmp_path, "t2_large_table") is Code.HELD


@pytest.mark.parametrize("plant", ["version", "row_cell", "border_cell"])
def test_t3_planted_mismatch(tmp_path: Path, plant: str) -> None:
    assert _said(tmp_path, "t3", plant) is Code.HELD


def test_t4_unplaced_homes_stay_unlocated(tmp_path: Path) -> None:
    assert _said(tmp_path, "t4") is Code.HELD


def test_t5_no_address_or_coordinate_leaves(tmp_path: Path) -> None:
    assert _said(tmp_path, "t5") is Code.HELD


def test_t6_this_process_gets_a_number_alone(tmp_path: Path) -> None:
    """Read from the text of this file: its modules, its names, its one answer."""
    assert _said(tmp_path, "t6") is Code.HELD


def test_t7_every_way_out_ends_in_the_child(tmp_path: Path) -> None:
    """Every plant in the child of a real pytest run, whose whole report is searched."""
    assert _said(tmp_path, "t7") is Code.HELD
