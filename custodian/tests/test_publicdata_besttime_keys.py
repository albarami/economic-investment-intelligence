"""Ordinary BestTime key states. Invented venues and SYN- keys only.

B1 to B8 of S2-BUSYFIX.b1. A transport that is not the both-keys case fails
the test if it is called.
"""

import hashlib
import json

import pytest
from custodian.tests.test_production_adapters import context
from custodian.tests.test_publicdata_besttime_build import run, setup
from custodian.tests.test_publicdata_besttime_parse import encode, forecast, query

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


def test_besttime_keyless_ordinary_records_absence(tmp_path) -> None:
    """B1. Neither key: no failure, no request, no manifest, skip, NO_DATA."""
    from custodian.tests.support.fetch_build import run_build as support_run_build

    from eii_custodian.publicdata.assembly_reports import gather_audit
    from eii_custodian.publicdata.fetch.registry import load_registry

    entry, review, cache, env = setup(tmp_path)
    del env[PRIVATE]
    del env[PUBLIC]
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
    )
    assert outcome.failure is None
    assert f"SKIP {entry.key} {ABSENT}" in outcome.lines
    assert not any(line.startswith(f"FAIL {entry.key}") for line in outcome.lines)
    audit_cache = tmp_path / "audit"
    audit_cache.mkdir()
    build = context(audit_cache, load_registry())
    build.environ = env
    audit = gather_audit(build)
    assert {
        "id": entry.key,
        "state": "NO_DATA",
        "reason": ABSENT,
        "caveat": CAVEAT,
    } in audit["completeness"]


def test_besttime_blank_keys_without_limit_are_absent(tmp_path) -> None:
    """B2. Spaces-only keys and no run limit match the keyless absence."""
    entry, review, cache, env = setup(tmp_path)
    env.pop(LIMIT)
    env[PRIVATE] = "   "
    env[PUBLIC] = "   "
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

    def wrapped(entry_arg, transport, cache_arg, clock, environ):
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
    from eii_custodian.publicdata.assembly_reports import gather_audit
    from eii_custodian.publicdata.fetch.registry import load_registry

    entry, _review, cache, env = setup(tmp_path)
    del env[PRIVATE]
    del env[PUBLIC]
    calls: list[int] = []
    real = build_mod.build_busyness

    def wrapped(*args, **kwargs):
        calls.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(build_mod, "build_busyness", wrapped)
    build = context(cache, (entry,))
    build.environ = env
    build.transport = _refuse
    build.busyness()
    assert calls == []
    record = json.loads((cache / "assembly" / "busyness.json").read_text())
    assert record["manifests"] == {}
    assert record["tables"] == {}
    assert record["coverage"] == COVERAGE
    assert not (cache / "busy_besttime" / "manifest.json").exists()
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
