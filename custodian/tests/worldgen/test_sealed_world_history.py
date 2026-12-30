"""Invented git histories only; never this clone and never a real scenario."""

from __future__ import annotations

import hashlib
import os
import subprocess
import tempfile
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
    git_environment,
    history,
    leak_tokens,
    scenario,
    schema_bytes,
)
from hypothesis import given, settings
from hypothesis import strategies as st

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
        public_cache_sha256="a" * 64,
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


# The tree of the run's commit, compared with the disk and the index by our own code.

SPECS = (COMMITMENT_PATH, SCHEMA_PATH)


def _tree(tmp_path: Path) -> tuple[Path, str, FrozenSpecs]:
    """An invented run commit with a plain file, a program, a link and a folder."""
    root, _head, _body = _ready(tmp_path)
    (root / "pkg").mkdir()
    (root / "pkg/mod.py").write_text("# invented module\n")
    (root / "tool.sh").write_text("#!/bin/sh\n")
    (root / "tool.sh").chmod(0o755)
    (root / "link").symlink_to("code.py")
    git(root, "add", "pkg/mod.py", "tool.sh", "link")
    git(root, "commit", "-qm", "test: invented tree")
    head = git(root, "rev-parse", "HEAD")
    return root, head, freeze_specs(root, head, SPECS)


def _set(root: Path, case: str) -> None:
    """One setting or index mark of the repository, with nothing changed."""
    if case in {"assume_unchanged", "skip_worktree"}:
        git(root, "update-index", "--" + case.replace("_", "-"), "code.py")
    elif case == "sparse":
        git(root, "sparse-checkout", "set", "--no-cone", "/*")
    elif case == "checkstat":
        git(root, "config", "core.checkStat", "minimal")
        git(root, "config", "core.trustctime", "false")
    elif case == "worktree_config":
        git(root, "config", "extensions.worktreeConfig", "true")
        git(root, "config", "--worktree", "core.fileMode", "false")
    elif case == "attribute_eol":
        (root / ".git/info/attributes").write_text("code.py text eol=lf\n")
    elif case == "split_index":
        git(root, "update-index", "--split-index")
    elif case == "untracked_cache":
        git(root, "config", "core.untrackedCache", "true")
        (root / ".git/info/exclude").write_text("*\n")
    elif case == "packed":
        git(root, "repack", "-adq")
        git(root, "commit-graph", "write", "--reachable", "--changed-paths")
        git(root, "multi-pack-index", "write")
    else:
        name, value = {
            "filemode": ("core.fileMode", "false"),
            "symlinks": ("core.symlinks", "false"),
            "line_end": ("core.autocrlf", "input"),
            "ignore_stat": ("core.ignoreStat", "true"),
            "ignore_submodules": ("diff.ignoreSubmodules", "all"),
            "abbrev": ("core.abbrev", "4"),
        }[case]
        git(root, "config", name, value)


SETTINGS = (
    "assume_unchanged",
    "skip_worktree",
    "sparse",
    "checkstat",
    "filemode",
    "symlinks",
    "worktree_config",
    "line_end",
    "attribute_eol",
)


def _hide(root: Path, tmp_path: Path, case: str) -> None:
    """Change one tracked file that is no specification where status stays silent."""
    code = root / "code.py"
    if case in SETTINGS and case != "sparse":
        _set(root, case)
    if case in {"assume_unchanged", "skip_worktree"}:
        code.write_text("# invented fixture changed\n")
    elif case == "sparse":
        git(root, "sparse-checkout", "set", "--no-cone", "/*", "!/code.py")
        assert not code.exists()
    elif case == "checkstat":
        os.utime(code, (1_000_000_000, 1_000_000_000))
        git(root, "update-index", "--refresh")
        size = code.stat().st_size
        code.write_text("# invented fixturE\n")
        assert code.stat().st_size == size
        os.utime(code, (1_000_000_000, 1_000_000_000))
    elif case in {"filemode", "worktree_config"}:
        code.chmod(0o755)
    elif case == "symlinks":
        (root / "link").unlink()
        (root / "link").write_text("code.py")
    elif case in {"line_end", "attribute_eol"}:
        code.write_bytes(b"# invented fixture\r\n")
    else:
        name = "pkg/mod.py" if case == "folder_link" else "code.py"
        git(root, "update-index", "--assume-unchanged", name)
        outside = tmp_path / "outside"
        if case == "gone":
            code.unlink()
        elif case == "folder":
            code.unlink()
            code.mkdir()
        elif case == "link":
            os.rename(code, outside)
            code.symlink_to(outside)
        else:
            os.rename(root / "pkg", outside)
            (root / "pkg").symlink_to(outside)


@pytest.mark.parametrize("case", [*SETTINGS, "gone", "folder", "link", "folder_link"])
def test_change_hidden_from_status_refuses(tmp_path: Path, case: str) -> None:
    root, head, _expected = _tree(tmp_path)
    _hide(root, tmp_path, case)
    _refusal(lambda: freeze_specs(root, head, SPECS), "SPEC_CHANGED")


@pytest.mark.parametrize(
    "case",
    [
        *SETTINGS,
        "split_index",
        "untracked_cache",
        "ignore_stat",
        "ignore_submodules",
        "packed",
        "abbrev",
    ],
)
def test_setting_with_nothing_changed_passes(tmp_path: Path, case: str) -> None:
    root, head, expected = _tree(tmp_path)
    _set(root, case)
    assert freeze_specs(root, head, SPECS) == expected
    (root / "untracked.txt").write_text("invented untracked file\n")
    assert freeze_specs(root, head, SPECS) == expected


def _nested(tmp_path: Path, deeper: bool = False) -> tuple[Path, str, FrozenSpecs]:
    root, _head, _body = _ready(tmp_path)
    nested = root / "nested"
    history(nested)
    if deeper:
        history(nested / "inner")
        git(nested, "add", "inner")
        git(nested, "commit", "-qm", "test: invented inner gitlink")
    git(root, "add", "nested")
    git(root, "commit", "-qm", "test: invented gitlink")
    head = git(root, "rev-parse", "HEAD")
    return root, head, freeze_specs(root, head, (SCHEMA_PATH,))


@pytest.mark.parametrize("deeper", [False, True])
def test_clean_nested_repository_passes(tmp_path: Path, deeper: bool) -> None:
    root, head, expected = _nested(tmp_path, deeper)
    assert expected.run_commit == head
    assert freeze_specs(root, head, (SCHEMA_PATH,)) == expected


@pytest.mark.parametrize(
    "case", ["ignore_all", "own_mark", "other_commit", "deeper", "absent", "linked"]
)
def test_changed_nested_repository_refuses(tmp_path: Path, case: str) -> None:
    root, head, _expected = _nested(tmp_path, deeper=case == "deeper")
    nested = root / "nested"
    if case == "own_mark":
        git(nested, "update-index", "--assume-unchanged", "code.py")
    else:
        git(root, "config", "diff.ignoreSubmodules", "all")
    if case == "other_commit":
        git(nested, "commit", "--allow-empty", "-qm", "test: invented later commit")
    elif case == "absent":
        os.rename(nested / ".git", tmp_path / "taken")
    elif case == "linked":
        os.rename(nested, tmp_path / "taken")
        nested.symlink_to(tmp_path / "taken")
    else:
        changed = nested / ("inner/code.py" if case == "deeper" else "code.py")
        changed.write_text("# altered invented nested code\n")
    _refusal(lambda: freeze_specs(root, head, (SCHEMA_PATH,)), "SPEC_CHANGED")


def test_nested_settings_are_read_before_its_disk(tmp_path: Path) -> None:
    root, head, _expected = _nested(tmp_path)
    nested = root / "nested"
    marker = tmp_path / "ran"
    program = tmp_path / "program"
    program.write_text(f"#!/bin/sh\nprintf ran > '{marker}'\ncat\n")
    program.chmod(0o700)
    git(nested, "config", "filter.invented.clean", str(program))
    (nested / ".git/info/attributes").write_text("code.py filter=invented\n")
    os.utime(nested / "code.py", (1_000_000_000, 1_000_000_000))
    _refusal(lambda: freeze_specs(root, head, (SCHEMA_PATH,)), "SPEC_HISTORY", marker)


@pytest.mark.parametrize("limit", [1, 2])
def test_nesting_beyond_the_limit_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, limit: int
) -> None:
    from eii_custodian.worldgen import history as module

    root, head, expected = _nested(tmp_path, deeper=True)
    monkeypatch.setattr(module, "NESTED_LIMIT", limit, raising=False)
    if limit == 2:
        assert freeze_specs(root, head, (SCHEMA_PATH,)) == expected
    else:
        _refusal(lambda: freeze_specs(root, head, (SCHEMA_PATH,)), "SPEC_HISTORY")


def test_specification_removed_and_brought_back_refuses(tmp_path: Path) -> None:
    root, _head, body = _ready(tmp_path)
    git(root, "rm", "-q", COMMITMENT_PATH)
    git(root, "commit", "-qm", "test: specification removed")
    (root / COMMITMENT_PATH).parent.mkdir(parents=True, exist_ok=True)
    (root / COMMITMENT_PATH).write_bytes(commitments(body))
    git(root, "add", COMMITMENT_PATH)
    git(root, "commit", "-qm", "test: specification brought back")
    (root / "code.py").write_text("# invented fixture, later\n")
    git(root, "add", "code.py")
    git(root, "commit", "-qm", "test: run after the return")
    head = git(root, "rev-parse", "HEAD")
    _refusal(lambda: freeze_specs(root, head, SPECS), "SPEC_HISTORY")


def test_staged_change_with_the_disk_restored_refuses(tmp_path: Path) -> None:
    root, head, _expected = _tree(tmp_path)
    code = root / "code.py"
    original = code.read_bytes()
    code.write_text("# invented fixture staged\n")
    git(root, "add", "code.py")
    code.write_bytes(original)
    _refusal(lambda: freeze_specs(root, head, SPECS), "SPEC_CHANGED")


def _loose(root: Path, name: str) -> Path:
    return root / ".git/objects" / name[:2] / name[2:]


def _specification_at_run(tmp_path: Path) -> tuple[Path, str, str]:
    """The run commit itself introduces the specification; another root holds it too."""
    root = tmp_path / "repo"
    history(root)
    commitment = root / COMMITMENT_PATH
    commitment.parent.mkdir(parents=True)
    commitment.write_bytes(commitments(canonical(scenario())))
    git(root, "add", COMMITMENT_PATH)
    git(root, "commit", "-qm", "test: specification at run")
    head = git(root, "rev-parse", "HEAD")
    past = "2001-01-01T00:00:00Z"
    other = subprocess.run(
        ["git", "-C", str(root), "commit-tree", head + "^{tree}", "-m", "test: other"],
        check=True,
        capture_output=True,
        env=git_environment() | {"GIT_AUTHOR_DATE": past, "GIT_COMMITTER_DATE": past},
    )
    return root, head, other.stdout.decode().strip()


def _false_graph(root: Path, head: str, other: str) -> None:
    """Rewrite the commit graph file: the run commit and its parent name another one."""
    git(root, "update-ref", "refs/heads/other", other)
    git(root, "commit-graph", "write", "--reachable")
    path = root / ".git/objects/info/commit-graph"
    data = bytearray(path.read_bytes())
    assert data[:4] == b"CGPH"
    chunks = {}
    for index in range(data[6] + 1):
        entry = data[8 + 12 * index : 20 + 12 * index]
        chunks[bytes(entry[:4])] = int.from_bytes(entry[4:], "big")
    fanout = chunks[b"OIDF"] + 255 * 4
    total = int.from_bytes(data[fanout : fanout + 4], "big")
    names = [
        data[chunks[b"OIDL"] + 20 * index : chunks[b"OIDL"] + 20 * index + 20].hex()
        for index in range(total)
    ]
    for name in (head, git(root, "rev-parse", head + "~1")):
        parent = chunks[b"CDAT"] + 36 * names.index(name) + 20
        data[parent : parent + 4] = names.index(other).to_bytes(4, "big")
    data[-20:] = hashlib.sha1(bytes(data[:-20]), usedforsecurity=False).digest()
    path.unlink()
    path.write_bytes(data)


def test_false_commit_graph_cannot_age_a_specification(tmp_path: Path) -> None:
    root, head, other = _specification_at_run(tmp_path)
    _refusal(lambda: freeze_specs(root, head, SPECS), "SPEC_NOT_BEFORE_RUN")
    _false_graph(root, head, other)
    _refusal(lambda: freeze_specs(root, head, SPECS), "SPEC_NOT_BEFORE_RUN")


def test_shallow_history_refuses(tmp_path: Path) -> None:
    root, cut, _body = _ready(tmp_path)
    (root / "later.py").write_text("# invented later file\n")
    git(root, "add", "later.py")
    git(root, "commit", "-qm", "test: run after the cut")
    head = git(root, "rev-parse", "HEAD")
    freeze_specs(root, head, SPECS)
    (root / ".git/shallow").write_text(cut + "\n")
    _refusal(lambda: freeze_specs(root, head, SPECS), "SPEC_HISTORY")


def test_missing_object_is_never_fetched(tmp_path: Path) -> None:
    root, head, _body = _ready(tmp_path)
    blob = git(root, "rev-parse", head + ":" + SCHEMA_PATH)
    marker = tmp_path / "ran"
    program = tmp_path / "program"
    program.write_text(f"#!/bin/sh\nprintf ran > '{marker}'\nexit 1\n")
    program.chmod(0o700)
    source = tmp_path / "source"
    source.mkdir()
    git(source, "init", "-q")
    git(root, "config", "remote.invented.url", str(source))
    git(root, "config", "remote.invented.promisor", "true")
    git(root, "config", "remote.invented.uploadpack", str(program))
    git(root, "config", "extensions.partialClone", "invented")
    _loose(root, blob).unlink()
    _refusal(lambda: freeze_specs(root, head, SPECS), "SPEC_HISTORY", marker)


@pytest.mark.parametrize("forged", ["commit", "folder", "alternate"])
def test_forged_object_in_the_past_cannot_age_a_specification(
    tmp_path: Path, forged: str
) -> None:
    root, head, other = _specification_at_run(tmp_path)
    prior = git(root, "rev-parse", head + "~1")
    judged = root
    if forged == "alternate":
        judged = tmp_path / "clone"
        git(tmp_path, "clone", "-q", "--shared", str(root), str(judged))
        assert (judged / ".git/objects/info/alternates").exists()
        _refusal(lambda: freeze_specs(judged, head, SPECS), "SPEC_NOT_BEFORE_RUN")
    if forged != "folder":
        true_name = prior
        false_name = git(
            root, "commit-tree", head + "^{tree}", "-p", other, "-m", "test: forged"
        )
    else:
        true_name = git(root, "rev-parse", prior + "^{tree}")
        false_name = git(root, "rev-parse", head + "^{tree}")
    body = _loose(root, false_name).read_bytes()
    _loose(root, true_name).unlink()
    _loose(root, true_name).write_bytes(body)
    _refusal(lambda: freeze_specs(judged, head, SPECS), "SPEC_HISTORY")


def test_caller_git_names_never_reach_git(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eii_custodian.worldgen import history as module

    root, head, expected = _tree(tmp_path)
    empty = tmp_path / "empty"
    empty.mkdir()
    trace = tmp_path / "trace"
    hostile = {
        "GIT_INDEX_FILE": str(empty / "index"),
        "GIT_OBJECT_DIRECTORY": str(empty),
        "GIT_ALTERNATE_OBJECT_DIRECTORIES": str(empty),
        "GIT_COMMON_DIR": str(empty),
        "GIT_SHALLOW_FILE": str(empty / "shallow"),
        "GIT_GRAFT_FILE": str(empty / "grafts"),
        "GIT_NAMESPACE": "invented",
        "GIT_CONFIG_COUNT": "1",
        "GIT_CONFIG_KEY_0": "core.commitGraph",
        "GIT_CONFIG_VALUE_0": "true",
        "GIT_CONFIG_PARAMETERS": "'core.fsmonitor=true'",
        "GIT_EXEC_PATH": str(empty),
        "GIT_TRACE": str(trace),
        "GIT_TRACE2": str(trace),
        "GIT_NO_LAZY_FETCH": "0",
        "GIT_NO_REPLACE_OBJECTS": "0",
        "GIT_ICASE_PATHSPECS": "1",
    }
    for name, value in hostile.items():
        monkeypatch.setenv(name, value)
    original = module.subprocess.run
    leaked: set[str] = set()

    def inspect(*args: object, **kwargs: object) -> object:
        env = kwargs["env"]
        assert isinstance(env, dict)
        leaked.update(name for name, value in hostile.items() if env.get(name) == value)
        return original(*args, **kwargs)  # type: ignore[call-overload]

    monkeypatch.setattr(module.subprocess, "run", inspect)
    try:
        actual = freeze_specs(root, head, SPECS)
    except SealedWorldError:
        actual = None
    assert leaked == set()
    assert actual == expected
    assert not trace.exists()


def test_entry_name_that_leads_out_of_the_folder_refuses(tmp_path: Path) -> None:
    from eii_custodian.worldgen import history as module

    root, head, _expected = _tree(tmp_path)
    entry = (b"100644", git(root, "rev-parse", head + ":code.py"))
    (tmp_path / "code.py").write_bytes((root / "code.py").read_bytes())
    assert module._same_on_disk(root, {b"code.py": entry}) == []
    for name in (
        b"../code.py",
        b"pkg/../code.py",
        b"./code.py",
        os.fsencode(root / "code.py"),
    ):
        _refusal(
            lambda name=name: module._same_on_disk(root, {name: entry}),  # type: ignore[misc]
            "SPEC_CHANGED",
        )


def test_forged_folder_object_cannot_hide_a_change(tmp_path: Path) -> None:
    root, head, _expected = _tree(tmp_path)
    true_tree = git(root, "rev-parse", head + ":pkg")
    (root / "pkg/mod.py").write_text("# invented module forged\n")
    git(root, "add", "pkg/mod.py")
    false_tree = git(root, "rev-parse", git(root, "write-tree") + ":pkg")
    body = _loose(root, false_tree).read_bytes()
    _loose(root, true_tree).unlink()
    _loose(root, true_tree).write_bytes(body)
    _refusal(lambda: freeze_specs(root, head, SPECS), "SPEC_HISTORY")


ENTRY = st.tuples(
    st.sampled_from(["file", "program", "link"]), st.binary(min_size=1, max_size=40)
)


def _write(path: Path, kind: str, body: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if kind == "link":
        os.symlink(body.hex(), path)
    else:
        path.write_bytes(body)
        path.chmod(0o755 if kind == "program" else 0o644)


def _change(path: Path, kind: str, body: bytes, change: str, outside: Path) -> None:
    """Exactly one change: a byte, the executable bit, the kind or the name."""
    if change == "name":
        os.rename(path, path.with_name(path.name + "-moved"))
        return
    path.unlink()
    if change == "byte":
        _write(path, kind, bytes([body[0] ^ 1]) + body[1:])
    elif change == "bit" and kind != "link":
        _write(path, "file" if kind == "program" else "program", body)
    elif kind == "link":
        path.write_text(body.hex())
    else:
        _write(outside, kind, body)
        path.symlink_to(outside)


@settings(max_examples=20, deadline=None)
@given(
    entries=st.dictionaries(
        st.sampled_from(["a", "b", "c/d", "c/e", "f/g/h"]), ENTRY, min_size=1
    ),
    data=st.data(),
)
def test_any_one_change_of_an_invented_tree_refuses(
    entries: dict[str, tuple[str, bytes]], data: st.DataObject
) -> None:
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder) / "repo"
        history(root)
        for name, (kind, body) in entries.items():
            _write(root / "tree" / name, kind, body)
        git(root, "add", "tree")
        git(root, "commit", "-qm", "test: invented tree")
        head = git(root, "rev-parse", "HEAD")
        names = ["tree/" + name for name in entries]
        git(root, "update-index", "--assume-unchanged", *names)
        expected = freeze_specs(root, head, (SCHEMA_PATH,))
        name = data.draw(st.sampled_from(sorted(entries)))
        change = data.draw(st.sampled_from(["byte", "bit", "kind", "name"]))
        _change(root / "tree" / name, *entries[name], change, Path(folder) / "outside")
        _refusal(lambda: freeze_specs(root, head, (SCHEMA_PATH,)), "SPEC_CHANGED")
        assert expected.run_commit == head
