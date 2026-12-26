"""Keyed tokens. The link key is an argument and is never stored."""

import hashlib
import hmac

from eii_custodian.conformance.identifiers import normalise
from eii_custodian.linkage.refusals import LinkageRefusal

KEY_LENGTH = 32
NAMESPACES = ("person", "establishment", "legal_entity", "group")


def require_key(link_key: bytes) -> None:
    """Refuse any link key whose length is not 32 bytes."""
    if not isinstance(link_key, bytes) or len(link_key) != KEY_LENGTH:
        raise LinkageRefusal("LINK_KEY_LENGTH")


def keyed_token(link_key: bytes, namespace: str, identifier: str) -> str:
    """Return HMAC-SHA-256 of namespace and the normalised identifier, in hex."""
    require_key(link_key)
    message = f"{namespace}:{normalise(identifier)}".encode()
    return hmac.new(link_key, message, hashlib.sha256).hexdigest()


def unkeyed_hashes(identifiers: frozenset[str]) -> frozenset[str]:
    """Hashes of each identifier with and without a namespace prefix."""
    found: set[str] = set()
    for raw in identifiers:
        if not raw:
            continue
        canonical = normalise(raw).encode()
        found.add(hashlib.sha256(canonical).hexdigest())
        for namespace in NAMESPACES:
            found.add(
                hashlib.sha256(f"{namespace}:{normalise(raw)}".encode()).hexdigest()
            )
            found.add(
                hashlib.sha256(f"{namespace}{normalise(raw)}".encode()).hexdigest()
            )
    return frozenset(found)
