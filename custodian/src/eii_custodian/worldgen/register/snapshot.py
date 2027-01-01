"""Stage a December register month, run unchanged conformance, then copy and seal."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import shutil
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.models import FeedDependencies
from eii_custodian.conformance.readers import sha256_file
from eii_custodian.conformance.report import Report
from eii_custodian.conformance.rules_register import activity_row_reason
from eii_custodian.conformance.schema_check import load_schema
from eii_custodian.worldgen.employment.constants import STOCK_DATE, STOCK_PERIOD
from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.register.reader import (
    RegisterCompany,
    RegisterInputs,
    card_numbers,
)
from eii_custodian.worldgen.register.words import RegisterWords

TABLES = ("legal_entity", "establishment", "establishment_activity")
CONTRACT = "business_register.v1"
SOURCES = ("biz_register", "fc_register")


@dataclass(frozen=True)
class MonthResult:
    """One December month. Its text form shows no count: those stay in the vault."""

    report: Report
    finished: bool
    counts: dict[str, int] = field(repr=False)

    def __str__(self) -> str:
        state = {"finished": self.finished, "verdict": self.report.verdict}
        return json.dumps(state, sort_keys=True, separators=(",", ":"))


def identifier_mapping(
    registers: RegisterInputs, seed: str
) -> dict[str, tuple[str, str]]:
    """Give every row an establishment id, in the stock order of source and key."""
    establishments, legal = IdentifierSequence(seed, "E"), IdentifierSequence(seed, "L")
    entities: dict[str, str] = {}
    result: dict[str, tuple[str, str]] = {}
    for row in sorted(registers.rows, key=lambda item: (item.source, item.key)):
        if row.legal_key not in entities:
            entities[row.legal_key] = legal.next()
        result[row.source + ":" + row.key] = (
            establishments.next(),
            entities[row.legal_key],
        )
    return result


def write_december_month(
    registers: RegisterInputs,
    identifiers: Mapping[str, tuple[str, str]],
    words: RegisterWords,
    nationality_groups: Sequence[str],
    scratch: Path,
    destination: Path,
    cell_catalogue: Path,
    work_parent: Path,
    *,
    seed: str,
    interim: bool,
) -> MonthResult:
    """Write the month after unchanged conformance; a refusal writes no month."""
    if destination.exists() or scratch.exists():
        raise WorldRefusal("destination_exists")
    assigned = _assign(registers, identifiers)
    month, counts = _month_rows(assigned, words, nationality_groups)
    counts["no_date"] = registers.counts.get("no_date", 0)
    finished = counts["nationality_unsettled"] == 0
    if not finished and not interim:
        raise WorldRefusal("register_month_unfinished")
    tables = _tables(month)
    _verify_month(assigned, tables, STOCK_DATE)
    _write_bundle(scratch, tables, counts, finished, seed)
    report = _checked(
        registers, scratch, cell_catalogue, nationality_groups, work_parent
    )
    result = MonthResult(report, finished, counts)
    if report.verdict != "pass":
        return result
    _seal(scratch, destination)
    return result


def _assign(
    registers: RegisterInputs, identifiers: Mapping[str, tuple[str, str]]
) -> list[tuple[RegisterCompany, str, str]]:
    assigned: list[tuple[RegisterCompany, str, str]] = []
    entities: dict[str, str] = {}
    reverse_entities: dict[str, str] = {}
    establishment_ids: set[str] = set()
    for row in registers.rows:
        key = row.source + ":" + row.key
        if key not in identifiers:
            raise WorldRefusal("missing_identifier")
        eid, lid = identifiers[key]
        if eid in establishment_ids:
            raise WorldRefusal("duplicate_identifier")
        establishment_ids.add(eid)
        if row.legal_key != row.key:
            raise WorldRefusal("invented_legal_link")
        if (row.legal_key in entities and entities[row.legal_key] != lid) or (
            lid in reverse_entities and reverse_entities[lid] != row.legal_key
        ):
            raise WorldRefusal("invented_legal_link")
        entities[row.legal_key] = lid
        reverse_entities[lid] = row.legal_key
        assigned.append((row, eid, lid))
    return assigned


def _month_rows(
    assigned: list[tuple[RegisterCompany, str, str]],
    words: RegisterWords,
    nationality_groups: Sequence[str],
) -> tuple[list[tuple[RegisterCompany, str, str, dict[str, str]]], dict[str, int]]:
    counts = _empty_counts()
    month: list[tuple[RegisterCompany, str, str, dict[str, str]]] = []
    allowed = set(nationality_groups)
    for row, eid, lid in assigned:
        if not row.eligible:
            counts["later_issue"] += 1
            continue
        basis = "register" if row.activity_text else "not_published"
        counts[basis + "_" + row.source] += 1
        mapped = _mapped_fields(row, words, allowed, counts)
        month.append((row, eid, lid, mapped))
        counts["in_month"] += 1
        _count_cell(row, mapped["licence_status"], counts)
    return month, counts


def _count_cell(
    row: RegisterCompany, licence_status: str, counts: dict[str, int]
) -> None:
    """Count companies of the month, with the same active base as DAT-24."""
    gap = row.cell_gap
    if (row.cell is None and gap not in ("no_point", "outside_frame")) or (
        row.cell is not None and gap is not None
    ):
        raise WorldRefusal("register_cell_unexplained")
    active = licence_status in {"", "active"}
    if active:
        counts["active"] += 1
    if row.cell is None:
        counts["no_cell"] += 1
    if gap is not None:
        counts[gap] += 1
        if active:
            counts[gap + "_active"] += 1


def _empty_counts() -> dict[str, int]:
    return {
        "in_month": 0,
        "later_issue": 0,
        "register_biz_register": 0,
        "register_fc_register": 0,
        "not_published_biz_register": 0,
        "not_published_fc_register": 0,
        "no_cell": 0,
        "no_point": 0,
        "outside_frame": 0,
        "active": 0,
        "no_point_active": 0,
        "outside_frame_active": 0,
        "no_date": 0,
        "no_value_registration_status_biz_register": 0,
        "no_value_registration_status_fc_register": 0,
        "no_value_licence_status_biz_register": 0,
        "no_value_licence_status_fc_register": 0,
        "not_shown_licence_status_biz_register": 0,
        "not_shown_licence_status_fc_register": 0,
        "missing_licence_from_biz_register": 0,
        "missing_licence_to_biz_register": 0,
        "missing_licence_from_fc_register": 0,
        "missing_licence_to_fc_register": 0,
        "nationality_mapped": 0,
        "nationality_unsettled": 0,
        "nationality_none": 0,
    }


def _mapped_fields(
    row: RegisterCompany,
    words: RegisterWords,
    allowed: set[str],
    counts: dict[str, int],
) -> dict[str, str]:
    registration = _status(row, words, "registration_status", counts)
    licence = _status(row, words, "licence_status", counts)
    nationality = _nationality(row, words, allowed, counts)
    if row.licence_issue_date is None:
        counts["missing_licence_from_" + row.source] += 1
    if row.licence_expiry_date is None:
        counts["missing_licence_to_" + row.source] += 1
    return {
        "registration_status": registration,
        "licence_status": licence,
        "licence_valid_from": row.licence_issue_date or "",
        "licence_valid_to": row.licence_expiry_date or "",
        "establishment_nationality": nationality,
    }


def _status(
    row: RegisterCompany,
    words: RegisterWords,
    field: str,
    counts: dict[str, int],
) -> str:
    published = getattr(row, field)
    if not published:
        if field == "licence_status":
            counts["not_shown_licence_status_" + row.source] += 1
        return ""
    found = words.lookup(field, row.source, published)
    if found is None:
        raise WorldRefusal("unknown_register_word:" + field)
    if found.status == "no_value":
        counts["no_value_" + field + "_" + row.source] += 1
        return ""
    return found.value or ""


def _nationality(
    row: RegisterCompany,
    words: RegisterWords,
    allowed: set[str],
    counts: dict[str, int],
) -> str:
    published = row.establishment_nationality
    if not published:
        counts["nationality_none"] += 1
        return ""
    found = words.lookup("establishment_nationality", row.source, published)
    if found is None:
        raise WorldRefusal("unknown_register_word:establishment_nationality")
    if found.status == "unsettled":
        counts["nationality_unsettled"] += 1
        return ""
    value = found.value or ""
    if value not in allowed:
        raise WorldRefusal("nationality_not_in_list")
    counts["nationality_mapped"] += 1
    return value


def _tables(
    month: list[tuple[RegisterCompany, str, str, dict[str, str]]],
    as_of_date: str = STOCK_DATE,
) -> dict[str, list[dict[str, str]]]:
    tables: dict[str, list[dict[str, str]]] = {name: [] for name in TABLES}
    emitted: set[str] = set()
    for row, eid, lid, mapped in month:
        if lid not in emitted:
            emitted.add(lid)
            tables["legal_entity"].append(
                dict(
                    as_of_date=as_of_date,
                    legal_entity_id=lid,
                    group_id="",
                    registration_status=mapped["registration_status"],
                )
            )
        tables["establishment"].append(
            dict(
                as_of_date=as_of_date,
                establishment_id=eid,
                legal_entity_id=lid,
                registration_number=row.key,
                trade_name=row.name,
                registered_cell=str(row.cell) if row.cell is not None else "",
                address_status="resolved" if row.cell is not None else "unresolved",
                address_type="",
                licence_status=mapped["licence_status"],
                licence_valid_from=mapped["licence_valid_from"],
                licence_valid_to=mapped["licence_valid_to"],
                establishment_nationality=mapped["establishment_nationality"],
            )
        )
        tables["establishment_activity"].append(
            dict(
                as_of_date=as_of_date,
                establishment_id=eid,
                activity_code="",
                activity_text=row.activity_text or "",
                is_primary="true",
                activity_basis="register" if row.activity_text else "not_published",
            )
        )
    return tables


def _verify_month(
    assigned: list[tuple[RegisterCompany, str, str]],
    tables: dict[str, list[dict[str, str]]],
    as_of_date: str,
) -> None:
    """Hold the output against the original registers, never its filtered rows."""
    expected = {
        eid: (company, lid)
        for company, eid, lid in assigned
        if company.eligible
        and (
            not company.registration_issue_date
            or company.registration_issue_date.rpartition("-")[0]
            <= as_of_date.rpartition("-")[0]
        )
    }
    establishments = tables["establishment"]
    activities = tables["establishment_activity"]
    for rows in (establishments, activities):
        ids = [row["establishment_id"] for row in rows]
        if len(ids) != len(expected) or set(ids) != expected.keys():
            raise WorldRefusal("register_month_incomplete")
        if any(row["as_of_date"] != as_of_date for row in rows):
            raise WorldRefusal("register_month_incomplete")
    if {row["legal_entity_id"] for row in tables["legal_entity"]} != {
        lid for _company, lid in expected.values()
    }:
        raise WorldRefusal("register_month_incomplete")
    for row in activities:
        company, _lid = expected[row["establishment_id"]]
        basis = "register" if company.activity_text else "not_published"
        if row.get("activity_basis") != basis or activity_row_reason(row):
            raise WorldRefusal("activity_basis_disagrees")
        if row.get("is_primary") != "true":
            raise WorldRefusal("register_month_incomplete")


def _write_bundle(
    scratch: Path,
    tables: dict[str, list[dict[str, str]]],
    counts: dict[str, int],
    finished: bool,
    seed: str,
) -> None:
    scratch.mkdir(parents=True)
    listed: list[dict[str, object]] = []
    for name, rows in tables.items():
        columns = list(load_schema(CONTRACT, name)["properties"])
        handle = io.StringIO(newline="")
        writer = csv.DictWriter(handle, columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(
            sorted(
                rows, key=lambda item: tuple(item.get(column, "") for column in columns)
            )
        )
        data = handle.getvalue().encode()
        filename = name + ".csv"
        (scratch / filename).write_bytes(data)
        listed.append(
            dict(
                name=name,
                file=filename,
                format="csv",
                row_count=len(rows),
                sha256=hashlib.sha256(data).hexdigest(),
            )
        )
    period = f"{STOCK_PERIOD}/{STOCK_PERIOD}"
    _write_documents(scratch, listed, _coverage(counts, finished, period), period, seed)


def _write_documents(
    scratch: Path,
    listed: list[dict[str, object]],
    coverage: dict[str, object],
    period: str,
    seed: str,
) -> None:
    manifest = dict(
        contract=CONTRACT,
        contract_revision="1",
        reference_period=period,
        adapter="synthetic",
        produced_at=f"{STOCK_DATE}T00:00:00Z",
        seed=seed,
        tables=listed,
    )
    for name, value in (("feed_manifest.json", manifest), ("coverage.json", coverage)):
        (scratch / name).write_text(
            json.dumps(value, sort_keys=True, separators=(",", ":"))
        )


def _coverage(counts: dict[str, int], finished: bool, period: str) -> dict[str, object]:
    gaps = _gaps(counts)
    exclusions = []
    if counts["later_issue"]:
        exclusions.append(
            dict(
                code="later_issue",
                description="Companies issued after the stock month are counted apart.",
                estimated_share=None,
            )
        )
    return dict(
        contract=CONTRACT,
        reference_period=period,
        in_scope=(
            "December-eligible companies of both registers, including those whose"
            " register publishes no activity."
        ),
        exclusions=exclusions,
        exclusions_none_reason=None if exclusions else "none",
        known_gaps=gaps,
        months=[
            dict(month=STOCK_PERIOD, status="complete" if finished else "incomplete")
        ],
    )


def _gaps(counts: dict[str, int]) -> list[str]:
    sentences: list[str] = []
    for source in SOURCES:
        _gap(
            sentences,
            counts["register_" + source],
            source + " companies with an activity published by their register",
        )
        _gap(
            sentences,
            counts["not_published_" + source],
            source + " companies whose register publishes no activity",
        )
    if counts["no_cell"]:
        for reason, meaning in (
            ("no_point", "no registered point"),
            ("outside_frame", "a registered point outside every base cell"),
        ):
            sentences.append(
                f"{counts[reason]} of {counts['in_month']} companies in {STOCK_PERIOD}"
                f" have {meaning}."
            )
            sentences.append(
                f"{counts[reason + '_active']} of {counts['active']} active companies"
                f" in {STOCK_PERIOD} have {meaning}."
            )
    _gap(sentences, counts["no_date"], "companies without a registration date")
    for source in SOURCES:
        _gap(
            sentences,
            counts["no_value_registration_status_" + source],
            source + " companies, registration status without a contract value",
        )
        _gap(
            sentences,
            counts["no_value_licence_status_" + source],
            source + " companies in the DAT-24 base, licence word without a value",
        )
        _gap(
            sentences,
            counts["not_shown_licence_status_" + source],
            source + " companies in the DAT-24 base, no licence status shown",
        )
    _gap(
        sentences,
        counts["missing_licence_from_biz_register"],
        "biz_register companies with no first licence date: not recorded",
    )
    _gap(
        sentences,
        counts["missing_licence_to_biz_register"],
        "biz_register companies with no second licence date: open-ended",
    )
    _gap(
        sentences,
        counts["missing_licence_from_fc_register"],
        "fc_register companies, first licence date: not published there",
    )
    _gap(
        sentences,
        counts["missing_licence_to_fc_register"],
        "fc_register companies, second licence date: not published there",
    )
    _gap(sentences, counts["nationality_unsettled"], "unsettled nationalities")
    return sentences


def _gap(sentences: list[str], count: int, meaning: str) -> None:
    if count:
        sentences.append(f"{count} {meaning}.")


def _checked(
    registers: RegisterInputs,
    scratch: Path,
    cell_catalogue: Path,
    nationality_groups: Sequence[str],
    work_parent: Path,
) -> Report:
    unread = scratch / "no-number-file"
    return check_feed(
        scratch,
        CONTRACT,
        unread,
        unread,
        cell_catalogue,
        FeedDependencies(card_numbers=card_numbers(registers)),
        nationality_groups,
        work_parent=work_parent,
    )


def _seal(scratch: Path, destination: Path) -> None:
    digests = {path.name: sha256_file(path) for path in scratch.iterdir()}
    try:
        shutil.copytree(scratch, destination)
        for name, digest in digests.items():
            if sha256_file(destination / name) != digest:
                raise WorldRefusal("seal_hash")
    except (OSError, WorldRefusal):
        if destination.exists():
            shutil.rmtree(destination)
        raise WorldRefusal("seal_hash") from None
