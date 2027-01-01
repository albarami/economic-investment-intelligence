"""Release-boundary flow units, with invented cells and municipalities only.

No program releases a flow yet; S5-T09 has to pass this check.
"""

from pathlib import Path

import pytest
from builders import write_release
from hypothesis import given, settings
from hypothesis import strategies as st
from release_builders import POINT, release_pairs, release_unit_row

from eii_custodian.conformance.models import ReleaseDependencies
from eii_custodian.conformance.release_pass import REQUIRED_ARTEFACTS, structural_rules
from eii_custodian.conformance.tally import Tally


def _tables(table: str = "flow_hourly") -> dict[str, list[dict[str, str]]]:
    units = [
        {
            **release_unit_row(f"unit-{side}"),
            "partition_id": "fl_r7",
            "unit_kind": "merged",
            "resolution": "7",
            "municipality_code": municipality,
        }
        for side, municipality in (("origin", "M-ALPHA"), ("destination", "M-BETA"))
    ]
    grid = [
        {
            "cell": cell,
            "resolution": "9",
            "parent_r7": "7",
            "in_greater_doha": "true",
            "zone_code": "Z-INVENTED",
            "district_key": "",
            "municipality_code": municipality,
            "geometry": POINT,
        }
        for cell, municipality in (
            ("41", "M-ALPHA"),
            ("42", "M-ALPHA"),
            ("43", "M-BETA"),
            ("44", "M-BETA"),
        )
    ]
    members = [
        {"unit_id": unit, "cell": cell}
        for unit, cells in (
            ("unit-origin", ("41", "42")),
            ("unit-destination", ("43", "44")),
        )
        for cell in cells
    ]
    row = {
        "origin_unit_id": "unit-origin",
        "destination_unit_id": "unit-destination",
        "day_type": "weekday",
        "hour": "8",
        "summer": "false",
    }
    if table == "flow_hourly":
        row["estimate"] = "2"
    else:
        # A withheld split may stand without a published flow parent. This makes
        # the split's own endpoint check independent of flow_hourly's check.
        row.update(
            split_kind="age_band",
            split_value="15-24",
            status="withheld",
            count="",
            suppression_reason_code="BELOW_PANEL_MINIMUM",
        )
    return {
        "release_unit": units,
        "unit_member": members,
        "grid_cell": grid,
        table: [row],
    }


FAULTS = (
    ("small_cell", "DAT-73", "FLOW_PARTITION"),
    ("whole_hexagon", "DAT-73", "FLOW_MEMBER_MUNICIPALITY"),
    ("two_parents", "DAT-73", "FLOW_MEMBER_PARENT"),
    ("empty", "DAT-73", "FLOW_MEMBERS_EMPTY"),
    ("missing_cell", "DAT-73", "FLOW_MEMBER_ABSENT"),
    ("withheld", "DAT-72", "UNIT_WITHHELD"),
    ("shared_cell", "DAT-73", "FLOW_MEMBER_SHARED"),
    ("duplicate_intersection", "DAT-73", "FLOW_INTERSECTION_DUPLICATE"),
    ("incomplete", "DAT-73", "FLOW_INTERSECTION_INCOMPLETE"),
    ("resolution", "DAT-73", "FLOW_RESOLUTION"),
    ("municipality", "DAT-73", "FLOW_MUNICIPALITY"),
)


def _fault(tables: dict[str, list[dict[str, str]]], side: str, fault: str) -> None:
    unit = next(
        row for row in tables["release_unit"] if row["unit_id"] == f"unit-{side}"
    )
    members = tables["unit_member"]
    own = [row for row in members if row["unit_id"] == unit["unit_id"]]
    cell = next(row for row in tables["grid_cell"] if row["cell"] == own[0]["cell"])
    if fault == "small_cell":
        unit.update(partition_id="px_base", resolution="9", unit_kind="cell")
        members.remove(own[0])
    elif fault == "whole_hexagon":
        cell["municipality_code"] = "M-CROSS"
    elif fault == "two_parents":
        cell["parent_r7"] = "6"
    elif fault == "empty":
        tables["unit_member"] = [row for row in members if row not in own]
    elif fault == "missing_cell":
        own[0]["cell"] = "45"
    elif fault == "withheld":
        unit.update(status="withheld", suppression_reason_code="EMPLOYER_DOMINANCE")
    elif fault in {"shared_cell", "duplicate_intersection"}:
        tables["release_unit"].append({**unit, "unit_id": "unit-extra"})
        if fault == "shared_cell":
            members.append({**own[0], "unit_id": "unit-extra"})
        else:
            own[0]["unit_id"] = "unit-extra"
    elif fault == "incomplete":
        members.remove(own[0])
    elif fault == "resolution":
        unit["resolution"] = "9"
    elif fault == "municipality":
        unit["municipality_code"] = ""
    else:
        raise AssertionError(fault)


@pytest.mark.parametrize("table", ("flow_hourly", "flow_split"))
def test_a_border_parent_is_released_as_two_municipality_intersections(
    tmp_path: Path, table: str
) -> None:
    tables = _tables(table)
    release = write_release(tmp_path / "release", "protected", tables, complete=True)
    assert release_pairs(release) == set()


@pytest.mark.parametrize("table", ("flow_hourly", "flow_split"))
def test_two_parents_of_one_municipality_are_two_units(
    tmp_path: Path, table: str
) -> None:
    """A municipality wider than one parent keeps one whole unit for each parent."""
    tables = _tables(table)
    for row in tables["grid_cell"][2:]:
        row.update(municipality_code="M-ALPHA", parent_r7="8")
    tables["release_unit"][1]["municipality_code"] = "M-ALPHA"
    release = write_release(tmp_path / "release", "protected", tables, complete=True)
    assert release_pairs(release) == set()


def test_published_flow_splits_use_the_same_border_units(tmp_path: Path) -> None:
    tables = _tables()
    split = _tables("flow_split")["flow_split"][0]
    tables["flow_split"] = [
        {**split, "status": "published", "count": "2", "suppression_reason_code": ""}
    ]
    release = write_release(tmp_path / "release", "protected", tables, complete=True)
    assert release_pairs(release) == set()


@pytest.mark.parametrize("table", ("flow_hourly", "flow_split"))
@pytest.mark.parametrize("side", ("origin", "destination"))
@pytest.mark.parametrize(
    "fault,rule,reason", FAULTS, ids=[fault[0] for fault in FAULTS]
)
def test_a_flow_endpoint_must_be_one_published_root(
    tmp_path: Path, table: str, side: str, fault: str, rule: str, reason: str
) -> None:
    tables = _tables(table)
    _fault(tables, side, fault)
    release = write_release(tmp_path / "release", "protected", tables, complete=True)
    expected = {(rule, reason)}
    if fault == "municipality":
        # The existing registry also requires a municipality on a merged unit.
        expected.add(("DAT-75", "NULL_IFF"))
    assert release_pairs(release) == expected


def test_public_only_without_flows_still_passes(tmp_path: Path) -> None:
    release = write_release(tmp_path / "release", "public_only", {}, complete=True)
    assert release_pairs(release) == set()


@given(
    table=st.sampled_from(("flow_hourly", "flow_split")),
    sizes=st.tuples(st.integers(2, 6), st.integers(2, 6)),
    parent=st.integers(1, 6),
)
@settings(max_examples=8)
def test_generated_intersections_are_whole_or_refused(
    table: str,
    sizes: tuple[int, int],
    parent: int,
) -> None:
    tables = _tables(table)
    templates = (tables["grid_cell"][0], tables["grid_cell"][-1])
    tables["grid_cell"] = []
    tables["unit_member"] = []
    for side, size, template in zip(
        ("origin", "destination"), sizes, templates, strict=True
    ):
        for _ in range(size):
            cell = str(len(tables["grid_cell"]) + 1)
            tables["grid_cell"].append(
                {**template, "cell": cell, "parent_r7": str(parent)}
            )
            tables["unit_member"].append({"unit_id": f"unit-{side}", "cell": cell})
    assert _structural_pairs(tables) == set()
    tables["unit_member"].pop()
    assert _structural_pairs(tables) == {("DAT-73", "FLOW_INTERSECTION_INCOMPLETE")}


def _structural_pairs(
    tables: dict[str, list[dict[str, str]]],
) -> set[tuple[str, str]]:
    # The on-disk matrix above covers the reader, hashes and lineage. Generate
    # varying frame sizes through the same structural entry point without I/O.
    tally = Tally()
    structural_rules(
        "protected",
        {name: tuple(rows) for name, rows in tables.items()},
        {"artefacts": [{"path": path} for path in REQUIRED_ARTEFACTS]},
        {},
        ReleaseDependencies(),
        tally,
    )
    return {(entry.rule_id, entry.reason) for entry in tally.entries()}
