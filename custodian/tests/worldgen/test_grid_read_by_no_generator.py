"""S4-T10 (SYN-13, DAT-141): the population grid reaches a generator collapsed only.

The guard beside the weight reader looks at one file. Here every module of the two
folders that hold generators is read: which public modules it may load, and where
it may name the grid. Both lists are closed, so a new use turns a case red and is
looked at by a person. This reads code and runs none, so it cannot close every way.
Not seen: a name or a loader that is put together or handed on at run time, a file
that is run by its path, what another module loads or holds for its own ends, and
which entry a permitted call asks for: only the number of such calls is held.
"""

from __future__ import annotations

import ast
import re
from collections import Counter
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.test_dat141_schema_scan import _denied_category
from custodian.tests.test_population_collapse import specimen
from custodian.tests.worldgen.test_window_linkage import generate, invented_walk

from eii_custodian.linkage.bundles import _header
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
# The entry of the hourly weather takes the same check and its error, both by name.
PROFILES = "worldgen/calibration/weather_profiles.py"
LOADED = {
    "mobility/cache_admission.py": {f"{GRIDS}.build", f"{GRIDS}.weather"},
    PROFILES: {
        f"{GRIDS}.contracts",
        f"{GRIDS}.contracts.GridError",
        f"{GRIDS}.weather",
        f"{GRIDS}.weather.validate_weather",
    },
}
NAMED = {
    "mobility/cache_admission.py": {f"{GRIDS}.build", f"{GRIDS}.weather"},
    "worldgen/population_weights.py": {WEIGHT, "worldpop_qat_agesex", "grids"},
    # It holds the source of its handed weights against this one name; it reads no grid.
    "worldgen/residence/families.py": {"agesex_collapsed"},
    "worldgen/residence/parameters.py": {WEIGHT, "agesex_collapsed"},
    # It takes its weights from the weight reader and refuses every other source.
    "worldgen/resident_cells.py": {"agesex_collapsed"},
}
# Each part is used at one place. A second use, for another entry, is looked at.
USED = {
    f"{GRIDS}.build": {"cached_bytes": 1},
    f"{GRIDS}.weather": {"validate_weather": 1},
}
UNKNOWN = f"{GRIDS}.unknown"
ABOVE = {"eii_custodian", PUBLIC}
OTHER_LOADERS = {
    "__import__",
    "run_module",
    "run_path",
    "spec_from_file_location",
    "SourceFileLoader",
}
RENAMED = OTHER_LOADERS | {"import_module", "exec", "eval"}
# Decision 0037 gives the employment records this one field, in these three files.
EMPTY_TABLE = "register/employment/employment_spell.parquet"
ADMITTED = {
    (EMPTY_TABLE, "gender"),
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
            if any(
                alias.asname and (base == "importlib" or alias.name in RENAMED)
                for alias in node.names
            ):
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
            and (GRID.search(node.value) or node.value in GRID_SOURCES)
        }
        for name, tree in modules(root).items()
    }
    return {name: words for name, words in found.items() if words}


def grid_use(tree: ast.Module) -> dict[str, Counter[str]]:
    """How often a file takes each part of a module of the grid package.

    The path of such a module may stand in two places: in the loader, and as the one
    argument of a call of that loader, whose answer is read at once or bound to one
    name of its own. Any other use of the path, of the answer or of the name counts
    as the word `whole`.
    """
    parents = {
        child: node for node in ast.walk(tree) for child in ast.iter_child_nodes(node)
    }
    loader = {
        inner
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "_dependency"
        for inner in ast.walk(node)
    }
    used: dict[str, Counter[str]] = {}
    bound: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            names = [getattr(node, "module", None) or "", *(a.name for a in node.names)]
            for name in names:
                if name.startswith(GRIDS):
                    used.setdefault(name, Counter())["whole"] += 1
        if not (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and node.value.startswith(GRIDS)
        ):
            continue
        call = parents[node]
        if node in loader and (
            isinstance(call, ast.Compare) or isinstance(parents[call], ast.Return)
        ):
            continue
        use = used.setdefault(node.value, Counter())
        asked = (
            isinstance(call, ast.Call)
            and isinstance(call.func, ast.Name)
            and call.func.id == "_dependency"
            and call.args == [node]
            and not call.keywords
        )
        above = parents[call] if asked else None
        name = above.targets[0] if isinstance(above, ast.Assign) else None
        if isinstance(above, ast.Attribute):
            use[above.attr] += 1
        elif (
            isinstance(above, ast.Assign)
            and len(above.targets) == 1
            and isinstance(name, ast.Name)
            and name.id not in bound
        ):
            bound[name.id] = node.value
        else:
            use["whole"] += 1
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Name)
            and isinstance(node.ctx, ast.Load)
            and node.id in bound
        ):
            above = parents[node]
            part = above.attr if isinstance(above, ast.Attribute) else "whole"
            used[bound[node.id]][part] += 1
    return used


def test_no_generator_loads_the_grid_package_but_for_the_weather() -> None:
    assert len(modules(SOURCE)) > 100
    assert grid_loads(SOURCE) == LOADED


@pytest.mark.parametrize(
    "line",
    [
        f"from {GRIDS}.build import cached_bytes",
        f"from {GRIDS}.weather import read_weather",
        f"from {GRIDS} import weather",
        f"import {GRIDS}.population",
    ],
)
def test_each_further_load_in_the_weather_entry_is_seen(line: str) -> None:
    """The planted line stands in the real file, beside the two names it may take."""
    text = (SOURCE / PROFILES).read_text("utf-8")
    found = loaded(PROFILES, ast.parse(f"{text}\n{line}\n"))
    assert {load for load in found if load.startswith(GRIDS)} > LOADED[PROFILES]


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
        ("_dependency(module={0!r}).build_grids(1)", "whole"),
        ("import_module({0!r}).build_grids(1)", "whole"),
        ("PLACE = {0!r}\n_dependency(PLACE).build_grids(1)", "whole"),
        ("grids = other = _dependency({0!r})\nother.build_grids(1)", "whole"),
        ("import {0} as other\nother.build_grids(1)", "whole"),
        ("from {0} import build_grids\nbuild_grids(1)", "whole"),
    ],
)
def test_each_other_use_of_the_package_is_seen(text: str, part: str) -> None:
    build = f"{GRIDS}.build"
    assert grid_use(ast.parse(text.format(build))) == {build: {part: 1}}


def test_each_further_use_in_the_weather_check_is_seen() -> None:
    """The planted line stands in the real file, beside the uses that are allowed."""
    text = (SOURCE / "mobility/cache_admission.py").read_text("utf-8")
    build = f"{GRIDS}.build"
    line = "        checked_body, checked_side = grids.cached_bytes(\n"
    assert text.count(line) == 1
    again = text.replace(line, f"        grids.cached_bytes(ROOT, OTHER)\n{line}")
    assert grid_use(ast.parse(again))[build] == {"cached_bytes": 2}
    for plant in (
        f"_dependency(module={build!r}).build_grids(1)",
        f"import_module({build!r}).build_grids(1)",
    ):
        found = grid_use(ast.parse(f"{text}\n\n{plant}\n"))
        assert found[build] == {"cached_bytes": 1, "whole": 1}
    found = grid_use(ast.parse(f"{text}\n\n_dependency({build!r}).build_grids(1)\n"))
    assert found[build] == {"cached_bytes": 1, "build_grids": 1}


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
        "from builtins import __import__ as load\nload('eii_custodian.mobility')",
        "from builtins import exec as run\nrun(TEXT)",
        "from runpy import run_path as run\nrun(PLACE)",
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
    text = (
        'TABLE = "pub_pop_agesex_grid"\nKEY = "worldpop_qat_agesex/2025/m/25"\n'
        'SOURCE = "S42"\nOTHER = "S421"\n'
    )
    (tmp_path / "worldgen/syn_new.py").write_text(text, encoding="utf-8")
    assert grid_names(tmp_path)["worldgen/syn_new.py"] == {
        "pub_pop_agesex_grid",
        "worldpop_qat_agesex/2025/m/25",
        "S42",
    }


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


def denied_columns(root: Path) -> set[tuple[str, str]]:
    """The columns of age or sex in each table below a folder, in both formats."""
    return {
        (str(path.relative_to(root)), column)
        for path in root.rglob("*")
        if path.suffix in {".csv", ".parquet"}
        for column in _header(path)
        if _denied_category(column) in {"age", "sex"}
    }


def test_no_generated_table_has_a_column_of_age_or_sex(tmp_path: Path) -> None:
    root = generate(tmp_path / "window", *invented_walk()).root
    folders = {path.relative_to(root).parts[0] for path in root.rglob("*.csv")}
    assert folders >= {"register", "feed", "homes", "pay"}
    assert denied_columns(root) == ADMITTED
    # The register step writes this table for its schema only: it holds no person.
    count = "SELECT count(*) FROM read_parquet(?)"
    with duckdb.connect() as store:
        assert store.execute(count, [str(root / EMPTY_TABLE)]).fetchone() == (0,)


@pytest.mark.parametrize("form", ["csv", "parquet"])
def test_a_table_with_a_column_of_age_is_seen(tmp_path: Path, form: str) -> None:
    (tmp_path / "homes").mkdir()
    path = tmp_path / "homes" / f"syn_new.{form}"
    if form == "csv":
        path.write_text("person_id,age_band\n", encoding="utf-8")
    else:
        rows = "SELECT 'SYN-1' AS person_id, 'SYN' AS age_band"
        with duckdb.connect() as store:
            store.execute(f"COPY ({rows}) TO '{path}' (FORMAT parquet)")
    assert denied_columns(tmp_path) == {(f"homes/syn_new.{form}", "age_band")}
