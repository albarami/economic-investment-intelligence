"""Check the JSON Schema subset the pack's runner uses.

The subset is the keywords the schema files state: type, required,
additionalProperties, minimum, maximum, pattern, enum, format, precision
and scale. A keyword stated in a schema and ignored here would leave a hole.
"""

import datetime as dt
import json
import re
import sys
from decimal import Decimal
from functools import cache
from pathlib import Path
from typing import Any, cast

from eii_custodian.conformance.locate import repository_root

Schema = dict[str, Any]
_DECIMAL = re.compile(r"^-?[0-9]+(\.[0-9]+)?$")
_INTEGER = re.compile(r"^-?[0-9]+$")


def gender_structure_reason(schema: Schema, codes: tuple[str, ...] = ()) -> str | None:
    """Inspect actual key definitions and schema annotations (DAT-170)."""
    from eii_custodian.conformance.constants import GRAIN_KEYS, IDENTIFIER_COLUMNS
    from eii_custodian.conformance.release_tables import KEYS, REGISTRY

    keys = (
        *GRAIN_KEYS.values(),
        tuple(IDENTIFIER_COLUMNS),
        *KEYS.values(),
        *(table.key for table in REGISTRY.values()),
    )
    if any("gender" in key for key in keys):
        return "GENDER_JOIN_FORBIDDEN"
    return _gender_annotation(schema, codes)


def _gender_annotation(node: Any, codes: tuple[str, ...]) -> str | None:
    if isinstance(node, list):
        for item in node:
            reason = _gender_annotation(item, codes)
            if reason is not None:
                return reason
    if isinstance(node, dict):
        for key, value in node.items():
            tokens = re.sub(r"([a-z])([A-Z])", r"\1_\2", key).lower().split("_")
            if {"key", "keys", "join", "joins", "identifier", "identifiers"} & set(
                tokens
            ):
                if re.search(r"\bgender\b", json.dumps(value)):
                    return "GENDER_JOIN_FORBIDDEN"
            if key in ("enum", "breakdown") and any(code in value for code in codes):
                return "SCHEMA_REJECTED"
            if key == "properties":
                for name, definition in value.items():
                    reason = _gender_annotation(
                        definition, () if name == "gender" else codes
                    )
                    if reason is not None:
                        return reason
            else:
                reason = _gender_annotation(value, codes)
                if reason is not None:
                    return reason
    return None


@cache
def load_schema(contract: str, table: str) -> Schema:
    """Load one table schema from the contract directory."""
    path = repository_root() / "contracts" / contract / f"{table}.schema.json"
    loaded = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise TypeError("schema must be an object")
    return cast(Schema, loaded)


def load_json_schema(contract: str, name: str) -> Schema:
    """Load one named schema, such as the release manifest."""
    path = repository_root() / "contracts" / contract / f"{name}.schema.json"
    loaded = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(loaded, dict):
        raise TypeError("schema must be an object")
    return cast(Schema, loaded)


def header_names(schema: Schema) -> tuple[str, ...]:
    """Contract field order is the order of the schema properties."""
    properties = schema["properties"]
    return tuple(properties.keys())


def _types(schema: Schema) -> tuple[str, ...]:
    raw = schema.get("type")
    if isinstance(raw, str):
        return (raw,)
    if isinstance(raw, list):
        return tuple(str(item) for item in raw)
    return ()


def _non_null(schema: Schema) -> Schema:
    if "anyOf" not in schema:
        return schema
    for branch in schema["anyOf"]:
        typed = cast(Schema, branch)
        if "null" not in _types(typed):
            return typed
    return schema


def _real_date(text: str) -> bool:
    parts = text.split("-")
    if len(parts) != 3:
        return False
    try:
        year, month, day = (int(part) for part in parts)
        dt.date(year, month, day)
    except ValueError:
        return False
    return True


def _real_timestamp(text: str) -> bool:
    for pattern in ("%Y-%m-%dT%H:%M:%SZ", "%Y-%m-%dT%H:%M:%S.%fZ"):
        try:
            dt.datetime.strptime(text, pattern)
        except ValueError:
            continue
        else:
            return True
    return False


def _number_defect(schema: Schema, raw: str) -> str | None:
    if not _DECIMAL.fullmatch(raw):
        return "type"
    body = raw[1:] if raw.startswith("-") else raw
    whole, _, fraction = body.partition(".")
    scale = schema.get("scale")
    precision = schema.get("precision")
    if isinstance(scale, int) and not isinstance(scale, bool) and len(fraction) > scale:
        return "scale"
    if (
        isinstance(precision, int)
        and isinstance(scale, int)
        and not isinstance(precision, bool)
        and not isinstance(scale, bool)
        and len(whole.lstrip("0")) > precision - scale
    ):
        return "precision"
    return _bound_defect(schema, raw)


def _bound_defect(schema: Schema, raw: str) -> str | None:
    amount = Decimal(raw)
    if "minimum" in schema and amount < Decimal(str(schema["minimum"])):
        return "minimum"
    if "maximum" in schema and amount > Decimal(str(schema["maximum"])):
        return "maximum"
    return None


def too_long_for_int(text: str) -> bool:
    """Whether this text of digits is longer than the interpreter converts."""
    limit = sys.get_int_max_str_digits()
    return 0 < limit < len(text.removeprefix("-"))


def unsigned_whole(text: str) -> int | None:
    """A count in digits that the interpreter can convert, else None.

    The digits of another script give their number, as before; that such a cell is
    no integer of the contract is DAT-08's to say.
    """
    if not text.isdecimal() or too_long_for_int(text):
        return None
    return int(text)


def value_defect(schema: Schema, raw: str) -> str | None:
    """Return the keyword a cell violates, or None when the cell matches."""
    if "anyOf" in schema:
        branches = [cast(Schema, branch) for branch in schema["anyOf"]]
        defects = [value_defect(branch, raw) for branch in branches]
        if any(defect is None for defect in defects):
            return None
        for preferred in (
            "calendar",
            "scale",
            "precision",
            "minimum",
            "maximum",
            "enum",
            "pattern",
            "type",
        ):
            if preferred in defects:
                return preferred
        return "type"
    allowed = _types(schema)
    if raw == "":
        return None if "null" in allowed else "type"
    if "enum" in schema and raw not in schema["enum"]:
        return "enum"
    if "pattern" in schema and re.fullmatch(str(schema["pattern"]), raw) is None:
        return "pattern"
    if schema.get("format") == "date" and not _real_date(raw):
        return "calendar"
    if schema.get("format") == "timestamp" and not _real_timestamp(raw):
        return "calendar"
    if "integer" in allowed:
        if _INTEGER.fullmatch(raw) is None:
            return "type"
        bound = _bound_defect(schema, raw)
        if bound is not None:
            return bound
        if too_long_for_int(raw):
            return "maximum" if not raw.startswith("-") else "minimum"
        value = int(raw)
        if value < (0 if schema.get("format") == "cell" else -(2**63)):
            return "minimum"
        if value > 2**63 - 1:
            return "maximum"
        return None
    if "precision" in schema or "number" in allowed:
        return _number_defect(schema, raw)
    if "boolean" in allowed:
        return None if raw in {"true", "false"} else "type"
    if "string" in allowed or "enum" in schema or not allowed:
        return None
    return "type"


def value_matches(schema: Schema, raw: str) -> bool:
    """Return whether one CSV cell satisfies one schema node."""
    return value_defect(schema, raw) is None


def row_errors(schema: Schema, row: dict[str, str]) -> tuple[str, ...]:
    """Return schema defects for one row. An empty result matches."""
    properties = cast(dict[str, Schema], schema["properties"])
    defects: list[str] = []
    if schema.get("additionalProperties") is False:
        extra = [key for key in row if key not in properties]
        defects.extend(f"additional:{key}" for key in extra)
    for name in schema.get("required", []):
        if row.get(name, "") == "":
            defects.append(f"required:{name}")
    for name, definition in properties.items():
        if name not in row:
            continue
        defect = value_defect(definition, row[name])
        if defect is not None:
            defects.append(f"{defect}:{name}")
    return tuple(defects)


def document_errors(schema: Schema, document: dict[str, Any]) -> tuple[str, ...]:
    """Return keyword defects for one JSON object, such as a manifest."""
    properties = cast(dict[str, Schema], schema.get("properties", {}))
    defects: list[str] = []
    if schema.get("additionalProperties") is False:
        defects.extend(f"additional:{key}" for key in document if key not in properties)
    for name in schema.get("required", []):
        if name not in document:
            defects.append(f"required:{name}")
    for name, definition in properties.items():
        if name not in document:
            continue
        value = document[name]
        if not _json_type_ok(definition, value):
            defects.append(f"type:{name}")
            continue
        allowed = definition.get("enum")
        if isinstance(allowed, list) and value not in allowed:
            defects.append(f"enum:{name}")
        pattern = definition.get("pattern")
        if isinstance(value, str) and isinstance(pattern, str):
            if re.fullmatch(pattern, value) is None:
                defects.append(f"pattern:{name}")
        defects.extend(_nested_errors(definition, value))
    return tuple(defects)


def _nested_errors(definition: Schema, value: object) -> tuple[str, ...]:
    """Defects of one array item or one nested object. A wrong type is a defect."""
    if isinstance(value, dict) and "object" in _types(definition):
        return document_errors(definition, value)
    if not isinstance(value, list) or "array" not in _types(definition):
        return ()
    items = definition.get("items")
    item_schema = _schema_dict(items)
    if item_schema is None:
        return ()
    defects: list[str] = []
    for item in value:
        if isinstance(item, dict) and "object" in _types(item_schema):
            defects.extend(document_errors(item_schema, item))
            continue
        if not _json_type_ok(item_schema, item):
            defects.append("type:item")
            continue
        defects.extend(_nested_errors(item_schema, item))
    return tuple(defects)


def _schema_dict(value: object) -> Schema | None:
    """Copy one JSON object into a schema mapping, or None when it is not one."""
    if not isinstance(value, dict):
        return None
    copied: Schema = {}
    for key, item in value.items():
        if isinstance(key, str):
            copied[key] = item
    return copied


def _json_type_ok(definition: Schema, value: object) -> bool:
    allowed = _types(definition)
    if not allowed:
        return True
    if "null" in allowed and value is None:
        return True
    if "string" in allowed and isinstance(value, str):
        return True
    if "integer" in allowed and isinstance(value, int) and not isinstance(value, bool):
        return True
    if (
        "number" in allowed
        and isinstance(value, (int, float))
        and not isinstance(value, bool)
    ):
        return True
    if "boolean" in allowed and isinstance(value, bool):
        return True
    if "array" in allowed and isinstance(value, list):
        return True
    if "object" in allowed and isinstance(value, dict):
        return True
    return False


def parquet_type(schema: Schema, name: str) -> str:
    """DuckDB type name the column's schema keywords require."""
    node = _non_null(cast(Schema, schema["properties"][name]))
    if node.get("format") == "date":
        return "DATE"
    if node.get("format") == "timestamp":
        return "TIMESTAMP WITH TIME ZONE"
    precision = node.get("precision")
    scale = node.get("scale")
    if isinstance(precision, int) and isinstance(scale, int):
        return f"DECIMAL({precision},{scale})"
    if "integer" in _types(node):
        return "BIGINT"
    if "boolean" in _types(node):
        return "BOOLEAN"
    return "VARCHAR"


def normalise_parquet_type(physical: str) -> str:
    """Compare DuckDB DESCRIBE types without insignificant spaces."""
    collapsed = physical.upper().replace(" ", "")
    if collapsed in {"TIMESTAMPTZ", "TIMESTAMPWITHTIMEZONE"}:
        return "TIMESTAMPWITHTIMEZONE"
    return collapsed


def is_numeric(schema: Schema, name: str) -> bool:
    """Return whether a field is an integer or a decimal pattern."""
    definition = cast(Schema, schema["properties"][name])
    nodes = definition["anyOf"] if "anyOf" in definition else (definition,)
    for node in nodes:
        typed = cast(Schema, node)
        if "integer" in _types(typed) or "number" in _types(typed):
            return True
        if "precision" in typed:
            return True
        if re.search(r"0-9", str(typed.get("pattern", ""))):
            return True
    return False


def is_nullable(schema: Schema, name: str) -> bool:
    """Return whether the schema allows null for one field."""
    definition = cast(Schema, schema["properties"][name])
    if "anyOf" in definition:
        return any(
            "null" in _types(cast(Schema, branch)) for branch in definition["anyOf"]
        )
    return "null" in _types(definition)


def schema_path(contract: str, table: str) -> Path:
    """Path of one schema file, for tests that read the same order."""
    return repository_root() / "contracts" / contract / f"{table}.schema.json"
