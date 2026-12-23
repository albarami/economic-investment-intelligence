"""The committed application sources must carry their own assistant data."""

import subprocess
import sys
import sysconfig
import unittest
import zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from s3_t28_support import COMMIT, ROOT

from operations import package

PROBE = """
import sys
from pathlib import Path

root = Path.cwd()
sys.path[:0] = [str(root / "core/src"), str(root / "product/src")]
sys.path.append(sys.argv[1])
from eii_product.assistant.catalogue import load

assert Path(load.__file__).resolve().is_relative_to(root)
try:
    folder = load.catalogue_directory()
except FileNotFoundError:
    print("missing catalogue")
else:
    assert folder.resolve() == root / "product/assistant/catalogue"
    print(type(load.load_catalogue(folder)).__name__)
"""


class ArchiveCatalogue(unittest.TestCase):
    def test_all_assistant_sources_and_no_custodian(self) -> None:
        with TemporaryDirectory() as directory:
            root = Path(directory)
            assistant = {
                "product/assistant/catalogue/claims.yaml",
                "product/assistant/lexicons/nested/words.yaml",
                "product/assistant/playbooks/site_check.yaml",
                "product/assistant/other.txt",
            }
            excluded = "custodian/src/example.py"
            names = assistant | {
                excluded,
                "scripts/operations/entry.py",
                "scripts/operations/serve.py",
            }
            for name in names:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(name.encode())

            def git(repo: Path, command: str, *args: str) -> bytes:
                if command == "rev-parse":
                    return COMMIT.encode()
                if command == "ls-tree":
                    return "\n".join(sorted(names)).encode()
                if command == "show":
                    return (repo / args[0].removeprefix(COMMIT + ":")).read_bytes()
                self.assertIn(command, {"diff", "ls-files"})
                return b""

            with patch.object(package, "_git", git):
                files = package.source_files(root, COMMIT)
            self.assertNotIn(excluded, files)
            self.assertEqual(files, {k: k.encode() for k in names - {excluded}})

    def test_unpacked_head_loads_its_own_catalogue(self) -> None:
        git = package._git
        head = git(ROOT, "rev-parse", "HEAD").decode().strip()

        def committed(repo: Path, command: str, *args: str) -> bytes:
            # Model a clean checkout. Names and contents come only from HEAD.
            if command in {"diff", "ls-files"}:
                return b""
            return git(repo, command, *args)

        with patch.object(package, "_git", committed):
            files = package.source_files(ROOT, head)
        files["runtime/dependencies.json"] = b"{}"
        files["web/dist/index.html"] = b"<title>Invented</title>"
        with TemporaryDirectory() as directory:
            target = Path(directory) / "installed"
            archive = package.write_archive(files, head, Path(directory) / "app.zip")
            with zipfile.ZipFile(archive) as source:
                source.extractall(target)
            result = subprocess.run(
                [
                    sys.executable,
                    "-I",
                    "-S",
                    "-c",
                    PROBE,
                    sysconfig.get_path("purelib"),
                ],
                cwd=target,
                env={},
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), "Catalogue")
