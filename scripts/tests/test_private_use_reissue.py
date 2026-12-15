"""Decision 0135 reissue and selected-receipt check, on invented caches only.

The command runs by subprocess, so on a revision without it the red is the
assertion on its exit and output. The invented registry carries the eleven
listed keys with the registry value of the real case and two invented keys.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest
import yaml
from custodian.tests.singles_entries import tender_entry
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata import completeness as c
from eii_custodian.publicdata.fetch.receipts import sha256_hex, sidecar_for
from eii_custodian.publicdata.fetch.registry import Entry, load_registry
from eii_custodian.publicdata.fetch.snapshots import publish_snapshot, read_snapshot
from eii_custodian.publicdata.frame.build import read_cached

ROOT = Path(__file__).resolve().parents[2]
SCRIPT = ROOT / "scripts" / "private_use_reissue.py"
MARKER = "private_personal_use_not_assessed"
LISTED_KEYS = (
    "gis_address",
    "gis_context",
    "gis_land_price",
    "gis_landmarks",
    "gis_locator",
    "gis_parcels",
    "gis_phcc",
    "gis_poi_comm",
    "gis_rail",
    "gis_zoning",
    "price_ext/producer-price-index-ppi",
)
TWELFTH = "invented_twelfth_source"
OUTSIDE = "invented_outside_source"
STAMP = "2026-11-17T00:00:00Z"


def _registry_row(key: str) -> dict[str, object]:
    return {
        "refetch": {"value": "none", "reason": "frequency_unconfirmed"},
        "key": key,
        "source_id": key.split("/", 1)[0],
        "slug": "",
        "kind": "https_file",
        "title_en": "Invented layer",
        "publisher": "Invented publisher",
        "licence_id": "not_stated",
        "licence_basis": "owner_decision",
        "decision_record": "0026",
        "fetch_host": "example.org",
        "url": "https://example.org/" + key,
        "terms_url": "https://example.org/terms",
        "terms_words": "Invented terms",
        "terms_read_on": "2026-11-17",
        "landing_url": "https://example.org/landing",
        "nightly_live_fetch": False,
        "public_splits": [],
        "commit_allowed": False,
        "release_tables": ["pub_invented"],
        "caveat_keys": [],
        "columns": [],
        "reconciliation": "none",
        "skip_reason": "",
        "extension": "json",
    }


@pytest.fixture
def world(tmp_path: Path) -> tuple[Path, Path, dict[str, Entry]]:
    registry = tmp_path / "registry.yaml"
    rows = [_registry_row(key) for key in (*LISTED_KEYS, TWELFTH, OUTSIDE)]
    registry.write_text(yaml.safe_dump({"sources": rows}, allow_unicode=True))
    entries = {entry.key: entry for entry in load_registry(registry)}
    cache = tmp_path / "cache"
    cache.mkdir()
    return cache, registry, entries


def _receipt(entry: Entry, digest: str, nbytes: int) -> dict[str, object]:
    """The complete sidecar before any historical licence changes."""
    return sidecar_for(
        entry,
        digest=digest,
        nbytes=nbytes,
        fetch_url=entry.url,
        fetch_host=entry.fetch_host,
        retrieved_utc=STAMP,
        publisher=entry.publisher,
        source_modified="",
        row_count=None,
        terms_sha256="b" * 64,
    )


def _original(entry: Entry, body: bytes, **changes: object) -> dict[str, object]:
    """The held shape: the registry licence of its day ('') and no new field."""
    side = _receipt(entry, sha256_hex(body), len(body))
    side.pop("registry_licence_id", None)
    side["licence_id"] = ""
    side.update(changes)
    return side


def _hold(cache: Path, key: str, side: dict[str, object], body: bytes) -> str:
    digest = sha256_hex(body)
    publish_snapshot(cache / key, "json", body, side, identity=digest)
    pins = cache / "snapshot_pins.json"
    selected = json.loads(pins.read_text()) if pins.exists() else {}
    selected[key] = digest
    pins.write_text(json.dumps(selected, sort_keys=True))
    return digest


def _run(*args: object) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(SCRIPT), *(str(arg) for arg in args)],
        capture_output=True,
        text=True,
        cwd=ROOT,
        check=False,
    )


def _tree(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _held_case(world: tuple[Path, Path, dict[str, Entry]]) -> tuple[str, bytes]:
    cache, _, entries = world
    body = b'{"invented": "parcels"}'
    old = _hold(cache, "gis_parcels", _original(entries["gis_parcels"], body), body)
    return old, body


# t2 (behaviour): one original-format listed receipt is reissued, end to end.
def test_t2_reissue_publishes_one_private_receipt_and_proposes_one_pin(
    tmp_path: Path, world: tuple[Path, Path, dict[str, Entry]]
) -> None:
    cache, registry, entries = world
    entry = entries["gis_parcels"]
    old, body = _held_case(world)
    held = read_snapshot(cache / entry.key, old)
    assert held.sidecar["licence_id"] == "" and entry.licence_id == "not_stated"
    old_files = {
        "receipt": held.receipt_path.read_bytes(),
        "index": (cache / entry.key / "index" / f"{old}.json").read_bytes(),
        "body": held.path.read_bytes(),
        "pins": (cache / "snapshot_pins.json").read_bytes(),
    }
    out = tmp_path / "proposal.json"
    result = _run(cache, out, "--registry", registry)
    assert (result.returncode, result.stderr) == (0, "")
    assert "key=gis_parcels result=reissued" in result.stdout
    assert "key=gis_rail result=not_selected" in result.stdout
    proposal = json.loads(out.read_text())
    new = proposal["pins"]["gis_parcels"]
    assert new != old
    assert proposal["pins"] == {"gis_parcels": new}
    [record] = proposal["migration"]
    assert {k: record[k] for k in ("key", "old_identity", "new_identity")} == {
        "key": "gis_parcels",
        "old_identity": old,
        "new_identity": new,
    }
    assert record["utc"].endswith("Z")
    issued = read_snapshot(cache / entry.key, new)
    assert issued.sidecar["licence_id"] == MARKER
    assert issued.sidecar["registry_licence_id"] == "not_stated"
    kept = {k: v for k, v in issued.sidecar.items() if k != "registry_licence_id"}
    assert kept == dict(held.sidecar, licence_id=MARKER)
    assert issued.path == held.path and issued.body == body
    assert new == hashlib.sha256(issued.receipt_path.read_bytes()).hexdigest()
    assert old_files == {
        "receipt": held.receipt_path.read_bytes(),
        "index": (cache / entry.key / "index" / f"{old}.json").read_bytes(),
        "body": held.path.read_bytes(),
        "pins": (cache / "snapshot_pins.json").read_bytes(),
    }
    # The lead installs the proposal by hand; both readers then accept it.
    (cache / "snapshot_pins.json").write_text(json.dumps(proposal["pins"]))
    payload, receipt = read_cached(cache, entry, digest=new)
    assert payload == {"invented": "parcels"}
    assert c.receipt_disagreement(entry, receipt) == ""
    before = _tree(cache)
    again = _run(cache, tmp_path / "second.json", "--registry", registry)
    assert (again.returncode, again.stderr) == (0, "")
    assert "key=gis_parcels result=already" in again.stdout
    assert json.loads((tmp_path / "second.json").read_text())["migration"] == []
    assert _tree(cache) == before


def test_reissue_refuses_an_existing_or_in_cache_output(
    tmp_path: Path, world: tuple[Path, Path, dict[str, Entry]]
) -> None:
    cache, registry, _ = world
    _held_case(world)
    before = _tree(cache)
    existing = tmp_path / "taken.json"
    existing.write_text("{}")
    for output, reason in (
        (existing, "output_exists"),
        (cache / "proposal.json", "output_in_cache"),
    ):
        result = _run(cache, output, "--registry", registry)
        assert (result.returncode, result.stdout.strip()) == (2, f"refused={reason}")
    assert existing.read_text() == "{}"
    assert _tree(cache) == before


# t3 (behaviour): only the current selection is admitted.
def test_t3_check_reads_only_the_current_selection(
    tmp_path: Path, world: tuple[Path, Path, dict[str, Entry]]
) -> None:
    cache, registry, _ = world
    old, _ = _held_case(world)
    pins = cache / "snapshot_pins.json"
    original_pins = pins.read_bytes()
    out = tmp_path / "proposal.json"
    assert _run(cache, out, "--registry", registry).returncode == 0
    pins.write_text(json.dumps(json.loads(out.read_text())["pins"]))
    registry.write_text(yaml.safe_dump({"sources": [_registry_row("gis_parcels")]}))
    control = _run(cache, "--check", "--registry", registry)
    assert (control.returncode, control.stderr) == (0, "")
    assert "checked=1 passed=1 refused=0 unreadable=0" in control.stdout
    pins.write_bytes(original_pins)
    restored = _run(cache, "--check", "--registry", registry)
    assert restored.returncode == 1
    assert "key=gis_parcels refused=receipt licence_id mismatch" in restored.stdout
    pins.write_text(json.dumps({"gis_parcels": "f" * 64}))
    missing = _run(cache, "--check", "--registry", registry)
    assert missing.returncode == 2
    assert "key=gis_parcels unreadable=snapshot_index_invalid" in missing.stdout
    pins.write_text(json.dumps({"invented_unknown_key": old}))
    unknown = _run(cache, "--check", "--registry", registry)
    assert unknown.returncode == 2
    assert "key=invented_unknown_key unreadable=unknown_key" in unknown.stdout


def test_t3_check_refuses_the_marker_on_a_twelfth_key(
    tmp_path: Path, world: tuple[Path, Path, dict[str, Entry]]
) -> None:
    cache, registry, entries = world
    body = b'{"invented": "twelfth"}'
    side = _original(
        entries[TWELFTH], body, licence_id=MARKER, registry_licence_id="not_stated"
    )
    _hold(cache, TWELFTH, side, body)
    registry.write_text(yaml.safe_dump({"sources": [_registry_row(TWELFTH)]}))
    result = _run(cache, "--check", "--registry", registry)
    assert result.returncode == 1
    assert f"key={TWELFTH} refused=receipt licence_id mismatch" in result.stdout


# t7 (behaviour): a disagreeing listed receipt is refused; an unlisted key is
# never reissued, even with an empty licence against a stated registry value.
def test_t7_reissue_refuses_a_listed_receipt_with_another_source_id(
    tmp_path: Path, world: tuple[Path, Path, dict[str, Entry]]
) -> None:
    cache, registry, entries = world
    _held_case(world)
    body = b'{"invented": "rail"}'
    side = _original(entries["gis_rail"], body, source_id="invented_other_source")
    _hold(cache, "gis_rail", side, body)
    before = _tree(cache)
    out = tmp_path / "proposal.json"
    result = _run(cache, out, "--registry", registry)
    assert result.returncode == 1
    assert "key=gis_rail result=refused:receipt source_id mismatch" in result.stdout
    assert not out.exists()
    assert _tree(cache) == before


def test_t7_reissue_never_touches_an_unlisted_key(
    tmp_path: Path, world: tuple[Path, Path, dict[str, Entry]]
) -> None:
    cache, registry, entries = world
    old, _ = _held_case(world)
    body = b'{"invented": "outside"}'
    outside = _hold(cache, OUTSIDE, _original(entries[OUTSIDE], body), body)
    outside_files = _tree(cache / OUTSIDE)
    out = tmp_path / "proposal.json"
    result = _run(cache, out, "--registry", registry)
    assert (result.returncode, result.stderr) == (0, "")
    assert OUTSIDE not in result.stdout
    proposal = json.loads(out.read_text())
    assert proposal["pins"][OUTSIDE] == outside
    assert proposal["pins"]["gis_parcels"] != old
    assert [record["key"] for record in proposal["migration"]] == ["gis_parcels"]
    assert _tree(cache / OUTSIDE) == outside_files


# Each other refusal branch of the command, one input changed at a time.
def test_reissue_unreadable_selection_exits_2_and_publishes_nothing(
    tmp_path: Path, world: tuple[Path, Path, dict[str, Entry]]
) -> None:
    cache, registry, _ = world
    _held_case(world)
    (cache / "snapshot_pins.json").write_text(json.dumps({"gis_parcels": "e" * 64}))
    before = _tree(cache)
    out = tmp_path / "proposal.json"
    result = _run(cache, out, "--registry", registry)
    assert result.returncode == 2
    assert "key=gis_parcels result=unreadable:snapshot_index_invalid" in result.stdout
    assert not out.exists()
    assert _tree(cache) == before


def test_reissue_refuses_a_registry_without_a_listed_key(
    tmp_path: Path, world: tuple[Path, Path, dict[str, Entry]]
) -> None:
    cache, _, _ = world
    _held_case(world)
    short = tmp_path / "short.yaml"
    rows = [_registry_row(key) for key in LISTED_KEYS if key != "gis_zoning"]
    short.write_text(yaml.safe_dump({"sources": rows}, allow_unicode=True))
    out = tmp_path / "proposal.json"
    result = _run(cache, out, "--registry", short)
    assert result.returncode == 2
    assert "key=gis_zoning result=unregistered" in result.stdout
    assert not out.exists()


def test_reissue_refuses_a_held_licence_that_is_not_text(
    tmp_path: Path, world: tuple[Path, Path, dict[str, Entry]]
) -> None:
    cache, registry, entries = world
    body = b'{"invented": "context"}'
    _hold(
        cache,
        "gis_context",
        _original(entries["gis_context"], body, licence_id=0),
        body,
    )
    out = tmp_path / "proposal.json"
    result = _run(cache, out, "--registry", registry)
    assert result.returncode == 1
    assert "key=gis_context result=refused:receipt licence_id mismatch" in result.stdout
    assert not out.exists()


@pytest.mark.parametrize(
    "side_change,reason",
    [
        ({"registry_licence_id": "Invented drifted"}, "registry_licence_id"),
        (
            {"licence_id": "not_stated", "registry_licence_id": "not_stated"},
            "licence_id",
        ),
    ],
    ids=["marker_wrong_field", "field_without_marker"],
)
def test_reissue_refuses_a_broken_private_format(
    tmp_path: Path,
    world: tuple[Path, Path, dict[str, Entry]],
    side_change: dict[str, object],
    reason: str,
) -> None:
    cache, registry, entries = world
    body = b'{"invented": "phcc"}'
    side = _original(entries["gis_phcc"], body, licence_id=MARKER)
    side["registry_licence_id"] = "not_stated"
    side.update(side_change)
    _hold(cache, "gis_phcc", side, body)
    out = tmp_path / "proposal.json"
    result = _run(cache, out, "--registry", registry)
    assert result.returncode == 1
    assert f"key=gis_phcc result=refused:receipt {reason} mismatch" in result.stdout
    assert not out.exists()


def test_check_refuses_an_unreadable_pins_file(
    world: tuple[Path, Path, dict[str, Entry]],
) -> None:
    cache, registry, _ = world
    (cache / "snapshot_pins.json").write_text(json.dumps({"gis_parcels": "short"}))
    result = _run(cache, "--check", "--registry", registry)
    assert result.returncode == 2
    assert result.stdout.strip() == "selections unreadable=snapshot_selection_invalid"


def test_reissue_refuses_an_unreadable_pins_file(
    tmp_path: Path, world: tuple[Path, Path, dict[str, Entry]]
) -> None:
    cache, registry, _ = world
    (cache / "snapshot_pins.json").write_text(json.dumps({"gis_parcels": "short"}))
    out = tmp_path / "proposal.json"
    result = _run(cache, out, "--registry", registry)
    assert result.returncode == 2
    assert result.stdout.strip() == "selections unreadable=snapshot_selection_invalid"
    assert not out.exists()


def test_check_skips_selections_the_assembly_reads_elsewhere(
    world: tuple[Path, Path, dict[str, Entry]], capsys: pytest.CaptureFixture[str]
) -> None:
    from dataclasses import replace

    import private_use_reissue as command

    cache, _, entries = world
    template = entries[OUTSIDE]
    rows = [
        replace(template, key=key, source_id=key)
        for key in ("places_ovt", "cepii_baci", "fdi_projects")
    ]
    rows[-1] = replace(rows[-1], skip_reason="invented")
    rows.append(replace(template, key="invented_skipped", skip_reason="invented"))
    rows.append(replace(template, key="invented_citation", kind="citation_only"))
    pins = {row.key: "d" * 64 for row in rows if row.key != "fdi_projects"}
    pins["fdi_projects/evidence"] = "d" * 64
    (cache / "snapshot_pins.json").write_text(json.dumps(pins))
    assert command.check(cache, rows) == 0
    assert capsys.readouterr().out.strip() == (
        "selection_sha256="
        + hashlib.sha256((cache / "snapshot_pins.json").read_bytes()).hexdigest()
        + "\nchecked=0 passed=0 refused=0 unreadable=0 skipped=5 missing=0"
    )


def test_registry_refusal_exits_2_without_a_traceback(
    tmp_path: Path, world: tuple[Path, Path, dict[str, Entry]]
) -> None:
    cache, _, _ = world
    broken = tmp_path / "broken.yaml"
    broken.write_text("sources: []\n")
    result = _run(cache, "--check", "--registry", broken)
    assert (result.returncode, result.stdout.strip(), result.stderr) == (
        2,
        "refused=registry_invalid",
        "",
    )


# u1-u4: lead probes, with specific refusal reasons.
def test_u1_absent_pins_refuses(world: tuple[Path, Path, dict[str, Entry]]) -> None:
    cache, registry, _ = world
    result = _run(cache, "--check", "--registry", registry)
    assert (result.returncode, result.stdout.strip()) == (
        2,
        "selections unreadable=selection_absent",
    )


def test_u2_empty_pins_refuses(world: tuple[Path, Path, dict[str, Entry]]) -> None:
    cache, registry, _ = world
    (cache / "snapshot_pins.json").write_text("{}")
    result = _run(cache, "--check", "--registry", registry)
    assert (result.returncode, result.stdout.strip()) == (
        2,
        "selections unreadable=selection_empty",
    )


def _valid_hold(cache: Path, entry: Entry) -> str:
    body = b'{"invented": "parcels"}'
    return _hold(
        cache, entry.key, _original(entry, body, licence_id=entry.licence_id), body
    )


def test_u3_missing_mandatory_pin_refuses(
    world: tuple[Path, Path, dict[str, Entry]],
) -> None:
    cache, registry, entries = world
    _valid_hold(cache, entries["gis_parcels"])
    result = _run(cache, "--check", "--registry", registry)
    assert result.returncode == 2
    for key in entries.keys() - {"gis_parcels"}:
        assert f"key={key} unreadable=selection_missing" in result.stdout
    assert "missing=12" in result.stdout


def test_u4_check_streams_each_body_once(
    world: tuple[Path, Path, dict[str, Entry]], monkeypatch: pytest.MonkeyPatch
) -> None:
    import private_use_reissue as command
    from eii_custodian.publicdata.fetch import snapshots
    from eii_custodian.publicdata.fetch.bounded import file_hash

    cache, _, entries = world
    entry = entries["gis_parcels"]
    digest = _valid_hold(cache, entry)
    payloads = {
        p.resolve()
        for p in (cache / entry.key).rglob(digest + ".json")
        if "index" not in p.parts and "checks" not in p.parts
    }
    assert len(payloads) == 1
    hashed: list[Path] = []
    read: list[Path] = []
    real_hash, real_read = file_hash, Path.read_bytes

    def tracked_hash(path: Path) -> str:
        hashed.append(path.resolve())
        return real_hash(path)

    def tracked_read(path: Path) -> bytes:
        read.append(path.resolve())
        return real_read(path)

    monkeypatch.setattr(snapshots, "file_hash", tracked_hash)
    monkeypatch.setattr(Path, "read_bytes", tracked_read)
    command.check(cache, [entry])
    assert [p for p in read if p in payloads] == []
    assert len([p for p in hashed if p in payloads]) == 1
    assert read.count((cache / "snapshot_pins.json").resolve()) == 1


def test_u5_expected_selection_hash(
    world: tuple[Path, Path, dict[str, Entry]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import private_use_reissue as command

    cache, registry, entries = world
    entry = entries["gis_parcels"]
    _valid_hold(cache, entry)
    registry.write_text(yaml.safe_dump({"sources": [_registry_row(entry.key)]}))
    digest = hashlib.sha256((cache / "snapshot_pins.json").read_bytes()).hexdigest()
    control = _run(
        cache, "--check", "--registry", registry, "--expect-selection-sha256", digest
    )
    assert (control.returncode, control.stderr) == (0, "")
    assert f"selection_sha256={digest}" in control.stdout
    from eii_custodian.publicdata.fetch.snapshots import Snapshot, read_snapshot

    calls: list[tuple[Path, str]] = []

    def tracked(directory: Path, identity: str) -> Snapshot:
        calls.append((directory, identity))
        return read_snapshot(directory, identity)

    monkeypatch.setattr(command, "read_snapshot", tracked)
    assert (
        command.main(
            [
                str(cache),
                "--check",
                "--registry",
                str(registry),
                "--expect-selection-sha256",
                "f" * 64,
            ]
        )
        == 2
    )
    assert capsys.readouterr().out == "selections unreadable=selection_not_intended\n"
    assert calls == []
    misuse = _run(
        cache,
        cache.parent / "proposal.json",
        "--registry",
        registry,
        "--expect-selection-sha256",
        "f" * 64,
    )
    assert misuse.returncode == 2
    assert "--expect-selection-sha256 requires --check" in misuse.stderr
    assert misuse.stdout == ""


def test_u6_only_named_missing_selection_exemptions(
    world: tuple[Path, Path, dict[str, Entry]], capsys: pytest.CaptureFixture[str]
) -> None:
    from dataclasses import replace

    import private_use_reissue as command

    cache, _, entries = world
    entry = entries["gis_parcels"]
    _valid_hold(cache, entry)
    tender = tender_entry()
    company = replace(
        entry, key="company_web", source_id="company_web", kind="company_web"
    )
    ordinary = entries[OUTSIDE]
    assert command.check(cache, [entry, tender, company]) == 0
    assert "selection_missing" not in capsys.readouterr().out
    assert command.check(cache, [entry, tender, company, ordinary]) == 2
    out = capsys.readouterr().out
    assert f"key={OUTSIDE} unreadable=selection_missing" in out
    assert "missing=1" in out


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        (b"{", "snapshot_index_invalid"),
        (b"[]", "snapshot_index_invalid"),
        (b'{"SYN-selection": null}', "snapshot_selection_invalid"),
    ],
)
def test_check_rejects_malformed_selection_before_snapshots(
    world: tuple[Path, Path, dict[str, Entry]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    body: bytes,
    reason: str,
) -> None:
    import private_use_reissue as command

    cache, _, entries = world
    for entry in entries.values():
        _valid_hold(cache, entry)
    assert command.check(cache, tuple(entries.values())) == 0
    capsys.readouterr()
    (cache / "snapshot_pins.json").write_bytes(body)

    def unexpected_snapshot(directory: Path, identity: str) -> None:
        pytest.fail("invalid selection reached snapshot reader")

    monkeypatch.setattr(command, "read_snapshot", unexpected_snapshot)
    assert command.check(cache, tuple(entries.values())) == 2
    assert capsys.readouterr().out == f"selections unreadable={reason}\n"


@settings(deadline=None)
@given(
    st.dictionaries(
        st.sampled_from(("SYN-selection-a", "SYN-selection-b", "SYN-selection-c")),
        st.one_of(
            st.binary(min_size=32, max_size=32).map(bytes.hex),
            st.none(),
            st.integers(),
            st.text(max_size=70),
        ),
        min_size=1,
    )
)
def test_selection_parser_matches_reviewed_selection_oracle(
    pins: dict[str, object],
) -> None:
    from contextlib import redirect_stdout
    from dataclasses import replace
    from io import StringIO
    from tempfile import TemporaryDirectory

    import private_use_reissue as command
    from eii_custodian.publicdata.fetch.snapshots import (
        SnapshotError,
        reviewed_selections,
    )

    with TemporaryDirectory() as folder:
        cache = Path(folder)
        registry = cache / "registry.yaml"
        registry.write_text(
            yaml.safe_dump({"sources": [_registry_row(k) for k in pins]})
        )
        rows = [replace(e, skip_reason="invented") for e in load_registry(registry)]
        (cache / "snapshot_pins.json").write_bytes(json.dumps(pins, indent=2).encode())
        try:
            selected = reviewed_selections(cache)
        except SnapshotError as error:
            expected_reason = str(error)
        else:
            expected_reason = ""
            assert selected == pins
        output = StringIO()
        with redirect_stdout(output):
            status = command.check(cache, rows)
        if expected_reason:
            assert status == 2
            assert output.getvalue() == f"selections unreadable={expected_reason}\n"
        else:
            assert status == 0
            assert output.getvalue().splitlines()[-1] == (
                f"checked=0 passed=0 refused=0 unreadable=0 skipped={len(pins)}"
                + (" missing=0" if "missing=" in output.getvalue() else "")
            )


def test_u8_own_run_missing_pin_needs_pending_confirmation(
    world: tuple[Path, Path, dict[str, Entry]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    cache, registry, entries = world
    _valid_hold(cache, entries["gis_parcels"])
    committed = yaml.safe_load(
        (ROOT / "custodian/publicdata/sources.yaml").read_text()
    )["sources"]
    tender = next(row for row in committed if row["key"] == "tenders_pub")
    rows = [_registry_row("gis_parcels"), dict(tender, terms_read_on="2026-11-01")]
    registry.write_text(yaml.safe_dump({"sources": rows}))
    # Observe subprocess opens, including failed opens, for the missing entry.
    probe = tmp_path / "probe"
    probe.mkdir()
    reads = tmp_path / "tender-reads"
    (probe / "sitecustomize.py").write_text(
        "import sys\n"
        "def audit(event, args):\n"
        "    if event == 'open' and 'tenders_pub' in str(args[0]):\n"
        f"        with open({str(reads)!r}, 'a') as stream: stream.write('read\\n')\n"
        "sys.addaudithook(audit)\n"
    )
    import os

    monkeypatch.setenv(
        "PYTHONPATH", str(probe) + os.pathsep + os.environ.get("PYTHONPATH", "")
    )
    result = _run(cache, "--check", "--registry", registry)
    assert result.returncode == 2
    assert "key=tenders_pub unreadable=selection_missing" in result.stdout
    assert "missing=1" in result.stdout
    assert not reads.exists()
    rows[-1] = tender
    registry.write_text(yaml.safe_dump({"sources": rows}))
    control = _run(cache, "--check", "--registry", registry)
    assert (control.returncode, control.stderr) == (0, "")
    assert "selection_missing" not in control.stdout
    assert not reads.exists()


def test_u9_invalid_confirmation_refuses_before_snapshots(
    world: tuple[Path, Path, dict[str, Entry]],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import private_use_reissue as command
    from eii_custodian.publicdata.fetch import snapshots
    from eii_custodian.publicdata.fetch.bounded import file_hash

    cache, _, entries = world
    entry = entries["gis_parcels"]
    _valid_hold(cache, entry)
    invalid = tmp_path / "invalid-confirmation.yaml"
    invalid.write_text("{}")
    hashed: list[Path] = []
    real_hash = file_hash

    def tracked_hash(path: Path) -> str:
        hashed.append(path)
        return real_hash(path)

    monkeypatch.setattr(snapshots, "file_hash", tracked_hash)
    assert command.check(cache, [entry, tender_entry()], confirmation_file=invalid) == 2
    assert "selections unreadable=confirmation_invalid\n" in capsys.readouterr().out
    assert hashed == []
    # Pins-first: confirmation must not mask a bad intended-selection hash.
    assert (
        command.check(
            cache, [entry, tender_entry()], "f" * 64, confirmation_file=invalid
        )
        == 2
    )
    assert capsys.readouterr().out == "selections unreadable=selection_not_intended\n"
    assert hashed == []

    def unexpected_confirmation(path: Path) -> None:
        pytest.fail("registry without own-run entry loaded confirmation")

    monkeypatch.setattr(command, "load_confirmation", unexpected_confirmation)
    assert command.check(cache, [entry], confirmation_file=invalid) == 0
    assert len(hashed) == 2  # The receipt and payload are each hashed once.


@pytest.mark.parametrize(
    ("key", "source", "change", "evidence", "reason"),
    [
        ("places_ovt", "places_ovt", "missing", False, "selection_missing"),
        ("places_fsq/copy", "places_fsq", "missing", False, "selection_missing"),
        ("bldg_ovt", "bldg_ovt", "missing", False, "selection_missing"),
        ("SYN-native", "cepii_baci", "missing", False, "selection_missing"),
        ("SYN-fdi", "fdi_projects", "selected", True, "selection_missing"),
        ("SYN-pages", "investqa_pages", "selected", True, "selection_missing"),
        ("places_ovt", "fdi_projects", "selected", True, "selection_missing"),
        ("tenders_pub", "tenders_pub", "kind", False, "snapshot_selection_invalid"),
        ("tenders_pub", "tenders_pub", "skip", False, "snapshot_selection_invalid"),
    ],
)
def test_b2j_admission_before_snapshot(
    world: tuple[Path, Path, dict[str, Entry]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    key: str,
    source: str,
    change: str,
    evidence: bool,
    reason: str,
) -> None:
    """Each refusal changes one admission input; every other selected receipt is valid."""
    from dataclasses import replace

    import private_use_reissue as command

    cache, _, entries = world
    ordinary = entries[OUTSIDE]
    _valid_hold(cache, ordinary)
    target = replace(ordinary, key=key, source_id=source)
    if change == "skip":
        target = replace(target, kind="paged_cards", skip_reason="invented")
    if change != "missing":
        _valid_hold(cache, target)
    from eii_custodian.publicdata.fetch.snapshots import Snapshot

    real_read = read_snapshot
    reads: list[Path] = []

    def tracked(directory: Path, identity: str) -> Snapshot:
        assert directory.name == ordinary.key, "refused entry reached snapshot reader"
        reads.append(directory)
        return real_read(directory, identity)

    monkeypatch.setattr(command, "read_snapshot", tracked)
    assert command.check(cache, [ordinary, target]) == 2
    output = capsys.readouterr().out
    failed_key = key + "/evidence" if evidence else key
    assert f"key={failed_key} unreadable={reason}\n" in output
    assert output.splitlines()[-1] == (
        "checked=1 passed=1 refused=0 unreadable=1 skipped=0 "
        + ("missing=0" if source == "tenders_pub" else "missing=1")
    )
    assert reads == [cache / ordinary.key]


@pytest.mark.parametrize("source", ["fdi_projects", "investqa_pages"])
def test_b2j_investment_evidence_control(
    world: tuple[Path, Path, dict[str, Entry]],
    capsys: pytest.CaptureFixture[str],
    source: str,
) -> None:
    from dataclasses import replace

    import private_use_reissue as command

    cache, _, entries = world
    entry = replace(entries[OUTSIDE], source_id=source)
    identity = _valid_hold(cache, entry)
    pins = {entry.key: identity, entry.key + "/evidence": "e" * 64}
    (cache / "snapshot_pins.json").write_text(json.dumps(pins))
    assert command.check(cache, [entry]) == 0
    assert capsys.readouterr().out.splitlines()[-1] == (
        "checked=1 passed=1 refused=0 unreadable=0 skipped=1 missing=0"
    )


def test_b2j_reissue_unverified_in_process(
    world: tuple[Path, Path, dict[str, Entry]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A differing publication hash alone refuses before OUTPUT is created."""
    from dataclasses import replace

    import private_use_reissue as command

    cache, _, entries = world
    _held_case(world)
    from eii_custodian.publicdata.fetch.snapshots import Snapshot

    def changed(
        directory: Path,
        extension: str,
        body: bytes,
        sidecar: dict[str, object],
        *,
        identity: str | None = None,
    ) -> Snapshot:
        return replace(
            publish_snapshot(directory, extension, body, sidecar, identity=identity),
            sha256="f" * 64,
        )

    monkeypatch.setattr(command, "publish_snapshot", changed)
    output = cache.parent / "proposal.json"
    assert command.reissue(cache, list(entries.values()), output) == 1
    assert (
        "key=gis_parcels result=refused:reissue_unverified\n" in capsys.readouterr().out
    )
    assert not output.exists()


@pytest.mark.parametrize(
    ("key", "source", "kind", "skip", "mode", "assembly_reason", "cli_reason"),
    [
        (
            key,
            source,
            "https_file",
            "",
            mode,
            "snapshot_selection_invalid" if mode == "missing" else "",
            "selection_missing" if mode == "missing" else "",
        )
        for key, source in (
            ("places_ovt", "places_ovt"),
            ("places_fsq/copy", "places_fsq"),
            ("bldg_ovt", "bldg_ovt"),
            ("SYN-native", "cepii_baci"),
            ("SYN-ordinary", "SYN-ordinary"),
        )
        for mode in ("missing", "selected")
    ]
    + [
        (
            "SYN-invest",
            source,
            "https_file",
            "",
            mode,
            "assembly_investment_review_missing" if mode == "selected" else "",
            "selection_missing" if mode == "selected" else "",
        )
        for source in ("fdi_projects", "investqa_pages")
        for mode in ("selected", "evidence")
    ]
    + [
        (
            "places_ovt",
            "fdi_projects",
            "https_file",
            "",
            "selected",
            "assembly_investment_review_missing",
            "selection_missing",
        ),
        ("places_ovt", "fdi_projects", "https_file", "", "evidence", "", ""),
    ]
    + [
        (
            "tenders_pub",
            "tenders_pub",
            "https_file",
            "",
            "selected",
            "snapshot_selection_invalid",
            "snapshot_selection_invalid",
        ),
        (
            "tenders_pub",
            "tenders_pub",
            "paged_cards",
            "invented",
            "selected",
            "snapshot_selection_invalid",
            "snapshot_selection_invalid",
        ),
        ("SYN-skip", "SYN-skip", "https_file", "invented", "missing", "", ""),
        ("SYN-skip", "SYN-skip", "https_file", "invented", "selected", "", ""),
        ("SYN-best", "SYN-best", "besttime", "", "missing", "", ""),
        ("SYN-best", "SYN-best", "besttime", "", "selected", "", ""),
        ("company_web", "company_web", "company_web", "", "missing", "", ""),
        (
            "company_web",
            "company_web",
            "company_web",
            "",
            "selected",
            "snapshot_selection_invalid",
            "unknown_key",
        ),
        # fetch/registry.py _entry refuses this mixed declaration before the command.
        (
            "company_web",
            "fdi_projects",
            "company_web",
            "",
            "evidence",
            "snapshot_selection_invalid",
            "unknown_key",
        ),
        (
            "SYN-unknown",
            "SYN-unknown",
            "https_file",
            "",
            "unknown",
            "snapshot_selection_invalid",
            "unknown_key",
        ),
        (
            "SYN-empty",
            "SYN-empty",
            "https_file",
            "",
            "empty",
            "snapshot_selection_invalid",
            "selection_empty",
        ),
    ],
)
def test_b2j_real_assembly_admission_parity(
    world: tuple[Path, Path, dict[str, Entry]],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    key: str,
    source: str,
    kind: str,
    skip: str,
    mode: str,
    assembly_reason: str,
    cli_reason: str,
) -> None:
    """Bind the real predicate using fetch/build.py:757's company_web filter (b2i).
    Stubs past admission: read_native, read_snapshot, _fsq_manifest, read_investment,
    check_receipt_fields, completion_evidence; Production.record runs after admission.
    Retained u6/u8/u9 bind the separate own-run confirmation reader.
    Use the full invented writer sidecar so the real licence check runs too.
    """
    from dataclasses import replace

    import private_use_reissue as command
    from eii_custodian.publicdata import assembly_adapters as adapters
    from eii_custodian.publicdata import assembly_native as native
    from eii_custodian.publicdata import confirm_s2_t13 as confirmation
    from eii_custodian.publicdata.assembly import AssemblyError
    from eii_custodian.publicdata.fetch.snapshots import Snapshot

    cache, _, entries = world
    ordinary = entries[OUTSIDE]
    target = replace(ordinary, key=key, source_id=source, kind=kind, skip_reason=skip)
    rows = [ordinary, target]
    pins = {ordinary.key: "d" * 64}
    if mode in {"selected", "evidence", "unknown"}:
        pins[key] = "d" * 64
    if mode == "evidence":
        pins[key + "/evidence"] = "e" * 64
    if mode == "unknown":
        rows = [ordinary]
    if mode == "empty":
        pins = {}
    (cache / "snapshot_pins.json").write_text(json.dumps(pins))

    def snapshot(directory: Path, identity: str) -> Snapshot:
        stored = directory.relative_to(cache).as_posix()
        row = next(e for e in rows if stored in {e.key, e.key + "/listing"})
        return Snapshot(
            directory / "receipt",
            directory / "body",
            identity,
            _receipt(replace(row, key=stored), identity, 3),
        )

    monkeypatch.setattr(command, "read_snapshot", snapshot)
    monkeypatch.setattr(command, "check_receipt_fields", lambda *args: None)
    monkeypatch.setattr(adapters, "read_snapshot", snapshot)
    monkeypatch.setattr(
        adapters,
        "_fsq_manifest",
        lambda root, k, identity: (snapshot(root / k, identity), None),
    )
    monkeypatch.setattr(native, "read_native", lambda *args: None)
    monkeypatch.setattr(native, "read_investment", lambda *args: None)
    monkeypatch.setattr(confirmation, "completion_evidence", lambda *args: None)
    monkeypatch.setattr(adapters.Production, "record", lambda self, phase, value: value)
    production = object.__new__(adapters.Production)
    production.entries = tuple(e for e in rows if e.kind != "company_web")
    production.cache = cache
    production.review = cache.parent
    production.receipts = {}
    production.selection_reads = {}
    production.clock = lambda: ""
    production.tables = {}
    if assembly_reason:
        with pytest.raises(AssemblyError, match="^" + assembly_reason + "$") as refusal:
            production.reviewed_selections()
        # The traceback pins the exact failing key/branch of the real predicate.
        frame = next(
            t.frame for t in refusal.traceback if t.name == "reviewed_selections"
        )
        if assembly_reason == "assembly_investment_review_missing" or mode == "missing":
            assert frame.f_locals["entry"].key == key
    else:
        production.reviewed_selections()
        assert production.selected == pins
    status = command.check(cache, rows)
    output = capsys.readouterr().out
    assert status == (2 if assembly_reason else 0)
    if cli_reason:
        failed_key = (
            key + "/evidence"
            if assembly_reason == "assembly_investment_review_missing"
            else key
        )
        expected = (
            "selections unreadable=selection_empty"
            if mode == "empty"
            else f"key={failed_key} unreadable={cli_reason}"
        )
        assert expected + "\n" in output
    else:
        assert "unreadable=0" in output


@pytest.mark.parametrize(
    ("key", "source", "change", "evidence", "reason"),
    [
        ("places_ovt", "places_ovt", "missing", False, "selection_missing"),
        ("places_fsq/copy", "places_fsq", "missing", False, "selection_missing"),
        ("bldg_ovt", "bldg_ovt", "missing", False, "selection_missing"),
        ("SYN-native", "cepii_baci", "missing", False, "selection_missing"),
        ("SYN-fdi", "fdi_projects", "selected", True, "selection_missing"),
        ("SYN-pages", "investqa_pages", "selected", True, "selection_missing"),
        ("places_ovt", "fdi_projects", "selected", True, "selection_missing"),
        ("tenders_pub", "tenders_pub", "kind", False, "snapshot_selection_invalid"),
        ("tenders_pub", "tenders_pub", "skip", False, "snapshot_selection_invalid"),
        (OUTSIDE, "fdi_projects", "control", True, ""),
        (OUTSIDE, "investqa_pages", "control", True, ""),
        ("company_web", "company_web", "company", False, "unknown_key"),
        ("company_web", "company_web", "company-stray-evidence", True, "unknown_key"),
        ("company_web", "fdi_projects", "mixed", False, "registry_invalid"),
    ],
)
def test_b2k_check_command_boundary(
    world: tuple[Path, Path, dict[str, Entry]],
    key: str,
    source: str,
    change: str,
    evidence: bool,
    reason: str,
) -> None:
    """Keep admission refusal status and messages intact through main's --check."""
    from copy import deepcopy
    from typing import cast

    from eii_custodian.publicdata.fetch.registry import read_yaml, registry_path

    cache, registry, _ = world
    document = cast(dict[str, list[dict[str, object]]], read_yaml(registry_path()))
    committed = {row["source_id"]: row for row in document["sources"]}
    target = deepcopy(committed[source])
    target["key"] = key
    target["skip_reason"] = ""
    if change == "kind":
        target["kind"] = "https_file"
    if change == "skip":
        target.update(kind="paged_cards", skip_reason="invented")
    if change == "mixed":
        target["kind"] = "company_web"
    disk_rows = [target] if change == "control" else [_registry_row(OUTSIDE), target]
    registry.write_text(yaml.safe_dump({"sources": disk_rows}))
    if change != "mixed":
        for entry in load_registry(registry):
            if entry.key == OUTSIDE or change not in {
                "missing",
                "company-stray-evidence",
            }:
                if change == "company" and entry.key == key:
                    body = b'{"invented": "company"}'
                    side = _original(
                        entry,
                        body,
                        licence_id=entry.licence_id,
                        fetch_url="https://example.org/invented",
                    )
                    _hold(cache, key, side, body)
                else:
                    _valid_hold(cache, entry)
        if evidence and change in {"control", "company-stray-evidence"}:
            pins = json.loads((cache / "snapshot_pins.json").read_text())
            pins[key + "/evidence"] = "e" * 64
            (cache / "snapshot_pins.json").write_text(json.dumps(pins))
    result = _run(cache, "--check", "--registry", registry)
    if change == "mixed":
        assert result.stdout == "refused=registry_invalid\n"
        assert result.returncode == 2
        assert result.stderr == ""
        return
    assert "refused=registry_invalid" not in result.stdout
    assert result.returncode == (0 if change == "control" else 2)
    assert result.stderr == ""
    if reason:
        failed_key = key + "/evidence" if evidence else key
        assert f"key={failed_key} unreadable={reason}\n" in result.stdout
    else:
        assert not any(
            " unreadable=" in line for line in result.stdout.splitlines()[:-1]
        )
    if change == "control":
        counts = "checked=1 passed=1 refused=0 unreadable=0 skipped=1 missing=0"
    elif change in {"company", "company-stray-evidence"}:
        counts = "checked=1 passed=1 refused=0 unreadable=1 skipped=0 missing=0"
    else:
        counts = "checked=1 passed=1 refused=0 unreadable=1 skipped=0 " + (
            "missing=0" if source == "tenders_pub" else "missing=1"
        )
    assert result.stdout.splitlines()[-1] == counts
