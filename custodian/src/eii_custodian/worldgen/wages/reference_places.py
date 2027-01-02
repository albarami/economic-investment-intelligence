"""The December pay reference when some jobs stand outside the wage record.

Proposed decision 0341. Nothing calls this module: the world run keeps
`reference.build_reference`, which refuses `PAY_CALIBRATION_POPULATION`.

The salary targets speak of every December job. So the unchanged calculation of
`reference` runs over every job, in memory, and its own check proves every target
over all of them. Then only the rows of the covered jobs go out. The amount of an
excluded job is written nowhere and is not given to another job.

The cover rule, the companies and the admitted means are read once, at the door.
What is judged, hashed, guarded and calculated afterwards is that one reading. The
other inputs go to the unchanged calculation as they are handed: the one reviewed
caller is the program that builds them, and they name no job beside the stock.
"""

from __future__ import annotations

import hashlib
import tempfile
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any, cast

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.stock import StockResult, read_december_stock
from eii_custodian.worldgen.intake import at_door, exact
from eii_custodian.worldgen.wages import reference
from eii_custodian.worldgen.wages.coverage import (
    MARKERS,
    CoveragePolicy,
    classify_coverage,
    employer_map,
    own_entries,
    own_rows,
)
from eii_custodian.worldgen.wages.levels import MeanAdmission
from eii_custodian.worldgen.wages.reference import PayResult

COVERED = "covered_private"
METADATA = "pay_reference.json"
COVERAGE_TABLE, REFERENCE_TABLE = reference.TABLES
# The words that this module, the calculation and the reader of the stock refuse
# with. Any other text of a refusal may hold a value, so it leaves as PAY_INPUT. So do
# the words of the stock about the one field that no step of the pay may name.
CLOSED = frozenset(
    {
        "COVERAGE_EMPLOYER_UNRESOLVED",
        "COVERAGE_JOB_UNRESOLVED",
        "COVERAGE_POLICY_MISSING",
        "PAY_CALIBRATION_POPULATION",
        "PAY_CELL_MAPPING",
        "PAY_COVERAGE",
        "PAY_DECLARATION_INVALID",
        "PAY_DECLARATION_REQUIRED",
        "PAY_DECLARED_FORMAT",
        "PAY_DESTINATION",
        "PAY_FIT_SPEC_MISSING",
        "PAY_FLOOR",
        "PAY_INPUT",
        "PAY_INPUT_HASH",
        "PAY_KEYS",
        "PAY_MANIFEST",
        "PAY_MEAN_COMPATIBILITY",
        "PAY_MEAN_INVALID",
        "PAY_MEAN_PRIORITY",
        "PAY_MEDIAN",
        "PAY_MEMBERS",
        "PAY_ORDER",
        "PAY_OUTPUT_HASH",
        "PAY_PERIOD",
        "PAY_REFERENCE_DOMAIN",
        "PAY_SCHEMA",
        "PAY_SPREAD_INVALID",
        "PAY_SPREAD_UNAVAILABLE",
        "duplicate_person",
        "identifier_form",
        "ineligible_employer",
        "invalid_continuation",
        "non_private_sector",
        "registration_other_company",
        "registration_unknown",
        "salary_persons",
        "seam_hash",
        "seam_input",
        "seam_members",
        "seam_order",
        "seam_record",
        "seam_schema",
        "seam_version",
        "stock_schema",
        "stock_value",
        "worksite_basis",
    }
)
_Rows = tuple[dict[str, str], ...]


def build_covered_reference(
    *, destination: Path, seed: str, **inputs: Any
) -> PayResult:
    """Write the three files of the December reference, or nothing."""
    return _closed(lambda: _written(destination, seed, inputs))


def read_covered_reference(folder: Path, *, seed: str, **inputs: Any) -> PayResult:
    """Draw the whole calibration again and hold every byte of the files to it.

    The files hold no amount of an excluded job. So they alone cannot prove the
    targets, and the seed of the build is needed.
    """
    return _closed(lambda: _held(folder, seed, inputs))


def _closed[T](step: Callable[[], T]) -> T:
    """Run one step; what goes wrong leaves as its code, with no value and no context.

    A handed input can raise a refusal of its own with any text in it, so a word
    goes on only when it is one of ours. Nothing else is turned into text. What
    stops the program stays a stop, as a new one that says nothing.
    """
    told: BaseException
    try:
        return step()
    except WorldRefusal as refusal:
        told = WorldRefusal(_word(refusal))
    except KeyboardInterrupt:
        told = KeyboardInterrupt()
    except SystemExit:
        told = SystemExit(1)
    except BaseException:
        told = WorldRefusal("PAY_INPUT")
    # Raised outside the handler, so the error behind it is not taken along. An
    # error that the caller is handling would be, and it may name a person too.
    try:
        raise told
    except BaseException:
        told.__context__ = told.__cause__ = None
        raise


def _word(refusal: WorldRefusal) -> str:
    if type(refusal) is WorldRefusal and len(refusal.args) == 1:
        (said,) = refusal.args
        if type(said) is str and said in CLOSED:
            return said
    return "PAY_INPUT"


def _written(destination: Path, seed: str, inputs: Mapping[str, Any]) -> PayResult:
    _require_apart(destination, inputs["stock_folder"])
    result, files = _drawn(seed, inputs)
    with tempfile.TemporaryDirectory(
        prefix="pay-stage-", dir=destination.parent
    ) as temporary:
        stage = Path(temporary) / "bundle"
        stage.mkdir()
        for name, data in files.items():
            (stage / name).write_bytes(data)
        _require_same(stage, files)
        if destination.exists():
            raise WorldRefusal("PAY_DESTINATION")
        stage.rename(destination)
    return result


def _held(folder: Path, seed: str, inputs: Mapping[str, Any]) -> PayResult:
    result, files = _drawn(seed, inputs)
    _require_same(folder, files)
    return result


def _drawn(seed: str, inputs: Mapping[str, Any]) -> tuple[PayResult, dict[str, bytes]]:
    policy = _policy(inputs["policy"])
    employers = tuple(employer_map(inputs["employers"]).values())
    admissions = tuple(
        at_door(lambda: own_rows(inputs["mean_admissions"], _admission), "PAY_INPUT")
    )
    # A caller may hand the reader of the stock with more terms bound than the pay
    # may name. The calculation is given the same one. The plain one refuses a file
    # that needs them.
    found = inputs.get("read_stock", read_december_stock)(
        inputs["stock_folder"],
        inputs["register_keys"],
        input_record=inputs["input_record"],
    )
    if type(found) is not StockResult:
        raise WorldRefusal("PAY_INPUT")
    stock = found.stock
    # The reviewed policy answers for every job first: an open answer refuses here.
    coverage = classify_coverage(stock, employers, policy)
    every_job = CoveragePolicy(
        True,
        {employer.section: False for employer in employers},
        {row["person_id"]: False for row in stock},
    )
    taken = {"employers": employers, "mean_admissions": admissions, "policy": every_job}
    context = reference._prepare(**{**inputs, **taken})
    # The calculation reads the stock files itself: it must have read the same jobs.
    if [_key(row) for row in context.coverage] != [
        _key(row) for row in coverage
    ] or classify_coverage(context.stock.stock, employers, policy) != coverage:
        raise WorldRefusal("PAY_CALIBRATION_POPULATION")
    _require_one_mean_population(context, coverage)
    positions = reference._candidate(context, seed)
    whole, _files = _bundle(context.coverage, positions, context.hashes, context.stock)
    reference._validate(whole, context)
    hashes = {**context.hashes, "policy": reference._digest(policy)}
    result, files = _bundle(coverage, _paid(positions, coverage), hashes, context.stock)
    _require_covered_alone(result)
    return result, files


def _policy(handed: CoveragePolicy | None) -> CoveragePolicy:
    """The reviewed answers as plain values, each of them read once."""
    if handed is None:
        raise WorldRefusal("COVERAGE_POLICY_MISSING")
    return CoveragePolicy(
        at_door(lambda: exact(handed.reviewed, bool), "COVERAGE_POLICY_MISSING"),
        at_door(
            lambda: own_entries(handed.activity_excluded, _answer),
            "COVERAGE_POLICY_MISSING",
        ),
        at_door(
            lambda: own_entries(handed.job_excluded, _answer),
            "COVERAGE_JOB_UNRESOLVED",
        ),
        at_door(
            lambda: own_entries(handed.employer_excluded, _answer),
            "COVERAGE_EMPLOYER_UNRESOLVED",
        ),
    )


def _answer(value: bool | None) -> bool:
    """An open answer stays open: the cover rule judges it where a job needs it."""
    return cast("bool", None if value is None else exact(value, bool))


def _admission(handed: MeanAdmission) -> MeanAdmission:
    """One admitted mean as plain values, each of its fields read once."""
    return MeanAdmission(
        exact(handed.source_id, str),
        exact(handed.category, str),
        exact(handed.basis, str),
        exact(handed.population, str),
        exact(handed.period, str),
        exact(handed.dimension, str),
        tuple(exact(member, str) for member in exact(handed.members, tuple)),
        exact(handed.confirmed, bool),
    )


def _paid(positions: _Rows, coverage: _Rows) -> _Rows:
    covered = {_key(row) for row in coverage if row["coverage_class"] == COVERED}
    return tuple(row for row in positions if _key(row) in covered)


def _key(row: Mapping[str, str]) -> tuple[str, str]:
    return row["person_id"], row["establishment_id"]


def _bundle(
    coverage: _Rows,
    rows: _Rows,
    input_hashes: dict[str, str],
    stock: StockResult,
) -> tuple[PayResult, dict[str, bytes]]:
    files = {
        COVERAGE_TABLE: reference._csv(coverage, reference.COVERAGE),
        REFERENCE_TABLE: reference._csv(rows, reference.REFERENCE),
    }
    metadata = dict(
        version="a2.v1",
        reference_month=stock.sidecar["month"],
        input_hashes=input_hashes,
        streams=reference.STREAMS,
        output_hashes={
            "coverage": hashlib.sha256(files[COVERAGE_TABLE]).hexdigest(),
            "reference": hashlib.sha256(files[REFERENCE_TABLE]).hexdigest(),
        },
        checks=reference.CHECKS,
        **MARKERS,
    )
    files[METADATA] = reference._canonical(metadata)
    return PayResult(coverage, rows, metadata), files


def _require_one_mean_population(context: reference._Context, coverage: _Rows) -> None:
    """A published mean speaks of covered jobs. No excluded job may enter its group.

    Judged on the very groups and means that the calculation is about to use.
    """
    covered = {row["person_id"] for row in coverage if row["coverage_class"] == COVERED}
    for admission in context.admissions:
        dimension = 1 if admission.dimension == "activity" else 0
        if any(
            group[dimension] in admission.members and person not in covered
            for person, group in context.memberships.items()
        ):
            raise WorldRefusal("PAY_CALIBRATION_POPULATION")


def _require_covered_alone(result: PayResult) -> None:
    """Hold the rows that go out to the coverage that goes out with them."""
    covered = [_key(r) for r in result.coverage if r["coverage_class"] == COVERED]
    if [_key(row) for row in result.reference] != covered:
        raise WorldRefusal("PAY_KEYS")


def _require_apart(destination: Path, stock_folder: Path) -> None:
    stock, resolved = stock_folder.resolve(), destination.resolve()
    if (
        resolved == stock
        or stock in resolved.parents
        or resolved in stock.parents
        or destination.exists()
        or destination.is_symlink()
    ):
        raise WorldRefusal("PAY_DESTINATION")


def _require_same(folder: Path, files: Mapping[str, bytes]) -> None:
    if {path.name for path in folder.iterdir()} != set(files):
        raise WorldRefusal("PAY_MEMBERS")
    if any((folder / name).read_bytes() != data for name, data in files.items()):
        raise WorldRefusal("PAY_OUTPUT_HASH")
