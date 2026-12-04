"""Injected Atlas acquisition of reviewed plain files. A paid tier fetches nothing."""

from __future__ import annotations

import hashlib
import json
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass
from datetime import date, datetime
from pathlib import Path
from typing import NoReturn

from eii_custodian.publicdata.fetch.allowlist import host_of
from eii_custodian.publicdata.fetch.bounded import (
    CHUNK_BYTES,
    read_metadata,
    stream_download,
)
from eii_custodian.publicdata.fetch.receipts import archive_auxiliary, sidecar_for
from eii_custodian.publicdata.fetch.registry import (
    LICENCE_BASES,
    TERMS_READ_ON_PENDING,
    Entry,
)
from eii_custodian.publicdata.fetch.snapshots import SnapshotError, publish_file
from eii_custodian.publicdata.fetch.terms_text import terms_text_sha256
from eii_custodian.publicdata.fetch.transport import (
    StreamResponse,
    StreamTransport,
    Transport,
)

from .config import (
    FINISHED,
    METHOD,
    SOURCE_ID,
    TABLES,
    AtlasError,
    Config,
    Download,
    download_set,
    require,
    safe_url,
)
from .parse import file_hash, parse_files, verify_file


@dataclass(frozen=True)
class Result:
    digest: str
    host: str
    terms_sha256: str
    terms_unread: str
    retrieved_utc: str


def _refuse(reason: str) -> NoReturn:
    raise AtlasError(reason) from None


_DROPPED_FINAL_URL: ContextVar[str] = ContextVar("atlas_dropped_final_url", default="")


def _published_url(reviewed: str) -> str:
    """Records keep the reviewed URL. The observed storage address is dropped."""
    dropped = _DROPPED_FINAL_URL.get()
    _DROPPED_FINAL_URL.set("")
    del dropped
    return reviewed


def _reviewed(url: str, config: Config) -> None:
    require(safe_url(url) and url in config.reviewed_urls, "blocked_host")


def _entry_check(entry: Entry, config: Config) -> None:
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
            raise AtlasError("terms_date") from None
    require(entry.publisher == config.publisher and bool(entry.title_en), "publisher")
    require(entry.landing_url == config.page, "page")
    require(bool(config.source_version.strip()), "version")
    require(bool(config.licence_words.strip()), "licence_words")
    require(config.finished_only is True, "rebuild_refused")
    download_set(config.downloads, config.first_read_files)
    primary = next(d for d in config.downloads if d.kind == FINISHED[0])
    require(entry.url == primary.url, "download_url")
    if config.row_bound_origin == "lead_counted":
        require(
            entry.row_count_min is None and entry.row_count_max is None,
            "registry_row_bound",
        )
    else:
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
    require(entry.release_tables == TABLES and bool(entry.columns), "release_contract")
    for download in config.downloads:
        _reviewed(download.url, config)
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
        max_bytes=max(item.bytes for item in config.downloads),
        sleep=sleep,
        refuse=_refuse,
        bounded_read=True,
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


def _bounded_chunks(chunks: Iterator[bytes], size: int) -> Iterator[bytes]:
    """Consume at most publisher bytes plus one; shared code still rejects bad chunks."""
    remaining = size + 1  # bytes, including the overflow sentinel
    for chunk in chunks:
        if type(chunk) is not bytes or len(chunk) > CHUNK_BYTES:
            yield chunk  # stream_download owns the unchanged stream_chunk refusal
        else:
            piece = chunk[:remaining]
            remaining -= len(piece)
            yield piece
            if remaining == 0:
                return


def _download(
    download: Download,
    config: Config,
    transport: StreamTransport,
    target: Path,
    sleep: Callable[[float], None],
) -> str:
    from .first_read import _transport

    expected = next(f for f in config.first_read_files if f.name == download.name)

    @contextmanager
    def checked(address: str) -> Iterator[StreamResponse]:
        with transport(address) as response:
            _DROPPED_FINAL_URL.set(response.final_url)
            storage = (
                config.first_read_storage_host
                if response.hops
                else host_of(download.url)
            )

            @contextmanager
            def held(_: str) -> Iterator[StreamResponse]:
                yield response

            with _transport(held, expected, storage)(address) as admitted:
                yield StreamResponse(
                    admitted.final_url,
                    admitted.hops,
                    admitted.declared_length,
                    _bounded_chunks(admitted.chunks, download.bytes),
                )

    return stream_download(
        download.url,
        checked,
        target,
        review=lambda address: None,  # first_read._transport validates every address
        byte_bounds=(download.bytes, download.bytes),
        sleep=sleep,
        refuse=lambda reason: _refuse(
            "file_bytes" if reason == "archive_bytes" else reason
        ),
    )


def fetch_atlas(
    entry: Entry,
    config: Config,
    metadata_transport: Transport,
    stream_transport: StreamTransport | None,
    cache: Path,
    clock: Callable[[], str],
    sleep: Callable[[float], None],
) -> Result:
    require(config.confirmed and not entry.skip_reason, "atlas_metadata_unconfirmed")
    require(
        config.byte_bound_origin != "pending" and config.row_bound_origin != "pending",
        "bounds_unconfirmed",
    )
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
        except AtlasError as exc:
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
        raise AtlasError("retrieval_date") from None
    directory = cache / SOURCE_ID
    try:
        directory.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".stage-", dir=directory) as temporary:
            stage = Path(temporary)
            paths: dict[str, Path] = {}
            files: dict[str, dict[str, object]] = {}
            for download in config.downloads:
                target = stage / download.name
                found = _download(download, config, stream_transport, target, sleep)
                reviewed = _published_url(download.url)
                files[download.name] = {
                    **verify_file(target, download),
                    "host": found,
                    "url": reviewed,
                }
                paths[download.name] = target
            parsed = parse_files(paths, config, stage)
            primary_download = next(
                d for d in config.downloads if d.kind == FINISHED[0]
            )
            primary = files[primary_download.name]
            host = str(primary["host"])
            receipt = sidecar_for(
                entry,
                digest=str(primary["sha256"]),
                nbytes=int(str(primary["bytes"])),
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
                "files": files,
                **parsed,
            }
            manifest_file = stage / "manifest.json"
            manifest_file.write_text(
                json.dumps(manifest, sort_keys=True) + "\n", encoding="utf-8"
            )
            manifest_digest = file_hash(manifest_file)
            for download in config.downloads:
                item = files[download.name]
                auxiliary = sidecar_for(
                    entry,
                    digest=str(item["sha256"]),
                    nbytes=download.bytes,
                    fetch_url=download.url,
                    fetch_host=str(item["host"]),
                    retrieved_utc=retrieved,
                    publisher=entry.publisher,
                    source_modified=config.source_version,
                    row_count=download.rows[0]
                    if config.row_bound_origin == "lead_counted"
                    else None,
                    terms_sha256=terms_hash,
                )
                file_receipt = (
                    receipt if download.name == primary_download.name else auxiliary
                )
                _publish(
                    paths[download.name],
                    directory / f"{item['sha256']}.csv",
                    file_receipt,
                )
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
                retrieved,
                config.page,
                version=config.source_version,
            )
            if terms_body:
                archive_auxiliary(
                    entry,
                    directory,
                    "terms",
                    terms_body,
                    retrieved,
                    entry.terms_url,
                    version=config.source_version,
                )
            _publish(
                manifest_file, directory / f"{manifest_digest}.manifest.json", receipt
            )
            return Result(manifest_digest, host, terms_hash, terms_unread, retrieved)
    except (OSError, TypeError, AttributeError, RuntimeError, ValueError):
        raise AtlasError("write_or_stream_failed") from None
