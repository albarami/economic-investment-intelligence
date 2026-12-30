"""TST-208, DAT-141: every table refuses every personal column, one by one.

The scan of the declarations holds what a contract or a class says. Here the gate
for the columns is asked, for each table and each denied name. A feed is written as
a bundle of files without rows. A release table is asked with its header alone; one
case writes whole releases, each with one denied name in one table. Each table is asked
without the column too, so that a refusal can only come from it (S4-T10).

The register's establishment nationality, the nationality group and the gender of
an employment record have their one place; the same names are refused elsewhere.
The gate reads the names of columns. What a row holds, the value of a breakdown and
the behaviour of a join are not asked here.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from builders import write_bundle, write_release
from custodian.tests.test_dat141_schema_scan import DENIED_BY_NAME, DENIED_FIELDS

from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.locate import repository_root
from eii_custodian.conformance.models import ReleaseDependencies
from eii_custodian.conformance.release import _columns, check_release
from eii_custodian.conformance.release_tables import ALLOW, REGISTRY
from eii_custodian.conformance.schema_check import header_names, load_schema
from eii_custodian.conformance.tally import Tally

NOT_TABLES = {"feed_manifest", "coverage"}
FEEDS = tuple(
    (contract.name, path.name.removesuffix(".schema.json"))
    for contract in sorted((repository_root() / "contracts").glob("*.v1"))
    for path in sorted(contract.glob("*.schema.json"))
    if contract.name != "release.v1"
    and path.name.removesuffix(".schema.json") not in NOT_TABLES
)
OWN_PLACE = {
    ("establishment", "establishment_nationality"),
    ("employment_spell", "nationality_group"),
    ("employment_spell", "gender"),
}
# The manifest of a release is a document with a closed schema, not a table.
RELEASED = tuple(
    name
    for name, table in REGISTRY.items()
    if table.release_class != "public" and name != "release_manifest"
)
ONE_OF_EACH = (
    "sex",
    "gender",
    "age",
    "nationality",
    "citizenship",
    "ethnicity",
    "religion",
    "language",
)
NAMED = {"SEX_OR_GENDER_COLUMN", "NATIONALITY_COLUMN"}


def feed_reasons(folder: Path, contract: str, table: str, *more: str) -> set[str]:
    tables: dict[str, list[dict[str, str]]] = {
        name: [] for owner, name in FEEDS if owner == contract
    }
    bundle = write_bundle(
        folder,
        contract,
        tables,
        extra_columns={table: more},
        file_override={name: f"{name}.csv" for name in tables},
    )
    missing = folder / "not-there.csv"
    report = check_feed(bundle, contract, missing, missing, None)
    return {entry.reason for entry in report.entries}


def release_reasons(name: str, header: tuple[str, ...]) -> set[str]:
    tally = Tally()
    _columns(name, (), header, ReleaseDependencies(), tally)
    return {entry.reason for entry in tally.entries()}


def test_the_tables_are_those_of_the_five_contracts_and_of_the_release() -> None:
    assert len({contract for contract, _table in FEEDS}) == 5
    assert len(FEEDS) == 11
    assert {"worker_pay", "resident_pay", "occupation_pay"} <= set(RELEASED)
    assert {"register_company_list", "month_change", "survival_report"} <= set(RELEASED)
    assert {"presence_split", "flow_split"} <= set(RELEASED)


@pytest.mark.parametrize(("contract", "table"), FEEDS)
def test_a_feed_refuses_each_denied_column(
    tmp_path: Path, contract: str, table: str
) -> None:
    clean = feed_reasons(tmp_path / "clean", contract, table)
    assert not clean & (NAMED | {"HEADER_MISMATCH", "HEADER_MISSING"})
    header = set(header_names(load_schema(contract, table)))
    passed = []
    for name in sorted(DENIED_BY_NAME):
        if name in header:
            assert (table, name) in OWN_PLACE
            continue
        if not feed_reasons(tmp_path / name, contract, table, name) - clean:
            passed.append(name)
    assert passed == []


@pytest.mark.parametrize(("contract", "table"), FEEDS)
def test_a_feed_names_the_kind_of_the_column(
    tmp_path: Path, contract: str, table: str
) -> None:
    own = sorted(name for owner, name in OWN_PLACE if owner == table)
    for name in (*ONE_OF_EACH, *own):
        sex = name == "gender" or DENIED_BY_NAME.get(name) in {"sex", "age"}
        due = "SEX_OR_GENDER_COLUMN" if sex else "NATIONALITY_COLUMN"
        forms = (name,) if contract == "mobility.v1" else (name, f"other_{name}")
        for form in forms:
            if (table, form) in OWN_PLACE:
                assert form in header_names(load_schema(contract, table))
                continue
            assert due in feed_reasons(tmp_path / form, contract, table, form), form


@pytest.mark.parametrize("name", RELEASED)
def test_a_release_table_refuses_each_denied_column(name: str) -> None:
    header = tuple(sorted(ALLOW[name]))
    assert header
    assert release_reasons(name, header) == set()
    assert not set(header) & set(DENIED_BY_NAME)
    passed = [
        column
        for column in sorted(DENIED_BY_NAME)
        if not release_reasons(name, (*header, column))
    ]
    assert passed == []


def test_the_whole_check_of_a_release_asks_that_gate(tmp_path: Path) -> None:
    for at, column in enumerate(ONE_OF_EACH):
        header = (*sorted(ALLOW["register_company_list"]), column)
        release = write_release(
            tmp_path / str(at),
            "protected",
            {"register_company_list": []},
            empty_columns={"register_company_list": header},
        )
        found = {entry.reason for entry in check_release(release).entries}
        assert "COLUMN_NOT_ALLOWED" in found
        assert found & NAMED


def test_every_kind_of_the_rule_is_planted() -> None:
    kinds = {DENIED_BY_NAME[name] for name in ONE_OF_EACH}
    assert kinds == set(DENIED_FIELDS)
