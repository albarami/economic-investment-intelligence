"""The closed public assembly profile (proposed decision 0126).

``full`` (the default) is the assembly as it was. ``first-release`` may omit
the closed units below and nothing else; each omission is a ``NO_DATA`` record
with its own closed reason and the coverage key ``not_measured`` that the
product renders as "Not measured" (document 03, DAT-95). The profile is chosen
once, before any stage runs; a unit is never deferred by catching its refusal.
Only ``full`` can pass the S2 gate.
"""

from __future__ import annotations

from collections.abc import Mapping
from enum import StrEnum

from .assembly_error import AssemblyError

SETTING = "EII_PUBLIC_ASSEMBLY_PROFILE"
COVERAGE = "not_measured"


class Profile(StrEnum):
    FULL = "full"
    FIRST_RELEASE = "first-release"


# Unit -> the registry keys it omits. Conditional units are chosen by
# ``Production.run`` from the state before the first stage; see ``plan``.
UNITS: Mapping[str, tuple[str, ...]] = {
    "register_tables": ("biz_register", "fc_register/file"),
    "busyness": ("busy_besttime",),
    "fsq": ("places_fsq", "places_fsq/copy"),
    "industry_additions": (
        "est_size_act/number-of-establishments-and-employees-by-size-of-"
        "establishment-and-main-economic-activity-social-and-personal-services-"
        "two-digits",
    ),
    "pub71": (),
    "method_pins": (),
}
ALWAYS = frozenset({"register_tables", "busyness", "fsq"})
OMITTABLE: Mapping[Profile, frozenset[str]] = {
    Profile.FULL: frozenset(),
    Profile.FIRST_RELEASE: frozenset(UNITS),
}
# Confirmation task -> the unit whose omission is its exact NO_DATA form.
TASK_UNITS: Mapping[str, str] = {"S2-T09": "method_pins", "S2-T15": "fsq"}
PUB71 = "PUB-71"


def parse(value: object) -> Profile:
    """Accept exactly one of the two closed values; anything else refuses."""
    if type(value) is not str and not isinstance(value, Profile):
        raise AssemblyError("assembly_profile_invalid")
    try:
        return Profile(value)
    except ValueError:
        raise AssemblyError("assembly_profile_invalid") from None


def read(environ: Mapping[str, str]) -> Profile:
    """The setting, read once; unset selects ``full``."""
    return parse(environ.get(SETTING, Profile.FULL.value))


def reason(unit: str) -> str:
    if unit not in UNITS:
        raise AssemblyError("assembly_profile_invalid")
    return unit + "_deferred_first_release"


def absence(unit: str) -> dict[str, str]:
    return {"state": "NO_DATA", "reason": reason(unit), "coverage": COVERAGE}


def plan(
    profile: Profile,
    *,
    pub71_expected: bool,
    pins_pending: bool,
    social_unconfirmed: bool = False,
) -> frozenset[str]:
    """The omitted units of one run, fixed before the first stage runs."""
    if profile is Profile.FULL:
        return frozenset()
    units = set(ALWAYS)
    if not pub71_expected:
        units.add("pub71")
    if pins_pending:
        units.add("method_pins")
    if social_unconfirmed:
        units.add("industry_additions")
    return frozenset(units)


def scope(profile: Profile, omitted: frozenset[str]) -> dict[str, object]:
    """The release-scope record of the audit and the gate report."""
    return {
        "profile": profile.value,
        "omitted": [{"unit": unit, **absence(unit)} for unit in sorted(omitted)],
    }


def fetch_omitted(profile: Profile) -> frozenset[str]:
    """Registry keys never acquired under ``profile`` (the unconditional units)."""
    if profile is Profile.FULL:
        return frozenset()
    return frozenset(key for unit in ALWAYS for key in UNITS[unit])


def source_units(omitted: frozenset[str]) -> dict[str, str]:
    """Registry key -> omitted unit, for the completeness check."""
    return {key: unit for unit in sorted(omitted) for key in UNITS[unit]}
