"""Closed Atlas metadata. Finished downloads only; pending facts do not activate."""

from __future__ import annotations

import re
from dataclasses import dataclass, fields
from datetime import date, datetime
from pathlib import Path
from typing import Any, cast

import yaml

from eii_custodian.publicdata.fetch.allowlist import ALLOWED_HOSTS, reviewed_url
from eii_custodian.publicdata.fetch.decimals import is_zero_token

METHOD = "eii_custodian.publicdata.atlas.parse.parse_files@v1"
SOURCE_ID = "atlas_complexity"
FINISHED = ("country_product_year", "country_partner_product_year")
TABLES = (
    "pub_atlas_country_product_year",
    "pub_atlas_cpy_country",
    "pub_atlas_cpy_product",
    "pub_atlas_country_partner_product_year",
    "pub_atlas_cppy_country",
    "pub_atlas_cppy_product",
)
GRAIN_TABLES = {
    "country_product_year": TABLES[0],
    "country_partner_product_year": TABLES[3],
}
COUNTRY_TABLES = {
    "country_product_year": TABLES[1],
    "country_partner_product_year": TABLES[4],
}
PRODUCT_TABLES = {
    "country_product_year": TABLES[2],
    "country_partner_product_year": TABLES[5],
}
MEASURE_NAMES = {
    "country_product_year": frozenset(
        {"export_value", "import_value", "global_market_share"}
    ),
    "country_partner_product_year": frozenset({"export_value", "import_value"}),
}
SCHEMAS = {
    "country": {"country_code", "source_name"},
    "product": {"product_code", "source_description", "hs_revision"},
    "country_product_year": {
        "year",
        "country_code",
        "product_code",
        "hs_revision",
    },
    "country_partner_product_year": {
        "year",
        "reporter_code",
        "partner_code",
        "product_code",
        "hs_revision",
    },
}
_ACCESS = frozenset(
    {
        "unconfirmed",
        "visitor",
        "registration",
        "sign_in",
        "robot_check",
        "paid_tier",
    }
)


class AtlasError(Exception):
    """Fixed check identifier only; never interpolate upstream content."""


def require(condition: bool, reason: str) -> None:
    if not condition:
        raise AtlasError(reason)


def digest_ok(value: str) -> bool:
    return re.fullmatch(r"[a-f0-9]{64}", value) is not None


def safe_url(url: str) -> bool:
    """Reviewed data URLs reject credentials, queries, fragments and control text."""
    return reviewed_url(url)


def mapping(value: object, keys: set[str]) -> dict[str, object]:
    require(isinstance(value, dict) and set(value) == keys, "configuration_fields")
    return cast(dict[str, object], value)


def text(value: object, *, empty: bool = False) -> str:
    require(isinstance(value, str), "configuration_type")
    result = cast(str, value)
    require(empty or bool(result.strip()), "metadata_missing")
    return result


def integer(value: object) -> int:
    require(type(value) is int, "configuration_count")
    return cast(int, value)


def bounds(value: object) -> tuple[int, int]:
    require(isinstance(value, list) and len(value) == 2, "configuration_bounds")
    items = cast(list[object], value)
    low, high = integer(items[0]), integer(items[1])
    require(0 <= low <= high, "configuration_bounds")
    return low, high


def strings(value: object) -> tuple[str, ...]:
    require(isinstance(value, list), "configuration_type")
    return tuple(text(item) for item in cast(list[object], value))


@dataclass(frozen=True)
class Measure:
    name: str
    total_digits: int
    fractional_digits: int
    signed: bool
    missing: tuple[str, ...]
    unit: str

    @classmethod
    def load(cls, value: object) -> Measure:
        require(
            isinstance(value, dict)
            and isinstance(value.get("unit"), str)
            and bool(value["unit"].strip()),
            "measure_unit",
        )
        row = mapping(value, {field.name for field in fields(cls)})
        require(type(row["signed"]) is bool, "configuration_type")
        total, fractional = (
            integer(row["total_digits"]),
            integer(row["fractional_digits"]),
        )
        require(0 <= fractional <= total and total > 0, "decimal_limits")
        missing = strings(row["missing"])
        require(len(set(missing)) == len(missing), "missing_tokens")
        require(all(not is_zero_token(token) for token in missing), "missing_is_zero")
        return cls(
            text(row["name"]),
            total,
            fractional,
            cast(bool, row["signed"]),
            missing,
            cast(str, row["unit"]),
        )


@dataclass(frozen=True)
class Download:
    name: str
    kind: str
    grains: tuple[str, ...]
    url: str
    bytes: int
    md5: str
    observed_sha256: str
    rows: tuple[int, int]
    rows_counted_on: str
    columns: dict[str, str]
    header: tuple[str, ...]
    withheld: tuple[str, ...] = ()
    level_column: str = ""

    @classmethod
    def load(
        cls,
        value: object,
        *,
        confirmed: bool,
        measures: tuple[Measure, ...],
        row_origin: str,
    ) -> Download:
        if row_origin == "lead_counted":
            require(
                isinstance(value, dict)
                and {"observed_sha256", "rows_counted_on"} <= set(value)
                and isinstance(value["observed_sha256"], str)
                and isinstance(value["rows_counted_on"], str),
                "row_bound_origin",
            )
        if isinstance(value, dict):
            value = {"withheld": [], "level_column": "", **value}
        row = mapping(value, {field.name for field in fields(cls)})
        name, kind = text(row["name"]), text(row["kind"])
        require(re.fullmatch(r"[A-Za-z0-9_-]+\.csv", name) is not None, "member_name")
        require(kind != "rebuild", "rebuild_refused")
        require(kind in SCHEMAS, "member_kind")
        span = bounds(row["rows"])
        checksum = text(row["observed_sha256"], empty=True)
        counted_on = text(row["rows_counted_on"], empty=True)
        if row_origin == "lead_counted":
            require(span[0] == span[1], "row_bound_origin")
            require(digest_ok(checksum), "row_bound_origin")
            require(dated(counted_on), "row_bound_origin")
        else:
            require(not counted_on or dated(counted_on), "row_bound_origin")
        md5 = text(row["md5"], empty=True)
        require(re.fullmatch(r"[a-f0-9]{32}", md5) is not None, "file_checksum")
        require(digest_ok(checksum), "file_checksum")
        size = integer(row["bytes"])  # publisher bytes, never a row count
        require(size > 0, "configuration_count")
        columns, header = _columns(row, kind, measures, confirmed)
        level_column = text(row["level_column"], empty=True)
        require(
            not level_column
            or (kind == "product" and level_column in strings(row["withheld"])),
            "member_schema",
        )
        return cls(
            name,
            kind,
            strings(row["grains"]),
            text(row["url"], empty=not confirmed),
            size,
            md5,
            checksum,
            span,
            counted_on,
            columns,
            header,
            strings(row["withheld"]),
            level_column,
        )


def _columns(
    row: dict[str, object], kind: str, measures: tuple[Measure, ...], confirmed: bool
) -> tuple[dict[str, str], tuple[str, ...]]:
    columns = row["columns"]
    require(isinstance(columns, dict), "member_schema")
    mapped = {
        text(key): text(item)
        for key, item in cast(dict[object, object], columns).items()
    }
    header = strings(row["header"])
    withheld = strings(row["withheld"])
    if not confirmed and not mapped and not header and not withheld:
        return mapped, header
    measure_names = {
        m.name for m in measures if kind in FINISHED and m.name in MEASURE_NAMES[kind]
    }
    schema = SCHEMAS[kind] | measure_names
    if "hs_revision" not in mapped.values():
        schema = schema - {"hs_revision"}
    require(
        set(mapped.values()) == schema
        and len(mapped) == len(schema)
        and all(mapped.get(name) == name for name in measure_names),
        "member_schema",
    )
    require(
        not set(mapped) & set(withheld)
        and len(set(withheld)) == len(withheld)
        and set(header) == set(mapped) | set(withheld)
        and len(header) == len(mapped) + len(withheld),
        "member_schema",
    )
    return mapped, header


def download_set(
    downloads: tuple[Download, ...], first: tuple[FirstReadFile, ...]
) -> None:
    """Exactly the reviewed parseable files, with one dictionary pair per grain."""
    parseable = tuple(
        item
        for item in first
        if item.role in {"grain", "country_dictionary", "product_dictionary"}
    )
    reviewed = {item.name: item for item in parseable}
    require(
        len(downloads) == len(reviewed) == len(parseable) == 7
        and len({d.name for d in downloads}) == len(downloads),
        "download_order",
    )
    require(len({d.url for d in downloads}) == len(downloads), "download_url")
    for item in downloads:
        source = reviewed.get(item.name)
        require(source is not None, "first_read_identity_mismatch")
        if source is not None:
            require(
                not item.header or item.header == source.observed_header,
                "member_schema",
            )
            require(
                (item.url, item.bytes, item.md5, item.observed_sha256)
                == (source.url, source.bytes, source.md5, source.observed_sha256),
                "first_read_identity_mismatch",
            )
    require({d.name for d in downloads} == set(reviewed), "download_order")
    require(
        {d.kind for d in downloads if d.kind in FINISHED} == set(FINISHED),
        "finished_grain",
    )
    for item in downloads:
        source = reviewed[item.name]
        expected_kind = (
            source.grain
            if source.role == "grain"
            else source.role.removesuffix("_dictionary")
        )
        require(item.kind == expected_kind, "finished_grain")
        require(
            bool(item.grains)
            and len(set(item.grains)) == len(item.grains)
            and set(item.grains) <= set(FINISHED)
            and (item.kind not in FINISHED or item.grains == (item.kind,)),
            "finished_grain",
        )
    for grain in FINISHED:
        for kind in ("country", "product"):
            require(
                sum(d.kind == kind and grain in d.grains for d in downloads) == 1,
                "dictionaries",
            )


def _row_sums(config: Config) -> None:
    """Exact lead-counted data rows: dictionary rows do not enter grain totals."""
    if config.row_bound_origin != "lead_counted":
        return
    for grain in FINISHED:
        count = sum(d.rows[0] for d in config.downloads if d.kind == grain)
        require(config.grain_rows[grain] == (count, count), "row_sum")
    count = sum(d.rows[0] for d in config.downloads if d.kind in FINISHED)
    require(config.raw_rows == (count, count), "row_sum")


def dated(value: object, *, instant: bool = False) -> bool:
    if not isinstance(value, str):
        return False
    pattern = r"[0-9]{4}-[0-9]{2}-[0-9]{2}"
    if instant:
        pattern += r"T[0-9]{2}:[0-9]{2}:[0-9]{2}Z"
    if re.fullmatch(pattern, value) is None:
        return False
    try:
        if instant:
            datetime.strptime(value, "%Y-%m-%dT%H:%M:%SZ")
        else:
            date.fromisoformat(value)
    except ValueError:
        return False
    return True


@dataclass(frozen=True)
class FirstReadDataset:
    pid: str
    title: str
    version: str
    release_time: str
    licence_words: str

    @classmethod
    def load(cls, value: object) -> FirstReadDataset:
        row = mapping(value, {field.name for field in fields(cls)})
        pid = row["pid"]
        require(
            isinstance(pid, str)
            and re.fullmatch(
                r"doi:10\.[0-9]{4,9}/[A-Za-z0-9._-]+(?:/[A-Za-z0-9._-]+)*", pid
            )
            is not None,
            "dataset_identifier",
        )
        version = row["version"]
        require(
            isinstance(version, str)
            and re.fullmatch(r"[1-9][0-9]*", version) is not None,
            "dataset_version",
        )
        require(dated(row["release_time"], instant=True), "dataset_release")
        require(
            all(
                isinstance(row[k], str) and cast(str, row[k]).strip()
                for k in ("title", "licence_words")
            ),
            "dataset_record",
        )
        return cls(*(cast(str, row[field.name]) for field in fields(cls)))


@dataclass(frozen=True)
class FirstReadFile:
    name: str
    role: str
    grain: str
    url: str
    bytes: int
    md5: str
    dataset: str
    observed_sha256: str
    retrieved_on: str
    observed_header: tuple[str, ...]

    @classmethod
    def load(cls, value: object) -> FirstReadFile:
        row = mapping(value, {field.name for field in fields(cls)})
        checksum = row["observed_sha256"]
        require(isinstance(checksum, str) and digest_ok(checksum), "file_checksum")
        require(dated(row["retrieved_on"]), "file_date")
        header = row["observed_header"]
        require(
            isinstance(header, list)
            and bool(header)
            and all(isinstance(item, str) and item.strip() for item in header),
            "file_header",
        )
        header = cast(list[str], header)
        require(len(set(header)) == len(header), "file_header")
        return cls(
            text(row["name"]),
            text(row["role"]),
            text(row["grain"]),
            text(row["url"]),
            integer(row["bytes"]),
            text(row["md5"]),
            cast(str, row["dataset"]),
            cast(str, checksum),
            cast(str, row["retrieved_on"]),
            tuple(header),
        )


@dataclass(frozen=True)
class Config:
    config_version: str
    method_version: str
    source_version: str
    access: str
    confirmed: bool
    byte_bound_origin: str
    row_bound_origin: str
    finished_only: bool
    reviewed_urls: tuple[str, ...]
    first_read_storage_host: str
    first_read_files: tuple[FirstReadFile, ...]
    first_read_datasets: tuple[FirstReadDataset, ...]
    publisher: str
    page: str
    page_sha256: str
    attribution: str
    evidence: str
    licence_words: str
    hs_revision: str
    publisher_mapping: str
    qatar_key: str
    country_width: int
    product_width: int
    period_first: int
    period_last: int
    year_selection: str
    raw_rows: tuple[int, int]
    grain_rows: dict[str, tuple[int, int]]
    measures: tuple[Measure, ...]
    downloads: tuple[Download, ...]

    @property
    def bound_origin(self) -> str:
        """Pending-only first_read API; not a serialized configuration field."""
        return self.row_bound_origin

    @classmethod
    def from_mapping(cls, value: object) -> Config:
        row = mapping(value, {field.name for field in fields(cls)})
        require(type(row["confirmed"]) is bool, "configuration_type")
        require(type(row["finished_only"]) is bool, "configuration_type")
        confirmed = cast(bool, row["confirmed"])
        require(row["finished_only"] is True, "rebuild_refused")
        dataset_value = row["first_read_datasets"]
        require(isinstance(dataset_value, list), "configuration_type")
        datasets = tuple(
            FirstReadDataset.load(item) for item in cast(list[object], dataset_value)
        )
        identifiers = tuple(item.pid for item in datasets)
        require(len(set(identifiers)) == len(identifiers), "dataset_identifier")
        first_read_value = row["first_read_files"]
        require(isinstance(first_read_value, list), "configuration_type")
        first_read_files = tuple(
            FirstReadFile.load(item) for item in cast(list[object], first_read_value)
        )
        require(
            all(item.dataset in identifiers for item in first_read_files),
            "file_dataset",
        )
        measures_value = row["measures"]
        require(isinstance(measures_value, list), "configuration_type")
        measures = tuple(
            Measure.load(item) for item in cast(list[object], measures_value)
        )
        if confirmed:
            names = [measure.name for measure in measures]
            require(len(set(names)) == len(names), "measure_duplicate")
            require(
                bool(names) and set(names) <= set().union(*MEASURE_NAMES.values()),
                "measure_fields",
            )
        downloads_value = row["downloads"]
        require(isinstance(downloads_value, list), "configuration_type")
        downloads = tuple(
            Download.load(
                item,
                confirmed=confirmed,
                measures=measures,
                row_origin=text(row["row_bound_origin"]),
            )
            for item in cast(list[object], downloads_value)
        )
        kw: dict[str, object] = {
            "first_read_files": first_read_files,
            "first_read_datasets": datasets,
            "first_read_storage_host": text(row["first_read_storage_host"], empty=True),
            "confirmed": confirmed,
            "finished_only": True,
            "downloads": downloads,
            "measures": measures,
            "country_width": integer(row["country_width"]),
            "product_width": integer(row["product_width"]),
            "period_first": integer(row["period_first"]),
            "period_last": integer(row["period_last"]),
            "raw_rows": bounds(row["raw_rows"]),
            "grain_rows": {
                grain: bounds(span)
                for grain, span in mapping(row["grain_rows"], set(FINISHED)).items()
            },
            "reviewed_urls": strings(row["reviewed_urls"]),
        }
        for name in (
            "config_version",
            "method_version",
            "source_version",
            "access",
            "byte_bound_origin",
            "row_bound_origin",
            "publisher",
            "page",
            "page_sha256",
            "attribution",
            "evidence",
            "licence_words",
            "hs_revision",
            "publisher_mapping",
            "qatar_key",
            "year_selection",
        ):
            kw[name] = text(row[name], empty=not confirmed)
        result = cls(**cast(dict[str, Any], kw))
        require(
            result.config_version == "atlas-v1" and result.method_version == "v1",
            "method_version",
        )
        require(result.access in _ACCESS, "access_state")
        require(result.publisher_mapping == "pending", "publisher_mapping")
        require(
            result.byte_bound_origin in {"pending", "assumption", "source_evidence"},
            "bounds_origin",
        )
        require(
            result.row_bound_origin in {"pending", "assumption", "lead_counted"},
            "row_bound_origin",
        )
        require(1 <= result.country_width and 1 <= result.product_width, "code_width")
        require(1 <= result.period_first <= result.period_last <= 9999, "period_bounds")
        require(
            result.year_selection in {"pending", "native", "narrower"}, "year_selection"
        )
        download_set(result.downloads, result.first_read_files)
        _row_sums(result)
        if result.confirmed:
            require(
                not result.first_read_storage_host
                or result.first_read_storage_host in ALLOWED_HOSTS,
                "blocked_host",
            )
            require(
                result.byte_bound_origin != "pending"
                and result.row_bound_origin != "pending",
                "bounds_unconfirmed",
            )
            require(result.year_selection != "pending", "year_selection")
            require(result.access != "unconfirmed", "access_state")
            require(digest_ok(result.page_sha256), "page_hash")
            require(
                result.page in result.reviewed_urls
                and all(safe_url(url) for url in result.reviewed_urls),
                "blocked_host",
            )
            require(
                all(
                    item.url in result.reviewed_urls and safe_url(item.url)
                    for item in result.downloads
                ),
                "blocked_host",
            )
        return result


def load_config(path: Path | None = None) -> Config:
    target = path or Path(__file__).resolve().parents[4] / "publicdata/atlas.yaml"
    try:
        return Config.from_mapping(yaml.safe_load(target.read_text(encoding="utf-8")))
    except (OSError, yaml.YAMLError):
        raise AtlasError("configuration_unreadable") from None
