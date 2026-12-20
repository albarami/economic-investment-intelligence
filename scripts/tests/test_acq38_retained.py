"""Invented ACQ38 records with the tracked registry and page declaration shapes."""

from __future__ import annotations

import ast
import json
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

import pytest
import yaml
from hypothesis import given
from hypothesis import strategies as st

import acq38_retained as command
from eii_custodian.publicdata import release_profile
from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.assembly_adapters import Production
from eii_custodian.publicdata.fetch import page_records
from eii_custodian.publicdata.fetch.own_run import is_own_run_entry
from eii_custodian.publicdata.fetch.receipts import sha256_hex, sidecar_for
from eii_custodian.publicdata.fetch.registry import Entry, RegistryError, load_registry
from eii_custodian.publicdata.fetch.report import (
    citation_line,
    fail_line,
    pass_line,
    skip_line,
    terms_attempt_record,
)
from eii_custodian.publicdata.fetch.snapshots import (
    Snapshot,
    publish_snapshot,
    read_snapshot,
    reviewed_selections,
)
from eii_custodian.publicdata.investment_contracts import FetchAttempt

type Row = dict[str, Any]
STAMP = "2026-12-01T00:00:00Z"
PAGE = "landmark_wikiarquitectura"
AGE = "worldpop_qat_agesex"
TOTAL = "worldpop_qat_2020"
TRADE = "un_comtrade"
FDI = "fdi_projects"
ABSENT = "landmark_nabk_mast_climber_rental_qatar"
SYN = sha256_hex(b"SYN other digest")
ZERO = "0" * 64
# The historical ACQ38 world replays the page row as it was recorded before
# PR 445 marked it unavailable: PR 445's checked before-row fixture supplies
# the two fields that changed, so the live guard's refusal of a skipped row
# stays exercised elsewhere and is never relaxed here.
PAGE_BEFORE_FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "custodian/tests/fixtures"
    / "landmark_wikiarquitectura_museum_row_before_unavailable.yaml"
)
PAGE_BEFORE_FIXTURE_SHA256 = (
    "11c70dc73981c8b03f75e1b351eb2abc72f5d12975aa02f866915020ced2fef8"
)


def _write(path: Path, value: object) -> str:
    body = (json.dumps(value, sort_keys=True) + "\n").encode()
    path.write_bytes(body)
    return sha256_hex(body)


def _tree(root: Path) -> dict[str, bytes]:
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def _digest(key: str) -> str:
    return sha256_hex(b"SYN acquired " + key.encode())


@pytest.fixture(scope="session")
def catalog() -> tuple[Entry, ...]:
    # Full registry, including the two ordinary exclusions and the deferred units.
    return load_registry()


def _page_before() -> Row:
    body = PAGE_BEFORE_FIXTURE.read_bytes()
    assert sha256_hex(body) == PAGE_BEFORE_FIXTURE_SHA256
    rows = yaml.safe_load(body)
    assert isinstance(rows, list) and len(rows) == 1
    before = rows[0]
    assert isinstance(before, dict)
    assert before["source_id"] == PAGE and before["skip_reason"] == ""
    return before


def _invent(entries: tuple[Entry, ...]) -> tuple[tuple[Entry, ...], Row]:
    invented = []
    declarations = {}
    before = _page_before()
    assert sum(row.key == before["key"] for row in entries) == 1
    for n, row in enumerate(entries):
        if row.key == before["key"]:
            row = replace(
                row,
                skip_reason=before["skip_reason"],
                caveat_keys=tuple(before["caveat_keys"]),
            )
        key = row.key
        url = f"https://{row.fetch_host}/SYN-{n}"
        terms = f"https://{row.fetch_host}/SYN-terms" if row.terms_url else ""
        if row.source_id == PAGE:
            key = f"{PAGE}/page-{sha256_hex(url.encode())}"
            declaration = page_records.load_declaration(row.key)
            declarations[key] = dict(declaration, url=url, reviewed_urls=[url, terms])
        invented.append(
            replace(
                row,
                key=key,
                url=url,
                landing_url=url,
                terms_url=terms,
                publisher="SYN publisher",
                terms_words="SYN terms",
                # Exercise a recorded active Comtrade acquisition, distinct from
                # the independently selected digest (the tracked row is skipped).
                skip_reason="" if row.key == TRADE else row.skip_reason,
            )
        )
    return tuple(invented), declarations


def _side(entry: Entry, body: bytes, url: str, rows: int | None = None) -> Row:
    return sidecar_for(
        entry,
        digest=sha256_hex(body),
        nbytes=len(body),
        fetch_url=url,
        fetch_host=entry.fetch_host,
        retrieved_utc=STAMP,
        publisher=entry.publisher,
        source_modified="",
        row_count=rows,
        terms_sha256=SYN,
    )


def _pin(directory: Path, snap: Snapshot) -> Row:
    return {
        "identity": snap.sha256,
        "body_sha256": sha256_hex(snap.body),
        "receipt_sha256": sha256_hex(snap.receipt_path.read_bytes()),
        "index_sha256": sha256_hex(
            (directory / "index" / f"{snap.sha256}.json").read_bytes()
        ),
    }


def _page(
    cache: Path,
    entry: Entry,
    label: str,
    change: Callable[[Row], None] | None = None,
) -> tuple[Row, Snapshot]:
    folder = cache / entry.key
    lineage, refs = [], []
    for i, url in enumerate([entry.url, entry.terms_url]):
        key = f"inputs/input-{i}"
        body = f"<html>SYN {label} {i}</html>".encode()
        upstream = sha256_hex(body + b"\n")
        side = _side(entry, body, url)
        side.update(
            as_of=STAMP[:10],
            upstream_sha256=upstream,
            representation="form_secret_removed",
        )
        raw = publish_snapshot(folder / key, "html", body, side)
        refs.append(
            dict(_pin(folder / key, raw), reference_key=key, upstream_sha256=upstream)
        )
        lineage.append(
            {
                "key": key,
                "identity": raw.sha256,
                "sha256": raw.sha256,
                "upstream_sha256": upstream,
                "extension": "html",
                "representation": "form_secret_removed",
                "url": url,
            }
        )
    payload: Row = {
        "version": 2,
        "source_id": PAGE,
        "rows": [],
        "inputs": lineage,
        "as_of": STAMP[:10],
        "publisher_date": None,
        "period_first": None,
        "period_last": None,
        "retrieved_utc": STAMP,
        "method": "page_acquire.fetch@v2",
        "provenance": "Public",
        "completeness": "unknown",
        "coverage": [],
    }
    if change:
        change(payload)
    body = json.dumps(payload.pop("override", payload), sort_keys=True).encode()
    parsed = _side(entry, body, entry.url, 0)
    parsed.update(
        as_of=STAMP[:10],
        inputs=payload.get("inputs"),
        method="page_acquire.fetch@v2",
        terms_unread="",
    )
    snap = publish_snapshot(folder, "json", body, parsed)
    return dict(_pin(folder, snap), page_version=2, references=refs), raw


def _failure(cache: Path, entry: Entry) -> tuple[Row, Snapshot, str]:
    folder = cache / entry.key
    if entry.source_id == PAGE:
        snapshots = [_page(cache, entry, label)[0] for label in ("older", "pre")]
        pin, raw = _page(cache, entry, "signed")
        snapshots.insert(1, pin)
        outcome = {"result": "FAIL", "reason": "http_status", "http_status": 403}
        line = fail_line(entry.key, "", "http_status", "http success", "403")
    else:
        body = b"SYN retained TIFF " + entry.key.encode()
        raw = publish_snapshot(folder, "tif", body, _side(entry, body, entry.url))
        pin = _pin(folder, raw)
        snapshots = [pin]
        outcome = {"result": "FAIL", "reason": "unreachable"}
        line = fail_line(
            entry.key, entry.url, "unreachable", "reachable host", "unreachable"
        )
    return (
        {
            "key": entry.key,
            "original_completed": False,
            "original_outcome": outcome,
            "selected_identity": pin["identity"],
            "prior_pass_identities": {
                "acq32_saved": snapshots[0]["identity"],
                "acq38_pre_run": snapshots[-1]["identity"],
            },
            "verified_snapshots": snapshots,
        },
        raw,
        line,
    )


@dataclass(repr=False)
class World:
    cache: Path
    entries: tuple[Entry, ...]
    page: Entry
    raw: Snapshot
    evidence: Row
    journal: Row
    log: Row
    pins: dict[str, str]
    expected: str = ""

    @property
    def path(self) -> Path:
        return self.cache.parent / "evidence.json"

    def seal(self) -> None:
        self.expected = _write(self.path, self.evidence)

    def bind(self, name: str, value: object) -> None:
        digest = _write(self.cache / name, value)
        self.evidence["original_artifact_sha256"][name] = digest
        self.seal()

    def args(self) -> list[str]:
        return [
            str(self.cache),
            "--evidence",
            str(self.path),
            "--expect-evidence-sha256",
            self.expected,
        ]

    def prepare(self) -> command.Prepared:
        return command._prepare(self.cache, self.path, self.expected)

    def failure(self, key: str) -> Row:
        return next(item for item in self.evidence["failed"] if item["key"] == key)

    def snapshot(self, key: str) -> Snapshot:
        return read_snapshot(self.cache / key, self.pins[key])


def _ordinary(entry: Entry) -> tuple[str, bool]:
    key = entry.key
    if is_own_run_entry(entry):
        return skip_line(key, "own_run"), True
    if entry.source_id == ABSENT:
        return (
            f"UNAVAILABLE {key} http_status observed=502 coverage=NO_DATA refetch=after_go_live",
            False,
        )
    if entry.kind == "besttime":
        return skip_line(key, "besttime_keys_absent"), False
    if entry.skip_reason == "benchmark_metadata_unconfirmed":
        return skip_line(key, entry.skip_reason, capture_route="tried_absent"), False
    if entry.skip_reason:
        return skip_line(key, entry.skip_reason), False
    if entry.kind == "citation_only":
        return citation_line(key), True
    return pass_line(key, _digest(key), entry.fetch_host), True


def _records(cache: Path, entries: tuple[Entry, ...], profile: str) -> World:
    page = next(e for e in entries if e.source_id == PAGE)
    omitted = release_profile.fetch_omitted(release_profile.parse(profile))
    rows: Row = {}
    failed, lines = [], []
    pins = {TRADE: SYN, FDI: SYN}
    stopped = False
    for entry in entries:
        key = entry.key
        if entry.kind in {"cdse_backup", "company_web"} or key in omitted:
            continue
        rows[key] = {"completed": False}
        if stopped:
            continue
        if entry == page or (entry.source_id in {AGE, TOTAL} and not entry.skip_reason):
            record, snap, line = _failure(cache, entry)
            failed.append(record)
            pins[key] = record["selected_identity"]
            if entry == page:
                raw = snap
                stopped = True
        else:
            line, rows[key]["completed"] = _ordinary(entry)
        lines.append(line)
    lines.extend(["EVIDENCE fdi_projects retained", "EVIDENCE investqa_pages retained"])
    run = {
        "seed": 3637683673,
        "version": 2,
        "head": "b929c2577b3b761007090f173b682dada4903f9f",
        "started_utc": "2026-12-17T03:00:00Z",
        "state": "interrupted",
    }
    journal: Row = dict(run, entries=rows)
    if profile != "full":
        journal["assembly_profile"] = profile
    fdi = next(e for e in entries if e.key == FDI)
    other = next(e for e in entries if e.key == "investqa_pages")
    log = {
        "lines": lines,
        "terms": [
            {
                "key": FDI,
                "terms_sha256": SYN,
                "terms_words": fdi.terms_words,
                "terms_read_on": fdi.terms_read_on,
                "terms_url": fdi.terms_url,
                "terms_fingerprint": "visible_text",
                "retrieved_utc": STAMP,
            }
        ],
        "terms_attempts": [terms_attempt_record(other, "unreachable", STAMP)],
        "local_files": {
            "local_expectations/PUB-71.json": "absent",
            "review/district_layer_aliases.csv": "absent",
        },
    }
    evidence = {
        "version": 1,
        "ruling": "L-6906",
        "profile": profile,
        "run": run,
        "reviewed_invocation_sha256": SYN,
        "run_status_sha256": SYN,
        "prior_build_log_sha256": {"acq32_saved": SYN, "acq38_pre_run": ZERO},
        "failed": sorted(failed, key=lambda item: item["key"]),
        "original_artifact_sha256": {
            "build-log.json": _write(cache / "build-log.json", log),
            "build-run.json": _write(cache / "build-run.json", journal),
            "snapshot_pins.json": _write(cache / "snapshot_pins.json", pins),
        },
    }
    result = World(cache, entries, page, raw, evidence, journal, log, pins)
    result.seal()
    return result


@pytest.fixture
def world(
    tmp_path: Path, catalog: tuple[Entry, ...], monkeypatch: pytest.MonkeyPatch
) -> World:
    entries, declarations = _invent(catalog)
    cache = tmp_path / "cache"
    cache.mkdir()
    monkeypatch.setattr(command, "load_registry", lambda: entries)
    monkeypatch.setattr(command, "load_declaration", declarations.__getitem__)
    monkeypatch.setattr(command, "load_generation_config", lambda _root: {})
    monkeypatch.setattr(Production, "run", lambda self: self.fetch_archive())
    return _records(cache, entries, "full")


def test_control(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    before = _tree(world.cache)
    prepared = world.prepare()
    result = prepared.outcome
    assert _tree(world.cache) == before
    failed = {
        item["key"]: item["selected_identity"] for item in world.evidence["failed"]
    }
    assert len(failed) == 42
    assert result.failure is None
    assert len(prepared.entries) == len(world.journal["entries"])
    assert result.lines == tuple(world.log["lines"]) + tuple(
        f"RETAINED {key} sha256={failed[key]} reason=failed_fetch_selected_receipt"
        for key in sorted(failed)
    )
    assert not any(
        line.split()[1] in failed for line in result.lines if line.startswith("PASS ")
    )
    assert result.terms == tuple(world.log["terms"])
    assert result.terms_attempts == tuple(world.log["terms_attempts"])
    assert result.reused_times == {}
    absent = next(e.key for e in world.entries if e.source_id == ABSENT)
    assert result.unavailable == (absent,)
    assert result.unavailable_reasons == {absent: "http_status"}
    assert result.investment_attempts == tuple(
        FetchAttempt(k, k, "success", _digest(k), "") for k in (FDI, "investqa_pages")
    )
    assert result.manifests == {
        e.key: _digest(e.key)
        for e in prepared.entries
        if world.journal["entries"][e.key]["completed"]
        and (
            e.kind in {"public_page", "awards_intake", "comtrade_api"}
            or e.key in {"cepii_baci", "cepii_gravity", "atlas_complexity"}
        )
    }
    assert result.manifests[TRADE] != world.pins[TRADE]
    assert world.page.key not in result.manifests
    assert command.main(world.args()) == 0
    assert capsys.readouterr().out == "RETAINED ACQ38 entries=42 assembly=complete\n"
    after = _tree(world.cache)
    assert set(after) - set(before) == {"assembly/fetch_archive.json"}
    assert {key: after[key] for key in before} == before
    assert world.journal["state"] == "interrupted"
    assert all(world.journal["entries"][key]["completed"] is False for key in failed)
    assert sum(s.startswith("FAIL ") for s in world.log["lines"]) == 42
    assert len(world.journal["entries"]) > sum(
        line.startswith(("FAIL ", "PASS ")) for line in world.log["lines"]
    )


def test_profile_and_ordinary_filter(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = Path(__file__).resolve().parents[2]
    ordinary = ast.parse((root / "scripts/commands/build_public.py").read_bytes())
    fetch = ast.parse(
        (root / "custodian/src/eii_custodian/publicdata/fetch/build.py").read_bytes()
    )
    for tree, target, expr in (
        (
            ordinary,
            "entries",
            "tuple(entry for entry in load_registry() if entry.kind not in {'cdse_backup','company_web'})",
        ),
        (
            fetch,
            "fetch_entries",
            "tuple(e for e in entries if e.key not in fetch_omitted(profile))",
        ),
    ):
        expected = ast.dump(ast.parse(expr, mode="eval").body)
        assert any(
            isinstance(node, ast.Assign)
            and ast.unparse(node.targets[0]) == target
            and ast.dump(node.value) == expected
            for node in ast.walk(tree)
        )
    other = world.cache.parent / "first" / "another"
    other.mkdir(parents=True)
    first = _records(other, world.entries, "first-release")
    first.log["lines"].append("REFUSED fetch_archive assembly_fetch_refused")
    first.bind("build-log.json", first.log)
    entries = tuple(
        e for e in world.entries if e.kind not in {"cdse_backup", "company_web"}
    )
    seen = []

    def capture(build: Production) -> None:
        seen.append((build.profile, build.entries))
        build.fetch_archive()

    monkeypatch.setattr(Production, "run", capture)
    for case, profile in (
        (first, release_profile.Profile.FIRST_RELEASE),
        (world, release_profile.Profile.FULL),
    ):
        assert command.main(case.args()) == 0
        assert seen[-1] == (profile, entries)
        assert set(case.journal["entries"]) == {
            e.key
            for e in entries
            if e.key not in release_profile.fetch_omitted(profile)
        }


def _observed(action: Callable[[], object]) -> object:
    try:
        return action()
    except Exception as error:
        return error


def _refuse(world: World, reason: str) -> None:
    result = _observed(world.prepare)
    assert isinstance(result, command.RetainedError), (reason, type(result))
    assert str(result) == "retained_" + reason
    assert not (world.cache / "assembly").exists()


@pytest.mark.parametrize("kind", ["journal", "failure_log", "selection", "evidence"])
@pytest.mark.parametrize("fault", ["unreadable", "not_intended", "invalid"])
def test_artifact(world: World, kind: str, fault: str) -> None:
    path = {
        "journal": world.cache / "build-run.json",
        "selection": world.cache / "snapshot_pins.json",
        "failure_log": world.cache / "build-log.json",
        "evidence": world.path,
    }[kind]
    if fault == "unreadable":
        path.unlink()
    elif fault == "not_intended":
        path.write_bytes(path.read_bytes() + b" ")
    else:
        path.write_bytes(b"{")
        if kind == "evidence":
            world.expected = sha256_hex(b"{")
        else:
            world.evidence["original_artifact_sha256"][path.name] = sha256_hex(b"{")
            world.seal()
    _refuse(world, kind + "_" + fault)


@pytest.mark.parametrize(
    "data",
    [b'{"v":1,"v":2}', b'{"v":NaN}', b"[]", b"[" * 20000],
    ids=["duplicate", "nan", "array", "depth"],
)
def test_bad_json(world: World, data: bytes) -> None:
    world.path.write_bytes(data)
    world.expected = sha256_hex(data)
    _refuse(world, "evidence_invalid")


@pytest.mark.parametrize(
    "fault",
    [
        "profile",
        "run",
        "extra",
        "missing",
        "pin",
        "prior",
        "ref",
        "selected",
        "repeat",
        "status",
        "identity",
        "version",
        "completed",
    ],
)
def test_manifest(world: World, fault: str) -> None:
    evidence = world.evidence
    item = world.failure(world.page.key)
    snap = item["verified_snapshots"][1]
    reason = "evidence_shape"
    if fault == "profile":
        evidence["profile"] = "invented"
        reason = "profile_invalid"
    elif fault == "run":
        evidence["run"]["seed"] = 0
        reason = "run_identity"
    elif fault == "extra":
        evidence["extra"] = True
    elif fault == "missing":
        del evidence["profile"]
    elif fault == "pin":
        del evidence["original_artifact_sha256"]["build-run.json"]
    elif fault == "prior":
        item["prior_pass_identities"]["acq38_pre_run"] = ZERO
        reason = "snapshot_set"
    elif fault == "ref":
        del snap["references"][1]["upstream_sha256"]
        reason = "snapshot_shape"
    elif fault == "selected":
        item["verified_snapshots"].remove(snap)
        reason = "snapshot_set"
    elif fault == "repeat":
        evidence["failed"].append(item)
        reason = "failed_duplicate"
    elif fault == "status":
        item["original_outcome"]["http_status"] = 404
        reason = "failed_outcome"
    elif fault == "identity":
        item["selected_identity"] = False
        reason = "failed_shape"
    elif fault == "version":
        evidence["version"] = True
    else:
        item["original_completed"] = 0
        reason = "failed_shape"
    world.seal()
    _refuse(world, reason)


@given(
    st.one_of(st.integers(), st.text(), st.none(), st.booleans(), st.lists(st.text()))
)
def test_digest_domain(value: object) -> None:
    valid = (
        isinstance(value, str)
        and len(value) == 64
        and set(value) <= set("abcdef0123456789")
    )
    assert command._hex(value) == valid


@pytest.mark.parametrize(
    "fault",
    [
        "seed",
        "head",
        "state",
        "version",
        "started_utc",
        "profile",
        "parity",
        "count",
        "type",
        "null",
        "missing",
        "swap",
    ],
)
def test_journal(world: World, fault: str) -> None:
    doc = world.journal
    rows = doc["entries"]
    assert rows[FDI]["completed"] is True and rows[TOTAL]["completed"] is False
    reason = "run_mismatch"
    if fault == "parity":
        rows["SYN-renamed"] = rows.pop(FDI)
        reason = "journal_keys"
    elif fault == "missing":
        del rows[FDI]
        reason = "journal_keys"
    elif fault in {"type", "null"}:
        rows[FDI]["completed"] = 1 if fault == "type" else None
        reason = "completion_type"
    elif fault == "count":
        rows[TOTAL]["completed"] = True
        reason = "completion_count"
    elif fault == "swap":
        rows[TOTAL]["completed"], rows[FDI]["completed"] = True, False
        reason = "completion_state"
    elif fault == "profile":
        doc["assembly_profile"] = "first-release"
        reason = "profile_mismatch"
    else:
        doc[fault] = {
            "seed": 0,
            "version": 1,
            "head": "0" * 40,
            "state": "complete",
            "started_utc": STAMP,
        }[fault]
    world.bind("build-run.json", doc)
    _refuse(world, reason)


@pytest.mark.parametrize("fault", ["class", "inactive", "kind", "absent"])
def test_class(world: World, monkeypatch: pytest.MonkeyPatch, fault: str) -> None:
    change: dict[str, Row] = {
        "class": {"source_id": "SYN-other"},
        "inactive": {"skip_reason": "skipped"},
        "kind": {"kind": "public_page"},
    }
    if fault == "absent":
        world.evidence["failed"].remove(world.failure(TOTAL))
        world.seal()
        _refuse(world, "failed_scope")
        return
    entries = tuple(
        replace(e, **change[fault]) if e.key == TOTAL else e for e in world.entries
    )
    monkeypatch.setattr(command, "load_registry", lambda: entries)
    _refuse(world, "failed_class")


@pytest.mark.parametrize(
    "fault",
    [
        "empty",
        "syntax",
        "duplicate",
        "wrong",
        "key",
        "missing",
        "status",
        "pass",
        "skip",
        "unavailable",
        "unattempted",
        "terms",
        "attempt",
        "audit",
        "digest",
        "order",
    ],
)
def test_log(world: World, fault: str) -> None:
    log = world.log
    lines = log["lines"]
    first = next(i for i, line in enumerate(lines) if line.startswith(f"FAIL {TOTAL} "))
    page = next(
        i for i, line in enumerate(lines) if line.startswith("FAIL " + world.page.key)
    )
    success = next(i for i, line in enumerate(lines) if line.startswith(f"PASS {FDI} "))
    reason = "log_contradiction"
    if fault == "empty":
        log.clear()
        reason = "log_shape"
    elif fault == "syntax":
        lines[first] = "FAIL"
        reason = "log_malformed"
    elif fault == "duplicate":
        lines.insert(first, lines[first])
        reason = "log_duplicate"
    elif fault == "wrong":
        lines[first] = lines[first].replace("unreachable", "timeout")
        reason = "log_failure"
    elif fault == "key":
        lines[first] = lines[first].replace(TOTAL, "unknown")
        reason = "log_key"
    elif fault == "missing":
        del lines[first]
        reason = "log_failures"
    elif fault == "status":
        lines[page] = lines[page].replace("403", "404")
        reason = "log_failure"
    elif fault == "pass":
        lines[success] = f"PASS {FDI} sha256=BAD host=syn.invalid"
        reason = "log_pass"
    elif fault == "skip":
        i = next(i for i, line in enumerate(lines) if line.startswith("SKIP "))
        lines[i] += "wrong"
        reason = "log_skip"
    elif fault == "unavailable":
        i = next(i for i, line in enumerate(lines) if line.startswith("UNAVAILABLE "))
        lines[i] = lines[i].replace("502", "403")
        reason = "log_unavailable"
    elif fault == "unattempted":
        lines.insert(
            page + 1,
            pass_line(
                next(e.key for e in reversed(world.entries) if e.kind == "public_page"),
                SYN,
                "syn.invalid",
            ),
        )
    elif fault == "terms":
        del log["terms"][0]["terms_sha256"]
        reason = "terms_invalid"
    elif fault == "attempt":
        log["terms_attempts"][0]["terms_attempted_utc"] = 1
        reason = "terms_invalid"
    elif fault == "audit":
        lines[-1] = (
            "EVIDENCE investqa_pages unattempted reason=not_attempted_after_fail_fast"
        )
        reason = "log_evidence"
    elif fault == "digest":
        world.journal["entries"][FDI]["fetch"] = {
            "digest": SYN,
            "fetch_host": lines[success].split("host=")[1],
            "terms_sha256": SYN,
            "retrieved_utc": STAMP,
            "terms_unread": "",
            "licence_pending": "",
            "licence_unstated": False,
        }
        world.bind("build-run.json", world.journal)
        _refuse(world, "acquisition_mismatch")
        return
    else:
        lines[first], lines[success] = lines[success], lines[first]
    world.bind("build-log.json", log)
    _refuse(world, reason)


def _reseal(directory: Path, snap: Snapshot, field: str, value: object) -> Row:
    side = {**snap.sidecar, field: value}
    index = directory / "index" / f"{snap.sha256}.json"
    data = json.loads(index.read_bytes())
    data["receipt_sha256"] = _write(snap.receipt_path, side)
    _write(index, data)
    return _pin(directory, snap)


@pytest.mark.parametrize(
    "fault",
    [
        "receipt",
        "body",
        "page_input",
        "substitute",
        "index",
        "body_pin",
        "raw_index",
        "raw_receipt",
        "raw_body",
        "licence",
        "reader",
        "validator",
        "symlink",
    ],
)
def test_snapshot(world: World, monkeypatch: pytest.MonkeyPatch, fault: str) -> None:
    snap = world.snapshot(TOTAL)
    raw = world.raw
    assert isinstance(raw, Snapshot)
    folder = world.cache / TOTAL
    pin = world.failure(TOTAL)["verified_snapshots"][0]
    ref = world.failure(world.page.key)["verified_snapshots"][1]["references"][1]
    reason = "snapshot_refused"
    if fault == "receipt":
        _write(snap.receipt_path, dict(snap.sidecar, terms_words="SYN changed"))
    elif fault in {"body", "page_input"}:
        target = raw if fault == "page_input" else snap
        target.path.write_bytes(b"!" + target.body[1:])
        if fault == "page_input":
            reason = "page_refused"
    elif fault == "substitute":
        _reseal(folder, snap, "terms_words", "SYN changed")
        assert read_snapshot(folder, snap.sha256).sha256 == snap.sha256
        reason = "receipt_pin"
    elif fault == "licence":
        pin.update(_reseal(folder, snap, "licence_id", "SYN-other"))
        world.seal()
        reason = "receipt_refused"
    elif fault == "validator":

        def broken(*args: object) -> str:
            raise ValueError("invented")

        monkeypatch.setattr(command, "receipt_disagreement", broken)
        reason = "receipt_invalid"
    elif fault == "reader":

        def refuse(*args: object) -> None:
            raise page_records.PageError("syn")

        monkeypatch.setattr(command, "selected_page", refuse)
        reason = "page_refused"
    elif fault == "symlink":
        path = folder / "index" / f"{snap.sha256}.json"
        path.rename(folder / "other")
        path.symlink_to(folder / "other")
        reason = "snapshot_path"
    else:
        if fault == "index":
            pin["index_sha256"] = ZERO
        elif fault == "body_pin":
            pin["body_sha256"] = ZERO
        else:
            ref[fault.removeprefix("raw_") + "_sha256"] = ZERO
        world.seal()
        reason = {
            "index": "index_pin",
            "body_pin": "body_pin",
            "raw_receipt": "receipt_pin",
            "raw_body": "body_pin",
            "raw_index": "index_pin",
        }[fault]
    _refuse(world, reason)


@pytest.mark.parametrize("fault", ["missing", "prior", "identity", "format"])
def test_selection(world: World, fault: str) -> None:
    reason = "selection_mismatch"
    if fault == "missing":
        del world.pins[TOTAL]
        reason = "selection_missing"
    elif fault == "prior":
        old = world.failure(world.page.key)["prior_pass_identities"]["acq38_pre_run"]
        world.pins[world.page.key] = old
        assert read_snapshot(world.cache / world.page.key, old).sha256 == old
    elif fault == "identity":
        snap = world.snapshot(TOTAL)
        identity = sha256_hex(snap.receipt_path.read_bytes())
        publish_snapshot(
            world.cache / TOTAL, "tif", snap.body, snap.sidecar, identity=identity
        )
        world.pins[TOTAL] = identity
        assert world.snapshot(TOTAL).sha256 == snap.sha256 != identity
    else:
        world.pins[FDI] = "BAD"
        reason = "selection_shape"
    world.bind("snapshot_pins.json", world.pins)
    _refuse(world, reason)


def _change_page(world: World, change: Callable[[Row], None]) -> None:
    item = world.failure(world.page.key)
    pin, _ = _page(world.cache, world.page, "altered", change)
    item["verified_snapshots"][1] = pin
    item["selected_identity"] = pin["identity"]
    world.pins[world.page.key] = pin["identity"]
    world.bind("snapshot_pins.json", world.pins)


@pytest.mark.parametrize(
    "field",
    [
        "key",
        "identity",
        "sha256",
        "upstream_sha256",
        "extension",
        "representation",
        "url",
    ],
)
@pytest.mark.parametrize("problem", ["missing", "type", "wrong"])
def test_lineage(world: World, field: str, problem: str) -> None:
    def change(payload: Row) -> None:
        first, second = payload["inputs"]
        if problem == "missing":
            del second[field]
        elif problem == "type":
            second[field] = []
        else:
            second[field] = first[field] if first[field] != second[field] else "wrong"

    _change_page(world, change)
    _refuse(world, "page_refused")


@pytest.mark.parametrize(
    "field",
    [
        "override",
        "inputs",
        "rows",
        "method",
        "source_id",
        "version",
        "as_of",
        "retrieved_utc",
        "item",
        "upstream",
        "url",
        "key",
        "legacy",
    ],
)
def test_page(world: World, field: str) -> None:
    def change(payload: Row) -> None:
        if field == "item":
            payload["inputs"][0] = None
        elif field == "legacy":
            del payload["version"]
        else:
            payload[field] = {} if field == "rows" else []

    if field in {"upstream", "url", "key"}:
        ref = world.failure(world.page.key)["verified_snapshots"][1]["references"][1]
        raw = world.raw
        field_name = {"upstream": "upstream_sha256", "url": "fetch_url", "key": "key"}[
            field
        ]
        folder = world.cache / world.page.key / ref["reference_key"]
        if field == "key":
            index = folder / "index" / f"{raw.sha256}.json"
            _write(index, dict(json.loads(index.read_bytes()), key="wrong"))
        ref.update(_reseal(folder, raw, field_name, "wrong"))
        world.seal()
    else:
        _change_page(world, change)
    _refuse(world, "page_refused")


def test_order(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    def unexpected(*args: object) -> None:
        pytest.fail("snapshot opened before admission")

    monkeypatch.setattr(command, "selected_page", unexpected)
    monkeypatch.setattr(command, "read_snapshot", unexpected)
    monkeypatch.setattr(page_records, "read_snapshot", unexpected)
    _write(world.cache / "snapshot_pins.json", {})
    _refuse(world, "selection_not_intended")


def test_bound(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    def switch(build: Production) -> None:
        from eii_custodian.publicdata.grids.build import cached_bytes

        key = world.page.key
        path = world.cache / "snapshot_pins.json"
        prior = world.failure(key)["prior_pass_identities"]["acq32_saved"]
        before = path.read_bytes()
        raster = next(
            e for e in world.entries if e.source_id == AGE and not e.skip_reason
        )
        _write(path, {**world.pins, key: prior, raster.key: ZERO})
        try:
            assert reviewed_selections(build.cache) == world.pins
            assert (
                sha256_hex(cached_bytes(build.cache, raster)[0])
                == world.pins[raster.key]
            )
            assert (
                page_records.selected_page(build.cache, world.page).sha256
                == world.pins[key]
            )
            path.unlink()
            assert reviewed_selections(build.cache) == world.pins
            build.fetch_archive()
        finally:
            path.write_bytes(before)

    monkeypatch.setattr(Production, "run", switch)
    assert command.main(world.args()) == 0


def _cli(world: World, capsys: pytest.CaptureFixture[str], reason: str) -> None:
    assert _observed(lambda: command.main(world.args())) == 1
    assert capsys.readouterr().out == f"refused=retained_{reason}\n"


@pytest.mark.parametrize(
    "target",
    [
        "journal",
        "failure_log",
        "selection",
        "evidence",
        "receipt",
        "body",
        "index",
        "raw_index",
        "raw_receipt",
        "raw_body",
        "missing",
    ],
)
@pytest.mark.parametrize("failed", [False, True])
def test_after(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    target: str,
    failed: bool,
) -> None:
    snap = world.snapshot(TOTAL)
    raw = world.raw
    assert isinstance(raw, Snapshot)
    path = {
        "journal": world.cache / "build-run.json",
        "failure_log": world.cache / "build-log.json",
        "selection": world.cache / "snapshot_pins.json",
        "evidence": world.path,
        "receipt": snap.receipt_path,
        "body": snap.path,
        "index": world.cache / TOTAL / "index" / f"{snap.sha256}.json",
        "raw_index": raw.path.parents[1] / "index" / f"{raw.sha256}.json",
        "raw_receipt": raw.receipt_path,
        "raw_body": raw.path,
        "missing": world.cache / "build-run.json",
    }[target]

    def change(build: Production) -> None:
        if target == "missing":
            path.unlink()
        else:
            path.write_bytes(path.read_bytes() + b" ")
        if failed:
            raise AssemblyError("syn")

    monkeypatch.setattr(Production, "run", change)
    _cli(
        world,
        capsys,
        "input_unreadable"
        if target == "missing"
        else target.removeprefix("raw_") + "_changed",
    )


@pytest.mark.parametrize(
    "fault", ["network", "assembly", "foreign", "config", "registry", "argument"]
)
def test_boundary(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    fault: str,
) -> None:
    def exercise(build: Production) -> None:
        if fault == "network":
            build.transport(world.page.url)
        elif fault == "foreign":
            old = world.failure(world.page.key)["prior_pass_identities"]["acq32_saved"]
            read_snapshot(build.cache / world.page.key, old)
        else:
            raise AssemblyError("SYN")

    def config(root: Path) -> None:
        raise ValueError("SYN")

    def registry() -> None:
        raise RegistryError("SYN")

    def unexpected(*args: object) -> None:
        raise AssertionError("cache read")

    monkeypatch.setattr(Production, "run", exercise)
    if fault in {"argument", "registry"}:
        monkeypatch.setattr(command, "_artifact", unexpected)
        monkeypatch.setattr(command, "read_snapshot", unexpected)
        monkeypatch.setattr(command, "selected_page", unexpected)
    if fault == "argument":
        world.expected = "invalid"
        with pytest.raises(SystemExit) as caught:
            assert _observed(lambda: command.main(world.args())) is None
        assert caught.value.code == 2
        assert capsys.readouterr().err.endswith(
            "argument --expect-evidence-sha256: expected 64 lowercase hexadecimal digits\n"
        )
        return
    if fault == "config":
        monkeypatch.setattr(command, "load_generation_config", config)
        observed = _observed(
            lambda: command.run(world.cache, world.path, world.expected)
        )
        assert isinstance(observed, command.RetainedError)
        assert str(observed) == "retained_config_refused"
    if fault == "registry":
        monkeypatch.setattr(command, "load_registry", registry)
    _cli(world, capsys, fault + "_refused")


def test_identity(world: World) -> None:
    snap = world.snapshot(TOTAL)
    identity = sha256_hex(snap.receipt_path.read_bytes())
    folder = world.cache / TOTAL
    alternate = publish_snapshot(
        folder, "tif", snap.body, snap.sidecar, identity=identity
    )
    pin = _pin(folder, alternate)
    pin.update(
        identity=identity,
        index_sha256=sha256_hex((folder / "index" / f"{identity}.json").read_bytes()),
    )
    item = world.failure(TOTAL)
    item["verified_snapshots"].append(pin)
    item["selected_identity"] = world.pins[TOTAL] = identity
    world.bind("snapshot_pins.json", world.pins)
    _refuse(world, "identity_mismatch")


def test_transient_index(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def switch(build: Production) -> None:
        identity = world.pins[TOTAL]
        path = world.cache / TOTAL / "index" / f"{identity}.json"
        data = path.read_bytes()
        path.write_bytes(data + b" ")
        try:
            read_snapshot(build.cache / TOTAL, identity)
        finally:
            path.write_bytes(data)

    monkeypatch.setattr(Production, "run", switch)
    _cli(world, capsys, "read_changed")


def test_held(world: World) -> None:
    lines = world.log["lines"]
    index = next(
        i
        for i, line in enumerate(lines)
        if line.startswith("SKIP ")
        and not world.journal["entries"][line.split()[1]]["completed"]
    )
    key = lines[index].split()[1]
    lines[index] = (
        f"HELD {key} sha256={SYN} host=syn.invalid reason=publisher_withdrawn"
    )
    _refuse_log(world, "log_held")


def _refuse_log(world: World, reason: str) -> None:
    world.bind("build-log.json", world.log)
    _refuse(world, reason)


@pytest.mark.parametrize("fault", ["run", "profile", "refs", "terms", "log"])
def test_exceptions(world: World, fault: str) -> None:
    if fault == "run":
        world.evidence["run"]["started_utc"] = "invalid"
        world.seal()
        _refuse(world, "evidence_shape")
    elif fault == "profile":
        world.journal["assembly_profile"] = 0
        world.bind("build-run.json", world.journal)
        _refuse(world, "profile_mismatch")
    elif fault == "refs":
        world.failure(world.page.key)["verified_snapshots"][0]["references"][0] = None
        world.seal()
        _refuse(world, "snapshot_shape")
    elif fault == "terms":
        world.log["terms"][0]["terms_sha256"] = False
        _refuse_log(world, "terms_invalid")
    else:
        world.log["lines"][0] = "not a result"
        _refuse_log(world, "log_malformed")


def test_original_skip_and_deferred_tokens(world: World) -> None:
    lines = world.log["lines"]
    entries = {e.key: e for e in world.entries}
    replacement = []
    omitted = False
    for line in lines:
        key = line.split()[1]
        if key.startswith("ntl_blackmarble/"):
            if not omitted:
                replacement.append(
                    "OMIT ntl_blackmarble: SYN_KEY absent; night-lights layer left out"
                )
                omitted = True
            world.journal["entries"][key] = {"completed": False}
        elif key == TRADE:
            replacement.append(skip_line(TRADE, "metadata_unconfirmed"))
            world.journal["entries"][TRADE] = {"completed": False}
        else:
            replacement.append(line)
    assert omitted
    entries[TRADE] = replace(entries[TRADE], skip_reason="metadata_unconfirmed")
    world.log["lines"] = replacement
    world.bind("build-run.json", world.journal)
    world.bind("build-log.json", world.log)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(command, "load_registry", lambda: tuple(entries.values()))
        outcome = world.prepare().outcome
    assert TRADE not in outcome.manifests
    assert outcome.lines[: len(replacement)] == tuple(replacement)


def test_spurious_refusal(world: World) -> None:
    world.log["lines"].append("REFUSED fetch_archive wrong_reason")
    _refuse_log(world, "log_malformed")
