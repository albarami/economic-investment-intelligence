"""The monthly lists of companies come from the companies' own months."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from typing import cast

import pytest
from custodian.tests.worldgen.test_month_feed import write
from custodian.tests.worldgen.test_month_spells import walk_for, world

from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.linkage.bundles import Loaded
from eii_custodian.linkage.refusals import LinkageRefusal
from eii_custodian.linkage.structure import check_structure
from eii_custodian.linkage.tokens import keyed_token
from eii_custodian.worldgen.employment.company_lists import company_lists
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.spells import CompanyMonths
from eii_custodian.worldgen.wages.feed import WINDOW


def company(
    entity: str, first: int | None = None, last: int | None = None
) -> CompanyMonths:
    return CompanyMonths(entity, "A", first, last, "SYN-REG-" + entity)


def months_of(lists: tuple[RegisterMonth, ...], establishment: str) -> list[str]:
    return [item.month for item in lists if establishment in item.establishment_ids]


def test_every_month_of_the_window_has_one_list_in_order() -> None:
    lists = company_lists({"SYN-E-1": company("SYN-L-1")})
    assert [item.month for item in lists] == list(WINDOW)
    assert (lists[0].month, lists[11].month, lists[12].month, lists[23].month) == (
        "2024-01",
        "2024-12",
        "2025-01",
        "2025-12",
    )


@pytest.mark.parametrize(
    ("first", "last", "shown"),
    [
        (None, None, WINDOW),
        (-300, None, WINDOW),
        (1, 24, WINDOW),
        (2, None, WINDOW[1:]),
        (18, None, WINDOW[17:]),
        (24, None, ("2025-12",)),
        (25, None, ()),
        (None, 1, ("2024-01",)),
        (None, 23, WINDOW[:23]),
        (None, 0, ()),
        (7, 7, ("2024-07",)),
    ],
)
def test_a_company_stands_in_its_own_months_alone(first, last, shown) -> None:
    lists = company_lists(
        {"SYN-E-1": company("SYN-L-1", first, last), "SYN-E-2": company("SYN-L-2")}
    )
    assert months_of(lists, "SYN-E-1") == list(shown)
    assert months_of(lists, "SYN-E-2") == list(WINDOW)


def test_a_company_without_an_activity_stands_too() -> None:
    silent = replace(company("SYN-L-1", 5), section=None)
    assert months_of(company_lists({"SYN-E-1": silent}), "SYN-E-1") == list(WINDOW[4:])


def test_an_entity_shows_the_members_of_that_month() -> None:
    lists = company_lists(
        {
            "SYN-E-3": company("SYN-L-1", 3),
            "SYN-E-2": company("SYN-L-2", 2),
            "SYN-E-1": company("SYN-L-1"),
        }
    )
    assert lists[0].legal_entity_establishments == (
        ("SYN-L-1", frozenset({"SYN-E-1"})),
    )
    assert lists[1].legal_entity_establishments == (
        ("SYN-L-1", frozenset({"SYN-E-1"})),
        ("SYN-L-2", frozenset({"SYN-E-2"})),
    )
    assert lists[2].legal_entity_establishments == (
        ("SYN-L-1", frozenset({"SYN-E-1", "SYN-E-3"})),
        ("SYN-L-2", frozenset({"SYN-E-2"})),
    )


def test_an_ended_company_leaves_its_entity_too() -> None:
    lists = company_lists(
        {
            "SYN-E-1": company("SYN-L-1"),
            "SYN-E-2": company("SYN-L-1", None, 6),
            "SYN-E-3": company("SYN-L-2", None, 6),
        }
    )
    assert lists[5].legal_entity_establishments == (
        ("SYN-L-1", frozenset({"SYN-E-1", "SYN-E-2"})),
        ("SYN-L-2", frozenset({"SYN-E-3"})),
    )
    assert lists[6].legal_entity_establishments == (
        ("SYN-L-1", frozenset({"SYN-E-1"})),
    )


def test_no_group_is_made_up() -> None:
    """Decision 0023 item 12: the register shows no group above a registration."""
    lists = company_lists(
        {"SYN-E-1": company("SYN-L-1"), "SYN-E-2": company("SYN-L-1")}
    )
    assert {item.linked_groups for item in lists} == {frozenset()}


def test_the_order_of_the_companies_changes_nothing() -> None:
    companies = {f"SYN-E-{n}": company(f"SYN-L-{n % 3}", n) for n in range(1, 9)}
    turned = dict(reversed(companies.items()))
    lists = company_lists(companies)
    assert len(lists[7].establishment_ids) == len(companies)
    assert lists == company_lists(turned)


def test_a_company_that_ends_before_it_begins_refuses() -> None:
    with pytest.raises(WorldRefusal, match=r"^company_months_reversed$"):
        company_lists({"SYN-E-1": company("SYN-L-1", 8, 7)})


def test_the_employment_feed_passes_with_the_lists(tmp_path: Path) -> None:
    _, companies = world(300)
    result = write(walk_for(), tmp_path, register_months=company_lists(companies))
    assert result.report.verdict == "pass"
    assert (tmp_path / "feed").is_dir()


def test_a_job_before_the_registration_month_is_refused(tmp_path: Path) -> None:
    _, companies = world(300)
    walk = walk_for()
    key = next(spell for spell in walk.spells if spell.first == 1).row[
        "establishment_id"
    ]
    january = sum(
        spell.first == 1 and spell.row["establishment_id"] == key
        for spell in walk.spells
    )
    late = {**companies, key: replace(companies[key], first=2)}
    result = write(walk, tmp_path, register_months=company_lists(late))
    assert [
        (entry.rule_id, entry.reason, entry.count)
        for entry in result.report.entries
        if entry.verdict == "refuse"
    ] == [("DAT-30", "WRONG_MONTH", january)]
    assert not (tmp_path / "feed").exists()


def test_the_linking_takes_the_members_of_each_month() -> None:
    key = b"SYN invented link key for tests!"
    companies = {
        "SYN-E-1": company("SYN-L-1"),
        "SYN-E-2": company("SYN-L-1"),
        "SYN-E-3": company("SYN-L-1", 2),
    }
    present = {"2024-01": ("SYN-E-1", "SYN-E-2"), "2024-02": tuple(companies)}
    entity = keyed_token(key, "legal_entity", "SYN-L-1")
    loaded = cast(
        Loaded,
        SimpleNamespace(
            legal_entity=[
                {"as_of_date": f"{month}-28", "legal_entity_id": entity}
                for month in present
            ],
            establishment=[
                {
                    "as_of_date": f"{month}-28",
                    "legal_entity_id": entity,
                    "establishment_id": keyed_token(key, "establishment", item),
                }
                for month, members in present.items()
                for item in members
            ],
        ),
    )
    check_structure(loaded, company_lists(companies), key)
    early = {**companies, "SYN-E-3": company("SYN-L-1")}
    with pytest.raises(LinkageRefusal, match=r"^UNSHOWN_LEGAL_ENTITY$"):
        check_structure(loaded, company_lists(early), key)
