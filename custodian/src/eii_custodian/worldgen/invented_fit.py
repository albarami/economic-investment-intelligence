"""Optional, handed-in fidelity inputs for the invented producer run."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from eii_custodian.worldgen import fidelity
from eii_custodian.worldgen import fit_inputs as assembling
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.calibration.fit_report import report_document
from eii_custodian.worldgen.calibration.further import FurtherInputs
from eii_custodian.worldgen.calibration.relations import PayMap
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
from eii_custodian.worldgen.calibration.selection import Selection, SourceChain
from eii_custodian.worldgen.calibration.values import CalibrationError, DeclaredFormat
from eii_custodian.worldgen.employment.stock import StockResult
from eii_custodian.worldgen.fidelity import FrozenFidelity
from eii_custodian.worldgen.input_record import UnsignedInputRecord
from eii_custodian.worldgen.register.reader import RegisterInputs
from eii_custodian.worldgen.sealed import SealedWorldError, error_code
from eii_custodian.worldgen.wages.coverage import CoveragePolicy, Employer
from eii_custodian.worldgen.wages.levels import FitSpec, MeanAdmission, PayFormat
from eii_custodian.worldgen.wages.reference import PayResult

# Only the consumer/measure pairs emitted by the selection producers may leave
# memory. An arbitrary label could otherwise carry a cell or a path.
UNMATCHED_NAMES = frozenset(
    {
        ("employment.stock._groups", "nationality_share"),
        ("size", "establishments"),
        ("census", "establishments"),
    }
)
STANDING = "The fit ran on invented inputs. No acceptance rests on it."


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class InventedFit:
    """What the caller hands in; `frozen` holds every declaration of the plan."""

    root: Path
    frozen: FrozenFidelity
    grant: SandboxGrant | None
    needed_mounts: frozenset[str]
    needed_role: str
    selection: Selection | None
    further: FurtherInputs | None
    pay_format: PayFormat | None
    spec: FitSpec | None
    admissions: tuple[MeanAdmission, ...] | None
    declared: DeclaredFormat | None
    pay_map: PayMap | None
    public_rows: Sequence[Mapping[str, object]] | None = None
    zone_rows: Sequence[Mapping[str, object]] | None = None
    people_source: SourceChain | None = None
    declarations: tuple[fit.CheckEntry, ...] | None = None


def quiet_fit[Result](operation: Callable[[], Result]) -> Result:
    """Reconstruct closed errors outside their handlers, without error chains."""
    refusal: Exception
    try:
        return operation()
    except (fit.CalibrationFitError, CalibrationError) as error:
        refusal = fit.CalibrationFitError("FIT_INPUT")
        if type(error) in {fit.CalibrationFitError, CalibrationError}:
            refusal = fit.CalibrationFitError(
                error.args[0] if len(error.args) == 1 else None
            )
    except SealedWorldError as error:
        refusal = SealedWorldError(error_code(error, "WORLD_INPUT"))
    except Exception:
        refusal = fit.CalibrationFitError("FIT_INPUT")
    raise refusal


def evaluate_invented_fit(
    inputs: InventedFit,
    root: Path,
    stock: StockResult,
    register: RegisterInputs,
    pay: PayResult,
    employers: tuple[Employer, ...],
    policy: CoveragePolicy,
    input_record: UnsignedInputRecord,
) -> dict[str, object]:
    """Assemble only when fidelity asks, using this run's in-memory products."""

    plan = inputs.frozen.plan

    def candidates(undeclared: frozenset[str]) -> fit.FitInputs:
        return assembling.fit_inputs(
            selection=inputs.selection,
            further=inputs.further,
            stock=stock,
            register=register,
            pay=pay,
            people=None,
            public_rows=inputs.public_rows,
            zone_rows=inputs.zone_rows,
            people_source=inputs.people_source,
            declarations=inputs.declarations,
            employers=employers,
            policy=policy,
            pay_format=inputs.pay_format,
            spec=inputs.spec,
            admissions=inputs.admissions,
            declared=inputs.declared,
            pay_map=inputs.pay_map,
            input_record=input_record,
            pay_checks=plan.pay_checks,
            nationality_draw=plan.nationality_draw,
            public_size_declaration=plan.public_size_declaration,
            public_means=plan.public_means,
            home_checks=plan.home_checks,
            undeclared=undeclared,
        )

    summary = fidelity.evaluate_fidelity(
        inputs.root,
        inputs.frozen,
        candidates,
        root / "fit.json",
        grant=inputs.grant,
        needed_mounts=inputs.needed_mounts,
        needed_role=inputs.needed_role,
    )
    return _record(summary, inputs.selection)


def _record(summary: fit.FitSummary, selection: Selection | None) -> dict[str, object]:
    document = report_document(summary)
    unmatched = assembling.unmatched_checks(selection)
    if any(type(name) is not str for pair in unmatched for name in pair):
        raise fit.CalibrationFitError("FIT_REPORT_VALUE_LEAK")
    if any(pair not in UNMATCHED_NAMES for pair in unmatched):
        raise fit.CalibrationFitError("FIT_REPORT_VALUE_LEAK")
    return {
        "standing": STANDING,
        "passed": [r["check_id"] for r in document["checks"] if r["passed"]],
        "failed": [r["check_id"] for r in document["checks"] if not r["passed"]],
        "gap": [r["check_id"] for r in document["gaps"]],
        "unmatched_checks": [
            {"consumer": consumer, "measure": measure}
            for consumer, measure in unmatched
        ],
    }
