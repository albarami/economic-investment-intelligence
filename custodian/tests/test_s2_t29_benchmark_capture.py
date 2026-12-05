"""Benchmark capture routes, using invented intake and transport only."""

import hashlib
import json
from contextlib import contextmanager
from dataclasses import asdict, replace
from unittest.mock import Mock

import pytest
from custodian.tests.support.fetch_build import run_build
from custodian.tests.test_benchmarks import row
from custodian.tests.test_benchmarks_fetch import policy
from custodian.tests.test_fc_register_capture import pin

from eii_custodian.publicdata.fetch import certificate_pins as certs
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.fetch.report import skip_line
from eii_custodian.publicdata.fetch.transport import (
    Response,
    StreamResponse,
    TransportFault,
)

STAMP = "2026-12-04T00:00:00Z"
URL = "https://www.data.gov.qa/syn-benchmark"
BODY = b"invented-page"


def registry(source="wb_wdi"):
    return next(e for e in load_registry() if e.source_id == source)


def intake(cache, p, source="wb_wdi", body=BODY, **changes):
    folder = cache / "intake" / source
    folder.mkdir(parents=True)
    (folder / "body.html").write_bytes(body)
    receipt = dict(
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
    receipt.update(changes)
    (folder / "capture.json").write_text(json.dumps(receipt))


@pytest.fixture
def lookup(monkeypatch):
    watched = Mock(wraps=certs.load_capture)
    monkeypatch.setattr(certs, "load_capture", watched)
    return watched


def pending(tmp_path, source="wb_wdi", **kwargs):
    cache = tmp_path / "data" / "public_cache"
    cache.mkdir(parents=True, exist_ok=True)
    result = run_build(
        (replace(registry(source), landing_url=URL),),
        lambda _: pytest.fail("transport called"),
        cache,
        lambda: STAMP,
        lambda _: None,
        **kwargs,
    )
    return result, cache


def test_u1_absent_capture(tmp_path, lookup):
    p = replace(pin(), host="www.data.gov.qa")
    outcome, _ = pending(tmp_path, benchmark_capture_pins={"wb_wdi": p})
    assert (
        "SKIP wb_wdi benchmark_metadata_unconfirmed capture_route=tried_absent"
        in outcome.lines
    )
    assert lookup.call_count == 1


def test_u2_present_capture_is_held(tmp_path, lookup):
    from eii_custodian.publicdata.benchmarks.contracts import read_selected
    from eii_custodian.publicdata.fetch.snapshots import read_snapshot

    p = replace(pin(), host="www.data.gov.qa")
    cache = tmp_path / "data" / "public_cache"
    intake(cache, p)
    outcome, _ = pending(tmp_path, benchmark_capture_pins={"wb_wdi": p})
    assert (
        "SKIP wb_wdi benchmark_metadata_unconfirmed capture_route=captured_pending_confirmation"
        in outcome.lines
    )
    assert "wb_wdi" not in outcome.manifests
    assert not list((cache / "wb_wdi").rglob("*.manifest.json"))
    assert not any(line.startswith("PASS wb_wdi ") for line in outcome.lines)
    digest = hashlib.sha256(BODY).hexdigest()
    assert read_snapshot(cache / "wb_wdi" / "held", digest).body == BODY
    with pytest.raises(ValueError, match="selected_manifest_invalid"):
        read_selected(cache, "wb_wdi", digest)
    assert lookup.call_count == 1


def test_u3_no_pin_never_looks(tmp_path, lookup):
    intake(tmp_path / "data" / "public_cache", replace(pin(), host="www.data.gov.qa"))
    try:
        outcome, _ = pending(tmp_path, benchmark_capture_pins={})
        assert (
            "SKIP wb_wdi benchmark_metadata_unconfirmed capture_route=no_pinned_host"
            in outcome.lines
        )
    finally:
        lookup.assert_not_called()


def test_u4_shipped_closed_list(tmp_path, lookup):
    cache = tmp_path / "data" / "public_cache"
    cache.mkdir(parents=True)
    sources = ("wb_wdi", "imf_weo", "ilostat_qat", "unctad_fdi")
    outcome = run_build(
        tuple(registry(s) for s in sources),
        lambda _: pytest.fail("transport called"),
        cache,
        lambda: STAMP,
        lambda _: None,
    )
    for source in sources[:3]:
        assert (
            f"SKIP {source} benchmark_metadata_unconfirmed capture_route=no_pinned_host"
            in outcome.lines
        )
    assert "SKIP unctad_fdi benchmark_metadata_unconfirmed" in outcome.lines
    lookup.assert_not_called()


def test_u5_refused_capture(tmp_path, lookup):
    p = replace(pin(), host="www.data.gov.qa")
    cache = tmp_path / "data" / "public_cache"
    intake(cache, p, intermediate_sha256="0" * 64)
    outcome, _ = pending(tmp_path, benchmark_capture_pins={"wb_wdi": p})
    assert (
        "FAIL wb_wdi benchmark_capture_refused expected=admitted capture observed=NO_DATA"
        in outcome.lines
    )
    assert outcome.failure.check == "benchmark_capture_refused"
    assert not list((cache / "wb_wdi" / "held").rglob("*"))


def test_u6_other_pending_source_unchanged(tmp_path, lookup):
    p = replace(pin(), host="www.data.gov.qa")
    intake(tmp_path / "data" / "public_cache", p, "unctad_fdi")
    outcome, _ = pending(
        tmp_path, "unctad_fdi", benchmark_capture_pins={"unctad_fdi": p}
    )
    assert "SKIP unctad_fdi benchmark_metadata_unconfirmed" in outcome.lines
    lookup.assert_not_called()


def test_u7_refused_capture_keeps_later_lines(tmp_path, lookup):
    p = replace(pin(), host="www.data.gov.qa")
    cache = tmp_path / "data" / "public_cache"
    intake(cache, p, intermediate_sha256="0" * 64)
    outcome = run_build(
        (
            replace(registry("wb_wdi"), landing_url=URL),
            replace(registry("unctad_fdi"), landing_url=URL),
        ),
        lambda _: pytest.fail("transport called"),
        cache,
        lambda: STAMP,
        lambda _: None,
        benchmark_capture_pins={"wb_wdi": p},
    )
    fail = "FAIL wb_wdi benchmark_capture_refused expected=admitted capture observed=NO_DATA"
    skip = "SKIP unctad_fdi benchmark_metadata_unconfirmed"
    assert fail in outcome.lines
    assert skip in outcome.lines
    assert outcome.lines.index(fail) < outcome.lines.index(skip)
    assert outcome.failure.check == "benchmark_capture_refused"
    assert outcome.failure.source_id == "wb_wdi"
    assert not list((cache / "wb_wdi" / "held").rglob("*"))


def confirmed(tmp_path, send, *, pins=True):
    p = replace(
        policy("wb_wdi"),
        page=URL,
        url=URL + "-data",
        reviewed_urls=(URL, URL + "-data"),
    )
    entry = replace(
        registry(),
        skip_reason="",
        publisher=p.publisher,
        landing_url=p.page,
        url=p.url,
        fetch_host="www.data.gov.qa",
        row_count_min=1,
        row_count_max=5,
        columns=(("invented", "string"),),
    )
    payload = json.dumps([asdict(row("wb_wdi"))]).encode()

    @contextmanager
    def stream(url):
        yield StreamResponse(url, (), len(payload), iter((payload,)))

    cache = tmp_path / "data" / "public_cache"
    cache.mkdir(parents=True, exist_ok=True)
    kwargs = (
        {"benchmark_capture_pins": {"wb_wdi": replace(pin(), host="www.data.gov.qa")}}
        if pins
        else {}
    )
    return run_build(
        (entry,),
        send,
        cache,
        lambda: STAMP,
        lambda _: None,
        benchmark_policies={"wb_wdi": p},
        benchmark_stream=stream,
        **kwargs,
    )


def http403(url):
    raise TransportFault("http", url, 403)


def test_eligible_403_admits_the_capture(tmp_path, lookup, monkeypatch):
    from eii_custodian.publicdata.fetch import bounded

    bodies = []
    read = bounded.read_metadata

    def observe(*args, **kwargs):
        body = read(*args, **kwargs)
        bodies.append(body)
        return body

    monkeypatch.setattr(bounded, "read_metadata", observe)
    cache = tmp_path / "data" / "public_cache"
    intake(cache, replace(pin(), host="www.data.gov.qa"))
    outcome = confirmed(tmp_path, http403)
    assert "wb_wdi" in outcome.manifests
    assert bodies == [BODY]
    assert list((cache / "wb_wdi").glob("*.manifest.json"))
    assert not any("capture_route" in line for line in outcome.lines)
    assert lookup.call_count == 1


def test_absent_capture_records_tried_absent_beside_the_reason(tmp_path, lookup):
    outcome = confirmed(tmp_path, http403)
    assert "SKIP wb_wdi network_exhausted capture_route=tried_absent" in outcome.lines
    assert outcome.failure is None
    assert lookup.call_count == 1


@pytest.mark.parametrize("body", [b"robot check", b"paywall"])
def test_robot_check_body_tries_capture(tmp_path, lookup, body):
    outcome = confirmed(tmp_path, lambda u: Response(u, body, ()))
    assert "SKIP wb_wdi access_obstacle capture_route=tried_absent" in outcome.lines
    assert lookup.call_count == 1


@pytest.mark.parametrize("body", [b"sign in", b"sign-in"])
def test_sign_in_body_never_loads_capture(tmp_path, lookup, body):
    from eii_custodian.publicdata.benchmarks.fetch import fetch_benchmark

    intake(tmp_path / "data" / "public_cache", replace(pin(), host="www.data.gov.qa"))
    p = replace(policy(), page=URL, reviewed_urls=(URL, policy().url))
    e = replace(
        registry(p.source_id),
        skip_reason="",
        publisher=p.publisher,
        landing_url=URL,
        url=p.url,
        fetch_host="example.test",
        row_count_min=1,
        row_count_max=5,
        columns=(("invented", "string"),),
    )
    with pytest.raises(ValueError, match=r"^ilostat_qat access_obstacle$"):
        fetch_benchmark(
            e,
            p,
            lambda u: Response(u, body, ()),
            lambda _: None,
            tmp_path,
            lambda: STAMP,
            lambda _: None,
            pin=replace(pin(), host="www.data.gov.qa"),
        )
    lookup.assert_not_called()


def test_ineligible_http_does_not_load_capture(tmp_path, lookup):
    intake(tmp_path / "data" / "public_cache", replace(pin(), host="www.data.gov.qa"))

    def send(url):
        raise TransportFault("http", url, 404)

    outcome = confirmed(tmp_path, send)
    assert (
        "FAIL wb_wdi benchmark_validation_failed expected=verified benchmark observed=NO_DATA"
        in outcome.lines
    )
    lookup.assert_not_called()


@pytest.mark.parametrize(
    "case,reason",
    [
        ("pin", "transport_metadata_invalid"),
        ("size", "metadata_bytes"),
        ("host", "blocked_host"),
    ],
)
def test_pin_size_and_host_never_load_capture(tmp_path, lookup, case, reason):
    from eii_custodian.publicdata.benchmarks.fetch import fetch_benchmark

    p = replace(policy(), page=URL, reviewed_urls=(URL, policy().url))
    e = replace(
        registry(p.source_id),
        skip_reason="",
        publisher=p.publisher,
        landing_url=URL,
        url=p.url,
        fetch_host="example.test",
        row_count_min=1,
        row_count_max=5,
        columns=(("invented", "string"),),
    )

    def send(url):
        if case == "pin":
            raise certs.PinError("certificate_host_mismatch")
        return Response(
            "https://blocked.example.test/" if case == "host" else url,
            b"x" * (p.bytes[1] + 1) if case == "size" else b"robot check",
            (),
        )

    with pytest.raises(ValueError, match=f"^ilostat_qat {reason}$"):
        fetch_benchmark(
            e,
            p,
            send,
            lambda _: None,
            tmp_path,
            lambda: STAMP,
            lambda _: None,
            pin=replace(pin(), host="www.data.gov.qa"),
        )
    lookup.assert_not_called()


def test_c7_no_pin_preserves_refusal(tmp_path, lookup):
    outcome = confirmed(tmp_path, http403, pins=False)
    assert (
        "FAIL wb_wdi benchmark_validation_failed expected=verified benchmark observed=NO_DATA"
        in outcome.lines
    )
    lookup.assert_not_called()


@pytest.mark.parametrize("source", ["baci", "gravity"])
def test_c8_c9_other_metadata_never_loads_capture(tmp_path, lookup, source):
    if source == "baci":
        from custodian.tests.test_baci_fetch import build
    else:
        from custodian.tests.test_gravity_fetch import build

    cache = tmp_path / "data" / "public_cache"
    cache.mkdir(parents=True)
    intake(cache, replace(pin(), host="www.data.gov.qa"), "cepii_" + source)
    outcome = build(cache, byte_transport=http403)
    assert outcome.failure.check == "network_exhausted"
    assert any("network_exhausted" in line for line in outcome.lines)
    assert not any("capture_route" in line for line in outcome.lines)
    lookup.assert_not_called()


def test_r1_report_closed_routes():
    assert skip_line("wb_wdi", "reason") == "SKIP wb_wdi reason"
    for route in ("tried_absent", "no_pinned_host", "captured_pending_confirmation"):
        assert (
            skip_line("wb_wdi", "reason", capture_route=route)
            == f"SKIP wb_wdi reason capture_route={route}"
        )
    with pytest.raises(ValueError, match=r"^unsafe_report$"):
        skip_line("wb_wdi", "reason", capture_route="invented")
