"""Invented places only: exact area counts and a value-free refusal boundary."""

import ast
import csv
import json
import re
from collections.abc import Callable
from dataclasses import FrozenInstanceError, fields, replace
from pathlib import Path
from typing import Any, cast

import pytest
from custodian.tests.mobility_fixtures import frame_cell
from custodian.tests.repository_root import repository_root
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.mobility.place_counts import (
    PlaceCount,
    PlaceRow,
    count_places,
    read_places,
)

KEY = "SYN-PLACE-SECRET-ALPHA"
NAME = "SYN Secret Sleeping Place"
CATEGORY = "SYN-secret-category"
LODGING = "SYN-lodging"
SHOP = "SYN-shop"
REVIEWED = frozenset({LODGING, SHOP})
LODGING_SET = frozenset({LODGING})
FRAME = (
    frame_cell(101, 71, "zone-alpha"),
    frame_cell(102, 72, "zone-beta"),
    frame_cell(103, 73, "zone-beta"),
)
PLACES = (
    PlaceRow("SYN-PLACE-ALPHA", LODGING, 101),
    PlaceRow("SYN-PLACE-BETA", SHOP, 101),
    PlaceRow("SYN-PLACE-GAMMA", SHOP, 102),
)


def test_t1_counts_three_cells_and_two_zones() -> None:
    result = count_places(PLACES, FRAME, REVIEWED, LODGING_SET)
    assert tuple((row.zone, row.cell, row.kind, row.count) for row in result) == (
        ("zone-alpha", 101, "all", 2),
        ("zone-alpha", 101, "lodging", 1),
        ("zone-beta", 102, "all", 1),
    )
    assert all(type(row.count) is int for row in result)


@settings(deadline=None)
@given(
    st.lists(st.tuples(st.sampled_from((101, 102, 103)), st.booleans())),
    st.data(),
)
def test_t2_conservation_lodging_bound_and_permutation(
    entries: list[tuple[int, bool]], data: st.DataObject
) -> None:
    places = tuple(
        PlaceRow(f"SYN-PLACE-{index}", LODGING if lodging else SHOP, cell)
        for index, (cell, lodging) in enumerate(entries)
    )
    result = count_places(places, FRAME, REVIEWED, LODGING_SET)
    all_counts = {row.cell: row.count for row in result if row.kind == "all"}
    assert sum(all_counts.values()) == len(places)
    assert {row.cell for row in result} == {cell for cell, _ in entries}
    for row in result:
        assert type(row.count) is int and row.count > 0
        if row.kind == "lodging":
            assert row.count <= all_counts[row.cell]
    shuffled = data.draw(st.permutations(places))
    assert count_places(tuple(shuffled), FRAME[::-1], REVIEWED, LODGING_SET) == result


READER_CASES = {
    "missing_place_id": "input_shape",
    "missing_category": "input_shape",
    "missing_cell": "input_shape",
    "key_number": "input_shape",
    "key_blank": "input_shape",
    "category_number": "input_shape",
    "category_padded": "input_shape",
    "cell_true": "input_shape",
    "cell_float": "input_shape",
    "cell_text": "input_shape",
    "cell_null": "input_shape",
    "cell_negative": "negative_count",
    "cell_overflow": "input_shape",
    "duplicate_place": "repeated_row",
    "broken": "input_shape",
    "broken_after_valid": "input_shape",
    "duplicate_member": "input_shape",
    "deep_json": "input_shape",
    "huge_number": "input_shape",
    "non_object": "input_shape",
    "empty": "input_shape",
    "blank_line": "input_shape",
    "missing_file": "input_unreadable",
    "directory": "input_unreadable",
    "not_utf8": "input_unreadable",
    "path_text": "input_shape",
}


def _reader_case(path: Path, case: str) -> Callable[[], object]:
    row: dict[str, object] = {
        "place_id": KEY,
        "category": CATEGORY,
        "cell": 101,
        "name": NAME,
        "lon": 1.25,
        "lat": 2.5,
    }
    if case.startswith("missing_") and case != "missing_file":
        del row[case.removeprefix("missing_")]
    changes: dict[str, tuple[str, object]] = {
        "key_number": ("place_id", 7),
        "key_blank": ("place_id", ""),
        "category_number": ("category", 7),
        "category_padded": ("category", f" {CATEGORY}"),
        "cell_true": ("cell", True),
        "cell_float": ("cell", 101.0),
        "cell_text": ("cell", "101"),
        "cell_null": ("cell", None),
        "cell_negative": ("cell", -1),
        "cell_overflow": ("cell", 2**63),
    }
    if case in changes:
        field, value = changes[case]
        row[field] = value
    source = json.dumps(row) + "\n"
    sources = {
        "duplicate_place": source * 2,
        "broken": f'{{"name": "{NAME}",',
        "broken_after_valid": source + "{",
        "duplicate_member": source.replace("{", '{"cell": 102,', 1),
        "deep_json": "[" * 2000,
        "huge_number": '{"cell": ' + "9" * 5000 + "}",
        "non_object": source + "[]\n",
        "empty": "",
        "blank_line": source + "\n",
    }
    if case == "missing_file":
        pass
    elif case == "directory":
        path.mkdir()
    elif case == "not_utf8":
        path.write_bytes(b"\xff")
    else:
        path.write_text(sources.get(case, source), encoding="utf-8")
    argument: Any = str(path) if case == "path_text" else path
    return lambda: read_places(argument)


COUNT_CASES = {
    "outside_cell": "outside_frame",
    "unknown_category": "unknown_enum",
    "empty_lodging": "unknown_enum",
    "unreviewed_lodging": "unknown_enum",
    "duplicate_frame": "outside_frame",
    "duplicate_place": "repeated_row",
    "cell_true": "input_shape",
    "frame_true": "input_shape",
    "places_list": "input_shape",
    "frame_list": "input_shape",
    "wrong_row": "person_row",
    "reviewed_list": "input_shape",
    "lodging_list": "input_shape",
    "reviewed_mutable": "input_shape",
    "lodging_mutable": "input_shape",
    "reviewed_number": "input_shape",
    "lodging_number": "input_shape",
}


def _count_case(case: str) -> Callable[[], object]:
    places = (PlaceRow(KEY, LODGING, 101),)
    args: dict[str, Any] = {
        "places": places,
        "frame": FRAME,
        "reviewed_categories": REVIEWED,
        "lodging_categories": LODGING_SET,
    }
    changes: dict[str, dict[str, Any]] = {
        "outside_cell": {"places": (replace(places[0], cell=104),)},
        "unknown_category": {"places": (replace(places[0], category=CATEGORY),)},
        "empty_lodging": {"lodging_categories": frozenset()},
        "unreviewed_lodging": {"lodging_categories": frozenset({CATEGORY})},
        "duplicate_frame": {"frame": (*FRAME, FRAME[0])},
        "duplicate_place": {"places": places * 2},
        "cell_true": {
            "places": (replace(places[0], cell=True),),
            "frame": (frame_cell(1, 71, "zone-alpha"),),
        },
        "frame_true": {"frame": (replace(FRAME[0], cell=True), *FRAME[1:])},
        "places_list": {"places": list(places)},
        "frame_list": {"frame": list(FRAME)},
        "wrong_row": {"places": ({"place_id": KEY, "name": NAME},)},
        "reviewed_list": {"reviewed_categories": list(REVIEWED)},
        "lodging_list": {"lodging_categories": list(LODGING_SET)},
        "reviewed_mutable": {"reviewed_categories": set(REVIEWED)},
        "lodging_mutable": {"lodging_categories": set(LODGING_SET)},
        "reviewed_number": {"reviewed_categories": frozenset({LODGING, 7})},
        "lodging_number": {"lodging_categories": frozenset({7})},
    }
    args.update(changes[case])
    return lambda: count_places(**args)


@pytest.mark.parametrize("case,code", READER_CASES.items())
def test_t3_reader_refusals(tmp_path: Path, case: str, code: str) -> None:
    action = _reader_case(tmp_path / "SYN-private-table.jsonl", case)
    with pytest.raises(MobilityRefusal) as caught:
        action()
    assert str(caught.value) == code


@pytest.mark.parametrize("case,code", COUNT_CASES.items())
def test_t3_count_refusals(case: str, code: str) -> None:
    with pytest.raises(MobilityRefusal) as caught:
        _count_case(case)()
    assert str(caught.value) == code


@pytest.mark.parametrize(
    "stage,case",
    [("read", c) for c in READER_CASES] + [("count", c) for c in COUNT_CASES],
)
def test_t4_no_refusal_leaks(tmp_path: Path, stage: str, case: str) -> None:
    path = tmp_path / "SYN-private-table.jsonl"
    action = _reader_case(path, case) if stage == "read" else _count_case(case)
    with pytest.raises(MobilityRefusal) as caught:
        action()
    error = caught.value
    exposed = repr((str(error), error.args, error.__cause__, error.__context__))
    for planted in (KEY, NAME, CATEGORY, LODGING, SHOP, str(path), "1.25", "2.5"):
        assert planted not in exposed
    assert error.__cause__ is None
    assert error.__context__ is None


def test_t4_row_fields_are_exact_and_frozen(tmp_path: Path) -> None:
    path = tmp_path / "SYN-table.jsonl"
    path.write_text(json.dumps({"place_id": KEY, "category": LODGING, "cell": 101}))
    places = read_places(path)
    counts = count_places(places, FRAME, REVIEWED, LODGING_SET)
    assert tuple(field.name for field in fields(PlaceRow)) == (
        "place_id",
        "category",
        "cell",
    )
    assert tuple(field.name for field in fields(PlaceCount)) == (
        "zone",
        "cell",
        "kind",
        "count",
    )
    assert set(vars(places[0])) == {"place_id", "category", "cell"}
    assert set(vars(counts[0])) == {"zone", "cell", "kind", "count"}
    with pytest.raises(FrozenInstanceError):
        cast("Any", places[0]).cell = 102
    with pytest.raises(FrozenInstanceError):
        cast("Any", counts[0]).count = 2


def test_t5_complete_pub_place_projects_only_three_fields(tmp_path: Path) -> None:
    row = {
        "place_id": KEY,
        "name": NAME,
        "name_ar": "SYN اسم مخترع",
        "category": LODGING,
        "lon": 1.25,
        "lat": 2.5,
        "cell": 101,
        "source_release": "SYN-release",
        "source_provider": "SYN-provider",
        "licence": "SYN-fixture",
        "confidence": 0.5,
        "merged_ids": "SYN-merged-alpha;SYN-merged-beta",
        "display_context": None,
    }
    path = tmp_path / "SYN-pub_place.jsonl"
    path.write_text(json.dumps(row), encoding="utf-8")
    result = read_places(path)
    assert result == (PlaceRow(KEY, LODGING, 101),)
    assert vars(result[0]) == {
        key: row[key] for key in ("place_id", "category", "cell")
    }
    assert NAME not in repr(result)


def test_t6_all_reviewed_categories_admitted_unchanged(tmp_path: Path) -> None:
    review = (
        Path(__file__).resolve().parents[1]
        / "publicdata/review/places_ovt_categories.csv"
    )
    with review.open(encoding="utf-8", newline="") as stream:
        reviewed = frozenset(row["basic_category"] for row in csv.DictReader(stream))
    path = tmp_path / "SYN-every-category.jsonl"
    path.write_text(
        "\n".join(
            json.dumps(
                {"place_id": f"SYN-PLACE-{i}", "category": category, "cell": 101}
            )
            for i, category in enumerate(sorted(reviewed))
        ),
        encoding="utf-8",
    )
    places = read_places(path)
    # All categories here is a test input, never a lodging policy for the caller.
    counts = count_places(places, FRAME, reviewed, reviewed)
    assert counts == (
        PlaceCount("zone-alpha", 101, "all", len(reviewed)),
        PlaceCount("zone-alpha", 101, "lodging", len(reviewed)),
    )
    with pytest.raises(MobilityRefusal) as caught:
        count_places(
            places,
            FRAME,
            reviewed - {places[0].category},
            frozenset({places[-1].category}),
        )
    assert str(caught.value) == "unknown_enum"


_CALL_TARGETS = frozenset(
    {
        "eii_custodian.mobility.place_counts.PlaceRow",
        "eii_custodian.mobility.place_counts.PlaceCount",
        "eii_custodian.mobility.place_counts.read_places",
        "eii_custodian.mobility.place_counts.count_places",
        "eii_custodian.mobility.visitors.visitor_levels",
        "eii_custodian.mobility.models.PresenceRequest",
        "eii_custodian.mobility.models.CategoryWeight",
        "eii_custodian.mobility.models.CellWeight",
    }
)
_TEXT_NAMES = frozenset(
    {
        "PresenceRequest",
        "CategoryWeight",
        "CellWeight",
        "read_places",
        "count_places",
    }
)
_TEXT_ALLOWED = {
    "PresenceRequest": frozenset({"mobility/models.py", "mobility/world_request.py"}),
    "CategoryWeight": frozenset({"mobility/models.py", "mobility/cell_weights.py"}),
    "CellWeight": frozenset(
        {"mobility/models.py", "mobility/cell_weights.py", "mobility/visitors.py"}
    ),
    "read_places": frozenset(
        {
            "mobility/place_counts.py",
            "mobility/visitor_places.py",
            "mobility/world_request.py",
        }
    ),
    "count_places": frozenset(
        {"mobility/place_counts.py", "mobility/visitor_places.py"}
    ),
}


def _resolved_name(node: ast.expr, aliases: dict[str, str]) -> str:
    if isinstance(node, ast.Name):
        return aliases.get(node.id, node.id)
    if isinstance(node, ast.Attribute):
        return _resolved_name(node.value, aliases) + "." + node.attr
    if (
        isinstance(node, ast.Call)
        and _resolved_name(node.func, aliases) == "importlib.import_module"
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and isinstance(node.args[0].value, str)
    ):
        return node.args[0].value
    return ""


def _loaded_text_name(node: ast.Call) -> str | None:
    """A guarded name loaded as text, by getattr, or as a module attribute."""
    if isinstance(node.func, ast.Name) and node.func.id in {"getattr", "globals"}:
        if node.func.id == "getattr" and len(node.args) >= 2:
            key = node.args[1]
            if isinstance(key, ast.Constant) and key.value in _TEXT_NAMES:
                return str(key.value)
        if node.func.id == "globals":
            return None
    if (
        isinstance(node.func, ast.Attribute)
        and node.func.attr == "get"
        and node.args
        and isinstance(node.args[0], ast.Constant)
        and node.args[0].value in _TEXT_NAMES
    ):
        return str(node.args[0].value)
    return None


def _text_loads(source: str) -> tuple[str, ...]:
    """Guarded names that appear as string constants, including a load as text."""
    found: list[str] = []
    tree = ast.parse(source)
    skip = set()
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            body = getattr(node, "body", ())
            if (
                body
                and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant)
                and isinstance(body[0].value.value, str)
            ):
                skip.add(id(body[0].value))
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and node.value in _TEXT_NAMES
            and id(node) not in skip
        ):
            found.append(node.value)
    return tuple(found)


def _mobility_calls(source: str, module: str) -> tuple[tuple[str, str], ...]:
    """Resolve imported call names and keep their enclosing function names."""
    found: list[tuple[str, str]] = []

    def walk(node: ast.AST, aliases: dict[str, str], function: str) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            aliases = aliases.copy()
            function = ".".join(filter(None, (function, node.name)))
        if isinstance(node, ast.Import):
            for item in node.names:
                aliases[item.asname or item.name.split(".")[0]] = (
                    item.name if item.asname else item.name.split(".")[0]
                )
        elif isinstance(node, ast.ImportFrom):
            base = node.module or ""
            if node.level:
                base = ".".join([*module.split(".")[: -node.level], base]).rstrip(".")
            for item in node.names:
                aliases[item.asname or item.name] = base + "." + item.name
        elif isinstance(node, ast.Assign | ast.AnnAssign):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if node.value is not None:
                value = _resolved_name(node.value, aliases)
                for target in targets:
                    if isinstance(target, ast.Name):
                        aliases[target.id] = value
        elif isinstance(node, ast.Call):
            name = _resolved_name(node.func, aliases)
            if name in _CALL_TARGETS:
                found.append((function, name))
            loaded = _loaded_text_name(node)
            if loaded is not None:
                found.append((function, loaded))
        for child in ast.iter_child_nodes(node):
            walk(child, aliases, function)

    tree = ast.parse(source)
    defined = {
        node.name: module + "." + node.name
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
    }
    walk(tree, defined, "<module>")
    return tuple(found)


@pytest.mark.parametrize(
    "source",
    (
        "from eii_custodian.mobility.place_counts import PlaceCount\n"
        "from eii_custodian.mobility.visitors import visitor_levels\n"
        "def outer():\n def inner():\n  PlaceCount(); visitor_levels()\n",
        "from eii_custodian.mobility.place_counts import PlaceCount as tally\n"
        "from eii_custodian.mobility.visitors import visitor_levels as visit\n"
        "def outer():\n def inner():\n  tally(); visit()\n",
        "import eii_custodian.mobility.place_counts\n"
        "import eii_custodian.mobility.visitors\n"
        "def outer():\n def inner():\n"
        "  eii_custodian.mobility.place_counts.PlaceCount(); "
        "eii_custodian.mobility.visitors.visitor_levels()\n",
        "import eii_custodian.mobility.place_counts as counts\n"
        "import eii_custodian.mobility.visitors as visits\n"
        "def outer():\n def inner():\n  counts.PlaceCount(); visits.visitor_levels()\n",
        "from .place_counts import PlaceCount as tally\n"
        "from . import visitors as visits\n"
        "def outer():\n def inner():\n  tally(); visits.visitor_levels()\n",
    ),
    ids=("plain_from", "renamed_from", "plain_module", "renamed_module", "relative"),
)
def test_call_inventory_resolves_all_five_import_forms(source: str) -> None:
    assert _mobility_calls(source, "eii_custodian.mobility.invented") == (
        ("<module>.outer.inner", "eii_custodian.mobility.place_counts.PlaceCount"),
        ("<module>.outer.inner", "eii_custodian.mobility.visitors.visitor_levels"),
    )


@pytest.mark.parametrize(
    "source",
    (
        "from eii_custodian.mobility.models import PresenceRequest\n"
        "second = PresenceRequest\nsecond()\n",
        "from importlib import import_module\n"
        "makers = import_module('eii_custodian.mobility.models')\n"
        "makers.PresenceRequest()\n",
    ),
)
def test_maker_guard_finds_assigned_and_import_module_names(source):
    assert ("<module>", "eii_custodian.mobility.models.PresenceRequest") in (
        _mobility_calls(source, "eii_custodian.mobility.invented")
    )


def test_place_rows_counts_and_visitor_levels_have_only_the_one_production_route() -> (
    None
):
    package = repository_root(Path(__file__)) / "custodian/src/eii_custodian/mobility"
    actual = []
    for path in sorted(package.rglob("*.py")):
        module = "eii_custodian.mobility." + ".".join(
            path.relative_to(package).with_suffix("").parts
        )
        actual.extend(
            (path.relative_to(package).as_posix(), function, name)
            for function, name in _mobility_calls(
                path.read_text(encoding="utf-8"), module
            )
        )
    creations = [
        row
        for row in actual
        if row[2].endswith((".PlaceRow", ".PlaceCount", ".visitor_levels"))
    ]
    assert creations == [
        (
            "place_counts.py",
            "<module>.read_places",
            "eii_custodian.mobility.place_counts.PlaceRow",
        ),
        (
            "place_counts.py",
            "<module>.count_places",
            "eii_custodian.mobility.place_counts.PlaceCount",
        ),
        (
            "visitor_places.py",
            "<module>.visitor_levels_from_rows",
            "eii_custodian.mobility.visitors.visitor_levels",
        ),
    ]
    assert [row for row in actual if row[0] == "visitor_places.py"] == [
        (
            "visitor_places.py",
            "<module>.visitor_levels_from_places",
            "eii_custodian.mobility.place_counts.read_places",
        ),
        (
            "visitor_places.py",
            "<module>.visitor_levels_from_rows",
            "eii_custodian.mobility.place_counts.count_places",
        ),
        (
            "visitor_places.py",
            "<module>.visitor_levels_from_rows",
            "eii_custodian.mobility.visitors.visitor_levels",
        ),
    ]


def test_no_other_source_file_names_the_makers_of_counts_and_visitor_levels() -> None:
    source = repository_root(Path(__file__)) / "custodian/src/eii_custodian"
    named = {
        name: [
            path.relative_to(source).as_posix()
            for path in sorted(source.rglob("*.py"))
            if re.search(rf"\b{name}\b", path.read_text(encoding="utf-8"))
        ]
        for name in ("PlaceCount", "visitor_levels")
    }
    assert named == {
        "PlaceCount": ["mobility/place_counts.py"],
        "visitor_levels": ["mobility/visitor_places.py", "mobility/visitors.py"],
    }


def test_request_weights_and_place_readers_have_only_the_closed_makers() -> None:
    source = repository_root(Path(__file__)) / "custodian/src/eii_custodian"
    made: dict[str, list[str]] = {
        "PresenceRequest": [],
        "CategoryWeight": [],
        "CellWeight": [],
        "read_places": [],
        "count_places": [],
    }
    text_hits: dict[str, list[str]] = {name: [] for name in _TEXT_NAMES}
    for path in sorted(source.rglob("*.py")):
        relative = path.relative_to(source).as_posix()
        module = "eii_custodian." + ".".join(
            path.relative_to(source).with_suffix("").parts
        )
        text = path.read_text(encoding="utf-8")
        for _function, name in _mobility_calls(text, module):
            short = name.rsplit(".", 1)[-1]
            if short in made and relative not in made[short]:
                made[short].append(relative)
        for name in _text_loads(text):
            if relative not in text_hits[name]:
                text_hits[name].append(relative)
    assert made == {
        "PresenceRequest": ["mobility/world_request.py"],
        "CategoryWeight": ["mobility/cell_weights.py"],
        "CellWeight": ["mobility/cell_weights.py", "mobility/visitors.py"],
        "read_places": ["mobility/visitor_places.py", "mobility/world_request.py"],
        "count_places": ["mobility/visitor_places.py"],
    }
    for name, allowed in _TEXT_ALLOWED.items():
        extra = [path for path in text_hits[name] if path not in allowed]
        assert extra == [], name


@settings(deadline=None, derandomize=True, max_examples=25)
@given(st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=1, max_size=16))
def test_import_alias_spelling_preserves_the_resolved_call_inventory(
    suffix: str,
) -> None:
    alias = "syn_" + suffix
    source = (
        f"from .place_counts import PlaceRow as {alias}\n"
        f"def {alias}_function():\n {alias}()\n"
    )
    assert _mobility_calls(source, "eii_custodian.mobility.invented") == (
        (f"<module>.{alias}_function", "eii_custodian.mobility.place_counts.PlaceRow"),
    )


@settings(deadline=None, derandomize=True, max_examples=25)
@given(st.text(alphabet="abcdefghijklmnopqrstuvwxyz", min_size=1, max_size=16))
def test_assigned_module_and_maker_alias_chains_keep_the_inventory(suffix):
    source = (
        "from importlib import import_module as load\n"
        "makers = load('eii_custodian.mobility.models')\n"
        f"syn_{suffix} = makers.PresenceRequest\n"
        f"second = syn_{suffix}\nsecond()\n"
    )
    assert _mobility_calls(source, "eii_custodian.mobility.invented") == (
        ("<module>", "eii_custodian.mobility.models.PresenceRequest"),
    )
