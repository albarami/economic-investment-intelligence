"""FC register company name: released column, language, chain and no activity.

Invented rows only. The reader is not mounted on a served response.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import date
from pathlib import Path

import pytest

from eii_core.facts import fact_id
from eii_product.api import public_layers
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.registry import PACKAGED
from eii_product.tools.public_context_tools import chain

RELEASE = "ab" * 32
SHA = "cd" * 32
SOURCE = "fc_register/file"
LICENCE = "Invented terms"
RETRIEVED = date(2026, 1, 15)
METHOD = "Production.register_tables@1"
ENGLISH = "Invented Beta 2"
ARABIC = "بيت 4"
OTHER = "Invented Alpha 1"
LABEL = "Invented Gamma"
OTHER_LANGUAGE = "عربي موجود"
EXTERNAL = "External card 7"

Company = tuple[str, str | None, str | None, str, int | None]


def _companies() -> tuple[Company, ...]:
    return (
        ("INV-FC-ALPHA", OTHER, "الفا 2", SOURCE, 15),
        ("INV-FC-BETA", ENGLISH, ARABIC, SOURCE, 15),
        ("INV-FC-BLANK", None, OTHER_LANGUAGE, SOURCE, 15),
        ("INV-FC-GAMMA", LABEL, "جاما", SOURCE, None),
        ("INV-FC-PAD", " Invented Pad 3", "حشوة 6", SOURCE, 15),
        ("INV-FC-SPACE", "   ", "مسافة 5", SOURCE, 15),
        ("INV-BIZ-ONE", "Commerce 9", "تجارة 8", "biz_register", 15),
    )


@contextmanager
def _store(
    tmp_path: Path,
    *,
    companies: Sequence[Company] | None = None,
    lineage_source: str = SOURCE,
    lineage: bool = True,
) -> Iterator[EmbeddedStore]:
    path = tmp_path / "fc-name.duckdb"
    import duckdb

    connection = duckdb.connect(str(path))
    connection.execute(
        """
        CREATE TABLE pub_register_company (
            registration_number VARCHAR NOT NULL,
            name_en VARCHAR,
            name_ar VARCHAR,
            source_id VARCHAR NOT NULL,
            registered_cell BIGINT
        )
        """
    )
    connection.executemany(
        "INSERT INTO pub_register_company VALUES (?, ?, ?, ?, ?)",
        list(companies if companies is not None else _companies()),
    )
    connection.execute(
        """
        CREATE TABLE release_manifest (
            release_id VARCHAR, table_name VARCHAR, provenance_class VARCHAR,
            file VARCHAR, sha256 VARCHAR, row_count BIGINT, schema_sha256 VARCHAR,
            release_kind VARCHAR, release_contract_version VARCHAR, build_id VARCHAR,
            built_at VARCHAR, code_version VARCHAR, rules_version_id VARCHAR,
            engine_versions VARCHAR, fc_register_sha256 VARCHAR
        )
        """
    )
    connection.execute(
        "INSERT INTO release_manifest VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
        [
            RELEASE,
            "pub_register_company",
            "public",
            "invented.parquet",
            SHA,
            1,
            SHA,
            "public_only",
            "v1",
            "invented-build",
            "2026-01-15T00:00:00Z",
            "invented",
            "invented-rules",
            "invented-engine",
            SHA,
        ],
    )
    connection.execute(
        """
        CREATE TABLE fact_lineage (
            lineage_id VARCHAR, table_name VARCHAR, source_id VARCHAR,
            input_class VARCHAR, transform VARCHAR
        )
        """
    )
    if lineage:
        connection.execute(
            "INSERT INTO fact_lineage VALUES (?, ?, ?, ?, ?)",
            [
                "lin_pub_register_company",
                "pub_register_company",
                lineage_source,
                "public",
                METHOD,
            ],
        )
    connection.execute(
        """
        CREATE TABLE source_registry (
            source_id VARCHAR, kind VARCHAR, publisher VARCHAR, title VARCHAR,
            url VARCHAR, licence VARCHAR, retrieved_on DATE, sha256 VARCHAR
        )
        """
    )
    connection.execute(
        "INSERT INTO source_registry VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        [
            lineage_source,
            "public_dataset",
            "Invented Publisher",
            "Invented FC register",
            "https://invented.invalid/fc",
            LICENCE,
            RETRIEVED,
            SHA,
        ],
    )
    connection.close()
    store = EmbeddedStore(path, RELEASE, PACKAGED)
    try:
        yield store
    finally:
        store.close()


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


def test_english_digit_name_is_the_released_column_with_its_chain(
    tmp_path: Path,
) -> None:
    with _store(tmp_path) as store:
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
        assert source.licence == LICENCE
        assert source.retrieved == "2026-01-15"
        assert source.sha256 == SHA
        assert sources[0]["source_id"] == SOURCE


def test_arabic_digit_name_is_the_arabic_column(tmp_path: Path) -> None:
    with _store(tmp_path) as store:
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
    with _store(tmp_path) as store:
        result = _read(store, "INV-FC-GAMMA", "en", "name")
        assert result is not None and result.kind == "label"
        assert result.fact is None
        assert result.text == LABEL
        assert result.column == "name_en"
        assert result.source_id == SOURCE


def test_blank_selected_language_is_unavailable_without_the_other_column(
    tmp_path: Path,
) -> None:
    with _store(tmp_path) as store:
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
    with _store(tmp_path) as store:
        result = _read(store, "INV-FC-BETA", "en", "activity")
        assert result is not None and result.kind == "no_data"
        assert result.reason_key == "register_publishes_no_activity"
        assert result.text is None
        assert result.fact is None
        ignored = _read(store, "INV-FC-MISSING", "zz", "activity")
        assert ignored is not None and ignored.kind == "no_data"
        assert ignored.reason_key == "register_publishes_no_activity"


def test_the_same_identity_read_twice_has_one_fact_id(tmp_path: Path) -> None:
    with _store(tmp_path) as store:
        first = _read(store, "INV-FC-BETA", "en", "name")
        second = _read(store, "INV-FC-BETA", "en", "name")
        assert first is not None and second is not None
        assert first.fact is not None and second.fact is not None
        assert first.fact.fact_id == second.fact.fact_id


def test_two_companies_have_distinct_fact_ids(tmp_path: Path) -> None:
    with _store(tmp_path) as store:
        beta = _read(store, "INV-FC-BETA", "en", "name")
        alpha = _read(store, "INV-FC-ALPHA", "en", "name")
        assert beta is not None and alpha is not None
        assert beta.fact is not None and alpha.fact is not None
        assert beta.fact.value == ENGLISH
        assert alpha.fact.value == OTHER
        assert beta.fact.fact_id != alpha.fact.fact_id


def test_name_fact_is_not_the_count_chain(tmp_path: Path) -> None:
    with _store(tmp_path) as store:
        result = _read(store, "INV-FC-BETA", "en", "name")
        assert result is not None and result.kind == "fact" and result.fact is not None
        assert result.fact.fact_id == _name_id("INV-FC-BETA", "name_en", "en")
        count_id = fact_id(
            release_id=RELEASE,
            metric_key="firms_per_tower",
            geography=result.fact.geography,
            period=result.fact.period,
            qualifiers={"field": "name_en", "language": "en"},
        )
        assert result.fact.fact_id != count_id
        source, _lines, _sources = chain(store, "pub_register_company")
        assert f"{source.method}@{source.version}" != "eii_core.calc.firms_per_tower@v1"


def test_lineage_ref_is_the_table_chain(tmp_path: Path) -> None:
    with _store(tmp_path) as store:
        result = _read(store, "INV-FC-BETA", "en", "name")
        assert (
            result is not None
            and result.kind == "fact"
            and result.fact is not None
            and result.fact.lineage_ref == "lin_pub_register_company"
        )


def test_source_is_the_released_fc_source(tmp_path: Path) -> None:
    with _store(tmp_path) as store:
        result = _read(store, "INV-FC-BETA", "en", "name")
        assert result is not None and result.source_id == SOURCE
        assert result.kind == "fact"


def test_unknown_language_is_refused(tmp_path: Path) -> None:
    with _store(tmp_path) as store:
        result = _read(store, "INV-FC-BETA", "english", "name")
        assert result is not None and result.kind == "refused"
        assert result.reason_key == "language_refused"


def test_unknown_slot_is_refused(tmp_path: Path) -> None:
    with _store(tmp_path) as store:
        result = _read(store, "INV-FC-BETA", "en", "activity_code")
        assert result is not None and result.kind == "refused"
        assert result.reason_key == "field_refused"


def test_absent_company_is_refused(tmp_path: Path) -> None:
    with _store(tmp_path) as store:
        result = _read(store, "INV-FC-MISSING", "en", "name")
        assert result is not None and result.kind == "refused"
        assert result.reason_key == "company_absent"


def test_commerce_row_is_not_an_fc_company(tmp_path: Path) -> None:
    with _store(tmp_path) as store:
        result = _read(store, "INV-BIZ-ONE", "en", "name")
        assert result is not None and result.kind == "refused"
        assert result.reason_key == "company_absent"


def test_duplicate_registration_is_refused(tmp_path: Path) -> None:
    rows = (
        *_companies(),
        ("INV-FC-DUP", "Invented Dup 1", "مكرر 2", SOURCE, 15),
        ("INV-FC-DUP", "Invented Dup Other 3", "آخر 4", SOURCE, 15),
    )
    with _store(tmp_path, companies=rows) as store:
        result = _read(store, "INV-FC-DUP", "en", "name")
        assert result is not None and result.kind == "refused"
        assert result.reason_key == "company_ambiguous"


def test_missing_lineage_is_refused(tmp_path: Path) -> None:
    with _store(tmp_path, lineage=False) as store:
        result = _read(store, "INV-FC-BETA", "en", "name")
        assert result is not None and result.kind == "refused"
        assert result.reason_key == "missing_input"


def test_source_not_on_the_chain_is_refused(tmp_path: Path) -> None:
    with _store(tmp_path, lineage_source="biz_register") as store:
        result = _read(store, "INV-FC-BETA", "en", "name")
        assert result is not None and result.kind == "refused"
        assert result.reason_key == "source_missing"


def test_padded_digit_name_keeps_the_published_text_refusal(tmp_path: Path) -> None:
    with _store(tmp_path) as store:
        fn = getattr(public_layers, "read_fc_company_field", None)
        assert fn is not None
        with pytest.raises(ValueError, match="published_text_form"):
            fn(
                public_layers.LayerRead(store, "fc_company_name"),
                "INV-FC-PAD",
                "en",
                "name",
            )
