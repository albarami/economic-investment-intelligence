"""Byte bounds of the sources handed over to the world build.

Every copy, size and bound here is invented and small. The committed file and
the registry may be read.
"""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import stat
import traceback
from dataclasses import MISSING, FrozenInstanceError, fields, replace
from datetime import date
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen import test_start_conditions as starts
from custodian.tests.worldgen.test_sealed_world_entry import request
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.fetch.bounded import file_hash
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.fetch.snapshots import (
    SnapshotError,
    publish_snapshot,
    read_snapshot,
)
from eii_custodian.worldgen import build, handed_copy
from eii_custodian.worldgen import start_conditions as start
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.handed_sources import read_handed_sources
from eii_custodian.worldgen.sealed import SealedWorldError, sha256

ROOT = repository_root(Path(__file__))
COMMITTED = ROOT / "custodian/worldgen/handed_sources.yaml"
REGISTRY = ROOT / "custodian/publicdata/sources.yaml"
HANDED = (
    "fc_register",
    "events_visit_qatar",
    "weather_openmeteo/2024-2025/point",
)
FILLS = {
    "fc_register": "world_input",
    "events_visit_qatar": "pub_dated_event",
    "weather_openmeteo/2024-2025/point": "world_input",
}
DAY = "2031-05-06"
EVIDENCE = "invented confirmation of an invented bound"
BOUND = 4096
PLANTED_FOLDER = "syn-planted-folder"
WORLD_INPUT = "world_input"


def _row(
    *,
    bound: object = BOUND,
    day: object = DAY,
    evidence: object = EVIDENCE,
    fills: object = WORLD_INPUT,
) -> str:
    def cell(value: object) -> str:
        if value is None:
            return "null"
        if value is True:
            return "true"
        if value is False:
            return "false"
        if isinstance(value, int) and not isinstance(value, bool):
            return str(value)
        return json.dumps(value)

    return (
        f"  byte_bound: {cell(bound)}\n"
        f"  confirmed_on: {cell(day)}\n"
        f"  evidence: {cell(evidence)}\n"
        f"  fills: {cell(fills)}\n"
    )


def _document(
    rows: dict[str, str] | None = None,
    *,
    bound: object = BOUND,
) -> bytes:
    if rows is None:
        rows = {key: _row(bound=bound, fills=FILLS[key]) for key in HANDED}
    return "".join(f"{json.dumps(key)}:\n{body}" for key, body in rows.items()).encode()


def _write(path: Path, body: bytes) -> Path:
    path.write_bytes(body)
    return path


def _confirmed(
    folder: Path, *, bound: int = BOUND, bounds: dict[str, int] | None = None
) -> Path:
    rows = {
        key: _row(
            bound=bound if bounds is None else bounds[key],
            fills=FILLS[key],
        )
        for key in HANDED
    }
    return _write(folder / "handed_sources.yaml", _document(rows))


def _world(folder: Path, *, bounds: Path | None = None) -> start.StartInputs:
    copies = tuple(starts._copy(folder / "cache", key) for key in HANDED)
    inputs = starts._world(folder, copies=copies)
    return replace(
        inputs,
        required_sources=frozenset(HANDED),
        handed_sources=bounds if bounds is not None else _confirmed(folder),
    )


def _refusal(body: bytes) -> WorldRefusal:
    with pytest.raises(WorldRefusal) as caught:
        read_handed_sources(body)
    return caught.value


def _shown(error: BaseException) -> str:
    parts = ["".join(traceback.format_exception(error)), str(error), repr(error)]
    parts += [repr(error.args), repr(vars(error))]
    cause = error.__cause__
    context = error.__context__
    for link in (cause, context):
        if link is not None:
            parts += [str(link), repr(link), repr(getattr(link, "args", ()))]
    return "\n".join(parts)


def _tables_of(key: str) -> frozenset[str]:
    names: set[str] = set()
    for entry in load_registry(REGISTRY):
        if entry.key == key or entry.key.startswith(key + "/"):
            names.update(entry.release_tables)
    return frozenset(names)


def test_the_reader_returns_an_immutable_row_for_each_handed_key() -> None:
    held = read_handed_sources(_document())
    assert frozenset(held.rows) == frozenset(HANDED)
    row = held.rows["fc_register"]
    assert row.byte_bound == BOUND
    assert row.confirmed_on == date.fromisoformat(DAY)
    assert row.evidence == EVIDENCE
    assert row.fills == WORLD_INPUT
    with pytest.raises((FrozenInstanceError, TypeError, AttributeError)):
        held.rows["fc_register"] = row  # type: ignore[index]


def test_a_null_bound_is_a_valid_unconfirmed_row() -> None:
    empty = {"bound": None, "day": None, "evidence": None}
    rows = {key: _row(**empty, fills=FILLS[key]) for key in HANDED}
    held = read_handed_sources(_document(rows))
    for key in HANDED:
        row = held.rows[key]
        assert row.byte_bound is None
        assert row.confirmed_on is None
        assert row.evidence is None
        assert row.fills == FILLS[key]


def test_the_committed_bounds_are_the_sizes_the_lead_confirmed() -> None:
    """Two held copies were measured. Nobody holds a copy of the third source."""
    held = read_handed_sources(COMMITTED.read_bytes())
    assert {key: row.byte_bound for key, row in held.rows.items()} == {
        "fc_register": 353996,
        "events_visit_qatar": None,
        "weather_openmeteo/2024-2025/point": 421335,
    }
    for key, row in held.rows.items():
        assert row.fills == FILLS[key]
        confirmed = row.byte_bound is not None
        assert (row.confirmed_on is not None) == confirmed
        assert (row.evidence is not None) == confirmed


def test_the_committed_file_names_each_handed_key_and_no_other() -> None:
    held = read_handed_sources(COMMITTED.read_bytes())
    assert frozenset(held.rows) == build.HANDED_OVER
    assert frozenset(held.rows) == frozenset(HANDED)


def test_each_fills_name_is_one_the_registry_allows() -> None:
    held = read_handed_sources(COMMITTED.read_bytes())
    for key, row in held.rows.items():
        tables = _tables_of(key)
        if row.fills == WORLD_INPUT:
            own = next(
                entry.release_tables
                for entry in load_registry(REGISTRY)
                if entry.key == key
            )
            assert own == ()
        else:
            assert row.fills in tables


def test_the_committed_file_beside_whole_copies_misses_the_unmeasured_one(
    tmp_path: Path,
) -> None:
    inputs = _world(tmp_path, bounds=COMMITTED)
    assert start.missing_conditions(inputs) == ("events_visit_qatar",)
    error = starts._refusal(inputs)
    assert error.args == ("start_source",)


def test_confirmed_bounds_and_whole_copies_let_the_start_pass(tmp_path: Path) -> None:
    inputs = _world(tmp_path)
    assert start.missing_conditions(inputs) == ()
    start.require_start(inputs)


def test_a_body_one_byte_over_its_bound_is_missing(tmp_path: Path) -> None:
    inputs = _world(tmp_path)
    bounds = {copy.key: starts._body(copy).stat().st_size for copy in inputs.sources}
    bounds[HANDED[0]] -= 1
    inputs = replace(inputs, handed_sources=_confirmed(tmp_path, bounds=bounds))
    assert start.missing_conditions(inputs) == (HANDED[0],)
    assert starts._refusal(inputs).args == ("start_source",)


def test_a_body_of_exactly_the_bound_passes(tmp_path: Path) -> None:
    inputs = _world(tmp_path)
    rows = {
        copy.key: _row(
            bound=starts._body(copy).stat().st_size,
            fills=FILLS[copy.key],
        )
        for copy in inputs.sources
    }
    path = _write(tmp_path / "exact.yaml", _document(rows))
    inputs = replace(inputs, handed_sources=path)
    assert start.missing_conditions(inputs) == ()
    start.require_start(inputs)


class _Watch:
    """The files that the copy reader opens, and how many bytes it takes."""

    def __init__(self, monkeypatch: pytest.MonkeyPatch, before=None) -> None:
        self.read: dict[Path, int] = {}
        self.names: dict[int, Path] = {}
        real_open, real_read = os.open, os.read

        def watch_open(path, flags, *, dir_fd=None):
            if before is not None:
                before(Path(path) if dir_fd is None else self.names[dir_fd] / path)
            handle = real_open(path, flags, dir_fd=dir_fd)
            self.names[handle] = Path(os.readlink(f"/proc/self/fd/{handle}"))
            if stat.S_ISREG(os.fstat(handle).st_mode):
                self.read.setdefault(self.names[handle], 0)
            assert flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC) == 0
            return handle

        def watch_read(handle, count):
            chunk = real_read(handle, count)
            self.read[self.names[handle]] += len(chunk)
            return chunk

        monkeypatch.setattr(handed_copy.os, "open", watch_open)
        monkeypatch.setattr(handed_copy.os, "read", watch_read)


def _held(copy: start.SourceCopy, *, key: str | None = None, bound=BOUND) -> bool:
    return handed_copy.held_within(copy.folder, copy.identity, key or copy.key, bound)


def test_no_byte_of_a_body_over_its_bound_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = starts._copy(tmp_path, HANDED[0])
    body = starts._body(copy)
    size = body.stat().st_size
    watch = _Watch(monkeypatch)
    assert not _held(copy, bound=size - 1)
    assert watch.read[body] == 0
    assert _held(copy, bound=size)
    assert watch.read[body] == size


@pytest.mark.parametrize("way", ["up", "suffix", "link", "receipt"])
def test_no_name_leads_the_reader_to_a_body_as_an_index(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, way: str
) -> None:
    copy = starts._copy(tmp_path, HANDED[0])
    body, index = starts._body(copy), starts._index(copy)
    if way == "up":
        copy = replace(copy, identity=f"../{starts.DAY}/{copy.identity}")
        assert (copy.folder / "index" / f"{copy.identity}.json").read_bytes()
    elif way == "suffix":
        copy = replace(copy, identity=copy.identity + "\n")
    elif way == "link":
        index.unlink()
        index.symlink_to(body)
    else:
        row = json.loads(index.read_bytes())
        row |= {"extension": "meta.json", "path": row["receipt"]}
        index.write_text(json.dumps(row))
        body = starts._receipt(copy)
    watch = _Watch(monkeypatch)
    assert not _held(copy)
    assert body.resolve() not in watch.read


def test_a_linked_receipt_and_a_linked_folder_are_missing(tmp_path: Path) -> None:
    copy = starts._copy(tmp_path / "one", HANDED[0])
    receipt = starts._receipt(copy)
    kept = receipt.rename(receipt.with_name("kept"))
    receipt.symlink_to(kept)
    assert not _held(copy)
    other = starts._copy(tmp_path / "two", HANDED[0])
    away = (other.folder / "index").rename(tmp_path / "away")
    (other.folder / "index").symlink_to(away)
    assert starts._index(other).is_file()
    assert not _held(other)


def test_the_day_of_the_body_linked_as_the_index_opens_no_body(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The body bears the name of the index row, so the link alone leads to it."""
    copy = _published(tmp_path, b'{"key": "invented"}')
    body, index = starts._body(copy), starts._index(copy)
    index.parent.rename(tmp_path / "away")
    index.parent.symlink_to(body.parent)
    assert index.samefile(body)
    watch = _Watch(monkeypatch)
    assert not _held(copy)
    assert watch.read == {}


@pytest.mark.parametrize("paper", [starts._index, starts._receipt])
def test_a_body_under_the_name_of_a_paper_is_not_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, paper
) -> None:
    copy = starts._copy(tmp_path, HANDED[0])
    second = paper(copy)
    second.unlink()
    os.link(starts._body(copy), second)
    watch = _Watch(monkeypatch)
    assert not _held(copy)
    assert watch.read[second.resolve()] == 0


def test_a_body_with_a_second_name_is_still_the_body(tmp_path: Path) -> None:
    copy = starts._copy(tmp_path, HANDED[0])
    os.link(starts._body(copy), tmp_path / "second")
    assert _held(copy)


@pytest.mark.parametrize("moment", ["folder", "body", "copy"])
def test_a_folder_exchanged_while_the_copy_is_read_leads_nowhere_else(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, moment: str
) -> None:
    """Before its opening the folder is a link and refuses; later it is held."""
    copy = starts._copy(tmp_path / "kept", HANDED[0])
    body = starts._body(copy).resolve()
    other = tmp_path / "other"
    other.mkdir()
    (other / body.name).write_bytes(b"x" * (BOUND + 1))
    seen: list[Path] = []

    def exchange(path: Path) -> None:
        seen.append(path)
        opened = seen.count(body.parent)
        if (moment, path, opened) in (
            ("folder", body.parent, 2),
            ("body", body, 2),
        ):
            body.parent.rename(tmp_path / "away")
            body.parent.symlink_to(other)
        elif moment == "copy" and len(seen) == 2:
            copy.folder.rename(tmp_path / "away")
            copy.folder.symlink_to(other)

    watch = _Watch(monkeypatch, exchange)
    assert _held(copy) is (moment != "folder")
    assert (tmp_path / "away").is_dir()
    assert not any(path.is_relative_to(other.resolve()) for path in watch.read)


def test_another_file_put_in_the_place_of_the_body_is_measured_itself(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = starts._copy(tmp_path, HANDED[0])
    body = starts._body(copy).resolve()
    other = tmp_path / "other"
    other.write_bytes(b"x" * (BOUND + 1))

    def exchange(path: Path) -> None:
        if path == body:
            os.replace(other, body)

    watch = _Watch(monkeypatch, exchange)
    assert not _held(copy)
    assert not other.exists()
    assert watch.read[body] == 0


@pytest.mark.parametrize("paper", [starts._index, starts._receipt])
@pytest.mark.parametrize("change", ["grows", "ends early"])
def test_a_paper_that_changes_while_it_is_read_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, paper, change: str
) -> None:
    copy = starts._copy(tmp_path, HANDED[0])
    path = paper(copy)
    whole = path.read_bytes()
    real = os.read
    changed: list[int] = []

    def read(handle, count):
        ours = os.fstat(handle).st_ino == path.stat().st_ino
        if ours and change == "ends early" and not changed:
            changed.append(1)
            # Blanks at the end of a paper change its bytes and not its object.
            path.write_bytes(whole[:-1])
        chunk = real(handle, count)
        if ours and change == "grows" and not changed:
            changed.append(1)
            with path.open("ab") as more:
                more.write(b" ")
        return chunk

    if change == "ends early":
        path.write_bytes(whole + b" ")
        whole = path.read_bytes()
        if paper is starts._receipt:
            index = starts._index(copy)
            row = json.loads(index.read_bytes())
            row["receipt_sha256"] = sha256(whole[:-1])
            index.write_text(json.dumps(row))
    monkeypatch.setattr(handed_copy.os, "read", read)
    assert not _held(copy)
    assert changed == [1]


def _published(folder: Path, body: bytes) -> start.SourceCopy:
    key = HANDED[0]
    side = {"source_id": key, "key": key, "retrieved_utc": starts.STAMP}
    kept = publish_snapshot(folder, "json", body, {**side, "source_modified": ""})
    return start.SourceCopy(key=key, folder=folder, identity=kept.sha256)


def test_a_pipe_in_the_place_of_an_empty_body_is_missing(tmp_path: Path) -> None:
    copy = _published(tmp_path, b"")
    assert _held(copy)
    body = starts._body(copy)
    body.unlink()
    os.mkfifo(body)
    assert not _held(copy)


@pytest.mark.parametrize("change", ["extension", "bytes"])
def test_a_name_or_a_size_in_another_form_is_missing(
    tmp_path: Path, change: str
) -> None:
    """An ending in capitals, and a size that is equal and no whole number."""
    copy = starts._copy(tmp_path, HANDED[0])
    index, receipt = starts._index(copy), starts._receipt(copy)
    row, side = json.loads(index.read_bytes()), json.loads(receipt.read_bytes())
    if change == "extension":
        body = starts._body(copy)
        body.rename(body.with_suffix(".JSON"))
        row |= {"extension": "JSON", "path": row["path"].replace(".json", ".JSON")}
    else:
        row["bytes"] = side["bytes"] = float(row["bytes"])
        receipt.write_text(json.dumps(side))
        row["receipt_sha256"] = file_hash(receipt)
    index.write_text(json.dumps(row))
    assert not _held(copy)
    with pytest.raises(SnapshotError):
        read_snapshot(copy.folder, copy.identity)


def test_a_copy_kept_under_another_form_of_name_is_missing(tmp_path: Path) -> None:
    """All its papers agree; only the name is no hash, and the cache refuses it."""
    copy = starts._copy(tmp_path, HANDED[0])
    index, receipt = starts._index(copy), starts._receipt(copy)
    row = json.loads(index.read_bytes())
    row |= {"identity": "short", "receipt": f"{receipt.parent.name}/short.meta.json"}
    receipt.rename(receipt.with_name("short.meta.json"))
    index.with_name("short.json").write_text(json.dumps(row))
    assert not _held(replace(copy, identity="short"))
    with pytest.raises(SnapshotError):
        read_snapshot(copy.folder, "short")


def test_a_body_exchanged_before_the_opening_is_measured_itself(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = starts._copy(tmp_path, HANDED[0])
    body = starts._body(copy)

    def exchange(path: Path) -> None:
        if path == body:
            body.write_bytes(b"x" * (BOUND + 1))

    watch = _Watch(monkeypatch, exchange)
    assert not _held(copy)
    assert watch.read[body] == 0


def test_a_body_that_grows_while_it_is_read_is_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = starts._copy(tmp_path, HANDED[0])
    body = starts._body(copy)
    size = body.stat().st_size
    real = os.read
    taken: list[int] = []

    def grow(handle, count):
        chunk = real(handle, count)
        if os.fstat(handle).st_ino == body.stat().st_ino:
            taken.append(len(chunk))
            with body.open("ab") as more:
                more.write(b"x" * BOUND)
        return chunk

    monkeypatch.setattr(handed_copy.os, "read", grow)
    assert not _held(copy)
    assert sum(taken) == size


def test_the_copy_of_another_source_is_refused_before_its_body_opens(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = starts._copy(tmp_path, HANDED[0])
    watch = _Watch(monkeypatch)
    assert not _held(copy, key=HANDED[1])
    assert set(watch.read) == {starts._index(copy)}


FIELDS_OF_A_ROW = (
    "source_id",
    "key",
    "retrieved_utc",
    "source_modified",
    "sha256",
    "bytes",
    "extension",
    "path",
    "identity",
    "receipt",
    "receipt_sha256",
    "body_date",
)
VALUES = (None, True, 0, "", "invented", "0" * 64, "2031-01-02", "../x", [], "absent")


@pytest.mark.parametrize("field", FIELDS_OF_A_ROW)
@pytest.mark.parametrize("part", ["index", "receipt", "both"])
def test_the_reader_agrees_with_the_reader_of_the_cache(
    tmp_path: Path, field: str, part: str
) -> None:
    """Each changed index row and receipt is judged as read_snapshot judges it."""
    copy = starts._copy(tmp_path, HANDED[0])
    index, receipt = starts._index(copy), starts._receipt(copy)
    row, side = json.loads(index.read_bytes()), json.loads(receipt.read_bytes())
    assert _held(copy)
    for value in VALUES:
        rows = [dict(row), dict(side)]
        for changed, name in zip(rows, ("index", "receipt"), strict=True):
            if part in (name, "both"):
                changed[field] = value
                if value == "absent":
                    del changed[field]
        receipt.write_text(json.dumps(rows[1]))
        if not (field == "receipt_sha256" and part != "receipt"):
            rows[0]["receipt_sha256"] = file_hash(receipt)
        index.write_text(json.dumps(rows[0]))
        try:
            found = read_snapshot(copy.folder, copy.identity).sidecar["key"]
        except (SnapshotError, KeyError):
            found = None
        assert _held(copy) is (found == copy.key), (field, part, value)


def test_the_reader_of_a_copy_only_reads() -> None:
    source = Path(handed_copy.__file__).read_text(encoding="utf-8")
    _imports, names = starts._imports_and_names(source)
    assert names & starts.WRITERS == {"open"}
    assert {name for name in names if name.startswith("O_")} == {
        "O_RDONLY",
        "O_DIRECTORY",
        "O_NOFOLLOW",
        "O_NONBLOCK",
        "O_CLOEXEC",
    }


def test_a_body_that_is_no_regular_file_is_missing(tmp_path: Path) -> None:
    inputs = _world(tmp_path)
    body = starts._body(inputs.sources[0])
    body.unlink()
    body.mkdir()
    assert start.missing_conditions(inputs) == (HANDED[0],)


def test_a_body_that_is_a_link_is_missing(tmp_path: Path) -> None:
    inputs = _world(tmp_path)
    body = starts._body(inputs.sources[0])
    kept = body.with_name("kept-body")
    body.rename(kept)
    body.symlink_to(kept)
    assert body.read_bytes() == kept.read_bytes()
    assert start.missing_conditions(inputs) == (HANDED[0],)


def test_a_required_source_beyond_the_three_is_missing(tmp_path: Path) -> None:
    inputs = _world(tmp_path)
    extra = starts._copy(tmp_path / "extra", "invented-source")
    inputs = replace(
        inputs,
        sources=(*inputs.sources, extra),
        required_sources=inputs.required_sources | {extra.key},
    )
    assert extra.key in start.missing_conditions(inputs)
    assert starts._refusal(inputs).args == ("start_source",)


def test_a_broken_file_makes_every_handed_source_missing(tmp_path: Path) -> None:
    broken = _write(tmp_path / "broken.yaml", b"[: not yaml")
    inputs = _world(tmp_path, bounds=broken)
    assert start.missing_conditions(inputs) == HANDED
    assert starts._refusal(inputs).args == ("start_source",)


def test_true_is_not_a_bound() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(bound=True, fills=WORLD_INPUT)
    error = _refusal(_document(rows))
    assert error.args == ("handed_sources",)


def test_a_bound_without_evidence_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(evidence=None, fills=WORLD_INPUT)
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_bound_without_a_day_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(day=None, fills=WORLD_INPUT)
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_day_without_a_bound_is_refused() -> None:
    rows = {
        key: _row(bound=None, day=None, evidence=None, fills=FILLS[key])
        for key in HANDED
    }
    rows["fc_register"] = _row(bound=None, day=DAY, evidence=None, fills=WORLD_INPUT)
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_evidence_without_a_bound_is_refused() -> None:
    rows = {
        key: _row(bound=None, day=None, evidence=None, fills=FILLS[key])
        for key in HANDED
    }
    rows["fc_register"] = _row(
        bound=None, day=None, evidence=EVIDENCE, fills=WORLD_INPUT
    )
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_an_extra_field_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(fills=WORLD_INPUT) + "  extra: invented\n"
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_missing_field_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = (
        '  byte_bound: 4096\n  confirmed_on: "2031-05-06"\n  fills: world_input\n'
    )
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_doubled_key_is_refused() -> None:
    body = _document() + b'"fc_register":\n' + _row(fills=WORLD_INPUT).encode()
    assert _refusal(body).args == ("handed_sources",)


def test_a_doubled_field_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(fills=WORLD_INPUT) + "  fills: world_input\n"
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_missing_row_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED if key != "fc_register"}
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_an_extra_key_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["invented-source"] = _row()
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_text_is_not_the_bytes_of_the_file() -> None:
    with pytest.raises(WorldRefusal) as caught:
        read_handed_sources(_document().decode())  # type: ignore[arg-type]
    assert caught.value.args == ("handed_sources",)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_a_document_that_is_no_mapping_is_refused() -> None:
    assert _refusal(b"- invented\n").args == ("handed_sources",)


def test_unreadable_yaml_is_refused() -> None:
    assert _refusal(b"[: not yaml").args == ("handed_sources",)


def test_a_day_that_is_no_scalar_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = (
        "  byte_bound: 4096\n"
        '  confirmed_on: ["2031-05-06"]\n'
        '  evidence: "invented confirmation of an invented bound"\n'
        "  fills: world_input\n"
    )
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_handed_sources_value_that_is_no_path_is_refused(tmp_path: Path) -> None:
    inputs = request(tmp_path)
    other = replace(
        inputs,
        start=replace(inputs.start, handed_sources=str(inputs.start.handed_sources)),
    )
    with pytest.raises(WorldRefusal, match=r"^WORLD_INPUT$"):
        build.prepare_world(other)


def test_a_bound_that_is_not_above_zero_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(bound=0, fills=WORLD_INPUT)
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_negative_bound_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(bound=-1, fills=WORLD_INPUT)
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_day_that_is_no_date_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(day="2031-13-40", fills=WORLD_INPUT)
    assert _refusal(_document(rows)).args == ("handed_sources",)


@pytest.mark.parametrize(
    "day", ["2031-05-06T07:08:09", "2031-W19-2", "2031" + "0506", " 2031-05-06"]
)
def test_a_day_in_another_form_is_refused(day: str) -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(day=day)
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_day_without_quotes_is_the_same_day() -> None:
    body = _document().replace(json.dumps(DAY).encode(), DAY.encode())
    assert DAY.encode() in body
    assert json.dumps(DAY).encode() not in body
    assert read_handed_sources(body) == read_handed_sources(_document())


def test_blank_evidence_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(evidence="   ", fills=WORLD_INPUT)
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_blank_fills_is_refused() -> None:
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(fills="  ")
    assert _refusal(_document(rows)).args == ("handed_sources",)


def test_a_reader_refusal_holds_no_row_path_or_size() -> None:
    planted = "syn-secret-row-text"
    rows = {key: _row(fills=FILLS[key]) for key in HANDED}
    rows["fc_register"] = _row(evidence=planted, bound=True, fills=WORLD_INPUT)
    error = _refusal(_document(rows))
    shown = _shown(error)
    assert planted not in shown
    assert "4096" not in shown
    assert error.__cause__ is None
    assert error.__context__ is None


@pytest.mark.parametrize(
    ("whole", "broken"),
    [(str(BOUND), "0x1f"), (str(BOUND), "1:30"), (json.dumps(DAY), '"2031-99-99"')],
)
def test_a_refused_value_leaves_no_earlier_error(whole: str, broken: str) -> None:
    body = _document().replace(whole.encode(), broken.encode(), 1)
    error = _refusal(body)
    assert error.args == ("handed_sources",)
    assert error.__context__ is None
    assert error.__cause__ is None


def test_a_start_refusal_holds_no_size_or_path(tmp_path: Path) -> None:
    folder = tmp_path / PLANTED_FOLDER
    inputs = _world(folder, bounds=COMMITTED)
    error = starts._refusal(inputs)
    shown = starts._shown(error)
    body = starts._body(inputs.sources[0])
    for planted in (
        PLANTED_FOLDER,
        str(tmp_path),
        str(COMMITTED),
        str(body),
        str(body.stat().st_size),
    ):
        assert planted not in shown
    assert error.__cause__ is None
    assert error.__context__ is None


def test_two_bounds_change_the_identity_of_the_start_files(tmp_path: Path) -> None:
    first = request(tmp_path / "one")
    second = request(tmp_path / "two")
    changed = tmp_path / "two" / "handed_sources.yaml"
    changed.write_bytes(
        second.start.handed_sources.read_bytes().replace(b"4096", b"4097")
    )
    second = replace(second, start=replace(second.start, handed_sources=changed))
    names = dict(build._start_files(first))
    other = dict(build._start_files(second))
    assert "start/handed_sources" in names
    assert names["start/handed_sources"] != other["start/handed_sources"]
    assert build.prepare_world(first).identity != build.prepare_world(second).identity


@pytest.mark.parametrize("exchanged", ["body", "folder", "copy", "bytes"])
def test_a_copy_exchanged_after_the_start_check_is_checked_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, exchanged: str
) -> None:
    """The start check closes the copy; the record of the files opens it anew."""
    inputs = request(tmp_path / "kept")
    copy = inputs.start.sources[0]
    _index, receipt, body = inputs.source_files[0]
    whole = build.prepare_world(inputs).identity
    checked = build.require_start

    def exchange(handed: start.StartInputs) -> None:
        checked(handed)
        if exchanged == "bytes":
            body.write_bytes(bytes(reversed(body.read_bytes())))
        elif exchanged == "body":
            body.unlink()
            body.write_bytes(b"x" * (BOUND + 1))
        else:
            moved = copy.folder if exchanged == "copy" else body.parent
            other = tmp_path / "other"
            shutil.copytree(moved, other)
            (other / body.relative_to(moved)).write_bytes(b"x" * (BOUND + 1))
            moved.rename(tmp_path / "away")
            moved.symlink_to(other)
            assert receipt.is_file()

    monkeypatch.setattr(build, "require_start", exchange)
    with pytest.raises(SealedWorldError, match=r"^RECORD_BINDING$"):
        build.prepare_world(inputs)
    assert whole


def test_the_record_of_a_copy_opens_none_of_its_names_a_second_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A body exchanged behind the open file leaves the hash of the open file."""
    inputs = request(tmp_path / "kept")
    body = inputs.source_files[0][2]
    before = dict(build._start_files(inputs))
    hashed: list[Path] = []
    by_name = build.file_hash

    def watched(path: Path) -> str:
        hashed.append(path)
        return by_name(path)

    monkeypatch.setattr(build, "file_hash", watched)
    real_read = os.read
    done: list[Path] = []

    def exchange(handle: int, count: int) -> bytes:
        if not done and Path(os.readlink(f"/proc/self/fd/{handle}")) == body.resolve():
            done.append(body)
            body.unlink()
            body.write_bytes(b"x" * (BOUND + 1))
        return real_read(handle, count)

    monkeypatch.setattr(handed_copy.os, "read", exchange)
    after = dict(build._start_files(inputs))
    assert done == [body]
    assert after == before
    folders = [copy.folder for copy in inputs.start.sources]
    assert hashed
    assert not any(path.is_relative_to(f) for path in hashed for f in folders)


def test_the_confirmed_sizes_and_their_hash_come_from_one_reading(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A file of sizes that changes behind the reading leaves the hash of the read."""
    inputs = request(tmp_path)
    confirmed = inputs.start.handed_sources
    real = Path.read_bytes
    first = real(confirmed)

    def exchange(path: Path) -> bytes:
        body = real(path)
        if path == confirmed:
            confirmed.write_bytes(first.replace(b"4096", b"4097"))
        return body

    monkeypatch.setattr(Path, "read_bytes", exchange)
    files = dict(build._start_files(inputs))
    assert real(confirmed) != first
    assert files["start/handed_sources"] == hashlib.sha256(first).hexdigest()


def test_a_body_of_the_same_size_with_other_bytes_is_no_whole_copy(
    tmp_path: Path,
) -> None:
    copy = starts._copy(tmp_path, HANDED[0])
    body = starts._body(copy)
    held = handed_copy.held_copy(copy.folder, copy.identity, copy.key, BOUND)
    assert held is not None
    assert held.body_sha256 == hashlib.sha256(body.read_bytes()).hexdigest()
    assert copy.folder / held.body == body
    body.write_bytes(b"x" * body.stat().st_size)
    assert not _held(copy)


@pytest.mark.parametrize("paper", ("index", "receipt"))
def test_a_name_that_stands_twice_in_a_paper_of_the_copy_refuses(
    tmp_path: Path, paper: str
) -> None:
    """The last of two values is the true one, so only the repeat can refuse it."""
    copy = starts._copy(tmp_path, HANDED[0])
    held = handed_copy.held_copy(copy.folder, copy.identity, copy.key, BOUND)
    assert held is not None
    path = copy.folder / (
        held.receipt if paper == "receipt" else f"index/{copy.identity}.json"
    )
    whole = path.read_bytes()
    row = json.loads(whole)
    twice = b'{"key": "another key", ' + whole.lstrip()[1:]
    assert json.loads(twice) == row
    path.write_bytes(twice)
    assert handed_copy.held_copy(copy.folder, copy.identity, copy.key, BOUND) is None
    path.write_bytes(whole)
    assert handed_copy.held_copy(copy.folder, copy.identity, copy.key, BOUND) == held


def test_handed_sources_is_a_required_field_without_a_default(tmp_path: Path) -> None:
    declared = {field.name: field for field in fields(start.StartInputs)}
    assert "handed_sources" in declared
    assert declared["handed_sources"].default is MISSING
    assert declared["handed_sources"].default_factory is MISSING
    inputs = _world(tmp_path)
    arguments = {name: getattr(inputs, name) for name in declared}
    del arguments["handed_sources"]
    with pytest.raises(TypeError, match="handed_sources"):
        start.StartInputs(**arguments)


def test_no_field_says_that_the_guard_is_off() -> None:
    names = {field.name for field in fields(start.StartInputs)}
    assert "handed_sources" in names
    assert not any("off" in name or "skip" in name or "guard" in name for name in names)


@settings(deadline=None)
@given(blob=st.binary(max_size=200))
def test_random_bytes_never_raise_outside_the_closed_refusal(blob: bytes) -> None:
    try:
        read_handed_sources(blob)
    except WorldRefusal as error:
        assert error.args == ("handed_sources",)
        assert error.__cause__ is None
        assert error.__context__ is None
