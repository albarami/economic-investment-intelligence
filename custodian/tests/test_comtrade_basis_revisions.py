"""X6/X7 behaviour and coverage, with invented values only; no publisher answers."""

import json
from dataclasses import asdict
from types import SimpleNamespace

import pytest
from custodian.tests.fixtures.comtrade.invented import (
    REVISION,
    body_for,
    invented_entry,
    invented_policy,
    policy_document,
    trusted_source,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.assembly_native import read_native
from eii_custodian.publicdata.comtrade.assemble import assemble
from eii_custodian.publicdata.comtrade.fetch import fetch_source
from eii_custodian.publicdata.comtrade.parse import ParseError, parse_body
from eii_custodian.publicdata.comtrade.partition import initial_partitions
from eii_custodian.publicdata.comtrade.policy import (
    Policy,
    PolicyError,
    SafeRefusal,
    parse_policy,
    policy_sha256,
    safe_url,
    selection_sha256,
)
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.transport import (
    AttemptResult,
    PreparedRequest,
    SlotSecrets,
)

NOT_STATED = {"basis": "not_stated_by_publisher"}
OTHER = "HS-INVENTED-OTHER"


def _parse(raw):
    try:
        return parse_policy(raw)
    except PolicyError as exc:
        return exc.detail


def _policy(*, revisions=None, marker=False):
    raw = policy_document(frequencies=["annual"], periods=["2099"], flows=["flow-in"])
    if revisions is not None:
        raw.pop("classification_revision", None)
        raw["classification_revisions"] = revisions
    if marker:
        raw["response_schema"]["truncation_field"] = NOT_STATED.copy()
    parsed = _parse(raw)
    assert isinstance(parsed, Policy), parsed
    return parsed


def _descriptor(policy):
    return initial_partitions(policy)[0].descriptor(policy, "keyed")


def _body(policy, *, revisions=None, marker=False, flag=None, request=None):
    if request is None:
        request = PreparedRequest(
            safe_url(policy, _descriptor(policy)), "", "", "invented"
        )
    loaded = json.loads(body_for(request))
    if revisions is not None:
        original = loaded["data"][0]
        loaded["data"] = [dict(original, classificationRevision=r) for r in revisions]
        loaded["count"] = len(revisions)
    if marker:
        loaded.pop("truncated")
        loaded["elapsedTime"] = "invented-elapsed"
    elif flag is not None:
        loaded["truncated"] = flag
    return json.dumps(loaded).encode()


def _read(body, policy):
    try:
        return parse_body(
            body,
            policy,
            _descriptor(policy),
            source_version=policy.version,
            receipt_sha256="invented-receipt",
        )
    except ParseError as exc:
        return exc.check


def test_missing_truncation_basis():
    raw = policy_document()
    del raw["response_schema"]["truncation_field"]
    assert _parse(raw) == "truncation_basis_missing"


@pytest.mark.parametrize(
    "invalid",
    [
        "",
        None,
        False,
        [],
        {},
        {"basis": "invented-other"},
        {"basis": "not_stated_by_publisher", "extra": True},
    ],
)
def test_invalid_truncation_basis(invalid):
    raw = policy_document()
    raw["response_schema"]["truncation_field"] = invalid
    assert _parse(raw) == "truncation_basis_invalid"


@pytest.mark.parametrize(
    "ignored", [None, True, False, "invented-invalid", {"basis": "invented"}]
)
def test_marker_reads_no_truncation_field(ignored):
    policy = _policy(marker=True)
    loaded = json.loads(_body(policy, marker=True))
    loaded["truncated"] = ignored
    loaded["not_stated_by_publisher"] = ignored
    result = _read(json.dumps(loaded).encode(), policy)
    assert not isinstance(result, str), result
    assert result.truncated is None
    assert result.raw_count == 1


def test_marker_keeps_count_validation_separate():
    policy = _policy(marker=True)
    loaded = json.loads(_body(policy, marker=True))
    loaded["count"] = 2  # invented mismatch, never a truncation signal
    assert _read(json.dumps(loaded).encode(), policy) == "short_total"


@pytest.mark.parametrize("flag", [True, False])
def test_named_boolean_path_unchanged(flag):
    policy = invented_policy()
    result = _read(_body(policy, flag=flag), policy)
    assert not isinstance(result, str), result
    assert result.truncated is flag


def test_named_nonboolean_still_refuses():
    policy = invented_policy()
    assert _read(_body(policy, flag="invented-invalid"), policy) == "truncation_flag"


def _fetch(tmp_path, policy, *, marker=False, revisions=None):
    def opener(request):
        return AttemptResult(
            "ok", _body(policy, request=request, marker=marker, revisions=revisions)
        )

    result = fetch_source(
        invented_entry(policy),
        tmp_path,
        lambda: "2099-01-01T00:00:00Z",
        lambda _seconds: None,
        opener,
        SlotSecrets("invented-primary", ""),
    )
    assert result.failure is None
    return result


def test_marker_manifest_does_not_claim_complete(tmp_path):
    policy = _policy(marker=True)
    result = _fetch(tmp_path, policy, marker=True)
    folder = tmp_path / "un_comtrade"
    manifest = json.loads((folder / "manifest.json").read_bytes())
    assert manifest["truncation_basis"] == "not stated by the publisher"
    assert "complete" not in manifest
    assert manifest["fetch_finished"] is True
    released = assemble(
        tmp_path,
        "un_comtrade",
        policy,
        manifest_sha256=result.digest,
        **trusted_source(policy),
    )
    assert len(released.rows) == 4


def test_marker_unfinished_manifest_refuses(tmp_path):
    policy = _policy(marker=True)
    _fetch(tmp_path, policy, marker=True)
    folder = tmp_path / "un_comtrade"
    manifest = json.loads((folder / "manifest.json").read_bytes())
    del manifest["fetch_finished"]
    raw = json.dumps(manifest).encode()
    digest = sha256_hex(raw)
    (folder / "manifests" / f"{digest}.json").write_bytes(raw)
    with pytest.raises(SafeRefusal) as caught:
        assemble(
            tmp_path,
            "un_comtrade",
            policy,
            manifest_sha256=digest,
            **trusted_source(policy),
        )
    assert caught.value.check == "manifest_incomplete"


@pytest.mark.parametrize(
    "value,reason",
    [(None, "truncation_basis_missing"), ("other", "truncation_basis_invalid")],
)
def test_marker_manifest_requires_basis(tmp_path, value, reason):
    from custodian.tests.snapshot_fixture import manifest as publish_manifest

    policy = _policy(marker=True)
    _fetch(tmp_path, policy, marker=True)
    folder = tmp_path / "un_comtrade"
    manifest = json.loads((folder / "manifest.json").read_bytes())
    if value is None:
        del manifest["truncation_basis"]
    else:
        manifest["truncation_basis"] = value
    digest = publish_manifest(folder, json.dumps(manifest).encode())
    with pytest.raises(SafeRefusal) as caught:
        assemble(
            tmp_path,
            folder.name,
            policy,
            manifest_sha256=digest,
            **trusted_source(policy),
        )
    assert caught.value.check == reason


def test_marker_receipt_words(tmp_path):
    policy = _policy(marker=True)
    _fetch(tmp_path, policy, marker=True)
    folder = tmp_path / "un_comtrade"
    manifest = json.loads((folder / "manifest.json").read_bytes())
    for child in manifest["children"]:
        side = json.loads(
            (folder / f"{child['receipt_sha256']}.meta.json").read_bytes()
        )
        assert side["truncation_basis"] == "not stated by the publisher"
        assert "complete" not in side


@pytest.mark.parametrize(
    "invalid", [[], [REVISION, REVISION], "HS-INVENTED", [None], [""], None]
)
def test_invalid_revision_set(invalid):
    raw = policy_document()
    raw.pop("classification_revision", None)
    raw["classification_revisions"] = invalid
    assert _parse(raw) == "classification_revisions"


def test_admitted_revisions_survive_to_release_table(tmp_path):
    policy = _policy(revisions=[OTHER, REVISION])
    result = _fetch(tmp_path, policy, revisions=[REVISION, OTHER])
    released = assemble(
        tmp_path,
        "un_comtrade",
        policy,
        manifest_sha256=result.digest,
        **trusted_source(policy),
    )
    tables = {}
    build = SimpleNamespace(
        cache=tmp_path,
        receipts={},
        files={},
        table=lambda name, rows, keys: tables.update({name: rows}),
    )
    read_native(build, invented_entry(policy), result.digest)
    table = tables["pub_comtrade_trade"]
    assert table == [asdict(row) for row in released.rows]
    assert len(table) == 8  # invented: two roles, two revisions, two measures
    assert {row["classification_revision"] for row in table} == {REVISION, OTHER}
    assert len({row.full_key() for row in released.rows}) == 8
    assert {row["value"] for row in table if row["measure"] == "trade_value"} == {
        released.rows[0].value
    }
    assert all(row["receipt_sha256"] for row in table)


def test_outside_revision_set_refuses():
    policy = _policy(revisions=[REVISION, OTHER])
    assert (
        _read(_body(policy, revisions=["HS-INVENTED-OUTSIDE"]), policy)
        == "selection_membership"
    )


def test_revision_set_identity():
    forward = _policy(revisions=[REVISION, OTHER])
    reverse = _policy(revisions=[OTHER, REVISION])
    different = _policy(revisions=[REVISION, "HS-INVENTED-DIFFERENT"])
    assert (
        forward.classification_revisions
        == reverse.classification_revisions
        == tuple(sorted([REVISION, OTHER]))
    )
    assert policy_sha256(forward) == policy_sha256(reverse)
    assert selection_sha256(forward) == selection_sha256(reverse)
    assert selection_sha256(forward) != selection_sha256(different)
    assert _descriptor(forward).endpoint_id() == _descriptor(reverse).endpoint_id()
    assert _descriptor(forward).endpoint_id() != _descriptor(different).endpoint_id()
    assert safe_url(forward, _descriptor(forward)) == safe_url(
        different, _descriptor(different)
    )


@settings(max_examples=12, database=None, derandomize=True)
@given(
    st.lists(
        st.sampled_from(["HS-INVENTED-A", "HS-INVENTED-B", "HS-INVENTED-C"]),
        min_size=1,
        unique=True,
    )
)
def test_revision_permutation_identity(revisions):
    first = _policy(revisions=revisions)
    second = _policy(revisions=list(reversed(revisions)))
    assert selection_sha256(first) == selection_sha256(second)
    assert _descriptor(first).endpoint_id() == _descriptor(second).endpoint_id()
