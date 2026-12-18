"""One-input refusals of the accident producer. Helpers stay in the producer tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from custodian.tests.test_accident_producer import _attach_release, _producer, _ready
from custodian.tests.test_accident_start import _build

from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.assembly_io import write_record
from eii_custodian.release.assembly import build


def test_invalid_pin_refuses_before_a_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state, _snapshot, cache = _ready(tmp_path, monkeypatch)
    write_record(cache, "snapshot_pins.json", {"accident": "not-a-digest"})
    with pytest.raises(AssemblyError, match=r"^accident_receipt_invalid$"):
        _producer(state)
    assert "pub_accident_zone" not in state.tables


def test_missing_snapshot_body_refuses_before_a_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state, _snapshot, cache = _ready(tmp_path, monkeypatch)
    write_record(cache, "snapshot_pins.json", {"accident": "ab" * 32})
    with pytest.raises(AssemblyError, match=r"^accident_receipt_invalid$"):
        _producer(state)
    assert "pub_accident_zone" not in state.tables


def test_non_list_body_refuses_before_a_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state, _snapshot, _cache = _ready(tmp_path, monkeypatch, body=b"{}")
    with pytest.raises(AssemblyError, match=r"^accident_record_invalid$"):
        _producer(state)
    assert "pub_accident_zone" not in state.tables


def test_undecodable_body_refuses_before_a_table(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state, _snapshot, _cache = _ready(tmp_path, monkeypatch, body=b"not-json")
    with pytest.raises(AssemblyError, match=r"^accident_record_invalid$"):
        _producer(state)
    assert "pub_accident_zone" not in state.tables


def test_entry_without_a_selection_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state, _snapshot, cache = _ready(tmp_path, monkeypatch)
    (cache / "snapshot_pins.json").unlink()
    assert _producer(state) == {}
    assert "pub_accident_zone" not in state.tables


def test_missing_binding_record_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache, _snapshot = _build(tmp_path, monkeypatch)
    _attach_release(cache)
    destination = tmp_path / "release"
    with pytest.raises(AssemblyError, match=r"^accident_binding_disagreement$"):
        build(cache, destination)
    assert not destination.exists()


def test_symlink_review_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state, _snapshot, _cache = _ready(tmp_path, monkeypatch, write_review=False)
    target = tmp_path / "elsewhere.json"
    target.write_text("{}")
    (state.review / "accident_review.json").symlink_to(target)
    with pytest.raises(AssemblyError, match=r"^accident_review_invalid$"):
        _producer(state)
    assert "pub_accident_zone" not in state.tables
