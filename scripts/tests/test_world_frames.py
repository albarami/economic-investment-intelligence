"""Whole private-channel messages, using invented bytes and owned pipes only."""

from __future__ import annotations

import errno
import fcntl
import gc
import json
import os
import subprocess
import sys
import tempfile
import threading
import unittest
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from unittest.mock import patch

from hypothesis import given, settings
from hypothesis import strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "sandbox_inside"))

import world_channel as channel

import sandbox_launch as launch
import sandbox_profiles as tables
import world_inputs

DIGEST = b"0123456789abcdef" * 4
REAL_READ = os.read
REAL_WRITE = os.write
REAL_PIPE = os.pipe
REAL_DUP2 = os.dup2
REAL_CLOSE = os.close
OUT = tables.WORLD_CHANNEL_OUT
IN = tables.WORLD_CHANNEL_IN

FRESH = "EII_WORLD_FRAMES_FRESH"  # set only in the process that this file starts
FRESH_LIMIT_S = 120


def run_fresh(*names: str, held: tuple[int, ...] = ()) -> tuple[int, str]:
    """Run tests of this file in a process that holds no file of this one but `held`."""
    done = subprocess.run(
        [
            sys.executable,
            "-m",
            "unittest",
            *(f"{Path(__file__).stem}.{n}" for n in names),
        ],
        cwd=Path(__file__).resolve().parent,
        env={**os.environ, FRESH: "1"},
        pass_fds=held,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        timeout=FRESH_LIMIT_S,
        check=False,
    )
    return done.returncode, done.stdout


def in_fresh_process[T: unittest.TestCase](
    test: Callable[[T], None],
) -> Callable[[T], None]:
    """The launcher starts with the fixed numbers free; so does each of these tests.

    The files that earlier tests of a long shared process left open stay outside.
    """

    def fresh(self: T) -> None:
        if FRESH in os.environ:
            self.assertFalse(world_inputs._channel_busy(), "a fixed number is in use")
            test(self)
            return
        code, text = run_fresh(f"{type(self).__name__}.{test.__name__}")
        self.assertEqual(code, 0, text)
        self.assertRegex(text, r"(?s)\nRan 1 test in .*\nOK\n\Z")

    fresh.__name__ = test.__name__
    fresh.__qualname__ = test.__qualname__
    fresh.__doc__ = test.__doc__
    return fresh


def open_numbers() -> list[int]:
    """The open descriptors of this process, without the one that lists them."""
    found: list[int] = []
    for name in os.listdir("/proc/self/fd"):
        try:
            os.fstat(int(name))
        except OSError:
            # The descriptor of the listing itself: closed when the list is back.
            continue
        found.append(int(name))
    return sorted(found)


@dataclass
class Watched:
    """What one watched run of the two steps left behind."""

    before: list[int] = field(default_factory=list)
    after: list[int] = field(default_factory=list)
    result: world_inputs.WorldStepsResult | None = None
    error: Exception | None = None
    steps: list[int] = field(default_factory=list)
    handed: list[bytes] = field(default_factory=list)
    stray: list[int] = field(default_factory=list)
    free_at_read: list[bool] = field(default_factory=list)
    same_file: bool = False


def watched_run(
    *,
    dup2_fails: tuple[int, int] | None = None,
    pipe_fails: int = 0,
    sandbox_fails: int = 0,
    close_fails: tuple[int, int] | None = None,
    read_fails: int = 0,
    bad_answer: int = 0,
    first_code: bool = False,
    foreign: tuple[int, int, int] | None = None,
    lands: bool = False,
) -> Watched:
    """Run the two steps on a stand-in sandbox and watch every descriptor.

    A step is 1 or 2. ``dup2_fails`` is (step, fixed number). ``pipe_fails`` is
    the call of ``os.pipe`` that fails. ``close_fails`` is (pipe, end): its first
    closing closes and then reports an error. ``foreign`` is (step, fixed number,
    descriptor of a file of the case): that file takes the number when the
    answer of the step is read. With ``lands`` each new pipe has the end that
    is bound already on its fixed number. Every closing of a number that is not
    open is kept in ``stray``.
    """
    pipes: list[tuple[int, int]] = []
    fired: set[str] = set()
    watched = Watched()

    def step_now() -> int:
        return 1 if len(pipes) == 1 else 2

    def pipe() -> tuple[int, int]:
        if len(pipes) + 1 == pipe_fails:
            raise OSError(errno.EMFILE, "invented pipe failure")
        reader, writer = REAL_PIPE()
        if lands and len(pipes) == 1:
            REAL_DUP2(reader, IN)
            REAL_CLOSE(reader)
            reader = IN
        elif lands:
            REAL_DUP2(writer, OUT)
            REAL_CLOSE(writer)
            writer = OUT
        pipes.append((reader, writer))
        return pipes[-1]

    def dup2(source: int, target: int, inheritable: bool = True) -> int:
        if dup2_fails == (step_now(), target):
            raise OSError(errno.EBUSY, "invented dup2 failure")
        return REAL_DUP2(source, target, inheritable=inheritable)

    def close(descriptor: int) -> None:
        try:
            os.fstat(descriptor)
        except OSError:
            watched.stray.append(descriptor)
        fails = (
            close_fails is not None
            and "close" not in fired
            and len(pipes) > close_fails[0]
            and descriptor == pipes[close_fails[0]][close_fails[1]]
        )
        REAL_CLOSE(descriptor)
        if fails:
            fired.add("close")
            raise OSError(errno.EIO, "invented close failure")

    def read(descriptor: int, count: int) -> bytes:
        step = step_now()
        if foreign is not None and foreign[0] == step and "foreign" not in fired:
            fired.add("foreign")
            try:
                os.fstat(foreign[1])
            except OSError:
                watched.free_at_read.append(True)
                REAL_DUP2(foreign[2], foreign[1])
            else:
                watched.free_at_read.append(False)
        if read_fails == step:
            raise OSError(errno.EIO, "invented read failure")
        return REAL_READ(descriptor, count)

    def sandbox(
        _operation: str,
        _layout: launch.Layout,
        command: tuple[str, ...],
        **_kwargs: object,
    ) -> launch.SandboxResult:
        step = 1 if command == ("one",) else 2
        watched.steps.append(step)
        if sandbox_fails == step:
            raise launch.SandboxError("invented sandbox failure")
        if bad_answer == step:
            answer = b"invented"
        elif step == 2:
            chunks = []
            while piece := REAL_READ(IN, 65):
                chunks.append(piece)
            watched.handed.append(b"".join(chunks))
            answer = b"passed"
        elif first_code:
            answer = b'{"code": "digest"}'
        else:
            members = list(tables.WORLD_FIRST_TABLE)
            answer = json.dumps(
                {"digest": DIGEST.decode(), "members": members}
            ).encode()
        REAL_WRITE(OUT, answer)
        return launch.SandboxResult(0, "", "")

    with tempfile.TemporaryDirectory(prefix="invented-ends-") as temporary:
        folder = Path(temporary)
        for name in (tables.WORLD_DECLARATION_NAME, "companies.csv", "workforce.csv"):
            (folder / name).write_bytes(b"invented")
        layout = launch.Layout(folder, folder, folder, folder)
        # Nothing left by an earlier case is collected while this one counts.
        gc.collect()
        watched.before = open_numbers()
        try:
            # Admission is tested separately; these cases watch the ends alone.
            with (
                patch.object(world_inputs, "admit", return_value=folder),
                patch.object(launch, "run_in_sandbox", sandbox),
                patch.object(os, "pipe", pipe),
                patch.object(os, "dup2", dup2),
                patch.object(os, "close", close),
                patch.object(os, "read", read),
            ):
                try:
                    watched.result = world_inputs.run_world_steps(
                        "build-world", {}, layout, ("one",), ("two",), 1.0
                    )
                except Exception as error:
                    # The case judges the error; nothing of it is hidden here.
                    watched.error = error
            watched.after = open_numbers()
            if foreign is not None and foreign[1] in watched.after:
                os.lseek(foreign[2], 7, os.SEEK_SET)
                watched.same_file = (
                    os.path.sameopenfile(foreign[1], foreign[2])
                    and os.lseek(foreign[1], 0, os.SEEK_CUR) == 7
                )
        finally:
            # A case leaves nothing behind, also when the code under test did.
            for number in open_numbers():
                if number not in watched.before:
                    REAL_CLOSE(number)
    return watched


class WorldFrames(unittest.TestCase):
    def assert_closed(self, descriptor: int) -> None:
        with self.assertRaises(OSError) as caught:
            os.fstat(descriptor)
        self.assertEqual(caught.exception.errno, errno.EBADF)

    def read_digest(self, pieces: list[bytes]) -> str:
        reader, writer = os.pipe()
        stopped = threading.Event()

        def send() -> None:
            try:
                for index, piece in enumerate(pieces):
                    if index and stopped.wait(0.01):
                        break
                    REAL_WRITE(writer, piece)
            except BrokenPipeError:
                pass
            finally:
                os.close(writer)

        thread = threading.Thread(target=send)
        thread.start()
        try:
            with patch.object(channel, "WORLD_CHANNEL_IN", reader):
                return channel.handed_digest()
        finally:
            stopped.set()
            thread.join()
            # Keep a failed close assertion from leaking the owned descriptor.
            try:
                self.assert_closed(reader)
            finally:
                try:
                    os.close(reader)
                except OSError:
                    pass

    def test_t1_one_part(self) -> None:
        self.assertEqual(self.read_digest([DIGEST]), DIGEST.decode("ascii"))

    def test_t1_two_parts(self) -> None:
        self.assert_fragmented_digest([DIGEST[:32], DIGEST[32:]])

    def test_t1_sixty_four_parts(self) -> None:
        self.assert_fragmented_digest([DIGEST[i : i + 1] for i in range(64)])

    def assert_fragmented_digest(self, pieces: list[bytes]) -> None:
        try:
            actual = self.read_digest(pieces)
        except ValueError as error:
            self.fail(f"valid fragmented digest refused: {error}")
        self.assertEqual(actual, DIGEST.decode("ascii"))

    def test_t2_invalid_digest(self) -> None:
        cases = (
            DIGEST[:-1],
            DIGEST + b"0",
            b"A" + DIGEST[1:],
            b"g" + DIGEST[1:],
            b"\xff" + DIGEST[1:],
            b"",
        )
        for payload in cases:
            with (
                self.subTest(payload=payload),
                self.assertRaisesRegex(ValueError, "^digest$"),
            ):
                self.read_digest([payload])

    def test_t2_later_byte(self) -> None:
        with self.assertRaisesRegex(ValueError, "^digest$"):
            self.read_digest([DIGEST, b"0"])

    def test_t2_read_error_closes_and_sanitizes(self) -> None:
        reader, writer = os.pipe()
        try:
            with (
                patch.object(channel, "WORLD_CHANNEL_IN", reader),
                patch.object(
                    os,
                    "read",
                    side_effect=[DIGEST, OSError("invented-private-message")],
                ),
            ):
                with self.assertRaisesRegex(ValueError, "^digest$") as caught:
                    channel.handed_digest()
            self.assertIsNone(caught.exception.__cause__)
            self.assertIsNone(caught.exception.__context__)
            self.assert_closed(reader)
        finally:
            os.close(writer)
            try:
                os.close(reader)
            except OSError:
                pass

    def test_t2_close_error_sanitized(self) -> None:
        reader, writer = os.pipe()
        real_close = os.close

        def failed_close(descriptor: int) -> None:
            real_close(descriptor)
            raise OSError("invented-private-message")

        try:
            REAL_WRITE(writer, DIGEST)
            real_close(writer)
            with (
                patch.object(channel, "WORLD_CHANNEL_IN", reader),
                patch.object(os, "close", failed_close),
            ):
                with self.assertRaisesRegex(ValueError, "^digest$") as caught:
                    try:
                        channel.handed_digest()
                    except OSError as error:
                        self.fail(f"close error escaped digest refusal: {error}")
            self.assertIsNone(caught.exception.__cause__)
            self.assertIsNone(caught.exception.__context__)
            self.assert_closed(reader)
        finally:
            try:
                real_close(reader)
            except OSError:
                pass

    def test_t2_read_budget(self) -> None:
        reader, writer = os.pipe()
        requests: list[int] = []
        pieces = iter([DIGEST[:32], DIGEST[32:], b"0"])

        def read_part(_descriptor: int, count: int) -> bytes:
            requests.append(count)
            return next(pieces)

        try:
            with (
                patch.object(channel, "WORLD_CHANNEL_IN", reader),
                patch.object(os, "read", read_part),
            ):
                with self.assertRaisesRegex(ValueError, "^digest$"):
                    channel.handed_digest()
            self.assertEqual(requests, [65, 33, 1])
            self.assert_closed(reader)
        finally:
            os.close(writer)
            try:
                os.close(reader)
            except OSError:
                pass

    def test_t4_refusal_has_no_message_or_exception_chain(self) -> None:
        for payload in (b"\xff" + DIGEST[1:], b"invented-private-message"):
            with self.subTest(payload=payload):
                with self.assertRaisesRegex(ValueError, "^digest$") as caught:
                    self.read_digest([payload])
                self.assertEqual(caught.exception.args, ("digest",))
                self.assertIsNone(caught.exception.__cause__)
                self.assertIsNone(caught.exception.__context__)

    @settings(database=None, derandomize=True)
    @given(
        st.one_of(
            st.binary(max_size=130),
            st.text(alphabet="0123456789abcdef", min_size=64, max_size=64).map(
                str.encode
            ),
        )
    )
    def test_generated_digest_admission(self, payload: bytes) -> None:
        valid = len(payload) == 64 and all(
            byte in b"0123456789abcdef" for byte in payload
        )
        if valid:
            self.assertEqual(self.read_digest([payload]), payload.decode("ascii"))
        else:
            with self.assertRaisesRegex(ValueError, "^digest$"):
                self.read_digest([payload])

    def test_t3_answer_short_writes(self) -> None:
        reader, writer = os.pipe()

        def short_write(descriptor: int, payload: bytes) -> int:
            return REAL_WRITE(descriptor, payload[:1])

        try:
            with (
                patch.object(channel, "WORLD_CHANNEL_OUT", writer),
                patch.object(os, "write", short_write),
            ):
                channel.answer(b"passed")
            self.assert_closed(writer)
            self.assertEqual(REAL_READ(reader, 64), b"passed")
            self.assertEqual(REAL_READ(reader, 1), b"")
        finally:
            os.close(reader)
            try:
                os.close(writer)
            except OSError:
                pass

    def test_t3_answer_zero_write(self) -> None:
        self.answer_failure(zero=True)

    def test_t3_answer_write_error(self) -> None:
        self.answer_failure(zero=False)

    def answer_failure(self, *, zero: bool) -> None:
        reader, writer = os.pipe()
        try:
            with (
                patch.object(channel, "WORLD_CHANNEL_OUT", writer),
                patch.object(os, "write", return_value=0)
                if zero
                else patch.object(os, "write", side_effect=OSError("write failed")),
            ):
                with self.assertRaisesRegex(OSError, "write"):
                    channel.answer(b"passed")
            self.assert_closed(writer)
        finally:
            os.close(reader)
            try:
                os.close(writer)
            except OSError:
                pass

    def launcher_write(self, *, zero: bool) -> None:
        written: list[int] = []
        observed: list[bytes] = []
        opened: list[int] = []
        calls: list[tuple[str, ...]] = []

        def short_write(descriptor: int, payload: bytes) -> int:
            written.append(descriptor)
            return 0 if zero else REAL_WRITE(descriptor, payload[:1])

        def fake_step(
            _operation: str,
            _layout: launch.Layout,
            command: tuple[str, ...],
            **_kwargs: object,
        ) -> launch.SandboxResult:
            calls.append(command)
            if command == ("one",):
                answer = json.dumps(
                    {
                        "digest": DIGEST.decode(),
                        "members": list(tables.WORLD_FIRST_TABLE),
                    }
                ).encode()
            else:
                chunks = []
                while piece := REAL_READ(tables.WORLD_CHANNEL_IN, 65):
                    chunks.append(piece)
                observed.append(b"".join(chunks))
                answer = b"passed"
            REAL_WRITE(tables.WORLD_CHANNEL_OUT, answer)
            return launch.SandboxResult(0, "", "")

        real_pipe = os.pipe

        def owned_pipe() -> tuple[int, int]:
            pair = real_pipe()
            opened.extend(pair)
            return pair

        with tempfile.TemporaryDirectory(prefix="invented-frames-") as temporary:
            folder = Path(temporary)
            for name in (
                tables.WORLD_DECLARATION_NAME,
                "companies.csv",
                "workforce.csv",
            ):
                (folder / name).write_bytes(b"invented")
            layout = launch.Layout(folder, folder, folder, folder)
            try:
                # Admission is tested separately; this case isolates channel I/O.
                with (
                    patch.object(world_inputs, "admit", return_value=folder),
                    patch.object(launch, "run_in_sandbox", fake_step),
                    patch.object(os, "write", short_write),
                    patch.object(os, "pipe", owned_pipe),
                ):
                    if zero:
                        with self.assertRaisesRegex(OSError, "write"):
                            world_inputs.run_world_steps(
                                "build-world", {}, layout, ("one",), ("two",), 1.0
                            )
                    else:
                        result = world_inputs.run_world_steps(
                            "build-world", {}, layout, ("one",), ("two",), 1.0
                        )
                        self.assertEqual(
                            result, world_inputs.WorldStepsResult("passed", False)
                        )
                        self.assertEqual(calls, [("one",), ("two",)])
                        self.assertEqual(observed, [DIGEST])
                self.assertTrue(written)
                self.assert_closed(written[0])
                for descriptor in opened:
                    self.assert_closed(descriptor)
            finally:
                for descriptor in opened:
                    try:
                        os.close(descriptor)
                    except OSError:
                        pass

    @in_fresh_process
    def test_t3_launcher_short_writes(self) -> None:
        self.launcher_write(zero=False)

    @in_fresh_process
    def test_t3_launcher_zero_write(self) -> None:
        self.launcher_write(zero=True)

    def test_t5_answer_limit_in_parts(self) -> None:
        for size in (world_inputs.ANSWER_LIMIT, world_inputs.ANSWER_LIMIT + 1):
            with self.subTest(size=size):
                reader, writer = os.pipe()
                try:
                    REAL_WRITE(writer, b"x" * size)
                    os.close(writer)

                    def read_part(descriptor: int, count: int) -> bytes:
                        return REAL_READ(descriptor, min(count, 17))

                    with patch.object(os, "read", read_part):
                        if size == world_inputs.ANSWER_LIMIT:
                            self.assertEqual(
                                world_inputs._read_channel(reader), b"x" * size
                            )
                        else:
                            with self.assertRaisesRegex(
                                world_inputs.WorldAnswerError,
                                f"^{world_inputs.ANSWER_REFUSED}$",
                            ):
                                world_inputs._read_channel(reader)
                finally:
                    os.close(reader)


class WorldEnds(unittest.TestCase):
    """Each end of the private pipes has one owner and is closed once."""

    def assert_all_closed(self, run: Watched, kept: tuple[int, ...] = ()) -> None:
        expected = sorted([*run.before, *kept])
        self.assertEqual(
            len(run.after),
            len(expected),
            f"open before {run.before} with {kept}, open after {run.after}",
        )
        self.assertEqual(run.after, expected)
        for number in (OUT, IN):
            if number not in kept:
                self.assertNotIn(number, run.after)
        self.assertEqual(run.stray, [], "a number was closed while it was not open")

    def assert_first_error(
        self, run: Watched, kind: type[Exception], text: str
    ) -> None:
        self.assertIsInstance(run.error, kind)
        self.assertIn(text, str(run.error))

    @in_fresh_process
    def test_ends_t1_first_binding_fails(self) -> None:
        run = watched_run(dup2_fails=(1, OUT))
        self.assert_first_error(run, OSError, "invented dup2 failure")
        self.assertEqual(run.steps, [])
        self.assert_all_closed(run)

    @in_fresh_process
    def test_ends_t2_each_failure_closes_all(self) -> None:
        refused = world_inputs.ANSWER_REFUSED
        answer = world_inputs.WorldAnswerError
        sandbox = launch.SandboxError
        cases: tuple[tuple[str, partial[Watched], type[Exception], str, list[int]], ...]
        cases = (
            (
                "binding in, step two",
                partial(watched_run, dup2_fails=(2, IN)),
                OSError,
                "invented dup2 failure",
                [1],
            ),
            (
                "binding out, step two",
                partial(watched_run, dup2_fails=(2, OUT)),
                OSError,
                "invented dup2 failure",
                [1],
            ),
            (
                "second pipe",
                partial(watched_run, pipe_fails=3),
                OSError,
                "invented pipe failure",
                [1],
            ),
            (
                "sandbox, step one",
                partial(watched_run, sandbox_fails=1),
                sandbox,
                world_inputs.STEP_SANDBOX_FAILED,
                [1],
            ),
            (
                "sandbox, step two",
                partial(watched_run, sandbox_fails=2),
                sandbox,
                world_inputs.STEP_SANDBOX_FAILED,
                [1, 2],
            ),
            (
                "sandbox, step one, and the closing of the reading end reports",
                partial(watched_run, sandbox_fails=1, close_fails=(0, 0)),
                sandbox,
                world_inputs.STEP_SANDBOX_FAILED,
                [1],
            ),
            (
                "sandbox, step two, and the closing of the reading end reports",
                partial(watched_run, sandbox_fails=2, close_fails=(2, 0)),
                sandbox,
                world_inputs.STEP_SANDBOX_FAILED,
                [1, 2],
            ),
            (
                "sandbox, step one, the end on its own number",
                partial(watched_run, sandbox_fails=1, lands=True),
                sandbox,
                world_inputs.STEP_SANDBOX_FAILED,
                [1],
            ),
            (
                "sandbox, step two, the ends on their own numbers",
                partial(watched_run, sandbox_fails=2, lands=True),
                sandbox,
                world_inputs.STEP_SANDBOX_FAILED,
                [1, 2],
            ),
            (
                "reading, step one",
                partial(watched_run, read_fails=1),
                OSError,
                "invented read failure",
                [1],
            ),
            (
                "reading, step two",
                partial(watched_run, read_fails=2),
                OSError,
                "invented read failure",
                [1, 2],
            ),
            (
                "parsing, step one",
                partial(watched_run, bad_answer=1),
                answer,
                refused,
                [1],
            ),
            (
                "parsing, step two",
                partial(watched_run, bad_answer=2),
                answer,
                refused,
                [1, 2],
            ),
        )
        for name, start, kind, text, steps in cases:
            with self.subTest(case=name):
                run = start()
                self.assert_first_error(run, kind, text)
                self.assertEqual(run.steps, steps)
                self.assert_all_closed(run)

    @in_fresh_process
    def test_ends_t3_foreign_file_keeps_the_freed_number(self) -> None:
        for step, number in ((1, OUT), (1, IN), (2, OUT), (2, IN)):
            with (
                self.subTest(step=step, number=number),
                tempfile.TemporaryFile() as foreign,
            ):
                run = watched_run(
                    first_code=step == 1, foreign=(step, number, foreign.fileno())
                )
                self.assertIsNone(run.error)
                self.assertEqual(
                    run.free_at_read, [True], "the number was not free at the reading"
                )
                self.assertIn(
                    number, run.after, "the foreign file on the fixed number was closed"
                )
                self.assertTrue(run.same_file, "the fixed number holds another file")
                self.assert_all_closed(run, kept=(number,))

    @in_fresh_process
    def test_ends_t4_source_close_error_closes_once(self) -> None:
        cases: tuple[tuple[str, tuple[int, int], list[int]], ...] = (
            ("out, step one", (0, 1), []),
            ("in, step two", (1, 0), [1]),
            ("out, step two", (2, 1), [1]),
            ("digest end, step two", (1, 1), [1]),
        )
        for name, end, steps in cases:
            with self.subTest(case=name):
                run = watched_run(close_fails=end)
                self.assert_first_error(run, OSError, "invented close failure")
                self.assertEqual(run.steps, steps)
                self.assert_all_closed(run)

    @in_fresh_process
    def test_ends_t5_good_way_closes_each_once(self) -> None:
        run = watched_run()
        self.assertIsNone(run.error)
        self.assertEqual(run.result, world_inputs.WorldStepsResult("passed", False))
        self.assertEqual(run.steps, [1, 2])
        self.assertEqual(run.handed, [DIGEST])
        self.assert_all_closed(run)
        short = watched_run(first_code=True)
        self.assertIsNone(short.error)
        self.assertEqual(short.result, world_inputs.WorldStepsResult("digest", False))
        self.assertEqual(short.steps, [1])
        self.assert_all_closed(short)
        landed = watched_run(lands=True)
        self.assertIsNone(landed.error)
        self.assertEqual(landed.result, world_inputs.WorldStepsResult("passed", False))
        self.assertEqual(landed.steps, [1, 2])
        self.assertEqual(landed.handed, [DIGEST])
        self.assert_all_closed(landed)

    @in_fresh_process
    @settings(
        database=None, derandomize=True, deadline=None, report_multiple_bugs=False
    )
    @given(
        st.sampled_from(
            (
                partial(watched_run),
                partial(watched_run, first_code=True),
                partial(watched_run, dup2_fails=(1, OUT)),
                partial(watched_run, dup2_fails=(2, IN)),
                partial(watched_run, dup2_fails=(2, OUT)),
                partial(watched_run, pipe_fails=1),
                partial(watched_run, pipe_fails=2),
                partial(watched_run, pipe_fails=3),
                partial(watched_run, sandbox_fails=1),
                partial(watched_run, sandbox_fails=2),
                partial(watched_run, read_fails=1),
                partial(watched_run, read_fails=2),
                partial(watched_run, bad_answer=1),
                partial(watched_run, bad_answer=2),
            )
        ),
        st.one_of(st.none(), st.tuples(st.integers(0, 2), st.integers(0, 1))),
        st.booleans(),
    )
    def test_ends_generated_faults_close_all(
        self,
        start: partial[Watched],
        close_end: tuple[int, int] | None,
        lands: bool,
    ) -> None:
        run = start(close_fails=close_end, lands=lands)
        self.assertTrue(run.error is None or run.result is None)
        self.assert_all_closed(run)


class FreshProcess(unittest.TestCase):
    """The tests with the fixed numbers neither lean on a neighbour nor hide one."""

    NAMES = (
        "WorldFrames.test_t3_launcher_short_writes",
        "WorldFrames.test_t3_launcher_zero_write",
        "WorldEnds.test_ends_t1_first_binding_fails",
        "WorldEnds.test_ends_t2_each_failure_closes_all",
        "WorldEnds.test_ends_t3_foreign_file_keeps_the_freed_number",
        "WorldEnds.test_ends_t4_source_close_error_closes_once",
        "WorldEnds.test_ends_t5_good_way_closes_each_once",
        "WorldEnds.test_ends_generated_faults_close_all",
    )

    def setUp(self) -> None:
        """A neighbour that holds both fixed numbers, unless one does already."""
        neighbour = self.enterContext(tempfile.TemporaryFile())
        for number in (OUT, IN):
            try:
                os.fstat(number)
            except OSError:
                os.dup2(neighbour.fileno(), number)
                self.addCleanup(os.close, number)

    def test_a_neighbour_with_the_fixed_numbers_does_not_matter(self) -> None:
        """Each of the eight runs here, through its own way into a fresh process."""
        result = unittest.TestResult()
        unittest.defaultTestLoader.loadTestsFromNames(
            self.NAMES, sys.modules[__name__]
        ).run(result)
        problems = [text for _test, text in (*result.failures, *result.errors)]
        self.assertEqual(problems, [])
        self.assertEqual(result.testsRun, len(self.NAMES))
        self.assertEqual((result.skipped, result.expectedFailures), ([], []))
        self.assertEqual(result.unexpectedSuccesses, [])

    def test_a_held_number_is_still_refused(self) -> None:
        for number in (OUT, IN):
            with self.subTest(number=number):
                code, text = run_fresh(self.NAMES[0], held=(number,))
                self.assertNotEqual(code, 0)
                self.assertIn("a fixed number is in use", text)


F3_WORKER = r"""
import json, os, sys, tempfile
from pathlib import Path
from unittest.mock import patch
count = int(sys.argv[1])
root = sys.argv[2]
sys.path[:0] = [root + "/scripts", root]
import world_inputs as w
import sandbox_launch as launch
import sandbox_profiles as tables
held = []
while True:
    fd = os.open(os.devnull, os.O_RDONLY)
    if fd >= count:
        os.close(fd)
        break
    held.append(fd)
before = []
ident = {}
for name in os.listdir("/proc/self/fd"):
    try:
        number = int(name)
        status = os.fstat(number)
    except (OSError, ValueError):
        continue
    before.append(number)
    ident[number] = (status.st_dev, status.st_ino)
before.sort()
digest = "a" * 64
members_seen = []

def step(op, layout, command, **kwargs):
    members = kwargs.get("world_members") or {}
    for role, descriptor in members.items():
        status = os.fstat(descriptor)
        members_seen.append((role, status.st_dev, status.st_ino, descriptor))
        if descriptor in (tables.WORLD_CHANNEL_OUT, tables.WORLD_CHANNEL_IN):
            raise SystemExit("member landed on a fixed number")
    if command == ("one",) or (isinstance(command, (list, tuple)) and command[-1:] == ("one",)):
        payload = json.dumps({"digest": digest, "members": list(tables.WORLD_FIRST_TABLE)}).encode()
    else:
        payload = b"passed"
    os.write(tables.WORLD_CHANNEL_OUT, payload)
    return launch.SandboxResult(0, "", "")

with tempfile.TemporaryDirectory(prefix="invented-f3-") as tmp:
    folder = Path(tmp)
    for name in (tables.WORLD_DECLARATION_NAME, "companies.csv", "workforce.csv"):
        (folder / name).write_bytes(b"invented")
    expected = {}
    for name in (tables.WORLD_DECLARATION_NAME, "companies.csv", "workforce.csv"):
        status = os.stat(folder / name)
        expected[name] = (status.st_dev, status.st_ino)
    layout = launch.Layout(folder, folder, folder, folder)
    error = None
    result = None
    try:
        with patch.object(w, "admit", return_value=folder), patch.object(launch, "run_in_sandbox", step):
            result = w.run_world_steps("build-world", {}, layout, ("one",), ("two",), 1.0)
    except Exception as caught:
        error = caught
    after = []
    after_ident = {}
    for name in os.listdir("/proc/self/fd"):
        try:
            number = int(name)
            status = os.fstat(number)
        except (OSError, ValueError):
            continue
        after.append(number)
        after_ident[number] = (status.st_dev, status.st_ino)
    after = [n for n in after if n in ident or n in held]
    # Recompute full after set
    after = []
    for name in os.listdir("/proc/self/fd"):
        try:
            os.fstat(int(name))
        except (OSError, ValueError):
            continue
        after.append(int(name))
    after.sort()
    for number in held:
        try:
            status = os.fstat(number)
        except OSError:
            print("FOREIGN_CLOSED", number)
            raise SystemExit(2)
        if (status.st_dev, status.st_ino) != ident[number]:
            print("FOREIGN_CHANGED", number)
            raise SystemExit(3)
    if after != before:
        print("OPEN_CHANGED", before, after)
        raise SystemExit(4)
    if error is not None:
        text = str(error)
        if text != "world channel descriptors are in use":
            print("BAD_ERROR", type(error).__name__, text)
            raise SystemExit(5)
        print("REFUSED")
        raise SystemExit(0)
    if result is None or result.code != "passed":
        print("BAD_RESULT", result)
        raise SystemExit(6)
    for role, device, inode, descriptor in members_seen:
        name = {
            "declaration": tables.WORLD_DECLARATION_NAME,
            "companies": "companies.csv",
            "workforce": "workforce.csv",
        }[role]
        if (device, inode) != expected[name]:
            print("IDENTITY", role, descriptor)
            raise SystemExit(7)
    print("PASSED")
"""


class WorldDoorDescriptors(unittest.TestCase):
    """F3: dense descriptor allocation never overwrites a member or a foreign fd."""

    def test_f3_every_taken_count_from_50_to_66(self) -> None:
        root = str(Path(__file__).resolve().parents[2])
        for count in range(50, 67):
            with self.subTest(count=count):
                done = subprocess.run(
                    [sys.executable, "-c", F3_WORKER, str(count), root],
                    cwd=root,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    timeout=60,
                    check=False,
                )
                self.assertEqual(done.returncode, 0, done.stdout)
                expected = "REFUSED" if count >= 65 else "PASSED"
                self.assertTrue(
                    done.stdout.strip().endswith(expected),
                    done.stdout,
                )

    def _foreign_stays(self, failing: int, close_fails: bool) -> None:
        """A foreign file takes the number at once; it must outlive the refusal."""
        foreign = os.open(os.devnull, os.O_RDONLY)
        ends = os.pipe()
        for end, number in zip(ends, (OUT, IN), strict=True):
            os.dup2(end, number)
            os.close(end)
        target = (OUT, IN)[failing]
        real_move, real_close = fcntl.fcntl, os.close
        taken: list[int] = []

        def move(number: int, command: int, floor: int) -> int:
            if number == target and not close_fails:
                raise OSError(errno.EMFILE, "invented")
            return real_move(number, command, floor)

        def close(number: int) -> None:
            real_close(number)
            if number == target and not taken:
                taken.append(os.dup2(foreign, number))
                if close_fails:
                    raise OSError(errno.EIO, "invented")

        before = os.fstat(foreign)
        try:
            with (
                patch.object(os, "pipe", return_value=(OUT, IN)),
                patch.object(fcntl, "fcntl", move),
                patch.object(os, "close", close),
                self.assertRaises(OSError) as caught,
            ):
                world_inputs._held_pipe()
            expected = errno.EIO if close_fails else errno.EMFILE
            self.assertEqual(caught.exception.errno, expected)
            self.assertEqual(taken, [target])
            self.assertIn(target, open_numbers(), "the foreign file was closed")
            after = os.fstat(target)
            self.assertEqual(
                (after.st_dev, after.st_ino), (before.st_dev, before.st_ino)
            )
            os.close(target)
            os.close(foreign)
            self.assertEqual([n for n in open_numbers() if n >= min(OUT, IN)], [])
        finally:
            for number in (OUT, IN):
                world_inputs._close_quietly(number)

    @in_fresh_process
    def test_a_first_end_that_cannot_move_is_closed_once(self) -> None:
        self._foreign_stays(0, close_fails=False)

    @in_fresh_process
    def test_a_second_end_that_cannot_move_is_closed_once(self) -> None:
        self._foreign_stays(1, close_fails=False)

    @in_fresh_process
    def test_a_number_whose_close_fails_is_not_closed_again(self) -> None:
        self._foreign_stays(0, close_fails=True)
        self._foreign_stays(1, close_fails=True)

    def test_a_shut_empty_folder_is_empty(self) -> None:
        with tempfile.TemporaryDirectory(prefix="invented-shut-") as raw:
            held = os.open(raw, os.O_RDONLY | os.O_DIRECTORY)
            try:
                os.fchmod(held, 0)
                self.assertTrue(world_inputs._folder_empty(held))
            finally:
                os.close(held)

    def test_a_folder_that_cannot_be_looked_at_is_not_empty(self) -> None:
        held = os.open(os.devnull, os.O_RDONLY)
        os.close(held)
        self.assertFalse(world_inputs._folder_empty(held))

    @in_fresh_process
    def test_n9_a_foreign_descriptor_on_the_fixed_number_is_left_open(self) -> None:
        with tempfile.TemporaryDirectory(prefix="invented-n9-") as raw:
            folder = Path(raw)
            for name in (
                tables.WORLD_DECLARATION_NAME,
                "companies.csv",
                "workforce.csv",
            ):
                (folder / name).write_bytes(b"invented")
            foreign = os.open(os.devnull, os.O_RDONLY)
            held_before = os.fstat(foreign)
            real_busy = world_inputs._channel_busy

            def busy_then_foreign() -> bool:
                taken = real_busy()
                if not taken:
                    os.dup2(foreign, OUT)
                return taken

            def step(
                _operation: str,
                _layout: launch.Layout,
                command: tuple[str, ...],
                **_kwargs: object,
            ) -> launch.SandboxResult:
                raise AssertionError("the step must not start")

            try:
                with (
                    patch.object(world_inputs, "admit", return_value=folder),
                    patch.object(world_inputs, "_channel_busy", busy_then_foreign),
                    patch.object(launch, "run_in_sandbox", step),
                    self.assertRaises(launch.SandboxError) as caught,
                ):
                    world_inputs.run_world_steps(
                        "build-world",
                        {},
                        launch.Layout(folder, folder, folder, folder),
                        ("one",),
                        ("two",),
                        1.0,
                    )
                self.assertEqual(str(caught.exception), world_inputs.CHANNEL_BUSY)
                held_after = os.fstat(OUT)
                self.assertEqual(
                    (held_after.st_dev, held_after.st_ino),
                    (held_before.st_dev, held_before.st_ino),
                )
            finally:
                try:
                    os.close(OUT)
                except OSError:
                    pass
                os.close(foreign)


if __name__ == "__main__":
    unittest.main()
