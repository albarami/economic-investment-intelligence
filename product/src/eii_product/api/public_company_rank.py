"""Unmounted Public company-rank action bound to verified context."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from eii_core.calc.public_company_rank import (
    PublicCompanyList,
    RankedCompanyList,
    RankRefusal,
    rank_public_companies,
    verify_ranked_result,
)
from eii_product.assistant.catalogue.records import (
    FreeFlowRoute,
    match_computed_company_record,
)
from eii_product.assistant.catalogue.schema import ReturnedFact

ALLOWED_WEIGHTS = frozenset({"standard", "reduced"})
REQUEST_KEYS = frozenset({"weight"})
CALLS: list[dict[str, object]] = []
BOUND: dict[str, RankedCompanyList] = {}
PUBLISHED: dict[str, dict[str, Any]] = {}
SOURCE_HASH = "ab" * 32
TABLE_NAME = "invented_public_routes"


@dataclass(frozen=True)
class ActionRefusal:
    """Closed refusal of the unmounted rank action."""

    code: str
    path: str


@dataclass(frozen=True)
class RankContext:
    """Application-owned verified context. The client cannot supply it."""

    inputs: PublicCompanyList
    delta: Decimal | None
    routes: Mapping[str, Mapping[str, object]]
    cohort: Mapping[str, object] | None = None
    release_id: str = "invented_public_release"


def _fact_id(*parts: str) -> str:
    digest = hashlib.sha256("|".join(parts).encode()).hexdigest()[:32]
    return "f_" + digest


def _lineage(*parts: str) -> str:
    token = hashlib.sha256("|".join(parts).encode()).hexdigest()
    cleaned = "".join(ch for ch in token if ch.isalnum())[:24]
    return "lin_rank_" + cleaned


def _request_refusal(request: Mapping[str, object]) -> ActionRefusal | None:
    extra = [key for key in request if key not in REQUEST_KEYS]
    if extra:
        return ActionRefusal("RANK_REQUEST_FIELD", extra[0])
    weight = request.get("weight")
    if weight not in ALLOWED_WEIGHTS:
        return ActionRefusal("RANK_WEIGHT", "weight")
    return None


def _membership_refusal(context: RankContext) -> ActionRefusal | None:
    keys = [item.key for item in context.inputs.companies]
    if not keys:
        return ActionRefusal("RANK_MEMBERSHIP", "list")
    if len(keys) != len(set(keys)):
        return ActionRefusal("RANK_MEMBERSHIP", "member")
    return None


def _source_refusal(context: RankContext) -> ActionRefusal | None:
    inputs = context.inputs
    if inputs.release_id != context.release_id:
        return ActionRefusal("RANK_SOURCE", "release")
    for item in inputs.companies:
        route = context.routes.get(item.key)
        path = f"routes.{item.key}"
        if route is None:
            return ActionRefusal("RANK_SOURCE", path)
        if route.get("provenance") != "public" or item.provenance != "public":
            return ActionRefusal("RANK_SOURCE", f"{path}.provenance")
        if route.get("geography") != "public" or item.geography != "public":
            return ActionRefusal("RANK_SOURCE", f"{path}.geography")
        if route.get("breakdown") != "none" or item.breakdown != "none":
            return ActionRefusal("RANK_SOURCE", f"{path}.breakdown")
        if route.get("route_id") != item.route_id:
            return ActionRefusal("RANK_SOURCE", f"{path}.metric")
        lineage = route.get("lineage_ref")
        if not isinstance(lineage, str) or not lineage.startswith("lin_"):
            return ActionRefusal("RANK_LINEAGE", f"{path}.lineage_ref")
        if item.lineage_ref != lineage:
            return ActionRefusal("RANK_LINEAGE", f"{path}.lineage_ref")
        if route.get("registered_cell") != item.registered_cell:
            return ActionRefusal("RANK_SOURCE", f"{path}.cell")
        if route.get("node") != item.node:
            return ActionRefusal("RANK_SOURCE", f"{path}.node")
    return None


def _returned(
    fact_id: str,
    metric: str,
    unit: str,
    period: str,
    lineage: str,
) -> ReturnedFact:
    return ReturnedFact(
        fact_id=fact_id,
        metric_key=metric,
        unit=unit,
        period=period,
        geography_kind="public",
        provenance="public",
        evidence_status="inferred",
        lineage_ref=lineage,
        breakdown="none",
    )


def _registry_fact(
    fact_id: str,
    metric: str,
    unit: str,
    value: object,
    period: str,
    lineage: str,
    release_id: str,
    evidence: str,
    label_en: str,
    label_ar: str,
) -> dict[str, Any]:
    return {
        "fact": {
            "fact_id": fact_id,
            "value": value,
            "unit": unit,
            "period": period,
            "geography": {"kind": "public"},
            "provenance": "public",
            "input_classes": ["public"],
            "evidence_status": evidence,
            "reliability": "standard",
            "coverage_keys": ["rows_kept"],
            "caveat_keys": ["limits_named"],
            "label_en": label_en,
            "label_ar": label_ar,
            "lineage_ref": lineage,
            "release_id": release_id,
        },
        "metricKey": metric,
        "presentation": "ordinary",
        "breakdown": "none",
    }


def _registry_input(
    facts: list[dict[str, Any]],
    lineages: list[dict[str, Any]],
    release_id: str,
) -> dict[str, Any]:
    return {
        "facts": facts,
        "releases": [{"releaseId": release_id}],
        "tables": [{"releaseId": release_id, "tableName": TABLE_NAME}],
        "lineages": lineages,
        "sources": [
            {
                "sourceId": "src_invented_public",
                "kind": "public_dataset",
                "inputClass": "public",
                "publisher": "Invented Public Publisher",
                "datasetOrPage": "Invented free-flow route table",
                "licenceOrTerms": "Invented terms for this fixture",
                "licenceBasis": "dataset",
                "termsWords": "Keep the invented publisher credit.",
                "termsReadOn": "2024-01-12",
                "retrievalDate": "2024-03-14",
                "sha256": SOURCE_HASH,
            }
        ],
    }


def _lineage_row(lineage: str, fact_id: str, release_id: str) -> dict[str, Any]:
    return {
        "lineageId": lineage,
        "factId": fact_id,
        "releaseId": release_id,
        "tableName": TABLE_NAME,
        "method": "C16 free-flow company rank",
        "methodVersion": "C16-v1",
        "sourceIds": ["src_invented_public"],
        "inputClasses": ["public"],
    }


def _project(
    result: RankedCompanyList,
    context: RankContext,
    weight: str,
    invocation: str,
) -> dict[str, Any]:
    records: dict[str, Any] = {}
    web_records: dict[str, Any] = {}
    facts: dict[str, ReturnedFact] = {}
    routes: dict[str, FreeFlowRoute] = {}
    registry: dict[str, Any] = {}
    registry_facts: list[dict[str, Any]] = []
    lineages: list[dict[str, Any]] = []
    period = context.inputs.period
    raw_weight = 1 if weight == "standard" else 0.5
    for row in result.rows:
        if row.rank is None:
            continue
        seed = (
            invocation,
            row.key,
            weight,
            context.release_id,
            period,
            str(result.delta),
            result.method_version,
        )
        rank_id = _fact_id(*seed, "rank")
        best_id = _fact_id(*seed, "best")
        worst_id = _fact_id(*seed, "worst")
        route_id = _fact_id(*seed, "route")
        weight_id = _fact_id(*seed, "weight")
        lineage = _lineage(*seed)
        facts[rank_id] = _returned(rank_id, "company_fit_rank", "rank", period, lineage)
        facts[best_id] = _returned(
            best_id, "company_rank_best", "rank", period, lineage
        )
        facts[worst_id] = _returned(
            worst_id, "company_rank_worst", "rank", period, lineage
        )
        facts[weight_id] = _returned(
            weight_id, "rank_criterion_weight", "ratio", period, lineage
        )
        source = context.routes[row.key]
        routes[route_id] = FreeFlowRoute(
            fact_id=route_id,
            metric_key="free_flow_drive_time",
            unit="minutes",
            minutes=str(row.minutes),
            period=period,
            geography_kind="public",
            provenance="public",
            evidence_status="observed",
            lineage_ref=str(source["lineage_ref"]),
            breakdown="none",
            release_id=context.release_id,
            origin=context.inputs.origin,
            registered_cell=str(source["registered_cell"]),
            node=str(source["node"]),
            source_row=str(source["source_row"]),
            method_version=result.method_version,
        )
        rank_slots: dict[str, object] = {"rank": rank_id}
        stability_slots: dict[str, object] = {"best": best_id, "worst": worst_id}
        criteria_slots = {route_id: weight_id}
        record = {
            "firm_fit_rank": rank_slots,
            "rank_stability": stability_slots,
            "criteria": criteria_slots,
            "values": {
                rank_id: row.rank,
                best_id: row.best,
                worst_id: row.worst,
                route_id: str(row.minutes),
                weight_id: raw_weight,
            },
        }
        matched = match_computed_company_record(
            {
                "firm_fit_rank": rank_slots,
                "rank_stability": stability_slots,
            },
            criteria_slots,
            facts,
            routes,
        )
        if matched is not None:
            raise RuntimeError(matched.rule_code)
        records[row.key] = record
        web_records[row.key] = {
            "firm_fit_rank": [
                {
                    "name": "rank",
                    "factId": rank_id,
                    "metric": "company_fit_rank",
                    "provenance": "public",
                }
            ],
            "rank_stability": [
                {
                    "name": "best",
                    "factId": best_id,
                    "metric": "company_rank_best",
                    "provenance": "public",
                },
                {
                    "name": "worst",
                    "factId": worst_id,
                    "metric": "company_rank_worst",
                    "provenance": "public",
                },
            ],
            "criteria": [{"valueId": route_id, "weightId": weight_id}],
        }
        minutes_value: float | None = (
            float(row.minutes) if row.minutes is not None else None
        )
        for fact_id, metric, unit, value, evidence, label_en, label_ar in (
            (
                rank_id,
                "company_fit_rank",
                "rank",
                row.rank,
                "inferred",
                "Company rank",
                "ترتيب الشركة",
            ),
            (
                best_id,
                "company_rank_best",
                "rank",
                row.best,
                "inferred",
                "Best rank",
                "أفضل ترتيب",
            ),
            (
                worst_id,
                "company_rank_worst",
                "rank",
                row.worst,
                "inferred",
                "Worst rank",
                "أسوأ ترتيب",
            ),
            (
                route_id,
                "free_flow_drive_time",
                "minutes",
                minutes_value,
                "observed",
                "Free-flow drive time",
                "زمن القيادة في حركة حرة",
            ),
            (
                weight_id,
                "rank_criterion_weight",
                "ratio",
                raw_weight,
                "inferred",
                "Drive-time weight",
                "وزن زمن القيادة",
            ),
        ):
            registry_facts.append(
                _registry_fact(
                    fact_id,
                    metric,
                    unit,
                    value,
                    period,
                    lineage if fact_id != route_id else str(source["lineage_ref"]),
                    context.release_id,
                    evidence,
                    label_en,
                    label_ar,
                )
            )
            lineages.append(
                _lineage_row(
                    lineage if fact_id != route_id else str(source["lineage_ref"]),
                    fact_id,
                    context.release_id,
                )
            )
        registry[rank_id] = {"metric": "company_fit_rank", "value": row.rank}
        registry[best_id] = {"metric": "company_rank_best", "value": row.best}
        registry[worst_id] = {"metric": "company_rank_worst", "value": row.worst}
        registry[route_id] = {
            "metric": "free_flow_drive_time",
            "value": str(row.minutes),
            "unit": "minutes",
        }
        registry[weight_id] = {
            "metric": "rank_criterion_weight",
            "value": raw_weight,
            "unit": "ratio",
        }
    cohort = None
    if context.cohort is not None:
        share_id = _fact_id(invocation, "cohort", "share")
        numerator_id = _fact_id(invocation, "cohort", "numerator")
        denominator_id = _fact_id(invocation, "cohort", "denominator")
        period_id = _fact_id(invocation, "cohort", "period")
        cohort_lineage = str(context.cohort.get("lineage_ref", "lin_invented_cohort"))
        raw_share = context.cohort.get("share_percent")
        cohort_share = float(str(raw_share))
        cohort = {
            "section": "observed",
            "label": context.cohort.get("label"),
            "numerator": context.cohort.get("numerator"),
            "denominator": context.cohort.get("denominator"),
            "period": context.cohort.get("period"),
            "share_percent": context.cohort.get("share_percent"),
            "geography": context.cohort.get("geography"),
            "share_id": share_id,
            "numerator_id": numerator_id,
            "denominator_id": denominator_id,
            "period_id": period_id,
        }
        cohort_rows: tuple[tuple[str, str, str, object, str, str], ...] = (
            (
                share_id,
                "base_rate_share",
                "percent",
                cohort_share,
                "Cohort share",
                "حصة المجموعة",
            ),
            (
                numerator_id,
                "base_rate_numerator",
                "count",
                int(str(context.cohort.get("numerator"))),
                "Cohort numerator",
                "بسط المجموعة",
            ),
            (
                denominator_id,
                "base_rate_denominator",
                "count",
                int(str(context.cohort.get("denominator"))),
                "Cohort denominator",
                "مقام المجموعة",
            ),
            (
                period_id,
                "calendar_year",
                "calendar_year",
                str(context.cohort.get("period")),
                "Cohort period",
                "فترة المجموعة",
            ),
        )
        for fact_id, metric, unit, cohort_value, label_en, label_ar in cohort_rows:
            registry_facts.append(
                _registry_fact(
                    fact_id,
                    metric,
                    unit,
                    cohort_value,
                    period,
                    cohort_lineage,
                    context.release_id,
                    "observed",
                    label_en,
                    label_ar,
                )
            )
            lineages.append(_lineage_row(cohort_lineage, fact_id, context.release_id))
    return {
        "computed": True,
        "invocation": invocation,
        "weight": weight,
        "ordered_keys": list(result.ordered_keys),
        "records": records,
        "web_records": web_records,
        "registry_input": _registry_input(registry_facts, lineages, context.release_id),
        "facts": {key: fact.__dict__ for key, fact in facts.items()},
        "routes": {key: route.__dict__ for key, route in routes.items()},
        "registry": registry,
        "unranked": [
            {"key": row.key, "reason": row.reason}
            for row in result.rows
            if row.rank is None
        ],
        "cohort": cohort,
        "release_id": context.release_id,
        "method_version": result.method_version,
        "input_weight": str(result.input_weight),
        "normalised_weight": str(result.normalised_weight),
    }


def public_company_rank(
    request: Mapping[str, object],
    context: RankContext,
) -> dict[str, Any] | ActionRefusal:
    """Run one closed weight action against verified Public context."""
    refused = _request_refusal(request)
    if refused is not None:
        return refused
    if context.delta is None:
        return ActionRefusal("RANK_DELTA_UNSET", "delta")
    refused = _membership_refusal(context)
    if refused is not None:
        return refused
    refused = _source_refusal(context)
    if refused is not None:
        return refused
    weight = request["weight"]
    assert isinstance(weight, str)
    CALLS.append({"weight": weight, "release_id": context.release_id})
    ranked = rank_public_companies(context.inputs, weight, context.delta)  # type: ignore[arg-type]
    if isinstance(ranked, RankRefusal):
        return ActionRefusal(ranked.code, ranked.path)
    invocation = _fact_id(
        weight, context.release_id, str(len(CALLS)), str(context.delta)
    )
    BOUND[invocation] = ranked
    published = _project(ranked, context, weight, invocation)
    checked = verify_ranked_result(ranked, context.inputs, weight, context.delta)  # type: ignore[arg-type]
    if checked is not None:
        return ActionRefusal("RANK_UNCOMPUTED", "result")
    PUBLISHED[invocation] = published
    return published


def verify_published(
    published: Mapping[str, Any],
    context: RankContext,
    request: Mapping[str, object],
) -> ActionRefusal | None:
    """Refuse a projection that is not the bound core return."""
    invocation = published.get("invocation")
    if not isinstance(invocation, str) or invocation not in BOUND:
        return ActionRefusal("RANK_UNCOMPUTED", "result")
    stored = PUBLISHED.get(invocation)
    if stored is None:
        return ActionRefusal("RANK_UNCOMPUTED", "result")
    if published.get("records") != stored.get("records"):
        return ActionRefusal("RANK_BINDING", "records")
    if published.get("ordered_keys") != stored.get("ordered_keys"):
        return ActionRefusal("RANK_BINDING", "ordered_keys")
    del request
    return None
