"""One job per person, employer group and month (DAT-04)."""

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from decimal import Decimal

from eii_custodian.linkage.counts import count_deduplicated
from eii_custodian.linkage.refusals import LinkageRefusal
from eii_custodian.linkage.wages import latest_basic, money_text


@dataclass(frozen=True)
class Job:
    """One establishment-month before or after group deduplication."""

    person: str
    month: str
    group_id: str
    legal_entity: str
    establishment: str
    cell: str
    occupation: str
    nationality: str
    net: Decimal
    basic: Decimal
    extra: Decimal
    deductions: Decimal
    days: int
    net_text: str
    basic_text: str
    extra_text: str
    deductions_text: str
    days_text: str
    basic_created_at: datetime | None = None
    has_wage: bool = True
    establishment_ordinal: int = 0
    establishment_kind: str = ""
    group_ordinal: int = 0
    group_kind: str = ""
    days_exempt: bool = False


def net_rank(job: Job) -> Decimal:
    """Place a job with no wage below any recorded pay. The rank is not pay."""
    if job.has_wage:
        return job.net
    return Decimal("-1")


def _establishment_tie(job: Job) -> str:
    """Order two sites as their normalised identifiers would, without those texts."""
    return f"{job.establishment_kind}{job.establishment_ordinal:08d}"


def prefer_row(pairs: Sequence[tuple[Decimal, str]]) -> int:
    """Index of the highest net, then the lowest normalised identifier."""
    best = 0
    for index, (net, identifier) in enumerate(pairs):
        best_net, best_id = pairs[best]
        if net > best_net or (net == best_net and identifier < best_id):
            best = index
    return best


def _summed(members: Sequence[Job], winner: Job) -> Job:
    paid = tuple(item for item in members if item.has_wage)
    if not paid:
        return winner
    net = sum((item.net for item in paid), Decimal(0))
    instants: list[datetime] = []
    for item in paid:
        if item.basic_created_at is None:
            raise LinkageRefusal("AMBIGUOUS_BASIC_RATE")
        instants.append(item.basic_created_at)
    basic, instant = latest_basic(tuple(item.basic for item in paid), instants)
    extra = sum((item.extra for item in paid), Decimal(0))
    deductions = sum((item.deductions for item in paid), Decimal(0))
    return replace(
        winner,
        has_wage=True,
        net=net,
        basic=basic,
        basic_created_at=instant,
        extra=extra,
        deductions=deductions,
        net_text=money_text(net),
        basic_text=min(
            (item for item in paid if item.basic_created_at == instant),
            key=lambda item: (money_text(item.basic), item.basic_text),
        ).basic_text,
        extra_text=money_text(extra),
        deductions_text=money_text(deductions),
        days=winner.days,
        days_text=winner.days_text,
    )


def deduplicate(jobs: Sequence[Job]) -> tuple[tuple[Job, ...], int]:
    """Sum a person's establishments inside one group and keep the winning site."""
    grouped: dict[tuple[str, str, str], list[Job]] = defaultdict(list)
    for job in jobs:
        grouped[(job.person, job.group_id, job.month)].append(job)
    chosen: list[Job] = []
    for members in grouped.values():
        index = prefer_row(
            tuple((net_rank(item), _establishment_tie(item)) for item in members)
        )
        winner = members[index]
        if len(members) == 1:
            chosen.append(winner)
        else:
            chosen.append(_summed(members, winner))
    kept = tuple(chosen)
    return kept, count_deduplicated(len(jobs), len(kept))
