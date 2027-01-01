"""Invented extracts only; no comparison was run."""

import builtins
import csv
import io
import os
from collections.abc import Callable
from importlib import import_module
from pathlib import Path
from typing import Any, cast

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.stock import build_december_stock
from eii_custodian.worldgen.register.company_extract import read_company_extract

# Independent expectations from decision 0074 items 1 and 6.
WORLD = (
    "company_name",
    "registration_number",
    "establishment_identity_number",
    "address",
    "financial_centre_link",
    "size_band",
)
ACTIVITY = ("activity", "activity_group", "sector")
READERS = ("world_build", "counting")
FORBIDDEN = (
    "staff_count",
    "nationality_count",
    "job_title",
    "salary",
    "wage_threshold",
    "عدد_العاملين",
    "عدد_الجنسية",
    "المسمى_الوظيفي",
    "الراتب",
    "حد_الأجر",
)


def csv_bytes(rows: list[tuple[str, ...]]) -> bytes:
    output = io.StringIO(newline="")
    csv.writer(output, lineterminator="\r\n").writerows(rows)
    return output.getvalue().encode("utf-8")


@pytest.mark.parametrize("reader", READERS)
def test_reader_accepts_every_subset_and_order(tmp_path: Path, reader: str) -> None:
    columns = WORLD + (ACTIVITY if reader == "counting" else ())
    path = tmp_path / "SYN-extract.csv"
    for mask in range(1, 1 << len(columns)):
        selected = tuple(c for i, c in enumerate(columns) if mask & (1 << i))
        for ordered in (selected, selected[::-1]):
            values = tuple("SYN-" + c for c in ordered)
            path.write_bytes(csv_bytes([ordered, values]))
            result = read_company_extract(path, reader)
            assert result.columns == ordered
            assert result.rows == (values,)


@pytest.mark.parametrize("reader", READERS)
@pytest.mark.parametrize(
    "column",
    FORBIDDEN
    + tuple(
        variant
        for c in WORLD + ACTIVITY
        for variant in (c + "_extra", c.upper(), " " + c, c + " ")
    ),
)
def test_forbidden_columns(tmp_path: Path, reader: str, column: str) -> None:
    path = tmp_path / "SYN-extract.csv"
    path.write_bytes(csv_bytes([("company_name", column), ("SYN-firm", "SYN-secret")]))
    with pytest.raises(WorldRefusal, match=r"^extract_header$"):
        read_company_extract(path, reader)


@pytest.mark.parametrize("column", ACTIVITY)
def test_activity_only_for_counting(tmp_path: Path, column: str) -> None:
    path = tmp_path / "SYN-extract.csv"
    path.write_bytes(csv_bytes([(column,), ("SYN-activity",)]))
    with pytest.raises(WorldRefusal, match=r"^extract_header$"):
        read_company_extract(path, "world_build")
    assert read_company_extract(path, "counting").rows == (("SYN-activity",),)


class ByteSource(io.BytesIO):
    def __init__(self, header: bytes, explode: bool) -> None:
        super().__init__(header + b"SYN-row-must-not-be-read\n")
        self.header_length = len(header)
        self.delivered = 0
        self.explode = explode

    def read(self, size: int | None = -1) -> bytes:
        if self.explode and self.header_length and self.tell() >= self.header_length:
            raise AssertionError("row was requested")
        data = super().read(size)
        self.delivered += len(data)
        return data

    def readline(self, size: int | None = -1) -> bytes:
        size = -1 if size is None else size
        output = bytearray()
        while size < 0 or len(output) < size:
            byte = self.read(1)
            if not byte:
                break
            output.extend(byte)
            if byte == b"\n":
                break
        return bytes(output)


@pytest.mark.parametrize("reader", READERS)
@pytest.mark.parametrize("explode", (False, True))
@pytest.mark.parametrize(
    "header", (b"staff_count\n", b"company_name,company_name\n", b",\n", b"")
)
def test_header_refused_before_row_bytes(
    monkeypatch: pytest.MonkeyPatch,
    reader: str,
    explode: bool,
    header: bytes,
) -> None:
    source = ByteSource(header, explode)
    if not header:
        source = ByteSource(b"", explode)
        source.truncate(0)

    def open_source(self: Path, mode: str, *, buffering: int) -> ByteSource:
        assert mode == "rb" and buffering == 0
        return source

    monkeypatch.setattr(Path, "open", open_source)
    with pytest.raises(WorldRefusal, match=r"^extract_header$"):
        read_company_extract(Path("SYN-byte-source.csv"), reader)
    assert source.delivered == len(header)


@pytest.mark.parametrize(
    "header",
    (b"", b"\n", b",\n", b"company_name,company_name\n", b'"company_name\n', b"\xff\n"),
)
def test_bad_header(tmp_path: Path, header: bytes) -> None:
    path = tmp_path / "SYN-extract.csv"
    path.write_bytes(header)
    with pytest.raises(WorldRefusal, match=r"^extract_header$"):
        read_company_extract(path, "world_build")


@pytest.mark.parametrize(
    "reader", ("SYN-other", "", "WORLD_BUILD", " counting", None, [])
)
def test_unknown_reader_before_open(tmp_path: Path, reader: Any) -> None:
    with pytest.raises(WorldRefusal, match=r"^extract_reader$"):
        read_company_extract(tmp_path / "SYN-not-present.csv", reader)


@pytest.mark.parametrize(
    "row", (b"SYN-a,SYN-b\n", b"\n", b'"SYN-unclosed\n', b"\xff\n")
)
def test_bad_rows(tmp_path: Path, row: bytes) -> None:
    path = tmp_path / "SYN-extract.csv"
    path.write_bytes(b"company_name\n" + row)
    with pytest.raises(WorldRefusal, match=r"^extract_rows$"):
        read_company_extract(path, "world_build")


def test_io_refusal(tmp_path: Path) -> None:
    with pytest.raises(WorldRefusal, match=r"^extract_io$"):
        read_company_extract(tmp_path / "SYN-absent.csv", "counting")


@given(
    st.lists(
        st.text(alphabet=st.characters(exclude_categories=["Cs"]), max_size=80),
        min_size=1,
        max_size=9,
    )
)
@settings(deadline=None)
def test_text_round_trip(values: list[str]) -> None:
    columns = (WORLD + ACTIVITY)[: len(values)]
    raw = csv_bytes([columns, tuple(values)])
    source = io.BytesIO(raw)
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(Path, "open", lambda *args, **kwargs: source)
        result = read_company_extract(Path("SYN-generated.csv"), "counting")
    assert result.columns == columns
    assert result.rows == (tuple(values),)


def test_header_only_and_multiline_text(tmp_path: Path) -> None:
    path = tmp_path / "SYN-extract.csv"
    path.write_bytes(b"company_name,address\r\n")
    assert read_company_extract(path, "world_build").rows == ()
    path.write_bytes(
        csv_bytes([("company_name", "address"), ("SYN-شركة", '001\nSYN-place, "text"')])
    )
    assert read_company_extract(path, "world_build").rows == (
        ("SYN-شركة", '001\nSYN-place, "text"'),
    )


def test_silent_refusals_and_representations(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "SYN-hidden-path.csv"
    for header, reason in (
        ("staff_count", "extract_header"),
        ("company_name", "extract_rows"),
    ):
        path.write_bytes(csv_bytes([(header,), ("SYN-hidden-value", "SYN-extra")]))
        with pytest.raises(WorldRefusal, match="^" + reason + "$") as caught:
            read_company_extract(path, "world_build")
        surface = str(caught.value) + repr(caught.value)
        assert all(
            s not in surface for s in (header, "SYN-hidden-value", str(path), path.name)
        )
    path.write_bytes(csv_bytes([("company_name",), ("SYN-hidden-value",)]))
    result = read_company_extract(path, "world_build")
    assert str(result) == repr(result) == "CompanyExtract()"
    assert capsys.readouterr() == ("", "")


def assert_independent(draw: Callable[[], bytes], extract: Path) -> None:
    outputs = []
    for staff in ("0", "1", None):
        if staff is None:
            extract.unlink()
        else:
            extract.write_bytes(
                csv_bytes([("company_name", "staff_count"), ("SYN-firm", staff)])
            )
        outputs.append(draw())
    assert outputs[0] == outputs[1] == outputs[2], "extract affected draw"


def copying_standin(extract: Path) -> bytes:
    if not extract.exists():
        return b"SYN-absent"
    with extract.open(newline="", encoding="utf-8") as handle:
        return next(csv.DictReader(handle))["staff_count"].encode()


def test_copying_standin_is_caught(tmp_path: Path) -> None:
    extract = tmp_path / "SYN-count-extract.csv"
    with pytest.raises(AssertionError, match="extract affected draw"):
        assert_independent(lambda: copying_standin(extract), extract)


def test_stock_draw_independent_and_never_opens_extract(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    support = import_module("custodian.tests.test_worldgen_stock")
    inputs = cast(Callable[[Path], tuple[Any, ...]], support.stock_inputs)(tmp_path)
    record = support.stock_record(inputs[1])
    extract = tmp_path / "SYN-count-extract.csv"
    opened: list[str] = []
    outputs: list[Path] = []

    def track(opener: Callable[..., Any]) -> Callable[..., Any]:
        def tracked(file: Any, *args: Any, **kwargs: Any) -> Any:
            if isinstance(file, (str, bytes, os.PathLike)):
                opened.append(os.fsdecode(file))
            return opener(file, *args, **kwargs)

        return tracked

    def draw() -> bytes:
        destination = tmp_path / ("SYN-out-" + str(len(outputs)))
        outputs.append(destination)
        with monkeypatch.context() as patch:
            patch.setattr(builtins, "open", track(builtins.open))
            patch.setattr(io, "open", track(io.open))
            patch.setattr(os, "open", track(os.open))
            build_december_stock(
                *inputs,
                seed="SYN-seed",
                destination=destination,
                input_record=record,
            )
        return b"".join(p.read_bytes() for p in sorted(destination.iterdir()))

    assert_independent(draw, extract)
    assert opened
    assert str(extract) not in opened


@pytest.mark.parametrize(
    "value", ("SYN-a\rSYN-b", "", "00017", "SYN-a\r\nSYN-b", "SYN-" + "x" * 8192)
)
def test_text_fields_stay_exact(tmp_path: Path, value: str) -> None:
    path = tmp_path / "SYN-text.csv"
    path.write_bytes(csv_bytes([("company_name",), (value,)]))
    assert read_company_extract(path, "world_build").rows == ((value,),)
