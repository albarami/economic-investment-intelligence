"""Mounted PUB-49 points, listing facts and area snapshots, all invented."""

from datetime import date
from decimal import Decimal
from unittest.mock import patch

import pytest
from product.tests.test_tools_http import service as service
from public_release_fixture import fixture_tables

from eii_core.calc import scan_places
from eii_product.api.public_layers import public_point_snapshot
from eii_product.store.protocol import QueryResult

_LAYER = "/api/layers/public_places"
_CHECK = "scan_places_verification"
_OPEN = "verified_open"
_CLOSED = "closed_or_moved"


def _seed(store, context, *statuses, confidence=Decimal("0.9000")):
    point = dict(
        store.tables["pub_place"][0], display_context=context, confidence=confidence
    )
    check = store.tables["pub_place_verification"][0]
    store.tables["pub_place_fsq"] = []
    store.tables["pub_place"] = [point]
    store.tables["pub_place_verification"] = [
        dict(
            check,
            place_id=point["place_id"],
            check_date=date(2026, 1, i),
            status=status,
        )
        for i, status in enumerate(statuses, 1)
    ]
    return point


def _assert_listing(client, point, *, shown, refusal=None):
    response = client.get(_LAYER)
    assert response.status_code == 200
    body = response.json()
    features = body["payload"]["layers"][0]["features"]
    expected = ["public_places:" + point["place_id"]] if shown else []
    assert [f["feature_id"] for f in features] == expected
    assert [f["fact_id"] for f in body["facts"]] == [f["fact_id"] for f in features]
    assert body["payload"].get("withheld", []) == (
        [{"reason_key": refusal}] if refusal else []
    )


def _batches(fetch):
    return [
        params["places"]
        for (query, params), _ in fetch.call_args_list
        if query.name == _CHECK
    ]


def test_showcase_override(service):
    client, _, store, _ = service
    point = _seed(store, "showcase", _OPEN, confidence=Decimal("0.6999"))
    _assert_listing(client, point, shown=True)
    point["display_context"] = "outside"
    _assert_listing(client, point, shown=False)


@pytest.mark.parametrize(
    "statuses",
    [(), (_CLOSED,), ("not_found",), ("duplicate",), (_OPEN, _CLOSED)],
    ids=["unchecked", "closed", "not_found", "duplicate", "later_closure"],
)
def test_hidden_showcase(service, statuses):
    client, _, store, _ = service
    point = _seed(store, "showcase", *statuses)
    _assert_listing(client, point, shown=False)


def test_outside_boundary_ignores_closure(service):
    client, _, store, _ = service
    point = _seed(store, "outside", _CLOSED, confidence=scan_places.CONFIDENCE_MIN)
    _assert_listing(client, point, shown=True)


def test_absorbed_never_requests_status(service):
    client, _, store, _ = service
    point = _seed(store, "absorbed", _OPEN)
    with patch.object(store, "fetch", wraps=store.fetch) as fetch:
        _assert_listing(client, point, shown=False)
    assert all(point["place_id"] not in batch for batch in _batches(fetch))


def test_batched_checks_and_snapshot(service):
    client, _, store, _ = service
    first = _seed(store, "showcase", _CLOSED, _OPEN)
    second = dict(first, place_id="INVENTED-second")
    store.tables["pub_place"].append(second)
    checks = store.tables["pub_place_verification"]
    checks.append(dict(checks[0], place_id=second["place_id"]))
    with patch.object(store, "fetch", wraps=store.fetch) as fetch:
        _assert_listing(client, first, shown=True)
    (batch,) = _batches(fetch)
    assert sorted(batch) == sorted([first["place_id"], second["place_id"]])
    assert [p[0] for p in public_point_snapshot(store)["public_places"]] == [
        "public_places:" + first["place_id"]
    ]


def test_missing_context(service):
    client, _, store, _ = service
    point = _seed(store, "outside")
    original = store.fetch

    def older_projection(query, params):
        result = original(query, params)
        if query.name != "layer_public_places":
            return result
        names = tuple(n for n in result.columns if n != "display_context")
        indices = [result.columns.index(n) for n in names]
        return QueryResult(
            names, tuple(tuple(r[i] for i in indices) for r in result.rows)
        )

    with patch.object(store, "fetch", older_projection):
        _assert_listing(client, point, shown=False, refusal="release_point_refused")


def test_null_context(service):
    client, _, store, _ = service
    point = _seed(store, None)
    _assert_listing(client, point, shown=False, refusal="display_context_unproven")


def test_unknown_context(service):
    client, _, store, _ = service
    point = _seed(store, "outside_area")
    _assert_listing(client, point, shown=False, refusal="release_point_refused")


def test_invalid_generic_confidence(service):
    client, _, store, _ = service
    point = next(t.rows[0] for t in fixture_tables() if t.name == "pub_place")
    assert point["confidence"] == Decimal("1.2500")
    assert point["display_context"] == "outside"
    store.tables["pub_place"] = [point]
    store.tables["pub_place_fsq"] = []
    _assert_listing(client, point, shown=False, refusal="release_point_refused")


@pytest.mark.parametrize("source", ["INVENTED-unbound", None])
def test_broken_verification_lineage(service, source):
    client, _, store, _ = service
    point = _seed(store, "showcase", _OPEN)
    store.tables["pub_place_verification"][0]["source_id"] = source
    _assert_listing(client, point, shown=False, refusal="source_missing")
    with pytest.raises(ValueError, match=r"^source_missing$"):
        public_point_snapshot(store)
