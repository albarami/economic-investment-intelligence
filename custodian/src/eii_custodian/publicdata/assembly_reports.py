"""Gather real producer evidence; pending human gates never become approval."""

from __future__ import annotations

import json
import re
from collections.abc import Callable, Mapping, Sequence
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal, InvalidOperation
from functools import partial
from typing import TYPE_CHECKING, Any

from .assembly import AssemblyError
from .assembly_io import bound_files, local, read_object, record_encoder, write_record
from .assembly_log import _BUILD_LINES
from .assembly_sources import (
    CITATIONS,
    DECISION_0019,
    FAMILY_COUNTS,
    PACK_IDENTITIES,
    SOURCE_COMPONENTS,
)
from .confirm_s2_t19 import Binding, bind
from .draw import EligibleFigures, Figure, reviewer_sheet
from .fetch.bounded import file_hash
from .fetch.registry import COLLECTED_FAMILIES
from .frame.layers import SCHEMAS, ZONE_SHARE_COLUMNS
from .gate_report import ConfirmationEvidence
from .registers.contracts import REGISTRY_KEYS
from .release_profile import (
    OMITTABLE,
    PUB71,
    TASK_UNITS,
    UNITS,
    Profile,
    absence,
    reason,
    scope,
    source_units,
)
from .singles.families import _kind_ok

if TYPE_CHECKING:
    from .assembly_adapters import Production
    from .heights.model import Rules

_LEAD_SHELL_REFETCH_REASON = "explicit_lead_shell_only"

# Contract numeric measures only. Administrative coordinates, keys, source years
# and counters never enter the draw. A new numeric field refuses until reviewed.
MONEY_FIELDS = frozenset(
    {
        "median_price",
        "guide_price",
        "guide_price_low",
        "guide_price_high",
        "deal_value",
        "median_price_per_ft2",
        "median_price_per_m2",
        "land_median_price_per_ft2",
        "bond_qar",
        "documents_value_qar",
        "value_qar",
        "compensation",
        "operating_surplus",
        "average_annual_wage",
        "capital_qar",
    }
)
RATIO_FIELDS = frozenset({"share", "percentage", "density", "rate", "ratio"})
COUNT_FIELDS = frozenset(
    {
        "value",
        "deal_count",
        "land_deal_count",
        "riders",
        "active_count",
        "cancelled_count",
        "issued_count",
        "document_count",
        "facility_count",
        "quantity",
        "weight_kg",
        "residents",
        "households",
        "establishments",
        "employees",
        "population",
        "radiance",
        "temperature",
        "precipitation",
        "height_m",
    }
)
ADMIN_FIELDS = frozenset(
    {
        "cell",
        "parent_r7",
        "resolution",
        "lon",
        "lat",
        "longitude",
        "latitude",
        "year",
        "month",
        "zone_number",
        "street_number",
        "building_number",
        "building_subtype",
        "period",
        "activity_code",
        "table_code",
        "district_key",
        "municipality_code",
        "zone_code",
        "date_created",
        "date_refreshed",
        "date_closed",
        "geometry",
        "outline_meets_district",
        "feature_key",
        "as_of",
        "as_of_prop_sales",
        "as_of_prop_resi_units",
        "number_of_shares_2400",
        "registered_cell",
        "zone",
        "licence_number",
        "block_en",
        "block_ar",
        "register_order",
        "tax_classification_year",
    }
)


MONEY_FIELDS = MONEY_FIELDS | frozenset(
    {"gdp_origin", "gdp_destination", "capex_value"}
)
COUNT_FIELDS = COUNT_FIELDS | frozenset(
    {
        "distance",
        "finished_measure",
        "historical_value",
        "publisher_estimate_value",
        "publisher_forecast_value",
        "unclassified_value",
        "jobs",
        "area_m2",
    }
)
RATIO_FIELDS = RATIO_FIELDS | frozenset({"busyness_index"})
# R1 (advisor harness, real cache): numeric text in these contract fields is a
# label, a code or a row position, or a family value whose kind the draw does
# not yet know; none is drawn. Drawing field_value by field_kind comes after go-live.
_R1_NOT_DRAWN = frozenset(
    {
        "company",
        "tariff_code",
        "period_label",
        "field_value",
    }
)
ADMIN_FIELDS = ADMIN_FIELDS | frozenset(
    {
        "aggregation_level",
        "caveat_keys",
        "crosswalk_sha256",
        "mapping_coverage",
        "provenance",
        "terms_sha256",
        "terms_url",
        "decision_record",
        "city_id",
        "lng",
        "tech_level_id",
        "world_region_id",
        "src_country_id",
        "src_state_id",
        "src_world_region_id",
        "level",
        "ordinal",
        "parent_ordinal",
        "project_id",
        "project_month",
        "project_year",
        "sector_id",
        "src_city_id",
        "state_id",
        "country_id",
        "parent_company_id",
        "fdi_sector_id",
        "sub_sector_id",
        "function_id",
        "project_type_id",
        "hour",
    }
)


# Codes and source labels can themselves be numeric text; these contract fields
# are metadata, while numeric text in an unknown field refuses the draw.
TEXT_FIELDS = frozenset(
    {
        *_R1_NOT_DRAWN,
        "source_id",
        "source_key",
        "source_version",
        "method",
        "method_version",
        "contig",
        "common_language",
        "colonial_link",
        "trade_agreement",
        "distance_unit",
        "distance_status",
        "gdp_origin_unit",
        "gdp_origin_status",
        "gdp_destination_unit",
        "gdp_destination_status",
        "partner2_code",
        "flow_code",
        "classification_revision",
        "customs_code",
        "transport_mode_code",
        "series_role",
        "measure",
        "indicator_code",
        "dimension_key",
        "frequency",
        "scale",
        "publisher_status",
        "source_flags",
        "receipt_sha256",
        "source_period",
        "source_period_first",
        "source_period_last",
        "source_row_key",
        "publisher",
        "licence_id",
        "licence_basis",
        "retrieved_utc",
        "sha256",
        "member_sha256",
        "fetch_url",
        "source_name",
        "source_description",
        "name",
        "name_en",
        "name_ar",
        "aliases",
        "kind",
        "feature_kind",
        "place_id",
        "place_key",
        "fsq_place_id",
        "building_id",
        "venue_key",
        "country_code",
        "exporter_code",
        "importer_code",
        "reporter_code",
        "partner_code",
        "product_code",
        "hs_code",
        "hs_revision",
        "hs_detail",
        "origin_code",
        "destination_code",
        "classification",
        "source_release",
        "currency",
        "valuation_basis",
        "quantity_status",
        "value_status",
        "measure_status",
        "measure_key",
        "measure_unit",
        "value_unit",
        "quantity_unit",
        "grain",
        "unit",
        "indicator",
        "economic_activity",
        "occupation",
        "breakdown_key",
        "activity_key",
        "size_class",
        "age_group",
        "sex",
        "nationality",
        "nationality_group",
        "unit_type",
        "property_type",
        "household_type",
        "use_key",
        "sector_key",
        "star_class",
        "facility_type",
        "trade_type",
        "document_type",
        "permit_type",
        "building_type",
        "price_basis",
        "category",
        "language",
        "status",
        "city",
        "region",
        "calendar",
        "period_kind",
        "series_key",
        "registration_number",
    }
)
# Document 03, 7.3 Columns and Register file projections (S2-T49).
# Source text/codes, dates and flags stay metadata; durations remain figures.
RATIO_FIELDS = RATIO_FIELDS | frozenset(
    {
        "confidence",
    }
)
COUNT_FIELDS = COUNT_FIELDS | frozenset(
    {
        "duration_months",
    }
)
ADMIN_FIELDS = ADMIN_FIELDS | frozenset(
    {
        "anomaly_flag",
        "award_date",
        "bulk_month",
        "cancel_date",
        "check_date",
        "closing_date",
        "end",
        "end_date",
        "licence_expiry_date",
        "licence_issue_date",
        "notice_expiration_date",
        "partial_year",
        "provider_updated_on",
        "registration_expiry_date",
        "registration_issue_date",
        "retrieved_on",
        "row_index",
        "sequence",
        "showcase_verified",
        "start",
        "start_date",
        "survey_date",
        "tax_registered",
        "text_cleaned",
    }
)
TEXT_FIELDS = TEXT_FIELDS | frozenset(
    {
        "activity_keys",
        "activity_name_ar",
        "announced",
        "as_stated",
        "branches",
        "business_category",
        "business_function",
        "business_type",
        "buying_entity",
        "buying_entity_ar",
        "cancel_reason",
        "cancel_reason_ar",
        "capex_currency",
        "capex_unit",
        "category_ar",
        "category_ids",
        "category_labels",
        "city_name",
        "classification_ar",
        "company",
        "company_size",
        "country_name",
        "day_of_week",
        "description",
        "description_ar",
        "description_en",
        "district_ar",
        "district_en",
        "education_level",
        "education_type",
        "establishment_nationality",
        "establishment_nationality_ar",
        "establishment_subtype",
        "establishment_subtype_ar",
        "establishment_type",
        "establishment_type_ar",
        "event",
        "extractor",
        "fdi_sector_name",
        "field_name",
        "freezone_name",
        "height_rule",
        "iso3",
        "legal_form",
        "legal_form_ar",
        "licence",
        "licence_status",
        "licence_status_ar",
        "link_url",
        "lists",
        "location_text",
        "merged_ids",
        "display_context",
        "mode",
        "municipality",
        "municipality_ar",
        "naics_sub_sector_name",
        "occupation_key",
        "origin_iso3",
        "page_key",
        "page_language",
        "page_sha256",
        "page_text",
        "page_title",
        "page_url",
        "parameter_key",
        "parent_company_name",
        "parent_company_website",
        "parent_key",
        "period_label",
        "permitted_uses",
        "project_key",
        "project_type",
        "province",
        "record_key",
        "record_type",
        "reference",
        "registered_address",
        "registration_status",
        "registration_status_ar",
        "reviewer_role",
        "sector",
        "setback_rule",
        "slug",
        "source_country",
        "source_country_iso3",
        "source_layer",
        "source_provider",
        "src_city_name",
        "src_state_name",
        "src_world_region_name",
        "state_abbr",
        "state_name",
        "sub_sector",
        "tags",
        "tariff_code",
        "tax_registration_number",
        "tax_type",
        "tender_key",
        "tender_type",
        "tender_type_ar",
        "title",
        "title_ar",
        "title_en",
        "use_category",
        "utility",
        "venue_kind",
        "verification_link",
        "world_region_name",
        "zoning_code",
    }
)
# Document 03 section 7.3. age_band is a label even when its text is numeric.
# base_period is base-period text. group_code is a label. grid_key is a key.
# people and index_value are measures; COUNT_FIELDS already holds non-integer
# measures such as radiance, so the draw adds no kind.
TEXT_FIELDS = TEXT_FIELDS | frozenset({"age_band", "base_period", "group_code"})
ADMIN_FIELDS = ADMIN_FIELDS | frozenset({"grid_key"})
COUNT_FIELDS = COUNT_FIELDS | frozenset({"people", "index_value"})

NUMERIC_TEXT = re.compile(
    r"[-+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][-+]?[0-9]+)?|[-+]?(?:NaN|Infinity)",
    re.ASCII,
)


def _optional(build: Production, name: str) -> dict[str, Any]:
    if not local(build.cache, name).is_file():
        return {}
    return read_object(build.cache, name)


def awards_evidence(receipt: dict[str, Any], seed: int) -> dict[str, Any]:
    """Validate complete T29 link evidence and retain labelled sample statistics.

    The gate report retains summary counts, status and rates; per-link URLs and
    outcomes stay on the source receipt. OI-277 live acceptance stays with the lead.
    """
    from .fetch.award_checks import AwardError, validate_check_receipt
    from .fetch.award_links import validate_links_receipt

    try:
        validate_check_receipt(receipt)
        validate_links_receipt(receipt)
    except AwardError:
        raise AssemblyError("assembly_t29_refused") from None
    check = receipt["award_check"]
    count = receipt.get("registration_double_space_only")
    if (
        check["seed"] != seed
        or check["incomplete"] is not False
        or receipt["award_links"]["incomplete"] is not False
        or type(count) is not int
        or count < 0
    ):
        raise AssemblyError("assembly_t29_refused")
    return {
        "key": "awards_owner_scrape",
        "sha256": receipt["sha256"],
        "award_check": {key: value for key, value in check.items() if key != "results"},
        "award_check_scope": "sample",
        "award_links": {
            key: value
            for key, value in receipt["award_links"].items()
            if key not in {"results", "report_urls"}
        },
        "registration_double_space_only": count,
    }


def own_words_confirmed(build: Production) -> frozenset[str]:
    """Read separate source-owner reviews, bound to exact wording, date and basis."""
    from .fetch.terms_text import terms_text_sha256

    name = "review/s2_t08_terms.json"
    if not local(build.cache, name).is_file():
        return frozenset()
    document = read_object(build.cache, name)
    reviews = document.get("reviews")
    if (
        set(document) != {"method", "reviews"}
        or document["method"] != "s2-t08-terms.v1"
        or not isinstance(reviews, list)
    ):
        raise AssemblyError("assembly_terms_review_invalid")
    entries = {row.key: row for row in build.entries}
    confirmed: set[str] = set()
    for item in reviews:
        if (
            not isinstance(item, dict)
            or set(item)
            != {"key", "terms_sha256", "terms_read_on", "licence_basis", "review_ref"}
            or not all(isinstance(value, str) for value in item.values())
        ):
            raise AssemblyError("assembly_terms_review_invalid")
        row = entries.get(item["key"])
        if (
            row is None
            or row.key in confirmed
            or not item["review_ref"].strip()
            or not row.terms_read_on
            or not row.terms_words.strip()
            or item["terms_sha256"] != terms_text_sha256(row.terms_words.encode())
            or item["terms_read_on"] != row.terms_read_on
            or item["licence_basis"] != row.licence_basis
        ):
            raise AssemblyError("assembly_terms_review_invalid")
        confirmed.add(row.key)
    build.files[name] = file_hash(local(build.cache, name))
    return frozenset(confirmed)


def observed_periods(build: Production) -> dict[str, tuple[str | None, str | None]]:
    """Derive bounds from producing evidence, never receipt periods or summary."""
    from .assembly_adapters import _fsq_manifest
    from .fetch.awards import read_intake
    from .fetch.page_records import load_declaration
    from .fetch.snapshots import read_snapshot

    periods: dict[str, tuple[str | None, str | None]] = {}
    fsq = "places_fsq/copy"
    if fsq in build.receipts and fsq in build.selected:
        _, release = _fsq_manifest(build.cache, fsq, build.selected[fsq])
        periods[fsq] = (release, release)
    awards = "awards_owner_scrape"
    if awards in build.receipts and awards in build.selected:
        batch, _, _ = read_intake(build.cache, load_declaration(awards), build.clock())
        snapshot = read_snapshot(local(build.cache, awards), build.selected[awards])
        if json.loads(snapshot.body).get("source_sha256") == batch.sha256:
            periods[awards] = (
                str(batch.summary["date_first"])
                if batch.summary["date_first"]
                else None,
                str(batch.summary["date_last"]) if batch.summary["date_last"] else None,
            )
    if "pub_dated_event" in build.tables:
        from .dated_events import EVENT_ORDER
        from .fetch.page_schema import period

        for key in EVENT_ORDER:
            if key not in build.table_sources["pub_dated_event"]:
                continue
            rows = [
                row
                for row in build.tables["pub_dated_event"]
                if row.get("source_key") == key
            ]
            periods[key] = period(rows, ["start", "end"])
    return periods


def heights_manifest_matches(manifest: dict[str, Any], rules: Rules) -> bool:
    """Compare the bound manifest with the writer's rules representation."""
    from .heights.manifest import METHOD_ID

    return (
        manifest.get("method") == METHOD_ID
        and manifest.get("storey_height_m")
        == {"value": rules.storey_value, "basis": rules.basis, "label": rules.label}
        and isinstance(manifest.get("errors"), dict)
        and manifest.get("order") == rules.order
    )


def t19_evidence(
    bindings: Sequence[Binding], receipts: Mapping[str, Mapping[str, object]]
) -> ConfirmationEvidence:
    """Check the bound rows against this run; count dispositions separately."""
    kinds = ("receipt_bound", "skip_field", "own_run_pending", "refused")
    counts = {kind: sum(row.disposition == kind for row in bindings) for kind in kinds}
    keys = {
        kind: [row.key for row in bindings if row.disposition == kind]
        for kind in kinds
        if kind != "receipt_bound"
    }
    stale = [
        row.key
        for row in bindings
        if row.disposition == "receipt_bound"
        and not (
            row.sha256 == receipts.get(row.key, {}).get("sha256")
            and row.retrieved_utc == receipts.get(row.key, {}).get("retrieved_utc")
            and row.review_ref
        )
    ]
    checked = (
        bool(bindings)
        and not stale
        and all(
            row.disposition == "receipt_bound"
            or (
                row.disposition in {"skip_field", "own_run_pending"}
                and row.key not in receipts
                and bool(row.reason)
                and bool(row.review_ref)
            )
            for row in bindings
        )
    )
    details: dict[str, object] = {
        "counts": counts,
        "keys": keys,
        "stale_keys": stale,
        "refusals": {
            row.key: row.reason for row in bindings if row.disposition == "refused"
        },
        "skip_reasons": {
            row.key: {"registered": row.registered_reason, "registry": row.reason}
            for row in bindings
            if row.disposition == "skip_field"
        },
    }
    if counts["own_run_pending"]:
        details["own_run_caveat"] = next(
            row.caveat for row in bindings if row.disposition == "own_run_pending"
        )
    return ConfirmationEvidence(
        "S2-T19",
        tuple(row.key for row in bindings),
        ("s2_t19_confirmation.yaml",),
        {"confirmed": checked},
        receipt_sha256={
            row.key: row.sha256
            for row in bindings
            if row.disposition == "receipt_bound"
        },
        absence_reasons={
            row.key: row.reason
            for row in bindings
            if row.disposition in {"skip_field", "own_run_pending"}
        },
        details=details,
    )


DRAW_PHASES = (
    "reviewed_selections",
    "frame",
    "register_tables",
    "gis_property_singles",
    "fsq",
    "series_stage",
    "additions",
    "busyness",
    "accident_zones",
)


def _needs_phase(build: Production) -> bool:
    """A started assembly has an obligation independent of any accident claim.

    Standalone source diagnostics can inspect an incomplete inventory without
    a fetch. Such a report cannot pass the full source gate.
    """
    from .fetch.snapshots import reviewed_selections

    return (
        (build.fetcher is not None and bool(build.stamp))
        or (
            build.fetched is not None
            and any(e.key == "accident" for e in build.entries)
        )
        or {"assembly/fetch_archive.json", "assembly/frame.json"} <= build.files.keys()
        or "accident" in build.selected
        or "accident" in build.selection_reads
        or "accident" in build.source_tables
        or "pub_accident_zone" in build.tables
        or "pub_accident_zone" in build.table_sources
        or "derived_phases" in build.audit
        or local(build.cache, "assembly/accident_zones.json").exists()
        or "accident" in reviewed_selections(build.cache)
    )


def _require_draw_phase(build: Production) -> None:
    """Do not let a missing file disappear through optional phase discovery."""
    from eii_core.manifest import canonical_json

    from .fetch.receipts import sha256_hex

    name = "assembly/accident_zones.json"
    phases = build.audit.get("derived_phases")
    proof = phases.get("accident_zones") if isinstance(phases, dict) else None
    audit = "assembly/final_audit.json"
    if (
        not isinstance(phases, dict)
        or not isinstance(proof, dict)
        or set(phases) != {"accident_zones"}
        or proof.get("executions") != 1
        or not isinstance(proof.get("descriptor"), dict)
        or proof.get("descriptor_sha256")
        != sha256_hex(canonical_json(proof["descriptor"]).encode())
        or not isinstance(proof.get("inputs"), dict)
        or proof.get("input_sha256")
        != sha256_hex(canonical_json(proof["inputs"]).encode())
        or proof.get("output") != name
        or proof.get("output_sha256") != build.files.get(name)
        or audit not in build.files
        or name not in build.held_phases
        or build.held_phases[name].sha256 != build.files.get(name)
        or not local(build.cache, name).is_file()
        or not build.tables.get("pub_accident_zone")
        or build.table_sources.get("pub_accident_zone") != {"accident"}
        or build.source_tables.get("accident") != ["pub_accident_zone"]
        or build.selected.get("accident") != proof.get("identity")
        or DRAW_PHASES.count("accident_zones") != 1
        or read_object(build.cache, audit).get("derived_phases")
        != json.loads(record_encoder().encode(phases))
    ):
        raise AssemblyError("phase_draw_missing")
    bound_files(build.cache, {audit: build.files[audit]})


def _require_failed_diagnostic(complete: list[dict[str, str]]) -> None:
    if not any(row["state"] == "failed" for row in complete):
        raise AssemblyError("phase_dependency_missing")


def gather_audit(build: Production) -> dict[str, Any]:
    from . import accident_phase

    phase = accident_phase.declaration()
    pending = (
        accident_phase.preflight(build, phase, DRAW_PHASES)
        if _needs_phase(build)
        else None
    )
    from .dated_events import emit_table

    emit_table(build)
    from . import completeness as c
    from .confirm_s2_t13 import load_confirmation
    from .fetch.forecast_series import load_forecast_series
    from .fetch.page_records import selected_page
    from .fetch.registry import load_registry, read_yaml, registry_path
    from .gate_report import (
        ConfirmationEvidence,
        confirmations,
        coverage_geography,
        fsq_evidence,
        investment_evidence,
        load_dispositions,
        method_pin_evidence,
        oi03_line,
        tender_evidence,
        terms_evidence,
    )
    from .series.reconcile import R1_SOURCES, R2_SOURCES

    pack_text = (build.root / "docs/04_PUBLIC_DATA_PACK.md").read_text(encoding="utf-8")
    pack = c.pack_sources(pack_text, FAMILY_COUNTS)
    _, required = c.independent_inventory(FAMILY_COUNTS, DECISION_0019, CITATIONS)
    inventory = {
        **PACK_IDENTITIES,
        **{key: PACK_IDENTITIES.get(key, ()) for key in required},
    }
    # Decision 0076 item 2: the fetch inventory excludes company web;
    # completeness still accounts for its registered metadata, without selection.
    completeness_entries = build.entries
    if not any(e.source_id == "company_web" for e in completeness_entries):
        completeness_entries += tuple(
            e for e in load_registry() if e.kind == "company_web"
        )
    # L-4638 item 1: account for deliberately excluded metadata only.
    completeness_keys = {e.key for e in completeness_entries}
    excluded_entries = tuple(
        e
        for e in load_registry()
        if e.refetch.reason == _LEAD_SHELL_REFETCH_REASON
        and e.key not in completeness_keys
        and not e.nightly_live_fetch
        and not e.commit_allowed
        and not e.release_tables
    )
    completeness_entries += excluded_entries
    absences = {
        e.key: c.Absence(e.skip_reason, e.caveat_keys[0])
        for e in build.entries
        if e.skip_reason and e.caveat_keys
    }
    for e in excluded_entries:
        if (
            e.skip_reason
            and e.caveat_keys
            and e.key not in build.selected
            and e.key not in build.receipts
        ):
            absences[e.key] = c.Absence(e.skip_reason, e.caveat_keys[0])
    for key in build.fetched.unavailable if build.fetched else ():
        absences[key] = c.Absence(
            build.fetched.unavailable_reasons[key], "citation_page_not_served"
        )
    for e in completeness_entries:
        if (
            e.kind == "company_web"
            and e.key not in build.selected
            and e.key not in build.receipts
        ):
            absences[e.key] = c.Absence(
                "company_web_not_selected", "company_web_lead_shell_only"
            )
    from .confirm_s2_t13 import own_run_pending
    from .fetch.own_run import OWN_RUN_CAVEAT, OWN_RUN_REASON

    tender = next((e for e in build.entries if e.source_id == "tenders_pub"), None)
    if (
        tender is not None
        and tender.key not in build.selected
        and own_run_pending(
            load_confirmation(build.review / "s2_t13_confirmation.yaml"),
            tender,
            build.receipts.get(tender.key),
        )
    ):
        absences[tender.key] = c.Absence(OWN_RUN_REASON, OWN_RUN_CAVEAT)
    from .busyness.build import verified_besttime_hold
    from .busyness.keys import (
        BESTTIME_ABSENCE_CAVEAT,
        BESTTIME_KEYS_ABSENT,
        both_keys_present,
        ordinary_keyless_absence,
        retained_evidence_kinds,
    )

    eligible = [
        entry
        for entry in build.entries
        if entry.kind == "besttime" and not entry.skip_reason
    ]
    if eligible and not both_keys_present(build.environ):
        from .busyness.review import VENUE_FILE, load_venues

        venue_path = build.review / VENUE_FILE
        venue_count = len(load_venues(venue_path)) if venue_path.is_file() else 0
        if ordinary_keyless_absence(build.environ, venue_count):
            for entry in eligible:
                kinds = retained_evidence_kinds(
                    build.cache / entry.key,
                    memory_receipt=entry.key in build.receipts,
                    memory_table=bool(build.source_tables.get(entry.key)),
                )
                if kinds:
                    held = verified_besttime_hold(build.cache, entry.key)
                    if held is None:
                        # Invalidate earlier verification: completeness must emit
                        # its existing missing-evidence refusal for this hold.
                        build.receipts.pop(entry.key, None)
                        build.source_tables.pop(entry.key, None)
                    else:
                        build.receipts[entry.key] = dict(held[1].sidecar)
                        build.source_tables[entry.key] = ["pub_venue_busyness"]
                    continue
                absences[entry.key] = c.Absence(
                    BESTTIME_KEYS_ABSENT, BESTTIME_ABSENCE_CAVEAT
                )
    catalogue = c.table_catalogue(
        (build.root / "docs/03_DATA_CONTRACTS.md").read_text(encoding="utf-8")
    )
    # Merely fetching a raw source never credits a release output.
    periods = observed_periods(build)
    evidence_inputs: dict[str, Any] = dict(
        entries=completeness_entries,
        pack=pack,
        inventory=inventory,
        catalogue=catalogue,
        receipts=build.receipts,
        outputs=build.source_tables,
        absences=absences,
        cached_source_ids=tuple(p.name for p in build.cache.iterdir() if p.is_dir()),
        family_counts=FAMILY_COUNTS,
        component_keys=SOURCE_COMPONENTS,
        observed_periods=periods,
        omitted=source_units(build.omitted),
    )
    # Freeze the actual maps after held-source adjustments and before derivation.
    frozen = deepcopy(evidence_inputs) if pending else {}
    complete = c.check(**evidence_inputs)
    checked = complete.copy()
    present = {row.source_id for row in build.entries}
    for source in sorted(c.REGISTER_IDS - present):
        complete.append(
            {
                "id": source,
                "state": "failed",
                "reason": "source_completeness: required register row missing",
            }
        )
    evidence = []
    inv_document = read_yaml(build.root / "custodian/publicdata/investment_pages.yaml")
    if isinstance(inv_document, dict):
        evidence.append(
            replace(
                investment_evidence(inv_document, "investment_pages.yaml"),
                receipt_sha256={
                    key: str(build.receipts[key]["sha256"])
                    for key in ("fdi_projects", "investqa_pages")
                    if key in build.receipts
                },
            )
        )
    tender = next((e for e in build.entries if e.source_id == "tenders_pub"), None)
    evidence.append(
        tender_evidence(
            load_confirmation(build.review / "s2_t13_confirmation.yaml"),
            tender,
            build.receipts.get(tender.key) if tender else None,
            "s2_t13_confirmation.yaml",
            build.raw(tender, standard_json=True)
            if tender and tender.key in build.selected
            else None,
        )
    )
    fsq = next((e for e in build.entries if e.key == "places_fsq/copy"), None)
    policy = read_yaml(build.review / "places_fsq_policy.yaml")
    if fsq and isinstance(policy, dict) and "fsq" not in build.omitted:
        releases = {
            str(row.get("source_release") or "")
            for row in build.tables.get("pub_place_fsq", [])
        }
        registry_release = releases.pop() if len(releases) == 1 else ""
        receipt = build.receipts.get(fsq.key, {})
        item = fsq_evidence(
            registry_release,
            policy,
            "places_fsq_policy.yaml",
            str(receipt.get("source_modified") or ""),
        )
        evidence.append(
            replace(
                item,
                source_keys=(fsq.key,),
                receipt_sha256={fsq.key: str(build.receipts[fsq.key]["sha256"])}
                if fsq.key in build.receipts
                else {},
            )
        )
    registry = read_yaml(registry_path())
    forecast = (
        load_forecast_series(registry.get("forecast_series"), build.entries)
        if isinstance(registry, dict)
        else ()
    )
    evidence.append(
        ConfirmationEvidence(
            "S2-T17",
            tuple(sorted({key for item in forecast for key in item.source_keys})),
            ("s2_t17_forecast_series.md",),
            {
                "series_validated": bool(forecast),
                "record_present": (
                    build.review / "s2_t17_forecast_series.md"
                ).is_file(),
            },
            tuple(item.key for item in forecast if item.state == "open"),
            receipt_sha256={
                key: str(receipt["sha256"]) for key, receipt in build.receipts.items()
            },
        )
    )
    t19 = read_yaml(build.review / "s2_t19_confirmation.yaml")
    t19_rows = t19.get("sources", []) if isinstance(t19, dict) else []
    if not isinstance(t19_rows, list) or any(
        not isinstance(row, dict) for row in t19_rows
    ):
        raise AssemblyError("assembly_confirmation_invalid")
    t19_keys = tuple(row["key"] for row in t19_rows)
    if len(set(t19_keys)) != len(t19_keys):
        raise AssemblyError("assembly_confirmation_invalid")
    t19_bound = bind(
        t19_rows,
        build.entries,
        build.receipts,
        load_confirmation(build.review / "s2_t13_confirmation.yaml"),
    )
    evidence.append(t19_evidence(t19_bound, build.receipts))
    heights = _optional(build, "assembly/heights.json")
    height_keys = tuple(
        e.key for e in build.entries if e.source_id in {"bldg_3dglobfp", "bldg_wsf3d"}
    )
    checked_heights = heights.get("state") == "built"
    if checked_heights:
        from .heights.model import HEIGHTS_RELATIVE, load_rules

        rules = load_rules(build.root / "custodian/publicdata/height_rules.yaml")
        files = heights.get("files")
        if not isinstance(files, dict):
            raise AssemblyError("assembly_output_invalid")
        bound_files(
            build.cache.parent,
            {HEIGHTS_RELATIVE + "/" + name: digest for name, digest in files.items()},
        )
        manifest = read_object(
            build.cache.parent, HEIGHTS_RELATIVE + "/manifest.heights.json"
        )
        checked_heights = heights_manifest_matches(manifest, rules)
    evidence.append(
        ConfirmationEvidence(
            "S2-T20",
            height_keys,
            ("height_rules.yaml", "assembly/heights.json"),
            {
                key: checked_heights
                for key in (
                    "storey_height_recorded",
                    "fallback_errors_recorded",
                    "asset_manifest_recorded",
                    "rules_recorded",
                )
            },
            receipt_sha256={
                key: str(build.receipts[key]["sha256"])
                for key in height_keys
                if key in build.receipts
            },
        )
    )
    pin_evidence = method_pin_evidence(
        build.root, build.cache, build.entries, build.receipts
    )
    if build.pin_pending_reason:
        # Ruling L-1494: the pending phase's own closed reason rides the
        # S2-T09 row of the build report; the gate still refuses the pending
        # build, it never credits a pair that was not written. The gathered
        # evidence is dropped with it: whatever pair sits on the disk — a
        # stale pair of an earlier run or one rewritten after the sweep —
        # this pending run wrote none of it, so the row can never say
        # recorded.
        pin_evidence = replace(
            pin_evidence,
            source_keys=(),
            checks={"completion_evidence": False},
            receipt_sha256={},
            details={
                **pin_evidence.details,
                "pending_reason": build.pin_pending_reason,
            },
        )
    evidence.append(pin_evidence)
    decision_name = "0025-reconciliation-of-restaurant-and-wage-figures.md"
    decision_path = build.root / "docs/decisions" / decision_name
    decision = decision_path.read_bytes() if decision_path.is_file() else b""
    note = _optional(build, "review/oi03_signoff.json")
    dispos = _optional(build, "series/internal/reconciliations.json")
    items = (build.root / "OPEN_ITEMS.md").read_text(encoding="utf-8")
    found = re.search(r"^## OI-03\b.*?(?=^## |\Z)", items, re.S | re.M)
    status = "CLOSED" if found and "TYPE: CLOSED" in found.group() else "OPEN"
    oi03 = oi03_line(
        entries=build.entries,
        decision=decision,
        decision_name=decision_name,
        signoff=note,
        sources=R1_SOURCES | R2_SOURCES,
        open_item_type=status,
        dispositions=load_dispositions(json.dumps(dispos).encode()),
    )
    t29 = []
    for entry in build.entries:
        if (
            entry.kind == "public_page"
            and not entry.skip_reason
            and entry.key in build.selected
        ):
            parsed = selected_page(build.cache, entry)
            if parsed.receipt_path.name.removesuffix(
                ".meta.json"
            ) != build.selected.get(entry.key):
                raise AssemblyError("assembly_t29_refused")
            t29.append({"key": entry.key, "sha256": parsed.sha256})
    awards = build.receipts.get("awards_owner_scrape")
    if awards is not None:
        t29.append(awards_evidence(awards, build.seed))
    confirmed_terms = own_words_confirmed(build)
    terms_rows = terms_evidence(build.entries, confirmed_terms)
    for term in terms_rows:
        if term["id"] in confirmed_terms:
            term["own_words_record"] = "review/s2_t08_terms.json"
            term["own_words_record_sha256"] = build.files["review/s2_t08_terms.json"]
    confirmation_rows = confirmations(
        evidence, build.entries, build.receipts, observed_periods=periods
    )
    if "method_pins" in build.omitted:
        # Proposed decision 0126: only the exact planned NO_DATA form of a
        # phase that declared no outputs before the first stage ran.
        if not build.pin_pending_reason:
            raise AssemblyError("assembly_output_invalid")
    confirmation_rows = [
        {"task": row["task"], **absence(TASK_UNITS[str(row["task"])])}
        if TASK_UNITS.get(str(row["task"])) in build.omitted
        else row
        for row in confirmation_rows
    ]
    scoped = (
        {"release_scope": scope(build.profile, build.omitted)}
        if build.profile is not Profile.FULL
        else {}
    )
    audit: dict[str, Any] = {
        **scoped,
        "completeness": complete,
        "terms": terms_rows,
        "coverage": coverage_geography(
            build.entries,
            build.receipts,
            ZONE_SHARE_COLUMNS,
            zone_columns=SCHEMAS["census_zone_sector"],
        ),
        "oi03": oi03,
        "confirmations": confirmation_rows,
        "investment": _optional(build, "assembly/investment_capture.json"),
        "t29": t29,
        "regressions": {
            key: _optional(build, "assembly/series_stage.json").get(
                key, ["stage_not_run"] if key == "missing" else "stage_not_run"
            )
            for key in ("missing", "mismatch")
        },
    }
    if pending is not None:
        audit["derived_phases"] = accident_phase.dispatch(
            build, pending, frozen, checked
        )
    else:
        _require_failed_diagnostic(complete)
    return audit


def _draw_row_sources(
    build: Production, table: str, data: dict[str, Any]
) -> list[str] | None:
    """Resolve stored row tags; only wholly untagged multi-source tables are excluded."""
    sources = build.table_sources.get(table, set())
    if not sources or any(source not in build.receipts for source in sources):
        raise AssemblyError("assembly_lineage_missing")
    rows = data["tables"][table]
    from .grids.population import PopulationRows, PopulationTable

    if not isinstance(rows, (list, PopulationRows, PopulationTable)) or any(
        not isinstance(row, dict) for row in rows
    ):
        raise AssemblyError("assembly_output_invalid")
    if len(sources) == 1:
        return [next(iter(sources))] * len(rows)
    if table == "pub_health_centre":
        # A health row carries its own source: the layer step wrote the source
        # of its service on it. A row with none, or with a source that is not
        # one of the table's, is never given one.
        named: list[str] = []
        for row in rows:
            tag = row.get("source_id")
            if not isinstance(tag, str) or tag not in sources:
                raise AssemblyError("assembly_draw_lineage_ambiguous")
            named.append(tag)
        return named
    stored = data.get("row_sources", {}).get(table, [])
    if not isinstance(stored, list) or (stored and len(stored) != len(rows)):
        raise AssemblyError("assembly_draw_lineage_ambiguous")
    tags = [
        row.get("source_key") or (stored[index] if stored else None)
        for index, row in enumerate(rows)
    ]
    if not any(tags):
        if rows and table.removeprefix("pub_") in COLLECTED_FAMILIES:
            raise AssemblyError("assembly_draw_lineage_ambiguous")
        return None
    if not all(isinstance(tag, str) and tag for tag in tags):
        raise AssemblyError("assembly_draw_lineage_ambiguous")
    resolved = []
    for tag in tags:
        # Additions carry registry keys; series envelopes carry publisher source IDs.
        matches = (
            [tag]
            if tag in sources
            else [key for key in sources if build.receipts[key]["source_id"] == tag]
        )
        if len(matches) != 1:
            raise AssemblyError("assembly_draw_lineage_ambiguous")
        resolved.append(matches[0])
    return resolved


def _family_figure(
    entries: dict[tuple[str, str | None], list[tuple[str, dict[str, str]]]],
    table: str,
    row: dict[str, Any],
    source_key: str,
) -> tuple[str, str] | None:
    """L-2312: the kind and receipt must belong to the same registry entry."""
    slug = row.get("slug")
    matches = (
        entries.get((table.removeprefix("pub_"), slug), [])
        if isinstance(slug, str) or slug is None
        else []
    )
    if (
        row.get("source_id") != table.removeprefix("pub_")
        or len(matches) != 1
        or matches[0][0] != source_key
        or row.get("source_key") != source_key
    ):
        raise AssemblyError("assembly_draw_lineage_ambiguous")
    columns = matches[0][1]
    field = row.get("field_name")
    if not isinstance(field, str) or field not in columns:
        raise _field_unknown(table, field)
    kind = columns[field]
    try:
        value = json.loads(row.get("field_value", ""), parse_float=Decimal)
    except (TypeError, ValueError, InvalidOperation):
        raise AssemblyError("assembly_draw_value_invalid") from None
    if not _kind_ok(value, kind):
        raise AssemblyError("assembly_draw_value_invalid")
    if value is None or kind in {"string", "date"} or field in ADMIN_FIELDS:
        return None
    # No unit is supplied for a number cell; preserve its exact published token.
    return row["field_value"], "count" if kind == "integer" else "number"


_SAFE_NAME = re.compile(r"[a-z][a-z0-9_]{0,62}")
_LONG_DIGITS = re.compile(r"[0-9]{8}")


def _shown_name(name: object, fallback: str) -> str:
    """A code-shaped name, or a fixed word; never a value or free text."""
    if (
        isinstance(name, str)
        and _SAFE_NAME.fullmatch(name) is not None
        and _LONG_DIGITS.search(name) is None
    ):
        return name
    return fallback


def _field_unknown(table: str, field: object) -> AssemblyError:
    """DRAWCLS: the bound build log names the table and field; the reason stays
    the closed word ``assembly_draw_field_unknown``."""
    lines = _BUILD_LINES.get()
    if lines is not None:
        shown = (
            _shown_name(table, "table_unnamed"),
            _shown_name(field, "field_unnamed"),
        )
        lines.append("DRAW_FIELD_UNKNOWN " + " ".join(shown))
    return AssemblyError("assembly_draw_field_unknown")


def draw_tables(build: Production) -> dict[str, Callable[[], Sequence[Figure]]]:
    """Bind and consume one phase at a time; readers retain figures, not phases."""

    def reader(
        table: str, rows: list[dict[str, Any]], row_sources: list[str]
    ) -> EligibleFigures:
        sources = build.table_sources.get(table, set())
        keys = sorted(sources)
        links = [
            {
                key: build.receipts[source][key]
                for key in ("source_id", "fetch_url", "sha256")
            }
            for source in keys
        ]
        # One lineage string for the table. Selected figures copy it later.
        inputs = json.dumps(links, sort_keys=True)
        batch = EligibleFigures(table, inputs)
        receipt_slots: dict[tuple[str, str, str, str], int] = {}
        family_entries: dict[
            tuple[str, str | None], list[tuple[str, dict[str, str]]]
        ] = {}
        if table.removeprefix("pub_") in COLLECTED_FAMILIES:
            for entry in build.entries:
                if entry.source_id == table.removeprefix("pub_"):
                    family_entries.setdefault((entry.source_id, entry.slug), []).append(
                        (entry.key, dict(entry.columns))
                    )
        for index, stored_row in enumerate(rows):
            row = json.loads(record_encoder().encode(stored_row))
            receipt = build.receipts[row_sources[index]]
            if not isinstance(row, dict):
                raise AssemblyError("assembly_output_invalid")
            family = (
                _family_figure(family_entries, table, row, row_sources[index])
                if table.removeprefix("pub_") in COLLECTED_FAMILIES
                else None
            )
            for field, value in row.items():
                if (
                    field == "field_value"
                    and table.removeprefix("pub_") in COLLECTED_FAMILIES
                ):
                    if family is None:
                        continue
                    value, kind = family
                elif (
                    field in ADMIN_FIELDS
                    or field in TEXT_FIELDS
                    or (table == "pub_investqa_record" and field == "heading")
                    or (table == "pub_dated_event" and field == "location")
                    or (
                        table == "pub_accident_zone"
                        and field in {"source_zone", "coverage_key"}
                    )
                    or value is None
                    or isinstance(value, (bool, dict, list))
                ):
                    continue
                elif field in MONEY_FIELDS or (
                    field == "value"
                    and (
                        table in {"pub_bank_credit", "pub_baci_trade"}
                        or row.get("unit")
                        in {
                            "QAR",
                            "QAR_thousand",
                            "USD",
                            "USD_thousand",
                            "qar",
                            "qar_thousand",
                        }
                    )
                ):
                    kind = "money"
                elif field in RATIO_FIELDS or (
                    field == "value"
                    and row.get("unit") in {"percent", "percentage", "ratio"}
                ):
                    kind = "ratio"
                elif field in COUNT_FIELDS or (
                    table == "pub_accident_zone" and field == "accident_count"
                ):
                    kind = "count"
                else:
                    if isinstance(value, (int, float, Decimal)) or (
                        isinstance(value, str) and NUMERIC_TEXT.fullmatch(value.strip())
                    ):
                        raise _field_unknown(table, field)
                    continue
                try:
                    if not Decimal(str(value)).is_finite():
                        raise AssemblyError("assembly_draw_value_invalid")
                except InvalidOperation:
                    raise AssemblyError("assembly_draw_value_invalid") from None
                identity = table + ":" + str(index) + ":" + field
                source_key = row_sources[index]
                receipt_tuple = (
                    source_key,
                    str(receipt["source_id"]),
                    str(receipt["fetch_url"]),
                    str(receipt["sha256"]),
                )
                slot = receipt_slots.get(receipt_tuple)
                if slot is None:
                    slot = batch.add_receipt(
                        receipt_tuple[1],
                        receipt_tuple[2],
                        receipt_tuple[3],
                    )
                    receipt_slots[receipt_tuple] = slot
                batch.add(identity, str(value), kind, slot)
        return batch

    def lineage_signature(table: str) -> tuple[tuple[str, ...], ...]:
        return tuple(
            (
                source,
                *(
                    str(build.receipts[source][key])
                    for key in ("source_id", "fetch_url", "sha256")
                ),
            )
            for source in sorted(build.table_sources[table])
        )

    signatures: dict[str, tuple[tuple[str, ...], ...]] = {}
    files: dict[str, tuple[str, str]] = {}
    figures: dict[str, EligibleFigures] = {}
    exclusions: dict[str, dict[str, Any]] = {}
    previous_gazetteer: list[str] = []
    if _needs_phase(build):
        _require_draw_phase(build)
    for phase in DRAW_PHASES:
        name = "assembly/" + phase + ".json"
        if not local(build.cache, name).is_file():
            if phase == "gis_property_singles":
                previous_gazetteer.clear()
            continue
        held = build.held_phases.get(name)
        digest = (
            held.sha256
            if held is not None
            else build.files.get(name) or file_hash(local(build.cache, name))
        )
        bound_files(build.cache, {name: digest})
        data = held.verify() if held is not None else read_object(build.cache, name)
        tables = data.get("tables", {})
        if not isinstance(tables, dict):
            raise AssemblyError("assembly_output_invalid")
        for table in sorted(tables):
            if table not in build.tables:
                if (
                    table in {"fact_lineage", "source_registry", "grid_cell"}
                    or tables[table] == []
                ):
                    continue
                raise AssemblyError("assembly_draw_table_unindexed")
            if table in files:
                previous_name, previous_hash = files[table]
                bound_files(build.cache, {previous_name: previous_hash})
                if not (
                    table == "gazetteer"
                    and phase == "gis_property_singles"
                    and previous_name == "assembly/frame.json"
                    and len(tables[table]) >= len(previous_gazetteer)
                    and all(
                        json.loads(body)
                        == json.loads(record_encoder().encode(tables[table][index]))
                        for index, body in enumerate(previous_gazetteer)
                    )
                ):
                    raise AssemblyError("assembly_table_duplicate")
            if table == "gazetteer" and phase == "gis_property_singles":
                previous_gazetteer.clear()
            if table == "gazetteer" and phase == "frame":
                # Keep only encoded prefix rows, not any part of a parsed phase.
                previous_gazetteer = [
                    record_encoder().encode(row) for row in tables[table]
                ]
            files[table] = (name, digest)
            exclusions.pop(table, None)
            if build.table_sources[table] and all(
                source in REGISTRY_KEYS.values()
                for source in build.table_sources[table]
            ):
                exclusions[table] = {
                    "table": table,
                    "sources": sorted(build.table_sources[table]),
                    "reason": "assembly_draw_register_file_input",
                }
                figures.pop(table, None)
                continue
            row_sources = _draw_row_sources(build, table, data)
            if row_sources is None:
                stored = data.get("row_sources", {}).get(table, [])
                exclusions[table] = {
                    "table": table,
                    "sources": sorted(build.table_sources[table]),
                    "reason": (
                        "assembly_draw_table_empty"
                        if not tables[table] and not stored
                        else "assembly_draw_lineage_ambiguous"
                    ),
                }
                figures.pop(table, None)
                del stored
            else:
                figures[table] = reader(table, tables[table], row_sources)
                signatures[table] = lineage_signature(table)
            del row_sources
        if phase == "gis_property_singles":
            previous_gazetteer.clear()
        del tables, data, held
    if set(build.tables) - set(files):
        raise AssemblyError("figure_table_unreachable")
    build.draw_exclusions.clear()
    build.draw_exclusions.extend(exclusions[table] for table in sorted(exclusions))

    def bound_reader(table: str) -> Sequence[Figure]:
        name, digest = files[table]
        bound_files(build.cache, {name: digest})
        sources = build.table_sources.get(table, set())
        if not sources or any(source not in build.receipts for source in sources):
            raise AssemblyError("assembly_lineage_missing")
        if lineage_signature(table) != signatures[table]:
            raise AssemblyError("assembly_draw_lineage_ambiguous")
        return figures[table]

    return {table: partial(bound_reader, table) for table in sorted(figures)}


def write_reports(build: Production) -> dict[str, str]:
    bound_files(build.cache, build.files)
    bound_files(build.cache.parent, build.data_files)
    audit = read_object(build.cache, "assembly/final_audit.json")
    drawn = read_object(build.cache, "assembly/draw_values.json")
    if (
        not {"completeness", "terms", "coverage", "oi03", "confirmations", "investment"}
        <= set(audit)
        or drawn.get("seed") != build.seed
    ):
        raise AssemblyError("assembly_reports_invalid")
    figures = [Figure(**item) for item in drawn["figures"]]
    sheet = reviewer_sheet(build.seed, figures)
    values = {**audit, "draw": sheet}
    if "release_scope" in audit:
        # The gate report lists every omission; such a release never passes S2.
        values["coverage"] = {
            **audit["coverage"],
            "release_scope": {**audit["release_scope"], "s2_gate": "not_passed"},
        }
    output = {}
    for key in (
        "completeness",
        "terms",
        "coverage",
        "oi03",
        "confirmations",
        "investment",
        "draw",
    ):
        output.update(
            write_record(build.cache, "assembly/s2_t08_" + key + ".json", values[key])
        )
    return output


def require_complete(audit: dict[str, Any]) -> None:
    """The S2 gate: passed only by a complete report that omits nothing.

    Equal to ``release_may_be_built`` under ``full``; the two differ only by
    the profile's closed omission list (proposed decision 0126).
    """
    _require(audit, frozenset())


def release_may_be_built(audit: dict[str, Any], profile: Profile) -> None:
    """A build-release input: complete except the profile's closed omissions.

    Under ``full`` this is the S2 gate itself (``OMITTABLE[FULL]`` is empty).
    """
    if profile is Profile.FULL:
        require_complete(audit)
        return
    _require(audit, OMITTABLE[profile], golive=True)


def golive_deferrals(audit: dict[str, Any]) -> tuple[str, ...]:
    """The gate criteria a first-release build passes as go-live deferrals.

    Owner rule 38 (ruling L-1987, register D18): go live first; every lowered
    check is written down and closed after go-live. Under ``first-release``
    only, a ``failed`` completeness row, a ``pending`` OI-03 state and a
    ``pending`` confirmation of a task whose unit is not omitted are listed
    here instead of refusing; every other criterion, the closed omission
    forms and the scope still refuse. ``full`` and the S2 gate are unchanged.
    """
    rows = audit.get("completeness")
    found = [
        f"completeness:{row['id']}:{row['reason']}"
        for row in (rows if isinstance(rows, list) else [])
        if _deferrable_row(row)
    ]
    oi03 = audit.get("oi03")
    if isinstance(oi03, dict) and oi03.get("state") == "pending":
        found.append("oi03:pending")
    confirmations = audit.get("confirmations")
    found.extend(
        f"confirmation:{row['task']}:pending"
        for row in (confirmations if isinstance(confirmations, list) else [])
        if _deferrable_confirmation(row)
    )
    return tuple(found)


def _deferrable_row(row: object) -> bool:
    return (
        isinstance(row, dict)
        and row.get("state") == "failed"
        and isinstance(row.get("id"), str)
        and isinstance(row.get("reason"), str)
        and row["reason"] not in {reason(unit) for unit in UNITS}
    )


def _deferrable_confirmation(row: object) -> bool:
    return (
        isinstance(row, dict)
        and row.get("state") == "pending"
        and isinstance(row.get("task"), str)
        and row["task"] not in TASK_UNITS
    )


def release_input(audit: object) -> None:
    """The build-release check of an assembly audit, under its own scope's profile.

    An audit without ``release_scope`` is checked as ``full``, the S2 gate. A
    scope must name a profile of the closed list other than ``full``; it is
    then checked by ``release_may_be_built``, so its closed omission list and
    exact scope form still bind it (R1-CHAIN.c1 finding A); a malformed
    nested value refuses by the same reason (R1-FIXA.rv1 F1).
    """
    if not isinstance(audit, dict):
        raise AssemblyError("assembly_gate_pending")
    if "release_scope" not in audit:
        require_complete(audit)
        return
    record = audit["release_scope"]
    value = record.get("profile") if isinstance(record, dict) else None
    if not isinstance(value, str) or value not in {item.value for item in Profile}:
        raise AssemblyError("assembly_gate_pending")
    try:
        release_may_be_built(audit, Profile(value))
    except (TypeError, AttributeError):
        raise AssemblyError("assembly_gate_pending") from None


def _omitted_units(audit: dict[str, Any], allowed: frozenset[str]) -> frozenset[str]:
    """The audit's own release scope, accepted only within ``allowed``."""
    if "release_scope" not in audit:
        return frozenset()
    record = audit["release_scope"]
    rows = record.get("omitted") if isinstance(record, dict) else None
    if not isinstance(rows, list) or any(
        not isinstance(row, dict) or not isinstance(row.get("unit"), str)
        for row in rows
    ):
        raise AssemblyError("assembly_gate_pending")
    units = frozenset(str(row["unit"]) for row in rows)
    profile = record.get("profile") if isinstance(record, dict) else None
    if (
        profile not in {item.value for item in Profile}
        or profile == Profile.FULL.value
        or not units <= allowed
        or record != scope(Profile(profile), units)
    ):
        raise AssemblyError("assembly_gate_pending")
    return units


def _require(
    audit: dict[str, Any], allowed: frozenset[str], *, golive: bool = False
) -> None:
    """A report that names a pending gate is never a successful public build.

    Ruling L-1001: a terms row's own-words reading is a record, never a gate,
    so a pending ``own_words_state`` fails no criterion. The terms list itself
    stays required and well formed: a missing or malformed list is refused.
    A profile omission passes only as its exact closed form, only for a unit
    the release scope names and ``allowed`` holds.
    """
    from .gate_report import CONFIRMATION_TASKS

    omitted = _omitted_units(audit, allowed)
    keys = source_units(omitted)
    reasons = {reason(unit): unit for unit in UNITS}
    completeness = audit.get("completeness")
    terms = audit.get("terms")
    confirmations = audit.get("confirmations")
    regressions = audit.get("regressions")

    def complete(row: object) -> bool:
        if not isinstance(row, dict):
            return False
        unit = reasons.get(str(row.get("reason")))
        if unit is not None:
            key = str(row.get("id"))
            return keys.get(key) == unit and row == {"id": key, **absence(unit)}
        if golive and _deferrable_row(row):
            return True
        return row.get("state") in {"in use", "NO_DATA", "not yet read"}

    def confirmed(row: object) -> bool:
        if not isinstance(row, dict):
            return False
        unit = TASK_UNITS.get(str(row.get("task")))
        if unit in omitted:
            return row == {"task": row["task"], **absence(str(unit))}
        if golive and _deferrable_confirmation(row):
            return True
        return row.get("state") == "recorded"

    if (
        not isinstance(completeness, list)
        or not completeness
        or not all(complete(row) for row in completeness)
        or set(keys) - {row.get("id") for row in completeness if isinstance(row, dict)}
        or not isinstance(terms, list)
        or not terms
        or any(
            not isinstance(row, dict)
            or row.get("own_words_state") not in {"recorded", "pending"}
            for row in terms
        )
        or not isinstance(audit.get("oi03"), dict)
        or audit["oi03"].get("state")
        not in ({"recorded", "pending"} if golive else {"recorded"})
        or not isinstance(confirmations, list)
        or len(confirmations) != len(CONFIRMATION_TASKS)
        or {row.get("task") for row in confirmations if isinstance(row, dict)}
        != set(CONFIRMATION_TASKS)
        or not all(confirmed(row) for row in confirmations)
        or not isinstance(regressions, dict)
        or regressions.get("missing") != ([PUB71] if "pub71" in omitted else [])
        or regressions.get("mismatch") != ""
    ):
        raise AssemblyError("assembly_gate_pending")
