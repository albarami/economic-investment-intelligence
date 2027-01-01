"""Invented December-month fixtures. No stand-in key, name or published word."""

from __future__ import annotations

import csv
from dataclasses import replace
from pathlib import Path

from custodian.tests.work_place import work_place
from custodian.tests.worldgen.invented_register import (
    FRAME_CELLS,
    stage_bundle,
    write_activity_map,
)

from eii_custodian.worldgen.register.reader import (
    RegisterCompany,
    RegisterInputs,
    read_registers,
)

SEED = "SYN-month-seed"
GROUPS = ("invented_group_alpha", "invented_group_beta")
ACTIVITY = "SYN Month Activity"
LICENCE_BIZ = "SYN Month Licence Open"
LICENCE_FC = "SYN Month Centre Open"
NATION_WORD = "SYN Month Nation"
STATUS_ACTIVE = "SYN Month Status Open"
WORDS_HEADER = "field,source,published,public_source,value,status,reviewed_on\n"
PUBLIC = "SYN public list"
REVIEWED = "2026-12-01"
COMMERCE_COUNT = 60
CENTRE_COUNT = 2


def fold_token(text: str) -> str:
    return " ".join(text.casefold().split())


def template_rows(folder: Path) -> tuple[RegisterCompany, RegisterCompany]:
    bundle, pin, cells = stage_bundle(folder)
    result = read_registers(bundle, pin, cells, write_activity_map(folder))
    commerce = next(
        row
        for row in result.rows
        if row.source == "biz_register"
        and row.eligible
        and row.activity_text
        and row.cell
    )
    centre = next(row for row in result.rows if row.source == "fc_register")
    return commerce, centre


def commerce_company(
    template: RegisterCompany,
    index: int,
    *,
    cell: int | None,
    activity: str | None = ACTIVITY,
    eligible: bool = True,
    **fields: object,
) -> RegisterCompany:
    key = f"SYN-C{index:02d}"
    values = dict(
        source="biz_register",
        key=key,
        name=f"SYN Month Commerce {index:02d}",
        activity_text=activity,
        section="A" if activity else None,
        cell=cell,
        cell_gap="no_point" if cell is None else None,
        eligible=eligible,
        legal_key=key,
        registration_status=STATUS_ACTIVE,
        licence_status=LICENCE_BIZ,
        licence_issue_date="2025-11-01",
        licence_expiry_date="2026-11-01",
        establishment_nationality=NATION_WORD,
    )
    values.update(fields)
    return replace(template, **values)


def centre_company(
    template: RegisterCompany,
    index: int,
    *,
    cell: int | None,
    activity: str | None = ACTIVITY,
    **fields: object,
) -> RegisterCompany:
    key = f"SYN-F{index:02d}"
    values = dict(
        source="fc_register",
        key=key,
        name=f"SYN Month Centre {index:02d}",
        activity_text=activity,
        section="A" if activity else None,
        cell=cell,
        cell_gap="no_point" if cell is None else None,
        eligible=True,
        legal_key=key,
        registration_status=None,
        licence_status=LICENCE_FC,
        licence_issue_date=None,
        licence_expiry_date=None,
        establishment_nationality=None,
    )
    values.update(fields)
    return replace(template, **values)


def month_rows(
    folder: Path,
    *,
    commerce: int = COMMERCE_COUNT,
    centre: int = CENTRE_COUNT,
    unresolved: int = 1,
    later: bool = True,
) -> tuple[RegisterCompany, ...]:
    biz, fc = template_rows(folder)
    cell = next(iter(FRAME_CELLS))
    rows: list[RegisterCompany] = []
    for index in range(1, commerce + 1):
        placed = None if unresolved and index == 2 else cell
        rows.append(commerce_company(biz, index, cell=placed))
    for index in range(1, centre + 1):
        rows.append(centre_company(fc, index, cell=cell))
    if later:
        rows.append(
            commerce_company(
                biz,
                commerce + 1,
                cell=cell,
                cell_gap="no_point" if cell is None else None,
                eligible=False,
                name="SYN Month Later Issue",
            )
        )
    return tuple(sorted(rows, key=lambda row: (row.source, row.key)))


def registers_of(rows: tuple[RegisterCompany, ...]) -> RegisterInputs:
    counts = {
        "biz_register": sum(1 for row in rows if row.source == "biz_register"),
        "fc_register": sum(1 for row in rows if row.source == "fc_register"),
        "without_usable_number": 0,
        "no_point": sum(1 for row in rows if row.cell is None),
        "outside_frame": 0,
        "missing_activity": sum(1 for row in rows if row.activity_text is None),
        "unmapped_activity": 0,
        "pending_activity": 0,
        "later_issue": sum(1 for row in rows if not row.eligible),
        "no_date": 0,
    }
    return RegisterInputs(rows, counts, {}, "SYN-frame", {})


def write_words(path: Path, rows: list[tuple[str, ...]] | None = None) -> Path:
    lines = [WORDS_HEADER]
    chosen = default_word_rows() if rows is None else rows
    for row in chosen:
        lines.append(",".join(row) + "\n")
    path.write_text("".join(lines), encoding="utf-8")
    return path


def default_word_rows() -> list[tuple[str, ...]]:
    return [
        (
            "registration_status",
            "biz_register",
            STATUS_ACTIVE,
            PUBLIC,
            "active",
            "mapped",
            REVIEWED,
        ),
        (
            "licence_status",
            "biz_register",
            LICENCE_BIZ,
            PUBLIC,
            "active",
            "mapped",
            REVIEWED,
        ),
        (
            "licence_status",
            "fc_register",
            LICENCE_FC,
            PUBLIC,
            "active",
            "mapped",
            REVIEWED,
        ),
        (
            "establishment_nationality",
            "biz_register",
            NATION_WORD,
            PUBLIC,
            GROUPS[0],
            "mapped",
            REVIEWED,
        ),
    ]


def write_catalogue(path: Path) -> Path:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["cell", "resolution", "in_greater_doha"])
        for cell in sorted(FRAME_CELLS):
            writer.writerow([str(cell), "8", "true"])
    return path


def month_args(folder: Path, rows: tuple[RegisterCompany, ...] | None = None):
    from eii_custodian.worldgen.register.snapshot import identifier_mapping
    from eii_custodian.worldgen.register.words import read_register_words

    chosen = month_rows(folder) if rows is None else rows
    registers = registers_of(chosen)
    words = read_register_words(write_words(folder / "register_words.csv"))
    catalogue = write_catalogue(folder / "cells.csv")
    identifiers = identifier_mapping(registers, SEED)
    return (
        registers,
        identifiers,
        words,
        GROUPS,
        folder / "scratch",
        folder / "month",
        catalogue,
        work_place(folder),
    )
