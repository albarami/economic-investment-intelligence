"""Cell resolution is read from the catalogue, not from in_greater_doha.

Decision record 0030 item 5: a resolution-9 cell outside Greater Doha is a
normal catalogue row. These tests use invented cells only.
"""

from pathlib import Path

from builders import GROUPS, MAIN_NUMBER, person, write_catalogue, write_register
from feed_builders import (
    CELL,
    DEST,
    ORIGIN,
    mobility_feed,
    register_feed,
    residence_feed,
    residence_row,
)

from eii_custodian.conformance import check_feed
from eii_custodian.conformance.report import Report

ABSENT = "99"


def _reasons(report: Report, rule_id: str) -> set[str]:
    return {entry.reason for entry in report.entries if entry.rule_id == rule_id}


def _register(tmp_path: Path, cells: Path) -> Report:
    main = tmp_path / "main.csv"
    centre = tmp_path / "centre.csv"
    write_register(main, (MAIN_NUMBER,))
    write_register(centre, ())
    bundle = register_feed(tmp_path / "register")
    return check_feed(
        bundle,
        "business_register.v1",
        main,
        centre,
        cells,
        None,
        GROUPS,
    )


def _residence(tmp_path: Path, cells: Path) -> Report:
    bundle = residence_feed(tmp_path / "residence", [residence_row()])
    return check_feed(
        bundle,
        "residence.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        cells,
    )


def _mobility(tmp_path: Path, cells: Path) -> Report:
    bundle = mobility_feed(tmp_path / "mobility")
    return check_feed(
        bundle,
        "mobility.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        cells,
        None,
        GROUPS,
    )


def test_register_resolution_nine_false_has_no_dat_51(tmp_path: Path) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((CELL, "9", "false"),))
    assert _reasons(_register(tmp_path, cells), "DAT-51") == set()


def test_residence_resolution_nine_false_has_no_dat_51(tmp_path: Path) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((CELL, "9", "false"),))
    assert _reasons(_residence(tmp_path, cells), "DAT-51") == set()


def test_presence_resolution_nine_false_has_no_cell_resolution(
    tmp_path: Path,
) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(
        cells,
        ((CELL, "9", "false"), (ORIGIN, "7", "false"), (DEST, "7", "false")),
    )
    assert "CELL_RESOLUTION" not in _reasons(_mobility(tmp_path, cells), "DAT-62")


def test_presence_resolution_eight_true_has_no_cell_resolution(
    tmp_path: Path,
) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(
        cells,
        ((CELL, "8", "true"), (ORIGIN, "7", "false"), (DEST, "7", "false")),
    )
    assert "CELL_RESOLUTION" not in _reasons(_mobility(tmp_path, cells), "DAT-62")


def test_register_cell_absent_from_catalogue_is_refused(tmp_path: Path) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((ABSENT, "9", "true"),))
    assert "CELL_NOT_IN_CATALOGUE" in _reasons(_register(tmp_path, cells), "DAT-51")


def test_residence_cell_absent_from_catalogue_is_refused(tmp_path: Path) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((ABSENT, "9", "true"),))
    assert "CELL_NOT_IN_CATALOGUE" in _reasons(_residence(tmp_path, cells), "DAT-51")


def test_mobility_cell_absent_from_catalogue_is_refused(tmp_path: Path) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((ORIGIN, "7", "false"), (DEST, "7", "false")))
    assert "CELL_NOT_IN_CATALOGUE" in _reasons(_mobility(tmp_path, cells), "DAT-62")


def test_register_resolution_ten_is_refused(tmp_path: Path) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((CELL, "10", "true"),))
    reasons = _reasons(_register(tmp_path, cells), "DAT-51")
    assert "CATALOGUE_RESOLUTION_MISSING" in reasons


def test_residence_resolution_ten_is_refused(tmp_path: Path) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((CELL, "10", "true"),))
    reasons = _reasons(_residence(tmp_path, cells), "DAT-51")
    assert "CATALOGUE_RESOLUTION_MISSING" in reasons


def test_mobility_resolution_ten_is_refused(tmp_path: Path) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(
        cells,
        ((CELL, "10", "true"), (ORIGIN, "7", "false"), (DEST, "7", "false")),
    )
    reasons = _reasons(_mobility(tmp_path, cells), "DAT-62")
    assert "CATALOGUE_RESOLUTION_MISSING" in reasons


def test_register_empty_flag_is_refused(tmp_path: Path) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((CELL, "9", ""),))
    reasons = _reasons(_register(tmp_path, cells), "DAT-51")
    assert "CATALOGUE_RESOLUTION_MISSING" in reasons


def test_residence_empty_flag_is_refused(tmp_path: Path) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((CELL, "9", ""),))
    reasons = _reasons(_residence(tmp_path, cells), "DAT-51")
    assert "CATALOGUE_RESOLUTION_MISSING" in reasons


def test_mobility_empty_flag_is_refused(tmp_path: Path) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(
        cells,
        ((CELL, "9", ""), (ORIGIN, "7", "false"), (DEST, "7", "false")),
    )
    reasons = _reasons(_mobility(tmp_path, cells), "DAT-62")
    assert "CATALOGUE_RESOLUTION_MISSING" in reasons


def test_presence_resolution_seven_is_refused(tmp_path: Path) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(
        cells,
        ((CELL, "7", "false"), (ORIGIN, "7", "false"), (DEST, "7", "false")),
    )
    assert "CELL_RESOLUTION" in _reasons(_mobility(tmp_path, cells), "DAT-62")


def test_origin_destination_resolution_nine_is_refused(tmp_path: Path) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(
        cells,
        ((CELL, "9", "true"), (ORIGIN, "9", "false"), (DEST, "7", "false")),
    )
    assert "CELL_RESOLUTION" in _reasons(_mobility(tmp_path, cells), "DAT-62")


# DAT-54 resolved share is 0.97 and share_below is strict.
# 97 of 100 sits on the threshold; 96 of 100 is one row under it.
_SHARE_ROWS = 100
_AT_THRESHOLD = 97
_ONE_UNDER = 96
_MARGIN_CELL = "51"


def _residence_rows(
    counting: int,
    *,
    margin_cell: str = "",
    margin: int = 0,
    unresolved: int = 0,
    unresolved_cell: str = "",
) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    index = 0
    for _ in range(counting):
        rows.append(residence_row(person_id=person(index)))
        index += 1
    for _ in range(margin):
        rows.append(residence_row(person_id=person(index), residence_cell=margin_cell))
        index += 1
    for _ in range(unresolved):
        rows.append(
            residence_row(
                person_id=person(index),
                residence_cell=unresolved_cell,
                cell_status="unresolved",
            )
        )
        index += 1
    return rows


def _checked(
    tmp_path: Path,
    cells: Path,
    rows: list[dict[str, str]],
    name: str = "residence",
) -> Report:
    bundle = residence_feed(tmp_path / name, rows)
    return check_feed(
        bundle,
        "residence.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        cells,
    )


def _margin_rows() -> list[dict[str, str]]:
    """96 rows on the ordinary cell, one on the margin cell, three unresolved."""
    return _residence_rows(
        _ONE_UNDER,
        margin_cell=_MARGIN_CELL,
        margin=_AT_THRESHOLD - _ONE_UNDER,
        unresolved=_SHARE_ROWS - _AT_THRESHOLD,
    )


def test_resolved_share_counts_resolution_nine_outside_greater_doha(
    tmp_path: Path,
) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((CELL, "9", "true"), (_MARGIN_CELL, "9", "false")))
    report = _checked(tmp_path, cells, _margin_rows())
    assert "QUALITY_SHARE_MISMATCH" not in _reasons(report, "DAT-54")


def test_resolved_share_counts_resolution_eight_inside_greater_doha(
    tmp_path: Path,
) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((CELL, "9", "true"), (_MARGIN_CELL, "8", "true")))
    report = _checked(tmp_path, cells, _margin_rows())
    assert "QUALITY_SHARE_MISMATCH" not in _reasons(report, "DAT-54")


def test_resolved_share_still_fails_when_the_margin_cell_is_absent(
    tmp_path: Path,
) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((CELL, "9", "true"),))
    report = _checked(tmp_path, cells, _margin_rows())
    assert "QUALITY_SHARE_MISMATCH" in _reasons(report, "DAT-54")


def test_resolved_share_still_fails_on_a_resolution_other_than_eight_or_nine(
    tmp_path: Path,
) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((CELL, "9", "true"), (_MARGIN_CELL, "7", "false")))
    report = _checked(tmp_path, cells, _margin_rows())
    assert "QUALITY_SHARE_MISMATCH" in _reasons(report, "DAT-54")


def test_resolved_share_still_fails_when_cell_status_alone_is_short(
    tmp_path: Path,
) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((CELL, "9", "true"),))
    rows = _residence_rows(
        _ONE_UNDER,
        unresolved=_SHARE_ROWS - _ONE_UNDER,
        unresolved_cell=CELL,
    )
    report = _checked(tmp_path, cells, rows)
    assert "QUALITY_SHARE_MISMATCH" in _reasons(report, "DAT-54")


def test_resolved_share_holds_at_97_of_100_and_fails_at_96(
    tmp_path: Path,
) -> None:
    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((CELL, "9", "true"),))
    at_threshold = _checked(
        tmp_path,
        cells,
        _residence_rows(
            _AT_THRESHOLD,
            unresolved=_SHARE_ROWS - _AT_THRESHOLD,
        ),
        "at",
    )
    one_under = _checked(
        tmp_path,
        cells,
        _residence_rows(
            _ONE_UNDER,
            unresolved=_SHARE_ROWS - _ONE_UNDER,
        ),
        "under",
    )
    assert "QUALITY_SHARE_MISMATCH" not in _reasons(at_threshold, "DAT-54")
    assert "QUALITY_SHARE_MISMATCH" in _reasons(one_under, "DAT-54")
