"""Closed technical mappings. Empty pending records do not authorize a fetch."""

from __future__ import annotations

from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import yaml

from .contracts import STATUSES, TABLES

METHOD = "benchmark_native.v1"


def require(ok: bool, reason: str) -> None:
    if not ok:
        raise ValueError(reason)


def digest_ok(value: str) -> bool:
    return len(value) == 64 and all(c in "0123456789abcdef" for c in value)


def safe_url(url: str) -> bool:
    parts = urlsplit(url)
    return bool(
        parts.scheme == "https"
        and parts.hostname
        and not parts.username
        and not parts.password
        and not parts.query
        and not parts.fragment
        and parts.port in {None, 443}
    )


@dataclass(frozen=True)
class Policy:
    source_id: str
    confirmed: bool = False
    publisher: str = ""
    page: str = ""
    page_sha256: str = ""
    source_version: str = ""
    licence_words: str = ""
    attribution: str = ""
    access: str = "pending"
    url: str = ""
    reviewed_urls: tuple[str, ...] = ()
    format: str = "json"
    country: str = ""
    indicators: tuple[str, ...] = ()
    dimensions: tuple[str, ...] = ()
    units: tuple[str, ...] = ()
    statuses: tuple[str, ...] = ()
    raw_rows: tuple[int, int] = (0, 0)
    selected_rows: tuple[int, int] = (0, 0)
    bytes: tuple[int, int] = (0, 0)
    bound_origin: str = ""
    periods: tuple[str, ...] = ()
    missing: tuple[str, ...] = ()
    total_digits: int = 0
    fractional_digits: int = 0
    signed: bool = False

    native_columns: tuple[str, ...] = ()
    column_map: dict[str, str] = field(default_factory=dict)
    constants: dict[str, str | None] = field(default_factory=dict)
    status_map: tuple[tuple[str, str, str], ...] = ()
    last_periods: tuple[tuple[str, str, str, str, str], ...] = ()
    members: tuple[tuple[str, int, int, int, int], ...] = ()
    byte_order_mark: bool = False
    member_columns: tuple[tuple[str, tuple[str, ...]], ...] = ()
    data_member: str = ""
    period_columns: tuple[str, ...] = ()
    reshape_keys: tuple[str, ...] = ()
    series_member: str = ""
    series_columns: tuple[str, ...] = ()
    series_metadata: tuple[tuple[str, ...], ...] = ()
    note_keys: tuple[tuple[str, ...], ...] = ()

    @classmethod
    def from_mapping(cls, data: Any) -> Policy:
        require(isinstance(data, dict), "policy_schema")
        require(set(data) <= {f.name for f in fields(cls)}, "policy_schema")
        require(data.get("source_id") in TABLES, "source_id")
        converted = dict(data)
        for name in (
            "native_columns",
            "reviewed_urls",
            "indicators",
            "dimensions",
            "units",
            "statuses",
            "periods",
            "missing",
            "raw_rows",
            "selected_rows",
            "bytes",
        ):
            if name in converted:
                require(isinstance(converted[name], (list, tuple)), "policy_schema")
                converted[name] = tuple(converted[name])
        for name in ("status_map", "last_periods", "members"):
            if name in converted:
                require(isinstance(converted[name], (list, tuple)), "policy_schema")
                converted[name] = tuple(tuple(v) for v in converted[name])
        for name in ("period_columns", "series_columns"):
            if name in converted:
                require(isinstance(converted[name], (list, tuple)), "policy_schema")
                require(
                    all(isinstance(item, str) for item in converted[name]),
                    "policy_schema",
                )
                converted[name] = tuple(converted[name])
        if "reshape_keys" in converted:
            require(
                isinstance(converted["reshape_keys"], (list, tuple)),
                "policy_schema",
            )
            converted["reshape_keys"] = tuple(converted["reshape_keys"])
        for name in ("series_metadata", "note_keys"):
            if name in converted:
                converted[name] = _string_rows(converted[name])
        if "member_columns" in converted:
            converted["member_columns"] = _member_columns(converted["member_columns"])
        for name in ("data_member", "series_member"):
            if name in converted:
                require(isinstance(converted[name], str), "policy_schema")
        result = cls(**converted)
        require(
            type(result.confirmed) is bool
            and type(result.signed) is bool
            and type(result.byte_order_mark) is bool,
            "policy_schema",
        )
        _wide_member_shape(result)
        if not result.confirmed:
            require(not result.url and not result.reviewed_urls, "pending_urls")
            return result
        for name in (
            "publisher",
            "page",
            "source_version",
            "licence_words",
            "attribution",
            "bound_origin",
            "country",
        ):
            value = getattr(result, name)
            require(isinstance(value, str) and bool(value.strip()), "metadata_required")
        require(digest_ok(result.page_sha256), "page_hash")
        require(
            result.access
            in {"visitor", "registration", "sign_in", "robot_check", "paid_tier"},
            "access",
        )
        require(result.format in {"json", "csv", "tsv"}, "format")
        for span in (result.raw_rows, result.selected_rows, result.bytes):
            require(
                len(span) == 2
                and all(type(n) is int for n in span)
                and 0 <= span[0] <= span[1]
                and span[1] > 0,
                "bounds",
            )
        require(
            type(result.total_digits) is int and 0 < result.total_digits <= 1000,
            "precision",
        )
        require(
            type(result.fractional_digits) is int
            and 0 <= result.fractional_digits <= result.total_digits,
            "precision",
        )
        for values in (
            result.indicators,
            result.dimensions,
            result.units,
            result.statuses,
            result.periods,
        ):
            require(
                bool(values)
                and all(isinstance(v, str) and v for v in values)
                and len(set(values)) == len(values),
                "selection",
            )
        require(set(result.statuses) <= set(STATUSES), "status_mapping")
        require(all(isinstance(v, str) for v in result.missing), "missing_tokens")
        require(
            all(safe_url(u) for u in result.reviewed_urls)
            and result.page in result.reviewed_urls
            and result.url in result.reviewed_urls,
            "blocked_host",
        )
        from eii_custodian.publicdata.fetch.decimals import looks_numeric

        from .contracts import Benchmark

        require(not any(looks_numeric(v) for v in result.missing), "missing_tokens")
        if result.native_columns or result.data_member:
            derived = {
                "receipt_sha256",
                "source_row_key",
                "publisher_status",
                "value_status",
            }
            targets = {
                f.name for f in fields(Benchmark) if not f.name.endswith("_value")
            } - derived
            if result.data_member:
                data_header = dict(result.member_columns)[result.data_member]
                mapped = tuple(
                    column
                    for column in data_header
                    if column in set(result.column_map.values())
                )
                require(
                    result.native_columns == mapped + result.reshape_keys,
                    "native_schema",
                )
                require(
                    result.column_map.get("period") == result.reshape_keys[0]
                    and result.column_map.get("value") == result.reshape_keys[1],
                    "native_schema",
                )
                require(
                    "unit" not in result.column_map and "unit" not in result.constants,
                    "native_schema",
                )
                targets -= {"unit"}
            require(
                len(set(result.native_columns)) == len(result.native_columns),
                "native_schema",
            )
            require(
                set(result.column_map.values()) == set(result.native_columns),
                "native_schema",
            )
            require(
                set(result.column_map) | set(result.constants) == targets | {"value"},
                "native_schema",
            )
            require(not set(result.column_map) & set(result.constants), "native_schema")
            require("value" in result.column_map, "native_schema")
            require(
                bool(result.status_map) and bool(result.last_periods), "series_policy"
            )
            require(
                all(len(v) == 3 and v[2] in result.statuses for v in result.status_map),
                "series_policy",
            )
            require(
                len({v[:2] for v in result.status_map}) == len(result.status_map),
                "series_policy",
            )
            require(
                all(
                    len(v) == 5 and v[3] in result.statuses and v[4] in result.periods
                    for v in result.last_periods
                ),
                "series_policy",
            )
            require(
                len({v[:4] for v in result.last_periods}) == len(result.last_periods),
                "series_policy",
            )
            if result.data_member:
                require(
                    set(result.periods) == set(result.period_columns), "series_policy"
                )
                require(
                    all(len(item) == 5 for item in result.series_metadata),
                    "series_policy",
                )
                codes = tuple(item[0] for item in result.series_metadata)
                require(
                    codes == result.indicators and len(set(codes)) == len(codes),
                    "series_policy",
                )
                require(
                    set(result.units) == {item[2] for item in result.series_metadata},
                    "series_policy",
                )
        for member in result.members:
            require(len(member) == 5, "member_policy")
            name, low_bytes, high_bytes, low_rows, high_rows = member
            require(
                isinstance(name, str)
                and bool(name)
                and "/" not in name
                and "\\" not in name,
                "member_policy",
            )
            require(
                all(type(v) is int for v in member[1:])
                and 0 <= low_bytes <= high_bytes
                and 0 <= low_rows <= high_rows,
                "member_policy",
            )
        require(
            len({v[0] for v in result.members}) == len(result.members), "member_policy"
        )
        return result


def _string_rows(value: Any) -> tuple[tuple[str, ...], ...]:
    require(isinstance(value, (list, tuple)), "policy_schema")
    rows = []
    for item in value:
        require(isinstance(item, (list, tuple)), "policy_schema")
        require(all(isinstance(part, str) for part in item), "policy_schema")
        rows.append(tuple(item))
    return tuple(rows)


def _member_columns(value: Any) -> tuple[tuple[str, tuple[str, ...]], ...]:
    require(isinstance(value, (list, tuple)), "policy_schema")
    columns = []
    for item in value:
        require(isinstance(item, (list, tuple)) and len(item) == 2, "policy_schema")
        name, header = item
        require(isinstance(name, str), "policy_schema")
        require(isinstance(header, (list, tuple)), "policy_schema")
        columns.append((name, tuple(header)))
    return tuple(columns)


def _wide_member_shape(result: Policy) -> None:
    """Check a wide export's member declarations. An empty data member stays unused."""
    if not result.data_member:
        require(
            result.byte_order_mark is False
            and result.member_columns == ()
            and result.period_columns == ()
            and result.reshape_keys == ()
            and result.series_member == ""
            and result.series_columns == ()
            and result.series_metadata == ()
            and result.note_keys == (),
            "member_policy",
        )
        return
    require(result.format == "csv", "member_policy")
    require(bool(result.members), "member_policy")
    member_names_list: list[str] = []
    for member in result.members:
        require(isinstance(member, tuple) and bool(member), "member_policy")
        require(isinstance(member[0], str), "member_policy")
        member_names_list.append(member[0])
    member_names = tuple(member_names_list)
    column_names = tuple(name for name, _header in result.member_columns)
    require(column_names == member_names, "member_policy")
    require(len(set(member_names)) == len(member_names), "member_policy")
    headers = dict(result.member_columns)
    for header in headers.values():
        require(
            bool(header)
            and all(isinstance(column, str) and column for column in header)
            and len(set(header)) == len(header),
            "member_policy",
        )
    require(
        result.data_member in headers and result.series_member in headers,
        "member_policy",
    )
    require(result.data_member != result.series_member, "member_policy")
    periods = result.period_columns
    data_header = headers[result.data_member]
    require(bool(periods) and len(set(periods)) == len(periods), "member_policy")
    require(data_header[-len(periods) :] == periods, "member_policy")
    keys = result.reshape_keys
    require(
        len(keys) == 2
        and keys[0] != keys[1]
        and all(isinstance(key, str) and key for key in keys)
        and all(key not in data_header for key in keys),
        "member_policy",
    )
    series_header = headers[result.series_member]
    series_columns = result.series_columns
    require(
        len(series_columns) == 5
        and len(set(series_columns)) == len(series_columns)
        and all(column in series_header for column in series_columns),
        "member_policy",
    )
    seen: set[str] = set()
    for item in result.note_keys:
        require(len(item) == 3, "member_policy")
        note_name, country_col, series_col = item
        require(
            note_name in headers
            and note_name not in {result.data_member, result.series_member}
            and note_name not in seen,
            "member_policy",
        )
        seen.add(note_name)
        note_header = headers[note_name]
        require(series_col in note_header, "member_policy")
        require(country_col == "" or country_col in note_header, "member_policy")


def load_policies(path: Path | None = None) -> dict[str, Policy]:
    target = path or Path(__file__).resolve().parents[4] / "publicdata/benchmarks.yaml"
    try:
        data = yaml.safe_load(target.read_text(encoding="utf-8"))
        require(isinstance(data, dict) and set(data) == set(TABLES), "policy_schema")
        result = {key: Policy.from_mapping(value) for key, value in data.items()}
        require(
            all(key == value.source_id for key, value in result.items()), "source_id"
        )
        return result
    except (OSError, TypeError, yaml.YAMLError):
        raise ValueError("benchmark configuration_unreadable") from None
