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
    assert load_config().confirmed is False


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
    assert load_config().confirmed is False
    assert load_config().qatar_key == ""
    assert (
        "The publisher's country dictionary gives one Qatar row; its country_id and "
        "country_iso3_code are the Qatar country key. Rows, members, version selections, "
        "digits, exact byte bounds and the native finished-measure schema remain "
        "unverified, and activation stays off."
    ) in record["pending"]
    assert PENDING in record["pending"]
