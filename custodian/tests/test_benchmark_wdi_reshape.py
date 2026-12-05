"""WDI wide-export reshape: behaviour on invented fixtures, and the first-read record."""

import copy
import csv
import decimal
import hashlib
import io
import json
import zipfile
from dataclasses import asdict, replace
from pathlib import Path

import pytest
import yaml
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.publicdata.benchmarks.config import Policy, load_policies
from eii_custodian.publicdata.benchmarks.contracts import STATUSES, read_selected
from eii_custodian.publicdata.benchmarks.parse import parse, parse_with_coverage

ROOT = Path(__file__).resolve().parents[2]
POLICY_PATH = ROOT / "custodian" / "publicdata" / "benchmarks.yaml"
READINGS_PATH = (
    ROOT / "custodian" / "publicdata" / "review" / "trade_publisher_readings.yaml"
)
REGISTRY_PATH = ROOT / "custodian" / "publicdata" / "sources.yaml"
RECEIPT = "a" * 64
PAGE = "https://example.test/invented-page"
DATA_URL = "https://example.test/invented-data"
PAGE_HASH = hashlib.sha256(b"invented-page").hexdigest()
CODES = ("NY.GDP.MKTP.CD", "NY.GDP.PCAP.CD", "IC.BUS.NDNS.ZS")
UNITS = ("current US$", "Share (proportion) [SHARE]")
YEARS = tuple(str(year) for year in range(1960, 2026))
COUNTRIES = ("QAT", "XAA", "XBB")
OTHER_CODE = "ZZ.NOT.SELECTED"
TERMS = (
    "Unless specifically labeled otherwise, these Datasets are provided to you "
    "under a Creative Commons Attribution 4.0 International License (CC BY 4.0), "
    "with the additional terms below."
)
BOUND_ORIGIN = (
    "The export file WDI_CSV_2026_11_11.zip, SHA-256 "
    "dba33648d6f453a635b076a62b91db5939f5e640c8dcfeabd094219210533100, "
    "read on 2026-12-04, has a byte size equal to the catalog's distribution "
    "size; the member and record counts are observations of that read because "
    "the publisher states none (gap G4), and the raw rows are records times "
    "the 66 year columns."
)
COMMENTS = (
    "The publisher's release note names the release of November 11, 2026; the "
    'catalog shows version 132, "Metadata last updated on Nov 18, 2026" and a '
    'CSV row "Last Updated: Nov 16, 2026"; these are recorded, not reconciled.',
    "Observed in the 2026-12-04 export, not stated by the publisher; fixed-point "
    "cells reach 21 digits, 20 after the point; the exact fixed-point form of "
    "exponent cells reaches 34 digits, 33 after the point; negative cells occur.",
    "A lead ASSUMPTION; the publisher classifies the dataset Public and gives "
    "access free of charge, and no publisher sentence read says that no sign-in "
    "is needed.",
    "The licence is CC BY 4.0 with the publisher's additional mandatory dispute "
    "terms (non-binding mediation, then arbitration under UNCITRAL rules).",
)
BASE_PENDING = (
    "Qatar country page returned HTTP 403. Country key, selected indicators/history, "
    "status boundaries, units and native schema remain unverified.",
    "Catalog metadata version does not establish selected data vintage, raw row "
    "counts or download byte bounds.",
    "2026-12-04: the export address and byte ceiling are the data catalog's own "
    "distribution record of WDI_CSV_2026_11_11.zip; that address was not requested, "
    "so its redirect behaviour is unread and every redirect stays refused. As a lead "
    "observation only, databank.worldbank.org/data/download/WDI_CSV.zip answered HEAD "
    "with 301 to databankfiles.worldbank.org, which answered HEAD 200 with "
    "content-length 282495540 and last-modified Mon, 16 Nov 2026 01:08:49 GMT; the "
    "catalog's lower-case WDI_csv.zip link answered 404 after the same redirect. "
    "Neither host is admitted.",
    "2026-12-04: the catalog API answered HTTP 429 three times. The file was not "
    "downloaded: its native columns, raw row counts and the Qatar series inside it "
    "remain unread.",
)
NEW_READINGS = (
    "2026-12-04 (UTC), lead-shell first read of the export address above, not a "
    "build-public receipt: HEAD and GET, each with redirects off, answered HTTP 200 "
    "with no Location header, so no redirect host exists; content-length 282495540 "
    "equals the recorded ceiling; the file read from 22:57:56Z to 23:00:30Z has "
    "SHA-256 dba33648d6f453a635b076a62b91db5939f5e640c8dcfeabd094219210533100. Every "
    "redirect stays refused.",
    "2026-12-04 (UTC), same read: the zip holds six UTF-8 CSV members, each starting "
    "with a byte-order mark: WDICSV.csv (70 columns: Country Name, Country Code, "
    "Indicator Name, Indicator Code and one column per year 1960 to 2025; 398468 "
    "records), WDISeries.csv (20 columns, 1498 records), WDICountry.csv (31 columns, "
    "265 records), WDIcountry-series.csv (3 columns, 7940 records), WDIfootnote.csv "
    "(4 columns, 850060 records) and WDIseries-time.csv (3 columns, 146 records). "
    "The counts are this read's observations; the publisher states no row count.",
    "2026-12-04 (UTC), same read, Qatar (QAT): NY.GDP.MKTP.CD and NY.GDP.PCAP.CD have "
    "values for 56 years, 1970 to 2025; IC.BUS.NDNS.ZS has values for 13 years, 2006 "
    "to 2018. Every year column precedes the file's own date, and the file carries "
    "no per-value historical, estimate or forecast status, so these values stay "
    "unclassified. WDISeries.csv states License Type CC BY-4.0 for all three. "
    "IC.BUS.NDNS.ZS is named per 1,000 people ages 15-64 while its Unit of measure "
    "reads Share (proportion) [SHARE]; both are kept in the publisher's words, and "
    "no unit is chosen or converted.",
    "2026-12-04 (UTC), field gaps of the same read, each a field the publisher does "
    "not publish there, with nothing invented in its place: G1 per-value status "
    "(historical, estimate or forecast); G2 a data-version stamp inside the export; "
    "G3 a publisher checksum of the export; G4 row counts; G5 the former start-up "
    "time, procedures and cost series (absent from this release); G6 a B-READY "
    "Business Entry value for Qatar (none in this release); G7 robots rules of the "
    "export host (HTTP 401); G8 an access-tier statement (not read; the export "
    "answered an anonymous request).",
    "2026-12-05 (Qatar, UTC+3), lead-shell confirmation read, not a build-public "
    "receipt (K1): the dataset page "
    "https://datacatalog.worldbank.org/search/dataset/0037712/world-development-indicators "
    "answered HTTP 200 four times between 02:28 and 02:31 with four different body "
    "SHA-256 (cefacf2d52075cc01b6f5a9954d7abbaa1f380f096aaab7084eb7b787490b284, "
    "2e484ec1f7237fb922538621da23778b78f2c32ccc786aca769bb4ca19d687d5, "
    "9179eeaccaf7101ff6e7d7a7313967493d3eeb712da2538bfec20f254880ea4a, "
    "8656a5740ba674249c588085e9241b788e08f3245988ccb9f3d80353c58b75b1); its host is "
    "not on the fetch allow-list. The registry landing address "
    "https://data.worldbank.org/ answered HTTP 403 with a browser challenge (body "
    "SHA-256 6a9b478e479d7cbd14d025f1dc9f1cd917572078b52ae9d2347ba3c9fc01a2f0). No "
    "dataset page is recorded; K1 stays a gap.",
    "2026-12-05 (Qatar, UTC+3), lead-shell measurement of the export read on "
    "2026-12-04, its SHA-256 recomputed and equal (K2): every year cell of "
    "WDICSV.csv is empty or an ASCII decimal with an optional leading minus, and "
    "some cells are written in exponent form (a mantissa, E, a sign and two "
    "exponent digits). Observed, not stated by the publisher: fixed-point cells "
    "reach 21 digits, 20 after the point; the exact fixed-point form of the "
    "exponent cells reaches 34 digits, 33 after the point. The publisher states no "
    "precision or number format for the export.",
    "2026-12-05 (Qatar, UTC+3), same confirmation read (K3): the release note "
    "https://datatopics.worldbank.org/world-development-indicators/release-note/nov-2026.html, "
    "two reads with the same body SHA-256 "
    "c1fdaf1f8c94f15433a249b18ed4afc8b1fbfd03319b969a163ab40c048eb90b, is titled "
    '"WDI Update: November 2026" and says "On November 11, 2026, the World '
    'Development Indicators (WDI) database was updated". The catalog page shows '
    '"Version : 132 (Latest)" and "Metadata last updated on Nov 18, 2026", and its '
    'CSV row "Last Updated: Nov 16, 2026". The export carries no version stamp (G2). '
    "These dates are recorded, not reconciled; the policy's source_version is the "
    "release-note label.",
    "2026-12-05 (Qatar, UTC+3), same confirmation read (K4): the catalog page states "
    '"This dataset is classified as Public under the Access to Information '
    "Classification Policy. Users inside and outside the Bank can access this "
    'dataset."; the terms page '
    "https://www.worldbank.org/ext/en/legal/terms-conditions/datasets (body SHA-256 "
    "59bab5d8c2577d27d52c8a8b96707ad0b510ddc1fbb84916937e22e130d4d008) states "
    '"The World Bank provides you with access to the Datasets free of charge '
    'subject to the terms of this agreement". No publisher sentence read says that '
    "no sign-in is needed; the policy's access visitor is the lead's ASSUMPTION "
    "from these words.",
    "2026-12-05 (Qatar, UTC+3), same confirmation read (K5): the terms page above "
    "gives CC BY 4.0 with additional mandatory dispute terms (non-binding mediation, "
    "then arbitration under UNCITRAL rules) and the attribution form "
    '"You agree to provide attribution to The World Bank and its data providers in '
    'the following format: The World Bank: Dataset name: Data source (if known)."; '
    "the licence page https://datacatalog.worldbank.org/public-licenses (body "
    "SHA-256 f7106582fe705d8ea31c2bd7ef726636942b870104a88d882563b16bcece3910) "
    "gives the same licence and dispute terms. The terms body hash differs from the "
    "2026-11-20 reading, and the recorded licence sentence is present verbatim.",
)
SERIES_TEXT = {
    "NY.GDP.MKTP.CD": (
        "GDP (current US$)",
        "current US$",
        "Annual",
        "CC BY-4.0",
    ),
    "NY.GDP.PCAP.CD": (
        "GDP per capita (current US$)",
        "current US$",
        "Annual",
        "CC BY-4.0",
    ),
    "IC.BUS.NDNS.ZS": (
        "New business density (new registrations per 1,000 people ages 15-64)",
        "Share (proportion) [SHARE]",
        "Annual",
        "CC BY-4.0",
    ),
    OTHER_CODE: ("Invented series", "invented-unit", "Annual", "CC BY-4.0"),
}
COUNTRY_COLUMNS = (
    "Country Code",
    "Short Name",
    "Table Name",
    "Long Name",
    "2-alpha code",
    "Currency Unit",
    "Special Notes",
    "Region",
    "Income Group",
    "WB-2 code",
    "National accounts base year",
    "National accounts reference year",
    "SNA price valuation",
    "Lending category",
    "Other groups",
    "System of National Accounts",
    "Alternative conversion factor",
    "PPP survey year",
    "Balance of Payments Manual in use",
    "External debt Reporting status",
    "System of trade",
    "Government Accounting concept",
    "IMF data dissemination standard",
    "Latest population census",
    "Latest household survey",
    "Source of most recent Income and expenditure data",
    "Vital registration complete",
    "Latest agricultural census",
    "Latest industrial data",
    "Latest trade data",
    "Latest water withdrawal data",
)
SERIES_COLUMNS = (
    "Series Code",
    "Topic",
    "Indicator Name",
    "Short definition",
    "Long definition",
    "Unit of measure",
    "Periodicity",
    "Base Period",
    "Other notes",
    "Aggregation method",
    "Limitations and exceptions",
    "Notes from original source",
    "General comments",
    "Source",
    "Statistical concept and methodology",
    "Development relevance",
    "Related source links",
    "Other web links",
    "Related indicators",
    "License Type",
)


def committed():
    data = yaml.safe_load(POLICY_PATH.read_text(encoding="utf-8"))
    return data["wb_wdi"]


def complete(mapping):
    done = copy.deepcopy(mapping)
    done["confirmed"] = True
    done["page"] = PAGE
    done["page_sha256"] = PAGE_HASH
    done["url"] = DATA_URL
    done["reviewed_urls"] = [PAGE, DATA_URL]
    return done


def headers_of(mapping):
    return {name: tuple(columns) for name, columns in mapping["member_columns"]}


def csv_bytes(header, rows, *, bom):
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    raw = buffer.getvalue().encode("utf-8")
    return (b"\xef\xbb\xbf" + raw) if bom else raw


def default_rows(mapping, cell):
    headers = headers_of(mapping)
    data_header = headers["WDICSV.csv"]
    series_header = headers["WDISeries.csv"]
    country_header = headers["WDICountry.csv"]
    rows = {name: [] for name in headers}
    for country in COUNTRIES:
        for code in (*CODES, OTHER_CODE):
            values = [cell(country, code, year) for year in YEARS]
            record = [""] * len(data_header)
            record[data_header.index("Country Name")] = country
            record[data_header.index("Country Code")] = country
            record[data_header.index("Indicator Name")] = code
            record[data_header.index("Indicator Code")] = code
            for year, text in zip(YEARS, values, strict=True):
                record[data_header.index(year)] = text
            rows["WDICSV.csv"].append(record)
    for code in (*CODES, OTHER_CODE):
        label, unit, periodicity, licence = SERIES_TEXT[code]
        blank = [""] * len(series_header)
        blank[series_header.index("Series Code")] = code
        blank[series_header.index("Indicator Name")] = label
        blank[series_header.index("Unit of measure")] = unit
        blank[series_header.index("Periodicity")] = periodicity
        blank[series_header.index("License Type")] = licence
        rows["WDISeries.csv"].append(blank)
    country_row = ["X"] * len(country_header)
    country_row[country_header.index("Country Code")] = "XAA"
    rows["WDICountry.csv"].append(country_row)
    rows["WDIcountry-series.csv"].append(["XAA", OTHER_CODE, "other-country note"])
    rows["WDIfootnote.csv"].append(["XAA", CODES[0], "1960", "other-country note"])
    rows["WDIseries-time.csv"].append([OTHER_CODE, "1960", "other-code note"])
    assert [len(row) for row in rows["WDICSV.csv"]] == [len(data_header)] * 12
    return rows


def scenario(rows, mapping=None, *, selected_count=None, **pack_changes):
    mapping = committed() if mapping is None else mapping
    body, payload = pack(mapping, rows, **pack_changes)
    policy, body = fit(mapping, body, payload, rows, selected_count=selected_count)
    return policy, body, payload


def pack(mapping, rows, *, skip_bom=(), extra_bom=(), file_headers=None):
    headers = headers_of(mapping)
    if file_headers:
        headers = {**headers, **file_headers}
    payload = {}
    for name, header in headers.items():
        raw = csv_bytes(header, rows[name], bom=name not in skip_bom)
        if name in extra_bom:
            raw = b"\xef\xbb\xbf" + raw
        payload[name] = raw
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, raw in payload.items():
            archive.writestr(name, raw)
    return buffer.getvalue(), payload


def fit(mapping, body, payload, rows, *, confirmed=True, selected_count=None):
    done = complete(mapping) if confirmed else copy.deepcopy(mapping)
    data_rows = rows["WDICSV.csv"]
    code_at = headers_of(mapping)["WDICSV.csv"].index("Indicator Code")
    country_at = headers_of(mapping)["WDICSV.csv"].index("Country Code")
    if selected_count is None:
        selected = sum(
            row[country_at] == "QAT" and row[code_at] in CODES for row in data_rows
        )
    else:
        selected = selected_count
    periods = len(done["period_columns"])
    done["bytes"] = [len(body), len(body)]
    done["raw_rows"] = [len(data_rows) * periods, len(data_rows) * periods]
    done["selected_rows"] = [selected * periods, selected * periods]
    members = []
    for name, _low, _high, _row_low, _row_high in done["members"]:
        count = len(rows[name])
        size = len(payload[name])
        members.append([name, size, size, count, count])
    done["members"] = members
    return Policy.from_mapping(done), body


def built(cell=None, **pack_changes):
    mapping = committed()
    chosen = cell or (lambda _country, _code, _year: "1.00")
    rows = default_rows(mapping, chosen)
    body, payload = pack(mapping, rows, **pack_changes)
    policy, body = fit(mapping, body, payload, rows)
    return policy, body, payload, rows


def set_cell(rows, country, code, year, text):
    header = headers_of(committed())["WDICSV.csv"]
    country_at = header.index("Country Code")
    code_at = header.index("Indicator Code")
    year_at = header.index(year)
    for row in rows["WDICSV.csv"]:
        if row[country_at] == country and row[code_at] == code:
            row[year_at] = text
            return
    raise AssertionError("cell not found")


def parse_rows(policy, body):
    return parse(body, policy, RECEIPT)


def refuses(policy, body, reason):
    with pytest.raises(ValueError, match=rf"^{reason}$"):
        parse_rows(policy, body)


def opened(policy, body, receipt=RECEIPT):
    parsed = parse_with_coverage(body, policy, receipt)
    return parsed.rows, parsed.coverage


def test_reshape_turns_year_columns_into_period_rows():
    def cell(country, code, year):
        if (country, code, year) == ("QAT", CODES[0], "1960"):
            return "1234.5600"
        if (country, code, year) == ("QAT", CODES[0], "1961"):
            return "-0.50"
        return "1.00"

    policy, body, _payload, _rows = built(cell)
    rows = parse_rows(policy, body)
    assert len(rows) == 198
    keys = [(row.indicator_code, row.period) for row in rows]
    assert len(set(keys)) == 198
    assert keys == [(code, year) for code in CODES for year in YEARS]
    by_key = {(row.indicator_code, row.period): row for row in rows}
    assert by_key[(CODES[0], "1960")].unclassified_value == "1234.5600"
    assert by_key[(CODES[0], "1961")].unclassified_value == "-0.50"
    units = {code: by_key[(code, "1960")].unit for code in CODES}
    assert units[CODES[0]] == "current US$"
    assert units[CODES[1]] == "current US$"
    assert units[CODES[2]] == "Share (proportion) [SHARE]"
    assert len(set(units.values())) == 2
    for row in rows:
        assert row.publisher_status == "unclassified"
        assert row.value_status == "present"
        assert row.unclassified_value is not None
        for status in STATUSES:
            if status != "unclassified":
                assert getattr(row, status + "_value") is None
        assert row.receipt_sha256 == RECEIPT


def test_empty_year_cell_stays_missing():
    def cell(country, code, year):
        if (country, code, year) == ("QAT", CODES[0], "1961"):
            return ""
        return "1.00"

    policy, body, _payload, _rows = built(cell)
    rows, coverage = opened(policy, body)
    assert len(rows) == 198
    target = [
        row for row in rows if row.indicator_code == CODES[0] and row.period == "1961"
    ]
    assert len(target) == 1
    missing = target[0]
    assert missing.value_status == "source_missing"
    for status in STATUSES:
        assert getattr(missing, status + "_value") is None
    neighbours = [
        row.unclassified_value
        for row in rows
        if row.indicator_code == CODES[0] and row.period in {"1960", "1962"}
    ]
    assert neighbours == ["1.00", "1.00"]
    assert coverage["missing"] == 1


def test_byte_order_mark_stripped_before_exact_column_match():
    policy, body, _payload, _rows = built()
    parse_rows(policy, body)
    refuses(replace(policy, byte_order_mark=False), body, "native_schema")


def test_bom_left_in_refuses():
    mapping = committed()
    rows = default_rows(mapping, lambda *_parts: "1.00")
    for name in ("WDICSV.csv", "WDISeries.csv"):
        policy, body, _payload = scenario(rows, extra_bom=(name,))
        refuses(policy, body, "native_schema")
    policy, body, _payload = scenario(rows, skip_bom=("WDICSV.csv",))
    refuses(policy, body, "native_schema")


def test_moved_year_column_refuses():
    mapping = committed()
    header = list(headers_of(mapping)["WDICSV.csv"])
    first, second = header.index("1960"), header.index("1961")
    swapped = header[:]
    swapped[first], swapped[second] = swapped[second], swapped[first]
    rows = default_rows(mapping, lambda *_parts: "1.00")
    for row in rows["WDICSV.csv"]:
        row[first], row[second] = row[second], row[first]
    policy, body, _payload = scenario(rows, file_headers={"WDICSV.csv": tuple(swapped)})
    refuses(policy, body, "native_schema")

    moved = header[:]
    year_at = moved.index("1960")
    code_at = moved.index("Indicator Code")
    year_name = moved.pop(year_at)
    moved.insert(code_at, year_name)
    rows = default_rows(mapping, lambda *_parts: "1.00")
    for row in rows["WDICSV.csv"]:
        cell = row.pop(year_at)
        row.insert(code_at, cell)
    policy, body, _payload = scenario(
        rows, file_headers={"WDICSV.csv": tuple(moved)}, selected_count=3
    )
    refuses(policy, body, "native_schema")


def test_extra_member_column_refuses():
    mapping = committed()
    for member in ("WDISeries.csv", "WDICSV.csv"):
        rows = default_rows(mapping, lambda *_parts: "1.00")
        header = [*headers_of(mapping)[member], "Extra"]
        for row in rows[member]:
            row.append("")
        policy, body, _payload = scenario(rows, file_headers={member: tuple(header)})
        refuses(policy, body, "native_schema")
    rows = default_rows(mapping, lambda *_parts: "1.00")
    rows["WDIfootnote.csv"][0].append("extra")
    policy, body, _payload = scenario(rows)
    refuses(policy, body, "member_record")
    rows = default_rows(mapping, lambda *_parts: "1.00")
    rows["WDICSV.csv"][0].pop()
    policy, body, _payload = scenario(rows)
    refuses(policy, body, "member_record")


def test_non_numeric_cell_refuses():
    mapping = committed()
    base_rows = default_rows(mapping, lambda *_parts: "1.00")
    for country, code, text in (
        ("XAA", OTHER_CODE, "n/a"),
        ("QAT", CODES[0], "1,234"),
        ("XBB", CODES[1], "1.5D+3"),
    ):
        rows = copy.deepcopy(base_rows)
        set_cell(rows, country, code, "1960", text)
        policy, body, _payload = scenario(rows)
        refuses(policy, body, "period_value")


def test_exponent_cell_read_exactly():
    samples = {
        ("QAT", CODES[0], "1960"): "1.2E-05",
        ("QAT", CODES[0], "1961"): "-3.40E+02",
        ("QAT", CODES[0], "1962"): "2.50E-1",
        ("QAT", CODES[0], "1963"): "1.2e-05",
        ("XAA", OTHER_CODE, "1960"): "1.2E-05",
    }

    def cell(country, code, year):
        return samples.get((country, code, year), "1.00")

    policy, body, _payload, source_rows = built(cell)
    rows, coverage = opened(policy, body)
    by_period = {
        row.period: row
        for row in rows
        if row.indicator_code == CODES[0]
        and row.period in {"1960", "1961", "1962", "1963"}
    }
    expected = {
        "1960": ("1.2E-05", "0.000012"),
        "1961": ("-3.40E+02", "-340"),
        "1962": ("2.50E-1", "0.250"),
        "1963": ("1.2e-05", "0.000012"),
    }
    for period, (original, text) in expected.items():
        assert by_period[period].unclassified_value == text
        assert decimal.Decimal(by_period[period].unclassified_value) == decimal.Decimal(
            original
        )
    assert by_period["1963"].unclassified_value == by_period["1960"].unclassified_value
    assert len(rows) == 198
    assert coverage["exponent"] == len(samples)

    def planted(text):
        rows_copy = copy.deepcopy(source_rows)
        set_cell(rows_copy, "XAA", OTHER_CODE, "1961", text)
        planted_policy, planted_body, _payload = scenario(rows_copy)
        refuses(planted_policy, planted_body, "period_value")

    planted("1E-34")
    planted("1E+34")
    planted("1E+999999999")

    @given(
        whole=st.integers(min_value=0, max_value=99),
        frac=st.text(alphabet="0123456789", min_size=0, max_size=2),
        exponent=st.integers(min_value=-3, max_value=3),
        negative=st.booleans(),
        lower=st.booleans(),
    )
    def property_exponent(whole, frac, exponent, negative, lower):
        mark = "e" if lower else "E"
        dot = f".{frac}" if frac else ""
        sign = "-" if negative else ""
        text = f"{sign}{whole}{dot}{mark}{exponent:+d}"
        expanded = format(decimal.Decimal(text), "f")
        rows_copy = copy.deepcopy(source_rows)
        set_cell(rows_copy, "QAT", CODES[0], "1964", text)
        planted_policy, planted_body, _payload = scenario(rows_copy)
        parsed = parse_rows(planted_policy, planted_body)
        found = [
            row
            for row in parsed
            if row.indicator_code == CODES[0] and row.period == "1964"
        ]
        assert len(found) == 1
        assert found[0].unclassified_value == expanded
        assert decimal.Decimal(found[0].unclassified_value) == decimal.Decimal(text)

    property_exponent()


def test_malformed_exponent_refuses():
    forms = (
        "1.2E",
        "E5",
        "1.2E+",
        ".5E3",
        "1.E3",
        "+1.2E3",
        "1.2E+-3",
        "1.2E3.0",
        "1.2 E3",
        "nan",
        "Infinity",
    )
    mapping = committed()
    base_rows = default_rows(mapping, lambda *_parts: "1")
    for form in forms:
        rows = copy.deepcopy(base_rows)
        set_cell(rows, "XAA", OTHER_CODE, "1960", form)
        policy, body, _payload = scenario(rows)
        refuses(policy, body, "period_value")
    rows = copy.deepcopy(base_rows)
    set_cell(rows, "XAA", OTHER_CODE, "1960", "-1.2E3")
    policy, body, _payload = scenario(rows)
    refuses(replace(policy, signed=False), body, "period_value")


def test_duplicated_country_series_pair_refuses():
    mapping = committed()
    rows = default_rows(mapping, lambda *_parts: "1.00")
    header = headers_of(mapping)["WDICSV.csv"]
    country_at = header.index("Country Code")
    code_at = header.index("Indicator Code")
    selected = next(
        row
        for row in rows["WDICSV.csv"]
        if row[country_at] == "QAT" and row[code_at] == CODES[0]
    )
    other = next(
        row
        for row in rows["WDICSV.csv"]
        if row[country_at] == "XAA" and row[code_at] == OTHER_CODE
    )
    for extra in (other, selected):
        planted = copy.deepcopy(rows)
        planted["WDICSV.csv"].append(list(extra))
        policy, body, _payload = scenario(planted)
        refuses(policy, body, "duplicate_key")


def test_other_members_keep_their_own_columns():
    policy, body, _payload, _rows = built()
    rows, coverage = opened(policy, body)
    assert len(rows) == 198
    assert [item["name"] for item in coverage["members"]] == [
        name for name, _columns in policy.member_columns
    ]
    mapping = committed()
    swapped = copy.deepcopy(mapping)
    columns = {name: list(header) for name, header in swapped["member_columns"]}
    columns["WDIfootnote.csv"], columns["WDIcountry-series.csv"] = (
        columns["WDIcountry-series.csv"],
        columns["WDIfootnote.csv"],
    )
    order = [name for name, _header in mapping["member_columns"]]
    swapped["member_columns"] = [[name, columns[name]] for name in order]
    file_rows = default_rows(mapping, lambda *_parts: "1.00")
    packed, payload = pack(mapping, file_rows)
    fitted, fitted_body = fit(swapped, packed, payload, file_rows)
    refuses(fitted, fitted_body, "native_schema")
    data_bound = replace(
        policy,
        members=tuple(
            (name, low, high, 1, 1) if name == "WDICSV.csv" else member
            for member in policy.members
            for name, low, high, _row_low, _row_high in (member,)
        ),
    )
    refuses(data_bound, body, "member_rows")
    note_bound = replace(
        policy,
        members=tuple(
            (name, low, high, 12, 12) if name == "WDIfootnote.csv" else member
            for member in policy.members
            for name, low, high, _row_low, _row_high in (member,)
        ),
    )
    refuses(note_bound, body, "member_rows")


def test_series_metadata_must_match_series_member():
    mapping = committed()
    rows = default_rows(mapping, lambda *_parts: "1.00")
    header = headers_of(mapping)["WDISeries.csv"]
    code_at = header.index("Series Code")

    def change(column):
        planted = copy.deepcopy(rows)
        for row in planted["WDISeries.csv"]:
            if row[code_at] == CODES[0]:
                row[header.index(column)] = row[header.index(column)][:-1] + "X"
        policy, body, _payload = scenario(planted)
        refuses(policy, body, "series_metadata")

    change("Unit of measure")
    change("Indicator Name")
    change("License Type")
    planted = copy.deepcopy(rows)
    planted["WDISeries.csv"] = [
        row for row in planted["WDISeries.csv"] if row[code_at] != CODES[0]
    ]
    policy, body, _payload = scenario(planted)
    refuses(policy, body, "series_metadata")
    planted = copy.deepcopy(rows)
    planted["WDISeries.csv"].append(
        next(row for row in planted["WDISeries.csv"] if row[code_at] == CODES[0])[:]
    )
    policy, body, _payload = scenario(planted)
    refuses(policy, body, "series_metadata")


def test_selected_series_notes_refuse_until_attached():
    policy, body, _payload, rows = built()
    parse_rows(policy, body)
    planted = copy.deepcopy(rows)
    planted["WDIfootnote.csv"].append(["QAT", CODES[0], "1960", "selected note"])
    marked, marked_body, _payload = scenario(planted)
    refuses(marked, marked_body, "source_notes_unattached")
    planted = copy.deepcopy(rows)
    planted["WDIseries-time.csv"].append([CODES[0], "1960", "selected note"])
    marked, marked_body, _payload = scenario(planted)
    refuses(marked, marked_body, "source_notes_unattached")


def _raise(mapping, reason):
    with pytest.raises(ValueError, match=rf"^{reason}$"):
        Policy.from_mapping(mapping)


def test_reshape_policy_structure_refusals():
    from .test_benchmark_native import native

    base = committed()
    confirmed = complete(base)
    Policy.from_mapping(base)
    Policy.from_mapping(confirmed)
    assert Policy.from_mapping({"source_id": "unctad_fdi"}).data_member == ""
    assert native().data_member == ""
    assert load_policies()["imf_weo"].byte_order_mark is False
    assert load_policies()["ilostat_qat"].data_member == ""

    def both(mutate, reason):
        for source in (base, confirmed):
            planted = copy.deepcopy(source)
            mutate(planted)
            _raise(planted, reason)

    both(lambda item: item.__setitem__("data_member", ""), "member_policy")
    both(lambda item: item.__setitem__("format", "json"), "member_policy")
    both(lambda item: item.__setitem__("members", []), "member_policy")
    both(lambda item: item["members"][0].__setitem__(0, "other.csv"), "member_policy")

    def repeat_member(item):
        item["members"].append(list(item["members"][0]))
        item["member_columns"].append(
            [item["member_columns"][0][0], list(item["member_columns"][0][1])]
        )

    both(repeat_member, "member_policy")
    both(
        lambda item: item["member_columns"][2][1].append(
            item["member_columns"][2][1][0]
        ),
        "member_policy",
    )
    both(lambda item: item.__setitem__("data_member", "no-such.csv"), "member_policy")
    both(
        lambda item: item.__setitem__("series_member", item["data_member"]),
        "member_policy",
    )
    both(
        lambda item: item["period_columns"].__setitem__(
            slice(0, 2), [item["period_columns"][1], item["period_columns"][0]]
        ),
        "member_policy",
    )
    both(lambda item: item.__setitem__("period_columns", []), "member_policy")
    both(
        lambda item: item["reshape_keys"].__setitem__(0, "Country Code"),
        "member_policy",
    )
    both(
        lambda item: item["series_columns"].__setitem__(0, "not-a-column"),
        "member_policy",
    )
    both(
        lambda item: item["note_keys"][0].__setitem__(0, item["data_member"]),
        "member_policy",
    )
    both(lambda item: item.__setitem__("byte_order_mark", "yes"), "policy_schema")

    def only(mutate, reason):
        planted = copy.deepcopy(confirmed)
        mutate(planted)
        _raise(planted, reason)

    only(
        lambda item: item["native_columns"].__setitem__(
            slice(0, 2), [item["native_columns"][1], item["native_columns"][0]]
        ),
        "native_schema",
    )
    only(
        lambda item: item["column_map"].update(
            {
                "period": item["column_map"]["value"],
                "value": item["column_map"]["period"],
            }
        ),
        "native_schema",
    )
    only(
        lambda item: item["constants"].__setitem__("unit", "current US$"),
        "native_schema",
    )
    only(lambda item: item["periods"].append("1899"), "series_policy")
    only(
        lambda item: item["series_metadata"].__setitem__(
            slice(0, 2), [item["series_metadata"][1], item["series_metadata"][0]]
        ),
        "series_policy",
    )
    only(lambda item: item["units"].append("invented-unit"), "series_policy")


def test_reshape_coverage_and_inventory():
    def cell(country, code, year):
        if (country, code, year) == ("QAT", CODES[0], "1960"):
            return ""
        if (country, code, year) == ("XAA", OTHER_CODE, "1961"):
            return "1.2E-05"
        return "1.00"

    policy, body, payload, _rows = built(cell)
    _parsed, coverage = opened(policy, body)
    assert coverage["records"] == 12
    assert coverage["raw"] == 792
    assert coverage["selected"] == 198
    assert coverage["excluded"] == 792 - 198
    assert coverage["missing"] == 1
    assert coverage["exponent"] == 1
    by_member = {item["name"]: item for item in coverage["members"]}
    for name, raw in payload.items():
        item = by_member[name]
        assert raw.startswith(b"\xef\xbb\xbf")
        assert item["bytes"] == len(raw)
        assert item["sha256"] == hashlib.sha256(raw).hexdigest()
        assert item["rows"] == len(_rows[name])


def test_reshape_roundtrip_through_fetch_and_read_selected(tmp_path):
    from contextlib import contextmanager

    from eii_custodian.publicdata.benchmarks.fetch import fetch_benchmark
    from eii_custodian.publicdata.fetch.registry import load_registry
    from eii_custodian.publicdata.fetch.transport import Response, StreamResponse

    policy, body, _payload, _rows = built()
    entry = replace(
        next(item for item in load_registry() if item.source_id == "wb_wdi"),
        skip_reason="",
        publisher=policy.publisher,
        landing_url=policy.page,
        url=policy.url,
        fetch_host="example.test",
        row_count_min=policy.raw_rows[0],
        row_count_max=policy.raw_rows[1],
        columns=tuple((name, "string") for name in policy.native_columns),
    )

    def metadata(url):
        return Response(url, b"invented-page", ())

    @contextmanager
    def stream(url):
        yield StreamResponse(url, (), len(body), iter((body,)))

    result = fetch_benchmark(
        entry,
        policy,
        metadata,
        stream,
        tmp_path,
        lambda: "2026-11-16T00:00:00Z",
        lambda _delay: None,
    )
    release = read_selected(tmp_path, "wb_wdi", result.digest)
    direct = parse_with_coverage(body, policy, release.receipt["sha256"])
    assert release.rows == direct.rows
    assert release.receipt["coverage"] == direct.coverage
    assert Policy.from_mapping(release.manifest["policy"]) == policy
    (tmp_path / "wb_wdi" / f"{release.receipt['sha256']}.bin").write_bytes(body + b" ")
    with pytest.raises(ValueError, match="output_hash"):
        read_selected(tmp_path, "wb_wdi", result.digest)


def test_reshape_cells_map_one_to_one():
    mapping = committed()
    base_rows = default_rows(mapping, lambda *_parts: "1")

    @given(st.lists(st.sampled_from(("1", "")), min_size=198, max_size=198))
    def property_cells(flags):
        rows = copy.deepcopy(base_rows)
        header = headers_of(mapping)["WDICSV.csv"]
        country_at = header.index("Country Code")
        code_at = header.index("Indicator Code")
        cursor = 0
        for row in rows["WDICSV.csv"]:
            if row[country_at] == "QAT" and row[code_at] in CODES:
                for year in YEARS:
                    row[header.index(year)] = flags[cursor]
                    cursor += 1
        policy, body, _payload = scenario(rows)
        parsed, coverage = opened(policy, body)
        assert len(parsed) == 198
        assert coverage["missing"] == flags.count("")
        by_key = {
            (row.country_code, row.indicator_code, row.period): row for row in parsed
        }
        cursor = 0
        for code in CODES:
            for year in YEARS:
                row = by_key[("QAT", code, year)]
                assert row.period == year
                assert row.country_code == "QAT"
                if flags[cursor] == "":
                    assert row.value_status == "source_missing"
                    assert row.unclassified_value is None
                else:
                    assert row.unclassified_value == flags[cursor]
                cursor += 1

    property_cells()


def test_wdi_policy_records_first_read_facts():
    text = POLICY_PATH.read_text(encoding="utf-8")
    for comment in COMMENTS:
        assert comment in text
    policy = Policy.from_mapping(committed())
    assert policy.confirmed is False
    assert policy.url == ""
    assert policy.reviewed_urls == ()
    assert policy.page == ""
    assert policy.page_sha256 == ""
    assert policy.publisher == "World Bank"
    assert policy.licence_words == TERMS
    assert policy.format == "csv"
    assert policy.byte_order_mark is True
    assert policy.country == "QAT"
    assert policy.indicators == CODES
    assert policy.dimensions == ("total",)
    assert policy.units == UNITS
    assert policy.statuses == ("unclassified",)
    assert policy.periods == YEARS
    assert policy.period_columns == YEARS
    assert policy.missing == ("",)
    assert policy.bytes == (282495540, 282495540)
    assert policy.raw_rows == (26_298_888, 26_298_888)
    assert policy.selected_rows == (198, 198)
    assert policy.bound_origin == BOUND_ORIGIN
    assert policy.members == (
        ("WDICSV.csv", 199054065, 199054065, 398468, 398468),
        ("WDISeries.csv", 5961314, 5961314, 1498, 1498),
        ("WDICountry.csv", 157319, 157319, 265, 265),
        ("WDIcountry-series.csv", 1362729, 1362729, 7940, 7940),
        ("WDIfootnote.csv", 75_901_357, 75_901_357, 850060, 850060),
        ("WDIseries-time.csv", 14895, 14895, 146, 146),
    )
    recorded = dict(policy.member_columns)
    assert recorded["WDICSV.csv"][:4] == (
        "Country Name",
        "Country Code",
        "Indicator Name",
        "Indicator Code",
    )
    assert recorded["WDICSV.csv"][4:] == YEARS
    assert recorded["WDISeries.csv"] == SERIES_COLUMNS
    assert recorded["WDICountry.csv"] == COUNTRY_COLUMNS
    assert recorded["WDIcountry-series.csv"] == (
        "CountryCode",
        "SeriesCode",
        "DESCRIPTION",
    )
    assert recorded["WDIfootnote.csv"] == (
        "CountryCode",
        "SeriesCode",
        "Year",
        "DESCRIPTION",
    )
    assert recorded["WDIseries-time.csv"] == ("SeriesCode", "Year", "DESCRIPTION")
    assert policy.data_member == "WDICSV.csv"
    assert policy.reshape_keys == ("year_column", "year_cell")
    assert policy.native_columns == (
        "Country Code",
        "Indicator Code",
        "year_column",
        "year_cell",
    )
    assert policy.column_map == {
        "country_code": "Country Code",
        "indicator_code": "Indicator Code",
        "period": "year_column",
        "value": "year_cell",
    }
    assert policy.constants["source_id"] == "wb_wdi"
    assert policy.constants["dimension_key"] == "total"
    assert policy.constants["frequency"] == "Annual"
    assert policy.constants["currency"] is None
    assert policy.constants["scale"] == "as_published"
    assert policy.constants["price_basis"] is None
    assert policy.constants["source_flags"] == ""
    assert policy.constants["source_version"] == "WDI Update: November 2026"
    assert policy.status_map == tuple(
        (code, year, "unclassified") for code in CODES for year in YEARS
    )
    assert policy.last_periods == tuple(
        ("QAT", code, "total", "unclassified", "2025") for code in CODES
    )
    assert policy.series_member == "WDISeries.csv"
    assert policy.series_columns == (
        "Series Code",
        "Indicator Name",
        "Unit of measure",
        "Periodicity",
        "License Type",
    )
    assert policy.series_metadata == tuple((code, *SERIES_TEXT[code]) for code in CODES)
    assert policy.note_keys == (
        ("WDIfootnote.csv", "CountryCode", "SeriesCode"),
        ("WDIcountry-series.csv", "CountryCode", "SeriesCode"),
        ("WDIseries-time.csv", "", "SeriesCode"),
    )
    assert policy.total_digits == 34
    assert policy.fractional_digits == 33
    assert policy.signed is True
    assert policy.access == "visitor"
    assert policy.attribution == (
        "You agree to provide attribution to The World Bank and its data "
        "providers in the following format: The World Bank: Dataset name: "
        "Data source (if known)."
    )
    assert Policy.from_mapping(json.loads(json.dumps(asdict(policy)))) == policy


def test_wdi_policy_completes_with_only_the_named_fields():
    full = complete(committed())
    assert Policy.from_mapping(full).confirmed is True
    removals = {
        "confirmed": "pending_urls",
        "url": "blocked_host",
        "reviewed_urls": "blocked_host",
        "page": "metadata_required",
        "page_sha256": "page_hash",
    }
    for field, reason in removals.items():
        planted = copy.deepcopy(full)
        planted[field] = (
            False if field == "confirmed" else [] if field == "reviewed_urls" else ""
        )
        _raise(planted, reason)


def test_wdi_first_read_readings_lines():
    data = yaml.safe_load(READINGS_PATH.read_text(encoding="utf-8"))
    block = data["sources"]["wb_wdi"]
    assert block["activation"] is False
    assert tuple(block["pending"]) == BASE_PENDING + NEW_READINGS
