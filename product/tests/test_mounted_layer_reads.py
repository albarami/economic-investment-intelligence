"""Request-local work on invented Public rows and the mounted cards release."""

from hashlib import sha256
from unittest.mock import patch

import pytest
from product.tests.public_layer_render_fixture import seed_contract_rows
from product.tests.test_mounted_release_http import loaded as loaded
from product.tests.test_mounted_release_http import mounted as mounted
from product.tests.test_public_layer_fetch_counts import _count_fetches, _hold_layer
from product.tests.test_release_summary_once import batch as batch
from product.tests.test_tools_http import service as service
from pydantic import ValidationError
from starlette.responses import JSONResponse

from eii_core.facts import Fact
from eii_product.api.public_layers import METRICS, PUBLIC_LAYER_KEYS, read_layer
from eii_product.api.release import Binding
from eii_product.store.protocol import QueryResult


@pytest.fixture
def layer_batch(mounted, monkeypatch):
    client, store, _ = mounted
    mount = client.app.state.release_mount
    monkeypatch.setattr(mount, "emitted", {})
    body = read_layer(store, "night_lights")
    binding = Binding(metricKey=METRICS["night_lights"], qualifiers={})
    facts = [Fact.model_validate(row) for row in body["facts"]]
    assert len({fact.fact_id for fact in facts}) == 4
    assert len({fact.lineage_ref for fact in facts}) == 1
    return mount, [(fact, binding) for fact in facts]


def _refuses(mount, pairs, reason):
    before = dict(mount.emitted)
    with pytest.raises(ValueError, match=f"^{reason}$"):
        mount.register(pairs)
    assert mount.emitted == before


def test_a1_one_chain_at_both_batch_sizes(layer_batch, monkeypatch):
    mount, pairs = layer_batch
    names = _count_fetches(mount.store, monkeypatch)
    counts = []
    for group in (pairs[:2], pairs):
        names.clear()
        mount.register(group)
        counts.append(
            (names.count("sector_facts_lineage"), names.count("sector_facts_sources"))
        )
    assert counts == [(1, 1), (1, 1)]


@pytest.mark.parametrize(
    "field,value",
    [
        ("release_id", "ef" * 32),
        ("provenance", "synthetic"),
        ("input_classes", ["synthetic"]),
    ],
)
def test_a2_late_fact_refused_atomically(layer_batch, field, value):
    mount, pairs = layer_batch
    fact, binding = pairs[-1]
    pairs[-1] = fact.model_copy(update={field: value}), binding
    _refuses(mount, pairs, "chain_refused")


def test_a3_late_metric_refused_atomically(layer_batch):
    mount, pairs = layer_batch
    pairs[-1] = pairs[-1][0], Binding(metricKey="INVENTED-unknown", qualifiers={})
    _refuses(mount, pairs, "metric_unbound")


@pytest.mark.parametrize("missing_credit", [True, False], ids=["credit", "held"])
def test_a4_broken_second_chain(layer_batch, monkeypatch, missing_credit):
    mount, pairs = layer_batch
    place = Fact.model_validate(read_layer(mount.store, "public_places")["facts"][0])
    pairs.append((place, Binding(metricKey=METRICS["public_places"], qualifiers={})))
    assert place.lineage_ref != pairs[0][0].lineage_ref
    source_id = next(
        row["source_id"]
        for row in mount.rows["fact_lineage"]
        if row["lineage_id"] == place.lineage_ref
    )
    held = next(r for r in mount.rows["source_registry"] if r["source_id"] == source_id)
    if missing_credit:
        # The held row agrees, so only the credit validator can refuse this.
        monkeypatch.setitem(held, "terms_words", "")
        fetch = mount.store.fetch

        def without_credit(query, params):
            result = fetch(query, params)
            if (
                query.name != "sector_facts_sources"
                or source_id not in params["sources"]
            ):
                return result
            index = result.columns.index("terms_words")
            return QueryResult(
                result.columns,
                tuple((*row[:index], "", *row[index + 1 :]) for row in result.rows),
            )

        monkeypatch.setattr(mount.store, "fetch", without_credit)
    else:
        monkeypatch.setitem(held, "terms_words", "INVENTED other credit")
    _refuses(mount, pairs, "chain_refused")


@pytest.mark.parametrize("missing", [True, False], ids=["missing", "wrong_date"])
def test_a5_busyness_needs_its_own_citation(batch, missing):
    mount, _, result = batch
    binding = Binding(metricKey="venue_busyness_index", qualifiers={})
    first, second = result.facts[:2]
    assert first.lineage_ref == second.lineage_ref and first.fact_id != second.fact_id
    if missing:
        del mount.citations[second.fact_id]
    else:
        mount.citations[second.fact_id]["rowRetrievalDate"] = "2020-01-01"
    _refuses(mount, [(first, binding), (second, binding)], "row_citation_missing")


def test_a6_next_answer_reads_lineage_again(layer_batch, monkeypatch):
    mount, pairs = layer_batch
    mount.register(pairs)
    assert set(mount.emitted) == {f.fact_id for f, _ in pairs}
    fetch = mount.store.fetch

    def no_lineage(query, params):
        result = fetch(query, params)
        if query.name == "sector_facts_lineage":
            return QueryResult(result.columns, ())
        return result

    monkeypatch.setattr(mount.store, "fetch", no_lineage)
    _refuses(mount, pairs, "chain_refused")


@pytest.mark.parametrize("key", PUBLIC_LAYER_KEYS)
def test_a7_mounted_http_preserves_whole_layer(mounted, key):
    client, store, _ = mounted
    expected = JSONResponse(read_layer(store, key))
    response = client.get("/api/layers/" + key)
    assert response.status_code == 200
    assert response.content == expected.body


@pytest.fixture
def repeated_places(service):
    client, _, store, _ = service
    seed_contract_rows(store)
    _hold_layer(store, "public_places", 4, True)
    return client, store


def test_c1_strict_date_once_per_answer(repeated_places):
    client, store = repeated_places
    release = store.tables["pub_place_fsq"][0]["source_release"]
    for _ in range(2):
        with patch.object(
            Fact, "model_validate", wraps=Fact.model_validate
        ) as validate:
            response = client.get("/api/layers/public_places")
        assert response.status_code == 200
        # Whole HTTP body captured from the same four pairs before deduplication.
        assert sha256(response.content).hexdigest() == (
            "287399033d8762a4ba559d2b74d237f4f3cad556dd5a4856637c90b414de0846"
        )
        dates = [
            call.args[0]["value"]
            for call in validate.call_args_list
            if call.args[0]["unit"] == "calendar_date"
        ]
        assert dates == [release]


@pytest.mark.parametrize(
    "date,error,reason",
    [
        ("2025-02-29", ValidationError, "calendar_date_invalid"),
        ("2025-02-28", ValueError, "^source_release_conflict$"),
    ],
)
def test_c2_last_release_still_checked(repeated_places, date, error, reason):
    _, store = repeated_places
    store.tables["pub_place_fsq"][-1]["source_release"] = date
    with pytest.raises(error, match=reason):
        read_layer(store, "public_places")
