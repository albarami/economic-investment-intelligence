"""ACQ38 C1/C2. A pin lookup is already access, even if no body is read."""

from __future__ import annotations

import builtins
import io
import json
import os
import sys
from collections.abc import Callable
from dataclasses import asdict, replace
from importlib.util import find_spec
from pathlib import Path
from typing import Any, TypedDict

import pytest

from eii_custodian.publicdata.fetch.cadence import Cadence
from eii_custodian.publicdata.fetch.fingerprint import SCHEMA, _canonical, closed_encode
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.fetch.snapshots import reviewed_selections

_KEYS = (
    "SYN-file",
    "SYN-note",
    "SYN-unreached",
    "SYN-busy",
    "SYN-awards",
    "SYN-list",
    "SYN-list/part",
)
_ADAPTER = "custodian/src/eii_custodian/publicdata/assembly_adapters.py"
_FILES = {
    _ADAPTER: "# SYN-adapter A",
    "custodian/src/eii_custodian/publicdata/fetch/build.py": "# SYN-code A",
    "custodian/publicdata/review/SYN.yaml": "shared: A",
    "uv.lock": "# SYN-lock A",
    "eii": "# SYN-launcher A",
}
_PIN = {"SYN-file": sha256_hex(b"SYN selected bytes")}

type _Events = list[tuple[str, str]]
type _Boundary = tuple[Path, _Events]
type _Sealed = tuple[bytes, str]
type _Records = dict[str, dict[str, Any]]


class _Inventory(TypedDict):
    keys: list[str]
    raw: str
    files: dict[str, str]
    records: _Records


def _entry(key: str) -> Entry:
    return Entry(
        refetch=Cadence("none", "frequency_unconfirmed", ""),
        key=key,
        source_id=key,
        slug="",
        kind="https_file",
        title_en="SYN invented source",
        publisher="SYN invented publisher",
        licence_id="CC-BY-4.0",
        licence_basis="dataset",
        decision_record="",
        fetch_host="www.data.gov.qa",
        url=f"https://www.data.gov.qa/SYN/{key}.bin",
        terms_url="",
        nightly_live_fetch=False,
        public_splits=(),
        commit_allowed=False,
        release_tables=(),
        caveat_keys=(),
        columns=(),
        row_count_min=None,
        row_count_max=None,
        period_first="",
        period_last="",
        period_field="",
        reconciliation="none",
        skip_reason="",
        extension="bin",
        landing_url="",
        terms_words="SYN invented terms",
        terms_read_on="2026-11-21",
    )


def _change_byte(value: str) -> str:
    changed = value[:-1] + ("b" if value[-1] != "b" else "a")
    assert len(changed.encode()) == len(value.encode()) and changed != value
    return changed


def _records(entries: list[Entry], files: dict[str, str]) -> _Records:
    """Invented ordinary comparison records. No journal or stored proof."""
    loaded, code, data, lock, launcher = (
        sha256_hex(value.encode()) for value in files.values()
    )
    records: _Records = {}
    for row in entries:
        record = dict(
            schema=SCHEMA,
            entry=closed_encode(row),
            branch="file",
            code=code,
            data=data,
            python=".".join(map(str, sys.version_info[:3])),
            uv_lock=lock,
            loaded=loaded,
            named_files={"eii": launcher},
        )
        if row.kind == "citation_only":
            record["branch"] = "citation"
        if row.key == "SYN-list":
            record.update(
                branch="listing",
                siblings=[[entries[-1].key, closed_encode(entries[-1])]],
            )
        if row.key == "SYN-busy":
            record.update(
                branch="besttime",
                busyness={"phase": "production", "files": {"SYN": sha256_hex(b"SYN")}},
            )
        if row.key == "SYN-awards":
            record.update(
                branch="paged_cards",
                intake=["2031-05-01", "SYN-cutoff", sha256_hex(b"SYN workbook")],
            )
        records[row.key] = record
    return records


def _inventory(change: str = "") -> _Inventory:
    entries = [_entry(key) for key in _KEYS]
    entries[1] = replace(entries[1], kind="citation_only")
    entries[3] = replace(entries[3], kind="besttime")
    entries[4] = replace(entries[4], kind="paged_cards", source_id="tenders_pub")
    if change in _KEYS:
        index = _KEYS.index(change)
        row = entries[index]
        entries[index] = replace(row, title_en=_change_byte(row.title_en))
    raw = _canonical([asdict(row) for row in entries]) + " "
    if change == "raw":
        raw = raw[:-1] + "\n"
    files = dict(_FILES)
    if change in files:
        files[change] = _change_byte(files[change])
    records = _records(entries, files)
    first = records[_KEYS[0]]
    if change == "python":
        suffix = "0" if first["python"][-1] != "0" else "1"
        first["python"] = first["python"][:-1] + suffix
    elif change == "busyness":
        busy = records["SYN-busy"]["busyness"]["files"]
        busy["SYN"] = _change_byte(busy["SYN"])
    elif change == "intake":
        intake = records["SYN-awards"]["intake"]
        intake[-1] = _change_byte(intake[-1])
    elif change in {"loaded", "code", "data", "uv_lock"}:
        first[change] = _change_byte(first[change])
    elif change == "named_files":
        named = first["named_files"]
        named["eii"] = _change_byte(named["eii"])
    elif change == "branch":
        first["branch"] = "grid"
    elif change == "schema":
        first["schema"] += 1
    elif change == "siblings":
        child = replace(entries[-1], title_en=_change_byte(entries[-1].title_en))
        records["SYN-list"]["siblings"] = [[child.key, closed_encode(child)]]
    keys = list(_KEYS)
    if change == "missing":
        keys.pop()
    elif change == "duplicate":
        keys.append(keys[0])
    elif change == "reorder":
        keys[0], keys[1] = keys[1], keys[0]
    elif change == "replace":
        keys[1] = "SYN-other"
    return dict(keys=keys, raw=raw, files=files, records=records)


def _sealed(inventory: _Inventory) -> _Sealed:
    body = _canonical(inventory).encode()
    return body, sha256_hex(body)


def _watch(
    monkeypatch: pytest.MonkeyPatch,
    root: Path,
    events: _Events,
    module: object,
    name: str,
) -> None:
    original: Callable[..., object] = getattr(module, name)

    def observed(
        path: str | bytes | os.PathLike[str] | os.PathLike[bytes] | int = ".",
        *args: object,
        **kwargs: object,
    ) -> object:
        if not isinstance(path, int):
            target = Path(os.path.abspath(os.fsdecode(path)))
            if target.is_relative_to(root):
                events.append((name, str(target.relative_to(root))))
        return original(path, *args, **kwargs)

    monkeypatch.setattr(module, name, observed)


@pytest.fixture
def boundary(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Boundary:
    root = tmp_path / "SYN-retained"
    root.mkdir()
    (root / "snapshot_pins.json").write_text(json.dumps(_PIN))
    events: _Events = []
    for name in ("stat", "lstat", "access", "readlink", "listdir", "scandir", "open"):
        _watch(monkeypatch, root, events, os, name)
    for module in (builtins, io):
        _watch(monkeypatch, root, events, module, "open")
    _watch(monkeypatch, root, events, Path, "resolve")
    _watch(monkeypatch, root, events, os.path, "realpath")
    return root, events


def test_access_witness_detects_early_operations(boundary: _Boundary) -> None:
    root, events = boundary
    for name in ("index", "receipt", "inputs", "body", "journal"):
        (root / name).exists()
        assert ("stat", name) in events
    root.resolve()
    list(root.iterdir())
    assert reviewed_selections(root) == _PIN
    assert ("resolve", ".") in events
    assert any(op in {"scandir", "listdir"} for op, _ in events)
    assert ("open", "snapshot_pins.json") in events


def _observe(
    boundary: _Boundary, stage: str, original: _Sealed, merged: _Sealed
) -> str | None:
    """Probe the existing first reader. Only an actual verifier may record parity."""
    root, events = boundary
    for body, digest in (original, merged):
        assert sha256_hex(body) == digest
    # U has the selection reader but no whole-run verifier. Expose its actual
    # filesystem operations on this invented root instead of failing to import.
    if find_spec("acq38_run") is not None:
        from acq38_run import verify_scope

        try:
            verify_scope(original, merged, stage=stage)
        except ValueError as error:
            return str(error)
        events.append(("parity", stage))
    assert reviewed_selections(root) == _PIN
    return None


@pytest.mark.parametrize("stage", ["initial", "step_b"])
@pytest.mark.parametrize(
    "change",
    [
        "SYN-file",
        "SYN-note",
        "SYN-unreached",
        "raw",
        "missing",
        "duplicate",
        "reorder",
        "replace",
    ],
)
def test_declared_source_before_read(
    boundary: _Boundary, stage: str, change: str
) -> None:
    original, merged = _inventory(), _inventory(change)
    if change == "raw":
        assert json.loads(original["raw"]) == json.loads(merged["raw"])
    if change in {*_KEYS, "raw"}:
        assert original["keys"] == merged["keys"]
        expected = "parity_source_changed"
        pairs = zip(original["raw"], merged["raw"], strict=True)
        assert sum(a != b for a, b in pairs) == 1
    else:
        assert original["keys"] != merged["keys"]
        expected = "parity_inventory_changed"
    reason = _observe(boundary, stage, _sealed(original), _sealed(merged))
    assert (reason, boundary[1]) == (expected, [])


@pytest.mark.parametrize("stage", ["initial", "step_b"])
@pytest.mark.parametrize(
    "change",
    [
        *_FILES,
        "loaded",
        "code",
        "data",
        "named_files",
        "python",
        "uv_lock",
        "branch",
        "schema",
        "siblings",
        "busyness",
        "intake",
    ],
)
def test_fingerprint_before_read(boundary: _Boundary, stage: str, change: str) -> None:
    original, merged = _inventory(), _inventory(change)
    assert original["raw"] == merged["raw"] and original["keys"] == merged["keys"]
    assert original["records"] != merged["records"]
    if change in _FILES:
        expected = "parity_bound_bytes_changed"
        assert merged["files"] == {
            **original["files"],
            change: _change_byte(original["files"][change]),
        }
    else:
        expected = "parity_fingerprint_changed"
        assert original["files"] == merged["files"]
    reason = _observe(boundary, stage, _sealed(original), _sealed(merged))
    assert (reason, boundary[1]) == (expected, [])


@pytest.mark.parametrize("stage", ["initial", "step_b"])
def test_exact_candidate_control(boundary: _Boundary, stage: str) -> None:
    original, merged = _sealed(_inventory()), _sealed(_inventory())
    assert original == merged
    assert _observe(boundary, stage, original, merged) is None
    events = boundary[1]
    assert events[0] == ("parity", stage)
    assert ("open", "snapshot_pins.json") in events[1:]


def test_exact_fixture_reaches_first_read_after_comparison(boundary: _Boundary) -> None:
    """Witness calibration only. The real gate owes its own event above."""
    root, events = boundary
    original, merged = _sealed(_inventory()), _sealed(_inventory())
    assert original == merged
    assert events == []
    events.append(("fixture-match", "exact"))
    assert reviewed_selections(root) == _PIN
    assert events[0] == ("fixture-match", "exact")
    assert ("open", "snapshot_pins.json") in events[1:]
