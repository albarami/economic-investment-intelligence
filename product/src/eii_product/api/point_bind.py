"""Closed helpers that name the metric and feature of one point Fact."""

from collections.abc import Mapping
from typing import Any

from eii_core.facts import Fact


def point_metric(fact: Fact, payload: Mapping[str, Any]) -> str:
    """The point metric of this Fact, or ranked_ratio for a reused C9 Fact."""
    within = payload.get("within") or {}
    if within.get("count_fact_id") == fact.fact_id:
        return "centres_in_radius"
    nearest = payload.get("nearest") or {}
    if fact.fact_id in nearest.get("fact_ids", []):
        return "centre_distance"
    station = payload.get("station") or {}
    if fact.fact_id in station.get("fact_ids", []):
        return "station_distance"
    if any(item.get("fact_id") == fact.fact_id for item in within.get("items") or []):
        return "centre_distance"
    return "ranked_ratio"


def feature_of(fact_id: str, payload: Mapping[str, Any], metric: str) -> str:
    """The feature key bound to this distance Fact."""
    if metric == "station_distance":
        slot = payload.get("station") or {}
        keys, ids = slot.get("keys", []), slot.get("fact_ids", [])
        return str(keys[ids.index(fact_id)])
    nearest = payload.get("nearest") or {}
    if fact_id in nearest.get("fact_ids", []):
        keys, ids = nearest.get("keys", []), nearest.get("fact_ids", [])
        return str(keys[ids.index(fact_id)])
    within = payload.get("within") or {}
    for item in within.get("items") or []:
        if item.get("fact_id") == fact_id:
            return str(item["key"])
    raise ValueError("chain_refused")
