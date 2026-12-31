"""S2-ROWS22D behaviour proofs using invented snapshots only."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

import pytest
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st
from test_private_use_reissue import STAMP, _registry_row
from test_registry_tables_reissue import (
    World,
    _directory,
    _hold,
    _module,
    _run,
)
from test_registry_tables_reissue import _tree as _files
from test_registry_tables_reissue import world as world

from eii_custodian.publicdata.completeness import receipt_disagreement
from eii_custodian.publicdata.fetch.build import _write_citation
from eii_custodian.publicdata.fetch.receipts import sidecar_for
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.fetch.snapshots import publish_snapshot, read_snapshot

NEW_KEYS = ("bnd_geob", "sec_hr_comp_occ", "util_water", "hotel_segment")


def _tree(cache: Path) -> dict[str, tuple[int, str]]:
    """Compare directory membership as well as every held file's bytes."""
    return _files(cache) | {
        str(path.relative_to(cache)) + "/": (-1, "directory")
        for path in cache.rglob("*")
        if path.is_dir()
    }


@pytest.fixture
def declarations(world: World) -> World:
    cache, registry, entries = world
    import yaml

    rows = yaml.safe_load(registry.read_text())["sources"]
    rows.extend(
        _registry_row(key)
        for key in (*NEW_KEYS, "pop_muni")
        if key not in {row["key"] for row in rows}
    )
    citation = _registry_row("invented_citation")
    citation.update(kind="citation_only", fetch_host="")
    rows.append(citation)
    agreeing = dict(citation, key="invented_agreeing", source_id="invented_agreeing")
    rows.append(agreeing)
    registry.write_text(yaml.safe_dump({"sources": rows}))
    entries = {row.key: row for row in load_registry(registry)}
    pins = json.loads((cache / "snapshot_pins.json").read_text())
    for key in (*NEW_KEYS, "pop_muni"):
        pins[key] = _hold(cache, entries[key])
    (cache / "snapshot_pins.json").write_text(json.dumps(pins))
    _write_citation(entries["invented_citation"], cache, STAMP)
    _write_citation(entries["invented_agreeing"], cache, STAMP)
    return cache, registry, entries


def _change(
    world: World, key: str, *, body: bytes = b'[{"amount": 2}]', **changes: Any
) -> None:
    cache, _, entries = world
    entry = entries[key]
    side = sidecar_for(
        entry,
        digest=hashlib.sha256(body).hexdigest(),
        nbytes=len(body),
        fetch_url=entry.url,
        fetch_host=entry.fetch_host,
        retrieved_utc=STAMP,
        publisher=entry.publisher,
        source_modified="",
        row_count=None,
        terms_sha256="b" * 64,
    )
    side.update(changes)
    held = publish_snapshot(_directory(cache, key), "json", body, side)
    pins_path = cache / "snapshot_pins.json"
    pins = json.loads(pins_path.read_text())
    pins[key] = held.sha256
    pins_path.write_text(json.dumps(pins))


def _declare(world: World, key: str, **changes: Any) -> None:
    import yaml

    _, registry, entries = world
    rows = yaml.safe_load(registry.read_text())["sources"]
    next(row for row in rows if row["key"] == key).update(changes)
    registry.write_text(yaml.safe_dump({"sources": rows}))
    entries.update({row.key: row for row in load_registry(registry)})


@pytest.mark.parametrize(
    "key,field,value",
    [
        ("util_water", "columns", [{"name": "amount", "type": "number"}]),
        ("bnd_geob", "release_tables", []),
    ],
)
def test_declaration_reissued(
    declarations: World, tmp_path: Path, key: str, field: str, value: Any
) -> None:
    cache, _, entries = declarations
    _change(declarations, key)
    _declare(declarations, key, **{field: value})
    before = _tree(cache)
    output = tmp_path / "proposal.json"
    result = _run(declarations, output)
    assert result.returncode == 0, result.stdout
    assert f"key={key} result=reissued" in result.stdout
    proposal = json.loads(output.read_text())
    migration = next(row for row in proposal["migration"] if row["key"] == key)
    assert migration["field"] == field
    assert proposal["pins"][key] == migration["new_identity"]
    assert proposal["pins"][key] != migration["old_identity"]
    selected = read_snapshot(cache / key, proposal["pins"][key])
    assert selected.sha256 == migration["body_sha256"]
    old = read_snapshot(cache / key, migration["old_identity"])
    assert selected.sha256 == old.sha256
    assert receipt_disagreement(entries[key], selected.sidecar) == ""
    assert {name: _tree(cache)[name] for name in before} == before


@pytest.mark.parametrize(
    "body,reason",
    [
        (b'[{"other":2}]', "schema_missing:amount"),
        (b'[{"amount":"INVENTED_DISTINCTIVE_VALUE"}]', "schema_retyped:amount"),
    ],
)
def test_columns_unproved(
    declarations: World, tmp_path: Path, body: bytes, reason: str
) -> None:
    _change(declarations, "util_water", body=body)
    _declare(declarations, "util_water", columns=[{"name": "amount", "type": "number"}])
    before = _tree(declarations[0])
    result = _run(declarations, tmp_path / "proposal.json")
    assert f"refused:columns_unproved:{reason}" in result.stdout
    assert result.returncode == 1
    assert "published=0" in result.stdout
    assert "INVENTED_DISTINCTIVE_VALUE" not in result.stdout + result.stderr
    assert _tree(declarations[0]) == before


def test_columns_empty(declarations: World, tmp_path: Path) -> None:
    _change(declarations, "util_water", columns=[{"name": "amount", "type": "number"}])
    result = _run(declarations, tmp_path / "proposal.json")
    assert "refused:columns_empty" in result.stdout
    assert result.returncode == 1


@pytest.mark.parametrize(
    "key,changes,reason",
    [
        ("bnd_geob", {"columns": [{"name": "amount", "type": "number"}]}, "columns"),
        ("util_water", {"release_tables": []}, "release_tables"),
        ("util_water", {"columns": [], "caveat_keys": ["invented"]}, "caveat_keys"),
    ],
)
def test_wrong_or_second_reason(
    declarations: World, tmp_path: Path, key: str, changes: Any, reason: str
) -> None:
    if reason == "caveat_keys":
        _declare(declarations, key, columns=[{"name": "amount", "type": "number"}])
    _change(declarations, key, **changes)
    before = _tree(declarations[0])
    result = _run(declarations, tmp_path / "proposal.json")
    assert f"key={key} result=refused:{reason}" in result.stdout
    assert result.returncode == 1
    assert _tree(declarations[0]) == before


def test_outside_map(declarations: World, tmp_path: Path) -> None:
    _change(declarations, "pop_muni", columns=[{"name": "amount", "type": "number"}])
    before = _tree(declarations[0])
    result = _run(declarations, tmp_path / "proposal.json")
    assert result.returncode == 0
    assert "key=pop_muni" not in result.stdout
    assert _tree(declarations[0]) == before
    assert _module().TABLES_KEYS == {
        "places_ovt": "release_tables",
        "places_ovt/part-00014": "release_tables",
        "bnd_geob": "release_tables",
        "bnd_hdx": "release_tables",
        "census_hh_type_2020": "release_tables",
        "sec_hr_comp_occ": "columns",
        "util_water": "columns",
        "hotel_segment": "columns",
    }


def _citation(world: World) -> Path:
    return world[0] / "invented_citation/citation.json"


def _stale_citation(world: World, **changes: Any) -> None:
    path = _citation(world)
    side = json.loads(path.read_text())
    side.update(changes or {"licence_id": "invented_old"})
    path.write_text(json.dumps(side))


def test_citation_reissued(declarations: World, tmp_path: Path) -> None:
    _stale_citation(declarations)
    path = _citation(declarations)
    before = path.read_bytes()
    agreeing = declarations[0] / "invented_agreeing/citation.json"
    agreeing_before = (agreeing.read_bytes(), agreeing.stat().st_mtime_ns)
    output = tmp_path / "proposal.json"
    result = _run(declarations, output)
    assert result.returncode == 0, result.stdout
    assert (agreeing.read_bytes(), agreeing.stat().st_mtime_ns) == agreeing_before
    assert path.read_bytes() != before
    side = json.loads(path.read_text())
    assert side["retrieved_utc"] == STAMP
    assert receipt_disagreement(declarations[2]["invented_citation"], side) == ""
    row = next(
        row
        for row in json.loads(output.read_text())["migration"]
        if row["key"] == "invented_citation"
    )
    assert row == dict(
        key="invented_citation",
        fields=["licence_id"],
        old_sha256=hashlib.sha256(before).hexdigest(),
        new_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
    )
    stamp = path.stat().st_mtime_ns
    saved = path.read_bytes()
    assert _run(declarations, tmp_path / "second.json").returncode == 0
    assert path.read_bytes() == saved
    assert path.stat().st_mtime_ns == stamp


@pytest.mark.parametrize(
    "changes",
    [
        {"key": "another_row"},
        {"source_id": "another_source"},
        {"kind": "https_file"},
        {"fetch_mode": "fetch"},
        {"sha256": "wrong"},
        {"retrieved_utc": ""},
        {"retrieved_utc": None},
    ],
)
@pytest.mark.parametrize("mode", ["write", "--check"])
def test_citation_identity(
    declarations: World, tmp_path: Path, changes: Any, mode: str
) -> None:
    _stale_citation(declarations, **changes)
    before = _tree(declarations[0])
    if mode == "--check":
        result = _run(declarations, "--check")
        assert result.returncode == 1
        assert "key=invented_citation reason=citation_identity" in result.stdout
        assert _tree(declarations[0]) == before
        return
    result = _run(declarations, tmp_path / "proposal.json")
    assert "result=refused:citation_identity" in result.stdout
    assert result.returncode == 1
    assert _tree(declarations[0]) == before


@pytest.mark.parametrize("mode", ["write", "--check"])
@pytest.mark.parametrize(
    "state,reason",
    [
        ("missing", "citation_missing"),
        ("invalid", "citation_invalid"),
        ("malformed", "citation_invalid"),
    ],
)
def test_citation_unreadable(
    declarations: World, tmp_path: Path, mode: str, state: str, reason: str
) -> None:
    if state == "missing":
        _citation(declarations).unlink()
    else:
        _citation(declarations).write_text("[" if state == "malformed" else "[]")
    before = _tree(declarations[0])
    result = _run(
        declarations, "--check" if mode == "--check" else tmp_path / "proposal.json"
    )
    assert f"unreadable={reason}" in result.stdout
    assert result.returncode == 2
    assert _tree(declarations[0]) == before


def test_refusal_preserves_citation(declarations: World, tmp_path: Path) -> None:
    _stale_citation(declarations)
    _change(declarations, "util_water", release_tables=[])
    before = _tree(declarations[0])
    result = _run(declarations, tmp_path / "proposal.json")
    assert result.returncode == 1
    assert "published=0" in result.stdout
    assert _tree(declarations[0]) == before


def test_failure_restores_citation(
    declarations: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _stale_citation(declarations)
    _change(declarations, "bnd_geob", release_tables=[])
    command = _module()
    publish = command.publish_file

    def interrupted(*args: Any, **kwargs: Any) -> Any:
        publish(*args, **kwargs)
        raise OSError("invented interruption")

    monkeypatch.setattr(command, "publish_file", interrupted)
    before = _tree(declarations[0])
    output = tmp_path / "proposal.json"
    assert (
        command.main(
            [str(declarations[0]), str(output), "--registry", str(declarations[1])]
        )
        == 1
    )
    assert _tree(declarations[0]) == before
    assert not output.exists()


def test_check_citations(declarations: World) -> None:
    _stale_citation(declarations)
    result = _run(declarations, "--check")
    assert "key=invented_citation reason=licence_id" in result.stdout
    assert result.returncode == 1


def test_check_columns(declarations: World) -> None:
    _declare(declarations, "util_water", columns=[{"name": "amount", "type": "number"}])
    result = _run(declarations, "--check")
    assert "key=util_water reason=columns" in result.stdout
    assert result.returncode == 1


def test_check_skip(declarations: World) -> None:
    _declare(declarations, "invented_citation", skip_reason="invented_skip")
    _citation(declarations).unlink()
    result = _run(declarations, "--check")
    assert result.returncode == 0, result.stdout
    assert "key=invented_citation" not in result.stdout


def test_check_agreeing(declarations: World) -> None:
    result = _run(declarations, "--check")
    assert result.returncode == 0, result.stdout


@pytest.mark.parametrize("body", [b"[]", b"[", b'{"results":[]}'])
def test_columns_undecodable_or_empty(
    declarations: World, tmp_path: Path, body: bytes
) -> None:
    _change(declarations, "util_water", body=body)
    _declare(declarations, "util_water", columns=[{"name": "amount", "type": "number"}])
    before = _tree(declarations[0])
    result = _run(declarations, tmp_path / "proposal.json")
    assert "refused:columns_unproved:schema_missing:amount" in result.stdout
    assert result.returncode == 1
    assert _tree(declarations[0]) == before


@pytest.mark.parametrize("mode", ["write", "--check"])
@settings(deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(
    st.one_of(st.none(), st.booleans(), st.integers(), st.lists(st.none(), max_size=3))
)
def test_nonstring_retrieval_identity(
    mode: str,
    declarations: World,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    value: Any,
) -> None:
    _stale_citation(declarations, retrieved_utc=value)
    before = _tree(declarations[0])
    output = tmp_path / "proposal.json"
    output.unlink(missing_ok=True)
    if mode == "--check":
        assert (
            _module().main(
                [str(declarations[0]), "--check", "--registry", str(declarations[1])]
            )
            == 1
        )
        assert (
            "key=invented_citation reason=citation_identity" in capsys.readouterr().out
        )
        assert not output.exists()
        assert _tree(declarations[0]) == before
        return
    assert (
        _module().main(
            [str(declarations[0]), str(output), "--registry", str(declarations[1])]
        )
        == 1
    )
    assert "result=refused:citation_identity" in capsys.readouterr().out
    assert not output.exists()
    assert _tree(declarations[0]) == before


def test_citation_writer_unverified(
    declarations: World,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    _stale_citation(declarations)
    command = _module()
    monkeypatch.setattr(command, "_write_citation", lambda *args: None, raising=False)
    before = _tree(declarations[0])
    output = tmp_path / "proposal.json"
    assert (
        command.main(
            [str(declarations[0]), str(output), "--registry", str(declarations[1])]
        )
        == 1
    )
    assert "result=refused:reissue_unverified" in capsys.readouterr().out
    assert _tree(declarations[0]) == before
    assert not output.exists()


@pytest.mark.parametrize("mode", ["write", "--check"])
@pytest.mark.parametrize("stamp", ["not-a-date", "2026-01-01T00:00:00"])
def test_citation_invalid_time(
    declarations: World, tmp_path: Path, mode: str, stamp: str
) -> None:
    _stale_citation(declarations, retrieved_utc=stamp)
    before = _tree(declarations[0])
    result = _run(
        declarations, "--check" if mode == "--check" else tmp_path / "proposal.json"
    )
    assert result.returncode == 2
    assert "unreadable=citation_invalid" in result.stdout
    assert "Traceback" not in result.stderr
    assert _tree(declarations[0]) == before
