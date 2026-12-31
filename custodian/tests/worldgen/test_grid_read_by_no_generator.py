"""S4-T10 (SYN-13, DAT-141): the population grid reaches a generator collapsed only.

The guard beside the weight reader looks at one file. Here every module of the two
folders that hold generators is read: which public modules it may load, and where
it may name the grid. Both lists are closed, so a new use turns a case red and is
looked at by a person. Not seen: a name that is put together at run time, a file
that is run by its path, and what another module loads or holds for its own ends.
"""

from __future__ import annotations

import ast
import re
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.test_dat141_schema_scan import _denied_category
from custodian.tests.test_population_collapse import specimen
from custodian.tests.worldgen.test_window_linkage import generate, invented_walk

from eii_custodian.mobility.inputs import ANCHOR_ROLE, ANCHOR_SOURCE_IDS
from eii_custodian.publicdata.grids.collapse import write_collapsed

ROOT = repository_root(Path(__file__))
SOURCE = ROOT / "custodian/src/eii_custodian"
MANIFEST = ROOT / "custodian/worldgen/calibration_manifest.yaml"
FOLDERS = ("worldgen", "mobility")
PUBLIC = "eii_custodian.publicdata"
GRIDS = f"{PUBLIC}.grids"
GRID = re.compile(r"worldpop|agesex|\bgrids\b", re.IGNORECASE)
# The key of the grid, and its number in the sources of document 05.
GRID_SOURCES = {"worldpop_qat_agesex", "S42"}
WEIGHT = "pop.within_zone_weight_agesex"

# The weather of the public cache is checked by the package that also holds the
# grid. Nothing else of that package is used, see the third case.
LOADED = {"mobility/cache_admission.py": {f"{GRIDS}.build", f"{GRIDS}.weather"}}
NAMED = {
    "mobility/cache_admission.py": {f"{GRIDS}.build", f"{GRIDS}.weather"},
    "worldgen/population_weights.py": {WEIGHT, "worldpop_qat_agesex", "grids"},
    "worldgen/residence/parameters.py": {WEIGHT, "agesex_collapsed"},
}
USED = {f"{GRIDS}.build": {"cached_bytes"}, f"{GRIDS}.weather": {"validate_weather"}}
UNKNOWN = f"{GRIDS}.unknown"
ABOVE = {"eii_custodian", PUBLIC}
OTHER_LOADERS = {
    "__import__",
    "run_module",
    "run_path",
    "spec_from_file_location",
    "SourceFileLoader",
}
# Decision 0037 gives the employment records this one field, in these two files.
ADMITTED = {
    ("feed/employment_spell.csv", "gender"),
    ("scratch/employment_spell.csv", "gender"),
}


def modules(root: Path) -> dict[str, ast.Module]:
    return {
        str(path.relative_to(root)): ast.parse(path.read_text("utf-8"))
        for folder in FOLDERS
        for path in sorted((root / folder).rglob("*.py"))
    }


def loaded(name: str, tree: ast.Module) -> set[str]:
    """What a file loads by an import, a late import or a call of `import_module`.

    A loader under another name, a relative or unknown target and each other way
    to load or run code count as a load of the grid, so that a person looks. The
    grid can be reached through the packages above it too, in many forms; so a file
    that holds one of these, or takes all names of one, counts as a load as well.
    """
    package = ["eii_custodian", *Path(name).parts[:-1]]
    found: set[str] = set()
    held: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found |= {alias.name for alias in node.names}
            # Without a second name the import holds the first package of the path.
            held |= {a.name if a.asname else a.name.split(".")[0] for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            above = package[: len(package) - node.level + 1] if node.level else []
            base = ".".join([*above, *([node.module] if node.module else [])])
            taken = {f"{base}.{alias.name}" for alias in node.names}
            found |= {base, *taken}
            held |= {base} if f"{base}.*" in taken else taken
            if base == "importlib" and any(alias.asname for alias in node.names):
                found.add(UNKNOWN)
        elif isinstance(node, ast.Call):
            called = node.func
            word = called.attr if isinstance(called, ast.Attribute) else ""
            word = called.id if isinstance(called, ast.Name) else word
            if word == "import_module":
                target = node.args[0] if node.args else None
                name_of = target.value if isinstance(target, ast.Constant) else "."
                found.add(UNKNOWN if str(name_of).startswith(".") else str(name_of))
            elif word in OTHER_LOADERS or (
                isinstance(called, ast.Name) and word in {"exec", "eval"}
            ):
                found.add(UNKNOWN)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            held.add(node.value)
    return found | ({UNKNOWN} if held & ABOVE else set())


def grid_loads(root: Path) -> dict[str, set[str]]:
    found = {
        name: {
            load
            for load in loaded(name, tree)
            if load == GRIDS or load.startswith(f"{GRIDS}.")
        }
        for name, tree in modules(root).items()
    }
    return {name: loads for name, loads in found.items() if loads}


def grid_names(root: Path) -> dict[str, set[str]]:
    found = {
        name: {
            node.value
            for node in ast.walk(tree)
            if isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and GRID.search(node.value)
        }
        for name, tree in modules(root).items()
    }
    return {name: words for name, words in found.items() if words}


def grid_use(tree: ast.Module) -> dict[str, set[str]]:
    """What a file takes from each module of the grid package that it asks for.

    A module may be bound to one name and only its parts may be read. Any other
    use of the module or of the name counts as the word `whole`.
    """
    parents = {
        child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)
    }
    used: dict[str, set[str]] = {}
    bound: dict[str, str] = {}
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)):
            continue
        target = node.args[0] if node.args else None
        asked = target.value if isinstance(target, ast.Constant) else ""
        if node.func.id != "_dependency" or not str(asked).startswith(GRIDS):
            continue
        use = used.setdefault(str(asked), set())
        above = parents[node]
        if isinstance(above, ast.Assign) and isinstance(above.targets[0], ast.Name):
            bound[above.targets[0].id] = str(asked)
        else:
            use.add(above.attr if isinstance(above, ast.Attribute) else "whole")
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Name)
            and isinstance(node.ctx, ast.Load)
            and node.id in bound
        ):
            above = parents[node]
            part = above.attr if isinstance(above, ast.Attribute) else "whole"
            used[bound[node.id]].add(part)
    return used


def test_no_generator_loads_the_grid_package_but_for_the_weather() -> None:
    assert len(modules(SOURCE)) > 100
    assert grid_loads(SOURCE) == LOADED


def test_the_grid_is_named_in_the_weight_reader_and_the_homes_choice_only() -> None:
    assert grid_names(SOURCE) == NAMED


def test_of_the_grid_package_only_the_weather_check_is_used() -> None:
    tree = modules(SOURCE)["mobility/cache_admission.py"]
    assert grid_use(tree) == USED


@pytest.mark.parametrize(
    ("text", "part"),
    [
        ("_dependency({0!r}).build_grids(1)", "build_grids"),
        ("grids = _dependency({0!r})\ngrids.build_grids(1)", "build_grids"),
        ("grids = _dependency({0!r})\nother = grids\nother.build_grids(1)", "whole"),
        ("grids = _dependency({0!r})\ngetattr(grids, NAME)(1)", "whole"),
        ("take(_dependency({0!r}))", "whole"),
    ],
)
def test_each_other_use_of_the_package_is_seen(text: str, part: str) -> None:
    build = f"{GRIDS}.build"
    assert grid_use(ast.parse(text.format(build))) == {build: {part}}


@pytest.mark.parametrize(
    "text",
    [
        "import eii_custodian.publicdata.grids.population",
        "from eii_custodian.publicdata import grids",
        "from eii_custodian.publicdata.grids.population import read_population",
        "from ..publicdata.grids import population",
        "def late():\n    from ..publicdata.grids.build import build_grids",
        "import importlib\nimportlib.import_module('eii_custodian.publicdata.grids')",
        "from importlib import import_module\nimport_module(NAME)",
        "from importlib import import_module as load\nload('any')",
        "import importlib as i\ni.import_module('.grids', 'eii_custodian.publicdata')",
        "__import__('eii_custodian.publicdata', fromlist=['grids'])",
        "import runpy\nrunpy.run_path(PLACE)",
        "exec(TEXT)",
        "import eii_custodian.publicdata",
        "import eii_custodian.mobility.inputs",
        "import eii_custodian as top",
        "import eii_custodian.publicdata as public",
        "from eii_custodian import publicdata",
        "from .. import publicdata as public",
        "from .. import *",
        "import importlib\nimportlib.import_module('eii_custodian.publicdata')",
        "import sys\nsys.modules['eii_custodian']",
        "from eii_custodian.publicdata import *",
    ],
)
def test_each_form_of_loading_the_grid_is_seen(tmp_path: Path, text: str) -> None:
    for folder in FOLDERS:
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "syn_new.py").write_text(text, encoding="utf-8")
    assert set(grid_loads(tmp_path)) == {f"{folder}/syn_new.py" for folder in FOLDERS}


def test_the_table_of_ages_is_seen_by_its_name(tmp_path: Path) -> None:
    (tmp_path / "worldgen").mkdir()
    text = 'TABLE = "pub_pop_agesex_grid"\nKEY = "worldpop_qat_agesex/2025/m/25"\n'
    (tmp_path / "worldgen/syn_new.py").write_text(text, encoding="utf-8")
    assert len(grid_names(tmp_path)["worldgen/syn_new.py"]) == 2


def test_the_grid_feeds_one_entry_and_the_movement_split_another_source() -> None:
    entries = yaml.safe_load(MANIFEST.read_text("utf-8"))
    from_grid = {
        name
        for name, entry in entries.items()
        if GRID_SOURCES & set(entry.get("source_ids") or [])
    }
    assert from_grid == {WEIGHT}
    # S1 is the open data portal, whose municipal table the movement split reads.
    assert entries[ANCHOR_ROLE]["source_ids"] == ["S1"]
    assert {"pop_muni_age_sex", "invented_pop_muni_age_sex"} == ANCHOR_SOURCE_IDS


def test_the_collapsed_file_does_not_follow_age_or_sex(tmp_path: Path) -> None:
    """The people of a square trade places over all ages and sexes; no byte moves."""
    rows = specimen()
    turned = [
        row | {"people": other["people"]}
        for row, other in zip(rows, [*rows[1:], rows[0]], strict=True)
    ]
    one = [
        row | {"people": Decimal(14) if index == 0 else Decimal(0)}
        for index, row in enumerate(rows)
    ]
    written = []
    for at, form in enumerate((rows, turned, one)):
        folder = tmp_path / str(at)
        folder.mkdir()
        made = write_collapsed(folder, form, True, {})
        assert made is not None
        written.append((folder / made["file"]).read_bytes())
    assert turned != rows
    assert written[0] == written[1] == written[2]


def test_no_generated_table_has_a_column_of_age_or_sex(tmp_path: Path) -> None:
    window = generate(tmp_path / "window", *invented_walk())
    headers = {
        str(path.relative_to(window.root)): path.read_text("utf-8")
        .splitlines()[0]
        .split(",")
        for path in window.root.rglob("*.csv")
    }
    assert {name.split("/")[0] for name in headers} >= {
        "register",
        "feed",
        "homes",
        "pay",
    }
    denied = {
        (name, column)
        for name, header in headers.items()
        for column in header
        if _denied_category(column) in {"age", "sex"}
    }
    assert denied == ADMITTED
