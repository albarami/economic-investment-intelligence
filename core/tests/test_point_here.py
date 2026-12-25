"""The pure parts of the answer at a pressed spot. Every row here is invented."""

import importlib
import importlib.util

import pytest

from eii_core.calc.point_reads import PointFeature, SourceRef

SOURCE = SourceRef("src-invented", "2026-01-02", None)
SQUARE = ((0.0, 0.0), (0.0, 1.0), (1.0, 1.0), (1.0, 0.0), (0.0, 0.0))
FAR = ((2.0, 3.0), (2.0, 4.0), (5.0, 4.0), (5.0, 3.0), (2.0, 3.0))


def pure():
    name = "eii_core.calc.point_here"
    assert importlib.util.find_spec(name) is not None, name + " is not there"
    return importlib.import_module(name)


def place(key, latitude, longitude=0.0):
    return PointFeature(key, None, None, latitude, longitude, SOURCE)


def test_box_of_takes_every_part_and_every_ring():
    assert pure().box_of(((SQUARE,), (FAR,))) == (0.0, 0.0, 5.0, 4.0)


@pytest.mark.parametrize("parts", [(), ((),), (((0.0, 0.0),),), "ring", None])
def test_box_of_refuses_what_is_no_outline(parts):
    module = pure()
    with pytest.raises(ValueError, match=r"^position_invalid$"):
        module.box_of(parts)


def test_holding_keeps_the_boundary_and_every_row_also_the_last():
    module = pure()
    boxes = module.TableBoxes.of(
        [
            ("first", module.box_of(((SQUARE,),))),
            ("far", module.box_of(((FAR,),))),
            ("last", module.box_of(((SQUARE,),))),
        ]
    )
    assert module.holding(boxes, 0.5, 0.5) == ("first", "last")
    assert module.holding(boxes, 1.0, 1.0) == ("first", "last")
    assert module.holding(boxes, 5.0, 3.0) == ("far",)
    assert module.holding(boxes, 1.5, 0.5) == ()
    assert len(boxes) == 3


def test_holding_refuses_a_repeated_key():
    module = pure()
    box = module.box_of(((SQUARE,),))
    with pytest.raises(ValueError, match=r"^feature_key_duplicate$"):
        module.TableBoxes.of([("same", box), ("same", box)])


def test_listed_nearest_first_orders_by_the_unrounded_distance_then_the_key():
    module = pure()
    rows = [
        place("b-far", 0.000901),
        place("z-near", 0.000900),
        place("a-tie", 0.000900),
        place("nearest", 0.0001),
    ]
    count, listed = module.listed_nearest_first((0.0, 0.0), rows, 50)
    assert count == 4
    assert [key for key, _unrounded, _shown in listed] == [
        "nearest",
        "a-tie",
        "z-near",
        "b-far",
    ]
    assert [shown for _key, _unrounded, shown in listed] == [11, 100, 100, 100]
    assert listed[1][1] == listed[2][1] < listed[3][1]


def test_listed_nearest_first_sends_the_limit_and_counts_every_row():
    module = pure()
    rows = [place(f"row-{index:02d}", 0.0001 * (index + 1)) for index in range(51)]
    count, listed = module.listed_nearest_first((0.0, 0.0), rows, 50)
    assert count == 51 and len(listed) == 50
    assert listed[-1][0] == "row-49"
    assert module.listed_nearest_first((0.0, 0.0), [], 50) == (0, ())


@pytest.mark.parametrize("limit", [0, -1, True, 1.5, None])
def test_listed_nearest_first_refuses_a_limit_that_is_no_count(limit):
    module = pure()
    with pytest.raises(ValueError, match=r"^limit_invalid$"):
        module.listed_nearest_first((0.0, 0.0), [place("a", 0.1)], limit)


def test_newest_total_adds_the_rows_of_the_newest_period_alone():
    module = pure()
    rows = [("2025-05", 15), ("2024-05", 99), ("2025-05", 27)]
    assert module.newest_total(rows) == ("2025-05", 42)
    assert module.newest_total([]) is None


@pytest.mark.parametrize("count", [1.5, "3", None, True, -1])
def test_newest_total_refuses_a_count_that_is_no_whole_number(count):
    module = pure()
    with pytest.raises(ValueError, match=r"^count_invalid$"):
        module.newest_total([("2025-05", 15), ("2025-05", count)])
