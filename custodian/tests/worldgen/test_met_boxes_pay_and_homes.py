"""Uncovered intake and linkage guards of the met S4-T03 boxes."""

from dataclasses import replace
from pathlib import Path

import pytest
from custodian.tests.linkage.test_refusals import _refuse
from custodian.tests.linkage.test_registration_joins import read_csv, replace_csv
from linkage_fixtures import (
    E_A,
    E_B,
    E_C,
    INVENTED_LINK_KEY,
    WORKER_NATIONALITIES,
    clean_world,
    link_work,
    one_establishment_world,
)

from eii_custodian.linkage import LinkageRefusal, link


@pytest.mark.parametrize(
    ("contract", "table", "column"),
    [
        ("wages.v1", "salary_file", "gender"),
        ("business_register.v1", "establishment", "sex"),
    ],
    ids=["salary-file-gender", "establishment-sex"],
)
def test_forbidden_person_attribute_in_a_feed_refuses_before_linked_output(
    tmp_path: Path, contract: str, table: str, column: str
) -> None:
    bundles, months = one_establishment_world(tmp_path / "inputs")
    control = link(
        bundles,
        months,
        INVENTED_LINK_KEY,
        tmp_path / "control",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "control"),
    )
    assert control.linked_job_months == control.linked_resident_months == 1

    bundle = bundles[contract]
    rows = read_csv(bundle / f"{table}.csv")
    rows[0][column] = "SYN invented attribute"
    replace_csv(bundle, table, rows)
    output = tmp_path / "refused"
    with pytest.raises(LinkageRefusal, match=r"^HEADER_OUTSIDE_SCHEMA$"):
        link(
            bundles,
            months,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            work_parent=link_work(output),
        )
    assert not output.exists()


def test_register_must_show_the_exact_establishments_of_a_legal_entity(
    tmp_path: Path,
) -> None:
    bundles, months = clean_world(tmp_path / "inputs")
    link(
        bundles,
        months,
        INVENTED_LINK_KEY,
        tmp_path / "control",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "control"),
    )
    entity, members = months[0].legal_entity_establishments[0]
    assert members == frozenset({E_B, E_C})
    replacement = (members - {E_C}) | {E_A}
    assert len(replacement) == len(members)
    wrong = replace(months[0], legal_entity_establishments=((entity, replacement),))
    assert _refuse(tmp_path, bundles, (wrong, *months[1:])) == "UNSHOWN_LEGAL_ENTITY"
