"""The command's reviewed hand-over admits only the configured BACI selector."""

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
from eii_custodian.publicdata.baci.config import BACI_PAGE_URL, load_config
from eii_custodian.publicdata.fetch.build import BuildOutcome
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.fetch.transport import Response, TransportFault

BODY = b"SYN invented BACI metadata"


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
                BACI_PAGE_URL + "&extra=SYN",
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
    assert load_config().page == BACI_PAGE_URL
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


def test_command_refuses_changed_reviewed_final(
    command_request: Callable[..., list[Request]],
) -> None:
    final = BACI_PAGE_URL + "&extra=SYN"
    with pytest.raises(TransportFault, match=r"^blocked_host"):
        command_request(BACI_PAGE_URL, (BACI_PAGE_URL, final), final=final)


def test_command_real_baci_page(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    stage_tracked_configuration(tmp_path)
    config = load_config()
    calls: list[Request] = []
    monkeypatch.setattr(
        build_public,
        "load_registry",
        lambda: tuple(entry for entry in load_registry() if entry.key == "cepii_baci"),
    )
    monkeypatch.setattr(
        "urllib.request.build_opener",
        partial(recording_opener, calls, config.page, False),
    )
    no_socket = Mock(side_effect=AssertionError("SYN network forbidden"))
    monkeypatch.setattr("socket.socket.connect", no_socket)
    monkeypatch.setattr("socket.socket.connect_ex", no_socket)
    result = build_public.run(tmp_path, {"EARTHDATA_API_KEY": "SYN-archive-token"}, [])
    output = capsys.readouterr()
    assert len(calls) == 1, output
    assert calls[0].full_url == config.page
    assert not calls[0].has_header("Authorization")
    assert result == 1
    assert "metadata_changed_review_needed" in output.out + output.err
    assert "blocked_host" not in output.out + output.err
    no_socket.assert_not_called()
