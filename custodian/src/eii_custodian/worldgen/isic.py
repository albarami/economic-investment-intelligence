"""ISIC Rev.4 reference of the synthetic world: sections, divisions and the lexicon's classes."""

from __future__ import annotations

import re
import tomllib
from dataclasses import dataclass
from pathlib import Path

from eii_custodian.worldgen.employment.constants import (
    ISIC_CLASS_LENGTH,
    ISIC_DIVISION_LENGTH,
)


@dataclass(frozen=True, slots=True)
class IsicReference:
    """Section letters with their divisions, and the classes the lexicon uses."""

    sections: tuple[str, ...]
    section_of_division: dict[str, str]
    classes: dict[str, str]

    def section(self, code: str) -> str | None:
        """The section letter of a section, division or class; None for no valid code."""
        if re.fullmatch(r"[A-Z]", code):
            return code if code in self.sections else None
        if re.fullmatch(r"[0-9]{2}", code):
            return self.section_of_division.get(code)
        if re.fullmatch(r"[0-9]{4}", code):
            return self.section_of_division.get(code[:ISIC_DIVISION_LENGTH])
        return None

    def is_code(self, code: str) -> bool:
        """A section letter, a two-digit division, or four digits of a division."""
        return self.section(code) is not None

    def contains(self, outer: str, inner: str) -> bool:
        """Whether activity `inner` lies in activity `outer` (or equals it)."""
        if outer == inner:
            return self.is_code(outer)
        if len(outer) == 1:
            return len(inner) > 1 and self.section(inner) == outer
        if len(outer) == ISIC_DIVISION_LENGTH:
            return (
                len(inner) == ISIC_CLASS_LENGTH
                and inner[:ISIC_DIVISION_LENGTH] == outer
                and self.is_code(inner)
            )
        return False


def load_isic(path: Path) -> IsicReference:
    """Load isic_rev4.toml from the custodian data tree."""
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    sections = tuple(str(letter) for letter in raw["sections"])
    section_of_division = {
        str(division): str(letter)
        for letter, divisions in raw["sections"].items()
        for division in divisions
    }
    classes: dict[str, str] = {}
    return IsicReference(
        sections=sections, section_of_division=section_of_division, classes=classes
    )
