"""Only the address index uses the plain service URL of the verified source."""

from unittest.mock import Mock

import pytest
from hypothesis import given
from hypothesis import strategies as st
from product.tests.test_mounted_credit import ADDRESS, ADDRESS_URL, QUERY, projections
from product.tests.test_mounted_credit import loaded as loaded
from product.tests.test_mounted_release_http import mounted as mounted

from eii_product.api.address_search import (
    SOURCE_URL,
    AddressQuery,
    AddressRefusal,
    mounted_addresses,
)
from eii_product.store.protocol import QueryResult

PATH = SOURCE_URL + "/0/query"


def test_query_form_builds_and_finds_address(request):
    try:
        client, _, _ = request.getfixturevalue("mounted")
    except AddressRefusal as error:
        raise AssertionError(f"Refused the released query URL: {error}") from error
    body = client.post("/api/address-search/structured", json=QUERY).json()
    assert body["status"] == "found"
    (candidate,) = body["candidates"]
    assert candidate["feature_key"] == "fea-invented-address"
    assert candidate["source_url"] == SOURCE_URL


@pytest.fixture(scope="module")
def plain_source(loaded):
    _, _, rows = loaded
    held = next(r for r in rows["source_registry"] if r["source_id"] == ADDRESS)
    assert held["url"] == ADDRESS_URL
    (point,) = rows["pub_address_point"]
    store = Mock()
    store.fetch.return_value = QueryResult(tuple(point), (tuple(point.values()),))
    return store, dict(held, url=SOURCE_URL)


@pytest.mark.parametrize(
    "url",
    [
        ADDRESS_URL.replace("services.gisqatar.org.qa", "invented.invalid"),
        SOURCE_URL + "/1/query?f=json",
        ADDRESS_URL.replace("/QARS/", "/INVENTED/"),
        PATH + "/extra?f=json",
        PATH,
        PATH + "?",
        ADDRESS_URL + "#section",
        "https://invented.invalid/?next=" + ADDRESS_URL,
        "",
        None,
        SOURCE_URL + "?f=json",
        ADDRESS_URL + "#",
    ],
)
def test_other_forms_refused(plain_source, url):
    store, source = plain_source
    with pytest.raises(AddressRefusal, match=r"^release_lineage_refused$"):
        mounted_addresses(store, [dict(source, url=url)])


@given(suffix=st.text(alphabet="abc/012%_-", min_size=1))
def test_query_path_cannot_be_extended(plain_source, suffix):
    store, source = plain_source
    with pytest.raises(AddressRefusal, match=r"^release_lineage_refused$"):
        mounted_addresses(store, [dict(source, url=PATH + suffix + "?f=json")])


def test_plain_service_and_licence(plain_source):
    store, source = plain_source
    query = AddressQuery(**QUERY)
    assert mounted_addresses(store, [source]).search(query).status == "found"
    assert mounted_addresses(store, []).search(query).status == "missing-source"
    with pytest.raises(AddressRefusal, match=r"^release_lineage_refused$"):
        mounted_addresses(store, [dict(source, licence_basis="dataset")])


def test_parcel_source_retains_query(mounted):
    client, _, _ = mounted
    registry = client.app.state.release_mount.rows["source_registry"]
    held = next(r for r in registry if r["source_id"] == ADDRESS)
    assert held["url"] == ADDRESS_URL
    chain = projections(client, "parcels")["lineage"]
    source = next(s for s in chain if s["sourceId"] == ADDRESS)
    assert source["sha256"] == held["sha256"]
