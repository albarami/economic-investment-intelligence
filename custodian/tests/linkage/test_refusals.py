"""Entry refusals and the register structure the caller must show."""

import hashlib
import json
from collections.abc import Callable
from pathlib import Path

import pytest
from builders import write_bundle
from feed_builders import presence_row
from linkage_fixtures import (
    E_A,
    E_B,
    E_C,
    G_ONE,
    INVENTED_LINK_KEY,
    L_ONE,
    L_TWO,
    P_STAYER,
    WORKER_NATIONALITIES,
    link_work,
    one_establishment_world,
    register_rows,
    residence,
    salary_file,
    salary_record,
    shown_months,
    spell,
    write_feeds,
)

from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.linkage import LinkageRefusal, link
from eii_custodian.linkage.tokens import keyed_token


def _refuse(
    tmp_path: Path, bundles: dict[str, Path], structure: tuple[RegisterMonth, ...]
) -> str:
    output = tmp_path / "out"
    output.mkdir()
    with pytest.raises(LinkageRefusal) as caught:
        link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            work_parent=link_work(output),
        )
    assert list(output.iterdir()) == []
    return caught.value.reason


def test_dat01_tst31_ambiguous_registration_writes_no_table(tmp_path: Path) -> None:
    """DAT-01: a wage file keyed by a two-establishment entity stops the run."""
    legal, sites, activities = register_rows(("2026-01",))
    bundles = write_feeds(
        tmp_path / "in",
        legal=legal,
        sites=sites,
        activities=activities,
        spells=[spell("2026-01", P_STAYER, E_B)],
        files=[salary_file(1, L_TWO, "2026-01", "3000.00", "1")],
        records=[salary_record(1, "1", P_STAYER)],
        homes=[residence("2026-01", P_STAYER, "43")],
        period="2026-01/2026-01",
    )
    reason = _refuse(tmp_path, bundles, shown_months(("2026-01",)))
    assert reason == "AMBIGUOUS_REGISTRATION"


@pytest.mark.parametrize(
    "lost,column,value",
    [
        ({E_C}, "registration_number", "N/A"),
        ({E_C}, "registration_number", ""),
        ({E_B}, "registration_number", "N/A"),
        ({E_B, E_C}, "registration_number", "N/A"),
        ({E_C}, "establishment_id", "N/A"),
    ],
)
@pytest.mark.parametrize("spelling", [str, str.lower, " {} ".format])
def test_dat01_a_rejected_member_still_makes_the_entity_ambiguous(
    tmp_path: Path,
    lost: set[str],
    column: str,
    value: str,
    spelling: Callable[[str], str],
) -> None:
    """DAT-01: a member that intake rejects does not leave an entity of one."""
    legal, sites, activities = register_rows(("2026-01",))
    for row in sites:
        if row["establishment_id"] in lost:
            row[column] = value
            row["legal_entity_id"] = spelling(row["legal_entity_id"])
    bundles = write_feeds(
        tmp_path / "in",
        legal=legal,
        sites=sites,
        activities=activities,
        spells=[spell("2026-01", P_STAYER, E_B)],
        files=[salary_file(1, L_TWO, "2026-01", "3000.00", "1")],
        records=[salary_record(1, "1", P_STAYER)],
        homes=[residence("2026-01", P_STAYER, "43")],
        period="2026-01/2026-01",
    )
    reason = _refuse(tmp_path, bundles, shown_months(("2026-01",)))
    assert reason == "AMBIGUOUS_REGISTRATION"


def test_dat01_a_shared_entity_is_ambiguous_in_its_own_month_only(
    tmp_path: Path,
) -> None:
    """DAT-01: two members in January do not refuse the one of February."""
    months = ("2026-01", "2026-02")
    legal, sites, activities = register_rows(months)
    kept = []
    for row in sites:
        if row["establishment_id"] == E_C:
            if row["as_of_date"].startswith("2026-02"):
                continue
            row["registration_number"] = "N/A"
        kept.append(row)
    bundles = write_feeds(
        tmp_path / "in",
        legal=legal,
        sites=kept,
        activities=activities,
        spells=[spell("2026-02", P_STAYER, E_B)],
        files=[salary_file(1, L_TWO, "2026-02", "3000.00", "1")],
        records=[salary_record(1, "1", P_STAYER)],
        homes=[residence("2026-02", P_STAYER, "43")],
        period="2026-01/2026-02",
    )
    report = link(
        bundles,
        shown_months(months),
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "out"),
    )
    text = (tmp_path / "out" / "linked_job_month.csv").read_text(encoding="utf-8")
    assert keyed_token(INVENTED_LINK_KEY, "establishment", E_B) in text
    assert report.linked_job_months == 1
    assert report.rejected_identifiers == 1


def test_dat01_legal_entity_of_one_establishment_links(tmp_path: Path) -> None:
    """DAT-01: the same file keyed by a one-establishment entity links."""
    bundles, structure = one_establishment_world(tmp_path / "in", employer=L_ONE)
    report = link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "out"),
    )
    text = (tmp_path / "out" / "linked_job_month.csv").read_text(encoding="utf-8")
    assert keyed_token(INVENTED_LINK_KEY, "establishment", E_A) in text
    assert report.linked_job_months == 1


def test_amendment_clause3_unshown_legal_entity_is_refused(tmp_path: Path) -> None:
    """A legal entity whose establishments are not shown together is refused."""
    legal, sites, activities = register_rows(("2026-01",))
    bundles = write_feeds(
        tmp_path / "in",
        legal=legal,
        sites=sites,
        activities=activities,
        spells=[spell("2026-01", P_STAYER, E_A)],
        files=[salary_file(1, E_A, "2026-01", "3000.00", "1")],
        records=[salary_record(1, "1", P_STAYER)],
        homes=[residence("2026-01", P_STAYER, "42")],
        period="2026-01/2026-01",
    )
    structure = shown_months(("2026-01",), legal=((L_TWO, frozenset({E_B})),))
    assert _refuse(tmp_path, bundles, structure) == "UNSHOWN_LEGAL_ENTITY"


def test_amendment_clause3_unshown_group_is_refused(tmp_path: Path) -> None:
    """A non-null group_id the structure does not show is refused."""
    legal = [
        {
            "as_of_date": "2026-01-31",
            "legal_entity_id": L_ONE,
            "group_id": G_ONE,
        }
    ]
    sites = [
        {
            "as_of_date": "2026-01-31",
            "establishment_id": E_A,
            "legal_entity_id": L_ONE,
            "registration_number": "REG-ALPHA",
            "trade_name": "FIRM-A",
            "address_status": "resolved",
            "registered_cell": "42",
        }
    ]
    from feed_builders import activity

    bundles = write_feeds(
        tmp_path / "in",
        legal=legal,
        sites=sites,
        activities=[activity("2026-01-31", establishment_id=E_A)],
        spells=[spell("2026-01", P_STAYER, E_A)],
        files=[salary_file(1, E_A, "2026-01", "3000.00", "1")],
        records=[salary_record(1, "1", P_STAYER)],
        homes=[residence("2026-01", P_STAYER, "42")],
        period="2026-01/2026-01",
    )
    structure = (RegisterMonth("2026-01", frozenset({E_A}), (), frozenset()),)
    assert _refuse(tmp_path, bundles, structure) == "UNSHOWN_GROUP"


def test_amendment_clause3_shown_group_uses_the_group_identifier(
    tmp_path: Path,
) -> None:
    """A shown non-null group_id is the group that is tokenised."""
    from feed_builders import activity

    bundles = write_feeds(
        tmp_path / "in",
        legal=[
            {
                "as_of_date": "2026-01-31",
                "legal_entity_id": L_ONE,
                "group_id": G_ONE,
            }
        ],
        sites=[
            {
                "as_of_date": "2026-01-31",
                "establishment_id": E_A,
                "legal_entity_id": L_ONE,
                "registration_number": "REG-ALPHA",
                "trade_name": "FIRM-A",
                "address_status": "resolved",
                "registered_cell": "42",
            }
        ],
        activities=[activity("2026-01-31", establishment_id=E_A)],
        spells=[spell("2026-01", P_STAYER, E_A)],
        files=[salary_file(1, E_A, "2026-01", "3000.00", "1")],
        records=[salary_record(1, "1", P_STAYER)],
        homes=[residence("2026-01", P_STAYER, "42")],
        period="2026-01/2026-01",
    )
    structure = (
        RegisterMonth(
            "2026-01",
            frozenset({E_A}),
            (),
            frozenset({frozenset({E_A})}),
        ),
    )
    link(
        bundles,
        structure,
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "out"),
    )
    text = (tmp_path / "out" / "linked_job_month.csv").read_text(encoding="utf-8")
    assert keyed_token(INVENTED_LINK_KEY, "group", G_ONE) in text
    assert keyed_token(INVENTED_LINK_KEY, "group", L_ONE) not in text


def test_amendment_clause3_absent_structure_is_refused(tmp_path: Path) -> None:
    """An absent structure is refused while a multi-establishment entity exists."""
    legal, sites, activities = register_rows(("2026-01",))
    bundles = write_feeds(
        tmp_path / "in",
        legal=legal,
        sites=sites,
        activities=activities,
        spells=[spell("2026-01", P_STAYER, E_A)],
        files=[salary_file(1, E_A, "2026-01", "3000.00", "1")],
        records=[salary_record(1, "1", P_STAYER)],
        homes=[residence("2026-01", P_STAYER, "42")],
        period="2026-01/2026-01",
    )
    assert _refuse(tmp_path, bundles, ()) == "REGISTER_STRUCTURE_ABSENT"


def test_prv99_mobility_manifest_is_refused(tmp_path: Path) -> None:
    """PRV-99: a manifest that names mobility.v1 never enters linkage."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    bundles["employment.v1"] = write_bundle(
        tmp_path / "mobility",
        "mobility.v1",
        {"presence_hourly": [presence_row()]},
    )
    assert _refuse(tmp_path, bundles, structure) == "CONTRACT_REFUSED"


def test_dat09_table_changed_after_its_manifest_is_refused(tmp_path: Path) -> None:
    """DAT-09: a table whose bytes no longer match the manifest is refused."""
    bundles, structure = one_establishment_world(tmp_path / "in")
    table = bundles["employment.v1"] / "employment_spell.csv"
    table.write_bytes(table.read_bytes() + b"\n")
    digest = hashlib.sha256(table.read_bytes()).hexdigest()
    manifest = json.loads(
        (bundles["employment.v1"] / "feed_manifest.json").read_text(encoding="utf-8")
    )
    stored = manifest["tables"][0]["sha256"]
    assert digest != stored
    assert _refuse(tmp_path, bundles, structure) == "HASH_MISMATCH"


def _extra(tmp_path: Path, contract: str, table: str, column: str) -> str:
    bundles, structure = one_establishment_world(
        tmp_path / "in",
        extra_columns={contract: {table: (column,)}},
    )
    return _refuse(tmp_path, bundles, structure)


def test_prv97_bank_field_on_a_wage_row_stops_before_rows(tmp_path: Path) -> None:
    """PRV-97: a bank field on a wage row stops the build before a row is read."""
    assert _extra(tmp_path, "wages.v1", "salary_record", "worker_bank") == (
        "HEADER_OUTSIDE_SCHEMA"
    )


def test_prv97_name_field_on_a_wage_row_stops_before_rows(tmp_path: Path) -> None:
    """PRV-97: a name field on a wage row stops the build before a row is read."""
    assert _extra(tmp_path, "wages.v1", "salary_record", "worker_name") == (
        "HEADER_OUTSIDE_SCHEMA"
    )


def test_prv97_address_column_on_a_residence_row_stops_before_rows(
    tmp_path: Path,
) -> None:
    """PRV-97: an address column on a residence row stops the build."""
    assert _extra(tmp_path, "residence.v1", "residence", "address") == (
        "HEADER_OUTSIDE_SCHEMA"
    )


def test_prv97_coordinate_column_on_a_residence_row_stops_before_rows(
    tmp_path: Path,
) -> None:
    """PRV-97: a coordinate column on a residence row stops the build."""
    assert _extra(tmp_path, "residence.v1", "residence", "latitude") == (
        "HEADER_OUTSIDE_SCHEMA"
    )


def test_prv97_worksite_cell_on_an_employment_row_stops_before_rows(
    tmp_path: Path,
) -> None:
    """PRV-97 and DAT-33: a worksite cell on an employment row stops the build."""
    assert _extra(tmp_path, "employment.v1", "employment_spell", "worksite_cell") == (
        "HEADER_OUTSIDE_SCHEMA"
    )
