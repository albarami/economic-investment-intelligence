"""Sentinel reads and network attempts inside both profiles."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import os
from unittest.mock import patch

import sandbox_support as support

import sandbox_check
import sandbox_launch as launch
import sandbox_profiles as tables
import world_inputs

pytestmark = pytest.mark.sandbox


class SentinelRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        support.require_environment(cls)

    def test_both_profiles_block_read_and_network(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            sandbox_check.listeners() as (port, abstract),
        ):
            fx = support.make_fixture(tmp)
            config = support.probe_config(fx, port, abstract, hidden=[])
            outside = support.run_outside(
                fx, config, ["read_outside", "tcp_loopback", "unix_abstract"]
            )
            self.assertEqual(
                outside, ["read_outside ok", "tcp_loopback ok", "unix_abstract ok"]
            )
            for profile in ("build-world", "build-release"):
                support.assert_inside(
                    self, support.run_inside(profile, fx, config, support.ATTEMPTS)
                )
            self.assertEqual(
                sorted(path.name for path in fx.outside.iterdir()), ["sentinel.txt"]
            )
            self.assertEqual(
                (fx.outside / "sentinel.txt").read_text(encoding="utf-8"), "sentinel\n"
            )

    def test_repository_secrets_are_not_mounted(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            sandbox_check.listeners() as (port, abstract),
        ):
            fx = support.make_fixture(tmp)
            link = fx.root / "data" / "public_cache" / "outside-link"
            link.symlink_to(fx.outside / "sentinel.txt")
            hidden = [str(path) for path in fx.hidden] + [str(link)]
            config = support.probe_config(fx, port, abstract, hidden=hidden)
            outside = support.run_outside(fx, config, ["hidden"])
            self.assertEqual(outside, [f"hidden {index} ok" for index in range(5)])
            expected = [
                f"hidden {index} error FileNotFoundError ENOENT" for index in range(5)
            ]
            for profile in ("build-world", "build-release"):
                self.assertEqual(
                    support.run_inside(profile, fx, config, ["hidden"]), expected
                )

    def test_planted_leaks_are_seen(self) -> None:
        plants = [
            (
                "no-unshare-net",
                ["tcp_loopback", "unix_abstract"],
                ["tcp_loopback ok", "unix_abstract ok"],
            ),
            ("share-net", ["tcp_loopback"], ["tcp_loopback ok"]),
            ("bind-outside", ["read_outside"], ["read_outside ok"]),
            ("cache-writable", ["write_cache"], ["write_cache ok"]),
            ("no-remount-ro", ["write_root"], ["write_root ok"]),
            (
                "no-extension-remount-ro",
                ["write_extensions"],
                ["write_extensions ok"],
            ),
            ("no-clearenv", ["env"], None),
            ("bind-repo", ["hidden"], ["hidden 0 ok"]),
        ]
        labels = []
        with (
            tempfile.TemporaryDirectory() as tmp,
            sandbox_check.listeners() as (port, abstract),
        ):
            fx = support.make_fixture(tmp)
            config = support.probe_config(
                fx, port, abstract, hidden=[str(fx.hidden[0])]
            )
            for kind, attempts, expected in plants:
                labels.append(kind)
                env = (
                    {"EII_PLANTED_SECRET": "planted-value-1234"}
                    if kind == "no-clearenv"
                    else {}
                )
                command = launch.python_command(
                    str(fx.root / support.PROBE_REL), config, *attempts
                )
                with support.sandbox_argv(fx, "build-world", command) as (
                    argv,
                    descriptors,
                ):
                    lines = support.run_argv(
                        support.mutate(argv, kind, fx), descriptors, env
                    )
                if kind == "no-clearenv":
                    self.assertEqual(len(lines), 1)
                    self.assertIn("EII_PLANTED_SECRET", lines[0])
                else:
                    self.assertEqual(lines, expected)
                if kind == "cache-writable":
                    self.assertTrue(
                        (fx.root / "data" / "public_cache" / "new.txt").is_file()
                    )
        self.assertEqual(len(labels), 8)

    def test_network_attempts_table(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            sandbox_check.listeners() as (port, abstract),
        ):
            self.assertNotIn(port, sandbox_check.BANNED_PORTS)
            fx = support.make_fixture(tmp)
            config = support.probe_config(fx, port, abstract, hidden=[])
            for profile in ("build-world", "build-release"):
                lines = support.run_inside(
                    profile, fx, config, ["tcp_unrouted", "dns_lookup"]
                )
                self.assertEqual(lines[0], "tcp_unrouted error OSError ENETUNREACH")
                self.assertRegex(lines[1], r"dns_lookup error gaierror -[23]")
            command = launch.python_command(
                str(fx.root / support.PROBE_REL), config, "dns_lookup", "tcp_loopback"
            )
            with support.sandbox_argv(fx, "build-world", command) as (
                argv,
                descriptors,
            ):
                lines = support.run_argv(
                    support.mutate(argv, "share-net", fx), descriptors, {}
                )
            self.assertRegex(lines[0], r"dns_lookup error gaierror -[23]")
            self.assertEqual(lines[1], "tcp_loopback ok")

    def test_scenario_and_staging_mounts(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            sandbox_check.listeners() as (port, abstract),
        ):
            fx = support.make_fixture(tmp)
            hidden = [str(fx.root / "data" / "releases" / "r1" / "manifest.txt")]
            config = support.probe_config(fx, port, abstract, hidden=hidden)
            attempts = ["read_scenario", "write_scenario", "write_staging", "hidden"]
            world = support.run_inside("build-world", fx, config, attempts)
            self.assertEqual(
                world,
                [
                    "read_scenario ok",
                    "write_scenario error OSError EROFS",
                    "write_staging error FileNotFoundError ENOENT",
                    "hidden 0 error FileNotFoundError ENOENT",
                ],
            )
            release = support.run_inside("build-release", fx, config, attempts)
            self.assertEqual(
                release,
                [
                    "read_scenario error FileNotFoundError ENOENT",
                    "write_scenario error FileNotFoundError ENOENT",
                    "write_staging ok",
                    "hidden 0 error FileNotFoundError ENOENT",
                ],
            )
            staging = fx.root / "data" / "releases" / ".staging" / "b1" / "s.txt"
            self.assertEqual(staging.read_bytes(), b"x")

    def test_profiles_and_check_commands_ignore_calibration_sentinels(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            folder = Path(tmp).resolve() / "invented-sentinel-set"
            folder.mkdir()
            (folder / "declared_format.json").write_text(
                "SENTINELFILEBODY\n", encoding="utf-8"
            )
            environ = {
                tables.WORLD_SETTING: str(folder),
                "EII_NATIONALITY_GROUPS_FILE": str(folder),
                "EII_CALIBRATION_FORMAT": str(folder),
            }
            lookups: list[str] = []
            opened: list[str] = []
            real_open = os.open
            real_get = os.environ.get

            class Guard(dict[str, str]):
                def __getitem__(self, key: str) -> str:
                    lookups.append(key)
                    return dict.__getitem__(self, key)

                def get(self, key: str, default: str | None = None) -> str | None:  # type: ignore[override]
                    lookups.append(key)
                    found = dict.get(self, key, default)
                    return found if found is None or isinstance(found, str) else default

            def record_open(path: object, *args: object, **kwargs: object) -> int:
                opened.append(str(path))
                return real_open(path, *args, **kwargs)  # type: ignore[arg-type]

            guarded = Guard({**os.environ, **environ})
            with (
                patch.dict(os.environ, environ, clear=False),
                patch.object(os, "open", record_open),
                patch.object(os, "environ", guarded),
            ):
                for profile in ("build-world", "build-release"):
                    result = launch.run_in_sandbox(
                        profile,
                        fx.layout(profile),
                        launch.python_command(
                            str(fx.root / support.PROBE_REL),
                            support.probe_config(fx, 9, "invented", hidden=[]),
                            "read_cache",
                        ),
                        timeout=60,
                    )
                    blob = result.stdout + result.stderr
                    self.assertNotIn("SENTINELFILEBODY", blob)
                    self.assertNotIn(str(folder), blob)
                for command in ("check", "check-extensions", "check-enforcement"):
                    with self.assertRaises(world_inputs.WorldInputError) as caught:
                        world_inputs.admit(command, environ)
                    self.assertEqual(
                        str(caught.exception),
                        "EII_CALIBRATION_TABLE: WORLD_INPUT_OPERATION",
                    )
            self.assertNotIn(tables.WORLD_SETTING, lookups)
            self.assertFalse(any(str(folder) in item for item in opened))
            del real_get

    def test_world_step_arguments_and_environment_hide_the_set(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            folder = Path(tmp).resolve() / "invented-hidden-set"
            folder.mkdir()
            declaration = b'{"members":[["companies","companies.csv"],["workforce","workforce.csv"]]}'
            (folder / "declared_format.json").write_bytes(declaration)
            (folder / "companies.csv").write_bytes(b"invented-companies\n")
            (folder / "workforce.csv").write_bytes(b"invented-workforce\n")
            digest = __import__("hashlib").sha256(declaration).hexdigest()
            seen: list[tuple[list[str], dict[str, str]]] = []
            real = launch.run_in_sandbox

            def wrapped(
                name: str,
                layout: launch.Layout,
                command: list[str] | tuple[str, ...],
                *,
                timeout: float = tables.TIMEOUT_SECONDS,
                venv: Path | None = None,
                world_members: dict[str, int] | None = None,
                world_channels: dict[str, int] | None = None,
            ) -> launch.SandboxResult:
                seen.append((list(command), dict(os.environ)))
                return real(
                    name,
                    layout,
                    command,
                    timeout=timeout,
                    venv=venv,
                    world_members=world_members,
                    world_channels=world_channels,
                )

            inside = fx.root / "scripts" / "sandbox_inside"
            one = (
                "import json, hashlib, sys\n"
                "from pathlib import Path\n"
                "sys.path.insert(0, str(Path(__file__).resolve().parent))\n"
                "import world_channel\n"
                "raw = world_channel.declaration(None)\n"
                "digest = hashlib.sha256(raw).hexdigest()\n"
                "members = json.loads(raw.decode()).get('members', [])\n"
                "world_channel.answer(json.dumps({'digest': digest, 'members': members},"
                " separators=(',', ':')).encode())\n"
            )
            two = (
                "import sys\n"
                "from pathlib import Path\n"
                "sys.path.insert(0, str(Path(__file__).resolve().parent))\n"
                "import world_channel\n"
                "try:\n"
                "    world_channel.declaration(world_channel.handed_digest())\n"
                "except ValueError:\n"
                "    world_channel.answer(b'digest')\n"
                "    raise SystemExit(0)\n"
                "world_channel.answer(b'passed')\n"
            )
            (inside / "world_step_one.py").write_text(one, encoding="utf-8")
            (inside / "world_step_two.py").write_text(two, encoding="utf-8")
            vault = str(fx.root / "data" / "vault" / "b1")
            with patch.object(launch, "run_in_sandbox", wrapped):
                result = world_inputs.run_world_steps(
                    "build-world",
                    {tables.WORLD_SETTING: str(folder)},
                    fx.layout("build-world"),
                    launch.python_command(str(inside / "world_step_one.py"), vault),
                    launch.python_command(str(inside / "world_step_two.py"), vault),
                    30.0,
                )
            self.assertEqual(result.code, "passed")
            self.assertEqual(len(seen), 2)
            blob = " ".join(
                " ".join(command) + " " + " ".join(env.values())
                for command, env in seen
            )
            self.assertNotIn(str(folder), blob)
            self.assertNotIn("companies.csv", blob)
            self.assertNotIn("workforce.csv", blob)
            self.assertNotIn("declared_format.json", blob)
            self.assertNotIn(digest, blob)
            self.assertNotIn(tables.WORLD_SETTING, blob)
