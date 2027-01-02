"""Build and check one sealed wage window from verified employment months."""

from __future__ import annotations

import csv
import json
import shutil
from collections import Counter, defaultdict
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import localcontext
from fractions import Fraction
from itertools import groupby
from pathlib import Path
from types import MappingProxyType

from eii_custodian.conformance.feed_hash import FeedHashRefusal, feed_sha256
from eii_custodian.conformance.locate import PathRefusal, resolve_inside
from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.linkage.refusals import LinkageRefusal
from eii_custodian.worldgen.employment import feed as employment
from eii_custodian.worldgen.employment import month_producer, spells
from eii_custodian.worldgen.employment.constants import STOCK_PERIOD
from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.month_producer import (
    ConformanceFailure,
    MonthInputs,
    MonthResult,
)
from eii_custodian.worldgen.register.snapshot import identifier_mapping
from eii_custodian.worldgen.reproduce import require_empty_destinations
from eii_custodian.worldgen.wages import feed, months, parts, reference, spell_levels
from eii_custodian.worldgen.wages.coverage import (
    CoveragePolicy,
    Employer,
    classify_coverage,
)
from eii_custodian.worldgen.wages.parts import WageRates
from eii_custodian.worldgen.wages.reference import PayResult
from eii_custodian.worldgen.wages.spell_levels import LevelRates, SpellLevel

type _Row = dict[str, str]
type _Key = tuple[str, str]
type _Levels = dict[tuple[str, str, str], SpellLevel]


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class WageMonthInputs:
    """Reuse the employment inputs and seal. Its destination is now read-only.

    The wage seed controls only pay and filing. The approved employer map must
    include earlier employers, and the policy must cover earlier people too.
    """

    employment: MonthInputs
    sealed: MonthResult
    reference: PayResult
    employers: tuple[Employer, ...]
    policy: CoveragePolicy
    housing: Mapping[str, str]
    rates: WageRates
    level_rates: LevelRates
    late_filing_rate: Fraction
    seed: str
    scratch: Path
    destination: Path
    work_parent: Path


@dataclass(frozen=True, slots=True, repr=False)
class WageMonthResult:
    """Files and records by month, job counts before filing, and omitted files."""

    files: Mapping[str, int]
    records: Mapping[str, int]
    standing_deductions: int
    donor_jobs: int
    late_employers: int
    feed_sha256: str

    def __repr__(self) -> str:
        return "WageMonthResult()"


def _registers(source: MonthInputs) -> tuple[RegisterMonth, ...]:
    registers = source.registers
    eligible = tuple(row for row in registers.rows if row.eligible)
    companies = spells.company_months(
        replace(registers, rows=eligible), identifier_mapping(registers, source.seed)
    )
    # Only employment validates the handed groups and declaration.
    month_producer._check_inputs(source, companies)
    return month_producer._register_months(companies)


def _key(row: Mapping[str, str]) -> _Key:
    return row["person_id"], row["establishment_id"]


def _check_reference(inputs: WageMonthInputs) -> None:
    stock, pay = inputs.employment.december, inputs.reference
    hashes = pay.metadata["input_hashes"]
    tables = stock.sidecar["tables"]
    if (
        hashes["stock"] != tables["december_stock.csv"]
        or hashes["targets"] != tables["december_salary_targets.csv"]
        or hashes["stock_metadata"] != reference._digest(stock.sidecar)
        or hashes["employers"]
        != reference._digest(sorted(inputs.employers, key=lambda e: e.establishment_id))
    ):
        raise WorldRefusal("PAY_INPUT_HASH")
    coverage = classify_coverage(stock.stock, inputs.employers, inputs.policy)
    if sorted(pay.coverage, key=_key) != list(coverage):
        raise WorldRefusal("PAY_COVERAGE")
    expected = [
        _key(row) for row in coverage if row["coverage_class"] == months.COVERED
    ]
    if (
        pay.metadata["reference_month"] != STOCK_PERIOD
        or any(row["reference_month"] != STOCK_PERIOD for row in pay.reference)
        or sorted(map(_key, pay.reference)) != expected
    ):
        raise WorldRefusal(spell_levels.REFERENCE_KEYS)


def _table(root: Path, name: str) -> Path:
    # feed_sha256 verifies content, not a fixed spelling of the CSV's name.
    manifest = json.loads(resolve_inside(root, "feed_manifest.json").read_bytes())
    item = next(t for t in manifest["tables"] if t["name"] == name)
    return resolve_inside(root, item["file"])


def _employment_table(inputs: WageMonthInputs) -> Path:
    folder = inputs.employment.destination
    if feed_sha256(folder, employment.CONTRACT) != inputs.sealed.feed_sha256:
        raise WorldRefusal("WAGE_EMPLOYMENT_DIGEST")
    return _table(folder, employment.TABLE)


def _employment_months(path: Path) -> Iterator[tuple[str, Iterator[_Row]]]:
    with path.open(encoding="utf-8", newline="") as handle:
        yield from groupby(
            csv.DictReader(handle, strict=True), lambda r: r["reference_month"]
        )


def _jobs(
    inputs: WageMonthInputs, path: Path
) -> tuple[list[_Row], dict[str, list[_Row]]]:
    """An end date first appears on the last row. Require every intervening month."""
    source = inputs.employment
    stock = {_key(r): r["occupation_group"] for r in source.december.stock}
    staffed = {company for _, company in stock}
    frequency = Counter(source.titles.values())
    groups = {
        title: group for group, title in source.titles.items() if frequency[title] == 1
    }
    jobs: list[_Row] = []
    last_staffed: dict[str, list[_Row]] = {}
    pending: dict[_Key, _Row] = {}
    counts = {}
    for month, rows in _employment_months(path):
        current: dict[_Key, _Row] = {}
        earlier: dict[str, list[_Row]] = defaultdict(list)
        for row in rows:
            key = _key(row)
            person, company = key
            if key in current:
                raise WorldRefusal(months.MONTH_REPEATED)
            group = groups.get(row["occupation_text"])
            if not group:
                raise WorldRefusal(months.OCCUPATION_MISSING)
            start, end = row["spell_start"], row["spell_end"]
            prior = pending.pop(key, None)
            sector = row["employer_sector"]
            if (
                (prior is None and start[: len(STOCK_PERIOD)] != month)
                or (end and (end[: len(STOCK_PERIOD)] != month or end < start))
                or (
                    prior is not None
                    and (
                        prior["start"],
                        prior["occupation_group"],
                        prior["employer_sector"],
                    )
                    != (start, group, sector)
                )
            ):
                raise WorldRefusal("WAGE_EMPLOYMENT_SPELL")
            if prior is None:
                prior = dict(
                    person_id=person,
                    establishment_id=company,
                    start=start,
                    occupation_group=group,
                    employer_sector=sector,
                )
                jobs.append(prior)
            prior["end"] = end
            current[key] = prior
            if company not in staffed:
                earlier[company].append(prior)
        if pending:
            raise WorldRefusal("WAGE_EMPLOYMENT_SPELL")
        last_staffed.update(earlier)
        pending = {key: job for key, job in current.items() if not job["end"]}
        counts[month] = len(current)
        # The stock holds open jobs: each December job stands in it and has no end.
        if month == STOCK_PERIOD and (
            any(job["end"] for job in current.values())
            or {key: job["occupation_group"] for key, job in current.items()} != stock
        ):
            raise WorldRefusal("WAGE_DECEMBER_STOCK")
    if tuple(counts) != feed.WINDOW or counts != inputs.sealed.counts:
        raise WorldRefusal("WAGE_EMPLOYMENT_MONTHS")
    return jobs, last_staffed


def _levels(inputs: WageMonthInputs, path: Path) -> tuple[list[_Row], _Levels, int]:
    jobs, last_staffed = _jobs(inputs, path)
    people = {job["person_id"] for job in jobs}
    if people - inputs.housing.keys():
        raise WorldRefusal(months.HOUSING_MISSING)
    if inputs.housing.keys() - people:
        raise WorldRefusal("WAGE_HOUSING_FOREIGN")
    if any(value not in months.HOUSING_CLASSES for value in inputs.housing.values()):
        raise WorldRefusal("WAGE_HOUSING_CLASS")
    paid, levels = _paid_levels(inputs, jobs, last_staffed)
    donors = sum(
        1
        for job in paid
        if job["end"] and job["end"][: len(STOCK_PERIOD)] < STOCK_PERIOD
    )
    return (
        jobs,
        {(r.person_id, r.establishment_id, r.spell_start): r for r in levels},
        donors,
    )


def _paid_levels(
    inputs: WageMonthInputs, jobs: list[_Row], last_staffed: dict[str, list[_Row]]
) -> tuple[list[_Row], tuple[SpellLevel, ...]]:
    """The covered jobs and the level of each; no housing class is read here."""
    covered = months._covered_keys(jobs, inputs.employers, inputs.policy)
    paid = [job for job in jobs if _key(job) in covered]
    levels = spell_levels.spell_levels(
        inputs.seed,
        paid,
        inputs.reference.reference,
        inputs.employers,
        inputs.employment.december.stock,
        last_staffed,
        inputs.rates,
        inputs.level_rates,
    )
    return paid, levels


def _records(
    inputs: WageMonthInputs,
    registers: Sequence[RegisterMonth],
    jobs: list[_Row],
    levels: _Levels,
) -> Iterator[tuple[months.MonthRecord, ...]]:
    for register in registers:
        yield months.month_records(
            inputs.seed,
            register.month,
            jobs,
            levels,
            inputs.housing,
            inputs.employers,
            inputs.policy,
            register,
            inputs.rates,
            inputs.level_rates,
        )


def _drawn(inputs: WageMonthInputs, company: str, person: str) -> bool:
    """Decide the December comparison from the draw streams, never the filed amount."""
    rates = inputs.rates
    return any(
        parts._drawn(inputs.seed, name, company, person, STOCK_PERIOD, rate)
        for name, rate in (
            (parts.STREAM_ZERO, rates.zero_pay_rate),
            (parts.STREAM_OVERTIME, rates.overtime_incidence),
            (parts.STREAM_DEDUCTION, rates.deduction_incidence),
        )
    )


def _compare(
    inputs: WageMonthInputs,
    files: Iterator[_Row],
    records: Iterator[_Row],
    written: feed.WageFeedResult,
) -> None:
    """Read both streams in writer order. No generated job, level or pay row enters."""
    net = {_key(row): row["reference_net_qar"] for row in inputs.reference.reference}
    # Check unique parentage in bounded space against the writer's F stream.
    identifiers = IdentifierSequence(inputs.seed, "F")
    late = 0
    file_counts = dict.fromkeys(feed.WINDOW, 0)
    record_counts = dict.fromkeys(feed.WINDOW, 0)
    for month, rows in _employment_months(_employment_table(inputs)):
        # Reclassify the sealed keys directly, independent of month_records.
        keys = [
            dict(
                person_id=r["person_id"],
                establishment_id=r["establishment_id"],
                employer_sector=r["employer_sector"],
            )
            for r in rows
        ]
        members: dict[str, list[str]] = defaultdict(list)
        for entry in classify_coverage(keys, inputs.employers, inputs.policy):
            if entry["coverage_class"] == months.COVERED:
                members[entry["establishment_id"]].append(entry["person_id"])
        for company, people in sorted(members.items()):
            if month == STOCK_PERIOD and feed._late(
                inputs.seed, company, inputs.late_filing_rate
            ):
                late += 1
                continue
            header = next(files, None)
            if header is None or (
                header["file_id"],
                header["salary_month"],
                header["employer_establishment_id"],
                header["record_count"],
            ) != (identifiers.next(), month, company, str(len(people))):
                raise WorldRefusal("WAGE_SEALED_FILE")
            file_counts[month] += 1
            for person in sorted(people):
                row = next(records, None)
                if row is None or (row["file_id"], row["person_id"]) != (
                    header["file_id"],
                    person,
                ):
                    raise WorldRefusal("WAGE_SEALED_RECORD")
                if (
                    month == STOCK_PERIOD
                    and not _drawn(inputs, company, person)
                    and row["net_salary"] != net[person, company]
                ):
                    raise WorldRefusal("WAGE_SEALED_NET")
                record_counts[month] += 1
    if next(files, None) is not None or next(records, None) is not None:
        raise WorldRefusal("WAGE_SEALED_EXTRA")
    if (file_counts, record_counts, late) != (
        written.files,
        written.records,
        written.late_employers,
    ):
        raise WorldRefusal("WAGE_SEALED_COUNTS")


def _read_back(
    inputs: WageMonthInputs, sealed: Path, written: feed.WageFeedResult
) -> str:
    digest = feed_sha256(sealed, feed.CONTRACT)
    coverage = json.loads(resolve_inside(sealed, "coverage.json").read_bytes())
    if coverage["months"] != [
        {"month": m, "status": "incomplete" if m == STOCK_PERIOD else "complete"}
        for m in feed.WINDOW
    ]:
        raise WorldRefusal("WAGE_SEALED_COVERAGE")
    with (
        _table(sealed, feed.FILE_TABLE).open(encoding="utf-8", newline="") as files,
        _table(sealed, feed.RECORD_TABLE).open(encoding="utf-8", newline="") as records,
    ):
        _compare(
            inputs,
            csv.DictReader(files, strict=True),
            csv.DictReader(records, strict=True),
            written,
        )
    return digest


def _produce(inputs: WageMonthInputs) -> WageMonthResult | ConformanceFailure:
    path = _employment_table(inputs)
    scratch, destination = inputs.scratch, inputs.destination
    if scratch.exists() or destination.exists():
        raise WorldRefusal("destination_exists")
    require_empty_destinations(scratch, destination)
    if any(
        p.resolve().is_relative_to(inputs.employment.destination.resolve())
        for p in (scratch, destination)
    ):
        raise WorldRefusal("WAGE_DESTINATION")
    registers = _registers(inputs.employment)
    _check_reference(inputs)
    jobs, levels, donors = _levels(inputs, path)
    # Standing parts use the 2025 pair in QAR/month, before any monthly draw.
    standing = (
        parts.standing_pay(r.net, r.basic, inputs.housing[r.person_id], inputs.rates)
        for r in levels.values()
    )
    deductions = sum(pay.deduction > 0 for pay in standing)
    scratch.mkdir(parents=True)
    try:
        sealed = scratch / "sealed"
        written = feed.write_wage_feed(
            _records(inputs, registers, jobs, levels),
            inputs.late_filing_rate,
            registers,
            inputs.employment.groups.keys,
            scratch / "writing",
            sealed,
            work_parent=inputs.work_parent,
            seed=inputs.seed,
        )
        if written.report.verdict != "pass":
            return ConformanceFailure(
                next(e.rule_id for e in written.report.entries if e.verdict == "refuse")
            )
        digest = _read_back(inputs, sealed, written)
        result = WageMonthResult(
            MappingProxyType(written.files),
            MappingProxyType(written.records),
            deductions,
            donors,
            written.late_employers,
            digest,
        )
        destination.parent.mkdir(parents=True, exist_ok=True)
        sealed.rename(destination)
        return result
    finally:
        shutil.rmtree(scratch)


def produce_wage_months(
    inputs: WageMonthInputs,
) -> WageMonthResult | ConformanceFailure:
    """Publish only after conformance and an independent read of both feeds."""
    return _closed(_produce, inputs)


def home_pay(inputs: WageMonthInputs) -> Mapping[str, Fraction]:
    """Net pay in QAR/month of each covered person's last job, for the homes.

    The homes are sorted by pay (SYN-32) and stand before the monthly pay, which
    needs their housing classes. `housing` is therefore not read. A December job
    gives its own reference; a person who left earlier has the level that the
    monthly pay gives that job. Someone whose last job is not covered is left out.
    """
    return _closed(_home_pay, inputs)


def _home_pay(inputs: WageMonthInputs) -> Mapping[str, Fraction]:
    path = _employment_table(inputs)
    _registers(inputs.employment)
    _check_reference(inputs)
    jobs, last_staffed = _jobs(inputs, path)
    last = {job["person_id"]: job for job in sorted(jobs, key=lambda j: j["start"])}
    _paid, levels = _paid_levels(inputs, jobs, last_staffed)
    return MappingProxyType(
        {
            level.person_id: Fraction(level.net)
            for level in levels
            if (level.establishment_id, level.spell_start)
            == (
                last[level.person_id]["establishment_id"],
                last[level.person_id]["start"],
            )
        }
    )


def _closed[Result](
    work: Callable[[WageMonthInputs], Result], inputs: WageMonthInputs
) -> Result:
    """Run in the context of the levels and pass on closed codes alone."""
    try:
        with localcontext(spell_levels.LEVEL_CONTEXT):
            return work(inputs)
    except WorldRefusal as error:
        code = str(error)
    except FeedHashRefusal:
        code = "sealed_digest"
    except (
        ArithmeticError,
        AttributeError,
        LookupError,
        LinkageRefusal,
        OSError,
        PathRefusal,
        StopIteration,
        TypeError,
        ValueError,
        csv.Error,
    ):
        code = "WAGE_MONTH_INPUT"
    # End the handler before raising so no input or path escapes via the chain.
    raise WorldRefusal(code)
