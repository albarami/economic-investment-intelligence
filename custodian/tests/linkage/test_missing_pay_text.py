"""A missing pay amount stops the link; no other amount stands in for it (S4-T03)."""

from pathlib import Path

import pytest
from linkage_fixtures import (
    E_A,
    INVENTED_LINK_KEY,
    P_STAYER,
    WORKER_NATIONALITIES,
    link_work,
    one_establishment_world,
    salary_file,
    salary_record,
)

from eii_custodian.linkage import LinkageRefusal, link

AMOUNTS = {
    "net": "1500.00",
    "basic": "1200.00",
    "extra": "100.00",
    "deductions": "50.00",
}


@pytest.mark.parametrize("missing", [None, *AMOUNTS])
@pytest.mark.parametrize(("records", "at"), [(1, 1), (2, 1), (2, 2)])
def test_a_missing_amount_is_never_filled_from_another(
    tmp_path: Path, records: int, at: int, missing: str | None
) -> None:
    """One monthly record, and either half of a month that is paid twice."""
    frequency = "M" if records == 1 else "B"
    rows = []
    for index in range(1, records + 1):
        amounts = dict(AMOUNTS)
        if missing is not None and index == at:
            amounts[missing] = ""
        rows.append(
            salary_record(
                index, "1", P_STAYER, frequency=frequency, days="10", **amounts
            )
        )
    files = [
        dict(
            salary_file(index, E_A, "2026-01", "1500.00", "1"),
            file_created_at=f"2026-01-{index * 14:02d}T00:00:00Z",
        )
        for index in range(1, records + 1)
    ]
    bundles, structure = one_establishment_world(
        tmp_path / "in", files=files, records=rows
    )
    out = tmp_path / "out"
    if missing is None:
        report = link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            out,
            WORKER_NATIONALITIES,
            work_parent=link_work(out),
        )
        assert report.linked_job_months == 1
        return
    with pytest.raises(LinkageRefusal, match=r"^MONEY_TEXT$"):
        link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            out,
            WORKER_NATIONALITIES,
            work_parent=link_work(out),
        )
    assert not out.exists() or not list(out.iterdir())
