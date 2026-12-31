"""Mount modes, environment and descriptor swaps inside the sandbox."""

from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import traceback
import unittest
from collections.abc import Callable
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import own_process as own
import sandbox_support as support

import sandbox_check
import sandbox_launch as launch
import sandbox_profiles as tables
import world_inputs

pytestmark = pytest.mark.sandbox
MODES = [
    "write_cache",
    "write_vault",
    "write_root",
    "write_usr",
    "write_tmp",
    "write_venv",
    "write_code",
    "write_interpreter",
    "write_inside",
    "write_extensions",
]
MODE_LINES = [
    "write_cache error OSError EROFS",
    "write_vault ok",
    "write_root error OSError EROFS",
    "write_usr error OSError EROFS",
    "write_tmp ok",
    "write_venv error OSError EROFS",
    "write_code error OSError EROFS",
    "write_interpreter error OSError EROFS",
    "write_inside error OSError EROFS",
    "write_extensions error OSError EROFS",
]


def _open(number: int) -> bool:
    try:
        os.fstat(number)
    except OSError:
        return False
    return True


STEP_ONE = r"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import world_channel

listing = sorted(os.listdir("/calibration"))
vault_wrote = False
try:
    Path(sys.argv[1], "step-one-vault.txt").write_text("wrote\n", encoding="utf-8")
    vault_wrote = True
except OSError:
    vault_wrote = False
raw = world_channel.declaration(None)
digest = __import__("hashlib").sha256(raw).hexdigest()
members = json.loads(raw.decode("utf-8")).get("members", [])
if listing != ["declared_format.json"] or vault_wrote:
    world_channel.answer(b'{"code":"declared_format_shape"}')
else:
    world_channel.answer(
        json.dumps({"digest": digest, "members": members}, separators=(",", ":")).encode()
    )
"""

STEP_TWO = r"""
import hashlib
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import world_channel

handed = world_channel.handed_digest()
try:
    raw = world_channel.declaration(handed)
except ValueError:
    world_channel.answer(b"digest")
    raise SystemExit(0)
listing = sorted(os.listdir("/calibration"))
seen = []
for name in listing:
    path = Path("/calibration") / name
    seen.append(name + ":" + hashlib.sha256(path.read_bytes()).hexdigest()[:8])
    try:
        path.write_bytes(b"no")
        seen.append(name + ":wrote")
    except OSError as error:
        seen.append(name + ":" + (error.strerror or "err"))
Path(sys.argv[1], "step-two.txt").write_text(
    ",".join(listing) + "|" + ",".join(seen), encoding="utf-8"
)
world_channel.answer(b"passed")
"""

SENTINEL_STEP = r"""
import sys
print("SENTINELWORDALPHA", flush=True)
print("SENTINELWORDBETA", file=sys.stderr, flush=True)
raise SystemExit(1)
"""

WRONG_ANSWER = r"""
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import world_channel

kind = sys.argv[2]
if kind == "none":
    raise SystemExit(0)
if kind == "twice":
    os.write(
        world_channel.WORLD_CHANNEL_OUT,
        b'{"digest":"%s","members":[]}{"code":"digest"}' % (b"a" * 64),
    )
    os.close(world_channel.WORLD_CHANNEL_OUT)
    raise SystemExit(0)
if kind == "long":
    world_channel.answer(b"x" * 5000)
    raise SystemExit(0)
if kind == "dup":
    world_channel.answer(
        b'{"digest":"%s","digest":"%s","members":[]}' % (b"a" * 64, b"b" * 64)
    )
    raise SystemExit(0)
if kind == "upper":
    world_channel.answer(b'{"digest":"%s","members":[]}' % (b"A" * 64))
    raise SystemExit(0)
world_channel.answer(b"not-json")
"""


def _write_set(
    folder: Path, declaration: bytes, extra: dict[str, bytes] | None = None
) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "declared_format.json").write_bytes(declaration)
    (folder / "companies.csv").write_bytes(b"invented-companies\n")
    (folder / "workforce.csv").write_bytes(b"invented-workforce\n")
    for name, data in (extra or {}).items():
        (folder / name).write_bytes(data)


def _decl(members: list[list[str]]) -> bytes:
    import json

    return json.dumps({"members": members}, separators=(",", ":")).encode()


def _install_steps(
    fx: support.Fixture, one: str, two: str
) -> tuple[list[str], list[str]]:
    inside = fx.root / "scripts" / "sandbox_inside"
    (inside / "world_step_one.py").write_text(one, encoding="utf-8")
    (inside / "world_step_two.py").write_text(two, encoding="utf-8")
    vault = str(fx.root / "data" / "vault" / "b1")
    one_cmd = launch.python_command(str(inside / "world_step_one.py"), vault)
    two_cmd = launch.python_command(str(inside / "world_step_two.py"), vault)
    return one_cmd, two_cmd


class MountRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        support.require_environment(cls)

    def test_filesystem_modes_in_both_profiles(self) -> None:
        leftover = Path("/tmp/probe-write")
        if leftover.exists():
            self.fail(
                f"/tmp/probe-write was left on the host before the test: {leftover.stat().st_size} bytes"
            )
        with (
            tempfile.TemporaryDirectory() as tmp,
            sandbox_check.listeners() as (port, abstract),
        ):
            fx = support.make_fixture(tmp)
            config = support.probe_config(fx, port, abstract, hidden=[])
            for profile in ("build-world", "build-release"):
                self.assertEqual(
                    support.run_inside(profile, fx, config, MODES), MODE_LINES
                )
            self.assertEqual(
                (fx.root / "data" / "vault" / "b1" / "v.txt").read_bytes(), b"x"
            )
            self.assertFalse((fx.root / "data" / "public_cache" / "new.txt").exists())
            self.assertFalse(leftover.exists())
            interpreter = launch.interpreter_for(launch.current_venv())
            for folder in (
                launch.current_venv(),
                interpreter.real,
                fx.root / "core" / "src",
                fx.root / "custodian" / "src",
                fx.root / "scripts" / "sandbox_inside",
            ):
                self.assertFalse((folder / "eii-probe-write").exists(), folder)

    def test_environment_names_and_values(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            sandbox_check.listeners() as (port, abstract),
        ):
            fx = support.make_fixture(tmp)
            config = support.probe_config(fx, port, abstract, hidden=[])
            venv = launch.current_venv()
            for profile in ("build-world", "build-release"):
                result = launch.run_in_sandbox(
                    profile,
                    fx.layout(profile),
                    launch.python_command(
                        "-c",
                        "import json, os; print(json.dumps(dict(os.environ), sort_keys=True))",
                    ),
                )
                self.assertEqual(result.returncode, 0)
                self.assertEqual(result.stderr, "")
                self.assertEqual(
                    json.loads(result.stdout),
                    {
                        "EII_SANDBOX_PROFILE": profile,
                        "HOME": "/tmp",
                        "PATH": str(venv / "bin"),
                        "PWD": "/tmp",
                        "PYTHONDONTWRITEBYTECODE": "1",
                    },
                )
                lines = support.run_inside(profile, fx, config, ["env", "profile"])
                self.assertEqual(
                    lines,
                    [
                        "env EII_SANDBOX_PROFILE,HOME,PATH,PWD,PYTHONDONTWRITEBYTECODE",
                        f"profile {profile}",
                    ],
                )

    def test_hostile_surroundings_do_not_reach_the_sandbox(self) -> None:
        with (
            tempfile.TemporaryDirectory() as tmp,
            sandbox_check.listeners() as (port, abstract),
        ):
            fx = support.make_fixture(tmp)
            planted = Path(tmp) / "planted"
            planted.mkdir()
            (planted / "sitecustomize.py").write_text(
                "import os\nos._exit(97)\n", encoding="utf-8"
            )
            config = support.probe_config(fx, port, abstract, hidden=[])
            self.assertFalse(_open(1000))
            handle = os.open(fx.outside / "sentinel.txt", os.O_RDONLY)
            try:
                if handle != 1000:
                    os.dup2(handle, 1000)
                    os.close(handle)
                    handle = 1000
                self.assertTrue(_open(1000))
                hostile = {
                    "PYTHONPATH": str(planted),
                    "LD_PRELOAD": "/nonexistent/hook.so",
                    "HOME": "/tmp/hostile-home",
                    "XDG_CONFIG_HOME": "/tmp/hostile-config",
                    "PATH": "/nonexistent",
                    "EII_PLANTED_SECRET": "planted-value-1234",
                }
                with patch.dict(os.environ, hostile, clear=False):
                    lines = support.run_inside(
                        "build-world", fx, config, ["env", "fds", "profile"]
                    )
                    self.assertEqual(
                        lines,
                        [
                            "env EII_SANDBOX_PROFILE,HOME,PATH,PWD,PYTHONDONTWRITEBYTECODE",
                            "fds none",
                            "profile build-world",
                        ],
                    )
                    command = launch.python_command(
                        str(fx.root / support.PROBE_REL), config, "env"
                    )
                    parent = dict(os.environ)
                    parent.pop("LD_PRELOAD", None)
                    with support.sandbox_argv(fx, "build-world", command) as (
                        argv,
                        descriptors,
                    ):
                        leaked = support.run_argv(
                            support.mutate(argv, "no-clearenv", fx), descriptors, parent
                        )
                    self.assertIn("EII_PLANTED_SECRET", leaked[0])
            finally:
                if _open(1000):
                    os.close(1000)
            tooth = subprocess.run(
                [str(launch.current_venv() / "bin" / "python"), "-c", "print('ran')"],
                env={"PYTHONPATH": str(planted), "PATH": "/usr/bin"},
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(tooth.returncode, 97)
            command = launch.python_command(
                str(fx.root / support.PROBE_REL), config, "fds"
            )
            with support.sandbox_argv(fx, "build-world", command) as (
                argv,
                descriptors,
            ):
                kept = os.open(fx.outside / "sentinel.txt", os.O_RDONLY)
                try:
                    if kept != 1000:
                        os.dup2(kept, 1000)
                        os.close(kept)
                        kept = 1000
                    lines = support.run_argv(argv, descriptors, {}, extra=(1000,))
                finally:
                    if _open(1000):
                        os.close(1000)
            self.assertEqual(lines, ["fds 1000"])

    def test_exit_statuses_and_setup_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            layout = fx.layout("build-world")
            done = launch.run_in_sandbox(
                "build-world",
                layout,
                launch.python_command("-c", "import sys; sys.exit(7)"),
            )
            self.assertEqual((done.returncode, done.stdout, done.stderr), (7, "", ""))
            done = launch.run_in_sandbox(
                "build-world",
                layout,
                launch.python_command(
                    "-c", "import os, signal; os.kill(os.getpid(), signal.SIGKILL)"
                ),
            )
            self.assertEqual(done.returncode, 137)
            done = launch.run_in_sandbox(
                "build-world",
                layout,
                launch.python_command(
                    "-c", "import sys; print('x', file=sys.stderr); sys.exit(1)"
                ),
            )
            self.assertEqual(done.returncode, 1)
            self.assertEqual(done.stderr, "x\n")
            with self.assertRaises(launch.SandboxSetupError) as caught:
                launch.run_in_sandbox("build-world", layout, ["/nonexistent/python"])
            self.assertEqual(
                str(caught.exception),
                "could not enter the sandbox build-world: bwrap: execvp /nonexistent/python: No such file or directory",
            )

    def test_timeout_kills_the_process_group(self) -> None:
        marker = "eii-timeout-" + os.urandom(4).hex()
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            command = launch.python_command("-c", "import time; time.sleep(30)")
            command.append(marker)
            started = time.monotonic()
            with self.assertRaises(launch.SandboxTimeout) as caught:
                launch.run_in_sandbox(
                    "build-world", fx.layout("build-world"), command, timeout=1.0
                )
            self.assertLess(time.monotonic() - started, 10)
            self.assertEqual(
                str(caught.exception),
                "sandbox build-world timed out after 1 s; every process of the sandbox was killed",
            )
            deadline = time.monotonic() + 5
            while time.monotonic() < deadline and support.marker_processes(marker):
                time.sleep(0.05)
            self.assertEqual(support.marker_processes(marker), [])

    def test_die_with_parent(self) -> None:
        marker = "eii-die-" + os.urandom(4).hex()
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            payload = json.dumps(
                {
                    "root": str(fx.root),
                    "scenario": str(fx.scenario),
                    "venv": str(launch.current_venv()),
                }
            )
            driver = subprocess.Popen(
                [
                    sys.executable,
                    "-I",
                    "-c",
                    support.DIE_DRIVER,
                    str(support.ROOT / "scripts"),
                    payload,
                    marker,
                ],
                env={
                    "PATH": os.environ.get("PATH", ""),
                    "PYTHONDONTWRITEBYTECODE": "1",
                },
            )
            try:
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    if any(
                        pid != driver.pid for pid in support.marker_processes(marker)
                    ):
                        break
                    time.sleep(0.05)
                else:
                    self.fail("sandbox did not start")
                os.kill(driver.pid, signal.SIGKILL)
            finally:
                driver.wait(timeout=5)
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if not [
                    pid for pid in support.marker_processes(marker) if pid != driver.pid
                ]:
                    return
                time.sleep(0.05)
            self.fail("a sandboxed process outlived its driver")

    def _start_driver(
        self,
        source: str,
        payload: dict[str, str],
        marker: str,
        stdout: int | None = None,
    ) -> subprocess.Popen[bytes]:
        """Start a driver that launches a sandbox and ends survivors after the test."""
        driver = subprocess.Popen(
            [
                sys.executable,
                "-I",
                "-c",
                source,
                str(support.ROOT / "scripts"),
                json.dumps(payload),
                marker,
            ],
            env={"PATH": os.environ.get("PATH", ""), "PYTHONDONTWRITEBYTECODE": "1"},
            stdout=stdout,
        )

        def end_survivors() -> None:
            # Only after the assertion: a survivor of a failed run is ended here
            # so that it does not sleep on; the test has already judged it.
            for pid in support.marker_processes(marker):
                own.end_marked(pid, marker)

        self.addCleanup(end_survivors)
        return driver

    def _assert_none_outlives(
        self, driver: subprocess.Popen[bytes], marker: str, message: str
    ) -> None:
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            if not [
                pid for pid in support.marker_processes(marker) if pid != driver.pid
            ]:
                return
            time.sleep(0.05)
        self.fail(message)

    def test_driver_killed_while_a_layer_is_unarmed(self) -> None:
        # OI-129, made deterministic: the stand-in's inner layer never arms a
        # parent-death signal, as bubblewrap's inner layer has not yet during
        # its start-up. Killing the driver must still end every layer.
        marker = "eii-unarmed-" + os.urandom(4).hex()
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            standin = Path(tmp) / "standin" / "bwrap"
            standin.parent.mkdir()
            standin.write_text(
                support.STANDIN_BWRAP.format(
                    python=launch.current_venv() / "bin" / "python"
                ),
                encoding="utf-8",
            )
            standin.chmod(0o700)
            ready = standin.with_name("inner.pid")
            driver = self._start_driver(
                support.STANDIN_DIE_DRIVER,
                {
                    "root": str(fx.root),
                    "scenario": str(fx.scenario),
                    "venv": str(launch.current_venv()),
                    "bwrap": str(standin),
                },
                marker,
            )
            try:
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline and not ready.exists():
                    time.sleep(0.01)
                if not ready.exists():
                    self.fail("the stand-in's inner layer did not start")
                self.assertIn(int(ready.read_text()), support.marker_processes(marker))
                os.kill(driver.pid, signal.SIGKILL)
            finally:
                driver.wait(timeout=5)
            self._assert_none_outlives(
                driver,
                marker,
                "a layer without a parent-death signal outlived its driver",
            )

    def test_driver_killed_at_the_first_sandbox_process(self) -> None:
        # OI-129 on the production launch path: kill the driver at the first
        # marked descendant, which may be the supervisor before bubblewrap
        # starts. The stand-in test separately proves cleanup of an existing
        # unarmed inner layer.
        marker = "eii-first-" + os.urandom(4).hex()
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            driver = self._start_driver(
                support.DIE_DRIVER,
                {
                    "root": str(fx.root),
                    "scenario": str(fx.scenario),
                    "venv": str(launch.current_venv()),
                },
                marker,
            )
            try:
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline:
                    if any(
                        pid != driver.pid for pid in support.marker_processes(marker)
                    ):
                        break
                else:
                    self.fail("sandbox did not start")
                os.kill(driver.pid, signal.SIGKILL)
            finally:
                driver.wait(timeout=5)
            self._assert_none_outlives(
                driver,
                marker,
                "a sandboxed process outlived a driver killed during start-up",
            )

    def test_timeout_with_a_stalled_supervisor_is_bounded(self) -> None:
        # F1 of the part F review: a supervisor whose cleanup never finishes
        # must not hold the launcher. Within the same 10 s as the time-out test
        # the launcher kills the supervisor's process group and every
        # descendant, the one in a session of its own included, and says so.
        marker = "eii-stalled-" + os.urandom(4).hex()
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            standin = Path(tmp) / "standin" / "sandbox_supervisor.py"
            standin.parent.mkdir()
            standin.write_text(support.STALLED_SUPERVISOR, encoding="utf-8")
            tree = standin.with_name("tree.pids")
            driver = self._start_driver(
                support.STALLED_DRIVER,
                {
                    "root": str(fx.root),
                    "scenario": str(fx.scenario),
                    "venv": str(launch.current_venv()),
                    "supervisor": str(standin),
                },
                marker,
                stdout=subprocess.PIPE,
            )
            try:
                deadline = time.monotonic() + 10
                while time.monotonic() < deadline and not tree.exists():
                    time.sleep(0.01)
                if not tree.exists():
                    self.fail("the stalled supervisor did not start its processes")
                pids = [int(item) for item in tree.read_text().split()]
                self.assertEqual(len(pids), 4)
                self.assertLessEqual(set(pids), set(support.marker_processes(marker)))
                # The second child leads a session of its own, as bubblewrap's
                # inner layer does: a kill of the process group alone misses it.
                self.assertNotEqual(os.getsid(pids[2]), os.getsid(pids[0]))
                try:
                    out, _ = driver.communicate(timeout=30)
                except subprocess.TimeoutExpired:
                    self.fail(
                        "the launcher did not return after its supervisor stalled"
                    )
            finally:
                if driver.poll() is None:
                    driver.kill()
                driver.wait(timeout=5)
            done = json.loads(out)
            self.assertLess(done["elapsed"], 10)
            self.assertEqual(
                done["error"],
                "sandbox build-world timed out after 1 s; the supervisor's cleanup "
                "did not finish and its processes were killed by the launcher",
            )
            self.assertEqual(support.marker_processes(marker), [])

    def test_check_commands_have_teeth(self) -> None:
        self.assertEqual(sandbox_check.check_bubblewrap(), [])
        out, err = __import__("io").StringIO(), __import__("io").StringIO()
        with patch.object(sys, "stdout", out), patch.object(sys, "stderr", err):
            status = sandbox_check.main(["check"])
        self.assertEqual(status, 0)
        self.assertEqual(err.getvalue(), "")
        self.assertRegex(
            out.getvalue().splitlines()[0], r"bubblewrap [0-9]+\.[0-9]+\.[0-9]+"
        )
        self.assertEqual(out.getvalue().splitlines()[-1], "sandbox: OK")
        real = launch.build_argv

        def drop_net(*args: Any, **kwargs: Any) -> list[str]:
            built: list[str] = real(*args, **kwargs)
            return [token for token in built if token != "--unshare-net"]

        with patch.object(launch, "build_argv", drop_net):
            inside = (
                "standard output ['read_outside error FileNotFoundError ENOENT', "
                "'tcp_loopback ok', 'unix_abstract ok'], expected "
                "['read_outside error FileNotFoundError ENOENT', "
                "'tcp_loopback error ConnectionRefusedError ECONNREFUSED', "
                "'unix_abstract error ConnectionRefusedError ECONNREFUSED']"
            )
            self.assertEqual(
                sandbox_check.check_bubblewrap(),
                [f"profile build-world: {inside}", f"profile build-release: {inside}"],
            )

    def test_swapped_source_is_not_mounted(self) -> None:
        labels = []
        for kind in ("rename", "link", "scenario"):
            labels.append(kind)
            with (
                tempfile.TemporaryDirectory() as tmp,
                sandbox_check.listeners() as (port, abstract),
            ):
                fx = support.make_fixture(tmp)
                if kind == "scenario":
                    attempts = ["read_scenario", "write_scenario", "fds"]
                    expected = [
                        "read_scenario ok",
                        "write_scenario error OSError EROFS",
                        "fds none",
                    ]
                    hidden: list[str] = []
                else:
                    attempts = ["read_cache", "write_vault", "hidden", "fds"]
                    hidden = [
                        str(fx.root / "data" / "public_cache" / "swapped.txt"),
                        str(fx.root / "data" / "vault" / "b1" / "swapped.txt"),
                    ]
                    expected = [
                        "read_cache ok",
                        "write_vault ok",
                        "hidden 0 error FileNotFoundError ENOENT",
                        "hidden 1 error FileNotFoundError ENOENT",
                        "fds none",
                    ]
                config = support.probe_config(fx, port, abstract, hidden=hidden)
                real = subprocess.Popen

                def wrapped(
                    *args: object,
                    fx: support.Fixture = fx,
                    kind: str = kind,
                    real: Callable[..., subprocess.Popen[str]] = real,
                    **kwargs: object,
                ) -> subprocess.Popen[str]:
                    support.swap_source(fx, kind)
                    return real(*args, **kwargs)

                with patch.object(
                    support.exposed(launch, "subprocess"), "Popen", wrapped
                ):
                    lines = support.run_inside("build-world", fx, config, attempts)
                self.assertEqual(lines, expected)
                if kind == "rename":
                    self.assertTrue((fx.base / "cache.moved" / "ok.txt").is_file())
                    self.assertEqual(
                        sorted(
                            path.name
                            for path in (fx.root / "data" / "public_cache").iterdir()
                        ),
                        ["swapped.txt"],
                    )
                elif kind == "link":
                    self.assertEqual(
                        (fx.base / "vault.moved" / "v.txt").read_bytes(), b"x"
                    )
                    self.assertEqual(
                        sorted(path.name for path in (fx.base / "swap").iterdir()),
                        ["swapped.txt"],
                    )
        self.assertEqual(labels, ["rename", "link", "scenario"])

    def _run(
        self,
        fx: support.Fixture,
        folder: Path,
        one: str = STEP_ONE,
        two: str = STEP_TWO,
    ) -> world_inputs.WorldStepsResult:
        step_one, step_two = _install_steps(fx, one, two)
        env = {tables.WORLD_SETTING: str(folder)}
        return world_inputs.run_world_steps(
            "build-world",
            env,
            fx.layout("build-world"),
            step_one,
            step_two,
            30.0,
        )

    def test_member_faults_on_the_open_descriptor(self) -> None:
        cases = []
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            base = Path(tmp).resolve()

            folder = base / "set-folder-member"
            _write_set(
                folder,
                _decl([["companies", "companies.csv"], ["workforce", "workforce.csv"]]),
            )
            (folder / "companies.csv").unlink()
            (folder / "companies.csv").mkdir()
            cases.append(("folder", folder, "WORLD_INPUT_KIND"))

            folder = base / "set-pipe-member"
            _write_set(
                folder,
                _decl([["companies", "companies.csv"], ["workforce", "workforce.csv"]]),
            )
            (folder / "companies.csv").unlink()
            os.mkfifo(folder / "companies.csv")
            cases.append(("pipe", folder, "WORLD_INPUT_KIND"))

            folder = base / "set-link-member"
            _write_set(
                folder,
                _decl([["companies", "companies.csv"], ["workforce", "workforce.csv"]]),
            )
            (folder / "companies.csv").unlink()
            (folder / "companies.csv").symlink_to(folder / "workforce.csv")
            cases.append(("link", folder, "WORLD_INPUT_LINK"))

            folder = base / "set-second-name"
            _write_set(
                folder,
                _decl([["companies", "companies.csv"], ["workforce", "workforce.csv"]]),
            )
            os.link(folder / "companies.csv", folder / "companies-alias.csv")
            cases.append(("second-name", folder, "WORLD_INPUT_LINK"))

            real_parent = base / "set-real-parent"
            real_parent.mkdir()
            real = real_parent / "set"
            _write_set(
                real,
                _decl([["companies", "companies.csv"], ["workforce", "workforce.csv"]]),
            )
            linked_parent = base / "set-linked-parent"
            linked_parent.symlink_to(real_parent)
            cases.append(("linked-parent", linked_parent / "set", "WORLD_INPUT_ALIAS"))

            for label, folder, code in cases:
                before = support.descriptor_snapshot()
                with self.subTest(label=label):
                    with self.assertRaises(world_inputs.WorldInputError) as caught:
                        self._run(fx, folder)
                    self.assertEqual(
                        str(caught.exception), f"EII_CALIBRATION_TABLE: {code}"
                    )
                    self.assertNotIn(str(folder), str(caught.exception))
                after = support.descriptor_snapshot()
                self.assertEqual(after, before)

    def test_link_swapped_between_name_check_and_open(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            folder = Path(tmp).resolve() / "set-swap-link"
            _write_set(
                folder,
                _decl([["companies", "companies.csv"], ["workforce", "workforce.csv"]]),
            )
            real_open = os.open
            swapped = {"done": False}

            def swapping_open(
                path: object, flags: int, *args: object, **kwargs: object
            ) -> int:
                if (
                    not swapped["done"]
                    and path == "companies.csv"
                    and kwargs.get("dir_fd") is not None
                ):
                    target = folder / "companies.csv"
                    target.unlink()
                    target.symlink_to(folder / "workforce.csv")
                    swapped["done"] = True
                return real_open(path, flags, *args, **kwargs)  # type: ignore[arg-type]

            before = support.descriptor_snapshot()
            with patch.object(os, "open", swapping_open):
                with self.assertRaises(world_inputs.WorldInputError) as caught:
                    self._run(fx, folder)
            self.assertEqual(
                str(caught.exception), "EII_CALIBRATION_TABLE: WORLD_INPUT_LINK"
            )
            self.assertEqual(support.descriptor_snapshot(), before)

    def test_admitted_member_is_read_only_and_lists_only_admitted_names(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            folder = Path(tmp).resolve() / "set-ok"
            _write_set(
                folder,
                _decl(
                    [
                        ["companies", "companies.csv"],
                        ["workforce", "workforce.csv"],
                        ["nationality_mix", "invented_nations.csv"],
                    ]
                ),
                extra={
                    "invented_nations.csv": b"invented-nations\n",
                    "neighbour.csv": b"no\n",
                },
            )
            result = self._run(fx, folder)
            self.assertEqual(result.code, "passed")
            self.assertFalse(result.gender_drawn)
            report = (fx.root / "data" / "vault" / "b1" / "step-two.txt").read_text(
                encoding="utf-8"
            )
            listing, modes = report.split("|", 1)
            self.assertEqual(
                listing.split(","),
                [
                    "companies.csv",
                    "declared_format.json",
                    "nationality_mix.csv",
                    "workforce.csv",
                ],
            )
            self.assertNotIn("neighbour.csv", listing)
            self.assertNotIn("invented_nations.csv", listing)
            self.assertIn("Read-only file system", modes)
            self.assertNotIn(":wrote", modes)

    def test_step_one_sees_the_declaration_alone_and_cannot_write_the_vault(
        self,
    ) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            folder = Path(tmp).resolve() / "set-step-one"
            _write_set(
                folder,
                _decl([["companies", "companies.csv"], ["workforce", "workforce.csv"]]),
            )
            result = self._run(fx, folder)
            self.assertEqual(result.code, "passed")
            self.assertFalse(
                (fx.root / "data" / "vault" / "b1" / "step-one-vault.txt").exists()
            )

    def test_declaration_changed_between_steps_is_digest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            folder = Path(tmp).resolve() / "set-digest"
            original = _decl(
                [["companies", "companies.csv"], ["workforce", "workforce.csv"]]
            )
            _write_set(folder, original)
            step_one, step_two = _install_steps(fx, STEP_ONE, STEP_TWO)
            real = launch.run_in_sandbox
            calls = {"n": 0}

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
                result = real(
                    name,
                    layout,
                    command,
                    timeout=timeout,
                    venv=venv,
                    world_members=world_members,
                    world_channels=world_channels,
                )
                calls["n"] += 1
                if calls["n"] == 1:
                    with open(folder / "declared_format.json", "r+b") as stream:
                        stream.seek(0)
                        stream.write(original.replace(b"companies", b"companIES"))
                        stream.truncate()
                return result

            with patch.object(launch, "run_in_sandbox", wrapped):
                result = world_inputs.run_world_steps(
                    "build-world",
                    {tables.WORLD_SETTING: str(folder)},
                    fx.layout("build-world"),
                    step_one,
                    step_two,
                    30.0,
                )
            self.assertEqual(result.code, "digest")

    def test_exchanged_name_after_open_still_reads_the_admitted_object(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            folder = Path(tmp).resolve() / "set-exchange"
            _write_set(
                folder,
                _decl([["companies", "companies.csv"], ["workforce", "workforce.csv"]]),
            )
            step_one, step_two = _install_steps(fx, STEP_ONE, STEP_TWO)
            real = launch.run_in_sandbox
            calls = {"n": 0}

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
                calls["n"] += 1
                if calls["n"] == 2:
                    os.rename(folder / "companies.csv", folder / "companies.moved")
                    (folder / "companies.csv").write_bytes(b"exchanged-bytes\n")
                return real(
                    name,
                    layout,
                    command,
                    timeout=timeout,
                    venv=venv,
                    world_members=world_members,
                    world_channels=world_channels,
                )

            with patch.object(launch, "run_in_sandbox", wrapped):
                result = world_inputs.run_world_steps(
                    "build-world",
                    {tables.WORLD_SETTING: str(folder)},
                    fx.layout("build-world"),
                    step_one,
                    step_two,
                    30.0,
                )
            self.assertEqual(result.code, "passed")
            report = (fx.root / "data" / "vault" / "b1" / "step-two.txt").read_text(
                encoding="utf-8"
            )
            digest = (
                __import__("hashlib").sha256(b"invented-companies\n").hexdigest()[:8]
            )
            self.assertIn("companies.csv:" + digest, report)
            other = __import__("hashlib").sha256(b"exchanged-bytes\n").hexdigest()[:8]
            self.assertNotIn(other, report)

    def test_gender_table_undeclared_absent_and_unreadable(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            base = Path(tmp).resolve()
            undeclared = base / "set-gender-undeclared"
            _write_set(
                undeclared,
                _decl([["companies", "companies.csv"], ["workforce", "workforce.csv"]]),
            )
            result = self._run(fx, undeclared)
            self.assertEqual(result.code, "passed")
            self.assertFalse(result.gender_drawn)

            absent = base / "set-gender-absent"
            _write_set(
                absent,
                _decl(
                    [
                        ["companies", "companies.csv"],
                        ["workforce", "workforce.csv"],
                        ["gender_mix", "invented_gender.csv"],
                    ]
                ),
            )
            result = self._run(fx, absent)
            self.assertEqual(result.code, "passed")
            self.assertFalse(result.gender_drawn)

            unreadable = base / "set-gender-unreadable"
            _write_set(
                unreadable,
                _decl(
                    [
                        ["companies", "companies.csv"],
                        ["workforce", "workforce.csv"],
                        ["gender_mix", "invented_gender.csv"],
                    ]
                ),
                extra={"invented_gender.csv": b"invented-gender\n"},
            )
            os.chmod(unreadable / "invented_gender.csv", 0)
            before = support.descriptor_snapshot()
            with self.assertRaises(world_inputs.WorldInputError) as caught:
                self._run(fx, unreadable)
            self.assertEqual(
                str(caught.exception), "EII_CALIBRATION_TABLE: WORLD_INPUT_MEMBER"
            )
            self.assertEqual(support.descriptor_snapshot(), before)
            os.chmod(unreadable / "invented_gender.csv", 0o644)

    def test_each_wrong_form_of_an_answer_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            folder = Path(tmp).resolve() / "set-answers"
            _write_set(
                folder,
                _decl([["companies", "companies.csv"], ["workforce", "workforce.csv"]]),
            )
            for kind in ("none", "twice", "long", "dup", "upper", "other"):
                one = WRONG_ANSWER
                inside = fx.root / "scripts" / "sandbox_inside"
                (inside / "world_step_one.py").write_text(one, encoding="utf-8")
                (inside / "world_step_two.py").write_text(STEP_TWO, encoding="utf-8")
                vault = str(fx.root / "data" / "vault" / "b1")
                step_one = launch.python_command(
                    str(inside / "world_step_one.py"),
                    vault,
                    kind,
                    str(tables.WORLD_CHANNEL_OUT),
                )
                step_two = launch.python_command(
                    str(inside / "world_step_two.py"), vault
                )
                with self.subTest(kind=kind):
                    with self.assertRaises(world_inputs.WorldAnswerError) as caught:
                        world_inputs.run_world_steps(
                            "build-world",
                            {tables.WORLD_SETTING: str(folder)},
                            fx.layout("build-world"),
                            step_one,
                            step_two,
                            30.0,
                        )
                    self.assertEqual(str(caught.exception), world_inputs.ANSWER_REFUSED)
                    self.assertNotIn("digest", str(caught.exception))
                    self.assertNotIn(kind, str(caught.exception))

    def test_step_output_streams_are_thrown_away(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            folder = Path(tmp).resolve() / "set-sentinel-out"
            _write_set(
                folder,
                _decl([["companies", "companies.csv"], ["workforce", "workforce.csv"]]),
            )
            before = support.descriptor_snapshot()
            with self.assertRaises(world_inputs.WorldAnswerError) as caught:
                self._run(fx, folder, SENTINEL_STEP, SENTINEL_STEP)
            blob = str(caught.exception) + repr(caught.exception)
            self.assertNotIn("SENTINELWORDALPHA", blob)
            self.assertNotIn("SENTINELWORDBETA", blob)
            self.assertEqual(support.descriptor_snapshot(), before)

    def test_absent_declaration_and_absent_first_table(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fx = support.make_fixture(tmp)
            base = Path(tmp).resolve()
            missing_decl = base / "set-no-decl"
            missing_decl.mkdir()
            (missing_decl / "companies.csv").write_bytes(b"invented-companies\n")
            (missing_decl / "workforce.csv").write_bytes(b"invented-workforce\n")
            result = self._run(fx, missing_decl)
            self.assertEqual(result.code, "missing_declared_format")

            missing_first = base / "set-no-first"
            _write_set(
                missing_first,
                _decl([["companies", "companies.csv"], ["workforce", "workforce.csv"]]),
            )
            (missing_first / "companies.csv").unlink()
            with self.assertRaises(world_inputs.WorldInputError) as caught:
                self._run(fx, missing_first)
            self.assertEqual(
                str(caught.exception), "EII_CALIBRATION_TABLE: WORLD_INPUT_MEMBER"
            )


INVENTED_WORD = "INVENTED-PRIVATE-WORD"
PREFIX_STEP = r"""
import sys
print(%r, file=sys.stderr, flush=True)
raise SystemExit(1)
"""
TIMEOUT_STEP = r"""
import sys
import time
print(%r, flush=True)
print(%r, file=sys.stderr, flush=True)
time.sleep(30)
"""
PASSED_TWICE_STEP = r"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import world_channel
world_channel.answer(b"passedpassed")
"""
BEHIND_STEP = r"""
import json
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import world_channel
raw = world_channel.declaration(None)
digest = __import__("hashlib").sha256(raw).hexdigest()
members = json.loads(raw.decode("utf-8")).get("members", [])
payload = json.dumps({"digest": digest, "members": members}, separators=(",", ":")).encode()
os.write(world_channel.WORLD_CHANNEL_OUT, payload + b"x")
os.close(world_channel.WORLD_CHANNEL_OUT)
"""
TWO_STEP_TWO = r"""
import os
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import world_channel
world_channel.handed_digest()
os.write(world_channel.WORLD_CHANNEL_OUT, b"passed")
os.write(world_channel.WORLD_CHANNEL_OUT, b"passed")
os.close(world_channel.WORLD_CHANNEL_OUT)
"""


def _held_text(error: BaseException) -> str:
    """Collect every place a step's output could hide on an error."""
    parts = [
        str(error),
        repr(error),
        repr(error.args),
        repr(getattr(error, "__dict__", {})),
        "".join(traceback.format_exception(error)),
    ]
    if error.__cause__ is not None:
        parts.append(_held_text(error.__cause__))
    if error.__context__ is not None:
        parts.append(_held_text(error.__context__))
        nested = error.__context__.__context__
        if nested is not None:
            parts.append(_held_text(nested))
        parts.extend(
            [
                repr(getattr(error.__context__, "output", None)),
                repr(getattr(error.__context__, "stderr", None)),
                repr(getattr(error.__context__, "stdout", None)),
            ]
        )
    return "\n".join(parts)


class WorldDoorFaults(unittest.TestCase):
    """The four door faults and the named negative cases, on invented bytes."""

    @classmethod
    def setUpClass(cls) -> None:
        support.require_environment(cls)

    def _set(
        self,
        tmp: str,
        name: str,
        members: list[list[str]],
        extra: dict[str, bytes] | None = None,
    ) -> tuple[support.Fixture, Path]:
        fx = support.make_fixture(tmp)
        folder = Path(tmp).resolve() / name
        _write_set(folder, _decl(members), extra=extra)
        return fx, folder

    def _run_named(
        self,
        fx: support.Fixture,
        folder: Path,
        one: str,
        two: str,
        timeout: float,
    ) -> world_inputs.WorldStepsResult:
        step_one, step_two = _install_steps(fx, one, two)
        return world_inputs.run_world_steps(
            "build-world",
            {tables.WORLD_SETTING: str(folder)},
            fx.layout("build-world"),
            step_one,
            step_two,
            timeout,
        )

    def test_f1_step_output_stays_out_of_every_error_place(self) -> None:
        members = [["companies", "companies.csv"], ["workforce", "workforce.csv"]]
        prefixes = ("bwrap: ", "sandbox supervisor: ")
        with tempfile.TemporaryDirectory() as tmp:
            fx, folder = self._set(tmp, "set-f1", members)
            for step in (1, 2):
                for prefix in prefixes:
                    with self.subTest(step=step, prefix=prefix):
                        one = (
                            PREFIX_STEP % (prefix + INVENTED_WORD)
                            if step == 1
                            else STEP_ONE
                        )
                        two = (
                            PREFIX_STEP % (prefix + INVENTED_WORD)
                            if step == 2
                            else STEP_TWO
                        )
                        with self.assertRaises(launch.SandboxSetupError) as caught:
                            self._run_named(fx, folder, one, two, 30.0)
                        blob = _held_text(caught.exception)
                        self.assertNotIn(INVENTED_WORD, blob)
                        self.assertIsNone(caught.exception.__cause__)
                        self.assertIsNone(caught.exception.__context__)
                        self.assertIsInstance(
                            caught.exception, launch.SandboxSetupError
                        )
                with self.subTest(step=step, prefix="time"):
                    one = (
                        TIMEOUT_STEP % (INVENTED_WORD, INVENTED_WORD)
                        if step == 1
                        else STEP_ONE
                    )
                    two = (
                        TIMEOUT_STEP % (INVENTED_WORD, INVENTED_WORD)
                        if step == 2
                        else STEP_TWO
                    )
                    with self.assertRaises(launch.SandboxTimeout) as timed:
                        self._run_named(fx, folder, one, two, 3.0)
                    blob = _held_text(timed.exception)
                    self.assertNotIn(INVENTED_WORD, blob)
                    self.assertIsNone(timed.exception.__cause__)
                    self.assertIsNone(timed.exception.__context__)
                    self.assertIsInstance(timed.exception, launch.SandboxTimeout)

    def test_f4_a_permitted_name_with_passed_twice_is_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fx, folder = self._set(
                tmp,
                "set-f4-name",
                [
                    ["companies", "companies.csv"],
                    ["workforce", "workforce.csv"],
                    ["salary_spread", "invented_passed_passed.csv"],
                ],
                extra={"invented_passed_passed.csv": b"invented-salary\n"},
            )
            result = self._run_named(fx, folder, STEP_ONE, STEP_TWO, 30.0)
            self.assertEqual(result.code, "passed")

    def test_f4_two_answers_and_a_tail_are_refused_in_both_steps(self) -> None:
        members = [["companies", "companies.csv"], ["workforce", "workforce.csv"]]
        with tempfile.TemporaryDirectory() as tmp:
            fx, folder = self._set(tmp, "set-f4-refuse", members)
            cases = (
                ("twice-one", WRONG_ANSWER, STEP_TWO, ("twice",)),
                ("behind-one", BEHIND_STEP, STEP_TWO, ()),
                ("passedpassed", STEP_ONE, PASSED_TWICE_STEP, ()),
                ("twice-two", STEP_ONE, TWO_STEP_TWO, ()),
            )
            for label, one, two, extra in cases:
                with self.subTest(label=label):
                    if extra:
                        inside = fx.root / "scripts" / "sandbox_inside"
                        (inside / "world_step_one.py").write_text(one, encoding="utf-8")
                        (inside / "world_step_two.py").write_text(two, encoding="utf-8")
                        vault = str(fx.root / "data" / "vault" / "b1")
                        step_one = launch.python_command(
                            str(inside / "world_step_one.py"),
                            vault,
                            extra[0],
                            str(tables.WORLD_CHANNEL_OUT),
                        )
                        step_two = launch.python_command(
                            str(inside / "world_step_two.py"), vault
                        )
                        with self.assertRaises(world_inputs.WorldAnswerError) as caught:
                            world_inputs.run_world_steps(
                                "build-world",
                                {tables.WORLD_SETTING: str(folder)},
                                fx.layout("build-world"),
                                step_one,
                                step_two,
                                30.0,
                            )
                    else:
                        with self.assertRaises(world_inputs.WorldAnswerError) as caught:
                            self._run_named(fx, folder, one, two, 30.0)
                    self.assertEqual(str(caught.exception), world_inputs.ANSWER_REFUSED)

    def test_c3_declared_salary_spread_absent_is_member(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fx, folder = self._set(
                tmp,
                "set-c3-salary",
                [
                    ["companies", "companies.csv"],
                    ["workforce", "workforce.csv"],
                    ["salary_spread", "invented_salary.csv"],
                ],
            )
            with self.assertRaises(world_inputs.WorldInputError) as caught:
                self._run_named(fx, folder, STEP_ONE, STEP_TWO, 30.0)
            self.assertEqual(
                str(caught.exception), "EII_CALIBRATION_TABLE: WORLD_INPUT_MEMBER"
            )
            self.assertEqual(caught.exception.code, "WORLD_INPUT_MEMBER")
