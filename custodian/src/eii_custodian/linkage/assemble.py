"""Join the four feeds on establishment, then deduplicate by employer group."""

import re
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from eii_custodian.linkage.bundles import Loaded, Row
from eii_custodian.linkage.counts import UNLINKED_REASONS, add_counts
from eii_custodian.linkage.dedup import Job, deduplicate, net_rank, prefer_row
from eii_custodian.linkage.domains import days_accepted, job_marks, resident_marks
from eii_custodian.linkage.refusals import LinkageRefusal
from eii_custodian.linkage.spells import TaggedSpell, month_spells
from eii_custodian.linkage.structure import entity_groups, month_of
from eii_custodian.linkage.wages import Money, money_text, select_month, sum_month

_PLAIN_MONEY = re.compile(r"^[0-9]+(\.[0-9]+)?$")

Sites = dict[tuple[str, str], Row]
Entities = dict[str, dict[str, set[str]]]


@dataclass(frozen=True)
class Resident:
    """One person-month attached to the job with the highest month net."""

    month: str
    person: str
    cell: str
    cell_status: str
    housing_class: str
    group_id: str
    establishment: str
    net_text: str


@dataclass(frozen=True)
class Built:
    """Rows and the counts the report will publish."""

    jobs: tuple[Job, ...]
    residents: tuple[Resident, ...]
    job_marks: tuple[frozenset[str], ...]
    resident_marks: tuple[frozenset[str], ...]
    unlinked: dict[str, int]
    merged_spells: int
    combined_biweekly: int
    deduplicated_rows: int


@dataclass(frozen=True)
class _Paid:
    net: Decimal
    basic: Decimal
    extra: Decimal
    deductions: Decimal
    days: int
    net_text: str
    basic_text: str
    extra_text: str
    deductions_text: str
    days_text: str
    sources: int
    days_exempt: bool
    basic_created_at: datetime


def _decimal(text: str) -> Decimal:
    if _PLAIN_MONEY.fullmatch(text) is None:
        raise LinkageRefusal("MONEY_TEXT")
    return Decimal(text)


def _days(text: str) -> int:
    if not text.isascii() or not text.isdigit():
        raise LinkageRefusal("WORKING_DAYS")
    return int(text)


def _maps(loaded: Loaded) -> tuple[Sites, Entities]:
    sites: Sites = {}
    entities: Entities = defaultdict(lambda: defaultdict(set))
    for row in loaded.establishment:
        month = month_of(row["as_of_date"])
        sites[(month, row["establishment_id"])] = row
        entities[month][row["legal_entity_id"]].add(row["establishment_id"])
    return sites, entities


def _resolve(
    employer: str,
    month: str,
    sites: Sites,
    entities: Entities,
    shared: frozenset[tuple[str, str]],
) -> str | None:
    if (month, employer) in sites:
        return employer
    if (month, employer) in shared:
        raise LinkageRefusal("AMBIGUOUS_REGISTRATION")
    members = entities.get(month, {}).get(employer, set())
    if not members:
        return None
    if len(members) != 1:
        raise LinkageRefusal("AMBIGUOUS_REGISTRATION")
    return next(iter(members))


def _spells(
    rows: tuple[Row, ...], sites: Sites
) -> tuple[dict[tuple[str, str, str], tuple[str, str]], int, int, int]:
    grouped: dict[tuple[str, str], list[TaggedSpell]] = defaultdict(list)
    for row in rows:
        grouped[(row["person_id"], row["establishment_id"])].append(
            TaggedSpell(
                row["spell_start"],
                row.get("spell_end") or None,
                row["reference_month"],
                row.get("occupation_code", ""),
                row.get("nationality_group", ""),
            )
        )
    index: dict[tuple[str, str, str], tuple[str, str]] = {}
    absorbed: list[int] = []
    absent = 0
    outside = 0
    for (person, establishment), spells in grouped.items():
        opened, overlaps, month_outside = month_spells(tuple(spells))
        absorbed.append(overlaps)
        outside += month_outside
        for month, item in opened.items():
            if (month, establishment) not in sites:
                absent += item.rows
                continue
            index[(person, establishment, month)] = (item.occupation, item.nationality)
    return index, add_counts(absorbed), absent, outside


def _pay(
    loaded: Loaded, sites: Sites, entities: Entities
) -> tuple[dict[tuple[str, str, str], _Paid], int, int, int, int]:
    files = {row["file_id"]: row for row in loaded.salary_file}
    resolved = {
        row["file_id"]: _resolve(
            row["employer_establishment_id"],
            row["salary_month"],
            sites,
            entities,
            loaded.shared_entities,
        )
        for row in loaded.salary_file
    }
    buckets: dict[tuple[str, str, str], list[tuple[str, Money, Row]]] = defaultdict(
        list
    )
    absent = 0
    file_absent = 0
    for record in loaded.salary_record:
        file = files.get(record["file_id"])
        if file is None:
            file_absent += 1
            continue
        establishment = resolved[file["file_id"]]
        if establishment is None:
            absent += 1
            continue
        money = Money(
            _decimal(record["net_salary"]),
            _decimal(record["basic_salary"]),
            _decimal(record["extra_income"]),
            _decimal(record["deductions"]),
            _days(record["working_days"]),
        )
        key = (record["person_id"], establishment, file["salary_month"])
        buckets[key].append((record["payment_frequency"], money, record))
    paid: dict[tuple[str, str, str], _Paid] = {}
    combined: list[int] = []
    duplicates = 0
    for key, items in buckets.items():
        choice = select_month(tuple(item[0] for item in items))
        duplicates += choice.duplicates
        if not choice.indexes:
            continue
        chosen = tuple(items[index] for index in choice.indexes)
        created_at = tuple(
            datetime.fromisoformat(files[item[2]["file_id"]]["file_created_at"])
            for item in chosen
        )
        total, _count = sum_month(
            tuple((item[0], item[1]) for item in chosen), created_at
        )
        combined.append(choice.combined)
        if len(chosen) == 1:
            source = chosen[0][2]
            texts = (
                source["net_salary"],
                source["basic_salary"],
                source["extra_income"],
                source["deductions"],
                source["working_days"],
            )
        else:
            texts = (
                money_text(total.net_salary),
                money_text(total.basic_salary),
                money_text(total.extra_income),
                money_text(total.deductions),
                str(total.working_days),
            )
        paid[key] = _Paid(
            total.net_salary,
            total.basic_salary,
            total.extra_income,
            total.deductions,
            total.working_days,
            texts[0],
            texts[1],
            texts[2],
            texts[3],
            texts[4],
            len(chosen),
            all(days_accepted(item[2]["working_days"]) for item in chosen),
            max(created_at),
        )
    return paid, absent, add_counts(combined), file_absent, duplicates


def _group_token(
    entity: str,
    group_field: str,
    tie: Mapping[str, tuple[int, str]],
    fallback: Mapping[str, str],
) -> tuple[str, int, str]:
    """The group token, and the ordinal of the identifier it stands for."""
    if group_field:
        token = group_field
    else:
        token = fallback[entity]
    ordinal, kind = tie[token]
    return token, ordinal, kind


def _jobs(
    spells: dict[tuple[str, str, str], tuple[str, str]],
    paid: dict[tuple[str, str, str], _Paid],
    sites: Sites,
    groups: dict[tuple[str, str], str],
    tie: Mapping[str, tuple[int, str]],
    fallback: Mapping[str, str],
) -> tuple[list[Job], int, int]:
    wage_without = 0
    for key, item in paid.items():
        if key not in spells:
            wage_without += item.sources
    spell_without = 0
    matched: list[Job] = []
    for key, (occupation, nationality) in spells.items():
        person, establishment, month = key
        site = sites[(month, establishment)]
        entity = site["legal_entity_id"]
        if (month, entity) not in groups:
            raise LinkageRefusal("LEGAL_ENTITY_ABSENT")
        group_token, group_ordinal, group_kind = _group_token(
            entity, groups[(month, entity)], tie, fallback
        )
        establishment_ordinal, establishment_kind = tie[establishment]
        cell = site.get("registered_cell", "")
        pay = paid.get(key)
        if pay is None:
            spell_without += 1
            matched.append(
                Job(
                    person=person,
                    month=month,
                    group_id=group_token,
                    legal_entity=entity,
                    establishment=establishment,
                    cell=cell,
                    occupation=occupation,
                    nationality=nationality,
                    net=Decimal(0),
                    basic=Decimal(0),
                    extra=Decimal(0),
                    deductions=Decimal(0),
                    days=0,
                    net_text="",
                    basic_text="",
                    extra_text="",
                    deductions_text="",
                    days_text="",
                    has_wage=False,
                    days_exempt=False,
                    establishment_ordinal=establishment_ordinal,
                    establishment_kind=establishment_kind,
                    group_ordinal=group_ordinal,
                    group_kind=group_kind,
                )
            )
            continue
        matched.append(
            Job(
                person=person,
                month=month,
                group_id=group_token,
                legal_entity=entity,
                establishment=establishment,
                cell=cell,
                occupation=occupation,
                nationality=nationality,
                net=pay.net,
                basic=pay.basic,
                extra=pay.extra,
                deductions=pay.deductions,
                days=pay.days,
                net_text=pay.net_text,
                basic_text=pay.basic_text,
                basic_created_at=pay.basic_created_at,
                extra_text=pay.extra_text,
                deductions_text=pay.deductions_text,
                days_text=pay.days_text,
                has_wage=True,
                days_exempt=pay.days_exempt,
                establishment_ordinal=establishment_ordinal,
                establishment_kind=establishment_kind,
                group_ordinal=group_ordinal,
                group_kind=group_kind,
            )
        )
    return matched, wage_without, spell_without


def _residents(
    rows: tuple[Row, ...], jobs: tuple[Job, ...]
) -> tuple[tuple[Resident, ...], int]:
    by_person: dict[tuple[str, str], list[Job]] = defaultdict(list)
    for job in jobs:
        by_person[(job.person, job.month)].append(job)
    kept: list[Resident] = []
    missing = 0
    for row in rows:
        month = month_of(row["as_of_date"])
        person = row["person_id"]
        choices = by_person.get((person, month), [])
        if not choices:
            missing += 1
            continue
        index = prefer_row(
            tuple(
                (net_rank(job), f"{job.group_kind}{job.group_ordinal:08d}")
                for job in choices
            )
        )
        winner = choices[index]
        kept.append(
            Resident(
                month=month,
                person=person,
                cell=row.get("residence_cell", ""),
                cell_status=row.get("cell_status", ""),
                housing_class=row.get("housing_class", ""),
                group_id=winner.group_id,
                establishment=winner.establishment,
                net_text=winner.net_text if winner.has_wage else "",
            )
        )
    return tuple(kept), missing


def assemble(loaded: Loaded) -> Built:
    """Merge, sum, join and deduplicate. An ambiguous registration raises."""
    sites, entities = _maps(loaded)
    spells, merged, spell_absent, outside = _spells(loaded.employment_spell, sites)
    paid, wage_absent, combined, file_absent, duplicates = _pay(loaded, sites, entities)
    matched, wage_without, spell_without = _jobs(
        spells,
        paid,
        sites,
        entity_groups(loaded),
        loaded.tie,
        loaded.fallback_group,
    )
    jobs, removed = deduplicate(matched)
    residents, home_without = _residents(loaded.residence, jobs)
    unlinked = dict.fromkeys(UNLINKED_REASONS, 0)
    unlinked["DUPLICATE_MONTH_WAGE"] = duplicates
    unlinked["EMPLOYER_ABSENT"] = add_counts((spell_absent, wage_absent))
    unlinked["MONTH_OUTSIDE_SPELL"] = outside
    unlinked["RESIDENCE_WITHOUT_JOB"] = home_without
    unlinked["SPELL_WITHOUT_WAGE"] = spell_without
    unlinked["WAGE_FILE_ABSENT"] = file_absent
    unlinked["WAGE_WITHOUT_SPELL"] = wage_without
    return Built(
        jobs=jobs,
        residents=residents,
        job_marks=tuple(
            job_marks(
                month=job.month,
                cell=job.cell,
                occupation=job.occupation,
                wage_status="linked" if job.has_wage else "no_wage",
                pay_from_money_rule=job.has_wage,
                days_from_contract=job.days_exempt,
            )
            for job in jobs
        ),
        resident_marks=tuple(
            resident_marks(
                month=row.month,
                cell=row.cell,
                cell_status=row.cell_status,
                housing_class=row.housing_class,
                pay_from_money_rule=row.net_text != "",
            )
            for row in residents
        ),
        unlinked=unlinked,
        merged_spells=merged,
        combined_biweekly=combined,
        deduplicated_rows=removed,
    )
