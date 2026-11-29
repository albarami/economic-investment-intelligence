"""Injected Gravity acquisition. Registration or a paid tier fetches nothing."""

from __future__ import annotations

import hashlib
import json
import tempfile
from collections.abc import Callable
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path
from typing import NoReturn

from eii_custodian.publicdata.fetch.allowlist import host_of
from eii_custodian.publicdata.fetch.bounded import (
    read_metadata,
    stream_download,
)
from eii_custodian.publicdata.fetch.receipts import archive_auxiliary, sidecar_for
from eii_custodian.publicdata.fetch.registry import (
    LICENCE_BASES,
    TERMS_READ_ON_PENDING,
    Entry,
)
from eii_custodian.publicdata.fetch.snapshots import (
    SnapshotError,
    publish_file,
    read_snapshot,
)
from eii_custodian.publicdata.fetch.terms_text import terms_text_sha256
from eii_custodian.publicdata.fetch.transport import StreamTransport, Transport

from .config import METHOD, SOURCE_ID, TABLES, Config, GravityError, require, safe_url
from .parse import file_hash, parse_archive


@dataclass(frozen=True)
class Result:
    digest: str
    host: str
    terms_sha256: str
    terms_unread: str
    retrieved_utc: str


def _refuse(reason: str) -> NoReturn:
    raise GravityError(reason) from None


def _reviewed(url: str, config: Config) -> None:
    require(safe_url(url) and url in config.reviewed_urls, "blocked_host")


def _entry_check(entry: Entry, config: Config, *, require_columns: bool = True) -> None:
    require(entry.source_id == SOURCE_ID and entry.key == SOURCE_ID, "source_id")
    require(not entry.commit_allowed and entry.nightly_live_fetch, "registry_policy")
    require(
        entry.licence_basis in LICENCE_BASES and bool(entry.licence_id), "licence_basis"
    )
    require(
        (entry.licence_basis == "owner_decision" and entry.decision_record == "0026")
        or (entry.licence_basis != "owner_decision" and entry.decision_record == ""),
        "licence_basis",
    )
    # Ruling L-1001: pending terms fields are records, never refusals. Only a
    # non-empty reading date that is not a real date is a typing error.
    if entry.terms_read_on not in ("", TERMS_READ_ON_PENDING):
        try:
            require(
                date.fromisoformat(entry.terms_read_on).isoformat()
                == entry.terms_read_on,
                "terms_date",
            )
        except ValueError:
            raise GravityError("terms_date") from None
    require(entry.publisher == config.publisher and bool(entry.title_en), "publisher")
    require(entry.landing_url == config.page, "page")
    require(bool(config.source_version.strip()), "version")
    require(bool(config.licence_words.strip()), "licence_words")
    require(
        entry.row_count_min == config.raw_rows[0]
        and entry.row_count_max == config.raw_rows[1],
        "raw_bounds",
    )
    require(
        entry.period_first == str(config.period_first)
        and entry.period_last == str(config.period_last),
        "period_bounds",
    )
    require(
        entry.release_tables == TABLES and (not require_columns or bool(entry.columns)),
        "release_contract",
    )
    _reviewed(entry.url, config)
    require(entry.fetch_host == host_of(entry.url), "blocked_host")
    if entry.terms_url:
        _reviewed(entry.terms_url, config)


def _metadata(
    url: str, transport: Transport, config: Config, sleep: Callable[[float], None]
) -> bytes:
    return read_metadata(
        url,
        transport,
        review=lambda address: _reviewed(address, config),
        max_bytes=config.archive_bytes[1],
        sleep=sleep,
        refuse=_refuse,
        bounded_read=True,
    )


def _download(
    entry: Entry,
    config: Config,
    transport: StreamTransport,
    target: Path,
    sleep: Callable[[float], None],
) -> str:
    return stream_download(
        entry.url,
        transport,
        target,
        review=lambda address: _reviewed(address, config),
        byte_bounds=config.archive_bytes,
        sleep=sleep,
        refuse=_refuse,
    )


def _publish(path: Path, destination: Path, receipt: dict[str, object]) -> None:
    """Content-addressed writes never remove or overwrite earlier complete bytes."""
    digest = file_hash(path)
    try:
        publish_file(
            destination.parent,
            destination.name.split(".", 1)[1],
            path,
            dict(receipt, sha256=digest, bytes=path.stat().st_size),
            compatibility=True,
        )
    except SnapshotError:
        _refuse("cache_integrity")


def _held_archive(
    directory: Path,
    digest: str,
    url: str,
    bounds: tuple[int, int],
    config: Config,
) -> tuple[Path, dict[str, object]] | None:
    """A named held object is freshly verified; corruption never means refetch."""
    if not digest:
        return None
    index = directory / "index" / f"{digest}.json"
    compatibility = directory / f"{digest}.zip"
    if (
        not index.exists()
        and not compatibility.exists()
        and not any(directory.glob(f"????-??-??/{digest}.zip"))
    ):
        return None
    try:
        require(
            compatibility.resolve().is_relative_to(directory.resolve()),
            "cache_integrity",
        )
        snapshot = read_snapshot(directory, digest)
        require(
            file_hash(compatibility) == digest
            and bounds[0] <= compatibility.stat().st_size <= bounds[1],
            "cache_integrity",
        )
        side = snapshot.sidecar
        require(
            side.get("fetch_url") == url
            and side.get("fetch_host")
            in {host_of(address) for address in config.reviewed_urls}
            and side.get("source_id") == SOURCE_ID
            and side.get("key") == SOURCE_ID,
            "first_read_receipt",
        )
        return compatibility, side
    except (SnapshotError, OSError):
        _refuse("cache_integrity")


def fetch_gravity(
    entry: Entry,
    config: Config,
    metadata_transport: Transport,
    stream_transport: StreamTransport | None,
    cache: Path,
    clock: Callable[[], str],
    sleep: Callable[[float], None],
) -> Result:
    require(config.confirmed and not entry.skip_reason, "gravity_metadata_unconfirmed")
    require(config.bound_origin != "pending", "bounds_unconfirmed")
    require(config.access == "visitor", "access_obstacle")
    _entry_check(entry, config)
    require(callable(stream_transport), "stream_transport_missing")
    assert stream_transport is not None
    page = _metadata(config.page, metadata_transport, config, sleep)
    require(
        hashlib.sha256(page).hexdigest() == config.page_sha256,
        "metadata_changed_review_needed",
    )
    terms_body = b""
    terms_hash = ""
    terms_unread = "terms_to_be_read"
    if entry.terms_url:
        try:
            terms_body = _metadata(entry.terms_url, metadata_transport, config, sleep)
            terms_hash = terms_text_sha256(terms_body)
            terms_unread = ""
        except GravityError as exc:
            if str(exc) != "network_exhausted":
                raise
            terms_unread = "network_exhausted"
    retrieved = clock()
    try:
        require(
            datetime.strptime(retrieved, "%Y-%m-%dT%H:%M:%SZ").strftime(
                "%Y-%m-%dT%H:%M:%SZ"
            )
            == retrieved,
            "retrieval_date",
        )
    except ValueError:
        raise GravityError("retrieval_date") from None
    metadata_retrieved = retrieved
    directory = cache / SOURCE_ID
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".stage-", dir=directory) as temporary:
            stage = Path(temporary)
            archive = stage / "archive.zip"
            held = _held_archive(
                directory,
                config.first_read_sha256,
                entry.url,
                config.archive_bytes,
                config,
            )
            if held is None:
                host = _download(entry, config, stream_transport, archive, sleep)
            else:
                archive, acquisition = held
                host = str(acquisition["fetch_host"])
                retrieved = str(acquisition["retrieved_utc"])
            digest = file_hash(archive)
            require(
                not config.publisher_sha256 or digest == config.publisher_sha256,
                "archive_checksum",
            )
            require(
                not config.first_read_sha256 or digest == config.first_read_sha256,
                "archive_changed_since_first_read",
            )
            parsed = parse_archive(archive, config, stage)
            receipt = sidecar_for(
                entry,
                digest=digest,
                nbytes=archive.stat().st_size,
                fetch_url=entry.url,
                fetch_host=host,
                retrieved_utc=retrieved,
                publisher=entry.publisher,
                source_modified=config.source_version,
                row_count=int(str(parsed["raw"])),
                terms_sha256=terms_hash,
            )
            manifest = {
                "complete": True,
                "config": asdict(config),
                "method": METHOD,
                "entry": {
                    **{
                        key: value
                        for key, value in asdict(entry).items()
                        if key
                        not in {"layer", "basis_note", "columns", "comtrade_policy"}
                    },
                    "refetch": {
                        key: value
                        for key, value in asdict(entry.refetch).items()
                        if key != "family" or value
                    },
                    "columns": [
                        {"name": name, "type": kind} for name, kind in entry.columns
                    ],
                },
                "receipt": receipt,
                "attribution": config.attribution,
                "terms_fingerprint_kind": "visible_text",
                "terms_unread": terms_unread,
                "archive_sha256": digest,
                "archive_host": host,
                **parsed,
            }
            manifest_file = stage / "manifest.json"
            manifest_file.write_text(
                json.dumps(manifest, sort_keys=True) + "\n", encoding="utf-8"
            )
            manifest_digest = file_hash(manifest_file)
            _publish(archive, directory / f"{digest}.zip", receipt)
            outputs = parsed["outputs"]
            assert isinstance(outputs, dict)
            for table in TABLES:
                item = outputs[table]
                _publish(
                    stage / f"{table}.jsonl",
                    directory / f"{item['sha256']}.jsonl",
                    receipt,
                )
            archive_auxiliary(
                entry,
                directory,
                "metadata",
                page,
                metadata_retrieved,
                config.page,
                version=config.source_version,
            )
            if terms_body:
                archive_auxiliary(
                    entry,
                    directory,
                    "terms",
                    terms_body,
                    metadata_retrieved,
                    entry.terms_url,
                    version=config.source_version,
                )
            _publish(
                manifest_file, directory / f"{manifest_digest}.manifest.json", receipt
            )
            return Result(manifest_digest, host, terms_hash, terms_unread, retrieved)
    except (OSError, TypeError, AttributeError, RuntimeError, ValueError):
        raise GravityError("write_or_stream_failed") from None
