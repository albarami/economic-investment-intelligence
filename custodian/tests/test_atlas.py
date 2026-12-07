"""Invented Atlas configuration, finished-file grains and refusal plants."""

from copy import deepcopy
from pathlib import Path

import pytest
from custodian.tests.fixtures.atlas.invented import (
    CPP_MEMBERS,
    CPY_MEMBERS,
    configuration,
    parse_contents,
)
from hypothesis import given, settings
from hypothesis import strategies as st

EXPECTED_FIRST_READ_DATASETS = (
    (
        "doi:10.7910/DVN/T4CHWJ",
        "International Trade Data (HS, 92)",
        "18",
        "2026-04-22T16:48:45Z",
        "CC0 1.0",
    ),
    (
        "doi:10.7910/DVN/3BAL1O",
        "Classifications Data",
        "12",
        "2026-05-04T18:04:13Z",
        "CC0 1.0",
    ),
)

EXPECTED_FIRST_READ_FILES = {
    "hs92_country_product_year_6.csv": (
        "doi:10.7910/DVN/T4CHWJ",
        "7adadc40212c20cbacf6604a521b6192a9680f25ce4530f68f019314289d686d",
        "2026-11-29",
        (
            "country_id",
            "country_iso3_code",
            "product_id",
            "product_hs92_code",
            "year",
            "export_value",
            "import_value",
            "global_market_share",
        ),
    ),
    "hs92_country_country_product_year_6_1995_1999.csv": (
        "doi:10.7910/DVN/T4CHWJ",
        "611904c47abc374f1afd8490bead047e264d7f15ed83fc02bc5b05a001438757",
        "2026-11-29",
        (
            "country_id",
            "country_iso3_code",
            "partner_country_id",
            "partner_iso3_code",
            "product_id",
            "product_hs92_code",
            "year",
            "export_value",
            "import_value",
        ),
    ),
    "hs92_country_country_product_year_6_2000_2009.csv": (
        "doi:10.7910/DVN/T4CHWJ",
        "7e8ebb43fa56185f84f54a7595691730de23bcc6ef1d7b36b09c23bd89945740",
        "2026-11-29",
        (
            "country_id",
            "country_iso3_code",
            "partner_country_id",
            "partner_iso3_code",
            "product_id",
            "product_hs92_code",
            "year",
            "export_value",
            "import_value",
        ),
    ),
    "hs92_country_country_product_year_6_2010_2019.csv": (
        "doi:10.7910/DVN/T4CHWJ",
        "f3dcb856b66a7a1818800a3255dea7b30889799f781ee02caad776094a2a21c0",
        "2026-11-29",
        (
            "country_id",
            "country_iso3_code",
            "partner_country_id",
            "partner_iso3_code",
            "product_id",
            "product_hs92_code",
            "year",
            "export_value",
            "import_value",
        ),
    ),
    "hs92_country_country_product_year_6_2020_2024.csv": (
        "doi:10.7910/DVN/T4CHWJ",
        "6c07f4847031b065f57a13c5ef8f97f0eb67e740d7ba1b7b9b42c3db618c66f8",
        "2026-11-29",
        (
            "country_id",
            "country_iso3_code",
            "partner_country_id",
            "partner_iso3_code",
            "product_id",
            "product_hs92_code",
            "year",
            "export_value",
            "import_value",
        ),
    ),
    "hs92_data_dictionary.csv": (
        "doi:10.7910/DVN/T4CHWJ",
        "c8cbf90b676b3f9417d265751dde6f8e8c7f698f56ca521f038e5ebd91a331a1",
        "2026-11-29",
        ("column_name", "data_type", "description", "notes"),
    ),
    "location_country.csv": (
        "doi:10.7910/DVN/3BAL1O",
        "e855d6bd3790234bf66cb20b5de0fec179e58d19623a77d652f9e53ac2216ddc",
        "2026-11-29",
        (
            "country_id",
            "country_iso3_code",
            "country_name",
            "country_name_short",
            "in_rankings",
            "former_country",
        ),
    ),
    "product_hs92.csv": (
        "doi:10.7910/DVN/3BAL1O",
        "2af85a498a13741a5615210a57b0652840e9b3bb7c13a1bc38d876ac49cdf71c",
        "2026-11-29",
        (
            "product_id",
            "product_hs92_code",
            "product_level",
            "product_name",
            "product_name_short",
            "product_parent_id",
            "product_id_hierarchy",
            "show_feasibility",
            "natural_resource",
            "green_product",
        ),
    ),
    "classification_data_dictionary.csv": (
        "doi:10.7910/DVN/3BAL1O",
        "3116dbe1bd202c8d57132174de26e52a454393b0af1a5ca3fcfc2381cc9363b9",
        "2026-11-29",
        ("column_name", "data_type", "description", "notes"),
    ),
}


def _parse(
    tmp_path: Path, cpy: dict[str, str], cpp: dict[str, str], raw: dict[str, object]
):
    return parse_contents(tmp_path, cpy, cpp, raw)


def test_atlas_closed_configuration_refuses_rebuild_and_pending() -> None:
    from eii_custodian.publicdata.atlas.config import AtlasError, Config, load_config

    raw = configuration()
    loaded = Config.from_mapping(raw)
    assert loaded.finished_only is True
    assert loaded.publisher_mapping == "pending"
    pending = load_config()
    assert pending.confirmed is True
    assert pending.access == "visitor"
    assert pending.bound_origin == "lead_counted"
    assert pending.source_version == "18"
    assert pending.raw_rows == (383_979_447, 383_979_447)
    assert (
        tuple(
            (d.pid, d.title, d.version, d.release_time, d.licence_words)
            for d in pending.first_read_datasets
        )
        == EXPECTED_FIRST_READ_DATASETS
    )
    assert {
        f.name: (f.dataset, f.observed_sha256, f.retrieved_on, f.observed_header)
        for f in pending.first_read_files
    } == EXPECTED_FIRST_READ_FILES
    assert pending.page == "https://atlas.hks.harvard.edu/data-downloads/"
    assert pending.page_sha256 == (
        "c880b9e92765c8d5fe42c776da6fe29a2ba6b840ffa5df78e660f60c84fb2b5b"
    )
    assert pending.reviewed_urls == (
        pending.page,
        "https://atlas.hks.harvard.edu/data-downloads",
        "https://dataverse.harvard.edu/dataverse/atlas",
        "https://dataverse.harvard.edu/api/dataverses/atlas/contents",
        "https://dataverse.harvard.edu/api/access/datafile/13685113",
        "https://dataverse.harvard.edu/api/access/datafile/13685115",
        "https://dataverse.harvard.edu/api/access/datafile/13685106",
        "https://dataverse.harvard.edu/api/access/datafile/13685108",
        "https://dataverse.harvard.edu/api/access/datafile/13685120",
        "https://dataverse.harvard.edu/api/access/datafile/13685118",
        "https://dataverse.harvard.edu/api/access/datafile/13809180",
        "https://dataverse.harvard.edu/api/access/datafile/13438093",
        "https://dataverse.harvard.edu/api/access/datafile/13438091",
    )
    assert pending.licence_words == "CC0 1.0"
    assert "no registration, no key, no paid tier" in pending.evidence
    assert "guestbook" in pending.evidence
    assert "2026-11-21" in pending.attribution
    assert pending.year_selection == "narrower"
    assert (pending.period_first, pending.period_last) == (1995, 2023)
    assert all(item.url in pending.reviewed_urls for item in pending.downloads)
    assert {item.kind for item in pending.downloads} == {
        "country_product_year",
        "country_partner_product_year",
        "country",
        "product",
    }
    for key in ("finished_only", "downloads", "measures"):
        broken = deepcopy(raw)
        del broken[key]
        with pytest.raises(AtlasError, match="configuration_fields"):
            Config.from_mapping(broken)
    with pytest.raises(AtlasError, match="rebuild_refused"):
        Config.from_mapping({**raw, "finished_only": False})
    with pytest.raises(AtlasError, match="rebuild_refused"):
        changed = deepcopy(raw)
        changed["downloads"][0]["kind"] = "rebuild"
        Config.from_mapping(changed)
    with pytest.raises(AtlasError, match="configuration_fields"):
        Config.from_mapping({**raw, "concordance": "invented"})
    with pytest.raises(AtlasError, match="bounds_unconfirmed"):
        Config.from_mapping({**raw, "row_bound_origin": "pending"})


def test_atlas_selection_decimals_and_excluded_rows(tmp_path: Path) -> None:
    from eii_custodian.publicdata.atlas.config import AtlasError
    from eii_custodian.publicdata.fetch.decimals import DecimalRefusal, exact_decimal

    parsed = _parse(
        tmp_path / "ok", dict(CPY_MEMBERS), dict(CPP_MEMBERS), configuration()
    )
    assert parsed["selected"] == 3
    assert parsed["excluded"] == 2
    assert parsed["finished_only"] is True
    assert parsed["hs_detail"] == "configured revision only; no concordance inferred"
    for text in ("-123456.654321", "123456.654321", "0", "0.000000"):
        assert (
            exact_decimal(text, total_digits=12, fractional_digits=6, signed=True)
            == text
        )
    with pytest.raises(DecimalRefusal, match="decimal_fractional_digits"):
        exact_decimal("1.1234567", total_digits=12, fractional_digits=6, signed=True)
    with pytest.raises(DecimalRefusal, match="decimal_total_digits"):
        exact_decimal(
            "1234567.654321", total_digits=12, fractional_digits=6, signed=True
        )
    with pytest.raises(DecimalRefusal, match="decimal_format"):
        exact_decimal(1.25, total_digits=12, fractional_digits=6, signed=True)
    members = dict(CPY_MEMBERS)
    members["invented-cpy.csv"] = members["invented-cpy.csv"].replace("00A", "00Z")
    with pytest.raises(AtlasError, match="country_key"):
        _parse(tmp_path / "bad-row", members, dict(CPP_MEMBERS), configuration())
    other = dict(CPY_MEMBERS)
    other["invented-cpy.csv"] = other["invented-cpy.csv"].replace(
        "invented-HS-A", "invented-HS-B"
    )
    with pytest.raises(AtlasError, match="revision"):
        _parse(tmp_path / "revision", other, dict(CPP_MEMBERS), configuration())


def test_atlas_rejects_a_third_grain(tmp_path: Path) -> None:
    from eii_custodian.publicdata.atlas.config import AtlasError, Config
    from eii_custodian.publicdata.atlas.parse import parse_files

    raw = configuration()
    with pytest.raises(AtlasError, match="finished_grain"):
        parse_files(
            {"country_product_year": tmp_path / "missing.csv"},
            Config.from_mapping(raw),
            tmp_path / "out",
        )


def test_atlas_documented_contract_and_product_boundary() -> None:
    from dataclasses import fields

    from custodian.tests.repository_root import repository_root

    from eii_custodian.publicdata.atlas.contracts import (
        Country,
        CountryProduct,
        Product,
    )

    root = repository_root(Path(__file__))
    section = (
        (root / "docs/03_DATA_CONTRACTS.md")
        .read_text()
        .split("#### Gravity and Atlas columns and source chain (S2-T25)")[1]
        .split("## 8.")[0]
    )
    for cls in (CountryProduct, Country, Product):
        assert all(f"`{field.name}`" in section for field in fields(cls))
    assert "total_digits: 12" in section
    sources = "\n".join(
        path.read_text()
        for path in (root / "custodian/src/eii_custodian/publicdata/atlas").glob("*.py")
    )
    assert "eii_product" not in sources


def _record_configuration():
    raw = configuration()
    raw["first_read_datasets"] = [
        {
            "pid": "doi:10.0000/INVENTED-A",
            "title": "Invented dataset",
            "version": "1",
            "release_time": "2091-01-01T00:00:00Z",
            "licence_words": "Invented licence",
        }
    ]
    raw["first_read_files"] += [
        {
            "name": "invented.csv",
            "role": "data_dictionary",
            "grain": "country_product_year",
            "url": "https://www.data.gov.qa/invented.csv",
            "bytes": 1,
            "md5": "a" * 32,
            "dataset": "doi:10.0000/INVENTED-A",
            "observed_sha256": "a" * 64,
            "retrieved_on": "2091-01-01",
            "observed_header": ["invented_column"],
        }
    ]
    return raw


def _refuse_record(group, key, value, reason):
    from eii_custodian.publicdata.atlas.config import AtlasError, Config

    raw = _record_configuration()
    Config.from_mapping(raw)
    raw[group][-1 if group == "first_read_files" else 0][key] = value
    with pytest.raises(AtlasError, match=f"^{reason}$"):
        Config.from_mapping(raw)


@pytest.mark.parametrize(
    "value",
    [
        "invented",
        "",
        "doi:10.0000/",
        "doi:10.0000/INVENTED//A",
        "doi:10.0000/INVENTED-A/",
    ],
)
def test_dataset_identifier(value):
    _refuse_record("first_read_datasets", "pid", value, "dataset_identifier")


def test_dataset_identifier_segments():
    from eii_custodian.publicdata.atlas.config import Config

    raw = _record_configuration()
    pid = "doi:10.0000/INVENTED/A"
    raw["first_read_datasets"][0]["pid"] = pid
    for item in raw["first_read_files"]:
        item["dataset"] = pid
    loaded = Config.from_mapping(raw)
    assert loaded.first_read_datasets[0].pid == pid


def test_dataset_identifier_duplicate():
    from eii_custodian.publicdata.atlas.config import AtlasError, Config

    raw = _record_configuration()
    raw["first_read_datasets"].append(dict(raw["first_read_datasets"][0]))
    with pytest.raises(AtlasError, match=r"^dataset_identifier$"):
        Config.from_mapping(raw)


def test_dataset_list_type():
    from eii_custodian.publicdata.atlas.config import AtlasError, Config

    raw = _record_configuration()
    Config.from_mapping(raw)
    raw["first_read_datasets"] = "not-a-list"
    with pytest.raises(AtlasError, match=r"^configuration_type$"):
        Config.from_mapping(raw)


@pytest.mark.parametrize("value", ["18.None", "0", "", "18.0", 18, None])
def test_dataset_version(value):
    _refuse_record("first_read_datasets", "version", value, "dataset_version")


@pytest.mark.parametrize(
    "value", ["2091-02-30T00:00:00Z", "2091-01-01", "2091-01-01T24:00:00Z", None]
)
def test_dataset_release(value):
    _refuse_record("first_read_datasets", "release_time", value, "dataset_release")


@pytest.mark.parametrize("key", ["title", "licence_words"])
@pytest.mark.parametrize("value", ["", " ", None])
def test_dataset_record(key, value):
    _refuse_record("first_read_datasets", key, value, "dataset_record")


def test_file_dataset():
    _refuse_record(
        "first_read_files", "dataset", "doi:10.0000/INVENTED-B", "file_dataset"
    )


@pytest.mark.parametrize("value", ["A" * 64, "", "a" * 63, None])
def test_file_checksum(value):
    _refuse_record("first_read_files", "observed_sha256", value, "file_checksum")


@pytest.mark.parametrize("value", ["2026-02-30", "2091-1-01", "", None])
def test_file_date(value):
    _refuse_record("first_read_files", "retrieved_on", value, "file_date")


@pytest.mark.parametrize(
    "value", [[], [""], [" "], ["invented", "invented"], "invented", [None]]
)
def test_file_header(value):
    _refuse_record("first_read_files", "observed_header", value, "file_header")


@given(st.dates().filter(lambda value: value.year >= 1000))
def test_record_dates_preserve_observations(day):
    from eii_custodian.publicdata.atlas.config import Config

    raw = _record_configuration()
    stamp = day.isoformat()
    raw["first_read_files"][-1]["retrieved_on"] = stamp
    raw["first_read_datasets"][0]["release_time"] = stamp + "T00:00:00Z"
    loaded = Config.from_mapping(raw)
    assert loaded.first_read_files[-1].retrieved_on == stamp
    assert loaded.first_read_datasets[0].release_time == stamp + "T00:00:00Z"


def _source_measures():
    """Distinct invented source columns, including a country-only measure."""
    raw = configuration()
    prototype = raw["measures"][0]
    names = ("export_value", "import_value", "global_market_share")
    raw["measures"] = [
        {**prototype, "name": name, "unit": "invented-" + name} for name in names
    ]
    contents = [dict(CPY_MEMBERS), dict(CPP_MEMBERS)]
    for index, content in enumerate(contents):
        member = raw["downloads"][index]
        eligible = names if index == 0 else names[:2]
        old = member["header"][-1]
        member["header"][-1:] = eligible
        del member["columns"][old]
        member["columns"].update({name: name for name in eligible})
        name = "invented-cpy.csv" if index == 0 else "invented-cpp.csv"
        lines = content[name].splitlines()
        lines[0] = ",".join(member["header"])
        for offset in range(1, len(lines)):
            fields = lines[offset].split(",")
            fields[-1:] = ["12.340", "56.780", "0.125"][: len(eligible)]
            lines[offset] = ",".join(fields)
        content[name] = "\n".join(lines) + "\n"
    for member in raw["downloads"][2:5]:
        member["columns"] = dict(raw["downloads"][1]["columns"])
        member["header"] = list(raw["downloads"][1]["header"])
    return raw, contents


def _measure_rows(tmp_path, raw, contents):
    import json

    parsed = _parse(tmp_path, *contents, raw)
    rows = [
        [
            json.loads(line)
            for line in (tmp_path / "out" / (table + ".jsonl")).read_text().splitlines()
        ]
        for table in (
            "pub_atlas_country_product_year",
            "pub_atlas_country_partner_product_year",
        )
    ]
    return parsed, rows


def test_source_measure_rows(tmp_path):
    raw, contents = _source_measures()
    parsed, rows = _measure_rows(tmp_path, raw, contents)
    assert [len(group) for group in rows] == [3, 4]
    expected = {
        "export_value": "12.340",
        "import_value": "56.780",
        "global_market_share": "0.125",
    }
    for group in rows:
        for row in group:
            key = row["measure_key"]
            assert row["finished_measure"] == expected[key]
            assert row["measure_unit"] == "invented-" + key
            assert row["measure_status"] == "present"
    assert {row["measure_key"] for row in rows[0]} == set(expected)
    assert parsed["raw"] == 5
    assert parsed["selected"] == 3
    for table, group in zip(
        ("pub_atlas_country_product_year", "pub_atlas_country_partner_product_year"),
        rows,
        strict=True,
    ):
        assert parsed["outputs"][table]["rows"] == len(group)


def test_source_measure_partner_scope(tmp_path):
    raw, contents = _source_measures()
    assert "global_market_share" not in contents[1]["invented-cpp.csv"]
    _, rows = _measure_rows(tmp_path, raw, contents)
    assert {row["measure_key"] for row in rows[1]} == {"export_value", "import_value"}


@pytest.mark.parametrize("unit", ["", " ", None])
def test_source_measure_unit_refused(tmp_path, unit):
    from eii_custodian.publicdata.atlas.config import AtlasError, Config

    raw = configuration()
    raw["measures"][0]["unit"] = unit
    with pytest.raises(AtlasError, match=r"^measure_unit$"):
        Config.from_mapping(raw)
    assert not list(tmp_path.iterdir())


def test_source_measure_missing_unit_refused():
    from eii_custodian.publicdata.atlas.config import AtlasError, Config

    raw = configuration()
    del raw["measures"][0]["unit"]
    with pytest.raises(AtlasError, match=r"^measure_unit$"):
        Config.from_mapping(raw)


def test_source_measure_unknown_refused():
    from eii_custodian.publicdata.atlas.config import AtlasError, Config

    raw = configuration()
    raw["measures"][0]["name"] = "trade_balance"
    with pytest.raises(AtlasError, match=r"^measure_fields$"):
        Config.from_mapping(raw)


def test_source_measure_duplicate_refused():
    from eii_custodian.publicdata.atlas.config import AtlasError, Config

    raw = configuration()
    raw["measures"].append(dict(raw["measures"][0]))
    with pytest.raises(AtlasError, match=r"^measure_duplicate$"):
        Config.from_mapping(raw)


def test_source_measure_empty_refused():
    from eii_custodian.publicdata.atlas.config import AtlasError, Config

    raw = configuration()
    raw["measures"] = []
    with pytest.raises(AtlasError, match=r"^measure_fields$"):
        Config.from_mapping(raw)


@pytest.mark.parametrize("grain", [0, 1])
def test_source_measure_header_refused(tmp_path, grain):
    from eii_custodian.publicdata.atlas.config import AtlasError

    raw, contents = _source_measures()
    name = "invented-cpy.csv" if grain == 0 else "invented-cpp.csv"
    contents[grain][name] = contents[grain][name].replace("import_value", "absent")
    with pytest.raises(AtlasError, match=r"^header$"):
        _parse(tmp_path, *contents, raw)


def test_source_measure_missing_independent(tmp_path):
    raw, contents = _source_measures()
    contents[0]["invented-cpy.csv"] = contents[0]["invented-cpy.csv"].replace(
        "12.340", "NA", 1
    )
    _, rows = _measure_rows(tmp_path, raw, contents)
    by_key = {row["measure_key"]: row for row in rows[0]}
    assert by_key["export_value"]["finished_measure"] is None
    assert by_key["export_value"]["measure_status"] == "source_missing"
    for key in ("import_value", "global_market_share"):
        assert by_key[key]["measure_status"] == "present"
        assert (
            by_key[key]["finished_measure"]
            == {"import_value": "56.780", "global_market_share": "0.125"}[key]
        )


def test_source_measure_pending_still_empty():
    from eii_custodian.publicdata.atlas.config import Measure, load_config

    pending = load_config()
    assert pending.confirmed is True
    assert pending.measures == tuple(
        Measure(name, 12, 0, True, (), "current USD")
        for name in ("export_value", "import_value")
    )
    assert pending.publisher_mapping == "pending"


@pytest.mark.parametrize(
    "token",
    ["trade_balance", "export_values", "preimport_value", "global_market_share_extra"],
)
def test_source_measure_tokens_are_exact(token):
    from eii_custodian.publicdata.atlas.config import AtlasError, Config

    raw = configuration()
    raw["measures"][0]["name"] = token
    with pytest.raises(AtlasError, match=r"^measure_fields$"):
        Config.from_mapping(raw)


@pytest.mark.parametrize("grain", [0, 1])
def test_source_measure_configured_header_required(grain):
    from eii_custodian.publicdata.atlas.config import AtlasError, Config

    raw, _ = _source_measures()
    member = raw["downloads"][grain]
    member["header"].remove("import_value")
    del member["columns"]["import_value"]
    with pytest.raises(AtlasError, match=r"^member_schema$"):
        Config.from_mapping(raw)


@pytest.mark.parametrize(
    "name", ["export_value", "import_value", "global_market_share"]
)
def test_source_measure_uses_own_decimal_limits(tmp_path, name):
    from eii_custodian.publicdata.atlas.config import AtlasError

    raw, contents = _source_measures()
    measure = next(item for item in raw["measures"] if item["name"] == name)
    measure["fractional_digits"] = 2
    with pytest.raises(AtlasError, match=r"^decimal_fractional_digits$"):
        _parse(tmp_path, *contents, raw)


@settings(deadline=None)
@given(st.permutations(("12.340", "56.780", "0.125")))
def test_source_measure_column_binding_property(values):
    from tempfile import TemporaryDirectory

    raw, contents = _source_measures()
    original = ("12.340", "56.780", "0.125")
    for content in contents:
        for name in ("invented-cpy.csv", "invented-cpp.csv"):
            if name in content:
                lines = content[name].splitlines()
                for index in range(1, len(lines)):
                    fields = lines[index].split(",")
                    fields = [
                        values[original.index(v)] if v in original else v
                        for v in fields
                    ]
                    lines[index] = ",".join(fields)
                content[name] = "\n".join(lines) + "\n"
    with TemporaryDirectory() as temporary:
        _, rows = _measure_rows(Path(temporary), raw, contents)
        expected = dict(zip((m["name"] for m in raw["measures"]), values, strict=True))
        for group in rows:
            for row in group:
                assert row["finished_measure"] == expected[row["measure_key"]]
                assert row["measure_unit"] == "invented-" + row["measure_key"]
                assert row["measure_status"] == "present"


@pytest.mark.parametrize("mode", ["alias", "swap"])
def test_source_measure_columns_cannot_be_substituted(mode):
    from eii_custodian.publicdata.atlas.config import AtlasError, Config

    raw, _ = _source_measures()
    member = raw["downloads"][0]
    if mode == "alias":
        member["header"][member["header"].index("export_value")] = "alias"
        member["columns"]["alias"] = member["columns"].pop("export_value")
    else:
        member["columns"]["export_value"] = "import_value"
        member["columns"]["import_value"] = "export_value"
    with pytest.raises(AtlasError, match=r"^member_schema$"):
        Config.from_mapping(raw)
