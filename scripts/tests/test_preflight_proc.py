"""Child runner tests (P01, P02, P05-P10)."""

from __future__ import annotations

import os
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import own_process as own
import preflight_stubs as stubs

import preflight_proc as proc


class ChildRunner(unittest.TestCase):
    """run_child time limits, environments and the closed command table."""

    def test_X2_collected_timeout_withholds_signal_and_reports_descendants(
        self,
    ) -> None:
        child = mock.Mock(pid=42, returncode=0)
        child.communicate.side_effect = [
            subprocess.TimeoutExpired("invented", 0.1),
            (b"out", b"err"),
        ]
        with (
            mock.patch.object(proc, "_kill_group") as send,
            mock.patch.object(subprocess, "Popen", return_value=child),
        ):
            result = proc.run_child(
                "pg_isready", ["-h", "h", "-p", "1", "-t", "5"], {}, Path(), limit=0.1
            )
        send.assert_not_called()
        self.assertTrue(result.timed_out)
        self.assertIn(
            "process already collected; descendants may remain", result.stderr
        )
        self.assertTrue(result.stderr.startswith("err"))

    def test_X2_real_timeout_signals_once_before_collection(self) -> None:
        popen = subprocess.Popen
        children: list[subprocess.Popen[bytes]] = []
        real_send = proc._kill_group
        for leader_sleep, leader_state in ((60.0, "S"), (0.0, "Z")):
            with self.subTest(leader_state=leader_state):
                with tempfile.TemporaryDirectory() as tmp:
                    folder = Path(tmp)
                    pid_file = folder / "grandchild.pid"
                    program = stubs.write_stub(
                        folder,
                        "pg_isready",
                        sleep=leader_sleep,
                        grandchild=True,
                        pid_file=pid_file,
                    )
                    children.clear()

                    def start(
                        argv: list[str], **kwargs: Any
                    ) -> subprocess.Popen[bytes]:
                        child: subprocess.Popen[bytes] = popen(argv, **kwargs)
                        children.append(child)
                        return child

                    def send(pid: int, state: str = leader_state) -> None:
                        self.assertIsNone(children[0].returncode)
                        self.assertEqual(pid, children[0].pid)
                        self.assertEqual(
                            Path(f"/proc/{pid}/stat")
                            .read_text()
                            .rpartition(")")[2]
                            .split()[0],
                            state,
                            "leader must match the live or exited fixture state",
                        )
                        real_send(pid)

                    with (
                        mock.patch.object(subprocess, "Popen", side_effect=start),
                        mock.patch.object(
                            proc, "_kill_group", side_effect=send
                        ) as sent,
                    ):
                        result = proc.run_child(
                            str(program),
                            ["-h", "h", "-p", "1", "-t", "5"],
                            {"PATH": str(folder)},
                            folder,
                            limit=0.5,
                        )
                    sent.assert_called_once_with(children[0].pid)
                    self.assertTrue(result.timed_out)
                    record = own.remember(pid_file)
                    self.assertIsNotNone(record.start)
                    try:
                        fields = (
                            Path(f"/proc/{record.pid}/stat")
                            .read_text()
                            .rpartition(")")[2]
                            .split()
                        )
                    except FileNotFoundError:
                        fields = []
                    self.assertTrue(
                        not fields or fields[19] != record.start or fields[0] == "Z",
                        "descendant survived the group signal",
                    )

    def test_real_limit_kills_sleeping_child(self) -> None:
        """P01: default limit ends a long sleep."""
        labels = ["default_limit", "timeout_partial_streams"]
        ran: list[str] = []
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for label in labels:
                with self.subTest(label=label):
                    ran.append(label)
                    if label == "default_limit":
                        program = stubs.write_stub(folder, "pg_isready", sleep=60.0)
                        env = {"PATH": str(folder), "LANG": "C", "LC_ALL": "C"}
                        start = time.monotonic()
                        result = proc.run_child(
                            str(program),
                            ["-h", "h", "-p", "1", "-t", "5"],
                            env,
                            folder,
                        )
                        elapsed = time.monotonic() - start
                        self.assertTrue(result.timed_out)
                        self.assertEqual(result.status, -9)
                        self.assertGreaterEqual(elapsed, 5.0)
                        self.assertLess(elapsed, 7.5)
                    else:
                        marker = stubs.dummy("MARK")
                        program = stubs.write_stub(
                            folder,
                            "pg_isready",
                            sleep=60.0,
                            echo=True,
                            stdout=marker,
                            stderr=marker,
                        )
                        env = {"PATH": str(folder)}
                        result = proc.run_child(
                            str(program),
                            ["-h", "h", "-p", "1", "-t", "5"],
                            env,
                            folder,
                            limit=0.5,
                        )
                        self.assertTrue(result.timed_out)
                        self.assertIn(marker, result.stdout)
                        self.assertIn(marker, result.stderr)
        self.assertEqual(ran, labels)

    def test_injected_limit_kills_the_whole_group(self) -> None:
        """P02: a short limit kills the grandchild process group."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            pid_file = folder / "grandchild.pid"
            program = stubs.write_stub(
                folder,
                "pg_isready",
                sleep=60.0,
                grandchild=True,
                pid_file=pid_file,
            )
            env = {"PATH": str(folder)}
            start = time.monotonic()
            result = proc.run_child(
                str(program),
                ["-h", "h", "-p", "1", "-t", "5"],
                env,
                folder,
                limit=0.5,
            )
            elapsed = time.monotonic() - start
            self.assertTrue(result.timed_out)
            self.assertLess(elapsed, 2.0)
            record = own.remember(pid_file)
            self.assertIsNotNone(record.start, "grandchild identity missing")
            deadline = time.monotonic() + 2.0
            while time.monotonic() < deadline:
                if not own.alive(record):
                    break
                time.sleep(0.05)
            else:
                own.end_leaks([record], "grandchild still alive after limit kill")

    def test_status_and_streams_are_exact(self) -> None:
        """P05: stdout, stderr and status pass through."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            program = stubs.write_stub(
                folder,
                "uv",
                status=3,
                stdout="out\n",
                stderr="err\n",
            )
            env = {"PATH": str(folder)}
            result = proc.run_child(
                str(program),
                ("lock", "--check", "--offline"),
                env,
                folder,
            )
            self.assertEqual(result, proc.ChildResult(3, "out\n", "err\n", False, None))

    def test_start_errors_are_named(self) -> None:
        """P06: ENOENT, EACCES and ENOEXEC."""
        labels = ["missing", "not_executable", "enoexec"]
        errors = ["ENOENT", "EACCES", "ENOEXEC"]
        ran: list[str] = []
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for label, expected in zip(labels, errors, strict=True):
                with self.subTest(label=label):
                    ran.append(label)
                    args = ["-h", "h", "-p", "1", "-t", "5"]
                    if label == "missing":
                        program = str(folder / "pg_isready")
                    elif label == "not_executable":
                        program_path = folder / "pg_isready"
                        program_path.write_text(
                            "#!" + sys.executable + "\n", encoding="utf-8"
                        )
                        program = str(program_path)
                    else:
                        program_path = folder / "pg_isready"
                        program_path.write_text("not a program", encoding="utf-8")
                        program_path.chmod(program_path.stat().st_mode | stat.S_IXUSR)
                        program = str(program_path)
                    env = {"PATH": str(folder)}
                    result = proc.run_child(program, args, env, folder)
                    self.assertIsNone(result.status)
                    self.assertEqual(result.start_error, expected)
        self.assertEqual(ran, labels)

    def test_child_receives_exactly_its_environment(self) -> None:
        """P07: only the passed env dict reaches the child."""
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            program = stubs.write_stub(folder, "pg_isready", echo=True)
            env = {"PATH": str(folder), "LANG": "C"}
            parent_patch = {
                "PGPASSWORD": "x",
                "PGHOST": "x",
                "LD_PRELOAD": "",
                "PYTHONPATH": "x",
            }
            with mock.patch.dict(os.environ, parent_patch):
                proc.run_child(
                    str(program), ["-h", "h", "-p", "1", "-t", "5"], env, folder
                )
            recorded = stubs.calls(folder)[0]["env"]
            self.assertEqual(recorded, env)

    def test_arguments_reach_the_child_literally(self) -> None:
        """P08: argv is not interpreted by a shell."""
        labels = ["shell_metacharacters", "relative_path_entry"]
        ran: list[str] = []
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for label in labels:
                with self.subTest(label=label):
                    ran.append(label)
                    if label == "shell_metacharacters":
                        folder = base / "shell"
                        folder.mkdir()
                        program = stubs.write_stub(folder, "pg_isready")
                        host = "a;touch${IFS}x"
                        args = ["-h", host, "-p", "1", "-t", "5"]
                        env = {"PATH": str(folder)}
                        proc.run_child(str(program), args, env, folder)
                        recorded = stubs.calls(folder)[0]["argv"]
                        self.assertEqual(recorded, [str(program), *args])
                        self.assertFalse((folder / "x").exists())
                    else:
                        stub_bin = base / "bin"
                        work_dir = base / "work"
                        stub_bin.mkdir()
                        work_dir.mkdir()
                        stubs.write_stub(stub_bin, "pg_isready", echo=True)
                        prev = os.getcwd()
                        try:
                            os.chdir(base)
                            env = {"PATH": "bin"}
                            found = proc.find_program("pg_isready", env)
                            assert found is not None
                            proc.run_child(
                                found,
                                ["-h", "h", "-p", "1", "-t", "5"],
                                env,
                                work_dir,
                            )
                        finally:
                            os.chdir(prev)
                        self.assertEqual(len(stubs.calls(stub_bin)), 1)
        self.assertEqual(ran, labels)

    def test_refused_commands_never_start(self) -> None:
        """P09: closed-list refusal leaves no calls log."""
        labels = [
            "docker_compose_up",
            "docker_compose_down",
            "docker_start",
            "docker_stop",
            "docker_rm",
            "docker_system_prune",
            "docker_volume_rm",
            "docker_info",
            "psql_drop",
            "pg_isready_short",
            "git_add",
            "systemctl_start",
            "npm_ci",
        ]
        commands: list[tuple[str, list[str]]] = [
            ("docker", ["compose", "up", "-d", "--wait", "db"]),
            ("docker", ["compose", "down"]),
            ("docker", ["start", "x"]),
            ("docker", ["stop", "x"]),
            ("docker", ["rm", "x"]),
            ("docker", ["system", "prune"]),
            ("docker", ["volume", "rm", "v"]),
            ("docker", ["info"]),
            ("psql", ["-c", "DROP DATABASE eii"]),
            ("pg_isready", ["-h", "h", "-p", "1"]),
            ("git", ["add", ".env"]),
            ("systemctl", ["start", "postgresql"]),
            ("npm", ["ci"]),
        ]
        ran: list[str] = []
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for label, (name, args) in zip(labels, commands, strict=True):
                with self.subTest(label=label):
                    ran.append(label)
                    program = stubs.write_stub(folder, name)
                    env = {"PATH": str(folder)}
                    with self.assertRaises(proc.CommandRefused):
                        proc.run_child(str(program), args, env, folder)
                    self.assertFalse((folder / "calls.jsonl").exists())
        self.assertEqual(ran, labels)

    def test_sandbox_command_identity_and_environment(self) -> None:
        """P11: the real interpreter admits only the exact sandbox calls."""
        interpreter = Path(sys.executable).name
        self.assertEqual(proc.INTERPRETER, interpreter)
        self.assertEqual(proc.SANDBOX_CHECK, "scripts/sandbox_check.py")
        for command in ("check-extensions", "check"):
            with self.subTest(command=command):
                self.assertTrue(
                    proc.command_allowed(
                        interpreter, ("scripts/sandbox_check.py", command)
                    )
                )
        self.assertEqual(
            proc.child_env(
                interpreter,
                {"PATH": "stub-bin", "PYTHONPATH": "unwanted", "HOME": "unwanted"},
                {},
            ),
            {"PATH": "stub-bin", "LANG": "C", "LC_ALL": "C"},
        )

    def test_command_table_placeholders(self) -> None:
        """P10: placeholders and exact sandbox commands are closed."""
        labels = [
            "pg_isready_ok",
            "psql_ok",
            "docker_ok",
            "git_ok",
            "cmd_ok",
            "uv_ok",
            "npm_ok",
            "extensions_ok",
            "sandbox_ok",
            "sandbox_other_refused",
            "port_zero",
            "port_65536",
            "port_0123",
            "port_1a",
            "host_dash",
            "host_empty",
            "host_shell",
        ]
        cases: list[tuple[str, list[str], bool]] = [
            ("pg_isready", ["-h", "db", "-p", "55440", "-t", "5"], True),
            (
                "psql",
                [
                    "-X",
                    "-w",
                    "-q",
                    "-t",
                    "-A",
                    "-F",
                    "|",
                    "-c",
                    proc.CHECK_QUERY,
                ],
                True,
            ),
            ("docker", ["info", "--format", "{{.ServerVersion}}"], True),
            ("git", ["ls-files", "--error-unmatch", ".env"], True),
            ("cmd.exe", ["/c", "ver"], True),
            ("uv", ["lock", "--check", "--offline"], True),
            ("npm", ["ls", "--package-lock-only", "--offline", "--logs-max=0"], True),
            (proc.INTERPRETER, [proc.SANDBOX_CHECK, "check-extensions"], True),
            (proc.INTERPRETER, [proc.SANDBOX_CHECK, "check"], True),
            (proc.INTERPRETER, [proc.SANDBOX_CHECK, "other"], False),
            ("pg_isready", ["-h", "h", "-p", "0", "-t", "5"], False),
            ("pg_isready", ["-h", "h", "-p", "65536", "-t", "5"], False),
            ("pg_isready", ["-h", "h", "-p", "0123", "-t", "5"], False),
            ("pg_isready", ["-h", "h", "-p", "1a", "-t", "5"], False),
            ("pg_isready", ["-h", "-x", "-p", "1", "-t", "5"], False),
            ("pg_isready", ["-h", "", "-p", "1", "-t", "5"], False),
            ("pg_isready", ["-h", "a;$(touch x)", "-p", "1", "-t", "5"], False),
        ]
        expected = [item[2] for item in cases]
        ran: list[str] = []
        for label, (name, args, want) in zip(labels, cases, strict=True):
            with self.subTest(label=label):
                ran.append(label)
                self.assertEqual(proc.command_allowed(name, args), want)
        self.assertEqual(ran, labels)
        self.assertEqual([proc.command_allowed(n, a) for n, a, _ in cases], expected)


if __name__ == "__main__":
    unittest.main()
