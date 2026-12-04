"""The command's reviewed hand-over admits only the configured BACI selector."""

from collections.abc import Callable
from http.client import HTTPMessage
from io import BytesIO
from pathlib import Path
from typing import Any
from unittest.mock import Mock
from urllib.parse import urlsplit, urlunsplit
from urllib.request import Request

import pytest
from custodian_tests_support import stage_tracked_configuration

from commands import build_public
from eii_custodian.publicdata.baci.config import BACI_PAGE_URL, load_config
from eii_custodian.publicdata.fetch.build import BuildOutcome
from eii_custodian.publicdata.fetch.transport import Response, TransportFault

BODY = b"SYN invented BACI metadata"


@pytest.fixture
def command_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[..., list[Request]]:
    stage_tracked_configuration(tmp_path)
    assert load_config().page == BACI_PAGE_URL
    monkeypatch.setattr(build_public, "load_registry", lambda: ())

    def run(
        url: str, reviewed: tuple[str, ...], *, redirect: bool = False
    ) -> list[Request]:
        calls: list[Request] = []

        def make_opener(guard: Any, *handlers: Any) -> Mock:
            def open_stub(request: Request, **kwargs: Any) -> BytesIO:
                calls.append(request)
                if redirect:
                    guard().redirect_request(
                        request,
                        BytesIO(),
                        302,
                        "SYN redirect",
                        HTTPMessage(),
                        BACI_PAGE_URL + "&extra=SYN",
                    )
                response = Mock(read=BytesIO(BODY).read, geturl=Mock(return_value=url))
                response.__enter__ = Mock(return_value=response)
                response.__exit__ = Mock(return_value=False)
                response.headers = HTTPMessage()
                response.status = 200
                return response

            return Mock(open=open_stub)

        def build_stub(
            entries: Any, transport: Any, *args: Any, **kwargs: Any
        ) -> BuildOutcome:
            try:
                result: Response = transport(url)
            except TransportFault as fault:
                assert fault.kind == "blocked_host"
                assert len(calls) == (1 if redirect else 0)
                raise
            assert result.body == BODY
            assert len(calls) == 1
            assert all(
                "SYN-archive-token" not in value for _, value in calls[0].header_items()
            )
            assert not calls[0].has_header("Authorization")
            return BuildOutcome((), None)

        monkeypatch.setattr(
            build_public, "load_policies", lambda: {"SYN": Mock(reviewed_urls=reviewed)}
        )
        monkeypatch.setattr(build_public, "run_build", build_stub)
        monkeypatch.setattr("urllib.request.build_opener", make_opener)
        assert (
            build_public.run(tmp_path, {"EARTHDATA_API_KEY": "SYN-archive-token"}, [])
            == 0
        )
        return calls

    return run


def test_command_reviewed_baci_page(
    command_request: Callable[..., list[Request]],
) -> None:
    assert len(command_request(BACI_PAGE_URL, (BACI_PAGE_URL,))) == 1


def near_misses() -> tuple[str, ...]:
    parts = urlsplit(BACI_PAGE_URL)
    return (
        BACI_PAGE_URL + "&extra=SYN",
        BACI_PAGE_URL.replace(parts.query, "id=SYN"),
        BACI_PAGE_URL + "#SYN",
        urlunsplit(parts._replace(netloc="SYN@" + parts.netloc)),
        urlunsplit(parts._replace(netloc=parts.netloc + ":444")),
        BACI_PAGE_URL + " ",
        BACI_PAGE_URL + "\n",
        urlunsplit(parts._replace(path="/SYN", query="id=SYN")),
    )


@pytest.mark.parametrize("url", near_misses())
def test_command_refuses_baci_near_miss(
    url: str, command_request: Callable[..., list[Request]]
) -> None:
    with pytest.raises(TransportFault, match=r"^blocked_host"):
        command_request(url, (url,))


def test_command_refuses_baci_without_membership(
    command_request: Callable[..., list[Request]],
) -> None:
    with pytest.raises(TransportFault, match=r"^blocked_host"):
        command_request(BACI_PAGE_URL, ())


def test_command_refuses_baci_redirect(
    command_request: Callable[..., list[Request]],
) -> None:
    with pytest.raises(TransportFault, match=r"^blocked_host"):
        command_request(BACI_PAGE_URL, (BACI_PAGE_URL,), redirect=True)
