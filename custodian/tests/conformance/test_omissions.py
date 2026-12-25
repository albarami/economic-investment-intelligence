"""A coverage gap stays null. A planted zero is refused."""

from pathlib import Path

from builders import CELL, person, write_bundle, write_catalogue


def _residence(directory: Path, gap: str) -> Path:
    rows = []
    for index in range(33):
        rows.append(
            {
                "as_of_date": "2026-01-31",
                "person_id": person(index),
                "residence_cell": CELL,
                "cell_status": "resolved",
                "housing_class": "family_housing",
            }
        )
    rows.append(
        {
            "as_of_date": "2026-01-31",
            "person_id": person(33),
            "residence_cell": gap,
            "cell_status": "unresolved",
            "housing_class": "family_housing",
        }
    )
    catalogue = directory.parent / "cells.csv"
    write_catalogue(catalogue, ((CELL, "9", "true"),))
    return write_bundle(directory, "residence.v1", {"residence": rows})


def test_a_gap_written_as_zero_is_refused(tmp_path: Path) -> None:
    from eii_custodian.conformance import check_feed

    bundle = _residence(tmp_path / "zero", "0")
    report = check_feed(
        bundle,
        "residence.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        tmp_path / "cells.csv",
    )
    assert report.verdict == "refuse"
    assert any(entry.reason == "OMISSION_AS_ZERO" for entry in report.entries)


def test_the_same_gap_as_null_with_a_reason_passes(tmp_path: Path) -> None:
    from eii_custodian.conformance import check_feed

    bundle = _residence(tmp_path / "null", "")
    report = check_feed(
        bundle,
        "residence.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        tmp_path / "cells.csv",
    )
    assert report.verdict == "pass"
    assert not any(entry.reason == "OMISSION_AS_ZERO" for entry in report.entries)
