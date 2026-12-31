"""The judge of final pay passes a spread that fits and fails one that does not."""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path

import pytest
from custodian.tests.test_calibration_fit import pay_evidence

from eii_custodian.worldgen.calibration import fit

# QAR a month. One group of four people, who stand at the ranks 0, 1/3, 2/3 and 1.
# Between the declared 10th, 50th and 90th percentile the inner two lie 7/12 and 5/12
# of the way.
#   basic: 1200, 1550, 2050 and 2400 are the declared spread at the four ranks.
#   net:   both middle amounts are held at the declared median of 3000. The declared
#          spread gives 3000 - 840 * (0.7 + 0.3 * 5/12) = 2307 at the 10th percentile;
#          0.7 * 2010 + 0.3 * 3000 = 2307. The upper side mirrors it: 3693 from 3990.
SOURCE = {"basic": ("1200", "1800", "2400"), "net": ("2160", "3000", "3840")}
FITTING = {
    "basic": ("1200", "1550", "2050", "2400"),
    "net": ("2010", "3000", "3000", "3990"),
}


def judged(
    folder: Path,
    source: Mapping[str, Sequence[str]],
    paid: Mapping[str, Sequence[str]],
) -> str:
    """The outcome for the spread when `source` is declared and `paid` was paid."""
    evidence = pay_evidence(folder)
    order = {
        (basis, percentile): amount
        for basis, amounts in source.items()
        for percentile, amount in zip(("p10", "p50", "p90"), amounts, strict=True)
    }
    salary = replace(
        evidence.further.salary,
        rows=tuple(
            {**row, "pay": order[row["basis"], row["pct"]]}
            for row in evidence.further.salary.rows
        ),
    )
    reference = tuple(
        {**row, "reference_basic_qar": basic, "reference_net_qar": net}
        for row, basic, net in zip(
            evidence.pay.reference, paid["basic"], paid["net"], strict=True
        )
    )
    outcome = fit.pay_outcomes(
        replace(
            evidence,
            pay=replace(evidence.pay, reference=reference),
            further=replace(evidence.further, salary=salary),
        )
    )
    assert outcome["MEANS"] == "MISSING_DECLARATIONS"
    return outcome["SPREAD"]


def test_a_fitting_spread_passes(tmp_path: Path) -> None:
    assert judged(tmp_path, SOURCE, FITTING) == "PASS"


# The outer amount counts for 0.7 of its percentile, and the tolerance is half of 0.01.
# A move of 0.007 shifts the percentile by 0.0049, a move of 0.008 by 0.0056.
@pytest.mark.parametrize(
    ("measure", "place", "amount", "expected"),
    [
        ("basic", 3, "2400.007", "PASS"),
        ("basic", 3, "2400.008", "FIT_OUT_OF_TOLERANCE"),
        ("basic", 0, "1200.007", "PASS"),
        ("basic", 0, "1200.008", "FIT_OUT_OF_TOLERANCE"),
        ("net", 3, "3990.007", "PASS"),
        ("net", 3, "3990.008", "FIT_OUT_OF_TOLERANCE"),
        ("net", 0, "2009.993", "PASS"),
        ("net", 0, "2009.992", "FIT_OUT_OF_TOLERANCE"),
    ],
)
def test_one_amount_of_one_measure_decides(
    tmp_path: Path, measure: str, place: int, amount: str, expected: str
) -> None:
    amounts = list(FITTING[measure])
    amounts[place] = amount
    assert judged(tmp_path, SOURCE, {**FITTING, measure: amounts}) == expected


# Paid amounts at the configured minimum of 1000 lie within half of 0.01 of both
# declared spreads. Only the second one asks for less than the minimum.
@pytest.mark.parametrize(
    ("declared", "expected"),
    [("1000", "PASS"), ("999.995", "FIT_OUT_OF_TOLERANCE")],
)
def test_a_declared_basic_amount_below_the_minimum_is_a_conflict(
    tmp_path: Path, declared: str, expected: str
) -> None:
    source = {**SOURCE, "basic": (declared,) * 3}
    paid = {**FITTING, "basic": ("1000",) * 4}
    assert judged(tmp_path, source, paid) == expected
