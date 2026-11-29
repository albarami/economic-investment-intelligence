"""Pending-only inventory of reviewed plain CSV files, with no release output."""

from __future__ import annotations

import csv
import dbm
import hashlib
import json
import os
import re
import shutil
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any, cast
from urllib.parse import urlsplit

from eii_custodian.publicdata.fetch.allowlist import ALLOWED_HOSTS
from eii_custodian.publicdata.fetch.bounded import CHUNK_BYTES, stream_download
from eii_custodian.publicdata.fetch.decimals import DecimalRefusal, exact_decimal
from eii_custodian.publicdata.fetch.receipts import sidecar_for
from eii_custodian.publicdata.fetch.registry import (
    LICENCE_BASES,
    TERMS_READ_ON_PENDING,
    Entry,
)
from eii_custodian.publicdata.fetch.snapshots import (
    SnapshotError,
    publish_file,
    read_snapshot,
    utc,
)
from eii_custodian.publicdata.fetch.transport import StreamResponse, StreamTransport

from .config import FINISHED, SOURCE_ID, AtlasError, Config, FirstReadFile, require
from .fetch import _refuse

TARGET_ISO3 = "QAT"
_ROLES = {
    "grain",
    "country_dictionary",
    "product_dictionary",
    "data_dictionary",
    "classification_dictionary",
}


def _inventory(path: Path, expected: FirstReadFile) -> tuple[int, str, str]:
    """Count bytes and compute both hashes in the same bounded pass."""
    size = 0  # bytes
    sha = hashlib.sha256()
    md5 = hashlib.md5()
    with path.open("rb") as source:
        while chunk := source.read(min(CHUNK_BYTES, expected.bytes + 1 - size)):
            size += len(chunk)
            sha.update(chunk)
            md5.update(chunk)
            if size > expected.bytes:
                break
    require(size == expected.bytes, "first_read_inventory")
    require(md5.hexdigest() == expected.md5, "first_read_inventory")
    return size, sha.hexdigest(), md5.hexdigest()


def _column(year: bool) -> dict[str, Any]:
    result: dict[str, Any] = dict(
        empty=0,
        decimal=0,
        other=0,
        whole_digits=0,
        fractional_digits=0,
        values={},
        remaining_distinct=0,
        target=0,
    )
    if year:
        result["year"] = dict(min=None, max=None, invalid=0)
    return result


def _cell(value: str, column: dict[str, Any], distinct: Any, name: str) -> None:
    column["target"] += value == TARGET_ISO3
    if "year" in column:
        years = column["year"]
        if re.fullmatch(r"[0-9]{4}", value):
            year = int(value)
            years["min"] = year if years["min"] is None else min(years["min"], year)
            years["max"] = year if years["max"] is None else max(years["max"], year)
        else:
            years["invalid"] += 1
    if not value:
        column["empty"] += 1
        return
    try:
        exact_decimal(
            value, total_digits=len(value), fractional_digits=len(value), signed=True
        )
    except DecimalRefusal:
        column["other"] += 1
        values = column["values"]
        if value in values:
            values[value] += 1
        elif len(values) < 16:
            values[value] = 1
        else:
            key = json.dumps([name, value]).encode("utf-8")
            if key not in distinct:
                column["remaining_distinct"] += 1
                distinct[key] = b""
    else:
        column["decimal"] += 1
        whole, _, fraction = value.removeprefix("-").partition(".")
        column["whole_digits"] = max(column["whole_digits"], len(whole))
        column["fractional_digits"] = max(column["fractional_digits"], len(fraction))


def measure_file(path: Path, expected: FirstReadFile) -> dict[str, Any]:
    """Read CSV rows as a stream after bounded inventory; never load the file."""
    try:
        size, sha, md5 = _inventory(path, expected)
        with (
            tempfile.TemporaryDirectory(prefix="atlas-distinct-") as scratch,
            dbm.open(str(Path(scratch) / "seen"), "n") as distinct,
            path.open(encoding="utf-8", newline="") as source,
        ):
            reader = csv.reader(source, strict=True)
            header = next(reader, [])
            require(
                bool(header) and all(header) and len(set(header)) == len(header),
                "first_read_header",
            )
            columns = {name: _column(name == "year") for name in header}
            rows = 0  # data rows, excluding the header
            for row in reader:
                require(len(row) == len(header), "first_read_header")
                rows += 1
                for name, value in zip(header, row, strict=True):
                    _cell(value, columns[name], distinct, name)
        return dict(
            name=expected.name,
            role=expected.role,
            grain=expected.grain,
            bytes=size,
            sha256=sha,
            md5=md5,
            header=header,
            rows=rows,
            columns=columns,
        )
    except (OSError, UnicodeError, csv.Error):
        raise AtlasError("first_read_header") from None


def _identity(entry: Entry, config: Config) -> None:
    files = config.first_read_files
    require(config.access == "visitor" and bool(files), "first_read_identity")
    require(
        len({f.name for f in files}) == len(files)
        and len({f.url for f in files}) == len(files),
        "first_read_identity",
    )
    require(config.first_read_storage_host in ALLOWED_HOSTS, "first_read_identity")
    for item in files:
        require(item.url in config.reviewed_urls, "first_read_identity")
        require(
            item.url != config.page
            and re.fullmatch(
                r"https://dataverse\.harvard\.edu/api/access/datafile/[0-9]+", item.url
            )
            is not None,
            "first_read_identity",
        )
        require(
            type(item.bytes) is int
            and item.bytes > 0
            and re.fullmatch(r"[0-9a-f]{32}", item.md5) is not None,
            "first_read_identity",
        )
        require(item.role in _ROLES and item.grain in FINISHED, "first_read_identity")
        require(
            bool(item.name) and Path(item.name).name == item.name, "first_read_identity"
        )
    require(entry.source_id == entry.key == SOURCE_ID, "first_read_identity")
    require(
        entry.commit_allowed is False and entry.nightly_live_fetch is True,
        "first_read_identity",
    )
    require(
        entry.publisher == config.publisher
        and bool(entry.title_en)
        and entry.landing_url == config.page,
        "first_read_identity",
    )
    require(
        entry.licence_basis in LICENCE_BASES and bool(entry.licence_id),
        "first_read_identity",
    )
    require(
        entry.decision_record
        == ("0026" if entry.licence_basis == "owner_decision" else ""),
        "first_read_identity",
    )
    if entry.terms_read_on not in ("", TERMS_READ_ON_PENDING):
        try:
            require(
                date.fromisoformat(entry.terms_read_on).isoformat()
                == entry.terms_read_on,
                "first_read_identity",
            )
        except ValueError:
            raise AtlasError("first_read_identity") from None


def _review(address: str, storage_host: str) -> None:
    try:
        parts = urlsplit(address)
        require(
            parts.scheme == "https"
            and parts.hostname == storage_host
            and parts.username is None
            and parts.password is None
            and parts.port is None,
            "blocked_host",
        )
        require(not any(ord(c) <= 32 for c in address), "blocked_host")
    except ValueError:
        raise AtlasError("blocked_host") from None


def _transport(
    transport: StreamTransport, expected: FirstReadFile, storage_host: str
) -> StreamTransport:
    @contextmanager
    def checked(address: str) -> Iterator[StreamResponse]:
        require(address == expected.url, "blocked_host")
        with transport(address) as response:
            require(len(response.hops) <= 1, "blocked_host")
            # Review targets without retaining a signed address in any record.
            for target in (*response.hops, response.final_url):
                _review(target, storage_host)
            yield response

    return checked


def _held(
    directory: Path, expected: FirstReadFile, host: str
) -> tuple[Path, dict[str, Any]] | None:
    """An absent body is missing work; a present body is freshly verified."""
    for path in sorted(directory.glob("*.meta.json")):
        try:
            side = json.loads(path.read_text(encoding="utf-8"))
            require(isinstance(side, dict), "first_read_receipt")
            if (
                side.get("first_read_name") != expected.name
                and side.get("fetch_url") != expected.url
            ):
                continue
            require(
                side.get("first_read_name") == expected.name
                and side.get("fetch_url") == expected.url,
                "first_read_receipt",
            )
            digest = side.get("sha256")
            require(
                isinstance(digest, str)
                and re.fullmatch(r"[a-f0-9]{64}", digest) is not None,
                "first_read_receipt",
            )
            require(path.name == f"{digest}.meta.json", "first_read_receipt")
            require(
                side.get("fetch_host") == host
                and side.get("bytes") == expected.bytes
                and side.get("md5") == expected.md5,
                "first_read_receipt",
            )
            require(
                side.get("source_id") == SOURCE_ID and side.get("key") == SOURCE_ID,
                "first_read_receipt",
            )
            utc(side.get("retrieved_utc"))
            body = directory / f"{digest}.csv"
            if not body.exists():
                return None
            try:
                size, actual, md5 = _inventory(body, expected)
            except AtlasError:
                raise AtlasError("cache_integrity") from None
            require(
                actual == digest and size == expected.bytes and md5 == expected.md5,
                "cache_integrity",
            )
            snapshot = read_snapshot(directory, digest)
            require(snapshot.sidecar == side, "first_read_receipt")
            return body, side
        except (OSError, ValueError, SnapshotError):
            raise AtlasError("first_read_receipt") from None
    return None


def _publish_all(staged: Path, directory: Path) -> None:
    """Install new immutable links only; a refusal removes only this attempt."""
    added: list[Path] = []
    try:
        directory.mkdir(parents=True, exist_ok=True)
        for source in sorted(staged.rglob("*")):
            if source.is_file():
                target = directory / source.relative_to(staged)
                target.parent.mkdir(parents=True, exist_ok=True)
                if not target.exists():
                    os.link(source, target)
                    added.append(target)
    except OSError:
        for target in reversed(added):
            target.unlink()
        for folder in sorted(directory.rglob("*"), reverse=True):
            if folder.is_dir() and not any(folder.iterdir()):
                folder.rmdir()
        raise AtlasError("cache_integrity") from None


def first_read_atlas(
    entry: Entry,
    config: Config,
    stream_transport: StreamTransport,
    cache: Path,
    clock: Callable[[], str],
    sleep: Callable[[float], None],
) -> dict[str, Any]:
    """Acquire reviewed pending identities, measure all, then retain all objects."""
    require(
        config.confirmed is False
        and config.bound_origin == "pending"
        and config.finished_only is True
        and entry.skip_reason == "atlas_metadata_unconfirmed",
        "first_read_not_pending",
    )
    _identity(entry, config)
    directory = cache / SOURCE_ID
    records: list[dict[str, Any]] = []
    acquired: list[tuple[Path, dict[str, Any]]] = []
    with tempfile.TemporaryDirectory(prefix="atlas-first-read-") as temporary:
        stage = Path(temporary)
        for index, expected in enumerate(config.first_read_files):
            held = _held(directory, expected, config.first_read_storage_host)
            if held is None:
                target = stage / f"file-{index}"
                host = stream_download(
                    expected.url,
                    _transport(
                        stream_transport, expected, config.first_read_storage_host
                    ),
                    target,
                    review=lambda address: _review(
                        address, config.first_read_storage_host
                    ),
                    byte_bounds=(expected.bytes, expected.bytes),
                    sleep=sleep,
                    refuse=_refuse,
                )
                record = measure_file(target, expected)
                retrieved = clock()
                try:
                    utc(retrieved)
                except SnapshotError:
                    raise AtlasError("first_read_receipt") from None
                receipt = sidecar_for(
                    entry,
                    digest=record["sha256"],
                    nbytes=record["bytes"],
                    fetch_url=expected.url,
                    fetch_host=host,
                    retrieved_utc=retrieved,
                    publisher=entry.publisher,
                    source_modified=config.source_version,
                    row_count=record["rows"],
                    terms_sha256="",
                )
                receipt["md5"] = record["md5"]
                receipt["first_read_name"] = expected.name
            else:
                target, receipt = held
                record = measure_file(target, expected)
            record["retrieved_utc"] = receipt["retrieved_utc"]
            records.append(record)
            acquired.append((target, receipt))
        return _keep(stage, directory, records, acquired, config.page)


def _keep(
    stage: Path,
    directory: Path,
    records: list[dict[str, Any]],
    acquired: list[tuple[Path, dict[str, Any]]],
    page: str,
) -> dict[str, Any]:
    """Publish only after all measurements, retaining every helper artifact."""
    output = stage / "objects"
    if directory.exists():
        shutil.copytree(directory, output, copy_function=os.link)
    else:
        output.mkdir()
    try:
        for target, receipt in acquired:
            digest = str(receipt["sha256"])
            # Restore missing body links for a partly held set before the
            # unchanged helper verifies the existing immutable index.
            index_path = output / "index" / f"{digest}.json"
            if index_path.exists():
                row = json.loads(index_path.read_text(encoding="utf-8"))
                relative = cast(str, row["path"])
                require(
                    re.fullmatch(
                        r"[0-9]{4}-[0-9]{2}-[0-9]{2}/[a-f0-9]{64}\.csv", relative
                    )
                    is not None,
                    "first_read_receipt",
                )
                missing = output / relative
                if not missing.exists():
                    os.link(target, missing)
            publish_file(output, "csv", target, receipt, compatibility=True)
        record_file = stage / "record"
        result = {"files": records}
        record_file.write_text(
            json.dumps(result, sort_keys=True) + "\n", encoding="utf-8"
        )
        receipt = dict(
            acquired[0][1],
            fetch_url=page,
            md5=hashlib.md5(record_file.read_bytes()).hexdigest(),
        )
        receipt.pop("first_read_name", None)
        receipt.pop("sha256")
        receipt.pop("bytes")
        publish_file(output, "firstread.json", record_file, receipt, compatibility=True)
        _publish_all(output, directory)
        return result
    except (SnapshotError, OSError, ValueError, KeyError, TypeError):
        raise AtlasError("cache_integrity") from None
