"""One exact result for each refusal branch that had no isolated test."""

from __future__ import annotations

import json
import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest import (
    Slot,
    check,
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
        f'if [[ "$*" == *"{slot.mini}"* && "$*" == *"HEAD^{{tree}}"* ]]; then\n'
        f'  n=0; if [ -f "{count}" ]; then n=$(cat "{count}"); fi\n'
        f'  echo $((n + 1)) > "{count}"\n'
        '  if [ "$n" -ge 1 ]; then\n'
        "    printf '%s\\n' 'bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb'\n"
        "    exit 0\n"
        "  fi\n"
        "fi\n"
        f'exec {real.stdout.strip()} "$@"\n'
    )
    env = _shim(slot.root / "bin", "git", body)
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
