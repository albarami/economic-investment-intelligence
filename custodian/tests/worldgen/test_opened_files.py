"""SYN-04 on hand-written and generated traces of invented files only."""

from __future__ import annotations

import json
import random
import traceback
from typing import Any

import pytest
from custodian.tests.worldgen import test_input_record as invented
from custodian.tests.worldgen.sealed_world_helpers import canonical, digest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.input_record import check_opened
from eii_custodian.worldgen.opened_files import (
    MAX_LINE_BYTES,
    MAX_TRACE_BYTES,
    Mount,
    TraceError,
    read_trace,
)
from eii_custodian.worldgen.sealed import SealedWorldError
from sandbox_profiles import WORLD_MOUNT_ROLES

MOUNTS = (
    Mount("/out", "write", "output"),
    Mount("/cache", "read", "public_cache"),
    Mount("/lib", "read", "system"),
    Mount("/app", "read", "code"),
    Mount("/calibration/companies.csv", "read", "calibration"),
)
GOOD = b'71 open("/cache/a", O_RDONLY) = 3</cache/a>\n'
MISS = b'72 open("/outside/probe", O_RDONLY) = -1 ENOENT (No such file or directory)\n'
CUT = b'71 open("/cache/a", O_RDONLY <unfinished ...>\n'
END = b"71 <... open resumed>) = 3</cache/a>\n"


def _refuses(trace: Any, code: str, mounts: Any = MOUNTS) -> None:
    with pytest.raises(Exception) as caught:
        read_trace(trace, mounts)
    error = caught.value
    assert type(error) is TraceError
    assert error.args == (code,)
    assert str(error) == code
    assert repr(error) == f"TraceError('{code}')"
    assert error.__cause__ is None
    assert error.__context__ is None
    assert vars(error) == {}
    assert traceback.format_exception_only(error) == [
        f"eii_custodian.worldgen.opened_files.TraceError: {code}\n"
    ]


def test_t1_three_processes() -> None:
    trace = (
        b'4312 openat(AT_FDCWD</cache>, "z",  <unfinished ...>\n'
        b'5390 openat(4</lib>, "hidden",  <unfinished ...>\n'
        b'6991 execve("/app/run", ["run", "private-argument"], []) = 0</app/run>\n'
        b"5390 --- SIGINT {si_signo=SIGINT, si_code=SI_USER} ---\n"
        b"5390 <... openat resumed>O_RDONLY) = 7</lib/hidden>\n"
        b'6991 open("/cache/a", O_RDONLY) = 8</cache/a>\n'
        b"4312 <... openat resumed>O_RDONLY|O_CLOEXEC) = 5</cache/z>\n"
        b'4312 open("/calibration/companies.csv", O_RDONLY) = 6</calibration/companies.csv>\n'
        b'5390 open("/outside/probe", O_RDONLY) = -1 ENOENT (No such file or directory)\n'
        b"5390 +++ killed by SIGINT +++\n"
        b'6991 creat("/out/result", 0600) = 4</out/result>\n'
        b"6991 +++ exited with 0 +++\n"
    )
    summary = read_trace(trace, MOUNTS)
    events = [
        ("openat", "/cache/z", False, True),
        ("openat", "/lib/hidden", False, True),
        ("execve", "/app/run", False, True),
        ("open", "/cache/a", False, True),
        ("open", "/calibration/companies.csv", False, True),
        ("open", "/outside/probe", False, False),
        ("creat", "/out/result", True, True),
    ]
    assert summary.trace_sha256 == digest(trace)
    assert summary.body == canonical(
        {
            "mounts_sha256": digest(canonical(sorted(MOUNTS))),
            "opens_sha256": digest(
                canonical(sorted(digest(canonical(e)) for e in events))
            ),
            "processes": 3,
            "failed": {"outside": 1},
            "mounts": [
                {"class": "code", "count": 1},
                {"class": "public_cache", "places": ["/cache/a", "/cache/z"]},
                {"class": "calibration", "places": ["/calibration/companies.csv"]},
                {"class": "system", "count": 1},
                {"class": "output", "count": 1},
            ],
        }
    )
    assert summary.input_places() == (
        "/cache/a",
        "/cache/z",
        "/calibration/companies.csv",
    )
    assert "/cache" not in repr(summary)


def test_t1_same_call_in_flight() -> None:
    # Pairing the first cut with the first return would hide a prohibited probe.
    trace = (
        GOOD
        + b'71 open("/cache/none", O_RDONLY <unfinished ...>\n'
        + b'72 open("/calibration/none", O_RDONLY <unfinished ...>\n'
        + b"72 <... open resumed> ) = -1 ENOENT (Gone)\n"
        + b"71 <... open resumed>) = 4</cache/none>\n"
    )
    _refuses(trace, "TRACE_CALIBRATION")


def test_t1_files_and_metadata() -> None:
    trace = (
        GOOD
        + b'71 open("/cache/b", O_PATH) = 6</cache/b>\n'
        + b'71 open("/cache/sub", O_RDONLY|O_DIRECTORY) = 9</cache/sub>\n'
        + b'71 open("/lib/x", O_RDONLY) = 9</lib/x>\n' * 2
        + b'71 open("/calibration2/probe", O_RDONLY) = -1 EACCES (Denied)\n'
        + b"71 --- SIGINT {si_signo=SIGINT, ...} ---\n"
    )
    summary = read_trace(trace, MOUNTS)
    # A path-only open cannot prove a cache file read but cannot hide an extra file.
    assert summary.input_places() == ("/cache/a", "/cache/b")
    document = json.loads(summary.body)
    assert document["failed"] == {"outside": 1}
    assert document["mounts"][1]["places"] == ["/cache/a", "/cache/b", "/cache/sub"]
    assert document["mounts"][3] == {"class": "system", "count": 1}


def test_t1_order_and_multiplicity() -> None:
    other = b'72 open("/cache/b", O_RDONLY) = 9</cache/b>\n'
    first = read_trace(GOOD + other + GOOD, MOUNTS)
    second = read_trace(other + CUT + END + GOOD, MOUNTS[::-1])
    assert first.body == second.body
    assert first.trace_sha256 != second.trace_sha256
    assert first.input_places() == ("/cache/a", "/cache/b")
    assert first.body != read_trace(other + GOOD, MOUNTS).body
    changed = (Mount("/out", "read", "output"), *MOUNTS[1:])
    assert first.body != read_trace(GOOD + other + GOOD, changed).body


@pytest.mark.parametrize(
    ("printed", "plain"),
    [
        (r"a\"b", 'a"b'),
        (r"a\\b", "a\\b"),
        (r"a\nb", "a\nb"),
        (r"\'\?", "'?"),
        (r"a\101b", "aAb"),
        (r"\1\22\177", "\x01\x12\x7f"),
        (r"\a\b\f\r\t\v", "\a\b\f\r\t\v"),
        (r"\x61\x62", "ab"),
        (r"\303\251", "é"),
        (r"\xd9\x86", "ن"),
        ("موج", "موج"),
        ("a, (b) = c", "a, (b) = c"),
        ("name...inside", "name...inside"),
    ],
)
def test_t2_c_paths(printed: str, plain: str) -> None:
    trace = f'12 open("/cache/{printed}", O_RDONLY) = 3</cache/{printed}>\n'
    assert read_trace(trace.encode(), MOUNTS).input_places() == (f"/cache/{plain}",)


@pytest.mark.parametrize(
    "line",
    [
        'openat(3</cache/sub>, "../a", O_RDONLY) = 4</cache/a>',
        'openat(AT_FDCWD</cache>, "./a", O_RDONLY) = 4</cache/a>',
        'open("/cache/../other", O_RDONLY) = 4</cache/a>',
        'open("/outside/link", O_RDONLY) = 4</cache/a>',
        'openat2(AT_FDCWD</cache>, "a", {flags=O_RDONLY, resolve=0}, 24) = 3</cache/a>',
    ],
)
def test_t2_returned_place(line: str) -> None:
    assert read_trace(f"71 {line}\n".encode(), MOUNTS).input_places() == ("/cache/a",)


@pytest.mark.parametrize(
    ("line", "code"),
    [
        ('open("/cache/a", O_RDONLY) = 4</cache/a (deleted)>', "TRACE_DELETED"),
        ('open("/cache/a", O_RDONLY) = 4</outside/probe>', "TRACE_OUTSIDE"),
        ('open("/cache/../a", O_RDONLY) = 4</outside/a>', "TRACE_OUTSIDE"),
        ('open("/cache2/a", O_RDONLY) = 4</cache2/a>', "TRACE_OUTSIDE"),
        ('open("/cache/a"..., O_RDONLY) = 4</cache/a>', "TRACE_ARGUMENTS"),
        ('open("/cache/a", O_RDONLY) = 4</cache/a>...', "TRACE_RESULT"),
        ('reopen("/cache/a", O_RDONLY) = 3</cache/a>', "TRACE_CALL"),
        ("syscall_0xbad(0x1, ...) = -1 ENOSYS", "TRACE_CALL"),
        ("unknown line", "TRACE_LINE"),
    ],
)
def test_t2_odd_refusals(line: str, code: str) -> None:
    _refuses(GOOD + f"72 {line}\n".encode(), code)


def test_t2_relative_failures_and_exact_mount() -> None:
    trace = (
        GOOD
        + b'71 openat(3</cache>, "a", O_RDONLY) = -1 ENOENT (Gone)\n'
        + b'71 openat(AT_FDCWD</cache>, "b", O_RDONLY) = -1 EACCES (Denied)\n'
        + b'71 openat(3</cache>, "/lib/c", O_RDONLY) = -1 ENOENT (Gone)\n'
        + b'71 execve("/app/no", ["no"], 0xabc /* 2 vars */) = -1 EACCES (Denied)\n'
        + b'71 open_by_handle_at(3</lib>, {handle_bytes=1, handle_type=1, f_handle="a"}, O_RDONLY) = -1 ESTALE (Gone)\n'
        + b'71 open("/out/active", O_WRONLY) = 4</out/active>\n'
        + b'71 openat2(4</out>, "work", {flags=O_RDWR|O_CREAT, mode=0600, resolve=RESOLVE_BENEATH}, 24) = 6</out/work>\n'
        + b'71 open("/out/read/x", O_RDONLY) = 5</out/read/x>\n'
    )
    summary = read_trace(trace, (*MOUNTS, Mount("/out/read", "read", "public_cache")))
    assert json.loads(summary.body)["failed"] == {
        "public_cache": 2,
        "system": 1,
        "code": 1,
        "unknown": 1,
    }
    assert summary.input_places() == ("/cache/a", "/out/read/x")


@pytest.mark.parametrize(
    ("trace", "code"),
    [
        (b"", "TRACE_EMPTY"),
        ("trace", "TRACE_SHAPE"),
        (GOOD[:-1], "TRACE_END"),
        (GOOD + b"\n", "TRACE_LINE"),
        (GOOD + b"missing pid\n", "TRACE_LINE"),
        (GOOD + b"[pid 71] +++ exited with 0 +++\n", "TRACE_LINE"),
        (GOOD + b"71 \xff/private\n", "TRACE_TEXT"),
        (GOOD + b"71 \x00/private\n", "TRACE_TEXT"),
        (GOOD + b"71 +++ exited with 0 +++ trailing\n", "TRACE_LINE"),
        (GOOD + b"71 --- SIGINT {si_signo=SIGINT} --- extra\n", "TRACE_LINE"),
        (GOOD + CUT, "TRACE_INCOMPLETE"),
        (GOOD + b"71 --- SIGBOGUS {si_signo=SIGBOGUS} ---\n", "TRACE_LINE"),
        (GOOD + END, "TRACE_RESUME"),
        (GOOD + CUT + END.replace(b"71", b"72"), "TRACE_RESUME"),
        (GOOD + CUT + END.replace(b"open", b"creat"), "TRACE_RESUME"),
        (GOOD + CUT + CUT + END, "TRACE_BUSY"),
        (GOOD + CUT + GOOD + END, "TRACE_BUSY"),
        (GOOD + CUT + b"71 +++ exited with 0 +++\n" + END, "TRACE_BUSY"),
        (GOOD + b"71 +++ exited with 0 +++\n" + GOOD, "TRACE_EXITED"),
        (GOOD + b"71 <unfinished ...>\n", "TRACE_LINE"),
        (MISS, "TRACE_NO_SUCCESS"),
        (b"72 +++ exited with 0 +++\n", "TRACE_NO_SUCCESS"),
        (b'71 open("/lib/a", O_RDONLY) = 4</lib/a>\n', "TRACE_NO_PUBLIC"),
        (b'71 open("/cache", O_RDONLY) = 4</cache>\n', "TRACE_NO_PUBLIC"),
        (
            b'71 open("/cache/a", O_RDONLY|O_DIRECTORY) = 4</cache/a>\n',
            "TRACE_NO_PUBLIC",
        ),
        (b'71 open("/cache/a", O_PATH) = 4</cache/a>\n', "TRACE_NO_PUBLIC"),
    ],
)
def test_t3_trace_refusal(trace: Any, code: str) -> None:
    _refuses(trace, code)


def test_t2_all_fixed_calibration_places() -> None:
    places = [place for _, place in WORLD_MOUNT_ROLES]
    mounts = tuple(Mount(place, "read", "calibration") for place in places)
    trace = b"".join(
        f'71 open("{place}", O_RDONLY) = 3<{place}>\n'.encode() for place in places
    )
    summary = read_trace(GOOD + trace, (MOUNTS[1], *mounts))
    assert summary.input_places() == tuple(sorted(["/cache/a", *places]))


def test_t3_byte_bounds() -> None:
    prefix = GOOD + b"73 "
    _refuses(prefix + b"a" * MAX_TRACE_BYTES + b"\n", "TRACE_SIZE")
    _refuses(prefix + b"a" * MAX_LINE_BYTES + b"\n", "TRACE_LINE_SIZE")
    # Two acceptable physical lines can still give an oversized logical call.
    half = b"a" * (MAX_LINE_BYTES // 2)
    _refuses(
        GOOD
        + b'73 open("/'
        + half
        + b" <unfinished ...>\n73 <... open resumed>"
        + half
        + b'", O_RDONLY) = 4</cache/a>\n',
        "TRACE_LINE_SIZE",
    )


@pytest.mark.parametrize(
    ("line", "code"),
    [
        ('open("/cache/a", O_RDONLY) = 3', "TRACE_DESCRIPTOR"),
        ('execve("/app/run", ["run"], []) = 1</app/run>', "TRACE_RESULT"),
        ('execve("/app/run", ["run"], []) = 0', "TRACE_DESCRIPTOR"),
        ('execve("/app/run", ["run"...], []) = 0</app/run>', "TRACE_ARGUMENTS"),
        (
            'open_by_handle_at(3</lib>, {handle_bytes=1, handle_type=1, f_handle="a"}, O_RDONLY) = 3</cache/a>',
            "TRACE_HANDLE",
        ),
        ('open("/cache/a", O_RDONLY) = 3<relative>', "TRACE_PATH"),
        ('open("/cache/a", O_RDONLY) = 3</cache/../a>', "TRACE_PATH"),
        ('open("/cache/a", O_RDONLY) = 3</cache/./a>', "TRACE_PATH"),
        ('open("/cache/a", O_RDONLY) = 3</cache//a>', "TRACE_PATH"),
        ('open("/cache/a", O_RDONLY) = 3</cache/a...>', "TRACE_PATH"),
        ('open("/cache/a", O_RDONLY) = 3</cache/a> text', "TRACE_RESULT"),
        ('open("/cache/a", O_RDONLY) = -1 EBOGUS (Gone)', "TRACE_RESULT"),
        ('open("/cache/a", O_RDONLY) = -1 ENOENT', "TRACE_RESULT"),
        ('open("/cache/a", O_RDONLY) = ?', "TRACE_RESULT"),
        ('open("/cache/a", O_RDONLY) = -1 ENOENT (Gone) = 3</outside>', "TRACE_RESULT"),
        (
            'open("/cache/a", O_RDONLY) = 3</cache/a> <unfinished ...> extra',
            "TRACE_RESULT",
        ),
        ('open("/cache/a", O_RDONLY) = 3</cache/a>\\n', "TRACE_RESULT"),
        (
            'open("/cache/a", O_RDONLY) = 3</cache/a> 72 open("b", O_RDONLY) = 3</cache/b>',
            "TRACE_RESULT",
        ),
        (r'open("/cache/\q", O_RDONLY) = 3</cache/a>', "TRACE_ESCAPE"),
        (r'open("/cache/a", O_RDONLY) = 3</cache/\777>', "TRACE_ESCAPE"),
        (r'open("/cache/a", O_RDONLY) = 3</cache/\xGG>', "TRACE_ESCAPE"),
        (r'open("/cache/a", O_RDONLY) = 3</cache/\377>', "TRACE_TEXT"),
        (r'open("/cache/a", O_RDONLY) = 3</cache/\000>', "TRACE_PATH"),
        ('open("a", O_RDONLY) = -1 ENOENT (Gone)', "TRACE_RELATIVE"),
        ('openat(7, "a", O_RDONLY) = 3</cache/a>', "TRACE_RELATIVE"),
        ('openat(7<relative>, "a", O_RDONLY) = 3</cache/a>', "TRACE_PATH"),
        ('openat(7</cache>, "../a", O_RDONLY) = -1 ENOENT (Gone)', "TRACE_PATH"),
        ('open("/cache/a", O_RDONLXY) = 3</cache/a>', "TRACE_FLAGS"),
        ('open("/cache/a", O_WRONLYX) = 3</cache/a>', "TRACE_FLAGS"),
        ('open("/cache/a", O_CLOEXEC) = 3</cache/a>', "TRACE_FLAGS"),
        ('open("/cache/a", O_RDONLY|O_WRONLY) = 3</cache/a>', "TRACE_FLAGS"),
        ('open("/cache/a", O_RDONLY|O_RDONLY) = 3</cache/a>', "TRACE_FLAGS"),
        ('open("/cache/a", O_RDONLY, 0600) = 3</cache/a>', "TRACE_FLAGS"),
        ('open("/cache/a", O_RDONLY|O_CREAT) = 3</cache/a>', "TRACE_FLAGS"),
        (
            'openat2(4</cache>, "a", {flags=O_RDONLY, sneaky=1}, 24) = 3</cache/a>',
            "TRACE_ARGUMENTS",
        ),
        ('open("/calibration", O_RDONLY) = -1 ENOENT (Gone)', "TRACE_CALIBRATION"),
        ('open("/calibration/no", O_RDONLY) = -1 ENOENT (Gone)', "TRACE_CALIBRATION"),
        (
            r'openat(AT_FDCWD</>, "\143alibration/no", O_RDONLY) = -1 ENOENT (Gone)',
            "TRACE_CALIBRATION",
        ),
        (
            'open("/calibration/companies.csv/x", O_RDONLY) = 4</calibration/companies.csv/x>',
            "TRACE_OUTSIDE",
        ),
        ('open("/cache/a", O_WRONLY|O_TMPFILE, 0600) = 3</cache/a>', "TRACE_WRITE"),
        ('open("/cache/a", O_RDWR) = 3</cache/a>', "TRACE_WRITE"),
        ('open("/cache/a", O_RDONLY|O_TRUNC) = 3</cache/a>', "TRACE_WRITE"),
        ('open("/cache/a", O_RDONLY|O_APPEND) = 3</cache/a>', "TRACE_WRITE"),
        ('open("/cache/a", O_RDONLY|O_CREAT, 0600) = 3</cache/a>', "TRACE_WRITE"),
        ('openat(3</out>, "a", O_WRONLY) = 4</cache/a>', "TRACE_WRITE"),
        ('openat2(3</cache>, "a", {flags=O_RDWR}, 24) = 3</cache/a>', "TRACE_WRITE"),
        ('creat("/cache/a", 0600) = 3</cache/a>', "TRACE_WRITE"),
    ],
)
def test_t3_call_refusal(line: str, code: str) -> None:
    _refuses(GOOD + f"72 {line}\n".encode(), code)


@pytest.mark.parametrize(
    "invalid",
    [
        (),
        list(MOUNTS),
        (*MOUNTS, MOUNTS[0]),
        (*MOUNTS, ("/other", "read", "code")),
        (*MOUNTS, Mount("/other", "rw", "code")),
        (*MOUNTS, Mount("/other", "read", "unknown")),
        (*MOUNTS, Mount("/other", "write", "code")),
        (*MOUNTS, Mount("/other", "read", "calibration")),
        (*MOUNTS, Mount("/calibration", "read", "calibration")),
        (*MOUNTS, Mount("/calibration/unlisted", "read", "calibration")),
        (*MOUNTS, Mount("/calibration/companies.csv/other", "read", "code")),
        (*MOUNTS, Mount("/calibration/workforce.csv", "read", "code")),
        (*MOUNTS, Mount("/", "read", "system")),
        (*MOUNTS, Mount("relative", "read", "code")),
        (*MOUNTS, Mount("/out/./t", "read", "code")),
        (*MOUNTS, Mount("/out/../t", "read", "code")),
        (*MOUNTS, Mount("/out//t", "read", "code")),
        (*MOUNTS, Mount("/out/", "read", "code")),
        (*MOUNTS, Mount("/out/\ud800", "read", "code")),
        (*MOUNTS, Mount("/out/\0", "read", "code")),
        (*MOUNTS, Mount([], "read", "code")),
        (*MOUNTS, Mount("/bad", "read", [])),
    ],
)
def test_t3_mount_refusal(invalid: Any) -> None:
    _refuses(GOOD, "TRACE_MOUNTS", invalid)


def test_t3_nested_read_mount() -> None:
    line = b'71 creat("/out/fixed/x", 0600) = 3</out/fixed/x>\n'
    fixed = Mount("/out/fixed", "read", "code")
    for mounts in ((*MOUNTS, fixed), (fixed, *MOUNTS)):
        _refuses(GOOD + line, "TRACE_WRITE", mounts)


def test_t3_closed_error() -> None:
    for unknown in ("/outside/probe", b"/outside/probe", [], "TRACE_WRITE_MORE"):
        assert TraceError(unknown).args == ("TRACE_SHAPE",)
    _refuses(
        GOOD + b'71 open("/outside/probe", O_RDONLY) = 4</outside/probe>\n',
        "TRACE_OUTSIDE",
    )


def _mix(
    places: list[str], seed: int, force_cut: int | None = None
) -> tuple[bytes, list[tuple[str, str]]]:
    """An independent writer. Preserve order in each lane, then interleave lanes."""
    draw = random.Random(seed)
    lanes: dict[int, list[str]] = {}
    events = []
    for index, place in enumerate(places):
        pid = 99 if index == force_cut else draw.randrange(50, 54)
        parent, leaf = place.rsplit("/", 1)
        encoded = "".join(f"\\{byte:03o}" for byte in leaf.encode())
        if index == force_cut or draw.choice([True, False]):
            call = f'openat(5<{parent}>, "{encoded}", O_RDONLY) = 3<{parent}/{encoded}>'
        else:
            call = f'open("{parent}/{encoded}", O_RDONLY) = 4<{parent}/{encoded}>'
        queue = lanes.setdefault(pid, [])
        name = call.split("(")[0]
        events.append((name, place))
        if index == force_cut or draw.choice([True, False]):
            point = draw.randrange(len(name) + 1, len(call))
            queue.append(f"{pid} {call[:point]} <unfinished ...>\n")
            queue.append(f"{pid} <... {name} resumed>{call[point:]}\n")
        else:
            queue.append(f"{pid} {call}\n")
    lines = []
    while lanes:
        pid = draw.choice(list(lanes))
        lines.append(lanes[pid].pop(0))
        if not lanes[pid]:
            del lanes[pid]
    return "".join(lines).encode(), events


_PLACES = st.lists(
    st.text(alphabet='abzبé 0\\<>"\n,()', max_size=10).map(
        lambda name: "/cache/p" + name
    ),
    min_size=1,
    max_size=15,
)


@settings(deadline=None)
@given(_PLACES, st.integers())
@example(["/cache/one", "/cache/two", "/cache/three", "/cache/four"], 12)
def test_t4_interleaved_opens(places: list[str], seed: int) -> None:
    trace, calls = _mix(places, seed)
    summary = read_trace(trace, MOUNTS)
    assert summary.input_places() == tuple(sorted(set(places)))
    events = [digest(canonical([name, path, False, True])) for name, path in calls]
    assert json.loads(summary.body)["opens_sha256"] == digest(canonical(sorted(events)))


@settings(deadline=None)
@given(_PLACES, st.integers(), st.integers(min_value=0, max_value=15), st.booleans())
@example(["/cache/control"], 7, 1, True)
@example(["/cache/control"], 22, 0, False)
def test_t5_one_outside(places: list[str], seed: int, at: int, split: bool) -> None:
    index = min(at, len(places))
    mixed = [*places[:index], "/outside/probe", *places[index:]]
    trace, _ = _mix(mixed, seed, index if split else None)
    _refuses(trace, "TRACE_OUTSIDE")


def test_t6_input_record_bridge() -> None:
    record = invented.build()
    values = dict(invented.opened())
    extra = "/public/extra.csv"
    mounts = (
        Mount("/public", "read", "public_cache"),
        Mount("/world/manifest.json", "read", "manifest"),
        Mount("/world/groups.json", "read", "group_list"),
        Mount("/scenario/world.json", "read", "scenario"),
        Mount("/scenario/commitment.json", "read", "scenario"),
        *(
            Mount(path, "read", "calibration")
            for path in values
            if path.startswith("/calibration/")
        ),
        Mount("/lib", "read", "system"),
        Mount("/out", "write", "output"),
    )

    def compare(places: list[str]) -> None:
        trace, _ = _mix([*places, "/lib/support", "/out/result", "/public/z.csv"], 9)
        opened = read_trace(trace, mounts).input_places()
        assert opened == tuple(sorted(set(places)))
        check_opened(
            record,
            tuple((place, values.get(place, digest(b"extra"))) for place in opened),
        )

    compare(list(values))
    with pytest.raises(SealedWorldError, match=r"^RECORD_OPENED_EXTRA$"):
        compare([*values, extra])
    with pytest.raises(SealedWorldError, match=r"^RECORD_OPENED_MISSING$"):
        compare([path for path in values if path != "/scenario/world.json"])
