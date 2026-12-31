"""Decision 0037: where a gender may stand, as a closed list (S4-T02, DAT-141).

Three places are allowed: the one field of the employment records, the one-way
splits of the movement tables, and released statistics under document 06. Slice
four builds the first two and releases nothing of the third. The columns and the
attacks of a released gender belong to S5-T11, their place in the release build to
S5-T04; the task that adds them meets the red cases here and changes the lists.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.test_dat141_schema_scan import _denied_category

from eii_custodian.conformance.models import ReleaseDependencies
from eii_custodian.conformance.release import _columns
from eii_custodian.conformance.release_agree import _breakdown
from eii_custodian.conformance.release_tables import ALLOW, REGISTRY
from eii_custodian.conformance.tally import Tally
from eii_custodian.linkage.schemas import (
    JOB_TABLE,
    RESIDENT_TABLE,
    forbidden_attribute,
    linked_header,
)

ROOT = repository_root(Path(__file__))
SOURCE = ROOT / "custodian/src/eii_custodian"
SPLIT = "properties/split_kind/enum"
IN_CONTRACTS = {
    ("employment.v1/employment_spell.schema.json", "properties/gender"),
    ("mobility.v1/od_split_hourly.schema.json", f"{SPLIT}/gender"),
    ("mobility.v1/presence_split_hourly.schema.json", f"{SPLIT}/gender"),
}
GENERATED = {
    # the draw, the field and its file
    "worldgen/employment/feed.py",
    "worldgen/employment/gender.py",
    "worldgen/employment/month_producer.py",
    "worldgen/employment/spells.py",
    "worldgen/employment/stock.py",
    "worldgen/employment/streams.py",
    # the owner's mix, its checks and the word that none was drawn
    "worldgen/calibration/declared.py",
    "worldgen/calibration/fit.py",
    "worldgen/calibration/further.py",
    "worldgen/calibration/selection.py",
    "worldgen/declared_shares.py",
    "worldgen/fidelity.py",
    "worldgen/handed_evidence.py",
    # the invented run, which says that none was drawn and draws none
    "worldgen/invented_run.py",
    # a handed-in file: the jobs keep the field, the homes refuse it
    "worldgen/adapters/employment_swap.py",
    "worldgen/adapters/residence_swap.py",
    # the list of what a linked table must not hold
    "linkage/schemas.py",
}
NOT_PUBLIC = sorted(
    name for name, table in REGISTRY.items() if table.release_class != "public"
)


def named(value: object, at: str = ""):
    """Every place of a schema where a key or a listed value is a sex or a gender."""
    if isinstance(value, dict):
        for key, item in value.items():
            here = f"{at}/{key}".lstrip("/")
            if _denied_category(str(key)) == "sex":
                yield here
            yield from named(item, here)
    elif isinstance(value, list):
        for item in value:
            if isinstance(item, str):
                if _denied_category(item) == "sex" and not at.endswith("required"):
                    yield f"{at}/{item}"
            else:
                yield from named(item, at)


def in_contracts(root: Path) -> set[tuple[str, str]]:
    return {
        (str(path.relative_to(root)), place)
        for path in root.rglob("*.json")
        for place in named(json.loads(path.read_text("utf-8")))
    }


def naming(root: Path, *folders: str) -> set[str]:
    return {
        str(path.relative_to(root))
        for folder in folders
        for path in (root / folder).rglob("*")
        if path.suffix in (".py", ".toml", ".json", ".sql")
        and re.search("gender", path.read_text("utf-8"), re.IGNORECASE)
    }


def reasons(name: str, column: str) -> set[str]:
    tally = Tally()
    row = {column: "invented"}
    _columns(name, (row,), (column,), ReleaseDependencies(), tally)
    return {entry.reason for entry in tally.entries()}


def test_the_contracts_hold_a_gender_in_three_places() -> None:
    assert in_contracts(ROOT / "contracts") == IN_CONTRACTS


@pytest.mark.parametrize("contract", ["residence.v1", "wages.v1", "employment.v1"])
def test_a_further_place_in_a_contract_is_seen(tmp_path: Path, contract: str) -> None:
    (tmp_path / contract).mkdir()
    schema = {"properties": {"other_gender_code": {"type": "string"}}}
    (tmp_path / contract / "syn.schema.json").write_text(json.dumps(schema))
    place = (f"{contract}/syn.schema.json", "properties/other_gender_code")
    assert in_contracts(tmp_path) == {place}


def test_the_linked_tables_hold_none_and_admit_none() -> None:
    for table in (JOB_TABLE, RESIDENT_TABLE):
        header = linked_header(table)
        assert header
        assert [name for name in header if _denied_category(name) == "sex"] == []
        assert forbidden_attribute(table, "gender")
        assert forbidden_attribute(table, "worker_gender")


def test_the_modules_that_name_a_gender_are_a_closed_list() -> None:
    assert naming(SOURCE, "worldgen", "linkage") == GENERATED


def test_nothing_that_builds_a_release_names_a_gender() -> None:
    assert len(list((SOURCE / "release").rglob("*.py"))) > 5
    assert naming(SOURCE, "release", "privacy") == set()


def test_no_release_table_beside_the_public_ones_has_the_column() -> None:
    assert len(NOT_PUBLIC) > 5
    for name in NOT_PUBLIC:
        columns = ALLOW.get(name, frozenset())
        assert [c for c in columns if _denied_category(c) == "sex"] == [], name


@pytest.mark.parametrize("name", NOT_PUBLIC)
@pytest.mark.parametrize("column", ["gender", "sex"])
def test_the_gate_refuses_the_column_in_each_of_them(name: str, column: str) -> None:
    assert "SEX_OR_GENDER_COLUMN" in reasons(name, column)


@pytest.mark.parametrize("name", NOT_PUBLIC)
def test_the_gate_refuses_a_breakdown_by_gender_in_each_of_them(name: str) -> None:
    tally = Tally()
    _breakdown({name: ({"breakdown_key": "cell=1&gender=invented"},)}, tally)
    assert [entry.reason for entry in tally.entries()] == ["BREAKDOWN_DIMENSION"]
