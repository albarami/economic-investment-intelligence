"""An eligible figure outside the sample is still validated."""

from dataclasses import replace
from pathlib import Path

from custodian.tests.test_figure_draw import figures

from eii_custodian.publicdata.draw import draw, sample


def test_invalid_figure_outside_the_selection_is_refused(tmp_path: Path) -> None:
    rows = figures()
    chosen = set(sample([row.figure_id for row in rows], 17))
    outside = next(row.figure_id for row in rows if row.figure_id not in chosen)
    planted = [
        replace(row, value="NaN") if row.figure_id == outside else row for row in rows
    ]
    assert outside not in set(sample([row.figure_id for row in planted], 17))
    try:
        draw({"pub_invented": lambda: planted}, 17, tmp_path / "log.json")
    except ValueError as error:
        assert str(error) == "figure_invalid"
    else:
        raise AssertionError("figure_invalid expected")
