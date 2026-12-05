"""Offline publisher dictionary metadata guards; no trade values are read."""

from custodian.tests.test_trade_publisher_readings import readings

from eii_custodian.publicdata.atlas.config import load_config

PENDING = (
    "The two publisher dictionaries state no rule for missing coverage; missing "
    "country, product or year rows and empty values are not recorded and not inferred."
)
FACT_KEYS = (
    "hs_revision",
    "country_key_numeric",
    "country_key_iso3",
    "partner_key_identity",
    "product_id_scope",
    "export_value_unit",
    "import_value_unit",
)


def test_dictionary_pages_are_the_pinned_first_read_files():
    record = readings()["sources"]["atlas_complexity"]
    config = load_config()
    for page_id, name, role in (
        ("atlas_hs92_dictionary", "hs92_data_dictionary.csv", "data_dictionary"),
        (
            "atlas_classification_dictionary",
            "classification_data_dictionary.csv",
            "classification_dictionary",
        ),
    ):
        page = next((page for page in record["pages"] if page["id"] == page_id), None)
        assert page is not None
        entry = next(
            (
                item
                for item in config.first_read_files
                if item.name == name and item.role == role
            ),
            None,
        )
        assert entry is not None
        assert page["url"] == entry.url
        assert page["body_sha256"] == entry.observed_sha256
        assert page["read_on"] == entry.retrieved_on
        assert page["status"] == 200
        assert page["complete_body"] is True
        assert page["reading"] == "read"


def test_dictionary_facts_quote_the_hs92_dictionary():
    record = readings()["sources"]["atlas_complexity"]
    facts = record["facts"]
    for key in FACT_KEYS:
        assert key in facts
    page = next(
        (page for page in record["pages"] if page["id"] == "atlas_hs92_dictionary"),
        None,
    )
    assert page is not None
    assert facts["hs_revision"]["sentence"] == "Product code using HS 1992"
    for key in ("export_value_unit", "import_value_unit"):
        assert facts[key]["sentence"].endswith("in current USD")
    for key in FACT_KEYS:
        assert facts[key]["page"] == "atlas_hs92_dictionary"
        assert facts[key]["sentence"] in page["sentences"]


def test_missing_coverage_is_recorded_as_not_stated():
    record = readings()["sources"]["atlas_complexity"]
    assert PENDING in record["pending"]
    assert all("coverage" not in key for key in record["facts"])


def test_dictionary_readings_leave_activation_off():
    assert readings()["sources"]["atlas_complexity"]["activation"] is False
    assert load_config().confirmed is True
    assert load_config().hs_revision == "HS92"


def test_country_dictionary_page_is_the_pinned_first_read_file():
    record = readings()["sources"]["atlas_complexity"]
    page = next(
        (page for page in record["pages"] if page["id"] == "atlas_country_dictionary"),
        None,
    )
    assert page is not None
    entry = next(
        (
            item
            for item in load_config().first_read_files
            if item.name == "location_country.csv" and item.role == "country_dictionary"
        ),
        None,
    )
    assert entry is not None
    assert page["url"] == entry.url
    assert page["body_sha256"] == entry.observed_sha256
    assert page["read_on"] == entry.retrieved_on
    assert page["status"] == 200
    assert page["complete_body"] is True
    assert page["reading"] == "read"
    assert page["sentences"][0].split(",") == list(entry.observed_header)


def test_qatar_key_quotes_one_dictionary_row():
    record = readings()["sources"]["atlas_complexity"]
    page = next(
        (page for page in record["pages"] if page["id"] == "atlas_country_dictionary"),
        None,
    )
    assert page is not None
    fact = record["facts"].get("qatar_country_key")
    assert fact is not None
    assert len(page["sentences"]) == 2
    rows = [
        sentence
        for sentence in page["sentences"][1:]
        if sentence.split(",")[2] == "Qatar"
    ]
    assert len(rows) == 1
    row = rows[0]
    fields = row.split(",")
    assert fact["page"] == "atlas_country_dictionary"
    assert fact["sentence"] == row
    assert fact["value"] == (
        f"Qatar: country_id {fields[0]}, country_iso3_code {fields[1]}"
    )
    assert len(fields) == len(page["sentences"][0].split(","))


def test_country_key_leaves_activation_coverage_and_measure_open():
    record = readings()["sources"]["atlas_complexity"]
    assert record["activation"] is False
    assert load_config().confirmed is True
    assert load_config().qatar_key == "QAT"
    assert (
        "The publisher's country dictionary gives one Qatar row; its country_id and "
        "country_iso3_code are the Qatar country key. The configured Qatar key and the "
        "column mappings are recorded in atlas.yaml with confirmed true (records round "
        "of 2026-12-05, S2-T25 box 1); the native finished-measure schema remains "
        "unverified, and activation stays off."
    ) in record["pending"]
    assert PENDING in record["pending"]


# S2-T25 box 1, step c of L-3905 item 2: the Atlas reading of 2026-12-05.
DATASET_URL = "https://dataverse.harvard.edu/api/datasets/:persistentId/?persistentId="
TIME_END = (
    '"timePeriodCoveredEnd":{"typeName":"timePeriodCoveredEnd","multiple":false,'
    '"typeClass":"primitive","value":"2023-12-31"}'
)
TIME_START = (
    '"timePeriodCoveredStart":{"typeName":"timePeriodCoveredStart","multiple":false,'
    '"typeClass":"primitive","value":"1995-01-01"}'
)
DATASET_PAGES = {
    "atlas_hs92_dataset": (
        DATASET_URL + "doi:10.7910/DVN/T4CHWJ",
        "cec0177bfcf6786606f866f050e7b3b06a124d8d27dc7a0e157b85df230b2b4f",
        [
            '"versionNumber":18',
            '"versionMinorNumber":0',
            '"releaseTime":"2026-04-22T16:48:45Z"',
            "Coverages starts in 1995",
            TIME_START,
            TIME_END,
        ],
    ),
    "atlas_classifications_dataset": (
        DATASET_URL + "doi:10.7910/DVN/3BAL1O",
        "8a58567006d483dac907607bf839c77ec893c3e3db01f43b25e4dafe82b346d7",
        [
            '"versionNumber":12',
            '"versionMinorNumber":0',
            '"releaseTime":"2026-05-04T18:04:13Z"',
        ],
    ),
}
DICTIONARY_ROWS = (
    "year,integer,Year of record,",
    "export_value,integer,Export value in current USD,",
    "import_value,integer,Import value in current USD,",
)
READING_FACTS = {
    "source_version": (
        "18: version 18.0 of doi:10.7910/DVN/T4CHWJ, released 2026-04-22T16:48:45Z",
        "atlas_hs92_dataset",
        '"versionNumber":18',
    ),
    "dictionaries_version": (
        "version 12.0 of doi:10.7910/DVN/3BAL1O, the country and product dictionaries",
        "atlas_classifications_dataset",
        '"versionNumber":12',
    ),
    "period_first": ("1995", "atlas_hs92_dataset", "Coverages starts in 1995"),
    "period_last": (
        "2023: time period covered ends 2023-12-31",
        "atlas_hs92_dataset",
        TIME_END,
    ),
    "year_type": ("year: integer", "atlas_hs92_dictionary", DICTIONARY_ROWS[0]),
    "export_value_type": (
        "export_value: integer",
        "atlas_hs92_dictionary",
        DICTIONARY_ROWS[1],
    ),
    "import_value_type": (
        "import_value: integer",
        "atlas_hs92_dictionary",
        DICTIONARY_ROWS[2],
    ),
}
MEASURE_PENDING = (
    "The publisher dictionary types export_value and import_value as integer and "
    "states no width, sign rule or missing token. 12 total digits, 0 fractional "
    "digits, signed values and no missing token are Observed on the five verified "
    "held grain files in the lead's shell (2026-12-02 profile and 2026-12-05 "
    "measure reading: no empty or non-integer cell, widest whole part 12 digits, 3 "
    "negative values), not publisher statements. global_market_share stays withheld "
    "(decision 0150); part of its held cells are written in exponent form, which "
    "the exact decimal reader refuses."
)
READING_PENDING = (
    "Reading of 2026-12-05 (S2-T25 box 1, L-3905 item 2 step c): source_version 18 is "
    "the version of doi:10.7910/DVN/T4CHWJ whose dataset metadata, read on 2026-12-05 "
    "with the same body SHA-256 as the lead's reading of 2026-11-29, lists the five "
    "grain files with the publisher bytes and MD5 recorded in atlas.yaml; the "
    "dictionaries keep version 12 of doi:10.7910/DVN/3BAL1O. The period 1995 to 2023 "
    "is the publisher's stated time period covered. The held grain files also carry "
    "year 2024 rows (Observed in the lead's shell), beyond that stated coverage, so "
    "year_selection is narrower: year 2024 is excluded coverage, and no later period "
    "is inferred from a filename.",
    MEASURE_PENDING,
    "Row bounds of the seven downloads are lead_counted on 2026-12-04 from the verified "
    "held files (decision 0152 option A item 3), each with its observed SHA-256; they "
    "are not publisher row counts and do not enter the registry row-count bounds.",
)


def test_dataset_pages_are_the_recorded_metadata_readings():
    record = readings()["sources"]["atlas_complexity"]
    pages = {page["id"]: page for page in record["pages"]}
    for page_id, (url, body, sentences) in DATASET_PAGES.items():
        assert pages[page_id] == {
            "id": page_id,
            "url": url,
            "read_on": "2026-12-05",
            "status": 200,
            "complete_body": True,
            "body_sha256": body,
            "reading": "read",
            "sentences": sentences,
        }
    assert pages["atlas_hs92_dictionary"]["sentences"][-3:] == list(DICTIONARY_ROWS)


def test_reading_facts_and_pending_lines_are_exact():
    record = readings()["sources"]["atlas_complexity"]
    for key, (value, page, sentence) in READING_FACTS.items():
        assert record["facts"][key] == {
            "confirmed": True,
            "value": value,
            "page": page,
            "sentence": sentence,
        }
    assert tuple(record["pending"][-3:]) == READING_PENDING


def test_configuration_takes_the_reading():
    config = load_config()
    facts = readings()["sources"]["atlas_complexity"]["facts"]
    datasets = {item.pid: item.version for item in config.first_read_datasets}
    assert config.source_version == "18" == datasets["doi:10.7910/DVN/T4CHWJ"]
    assert facts["source_version"]["value"].startswith(config.source_version + ": ")
    assert datasets["doi:10.7910/DVN/3BAL1O"] == "12"
    assert str(config.period_first) == facts["period_first"]["value"] == "1995"
    assert facts["period_last"]["value"].startswith(f"{config.period_last}: ")
    assert config.period_last == 2023 and config.year_selection == "narrower"
    assert config.publisher_mapping == "pending" and config.qatar_key == "QAT"
    for member in config.downloads:
        if member.kind in {"country", "country_product_year"}:
            assert member.columns["country_iso3_code"] == "country_code"
        elif member.kind == "country_partner_product_year":
            assert member.columns["country_iso3_code"] == "reporter_code"
            assert member.columns["partner_iso3_code"] == "partner_code"
    for measure in config.measures:
        assert facts[f"{measure.name}_type"]["value"] == f"{measure.name}: integer"
        assert (measure.total_digits, measure.fractional_digits) == (12, 0)
        assert measure.signed is True and measure.missing == ()
        assert facts[f"{measure.name}_unit"]["sentence"].endswith(measure.unit)
    assert [m.name for m in config.measures] == ["export_value", "import_value"]


def test_lead_counted_bounds_sum_by_grain():
    config = load_config()
    assert config.row_bound_origin == "lead_counted"
    assert config.byte_bound_origin == "source_evidence"
    assert config.grain_rows == {
        "country_product_year": (23_710_553, 23_710_553),
        "country_partner_product_year": (360_268_894, 360_268_894),
    }
    assert config.raw_rows == (383_979_447, 383_979_447)
    first = {item.name: item.observed_sha256 for item in config.first_read_files}
    for download in config.downloads:
        assert download.rows[0] == download.rows[1] > 0
        assert download.rows_counted_on == "2026-12-04"
        assert download.observed_sha256 == first[download.name]
