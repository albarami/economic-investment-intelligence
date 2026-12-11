"""Behaviour tests for registry, partitions, build date, links and offline."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from conftest import (
    Slot,
    check,
    load_module,
    reason,
    shell,
)
from test_places_contract import _ready
from test_scoped_proof import _fake_uv, _stub

_STARTED = "2001-02-03T04:05:06Z"


def test_binding_fixture_has_one_production_root(slot: Slot) -> None:
    """The closure/configuration loaded by the helper belongs to its repository."""
    mod = load_module(slot.mini / "proof/closure.py", "isolated_closure")
    assert mod.package_root() == slot.mini
    assert mod.registry_path().is_relative_to(slot.root)


def test_closure_member_cannot_escape_with_dotdot(slot: Slot) -> None:
    """A lexically prefixed origin must still belong to the reviewed tree."""
    mod = load_module(slot.mini / "proof/closure.py", "member_escape")
    outside = slot.root / "outside.py"
    outside.write_text("# invented\n", encoding="utf-8")
    with pytest.raises(mod.BindingError) as caught:
        mod._member(slot.mini, slot.mini / ".." / outside.name)
    assert caught.value.reason == "production_drift"


def test_closure_keeps_toolchain_outside_tree_members(slot: Slot, monkeypatch) -> None:
    """Use the production facility's toolchain exclusion on an invented module."""
    dependency = slot.mini / ".venv" / "invented_dependency.py"
    dependency.parent.mkdir()
    dependency.write_text("# invented dependency\n")
    stage = slot.mini / "custodian/src/eii_custodian/publicdata/places/stage.py"
    stage.write_text(stage.read_text() + "\nimport invented_dependency\n")
    monkeypatch.syspath_prepend(str(dependency.parent))
    mod = load_module(slot.mini / "proof/closure.py", "toolchain_closure")
    assert dependency not in mod.production_paths()


@pytest.mark.parametrize("when", ["before", "after"])
def test_parent_initializer_drift_is_refused(slot: Slot, when: str) -> None:
    """A parent initializer is executed production, before or after the stage."""
    target = slot.mini / "custodian/src/eii_custodian/__init__.py"
    body = "print('PASS')\n"
    if when == "after":
        body = (
            "from pathlib import Path\n"
            f"p = Path({str(target)!r})\n"
            "p.write_bytes(p.read_bytes() + b'\\n')\n" + body
        )
    digest = _stub(slot.module, body)
    if when == "before":
        target.write_bytes(target.read_bytes() + b"\n")
    result = shell(slot, digest, slot.root / "out")
    assert result.returncode == (2 if when == "before" else 3)
    assert reason(result) == "production_drift"


def test_parent_initializer_drift_during_readers(
    slot: Slot, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """The initializer stays bound between the prerequisite readers and stage."""
    from test_stage_date import _stage

    target = slot.mini / "custodian/src/eii_custodian/__init__.py"
    capture: dict[str, object] = {}
    original = load_module

    def loading(path, name):
        mod = original(path, name)
        book = mod._sibling("closure")
        changed = book.changed

        def after(taken, cache):
            target.write_bytes(target.read_bytes() + b"\n")
            return changed(taken, cache)

        monkeypatch.setattr(book, "changed", after)
        return mod

    monkeypatch.setattr("test_stage_date.load_module", loading)
    _mod, code = _stage(slot, monkeypatch, capture)
    assert code == 1
    assert capsys.readouterr().out.strip() == "production_drift"
    assert capture == {}


def test_wrong_production_repository_is_refused(slot: Slot) -> None:
    """A second valid checkout cannot supply the first checkout's code."""
    from conftest import _commit

    other = slot.root / "other"
    shutil.copytree(slot.mini, other, ignore=shutil.ignore_patterns(".git"))
    _commit(other)
    digest = _stub(slot.module, "print('PASS')\n")
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        (str(other / "custodian/src"), str(other / "core/src"))
    )
    result = subprocess.run(
        [
            "bash",
            str(slot.shell),
            str(slot.copy),
            str(slot.reference),
            digest,
            str(slot.root / "out"),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert reason(result) == "production_drift"
    assert not (slot.root / "out").exists()


@pytest.mark.parametrize(
    "fault", ["missing", "unreadable", "symlink", "unresolved", "unresolved_static"]
)
def test_closure_members_fail_closed(slot: Slot, fault: str) -> None:
    """A closure member cannot disappear, become unreadable or hide a link."""
    target = slot.mini / "custodian/src/eii_custodian/publicdata/places/display.py"
    if fault == "missing":
        target.unlink()
    elif fault == "unreadable":
        target.chmod(0)
    elif fault == "symlink":
        saved = slot.root / "display-saved.py"
        target.rename(saved)
        target.symlink_to(saved)
    elif fault == "unresolved":
        target.write_text(
            target.read_text()
            + "\nimport eii_custodian.publicdata.missing_dependency\n"
        )
    else:
        target.write_text(
            target.read_text()
            + "\nif False:\n    import eii_custodian.publicdata.missing_dependency\n"
        )
        from conftest import _commit

        _commit(slot.mini)
    digest = _stub(slot.module, "print('PASS')\n")
    try:
        result = shell(slot, digest, slot.root / "out")
    finally:
        if fault == "unreadable":
            target.chmod(0o644)
    assert result.returncode == 2
    assert reason(result) == "production_drift"
    assert "Traceback" not in result.stderr
    assert not (slot.root / "out").exists()


def _run_record(path: Path, started: str = _STARTED) -> None:
    path.write_text(
        json.dumps({"started_utc": started}, sort_keys=True) + "\n",
        encoding="utf-8",
    )


def _restore(path: Path, original: bytes) -> None:
    path.write_bytes(original)


def _point(key: str, lon: str = "51.000000") -> dict[str, str]:
    return {
        "caveat_key": "open_listings_incomplete",
        "lat": "25.000000",
        "lon": lon,
        "record_key": key,
        "source_id": "bldg_ovt",
    }


def _write_points(path: Path, rows: list[dict[str, str]]) -> None:
    path.write_text(json.dumps(rows, sort_keys=True) + "\n", encoding="utf-8")


def _place(release: str) -> str:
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
        "source_release": release,
    }
    return json.dumps(row, sort_keys=True) + "\n"


def test_registry_change_is_refused_before_stage(slot: Slot) -> None:
    """One changed registry byte refuses before the stage process runs."""
    original = (slot.mini / "custodian/publicdata/sources.yaml").read_bytes()
    digest = _stub(slot.module, "print('PASS')\n")
    env = _fake_uv(slot.root / "bin")
    try:
        (slot.mini / "custodian/publicdata/sources.yaml").write_bytes(original + b"\n")
        result = shell(slot, digest, slot.root / "out", env=env)
        assert result.returncode == 2
        assert reason(result) == "registry_drift"
        assert not (slot.root / "out").exists()
    finally:
        _restore((slot.mini / "custodian/publicdata/sources.yaml"), original)


def test_production_byte_change_is_refused_before_stage(slot: Slot) -> None:
    """One changed production module refuses before the stage process runs."""
    original = (
        slot.mini / "custodian/src/eii_custodian/publicdata/places/stage.py"
    ).read_bytes()
    digest = _stub(slot.module, "print('PASS')\n")
    try:
        (
            slot.mini / "custodian/src/eii_custodian/publicdata/places/stage.py"
        ).write_bytes(original + b"\n")
        result = shell(slot, digest, slot.root / "out")
        assert result.returncode == 2
        assert reason(result) == "production_drift"
        assert not (slot.root / "out").exists()
    finally:
        _restore(
            (slot.mini / "custodian/src/eii_custodian/publicdata/places/stage.py"),
            original,
        )


def test_run_record_change_is_refused_before_stage(slot: Slot) -> None:
    """One changed run record refuses before the stage process runs."""
    _run_record(slot.copy / "build-run.json")
    _run_record(slot.reference / "build-run.json")
    _run_record(slot.copy / "build-run.json", "2001-02-03T04:05:07Z")
    digest = _stub(slot.module, "print('PASS')\n")
    result = shell(slot, digest, slot.root / "out")
    assert result.returncode == 2
    assert reason(result) == "run_record_drift"
    assert not (slot.root / "out").exists()


def test_registry_change_during_stage_is_refused(
    slot: Slot, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A registry edit between the readers and the stage is registry_drift."""
    original = (slot.mini / "custodian/publicdata/sources.yaml").read_bytes()
    mod = load_module(slot.module, "stage_during_registry")
    calls: list[str] = []

    def fake_frame(*_args: object, **_kwargs: object) -> object:
        (slot.mini / "custodian/publicdata/sources.yaml").write_bytes(original + b"\n")
        calls.append("frame_grid")
        zone = type("Zone", (), {"key": "z", "geometry": object()})()
        city = type("City", (), {"geometry": object()})()
        return type(
            "Grid",
            (),
            {"municipalities": [city], "zones": [zone], "districts": (), "grid": ()},
        )()

    def fake_stage(_config: object) -> object:
        calls.append("run_places_stage")
        return None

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
    _run_record(slot.copy / "build-run.json")
    try:
        code = mod.main(["places_stage_call.py", str(slot.copy)])
    finally:
        mod.remove_network_guard()
        _restore((slot.mini / "custodian/publicdata/sources.yaml"), original)
    assert code == 1
    assert capsys.readouterr().out.strip() == "registry_drift"
    assert calls == ["frame_grid"]


def test_production_change_during_stage_is_refused(
    slot: Slot, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A production-module edit before the stage call is production_drift."""
    original = (
        slot.mini / "custodian/src/eii_custodian/publicdata/places/stage.py"
    ).read_bytes()
    mod = load_module(slot.module, "stage_during_bytes")
    calls: list[str] = []

    def fake_frame(*_args: object, **_kwargs: object) -> object:
        (
            slot.mini / "custodian/src/eii_custodian/publicdata/places/stage.py"
        ).write_bytes(original + b"\n")
        calls.append("frame_grid")
        zone = type("Zone", (), {"key": "z", "geometry": object()})()
        city = type("City", (), {"geometry": object()})()
        return type(
            "Grid",
            (),
            {"municipalities": [city], "zones": [zone], "districts": (), "grid": ()},
        )()

    monkeypatch.setattr(mod, "frame_grid", fake_frame)
    monkeypatch.setattr(mod, "run_places_stage", lambda _config: calls.append("stage"))
    monkeypatch.setattr(mod, "_boundary", lambda items: items[0])
    monkeypatch.setattr(mod, "_tag", lambda _review: "ar")
    monkeypatch.setattr(
        mod, "_place_from_registry", lambda cache, _registry: (cache / "p", object())
    )
    monkeypatch.setattr(mod, "_buildings_from_registry", lambda _c, _r: ((), ()))
    monkeypatch.setattr(mod, "reviewed_selections", lambda _cache: {})
    monkeypatch.setattr(mod, "load_registry", lambda: ())
    monkeypatch.setattr(mod, "repository_root", lambda: slot.mini)
    _run_record(slot.copy / "build-run.json")
    try:
        code = mod.main(["places_stage_call.py", str(slot.copy)])
    finally:
        mod.remove_network_guard()
        _restore(
            (slot.mini / "custodian/src/eii_custodian/publicdata/places/stage.py"),
            original,
        )
    assert code == 1
    assert capsys.readouterr().out.strip() == "production_drift"
    assert calls == ["frame_grid"]


def test_run_record_change_during_stage_is_refused(
    slot: Slot, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A run-record edit before the stage call is run_record_drift."""
    mod = load_module(slot.module, "stage_during_record")
    calls: list[str] = []
    _run_record(slot.copy / "build-run.json")

    def fake_frame(*_args: object, **_kwargs: object) -> object:
        _run_record(slot.copy / "build-run.json", "2001-02-03T04:05:07Z")
        calls.append("frame_grid")
        zone = type("Zone", (), {"key": "z", "geometry": object()})()
        city = type("City", (), {"geometry": object()})()
        return type(
            "Grid",
            (),
            {"municipalities": [city], "zones": [zone], "districts": (), "grid": ()},
        )()

    monkeypatch.setattr(mod, "frame_grid", fake_frame)
    monkeypatch.setattr(mod, "run_places_stage", lambda _config: calls.append("stage"))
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
        mod.remove_network_guard()
    assert code == 1
    assert capsys.readouterr().out.strip() == "run_record_drift"
    assert calls == ["frame_grid"]


def test_registry_change_after_stage_is_refused(slot: Slot) -> None:
    """A stage that edits the registry is registry_drift after the run."""
    original = (slot.mini / "custodian/publicdata/sources.yaml").read_bytes()
    target = str(slot.mini / "custodian/publicdata/sources.yaml")
    digest = _stub(
        slot.module,
        "from pathlib import Path\n"
        f"path = Path({target!r})\n"
        "path.write_bytes(path.read_bytes() + b'\\n')\n"
        "print('PASS')\n",
    )
    try:
        result = shell(slot, digest, slot.root / "out")
        assert result.returncode == 3
        assert reason(result) == "registry_drift"
    finally:
        _restore((slot.mini / "custodian/publicdata/sources.yaml"), original)


def test_production_change_after_stage_is_refused(slot: Slot) -> None:
    """A stage that edits a production module is production_drift afterwards."""
    original = (
        slot.mini / "custodian/src/eii_custodian/publicdata/places/stage.py"
    ).read_bytes()
    target = str(slot.mini / "custodian/src/eii_custodian/publicdata/places/stage.py")
    digest = _stub(
        slot.module,
        "from pathlib import Path\n"
        f"path = Path({target!r})\n"
        "path.write_bytes(path.read_bytes() + b'\\n')\n"
        "print('PASS')\n",
    )
    try:
        result = shell(slot, digest, slot.root / "out")
        assert result.returncode == 3
        assert reason(result) == "production_drift"
    finally:
        _restore(
            (slot.mini / "custodian/src/eii_custodian/publicdata/places/stage.py"),
            original,
        )


def test_run_record_change_after_stage_is_refused(slot: Slot) -> None:
    """A stage that edits the run record is run_record_drift afterwards."""
    _run_record(slot.copy / "build-run.json")
    _run_record(slot.reference / "build-run.json")
    target = str(slot.copy / "build-run.json")
    digest = _stub(
        slot.module,
        "from pathlib import Path\n"
        f"Path({target!r}).write_text('{{}}\\n', encoding='utf-8')\n"
        "print('PASS')\n",
    )
    result = shell(slot, digest, slot.root / "out")
    assert result.returncode == 3
    assert reason(result) == "run_record_drift"


def test_checker_binds_registry_bytes(slot: Slot) -> None:
    """The checker refuses a registry byte the receipt did not record."""
    original = (slot.mini / "custodian/publicdata/sources.yaml").read_bytes()
    try:
        receipt, parent, module = _ready(slot)
        (slot.mini / "custodian/publicdata/sources.yaml").write_bytes(original + b"\n")
        result = check(slot, receipt, parent, module)
        assert result.returncode == 1
        assert reason(result) == "registry_drift"
    finally:
        _restore((slot.mini / "custodian/publicdata/sources.yaml"), original)


def test_checker_binds_production_bytes(slot: Slot) -> None:
    """The checker refuses a production module byte that is not the tree blob."""
    original = (
        slot.mini / "custodian/src/eii_custodian/publicdata/places/stage.py"
    ).read_bytes()
    try:
        receipt, parent, module = _ready(slot)
        (
            slot.mini / "custodian/src/eii_custodian/publicdata/places/stage.py"
        ).write_bytes(original + b"\n")
        result = check(slot, receipt, parent, module)
        assert result.returncode == 1
        assert reason(result) == "production_drift"
    finally:
        _restore(
            (slot.mini / "custodian/src/eii_custodian/publicdata/places/stage.py"),
            original,
        )


def test_checker_binds_run_record(slot: Slot) -> None:
    """The checker refuses one changed run-record byte."""
    _run_record(slot.copy / "build-run.json")
    _run_record(slot.reference / "build-run.json")
    receipt, parent, module = _ready(slot)
    _run_record(slot.copy / "build-run.json", "2001-02-03T04:05:07Z")
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "input_hash:cache:build-run.json"


def test_building_coordinate_is_an_unrelated_part(slot: Slot) -> None:
    """A building coordinate is not a review-owned column."""
    name = "places_s2_t06/place_points.json"
    _write_points(slot.reference / name, [_point("b1")])
    _write_points(slot.copy / name, [_point("b1", lon="52.000000")])
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unrelated_part"


def test_added_point_row_is_an_unrelated_part(slot: Slot) -> None:
    """An added point-list tail is checked, not dropped."""
    name = "places_s2_t06/place_points.json"
    _write_points(slot.reference / name, [_point("b1")])
    _write_points(slot.copy / name, [_point("b1"), _point("b2")])
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unrelated_part"


def test_added_non_building_tail_is_an_unrelated_part(slot: Slot) -> None:
    """A non-building tail is still compared. Building identity does not cover it."""
    name = "places_s2_t06/place_points.json"
    extra = _point("b1")
    extra["source_id"] = "place"
    extra["record_key"] = "p1"
    _write_points(slot.reference / name, [_point("b1")])
    _write_points(slot.copy / name, [_point("b1"), extra])
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unrelated_part"


def test_removed_point_row_is_an_unrelated_part(slot: Slot) -> None:
    """A removed point-list tail is checked, not dropped."""
    name = "places_s2_t06/place_points.json"
    _write_points(slot.reference / name, [_point("b1")])
    _write_points(slot.copy / name, [])
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unrelated_part"


def test_source_release_is_an_unrelated_part(slot: Slot) -> None:
    """source_release is copied from the source constant, not from review."""
    name = "places_s2_t06/pub_place.jsonl"
    (slot.reference / name).write_text(_place("rel-a"), encoding="utf-8")
    (slot.copy / name).write_text(_place("rel-b"), encoding="utf-8")
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unrelated_part"


def test_flagship_method_is_an_unrelated_part(slot: Slot) -> None:
    """The flagship method is a constant envelope field."""
    from conftest import flagship_check

    path = slot.copy / "places_s2_t06" / "flagship_check.json"
    payload = json.loads(flagship_check())
    payload["body"]["method"] = "other-method"
    path.write_text(json.dumps(payload, sort_keys=True) + "\n", encoding="utf-8")
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unrelated_part"


@pytest.mark.parametrize("field", ["lon", "lat", "source_id", "record_key"])
def test_source_place_point_fields_are_held(slot: Slot, field: str) -> None:
    """A same-length source point mutation cannot be hidden in a fresh receipt."""
    name = "places_s2_t06/place_points.json"
    original = _point("p1")
    original["source_id"] = "places_ovt"
    changed = dict(original)
    changed[field] = "changed"
    _write_points(slot.reference / name, [original])
    _write_points(slot.copy / name, [changed])
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unrelated_part"


@pytest.mark.parametrize("change", ["delete", "rekey", "add"])
def test_source_place_membership_is_held(slot: Slot, change: str) -> None:
    """Deletion, rekeying and addition need proof, even with a known release."""
    name = "places_s2_t06/pub_place.jsonl"
    original = json.loads(_place("rel-a"))
    other = dict(original, place_id="p2")
    rows = {"delete": [], "rekey": [other], "add": [original, other]}[change]
    (slot.reference / name).write_text(json.dumps(original) + "\n", encoding="utf-8")
    (slot.copy / name).write_text(
        "".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8"
    )
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unrelated_part"


@pytest.mark.parametrize("value", [[], {}, ["rel-a"]])
def test_place_release_wrong_type_is_closed(slot: Slot, value: object) -> None:
    """One malformed source column cannot escape the output interface."""
    name = "places_s2_t06/pub_place.jsonl"
    original = json.loads(_place("rel-a"))
    changed = dict(original, source_release=value)
    (slot.reference / name).write_text(json.dumps(original) + "\n")
    (slot.copy / name).write_text(json.dumps(changed) + "\n")
    receipt, parent, module = _ready(slot)
    result = check(slot, receipt, parent, module)
    assert result.returncode == 1
    assert reason(result) == "unrelated_part"
    assert "Traceback" not in result.stderr
