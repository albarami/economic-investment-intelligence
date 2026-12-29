"""The reviewed calendar line, exercised only with invented pages and transport."""

import html
import json
import socket

import pytest
from custodian.tests.support.fetch_build import run_build

from eii_custodian.publicdata.fetch.page_records import fetch_page, load_declaration
from eii_custodian.publicdata.fetch.page_requests import check_target
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.fetch.transport import Response

KEY = "events_visit_qatar"
LIMIT = 4_000_000
STAMP = "2040-05-03T05:00:00Z"
TARGET = "https://visitqatar.com/intl-en/events-calendar"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def refuse(*_args, **_kwargs):
        pytest.fail("calendar test attempted a socket")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)
    monkeypatch.setattr(socket, "getaddrinfo", refuse)


@pytest.fixture
def row():
    return next(row for row in load_registry() if row.key == KEY)


def invented_record(schema):
    """Fill the reviewed schema with invented values, including nested objects."""
    if schema["kind"] != "object":
        return {"string": "SYN Ember", "boolean": False, "integer": 1, "array": []}[
            schema["kind"]
        ]
    record = {
        name: invented_record(child)
        for name, child in schema["fields"].items()
        if not child["optional"]
    }
    if "iso" in record:
        record["iso"] = "2040-06-01T16:00:00+03:00"
    return record


def invented_page(size=None):
    declaration = load_declaration(KEY)
    record = invented_record(declaration["shape"]["record_schema"])
    tag = (
        '<vq-event-listing :events="'
        + html.escape(json.dumps([record]))
        + '"></vq-event-listing>'
    )
    body = ("<html><body>" + tag * 2 + "</body></html>").encode()
    return body if size is None else body + b" " * (size - len(body))


def invented_transport(row, body, seen, target=TARGET):
    """Ask the real request-frame guard before following an invented redirect."""

    def transport(url):
        seen.append(url)
        if url == row.terms_url:
            return Response(url, b"<html><body>SYN terms</body></html>", ())
        assert url == row.url
        check_target(target)
        return Response(target, body, (target,))

    return transport


def acquire(row, archive, body, seen, target=TARGET):
    return fetch_page(
        row,
        invented_transport(row, body, seen, target),
        archive,
        lambda: STAMP,
        lambda _seconds: None,
    )


def test_first_calendar_is_open_with_its_limit():
    declaration = load_declaration(KEY)
    assert (declaration["hold"], declaration["max_bytes"]) == (None, LIMIT)


def test_a_page_of_exactly_the_limit_is_kept(tmp_path, row):
    body = invented_page(LIMIT)
    assert len(body) == LIMIT
    result = acquire(row, tmp_path, body, [])
    assert result.path.is_file()
    assert json.loads(result.body)["rows"][0]["title"] == "SYN Ember"
    assert result.sidecar["inputs"][0]["upstream_sha256"]


def test_one_byte_over_the_limit_refuses(tmp_path, row):
    body = invented_page(LIMIT + 1)
    assert len(body) == LIMIT + 1
    with pytest.raises(ValueError, match=r"^metadata_bytes$"):
        acquire(row, tmp_path, body, [])
    assert not list(tmp_path.rglob("*"))


def test_the_reviewed_redirect_is_followed(tmp_path, row):
    seen = []
    result = acquire(row, tmp_path, invented_page(), seen)
    assert seen == [row.url, row.terms_url]
    assert json.loads(result.body)["inputs"][0]["url"] == TARGET


def test_another_path_of_the_same_host_is_refused(tmp_path, row):
    with pytest.raises(ValueError, match=r"^blocked_host$"):
        acquire(
            row,
            tmp_path,
            invented_page(),
            [],
            "https://visitqatar.com/intl-en/syn-other",
        )
    assert not list(tmp_path.rglob("*"))


def test_the_other_held_pages_stay_held():
    holds = {
        "insurance_tables": "acquisition_bound_unconfirmed",
        "events_qncc": "schema_evidence_pending",
        "manateq_tariffs": "acquisition_bound_unconfirmed",
        "monaqasat_classified": "acquisition_bound_unconfirmed",
        "schools_private_directory": "acquisition_bound_unconfirmed",
    }
    for key, hold in holds.items():
        declaration = load_declaration(key)
        assert (declaration["hold"], declaration["max_bytes"]) == (hold, None)


def test_the_ordinary_build_asks_nothing(tmp_path, row):
    seen = []

    def forbidden(url):
        seen.append(url)
        pytest.fail("ordinary build requested the calendar")

    outcome = run_build(
        (row,), forbidden, tmp_path, lambda: STAMP, lambda _seconds: None
    )
    assert seen == []
    assert outcome.failure is None
    assert f"SKIP {KEY} event_copy_unselected" in outcome.lines
    assert row.release_tables == ("pub_dated_event",)
    assert not (tmp_path / KEY).exists()
