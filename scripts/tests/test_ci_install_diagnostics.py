"""Failure evidence from invented runner sources only."""

import io
import os
import subprocess
import sys
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from hypothesis import given
from hypothesis import strategies as st

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))

import ci_environment  # noqa: E402


class InstallDiagnostics(unittest.TestCase):
    def setUp(self) -> None:
        self.assertTrue(
            (SCRIPTS / "ci_install_diagnostics.py").is_file(),
            "missing failure diagnostics script",
        )
        import ci_install_diagnostics

        self.diag = ci_install_diagnostics

    def test_log_lines_mask_private_fields(self) -> None:
        for invented in (
            "syn_account",
            "/" + "home/syn_account/file",
            "syn-host.invalid",
            "192.0.2.43",
            "2001:db8::14",
            "syn_account" + "@" + "example.invalid",
            "https://syn_login:syn_pass" + "@" + "example.invalid/",
            "syn_environment_value",
            "::warning::syn_control",
        ):
            with (
                self.subTest(invented=invented),
                patch.dict(os.environ, SYN_SETTING="syn_environment_value"),
            ):
                self.assertEqual(
                    self.diag.safe_line(f"Unpacking bubblewrap {invented}"),
                    "Unpacking bubblewrap [redacted]",
                )

    @given(st.text(max_size=512))
    def test_only_closed_words_can_survive(self, text: str) -> None:
        line = self.diag.safe_line(text)
        self.assertLessEqual(len(line), 160)
        self.assertTrue(set(line.split()) <= self.diag.LOG_WORDS | {"[redacted]"})

    def test_whole_log_words(self) -> None:
        for word in self.diag.LOG_WORDS:
            self.assertEqual(
                self.diag.safe_line(f"x{word} {word} {word}x"),
                f"[redacted] {word} [redacted]",
            )

    def test_processes_only_names_and_states(self) -> None:
        for name in self.diag.PROCESSES:
            with self.subTest(name=name):
                self.assertEqual(
                    self.diag.processes([f"x{name} S", f"{name}x R", f"{name} D"]),
                    [f"{name} D"],
                )
        self.assertEqual(
            self.diag.processes(["apt S", "dpkg R", "unattended-upgr D"]),
            ["apt S", "dpkg R", "unattended-upgr D"],
        )
        for state in "RSDZTtXIPKW":
            self.assertEqual(self.diag.processes([f"apt {state}"]), [f"apt {state}"])
        for line in ("other S", "apt invented", "dpkg S syn_arg", "apt", ""):
            self.assertEqual(self.diag.processes([line]), ["no matching processes"])

    def test_lock_identity_and_missing_file(self) -> None:
        files = [
            SimpleNamespace(st_dev=os.makedev(8, 1), st_ino=inode) for inode in range(4)
        ]
        with patch.object(self.diag, "stat", side_effect=files):
            self.assertEqual(
                self.diag.locks(
                    [
                        "1: POSIX ADVISORY WRITE 42 08:01:1 0 EOF",
                        "2: POSIX ADVISORY WRITE 52 08:02:2 0 EOF",
                        "3: -> POSIX ADVISORY WRITE 62 08:01:3 0 EOF",
                    ]
                ),
                [
                    "dpkg not held",
                    "dpkg frontend held",
                    "apt lists not held",
                    "apt archives not held",
                ],
            )
        with patch.object(self.diag, "stat", side_effect=FileNotFoundError):
            self.assertEqual(
                self.diag.locks([]),
                [f"{label} unavailable" for label in self.diag.LOCK_FILES],
            )

    def test_unreadable_lock_records_never_report_free(self) -> None:
        with patch.object(
            self.diag, "stat", return_value=SimpleNamespace(st_dev=0, st_ino=1)
        ):
            for line in ("incomplete", "1: POSIX ADVISORY WRITE 42 malformed 0 EOF"):
                with self.subTest(line=line):
                    self.assertEqual(
                        self.diag.locks([line]), ["unavailable (invalid lock record)"]
                    )

    def report(self, outputs: list[object]) -> str:
        output = io.StringIO()
        with (
            patch.dict(os.environ, ci_environment.HOSTED_RUNNER),
            patch.object(subprocess, "run", side_effect=outputs) as run,
            redirect_stdout(output),
        ):
            self.diag.main()
        self.assertEqual(run.call_count, 5)
        for call in run.call_args_list:
            self.assertEqual(call.kwargs["timeout"], 5)
            self.assertEqual(call.kwargs["env"], {"LC_ALL": "C"})
            self.assertTrue(call.kwargs["check"])
            self.assertNotIn("shell", call.kwargs)
        commands = [call.args[0] for call in run.call_args_list]
        self.assertEqual(commands[0][-1], "/var/log/apt/history.log")
        self.assertEqual(commands[1][-1], "/var/log/apt/term.log")
        self.assertEqual(commands[2][-1], "comm=,state=")
        self.assertEqual(commands[3][-1], "/proc/locks")
        self.assertIn("--kernel", commands[4])
        self.assertIn("--grep=(?i)\\bapparmor\\b", commands[4])
        return output.getvalue()

    def test_source_bounds_and_order(self) -> None:
        long_log = (
            b"Remove:\n" * 90
            + (b"Install: " + b"x " * 9000 + b"\n") * 19
            + b"End-Date:\n"
        )
        output = self.report(
            [
                SimpleNamespace(stdout=long_log),
                SimpleNamespace(stdout=b"Setting up apparmor-profiles\n"),
                SimpleNamespace(stdout=b"apt S\n" * 45),
                PermissionError(),
                SimpleNamespace(
                    stdout=b'audit: apparmor="DENIED" profile="syn_name"\n'
                ),
            ]
        )
        lines = output.splitlines()
        self.assertEqual(lines[0], "[apt history]")
        self.assertEqual(len(lines), 5 + 20 + 1 + 20 + 1 + 1)
        self.assertTrue(all(len(line) <= 160 for line in lines))
        self.assertTrue(
            all(line.startswith("Install: [redacted]") for line in lines[1:20])
        )
        self.assertEqual(
            lines[20:24],
            [
                "End-Date:",
                "[apt terminal]",
                "Setting up apparmor-profiles",
                "[processes]",
            ],
        )
        self.assertEqual(lines[24:44], ["apt S"] * 20)
        self.assertEqual(
            lines[-4:],
            [
                "[locks]",
                "unavailable",
                "[AppArmor]",
                'audit: apparmor="DENIED" [redacted]',
            ],
        )

    def test_source_faults_are_named_individually(self) -> None:
        for name, outcome, reason in (
            ("apt history", FileNotFoundError("syn_missing"), "unavailable"),
            (
                "apt terminal",
                subprocess.CalledProcessError(1, "syn_unreadable"),
                "unavailable",
            ),
            (
                "processes",
                subprocess.TimeoutExpired("syn_command", 5, output="syn_partial"),
                "timed out",
            ),
            ("locks", SimpleNamespace(stdout=b"x" * 65537), "unavailable (truncated)"),
            (
                "AppArmor",
                SimpleNamespace(stdout=b""),
                "unavailable (no entries returned)",
            ),
        ):
            with (
                self.subTest(name=name),
                patch.dict(os.environ, ci_environment.HOSTED_RUNNER),
                patch.object(subprocess, "run", side_effect=[outcome]),
                patch.object(self.diag, "stat", side_effect=PermissionError),
            ):
                self.assertEqual(self.diag.section(name), [reason])

    def test_non_hosted_sources_are_unavailable(self) -> None:
        output = io.StringIO()
        with (
            patch.dict(os.environ, clear=True),
            patch.object(subprocess, "run") as run,
            redirect_stdout(output),
        ):
            self.diag.main()
        run.assert_not_called()
        self.assertEqual(
            output.getvalue().splitlines()[1::2],
            ["unavailable (outside hosted runner)"] * 5,
        )
