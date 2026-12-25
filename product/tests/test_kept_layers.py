"""Each finished map layer is made once per application and kept (decision 0226)."""

import gzip
from concurrent.futures import ThreadPoolExecutor
from queue import Queue
from threading import Event, Lock

import pytest
from fastapi.responses import JSONResponse
from hypothesis import example, given, settings
from hypothesis import strategies as st
from product.tests.public_http_support import Client
from product.tests.public_layer_render_fixture import seed_contract_rows
from product.tests.test_mounted_release_http import mounted as mounted
from product.tests.test_mounted_release_http import unasked as unasked
from product.tests.test_permit_layer import PATH as PERMITS
from product.tests.test_permit_layer import _answer, _area
from product.tests.test_permit_layer import loaded as loaded
from product.tests.test_permit_layer import permit_release as permit_release
from product.tests.test_public_layer_fetch_counts import (
    N_ROWS,
    _count_fetches,
    _hold_layer,
)
from product.tests.test_tools_http import service as service

from eii_product.api.public_layers import PUBLIC_LAYER_KEYS, read_layer
from eii_product.store.protocol import QueryResult, StoreRefusal
from operations.remote import accepts_gzip

GZIP = {"Accept-Encoding": "gzip"}
PARCELS = "/api/layers/parcels"
TODAYS_HEADERS = {"content-length", "content-type"}
# Seconds. A wait that runs out fails its test; it never decides a result.
LIMIT = 30


def _made(application, key, month=None):
    """The bytes of a layer that is made for one request, as every answer was."""
    client, store, _ = application
    body = client.app.state.release_mount.layer(read_layer(store, key, month))
    return JSONResponse(content=body).body


def _without(name):
    """A fault: the named read finds no row."""

    def fault(fetch):
        def read(query, params):
            result = fetch(query, params)
            return QueryResult(result.columns, ()) if query.name == name else result

        return read

    return fault


def _unavailable(fetch):
    """A fault: the store answers no read."""

    def read(query, params):
        raise StoreRefusal("STORE_UNAVAILABLE")

    return read


@pytest.mark.parametrize("key", PUBLIC_LAYER_KEYS)
def test_second_request_reads_nothing(unasked, monkeypatch, key):
    client, store, _ = unasked
    reads = _count_fetches(store, monkeypatch)
    first = client.get("/api/layers/" + key)
    assert first.status_code == 200
    assert reads
    reads.clear()
    second = client.get("/api/layers/" + key)
    assert reads == []
    assert second.status_code == 200
    assert second.content == first.content


@pytest.mark.parametrize("key", PUBLIC_LAYER_KEYS)
def test_kept_bytes_equal_todays(mounted, key):
    client = mounted[0]
    made = _made(mounted, key)
    packed = client.get("/api/layers/" + key, headers=GZIP)
    assert packed.headers.get("content-encoding") == "gzip"
    assert gzip.decompress(packed.content) == made
    assert client.get("/api/layers/" + key).content == made


@pytest.fixture(scope="module")
def parcels(mounted):
    """A client that has asked for the parcels once, and the bytes they have."""
    mounted[0].get(PARCELS)
    return mounted[0], _made(mounted, "parcels")


def _assert_form(answer, made, packed):
    """The whole answer: status, exact headers and body of one of the two forms."""
    assert answer.status_code == 200
    assert answer.headers == {
        "content-type": "application/json",
        "content-length": str(len(answer.content)),
        "vary": "Accept-Encoding",
        **({"content-encoding": "gzip"} if packed else {}),
    }
    assert (gzip.decompress(answer.content) if packed else answer.content) == made


@pytest.mark.parametrize(
    "accepted,packed",
    (
        ("gzip", True),
        ("GZIP", True),
        ("br, gzip;q=0.5", True),
        ("deflate, gzip ; Q = 1.000", True),
        (None, False),
        ("", False),
        ("*", False),
        ("br", False),
        ("identity", False),
        ("xgzip", False),
        ("gzipx", False),
        ("gzip;q=0", False),
        ("gzip;q=0.000", False),
        ("gzip;q=0, gzip", False),
        ("gzip;q=2", False),
        ("gzip;q=1.001", False),
        ("gzip;q=0.5555", False),
        ("gzip;q=", False),
        ("gzip;x=1", False),
    ),
)
def test_packed_and_plain_headers(parcels, accepted, packed):
    client, made = parcels
    headers = {} if accepted is None else {"Accept-Encoding": accepted}
    _assert_form(client.get(PARCELS, headers=headers), made, packed)


def test_two_header_lines_are_read_as_one(parcels):
    client, made = parcels

    async def second_line(scope, receive, send):
        lines = [*scope["headers"], (b"accept-encoding", b"gzip")]
        await client.app({**scope, "headers": lines}, receive, send)

    answer = Client(second_line).get(PARCELS, headers={"Accept-Encoding": "br"})
    _assert_form(answer, made, True)


def test_packing_is_the_same_at_each_start(mounted, unasked):
    starts = (mounted[0], unasked[0])
    packed, again = (c.get(PARCELS, headers=GZIP).content for c in starts)
    assert packed == again
    # RFC 1952: identification 1f 8b, method, flags, then four bytes of time.
    assert packed[:2] == b"\x1f\x8b"
    assert packed[4:8] == bytes(4)


CODINGS = "gzip|GZip|x-gzip|gzip2|br|identity|*|".split("|")
WEIGHTS = (
    "|;|;q=1|; q=1.000|;q=1.001|;q=2|;q=0|;q=0.|;q=0.000|;q=0.001"
    "|;Q = 0.5 |;q=0.5555|;q=.5|;q=|;q|;x=1|;q=1;q=0"
).split("|")


@settings(deadline=None)
@given(
    st.lists(
        st.tuples(st.sampled_from(CODINGS), st.sampled_from(WEIGHTS)).map("".join),
        max_size=4,
    ).map(", ".join)
    | st.text(st.characters(min_codepoint=32, max_codepoint=126), max_size=40)
)
@example("gzip")
def test_every_header_is_read_as_the_public_entry_reads_it(parcels, accepted):
    client, made = parcels
    answer = client.get(PARCELS, headers={"Accept-Encoding": accepted})
    _assert_form(answer, made, accepts_gzip([accepted]))


@pytest.mark.parametrize(
    "fault,status,error",
    (
        (_unavailable, 503, {"code": "STORE_UNAVAILABLE"}),
        (
            _without("sector_facts_lineage"),
            500,
            {"code": "INTERNAL", "message_key": "chain_refused"},
        ),
    ),
    ids=("store_unavailable", "chain_refused"),
)
def test_refusal_is_not_kept(unasked, monkeypatch, fault, status, error):
    client, store, _ = unasked
    with monkeypatch.context() as broken:
        broken.setattr(store, "fetch", fault(store.fetch))
        refused = client.get(PARCELS, headers=GZIP)
    assert refused.status_code == status
    assert error.items() <= refused.json()["error"].items()
    assert set(refused.headers) == TODAYS_HEADERS
    made = client.get(PARCELS)
    assert made.status_code == 200
    assert made.content == _made(unasked, "parcels")
    reads = _count_fetches(store, monkeypatch)
    assert client.get(PARCELS).content == made.content
    assert reads == []


@pytest.mark.parametrize(
    "key,month", (("construction_pipeline", "2016-01"), ("night_lights", "2026-03"))
)
def test_month_goes_the_present_way(mounted, monkeypatch, key, month):
    client, store, _ = mounted
    path = "/api/layers/" + key
    client.get(path)
    of_month = _made(mounted, key, month)
    reads = _count_fetches(store, monkeypatch)
    kept = client.get(path)
    assert reads == []
    asked = client.get(path + "?month_key=" + month, headers=GZIP)
    assert reads
    assert asked.status_code == 200
    assert asked.content == of_month
    assert set(asked.headers) == TODAYS_HEADERS
    if key == "construction_pipeline":
        assert asked.content != kept.content
        assert [f["value"] for f in asked.json()["facts"]] == [39]
    reads.clear()
    for query in (
        "month_key=" + month[:4] + "-13",
        "month_key=",
        f"month_key={month}&month_key={month}",
        "x=y",
    ):
        wrong = client.get(path + "?" + query)
        assert wrong.status_code == 422
        assert wrong.json()["error"]["code"] == "INVALID_ARGUMENT"
    assert reads == []


def test_drawn_area_is_never_kept(unasked, monkeypatch):
    store = unasked[1]
    west, east = (Client(unasked[0].app) for _ in range(2))
    areas = {"west": _area(west), "east": _area(east, 1.75, 2.75)}

    def estimate(client, area):
        facts = _answer(client, area_id=area)["facts"]
        drawn = [f for f in facts if "area_id" in f["geography"]]
        return [(f["geography"]["area_id"], f["value"]) for f in drawn]

    national = _made(unasked, "construction_pipeline")
    # The first session asks for its own area before any answer is kept.
    assert estimate(west, areas["west"]) == [(areas["west"], 40)]
    assert west.get(PERMITS).content == national
    assert estimate(east, areas["east"]) == [(areas["east"], 16)]
    assert estimate(west, areas["west"]) == [(areas["west"], 40)]
    reads = _count_fetches(store, monkeypatch)
    assert west.get(PERMITS).content == east.get(PERMITS).content == national
    assert reads == []


class _WatchedLock:
    """A real lock that tells when a caller has to wait for it."""

    def __init__(self, seen):
        self._lock, self._seen = Lock(), seen

    def __enter__(self):
        if not self._lock.acquire(blocking=False):
            self._seen.put("waits")
            assert self._lock.acquire(timeout=LIMIT)

    def __exit__(self, *_):
        self._lock.release()


def test_same_moment_makes_once(request, mounted, monkeypatch):
    seen, let_go = Queue(), Event()

    def held(store, key, month, **area):
        seen.put("makes " + key)
        if key == "parcels":
            assert let_go.wait(LIMIT)
        return read_layer(store, key, month, **area)

    monkeypatch.setattr("eii_product.api.area_context.Lock", lambda: _WatchedLock(seen))
    monkeypatch.setattr("eii_product.api.app.read_layer", held)
    # Started only now, so that its locks are the watched ones.
    app = request.getfixturevalue("unasked")[0].app

    def ask(key):
        return Client(app).get("/api/layers/" + key)

    with ThreadPoolExecutor() as threads:
        order, asked = [], []
        try:
            for key in ("parcels", "parcels", "zoning"):
                asked.append(threads.submit(ask, key))
                order.append(seen.get(timeout=LIMIT))
            assert order == ["makes parcels", "waits", "makes zoning"]
            # The other layer is finished while the first is still being made.
            assert asked[2].result(LIMIT).content == _made(mounted, "zoning")
        finally:
            let_go.set()
        first, second = (answer.result(LIMIT) for answer in asked[:2])
    assert first.status_code == second.status_code == 200
    assert first.content == second.content == _made(mounted, "parcels")
    assert seen.empty()


def test_each_application_keeps_its_own(mounted, unasked, monkeypatch):
    one, store, _ = mounted
    other = unasked[0]
    kept = one.get(PERMITS).content
    fault = _without("construction_pipeline_municipalities")
    monkeypatch.setattr(store, "fetch", fault(store.fetch))
    own = other.get(PERMITS)
    assert own.json()["status"] == "NO_DATA"
    assert one.get(PERMITS).content == kept
    assert other.get(PERMITS).content == own.content != kept


@pytest.mark.parametrize("key", PUBLIC_LAYER_KEYS)
def test_source_opens_after_a_kept_answer(unasked, monkeypatch, key):
    client, store, _ = unasked

    def sources(facts):
        for fact in facts:
            opened = client.get("/api/facts/" + fact["fact_id"] + "/lineage")
            assert opened.status_code == 200, opened.text
            yield opened.content

    facts = client.get("/api/layers/" + key).json()["facts"]
    first = list(sources(facts))
    assert first
    reads = _count_fetches(store, monkeypatch)
    assert client.get("/api/layers/" + key).json()["facts"] == facts
    assert reads == []
    assert list(sources(facts)) == first


def test_nothing_kept_without_a_mounted_release(service, monkeypatch):
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    reads = _count_fetches(store, monkeypatch)
    for rows in (1, N_ROWS):
        _hold_layer(store, "landmarks", rows, False)
        reads.clear()
        answer = client.get("/api/layers/landmarks")
        assert reads
        assert answer.status_code == 200
        assert len(answer.json()["payload"]["layers"][0]["features"]) == rows
    asked = client.get("/api/layers/landmarks", headers=GZIP)
    assert set(asked.headers) == TODAYS_HEADERS
    assert asked.content == answer.content
