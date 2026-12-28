"""Whole private-channel messages, using invented bytes and owned pipes only."""

from __future__ import annotations

import errno
import json
import os
import sys
import tempfile
import threading
import unittest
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

    def test_t3_launcher_short_writes(self) -> None:
        self.launcher_write(zero=False)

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


if __name__ == "__main__":
    unittest.main()
