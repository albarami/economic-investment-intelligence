"""Read one stored phase record in bounded memory (the 2026-11-25 OOM).

A phase record is one JSON object of several gigabytes. ``json.loads`` of the
whole body held the bytes, the text and every decoded row at once; one record
passed a 32 GiB cap on its own. This reader decodes the record chunk by chunk:
each top-level value and each stored table row is decoded with the standard
decoder (``parse_float=Decimal``, as ``producer._decode``). Kept rows retain
the enclosing table list's decoder depth, matching the frozen reader's refusal
boundary. The rows of a table named in ``skip`` are decoded one at a time, counted
and dropped. The SHA-256 is taken over every byte read, which is the whole file.

Any fault of the body is refused as ``producer_schema_refused``.
"""

from __future__ import annotations

import codecs
import hashlib
import json
import re
from collections.abc import Callable
from decimal import Decimal
from typing import Any, BinaryIO

_DECODER = json.JSONDecoder(parse_float=Decimal)
_SPACE = re.compile(r"[ \t\n\r]*")
_NUMBER_END = re.compile(r"[^0-9.eE+-]")
_CHUNK = 16 << 20
_REFUSED = "producer_schema_refused"


class _Text:
    """A sliding window of decoded text over a binary stream."""

    def __init__(self, stream: BinaryIO, chunk: int) -> None:
        self._stream = stream
        self._chunk = chunk
        self._decoder = codecs.getincrementaldecoder("utf-8")()
        self._started = False
        self.digest = hashlib.sha256()
        self.size = 0
        self.buffer = ""
        self.position = 0
        self.ended = False

    def fill(self) -> bool:
        """Append the next chunk; False once the stream is exhausted."""
        if self.ended:
            return False
        data = self._stream.read(self._chunk)
        self.digest.update(data)
        self.size += len(data)
        text = self._decoder.decode(data, final=not data)
        if not data:
            self.ended = True
        if not self._started and text:
            self._started = True
            # json.loads of bytes accepts a leading UTF-8 byte-order mark.
            if text.startswith("﻿"):
                text = text[1:]
        self.buffer = self.buffer[self.position :] + text
        self.position = 0
        return bool(data) or bool(text)

    def peek(self) -> str:
        while True:
            self.position = _SPACE.match(self.buffer, self.position).end()  # type: ignore[union-attr]
            if self.position < len(self.buffer) or not self.fill():
                break
        return self.buffer[self.position : self.position + 1]

    def take(self, char: str) -> None:
        if self.peek() != char:
            raise ValueError(_REFUSED)
        self.position += 1

    def value(self, *, enclosing_list: bool = False) -> Any:
        self.peek()
        while True:
            try:
                value, end = _DECODER.raw_decode(self.buffer, self.position)
            except json.JSONDecodeError:
                if enclosing_list:
                    # Incomplete rows must spend the same list level, too.
                    try:
                        _DECODER.raw_decode("[" + self.buffer[self.position :])
                    except json.JSONDecodeError:
                        pass
                if self.fill():
                    continue
                raise ValueError(_REFUSED) from None
            # A number or literal at the window's end may continue in the next chunk.
            if end == len(self.buffer) and self.fill():
                continue
            if enclosing_list:
                # Locate one row above, then restore the table's one list level
                # at the same decoder call depth as the frozen reader.
                wrapped, _ = _DECODER.raw_decode(
                    "[" + self.buffer[self.position : end] + "]"
                )
                value = wrapped[0]
            self.position = end
            return value


def _members(text: _Text, member: Callable[[str], Any]) -> dict[str, Any]:
    text.take("{")
    result: dict[str, Any] = {}
    if text.peek() == "}":
        text.position += 1
        return result
    while True:
        key = text.value()
        if type(key) is not str:
            raise ValueError(_REFUSED)
        text.take(":")
        result[key] = member(key)
        char = text.peek()
        text.position += 1
        if char == "}":
            return result
        if char != ",":
            raise ValueError(_REFUSED)


def read(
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
        if text.peek() != "[":
            return text.value()
        text.take("[")
        count = 0
        kept: list[Any] = []
        if text.peek() == "]":
            text.position += 1
        else:
            while True:
                # A bare number can decode a prefix before a partial decimal or
                # exponent. Keep the unchanged value() rule; load its terminator
                # first for kept rows, as decoding the enclosing list used to do.
                if name not in skip and text.peek() in tuple("-0123456789"):
                    start = text.position
                    while _NUMBER_END.search(text.buffer, start) is None:
                        start = len(text.buffer) - text.position
                        if not text.fill():
                            break
                row = text.value(enclosing_list=name not in skip)
                if name not in skip:
                    kept.append(row)
                count += 1
                char = text.peek()
                text.position += 1
                if char == "]":
                    break
                if char != ",":
                    raise ValueError(_REFUSED)
        if name in skip:
            dropped[name] = count
            return None
        # Preserve value()'s read-ahead after a kept list at the window end.
        if text.position == len(text.buffer):
            text.fill()
        return kept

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
