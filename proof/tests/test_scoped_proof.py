"""Invented directories only. These tests never open a real acquisition cache."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
from collections.abc import Iterator
from pathlib import Path

import pytest

from eii_custodian.publicdata.assembly_inventory import INVENTORY
from eii_custodian.publicdata.frame.municipality_output import MUNICIPALITY_OUTPUT

ROOT = Path(__file__).resolve().parents[2]
SHELL = ROOT / "proof" / "scoped_replay.sh"
CHECK = ROOT / "proof" / "coverage_check.py"
KIND = "assembly_replay_scoped"
PLACES_OUTPUTS = (
    "places_s2_t06/build_report.json",
    "places_s2_t06/flagship_check.json",
    "places_s2_t06/place_points.json",
    "places_s2_t06/pub_place.jsonl",
    "places_s2_t06/pub_place_verification.jsonl",
)
INPUTS = {
    "review/verified_places.csv": ROOT
    / "custodian/publicdata/review/verified_places.csv",
    "review/flagship_candidates.yaml": ROOT
    / "custodian/publicdata/review/flagship_candidates.yaml",
    "review/licences/CDLA-Permissive-2.0.txt": ROOT
    / "custodian/publicdata/review/licences/CDLA-Permissive-2.0.txt",
    "places/review.py": ROOT
    / "custodian/src/eii_custodian/publicdata/places/review.py",
}


@pytest.fixture
def tmp_path() -> Iterator[Path]:
    """Invented directory outside the clone.

    The wrapper refuses a cache inside the repository. This machine keeps
    pytest's own temporary directory under the clone, so these tests use
    ``/tmp`` and remove it.
    """
    directory = Path(tempfile.mkdtemp(prefix="eii-plreplay-", dir="/tmp"))
    resolved = directory.resolve()
    assert ROOT.resolve() not in resolved.parents
    yield directory
    shutil.rmtree(directory)


def _run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def _git(*args: str) -> str:
    result = _run(["git", *args])
    assert result.returncode == 0, result.stderr
    return result.stdout.strip()


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _reason(result: subprocess.CompletedProcess[str]) -> str:
    lines = result.stdout.splitlines()
    return lines[-1] if lines else ""


def _shell(
    copy: Path,
    reference: Path,
    replay: Path,
    out: Path,
    *,
    seed: str = "11",
) -> subprocess.CompletedProcess[str]:
    return _run(
        [
            "bash",
            str(SHELL),
            str(copy),
            str(reference),
            seed,
            str(replay),
            str(out),
        ]
    )


def _check(
    reference: Path, copy: Path, receipt: Path
) -> subprocess.CompletedProcess[str]:
    return _run(
        [
            "uv",
            "run",
            "--locked",
            "python",
            str(CHECK),
            str(reference),
            str(copy),
            str(receipt),
        ]
    )


def _stub(path: Path, body: str) -> None:
    path.write_text(body, encoding="utf-8")


def _output_names() -> tuple[str, ...]:
    names = [path for item in INVENTORY for path in item.outputs]
    names.append(MUNICIPALITY_OUTPUT.as_posix())
    names.extend(PLACES_OUTPUTS)
    return tuple(sorted(set(names)))


def _fill(cache: Path) -> None:
    for name in _output_names():
        target = cache / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("invented\n", encoding="utf-8")


def _pair(tmp: Path) -> tuple[Path, Path]:
    reference = tmp / "reference"
    copy = tmp / "copy"
    _fill(reference)
    _fill(copy)
    return reference, copy


def _receipt(path: Path, **overrides: object) -> None:
    payload: dict[str, object] = {
        "kind": KIND,
        "head": _git("rev-parse", "HEAD"),
        "tree": _git("rev-parse", "HEAD^{tree}"),
        "replay_rc": 0,
        "verdict": "PASS",
    }
    payload.update(overrides)
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")


def _row(result: subprocess.CompletedProcess[str], name: str) -> list[str]:
    prefix = name + " "
    for line in result.stdout.splitlines():
        if line.startswith(prefix):
            return line.split(" ")
    pytest.fail(f"missing row {name}")


def test_replay_writing_reference_cache_exits_reference_changed(tmp_path: Path) -> None:
    """A stub that writes into the reference cache is reference_changed."""
    reference = tmp_path / "reference"
    copy = tmp_path / "copy"
    reference.mkdir()
    copy.mkdir()
    (reference / "kept").write_text("same\n", encoding="utf-8")
    replay = tmp_path / "replay.py"
    touched = reference / "touched"
    _stub(
        replay,
        "import pathlib, sys\n"
        f"pathlib.Path({str(touched)!r}).write_text('x', encoding='utf-8')\n"
        "print('PASS')\n",
    )
    result = _shell(copy, reference, replay, tmp_path / "out")
    assert result.returncode == 3
    assert _reason(result) == "reference_changed"


def test_existing_out_dir_is_refused(tmp_path: Path) -> None:
    """An output directory that already exists is refused."""
    reference = tmp_path / "reference"
    copy = tmp_path / "copy"
    reference.mkdir()
    copy.mkdir()
    out = tmp_path / "out"
    out.mkdir()
    replay = tmp_path / "replay.py"
    _stub(replay, "print('PASS')\n")
    result = _shell(copy, reference, replay, out)
    assert result.returncode == 2
    assert _reason(result) == "out_dir_exists"


def test_cache_copy_equal_to_reference_is_refused(tmp_path: Path) -> None:
    """The same path for both caches is refused."""
    cache = tmp_path / "cache"
    cache.mkdir()
    replay = tmp_path / "replay.py"
    _stub(replay, "print('PASS')\n")
    result = _shell(cache, cache, replay, tmp_path / "out")
    assert result.returncode == 2
    assert _reason(result) == "cache_copy_equals_reference"


def test_cache_copy_inside_reference_is_refused(tmp_path: Path) -> None:
    """A copy nested inside the reference cache is refused."""
    reference = tmp_path / "reference"
    copy = reference / "copy"
    copy.mkdir(parents=True)
    replay = tmp_path / "replay.py"
    _stub(replay, "print('PASS')\n")
    result = _shell(copy, reference, replay, tmp_path / "out")
    assert result.returncode == 2
    assert _reason(result) == "cache_copy_inside_reference"


def test_cache_copy_inside_repository_is_refused(tmp_path: Path) -> None:
    """A copy inside this repository is refused."""
    inside = ROOT / ".overnight" / "tmp" / "plreplay-copy"
    inside.mkdir(parents=True, exist_ok=True)
    reference = tmp_path / "reference"
    reference.mkdir()
    replay = tmp_path / "replay.py"
    _stub(replay, "print('PASS')\n")
    result = _shell(inside, reference, replay, tmp_path / "out")
    assert result.returncode == 2
    assert _reason(result) == "cache_inside_repository"


def test_reference_cache_inside_repository_is_refused(tmp_path: Path) -> None:
    """A reference cache inside this repository is refused."""
    inside = ROOT / ".overnight" / "tmp" / "plreplay-reference"
    inside.mkdir(parents=True, exist_ok=True)
    copy = tmp_path / "copy"
    copy.mkdir()
    replay = tmp_path / "replay.py"
    _stub(replay, "print('PASS')\n")
    result = _shell(copy, inside, replay, tmp_path / "out")
    assert result.returncode == 2
    assert _reason(result) == "cache_inside_repository"


def test_replay_nonzero_exits_with_replay_rc(tmp_path: Path) -> None:
    """A failing replay is recorded and its exit code is returned."""
    reference = tmp_path / "reference"
    copy = tmp_path / "copy"
    reference.mkdir()
    copy.mkdir()
    (reference / "kept").write_text("same\n", encoding="utf-8")
    replay = tmp_path / "replay.py"
    _stub(replay, "print('REFUSED')\nraise SystemExit(1)\n")
    out = tmp_path / "out"
    result = _shell(copy, reference, replay, out)
    assert result.returncode == 1
    receipt = json.loads((out / "receipt.json").read_text(encoding="utf-8"))
    assert receipt["replay_rc"] == 1
    assert receipt["verdict"] == "REFUSED"
    assert receipt["kind"] == KIND


def test_wrong_argument_count_is_refused(tmp_path: Path) -> None:
    """The wrapper refuses a call that is not its five arguments."""
    result = _run(["bash", str(SHELL)])
    assert result.returncode == 2
    assert _reason(result) == "usage"


def test_changed_file_outside_affected_is_unexpected_change(tmp_path: Path) -> None:
    """A changed assembly output outside AFFECTED is unexpected_change."""
    reference, copy = _pair(tmp_path)
    changed = copy / "assembly" / "intake_evidence.json"
    changed.write_text("different\n", encoding="utf-8")
    receipt = tmp_path / "receipt.json"
    _receipt(receipt)
    result = _check(reference, copy, receipt)
    assert result.returncode == 1
    assert _reason(result) == "unexpected_change"
    row = _row(result, "assembly/intake_evidence.json")
    assert row[1] == "changed"


def test_only_affected_files_changed_exits_zero(tmp_path: Path) -> None:
    """A change confined to a places output exits 0."""
    reference, copy = _pair(tmp_path)
    changed = copy / "places_s2_t06" / "pub_place.jsonl"
    changed.write_text("places-row\n", encoding="utf-8")
    receipt = tmp_path / "receipt.json"
    _receipt(receipt)
    result = _check(reference, copy, receipt)
    assert result.returncode == 0
    row = _row(result, "places_s2_t06/pub_place.jsonl")
    assert row[1] == "changed"
    assert row[2] != row[3]
    same = _row(result, "assembly/intake_evidence.json")
    assert same[1] == "equal"
    assert same[2] == same[3]


def test_missing_output_is_output_missing(tmp_path: Path) -> None:
    """An assembly output absent from the copy is output_missing."""
    reference, copy = _pair(tmp_path)
    (copy / "assembly" / "busyness.json").unlink()
    receipt = tmp_path / "receipt.json"
    _receipt(receipt)
    result = _check(reference, copy, receipt)
    assert result.returncode == 1
    assert _reason(result) == "output_missing"
    row = _row(result, "assembly/busyness.json")
    assert row[1] == "missing_in_copy"
    assert row[3] == "-"


def test_receipt_with_another_head_is_receipt_stale(tmp_path: Path) -> None:
    """A receipt whose head is not the repository HEAD is receipt_stale."""
    reference, copy = _pair(tmp_path)
    receipt = tmp_path / "receipt.json"
    _receipt(receipt, head="0" * 40)
    result = _check(reference, copy, receipt)
    assert result.returncode == 1
    assert _reason(result) == "receipt_stale"


def test_receipt_with_another_tree_is_receipt_stale(tmp_path: Path) -> None:
    """A receipt whose tree is not the repository tree is receipt_stale."""
    reference, copy = _pair(tmp_path)
    receipt = tmp_path / "receipt.json"
    _receipt(receipt, tree="1" * 40)
    result = _check(reference, copy, receipt)
    assert result.returncode == 1
    assert _reason(result) == "receipt_stale"


def test_receipt_with_another_kind_is_receipt_wrong_kind(tmp_path: Path) -> None:
    """A receipt that is not an assembly replay is receipt_wrong_kind."""
    reference, copy = _pair(tmp_path)
    receipt = tmp_path / "receipt.json"
    _receipt(receipt, kind="full_acquisition")
    result = _check(reference, copy, receipt)
    assert result.returncode == 1
    assert _reason(result) == "receipt_wrong_kind"


def test_receipt_with_rc_1_is_replay_failed(tmp_path: Path) -> None:
    """A receipt whose replay rc is 1 is replay_failed."""
    reference, copy = _pair(tmp_path)
    receipt = tmp_path / "receipt.json"
    _receipt(receipt, replay_rc=1)
    result = _check(reference, copy, receipt)
    assert result.returncode == 1
    assert _reason(result) == "replay_failed"


def test_receipt_verdict_not_pass_is_replay_failed(tmp_path: Path) -> None:
    """A receipt whose verdict is not PASS is replay_failed."""
    reference, copy = _pair(tmp_path)
    receipt = tmp_path / "receipt.json"
    _receipt(receipt, verdict="REFUSED")
    result = _check(reference, copy, receipt)
    assert result.returncode == 1
    assert _reason(result) == "replay_failed"


def test_unreadable_receipt_is_receipt_stale(tmp_path: Path) -> None:
    """A receipt that cannot be read is receipt_stale."""
    reference, copy = _pair(tmp_path)
    result = _check(reference, copy, tmp_path / "absent.json")
    assert result.returncode == 1
    assert _reason(result) == "receipt_stale"


def test_receipt_hashes_match_file_bytes(tmp_path: Path) -> None:
    """The receipt hashes are the bytes of the inputs and the replay file."""
    reference = tmp_path / "reference"
    copy = tmp_path / "copy"
    reference.mkdir()
    copy.mkdir()
    (reference / "note.txt").write_text("invented", encoding="utf-8")
    replay = tmp_path / "replay.py"
    _stub(replay, "print('PASS')\n")
    out = tmp_path / "out"
    result = _shell(copy, reference, replay, out, seed="11")
    assert result.returncode == 0
    receipt = json.loads((out / "receipt.json").read_text(encoding="utf-8"))
    assert receipt["kind"] == KIND
    assert receipt["head"] == _git("rev-parse", "HEAD")
    assert receipt["tree"] == _git("rev-parse", "HEAD^{tree}")
    assert receipt["seed"] == "11"
    assert receipt["replay_rc"] == 0
    assert receipt["verdict"] == "PASS"
    assert receipt["replay_py_sha256"] == _sha256(replay)
    assert receipt["inputs_sha256"] == {
        name: _sha256(path) for name, path in INPUTS.items()
    }
    assert receipt["started_at"]
    assert receipt["ended_at"]
    listed = (out / "reference.list").read_text(encoding="utf-8").splitlines()
    digest = _sha256(reference / "note.txt")
    assert f"{digest} 8 note.txt" in listed
    assert (reference / "note.txt").read_text(encoding="utf-8") == "invented"
