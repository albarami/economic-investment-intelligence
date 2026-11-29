"""Pending-only bounded measurement; no release, table or selection is published."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import os
import tempfile
import zlib
from collections import Counter
from collections.abc import Callable
from pathlib import Path
from zipfile import BadZipFile, ZipFile

from eii_custodian.publicdata.fetch.allowlist import host_of
from eii_custodian.publicdata.fetch.decimals import DecimalRefusal, exact_decimal
from eii_custodian.publicdata.fetch.receipts import sidecar_for
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.fetch.transport import StreamTransport, Transport

from .config import BaciError, Config, digest_ok, require, safe_url
from .fetch import _download, _held_archive, _metadata, _publish
from .parse import file_hash

TARGET_ISO3 = "QAT"


def measure_archive(archive_path: Path, config: Config) -> dict[str, object]:
    """Stream every member; counts are rows, lengths and extents are characters."""
    members: list[dict[str, object]] = []
    tokens: Counter[str] = Counter()
    digits = {name: {"total": 0, "fractional": 0} for name in ("value", "quantity")}
    lengths: dict[str, list[int]] = {}
    targets: list[str] = []
    raw = 0  # Trade data rows, excluding CSV headers and dictionary rows.
    try:
        with ZipFile(archive_path) as zipped:
            inventory = zipped.infolist()
            require(
                {info.filename for info in inventory}
                == {m.name for m in config.members}
                and len(inventory) == len(config.members),
                "first_read_inventory",
            )
            for member in config.members:
                info = zipped.getinfo(member.name)
                require(
                    member.bytes == (info.file_size, info.file_size)
                    and member.compressed_bytes
                    == (info.compress_size, info.compress_size),
                    "first_read_inventory",
                )
                digest = hashlib.sha256()
                size = 0  # Expanded bytes, independent of compressed ZIP bytes.
                with zipped.open(info) as source:
                    while chunk := source.read(65536):
                        size += len(chunk)
                        require(size <= member.bytes[1], "first_read_inventory")
                        digest.update(chunk)
                require(size == info.file_size, "first_read_inventory")
                count: int | None = None
                if member.kind != "text":
                    count = 0
                    with zipped.open(info) as source:
                        reader = csv.reader(
                            io.TextIOWrapper(source, encoding="utf-8", newline=""),
                            strict=True,
                        )
                        require(
                            next(reader, None) == list(member.header),
                            "first_read_header",
                        )
                        for cells in reader:
                            require(
                                len(cells) == len(member.header), "first_read_header"
                            )
                            row = dict(
                                zip(
                                    (member.columns[h] for h in member.header),
                                    cells,
                                    strict=True,
                                )
                            )
                            count += 1
                            if member.kind == "country" and row["iso3"] == TARGET_ISO3:
                                targets.append(row["country_code"])
                                require(len(targets) <= 1, "first_read_target")
                            for name, cell in row.items():
                                if name in {
                                    "country_code",
                                    "exporter_code",
                                    "importer_code",
                                    "hs_code",
                                    "iso2",
                                    "iso3",
                                }:
                                    old = lengths.setdefault(
                                        name, [len(cell), len(cell)]
                                    )
                                    old[:] = [
                                        min(old[0], len(cell)),
                                        max(old[1], len(cell)),
                                    ]
                                if name not in digits:
                                    continue
                                try:
                                    exact_decimal(
                                        cell,
                                        total_digits=max(1, len(cell)),
                                        fractional_digits=len(cell),
                                        signed=False,
                                    )
                                except DecimalRefusal:
                                    if name == "quantity":
                                        tokens[cell] += 1
                                        require(len(tokens) <= 8, "first_read_tokens")
                                    continue
                                whole, _, fraction = cell.partition(".")
                                digits[name]["total"] = max(
                                    digits[name]["total"], len(whole) + len(fraction)
                                )
                                digits[name]["fractional"] = max(
                                    digits[name]["fractional"], len(fraction)
                                )
                    if member.kind == "trade":
                        raw += count
                members.append(
                    dict(
                        name=member.name,
                        bytes=size,
                        compressed_bytes=info.compress_size,
                        rows=count,
                        sha256=digest.hexdigest(),
                    )
                )
        require(len(targets) == 1, "first_read_target")
        return dict(
            archive_sha256=file_hash(archive_path),
            archive_bytes=archive_path.stat().st_size,
            members=members,
            raw=raw,
            quantity_tokens=dict(sorted(tokens.items())),
            digits=digits,
            code_lengths=lengths,
            qatar_key=targets[0],
        )
    except (
        BadZipFile,
        zlib.error,
        UnicodeError,
        csv.Error,
        EOFError,
        RuntimeError,
        NotImplementedError,
    ):
        raise BaciError("first_read_inventory") from None


def first_read_baci(
    entry: Entry,
    config: Config,
    metadata_transport: Transport,
    stream_transport: StreamTransport,
    cache: Path,
    clock: Callable[[], str],
    sleep: Callable[[float], None],
) -> str:
    """Admit exact pending identity and commit only completely measured objects."""
    require(
        not config.confirmed and entry.skip_reason == "baci_metadata_unconfirmed",
        "first_read_not_pending",
    )
    require(
        config.access == "visitor"
        and entry.url in config.reviewed_urls
        and safe_url(entry.url)
        and entry.fetch_host == host_of(entry.url)
        and entry.source_id == entry.key == "cepii_baci"
        and digest_ok(config.page_sha256)
        and config.archive_bytes[0] == config.archive_bytes[1]
        and all(
            m.bytes[0] == m.bytes[1]
            and m.compressed_bytes is not None
            and m.compressed_bytes[0] == m.compressed_bytes[1]
            for m in config.members
        ),
        "first_read_identity",
    )
    page = _metadata(config.page, metadata_transport, config, sleep)
    require(
        hashlib.sha256(page).hexdigest() == config.page_sha256,
        "metadata_changed_review_needed",
    )
    directory = cache / "cepii_baci"
    held = _held_archive(directory, entry, config)
    # Staging is outside the source folder: refusals cannot leave acquired files.
    cache.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="baci-first-read-", dir=cache) as temporary:
        stage = Path(temporary)
        archive = stage / "archive.zip"
        if held is None:
            host = _download(entry, config, stream_transport, archive, sleep)
            acquisition = None
        else:
            archive, acquisition = held
            host = str(acquisition["fetch_host"])
        measured = measure_archive(archive, config)
        digest = str(measured["archive_sha256"])
        receipt = acquisition or sidecar_for(
            entry,
            digest=digest,
            nbytes=archive.stat().st_size,
            fetch_url=entry.url,
            fetch_host=host,
            retrieved_utc=clock(),
            publisher=entry.publisher,
            source_modified=config.source_version,
            row_count=int(str(measured["raw"])),
            terms_sha256="",
        )
        receipt_file = stage / "acquisition.json"
        receipt_file.write_text(
            json.dumps(receipt, sort_keys=True) + "\n", encoding="utf-8"
        )
        record_file = stage / "first-read.json"
        record_file.write_text(
            json.dumps(measured, sort_keys=True) + "\n", encoding="utf-8"
        )
        record_hash = file_hash(record_file)
        objects = (
            (archive, f"{digest}.zip"),
            (receipt_file, f"{file_hash(receipt_file)}.acquisition.json"),
            (record_file, f"{record_hash}.firstread.json"),
        )
        # Run the unchanged publisher on a private copy before adding any file.
        candidate = stage / "published"
        if directory.exists():
            import shutil

            shutil.copytree(directory, candidate, copy_function=os.link)
        for source, name in objects:
            _publish(source, candidate / name, receipt)
        additions: list[Path] = []
        try:
            for source in sorted(p for p in candidate.rglob("*") if p.is_file()):
                target = directory / source.relative_to(candidate)
                if target.exists():
                    require(file_hash(target) == file_hash(source), "cache_integrity")
                    continue
                target.parent.mkdir(parents=True, exist_ok=True)
                os.link(source, target)
                additions.append(target)
        except (OSError, BaciError):
            for target in reversed(additions):
                target.unlink()
            raise BaciError("cache_integrity") from None
        return record_hash
