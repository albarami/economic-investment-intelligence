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
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from eii_custodian.conformance.feed_hash import feed_sha256
from eii_custodian.linkage.link_report import LinkageReport
from eii_custodian.mobility.traffic import CongestionCheck
from eii_custodian.worldgen.employment.inputs import (
    WorldRefusal,
)
from eii_custodian.worldgen.employment.month_producer import (
    MonthInputs,
    MonthResult,
    produce_months,
)
from eii_custodian.worldgen.employment.spells import SpellWalk
from eii_custodian.worldgen.employment.stock import build_december_stock
from eii_custodian.worldgen.fidelity import verify_fidelity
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
from eii_custodian.worldgen.reproduce import require_empty_destinations
from eii_custodian.worldgen.run_steps import (
    FEEDS as FEEDS,
)
from eii_custodian.worldgen.run_steps import (
    HandedHomes as HandedHomes,
)
from eii_custodian.worldgen.run_steps import (
    RunStepRefusal,
    StepInputs,
    StepResult,
    run_steps,
)
from eii_custodian.worldgen.run_steps import (
    _employers as _employers,
)
from eii_custodian.worldgen.run_steps import (
    _homes_and_pay as _step_homes_and_pay,
)
from eii_custodian.worldgen.wages.coverage import CoveragePolicy, Employer
from eii_custodian.worldgen.wages.month_producer import (
    produce_wage_months,
)
from eii_custodian.worldgen.wages.reference import PayResult, build_reference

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


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class InventedInputs(StepInputs):
    """Every input of the steps, handed in. No path of a real source is a field.

    `interim_register` allows a register whose months are marked incomplete, as the
    register writer does; the record then says that it is unfinished.
    `policy` and `homes` are functions of the walk: they name every person of the
    24 months, and those identifiers exist only once the walk is drawn.
    `input_record` is the one home of the raw sums of the handed tables (decision
    0241 item 8): the steps compare with it, and the run writes none of them.
    """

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
    result = _ordered_steps(inputs, root)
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
            result.december,
            inputs.registers,
            result.reference,
            result.employers,
            result.policy,
            inputs.input_record,
        )
    return result.linkage, result.finished, fit_record, trips


def _ordered_steps(inputs: InventedInputs, root: Path) -> StepResult:
    try:
        return run_steps(
            inputs,
            root,
            stock_producer=build_december_stock,
            jobs_producer=produce_months,
            homes_and_pay=_homes_and_pay,
        )
    except RunStepRefusal as error:
        word = str(error).removeprefix("run_step_refused:")
    # Raise outside the handler, preserving the caller's context-free errors.
    raise WorldRefusal(f"invented_run_refused:{word}")


def _homes_and_pay(
    inputs: StepInputs,
    root: Path,
    jobs: MonthInputs,
    sealed: MonthResult,
    walk: SpellWalk,
) -> tuple[PayResult, tuple[Employer, ...], CoveragePolicy]:
    """Retain the caller's producer observation points in the shared helper."""
    return _step_homes_and_pay(
        inputs,
        root,
        jobs,
        sealed,
        walk,
        reference_producer=build_reference,
        pay_producer=produce_wage_months,
    )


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
