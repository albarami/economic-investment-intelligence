"""Strict application facts, semantic identities and Public lineage (DAT-90-95).

Only units and geography kinds reached by built tools are admitted. Calculation
results retain their existing dataclasses in calc.facts.
"""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal
from hashlib import sha256
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, model_validator

from eii_core.calc import least_real
from eii_core.calc.facts import SourceChain

UNITS = frozenset(
    {
        "count",
        "ratio",
        "percent",
        "calendar_month",
        "size_band",
        "qar_per_month",
        "qar_thousand",
        "qar",
        "published_text",
        "metres",
        "calendar_date",
        "radiance_nw_cm2_sr",
        "relative_index",
        "square_metre",
        "qar_per_ft2",
        "qar_per_m2",
        "calendar_year",
        "usd_million",
        "usd_thousand",
        "metric_tons",
        "kilometres",
        "usd_current_thousand",
        "usd_current",
        "kilograms",
        "announced_jobs",
        "decimal_degree",
        "qar_million",
    }
)
TRADE_UNIT_TABLES: dict[str, tuple[str, ...]] = {
    "usd_thousand": ("lin_pub_baci_trade",),
    "metric_tons": ("lin_pub_baci_trade",),
    "kilometres": ("lin_pub_gravity_bilateral",),
    "usd_current_thousand": ("lin_pub_gravity_bilateral",),
    "kilograms": ("lin_pub_customs_import",),
    "usd_current": (
        "lin_pub_atlas_country_product_year",
        "lin_pub_atlas_country_partner_product_year",
    ),
}
METRIC_KEYS = frozenset(
    (
        "bulk_month",
        "place_listing",
        "listed_place_count",
        "district_residents",
        "guide_price_class",
        "guide_price_published",
        "guide_price_low",
        "guide_price_high",
        "guide_price_low_published",
        "guide_price_high_published",
        "rail_feature",
        "health_centre_name",
        "permitted_use",
        "poi_category",
        "address_zone",
        "address_street",
        "address_building",
        "parcel_area",
        "landmark_name",
        "fdi_company",
        "fdi_capex",
        "fdi_jobs",
        "fdi_location",
        "fdi_field",
        "district_sale",
        "district_sale_count",
        "building_permits",
        "radiance_class",
        "electricity_growth_class",
        "register_company_point",
        "register_company_name",
        "night_lights_radiance",
        "venue_busyness_index",
        "population_grid_people",
        "active_count",
        "including_ratio",
        "including_percent",
        "excluding_percent",
        "churn_low",
        "churn_high",
        "undated_count",
        "bulk_share",
        "arrivals",
        "beverages",
        "building_rent",
        "change",
        "change_percent",
        "compensation",
        "compensation_percent",
        "employees",
        "establishments",
        "facilities",
        "firms_per_tower",
        "fixed_composition_change",
        "fixed_composition_percent",
        "food",
        "goods_percent",
        "guests",
        "licence_density",
        "local_count",
        "location_quotient",
        "lq_high",
        "lq_low",
        "mean_after",
        "mean_before",
        "mix",
        "mix_share",
        "national_ratio",
        "populated_groups",
        "purchases",
        "ranked_ratio",
        "relative",
        "sales",
        "services_percent",
        "size_class",
        "stocks",
        "surplus_percent",
        "within",
        "zone_ratio",
        "place_distance_metres",
        "place_confidence",
        "venue_visits",
        "found_near_quotient",
        "place_source_release",
        "place_check_date",
        "place_name",
        "place_licence",
        "place_source_attribution",
        "accident_count",
        "accident_source_zone",
        "building_height_pairs",
        "building_height_mean_signed_error",
        "building_height_mean_abs_error",
        "building_height_median_abs_error",
        "trade_reporter_measure",
        "centre_distance",
        "station_distance",
        "centres_in_radius",
        "place_straight_distance",
        "places_in_reach",
        "parcel_date",
        "census_residents",
        "municipality_residents",
        "municipality_licences_active",
        "municipality_permit_documents",
        "customs_import_qar",
        "customs_import_million",
        "hotel_occupancy",
        "hotel_adr",
        "hotel_revpar",
        "issued_count",
        "cancelled_count",
        "issued_total",
        "cancelled_total",
        "cancelled_without_bulk",
        "residents_count",
        "residents_share",
        "pay_monthly_mean",
        "pay_paid_workers",
        "size_establishments",
        "size_employees",
        "size_establishments_share",
        "size_employees_share",
        "size_employees_per_establishment",
        "transit_users",
        "transit_users_year",
        "transit_users_change",
        "venue_visits_change",
    )
)
QUALIFIER_KEYS = frozenset(
    {
        "activity",
        "table_code",
        "indicator",
        "size_class",
        "nationality_group",
        "breakdown_key",
        "utility",
        "use_category",
        "price_basis",
        "facility_type",
        "trade_type",
        "base_period",
        "base_geography",
        "base_geography_kind",
        "treatment",
        "month",
        "source_table",
        "origin",
        "routing_method",
        "routing_graph",
        "category",
        "language",
        "age_band",
        "sex",
        "day_of_week",
        "hour",
        "height_source",
        "field",
        # The pub_comtrade_trade catalogue key; period stays in Fact.period.
        "series_role",
        "reporter_code",
        "partner_code",
        "partner2_code",
        "frequency",
        "flow_code",
        "classification",
        "classification_revision",
        "product_code",
        "aggregation_level",
        "customs_code",
        "transport_mode_code",
        "valuation_basis",
        "measure",
        "feature_key",
        "goods",
        "star_class",
        "series",
        "period",
        "age_group",
        "mode",
    }
)
PERMIT_AREA_LINEAGE = "lin_pub_building_permits_area_c18_v1"
# The chains of the three point metrics: the distance to a centre and the count
# of centres are of the health table, the distance to a station of the rail plan.
POINT_HEALTH_LINEAGE = "lin_pub_health_centre"
POINT_RAIL_LINEAGE = "lin_pub_rail_plan"
# The chains of the listed places at a pressed spot: the straight-line distance
# to a listed place and the count of the listed places of one table in the reach
# are of that place table, on a pin of any of its three modes.
POINT_PLACE_LINEAGES = ("lin_pub_place", "lin_pub_place_fsq")
KEY = re.compile(r"[a-z][a-z0-9_]*")
HASH = re.compile(r"[0-9a-f]{64}")
SIZE_BAND = re.compile(r"(?:no_payroll|s[0-9]{2}_(?:[0-9]{2}|plus))")


class Fact(BaseModel):
    """Exactly the fifteen application fields; no coercion or extra fields."""

    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)
    fact_id: str
    # JSON Decimal parsing accepts digit-only strings; prefer the declared text
    # branch so published references retain their exact type and spelling.
    value: str | Decimal | int | float | None
    unit: str
    period: str
    geography: dict[str, str]
    provenance: Literal["public", "synthetic", "simulated", "suppressed"]
    input_classes: list[Literal["public", "synthetic", "simulated", "user_input"]]
    evidence_status: Literal["observed", "inferred", "still_to_test"]
    reliability: Literal["standard", "low_count", "not_applicable"]
    coverage_keys: list[str]
    caveat_keys: list[str]
    label_en: str
    label_ar: str
    lineage_ref: str
    release_id: str

    @model_validator(mode="after")
    def contract(self) -> Self:
        for field_text, pattern, reason in (
            (self.fact_id, r"f_[0-9a-f]{32}", "fact_id_invalid"),
            (self.release_id, r"[0-9a-f]{64}", "release_id_invalid"),
            (self.lineage_ref, r"lin_[a-z0-9_]+", "lineage_ref_invalid"),
        ):
            if re.fullmatch(pattern, field_text) is None:
                raise ValueError(reason)
        if len(self.period) < 4:
            raise ValueError("period_invalid")
        if not self.label_en or not self.label_ar:
            raise ValueError("label_empty")
        if any(c.isdigit() for c in self.label_en + self.label_ar):
            raise ValueError("label_digit")
        if any(KEY.fullmatch(k) is None for k in self.coverage_keys + self.caveat_keys):
            raise ValueError("key_invalid")
        geo = self.geography
        if geo == {"kind": "national"}:
            pass
        elif geo.get("kind") == "area_shape":
            context_area = (
                set(geo) == {"kind", "area_id"}
                and self.provenance == "public"
                and self.input_classes == ["public"]
                and self.evidence_status == "observed"
                and "calculated" in self.caveat_keys
                and (
                    (
                        self.unit == "radiance_nw_cm2_sr"
                        and "night_lights_not_activity" in self.caveat_keys
                        and "grid_cells_summed" not in self.caveat_keys
                    )
                    or (
                        self.unit == "count" and "grid_cells_summed" in self.caveat_keys
                    )
                )
            )
            permit_area = (
                set(geo) == {"kind", "area_id", "apportioned_from"}
                and self.unit == "count"
                and self.provenance == "public"
                and self.input_classes == ["public"]
                and self.evidence_status == "inferred"
                and self.caveat_keys == ["apportioned_estimate"]
                and self.lineage_ref == PERMIT_AREA_LINEAGE
                and re.fullmatch(r"municipality:[^\s:,;|]+", geo["apportioned_from"])
            )
            # A pin names its mode; the pattern below checks the rest of it.
            pin_mode = geo.get("area_id", "").split("/")[2:3]
            point_distance = (
                set(geo) == {"kind", "area_id"}
                and pin_mode in (["distance"], ["walk"], ["drive"])
                and self.lineage_ref
                in (POINT_HEALTH_LINEAGE, POINT_RAIL_LINEAGE, *POINT_PLACE_LINEAGES)
                and self.unit == "metres"
                and self.provenance == "public"
                and self.input_classes == ["public", "user_input"]
                and self.evidence_status == "inferred"
                and self.caveat_keys == ["your_inputs"]
                and "apportioned_from" not in geo
            )
            point_count = (
                set(geo) == {"kind", "area_id"}
                and (
                    (
                        pin_mode == ["distance"]
                        and self.lineage_ref == POINT_HEALTH_LINEAGE
                    )
                    or (
                        pin_mode in (["distance"], ["walk"], ["drive"])
                        and self.lineage_ref in POINT_PLACE_LINEAGES
                    )
                )
                and self.unit == "count"
                and self.provenance == "public"
                and self.input_classes == ["public"]
                and self.evidence_status == "observed"
                and self.caveat_keys == ["calculated"]
                and "apportioned_from" not in geo
            )
            area_pattern = r"ma1/[0-9a-f]{16}/(?:polygon/[0-9a-f]{64}|(?:distance|walk|drive)/(?:0|[1-9][0-9]*)/(?:none|0|[1-9][0-9]*)/-?(?:0|[1-9][0-9]*)\.[0-9]{6}/-?(?:0|[1-9][0-9]*)\.[0-9]{6})"
            if (
                not (context_area or permit_area or point_distance or point_count)
                or re.fullmatch(area_pattern, geo["area_id"]) is None
                or geo["area_id"].split("/")[1] != self.release_id[:16]
            ):
                raise ValueError("geography_invalid")
        elif set(geo) == {"kind", "public_code"} and geo["kind"] == "public":
            if (
                re.fullmatch(
                    r"(zone|municipality|district|place|cell|feature|building):.+",
                    geo["public_code"],
                )
                is None
            ):
                raise ValueError("geography_invalid")
        else:
            raise ValueError("geography_invalid")
        if geo.get("public_code", "").startswith("building:"):
            if (
                self.provenance != "public"
                or self.input_classes != ["public"]
                or self.evidence_status not in {"observed", "inferred"}
            ):
                raise ValueError("building_status_invalid")
            if self.unit != "metres":
                raise ValueError("building_unit_invalid")
        if (
            geo.get("public_code", "").startswith(("cell:", "feature:"))
            or self.unit in {"square_metre", "qar_per_ft2", "qar_per_m2"}
        ) and (self.provenance, self.input_classes, self.evidence_status) != (
            "public",
            ["public"],
            "observed",
        ):
            raise ValueError("published_status_invalid")
        if self.unit not in UNITS:
            raise ValueError("unit_unknown")
        tables = TRADE_UNIT_TABLES.get(self.unit)
        if tables is not None and self.lineage_ref not in tables:
            raise ValueError("trade_unit_table")
        if self.unit in {"usd_million", "announced_jobs", "decimal_degree"}:
            if (
                self.provenance,
                self.input_classes,
                self.evidence_status,
                self.reliability,
            ) != ("public", ["public"], "observed", "not_applicable"):
                raise ValueError("published_status_invalid")
            if (
                self.unit in {"usd_million", "announced_jobs"}
                and "fdi_estimates" not in self.caveat_keys
            ):
                raise ValueError("announced_estimate_unlabelled")
        if not self.input_classes or len(set(self.input_classes)) != len(
            self.input_classes
        ):
            raise ValueError("input_classes_invalid")
        if self.provenance != "suppressed" and self.provenance != least_real(
            self.input_classes
        ):
            raise ValueError("provenance_mismatch")
        if "user_input" in self.input_classes and self.evidence_status != "inferred":
            raise ValueError("user_input_status")
        if self.unit == "calendar_date":
            if (
                type(self.value) is not str
                or re.fullmatch(r"[1-9][0-9]{3}-[0-9]{2}-[0-9]{2}", self.value) is None
            ):
                raise ValueError("calendar_date_invalid")
            try:
                date.fromisoformat(self.value)
            except ValueError:
                raise ValueError("calendar_date_invalid") from None
            if (
                self.provenance,
                self.input_classes,
                self.evidence_status,
                self.reliability,
            ) != ("public", ["public"], "observed", "not_applicable"):
                raise ValueError("published_status_invalid")
        elif self.unit in {"calendar_month", "calendar_year"}:
            if (
                type(self.value) is not str
                or re.fullmatch(
                    r"[1-9][0-9]{3}-(0[1-9]|1[0-2])"
                    if self.unit == "calendar_month"
                    else r"[1-9][0-9]{3}",
                    self.value,
                )
                is None
            ):
                raise ValueError("calendar_month_invalid")
            if (
                self.provenance,
                self.input_classes,
                self.evidence_status,
                self.reliability,
            ) != ("public", ["public"], "observed", "not_applicable"):
                raise ValueError("published_status_invalid")
        elif self.unit == "published_text":
            text = self.value
            if type(text) is not str or not 1 <= len(text) <= 200:
                raise ValueError("published_text_length")
            if text != text.strip() or not any(c in "0123456789" for c in text):
                raise ValueError("published_text_form")
            if any(
                (c.isdigit() and c not in "0123456789")
                or unicodedata.category(c) in {"Cc", "Cf", "Zl", "Zp"}
                for c in text
            ):
                raise ValueError("published_text_character")
            if re.search(r"(?<![0-9])(?:[0-9]{8}|[0-9]{11})(?![0-9])", text):
                raise ValueError("published_text_identifier")
            if (
                self.provenance,
                self.input_classes,
                self.evidence_status,
                self.reliability,
            ) != ("public", ["public"], "observed", "not_applicable"):
                raise ValueError("published_status_invalid")
        elif self.provenance == "suppressed":
            if self.value is not None:
                raise ValueError("suppressed_value")
        elif self.value is None:
            raise ValueError("value_missing")
        elif self.unit == "size_band":
            if type(self.value) is not str or SIZE_BAND.fullmatch(self.value) is None:
                raise ValueError("size_band_invalid")
        else:
            if type(self.value) not in (int, float, Decimal):
                raise ValueError("number_required")
            number = Decimal(str(self.value))
            if not number.is_finite():
                raise ValueError("number_nonfinite")
            if self.unit == "count" and number != number.to_integral_value():
                raise ValueError("count_fractional")
        return self


def fact_id(
    *,
    release_id: str,
    metric_key: str,
    geography: Mapping[str, str],
    period: str,
    qualifiers: Mapping[str, str],
) -> str:
    """DAT-93: UTF-8, sorted object keys, compact JSON, no tool-call fields."""
    if metric_key not in METRIC_KEYS:
        raise ValueError("metric_unknown")
    if "apportioned_from" in geography and metric_key != "building_permits":
        raise ValueError("geography_invalid")
    if any(
        k not in QUALIFIER_KEYS or type(v) is not str for k, v in qualifiers.items()
    ):
        raise ValueError("qualifier_unknown")
    data = dict(
        release_id=release_id,
        metric_key=metric_key,
        geography=dict(geography),
        period=period,
        qualifiers=dict(qualifiers),
    )
    encoded = json.dumps(
        data, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    return "f_" + sha256(encoded).hexdigest()[:32]


def valid_terms_read_on(value: object) -> bool:
    """DAT-85 keeps the exact calendar spelling or the recorded unread literal."""
    if type(value) is not str:
        return False
    if value == "pending":
        return True
    try:
        return date.fromisoformat(value).isoformat() == value
    except ValueError:
        return False


def _credit_problem(source: Mapping[str, object]) -> str | None:
    basis = source.get("licence_basis")
    if type(basis) is not str or basis not in (
        "dataset",
        "portal_terms",
        "provider_terms",
        "owner_decision",
    ):
        return "source_licence_basis_invalid"
    words = source.get("terms_words")
    if type(words) is not str or not words.strip():
        return "source_terms_words_invalid"
    if not valid_terms_read_on(source.get("terms_read_on")):
        return "source_terms_read_on_invalid"
    return None


def validate_chain(
    lineage_ref: str,
    lineage_rows: Sequence[Mapping[str, object]],
    source_rows: Sequence[Mapping[str, object]],
    *,
    require_credit: bool = False,
    required_sources: Sequence[SourceChain] = (),
    numerator_table: str | None = None,
) -> str | None:
    """Return a closed refusal reason, or None. Never create or repair lineage."""
    lines = [r for r in lineage_rows if r.get("lineage_id") == lineage_ref]
    if not lines:
        return "lineage_missing"
    resolved = []
    for line in lines:
        table, transform = line.get("table_name"), line.get("transform")
        if not isinstance(table, str) or not table:
            return "lineage_table_missing"
        if numerator_table is not None and table != numerator_table:
            return "lineage_numerator_mismatch"
        if not (
            lineage_ref == "lin_" + table
            or lineage_ref.startswith("lin_" + table + "_")
        ):
            return "lineage_table_mismatch"
        if lineage_ref == PERMIT_AREA_LINEAGE and (
            table != "pub_building_permits"
            or transform != "eii_core.calc.apportion.apportion@C18-v1"
        ):
            return "permit_method_invalid"
        if (
            not isinstance(transform, str)
            or re.fullmatch(
                r"[a-zA-Z_][a-zA-Z_0-9.]*\.[a-zA-Z_][a-zA-Z_0-9]*@[^\s@]+", transform
            )
            is None
        ):
            return "lineage_transform_missing"
        if line.get("input_class") != "public":
            return "lineage_class_invalid"
        sources = [
            s for s in source_rows if s.get("source_id") == line.get("source_id")
        ]
        if len(sources) != 1:
            return "source_missing"
        source = sources[0]
        problem = _source_problem(source, require_credit=require_credit)
        if problem is not None:
            return problem
        resolved.append(source)
    for required in required_sources:
        if not any(
            (
                s["publisher"],
                s["title"],
                s["url"],
                s["licence"],
                str(s["retrieved_on"]),
                s["sha256"],
            )
            == (
                required.publisher,
                required.dataset,
                required.url,
                required.licence,
                required.retrieved,
                required.sha256,
            )
            for s in resolved
        ):
            return "lineage_inputs_incomplete"
    return None


def _source_problem(
    source: Mapping[str, object], *, require_credit: bool = False
) -> str | None:
    """Common Public source contract for table and manifest-artefact links."""
    for key in ("publisher", "title", "licence", "url"):
        if not isinstance(source.get(key), str) or not str(source[key]).strip():
            return "source_" + key + "_missing"
    digest = source.get("sha256")
    if not isinstance(digest, str) or HASH.fullmatch(digest) is None:
        return "source_hash_missing"
    retrieved = source.get("retrieved_on")
    if type(retrieved) is not date:
        return "source_retrieval_missing"
    if require_credit:
        return _credit_problem(source)
    return None


def validate_artefact_chain(
    lineage_ref: str,
    lineage_rows: Sequence[Mapping[str, object]],
    source_rows: Sequence[Mapping[str, object]],
    artefacts: Sequence[Mapping[str, object]],
    release_id: str,
) -> str | None:
    """Validate a manifest link independently of the unchanged table contract."""
    lines = [r for r in lineage_rows if r.get("lineage_id") == lineage_ref]
    if not lines:
        return "lineage_missing"
    fields = {
        "lineage_id",
        "release_id",
        "artefact_path",
        "artefact_sha256",
        "method",
        "method_version",
        "source_id",
        "input_class",
    }
    for line in lines:
        if set(line) != fields:
            return "artefact_link_invalid"
        if line["release_id"] != release_id:
            return "artefact_release_mismatch"
        entries = [r for r in artefacts if r.get("path") == line["artefact_path"]]
        if len(entries) != 1:
            return "artefact_missing"
        digest = line["artefact_sha256"]
        if (
            not isinstance(digest, str)
            or HASH.fullmatch(digest) is None
            or digest != entries[0].get("sha256")
        ):
            return "artefact_hash_mismatch"
        for field, reason in (
            ("method", "artefact_method_missing"),
            ("method_version", "artefact_method_version_missing"),
        ):
            value = line[field]
            if not isinstance(value, str) or not value.strip():
                return reason
        if line["input_class"] != "public":
            return "lineage_class_invalid"
        sources = [r for r in source_rows if r.get("source_id") == line["source_id"]]
        if len(sources) != 1:
            return "source_missing"
        problem = _source_problem(sources[0])
        if problem is not None:
            return problem
    first = lines[0]
    if any(
        any(
            line[k] != first[k]
            for k in ("artefact_path", "artefact_sha256", "method", "method_version")
        )
        for line in lines
    ):
        return "artefact_chain_conflict"
    return None
