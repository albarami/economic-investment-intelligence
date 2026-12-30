"""The companies of each month, from the companies' own months alone.

The feed checks and the linking ask for one such list a month. A list made
from the jobs themselves would let every job pass its own check, so no job
is read here.
"""

from collections import defaultdict
from collections.abc import Mapping

from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.spells import CompanyMonths
from eii_custodian.worldgen.wages.feed import WINDOW


def company_lists(companies: Mapping[str, CompanyMonths]) -> tuple[RegisterMonth, ...]:
    """One list for each month of the window, by establishment and legal entity.

    A company without a first or a last month has no bound on that side. The
    register shows no group above a registration (decision 0023 item 12), so
    no linked group is named.
    """
    for company in companies.values():
        first, last = company.first, company.last
        if first is not None and last is not None and last < first:
            raise WorldRefusal("company_months_reversed")
    return tuple(
        _month_list(label, month, companies)
        for month, label in enumerate(WINDOW, start=1)
    )


def _month_list(
    label: str, month: int, companies: Mapping[str, CompanyMonths]
) -> RegisterMonth:
    entities: dict[str, set[str]] = defaultdict(set)
    for establishment, company in companies.items():
        begun = company.first is None or company.first <= month
        ended = company.last is not None and company.last < month
        if begun and not ended:
            entities[company.legal_entity].add(establishment)
    return RegisterMonth(
        label,
        frozenset().union(*entities.values()),
        tuple((entity, frozenset(entities[entity])) for entity in sorted(entities)),
    )
