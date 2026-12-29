"""Synthetic identifier and stand-in registration checks (DAT-02, DAT-12)."""

import re
from pathlib import Path

from eii_custodian.conformance.constants import (
    ADDRESS_TOKEN_PREFIXES,
    BODY_LENGTH,
    CROCKFORD,
    DIGIT_RUN_MAXIMUM,
    LETTER_MINIMUM,
    PLACEHOLDERS,
    ROW_KEY,
    SYNTHETIC_PREFIXES,
)


def _digit_run(start: int) -> str:
    return "".join(chr(start + offset) for offset in range(10))


ARABIC_INDIC = str.maketrans(
    _digit_run(0x0660) + _digit_run(0x06F0),
    _digit_run(0x0030) + _digit_run(0x0030),
)
LETTERS = "".join(character for character in CROCKFORD if character.isalpha())
LETTER_PATTERN = re.compile(f"[{LETTERS}]")
DIGIT_RUN = re.compile(rf"\d{{{DIGIT_RUN_MAXIMUM + 1},}}")


def _translate(value: str) -> str:
    """Trim, drop spaces and convert Arabic-Indic digits (DAT-02)."""
    stripped = value.replace("\u00a0", "").replace(" ", "").strip()
    return stripped.translate(ARABIC_INDIC)


def normalise(value: str) -> str:
    """Trim, drop spaces, fold case and convert Arabic-Indic digits (DAT-02)."""
    return _translate(value).upper()


def registration_key(value: str) -> str:
    """Preserve an exact card row identity; normalise every ordinary number."""
    return value if ROW_KEY.fullmatch(value) is not None else normalise(value)


def holds_identifier(text: str) -> bool:
    """Whether a text holds one of the five old prefixes or one of the three address prefixes."""
    folded = normalise(text)
    return any(
        prefix in folded for prefix in SYNTHETIC_PREFIXES + ADDRESS_TOKEN_PREFIXES
    )


def placeholder(value: str) -> bool:
    """Return whether a normalised token is a placeholder or a repeated body."""
    if value in PLACEHOLDERS:
        return True
    body = value.split("-")[-1] if value.startswith("SYN-") else value
    return len(body) > 1 and len(set(body)) == 1


def classify(kind: str, value: str) -> str | None:
    """Return the refusal reason for one synthetic identifier, or None when it fits."""
    translated = _translate(value)
    normalised = translated.upper()
    if placeholder(normalised):
        return "PLACEHOLDER"
    if not translated.isascii():
        return "IDENTIFIER_ALPHABET"
    parts = normalised.split("-")
    if len(parts) != 3 or parts[0] != "SYN" or parts[1] != kind:
        return "IDENTIFIER_KIND"
    body = parts[2]
    if len(body) != BODY_LENGTH[kind]:
        return "IDENTIFIER_LENGTH"
    if any(character not in CROCKFORD for character in body):
        return "IDENTIFIER_ALPHABET"
    if DIGIT_RUN.search(body):
        return "IDENTIFIER_DIGIT_RUN"
    if len(LETTER_PATTERN.findall(body)) < LETTER_MINIMUM:
        return "IDENTIFIER_LETTERS"
    return None


def read_registration_numbers(path: Path) -> frozenset[str] | None:
    """Read a stand-in register. A missing file is absence, not an empty register."""
    if not path.is_file():
        return None
    import csv

    numbers: set[str] = set()
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None or "registration_number" not in reader.fieldnames:
            return frozenset()
        for row in reader:
            numbers.add(registration_key(row.get("registration_number") or ""))
    return frozenset(numbers)
