"""Invented compatibility cases for DAT-120 through DAT-122."""

import dataclasses
import hashlib
import json
from copy import deepcopy
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.conformance.contract_compare import Statement, compare

SCHEMA = "contracts/invented.v1/row.schema.json"
SEMANTICS = "contracts/invented.v1/SEMANTICS.md"
REGISTRY = "custodian/src/eii_custodian/conformance/release_registry.json"


def encoded(value):
    return json.dumps(value).encode()


def schema():
    return {
        "type": "object",
        "additionalProperties": False,
        "required": ["key"],
        "properties": {
            "key": {"type": "string"},
            "value": {"type": ["string", "null"], "enum": ["a", "b", None]},
        },
    }


def table():
    return {
        "class": "public",
        "grain": "invented row",
        "key": ["key"],
        "writer": "publicdata",
        "open": False,
        "parquet_catalogue": True,
        "columns": [
            {"name": "key", "logical": "string", "null": "never", "closed": []},
            {
                "name": "value",
                "logical": "string",
                "null": "nullable",
                "closed": ["a", "b"],
            },
        ],
    }


def diff(old, new, path=SCHEMA, consumed=(), stated=()):
    return compare(
        {path: encoded(old)}, {path: encoded(new)}, consumed=consumed, stated=stated
    )


def codes(result):
    return {change.code for change in result.changes}


@pytest.mark.parametrize("case", ["removed", "renamed", "retyped", "meaning", "closed"])
def test_t1_five_contract_defects(case):
    old = schema()
    new = deepcopy(old)
    expected = {
        "removed": "field_removed",
        "renamed": "field_renamed",
        "retyped": "type_changed",
        "meaning": "semantics_changed",
        "closed": "closed_added",
    }[case]
    if case == "meaning":
        result = compare(
            {SCHEMA: encoded(old), SEMANTICS: b"Invented meaning."},
            {SCHEMA: encoded(old), SEMANTICS: b"Another invented meaning."},
            consumed=(),
        )
    else:
        if case == "removed":
            del new["properties"]["value"]
        elif case == "renamed":
            new["properties"]["renamed"] = new["properties"].pop("value")
        elif case == "retyped":
            new["properties"]["value"]["type"] = ["integer", "null"]
        else:
            new["properties"]["value"]["enum"].append("c")
        result = diff(old, new)
    assert expected in codes(result)
    assert result.verdict == ("unclassified" if case == "meaning" else "major")
    if case == "renamed":
        change = next(c for c in result.changes if c.code == expected)
        assert (change.previous_field, change.field) == ("value", "renamed")


@pytest.mark.parametrize(
    ("keyword", "before", "after", "code"),
    [
        ("precision", 8, 9, "precision_changed"),
        ("scale", 2, 3, "scale_changed"),
        ("unit", "invented-unit", "other-unit", "unit_changed"),
        ("format", "date", "timestamp", "format_changed"),
        ("pattern", "^a$", "^b$", "pattern_changed"),
        ("minimum", 1, 0, "bound_changed"),
        ("minimum", 0, 1, "bound_changed"),
        ("maximum", 1, 2, "bound_changed"),
        ("maximum", 2, 1, "bound_changed"),
        ("const", "a", "b", "closed_changed"),
        ("enum", ["a", "b"], ["a"], "closed_removed"),
        ("enum", ["a"], ["b"], "closed_changed"),
        ("type", ["string", "null"], "string", "null_tightened"),
    ],
)
def test_t2_schema_words(keyword, before, after, code):
    old = schema()
    old["properties"]["value"] = {"type": "string", keyword: before}
    new = deepcopy(old)
    new["properties"]["value"][keyword] = after
    result = diff(old, new)
    assert code in codes(result)
    assert result.verdict == "major"


@pytest.mark.parametrize(
    ("keyword", "value", "code"),
    [
        ("logical", "int", "type_changed"),
        ("null", "never", "null_tightened"),
        ("closed", ["a", "b", "c"], "closed_added"),
        ("closed", ["a"], "closed_removed"),
        ("closed", ["a", "c"], "closed_changed"),
        ("low", "0", "bound_changed"),
        ("high", "9", "bound_changed"),
        ("pattern", "^a$", "pattern_changed"),
        ("null_iff", {"column": "key", "in": ["a"]}, "null_rule_changed"),
        ("null_when", {"column": "key", "not_in": ["a"]}, "null_rule_changed"),
        ("inherited_from", "key", "null_rule_changed"),
    ],
)
def test_t2_registry_columns(keyword, value, code):
    old = {"invented": table()}
    new = deepcopy(old)
    new["invented"]["columns"][1][keyword] = value
    result = diff(old, new, REGISTRY)
    assert code in codes(result)
    assert result.verdict == "major"


@pytest.mark.parametrize(
    ("keyword", "value", "code"),
    [
        ("class", "protected", "class_changed"),
        ("grain", "another grain", "grain_changed"),
        ("key", ["value"], "key_changed"),
        ("writer", "privacy", "writer_changed"),
        ("open", True, "additional_properties_changed"),
        ("parquet_catalogue", False, "catalogue_changed"),
    ],
)
def test_t2_registry_metadata(keyword, value, code):
    old = {"invented": table()}
    new = deepcopy(old)
    new["invented"][keyword] = value
    result = diff(old, new, REGISTRY)
    assert code in codes(result)
    assert result.verdict == "major"


@pytest.mark.parametrize("registry", [False, True])
@pytest.mark.parametrize("rename", [False, True])
def test_t2_table_and_record_removal(registry, rename):
    if registry:
        result = diff(
            {"invented": table()}, {"other": table()} if rename else {}, REGISTRY
        )
        assert "table_removed" in codes(result)
    else:
        result = compare(
            {SCHEMA: encoded(schema())},
            {SCHEMA.replace("row.", "other."): encoded(schema())} if rename else {},
            consumed=(),
        )
        assert "record_removed" in codes(result)
    assert result.verdict == "major"


def test_t2_required_additional_file_and_release_dependencies():
    old = schema()
    new = deepcopy(old)
    new["required"].append("value")
    assert "required_added" in codes(diff(old, new))
    new = deepcopy(old)
    new["additionalProperties"] = True
    assert "additional_properties_changed" in codes(diff(old, new))
    result = compare({SEMANTICS: b"Meaning"}, {}, consumed=())
    assert result.verdict == "major"
    assert "file_removed" in codes(result)
    for path, code in [
        ("contracts/bands/wage_bands.csv", "wage_bands_changed"),
        (
            "contracts/release.v1/crossing_classes.schema.json",
            "crossing_classes_changed",
        ),
        ("contracts/release.v1/fact.schema.json", "fact_schema_changed"),
    ]:
        result = compare({path: b"{}"}, {path: b'{"type":"string"}'}, consumed=())
        assert result.verdict == "major"
        assert code in codes(result)
        assert all(c.contract == "release.v1" for c in result.changes)


@pytest.mark.parametrize("registry", [False, True])
@pytest.mark.parametrize(
    "nullable,required", [(True, False), (False, False), (True, True)]
)
def test_t3_new_field(registry, nullable, required):
    if registry:
        old = {"invented": table()}
        new = deepcopy(old)
        new["invented"]["columns"].append(
            {
                "name": "added",
                "logical": "string",
                "null": "nullable" if nullable and not required else "never",
            }
        )
    else:
        old = schema()
        new = deepcopy(old)
        new["properties"]["added"] = {
            "type": ["string", "null"] if nullable else "string"
        }
        if required:
            new["required"].append("added")
    result = diff(old, new, REGISTRY if registry else SCHEMA)
    assert result.verdict == ("minor" if nullable and not required else "major")


@pytest.mark.parametrize("registry", [False, True])
@pytest.mark.parametrize("consumed", [(), ("added",), ("invented.v1/added",)])
def test_t3_new_record_or_table(registry, consumed):
    if registry:
        result = diff({}, {"added": table()}, REGISTRY, consumed=consumed)
        used = "added" in consumed
    else:
        result = compare(
            {SCHEMA: encoded(schema())},
            {
                SCHEMA: encoded(schema()),
                "contracts/invented.v1/added.schema.json": encoded(schema()),
            },
            consumed=consumed,
        )
        used = bool(consumed)
    assert result.verdict == ("major" if used else "minor")


@pytest.mark.parametrize(
    "case",
    [
        "semantics",
        "map",
        "keyword",
        "invalid",
        "unknown_file",
        "bad_shape",
        "registry_keyword",
    ],
)
def test_t4_unclassified(case):
    path = SCHEMA
    left, right = encoded(schema()), encoded(schema())
    if case == "semantics":
        path, left, right = SEMANTICS, b"Old meaning", b"New meaning"
    elif case == "map":
        path, left, right = "contracts/maps/activity_map.csv", b"a,b\n", b"a,c\n"
    elif case == "keyword":
        new = schema()
        new["properties"]["value"]["mystery"] = True
        right = encoded(new)
    elif case == "invalid":
        right = b"private-content-not-json"
    elif case == "unknown_file":
        path, left, right = "contracts/invented.v1/other.txt", b"a", b"b"
    elif case == "bad_shape":
        right = b"[]"
    else:
        path = REGISTRY
        left = encoded({"invented": table()})
        new = table()
        new["mystery"] = True
        right = encoded({"invented": new})
    result = compare({path: left}, {path: right}, consumed=())
    assert result.verdict == "unclassified"
    assert result.changes
    assert "private-content-not-json" not in "\n".join(result.lines)


def statement(path, left, right, kind="minor", reason="Reviewed invented meaning"):
    return Statement(
        path,
        hashlib.sha256(left).hexdigest(),
        hashlib.sha256(right).hexdigest(),
        kind,
        reason,
    )


@pytest.mark.parametrize("kind", ["minor", "major"])
def test_t5_valid_statement(kind):
    left, right = b"Old meaning", b"New meaning"
    result = compare(
        {SEMANTICS: left},
        {SEMANTICS: right},
        consumed=(),
        stated=[statement(SEMANTICS, left, right, kind)],
    )
    assert result.verdict == kind


@pytest.mark.parametrize(
    "wrong", ["path", "before", "after", "reason", "kind", "duplicate", "major", "json"]
)
def test_t5_wrong_statement(wrong):
    path, left, right = SEMANTICS, b"Old meaning", b"New meaning"
    entry = statement(path, left, right)
    reason = "statement_unmatched"
    if wrong == "path":
        entry = dataclasses.replace(entry, path=path + ".other")
    elif wrong in {"before", "after"}:
        entry = dataclasses.replace(entry, **{wrong + "_sha256": "0" * 64})
        reason = "statement_digest"
    elif wrong in {"reason", "kind"}:
        entry = dataclasses.replace(entry, **{wrong: " "})
        reason = "statement_invalid"
    elif wrong == "major":
        path, left = SCHEMA, encoded(schema())
        new = schema()
        del new["properties"]["value"]
        right = encoded(new)
        entry = statement(path, left, right)
        reason = "statement_major"
    elif wrong == "json":
        path, left, right = SCHEMA, b"{}", b"invalid"
        entry = statement(path, left, right)
        reason = "statement_not_text"
    entries = [entry, entry] if wrong == "duplicate" else [entry]
    if wrong == "duplicate":
        reason = "statement_duplicate"
    with pytest.raises(ValueError, match="^" + reason + "$"):
        compare({path: left}, {path: right}, consumed=(), stated=entries)


def test_t6_strength_and_new_major():
    old = schema()
    new = deepcopy(old)
    del new["properties"]["value"]
    result = compare(
        {SCHEMA: encoded(old), SEMANTICS: b"a"},
        {SCHEMA: encoded(new), SEMANTICS: b"b"},
        consumed=(),
    )
    assert result.verdict == "major"
    assert result.contracts[0].needs_new_major is True
    result = compare(
        {SCHEMA: encoded(old)},
        {SCHEMA: encoded(old), SCHEMA.replace("v1", "v2"): encoded(new)},
        consumed=(),
    )
    assert result.verdict == "none"
    assert [(c.name, c.kind, c.needs_new_major) for c in result.contracts] == [
        ("invented.v1", "none", False),
        ("invented.v2", "new", False),
    ]
    new = deepcopy(old)
    new["properties"]["added"] = {"type": ["string", "null"]}
    assert (
        compare(
            {SCHEMA: encoded(old), SEMANTICS: b"a"},
            {SCHEMA: encoded(new), SEMANTICS: b"b"},
            consumed=(),
        ).verdict
        == "unclassified"
    )


def test_t7_order_and_equal_nullable_forms():
    old = schema()
    old["required"].append("value")
    new = deepcopy(old)
    new["required"].reverse()
    new["properties"]["value"]["enum"].reverse()
    new["properties"]["value"]["type"].reverse()
    assert diff(old, new).verdict == "none"
    new["properties"]["value"] = {
        "anyOf": [{"type": "null"}, {"type": "string"}],
        "enum": [None, "b", "a"],
    }
    assert diff(old, new).verdict == "none"
    single = {"type": ["string"]}
    assert diff(single, {"type": "string"}).verdict == "none"
    raw = encoded(old)
    assert (
        compare(
            {SCHEMA: raw},
            {SCHEMA: json.dumps(old, indent=4, sort_keys=True).encode()},
            consumed=(),
        ).verdict
        == "none"
    )
    first, second = {"a": table(), "b": table()}, {"b": table(), "a": table()}
    second["a"]["columns"].reverse()
    second["b"]["columns"][1]["closed"].reverse()
    assert diff(first, second, REGISTRY).verdict == "none"


def test_t8_repository_contracts_against_themselves():
    root = repository_root(Path(__file__).parent)
    files = {
        p.relative_to(root).as_posix(): p.read_bytes()
        for p in (root / "contracts").rglob("*")
        if p.is_file()
    }
    files[REGISTRY] = (root / REGISTRY).read_bytes()
    result = compare(files, files, consumed=())
    assert result.verdict == "none"
    assert result.changes == ()
    with pytest.raises(dataclasses.FrozenInstanceError):
        result.verdict = "minor"


@settings(max_examples=30, deadline=None)
@given(
    st.dictionaries(
        st.text(alphabet="abcdef", min_size=1, max_size=5),
        st.sampled_from(["string", "integer", "boolean"]),
        min_size=1,
        max_size=8,
    )
)
def test_t9_generated_contracts(fields):
    old = {
        "type": "object",
        "properties": {name: {"type": kind} for name, kind in fields.items()},
    }
    assert diff(old, old).verdict == "none"
    new = deepcopy(old)
    del new["properties"][next(iter(fields))]
    assert diff(old, new).verdict == "major"
    before = {SCHEMA: encoded(old), SEMANTICS: b"Invented semantics"}
    after = {SCHEMA: encoded(new), SEMANTICS: b"Invented semantics"}
    assert compare(before, after, consumed=()) == compare(
        dict(reversed(list(before.items()))),
        dict(reversed(list(after.items()))),
        consumed=(),
    )


@pytest.mark.parametrize("case", ["removed", "renamed"])
def test_t2_registry_field_identity(case):
    old = {"invented": table()}
    new = deepcopy(old)
    if case == "removed":
        new["invented"]["columns"].pop()
    else:
        new["invented"]["columns"][1]["name"] = "renamed"
    result = diff(old, new, REGISTRY)
    assert "field_" + case in codes(result)
    assert result.verdict == "major"


@pytest.mark.parametrize("keyword", ["items", "anyOf", "oneOf"])
def test_t2_nested_schema_change(keyword):
    old = {keyword: {"type": "string"} if keyword == "items" else [{"type": "string"}]}
    new = {
        keyword: {"type": "integer"} if keyword == "items" else [{"type": "integer"}]
    }
    result = diff(old, new)
    assert "type_changed" in codes(result)
    assert result.verdict == "major"


@pytest.mark.parametrize("branch", ["anyOf", "oneOf"])
def test_t7_constrained_nullable_forms(branch):
    left = {"type": ["string", "null"], "pattern": "^a$"}
    right = {branch: [{"type": "string", "pattern": "^a$"}, {"type": "null"}]}
    assert diff(left, right).verdict == "none"


@pytest.mark.parametrize(
    "node",
    [
        {"enum": ["a", None]},
        {"const": None},
        {"anyOf": [{"type": "integer", "minimum": 0}, {"type": "null"}]},
    ],
)
def test_t3_nullable_without_type(node):
    old = schema()
    new = deepcopy(old)
    new["properties"]["added"] = node
    assert diff(old, new).verdict == "minor"


@pytest.mark.parametrize(
    "invalid",
    [
        b'{"type":"string","type":"integer"}',
        b'{"minimum":NaN}',
        b'{"maximum":Infinity}',
        b"\xff",
        b"[]",
    ],
)
def test_t4_invalid_json_is_content_free(invalid):
    result = compare({SCHEMA: b"{}"}, {SCHEMA: invalid}, consumed=())
    assert result.verdict == "unclassified"
    assert codes(result) == {"invalid_json"}


@pytest.mark.parametrize(
    "key,value",
    [
        ("type", []),
        ("required", "key"),
        ("enum", "a"),
        ("properties", []),
        ("anyOf", []),
        ("oneOf", "string"),
    ],
)
def test_t4_invalid_schema_shape(key, value):
    result = diff({}, {key: value})
    assert result.verdict == "unclassified"
    assert "invalid_shape" in codes(result)


@pytest.mark.parametrize(
    "key,value",
    [
        ("low", 1),
        ("closed", "a"),
        ("null_iff", {"column": "key", "unexpected": ["a"]}),
        ("name", "key"),
    ],
)
def test_t4_registry_lossy_inputs(key, value):
    old = {"invented": table()}
    new = deepcopy(old)
    new["invented"]["columns"][1][key] = value
    result = diff(old, new, REGISTRY)
    assert result.verdict == "unclassified"
    assert "invalid_shape" in codes(result)


def test_t4_unknown_unchanged_is_not_passed_over():
    raw = {"mystery": True}
    result = diff(raw, raw)
    assert result.verdict == "unclassified"
    assert codes(result) == {"unknown_keyword"}


def test_t1_uncertain_rename_stays_major():
    old = schema()
    new = deepcopy(old)
    del new["properties"]["value"]
    new["properties"]["other"] = {"type": ["integer", "null"]}
    assert diff(old, new).verdict == "major"
    assert "field_removed" in codes(diff(old, new))


def test_t5_unchanged_text_statement_is_unmatched():
    entry = statement(SEMANTICS, b"a", b"a")
    with pytest.raises(ValueError, match=r"^statement_unmatched$"):
        compare({SEMANTICS: b"a"}, {SEMANTICS: b"a"}, consumed=(), stated=[entry])


def test_t1_no_io_and_no_record_values(monkeypatch):
    old = schema()
    new = deepcopy(old)
    new["properties"]["value"]["enum"].append("invented-private-value")

    def forbidden(*args, **kwargs):
        pytest.fail("comparison attempted file access")

    monkeypatch.setattr(Path, "open", forbidden)
    result = diff(old, new)
    assert result.verdict == "major"
    assert len(result.lines) == len(result.changes)
    assert "invented-private-value" not in repr(result)
    assert "invented-private-value" not in "\n".join(result.lines)
    registry_old = {"invented": table()}
    registry_new = deepcopy(registry_old)
    registry_new["invented"]["writer"] = "privacy"
    assert diff(registry_old, registry_new, REGISTRY).verdict == "major"


@pytest.mark.parametrize("name", ["type", "enum", "required", "anyOf", "properties"])
def test_t7_reserved_property_names(name):
    old = {"type": "object", "properties": {name: {"type": "string"}}}
    assert diff(old, deepcopy(old)).verdict == "none"
    new = deepcopy(old)
    new["properties"][name] = {"type": "integer"}
    result = diff(old, new)
    assert result.verdict == "major"
    assert "type_changed" in codes(result)


def test_t2_object_enum_values_keep_their_exact_meaning():
    left = {"enum": [{"type": "string"}]}
    right = {"enum": [{"type": ["string"]}]}
    assert diff(left, right).verdict == "major"
    assert codes(diff(left, right)) == {"closed_changed"}


@pytest.mark.parametrize(
    "key", ["properties", "items", "additionalProperties", "anyOf", "oneOf"]
)
def test_t4_null_keyword_is_invalid_shape(key):
    result = diff({}, {key: None})
    assert result.verdict == "unclassified"
    assert "invalid_shape" in codes(result)


@pytest.mark.parametrize(
    "key,value",
    [
        ("minimum", "0"),
        ("maximum", True),
        ("precision", "2"),
        ("scale", 1.5),
        ("pattern", 1),
        ("format", None),
        ("$schema", False),
        ("$id", []),
        ("unit", {}),
    ],
)
def test_t4_scalar_keyword_shapes(key, value):
    result = diff({}, {key: value})
    assert result.verdict == "unclassified"
    assert "invalid_shape" in codes(result)


@pytest.mark.parametrize(
    "key,value",
    [
        ("key", "key"),
        ("open", "false"),
        ("parquet_catalogue", "true"),
        ("class", 0),
        ("grain", None),
        ("writer", True),
    ],
)
def test_t4_registry_metadata_shapes(key, value):
    old = {"invented": table()}
    new = deepcopy(old)
    new["invented"][key] = value
    result = diff(old, new, REGISTRY)
    assert result.verdict == "unclassified"
    assert "invalid_shape" in codes(result)


def test_t4_registry_invalid_column_and_missing_writer():
    old = {"invented": table()}
    new = deepcopy(old)
    new["invented"]["columns"] = ["invented"]
    assert codes(diff(old, new, REGISTRY)) == {"invalid_shape"}
    new = deepcopy(old)
    new["invented"]["writer"] = ""
    assert codes(diff(old, new, REGISTRY)) == {"invalid_shape"}


@pytest.mark.parametrize("part", ["precision", "scale"])
def test_t2_registry_decimal_parts(part):
    old = {"invented": table()}
    old["invented"]["columns"][1]["logical"] = "decimal(8,2)"
    new = deepcopy(old)
    new["invented"]["columns"][1]["logical"] = (
        "decimal(9,2)" if part == "precision" else "decimal(8,3)"
    )
    result = diff(old, new, REGISTRY)
    assert result.verdict == "major"
    assert part + "_changed" in codes(result)


def test_t7_registry_condition_and_key_orders():
    old = {"invented": table()}
    old["invented"]["key"] = ["key", "value"]
    old["invented"]["columns"][1]["null_iff"] = {"column": "key", "in": ["a", "b"]}
    new = deepcopy(old)
    new["invented"]["columns"][1]["null_iff"]["in"].reverse()
    assert diff(old, new, REGISTRY).verdict == "none"
    new["invented"]["key"].reverse()
    assert diff(old, new, REGISTRY).verdict == "major"


@pytest.mark.parametrize(
    "key,value,code",
    [
        ("required", [], "required_removed"),
        ("type", ["object", "null"], "null_relaxed"),
        ("$schema", "another-dialect", "dialect_changed"),
        ("$id", "another-identity", "identity_changed"),
    ],
)
def test_t2_conservative_changes(key, value, code):
    old = schema()
    if key in {"$schema", "$id"}:
        old[key] = "invented"
    new = deepcopy(old)
    new[key] = value
    result = diff(old, new)
    assert code in codes(result)
    assert result.verdict == ("unclassified" if key == "$schema" else "major")


@pytest.mark.parametrize("name", ["fact.schema.json", "crossing_classes.schema.json"])
def test_t7_special_schema_order(name):
    old = schema()
    new = deepcopy(old)
    new["properties"]["value"]["enum"].reverse()
    assert diff(old, new, "contracts/release.v1/" + name).verdict == "none"


def test_t5_major_has_two_independent_guards():
    old = schema()
    new = deepcopy(old)
    del new["properties"]["value"]
    left, right = encoded(old), encoded(new)
    with pytest.raises(ValueError) as raised:
        compare(
            {SCHEMA: left},
            {SCHEMA: right},
            consumed=(),
            stated=[statement(SCHEMA, left, right)],
        )
    assert str(raised.value) in {"statement_major", "statement_not_text"}


def test_t4_invalid_special_schema_keeps_both_findings():
    result = compare(
        {"contracts/release.v1/fact.schema.json": b"{}"},
        {"contracts/release.v1/fact.schema.json": b"invalid"},
        consumed=(),
    )
    assert result.verdict == "major"
    assert codes(result) == {"invalid_json", "fact_schema_changed"}


@pytest.mark.parametrize("closed", [{"enum": ["a", "b"]}, {"const": "a"}])
def test_t7_nullable_closed_branch_forms(closed):
    values = closed.get("enum", [closed.get("const")])
    left = {"type": ["string", "null"], "enum": [*values, None]}
    right = {"anyOf": [{"type": "string", **closed}, {"type": "null"}]}
    assert diff(left, right).verdict == "none"


@pytest.mark.parametrize("keyword", ["enum", "const"])
@pytest.mark.parametrize("old,new", [(False, 0), (True, 1), ({"v": False}, {"v": 0})])
def test_t2_json_boolean_is_not_a_number(keyword, old, new):
    left = {keyword: [old] if keyword == "enum" else old}
    right = {keyword: [new] if keyword == "enum" else new}
    result = diff(left, right)
    assert result.verdict == "major"
    assert "closed_changed" in codes(result)


def test_t2_adding_a_null_constant_is_major():
    result = diff({}, {"const": None})
    assert result.verdict == "major"
    assert "closed_changed" in codes(result)


def test_t2_bounds_keep_exact_decimal_digits():
    result = compare(
        {SCHEMA: b'{"type":"number","minimum":0.1}'},
        {SCHEMA: b'{"type":"number","minimum":0.10000000000000001}'},
        consumed=(),
    )
    assert result.verdict == "major"
    assert "bound_changed" in codes(result)


@pytest.mark.parametrize("keyword", ["enum", "const", "minimum"])
def test_t7_equal_numeric_spellings(keyword):
    first = {"enum": b"[1]", "const": b"1", "minimum": b"1"}[keyword]
    second = {"enum": b"[1.0]", "const": b"1.0", "minimum": b"1.0"}[keyword]
    prefix = ('{"' + keyword + '":').encode()
    result = compare(
        {SCHEMA: prefix + first + b"}"}, {SCHEMA: prefix + second + b"}"}, consumed=()
    )
    assert result.verdict == "none"


@pytest.mark.parametrize(
    "path",
    [
        "contracts/fact.v1.schema.json",
        "contracts/invented.v1/fact.schema.json",
        "contracts/release.v1/fact.schema.json",
    ],
)
def test_t6_fact_schema_belongs_to_release(path):
    result = diff({}, {"type": "string"}, path)
    assert result.verdict == "major"
    assert [(c.name, c.kind, c.needs_new_major) for c in result.contracts] == [
        ("release.v1", "major", True)
    ]


def test_t6_old_fact_schema_keeps_its_explicit_version():
    path = "contracts/release.v1/fact.schema.json"
    result = compare(
        {path: b"{}"},
        {
            path: b'{"type":"string"}',
            "contracts/release.v2/manifest.schema.json": b"{}",
        },
        consumed=(),
    )
    assert result.verdict == "major"
    assert [(c.name, c.kind, c.needs_new_major) for c in result.contracts] == [
        ("release.v1", "major", True),
        ("release.v2", "new", False),
    ]
