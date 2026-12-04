"""Refuse absolute imports of the scripts package from package tests.

Package tests are collected under ``python -P``, which does not put the
repository root on ``sys.path``. An absolute ``scripts`` import cannot resolve
there. The plain module name on the configured pytest ``pythonpath`` can.
"""

from __future__ import annotations

import ast
import errno
import os
import tempfile
import unittest
from pathlib import Path

PACKAGE_TEST_DIRS: tuple[str, ...] = (
    "core/tests",
    "custodian/tests",
    "product/tests",
    "gateway/tests",
)


def repository_root() -> Path:
    """Return the repository root that contains this test file."""
    return Path(__file__).resolve().parents[2]


def existing_package_test_dirs(root: Path) -> tuple[str, ...]:
    """Return the package test folders under ``root`` that exist."""
    return tuple(name for name in PACKAGE_TEST_DIRS if (root / name).is_dir())


def _is_scripts_package(module: str) -> bool:
    """Return whether ``module`` is ``scripts`` or a module inside it.

    The first dotted component must be the whole name ``scripts``. A name that
    only contains those letters, such as ``scripts_helper``, is not a match.
    """
    package, _separator, _rest = module.partition(".")
    return package == "scripts"


def _lines_for_import(node: ast.Import) -> list[int]:
    """Return lines of a plain import that names the scripts package."""
    return [node.lineno for alias in node.names if _is_scripts_package(alias.name)]


def _lines_for_from(node: ast.ImportFrom) -> list[int]:
    """Return the line of an absolute from-import of the scripts package."""
    if node.level != 0 or node.module is None:
        return []
    if _is_scripts_package(node.module):
        return [node.lineno]
    return []


def _import_lines(tree: ast.AST) -> list[int]:
    """Return source lines of absolute scripts imports in ``tree``."""
    lines: list[int] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            lines.extend(_lines_for_import(node))
        elif isinstance(node, ast.ImportFrom):
            lines.extend(_lines_for_from(node))
    return lines


def _errno_name(exc: OSError) -> str:
    """Return the errno constant name for ``exc``."""
    code = exc.errno
    if code is None:
        return "OSError"
    return errno.errorcode.get(code, "OSError")


def _unreadable(rel: str, exc: OSError) -> str:
    """Return the finding for a path that cannot be read."""
    return f"{rel}: unreadable ({_errno_name(exc)})"


def _unparsable(rel: str, exc: SyntaxError | ValueError) -> str:
    """Return the finding for a Python file that cannot be parsed."""
    line = 0
    if isinstance(exc, SyntaxError) and exc.lineno is not None:
        line = exc.lineno
    return f"{rel}:{line}: unparsable ({type(exc).__name__})"


def _relative(root: Path, path: Path) -> str:
    """Return ``path`` relative to ``root``, or its posix form if outside."""
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.as_posix()


def _scan_python_file(root: Path, path: Path, findings: list[str]) -> None:
    """Append import, read and parse findings for one Python file."""
    rel = _relative(root, path)
    try:
        data = path.read_bytes()
    except OSError as exc:
        findings.append(_unreadable(rel, exc))
        return
    try:
        parsed = ast.parse(data, filename=rel)
    except (SyntaxError, ValueError) as exc:
        findings.append(_unparsable(rel, exc))
        return
    seen: set[int] = set()
    for line in _import_lines(parsed):
        if line not in seen:
            seen.add(line)
            findings.append(f"{rel}:{line}")


def _scan_tree(root: Path, tree: Path, findings: list[str]) -> None:
    """Walk ``tree`` and append a finding for every unreadable directory."""

    def onerror(exc: OSError) -> None:
        filename = exc.filename
        if isinstance(filename, bytes):
            filename = os.fsdecode(filename)
        target = tree if not isinstance(filename, str) else Path(filename)
        findings.append(_unreadable(_relative(root, target), exc))

    for dirpath, dirnames, filenames in os.walk(
        tree, followlinks=False, onerror=onerror
    ):
        dirnames.sort()
        filenames.sort()
        current = Path(dirpath)
        for name in filenames:
            path = current / name
            if path.suffix == ".py":
                _scan_python_file(root, path, findings)


def _finding_key(finding: str) -> tuple[str, int, str]:
    """Sort key of path, then source line, then the full finding."""
    path, separator, rest = finding.partition(":")
    line_text, _separator, _tail = rest.partition(":")
    stripped = line_text.strip()
    if separator and stripped.isdigit():
        return (path, int(stripped), finding)
    return (path, 0, finding)


def package_scripts_imports(root: Path) -> list[str]:
    """Return findings for absolute scripts imports under package tests.

    Each import finding is ``path:line``. A file or directory that cannot be
    read, and a Python file that cannot be parsed, is its own finding and is
    never skipped. Package-test folders that are absent are omitted.

    Args:
        root: Directory whose ``core/tests``, ``custodian/tests``,
            ``product/tests`` and ``gateway/tests`` children are scanned.

    Returns:
        Findings ordered by path, then line.
    """
    findings: list[str] = []
    for relative in existing_package_test_dirs(root):
        _scan_tree(root, root / relative, findings)
    return sorted(findings, key=_finding_key)


def _write(root: Path, relative: str, text: str) -> None:
    """Write ``text`` to ``relative`` under ``root``, creating parents."""
    path = root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


_NEAR_MISS = """\
import scripts_helper
from scriptsx import y
from test_review_place_keys import World
import custodian_scripts
note = "scripts"
# scripts
text = "from scripts import x"
from .scripts import local
"""


class PackageScriptsImportGuardTest(unittest.TestCase):
    """Absolute scripts imports in package tests fail collection under -P."""

    def test_real_tree_has_no_absolute_scripts_import(self) -> None:
        """The repository package tests do not import the scripts package."""
        findings = package_scripts_imports(repository_root())
        self.assertEqual(findings, [])

    def test_four_forms_flagged_and_near_misses_not(self) -> None:
        """Each absolute scripts import form is named; containing words are not."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            _write(root, "custodian/tests/plain.py", "import scripts\n")
            _write(root, "custodian/tests/dotted.py", "x = 1\nimport scripts.x\n")
            _write(
                root,
                "core/tests/from_mod.py",
                "a = 1\nb = 2\nfrom scripts import x\n",
            )
            _write(
                root,
                "product/tests/from_dotted.py",
                "\n\n\nfrom scripts.x import y\n",
            )
            _write(root, "core/tests/near_miss.py", _NEAR_MISS)
            _write(root, "gateway/tests/near_miss.py", _NEAR_MISS)
            _write(root, "core/tests/empty.py", "")
            _write(root, "other/tests/outside.py", "import scripts\n")
            findings = package_scripts_imports(root)
        for hit in (
            "custodian/tests/plain.py:1",
            "custodian/tests/dotted.py:2",
        ):
            with self.subTest(form=hit):
                self.assertIn(hit, findings)
        for hit in (
            "core/tests/from_mod.py:3",
            "product/tests/from_dotted.py:4",
        ):
            with self.subTest(form=hit):
                self.assertIn(hit, findings)
        self.assertEqual(
            findings,
            [
                "core/tests/from_mod.py:3",
                "custodian/tests/dotted.py:2",
                "custodian/tests/plain.py:1",
                "product/tests/from_dotted.py:4",
            ],
        )

    def test_unparsable_file_is_reported(self) -> None:
        """A syntax error is a finding that names the file and line."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            _write(root, "custodian/tests/broken.py", "def (\n")
            findings = package_scripts_imports(root)
        self.assertEqual(
            findings,
            ["custodian/tests/broken.py:1: unparsable (SyntaxError)"],
        )

    def test_null_byte_file_is_reported(self) -> None:
        """A source containing a null byte is named and is not skipped."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "custodian" / "tests" / "nul.py"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"import scripts\n\x00")
            findings = package_scripts_imports(root)
        self.assertEqual(
            findings,
            ["custodian/tests/nul.py:0: unparsable (SyntaxError)"],
        )

    def test_unreadable_file_is_named(self) -> None:
        """A Python file that cannot be read is named and is not skipped."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "custodian" / "tests" / "locked.py"
            path.parent.mkdir(parents=True)
            path.write_text("import scripts\n", encoding="utf-8")
            path.chmod(0)
            try:
                findings = package_scripts_imports(root)
            finally:
                path.chmod(0o644)
        self.assertEqual(
            findings,
            ["custodian/tests/locked.py: unreadable (EACCES)"],
        )

    def test_unreadable_directory_is_named(self) -> None:
        """A package-test directory that cannot be listed is named."""
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            locked = root / "custodian" / "tests" / "locked"
            locked.mkdir(parents=True)
            (locked / "hidden.py").write_text("import scripts\n", encoding="utf-8")
            locked.chmod(0)
            try:
                findings = package_scripts_imports(root)
            finally:
                locked.chmod(0o755)
        self.assertEqual(
            findings,
            ["custodian/tests/locked: unreadable (EACCES)"],
        )
