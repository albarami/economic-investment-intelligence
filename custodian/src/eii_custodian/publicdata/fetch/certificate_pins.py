"""Exact-host issuing-intermediate DER pins; system roots and hostname checks stay on.

The tender reader retains its existing PEM-byte convention. This adapter does not
change that convention or enable partial-chain trust. New pins require independent
security approval in reviewed configuration before they can reach the transport.
"""

from __future__ import annotations

import hashlib
import json
import ssl
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from pathlib import Path
from types import MappingProxyType

from .allowlist import approve, host_of
from .page_html import ShapeError
from .page_identity import RequestIdentity, digest
from .snapshots import utc
from .transport import Response


@dataclass(frozen=True)
class Pin:
    host: str
    sha256: str
    der: bytes = field(repr=False)
    approved: bool = False


# Hosts whose pins load_pin admits for their one benchmark capture source.
# Separate from page-review PIN_HOSTS, which the transport also uses.
# Add a host only in a reviewed change after another maker's security review.
BENCHMARK_CAPTURE_HOSTS: Mapping[str, frozenset[str]] = MappingProxyType(
    {"wb_wdi": frozenset({"datatopics.worldbank.org"})}
)


class PinError(ValueError):
    """A closed diagnostic with no certificate or upstream error text."""


def validate_pin(host: str, pin: Pin) -> None:
    """Check binding before constructing a TLS context or opening a request."""
    if host != pin.host or not host or host != host.lower():
        raise PinError("certificate_host_mismatch")
    if not pin.der or hashlib.sha256(pin.der).hexdigest() != pin.sha256:
        raise PinError("certificate_chain_incomplete")
    if pin.approved is not True:
        raise PinError("certificate_review_pending")


def offer_http11(context: ssl.SSLContext) -> ssl.SSLContext:
    """Offer ALPN ``http/1.1``, as the standard library's own HTTPS context does.

    Some front ends answer 403 to a client hello without ALPN (S2-P77).
    """
    context.set_alpn_protocols(["http/1.1"])
    return context


def verified_context(
    host: str, pin: Pin, *, context: ssl.SSLContext | None = None
) -> ssl.SSLContext:
    """Add the pinned intermediate to the normal verifying system-root context."""
    validate_pin(host, pin)
    result = context if context is not None else ssl.create_default_context()
    if result.verify_mode != ssl.CERT_REQUIRED or not result.check_hostname:
        raise PinError("tls_verification_disabled")
    offer_http11(result)
    result.verify_flags &= ~ssl.VERIFY_X509_PARTIAL_CHAIN
    try:
        result.load_verify_locations(cadata=ssl.DER_cert_to_PEM_cert(pin.der))
    except (ValueError, ssl.SSLError):
        raise PinError("certificate_chain_incomplete") from None
    if host == "monaqasat.mof.gov.qa":
        # The same host negotiates the same single added suite for its public
        # reports and lists; reuse the tender reader's exact suite-list guard.
        from ..singles.tenders import TenderError, _add_tender_suite

        try:
            _add_tender_suite(result)
        except TenderError:
            raise PinError("certificate_chain_incomplete") from None
    return result


_CURRENT: ContextVar[Pin | None] = ContextVar("page_intermediate_pin", default=None)
_BROWSER: ContextVar[bool] = ContextVar("page_browser_agent", default=False)


@contextmanager
def page_transport(pin: Pin | None, *, browser: bool = False) -> Iterator[None]:
    """Scope the browser user agent and optional exact-host pin to one fetch."""
    token = _CURRENT.set(pin)
    browser_token = _BROWSER.set(browser)
    try:
        yield
    finally:
        _CURRENT.reset(token)
        _BROWSER.reset(browser_token)


def current_pin() -> Pin | None:
    return _CURRENT.get()


def browser_agent() -> bool:
    return _BROWSER.get()


@dataclass(frozen=True)
class Capture:
    body: bytes = field(repr=False)
    initial_url: str
    final_url: str
    hops: tuple[str, ...]
    tool: str
    captured_utc: str
    sha256: str
    pin: Pin
    tls_verified: bool
    access: str
    identity: RequestIdentity | None = None
    projection: str = ""
    upstream_sha256: str = ""


def admit_capture(
    capture: Capture, expected_url: str, *, identity: RequestIdentity | None = None
) -> tuple[Response, dict[str, object]]:
    """Validate lead capture evidence before returning bytes to the receipt seam."""
    if identity is not None and capture.identity != identity:
        raise PinError("capture_identity_mismatch")
    from ..fc_register.constants import PROJECTION, URL

    if expected_url == URL or capture.projection or capture.identity is not None:
        from ..fc_register.parse import fragment

        if (
            expected_url != URL
            or identity is None
            or capture.projection != PROJECTION
            or not digest(capture.upstream_sha256)
        ):
            raise PinError("capture_evidence_missing")
        try:
            value = fragment(capture.body)
        except ShapeError:
            raise PinError("capture_progress_invalid") from None
        if value["progress"]["shown_page"] != identity.ordinal:
            raise PinError("capture_progress_invalid")
    if not capture.tool.strip() or capture.initial_url != expected_url:
        raise PinError("capture_evidence_missing")
    utc(capture.captured_utc)
    if capture.tls_verified is not True:
        raise PinError("tls_verification_disabled")
    if capture.access != "visitor":
        raise PinError("unavailable")
    if hashlib.sha256(capture.body).hexdigest() != capture.sha256:
        raise PinError("capture_hash_mismatch")
    for url in (capture.initial_url, *capture.hops, capture.final_url):
        if not approve(url).ok:
            raise PinError("blocked_host")
        verified_context(host_of(url), capture.pin)
    if capture.final_url != (capture.hops[-1] if capture.hops else capture.initial_url):
        raise PinError("capture_evidence_missing")
    evidence: dict[str, object] = {
        "initial_url": capture.initial_url,
        "final_url": capture.final_url,
        "redirect_urls": list(capture.hops),
        "tool": capture.tool,
        "captured_utc": capture.captured_utc,
        "sha256": capture.sha256,
        "intermediate_host": capture.pin.host,
        "intermediate_sha256": capture.pin.sha256,
        "tls_verified": True,
        "access": "visitor",
    }
    if capture.projection:
        evidence.update(
            projection=capture.projection,
            upstream_sha256=capture.upstream_sha256,
            upstream_evidence="producer-attested",
            request_identity=identity.data() if identity else None,
        )
    return Response(capture.final_url, capture.body, capture.hops), evidence


def intake_file(cache: Path, source: str, name: str) -> Path:
    """A relative, non-symlink file within this source's documented intake."""
    relative = Path(name)
    folder = cache / "intake" / source
    if (
        relative.is_absolute()
        or ".." in relative.parts
        or not name
        or Path(source).name != source
    ):
        raise PinError("intake_path_refused")
    path = folder / relative
    if not path.resolve().is_relative_to(
        folder.resolve()
    ) or not folder.resolve().is_relative_to(cache.resolve()):
        raise PinError("intake_path_refused")
    for part in (path, *path.parents):
        if part == cache:
            break
        if part.is_symlink():
            raise PinError("intake_path_refused")
    return path


def load_pin(cache: Path, source: str, config: object) -> Pin:
    """Load only the lead's hash-reviewed DER file; missing evidence stays closed.

    BENCHMARK_CAPTURE_HOSTS admits additional hosts only for their source key.
    """
    from .page_requests import PIN_HOSTS

    if not isinstance(config, dict) or set(config) != {
        "host",
        "sha256",
        "file",
        "security_review",
    }:
        raise PinError("certificate_chain_incomplete")
    if any(not isinstance(value, str) for value in config.values()):
        raise PinError("certificate_chain_incomplete")
    path = intake_file(cache, source, config["file"])
    if config["security_review"] != "APPROVED":
        raise PinError("certificate_review_pending")
    try:
        der = (
            _shared_tender_der(config["host"])
            if source == "awards_owner_scrape"
            and config["file"] == "tenders_pub.intermediate.pem"
            else path.read_bytes()
        )
    except OSError:
        raise PinError("certificate_chain_incomplete") from None
    pin = Pin(config["host"], config["sha256"], der, True)
    validate_pin(pin.host, pin)
    if pin.host not in PIN_HOSTS and pin.host not in BENCHMARK_CAPTURE_HOSTS.get(
        source, frozenset()
    ):
        raise PinError("certificate_host_mismatch")
    inspect_intermediate(der)
    return pin


def _shared_tender_der(host: str) -> bytes:
    """Reuse the existing PEM only for its exact host, checking its registry pin.

    The caller additionally checks the declaration's DER pin and approval. No
    private trust store, unchecked context or second legacy transport is added.
    """
    from ..singles.tenders import (
        CHAIN_PATH,
        TENDER_HOST,
        TenderError,
        _single_pem_certificate,
    )
    from .registry import load_registry

    if host != TENDER_HOST:
        raise PinError("certificate_host_mismatch")
    entries = [entry for entry in load_registry() if entry.key == "tenders_pub"]
    if len(entries) != 1 or entries[0].fetch_host != host:
        raise PinError("certificate_chain_incomplete")
    if any(part.is_symlink() for part in (CHAIN_PATH, *CHAIN_PATH.parents)):
        raise PinError("intake_path_refused")
    raw = CHAIN_PATH.read_bytes()
    if hashlib.sha256(raw).hexdigest() != entries[0].chain_intermediate_sha256:
        raise PinError("certificate_chain_incomplete")
    try:
        return _single_pem_certificate(raw)
    except TenderError:
        raise PinError("certificate_chain_incomplete") from None


def inspect_intermediate(der: bytes) -> None:
    """Admit exactly one issuing authority that is not self-signed, or refuse.

    Shared by ``load_pin`` and the tender chain (S2-T08 part B, mismatch 7).
    """
    # Inspect in an empty store: system roots must not mask extra certificates.
    inspection = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    try:
        inspection.load_verify_locations(cadata=ssl.DER_cert_to_PEM_cert(der))
        authorities = inspection.get_ca_certs()
        encoded = inspection.get_ca_certs(binary_form=True)
    except (ValueError, ssl.SSLError):
        raise PinError("certificate_chain_incomplete") from None
    if (
        len(authorities) != 1
        or encoded != [der]
        or authorities[0]["issuer"] == authorities[0]["subject"]
    ):
        raise PinError("certificate_chain_incomplete")


def load_capture(
    cache: Path,
    source: str,
    pin: Pin,
    *,
    identity: RequestIdentity | None = None,
    max_bytes: int = 300 * 1024 * 1024,
) -> Capture | None:
    """Optional lead-operated browser capture; no browser package or automatic run."""
    paged = source == "fc_register"
    if paged and identity is None:
        raise PinError("capture_identity_mismatch")
    path = intake_file(
        cache,
        source,
        f"capture-{identity.ordinal}.json" if paged and identity else "capture.json",
    )
    if not path.exists():
        return None
    try:
        receipt_body = _bounded_intake(path, min(max_bytes, 65536))
        from .page_schema import json_body

        receipt = json_body(receipt_body)
        expected = {
            "file",
            "initial_url",
            "final_url",
            "hops",
            "tool",
            "captured_utc",
            "sha256",
            "intermediate_host",
            "intermediate_sha256",
            "tls_verified",
            "access",
        }
        if paged:
            expected |= {"request_identity", "projection", "upstream_sha256"}
        if not isinstance(receipt, dict) or set(receipt) != expected:
            raise PinError("capture_evidence_missing")
        text_keys = expected - {"hops", "tls_verified", "request_identity"}
        if any(not isinstance(receipt[key], str) for key in text_keys):
            raise PinError("capture_evidence_missing")
        if (
            not isinstance(receipt["hops"], list)
            or any(not isinstance(url, str) for url in receipt["hops"])
            or receipt["intermediate_host"] != pin.host
            or receipt["intermediate_sha256"] != pin.sha256
        ):
            raise PinError("capture_evidence_missing")
        body = _bounded_intake(intake_file(cache, source, receipt["file"]), max_bytes)
        request_identity = (
            RequestIdentity.load(receipt["request_identity"]) if paged else None
        )
        if paged:
            from ..fc_register.constants import PROJECTION
            from ..fc_register.parse import fragment

            if receipt["projection"] != PROJECTION or not digest(
                receipt["upstream_sha256"]
            ):
                raise PinError("capture_evidence_missing")
            fragment(body)
        return Capture(
            body,
            receipt["initial_url"],
            receipt["final_url"],
            tuple(receipt["hops"]),
            receipt["tool"],
            receipt["captured_utc"],
            receipt["sha256"],
            pin,
            receipt["tls_verified"],
            receipt["access"],
            request_identity,
            receipt.get("projection", ""),
            receipt.get("upstream_sha256", ""),
        )
    except (OSError, KeyError, json.JSONDecodeError, ShapeError):
        raise PinError("capture_evidence_missing") from None


def _bounded_intake(path: Path, maximum: int) -> bytes:
    from .transport import INTAKE_CEILING_BYTES

    with path.open("rb") as stream:
        body = stream.read(min(maximum, INTAKE_CEILING_BYTES) + 1)
    if len(body) > min(maximum, INTAKE_CEILING_BYTES):
        raise PinError("metadata_bytes")
    return body


def capture_files(cache: Path, source: str) -> set[int]:
    """Closed ordinal names locate receipts; contents, never names, bind requests."""
    import re

    folder = intake_file(cache, source, "capture-1.json").parent
    ordinals = set()
    for path in folder.glob("capture*.json"):
        match = re.fullmatch(r"capture-([1-9][0-9]*)\.json", path.name)
        if match is None:
            raise PinError("capture_identity_mismatch")
        intake_file(cache, source, path.name)
        ordinals.add(int(match[1]))
    return ordinals
