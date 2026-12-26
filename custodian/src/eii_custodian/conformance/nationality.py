"""Production nationality groups. The suite reads them only from the environment."""

import csv
import os
from collections.abc import Sequence
from pathlib import Path

from eii_custodian.conformance.models import NationalityList

ENV_NAME = "EII_NATIONALITY_GROUPS_FILE"
HEADER = ("nationality_group", "label_ar", "label_en")
STAND_IN_PREFIX = "invented_"
RESERVED = frozenset({"international_visitors", "other"})


def resolve_nationality_groups(injected: Sequence[str] | None) -> NationalityList:
    """Use an injected stand-in, otherwise the file named by the environment.

    A stand-in reaches the suite only through the injected argument. The file
    is refused when any value begins with the stand-in marker, and no values
    are taken from a file the suite refuses.
    """
    if injected is not None:
        return NationalityList(values=tuple(injected))
    return _from_environment()


def _from_environment() -> NationalityList:
    raw = os.environ.get(ENV_NAME)
    if raw is None or raw == "":
        return _refuse("NATIONALITY_LIST_ABSENT")
    try:
        text = Path(raw).read_text(encoding="utf-8")
    except (OSError, UnicodeError):
        return _refuse("NATIONALITY_LIST_ABSENT")
    if text.strip() == "":
        return _refuse("NATIONALITY_LIST_ABSENT")
    return _parse(text)


def _refuse(reason: str) -> NationalityList:
    return NationalityList(refusal=reason)


def _parse(text: str) -> NationalityList:
    try:
        rows = list(csv.reader(text.splitlines()))
    except csv.Error:
        return _refuse("NATIONALITY_LIST_INVALID")
    if not rows or tuple(rows[0]) != HEADER:
        if not rows:
            return _refuse("NATIONALITY_LIST_ABSENT")
        return _refuse("NATIONALITY_LIST_INVALID")
    values: list[str] = []
    seen: set[str] = set()
    stand_in = False
    for row in rows[1:]:
        if not row:
            continue
        value = row[0]
        if len(row) != 3 or value == "" or value in RESERVED or value in seen:
            return _refuse("NATIONALITY_LIST_INVALID")
        if value.startswith(STAND_IN_PREFIX):
            stand_in = True
        seen.add(value)
        values.append(value)
    if not values:
        return _refuse("NATIONALITY_LIST_ABSENT")
    if stand_in:
        return _refuse("NATIONALITY_LIST_STAND_IN")
    return NationalityList(values=tuple(values))
