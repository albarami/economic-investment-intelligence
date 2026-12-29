"""A missing or outside point keeps the bundle cell empty and is counted apart."""

from pathlib import Path

from custodian.tests.worldgen.invented_register import (
    stage_bundle,
    standin_bytes,
    write_activity_map,
)

from eii_custodian.worldgen.register.reader import read_registers


def test_no_point_and_outside_frame_leave_the_cell_empty(tmp_path: Path) -> None:
    bundle, pin, cells = stage_bundle(tmp_path)
    result = read_registers(bundle, pin, cells, write_activity_map(tmp_path))
    outside = next(row for row in result.rows if row.key == "701003")
    bare = next(row for row in result.rows if row.key == "70101")
    inside = next(row for row in result.rows if row.key == "701001")
    assert getattr(outside, "cell_gap", None) == "outside_frame"
    assert getattr(bare, "cell_gap", None) == "no_point"
    assert getattr(inside, "cell_gap", None) is None
    assert outside.cell is None
    assert bare.cell is None
    assert inside.cell is not None
    assert inside.cell in cells
    assert result.counts["outside_frame"] == 1
    assert result.counts["no_point"] == 1
    neighbour = next(iter(cells))
    assert outside.cell != neighbour
    assert bare.cell != neighbour


def test_two_outside_points_and_one_missing_point_are_counted_apart(
    tmp_path: Path,
) -> None:
    # Decision 0240, tests, item 4: with one and one an exchange of the two
    # counts is not seen. A second invented company stands outside the frame.
    biz, _fc = standin_bytes()
    lines = biz["establishments"].decode().splitlines(keepends=True)
    first = next(line for line in lines if ",701003," in line)
    second = (
        first.replace("f6a7b8c9d0e1f2a3b4c5", "f6a7b8c9d0e1f2a3b4c6")
        .replace(",701003,", ",701013,")
        .replace(",97106,", ",97116,")
    )
    assert second != first and second.count(",8,8,") == 1
    bundle, pin, cells = stage_bundle(
        tmp_path, biz_files={"establishments": "".join([*lines, second]).encode()}
    )
    result = read_registers(bundle, pin, cells, write_activity_map(tmp_path))
    cells_of = {row.key: row.cell for row in result.rows}
    assert [cells_of[key] for key in ("701003", "701013", "70101")] == [None] * 3
    assert cells_of["701001"] in cells
    assert result.counts["outside_frame"] == 2
    assert result.counts["no_point"] == 1
