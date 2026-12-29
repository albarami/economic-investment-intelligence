"""What the manifest beside an exchanged feed says about the bytes of that feed.

``feed_sha256`` covers the tables only: decision 0220 item 4 leaves the two
declaration files out of it on purpose. Their own digests stand beside it, so a
changed seed, period, time, row count or adapter is seen as well.
"""

import hashlib
from pathlib import Path

from eii_custodian.conformance.feed_hash import feed_sha256

__all__ = ["DECLARATION_FILES", "feed_binding"]

DECLARATION_FILES = ("coverage.json", "feed_manifest.json")


def feed_binding(bundle: Path, contract: str) -> dict[str, object]:
    """The digest of the tables and one plain digest for each declaration file."""
    return {
        "feed_sha256": feed_sha256(bundle, contract),
        "declarations": {
            name: hashlib.sha256((bundle / name).read_bytes()).hexdigest()
            for name in DECLARATION_FILES
        },
    }
