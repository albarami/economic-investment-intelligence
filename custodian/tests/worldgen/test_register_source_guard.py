"""Worldgen modules open no raw register, hold no names package, and use main's check."""

from __future__ import annotations

import ast
from pathlib import Path

from custodian.tests.repository_root import repository_root

ROOT = repository_root(Path(__file__))
WORLDGEN = ROOT / "custodian/src/eii_custodian/worldgen"
FORBIDDEN_IMPORTS = (
    "eii_custodian.publicdata.registers.parse",
    "eii_custodian.publicdata.registers.build",
    "eii_custodian.publicdata.registers.__main__",
    "publicdata.registers.parse",
    "publicdata.registers.build",
    "publicdata.registers.__main__",
)
SETTING_NAMES = ("EII_REGISTER_FILE", "EII_FC_REGISTER_FILE")
NAME_CHECK_MODULES = ("eii_custodian.publicdata.name_inventory",)
OLD_NAME_MODULES = (
    "eii_custodian.worldgen.names",
    "worldgen.names",
)


def _modules() -> list[Path]:
    return sorted(path for path in WORLDGEN.rglob("*.py") if path.is_file())


def test_worldgen_source_guard() -> None:
    assert (WORLDGEN / "register" / "reader.py").is_file()
    names_hits = [
        path
        for path in WORLDGEN.rglob("*")
        if path.name == "names" or path.stem == "names"
    ]
    assert names_hits == []
    for path in _modules():
        text = path.read_text(encoding="utf-8")
        for setting in SETTING_NAMES:
            assert setting not in text, path
        tree = ast.parse(text)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                names = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                module = node.module or ""
                names = [module, *(f"{module}.{alias.name}" for alias in node.names)]
            else:
                continue
            for name in names:
                assert name not in FORBIDDEN_IMPORTS, (path, name)
                assert not any(
                    name == old or name.startswith(old + ".")
                    for old in OLD_NAME_MODULES
                ), (
                    path,
                    name,
                )
                if (
                    "name_inventory" in name
                    or name.endswith(".names")
                    or name.endswith("check_inventory")
                    or name.endswith("check_labels")
                ):
                    assert any(
                        name == allowed or name.startswith(allowed + ".")
                        for allowed in NAME_CHECK_MODULES
                    ), (path, name)
