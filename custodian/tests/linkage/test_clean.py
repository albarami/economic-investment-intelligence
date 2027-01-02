"""The clean stand-in world and the byte-identical report (A1-9)."""

import csv
import json
from collections.abc import Iterable
from pathlib import Path

from linkage_fixtures import (
    CELL_A,
    CELL_B,
    CELL_C,
    E_A,
    E_B,
    E_C,
    INVENTED_LINK_KEY,
    L_ONE,
    L_TWO,
    P_JOINER,
    P_LEAVER,
    P_STAYER,
    P_TWO,
    WORKER_NATIONALITIES,
    clean_world,
    link_work,
)

from eii_custodian.conformance.locate import repository_root
from eii_custodian.linkage import link
from eii_custodian.linkage.counts import count_linked
from eii_custodian.linkage.tokens import keyed_token

JOB_HEADER = (
    "month",
    "person_token",
    "group_token",
    "legal_entity_token",
    "establishment_token",
    "registered_cell",
    "occupation_code",
    "nationality_group",
    "net_salary",
    "basic_salary",
    "extra_income",
    "deductions",
    "working_days",
    "wage_status",
)
RESIDENT_HEADER = (
    "month",
    "person_token",
    "residence_cell",
    "cell_status",
    "housing_class",
    "group_token",
    "establishment_token",
    "net_salary",
)
# month, person, legal entity, establishment, cell, occupation, nationality,
# net, basic, extra, deductions, days. Eight rows a reader can count.
JOBS = (
    (
        "2026-01",
        P_STAYER,
        L_ONE,
        E_A,
        CELL_A,
        "1111",
        "invented_group_alpha",
        "3000.00",
        "2500.00",
        "0.00",
        "0.00",
        "20",
    ),
    (
        "2026-01",
        P_LEAVER,
        L_ONE,
        E_A,
        CELL_A,
        "1111",
        "invented_group_alpha",
        "2000.00",
        "1800.00",
        "0.00",
        "0.00",
        "20",
    ),
    (
        "2026-01",
        P_TWO,
        L_ONE,
        E_A,
        CELL_A,
        "1111",
        "invented_group_alpha",
        "4000.00",
        "3200.00",
        "0.00",
        "0.00",
        "20",
    ),
    (
        "2026-01",
        P_TWO,
        L_TWO,
        E_B,
        CELL_B,
        "2222",
        "invented_group_beta",
        "1500.00",
        "1400.00",
        "0.00",
        "0.00",
        "20",
    ),
    (
        "2026-02",
        P_STAYER,
        L_ONE,
        E_A,
        CELL_A,
        "1111",
        "invented_group_alpha",
        "3100.00",
        "2500.00",
        "0.00",
        "0.00",
        "20",
    ),
    (
        "2026-02",
        P_JOINER,
        L_TWO,
        E_C,
        CELL_C,
        "3333",
        "invented_group_alpha",
        "2500.00",
        "2200.00",
        "0.00",
        "0.00",
        "20",
    ),
    (
        "2026-02",
        P_TWO,
        L_ONE,
        E_A,
        CELL_A,
        "1111",
        "invented_group_alpha",
        "4000.00",
        "3200.00",
        "0.00",
        "0.00",
        "20",
    ),
    (
        "2026-02",
        P_TWO,
        L_TWO,
        E_B,
        CELL_B,
        "2222",
        "invented_group_beta",
        "5000.00",
        "4100.00",
        "0.00",
        "0.00",
        "20",
    ),
)
# Six resident rows: each person-month attaches to that person's higher net.
RESIDENTS = (
    ("2026-01", P_STAYER, CELL_A, L_ONE, E_A, "3000.00"),
    ("2026-01", P_LEAVER, CELL_B, L_ONE, E_A, "2000.00"),
    ("2026-01", P_TWO, CELL_C, L_ONE, E_A, "4000.00"),
    ("2026-02", P_STAYER, CELL_A, L_ONE, E_A, "3100.00"),
    ("2026-02", P_JOINER, CELL_C, L_TWO, E_C, "2500.00"),
    ("2026-02", P_TWO, CELL_B, L_TWO, E_B, "5000.00"),
)


def _read(path: Path) -> tuple[list[str], list[dict[str, str]]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.DictReader(handle)
        return list(reader.fieldnames or []), list(reader)


def _job_row(item: tuple[str, ...]) -> dict[str, str]:
    (
        month,
        person,
        legal,
        site,
        cell,
        occupation,
        nationality,
        net,
        basic,
        extra,
        deductions,
        days,
    ) = item
    return {
        "month": month,
        "person_token": keyed_token(INVENTED_LINK_KEY, "person", person),
        "group_token": keyed_token(INVENTED_LINK_KEY, "group", legal),
        "legal_entity_token": keyed_token(INVENTED_LINK_KEY, "legal_entity", legal),
        "establishment_token": keyed_token(INVENTED_LINK_KEY, "establishment", site),
        "registered_cell": cell,
        "occupation_code": occupation,
        "nationality_group": nationality,
        "net_salary": net,
        "basic_salary": basic,
        "extra_income": extra,
        "deductions": deductions,
        "working_days": days,
        "wage_status": "linked",
    }


def _resident_row(item: tuple[str, ...]) -> dict[str, str]:
    month, person, cell, legal, site, net = item
    return {
        "month": month,
        "person_token": keyed_token(INVENTED_LINK_KEY, "person", person),
        "residence_cell": cell,
        "cell_status": "resolved",
        "housing_class": "family_housing",
        "group_token": keyed_token(INVENTED_LINK_KEY, "group", legal),
        "establishment_token": keyed_token(INVENTED_LINK_KEY, "establishment", site),
        "net_salary": net,
    }


def test_a1_clean_two_months_match_hand_counted_rows(tmp_path: Path) -> None:
    """Criterion world: two months, a joiner, a leaver and two jobs."""
    bundles, structure = clean_world(tmp_path / "in")
    report = link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "out"),
    )
    job_header, jobs = _read(tmp_path / "out" / "linked_job_month.csv")
    home_header, homes = _read(tmp_path / "out" / "linked_resident_month.csv")
    expected_jobs = sorted(
        (_job_row(item) for item in JOBS),
        key=lambda row: (
            row["month"],
            row["person_token"],
            row["group_token"],
            row["establishment_token"],
        ),
    )
    expected_homes = sorted(
        (_resident_row(item) for item in RESIDENTS),
        key=lambda row: (row["month"], row["person_token"]),
    )
    assert job_header == list(JOB_HEADER)
    assert home_header == list(RESIDENT_HEADER)
    assert jobs == expected_jobs
    assert homes == expected_homes
    assert report.linked_job_months == count_linked(expected_jobs) == 8
    assert report.linked_resident_months == count_linked(expected_homes) == 6
    assert dict(report.unlinked) == {
        "DUPLICATE_MONTH_WAGE": 0,
        "EMPLOYER_ABSENT": 0,
        "MONTH_OUTSIDE_SPELL": 0,
        "RESIDENCE_WITHOUT_JOB": 0,
        "SPELL_WITHOUT_WAGE": 0,
        "WAGE_FILE_ABSENT": 0,
        "WAGE_WITHOUT_SPELL": 0,
    }
    # A spell restated in the next month's bundle is not a merge.
    assert report.merged_spells == 0
    assert report.combined_biweekly == 0
    assert report.deduplicated_rows == 0
    assert report.rejected_identifiers == 0


def test_a1_two_runs_are_byte_identical_and_the_report_holds_no_value(
    tmp_path: Path,
) -> None:
    """A1-9: the same bundles and key write the same bytes, and no field value."""
    bundles, structure = clean_world(tmp_path / "in")
    link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        tmp_path / "first",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "first"),
    )
    link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        tmp_path / "second",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "second"),
    )
    for name in (
        "linked_job_month.csv",
        "linked_resident_month.csv",
        "linkage_report.json",
    ):
        assert (tmp_path / "first" / name).read_bytes() == (
            tmp_path / "second" / name
        ).read_bytes()
    text = (tmp_path / "first" / "linkage_report.json").read_text(encoding="utf-8")
    assert "SYN-" not in text
    assert INVENTED_LINK_KEY.decode("ascii") not in text
    assert "3000.00" not in text
    assert "invented_group_alpha" not in text
    payload = json.loads(text)
    assert set(payload) == {
        "combined_biweekly",
        "deduplicated_rows",
        "linked_job_months",
        "linked_resident_months",
        "merged_spells",
        "rejected_identifiers",
        "unlinked",
    }


def test_a1_forbidden_attributes_absent_from_schemas_and_headers(
    tmp_path: Path,
) -> None:
    """Rule 10: neither linked table carries a forbidden person attribute."""
    forbidden = {
        "sex",
        "gender",
        "age",
        "name",
        "nationality",
        "citizenship",
        "ethnicity",
        "religion",
        "language",
    }

    def attributes(columns: Iterable[str]) -> set[str]:
        return {name for name in columns if forbidden & set(name.split("_"))}

    allowed = {"linked_job_month": {"nationality_group"}}
    root = repository_root() / "custodian" / "linkage"
    for name in ("linked_job_month.schema.json", "linked_resident_month.schema.json"):
        schema = json.loads((root / name).read_text(encoding="utf-8"))
        expected = allowed.get(name.split(".")[0], set())
        assert attributes(schema["properties"]) == expected
        assert schema["additionalProperties"] is False
    bundles, structure = clean_world(tmp_path / "in")
    link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "out"),
    )
    for name in ("linked_job_month.csv", "linked_resident_month.csv"):
        header, _rows = _read(tmp_path / "out" / name)
        assert attributes(header) == allowed.get(name.split(".")[0], set())
