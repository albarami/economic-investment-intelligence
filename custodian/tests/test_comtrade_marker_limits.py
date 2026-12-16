"""Coverage-only fetch tests with invented counts, limits and answers; no network."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path
from urllib.parse import parse_qsl, urlsplit

import pytest
from custodian.tests.fixtures.comtrade.invented import body_for, invented_entry
from custodian.tests.test_comtrade_basis_revisions import _policy

from eii_custodian.publicdata.comtrade.fetch import FetchResult, fetch_source
from eii_custodian.publicdata.comtrade.partition import initial_partitions, subdivide
from eii_custodian.publicdata.comtrade.policy import Policy, safe_url
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.transport import (
    AttemptResult,
    PreparedRequest,
    SlotSecrets,
)

INVENTED_LIMIT = 3
INVENTED_CHILD_RECORDS = 1


def _fetch(tmp_path, policy, *, records, count=None, split=False):
    """Use the existing response fixture; only count and marker presence vary."""
    requests = []

    def opener(request: PreparedRequest) -> AttemptResult:
        requests.append(request.url)
        query = dict(parse_qsl(urlsplit(request.url).query))
        size = INVENTED_CHILD_RECORDS if split and "product" in query else records
        loaded = json.loads(body_for(request, count=size, truncated=False))
        if count is not None:
            loaded["count"] = count
        if policy.response_schema.truncation_field is None:
            del loaded["truncated"]
        return AttemptResult("ok", json.dumps(loaded).encode())

    result = fetch_source(
        invented_entry(policy),
        tmp_path,
        lambda: "2099-01-01T00:00:00Z",
        lambda _seconds: None,
        opener,
        SlotSecrets("invented-primary", ""),
    )
    return result, requests, tmp_path / "un_comtrade"


def _urls(policy, partitions):
    return [safe_url(policy, item.descriptor(policy, "keyed")) for item in partitions]


def _assert_finished(result: FetchResult, folder: Path, *, marker: bool):
    assert result.failure is None
    raw = (folder / "manifest.json").read_bytes()
    assert result.digest == sha256_hex(raw)
    manifest = json.loads(raw)
    if marker:
        assert manifest["fetch_finished"] is True
        assert manifest.get("truncation_basis") == "not stated by the publisher"
        assert "complete" not in manifest
    else:
        assert manifest["complete"] is True
        assert "fetch_finished" not in manifest
    return manifest


def _assert_receipts(folder, manifest, *, keys, parents, records):
    """Check every accepted key, receipt hash and response's actual record count."""
    children = manifest["children"]
    assert {child["key"] for child in children} == keys
    assert len(children) == len(keys)
    receipts = list(folder.glob("*.meta.json"))
    assert len(receipts) == len(keys)
    for child in children:
        digest = child["receipt_sha256"]
        raw = (folder / f"{digest}.meta.json").read_bytes()
        assert sha256_hex(raw) == digest
        receipt = json.loads(raw)
        if "fetch_finished" in manifest:
            assert receipt.get("truncation_basis") == "not stated by the publisher"
        assert receipt["partition_key"] == child["key"]
        assert receipt["parent_key"] == parents[child["key"]]
        assert receipt["applied_limit"] == INVENTED_LIMIT
        assert receipt["count"] == records
        body = (folder / f"{digest}.json").read_bytes()
        assert receipt["sha256"] == child["sha256"] == sha256_hex(body)
        loaded = json.loads(body)
        assert len(loaded["data"]) == loaded["count"] == records


def _assert_refused(result, requests, folder, policy, check):
    assert result.failure is not None
    assert result.failure.check == check
    assert result.digest == ""
    # Exactly the first parent was sent: no split or child request occurred.
    initial = initial_partitions(policy)
    assert requests == _urls(policy, initial[:1])
    assert not list(folder.glob("*.meta.json"))
    assert not (folder / "manifest.json").exists()
    assert not (folder / "manifests").exists()
    state = json.loads((folder / "state.json").read_bytes())
    assert state["completed"] == []
    assert state["child_sha256"] == []
    assert state["pending"] == [item.key() for item in initial]


def test_below_limit_is_accepted_without_split(tmp_path):
    """(a) Two invented records below the invented cap of three finish the run."""
    policy = _policy(marker=True)
    assert policy.keyed_record_limit == INVENTED_LIMIT
    result, requests, folder = _fetch(tmp_path, policy, records=INVENTED_LIMIT - 1)
    manifest = _assert_finished(result, folder, marker=True)
    initial = initial_partitions(policy)
    assert requests == _urls(policy, initial)
    _assert_receipts(
        folder,
        manifest,
        keys={item.key() for item in initial},
        parents={item.key(): "" for item in initial},
        records=INVENTED_LIMIT - 1,
    )


@pytest.mark.parametrize(
    "declared", [INVENTED_LIMIT, INVENTED_LIMIT + 1], ids=["at-limit", "over-limit"]
)
def test_declared_count_alone_is_short_total(tmp_path, declared):
    """(b,c) A declared count with fewer actual records refuses before any split."""
    policy = _policy(marker=True)
    result, requests, folder = _fetch(
        tmp_path, policy, records=INVENTED_LIMIT - 1, count=declared
    )
    _assert_refused(result, requests, folder, policy, "short_total")
    assert result.failure.check not in {"truncation", "unresolved_truncation"}


@pytest.mark.parametrize("marker", [True, False], ids=["marker", "named-field"])
def test_at_limit_splits_and_never_stores_parent(tmp_path, marker):
    """(d) Both schema paths replace capped parents with accepted product children."""
    policy = _policy(marker=marker)
    result, requests, folder = _fetch(
        tmp_path, policy, records=INVENTED_LIMIT, split=True
    )
    manifest = _assert_finished(result, folder, marker=marker)
    initial = initial_partitions(policy)
    children = tuple(
        child for parent in initial for child in subdivide(policy, parent, "product")
    )
    # replace_pending appends children behind the other pending parent.
    assert requests == _urls(policy, (*initial, *children))
    parent_keys = {item.key() for item in initial}
    child_keys = {item.key() for item in children}
    assert {item["key"] for item in manifest["children"]}.isdisjoint(parent_keys)
    _assert_receipts(
        folder,
        manifest,
        keys=child_keys,
        parents={item.key(): item.parent_key for item in children},
        records=INVENTED_CHILD_RECORDS,
    )
    state = json.loads((folder / "state.json").read_bytes())
    assert set(state["completed"]) == child_keys
    assert {key for key, _digest in state["child_sha256"]} == child_keys
    assert set(state["completed"]).isdisjoint(parent_keys)
    assert state["pending"] == []


@pytest.mark.parametrize("marker", [True, False], ids=["marker", "named-field"])
def test_at_limit_without_subdivision_is_unresolved(tmp_path, marker):
    """(e) An indivisible exact cap refuses on both schema paths."""
    policy: Policy = replace(
        _policy(marker=marker), subdivision_fields=(), subdivision_values=()
    )
    result, requests, folder = _fetch(tmp_path, policy, records=INVENTED_LIMIT)
    _assert_refused(result, requests, folder, policy, "unresolved_truncation")


@pytest.mark.parametrize("marker", [True, False], ids=["marker", "named-field"])
def test_over_limit_is_truncation_without_split(tmp_path, marker):
    """(f) An answer holding four invented records exceeds the cap on both paths."""
    policy = _policy(marker=marker)
    result, requests, folder = _fetch(tmp_path, policy, records=INVENTED_LIMIT + 1)
    _assert_refused(result, requests, folder, policy, "truncation")
