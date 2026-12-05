"""Closed fixture adapter; all rows validated before country/indicator selection."""

import csv
import decimal
import hashlib
import io
import json
import re
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, fields, replace
from typing import Any, cast

from eii_custodian.publicdata.fetch.bounded import within
from eii_custodian.publicdata.fetch.decimals import (
    DecimalRefusal,
    exact_decimal,
    read_measure,
)

from .config import Policy, require
from .contracts import STATUSES, Benchmark, validate_row


@dataclass(frozen=True)
class Parsed:
    rows: tuple[Benchmark, ...]
    coverage: dict[str, Any]


def _decode(body: bytes, policy: Policy) -> list[dict[str, Any]]:
    text = body.decode("utf-8")
    if policy.format == "json":
        raw = json.loads(text)
    else:
        reader = csv.DictReader(
            io.StringIO(text), delimiter="," if policy.format == "csv" else "\t"
        )
        if policy.native_columns:
            require(
                tuple(reader.fieldnames or ()) == policy.native_columns, "native_schema"
            )
        raw = list(reader)
    require(isinstance(raw, list), "row_schema")
    return cast(list[dict[str, Any]], raw)


def _native(item: dict[str, Any], policy: Policy, index: int) -> dict[str, Any]:
    require(set(item) == set(policy.native_columns), "native_schema")
    require(all(isinstance(v, str) for v in item.values()), "native_types")
    mapped = {
        **policy.constants,
        **{key: item[column] for key, column in policy.column_map.items()},
    }
    status = {(i, p): s for i, p, s in policy.status_map}.get(
        (mapped["indicator_code"], mapped["period"])
    )
    require(status in STATUSES, "status_mapping")
    value, value_status = read_measure(
        mapped.pop("value"),
        total_digits=policy.total_digits,
        fractional_digits=policy.fractional_digits,
        signed=policy.signed,
        missing=policy.missing,
    )
    mapped.update(
        publisher_status=status,
        value_status=value_status,
        receipt_sha256="a" * 64,
        source_row_key=f"native-row-{index}",
    )
    for name in STATUSES:
        mapped[name + "_value"] = value if name == status else None
    return mapped


def parse(body: bytes, policy: Policy, receipt_hash: str) -> tuple[Benchmark, ...]:
    return parse_with_coverage(body, policy, receipt_hash).rows


_FIXED_UNSIGNED = re.compile(r"[0-9]+(?:\.[0-9]+)?")
_FIXED_SIGNED = re.compile(r"-?[0-9]+(?:\.[0-9]+)?")
_EXP_UNSIGNED = re.compile(r"[0-9]+(?:\.[0-9]+)?[Ee][+-]?[0-9]+")
_EXP_SIGNED = re.compile(r"-?[0-9]+(?:\.[0-9]+)?[Ee][+-]?[0-9]+")
_ROW_KEY = (
    "source_id",
    "source_version",
    "country_code",
    "indicator_code",
    "dimension_key",
    "frequency",
    "period",
    "publisher_status",
    "unit",
    "currency",
    "scale",
    "price_basis",
)


def _exact_fixed_point(cell: str, total_digits: int) -> str:
    """Apply the exponent exactly and return format(Decimal(cell), "f").

    The exponent's digits are bounded before Decimal is built. Nothing is
    rounded, normalised or quantised, and no narrower decimal context is set.
    """
    mark = max(cell.rfind("E"), cell.rfind("e"))
    require(mark > 0, "period_value")
    exponent = cell[mark + 1 :]
    digits = exponent[1:] if exponent[:1] in "+-" else exponent
    stripped = digits.lstrip("0") or "0"
    require(len(stripped) <= len(str(total_digits)), "period_value")
    require(int(stripped) <= total_digits, "period_value")
    return format(decimal.Decimal(cell), "f")


def _measure_cell(cell: str, policy: Policy) -> None:
    try:
        read_measure(
            cell,
            total_digits=policy.total_digits,
            fractional_digits=policy.fractional_digits,
            signed=policy.signed,
            missing=policy.missing,
        )
    except DecimalRefusal:
        require(False, "period_value")


def _period_text(cell: str, policy: Policy) -> tuple[str, bool]:
    """Return the text handed to the row, and whether the cell was an exponent."""
    if cell in policy.missing:
        _measure_cell(cell, policy)
        return cell, False
    fixed = _FIXED_SIGNED if policy.signed else _FIXED_UNSIGNED
    if fixed.fullmatch(cell):
        _measure_cell(cell, policy)
        return cell, False
    exponent = _EXP_SIGNED if policy.signed else _EXP_UNSIGNED
    require(exponent.fullmatch(cell) is not None, "period_value")
    expanded = _exact_fixed_point(cell, policy.total_digits)
    _measure_cell(expanded, policy)
    return expanded, True


class _Bounded(io.RawIOBase):
    """Hash a member while refusing to read past its upper byte bound."""

    def __init__(self, raw: io.RawIOBase, high: int) -> None:
        self._raw = raw
        self._high = high
        self.hasher = hashlib.sha256()
        self.total = 0

    def readable(self) -> bool:
        return True

    def read(self, n: int = -1) -> bytes:
        if self.total > self._high:
            return b""
        room = self._high + 1 - self.total
        if room <= 0:
            return b""
        size = room if n < 0 else min(n, room)
        chunk = self._raw.read(size)
        if not chunk:
            return b""
        self.total += len(chunk)
        self.hasher.update(chunk)
        if self.total > self._high:
            require(False, "member_bytes")
        return chunk


class _BomLines:
    """Iterate CSV lines, removing one leading U+FEFF when the policy asks."""

    def __init__(self, text: io.TextIOBase, strip: bool) -> None:
        self._text = text
        self._strip = strip
        self._started = False
        self._prefix = ""

    def __iter__(self) -> "_BomLines":
        return self

    def __next__(self) -> str:
        if not self._started:
            self._started = True
            first = self._text.read(1)
            if self._strip:
                require(first == "\ufeff", "native_schema")
            elif first:
                self._prefix = first
        if self._prefix:
            line = self._prefix + self._text.readline()
            self._prefix = ""
            if line == "":
                raise StopIteration
            return line
        line = self._text.readline()
        if line == "":
            raise StopIteration
        return line


def _header_index(policy: Policy, member: str) -> dict[str, int]:
    header = dict(policy.member_columns)[member]
    return {column: index for index, column in enumerate(header)}


def _refuse_embedded_mark(cells: list[str]) -> None:
    """Refuse a U+FEFF that remains after the one leading mark is removed."""
    require(all("\ufeff" not in cell for cell in cells), "native_schema")


def _scan_member(
    archive: zipfile.ZipFile,
    spec: tuple[Any, ...],
    policy: Policy,
    handle: Callable[[list[str]], None],
) -> dict[str, Any]:
    name, low_bytes, high_bytes, low_rows, high_rows = spec
    info = archive.getinfo(name)
    require(within(info.file_size, (low_bytes, high_bytes)), "member_bytes")
    declared = dict(policy.member_columns)[name]
    with archive.open(info) as raw:
        bounded = _Bounded(cast(io.RawIOBase, raw), high_bytes)
        with io.TextIOWrapper(cast(Any, bounded), encoding="utf-8", newline="") as text:
            reader = csv.reader(_BomLines(text, policy.byte_order_mark))
            try:
                header = next(reader)
            except StopIteration:
                require(False, "native_schema")
            _refuse_embedded_mark(header)
            require(tuple(header) == declared, "native_schema")
            count = 0
            for record in reader:
                require(len(record) == len(declared), "member_record")
                _refuse_embedded_mark(record)
                handle(record)
                count += 1
            require(within(count, (low_rows, high_rows)), "member_rows")
        require(within(bounded.total, (low_bytes, high_bytes)), "member_bytes")
    return {
        "name": name,
        "sha256": bounded.hasher.hexdigest(),
        "bytes": bounded.total,
        "rows": count,
    }


def _accept_selected(
    item: dict[str, Any],
    policy: Policy,
    seen: set[tuple[str, ...]],
    receipt_hash: str,
) -> Benchmark | None:
    require(
        isinstance(item, dict) and set(item) == {f.name for f in fields(Benchmark)},
        "row_schema",
    )
    if policy.format != "json":
        item = {
            key: None
            if value == ""
            and (key.endswith("_value") or key in {"currency", "price_basis"})
            else value
            for key, value in item.items()
        }
    row = Benchmark(**item)
    validate_row(row)
    require(
        row.source_id == policy.source_id
        and row.source_version == policy.source_version,
        "source_version",
    )
    require(
        row.unit in policy.units
        and row.publisher_status in policy.statuses
        and row.dimension_key in policy.dimensions
        and row.period in policy.periods,
        "row_mapping",
    )
    for status in STATUSES:
        value = getattr(row, status + "_value")
        if value is not None:
            exact_decimal(
                value,
                total_digits=policy.total_digits,
                fractional_digits=policy.fractional_digits,
                signed=policy.signed,
            )
    key = tuple(str(getattr(row, name)) for name in _ROW_KEY)
    require(key not in seen, "duplicate_key")
    seen.add(key)
    if row.country_code == policy.country and row.indicator_code in policy.indicators:
        return replace(row, receipt_sha256=receipt_hash)
    return None


def _ignore_record(_record: list[str]) -> None:
    """A member that is neither data, series nor a note is checked and dropped."""
    return None


def _parse_reshaped(body: bytes, policy: Policy, receipt_hash: str) -> Parsed:
    require(policy.confirmed, "benchmark_metadata_unconfirmed")
    require(within(len(body), policy.bytes), "data_bytes")
    try:
        with zipfile.ZipFile(io.BytesIO(body)) as archive:
            require(
                sorted(archive.namelist())
                == sorted(member[0] for member in policy.members),
                "member_inventory",
            )
            data_index = _header_index(policy, policy.data_member)
            country_at = data_index[policy.column_map["country_code"]]
            indicator_at = data_index[policy.column_map["indicator_code"]]
            period_at = [data_index[column] for column in policy.period_columns]
            indicators = set(policy.indicators)
            seen_pairs: set[tuple[str, str]] = set()
            pending: list[tuple[str, str, tuple[tuple[str, str], ...]]] = []
            records = 0
            exponent = 0

            def take_data(record: list[str]) -> None:
                nonlocal records, exponent
                country = record[country_at]
                code = record[indicator_at]
                pair = (country, code)
                require(pair not in seen_pairs, "duplicate_key")
                seen_pairs.add(pair)
                cells: list[tuple[str, str]] = []
                for column, at in zip(policy.period_columns, period_at, strict=True):
                    text, is_exponent = _period_text(record[at], policy)
                    exponent += int(is_exponent)
                    cells.append((column, text))
                records += 1
                if country == policy.country and code in indicators:
                    pending.append((country, code, tuple(cells)))

            series_index = _header_index(policy, policy.series_member)
            series_at = [series_index[column] for column in policy.series_columns]
            found: dict[str, tuple[str, str, str, str]] = {}

            def take_series(record: list[str]) -> None:
                code = record[series_at[0]]
                if code not in indicators:
                    return
                require(code not in found, "series_metadata")
                found[code] = (
                    record[series_at[1]],
                    record[series_at[2]],
                    record[series_at[3]],
                    record[series_at[4]],
                )

            note_map = {
                name: (country_col, series_col)
                for name, country_col, series_col in policy.note_keys
            }

            def take_note(member: str) -> Callable[[list[str]], None]:
                note_index = _header_index(policy, member)
                country_col, series_col = note_map[member]

                def handle(record: list[str]) -> None:
                    if record[note_index[series_col]] not in indicators:
                        return
                    if (
                        country_col == ""
                        or record[note_index[country_col]] == policy.country
                    ):
                        require(False, "source_notes_unattached")

                return handle

            inventory = []
            for spec in policy.members:
                member_name = spec[0]
                if member_name == policy.data_member:
                    handler: Callable[[list[str]], None] = take_data
                elif member_name == policy.series_member:
                    handler = take_series
                elif member_name in note_map:
                    handler = take_note(member_name)
                else:
                    handler = _ignore_record
                inventory.append(_scan_member(archive, spec, policy, handler))
                if member_name == policy.series_member:
                    for (
                        code,
                        name,
                        unit,
                        periodicity,
                        licence,
                    ) in policy.series_metadata:
                        require(
                            found.get(code) == (name, unit, periodicity, licence),
                            "series_metadata",
                        )
        raw = records * len(policy.period_columns)
        require(within(raw, policy.raw_rows), "raw_bounds")
        units = {code: fields_[1] for code, fields_ in found.items()}
        selected_rows: list[Benchmark] = []
        seen_keys: set[tuple[str, ...]] = set()
        row_index = 0
        for country, code, cells in pending:
            for period, text in cells:
                mapped = _native(
                    {
                        policy.column_map["country_code"]: country,
                        policy.column_map["indicator_code"]: code,
                        policy.reshape_keys[0]: period,
                        policy.reshape_keys[1]: text,
                    },
                    policy,
                    row_index,
                )
                row_index += 1
                mapped["unit"] = units[code]
                chosen = _accept_selected(mapped, policy, seen_keys, receipt_hash)
                if chosen is not None:
                    selected_rows.append(chosen)
        require(within(len(selected_rows), policy.selected_rows), "selected_bounds")
        actual_last: dict[tuple[str, str, str, str], str] = {}
        for row in selected_rows:
            series = (
                row.country_code,
                row.indicator_code,
                row.dimension_key,
                row.publisher_status,
            )
            actual_last[series] = max(actual_last.get(series, ""), row.period)
        if policy.last_periods:
            require(
                actual_last == {item[:4]: item[4] for item in policy.last_periods},
                "last_period",
            )
        return Parsed(
            tuple(selected_rows),
            {
                "raw": raw,
                "selected": len(selected_rows),
                "excluded": raw - len(selected_rows),
                "missing": sum(
                    row.value_status == "source_missing" for row in selected_rows
                ),
                "last_periods": [
                    [*key, value] for key, value in sorted(actual_last.items())
                ],
                "members": inventory,
                "records": records,
                "exponent": exponent,
            },
        )
    except (
        UnicodeError,
        TypeError,
        KeyError,
        csv.Error,
        DecimalRefusal,
        zipfile.BadZipFile,
    ):
        raise ValueError("benchmark row_schema") from None


def parse_with_coverage(body: bytes, policy: Policy, receipt_hash: str) -> Parsed:
    if policy.data_member:
        return _parse_reshaped(body, policy, receipt_hash)
    import hashlib
    import zipfile

    require(policy.confirmed, "benchmark_metadata_unconfirmed")
    require(within(len(body), policy.bytes), "data_bytes")
    try:
        inventory = []
        raw = []
        if policy.members:
            with zipfile.ZipFile(io.BytesIO(body)) as archive:
                require(
                    sorted(archive.namelist()) == sorted(m[0] for m in policy.members),
                    "member_inventory",
                )
                for name, low_bytes, high_bytes, low_rows, high_rows in policy.members:
                    info = archive.getinfo(name)
                    require(
                        within(info.file_size, (low_bytes, high_bytes)), "member_bytes"
                    )
                    with archive.open(info) as member:
                        content = member.read(high_bytes + 1)
                    require(
                        within(len(content), (low_bytes, high_bytes)), "member_bytes"
                    )
                    items = _decode(content, policy)
                    require(within(len(items), (low_rows, high_rows)), "member_rows")
                    inventory.append(
                        {
                            "name": name,
                            "sha256": hashlib.sha256(content).hexdigest(),
                            "bytes": len(content),
                            "rows": len(items),
                        }
                    )
                    raw.extend(items)
        else:
            raw = _decode(body, policy)
        require(within(len(raw), policy.raw_rows), "raw_bounds")
        selected = []
        seen: set[tuple[str, ...]] = set()
        for index, item in enumerate(raw):
            if policy.native_columns:
                item = _native(item, policy, index)
            require(
                isinstance(item, dict)
                and set(item) == {f.name for f in fields(Benchmark)},
                "row_schema",
            )
            if policy.format != "json":
                item = {
                    key: None
                    if value == ""
                    and (key.endswith("_value") or key in {"currency", "price_basis"})
                    else value
                    for key, value in item.items()
                }
            row = Benchmark(**item)
            validate_row(row)
            require(
                row.source_id == policy.source_id
                and row.source_version == policy.source_version,
                "source_version",
            )
            require(
                row.unit in policy.units
                and row.publisher_status in policy.statuses
                and row.dimension_key in policy.dimensions
                and row.period in policy.periods,
                "row_mapping",
            )
            for status in STATUSES:
                value = getattr(row, status + "_value")
                if value is not None:
                    exact_decimal(
                        value,
                        total_digits=policy.total_digits,
                        fractional_digits=policy.fractional_digits,
                        signed=policy.signed,
                    )
            key = tuple(
                str(getattr(row, name))
                for name in (
                    "source_id",
                    "source_version",
                    "country_code",
                    "indicator_code",
                    "dimension_key",
                    "frequency",
                    "period",
                    "publisher_status",
                    "unit",
                    "currency",
                    "scale",
                    "price_basis",
                )
            )
            require(key not in seen, "duplicate_key")
            seen.add(key)
            if (
                row.country_code == policy.country
                and row.indicator_code in policy.indicators
            ):
                selected.append(replace(row, receipt_sha256=receipt_hash))
        require(within(len(selected), policy.selected_rows), "selected_bounds")
        actual_last: dict[tuple[str, str, str, str], str] = {}
        for row in selected:
            series = (
                row.country_code,
                row.indicator_code,
                row.dimension_key,
                row.publisher_status,
            )
            actual_last[series] = max(actual_last.get(series, ""), row.period)
        if policy.last_periods:
            expected_last = {v[:4]: v[4] for v in policy.last_periods}
            require(actual_last == expected_last, "last_period")
        return Parsed(
            tuple(selected),
            {
                "raw": len(raw),
                "selected": len(selected),
                "excluded": len(raw) - len(selected),
                "missing": sum(r.value_status == "source_missing" for r in selected),
                "last_periods": [
                    [*key, value] for key, value in sorted(actual_last.items())
                ],
                "members": inventory,
            },
        )
    except (
        UnicodeError,
        TypeError,
        KeyError,
        csv.Error,
        DecimalRefusal,
        zipfile.BadZipFile,
    ):
        raise ValueError("benchmark row_schema") from None
