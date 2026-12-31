"""Closed sandbox causes on invented inputs; no sandbox or network is started."""

from __future__ import annotations

import ast
import errno
import hashlib
import io
import subprocess
import sys
import traceback
import unittest
from collections.abc import Callable
from dataclasses import replace
from functools import partial
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parent))

from hypothesis import given, settings
from hypothesis import strategies as st
from s3_t28_support import ROOT, WorkspaceCase
from test_sandbox_argv import COMMAND, golden_layout, tempfile_tree

import sandbox_launch as launch
import sandbox_profiles as tables
from commands import build_release as build_command
from eii_core.reason_codes import CODES
from eii_core.reasons import closed_code
from operations.build import build_release
from operations.common import Refusal

CAUSES = frozenset(
    {
        "sandbox_prerequisite_missing",
        "sandbox_request_refused",
        "sandbox_setup_failed",
        "sandbox_timeout",
        "sandbox_enforcement_failed",
    }
)
PRIVATE_TEXT = "/INVENTED-private-mount/INVENTED-only-file"


class LegacySandboxError(launch.SandboxError):
    """An older error object whose cause attribute is absent."""

    def __getattribute__(self, name: str) -> Any:
        if name == "cause":
            raise AttributeError(name)
        return super().__getattribute__(name)


class CauseText(str):
    """A string subtype must not pass the exact-text boundary."""


def legacy_error() -> LegacySandboxError:
    error = LegacySandboxError.__new__(LegacySandboxError)
    Exception.__init__(error, PRIVATE_TEXT)
    return error


class CauseRules(unittest.TestCase):
    def assert_cause(
        self, call: Callable[[], object], cause: str, message: str
    ) -> launch.SandboxError:
        with self.assertRaises(launch.SandboxError) as caught:
            call()
        error = caught.exception
        self.assertEqual(getattr(error, "cause", None), cause)
        self.assertEqual(str(error), message)
        self.assertEqual(error.args, (message,))
        return error

    def test_closed_set_and_vocabulary(self) -> None:
        self.assertEqual(getattr(launch, "SANDBOX_CAUSES", None), CAUSES)
        for cause in CAUSES:
            with self.subTest(cause=cause):
                self.assertIn(cause, CODES)
                self.assertEqual(closed_code(cause, "operation_failed"), cause)

    def test_legacy_text_args_and_exact_types(self) -> None:
        for kind, cause in (
            (launch.SandboxError, "sandbox_enforcement_failed"),
            (launch.SandboxSetupError, "sandbox_setup_failed"),
            (launch.SandboxTimeout, "sandbox_timeout"),
        ):
            self.assertEqual(getattr(kind, "cause", None), cause)
            for args in ((), ("INVENTED-text",), ("INVENTED-text", 7)):
                with self.subTest(kind=kind.__name__, args=args):
                    error = kind(*args)
                    self.assertIs(type(error), kind)
                    self.assertEqual(error.args, args)
                    self.assertEqual(str(error), str(Exception(*args)))
                    self.assertEqual(getattr(error, "cause", None), cause)

    def test_each_explicit_cause_preserves_text(self) -> None:
        for kind in (
            launch.SandboxError,
            launch.SandboxSetupError,
            launch.SandboxTimeout,
        ):
            for cause in CAUSES:
                error = kind(PRIVATE_TEXT, cause=cause)
                self.assertEqual(error.cause, cause)
                self.assertEqual(error.args, (PRIVATE_TEXT,))
                self.assertEqual(str(error), PRIVATE_TEXT)

    def test_constructor_refuses_near_matches_and_text_subtypes(self) -> None:
        for cause in CAUSES:
            for value in (cause + "x", "x" + cause, cause + "\n", CauseText(cause)):
                with (
                    self.subTest(value=value),
                    self.assertRaisesRegex(ValueError, "^unknown sandbox cause$"),
                ):
                    launch.SandboxError("INVENTED-text", cause=value)

    @given(
        st.one_of(
            st.text().filter(lambda text: text not in CAUSES),
            st.none(),
            st.integers(),
            st.lists(st.text()),
        )
    )
    def test_constructor_refuses_unknown_or_nontext_cause(self, cause: object) -> None:
        for kind in (
            launch.SandboxError,
            launch.SandboxSetupError,
            launch.SandboxTimeout,
        ):
            with self.assertRaisesRegex(ValueError, "^unknown sandbox cause$"):
                kind("INVENTED-text", cause=cause)

    def test_missing_extension_folder(self) -> None:
        with tempfile_tree() as tree:
            tree.extensions.rename(tree.base / "INVENTED-held-extensions")
            error = self.assert_cause(
                lambda: tree.open("build-release"),
                "sandbox_prerequisite_missing",
                f"mount source is missing or of the wrong kind: {tree.extensions}",
            )
            self.assertIs(type(error), launch.SandboxError)

    def test_missing_extension_file_and_mixed_integrity_failure(self) -> None:
        with tempfile_tree() as tree:
            files = launch.extension_files(tree.layout("build-release"))
            files[0].unlink()
            with self.assertRaises(launch.SandboxError) as caught:
                tree.open("build-release")
            self.assertIn("is missing: run", str(caught.exception))
            self.assertEqual(caught.exception.cause, "sandbox_prerequisite_missing")
            files[2].write_bytes(b"INVENTED-corrupt")
            with self.assertRaises(launch.SandboxError) as mixed:
                tree.open("build-release")
            self.assertEqual(mixed.exception.cause, "sandbox_enforcement_failed")

    def test_missing_bubblewrap(self) -> None:
        with (
            tempfile_tree() as tree,
            patch.object(tables, "BWRAP", str(tree.base / "INVENTED-absent-bwrap")),
            patch("sandbox_launch.subprocess.Popen") as start,
        ):
            self.assert_cause(
                lambda: launch.run_in_sandbox(
                    "build-release", tree.layout("build-release"), COMMAND
                ),
                "sandbox_prerequisite_missing",
                f"bubblewrap is not installed at {tables.BWRAP}: install the distribution package bubblewrap",
            )
            start.assert_not_called()

    def test_overlap(self) -> None:
        with tempfile_tree() as tree:
            self.assert_cause(
                lambda: tree.refuse("extensions-equal-cache"),
                "sandbox_request_refused",
                f"mount sources overlap: {tree.cache} and {tree.cache}",
            )

    def test_mount_link_and_wrong_kind_are_requests(self) -> None:
        for kind, text in (
            ("vault-link", "mount source is or lies below a symbolic link: {vault}"),
            ("cache-file", "mount source is missing or of the wrong kind: {cache}"),
            ("scenario-nlink", "mount source has 2 hard links, expected 1: {scenario}"),
        ):
            with self.subTest(kind=kind), tempfile_tree() as tree:
                self.assert_cause(
                    partial(tree.refuse, kind),
                    "sandbox_request_refused",
                    tree.message(text),
                )

    def test_mount_check_failure_stays_enforcement(self) -> None:
        with (
            tempfile_tree() as tree,
            patch.object(launch, "FIRST_FREE_DESCRIPTOR", 10**6),
            self.assertRaises(launch.SandboxError) as caught,
        ):
            tree.open("build-release")
        self.assertEqual(caught.exception.cause, "sandbox_enforcement_failed")
        self.assertIn("a standard stream", str(caught.exception))

    def test_project_environment_and_interpreter_missing(self) -> None:
        with patch.object(sys, "prefix", sys.base_prefix):
            self.assert_cause(
                launch.current_venv,
                "sandbox_prerequisite_missing",
                "not running in the project environment: use 'uv run --locked' after 'uv sync --managed-python --all-packages --locked --group engine'",
            )
        with tempfile_tree() as tree:
            python = tree.venv / "bin/python"
            python.unlink()
            self.assert_cause(
                lambda: launch.interpreter_for(tree.venv),
                "sandbox_prerequisite_missing",
                f"{python} is not a link to a uv-managed interpreter",
            )
            python.write_text("INVENTED-regular-file")
            self.assert_cause(
                lambda: launch.interpreter_for(tree.venv),
                "sandbox_request_refused",
                f"{python} is not a link to a uv-managed interpreter",
            )

    def test_request_profile_and_program(self) -> None:
        self.assert_cause(
            lambda: launch.profile_named("INVENTED-unknown"),
            "sandbox_request_refused",
            "unknown profile: INVENTED-unknown",
        )
        profile, layout, interpreter, descriptors = golden_layout("build-release")
        self.assert_cause(
            lambda: launch.build_argv(
                profile, layout, interpreter, ["relative"], descriptors
            ),
            "sandbox_request_refused",
            "the sandboxed program must be an absolute path",
        )

    def test_profile_roles_and_relative_mount(self) -> None:
        for kind, text in (
            ("world-staging", "profile build-world takes no staging folder"),
            ("release-no-staging", "profile build-release needs a staging folder"),
            ("release-scenario", "profile build-release takes no scenario file"),
            ("world-no-scenario", "profile build-world needs a scenario file"),
            ("relative-cache", "mount source is not absolute: data/public_cache"),
        ):
            with self.subTest(kind=kind), tempfile_tree() as tree:
                self.assert_cause(
                    partial(tree.refuse, kind), "sandbox_request_refused", text
                )

    def test_interpreter_request_and_unreadable_cases(self) -> None:
        with tempfile_tree() as tree:
            python = tree.venv / "bin/python"
            python.unlink()
            python.symlink_to("relative-python")
            self.assert_cause(
                lambda: launch.interpreter_for(tree.venv),
                "sandbox_request_refused",
                f"{python} does not link to an absolute .../bin/ path",
            )
            python.unlink()
            python.symlink_to("/usr/bin/INVENTED-python")
            self.assert_cause(
                lambda: launch.interpreter_for(tree.venv),
                "sandbox_request_refused",
                "the interpreter /usr is not uv-managed: create the environment with 'uv sync --managed-python --all-packages --locked --group engine'",
            )
            with patch(
                "sandbox_launch.os.readlink",
                side_effect=PermissionError(errno.EACCES, "INVENTED-denied"),
            ):
                self.assert_cause(
                    lambda: launch.interpreter_for(tree.venv),
                    "sandbox_enforcement_failed",
                    f"{python} is not a link to a uv-managed interpreter",
                )
        with patch.object(sys, "executable", ""):
            self.assert_cause(
                lambda: launch.supervisor_command(3, (), []),
                "sandbox_prerequisite_missing",
                "the interpreter of the launcher is not known: the sandbox supervisor cannot start",
            )

    def test_mount_open_and_descriptor_read_failures(self) -> None:
        with tempfile_tree() as tree:
            with patch(
                "sandbox_launch.os.open",
                side_effect=PermissionError(errno.EACCES, "INVENTED-denied"),
            ):
                self.assert_cause(
                    lambda: launch._open_one(tree.cache, True),
                    "sandbox_enforcement_failed",
                    f"mount source cannot be opened: {tree.cache} (PermissionError)",
                )
            with patch(
                "sandbox_launch.os.readlink",
                side_effect=PermissionError(errno.EACCES, "INVENTED-denied"),
            ):
                self.assert_cause(
                    lambda: launch._open_one(tree.cache, True),
                    "sandbox_enforcement_failed",
                    f"mount source cannot be checked: {tree.cache} (PermissionError)",
                )

    def test_partial_extension_descriptors_are_a_request(self) -> None:
        profile, layout, interpreter, descriptors = golden_layout("build-release")
        del descriptors[launch.extension_files(layout)[0]]
        with self.assertRaises(launch.SandboxError) as caught:
            launch.build_argv(profile, layout, interpreter, COMMAND, descriptors)
        self.assertEqual(caught.exception.cause, "sandbox_request_refused")
        self.assertTrue(
            str(caught.exception).startswith(
                "only some extension files have a descriptor:"
            )
        )

    def test_imagery_profile_refusals(self) -> None:
        profile, layout, _, _ = golden_layout("build-release")
        root = Path("/INVENTED-imagery")
        path = root / "1995-02/2026-11-20" / ("a" * 64 + ".tar")
        valid = replace(layout, imagery_root=root, imagery=((path, "a" * 64),))
        cases = (
            (
                profile,
                replace(valid, imagery=valid.imagery * (launch.MAX_IMAGERY_FILES + 1)),
                "imagery: selected input exceeds descriptor budget",
            ),
            (
                launch.profile_named("build-world"),
                valid,
                "imagery: selected verified files required in build-release only",
            ),
            (
                profile,
                replace(valid, imagery_root=None),
                "imagery: selected verified files required in build-release only",
            ),
            (
                profile,
                replace(valid, imagery_root=layout.code_root),
                "imagery: repository overlap",
            ),
            (
                profile,
                replace(valid, cache=root),
                "imagery: role overlap",
            ),
            (
                profile,
                replace(valid, imagery=((path, "INVENTED-invalid"),)),
                "imagery: invalid selected object",
            ),
            (
                profile,
                replace(
                    valid,
                    imagery=((root / "foreign/2026-11-20" / path.name, "a" * 64),),
                ),
                "imagery: unregistered folder",
            ),
            (
                profile,
                replace(
                    valid, imagery=((path.with_name("INVENTED-mutable.tar"), "a" * 64),)
                ),
                "imagery: immutable object required",
            ),
        )
        for selected, chosen, message in cases:
            with self.subTest(message=message):
                self.assert_cause(
                    partial(launch.check_profile, selected, chosen),
                    "sandbox_request_refused",
                    message,
                )

    def test_imagery_unavailable_preserves_cause_and_hash_is_enforcement(self) -> None:
        with tempfile_tree() as tree:
            root = tree.base / "INVENTED-imagery"
            folder = root / "1995-02/2026-11-20"
            folder.mkdir(parents=True)
            body = b"INVENTED-immutable"
            digest = hashlib.sha256(body).hexdigest()
            path = folder / (digest + ".tar")
            layout = replace(
                tree.layout("build-release"),
                imagery_root=root,
                imagery=((path, digest),),
            )
            call = partial(
                launch.open_sources,
                launch.profile_named("build-release"),
                layout,
                tree.interpreter(),
            )
            self.assert_cause(
                call,
                "sandbox_prerequisite_missing",
                "imagery: selected object unavailable",
            )
            path.symlink_to(folder / "INVENTED-absent")
            self.assert_cause(
                call, "sandbox_request_refused", "imagery: invalid selected object"
            )
            path.unlink()
            path.write_bytes(b"INVENTED-corrupt")
            self.assert_cause(
                call,
                "sandbox_enforcement_failed",
                "imagery: selected object hash mismatch",
            )

    def test_setup_prefixes_from_invented_process(self) -> None:
        for prefix in launch.SETUP_PREFIXES:
            text = prefix + PRIVATE_TEXT
            process = Mock(returncode=1)
            process.communicate.return_value = ("", text + "\n")
            with (
                self.subTest(prefix=prefix),
                patch("sandbox_launch.subprocess.Popen", return_value=process),
            ):
                error = self.assert_cause(
                    lambda: launch._start(
                        launch.profile_named("build-release"), ["INVENTED-bwrap"], (), 3
                    ),
                    "sandbox_setup_failed",
                    "could not enter the sandbox build-release: " + text,
                )
            self.assertIs(type(error), launch.SandboxSetupError)

    def test_time_limit_from_invented_process(self) -> None:
        process = Mock(returncode=0)
        process.communicate.side_effect = [
            subprocess.TimeoutExpired("INVENTED-bwrap", 3),
            ("", ""),
        ]
        with patch("sandbox_launch.subprocess.Popen", return_value=process):
            error = self.assert_cause(
                lambda: launch._start(
                    launch.profile_named("build-release"), ["INVENTED-bwrap"], (), 3
                ),
                "sandbox_timeout",
                "sandbox build-release timed out after 3 s; every process of the sandbox was killed",
            )
        self.assertIs(type(error), launch.SandboxTimeout)

    def test_stalled_cleanup_keeps_timeout_class_cause(self) -> None:
        for ended in (False, True):
            process = Mock(returncode=0)
            process.communicate.side_effect = subprocess.TimeoutExpired(
                "INVENTED-bwrap", 3
            )
            with (
                self.subTest(ended=ended),
                patch("sandbox_launch.subprocess.Popen", return_value=process),
                patch.object(launch, "end_stalled", return_value=ended),
                self.assertRaises(launch.SandboxTimeout) as caught,
            ):
                launch._start(
                    launch.profile_named("build-release"), ["INVENTED-bwrap"], (), 3
                )
            self.assertEqual(caught.exception.cause, "sandbox_timeout")
            self.assertIn(
                "the supervisor's cleanup did not finish", str(caught.exception)
            )

    def test_every_raise_declares_a_closed_cause(self) -> None:
        source = ast.parse((ROOT / "scripts/sandbox_launch.py").read_text())
        found = []
        for node in ast.walk(source):
            if not isinstance(node, ast.Raise) or not isinstance(node.exc, ast.Call):
                continue
            call = node.exc
            if not isinstance(call.func, ast.Name) or call.func.id not in {
                "SandboxError",
                "SandboxSetupError",
                "SandboxTimeout",
            }:
                continue
            found.append(node.lineno)
            if call.func.id != "SandboxError":
                continue  # These two kinds carry their cause on the class.
            causes = [item.value for item in call.keywords if item.arg == "cause"]
            self.assertEqual(
                len(causes), 1, f"raise at line {node.lineno} has no cause"
            )
            expression = causes[0]
            pending = [expression]
            while pending:
                leaf = pending.pop()
                if isinstance(leaf, ast.IfExp):
                    pending.extend((leaf.body, leaf.orelse))
                    continue
                if isinstance(leaf, ast.Attribute):
                    self.assertEqual(ast.unparse(leaf), "error.cause")
                elif isinstance(leaf, ast.Constant):
                    self.assertIn(leaf.value, CAUSES)
                else:
                    self.fail(f"unclassified cause at line {node.lineno}")
        self.assertTrue(found)


class BuildCauses(WorkspaceCase):
    def refuse(self, error: launch.SandboxError) -> Refusal:
        validate = Mock()
        layouts = []

        def sandbox(profile: str, layout: launch.Layout, command: object) -> None:
            layouts.append(layout)
            (layout.vault / "INVENTED-record").write_text("INVENTED-only")
            raise error

        out, err = io.StringIO(), io.StringIO()
        with (
            patch.object(sys, "stdout", out),
            patch.object(sys, "stderr", err),
            self.assertRaises(Refusal) as caught,
        ):
            build_release(self.root, sandbox=sandbox, validate=validate)
        self.assertEqual(len(layouts), 1)
        self.assertFalse(layouts[0].vault.exists())
        stage = layouts[0].staging
        assert stage is not None
        self.assertFalse(stage.exists())
        self.assertFalse((self.root / "data/releases").exists())
        validate.assert_not_called()
        self.assertEqual(out.getvalue(), "")
        self.assertEqual(err.getvalue(), "")
        refusal = caught.exception
        self.assertEqual(refusal.code, 1)
        self.assertIsNone(refusal.__cause__)
        self.assertTrue(refusal.__suppress_context__)
        self.assertIsNone(refusal.__context__)
        self.assertNotIn(PRIVATE_TEXT, str(refusal))
        self.assertNotIn(PRIVATE_TEXT, "".join(traceback.format_exception(refusal)))
        return refusal

    def test_all_five_build_causes(self) -> None:
        for cause in sorted(CAUSES):
            with self.subTest(cause=cause):
                refusal = self.refuse(launch.SandboxError(PRIVATE_TEXT, cause=cause))
                self.assertEqual(refusal.reason, cause)
                self.assertEqual(refusal.args, (cause,))

    def test_missing_cause_defaults_to_enforcement(self) -> None:
        self.assertEqual(
            self.refuse(legacy_error()).reason, "sandbox_enforcement_failed"
        )

    def test_unknown_and_nontext_causes_default_to_enforcement(self) -> None:
        bad_causes: tuple[object, ...] = (
            "INVENTED-unknown-cause",
            "operation_failed",
            None,
            3,
            [],
            {},
            b"sandbox_timeout",
            CauseText("sandbox_timeout"),
        )
        for cause in bad_causes:
            with self.subTest(cause=cause):
                error = launch.SandboxError(PRIVATE_TEXT)
                error.cause = cause  # type: ignore[assignment]
                self.assertEqual(
                    self.refuse(error).reason, "sandbox_enforcement_failed"
                )

    @settings(deadline=None)
    @given(st.text().filter(lambda text: text not in CAUSES))
    def test_generated_unknown_causes_never_leave_the_build(self, cause: str) -> None:
        error = launch.SandboxError(PRIVATE_TEXT)
        error.cause = cause
        self.assertEqual(self.refuse(error).reason, "sandbox_enforcement_failed")

    def test_text_subtype_cause_defaults_to_enforcement(self) -> None:
        error = launch.SandboxError(PRIVATE_TEXT)
        error.cause = CauseText("sandbox_timeout")
        self.assertEqual(self.refuse(error).reason, "sandbox_enforcement_failed")

    def test_command_outputs_only_code_and_no_exception_chain(self) -> None:
        for cause in sorted(CAUSES):
            out, err = io.StringIO(), io.StringIO()

            def build(root: Path, selected: str = cause) -> Path:
                return build_release(
                    root,
                    sandbox=Mock(
                        side_effect=launch.SandboxError(PRIVATE_TEXT, cause=selected)
                    ),
                    validate=Mock(),
                )

            with (
                self.subTest(cause=cause),
                patch.object(build_command, "build_release", build),
                patch.object(sys, "stdout", out),
                patch.object(sys, "stderr", err),
            ):
                status = build_command.run(self.root, {}, [])
            self.assertEqual(status, 1)
            self.assertIn(cause, out.getvalue() + err.getvalue())
            for part in PRIVATE_TEXT.split("/"):
                if part:
                    self.assertNotIn(part, out.getvalue() + err.getvalue())
            self.assertFalse((self.root / "data/releases").exists())
