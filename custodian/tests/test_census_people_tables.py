"""Invented census-night people tables; no real census figures."""

from __future__ import annotations

import json
from copy import deepcopy
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.frame.census_people import (
    HOUSEHOLD_TYPES,
    SOURCE,
    TABLE,
    UNIT,
    people_rows,
)
from eii_custodian.publicdata.frame.checks import FrameError
from eii_custodian.publicdata.frame.crosswalk import load_municipality_names, read_csv

ROOT = repository_root(Path(__file__))
REVIEW = ROOT / "custodian/publicdata/review"
RETRIEVED = "2026-12-05T00:00:00Z"
YEARS = tuple(str(year) for year in range(2014, 2024))
LOADED = ("2015", "2020")
REPEATED = {
    "2016": "2015",
    "2017": "2015",
    "2018": "2015",
    "2019": "2015",
    "2021": "2020",
    "2022": "2020",
    "2023": "2020",
}
PLACES = (
    ("AL Khor & Althakhira", "الخور والذخيرة", "6"),
    ("AL Rayyan", "الريان", "2"),
    ("AL Shamal", "الشمال", "7"),
    ("AL Wakrah", "الوكرة", "3"),
    ("Al Dhaayen", "الظعاين", "5"),
    ("Al Sheehaniya", "الشحانية", "8"),
    ("Doha", "الدوحة", "1"),
    ("Umm Slal", "أم صلال", "4"),
)
TYPES = (
    ("Households", "أسر", "households"),
    ("Labor Camps", "تجمعات عمالية", "labour_camps"),
    ("Public Housing", "مساكن عامة", "public_housing"),
)
# Source split labels stay in fixtures only; table, key, report and test names omit them.
_SPLIT = (("Females", "إناث"), ("Males", "ذكور"))
GENDER_MARKS = (
    "Females",
    "Males",
    "female",
    "male",
    "gender",
    "إناث",
    "ذكور",
    "lnw",
)


def entry():
    original = next(e for e in load_registry() if e.source_id == SOURCE)
    return replace(
        original,
        skip_reason="",
        publisher="Invented test publisher",
        release_tables=(TABLE,),
    )


def names():
    rows = read_csv(REVIEW / "municipality_names.csv")
    known = {row["municipality_code"] for row in rows}
    return load_municipality_names(REVIEW, known)


def invented_count(place: str, year: str, kind: str, split: str) -> int:
    return 3 + (len(place) % 5) + (int(year) % 7) + len(kind) % 4 + len(split) % 3


def invented_file(
    *,
    years: tuple[str, ...] = YEARS,
    count=invented_count,
) -> list[dict[str, object]]:
    rows = []
    for year in years:
        source_year = REPEATED.get(year, year if year != "2014" else "2014")
        for place_en, place_ar, _code in PLACES:
            for type_en, type_ar, _closed in TYPES:
                for split_en, split_ar in _SPLIT:
                    rows.append(
                        {
                            "year": year,
                            "place_of_residency_on_census_night": place_en,
                            "mkn_ltwjd_lyl_lt_dd": place_ar,
                            "type_of_household": type_en,
                            "nw_lsr": type_ar,
                            "gender": split_en,
                            "lnw": split_ar,
                            "value": count(place_en, source_year, type_en, split_en),
                        }
                    )
    return rows


def load(records, report_file=None):
    return people_rows(entry(), records, names(), RETRIEVED, report_file)


def expected_sum(place: str, year: str, kind: str) -> Decimal:
    total = 0
    for split_en, _ar in _SPLIT:
        total += invented_count(place, year, kind, split_en)
    return Decimal(total)


def test_t1_whole_invented_file_gives_forty_eight_rows():
    rows, report = load(invented_file())
    assert len(invented_file()) == 480
    assert len(rows) == 48
    keys = {
        (row["municipality_code"], row["period"], row["household_type"]) for row in rows
    }
    assert len(keys) == 48
    assert {row["period"] for row in rows} == set(LOADED)
    assert {row["household_type"] for row in rows} == set(HOUSEHOLD_TYPES)
    assert {row["unit"] for row in rows} == {UNIT}
    assert {row["source_id"] for row in rows} == {SOURCE}
    by_key = {
        (row["municipality_code"], row["period"], row["household_type"]): row
        for row in rows
    }
    for place_en, _ar, code in PLACES:
        for year in LOADED:
            for type_en, _tar, closed in TYPES:
                row = by_key[(code, year, closed)]
                assert set(row) == {
                    "municipality_code",
                    "period",
                    "household_type",
                    "value",
                    "unit",
                    "source_id",
                }
                assert row["value"] == expected_sum(place_en, year, type_en)
    assert isinstance(report, list)


def test_t2_repeated_years_reported_changed_cell_refuses():
    rows, report = load(invented_file())
    assert {row["period"] for row in rows} == set(LOADED)
    for year in REPEATED:
        assert any(
            year in line and "repeats an earlier year" in line for line in report
        )
    assert any(
        "2014" in line and "year not explained by the source" in line for line in report
    )
    changed = invented_file()
    target = next(
        row
        for row in changed
        if row["year"] == "2016"
        and row["place_of_residency_on_census_night"] == "Doha"
        and row["type_of_household"] == "Households"
        and row["gender"] == _SPLIT[0][0]
    )
    target["value"] = int(target["value"]) + 1
    with pytest.raises(FrameError, match="2016"):
        load(changed)
    swapped = invented_file()
    pair = [
        row
        for row in swapped
        if row["year"] == "2021"
        and row["place_of_residency_on_census_night"] == "Doha"
        and row["type_of_household"] == "Households"
    ]
    pair[0]["value"] = int(pair[0]["value"]) + 1
    pair[1]["value"] = int(pair[1]["value"]) - 1
    with pytest.raises(FrameError, match="2021"):
        load(swapped)
    extra = invented_file()
    extra.extend([{**row, "year": "2024"} for row in invented_file(years=("2020",))])
    with pytest.raises(FrameError, match="2024"):
        load(extra)


@pytest.mark.parametrize("type_en,type_ar,closed", TYPES)
def test_t3_each_household_type(type_en, type_ar, closed):
    rows, _report = load(invented_file())
    matched = [row for row in rows if row["household_type"] == closed]
    assert matched
    assert all(row["household_type"] == closed for row in matched)
    assert type_en and type_ar


def test_t3_unknown_type_refuses():
    records = invented_file()
    records[0]["type_of_household"] = "Invented type"
    with pytest.raises(FrameError, match="household type"):
        load(records)


def test_t3_another_spelling_refuses():
    records = invented_file()
    records[0]["type_of_household"] = "households"
    with pytest.raises(FrameError, match="household type"):
        load(records)


def test_t3_english_with_another_arabic_refuses():
    records = invented_file()
    records[0]["nw_lsr"] = TYPES[1][1]
    with pytest.raises(FrameError, match="household type"):
        load(records)


def test_t4_one_split_missing_refuses():
    records = [
        row
        for row in invented_file()
        if not (
            row["year"] == "2020"
            and row["place_of_residency_on_census_night"] == "Doha"
            and row["type_of_household"] == "Households"
            and row["gender"] == _SPLIT[0][0]
        )
    ]
    with pytest.raises(FrameError, match="split"):
        load(records)


def test_t4_one_split_twice_refuses():
    records = invented_file()
    twin = deepcopy(
        next(
            row
            for row in records
            if row["year"] == "2015"
            and row["place_of_residency_on_census_night"] == "Doha"
            and row["type_of_household"] == "Households"
            and row["gender"] == _SPLIT[1][0]
        )
    )
    records.append(twin)
    with pytest.raises(FrameError, match="split"):
        load(records)


def test_t4_unknown_split_refuses():
    records = invented_file()
    records[0]["gender"] = "Invented split"
    with pytest.raises(FrameError, match="split"):
        load(records)


def test_t4_no_split_name_in_table_key_or_report():
    rows, report = load(invented_file())
    blob = json.dumps(rows, ensure_ascii=False, default=str) + "\n".join(report)
    for mark in GENDER_MARKS:
        assert mark not in blob
    for row in rows:
        assert "gender" not in row
        assert "sex" not in row


def test_t5_unknown_place_refuses(tmp_path):
    records = invented_file()
    records[0]["place_of_residency_on_census_night"] = "Invented place"
    report_file = tmp_path / "build_report.json"
    with pytest.raises(FrameError, match="unmapped spellings"):
        load(records, report_file)
    written = report_file.read_text(encoding="utf-8")
    assert "Invented place" in written


def test_t5_two_spellings_one_key_repeat_cell():
    records = invented_file()
    extra = []
    for row in records:
        if row["place_of_residency_on_census_night"] == "Umm Slal":
            twin = deepcopy(row)
            twin["place_of_residency_on_census_night"] = "Umm Salal"
            extra.append(twin)
    records.extend(extra)
    with pytest.raises(FrameError, match="repeated"):
        load(records)


def test_t5_eight_spellings_of_the_note_resolve():
    rows, _report = load(invented_file())
    assert {row["municipality_code"] for row in rows} == {
        code for _e, _a, code in PLACES
    }


@pytest.mark.parametrize(
    "value,reason",
    [
        (None, "empty"),
        ("", "empty"),
        (-1, "negative"),
        (1.5, "fraction"),
        ("12", "text"),
        (True, "truth"),
        (False, "truth"),
    ],
)
def test_t6_bad_values_refuse(value, reason):
    records = invented_file()
    records[0]["value"] = value
    with pytest.raises(FrameError, match=reason):
        load(records)


def test_t6_a_municipality_gone_from_every_year_refuses():
    rows = [
        row
        for row in invented_file()
        if row["place_of_residency_on_census_night"] != "Doha"
    ]
    with pytest.raises(FrameError, match="missing cell"):
        load(rows)


def test_t6_zero_stays_zero():
    records = invented_file()
    for row in records:
        if (
            row["year"] in LOADED
            and row["place_of_residency_on_census_night"] == "Doha"
            and row["type_of_household"] == "Public Housing"
        ):
            row["value"] = 0
        if (
            row["year"] in REPEATED
            and row["place_of_residency_on_census_night"] == "Doha"
            and row["type_of_household"] == "Public Housing"
        ):
            row["value"] = 0
    rows, _report = load(records)
    zeros = [
        row
        for row in rows
        if row["municipality_code"] == "1" and row["household_type"] == "public_housing"
    ]
    assert zeros
    assert all(row["value"] == Decimal(0) for row in zeros)


def test_t7_source_chain_and_release_registries():
    rows, _report = load(invented_file())
    row = rows[0]
    source = next(e for e in load_registry() if e.source_id == SOURCE)
    assert source.release_tables == (TABLE,)
    assert source.publisher
    assert source.licence_id
    assert row["source_id"] == SOURCE
    registry = json.loads(
        (
            ROOT / "custodian/src/eii_custodian/conformance/release_registry.json"
        ).read_text(encoding="utf-8")
    )
    spec = registry[TABLE]
    assert spec["key"] == ["municipality_code", "period", "household_type"]
    unit = next(column for column in spec["columns"] if column["name"] == "unit")
    assert unit["closed"] == [UNIT]
    kinds = next(
        column for column in spec["columns"] if column["name"] == "household_type"
    )
    assert kinds["closed"] == list(HOUSEHOLD_TYPES)
    document = (ROOT / "docs/03_DATA_CONTRACTS.md").read_text(encoding="utf-8")
    assert f"`{TABLE}`" in document
    assert "census night" in document
    pack = (ROOT / "docs/04_PUBLIC_DATA_PACK.md").read_text(encoding="utf-8")
    assert TABLE in pack


def _canonical_tables(tables):
    encoded = {}
    for name, rows in tables.items():
        if name == TABLE:
            continue
        encoded[name] = json.dumps(rows, default=str, sort_keys=True)
    return encoded


def invented_frame_source_rows(count=invented_count):
    invented_places = (("Invented census place", "مكان التعداد"),)
    rows = []
    for year in YEARS:
        source_year = REPEATED.get(year, year if year != "2014" else "2014")
        for place_en, place_ar in invented_places:
            for type_en, type_ar, _closed in TYPES:
                for split_en, split_ar in _SPLIT:
                    rows.append(
                        {
                            "year": year,
                            "place_of_residency_on_census_night": place_en,
                            "mkn_ltwjd_lyl_lt_dd": place_ar,
                            "type_of_household": type_en,
                            "nw_lsr": type_ar,
                            "gender": split_en,
                            "lnw": split_ar,
                            "value": count(place_en, source_year, type_en, split_en),
                        }
                    )
    return rows


def encode_people_json(rows, *, whole_decimal=False):
    if not whole_decimal:
        return json.dumps(rows).encode()
    encoded = []
    for row in rows:
        item = dict(row)
        if item["value"] in (0, 12):
            item["value"] = float(item["value"])
        encoded.append(item)
    return json.dumps(encoded).encode()


# The two zone sources of the frame build and their report sentences, as written text.
ZONE_SOURCES = ("census_zone_hh", "census_zone_lab")
ZONE_SENTENCES = {
    "census_zone_hh": "census_zone_hh: gives no table of people; unit not stated",
    "census_zone_lab": "census_zone_lab: gives no table of people; unit not stated",
}


def run_invented_people_frame(
    tmp_path,
    *,
    people_rows,
    encode=None,
    cache_tag="",
    zone_sources=ZONE_SOURCES,
):
    from custodian.tests.fixtures.frame.invented import invented_archive, invented_layer

    from eii_custodian.publicdata.fetch.receipts import (
        commit_pair,
        sha256_hex,
        sidecar_for,
    )
    from eii_custodian.publicdata.frame.build import build_frame
    from eii_custodian.publicdata.review.cache_fixture import select_fixture

    arabic = "اسم تجريبي"
    review = tmp_path / f"review{cache_tag}"
    review.mkdir()
    (review / "zones_without_districts.csv").write_text("zone_code,reason\n")
    name_lines = [
        "name,municipality_code",
        "Different invented spelling,9",
        "Invented municipality,9",
        f"{arabic},9",
        "Invented census place,9",
        "مكان التعداد,9",
    ]
    (review / "municipality_names.csv").write_text("\n".join(name_lines) + "\n")
    (review / "zone_crosswalk.csv").write_text(
        "zone_code,bnd_hdx,bnd_zone_2020,bnd_district_2020,census_district_pop,"
        "census_zone_hh,census_zone_occ,census_zone_sector,census_zone_lab,status\n"
        "42,42,42,42,42,42,42,42,42,matched\n"
    )
    (review / "district_layer_aliases.csv").write_text(
        "zone_code,layer_name,hdx_name\n"
    )
    (review / "greater_doha_municipalities.csv").write_text(
        "name\nDifferent invented spelling\n"
    )
    for filename in ("showcase_gazetteer.yaml", "flagship_candidates.yaml"):
        (review / filename).write_text("[]")
    frame_names = (
        "bnd_hdx",
        "bnd_zone_2020",
        "bnd_district_2020",
        "census_district_pop",
        "census_zone_sector",
        "census_zone_occ",
        *zone_sources,
    )
    payloads = {n: invented_layer(n) for n in frame_names if n != "bnd_hdx"}
    payloads["census_zone_sector"]["features"][0]["attributes"][
        "Total_Economic_active___15"
    ] = 16
    if "census_zone_hh" in payloads:
        payloads["census_zone_hh"]["features"][0]["attributes"].update(
            Qatari=5, Non_Qatari=12
        )
    encode = json.dumps if encode is None else encode

    def run(include_people: bool):
        names_needed = frame_names + ((SOURCE,) if include_people else ())
        entries = []
        for name in names_needed:
            original = next(e for e in load_registry() if e.source_id == name)
            entries.append(
                replace(original, skip_reason="", publisher="Invented test publisher")
            )
        suffix = "with" if include_people else "without"
        cache_dir = tmp_path / f"cache_{suffix}{cache_tag}"
        for source in entries:
            if source.source_id == "bnd_hdx":
                body = invented_archive()
            elif source.source_id == SOURCE:
                body = encode(people_rows)
                if isinstance(body, str):
                    body = body.encode()
            else:
                body = json.dumps(payloads[source.source_id]).encode()
            digest = sha256_hex(body)
            receipt = sidecar_for(
                source,
                digest=digest,
                nbytes=len(body),
                fetch_url=source.url,
                fetch_host=source.fetch_host,
                retrieved_utc="2026-11-14T00:00:00Z",
                publisher=source.publisher,
                source_modified="",
                row_count=None,
                terms_sha256="",
            )
            commit_pair(cache_dir / source.key, digest, source.extension, body, receipt)
            select_fixture(cache_dir, str(receipt["key"]), digest)
        return build_frame(cache_dir, tuple(entries), review)

    return run(False), run(True), tmp_path / f"cache_with{cache_tag}"


def test_t8_frame_build_keeps_other_tables_and_reports_lines(tmp_path):
    from eii_custodian.publicdata.fetch.snapshots import reviewed_selections

    without, with_people, cache_with = run_invented_people_frame(
        tmp_path, people_rows=invented_frame_source_rows()
    )
    assert _canonical_tables(without.tables) == _canonical_tables(with_people.tables)
    assert TABLE in with_people.tables
    assert len(with_people.tables[TABLE]) == 6
    report = with_people.report
    for year in REPEATED:
        assert any(
            year in line and "repeats an earlier year" in line for line in report
        )
    assert any(
        "2014" in line and "year not explained by the source" in line for line in report
    )
    for source in ("census_zone_hh", "census_zone_lab"):
        assert any(
            source in line
            and "no table of people" in line
            and "unit not stated" in line
            for line in report
        )
    receipt = with_people.sources[SOURCE]
    assert receipt["publisher"] == "Invented test publisher"
    assert receipt["licence_id"]
    assert receipt["retrieved_utc"]
    assert len(receipt["sha256"]) == 64
    assert reviewed_selections(cache_with)


@pytest.mark.parametrize("kept", ZONE_SOURCES)
def test_c2_one_zone_source_alone_reports_its_own_sentence_once(tmp_path, kept):
    (gone,) = (source for source in ZONE_SOURCES if source != kept)
    without, with_people, _cache = run_invented_people_frame(
        tmp_path, people_rows=invented_frame_source_rows(), zone_sources=(kept,)
    )
    for report in (without.report, with_people.report):
        assert report.count(ZONE_SENTENCES[kept]) == 1
        assert [line for line in report if "no table of people" in line] == [
            ZONE_SENTENCES[kept]
        ]
        assert not any(gone in line for line in report)


def test_c3_neither_zone_source_reports_neither_sentence(tmp_path):
    both_builds = run_invented_people_frame(
        tmp_path, people_rows=invented_frame_source_rows(), cache_tag="_both"
    )
    neither_builds = run_invented_people_frame(
        tmp_path,
        people_rows=invented_frame_source_rows(),
        cache_tag="_neither",
        zone_sources=(),
    )
    marks = tuple(f"{source}:" for source in ZONE_SOURCES)
    for both, neither in zip(both_builds[:2], neither_builds[:2], strict=True):
        assert [line for line in both.report if "no table of people" in line] == [
            ZONE_SENTENCES[source] for source in ZONE_SOURCES
        ]
        assert not any("no table of people" in line for line in neither.report)
        assert not any(
            source in line for source in ZONE_SOURCES for line in neither.report
        )
        assert neither.report == [
            line for line in both.report if not line.startswith(marks)
        ]


def test_t9_card_reads_do_not_name_the_new_table():
    point = (ROOT / "product/src/eii_product/tools/point_here.py").read_text(
        encoding="utf-8"
    )
    bind = (ROOT / "product/src/eii_product/api/point_bind.py").read_text(
        encoding="utf-8"
    )
    assert "point_here_population" in point
    assert TABLE not in point
    assert TABLE not in bind
    assert "pub_population_municipality" in bind
    assert "pub_census_district" in point
    assert "pub_census_zone" in point


@settings(deadline=None)
@given(
    bump=st.integers(min_value=0, max_value=4),
)
def test_property_sums_keep_persons_unit(bump):
    def count(place, year, kind, split):
        return invented_count(place, year, kind, split) + bump

    rows, _report = load(invented_file(count=count))
    assert len(rows) == 48
    assert {row["unit"] for row in rows} == {"persons"}
    for row in rows:
        assert row["value"] == row["value"].to_integral_value()
        assert "gender" not in row


CLOSED_ROW_SHAPE = "census_hh_type_2020: row shape refused"
SHAPE_MARKS = ("gender", "lnw", "Females", "Males")


def inspect_people(records):
    from eii_custodian.publicdata.frame.mapping import inspect_source

    return inspect_source(SOURCE, records)


def error_chain_text(error: BaseException) -> str:
    parts: list[str] = []
    seen: set[int] = set()
    current: BaseException | None = error
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        parts.append(str(current))
        current = current.__cause__ or current.__context__
    return "\n".join(parts)


def table_key(rows):
    return [
        (
            row["municipality_code"],
            row["period"],
            row["household_type"],
            row["value"],
            row["unit"],
            row["source_id"],
        )
        for row in rows
    ]


def set_loaded_and_repeats(records, *, year, place, kind, split, value):
    years = {year, *(later for later, earlier in REPEATED.items() if earlier == year)}
    for row in records:
        if (
            row["year"] in years
            and row["place_of_residency_on_census_night"] == place
            and row["type_of_household"] == kind
            and row["gender"] == split
        ):
            row["value"] = value


def test_b1a_whole_decimal_counts_in_frame_build(tmp_path):
    def with_zeros_and_twelves(place, year, kind, split):
        if year == "2015" and kind == "Households" and split == _SPLIT[0][0]:
            return 0
        if year == "2020" and kind == "Labor Camps" and split == _SPLIT[1][0]:
            return 12
        return invented_count(place, year, kind, split)

    integer_rows = invented_frame_source_rows(count=with_zeros_and_twelves)
    decimal_rows = deepcopy(integer_rows)
    decimal_body = encode_people_json(decimal_rows, whole_decimal=True)
    text = decimal_body.decode()
    assert "0.0" in text
    assert "12.0" in text
    _without_i, integer_build, _cache_i = run_invented_people_frame(
        tmp_path, people_rows=integer_rows, cache_tag="_int"
    )
    _without_d, decimal_build, _cache_d = run_invented_people_frame(
        tmp_path,
        people_rows=decimal_rows,
        encode=lambda rows: encode_people_json(rows, whole_decimal=True),
        cache_tag="_dec",
    )
    assert table_key(integer_build.tables[TABLE]) == table_key(
        decimal_build.tables[TABLE]
    )
    assert integer_build.report == decimal_build.report


@pytest.mark.parametrize("entry", ("inspect", "people"))
@pytest.mark.parametrize(
    "value,reason",
    [
        (Decimal("1.5"), "fraction"),
        (1.5, "fraction"),
        (True, "truth"),
        (False, "truth"),
        (-1, "negative"),
        (None, "empty"),
        ("", "empty"),
        ("12", "text"),
        (Decimal("Infinity"), "finite"),
        (Decimal("NaN"), "finite"),
        (float("inf"), "finite"),
        (float("nan"), "finite"),
        ([12], "text"),
        ({"count": 12}, "text"),
    ],
)
def test_b1b_bad_counts_refuse_at_both_entries(entry, value, reason):
    records = invented_file()
    records[0]["value"] = value
    with pytest.raises(FrameError, match=reason) as caught:
        if entry == "inspect":
            inspect_people(records)
        else:
            load(records)
    assert isinstance(caught.value, FrameError)


def test_b2a_2014_pair_gone_refuses():
    records = [
        row
        for row in invented_file()
        if not (
            row["year"] == "2014"
            and row["place_of_residency_on_census_night"] == "Doha"
            and row["type_of_household"] == "Households"
        )
    ]
    with pytest.raises(FrameError, match="missing cell"):
        load(records)


def test_b2b_year_2014_gone_refuses():
    records = [row for row in invented_file() if row["year"] != "2014"]
    with pytest.raises(FrameError, match="2014"):
        load(records)


def test_c4_municipality_gone_from_every_year_refuses_before_the_years():
    records = [
        row
        for row in invented_file()
        if row["year"] != "2014" and row["place_of_residency_on_census_night"] != "Doha"
    ]
    with pytest.raises(FrameError) as caught:
        load(records)
    assert str(caught.value) == "census_hh_type_2020: missing cell"


@settings(deadline=None, max_examples=25)
@given(
    gone_places=st.sets(
        st.sampled_from([place for place, _ar, _code in PLACES]),
        min_size=1,
        max_size=len(PLACES) - 1,
    ),
    gone_years=st.sets(st.sampled_from(YEARS), max_size=len(YEARS) - 1),
)
def test_c4_property_gone_municipality_refuses_whatever_years_are_gone(
    gone_places, gone_years
):
    records = [
        row
        for row in invented_file()
        if row["year"] not in gone_years
        and row["place_of_residency_on_census_night"] not in gone_places
    ]
    with pytest.raises(FrameError) as caught:
        load(records)
    assert str(caught.value) == "census_hh_type_2020: missing cell"


@pytest.mark.parametrize("year", ("2014", "2015", "2016"))
def test_b3a_extra_space_in_place_keeps_rows(year):
    clean_rows, clean_report = load(invented_file())
    records = invented_file()
    first = next(
        row
        for row in records
        if row["year"] == year
        and row["place_of_residency_on_census_night"] == "AL Rayyan"
    )
    first["place_of_residency_on_census_night"] = "AL  Rayyan"
    changed = sum(
        1 for row, clean in zip(records, invented_file(), strict=True) if row != clean
    )
    assert changed == 1
    rows, report = load(records)
    assert table_key(rows) == table_key(clean_rows)
    assert report == clean_report


@pytest.mark.parametrize("year", ("2014", "2015", "2016"))
def test_b3a_extra_space_in_every_row_of_place_and_year_keeps_rows(year):
    clean_rows, clean_report = load(invented_file())
    records = invented_file()
    for row in records:
        if (
            row["year"] == year
            and row["place_of_residency_on_census_night"] == "AL Rayyan"
        ):
            row["place_of_residency_on_census_night"] = "AL  Rayyan"
    rows, report = load(records)
    assert table_key(rows) == table_key(clean_rows)
    assert report == clean_report


@pytest.mark.parametrize("spelling", ("AL Rayyan", "AL  Rayyan"))
def test_b3b_repeated_resolved_split_cell_refuses(spelling):
    records = invented_file()
    twin = deepcopy(
        next(
            row
            for row in records
            if row["year"] == "2015"
            and row["place_of_residency_on_census_night"] == "AL Rayyan"
            and row["type_of_household"] == "Households"
            and row["gender"] == _SPLIT[1][0]
        )
    )
    twin["place_of_residency_on_census_night"] = spelling
    records.append(twin)
    with pytest.raises(FrameError, match="repeated split cell"):
        load(records)


def _shape_case(kind: str):
    records = invented_file()
    row = records[0]
    if kind == "missing_first":
        del row["gender"]
    elif kind == "missing_second":
        del row["lnw"]
    elif kind == "null_first":
        row["gender"] = None
    elif kind == "null_second":
        row["lnw"] = None
    elif kind == "number_first":
        row["gender"] = 1
    elif kind == "number_second":
        row["lnw"] = 1
    elif kind == "unknown_split_name":
        row["Females"] = "invented"
    elif kind == "not_object":
        records[0] = ["not", "an", "object"]
    else:
        raise AssertionError(kind)
    return records


@pytest.mark.parametrize("entry", ("inspect", "people"))
@pytest.mark.parametrize(
    "kind",
    (
        "missing_first",
        "missing_second",
        "null_first",
        "null_second",
        "number_first",
        "number_second",
        "unknown_split_name",
        "not_object",
    ),
)
def test_b4_wrong_row_shape_one_closed_sentence(entry, kind):
    records = _shape_case(kind)
    with pytest.raises(FrameError) as caught:
        if entry == "inspect":
            inspect_people(records)
        else:
            load(records)
    blob = error_chain_text(caught.value)
    assert str(caught.value) == CLOSED_ROW_SHAPE
    for mark in SHAPE_MARKS:
        assert mark not in blob


def test_b4_fields_message_of_pop_muni_stays():
    from eii_custodian.publicdata.frame.mapping import (
        POP_FIELDS,
        fields,
        inspect_source,
    )

    row = {
        "year": "2020",
        "municipality": "Invented municipality",
        "lbldy": "بلدية تجريبية",
        "indicator": "Invented indicator",
        "lmw_shr": "مؤشر تجريبي",
        "count": "12",
    }
    expected = "pop_muni: field count must be int"
    with pytest.raises(FrameError) as caught:
        fields(row, POP_FIELDS, "pop_muni")
    assert str(caught.value) == expected
    with pytest.raises(FrameError) as inspected:
        inspect_source("pop_muni", [row])
    assert str(inspected.value) == expected
    planted = dict(row)
    planted["count"] = 12
    del planted["year"]
    with pytest.raises(FrameError) as missing:
        fields(planted, POP_FIELDS, "pop_muni")
    assert str(missing.value) == (
        "pop_muni: missing fields ['year']; unknown fields []"
    )


PEOPLE_TABLE_FAULTS = (
    pytest.param("unit", "households", "unit", id="unit"),
    pytest.param("source_id", "invented_other_source", "source", id="source"),
    pytest.param("period", "2014", "year", id="year"),
    pytest.param("repeat", None, "repeated cell", id="repeated-cell"),
    pytest.param(
        "household_type",
        "invented_household_type",
        "household type refused",
        id="household-type",
    ),
)


def faulted_people_rows(rows, field, value):
    changed = deepcopy(rows)
    if field == "repeat":
        changed.append(deepcopy(changed[0]))
    elif field == "missing_column":
        del changed[0][value]
    else:
        changed[0][field] = value
    return changed


@pytest.mark.parametrize(
    "field,value,reason",
    [
        pytest.param(None, None, "missing table", id="missing-table"),
        pytest.param("extra", "invented", "census night columns", id="extra-column"),
        pytest.param(
            "missing_column", "value", "census night columns", id="missing-column"
        ),
        pytest.param(
            "municipality_code",
            "INV-MUNI-ABSENT",
            "unknown geography key",
            id="geography",
        ),
        *PEOPLE_TABLE_FAULTS,
    ],
)
def test_validate_people_table_refuses_each_fault(field, value, reason):
    from eii_custodian.publicdata.frame.census_people import validate_people_table

    rows, _report = load(invented_file())
    tables = {} if field is None else {TABLE: faulted_people_rows(rows, field, value)}
    returned = None
    try:
        validate_people_table(tables, {code for _en, _ar, code in PLACES})
    except Exception as refusal:
        returned = refusal
    assert type(returned) is FrameError
    assert str(returned) == f"{TABLE}: {reason}"


def test_validate_people_table_accepts_good_table():
    from eii_custodian.publicdata.frame.census_people import validate_people_table

    rows, _report = load(invented_file())
    tables = {TABLE: rows}
    before = deepcopy(tables)
    assert validate_people_table(tables, {code for _en, _ar, code in PLACES}) is None
    assert tables == before


@pytest.mark.parametrize("field,value,reason", PEOPLE_TABLE_FAULTS)
def test_frame_build_refuses_faulted_people_table(
    tmp_path, monkeypatch, field, value, reason
):
    from eii_custodian.publicdata.frame import live

    def faulty_people(*args, **kwargs):
        rows, report = people_rows(*args, **kwargs)
        return faulted_people_rows(rows, field, value), report

    monkeypatch.setattr(live, "people_rows", faulty_people)
    with pytest.raises(FrameError) as caught:
        run_invented_people_frame(tmp_path, people_rows=invented_frame_source_rows())
    assert str(caught.value) == f"{TABLE}: {reason}"
