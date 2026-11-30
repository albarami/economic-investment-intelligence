"""Receipted FSQ stage handoff, using invented Parquet and cache receipts only."""

import json
import re
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from custodian.tests.fixtures.places_fsq.invented import place, write_places
from hypothesis import given, settings
from hypothesis import strategies as st
from shapely.geometry import box

from eii_custodian.publicdata.assembly_refusals import stage_refusals
from eii_custodian.publicdata.fetch.snapshots import publish_snapshot
from eii_custodian.publicdata.places import PlacesError, integrate
from eii_custodian.publicdata.places.read import FileReceipt
from eii_custodian.publicdata.places_fsq.constants import LICENCE_NAME, RELEASE_KEY
from eii_custodian.publicdata.places_fsq.parse import parse_file
from eii_custodian.publicdata.places_fsq.stage_input import selected_rows

_RELEASE = "2025-01-10"


def _publish(directory, body, extension="json"):
    return publish_snapshot(
        directory,
        extension,
        body,
        {
            "source_id": "places_fsq",
            "key": RELEASE_KEY,
            "retrieved_utc": "2026-01-02T00:00:00Z",
        },
    )


@pytest.fixture
def setup_stage(tmp_path, monkeypatch):
    cache, review = tmp_path / "cache", tmp_path / "review"
    cache.mkdir()
    review.mkdir()
    (review / "arabic_tag.txt").write_text("ar\n")
    monkeypatch.setattr(
        integrate,
        "_place_from_registry",
        lambda *_: (tmp_path / "unused", FileReceipt("invented", "a" * 64, "", "")),
    )
    monkeypatch.setattr(integrate, "_buildings_from_registry", lambda *_: ((), ()))
    captured = []
    monkeypatch.setattr(integrate, "run_places_stage", captured.append)
    path = tmp_path / "invented.parquet"
    write_places(
        path,
        [place(fsq_place_id="SYN-point", longitude=1.25, latitude=2.5)],
    )
    expected = parse_file(path)
    stored = _publish(
        cache / RELEASE_KEY / _RELEASE / "files", path.read_bytes(), "parquet"
    )
    manifest = {
        "release": _RELEASE,
        "files": [{"name": "invented.parquet", "sha256": stored.sha256}],
    }
    receipt = _publish(
        cache / RELEASE_KEY / _RELEASE / "manifests", json.dumps(manifest).encode()
    )
    (cache / "snapshot_pins.json").write_text(json.dumps({RELEASE_KEY: receipt.sha256}))
    return SimpleNamespace(
        cache=cache,
        review=review,
        captured=captured,
        expected=expected,
        stored=stored,
        receipt=receipt,
        manifest=manifest,
    )


def _run(state, entries=None):
    lines = []
    integrate.run_places_before_gazetteer(
        state.cache,
        state.review,
        [SimpleNamespace(key=RELEASE_KEY)] if entries is None else entries,
        [box(0, 0, 3, 3)],
        [],
        {},
        lines,
    )
    return lines


def _refused(state, reason):
    raised = None
    try:
        lines = _run(state)
    except Exception as exc:
        raised, lines = type(exc).__name__, []
    assert raised is None
    assert state.captured == []
    assert lines == [f"stage places {reason}"]
    assert str(state.cache) not in "\n".join(lines)
    assert "Traceback" not in "\n".join(lines)


def test_valid_rows(setup_stage):
    state = setup_stage
    _run(state)
    assert len(state.captured) == 1
    config = state.captured[0]
    assert config.fsq_rows == state.expected
    assert config.fsq_release == _RELEASE
    assert config.fsq_licence == LICENCE_NAME


@pytest.mark.parametrize("missing", ["entry", "identity"])
def test_absent(setup_stage, missing):
    state = setup_stage
    if missing == "identity":
        (state.cache / "snapshot_pins.json").unlink()
    _run(state, [] if missing == "entry" else None)
    assert len(state.captured) == 1
    assert state.captured[0].fsq_rows is None


@pytest.mark.parametrize("kind", ["missing", "multiple"])
def test_manifest(setup_stage, kind):
    state = setup_stage
    if kind == "missing":
        (
            state.cache
            / RELEASE_KEY
            / _RELEASE
            / "manifests/index"
            / f"{state.receipt.sha256}.json"
        ).unlink()
    else:
        _publish(state.cache / RELEASE_KEY / "2025-02-10/manifests", state.receipt.body)
    _refused(state, "places_fsq_manifest_missing")


def test_release(setup_stage):
    state = setup_stage
    (state.cache / RELEASE_KEY / _RELEASE).rename(
        state.cache / RELEASE_KEY / "invalid-release"
    )
    _refused(state, "places_fsq_release_invalid")


def test_file_mismatch(setup_stage):
    state = setup_stage
    state.stored.path.write_bytes(b"X" + state.stored.body[1:])
    _refused(state, "places_fsq_file_mismatch")


def test_parse_refused(setup_stage):
    state = setup_stage
    stored = _publish(
        state.cache / RELEASE_KEY / _RELEASE / "files", b"SYN-not-parquet", "parquet"
    )
    state.manifest["files"][0]["sha256"] = stored.sha256
    receipt = _publish(
        state.cache / RELEASE_KEY / _RELEASE / "manifests",
        json.dumps(state.manifest).encode(),
    )
    (state.cache / "snapshot_pins.json").write_text(
        json.dumps({RELEASE_KEY: receipt.sha256})
    )
    _refused(state, "places_fsq_parse_refused")


def _replace_manifest(state, manifest):
    receipt = _publish(
        state.cache / RELEASE_KEY / _RELEASE / "manifests",
        json.dumps(manifest).encode(),
    )
    (state.cache / "snapshot_pins.json").write_text(
        json.dumps({RELEASE_KEY: receipt.sha256})
    )


@pytest.mark.parametrize(
    "value",
    [None, [], {"release": _RELEASE}, {"release": "2025-02-10", "files": []}],
)
def test_manifest_shape(setup_stage, value):
    _replace_manifest(setup_stage, value)
    _refused(setup_stage, "places_fsq_manifest_missing")


@pytest.mark.parametrize(
    "item",
    [
        None,
        {},
        {"name": "", "sha256": "a" * 64},
        {"name": "SYN", "sha256": None},
        {"name": "SYN", "sha256": "bad"},
    ],
)
def test_manifest_file_shape(setup_stage, item):
    _replace_manifest(setup_stage, {"release": _RELEASE, "files": [item]})
    _refused(setup_stage, "places_fsq_manifest_missing")


def test_duplicate_file(setup_stage):
    state = setup_stage
    state.manifest["files"].append(dict(state.manifest["files"][0]))
    _replace_manifest(state, state.manifest)
    _refused(state, "places_fsq_manifest_missing")


def test_file_missing(setup_stage):
    state = setup_stage
    state.stored.path.unlink()
    _refused(state, "places_fsq_file_mismatch")


def test_manifest_tampered(setup_stage):
    state = setup_stage
    state.receipt.path.write_bytes(b"SYN-tampered")
    _refused(state, "places_fsq_manifest_missing")


def test_all_files_in_manifest_order(setup_stage):
    state = setup_stage
    path = state.cache.parent / "SYN-second.parquet"
    write_places(path, [place(fsq_place_id="SYN-second", longitude=2.25, latitude=1.5)])
    second = parse_file(path)
    stored = _publish(
        state.cache / RELEASE_KEY / _RELEASE / "files", path.read_bytes(), "parquet"
    )
    assert stored.sha256 != state.stored.sha256
    state.manifest["files"].append(
        {"name": "SYN-second.parquet", "sha256": stored.sha256}
    )
    _replace_manifest(state, state.manifest)
    _run(state)
    assert state.captured[0].fsq_rows == state.expected + second


def test_explicit_selection_wins(setup_stage):
    state = setup_stage
    (state.cache / "snapshot_pins.json").write_text("{}")
    integrate.run_places_before_gazetteer(
        state.cache,
        state.review,
        [SimpleNamespace(key=RELEASE_KEY)],
        [box(0, 0, 3, 3)],
        [],
        {},
        [],
        selections={RELEASE_KEY: state.receipt.sha256},
    )
    assert state.captured[0].fsq_rows == state.expected


def test_snapshot_identity_is_not_a_body_digest(setup_stage):
    state = setup_stage
    aliased = publish_snapshot(
        state.cache / RELEASE_KEY / _RELEASE / "files",
        "parquet",
        state.stored.body,
        state.stored.sidecar,
        identity="b" * 64,
    )
    assert aliased.sha256 != "b" * 64
    state.manifest["files"][0]["sha256"] = "b" * 64
    _replace_manifest(state, state.manifest)
    _refused(state, "places_fsq_file_mismatch")


@settings(deadline=None)
@given(st.text().filter(lambda value: re.fullmatch(r"[a-f0-9]{64}", value) is None))
def test_invalid_identity_refuses_before_cache_read(identity):
    with patch(
        "eii_custodian.publicdata.places_fsq.stage_input.local",
        side_effect=_forbid_cache_read,
    ):
        with pytest.raises(PlacesError, match=r"^places_fsq_manifest_missing$"):
            selected_rows(Path("SYN-unused-cache"), identity)


def _forbid_cache_read(*_):
    raise AssertionError("cache must not be read")


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        (test_manifest_tampered, "places_fsq_manifest_missing"),
        (test_release, "places_fsq_release_invalid"),
        (test_file_mismatch, "places_fsq_file_mismatch"),
        (test_parse_refused, "places_fsq_parse_refused"),
    ],
)
def test_assembly_refusal(setup_stage, monkeypatch, case, reason):
    state = setup_stage
    # Reuse each direct-path mutation without changing its original assertions.
    monkeypatch.setitem(globals(), "_refused", lambda *_: None)
    case(state)
    with stage_refusals([], "frame"):
        lines = _run(state)
    assert state.captured == []
    assert lines == [f"REFUSED frame {reason}"]


@pytest.mark.parametrize("body", ["{", json.dumps({RELEASE_KEY: "SYN-invalid"})])
@pytest.mark.parametrize("assembly", [False, True])
def test_malformed_selection(setup_stage, body, assembly):
    state = setup_stage
    (state.cache / "snapshot_pins.json").write_text(body)
    if assembly:
        with stage_refusals([], "frame"):
            lines = _run(state)
        assert lines == ["REFUSED frame places_fsq_manifest_missing"]
    else:
        _refused(state, "places_fsq_manifest_missing")
    assert state.captured == []


def test_symlinked_release_directory(setup_stage):
    state = setup_stage
    directory = state.cache / RELEASE_KEY
    real = state.cache / "SYN-real-release"
    directory.rename(real)
    directory.symlink_to(real, target_is_directory=True)
    with pytest.raises(PlacesError, match=r"^places_fsq_manifest_missing$"):
        selected_rows(state.cache, state.receipt.sha256)


def test_symlinked_files_directory(setup_stage):
    state = setup_stage
    directory = state.cache / RELEASE_KEY / _RELEASE / "files"
    real = directory.parent / "SYN-real-files"
    directory.rename(real)
    directory.symlink_to(real, target_is_directory=True)
    with pytest.raises(PlacesError, match=r"^places_fsq_file_mismatch$"):
        selected_rows(state.cache, state.receipt.sha256)
