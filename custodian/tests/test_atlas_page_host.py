"""The reviewed Atlas publisher page admits exactly its named host."""

from http.client import HTTPMessage
from io import BytesIO
from unittest.mock import Mock
from urllib.request import Request

import pytest
from custodian.tests.fixtures.atlas.invented import configuration

from eii_custodian.publicdata.atlas.config import Config, load_config, safe_url
from eii_custodian.publicdata.fetch.allowlist import approve, reviewed_url
from eii_custodian.publicdata.fetch.transport import TransportFault, open_https

PAGE = "https://atlas.hks.harvard.edu/data-downloads/"
BODY = b"SYN invented Atlas metadata"


@pytest.fixture
def requests(monkeypatch: pytest.MonkeyPatch) -> list[Request]:
    calls: list[Request] = []

    def open_stub(request: Request, **kwargs: object) -> Mock:
        calls.append(request)
        response = Mock(read=BytesIO(BODY).read, geturl=Mock(return_value=PAGE))
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.headers = HTTPMessage()
        response.status = 200
        return response

    monkeypatch.setattr(
        "urllib.request.build_opener", lambda *handlers: Mock(open=open_stub)
    )
    no_socket = Mock(side_effect=AssertionError("SYN network forbidden"))
    monkeypatch.setattr("socket.socket.connect", no_socket)
    monkeypatch.setattr("socket.socket.connect_ex", no_socket)
    return calls


def test_atlas_page_host_admitted() -> None:
    assert approve(PAGE).ok, approve(PAGE).reason
    assert reviewed_url(PAGE)
    assert safe_url(PAGE)


def test_tracked_page_is_the_admitted_page() -> None:
    config = load_config()
    assert config.page == PAGE
    assert PAGE in config.reviewed_urls


def test_confirmed_configuration_with_real_page_loads() -> None:
    row = configuration()
    old_page = row["page"]
    row["page"] = PAGE
    row["reviewed_urls"] = [
        PAGE if url == old_page else url for url in (row["reviewed_urls"])
    ]
    assert Config.from_mapping(row).page == PAGE


def test_open_https_reviewed_atlas_page(requests: list[Request]) -> None:
    assert open_https(PAGE, reviewed_urls=(PAGE,)).body == BODY
    assert len(requests) == 1
    assert requests[0].full_url == PAGE


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        (
            "https://atlas.hks.harvard.edu.invented.example/data-downloads",
            "host_refused",
        ),
        (
            "https://atlas.hks.harvard.edu.invented.example/data-downloads/",
            "host_refused",
        ),
        ("https://invented.atlas.hks.harvard.edu/data-downloads", "host_refused"),
        ("https://invented.atlas.hks.harvard.edu/data-downloads/", "host_refused"),
        ("https://hks.harvard.edu/data-downloads", "host_refused"),
        ("https://hks.harvard.edu/data-downloads/", "host_refused"),
        ("https://www.harvard.edu/data-downloads", "host_refused"),
        ("https://www.harvard.edu/data-downloads/", "host_refused"),
        ("https://atlas-hks.harvard.edu/data-downloads", "host_refused"),
        ("https://atlas-hks.harvard.edu/data-downloads/", "host_refused"),
        ("https://atlas.hks.harvard.edu./data-downloads", "host_refused"),
        ("https://atlas.hks.harvard.edu./data-downloads/", "host_refused"),
        ("http://atlas.hks.harvard.edu/data-downloads", "scheme_refused"),
        ("http://atlas.hks.harvard.edu/data-downloads/", "scheme_refused"),
        (PAGE.replace("https://", "https://invented" + "@"), "url_secret_refused"),
        ("https://atlas.hks.harvard.edu:444/data-downloads", ""),
        (PAGE + "?invented=1", ""),
        (PAGE + "#invented", "url_secret_refused"),
    ],
)
def test_atlas_near_miss_hosts_refused(url: str, reason: str) -> None:
    assert not reviewed_url(url)
    assert not safe_url(url)
    if reason:
        assert approve(url).reason == reason


def test_open_https_refuses_atlas_near_miss_host(requests: list[Request]) -> None:
    url = "https://atlas.hks.harvard.edu.invented.example/data-downloads"
    with pytest.raises(TransportFault, match=r"^blocked_host "):
        open_https(url, reviewed_urls=(url,))
    assert requests == []


def _fetch_publisher_page(cache, page, metadata_transport, stream_transport):
    """Reviewed publisher addresses with the existing invented data files only."""
    from dataclasses import replace
    from hashlib import sha256

    from custodian.tests.fixtures.atlas.invented import entry

    from eii_custodian.publicdata.atlas.fetch import fetch_atlas

    row = configuration()
    row["page"] = page
    row["page_sha256"] = sha256(BODY).hexdigest()
    row["reviewed_urls"] = [*load_config().reviewed_urls, *row["reviewed_urls"]]
    return fetch_atlas(
        replace(entry(), landing_url=page),
        Config.from_mapping(row),
        metadata_transport,
        stream_transport,
        cache,
        lambda: "2026-11-16T00:00:00Z",
        lambda _: None,
    )


def test_n1_historical_page_http_hop_refused_before_data(tmp_path):
    from eii_custodian.publicdata.atlas.config import AtlasError
    from eii_custodian.publicdata.fetch.transport import Response

    old_page = PAGE.removesuffix("/")
    http_page = PAGE.replace("https://", "http://")
    # A 301 hop through HTTP must fail even if the final address is reviewed.
    transport = Mock(return_value=Response(PAGE, BODY, (http_page, PAGE), status=200))
    data = Mock(side_effect=AssertionError("SYN data request forbidden"))
    cache = tmp_path / "cache"
    with pytest.raises(AtlasError, match=r"^blocked_host$"):
        _fetch_publisher_page(cache, old_page, transport, data)
    transport.assert_called_once_with(old_page)
    data.assert_not_called()
    assert not cache.exists()


def test_n2_current_page_passes_to_invented_data(tmp_path):
    from custodian.tests.fixtures.atlas.invented import stream

    from eii_custodian.publicdata.fetch.transport import Response

    transport = Mock(return_value=Response(PAGE, BODY, (), status=200))
    data = Mock(side_effect=stream)
    result = _fetch_publisher_page(tmp_path / "cache", PAGE, transport, data)
    transport.assert_called_once_with(PAGE)
    assert [call.args[0] for call in data.call_args_list] == [
        item["url"] for item in configuration()["downloads"]
    ]
    assert result.digest


@pytest.mark.parametrize(
    "target",
    [
        PAGE.replace("https://", "http://"),
        PAGE + "invented-other-path",
        "https://www.data.gov.qa/invented-other-page",
    ],
)
def test_n3_current_page_unreviewed_redirect_refused(tmp_path, target):
    from eii_custodian.publicdata.atlas.config import AtlasError
    from eii_custodian.publicdata.fetch.transport import Response

    transport = Mock(return_value=Response(target, BODY, (target,), status=301))
    data = Mock(side_effect=AssertionError("SYN data request forbidden"))
    cache = tmp_path / "cache"
    with pytest.raises(AtlasError, match=r"^blocked_host$"):
        _fetch_publisher_page(cache, PAGE, transport, data)
    transport.assert_called_once_with(PAGE)
    data.assert_not_called()
    assert not cache.exists()


def test_n4_current_page_matches_registry_entry():
    from eii_custodian.publicdata.atlas.fetch import _entry_check
    from eii_custodian.publicdata.fetch.registry import load_registry

    config = load_config()
    row = next(row for row in load_registry() if row.key == "atlas_complexity")
    assert config.page == PAGE
    assert PAGE in config.reviewed_urls
    _entry_check(row, config)
    assert row.landing_url == row.terms_url == PAGE
