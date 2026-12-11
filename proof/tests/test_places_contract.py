"""Checker bindings, output contract, partitions and refusals."""

from __future__ import annotations

import json
import stat
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest import (
    CACHE_INPUTS,
    REVIEW_INPUTS,
    UNREACHED,
    UNTOUCHED,
    Slot,
    check,
    contract,
    flagship_check,
    module_sha,
    producer_outputs,
    reason,
    receipt_payload,
    row,
    run,
    write_receipt,
)


def _ready(slot: Slot) -> tuple[Path, str, str]:
    return write_receipt(slot, module_sha(slot))


def test_checker_usage(slot: Slot) -> None:
    """The checker refuses a call that is not its five arguments."""
    result = run(["uv", "run", "--offline", "--locked", "python", str(slot.check)])
    assert result.returncode == 2
    assert reason(result) == "usage"


def test_review_names_match_the_caller_chain(slot: Slot) -> None:
    """The bound review names are the test's closed list."""
    book = contract(slot)
    if book is None:
        pytest.fail("missing stage contract")
    assert book.REVIEW_INPUTS == REVIEW_INPUTS


def test_unreached_names_match(slot: Slot) -> None:
    """Downstream names are reported and are not an equality exemption."""
    book = contract(slot)
    if book is None:
        pytest.fail("missing stage contract")
    assert book.unreached_names() == UNREACHED


def test_producer_outputs_are_compared(slot: Slot) -> None:
    """An output named by stage.py and omitted from the reference is refused."""
    omitted = producer_outputs()[-1]
    (slot.reference / omitted).unlink()
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "output_missing"
    assert row(result, omitted)[1] == "missing_in_reference"


def test_missing_output_on_the_copy_is_output_missing(slot: Slot) -> None:
    """A places output absent from the copy is output_missing."""
    name = producer_outputs()[0]
    (slot.copy / name).unlink()
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "output_missing"
    assert row(result, name)[1] == "missing_in_copy"
    assert row(result, name)[3] == "-"


def test_downstream_rows_are_unreached(slot: Slot) -> None:
    """Frame, graph, fsq and draw rows are unreached, never equal."""
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 0, result.stdout
    for name in UNREACHED:
        parsed = row(result, name)
        assert parsed[1] == "unreached"
        assert parsed[1] != "equal"


def test_untouched_change_is_unexpected(slot: Slot) -> None:
    """A file the stage neither reads nor writes must stay byte-equal."""
    (slot.copy / UNTOUCHED).write_text("different\n", encoding="utf-8")
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unexpected_change"
    assert row(result, UNTOUCHED)[1] == "changed"


def test_places_output_change_holds_when_protected_keys_hold(slot: Slot) -> None:
    """A review-closed field may change. Protected keys stay put."""
    path = slot.copy / "places_s2_t06" / "build_report.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["decision"] = "other"
    path.write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 0, result.stdout
    assert row(result, "places_s2_t06/build_report.json")[1] == "changed"


def test_unrelated_manifest_part_is_refused(slot: Slot) -> None:
    """manifest_sha256 is not a review-controlled part."""
    path = slot.copy / "places_s2_t06" / "flagship_check.json"
    payload = json.loads(flagship_check())
    payload["manifest_sha256"] = "different"
    path.write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unrelated_part"


def test_unrelated_caveat_part_is_refused(slot: Slot) -> None:
    """caveat_key is constant in the producer and must stay equal."""
    path = slot.copy / "places_s2_t06" / "build_report.json"
    payload = json.loads(path.read_text(encoding="utf-8"))
    payload["caveat_key"] = "other"
    path.write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unrelated_part"


def test_unclassified_stage_file_is_refused(slot: Slot) -> None:
    """A places-directory file outside the output contract is unclassified."""
    extra = slot.copy / "places_s2_t06" / "extra.json"
    extra.write_text("{}\n", encoding="utf-8")
    (slot.reference / "places_s2_t06" / "extra.json").write_text(
        "{}\n", encoding="utf-8"
    )
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unclassified"


def test_parent_argument_mismatch(slot: Slot) -> None:
    """The expected acquisition parent is the caller's argument."""
    receipt, _parent, module = _ready(slot)
    result = check(slot, receipt, "0" * 64, module)
    assert result.returncode == 1
    assert reason(result) == "parent_mismatch"


def test_receipt_reference_listing_mismatch(slot: Slot) -> None:
    """The receipt's reference listing must match a fresh listing."""
    receipt, parent, module = write_receipt(
        slot, module_sha(slot), reference_listing_sha256="1" * 64
    )
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "reference_listing"


def test_module_argument_mismatch(slot: Slot) -> None:
    """The expected module hash is the caller's argument."""
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, "2" * 64)
    assert result.returncode == 1
    assert reason(result) == "module_hash"
    assert module != "2" * 64


def test_receipt_module_mismatch(slot: Slot) -> None:
    """The receipt's module hash must match a fresh hash of the module."""
    receipt, parent, _module = write_receipt(
        slot, module_sha(slot), stage_calling_module_sha256="3" * 64
    )
    result = check(slot, receipt, parent, module_sha(slot))
    assert result.returncode == 1
    assert reason(result) == "module_receipt"


def test_copy_listing_mismatch(slot: Slot) -> None:
    """The copy's non-output listing must match a fresh digest."""
    receipt, parent, module = write_receipt(
        slot, module_sha(slot), copy_listing_sha256="4" * 64
    )
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "copy_listing"


def test_output_manifest_mismatch(slot: Slot) -> None:
    """The output manifest must match a fresh digest of the places outputs."""
    receipt, parent, module = write_receipt(
        slot, module_sha(slot), copy_output_manifest_sha256="5" * 64
    )
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "output_manifest"


@pytest.mark.parametrize("rel", REVIEW_INPUTS)
def test_review_binding(slot: Slot, rel: str) -> None:
    """Changing one review file and nothing else is that file's binding."""
    receipt, parent, module = _ready(slot)
    path = slot.mini / rel
    path.write_text(path.read_text(encoding="utf-8") + "x", encoding="utf-8")
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == f"input_hash:tree:{rel}"


@pytest.mark.parametrize("rel", CACHE_INPUTS)
def test_cache_input_binding(slot: Slot, rel: str) -> None:
    """Changing one cache prerequisite and nothing else is that file's binding."""
    receipt, parent, module = _ready(slot)
    path = slot.copy / rel
    path.write_text(path.read_text(encoding="utf-8") + "x", encoding="utf-8")
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == f"input_hash:cache:{rel}"


def test_other_head_is_receipt_stale(slot: Slot) -> None:
    """A receipt whose head is not the repository HEAD is receipt_stale."""
    receipt, parent, module = write_receipt(slot, module_sha(slot), head="0" * 40)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "receipt_stale"


def test_other_tree_is_receipt_stale(slot: Slot) -> None:
    """A receipt whose tree is not the repository tree is receipt_stale."""
    receipt, parent, module = write_receipt(slot, module_sha(slot), tree="1" * 40)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "receipt_stale"


def test_other_kind_is_receipt_wrong_kind(slot: Slot) -> None:
    """A receipt that is not a places-stage proof is receipt_wrong_kind."""
    receipt, parent, module = write_receipt(
        slot, module_sha(slot), kind="full_acquisition"
    )
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "receipt_wrong_kind"


def test_rc_1_is_replay_failed(slot: Slot) -> None:
    """A receipt whose stage rc is 1 is replay_failed."""
    receipt, parent, module = write_receipt(slot, module_sha(slot), stage_rc=1)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "replay_failed"


def test_verdict_not_pass_is_replay_failed(slot: Slot) -> None:
    """A receipt whose verdict is not PASS is replay_failed."""
    receipt, parent, module = write_receipt(slot, module_sha(slot), verdict="REFUSED")
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "replay_failed"


def test_non_integer_rc_is_replay_rc_type(slot: Slot) -> None:
    """A receipt whose stage rc is not an integer is replay_rc_type."""
    receipt, parent, module = write_receipt(slot, module_sha(slot), stage_rc=True)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "replay_rc_type"


def test_seed_present_is_refused(slot: Slot) -> None:
    """The stage takes no seed. A seed value is seed_present."""
    receipt, parent, module = write_receipt(slot, module_sha(slot), seed="11")
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "seed_present"


def test_seed_missing_is_refused(slot: Slot) -> None:
    """The seed field is required and null."""
    payload = receipt_payload(slot, module_sha(slot))
    del payload["seed"]
    path = slot.root / "receipt.json"
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    parent = str(payload["reference_listing_sha256"])
    result = check(slot, path, parent, module_sha(slot))
    assert result.returncode == 1
    assert reason(result) == "seed_missing"


def test_malformed_receipt(slot: Slot) -> None:
    """A receipt that is not JSON is receipt_malformed."""
    path = slot.root / "receipt.json"
    path.write_text("{", encoding="utf-8")
    result = check(slot, path, "ab", module_sha(slot))
    assert result.returncode == 1
    assert reason(result) == "receipt_malformed"


def test_non_object_receipt(slot: Slot) -> None:
    """A JSON receipt that is not an object is receipt_not_object."""
    path = slot.root / "receipt.json"
    path.write_text("[]\n", encoding="utf-8")
    result = check(slot, path, "ab", module_sha(slot))
    assert result.returncode == 1
    assert reason(result) == "receipt_not_object"


def test_unreadable_receipt_is_receipt_stale(slot: Slot) -> None:
    """A receipt that cannot be read is receipt_stale."""
    result = check(slot, slot.root / "absent.json", "ab", module_sha(slot))
    assert result.returncode == 1
    assert reason(result) == "receipt_stale"


def test_git_failure_is_closed(slot: Slot) -> None:
    """A repository that is not a git checkout is git_failed."""
    import shutil

    receipt, parent, module = _ready(slot)
    shutil.rmtree(slot.mini / ".git")
    result = check(slot, receipt, parent, module)
    assert result.returncode == 2
    assert reason(result) == "git_failed"


def test_unreadable_input_is_hash_failed(slot: Slot) -> None:
    """An unreadable prerequisite is hash_failed, not a passing proof."""
    receipt, parent, module = _ready(slot)
    path = slot.copy / "snapshot_pins.json"
    path.chmod(0)
    try:
        result = check(slot, receipt, parent, module)
        assert result.returncode == 2
        assert reason(result) == "hash_failed"
    finally:
        path.chmod(stat.S_IRUSR | stat.S_IWUSR)


def test_docstring_lists_closed_reasons() -> None:
    """Both helpers document every exit code and closed reason."""
    shell = (Path(__file__).resolve().parents[1] / "scoped_replay.sh").read_text(
        encoding="utf-8"
    )
    checker = (Path(__file__).resolve().parents[1] / "coverage_check.py").read_text(
        encoding="utf-8"
    )
    for token in (
        "usage",
        "module_hash",
        "unsupported_layout",
        "listing_failed",
        "reference_changed",
        "parent_changed",
    ):
        assert token in shell
    for token in (
        "usage",
        "receipt_malformed",
        "receipt_not_object",
        "replay_rc_type",
        "output_missing",
        "unrelated_part",
        "unclassified",
        "hash_failed",
        "seed_present",
    ):
        assert token in checker
