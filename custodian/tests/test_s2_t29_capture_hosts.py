"""Closed source-bound capture hosts; invented DER and offline command plants."""

from dataclasses import replace
from types import MappingProxyType
from urllib.parse import urlsplit

import pytest
from custodian.tests import test_s2_t29_capture_pin_map as pin_map
from custodian.tests.support.fetch_build import run_build
from custodian.tests.test_build_resume import START
from custodian.tests.test_fc_register_capture import pin
from custodian.tests.test_s2_t29_benchmark_capture import intake, registry
from custodian.tests.test_s2_t29_fix10 import config_file

from commands import build_public
from eii_custodian.publicdata.benchmarks.fetch import CAPTURE_BEFORE_SKIP
from eii_custodian.publicdata.fetch import allowlist, certificate_pins
from eii_custodian.publicdata.fetch.allowlist import approve, host_of
from eii_custodian.publicdata.fetch.build import CACHE_RELATIVE
from eii_custodian.publicdata.fetch.page_requests import PIN_HOSTS

harness = pin_map.harness
command_setup = pin_map.command_setup
HOST = "syn-wdi-capture.invalid"
URL = "https://" + HOST + "/SYN-benchmark"
INVENTED = MappingProxyType({"wb_wdi": frozenset({HOST})})


def host_form_errors(mapping):
    """Return ordered, closed errors bound to their source and host."""
    errors = []
    for source, hosts in sorted(mapping.items()):
        for host in sorted(hosts):
            parts = urlsplit("https://" + host)
            checks = (
                (host != host.lower(), "not_lower"),
                (host != parts.hostname or parts.port is not None, "not_bare_host"),
                (host in PIN_HOSTS, "page_pin_host"),
                (not approve("https://" + host + "/").ok, "not_allowed"),
                (host != host_of(registry(source).landing_url), "not_landing_host"),
            )
            errors.extend((source, host, word) for failed, word in checks if failed)
    return errors


def test_n1a_shape():
    assert hasattr(certificate_pins, "BENCHMARK_CAPTURE_HOSTS"), (
        "BENCHMARK_CAPTURE_HOSTS absent"
    )
    mapping = certificate_pins.BENCHMARK_CAPTURE_HOSTS
    assert set(mapping) == {"wb_wdi"}
    assert set(mapping) <= CAPTURE_BEFORE_SKIP
    assert isinstance(mapping, MappingProxyType)
    with pytest.raises(TypeError):
        mapping["wb_wdi"] = frozenset()
    assert all(isinstance(hosts, frozenset) for hosts in mapping.values())
    assert all(isinstance(host, str) for hosts in mapping.values() for host in hosts)


def test_n1b_content():
    assert hasattr(certificate_pins, "BENCHMARK_CAPTURE_HOSTS"), (
        "BENCHMARK_CAPTURE_HOSTS absent"
    )
    assert dict(certificate_pins.BENCHMARK_CAPTURE_HOSTS) == {
        "wb_wdi": frozenset({"datatopics.worldbank.org"})
    }


def test_n1c_host_form():
    assert hasattr(certificate_pins, "BENCHMARK_CAPTURE_HOSTS"), (
        "BENCHMARK_CAPTURE_HOSTS absent"
    )
    assert host_form_errors(certificate_pins.BENCHMARK_CAPTURE_HOSTS) == []
    assert host_form_errors({"wb_wdi": {HOST}}) == [
        ("wb_wdi", HOST, "not_allowed"),
        ("wb_wdi", HOST, "not_landing_host"),
    ]
    assert "not_lower" in {
        word for _, _, word in host_form_errors({"wb_wdi": {"Syn-wdi-capture.invalid"}})
    }
    assert "page_pin_host" in {
        word for _, _, word in host_form_errors({"wb_wdi": {"eservices.qfc.qa"}})
    }


@pytest.fixture
def invented_hosts(monkeypatch):
    monkeypatch.setattr(
        certificate_pins, "BENCHMARK_CAPTURE_HOSTS", INVENTED, raising=False
    )


def test_n2_admit_wdi(tmp_path, invented_hosts):
    p = replace(pin(), host=HOST)
    spec = config_file(tmp_path, p.der, HOST, "wb_wdi")
    assert certificate_pins.load_pin(tmp_path, "wb_wdi", spec) == p


def refusal_cases():
    pairs = sorted(
        {
            (source, host)
            for source, hosts in getattr(
                certificate_pins, "BENCHMARK_CAPTURE_HOSTS", {}
            ).items()
            for host in hosts
        }
        | {("wb_wdi", HOST)}
    )
    return [
        pytest.param(source, host, variant, id=f"{source}:{host}-{variant}")
        for source, host in pairs
        for variant in (
            "a-imf_weo",
            "a-ilostat_qat",
            "b-SYN-source",
            "b-unctad_fdi",
            "c-prefix",
            "c-dot",
            "d-uppercase",
        )
    ]


@pytest.mark.parametrize("source,host,variant", refusal_cases())
def test_n3_host_mismatch(tmp_path, monkeypatch, source, host, variant):
    mapping = dict(getattr(certificate_pins, "BENCHMARK_CAPTURE_HOSTS", {}))
    mapping["wb_wdi"] = frozenset(mapping.get("wb_wdi", ())) | {HOST}
    monkeypatch.setattr(
        certificate_pins,
        "BENCHMARK_CAPTURE_HOSTS",
        MappingProxyType(mapping),
        raising=False,
    )
    if variant.startswith(("a-", "b-")):
        source = variant.split("-", 1)[1]
    elif variant == "c-prefix":
        host = "x" + host
    elif variant == "c-dot":
        host += "."
    else:
        host = host.upper()
    spec = config_file(tmp_path, pin().der, host, source)
    with pytest.raises(certificate_pins.PinError, match=r"^certificate_host_mismatch$"):
        certificate_pins.load_pin(tmp_path, source, spec)


def test_n4_null_map_lines(tmp_path, monkeypatch):
    entries = tuple(replace(registry(s), landing_url=URL) for s in pin_map.SOURCES)
    cache = tmp_path / "SYN-build"
    cache.mkdir()

    def build():
        return run_build(
            entries,
            lambda _: pytest.fail("SYN transport forbidden"),
            cache,
            lambda: START,
            lambda _: None,
            benchmark_capture_pins={},
        )

    before = build()
    monkeypatch.setattr(
        certificate_pins, "BENCHMARK_CAPTURE_HOSTS", INVENTED, raising=False
    )
    after = build()
    assert before.lines == after.lines
    for source in pin_map.SOURCES:
        assert (
            f"SKIP {source} benchmark_metadata_unconfirmed capture_route=no_pinned_host"
            in after.lines
        )


def command_values(tmp_path, monkeypatch, source):
    """Substitute invented landing URLs and use the existing command harness."""
    monkeypatch.setattr(allowlist, "ALLOWED_HOSTS", allowlist.ALLOWED_HOSTS | {HOST})
    entries = tuple(replace(registry(s), landing_url=URL) for s in pin_map.SOURCES)
    monkeypatch.setattr(build_public, "load_registry", lambda: entries)
    p = replace(pin(), host=HOST)
    cache = tmp_path / CACHE_RELATIVE
    intake(cache, p, source, initial_url=URL, final_url=URL)
    spec = config_file(cache, p.der, HOST, source)
    return p, {**pin_map.NULLS, source: spec}


@pytest.mark.real_capture_pins
def test_n5_command_capture(
    tmp_path, monkeypatch, command_setup, invented_hosts, capsys
):
    p, value = command_values(tmp_path, monkeypatch, "wb_wdi")
    code, transport, watched = command_setup(value)
    output = capsys.readouterr()
    assert code == 0, output.err
    assert watched.call_args.kwargs["benchmark_capture_pins"] == {"wb_wdi": p}
    assert (
        "SKIP wb_wdi benchmark_metadata_unconfirmed capture_route=captured_pending_confirmation"
        in output.out
    )
    for source in pin_map.SOURCES[1:]:
        assert (
            f"SKIP {source} benchmark_metadata_unconfirmed capture_route=no_pinned_host"
            in output.out
        )
    transport.assert_not_called()


@pytest.mark.real_capture_pins
def test_n6_moved_source_command(
    tmp_path, monkeypatch, command_setup, invented_hosts, capsys
):
    _, value = command_values(tmp_path, monkeypatch, "imf_weo")
    code, transport, watched = command_setup(value)
    assert code == 1
    assert (
        "imf_weo capture_pin_refused certificate_host_mismatch NO_DATA"
        in capsys.readouterr().err
    )
    transport.assert_not_called()
    watched.assert_not_called()
