"""Mount policy and the blocking enforcement command."""

from __future__ import annotations

import io
import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any, Literal
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import sandbox_golden as golden
import sandbox_support as support
from test_sandbox_argv import COMMAND, golden_layout

import sandbox_check
import sandbox_launch as launch
import sandbox_policy
import sandbox_profiles as tables
import world_inputs


def _streams(argv: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with patch.object(sys, "stdout", out), patch.object(sys, "stderr", err):
        status = sandbox_check.main(argv)
    return status, out.getvalue(), err.getvalue()


class EnforcementRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        support.require_environment(cls)
        support.require_engine(cls)

    def test_check_enforcement_reports_policy_and_blocks_failure(self) -> None:
        seen: list[tuple[str, launch.SandboxResult]] = []
        commands: list[list[str]] = []
        real = launch.run_in_sandbox
        real_run = subprocess.run

        def wrapped_run(
            argv: Sequence[str],
            *,
            env: Mapping[str, str],
            capture_output: bool,
            text: Literal[True],
            check: bool,
        ) -> subprocess.CompletedProcess[str]:
            commands.append([str(part) for part in argv])
            return real_run(
                list(argv),
                env=dict(env),
                capture_output=capture_output,
                text=text,
                check=check,
            )

        def wrapped(
            name: str,
            layout: launch.Layout,
            command: Sequence[str],
            *,
            timeout: float = tables.TIMEOUT_SECONDS,
            venv: Path | None = None,
        ) -> launch.SandboxResult:
            result = real(name, layout, command, timeout=timeout, venv=venv)
            seen.append((name, result))
            return result

        with (
            patch.object(launch, "run_in_sandbox", wrapped),
            patch.object(
                support.exposed(sandbox_check, "subprocess"), "run", wrapped_run
            ),
        ):
            status, out, err = _streams(["check-enforcement"])
        self.assertEqual((status, err), (0, ""))
        lines = out.splitlines()
        self.assertRegex(lines[0], r"version: bubblewrap [0-9]+\.[0-9]+\.[0-9]+")
        self.assertEqual(
            lines[1:],
            [
                "outside: OK",
                "profile build-world sentinel: OK",
                "profile build-world mounts: OK",
                "profile build-release sentinel: OK",
                "profile build-release mounts: OK",
                "extensions: OK",
                "sandbox enforcement: OK",
            ],
        )
        self.assertNotIn("FAIL", out)
        self.assertTrue(any("--version" in command for command in commands))
        self.assertTrue(
            any(
                "read_outside" in command and "tcp_loopback" in command
                for command in commands
            )
        )
        self.assertEqual(
            [name for name, _result in seen],
            ["build-world", "build-release", "build-world"],
        )
        for _name, result in seen[:2]:
            self.assertIn("read_outside error FileNotFoundError ENOENT", result.stdout)
            self.assertIn(
                "tcp_loopback error ConnectionRefusedError ECONNREFUSED", result.stdout
            )
            self.assertIn(
                "unix_abstract error ConnectionRefusedError ECONNREFUSED",
                result.stdout,
            )
        self.assertIn("LOAD spatial ok", seen[2][1].stdout)

        real_argv = launch.build_argv

        def drop_net(
            profile: tables.Profile,
            layout: launch.Layout,
            interpreter: launch.Interpreter,
            command: Sequence[str],
            descriptors: Mapping[Path, int],
            world_members: Mapping[str, int] | None = None,
            world_channels: Mapping[str, int] | None = None,
        ) -> list[str]:
            built = real_argv(
                profile,
                layout,
                interpreter,
                command,
                descriptors,
                world_members=world_members,
                world_channels=world_channels,
            )
            return [token for token in built if token != "--unshare-net"]

        with patch.object(launch, "build_argv", drop_net):
            failed, failed_out, failed_err = _streams(["check-enforcement"])
        self.assertEqual(failed_err, "")
        self.assertEqual(failed, 1)
        failed_lines = failed_out.splitlines()
        self.assertEqual(failed_lines[-1], "sandbox enforcement: FAILED")
        self.assertIn(
            "FAIL profile build-world mounts: network: missing, expected unshared",
            failed_lines,
        )
        self.assertIn(
            "FAIL profile build-release mounts: network: missing, expected unshared",
            failed_lines,
        )


def _item(
    profile_name: str, argv: list[str] | None = None
) -> sandbox_policy.PolicyInput:
    profile, layout, interpreter, descriptors = golden_layout(profile_name)
    if argv is None:
        argv = launch.build_argv(profile, layout, interpreter, COMMAND, descriptors)
    return sandbox_policy.PolicyInput(profile, layout, interpreter, argv)


def _replace(argv: list[str], destination: str, option: str) -> list[str]:
    index = argv.index(destination)
    found = list(argv)
    found[index - 2] = option
    return found


def _drop_option(argv: list[str], option: str, destination: str) -> list[str]:
    index = 0
    found = list(argv)
    while index < len(found) - 1:
        if found[index] == option and found[index + 1] == destination:
            del found[index : index + 2]
            return found
        index += 1
    raise AssertionError(option)


class PolicyRules(unittest.TestCase):
    def test_both_profiles_match_the_normalized_sequence(self) -> None:
        for name, golden_argv in (
            ("build-world", golden.GOLDEN_WORLD),
            ("build-release", golden.GOLDEN_RELEASE),
        ):
            item = _item(name)
            self.assertEqual(item.argv, golden_argv)
            self.assertEqual(
                sandbox_policy.normalize(item), sandbox_policy.expected_mounts(item)
            )
            self.assertEqual(sandbox_policy.judge(item).problems, ())
            for record in sandbox_policy.normalize(item):
                self.assertNotIn("/", record.role)
                self.assertNotIn("/", record.mode)

    def test_descriptors_and_temporary_paths_are_roles(self) -> None:
        profile, layout, interpreter, descriptors = golden_layout("build-world")
        renumbered = {path: 3 for path in descriptors}
        argv = launch.build_argv(profile, layout, interpreter, COMMAND, renumbered)
        item = sandbox_policy.PolicyInput(profile, layout, interpreter, argv)
        self.assertEqual(sandbox_policy.judge(item).problems, ())
        cache = Path("/tmp/eii-cache")
        vault = Path("/tmp/eii-vault")
        moved = launch.Layout(
            layout.code_root,
            cache,
            vault,
            layout.extensions,
            None,
            layout.scenario,
        )
        paths = launch.bound_paths(profile, moved, interpreter)
        numbers = {path: 10 + index for index, path in enumerate(paths)}
        moved_argv = launch.build_argv(profile, moved, interpreter, COMMAND, numbers)
        moved_item = sandbox_policy.PolicyInput(profile, moved, interpreter, moved_argv)
        self.assertEqual(sandbox_policy.judge(moved_item).problems, ())
        shown = " ".join(
            f"{record.role} {record.mode}"
            for record in sandbox_policy.normalize(moved_item)
        )
        self.assertNotIn("/tmp", shown)
        self.assertIn("public cache read-only", shown)
        self.assertIn("vault writable", shown)
        release, release_layout, release_interpreter, _descriptors = golden_layout(
            "build-release"
        )
        staged = launch.Layout(
            release_layout.code_root,
            cache,
            vault,
            release_layout.extensions,
            Path("/tmp/eii-staging"),
            None,
        )
        staged_paths = launch.bound_paths(release, staged, release_interpreter)
        staged_numbers = {path: 10 + index for index, path in enumerate(staged_paths)}
        staged_argv = launch.build_argv(
            release, staged, release_interpreter, COMMAND, staged_numbers
        )
        staged_item = sandbox_policy.PolicyInput(
            release, staged, release_interpreter, staged_argv
        )
        self.assertEqual(sandbox_policy.judge(staged_item).problems, ())
        staged_shown = " ".join(
            f"{record.role} {record.mode}"
            for record in sandbox_policy.normalize(staged_item)
        )
        self.assertNotIn("/tmp", staged_shown)
        self.assertIn("release staging writable", staged_shown)

    def test_planted_mount_mismatches_name_the_role(self) -> None:
        world = _item("build-world")
        release = _item("build-release")
        cache = str(world.layout.cache)
        extensions = str(world.layout.extensions)
        plants = [
            (
                _replace(list(world.argv), cache, "--bind-fd"),
                world,
                ["public cache: mode writable, expected read-only"],
            ),
            (
                _drop_bind(list(world.argv), cache),
                world,
                ["public cache: missing, expected read-only"],
            ),
            (
                _insert(list(world.argv), ["--ro-bind", "/w/repo", "/w/repo"]),
                world,
                ["checkout: extra path-read-only mount, expected absent"],
            ),
            (
                _drop_option(list(world.argv), "--remount-ro", extensions),
                world,
                ["extension sealing: missing, expected sealed"],
            ),
            (
                _insert(
                    list(release.argv),
                    ["--ro-bind-fd", "30", "/scenario/scenario.bin"],
                ),
                release,
                ["scenario: extra read-only mount, expected absent"],
            ),
            (
                _insert(
                    list(world.argv),
                    ["--bind-fd", "30", "/w/repo/data/releases/.staging/b1"],
                ),
                world,
                ["release staging: extra writable mount, expected absent"],
            ),
            (
                _without(list(world.argv), "--unshare-net"),
                world,
                ["network: missing, expected unshared"],
            ),
        ]
        for argv, item, want in plants:
            judged = sandbox_policy.judge(
                sandbox_policy.PolicyInput(
                    item.profile, item.layout, item.interpreter, argv
                )
            )
            self.assertEqual(list(judged.problems), want)

    def test_profile_flags_are_not_the_policy(self) -> None:
        item = _item("build-world")
        flipped = tables.Profile("build-world", staging=False, scenario=False)
        problems = sandbox_policy.judge(
            sandbox_policy.PolicyInput(
                flipped, item.layout, item.interpreter, list(item.argv)
            )
        ).problems
        self.assertEqual(
            list(problems), ["scenario: declared absent, expected present"]
        )

    def test_mount_order_is_part_of_the_policy(self) -> None:
        item = _item("build-world")
        argv = _swap_env(list(item.argv), "HOME", "PYTHONDONTWRITEBYTECODE")
        problems = sandbox_policy.judge(
            sandbox_policy.PolicyInput(
                item.profile, item.layout, item.interpreter, argv
            )
        ).problems
        self.assertEqual(
            list(problems), ["mount order: differs, expected the policy order"]
        )

    def test_parse_edges_name_the_role(self) -> None:
        item = _item("build-world")
        argv = list(item.argv)
        program = "/w/repo/.venv/bin/python"
        command_at = argv.index(program)
        home_at = argv.index("/tmp")
        wrong_home = list(argv)
        wrong_home[home_at] = "/elsewhere"
        bytecode_at = argv.index("1")
        wrong_bytecode = list(argv)
        wrong_bytecode[bytecode_at] = "0"
        path_at = argv.index("/w/repo/.venv/bin")
        wrong_path = list(argv)
        wrong_path[path_at] = "/elsewhere/bin"
        profile_at = argv.index("build-world")
        wrong_profile = list(argv)
        wrong_profile[profile_at] = "build-other"
        cache = str(item.layout.cache)
        cache_at = argv.index(cache)
        bad_fd = list(argv)
        bad_fd[cache_at - 1] = "nope"
        plants = [
            ([], ["bubblewrap: missing, expected present"]),
            (
                ["/usr/bin/other", *argv[1:]],
                ["bubblewrap: missing, expected present"],
            ),
            (argv[:command_at], ["program: missing, expected present"]),
            (
                [*argv[:command_at], "--setenv"],
                ["argument list: truncated, expected a complete operation"],
            ),
            (wrong_home, ["home: mode other, expected scratch"]),
            (wrong_bytecode, ["bytecode: mode other, expected off"]),
            (
                wrong_path,
                ["interpreter path: mode other, expected virtual environment"],
            ),
            (wrong_profile, ["profile name: mode other, expected build-world"]),
            (
                _insert(argv, ["--setenv", "EXTRA", "1"]),
                ["environment: extra set mount, expected absent"],
            ),
            (
                _replace_after(argv, "--chdir", "/elsewhere"),
                ["working directory: mode other, expected scratch"],
            ),
            (
                _drop_option(argv, "--remount-ro", "/"),
                ["root sealing: missing, expected sealed"],
            ),
            (bad_fd, ["public cache: mode other, expected read-only"]),
            (
                _insert(argv, ["--proc", "/proc"]),
                ["proc: extra mounted mount, expected absent"],
            ),
            (
                _insert(argv, ["--perms", "755"]),
                ["unrecognised operation: extra --perms mount, expected absent"],
            ),
            (
                _insert(argv, ["--not-a-real-option"]),
                [
                    "unrecognised operation: extra --not-a-real-option mount, expected absent"
                ],
            ),
            (
                _insert(
                    argv, ["--ro-bind", "/w/repo/product/src", "/w/repo/product/src"]
                ),
                ["checkout: extra path-read-only mount, expected absent"],
            ),
            (
                _insert(argv, ["--ro-bind-fd", "30", cache]),
                ["public cache: extra read-only mount, expected absent"],
            ),
            (
                _replace_after(argv, "--symlink", "elsewhere"),
                ["loader link: mode other, expected symlink"],
            ),
            (
                _replace_before(
                    argv, "/w/py/cpython-3.14-linux-x86_64-gnu", "elsewhere"
                ),
                ["interpreter alias: mode other, expected symlink"],
            ),
            (
                _insert(
                    argv,
                    [
                        "--ro-bind-fd",
                        "30",
                        "/w/repo/data/engine_extensions/v2.0.0/linux_amd64/nested/h3.duckdb_extension",
                    ],
                ),
                ["unrecognised: extra read-only mount, expected absent"],
            ),
        ]
        for planted, want in plants:
            judged = sandbox_policy.judge(
                sandbox_policy.PolicyInput(
                    item.profile, item.layout, item.interpreter, planted
                )
            )
            self.assertEqual(list(judged.problems), want, planted[:4])
        kept = [*argv[:command_at], "--", *argv[command_at:]]
        self.assertEqual(
            sandbox_policy.judge(
                sandbox_policy.PolicyInput(
                    item.profile, item.layout, item.interpreter, kept
                )
            ).problems,
            (),
        )
        release = _item("build-release")
        declared = tables.Profile("build-release", staging=True, scenario=True)
        problems = sandbox_policy.judge(
            sandbox_policy.PolicyInput(
                declared, release.layout, release.interpreter, list(release.argv)
            )
        ).problems
        self.assertEqual(
            list(problems), ["scenario: declared present, expected absent"]
        )
        unknown = tables.Profile("build-other", staging=False, scenario=False)
        unknown_problems = sandbox_policy.judge(
            sandbox_policy.PolicyInput(unknown, item.layout, item.interpreter, argv)
        ).problems
        self.assertEqual(
            list(unknown_problems)[:1],
            ["profile: extra build-other mount, expected absent"],
        )

    def test_unopenable_layout_is_a_mount_failure(self) -> None:
        layout = launch.Layout(
            Path("/missing/code"),
            Path("/missing/cache"),
            Path("/missing/vault"),
            Path("/missing/extensions"),
            None,
            Path("/missing/scenario"),
        )
        component = sandbox_check.mount_component("build-world", layout)
        self.assertTrue(component.problems)
        item = _item("build-world")

        def boom(*_args: object, **_kwargs: object) -> list[str]:
            raise launch.SandboxError("boom")

        with (
            patch.object(launch, "open_sources", lambda *_args, **_kwargs: {}),
            patch.object(launch, "build_argv", boom),
        ):
            failed = sandbox_check.mount_component(
                "build-world",
                launch.Layout(
                    item.layout.code_root,
                    item.layout.cache,
                    item.layout.vault,
                    item.layout.extensions,
                    None,
                    item.layout.scenario,
                ),
            )
        self.assertEqual(failed.problems, ("boom",))

    def test_policy_starts_no_process(self) -> None:
        text = Path(sandbox_policy.__file__).read_text(encoding="utf-8")
        self.assertNotIn("subprocess", text)
        self.assertNotIn("run_in_sandbox", text)
        self.assertNotIn("Popen", text)
        item = _item("build-release")
        self.assertEqual(sandbox_policy.judge(item).problems, ())


def _drop_bind(argv: list[str], destination: str) -> list[str]:
    index = argv.index(destination)
    found = list(argv)
    del found[index - 2 : index + 1]
    return found


def _insert(argv: list[str], tokens: list[str]) -> list[str]:
    index = argv.index("--chdir")
    return [*argv[:index], *tokens, *argv[index:]]


def _without(argv: list[str], token: str) -> list[str]:
    found = list(argv)
    found.remove(token)
    return found


def _replace_before(argv: list[str], destination: str, value: str) -> list[str]:
    found = list(argv)
    found[found.index(destination) - 1] = value
    return found


def _replace_after(argv: list[str], option: str, value: str) -> list[str]:
    found = list(argv)
    found[found.index(option) + 1] = value
    return found


def _swap_env(argv: list[str], left: str, right: str) -> list[str]:
    found = list(argv)
    left_at = found.index(left) - 1
    right_at = found.index(right) - 1
    left_tokens = found[left_at : left_at + 3]
    right_tokens = found[right_at : right_at + 3]
    found[left_at : left_at + 3] = right_tokens
    found[right_at : right_at + 3] = left_tokens
    return found


class _RecordEnv(dict[str, str]):
    """Environment that records every lookup of a name."""

    def __init__(self, initial: Mapping[str, str]) -> None:
        super().__init__(initial)
        self.lookups: list[str] = []

    def __getitem__(self, key: str) -> str:
        self.lookups.append(key)
        return super().__getitem__(key)

    def get(self, key: str, default: str | None = None) -> str | None:  # type: ignore[override]
        self.lookups.append(key)
        return super().get(key, default)

    def __contains__(self, key: object) -> bool:
        if isinstance(key, str):
            self.lookups.append(key)
        return super().__contains__(key)


def _outside_folder() -> tempfile.TemporaryDirectory[str]:
    return tempfile.TemporaryDirectory(prefix="invented-calib-")


def _refusal(
    caught: BaseException,
) -> tuple[str, str, BaseException | None, BaseException | None]:
    return (
        str(caught),
        getattr(caught, "code", ""),
        caught.__cause__,
        caught.__context__,
    )


class WorldAdmissionRules(unittest.TestCase):
    def test_closed_tables_name_six_read_only_roles(self) -> None:
        self.assertEqual(
            tables.WORLD_MOUNT_ROLES,
            (
                ("declaration", "/calibration/declared_format.json"),
                ("companies", "/calibration/companies.csv"),
                ("workforce", "/calibration/workforce.csv"),
                ("nationality_mix", "/calibration/nationality_mix.csv"),
                ("gender_mix", "/calibration/gender_mix.csv"),
                ("salary_spread", "/calibration/salary_spread.csv"),
            ),
        )
        self.assertEqual(tables.WORLD_CHANNEL_OUT, 64)
        self.assertEqual(tables.WORLD_CHANNEL_IN, 65)
        self.assertEqual(tables.WORLD_SETTING, "EII_CALIBRATION_TABLE")

    def test_admit_refuses_another_operation_before_the_setting(self) -> None:
        env = _RecordEnv({tables.WORLD_SETTING: "/invented-not-looked-up"})
        opened: list[object] = []
        real_open = os.open

        def record_open(*args: object, **kwargs: object) -> int:
            opened.append(args[0] if args else kwargs.get("path"))
            return real_open(*args, **kwargs)  # type: ignore[arg-type]

        with patch.object(os, "open", record_open):
            with self.assertRaises(world_inputs.WorldInputError) as caught:
                world_inputs.admit("build-release", env)
        text, code, cause, context = _refusal(caught.exception)
        self.assertEqual(text, "EII_CALIBRATION_TABLE: WORLD_INPUT_OPERATION")
        self.assertEqual(code, "WORLD_INPUT_OPERATION")
        self.assertIsNone(cause)
        self.assertIsNone(context)
        self.assertEqual(env.lookups, [])
        self.assertEqual(opened, [])

    def test_admit_refuses_each_check_command_as_an_operation(self) -> None:
        env = _RecordEnv({tables.WORLD_SETTING: "/invented-not-looked-up"})
        for operation in ("check", "check-extensions", "check-enforcement"):
            env.lookups.clear()
            with self.assertRaises(world_inputs.WorldInputError) as caught:
                world_inputs.admit(operation, env)
            self.assertEqual(
                str(caught.exception), "EII_CALIBRATION_TABLE: WORLD_INPUT_OPERATION"
            )
            self.assertEqual(env.lookups, [])

    def test_admit_refuses_each_setting_fault_alone(self) -> None:
        with _outside_folder() as raw:
            folder = Path(raw)
            nested = folder / "nested"
            nested.mkdir()
            cases = {
                "absent": {},
                "empty": {tables.WORLD_SETTING: ""},
                "relative": {tables.WORLD_SETTING: "invented-relative-set"},
                "dotdot": {tables.WORLD_SETTING: str(folder / ".." / folder.name)},
                "missing": {tables.WORLD_SETTING: str(folder / "no-such-folder")},
                "file": {tables.WORLD_SETTING: str(folder / "not-a-folder")},
                "inside": {tables.WORLD_SETTING: str(support.ROOT)},
            }
            (folder / "not-a-folder").write_text("invented\n", encoding="utf-8")
            for label, mapping in cases.items():
                env = _RecordEnv(mapping)
                with self.subTest(label=label):
                    with self.assertRaises(world_inputs.WorldInputError) as caught:
                        world_inputs.admit("build-world", env)
                    self.assertEqual(
                        str(caught.exception),
                        "EII_CALIBRATION_TABLE: WORLD_INPUT_SETTING",
                    )
                    self.assertEqual(caught.exception.code, "WORLD_INPUT_SETTING")
                    self.assertEqual(env.lookups, [tables.WORLD_SETTING])
                    self.assertNotIn(str(folder), str(caught.exception))

    def test_no_folder_below_the_repository_is_admitted(self) -> None:
        with _outside_folder() as raw:
            root = Path(raw) / "invented-repository"
            with patch("sandbox_launch.ROOT", root):
                for name in (".overnight/set", "data/set", "set"):
                    inside = root / name
                    inside.mkdir(parents=True)
                    with self.subTest(name=name):
                        env = _RecordEnv({tables.WORLD_SETTING: str(inside)})
                        with self.assertRaises(world_inputs.WorldInputError) as caught:
                            world_inputs.admit("build-world", env)
                        self.assertEqual(caught.exception.code, "WORLD_INPUT_SETTING")

    def test_no_folder_above_the_repository_is_admitted(self) -> None:
        with _outside_folder() as raw:
            above = Path(raw) / "invented-above"
            root = above / "invented-between" / "invented-repository"
            root.mkdir(parents=True)
            with patch("sandbox_launch.ROOT", root):
                for folder in (root.parent, above):
                    with self.subTest(folder=folder.name):
                        env = _RecordEnv({tables.WORLD_SETTING: str(folder)})
                        with self.assertRaises(world_inputs.WorldInputError) as caught:
                            world_inputs.admit("build-world", env)
                        self.assertEqual(caught.exception.code, "WORLD_INPUT_SETTING")

    def test_a_role_or_a_name_twice_in_the_answer_is_refused(self) -> None:
        first = [["companies", "companies.csv"], ["workforce", "workforce.csv"]]
        one = ["nationality_mix", "invented-one.csv"]
        cases = {
            "a role with two names": ["nationality_mix", "invented-two.csv"],
            "a name under two roles": ["salary_spread", "invented-one.csv"],
        }
        digest = "a" * 64
        for label, second in {"neither": None, **cases}.items():
            members = [*first, one, *([] if second is None else [second])]
            payload = json.dumps({"digest": digest, "members": members}).encode()
            with self.subTest(label=label):
                if second is None:
                    expected = (digest, [(role, name) for role, name in members])
                    self.assertEqual(world_inputs._parse_step_one(payload), expected)
                    continue
                with self.assertRaises(world_inputs.WorldInputError) as caught:
                    world_inputs._parse_step_one(payload)
                self.assertEqual(caught.exception.code, "WORLD_INPUT_MEMBER")
                self.assertIsNone(caught.exception.__context__)

    def test_a_seen_object_and_another_device_are_each_refused(self) -> None:
        with _outside_folder() as raw:
            folder = Path(raw)
            (folder / "companies.csv").write_text("invented\n", encoding="utf-8")
            member = os.open(folder / "companies.csv", os.O_PATH | os.O_CLOEXEC)
            self.addCleanup(os.close, member)
            own = os.stat(folder)
            status = os.fstat(member)
            values = list(own)
            values[stat.ST_DEV] += 1
            identity = (status.st_dev, status.st_ino)
            seen: set[tuple[int, int]] = set()
            world_inputs._judge_member(member, folder, own, "companies.csv", seen)
            self.assertEqual(seen, {identity})
            cases: dict[str, tuple[os.stat_result, set[tuple[int, int]]]] = {
                "the same object once more": (own, {identity}),
                "another device": (os.stat_result(values), set()),
            }
            for label, (place, before) in cases.items():
                with self.subTest(label=label):
                    with self.assertRaises(world_inputs.WorldInputError) as caught:
                        world_inputs._judge_member(
                            member, folder, place, "companies.csv", before
                        )
                    self.assertEqual(caught.exception.code, "WORLD_INPUT_ALIAS")

    def test_a_refused_answer_keeps_no_byte_of_it(self) -> None:
        cases = (
            (world_inputs._parse_step_one, b'{"digest": "invented-name.csv'),
            (world_inputs._parse_step_one, b'{"code": "digest", "code": "digest"}'),
            (world_inputs._parse_step_one, b"invented-name.csv\xff"),
            (world_inputs._parse_step_two, b"invented-name.csv\xff"),
        )
        for parse, payload in cases:
            with self.subTest(parse=parse.__name__, payload=payload):
                with self.assertRaises(world_inputs.WorldAnswerError) as caught:
                    parse(payload)
                self.assertEqual(str(caught.exception), world_inputs.ANSWER_REFUSED)
                self.assertIsNone(caught.exception.__cause__)
                self.assertIsNone(caught.exception.__context__)

    def test_whatever_step_one_leaves_refuses_and_is_removed(self) -> None:
        def leave_file(scratch: Path) -> None:
            (scratch / "invented-left").write_text("invented\n", encoding="utf-8")

        def leave_nested(scratch: Path) -> None:
            (scratch / "invented-left" / "deeper").mkdir(parents=True)

        def leave_closed(scratch: Path) -> None:
            closed = scratch / "invented-left"
            (closed / "deeper").mkdir(parents=True)
            closed.chmod(0)

        def leave_link(scratch: Path) -> None:
            (scratch / "invented-left").symlink_to(scratch.parent / "kept")

        for leave in (leave_file, leave_nested, leave_closed, leave_link):
            with self.subTest(leave=leave.__name__), _outside_folder() as raw:
                base = Path(raw)
                for name in ("set", "temporary", "temporary/kept"):
                    (base / name).mkdir()
                kept = base / "temporary" / "kept" / "file"
                kept.write_text("invented\n", encoding="utf-8")
                (base / "set" / tables.WORLD_DECLARATION_NAME).write_text(
                    "{}\n", encoding="utf-8"
                )

                def step(
                    _profile: str,
                    layout: launch.Layout,
                    _command: Sequence[str],
                    *,
                    timeout: float,
                    world_members: Mapping[str, int],
                    world_channels: Mapping[str, int],
                    leave: Callable[[Path], None] = leave,
                ) -> None:
                    leave(layout.vault)
                    os.write(world_channels["out"], b'{"code": "digest"}')

                with (
                    patch.object(tempfile, "tempdir", str(base / "temporary")),
                    patch.object(launch, "run_in_sandbox", step),
                    self.assertRaises(world_inputs.WorldInputError) as caught,
                ):
                    world_inputs.run_world_steps(
                        "build-world",
                        {tables.WORLD_SETTING: str(base / "set")},
                        golden_layout("build-world")[1],
                        [],
                        [],
                        1.0,
                    )
                self.assertEqual(caught.exception.code, world_inputs.STEP_ONE_WROTE)
                self.assertIsNone(caught.exception.__context__)
                self.assertEqual(
                    [entry.name for entry in (base / "temporary").iterdir()], ["kept"]
                )
                self.assertTrue(kept.is_file())

    def _steps_that_end_with(self, *exits: int) -> tuple[list[int], str]:
        """Run both steps, each with its good answer and then its exit."""
        ran: list[int] = []

        def step(
            _profile: str,
            _layout: launch.Layout,
            _command: Sequence[str],
            *,
            timeout: float,
            world_members: Mapping[str, int],
            world_channels: Mapping[str, int],
        ) -> launch.SandboxResult:
            pairs = b'[["companies", "companies.csv"], ["workforce", "workforce.csv"]]'
            first = b'{"digest": "%s", "members": %s}' % (b"a" * 64, pairs)
            os.write(world_channels["out"], b"passed" if ran else first)
            ran.append(exits[len(ran)])
            return launch.SandboxResult(ran[-1], "", "")

        with _outside_folder() as raw:
            names = (tables.WORLD_DECLARATION_NAME, "companies.csv", "workforce.csv")
            for name in names:
                (Path(raw) / name).write_text("invented\n", encoding="utf-8")
            with patch.object(launch, "run_in_sandbox", step):
                try:
                    code = world_inputs.run_world_steps(
                        "build-world",
                        {tables.WORLD_SETTING: raw},
                        golden_layout("build-world")[1],
                        [],
                        [],
                        1.0,
                    ).code
                except world_inputs.WorldAnswerError as error:
                    self.assertIsNone(error.__context__)
                    code = str(error)
        return ran, code

    def test_a_first_step_that_fails_after_its_answer_is_refused(self) -> None:
        self.assertEqual(self._steps_that_end_with(0, 0), ([0, 0], "passed"))
        for status in (1, -9):
            with self.subTest(status=status):
                self.assertEqual(
                    self._steps_that_end_with(status, 0),
                    ([status], world_inputs.ANSWER_REFUSED),
                )

    def test_a_second_step_that_fails_after_passed_is_refused(self) -> None:
        self.assertEqual(self._steps_that_end_with(0, 0), ([0, 0], "passed"))
        for status in (1, -9):
            with self.subTest(status=status):
                self.assertEqual(
                    self._steps_that_end_with(0, status),
                    ([0, status], world_inputs.ANSWER_REFUSED),
                )

    def test_retired_settings_alone_are_a_setting_refusal(self) -> None:
        with _outside_folder() as raw:
            env = _RecordEnv(
                {
                    "EII_NATIONALITY_GROUPS_FILE": raw,
                    "EII_CALIBRATION_FORMAT": raw,
                }
            )
            with self.assertRaises(world_inputs.WorldInputError) as caught:
                world_inputs.admit("build-world", env)
            self.assertEqual(
                str(caught.exception), "EII_CALIBRATION_TABLE: WORLD_INPUT_SETTING"
            )
            self.assertEqual(env.lookups, [tables.WORLD_SETTING])
            self.assertNotIn("EII_NATIONALITY_GROUPS_FILE", env.lookups)
            self.assertNotIn("EII_CALIBRATION_FORMAT", env.lookups)

    def test_admit_returns_an_absolute_folder_outside_the_repository(self) -> None:
        with _outside_folder() as raw:
            env = _RecordEnv({tables.WORLD_SETTING: raw})
            found = world_inputs.admit("build-world", env)
            self.assertEqual(found, Path(raw))
            self.assertEqual(env.lookups, [tables.WORLD_SETTING])

    def test_check_member_refuses_each_name_fault_alone(self) -> None:
        faults = (
            ("unknown_role", "companies.csv", "read-only"),
            ("companies", "companies.csv/extra", "read-only"),
            ("companies", "compan ies.csv", "read-only"),
            ("nationality_mix", "companies.csv", "read-only"),
            ("nationality_mix", "workforce.csv", "read-only"),
            ("salary_spread", "declared_format.json", "read-only"),
            ("nationality_mix", "sub/nations.csv", "read-only"),
            ("gender_mix", "gender_mix.txt", "read-only"),
            ("companies", "companies.CSV", "read-only"),
        )
        for role, name, mode in faults:
            with self.subTest(role=role, name=name):
                with self.assertRaises(world_inputs.WorldInputError) as caught:
                    world_inputs.check_member(role, name, mode)
                self.assertEqual(
                    str(caught.exception), "EII_CALIBRATION_TABLE: WORLD_INPUT_MEMBER"
                )
                self.assertNotIn(name, str(caught.exception))
                self.assertEqual(str(caught.exception).count(":"), 1)

    def test_check_member_refuses_a_writable_mode(self) -> None:
        with self.assertRaises(world_inputs.WorldInputError) as caught:
            world_inputs.check_member("companies", "companies.csv", "writable")
        self.assertEqual(
            str(caught.exception), "EII_CALIBRATION_TABLE: WORLD_INPUT_MODE"
        )

    def test_check_member_runs_before_any_open(self) -> None:
        opened: list[object] = []
        real_open = os.open

        def record_open(*args: object, **kwargs: object) -> int:
            opened.append(args[0] if args else None)
            return real_open(*args, **kwargs)  # type: ignore[arg-type]

        with patch.object(os, "open", record_open):
            with self.assertRaises(world_inputs.WorldInputError) as caught:
                world_inputs.check_member("companies", "bad/name.csv", "read-only")
        self.assertEqual(
            str(caught.exception), "EII_CALIBRATION_TABLE: WORLD_INPUT_MEMBER"
        )
        self.assertEqual(opened, [])

    def test_a_member_with_a_wrong_role_or_name_is_never_opened(self) -> None:
        with _outside_folder() as raw:
            folder = Path(raw)
            (folder / "sub").mkdir()
            for name in ("companies.csv", "sub/nations.csv"):
                (folder / name).write_text("invented\n", encoding="utf-8")
            folder_fd, folder_status = world_inputs._open_folder(folder)
            opened: list[object] = []
            real_open = os.open

            def record_open(*args: object, **kwargs: object) -> int:
                opened.append(args[0])
                return real_open(*args, **kwargs)  # type: ignore[arg-type]

            def open_member(role: str, name: str) -> int | None:
                return world_inputs._open_member(
                    folder_fd,
                    folder,
                    folder_status,
                    role,
                    name,
                    set(),
                    absent_ok=False,
                )

            try:
                with patch.object(os, "open", record_open):
                    for role, name in (
                        ("unlisted_role", "companies.csv"),
                        ("nationality_mix", "sub/nations.csv"),
                        ("companies", "sub/nations.csv"),
                    ):
                        with self.subTest(role=role):
                            with self.assertRaises(
                                world_inputs.WorldInputError
                            ) as caught:
                                open_member(role, name)
                            code = caught.exception.code
                            self.assertEqual(code, "WORLD_INPUT_MEMBER")
                            self.assertEqual(opened, [])
                    found = open_member("companies", "companies.csv")
                    assert found is not None
                    os.close(found)
                    self.assertEqual(opened, ["companies.csv"])
            finally:
                os.close(folder_fd)

    def test_check_member_accepts_the_fixed_and_further_names(self) -> None:
        world_inputs.check_member("declaration", "declared_format.json", "read-only")
        world_inputs.check_member("companies", "companies.csv", "read-only")
        world_inputs.check_member("workforce", "workforce.csv", "read-only")
        world_inputs.check_member(
            "nationality_mix", "invented_nations.csv", "read-only"
        )
        world_inputs.check_member("gender_mix", "invented_gender.csv", "read-only")
        world_inputs.check_member("salary_spread", "invented_salary.csv", "read-only")

    def test_error_holds_neither_folder_nor_system_text(self) -> None:
        with _outside_folder() as raw:
            invented = str(Path(raw) / "invented-missing-folder")
            env = {tables.WORLD_SETTING: invented}
            with self.assertRaises(world_inputs.WorldInputError) as caught:
                world_inputs.admit("build-world", env)
            error = caught.exception
            blob = " ".join(
                [
                    str(error),
                    repr(error),
                    repr(error.args),
                    repr(getattr(error, "__dict__", {})),
                    repr(error.__cause__),
                    repr(error.__context__),
                ]
            )
            self.assertEqual(str(error), "EII_CALIBRATION_TABLE: WORLD_INPUT_SETTING")
            self.assertNotIn(invented, blob)
            self.assertNotIn("invented-missing-folder", blob)
            self.assertNotIn("No such file", blob)
            self.assertIsNone(error.__cause__)
            self.assertIsNone(error.__context__)


class WorldPolicyLists(unittest.TestCase):
    def _world_argv(
        self, members: dict[str, int], channels: dict[str, int] | None = None
    ) -> tuple[sandbox_policy.PolicyInput, list[str]]:
        profile, layout, interpreter, descriptors = golden_layout("build-world")
        if tables.WORLD_TABLE_ROLE in members:
            for number, (relative, _place) in enumerate(tables.WORLD_PUBLIC_FILES, 60):
                descriptors[layout.code_root / relative] = number
        argv = launch.build_argv(
            profile,
            layout,
            interpreter,
            COMMAND,
            descriptors,
            world_members=members,
            world_channels=channels or {},
        )
        return sandbox_policy.PolicyInput(profile, layout, interpreter, argv), argv

    def test_policy_accepts_nothing_declaration_alone_and_full_sets(self) -> None:
        item = _item("build-world")
        self.assertEqual(sandbox_policy.judge(item).problems, ())
        declaration, argv = self._world_argv({"declaration": 40})
        self.assertEqual(sandbox_policy.judge(declaration).problems, ())
        self.assertIn("/calibration/declared_format.json", argv)
        self.assertNotIn("/calibration/companies.csv", argv)
        full, full_argv = self._world_argv(
            {
                "declaration": 40,
                "companies": 41,
                "workforce": 42,
                "nationality_mix": 43,
                "gender_mix": 44,
                "salary_spread": 45,
            }
        )
        self.assertEqual(sandbox_policy.judge(full).problems, ())
        places = [
            "/calibration/declared_format.json",
            "/calibration/companies.csv",
            "/calibration/workforce.csv",
            "/calibration/nationality_mix.csv",
            "/calibration/gender_mix.csv",
            "/calibration/salary_spread.csv",
        ]
        positions = [full_argv.index(place) for place in places]
        self.assertEqual(positions, sorted(positions))
        without_gender, _ = self._world_argv(
            {
                "declaration": 40,
                "companies": 41,
                "workforce": 42,
                "salary_spread": 45,
            }
        )
        self.assertEqual(sandbox_policy.judge(without_gender).problems, ())

    def test_policy_refuses_a_writable_member(self) -> None:
        item, argv = self._world_argv(
            {"declaration": 40, "companies": 41, "workforce": 42}
        )
        found = list(argv)
        self.assertIn("/calibration/companies.csv", found)
        index = found.index("/calibration/companies.csv")
        found[index - 2] = "--bind-fd"
        judged = sandbox_policy.judge(
            sandbox_policy.PolicyInput(
                item.profile, item.layout, item.interpreter, found
            )
        )
        self.assertTrue(judged.problems)
        self.assertTrue(
            any(
                "writable" in problem and "compan" in problem
                for problem in judged.problems
            )
        )

    def test_policy_holds_the_two_public_files_to_the_table_step(self) -> None:
        full = {"declaration": 40, "companies": 41, "workforce": 42}
        places = [place for _relative, place in tables.WORLD_PUBLIC_FILES]
        item, argv = self._world_argv(full)
        self.assertEqual(sandbox_policy.judge(item).problems, ())
        for place in places:
            self.assertEqual(argv[argv.index(place) - 2], "--ro-bind-fd")
        _, first = self._world_argv({"declaration": 40})
        self.assertFalse(set(places) & set(first))
        at = argv.index(places[0]) - 2
        writable = [*argv[:at], "--bind-fd", *argv[at + 1 :]]
        missing = [*argv[:at], *argv[at + 3 :]]
        third = _insert(list(argv), ["--ro-bind-fd", "70", "/world-public/third.csv"])
        early = _insert(list(first), ["--ro-bind-fd", "70", places[0]])
        for name, planted in (
            ("writable", writable),
            ("missing", missing),
            ("third", third),
            ("first step", early),
        ):
            with self.subTest(name):
                judged = sandbox_policy.judge(
                    sandbox_policy.PolicyInput(
                        item.profile, item.layout, item.interpreter, planted
                    )
                )
                self.assertTrue(judged.problems)
        profile, layout, interpreter, _descriptors = golden_layout("build-release")
        release = _insert(
            list(golden.GOLDEN_RELEASE), ["--ro-bind-fd", "70", places[0]]
        )
        judged = sandbox_policy.judge(
            sandbox_policy.PolicyInput(profile, layout, interpreter, release)
        )
        self.assertTrue(judged.problems)

    def test_policy_refuses_a_member_in_build_release(self) -> None:
        profile, layout, interpreter, descriptors = golden_layout("build-release")
        argv = list(golden.GOLDEN_RELEASE)
        planted = _insert(
            argv, ["--ro-bind-fd", "40", "/calibration/declared_format.json"]
        )
        judged = sandbox_policy.judge(
            sandbox_policy.PolicyInput(profile, layout, interpreter, planted)
        )
        self.assertTrue(judged.problems)
        self.assertTrue(
            any(
                "calibration" in problem or "declaration" in problem
                for problem in judged.problems
            )
        )
        del descriptors

    def test_policy_refuses_an_unknown_place_below_calibration(self) -> None:
        item, argv = self._world_argv({"declaration": 40})
        planted = _insert(
            list(argv), ["--ro-bind-fd", "46", "/calibration/unknown.csv"]
        )
        judged = sandbox_policy.judge(
            sandbox_policy.PolicyInput(
                item.profile, item.layout, item.interpreter, planted
            )
        )
        self.assertTrue(judged.problems)
        self.assertTrue(any("calibration" in problem for problem in judged.problems))

    def test_policy_refuses_a_wrong_order(self) -> None:
        item, argv = self._world_argv(
            {"declaration": 40, "companies": 41, "workforce": 42}
        )
        found = list(argv)
        self.assertIn("/calibration/companies.csv", found)
        self.assertIn("/calibration/workforce.csv", found)
        companies = found.index("/calibration/companies.csv")
        workforce = found.index("/calibration/workforce.csv")
        found[companies], found[workforce] = found[workforce], found[companies]
        found[companies - 1], found[workforce - 1] = (
            found[workforce - 1],
            found[companies - 1],
        )
        judged = sandbox_policy.judge(
            sandbox_policy.PolicyInput(
                item.profile, item.layout, item.interpreter, found
            )
        )
        self.assertTrue(judged.problems)

    def test_policy_refuses_the_first_table_without_the_declaration(self) -> None:
        item, argv = self._world_argv({"companies": 41, "workforce": 42})
        judged = sandbox_policy.judge(item)
        self.assertTrue(judged.problems)
        self.assertIn("/calibration/companies.csv", argv)

    def test_policy_places_are_not_read_from_the_profile_table(self) -> None:
        item, argv = self._world_argv({"declaration": 40})
        planted = list(argv)
        self.assertIn("/calibration/declared_format.json", planted)
        planted[planted.index("/calibration/declared_format.json")] = (
            "/calibration/moved_format.json"
        )
        with patch.object(
            tables,
            "WORLD_MOUNT_ROLES",
            (
                ("declaration", "/calibration/moved_format.json"),
                *tables.WORLD_MOUNT_ROLES[1:],
            ),
        ):
            judged = sandbox_policy.judge(
                sandbox_policy.PolicyInput(
                    item.profile, item.layout, item.interpreter, planted
                )
            )
        self.assertTrue(judged.problems)

    def test_golden_lines_stay_when_no_world_input_is_given(self) -> None:
        for name, golden_argv in (
            ("build-world", golden.GOLDEN_WORLD),
            ("build-release", golden.GOLDEN_RELEASE),
        ):
            item = _item(name)
            self.assertEqual(item.argv, golden_argv)

    def test_build_argv_refuses_world_inputs_on_release(self) -> None:
        profile, layout, interpreter, descriptors = golden_layout("build-release")
        with self.assertRaises(world_inputs.WorldInputError) as caught:
            launch.build_argv(
                profile,
                layout,
                interpreter,
                COMMAND,
                descriptors,
                world_members={"declaration": 40},
            )
        self.assertEqual(
            str(caught.exception), "EII_CALIBRATION_TABLE: WORLD_INPUT_OPERATION"
        )


class WorldDoorRemovalAndNegatives(unittest.TestCase):
    """F2 removal cases and the C3 refusals that no earlier test holds."""

    def _scratch_names(self, temporary: Path) -> list[str]:
        return sorted(
            entry.name
            for entry in temporary.iterdir()
            if entry.name.startswith("invented-world-step-")
        )

    def _run_leave(
        self,
        leave: Callable[[Path], None],
        *,
        fail_launch: bool = False,
        swap_during_removal: bool = False,
    ) -> tuple[BaseException | None, Path, Path]:
        with _outside_folder() as raw:
            base = Path(raw)
            for name in ("set", "temporary", "temporary/kept"):
                (base / name).mkdir()
            kept = base / "temporary" / "kept" / "file"
            kept.write_text("invented\n", encoding="utf-8")
            kept.chmod(0o644)
            kept_dir_mode = stat.S_IMODE((base / "temporary" / "kept").stat().st_mode)
            (base / "set" / tables.WORLD_DECLARATION_NAME).write_text(
                "{}\n", encoding="utf-8"
            )
            swapped = {"done": False}

            def step(
                _profile: str,
                layout: launch.Layout,
                _command: Sequence[str],
                *,
                timeout: float,
                world_members: Mapping[str, int],
                world_channels: Mapping[str, int],
            ) -> launch.SandboxResult:
                leave(layout.vault)
                os.write(world_channels["out"], b'{"code": "digest"}')
                if fail_launch:
                    raise launch.SandboxError("invented sandbox failure")
                return launch.SandboxResult(0, "", "")

            real_islink = os.path.islink
            real_open = os.open
            real_chmod = os.chmod
            real_fstat = os.fstat

            def swap_nested(nested: Path) -> None:
                if swapped["done"] or swapped.get("busy"):
                    return
                try:
                    status = nested.lstat()
                except OSError:
                    return
                if not stat.S_ISDIR(status.st_mode):
                    return
                swapped["busy"] = True
                for child in nested.iterdir():
                    child_status = child.lstat()
                    if stat.S_ISDIR(child_status.st_mode):
                        child.rmdir()
                    else:
                        child.unlink()
                nested.rmdir()
                nested.symlink_to(base / "temporary" / "kept")
                swapped["done"] = True
                swapped["busy"] = False

            def swapping_islink(place: str) -> bool:
                found = real_islink(place)
                if (
                    swap_during_removal
                    and Path(place).name == "invented-nested"
                    and not found
                ):
                    swap_nested(Path(place))
                return real_islink(place)

            def swapping_open(
                path: object, flags: int, *args: object, **kwargs: object
            ) -> int:
                found = real_open(path, flags, *args, **kwargs)  # type: ignore[arg-type]
                if swap_during_removal and path == "invented-nested":
                    parent = kwargs.get("dir_fd")
                    if parent is not None:
                        try:
                            raw_parent = os.readlink(f"/proc/self/fd/{parent}")
                        except OSError:
                            raw_parent = ""
                        if raw_parent:
                            swap_nested(Path(raw_parent) / "invented-nested")
                return found

            def swapping_chmod(
                path: str | Path,
                mode: int,
                *args: object,
                **kwargs: object,
            ) -> None:
                if swap_during_removal and path == "invented-nested":
                    parent = kwargs.get("dir_fd")
                    if parent is not None:
                        try:
                            raw_parent = os.readlink(f"/proc/self/fd/{parent}")
                        except OSError:
                            raw_parent = ""
                        if raw_parent:
                            swap_nested(Path(raw_parent) / "invented-nested")
                    else:
                        swap_nested(Path(path))
                if kwargs:
                    real_chmod(path, mode, **kwargs)  # type: ignore[arg-type]
                else:
                    real_chmod(path, mode)

            def swapping_fstat(descriptor: int) -> os.stat_result:
                status = real_fstat(descriptor)
                if swap_during_removal:
                    try:
                        seen = os.readlink(f"/proc/self/fd/{descriptor}")
                    except OSError:
                        seen = ""
                    if seen.endswith("/invented-nested"):
                        swap_nested(Path(seen))
                return status

            error: BaseException | None = None
            patches: list[Any] = [
                patch.object(tempfile, "tempdir", str(base / "temporary")),
                patch.object(launch, "run_in_sandbox", step),
            ]
            if swap_during_removal:
                patches.append(patch.object(os.path, "islink", swapping_islink))
                patches.append(patch.object(os, "open", swapping_open))
                patches.append(patch.object(os, "chmod", swapping_chmod))
                patches.append(patch.object(os, "fstat", swapping_fstat))
            try:
                for item in patches:
                    item.start()
                world_inputs.run_world_steps(
                    "build-world",
                    {tables.WORLD_SETTING: str(base / "set")},
                    golden_layout("build-world")[1],
                    [],
                    [],
                    1.0,
                )
            except BaseException as caught:
                error = caught
            finally:
                for item in reversed(patches):
                    item.stop()
            self.assertEqual(swapped["done"], swap_during_removal)
            leftover = self._scratch_names(base / "temporary")
            self.assertEqual(leftover, [])
            self.assertTrue(kept.is_file())
            self.assertEqual(kept.read_text(encoding="utf-8"), "invented\n")
            self.assertEqual(stat.S_IMODE(kept.stat().st_mode), 0o644)
            self.assertEqual(
                stat.S_IMODE((base / "temporary" / "kept").stat().st_mode),
                kept_dir_mode,
            )
            return error, kept, base

    def test_f2_rights_taken_off_the_root_leave_nothing(self) -> None:
        def leave(scratch: Path) -> None:
            (scratch / "invented-left").write_text("invented\n", encoding="utf-8")
            scratch.chmod(0)

        error, _kept, _base = self._run_leave(leave)
        self.assertIsInstance(error, world_inputs.WorldInputError)
        assert isinstance(error, world_inputs.WorldInputError)
        self.assertEqual(error.code, world_inputs.STEP_ONE_WROTE)

    def test_f2_rights_taken_off_a_folder_inside_leave_nothing(self) -> None:
        def leave(scratch: Path) -> None:
            nested = scratch / "invented-nested"
            nested.mkdir()
            (nested / "deeper").write_text("invented\n", encoding="utf-8")
            nested.chmod(0)

        error, _kept, _base = self._run_leave(leave)
        self.assertIsInstance(error, world_inputs.WorldInputError)
        assert isinstance(error, world_inputs.WorldInputError)
        self.assertEqual(error.code, world_inputs.STEP_ONE_WROTE)

    def test_f2_rights_taken_off_both_leave_nothing(self) -> None:
        def leave(scratch: Path) -> None:
            nested = scratch / "invented-nested"
            nested.mkdir()
            (nested / "deeper").write_text("invented\n", encoding="utf-8")
            nested.chmod(0)
            scratch.chmod(0)

        error, _kept, _base = self._run_leave(leave)
        self.assertIsInstance(error, world_inputs.WorldInputError)
        assert isinstance(error, world_inputs.WorldInputError)
        self.assertEqual(error.code, world_inputs.STEP_ONE_WROTE)

    def test_f2_a_deep_nest_leaves_nothing(self) -> None:
        def leave(scratch: Path) -> None:
            here = os.open(scratch, os.O_RDONLY | os.O_DIRECTORY)
            try:
                # More levels than the interpreter lets a function call itself.
                for _level in range(sys.getrecursionlimit() + 100):
                    os.mkdir("invented", dir_fd=here)
                    below = os.open("invented", os.O_RDONLY, dir_fd=here)
                    os.close(here)
                    here = below
                left = os.open(
                    "invented-left", os.O_WRONLY | os.O_CREAT, 0o600, dir_fd=here
                )
                os.close(left)
            finally:
                os.close(here)

        error, _kept, _base = self._run_leave(leave)
        self.assertIsInstance(error, world_inputs.WorldInputError)
        assert isinstance(error, world_inputs.WorldInputError)
        self.assertEqual(error.code, world_inputs.STEP_ONE_WROTE)

    def test_a_failed_step_keeps_its_class_and_its_closed_cause(self) -> None:
        word = "INVENTED-PRIVATE-WORD"
        cases: tuple[tuple[Exception, type[Exception], str], ...] = (
            (
                launch.SandboxError(word, cause="sandbox_request_refused"),
                launch.SandboxError,
                "sandbox_request_refused",
            ),
            (
                launch.SandboxSetupError(word, cause="sandbox_prerequisite_missing"),
                launch.SandboxSetupError,
                "sandbox_prerequisite_missing",
            ),
            (launch.SandboxTimeout(word), launch.SandboxTimeout, "sandbox_timeout"),
            (OSError(word), launch.SandboxError, "sandbox_enforcement_failed"),
        )
        layout = golden_layout("build-world")[1]
        for raised, kind, cause in cases:
            with self.subTest(kind=type(raised).__name__, cause=cause):
                with (
                    patch.object(launch, "run_in_sandbox", side_effect=raised),
                    self.assertRaises(launch.SandboxError) as caught,
                ):
                    world_inputs._run_world_step(layout, [], 1.0, {}, {})
                self.assertIs(type(caught.exception), kind)
                self.assertEqual(caught.exception.cause, cause)
                self.assertNotIn(word, repr(caught.exception))
                self.assertIsNone(caught.exception.__cause__)
                self.assertIsNone(caught.exception.__context__)

    def test_f2_a_link_out_keeps_the_target(self) -> None:
        def leave(scratch: Path) -> None:
            (scratch / "invented-link").symlink_to(scratch.parent.parent / "kept")

        error, _kept, _base = self._run_leave(leave)
        self.assertIsInstance(error, world_inputs.WorldInputError)
        assert isinstance(error, world_inputs.WorldInputError)
        self.assertEqual(error.code, world_inputs.STEP_ONE_WROTE)

    def test_f2_a_folder_swapped_for_a_link_during_removal(self) -> None:
        def leave(scratch: Path) -> None:
            nested = scratch / "invented-nested"
            nested.mkdir()
            (nested / "inside").write_text("invented\n", encoding="utf-8")

        error, _kept, _base = self._run_leave(leave, swap_during_removal=True)
        self.assertIsInstance(error, world_inputs.WorldInputError)
        assert isinstance(error, world_inputs.WorldInputError)
        self.assertEqual(error.code, world_inputs.STEP_ONE_WROTE)

    def test_a_first_step_that_opens_its_folder_shows_nobody_anything(self) -> None:
        """The place above is shared by all. The closed folder lets nobody through."""
        seen: list[tuple[int, int]] = []
        places: list[bool] = []

        def leave(written: Path) -> None:
            written.parent.parent.chmod(0o1777)
            (written / "copied").write_bytes(b"invented private bytes")
            (written / "copied").chmod(0o666)
            written.chmod(0o777)
            outer = written.parent
            info = outer.lstat()
            above = Path(tempfile.gettempdir()).resolve()
            places.append(os.path.samefile(outer.parent, above))
            places.append(outer.name.startswith(world_inputs.STEP_PREFIX))
            seen.append((stat.S_IMODE(info.st_mode), info.st_uid))

        error, _kept, _base = self._run_leave(leave)
        # First of all: the word of a refusal does not say where the step ran.
        self.assertEqual(places, [True, True])
        assert isinstance(error, world_inputs.WorldInputError)
        self.assertEqual(error.code, world_inputs.STEP_ONE_WROTE)
        self.assertEqual(seen, [(0o700, os.getuid())])

    def test_no_first_step_where_another_user_could_exchange_a_name(self) -> None:
        with _outside_folder() as raw:
            shared = Path(raw) / "shared"
            shared.mkdir()
            shared.chmod(0o777)
            for place in (shared, shared / "gone"):
                started: list[object] = []
                with (
                    self.subTest(place.name),
                    patch.object(tempfile, "tempdir", str(place)),
                    patch.object(world_inputs, "admit", return_value=Path(raw)),
                    patch.object(launch, "run_in_sandbox", started.append),
                    self.assertRaises(launch.SandboxError) as caught,
                ):
                    world_inputs.run_world_steps(
                        "build-world", {}, golden_layout("build-world")[1], [], [], 1.0
                    )
                self.assertEqual(
                    str(caught.exception), "the first world step's folder was not made"
                )
                self.assertEqual(started, [])
            self.assertEqual(list(shared.iterdir()), [])

    def test_f2_removal_after_a_launcher_failure(self) -> None:
        def leave(scratch: Path) -> None:
            (scratch / "invented-left").write_text("invented\n", encoding="utf-8")
            scratch.chmod(0)

        error, _kept, _base = self._run_leave(leave, fail_launch=True)
        self.assertIsInstance(error, launch.SandboxError)

    def test_c3_a_taken_fixed_number_refuses_the_production_call(self) -> None:
        with _outside_folder() as raw:
            folder = Path(raw)
            (folder / tables.WORLD_DECLARATION_NAME).write_text(
                "{}\n", encoding="utf-8"
            )
            held = os.open(os.devnull, os.O_RDONLY)
            try:
                os.dup2(held, tables.WORLD_CHANNEL_OUT)
                with self.assertRaises(launch.SandboxError) as caught:
                    world_inputs.run_world_steps(
                        "build-world",
                        {tables.WORLD_SETTING: str(folder)},
                        golden_layout("build-world")[1],
                        [],
                        [],
                        1.0,
                    )
                self.assertEqual(
                    str(caught.exception), "world channel descriptors are in use"
                )
            finally:
                try:
                    os.close(tables.WORLD_CHANNEL_OUT)
                except OSError:
                    pass
                os.close(held)

    def test_c3_a_removal_that_fails_refuses(self) -> None:
        with _outside_folder() as raw:
            base = Path(raw)
            (base / "set").mkdir()
            (base / "temporary").mkdir()
            (base / "set" / tables.WORLD_DECLARATION_NAME).write_text(
                "{}\n", encoding="utf-8"
            )

            def step(
                _profile: str,
                layout: launch.Layout,
                _command: Sequence[str],
                *,
                timeout: float,
                world_members: Mapping[str, int],
                world_channels: Mapping[str, int],
            ) -> launch.SandboxResult:
                os.write(world_channels["out"], b'{"code": "digest"}')
                (base / "temporary").chmod(0o555)
                return launch.SandboxResult(0, "", "")

            try:
                with (
                    patch.object(tempfile, "tempdir", str(base / "temporary")),
                    patch.object(launch, "run_in_sandbox", step),
                    self.assertRaises(launch.SandboxError) as caught,
                ):
                    world_inputs.run_world_steps(
                        "build-world",
                        {tables.WORLD_SETTING: str(base / "set")},
                        golden_layout("build-world")[1],
                        [],
                        [],
                        1.0,
                    )
                self.assertEqual(
                    str(caught.exception),
                    "the first world step's folder was not removed",
                )
                self.assertNotIn("invented-world-step-", str(caught.exception))
            finally:
                (base / "temporary").chmod(0o755)
                for leftover in (base / "temporary").iterdir():
                    leftover.chmod(0o700)
                    for child in leftover.iterdir():
                        child.unlink()
                    leftover.rmdir()

    def test_c3_answer_members_pair_and_digest_forms(self) -> None:
        digest = "a" * 64
        cases = (
            json.dumps({"digest": digest, "members": "no"}).encode(),
            json.dumps(
                {
                    "digest": digest,
                    "members": [["companies", "companies.csv", "extra"]],
                }
            ).encode(),
            json.dumps(
                {
                    "digest": 1,
                    "members": [
                        ["companies", "companies.csv"],
                        ["workforce", "workforce.csv"],
                    ],
                }
            ).encode(),
        )
        for payload in cases:
            with self.subTest(payload=payload):
                with self.assertRaises(world_inputs.WorldAnswerError) as caught:
                    world_inputs._parse_step_one(payload)
                self.assertEqual(str(caught.exception), world_inputs.ANSWER_REFUSED)

    def test_c3_a_folder_that_cannot_be_judged_after_open(self) -> None:
        with _outside_folder() as raw:
            folder = Path(raw)
            real_fstat = os.fstat
            opened: list[int] = []
            real_open = os.open

            def tracking_open(*args: object, **kwargs: object) -> int:
                found = real_open(*args, **kwargs)  # type: ignore[arg-type]
                opened.append(found)
                return found

            def failing_fstat(descriptor: int) -> os.stat_result:
                if opened and descriptor == opened[0]:
                    raise OSError("invented fstat failure")
                return real_fstat(descriptor)

            with (
                patch.object(os, "open", tracking_open),
                patch.object(os, "fstat", failing_fstat),
                self.assertRaises(world_inputs.WorldInputError) as caught,
            ):
                world_inputs._open_folder(folder)
            self.assertEqual(caught.exception.code, "WORLD_INPUT_SETTING")
            self.assertEqual(
                str(caught.exception), "EII_CALIBRATION_TABLE: WORLD_INPUT_SETTING"
            )
