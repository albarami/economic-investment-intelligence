"""Reviewed coverage policy, never occupation keywords (SYN-14, decision 0051)."""

from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, field

from eii_custodian.worldgen.employment.constants import (
    PAY_LARGE_MIN,
    PAY_MEDIUM_MIN,
    PAY_SMALL_MIN,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.intake import at_door, exact

MARKERS = {
    "origin": "synthetic",
    "generator_name": "worldgen.wages",
    "generator_version": "a2.v1",
}


@dataclass(frozen=True, repr=False)
class Employer:
    establishment_id: str
    activity: str
    section: str


@dataclass(frozen=True, repr=False)
class CoveragePolicy:
    reviewed: bool
    activity_excluded: Mapping[str, bool]
    job_excluded: Mapping[str, bool]
    employer_excluded: Mapping[str, bool] = field(default_factory=dict)


def employer_map(employers: Sequence[Employer]) -> dict[str, Employer]:
    given = at_door(lambda: own_rows(employers, _employer), "PAY_CELL_MAPPING")
    result = {e.establishment_id: e for e in given}
    if len(result) != len(given) or any(not e.activity or not e.section for e in given):
        raise WorldRefusal("PAY_CELL_MAPPING")
    return result


def _employer(handed: Employer) -> Employer:
    """One company as plain texts, each of its fields read once."""
    return Employer(
        exact(handed.establishment_id, str),
        exact(handed.activity, str),
        exact(handed.section, str),
    )


def classify_coverage(
    stock: Sequence[Mapping[str, str]],
    employers: Sequence[Employer],
    policy: CoveragePolicy | None,
) -> tuple[dict[str, str], ...]:
    if policy is None:
        raise WorldRefusal("COVERAGE_POLICY_MISSING")
    if at_door(lambda: policy.reviewed, "COVERAGE_POLICY_MISSING") is not True:
        raise WorldRefusal("COVERAGE_POLICY_MISSING")
    mapping = employer_map(employers)
    activities = at_door(
        lambda: own_entries(policy.activity_excluded, _as_given),
        "COVERAGE_POLICY_MISSING",
    )
    persons = at_door(
        lambda: own_entries(policy.job_excluded, _as_given), "COVERAGE_JOB_UNRESOLVED"
    )
    employer_flags = at_door(
        lambda: own_entries(policy.employer_excluded, _flag),
        "COVERAGE_EMPLOYER_UNRESOLVED",
    )
    jobs = at_door(lambda: sorted(own_rows(stock, _job)), "PAY_CELL_MAPPING")
    output = []
    for person, establishment, sector in jobs:
        if sector != "private":
            raise WorldRefusal("non_private_sector")
        employer = mapping.get(establishment)
        if employer is None:
            raise WorldRefusal("PAY_CELL_MAPPING")
        excluded_activity = activities.get(employer.section)
        if type(excluded_activity) is not bool:
            raise WorldRefusal("COVERAGE_POLICY_MISSING")
        excluded_job = persons.get(person)
        if type(excluded_job) is not bool:
            raise WorldRefusal("COVERAGE_JOB_UNRESOLVED")
        excluded_employer = False
        if employer_flags:
            found = employer_flags.get(establishment)
            if found is not True and found is not False:
                raise WorldRefusal("COVERAGE_EMPLOYER_UNRESOLVED")
            excluded_employer = found
        output.append(
            dict(
                person_id=person,
                establishment_id=establishment,
                coverage_class="not_measured"
                if excluded_activity or excluded_employer or excluded_job
                else "covered_private",
                **MARKERS,
            )
        )
    return tuple(output)


def _job(row: Mapping[str, str]) -> tuple[str, str, str]:
    """One stock row as plain texts, read once: sorted, judged and written alike."""
    return (
        exact(row["person_id"], str),
        exact(row["establishment_id"], str),
        exact(row["employer_sector"], str),
    )


def own_rows[V, R](handed: Collection[V], read: Callable[[V], R]) -> list[R]:
    """Each row becomes plain values before the next one is asked for.

    As many rows must come as were told before the first one: a row that is kept back
    is no row that may be passed over. A list, never map(): a row that raises
    StopIteration would end a map() early. Call it inside at_door.
    """
    told = len(handed)
    rows = [read(row) for row in handed]
    if len(rows) != told:
        raise ValueError
    return rows


def own_entries[V, R](handed: Mapping[str, V], read: Callable[[V], R]) -> dict[str, R]:
    """Each entry becomes plain values before the next one is asked for.

    So nothing that a later entry does can change an earlier one, and no name of
    another kind is ever compared. As many must come as were told before the first
    one: answers that are kept back are not the same as none. Call it inside at_door.
    """
    if not isinstance(handed, Mapping):
        raise TypeError
    told = len(handed)
    result: dict[str, R] = {}
    for key, value in handed.items():
        name = exact(key, str)
        if name in result:
            raise ValueError
        result[name] = read(value)
    if len(result) != told:
        raise ValueError
    return result


def _as_given(value: bool) -> bool:
    """Judged where a job needs it: an answer that no job needs refuses nothing."""
    return value


def _flag(value: bool) -> bool:
    return exact(value, bool)


def spread_memberships(
    stock: Sequence[Mapping[str, str]],
    employers: Sequence[Employer],
) -> dict[str, tuple[str, str, str]]:
    mapping = employer_map(employers)
    jobs = at_door(lambda: own_rows(stock, _member), "PAY_CELL_MAPPING")
    # Employees per establishment, counted over the complete December stock.
    counts = Counter(establishment for _person, establishment, _group in jobs)
    result = {}
    for person, establishment, group in jobs:
        employer = mapping.get(establishment)
        if employer is None:
            raise WorldRefusal("PAY_CELL_MAPPING")
        count = counts[establishment]
        band = (
            "micro"
            if count < PAY_SMALL_MIN
            else "small"
            if count < PAY_MEDIUM_MIN
            else "medium"
            if count < PAY_LARGE_MIN
            else "large"
        )
        result[person] = (group, employer.activity, band)
    return result


def _member(row: Mapping[str, str]) -> tuple[str, str, str]:
    """One stock row as plain texts, read once: counted and placed alike."""
    return (
        exact(row["person_id"], str),
        exact(row["establishment_id"], str),
        exact(row["occupation_group"], str),
    )
