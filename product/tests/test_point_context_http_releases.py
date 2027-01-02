"""Invented point-read cases; split without changing the cases."""

import json

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from product.tests.point_context_http_support import (
    CENTRE_ROWS,
    FAR,
    LAYERS,
    OUTLINES,
    POINT_GUARD,
    RING,
    STATION_ROWS,
    altered,
    answered,
    area,
    as_before,
    ask,
    copied,
    one,
    outline,
    outlined,
    refused_chain,
    released,
    rewritten,
    shown,
    swap,
    tables_with,
    unmounted,
    without,
    without_ids,
)
from product.tests.point_context_http_support import client as client
from product.tests.point_context_http_support import made as made
from product.tests.point_context_http_support import mounted as mounted
from product.tests.public_http_support import Client
from product.tests.test_shapes_http import refused
from public_release_fixture import (
    POINT_CATCH,
    POINT_OUT,
    POINT_ST_LINE,
    POINT_ST_N,
    POINT_ST_S,
    POINT_TIE_N,
    POINT_TIE_S,
    SOURCE_ID,
    ZONE_SOURCE,
)
from shapely.geometry import (
    GeometryCollection,
    LineString,
    MultiLineString,
    MultiPoint,
    MultiPolygon,
    Point,
    box,
)

from eii_product.api.release import MountedRelease
from eii_product.store.registry import PACKAGED


def test_mount_holds_only_rows_that_the_receipt_counts(tmp_path, made):
    """The rows that a read is compared with are the ones that were loaded."""
    folder = tmp_path / "own"
    with copied(made, folder) as (_app, store, _ledger, _rows):
        path = folder / "load_receipt.json"
        saved = path.read_text(encoding="utf-8")
        told = {}
        for table in (None, *LAYERS, "pub_zone_utility"):
            receipt = json.loads(saved)
            if table is not None:
                receipt["digests"][table] = "ef" * 32
            path.write_text(json.dumps(receipt), encoding="utf-8")
            try:
                MountedRelease(store, folder)
                told[table] = "mounted"
            except ValueError as error:
                told[table] = str(error)
    assert told == {
        None: "mounted",
        **dict.fromkeys((*LAYERS, "pub_zone_utility"), "mount_unverified"),
    }


def test_release_that_holds_the_changed_rows_is_answered(tmp_path):
    """The very rows refused above are answered when they are the release's own."""
    a, b = "INVENTED-zone-a", "INVENTED-zone-b"

    def zones(rows):
        rows = rewritten("zone_code", a, source_id=SOURCE_ID)(rows)
        return without("zone_code", b)(rows)

    def centres(rows):
        rows = rewritten("feature_key", POINT_TIE_N, source_id=ZONE_SOURCE)(rows)
        return without("feature_key", POINT_OUT)(rows)

    changes = {
        "zone": zones,
        "pub_health_centre": centres,
        "pub_rail_plan": without("feature_key", POINT_ST_N),
        "pub_zone_utility": lambda rows: one(rows, 0, value=rows[0]["value"] + 1),
    }
    with released(tmp_path / "changed", tables_with(changes)) as held:
        client = Client(held[0])
        response = ask(client, area(client, RING))
        assert response.status_code == 200
        payload = response.json()["payload"]
        assert [o["source_id"] for o in payload["zone"]["outlines"]] == [SOURCE_ID]
        assert payload["nearest"]["keys"] == [POINT_TIE_N, POINT_TIE_S]
        assert payload["station"]["keys"] == [POINT_ST_S]


@pytest.mark.parametrize(
    ("table", "key"),
    [
        ("zone", "INVENTED-zone-b"),
        ("pub_health_centre", POINT_OUT),
        ("pub_rail_plan", POINT_ST_LINE),
    ],
)
def test_blank_key_of_the_release_itself_gives_no_answer(tmp_path, table, key):
    """Rows that agree with the release are refused too when a key is blank."""
    field = LAYERS[table][1]
    changes = {table: rewritten(field, key, **{field: ""})}
    with released(tmp_path / "blank", tables_with(changes)) as held:
        refused_chain(held, area(Client(held[0]), RING))


OTHERS = st.none() | st.text(max_size=8) | st.sampled_from([SOURCE_ID, ZONE_SOURCE])


@settings(deadline=None)
@given(data=st.data(), table=st.sampled_from(sorted(LAYERS)))
def test_no_changed_value_of_a_row_is_ever_answered(mounted, data, table):
    """Any one field of any one row: a value that is not the row's gives no answer."""
    app, store, ledger, _rows = mounted
    query, _field = LAYERS[table]
    result = store.fetch(PACKAGED.lookup(query), {})
    place = data.draw(st.integers(0, len(result.rows) - 1))
    column = data.draw(st.integers(0, len(result.columns) - 1))
    held = result.rows[place][column]
    others = OTHERS | st.sampled_from([row[column] for row in result.rows])
    value = data.draw(others.filter(lambda drawn: drawn != held))
    good = area(Client(app), RING)
    before = ledger.row_count()
    with pytest.MonkeyPatch.context() as patch:
        altered(
            patch,
            store,
            query,
            lambda rows: one(rows, place, **{result.columns[column]: value}),
        )
        response = ask(Client(app), good)
    assert response.status_code == 500
    refused(response, 500, "INTERNAL")
    # The comparison, or the refusal that the broken field already had.
    assert response.json()["error"]["message_key"] in {
        "chain_refused",
        "duplicate_feature_key",
        "input_type_invalid",
        "operation_failed",
        "period mismatch",
        "source_geometry_invalid",
        "source_missing",
    }
    assert ledger.row_count() == before


# --- One spelling of a place --------------------------------------------------


@pytest.mark.parametrize(
    ("latitude", "longitude", "status"),
    [
        pytest.param("0.000000", "3.500000", "OUT_OF_SCOPE", id="latitude, off"),
        pytest.param("3.500000", "0.000000", "OUT_OF_SCOPE", id="longitude, off"),
        pytest.param("0.000000", "0.500000", "OK", id="latitude, on"),
        pytest.param("0.500000", "0.000000", "OK", id="longitude, on"),
    ],
)
def test_negative_zero_is_no_place(
    client, mounted, monkeypatch, latitude, longitude, status
):
    """Refused before anything is decoded; the plain zero stays what it is."""
    app, store, ledger, _rows = mounted
    if status == "OK":
        plain = area(client, (float(latitude), float(longitude)))
    else:
        plain = swap(swap(area(client, RING), 5, latitude), 6, longitude)
    accepted = ask(client, plain)
    assert accepted.status_code == 200 and accepted.json()["status"] == status
    index = 5 if latitude == "0.000000" else 6
    signed = swap(plain, index, "-0.000000")
    # The other tools keep their present answer to the same spelling.
    other = client.post("/api/tools/make_area", json={"area_id": signed})
    if status == "OK":
        refused(other)
    else:
        assert other.status_code == 200 and other.json()["status"] == status
    reads = []
    fetch = store.fetch

    def counted(query, params):
        reads.append(query.name)
        return fetch(query, params)

    monkeypatch.setattr(store, "fetch", counted)
    decoded = []
    from eii_product.tools import point_context as tool

    decode = tool.decode_area

    def seen(*args):
        decoded.append(len(args))
        return decode(*args)

    monkeypatch.setattr(tool, "decode_area", seen)
    before, sessions = ledger.row_count(), app.state.sessions.count
    response = ask(Client(app), signed)
    assert response.status_code == 422
    refused(response)
    assert response.json()["error"]["message_key"] == "invalid_argument"
    assert (decoded, reads) == ([], [])
    assert (ledger.row_count(), app.state.sessions.count) == (before, sessions)


# --- The second repair: what the read of the whole tool found ------------------


def test_tool_without_a_mounted_release_opens_no_session(mounted):
    """A session is opened to keep a chain; without a mounted release none is kept."""
    newcomer = Client(mounted[0])
    kept = mounted[0].state.sessions.count
    assert answered(ask(newcomer, area(newcomer, RING)))["facts"]
    assert mounted[0].state.sessions.count == kept + 1
    assert "eii_session" in newcomer.cookies
    served = unmounted(mounted)
    sessions = served.app.state.sessions
    before = sessions.count
    body = answered(ask(served, area(served, RING)))
    assert body["status"] == "OK" and body["facts"]
    assert sessions.count == before
    assert dict(served.cookies) == {}


@pytest.mark.parametrize("name", OUTLINES)
def test_outline_of_several_parts_answers_like_one_part(tmp_path, monkeypatch, name):
    """An outline is compared and credited, and no position is read of it."""
    table, key, _kind = OUTLINES[name]
    answers = {}
    for count in (1, 2):
        change = tables_with(outlined(name, count))
        with released(tmp_path / str(count), change) as held:
            visitor = Client(held[0])
            good = area(visitor, RING)
            body = answered(ask(visitor, good))
            assert body["status"] == "OK"
            answers[count] = (
                without_ids(as_before(body)["payload"]),
                shown(as_before(body)),
            )
            if count == 1:
                continue
            # The outline is compared like every row, whatever its shape.
            altered(
                monkeypatch,
                held[1],
                LAYERS[table][0],
                rewritten("feature_key", key, source_id=SOURCE_ID),
            )
            refused_chain(held, good)
            monkeypatch.undo()
    assert answers[1][0]["nearest"]["keys"] == [POINT_TIE_N, POINT_TIE_S]
    assert answers[1][0]["station"]["keys"] == [POINT_ST_N, POINT_ST_S]
    assert answers[2] == answers[1]


@pytest.mark.parametrize("name", OUTLINES)
def test_outline_keeps_its_credit(tmp_path, name):
    """The publisher of an outline alone is still a publisher of the answer."""
    with released(tmp_path / "far", tables_with(outlined(name, 2))) as held:
        visitor = Client(held[0])
        payload = answered(ask(visitor, area(visitor, FAR, "walk", 5)))["payload"]
        assert [o["source_id"] for o in payload["zone"]["outlines"]] == [SOURCE_ID]
        assert [s["sourceId"] for s in payload["sources"]] == [SOURCE_ID, ZONE_SOURCE]


def reshaped(key, shape):
    """One row of the store with another shape."""
    return rewritten("feature_key", key, geometry=shape.wkb.hex())


def guarded(shape):
    """The rail rows of the store and a protection zone of that shape."""

    def change(rows):
        row = {
            **rows[0],
            "feature_key": POINT_GUARD,
            "feature_kind": "protection_zone",
            "geometry": shape.wkb.hex(),
        }
        return [*rows, row]

    return change


LINE = LineString([(0.2, 0.2), (0.21, 0.2)])


SPOT = Point(0.2, 0.2)


# The first two are refused on any code; the others had a position read of them.
WRONG_SHAPES = {
    "centre as an outline": (CENTRE_ROWS, reshaped(POINT_TIE_N, outline(1))),
    "station as a line": (STATION_ROWS, reshaped(POINT_ST_N, LINE)),
    "catchment as a point": (CENTRE_ROWS, reshaped(POINT_CATCH, SPOT)),
    "catchment as a line": (CENTRE_ROWS, reshaped(POINT_CATCH, LINE)),
    "line as a point": (STATION_ROWS, reshaped(POINT_ST_LINE, SPOT)),
    "line as an outline": (STATION_ROWS, reshaped(POINT_ST_LINE, outline(2))),
    "protection zone as a line": (STATION_ROWS, guarded(LINE)),
    "protection zone as a point": (STATION_ROWS, guarded(SPOT)),
}


@pytest.mark.parametrize("name", WRONG_SHAPES)
def test_shape_that_its_kind_may_not_have_gives_no_answer(mounted, monkeypatch, name):
    """What the tool makes of a row: each kind has the shapes of its release."""
    (query, _field), change = WRONG_SHAPES[name]
    served = unmounted(mounted)
    good = area(served, RING)
    assert answered(ask(served, good))["status"] == "OK"
    altered(monkeypatch, mounted[1], query, change)
    before = (mounted[2].row_count(), served.app.state.sessions.count)
    response = ask(served, good)
    assert response.status_code == 500
    refused(response, 500, "INTERNAL")
    assert response.json()["error"]["message_key"] == "source_geometry_invalid"
    assert (mounted[2].row_count(), served.app.state.sessions.count) == before


ALLOWED_SHAPES = {
    "line of several parts": (
        STATION_ROWS,
        reshaped(POINT_ST_LINE, MultiLineString([LINE, [(0.3, 0.2), (0.31, 0.2)]])),
    ),
    "catchment of several parts": (CENTRE_ROWS, reshaped(POINT_CATCH, outline(3))),
    "protection zone of one part": (STATION_ROWS, guarded(outline(1))),
    "protection zone of several parts": (STATION_ROWS, guarded(outline(2))),
}


@pytest.mark.parametrize("name", ALLOWED_SHAPES)
def test_shape_that_its_kind_may_have_is_answered(mounted, monkeypatch, name):
    """The opposite of the refusals above, on the same rows of the store."""
    (query, _field), change = ALLOWED_SHAPES[name]
    served = unmounted(mounted)
    good = area(served, RING)
    usual = answered(ask(served, good))
    altered(monkeypatch, mounted[1], query, change)
    body = answered(ask(served, good))
    assert body["status"] == "OK"
    assert body["payload"] == usual["payload"] and shown(body) == shown(usual)


# One row of each kind of the two tables, and the shapes that the kind may have.
KINDS = {
    "centre": (CENTRE_ROWS, POINT_TIE_N, {"Point"}),
    "catchment": (CENTRE_ROWS, POINT_CATCH, {"Polygon", "MultiPolygon"}),
    "planned_station": (STATION_ROWS, POINT_ST_N, {"Point"}),
    "line": (STATION_ROWS, POINT_ST_LINE, {"LineString", "MultiLineString"}),
    "protection_zone": (STATION_ROWS, None, {"Polygon", "MultiPolygon"}),
}


@st.composite
def shapes(draw):
    """A point, a line or an outline: of one part, of several, or a mixture."""
    west = 0.2 + draw(st.integers(0, 32)) / 64
    family = draw(st.sampled_from(["point", "line", "outline", "mixture"]))
    parts = []
    for part in range(draw(st.integers(1, 3))):
        if family in {"point", "mixture"}:
            parts.append(Point(west + part, 0.2))
        elif family == "line":
            parts.append(LineString([(west + part, 0.2), (west + part + 0.01, 0.2)]))
        else:
            parts.append(box(west + part, 0.2, west + part + 0.01, 0.21))
    if family == "mixture":
        return GeometryCollection(parts)
    if len(parts) == 1:
        return parts[0]
    return {"point": MultiPoint, "line": MultiLineString, "outline": MultiPolygon}[
        family
    ](parts)


def test_shape_is_answered_exactly_when_its_kind_may_have_it(mounted):
    """Any kind with any shape: an answer when the kind may have it, else none."""
    _app, store, ledger, _rows = mounted
    served = unmounted(mounted)
    good = area(served, RING)

    @settings(deadline=None)
    @given(kind=st.sampled_from(sorted(KINDS)), shape=shapes())
    def exactly(kind, shape):
        (query, _field), key, allowed = KINDS[kind]
        change = guarded(shape) if key is None else reshaped(key, shape)
        before = (ledger.row_count(), served.app.state.sessions.count)
        with pytest.MonkeyPatch.context() as patch:
            altered(patch, store, query, change)
            response = ask(served, good)
        if shape.geom_type in allowed:
            assert answered(response)["status"] == "OK"
            return
        assert response.status_code == 500
        refused(response, 500, "INTERNAL")
        assert response.json()["error"]["message_key"] == "source_geometry_invalid"
        assert (ledger.row_count(), served.app.state.sessions.count) == before

    exactly()
