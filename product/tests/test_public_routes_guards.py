"""Structural guards for pass-1 API and exact-outline boundaries."""

import ast
import os
import re
from itertools import product
from pathlib import Path
from subprocess import CompletedProcess

import pytest
from scripts.check_tree import beyond_a_symbolic_link, git

API = Path(__file__).parents[1] / "src/eii_product/api"
OUTLINE = API.parent / "tools/area_outline.py"


def violations(text, name):
    tree = ast.parse(text)
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Import, ast.ImportFrom)):
            modules = (
                [alias.name for alias in node.names]
                if isinstance(node, ast.Import)
                else [node.module or ""]
            )
            if any(module.startswith("eii_custodian") for module in modules):
                found.add("custodian")
            if name == "area_context.py" and any(
                module.split(".")[0]
                in {"socket", "urllib", "httpx", "httpx2", "requests"}
                for module in modules
            ):
                found.add("routing_network")
            if name == "area_outline.py" and any(
                module.startswith("shapely") for module in modules
            ):
                found.add("approximate_outline")
        if isinstance(node, ast.Call):
            if (
                isinstance(node.func, ast.Name)
                and node.func.id == "MakeAreaContext"
                and name != "area_context.py"
            ):
                found.add("context_constructor")
            if isinstance(node.func, ast.Attribute):
                if (
                    isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "logging"
                    and node.func.attr == "exception"
                ):
                    found.add("exception_log")
                if name == "area_outline.py" and node.func.attr in {
                    "buffer",
                    "bounds",
                    "envelope",
                }:
                    found.add("approximate_outline")
        if (
            isinstance(node, ast.Attribute)
            and name == "area_context.py"
            and node.attr == "environ"
        ):
            found.add("routing_environment")
        if name == "public_layers.py":
            if isinstance(node, ast.Constant) and (
                node.value == 1_000_000 or node.value == "1000000"
            ):
                found.add("route_floor")
            if isinstance(node, ast.Compare) and any(
                isinstance(value, ast.Constant) and type(value.value) in (int, float)
                for value in (node.left, *node.comparators)
            ):
                found.add("route_floor")
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            if "data/vault" in node.value:
                found.add("vault")
            if (
                node.value.lstrip()
                .upper()
                .startswith(("SELECT ", "INSERT ", "UPDATE ", "DELETE "))
            ):
                found.add("inline_sql")
            if name in {"public_layers.py", "tools.py"} and node.value.startswith(
                "band_"
            ):
                found.add("route_class")
    return found


def test_api_and_outline_sources():
    for path in [*API.glob("*.py"), OUTLINE]:
        assert violations(path.read_text(), path.name) == set(), path.name


def check_product_sources_do_not_name_vault(root):
    located = git(root, "rev-parse", "--show-toplevel")
    assert located.returncode == 0, f"git rev-parse failed: exit {located.returncode}"
    repository = Path(os.fsdecode(located.stdout).rstrip("\n"))
    listed = git(repository, "ls-files", "-z", "--", str(root))
    assert listed.returncode == 0, f"git ls-files failed: exit {listed.returncode}"
    for name in sorted(filter(None, listed.stdout.split(b"\0"))):
        relative = os.fsdecode(name)
        path = repository / relative
        assert not beyond_a_symbolic_link(repository, relative), (
            f"{path}: symbolic-link ancestor"
        )
        link = path.is_symlink()
        if link:
            text = os.readlink(path)
        elif path.is_file():
            try:
                text = path.read_text(encoding="utf-8")
            except UnicodeDecodeError as error:
                raise AssertionError(f"{path}: undecodable UTF-8") from error
        else:
            continue
        assert "data/vault" not in text, str(path)
        if not link and path.suffix == ".py":
            assert "vault" not in violations(text, path.name), str(path)


def test_product_sources_do_not_name_vault():
    check_product_sources_do_not_name_vault(API.parent.parent)


@pytest.fixture
def tracked_source_tree(tmp_path):
    """Invented repository only; Git identity options never change clone config."""
    assert git(tmp_path, "init").returncode == 0
    assert (
        git(
            tmp_path,
            "-c",
            "user.name=Invented Test",
            "-c",
            "user.email=invented@invalid",
            "commit",
            "--allow-empty",
            "-m",
            "Invented fixture",
        ).returncode
        == 0
    )
    root = tmp_path / "product/src"
    root.mkdir(parents=True)
    return root


def track_source(root, path):
    assert git(root, "add", "--", str(path)).returncode == 0


@pytest.mark.parametrize("suffix", [".sql", ".toml", ".md"])
def test_vault_guard_discovers_non_python_sources(tracked_source_tree, suffix):
    """Coverage-only: tracked non-Python vault literals are refused."""
    root = tracked_source_tree
    path = root / "nested" / f"invented{suffix}"
    path.parent.mkdir()
    path.write_text("data/vault", encoding="utf-8")
    track_source(root, path)
    with pytest.raises(AssertionError, match=re.escape(str(path))):
        check_product_sources_do_not_name_vault(root)


def test_vault_guard_accepts_benign_tree(tracked_source_tree):
    """Coverage-only control: every previously planted benign kind stays valid."""
    root = tracked_source_tree
    for name, text in {
        "invented.sql": "SELECT invented FROM placeholder;",
        "invented.toml": 'name = "invented"',
        "invented.md": "# Invented source",
        "invented.py": 'name = "invented"',
        "invented\nname.md": "# Invented newline filename",
    }.items():
        path = root / name
        path.write_text(text, encoding="utf-8")
        track_source(root, path)
    (root / "empty_directory").mkdir()
    check_product_sources_do_not_name_vault(root)


def test_vault_guard_reports_undecodable_source(tracked_source_tree):
    """Coverage-only: undecodable tracked bytes name their source path."""
    root = tracked_source_tree
    path = root / "invented.md"
    path.write_bytes(b"\xff")
    track_source(root, path)
    with pytest.raises(
        AssertionError, match=rf"{re.escape(str(path))}: undecodable UTF-8"
    ):
        check_product_sources_do_not_name_vault(root)


def test_vault_guard_ignores_ignored_bytecode(tracked_source_tree):
    """Behaviour: importing a package must not add ignored bytes to the scan."""
    root = tracked_source_tree
    ignore = root / ".gitignore"
    ignore.write_text("__pycache__/\n", encoding="utf-8")
    track_source(root, ignore)
    bytecode = root / "__pycache__/x.cpython-314.pyc"
    bytecode.parent.mkdir()
    bytecode.write_bytes(b"\xff")
    assert git(root, "check-ignore", "--", str(bytecode)).returncode == 0
    check_product_sources_do_not_name_vault(root)


def test_vault_guard_ignores_untracked_source(tracked_source_tree):
    """Behaviour: untracked vault text is outside the source set."""
    root = tracked_source_tree
    control = root / "benign.md"
    control.write_text("# Invented tracked source", encoding="utf-8")
    track_source(root, control)
    check_product_sources_do_not_name_vault(root)
    (root / "untracked.md").write_text("data/vault", encoding="utf-8")
    for folder, suffix in product(
        ("", "nested/", "nested/with\nnewline/"), (".md", ".sql", ".toml", ".py")
    ):
        path = root / f"{folder}invented{suffix}"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("data/vault", encoding="utf-8")
        check_product_sources_do_not_name_vault(root)


def test_vault_guard_does_not_follow_tracked_link(tracked_source_tree):
    """Behaviour: a tracked link is read as link text, never as its target."""
    root = tracked_source_tree
    target = root.parent / "outside.md"
    target.write_text("data/vault", encoding="utf-8")
    link = root / "invented.md"
    link.symlink_to("../outside.md")
    track_source(root, link)
    check_product_sources_do_not_name_vault(root)


def test_vault_guard_refuses_vault_in_link_text(tracked_source_tree):
    """Behaviour: a dangling link's own vault literal is still refused."""
    root = tracked_source_tree
    link = root / "invented.md"
    link.symlink_to("../data/vault/invented")
    track_source(root, link)
    with pytest.raises(AssertionError, match=re.escape(str(link))):
        check_product_sources_do_not_name_vault(root)


@pytest.mark.parametrize("command", ["rev-parse", "ls-files"])
def test_vault_guard_reports_git_failure(tracked_source_tree, monkeypatch, command):
    """Behaviour: discovery failure cannot masquerade as an empty source set."""
    root = tracked_source_tree
    original = git

    def fail_selected(directory, *args):
        if args[0] == command:
            return CompletedProcess(args, 73, b"", b"invented failure")
        return original(directory, *args)

    monkeypatch.setattr(f"{__name__}.git", fail_selected)
    with pytest.raises(AssertionError, match=rf"git {command} failed: exit 73"):
        check_product_sources_do_not_name_vault(root)


def test_vault_guard_refuses_link_ancestor(tracked_source_tree):
    """Behaviour: tracked descendants cannot be read through a replaced folder."""
    root = tracked_source_tree
    folder = root / "nested"
    folder.mkdir()
    path = folder / "invented.md"
    path.write_text("# Invented source", encoding="utf-8")
    track_source(root, path)
    folder.rename(root.parent / "outside")
    folder.symlink_to("../outside", target_is_directory=True)
    with pytest.raises(
        AssertionError, match=rf"{re.escape(str(path))}: symbolic-link ancestor"
    ):
        check_product_sources_do_not_name_vault(root)


@pytest.mark.parametrize(
    "name,text,code",
    [
        ("tools.py", "import eii_custodian", "custodian"),
        ("tools.py", 'path = "data/vault"', "vault"),
        ("reader.py", 'path = "/INVENTED/data/vault/blocked"', "vault"),
        ("reader.py", 'path = "data/" "vault"', "vault"),
        ("public_layers.py", "floor = 1_000_000", "route_floor"),
        ("public_layers.py", "baseline > 500", "route_floor"),
        ("tools.py", 'sql = "SELECT secret FROM hidden"', "inline_sql"),
        ("tools.py", 'key = "band_low"', "route_class"),
        ("tools.py", 'logging.exception("hidden")', "exception_log"),
        ("tools.py", "MakeAreaContext()", "context_constructor"),
        ("area_context.py", "import socket", "routing_network"),
        ("area_context.py", "from urllib import request", "routing_network"),
        ("area_context.py", "import os\nx = os.environ", "routing_environment"),
        (
            "area_outline.py",
            "from shapely.geometry import Point",
            "approximate_outline",
        ),
        ("area_outline.py", "shape.buffer(500)", "approximate_outline"),
    ],
)
def test_source_guard_plants(name, text, code):
    assert code in violations(text, name)
