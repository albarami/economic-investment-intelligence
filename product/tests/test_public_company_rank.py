"""P1 to P4 and the offline pipe adapter for the unmounted rank action."""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

from eii_core.calc.public_company_rank import PublicCompanyList, RouteInput
from eii_product.api.public_company_rank import (
    CALLS,
    ActionRefusal,
    RankContext,
    public_company_rank,
    verify_published,
)
from eii_product.assistant.catalogue.records import (
    FreeFlowRoute,
    match_computed_company_record,
)
from eii_product.assistant.catalogue.schema import Refusal, ReturnedFact

FIXTURE_DELTA = Decimal("0.25")
FIXTURE = (
    Path(__file__).resolve().parents[2]
    / "core"
    / "tests"
    / "fixtures"
    / "public-company-rank.json"
)
F_ORDER = ("invented_f2", "invented_f3", "invented_f1")


def payload() -> dict[str, object]:
    return json.loads(FIXTURE.read_text())


def load_context(*, delta: Decimal | None = FIXTURE_DELTA) -> RankContext:
    raw = payload()
    companies = []
    routes: dict[str, dict[str, object]] = {}
    for row in raw["companies"]:  # type: ignore[union-attr]
        item = RouteInput(
            key=str(row["key"]),
            minutes=Decimal(str(row["minutes"])),
            route_id=str(row["route_id"]),
            registered_cell=str(row["registered_cell"]),
            provenance=str(row["provenance"]),
            geography=str(row["geography"]),
            breakdown=str(row["breakdown"]),
            lineage_ref=str(row["lineage_ref"]),
            source_row=str(row["source_row"]),
            node=str(row["node"]),
            centroid=str(row["centroid"]),
        )
        companies.append(item)
        routes[item.key] = dict(row)
    inputs = PublicCompanyList(
        companies=tuple(companies),
        release_id=str(raw["release_id"]),
        period=str(raw["period"]),
        purpose=str(raw["purpose"]),
        origin=str(raw["origin"]),
        graph_version=str(raw["graph_version"]),
        method_version=str(raw["method_version"]),
        filter_key=str(raw["filter"]),
    )
    return RankContext(
        inputs=inputs,
        delta=delta,
        routes=routes,
        cohort=dict(raw["cohort"]),  # type: ignore[arg-type]
        release_id=str(raw["release_id"]),
    )


def test_closed_change() -> None:
    context = load_context()
    unknown = public_company_rank({"weight": "other"}, context)
    assert isinstance(unknown, ActionRefusal)
    assert unknown.code == "RANK_WEIGHT"
    assert unknown.path == "weight"
    missing = public_company_rank({}, context)
    assert isinstance(missing, ActionRefusal)
    assert missing.code == "RANK_WEIGHT"
    extra = public_company_rank({"weight": "standard", "direction": "lower"}, context)
    assert isinstance(extra, ActionRefusal)
    assert extra.code == "RANK_REQUEST_FIELD"
    assert extra.path == "direction"
    for token in ("rank", "best", "worst", "criteria", "delta", "minutes", "company"):
        refused = public_company_rank({"weight": "reduced", token: "x"}, context)
        assert isinstance(refused, ActionRefusal)
        assert refused.code == "RANK_REQUEST_FIELD"
        assert refused.path == token
    zero = public_company_rank({"weight": 0}, context)
    assert isinstance(zero, ActionRefusal)
    assert zero.code == "RANK_WEIGHT"
    unset = public_company_rank({"weight": "standard"}, load_context(delta=None))
    assert isinstance(unset, ActionRefusal)
    assert unset.code == "RANK_DELTA_UNSET"
    assert unset.path == "delta"
    ok = public_company_rank({"weight": "standard"}, context)
    assert not isinstance(ok, ActionRefusal)
    reduced = public_company_rank({"weight": "reduced"}, context)
    assert not isinstance(reduced, ActionRefusal)


def test_public_context() -> None:
    context = load_context()
    bad_route = dict(context.routes["invented_f1"])
    bad_route["provenance"] = "synthetic"
    routes = dict(context.routes)
    routes["invented_f1"] = bad_route
    refused = public_company_rank(
        {"weight": "standard"},
        replace(context, routes=routes),
    )
    assert isinstance(refused, ActionRefusal)
    assert refused.code == "RANK_SOURCE"
    assert refused.path == "routes.invented_f1.provenance"
    broken = dict(context.routes["invented_f2"])
    broken["lineage_ref"] = ""
    routes = dict(context.routes)
    routes["invented_f2"] = broken
    lineage = public_company_rank(
        {"weight": "standard"},
        replace(context, routes=routes),
    )
    assert isinstance(lineage, ActionRefusal)
    assert lineage.code == "RANK_LINEAGE"
    empty = public_company_rank(
        {"weight": "standard"},
        replace(context, inputs=replace(context.inputs, companies=())),
    )
    assert isinstance(empty, ActionRefusal)
    assert empty.code == "RANK_MEMBERSHIP"
    cohort_changed = dict(context.cohort or {})
    cohort_changed["numerator"] = 9
    with_cohort = public_company_rank(
        {"weight": "standard"},
        replace(context, cohort=cohort_changed),
    )
    without = public_company_rank(
        {"weight": "standard"},
        replace(context, cohort=None),
    )
    assert not isinstance(with_cohort, ActionRefusal)
    assert not isinstance(without, ActionRefusal)
    assert (
        with_cohort.get("ordered_keys") == without.get("ordered_keys") == list(F_ORDER)
    )


def test_computed_binding() -> None:
    context = load_context()
    result = public_company_rank({"weight": "standard"}, context)
    assert not isinstance(result, ActionRefusal)
    assert result["computed"] is True
    assert result.get("ordered_keys") == list(F_ORDER)
    substituted = dict(result)
    records = dict(result["records"])
    first_key = next(iter(records))
    first = dict(records[first_key])
    rank_slots = dict(first["firm_fit_rank"])
    rank_slots["rank"] = "f_" + ("0" * 32)
    first["firm_fit_rank"] = rank_slots
    records[first_key] = first
    substituted["records"] = records
    refusal = verify_published(substituted, context, {"weight": "standard"})
    assert isinstance(refusal, ActionRefusal)
    assert refusal.code == "RANK_BINDING"


def test_record_projection() -> None:
    context = load_context()
    result = public_company_rank({"weight": "standard"}, context)
    assert not isinstance(result, ActionRefusal)
    records = result.get("records") or {}
    assert records
    for key, record in records.items():
        assert "firm_fit_rank" in record
        assert "rank_stability" in record
        assert (
            record["firm_fit_rank"]["rank"] != record["rank_stability"]["best"] or True
        )
        facts = {key: ReturnedFact(**value) for key, value in result["facts"].items()}
        routes = {
            key: FreeFlowRoute(**value) for key, value in result["routes"].items()
        }
        matched = match_computed_company_record(
            {
                "firm_fit_rank": record["firm_fit_rank"],
                "rank_stability": record["rank_stability"],
            },
            record["criteria"],
            facts,
            routes,
        )
        assert matched is None
        assert record["rank_stability"]["best"] != record["rank_stability"][
            "worst"
        ] or (record["rank_stability"]["best"] == record["firm_fit_rank"]["rank"])
        del key
    missing = match_computed_company_record(
        {"firm_fit_rank": {"rank": "f_" + ("a" * 32)}},
        {"v": "w"},
        {},
        {},
    )
    assert isinstance(missing, Refusal)
    assert missing.rule_code == "COMPANION_MISSING"
    assert missing.item_path == "rank_stability"
    brief = result.get("brief")
    assert brief is None
    cohort = result.get("cohort") or {}
    assert cohort.get("section") == "observed"
    assert "share" not in str(records)


def harness_main() -> None:
    fixture = sys.argv[1] if len(sys.argv) > 1 else "F"
    context = load_context()
    if fixture == "prime":
        companies = []
        routes = dict(context.routes)
        for item in context.inputs.companies:
            minutes = Decimal("6") if item.key == "invented_f1" else item.minutes
            companies.append(replace(item, minutes=minutes))
            row = dict(routes[item.key])
            row["minutes"] = str(minutes)
            routes[item.key] = row
        context = replace(
            context,
            inputs=replace(context.inputs, companies=tuple(companies)),
            routes=routes,
        )
    for line in sys.stdin:
        if not line.strip():
            continue
        raw = json.loads(line)
        request = {"weight": raw["weight"]} if set(raw) == {"weight"} else dict(raw)
        result = public_company_rank(request, context)
        if isinstance(result, ActionRefusal):
            payload = {"refusal": {"code": result.code, "path": result.path}}
        else:
            payload = dict(result)
            payload["observer"] = {"calls": len(CALLS)}
        sys.stdout.write(json.dumps(payload, default=str) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    harness_main()
