"""The confirmed byte bounds of the sources handed over to the world build.

The reader takes the bytes of one file and returns an immutable table. A null
bound is a valid row that says the lead has not confirmed it. Every other
refusal is the closed word of this reader, with no row, path or earlier error.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from types import MappingProxyType
from typing import NoReturn, cast

import yaml

from eii_custodian.mobility.door import UNREAD_SCALARS, YAML_MAPPING, YAML_TEXT
from eii_custodian.worldgen.employment.inputs import WorldRefusal

KEYS = frozenset(
    {
        "fc_register",
        "events_visit_qatar",
        "weather_openmeteo/2024-2025/point",
    }
)
FIELDS = frozenset({"byte_bound", "confirmed_on", "evidence", "fills"})
REFUSAL = "handed_sources"
YAML_NULL = "tag:yaml.org,2002:null"
YAML_INT = "tag:yaml.org,2002:int"
DAY_TAGS = frozenset({YAML_TEXT, "tag:yaml.org,2002:timestamp"})


@dataclass(frozen=True, slots=True)
class HandedRow:
    """One source: its bound, the day and the evidence, and the table it fills."""

    byte_bound: int | None
    confirmed_on: date | None
    evidence: str | None
    fills: str


@dataclass(frozen=True, slots=True)
class HandedSources:
    """The rows of one read, keyed by the registry name of each source."""

    rows: Mapping[str, HandedRow]


def _refuse() -> NoReturn:
    raise WorldRefusal(REFUSAL) from None


def _document(body: bytes) -> yaml.Node:
    try:
        node = yaml.compose(body.decode(), Loader=yaml.SafeLoader)
    except (UnicodeError, yaml.YAMLError, *UNREAD_SCALARS, RecursionError):
        node = None
    if node is None:
        _refuse()
    return node


def _text(node: object) -> str | None:
    if isinstance(node, yaml.ScalarNode) and node.tag == YAML_TEXT:
        return cast(str, node.value)
    return None


def _mapping(node: object) -> dict[str, yaml.Node]:
    if not isinstance(node, yaml.MappingNode) or node.tag != YAML_MAPPING:
        _refuse()
    fields: dict[str, yaml.Node] = {}
    for key, value in node.value:
        name = _text(key)
        if name is None or name in fields:
            _refuse()
        fields[name] = value
    return fields


def _null(node: yaml.Node) -> bool:
    return isinstance(node, yaml.ScalarNode) and node.tag == YAML_NULL


def _bound(node: yaml.Node) -> int | None:
    if _null(node):
        return None
    if not isinstance(node, yaml.ScalarNode) or node.tag != YAML_INT:
        _refuse()
    try:
        value = int(node.value)
    except ValueError:
        value = 0  # refused below, so that the refusal holds no earlier error
    if value <= 0:
        _refuse()
    return value


def _day(node: yaml.Node) -> date | None:
    if _null(node):
        return None
    if not isinstance(node, yaml.ScalarNode) or node.tag not in DAY_TAGS:
        _refuse()
    try:
        parsed = date.fromisoformat(node.value)
    except ValueError:
        parsed = None  # refused below, so that the refusal holds no earlier error
    # A week date or a day without its dashes is no day of this file.
    if parsed is None or parsed.isoformat() != node.value:
        _refuse()
    return parsed


def _words(node: yaml.Node) -> str | None:
    if _null(node):
        return None
    text = _text(node)
    if text is None or not text.strip():
        _refuse()
    return text


def _fills(node: yaml.Node) -> str:
    text = _text(node)
    if text is None or not text.strip():
        _refuse()
    return text


def _row(node: yaml.Node) -> HandedRow:
    fields = _mapping(node)
    if fields.keys() != FIELDS:
        _refuse()
    bound = _bound(fields["byte_bound"])
    day = _day(fields["confirmed_on"])
    evidence = _words(fields["evidence"])
    fills = _fills(fields["fills"])
    confirmed = bound is not None
    if confirmed != (day is not None) or confirmed != (evidence is not None):
        _refuse()
    return HandedRow(bound, day, evidence, fills)


def read_handed_sources(body: bytes) -> HandedSources:
    """Read the handed-over bounds. A null bound is a valid unconfirmed row."""
    if type(body) is not bytes:
        _refuse()
    rows = _mapping(_document(body))
    if rows.keys() != KEYS:
        _refuse()
    held = {key: _row(node) for key, node in rows.items()}
    return HandedSources(MappingProxyType(held))
