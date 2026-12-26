"""Write the web catalogue from the closed assistant catalogues.

The command writes web/src/brief/catalogue.generated.json and
web/src/journeys/map-questions.generated.json. With --check it compares both
files to a fresh export and writes nothing. A refusal from either loader exits
non-zero and writes nothing.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, is_dataclass
from pathlib import Path

from eii_product.assistant.catalogue.load import catalogue_directory, load_catalogue
from eii_product.assistant.catalogue.map_questions import load_map_questions
from eii_product.assistant.catalogue.schema import Refusal


def repo_root() -> Path:
    """Return the repository root that holds the product package."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "product" / "assistant" / "catalogue" / "claims.yaml").is_file():
            return parent
    raise FileNotFoundError("repository root not found")


def _convert(value: object) -> object:
    if is_dataclass(value) and not isinstance(value, type):
        return {key: _convert(item) for key, item in asdict(value).items()}
    if isinstance(value, tuple):
        return [_convert(item) for item in value]
    if isinstance(value, list):
        return [_convert(item) for item in value]
    if isinstance(value, dict):
        return {str(key): _convert(item) for key, item in value.items()}
    return value


def _prettier(text: str, root: Path, filename: str) -> str:
    """Format JSON with the pinned Prettier so the file stays clean."""
    binary = root / "web" / "node_modules" / "prettier" / "bin" / "prettier.cjs"
    node = shutil.which("node")
    if node is None or not binary.is_file():
        raise FileNotFoundError("pinned prettier is not available")
    result = subprocess.run(
        [node, str(binary), "--stdin-filepath", filename],
        input=text,
        capture_output=True,
        text=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or "prettier failed")
    return result.stdout


def render_catalogue(folder: Path) -> str | None:
    """Return the canonical JSON, or None when the loader refuses."""
    loaded = load_catalogue(folder)
    if isinstance(loaded, Refusal):
        return None
    payload = _convert(loaded)
    raw = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    return _prettier(raw, repo_root(), "catalogue.generated.json")


def render_map_questions(folder: Path) -> str | None:
    """Return the map-question JSON, or None when the loader refuses."""
    loaded = load_map_questions(folder)
    if isinstance(loaded, Refusal):
        return None
    payload = _convert(loaded)
    digest = hashlib.sha256((folder / "map_questions.yaml").read_bytes()).hexdigest()
    if isinstance(payload, dict):
        payload = {**payload, "version": digest}
    raw = json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n"
    return _prettier(raw, repo_root(), "map-questions.generated.json")


def default_target(root: Path) -> Path:
    """Return the committed catalogue path."""
    return root / "web" / "src" / "brief" / "catalogue.generated.json"


def default_map_target(root: Path) -> Path:
    """Return the committed map-question path."""
    return root / "web" / "src" / "journeys" / "map-questions.generated.json"


def map_target_for(target: Path, root: Path) -> Path:
    """Place the second file beside an override, else at the committed path."""
    if target == default_target(root):
        return default_map_target(root)
    return target.with_name("map-questions.generated.json")


_TOP_KEYS = frozenset(
    {"claims", "components", "directives", "fragments", "questions", "version"}
)
_MAP_TOP_KEYS = frozenset({"openings", "questions", "sentences", "values", "version"})
_VERSION = re.compile(r"^[0-9a-f]{64}$")


def _malformed(current: str, keys: frozenset[str] = _TOP_KEYS) -> bool:
    """A file is malformed when it is not the export's closed JSON shape."""
    try:
        parsed = json.loads(current)
    except json.JSONDecodeError:
        return True
    if not isinstance(parsed, dict) or set(parsed) != keys:
        return True
    version = parsed.get("version")
    if keys == _MAP_TOP_KEYS:
        return not isinstance(version, str) or _VERSION.fullmatch(version) is None
    return not isinstance(version, str) or _VERSION.fullmatch(version) is None


def check_name(
    current: str, fresh: str, keys: frozenset[str] = _TOP_KEYS
) -> str | None:
    """Name why --check refuses a file, or None when the bytes match."""
    if current == fresh:
        return None
    if _malformed(current, keys):
        return "malformed"
    current_version = json.loads(current)["version"]
    fresh_version = json.loads(fresh)["version"]
    if current_version != fresh_version:
        return "changed-version"
    return "stale"


def _check_one(path: Path, fresh: str, keys: frozenset[str]) -> int:
    if not path.is_file():
        return 1
    current = path.read_text(encoding="utf-8")
    name = check_name(current, fresh, keys)
    if name is None:
        return 0
    print(name, file=sys.stderr)
    return 1


def run(folder: Path, target: Path, check: bool) -> int:
    """Export or compare. A refusal writes nothing."""
    text = render_catalogue(folder)
    mapped = render_map_questions(folder)
    if text is None or mapped is None:
        return 1
    second = map_target_for(target, repo_root())
    if check:
        first = _check_one(target, text, _TOP_KEYS)
        if first != 0:
            return first
        return _check_one(second, mapped, _MAP_TOP_KEYS)
    target.parent.mkdir(parents=True, exist_ok=True)
    second.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    second.write_text(mapped, encoding="utf-8")
    return 0


def main(argv: list[str] | None = None) -> int:
    """Export the closed catalogues and the map-question list, or compare them."""
    parser = argparse.ArgumentParser(description="Export the web catalogue.")
    parser.add_argument(
        "--check",
        action="store_true",
        help="Compare the committed file and write nothing.",
    )
    parser.add_argument(
        "--path",
        type=Path,
        default=None,
        help="Override the output path. Tests use this; the documented command does not.",
    )
    args = parser.parse_args(argv)
    root = repo_root()
    target = args.path if args.path is not None else default_target(root)
    return run(catalogue_directory(), target, args.check)


if __name__ == "__main__":
    sys.exit(main())
