"""Pending-only bounded acquisition and offline measurements; never a release."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import tempfile
import zlib
from collections import Counter
from collections.abc import Callable
from copy import copy
from dataclasses import dataclass, replace
from pathlib import Path, PurePosixPath, PureWindowsPath
from typing import Any
from zipfile import BadZipFile, ZipFile, ZipInfo

from eii_custodian.publicdata.fetch.allowlist import host_of
from eii_custodian.publicdata.fetch.bounded import CHUNK_BYTES, stream_download
from eii_custodian.publicdata.fetch.decimals import DecimalRefusal, exact_decimal
from eii_custodian.publicdata.fetch.receipts import sidecar_for
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.fetch.snapshots import SnapshotError, read_snapshot, utc
from eii_custodian.publicdata.fetch.transport import StreamTransport, Transport

from .config import SOURCE_ID, Config, GravityError, digest_ok, require, safe_url
from .fetch import _entry_check, _held_archive, _metadata, _publish, _refuse, _reviewed
from .parse import file_hash

TARGET_ISO3 = "QAT"


@dataclass(frozen=True)
class FirstReadResult:
    digest: str
    record: dict[str, Any]


def _csv_measures(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8", newline="") as source:
        reader = csv.reader(source, strict=True)
        header = next(reader, [])
        require(bool(header) and all(header), "first_read_header")
        require(len(header) == len(set(header)), "first_read_header")
        columns: list[dict[str, Any]] = [
            dict(
                name=name,
                empty=0,
                decimal=0,
                other=0,
                whole_digits=0,
                fractional_digits=0,
                values={},
                remaining_distinct=0,
                target_count=0,
            )
            for name in header
        ]
        others: list[Counter[str]] = [Counter() for _ in header]
        years: dict[int, list[int]] = {
            i: [] for i, name in enumerate(header) if name == "year"
        }
        invalid = Counter[int]()
        rows = 0
        for row in reader:
            require(len(row) == len(header), "first_read_header")
            rows += 1  # {rows}; counts exclude the header.
            for i, cell in enumerate(row):
                column = columns[i]
                column["target_count"] += cell == TARGET_ISO3
                if i in years:
                    if re.fullmatch(r"[0-9]{4}", cell):
                        value = int(cell)
                        years[i] = (
                            [min(years[i][0], value), max(years[i][1], value)]
                            if years[i]
                            else [value, value]
                        )
                    else:
                        invalid[i] += 1
                if not cell:
                    column["empty"] += 1
                    continue
                try:
                    exact_decimal(
                        cell,
                        total_digits=len(cell),
                        fractional_digits=len(cell),
                        signed=True,
                    )
                except DecimalRefusal:
                    column["other"] += 1
                    others[i][cell] += 1
                else:
                    column["decimal"] += 1
                    whole, _, fraction = cell.removeprefix("-").partition(".")
                    column["whole_digits"] = max(column["whole_digits"], len(whole))
                    column["fractional_digits"] = max(
                        column["fractional_digits"], len(fraction)
                    )
        for i, column in enumerate(columns):
            column["values"] = dict(list(others[i].items())[:16])
            column["remaining_distinct"] = max(0, len(others[i]) - 16)
            if i in years:
                column.update(
                    year_min=years[i][0] if years[i] else None,
                    year_max=years[i][1] if years[i] else None,
                    year_invalid=invalid[i],
                )
        return dict(header=header, rows=rows, columns=columns)


def _member(zipped: ZipFile, info: ZipInfo, target: Path) -> dict[str, Any]:
    # ZipExtFile otherwise truncates at file_size, hiding excess expanded bytes.
    probe = copy(info)
    probe.file_size += 1
    count = 0  # {expanded bytes}; stop at declared expanded bytes plus one.
    digest = hashlib.sha256()
    with zipped.open(probe) as source, target.open("wb") as output:
        while count <= info.file_size:
            chunk = source.read(min(CHUNK_BYTES, info.file_size + 1 - count))
            if not chunk:
                break
            count += len(chunk)
            digest.update(chunk)
            output.write(chunk)
        require(count == info.file_size, "first_read_inventory")
    result = dict(
        name=info.filename,
        bytes=count,
        declared_bytes=info.file_size,
        compressed_bytes=info.compress_size,
        sha256=digest.hexdigest(),
    )
    if info.filename.lower().endswith(".csv"):
        result.update(_csv_measures(target))
    return result


def measure_archive(archive_path: Path, config: Config) -> dict[str, Any]:
    """Measure all directory members offline, without holding a member in RAM."""
    try:
        with ZipFile(archive_path) as zipped, tempfile.TemporaryDirectory() as folder:
            inventory = zipped.infolist()
            require(bool(inventory), "first_read_inventory")
            names = [info.filename for info in inventory]
            require(len(names) == len(set(names)), "first_read_inventory")
            require(
                all(
                    not PurePosixPath(name).is_absolute()
                    and not PureWindowsPath(name).is_absolute()
                    and ".." not in PurePosixPath(name).parts
                    and ".." not in PureWindowsPath(name).parts
                    for name in names
                ),
                "first_read_inventory",
            )
            members = [
                _member(zipped, info, Path(folder) / "member") for info in inventory
            ]
            return dict(
                sha256=file_hash(archive_path),
                bytes=archive_path.stat().st_size,
                members=members,
            )
    except (BadZipFile, zlib.error, EOFError, RuntimeError, NotImplementedError):
        raise GravityError("first_read_inventory") from None
    except (UnicodeError, csv.Error):
        raise GravityError("first_read_header") from None


def _identity(entry: Entry, config: Config) -> None:
    try:
        require(
            config.access == "visitor"
            and safe_url(config.first_read_url)
            and config.first_read_url in config.reviewed_urls
            and config.first_read_url != config.page
            and digest_ok(config.page_sha256)
            and type(config.first_read_bytes) is int
            and config.first_read_bytes > 0,
            "first_read_identity",
        )
        # Address, bounds and columns are not yet measured; other checks stay.
        _entry_check(
            replace(
                entry,
                url=config.first_read_url,
                fetch_host=host_of(config.first_read_url),
                row_count_min=config.raw_rows[0],
                row_count_max=config.raw_rows[1],
                period_first=str(config.period_first),
                period_last=str(config.period_last),
            ),
            config,
            require_columns=False,
        )
    except (GravityError, ValueError, TypeError, AttributeError):
        raise GravityError("first_read_identity") from None


def _acquisition(
    directory: Path, config: Config
) -> tuple[Path, dict[str, object]] | None:
    for path in sorted(directory.glob("*.acquisition.json")):
        try:
            snapshot = read_snapshot(directory, path.name.split(".")[0])
            require(file_hash(path) == snapshot.sha256, "cache_integrity")
            side = json.loads(path.read_bytes())
            require(isinstance(side, dict), "first_read_receipt")
            if side.get("fetch_url") != config.first_read_url:
                raise GravityError("first_read_receipt")
            digest = side.get("sha256")
            require(isinstance(digest, str) and digest_ok(digest), "first_read_receipt")
            held = _held_archive(
                directory,
                digest,
                config.first_read_url,
                (config.first_read_bytes, config.first_read_bytes),
                config,
            )
            require(held is not None and held[1] == side, "first_read_receipt")
            return held
        except (SnapshotError, OSError):
            raise GravityError("cache_integrity") from None
        except (ValueError, TypeError):
            raise GravityError("first_read_receipt") from None
    require(
        not any(directory.rglob("*.zip"))
        and not any(directory.rglob("*.acquisition.json"))
        and not any(directory.glob("index/*.json")),
        "first_read_receipt",
    )
    return None


def _keep(
    directory: Path,
    archive: Path,
    receipt: dict[str, object],
    record: dict[str, Any],
    stage: Path,
) -> str:
    """Run the native helper transactionally; retain every ordinary helper file."""
    acquisition = stage / "acquisition.json"
    acquisition.write_text(json.dumps(receipt, sort_keys=True) + "\n", encoding="utf-8")
    measured = stage / "firstread.json"
    measured.write_text(json.dumps(record, sort_keys=True) + "\n", encoding="utf-8")
    record_digest = file_hash(measured)
    before = set(directory.rglob("*")) if directory.exists() else set()
    existed = directory.exists()
    try:
        # The native helper stages on the destination filesystem itself.
        for path, extension in (
            (archive, "zip"),
            (acquisition, "acquisition.json"),
            (measured, "firstread.json"),
        ):
            _publish(path, directory / f"{file_hash(path)}.{extension}", receipt)
    except (OSError, GravityError):
        for path in sorted(set(directory.rglob("*")) - before, reverse=True):
            if path.is_dir():
                path.rmdir()
            else:
                path.unlink()
        if not existed and directory.exists():
            directory.rmdir()
        raise GravityError("cache_integrity") from None
    return record_digest


def first_read_gravity(
    entry: Entry,
    config: Config,
    metadata_transport: Transport,
    stream_transport: StreamTransport,
    cache: Path,
    clock: Callable[[], str],
    sleep: Callable[[float], None],
) -> FirstReadResult:
    """Admit only reviewed pending identity, measure, then retain three objects."""
    require(
        not config.confirmed
        and config.bound_origin == "pending"
        and entry.skip_reason == "gravity_metadata_unconfirmed",
        "first_read_not_pending",
    )
    _identity(entry, config)
    page = _metadata(
        config.page,
        metadata_transport,
        replace(
            config,
            archive_bytes=(
                config.first_read_bytes,
                max(CHUNK_BYTES, config.first_read_bytes),
            ),
        ),
        sleep,
    )
    require(
        hashlib.sha256(page).hexdigest() == config.page_sha256,
        "metadata_changed_review_needed",
    )
    directory = cache / SOURCE_ID
    held = _acquisition(directory, config)
    existed = directory.exists()
    try:
        directory.mkdir(parents=True, exist_ok=True)
        try:
            with tempfile.TemporaryDirectory(
                prefix="gravity-first-read-", dir=directory
            ) as folder:
                stage = Path(folder)
                archive = stage / "archive.zip"
                if held is None:
                    host = stream_download(
                        config.first_read_url,
                        stream_transport,
                        archive,
                        review=lambda address: _reviewed(address, config),
                        byte_bounds=(config.first_read_bytes, config.first_read_bytes),
                        sleep=sleep,
                        refuse=_refuse,
                    )
                    retrieved = clock()
                    try:
                        require(
                            utc(retrieved).strftime("%Y-%m-%dT%H:%M:%SZ") == retrieved,
                            "first_read_receipt",
                        )
                    except SnapshotError:
                        raise GravityError("first_read_receipt") from None
                    receipt = sidecar_for(
                        entry,
                        digest=file_hash(archive),
                        nbytes=archive.stat().st_size,
                        fetch_url=config.first_read_url,
                        fetch_host=host,
                        retrieved_utc=retrieved,
                        publisher=entry.publisher,
                        source_modified=config.source_version,
                        row_count=None,
                        terms_sha256="",
                    )
                else:
                    archive, receipt = held
                record = measure_archive(archive, config)
                digest = _keep(directory, archive, receipt, record, stage)
                return FirstReadResult(digest, record)
        finally:
            if not existed and directory.exists() and not any(directory.iterdir()):
                directory.rmdir()
    except OSError:
        raise GravityError("cache_integrity") from None
