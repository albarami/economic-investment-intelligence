"""Private channel of the two world-build steps.

Standard library only. The descriptor numbers match the launcher's closed
table; this program never reads a host path of the calibration set.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

WORLD_CHANNEL_OUT = 64
WORLD_CHANNEL_IN = 65
DECLARATION_INSIDE = "/calibration/declared_format.json"
DIGEST_BYTES = 64


def answer(payload: bytes) -> None:
    """Write one answer to the outbound channel and close it.

    Args:
        payload: The bytes of the one answer.
    """
    os.write(WORLD_CHANNEL_OUT, payload)
    os.close(WORLD_CHANNEL_OUT)


def declaration(expected: str | None) -> bytes:
    """Read the mounted declaration once and return its bytes.

    Args:
        expected: The digest handed to step two, or None in step one.

    Returns:
        The declaration bytes.

    Raises:
        ValueError: Step two was handed a digest that does not match.
    """
    raw = Path(DECLARATION_INSIDE).read_bytes()
    digest = hashlib.sha256(raw).hexdigest()
    if expected is not None and digest != expected:
        raise ValueError("digest")
    return raw


def handed_digest() -> str:
    """Read the digest channel once.

    Returns:
        The 64 hexadecimal digits handed to step two.
    """
    raw = os.read(WORLD_CHANNEL_IN, DIGEST_BYTES + 1)
    os.close(WORLD_CHANNEL_IN)
    text = raw.decode("ascii")
    if len(text) != DIGEST_BYTES or any(ch not in "0123456789abcdef" for ch in text):
        raise ValueError("digest")
    return text
