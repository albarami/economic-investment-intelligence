"""The command's reviewed hand-over admits only the configured GRAVITY selector."""

from collections.abc import Callable
from functools import partial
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
from eii_custodian.publicdata.fetch.build import BuildOutcome
from eii_custodian.publicdata.fetch.transport import Response, TransportFault
from eii_custodian.publicdata.gravity.config import GRAVITY_PAGE_URL, load_config

BODY = b"SYN invented GRAVITY metadata"


def recording_opener(
    calls: list[Request], url: str, redirect: bool, guard: Any, *handlers: Any
) -> Mock:
    def open_stub(request: Request, **kwargs: Any) -> BytesIO:
        calls.append(request)
        if redirect:
            guard().redirect_request(
                request,
                BytesIO(),
                302,
                "SYN redirect",
                HTTPMessage(),
                GRAVITY_PAGE_URL + "&extra=SYN",
            )
        response = Mock(read=BytesIO(BODY).read, geturl=Mock(return_value=url))
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        response.headers = HTTPMessage()
        response.status = 200
        return response

    return Mock(open=open_stub)


@pytest.fixture
def command_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Callable[..., list[Request]]:
    stage_tracked_configuration(tmp_path)
    assert load_config().page == GRAVITY_PAGE_URL
    assert GRAVITY_PAGE_URL in load_config().reviewed_urls
    monkeypatch.setattr(build_public, "load_registry", lambda: ())

    def run(
        url: str,
        reviewed: tuple[str, ...],
        *,
        redirect: bool = False,
        final: str | None = None,
    ) -> list[Request]:
        calls: list[Request] = []

        def build_stub(
            entries: Any, transport: Any, *args: Any, **kwargs: Any
        ) -> BuildOutcome:
            try:
                result: Response = transport(url)
            except TransportFault as fault:
                assert fault.kind == "blocked_host"
                assert len(calls) == (1 if redirect or final is not None else 0)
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
        monkeypatch.setattr(
            "urllib.request.build_opener",
            partial(recording_opener, calls, final or url, redirect),
        )
        assert (
            build_public.run(tmp_path, {"EARTHDATA_API_KEY": "SYN-archive-token"}, [])
            == 0
        )
        return calls

    return run


def test_command_reviewed_gravity_page(
    command_request: Callable[..., list[Request]],
) -> None:
    assert len(command_request(GRAVITY_PAGE_URL, (GRAVITY_PAGE_URL,))) == 1


def near_misses() -> tuple[str, ...]:
    parts = urlsplit(GRAVITY_PAGE_URL)
    return (
        GRAVITY_PAGE_URL + "&extra=SYN",
        GRAVITY_PAGE_URL.replace(parts.query, "id=SYN"),
        GRAVITY_PAGE_URL + "#SYN",
        urlunsplit(parts._replace(netloc="SYN@" + parts.netloc)),
        urlunsplit(parts._replace(netloc=parts.netloc + ":444")),
        GRAVITY_PAGE_URL + " ",
        GRAVITY_PAGE_URL + "\n",
        urlunsplit(parts._replace(path="/SYN", query="id=SYN")),
    )


@pytest.mark.parametrize("url", near_misses())
def test_command_refuses_gravity_near_miss(
    url: str, command_request: Callable[..., list[Request]]
) -> None:
    with pytest.raises(TransportFault, match=r"^blocked_host"):
        command_request(url, (url,))


def test_command_refuses_gravity_without_membership(
    command_request: Callable[..., list[Request]],
) -> None:
    with pytest.raises(TransportFault, match=r"^blocked_host"):
        command_request(GRAVITY_PAGE_URL, ())


def test_command_refuses_gravity_redirect(
    command_request: Callable[..., list[Request]],
) -> None:
    with pytest.raises(TransportFault, match=r"^blocked_host"):
        command_request(GRAVITY_PAGE_URL, (GRAVITY_PAGE_URL,), redirect=True)


def test_command_refuses_gravity_changed_final_url(
    command_request: Callable[..., list[Request]],
) -> None:
    final = GRAVITY_PAGE_URL + "&extra=SYN"
    with pytest.raises(TransportFault, match=r"^blocked_host"):
        command_request(GRAVITY_PAGE_URL, (GRAVITY_PAGE_URL, final), final=final)


def test_open_https_refuses_gravity_outside_reviewed_group(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from eii_custodian.publicdata.fetch.transport import open_https

    calls: list[Request] = []
    monkeypatch.setattr(
        "urllib.request.build_opener",
        partial(recording_opener, calls, GRAVITY_PAGE_URL, False),
    )
    monkeypatch.setattr("socket.socket.connect", Mock(side_effect=AssertionError))
    with pytest.raises(TransportFault, match=r"^blocked_host"):
        open_https(GRAVITY_PAGE_URL, reviewed_urls=("https://www.cepii.fr/SYN-other",))
    assert calls == []
