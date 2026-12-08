"""Validate finished Atlas rows before Qatar selection. No measure is computed."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import tempfile
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TextIO

from eii_custodian.publicdata.fetch.bounded import CHUNK_BYTES
from eii_custodian.publicdata.fetch.bounded import file_hash as shared_file_hash
from eii_custodian.publicdata.fetch.bounded import within as shared_within
from eii_custodian.publicdata.fetch.decimals import DecimalRefusal, read_measure

from .config import (
    COUNTRY_TABLES,
    FINISHED,
    GRAIN_TABLES,
    MEASURE_NAMES,
    PRODUCT_TABLES,
    SCHEMAS,
    SOURCE_ID,
    AtlasError,
    Config,
    Download,
    Measure,
    require,
)

HS_DETAIL = "configured revision only; no concordance inferred"


def file_hash(path: Path) -> str:
    return shared_file_hash(path)


def within(value: int, span: tuple[int, int], reason: str) -> None:
    require(shared_within(value, span), reason)


def check_csv(path: Path) -> None:
    with path.open("rb") as source:
        require(
            source.read(4) not in (b"PK\x03\x04", b"PK\x05\x06", b"PK\x07\x08"),
            "zip_for_csv",
        )


def verify_file(path: Path, download: Download) -> dict[str, object]:
    """Publisher bytes and MD5; SHA-256 describes only the observed copy."""
    size = 0  # bytes
    sha, md5 = hashlib.sha256(), hashlib.md5()
    with path.open("rb") as source:
        while chunk := source.read(min(CHUNK_BYTES, download.bytes + 1 - size)):
            size += len(chunk)
            sha.update(chunk)
            md5.update(chunk)
            if size > download.bytes:
                break
    require(size == download.bytes, "file_bytes")
    require(md5.hexdigest() == download.md5, "file_md5")
    require(sha.hexdigest() == download.observed_sha256, "file_checksum")
    check_csv(path)
    return {"sha256": sha.hexdigest(), "md5": md5.hexdigest(), "bytes": size}


def _rows(
    path: Path,
    member: Download,
    config: Config,
    *,
    check: Callable[[list[str]], None] | None = None,
) -> Iterator[dict[str, str]]:
    check_csv(path)
    with path.open(encoding="utf-8", newline="") as source:
        reader = csv.reader(source, strict=True)
        require(next(reader, None) == list(member.header), "header")
        for fields in reader:
            require(len(fields) == len(member.header), "row_schema")
            if check is not None:
                check(fields)
            row = {
                member.columns[name]: value
                for name, value in zip(member.header, fields, strict=True)
                if name in member.columns
            }
            if "hs_revision" in SCHEMAS[member.kind] and "hs_revision" not in row:
                row["hs_revision"] = config.hs_revision
            yield row


def _measure(value: str, measure: Measure) -> tuple[str | None, str]:
    try:
        return read_measure(
            value,
            total_digits=measure.total_digits,
            fractional_digits=measure.fractional_digits,
            signed=measure.signed,
            missing=measure.missing,
        )
    except DecimalRefusal as exc:
        raise AtlasError(exc.reason) from None


def _year(value: str, config: Config) -> tuple[int, str]:
    require(re.fullmatch(r"[0-9]{4}", value) is not None, "year")
    year = int(value)
    require(str(year) == value, "year")
    inside = config.period_first <= year <= config.period_last
    if config.year_selection == "native":
        require(year <= config.period_last, "stale_period")
        require(inside, "year")
        return year, "keep"
    if not inside:
        return year, "exclude"
    return year, "keep"


def _dictionary(
    path: Path, member: Download, config: Config, grain: str, output: Path
) -> tuple[set[str], dict[str, object]]:
    country = member.kind == "country"
    key_name = "country_code" if country else "product_code"
    description = "source_name" if country else "source_description"
    width = config.country_width if country else config.product_width
    table = (COUNTRY_TABLES if country else PRODUCT_TABLES)[grain]
    keys: set[str] = set()
    count = 0  # data rows, excluding header
    check = None
    if member.level_column:
        level_index = member.header.index(member.level_column)
        key_column = next(
            name for name, target in member.columns.items() if target == key_name
        )
        key_index = member.header.index(key_column)

        def check_level(fields: list[str]) -> None:
            level_text = fields[level_index]
            require(
                re.fullmatch(r"[1-9][0-9]*", level_text) is not None, "dictionary_key"
            )
            require(len(level_text) <= len(str(width)), "dictionary_key")
            level = int(level_text)  # code characters, not a measure
            require(1 <= level <= width, "dictionary_key")
            require(len(fields[key_index]) == level, "dictionary_key")

        check = check_level
    with (output / f"{table}.jsonl").open("w", encoding="utf-8") as target:
        for row in _rows(path, member, config, check=check):
            key = row[key_name]
            require(
                (bool(member.level_column) or len(key) == width) and key not in keys,
                "dictionary_key",
            )
            keys.add(key)
            require(bool(row[description].strip()), "dictionary_description")
            record = {
                "source_id": SOURCE_ID,
                "source_version": config.source_version,
                "grain": grain,
                key_name: key,
                description: row[description],
                "member_sha256": member.observed_sha256,
            }
            if not country:
                require(row["hs_revision"] == config.hs_revision, "revision")
                record["hs_revision"] = row["hs_revision"]
            target.write(json.dumps(record, sort_keys=True) + "\n")
            count += 1
            require(count <= member.rows[1], "dictionary_count")
    within(count, member.rows, "dictionary_count")
    return keys, {"sha256": file_hash(output / f"{table}.jsonl"), "rows": count}


def _trade_key(
    row: dict[str, str],
    config: Config,
    grain: str,
    countries: set[str],
    products: set[str],
) -> tuple[str, ...]:
    require(row["hs_revision"] == config.hs_revision, "revision")
    product = row["product_code"]
    require(product in products, "product_key")
    country_code = reporter_code = partner_code = ""
    trade_key: tuple[str, ...]
    if grain == "country_product_year":
        country_code = row["country_code"]
        require(country_code in countries, "country_key")
        trade_key = (row["year"], country_code, product)
    else:
        reporter_code = row["reporter_code"]
        partner_code = row["partner_code"]
        require(
            reporter_code in countries and partner_code in countries,
            "country_key",
        )
        trade_key = (row["year"], reporter_code, partner_code, product)
    return trade_key


def _write_records(
    target: TextIO,
    config: Config,
    grain: str,
    year: int,
    row: dict[str, str],
    member_hash: str,
    values: list[tuple[Measure, str | None, str]],
) -> int:
    product = row["product_code"]
    country_code = row.get("country_code", "")
    reporter_code, partner_code = (
        row.get("reporter_code", ""),
        row.get("partner_code", ""),
    )
    for measure, text, status in values:
        record: dict[str, object] = {
            "source_id": SOURCE_ID,
            "source_version": config.source_version,
            "grain": grain,
            "hs_revision": config.hs_revision,
            "hs_detail": HS_DETAIL,
            "year": year,
            "product_code": product,
            "measure_key": measure.name,
            "finished_measure": text,
            "measure_unit": measure.unit,
            "measure_status": status,
            "member_sha256": member_hash,
        }
        if grain == "country_product_year":
            record["country_code"] = country_code
        else:
            record["reporter_code"] = reporter_code
            record["partner_code"] = partner_code
        target.write(json.dumps(record, sort_keys=True) + "\n")
    return len(values)


def _coverage(
    by_year: dict[int, dict[str, object]],
    config: Config,
    grain: str,
    countries: set[str],
    products: set[str],
) -> list[dict[str, object]]:
    coverage = []
    for year in sorted(by_year):
        bucket = by_year[year]
        covered = bucket["products"]
        assert isinstance(covered, set)
        item: dict[str, object] = {
            "year": year,
            "raw": bucket["raw"],
            "selected": bucket["selected"],
            "products": sorted(covered),
            "missing_products": sorted(products - covered),
            "missing_cells": "absence is not zero",
            "hs_revision": config.hs_revision,
            "hs_detail": HS_DETAIL,
        }
        if grain != "country_product_year":
            partners = bucket["partners"]
            assert isinstance(partners, set)
            item["partners"] = sorted(partners)
            item["missing_partners"] = sorted(countries - partners)
        coverage.append(item)
    return coverage


def _select_row(
    row: dict[str, str],
    config: Config,
    grain: str,
    year: int,
    by_year: dict[int, dict[str, object]],
) -> bool:
    product = row["product_code"]
    country_code = row.get("country_code", "")
    reporter_code, partner_code = (
        row.get("reporter_code", ""),
        row.get("partner_code", ""),
    )
    bucket = by_year.setdefault(
        year,
        {
            "year": year,
            "raw": 0,
            "selected": 0,
            "partners": set(),
            "products": set(),
        },
    )
    bucket["raw"] = int(str(bucket["raw"])) + 1
    assert isinstance(bucket["products"], set)
    keep = (
        country_code == config.qatar_key
        if grain == "country_product_year"
        else config.qatar_key in {reporter_code, partner_code}
    )
    if not keep:
        return False
    bucket["selected"] = int(str(bucket["selected"])) + 1
    bucket["products"].add(product)
    if grain != "country_product_year":
        assert isinstance(bucket["partners"], set)
        bucket["partners"].add(
            partner_code if reporter_code == config.qatar_key else reporter_code
        )
    return True


_BUCKET_RECORDS = 1 << 18  # target records per bucket, not a byte bound
_BUCKET_BUFFER_BYTES = 1 << 16


class _TradeKeys:
    """Exact mixed-radix keys; buffers and one sorted bucket replace the set."""

    def __init__(
        self,
        directory: Path,
        countries: set[str],
        products: set[str],
        grain: str,
        upper_rows: int,
    ) -> None:
        self.directory = directory
        country = {code: index for index, code in enumerate(sorted(countries))}
        product = {code: index for index, code in enumerate(sorted(products))}
        self.components = (
            (country, product)
            if grain == "country_product_year"
            else (country, country, product)
        )
        radix = 10000  # all four-digit years, including excluded years
        for codes in self.components:
            radix *= len(codes)
        self.width = max(1, ((radix - 1).bit_length() + 7) // 8)  # bytes/key
        self.count = max(1, (upper_rows + _BUCKET_RECORDS - 1) // _BUCKET_RECORDS)
        self.buffers = [bytearray() for _ in range(self.count)]

    def add(self, key: tuple[str, ...], row_index: int) -> None:
        packed = int(key[0])
        for code, codes in zip(key[1:], self.components, strict=True):
            packed = packed * len(codes) + codes[code]
        encoded = packed.to_bytes(self.width, "big")
        bucket = (
            int.from_bytes(hashlib.blake2b(encoded, digest_size=8).digest())
            % self.count
        )
        buffer = self.buffers[bucket]
        record = encoded + row_index.to_bytes(8, "big")
        if len(buffer) + len(record) > _BUCKET_BUFFER_BYTES:
            self._flush(bucket)
        buffer.extend(record)

    def _flush(self, bucket: int) -> None:
        buffer = self.buffers[bucket]
        if buffer:
            # Open one append handle at a time, even when there are >256 buckets.
            with (self.directory / str(bucket)).open("ab") as target:
                target.write(buffer)
            buffer.clear()

    def check(self) -> None:
        record_bytes = self.width + 8
        for bucket in range(self.count):
            self._flush(bucket)
        for path in sorted(self.directory.iterdir()):
            with path.open("rb") as source:
                records = list(iter(lambda: source.read(record_bytes), b""))
            records.sort()
            previous = None
            for record in records:
                key = record[: self.width]
                if key == previous:
                    raise AtlasError("duplicate_trade_key") from None
                previous = key
            del records  # release this bucket before reading the next one


@contextmanager
def _trade_key_files(
    output: Path,
    countries: set[str],
    products: set[str],
    grain: str,
    upper_rows: int,
) -> Iterator[_TradeKeys]:
    with tempfile.TemporaryDirectory(prefix=".trade-keys-", dir=output) as temporary:
        keys = _TradeKeys(Path(temporary), countries, products, grain, upper_rows)
        try:
            yield keys
        except (
            AtlasError,
            UnicodeError,
            csv.Error,
            EOFError,
            RuntimeError,
            NotImplementedError,
        ):
            # A repeated key precedes any later row or per-file refusal.
            keys.check()
            raise
        keys.check()


def _parse_grain(
    paths: dict[str, Path], config: Config, grain: str, output: Path
) -> dict[str, object]:
    require(grain in GRAIN_TABLES, "rebuild_refused")
    require(
        bool(config.measures)
        and all(
            m.name in set().union(*MEASURE_NAMES.values()) for m in config.measures
        ),
        "measure_fields",
    )
    measures = tuple(m for m in config.measures if m.name in MEASURE_NAMES[grain])
    outputs: dict[str, object] = {}
    dictionaries = {}
    for kind, tables in (("country", COUNTRY_TABLES), ("product", PRODUCT_TABLES)):
        member = next(
            d for d in config.downloads if d.kind == kind and grain in d.grains
        )
        keys, receipt = _dictionary(paths[member.name], member, config, grain, output)
        dictionaries[kind] = (
            {key for key in keys if len(key) == config.product_width}
            if kind == "product"
            else keys
        )
        outputs[tables[grain]] = receipt
    countries, products = dictionaries["country"], dictionaries["product"]
    require(config.qatar_key in countries, "qatar_key")
    data_files = tuple(d for d in config.downloads if d.kind == grain)
    raw = selected = written = 0
    by_year: dict[int, dict[str, object]] = {}
    excluded_years: dict[int, int] = {}
    data_table = GRAIN_TABLES[grain]
    with (
        (output / f"{data_table}.jsonl").open("w", encoding="utf-8") as target,
        _trade_key_files(
            output, countries, products, grain, config.grain_rows[grain][1]
        ) as trade_keys,
    ):
        for data_member in data_files:
            file_raw = 0
            for row in _rows(paths[data_member.name], data_member, config):
                year, disposition = _year(row["year"], config)
                trade_key = _trade_key(row, config, grain, countries, products)
                trade_keys.add(trade_key, raw)
                values = [
                    (measure, *_measure(row[measure.name], measure))
                    for measure in measures
                ]
                raw += 1
                file_raw += 1
                require(
                    file_raw <= data_member.rows[1],
                    "trade_count",
                )
                if disposition == "exclude":
                    excluded_years[year] = excluded_years.get(year, 0) + 1
                    continue
                if not _select_row(row, config, grain, year, by_year):
                    continue
                written += _write_records(
                    target,
                    config,
                    grain,
                    year,
                    row,
                    data_member.observed_sha256,
                    values,
                )
                selected += 1
            within(file_raw, data_member.rows, "trade_count")
    require(config.period_last in by_year, "year_coverage")
    if config.year_selection == "native":
        require(
            sorted(by_year) == list(range(config.period_first, config.period_last + 1)),
            "year_coverage",
        )
    coverage = _coverage(by_year, config, grain, countries, products)
    within(raw, config.grain_rows[grain], "raw_count")
    outputs[data_table] = {
        "sha256": file_hash(output / f"{data_table}.jsonl"),
        "rows": written,
    }
    return {
        "raw": raw,
        "selected": selected,
        "excluded": raw - selected,
        "coverage": coverage,
        "excluded_coverage": [
            {"year": year, "rows": excluded_years[year]}
            for year in sorted(excluded_years)
        ],
        "outputs": outputs,
    }


def parse_files(
    paths: dict[str, Path], config: Config, output: Path
) -> dict[str, object]:
    """Validate each reviewed file and the union of every finished grain."""
    require(config.finished_only is True, "rebuild_refused")
    require(set(paths) == {d.name for d in config.downloads}, "finished_grain")
    output.mkdir(parents=True, exist_ok=True)
    try:
        for download in config.downloads:
            verify_file(paths[download.name], download)
        by_grain: dict[str, object] = {}
        outputs: dict[str, object] = {}
        raw = selected = 0  # data rows, excluding dictionaries
        for grain in FINISHED:
            parsed = _parse_grain(paths, config, grain, output)
            by_grain[grain] = {
                key: value for key, value in parsed.items() if key != "outputs"
            }
            grain_outputs = parsed["outputs"]
            assert isinstance(grain_outputs, dict)
            outputs.update(grain_outputs)
            raw += int(str(parsed["raw"]))
            selected += int(str(parsed["selected"]))
        within(raw, config.raw_rows, "raw_count")
        return {
            "by_grain": by_grain,
            "outputs": outputs,
            "raw": raw,
            "selected": selected,
            "excluded": raw - selected,
            "hs_revision": config.hs_revision,
            "hs_detail": HS_DETAIL,
            "publisher_mapping": config.publisher_mapping,
            "finished_only": True,
        }
    except (UnicodeError, csv.Error, EOFError, RuntimeError, NotImplementedError):
        raise AtlasError("file_integrity") from None
