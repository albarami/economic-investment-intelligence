"""Offline structured search: invented released rows, no provider or persistence."""

from __future__ import annotations

import asyncio
import json
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from hypothesis import given
from hypothesis import strategies as st

from eii_product.api.address_search import (
    AddressIndex,
    AddressQuery,
    AddressRefusal,
    AddressRow,
    address_router,
    prepare_read,
)


class PendingEqualityObject:
    """Invented wrong-type value that impersonates the pending sentinel."""

    def __eq__(self, other):
        return other == "pending"


@pytest.fixture(autouse=True)
def no_network():
    with patch(
        "socket.socket.connect", side_effect=AssertionError("network forbidden")
    ):
        yield


def row(key="fea-invented-a", subtype=None):
    return AddressRow(
        key,
        "71",
        "802",
        "9",
        subtype,
        Decimal("51.123456"),
        Decimal("25.123456"),
        "gis_address",
        "a" * 64,
        "2026-11-20",
        "owner_decision",
        "0026",
        "national GIS centre",
        "terms to be read",
        terms_read_on="pending",
    )


def test_exact_found_missing_and_ambiguous_never_silently_chosen():
    query = AddressQuery("71", "802", "9")
    assert AddressIndex(None).search(query).status == "missing-source"
    assert AddressIndex(()).search(query).status == "not-found"
    assert AddressIndex((row(),)).search(query).status == "found"
    found = AddressIndex((row("fea-invented-b", "2"), row())).search(query)
    assert found.status == "ambiguous"
    assert [r.feature_key for r in found.candidates] == [
        "fea-invented-a",
        "fea-invented-b",
    ]
    assert found.candidates[1].building_subtype == "2"
    assert (
        AddressIndex((row(),)).search(AddressQuery("071", "802", "9")).status
        == "not-found"
    )
    assert (
        AddressIndex(tuple(row(f"fea-invented-{i}") for i in range(7)))
        .search(query)
        .truncated
        is True
    )
    with pytest.raises(AddressRefusal, match="duplicate"):
        AddressIndex((row(), row()))


@pytest.mark.parametrize(
    "field",
    ["text", "pin", "utility_account", "person", "lang", "limit", "url", "model"],
)
def test_unknown_and_free_text_fields_refused_by_name(field):
    body = {"zone": "71", "street": "802", "building": "9", field: "invented"}
    with pytest.raises(
        AddressRefusal,
        match="free_text_refused" if field == "text" else "fields_refused",
    ):
        AddressQuery.parse(body)


@pytest.mark.parametrize(
    "value", [9, True, None, "", "9 road", " 9", "9\n", "1" * 8, "1" * 11]
)
def test_typed_fields_are_closed_published_strings(value):
    with pytest.raises(AddressRefusal, match="field_value"):
        AddressQuery.parse({"zone": "71", "street": "802", "building": value})


def test_two_fixed_store_reads_bind_only_typed_values():
    query = AddressQuery("71", "802", "9")
    for engine, placeholder in (("postgres", "%s"), ("embedded", "?")):
        sql, bound = prepare_read(engine, query)
        assert sql.count(placeholder) == 3
        assert bound == ("71", "802", "9")
        assert "pub_address_point" in sql and "ORDER BY feature_key" in sql
        assert "71" not in sql and "LIMIT 6" in sql
    with pytest.raises(AddressRefusal, match="engine"):
        prepare_read("unknown", query)


async def post(app, body):
    sent = []

    async def receive():
        return {
            "type": "http.request",
            "body": json.dumps(body).encode(),
            "more_body": False,
        }

    async def send(message):
        sent.append(message)

    scope = {
        "type": "http",
        "asgi": {"version": "3.0"},
        "http_version": "1.1",
        "method": "POST",
        "scheme": "http",
        "path": "/api/address-search/structured",
        "raw_path": b"/api/address-search/structured",
        "query_string": b"",
        "root_path": "",
        "headers": [(b"content-type", b"application/json")],
        "server": ("test", 80),
        "client": ("test", 1),
    }
    await app(scope, receive, send)
    return sent[0]["status"], json.loads(sent[1]["body"])


def test_typed_api_with_keys_and_offline_controls_never_egresses(monkeypatch, tmp_path):
    app = FastAPI()
    app.include_router(address_router(AddressIndex((row(),))))
    for values in (
        {},
        {"ESRI_API_KEY": "invented-canary", "EII_OFFLINE": "0"},
        {"ESRI_API_KEY": "invented-canary", "EII_OFFLINE": "1"},
    ):
        for key in ("ESRI_API_KEY", "EII_OFFLINE"):
            monkeypatch.delenv(key, raising=False)
        for key, value in values.items():
            monkeypatch.setenv(key, value)
        status, body = asyncio.run(
            post(app, {"zone": "71", "street": "802", "building": "9"})
        )
        assert status == 200 and body["status"] == "found"
        assert body["candidates"][0]["source_id"] == "gis_address"
        status, body = asyncio.run(post(app, {"text": "invented query"}))
        assert status == 422 and body["detail"] == "free_text_refused"
    assert list(tmp_path.iterdir()) == []


def test_store_adapters_share_results_and_embedded_index_is_real():
    from dataclasses import asdict

    import duckdb

    from eii_product.api.address_search import INDEX_DDL, StoredAddressSearch

    data = (
        "fea-invented-a",
        "71",
        "802",
        "9",
        None,
        Decimal("51.123456"),
        Decimal("25.123456"),
    )
    # This double proves the PostgreSQL binding contract, not live PostgreSQL parity.
    seen = []

    def pg_read(sql, bound):
        seen.append((sql, bound))
        return [data]

    lineage = {
        key: value
        for key, value in asdict(row()).items()
        if key
        in {
            "source_id",
            "source_sha256",
            "retrieved_on",
            "licence_basis",
            "decision_record",
            "publisher",
            "terms_words",
            "terms_read_on",
        }
    }
    with duckdb.connect(":memory:") as connection:
        connection.execute("CREATE SCHEMA app")
        connection.execute(
            "CREATE TABLE app.pub_address_point (feature_key VARCHAR,zone_number VARCHAR,street_number VARCHAR,building_number VARCHAR,building_subtype VARCHAR,lon DECIMAL(9,6),lat DECIMAL(9,6))"
        )
        connection.execute(INDEX_DDL)
        connection.execute(
            "INSERT INTO app.pub_address_point VALUES (?,?,?,?,?,?,?)", data
        )

        def embedded_read(sql, bound):
            return connection.execute(sql, bound).fetchall()

        query = AddressQuery("71", "802", "9")
        pg = StoredAddressSearch("postgres", pg_read, lineage).search(query)
        embedded = StoredAddressSearch("embedded", embedded_read, lineage).search(query)
        assert pg == embedded == AddressIndex((row(),)).search(query)
        assert seen[0][1] == ("71", "802", "9")
        assert not any(
            word in seen[0][0].upper() for word in ("INSERT", "UPDATE", "DELETE")
        )


def test_five_candidate_cap_is_exact_and_stably_ordered():
    result = AddressIndex(
        tuple(row(f"fea-invented-{i}") for i in reversed(range(7)))
    ).search(AddressQuery("71", "802", "9"))
    assert result.truncated is True
    assert len(result.candidates) == 5
    assert [candidate.feature_key for candidate in result.candidates] == [
        f"fea-invented-{i}" for i in range(5)
    ]


def test_store_reader_refuses_seven_rows_before_result_selection():
    from dataclasses import asdict

    from eii_product.api.address_search import StoredAddressSearch

    fields = {
        "source_id",
        "source_sha256",
        "retrieved_on",
        "licence_basis",
        "decision_record",
        "publisher",
        "terms_words",
        "terms_read_on",
    }
    lineage = {key: value for key, value in asdict(row()).items() if key in fields}

    def reader(sql, values):
        return [
            (
                f"fea-invented-{i}",
                "71",
                "802",
                "9",
                None,
                Decimal("51.1"),
                Decimal("25.1"),
            )
            for i in range(7)
        ]

    with pytest.raises(AddressRefusal, match=r"^store_bound_refused$"):
        StoredAddressSearch("postgres", reader, lineage).search(
            AddressQuery("71", "802", "9")
        )


def stored_search(lineage_changes, *, hits=True, missing=None):
    from dataclasses import asdict

    from eii_product.api.address_search import StoredAddressSearch

    fields = {
        "source_id",
        "source_sha256",
        "retrieved_on",
        "licence_basis",
        "decision_record",
        "publisher",
        "terms_words",
        "terms_read_on",
    }
    lineage = {key: value for key, value in asdict(row()).items() if key in fields}
    lineage.update(lineage_changes)
    if missing is not None:
        del lineage[missing]
    data = (
        [("fea-invented-a", "71", "802", "9", None, Decimal("51.1"), Decimal("25.1"))]
        if hits
        else []
    )
    return StoredAddressSearch("embedded", lambda sql, bound: data, lineage).search(
        AddressQuery("71", "802", "9")
    )


def _closed_lineage():
    from dataclasses import asdict

    fields = {
        "source_id",
        "source_sha256",
        "retrieved_on",
        "licence_basis",
        "decision_record",
        "publisher",
        "terms_words",
        "terms_read_on",
    }
    return {key: value for key, value in asdict(row()).items() if key in fields}


def _spy_reader(rows):
    calls = []

    def reader(sql, bound):
        calls.append((sql, bound))
        return rows

    return calls, reader


def _one_store_row():
    return (
        "fea-invented-a",
        "71",
        "802",
        "9",
        None,
        Decimal("51.1"),
        Decimal("25.1"),
    )


@pytest.mark.parametrize("shape", ["key-added", "key-removed"])
def test_stored_refused_lineage_shape_reads_the_store_never(shape):
    from eii_product.api.address_search import StoredAddressSearch

    lineage = _closed_lineage()
    if shape == "key-added":
        lineage["invented_extra"] = "invented"
    else:
        del lineage["publisher"]
    calls, reader = _spy_reader([_one_store_row()])
    with pytest.raises(AddressRefusal, match=r"^release_lineage_refused$"):
        StoredAddressSearch("embedded", reader, lineage).search(
            AddressQuery("71", "802", "9")
        )
    assert calls == []


@pytest.mark.parametrize("hits", [True, False])
def test_stored_requires_recorded_terms_date_before_read(hits):
    from eii_product.api.address_search import StoredAddressSearch

    lineage = _closed_lineage()
    del lineage["terms_read_on"]
    calls, reader = _spy_reader([_one_store_row()] if hits else [])
    with pytest.raises(AddressRefusal, match=r"^release_lineage_refused$"):
        StoredAddressSearch("embedded", reader, lineage).search(
            AddressQuery("71", "802", "9")
        )
    assert calls == []


def test_stored_refused_terms_date_reads_the_store_never():
    from eii_product.api.address_search import StoredAddressSearch

    lineage = _closed_lineage()
    lineage["terms_read_on"] = "bad-date"
    calls, reader = _spy_reader([_one_store_row()])
    with pytest.raises(AddressRefusal, match=r"^release_lineage_refused$"):
        StoredAddressSearch("embedded", reader, lineage).search(
            AddressQuery("71", "802", "9")
        )
    assert calls == []


def test_malformed_lineage_refuses_before_seven_row_bound():
    from eii_product.api.address_search import StoredAddressSearch

    lineage = _closed_lineage()
    lineage["invented_extra"] = "invented"
    calls, reader = _spy_reader(
        [
            (
                f"fea-invented-{index}",
                "71",
                "802",
                "9",
                None,
                Decimal("51.1"),
                Decimal("25.1"),
            )
            for index in range(7)
        ]
    )
    with pytest.raises(AddressRefusal, match=r"^release_lineage_refused$"):
        StoredAddressSearch("postgres", reader, lineage).search(
            AddressQuery("71", "802", "9")
        )
    assert calls == []


def test_stored_good_lineage_reads_the_store_once():
    from eii_product.api.address_search import StoredAddressSearch

    calls, reader = _spy_reader([_one_store_row()])
    result = StoredAddressSearch("embedded", reader, _closed_lineage()).search(
        AddressQuery("71", "802", "9")
    )
    assert len(calls) == 1
    assert result.status == "found"


@pytest.mark.parametrize("read_on", ["2026-10-03", "pending"])
@pytest.mark.parametrize("hits", [True, False])
def test_stored_terms_date_preserved_even_without_hits(read_on, hits):
    result = stored_search({"terms_read_on": read_on}, hits=hits)
    if hits:
        assert result.status == "found"
        assert len(result.candidates) >= 1
        for candidate in result.candidates:
            assert candidate.terms_read_on == read_on
    else:
        assert result.candidates == ()
        assert result.status == "not-found"


@pytest.mark.parametrize(
    "read_on",
    [
        "bad-date",
        "2026-02-30",
        "",
        None,
        17,
        "2026" + "1204",
        "2026-W49-4",
        pytest.param(PendingEqualityObject(), id="pending-equality-object"),
    ],
)
@pytest.mark.parametrize("hits", [True, False])
def test_stored_terms_date_refused_at_lineage_level(read_on, hits):
    with pytest.raises(AddressRefusal, match=r"^release_lineage_refused$"):
        stored_search({"terms_read_on": read_on}, hits=hits)


@pytest.mark.parametrize("extended", [False, True])
@pytest.mark.parametrize("hits", [True, False])
def test_stored_lineage_closed_on_both_shapes(extended, hits):
    changes = {"terms_read_on": "2026-10-03" if extended else "pending"}
    result = stored_search(changes, hits=hits)
    assert result.status == ("found" if hits else "not-found")
    if hits:
        assert result.candidates[0].terms_read_on == (
            "2026-10-03" if extended else "pending"
        )
    with pytest.raises(AddressRefusal, match=r"^release_lineage_refused$"):
        stored_search({**changes, "invented_extra": "invented"}, hits=hits)
    for field in (
        "source_id",
        "source_sha256",
        "retrieved_on",
        "licence_basis",
        "decision_record",
        "publisher",
        "terms_words",
        "terms_read_on",
    ):
        with pytest.raises(AddressRefusal, match=r"^release_lineage_refused$"):
            stored_search(changes, hits=hits, missing=field)


@given(st.dates())
def test_stored_terms_calendar_date_domain(read_on):
    result = stored_search({"terms_read_on": read_on.isoformat()})
    assert result.candidates[0].terms_read_on == read_on.isoformat()


@pytest.mark.parametrize(
    "read_on",
    [
        "2026" + "1204",
        "2026-W49-4",
        pytest.param(PendingEqualityObject(), id="pending-equality-object"),
    ],
)
def test_address_row_refuses_non_calendar_terms_date(read_on):
    from dataclasses import replace

    with pytest.raises(AddressRefusal, match=r"^release_lineage_refused$"):
        replace(row(), terms_read_on=read_on)


class ForgedTextObject:
    """Invented non-text value that impersonates valid text operations."""

    def __eq__(self, other):
        return True

    def __ne__(self, other):
        return False

    def startswith(self, prefix):
        return True

    def __bool__(self):
        return True


@pytest.mark.parametrize(
    "field",
    [
        "feature_key",
        "source_id",
        "source_sha256",
        "licence_basis",
        "decision_record",
        "publisher",
        "terms_words",
        "source_url",
        "licence_id",
    ],
)
def test_address_row_refuses_forged_lineage_text(field):
    from dataclasses import replace

    with pytest.raises(AddressRefusal, match=r"^release_lineage_refused$"):
        replace(row(), **{field: ForgedTextObject()})


def test_address_row_refuses_non_text_building_subtype():
    from dataclasses import replace

    with pytest.raises(AddressRefusal, match=r"^release_row_refused$"):
        replace(row(), building_subtype=ForgedTextObject())


@pytest.mark.parametrize(
    "field",
    [
        "source_id",
        "source_sha256",
        "licence_basis",
        "decision_record",
        "publisher",
        "terms_words",
    ],
)
def test_stored_row_refuses_forged_lineage_text(field):
    with pytest.raises(AddressRefusal, match=r"^release_lineage_refused$"):
        stored_search({field: ForgedTextObject()})


@given(
    st.sampled_from(
        (
            "feature_key",
            "source_id",
            "source_sha256",
            "licence_basis",
            "decision_record",
            "publisher",
            "terms_words",
            "source_url",
            "licence_id",
        )
    ),
    st.one_of(
        st.none(), st.booleans(), st.integers(), st.binary(), st.lists(st.text())
    ),
)
def test_address_row_refuses_non_text_lineage_domain(field, value):
    from dataclasses import replace

    with pytest.raises(AddressRefusal, match=r"^release_lineage_refused$"):
        replace(row(), **{field: value})
