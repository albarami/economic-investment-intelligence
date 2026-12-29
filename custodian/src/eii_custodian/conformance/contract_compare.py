"""Pure compatibility classification for DAT-120, DAT-121 and DAT-122.

Paths identify handed bytes; they are never opened. Unknown syntax stays
unclassified, even when unchanged. Statements apply only to changed text,
never to machine-classified changes. The caller supplies consumer names and
the two snapshots; this module neither chooses a Git base nor enforces a gate.
"""

import json
import re
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal, cast

from eii_custodian.conformance.release_tables import (
    ReleaseColumn,
    ReleaseTable,
    _load_registry,
)

Kind = Literal["none", "minor", "major", "unclassified"]
Code = Literal[
    "field_removed",
    "field_renamed",
    "field_added",
    "field_added_nonnullable",
    "record_removed",
    "record_added",
    "table_removed",
    "table_added",
    "file_removed",
    "type_changed",
    "unit_changed",
    "precision_changed",
    "scale_changed",
    "format_changed",
    "pattern_changed",
    "null_tightened",
    "null_relaxed",
    "required_added",
    "required_removed",
    "closed_added",
    "closed_removed",
    "closed_changed",
    "bound_changed",
    "key_changed",
    "grain_changed",
    "class_changed",
    "writer_changed",
    "null_rule_changed",
    "additional_properties_changed",
    "catalogue_changed",
    "identity_changed",
    "wage_bands_changed",
    "crossing_classes_changed",
    "fact_schema_changed",
    "semantics_changed",
    "map_changed",
    "unknown_keyword",
    "invalid_json",
    "invalid_shape",
    "file_changed",
    "dialect_changed",
]

_WEIGHT: dict[str, int] = {"none": 0, "minor": 1, "unclassified": 2, "major": 3}
_KEYWORDS = frozenset(
    {
        "$schema",
        "$id",
        "type",
        "enum",
        "const",
        "pattern",
        "format",
        "minimum",
        "maximum",
        "precision",
        "scale",
        "unit",
        "required",
        "properties",
        "additionalProperties",
        "items",
        "anyOf",
        "oneOf",
    }
)
_REGISTRY = "custodian/src/eii_custodian/conformance/release_registry.json"
_TABLE_KEYS = frozenset(
    {"class", "grain", "key", "writer", "open", "parquet_catalogue", "columns"}
)
_COLUMN_KEYS = frozenset(
    {
        "name",
        "logical",
        "null",
        "closed",
        "low",
        "high",
        "pattern",
        "null_iff",
        "null_when",
        "inherited_from",
    }
)
_SCHEMA_WORDS: dict[str, Code] = {
    "type": "type_changed",
    "unit": "unit_changed",
    "precision": "precision_changed",
    "scale": "scale_changed",
    "format": "format_changed",
    "pattern": "pattern_changed",
    "minimum": "bound_changed",
    "maximum": "bound_changed",
    "const": "closed_changed",
    "additionalProperties": "additional_properties_changed",
    "$id": "identity_changed",
    "$schema": "dialect_changed",
}


@dataclass(frozen=True, order=True)
class Change:
    """One location and closed reason; no old or new record value is retained."""

    contract: str
    record: str
    field: str
    code: Code
    kind: Kind
    path: str
    previous_field: str = ""

    @property
    def line(self) -> str:
        place = "/".join(
            part for part in (self.contract, self.record, self.field) if part
        )
        rename = f" from {self.previous_field}" if self.previous_field else ""
        return f"{place}: {self.code.replace('_', ' ')}{rename}; {self.kind}."


@dataclass(frozen=True)
class ContractResult:
    name: str
    kind: Literal["none", "minor", "major", "unclassified", "new"]
    needs_new_major: bool


@dataclass(frozen=True)
class Comparison:
    verdict: Kind
    contracts: tuple[ContractResult, ...]
    changes: tuple[Change, ...]

    @property
    def lines(self) -> tuple[str, ...]:
        return tuple(change.line for change in self.changes)


@dataclass(frozen=True)
class Statement:
    """A human's digest-bound classification of one changed text file."""

    path: str
    before_sha256: str
    after_sha256: str
    kind: Literal["minor", "major"]
    reason: str


@dataclass(frozen=True)
class _Place:
    contract: str
    record: str
    path: str

    def change(
        self, code: Code, kind: Kind, field: str = "", previous: str = ""
    ) -> Change:
        return Change(
            self.contract, self.record, field, code, kind, self.path, previous
        )


def _strongest(kinds: Iterable[Kind]) -> Kind:
    return max(kinds, key=_WEIGHT.__getitem__, default="none")


def _place(path: str, release: str) -> _Place:
    parts = path.split("/")
    if path == _REGISTRY or path.startswith("contracts/bands/"):
        return _Place(release, "", path)
    if _special(path) is not None:
        contract = (
            parts[1]
            if len(parts) >= 3 and re.fullmatch(r"release\.v[1-9][0-9]*", parts[1])
            else release
        )
        return _Place(contract, parts[-1].removesuffix(".schema.json"), path)
    if len(parts) >= 3 and re.fullmatch(r"[a-z_]+\.v[1-9][0-9]*", parts[1]):
        return _Place(parts[1], parts[-1].removesuffix(".schema.json"), path)
    match = re.fullmatch(r"contracts/([a-z_]+\.v[1-9][0-9]*)\.schema\.json", path)
    if match:
        return _Place(match[1], match[1].split(".v")[0], path)
    return _Place(release, "", path)


def _release(paths: Iterable[str]) -> str:
    versions = [
        int(m[1])
        for p in paths
        if (m := re.match(r"contracts/release\.v([1-9][0-9]*)/", p))
    ]
    return f"release.v{max(versions, default=1)}"


def _canonical(value: Any) -> str:
    return json.dumps(_identity(value), separators=(",", ":"), ensure_ascii=True)


def _identity(value: Any) -> object:
    """JSON equality keeps booleans distinct and decimal digits exact."""
    if isinstance(value, dict):
        return ("object", tuple((k, _identity(v)) for k, v in sorted(value.items())))
    if isinstance(value, list):
        return ("array", tuple(_identity(v) for v in value))
    if isinstance(value, bool):
        return ("boolean", value)
    if isinstance(value, (int, float, Decimal)):
        parts = Decimal(str(value)).as_tuple()
        digits, exponent = list(parts.digits), cast(int, parts.exponent)
        if not any(digits):
            return ("number", 0, (), 0)
        while len(digits) > 1 and digits[-1] == 0:
            digits.pop()
            exponent += 1
        return ("number", parts.sign, tuple(digits), exponent)
    return ("null",) if value is None else ("string", value)


def _same(left: Any, right: Any) -> bool:
    return _identity(left) == _identity(right)


def _normal(value: Any) -> Any:
    """Normalise JSON object order and schema set-valued keywords only."""
    if not isinstance(value, dict):
        return value
    result = dict(value)
    if "properties" in result:
        result["properties"] = {
            name: _normal(child) for name, child in result["properties"].items()
        }
    for key in ("items", "additionalProperties"):
        if isinstance(result.get(key), dict):
            result[key] = _normal(result[key])
    for key in ("anyOf", "oneOf"):
        if key in result:
            result[key] = [_normal(branch) for branch in result[key]]
    for key in ("type", "required", "enum", "anyOf", "oneOf"):
        if key in result:
            values = result[key] if isinstance(result[key], list) else [result[key]]
            result[key] = sorted(values, key=_canonical)
    # Exactly one non-null alternative plus a bare null has the same type
    # constraint as its non-null schema with null in the type set.
    for key in ("anyOf", "oneOf"):
        branches = result.get(key)
        if isinstance(branches, list) and len(branches) == 2:
            nulls = [b for b in branches if b == {"type": ["null"]}]
            other = [b for b in branches if b != {"type": ["null"]}]
            if len(nulls) == 1 and len(other) == 1 and isinstance(other[0], dict):
                branch = other[0]
                if "type" in branch and "null" not in branch["type"]:
                    shared = set(result) & set(branch)
                    if not shared:
                        result.pop(key)
                        result.update(branch)
                        result["type"] = sorted([*branch["type"], "null"])
                        if "const" in branch:
                            result["enum"] = [result.pop("const")]
                        if "enum" in result:
                            values = list(result["enum"])
                            if None not in values:
                                values.append(None)
                            result["enum"] = sorted(values, key=_canonical)
    return result


def _json(raw: bytes) -> dict[str, Any] | None:
    try:
        value = json.loads(
            raw,
            object_pairs_hook=_unique,
            parse_constant=_nonfinite,
            parse_float=Decimal,
        )
        return value if isinstance(value, dict) else None
    except (ValueError, UnicodeError, RecursionError, ArithmeticError):
        return None


def _unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_json_key")
        result[key] = value
    return result


def _nonfinite(value: str) -> None:
    raise ValueError("nonfinite_json")


def _schema_issues(node: Any, place: _Place, field: str = "") -> list[Change]:
    if not isinstance(node, dict):
        return [place.change("invalid_shape", "unclassified", field)]
    found = [
        place.change("unknown_keyword", "unclassified", field)
        for k in node
        if k not in _KEYWORDS
    ]
    for key in ("properties", "items", "additionalProperties", "anyOf", "oneOf"):
        if key not in node:
            continue
        value = node.get(key)
        if key == "properties":
            if not isinstance(value, dict):
                found.append(place.change("invalid_shape", "unclassified", field))
            else:
                for name, child in value.items():
                    found.extend(_schema_issues(child, place, _field(field, name)))
        elif key in {"anyOf", "oneOf"}:
            if not isinstance(value, list) or not value:
                found.append(place.change("invalid_shape", "unclassified", field))
            else:
                for child in value:
                    found.extend(_schema_issues(child, place, field))
        elif not isinstance(value, bool):
            found.extend(_schema_issues(value, place, field))
    if "required" in node and (
        not isinstance(node["required"], list)
        or not all(isinstance(x, str) for x in node["required"])
    ):
        found.append(place.change("invalid_shape", "unclassified", field))
    if "enum" in node and not isinstance(node["enum"], list):
        found.append(place.change("invalid_shape", "unclassified", field))
    if "type" in node:
        types = node["type"] if isinstance(node["type"], list) else [node["type"]]
        if not types or any(
            t
            not in ("null", "string", "integer", "number", "boolean", "object", "array")
            for t in types
        ):
            found.append(place.change("invalid_shape", "unclassified", field))
    if not _scalar_shapes(node):
        found.append(place.change("invalid_shape", "unclassified", field))
    return found


def _scalar_shapes(node: dict[str, Any]) -> bool:
    return (
        all(
            isinstance(node[k], str)
            for k in ("$schema", "$id", "unit", "format", "pattern")
            if k in node
        )
        and all(
            type(node[k]) in (int, Decimal) for k in ("minimum", "maximum") if k in node
        )
        and all(type(node[k]) is int for k in ("precision", "scale") if k in node)
    )


def _field(parent: str, name: str) -> str:
    return f"{parent}.{name}" if parent else name


def _nullable(node: dict[str, Any]) -> bool:
    types = node.get("type", ["null"])
    if (
        "null" not in types
        or ("enum" in node and None not in node["enum"])
        or ("const" in node and node["const"] is not None)
    ):
        return False
    if "anyOf" in node and not any(_nullable(branch) for branch in node["anyOf"]):
        return False
    if "oneOf" in node and sum(_nullable(branch) for branch in node["oneOf"]) != 1:
        return False
    return True


def _closed(old: list[Any], new: list[Any]) -> Code:
    left, right = {_canonical(x) for x in old}, {_canonical(x) for x in new}
    if left < right:
        return "closed_added"
    if right < left:
        return "closed_removed"
    return "closed_changed"


def _fields(
    old: dict[str, Any],
    new: dict[str, Any],
    required: set[str],
    place: _Place,
    parent: str,
) -> list[Change]:
    found: list[Change] = []
    removed, added = set(old) - set(new), set(new) - set(old)
    for name in sorted(removed):
        matches = [n for n in sorted(added) if _same(old[name], new[n])]
        if matches:
            renamed = matches[0]
            added.remove(renamed)
            found.append(
                place.change(
                    "field_renamed",
                    "major",
                    _field(parent, renamed),
                    _field(parent, name),
                )
            )
        else:
            found.append(place.change("field_removed", "major", _field(parent, name)))
    for name in sorted(added):
        field = _field(parent, name)
        if name in required:
            found.append(place.change("required_added", "major", field))
        elif _nullable(new[name]):
            found.append(place.change("field_added", "minor", field))
        else:
            found.append(place.change("field_added_nonnullable", "major", field))
    for name in sorted(set(old) & set(new)):
        found.extend(_schema_diff(old[name], new[name], place, _field(parent, name)))
    return found


def _schema_diff(
    old: dict[str, Any], new: dict[str, Any], place: _Place, field: str = ""
) -> list[Change]:
    found: list[Change] = []
    for key, code in _SCHEMA_WORDS.items():
        if (key in old) != (key in new) or not _same(old.get(key), new.get(key)):
            kind: Kind = "unclassified" if key == "$schema" else "major"
            found.append(place.change(code, kind, field))
    if _nullable(old) != _nullable(new):
        found.append(
            place.change(
                "null_tightened" if _nullable(old) else "null_relaxed", "major", field
            )
        )
    if not _same(old.get("enum"), new.get("enum")):
        found.append(
            place.change(
                _closed(old.get("enum", []), new.get("enum", [])), "major", field
            )
        )
    before_required, after_required = (
        set(old.get("required", [])),
        set(new.get("required", [])),
    )
    for name in sorted(after_required - before_required):
        found.append(place.change("required_added", "major", _field(field, name)))
    for name in sorted(before_required - after_required):
        found.append(place.change("required_removed", "major", _field(field, name)))
    found.extend(
        _fields(
            old.get("properties", {}),
            new.get("properties", {}),
            after_required,
            place,
            field,
        )
    )
    for key in ("items", "anyOf", "oneOf"):
        if not _same(old.get(key), new.get(key)):
            if isinstance(old.get(key), dict) and isinstance(new.get(key), dict):
                found.extend(
                    _schema_diff(old[key], new[key], place, _field(field, key))
                )
            else:
                found.append(place.change("type_changed", "major", _field(field, key)))
    return found


@dataclass(frozen=True)
class _RegistryText:
    """The existing registry reader's read_text interface, over handed bytes."""

    raw: bytes

    def read_text(self, encoding: str) -> str:
        return self.raw.decode(encoding)


def _registry_issues(raw: dict[str, Any], place: _Place) -> list[Change]:
    found: list[Change] = []
    for name, table in raw.items():
        at = _Place(place.contract, name, place.path)
        if not _table_valid(table):
            found.append(at.change("invalid_shape", "unclassified"))
            continue
        if set(table) - _TABLE_KEYS:
            found.append(at.change("unknown_keyword", "unclassified"))
        names: set[str] = set()
        for col in table["columns"]:
            if not _column_valid(col):
                found.append(at.change("invalid_shape", "unclassified"))
                continue
            if col["name"] in names:
                found.append(at.change("invalid_shape", "unclassified", col["name"]))
            names.add(col["name"])
            if set(col) - _COLUMN_KEYS:
                found.append(at.change("unknown_keyword", "unclassified", col["name"]))
    return found


def _table_valid(table: Any) -> bool:
    if not isinstance(table, dict):
        return False
    return (
        isinstance(table.get("columns"), list)
        and all(isinstance(table.get(k), str) for k in ("class", "grain", "writer"))
        and isinstance(table.get("key"), list)
        and all(isinstance(k, str) for k in table["key"])
        and all(
            isinstance(table.get(k, False if k == "open" else True), bool)
            for k in ("open", "parquet_catalogue")
        )
    )


def _column_valid(col: Any) -> bool:
    """Prevent the existing reader's coercions from hiding a handed change."""
    if not isinstance(col, dict):
        return False
    return (
        all(isinstance(col.get(k), str) for k in ("name", "logical", "null"))
        and isinstance(col.get("closed", []), list)
        and all(isinstance(v, str) for v in col.get("closed", []))
        and all(col.get(k) is None or isinstance(col[k], str) for k in ("low", "high"))
        and all(isinstance(col.get(k, ""), str) for k in ("pattern", "inherited_from"))
        and all(_condition_valid(col.get(k)) for k in ("null_iff", "null_when"))
    )


def _condition_valid(value: Any) -> bool:
    if value is None:
        return True
    if not isinstance(value, dict) or set(value) not in (
        {"column", "in"},
        {"column", "not_in"},
    ):
        return False
    values = value.get("in", value.get("not_in"))
    return (
        isinstance(value["column"], str)
        and isinstance(values, list)
        and all(isinstance(v, str) for v in values)
    )


def _column_schema(column: ReleaseColumn) -> dict[str, Any]:
    result: dict[str, Any] = {
        "type": [column.logical, "null"]
        if column.null == "nullable"
        else [column.logical]
    }
    decimal = re.fullmatch(r"decimal\(([0-9]+),([0-9]+)\)", column.logical)
    if decimal:
        result["type"] = (
            ["decimal", "null"] if column.null == "nullable" else ["decimal"]
        )
        result["precision"], result["scale"] = int(decimal[1]), int(decimal[2])
    if column.closed:
        result["enum"] = sorted(column.closed)
        if column.null == "nullable":
            result["enum"].append(None)
    for key, value in (
        ("minimum", column.low),
        ("maximum", column.high),
        ("pattern", column.pattern),
    ):
        if value not in (None, ""):
            result[key] = value
    return result


def _table_diff(old: ReleaseTable, new: ReleaseTable, place: _Place) -> list[Change]:
    found: list[Change] = []
    words: dict[str, Code] = {
        "release_class": "class_changed",
        "grain": "grain_changed",
        "key": "key_changed",
        "writer": "writer_changed",
        "open": "additional_properties_changed",
        "parquet_catalogue": "catalogue_changed",
    }
    for attr, code in words.items():
        if getattr(old, attr) != getattr(new, attr):
            found.append(place.change(code, "major"))
    left, right = {c.name: c for c in old.columns}, {c.name: c for c in new.columns}
    found.extend(
        _fields(
            {n: _column_schema(c) for n, c in left.items()},
            {n: _column_schema(c) for n, c in right.items()},
            set(),
            place,
            "",
        )
    )
    for name in sorted(set(left) & set(right)):
        for attr in ("null", "null_iff", "null_when", "inherited_from"):
            before, after = getattr(left[name], attr), getattr(right[name], attr)
            if attr in {"null_iff", "null_when"}:
                before, after = _condition_set(before), _condition_set(after)
            if before != after:
                found.append(place.change("null_rule_changed", "major", name))
    return found


def _condition_set(value: tuple[str, str, tuple[str, ...]] | None) -> object:
    return (value[0], value[1], frozenset(value[2])) if value else None


def _registry_diff(
    old: dict[str, Any], new: dict[str, Any], place: _Place, consumed: frozenset[str]
) -> list[Change]:
    found = _registry_issues(old, place) + _registry_issues(new, place)
    if any(c.code == "invalid_shape" for c in found):
        return found
    try:
        left = _load_registry(
            cast(Path, _RegistryText(json.dumps(old, default=str).encode()))
        )
        right = _load_registry(
            cast(Path, _RegistryText(json.dumps(new, default=str).encode()))
        )
    except (TypeError, KeyError, ValueError):
        return [*found, place.change("invalid_shape", "unclassified")]
    for name in sorted(set(left) | set(right)):
        at = _Place(place.contract, name, place.path)
        if name not in right:
            found.append(at.change("table_removed", "major"))
        elif name not in left:
            found.append(
                at.change(
                    "table_added", "major" if _consumed(at, consumed) else "minor"
                )
            )
        else:
            found.extend(_table_diff(left[name], right[name], at))
    return found


def _consumed(place: _Place, names: frozenset[str]) -> bool:
    return bool(
        names
        & {
            place.record,
            f"{place.contract}/{place.record}",
            f"{place.contract}.{place.record}",
            place.path,
        }
    )


def _special(path: str) -> Code | None:
    name = path.split("/")[-1]
    if path == "contracts/bands/wage_bands.csv":
        return "wage_bands_changed"
    if name in {"crossing_classes.schema.json", "crossing_classes.csv"}:
        return "crossing_classes_changed"
    if name in {"fact.schema.json", "fact.v1.schema.json"}:
        return "fact_schema_changed"
    return None


def _file_diff(
    path: str,
    old: bytes | None,
    new: bytes | None,
    place: _Place,
    consumed: frozenset[str],
) -> list[Change]:
    if new is None:
        code: Code = (
            "record_removed" if path.endswith(".schema.json") else "file_removed"
        )
        return [place.change(code, "major")]
    special = _special(path)
    if special and old != new and not path.endswith(".json"):
        return [place.change(special, "major")]
    if path.endswith(".json"):
        left, right = _json(old) if old is not None else {}, _json(new)
        if left is None or right is None:
            invalid = [place.change("invalid_json", "unclassified")]
            if special and old != new:
                invalid.append(place.change(special, "major"))
            return invalid
        if path == _REGISTRY:
            return _registry_diff(left, right, place, consumed)
        issues = _schema_issues(left, place) + _schema_issues(right, place)
        if any(c.code == "invalid_shape" for c in issues):
            return issues
        if special and (old is None or not _same(_normal(left), _normal(right))):
            issues.append(place.change(special, "major"))
        if old is None:
            return [
                *issues,
                place.change(
                    "record_added", "major" if _consumed(place, consumed) else "minor"
                ),
            ]
        return [*issues, *_schema_diff(_normal(left), _normal(right), place)]
    if old == new:
        return []
    code = (
        "semantics_changed"
        if path.endswith("/SEMANTICS.md")
        else "map_changed"
        if path.startswith("contracts/maps/")
        else "file_changed"
    )
    return [place.change(code, "unclassified")]


def _statements(
    changes: list[Change],
    before: Mapping[str, bytes],
    after: Mapping[str, bytes],
    stated: Iterable[Statement],
) -> list[Change]:
    seen: set[str] = set()
    for entry in stated:
        if entry.path in seen:
            raise ValueError("statement_duplicate")
        seen.add(entry.path)
        if entry.kind not in {"minor", "major"} or not entry.reason.strip():
            raise ValueError("statement_invalid")
        selected = [c for c in changes if c.path == entry.path]
        if not selected or entry.path not in before or entry.path not in after:
            raise ValueError("statement_unmatched")
        if (
            sha256(before[entry.path]).hexdigest() != entry.before_sha256
            or sha256(after[entry.path]).hexdigest() != entry.after_sha256
        ):
            raise ValueError("statement_digest")
        if any(c.kind == "major" for c in selected):
            raise ValueError("statement_major")
        if any(
            c.code not in {"semantics_changed", "map_changed", "file_changed"}
            for c in selected
        ):
            raise ValueError("statement_not_text")
        changes = [
            Change(
                c.contract,
                c.record,
                c.field,
                c.code,
                entry.kind,
                c.path,
                c.previous_field,
            )
            if c.path == entry.path
            else c
            for c in changes
        ]
    return changes


def compare(
    before: Mapping[str, bytes],
    after: Mapping[str, bytes],
    *,
    consumed: Iterable[str],
    stated: Iterable[Statement] = (),
) -> Comparison:
    """Classify two snapshots; consumed names may be bare or contract-qualified.

    A new major alongside the retained old files is a new, unexamined contract.
    A same-name major change needs a new major while that contract remains.
    Relaxations outside DAT-120's two explicit minor cases are conservative major.
    Statements that do not match exactly raise a content-free ValueError code.
    """
    consumed_names = frozenset(consumed)
    old_release, new_release = _release(before), _release(after)
    old_names = {_place(p, old_release).contract for p in before}
    new_names = {_place(p, new_release).contract for p in after}
    changes: list[Change] = []
    for path in sorted(set(before) | set(after)):
        place = _place(path, new_release if path in after else old_release)
        if place.contract not in old_names and path not in before:
            continue
        changes.extend(
            _file_diff(path, before.get(path), after.get(path), place, consumed_names)
        )
    changes = _statements(changes, before, after, stated)
    ordered = tuple(sorted(set(changes)))
    contracts = tuple(
        ContractResult(
            name,
            "new"
            if name not in old_names
            else _strongest(c.kind for c in ordered if c.contract == name),
            name in old_names
            and name in new_names
            and _strongest(c.kind for c in ordered if c.contract == name) == "major",
        )
        for name in sorted(old_names | new_names)
    )
    return Comparison(_strongest(c.kind for c in ordered), contracts, ordered)
