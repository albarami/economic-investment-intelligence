"""L-2660/L-2665: invented selected snapshots; no real cache or network."""

from __future__ import annotations

import hashlib
import importlib
import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from typing import Any, cast

import pytest
import yaml
from test_private_use_reissue import STAMP, _registry_row

from eii_custodian.publicdata.completeness import receipt_disagreement
from eii_custodian.publicdata.fetch.receipts import sidecar_for
from eii_custodian.publicdata.fetch.registry import Entry, load_registry
from eii_custodian.publicdata.fetch.snapshots import (
    Snapshot,
    publish_snapshot,
    read_snapshot,
)

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts/registry_tables_reissue.py"
KEYS = ("places_ovt", "places_ovt/part-00014")
CHECK_KEYS = (*KEYS, "bldg_ovt", "places_fsq/copy")
EXTRA = "places_ovt/part-99999"
HDX_OLD = ("zone", "municipality", "gazetteer", "district")
CENSUS = "census_hh_type_2020"
CENSUS_TABLE = "pub_census_night_people"
RELEASE = "2026-11-17"
World = tuple[Path, Path, dict[str, Entry]]


def _directory(cache: Path, key: str) -> Path:
    if key in {"places_ovt", "bldg_ovt"}:
        return cache / key / "listing"
    if key == "places_fsq/copy":
        return cache / key / RELEASE / "manifests"
    return cache / key


def _hold(cache: Path, entry: Entry, **changes: object) -> str:
    body = json.dumps({"invented": entry.key, "title": entry.title_en}).encode()
    stored = (
        replace(entry, key=entry.key + "/listing", extension="json")
        if entry.key in {"places_ovt", "bldg_ovt"}
        else entry
    )
    side = sidecar_for(
        stored,
        digest=hashlib.sha256(body).hexdigest(),
        nbytes=len(body),
        fetch_url=entry.url,
        fetch_host=entry.fetch_host,
        retrieved_utc=STAMP,
        publisher=entry.publisher,
        source_modified="",
        row_count=None,
        terms_sha256="b" * 64,
        observed_periods=(RELEASE, RELEASE) if entry.key == "places_fsq/copy" else None,
    )
    side.update(changes)
    held = publish_snapshot(_directory(cache, entry.key), "json", body, side)
    return held.sha256


@pytest.fixture
def world(tmp_path: Path) -> World:
    registry = tmp_path / "registry.yaml"
    rows = [
        _registry_row(key)
        for key in (
            *CHECK_KEYS,
            EXTRA,
            "bnd_geob",
            "sec_hr_comp_occ",
            "util_water",
            "hotel_segment",
        )
    ]
    rows.append(dict(_registry_row("bnd_hdx"), release_tables=[*HDX_OLD, "grid_cell"]))
    rows.append(dict(_registry_row(CENSUS), release_tables=[CENSUS_TABLE]))
    for row in rows:
        if row["source_id"] in {"places_ovt", "bldg_ovt"}:
            row["refetch"] = dict(
                value="monthly", family="overture_release", evidence="invented fixture"
            )
    registry.write_text(yaml.safe_dump({"sources": rows}))
    entries = {row.key: row for row in load_registry(registry)}
    cache = tmp_path / "cache"
    cache.mkdir()
    pins = {key: _hold(cache, entry) for key, entry in entries.items()}
    (cache / "snapshot_pins.json").write_text(json.dumps(pins, sort_keys=True))
    return cache, registry, entries


def _replace_held(world: World, key: str, **changes: object) -> None:
    """Invent a different historical receipt in a new namespace, not edit one."""
    cache, _, entries = world
    entry = entries[key]
    # A changed invented body makes the fixture publication a new snapshot.
    entry = replace(
        entry,
        title_en=entry.title_en + " historical" + json.dumps(changes, sort_keys=True),
    )
    identity = _hold(cache, entry, title_en=entries[key].title_en, **changes)
    pins = json.loads((cache / "snapshot_pins.json").read_text())
    pins[key] = identity
    (cache / "snapshot_pins.json").write_text(json.dumps(pins, sort_keys=True))


def _stale(world: World, key: str) -> None:
    _replace_held(world, key, release_tables=["pub_old_invented"])


def _tree(cache: Path) -> dict[str, tuple[int, str]]:
    return {
        str(path.relative_to(cache)): (
            path.stat().st_size,
            hashlib.sha256(path.read_bytes()).hexdigest(),
        )
        for path in sorted(cache.rglob("*"))
        if path.is_file()
    }


def _run(world: World, *args: object) -> subprocess.CompletedProcess[str]:
    cache, registry, _ = world
    return subprocess.run(
        [
            sys.executable,
            str(SCRIPT),
            str(cache),
            *map(str, args),
            "--registry",
            str(registry),
        ],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )


def _module() -> Any:
    assert SCRIPT.is_file(), "registry_tables_reissue command missing"
    return importlib.import_module("scripts.registry_tables_reissue")


def test_body_digest_refetch_keeps_stale_receipt(world: World) -> None:
    cache, _, entries = world
    _stale(world, KEYS[0])
    pins = json.loads((cache / "snapshot_pins.json").read_text())
    held = read_snapshot(_directory(cache, KEYS[0]), pins[KEYS[0]])
    before = held.receipt_path.read_bytes()
    fetched = publish_snapshot(
        _directory(cache, KEYS[0]),
        "json",
        held.body,
        dict(held.sidecar, release_tables=list(entries[KEYS[0]].release_tables)),
    )
    assert fetched.receipt_path.read_bytes() == before
    assert receipt_disagreement(entries[KEYS[0]], fetched.sidecar) == "release_tables"


def test_two_reissues_exact_three_files_and_idempotent(
    world: World, tmp_path: Path
) -> None:
    cache, _, entries = world
    for key in (*KEYS, EXTRA):
        _stale(world, key)
    before = _tree(cache)
    pins = json.loads((cache / "snapshot_pins.json").read_text())
    output = tmp_path / "proposal.json"
    result = _run(world, output)
    assert (result.returncode, result.stderr) == (0, "")
    proposal = json.loads(output.read_text())
    assert set(proposal["pins"]) == set(pins)
    assert proposal["pins"][EXTRA] == pins[EXTRA]
    after = _tree(cache)
    assert {name: after[name] for name in before} == before
    added = set(after) - set(before)
    assert len(added) == 6
    for key in KEYS:
        identity = proposal["pins"][key]
        assert identity != pins[key]
        held = read_snapshot(_directory(cache, key), identity)
        assert receipt_disagreement(entries[key], held.sidecar) == ""
        prefix = str(_directory(cache, key).relative_to(cache)) + "/"
        files = [name.removeprefix(prefix) for name in added if name.startswith(prefix)]
        assert len(files) == 3
        assert sum(name.startswith("index/") for name in files) == 1
        assert sum(name.startswith("checks/") for name in files) == 1
        assert sum(name.endswith(".meta.json") for name in files) == 1
        migration = next(row for row in proposal["migration"] if row["key"] == key)
        assert migration == dict(
            key=key,
            old_identity=pins[key],
            new_identity=identity,
            field="release_tables",
            body_sha256=held.sha256,
        )
    # Only the lead installs a proposal. This fixture explicitly selects it.
    (cache / "snapshot_pins.json").write_text(json.dumps(proposal["pins"]))
    before_second = _tree(cache)
    second = _run(world, tmp_path / "second.json")
    assert second.returncode == 0
    assert all(f"key={key} result=already" in second.stdout for key in KEYS)
    assert _tree(cache) == before_second


@pytest.mark.parametrize("mixed", [False, True])
def test_other_disagreement_refuses_whole_batch(
    world: World, tmp_path: Path, mixed: bool
) -> None:
    for key in KEYS:
        _stale(world, key)
    if not mixed:
        _replace_held(
            world,
            KEYS[0],
            publisher="Different invented publisher",
            release_tables=["pub_old_invented"],
        )
    _replace_held(
        world,
        KEYS[1],
        publisher="Different invented publisher",
        release_tables=["pub_old_invented"],
    )
    before = _tree(world[0])
    output = tmp_path / "proposal.json"
    result = _run(world, output)
    assert result.returncode == 1
    assert f"key={KEYS[1]} result=refused:publisher" in result.stdout
    assert not output.exists()
    assert _tree(world[0]) == before


@pytest.mark.parametrize(
    "location,reason", [("existing", "output_exists"), ("cache", "output_in_cache")]
)
def test_output_boundary(
    world: World, tmp_path: Path, location: str, reason: str
) -> None:
    output = (
        world[0] / "proposal.json"
        if location == "cache"
        else tmp_path / "existing.json"
    )
    if location == "existing":
        output.write_text("keep")
    before = _tree(world[0])
    result = _run(world, output)
    assert result.returncode == 2
    assert f"refused={reason}" in result.stdout
    assert _tree(world[0]) == before


def test_streams_part_body(
    world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for key in KEYS:
        _stale(world, key)
    command = _module()

    def fail_body(_self: Snapshot) -> bytes:
        pytest.fail("snapshot body materialised")

    monkeypatch.setattr(Snapshot, "body", property(fail_body))
    assert (
        command.main(
            [
                str(world[0]),
                str(tmp_path / "proposal.json"),
                "--registry",
                str(world[1]),
            ]
        )
        == 0
    )


def test_check_valid_and_manifest_bounds(world: World) -> None:
    cache, _, entries = world
    pins = json.loads((cache / "snapshot_pins.json").read_text())
    snapshot = read_snapshot(
        _directory(cache, "places_fsq/copy"), pins["places_fsq/copy"]
    )
    assert (
        receipt_disagreement(entries["places_fsq/copy"], snapshot.sidecar)
        == "period_first"
    )
    assert (
        receipt_disagreement(
            entries["places_fsq/copy"],
            snapshot.sidecar,
            observed_periods=(RELEASE, RELEASE),
        )
        == ""
    )
    result = _run(world, "--check")
    assert (result.returncode, result.stderr) == (0, "")
    digest = hashlib.sha256((cache / "snapshot_pins.json").read_bytes()).hexdigest()
    assert f"selection_sha256={digest}" in result.stdout
    assert _run(world, "--check", "--expect-selection-sha256", digest).returncode == 0


@pytest.mark.parametrize("key", CHECK_KEYS)
def test_check_each_stale(world: World, key: str) -> None:
    _stale(world, key)
    result = _run(world, "--check")
    assert result.returncode == 1
    assert f"key={key} reason=release_tables" in result.stdout


@pytest.mark.parametrize("key", CHECK_KEYS)
def test_check_each_missing_pin(world: World, key: str) -> None:
    pins_path = world[0] / "snapshot_pins.json"
    pins = json.loads(pins_path.read_text())
    del pins[key]
    pins_path.write_text(json.dumps(pins))
    result = _run(world, "--check")
    assert result.returncode == 2
    assert f"key={key} unreadable=selection_missing" in result.stdout


def test_check_wrong_selection_digest(world: World) -> None:
    result = _run(world, "--check", "--expect-selection-sha256", "0" * 64)
    assert result.returncode == 2
    assert "unreadable=selection_not_intended" in result.stdout


def test_reissue_unverified(
    world: World,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _stale(world, KEYS[0])
    command = _module()
    publish = command.publish_file

    def wrong_result(*args: Any, **kwargs: Any) -> Snapshot:
        return replace(cast(Snapshot, publish(*args, **kwargs)), sha256="0" * 64)

    monkeypatch.setattr(command, "publish_file", wrong_result)
    before = _tree(world[0])
    output = tmp_path / "proposal.json"
    assert command.main([str(world[0]), str(output), "--registry", str(world[1])]) == 1
    assert "result=refused:reissue_unverified" in capsys.readouterr().out
    assert not output.exists()
    assert _tree(world[0]) == before


@pytest.mark.parametrize("mode", ["--check", "write"])
@pytest.mark.parametrize(
    "state,reason",
    [
        ("absent", "selection_absent"),
        ("empty", "selection_empty"),
        ("malformed", "snapshot_index_invalid"),
        ("invalid_identity", "snapshot_selection_invalid"),
    ],
)
def test_unreadable_selection(
    world: World, tmp_path: Path, mode: str, state: str, reason: str
) -> None:
    pins = world[0] / "snapshot_pins.json"
    if state == "absent":
        pins.unlink()
    else:
        pins.write_text(
            {
                "empty": "{}",
                "malformed": "[",
                "invalid_identity": '{"places_ovt":false}',
            }[state]
        )
    before = _tree(world[0])
    result = _run(world, mode if mode == "--check" else tmp_path / "proposal.json")
    assert result.returncode == 2
    assert f"unreadable={reason}" in result.stdout
    assert _tree(world[0]) == before


@pytest.mark.parametrize("mode", ["--check", "write"])
@pytest.mark.parametrize("key", CHECK_KEYS)
def test_unreadable_snapshot(world: World, tmp_path: Path, mode: str, key: str) -> None:
    if mode == "write" and key not in KEYS:
        # The writer owns only two keys, so this control must still succeed.
        expected = 0
    else:
        expected = 2
    pins = json.loads((world[0] / "snapshot_pins.json").read_text())
    (_directory(world[0], key) / "index" / f"{pins[key]}.json").unlink()
    result = _run(world, mode if mode == "--check" else tmp_path / "proposal.json")
    assert result.returncode == expected
    if expected == 2:
        assert f"key={key} unreadable=snapshot_missing" in result.stdout


@pytest.mark.parametrize("key", KEYS)
def test_write_missing_pin(world: World, tmp_path: Path, key: str) -> None:
    pins_path = world[0] / "snapshot_pins.json"
    pins = json.loads(pins_path.read_text())
    del pins[key]
    pins_path.write_text(json.dumps(pins))
    before = _tree(world[0])
    result = _run(world, tmp_path / "proposal.json")
    assert result.returncode == 2
    assert f"key={key} unreadable=selection_missing" in result.stdout
    assert _tree(world[0]) == before


def test_second_disagreement_after_tables_refuses(world: World, tmp_path: Path) -> None:
    _replace_held(
        world,
        KEYS[0],
        release_tables=["pub_old_invented"],
        caveat_keys=["invented_changed"],
    )
    held_pins = json.loads((world[0] / "snapshot_pins.json").read_text())
    held = read_snapshot(_directory(world[0], KEYS[0]), held_pins[KEYS[0]])
    assert receipt_disagreement(world[2][KEYS[0]], held.sidecar) == "release_tables"
    before = _tree(world[0])
    result = _run(world, tmp_path / "proposal.json")
    assert result.returncode == 1
    assert f"key={KEYS[0]} result=refused:caveat_keys" in result.stdout
    assert _tree(world[0]) == before


@pytest.mark.parametrize(
    "args,reason",
    [
        ([], "give exactly one of OUTPUT or --check"),
        (["out", "--check"], "give exactly one of OUTPUT or --check"),
        (
            ["out", "--expect-selection-sha256", "0" * 64],
            "--expect-selection-sha256 requires --check",
        ),
    ],
)
def test_closed_command_forms(world: World, args: list[str], reason: str) -> None:
    result = _run(world, *args)
    assert result.returncode == 2
    assert reason in result.stderr


def test_invalid_registry(world: World) -> None:
    world[1].write_text("sources: wrong")
    result = _run(world, "--check")
    assert result.returncode == 2
    assert "refused=registry_invalid" in result.stdout


def test_publication_exception_rolls_back(
    world: World,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    for key in KEYS:
        _stale(world, key)
    command = _module()
    publish = command.publish_file

    def interrupted(*args: Any, **kwargs: Any) -> Snapshot:
        publish(*args, **kwargs)
        raise OSError("invented publication interruption")

    monkeypatch.setattr(command, "publish_file", interrupted)
    before = _tree(world[0])
    output = tmp_path / "proposal.json"
    assert command.main([str(world[0]), str(output), "--registry", str(world[1])]) == 1
    assert "result=refused:reissue_unverified" in capsys.readouterr().out
    assert not output.exists()
    assert _tree(world[0]) == before


def test_output_failure_rolls_back(
    world: World,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    for key in KEYS:
        _stale(world, key)
    command = _module()
    dumps = command.json.dumps

    def fail_output(*args: Any, **kwargs: Any) -> str:
        if "indent" in kwargs:
            raise OSError("invented output interruption")
        return cast(str, dumps(*args, **kwargs))

    monkeypatch.setattr(command.json, "dumps", fail_output)
    before = _tree(world[0])
    output = tmp_path / "proposal.json"
    assert command.main([str(world[0]), str(output), "--registry", str(world[1])]) == 1
    assert "result=refused:reissue_unverified" in capsys.readouterr().out
    assert not output.exists()
    assert _tree(world[0]) == before


def test_failed_repeat_preserves_existing_reissue(
    world: World,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    for key in KEYS:
        _stale(world, key)
    # Leave the old pins selected after a successful proposal, then retry.
    assert _run(world, tmp_path / "first.json").returncode == 0
    command = _module()
    publish = command.publish_file

    def wrong_result(*args: Any, **kwargs: Any) -> Snapshot:
        return replace(cast(Snapshot, publish(*args, **kwargs)), sha256="0" * 64)

    monkeypatch.setattr(command, "publish_file", wrong_result)
    before = _tree(world[0])
    output = tmp_path / "repeat.json"
    assert command.main([str(world[0]), str(output), "--registry", str(world[1])]) == 1
    assert "result=refused:reissue_unverified" in capsys.readouterr().out
    assert not output.exists()
    assert _tree(world[0]) == before


@pytest.mark.parametrize("mode", ["write", "--check"])
def test_registry_invalid_both_modes(world: World, tmp_path: Path, mode: str) -> None:
    world[1].write_text("sources: wrong")
    before = _tree(world[0])
    result = _run(world, "--check" if mode == "--check" else tmp_path / "proposal.json")
    assert result.returncode == 2
    assert "refused=registry_invalid" in result.stdout
    assert "Traceback" not in result.stderr
    assert _tree(world[0]) == before


def test_bnd_hdx_reissues_missing_grid_cell(world: World, tmp_path: Path) -> None:
    cache, _, entries = world
    key = "bnd_hdx"
    _replace_held(world, key, release_tables=list(HDX_OLD))
    pins = json.loads((cache / "snapshot_pins.json").read_text())
    old = read_snapshot(cache / key, pins[key])
    output = tmp_path / "proposal.json"
    result = _run(world, output)
    assert result.returncode == 0, result.stdout
    assert "key=bnd_hdx result=reissued" in result.stdout
    proposal = json.loads(output.read_text())
    new = read_snapshot(cache / key, proposal["pins"][key])
    assert new.sha256 == old.sha256
    assert new.sidecar == dict(
        old.sidecar, release_tables=list(entries[key].release_tables)
    )
    assert receipt_disagreement(entries[key], new.sidecar) == ""
    check = _run(world, "--check")
    assert check.returncode == 1
    assert "key=bnd_hdx reason=release_tables" in check.stdout
    (cache / "snapshot_pins.json").write_text(json.dumps(proposal["pins"]))
    assert _run(world, "--check").returncode == 0


def test_bnd_hdx_already_agrees(world: World, tmp_path: Path) -> None:
    before = _tree(world[0])
    result = _run(world, tmp_path / "proposal.json")
    assert result.returncode == 0, result.stdout
    assert "key=bnd_hdx result=already" in result.stdout
    assert _tree(world[0]) == before


def test_bnd_hdx_refuses_other_field(world: World, tmp_path: Path) -> None:
    _replace_held(world, "bnd_hdx", publisher="Other invented publisher")
    before = _tree(world[0])
    output = tmp_path / "proposal.json"
    result = _run(world, output)
    assert result.returncode == 1
    assert "key=bnd_hdx result=refused:publisher" in result.stdout
    assert not output.exists()
    assert _tree(world[0]) == before


def _set_row_tables(world: World, key: str, tables: list[str]) -> None:
    _, registry, _ = world
    rows = yaml.safe_load(registry.read_text())["sources"]
    next(row for row in rows if row["key"] == key)["release_tables"] = tables
    registry.write_text(yaml.safe_dump({"sources": rows}))


def _held_bundle(cache: Path, key: str, identity: str) -> dict[str, bytes]:
    held = read_snapshot(cache / key, identity)
    day = held.receipt_path.parent
    index = cache / key / "index" / f"{identity}.json"
    checks = [
        path
        for path in (cache / key / "checks").glob("*.json")
        if identity.encode() in path.read_bytes()
        or held.sha256.encode() in path.read_bytes()
    ]
    found = {"receipt": held.receipt_path.read_bytes(), "index": index.read_bytes()}
    assert checks, "held check line missing"
    found["check"] = checks[0].read_bytes()
    found["receipt_path"] = str(held.receipt_path.relative_to(cache)).encode()
    found["index_path"] = str(index.relative_to(cache)).encode()
    found["check_path"] = str(checks[0].relative_to(cache)).encode()
    found["day"] = str(day.relative_to(cache)).encode()
    return found


def test_census_reissues_empty_list_to_one_table(world: World, tmp_path: Path) -> None:
    cache, _, entries = world
    _replace_held(world, CENSUS, release_tables=[])
    pins = json.loads((cache / "snapshot_pins.json").read_text())
    old_id = pins[CENSUS]
    old = read_snapshot(cache / CENSUS, old_id)
    held_files = _held_bundle(cache, CENSUS, old_id)
    before = _tree(cache)
    output = tmp_path / "proposal.json"
    result = _run(world, output)
    assert result.returncode == 0, result.stdout
    assert f"key={CENSUS} result=reissued" in result.stdout
    proposal = json.loads(output.read_text())
    new = read_snapshot(cache / CENSUS, proposal["pins"][CENSUS])
    assert new.sha256 == old.sha256
    assert new.path.read_bytes() == old.path.read_bytes()
    assert new.sidecar == dict(old.sidecar, release_tables=[CENSUS_TABLE])
    assert receipt_disagreement(entries[CENSUS], new.sidecar) == ""
    after = _tree(cache)
    assert {name: after[name] for name in before} == before
    assert (cache / held_files["receipt_path"].decode()).read_bytes() == held_files[
        "receipt"
    ]
    assert (cache / held_files["index_path"].decode()).read_bytes() == held_files[
        "index"
    ]
    assert (cache / held_files["check_path"].decode()).read_bytes() == held_files[
        "check"
    ]
    changed = [
        name
        for name in old.sidecar.keys() | new.sidecar.keys()
        if old.sidecar.get(name) != new.sidecar.get(name)
    ]
    assert changed == ["release_tables"]


def test_census_already_agrees(world: World, tmp_path: Path) -> None:
    before = _tree(world[0])
    result = _run(world, tmp_path / "proposal.json")
    assert result.returncode == 0, result.stdout
    assert f"key={CENSUS} result=already" in result.stdout
    assert _tree(world[0]) == before


@pytest.mark.parametrize(
    "held_tables,row_tables",
    [
        (["pub_old_invented"], [CENSUS_TABLE]),
        ([], ["pub_other_invented"]),
        ([], [CENSUS_TABLE, "pub_other_invented"]),
    ],
)
def test_census_refuses_wrong_tables(
    world: World, tmp_path: Path, held_tables: list[str], row_tables: list[str]
) -> None:
    _set_row_tables(world, CENSUS, row_tables)
    _replace_held(world, CENSUS, release_tables=held_tables)
    before = _tree(world[0])
    output = tmp_path / "proposal.json"
    result = _run(world, output)
    assert result.returncode == 1
    assert f"key={CENSUS} result=refused:release_tables" in result.stdout
    assert not output.exists()
    assert _tree(world[0]) == before


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("publisher", "Other invented publisher", "publisher"),
        ("licence_id", "other_licence", "licence_id"),
        ("landing_url", "https://example.org/other-landing", "landing_url"),
    ],
)
def test_census_refuses_other_compared_field(
    world: World, tmp_path: Path, field: str, value: str, reason: str
) -> None:
    _replace_held(world, CENSUS, release_tables=[], **{field: value})
    before = _tree(world[0])
    output = tmp_path / "proposal.json"
    result = _run(world, output)
    assert result.returncode == 1
    assert f"key={CENSUS} result=refused:{reason}" in result.stdout
    assert not output.exists()
    assert _tree(world[0]) == before


def test_census_carries_held_retrieval_time(world: World, tmp_path: Path) -> None:
    held_stamp = "2026-11-18T00:00:00Z"
    cache, _, _ = world
    _replace_held(world, CENSUS, release_tables=[], retrieved_utc=held_stamp)
    pins = json.loads((cache / "snapshot_pins.json").read_text())
    old = read_snapshot(cache / CENSUS, pins[CENSUS])
    assert old.sidecar["retrieved_utc"] == held_stamp
    output = tmp_path / "proposal.json"
    result = _run(world, output)
    assert result.returncode == 0, result.stdout
    assert f"key={CENSUS} result=reissued" in result.stdout
    proposal = json.loads(output.read_text())
    assert proposal["pins"][CENSUS] != pins[CENSUS]
    new = read_snapshot(cache / CENSUS, proposal["pins"][CENSUS])
    assert new.sidecar["retrieved_utc"] == held_stamp
    assert new.sidecar["retrieved_utc"] == old.sidecar["retrieved_utc"]


def test_census_refuses_held_bytes_mismatch(world: World, tmp_path: Path) -> None:
    cache, _, _ = world
    _replace_held(world, CENSUS, release_tables=[])
    pins = json.loads((cache / "snapshot_pins.json").read_text())
    held = read_snapshot(cache / CENSUS, pins[CENSUS])
    held.path.write_bytes(held.path.read_bytes() + b"x")
    before = _tree(cache)
    output = tmp_path / "proposal.json"
    result = _run(world, output)
    assert result.returncode == 2
    assert f"key={CENSUS} unreadable=snapshot_missing" in result.stdout
    assert not output.exists()
    assert _tree(cache) == before


@pytest.mark.parametrize("fail_at", ["receipt", "index", "check", "proposal"])
def test_census_failed_write_restores_folder(
    world: World,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fail_at: str,
) -> None:
    _replace_held(world, CENSUS, release_tables=[])
    command = _module()
    publish = command.publish_file
    dumps = command.json.dumps

    def interrupted(*args: Any, **kwargs: Any) -> Snapshot:
        snapshot = cast(Snapshot, publish(*args, **kwargs))
        directory = Path(args[0])
        identity = str(kwargs.get("identity") or snapshot.sha256)
        if fail_at == "receipt":
            snapshot.receipt_path.unlink()
            raise OSError("invented receipt interruption")
        if fail_at == "index":
            (directory / "index" / f"{identity}.json").unlink()
            raise OSError("invented index interruption")
        if fail_at == "check":
            for path in (directory / "checks").glob("*.json"):
                if identity.encode() in path.read_bytes():
                    path.unlink()
                    break
            raise OSError("invented check interruption")
        return snapshot

    def fail_output(*args: Any, **kwargs: Any) -> str:
        if fail_at == "proposal" and "indent" in kwargs:
            raise OSError("invented output interruption")
        return cast(str, dumps(*args, **kwargs))

    if fail_at == "proposal":
        monkeypatch.setattr(command.json, "dumps", fail_output)
    else:
        monkeypatch.setattr(command, "publish_file", interrupted)
    before = _tree(world[0])
    output = tmp_path / "proposal.json"
    assert command.main([str(world[0]), str(output), "--registry", str(world[1])]) == 1
    assert "result=refused:reissue_unverified" in capsys.readouterr().out
    assert not output.exists()
    assert _tree(world[0]) == before


def _replace_held_without_field(world: World, key: str, field: str) -> None:
    """Invent a historical receipt that lacks one sidecar field."""
    cache, _, entries = world
    entry = entries[key]
    entry = replace(
        entry,
        title_en=entry.title_en + " historical missing " + field,
    )
    body = json.dumps({"invented": entry.key, "title": entry.title_en}).encode()
    stored = (
        replace(entry, key=entry.key + "/listing", extension="json")
        if entry.key in {"places_ovt", "bldg_ovt"}
        else entry
    )
    side = sidecar_for(
        stored,
        digest=hashlib.sha256(body).hexdigest(),
        nbytes=len(body),
        fetch_url=entries[key].url,
        fetch_host=entries[key].fetch_host,
        retrieved_utc=STAMP,
        publisher=entries[key].publisher,
        source_modified="",
        row_count=None,
        terms_sha256="b" * 64,
        observed_periods=(RELEASE, RELEASE)
        if entries[key].key == "places_fsq/copy"
        else None,
    )
    side["title_en"] = entries[key].title_en
    del side[field]
    held = publish_snapshot(_directory(cache, key), "json", body, side)
    pins = json.loads((cache / "snapshot_pins.json").read_text())
    pins[key] = held.sha256
    (cache / "snapshot_pins.json").write_text(json.dumps(pins, sort_keys=True))


def test_census_refuses_receipt_without_release_tables(
    world: World, tmp_path: Path
) -> None:
    cache, _, entries = world
    assert list(entries[CENSUS].release_tables) == [CENSUS_TABLE]
    _replace_held_without_field(world, CENSUS, "release_tables")
    pins = json.loads((cache / "snapshot_pins.json").read_text())
    held = read_snapshot(cache / CENSUS, pins[CENSUS])
    assert "release_tables" not in held.sidecar
    before = _tree(cache)
    output = tmp_path / "proposal.json"
    result = _run(world, output)
    assert result.returncode == 1
    assert f"key={CENSUS} result=refused:absent:release_tables" in result.stdout
    assert not output.exists()
    assert _tree(cache) == before


def test_check_form_asks_written_keys(world: World) -> None:
    written = (
        "places_ovt",
        "places_ovt/part-00014",
        "bnd_geob",
        "bnd_hdx",
        "census_hh_type_2020",
        "sec_hr_comp_occ",
        "util_water",
        "hotel_segment",
        "bldg_ovt",
        "places_fsq/copy",
    )
    cache, _, entries = world
    pins_path = cache / "snapshot_pins.json"
    original = pins_path.read_text()
    asked: list[str] = []
    for key in entries:
        pins = json.loads(original)
        del pins[key]
        pins_path.write_text(json.dumps(pins))
        result = _run(world, "--check")
        pins_path.write_text(original)
        if f"key={key} unreadable=selection_missing" in result.stdout:
            asked.append(key)
    assert "census_hh_type_2020" in written
    missing = [key for key in written if key not in asked]
    extra = [key for key in asked if key not in written]
    assert missing == []
    assert extra == []
    assert set(asked) == set(written)
