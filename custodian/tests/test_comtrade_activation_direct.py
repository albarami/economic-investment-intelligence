"""S3-T11 expanded Comtrade selection and direct activation on invented inputs."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from itertools import product
from pathlib import Path
from unittest.mock import Mock, patch

import pytest
from custodian.tests.fixtures.comtrade.invented import invented_entry, invented_policy
from custodian.tests.test_comtrade_not_stated import _check, _clock, _held, _sleep

from eii_custodian.publicdata.comtrade import fetch
from eii_custodian.publicdata.comtrade.partition import initial_partitions
from eii_custodian.publicdata.comtrade.policy import Policy, activation_check
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.fetch.transport import SlotSecrets


def test_e13_expanded_partner_and_chapter_keys() -> None:
    partners = ["ZZA", "ZZB"]
    periods = ["2098", "2099"]
    chapters = ["TOTAL", "ch-a", "ch-b"]
    roles = ("reporter", "mirror")
    policy = invented_policy(
        mirror_partner_keys=partners,
        frequencies=["annual"],
        periods=periods,
        flows=["flow-in"],
        chapters=chapters,
    )
    combinations = product(roles, partners, periods, chapters)
    expected = sorted(
        f"role={role}|partner={partner}|frequency=annual|period={period}|"
        f"flow=flow-in|chapter={chapter}|sub="
        for role, partner, period, chapter in combinations
    )
    cells = initial_partitions(policy)
    keys = [cell.key() for cell in cells]
    descriptors = [cell.descriptor(policy, "keyed") for cell in cells]
    descriptor_roles = {d.series_role for d in descriptors}
    assert len(expected) == 24
    assert keys == expected, f"{len(keys)} keys, descriptor roles {descriptor_roles}"
    covered = {(cell.partner_code, cell.chapter, cell.series_role) for cell in cells}
    assert covered == set(product(partners, chapters, roles))

    for cell, descriptor in zip(cells, descriptors, strict=True):
        assert descriptor.series_role == cell.series_role
        partner = cell.partner_code
        codes = ("QAT", partner) if cell.series_role == "reporter" else (partner, "QAT")
        assert (descriptor.reporter_code, descriptor.partner_code) == codes


def _activate(policy: Policy, entry: Entry) -> str | None:
    return activation_check(
        policy,
        row_count_min=entry.row_count_min,
        row_count_max=entry.row_count_max,
        period_first=entry.period_first,
        period_last=entry.period_last,
        licence_basis=entry.licence_basis,
        decision_record=entry.decision_record,
    )


def test_activation_control_is_none() -> None:
    policy = invented_policy()
    assert _activate(policy, invented_entry(policy)) is None


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        pytest.param(
            lambda p, e: (replace(p, confirmed=False), e),
            "metadata_unconfirmed",
            id="metadata_unconfirmed",
        ),
        pytest.param(
            lambda p, e: (p, replace(e, licence_basis="owner_decision")),
            "licence_basis",
            id="licence_basis_owner_decision",
        ),
        pytest.param(
            lambda p, e: (p, replace(e, decision_record="0026")),
            "licence_basis",
            id="licence_basis_decision_record",
        ),
        pytest.param(
            lambda p, e: (p, replace(e, row_count_min=2)),
            "count_bounds",
            id="count_bounds_min",
        ),
        pytest.param(
            lambda p, e: (p, replace(e, row_count_max=65)),
            "count_bounds",
            id="count_bounds_max",
        ),
        pytest.param(
            lambda p, e: (p, replace(e, period_first="2098")),
            "period_bounds",
            id="period_bounds_first",
        ),
        pytest.param(
            lambda p, e: (p, replace(e, period_last="2099-02")),
            "period_bounds",
            id="period_bounds_last",
        ),
        pytest.param(
            lambda p, e: (replace(p, frequencies=("monthly",)), e),
            "period_frequency",
            id="period_frequency",
        ),
        pytest.param(
            lambda p, e: (replace(p, reset_rule="rolling_window"), e),
            "reset_rule",
            id="reset_rule",
        ),
        pytest.param(
            lambda p, e: (replace(p, quota_scope="account"), e),
            "quota_scope",
            id="quota_scope",
        ),
        pytest.param(
            lambda p, e: (replace(p, schema_reviewed=False), e),
            "schema_pending",
            id="schema_pending",
        ),
        pytest.param(
            lambda p, e: (
                replace(p, chapter_products=(("ch-other", ("ch-other-1",)),)),
                e,
            ),
            "chapter_products_pending",
            id="chapter_products_other",
        ),
        pytest.param(
            lambda p, e: (replace(p, chapter_products=None), e),
            "chapter_products_pending",
            id="chapter_products_none",
        ),
    ],
)
def test_activation_refusal(
    change: Callable[[Policy, Entry], tuple[Policy, Entry]], expected: str
) -> None:
    policy = invented_policy()
    entry = invented_entry(policy)
    changed_policy, changed_entry = change(policy, entry)
    result = _activate(changed_policy, changed_entry)
    assert result == expected


def test_held_only_pair(tmp_path: Path) -> None:
    policy = _held()
    result = _check(policy, held=False)
    assert result == "held_only"
    assert _check(policy, held=True) is None

    entry = invented_entry(policy)
    for api_class in ("keyed", "public"):
        directory = tmp_path / api_class
        opener = Mock(side_effect=AssertionError("unexpected request"))
        with (
            patch.object(fetch, "acquire") as lock,
            patch.object(fetch, "load_or_new") as ledger,
        ):
            response = fetch.fetch_source(
                entry,
                directory,
                clock=_clock,
                sleep=_sleep,
                opener=opener,
                slots=SlotSecrets("primary-marker", ""),
                api_class=api_class,
            )
        assert response.failure is not None
        assert response.failure.check == "held_only"
        opener.assert_not_called()
        lock.assert_not_called()
        ledger.assert_not_called()
        assert not directory.exists()
