"""Slow independent oracle for the invented monthly, single-pay-file worlds.

Only identifier normalisation and keyed_token are shared with production.
The supported fixture shape has one monthly payment per person and site and
one site per person and group. Assertions refuse a world outside that shape.
All amounts are Decimal QAR per month; basic is a rate, never a sum of rates.
"""

from dataclasses import dataclass
from decimal import Decimal

from eii_custodian.conformance.identifiers import normalise
from eii_custodian.linkage.tokens import keyed_token

Row = dict[str, str]
Tables = dict[str, list[Row]]
JobKey = tuple[str, str, str]  # person, month, canonical registration
Pay = tuple[Decimal | None, Decimal | None]  # net QAR, basic QAR/month


@dataclass(frozen=True)
class Witness:
    jobs: dict[JobKey, Pay]
    homes: dict[tuple[str, str], tuple[str, Decimal | None]]


def number_at(sites: list[Row], month: str, establishment: str) -> str:
    """Search the raw register for this establishment in this month only."""
    matches = [
        row
        for row in sites
        if row["as_of_date"][:7] == month
        and normalise(row["establishment_id"]) == normalise(establishment)
    ]
    assert len(matches) == 1
    return normalise(matches[0]["registration_number"])


def source_witness(tables: Tables) -> Witness:
    """Trace pay files and spells separately, then attach each raw home."""
    sites = tables["establishment"]
    payments: dict[tuple[str, str, str], Pay] = {}
    for record in tables["salary_record"]:
        files = [
            file
            for file in tables["salary_file"]
            if normalise(file["file_id"]) == normalise(record["file_id"])
        ]
        assert len(files) == 1
        file = files[0]
        month = file["salary_month"]
        employer = normalise(file["employer_establishment_id"])
        candidates = [
            site
            for site in sites
            if site["as_of_date"][:7] == month
            and normalise(site["establishment_id"]) == employer
        ]
        if not candidates:
            candidates = [
                site
                for site in sites
                if site["as_of_date"][:7] == month
                and normalise(site["legal_entity_id"]) == employer
            ]
        assert len(candidates) == 1
        site = normalise(candidates[0]["establishment_id"])
        number = number_at(sites, month, site)
        key = (normalise(record["person_id"]), month, number)
        assert key not in payments
        assert record["payment_frequency"] == "M"
        payments[key] = (Decimal(record["net_salary"]), Decimal(record["basic_salary"]))
    jobs: dict[JobKey, Pay] = {}
    choices: dict[tuple[str, str], list[tuple[Decimal, str, str, Pay]]] = {}
    for spell in tables["employment_spell"]:
        person = normalise(spell["person_id"])
        month = spell["reference_month"]
        site = normalise(spell["establishment_id"])
        number = number_at(sites, month, site)
        register_row = next(
            row
            for row in sites
            if row["as_of_date"][:7] == month
            and normalise(row["establishment_id"]) == site
        )
        entity = normalise(register_row["legal_entity_id"])
        legal = next(
            row
            for row in tables["legal_entity"]
            if row["as_of_date"][:7] == month
            and normalise(row["legal_entity_id"]) == entity
        )
        group = normalise(legal.get("group_id", "")) or entity
        pay = payments.get((person, month, number), (None, None))
        key = (person, month, number)
        assert key not in jobs
        jobs[key] = pay
        candidates = choices.setdefault((person, month), [])
        assert group not in {item[1] for item in candidates}
        candidates.append(
            (pay[0] if pay[0] is not None else Decimal(-1), group, number, pay)
        )
    homes: dict[tuple[str, str], tuple[str, Decimal | None]] = {}
    for home in tables["residence"]:
        key = (normalise(home["person_id"]), home["as_of_date"][:7])
        candidates = choices.get(key, [])
        if candidates:
            winner = sorted(candidates, key=lambda item: (-item[0], item[1]))[0]
            assert key not in homes
            homes[key] = (winner[2], winner[3][0])
    return Witness(jobs, homes)


def linked_witness(
    tables: Tables, jobs: list[Row], homes: list[Row], link_key: bytes
) -> Witness:
    """Reverse tokens using raw register rows and the invented test key."""
    numbers = {
        (
            row["as_of_date"][:7],
            keyed_token(link_key, "establishment", normalise(row["establishment_id"])),
        ): normalise(row["registration_number"])
        for row in tables["establishment"]
    }
    people = {
        keyed_token(link_key, "person", normalise(row["person_id"])): normalise(
            row["person_id"]
        )
        for name in ("employment_spell", "salary_record", "residence")
        for row in tables[name]
    }
    linked_jobs: dict[JobKey, Pay] = {}
    for job in jobs:
        key = (
            people[job["person_token"]],
            job["month"],
            numbers[(job["month"], job["establishment_token"])],
        )
        assert key not in linked_jobs
        linked_jobs[key] = (
            Decimal(job["net_salary"]) if job["net_salary"] else None,
            Decimal(job["basic_salary"]) if job["basic_salary"] else None,
        )
    linked_homes: dict[tuple[str, str], tuple[str, Decimal | None]] = {}
    for home in homes:
        key = (people[home["person_token"]], home["month"])
        assert key not in linked_homes
        linked_homes[key] = (
            numbers[(home["month"], home["establishment_token"])],
            Decimal(home["net_salary"]) if home["net_salary"] else None,
        )
    return Witness(linked_jobs, linked_homes)
