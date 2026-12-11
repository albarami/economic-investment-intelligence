"""Shell refusals, offline execution, and the places-stage call."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest import (
    ROOT,
    Slot,
    load_module,
    module_sha,
    reason,
    run,
    shell,
)

BANNED = ("run" + "_steps", "Prod" + "uction", "assembly_" + "replay")


def _stub(path: Path, body: str) -> str:
    path.write_text(body, encoding="utf-8")
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _fake_uv(directory: Path) -> dict[str, str]:
    directory.mkdir(parents=True, exist_ok=True)
    real = run(["bash", "-lc", "command -v uv"]).stdout.strip()
    script = directory / "uv"
    script.write_text(
        "#!/bin/bash\n"
        f'printf "%s\\n" "$*" >> "{directory / "uv.log"}"\n'
        'if [ -n "${UV_OFFLINE+x}" ]; then\n'
        f'  printf "UV_OFFLINE=%s\\n" "$UV_OFFLINE" >> "{directory / "uv.log"}"\n'
        "else\n"
        f'  printf "UV_OFFLINE=unset\\n" >> "{directory / "uv.log"}"\n'
        "fi\n"
        f'exec {real} "$@"\n',
        encoding="utf-8",
    )
    script.chmod(0o755)
    env = os.environ.copy()
    env.pop("UV_OFFLINE", None)
    env["PATH"] = str(directory) + os.pathsep + env.get("PATH", "")
    return env


def test_proof_sources_do_not_name_assembly_entries() -> None:
    """No proof helper names an assembly entry."""
    found: list[str] = []
    for path in (ROOT / "proof").iterdir():
        if path.suffix not in {".py", ".sh"}:
            continue
        text = path.read_text(encoding="utf-8")
        for word in BANNED:
            if word in text:
                found.append(path.name)
    assert found == []


def test_shell_names_offline_and_module_hash() -> None:
    """The wrapper itself names offline execution and the module binding."""
    text = (ROOT / "proof" / "scoped_replay.sh").read_text(encoding="utf-8")
    assert "--offline" in text
    assert "module_hash" in text


def test_hash_helper_is_file_hash() -> None:
    """The checker reuses file_hash and does not keep a second hasher."""
    text = (ROOT / "proof" / "coverage_check.py").read_text(encoding="utf-8")
    assert "def sha256_file" not in text
    assert "file_hash" in text


def test_no_whole_file_affected_set() -> None:
    """Places outputs are not exempted as a whole-file set."""
    text = (ROOT / "proof" / "coverage_check.py").read_text(encoding="utf-8")
    assert "AFFECTED" not in text


def test_wrong_argument_count_is_refused(slot: Slot) -> None:
    """The wrapper refuses a call that is not its four arguments."""
    result = run(["bash", str(slot.shell)])
    assert result.returncode == 2
    assert reason(result) == "usage"


def test_replay_script_count_is_refused(slot: Slot) -> None:
    """A fifth argument is not accepted."""
    result = run(
        [
            "bash",
            str(slot.shell),
            str(slot.copy),
            str(slot.reference),
            "0" * 64,
            str(slot.root / "out"),
            str(slot.root / "extra"),
        ]
    )
    assert result.returncode == 2
    assert reason(result) == "usage"


def test_existing_out_dir_is_refused(slot: Slot) -> None:
    """An output directory that already exists is refused."""
    out = slot.root / "out"
    out.mkdir()
    result = shell(slot, module_sha(slot), out)
    assert result.returncode == 2
    assert reason(result) == "out_dir_exists"


def test_cache_copy_equal_to_reference_is_refused(slot: Slot) -> None:
    """The same path for both caches is refused."""
    result = shell(slot, module_sha(slot), slot.root / "out", copy=slot.reference)
    assert result.returncode == 2
    assert reason(result) == "cache_copy_equals_reference"


def test_cache_copy_inside_reference_is_refused(slot: Slot) -> None:
    """A copy nested inside the reference cache is refused."""
    nested = slot.reference / "nested"
    nested.mkdir()
    result = shell(slot, module_sha(slot), slot.root / "out", copy=nested)
    assert result.returncode == 2
    assert reason(result) == "cache_copy_inside_reference"


def test_cache_copy_inside_repository_is_refused(slot: Slot) -> None:
    """A copy inside the miniature repository is refused."""
    inside = slot.mini / "inside-copy"
    inside.mkdir()
    result = shell(slot, module_sha(slot), slot.root / "out", copy=inside)
    assert result.returncode == 2
    assert reason(result) == "cache_inside_repository"


def test_reference_cache_inside_repository_is_refused(slot: Slot) -> None:
    """A reference cache inside the miniature repository is refused."""
    inside = slot.mini / "inside-reference"
    inside.mkdir()
    result = shell(slot, module_sha(slot), slot.root / "out", reference=inside)
    assert result.returncode == 2
    assert reason(result) == "cache_inside_repository"


def test_missing_cache_is_refused(slot: Slot) -> None:
    """A cache directory that does not exist is refused."""
    result = shell(
        slot, module_sha(slot), slot.root / "out", copy=slot.root / "absent-cache"
    )
    assert result.returncode == 2
    assert reason(result) == "cache_missing"


def test_symlink_layout_is_refused(slot: Slot) -> None:
    """A symlink inside either cache is refused before the stage runs."""
    (slot.reference / "link").symlink_to(slot.reference / "notes" / "kept.txt")
    marker = slot.root / "uv-ran"
    env = _fake_uv(slot.root / "bin")
    env["EII_MARKER"] = str(marker)
    result = shell(slot, module_sha(slot), slot.root / "out", env=env)
    assert result.returncode == 2
    assert reason(result) == "unsupported_layout"
    assert not (slot.root / "out").exists()


def test_listing_failure_is_refused(slot: Slot) -> None:
    """A directory that cannot be listed is listing_failed."""
    blocked = slot.reference / "blocked"
    blocked.mkdir()
    (blocked / "row").write_text("x\n", encoding="utf-8")
    blocked.chmod(0)
    try:
        result = shell(slot, module_sha(slot), slot.root / "out")
        assert result.returncode == 2
        assert reason(result) == "listing_failed"
    finally:
        blocked.chmod(stat.S_IRUSR | stat.S_IWUSR | stat.S_IXUSR)


def test_missing_stage_module_is_refused(slot: Slot) -> None:
    """A missing stage-calling module is refused before the stage runs."""
    slot.module.unlink()
    result = shell(slot, "0" * 64, slot.root / "out")
    assert result.returncode == 2
    assert reason(result) == "module_missing"
    assert not (slot.root / "out").exists()


def test_missing_repository_is_refused(slot: Slot) -> None:
    """A miniature repository without its git directory is git_failed."""
    import shutil

    shutil.rmtree(slot.mini / ".git")
    result = shell(slot, module_sha(slot), slot.root / "out")
    assert result.returncode == 2
    assert reason(result) == "git_failed"


def test_wrong_module_hash_does_not_run_stage(slot: Slot) -> None:
    """A wrong module hash is refused before uv runs."""
    env = _fake_uv(slot.root / "bin")
    result = shell(slot, "0" * 64, slot.root / "out", env=env)
    assert result.returncode == 2
    assert reason(result) == "module_hash"
    assert not (slot.root / "bin" / "uv.log").exists()
    assert not (slot.root / "out").exists()


def test_offline_is_set_when_caller_omits_it(slot: Slot) -> None:
    """uv is run with --offline even when the caller did not set it."""
    digest = _stub(slot.module, "print('PASS')\n")
    env = _fake_uv(slot.root / "bin")
    result = shell(slot, digest, slot.root / "out", env=env)
    assert result.returncode == 0
    log = (slot.root / "bin" / "uv.log").read_text(encoding="utf-8")
    assert "--offline" in log
    assert "UV_OFFLINE=1" in log
    assert "UV_OFFLINE=unset" not in log
    assert "places_stage_call.py" in log


def test_stage_nonzero_is_recorded(slot: Slot) -> None:
    """A failing stage is recorded and its exit code is returned."""
    digest = _stub(slot.module, "print('REFUSED')\nraise SystemExit(1)\n")
    out = slot.root / "out"
    result = shell(slot, digest, out)
    assert result.returncode == 1
    receipt = json.loads((out / "receipt.json").read_text(encoding="utf-8"))
    assert receipt["stage_rc"] == 1
    assert receipt["verdict"] == "REFUSED"
    assert receipt["kind"] == "places_stage_scoped"
    assert receipt["seed"] is None


def test_reference_mutation_is_reference_changed(slot: Slot) -> None:
    """A stage that writes the reference cache is reference_changed."""
    target = slot.reference / "touched"
    digest = _stub(
        slot.module,
        "import pathlib\n"
        f"pathlib.Path({str(target)!r}).write_text('x', encoding='utf-8')\n"
        "print('PASS')\n",
    )
    result = shell(slot, digest, slot.root / "out")
    assert result.returncode == 3
    assert reason(result) == "reference_changed"


def test_parent_write_is_parent_changed(slot: Slot) -> None:
    """A file created beside the cache is parent_changed."""
    digest = _stub(
        slot.module,
        "import pathlib, sys\n"
        "pathlib.Path(sys.argv[1]).parent.joinpath('stray').mkdir()\n"
        "print('PASS')\n",
    )
    result = shell(slot, digest, slot.root / "out")
    assert result.returncode == 3
    assert reason(result) == "parent_changed"


def test_receipt_records_bindings(slot: Slot) -> None:
    """The receipt stores the bindings the wrapper captured."""
    digest = _stub(slot.module, "print('PASS')\n")
    out = slot.root / "out"
    result = shell(slot, digest, out)
    assert result.returncode == 0, result.stderr
    receipt = json.loads((out / "receipt.json").read_text(encoding="utf-8"))
    assert receipt["seed"] is None
    assert receipt["stage_calling_module_sha256"] == digest
    assert receipt["head"]
    assert receipt["tree"]
    tag = slot.mini / "custodian/publicdata/review/arabic_tag.txt"
    assert (
        receipt["inputs_sha256"]["tree:custodian/publicdata/review/arabic_tag.txt"]
        == hashlib.sha256(tag.read_bytes()).hexdigest()
    )
    pins = slot.copy / "snapshot_pins.json"
    assert (
        receipt["inputs_sha256"]["cache:snapshot_pins.json"]
        == hashlib.sha256(pins.read_bytes()).hexdigest()
    )


def test_only_places_stage_is_called(
    slot: Slot, monkeypatch: pytest.MonkeyPatch
) -> None:
    """frame_grid is read-only and run_places_stage is the only stage call."""
    if not (ROOT / "proof" / "places_stage_call.py").is_file():
        pytest.fail("missing stage module")
    mod = load_module(ROOT / "proof" / "places_stage_call.py", "places_stage_call")
    calls: list[str] = []

    def fake_frame(*_args: object, **kwargs: object) -> object:
        calls.append("frame_grid")
        if kwargs.get("output") is not None:
            calls.append("frame_write")
        zone = type("Zone", (), {"key": "z", "geometry": object()})()
        city = type("City", (), {"geometry": object()})()
        return type(
            "Grid",
            (),
            {
                "municipalities": [city],
                "zones": [zone],
                "districts": (),
                "grid": (),
            },
        )()

    def fake_stage(config: object) -> object:
        calls.append("run_places_stage")
        return type("Outcome", (), {"complete": True})()

    monkeypatch.setattr(mod, "frame_grid", fake_frame)
    monkeypatch.setattr(mod, "run_places_stage", fake_stage)
    monkeypatch.setattr(mod, "_boundary", lambda items: items[0])
    monkeypatch.setattr(mod, "_tag", lambda _review: "ar")
    monkeypatch.setattr(
        mod, "_place_from_registry", lambda cache, _registry: (cache / "p", object())
    )
    monkeypatch.setattr(mod, "_buildings_from_registry", lambda _c, _r: ((), ()))
    monkeypatch.setattr(mod, "reviewed_selections", lambda _cache: {})
    monkeypatch.setattr(mod, "load_registry", lambda: ())
    monkeypatch.setattr(mod, "repository_root", lambda: slot.mini)
    try:
        code = mod.main(["places_stage_call.py", str(slot.copy)])
    finally:
        if hasattr(mod, "remove_network_guard"):
            mod.remove_network_guard()
    assert code == 0
    assert calls == ["frame_grid", "run_places_stage"]


def _stage_code(
    slot: Slot,
    monkeypatch: pytest.MonkeyPatch,
    *,
    boundary: object,
    tag: str,
    located: object,
) -> int:
    mod = load_module(ROOT / "proof" / "places_stage_call.py", "places_stage_refusal")

    def fake_frame(*_args: object, **kwargs: object) -> object:
        if kwargs.get("output") is not None:
            raise AssertionError("frame_write")
        zone = type("Zone", (), {"key": "z", "geometry": object()})()
        city = type("City", (), {"geometry": object()})()
        return type(
            "Grid",
            (),
            {"municipalities": [city], "zones": [zone], "districts": (), "grid": ()},
        )()

    monkeypatch.setattr(mod, "frame_grid", fake_frame)
    monkeypatch.setattr(mod, "run_places_stage", lambda _config: None)
    monkeypatch.setattr(mod, "_boundary", lambda _items: boundary)
    monkeypatch.setattr(mod, "_tag", lambda _review: tag)
    monkeypatch.setattr(mod, "_place_from_registry", lambda _cache, _registry: located)
    monkeypatch.setattr(mod, "_buildings_from_registry", lambda _c, _r: ((), ()))
    monkeypatch.setattr(mod, "reviewed_selections", lambda _cache: {})
    monkeypatch.setattr(mod, "load_registry", lambda: ())
    monkeypatch.setattr(mod, "repository_root", lambda: slot.mini)
    try:
        return mod.main(["places_stage_call.py", str(slot.copy)])
    finally:
        mod.remove_network_guard()


def test_missing_boundary_is_refused(
    slot: Slot, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """No boundary is frame_boundary_missing."""
    code = _stage_code(
        slot, monkeypatch, boundary=None, tag="ar", located=(slot.copy / "p", object())
    )
    assert code == 1
    assert capsys.readouterr().out.strip() == "frame_boundary_missing"


def test_missing_tag_is_refused(
    slot: Slot, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """An empty tag is arabic_tag_missing."""
    code = _stage_code(
        slot,
        monkeypatch,
        boundary=object(),
        tag="",
        located=(slot.copy / "p", object()),
    )
    assert code == 1
    assert capsys.readouterr().out.strip() == "arabic_tag_missing"


def test_missing_places_file_is_refused(
    slot: Slot, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """No places file is places_file_unreceipted."""
    code = _stage_code(slot, monkeypatch, boundary=object(), tag="ar", located=None)
    assert code == 1
    assert capsys.readouterr().out.strip() == "places_file_unreceipted"


def test_stage_module_usage(
    slot: Slot, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The stage module refuses a call that is not one cache path."""
    mod = load_module(ROOT / "proof" / "places_stage_call.py", "places_stage_usage")
    monkeypatch.setattr(mod, "repository_root", lambda: slot.mini)
    try:
        code = mod.main(["places_stage_call.py"])
    finally:
        mod.remove_network_guard()
    assert code == 2
    assert capsys.readouterr().out.strip() == "usage"


def test_network_guard_refuses(slot: Slot) -> None:
    """The stage module raises network_attempt without opening a socket."""
    if not (ROOT / "proof" / "places_stage_call.py").is_file():
        pytest.fail("missing stage module")
    mod = load_module(ROOT / "proof" / "places_stage_call.py", "places_stage_network")
    try:
        mod.install_network_guard()
        with pytest.raises(OSError, match=r"^network_attempt$"):
            mod.refuse_network()
    finally:
        mod.remove_network_guard()
