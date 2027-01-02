"""Write monthly employment as known at each month end, then check and seal."""

from __future__ import annotations

import calendar
import csv
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from eii_custodian.conformance.coverage_check import GENDER_GAP
from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.conformance.models import (
    FeedDependencies,
    GenderDeclaration,
    GenderStatus,
    RegisterMonth,
)
from eii_custodian.conformance.readers import sha256_file
from eii_custodian.conformance.report import Report
from eii_custodian.conformance.schema_check import load_schema
from eii_custodian.worldgen.employment.constants import (
    MONTHS_PER_YEAR,
    STOCK_DATE,
    STOCK_PERIOD,
    STOCK_YEAR,
    WINDOW_MONTHS,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.spells import Spell, SpellWalk
from eii_custodian.worldgen.register.snapshot import _seal

CONTRACT = "employment.v1"
TABLE = "employment_spell"


@dataclass(frozen=True, repr=False)
class EmploymentFeedResult:
    """Conformance and month row counts; text carries no input values."""

    report: Report
    counts: dict[str, int]

    def __repr__(self) -> str:
        return "EmploymentFeedResult()"


def write_employment_feed(
    walk: SpellWalk,
    titles: Mapping[str, str],
    register_months: Sequence[RegisterMonth],
    nationality_groups: Sequence[str],
    scratch: Path,
    destination: Path,
    *,
    work_parent: Path,
    seed: str,
    gender_status: GenderStatus = "not_drawn",
    gender_declaration: GenderDeclaration | None = None,
) -> EmploymentFeedResult:
    """Stage only caller-titled rows; publish only unchanged conformance's pass.

    ``work_parent`` is an empty folder of the caller, apart from ``scratch``, for the
    keys of the check.
    """
    if destination.exists() or scratch.exists():
        raise WorldRefusal("destination_exists")
    for spell in walk.spells:
        if not titles.get(spell.row["occupation_group"], "").strip():
            raise WorldRefusal("occupation_title_missing")
    schema = load_schema(CONTRACT, TABLE)
    scratch.mkdir(parents=True)
    counts = _write_rows(walk, titles, scratch, list(schema["properties"]))
    _write_documents(walk, scratch, counts, schema, seed, gender_status)
    unread = scratch / "no-number-file"
    report = check_feed(
        scratch,
        CONTRACT,
        unread,
        unread,
        None,
        FeedDependencies(
            register_months=tuple(register_months),
            gender_status=gender_status,
            gender_declaration=gender_declaration,
        ),
        nationality_groups,
        work_parent=work_parent,
    )
    if report.verdict == "pass":
        _seal(scratch, destination)
    return EmploymentFeedResult(report, counts)


def _month_start(month: int) -> date:
    year_offset, month_offset = divmod(month - 1, MONTHS_PER_YEAR)
    return date(STOCK_YEAR - 1 + year_offset, month_offset + 1, 1)


def spell_dates(spell: Spell) -> tuple[str, str]:
    """First and last day of a spell; the last day is empty while it is open."""
    if spell.last is None:
        return _month_start(spell.first).isoformat(), ""
    last = _month_start(spell.last)
    day = calendar.monthrange(last.year, last.month)[1]
    return _month_start(spell.first).isoformat(), last.replace(day=day).isoformat()


def _row(spell: Spell, titles: Mapping[str, str], month: int) -> dict[str, str]:
    current = _month_start(month)
    start, end = spell_dates(spell)
    return {
        "reference_month": current.strftime("%Y-%m"),
        "person_id": spell.row["person_id"],
        "establishment_id": spell.row["establishment_id"],
        "spell_start": start,
        "spell_end": end if spell.last == month else "",
        "occupation_text": titles[spell.row["occupation_group"]],
        "occupation_code": "",
        "employer_sector": spell.row["employer_sector"],
        "worksite_basis": spell.row["worksite_basis"],
        "gender": spell.row["gender"],
        "nationality_group": spell.row["nationality_group"],
        **CONTRACT_MARKERS[CONTRACT],
    }


def _write_rows(
    walk: SpellWalk, titles: Mapping[str, str], scratch: Path, columns: list[str]
) -> dict[str, int]:
    counts = {}
    with (scratch / f"{TABLE}.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, columns, lineterminator="\n")
        writer.writeheader()
        for month in range(1, WINDOW_MONTHS + 1):
            rows = [
                _row(spell, titles, month)
                for spell in walk.spells
                if spell.first <= month <= (spell.last or WINDOW_MONTHS)
            ]
            rows.sort(key=lambda row: tuple(row[column] for column in columns))
            writer.writerows(rows)
            counts[_month_start(month).strftime("%Y-%m")] = len(rows)
            del rows
    return counts


def _write_documents(
    walk: SpellWalk,
    scratch: Path,
    counts: dict[str, int],
    schema: dict[str, Any],
    seed: str,
    gender_status: GenderStatus,
) -> None:
    coverage = dict(
        in_scope="Synthetic private-sector employment spells, recorded month by month.",
        exclusions=[
            dict(
                code=sector,
                description=f"Employment in the {sector} sector is excluded.",
                estimated_share=None,
            )
            for sector in schema["properties"]["employer_sector"]["enum"]
            if sector != "private"
        ],
        exclusions_none_reason=None,
        known_gaps=[
            "Starts before January 2024 are not known; January starts mark the window boundary.",
            "Ends after December 2025 are not known.",
            "No occupation code is recorded.",
            *([GENDER_GAP] if gender_status == "not_drawn" else []),
            f"{walk.companies_without_date} companies have no registration date.",
        ],
    )
    _write_feed_documents(scratch, CONTRACT, TABLE, counts, seed, coverage)


def _write_feed_documents(
    scratch: Path,
    contract: str,
    name: str,
    counts: dict[str, int],
    seed: str,
    coverage: dict[str, Any],
) -> None:
    """The manifest and coverage of a feed of one table; the words come from the caller."""
    period = f"{_month_start(1):%Y-%m}/{STOCK_PERIOD}"
    markers = CONTRACT_MARKERS[contract]
    filename = f"{name}.csv"
    table = dict(
        name=name,
        file=filename,
        format="csv",
        row_count=sum(counts.values()),
        sha256=sha256_file(scratch / filename),
        **markers,
    )
    manifest = dict(
        contract=contract,
        contract_revision="1",
        reference_period=period,
        adapter="synthetic",
        produced_at=f"{STOCK_DATE}T00:00:00Z",
        seed=seed,
        tables=[table],
        **markers,
    )
    coverage = dict(
        contract=contract,
        reference_period=period,
        months=[dict(month=month, status="complete") for month in counts],
        **coverage,
        **markers,
    )
    for document, value in (
        ("feed_manifest.json", manifest),
        ("coverage.json", coverage),
    ):
        (scratch / document).write_text(
            json.dumps(value, sort_keys=True, separators=(",", ":")), encoding="utf-8"
        )
