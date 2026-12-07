"""Offline client-agent checks for stream requests and their admitted redirects."""

from http.client import HTTPMessage
from io import BytesIO
from unittest.mock import MagicMock

from eii_custodian.publicdata.fetch.transport import (
    StreamResponse,
    open_checked_stream,
    open_https,
    open_https_stream,
)

URL = "https://www.data.gov.qa/invented-stream"
TARGET = "https://www.data.gov.qa/invented-stream-target"
BODY = b"invented stream body"


def _install(monkeypatch, *, redirect=False):
    """Capture requests through the real redirect guard without a socket."""
    requests = []

    def build(guard):
        opener = MagicMock()
        response = opener.open.return_value.__enter__.return_value
        response.geturl.return_value = TARGET if redirect else URL
        response.headers = {}
        response.read.side_effect = [BODY, b""]

        def opened(request, *, timeout):
            requests.append(request)
            if redirect:
                headers = HTTPMessage()
                headers["Location"] = TARGET
                redirected = guard().redirect_request(
                    request, BytesIO(), 302, "Found", headers, TARGET
                )
                assert redirected is not None
                requests.append(redirected)
            return opener.open.return_value

        opener.open.side_effect = opened
        return opener

    monkeypatch.setattr("urllib.request.build_opener", build)
    return requests


def _response_stream(response, hops):
    return StreamResponse(response.geturl(), hops, None, iter([response.read(64)]))


def test_n1_checked_stream_initial_client_agent(monkeypatch):
    """Behaviour: the first source-policy request uses the project agent."""
    requests = _install(monkeypatch)
    with open_checked_stream(
        URL, check_redirect=lambda *args: None, response_stream=_response_stream
    ) as stream:
        assert b"".join(stream.chunks) == BODY
    assert len(requests) == 1
    assert requests[0].get_header("User-agent") == "EII-Public-Citation-Client/1.0"


def test_n2_checked_stream_redirect_client_agent(monkeypatch):
    """Behaviour: an admitted source-policy redirect retains the agent."""
    requests = _install(monkeypatch, redirect=True)
    check = MagicMock()
    with open_checked_stream(
        URL, check_redirect=check, response_stream=_response_stream
    ) as stream:
        assert b"".join(stream.chunks) == BODY
        assert stream.hops == (TARGET,)
    check.assert_called_once_with(TARGET, TARGET, ())
    assert [request.full_url for request in requests] == [URL, TARGET]
    assert requests[1].get_header("User-agent") == "EII-Public-Citation-Client/1.0"


def test_n3_https_stream_initial_client_agent(monkeypatch):
    """Behaviour: the first shared-policy request uses the project agent."""
    requests = _install(monkeypatch)
    with open_https_stream(URL, reviewed_urls=(URL,)) as stream:
        assert b"".join(stream.chunks) == BODY
    assert len(requests) == 1
    assert requests[0].get_header("User-agent") == "EII-Public-Citation-Client/1.0"


def test_n3r_https_stream_redirect_client_agent(monkeypatch):
    """Behaviour: a shared-policy redirect retains the project agent."""
    requests = _install(monkeypatch, redirect=True)
    with open_https_stream(URL, reviewed_urls=(URL, TARGET)) as stream:
        assert b"".join(stream.chunks) == BODY
        assert stream.hops == (TARGET,)
    assert [request.full_url for request in requests] == [URL, TARGET]
    assert requests[1].get_header("User-agent") == "EII-Public-Citation-Client/1.0"


def test_n4_metadata_client_agent_unchanged(monkeypatch):
    """Coverage-only: metadata already sends the same project agent."""
    requests = _install(monkeypatch)
    assert open_https(URL).body == BODY
    assert len(requests) == 1
    assert requests[0].get_header("User-agent") == "EII-Public-Citation-Client/1.0"
