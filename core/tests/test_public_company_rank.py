"""K1 to K4: Public company ranks from invented free-flow drive times."""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

from eii_core.calc.public_company_rank import (
    PublicCompanyList,
    RankRefusal,
    RouteInput,
    pair_leads,
    rank_public_companies,
    verify_ranked_result,
)

FIXTURE_DELTA = Decimal("0.25")
FIXTURE = Path(__file__).parent / "fixtures" / "public-company-rank.json"
F_ORDER = ("invented_f2", "invented_f3", "invented_f1")
F_PRIME_ORDER = ("invented_f1", "invented_f2", "invented_f3")
N_ORDER = ("invented_f2", "invented_f3", "invented_f1")
F_RANKS = {
    "invented_f1": (3, 3, 3),
    "invented_f2": (1, 1, 1),
    "invented_f3": (1, 1, 1),
}
F_PRIME_RANKS = {
    "invented_f1": (1, 1, 1),
    "invented_f2": (2, 2, 2),
    "invented_f3": (2, 2, 2),
}
N_RANKS = {
    "invented_f1": (3, 3, 3),
    "invented_f2": (1, 1, 1),
    "invented_f3": (2, 2, 2),
}


def _payload() -> dict[str, object]:
    return json.loads(FIXTURE.read_text())


def _route(row: dict[str, object], minutes: str | None = None) -> RouteInput:
    raw = minutes if minutes is not None else row["minutes"]
    value = None if raw is None else Decimal(str(raw))
    cell = row["registered_cell"]
    return RouteInput(
        key=str(row["key"]),
        minutes=value,
        route_id=str(row["route_id"]),
        registered_cell=None if cell is None else str(cell),
        provenance=str(row["provenance"]),
        geography=str(row["geography"]),
        breakdown=str(row["breakdown"]),
        lineage_ref=str(row["lineage_ref"]),
        source_row=str(row["source_row"]),
        node=str(row["node"]),
        centroid=str(row["centroid"]),
    )


def load_list(
    *,
    minutes: dict[str, str | None] | None = None,
    order: tuple[str, ...] | None = None,
    drop_cell: str | None = None,
) -> PublicCompanyList:
    payload = _payload()
    rows = {str(row["key"]): row for row in payload["companies"]}  # type: ignore[index]
    keys = order or tuple(str(key) for key in payload["membership"])  # type: ignore[index]
    companies = []
    for key in keys:
        row = dict(rows[key])
        if drop_cell == key:
            row["registered_cell"] = None
            row["minutes"] = None
        override = None if minutes is None else minutes.get(key)
        companies.append(_route(row, override if minutes and key in minutes else None))
    return PublicCompanyList(
        companies=tuple(companies),
        release_id=str(payload["release_id"]),
        period=str(payload["period"]),
        purpose=str(payload["purpose"]),
        origin=str(payload["origin"]),
        graph_version=str(payload["graph_version"]),
        method_version=str(payload["method_version"]),
        filter_key=str(payload["filter"]),
    )


def _ranked(result: object) -> object:
    assert not isinstance(result, RankRefusal)
    return result


def test_weight_orders() -> None:
    inputs = load_list()
    standard = _ranked(rank_public_companies(inputs, "standard", FIXTURE_DELTA))
    reduced = _ranked(rank_public_companies(inputs, "reduced", FIXTURE_DELTA))
    assert standard.input_weight == Fraction(1)
    assert reduced.input_weight == Fraction(1, 2)
    assert standard.normalised_weight == Fraction(1)
    assert reduced.normalised_weight == Fraction(1)
    assert standard.ordered_keys == F_ORDER
    assert reduced.ordered_keys == F_ORDER
    by_key = {row.key: row for row in standard.rows}
    assert (
        by_key["invented_f1"].rank,
        by_key["invented_f1"].best,
        by_key["invented_f1"].worst,
    ) == (
        3,
        3,
        3,
    )
    reduced_f1 = {row.key: row for row in reduced.rows}["invented_f1"]
    assert (reduced_f1.rank, reduced_f1.best, reduced_f1.worst) == (3, 3, 3)
    moved = _ranked(
        rank_public_companies(
            load_list(minutes={"invented_f1": "6"}),
            "standard",
            FIXTURE_DELTA,
        )
    )
    assert moved.ordered_keys == F_PRIME_ORDER
    moved_f1 = {row.key: row for row in moved.rows}["invented_f1"]
    assert (moved_f1.rank, moved_f1.best, moved_f1.worst) == (1, 1, 1)


def test_weight_box() -> None:
    delta = Fraction(FIXTURE_DELTA)
    weight = Fraction(1)
    assert pair_leads(Fraction(1), weight, delta) == (Fraction(3, 4), Fraction(5, 4))
    assert pair_leads(Fraction(-1), weight, delta) == (Fraction(-5, 4), Fraction(-3, 4))
    assert pair_leads(Fraction(0), weight, delta) == (Fraction(0), Fraction(0))
    result = _ranked(rank_public_companies(load_list(), "standard", FIXTURE_DELTA))
    assert result.delta == FIXTURE_DELTA
    assert result.normalised_weight == Fraction(1)
    by_key = {row.key: row for row in result.rows}
    for key, expected in F_RANKS.items():
        row = by_key[key]
        assert (row.rank, row.best, row.worst) == expected
    assert by_key["invented_f2"].best == by_key["invented_f2"].worst == 1
    moved = _ranked(
        rank_public_companies(
            load_list(minutes={"invented_f1": "6"}),
            "reduced",
            FIXTURE_DELTA,
        )
    )
    moved_by = {row.key: row for row in moved.rows}
    for key, expected in F_PRIME_RANKS.items():
        row = moved_by[key]
        assert (row.rank, row.best, row.worst) == expected


def test_exact_ties() -> None:
    first = _ranked(rank_public_companies(load_list(), "standard", FIXTURE_DELTA))
    permuted = _ranked(
        rank_public_companies(
            load_list(order=("invented_f1", "invented_f3", "invented_f2")),
            "standard",
            FIXTURE_DELTA,
        )
    )
    assert first.ordered_keys == F_ORDER
    assert permuted.ordered_keys == F_ORDER
    first_ranks = {row.key: (row.rank, row.best, row.worst) for row in first.rows}
    perm_ranks = {row.key: (row.rank, row.best, row.worst) for row in permuted.rows}
    assert first_ranks == perm_ranks
    assert first_ranks["invented_f2"][0] == first_ranks["invented_f3"][0] == 1
    assert first_ranks["invented_f1"][0] == 3
    near = _ranked(
        rank_public_companies(
            load_list(minutes={"invented_f3": "7.001"}),
            "standard",
            FIXTURE_DELTA,
        )
    )
    assert near.ordered_keys == N_ORDER
    near_ranks = {row.key: row.rank for row in near.rows}
    assert near_ranks["invented_f2"] < near_ranks["invented_f3"]
    for key, expected in N_RANKS.items():
        row = {item.key: item for item in near.rows}[key]
        assert (row.rank, row.best, row.worst) == expected


def test_drive_and_box_domain() -> None:
    base = load_list()
    negative = replace(
        base,
        companies=(
            replace(base.companies[0], minutes=Decimal("-1")),
            *base.companies[1:],
        ),
    )
    refused = rank_public_companies(negative, "standard", FIXTURE_DELTA)
    assert isinstance(refused, RankRefusal)
    assert refused.code == "RANK_TIME"
    assert refused.path == "routes.invented_f1.minutes"
    nonfinite = replace(
        base,
        companies=(
            replace(base.companies[0], minutes=Decimal("Infinity")),
            *base.companies[1:],
        ),
    )
    refused_inf = rank_public_companies(nonfinite, "standard", FIXTURE_DELTA)
    assert isinstance(refused_inf, RankRefusal)
    assert refused_inf.code == "RANK_TIME"
    missing_delta = rank_public_companies(base, "standard", None)
    assert isinstance(missing_delta, RankRefusal)
    assert missing_delta.code == "RANK_DELTA"
    assert missing_delta.path == "delta"
    for bad in (Decimal("0"), Decimal("1"), Decimal("NaN")):
        refused_delta = rank_public_companies(base, "standard", bad)
        assert isinstance(refused_delta, RankRefusal)
        assert refused_delta.code == "RANK_DELTA"
        assert refused_delta.path == "delta"
    zero = _ranked(
        rank_public_companies(
            load_list(minutes={"invented_f1": "0"}),
            "standard",
            FIXTURE_DELTA,
        )
    )
    assert {row.key: row.rank for row in zero.rows}["invented_f1"] == 1
    missing_cell = _ranked(
        rank_public_companies(
            load_list(drop_cell="invented_f3"), "standard", FIXTURE_DELTA
        )
    )
    by_key = {row.key: row for row in missing_cell.rows}
    assert by_key["invented_f3"].rank is None
    assert by_key["invented_f3"].reason == "no_registered_cell"
    assert by_key["invented_f2"].rank == 1
    assert by_key["invented_f1"].rank == 2
    singleton = replace(base, companies=base.companies[:1])
    no_data = rank_public_companies(singleton, "standard", FIXTURE_DELTA)
    assert isinstance(no_data, RankRefusal)
    assert no_data.code == "NO_DATA"
    constant = _ranked(
        rank_public_companies(
            load_list(
                minutes={
                    "invented_f1": "7",
                    "invented_f2": "7",
                    "invented_f3": "7",
                }
            ),
            "standard",
            FIXTURE_DELTA,
        )
    )
    assert constant.equal_value_reason == "all candidates have the same value"
    ranks = {row.rank for row in constant.rows}
    assert ranks == {1}


def test_canonical_fields_and_verify() -> None:
    inputs = load_list()
    result = _ranked(rank_public_companies(inputs, "standard", FIXTURE_DELTA))
    assert result.method_version == "C16-v1"
    assert result.leave_one_out == "sole_weight_removed"
    assert result.pair_bounds
    f1_vs_f2 = [
        bound
        for bound in result.pair_bounds
        if bound[0] == "invented_f1" and bound[1] == "invented_f2"
    ]
    assert f1_vs_f2 == [("invented_f1", "invented_f2", Fraction(3, 4), Fraction(5, 4))]
    by_key = {row.key: row for row in result.rows}
    assert by_key["invented_f1"].route_id == "invented_route_f1"
    assert by_key["invented_f1"].minutes == Decimal("12")
    assert by_key["invented_f1"].input_weight == Fraction(1)
    assert by_key["invented_f1"].normalised_weight == Fraction(1)
    assert [row.key for row in result.rows[:3]] == list(F_ORDER)
    assert verify_ranked_result(result, inputs, "standard", FIXTURE_DELTA) is None
    broken = replace(result, ordered_keys=("invented_f1", "invented_f2", "invented_f3"))
    refused = verify_ranked_result(broken, inputs, "standard", FIXTURE_DELTA)
    assert isinstance(refused, RankRefusal)
    assert refused.code == "RANK_BINDING"
    assert refused.path == "result"
    other_method = replace(inputs, method_version="invented_method_v2")
    named = _ranked(rank_public_companies(other_method, "reduced", FIXTURE_DELTA))
    assert named.method_version == "invented_method_v2"
    assert named.input_weight == Fraction(1, 2)


def test_weight_and_partial_missing() -> None:
    inputs = load_list()
    bad_weight = rank_public_companies(inputs, "other", FIXTURE_DELTA)  # type: ignore[arg-type]
    assert isinstance(bad_weight, RankRefusal)
    assert bad_weight.code == "RANK_WEIGHT"
    assert bad_weight.path == "weight"
    missing_minutes = replace(
        inputs,
        companies=(
            replace(inputs.companies[0], minutes=None),
            *inputs.companies[1:],
        ),
    )
    partial = _ranked(rank_public_companies(missing_minutes, "standard", FIXTURE_DELTA))
    by_key = {row.key: row for row in partial.rows}
    assert by_key["invented_f1"].reason == "no_registered_cell"
    assert by_key["invented_f1"].route_id == "invented_route_f1"
    assert by_key["invented_f1"].input_weight == Fraction(1)
    assert by_key["invented_f1"].normalised_weight == Fraction(1)
    assert by_key["invented_f1"].minutes is None
    assert by_key["invented_f1"].rank is None
    assert by_key["invented_f1"].best is None
    assert by_key["invented_f1"].worst is None
    first_missing = _ranked(
        rank_public_companies(
            load_list(drop_cell="invented_f1"), "standard", FIXTURE_DELTA
        )
    )
    ranked = {row.key: row.rank for row in first_missing.rows if row.rank is not None}
    assert ranked["invented_f2"] == 1
    assert ranked["invented_f3"] == 1
    bad_type = replace(
        inputs,
        companies=(
            replace(inputs.companies[0], minutes="12"),  # type: ignore[arg-type]
            *inputs.companies[1:],
        ),
    )
    typed = rank_public_companies(bad_type, "standard", FIXTURE_DELTA)
    assert isinstance(typed, RankRefusal)
    assert typed.code == "RANK_TIME"
    float_delta = rank_public_companies(inputs, "standard", 0.25)  # type: ignore[arg-type]
    assert isinstance(float_delta, RankRefusal)
    assert float_delta.code == "RANK_DELTA"
    singleton = rank_public_companies(
        replace(inputs, companies=inputs.companies[:1]),
        "standard",
        FIXTURE_DELTA,
    )
    assert isinstance(singleton, RankRefusal)
    assert singleton.code == "NO_DATA"
    assert singleton.path == "routes"
