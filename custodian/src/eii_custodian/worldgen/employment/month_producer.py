"""Join the December stock to its register and produce the employment window."""

from __future__ import annotations

import csv
import json
import re
import shutil
from collections.abc import Mapping
from dataclasses import dataclass, replace
from itertools import chain
from pathlib import Path
from types import MappingProxyType

from eii_custodian.conformance.coverage_check import GENDER_GAP
from eii_custodian.conformance.feed_hash import FeedHashRefusal, feed_sha256
from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.publicdata.name_inventory import normalise_collision_name
from eii_custodian.worldgen.calibration.values import WorkerGroups, check_worker_groups
from eii_custodian.worldgen.employment import feed, spells
from eii_custodian.worldgen.employment.constants import STOCK_PERIOD, WINDOW_MONTHS
from eii_custodian.worldgen.employment.gender import PreparedGender
from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.inputs import FlowRates, WorldRefusal
from eii_custodian.worldgen.employment.stock import StockResult, validate_stock
from eii_custodian.worldgen.register.reader import RegisterInputs
from eii_custodian.worldgen.register.snapshot import identifier_mapping
from eii_custodian.worldgen.reproduce import require_empty_destinations
from eii_custodian.worldgen.sealed import valid_hash

_MONTHS = tuple(
    feed._month_start(i).strftime("%Y-%m") for i in range(1, WINDOW_MONTHS + 1)
)


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class MonthInputs:
    registers: RegisterInputs
    december: StockResult
    rates: FlowRates
    groups: WorkerGroups
    prepared: PreparedGender
    titles: Mapping[str, str]
    seed: str
    scratch: Path
    destination: Path
    work_parent: Path


@dataclass(frozen=True, slots=True, repr=False)
class MonthResult:
    counts: Mapping[str, int]
    companies_without_date: int
    companies_without_jobs: int
    version: str
    feed_sha256: str

    def __repr__(self) -> str:
        return "MonthResult()"


@dataclass(frozen=True, slots=True)
class ConformanceFailure:
    rule_id: str


def _check_inputs(
    inputs: MonthInputs, companies: Mapping[str, spells.CompanyMonths]
) -> None:
    registers, stock = inputs.registers, inputs.december
    hashes = stock.sidecar["input_hashes"]
    # The sidecar's "manifest" denotes employment parameters. The verified
    # register pin binds the register manifest (bundle._pinned_manifest).
    if registers.frame_hash != registers.hashes.get("frame") or any(
        not valid_hash(registers.hashes.get(name))
        or hashes.get(name) != registers.hashes[name]
        for name in ("pin", "pub_register_company", "frame", "activity_map")
    ):
        raise WorldRefusal("register_hash")
    sizes = {
        "E": len(registers.rows),
        "L": len({row.legal_key for row in registers.rows}),
        "P": len(stock.stock),
    }
    for kind, size in sizes.items():
        state = dict(stock.sidecar["continuation"][kind])
        if IdentifierSequence(inputs.seed, kind, state).counter != size:
            raise WorldRefusal("invalid_continuation")

    groups = inputs.groups
    if not groups or not groups.keys:
        raise WorldRefusal("NATIONALITY_LIST_ABSENT")
    check_worker_groups(groups)
    if hashes.get("worker_groups") != groups.sha256:
        raise WorldRefusal("NATIONALITY_LIST_INVALID")
    if any(row["nationality_group"] not in groups.keys for row in stock.stock):
        raise WorldRefusal("NATIONALITY_NOT_IN_LIST")
    validate_stock(
        stock.stock,
        {key: company.registration_number for key, company in companies.items()},
        gender_status=inputs.prepared.status,
        gender_declaration=inputs.prepared.declaration,
    )


def _words(value: str) -> str:
    return " ".join(re.findall(r"\w+", normalise_collision_name(value)))


def _check_titles(inputs: MonthInputs) -> None:
    titles = inputs.titles
    if set(titles) != {row["occupation_group"] for row in inputs.december.stock}:
        raise WorldRefusal("occupation_title_groups")
    if any(not isinstance(t, str) or not t.strip() for t in titles.values()):
        raise WorldRefusal("occupation_title_missing")
    phrases = tuple(f" {_words(t)} " for t in titles.values())
    names = chain(
        (company.name for company in inputs.registers.rows),
        (
            name
            for pair in inputs.registers.names.values()
            for names in pair
            for name in names
        ),
    )
    for name in names:
        words = _words(name)
        if words and any(f" {words} " in phrase for phrase in phrases):
            raise WorldRefusal("occupation_title_name")


def _register_months(
    companies: Mapping[str, spells.CompanyMonths],
) -> tuple[RegisterMonth, ...]:
    """SYN-72. The bundle has no cancellation date (decision 0244 items 3 to 5)."""
    return tuple(
        RegisterMonth(
            month,
            frozenset(
                key
                for key, company in companies.items()
                if company.first is None or company.first <= index
            ),
        )
        for index, month in enumerate(_MONTHS, 1)
    )


def _read_rows(inputs: MonthInputs, walk: spells.SpellWalk) -> dict[str, int]:
    """Both walk and CSV are ordered by person within a month. Stream the file once."""
    december = {row["person_id"]: row for row in inputs.december.stock}
    counts = dict.fromkeys(_MONTHS, 0)
    path = inputs.destination / f"{feed.TABLE}.csv"
    with path.open(encoding="utf-8", newline="") as stream:
        rows = csv.DictReader(stream, strict=True)
        for index, month in enumerate(_MONTHS, 1):
            for spell in walk.spells:
                if not spell.first <= index <= (spell.last or WINDOW_MONTHS):
                    continue
                row = next(rows, None)
                if row is None or row["reference_month"] != month:
                    raise WorldRefusal("sealed_counts")
                if month == STOCK_PERIOD:
                    # Only the dates come from the walk. All shared fields
                    # and the group that selects the title come from December.
                    spell = replace(spell, row=december.pop(spell.row["person_id"]))
                if row != feed._row(spell, inputs.titles, index):
                    raise WorldRefusal(
                        "sealed_december" if month == STOCK_PERIOD else "sealed_rows"
                    )
                counts[month] += 1
        if next(rows, None) is not None or tuple(counts.values()) != tuple(
            f.stock for f in walk.flows
        ):
            raise WorldRefusal("sealed_counts")
    if december:
        raise WorldRefusal("sealed_december")
    return counts


def _read_back(
    inputs: MonthInputs, walk: spells.SpellWalk, without_jobs: int
) -> MonthResult:
    root = inputs.destination
    coverage = json.loads((root / "coverage.json").read_bytes())
    manifest = json.loads((root / "feed_manifest.json").read_bytes())
    period = f"{_MONTHS[0]}/{STOCK_PERIOD}"
    if (
        manifest["reference_period"] != period
        or coverage["reference_period"] != period
        or coverage["months"] != [{"month": m, "status": "complete"} for m in _MONTHS]
    ):
        raise WorldRefusal("sealed_months")
    if (GENDER_GAP in coverage["known_gaps"]) != (
        inputs.prepared.status == "not_drawn"
    ):
        raise WorldRefusal("GENDER_COVERAGE_MISMATCH")
    version = CONTRACT_MARKERS[feed.CONTRACT]["generator_version"]
    if manifest["seed"] != inputs.seed:
        raise WorldRefusal("sealed_seed")
    if (
        manifest["generator_version"] != version
        or coverage["generator_version"] != version
    ):
        raise WorldRefusal("sealed_version")
    counts = _read_rows(inputs, walk)
    digest = feed_sha256(root, feed.CONTRACT)
    return MonthResult(
        MappingProxyType(counts),
        walk.companies_without_date,
        without_jobs,
        version,
        digest,
    )


def _produce(inputs: MonthInputs) -> MonthResult | ConformanceFailure:
    registers = inputs.registers
    identifiers = identifier_mapping(registers, inputs.seed)
    eligible = replace(
        registers, rows=tuple(row for row in registers.rows if row.eligible)
    )
    companies = spells.company_months(eligible, identifiers)
    _check_inputs(inputs, companies)
    _check_titles(inputs)
    months = _register_months(companies)
    walk = spells.derive_spells(
        inputs.december,
        companies,
        inputs.rates,
        inputs.groups,
        seed=inputs.seed,
        gender=inputs.prepared,
    )
    scratch, destination = inputs.scratch, inputs.destination
    if scratch.exists() or destination.exists():
        raise WorldRefusal("destination_exists")
    require_empty_destinations(scratch, destination)
    # Keep even a passing seal private until the independent read has succeeded.
    sealed = scratch / "sealed"
    scratch.mkdir(parents=True)
    try:
        written = feed.write_employment_feed(
            walk,
            inputs.titles,
            months,
            inputs.groups.keys,
            scratch / "writing",
            sealed,
            work_parent=inputs.work_parent,
            seed=inputs.seed,
            gender_status=inputs.prepared.status,
            gender_declaration=inputs.prepared.declaration,
        )
        if written.report.verdict != "pass":
            return ConformanceFailure(
                next(
                    entry.rule_id
                    for entry in written.report.entries
                    if entry.verdict == "refuse"
                )
            )
        employers = {row["establishment_id"] for row in inputs.december.stock}
        result = _read_back(
            replace(inputs, destination=sealed), walk, len(companies) - len(employers)
        )
        destination.parent.mkdir(parents=True, exist_ok=True)
        sealed.rename(destination)
        return result
    finally:
        shutil.rmtree(scratch)


def produce_months(inputs: MonthInputs) -> MonthResult | ConformanceFailure:
    """Return only a rule id on conformance failure. Other refusals have closed codes."""
    try:
        return _produce(inputs)
    except WorldRefusal as error:
        code = str(error)
    except FeedHashRefusal:
        code = "sealed_digest"
    except (OSError, ValueError, LookupError, TypeError, AttributeError, csv.Error):
        code = "month_input"
    # Raising outside the handlers keeps the underlying paths and values private.
    raise WorldRefusal(code)
