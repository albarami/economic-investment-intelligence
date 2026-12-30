"""T7: plants for each way in which a raw value could leave, and the run that asks them.

`t7_ways_out` runs in the child. It starts a real pytest whose tests ask a child of
their own for one plant each, and it searches that pytest's whole report itself.
"""

from __future__ import annotations

import atexit
import json
import logging
import os
import re
import signal
import subprocess
import sys
import threading
import time
import warnings
from collections.abc import Callable
from io import StringIO
from pathlib import Path
from typing import NoReturn

import address_checks as checks
import pytest
from address_build import LEAKS, LEAKY, LOUD, QUIET, QUIET_LEAKS, UNKNOWN
from address_codes import Code

type Case = Callable[[Path], None]

RAW = UNKNOWN[0]
MISSING = "no value in this text"
KEPT: list[object] = []


def _fail_with(value: object) -> NoReturn:
    raise ValueError(MISSING)


class _Dropped:
    """An object that shows its value when it is thrown away."""

    def __init__(self, value: str) -> None:
        self.value = value

    def __del__(self) -> None:
        raise ValueError(self.value)


class _Unflushed(StringIO):
    """A stream that shows its value when it is flushed."""

    def flush(self) -> None:
        raise ValueError(self.getvalue())


def _assertion(token: str) -> None:
    assert token == ""


def _error_text(token: str) -> None:
    raise ValueError(token)


def _error_note(token: str) -> None:
    error = ValueError(MISSING)
    error.add_note(token)
    raise error


def _error_cause(token: str) -> None:
    raise ValueError(MISSING) from KeyError(token)


def _error_class(token: str) -> None:
    raise type(token, (Exception,), {})()


def _file_name(token: str) -> None:
    exec(compile("raise ValueError", token + ".py", "exec"))


def _system_exit(token: str) -> None:
    raise SystemExit(token)


def _warning(token: str) -> None:
    # A kind that Python by itself shows from the main program alone.
    warnings.warn(token, DeprecationWarning, stacklevel=1)


def _warning_nested(token: str) -> None:
    with warnings.catch_warnings():
        warnings.simplefilter("always")
        warnings.warn(token, stacklevel=1)


def _warning_like_a_code(token: str) -> None:
    # Letters with an underscore: the form that a pattern once took for a code.
    warnings.simplefilter("error")
    warnings.warn("bad_" + token[checks.TOKEN_PREFIX :], stacklevel=1)


def _warning_kept_object(token: str) -> None:
    # The kept warning holds the object, whose end comes after the recorder's.
    with warnings.catch_warnings(record=True) as kept:
        warnings.simplefilter("always")
        warnings.warn("notice", stacklevel=1, source=_Dropped(token))
    assert len(kept) == 1


def _print_error(token: str) -> None:
    print(token, file=sys.stderr)


def _print_held_back(token: str) -> None:
    assert sys.__stdout__ is not None
    sys.__stdout__.write(token)


def _descriptor(token: str) -> None:
    os.write(1, token.encode())


def _flush_fails(token: str) -> None:
    sys.stdout = _Unflushed(token)


def _stream_closed(token: str) -> None:
    print(token, flush=True)
    sys.stdout.close()


def _log(token: str) -> None:
    logging.getLogger("inner").error(token)
    raise ValueError(MISSING)


def _log_record(token: str) -> None:
    # A ready record passes `logging.disable` and reaches each handler of the root.
    logging.root.addHandler(logging.StreamHandler())
    logging.disable(sys.maxsize)
    logger = logging.getLogger("inner")
    logger.handle(logger.makeRecord("inner", logging.ERROR, "", 0, token, (), None))


def _dropped_object(token: str) -> None:
    _Dropped(token)


def _dropped_ring(token: str) -> None:
    # It holds itself, so only the collector ends it.
    ring = _Dropped(token)
    setattr(ring, "me", ring)  # noqa: B010


def _thread(token: str) -> None:
    thread = threading.Thread(target=_fail_with, args=(1,), name=token)
    thread.start()
    thread.join()


def _middle_kill(token: str) -> None:
    print(token, flush=True)
    os.kill(os.getpid(), signal.SIGKILL)


def _exit_zero(token: str) -> None:
    print(token, flush=True)
    os._exit(0)


def _exit_foreign(token: str) -> None:
    print(token, flush=True)
    os._exit(200)


def _end_error(token: str) -> None:
    atexit.register(_error_text, token)


def _end_kill(token: str) -> None:
    atexit.register(_middle_kill, token)


def _end_kept_object(token: str) -> None:
    KEPT.append(_Dropped(token))


# Each way with a token of its own, and the code that the test then gets.
WAYS: dict[str, tuple[Callable[[str], object], str]] = {
    "assertion": (_assertion, "UNEXPECTED"),
    "error_text": (_error_text, "UNEXPECTED"),
    "error_note": (_error_note, "UNEXPECTED"),
    "error_cause": (_error_cause, "UNEXPECTED"),
    "error_class": (_error_class, "UNEXPECTED"),
    "file_name": (_file_name, "UNEXPECTED"),
    "argument": (_fail_with, "UNEXPECTED"),
    "fail_traced": (lambda token: pytest.fail(token, pytrace=True), "UNEXPECTED"),
    "fail_untraced": (lambda token: pytest.fail(token, pytrace=False), "UNEXPECTED"),
    "skip": (lambda token: pytest.skip(token), "UNEXPECTED"),
    "xfail": (lambda token: pytest.xfail(token), "UNEXPECTED"),
    "session_exit": (lambda token: pytest.exit(token), "UNEXPECTED"),
    "system_exit": (_system_exit, "UNEXPECTED"),
    "warning": (_warning, "PRINTED"),
    "warning_nested": (_warning_nested, "PRINTED"),
    "warning_like_a_code": (_warning_like_a_code, "UNEXPECTED"),
    "warning_kept_object": (_warning_kept_object, "PRINTED"),
    "print": (print, "PRINTED"),
    "print_error": (_print_error, "PRINTED"),
    "print_held_back": (_print_held_back, "PRINTED"),
    "descriptor": (_descriptor, "PRINTED"),
    "flush_fails": (_flush_fails, "UNEXPECTED"),
    "stream_closed": (_stream_closed, "UNEXPECTED"),
    "log": (_log, "UNEXPECTED"),
    "log_record": (_log_record, "PRINTED"),
    "dropped_object": (_dropped_object, "PRINTED"),
    "dropped_ring": (_dropped_ring, "PRINTED"),
    "thread": (_thread, "PRINTED"),
    # The child breaks off in the middle and at its end.
    "middle_kill": (_middle_kill, "UNEXPECTED"),
    "exit_zero": (_exit_zero, "UNEXPECTED"),
    "exit_foreign": (_exit_foreign, "UNEXPECTED"),
    "end_error": (_end_error, "PRINTED"),
    "end_kill": (_end_kill, "UNEXPECTED"),
    # After the verdict, when Python takes its modules down: the number stands.
    "end_kept_object": (_end_kept_object, "HELD"),
    # The child does not get as far as `main`; see `_inner_run`.
    "start_error": (_error_text, "UNEXPECTED"),
}


def _patched(name: str, value: object, check: Case) -> Case:
    """A check with one helper replaced; the child ends after it."""

    def case(folder: Path) -> None:
        checks._needles()
        setattr(checks, name, value)
        check(folder)

    return case


def _broken(*_args: object) -> NoReturn:
    raise ValueError(RAW)


def _without_needles(folder: Path) -> None:
    setattr(checks, "combined_tables", _broken)  # noqa: B010
    checks.t5_search(folder)


def _refusal(code: object) -> Case:
    def case(_folder: Path) -> None:
        error = checks.Refusal(Code.HELD)
        setattr(error, "code", code)  # noqa: B010
        raise error

    return case


def _no_owner(_folder: Path) -> None:
    lon, lat = checks._borders(checks._inner(checks._cells()))[0]
    checks._finer_cell(Code["T2_BORDER_OWNER"], lon, lat, frozenset())


def _hang(_folder: Path) -> None:
    time.sleep(3600)


def _one_home(_root: Path) -> list[dict[str, str]]:
    return [{"person_id": RAW}]


def _all_resolved(_root: Path) -> list[dict[str, str]]:
    return [{"person_id": RAW, "cell_status": "resolved"}] * checks.PEOPLE


def _leaky_receipt(folder: Path) -> None:
    checks.T3_CHANGED[LEAKY] = ("swap/adapter_manifest.json",)
    checks.t3_planted(folder, LEAKY)


# Cases that show no token by themselves: which code is said, and by what.
CASES: dict[str, tuple[Case, str]] = {
    "nothing_wrong": (lambda _: None, "HELD"),
    "fail_traced_empty": (lambda _: pytest.fail("", pytrace=True), "UNEXPECTED"),
    "fail_untraced_empty": (lambda _: pytest.fail("", pytrace=False), "UNEXPECTED"),
    "refusal_with_a_text": (_refusal(RAW), "UNEXPECTED"),
    "refusal_with_a_number": (_refusal(Code.HELD.value), "UNEXPECTED"),
    "hang": (_hang, "UNEXPECTED"),
    # The makers of raw values, called after the search list is held.
    "needles": (_without_needles, "NEEDLES"),
    "tables": (_patched("combined_tables", _broken, checks.t2_large_table), "TABLES"),
    "proofs": (_patched("combined_tables", _broken, checks.t5_search), "TABLES"),
    "label": (
        _patched("door_label", _broken, lambda at: checks.t3_planted(at, "version")),
        "LABEL",
    ),
    # The owner of a point: its maker fails, and it finds none.
    "owner_error": (
        _patched("point_cell", _broken, checks.t2_large_table),
        "T2_TABLE_OWNER",
    ),
    "owner_missing": (_no_owner, "T2_BORDER_OWNER"),
    # With the search blinded, the receipt alone finds the leaky build.
    "receipt": (
        _patched("_holds", lambda *_: False, _leaky_receipt),
        "RIGHT_RECEIPT",
    ),
    # Two neighbouring checks of T4: each is told from the other.
    "row_count": (
        _patched("_residence", _one_home, checks.t4_unplaced),
        "T4_ROW_COUNT",
    ),
    "unresolved_count": (
        _patched("_residence", _all_resolved, checks.t4_unplaced),
        "T4_UNRESOLVED_COUNT",
    ),
}
# The ways out of a build. A failed left build must keep the right one from starting.
LEFT = {
    **dict.fromkeys(sorted(LEAKS), "LEFT_HOLDS_RAW"),
    **dict.fromkeys(QUIET_LEAKS, "LEFT_HOLDS_RAW"),
    **dict.fromkeys(("stdout", "stderr", LOUD), "LEFT_PRINTED_RAW"),
    "link": "LEFT_ODD_ENTRY",
    "beside": "LEFT_OUTSIDE",
    "word": "LEFT_PRINTED",
    QUIET: "LEFT_QUIET",
}
RIGHT = {
    LOUD: "RIGHT_PRINTED_RAW",
    **dict.fromkeys(("input", "work", LEAKY, *QUIET_LEAKS), "RIGHT_HOLDS_RAW"),
    QUIET: "RIGHT_QUIET",
}
ASKED = {
    **{f"test_way[{name}]": said for name, (_way, said) in WAYS.items()},
    **{f"test_way[after_{name}]": "HELD" for name in WAYS},
    **{f"test_case[{name}]": said for name, (_case, said) in CASES.items()},
    **{f"test_left[{plant}]": said for plant, said in LEFT.items()},
    **{f"test_right[{plant}]": said for plant, said in RIGHT.items()},
}
# The tests of the inner run ask as the real ones do, through the same `_said`. With
# INNER_DOOR open, their process reads back what the child printed: that must show.
INNER_TESTS = """
import logging
import os
import sys
import threading
import warnings

import pytest
import test_address_twice as outer
from address_codes import Code

BEFORE = []


def ask(folder, *asked):
    said = outer._said(folder, *asked)
    if os.environ["INNER_DOOR"] == "open":
        for name in ("child.out", "child.err"):
            print((folder / name).read_text(errors="replace"))
    with pytest.raises(ChildProcessError):  # no child is left behind
        os.waitpid(-1, os.WNOHANG)
    assert said is Code.HELD


def state():
    # What a way could leave changed in this process for the test that comes next.
    streams = [os.fstat(number).st_ino for number in (1, 2)]
    hooks = [sys.unraisablehook, threading.excepthook, sys.excepthook]
    rest = [logging.root.manager.disable, list(logging.root.handlers)]
    return [streams, hooks, len(rest[1]), rest[0], list(warnings.filters),
            threading.active_count(), sys.stdout.closed, sys.stderr.closed]


# After each way comes a test with nothing wrong, in the same process.
@pytest.mark.parametrize("way", [name for way in WAYS for name in (way, "after_" + way)])
def test_way(tmp_path, monkeypatch, way):
    BEFORE.append(state())
    assert BEFORE[-1] == BEFORE[0]
    if way == "start_error":
        path = os.path.abspath("broken") + os.pathsep + outer.PYTHONPATH
        monkeypatch.setattr(outer, "PYTHONPATH", path)
    ask(tmp_path, "way", way if way in WAYS else "nothing_wrong")


@pytest.mark.parametrize("case", CASES)
def test_case(tmp_path, monkeypatch, case):
    if case == "hang":
        monkeypatch.setattr(outer, "LIMIT", 5)
    ask(tmp_path, "way", case)


@pytest.mark.parametrize("plant", LEFT)
def test_left(tmp_path, plant):
    ask(tmp_path, "pair", plant, "")


@pytest.mark.parametrize("plant", RIGHT)
def test_right(tmp_path, plant):
    ask(tmp_path, "pair", "", plant)
"""


def _way_tokens() -> dict[str, str]:
    """A token of the table for each way, no two alike."""
    return dict(zip(WAYS, checks._tokens(checks._tables()[-1].rows), strict=False))


def take_way(folder: Path, name: str) -> None:
    if name in WAYS:
        WAYS[name][0](_way_tokens()[name])
    else:
        CASES[name][0](folder)


def plant_pair(folder: Path, left_plant: str, plant: str) -> None:
    checks._clean_pair(folder, plant=plant, left_plant=left_plant)


def _inner_run(folder: Path, door: str, only: str) -> tuple[int, str]:
    """Run the inner tests in a real pytest, in the longest form of report."""
    broken = folder / "broken"
    broken.mkdir(parents=True)
    fault = f"raise ValueError({_way_tokens()['start_error']!r})\n"
    (broken / "address_checks.py").write_text(fault, encoding="utf-8")
    lists = {"WAYS": WAYS, "CASES": CASES, "LEFT": LEFT, "RIGHT": RIGHT}
    names = "".join(f"{key} = {json.dumps(list(of))}\n" for key, of in lists.items())
    (folder / "test_inner.py").write_text(names + INNER_TESTS, encoding="utf-8")
    (folder / "inner.ini").write_text("[pytest]\n", encoding="utf-8")
    env = {
        **checks._environment(folder, checks.HASH_A, checks.ZONE_A),
        "PYTHONPATH": os.pathsep.join((str(checks.PARENT.parent), checks.PYTHONPATH)),
        "TMPDIR": str(folder),
        "COLUMNS": "300",
        "INNER_DOOR": door,
    }
    options = (
        "-c inner.ini --rootdir=. --basetemp=inner -p no:cacheprovider"
        " -vv --tb=long --showlocals -rA --log-level=DEBUG -o log_cli=true"
        " --junitxml=inner.xml -o junit_logging=all -k"
    )
    done = subprocess.run(
        [
            *(sys.executable, "-P", "-m", "pytest"),
            *(*options.split(), only, "test_inner.py"),
        ],
        cwd=folder,
        env=env,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        check=False,
    )
    report = done.stdout + done.stderr + (folder / "inner.xml").read_bytes()
    return done.returncode, report.decode("utf-8", "replace")


def t7_ways_out(folder: Path) -> None:
    ended, report = _inner_run(folder / "shut", "shut", "test_")
    leaked = checks._holds(report.encode(), checks._needles())
    checks.demand(not leaked, Code.T7_SHUT_RAW)
    checks.demand(ended == 1, Code.T7_SHUT_EXIT)
    failed = r"^FAILED test_inner\.py::(\S+) - .*<Code\.(\w+): \d+> is <Code\.HELD: "
    said = dict(re.findall(failed, report, re.M))
    held = re.findall(r"^PASSED test_inner\.py::(\S+)$", report, re.M)
    said.update(dict.fromkeys(held, "HELD"))
    checks.demand(said == ASKED, Code.T7_SHUT_CODES)
    count = f" {len(ASKED) - len(held)} failed, {len(held)} passed in "
    checks.demand(count in report, Code.T7_SHUT_COUNT)
    roots = {path.name for path in (folder / "shut" / "inner").glob("test_left_*0/*")}
    left_alone = {"left", "note.txt", "child.out", "child.err"}
    checks.demand(roots == left_alone, Code.T7_SECOND_BUILD)
    # The same ways in a test process that reads the child's files: each one shows.
    _ended, report = _inner_run(folder / "open", "open", "test_way")
    tokens = _way_tokens()
    shown = [name for name in WAYS if tokens[name][checks.TOKEN_PREFIX :] in report]
    checks.demand(shown == list(WAYS), Code.T7_OPEN_SILENT)
