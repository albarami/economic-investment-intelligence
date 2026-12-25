"""Locate contract files and refuse paths outside a bundle or inside the vault."""

from pathlib import Path


class PathRefusal(Exception):
    """A path the suite will not read."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def repository_root() -> Path:
    """Return the repository that holds the contract directory."""
    here = Path(__file__).resolve()
    for parent in here.parents:
        if (parent / "contracts" / "business_register.v1").is_dir():
            return parent
    raise FileNotFoundError("contract directory")


def under_vault(path: Path) -> bool:
    """True when a resolved path sits inside a data/vault directory."""
    parts = path.resolve().parts
    for index, part in enumerate(parts):
        if part == "vault" and index > 0 and parts[index - 1] == "data":
            return True
    return False


def resolve_inside(root: Path, relative: str) -> Path:
    """Resolve one manifest path and refuse escapes and the vault."""
    raw = Path(relative)
    if raw.is_absolute() or ".." in raw.parts:
        raise PathRefusal("PATH_OUTSIDE_BUNDLE")
    base = root.resolve()
    if under_vault(base):
        raise PathRefusal("VAULT_PATH")
    candidate = (base / raw).resolve()
    if not candidate.is_relative_to(base):
        raise PathRefusal("PATH_OUTSIDE_BUNDLE")
    if under_vault(candidate):
        raise PathRefusal("VAULT_PATH")
    return candidate
