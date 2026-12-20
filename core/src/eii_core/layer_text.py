"""Published-text classification shared by layer serving and release evidence."""

from pydantic import ValidationError

from eii_core.facts import Fact
from eii_core.reasons import reason

_PUBLISHED_TEXT_WITHHELD_REASONS = frozenset(
    {
        "published_text_length",
        "published_text_form",
        "published_text_identifier",
    }
)
_OPAQUE_PROBE = dict(
    fact_id="f_" + "a" * 32,
    unit="published_text",
    period="published",
    geography={"kind": "public", "public_code": "feature:probe"},
    provenance="public",
    input_classes=["public"],
    evidence_status="observed",
    reliability="not_applicable",
    coverage_keys=[],
    caveat_keys=[],
    label_en="Published layer value",
    label_ar="قيمة الطبقة المنشورة",
    lineage_ref="lin_probe",
    release_id="a" * 64,
)

# Document 03 section 7.3, including the additional page fields loaded by S2-T12.
FDI_FIELDS = (
    "project_key",
    "company",
    "source_country",
    "source_country_iso3",
    "sector",
    "sub_sector",
    "business_function",
    "project_type",
    "capex_unit",
    "location_text",
    "municipality_code",
    "place_key",
    "project_id",
    "project_year",
    "project_month",
    "capex_currency",
    "tags",
    "tech_level_id",
    "city_id",
    "world_region_id",
    "src_country_id",
    "fdi_sector_id",
    "src_world_region_id",
    "src_state_id",
    "function_id",
    "src_city_id",
    "sector_id",
    "state_id",
    "country_id",
    "parent_company_id",
    "project_type_id",
    "src_state_name",
    "freezone_name",
    "city_name",
    "state_name",
    "src_world_region_name",
    "country_name",
    "description",
    "parent_company_name",
    "naics_sub_sector_name",
    "src_city_name",
    "state_abbr",
    "world_region_name",
    "parent_company_website",
    "fdi_sector_name",
    "province",
)


def _published_text_reason(error: ValidationError) -> str:
    inner = error.errors(include_input=False)[0].get("ctx", {}).get("error")
    return reason(inner) if isinstance(inner, ValueError) else ""


def _key_published_text_refusal(text: str) -> str | None:
    """Closed withholdable reason when this key cannot travel as published text."""
    if not any(character.isdecimal() for character in text):
        return None
    try:
        Fact.model_validate({**_OPAQUE_PROBE, "value": text})
    except ValidationError as error:
        code = _published_text_reason(error)
        if code not in _PUBLISHED_TEXT_WITHHELD_REASONS:
            raise
        return code
    return None
