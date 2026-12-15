"""FC register company name: released column, language, chain and no activity.

Invented rows only. The reader is not mounted on a served response.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pytest
from hypothesis import HealthCheck, example, given, settings
from hypothesis import strategies as st
from product.tests.fc_company_name_fixture import (
    ARABIC,
    COUNT_CODE,
    COUNT_VALUE,
    COUNT_YEAR,
    ENGLISH,
    EXTERNAL,
    LABEL,
    METHOD,
    OTHER,
    OTHER_LANGUAGE,
    RELEASE,
    SHA,
    SOURCE,
    Company,
    default_companies,
    open_store,
)

from eii_core.calc.facts import NoData
from eii_core.facts import fact_id
from eii_product.api import public_layers
from eii_product.api.layers import _count_fact
from eii_product.register_file import RegisterBundle
from eii_product.store.embedded import EmbeddedStore
from eii_product.tools.public_context_tools import chain

_DIGIT_CHARACTERS = tuple(chr(code) for code in range(0x110000) if chr(code).isdigit())
_NON_ASCII_DIGITS = tuple(
    character for character in _DIGIT_CHARACTERS if character not in "0123456789"
)


def _read(store: EmbeddedStore, registration: str, language: str, slot: str):
    fn = getattr(public_layers, "read_fc_company_field", None)
    if fn is None:
        return None
    return fn(
        public_layers.LayerRead(store, "fc_company_name"),
        registration,
        language,
        slot,
    )


def _name_id(registration: str, column: str, language: str) -> str:
    return fact_id(
        release_id=RELEASE,
        metric_key="register_company_name",
        geography={
            "kind": "public",
            "public_code": f"feature:{SOURCE}:{registration}",
        },
        period="published",
        qualifiers={"field": column, "language": language},
    )


def _invented_count_fact():
    """The count fact ``layers._count_fact`` builds for one invented bundle."""
    bundle = RegisterBundle(
        rows=(),
        gazetteer={},
        districts={},
        source={},
        lineage={"lineage_id": "lin_pub_register_company"},
        release_id=RELEASE,
        year=COUNT_YEAR,
    )
    return _count_fact(bundle, count=COUNT_VALUE, code=COUNT_CODE)


def test_english_digit_name_is_the_released_column_with_its_chain(
    tmp_path: Path,
) -> None:
    with open_store(tmp_path) as store:
        result = _read(store, "INV-FC-BETA", "en", "name")
        assert result is not None and result.kind == "fact"
        assert result.fact is not None
        assert result.fact.value == ENGLISH
        assert result.fact.value != OTHER
        assert result.fact.value != EXTERNAL
        assert result.fact.value != ARABIC
        assert result.text == ENGLISH
        assert result.column == "name_en"
        assert result.language == "en"
        assert result.source_id == SOURCE
        assert result.registration_number == "INV-FC-BETA"
        assert result.fact.unit == "published_text"
        assert result.fact.provenance == "public"
        assert result.fact.evidence_status == "observed"
        assert result.fact.fact_id == _name_id("INV-FC-BETA", "name_en", "en")
        source, _lines, sources = chain(store, "pub_register_company")
        assert (
            result.fact.lineage_ref == source.lineage_ref == "lin_pub_register_company"
        )
        assert f"{source.method}@{source.version}" == METHOD
        assert f"{source.method}@{source.version}" != "eii_core.calc.firms_per_tower@v1"
        assert source.licence == "Invented terms"
        assert source.retrieved == "2026-01-15"
        assert source.sha256 == SHA
        assert sources[0]["source_id"] == SOURCE


def test_arabic_digit_name_is_the_arabic_column(tmp_path: Path) -> None:
    with open_store(tmp_path) as store:
        result = _read(store, "INV-FC-BETA", "ar", "name")
        assert result is not None and result.kind == "fact"
        assert result.fact is not None
        assert result.fact.value == ARABIC
        assert result.fact.value != ENGLISH
        assert result.column == "name_ar"
        assert result.language == "ar"
        assert result.fact.fact_id == _name_id("INV-FC-BETA", "name_ar", "ar")
        assert result.fact.fact_id != _name_id("INV-FC-BETA", "name_en", "en")


def test_digit_free_name_is_a_label_including_a_null_cell(tmp_path: Path) -> None:
    with open_store(tmp_path) as store:
        result = _read(store, "INV-FC-GAMMA", "en", "name")
        assert result is not None and result.kind == "label"
        assert result.fact is None
        assert result.text == LABEL
        assert result.column == "name_en"
        assert result.source_id == SOURCE


def test_blank_selected_language_is_unavailable_without_the_other_column(
    tmp_path: Path,
) -> None:
    with open_store(tmp_path) as store:
        blank = _read(store, "INV-FC-BLANK", "en", "name")
        space = _read(store, "INV-FC-SPACE", "en", "name")
        assert blank is not None and blank.kind == "unavailable"
        assert blank.reason_key == "selected_name_absent"
        assert blank.text is None
        assert blank.fact is None
        assert blank.column == "name_en"
        assert blank.text != OTHER_LANGUAGE
        assert space is not None and space.kind == "unavailable"
        assert space.reason_key == "selected_name_absent"
        assert space.text is None


def test_activity_is_no_data(tmp_path: Path) -> None:
    with open_store(tmp_path) as store:
        result = _read(store, "INV-FC-BETA", "en", "activity")
        assert result is not None and result.kind == "no_data"
        assert result.reason_key == "missing_input"
        assert result.text is None
        assert result.fact is None
        admitted = NoData(result.reason_key)
        assert admitted.reason == "missing_input"
        assert admitted.status == "NO_DATA"
        ignored = _read(store, "INV-FC-MISSING", "zz", "activity")
        assert ignored is not None and ignored.kind == "no_data"
        assert ignored.reason_key == "missing_input"
        assert NoData(ignored.reason_key).reason == "missing_input"


def test_unadmitted_activity_reason_is_refused_by_no_data() -> None:
    with pytest.raises(ValueError, match="unknown NO_DATA reason"):
        NoData("register_publishes_no_activity")


def test_the_same_identity_read_twice_has_one_fact_id(tmp_path: Path) -> None:
    with open_store(tmp_path) as store:
        first = _read(store, "INV-FC-BETA", "en", "name")
        second = _read(store, "INV-FC-BETA", "en", "name")
        assert first is not None and second is not None
        assert first.fact is not None and second.fact is not None
        assert first.fact.fact_id == second.fact.fact_id


def test_two_companies_have_distinct_fact_ids(tmp_path: Path) -> None:
    with open_store(tmp_path) as store:
        beta = _read(store, "INV-FC-BETA", "en", "name")
        alpha = _read(store, "INV-FC-ALPHA", "en", "name")
        assert beta is not None and alpha is not None
        assert beta.fact is not None and alpha.fact is not None
        assert beta.fact.value == ENGLISH
        assert alpha.fact.value == OTHER
        assert beta.fact.fact_id != alpha.fact.fact_id


def test_name_fact_is_not_the_count_chain(tmp_path: Path) -> None:
    with open_store(tmp_path) as store:
        result = _read(store, "INV-FC-BETA", "en", "name")
        assert result is not None and result.kind == "fact" and result.fact is not None
        count = _invented_count_fact()
        assert result.fact.fact_id != count.fact_id
        assert result.fact.fact_id == _name_id("INV-FC-BETA", "name_en", "en")
        source, _lines, _sources = chain(store, "pub_register_company")
        assert f"{source.method}@{source.version}" != "eii_core.calc.firms_per_tower@v1"


def test_lineage_ref_is_the_table_chain(tmp_path: Path) -> None:
    with open_store(tmp_path) as store:
        result = _read(store, "INV-FC-BETA", "en", "name")
        assert (
            result is not None
            and result.kind == "fact"
            and result.fact is not None
            and result.fact.lineage_ref == "lin_pub_register_company"
        )


def test_source_is_the_released_fc_source(tmp_path: Path) -> None:
    with open_store(tmp_path) as store:
        result = _read(store, "INV-FC-BETA", "en", "name")
        assert result is not None and result.source_id == SOURCE
        assert result.kind == "fact"


def test_unknown_language_is_refused(tmp_path: Path) -> None:
    with open_store(tmp_path) as store:
        result = _read(store, "INV-FC-BETA", "english", "name")
        assert result is not None and result.kind == "refused"
        assert result.reason_key == "language_refused"


def test_unknown_slot_is_refused(tmp_path: Path) -> None:
    with open_store(tmp_path) as store:
        result = _read(store, "INV-FC-BETA", "en", "activity_code")
        assert result is not None and result.kind == "refused"
        assert result.reason_key == "field_refused"


def test_absent_company_is_refused(tmp_path: Path) -> None:
    with open_store(tmp_path) as store:
        result = _read(store, "INV-FC-MISSING", "en", "name")
        assert result is not None and result.kind == "refused"
        assert result.reason_key == "company_absent"


def test_commerce_row_is_not_an_fc_company(tmp_path: Path) -> None:
    with open_store(tmp_path) as store:
        result = _read(store, "INV-BIZ-ONE", "en", "name")
        assert result is not None and result.kind == "refused"
        assert result.reason_key == "company_absent"


def test_duplicate_registration_is_refused(tmp_path: Path) -> None:
    rows = (
        *default_companies(),
        ("INV-FC-DUP", "Invented Dup 1", "مكرر 2", SOURCE, 15),
        ("INV-FC-DUP", "Invented Dup Other 3", "آخر 4", SOURCE, 15),
    )
    with open_store(tmp_path, companies=rows) as store:
        result = _read(store, "INV-FC-DUP", "en", "name")
        assert result is not None and result.kind == "refused"
        assert result.reason_key == "company_ambiguous"


def test_missing_lineage_is_refused(tmp_path: Path) -> None:
    with open_store(tmp_path, lineage=False) as store:
        result = _read(store, "INV-FC-BETA", "en", "name")
        assert result is not None and result.kind == "refused"
        assert result.reason_key == "missing_input"


def test_source_not_on_the_chain_is_refused(tmp_path: Path) -> None:
    with open_store(tmp_path, lineage_source="biz_register") as store:
        result = _read(store, "INV-FC-BETA", "en", "name")
        assert result is not None and result.kind == "refused"
        assert result.reason_key == "source_missing"


def test_padded_digit_name_keeps_the_published_text_refusal(tmp_path: Path) -> None:
    with open_store(tmp_path) as store:
        result = _read(store, "INV-FC-PAD", "en", "name")
        assert result is not None
        assert result.kind == "refused"
        assert result.reason_key == "published_text_form"
        assert result.fact is None
        assert result.text is None


@pytest.mark.parametrize(
    ("registration", "reason_key"),
    [
        ("INV-FC-ARABIC-INDIC", "published_text_form"),
        ("INV-FC-EASTERN", "published_text_form"),
        ("INV-FC-MIXED", "published_text_character"),
    ],
)
def test_non_western_digits_are_refused_by_the_fact_contract(
    tmp_path: Path, registration: str, reason_key: str
) -> None:
    with open_store(tmp_path) as store:
        result = _read(store, registration, "en", "name")
        assert result is not None
        assert result.kind == "refused"
        assert result.reason_key == reason_key
        assert result.fact is None
        assert result.text is None


def test_every_isdigit_character_stays_out_of_the_label(tmp_path: Path) -> None:
    rows: tuple[Company, ...] = tuple(
        (f"INV-DIGIT-{index}", "N" + character, "اسم", SOURCE, 15)
        for index, character in enumerate(_DIGIT_CHARACTERS)
    )
    with open_store(tmp_path, companies=rows) as store:
        for index, character in enumerate(_DIGIT_CHARACTERS):
            result = _read(store, f"INV-DIGIT-{index}", "en", "name")
            assert result is not None
            assert result.kind != "label"
            if character in "0123456789":
                assert result.kind == "fact"
                assert result.fact is not None
                assert result.fact.value == "N" + character
            else:
                assert result.kind == "refused"
                assert result.reason_key == "published_text_form"
                assert result.fact is None
                assert result.text is None


@settings(
    max_examples=8,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
@given(st.sampled_from(_NON_ASCII_DIGITS))
@example("\u0660")
@example("\u06f0")
def test_one_ascii_digit_beside_another_digit_is_refused(
    tmp_path: Path, digit: str
) -> None:
    name = "N4" + digit
    rows: tuple[Company, ...] = (("INV-FC-MIXED-GEN", name, "اسم", SOURCE, 15),)
    with open_store(
        Path(tempfile.mkdtemp(dir=tmp_path)),
        companies=rows,
        database_name=f"fc-mixed-{ord(digit):x}.duckdb",
    ) as store:
        result = _read(store, "INV-FC-MIXED-GEN", "en", "name")
        assert result is not None
        assert result.kind == "refused"
        assert result.reason_key == "published_text_character"
        assert result.fact is None
        assert result.text is None


@pytest.mark.parametrize(
    ("field", "reason_key"),
    [
        ("licence", "source_licence_missing"),
        ("retrieved", "source_retrieval_missing"),
        ("digest", "source_hash_missing"),
    ],
)
def test_one_absent_source_field_is_refused(
    tmp_path: Path, field: str, reason_key: str
) -> None:
    with open_store(tmp_path, **{field: None}) as store:
        result = _read(store, "INV-FC-BETA", "en", "name")
        assert result is not None
        assert result.kind == "refused"
        assert result.reason_key == reason_key
        assert result.fact is None
