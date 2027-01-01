"""Invented hotel-facility shares; committed reviewed lists, no held public file."""

from __future__ import annotations

import json
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.test_sealed_world_manifest import anchor
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.mobility.visitors import project_hotels
from eii_custodian.publicdata.additions.municipal import parse_hotels
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.frame.crosswalk import read_csv
from eii_custodian.worldgen.calibration import computed, hotel_shares, public_entries
from eii_custodian.worldgen.calibration.hotel_figures import municipal_hotel_shares
from eii_custodian.worldgen.calibration.manifest import validate_manifest
from eii_custodian.worldgen.computed_run import run_computed
from eii_custodian.worldgen.sealed import canonical

ROOT = repository_root(Path(__file__))
REVIEW = ROOT / "custodian/publicdata/review"
KEY = "hotels_muni/hotels-and-hotel-apartments-by-municipality"
# Committed spellings, invented counts. Codes follow the names file.
SPELLINGS = (
    ("Doha", "الدوحة", "1"),
    ("Al Rayyan", "الريان", "2"),
    ("Al Wakrah", "الوكرة", "3"),
    ("Umm Salal", "أم صلال", "4"),
    ("Al Daayen", "الظعاين", "5"),
    ("Al Khor", "الخور", "6"),
    ("Al Shamal", "الشمال", "7"),
    ("Al Sheehaniya", "الشحانية", "8"),
)
TYPES = (("Hotels", "الفنادق"), ("Hotel Apartments", "الشقق الفندقية"))
# Latest year 2032, both types. Earlier year 2031 is complete and different.
# Code 1: 3+1=4; 2: 2+2=4; 3: 1+1=2; 4: 0+0=0; 5: 5+0=5; 6: 1+3=4; 7: 2+1=3; 8: 0+2=2.
# Total facilities 4+4+2+0+5+4+3+2 = 24. Shares 4/24, 4/24, 2/24, 0/24, 5/24, 4/24, 3/24, 2/24.
LATEST = {
    "1": (3, 1),
    "2": (2, 2),
    "3": (1, 1),
    "4": (0, 0),
    "5": (5, 0),
    "6": (1, 3),
    "7": (2, 1),
    "8": (0, 2),
}
EARLIER = {code: (9, 9) for _en, _ar, code in SPELLINGS}
EXPECTED = (
    ("1", Fraction(4, 24)),
    ("2", Fraction(4, 24)),
    ("3", Fraction(2, 24)),
    ("4", Fraction(0, 24)),
    ("5", Fraction(5, 24)),
    ("6", Fraction(4, 24)),
    ("7", Fraction(3, 24)),
    ("8", Fraction(2, 24)),
)
UNIT = "share of facilities (hotels and hotel apartments), not rooms or guests"
INDEX = ("municipality_code", tuple(sorted({code for _en, _ar, code in SPELLINGS})))


def hotel_entry():
    return next(row for row in load_registry() if row.key == KEY)


def reviewed_bytes():
    return hotel_shares.hotel_reviewed_bytes(REVIEW)


def source_row(year, english, arabic, facility, arabic_type, number):
    return {
        "year": year,
        "municipality": english,
        "lbldy": arabic,
        "facility_type": facility,
        "nw_lmnsh": arabic_type,
        "number": number,
    }


def table(latest=None, earlier=None, years=("2031", "2032")):
    latest = LATEST if latest is None else latest
    earlier = EARLIER if earlier is None else earlier
    rows = []
    counts = {"2031": earlier, "2032": latest}
    for year in years:
        year_counts = counts[year]
        for english, arabic, code in SPELLINGS:
            hotels, apartments = year_counts[code]
            rows.append(source_row(year, english, arabic, *TYPES[0], hotels))
            rows.append(source_row(year, english, arabic, *TYPES[1], apartments))
    return rows


def encoded(rows):
    body = json.dumps(rows, ensure_ascii=False, separators=(",", ":")).encode()
    return body, sha256_hex(body)


def files_for(rows=None, *, body=None, digest=None):
    payload, hashed = encoded(table() if rows is None else rows)
    if body is not None:
        payload = body
    if digest is None:
        digest = hashed if body is None else sha256_hex(payload)
    entry = hotel_entry()
    source = replace(
        anchor(entry.source_id),
        publisher=entry.publisher,
        dataset=entry.title_en,
        payload=payload,
        sha256=digest,
    )
    fields = {
        "source_id": source.source_id,
        "publisher": source.publisher,
        "dataset": source.dataset,
        "url": source.url,
        "licence": source.licence,
        "retrieved_on": source.retrieved_on,
        "sha256": source.sha256,
    }
    return ((entry, replace(source, receipt=canonical(fields))),)


_DEFAULT = object()


def compute(rows=None, reviewed=_DEFAULT, years=(), files=_DEFAULT):
    return hotel_shares.hotel_share_by_municipality(
        files_for(rows) if files is _DEFAULT else files,
        years,
        reviewed_bytes() if reviewed is _DEFAULT else reviewed,
    )


def refuse(reason, rows=None, reviewed=_DEFAULT, years=(), files=_DEFAULT):
    with pytest.raises(ValueError, match=rf"^{reason}$") as caught:
        compute(rows, reviewed, years, files)
    assert caught.value.args == (reason,)
    assert caught.value.__cause__ is caught.value.__context__ is None
    return caught.value


def test_reviewed_bytes_are_sorted_and_stable():
    first = hotel_shares.hotel_reviewed_bytes(REVIEW)
    second = hotel_shares.hotel_reviewed_bytes(REVIEW)
    assert first == second
    loaded = json.loads(first)
    assert set(loaded) == {"names", "facility_pairs"}
    assert loaded["names"] == sorted(loaded["names"])
    assert loaded["facility_pairs"] == sorted(loaded["facility_pairs"])
    assert loaded["facility_pairs"] == [
        ["Hotel Apartments", "الشقق الفندقية"],
        ["Hotels", "الفنادق"],
    ]


def test_index_matches_the_names_file():
    codes = []
    for row in read_csv(REVIEW / "municipality_names.csv"):
        if row["municipality_code"] not in codes:
            codes.append(row["municipality_code"])
    row = next(
        item
        for item in public_entries.PUBLIC_ENTRIES
        if item.key == "mob.visitor_share_by_municipality"
    )
    assert row.result == ("municipality_code", tuple(sorted(set(codes))))
    names = json.loads(reviewed_bytes())["names"]
    assert {code for _spelling, code in names} == set(row.result[1])


def test_ready_row_stays_off_the_computed_table():
    row = next(
        item
        for item in public_entries.PUBLIC_ENTRIES
        if item.key == "mob.visitor_share_by_municipality"
    )
    assert row.computed_by == "municipal_hotel_shares"
    assert row.version == "v1"
    assert row.function is hotel_shares.hotel_share_by_municipality
    assert row.source_keys == ("hotels_muni",)
    assert row.source_ids == ("S39",)
    assert row.unit == UNIT
    assert row.result == INDEX
    assert row.needs_complete_years is False
    assert computed.COMPUTED == ()


def test_worked_shares_sum_to_one():
    result = compute()
    assert result == EXPECTED
    assert sum((share for _code, share in result), Fraction(0)) == 1
    assert all(type(share) is Fraction for _code, share in result)


def test_same_shares_as_the_release_build():
    rows = table()
    parsed = parse_hotels(
        hotel_entry(),
        rows,
        {"retrieved_utc": "2026-11-19", "sha256": "ab" * 32},
        yaml.safe_load(
            (REVIEW / "additions_municipal.yaml").read_text(encoding="utf-8")
        ),
        {"frame": REVIEW, "review": REVIEW},
    )
    released = municipal_hotel_shares(project_hotels(parsed.rows)).shares
    assert compute(rows) == released


def test_run_computed_whole_way():
    ((entry, source),) = files_for()
    # The runner admits a file by Entry.key; this registry key differs from
    # source_id, so the invented run hands the source_id as the key.
    files = ((replace(entry, key=entry.source_id), source),)
    reviewed = reviewed_bytes()
    manifest = validate_manifest(
        yaml.safe_dump(
            {
                "mob.visitor_share_by_municipality": {
                    "status": "ANCHORED",
                    "computed_by": "municipal_hotel_shares",
                    "computed_version": "v1",
                    "source_keys": ["hotels_muni"],
                    "source_ids": ["S39"],
                    "unit": UNIT,
                    "rule": "Latest year, both facility types, as shares of facilities.",
                }
            }
        ).encode(),
        (files[0][1],),
        public_entries.PUBLIC_ENTRIES,
    )
    result = run_computed(
        manifest,
        files,
        {"municipal_hotel_shares": reviewed},
        public_entries.PUBLIC_ENTRIES,
    )[0]
    # Same invented counts as EXPECTED: 4,4,2,0,5,4,3,2 over 24.
    assert result.value == EXPECTED
    assert sum((share for _code, share in result.value), Fraction(0)) == 1
    assert result.record.sources[0].retrieved_on == files[0][1].retrieved_on
    assert "T" not in result.record.sources[0].retrieved_on
    assert result.record.sources[0].sha256 == files[0][1].sha256
    assert result.record.reviewed_list_sha256 == sha256_hex(reviewed)


def test_lineage_uses_the_retrieval_day_and_handed_hash(monkeypatch):
    files = files_for()
    payload = files[0][1].payload
    captured = []
    original = project_hotels

    def capture(parsed):
        captured.extend(parsed)
        return original(parsed)

    monkeypatch.setattr(hotel_shares, "project_hotels", capture)
    compute(files=files)
    assert captured
    assert {row["retrieved_utc"] for row in captured} == {files[0][1].retrieved_on}
    assert {row["sha256"] for row in captured} == {sha256_hex(payload)}
    assert {row["publisher"] for row in captured} == {files[0][1].publisher}
    assert {row["licence_id"] for row in captured} == {files[0][1].licence}
    assert {row["source_key"] for row in captured} == {KEY}
    assert all("T" not in str(row["retrieved_utc"]) for row in captured)
    assert sha256_hex(payload) == files[0][1].sha256


@given(st.permutations(tuple(range(32))), st.integers(min_value=1, max_value=5))
@settings(deadline=None)
def test_order_and_common_scale_leave_shares(order, scale):
    rows = table()
    shuffled = [rows[index] for index in order]
    scaled = [{**row, "number": row["number"] * scale} for row in shuffled]
    assert compute(scaled) == EXPECTED


@pytest.mark.parametrize("count", [0, 2])
def test_number_of_files(count):
    refuse("public_files", files=files_for() * count)


@pytest.mark.parametrize("files", [None, [], (None,), ((None, None),), ((),)])
def test_file_shape(files):
    refuse("public_files", files=files)


def test_file_pair_has_exactly_two_members():
    pair = (*files_for()[0], "SYN-extra")
    refuse("public_files", files=(pair,))


@pytest.mark.parametrize("years", [(2031,), [], None])
def test_years_refused(years):
    refuse("public_years", years=years)


@pytest.mark.parametrize(
    "reviewed",
    [
        None,
        "SYN-list",
        b"[]",
        b"{}",
        '{"names":[],"facility_pairs":[["Hotels","الفنادق"]]}'.encode(),
        b'{"names":[["Doha","1"]],"facility_pairs":[]}',
        '{"names":[["","1"]],"facility_pairs":[["Hotels","الفنادق"]]}'.encode(),
        '{"names":[["Doha",""]],"facility_pairs":[["Hotels","الفنادق"]]}'.encode(),
        '{"names":[["Doha","1"],["Doha","2"]],"facility_pairs":[["Hotels","الفنادق"]]}'.encode(),
        '{"names":[["Doha","1"]],"facility_pairs":[["Hotels","الفنادق"],["Hotels","الفنادق"]]}'.encode(),
        '{"names":[["Doha","1"]],"facility_pairs":[["Hotels","الفنادق"]],"extra":1}'.encode(),
        '{"names":[["Doha","1"]],"names":[["Al Rayyan","2"]],"facility_pairs":[["Hotels","الفنادق"]]}'.encode(),
        b"{",
        b"[\xff]",
    ],
)
def test_reviewed_form(reviewed):
    refuse("public_reviewed", reviewed=reviewed)


def test_hash_is_compared_before_parse(monkeypatch):
    ((entry, source),) = files_for()
    parsed = []
    whole = hotel_shares.json_body

    def watched(body):
        parsed.append(body)
        return whole(body)

    monkeypatch.setattr(hotel_shares, "json_body", watched)
    refuse(
        "public_computation",
        files=((entry, replace(source, sha256="cd" * 32)),),
    )
    other = json.dumps(table()[::-1], ensure_ascii=False).encode()
    refuse(
        "public_computation",
        files=((entry, replace(source, payload=other)),),
    )
    # The reviewed lists alone were parsed, never the file with the wrong sum.
    assert set(parsed) == {reviewed_bytes()}
    assert compute(files=((entry, source),)) == EXPECTED
    assert source.payload in parsed


def test_missing_count_in_the_latest_year():
    rows = table()
    rows[-1] = {**rows[-1], "number": None}
    refuse("public_computation", rows)


def test_blank_count_in_the_latest_year():
    rows = table()
    rows[-1] = {**rows[-1], "number": ""}
    refuse("public_computation", rows)


def test_missing_count_in_an_earlier_year():
    rows = table()
    rows[0] = {**rows[0], "number": None}
    refuse("public_computation", rows)


def test_negative_count_refuses():
    rows = table()
    rows[-1] = {**rows[-1], "number": -1}
    refuse("public_computation", rows)


def test_bool_count_refuses():
    rows = table()
    rows[-1] = {**rows[-1], "number": True}
    refuse("public_computation", rows)


def test_fractional_count_refuses():
    rows = table()
    rows[-1] = {**rows[-1], "number": 1.5}
    refuse("public_computation", rows)


def test_one_code_without_rows_in_the_latest_year():
    rows = [
        row
        for row in table()
        if not (row["year"] == "2032" and row["municipality"] == "Doha")
    ]
    refuse("public_computation", rows)


def test_one_code_with_one_type_in_the_latest_year():
    rows = [
        row
        for row in table()
        if not (
            row["year"] == "2032"
            and row["municipality"] == "Doha"
            and row["facility_type"] == "Hotel Apartments"
        )
    ]
    refuse("public_computation", rows)


def test_apartments_alone_still_count():
    latest = dict(LATEST)
    latest["1"] = (0, 4)
    result = compute(table(latest=latest))
    # Code 1 still holds 4 facilities: 0 hotels + 4 apartments. Total remains 24.
    assert result[0] == ("1", Fraction(4, 24))
    assert sum((share for _code, share in result), Fraction(0)) == 1


def test_written_zero_is_a_true_zero():
    result = compute()
    assert result[3] == ("4", Fraction(0))


def test_earlier_year_may_miss_a_row():
    rows = [
        row
        for row in table()
        if not (row["year"] == "2031" and row["municipality"] == "Doha")
    ]
    assert compute(rows) == EXPECTED


def test_latest_year_is_the_greatest_year():
    latest = dict(LATEST)
    earlier = {code: (0, 1) for _en, _ar, code in SPELLINGS}
    result = compute(table(latest=latest, earlier=earlier))
    # Latest year keeps EXPECTED. Earlier year is equal shares of apartments only.
    # Adding both years would move every share; taking 2031 would give 1/8 each.
    assert result == EXPECTED
    assert result != tuple((code, Fraction(1, 8)) for _en, _ar, code in SPELLINGS)


def test_unknown_municipality_refuses():
    rows = table()
    rows[-1] = {**rows[-1], "municipality": "SYN-unknown"}
    refuse("public_computation", rows)


def test_two_names_that_lead_to_two_codes():
    rows = table()
    rows[-1] = {**rows[-1], "lbldy": "الريان"}
    refuse("public_computation", rows)


def test_pair_that_is_not_in_the_list():
    rows = table()
    rows[-1] = {**rows[-1], "nw_lmnsh": "الفنادق"}
    refuse("public_computation", rows)


def test_unknown_english_type_refuses():
    rows = table()
    rows[-1] = {**rows[-1], "facility_type": "Rooms", "nw_lmnsh": "غرف"}
    refuse("public_computation", rows)


def test_refusal_names_no_municipality():
    rows = table()
    rows[-1] = {**rows[-1], "municipality": "SYN-secret-place"}
    error = refuse("public_computation", rows)
    text = f"{error!s}{error!r}{error.args}{error.__cause__}{error.__context__}"
    assert "SYN-secret-place" not in text
    assert "Doha" not in text
    assert "secret" not in text


def test_wrong_source_entry_refuses():
    ((entry, source),) = files_for()
    refuse("public_computation", files=((replace(entry, source_id="other"), source),))


@pytest.mark.parametrize(
    "digits", ["\u0660\u0661\u0662\u0663", "\u06f0\u06f1\u06f2\u06f3"]
)
def test_an_earlier_year_in_other_digits_refuses(digits):
    """2031 in Arabic digits sorts after 2032 as text and would give its shares."""
    written = "".join(digits[int(figure)] for figure in "2031")
    assert int(written) == 2031
    assert max(written, "2032") == written
    earlier = {code: (0, 1) for _en, _ar, code in SPELLINGS}
    rows = table(earlier=earlier)
    changed = [
        row | {"year": written} if row["year"] == "2031" else row for row in rows
    ]
    assert compute(rows) == EXPECTED
    refuse("public_computation", changed)


@pytest.mark.parametrize("number", ["1e9999999999999999999", "0.1e9999999999999999999"])
def test_a_number_beyond_every_size_refuses(number):
    body = encoded(table())[0].replace(b'"number":3', b'"number":' + number.encode(), 1)
    assert number.encode() in body
    refuse("public_computation", files=files_for(body=body))
    lists = json.loads(reviewed_bytes())
    text = json.dumps(lists)[:-1] + ', "more": ' + number + "}"
    refuse("public_reviewed", reviewed=text.encode())


def test_reviewed_bytes_refuse_a_conflict(tmp_path):
    folder = tmp_path / "review"
    folder.mkdir()
    (folder / "municipality_names.csv").write_text(
        "name,municipality_code\nSYN-A,1\nSYN-A,2\n", encoding="utf-8"
    )
    (folder / "additions_municipal.yaml").write_text(
        (REVIEW / "additions_municipal.yaml").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match=r"^public_reviewed$"):
        hotel_shares.hotel_reviewed_bytes(folder)


def test_reviewed_bytes_refuse_a_blank_pair(tmp_path):
    folder = tmp_path / "review"
    folder.mkdir()
    (folder / "municipality_names.csv").write_text(
        (REVIEW / "municipality_names.csv").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    document = yaml.safe_load(
        (REVIEW / "additions_municipal.yaml").read_text(encoding="utf-8")
    )
    document["facility_pairs"] = [["Hotels", ""]]
    (folder / "additions_municipal.yaml").write_text(
        yaml.safe_dump(document, allow_unicode=True), encoding="utf-8"
    )
    with pytest.raises(ValueError, match=r"^public_reviewed$"):
        hotel_shares.hotel_reviewed_bytes(folder)


@pytest.mark.parametrize(
    "line", [",1", "   ,1", "SYN-A,", "SYN-A,  ", "SYN-A", "SYN-A,1,1"]
)
def test_reviewed_bytes_refuse_a_blank_name_or_code(tmp_path, line):
    folder = tmp_path / "review"
    folder.mkdir()
    (folder / "municipality_names.csv").write_text(
        f"name,municipality_code\nSYN-B,1\n{line}\n", encoding="utf-8"
    )
    (folder / "additions_municipal.yaml").write_text(
        (REVIEW / "additions_municipal.yaml").read_text(encoding="utf-8"),
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match=r"^public_reviewed$"):
        hotel_shares.hotel_reviewed_bytes(folder)


def test_a_place_and_type_twice_in_the_latest_year_refuses():
    rows = table()
    latest = next(row for row in rows if row["year"] == "2032")
    refuse("public_computation", [*rows, dict(latest)])
    # A place that the table writes twice with a true zero changes no share and
    # is still refused: one of the two rows is wrong and nobody knows which.
    refuse("public_computation", [*rows, {**latest, "number": 0}])


def test_another_dataset_of_the_same_source_refuses():
    entry, source = files_for()[0]
    other = replace(entry, key=f"{entry.source_id}/another-table")
    refuse("public_computation", files=((other, source),))
