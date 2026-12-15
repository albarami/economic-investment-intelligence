"""S2-T27 R8b: invented acquisitions only; no live transport or cache."""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from functools import lru_cache
from http.client import HTTPMessage
from urllib.request import Request

import pytest

from eii_custodian.publicdata import assembly_sources, completeness
from eii_custodian.publicdata.fetch import registry
from eii_custodian.publicdata.fetch import transport as wire
from eii_custodian.publicdata.fetch.allowlist import approve
from eii_custodian.publicdata.fetch.build import fetch_entry, run_build
from eii_custodian.publicdata.fetch.page_acquire import fetch
from eii_custodian.publicdata.fetch.page_records import load_declaration

PARENTS = (
    "ref_min_wage",
    "ref_wps_report",
    "ref_expansion_method",
    "ref_gov_hours",
    "ref_friday_closure",
    "ref_transit_hours",
    "ref_summer_work",
    "ref_truck_hours",
    "ref_ramadan_public_hours",
    "ref_ramadan_private_hours",
    "ref_ramadan_transit_hours",
    "ref_traffic_index",
)
SIBLING_KEYS = {
    "ref_min_wage": "ref_min_wage/page-e55d859e6a853b4ec03e59cb29c1488c405a1e9135cf291071913c5ac2dbf07b",
    "ref_wps_report": "ref_wps_report/page-4c51b616dd041abab71583d3393df30a315ca6ed56232057c30ecaf1530bb934",
    "ref_expansion_method": "ref_expansion_method/page-a7bebae20a50d5e8fdaf58a1db92fdf7bec961072d79e3a6353126bd2a16aee0",
    "ref_gov_hours": "ref_gov_hours/page-ccec9450f1b0308227755624ffd54694e1fe61fe415508ce11ae108e2119313c",
    "ref_friday_closure": "ref_friday_closure/page-e7412618a505931667a29fe7735b9ac5bab0361baa8c06865098ef3109245b30",
    "ref_transit_hours": "ref_transit_hours/page-9bb139edbacc251b3a08d8220c51f9fa4c43579479a19e52acdb7ba37be5c4cf",
    "ref_summer_work": "ref_summer_work/page-382f965bf4a670f0ab2cddb32e78c051782792f8e6cdc1f858e4760f8bb95c60",
    "ref_truck_hours": "ref_truck_hours/page-98f0f474f623ab429bb788b8c4380b07f93ae2c92e7b88e50c8834f57168de84",
    "ref_ramadan_public_hours": "ref_ramadan_public_hours/page-26dc931718b6750f613b767542e9b86795f1944606c73785cb1d030ff021a69b",
    "ref_ramadan_private_hours": "ref_ramadan_private_hours/page-c1562d1efbe6969605aa6c2bd4a85057e01362aedaacf72286a41228f73653d5",
    "ref_ramadan_transit_hours": "ref_ramadan_transit_hours/page-ab423654562390b2a37f1e71009ec34a8ba9fb7da409da3d69f42d20ad70ff28",
    "ref_traffic_index": "ref_traffic_index/page-baa9e1c87ab9b2292ff7f85d03fcaebd7895d71a4c57ec30f754fefbc85d0973",
}

STAMP = "2026-12-01T00:00:00Z"
HTML = b'<html><body><p>SYN article</p><input name="__RequestVerificationToken" value="SYN"></body></html>'
TERMS = b"<html><body>SYN terms</body></html>"
PDF = b"%PDF-1.7\n%\xe2\xe3\xcf\xd3\nSYN invented file\n%%EOF\n"


@lru_cache
def rows():
    return registry.load_registry()


def parent(key):
    return next(row for row in rows() if row.key == key)


def synthetic_sibling(key):
    p = parent(key)
    return replace(
        p,
        key=SIBLING_KEYS[key],
        kind="https_file" if p.url.endswith(".pdf") else "public_page",
        extension="pdf" if p.url.endswith(".pdf") else "html",
        fetch_host=wire.host_of(p.url),
        release_tables=(),
        columns=(),
        caveat_keys=(),
    )


def lookup(key, entries=None):
    function = getattr(registry, "citation_sibling", None)
    assert callable(function), "parent-to-sibling lookup is absent"
    return function(key, rows() if entries is None else entries)


def review(row):
    return dict(
        version=2,
        kind="citation_snapshot",
        url=row.url,
        reviewed_urls=[row.url] + ([row.terms_url] if row.terms_url else []),
        columns=[],
        as_of="retrieval_date",
        publisher_date=None,
        period_fields=[],
        bounds_basis="unconfirmed",
        bounds_reason="SYN unparsed snapshot",
        pins=[],
        evidence="SYN invented transport",
        hold=None,
        max_bytes=8 * 1024 * 1024,
        shape={},
    )


def run(row, tmp_path, answer=None):
    requests = []

    def injected(url):
        requests.append(url)
        if answer is not None:
            return answer(url)
        return wire.Response(
            url,
            PDF if row.extension == "pdf" else HTML if url == row.url else TERMS,
            (),
            status=200,
        )

    result = run_build(
        (row,), injected, tmp_path, lambda: STAMP, lambda _: None, _fetch_only=True
    )
    return requests, result


def test_twelve_parents():
    assert {
        r.key for r in rows() if r.source_id in PARENTS and r.kind == "citation_only"
    } == set(PARENTS)


def test_wage_lineage():
    row = parent("ref_min_wage")
    assert row.kind == "citation_only"
    assert row.release_tables == ("pub_wage_table",)
    assert (
        row.url
        == "https://www.ilo.org/resource/news/qatar-adopts-non-discriminatory-minimum-wage"
    )


@pytest.mark.parametrize("key", PARENTS)
def test_lookup(key):
    sibling = lookup(key)
    assert sibling == synthetic_sibling(key) or (
        sibling.key == synthetic_sibling(key).key and sibling.url == parent(key).url
    )
    assert (
        sibling.source_id == key and not sibling.release_tables and not sibling.columns
    )
    assert sibling.extension == synthetic_sibling(key).extension
    assert approve(sibling.url).ok


@pytest.mark.parametrize(
    "change,reason",
    [
        ("missing", "sibling_count"),
        ("duplicate", "sibling_count"),
        ("hash", "sibling_mismatch"),
        ("url", "sibling_mismatch"),
        ("source", "sibling_mismatch"),
    ],
)
def test_lookup_refusal(change, reason):
    key = "ref_min_wage"
    sibling = lookup(key)
    assert sibling in rows()
    valid = (*(r for r in rows() if not r.key.startswith(key + "/page-")), sibling)
    assert registry.citation_sibling(key, valid) == sibling
    if change == "missing":
        modified = valid[:-1]
    elif change == "duplicate":
        modified = (*valid, replace(sibling, key=sibling.key + "x"))
    else:
        patch = {
            "hash": {"key": sibling.key + "x"},
            "url": {"url": sibling.url + "/SYN"},
            "source": {"source_id": "ref_gov_hours"},
        }[change]
        modified = (*valid[:-1], replace(sibling, **patch))
    function = getattr(registry, "citation_sibling", None)
    assert callable(function), "parent-to-sibling lookup is absent"
    with pytest.raises(registry.RegistryError, match="^" + reason + "$"):
        function(key, modified)


@pytest.mark.parametrize("key", PARENTS)
def test_archive(key, tmp_path):
    sibling = next((r for r in rows() if r.key == synthetic_sibling(key).key), None)
    assert sibling is not None, "missing fetched sibling"
    assert sibling.extension == synthetic_sibling(key).extension
    requests, result = run(sibling, tmp_path)
    assert result.failure is None, result.failure
    assert requests == [sibling.url] + (
        [sibling.terms_url] if sibling.terms_url else []
    )
    metas = [json.loads(p.read_text()) for p in tmp_path.rglob("*.meta.json")]
    body = PDF if sibling.extension == "pdf" else HTML
    digest = hashlib.sha256(body).hexdigest()
    dated = "/" + sibling.key + "/" + STAMP[:10] + "/"
    held = [
        m
        for p in tmp_path.rglob("*.meta.json")
        if ("/inputs/" in str(p) or (sibling.extension == "pdf" and dated in str(p)))
        for m in [json.loads(p.read_text())]
        if m.get("upstream_sha256", m.get("sha256")) == digest
    ]
    assert len(held) == 1, metas
    assert held[0]["fetch_url"] == sibling.url
    assert held[0]["retrieved_utc"] == STAMP and held[0]["source_id"] == key
    if sibling.extension == "pdf":
        files = list(tmp_path.rglob("*.pdf"))
        assert files and all(p.read_bytes() == PDF for p in files)
        assert any(dated in str(p) for p in files)
    else:
        assert held[0]["representation"] == "form_secret_removed"
        assert held[0]["upstream_sha256"] == digest


def test_locator(tmp_path):
    row = parent("gis_locator")
    assert row.url.endswith("/GeocodeServer?f=json")
    requests, result = run(
        row,
        tmp_path,
        lambda url: wire.Response(url, b'{"SYN":"locator"}', (), status=200),
    )
    assert result.failure is None
    assert requests == [row.url]
    assert [a.get("terms_unread_reason") for a in result.terms_attempts] == [
        "host_not_allow_listed"
    ]
    assert any(p.read_bytes() == b'{"SYN":"locator"}' for p in tmp_path.rglob("*.json"))


@pytest.mark.parametrize(
    "case,reason",
    [
        ("same_redirect", "blocked_host"),
        ("cross_redirect", "blocked_host"),
        ("final", "blocked_host"),
        ("hops", "blocked_host"),
        ("206", "http_status"),
        ("203", "http_status"),
        ("error", "http_status"),
        ("oversize", "metadata_bytes"),
        ("html", "pdf_content"),
        ("stream", "metadata_bytes"),
    ],
)
def test_pdf_frame(case, reason, tmp_path, monkeypatch):
    enable_hosts(monkeypatch)
    row = registry.citation_sibling("ref_wps_report", rows())

    def answer(url):
        if case == "error":
            raise wire.TransportFault("http", url, 404)
        if case == "stream":

            class Stream:
                def __init__(self):
                    self.headers = {}
                    self.consumed = 0

                def read(self, size):
                    self.consumed += size
                    assert self.consumed <= 64 * 1024 * 1024 + wire.READ_CHUNK_BYTES, (
                        "stream read past bound"
                    )
                    prefix = b"%PDF-" if self.consumed == size else b""
                    return prefix + b"x" * (size - len(prefix))

            bounded = wire._bounded_body(Stream(), url)
            return wire.Response(url, bounded, (), status=200)
        target = (
            row.url + "/SYN"
            if case != "cross_redirect"
            else "https://www.tomtom.com/SYN"
        )
        if case in {"same_redirect", "cross_redirect"}:
            guard = wire._redirect_guard([])()
            guard.redirect_request(
                Request(url), None, 302, "SYN", HTTPMessage(), target
            )
        return wire.Response(
            target if case == "final" else url,
            PDF + b"x" * (64 * 1024 * 1024 + 1 - len(PDF))
            if case == "oversize"
            else HTML
            if case == "html"
            else PDF,
            (url,) if case == "hops" else (),
            status=int(case) if case in {"206", "203"} else 200,
        )

    _, result = run(row, tmp_path, answer)
    assert result.failure is not None, "PDF frame admitted invalid response"
    assert result.failure.check == reason
    assert not list(tmp_path.rglob("*.meta.json"))
    assert {p.name for p in tmp_path.rglob("*") if p.is_file()} <= {"build-log.json"}


@pytest.mark.parametrize(
    "case",
    ["article_terms", "terms_article", "undeclared", "final", "hops", "membership"],
)
def test_page_frame(case, tmp_path, monkeypatch):
    enable_hosts(monkeypatch)
    row = registry.citation_sibling("ref_ramadan_public_hours", rows())
    declaration = review(row)
    if case == "membership":
        declaration["reviewed_urls"].remove(row.terms_url)
    requests = []

    def injected(url):
        requests.append(url)
        if (
            case == "article_terms"
            or (case == "terms_article" and url == row.terms_url)
            or case == "undeclared"
        ):
            target = (
                row.terms_url
                if case == "article_terms"
                else row.url
                if case == "terms_article"
                else row.url + "/SYN"
            )
            wire._redirect_guard([])().redirect_request(
                Request(url), None, 302, "SYN", HTTPMessage(), target
            )
        return wire.Response(
            row.terms_url if case == "final" else url,
            HTML if url == row.url else TERMS,
            (url,) if case == "hops" else (),
            status=200,
        )

    with pytest.raises((ValueError, wire.TransportFault)) as refused:
        fetch(row, declaration, injected, tmp_path, lambda: STAMP, lambda _: None)
    reason = (
        refused.value.kind
        if isinstance(refused.value, wire.TransportFault)
        else str(refused.value)
    )
    assert reason == "blocked_host"
    assert not list(tmp_path.rglob("*.meta.json"))
    assert not any(p.is_file() for p in tmp_path.rglob("*"))
    if case == "membership":
        assert requests == [row.url]


def test_non_citation_file_control(tmp_path):
    row = replace(parent("gis_locator"), extension="bin", terms_url="")

    def injected(url):
        target = "https://www.data.gov.qa/SYN"
        wire._redirect_guard([])().redirect_request(
            Request(url), None, 302, "SYN", HTTPMessage(), target
        )
        return wire.Response(target, b"SYN body", (target,), status=206)

    _, result = run(row, tmp_path, injected)
    assert result.failure is None
    assert any(p.read_bytes() == b"SYN body" for p in tmp_path.rglob("*.bin"))


@pytest.mark.parametrize(
    "source,variant",
    [
        ("ref_min_wage", "valid"),
        ("ref_min_wage", "missing"),
        ("ref_min_wage", "extra"),
        ("ref_min_wage", "wrong_source"),
        ("ref_min_wage", "no_parent"),
        ("places_fsq", "valid"),
        ("places_fsq", "no_parent"),
    ],
)
def test_completeness(source, variant):
    p = parent(source)
    if source == "ref_min_wage":
        sibling = lookup(source)
        expected = frozenset({sibling.key})
        components = assembly_sources.SOURCE_COMPONENTS
    else:
        expected = assembly_sources.SOURCE_COMPONENTS[source]
        sibling = replace(p, key=next(iter(expected)))
        components = {source: expected}
    entries = [p, sibling]
    if variant == "missing":
        entries.remove(sibling)
    elif variant == "extra":
        entries.append(replace(sibling, key=sibling.key + "x"))
    elif variant == "wrong_source":
        entries[1] = replace(sibling, source_id="ref_gov_hours")
    elif variant == "no_parent":
        entries.remove(p)
    report = completeness.check(
        entries=entries,
        pack=completeness.Pack({source: ()}, frozenset()),
        inventory={source: ()},
        catalogue=frozenset(),
        receipts={},
        outputs={},
        absences={},
        cached_source_ids=(),
        component_keys=components,
    )
    failures = [
        r
        for r in report
        if r["id"] == source and r["reason"].startswith("source_completeness:")
    ]
    if variant == "valid" or (source == "places_fsq" and variant == "no_parent"):
        assert failures == [], failures
    else:
        assert any(
            r["reason"] == "source_completeness: component keys" for r in failures
        ), failures


def test_page_frame_scope_control(tmp_path):
    key = "landmark_nabk_mast_climber_rental_qatar/page-bbecec4d5c89a45c793952b5e91ca157ef12245aba1548dd0e7a4abe04cb782c"
    row = parent(key)
    declaration = load_declaration(key)
    assert declaration["kind"] == "citation_snapshot"
    assert declaration["reviewed_urls"] == [row.url, row.terms_url]
    requests = []

    def injected(url):
        requests.append(url)
        if url == row.url:
            wire._redirect_guard([])().redirect_request(
                Request(url), None, 302, "SYN", HTTPMessage(), row.terms_url
            )
            return wire.Response(row.terms_url, HTML, (row.terms_url,), status=200)
        return wire.Response(url, TERMS, (), status=200)

    snapshot = fetch(
        row, declaration, injected, tmp_path, lambda: STAMP, lambda _: None
    )
    assert requests == [row.url, row.terms_url]
    assert snapshot.sidecar["fetch_url"] == row.url
    assert snapshot.sidecar["source_id"] == row.source_id
    assert len(list(tmp_path.rglob("*.meta.json"))) == 3


def enable_hosts(monkeypatch):
    # Isolate the frame from the independent allow-list addition on the base.
    from eii_custodian.publicdata.fetch import allowlist

    monkeypatch.setattr(
        allowlist,
        "ALLOWED_HOSTS",
        allowlist.ALLOWED_HOSTS
        | {
            "www.ilo.org",
            "ropenspain.github.io",
            "thepeninsulaqatar.com",
            "www.thepeninsulaqatar.com",
            "s.thepeninsula.qa",
            "qatar-tribune.com",
            "www.qatar-tribune.com",
            "qna.org.qa",
            "www.tomtom.com",
        },
    )


def test_series_parent_map():
    from eii_custodian.publicdata import assembly_adapters

    resolve = getattr(assembly_adapters, "series_sources", None)
    assert callable(resolve), "series parent pin is absent"
    p = parent("ref_min_wage")
    sibling = lookup(p.key)
    assert resolve((p, sibling))[p.key] == p
    other = parent("gis_locator")
    changed = replace(other, key="SYN sibling")
    assert resolve((other, changed))[other.source_id] == changed


def test_fetch_scope(tmp_path, monkeypatch):
    from custodian.tests.method_pin_config_fixture import stage_tracked_configuration

    from commands import build_public
    from eii_custodian.publicdata.assembly_adapters import Production

    selected = tuple(
        parent(key) if key == "gis_locator" else lookup(key)
        for key in (*PARENTS, "gis_locator")
    )
    stage_tracked_configuration(tmp_path)
    monkeypatch.setattr(build_public, "load_registry", lambda: selected)
    monkeypatch.setattr(build_public, "CACHE_RELATIVE", "SYN-cache")
    monkeypatch.setattr(build_public, "utc_now", lambda: STAMP)

    def fetch_phase(build):
        build.fetch_archive()
        return ()

    monkeypatch.setattr(Production, "run", fetch_phase)

    def forbidden(*args, **kwargs):
        pytest.fail("live transport selected")

    monkeypatch.setattr(build_public, "open_https", forbidden)
    requests = []

    def injected(url):
        requests.append(url)
        row = next((r for r in selected if r.url == url), None)
        body = (
            b'{"SYN":"locator"}'
            if row and row.key == "gis_locator"
            else PDF
            if row and row.extension == "pdf"
            else HTML
            if row
            else TERMS
        )
        return wire.Response(url, body, (), status=200)

    expected = [
        url
        for row in selected
        for url in (
            [row.url]
            + ([row.terms_url] if row.terms_url and row.key != "gis_locator" else [])
        )
    ]
    for _ in range(2):
        requests.clear()
        assert (
            build_public.run(
                tmp_path,
                {},
                [],
                transport=injected,
                sleep=lambda _: None,
            )
            == 0
        )
        assert requests == expected


def test_non_citation_page_scope_control(tmp_path):
    from custodian.tests.test_s2_t29_live_shapes import embedded, entry

    declaration, body, _ = embedded()
    row = replace(entry(declaration), terms_url=declaration["url"] + "/SYN-terms")
    declaration["reviewed_urls"].append(row.terms_url)
    requests = []

    def injected(url):
        requests.append(url)
        if url == row.url:
            wire._redirect_guard([])().redirect_request(
                Request(url), None, 302, "SYN", HTTPMessage(), row.terms_url
            )
            return wire.Response(row.terms_url, body, (row.terms_url,), status=200)
        return wire.Response(url, TERMS, (), status=200)

    snapshot = fetch(
        row, declaration, injected, tmp_path, lambda: STAMP, lambda _: None
    )
    assert requests == [row.url, row.terms_url]
    assert json.loads(snapshot.body)["rows"]


@pytest.mark.parametrize(
    "field,value",
    [("url", "https://www.ilo.org/SYN-wrong"), ("source_id", "ref_gov_hours")],
)
def test_sibling_predicate_refuses_changed_entry(field, value):
    check = getattr(registry, "is_citation_sibling", None)
    assert callable(check), "shared sibling predicate is absent"
    row = registry.citation_sibling("ref_wps_report", rows())
    assert check(row)
    with pytest.raises(registry.RegistryError, match=r"^sibling_mismatch$"):
        check(replace(row, **{field: value}))


def test_lookup_unknown_parent():
    p = replace(parent("ref_min_wage"), key="SYN-unknown", source_id="SYN-unknown")
    sibling = replace(
        synthetic_sibling("ref_min_wage"),
        key="SYN-unknown/page-e55d859e6a853b4ec03e59cb29c1488c405a1e9135cf291071913c5ac2dbf07b",
        source_id="SYN-unknown",
    )
    function = getattr(registry, "citation_sibling", None)
    assert callable(function), "parent-to-sibling lookup is absent"
    with pytest.raises(registry.RegistryError, match=r"^sibling_count$"):
        function(p.key, (p, sibling))


def test_lookup_parent_missing():
    sibling = lookup("ref_min_wage")
    function = getattr(registry, "citation_sibling", None)
    assert callable(function), "parent-to-sibling lookup is absent"
    with pytest.raises(registry.RegistryError, match=r"^sibling_mismatch$"):
        function("ref_min_wage", (sibling,))


def test_lookup_url_mutations():
    from hypothesis import given
    from hypothesis import strategies as st

    function = getattr(registry, "citation_sibling", None)
    assert callable(function), "parent-to-sibling lookup is absent"
    p = parent("ref_min_wage")
    sibling = lookup(p.key)

    @given(st.text(alphabet="SYNabc", min_size=1, max_size=40))
    def check(suffix):
        with pytest.raises(registry.RegistryError, match=r"^sibling_mismatch$"):
            function(p.key, (p, replace(sibling, url=sibling.url + suffix)))

    check()


@pytest.mark.parametrize("path", ["predicate", "acquisition"])
def test_sibling_extension_mismatch(path, tmp_path):
    row = registry.citation_sibling("ref_wps_report", rows())
    changed = replace(row, extension="bin")
    with pytest.raises(registry.RegistryError, match=r"^sibling_mismatch$"):
        if path == "predicate":
            registry.is_citation_sibling(changed)
        else:
            fetch_entry(
                changed,
                lambda url: wire.Response(url, PDF, (), status=200),
                tmp_path,
                lambda: STAMP,
                lambda _: None,
            )
    assert not any(p.is_file() for p in tmp_path.rglob("*"))


def test_reviewed_sibling_pdf_control(tmp_path):
    row = registry.citation_sibling("ref_wps_report", rows())
    assert registry.is_citation_sibling(row)
    requests, result = run(row, tmp_path)
    assert result.failure is None
    assert requests == [row.url]
    assert any(p.read_bytes() == PDF for p in tmp_path.rglob("*.pdf"))


TRANSIT_BARE = (
    "https://qatar-tribune.com/article/156642/front/"
    "metro-tram-service-hours-extended-from-january-1"
)
TRANSIT_WWW = (
    "https://www.qatar-tribune.com/article/156642/front/"
    "metro-tram-service-hours-extended-from-january-1"
)
TRANSIT_KEY = (
    "ref_transit_hours/page-"
    "9bb139edbacc251b3a08d8220c51f9fa4c43579479a19e52acdb7ba37be5c4cf"
)
RETIRED_TRANSIT_KEY = (
    "ref_transit_hours/page-"
    "9c0656c784344b752f4509db8af1c18e2753f7291b104bfcacabd13f3279141d"
)
UNLISTED_TRANSIT = (
    "https://www.example-unlisted.invalid/article/156642/front/"
    "metro-tram-service-hours-extended-from-january-1"
)
TRANSIT_BODY = b"SYN invented transit hours page"


def _transit_file(url):
    return replace(
        parent("ref_transit_hours"),
        key="syn-transit-redirect",
        source_id="syn_transit_redirect",
        kind="https_file",
        extension="html",
        url=url,
        landing_url=url,
        fetch_host=wire.host_of(url),
        release_tables=(),
        columns=(),
    )


def test_transit_www_sibling_fetch_passes_the_host_check(tmp_path):
    """T1: the sibling is fetched from the www address and the host check passes."""
    sibling = lookup("ref_transit_hours")
    assert sibling.key == TRANSIT_KEY
    assert sibling.url == TRANSIT_WWW
    decision = approve(sibling.url)
    assert decision.ok
    assert decision.host == "www.qatar-tribune.com"
    requests, result = run(sibling, tmp_path)
    assert result.failure is None, result.failure
    assert requests == [TRANSIT_WWW]


def test_bare_redirect_to_an_unlisted_host_stays_blocked(tmp_path):
    """T2: a 301 from the bare host to an unlisted host is still blocked_host."""
    with pytest.raises(wire.TransportFault) as refused:
        wire._redirect_guard([])().redirect_request(
            Request(TRANSIT_BARE),
            None,
            301,
            "SYN",
            HTTPMessage(),
            UNLISTED_TRANSIT,
        )
    assert refused.value.kind == "blocked_host"
    assert refused.value.url == UNLISTED_TRANSIT

    def answer(url):
        assert url == TRANSIT_BARE
        return wire.Response(
            UNLISTED_TRANSIT, TRANSIT_BODY, (UNLISTED_TRANSIT,), status=301
        )

    failure = fetch_entry(
        _transit_file(TRANSIT_BARE), answer, tmp_path, lambda: STAMP, lambda _: None
    )
    assert failure is not None
    assert failure.check == "blocked_host"
    assert failure.url == UNLISTED_TRANSIT
    assert not list(tmp_path.rglob("*.meta.json"))


def test_retired_transit_sibling_key_is_absent():
    """T3: the bare-host sibling key is gone from the registry and the key table."""
    assert RETIRED_TRANSIT_KEY not in {row.key for row in rows()}
    assert RETIRED_TRANSIT_KEY not in SIBLING_KEYS.values()
    assert SIBLING_KEYS["ref_transit_hours"] == TRANSIT_KEY
    # OI-484: the assembly's component set is the resolved www sibling only.
    assert TRANSIT_KEY == (
        "ref_transit_hours/page-" + hashlib.sha256(TRANSIT_WWW.encode()).hexdigest()
    )
    assert assembly_sources.SOURCE_COMPONENTS["ref_transit_hours"] == frozenset(
        {TRANSIT_KEY}
    )
    assert RETIRED_TRANSIT_KEY not in set().union(
        *assembly_sources.SOURCE_COMPONENTS.values()
    )


def test_bare_to_www_redirect_is_followed_and_receipt_records_www(tmp_path):
    """T4: the bare-to-www 301 is followed; the receipt host is www.qatar-tribune.com."""
    redirected = wire._redirect_guard([])().redirect_request(
        Request(TRANSIT_BARE),
        None,
        301,
        "SYN",
        HTTPMessage(),
        TRANSIT_WWW,
    )
    assert redirected is not None
    assert wire.host_of(redirected.full_url) == "www.qatar-tribune.com"

    def answer(url):
        assert url == TRANSIT_BARE
        return wire.Response(TRANSIT_WWW, TRANSIT_BODY, (TRANSIT_WWW,), status=200)

    failure = fetch_entry(
        _transit_file(TRANSIT_BARE), answer, tmp_path, lambda: STAMP, lambda _: None
    )
    assert failure is None, failure
    metas = [json.loads(path.read_text()) for path in tmp_path.rglob("*.meta.json")]
    digest = hashlib.sha256(TRANSIT_BODY).hexdigest()
    assert metas
    assert {item["fetch_host"] for item in metas} == {"www.qatar-tribune.com"}
    assert {item["fetch_url"] for item in metas} == {TRANSIT_WWW}
    assert {item["sha256"] for item in metas} == {digest}


# S2-T27PGFIX.b1: final URLs from the lead's header-only exhibit E1.
MOVED_CITATIONS = (
    (
        "ref_summer_work",
        "https://thepeninsulaqatar.com/article/31/05/2026/"
        "regulated-outdoor-summer-working-hours-come-into-force-on-june-1-in-qatar",
        "ref_summer_work/page-"
        "d79079cd835ec15f2d6c7cfa20c7f923d521cafea90dd8fcab59c0acb78a30c9",
    ),
    (
        "ref_ramadan_public_hours",
        "https://qna.org.qa/en/news/news-details?"
        "id=qatar-sets-reduced-working-hours-for-public-sector-during-ramadan"
        "&date=16/02/2026",
        "ref_ramadan_public_hours/page-"
        "313b25cf30cf191363cebf7e8f3e2c4a15141f68b99c792f374b019fa0989dfe",
    ),
)


@pytest.mark.parametrize("key,url,retired", MOVED_CITATIONS)
def test_moved_citation_url_and_key(key, url, retired):
    sibling = registry.citation_sibling(key, rows())
    assert sibling.url == url
    assert sibling.key == key + "/page-" + hashlib.sha256(url.encode()).hexdigest()


@pytest.mark.parametrize("key,url,retired", MOVED_CITATIONS)
def test_moved_citation_fetch_passes_the_host_check(key, url, retired, tmp_path):
    sibling = lookup(key)
    assert sibling.url == url
    decision = approve(sibling.url)
    assert decision.ok
    assert decision.host == sibling.fetch_host == wire.host_of(url)
    requests, result = run(sibling, tmp_path)
    assert result.failure is None, result.failure
    assert requests == [url] + ([sibling.terms_url] if sibling.terms_url else [])


@pytest.mark.parametrize("key,url,retired", MOVED_CITATIONS)
def test_retired_moved_citation_key_is_absent(key, url, retired):
    assert retired not in {row.key for row in rows()}
    assert retired not in SIBLING_KEYS.values()
    assert retired not in set().union(*assembly_sources.SOURCE_COMPONENTS.values())
    expected = key + "/page-" + hashlib.sha256(url.encode()).hexdigest()
    assert SIBLING_KEYS[key] == expected
    assert assembly_sources.SOURCE_COMPONENTS[key] == frozenset({expected})


@pytest.mark.parametrize("mode", ["draft", "produce"])
@pytest.mark.parametrize(
    "variant,expected",
    [
        ("missing_sibling", "producer_chain_incomplete"),
        ("duplicate_sibling", "producer_chain_incomplete"),
        ("registry_url", "producer_chain_incomplete"),
        ("registry_key", "producer_chain_incomplete"),
        ("registry_source", "producer_chain_incomplete"),
        ("receipt_url", "producer_receipt_url_invalid"),
        ("receipt_key", "producer_receipt_key_invalid"),
        ("receipt_source", "producer_chain_incomplete"),
        ("non_public", "producer_non_public"),
        ("dataset_kind", "producer_non_public"),
        ("wrong_body_hash", "producer_hash_mismatch"),
        ("parent_receipt", "producer_receipt_key_invalid"),
    ],
)
def test_release_citation_binding_refuses_single_input_drift(
    tmp_path, monkeypatch, mode, variant, expected
):
    from custodian.tests.test_assembly_minwage import citation_release_inputs
    from public_assembly_fixture import dump

    from eii_custodian.release import producer, spec_draft

    spec, listing, snapshot, p, sibling = citation_release_inputs(tmp_path)
    entries = list(registry.load_registry())
    receipt = dict(snapshot.sidecar)
    if variant == "missing_sibling":
        entries.remove(sibling)
    elif variant == "duplicate_sibling":
        entries.append(sibling)
    elif variant.startswith("registry_"):
        field = variant.removeprefix("registry_")
        if field == "source":
            field = "source_id"
        entries[entries.index(sibling)] = replace(sibling, **{field: "INVENTED-wrong"})
    elif variant == "receipt_url":
        receipt["fetch_url"] = p.url + "/INVENTED-wrong"
    elif variant == "receipt_key":
        receipt["key"] = sibling.key + "/INVENTED-wrong"
    elif variant == "receipt_source":
        receipt["source_id"] = "INVENTED-wrong"
    elif variant == "non_public":
        receipt["kind"] = "synthetic"
    elif variant == "dataset_kind":
        receipt["kind"] = "portal_dataset"
    elif variant == "wrong_body_hash":
        snapshot.path.write_bytes(b"INVENTED-changed-body")
    elif variant == "parent_receipt":
        receipt.update(key=p.key, kind="citation_only", sha256="CITATION_ONLY")
    monkeypatch.setattr(producer, "load_registry", lambda: tuple(entries))
    spec["sources"][p.key]["receipt"]["sha256"] = dump(snapshot.receipt_path, receipt)
    dump(tmp_path / producer.SPEC, spec)
    with pytest.raises(ValueError, match=r"\A" + expected + r"\Z"):
        if mode == "draft":
            spec_draft.draft(tmp_path, listing)
        else:
            producer.produce(tmp_path)


@pytest.mark.parametrize("mode", ["draft", "produce"])
def test_release_citation_receipt_digest_is_bound_to_body(tmp_path, mode):
    from custodian.tests.test_assembly_minwage import citation_release_inputs
    from public_assembly_fixture import dump

    from eii_custodian.release import producer, spec_draft

    spec, listing, snapshot, p, _ = citation_release_inputs(tmp_path)
    receipt = dict(
        snapshot.sidecar, sha256=hashlib.sha256(b"INVENTED-other-body").hexdigest()
    )
    spec["sources"][p.key]["receipt"]["sha256"] = dump(snapshot.receipt_path, receipt)
    dump(tmp_path / producer.SPEC, spec)
    expected = (
        "producer_hash_mismatch"
        if mode == "draft"
        else "producer_receipt_body_hash_mismatch"
    )
    with pytest.raises(ValueError, match=r"\A" + expected + r"\Z"):
        if mode == "draft":
            spec_draft.draft(tmp_path, listing)
        else:
            producer.produce(tmp_path)
