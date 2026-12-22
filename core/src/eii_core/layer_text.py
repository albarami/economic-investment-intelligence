"""Published-text classification shared by layer serving and release evidence."""

import unicodedata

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
_QUARANTINE_CLASSES = {
    "pub_place.name": (
        frozenset(
            {
                "\u0660",
                "\u0661",
                "\u0662",
                "\u0663",
                "\u0664",
                "\u0665",
                "\u0666",
                "\u0667",
                "\u0668",
                "\u0669",
            }
        ),
    ),
    "pub_place_fsq.name": (
        frozenset(
            {
                "\u0660",
                "\u0661",
                "\u0662",
                "\u0663",
                "\u0664",
                "\u0665",
                "\u0666",
                "\u0667",
                "\u0668",
                "\u0669",
            }
        ),
        frozenset({"\u200e", "\u200f", "\u061c"}),
    ),
    "gazetteer_landmark.name_en": (frozenset({"\u0009", "\u000a", "\u000d"}),),
    "fdi_projects.description": (frozenset({"\u00ad"}),),
}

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


def _published_text_quarantine(field_key: str, text: str) -> bool:
    """Whether the exact character refusal is in this field's reviewed class."""
    classes = _QUARANTINE_CLASSES.get(field_key)
    if classes is None:
        return False
    try:
        Fact.model_validate({**_OPAQUE_PROBE, "value": text})
    except ValidationError as error:
        details = error.errors(include_input=False)
        if (
            len(details) != 1
            or details[0].get("type") != "value_error"
            or details[0].get("loc") != ()
        ):
            return False
        inner = details[0].get("ctx", {}).get("error")
        if type(inner) is not ValueError or inner.args != ("published_text_character",):
            return False
        refusing = frozenset(
            character
            for character in text
            if (character.isdigit() and character not in "0123456789")
            or unicodedata.category(character) in {"Cc", "Cf", "Zl", "Zp"}
        )
        if not refusing or sum(refusing <= admitted for admitted in classes) != 1:
            return False
        remaining = "".join(
            "x" if character in refusing else character for character in text
        )
        try:
            Fact.model_validate({**_OPAQUE_PROBE, "value": remaining})
        except ValidationError:
            return False
        return True
    return False


def _key_published_text_refusal_or_quarantine(
    field_key: str, text: str
) -> tuple[str | None, bool]:
    """Original refusal first; a reviewed character quarantine only after it."""
    try:
        refusal = _key_published_text_refusal(text)
    except ValidationError:
        if not _published_text_quarantine(field_key, text):
            raise
        return None, True
    return refusal, False
