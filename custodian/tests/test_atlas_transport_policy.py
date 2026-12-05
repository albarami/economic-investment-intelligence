"""Policy callbacks at the sole opener module; invented fake-opener answers."""

from __future__ import annotations

import urllib.error
import urllib.request
from http.client import HTTPException

import pytest
from custodian.tests.test_atlas_storage_hop import (
    QUERY,
    SIGNATURE,
    Answer,
    _config,
    _file,
    _install,
    _redirect,
    _storage,
)

from eii_custodian.publicdata.atlas.config import AtlasError
from eii_custodian.publicdata.fetch.transport import (
    StreamResponse,
    TransportFault,
    open_checked_stream,
)

BODY = b"invented plain file\n"


def _policy(response, hops):
    return StreamResponse(response.geturl(), hops, len(BODY), iter([response.read(64)]))


def test_redirect_and_response_policies_receive_the_actual_hop(monkeypatch):
    """Behaviour: redirect policy runs before sending; response policy sees the hop."""
    url = _config().downloads[0].url
    target = _storage("invented.csv", _config().first_read_storage_host, QUERY)
    trace = _install(
        monkeypatch,
        lambda value: _redirect(target) if value == url else _file(BODY, len(BODY)),
    )
    seen = []

    def checked(newurl, raw, hops):
        seen.append((newurl, raw, hops, tuple(trace.requests)))

    with open_checked_stream(
        url, check_redirect=checked, response_stream=_policy
    ) as stream:
        assert seen == [(target, target, (), (url,))]
        assert stream.final_url == target
        assert stream.hops == (target,)
        assert stream.declared_length == len(BODY)
        assert b"".join(stream.chunks) == BODY
    assert trace.requests == [url, target]


@pytest.mark.parametrize("stage", ("redirect", "response"))
def test_policy_refusal_is_enforced_before_body_reads(monkeypatch, stage):
    """Behaviour: each policy's specific refusal crosses the opener unchanged."""
    url = _config().downloads[0].url
    target = _storage("invented.csv", _config().first_read_storage_host, QUERY)
    trace = _install(
        monkeypatch,
        lambda value: (
            _redirect(target)
            if value == url and stage == "redirect"
            else _file(BODY, len(BODY))
        ),
    )

    def checked(*args):
        if stage == "redirect":
            raise TransportFault("blocked_host", "")

    def response_policy(*args):
        raise TransportFault("blocked_host", "")

    with pytest.raises(TransportFault, match=r"^blocked_host $") as caught:
        with open_checked_stream(
            url, check_redirect=checked, response_stream=response_policy
        ):
            pass
    assert caught.value.url == ""
    assert trace.requests == [url]
    assert trace.file_reads == []


@pytest.mark.parametrize(
    "failure,kind",
    (
        ("http", "http"),
        ("url", "unreachable"),
        ("os", "unreachable"),
        ("protocol", "unreachable"),
    ),
)
def test_network_errors_are_mapped_without_signed_addresses(monkeypatch, failure, kind):
    """Behaviour: one changed error input; exact refusal and no upstream detail."""
    url = _config().downloads[0].url
    errors = {
        "url": urllib.error.URLError(SIGNATURE),
        "os": OSError(SIGNATURE),
        "protocol": HTTPException(SIGNATURE),
    }

    def plan(value):
        if failure == "http":
            return Answer(503, SIGNATURE, (), b"")
        raise errors[failure]

    trace = _install(monkeypatch, plan)
    with pytest.raises(TransportFault, match="^" + kind + " $") as caught:
        with open_checked_stream(
            url, check_redirect=lambda *args: None, response_stream=_policy
        ):
            pass
    assert caught.value.url == ""
    assert caught.value.__suppress_context__
    assert SIGNATURE not in str(caught.value)
    assert trace.file_reads == []


def test_source_exception_is_preserved(monkeypatch):
    """Behaviour: source-specific byte refusal is not remapped."""
    url = _config().downloads[0].url
    _install(monkeypatch, lambda value: _file(BODY, len(BODY)))
    error = AtlasError("file_bytes")

    def refuse(response, hops):
        raise error

    with pytest.raises(AtlasError, match="file_bytes") as caught:
        with open_checked_stream(
            url, check_redirect=lambda *args: None, response_stream=refuse
        ):
            pass
    assert caught.value is error


@pytest.mark.parametrize("field", ("headers", "unredirected_hdrs"))
def test_authorization_is_removed_after_parent_redirect(monkeypatch, field):
    """Behaviour control; absence assertion gets its own deletion plant."""
    url = _config().downloads[0].url
    target = _storage("invented.csv", _config().first_read_storage_host, QUERY)
    trace = _install(
        monkeypatch,
        lambda value: _redirect(target) if value == url else _file(BODY, len(BODY)),
    )
    parent = urllib.request.HTTPRedirectHandler.redirect_request

    def with_authorization(self, *args):
        redirected = parent(self, *args)
        getattr(redirected, field)["Authorization"] = SIGNATURE
        return redirected

    monkeypatch.setattr(
        urllib.request.HTTPRedirectHandler, "redirect_request", with_authorization
    )
    with open_checked_stream(
        url, check_redirect=lambda *args: None, response_stream=_policy
    ) as stream:
        assert b"".join(stream.chunks) == BODY
    assert "authorization" not in trace.headers[-1]


@pytest.mark.parametrize("field,kind", (("headers", "http"), ("final", "blocked_host")))
def test_coverage_atlas_response_refusals(monkeypatch, field, kind):
    """Coverage-only: one malformed response attribute, before reading bytes."""
    from eii_custodian.publicdata.atlas.storage_stream import open_atlas_storage_stream

    config = _config()
    url = config.downloads[0].url
    trace = _install(monkeypatch, lambda value: _file(BODY, len(BODY)))
    original = urllib.request.OpenerDirector.open

    def altered(self, *args, **kwargs):
        response = original(self, *args, **kwargs)
        if field == "headers":
            response.headers = None
        else:
            response.geturl = lambda: url + QUERY
        return response

    monkeypatch.setattr(urllib.request.OpenerDirector, "open", altered)
    with pytest.raises(Exception) as caught:
        with open_atlas_storage_stream(
            url,
            reviewed_urls=(url,),
            storage_host=config.first_read_storage_host,
            publisher_bytes={url: len(BODY)},
        ):
            pass
    assert isinstance(caught.value, TransportFault)
    assert str(caught.value) == kind + " "
    assert caught.value.url == ""
    assert trace.file_reads == []


@pytest.mark.parametrize("stage", ("target", "context", "pin", "signin"))
def test_coverage_atlas_redirect_prechecks(monkeypatch, stage):
    """Coverage-only: each shared pre-check still refuses through the real route."""
    from eii_custodian.publicdata.atlas.storage_stream import open_atlas_storage_stream
    from eii_custodian.publicdata.fetch import certificate_pins, page_requests
    from eii_custodian.publicdata.fetch.certificate_pins import Pin, PinError
    from eii_custodian.publicdata.fetch.transport import SIGN_IN_HOST

    config = _config()
    url = config.downloads[0].url
    host = SIGN_IN_HOST if stage == "signin" else config.first_read_storage_host
    target = _storage("invented.csv", host, QUERY)
    trace = _install(
        monkeypatch,
        lambda value: _redirect(target) if value == url else _file(BODY, len(BODY)),
    )
    if stage == "target":
        context = page_requests.page_requests((url,), {})
    elif stage == "pin":
        context = certificate_pins.page_transport(Pin("", "", b"", True))
    else:
        from contextlib import nullcontext

        context = nullcontext()
    if stage == "context":
        monkeypatch.setattr(page_requests, "active", lambda: True)

        def refuse_context(host):
            raise PinError("certificate_review_pending")

        monkeypatch.setattr(page_requests, "page_context", refuse_context)
    error, reason = {
        "target": (TransportFault, "blocked_host "),
        "context": (PinError, "certificate_review_pending"),
        "pin": (PinError, "certificate_host_mismatch"),
        "signin": (TransportFault, "credential_missing_or_not_accepted "),
    }[stage]
    with context, pytest.raises(error, match="^" + reason + "$"):
        with open_atlas_storage_stream(
            url,
            reviewed_urls=(url,),
            storage_host=config.first_read_storage_host,
            publisher_bytes={url: len(BODY)},
        ):
            pass
    assert trace.requests == [url]
    assert trace.file_reads == []
