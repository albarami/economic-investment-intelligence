"""S4-T15. Which months of pay may be counted is the same on both sides of the swap.

Document 03, section 6.3, *Eligible person-month*, decides it from three things in the
records of one person, month and employer group: every payment type is `normal`, the
working days sum to a full month, and the net sum is above zero. No program of this
repository counts such months yet. So the rule is written out here, and is asked of the
generated feed and of an equivalent handed-in feed with other amounts. The expected
answer is stated by hand for each case.
"""

from __future__ import annotations

import csv
from collections import defaultdict
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import NamedTuple

import pytest
from custodian.tests.worldgen import test_wage_feed as world
from custodian.tests.worldgen.test_wage_swap_parity import (
    MARCH,
    _generated,
    _two_jobs,
)
from linkage_fixtures import E_A, E_B, P_STAYER, salary_file, salary_record

from eii_custodian.worldgen.adapters.wage_swap import (
    RawWageFixture,
    SwapRefusal,
    inject_wage_swap,
)
from eii_custodian.worldgen.wages.months import MonthRecord

FULL_MONTH = 20  # the proposed `min_full_month_days` of document 03, section 6.3
ONE, TWO = "one-group", "two-groups"


class Paid(NamedTuple):
    """One record: its type, its days, and whether the deductions take it all."""

    kind: str = "normal"
    days: int = 31
    nothing: bool = False


class Count(NamedTuple):
    """What a later program would count for one employer group."""

    eligible: bool
    days: int
    net: Decimal


def _owner(case: str, site: str) -> str:
    return "both" if case == ONE else site


def counted(bundle: Path, case: str) -> dict[str, Count]:
    """The rule of section 6.3 on the written feed, by employer group."""
    site = {
        row["file_id"]: row["employer_establishment_id"]
        for row in world.table(bundle, "salary_file")
    }
    groups = defaultdict(list)
    for row in world.table(bundle, "salary_record"):
        assert row["person_id"] == P_STAYER
        groups[_owner(case, site[row["file_id"]])].append(row)
    found = {}
    for owner, rows in groups.items():
        days = sum(int(row["working_days"]) for row in rows)
        net = sum((Decimal(row["net_salary"]) for row in rows), Decimal(0))
        normal = all(row["payment_type"] == "normal" for row in rows)
        found[owner] = Count(normal and days >= FULL_MONTH and net > 0, days, net)
    return found


def _amounts(paid: Paid, basic: str) -> tuple[str, str]:
    """The deductions and the net amount of one record."""
    return (basic, "0.00") if paid.nothing else ("0.00", basic)


def _generated_side(paid: Paid, site: str, basic: str) -> MonthRecord:
    deductions, net = _amounts(paid, basic)
    return MonthRecord(
        site,
        P_STAYER,
        MARCH,
        world.pay(
            basic=basic,
            net=net,
            extra="0.00",
            overtime="0.00",
            hours="0.00",
            deductions=deductions,
            reason="01" if paid.nothing else None,
            kind=paid.kind,
            days=paid.days,
        ),
    )


def _handed_side(
    pair: tuple[Paid, Paid], basic: str, *, said: bool = True
) -> RawWageFixture:
    """The same two records as a source would hand them in; `said` names the type."""
    files, records = [], []
    for index, (paid, site) in enumerate(zip(pair, (E_A, E_B), strict=True), 1):
        deductions, net = _amounts(paid, basic)
        row: dict[str, str | None] = dict(
            salary_record(
                index,
                "1",
                P_STAYER,
                days=str(paid.days),
                basic=basic,
                net=net,
                deductions=deductions,
            )
        )
        row["payment_type"] = paid.kind if said or paid.kind != "normal" else None
        if paid.nothing:
            row["deduction_reason_code"] = "01"
        records.append(row)
        files.append(salary_file(index, site, MARCH, net, "1"))
    return RawWageFixture(tuple(files), tuple(records))


FULL = Paid()
CASES: dict[str, tuple[str, tuple[Paid, Paid], dict[str, bool]]] = {
    "two full months": (TWO, (FULL, FULL), {E_A: True, E_B: True}),
    "the least full month": (
        TWO,
        (Paid(days=FULL_MONTH), Paid(days=FULL_MONTH - 1)),
        {E_A: True, E_B: False},
    ),
    "two parts make one month": (
        ONE,
        (Paid(days=FULL_MONTH - 8), Paid(days=8)),
        {"both": True},
    ),
    "two parts stay one day short": (
        ONE,
        (Paid(days=FULL_MONTH - 8), Paid(days=7)),
        {"both": False},
    ),
    "the same parts at two owners": (
        TWO,
        (Paid(days=FULL_MONTH - 8), Paid(days=8)),
        {E_A: False, E_B: False},
    ),
    "away all month": (TWO, (Paid(days=0), FULL), {E_A: False, E_B: True}),
    "nothing left": (TWO, (Paid(nothing=True), FULL), {E_A: False, E_B: True}),
    "nothing left of one part": (ONE, (Paid(nothing=True), FULL), {"both": True}),
    **{
        f"{kind} beside normal": (TWO, (Paid(kind), FULL), {E_A: False, E_B: True})
        for kind in ("settlement", "partial", "delayed", "final_settlement")
    },
    "one part is no normal pay": (ONE, (Paid("delayed"), FULL), {"both": False}),
}


@pytest.mark.parametrize("said", [True, False], ids=["type named", "type missing"])
@pytest.mark.parametrize("name", CASES)
def test_the_same_months_may_be_counted_on_both_sides(
    tmp_path: Path, name: str, said: bool
) -> None:
    """A type that the source leaves out is normal pay, and is told as such."""
    case, pair, expected = CASES[name]
    request = replace(
        _two_jobs(tmp_path, case), raw=_handed_side(pair, "1900.00", said=said)
    )
    made = tuple(
        _generated_side(paid, site, "2000.00")
        for paid, site in zip(pair, (E_A, E_B), strict=True)
    )
    _generated(tmp_path, request, world.one_month(made, MARCH))
    result = inject_wage_swap(request)
    generated = counted(tmp_path / "feed", case)
    handed = counted(result.bundle, case)
    for side, basic in ((generated, 2000), (handed, 1900)):
        assert {owner: count.eligible for owner, count in side.items()} == expected
        paid = [0 if item.nothing else basic for item in pair]
        nets = [sum(paid)] if case == ONE else paid
        assert [count.net for count in side.values()] == nets
    days = [item.days for item in pair]
    for side in (generated, handed):
        found = [count.days for count in side.values()]
        assert found == ([sum(days)] if case == ONE else days)


def _with(bundle: Path, column: str, value: str) -> None:
    """Write one field of the first record anew, and leave the rest."""
    path = bundle / "salary_record.csv"
    with path.open(encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    rows[0][column] = value
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


@pytest.mark.parametrize(
    "column,value",
    [
        ("payment_type", "partial"),
        ("working_days", str(FULL_MONTH - 1)),
        ("net_salary", "0.00"),
    ],
)
def test_each_of_the_three_things_decides(
    tmp_path: Path, column: str, value: str
) -> None:
    """A planted change of one field of a written feed changes what may be counted."""
    request = replace(
        _two_jobs(tmp_path, TWO), raw=_handed_side((FULL, FULL), "1900.00")
    )
    bundle = inject_wage_swap(request).bundle
    assert [count.eligible for count in counted(bundle, TWO).values()] == [True, True]
    _with(bundle, column, value)
    assert [count.eligible for count in counted(bundle, TWO).values()] == [False, True]


def _change(raw: RawWageFixture, **fields: str) -> RawWageFixture:
    first, *others = raw.salary_records
    return replace(raw, salary_records=({**first, **fields}, *others))


@pytest.mark.parametrize(
    "change",
    [
        lambda raw: _change(raw, payment_type="Normal"),
        lambda raw: _change(raw, working_days="-1"),
        lambda raw: _change(raw, working_days="20.5"),
        lambda raw: _change(raw, net_salary="-1900.00"),
        lambda raw: _change(raw, net_salary="1900.01"),
    ],
    ids=["another word", "days below none", "part of a day", "below zero", "no sum"],
)
def test_what_decides_is_valid_or_the_whole_file_is_refused(
    tmp_path: Path, change: Callable[[RawWageFixture], RawWageFixture]
) -> None:
    """Nothing is put right on the way in, and nothing of a refused file stays."""
    request = _two_jobs(tmp_path, TWO)
    request = replace(request, raw=change(_handed_side((FULL, FULL), "1900.00")))
    with pytest.raises(SwapRefusal):
        inject_wage_swap(request)
    assert not request.output_dir.exists() and not request.link_output.exists()
