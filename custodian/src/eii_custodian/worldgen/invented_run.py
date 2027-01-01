"""The finished producers in their order, on invented inputs alone (S4-T05).

This is no world build. `build.py` keeps every refusal and does not call this
file. Nothing here opens a real file or looks for one: each input is handed in.
The December homes have no producer yet, so the caller hands them in, and the
record of the run says so beside the steps that were not called.
"""

from __future__ import annotations

import json
import re
import shutil
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, replace
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType
from typing import Any

from eii_custodian.conformance.feed_hash import feed_sha256
from eii_custodian.conformance.models import NationalityList
from eii_custodian.conformance.report import Report
from eii_custodian.linkage import link
from eii_custodian.linkage.link_report import LinkageReport
from eii_custodian.mobility.traffic import CongestionCheck
from eii_custodian.worldgen.calibration.values import CalibrationTable, WorkerGroups
from eii_custodian.worldgen.employment import spells
from eii_custodian.worldgen.employment.company_lists import company_lists
from eii_custodian.worldgen.employment.gender import ABSENT_GENDER
from eii_custodian.worldgen.employment.inputs import (
    FlowRates,
    Parameters,
    WorldRefusal,
)
from eii_custodian.worldgen.employment.month_producer import (
    ConformanceFailure,
    MonthInputs,
    MonthResult,
    produce_months,
)
from eii_custodian.worldgen.employment.spells import SpellWalk
from eii_custodian.worldgen.employment.stock import build_december_stock
from eii_custodian.worldgen.fidelity import verify_fidelity
from eii_custodian.worldgen.input_record import UnsignedInputRecord
from eii_custodian.worldgen.invented_fit import (
    InventedFit,
    evaluate_invented_fit,
    quiet_fit,
)
from eii_custodian.worldgen.invented_movement import (
    FOLDER,
    MOVEMENT,
    InventedMovement,
    evaluate_invented_movement,
)
from eii_custodian.worldgen.register.months import write_register_window
from eii_custodian.worldgen.register.reader import RegisterInputs
from eii_custodian.worldgen.register.snapshot import identifier_mapping
from eii_custodian.worldgen.register.words import RegisterWords
from eii_custodian.worldgen.reproduce import require_empty_destinations
from eii_custodian.worldgen.residence.feed import write_residence_feed
from eii_custodian.worldgen.residence.months import (
    DecemberHome,
    PreviousHome,
    monthly_homes,
)
from eii_custodian.worldgen.residence.parameters import HomesParameters
from eii_custodian.worldgen.wages.coverage import CoveragePolicy, Employer
from eii_custodian.worldgen.wages.month_producer import (
    WageMonthInputs,
    home_pay,
    produce_wage_months,
)
from eii_custodian.worldgen.wages.parts import WageRates
from eii_custodian.worldgen.wages.reference import PayResult, build_reference
from eii_custodian.worldgen.wages.spell_levels import LevelRates

INVENTED = "SYN"
# The record writes the seed down, so it is a short number and never a free text.
SEED_FORM = re.compile(INVENTED + "-[0-9]{1,6}")
RECORD = "run_record.json"
HOMES_HANDED_IN = (
    "The December homes were handed in by the caller. No program made them."
)
NO_WORLD = (
    "Invented inputs alone. This is not the world build, and no box, fit or release"
    " rests on it."
)
NOT_CALLED = (
    "december_homes",
    "movement",
    "vehicle_trips",
    "calibration_fit",
    "fidelity_report",
)
FEEDS = MappingProxyType(
    {
        "business_register.v1": "register",
        "employment.v1": "jobs",
        "residence.v1": "homes",
        "wages.v1": "pay",
    }
)


@dataclass(frozen=True, slots=True, repr=False)
class HandedHomes:
    """What the caller gives in place of the missing December homes producer."""

    december: Sequence[DecemberHome]
    previous: Sequence[PreviousHome]


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class InventedInputs:
    """Every input of the steps, handed in. No path of a real source is a field.

    `interim_register` allows a register whose months are marked incomplete, as the
    register writer does; the record then says that it is unfinished.
    `policy` and `homes` are functions of the walk: they name every person of the
    24 months, and those identifiers exist only once the walk is drawn.
    `input_record` is the one home of the raw sums of the handed tables (decision
    0241 item 8): the steps compare with it, and the run writes none of them.
    """

    registers: RegisterInputs
    words: RegisterWords
    cell_catalogue: Path
    table: CalibrationTable
    parameters: Parameters
    size_mapping: Path
    groups: WorkerGroups
    lineage: Mapping[str, Mapping[str, str]]
    input_record: UnsignedInputRecord
    interim_register: bool
    rates: FlowRates
    titles: Mapping[str, str]
    policy: Callable[[SpellWalk], CoveragePolicy]
    pay: Mapping[str, Any]
    homes: Callable[[SpellWalk, Mapping[str, Fraction]], HandedHomes]
    homes_parameters: HomesParameters
    wage_rates: WageRates
    level_rates: LevelRates
    late_filing_rate: Fraction
    link_key: bytes
    seed: str
    scratch: Path
    destination: Path
    fit: InventedFit | None = None
    movement: InventedMovement | None = None


@dataclass(frozen=True, slots=True, repr=False)
class InventedRun:
    """The feeds by contract, the linkage report, the record and the checked trips."""

    feeds: Mapping[str, Path]
    linkage: LinkageReport
    record: Mapping[str, object]
    trips: CongestionCheck | None = None

    def __repr__(self) -> str:
        return "InventedRun()"


def run_invented(inputs: InventedInputs) -> InventedRun:
    """Run the steps in order and publish all of them, or nothing."""
    if inputs.fit is not None:
        return quiet_fit(lambda: _run_invented(inputs))
    return _run_invented(inputs)


def _run_invented(inputs: InventedInputs) -> InventedRun:
    _require_invented(inputs)
    scratch, destination = inputs.scratch, inputs.destination
    if scratch.exists() or destination.exists():
        raise WorldRefusal("destination_exists")
    require_empty_destinations(scratch, destination)
    if inputs.fit is not None:
        verify_fidelity(inputs.fit.root, inputs.fit.frozen)
    scratch.mkdir(parents=True)
    try:
        report, finished, fit_record, trips = _steps(inputs, scratch)
        record = _record(
            scratch,
            inputs.seed,
            finished,
            fit_record,
            movement=inputs.movement is not None,
        )
        (scratch / RECORD).write_text(
            json.dumps(record, sort_keys=True, indent=1) + "\n", encoding="utf-8"
        )
        destination.parent.mkdir(parents=True, exist_ok=True)
        scratch.rename(destination)
    finally:
        if scratch.exists():
            shutil.rmtree(scratch)
    feeds = {contract: destination / name for contract, name in FEEDS.items()}
    if inputs.movement is not None:
        feeds[MOVEMENT] = destination / FOLDER
    return InventedRun(MappingProxyType(feeds), report, MappingProxyType(record), trips)


def _require_invented(inputs: InventedInputs) -> None:
    """Every company must carry the mark in its name. That proves no origin."""
    names = [row.name for row in inputs.registers.rows]
    if not names or not all(name.startswith(INVENTED + " ") for name in names):
        raise WorldRefusal("invented_run_real_register")
    if SEED_FORM.fullmatch(inputs.seed) is None:
        raise WorldRefusal("invented_run_seed")


def _steps(
    inputs: InventedInputs, root: Path
) -> tuple[LinkageReport, bool, dict[str, object] | None, CongestionCheck | None]:
    identifiers = identifier_mapping(inputs.registers, inputs.seed)
    december = build_december_stock(
        inputs.registers,
        inputs.table,
        inputs.parameters,
        inputs.size_mapping,
        inputs.groups,
        inputs.lineage,
        seed=inputs.seed,
        destination=root / "stock",
        input_record=inputs.input_record,
    )
    eligible = replace(
        inputs.registers,
        rows=tuple(row for row in inputs.registers.rows if row.eligible),
    )
    companies = spells.company_months(eligible, identifiers)
    # The jobs producer draws this same walk and does not hand it out.
    walk = spells.derive_spells(
        december,
        companies,
        inputs.rates,
        inputs.groups,
        seed=inputs.seed,
        gender=ABSENT_GENDER,
    )
    window = write_register_window(
        inputs.registers,
        identifiers,
        inputs.words,
        inputs.groups.keys,
        root / "register-scratch",
        root / FEEDS["business_register.v1"],
        inputs.cell_catalogue,
        seed=inputs.seed,
        interim=inputs.interim_register,
    )
    _require_pass("register", window.report)
    jobs = MonthInputs(
        registers=inputs.registers,
        december=december,
        rates=inputs.rates,
        groups=inputs.groups,
        prepared=ABSENT_GENDER,
        titles=inputs.titles,
        seed=inputs.seed,
        scratch=root / "jobs-scratch",
        destination=root / FEEDS["employment.v1"],
    )
    reference, employers, policy = _homes_and_pay(
        inputs, root, jobs, _require_sealed("jobs", produce_months(jobs)), walk
    )
    linked = link(
        {contract: root / name for contract, name in FEEDS.items()},
        company_lists(companies),
        inputs.link_key,
        root / "linked",
        NationalityList(values=inputs.groups.keys),
    )
    trips = None
    if inputs.movement is not None:
        trips = evaluate_invented_movement(
            inputs.movement, root, inputs.titles, inputs.seed
        )
    fit_record = None
    if inputs.fit is not None:
        fit_record = evaluate_invented_fit(
            inputs.fit,
            root,
            december,
            inputs.registers,
            reference,
            employers,
            policy,
            inputs.input_record,
        )
    return linked, window.finished, fit_record, trips


def _homes_and_pay(
    inputs: InventedInputs,
    root: Path,
    jobs: MonthInputs,
    sealed: MonthResult,
    walk: SpellWalk,
) -> tuple[PayResult, tuple[Employer, ...], CoveragePolicy]:
    """The homes stand before the monthly pay, which needs their housing classes."""
    identifiers = identifier_mapping(inputs.registers, inputs.seed)
    employers = _employers(inputs.registers, identifiers)
    policy = inputs.policy(walk)
    reference = build_reference(
        **inputs.pay,
        stock_folder=root / "stock",
        register_keys={
            identifiers[f"{row.source}:{row.key}"][0]: row.key
            for row in inputs.registers.rows
        },
        employers=employers,
        policy=policy,
        destination=root / "pay-reference",
        input_record=inputs.input_record,
        seed=inputs.seed,
    )
    wages = WageMonthInputs(
        employment=jobs,
        sealed=sealed,
        reference=reference,
        employers=employers,
        policy=policy,
        housing={},
        rates=inputs.wage_rates,
        level_rates=inputs.level_rates,
        late_filing_rate=inputs.late_filing_rate,
        seed=inputs.seed,
        scratch=root / "pay-scratch",
        destination=root / FEEDS["wages.v1"],
    )
    handed = inputs.homes(walk, home_pay(wages))
    homes = monthly_homes(
        walk, handed.december, handed.previous, inputs.homes_parameters, inputs.seed
    )
    lived = write_residence_feed(
        homes,
        inputs.cell_catalogue,
        root / "homes-scratch",
        root / FEEDS["residence.v1"],
        seed=inputs.seed,
    )
    _require_pass("homes", lived.report)
    housing = {person: home.housing_class for person, home in homes.homes.items()}
    paid = produce_wage_months(replace(wages, housing=housing))
    _require_sealed("pay", paid)
    return reference, employers, policy


def _employers(
    registers: RegisterInputs, identifiers: Mapping[str, tuple[str, str]]
) -> tuple[Employer, ...]:
    """Every company that can hold a job, by its own section of the register."""
    return tuple(
        Employer(identifiers[f"{row.source}:{row.key}"][0], row.section, row.section)
        for row in registers.rows
        if row.eligible and row.section
    )


def _require_pass(step: str, report: Report) -> None:
    if report.verdict != "pass":
        raise WorldRefusal(f"invented_run_refused:{step}")


def _require_sealed[Sealed](step: str, result: Sealed | ConformanceFailure) -> Sealed:
    if isinstance(result, ConformanceFailure):
        raise WorldRefusal(f"invented_run_refused:{step}:{result.rule_id}")
    return result


def _record(
    root: Path,
    seed: str,
    finished: bool,
    fit_record: dict[str, object] | None = None,
    movement: bool = False,
) -> dict[str, object]:
    called: set[str] = set()
    if fit_record is not None:
        called.update({"calibration_fit", "fidelity_report"})
    feeds = {
        contract: feed_sha256(root / name, contract) for contract, name in FEEDS.items()
    }
    if movement:
        called.update({"movement", "vehicle_trips"})
        feeds[MOVEMENT] = feed_sha256(root / FOLDER, MOVEMENT)
    record: dict[str, object] = {
        "homes": HOMES_HANDED_IN,
        "standing": NO_WORLD,
        "steps_not_called": [step for step in NOT_CALLED if step not in called],
        "register": "finished" if finished else "interim",
        "seed": seed,
        "feeds": feeds,
    }
    if fit_record is not None:
        record["fit"] = fit_record
    return record
