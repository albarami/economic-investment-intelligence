"""Whole-cell ownership and exact conservation: SYN-10, SYN-85."""

from dataclasses import fields
from decimal import Decimal
from typing import get_type_hints

import pytest
from hypothesis import given
from hypothesis import strategies as st

import h3
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.population_weights import Provenance, Weight, Weights


def weights(outside=False):
    rows = [
        Weight("wa_0_0", Decimal("1"), Decimal("2"), Decimal("1.0001")),
        Weight("wa_0_1", Decimal("1"), Decimal("2"), Decimal("2.0002")),
    ]
    if outside:
        rows.append(Weight("wa_1_0", Decimal("30"), Decimal("30"), Decimal("4")))
    return Weights(
        tuple(rows), Provenance("SYN-source", "2025", "SYN-hash", "SYN-manifest")
    )


def frame(resolution=9):
    return [
        {
            "cell": h3.str_to_int(h3.latlng_to_cell(2, 1, resolution)),
            "zone_code": "SYN-zone",
        }
    ]


def test_whole_cells_sum_into_their_base_cell():
    from eii_custodian.worldgen.population_weights import base_weights

    result = base_weights(weights(), frame())
    assert result.rows[0].weight == Decimal("3.0003")
    assert result.rows[0].zone == "SYN-zone"
    assert result.provenance == weights().provenance


def test_conservation_base_plus_left_out_equals_file_total():
    from eii_custodian.worldgen.population_weights import base_weights

    result = base_weights(weights(True), frame())
    assert (
        sum((row.weight for row in result.rows), Decimal(0)) + result.left_out_weight
        == result.total
    )
    assert result.total == Decimal("7.0003")
    assert result.left_out_count == 1
    assert result.left_out_weight == Decimal("4")


def test_result_fields_are_the_four_of_the_cube():
    from eii_custodian.mobility.models import CELL_KINDS, CellWeight
    from eii_custodian.worldgen.population_weights import BaseWeight

    assert [field.name for field in fields(BaseWeight)] == [
        field.name for field in fields(CellWeight)
    ]
    assert get_type_hints(BaseWeight) == get_type_hints(CellWeight)
    assert "residence" in CELL_KINDS


def test_a_cell_at_resolution_8_parent_is_found():
    from eii_custodian.worldgen.population_weights import base_weights

    result = base_weights(weights(), frame(8))
    assert result.rows[0].cell == frame(8)[0]["cell"]
    assert result.left_out_count == 0


def test_missing_base_cell_does_not_change_neighbour():
    from eii_custodian.worldgen.population_weights import base_weights

    assert (
        base_weights(weights(True), frame()).rows
        == base_weights(weights(), frame()).rows
    )


@pytest.mark.parametrize(
    "case,code",
    [
        ("empty", "weight_frame_empty"),
        ("duplicate", "weight_frame_duplicate"),
        ("zone", "weight_frame_zone"),
    ],
)
def test_frame_plants(case, code):
    from eii_custodian.worldgen.population_weights import base_weights

    rows = frame()
    if case == "empty":
        rows = []
    elif case == "duplicate":
        rows.append(rows[0].copy())
    else:
        rows[0].pop("zone_code")
    with pytest.raises(WorldRefusal, match=r"^" + code + "$"):
        base_weights(weights(), rows)


def test_zero_sum_base_cell_keeps_row():
    from eii_custodian.worldgen.population_weights import base_weights

    source = weights()
    zero = Weights(
        (Weight("wa_0_0", Decimal("1"), Decimal("2"), Decimal(0)),), source.provenance
    )
    assert base_weights(zero, frame()).rows[0].weight == 0


def test_base_sum_never_rounds_to_the_callers_precision():
    from decimal import localcontext

    from eii_custodian.worldgen.population_weights import base_weights

    with localcontext() as context:
        context.prec = 3
        result = base_weights(weights(True), frame())
    assert result.rows[0].weight == Decimal("3.0003")
    assert result.total == Decimal("7.0003")


@pytest.mark.parametrize("zone", [1, ""])
def test_frame_zone_type_and_empty(tmp_path, zone):
    from eii_custodian.worldgen.population_weights import base_weights

    rows = frame()
    rows[0]["zone_code"] = zone
    with pytest.raises(WorldRefusal, match=r"^weight_frame_zone$"):
        base_weights(weights(), rows)


def test_base_rows_are_sorted_by_cell():
    from eii_custodian.worldgen.population_weights import base_weights

    source = weights(True)
    second = {
        "cell": h3.str_to_int(h3.latlng_to_cell(30, 30, 9)),
        "zone_code": "SYN-other",
    }
    rows = [*frame(), second]
    result = base_weights(source, rows)
    assert [item.cell for item in result.rows] == sorted(row["cell"] for row in rows)


@given(st.data())
def test_drawn_grid_conserves_weight_in_any_order(data):
    from eii_custodian.publicdata.grids.collapse import collapse
    from eii_custodian.worldgen.population_weights import base_weights

    # Each disjoint location has two whole squares. At least one location
    # belongs to the frame and one is outside it, even in the smallest draw.
    levels = [data.draw(st.sampled_from((8, 9))), None]
    levels.extend(data.draw(st.lists(st.sampled_from((8, 9, None)), max_size=5)))
    grid, cells = [], []
    expected = {}
    outside = 0
    for index, level in enumerate(levels):
        fine = h3.latlng_to_cell(2, 1 + index, 9)
        lat, lon = h3.cell_to_latlng(fine)
        units = data.draw(st.lists(st.integers(0, 100000), min_size=4, max_size=4))
        for part, amount in enumerate(units):
            square, category = divmod(part, 2)
            grid.append(
                dict(
                    grid_key=f"wa_{index}_{square}",
                    lon=Decimal(str(lon)) + Decimal("0.0004") * (2 * square - 1),
                    lat=Decimal(str(lat)),
                    age_band="25",
                    sex=("female", "male")[category],
                    people=Decimal(amount).scaleb(-4),
                    period="2025",
                )
            )
        if level is None:
            outside += sum(units)
        else:
            cell = h3.str_to_int(h3.cell_to_parent(fine, level))
            zone = f"SYN-zone-{index}"
            cells.append({"cell": cell, "zone_code": zone})
            expected[cell, zone] = sum(units)

    # Use integer ten-thousandths of a person as an independent oracle.
    rows = collapse(data.draw(st.permutations(grid)))
    source = Weights(tuple(Weight(**row) for row in rows), weights().provenance)
    result = base_weights(
        Weights(tuple(data.draw(st.permutations(source.rows))), source.provenance),
        list(data.draw(st.permutations(cells))),
    )
    assert result == base_weights(source, cells)
    assert result.left_out_count == 2 * levels.count(None)
    assert result.left_out_weight * 10000 == outside
    assert {(r.cell, r.zone): r.weight * 10000 for r in result.rows} == expected
    assert sum(r.weight for r in result.rows) + result.left_out_weight == result.total
    assert result.total * 10000 == sum(expected.values()) + outside
