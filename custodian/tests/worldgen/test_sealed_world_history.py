"""Invented git histories only; never this clone and never a real scenario."""

from __future__ import annotations

from pathlib import Path

import pytest
from custodian.tests.worldgen.sealed_world_helpers import (
    COMMITMENT_PATH,
    EXCLUDED_CELLS,
    FRAME_CELLS,
    SCHEMA_PATH,
    canonical,
    commitments,
    git,
    history,
    leak_tokens,
    scenario,
    schema_bytes,
)

from eii_custodian.worldgen.history import FrozenSpecs, freeze_specs, verify_specs
from eii_custodian.worldgen.scenario import admit_committed_scenario
from eii_custodian.worldgen.sealed import SealedWorldError


def _shown(error: BaseException) -> str:
    parts = [str(error), repr(error), str(getattr(error, "args", ()))]
    cause = error.__cause__
    context = error.__context__
    if cause is not None:
        parts.extend([str(cause), repr(cause), str(getattr(cause, "args", ()))])
    if context is not None:
        parts.extend([str(context), repr(context), str(getattr(context, "args", ()))])
    return "\n".join(parts)


def assert_closed(error: BaseException, code: str) -> None:
    assert isinstance(error, SealedWorldError)
    assert str(error) == code
    assert error.args == (code,)
    assert error.__cause__ is None
    assert error.__context__ is None
    shown = _shown(error)
    for token in leak_tokens():
        assert token not in shown


def _ready(tmp_path: Path) -> tuple[Path, str, bytes]:
    body = canonical(scenario())
    root = tmp_path / "repo"
    _, head = history(root, {COMMITMENT_PATH: commitments(body)})
    return root, head, body


def test_specification_from_an_earlier_commit_passes(tmp_path: Path) -> None:
    root, head, body = _ready(tmp_path)
    frozen = freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    verify_specs(root, frozen)
    admitted = admit_committed_scenario(
        root,
        frozen,
        body=body,
        commitment_body=commitments(body),
        world="W0",
        frame_cells=FRAME_CELLS,
        excluded_cells=EXCLUDED_CELLS,
    )
    assert admitted.world == "W0"


def test_specification_from_the_runs_own_commit_refuses(tmp_path: Path) -> None:
    root = tmp_path / "repo"
    root.mkdir()
    git(root, "init", "-q")
    schema = root / SCHEMA_PATH
    schema.parent.mkdir(parents=True, exist_ok=True)
    schema.write_bytes(schema_bytes())
    git(root, "add", SCHEMA_PATH)
    git(root, "commit", "-qm", "test: schema only")
    body = canonical(scenario())
    commitment = root / COMMITMENT_PATH
    commitment.parent.mkdir(parents=True, exist_ok=True)
    commitment.write_bytes(commitments(body))
    git(root, "add", COMMITMENT_PATH)
    git(root, "commit", "-qm", "test: run introduces specification")
    head = git(root, "rev-parse", "HEAD")
    with pytest.raises(SealedWorldError, match=r"^SPEC_NOT_BEFORE_RUN$") as caught:
        freeze_specs(root, head, (COMMITMENT_PATH,))
    assert_closed(caught.value, "SPEC_NOT_BEFORE_RUN")


def test_changed_specification_refuses(tmp_path: Path) -> None:
    root, head, body = _ready(tmp_path)
    freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    (root / COMMITMENT_PATH).write_bytes(commitments(body) + b" ")
    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$") as caught:
        freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    assert_closed(caught.value, "SPEC_CHANGED")


def test_removed_specification_refuses(tmp_path: Path) -> None:
    root, head, _body = _ready(tmp_path)
    (root / COMMITMENT_PATH).unlink()
    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$") as caught:
        freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    assert_closed(caught.value, "SPEC_CHANGED")


def test_link_in_place_of_a_file_refuses(tmp_path: Path) -> None:
    root, head, body = _ready(tmp_path)
    target = tmp_path / "outside.json"
    target.write_bytes(commitments(body))
    path = root / COMMITMENT_PATH
    path.unlink()
    path.symlink_to(target)
    git(root, "update-index", "--assume-unchanged", COMMITMENT_PATH)
    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$") as caught:
        freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    assert_closed(caught.value, "SPEC_CHANGED")


def test_tree_with_an_uncommitted_change_refuses(tmp_path: Path) -> None:
    root, head, _body = _ready(tmp_path)
    (root / "code.py").write_text("# invented fixture changed\n")
    with pytest.raises(SealedWorldError, match=r"^SPEC_CHANGED$") as caught:
        freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    assert_closed(caught.value, "SPEC_CHANGED")


def test_git_ignores_dir_work_tree_and_user_setting(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root, head, _body = _ready(tmp_path)
    other = tmp_path / "other"
    other.mkdir()
    git(other, "init", "-q")
    (other / "decoy.txt").write_text("invented decoy\n")
    git(other, "add", "decoy.txt")
    git(other, "commit", "-qm", "test: other repository")
    home = tmp_path / "home"
    home.mkdir()
    (home / ".gitconfig").write_text("[core]\n\tabbrev = 4\n[log]\n\tdate = raw\n")
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(home / ".gitconfig"))
    frozen = freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    assert frozen.run_commit == head
    assert {item.name for item in frozen.files} == {COMMITMENT_PATH, SCHEMA_PATH}


def test_code_spec_history_from_a_short_commit(tmp_path: Path) -> None:
    root, _head, _body = _ready(tmp_path)
    with pytest.raises(SealedWorldError, match=r"^SPEC_HISTORY$") as caught:
        freeze_specs(root, "abc", (COMMITMENT_PATH,))
    assert_closed(caught.value, "SPEC_HISTORY")


def test_code_spec_not_before_run(tmp_path: Path) -> None:
    test_specification_from_the_runs_own_commit_refuses(tmp_path)


def test_code_spec_changed(tmp_path: Path) -> None:
    test_changed_specification_refuses(tmp_path)


def test_verify_specs_refuses_a_foreign_object(tmp_path: Path) -> None:
    root, _head, _body = _ready(tmp_path)
    with pytest.raises(SealedWorldError, match=r"^SPEC_HISTORY$") as caught:
        verify_specs(root, FrozenSpecs("a" * 40, ()))  # type: ignore[arg-type]
    assert_closed(caught.value, "SPEC_HISTORY")


def test_verify_specs_foreign_object_branch(tmp_path: Path) -> None:
    root, _head, _body = _ready(tmp_path)
    _refusal(lambda: verify_specs(root, object()), "SPEC_HISTORY")  # type: ignore[arg-type]


def _refusal(call: object, code: str, marker: Path | None = None) -> None:
    try:
        call()  # type: ignore[operator]
    except Exception as error:
        if marker is not None:
            assert not marker.exists()
        assert_closed(error, code)
    else:
        if marker is not None:
            assert not marker.exists()
        pytest.fail("expected " + code)


@pytest.mark.parametrize("entry", ["absolute", "empty"])
def test_caller_path_cannot_select_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, entry: str
) -> None:
    root, head, _body = _ready(tmp_path)
    expected = freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    decoy = tmp_path / "decoy"
    decoy.mkdir()
    marker = decoy / "ran"
    program = decoy / "git"
    program.write_text(f"#!/bin/sh\nprintf ran > '{marker}'\n")
    program.chmod(0o700)
    monkeypatch.chdir(decoy)
    monkeypatch.setenv(
        "PATH", (str(decoy) if entry == "absolute" else "") + ":/usr/bin:/bin"
    )
    try:
        actual = freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    except SealedWorldError:
        actual = None
    assert not marker.exists()
    assert actual == expected


def test_fixed_git_search_has_no_executable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eii_custodian.worldgen import history as module

    root, head, _body = _ready(tmp_path)
    original = module.shutil.which

    def only_fixed_path(name: str, *, path: str | None = None) -> str | None:
        if path is None:
            return original(name)
        assert all(Path(part).is_absolute() for part in path.split(":"))
        return None

    monkeypatch.setattr(module.shutil, "which", only_fixed_path)
    _refusal(lambda: freeze_specs(root, head, (SCHEMA_PATH,)), "SPEC_HISTORY")
    _refusal(module._git_binary, "SPEC_HISTORY")


@pytest.mark.parametrize("attack", ["run_replace", "prior_replace", "graft"])
def test_history_ignores_alternate_pasts(tmp_path: Path, attack: str) -> None:
    root, head, _body = _ready(tmp_path)
    expected = freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    prior = git(root, "rev-parse", "HEAD~1")
    if attack == "graft":
        (root / ".git/info/grafts").write_text(head + "\n")
    else:
        target = head if attack == "run_replace" else prior
        alternate = git(
            root, "commit-tree", target + "^{tree}", "-m", "test: alternate origin"
        )
        substitute = git(
            root,
            "commit-tree",
            target + "^{tree}",
            "-p",
            alternate,
            "-m",
            "test: alternative past",
        )
        git(root, "replace", target, substitute)
    try:
        actual = freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    except SealedWorldError:
        actual = None
    assert actual == expected


@pytest.mark.parametrize("attack", ["run_replace", "prior_replace", "graft"])
def test_alternate_past_cannot_age_a_runs_specification(
    tmp_path: Path, attack: str
) -> None:
    root, _head, body = _ready(tmp_path)
    (root / COMMITMENT_PATH).write_bytes(commitments(body) + b" ")
    git(root, "add", COMMITMENT_PATH)
    git(root, "commit", "-qm", "test: specification at run")
    head = git(root, "rev-parse", "HEAD")
    prior = git(root, "rev-parse", "HEAD~1")
    alternate = git(
        root, "commit-tree", head + "^{tree}", "-m", "test: invented older tree"
    )
    if attack == "graft":
        (root / ".git/info/grafts").write_text(head + " " + alternate + "\n")
    else:
        target = head if attack == "run_replace" else prior
        substitute = git(
            root,
            "commit-tree",
            head + "^{tree}",
            "-p",
            alternate,
            "-m",
            "test: altered ancestry",
        )
        git(root, "replace", target, substitute)
    _refusal(
        lambda: freeze_specs(root, head, (COMMITMENT_PATH,)), "SPEC_NOT_BEFORE_RUN"
    )


def test_repository_worktree_cannot_hide_changed_code(tmp_path: Path) -> None:
    import shutil

    root, head, _body = _ready(tmp_path)
    clean = tmp_path / "clean"
    shutil.copytree(root, clean)
    git(root, "config", "core.worktree", str(clean))
    (root / "code.py").write_text("# altered invented code\n")
    _refusal(lambda: freeze_specs(root, head, (SCHEMA_PATH,)), "SPEC_CHANGED")


@pytest.mark.parametrize(
    "setting", ["fsmonitor", "filter", "included_filter", "signature", "hooks"]
)
def test_repository_programs_never_start(tmp_path: Path, setting: str) -> None:
    root, head, _body = _ready(tmp_path)
    expected = freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    marker = tmp_path / "ran"
    program = tmp_path / "program"
    program.write_text(f"#!/bin/sh\nprintf ran > '{marker}'\nexit 1\n")
    program.chmod(0o700)
    if setting == "fsmonitor":
        git(root, "config", "core.fsmonitor", str(program))
    elif setting in {"filter", "included_filter"}:
        (root / ".git/info/attributes").write_text("code.py filter=invented\n")
        if setting == "filter":
            git(root, "config", "filter.invented.clean", str(program))
        else:
            include = tmp_path / "included.config"
            include.write_text(f'[filter "invented"]\n clean = {program}\n')
            git(root, "config", "include.path", str(include))
        (root / "code.py").write_text("# changed to trigger filter\n")
    elif setting == "signature":
        prior = git(root, "rev-parse", "HEAD~1")
        headers, message = git(root, "cat-file", "commit", prior).split("\n\n", 1)
        signed = tmp_path / "invented-commit"
        signed.write_text(
            headers
            + "\ngpgsig -----BEGIN PGP SIGNATURE-----\n \n U1lOLUlOVkVOVEVE\n -----END PGP SIGNATURE-----\n\n"
            + message
            + "\n"
        )
        signed_prior = git(root, "hash-object", "-t", "commit", "-w", str(signed))
        head = git(
            root,
            "commit-tree",
            head + "^{tree}",
            "-p",
            signed_prior,
            "-m",
            "test: run after signature",
        )
        git(root, "update-ref", "HEAD", head)
        expected = freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
        git(root, "config", "log.showSignature", "true")
        git(root, "config", "gpg.program", str(program))
    else:
        hooks = tmp_path / "hooks"
        hooks.mkdir()
        (hooks / "post-index-change").symlink_to(program)
        git(root, "config", "core.hooksPath", str(hooks))
    if setting in {"filter", "included_filter"}:
        _refusal(
            lambda: freeze_specs(root, head, (SCHEMA_PATH,)), "SPEC_HISTORY", marker
        )
    else:
        try:
            actual = freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
        except SealedWorldError:
            actual = None
        assert not marker.exists()
        assert actual == expected


def test_nested_folder_is_not_a_repository_root(tmp_path: Path) -> None:
    root, head, _body = _ready(tmp_path)
    nested = root / "nested"
    nested.mkdir()
    _refusal(lambda: freeze_specs(nested, head, (SCHEMA_PATH,)), "SPEC_HISTORY")


def test_linked_worktree_passes(tmp_path: Path) -> None:
    root, head, _body = _ready(tmp_path)
    expected = freeze_specs(root, head, (COMMITMENT_PATH, SCHEMA_PATH))
    linked = tmp_path / "linked"
    git(root, "worktree", "add", "--detach", str(linked), head)
    assert (linked / ".git").is_file()
    assert freeze_specs(linked, head, (COMMITMENT_PATH, SCHEMA_PATH)) == expected


@pytest.mark.parametrize("argument", ["root", "run_commit", "names", "name"])
@pytest.mark.parametrize("value", [None, 7, object(), [], {}])
def test_freeze_wrong_types_are_closed(
    tmp_path: Path, argument: str, value: object
) -> None:
    root, head, _body = _ready(tmp_path)
    args: dict[str, object] = dict(root=root, run_commit=head, names=(SCHEMA_PATH,))
    args[argument if argument != "name" else "names"] = (
        value if argument != "name" else (value,)
    )
    _refusal(lambda: freeze_specs(**args), "SPEC_HISTORY")  # type: ignore[arg-type]


@pytest.mark.parametrize("damage", ["files", "file", "commit", "name"])
def test_damaged_frozen_fields_are_closed(tmp_path: Path, damage: str) -> None:
    from eii_custodian.worldgen.history import SpecFile

    root, head, _body = _ready(tmp_path)
    frozen = FrozenSpecs(head, ())
    if damage == "files":
        frozen = FrozenSpecs(head, None)  # type: ignore[arg-type]
    elif damage == "file":
        frozen = FrozenSpecs(head, (object(),))  # type: ignore[arg-type]
    elif damage == "commit":
        frozen = FrozenSpecs(None, (SpecFile(SCHEMA_PATH, "a" * 64, head, ()),))  # type: ignore[arg-type]
    else:
        frozen = FrozenSpecs(head, (SpecFile(None, "a" * 64, head, ()),))  # type: ignore[arg-type]
    _refusal(lambda: verify_specs(root, frozen), "SPEC_HISTORY")


def test_git_binary_requires_an_absolute_name(monkeypatch: pytest.MonkeyPatch) -> None:
    from eii_custodian.worldgen import history as module

    monkeypatch.setattr(module.shutil, "which", lambda *args, **kwargs: "git")
    _refusal(module._git_binary, "SPEC_HISTORY")


def test_git_child_uses_the_fixed_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eii_custodian.worldgen import history as module

    root, head, _body = _ready(tmp_path)
    original = module.subprocess.run
    seen = []

    def inspect(*args: object, **kwargs: object) -> object:
        env = kwargs["env"]
        assert isinstance(env, dict)
        assert env["PATH"] == "/usr/bin:/bin"
        assert all(Path(part).is_absolute() for part in env["PATH"].split(":"))
        seen.append(True)
        return original(*args, **kwargs)  # type: ignore[call-overload]

    monkeypatch.setattr(module.subprocess, "run", inspect)
    assert freeze_specs(root, head, (SCHEMA_PATH,)).run_commit == head
    assert seen


@pytest.mark.parametrize("damage", ["sha256", "introduced_commit", "versions"])
def test_other_damaged_frozen_fields_refuse(tmp_path: Path, damage: str) -> None:
    from dataclasses import replace

    root, head, _body = _ready(tmp_path)
    valid = freeze_specs(root, head, (SCHEMA_PATH,))
    file = replace(valid.files[0], **{damage: None})
    _refusal(lambda: verify_specs(root, FrozenSpecs(head, (file,))), "SPEC_CHANGED")


def test_dirty_tracked_submodule_still_refuses(tmp_path: Path) -> None:
    root, _head, _body = _ready(tmp_path)
    nested = root / "nested"
    history(nested)
    git(root, "add", "nested")
    git(root, "commit", "-qm", "test: invented gitlink")
    head = git(root, "rev-parse", "HEAD")
    freeze_specs(root, head, (SCHEMA_PATH,))
    (nested / "code.py").write_text("# altered invented nested code\n")
    _refusal(lambda: freeze_specs(root, head, (SCHEMA_PATH,)), "SPEC_CHANGED")
