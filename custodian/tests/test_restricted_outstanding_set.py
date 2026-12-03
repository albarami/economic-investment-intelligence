"""Value-free inventory and documentation guards; no cache is read."""

import re
from pathlib import Path


def test_outstanding_set_is_pinned():
    from custodian.data_tests import restricted_cases as inventory

    assert inventory.outstanding() == {
        "C12-MTH-46:awaiting_routine",
        "H2:awaiting_expectation",
    }


def test_readme_set_b_matches_outstanding():
    from custodian.data_tests import restricted_cases as inventory

    lines = (
        (Path(__file__).resolve().parents[1] / "data_tests" / "README.md")
        .read_text()
        .splitlines()
    )
    anchor = next(
        (
            i
            for i, line in enumerate(lines)
            if line.endswith("The current full set is:")
        ),
        None,
    )
    assert anchor is not None, "set_b_anchor_missing"
    bullets = []
    for line in lines[anchor + 1 :]:
        if not line.strip() and not bullets:
            continue
        if not line.startswith("- "):
            break
        bullets.append(line)
    assert bullets, "set_b_list_empty"
    entries = []
    for bullet in bullets:
        match = re.search(r"`([^`\s:]+:[a-z_]+)`", bullet)
        assert match is not None, "set_b_entry_missing"
        entries.append(match.group(1))
    assert len(entries) == len(set(entries)), "set_b_duplicate"
    assert set(entries) == inventory.outstanding(), "set_b_inventory_mismatch"


def test_gis_cases_ready_on_their_own_recipe():
    from custodian.data_tests import restricted_cases as inventory

    for case_id, source in (
        ("GIS-ZONES", "gis_boundaries"),
        ("GIS-MUNICIPALITIES", "gis_municipalities"),
        ("GIS-DISTRICTS", "gis_districts"),
    ):
        case = inventory.case_by_id(case_id)
        assert case.status == "ready"
        assert case.recipe == ("boundary_finding_counts",)
        assert case.source_key == source
