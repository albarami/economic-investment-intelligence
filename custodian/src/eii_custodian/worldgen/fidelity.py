"""Coordinate S4-T12 without altering its roster, scorecard or controls.

Private results retain SYN-91's value-free projection. H4 is segregated from
calibration, independent hold-outs and the annual X1 cross-check.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, fields, is_dataclass
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from eii_custodian.mobility.cache_admission import HourlyShapeWeatherDeclaration
from eii_custodian.mobility.declarations import MovementDeclaration
from eii_custodian.mobility.year_declarations import (
    HealthPresenceDeclaration,
    MunicipalShareDeclaration,
    VisitorMonthDeclaration,
)
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.calibration.fit_report import (
    report_document,
    write_fit_report,
)
from eii_custodian.worldgen.calibration.manifest import ManifestError, PublicAnchor
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant, require_grant
from eii_custodian.worldgen.calibration.selection import Selection
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.family_declarations import (
    NationalityDrawDeclaration,
    PublicMeanDeclaration,
    PublicSizeDeclaration,
    consumer_families,
    undeclared_families,
)
from eii_custodian.worldgen.fit_inputs import CHECK_MAP
from eii_custodian.worldgen.history import FrozenSpecs, freeze_specs, verify_specs
from eii_custodian.worldgen.sealed import (
    SealedWorldError,
    canonical,
    sha256,
    valid_hash,
    write_new_file,
)

REFUSALS = frozenset(
    {
        "H4_INPUT",
        "H4_ASSIGNMENT_MISSING",
        "H4_CONVERSION_MISSING",
        "SCORECARD_ROLE",
        "SCORECARD_CIRCULAR_SOURCE",
        "SCORECARD_REQUIRED_CHECK_MISSING",
    }
)


class FidelityError(SealedWorldError):
    """Only fidelity codes cross this boundary, separate from the shared list."""

    def __init__(self, code: str) -> None:
        WorldRefusal.__init__(
            self, code if type(code) is str and code in REFUSALS else "H4_INPUT"
        )


EXACT_CHECKS = frozenset(
    {
        "F1",
        "F2",
        "F3",
        "F4",
        "F5",
        "F6",
        "F9",
        "F10",
        "F12",
        "F14",
        "F16",
        "F20",
    }
)
SPEC_PATHS = (
    "custodian/worldgen/calibration_manifest.yaml",
    "custodian/worldgen/calibration_fit_roster.yaml",
    "custodian/mobility/scorecard.yaml",
    "custodian/worldgen/scenario_schema.json",
)


@dataclass(frozen=True, repr=False)
class FrozenFidelity:
    specifications: FrozenSpecs
    plan: fit.FitPlan
    declaration_sha256: str


def _declaration_hash(plan: fit.FitPlan) -> str:
    """Content fingerprint in memory only; no private declaration is emitted."""

    def project(value: object) -> object:
        if value is None or type(value) in {str, int, bool}:
            return value
        if type(value) is Fraction:
            return {"fraction": [value.numerator, value.denominator]}
        if type(value) is Decimal and value.is_finite():
            return {"decimal": str(value)}
        if type(value) is bytes:
            return {"bytes": value.hex()}
        if isinstance(value, Mapping):
            if any(type(key) is not str for key in value):
                raise SealedWorldError("SPEC_HISTORY")
            return {key: project(item) for key, item in sorted(value.items())}
        if type(value) is tuple:
            return [project(item) for item in value]
        if is_dataclass(value) and not isinstance(value, type):
            return {
                "type": type(value).__qualname__,
                "fields": {
                    field.name: project(getattr(value, field.name))
                    for field in fields(value)
                },
            }
        raise SealedWorldError("SPEC_HISTORY")

    return sha256(canonical(project(plan)))


def prepare_fidelity(
    root: Path,
    run_commit: str,
    names: tuple[str, ...],
    shares: tuple[fit.ShareFamily, ...] = (),
    *,
    movement: tuple[MovementDeclaration, ...] = (),
    hourly_shape_weather: HourlyShapeWeatherDeclaration | None = None,
    employment_gender: fit.EmploymentGenderSpec | None = None,
    weather_snapshot_sha256: str = "",
    visitor_months: VisitorMonthDeclaration | None = None,
    health_presence: HealthPresenceDeclaration | None = None,
    visitor_municipal_shares: MunicipalShareDeclaration | None = None,
    nationality_draw: NationalityDrawDeclaration | None = None,
    public_size_declaration: PublicSizeDeclaration | None = None,
    public_means: tuple[PublicMeanDeclaration, ...] = (),
) -> FrozenFidelity:
    specifications = freeze_specs(
        root, run_commit, tuple(sorted(set(names) | set(SPEC_PATHS)))
    )
    plan = fit.prepare_fit(
        fit.load_roster(),
        shares,
        movement=movement,
        hourly_shape_weather=hourly_shape_weather,
        employment_gender=employment_gender,
        weather_snapshot_sha256=weather_snapshot_sha256,
        visitor_months=visitor_months,
        health_presence=health_presence,
        visitor_municipal_shares=visitor_municipal_shares,
        nationality_draw=nationality_draw,
        public_size_declaration=public_size_declaration,
        public_means=public_means,
    )
    return FrozenFidelity(specifications, plan, _declaration_hash(plan))


def _verify_fidelity(root: Path, frozen: FrozenFidelity) -> None:
    verify_specs(root, frozen.specifications)
    if not set(SPEC_PATHS) <= {f.name for f in frozen.specifications.files}:
        raise SealedWorldError("SPEC_CHANGED")
    if _declaration_hash(frozen.plan) != frozen.declaration_sha256:
        raise SealedWorldError("SPEC_CHANGED")


def _tuples(*collections: object) -> None:
    """Read twice, a one-use collection would be empty the second time."""
    if any(type(item) is not tuple for item in collections):
        raise fit.CalibrationFitError("FIT_INPUT")


def _selected_families(selection: Selection) -> frozenset[str]:
    _tuples(selection.anchors, selection.checks)
    anchors = [*selection.anchors]
    for check in selection.checks:
        anchors += [check.public, check.private]
    return frozenset().union(*(consumer_families(a.consumer) for a in anchors))


def _handed_families(inputs: fit.FitInputs) -> frozenset[str]:
    """The checks that the handed values speak of, whatever field holds them."""
    _tuples(inputs.fixed, inputs.shares, inputs.movement, inputs.matches)
    handed = {check_id for check_id, _values in inputs.shares}
    handed |= {evidence.check_id for evidence in inputs.fixed}
    for public, private, check_id, _policy in inputs.matches:
        handed |= {check_id} | consumer_families(public.consumer)
        handed |= consumer_families(private.consumer)
    further = [inputs.further]
    if inputs.public_size is not None:
        handed |= {"SIZE"} | _selected_families(inputs.public_size.selection)
    if inputs.pay is not None:
        further.append(inputs.pay.further)
        handed |= _selected_families(inputs.pay.selection)
        if inputs.pay.admissions:
            handed.add("MEANS")
    if any(item is not None and item.nationality.rows for item in further):
        handed.add("NATIONALITY")
    return frozenset(handed)


def _true_matches(inputs: fit.FitInputs) -> bool:
    """Each pair stands under the check that its own figure belongs to."""
    return all(
        CHECK_MAP.get((public.consumer, public.measure)) == check_id
        for public, _private, check_id, _policy in inputs.matches
    )


def _read_candidates(
    candidates: Callable[[frozenset[str]], fit.FitInputs],
    undeclared: frozenset[str],
) -> fit.FitInputs:
    """Tell the producer what it may not read; hold it to that when it returns.

    A producer exception can contain a cell or path, even in its context.
    """
    code = "FIT_INPUT"
    try:
        inputs = candidates(undeclared)
        if not undeclared & _handed_families(inputs) and _true_matches(inputs):
            return inputs
        code = "FIT_SPEC_MISSING"
    except Exception:
        pass
    raise fit.CalibrationFitError(code)


def evaluate_fidelity(
    root: Path,
    frozen: FrozenFidelity,
    candidates: Callable[[frozenset[str]], fit.FitInputs],
    destination: Path,
    *,
    grant: SandboxGrant | None,
    needed_mounts: frozenset[str],
    needed_role: str,
) -> fit.FitSummary:
    _verify_fidelity(root, frozen)
    require_grant(grant, needed_mounts=needed_mounts, needed_role=needed_role)
    # No callback or candidate numerator is touched until both specifications
    # and the caller's grant have been checked. A grant alone is not a launcher.
    # The producer is told which families have no written declaration.
    inputs = _read_candidates(candidates, undeclared_families(frozen.plan))
    _verify_fidelity(root, frozen)
    summary = fit.evaluate_fit(
        frozen.plan,
        inputs,
        grant=grant,
        needed_mounts=needed_mounts,
        needed_role=needed_role,
    )
    write_fit_report(destination, summary)
    write_fidelity_report(destination.with_suffix(".fidelity.json"), summary)
    write_new_file(
        destination.with_suffix(".proof.txt"), proof_page(summary).encode("utf-8")
    )
    _require_exact_checks(summary)
    return summary


def _require_exact_checks(summary: fit.FitSummary) -> None:
    if any(row.check_id in EXACT_CHECKS and not row.passed for row in summary.checks):
        raise fit.CalibrationFitError("FIT_EXACT_MISMATCH")


def require_fidelity_acceptance(summary: fit.FitSummary) -> None:
    failure = None
    try:
        fit.require_fit_acceptance(summary)
    except fit.CalibrationFitError as error:
        failure = error
    # The joined stack cannot produce the full H4 assignment result or the H5
    # nominated-review record. Even a complete fit report cannot close them.
    raise FidelityError("SCORECARD_REQUIRED_CHECK_MISSING") from failure


def proof_page(summary: object) -> str:
    """Application-owned projection; never interpolate a target or raw object."""
    document = report_document(summary)
    lines = ["Custodian calibration fit"]
    lines.extend(
        f"{r['check_id']}: {'pass' if r['passed'] else 'fail'} ({r['tolerance_ref']})"
        for r in document["checks"]
    )
    lines.extend(f"{r['check_id']}: gap ({r['gap_reason']})" for r in document["gaps"])
    lines.extend(
        (
            "H4: gap (H4_ASSIGNMENT_MISSING; plausibility only)",
            "H5: gap (H5_REVIEW_NOT_RECORDED)",
            "F17: withdrawn (decision0022)",
            "F18: withdrawn (decision0022)",
            "H6: withdrawn (decision0022)",
        )
    )
    return "\n".join(lines) + "\n"


@dataclass(frozen=True, repr=False)
class H4Evidence:
    slow_distance: Fraction
    fast_distance: Fraction
    published_ratio: Fraction
    assignment_sha256: str
    conversion_sha256: str
    source_id: str
    source_sha256: str
    road_classes: tuple[str, ...]
    duration_minutes: Fraction
    parameters_fixed: bool
    calibrated_to_comparison: bool
    source: PublicAnchor | None = None


@dataclass(frozen=True, slots=True, repr=False)
class ScoreRow:
    check_id: str
    role: str
    source_id: str
    source_sha256: str
    tolerance_ref: str
    passed: bool
    counts_toward_claim: bool
    target: Fraction
    result: Fraction
    source: PublicAnchor | None = None


def _verify_source(source: PublicAnchor) -> None:
    source.verify()
    if not source.payload:
        raise ManifestError("MANIFEST_SOURCE_CHAIN")


def h4_comparison(evidence: H4Evidence) -> ScoreRow:
    if type(evidence) is not H4Evidence:
        raise FidelityError("H4_INPUT")
    if not valid_hash(evidence.assignment_sha256):
        raise FidelityError("H4_ASSIGNMENT_MISSING")
    if not valid_hash(evidence.conversion_sha256):
        raise FidelityError("H4_CONVERSION_MISSING")
    if type(evidence.source) is not PublicAnchor:
        raise FidelityError("H4_INPUT")
    _verify_source(evidence.source)
    if (
        any(
            type(v) is not Fraction
            for v in (
                evidence.slow_distance,
                evidence.fast_distance,
                evidence.published_ratio,
                evidence.duration_minutes,
            )
        )
        or not 0 < evidence.slow_distance <= evidence.fast_distance
        or not 0 < evidence.published_ratio <= 1
        or not valid_hash(evidence.source_sha256)
        or evidence.source_id != "S34"
        or evidence.source.source_id != evidence.source_id
        or evidence.source.sha256 != evidence.source_sha256
        or evidence.road_classes
        not in (("motorway", "primary"), ("primary", "motorway"))
        or evidence.duration_minutes != Fraction("15")
        or evidence.parameters_fixed is not True
        or evidence.calibrated_to_comparison is not False
    ):
        raise FidelityError("H4_INPUT")
    ratio = evidence.slow_distance / evidence.fast_distance
    return ScoreRow(
        "H4",
        "plausibility",
        evidence.source_id,
        evidence.source_sha256,
        "document05.section16.H4",
        abs(ratio - evidence.published_ratio) <= Fraction("0.10"),
        False,
        evidence.published_ratio,
        ratio,
        evidence.source,
    )


def scorecard(
    rows: tuple[ScoreRow, ...],
    *,
    calibration_sources: frozenset[str] = frozenset(),
) -> dict[str, tuple[ScoreRow, ...]]:
    """A closed role registry prevents H4 or reused anchors becoming hold-outs."""
    roles = {
        "F19": "calibration",
        "F20": "calibration",
        "F21": "calibration",
        "H1": "hold_out",
        "H2": "hold_out",
        "H3": "hold_out",
        "H4": "plausibility",
        "X1": "cross_check",
    }
    result: dict[str, tuple[ScoreRow, ...]] = {
        k: () for k in ("calibration", "hold_out", "cross_check", "plausibility")
    }
    seen: set[str] = set()
    used = set(calibration_sources) | {
        r.source_id for r in rows if type(r) is ScoreRow and r.role == "calibration"
    }
    for row in rows:
        if (
            type(row) is not ScoreRow
            or row.check_id in seen
            or row.role != roles.get(row.check_id)
            or row.counts_toward_claim is not (row.role == "hold_out")
            or type(row.passed) is not bool
            or not valid_hash(row.source_sha256)
            or type(row.source) is not PublicAnchor
            or row.source.source_id != row.source_id
            or row.source.sha256 != row.source_sha256
        ):
            raise FidelityError("SCORECARD_ROLE")
        seen.add(row.check_id)
        _verify_source(row.source)
        if row.check_id == "H4" and (
            row.source_id != "S34"
            or row.tolerance_ref != "document05.section16.H4"
            or type(row.target) is not Fraction
            or type(row.result) is not Fraction
            or not 0 < row.target <= 1
            or not 0 < row.result <= 1
            or row.passed != (abs(row.result - row.target) <= Fraction("0.10"))
        ):
            raise FidelityError("SCORECARD_ROLE")
        if row.role != "calibration" and row.source_id in used:
            raise FidelityError("SCORECARD_CIRCULAR_SOURCE")
        result[row.role] = (*result[row.role], row)
    return result


def fidelity_document(summary: object, h4: ScoreRow | None = None) -> dict[str, object]:
    """Complete machine projection with missing checks explicitly retained.

    H5 requires the owner's nominated reviewers' recorded review. No Boolean
    argument can turn that missing review into a pass here.
    """
    fit_document = report_document(summary)
    rows = {r["check_id"]: r for kind in ("checks", "gaps") for r in fit_document[kind]}
    h4_rows = scorecard((h4,)) if h4 is not None else scorecard(())
    sections: dict[str, object] = {
        "calibration": [rows[key] for key in ("F19", "F20", "F21")],
        "hold_out": [rows[key] for key in ("H1", "H2", "H3")]
        + [{"check_id": "H5", "gap_reason": "H5_REVIEW_NOT_RECORDED"}],
        "cross_check": [rows["X1"]],
        "plausibility": [
            {
                "check_id": "H4",
                "gap_reason": "H4_ASSIGNMENT_MISSING",
                "counts_toward_claim": False,
            }
        ],
        "not_measured": [
            {
                "check_id": "ROAD_COUNT",
                "gap_reason": "NO_PUBLIC_ROAD_COUNT_HELD",
                "counts_toward_claim": False,
            }
        ],
        "withdrawn": ["F17", "F18", "H6"],
    }
    if h4_rows["plausibility"]:
        row = h4_rows["plausibility"][0]
        assert row.source is not None
        sections["plausibility"] = [
            {
                "check_id": row.check_id,
                "tolerance_ref": row.tolerance_ref,
                "passed": row.passed,
                "target": str(row.target),
                "result": str(row.result),
                "counts_toward_claim": False,
                "source": {
                    key: getattr(row.source, key)
                    for key in (
                        "source_id",
                        "publisher",
                        "dataset",
                        "url",
                        "licence",
                        "retrieved_on",
                        "sha256",
                    )
                },
            }
        ]
    return {"fit": fit_document, "scorecard": sections}


def write_fidelity_report(
    destination: Path, summary: object, h4: ScoreRow | None = None
) -> None:
    document = fidelity_document(summary, h4)
    write_new_file(destination, canonical(document) + b"\n")
