"""Invented register inputs at the real sandbox boundary (decision 0323)."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import sandbox_support as support

import register_places as register
import sandbox_launch as launch
import sandbox_policy as policy
import sandbox_profiles as tables
import world_inputs as world

type Inputs = tuple[support.Fixture, Path, Path]

BUNDLE = {
    "bundle_manifest": "register_bundle/manifest.json",
    "bundle_company": "register_bundle/tables/pub_register_company.parquet",
    "bundle_snapshot": "register_bundle/tables/pub_register_snapshot.parquet",
    "pin": "register_bundle_pin.json",
}
SNAPSHOT = {
    "snapshot_manifest": "feed_manifest.json",
    "snapshot_coverage": "coverage.json",
    "snapshot_entity": "legal_entity.csv",
    "snapshot_establishment": "establishment.csv",
    "snapshot_activity": "establishment_activity.csv",
}
SENTINEL = "INVENTED-REGISTER-SENTINEL"


def digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


@pytest.fixture
def inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Inputs:
    fx = support.make_fixture(tmp_path)
    monkeypatch.setattr(launch, "ROOT", fx.root)
    monkeypatch.setattr(
        "extension_tree.PINNED",
        support.fake_extensions(fx.layout("build-world").extensions),
    )
    staging = tmp_path / "invented-register-set"
    for role, name in BUNDLE.items():
        path = staging / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((SENTINEL + role).encode())
    activity = fx.root / register.ACTIVITY_MAP
    activity.parent.mkdir(parents=True, exist_ok=True)
    activity.write_bytes(b'{"invented":"A"}')
    (fx.root / register.ACTIVITY_DIGEST).write_text(digest(activity.read_bytes()))
    snapshot = tmp_path / "invented-snapshot"
    snapshot.mkdir()
    for role, name in SNAPSHOT.items():
        (snapshot / name).write_bytes((SENTINEL + role).encode())
    return fx, staging, snapshot


def bundle(
    inputs: Inputs,
    *,
    operation: str = "build-world",
    step: str = "second",
    mode: str = "read-only",
) -> register.Opened:
    fx, staging, _ = inputs
    reader, writer = os.pipe()
    os.write(writer, digest((staging / BUNDLE["pin"]).read_bytes()).encode())
    os.close(writer)
    try:
        return register.open_bundle(
            operation,
            {register.SETTING: str(staging)},
            fx.layout("build-world"),
            reader,
            step=step,
            mode=mode,
        )
    finally:
        os.close(reader)


def snapshot(
    inputs: Inputs, *, mode: str = "read-only", expected: str | None = None
) -> register.Opened:
    _, _, folder = inputs
    expected = (
        digest((folder / "feed_manifest.json").read_bytes())
        if expected is None
        else expected
    )
    return register.open_snapshot("build-world", folder, expected, mode=mode)


def refused(code: str, call: Callable[[], object]) -> world.WorldInputError:
    before = support.descriptor_snapshot()
    with pytest.raises(world.WorldInputError) as caught:
        call()
    assert caught.value.code == code
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    assert str(caught.value) == "register: " + code
    assert SENTINEL not in repr(caught.value.__dict__)
    assert support.descriptor_snapshot() == before
    return caught.value


@pytest.mark.parametrize(
    "operation,step",
    [
        ("probe", "second"),
        ("build-release", "second"),
        ("build-world", "first"),
        ("other", "second"),
    ],
)
def test_operation_before_open(inputs: Inputs, operation: str, step: str) -> None:
    refused(
        "WORLD_INPUT_OPERATION", lambda: bundle(inputs, operation=operation, step=step)
    )


@pytest.mark.parametrize(
    "value", [None, "", "relative", "/invented/../set", "/invented-missing"]
)
def test_setting(inputs: Inputs, value: str | None) -> None:
    env = {} if value is None else {register.SETTING: value}
    refused("WORLD_INPUT_SETTING", lambda: register.admit("build-world", env))


@pytest.mark.parametrize("role", ["bundle", "snapshot"])
def test_writable_mode(inputs: Inputs, role: str) -> None:
    refused(
        "WORLD_INPUT_MODE",
        lambda: (
            bundle(inputs, mode="writable")
            if role == "bundle"
            else snapshot(inputs, mode="writable")
        ),
    )


@pytest.mark.parametrize("name", list(BUNDLE.values()))
def test_missing_bundle_member(inputs: Inputs, name: str) -> None:
    _, staging, _ = inputs
    reviewed = digest((staging / BUNDLE["pin"]).read_bytes())
    (staging / name).unlink()
    # A separately held reviewed digest keeps the pin-missing case valid.
    reader, writer = os.pipe()
    os.write(writer, reviewed.encode())
    os.close(writer)
    try:
        fx = inputs[0]
        refused(
            "WORLD_INPUT_MEMBER",
            lambda: register.open_bundle(
                "build-world",
                {register.SETTING: str(staging)},
                fx.layout("build-world"),
                reader,
            ),
        )
    finally:
        os.close(reader)


def test_pin_without_bundle(inputs: Inputs) -> None:
    shutil.rmtree(inputs[1] / "register_bundle")
    refused("WORLD_INPUT_MEMBER", lambda: bundle(inputs))


@pytest.mark.parametrize("folder", ["", "register_bundle", "register_bundle/tables"])
def test_additional_bundle_member(inputs: Inputs, folder: str) -> None:
    (inputs[1] / folder / "extra").write_bytes(b"invented")
    refused("WORLD_INPUT_MEMBER", lambda: bundle(inputs))


@pytest.mark.parametrize("name", list(SNAPSHOT.values()))
def test_missing_snapshot_member(inputs: Inputs, name: str) -> None:
    expected = digest((inputs[2] / "feed_manifest.json").read_bytes())
    (inputs[2] / name).unlink()
    refused("WORLD_INPUT_MEMBER", lambda: snapshot(inputs, expected=expected))


def test_additional_snapshot_member(inputs: Inputs) -> None:
    (inputs[2] / "extra").write_bytes(b"invented")
    refused("WORLD_INPUT_MEMBER", lambda: snapshot(inputs))


@pytest.mark.parametrize(
    "kind,code",
    [
        ("directory", "WORLD_INPUT_KIND"),
        ("symlink", "WORLD_INPUT_LINK"),
        ("hardlink", "WORLD_INPUT_LINK"),
    ],
)
def test_member_kind_and_links(inputs: Inputs, kind: str, code: str) -> None:
    target = inputs[1] / BUNDLE["bundle_company"]
    if kind == "hardlink":
        os.link(target, inputs[1].parent / "other-name")
    else:
        target.unlink()
        if kind == "directory":
            target.mkdir()
        else:
            target.symlink_to(inputs[2] / "coverage.json")
    refused(code, lambda: bundle(inputs))


@pytest.mark.parametrize("name", ["register_bundle", "register_bundle/tables"])
def test_directory_symlink(inputs: Inputs, name: str) -> None:
    target = inputs[1] / name
    other = inputs[1].parent / "moved-folder"
    target.rename(other)
    target.symlink_to(other, target_is_directory=True)
    refused("WORLD_INPUT_LINK", lambda: bundle(inputs))


def test_pin_digest(inputs: Inputs) -> None:
    reader, writer = os.pipe()
    os.write(writer, b"b" * 64)
    os.close(writer)
    try:
        fx, staging, _ = inputs
        refused(
            "digest",
            lambda: register.open_bundle(
                "build-world",
                {register.SETTING: str(staging)},
                fx.layout("build-world"),
                reader,
            ),
        )
    finally:
        os.close(reader)


@pytest.mark.parametrize(
    "bad", [b"", b"A" * 64, b"a" * 63, b"a" * 64 + b"\n", b"a" * 5000, b"\xff"]
)
def test_reviewed_digest_shape(inputs: Inputs, bad: bytes) -> None:
    reader, writer = os.pipe()
    os.write(writer, bad)
    os.close(writer)
    try:
        fx, staging, _ = inputs
        refused(
            "digest",
            lambda: register.open_bundle(
                "build-world",
                {register.SETTING: str(staging)},
                fx.layout("build-world"),
                reader,
            ),
        )
    finally:
        os.close(reader)


@pytest.mark.parametrize(
    "fault,code",
    [
        ("missing_map", "WORLD_INPUT_MEMBER"),
        ("missing_digest", "WORLD_INPUT_MEMBER"),
        ("changed", "digest"),
        ("second", "WORLD_INPUT_MEMBER"),
    ],
)
def test_activity_map(inputs: Inputs, fault: str, code: str) -> None:
    fx, staging, _ = inputs
    if fault == "missing_map":
        (fx.root / register.ACTIVITY_MAP).unlink()
    elif fault == "missing_digest":
        (fx.root / register.ACTIVITY_DIGEST).unlink()
    elif fault == "changed":
        (fx.root / register.ACTIVITY_MAP).write_bytes(b"different")
    else:
        (staging / "activity_map.json").write_bytes(b"second")
    refused(code, lambda: bundle(inputs))


def test_snapshot_digest(inputs: Inputs) -> None:
    refused("digest", lambda: snapshot(inputs, expected="b" * 64))


def test_all_members_close_once(inputs: Inputs) -> None:
    before = support.descriptor_snapshot()
    real = os.close
    closed: list[int] = []
    with bundle(inputs) as held:
        owned = set(held.members.values())
        assert len(owned) == 5

        def close(fd: int) -> None:
            if fd in owned:
                closed.append(fd)
            real(fd)

        with patch.object(os, "close", close):
            held.close()
            held.close()
    assert sorted(closed) == sorted(owned)
    assert support.descriptor_snapshot() == before


@pytest.mark.parametrize("role", ["bundle", "snapshot"])
@pytest.mark.parametrize("relation", ["contains", "inside", "same"])
def test_writable_alias(inputs: Inputs, role: str, relation: str) -> None:
    _fx, staging, snap = inputs
    root = staging if role == "bundle" else snap
    target = (
        root.parent
        if relation == "contains"
        else root
        if relation == "same"
        else root / "register_bundle"
        if role == "bundle"
        else root / "nested"
    )
    with bundle(inputs) if role == "bundle" else snapshot(inputs) as held:
        target.mkdir(exist_ok=True)
        fd = os.open(target, world.SCRATCH_OPEN)
        try:
            refused("WORLD_INPUT_ALIAS", lambda: held.check_aliases({target: fd}))
        finally:
            os.close(fd)


def test_cache_reached_by_another_path(inputs: Inputs) -> None:
    _, staging, _ = inputs
    alias = staging.parent / "alias"
    alias.symlink_to(staging, target_is_directory=True)
    with bundle(inputs) as held:
        fd = os.open(alias, os.O_RDONLY | os.O_DIRECTORY)
        try:
            refused("WORLD_INPUT_ALIAS", lambda: held.check_aliases({alias: fd}))
        finally:
            os.close(fd)


@pytest.mark.parametrize("role", ["bundle", "snapshot"])
def test_other_bound_folder_alias(inputs: Inputs, role: str) -> None:
    root = inputs[1] if role == "bundle" else inputs[2]
    with bundle(inputs) if role == "bundle" else snapshot(inputs) as held:
        # The check is over descriptors, independent of a cache/vault name.
        fd = os.open(root, world.SCRATCH_OPEN)
        try:
            refused(
                "WORLD_INPUT_ALIAS",
                lambda: held.check_aliases({Path("/invented-code"): fd}),
            )
        finally:
            os.close(fd)


def test_silence(inputs: Inputs) -> None:
    target = inputs[1] / BUNDLE["bundle_company"]
    target.unlink()
    target.symlink_to(inputs[2] / "coverage.json")
    error = refused("WORLD_INPUT_LINK", lambda: bundle(inputs))
    assert str(error) == "register: WORLD_INPUT_LINK"
    assert SENTINEL not in repr(error.__dict__)
    assert str(inputs[1]) not in str(error)
    assert error.__context__ is None


@settings(max_examples=24, database=None, derandomize=True)
@given(st.text(alphabet="abcXYZ012_-", min_size=1, max_size=40))
def test_unlisted_roles_never_mount(name: str) -> None:
    refused(
        "WORLD_INPUT_MEMBER",
        lambda: register.register_argv("build-world", "second", {name: 90}),
    )


@pytest.mark.parametrize(
    "step,role",
    [("second", role) for role in register.BUNDLE_ROLES]
    + [("snapshot", role) for role in register.SNAPSHOT_ROLES],
)
def test_incomplete_set_never_mounts(step: str, role: str) -> None:
    roles = register.BUNDLE_ROLES if step == "second" else register.SNAPSHOT_ROLES
    members = {name: 90 for name in roles if name != role}
    refused(
        "WORLD_INPUT_MEMBER",
        lambda: register.register_argv("build-world", step, members),
    )


@pytest.mark.parametrize(
    "operation,step",
    [("build-release", "second"), ("probe", "snapshot"), ("build-world", "first")],
)
def test_complete_set_mounts_in_its_own_operation_and_step_only(
    operation: str, step: str
) -> None:
    roles = register.SNAPSHOT_ROLES if step == "snapshot" else register.BUNDLE_ROLES
    refused(
        "WORLD_INPUT_OPERATION",
        lambda: register.register_argv(operation, step, dict.fromkeys(roles, 90)),
    )


def test_a_bundle_in_the_writable_folder_stops_the_start(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The look is at the very folders that are open for the mount."""
    fx, staging, _ = inputs
    layout = replace(fx.layout("build-world"), vault=staging)
    started: list[object] = []
    monkeypatch.setattr(launch, "_start", lambda *a, **k: started.append(a))
    with bundle(inputs) as held:
        refused(
            "WORLD_INPUT_ALIAS",
            lambda: launch.run_in_sandbox(
                "build-world",
                layout,
                launch.python_command("-c", "pass"),
                register_inputs=held,
                register_step="second",
            ),
        )
    assert started == []


def test_a_run_without_the_register_keeps_its_old_answer(
    inputs: Inputs, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only a run that holds register files answers with a register code."""

    def refuse(*args: object, **kwargs: object) -> None:
        raise world.WorldInputError("WORLD_INPUT_OPERATION")

    monkeypatch.setattr(launch, "run_in_sandbox", refuse)
    layout = inputs[0].layout("build-world")
    with pytest.raises(launch.SandboxError) as caught:
        world._run_world_step(layout, ["invented"], 30, {}, {})
    assert str(caught.value) == world.STEP_SANDBOX_FAILED
    assert caught.value.cause == launch.SandboxError.cause
    with bundle(inputs) as held:
        refused(
            "WORLD_INPUT_OPERATION",
            lambda: world._run_world_step(
                layout,
                ["invented"],
                30,
                {},
                {},
                register_inputs=held,
                register_step="second",
            ),
        )


# Programs below are test fixtures only. Production inside programs are out of scope.
INSPECT = r"""
import errno, os
from pathlib import Path
root = Path("/register")
if (root / "bundle").exists():
    assert sorted(p.name for p in root.iterdir()) == ["activity_map.json", "bundle", "register.pin.json"]
    assert sorted(p.name for p in (root / "bundle").iterdir()) == ["manifest.json", "tables"]
    assert sorted(p.name for p in (root / "bundle/tables").iterdir()) == ["pub_register_company.parquet", "pub_register_snapshot.parquet"]
else:
    assert sorted(p.name for p in root.iterdir()) == ["snapshot"]
    assert sorted(p.name for p in (root / "snapshot").iterdir()) == ["coverage.json", "establishment.csv", "establishment_activity.csv", "feed_manifest.json", "legal_entity.csv"]
for path in root.rglob("*"):
    if path.is_file():
        assert path.read_bytes()
        try:
            path.write_bytes(b"no")
        except OSError as error:
            assert error.errno == errno.EROFS
        else:
            raise AssertionError("a register file was writable")
try:
    (root / "extra").write_bytes(b"no")
except OSError as error:
    assert error.errno == errno.EROFS
else:
    raise AssertionError("the register root was writable")
assert set(os.environ) == {"HOME", "PATH", "PWD", "PYTHONDONTWRITEBYTECODE", "EII_SANDBOX_PROFILE"}
"""


def program(
    fx: support.Fixture, body: str, name: str = "register_probe.py"
) -> list[str]:
    path = fx.root / "scripts/sandbox_inside" / name
    path.write_text(body)
    return launch.python_command(str(path))


@pytest.mark.sandbox
@pytest.mark.parametrize("role", ["bundle", "snapshot"])
def test_real_listing_and_erofs(inputs: Inputs, role: str) -> None:
    fx, _, _ = inputs
    with bundle(inputs) if role == "bundle" else snapshot(inputs) as held:
        result = launch.run_in_sandbox(
            "build-world",
            fx.layout("build-world"),
            program(fx, INSPECT + '\nprint("passed")\n'),
            register_inputs=held,
            register_step="second" if role == "bundle" else "snapshot",
        )
    assert (result.returncode, result.stdout, result.stderr) == (0, "passed\n", "")


@pytest.mark.sandbox
def test_swapped_source_is_not_mounted(inputs: Inputs) -> None:
    fx, staging, _ = inputs
    target = staging / BUNDLE["bundle_company"]
    real = world._judge_member

    def exchange(
        fd: int,
        folder: Path,
        status: os.stat_result,
        name: str,
        seen: set[tuple[int, int]],
    ) -> None:
        real(fd, folder, status, name, seen)
        if name == target.name:
            target.rename(staging.parent / "admitted-object")
            target.write_bytes(b"NEW-OBJECT-MUST-NOT-BE-READ")

    with patch.object(world, "_judge_member", exchange), bundle(inputs) as held:
        result = launch.run_in_sandbox(
            "build-world",
            fx.layout("build-world"),
            program(
                fx,
                'from pathlib import Path\nassert Path("/register/bundle/tables/pub_register_company.parquet").read_bytes() == b"INVENTED-REGISTER-SENTINELbundle_company"\nprint("passed")\n',
            ),
            register_inputs=held,
            register_step="second",
        )
    assert result.returncode == 0
    assert result.stdout == "passed\n"


@pytest.mark.sandbox
def test_world_steps_first_has_nothing_second_has_complete_set(inputs: Inputs) -> None:
    from test_sandbox_mounts import STEP_ONE, _decl, _install_steps, _write_set

    fx, staging, _ = inputs
    calibration = staging.parent / "calibration-set"
    _write_set(
        calibration,
        _decl([["companies", "companies.csv"], ["workforce", "workforce.csv"]]),
    )
    one = 'from pathlib import Path\nassert not Path("/register").exists()\n' + STEP_ONE
    two = (
        INSPECT
        + '\nimport os\nos.read(65, 4096)\nos.close(65)\nos.write(64, b"passed")\nos.close(64)\n'
    )
    first, second = _install_steps(fx, one, two)
    reader, writer = os.pipe()
    reviewed = digest((staging / BUNDLE["pin"]).read_bytes())
    os.write(writer, reviewed.encode())
    os.close(writer)
    before = support.descriptor_snapshot()
    real = launch._start
    starts: list[list[str]] = []

    def start(
        profile: tables.Profile,
        argv: list[str],
        descriptors: tuple[int, ...],
        timeout: float,
        extra: tuple[int, ...] = (),
    ) -> launch.SandboxResult:
        starts.append(list(argv))
        return real(profile, argv, descriptors, timeout, extra)

    try:
        with patch.object(launch, "_start", start):
            result = world.run_world_steps(
                "build-world",
                {world.SETTING: str(calibration), register.SETTING: str(staging)},
                fx.layout("build-world"),
                first,
                second,
                30,
                reviewed_pin_fd=reader,
            )
        assert result.code == "passed"
        assert len(starts) == 2
        assert not any(value.startswith("/register") for value in starts[0])
        assert "/register/register.pin.json" in starts[1]
        for sentinel in (str(staging), reviewed, SENTINEL, register.SETTING):
            assert all(sentinel not in " ".join(argv) for argv in starts)
        assert support.descriptor_snapshot() == before
    finally:
        os.close(reader)


@pytest.mark.sandbox
def test_snapshot_later_step_only_snapshot_and_private_digest(inputs: Inputs) -> None:
    fx, _, folder = inputs
    writable = folder.parent / "later-writable"
    writable.mkdir()
    body = (
        INSPECT
        + r"""
import hashlib
handed = b""
while part := os.read(65, 65):
    handed += part
os.close(65)
assert hashlib.sha256(Path("/register/snapshot/feed_manifest.json").read_bytes()).hexdigest().encode() == handed
os.write(64, b"passed")
os.close(64)
"""
    )
    before = support.descriptor_snapshot()
    assert (
        register.run_snapshot_step(
            fx.layout("build-world"),
            program(fx, body),
            folder,
            writable,
            digest((folder / "feed_manifest.json").read_bytes()),
        )
        == "passed"
    )
    assert support.descriptor_snapshot() == before


@pytest.mark.sandbox
def test_later_step_refuses_writable_snapshot_parent(inputs: Inputs) -> None:
    fx, _, given = inputs
    # The parent holds the snapshot alone: this overlap is the only fault.
    parent = given.parent / "invented-run"
    parent.mkdir()
    folder = given.rename(parent / "snapshot")
    refused(
        "WORLD_INPUT_ALIAS",
        lambda: register.run_snapshot_step(
            fx.layout("build-world"),
            program(fx, 'raise AssertionError("must not start")'),
            folder,
            parent,
            digest((folder / "feed_manifest.json").read_bytes()),
        ),
    )


def test_build_release_argv_unchanged(inputs: Inputs) -> None:
    fx, _, _ = inputs
    profile = launch.profile_named("build-release")
    interpreter = launch.interpreter_for(launch.current_venv())
    layout = fx.layout("build-release")
    descriptors = launch.open_sources(profile, layout, interpreter)
    try:
        command = launch.python_command("-c", "pass")
        old = launch.build_argv(profile, layout, interpreter, command, descriptors)
        absent = launch.build_argv(
            profile,
            layout,
            interpreter,
            command,
            descriptors,
            register_members={},
            register_step=None,
        )
        assert old == absent
        assert "/register" not in " ".join(old)
    finally:
        launch.close_all(descriptors)


@pytest.mark.parametrize(
    "step,roles",
    [("second", register.BUNDLE_ROLES), ("snapshot", register.SNAPSHOT_ROLES)],
)
@pytest.mark.parametrize("profile_name", ["build-world", "build-release"])
@pytest.mark.parametrize("fault", ["missing", "additional", "writable"])
def test_policy_each_register_place(
    inputs: Inputs, step: str, roles: tuple[str, ...], profile_name: str, fault: str
) -> None:
    fx, _, _ = inputs
    interpreter = launch.interpreter_for(launch.current_venv())
    profile = launch.profile_named(profile_name)
    layout = fx.layout(profile_name)
    with support.sandbox_argv(
        fx, profile_name, launch.python_command("-c", "pass")
    ) as (base, _):
        mounts = register.register_argv("build-world", step, dict.fromkeys(roles, 90))
        # Place the tested operations immediately before the writable vault.
        point = base.index(tables.WRITABLE_BIND)
        for role, destination in tables.REGISTER_MOUNT_ROLES:
            if role not in roles:
                continue
            modified = list(mounts)
            index = modified.index(destination)
            if fault == "missing":
                del modified[index - 2 : index + 1]
            elif fault == "writable":
                modified[index - 2] = "--bind-fd"
            else:
                modified[index + 1 : index + 1] = [
                    "--ro-bind-fd",
                    "90",
                    destination + ".extra",
                ]
            argv = [*base[:point], *modified, *base[point:]]
            judgement = policy.judge(
                policy.PolicyInput(
                    profile, layout, interpreter, argv, register_step=step
                )
            )
            assert judgement.problems, (role, profile_name, fault)
            assert any(
                "register" in problem or "sealed" in problem
                for problem in judgement.problems
            )


def test_policy_independent_of_profile_table(inputs: Inputs) -> None:
    fx = inputs[0]
    profile = launch.profile_named("build-world")
    layout = fx.layout("build-world")
    interpreter = launch.interpreter_for(launch.current_venv())
    with support.sandbox_argv(
        fx, "build-world", launch.python_command("-c", "pass")
    ) as (base, _):
        changed = tuple(
            (role, destination + ".moved")
            for role, destination in tables.REGISTER_MOUNT_ROLES
        )
        with patch.object(tables, "REGISTER_MOUNT_ROLES", changed):
            mounts = register.register_argv(
                "build-world", "second", dict.fromkeys(register.BUNDLE_ROLES, 90)
            )
            point = base.index(tables.WRITABLE_BIND)
            argv = [*base[:point], *mounts, *base[point:]]
            judgement = policy.judge(
                policy.PolicyInput(
                    profile, layout, interpreter, argv, register_step="second"
                )
            )
        assert judgement.problems
        assert any(
            "register manifest: missing" in problem for problem in judgement.problems
        )


def test_policy_valid_complete_sets(inputs: Inputs) -> None:
    fx = inputs[0]
    interpreter = launch.interpreter_for(launch.current_venv())
    profile = launch.profile_named("build-world")
    layout = fx.layout("build-world")
    with (
        support.sandbox_argv(
            fx, "build-world", launch.python_command("-c", "pass")
        ) as (base, _),
    ):
        for step, roles in (
            ("second", register.BUNDLE_ROLES),
            ("snapshot", register.SNAPSHOT_ROLES),
        ):
            mounts = register.register_argv(
                "build-world", step, dict.fromkeys(roles, 90)
            )
            point = base.index(tables.WRITABLE_BIND)
            argv = [*base[:point], *mounts, *base[point:]]
            assert (
                policy.judge(
                    policy.PolicyInput(
                        profile, layout, interpreter, argv, register_step=step
                    )
                ).problems
                == ()
            )


@pytest.mark.sandbox
@pytest.mark.parametrize(
    "fault,answer",
    [
        ("none", "passed"),
        ("manifest", "register_bundle_pin"),
        ("table", "register_bundle_table"),
        ("missing_cell", "frame_hash_mismatch"),
        ("changed_cell", "frame_hash_mismatch"),
        ("extra_cell", "frame_hash_mismatch"),
    ],
)
def test_inside_load_bundle_faults(inputs: Inputs, fault: str, answer: str) -> None:
    import importlib
    import subprocess

    import h3

    # Loaded by name: the strict type check reads `scripts` and no custodian test.
    stage_bundle = importlib.import_module(
        "custodian.tests.worldgen.invented_register"
    ).stage_bundle

    fx, staging, _ = inputs
    shutil.rmtree(staging / "register_bundle")
    (staging / "register_bundle_pin.json").unlink()
    projected, pin, cells = stage_bundle(staging.parent / "projection")
    for name in (
        "manifest.json",
        "tables/pub_register_company.parquet",
        "tables/pub_register_snapshot.parquet",
    ):
        target = staging / "register_bundle" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(projected / name, target)
    shutil.copyfile(pin, staging / "register_bundle_pin.json")
    # Copy tracked source only; neither caches nor ignored bytecode is read.
    repo = Path(__file__).resolve().parents[2]
    paths = (
        subprocess.run(
            ["git", "ls-files", "-z", "core/src", "custodian/src"],
            cwd=repo,
            check=True,
            capture_output=True,
        )
        .stdout.decode()
        .split("\0")
    )
    for name in filter(None, paths):
        target = fx.root / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(repo / name, target)
    frame = list(sorted(cells))
    other = next(
        h3.str_to_int(cell)
        for cell in h3.grid_disk(h3.int_to_str(frame[-1]), 1)
        if h3.str_to_int(cell) not in cells
    )
    if fault == "missing_cell":
        frame.pop()
    elif fault == "changed_cell":
        frame[-1] = other
    elif fault == "extra_cell":
        frame.append(other)
    (fx.layout("build-world").cache / "invented_cells.json").write_text(
        json.dumps(frame)
    )
    if fault == "manifest":
        target = staging / BUNDLE["bundle_manifest"]
        target.write_bytes(target.read_bytes() + b" ")
    elif fault == "table":
        target = staging / BUNDLE["bundle_company"]
        target.write_bytes(target.read_bytes() + b"changed")
    body = r"""
import json, sys
from pathlib import Path
root = Path(__file__).parents[2]
sys.path[:0] = [str(root / "core/src"), str(root / "custodian/src")]
from eii_custodian.publicdata.registers.bundle import load_bundle
from eii_custodian.publicdata.registers.contracts import RegisterError
# A frame refusal must precede every table read. A table mismatch must precede decoding.
import eii_custodian.publicdata.registers.bundle as module
original = module.read_parquet
calls = []
def read(body):
    calls.append(True)
    return original(body)
module.read_parquet = read
cells = frozenset(json.loads((root / "data/public_cache/invented_cells.json").read_bytes()))
try:
    load_bundle(Path("/register/bundle"), Path("/register/register.pin.json"), cells)
    print("passed")
except RegisterError as error:
    assert not calls
    print(str(error))
"""
    with bundle(inputs) as held:
        result = launch.run_in_sandbox(
            "build-world",
            fx.layout("build-world"),
            program(fx, body),
            register_inputs=held,
            register_step="second",
        )
    assert result.returncode == 0, result.stderr
    assert result.stdout == answer + "\n"
    assert result.stderr == ""
