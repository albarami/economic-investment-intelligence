"""Batch-local verification on the existing invented mounted release."""

from collections import Counter
from dataclasses import replace

import pytest
from product.tests.test_mounted_release_http import loaded, mounted  # noqa: F401

from eii_product.api.release import Binding
from eii_product.store.protocol import QueryResult
from eii_product.tools.public_context_tools import venue


@pytest.fixture
def batch(request, monkeypatch):
    client, store, _ = request.getfixturevalue("mounted")
    mount = client.app.state.release_mount
    result = venue(store, {"place_keys": ["INVENTED-venue-a"], "weekday": "monday"})
    assert len(result.facts) > 1
    monkeypatch.setattr(mount, "citations", {})
    mount.prepare_card(result)
    monkeypatch.setattr(mount, "emitted", {})
    return mount, store, result


def run_batch(mount, result, kind):
    if kind == "register":
        mount.register(
            [
                (f, Binding(metricKey="venue_busyness_index", qualifiers={}))
                for f in result.facts
            ]
        )
    else:
        mount.prepare_card(result)()


@pytest.mark.parametrize("kind", ("register", "prepare_card"))
def test_summary_reads_once_per_batch(batch, monkeypatch, kind):
    """Behaviour: only the two summary query counts are independent of N."""
    mount, store, result = batch
    fetch = store.fetch
    counts = Counter()

    def recorded(query, params):
        if query.name in {"public_release_manifest", "layer_night_lights_months"}:
            counts[query.name] += 1
        return fetch(query, params)

    monkeypatch.setattr(store, "fetch", recorded)
    for facts in (result.facts[:1], result.facts):
        counts.clear()
        run_batch(mount, replace(result, facts=facts), kind)
        assert counts == {"public_release_manifest": 1, "layer_night_lights_months": 1}


@pytest.mark.parametrize("kind", ("register", "prepare_card"))
def test_changed_manifest_refuses_next_batch(batch, monkeypatch, kind):
    """Coverage-only: a previous batch never authorizes a later batch."""
    mount, store, result = batch
    run_batch(mount, replace(result, facts=result.facts[:1]), kind)
    before = dict(mount.emitted)
    fetch = store.fetch

    def changed(query, params):
        found = fetch(query, params)
        if query.name == "public_release_manifest":
            return QueryResult(found.columns, ())
        return found

    monkeypatch.setattr(store, "fetch", changed)
    with pytest.raises(ValueError, match=r"^mount_unverified$"):
        run_batch(mount, result, kind)
    assert mount.emitted == before


@pytest.mark.parametrize("kind", ("register", "prepare_card"))
def test_batch_requires_table_in_summary(batch, monkeypatch, kind):
    """Coverage-only: isolate membership from manifest and lineage integrity."""
    mount, _, result = batch
    summary = mount.summary()
    summary["tables"] = [
        row for row in summary["tables"] if row["tableName"] != "pub_venue_busyness"
    ]
    monkeypatch.setattr(mount, "summary", lambda: summary)
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        run_batch(mount, result, kind)
    assert mount.emitted == {}


@pytest.mark.parametrize("kind", ("register", "prepare_card"))
def test_invalid_last_fact_admits_nothing(batch, kind):
    """Coverage-only: valid preceding facts do not survive a failed response."""
    mount, _, result = batch
    invalid = result.facts[-1].model_copy(update={"release_id": "ef" * 32})
    result = replace(result, facts=(*result.facts[:-1], invalid))
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        run_batch(mount, result, kind)
    assert mount.emitted == {}


def test_card_admission_waits_for_commit(batch):
    """Coverage-only: successful preparation still requires its commit callback."""
    mount, _, result = batch
    admit = mount.prepare_card(result)
    assert mount.emitted == {}
    admit()
    assert set(mount.emitted) == {f.fact_id for f in result.facts}
