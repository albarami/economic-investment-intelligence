"""The sweeps of the ASSUMED pay keys, the reason codes, one constant, a closed list."""

from __future__ import annotations

import re
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.calibration_table import table_rows
from custodian.tests.worldgen.test_wage_realism_keys import _moved

from eii_custodian.worldgen.employment.constants import (
    DIGEST_SPACE,
    STOCK_YEAR,
    WAGE_FIRST_YEAR,
    WAGE_HEAP_BELOW,
)
from eii_custodian.worldgen.employment.streams import seed_digest
from eii_custodian.worldgen.wages.parts import (
    STREAM_DEDUCTION,
    STREAM_OVERTIME,
    WageRates,
    month_pay,
    standing_pay,
)
from eii_custodian.worldgen.wages.spell_levels import HEAP_BELOW, LevelRates, year_basic

ROOT = repository_root(Path(__file__))
DOCUMENT = ROOT / "docs/05_SYNTHETIC_WORLD_AND_SIMULATION.md"
SEED = "SYN-pay-keys"
ESTABLISHMENT = "SYN-E-PK00"
MONTH = "2025-06"
DAYS = 30
PEOPLE = 180
HOUSING = "labour_accommodation"
ZERO = Decimal("0.00")
PERCENT = 100
BASIC = Decimal("2000.00")
NET = Decimal("2400.00")
# By hand, at a basic of 2,000.00: 5%, 10% and 20% as overtime, 1%, 5% and 10% as
# deduction. A new sweep in the document turns the test red until they are redone.
HAND_BASIC = Decimal("2000.00")
HAND_OVERTIME = {"5": "100.00", "10": "200.00", "20": "400.00"}
HAND_DEDUCTION = {"1": "20.00", "5": "100.00", "10": "200.00"}
PERCENT_CELL = re.compile(
    r"(?P<value>\d+(?:\.\d+)?)% \((?P<low>\d+(?:\.\d+)?)% to "
    r"(?P<high>\d+(?:\.\d+)?)%; sweep (?P<sweep>[\d./]+)\)"
)
AMOUNT_CELL = re.compile(
    r"QAR (?P<value>[\d,]+) basic a month \((?P<low>[\d,]+) to "
    r"(?P<high>[\d,]+); sweep (?P<sweep>[\d,/]+)\)"
)
REASON_CELL = re.compile(
    r"the string `(?P<value>\d+)` \(range and sweep (?P<codes>(?:`\d+`, )*`\d+`)\)"
)
QAR_AMOUNT = re.compile(r"QAR ([\d,]+)")
HOURS_CELL = re.compile(r"^(\d+) hours")
PREMIUM_CELL = re.compile(r"^([\d.]+) times")
CHECKED_HERE = frozenset(
    {
        "wage.overtime_incidence",
        "wage.overtime_share_of_basic",
        "wage.deduction_incidence",
        "wage.deduction_share_of_basic",
        "wage.nominal_drift",
        "wage.deduction_reason_code",
        "wage.heap_below",
    }
)
MOVED_REALISM = frozenset(
    {
        "wage.employer_effect_sigma",
        "wage.flat_scale_share",
        "wage.heap_at_minimum",
        "wage.zero_pay_rate",
        "wage.late_filing_rate",
        "wage.joiner_rate",
        "wage.leaver_rate",
        "wage.mover_share",
    }
)
UNREAD = frozenset({"wage.within_cell_sigma", "wage.allowance_ratio"})
UNREAD_MARK = "not read by the wage generator"
SWEEP_KEYS = (
    "wage.overtime_incidence",
    "wage.overtime_share_of_basic",
    "wage.deduction_incidence",
    "wage.deduction_share_of_basic",
    "wage.nominal_drift",
)
MONTH_KEYS = SWEEP_KEYS[:4]


def _plain(token: str) -> str:
    return token.replace(",", "").rstrip("%")


def _share(token: str, percent: bool) -> Fraction:
    number = Fraction(_plain(token))
    return number / PERCENT if percent else number


def _amount(token: str) -> Fraction:
    return Fraction(_plain(token))


def wage_rows(text: str | None = None) -> dict[str, list[str]]:
    body = DOCUMENT.read_text(encoding="utf-8") if text is None else text
    return {
        key: cells for key, cells in table_rows(body).items() if key.startswith("wage.")
    }


def percent_row(
    key: str, text: str | None = None
) -> tuple[Fraction, list[Fraction], list[Fraction]]:
    cells = wage_rows(text)[key]
    match = PERCENT_CELL.search(cells[2])
    assert match, key
    default = _share(match["value"], True)
    bounds = [_share(match["low"], True), _share(match["high"], True)]
    sweep = [_share(part, True) for part in match["sweep"].split("/")]
    return default, bounds, sweep


def amount_row(
    key: str, text: str | None = None
) -> tuple[Fraction, list[Fraction], list[Fraction]]:
    cells = wage_rows(text)[key]
    match = AMOUNT_CELL.search(cells[2])
    assert match, key
    default = _amount(match["value"])
    bounds = [_amount(match["low"]), _amount(match["high"])]
    sweep = [_amount(part) for part in match["sweep"].split("/")]
    return default, bounds, sweep


def reason_row(text: str | None = None) -> tuple[str, list[str]]:
    cells = wage_rows(text)["wage.deduction_reason_code"]
    match = REASON_CELL.search(cells[2])
    assert match, "wage.deduction_reason_code"
    codes = re.findall(r"`(\d+)`", match["codes"])
    return match["value"], codes


def sweep_of_document(key: str) -> list[Fraction]:
    return percent_row(key)[2]


def _qar(key: str) -> Decimal:
    found = QAR_AMOUNT.search(wage_rows()[key][2])
    assert found, key
    return Decimal(_plain(found[1]))


def _hours() -> Decimal:
    found = HOURS_CELL.match(wage_rows()["wage.overtime_monthly_hours"][2])
    assert found
    return Decimal(found[1])


def _premium() -> Decimal:
    found = PREMIUM_CELL.match(wage_rows()["wage.overtime_premium"][2])
    assert found
    return Decimal(found[1])


def invented_rates(**changes: object) -> WageRates:
    rates = WageRates(
        minimum=_qar("wage.minimum"),
        minimum_housing_allowance=_qar("wage.minimum_housing_allowance"),
        minimum_food_allowance=_qar("wage.minimum_food_allowance"),
        allowance_ratio=percent_row("wage.allowance_ratio")[0],
        overtime_incidence=percent_row("wage.overtime_incidence")[0],
        overtime_share_of_basic=percent_row("wage.overtime_share_of_basic")[0],
        deduction_incidence=percent_row("wage.deduction_incidence")[0],
        deduction_share_of_basic=percent_row("wage.deduction_share_of_basic")[0],
        deduction_reason_code=reason_row()[0],
        overtime_monthly_hours=_hours(),
        overtime_premium=_premium(),
        zero_pay_rate=Fraction(0),
    )
    return replace(rates, **changes) if changes else rates


def _pid(index: int) -> str:
    return f"SYN-P-PK{index:04d}"


def month_rows(rates: WageRates) -> list:
    rows = []
    for index in range(PEOPLE):
        person = _pid(index)
        rows.append(
            month_pay(
                SEED,
                ESTABLISHMENT,
                person,
                MONTH,
                NET,
                BASIC,
                HOUSING,
                DAYS,
                rates,
            )
        )
    return rows


def _kept(rows: list) -> tuple:
    return tuple(
        (
            row.basic_salary,
            row.working_days,
            row.payment_type,
            row.payment_type == "delayed",
        )
        for row in rows
    )


def stream_below(stream: str, person: str, share: Fraction) -> bool:
    name = ":".join((stream, ESTABLISHMENT, person, MONTH))
    digest = seed_digest(SEED, name)
    return Fraction(int.from_bytes(digest, "big"), DIGEST_SPACE) < share


def assumed_wage(text: str | None = None) -> dict[str, list[str]]:
    found = {}
    for key, cells in wage_rows(text).items():
        if cells[1] == "ASSUMED":
            found[key] = cells
    return found


def check_closed(text: str | None = None) -> None:
    assumed = assumed_wage(text)
    classified = CHECKED_HERE | MOVED_REALISM | UNREAD
    extra = sorted(set(assumed) - classified)
    missing = sorted(classified - set(assumed))
    assert not extra, f"unclassified {extra}"
    assert not missing, f"listed without assumed row {missing}"
    for key in UNREAD:
        assert UNREAD_MARK in assumed[key][3], key


def test_t1_sweeps_come_from_document_05() -> None:
    for key in SWEEP_KEYS:
        default, bounds, sweep = percent_row(key)
        assert len(sweep) == 3, key
        assert default in sweep, key
        assert bounds == [sweep[0], sweep[2]], key
        assert sweep[0] < sweep[1] < sweep[2], key
    default, bounds, sweep = amount_row("wage.heap_below")
    assert default in sweep
    assert bounds == [sweep[0], sweep[2]]
    code, codes = reason_row()
    assert code in codes
    assert len(codes) == len(set(codes))


def test_t2_overtime_incidence_moves_months_with_overtime() -> None:
    counts = []
    for share in sweep_of_document("wage.overtime_incidence"):
        rows = month_rows(invented_rates(overtime_incidence=share))
        counts.append(sum(Decimal(row.overtime_allowance) > ZERO for row in rows))
    _moved(counts)


def test_t2_overtime_share_moves_sum_of_overtime() -> None:
    sums, carriers = [], []
    incidence = Fraction(1)
    for share in sweep_of_document("wage.overtime_share_of_basic"):
        rows = month_rows(
            invented_rates(overtime_incidence=incidence, overtime_share_of_basic=share)
        )
        sums.append(sum(Decimal(row.overtime_allowance) for row in rows))
        carriers.append(tuple(Decimal(row.overtime_allowance) > ZERO for row in rows))
    _moved(sums)
    assert carriers[0] == carriers[1] == carriers[2]


def test_t2_deduction_incidence_moves_months_with_deduction() -> None:
    counts = []
    for share in sweep_of_document("wage.deduction_incidence"):
        rows = month_rows(invented_rates(deduction_incidence=share))
        counts.append(sum(Decimal(row.deductions) > ZERO for row in rows))
    _moved(counts)


def test_t2_deduction_share_moves_sum_of_deductions() -> None:
    sums, carriers = [], []
    incidence = Fraction(1)
    for share in sweep_of_document("wage.deduction_share_of_basic"):
        rows = month_rows(
            invented_rates(
                deduction_incidence=incidence, deduction_share_of_basic=share
            )
        )
        sums.append(sum(Decimal(row.deductions) for row in rows))
        carriers.append(tuple(Decimal(row.deductions) > ZERO for row in rows))
    _moved(sums)
    assert carriers[0] == carriers[1] == carriers[2]


def _level(drift: Fraction) -> LevelRates:
    return LevelRates(
        employer_effect_sigma=Decimal(0),
        flat_scale_share=Fraction(0),
        heap_at_minimum=Fraction(0),
        nominal_drift=drift,
    )


def test_t2_nominal_drift_lowers_earlier_basic() -> None:
    rates = invented_rates()
    basics = [Decimal("1800.00"), Decimal("2400.00"), Decimal("3600.00")]
    earlier, last = [], []
    minimum = rates.minimum
    for drift in sweep_of_document("wage.nominal_drift"):
        level = _level(drift)
        year_last = [year_basic(basic, STOCK_YEAR, rates, level) for basic in basics]
        year_first = [
            year_basic(basic, WAGE_FIRST_YEAR, rates, level) for basic in basics
        ]
        last.append(tuple(year_last))
        earlier.append(sum(year_first))
        assert all(
            value == basic for value, basic in zip(year_last, basics, strict=True)
        )
        assert all(value >= minimum for value in year_first)
    _moved([-value for value in earlier])
    assert last[0] == last[1] == last[2]


@pytest.mark.parametrize("key", MONTH_KEYS)
def test_t3_month_key_keeps_basic_days_and_payment(key: str) -> None:
    kept = []
    standing = []
    for share in sweep_of_document(key):
        rates = invented_rates(
            **{key.split(".", 1)[1]: share, "zero_pay_rate": Fraction(1, 5)}
        )
        rows = month_rows(rates)
        kept.append(_kept(rows))
        standing.append(standing_pay(NET, BASIC, HOUSING, rates))
    delayed = [row[-1] for row in kept[0]]
    assert any(delayed) and not all(delayed)
    assert kept[0] == kept[1] == kept[2]
    assert standing[0] == standing[1] == standing[2]


def _by_hand(key: str, amounts: dict[str, str]) -> dict[Fraction, str]:
    worked = {_share(percent, True): amount for percent, amount in amounts.items()}
    assert list(worked) == sweep_of_document(key), key
    return worked


def test_t4_share_keys_match_the_hand_cent() -> None:
    person = _pid(0)
    rates_ot = invented_rates(
        overtime_incidence=Fraction(1), deduction_incidence=Fraction(0)
    )
    rates_ded = invented_rates(
        overtime_incidence=Fraction(0), deduction_incidence=Fraction(1)
    )
    by_hand = _by_hand("wage.overtime_share_of_basic", HAND_OVERTIME)
    for share, amount in by_hand.items():
        row = month_pay(
            SEED,
            ESTABLISHMENT,
            person,
            MONTH,
            NET,
            HAND_BASIC,
            HOUSING,
            DAYS,
            replace(rates_ot, overtime_share_of_basic=share),
        )
        assert row.overtime_allowance == amount
    by_hand = _by_hand("wage.deduction_share_of_basic", HAND_DEDUCTION)
    for share, amount in by_hand.items():
        row = month_pay(
            SEED,
            ESTABLISHMENT,
            person,
            MONTH,
            NET,
            HAND_BASIC,
            HOUSING,
            DAYS,
            replace(rates_ded, deduction_share_of_basic=share),
        )
        assert row.deductions == amount


def test_t4_incidence_counts_follow_the_published_streams() -> None:
    people = [_pid(index) for index in range(PEOPLE)]
    for share in sweep_of_document("wage.overtime_incidence"):
        rows = month_rows(invented_rates(overtime_incidence=share))
        expected = sum(
            stream_below(STREAM_OVERTIME, person, share) for person in people
        )
        actual = sum(Decimal(row.overtime_allowance) > ZERO for row in rows)
        assert actual == expected
    for share in sweep_of_document("wage.deduction_incidence"):
        rows = month_rows(invented_rates(deduction_incidence=share))
        expected = sum(
            stream_below(STREAM_DEDUCTION, person, share) for person in people
        )
        actual = sum(Decimal(row.deductions) > ZERO for row in rows)
        assert actual == expected


def test_t5_reason_code_stands_only_on_months_with_a_deduction() -> None:
    _default, codes = reason_row()
    amounts = []
    for code in codes:
        drawn = month_rows(
            invented_rates(deduction_incidence=Fraction(1), deduction_reason_code=code)
        )
        none = month_rows(
            invented_rates(deduction_incidence=Fraction(0), deduction_reason_code=code)
        )
        assert all(row.deduction_reason_code == code for row in drawn)
        assert all(Decimal(row.deductions) > ZERO for row in drawn)
        assert all(row.deduction_reason_code is None for row in none)
        assert all(Decimal(row.deductions) == ZERO for row in none)
        amounts.append(
            tuple(
                (
                    row.basic_salary,
                    row.overtime_allowance,
                    row.deductions,
                    row.net_salary,
                )
                for row in drawn + none
            )
        )
    assert amounts[0] == amounts[1] == amounts[2] == amounts[3] == amounts[4]


def test_t6_heap_below_constant_equals_the_document_default() -> None:
    default, _bounds, _sweep = amount_row("wage.heap_below")
    assert Fraction(WAGE_HEAP_BELOW) == default
    assert HEAP_BELOW == Decimal(WAGE_HEAP_BELOW)


def test_t7_assumed_wage_keys_are_a_closed_list() -> None:
    check_closed()
    text = DOCUMENT.read_text(encoding="utf-8")
    row = next(
        line for line in text.splitlines() if "`wage.overtime_incidence` |" in line
    )
    invented = row.replace("overtime_incidence", "invented_pay_key")
    with pytest.raises(
        AssertionError, match=r"unclassified \['wage\.invented_pay_key'\]"
    ):
        check_closed(text.replace(row, row + "\n" + invented))
