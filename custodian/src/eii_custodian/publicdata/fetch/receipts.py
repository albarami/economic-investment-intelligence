"""Atomic cache writes. A failed replace leaves no partial file."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path

from eii_custodian.publicdata.fetch.private_use import apply_private_use_licence
from eii_custodian.publicdata.fetch.registry import Entry

FILE_METADATA = {
    "ntl_blackmarble": ("period", "tile", "release", "doi", "acknowledgement"),
    "worldpop_qat_agesex": (
        "sex",
        "age_code",
        "release",
        "year",
        "cell_units",
        "doi",
        "doi_confirmed",
    ),
    "weather_openmeteo": ("point", "variables", "cache_role"),
}


def file_metadata(entry: Entry) -> dict[str, object]:
    """Return the closed per-file metadata of one row, or nothing for other rows."""
    names = FILE_METADATA.get(entry.source_id, ())
    if not names:
        return {}
    found: dict[str, object] = {}
    for name in names:
        value = getattr(entry, name)
        found[name] = list(value) if isinstance(value, tuple) else value
    return found


def sha256_hex(body: bytes) -> str:
    """Return the SHA-256 hex digest of body."""
    return hashlib.sha256(body).hexdigest()


def commit_pair(
    directory: Path,
    digest: str,
    extension: str,
    body: bytes,
    sidecar: dict[str, object],
) -> None:
    """Publish an immutable dated pair and record an equal-byte recheck."""
    from eii_custodian.publicdata.fetch.snapshots import publish_snapshot

    publish_snapshot(
        directory, extension, body, sidecar, identity=digest, compatibility=True
    )


def commit_citation(directory: Path, sidecar: dict[str, object]) -> None:
    """Write citation metadata and no fetched file."""
    directory.mkdir(parents=True, exist_ok=True)
    final = directory / "citation.json"
    partial = directory / ".citation.json.partial"
    try:
        partial.write_text(_dump(sidecar), encoding="utf-8")
        os.replace(partial, final)
    except OSError:
        partial.unlink(missing_ok=True)
        final.unlink(missing_ok=True)
        raise


def sidecar_for(
    entry: Entry,
    *,
    digest: str,
    nbytes: int,
    fetch_url: str,
    fetch_host: str,
    retrieved_utc: str,
    publisher: str,
    source_modified: str,
    row_count: int | None,
    terms_sha256: str,
    portal_licence: str = "",
    portal_licence_url: str = "",
    observed_periods: tuple[str, str] | None = None,
    coverage_note: str = "",
) -> dict[str, object]:
    """Build the section 3.1 sidecar. switched_off is always false."""
    if observed_periods is None:
        period_first, period_last = entry.period_first, entry.period_last
    else:
        period_first, period_last = observed_periods
    return apply_private_use_licence(
        entry,
        {
            "source_id": entry.source_id,
            "key": entry.key,
            "slug": entry.slug,
            "kind": entry.kind,
            "fetch_mode": (
                "file_input"
                if entry.kind == "register_file"
                else "citation_only"
                if entry.kind == "citation_only"
                else "fetch"
            ),
            "title_en": entry.title_en,
            "publisher": publisher,
            "fetch_host": fetch_host,
            "fetch_url": fetch_url,
            "landing_url": entry.landing_url or None,
            "licence_id": entry.licence_id,
            "licence_basis": entry.licence_basis,
            "licence_url": entry.licence_url or None,
            "portal_licence": portal_licence or None,
            "portal_licence_url": portal_licence_url or None,
            "terms_sha256": terms_sha256 or None,
            "terms_words": entry.terms_words,
            "terms_read_on": entry.terms_read_on,
            "decision_record": entry.decision_record or None,
            "public_splits": list(entry.public_splits),
            "commit_allowed": entry.commit_allowed,
            "retrieved_utc": retrieved_utc,
            "sha256": digest,
            "bytes": nbytes,
            "source_modified": source_modified or None,
            "period_first": period_first or None,
            "period_last": period_last or None,
            "file": file_metadata(entry) or None,
            "row_count": row_count,
            "coverage_note": coverage_note or None,
            "columns": [{"name": name, "type": kind} for name, kind in entry.columns],
            "reconciliation": entry.reconciliation,
            "release_tables": list(entry.release_tables),
            "caveat_keys": list(entry.caveat_keys),
            "switched_off": False,
        },
    )


def cache_directory(cache: Path, key: str) -> Path:
    """Return the cache directory for one registry key."""
    return cache / key


def _dump(sidecar: dict[str, object]) -> str:
    return json.dumps(sidecar, sort_keys=True, ensure_ascii=True) + "\n"


def archive_auxiliary(
    entry: Entry,
    directory: Path,
    role: str,
    body: bytes,
    retrieved: str,
    url: str,
    *,
    version: str = "",
) -> None:
    """Retain fetched metadata or terms with their own byte hash and URL."""
    from eii_custodian.publicdata.fetch.allowlist import host_of
    from eii_custodian.publicdata.fetch.snapshots import publish_snapshot

    side = sidecar_for(
        entry,
        digest=sha256_hex(body),
        nbytes=len(body),
        fetch_url=url,
        fetch_host=host_of(url),
        retrieved_utc=retrieved,
        publisher=entry.publisher,
        source_modified=version,
        row_count=None,
        terms_sha256="",
    )
    publish_snapshot(directory / role, "html", body, side)
