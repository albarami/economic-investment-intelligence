"""Semantic checks for employment.v1."""

import calendar
import datetime as dt
import re
from collections import defaultdict
from decimal import Decimal

from eii_custodian.conformance.constants import (
    INTERNATIONAL_VISITORS,
    OCCUPATION_NULL_MAXIMUM,
    SYNTHETIC_ADAPTER,
    TABLE_ORDINALS,
    TITLE_NOT_LISTED,
    Step,
)
from eii_custodian.conformance.identifiers import normalise
from eii_custodian.conformance.models import (
    FeedDependencies,
    GenderDeclaration,
    NationalityList,
    WageMonth,
    validate_declaration,
)
from eii_custodian.conformance.quality import share_exceeds
from eii_custodian.conformance.rules_register import MapRows, _map_rows, _promotes
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]


def deduped_counts(
    spells: tuple[Row, ...],
    establishment_group: dict[tuple[str, str], str],
    wage_months: tuple[WageMonth, ...],
) -> tuple[int, int]:
    """Count jobs per person, group and month, and residents per person and month (DAT-04)."""
    jobs: set[tuple[str, str, str]] = set()
    for spell in spells:
        month = spell.get("reference_month", "")
        establishment = normalise(spell.get("establishment_id", ""))
        group = establishment_group.get((month, establishment), establishment)
        jobs.add((normalise(spell.get("person_id", "")), group, month))
    best: dict[tuple[str, str], Decimal] = {}
    for wage in wage_months:
        key = (wage.person_id, wage.month)
        amount = Decimal(wage.net)
        current = best.get(key)
        if current is None or amount > current:
            best[key] = amount
    return len(jobs), len(best)


def establishment_groups(
    dependencies: FeedDependencies,
) -> dict[tuple[str, str], str]:
    """Map a month and establishment to that month's group, or to itself."""
    groups: dict[tuple[str, str], str] = {}
    for snapshot in dependencies.register_months:
        for linked in snapshot.linked_groups:
            members = tuple(sorted(normalise(item) for item in linked))
            label = "linked:" + "|".join(members)
            for establishment_id in members:
                groups[(snapshot.month, establishment_id)] = label
        for establishment_id in snapshot.establishment_ids:
            key = (snapshot.month, normalise(establishment_id))
            groups.setdefault(key, "self:" + key[1])
    return groups


def check_employment(
    tally: Tally,
    rows: tuple[Row, ...],
    dependencies: FeedDependencies,
    nationality: NationalityList,
    adapter: str,
) -> None:
    """Run the employment predicates. The synthetic adapter selects the sector rule."""
    if adapter == SYNTHETIC_ADAPTER:
        _sector_and_attributes(tally, rows)
    _dates_and_duplicates(tally, rows, dependencies)
    _register_month(tally, rows, dependencies)
    listed = _occupation(tally, rows, dependencies)
    _nationality(tally, rows, nationality)
    _occupation_quality(tally, rows, listed)
    _gender(tally, rows, dependencies)


def _sector_and_attributes(tally: Tally, rows: tuple[Row, ...]) -> None:
    tally.at(Step.EMPLOYMENT_SECTOR, TABLE_ORDINALS["employment_spell"])
    for index, row in enumerate(rows):
        if _sector_refused(row):
            tally.hit("DAT-33", "EMPLOYER_SECTOR", "employment_spell", index)


def _sector_refused(row: Row) -> bool:
    return row.get("employer_sector", "") not in {"", "private"}


def _dates_and_duplicates(
    tally: Tally, rows: tuple[Row, ...], dependencies: FeedDependencies
) -> None:
    """DAT-04 deduplicates repeated records; DAT-32 merges overlapping spells."""
    groups = establishment_groups(dependencies)
    tally.at(Step.EMPLOYMENT_ESTABLISHMENTS, TABLE_ORDINALS["employment_spell"])
    several = _several_establishments(rows)
    tally.at(Step.EMPLOYMENT_DATES, TABLE_ORDINALS["employment_spell"])
    for index, row in enumerate(rows):
        if _spell_reversed(row):
            tally.hit("DAT-32", "SPELL_REVERSED", "employment_spell", index)
        month = row.get("reference_month", "")
        person = normalise(row.get("person_id", ""))
        establishment = normalise(row.get("establishment_id", ""))
        if (month, establishment) not in groups and (person, month) in several:
            tally.once("DAT-04", "MISSING_REGISTER_SNAPSHOT", index)
        _spell_window(tally, row, index)


def _several_establishments(rows: tuple[Row, ...]) -> set[tuple[str, str]]:
    """The persons and months with more than one establishment, in one walk."""
    first: dict[tuple[str, str], str] = {}
    several: set[tuple[str, str]] = set()
    for row in rows:
        key = (normalise(row.get("person_id", "")), row.get("reference_month", ""))
        establishment = normalise(row.get("establishment_id", ""))
        if first.setdefault(key, establishment) != establishment:
            several.add(key)
    return several


MONTH_SHAPE = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])$")


def _real_date(value: str) -> dt.date | None:
    try:
        return dt.date.fromisoformat(value)
    except ValueError:
        return None


def _spell_reversed(row: Row) -> bool:
    start = row.get("spell_start", "")
    end = row.get("spell_end", "")
    return bool(end and start and end < start)


def _spell_window(tally: Tally, row: Row, index: int) -> None:
    """A spell is valid in its month: it must reach into that month (section 6.2)."""
    month = row.get("reference_month", "")
    if MONTH_SHAPE.fullmatch(month) is None:
        return
    year, number = (int(part) for part in month.split("-"))
    first = f"{month}-01"
    last = f"{month}-{calendar.monthrange(year, number)[1]:02d}"
    start = row.get("spell_start", "")
    end = row.get("spell_end", "")
    if _real_date(start) is not None and start > last:
        tally.hit("DAT-32", "SPELL_OUTSIDE_MONTH", "employment_spell", index)
    if _real_date(end) is not None and end < first:
        tally.hit("DAT-32", "SPELL_OUTSIDE_MONTH", "employment_spell", index)


def _register_month(
    tally: Tally, rows: tuple[Row, ...], dependencies: FeedDependencies
) -> None:
    if not rows:
        return
    tally.at(Step.EMPLOYMENT_REGISTER_CHECK, TABLE_ORDINALS["employment_spell"])
    if not dependencies.register_months:
        tally.once("DAT-30", "MISSING_REGISTER_SNAPSHOT")
        return
    known, anywhere = _register_sets(dependencies)
    tally.at(Step.EMPLOYMENT_REGISTER_ROWS, TABLE_ORDINALS["employment_spell"])
    for index, row in enumerate(rows):
        month = row.get("reference_month", "")
        establishment = normalise(row.get("establishment_id", ""))
        reason = _register_reason(month, establishment, known, anywhere)
        if reason is not None:
            tally.hit("DAT-30", reason, "employment_spell", index)


def _register_sets(
    dependencies: FeedDependencies,
) -> tuple[dict[str, set[str]], set[str]]:
    """The establishments of each register month, and those of any month."""
    by_month = {
        month.month: month.establishment_ids for month in dependencies.register_months
    }
    known = {
        month: {normalise(item) for item in establishments}
        for month, establishments in by_month.items()
    }
    anywhere: set[str] = set().union(*known.values())
    return known, anywhere


def _register_reason(
    month: str, establishment: str, known: dict[str, set[str]], anywhere: set[str]
) -> str | None:
    """Why this employer is not in the register of its month; None when it is."""
    if establishment in known.get(month, ()):
        return None
    return "WRONG_MONTH" if establishment in anywhere else "ESTABLISHMENT_ABSENT"


_MAJOR_GROUPS = frozenset("0123456789")


def _major_group(target: str) -> str | None:
    """ISCO-08 major group: a one-digit target, or the first digit of a unit group."""
    if len(target) == 1 and target in _MAJOR_GROUPS:
        return target
    if len(target) == 4 and target.isdigit() and target != "0000":
        return target[0]
    return None


def _occupation(
    tally: Tally,
    rows: tuple[Row, ...],
    dependencies: FeedDependencies,
    held: MapRows | None = None,
) -> frozenset[str]:
    """Check the handed list of titles; return the titles that it lists.

    A title is listed when reviewed rows hold it with one target. A pending row
    does not list its title, and a title with two targets is not listed.
    """
    tally.at(Step.EMPLOYMENT_OCCUPATION_MAP, TABLE_ORDINALS["employment_spell"])
    mapping = _map_rows(dependencies.occupation_map, "occupation", tally, held)
    released = dict(dependencies.occupation_release)
    promoting: dict[str, set[str]] = defaultdict(set)
    pending: list[tuple[str, str]] = []
    tally.at(Step.EMPLOYMENT_OCCUPATION_ROWS, TABLE_ORDINALS["employment_spell"])
    for raw, target, status, reviewed_on in mapping:
        if not raw:
            continue
        if _promotes(status, reviewed_on):
            promoting[raw].add(target)
        elif target not in {"", "unmapped", "UNMAPPABLE"}:
            pending.append((raw, target))
    approved: dict[str, str] = {}
    tally.at(Step.EMPLOYMENT_OCCUPATION_TARGETS, TABLE_ORDINALS["employment_spell"])
    for raw, targets in promoting.items():
        if any(_major_group(target) is None for target in targets):
            tally.once("DAT-31", "INVALID_OCCUPATION_TARGET")
        if len(targets) > 1:
            tally.once("DAT-03", "AMBIGUOUS_MAPPING")
            continue
        major = _major_group(next(iter(targets)))
        if major is not None:
            approved[raw] = major
    tally.at(Step.EMPLOYMENT_OCCUPATION_PENDING, TABLE_ORDINALS["employment_spell"])
    for raw, target in pending:
        if raw in approved:
            continue
        major = _major_group(target)
        if major is not None and major == released.get(raw):
            tally.once("DAT-03", "UNREVIEWED_MAPPING")
    tally.at(Step.EMPLOYMENT_OCCUPATION_RELEASE, TABLE_ORDINALS["employment_spell"])
    for raw_text, group in dependencies.occupation_release:
        expected = approved.get(raw_text)
        if expected is None:
            if group != "unmapped":
                tally.once("DAT-31", "UNMAPPED_COUNTED")
            continue
        if group not in _MAJOR_GROUPS:
            tally.once("DAT-31", "INVALID_MAJOR_GROUP")
        elif group != expected:
            tally.once("DAT-31", "MAJOR_GROUP_MISMATCH")
    return frozenset(raw for raw, targets in promoting.items() if len(targets) == 1)


def _nationality(
    tally: Tally, rows: tuple[Row, ...], nationality: NationalityList
) -> None:
    tally.at(Step.EMPLOYMENT_NATIONALITY_VISITORS, TABLE_ORDINALS["employment_spell"])
    if any(row.get("nationality_group") == INTERNATIONAL_VISITORS for row in rows):
        tally.once("DAT-169", "INTERNATIONAL_VISITORS_ON_WORKER")
    tally.at(Step.EMPLOYMENT_NATIONALITY_LIST, TABLE_ORDINALS["employment_spell"])
    if nationality.refusal is not None:
        tally.once("DAT-169", nationality.refusal)
        return
    allowed = set(nationality.values or ())
    tally.at(Step.EMPLOYMENT_NATIONALITY_ROWS, TABLE_ORDINALS["employment_spell"])
    for index, row in enumerate(rows):
        if _nationality_refused(row, allowed):
            tally.hit("DAT-169", "NATIONALITY_NOT_IN_LIST", "employment_spell", index)


def _nationality_refused(row: Row, allowed: set[str]) -> bool:
    value = row.get("nationality_group", "")
    return bool(value) and value not in allowed


def _occupation_quality(
    tally: Tally, rows: tuple[Row, ...], listed: frozenset[str]
) -> None:
    """Count, in one walk, the rows without a code: no title, or a title not listed."""
    if not rows:
        return
    tally.at(Step.EMPLOYMENT_QUALITY_ROWS, TABLE_ORDINALS["employment_spell"])
    missing = unlisted = 0
    for row in rows:
        no_title, free_title = _occupation_gaps(row, listed)
        missing += no_title
        unlisted += free_title
    _occupation_end(tally, missing, unlisted, len(rows))


def _occupation_gaps(row: Row, listed: frozenset[str]) -> tuple[bool, bool]:
    """Whether a row without a code has no title, or a title that is not listed.

    A title of blanks alone is a title here.
    """
    if row.get("occupation_code", "") != "":
        return False, False
    title = row.get("occupation_text", "")
    return title == "", title != "" and title not in listed


def _occupation_end(tally: Tally, missing: int, unlisted: int, rows: int) -> None:
    """The missing titles are the share of DAT-34; the free ones a note, no refusal."""
    tally.at(Step.EMPLOYMENT_QUALITY_END, TABLE_ORDINALS["employment_spell"])
    if share_exceeds(missing, rows, OCCUPATION_NULL_MAXIMUM):
        tally.once("DAT-34", "QUALITY_SHARE_MISMATCH")
    if unlisted:
        tally.note("DAT-31", TITLE_NOT_LISTED, unlisted)


def _gender(
    tally: Tally, rows: tuple[Row, ...], dependencies: FeedDependencies
) -> None:
    tally.at(Step.EMPLOYMENT_GENDER_STATUS, TABLE_ORDINALS["employment_spell"])
    refusal, declaration = _gender_setup(dependencies)
    if refusal is not None:
        tally.once("DAT-170", refusal)
        return
    tally.at(Step.EMPLOYMENT_GENDER_ROWS, TABLE_ORDINALS["employment_spell"])
    for index, row in enumerate(rows):
        reason = _gender_reason(row, declaration)
        if reason is not None:
            tally.hit("DAT-170", reason, "employment_spell", index)


def _gender_setup(
    dependencies: FeedDependencies,
) -> tuple[str | None, GenderDeclaration | None]:
    """The refusal of the whole gender check, or the declaration of a drawn gender."""
    status = dependencies.gender_status
    if status not in ("drawn", "not_drawn"):
        return "GENDER_COVERAGE_MISMATCH", None
    if status == "not_drawn":
        return None, None
    try:
        return None, validate_declaration(dependencies.gender_declaration)
    except ValueError as exc:
        return str(exc), None


def _gender_reason(row: Row, declaration: GenderDeclaration | None) -> str | None:
    """A row without a gender when one is drawn, or the reverse; or an unknown code."""
    value = row.get("gender", "")
    if (value == "") != (declaration is None):
        return "GENDER_COVERAGE_MISMATCH"
    if declaration is not None and value not in declaration.codes:
        return "GENDER_CODE_UNCONFIRMED"
    return None
