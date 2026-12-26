"""The door of the movement generator: each handed value has its declared type.

The callers are the steps of the same process and hand plain values. A row, a
mapping or a text of another type, a number without an end and a number that the
feed cannot store are refused here, before anything is compared, added or looked
up. A refusal is raised outside every handler and names no value.
"""

import json
from collections.abc import Callable, Mapping
from dataclasses import fields
from decimal import Decimal
from pathlib import Path
from typing import cast

import yaml

from eii_custodian.mobility.models import (
    COUNT_LIMIT,
    PLACES_LIMIT,
    WHOLE_LIMIT,
    MobilityRefusal,
)


def text(value: object) -> str:
    """A name or a code: never empty, and without blanks around it."""
    if type(value) is not str or not value or value != value.strip():
        raise MobilityRefusal("input_shape")
    return value


def whole(value: object) -> int:
    """A cell, an hour or a count of devices, within the stored 64-bit type."""
    if type(value) is not int or value >= WHOLE_LIMIT:
        raise MobilityRefusal("input_shape")
    if value < 0:
        raise MobilityRefusal("negative_count")
    return value


def number(value: object) -> Decimal:
    """A decimal number that the feed can store. Its sign is the caller's rule."""
    if type(value) is not Decimal or not value.is_finite():
        raise MobilityRefusal("negative_count")
    if value == 0:
        return value
    exponent = cast("int", value.as_tuple().exponent)
    if exponent < -PLACES_LIMIT or value.copy_abs() >= COUNT_LIMIT:
        raise MobilityRefusal("negative_count")
    return value


def _flag(value: object) -> bool:
    if type(value) is not bool:
        raise MobilityRefusal("input_shape")
    return value


def _number_or_none(value: object) -> Decimal | None:
    return None if value is None else number(value)


# What the YAML reader raises for a tagged scalar that it cannot turn into a value.
UNREAD_SCALARS = (ValueError, LookupError, AttributeError, OverflowError)
READERS: tuple[tuple[object, Callable[[object], object]], ...] = (
    (str, text),
    (int, whole),
    (bool, _flag),
    (Decimal, number),
    (Decimal | None, _number_or_none),
)


def typed_rows[Row](rows: object, kind: type[Row]) -> tuple[Row, ...]:
    """A tuple of rows of exactly this type, each field of its declared type.

    A subclass could carry a field of a person. A field that is itself a tuple
    of rows is read by its own call.
    """
    if type(rows) is not tuple:
        raise MobilityRefusal("input_shape")
    for row in rows:
        if type(row) is not kind:
            raise MobilityRefusal("person_row")
        for item in fields(row):
            for declared, read in READERS:
                if item.type == declared:
                    read(getattr(row, item.name))
    return cast("tuple[Row, ...]", rows)


def typed_mapping(value: object) -> dict[object, object]:
    """The entries of a mapping. A list of pairs would lose a key it holds twice."""
    if not isinstance(value, Mapping):
        raise MobilityRefusal("input_shape")
    return dict(value)


def once(keys: tuple[object, ...]) -> None:
    """A repeated key would replace a number, or count its people twice."""
    if len(set(keys)) != len(keys):
        raise MobilityRefusal("repeated_row")


def file_path(value: object) -> Path:
    """A path. A text would fail at its first use with an error of its own."""
    if not isinstance(value, Path):
        raise MobilityRefusal("input_shape")
    return value


def read_text(path: Path) -> str:
    """Read an input. A failure is a fixed code with no path and no source text."""
    try:
        return path.read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        pass
    raise MobilityRefusal("input_unreadable")


def read_json(source: str, reason: str) -> object:
    """Parse JSON text whose members each stand once."""
    try:
        return cast("object", json.loads(source, object_pairs_hook=_members_once))
    except (ValueError, RecursionError):
        # JSONDecodeError is a ValueError, and so is a number with too many digits.
        pass
    raise MobilityRefusal(reason)


def read_yaml(source: str) -> object:
    """Parse YAML text whose keys each stand once and that does not hold itself."""
    try:
        node = yaml.compose(source, Loader=yaml.SafeLoader)
        _keys_once(node)
        return cast("object", yaml.safe_load(source))
    except (yaml.YAMLError, *UNREAD_SCALARS, RecursionError):
        pass
    raise MobilityRefusal("input_unparsable")


def _members_once(pairs: list[tuple[str, object]]) -> dict[str, object]:
    found = dict(pairs)
    if len(found) != len(pairs):
        raise ValueError
    return found


def _keys_once(node: object) -> None:
    """A node that holds itself never ends here, and ends as a RecursionError."""
    if isinstance(node, yaml.MappingNode):
        keys = [(key.tag, key.value) for key, _value in node.value if _is_scalar(key)]
        if len(set(keys)) != len(keys):
            raise ValueError
        for key, value in node.value:
            _keys_once(key)
            _keys_once(value)
    elif isinstance(node, yaml.SequenceNode):
        for item in node.value:
            _keys_once(item)


def _is_scalar(node: object) -> bool:
    return isinstance(node, yaml.ScalarNode)
