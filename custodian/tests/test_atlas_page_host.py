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

PAGE = "https://atlas.hks.harvard.edu/data-downloads"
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
        ("https://invented.atlas.hks.harvard.edu/data-downloads", "host_refused"),
        ("https://hks.harvard.edu/data-downloads", "host_refused"),
        ("https://www.harvard.edu/data-downloads", "host_refused"),
        ("https://atlas-hks.harvard.edu/data-downloads", "host_refused"),
        ("https://atlas.hks.harvard.edu./data-downloads", "host_refused"),
        ("http://atlas.hks.harvard.edu/data-downloads", "scheme_refused"),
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
