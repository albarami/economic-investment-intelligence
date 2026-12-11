"""One exact result for each refusal branch that had no isolated test."""

from __future__ import annotations

import json
import os
import shlex
import shutil
import stat
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest import (
    Slot,
    check,
    load_module,
    module_sha,
    reason,
    run,
    shell,
    write_receipt,
)
from test_places_contract import _ready
from test_scoped_proof import _stub
from test_stage_bindings import _point, _write_points

_FIELDS = (
    "h",
    "t",
    "m",
    "0",
    "PASS",
    "a",
    "b",
    "c",
    "d",
    "e",
)


def _uv_python(slot: Slot, *args: str) -> subprocess.CompletedProcess[str]:
    return run(
        [
            "uv",
            "run",
            "--offline",
            "--locked",
            "python",
            str(slot.check),
            *args,
        ]
    )


def _receipt_write(
    slot: Slot, inputs: Path, rc: str = "0", payload: str | None = None
) -> subprocess.CompletedProcess[str]:
    if payload is not None:
        inputs.write_text(payload, encoding="utf-8")
    return _uv_python(
        slot,
        "--write-receipt",
        str(slot.root / "out-receipt.json"),
        str(inputs),
        *_FIELDS[:2],
        module_sha(slot),
        rc,
        *_FIELDS[4:],
    )


def _shim(directory: Path, name: str, body: str) -> dict[str, str]:
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / name
    path.write_text(body, encoding="utf-8")
    path.chmod(0o755)
    env = os.environ.copy()
    env["PATH"] = str(directory) + os.pathsep + env.get("PATH", "")
    return env


def test_module_symlink_is_refused_before_stage(slot: Slot) -> None:
    """A symlink in place of the stage module is unsupported_layout."""
    target = slot.root / "real-module.py"
    target.write_text("print('PASS')\n", encoding="utf-8")
    slot.module.unlink()
    slot.module.symlink_to(target)
    result = shell(slot, "0" * 64, slot.root / "out")
    assert result.returncode == 2
    assert reason(result) == "unsupported_layout"
    assert not (slot.root / "out").exists()


def test_parent_listing_failure_is_refused(slot: Slot) -> None:
    """A failing parent listing is listing_failed."""
    real = subprocess.run(
        ["bash", "-lc", "command -v find"], check=True, capture_output=True, text=True
    )
    parent = str(slot.copy.parent)
    body = (
        "#!/bin/bash\n"
        f'if [[ "$*" == *"{parent}"* ]]; then\n'
        "  exit 1\n"
        "fi\n"
        f'exec {real.stdout.strip()} "$@"\n'
    )
    env = _shim(slot.root / "bin", "find", body)
    digest = _stub(slot.module, "print('PASS')\n")
    result = shell(slot, digest, slot.root / "out", env=env)
    assert result.returncode == 2
    assert reason(result) == "listing_failed"


def test_git_command_failure_before_stage_is_refused(slot: Slot) -> None:
    """A failing revision read before the stage is git_failed."""
    real = subprocess.run(
        ["bash", "-lc", "command -v git"], check=True, capture_output=True, text=True
    )
    count = slot.root / "bin" / "before-count"
    body = (
        "#!/bin/bash\n"
        f'if [[ "$*" == *"{slot.mini}"* && "$*" == *rev-parse* ]]; then\n'
        f'  n=0; if [ -f "{count}" ]; then n=$(cat "{count}"); fi\n'
        f'  echo $((n + 1)) > "{count}"\n'
        '  if [ "$n" -eq 0 ]; then exit 1; fi\n'
        "fi\n"
        f'exec {real.stdout.strip()} "$@"\n'
    )
    env = _shim(slot.root / "bin", "git", body)
    digest = _stub(slot.module, "print('PASS')\n")
    result = shell(slot, digest, slot.root / "out", env=env)
    assert result.returncode == 2
    assert reason(result) == "git_failed"


def test_git_command_failure_after_stage_is_refused(slot: Slot) -> None:
    """A failing revision read after the stage is git_failed."""
    real = subprocess.run(
        ["bash", "-lc", "command -v git"], check=True, capture_output=True, text=True
    )
    count = slot.root / "bin" / "git-count"
    body = (
        "#!/bin/bash\n"
        f'if [[ "$*" == *"{slot.mini}"* && "$*" == *rev-parse* ]]; then\n'
        f'  n=0; if [ -f "{count}" ]; then n=$(cat "{count}"); fi\n'
        f'  echo $((n + 1)) > "{count}"\n'
        '  if [ "$n" -ge 2 ]; then exit 1; fi\n'
        "fi\n"
        f'exec {real.stdout.strip()} "$@"\n'
    )
    env = _shim(slot.root / "bin", "git", body)
    digest = _stub(slot.module, "print('PASS')\n")
    result = shell(slot, digest, slot.root / "out", env=env)
    assert result.returncode == 2
    assert reason(result) == "git_failed"


def test_copy_listing_after_stage_is_refused(slot: Slot) -> None:
    """A cache file the stage changes is copy_listing afterwards."""
    target = str(slot.copy / "notes" / "kept.txt")
    digest = _stub(
        slot.module,
        "from pathlib import Path\n"
        f"Path({target!r}).write_text('changed\\n', encoding='utf-8')\n"
        "print('PASS')\n",
    )
    result = shell(slot, digest, slot.root / "out")
    assert result.returncode == 3
    assert reason(result) == "copy_listing"


def test_input_hash_after_stage_is_refused(slot: Slot) -> None:
    """A review file the stage changes is input_hash afterwards."""
    target = str(slot.mini / "custodian/publicdata/review/arabic_tag.txt")
    digest = _stub(
        slot.module,
        "from pathlib import Path\n"
        f"Path({target!r}).write_text('changed\\n', encoding='utf-8')\n"
        "print('PASS')\n",
    )
    result = shell(slot, digest, slot.root / "out")
    assert result.returncode == 3
    assert reason(result) == "input_hash"


def test_module_hash_after_stage_is_refused(slot: Slot) -> None:
    """A stage module that changes its own bytes is module_hash afterwards."""
    target = str(slot.module)
    digest = _stub(
        slot.module,
        "from pathlib import Path\n"
        f"path = Path({target!r})\n"
        "path.write_bytes(path.read_bytes() + b'\\n')\n"
        "print('PASS')\n",
    )
    result = shell(slot, digest, slot.root / "out")
    assert result.returncode == 2
    assert reason(result) == "module_hash"


def test_head_changed_after_stage_is_refused(slot: Slot) -> None:
    """A new commit during the stage is head_changed."""
    mini = str(slot.mini)
    digest = _stub(
        slot.module,
        "import subprocess\n"
        f"subprocess.run(['git','-C',{mini!r},'-c','user.name=Fixture',"
        "'-c','user.email=fixture@invalid','-c','commit.gpgsign=false',"
        "'commit','--allow-empty','-m','more'], check=True)\n"
        "print('PASS')\n",
    )
    result = shell(slot, digest, slot.root / "out")
    assert result.returncode == 3
    assert reason(result) == "head_changed"


def test_tree_changed_after_stage_is_refused(slot: Slot) -> None:
    """A tree id that changes while HEAD stays is tree_changed."""
    real = subprocess.run(
        ["bash", "-lc", "command -v git"], check=True, capture_output=True, text=True
    )
    count = slot.root / "bin" / "tree-count"
    body = (
        "#!/bin/bash\n"
        f'if [[ "${{PROOF_TEST_SHELL:-}}" == 1 && "$*" == *"{slot.mini}"* && "$*" == *"HEAD^{{tree}}"* ]]; then\n'
        f'  n=0; if [ -f "{count}" ]; then n=$(cat "{count}"); fi\n'
        f'  echo $((n + 1)) > "{count}"\n'
        '  if [ "$n" -ge 1 ]; then\n'
        "    printf '%s\\n' 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb'\n"
        "    exit 0\n"
        "  fi\n"
        "fi\n"
        f'exec {real.stdout.strip()} "$@"\n'
    )
    env = _wrapper_tools(slot)
    _shim(slot.root / "bin", "git", body)
    digest = _stub(slot.module, "print('PASS')\n")
    result = shell(slot, digest, slot.root / "out", env=env)
    assert result.returncode == 3
    assert reason(result) == "tree_changed"


@pytest.mark.parametrize(
    "args",
    [
        ("--list",),
        ("--list", "cache", "sideways"),
        ("--inputs", "repo"),
        ("--write-receipt",),
        ("--preflight",),
    ],
)
def test_helper_usage_alternatives(slot: Slot, args: tuple[str, ...]) -> None:
    """Each helper's other argument shapes are usage."""
    result = _uv_python(slot, *args)
    assert result.returncode == 2
    assert reason(result) == "usage"


def test_receipt_writer_rejects_bad_inputs(slot: Slot) -> None:
    """Unreadable, malformed, non-object and non-integer receipt inputs are closed."""
    inputs = slot.root / "inputs.json"
    missing = _receipt_write(slot, slot.root / "absent.json")
    assert missing.returncode == 2
    assert reason(missing) == "hash_failed"
    malformed = _receipt_write(slot, inputs, payload="{\n")
    assert malformed.returncode == 2
    assert reason(malformed) == "hash_failed"
    listed = _receipt_write(slot, inputs, payload="[1]\n")
    assert listed.returncode == 2
    assert reason(listed) == "hash_failed"
    invalid = _receipt_write(slot, inputs, rc="no", payload="{}\n")
    assert invalid.returncode == 2
    assert reason(invalid) == "hash_failed"
    assert "Traceback" not in missing.stderr


def test_missing_module_is_refused_by_the_checker(slot: Slot) -> None:
    """A missing stage module is module_missing."""
    slot.module.unlink()
    receipt, parent, _module = write_receipt(slot, "0" * 64)
    result = check(slot, receipt, parent, "0" * 64)
    assert result.returncode == 2
    assert reason(result) == "module_missing"


def test_unreadable_module_is_hash_failed(slot: Slot) -> None:
    """An unreadable stage module is hash_failed."""
    digest = module_sha(slot)
    receipt, parent, module = write_receipt(slot, digest)
    slot.module.chmod(0)
    try:
        result = check(slot, receipt, parent, module)
    finally:
        slot.module.chmod(stat.S_IRUSR | stat.S_IWUSR)
    assert result.returncode == 2
    assert reason(result) == "hash_failed"


def test_non_object_input_map_is_refused(slot: Slot) -> None:
    """inputs_sha256 must be an object."""
    receipt, parent, module = write_receipt(slot, module_sha(slot), inputs_sha256=[])
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "input_hash:inputs_sha256"


def test_reference_prerequisite_mismatch_is_refused(slot: Slot) -> None:
    """A reference prerequisite that differs from the copy is that binding."""
    path = slot.reference / "snapshot_pins.json"
    path.write_text(path.read_text(encoding="utf-8") + "x", encoding="utf-8")
    receipt, parent, module = write_receipt(slot, module_sha(slot))
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "input_hash:cache:snapshot_pins.json"


def test_changed_downstream_file_is_unexpected(slot: Slot) -> None:
    """A changed downstream file is unexpected_change."""
    name = "assembly/build.json"
    (slot.copy / name).write_text("changed\n", encoding="utf-8")
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unexpected_change"


def test_missing_downstream_file_is_unexpected(slot: Slot) -> None:
    """A downstream file removed from the copy is unexpected_change."""
    (slot.copy / "assembly/build.json").unlink()
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unexpected_change"


def test_cache_root_symlink_is_unsupported(slot: Slot) -> None:
    """A symlink cache root is unsupported_layout in the listing."""
    linked = slot.root / "linked"
    linked.symlink_to(slot.copy, target_is_directory=True)
    result = _uv_python(slot, "--list", str(linked))
    assert result.returncode == 2
    assert reason(result) == "unsupported_layout"


def test_special_file_is_unsupported(slot: Slot) -> None:
    """A non-regular cache entry is unsupported_layout."""
    os.mkfifo(slot.copy / "pipe")
    result = _uv_python(slot, "--list", str(slot.copy))
    assert result.returncode == 2
    assert reason(result) == "unsupported_layout"


def test_malformed_object_is_unrelated(slot: Slot) -> None:
    """Malformed protected JSON is unrelated_part."""
    path = slot.copy / "places_s2_t06" / "build_report.json"
    path.write_text("{\n", encoding="utf-8")
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unrelated_part"


def test_non_object_output_is_unrelated(slot: Slot) -> None:
    """A protected JSON list is unrelated_part."""
    path = slot.copy / "places_s2_t06" / "build_report.json"
    path.write_text("[1]\n", encoding="utf-8")
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unrelated_part"


@pytest.mark.parametrize(
    "payload",
    ["{\n", "{}\n", "[1]\n"],
)
def test_point_shape_refusals(slot: Slot, payload: str) -> None:
    """A point file that is not a list of objects is unrelated_part."""
    name = "places_s2_t06/place_points.json"
    _write_points(slot.reference / name, [_point("b1")])
    (slot.copy / name).write_text(payload, encoding="utf-8")
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unrelated_part"


def test_point_caveat_mismatch_is_unrelated(slot: Slot) -> None:
    """A changed point caveat is unrelated_part."""
    name = "places_s2_t06/place_points.json"
    _write_points(slot.reference / name, [_point("b1")])
    row = _point("b1")
    row["caveat_key"] = "other"
    _write_points(slot.copy / name, [row])
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unrelated_part"


def test_review_owned_place_field_may_change(slot: Slot) -> None:
    """name_ar is review-owned and may differ."""
    name = "places_s2_t06/pub_place.jsonl"
    row = {
        "category": "shop",
        "cell": 1,
        "confidence": "0.7000",
        "lat": "25.000000",
        "licence": "invented",
        "lon": "51.000000",
        "merged_ids": "",
        "name": "invented",
        "name_ar": None,
        "place_id": "p1",
        "source_provider": "src",
        "source_release": "rel-a",
    }
    (slot.reference / name).write_text(json.dumps(row) + "\n", encoding="utf-8")
    row["name_ar"] = "other"
    (slot.copy / name).write_text(json.dumps(row) + "\n", encoding="utf-8")
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize(
    "operation",
    [
        "yaml",
        "os_token",
        "places_token",
        "module_missing",
        "registry",
        "snapshot",
        "frame",
        "area",
        "network",
        "type",
        "unicode",
    ],
)
def test_stage_exception_vocabulary_is_closed(
    slot: Slot,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    operation: str,
) -> None:
    """Boundary errors are finite reasons, with no attacker-controlled token."""
    import yaml

    mod = load_module(slot.module, "stage_errors")
    errors = {
        "yaml": (yaml.YAMLError("untrusted_error_text"), "parse_failed", 1),
        "os_token": (OSError("untrusted_error_text"), "read_failed", 1),
        "places_token": (mod.PlacesError("untrusted_error_text"), "stage_failed", 1),
        "module_missing": (mod.PlacesError("module_missing"), "module_missing", 2),
        "registry": (mod.RegistryError("untrusted_error_text"), "registry_refused", 1),
        "snapshot": (mod.SnapshotError("untrusted_error_text"), "snapshot_failed", 1),
        "frame": (mod.FrameError("untrusted_error_text"), "frame_failed", 1),
        "area": (mod.AreaError("untrusted_error_text"), "stage_failed", 1),
        "network": (OSError("network_attempt"), "network_attempt", 2),
        "type": (TypeError("untrusted_error_text"), "stage_failed", 1),
        "unicode": (UnicodeError("untrusted_error_text"), "parse_failed", 1),
    }
    error, expected, code = errors[operation]

    def refusing(*_args):
        raise error

    monkeypatch.setattr(mod, "run_configured_stage", refusing)
    try:
        actual = mod.main(["stage", str(slot.copy)])
    finally:
        mod.remove_network_guard()
    captured = capsys.readouterr()
    assert actual == code
    assert captured.out.strip() == expected
    assert "Traceback" not in captured.err
    assert "untrusted_error_text" not in captured.out + captured.err


def _wrapper_tools(slot: Slot) -> dict[str, str]:
    """Mark shell-only commands; Python Git children cannot satisfy a case."""
    real = shutil.which("uv")
    assert real is not None
    env = _shim(
        slot.root / "bin",
        "uv",
        "#!/bin/bash\nunset PROOF_TEST_SHELL\nexec " + shlex.quote(real) + ' "$@"\n',
    )
    env["PROOF_TEST_SHELL"] = "1"
    return env


@pytest.mark.parametrize("revision", ["HEAD", "HEAD^{tree}"])
@pytest.mark.parametrize("when", ["before", "after"])
def test_each_shell_git_failure(slot: Slot, revision: str, when: str) -> None:
    """Fail one shell Git read, while every Python Git read stays valid."""
    env = _wrapper_tools(slot)
    real = shutil.which("git")
    assert real is not None
    count = slot.root / "bin" / "git-shell-count"
    marker = slot.root / "out" / "stage-ran"
    target = 0 if when == "before" else 1
    _shim(
        slot.root / "bin",
        "git",
        (
            "#!/bin/bash\n"
            f'if [ "${{PROOF_TEST_SHELL:-}}" = 1 ] && [ "${{*: -1}}" = {shlex.quote(revision)} ]; then\n'
            f" n=0; if [ -f {shlex.quote(str(count))} ]; then n=$(cat {shlex.quote(str(count))}); fi\n"
            f' printf "%s\\n" "$((n + 1))" > {shlex.quote(str(count))}\n'
            f' if [ "$n" -eq {target} ]; then printf "untrusted_error_text\\n" >&2; exit 1; fi\nfi\n'
            f'exec {shlex.quote(real)} "$@"\n'
        ),
    )
    digest = _stub(
        slot.module,
        f"from pathlib import Path\nPath({str(marker)!r}).touch()\nprint('PASS')\n",
    )
    result = shell(slot, digest, slot.root / "out", env=env)
    assert result.returncode == 2
    assert reason(result) == "git_failed"
    assert int(count.read_text()) == target + 1
    assert marker.exists() == (when == "after")

    assert result.stderr == ""


@pytest.mark.parametrize("when", ["before", "after"])
def test_each_shell_hash_failure(slot: Slot, when: str) -> None:
    """The initial and final module sha256 commands fail independently."""
    env = _wrapper_tools(slot)
    real = shutil.which("sha256sum")
    assert real is not None
    marker = slot.root / "out" / "stage-ran"
    condition = "! -f" if when == "before" else "-f"
    _shim(
        slot.root / "bin",
        "sha256sum",
        (
            "#!/bin/bash\n"
            f'if [ {condition} {shlex.quote(str(marker))} ]; then printf "untrusted_error_text\\n" >&2; exit 1; fi\n'
            f'exec {shlex.quote(real)} "$@"\n'
        ),
    )
    digest = _stub(
        slot.module,
        f"from pathlib import Path\nPath({str(marker)!r}).touch()\nprint('PASS')\n",
    )
    result = shell(slot, digest, slot.root / "out", env=env)
    assert result.returncode == 2
    assert reason(result) == "hash_failed"
    assert marker.exists() == (when == "after")

    assert result.stderr == ""


@pytest.mark.parametrize(
    "site", ["mkdir", "inputs.json", "stage.log", "stage.err", "inputs.after"]
)
def test_each_shell_write_failure(slot: Slot, site: str) -> None:
    """One failing destination per actual shell write, with other inputs valid."""
    out = slot.root / "out"
    marker = slot.root / "out" / "stage-ran"
    env = _wrapper_tools(slot)
    real = shutil.which("mkdir")
    assert real is not None
    body = "#!/bin/bash\n"
    if site == "mkdir":
        body += 'printf "untrusted_error_text\\n" >&2\nexit 1\n'
    else:
        body += f'{shlex.quote(real)} "$@" || exit $?\n'
        if site != "inputs.after":
            body += f"{shlex.quote(real)} -- {shlex.quote(str(out / site))}\n"
    _shim(slot.root / "bin", "mkdir", body)
    stage = f"from pathlib import Path\nPath({str(marker)!r}).touch()\n"
    if site == "inputs.after":
        stage += f"Path({str(out / site)!r}).mkdir()\n"
    digest = _stub(slot.module, stage + "print('PASS')\n")
    result = shell(slot, digest, out, env=env)
    assert result.returncode == 2
    assert reason(result) == "write_failed"
    assert marker.exists() == (site == "inputs.after")
    assert "Traceback" not in result.stderr

    assert result.stderr == ""


def test_preflight_missing_record_is_isolated(slot: Slot) -> None:
    """No other missing input stands in for the preflight run-record check."""
    (slot.copy / "build-run.json").unlink()
    result = _uv_python(slot, "--preflight", str(slot.copy), str(slot.reference))
    assert result.returncode == 2
    assert reason(result) == "run_record_missing"


def test_reference_only_prerequisite_is_refused(slot: Slot) -> None:
    """The other-map loop must check an input absent only from the copy."""
    (slot.copy / "snapshot_pins.json").unlink()
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "input_hash:cache:snapshot_pins.json"


def test_output_absent_on_both_sides_is_refused(slot: Slot) -> None:
    """Absent/absent is an output refusal, not equality."""
    name = "places_s2_t06/pub_place.jsonl"
    (slot.copy / name).unlink()
    (slot.reference / name).unlink()
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "output_missing"


def test_output_read_failure_is_isolated(slot: Slot, monkeypatch, capsys) -> None:
    """Fail reading protected bytes after all hash/listing operations succeed."""
    mod = load_module(slot.check, "checker_read")
    name = "places_s2_t06/build_report.json"
    target = slot.copy / name
    target.write_text('{"caveat_key":"changed"}\n')
    receipt, parent, module = _ready(slot)
    original = Path.read_bytes

    def reading(path):
        if path == target:
            raise PermissionError("untrusted_error_text")
        return original(path)

    monkeypatch.setattr(Path, "read_bytes", reading)
    try:
        code = mod.main(
            [
                str(slot.check),
                str(slot.reference),
                str(slot.copy),
                str(receipt),
                parent,
                module,
            ]
        )
    except OSError:
        code = 1  # The CLI interpreter exits one on an uncaught filesystem error.
    assert code == 2
    captured = capsys.readouterr()
    assert captured.out.splitlines()[-1] == "read_failed"
    assert "Traceback" not in captured.err
    assert "untrusted_error_text" not in captured.out + captured.err


def test_invalid_place_encoding_is_parse_failed(slot: Slot) -> None:
    """The separate JSONL decoder has its own invalid-encoding case."""
    from test_stage_bindings import _place

    name = "places_s2_t06/pub_place.jsonl"
    (slot.reference / name).write_text(_place("rel-a"))
    (slot.copy / name).write_bytes(b"\xff")
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 2
    assert reason(result) == "parse_failed"
    assert "Traceback" not in result.stderr


@pytest.mark.parametrize("helper", ["closure", "repo_root", "coverage_check"])
def test_git_decoding_is_closed(slot: Slot, monkeypatch, helper: str) -> None:
    """Each Git subprocess boundary catches text-decoding errors itself."""
    mod = load_module(slot.mini / "proof" / (helper + ".py"), "git_decode_" + helper)

    def decoding(*_args, **_kwargs):
        raise UnicodeDecodeError("utf-8", b"\xff", 0, 1, "untrusted_error_text")

    monkeypatch.setattr(subprocess, "run", decoding)
    call = {
        "closure": lambda: mod._git(slot.mini, "rev-parse", "HEAD"),
        "repo_root": lambda: mod.repository_root(slot.mini),
        "coverage_check": lambda: mod.git_value(slot.mini, "HEAD"),
    }[helper]
    error_type = {
        "closure": "BindingError",
        "repo_root": "RootError",
        "coverage_check": "ContractError",
    }[helper]
    with pytest.raises(Exception) as caught:
        call()
    assert isinstance(caught.value, getattr(mod, error_type))
    assert caught.value.reason == "git_failed"
    assert str(caught.value) == "git_failed"


@pytest.mark.parametrize(
    "payload,expected",
    [
        (b"\xff", "run_record_unparsed"),
        (b"{", "run_record_unparsed"),
        (b"[]", "run_record_unparsed"),
        (b"{}", "run_record_field"),
        (b'{"started_utc":null}', "run_record_field"),
        (b'{"started_utc":""}', "run_record_field"),
        (b'{"started_utc":"wrong"}', "run_record_unparsed"),
    ],
)
def test_each_run_record_parse_refusal(
    slot: Slot, payload: bytes, expected: str
) -> None:
    """Each parser boundary is exercised with one changed record."""
    mod = load_module(slot.mini / "proof/closure.py", "record_parse")
    (slot.copy / "build-run.json").write_bytes(payload)
    with pytest.raises(mod.BindingError) as caught:
        mod.calendar_date(slot.copy)
    assert caught.value.reason == expected


@pytest.mark.parametrize(
    "fault,expected",
    [
        ("missing", "run_record_missing"),
        ("link", "unsupported_layout"),
        ("unreadable", "hash_failed"),
    ],
)
def test_each_run_record_digest_refusal(slot: Slot, fault: str, expected: str) -> None:
    mod = load_module(slot.mini / "proof/closure.py", "record_digest")
    target = slot.copy / "build-run.json"
    if fault == "missing":
        target.unlink()
    elif fault == "link":
        target.unlink()
        target.symlink_to(slot.reference / "build-run.json")
    else:
        target.chmod(0)
    try:
        with pytest.raises(mod.BindingError) as caught:
            mod.run_record_digest(slot.copy)
        assert caught.value.reason == expected
    finally:
        if fault == "unreadable":
            target.chmod(0o600)


def test_listing_hash_failure_is_isolated(slot: Slot) -> None:
    target = slot.copy / "snapshot_pins.json"
    target.chmod(0)
    try:
        result = _uv_python(slot, "--list", str(slot.copy))
    finally:
        target.chmod(0o600)
    assert result.returncode == 2
    assert reason(result) == "hash_failed"


def test_cache_absence_defences(slot: Slot) -> None:
    """Overlapping cache guards each keep the stage from running."""
    marker = slot.root / "out" / "stage-ran"
    digest = _stub(
        slot.module,
        f"from pathlib import Path\nPath({str(marker)!r}).touch()\nprint('PASS')\n",
    )
    result = shell(slot, digest, slot.root / "out", copy=slot.root / "absent")
    assert result.returncode == 2
    assert not marker.exists()


def test_generated_unknown_error_text_is_never_a_reason(slot: Slot) -> None:
    """Generated exception strings cannot enter the closed output vocabulary."""
    from hypothesis import given
    from hypothesis import strategies as st

    mod = load_module(slot.module, "generated_errors")

    @given(st.text(max_size=80))
    def check_text(suffix):
        token = "untrusted_" + suffix
        assert mod._reason(OSError(token)) == "read_failed"
        assert mod._reason(mod.PlacesError(token)) == "stage_failed"

    check_text()


@pytest.mark.parametrize(
    "site", ["review", "cache", "registry", "row_hash", "row_stat"]
)
def test_contract_hash_sites_are_isolated(slot: Slot, monkeypatch, site: str) -> None:
    """Call each hash/stat boundary without another hash masking its refusal."""
    mod = load_module(slot.mini / "proof/stage_contract.py", "contract_hash_site")
    target = {
        "review": slot.mini / "custodian/publicdata/review/arabic_tag.txt",
        "cache": slot.copy / "snapshot_pins.json",
        "registry": slot.mini / "custodian/publicdata/sources.yaml",
        "row_hash": slot.copy / "snapshot_pins.json",
        "row_stat": slot.copy / "snapshot_pins.json",
    }[site]
    called = []
    if site == "row_stat":
        original = Path.stat

        def failing(path, *args, **kwargs):
            if path == target:
                called.append(path)
                raise PermissionError("untrusted_error_text")
            return original(path, *args, **kwargs)

        monkeypatch.setattr(Path, "stat", failing)
    else:
        original = mod.file_hash

        def failing(path):
            if path == target:
                called.append(path)
                raise PermissionError("untrusted_error_text")
            return original(path)

        monkeypatch.setattr(mod, "file_hash", failing)
    with pytest.raises(Exception) as caught:
        if site.startswith("row_"):
            mod._row(target, slot.copy)
        else:
            mod.input_map(slot.mini, slot.copy)
    assert isinstance(caught.value, mod.ContractError)
    assert caught.value.reason == "hash_failed"
    assert called == [target]


@pytest.mark.parametrize(
    "fault,expected", [("missing", "hash_failed"), ("link", "unsupported_layout")]
)
def test_contract_registry_layout_is_isolated(
    slot: Slot, fault: str, expected: str
) -> None:
    mod = load_module(slot.mini / "proof/stage_contract.py", "contract_registry")
    target = slot.mini / "custodian/publicdata/sources.yaml"
    target.unlink()
    if fault == "link":
        target.symlink_to(slot.copy / "snapshot_pins.json")
    with pytest.raises(Exception) as caught:
        mod.input_map(slot.mini, slot.copy)
    assert isinstance(caught.value, mod.ContractError)
    assert caught.value.reason == expected


@pytest.mark.parametrize("fault", ["tree_record", "hash_count"])
def test_closure_git_results_fail_closed(slot: Slot, monkeypatch, fault: str) -> None:
    mod = load_module(slot.mini / "proof/closure.py", "closure_git_result")
    original = mod._git

    def git(repo, *args):
        if args[0] == ("ls-tree" if fault == "tree_record" else "hash-object"):
            return (
                "100644 blob " + "a" * 40 + " extra\tname\n"
                if fault == "tree_record"
                else ""
            )
        return original(repo, *args)

    monkeypatch.setattr(mod, "_git", git)
    with pytest.raises(mod.BindingError) as caught:
        if fault == "tree_record":
            mod._head_blobs(slot.mini)
        else:
            mod._hash_objects(
                slot.mini, [slot.mini / "custodian/publicdata/sources.yaml"]
            )
    assert caught.value.reason == "git_failed"


def test_wrong_git_top_level_is_closed(slot: Slot, monkeypatch) -> None:
    mod = load_module(slot.mini / "proof/repo_root.py", "root_result")
    monkeypatch.setattr(
        subprocess,
        "run",
        lambda *args, **kwargs: subprocess.CompletedProcess(
            args[0], 0, str(slot.root) + "\n", ""
        ),
    )
    with pytest.raises(mod.RootError) as caught:
        mod.repository_root(slot.mini)
    assert caught.value.reason == "git_failed"


def test_stage_sibling_loader_refusal_is_closed(
    slot: Slot, monkeypatch, capsys
) -> None:
    mod = load_module(slot.module, "stage_sibling_refusal")
    monkeypatch.setattr(
        mod.importlib.util, "spec_from_file_location", lambda *_args: None
    )
    try:
        code = mod.main(["stage", str(slot.copy)])
    finally:
        mod.remove_network_guard()
    assert code == 2
    captured = capsys.readouterr()
    assert captured.out.strip() == "module_missing"
    assert "Traceback" not in captured.err


@pytest.mark.parametrize(
    "kind",
    [
        "point_identity_type",
        "point_duplicate",
        "place_key_type",
        "place_duplicate",
        "place_json",
        "place_non_object",
        "place_column",
        "flagship_body",
    ],
)
def test_output_structure_refusal_sites(slot: Slot, kind: str) -> None:
    from conftest import flagship_check
    from test_stage_bindings import _place

    if kind.startswith("point"):
        name = "places_s2_t06/place_points.json"
        left = [_point("p1"), _point("p2")]
        right = [dict(row) for row in left]
        right[1]["record_key"] = [] if kind == "point_identity_type" else "p1"
        _write_points(slot.reference / name, left)
        _write_points(slot.copy / name, right)
    elif kind == "flagship_body":
        name = "places_s2_t06/flagship_check.json"
        payload = json.loads(flagship_check())
        payload["body"] = []
        (slot.copy / name).write_text(json.dumps(payload))
    else:
        name = "places_s2_t06/pub_place.jsonl"
        first = json.loads(_place("rel-a"))
        second = dict(first, place_id="p2")
        left = [first, second]
        right = [dict(row) for row in left]
        if kind == "place_key_type":
            right[1]["place_id"] = []
        elif kind == "place_duplicate":
            right[1]["place_id"] = "p1"
        elif kind == "place_column":
            del right[1]["name"]
        (slot.reference / name).write_text(
            "".join(json.dumps(row) + "\n" for row in left)
        )
        body = {"place_json": "{\n", "place_non_object": "[]\n"}.get(
            kind, "".join(json.dumps(row) + "\n" for row in right)
        )
        (slot.copy / name).write_text(body)
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unrelated_part"
    assert "Traceback" not in result.stderr


def test_shell_metadata_disappearing_after_preflight_is_refused(slot: Slot) -> None:
    """The shell's own metadata check is reached with a successful preflight."""
    env = _wrapper_tools(slot)
    real = shutil.which("find")
    assert real is not None
    saved = slot.root / "bin" / "saved-metadata"
    _shim(
        slot.root / "bin",
        "find",
        (
            "#!/bin/bash\n"
            f'{shlex.quote(real)} "$@"\n'
            "rc=$?\n"
            f"mv -- {shlex.quote(str(slot.mini / '.git'))} {shlex.quote(str(saved))}\n"
            'exit "$rc"\n'
        ),
    )
    marker = slot.root / "out" / "stage-ran"
    digest = _stub(
        slot.module,
        f"from pathlib import Path\nPath({str(marker)!r}).touch()\nprint('PASS')\n",
    )
    result = shell(slot, digest, slot.root / "out", env=env)
    assert result.returncode == 2
    assert reason(result) == "git_failed"
    assert saved.is_dir()
    assert not marker.exists()


def test_snapshot_refuses_tree_drift(slot: Slot) -> None:
    mod = load_module(slot.mini / "proof/closure.py", "snapshot_drift")
    target = slot.mini / "custodian/publicdata/sources.yaml"
    target.write_bytes(target.read_bytes() + b"\n")
    with pytest.raises(mod.BindingError) as caught:
        mod.snapshot(slot.copy)
    assert caught.value.reason == "registry_drift"


@pytest.mark.parametrize("part", ["registry", "production", "record"])
def test_changed_compares_each_snapshot_part(slot: Slot, part: str) -> None:
    """Current clean-tree bindings cannot erase a change since the snapshot."""
    from conftest import _commit

    mod = load_module(slot.mini / "proof/closure.py", "snapshot_parts")
    previous = mod.snapshot(slot.copy)
    target = {
        "registry": slot.mini / "custodian/publicdata/sources.yaml",
        "production": slot.mini
        / "custodian/src/eii_custodian/publicdata/places/stage.py",
        "record": slot.copy / "build-run.json",
    }[part]
    target.write_bytes(target.read_bytes() + b"\n")
    if part != "record":
        _commit(slot.mini)
    assert (
        mod.changed(previous, slot.copy)
        == {
            "registry": "registry_drift",
            "production": "production_drift",
            "record": "run_record_drift",
        }[part]
    )


@pytest.mark.parametrize("part", ["production", "registry"])
def test_snapshot_hash_read_failure(slot: Slot, monkeypatch, part: str) -> None:
    mod = load_module(slot.mini / "proof/closure.py", "snapshot_read")
    target = slot.mini / (
        "custodian/publicdata/sources.yaml"
        if part == "registry"
        else "custodian/src/eii_custodian/__init__.py"
    )
    original = mod.file_hash
    reached = []

    def hashing(path):
        if path == target:
            reached.append(path)
            raise PermissionError("untrusted_error_text")
        return original(path)

    monkeypatch.setattr(mod, "file_hash", hashing)
    with pytest.raises(Exception) as caught:
        mod.snapshot(slot.copy)
    assert isinstance(caught.value, mod.BindingError)
    assert caught.value.reason == "hash_failed"
    assert reached == [target]


def test_inputs_reject_a_different_repository(slot: Slot) -> None:
    other = slot.root / "other"
    (other / "custodian/publicdata").mkdir(parents=True)
    (other / "custodian/publicdata/sources.yaml").write_text("sources: []\n")
    result = _uv_python(slot, "--inputs", str(other), str(slot.copy))
    assert result.returncode == 2
    assert reason(result) == "production_drift"


@pytest.mark.parametrize("side", ["copy", "reference"])
def test_input_reason_checks_one_sided_prerequisites(slot: Slot, side: str) -> None:
    mod = load_module(slot.check, "input_reason_sides")
    name = "roads_osm/extra"
    (getattr(slot, side) / name).write_text("invented\n")
    mapped = mod.input_map(slot.mini, slot.copy)
    assert (
        mod._input_reason(slot.mini, slot.reference, slot.copy, mapped)
        == "input_hash:cache:" + name
    )


def test_loaded_production_origin_must_belong_to_the_repository(slot: Slot) -> None:
    mod = load_module(slot.mini / "proof/closure.py", "origin_binding")
    outside = slot.root / "other-stage.py"
    original = slot.mini / "custodian/src/eii_custodian/publicdata/places/stage.py"
    outside.write_bytes(original.read_bytes())
    load_module(outside, "eii_custodian.publicdata.places.stage")
    with pytest.raises(mod.BindingError) as caught:
        mod.production_paths()
    assert caught.value.reason == "production_drift"


def test_writer_arity_overlap_protection(slot: Slot, capsys) -> None:
    """Count validation and exact unpacking independently withhold a record.

    The exact native unpacking refusal is a defence control, never a red.
    The strict public usage/code tests remain separate.
    """
    from conftest import receipt_payload

    mod = load_module(slot.check, "writer_arity")
    payload = receipt_payload(slot, module_sha(slot))
    inputs = slot.root / "inputs.json"
    inputs.write_text(json.dumps(payload["inputs_sha256"]))
    destination = slot.root / "written.json"
    args = [
        "checker",
        "--write-receipt",
        str(destination),
        str(inputs),
        payload["head"],
        payload["tree"],
        payload["stage_calling_module_sha256"],
        "0",
        "PASS",
        "t0",
        "t1",
        payload["reference_listing_sha256"],
        payload["copy_listing_sha256"],
        payload["copy_output_manifest_sha256"],
        "extra",
    ]
    try:
        code = mod._write_receipt(args)
    except ValueError as error:
        assert str(error) == "too many values to unpack (expected 13, got 14)"
    else:
        assert code == 2
        assert capsys.readouterr().out.strip() == "usage"
    assert not destination.exists()


def test_hash_arity_overlap_protection(slot: Slot, monkeypatch) -> None:
    """Count validation and strict pairing each prevent an unbound hash map."""
    mod = load_module(slot.mini / "proof/closure.py", "hash_arity")
    monkeypatch.setattr(mod, "_git", lambda *_args: "")
    try:
        mod._hash_objects(slot.mini, [slot.mini / "custodian/publicdata/sources.yaml"])
    except mod.BindingError as error:
        assert error.reason == "git_failed"
    except ValueError as error:
        assert str(error) == "zip() argument 2 is shorter than argument 1"
    else:
        pytest.fail("unbound hash count was accepted")


@pytest.mark.parametrize("mode", ["list", "inputs", "preflight", "compare", "writer"])
def test_helper_excess_arguments_are_refused(slot: Slot, mode: str) -> None:
    receipt, parent, module = _ready(slot)
    inputs = slot.root / "inputs.json"
    inputs.write_text("{}\n")
    args = {
        "list": ["--list", str(slot.copy), "inputs"],
        "inputs": ["--inputs", str(slot.mini), str(slot.copy)],
        "preflight": ["--preflight", str(slot.copy), str(slot.reference)],
        "compare": [str(slot.reference), str(slot.copy), str(receipt), parent, module],
        "writer": [
            "--write-receipt",
            str(slot.root / "extra-receipt.json"),
            str(inputs),
            *_FIELDS,
        ],
    }[mode]
    result = _uv_python(slot, *args, "extra")
    assert result.returncode == 2
    assert reason(result) == "usage"
    assert "Traceback" not in result.stderr


def test_stage_excess_arguments_are_refused(slot: Slot, monkeypatch, capsys) -> None:
    mod = load_module(slot.module, "stage_excess")
    called = []
    monkeypatch.setattr(mod, "run_configured_stage", lambda *_args: called.append(True))
    try:
        code = mod.main(["stage", str(slot.copy), "extra"])
    finally:
        mod.remove_network_guard()
    assert code == 2
    assert capsys.readouterr().out.strip() == "usage"
    assert called == []


def test_prerequisite_file_status_is_isolated(slot: Slot) -> None:
    mod = load_module(slot.check, "prerequisite_status")
    assert mod._file_status(
        "prerequisite", "snapshot_pins.json", "differ", slot.reference, slot.copy
    ) == ("changed", "input_hash:cache:snapshot_pins.json")


@pytest.mark.parametrize("fault", ["missing", "link", "unreadable"])
def test_preflight_registry_layout_reason(slot: Slot, fault: str) -> None:
    target = slot.mini / "custodian/publicdata/sources.yaml"
    if fault == "missing":
        target.unlink()
    elif fault == "link":
        target.unlink()
        target.symlink_to(slot.copy / "snapshot_pins.json")
    else:
        target.chmod(0)
    try:
        result = _uv_python(slot, "--preflight", str(slot.copy), str(slot.reference))
    finally:
        if fault == "unreadable":
            target.chmod(0o600)
    assert result.returncode == 2
    assert reason(result) == "registry_drift"
    assert result.stderr == ""


def test_preflight_unreadable_record_reason(slot: Slot) -> None:
    target = slot.copy / "build-run.json"
    target.chmod(0)
    try:
        result = _uv_python(slot, "--preflight", str(slot.copy), str(slot.reference))
    finally:
        target.chmod(0o600)
    assert result.returncode == 2
    assert reason(result) == "hash_failed"
    assert result.stderr == ""


def test_changed_maps_binding_read_failure(slot: Slot, monkeypatch) -> None:
    mod = load_module(slot.mini / "proof/closure.py", "changed_read")
    previous = mod.snapshot(slot.copy)
    original = mod.file_hash

    def hashing(path):
        if path == slot.mini / "custodian/publicdata/sources.yaml":
            raise PermissionError("untrusted_error_text")
        return original(path)

    monkeypatch.setattr(mod, "file_hash", hashing)
    assert mod.changed(previous, slot.copy) == "hash_failed"


@pytest.mark.parametrize("part", ["filename", "namespace", "namespace_dotdot"])
def test_loaded_origin_metadata_is_consistent(
    slot: Slot, monkeypatch, part: str
) -> None:
    import importlib

    mod = load_module(slot.mini / "proof/closure.py", "origin_metadata")
    if part == "filename":
        module = importlib.import_module("eii_custodian.publicdata.places.stage")
        monkeypatch.setattr(module, "__file__", str(slot.root / "other.py"))
    else:
        module = importlib.import_module("eii_custodian.publicdata.series")
        outside = slot.root / "namespace"
        outside.mkdir()
        location = (
            slot.mini / ".." / "namespace" if part == "namespace_dotdot" else outside
        )
        monkeypatch.setattr(
            module.__spec__, "submodule_search_locations", [str(location)]
        )
    with pytest.raises(mod.BindingError) as caught:
        mod.production_paths()
    assert caught.value.reason == "production_drift"


@pytest.mark.parametrize("kind", ["directory", "outside"])
def test_member_boundary_refusals(slot: Slot, kind: str) -> None:
    mod = load_module(slot.mini / "proof/closure.py", "member_boundaries")
    path = slot.mini / "custodian"
    if kind == "outside":
        path = slot.root / "outside.py"
        path.write_text("# invented\n")
    with pytest.raises(Exception) as caught:
        mod._member(slot.mini, path)
    assert isinstance(caught.value, mod.BindingError)
    assert caught.value.reason == "production_drift"


@pytest.mark.parametrize("kind", ["missing", "unknown", "different", "outside"])
def test_blob_match_refusal_sites(slot: Slot, kind: str) -> None:
    mod = load_module(slot.mini / "proof/closure.py", "blob_refusals")
    path = slot.mini / "custodian/publicdata/sources.yaml"
    blobs = mod._head_blobs(slot.mini)
    hashed = mod._hash_objects(slot.mini, [path])
    if kind == "missing":
        path.unlink()
    elif kind == "unknown":
        path = slot.mini / "unknown.py"
        path.write_text("# invented\n")
    elif kind == "outside":
        path = slot.root / "outside.py"
        path.write_text("# invented\n")
    else:
        hashed[str(path)] = "0" * 40
    try:
        result = mod._blob_matches(slot.mini, path, blobs, hashed)
    except ValueError:
        pytest.fail("relative-root failure escaped", pytrace=False)
    assert result is False


def _layout_case(slot: Slot, relation: str):
    copy, reference = slot.copy, slot.reference
    if relation == "equal":
        copy = reference
    elif relation == "nested":
        copy = reference / "nested"
        shutil.copytree(slot.copy, copy)
    elif relation == "copy_repo":
        copy = slot.mini / "inside-copy"
        shutil.copytree(slot.copy, copy)
    elif relation == "reference_repo":
        reference = slot.mini / "inside-reference"
        shutil.copytree(slot.reference, reference)
    marker = slot.root / "out" / "stage-ran"
    digest = _stub(
        slot.module,
        f"from pathlib import Path\nPath({str(marker)!r}).touch()\nprint('PASS')\n",
    )
    return copy, reference, digest, marker


@pytest.mark.parametrize(
    "relation,expected",
    [
        ("equal", "cache_copy_equals_reference"),
        ("nested", "cache_copy_inside_reference"),
        ("copy_repo", "cache_inside_repository"),
        ("reference_repo", "cache_inside_repository"),
    ],
)
def test_shell_layout_sites_are_isolated(
    slot: Slot, relation: str, expected: str
) -> None:
    copy, reference, digest, marker = _layout_case(slot, relation)
    result = shell(slot, digest, slot.root / "out", copy=copy, reference=reference)
    assert result.returncode == 2
    assert reason(result) == expected
    assert not marker.exists()


def test_equal_cache_layout_defences(slot: Slot) -> None:
    """Equality and containment each prevent the stage, with exact refusal code."""
    copy, reference, digest, marker = _layout_case(slot, "equal")
    result = shell(slot, digest, slot.root / "out", copy=copy, reference=reference)
    assert result.returncode == 2
    assert not marker.exists()


def test_shell_excess_arguments_are_refused(slot: Slot) -> None:
    digest = _stub(slot.module, "print('PASS')\n")
    result = run(
        [
            "bash",
            str(slot.shell),
            str(slot.copy),
            str(slot.reference),
            digest,
            str(slot.root / "out"),
            "extra",
        ]
    )
    assert result.returncode == 2
    assert reason(result) == "usage"
    assert not (slot.root / "out").exists()


def test_contract_review_link_refusal(slot: Slot) -> None:
    mod = load_module(slot.mini / "proof/stage_contract.py", "review_link")
    target = slot.mini / "custodian/publicdata/review/arabic_tag.txt"
    target.unlink()
    target.symlink_to(slot.copy / "snapshot_pins.json")
    with pytest.raises(mod.ContractError) as caught:
        mod.input_map(slot.mini, slot.copy)
    assert caught.value.reason == "unsupported_layout"


@pytest.mark.parametrize("kind", ["link", "fifo"])
def test_contract_entry_layout_refusal(slot: Slot, kind: str) -> None:
    mod = load_module(slot.mini / "proof/stage_contract.py", "entry_layout")
    target = slot.copy / "entry"
    if kind == "link":
        target.symlink_to(slot.reference / "snapshot_pins.json")
    else:
        os.mkfifo(target)
    with pytest.raises(mod.ContractError) as caught:
        mod._files(slot.copy)
    assert caught.value.reason == "unsupported_layout"


def test_receipt_shape_boundary_is_isolated(slot: Slot) -> None:
    mod = load_module(slot.check, "receipt_shape")
    path = slot.root / "receipt-array.json"
    path.write_text("[]\n")
    refused, payload = mod.load_receipt(path)
    assert refused == "receipt_not_object"
    assert payload is None


@pytest.mark.parametrize("fault", ["origin_none", "parent_import", "walker"])
def test_resolver_failure_mappings_are_closed(
    slot: Slot, monkeypatch, fault: str
) -> None:
    import importlib

    mod = load_module(slot.mini / "proof/closure.py", "resolver_mapping")
    if fault == "origin_none":
        stage_module = importlib.import_module("eii_custodian.publicdata.places.stage")
        monkeypatch.setattr(stage_module.__spec__, "origin", None)
    elif fault == "parent_import":
        original = importlib.import_module

        def importing(name, *args, **kwargs):
            if name == "eii_custodian.publicdata.places.stage":
                raise ImportError("untrusted_error_text")
            return original(name, *args, **kwargs)

        monkeypatch.setattr(importlib, "import_module", importing)
    else:

        def refusing(*_args, **_kwargs):
            raise mod.FingerprintUnavailable("module_unreadable")

        monkeypatch.setattr(mod._ReviewedClosure, "reach", refusing)
    with pytest.raises(Exception) as caught:
        mod.production_paths()
    assert isinstance(caught.value, mod.BindingError)
    assert caught.value.reason == "production_drift"


def test_fixture_seed_is_not_a_tracked_input() -> None:
    from conftest import PROOF, ROOT

    assert PROOF.is_relative_to(ROOT / ".overnight/tmp")


def test_shell_module_link_has_valid_hash(slot: Slot) -> None:
    target = slot.root / "stage-target.py"
    target.write_text("print('PASS')\n")
    slot.module.unlink()
    slot.module.symlink_to(target)
    result = shell(slot, module_sha(slot), slot.root / "out")
    assert result.returncode == 2
    assert reason(result) == "unsupported_layout"
    assert not (slot.root / "out").exists()


def test_shell_missing_module_has_reviewed_hash(slot: Slot) -> None:
    digest = module_sha(slot)
    slot.module.unlink()
    result = shell(slot, digest, slot.root / "out")
    assert result.returncode == 2
    assert reason(result) == "module_missing"


def test_shell_existing_output_has_valid_inputs(slot: Slot) -> None:
    digest = _stub(slot.module, "print('PASS')\n")
    output = slot.root / "out"
    output.mkdir()
    result = shell(slot, digest, output)
    assert result.returncode == 2
    assert reason(result) == "out_dir_exists"


def test_shell_wrong_hash_has_valid_stage(slot: Slot) -> None:
    _stub(slot.module, "print('PASS')\n")
    result = shell(slot, "0" * 64, slot.root / "out")
    assert result.returncode == 2
    assert reason(result) == "module_hash"
    assert not (slot.root / "out").exists()


def test_contract_traversal_refusal_is_isolated(slot: Slot) -> None:
    load_module(slot.mini / "proof/stage_contract.py", "traversal_refusal")
    target = slot.copy / "blocked"
    target.mkdir()
    (target / "item").write_text("invented\n")
    target.chmod(0)
    try:
        result = _uv_python(slot, "--list", str(slot.copy))
    finally:
        target.chmod(0o700)
    assert result.returncode == 2
    assert reason(result) == "listing_failed"
    assert result.stderr == ""


@pytest.mark.parametrize(
    "payload,expected",
    [
        (None, "run_record_missing"),
        (b"\xff", "run_record_unparsed"),
        (b"{", "run_record_unparsed"),
        (b"[]", "run_record_unparsed"),
        (b"{}", "run_record_field"),
        (b'{"started_utc":"wrong"}', "run_record_unparsed"),
    ],
    ids=["missing", "encoding", "json", "shape", "field", "date"],
)
def test_stage_calendar_refusal_sites(
    slot: Slot, payload: bytes | None, expected: str
) -> None:
    target = slot.copy / "build-run.json"
    if payload is None:
        target.unlink()
    else:
        target.write_bytes(payload)
    result = run(
        [
            "uv",
            "run",
            "--offline",
            "--locked",
            "python",
            str(slot.module),
            str(slot.copy),
        ]
    )
    assert result.returncode == 1
    assert reason(result) == expected
    assert result.stderr == ""


@pytest.mark.parametrize("kind", ["shape", "key_type", "duplicate"])
def test_point_index_refusals_are_isolated(slot: Slot, kind: str) -> None:
    mod = load_module(slot.mini / "proof/stage_contract.py", "point_index")
    rows = [_point("p1")]
    if kind == "shape":
        del rows[0]["caveat_key"]
    elif kind == "key_type":
        rows[0]["record_key"] = 0
    else:
        rows.append(dict(rows[0]))
    assert mod._building_index(rows) is None


@pytest.mark.parametrize("kind", ["key_type", "duplicate"])
def test_place_index_refusals_are_isolated(slot: Slot, kind: str) -> None:
    from test_stage_bindings import _place

    mod = load_module(slot.mini / "proof/stage_contract.py", "place_index")
    rows = [json.loads(_place("rel-a"))]
    if kind == "key_type":
        rows[0]["place_id"] = 0
    else:
        rows.append(dict(rows[0]))
    assert mod._by_place(rows) is None


def test_binding_resolver_error_mapping_is_isolated(slot: Slot, monkeypatch) -> None:
    from conftest import receipt_payload

    mod = load_module(slot.check, "binding_resolver")
    digest = module_sha(slot)
    payload = receipt_payload(slot, digest)

    def refusing(*_args):
        raise mod.BindingError("production_drift")

    monkeypatch.setattr(mod, "tree_drift", refusing)
    with pytest.raises(Exception) as caught:
        mod.binding_reason(
            payload,
            reference=slot.reference,
            copy=slot.copy,
            repo=slot.mini,
            expected_parent=payload["reference_listing_sha256"],
            expected_module=digest,
        )
    assert isinstance(caught.value, mod.ContractError)
    assert caught.value.reason == "production_drift"


@pytest.mark.parametrize(
    "kind",
    [
        "json_invalid",
        "object_shape",
        "object_held",
        "point_shape",
        "place_parse",
        "place_index",
        "flagship_envelope",
        "flagship_shape",
        "jsonl_invalid",
        "jsonl_shape",
        "body_shape",
    ],
)
def test_partition_refusal_boundaries(slot: Slot, monkeypatch, kind: str) -> None:
    """Isolate each withheld parser/partition outcome without a preceding checker."""
    from conftest import flagship_check
    from test_stage_bindings import _place

    mod = load_module(slot.mini / "proof/stage_contract.py", "partition_boundaries")
    if kind == "json_invalid":
        assert mod._json_value(b"{") is None
    elif kind == "object_shape":
        assert mod._object_keys(b"[]", b"{}", frozenset({"caveat_key"})) is False
    elif kind == "object_held":
        assert mod._object_keys(b'{"k":"a"}', b'{"k":"b"}', frozenset({"k"})) is False
    elif kind == "point_shape":
        assert mod._point_hold(b"{}", b"[]") is False
    elif kind == "place_parse":
        assert mod._place_hold(_place("rel-a").encode(), b"{") is False
    elif kind == "place_index":
        row = json.loads(_place("rel-a"))
        assert (
            mod._place_hold(
                _place("rel-a").encode(), json.dumps(dict(row, place_id=0)).encode()
            )
            is False
        )
    elif kind == "flagship_envelope":
        row = json.loads(flagship_check())
        row["caveat_key"] = "changed"
        assert (
            mod._flagship_hold(flagship_check().encode(), json.dumps(row).encode())
            is False
        )
    elif kind == "flagship_shape":
        monkeypatch.setattr(mod, "_object_keys", lambda *_args: True)
        assert mod._flagship_hold(b"[]", b"[]") is False
    elif kind == "jsonl_invalid":
        assert mod._jsonl(b"{") is None
    elif kind == "jsonl_shape":
        assert mod._jsonl(b"[]") is None
    else:
        assert mod._body_method({"body": []}) is None


@pytest.mark.parametrize("kind", ["link", "read"])
def test_member_refusal_is_isolated(slot: Slot, monkeypatch, kind: str) -> None:
    mod = load_module(slot.mini / "proof/closure.py", "member_refusal")
    path = slot.mini / "custodian/src/eii_custodian/publicdata/places/display.py"
    if kind == "link":
        link = slot.mini / "member-link.py"
        link.symlink_to(path)
        path = link
    else:
        original = Path.read_bytes

        def unreadable(target):
            if target == path:
                raise PermissionError("fixture-only")
            return original(target)

        monkeypatch.setattr(Path, "read_bytes", unreadable)
    with pytest.raises(Exception) as caught:
        mod._member(slot.mini, path)
    assert isinstance(caught.value, mod.BindingError)
    assert caught.value.reason == "production_drift"


@pytest.mark.parametrize("caller", ["stage", "checker", "closure"])
def test_each_root_translation_is_isolated(
    slot: Slot, monkeypatch, caller: str
) -> None:
    """Reach each caller's own translation after a shared-validator refusal."""
    if caller == "stage":
        mod = load_module(slot.module, "stage_root_translation")
        book = mod._sibling("repo_root")
        error = book.RootError("git_failed")
        function = mod.repository_root
        target, name = book, "repository_root"
        expected = mod.PlacesError
    elif caller == "checker":
        mod = load_module(slot.check, "checker_root_translation")
        error = mod.RootError("git_failed")
        function = mod.repository_root
        target, name = mod, "clone_root"
        expected = mod.ContractError
    else:
        mod = load_module(slot.mini / "proof/closure.py", "closure_root_translation")
        error = mod.RootError("git_failed")
        function = mod.package_root
        target, name = mod, "repository_root"
        expected = mod.BindingError

    def refusing(*_args):
        raise error

    monkeypatch.setattr(target, name, refusing)
    with pytest.raises(Exception) as caught:
        function()
    assert isinstance(caught.value, expected)
    assert caught.value.reason == "git_failed"


@pytest.mark.parametrize("caller", ["stage", "checker"])
def test_startup_import_refusal_is_closed(slot: Slot, caller: str) -> None:
    path = slot.mini / "custodian/src/eii_custodian/publicdata/places/__init__.py"
    path.write_text('raise ImportError("untrusted_error_text")\n')
    target = slot.module if caller == "stage" else slot.check
    result = run(["uv", "run", "--offline", "--locked", "python", str(target)])
    assert result.returncode == 2
    assert reason(result) == "production_drift"
    assert result.stderr == ""
    assert "untrusted_error_text" not in result.stdout
