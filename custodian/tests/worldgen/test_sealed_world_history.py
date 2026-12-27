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
