"""The one way out of a test that handles raw values: a code of a closed list.

Nothing is recognised here and nothing is cleaned. What a test may say is a member of
`Code`, compared by identity; whatever else happens inside becomes one fixed member.
"""

from __future__ import annotations

import gc
import io
import logging
import os
import sys
import threading
import warnings
from collections.abc import Callable, Iterator
from contextlib import contextmanager, redirect_stderr, redirect_stdout
from enum import Enum, unique
from functools import wraps
from tempfile import TemporaryFile
from typing import NoReturn

import pytest


@unique
class Code(Enum):
    """All that a test can say. Each check has a member of its own."""

    # The door itself.
    UNEXPECTED = "unexpected_error"
    PRINTED = "test_printed"
    WARNED = "test_warned"
    STRAY_ERROR = "error_outside_the_test"
    # Makers of raw values, called in the test process.
    NEEDLES = "needle_tables"
    TABLES = "combined_tables"
    LABEL = "door_label"
    # What a build left, by side.
    LEFT_PRINTED_RAW = "left_printed_raw"
    LEFT_HOLDS_RAW = "left_holds_raw"
    LEFT_ODD_ENTRY = "left_odd_entry"
    LEFT_OUTSIDE = "left_wrote_beside_its_root"
    LEFT_QUIET = "left_ended_with_the_quiet_exit"
    LEFT_RECEIPT_REFUSED = "left_refused_address_receipt_keys"
    LEFT_FAILED = "left_failed"
    LEFT_PRINTED = "left_printed"
    LEFT_RECEIPT = "left_receipt_mismatch"
    RIGHT_PRINTED_RAW = "right_printed_raw"
    RIGHT_HOLDS_RAW = "right_holds_raw"
    RIGHT_ODD_ENTRY = "right_odd_entry"
    RIGHT_OUTSIDE = "right_wrote_beside_its_root"
    RIGHT_QUIET = "right_ended_with_the_quiet_exit"
    RIGHT_RECEIPT_REFUSED = "right_refused_address_receipt_keys"
    RIGHT_FAILED = "right_failed"
    RIGHT_PRINTED = "right_printed"
    RIGHT_RECEIPT = "right_receipt_mismatch"
    # T1.
    T1_LEFT_NAMES = "t1_left_names"
    T1_RIGHT_NAMES = "t1_right_names"
    T1_LINK_COUNT = "t1_link_count"
    T1_SWAP_COUNT = "t1_swap_count"
    T1_COMPARISON = "t1_comparison"
    T1_HASHED_NAMES = "t1_hashed_names"
    T1_EVIDENCE = "t1_evidence"
    # T2.
    T2_NEIGHBOUR_COUNT = "t2_neighbour_count"
    T2_NEIGHBOUR_STORED = "t2_neighbour_stored"
    T2_BORDER_COUNT = "t2_border_count"
    T2_BORDER_OWNER = "t2_border_owner"
    T2_BORDER_STATUS = "t2_border_status"
    T2_BORDER_01 = "t2_border_point_01_cell"
    T2_BORDER_02 = "t2_border_point_02_cell"
    T2_BORDER_03 = "t2_border_point_03_cell"
    T2_BORDER_04 = "t2_border_point_04_cell"
    T2_BORDER_05 = "t2_border_point_05_cell"
    T2_BORDER_06 = "t2_border_point_06_cell"
    T2_BORDER_07 = "t2_border_point_07_cell"
    T2_BORDER_08 = "t2_border_point_08_cell"
    T2_BORDER_09 = "t2_border_point_09_cell"
    T2_BORDER_10 = "t2_border_point_10_cell"
    T2_BORDER_11 = "t2_border_point_11_cell"
    T2_BORDER_12 = "t2_border_point_12_cell"
    T2_TABLE_POINTS = "t2_table_points"
    T2_TABLE_ROWS = "t2_table_rows"
    T2_TABLE_OWNER = "t2_table_owner"
    T2_TABLE_CELLS = "t2_table_cells"
    # T3.
    T3_CHANGED_FILES = "t3_changed_files"
    T3_COMPARISON = "t3_comparison"
    T3_EVIDENCE = "t3_evidence"
    # T4.
    T4_ROW_COUNT = "t4_row_count"
    T4_UNRESOLVED_COUNT = "t4_unresolved_count"
    T4_UNRESOLVED_PEOPLE = "t4_unresolved_people"
    T4_UNKNOWN_CELL = "t4_unknown_cell"
    T4_AMBIGUOUS_CELL = "t4_ambiguous_cell"
    T4_RESOLVED_STATUS = "t4_resolved_status"
    T4_RESOLVED_CELL = "t4_resolved_cell"
    T4_RESOLVED_SHARE = "t4_resolved_share"
    T4_MATCHED = "t4_matched"
    T4_AMBIGUOUS = "t4_ambiguous"
    T4_UNRESOLVED = "t4_unresolved"
    T4_COMPARISON = "t4_comparison"
    # T5.
    T5_COMPARISON = "t5_comparison"
    T5_SURFACES = "t5_surfaces_hold_raw"
    T5_PROOF_TOKEN = "t5_proof_whole_token"
    T5_PROOF_LETTERS = "t5_proof_six_letters"
    T5_PROOF_LONGITUDE = "t5_proof_longitude"
    T5_PROOF_UNKNOWN = "t5_proof_unknown_token"
    T5_PROOF_UNKNOWN_LETTERS = "t5_proof_unknown_letters"
    # T6 and T7, the controls of the ways out.
    T6_NO_DOOR = "t6_test_without_the_door"
    T6_OWN_CHECK = "t6_check_outside_the_list"
    T6_SHARED_CODE = "t6_code_of_two_checks_or_of_none"
    T7_SHUT_RAW = "t7_shut_report_holds_raw"
    T7_SHUT_EXIT = "t7_shut_exit_is_not_one"
    T7_SHUT_CODES = "t7_shut_codes_differ"
    T7_SHUT_COUNT = "t7_shut_count"
    T7_SECOND_BUILD = "t7_second_build_ran"
    T7_OPEN_SILENT = "t7_open_way_shows_nothing"


class _Refusal(Exception):
    """A refusal of these tests. No other error is taken for one."""

    def __init__(self, code: Code) -> None:
        super().__init__()
        self.code = code


def refuse(code: Code) -> NoReturn:
    raise _Refusal(code)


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


def _listed(code: object) -> Code:
    """The member that this object is; an equal text or another object is none."""
    for member in Code:
        if member is code:
            return member
    return Code.UNEXPECTED


def _flush() -> None:
    for stream in (sys.stdout, sys.stderr, sys.__stdout__, sys.__stderr__):
        if stream is not None:
            stream.flush()


@contextmanager
def _ways_shut() -> Iterator[list[Code]]:
    """Hold back what pytest would add to a report by itself, and note that it came."""
    seen: list[Code] = []
    text = io.StringIO()
    silenced = logging.root.manager.disable
    hooks = sys.unraisablehook, threading.excepthook
    _flush()
    with TemporaryFile() as held, warnings.catch_warnings(record=True) as warned:
        warnings.simplefilter("always")
        kept = [(number, os.dup(number)) for number in (1, 2)]
        try:
            logging.disable(sys.maxsize)
            sys.unraisablehook = lambda _: seen.append(Code.STRAY_ERROR)
            threading.excepthook = lambda _: seen.append(Code.STRAY_ERROR)
            for number, _ in kept:
                os.dup2(held.fileno(), number)
            with redirect_stdout(text), redirect_stderr(text):
                yield seen
                gc.collect()
        finally:
            _flush()
            for number, copy in kept:
                os.dup2(copy, number)
                os.close(copy)
            sys.unraisablehook, threading.excepthook = hooks
            logging.disable(silenced)
        if text.getvalue() or held.seek(0, os.SEEK_END):
            seen.append(Code.PRINTED)
        if warned:
            seen.append(Code.WARNED)


def _outcome(body: Callable[[], None]) -> Code | None:
    """None for success alone; else the one member that may be said."""
    found: Code | None = Code.UNEXPECTED
    with _ways_shut() as seen:
        try:
            body()
            found = None
        except _Refusal as refusal:
            found = _listed(refusal.code)
        except BaseException:
            found = Code.UNEXPECTED
    if found is None and seen:
        found = seen[0]
    return found


CLOSED_TESTS: set[str] = set()


def closed[**P](test: Callable[P, None]) -> Callable[P, None]:
    """Put a test behind the door."""

    @wraps(test)
    def shut(*args: P.args, **kwargs: P.kwargs) -> None:
        found = _outcome(lambda: test(*args, **kwargs))
        if found is not None:
            pytest.fail(found.value, pytrace=False)

    CLOSED_TESTS.add(test.__name__)
    return shut
