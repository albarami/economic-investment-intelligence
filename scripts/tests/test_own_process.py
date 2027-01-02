"""Invented ownership cases; every live process here is started by this test."""

from __future__ import annotations

import ast
import os
import re
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import own_process as own
from hypothesis import given, settings
from hypothesis import strategies as st


class Ownership(unittest.TestCase):
    def fixture(
        self, marker: str = "invented-fixture"
    ) -> tuple[subprocess.Popen[str], Path]:
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        child = subprocess.Popen(
            [
                sys.executable,
                "-I",
                "-c",
                "import os,signal; print(os.getpid(), flush=True); signal.pause()",
                marker,
            ],
            stdout=subprocess.PIPE,
            text=True,
        )
        self.addCleanup(self.stop_child, child)
        assert child.stdout is not None
        self.assertEqual(int(child.stdout.readline()), child.pid)
        child.stdout.close()
        fields = Path(f"/proc/{child.pid}/stat").read_text().rpartition(")")[2].split()
        file = Path(folder.name) / "pid"
        file.write_text(f"{child.pid} {fields[19]}")
        return child, file

    @staticmethod
    def stop_child(child: subprocess.Popen[str]) -> None:
        if child.poll() is None:
            child.kill()
        child.wait()

    def test_T4_leak_is_red_and_ended_by_handle(self) -> None:
        child, file = self.fixture()
        record = own.remember(file)
        events: list[str] = []
        real_open, real_start, real_send = (
            os.pidfd_open,
            own.read_start,
            signal.pidfd_send_signal,
        )

        def opened(pid: int, flags: int = 0) -> int:
            events.append("open")
            return real_open(pid, flags)

        def read(pid: int, proc_root: Path = Path("/proc")) -> str | None:
            events.append("read")
            return real_start(pid, proc_root)

        def send(fd: int, sig: int) -> None:
            events.append("send")
            real_send(fd, sig)

        with (
            patch.object(os, "pidfd_open", opened),
            patch.object(own, "read_start", read),
            patch.object(signal, "pidfd_send_signal", send),
        ):
            with self.assertRaisesRegex(AssertionError, "^a child was still running$"):
                own.end_leaks([record])
        self.assertEqual(child.wait(timeout=2), -signal.SIGKILL)
        self.assertEqual(events, ["open", "read", "send"])

    def test_T4_stranger_is_not_a_leak_or_signalled(self) -> None:
        child, file = self.fixture()
        pid, start = file.read_text().split()
        file.write_text(f"{pid} {int(start) + 1}")
        record = own.remember(file)
        with patch.object(
            signal, "pidfd_send_signal", wraps=signal.pidfd_send_signal
        ) as send:
            own.end_leaks([record])
            send.assert_not_called()
        self.assertFalse(own.alive(record))
        self.assertIsNone(child.poll())

    def test_T4_number_alone_is_red_and_not_signalled(self) -> None:
        child, file = self.fixture()
        file.write_text(str(child.pid))
        record = own.remember(file)
        with patch.object(
            signal, "pidfd_send_signal", wraps=signal.pidfd_send_signal
        ) as send:
            with self.assertRaisesRegex(AssertionError, "^a child was still running$"):
                own.end_leaks([record])
            send.assert_not_called()
        self.assertIsNone(child.poll())

    def test_T4_identity_is_checked_after_open(self) -> None:
        child, file = self.fixture()
        record = own.remember(file)
        real_open = os.pidfd_open

        def opened(pid: int, flags: int = 0) -> int:
            fd = real_open(pid, flags)
            read.return_value = str(int(record.start or "0") + 1)
            return fd

        with (
            patch.object(own, "read_start", return_value=record.start) as read,
            patch.object(os, "pidfd_open", opened),
            patch.object(signal, "pidfd_send_signal") as send,
        ):
            own.end_leaks([record])
            send.assert_not_called()
        self.assertIsNone(child.poll())

    def test_T4_marker_is_checked_after_open(self) -> None:
        child, _file = self.fixture()
        real_open = os.pidfd_open

        def opened(pid: int, flags: int = 0) -> int:
            fd = real_open(pid, flags)
            read.return_value = b"other\0"
            return fd

        with (
            patch.object(Path, "read_bytes", return_value=b"invented-marker\0") as read,
            patch.object(os, "pidfd_open", opened),
            patch.object(signal, "pidfd_send_signal") as send,
        ):
            own.end_marked(child.pid, "invented-marker")
            send.assert_not_called()
        self.assertIsNone(child.poll())

    @given(
        comm=st.text(alphabet="abc ()[]", min_size=1, max_size=30),
        ticks=st.integers(min_value=0, max_value=10**14),
    )
    @settings(deadline=None)
    def test_T8_start_field_after_last_bracket(self, comm: str, ticks: int) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "42").mkdir()
            fields = ["S", *(["0"] * 18), str(ticks), "0"]
            (root / "42/stat").write_text(f"42 (spaced ) {comm}) " + " ".join(fields))
            self.assertEqual(own.read_start(42, root), str(ticks))

    def test_linux_uncollected_child_keeps_its_stat(self) -> None:
        child = subprocess.Popen([sys.executable, "-I", "-c", "pass"])
        try:
            first = (
                Path(f"/proc/{child.pid}/stat")
                .read_text()
                .rpartition(")")[2]
                .split()[19]
            )
            seen = os.waitid(os.P_PID, child.pid, os.WEXITED | os.WNOWAIT)
            self.assertIsNotNone(seen)
            self.assertIsNone(child.returncode)
            fields = (
                Path(f"/proc/{child.pid}/stat").read_text().rpartition(")")[2].split()
            )
            self.assertEqual(fields[0], "Z")
            self.assertEqual(fields[19], first)
        finally:
            child.wait()

    def test_linux_group_and_session_keep_the_collected_leaders_number(self) -> None:
        code = (
            "import os,subprocess,sys; "
            "p=subprocess.Popen([sys.executable,'-I','-c',"
            "'import signal; signal.pause()'], stdout=subprocess.DEVNULL); "
            "print(p.pid, flush=True)"
        )
        leader = subprocess.Popen(
            [sys.executable, "-I", "-c", code],
            start_new_session=True,
            stdout=subprocess.PIPE,
            text=True,
        )
        output, _ = leader.communicate(timeout=2)
        pid = int(output)
        record = own.Remembered(pid, own.read_start(pid))
        try:
            self.assertEqual(leader.returncode, 0)
            self.assertEqual(os.getpgid(pid), leader.pid)
            self.assertEqual(os.getsid(pid), leader.pid)
            self.assertIsNotNone(record.start)
        finally:
            with self.assertRaisesRegex(AssertionError, "^a child was still running$"):
                own.end_leaks([record])

    def test_invalid_fixture_number_is_refused(self) -> None:
        with (
            patch.object(os, "pidfd_open", return_value=17),
            patch.object(os, "close"),
            patch.object(own, "read_start", return_value="123"),
            patch.object(signal, "pidfd_send_signal"),
        ):
            with self.assertRaisesRegex(
                AssertionError, "^invalid fixture process number$"
            ):
                own.end_leaks([own.Remembered(1, "123")])

    def test_T4_matching_marker_is_ended_by_handle(self) -> None:
        marker = "invented-own-marker-positive"
        child, _ = self.fixture(marker)
        own.end_marked(child.pid, marker)
        self.assertEqual(child.wait(timeout=2), -signal.SIGKILL)

    def test_T4_gone_before_open_sends_nothing(self) -> None:
        child, file = self.fixture()
        with (
            patch.object(os, "pidfd_open", side_effect=ProcessLookupError),
            patch.object(signal, "pidfd_send_signal") as send,
        ):
            own.end_leaks([own.remember(file)])
            send.assert_not_called()
        self.assertIsNone(child.poll())

    def test_T4_gone_after_open_sends_nothing(self) -> None:
        child, file = self.fixture()
        with (
            patch.object(own, "read_start", side_effect=ProcessLookupError),
            patch.object(signal, "pidfd_send_signal") as send,
        ):
            own.end_leaks([own.remember(file)])
            send.assert_not_called()
        self.assertIsNone(child.poll())

    def test_T4_signal_to_ended_handle_is_no_leak(self) -> None:
        child, file = self.fixture()
        with patch.object(
            signal, "pidfd_send_signal", side_effect=ProcessLookupError
        ) as send:
            own.end_leaks([own.remember(file)])
            send.assert_called_once()
        self.assertIsNone(child.poll())

    def test_T8_real_program_with_brackets_and_spaces(self) -> None:
        code = (
            "import ctypes,os,signal; "
            "assert ctypes.CDLL(None).prctl(15,b'odd ) [ name',0,0,0)==0; "
            "print(os.getpid(),flush=True); signal.pause()"
        )
        child = subprocess.Popen(
            [sys.executable, "-I", "-c", code], stdout=subprocess.PIPE, text=True
        )
        self.addCleanup(self.stop_child, child)
        assert child.stdout is not None
        self.assertEqual(int(child.stdout.readline()), child.pid)
        child.stdout.close()
        text = Path(f"/proc/{child.pid}/stat").read_text()
        self.assertIn("(odd ) [ name)", text)
        self.assertEqual(own.read_start(child.pid), text.rpartition(")")[2].split()[19])


ROOT = Path(__file__).resolve().parents[2]
# Counts include generated fixture programs and test spies, as well as senders.
SIGNAL_SITES: dict[tuple[str, str], tuple[int, str]] = {
    ("custodian/tests/worldgen/fixtures/address_ways.py", "os.kill"): (
        1,
        "The process signals itself: the number is os.getpid(), read in the same call.",
    ),
    ("custodian/tests/worldgen/test_address_twice.py", "os.killpg"): (
        1,
        "Own child, uncollected by the poll just before; it leads the session it began.",
    ),
    ("product/tests/test_operational_process.py", "terminate"): (
        2,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("scripts/commands/database.py", "os.killpg"): (
        1,
        "returncode is None at the group signal; the owning thread has not collected it.",
    ),
    ("scripts/operations/deploy.py", "process.terminate"): (
        5,
        "Delegate to the owned-process terminator; fixture doubles send no signal.",
    ),
    ("scripts/operations/process.py", "child.terminate"): (
        1,
        "An uncollected child/group, or a descriptor followed by require_owned.",
    ),
    ("scripts/operations/process.py", "os.killpg"): (
        1,
        "An uncollected child/group, or a descriptor followed by require_owned.",
    ),
    ("scripts/operations/process.py", "signal.pidfd_send_signal"): (
        1,
        "An uncollected child/group, or a descriptor followed by require_owned.",
    ),
    ("scripts/operations/process.py", "terminate"): (
        2,
        "An uncollected child/group, or a descriptor followed by require_owned.",
    ),
    ("scripts/preflight_proc.py", "os.killpg"): (
        1,
        "returncode is None at the group signal; the owning thread has not collected it.",
    ),
    ("scripts/run_tests_exec.py", "os.killpg"): (
        2,
        "returncode is None at each group signal; no other waiter collects this child.",
    ),
    ("scripts/sandbox_launch.py", "os.killpg"): (
        1,
        "The supervisor is uncollected; descendant descriptors are pinned and rechecked.",
    ),
    ("scripts/sandbox_launch.py", "signal.pidfd_send_signal"): (
        1,
        "The supervisor is uncollected; descendant descriptors are pinned and rechecked.",
    ),
    ("scripts/sandbox_supervisor.py", "os.kill"): (
        2,
        "Uncollected own children or this process itself; test cleanup uses checked descriptors.",
    ),
    ("scripts/tests/mutation_web_runner.py", "shell:kill"): (
        1,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("scripts/tests/own_process.py", "signal.pidfd_send_signal"): (
        1,
        "Descriptor opened before identity recheck, or an owned test child/spied fixture.",
    ),
    ("scripts/tests/s3_t20_support.py", "self.terminate"): (
        1,
        "Delegate to the owned-process terminator; fixture doubles send no signal.",
    ),
    ("scripts/tests/s3_t20_support.py", "terminate"): (
        1,
        "Delegate to the owned-process terminator; fixture doubles send no signal.",
    ),
    ("scripts/tests/s3_t28_network.py", "os.kill"): (
        2,
        "This process or an owned ptrace child removed from the set when collected.",
    ),
    ("scripts/tests/s3_t28_support.py", "child.terminate"): (
        1,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("scripts/tests/test_ci_plants.py", "checker.kill"): (
        3,
        "Direct Popen checker owned by the test. WNOWAIT leaves the child uncollected.",
    ),
    ("scripts/tests/test_ci_plants.py", "child.kill"): (
        2,
        "The test owns its paused worker and signals it before waiting for it.",
    ),
    ("scripts/tests/test_ci_plants.py", "os.kill"): (
        1,
        "The interrupted cleanup fixture signals only itself with os.getpid().",
    ),
    ("scripts/tests/test_own_process.py", "child.kill"): (
        1,
        "Descriptor opened before identity recheck, or an owned test child/spied fixture.",
    ),
    ("scripts/tests/test_own_process.py", "process.kill"): (
        1,
        "Descriptor opened before identity recheck, or an owned test child/spied fixture.",
    ),
    ("scripts/tests/test_runner_failures.py", "os.kill"): (
        2,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("scripts/tests/test_health_lines.py", "process.terminate"): (
        1,
        "An uncollected child/group, or a descriptor followed by require_owned.",
    ),
    ("scripts/tests/test_s3_p10_regular_file.py", "process.terminate"): (
        1,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("scripts/tests/test_s3_t20_boot.py", "child.terminate"): (
        1,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("scripts/tests/test_s3_t20_handover.py", "self.dep.terminate"): (
        2,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("scripts/tests/test_s3_t20_remote_check.py", "real_killpg"): (
        1,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("scripts/tests/test_s3_t28_fix1.py", "foreign.terminate"): (
        1,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("scripts/tests/test_s3_t28_fix1.py", "terminate"): (
        1,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("scripts/tests/test_s3_t28_fixn.py", "foreign.terminate"): (
        1,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("scripts/tests/test_sandbox_mounts.py", "driver.kill"): (
        1,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("scripts/tests/test_sandbox_mounts.py", "os.kill"): (
        4,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("scripts/tests/test_sandbox_supervisor.py", "killpg"): (
        1,
        "Uncollected own children or this process itself; test cleanup uses checked descriptors.",
    ),
    ("scripts/tests/test_sandbox_supervisor.py", "os.kill"): (
        1,
        "Uncollected own children or this process itself; test cleanup uses checked descriptors.",
    ),
    ("scripts/tests/test_sandbox_supervisor.py", "real_killpg"): (
        2,
        "Uncollected own children or this process itself; test cleanup uses checked descriptors.",
    ),
    ("scripts/tests/test_sandbox_supervisor.py", "shell:kill"): (
        1,
        "Uncollected own children or this process itself; test cleanup uses checked descriptors.",
    ),
    ("scripts/tests/test_startup_limits.py", "process.terminate"): (
        1,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("web/scripts/dev-server-process.mjs", "child.kill"): (
        2,
        "Start ticks captured at spawn are compared immediately before each signal.",
    ),
    ("web/scripts/tests/check-stop-child.node-test.mjs", "child.kill"): (
        2,
        "Only test-started children, checked before fixture cleanup.",
    ),
    ("web/scripts/tests/check-stop-child.node-test.mjs", "kill"): (
        2,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("web/scripts/tests/own-process.mjs", "process.kill"): (
        1,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("web/scripts/tests/own-process.node-test.mjs", "child.kill"): (
        1,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("web/tests/e2e/opening-server.mjs", "process.kill"): (
        1,
        "Startup ticks match the leader, or its still-reserved group/session has a member.",
    ),
    ("web/tests/map/answer.spec.ts", "proc.kill"): (
        1,
        "Node ChildProcess.kill uses its live native handle, cleared during collection.",
    ),
    ("web/tests/node/opening-server.node-test.mjs", "proc.kill"): (
        1,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
    ("web/tests/node/opening-server.node-test.mjs", "worker.kill"): (
        1,
        "Own uncollected child, self-signal, checked descriptor, or a non-sending test spy.",
    ),
}


# Words after which a shell runs the next word as a command.
COMMAND_WORDS = (
    *("exec", "sudo", "eval", "time", "env", "nohup", "command", "builtin"),
    *("if", "then", "elif", "else", "while", "until", "do"),
)


def tracked_sources(root: Path) -> list[Path]:
    result = subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    new = [
        "scripts/tests/own_process.py",
        "scripts/tests/test_own_process.py",
        "web/scripts/tests/own-process.mjs",
        "web/scripts/tests/own-process.node-test.mjs",
    ]
    names = set(result.stdout.rstrip("\0").split("\0")) | set(new)
    return [
        root / name
        for name in sorted(names)
        if not name.startswith("data/")
        and (Path(name).suffix in {".py", ".mjs", ".js", ".ts", ".sh"} or name == "eii")
    ]


def command_texts(file: Path, text: str) -> list[str]:
    """Read command literals, excluding source comments and Python docstrings."""
    if file.suffix == ".py":
        try:
            tree = ast.parse(text)
        except SyntaxError:
            pass  # its quoted texts are read below
        else:
            prose = {
                id(node.value)
                for node in ast.walk(tree)
                if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)
            }
            return [
                node.value
                for node in ast.walk(tree)
                if isinstance(node, ast.Constant)
                and isinstance(node.value, str)
                and id(node) not in prose
            ]
    if file.suffix in {".sh", ""}:
        return [
            line
            for line in text.splitlines()
            if not line.lstrip().startswith(("#", "//"))
        ]
    comment = r"#[^\n]*" if file.suffix == ".py" else r"//[^\n]*|/\*[\s\S]*?\*/"
    tokens = re.compile(
        comment + r"""|'((?:\\.|[^'\\])*)'|"((?:\\.|[^"\\])*)"|`((?:\\.|[^`\\])*)`"""
    )
    return [
        value
        for match in tokens.finditer(text)
        for value in match.groups()
        if value is not None
    ]


def signal_sites(root: Path, files: list[Path]) -> dict[tuple[str, str], int]:
    pattern = re.compile(
        r"\b((?:\w+\.)*(?:\w*killpg|kill|send_signal|pidfd_send_signal|terminate))\s*\("
    )
    # The numbers of `xargs kill` come from its input, so it needs none of its own.
    shell = re.compile(
        r"\bxargs\b[^;\n|&]*?\skill\b"
        r"|(?:^|[;\n|&`({!]|\b(?:" + "|".join(COMMAND_WORDS) + r")\b(?:\s+-\S+)*)"
        r"\s*kill\s+(?:(?:-s|--signal)\s+[A-Z0-9]+\s+|--?[A-Za-z0-9=]+\s+)*"
        r"""(?:["']?(?:\$[({]|`)"""
        r"""|["']?(?:-?[0-9]+|\$\$|\$[A-Za-z_][A-Za-z0-9_]*|%[0-9]+)["']?"""
        r"(?=\s|[;|&)`]|$))"
    )
    found: dict[tuple[str, str], int] = {}
    for file in files:
        text = file.read_text()
        calls = [match[1] for match in pattern.finditer(text)]
        calls.extend(
            "shell:kill"
            for command in command_texts(file, text)
            for _ in shell.finditer(command)
        )
        for callee in calls:
            key = (file.relative_to(root).as_posix(), callee)
            found[key] = found.get(key, 0) + 1
    return found


class EndedProcess(unittest.TestCase):
    def test_a_live_process_has_not_ended_and_an_uncollected_one_has(self) -> None:
        with subprocess.Popen(["cat"], stdin=subprocess.PIPE) as child:
            record = own.Remembered(child.pid, own.read_start(child.pid))
            self.assertIsNotNone(record.start)
            self.assertFalse(own.ended(record, limit=0.05))
            assert child.stdin is not None
            child.stdin.close()
            self.assertTrue(own.ended(record))
            self.assertIsNone(child.returncode)
        self.assertTrue(own.ended(record, limit=0.0))


class SignalInventory(unittest.TestCase):
    def test_T9_tracked_senders_have_closed_reasons(self) -> None:
        expected = {
            key: count for key, (count, reason) in SIGNAL_SITES.items() if reason
        }
        self.assertEqual(
            signal_sites(ROOT, tracked_sources(ROOT)),
            expected,
            "unlisted signal sender; ownership proof required",
        )

    def test_T9_an_invented_tracked_sender_is_not_in_the_closed_list(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            file = root / "invented.mjs"
            file.write_text("process.kill(pid);\n")
            self.assertEqual(
                signal_sites(root, [file]), {("invented.mjs", "process.kill"): 1}
            )
            self.assertNotIn(("invented.mjs", "process.kill"), SIGNAL_SITES)

    def test_X3_shell_commands_and_prose(self) -> None:
        forms = ("123", "$PID", '"$PID"', "%1")
        suffixes = (".py", ".mjs", ".js", ".ts", ".sh", "")
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for suffix in suffixes:
                file = root / ("invented" + suffix if suffix else "eii")
                for option in ("", "-9 ", "-TERM "):
                    for target in forms:
                        command = "kill " + option + target
                        text = (
                            command
                            if suffix in (".sh", "")
                            else "run(" + repr(command) + ")"
                        )
                        with self.subTest(suffix=suffix, command=command):
                            file.write_text(text + "\n")
                            key = (file.name, "shell:kill")
                            self.assertEqual(signal_sites(root, [file]), {key: 1})
                            self.assertNotIn(key, SIGNAL_SITES)
                for text in (
                    "# kill -9 is mentioned in a comment",
                    "// kill -9 is mentioned in a comment",
                    "'a message mentions kill -9 or kill 123'",
                    '"""A document says kill -9 or kill "$PID"."""',
                    "'skill 123; killer 123'",
                ):
                    with self.subTest(suffix=suffix, prose=text):
                        file.write_text(text + "\n")
                        self.assertEqual(signal_sites(root, [file]), {})

    def test_X7_a_word_or_bracket_before_the_command_hides_nothing(self) -> None:
        before = (
            *(word + " " for word in COMMAND_WORDS),
            *("(", "{ ", "! ", "`", "$("),
            *("sudo -n ", "exec sudo ", "if ! "),
        )
        commands = [
            *(
                lead + "kill " + "-9 " + end
                for lead in before
                for end in ("123", "$PID")
            ),
            *(
                lead + "kill"
                for lead in ("xargs ", "pgrep x | xargs ", "xargs -n 1 sudo ")
            ),
            *("kill " + end for end in ("$(cat pid)", '-9 "$(cat pid)"', "${PID}")),
            *(
                "kill " + how + " 123"
                for how in ("-s TERM", "--signal KILL", "--signal=9")
            ),
        ]
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("invented.py", "invented.mjs", "invented.sh"):
                file = root / name
                for command in commands:
                    text = (
                        command
                        if name.endswith(".sh")
                        else "run(" + repr(command) + ")"
                    )
                    with self.subTest(name=name, command=command):
                        file.write_text(text + "\n")
                        self.assertEqual(
                            signal_sites(root, [file]), {(name, "shell:kill"): 1}
                        )

    def test_X8_a_file_that_cannot_be_parsed_is_still_read(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            file = root / "invented.py"
            broken, command = "def (:\n", "kill " + "123"
            for text in (
                "run('" + command + "')",
                "half = 7 // 2; run('" + command + "')",
                "run('''" + command + "''')",
            ):
                with self.subTest(text=text):
                    file.write_text(broken + text + "\n")
                    self.assertEqual(
                        signal_sites(root, [file]), {(file.name, "shell:kill"): 1}
                    )
            file.write_text(broken + "# run('" + command + "')\n")
            self.assertEqual(signal_sites(root, [file]), {})

    @given(
        number=st.integers(min_value=2, max_value=999999),
        option=st.sampled_from(("", "-9 ", "-TERM ")),
    )
    @settings(deadline=None)
    def test_X3_generated_command_is_seen_but_message_is_not(
        self, number: int, option: str
    ) -> None:
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            file = root / "invented.py"
            command = "kill " + option + str(number)
            file.write_text("run(" + repr(command) + ")")
            self.assertEqual(signal_sites(root, [file]), {(file.name, "shell:kill"): 1})
            file.write_text("print(" + repr("a message about " + command) + ")")
            self.assertEqual(signal_sites(root, [file]), {})
