"""An empty folder of a test for the work of one writer, apart from every bundle."""

from pathlib import Path


def work_place(root: Path) -> Path:
    """The folder beside ``root``, made once, so that a look at ``root`` stays whole."""
    place = root.with_name(f"{root.name}-work")
    place.mkdir(mode=0o700, parents=True, exist_ok=True)
    return place
