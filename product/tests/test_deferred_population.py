"""D29: sealed population absence preserves the invented site-check story."""

import json
from types import SimpleNamespace

import pytest
from fastapi import Request
from product.tests.test_tools_http import service as service
from product.tests.test_tools_http import shape_area

from eii_product.store.protocol import StoreRefusal
from eii_product.tools.registry import public_card_descriptors

DEFERRED = {"pub_pop_agesex_grid", "pub_trade_ext"}


@pytest.fixture(autouse=True)
def local_dependencies(service, monkeypatch):
    client, _, _, _ = service
    contexts = client.app.state.area_contexts

    async def context(request: Request):
        # Use the real context builder on the ASGI loop; no worker thread is
        # needed for this in-memory fixture's synchronous cookie lookup.
        return contexts.dependency(request)

    client.app.dependency_overrides[contexts.dependency] = context
    # The cards store projects card queries only. Unrelated activity and sector
    # steps are stand-ins, as in test_playbook_routing_http; the night card runs.
    monkeypatch.setattr(
        "eii_product.assistant.playbooks.engine.resolve",
        lambda *args: SimpleNamespace(status="NO_DATA", payload=None),
    )
    monkeypatch.setattr(
        "eii_product.assistant.playbooks.engine.sector_facts",
        lambda *args: {"status": "NO_DATA", "payload": {}, "facts": [], "blocks": []},
    )


def omit_deferred(store):
    for table in DEFERRED:
        store.tables.pop(table, None)
    for table in ("release_manifest", "fact_lineage"):
        store.tables[table] = [
            row for row in store.tables[table] if row["table_name"] not in DEFERRED
        ]


def story(client, lang):
    response = client.post(
        "/api/playbooks/site_check",
        json={
            "activity": "INVENTED-activity",
            "lang": lang,
            "pin": {"lat": 1, "lon": 1},
            "mode": "distance",
            "cutoff": 500,
        },
    )
    assert response.status_code == 202, response.text
    events = client.get(response.json()["events_url"])
    assert events.status_code == 200
    return [
        (part.split("event: ")[1].split("\r\n")[0], json.loads(part.split("data: ")[1]))
        for part in events.text.split("\r\n\r\n")
        if "event: " in part
    ]


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_site_check_without_d29_tables_keeps_evidence_and_events(service, lang):
    client, ledger, store, _ = service
    before = story(client, lang)
    assert any(
        kind == "evidence" and data["kind"] == "population_age_sex" and data["facts"]
        for kind, data in before
    )
    omit_deferred(store)
    assert not DEFERRED.intersection(store.tables)
    assert not DEFERRED.intersection(
        row["table_name"] for row in store.tables["release_manifest"]
    )
    after = story(client, lang)
    assert [kind for kind, _ in after] == [kind for kind, _ in before]
    assert after[-1][0] == "done"
    assert after[-1][1]["brief"] == before[-1][1]["brief"]
    assert [data for kind, data in after if kind == "stage"] == [
        data for kind, data in before if kind == "stage"
    ]

    def other_evidence(events):
        return [
            data
            for kind, data in events
            if kind == "evidence" and data["kind"] != "population_age_sex"
        ]

    assert other_evidence(after) == other_evidence(before)
    assert any(data["facts"] for data in other_evidence(after))
    population = next(
        data
        for kind, data in after
        if kind == "evidence" and data["kind"] == "population_age_sex"
    )
    assert population["status"] == "NO_DATA"
    assert population["template_key"] == "no_data"
    assert population["facts"] == population["fact_ids"] == []
    assert "evidence_status" not in population
    assert ledger.rows()[-1]["status"] == "NO_DATA"
    assert ledger.rows()[-1]["fact_ids"] == []
    assert (
        next(data for kind, data in after if kind == "status")["writer"] == "template"
    )


def test_population_tool_without_d29_tables_returns_no_number(service):
    client, ledger, store, _ = service
    area = shape_area(client)
    omit_deferred(store)
    response = client.post(
        "/api/tools/population_age_sex", json={"area_id": area, "split": "none"}
    )
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["status"] == "NO_DATA"
    assert result["facts"] == []
    assert result["payload"] == {
        "entries": [{"status": "NO_DATA", "reason_key": "missing_input"}]
    }
    assert ledger.rows()[-1]["status"] == "NO_DATA"


@pytest.mark.parametrize("plant", ["missing", "broken"])
def test_present_population_still_requires_lineage(service, plant):
    client, ledger, store, _ = service
    if plant == "missing":
        store.tables["fact_lineage"] = [
            row
            for row in store.tables["fact_lineage"]
            if row["table_name"] != "pub_pop_agesex_grid"
        ]
    else:
        for row in store.tables["fact_lineage"]:
            if row["table_name"] == "pub_pop_agesex_grid":
                row["source_id"] = "INVENTED-absent-source"
    response = client.post(
        "/api/playbooks/site_check",
        json={
            "activity": "INVENTED-activity",
            "lang": "en",
            "pin": {"lat": 1, "lon": 1},
            "mode": "distance",
            "cutoff": 500,
        },
    )
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL"
    assert response.json()["error"]["message_key"] == (
        "missing_input" if plant == "missing" else "source_missing"
    )
    assert ledger.rows() == []


def test_population_manifest_failure_is_not_no_data(service, monkeypatch):
    client, ledger, store, _ = service
    area = shape_area(client)
    before = ledger.rows()
    fetch = store.fetch

    def unavailable(query, params):
        if query.name == "public_release_manifest":
            raise StoreRefusal("STORE_UNAVAILABLE")
        return fetch(query, params)

    monkeypatch.setattr(store, "fetch", unavailable)
    response = client.post(
        "/api/tools/population_age_sex", json={"area_id": area, "split": "none"}
    )
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "STORE_UNAVAILABLE"
    assert ledger.rows() == before


def test_population_owns_manifest_read(service):
    client, _, _, _ = service
    context = client.app.state.area_contexts.for_playbook("site_check")
    descriptor = next(
        item
        for item in public_card_descriptors(context)
        if item.key == "population_age_sex"
    )
    assert "public_release_manifest" in descriptor.queries
