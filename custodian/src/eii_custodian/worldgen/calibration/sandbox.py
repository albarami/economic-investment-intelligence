"""Fail closed unless the caller supplies the sandbox grant. No default role."""

from __future__ import annotations

from dataclasses import dataclass

from eii_custodian.worldgen.calibration.values import CalibrationError, _hidden


@dataclass(frozen=True, slots=True, repr=False)
class SandboxGrant:
    """Mounts and reader role the caller actually holds."""

    mounts: frozenset[str]
    role: str

    def __repr__(self) -> str:
        return _hidden("SandboxGrant")

    def __str__(self) -> str:
        return _hidden("SandboxGrant")


def require_grant(
    grant: SandboxGrant | None,
    *,
    needed_mounts: frozenset[str],
    needed_role: str,
) -> None:
    """Refuse before any calibration file is opened.

    The needed mounts and role are supplied by the caller. An empty role, an
    empty mount set, a missing grant, or any mismatch refuses. There is no
    built-in role and no direct-read path.
    """
    if (
        grant is None
        or not needed_role
        or not needed_mounts
        or grant.role != needed_role
        or not needed_mounts <= grant.mounts
    ):
        raise CalibrationError("sandbox_refused")
