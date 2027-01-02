"""The shared order through four-feed linkage.

This module makes no claim about the origin of its handed inputs. The caller is
responsible for admitting them, choosing an isolated root and publishing output.
"""

from __future__ import annotations

import os
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager, suppress
from dataclasses import dataclass, replace
from fractions import Fraction
from functools import partial
from pathlib import Path
from types import MappingProxyType
from typing import Any

from eii_custodian.conformance.models import GenderDeclaration, NationalityList
from eii_custodian.conformance.report import Report
from eii_custodian.linkage import link
from eii_custodian.linkage.link_report import LinkageReport
from eii_custodian.release.work_folder import (
    FOLDER_MODE,
    identity_of,
    remove_own_folders,
)
from eii_custodian.worldgen.calibration.further import GenderState
from eii_custodian.worldgen.calibration.values import CalibrationTable, WorkerGroups
from eii_custodian.worldgen.employment import spells
from eii_custodian.worldgen.employment.company_lists import company_lists
from eii_custodian.worldgen.employment.gender import PreparedGender, prepare_gender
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
from eii_custodian.worldgen.employment.stock import (
    StockResult,
    build_december_stock,
    read_december_stock,
)
from eii_custodian.worldgen.input_record import UnsignedInputRecord
from eii_custodian.worldgen.register.months import write_register_window
from eii_custodian.worldgen.register.reader import RegisterInputs
from eii_custodian.worldgen.register.snapshot import identifier_mapping
from eii_custodian.worldgen.register.words import RegisterWords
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
    WageMonthResult,
    home_pay,
    produce_wage_months,
)
from eii_custodian.worldgen.wages.parts import WageRates
from eii_custodian.worldgen.wages.reference import PayResult, build_reference
from eii_custodian.worldgen.wages.spell_levels import LevelRates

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


STEP_WORK = "step-work"


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class StepInputs:
    """Handed inputs of the steps; the caller answers for their origin."""

    registers: RegisterInputs
    words: RegisterWords
    cell_catalogue: Path
    table: CalibrationTable
    gender: GenderState
    gender_declaration: GenderDeclaration | None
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

    def __repr__(self) -> str:
        return "StepInputs()"


@dataclass(frozen=True, slots=True, repr=False)
class StepResult:
    """Products needed by the caller after the four feeds have been linked."""

    linkage: LinkageReport
    finished: bool
    december: StockResult
    reference: PayResult
    employers: tuple[Employer, ...]
    policy: CoveragePolicy

    def __repr__(self) -> str:
        return "StepResult()"


class RunStepRefusal(WorldRefusal):
    """A feed refused by one of these steps, with the existing closed rule."""


@contextmanager
def _step_work(root: Path) -> Iterator[Path]:
    """One empty private folder beside the feeds, where each check makes its own.

    No feed is in it and it is in no feed. It goes at the end of the steps, and only
    while it is empty and still the folder that was made here. After a good run one
    that cannot go is a refusal; after a failure the first failure stays.
    """
    root.mkdir(parents=True, exist_ok=True)
    above = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        os.mkdir(STEP_WORK, FOLDER_MODE, dir_fd=above)
        info = os.stat(STEP_WORK, dir_fd=above, follow_symlinks=False)
        made = [(above, STEP_WORK, identity_of(info))]
        try:
            yield root / STEP_WORK
        except BaseException:
            with suppress(OSError):
                remove_own_folders(made)
            raise
        if not remove_own_folders(made):
            raise RunStepRefusal("run_step_refused:step_work")
    finally:
        os.close(above)


def run_steps(
    inputs: StepInputs,
    root: Path,
    *,
    stock_producer: Callable[..., StockResult] | None = None,
    jobs_producer: Callable[[MonthInputs], MonthResult | ConformanceFailure]
    | None = None,
    homes_and_pay: Callable[
        [StepInputs, Path, MonthInputs, MonthResult, SpellWalk],
        tuple[PayResult, tuple[Employer, ...], CoveragePolicy],
    ]
    | None = None,
) -> StepResult:
    """Run the shared order. Input admission and publication belong to the caller.

    Optional producer bindings preserve the existing caller's observation points.
    They change no step or feed destination.
    """
    prepared = prepare_gender(inputs.gender, inputs.gender_declaration)
    if prepared.status == "not_drawn" and inputs.gender_declaration is not None:
        raise WorldRefusal("GENDER_COVERAGE_MISMATCH")
    with _step_work(root) as work_parent:
        return _in_order(
            inputs,
            root,
            work_parent,
            prepared,
            stock_producer or build_december_stock,
            jobs_producer or produce_months,
            homes_and_pay or _homes_and_pay,
        )


def _in_order(
    inputs: StepInputs,
    root: Path,
    work_parent: Path,
    prepared: PreparedGender,
    stock_producer: Callable[..., StockResult],
    jobs_producer: Callable[[MonthInputs], MonthResult | ConformanceFailure],
    homes_and_pay: Callable[
        [StepInputs, Path, MonthInputs, MonthResult, SpellWalk],
        tuple[PayResult, tuple[Employer, ...], CoveragePolicy],
    ],
) -> StepResult:
    identifiers = identifier_mapping(inputs.registers, inputs.seed)
    december = stock_producer(
        inputs.registers,
        inputs.table,
        inputs.parameters,
        inputs.size_mapping,
        inputs.groups,
        inputs.lineage,
        seed=inputs.seed,
        destination=root / "stock",
        input_record=inputs.input_record,
        gender=inputs.gender,
        gender_declaration=inputs.gender_declaration,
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
        gender=prepared,
    )
    window = write_register_window(
        inputs.registers,
        identifiers,
        inputs.words,
        inputs.groups.keys,
        root / "register-scratch",
        root / FEEDS["business_register.v1"],
        inputs.cell_catalogue,
        work_parent,
        seed=inputs.seed,
        interim=inputs.interim_register,
    )
    _require_pass("register", window.report)
    jobs = MonthInputs(
        registers=inputs.registers,
        december=december,
        rates=inputs.rates,
        groups=inputs.groups,
        prepared=prepared,
        titles=inputs.titles,
        seed=inputs.seed,
        scratch=root / "jobs-scratch",
        destination=root / FEEDS["employment.v1"],
        work_parent=work_parent,
    )
    reference, employers, policy = homes_and_pay(
        inputs, root, jobs, _require_sealed("jobs", jobs_producer(jobs)), walk
    )
    linked = link(
        {contract: root / name for contract, name in FEEDS.items()},
        company_lists(companies),
        inputs.link_key,
        root / "linked",
        NationalityList(values=inputs.groups.keys),
        work_parent=work_parent,
    )
    return StepResult(linked, window.finished, december, reference, employers, policy)


def _homes_and_pay(
    inputs: StepInputs,
    root: Path,
    jobs: MonthInputs,
    sealed: MonthResult,
    walk: SpellWalk,
    *,
    reference_producer: Callable[..., PayResult] | None = None,
    pay_producer: Callable[[WageMonthInputs], WageMonthResult | ConformanceFailure]
    | None = None,
) -> tuple[PayResult, tuple[Employer, ...], CoveragePolicy]:
    """The homes stand before the monthly pay, which needs their housing classes."""
    reference_producer = reference_producer or build_reference
    pay_producer = pay_producer or produce_wage_months
    identifiers = identifier_mapping(inputs.registers, inputs.seed)
    employers = _employers(inputs.registers, identifiers)
    policy = inputs.policy(walk)
    reference = reference_producer(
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
        read_stock=partial(
            read_december_stock, gender_declaration=inputs.gender_declaration
        ),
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
        work_parent=jobs.work_parent,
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
        work_parent=jobs.work_parent,
        seed=inputs.seed,
    )
    _require_pass("homes", lived.report)
    housing = {person: home.housing_class for person, home in homes.homes.items()}
    paid = pay_producer(replace(wages, housing=housing))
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
        raise RunStepRefusal(f"run_step_refused:{step}")


def _require_sealed[Sealed](step: str, result: Sealed | ConformanceFailure) -> Sealed:
    if isinstance(result, ConformanceFailure):
        raise RunStepRefusal(f"run_step_refused:{step}:{result.rule_id}")
    return result
