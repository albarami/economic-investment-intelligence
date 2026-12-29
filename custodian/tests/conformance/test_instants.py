"""Instant spelling is normalised only after the written CSV has been judged."""

from pathlib import Path

import pytest
from builders import write_parquet
from hypothesis import given
from hypothesis import strategies as st
from test_reader_batches import csv_stream, parquet_stream, write_csv

from eii_custodian.conformance import readers
from eii_custodian.conformance.schema_check import load_schema, row_errors


def instant(text: str) -> str:
    return getattr(readers, "instant_text", lambda value: value)(text)


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("2026-02-01T00:00:00Z", "2026-02-01T00:00:00Z"),
        ("2026-02-01T00:00:00.800000Z", "2026-02-01T00:00:00.8Z"),
        ("2026-02-01T00:00:00.000000Z", "2026-02-01T00:00:00Z"),
        ("2026-02-01T00:00:00.123456Z", "2026-02-01T00:00:00.123456Z"),
        ("2026-02-01T00:00:00.1234567Z", "2026-02-01T00:00:00.1234567Z"),
        ("2026-02-01T00:00:00.8000000Z", "2026-02-01T00:00:00.8000000Z"),
        ("", ""),
        ("2026-02-01T00:00:00.800000+03:00", "2026-02-01T00:00:00.800000+03:00"),
        ("2026-02-01", "2026-02-01"),
        ("nonsense.800000Z", "nonsense.800000Z"),
        ("2026-99-01T00:00:00.800000Z", "2026-99-01T00:00:00.800000Z"),
        ("2026-02-30T00:00:00.800000Z", "2026-02-30T00:00:00.800000Z"),
    ],
)
def test_instant_text(text: str, expected: str) -> None:
    assert instant(text) == expected
    assert instant(instant(text)) == expected


def test_both_forms_give_one_text(tmp_path: Path) -> None:
    header = ("instant",)
    values = [
        "2026-02-01T00:00:00.000000Z",
        "2026-02-01T00:00:00.800000Z",
        "2026-02-01T00:00:00.123456Z",
    ]
    rows = [{"instant": value} for value in values]
    csv_path, parquet_path = tmp_path / "invented.csv", tmp_path / "invented.parquet"
    write_csv(csv_path, header, rows)
    write_parquet(parquet_path, header, rows, {"instant": "TIMESTAMPTZ"})
    stream = csv_stream(csv_path, 2)
    next(stream)
    csv_values = [instant(row["instant"]) for batch in stream for row in batch]
    with readers.ParquetReader() as reader:
        stream = parquet_stream(reader, parquet_path, 2)
        assert next(stream) == (header, ("TIMESTAMP WITH TIME ZONE",))
        parquet_values = [row["instant"] for batch in stream for row in batch]
    assert parquet_values == csv_values
    assert csv_values == [
        "2026-02-01T00:00:00Z",
        "2026-02-01T00:00:00.8Z",
        "2026-02-01T00:00:00.123456Z",
    ]


@pytest.mark.parametrize("digits", ["800000", "8000000"])
def test_schema_judges_csv_before_normalisation(tmp_path: Path, digits: str) -> None:
    schema = load_schema("wages.v1", "salary_file")
    row = {
        "file_id": "SYN-F-alpha",
        "employer_establishment_id": "SYN-E-alpha",
        "salary_month": "2026-02",
        "file_created_at": f"2026-02-01T00:00:00.{digits}Z",
        "total_salaries": "1.00",
        "record_count": "1",
        "sif_version": "invented",
    }
    path = tmp_path / "invented.csv"
    write_csv(path, tuple(row), [row])
    stream = csv_stream(path, 1)
    next(stream)
    written = next(stream)[0]
    assert written == row
    errors = row_errors(schema, written)
    assert errors == (() if len(digits) == 6 else ("pattern:file_created_at",))
    if not errors:
        assert instant(written["file_created_at"]) == "2026-02-01T00:00:00.8Z"


@given(st.text())
def test_instant_text_is_idempotent(text: str) -> None:
    assert instant(instant(text)) == instant(text)


@pytest.mark.parametrize(
    "declared", ["TIMESTAMPTZ", "timestamp with time zone", "VARCHAR"]
)
def test_select_text_parts_preserves_the_default(declared: str) -> None:
    default = readers._select_text("instant", declared)
    assert default == (
        "strftime(\"instant\" AT TIME ZONE 'UTC', '%Y-%m-%dT%H:%M:%SZ') AS \"instant\""
        if declared != "VARCHAR"
        else 'CAST("instant" AS VARCHAR) AS "instant"'
    )
    expected = (
        "strftime(\"instant\" AT TIME ZONE 'UTC', '%Y-%m-%dT%H:%M:%S.%fZ') AS \"instant\""
        if declared != "VARCHAR"
        else default
    )
    try:
        selected = readers._select_text("instant", declared, parts=True)
    except TypeError as exc:
        selected = type(exc).__name__
    assert selected == expected
    assert readers._select_text("instant", declared, parts=False) == default
