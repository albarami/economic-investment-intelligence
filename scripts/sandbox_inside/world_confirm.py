"""Confirm calibration inside the world sandbox, before any draw or write."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "core/src"),
    str(ROOT / "custodian/src"),
    str(Path(__file__).parent),
]

import world_channel  # noqa: E402

from eii_custodian.worldgen.calibration.declared import read_declaration  # noqa: E402
from eii_custodian.worldgen.calibration.further import load_further  # noqa: E402
from eii_custodian.worldgen.calibration.groups import confirm_groups  # noqa: E402
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant  # noqa: E402
from eii_custodian.worldgen.calibration.table import load_table  # noqa: E402
from eii_custodian.worldgen.calibration.values import CalibrationError, DeclaredFormat  # noqa: E402
from eii_custodian.worldgen.employment.constants import GROUP_FIT_MAX_TOLERANCE  # noqa: E402
from eii_custodian.worldgen.isic import load_isic  # noqa: E402

CALIBRATION = Path("/calibration")
PUBLIC = Path("/world-public")
WORDS = PUBLIC / "worker_groups.csv"
CLASSIFICATION = PUBLIC / "isic_rev4.toml"
ROLE = "build-world"
CLOSED_CODES = frozenset(
    {
        "missing_declared_format",
        "missing_sha256",
        "missing_metadata",
        "declared_format_shape",
        "declared_format_minimum",
        "declared_format_unit",
        "digest",
        "readable",
        "columns_known",
        "columns_present",
        "no_identifying_column",
        "rows_complete",
        "whole_numbers",
        "amounts",
        "minimums",
        "codes",
        "one_row_per_cell",
        "pooled_band_requires_pooled_activity",
        "workforce_no_payroll",
        "overlapping_cells",
        "salary_rounding",
        "missing_classification",
        "shares",
        "missing_further_entry",
        "undeclared_table",
        "sandbox_refused",
        "unmapped_category",
        "MISSING_TOLERANCE",
        "FIT_OUT_OF_TOLERANCE",
        "mismatched_period",
        "mismatched_population",
        "unsupported_coverage",
        "step_failed",
    }
)


def observed_grant(declared: DeclaredFormat) -> tuple[SandboxGrant, frozenset[str]]:
    """Compare actual directory entries with the closed roles before table opens."""
    private = frozenset(CALIBRATION.iterdir())
    public = frozenset(PUBLIC.iterdir())
    expected = {
        CALIBRATION / name
        for name in ("declared_format.json", "companies.csv", "workforce.csv")
    }
    expected.update(
        CALIBRATION / (item.role + ".csv")
        for item in declared.further
        if item.role != "gender_mix"
    )
    gender = CALIBRATION / "gender_mix.csv"
    if (
        any(item.role == "gender_mix" for item in declared.further)
        and gender in private
    ):
        expected.add(gender)
    if private != expected or public != {WORDS, CLASSIFICATION}:
        raise CalibrationError("sandbox_refused")
    observed = private | public
    if any(path.is_symlink() or not path.is_file() for path in observed):
        raise CalibrationError("sandbox_refused")
    mounts = frozenset(str(path) for path in observed)
    needed = frozenset(str(path) for path in expected | {WORDS, CLASSIFICATION})
    return SandboxGrant(mounts, ROLE), needed


def confirm() -> None:
    """Read handed members at fixed places and use the existing strict readers."""
    try:
        raw = world_channel.declaration(world_channel.handed_digest())
    except ValueError:
        raise CalibrationError("digest") from None
    declared = read_declaration(raw)
    grant, needed = observed_grant(declared)
    classification = load_isic(CLASSIFICATION)
    first = load_table(
        (CALIBRATION / "companies.csv").read_bytes(),
        (CALIBRATION / "workforce.csv").read_bytes(),
        raw,
        classification,
    )
    tables = {
        item.role: (CALIBRATION / (item.role + ".csv")).read_bytes()
        for item in declared.further
        if str(CALIBRATION / (item.role + ".csv")) in grant.mounts
    }
    nationality = next(
        (item for item in declared.further if item.role == "nationality_mix"), None
    )
    if nationality is None:
        raise CalibrationError("missing_further_entry")
    further = load_further(
        tables, declared, classification, grant, needed_mounts=needed, needed_role=ROLE
    )
    confirm_groups(
        further.nationality,
        first,
        raw,
        WORDS.read_bytes(),
        GROUP_FIT_MAX_TOLERANCE,
        grant,
        period=nationality.period or "",
        population=nationality.population or "",
        needed_mounts=needed,
        needed_role=ROLE,
    )


def main() -> None:
    """Only a closed code leaves the sandbox, including on unexpected errors."""
    code = "step_failed"
    try:
        confirm()
        code = "passed"
    except CalibrationError as error:
        if (
            len(error.args) == 1
            and type(error.args[0]) is str
            and error.args[0] in CLOSED_CODES
        ):
            code = error.args[0]
    except Exception:
        pass
    world_channel.answer(code.encode("ascii"))


if __name__ == "__main__":
    main()
