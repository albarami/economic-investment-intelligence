"""Equal latest rates retain deterministic, lossless text at both grains."""

import csv
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import pytest
from linkage_fixtures import (
    E_B,
    E_C,
    INVENTED_LINK_KEY,
    P_STAYER,
    WORKER_NATIONALITIES,
    link_work,
    register_rows,
    salary_file,
    salary_record,
    shown_months,
    spell,
    write_feeds,
)

from eii_custodian.linkage import link
from eii_custodian.linkage.wages import latest_basic, money_text


@pytest.mark.parametrize(
    ("grain", "texts", "expected"),
    [
        ("establishment", ("3.0", "3.00"), "3.0"),
        ("group", ("3.0", "3.00"), "3.0"),
        ("group", ("03.00", "3.0"), "3.0"),
        ("group", ("03.0", "3.0"), "03.0"),
    ],
)
def test_equal_latest_text_and_rows_ignore_input_order(
    tmp_path: Path, grain: str, texts: tuple[str, str], expected: str
) -> None:
    legal, sites, activities = register_rows(("2026-01",))
    employers = (E_B, E_B) if grain == "establishment" else (E_B, E_C)
    spells = [spell("2026-01", P_STAYER, employer) for employer in set(employers)]
    files = [
        dict(
            salary_file(index, employer, "2026-01", "5.00", "1"),
            file_created_at="2026-01-31T00:00:00Z",
        )
        for index, employer in enumerate(employers, 1)
    ]
    records = [
        salary_record(index, "1", P_STAYER, frequency="B", net="5.00", basic=text)
        for index, text in enumerate(texts, 1)
    ]
    outputs = []
    for label, order in (("forward", 1), ("reverse", -1)):
        root = tmp_path / label
        bundles = write_feeds(
            root / "in",
            legal=legal,
            sites=sites,
            activities=activities,
            spells=spells[::order],
            files=files[::order],
            records=records[::order],
            homes=[],
            period="2026-01/2026-01",
        )
        link(
            bundles,
            shown_months(("2026-01",)),
            INVENTED_LINK_KEY,
            root / "out",
            WORKER_NATIONALITIES,
            work_parent=link_work(root / "out"),
        )
        with (root / "out" / "linked_job_month.csv").open(newline="") as handle:
            outputs.append(list(csv.DictReader(handle)))
    assert outputs[0][0]["basic_salary"] == outputs[1][0]["basic_salary"]
    assert outputs[0] == outputs[1]
    assert outputs[0][0]["basic_salary"] == expected


def test_representation_selection_is_lossless_beyond_contract_scale() -> None:
    instant = datetime.fromisoformat("2026-01-31T00:00:00Z")
    for texts in (("3.0010", "3.00100"), ("3.00100", "3.0010")):
        value, selected = latest_basic(tuple(map(Decimal, texts)), (instant, instant))
        assert money_text(value) == "3.0010"
        assert value == Decimal("3.001")
        assert selected == instant
