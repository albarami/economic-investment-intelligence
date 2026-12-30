"""The licence reads over a release made by the real builder, invented rows only."""

from __future__ import annotations

from typing import Any

import pytest
from licence_release_fixture import (
    MUNICIPALITIES,
    PINNED_BULK_MONTHS,
    build_licence_release,
)
from product.tests.market_reads_support import context
from product.tests.test_licence_changes import ChangeStore
from product.tests.test_mounted_release_http import load_cards

from eii_product.store.embedded import EmbeddedStore
from eii_product.store.registry import PACKAGED
from eii_product.tools.public_context_tools import CARD_MODELS, run_card


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    folder = tmp_path_factory.mktemp("licence-release")
    identity = build_licence_release(
        tmp_path_factory.mktemp("licence-cache") / "INVENTED-cache", folder
    )
    # The loader writes the reader file; its PostgreSQL connection is a recorder.
    _, _, rows = load_cards(folder, identity)
    store = EmbeddedStore(folder / "release.duckdb", identity, PACKAGED)
    yield store, rows
    store.close()


def _rows(store: EmbeddedStore, name: str, **params: Any) -> list[dict[str, Any]]:
    read = store.fetch(PACKAGED.lookup(name), params)
    return [dict(zip(read.columns, row, strict=True)) for row in read.rows]


def _answer(store: Any, args: dict[str, Any]) -> Any:
    parsed = CARD_MODELS["licence_changes"].model_validate(args)
    return run_card(
        store, "licence_changes", parsed.model_dump(exclude_none=True), context()
    )


def test_the_flagged_months_are_read_from_the_release(built) -> None:
    store, _ = built
    flagged = _rows(store, "sector_facts_bulk_months", flag=True)
    assert tuple(row["period"] for row in flagged) == PINNED_BULK_MONTHS


def test_the_cancelled_rows_are_read_with_their_flag(built) -> None:
    store, _ = built
    rows = _rows(store, "market_reads_licence_cancelled", activity_codes=["5610101"])
    assert {row["bulk_month"] for row in rows} == {"true", "false"}
    for code, _name in MUNICIPALITIES:
        assert (
            tuple(
                row["period"]
                for row in rows
                if row["municipality_code"] == code and row["bulk_month"] == "true"
            )
            == PINNED_BULK_MONTHS
        )


@pytest.mark.parametrize(
    "form", [{}, {"municipality_code": "SYN-B"}], ids=["country", "municipality"]
)
def test_licence_changes_answers_for_restaurants(built, form) -> None:
    store, rows = built
    args = {"trade": "restaurants", **form}
    result = _answer(store, args)
    assert result.status == "OK"
    kinds = {entry["kind"] for entry in result.payload["entries"]}
    assert {"issued_total", "cancelled_total"} <= kinds
    codes = {entry["municipality_code"] for entry in result.payload["entries"]}
    assert codes == ({"SYN-B"} if form else {"SYN-A", "SYN-B"})
    # A test double over the released rows. It runs no SQL and is no evidence
    # about PostgreSQL.
    double = ChangeStore(rows)
    double.release_id = store.release_id
    other = _answer(double, args)
    assert (other.status, other.payload["entries"]) == (
        result.status,
        result.payload["entries"],
    )
