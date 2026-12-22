"""Application-only company list records; never a brief or model selection."""

from collections.abc import Mapping
from dataclasses import dataclass

from eii_product.assistant.catalogue.schema import (
    FACT_ID,
    LINEAGE,
    Catalogue,
    Refusal,
    ReturnedFact,
)
from eii_product.assistant.catalogue.slots import match_slots, returned_fact_refusal

ROUTE_METRIC = "free_flow_drive_time"
ROUTE_UNIT = "minutes"
RANK_TEMPLATE_EN = "Rank {rank}."
RANK_TEMPLATE_AR = "الترتيب {rank}."
STABILITY_TEMPLATE_EN = (
    "Rank ranges from {best} to {worst} within the stated weight range. "
    "The rank does not change."
)
STABILITY_TEMPLATE_AR = (
    "يتراوح الترتيب بين {best} و{worst} ضمن نطاق الوزن المحدد. لا يتغير الترتيب."
)


@dataclass(frozen=True)
class FreeFlowRoute:
    """Typed application route binding. Never a ReturnedFact or card field."""

    fact_id: str
    metric_key: str
    unit: str
    minutes: str
    period: str
    geography_kind: str
    provenance: str
    evidence_status: str
    lineage_ref: str
    breakdown: str
    release_id: str
    origin: str
    registered_cell: str
    node: str
    source_row: str
    method_version: str


def match_company_record(
    catalogue: Catalogue,
    records: Mapping[str, dict[str, object]],
    criteria: Mapping[str, str],
    facts: Mapping[str, ReturnedFact],
) -> Refusal | None:
    """Match the two record templates and their Public values and weight facts."""
    if "rank_stability" not in records:
        return Refusal("COMPANION_MISSING", "rank_stability")
    if set(records) != {"firm_fit_rank", "rank_stability"}:
        return Refusal("RECORD_KEYS", "records")
    for key, slots in records.items():
        claim = catalogue.find_claim(key)
        if claim is None or claim.subject != "register_company":
            return Refusal("RECORD_TEMPLATE", key)
        refusal = match_slots(catalogue, key, slots, facts, item_path=key)
        if refusal is not None:
            return refusal
    if not criteria:
        return Refusal("RANK_CRITERIA", "criteria")
    for value_id, weight_id in criteria.items():
        for identity in (value_id, weight_id):
            fact = facts.get(identity)
            if fact is None:
                return Refusal("RANK_CRITERION_FACT", "criteria")
            refusal = returned_fact_refusal(fact, identity, "criteria")
            if refusal is not None:
                return refusal
            if fact.provenance != "public":
                return Refusal("RANK_CRITERION_PROVENANCE", "criteria")
        if facts[weight_id].metric_key != "rank_criterion_weight":
            return Refusal("RANK_WEIGHT_METRIC", "criteria")
        if facts[weight_id].unit != "ratio":
            return Refusal("RANK_WEIGHT_UNIT", "criteria")
    return None


def route_refusal(route: FreeFlowRoute, bound: str) -> Refusal | None:
    """Refuse a typed route whose key, unit, identity or chain is wrong."""
    if route.fact_id != bound or FACT_ID.fullmatch(route.fact_id) is None:
        return Refusal("RANK_CRITERION_FACT", "criteria")
    if LINEAGE.fullmatch(route.lineage_ref) is None:
        return Refusal("LINEAGE_REF", "criteria")
    if route.metric_key != ROUTE_METRIC or route.unit != ROUTE_UNIT:
        return Refusal("RANK_CRITERION_FACT", "criteria")
    if route.provenance != "public":
        return Refusal("RANK_CRITERION_PROVENANCE", "criteria")
    if route.geography_kind != "public" or route.breakdown != "none":
        return Refusal("RANK_SOURCE", "criteria")
    if route.evidence_status not in {"observed", "inferred", "still_to_test"}:
        return Refusal("RANK_CRITERION_FACT", "criteria")
    return None


def match_computed_company_record(
    records: Mapping[str, dict[str, object]],
    criteria: Mapping[str, str],
    facts: Mapping[str, ReturnedFact],
    routes: Mapping[str, FreeFlowRoute],
) -> Refusal | None:
    """Match a computed list record whose criterion value is a typed route."""
    if "rank_stability" not in records:
        return Refusal("COMPANION_MISSING", "rank_stability")
    if set(records) != {"firm_fit_rank", "rank_stability"}:
        return Refusal("RECORD_KEYS", "records")
    rank_slots = records["firm_fit_rank"]
    stability = records["rank_stability"]
    if set(rank_slots) != {"rank"} or set(stability) != {"best", "worst"}:
        return Refusal("RECORD_SLOT", "records")
    for identity, metric in (
        (rank_slots["rank"], "company_fit_rank"),
        (stability["best"], "company_rank_best"),
        (stability["worst"], "company_rank_worst"),
    ):
        if not isinstance(identity, str):
            return Refusal("RECORD_SLOT", "records")
        fact = facts.get(identity)
        if fact is None:
            return Refusal("RECORD_SLOT", "records")
        refusal = returned_fact_refusal(fact, identity, "records")
        if refusal is not None:
            return refusal
        if fact.metric_key != metric or fact.unit != "rank":
            return Refusal("RECORD_SLOT", "records")
        if fact.provenance != "public":
            return Refusal("SUBJECT_PROVENANCE", "records")
    if len(criteria) != 1:
        return Refusal("RANK_CRITERIA", "criteria")
    value_id, weight_id = next(iter(criteria.items()))
    route = routes.get(value_id)
    if route is None:
        return Refusal("RANK_CRITERION_FACT", "criteria")
    refusal = route_refusal(route, value_id)
    if refusal is not None:
        return refusal
    weight = facts.get(weight_id)
    if weight is None:
        return Refusal("RANK_CRITERION_FACT", "criteria")
    refusal = returned_fact_refusal(weight, weight_id, "criteria")
    if refusal is not None:
        return refusal
    if weight.provenance != "public":
        return Refusal("RANK_CRITERION_PROVENANCE", "criteria")
    if weight.metric_key != "rank_criterion_weight":
        return Refusal("RANK_WEIGHT_METRIC", "criteria")
    if weight.unit != "ratio":
        return Refusal("RANK_WEIGHT_UNIT", "criteria")
    return None
