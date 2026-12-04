"""Atlas-only storage hop at the build-public seam.

The shared stream still refuses a query. This opener admits one reviewed
redirect to the configured storage host and reads at most the publisher size
plus one byte. A signed address is never placed in an exception detail.
"""

from __future__ import annotations

import urllib.error
import urllib.request
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from http.client import HTTPException, HTTPMessage
from typing import IO, NoReturn
from urllib.parse import urlsplit

from eii_custodian.publicdata.atlas.config import AtlasError
from eii_custodian.publicdata.fetch.allowlist import approve, host_of
from eii_custodian.publicdata.fetch.bounded import CHUNK_BYTES
from eii_custodian.publicdata.fetch.transport import (
    HTTP_TIMEOUT_S,
    SIGN_IN_HOST,
    StreamResponse,
    TransportFault,
    _stream_allowed,
)


def _block() -> NoReturn:
    raise TransportFault("blocked_host", "")


def storage_target_refusal(url: str, storage_host: str, raw_location: str = "") -> str:
    """Return ``blocked_host`` when a redirect target is not the storage host.

    The query is admitted. Scheme, exact host, port, userinfo, fragment,
    control characters and the allow-list are each refused on their own.
    """
    if raw_location and any(ord(char) <= 32 for char in raw_location):
        return "blocked_host"
    if any(ord(char) <= 32 for char in url):
        return "blocked_host"
    try:
        parts = urlsplit(url)
        port = parts.port
    except ValueError:
        return "blocked_host"
    if parts.scheme != "https":
        return "blocked_host"
    if parts.hostname != storage_host:
        return "blocked_host"
    if port is not None:
        return "blocked_host"
    if parts.username is not None or parts.password is not None:
        return "blocked_host"
    if parts.fragment:
        return "blocked_host"
    if parts.hostname is None or not approve(f"https://{parts.hostname}/").ok:
        return "blocked_host"
    return ""


def _redirect_precheck(url: str) -> None:
    """Reuse the shared redirect pre-checks. This policy adds no address."""
    from eii_custodian.publicdata.fetch.certificate_pins import (
        PinError,
        current_pin,
        validate_pin,
    )
    from eii_custodian.publicdata.fetch.page_requests import (
        PIN_HOSTS,
        active,
        check_target,
        page_context,
    )

    check_target(url)
    if active():
        page_context(host_of(url))
    pin = current_pin()
    if pin is not None:
        validate_pin(host_of(url), pin)
    elif not active() and host_of(url) in PIN_HOSTS:
        raise PinError("certificate_chain_incomplete")
    if host_of(url) == SIGN_IN_HOST:
        raise TransportFault("credential_missing_or_not_accepted", "")


def _strip_authorization(redirected: urllib.request.Request) -> None:
    for fields in (redirected.headers, redirected.unredirected_hdrs):
        for name in tuple(fields):
            if name.lower() == "authorization":
                del fields[name]


def _storage_guard(
    hops: list[str], storage_host: str
) -> type[urllib.request.HTTPRedirectHandler]:
    class _Guard(urllib.request.HTTPRedirectHandler):
        def redirect_request(
            self,
            req: urllib.request.Request,
            fp: IO[bytes],
            code: int,
            msg: str,
            headers: HTTPMessage,
            newurl: str,
        ) -> urllib.request.Request | None:
            _redirect_precheck(newurl)
            if hops:
                _block()
            raw = headers.get("Location")
            if storage_target_refusal(
                newurl, storage_host, raw if isinstance(raw, str) else ""
            ):
                _block()
            hops.append(newurl)
            redirected = urllib.request.HTTPRedirectHandler.redirect_request(
                self, req, fp, code, msg, headers, newurl
            )
            if redirected is not None:
                _strip_authorization(redirected)
            return redirected

    return _Guard


def _publisher_bytes(url: str, publisher_bytes: Mapping[str, int]) -> int:
    try:
        size = publisher_bytes[url]
    except KeyError:
        _block()
    if type(size) is not int or size < 0:
        _block()
    return size


def _initial_gate(
    url: str, reviewed_urls: tuple[str, ...], publisher_bytes: Mapping[str, int]
) -> int:
    from eii_custodian.publicdata.company_web.scope import active as company_active
    from eii_custodian.publicdata.fetch.certificate_pins import PinError
    from eii_custodian.publicdata.fetch.page_requests import PIN_HOSTS

    if company_active():
        _block()
    if host_of(url) in PIN_HOSTS:
        raise PinError("certificate_chain_incomplete")
    if url not in reviewed_urls or not _stream_allowed(url):
        _block()
    return _publisher_bytes(url, publisher_bytes)


def _admit_final(url: str, final: str, hops: list[str], storage_host: str) -> None:
    if not hops:
        if final != url:
            _block()
        return
    if len(hops) != 1 or storage_target_refusal(final, storage_host):
        _block()


def _declared_length(headers: object, size: int) -> int | None:
    length = headers.get("Content-Length")  # type: ignore[attr-defined]
    if length is None:
        return None
    if not isinstance(length, str) or not length.isascii() or not length.isdigit():
        raise TransportFault("http", "")
    declared = int(length)
    if declared > size:
        raise AtlasError("file_bytes")
    return declared


def _bounded_reads(response: object, size: int) -> Iterator[bytes]:
    """Ask the socket for at most the publisher size plus one byte in total."""
    remaining = size + 1
    read = response.read  # type: ignore[attr-defined]
    while remaining > 0:
        ask = min(CHUNK_BYTES, remaining)
        piece = read(ask)
        if type(piece) is not bytes:
            raise TransportFault("http", "")
        if not piece:
            return
        if len(piece) > ask:
            piece = piece[:ask]
        remaining -= len(piece)
        yield piece
        if len(piece) < ask:
            return


@contextmanager
def open_atlas_storage_stream(
    url: str,
    *,
    reviewed_urls: tuple[str, ...],
    storage_host: str,
    publisher_bytes: Mapping[str, int],
) -> Iterator[StreamResponse]:
    """Open one reviewed Atlas file, with at most one hop to ``storage_host``.

    A direct answer is admitted only when the final address is ``url``.
    The reader stops at the publisher byte count plus one. Refusals carry
    an empty address.
    """
    size = _initial_gate(url, reviewed_urls, publisher_bytes)
    hops: list[str] = []
    opener = urllib.request.build_opener(_storage_guard(hops, storage_host))
    request = urllib.request.Request(url, method="GET")
    try:
        with opener.open(request, timeout=HTTP_TIMEOUT_S) as response:
            final = str(response.geturl())
            _admit_final(url, final, hops, storage_host)
            headers = getattr(response, "headers", None)
            if not isinstance(headers, HTTPMessage) and not hasattr(headers, "get"):
                raise TransportFault("http", "")
            length = _declared_length(headers, size)
            yield StreamResponse(
                final, tuple(hops), length, _bounded_reads(response, size)
            )
    except (AtlasError, TransportFault):
        raise
    except urllib.error.HTTPError:
        raise TransportFault("http", "") from None
    except (urllib.error.URLError, OSError, HTTPException):
        raise TransportFault("unreachable", "") from None
