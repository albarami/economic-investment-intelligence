"""The descriptor of a folder that a test hands to a row checker."""

import os
from pathlib import Path


class Held(int):
    """A descriptor that is closed when the last holder forgets it."""

    def __del__(self) -> None:
        os.close(self)


def held(folder: Path | None) -> int | None:
    """The folder held open for the life of the checker, or nothing for memory."""
    if folder is None:
        return None
    return Held(os.open(folder, os.O_RDONLY | os.O_DIRECTORY))
