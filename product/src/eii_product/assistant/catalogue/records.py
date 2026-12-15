"""Application-only company list records; never a brief or model selection."""

from collections.abc import Mapping

from eii_product.assistant.catalogue.schema import Catalogue, Refusal, ReturnedFact
from eii_product.assistant.catalogue.slots import match_slots, returned_fact_refusal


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
