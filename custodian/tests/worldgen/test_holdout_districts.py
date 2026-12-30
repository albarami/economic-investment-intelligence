"""H1 from invented cell counts only; scaling and gaps never enter placement."""

from dataclasses import fields, replace
from decimal import localcontext
from fractions import Fraction as F
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root

from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.mobility.visitors import load_scorecard, scorecard_row
from eii_custodian.worldgen import holdouts
from eii_custodian.worldgen.all_residents import PlacedResident, PlacedResidents
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.calibration.selection import SourceChain

ROOT = repository_root(Path(__file__))
SOURCE = SourceChain(
    "census_district_pop",
    "Invented publisher",
    "Invented persons",
    "Invented licence",
    "2026-02-01",
    "a" * 64,
    "2020",
    "invented totals",
    "v1",
)
ZONE_SOURCE = replace(SOURCE, source_id="zone_population", sha256="b" * 64)
ZONES = {
    11: "41",
    12: "41",
    13: "41",
    14: "41",
    15: "41",
    16: "41",
    17: "41",
    21: "42",
    22: "42",
    23: "42",
    24: "42",
    31: "43",
}
DISTRICTS = {
    11: "syn-d1",
    12: "syn-d2",
    13: "syn-d3",
    14: "syn-d4",
    15: "syn-d5",
    16: "syn-d7",
    17: None,
    21: "syn-d1",
    22: "syn-d2",
    23: "syn-d3",
    24: "syn-d4",
    31: "syn-d4",
}
COUNTS = {11: 30, 12: 10, 14: 5, 15: 5, 16: 10, 17: 10, 21: 3, 22: 20, 24: 7, 31: 8}
CENSUS = {
    "syn-d1": 40,
    "syn-d2": 60,
    "syn-d3": 0,
    "syn-d4": 20,
    "syn-d5": None,
    "syn-d6": 30,
}


def placed(counts=COUNTS, zones=ZONES):
    return PlacedResidents(
        tuple(
            PlacedResident(zones[c], "family_housing", c, n) for c, n in counts.items()
        ),
        0,
    )


def pair(**changes):
    values = dict(
        placed=placed(),
        districts_of_cells=DISTRICTS,
        zones_of_cells=ZONES,
        population_2020={"41": 35, "42": 90, "43": None},
        census=CENSUS,
        source=SOURCE,
        zone_source=ZONE_SOURCE,
    )
    return holdouts.h1(**(values | changes))


def test_t4_hand_worked_scaling_and_every_gap():
    with localcontext(prec=2):
        result = pair()
    assert result.check_id == "H1"
    assert result.districts == ("syn-d1", "syn-d2", "syn-d3")
    # Zone totals: 70, 30, 8. Scale by 35/70 and 90/30, never by district.
    assert result.observed == (F(24), F(65), F(0))
    assert result.target == (F(40), F(60), F(0))
    assert all(type(v) is F for v in result.observed + result.target)
    assert result.without_figure == ("syn-d5",)
    assert result.without_cells == ("syn-d6",)
    assert result.without_census == ("syn-d7",)
    assert result.without_zone_total == ("syn-d4",)
    assert result.without_district_people == 10
    assert result.paired_population_share == F(2, 3)  # 100/150 counted census people
    assert result.source == SOURCE
    assert result.zone_source == ZONE_SOURCE
    assert result.observed_unit == result.target_unit == "persons_2020"
    assert repr(result) == str(result) == "DistrictPairs()"
    assert (COUNTS[11] + COUNTS[21]) > (COUNTS[12] + COUNTS[22])
    assert result.observed[0] < result.observed[1]


@pytest.mark.parametrize("total", [None, "absent", 5])
def test_t4_unusable_zone_taints_whole_district(total):
    population = {"41": 35, "42": 90}
    if total != "absent":
        population["43"] = total
    rows = {c: n for c, n in COUNTS.items() if c != 31}
    result = pair(placed=placed(rows), population_2020=population)
    assert result.without_zone_total == ("syn-d4",)
    assert "syn-d4" not in result.districts


def test_t4_zero_zone_and_empty_census_denominator():
    result = pair(
        population_2020={"41": 0, "42": 0, "43": 0}, census=dict.fromkeys(CENSUS, 0)
    )
    assert result.observed == (F(0), F(0), F(0), F(0), F(0))
    assert result.paired_population_share is None
    empty = pair(placed=placed({}), population_2020={"41": 0, "42": 0, "43": 0})
    assert empty.without_zone_total == ()
    assert empty.observed == (F(0), F(0), F(0), F(0))


def test_t4_order_and_missing_cell_assignment():
    original = pair()
    assert (
        pair(
            placed=replace(placed(), counts=placed().counts[::-1]),
            districts_of_cells=dict(reversed(DISTRICTS.items())),
            zones_of_cells=dict(reversed(ZONES.items())),
            census=dict(reversed(CENSUS.items())),
        )
        == original
    )
    assert (
        pair(districts_of_cells={c: d for c, d in DISTRICTS.items() if c != 17})
        == original
    )


@pytest.mark.parametrize(
    "target,expected",
    [
        ((1, 2, 4, 3), fit.PASS),  # rho = .8, inclusive
        ((2, 1, 4, 3), fit.OUT),  # rho = .6
        ((1, 1, 3, 4), fit.PASS),  # average ranks for a tie
    ],
)
def test_t4_existing_fit_judges(target, expected):
    zones = dict.fromkeys(range(1, 5), "41")
    counts = {1: 1, 2: 2, 3: 3, 4: 4}
    result = pair(
        placed=placed(counts, zones),
        zones_of_cells=zones,
        districts_of_cells={c: str(c) for c in counts},
        population_2020={"41": 10},
        census={str(i): n for i, n in enumerate(target, 1)},
    )
    assert (
        fit.fixed_outcome(result.check_id, result.observed, result.target) == expected
    )


@pytest.mark.parametrize("field", [f.name for f in fields(SourceChain)])
@pytest.mark.parametrize(
    "name,source", [("source", SOURCE), ("zone_source", ZONE_SOURCE)]
)
def test_t4_source_chain_each_part(name, source, field):
    with pytest.raises(holdouts.HoldoutError, match=r"^holdout_source$") as caught:
        pair(**{name: replace(source, **{field: " "})})
    assert caught.value.__cause__ is caught.value.__context__ is None


@pytest.mark.parametrize(
    "name,change",
    [
        ("source", None),
        ("zone_source", None),
        ("source", replace(SOURCE, source_id="zone_population")),
        ("zone_source", replace(ZONE_SOURCE, source_id="census_district_pop")),
        ("source", replace(SOURCE, period="2025")),
        ("zone_source", replace(ZONE_SOURCE, period="2025")),
        ("source", replace(SOURCE, sha256="x" * 64)),
        ("zone_source", replace(ZONE_SOURCE, retrieved="2025-02-29")),
    ],
)
def test_t4_wrong_source(name, change):
    with pytest.raises(holdouts.HoldoutError, match=r"^holdout_source$"):
        pair(**{name: change})


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"zones_of_cells": None}, "holdout_cells"),
        ({"zones_of_cells": {True: "41"}}, "holdout_cells"),
        ({"zones_of_cells": {11: "bad zone"}}, "holdout_cells"),
        ({"districts_of_cells": None}, "holdout_districts"),
        ({"districts_of_cells": {99: "syn-d1"}}, "holdout_districts"),
        ({"districts_of_cells": {11: " "}}, "holdout_districts"),
        ({"census": None}, "holdout_census"),
        ({"census": {"syn-d1": -1}}, "holdout_census"),
        ({"census": {"syn-d1": False}}, "holdout_census"),
        ({"census": {" ": 1}}, "holdout_census"),
        ({"population_2020": None}, "holdout_population"),
        ({"population_2020": {"41": -1}}, "holdout_population"),
        ({"population_2020": {"41": F(1)}}, "holdout_population"),
        ({"placed": None}, "holdout_placed"),
        ({"placed": replace(placed(), counts=(None,))}, "holdout_placed"),
        ({"placed": placed({999: 1}, {999: "41"})}, "holdout_placed"),
        ({"placed": placed({11: 1}, {11: "42"})}, "holdout_placed"),
        ({"placed": placed({11: -1})}, "holdout_placed"),
    ],
)
def test_t4_refusals(change, reason):
    error = None
    try:
        pair(**change)
    except Exception as caught:
        error = caught
    assert isinstance(error, holdouts.HoldoutError)
    assert error.args == (reason,)
    assert error.__cause__ is error.__context__ is None


def test_t5_hold_out_tolerances():
    body = (ROOT / "custodian/mobility/scorecard.yaml").read_bytes()
    rows = yaml.safe_load(body)["hold_out"]
    assert [r["identifier"] for r in rows] == ["H1", "H2", "H3"]
    assert [F(str(r["tolerance"])) for r in rows] == [F(4, 5), F(3, 5), F(3, 10)]
    assert tuple(F(str(r["tolerance"])) for r in rows) == (
        fit.FIT_H1_THRESHOLD,
        fit.FIT_H2_THRESHOLD,
        fit.FIT_H3_BAND,
    )
    for row in rows:
        assert row["kind"] == "hold_out"
        assert row["classification"] == "hold-out, not an anchor"
        assert row["source_anchors"]
        if row["identifier"] != "H3":
            assert row["tie_rule"] == "average_ranks"


def test_t5_reader_keeps_sections_separate():
    card = load_scorecard(ROOT / "custodian/mobility/scorecard.yaml")
    assert tuple(row.identifier for row in card.hold_out) == ("H1", "H2", "H3")
    assert tuple(row.identifier for row in card.calibration) == ("F19", "F20", "F21")
    assert tuple(row.identifier for row in card.cross_check) == ("X1",)
    assert scorecard_row(card, "H1") is card.hold_out[0]


def test_t5_reader_preserves_original_format(tmp_path):
    document = yaml.safe_load((ROOT / "custodian/mobility/scorecard.yaml").read_bytes())
    del document["hold_out"]
    path = tmp_path / "invented-original-scorecard.yaml"
    path.write_text(yaml.safe_dump(document))
    assert load_scorecard(path).hold_out == ()


@pytest.mark.parametrize(
    "change,reason",
    [
        ("missing", "missing_calibration"),
        ("unknown_section", "missing_calibration"),
        ("identifiers", "unknown_enum"),
        ("kind", "unknown_enum"),
        ("H1_ties", "unknown_enum"),
        ("H2_ties", "unknown_enum"),
    ],
)
def test_t5_reader_refusals(tmp_path, change, reason):
    document = yaml.safe_load((ROOT / "custodian/mobility/scorecard.yaml").read_bytes())
    if change == "missing":
        del document["cross_check"]
    elif change == "unknown_section":
        document["unknown"] = []
    elif change == "identifiers":
        document["hold_out"][0]["identifier"] = "H2"
    elif change == "kind":
        document["hold_out"][0]["kind"] = "calibration_fit"
    else:
        index = 0 if change == "H1_ties" else 1
        document["hold_out"][index]["tie_rule"] = "ordinal"
    path = tmp_path / "invented-scorecard.yaml"
    path.write_text(yaml.safe_dump(document))
    with pytest.raises(MobilityRefusal, match="^" + reason + "$"):
        load_scorecard(path)
