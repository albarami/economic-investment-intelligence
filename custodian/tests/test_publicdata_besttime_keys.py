"""Ordinary BestTime key states. Invented venues and SYN- keys only.

B1 to B8 of S2-BUSYFIX.b1. A transport that is not the both-keys case fails
the test if it is called.
"""

import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest
from custodian.tests.test_production_adapters import context
from custodian.tests.test_publicdata_besttime_build import run, setup
from custodian.tests.test_publicdata_besttime_parse import encode, forecast, query

from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.busyness.build import BuildInputError, build_busyness
from eii_custodian.publicdata.busyness.review import VENUE_FILE
from eii_custodian.publicdata.fetch.transport import KeyedRequest, Response

PRIVATE = "BESTTIME_API_KEY_PRIVATE"
PUBLIC = "BESTTIME_API_KEY_PUBLIC"
LIMIT = "EII_BESTTIME_RUN_CREDIT_LIMIT"
ABSENT = "besttime_keys_absent"
INCOMPLETE = "besttime_key_pair_incomplete"
CAVEAT = "relative_busyness_not_people"
COVERAGE = "not measured"
# Captured from the keyed fixture on base 49ed83038dec125e00f903542b0a6b4cb26b5f94
# before the keyless change. Manifest digest is the payload without its newline.
MANIFEST_SHA256 = "e28635ac34e7d696b6666fa1bcb51791ec4cc7787c00d4aaafd458789e5ee113"
LOG_LINES_SHA256 = "755f7b449b44b80639a0d8079fe8f3aa793872070827dc52001f5e76baba4e59"
STAMP = "2026-11-16T00:00:00Z"
STATES = ("absent", "empty", "blank", "set")


def _clock() -> str:
    return STAMP


def _refuse(request: object) -> Response:
    raise AssertionError(f"request sent {request}")


def _apply(env: dict[str, str], name: str, state: str) -> None:
    env.pop(name, None)
    if state == "absent":
        return
    if state == "empty":
        env[name] = ""
    elif state == "blank":
        env[name] = "   "
    elif state == "set":
        env[name] = "SYN-" + name
    else:
        raise AssertionError(state)


def _keyed_transport():
    answers = [forecast(), query()]
    calls: list[str] = []

    def transport(request: object) -> Response:
        assert isinstance(request, KeyedRequest)
        calls.append(str(request))
        body = answers[(len(calls) - 1) % len(answers)]
        return Response(str(request), encode(body), ())

    return calls, transport


def test_besttime_keyless_ordinary_records_absence(tmp_path, monkeypatch) -> None:
    """B1. Neither key: no failure, no request, no manifest, skip, NO_DATA."""
    from custodian.tests.support.fetch_build import run_build as support_run_build

    entry, review, cache, env = setup(tmp_path)
    del env[PRIVATE]
    del env[PUBLIC]
    seen = _bind_fetch_review(monkeypatch, review)
    build_busyness(entry, _refuse, cache, _clock, env, review)
    assert not (cache / "busy_besttime" / "manifest.json").exists()
    assert not list((cache / "busy_besttime").glob("*.jsonl"))
    outcome = support_run_build(
        (entry,),
        _refuse,
        cache,
        _clock,
        lambda delay: None,
        environ=env,
        _fetch_only=True,
    )
    assert outcome.failure is None
    assert f"SKIP {entry.key} {ABSENT}" in outcome.lines
    assert not any(line.startswith(f"FAIL {entry.key}") for line in outcome.lines)
    assert seen
    assert set(seen) == {review / VENUE_FILE}
    audit = _audit(tmp_path / "audit", _registry_entries(), env, review)
    assert {
        "id": entry.key,
        "state": "NO_DATA",
        "reason": ABSENT,
        "caveat": CAVEAT,
    } in audit["completeness"]


def test_besttime_blank_keys_without_limit_are_absent(tmp_path) -> None:
    """B2. Spaces-only keys and no run limit match the keyless absence."""
    for name, blank in (("three", "   "), ("one", " ")):
        root = tmp_path / name
        root.mkdir()
        entry, review, cache, env = setup(root)
        env.pop(LIMIT)
        env[PRIVATE] = blank
        env[PUBLIC] = blank
        build_busyness(entry, _refuse, cache, _clock, env, review)
        assert not (cache / "busy_besttime" / "manifest.json").exists()


@pytest.mark.parametrize("limit", ["30", None])
@pytest.mark.parametrize(
    "private_state,public_state",
    [
        ("set", "absent"),
        ("absent", "set"),
        ("set", "blank"),
        ("blank", "set"),
    ],
)
def test_besttime_one_key_fails_closed(
    tmp_path, private_state: str, public_state: str, limit: str | None
) -> None:
    """B4. Exactly one key fails before a request, with no key text."""
    from custodian.tests.support.fetch_build import run_build as support_run_build

    entry, review, cache, env = setup(tmp_path)
    _apply(env, PRIVATE, private_state)
    _apply(env, PUBLIC, public_state)
    if limit is None:
        env.pop(LIMIT, None)
    else:
        env[LIMIT] = limit
    private = env.get(PRIVATE, "")
    public = env.get(PUBLIC, "")
    with pytest.raises(BuildInputError, match=rf"^{INCOMPLETE}$") as caught:
        build_busyness(entry, _refuse, cache, _clock, env, review)
    text = str(caught.value)
    assert "BESTTIME_API_KEY" not in text
    if private.strip():
        assert private not in text
    if public.strip():
        assert public not in text
    assert not (cache / "busy_besttime").exists()
    outcome = support_run_build(
        (entry,),
        _refuse,
        cache,
        _clock,
        lambda delay: None,
        environ=env,
    )
    assert outcome.failure is not None
    assert outcome.failure.check == INCOMPLETE
    text = (cache / "build-log.json").read_text()
    if private.strip():
        assert private not in text
    if public.strip():
        assert public not in text
    assert "api_key_private=" not in text
    assert "api_key_public=" not in text


def test_besttime_keyed_manifest_and_log_match_the_base(tmp_path, monkeypatch) -> None:
    """B3. Both keys stay byte-identical to the base fixture."""
    from custodian.tests.support.fetch_build import run_build as support_run_build

    import eii_custodian.publicdata.busyness.build as build_mod

    entry, review, cache, env = setup(tmp_path)
    _calls, rows, manifest, digest = run(entry, review, cache, env)
    payload = (
        (cache / "busy_besttime" / "manifest.json").read_bytes().removesuffix(b"\n")
    )
    assert digest == MANIFEST_SHA256
    assert hashlib.sha256(payload).hexdigest() == MANIFEST_SHA256
    assert manifest["credits_used"] == 3
    assert len(rows) == 168

    root = tmp_path / "log"
    root.mkdir()
    entry, review, cache, env = setup(root)
    actual = build_mod.build_busyness

    def wrapped(entry_arg, transport, cache_arg, clock, environ, _review_path=None):
        return actual(entry_arg, transport, cache_arg, clock, environ, review)

    calls, transport = _keyed_transport()
    monkeypatch.setattr(build_mod, "build_busyness", wrapped)
    outcome = support_run_build(
        (entry,),
        transport,
        cache,
        _clock,
        lambda delay: None,
        environ=env,
    )
    assert outcome.failure is None
    assert len(calls) == 2
    text = "\n".join(outcome.lines) + "\n"
    assert hashlib.sha256(text.encode()).hexdigest() == LOG_LINES_SHA256
    assert (
        f"PASS {entry.key} sha256={MANIFEST_SHA256} host=besttime.app" in outcome.lines
    )


@pytest.mark.parametrize("private_state", STATES)
@pytest.mark.parametrize("public_state", STATES)
def test_besttime_empty_venue_list_unchanged(
    tmp_path, private_state: str, public_state: str
) -> None:
    """B5. Empty venues need no key, no limit and no absence."""
    entry, review, cache, env = setup(tmp_path, 0)
    (review / "busy_besttime_requests.yaml").unlink()
    env = {}
    _apply(env, PRIVATE, private_state)
    _apply(env, PUBLIC, public_state)
    calls, rows, manifest, _digest = run(entry, review, cache, env)
    assert calls == [] and rows == []
    assert manifest["coverage"]["asked"] == 0
    log = cache / "build-log.json"
    if log.exists():
        assert ABSENT not in log.read_text()


def test_besttime_bootstrap_without_keys_still_refuses(tmp_path) -> None:
    """B6. The lead-shell bootstrap pass still requires both keys."""
    entry, review, cache, env = setup(tmp_path)
    env.pop(PRIVATE)
    env.pop(PUBLIC)
    with pytest.raises(ValueError, match=rf"^{PRIVATE}: required$"):
        build_busyness(entry, _refuse, cache, _clock, env, review, bootstrap=True)
    assert not (cache / "busy_besttime" / "manifest.json").exists()


@pytest.mark.parametrize("private_state", STATES)
@pytest.mark.parametrize("public_state", STATES)
def test_besttime_transport_only_when_both_keys_are_set(
    tmp_path, private_state: str, public_state: str
) -> None:
    """B7. Exhaustive property: a request happens only when both keys are set."""
    entry, review, cache, env = setup(tmp_path)
    _apply(env, PRIVATE, private_state)
    _apply(env, PUBLIC, public_state)
    both = private_state == "set" and public_state == "set"
    if both:
        calls, _rows, _manifest, _digest = run(entry, review, cache, env)
        assert calls
        return
    one = (private_state == "set") ^ (public_state == "set")
    if one:
        with pytest.raises(BuildInputError, match=rf"^{INCOMPLETE}$"):
            build_busyness(entry, _refuse, cache, _clock, env, review)
    else:
        build_busyness(entry, _refuse, cache, _clock, env, review)
    assert not (cache / "busy_besttime" / "manifest.json").exists()


def test_besttime_keyless_assembly_records_absence_without_raising(
    tmp_path, monkeypatch
) -> None:
    """B8. Assembly skips the builder; completeness records the absence."""
    import eii_custodian.publicdata.busyness.build as build_mod
    from eii_custodian.publicdata import completeness as c

    entry, review, cache, env = setup(tmp_path)
    del env[PRIVATE]
    del env[PUBLIC]
    seen = _bind_fetch_review(monkeypatch, review)
    calls: list[int] = []
    real = build_mod.build_busyness

    def wrapped(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(build_mod, "build_busyness", wrapped)
    from eii_custodian.publicdata.assembly_reports import gather_audit

    build = context(cache, (entry,))
    build.review = _invented_review(review)
    build.environ = env
    build.transport = _refuse
    build.busyness()
    assert calls == []
    record = json.loads((cache / "assembly" / "busyness.json").read_text())
    assert record["manifests"] == {}
    assert record["tables"] == {}
    assert record["coverage"] == COVERAGE
    assert not (cache / "busy_besttime" / "manifest.json").exists()
    assert seen
    assert set(seen) == {review / VENUE_FILE}
    assert "SYN-place-0" in (build.review / VENUE_FILE).read_text(encoding="utf-8")
    from eii_custodian.publicdata.fetch.registry import load_registry

    build.entries = load_registry()
    audit = gather_audit(build)
    assert {
        "id": entry.key,
        "state": "NO_DATA",
        "reason": ABSENT,
        "caveat": CAVEAT,
    } in audit["completeness"]
    # A manifest for the same key is evidence, so the absence is not added.
    manifest = cache / entry.key / "manifest.json"
    manifest.parent.mkdir()
    manifest.write_text("{}\n")
    build.receipts.clear()
    build.source_tables.clear()
    again = gather_audit(build)
    assert not any(
        row["id"] == entry.key and row.get("reason") == ABSENT
        for row in again["completeness"]
    )
    refused = c.check(
        entries=(entry,),
        pack=c.Pack({entry.source_id: ()}, frozenset()),
        inventory={entry.source_id: ()},
        catalogue=set(entry.release_tables),
        receipts={},
        outputs={entry.key: entry.release_tables},
        absences={entry.key: c.Absence(ABSENT, CAVEAT)},
        cached_source_ids=(),
    )
    assert any(
        row["reason"] == "source_completeness: output for absent source"
        for row in refused
    )
    assert (build.review / VENUE_FILE).is_file()
    assert "SYN-place-0" in (build.review / VENUE_FILE).read_text(encoding="utf-8")


_REVIEW_COMPANIONS = (
    "s2_t13_confirmation.yaml",
    "s2_t19_confirmation.yaml",
    "places_fsq_policy.yaml",
)


def _invented_review(review: Path) -> Path:
    """Keep the invented venue file and add the audit's companion records."""
    source = Path("custodian/publicdata/review")
    for name in _REVIEW_COMPANIONS:
        target = review / name
        if not target.exists():
            target.write_bytes((source / name).read_bytes())
    return review


def _bind_fetch_review(monkeypatch: pytest.MonkeyPatch, review: Path) -> list[Path]:
    """Point every BestTime venue read at the invented review directory."""
    import eii_custodian.publicdata.busyness.build as busy_build
    import eii_custodian.publicdata.busyness.review as review_mod
    import eii_custodian.publicdata.fetch.build as fetch_build

    seen: list[Path] = []
    real = review_mod.load_venues

    def wrapped(path: Path) -> tuple[dict[str, str], ...]:
        seen.append(Path(path))
        return real(path)

    monkeypatch.setattr(fetch_build, "_review_dir", lambda: review)
    monkeypatch.setattr(busy_build, "REVIEW", review)
    monkeypatch.setattr(review_mod, "load_venues", wrapped)
    monkeypatch.setattr(busy_build, "load_venues", wrapped)
    return seen


def _limit_counts(monkeypatch: pytest.MonkeyPatch) -> dict[str, int]:
    import eii_custodian.publicdata.busyness.build as busy_build

    counts = {"limit": 0, "reserve": 0}
    real_limit = busy_build.run_limit
    real_reserve = busy_build.CreditBudget.reserve

    def run_limit(environ: object) -> int:
        counts["limit"] += 1
        return real_limit(environ)

    def reserve(self: object, *args: object, **kwargs: object) -> bool:
        counts["reserve"] += 1
        return real_reserve(self, *args, **kwargs)

    monkeypatch.setattr(busy_build, "run_limit", run_limit)
    monkeypatch.setattr(busy_build.CreditBudget, "reserve", reserve)
    return counts


def _audit(
    cache: Path,
    entries: tuple[object, ...],
    env: dict[str, str],
    review: Path,
    *,
    receipts: dict[str, dict[str, object]] | None = None,
    source_tables: dict[str, list[str]] | None = None,
) -> dict[str, object]:
    from eii_custodian.publicdata.assembly_reports import gather_audit

    cache.mkdir(parents=True, exist_ok=True)
    build = context(cache, entries)
    build.environ = dict(env)
    build.review = _invented_review(review)
    if receipts:
        build.receipts.update(receipts)
    if source_tables:
        build.source_tables.update(source_tables)
    return gather_audit(build)


def _registry_entries() -> tuple[object, ...]:
    from eii_custodian.publicdata.fetch.registry import load_registry

    return load_registry()


def _entries_without_besttime() -> tuple[object, ...]:
    return tuple(row for row in _registry_entries() if row.kind != "besttime")


def _later(entry: object) -> object:
    return replace(
        entry,
        key="SYN-later-source",
        source_id="SYN-later-source",
        kind="https_file",
        skip_reason="SYN-later-skip",
        terms_url="",
        url="",
    )


def _names(directory: Path) -> tuple[str, ...]:
    if not directory.exists():
        return ()
    return tuple(
        sorted(
            path.relative_to(directory).as_posix()
            for path in directory.rglob("*")
            if path.is_file()
        )
    )


def _plant_held(
    cache: Path, entry: object, review: Path, env: dict[str, str], kind: str
) -> None:
    directory = cache / entry.key
    if kind in {"verified", "partial"}:
        run(entry, review, cache, env)
        if kind == "partial":
            (directory / "manifest.json").unlink()
        return
    if kind in {"memory_receipt", "memory_table"}:
        return
    directory.mkdir(parents=True, exist_ok=True)
    if kind == "manifest":
        (directory / "manifest.json").write_text("{}\n", encoding="utf-8")
    elif kind == "receipt":
        (directory / "held.meta.json").write_text("{}\n", encoding="utf-8")
    elif kind == "table":
        (directory / "held.jsonl").write_text("{}\n", encoding="utf-8")
    else:
        raise AssertionError(kind)


def _fetch(
    monkeypatch: pytest.MonkeyPatch,
    review: Path,
    cache: Path,
    entries: tuple[object, ...],
    env: dict[str, str],
    *,
    fetch_only: bool,
) -> tuple[object, list[Path], dict[str, int]]:
    from custodian.tests.support.fetch_build import run_build as support_run_build

    seen = _bind_fetch_review(monkeypatch, review)
    counts = _limit_counts(monkeypatch)
    try:
        outcome = support_run_build(
            entries,
            _refuse,
            cache,
            _clock,
            lambda delay: None,
            environ=env,
            _fetch_only=fetch_only,
        )
    except ValueError as exc:
        pytest.fail(str(exc))
    return outcome, seen, counts


def test_besttime_single_space_keyless_fetch_and_assembly_record_absence(
    tmp_path, monkeypatch
) -> None:
    """B2. One space is absent through the fetch log, with no limit or reserve."""
    entry, review, cache, env = setup(tmp_path)
    env.pop(LIMIT)
    env[PRIVATE] = " "
    env[PUBLIC] = " "
    outcome, seen, counts = _fetch(
        monkeypatch, review, cache, (entry,), env, fetch_only=True
    )
    assert outcome.failure is None
    assert f"SKIP {entry.key} {ABSENT}" in outcome.lines
    assert counts == {"limit": 0, "reserve": 0}
    assert seen
    assert set(seen) == {review / VENUE_FILE}
    assert not (cache / "busy_besttime" / "manifest.json").exists()
    audit = _audit(tmp_path / "audit", _registry_entries(), env, review)
    assert {
        "id": entry.key,
        "state": "NO_DATA",
        "reason": ABSENT,
        "caveat": CAVEAT,
    } in audit["completeness"]
    built = context(cache, (entry,))
    built.review = _invented_review(review)
    built.environ = dict(env)
    built.transport = _refuse
    built.busyness()
    record = json.loads((cache / "assembly" / "busyness.json").read_text())
    assert record["coverage"] == COVERAGE
    assert record["manifests"] == {}


def test_besttime_single_space_one_key_dispatch_fails_before_later_entry(
    tmp_path, monkeypatch
) -> None:
    """Dispatch-only incomplete pair. A direct call must not be required."""
    entry, review, cache, env = setup(tmp_path)
    env.pop(LIMIT)
    env[PRIVATE] = "SYN-private-key"
    env[PUBLIC] = " "
    outcome, seen, counts = _fetch(
        monkeypatch, review, cache, (entry, _later(entry)), env, fetch_only=True
    )
    assert outcome.failure is not None
    assert outcome.failure.check == INCOMPLETE
    assert counts == {"limit": 0, "reserve": 0}
    assert all("SYN-later-source" not in line for line in outcome.lines)
    text = (cache / "build-log.json").read_text(encoding="utf-8")
    assert "SYN-private-key" not in text
    assert "api_key_private=" not in text
    assert "api_key_public=" not in text
    assert seen
    assert set(seen) == {review / VENUE_FILE}
    built = context(tmp_path / "assembly", (entry,))
    built.review = _invented_review(review)
    built.environ = dict(env)
    built.transport = _refuse
    with pytest.raises(BuildInputError, match=rf"^{INCOMPLETE}$"):
        built.busyness()


def test_besttime_both_keys_defer_an_unreadable_venue_list(
    tmp_path, monkeypatch
) -> None:
    """Both keys keep the later entry ahead of the venue refusal."""
    entry, review, cache, env = setup(tmp_path)
    (review / VENUE_FILE).write_text("not-a-venue-list\n", encoding="utf-8")
    outcome, _seen, counts = _fetch(
        monkeypatch,
        review,
        cache,
        (entry, _later(entry)),
        env,
        fetch_only=False,
    )
    assert counts == {"limit": 0, "reserve": 0}
    text = "\n".join(outcome.lines)
    skip_at = text.find("SKIP SYN-later-source SYN-later-skip")
    fail_at = text.find("FAIL busy_besttime")
    assert skip_at != -1 and fail_at != -1 and skip_at < fail_at
    assert "SYN-invented-private" not in text
    assert "SYN-invented-public" not in text


def test_besttime_keyless_unreadable_venue_list_is_refused(
    tmp_path, monkeypatch
) -> None:
    """Keyless absence needs a readable venue list. A bad list is that review refusal."""
    entry, review, cache, env = setup(tmp_path)
    (review / VENUE_FILE).write_text("not-a-venue-list\n", encoding="utf-8")
    env.pop(PRIVATE, None)
    env.pop(PUBLIC, None)
    env.pop(LIMIT, None)
    outcome, _seen, counts = _fetch(
        monkeypatch, review, cache, (entry,), env, fetch_only=True
    )
    assert counts == {"limit": 0, "reserve": 0}
    assert outcome.failure is not None
    assert outcome.failure.check == "busy_besttime_venues.csv schema: wrong columns"
    assert ABSENT not in "\n".join(outcome.lines)


@pytest.mark.parametrize("surface", ["assembly", "audit"])
def test_besttime_without_an_eligible_entry_does_not_read_venues(
    tmp_path, monkeypatch, surface: str
) -> None:
    """No eligible BestTime entry means the venue file is not required."""
    entry, review, cache, env = setup(tmp_path)
    (review / VENUE_FILE).write_text("not-a-venue-list\n", encoding="utf-8")
    seen = _bind_fetch_review(monkeypatch, review)
    other = _later(entry)
    try:
        if surface == "assembly":
            build = context(cache, (other,))
            build.review = _invented_review(review)
            build.environ = {}
            build.transport = _refuse
            build.busyness()
            record = json.loads(
                (cache / "assembly" / "busyness.json").read_text(encoding="utf-8")
            )
            assert record["manifests"] == {}
            assert "coverage" not in record
        else:
            quiet = dict(env)
            quiet.pop(PRIVATE, None)
            quiet.pop(PUBLIC, None)
            _audit(cache, _entries_without_besttime(), quiet, review)
    except Exception as exc:
        pytest.fail(f"{type(exc).__name__}: {exc}")
    assert seen == []


@pytest.mark.parametrize(
    "kind",
    [
        "manifest",
        "receipt",
        "table",
        "partial",
        "memory_receipt",
        "memory_table",
        "verified",
    ],
)
def test_keyless_audit_does_not_label_held_evidence_absent(tmp_path, kind: str) -> None:
    """Each held artifact blocks a keyless absence until it is verified."""
    entry, review, cache, env = setup(tmp_path)
    _plant_held(cache, entry, review, env, kind)
    env.pop(PRIVATE, None)
    env.pop(PUBLIC, None)
    env.pop(LIMIT, None)
    directory = cache / entry.key
    before = _names(directory)
    receipts = {entry.key: {"sha256": "ab" * 32}} if kind == "memory_receipt" else None
    tables = {entry.key: ["pub_venue_busyness"]} if kind == "memory_table" else None
    audit = _audit(
        cache,
        _registry_entries(),
        env,
        review,
        receipts=receipts,
        source_tables=tables,
    )
    rows = [row for row in audit["completeness"] if row["id"] == entry.key]
    assert not any(row.get("reason") == ABSENT for row in rows)
    if kind == "verified":
        assert any(row["state"] == "in use" for row in rows)
    else:
        assert any(
            str(row["reason"]).startswith("source_receipt_missing") for row in rows
        )
        assert not any(row["state"] == "in use" for row in rows)
    assert _names(directory) == before


@pytest.mark.parametrize(
    "kind", ["manifest", "receipt", "table", "partial", "verified"]
)
def test_keyless_assembly_does_not_call_held_evidence_unmeasured(
    tmp_path, kind: str
) -> None:
    """Held evidence is verified or refused. It is not coverage for an absence."""
    entry, review, cache, env = setup(tmp_path)
    _plant_held(cache, entry, review, env, kind)
    env.pop(PRIVATE, None)
    env.pop(PUBLIC, None)
    env.pop(LIMIT, None)
    directory = cache / entry.key
    before = _names(directory)
    build = context(cache, (entry,))
    build.review = _invented_review(review)
    build.environ = dict(env)
    build.transport = _refuse
    if kind == "verified":
        build.busyness()
        record = json.loads((cache / "assembly" / "busyness.json").read_text())
        assert "coverage" not in record
        assert record["manifests"]
    else:
        with pytest.raises(AssemblyError, match=r"^assembly_output_invalid$"):
            build.busyness()
        recorded = cache / "assembly" / "busyness.json"
        if recorded.exists():
            assert COVERAGE not in recorded.read_text(encoding="utf-8")
    assert _names(directory) == before


@pytest.mark.parametrize(
    ("present", "missing"),
    [(PRIVATE, PUBLIC), (PUBLIC, PRIVATE)],
)
def test_besttime_bootstrap_one_key_keeps_the_base_refusal(
    tmp_path, present: str, missing: str
) -> None:
    """Bootstrap with one key still raises that key's base required refusal."""
    entry, review, cache, env = setup(tmp_path)
    kept = "SYN-" + present
    env[present] = kept
    env.pop(missing, None)
    with pytest.raises(ValueError, match=rf"^{missing}: required$") as caught:
        build_busyness(entry, _refuse, cache, _clock, env, review, bootstrap=True)
    assert type(caught.value) is ValueError
    assert kept not in str(caught.value)
    assert INCOMPLETE not in str(caught.value)
    assert not (cache / "busy_besttime" / "manifest.json").exists()
