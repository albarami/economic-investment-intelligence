"""Reviewed coverage policy, never occupation keywords (SYN-14, decision 0051)."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from eii_custodian.worldgen.employment.constants import (
    PAY_LARGE_MIN,
    PAY_MEDIUM_MIN,
    PAY_SMALL_MIN,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal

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


def employer_map(employers: Sequence[Employer]) -> dict[str, Employer]:
    result = {e.establishment_id: e for e in employers}
    if len(result) != len(employers) or any(
        not e.activity or not e.section for e in employers
    ):
        raise WorldRefusal("PAY_CELL_MAPPING")
    return result


def classify_coverage(
    stock: Sequence[Mapping[str, str]],
    employers: Sequence[Employer],
    policy: CoveragePolicy | None,
) -> tuple[dict[str, str], ...]:
    if policy is None or policy.reviewed is not True:
        raise WorldRefusal("COVERAGE_POLICY_MISSING")
    mapping = employer_map(employers)
    output = []
    for row in sorted(stock, key=lambda r: (r["person_id"], r["establishment_id"])):
        if row["employer_sector"] != "private":
            raise WorldRefusal("non_private_sector")
        employer = mapping.get(row["establishment_id"])
        if employer is None:
            raise WorldRefusal("PAY_CELL_MAPPING")
        excluded_activity = policy.activity_excluded.get(employer.section)
        if type(excluded_activity) is not bool:
            raise WorldRefusal("COVERAGE_POLICY_MISSING")
        excluded_job = policy.job_excluded.get(row["person_id"])
        if type(excluded_job) is not bool:
            raise WorldRefusal("COVERAGE_JOB_UNRESOLVED")
        output.append(
            dict(
                person_id=row["person_id"],
                establishment_id=row["establishment_id"],
                coverage_class="not_measured"
                if excluded_activity or excluded_job
                else "covered_private",
                **MARKERS,
            )
        )
    return tuple(output)


def spread_memberships(
    stock: Sequence[Mapping[str, str]],
    employers: Sequence[Employer],
) -> dict[str, tuple[str, str, str]]:
    mapping = employer_map(employers)
    # Employees per establishment, counted over the complete December stock.
    counts = Counter(row["establishment_id"] for row in stock)
    result = {}
    for row in stock:
        employer = mapping.get(row["establishment_id"])
        if employer is None:
            raise WorldRefusal("PAY_CELL_MAPPING")
        count = counts[row["establishment_id"]]
        band = (
            "micro"
            if count < PAY_SMALL_MIN
            else "small"
            if count < PAY_MEDIUM_MIN
            else "medium"
            if count < PAY_LARGE_MIN
            else "large"
        )
        result[row["person_id"]] = (row["occupation_group"], employer.activity, band)
    return result
