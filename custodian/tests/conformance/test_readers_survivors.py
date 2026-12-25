"""Independent reader outcomes for the mutation survivors of S4-T01.

The engine casts table cells to VARCHAR before returning them, so Boolean and
Decimal conversion branches need direct inputs. Metadata decoding is exercised
through the public reader with a driver double that returns both supported
representations. Expectations below are literals, not a reference reader.
"""

from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from builders import write_parquet

from eii_custodian.conformance import readers


def test_failure_keeps_the_exception_message() -> None:
    failure = readers.ReadFailure("ROW_WIDTH")
    assert failure.reason == "ROW_WIDTH"
    assert failure.args == ("ROW_WIDTH",)
    assert str(failure) == "ROW_WIDTH"


def test_csv_consumes_utf8_bom(tmp_path: Path) -> None:
    path = tmp_path / "invented.csv"
    path.write_bytes(b"\xef\xbb\xbflabel,count\r\ninvented,2\r\n")
    assert readers.read_csv_table(path) == (
        ("label", "count"),
        ({"label": "invented", "count": "2"},),
    )


def test_csv_keeps_a_quoted_crlf(tmp_path: Path) -> None:
    path = tmp_path / "invented.csv"
    path.write_bytes(b'label\r\n"invented\r\ncontinuation"\r\n')
    assert readers.read_csv_table(path) == (
        ("label",),
        ({"label": "invented\r\ncontinuation"},),
    )


def test_csv_keeps_a_quoted_lf(tmp_path: Path) -> None:
    path = tmp_path / "invented.csv"
    path.write_bytes(b'label\n"invented\ncontinuation"\n')
    assert readers.read_csv_table(path) == (
        ("label",),
        ({"label": "invented\ncontinuation"},),
    )


@pytest.mark.parametrize("separator", [b"\r", b"\n"], ids=["cr", "lf"])
def test_csv_bare_line_break_ends_a_record(tmp_path: Path, separator: bytes) -> None:
    path = tmp_path / "invented.csv"
    path.write_bytes(separator.join([b"label", b"invented", b"continuation", b""]))
    assert readers.read_csv_table(path) == (
        ("label",),
        ({"label": "invented"}, {"label": "continuation"}),
    )


def test_csv_unterminated_quoted_field_is_unreadable(tmp_path: Path) -> None:
    path = tmp_path / "invented.csv"
    path.write_bytes(b'label\r\n"invented\r\ncontinuation\r\n')
    with pytest.raises(readers.ReadFailure) as caught:
        readers.read_csv_table(path)
    assert caught.value.reason == "UNREADABLE"


@pytest.mark.parametrize(
    "content",
    [
        b'label\r\n"SYN-invented"continuation\r\n',
        b'label\r\n"SYN-invented" \r\n',
    ],
    ids=["text-after-closing-quote", "space-after-closing-quote"],
)
def test_csv_refuses_characters_after_a_closing_quote(
    tmp_path: Path, content: bytes
) -> None:
    path = tmp_path / "invented.csv"
    path.write_bytes(content)
    with pytest.raises(readers.ReadFailure) as caught:
        readers.read_csv_table(path)
    assert caught.value.reason == "UNREADABLE"


@pytest.mark.parametrize(
    "separator",
    ["\v", "\f", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"],
    ids=["vt", "ff", "fs", "gs", "rs", "nel", "ls", "ps"],
)
@pytest.mark.parametrize("quoted", [False, True], ids=["unquoted", "quoted"])
def test_csv_keeps_non_record_line_boundaries_in_fields(
    tmp_path: Path, separator: str, quoted: bool
) -> None:
    path = tmp_path / "invented.csv"
    field = f"SYN-invented{separator}continuation"
    if quoted:
        field = f'"{field}"'
    path.write_bytes(f"label\r\n{field}\r\n".encode())
    assert readers.read_csv_table(path) == (
        ("label",),
        ({"label": f"SYN-invented{separator}continuation"},),
    )


@pytest.mark.parametrize("content", [b"", b"\xef\xbb\xbf"], ids=["empty", "bom"])
def test_csv_empty_file_has_no_header_or_records(
    tmp_path: Path, content: bytes
) -> None:
    path = tmp_path / "invented.csv"
    path.write_bytes(content)
    assert readers.read_csv_table(path) == ((), ())


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (True, "true"),
        (False, "false"),
        (Decimal("1E+3"), "1000"),
        (Decimal("1.2500"), "1.2500"),
        (Decimal("-0.00"), "-0.00"),
        (None, ""),
    ],
)
def test_cell_text_has_exact_boolean_and_fixed_decimal_spelling(
    value: object, expected: str
) -> None:
    assert readers._cell_text(value) == expected


def test_uppercase_x_is_an_ordinary_column_name(tmp_path: Path) -> None:
    path = tmp_path / "invented.parquet"
    write_parquet(path, ("X",), [{"X": "invented"}])
    assert readers.read_parquet_table(path) == (
        ("X",),
        ({"X": "invented"},),
        ("VARCHAR",),
    )


@pytest.mark.parametrize("candidate", [object(), int, ValueError, None])
def test_driver_error_must_be_an_exception_class(candidate: object) -> None:
    expected = ValueError if candidate is ValueError else OSError
    assert readers._duckdb_error(SimpleNamespace(Error=candidate)) is expected


def test_a_driver_without_error_uses_oserror() -> None:
    assert readers._duckdb_error(SimpleNamespace()) is OSError


class _MetadataConnection:
    """Driver boundary: text and bytes are both accepted metadata values."""

    def execute(self, _statement: str, _parameters: list[str]) -> Any:
        return self

    def fetchall(self) -> list[tuple[object, object]]:
        return [("invented", "text"), (b"encoded", b"bytes"), (7, 12)]

    def close(self) -> None:
        pass


def test_metadata_keeps_text_bytes_and_nontext_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    driver = SimpleNamespace(connect=_MetadataConnection, Error=OSError)
    monkeypatch.setattr(readers.importlib, "import_module", lambda _name: driver)
    with readers.ParquetReader() as reader:
        assert reader.kv(tmp_path / "invented.parquet") == {
            "invented": "text",
            "encoded": "bytes",
            "7": "12",
        }


@pytest.mark.parametrize("declared", ["TIMESTAMPTZ", "timestamp with time zone"])
def test_both_zoned_timestamp_declarations_select_utc(declared: str) -> None:
    # DESCRIBE canonicalises the short alias, hence a direct declaration input.
    assert readers._select_text("stamp", declared) == (
        "strftime(\"stamp\" AT TIME ZONE 'UTC', '%Y-%m-%dT%H:%M:%SZ') AS \"stamp\""
    )
