"""SYN-02: numeric literals only in the declared structural constants module."""

import ast
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root


def numeric_literals(folder: Path) -> list[str]:
    failures = []
    for path in sorted(folder.rglob("*.py")):
        if path.relative_to(folder).as_posix() == "employment/constants.py":
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and type(node.value) in (
                int,
                float,
                complex,
            ):
                if node.value not in (0, 1):
                    failures.append(f"{path.relative_to(folder)}:{node.lineno}")
    return failures


def test_worldgen_numeric_literals() -> None:
    root = repository_root(Path(__file__))
    assert numeric_literals(root / "custodian/src/eii_custodian/worldgen") == []


@pytest.mark.parametrize(
    "code,bad",
    [("x=-2", True), ("def f(x=3): pass", True), ("x=True", False), ("x=-1", False)],
)
def test_planted_numeric_literal(tmp_path: Path, code: str, bad: bool) -> None:
    (tmp_path / "plant.py").write_text(code)
    assert bool(numeric_literals(tmp_path)) is bad


def test_one_literal_in_copied_tree_fails(tmp_path):
    import shutil

    root = repository_root(Path(__file__))
    copied = tmp_path / "worldgen"
    shutil.copytree(
        root / "custodian/src/eii_custodian/worldgen",
        copied,
        ignore=shutil.ignore_patterns("__pycache__"),
    )
    assert numeric_literals(copied) == []
    (copied / "plant.py").write_text("value=17\n")
    assert numeric_literals(copied) == ["plant.py:1"]
