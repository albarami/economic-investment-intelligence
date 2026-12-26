"""Facts and holding-zone multiples of one closed point read."""

from collections.abc import Mapping, Sequence
from decimal import Decimal
from typing import Any, cast

from eii_core.calc.facts import CalculationFact
from eii_core.calc.point_reads import (
    PERIOD_ABSENT,
    PointFeature,
    SourceRef,
    ZoneMultiple,
    electricity_multiple_of_zone,
)
from eii_core.calc.public_methods import reliability
from eii_core.facts import Fact, fact_id
from eii_product.api.public_layers import (
    UtilityRows,
    zone_momentum_result,
    zone_utility_rows,
)
from eii_product.store.protocol import ReleaseStore

HEALTH_TABLE = "pub_health_centre"
RAIL_TABLE = "pub_rail_plan"


def distance_fact(
    store: ReleaseStore,
    area_id: str,
    metric: str,
    key: str,
    found: Any,
    row: PointFeature | None,
    metres: int | None = None,
) -> Fact:
    """One inferred straight-line distance, qualified by the exact feature key."""
    del row
    geography = {"kind": "area_shape", "area_id": area_id}
    period = found.period
    identifier = fact_id(
        release_id=store.release_id,
        metric_key=metric,
        geography=geography,
        period=period,
        qualifiers={"feature_key": key},
    )
    value = found.distance_m if metres is None else metres
    table = HEALTH_TABLE if metric == "centre_distance" else RAIL_TABLE
    return Fact.model_validate(
        dict(
            fact_id=identifier,
            value=value,
            unit="metres",
            period=period,
            geography=geography,
            provenance="public",
            input_classes=["public", "user_input"],
            evidence_status="inferred",
            reliability="not_applicable",
            coverage_keys=[],
            caveat_keys=["your_inputs"],
            label_en="Straight-line distance",
            label_ar="المسافة بخط مستقيم",
            lineage_ref=lineage_of(store, table),
            release_id=store.release_id,
        )
    )


def count_fact(store: ReleaseStore, area_id: str, found: Any) -> Fact:
    """The observed closed-disk count of centres, with no feature qualifier."""
    geography = {"kind": "area_shape", "area_id": area_id}
    identifier = fact_id(
        release_id=store.release_id,
        metric_key="centres_in_radius",
        geography=geography,
        period=found.period,
        qualifiers={},
    )
    return Fact.model_validate(
        dict(
            fact_id=identifier,
            value=int(found.value),
            unit="count",
            period=found.period,
            geography=geography,
            provenance="public",
            input_classes=["public"],
            evidence_status="observed",
            reliability=reliability(int(found.value)),
            coverage_keys=[],
            caveat_keys=["calculated"],
            label_en="Centres inside the closed distance",
            label_ar="المراكز الصحية ضمن المسافة المختارة",  # pending-native-review
            lineage_ref=lineage_of(store, HEALTH_TABLE),
            release_id=store.release_id,
        )
    )


def place_fact(
    store: ReleaseStore,
    area_id: str,
    table: str,
    key: str | None,
    value: int,
) -> Fact:
    """One Fact of the listed places on the pin, with the chain of their table.

    With a key it is the inferred straight-line distance to that place; with
    none it is the observed count of the places of this table in the reach.
    The two place tables never share a Fact: the table is in each identity.
    """
    distance = key is not None
    geography = {"kind": "area_shape", "area_id": area_id}
    metric = "place_straight_distance" if distance else "places_in_reach"
    qualifiers = {"source_table": table, **({"feature_key": key} if key else {})}
    return Fact.model_validate(
        dict(
            fact_id=fact_id(
                release_id=store.release_id,
                metric_key=metric,
                geography=geography,
                period=PERIOD_ABSENT,
                qualifiers=qualifiers,
            ),
            value=value,
            unit="metres" if distance else "count",
            period=PERIOD_ABSENT,
            geography=geography,
            provenance="public",
            input_classes=["public", "user_input"] if distance else ["public"],
            evidence_status="inferred" if distance else "observed",
            reliability="not_applicable" if distance else reliability(value),
            coverage_keys=[],
            caveat_keys=["your_inputs"] if distance else ["calculated"],
            label_en="Straight-line distance"
            if distance
            else "Listed places inside the reach",
            label_ar="المسافة بخط مستقيم"
            if distance
            else "الأماكن المدرجة داخل النطاق",
            lineage_ref=lineage_of(store, table),
            release_id=store.release_id,
        )
    )


def holding_multiples(
    store: ReleaseStore, outlines: Sequence[Mapping[str, Any]]
) -> tuple[list[dict[str, Any]], list[str], list[Fact]]:
    """C9 ratios of the holding zones, and the series from low to high.

    A release without the table, or with no electricity row of the two years,
    has no multiple: that is an absence. Rows without their national totals,
    or totals without rows, are no absence and fail as they did.
    """
    declared = {row["table_name"] for row in read_manifest(store)}
    held: UtilityRows = ([], [])
    if "pub_zone_utility" in declared:
        held = zone_utility_rows(store)
    if held == ([], []):
        return (
            [
                {
                    "zone_key": outline["feature_id"],
                    "state": "no_multiple",
                    "reason": "missing_input",
                    "fact_id": None,
                    "year_before": None,
                    "year_after": None,
                }
                for outline in outlines
            ],
            [],
            [],
        )
    result, calc_ctx = zone_momentum_result(store, held)
    series = list(reversed(result["order_unrounded"]))
    facts: list[Fact] = []
    slots: list[dict[str, Any]] = []
    # The multiple is of the utility table: the source of the zone's own row,
    # or of the table when the zone has none; never the source of the outline.
    _ref, lines, credits = calc_ctx.chain("pub_zone_utility")
    dated = {row["source_id"]: str(row["retrieved_on"]) for row in credits}
    of_zone = {"zone:" + row["zone_code"]: row["source_id"] for row in held[0]}
    for outline in outlines:
        key = outline["feature_id"]
        values = result["zones"].get(key)
        ratio = values.get("ranked_ratio") if isinstance(values, dict) else None
        source_id = of_zone.get(key, lines[0]["source_id"])
        source = SourceRef(source_id, dated[source_id], None)
        if isinstance(values, dict) and values["ranked_unrounded"] is True:
            built = calc_ctx.calculated(
                cast(CalculationFact, ratio),
                qualifiers={"utility": "electricity"},
                caveats=("activity_proxy_not_population",),
            )
            passed = electricity_multiple_of_zone(
                ZoneMultiple(
                    key,
                    Decimal(str(built.value)) if built else None,
                    2021,
                    2025,
                    None,
                    source,
                )
            )
            if built:
                facts.append(built)
            slots.append(
                {
                    "zone_key": key,
                    "state": passed.state,
                    "reason": passed.reason,
                    "fact_id": None if built is None else built.fact_id,
                    "year_before": passed.year_before,
                    "year_after": passed.year_after,
                }
            )
            continue
        reason = (
            "below_ranking_floor"
            if isinstance(ratio, CalculationFact)
            else (
                "missing_input"
                if values is None
                else getattr(values, "reason", "no_denominator")
            )
        )
        passed = electricity_multiple_of_zone(
            ZoneMultiple(key, None, None, None, reason, source)
        )
        slots.append(
            {
                "zone_key": key,
                "state": passed.state,
                "reason": passed.reason,
                "fact_id": None,
                "year_before": None,
                "year_after": None,
            }
        )
    return slots, series, facts


def read_manifest(store: ReleaseStore) -> list[dict[str, Any]]:
    from eii_product.tools.public_context_tools import read

    return read(store, "public_release_manifest")


def lineage_of(store: ReleaseStore, table: str) -> str:
    from eii_product.tools.public_context_tools import read

    lines = read(store, "public_lineage_for_table", table_name=table)
    refs = {row["lineage_id"] for row in lines}
    if len(refs) != 1:
        raise ValueError("lineage_ambiguous" if refs else "missing_input")
    return str(next(iter(refs)))
