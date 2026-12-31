"""A missing or outside point keeps the bundle cell empty and is counted apart."""

from pathlib import Path

from custodian.tests.worldgen.invented_register import stage_bundle, write_activity_map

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
