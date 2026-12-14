"""The bounded phase reader equals json.loads, hashes every byte and skips rows (2026-11-25 OOM)."""

from __future__ import annotations

import hashlib
import io
import json
from decimal import Decimal
from typing import Any, BinaryIO

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.release import phase_stream
from eii_custodian.release.phase_stream import _CHUNK, _REFUSED, _members, _Text

RECORD = {
    "method": "public-assembly.frame",
    "files": {"a/b.json": "0" * 64},
    "tables": {
        "pub_keep": [{"v": Decimal("12345.678"), "n": 123456789, "s": 'قطر "q"\\'}],
        "pub_drop": [{"v": 1}, {"v": [1, 2, {"x": None}]}, {"v": True}],
        "pub_empty": [],
        "pub_odd": {"not": "rows"},
    },
    "zz_after": [1, 2.5, -0, 1e3, "end"],
}


def body(value, **kw):
    return json.dumps(value, default=str, **kw).encode()


@pytest.mark.parametrize("chunk", [1, 2, 3, 7, 64, 1 << 20])
@pytest.mark.parametrize("indent", [None, 1])
def test_reader_equals_json_loads_for_any_chunk_size(chunk, indent):
    raw = json.dumps(
        RECORD, default=lambda d: float(d), indent=indent, ensure_ascii=False
    ).encode()
    record, digest, dropped = phase_stream.read(io.BytesIO(raw), chunk=chunk)
    assert record == json.loads(raw, parse_float=Decimal)
    assert digest == hashlib.sha256(raw).hexdigest()
    assert dropped == {}


@pytest.mark.parametrize("chunk", [1, 5, 1 << 20])
def test_skipped_rows_are_counted_dropped_and_still_hashed(chunk):
    raw = json.dumps(RECORD, default=lambda d: float(d)).encode()
    record, digest, dropped = phase_stream.read(
        io.BytesIO(raw),
        frozenset({"pub_drop", "pub_empty", "pub_odd", "pub_absent"}),
        chunk=chunk,
    )
    expected = json.loads(raw, parse_float=Decimal)
    del expected["tables"]["pub_drop"], expected["tables"]["pub_empty"]
    assert record == expected
    assert dropped == {"pub_drop": 3, "pub_empty": 0}
    # A skipped name that is not a row list is kept as stored, for the producer to refuse.
    assert record["tables"]["pub_odd"] == {"not": "rows"}
    assert digest == hashlib.sha256(raw).hexdigest()


def test_only_the_top_level_tables_member_is_skipped():
    raw = body({"report": {"pub_drop": [{"v": 1}]}, "tables": {"pub_drop": [{"v": 1}]}})
    record, _digest, dropped = phase_stream.read(
        io.BytesIO(raw), frozenset({"pub_drop"}), chunk=3
    )
    assert record == {"report": {"pub_drop": [{"v": 1}]}, "tables": {}}
    assert dropped == {"pub_drop": 1}


def test_a_leading_byte_order_mark_is_accepted_as_json_loads_does():
    raw = b"\xef\xbb\xbf" + body({"a": 1})
    assert json.loads(raw) == {"a": 1}
    assert phase_stream.read(io.BytesIO(raw), chunk=1)[0] == {"a": 1}


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"[1]",
        b'"text"',
        b'{"a": 1} {"b": 2}',
        b'{"a": 1',
        b'{"a" 1}',
        b'{"a": 1,}',
        b"{1: 2}",
        b'{"tables": {"pub_drop": [{"v": 1} {"v": 2}]}}',
        b'{"tables": {"pub_drop": [{"v": 1},]}}',
        b'{"tables": {"pub_drop": [{"v": 1}',
        b'{"a": "\xff"}',
        b'{"a": NaN',
        b'{"a": 12',
    ],
)
@pytest.mark.parametrize("chunk", [1, 4, 1 << 20])
def test_a_malformed_record_is_refused(raw, chunk):
    with pytest.raises(ValueError, match=r"^producer_schema_refused$"):
        phase_stream.read(io.BytesIO(raw), frozenset({"pub_drop"}), chunk=chunk)


JSON = st.recursive(
    st.none()
    | st.booleans()
    | st.integers()
    | st.text(max_size=8)
    | st.decimals(allow_nan=False, allow_infinity=False, places=4),
    lambda inner: (
        st.lists(inner, max_size=4)
        | st.dictionaries(st.text(max_size=5), inner, max_size=4)
    ),
    max_leaves=20,
)


@settings(max_examples=150, deadline=None)
@given(
    st.dictionaries(st.text(max_size=6), JSON, max_size=4),
    st.dictionaries(
        st.sampled_from(["pub_a", "pub_b", "pub_c"]),
        st.lists(JSON, max_size=4),
        max_size=3,
    ),
    st.integers(min_value=1, max_value=9),
)
def test_any_record_reads_as_json_loads_minus_the_skipped_tables(top, tables, chunk):
    value = {**top, "tables": tables}
    raw = json.dumps(value, default=str, ensure_ascii=False).encode()
    record, digest, dropped = phase_stream.read(
        io.BytesIO(raw), frozenset({"pub_b"}), chunk=chunk
    )
    expected = json.loads(raw, parse_float=Decimal)
    rows = expected["tables"].pop("pub_b", None)
    assert record == expected
    assert dropped == ({} if rows is None else {"pub_b": len(rows)})
    assert digest == hashlib.sha256(raw).hexdigest()


def _measure_kept_table(row_count):
    chunk = 4096
    row = {"text": "invented-row-" * 12, "value": 12345.678, "ok": True}
    raw = body({"tables": {"pub_keep": [row] * row_count}})
    work = 0
    window = 0
    decode = phase_stream._DECODER.raw_decode
    fill = phase_stream._Text.fill

    def counted_decode(buffer, position=0):
        nonlocal work
        work += len(buffer)
        return decode(buffer, position)

    def measured_fill(text):
        nonlocal window
        result = fill(text)
        window = max(window, len(text.buffer))
        return result

    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(phase_stream._DECODER, "raw_decode", counted_decode)
        patch.setattr(phase_stream._Text, "fill", measured_fill)
        record, digest, dropped = phase_stream.read(io.BytesIO(raw), chunk=chunk)
    assert record == json.loads(raw, parse_float=Decimal)
    assert digest == hashlib.sha256(raw).hexdigest()
    assert dropped == {}
    return {"rows": row_count, "work": work, "window": window, "row": len(body(row))}


@pytest.mark.parametrize("bound", ["work", "window"])
def test_kept_table_linear_work_and_bounded_window(bound):
    small = _measure_kept_table(256)
    large = _measure_kept_table(16 * 256)
    print(json.dumps({"small": small, "large": large}, sort_keys=True))
    if bound == "work":
        assert large["work"] <= 20 * small["work"]
    else:
        assert large["window"] <= 3 * 4096 + large["row"]


# Frozen read from 8495fe32; _Text and _members are unchanged by this task.
def _original_read(
    stream: BinaryIO, skip: frozenset[str] = frozenset(), *, chunk: int = _CHUNK
) -> tuple[dict[str, Any], str, dict[str, int]]:
    """The record without the rows of ``skip``, its SHA-256 and the dropped row counts.

    A skipped table is absent from ``tables``; its row count is returned instead.
    A skipped name whose value is not a list of rows is kept as stored, so the
    producer refuses it by its own rules.
    """
    text = _Text(stream, chunk)
    dropped: dict[str, int] = {}

    def rows(name: str) -> Any:
        if name not in skip or text.peek() != "[":
            return text.value()
        text.take("[")
        count = 0
        if text.peek() == "]":
            text.position += 1
        else:
            while True:
                text.value()
                count += 1
                char = text.peek()
                text.position += 1
                if char == "]":
                    break
                if char != ",":
                    raise ValueError(_REFUSED)
        dropped[name] = count
        return None

    def top(key: str) -> Any:
        if key == "tables" and text.peek() == "{":
            dropped.clear()
            kept = _members(text, rows)
            return {name: value for name, value in kept.items() if name not in dropped}
        return text.value()

    try:
        if text.peek() != "{":
            raise ValueError(_REFUSED)
        record = _members(text, top)
        if text.peek() != "":
            raise ValueError(_REFUSED)
    except (ValueError, UnicodeError, RecursionError):
        raise ValueError(_REFUSED) from None
    return record, text.digest.hexdigest(), dropped


ORACLE_JSON = JSON | st.floats(allow_nan=False, allow_infinity=False)


def _read_outcome(reader, raw, skip, chunk):
    try:
        return "returned", reader(io.BytesIO(raw), skip, chunk=chunk)
    except ValueError as error:
        assert str(error) == "producer_schema_refused"
        return "refused", str(error)


@settings(max_examples=200, derandomize=True, deadline=None)
@given(
    top=st.dictionaries(st.text(max_size=6), ORACLE_JSON, max_size=3),
    tables=st.dictionaries(
        st.sampled_from(["pub_a", "pub_b", "pub_c"]),
        ORACLE_JSON | st.lists(ORACLE_JSON, max_size=4),
        max_size=3,
    ),
    chunk=st.integers(min_value=1, max_value=64),
    skip=st.frozensets(st.sampled_from(["pub_a", "pub_b", "pub_c", "absent"])),
    ascii_only=st.booleans(),
)
def test_reader_matches_frozen_original(top, tables, chunk, skip, ascii_only):
    raw = json.dumps(
        {**top, "tables": tables}, default=str, ensure_ascii=ascii_only
    ).encode()
    cases = [
        raw,
        raw[:-1],  # Remove only the closing brace.
        raw + b" {}",  # Add only trailing data.
        b"[" + raw + b"]",  # Change only the top-level type.
        b'{"context":' + raw + b',"tables":{"pub_a":[{};{}]}}',
    ]
    for index, case in enumerate(cases):
        outcome = _read_outcome(phase_stream.read, case, skip, chunk)
        assert outcome == _read_outcome(_original_read, case, skip, chunk)
        if index:
            assert outcome == ("refused", "producer_schema_refused")


@pytest.mark.parametrize("chunk", range(1, 65))
@pytest.mark.parametrize("skip", [frozenset(), frozenset({"pub_a"})])
@pytest.mark.parametrize(
    "raw",
    [
        b'{"tables":{"pub_a":[1.25e+12,-0.0125,true,false,null]}}',
        body({"tables": {"pub_a": [{"v": 'قطر "q"\\'}, [True, None, 1.25e-12]]}}),
        b'{"tables":{"pub_a":[{}]}',
        b'{"tables":{"pub_a":[{}]}} {}',
        b'[{"tables":{"pub_a":[{}]}}]',
        b'{"tables":{"pub_a":[{};{}]}}',
    ],
)
def test_boundary_and_refusal_parity_with_original(raw, skip, chunk):
    assert _read_outcome(phase_stream.read, raw, skip, chunk) == _read_outcome(
        _original_read, raw, skip, chunk
    )


@pytest.mark.parametrize("skip", [frozenset(), frozenset({"pub_keep"})])
def test_table_separator_refuses_with_specific_reason(skip):
    raw = b'{"tables":{"pub_keep":[{};{}]}}'
    with pytest.raises(ValueError, match=r"^producer_schema_refused$"):
        phase_stream.read(io.BytesIO(raw), skip, chunk=1)


def _on_nested_decoder_stack(check):
    """Leave a small real C-stack budget without changing interpreter settings."""
    decoder = json.JSONDecoder()

    def accepts(depth):
        try:
            decoder.raw_decode("[" * depth + "0" + "]" * depth)
            return True
        except RecursionError:
            return False

    low, high = 0, 1
    while accepts(high):
        low, high = high, high * 2
    while high - low > 1:
        middle = (low + high) // 2
        if accepts(middle):
            low = middle
        else:
            high = middle
    # This is caller-stack headroom, not an assumed reader refusal boundary.
    depth = max(0, low - 512)
    json.JSONDecoder(parse_int=lambda _: check() or 0).raw_decode(
        "[" * depth + "0" + "]" * depth
    )


@pytest.mark.parametrize("chunk", [1, 7, _CHUNK])
@pytest.mark.parametrize("second", [False, True])
@pytest.mark.parametrize("skip", [frozenset(), frozenset({"pub_keep"})])
@pytest.mark.parametrize("opening,closing", [(b"[", b"]"), (b'{"a":', b"}")])
def test_nesting_boundary_matches_frozen_original(
    chunk, second, skip, opening, closing
):
    _on_nested_decoder_stack(
        lambda: _check_nesting_boundary(chunk, second, skip, opening, closing)
    )


def _check_nesting_boundary(chunk, second, skip, opening, closing):
    def outcome(reader, depth, read_chunk=chunk):
        row = opening * depth + b"null" + closing * depth
        raw = b'{"tables":{"pub_keep":[' + (b"null," if second else b"") + row + b"]}}"
        return _read_outcome(reader, raw, skip, read_chunk)[0]

    low, high = 0, 1
    # Find a fast full-window bracket, then measure this chunk's own boundary:
    # an incomplete row can exhaust the decoder before its final byte arrives.
    for read_chunk in dict.fromkeys([_CHUNK, chunk]):
        if read_chunk == _CHUNK:
            while outcome(_original_read, high, read_chunk) == "returned":
                low, high = high, high * 2
        else:
            span = 1
            while outcome(_original_read, max(0, low - span), read_chunk) != "returned":
                span *= 2
            low = max(0, low - span)
            while outcome(_original_read, high, read_chunk) == "returned":
                high *= 2
        while high - low > 1:
            middle = (low + high) // 2
            if outcome(_original_read, middle, read_chunk) == "returned":
                low = middle
            else:
                high = middle
    print(
        json.dumps(
            {
                "opening": opening.decode(),
                "second": second,
                "skip": bool(skip),
                "chunk": chunk,
                "first_refused_depth": high,
            },
            sort_keys=True,
        )
    )
    for depth in (high - 1, high, high + 1):
        expected = outcome(_original_read, depth)
        assert expected == ("returned" if depth < high else "refused")
        assert outcome(phase_stream.read, depth) == expected
