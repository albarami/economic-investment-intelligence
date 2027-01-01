"""Semantic checks for business_register.v1."""

import csv
import datetime as dt
from collections.abc import Mapping, Sequence
from pathlib import Path

from eii_custodian.conformance.constants import (
    ADDRESS_RESOLVED_MINIMUM,
    INTERNATIONAL_VISITORS,
    LEGACY_SPARE_PARTS_CODE,
    TABLE_ORDINALS,
    Step,
)
from eii_custodian.conformance.locate import repository_root
from eii_custodian.conformance.models import FeedDependencies, NationalityList
from eii_custodian.conformance.quality import activity_discrepancies, share_below
from eii_custodian.conformance.report import Report, scrub
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]
MapRows = tuple[tuple[str, str, str, str], ...]
MAP_HEADER = ("raw_normalised", "target_code", "status", "reviewed_on")


def load_map(path: Path | None, kind: str) -> MapRows:
    """Load a reviewed map. The repository file is the default and holds only its header."""
    chosen = path
    if chosen is None:
        chosen = repository_root() / "contracts" / "maps" / f"{kind}_map.csv"
    if not chosen.is_file():
        return ()
    with chosen.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        header = tuple(next(reader, ()))
        if header != MAP_HEADER:
            return (("__header__", "", "", ""),)
        parsed: list[tuple[str, str, str, str]] = []
        for row in reader:
            padded = [*row, "", "", "", ""][:4]
            parsed.append((padded[0], padded[1], padded[2], padded[3]))
        return tuple(parsed)


def _map_rows(
    path: Path | None, kind: str, tally: Tally, held: MapRows | None = None
) -> MapRows:
    """The rows of a map; a caller that read it already hands its one copy."""
    rows = load_map(path, kind) if held is None else held
    if rows and rows[0][0] == "__header__":
        tally.once("DAT-03", "MAP_HEADER")
        return ()
    return tuple((row[0], row[1], row[2], row[3]) for row in rows)


def _promotes(status: str, reviewed_on: str) -> bool:
    if status != "mapped":
        return False
    try:
        dt.date.fromisoformat(reviewed_on)
    except ValueError:
        return False
    return True


def check_register(
    tally: Tally,
    tables: dict[str, tuple[Row, ...]],
    dependencies: FeedDependencies,
    nationality: NationalityList,
    catalogue: dict[str, tuple[str, str]] | None,
) -> None:
    """Run the register predicates that a parsed bundle can answer."""
    entities = tables.get("legal_entity", ())
    establishments = tables.get("establishment", ())
    activities = tables.get("establishment_activity", ())
    tally.at(Step.REGISTER_REGISTRATION_ROWS, TABLE_ORDINALS["establishment"])
    registrations: dict[tuple[str, str], list[int]] = {}
    for index, row in enumerate(establishments):
        if row.get("registration_number", ""):
            key = (row.get("as_of_date", ""), row["registration_number"])
            registrations.setdefault(key, []).append(index)
    tally.at(Step.REGISTER_REGISTRATION_GROUPS, TABLE_ORDINALS["establishment"])
    for indices in registrations.values():
        if len({establishments[i].get("establishment_id", "") for i in indices}) > 1:
            for index in indices:
                tally.hit("DAT-12", "REGISTRATION_REPEATED", "establishment", index)
    _links(tally, entities, establishments, dependencies)
    _activities(tally, activities, establishments, dependencies)
    _cells(tally, establishments, catalogue)
    _quality(tally, establishments)
    _nationality(tally, establishments, nationality)


def check_activity_extract(
    activities: Sequence[Mapping[str, str]],
    *,
    isic_classes: frozenset[str] | None = None,
    misleading_legacy_codes: frozenset[str] | None = None,
) -> Report:
    """Compare the May 2025 activity extract with the published four-group distribution.

    The build that holds that extract calls this. The feed suite does not.
    """
    tally = Tally()
    if isic_classes is None:
        tally.once("DAT-24", "MISSING_ISIC_CLASSES")
    elif misleading_legacy_codes is None:
        tally.once("DAT-24", "MISSING_MISLEADING_CODES")
    else:
        codes = tuple(row.get("activity_code", "") for row in activities)
        if activity_discrepancies(codes, isic_classes, misleading_legacy_codes):
            tally.once("DAT-24", "QUALITY_SHARE_MISMATCH")
    return scrub(tally.entries(), "activity_extract", ())


def _links(
    tally: Tally,
    entities: tuple[Row, ...],
    establishments: tuple[Row, ...],
    dependencies: FeedDependencies,
) -> None:
    tally.at(Step.REGISTER_LINK_ENTITIES, TABLE_ORDINALS["legal_entity"])
    by_month: dict[str, set[str]] = {}
    for row in entities:
        by_month.setdefault(row.get("as_of_date", ""), set()).add(
            row.get("legal_entity_id", "")
        )
    tally.at(Step.REGISTER_LINK_ESTABLISHMENTS, TABLE_ORDINALS["establishment"])
    for index, row in enumerate(establishments):
        if row.get("legal_entity_id", "") not in by_month.get(
            row.get("as_of_date", ""), set()
        ):
            tally.hit("DAT-20", "LEGAL_ENTITY_ABSENT", "establishment", index)
    tally.at(Step.REGISTER_LINK_GROUP_ENTITIES, TABLE_ORDINALS["legal_entity"])
    entity_to_group = {
        row.get("legal_entity_id", ""): row.get("group_id", "")
        for row in entities
        if row.get("group_id", "")
    }
    tally.at(Step.REGISTER_LINK_GROUP_ESTABLISHMENTS, TABLE_ORDINALS["establishment"])
    grouped: dict[str, set[str]] = {}
    for row in establishments:
        group = entity_to_group.get(row.get("legal_entity_id", ""), "")
        if group:
            grouped.setdefault(group, set()).add(row.get("establishment_id", ""))
    tally.at(Step.REGISTER_LINK_GROUPS, TABLE_ORDINALS["establishment"])
    if not grouped:
        return
    known = {
        frozenset(group)
        for month in dependencies.register_months
        for group in month.linked_groups
    }
    if not known:
        tally.once("DAT-20", "MISSING_REGISTER_LINKS")
        return
    for members in grouped.values():
        if frozenset(members) not in known:
            tally.once("DAT-20", "UNLINKED_GROUP")


def _activities(
    tally: Tally,
    activities: tuple[Row, ...],
    establishments: tuple[Row, ...],
    dependencies: FeedDependencies,
) -> None:
    tally.at(Step.REGISTER_ACTIVITY_MAP, TABLE_ORDINALS["establishment_activity"])
    mapping = _map_rows(dependencies.activity_map, "activity", tally)
    tally.at(Step.REGISTER_ACTIVITY_ROWS, TABLE_ORDINALS["establishment_activity"])
    primary: dict[tuple[str, str], int] = {}
    groups: dict[tuple[str, str], tuple[int, bool]] = {}
    for index, row in enumerate(activities):
        reason = activity_row_reason(row)
        if reason:
            tally.hit("DAT-21", reason, "establishment_activity", index)
        key = (row.get("establishment_id", ""), row.get("as_of_date", ""))
        total, unpublished = groups.get(key, (0, False))
        groups[key] = (
            total + 1,
            unpublished or row.get("activity_basis") == "not_published",
        )
        if row.get("is_primary") == "true":
            primary[key] = primary.get(key, 0) + 1
        _activity_map(tally, row, mapping, dependencies, index)
    tally.at(Step.REGISTER_ACTIVITY_ESTABLISHMENTS, TABLE_ORDINALS["establishment"])
    expected = {
        (row.get("establishment_id", ""), row.get("as_of_date", ""))
        for row in establishments
    }
    tally.at(Step.REGISTER_ACTIVITY_SEEN, TABLE_ORDINALS["establishment_activity"])
    seen = {
        (row.get("establishment_id", ""), row.get("as_of_date", ""))
        for row in activities
    }
    tally.at(Step.REGISTER_ACTIVITY_PRIMARY, TABLE_ORDINALS["establishment"])
    for key in expected:
        if primary.get(key, 0) != 1:
            tally.once("DAT-23", "PRIMARY_ACTIVITY")
    tally.at(Step.REGISTER_ACTIVITY_ORPHANS, TABLE_ORDINALS["establishment_activity"])
    for key in seen:
        if key not in expected:
            tally.once("DAT-23", "ACTIVITY_WITHOUT_ESTABLISHMENT")
    tally.at(Step.REGISTER_ACTIVITY_ALONE, TABLE_ORDINALS["establishment_activity"])
    for total, unpublished in groups.values():
        if activity_not_alone(total, unpublished):
            tally.once("DAT-23", "NOT_PUBLISHED_NOT_ALONE")
    activity_marks(tally, {bool(row.get("activity_basis")) for row in activities})


def activity_row_reason(row: Mapping[str, str]) -> str | None:
    """Decision 0245's row rule, shared by both checks and the set-aside step."""
    basis = row.get("activity_basis", "")
    present = bool(row.get("activity_code", "") or row.get("activity_text", ""))
    if (not basis or basis == "register") and not present:
        return "ACTIVITY_BOTH_NULL"  # A row without the mark keeps the older rule.
    if basis == "not_published" and present:
        return "ACTIVITY_BASIS_CONFLICT"
    return None  # Foreign words belong to the schema's closed enum.


def activity_marks(tally: Tally, marked: set[bool]) -> None:
    """A feed marks all of its activity rows, or none as before the mark."""
    if len(marked) > 1:
        tally.at(
            Step.REGISTER_ACTIVITY_ALONE, TABLE_ORDINALS["establishment_activity"], 1
        )
        tally.once("DAT-21", "ACTIVITY_BASIS_MISSING")


def activity_not_alone(total: int, unpublished: bool) -> bool:
    """A not-published activity is the company's only row at that date."""
    return unpublished and total != 1


def _activity_map(
    tally: Tally,
    row: Row,
    mapping: tuple[tuple[str, str, str, str], ...],
    dependencies: FeedDependencies,
    index: int | None = None,
) -> None:
    code = row.get("activity_code", "")
    text = row.get("activity_text", "")
    raws = {value for value in (code, text) if value}
    claimed = {code[:4]} if code.isdigit() and len(code) == 7 else set()
    promoting: dict[str, set[str]] = {}
    for raw, target, status, reviewed_on in mapping:
        if raw in raws and _promotes(status, reviewed_on):
            promoting.setdefault(raw, set()).add(target)
    for targets in promoting.values():
        if len(targets) > 1:
            tally.once("DAT-03", "AMBIGUOUS_MAPPING", index)
        claimed.update(targets)
    for raw, target, status, reviewed_on in mapping:
        if raw not in raws:
            continue
        if (
            not _promotes(status, reviewed_on)
            and raw not in promoting
            and target in claimed
        ):
            tally.once("DAT-03", "UNREVIEWED_MAPPING", index)
        if code.isdigit() and len(code) == 6 and target == code[:4]:
            tally.once("DAT-22", "LEGACY_PREFIX_MAPPED", index)
        if (
            code == LEGACY_SPARE_PARTS_CODE
            and _promotes(status, reviewed_on)
            and target != "UNMAPPABLE"
        ):
            tally.once("DAT-22", "LEGACY_PREFIX_MAPPED", index)
        if (
            code.isdigit()
            and len(code) == 7
            and _promotes(status, reviewed_on)
            and (
                dependencies.isic_classes is None
                or target not in dependencies.isic_classes
            )
        ):
            if dependencies.isic_classes is None:
                tally.once("DAT-24", "MISSING_ISIC_CLASSES", index)
            else:
                tally.once("DAT-24", "UNAPPROVED_ACTIVITY_MAP", index)


def _cells(
    tally: Tally,
    establishments: tuple[Row, ...],
    catalogue: dict[str, tuple[str, str]] | None,
) -> None:
    """A registered cell sits only on a resolved address and joins the catalogue."""
    tally.at(Step.REGISTER_CELL_ROWS, TABLE_ORDINALS["establishment"])
    for index, row in enumerate(establishments):
        cell = row.get("registered_cell", "")
        status = row.get("address_status", "")
        if status == "unresolved" and cell != "":
            tally.hit("DAT-07", "REGISTER_UNRESOLVED_PLACED", "establishment", index)
            continue
        if status == "resolved" and cell == "":
            tally.hit("DAT-07", "REGISTER_RESOLVED_NO_CELL", "establishment", index)
            continue
        if cell == "":
            continue
        if catalogue is None:
            tally.once("DAT-51", "MISSING_CELL_CATALOGUE", index)
            continue
        if cell not in catalogue:
            tally.hit("DAT-51", "CELL_NOT_IN_CATALOGUE", "establishment", index)
            continue
        resolution, in_greater_doha = catalogue[cell]
        if resolution not in {"8", "9"} or in_greater_doha not in {"true", "false"}:
            tally.hit("DAT-51", "CATALOGUE_RESOLUTION_MISSING", "establishment", index)


def _quality(tally: Tally, establishments: tuple[Row, ...]) -> None:
    tally.at(Step.REGISTER_QUALITY_ACTIVE, TABLE_ORDINALS["establishment"])
    active = [row for row in establishments if _active(row)]
    tally.at(Step.REGISTER_QUALITY_RESOLVED, TABLE_ORDINALS["establishment"])
    resolved = sum(1 for row in active if row.get("address_status") == "resolved")
    tally.at(Step.REGISTER_QUALITY_END, TABLE_ORDINALS["establishment"])
    if active and share_below(resolved, len(active), ADDRESS_RESOLVED_MINIMUM):
        tally.once("DAT-24", "QUALITY_SHARE_MISMATCH")


def _active(row: Row) -> bool:
    return row.get("licence_status", "") in {"", "active"}


def _nationality(
    tally: Tally, establishments: tuple[Row, ...], nationality: NationalityList
) -> None:
    tally.at(Step.REGISTER_NATIONALITY_ROWS, TABLE_ORDINALS["establishment"])
    values = [row.get("establishment_nationality", "") for row in establishments]
    tally.at(Step.REGISTER_NATIONALITY_VISITORS, TABLE_ORDINALS["establishment"])
    if any(value == INTERNATIONAL_VISITORS for value in values):
        tally.once("DAT-141", "INTERNATIONAL_VISITORS_ON_COMPANY")
    tally.at(Step.REGISTER_NATIONALITY_PRESENT, TABLE_ORDINALS["establishment"])
    present = [value for value in values if value]
    if not present:
        return
    tally.at(Step.REGISTER_NATIONALITY_LIST, TABLE_ORDINALS["establishment"])
    if nationality.refusal is not None:
        tally.once("DAT-169", nationality.refusal)
        return
    tally.at(Step.REGISTER_NATIONALITY_ALLOWED, TABLE_ORDINALS["establishment"])
    allowed = set(nationality.values or ())
    if any(value not in allowed for value in present):
        tally.once("DAT-141", "NATIONALITY_NOT_IN_LIST")
