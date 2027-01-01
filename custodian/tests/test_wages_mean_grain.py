"""A Public mean moves its own group and no other; every amount is worked by hand."""

import hashlib
import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from custodian.tests.stock_register_keys import stock_register_keys
from custodian.tests.test_calibration_selection import _approved, _offer
from custodian.tests.test_worldgen_stock import stock_inputs, stock_record
from custodian.tests.test_worldgen_wages_guards import build, fixture
from custodian.tests.worldgen.further_support import completed

from eii_custodian.worldgen.calibration.declared import read_declaration
from eii_custodian.worldgen.calibration.further import load_further
from eii_custodian.worldgen.employment.stock import build_december_stock
from eii_custodian.worldgen.isic import IsicReference
from eii_custodian.worldgen.wages.coverage import CoveragePolicy, Employer
from eii_custodian.worldgen.wages.levels import MeanAdmission

# QAR a month. Two occupation groups of one activity and size band, four jobs each,
# with a spread of their own for the net and for the basic amount.
SPREADS = {
    ("1", "net"): (900, 2000, 3400),
    ("1", "basic"): (900, 1800, 3200),
    ("2", "net"): (1100, 2400, 3700),
    ("2", "basic"): (1300, 1900, 3100),
}
MEDIANS = {"1": Decimal(3000), "2": Decimal(2600)}
# The four jobs stand at the ranks 0, 1/3, 2/3 and 1. Between the declared 10th, 50th
# and 90th percentile the inner two lie 7/12 and 5/12 of the way, which gives
#   net 1:   900, 1541.67, 2583.33, 3400, mean 2106.25
#   basic 1: 900, 1425.00, 2383.33, 3200, mean 1977.08
#   net 2:   1100, 1858.33, 2941.67, 3700, mean 2400.00
#   basic 2: 1300, 1650.00, 2400.00, 3100, mean 2112.50
# A basic amount below the configured `wage.minimum` of 1000 is raised to it. The net
# amounts are shifted last, by 937.50 and by 200, onto the declared medians.
PLAIN = {
    ("1", "net"): ["1837.50", "3000.00", "3000.00", "4337.50"],
    ("1", "basic"): ["1000.00", "1425.00", "2383.33", "3200.00"],
    ("2", "net"): ["1300.00", "2600.00", "2600.00", "3900.00"],
    ("2", "basic"): ["1300.00", "1650.00", "2400.00", "3100.00"],
}
# A Public mean of 1.2 times the group's own mean of that measure raises its amounts
# by that factor before the last shift, which is then 525 and -280.
MEANS = {
    ("1", "net"): Decimal("2527.50"),
    ("1", "basic"): Decimal("2372.50"),
    ("2", "net"): Decimal("2880.00"),
    ("2", "basic"): Decimal("2535.00"),
}
AT_MEAN = {
    ("1", "net"): ["1605.00", "3000.00", "3000.00", "4605.00"],
    ("1", "basic"): ["1080.00", "1710.00", "2860.00", "3840.00"],
    ("2", "net"): ["1040.00", "2600.00", "2600.00", "4160.00"],
    ("2", "basic"): ["1560.00", "1980.00", "2880.00", "3720.00"],
}


def _two_groups(tmp_path: Path) -> dict[str, Any]:
    """The invented pay request of the guards with a second occupation group."""
    kwargs = fixture(tmp_path / "one")
    args = list(stock_inputs(tmp_path))
    table = args[1]
    text = "act,occ,size,basis,pct,pay\n" + "".join(
        f"A,{group},micro,{basis},{percentile},{amount}\n"
        for (group, basis), amounts in SPREADS.items()
        for percentile, amount in zip(("p10", "p50", "p90"), amounts, strict=True)
    )
    tables = {
        "nationality_mix": b"act,grp,n\nA,syn_group,8\n",
        "salary_spread": text.encode(),
    }
    names = {
        "salary_spread": {
            "act": "activity",
            "occ": "occupation_group",
            "size": "size",
            "basis": "measure",
            "pct": "percentile",
            "pay": "amount",
        },
        "nationality_mix": {"act": "activity", "grp": "category", "n": "whole"},
    }
    entries = [
        {
            "role": role,
            "file": role + ".csv",
            "period": "2025-12",
            "population": "covered_private",
            "columns": [{"name": a, "kind": b} for a, b in columns.items()],
        }
        for role, columns in names.items()
    ]
    declared = read_declaration(
        completed(
            {
                "min_companies": 1,
                "min_employees": 1,
                "salary_rounding_unit": "100",
                "further_tables": entries,
                "pay_declaration": json.loads(kwargs["declared"].pay_declaration),
            },
            tables,
            period="2025-12",
            population="covered_private",
        )
    )
    first = replace(table.workforce[0], employees=4)
    args[1] = replace(
        table,
        workforce=tuple(
            replace(first, occupation_group=group, salary_level_qar=median, row=row)
            for row, (group, median) in enumerate(MEDIANS.items(), start=1)
        ),
        declared_format=declared,
    )
    folder = tmp_path / "stock"
    record = stock_record(
        args[1],
        {role: hashlib.sha256(body).hexdigest() for role, body in tables.items()},
    )
    stock = build_december_stock(
        *args, seed="SYN-stock", destination=folder, input_record=record
    )
    houses = sorted({row["establishment_id"] for row in stock.stock})
    return {
        **kwargs,
        "stock_folder": folder,
        "register_keys": stock_register_keys(args[0], "SYN-stock"),
        "input_record": record,
        "destination": tmp_path / "plain",
        "employers": tuple(Employer(house, "A", "A") for house in houses),
        "policy": CoveragePolicy(
            True, {"A": False}, {row["person_id"]: False for row in stock.stock}
        ),
        "declared": declared,
        "further": load_further(
            tables,
            declared,
            IsicReference(("A",), {}, {}),
            kwargs["grant"],
            needed_mounts=kwargs["grant"].mounts,
            needed_role=kwargs["grant"].role,
        ),
        "groups": {row["person_id"]: row["occupation_group"] for row in stock.stock},
    }


def _amounts(kwargs: dict[str, Any]) -> dict[tuple[str, str], list[str]]:
    """Each group's amounts of both measures, from one build, in rising order."""
    request = {key: value for key, value in kwargs.items() if key != "groups"}
    found: dict[tuple[str, str], list[str]] = {key: [] for key in SPREADS}
    for row in build(request).reference:
        for basis in ("net", "basic"):
            key = (kwargs["groups"][row["person_id"]], basis)
            found[key].append(row[f"reference_{basis}_qar"])
    return {key: sorted(rows, key=Decimal) for key, rows in found.items()}


def test_without_a_public_mean_both_groups_keep_their_spread_and_median(
    tmp_path: Path,
) -> None:
    assert _amounts(_two_groups(tmp_path)) == PLAIN


@pytest.mark.parametrize("group", ("1", "2"))
@pytest.mark.parametrize("basis", ("net", "basic"))
def test_a_public_mean_moves_its_own_group_alone_and_every_median_stays(
    tmp_path: Path, group: str, basis: str
) -> None:
    """The mean stands for one occupation group; activity and size are shared."""
    kwargs = _two_groups(tmp_path)
    public = {
        "year": "2025-12",
        "gender": "total",
        "lnw": "total",
        "occupation": "syn_category",
        "lmhn": "syn_category",
        "paid_employment_workers": 4,
        "monthly_average_wage_qr": MEANS[group, basis],
    }
    kwargs["offers"] = (
        _offer(
            "wage_occ",
            "monthly_average_wage",
            (public,),
            population="covered_private",
            period="2025-12",
            cache=tmp_path / "public",
        ),
    )
    kwargs["resolution"] = _approved(tmp_path)
    kwargs["mean_admissions"] = (
        MeanAdmission(
            "wage_occ",
            "syn_category",
            basis,
            "covered_private",
            "2025-12",
            "occupation",
            (group,),
            True,
        ),
    )
    found = _amounts(kwargs)
    assert found == {**PLAIN, (group, basis): AT_MEAN[group, basis]}
    for name, median in MEDIANS.items():
        rows = found[name, "net"]
        assert (Decimal(rows[1]) + Decimal(rows[2])) / 2 == median
