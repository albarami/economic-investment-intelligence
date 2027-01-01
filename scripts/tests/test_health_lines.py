"""The installed service keeps only the closed fields of health warnings."""

from __future__ import annotations

import errno
import fcntl
import io
import json
import logging
import os
import select
import stat
import sys
import sysconfig
from collections.abc import Callable
from contextlib import redirect_stderr, redirect_stdout
from datetime import UTC, datetime
from functools import partial
from itertools import product
from pathlib import Path
from unittest.mock import Mock, patch

import test_s3_t28_startup as startup
from s3_t28_support import APPLICATION, IDENTITY, ROOT, WorkspaceCase

from eii_product.api import health
from operations import config, process
from operations.common import Refusal, encoded

FORMAT = "%s %s %s %d %d"
FOREIGN = "https://invented.invalid/foreign"
LOGGER = logging.getLogger(health.__name__)
WHEN = datetime(2026, 1, 2, 3, 4, 5, 125000, tzinfo=UTC)
REFUSED = ("health_probe_refused", "database", "operation_os_error", 250, 0)
SLOW = ("health_probe_slow", "comparison", "verification_slow", 500, 1250)


def refused() -> health._Observation:
    return health._Observation(2.0, (False, 2.25), ("unverified", REFUSED[2], 2.25))


def expected(
    values: tuple[str, str, str, int, int], dropped: int = 0
) -> dict[str, object]:
    event, step, reason, database, comparison = values
    return dict(
        at=WHEN.isoformat(timespec="milliseconds"),
        event=event,
        step=step,
        reason=reason,
        database_ms=database,
        comparison_ms=comparison,
        release_id=IDENTITY,
        dropped=dropped,
    )


class HealthLines(WorkspaceCase):
    def setUp(self) -> None:
        super().setUp()
        self.state = self.root / "state"
        self.state.mkdir()
        self.active = self.state / "health.jsonl"
        self.previous = self.state / "health.1.jsonl"

    def service(self, visit: Callable[[], None]) -> None:
        case = startup.Startup()
        case.root = self.root
        # Give the existing staging double a real, isolated state directory.
        with (
            patch.object(startup, "Mock", partial(Mock, state=self.state)),
            patch.object(logging, "time") as clock,
        ):
            clock.time_ns.return_value = int(WHEN.timestamp() * 1000) * 1_000_000
            case.run_service(lambda *_: visit(), [])

    def lines(self) -> list[dict[str, object]]:
        self.assertTrue(self.active.is_file(), "missing health.jsonl")
        raw = self.active.read_bytes()
        self.assertTrue(raw.endswith(b"\n"))
        return [json.loads(line) for line in raw.splitlines()]

    def test_t1_observations(self) -> None:
        def visit() -> None:
            self.assertEqual(refused().read(), ((False, 2.25), "unverified"))
            slow = health._Observation(1.0, (True, 1.5), ("identical", None, 2.75))
            self.assertEqual(slow.read(), ((True, 1.5), "identical"))

        original = os.open
        opened: list[tuple[int, int]] = []

        def check_open(
            path: Path, flags: int, mode: int = 0o777, *, dir_fd: int | None = None
        ) -> int:
            fd = original(path, flags, mode, dir_fd=dir_fd)
            if Path(path).name == self.active.name:
                opened.append((stat.S_IMODE(os.fstat(fd).st_mode), flags))
            return fd

        mask = os.umask(0)
        try:
            with patch.object(os, "open", check_open):
                self.service(visit)
        finally:
            os.umask(mask)
        self.assertEqual(self.lines(), [expected(REFUSED), expected(SLOW)])
        self.assertEqual(stat.S_IMODE(self.active.stat().st_mode), 0o600)
        self.assertEqual([mode for mode, _ in opened], [0o600, 0o600])
        for _, flags in opened:
            self.assertTrue(flags & os.O_NOFOLLOW)
            self.assertTrue(flags & os.O_NONBLOCK)
        self.active.unlink()
        mask = os.umask(0o777)
        try:
            self.service(visit)
        finally:
            os.umask(mask)
        self.assertEqual(stat.S_IMODE(self.active.stat().st_mode), 0o600)
        self.assertEqual(self.lines(), [expected(REFUSED), expected(SLOW)])

    def test_t2_only_closed_arguments(self) -> None:
        def visit() -> None:
            count = 0

            def reject(**changes: object) -> None:
                nonlocal count
                record = LOGGER.makeRecord(
                    LOGGER.name, logging.WARNING, "", 0, FORMAT, REFUSED, None
                )
                vars(record).update(changes)
                try:
                    LOGGER.handle(record)
                except Exception as error:
                    self.fail(f"record refusal escaped: {type(error).__name__}")
                self.assertEqual(list(self.state.iterdir()), [], repr(changes))
                count += 1

            class ForeignString(str):
                pass

            reject(msg=FOREIGN)
            reject(msg=ForeignString(FORMAT))
            reject(name=LOGGER.name + ".other")
            reject(levelno=logging.ERROR)
            reject(exc_info=(ValueError, ValueError(FOREIGN), None))
            reject(exc_text=FOREIGN)
            reject(stack_info=FOREIGN)
            reject(created=None)
            reject(created=float("inf"))
            reject(args=(*REFUSED, FOREIGN))
            reject(args=REFUSED[:-1])
            reject(args=list(REFUSED))
            for index, value in (
                (0, FOREIGN),
                (0, ForeignString(REFUSED[0])),
                (1, ForeignString(REFUSED[1])),
                (1, FOREIGN),
                (2, "verification_timeout " + FOREIGN),
                (2, ""),
                (2, "invented_code"),
            ):
                reject(args=(*REFUSED[:index], value, *REFUSED[index + 1 :]))
            for index, ms in product((3, 4), ("25", -1, 0.5, False, None)):
                reject(args=(*REFUSED[:index], ms, *REFUSED[index + 1 :]))
            for fields, index in product((REFUSED, SLOW), range(3)):
                word = str(fields[index]) + "x"
                reject(args=(*fields[:index], word, *fields[index + 1 :]))
            # Neither the extra attributes nor an exception's text is a fact.
            LOGGER.warning(FORMAT, *REFUSED, extra={"error_code": FOREIGN})
            refused().read()
            self.assertEqual(
                self.lines(), [expected(REFUSED, count), expected(REFUSED)]
            )
            for path in self.state.iterdir():
                self.assertNotIn(FOREIGN.encode(), path.read_bytes())

        with (
            patch.object(LOGGER, "propagate", False),
            patch.object(logging, "lastResort", logging.NullHandler()),
        ):
            self.service(visit)

    def test_t3_rotation_by_encoded_bytes(self) -> None:
        limit = 1024 * 1024
        line = encoded(expected(REFUSED)) + b"\n"

        def visit() -> None:
            prefix = b" " * (limit - len(line) - 1) + b"\n"
            self.active.write_bytes(prefix)
            refused().read()
            self.assertEqual(self.active.stat().st_size, limit)
            self.assertFalse(self.previous.exists())
            self.assertEqual(self.active.read_bytes(), prefix + line)
            for mark in (b"a", b"b"):
                old = mark + prefix
                self.active.write_bytes(old)
                refused().read()
                self.assertEqual(self.active.stat().st_size, len(line))
                self.assertEqual(self.active.read_bytes(), line)
                self.assertEqual(self.previous.read_bytes(), old)
                self.assertEqual(stat.S_IMODE(self.previous.stat().st_mode), 0o600)
                self.assertEqual(
                    set(self.state.iterdir()), {self.active, self.previous}
                )

        with patch.object(config, "write_target", wraps=config.write_target) as checked:
            self.service(visit)
        paths = [call.args[1] for call in checked.call_args_list]
        self.assertEqual(paths.count(self.active), 5)
        self.assertEqual(paths.count(self.previous), 3)

    def test_t4_file_faults_are_silent(self) -> None:
        target = self.root / "INVENTED-target"
        target.write_bytes(b"unchanged")
        with patch.object(logging, "lastResort", logging.NullHandler()):
            baseline = refused().read()

        def fault() -> None:
            stdout, stderr = io.StringIO(), io.StringIO()
            with redirect_stdout(stdout), redirect_stderr(stderr):
                try:
                    answer = refused().read()
                except Exception as error:
                    self.fail(f"file fault reached observation: {type(error).__name__}")
            self.assertEqual(answer, baseline)
            self.assertEqual((stdout.getvalue(), stderr.getvalue()), ("", ""))
            self.assertEqual(target.read_bytes(), b"unchanged")
            if self.active.is_file() and not self.active.samefile(target):
                self.assertEqual(self.active.stat().st_size, 0)

        def recover() -> None:
            refused().read()
            self.assertEqual(self.lines(), [expected(REFUSED, 1)])
            self.active.unlink()

        def visit() -> None:
            self.state.chmod(0o500)
            try:
                fault()
            finally:
                self.state.chmod(0o700)
            recover()
            for path in (self.active, self.previous):
                path.symlink_to(target)
                fault()
                self.assertTrue(path.is_symlink())
                path.unlink()
                recover()
            for path in (self.active, self.previous):
                path.hardlink_to(target)
                fault()
                self.assertTrue(path.samefile(target))
                path.unlink()
                recover()
            os.mkfifo(self.active)
            reader = os.open(self.active, os.O_RDONLY | os.O_NONBLOCK)
            try:
                fault()
            finally:
                os.close(reader)
            self.active.unlink()
            recover()
            with patch.object(os, "geteuid", return_value=-1):
                fault()
            recover()
            with patch.object(fcntl, "flock", side_effect=BlockingIOError) as lock:
                fault()
            self.assertEqual(lock.call_args.args[1], fcntl.LOCK_EX | fcntl.LOCK_NB)
            recover()
            original = os.open

            def full(path: Path, *args: int, **kwargs: int) -> int:
                if Path(path).name == self.active.name:
                    raise OSError(errno.ENOSPC, FOREIGN)
                return original(path, *args, **kwargs)

            with patch.object(os, "open", full):
                fault()
            recover()
            checked = config.write_target

            def deny_active(env: config.Environment, path: Path) -> Path:
                if path == self.active:
                    raise Refusal("cross_environment_write")
                return checked(env, path)

            with patch.object(config, "write_target", deny_active):
                fault()
            recover()
            write = os.write
            with patch.object(os, "write", lambda fd, data: write(fd, data[:3])):
                fault()
            recover()

        self.service(visit)

    def test_t5_main_scopes_one_handler(self) -> None:
        original = LOGGER.handlers.copy()
        added: list[logging.Logger] = []
        add = logging.Logger.addHandler

        def attach(logger: logging.Logger, handler: logging.Handler) -> None:
            added.append(logger)
            add(logger, handler)

        def visit() -> None:
            self.assertEqual(added, [LOGGER])
            self.assertEqual(len(LOGGER.handlers), len(original) + 1)
            self.assertFalse(LOGGER.propagate)
            refused().read()
            self.assertEqual(self.lines(), [expected(REFUSED)])

        propagation = LOGGER.propagate
        with patch.object(logging.Logger, "addHandler", attach):
            self.service(visit)
        self.assertEqual(LOGGER.handlers, original)
        self.assertEqual(LOGGER.propagate, propagation)

    def test_t6_child_with_closed_streams(self) -> None:
        application = self.root / "INVENTED-application"
        script = application / "scripts/operations/serve.py"
        script.parent.mkdir(parents=True)
        # The process fixture's isolated script needs only our doubles and their
        # installed dependencies. It finishes after one probe without a socket.
        paths = [
            os.path.relpath(path, application)
            for path in (ROOT / "scripts/tests", sysconfig.get_path("purelib"))
        ]
        script.write_text(
            f"import sys\nsys.path[:0] = {paths!r}\n"
            "from test_health_lines import child_probe\nchild_probe()\n"
        )
        nonce = "INVENTED-probe"
        argv = (
            sys.executable,
            "-I",
            "-B",
            "-S",
            "scripts/operations/serve.py",
            "--environment",
            "staging",
            "--port",
            "1",
            "--nonce",
            nonce,
            "--release-id",
            IDENTITY,
            "--application-sha256",
            APPLICATION,
        )
        record = process.launch(
            application,
            process.process_record(self.state, 1),
            argv,
            dict(EII_ENVIRONMENT="staging", EII_STATE_DIR=str(self.state)),
            environment="staging",
            nonce=nonce,
            port=1,
            release_id=IDENTITY,
            application_sha256=APPLICATION,
        )
        pid = record["pid"]
        descriptor = os.pidfd_open(pid)
        try:
            if not select.select([descriptor], [], [], process.READY_SECONDS)[0]:
                process.terminate(record, "staging")
                self.fail("invented child did not finish")
            self.assertEqual(os.waitpid(pid, 0), (pid, 0))
        finally:
            os.close(descriptor)
        self.assertEqual(self.lines(), [expected(REFUSED)])


def child_probe() -> None:
    case = HealthLines()
    for fd in (0, 1, 2):
        case.assertTrue(os.path.samefile(f"/proc/self/fd/{fd}", os.devnull))
    case.state = Path(os.environ["EII_STATE_DIR"])
    case.root = case.state.parent

    def visit() -> None:
        refused().read()

    case.service(visit)
