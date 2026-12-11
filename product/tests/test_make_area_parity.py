"""The parity guard. The second engine is a stand-in, so this is not two-engine parity."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from product.tests.make_area_support import (
    FRAME,
    ORIGIN,
    RELEASE_ID,
    SHAPE_INSIDE,
    StandInStore,
    box_route,
    context,
    geometry_rows,
    write_database,
)

from eii_core.grid import base_cell
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.parity import ToolDescriptor, run_parity
from eii_product.store.protocol import StoreRefusal
from eii_product.store.registry import PACKAGED
from eii_product.tools.areas import canonical_json
from eii_product.tools.make_area import QUERY_NAMES, make_area
from eii_product.tools.registry import (
    descriptor,
    parity_cases,
    require_cases,
    tool_keys,
)


def _round_fact(value, places):
    del value, places
    raise AssertionError("round_fact called")


def _payloads_equal(left: bytes, right: bytes) -> None:
    assert left == right


def _open(tmp_path: Path):
    path = tmp_path / "parity.duckdb"
    write_database(path)
    embedded = EmbeddedStore(path, RELEASE_ID, PACKAGED)
    stand_in = StandInStore(PACKAGED, geometry_rows())
    ctx = context(PACKAGED, routing=box_route)
    return embedded, stand_in, ctx


def test_registry_is_closed_and_holds_make_area() -> None:
    assert tool_keys() == ("make_area",)
    cases = parity_cases(SHAPE_INSIDE)
    assert {case.tool for case in cases} == {"make_area"}
    assert all(case.tool == "make_area" for case in cases)


def test_tool_without_a_parity_case_fails_the_registry_test() -> None:
    other = ToolDescriptor("other_tool", descriptor(context(PACKAGED), []).run, ())
    with pytest.raises(StoreRefusal, match="tool case missing"):
        require_cases((other,), ())


def test_make_area_guard_parity_on_a_stand_in_second_engine(tmp_path: Path) -> None:
    embedded, stand_in, ctx = _open(tmp_path)
    payloads: list[bytes] = []
    try:
        result = run_parity(
            (embedded, stand_in),
            (descriptor(ctx, payloads),),
            parity_cases(SHAPE_INSIDE),
            PACKAGED,
            unit_precision={},
            round_fact=_round_fact,
        )
    finally:
        embedded.close()
    assert result.coverage.passed
    assert len(payloads) == 6
    for index in range(0, 6, 2):
        _payloads_equal(payloads[index], payloads[index + 1])
    names = set(result.traces["embedded"]) | set(result.traces["postgres"])
    assert set(QUERY_NAMES) <= names


def test_a_case_set_that_skips_a_query_fails_coverage(tmp_path: Path) -> None:
    embedded, stand_in, ctx = _open(tmp_path)
    cases = tuple(
        case
        for case in parity_cases(SHAPE_INSIDE)
        if "place_key" not in dict(case.inputs)
    )
    try:
        with pytest.raises(StoreRefusal, match="query not executed"):
            run_parity(
                (embedded, stand_in),
                (descriptor(ctx, []),),
                cases,
                PACKAGED,
                unit_precision={},
                round_fact=_round_fact,
            )
    finally:
        embedded.close()


def test_a_query_the_tool_does_not_own_is_refused(tmp_path: Path) -> None:
    embedded, stand_in, ctx = _open(tmp_path)
    built = descriptor(ctx, [])
    short = ToolDescriptor(built.key, built.run, built.queries[:2])
    try:
        with pytest.raises(StoreRefusal, match="query not owned"):
            run_parity(
                (embedded, stand_in),
                (short,),
                parity_cases(SHAPE_INSIDE)[:1],
                PACKAGED,
                unit_precision={},
                round_fact=_round_fact,
            )
    finally:
        embedded.close()


def test_one_changed_cell_fails_the_case(tmp_path: Path) -> None:
    embedded, _stand_in, ctx = _open(tmp_path)
    origin = base_cell(float(ORIGIN[0]), float(ORIGIN[1]), FRAME)
    rows = geometry_rows()
    rows["make_area_grid_cells"] = tuple(
        row for row in rows["make_area_grid_cells"] if row[0] != origin
    )
    changed = StandInStore(PACKAGED, rows)
    payloads: list[bytes] = []
    try:
        run_parity(
            (embedded, changed),
            (descriptor(ctx, payloads),),
            parity_cases(SHAPE_INSIDE)[:1],
            PACKAGED,
            unit_precision={},
            round_fact=_round_fact,
        )
    finally:
        embedded.close()
    with pytest.raises(AssertionError):
        _payloads_equal(payloads[0], payloads[1])


def test_one_changed_outline_vertex_fails_the_case(tmp_path: Path) -> None:
    path = tmp_path / "outline.duckdb"
    write_database(path)
    store = EmbeddedStore(path, RELEASE_ID, PACKAGED)
    request = {"place_key": "SYN-pin", "mode": "walk", "cutoff": 5}
    try:
        first = canonical_json(
            make_area(store, request, context(PACKAGED, routing=box_route)).payload
        )

        def shifted(mode, minutes, latitude, longitude):
            ring = list(box_route(mode, minutes, latitude, longitude))
            ring[1] = (ring[1][0], ring[1][1] + Decimal("0.00002"))
            return tuple(ring)

        second = canonical_json(
            make_area(store, request, context(PACKAGED, routing=shifted)).payload
        )
    finally:
        store.close()
    _payloads_equal(first, first)
    with pytest.raises(AssertionError):
        _payloads_equal(first, second)
