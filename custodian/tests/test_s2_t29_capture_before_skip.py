"""Capture-before-skip behaviours, with invented pages and local intake only."""

import hashlib
import json
from dataclasses import replace

import pytest
from custodian.tests.test_fc_register_capture import pin
from custodian.tests.test_s2_t29_live_shapes import declaration, entry
from custodian.tests.test_s2_t29_pages import BODY, STAMP, page_entry, review

from eii_custodian.publicdata.fetch import certificate_pins as certs
from eii_custodian.publicdata.fetch.page_records import PageError, fetch_page
from eii_custodian.publicdata.fetch.snapshots import read_snapshot
from eii_custodian.publicdata.fetch.transport import Response, TransportFault

SOURCE = "SYN-capture-page"
URL = "https://www.data.gov.qa/syn-shape"
BODY_V2 = b"<html><body><p>SYN captured page</p></body></html>"


def prepared(tmp_path, monkeypatch, version, present):
    p = replace(pin(), host="www.data.gov.qa")
    monkeypatch.setattr(
        "eii_custodian.publicdata.fetch.page_acquire.load_pin", lambda *a: p
    )
    if version == 2:
        dec = declaration("citation_snapshot", {}, [])
        dec["pins"] = [{"host": p.host}]
        row, body = entry(dec, SOURCE), BODY_V2
    else:
        row = replace(page_entry(), source_id=SOURCE, key=SOURCE, url=URL)
        dec = review(row)
        dec.update(url=URL, reviewed_urls=[URL])
        body = BODY
    if present:
        folder = tmp_path / "intake" / SOURCE
        folder.mkdir(parents=True)
        (folder / "body.html").write_bytes(body)
        (folder / "capture.json").write_text(
            json.dumps(
                dict(
                    file="body.html",
                    initial_url=URL,
                    final_url=URL,
                    hops=[],
                    tool="SYN-browser",
                    captured_utc=STAMP,
                    sha256=hashlib.sha256(body).hexdigest(),
                    intermediate_host=p.host,
                    intermediate_sha256=p.sha256,
                    tls_verified=True,
                    access="visitor",
                )
            )
        )
    return row, dec, p, body


def refused(url):
    raise TransportFault("http", url, 403)


def failure_record(tmp_path, row):
    records = [
        json.loads(p.read_bytes())
        for p in (tmp_path / row.key / "failures").rglob("*.json")
        if "attempted_utc" in json.loads(p.read_bytes())
    ]
    assert len(records) == 1
    return records[0]


@pytest.mark.parametrize("version", [1, 2])
def test_eligible_403_on_a_non_school_page_admits_the_capture(
    tmp_path, monkeypatch, version
):
    row, dec, p, body = prepared(tmp_path, monkeypatch, version, True)
    result = fetch_page(
        row, refused, tmp_path, lambda: STAMP, lambda _: None, declaration=dec, pin=p
    )
    payload = json.loads(result.body)
    if version == 2:
        item = payload["inputs"][0]
        raw = read_snapshot(tmp_path / row.key / item["key"], item["identity"])
    else:
        raw = read_snapshot(tmp_path / row.key / "raw", payload["raw_identity"])
    assert raw.body == body
    assert not (tmp_path / row.key / "failures").exists()


@pytest.mark.parametrize("version", [1, 2])
def test_absent_capture_records_tried_absent_and_the_source(
    tmp_path, monkeypatch, version
):
    row, dec, p, _ = prepared(tmp_path, monkeypatch, version, False)
    with pytest.raises(PageError, match=r"^http_status$"):
        fetch_page(
            row,
            refused,
            tmp_path,
            lambda: STAMP,
            lambda _: None,
            declaration=dec,
            pin=p,
        )
    record = failure_record(tmp_path, row)
    assert record["reason"] == "http_status"
    assert record["capture_route"] == "tried_absent"
    assert record["source_id"] == SOURCE
    assert record["attempted_utc"] == STAMP


@pytest.mark.parametrize("kind", ["declaration", "body"])
def test_sign_in_lists_setup_or_spend_and_does_not_read(tmp_path, monkeypatch, kind):
    dec = declaration(
        "refusal",
        {
            "reason": "anonymous_access_not_approved",
            "observed_utc": STAMP,
            "decision": "SYN visitor-only",
        },
        [],
    )
    row = entry(dec, "suppliers_tawteen")
    reason = "anonymous_access_not_approved"
    if kind == "body":
        from custodian.tests.test_s2_t29_live_shapes import embedded

        dec, _, _ = embedded()
        row = entry(dec)
        reason = "unavailable"
    calls = []

    def send(url):
        calls.append(url)
        return Response(url, b"sign in", ())

    from unittest.mock import patch

    with patch.object(certs, "load_capture") as load:
        with pytest.raises(PageError, match=reason):
            fetch_page(
                row, send, tmp_path, lambda: STAMP, lambda _: None, declaration=dec
            )
        load.assert_not_called()
    assert calls == ([] if kind == "declaration" else [URL])
    record = failure_record(tmp_path, row)
    assert record["reason"] == reason
    assert record["owner_choice"] == "setup_or_spend"
    assert "capture_route" not in record


@pytest.mark.parametrize("version", [1, 2])
@pytest.mark.parametrize("with_pin", [True, False])
def test_non_school_absence_preserves_transport_reason(
    tmp_path, monkeypatch, with_pin, version
):
    row, dec, p, _ = prepared(tmp_path, monkeypatch, version, False)
    if version == 2 and not with_pin:
        dec["pins"] = []
    calls = []

    def missing(*args, **kwargs):
        calls.append(args)
        return None

    if version == 1:
        monkeypatch.setattr(
            "eii_custodian.publicdata.fetch.page_records.load_capture", missing
        )
    else:
        monkeypatch.setattr(certs, "load_capture", missing)

    def unreachable(url):
        raise TransportFault("unreachable", url)

    with pytest.raises(PageError, match=r"^unreachable$"):
        fetch_page(
            row,
            unreachable,
            tmp_path,
            lambda: STAMP,
            lambda _: None,
            declaration=dec,
            pin=p if with_pin else None,
        )
    record = failure_record(tmp_path, row)
    assert record["reason"] == "unreachable"
    assert bool(calls) is with_pin
    if with_pin:
        assert record["capture_route"] == "tried_absent"
    else:
        assert "capture_route" not in record


@pytest.mark.parametrize("body", [b"paywall", b"robot check"])
@pytest.mark.parametrize("with_pin", [True, False])
def test_v1_obstacle_absence_keeps_unavailable(tmp_path, monkeypatch, body, with_pin):
    row, dec, p, _ = prepared(tmp_path, monkeypatch, 1, False)
    calls = []

    def missing(*args, **kwargs):
        calls.append(args)
        return None

    monkeypatch.setattr(
        "eii_custodian.publicdata.fetch.page_records.load_capture", missing
    )
    with pytest.raises(PageError) as raised:
        fetch_page(
            row,
            lambda url: Response(url, body, (), status=200),
            tmp_path,
            lambda: STAMP,
            lambda _: None,
            declaration=dec,
            pin=p if with_pin else None,
        )
    assert str(raised.value) == "unavailable"
    record = failure_record(tmp_path, row)
    assert record["reason"] == "unavailable"
    assert bool(calls) is with_pin
    if with_pin:
        assert record["capture_route"] == "tried_absent"
    else:
        assert "capture_route" not in record


@pytest.mark.parametrize("body", [b"paywall", b"robot check"])
def test_v1_school_obstacle_absence_keeps_unavailable(tmp_path, monkeypatch, body):
    row, dec, p, _ = prepared(tmp_path, monkeypatch, 1, False)
    row = replace(row, source_id="schools_private_directory")
    calls = []

    def missing(*args, **kwargs):
        calls.append(args)
        return None

    monkeypatch.setattr(
        "eii_custodian.publicdata.fetch.page_records.load_capture", missing
    )

    with pytest.raises(PageError) as raised:
        fetch_page(
            row,
            lambda url: Response(url, body, (), status=200),
            tmp_path,
            lambda: STAMP,
            lambda _: None,
            declaration=dec,
            pin=p,
        )
    assert str(raised.value) == "unavailable"
    record = failure_record(tmp_path, row)
    assert record["reason"] == "unavailable"
    assert len(calls) == 1
    assert record["capture_route"] == "tried_absent"


def test_v1_school_transport_absence_keeps_access_failed(tmp_path, monkeypatch):
    row, dec, p, _ = prepared(tmp_path, monkeypatch, 1, False)
    row = replace(row, source_id="schools_private_directory")
    calls = []

    def missing(*args, **kwargs):
        calls.append(args)
        return None

    monkeypatch.setattr(
        "eii_custodian.publicdata.fetch.page_records.load_capture", missing
    )

    def unreachable(url):
        raise TransportFault("unreachable", url)

    with pytest.raises(PageError) as raised:
        fetch_page(
            row,
            unreachable,
            tmp_path,
            lambda: STAMP,
            lambda _: None,
            declaration=dec,
            pin=p,
        )
    assert str(raised.value) == "access_failed"
    record = failure_record(tmp_path, row)
    assert record["reason"] == "access_failed"
    assert len(calls) == 1
    assert record["capture_route"] == "tried_absent"


@pytest.mark.parametrize("version", [1, 2])
def test_pinned_credentials_never_load_capture(tmp_path, monkeypatch, version):
    from unittest.mock import patch

    row, dec, p, _ = prepared(tmp_path, monkeypatch, version, False)
    if version == 2:
        from custodian.tests.test_s2_t29_live_shapes import embedded

        dec, _, _ = embedded()
        dec["pins"] = [{"host": p.host}]
        row = entry(dec)
    target = (
        "eii_custodian.publicdata.fetch.page_records.load_capture"
        if version == 1
        else "eii_custodian.publicdata.fetch.certificate_pins.load_capture"
    )
    with patch(target, return_value=None) as load:
        with pytest.raises(PageError) as raised:
            fetch_page(
                row,
                lambda url: Response(url, b"sign in", (), status=200),
                tmp_path,
                lambda: STAMP,
                lambda _: None,
                declaration=dec,
                pin=p,
            )
        load.assert_not_called()
    assert str(raised.value) == "unavailable"
    record = failure_record(tmp_path, row)
    assert record["reason"] == "unavailable"
    assert record["owner_choice"] == "setup_or_spend"
    assert "capture_route" not in record


def test_v1_school_missing_pin_refuses_before_transport(tmp_path, monkeypatch):
    from unittest.mock import Mock

    row, dec, _, _ = prepared(tmp_path, monkeypatch, 1, False)
    row = replace(row, source_id="schools_private_directory")
    send = Mock(return_value=Response(URL, b"paywall", (), status=200))
    lookup = Mock(return_value=None)
    monkeypatch.setattr(
        "eii_custodian.publicdata.fetch.page_records.load_capture", lookup
    )
    with pytest.raises(certs.PinError, match=r"^certificate_chain_incomplete$"):
        fetch_page(row, send, tmp_path, lambda: STAMP, lambda _: None, declaration=dec)
    send.assert_not_called()
    lookup.assert_not_called()
    assert not (tmp_path / row.key / "failures").exists()


@pytest.mark.parametrize("body", [b"paywall", b"robot check"])
def test_v2_school_obstacle_absence_keeps_unavailable(tmp_path, monkeypatch, body):
    row, dec, p, _ = prepared_school_absence(tmp_path, monkeypatch, 2)
    row = replace(row, source_id="schools_private_directory")
    calls = []

    def missing(*args, **kwargs):
        calls.append(args)
        return None

    monkeypatch.setattr(certs, "load_capture", missing)
    with pytest.raises(PageError) as raised:
        fetch_page(
            row,
            lambda url: Response(url, body, (), status=200),
            tmp_path,
            lambda: STAMP,
            lambda _: None,
            declaration=dec,
            pin=p,
        )
    assert str(raised.value) == "unavailable"
    assert len(calls) == 1
    record = failure_record(tmp_path, row)
    assert record["reason"] == "unavailable"
    assert record["capture_route"] == "tried_absent"


def test_v2_school_transport_absence_keeps_access_failed(tmp_path, monkeypatch):
    row, dec, p, _ = prepared_school_absence(tmp_path, monkeypatch, 2)
    row = replace(row, source_id="schools_private_directory")
    calls = []

    def missing(*args, **kwargs):
        calls.append(args)
        return None

    monkeypatch.setattr(certs, "load_capture", missing)

    def unreachable(url):
        raise TransportFault("unreachable", url)

    with pytest.raises(PageError) as raised:
        fetch_page(
            row,
            unreachable,
            tmp_path,
            lambda: STAMP,
            lambda _: None,
            declaration=dec,
            pin=p,
        )
    assert str(raised.value) == "access_failed"
    assert len(calls) == 1
    record = failure_record(tmp_path, row)
    assert record["reason"] == "access_failed"
    assert record["capture_route"] == "tried_absent"


@pytest.mark.parametrize(
    ("body", "reason"),
    [
        (b"paywall", "unavailable"),
        (b"robot check", "unavailable"),
        (None, "access_failed"),
    ],
)
def test_school_absence_reason_and_route_parity(tmp_path, monkeypatch, body, reason):
    outcomes = []
    for version in (1, 2):
        row, dec, p, _ = prepared_school_absence(tmp_path, monkeypatch, version)
        row = replace(row, source_id="schools_private_directory")

        def send(url):
            if body is None:
                raise TransportFault("unreachable", url)
            return Response(url, body, (), status=200)

        with pytest.raises(PageError) as raised:
            fetch_page(
                row,
                send,
                tmp_path / f"v{version}",
                lambda: STAMP,
                lambda _: None,
                declaration=dec,
                pin=p,
            )
        assert str(raised.value) == reason
        record = failure_record(tmp_path / f"v{version}", row)
        outcomes.append((str(raised.value), record["capture_route"]))
    assert outcomes == [(reason, "tried_absent"), (reason, "tried_absent")]


def prepared_school_absence(tmp_path, monkeypatch, version):
    row, dec, p, body = prepared(tmp_path, monkeypatch, version, False)
    if version == 2:
        from custodian.tests.test_s2_t29_live_acquire import school

        dec, _ = school()
        dec["pins"] = [{"host": p.host}]
        row = entry(dec, "schools_private_directory")
    return row, dec, p, body


def test_v2_non_school_failed_transport_keeps_unreachable(tmp_path, monkeypatch):
    from unittest.mock import Mock

    row, dec, p, _ = prepared(tmp_path, monkeypatch, 2, False)
    lookup = Mock(return_value=None)
    monkeypatch.setattr(certs, "load_capture", lookup)

    def send(url):
        raise TransportFault("unreachable", url)

    with pytest.raises(PageError, match=r"^unreachable$"):
        fetch_page(
            row, send, tmp_path, lambda: STAMP, lambda _: None, declaration=dec, pin=p
        )
    lookup.assert_called_once()
    record = failure_record(tmp_path, row)
    assert record["reason"] == "unreachable"
    assert record["capture_route"] == "tried_absent"


def test_v2_school_terminal_failed_transport_keeps_unreachable(tmp_path, monkeypatch):
    from unittest.mock import Mock

    row, dec, p, _ = prepared_school_absence(tmp_path, monkeypatch, 2)
    row = replace(row, terms_url=row.url)
    lookup = Mock(return_value=None)
    monkeypatch.setattr(certs, "load_capture", lookup)

    def send(url):
        raise TransportFault("unreachable", url)

    with pytest.raises(PageError, match=r"^unreachable$"):
        fetch_page(
            row, send, tmp_path, lambda: STAMP, lambda _: None, declaration=dec, pin=p
        )
    lookup.assert_not_called()
    assert not (tmp_path / row.key / "failures").exists()


def test_non_school_redirect_guard_writes_no_failure_record(tmp_path, monkeypatch):
    from http.client import HTTPMessage
    from urllib.request import Request

    from eii_custodian.publicdata.fetch import transport as wire

    row, dec, p, _ = prepared(tmp_path, monkeypatch, 2, False)

    def send(url):
        return wire._redirect_guard([])().redirect_request(
            Request(url), None, 302, "SYN", HTTPMessage(), row.terms_url
        )

    with pytest.raises(PageError, match=r"^blocked_host$"):
        fetch_page(
            row, send, tmp_path, lambda: STAMP, lambda _: None, declaration=dec, pin=p
        )
    assert not any((tmp_path / row.key / "failures").rglob("*"))


def test_school_redirect_guard_keeps_failure_record(tmp_path, monkeypatch):
    from http.client import HTTPMessage
    from urllib.request import Request

    from eii_custodian.publicdata.fetch import transport as wire

    row, dec, p, _ = prepared_school_absence(tmp_path, monkeypatch, 2)

    def send(url):
        return wire._redirect_guard([])().redirect_request(
            Request(url), None, 302, "SYN", HTTPMessage(), url + "/SYN-unreviewed"
        )

    with pytest.raises(PageError, match=r"^blocked_host$"):
        fetch_page(
            row, send, tmp_path, lambda: STAMP, lambda _: None, declaration=dec, pin=p
        )
    record = failure_record(tmp_path, row)
    assert record["reason"] == "blocked_host"


def test_non_school_size_guard_writes_no_failure_record(tmp_path, monkeypatch):
    from eii_custodian.publicdata.fetch.transport import BodyTooLarge

    row, dec, p, _ = prepared(tmp_path, monkeypatch, 2, False)

    def send(url):
        raise BodyTooLarge(url, 65536, "more than 65536")

    with pytest.raises(PageError, match=r"^body_bytes$"):
        fetch_page(
            row, send, tmp_path, lambda: STAMP, lambda _: None, declaration=dec, pin=p
        )
    assert not any((tmp_path / row.key / "failures").rglob("*"))


def test_non_school_status_guard_writes_no_failure_record(tmp_path, monkeypatch):
    row, dec, p, _ = prepared(tmp_path, monkeypatch, 2, False)

    def send(url):
        raise TransportFault("http", url, 500)

    with pytest.raises(PageError, match=r"^http_status$"):
        fetch_page(
            row, send, tmp_path, lambda: STAMP, lambda _: None, declaration=dec, pin=p
        )
    assert not any((tmp_path / row.key / "failures").rglob("*"))


@pytest.mark.parametrize("version", [1, 2])
def test_w1_captured_wall_is_not_stored(tmp_path, monkeypatch, version):
    row, dec, p, _ = prepared(tmp_path, monkeypatch, version, True)
    folder = tmp_path / "intake" / SOURCE
    body = b"<html><body><p>robot check</p></body></html>"
    (folder / "body.html").write_bytes(body)
    receipt = json.loads((folder / "capture.json").read_text())
    receipt["sha256"] = hashlib.sha256(body).hexdigest()
    (folder / "capture.json").write_text(json.dumps(receipt))
    with pytest.raises(PageError, match=r"^unavailable$"):
        fetch_page(
            row,
            refused,
            tmp_path,
            lambda: STAMP,
            lambda _: None,
            declaration=dec,
            pin=p,
        )
    assert all(path.name == "failures" for path in (tmp_path / row.key).glob("*"))
