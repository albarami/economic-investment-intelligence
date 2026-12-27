"""Batch-local verification on the existing invented mounted release."""

from collections import Counter
from dataclasses import replace

import pytest
from product.tests.test_mounted_release_http import loaded, mounted  # noqa: F401
from product.tests.test_release_artefact_projection import (
    artefact_mount as artefact_mount,
)
from product.tests.test_release_artefact_projection import (
    projection,
)

from eii_core.facts import Fact
from eii_product.api.public_layers import read_layer
from eii_product.api.release import Binding
from eii_product.assistant.playbooks.models import Bundle, Evidence
from eii_product.store.protocol import QueryResult
from eii_product.tools.public_context_tools import venue


@pytest.fixture
def batch(request, monkeypatch):
    client, store, _ = request.getfixturevalue("mounted")
    mount = client.app.state.release_mount
    result = venue(store, {"place_keys": ["INVENTED-venue-a"], "weekday": "monday"})
    assert len(result.facts) == 24
    monkeypatch.setattr(mount, "citations", {})
    mount.prepare_card(result)
    monkeypatch.setattr(mount, "emitted", {})
    monkeypatch.setattr(mount, "answered", {})
    return mount, store, result


def run_batch(mount, result, kind):
    if kind == "register":
        mount.register(
            [
                (f, Binding(metricKey="venue_busyness_index", qualifiers={}))
                for f in result.facts
            ]
        )
    elif kind == "prepare_answer":
        bundle = Bundle(
            release_id=mount.store.release_id,
            inputs={},
            steps=[{"payload": result.payload}],
            facts={
                f.fact_id: Evidence(f, "venue_busyness_index", [], [])
                for f in result.facts
            },
        )
        mount.prepare_answer(bundle)("INVENTED-seat")
    else:
        mount.prepare_card(result)()


@pytest.mark.parametrize("kind", ("register", "prepare_card", "prepare_answer"))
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
        assert counts == Counter(
            {"public_release_manifest": 1, "layer_night_lights_months": 0}
        )


@pytest.mark.parametrize("kind", ("register", "prepare_card", "prepare_answer"))
def test_changed_manifest_refuses_next_batch(batch, monkeypatch, kind):
    """Coverage-only: a previous batch never authorizes a later batch."""
    mount, store, result = batch
    run_batch(mount, replace(result, facts=result.facts[:1]), kind)
    before = dict(mount.emitted)
    answered_before = {seat: dict(facts) for seat, facts in mount.answered.items()}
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
    assert mount.answered == answered_before


@pytest.mark.parametrize("kind", ("register", "prepare_card", "prepare_answer"))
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
    assert mount.answered == {}


@pytest.mark.parametrize("kind", ("register", "prepare_card", "prepare_answer"))
def test_invalid_last_fact_admits_nothing(batch, kind):
    """Coverage-only: valid preceding facts do not survive a failed response."""
    mount, _, result = batch
    invalid = result.facts[-1].model_copy(update={"release_id": "ef" * 32})
    result = replace(result, facts=(*result.facts[:-1], invalid))
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        run_batch(mount, result, kind)
    assert mount.emitted == {}
    assert mount.answered == {}


def test_card_admission_waits_for_commit(batch):
    """Coverage-only: successful preparation still requires its commit callback."""
    mount, _, result = batch
    admit = mount.prepare_card(result)
    assert mount.emitted == {}
    assert mount.answered == {}
    admit()
    assert set(mount.emitted) == {f.fact_id for f in result.facts}


def test_layer_summary_reads_once_per_batch(batch, monkeypatch):
    """Behaviour: the layer entry point shares checked's batch summary."""
    mount, store, _ = batch
    body = read_layer(store, "night_lights")
    assert len(body["facts"]) > 1
    fetch = store.fetch
    counts = Counter()

    def recorded(query, params):
        if query.name in {"public_release_manifest", "layer_night_lights_months"}:
            counts[query.name] += 1
        return fetch(query, params)

    monkeypatch.setattr(store, "fetch", recorded)
    assert mount.layer(body) == body
    assert counts == Counter(
        {"public_release_manifest": 1, "layer_night_lights_months": 0}
    )


def test_direct_project_verifies_each_call(batch, monkeypatch):
    """Coverage-only: direct projections still verify the live manifest."""
    mount, store, result = batch
    fetch = store.fetch
    counts = Counter()

    def recorded(query, params):
        counts[query.name] += 1
        return fetch(query, params)

    monkeypatch.setattr(store, "fetch", recorded)
    fact = Fact.model_validate(result.facts[0].model_dump())
    binding = Binding(metricKey="venue_busyness_index", qualifiers={})
    first = mount.project(fact, binding)
    assert mount.project(fact, binding) == first
    assert counts["public_release_manifest"] == 2
    assert counts["layer_night_lights_months"] == 0


def test_mixed_artefact_batch_reads_summary_once(artefact_mount, monkeypatch):
    """Behaviour: artefact projections retain the batch summary read."""
    mount, _ = artefact_mount
    artefact = projection(mount)
    body = read_layer(mount.store, "public_places")
    regular = (
        Fact.model_validate(body["facts"][0]),
        Binding(metricKey="place_listing", qualifiers={}),
    )
    fetch = mount.store.fetch
    counts = Counter()

    def recorded(query, params):
        if query.name in {"public_release_manifest", "layer_night_lights_months"}:
            counts[query.name] += 1
        return fetch(query, params)

    monkeypatch.setattr(mount.store, "fetch", recorded)
    mount.register([regular, artefact])
    assert counts == Counter(
        {"public_release_manifest": 1, "layer_night_lights_months": 0}
    )


@pytest.mark.parametrize(
    "kind", ("register", "prepare_card", "prepare_answer", "layer")
)
def test_empty_batch_reads_no_summary(batch, monkeypatch, kind):
    """Coverage-only: an empty response does not verify the manifest."""
    mount, store, result = batch
    fetch = store.fetch
    counts = Counter()

    def recorded(query, params):
        if query.name in {"public_release_manifest", "layer_night_lights_months"}:
            counts[query.name] += 1
        return fetch(query, params)

    monkeypatch.setattr(store, "fetch", recorded)
    if kind == "layer":
        body = {"payload": {"layers": []}, "facts": []}
        assert mount.layer(body) == body
    else:
        assert run_batch(mount, replace(result, facts=()), kind) is None
    assert counts == {}
    assert mount.emitted == {}
    assert not any(mount.answered.values())
