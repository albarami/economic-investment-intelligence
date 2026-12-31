"""The month shape of museum visits as a computed entry; invented visits (S4-T07)."""

from __future__ import annotations

import json
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.visitor_fixtures import MONTH_NAMES
from custodian.tests.worldgen.test_sealed_world_manifest import anchor

from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.worldgen.calibration import computed, month_shape, public_entries
from eii_custodian.worldgen.calibration.manifest import validate_manifest
from eii_custodian.worldgen.computed_run import ComputedRunError, run_computed
from eii_custodian.worldgen.sealed import canonical

ROOT = repository_root(Path(__file__))
KEY = "visits_museum/visitors-of-museums-and-exhibition-by-month-and-museum"
LINE = "mob.visitor_month_shape"
MONTHS = tuple(f"{month:02d}" for month in range(1, 13))
UNIT = "share of the visits of a year"
CLOSURE = {
    "year": 2030,
    "venue": "Invented Hall",
    "publisher": "Invented Paper",
    "page": "https://example.invalid/closed",
    "read_on": "2026-12-30",
    "words": "closed until further notice",
    "dated_by": "the invented page",
}
REVIEWED = {
    "excluded_years": [2029],
    "closures": [CLOSURE],
    "missing_forms": ["-", "shut"],
    "venues": [
        ["Hall A", "venue:visits_museum:1"],
        ["قاعة أ", "venue:visits_museum:1"],
        ["Hall B", "venue:visits_museum:2"],
        ["قاعة ب", "venue:visits_museum:2"],
    ],
}
HALLS = {"A": ("Hall A", "قاعة أ"), "B": ("Hall B", "قاعة ب")}
# Each hall has 1 visit in every month. In January hall A has more, by year:
#   2031: A 13, so January 14 of 14 + 11 * 2 = 36; every other month 2/36 = 1/18.
#   2032: A 1, so every month 2 of 24 = 1/12.
#   2033: A 37, so January 38 of 38 + 22 = 60; every other month 2/60 = 1/30.
# January: (14/36 + 1/12 + 38/60) / 3 = (70 + 15 + 114) / 540 = 199/540.
# Another month: (1/18 + 1/12 + 1/30) / 3 = (10 + 15 + 6) / 540 = 31/540.
JANUARY = {2031: 13, 2032: 1, 2033: 37}
YEARS = (2031, 2032, 2033)
EXPECTED = (
    ("01", Fraction(199, 540)),
    *((month, Fraction(31, 540)) for month in MONTHS[1:]),
)


def museum_entry():
    return next(row for row in load_registry() if row.key == KEY)


def visit(year, month, hall, number):
    english, arabic = HALLS[hall]
    return {
        "month": MONTH_NAMES[month - 1],
        "year": str(year),
        "museum": english,
        "lmthf": arabic,
        "number": number,
    }


def table(january=None):
    january = JANUARY if january is None else january
    return [
        visit(
            year, month, hall, str(january[year] if month == 1 and hall == "A" else 1)
        )
        for year in january
        for month in range(1, 13)
        for hall in HALLS
    ]


def reviewed_bytes(**changed):
    return json.dumps({**REVIEWED, **changed}, ensure_ascii=False).encode()


def files_for(rows=None, *, body=None, digest=None, entry=None):
    payload = body
    if payload is None:
        payload = json.dumps(table() if rows is None else rows).encode()
    entry = museum_entry() if entry is None else entry
    source = replace(
        anchor("visits_museum"),
        publisher=entry.publisher,
        dataset=entry.title_en,
        payload=payload,
        sha256=sha256_hex(payload) if digest is None else digest,
    )
    names = ("source_id", "publisher", "dataset", "url", "licence", "retrieved_on")
    fields = {name: getattr(source, name) for name in (*names, "sha256")}
    return ((entry, replace(source, receipt=canonical(fields))),)


def compute(rows=None, years=YEARS, reviewed=None, files=None):
    return month_shape.visitor_month_shape(
        files_for(rows) if files is None else files,
        years,
        reviewed_bytes() if reviewed is None else reviewed,
    )


def refuse(word, **given):
    with pytest.raises(ValueError, match=rf"^{word}$") as caught:
        compute(**given)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_t1_the_mean_of_the_shares_of_each_year_by_hand():
    found = compute()
    assert found == EXPECTED
    assert sum(share for _month, share in found) == 1
    assert all(type(share) is Fraction for _month, share in found)


def test_t2_a_large_year_weighs_no_more_than_a_small_one():
    rows = [
        {**row, "number": str(int(row["number"]) * 1000)}
        if row["year"] == "2033"
        else row
        for row in table()
    ]
    assert compute(rows) == EXPECTED


def test_t3_the_order_of_rows_and_of_years_changes_nothing():
    assert compute(table()[::-1], years=(2033, 2031, 2032)) == EXPECTED


@pytest.mark.parametrize(
    "years",
    [
        (),
        (2031, 2032),
        (2031, 2032, 2033, 2034),
        (2031, 2032, 2032),
        (*YEARS, 2033),
        [*YEARS],
    ],
)
def test_t4_the_years_must_be_the_answer_of_the_rule(years):
    refuse("public_years", years=years)


@pytest.mark.parametrize("year", [2029, 2030])
def test_t5_an_excluded_year_and_a_closure_year_stay_out(year):
    rows = table({**JANUARY, year: 500})
    assert compute(rows) == EXPECTED
    refuse("public_years", rows=rows, years=(year, *YEARS))


def test_t6_a_year_with_a_missing_month_or_a_note_is_out():
    for number in ("-", "shut"):
        rows = [*table({**JANUARY, 2034: 5})]
        rows[-1] = {**rows[-1], "number": number}
        assert compute(rows) == EXPECTED
        refuse("public_years", rows=rows, years=(*YEARS, 2034))


def test_t7_two_years_are_too_few():
    rows = table({2031: 13, 2032: 1})
    refuse("public_computation", rows=rows, years=(2031, 2032))


@pytest.mark.parametrize(
    "change",
    [
        {"museum": "Hall C"},
        {"lmthf": "قاعة ب"},
        {"number": "closed"},
        {"number": "-3"},
        {"month": "Smarch"},
        {"visitors": "3"},
    ],
)
def test_t8_a_row_that_cannot_be_read_refuses_without_its_text(change):
    rows = table()
    rows[0] = {**rows[0], **change}
    refuse("public_computation", rows=rows)


def test_t9_a_month_twice_refuses():
    refuse("public_computation", rows=[*table(), table()[0]])


@pytest.mark.parametrize(
    "body", [b"", b"{}", b"[]", b"[1]", b"not json", b'[{"year": NaN}]']
)
def test_t10_a_body_that_is_no_table_refuses(body):
    refuse("public_computation", files=files_for(body=body))


def test_t11_the_hash_and_the_source_are_checked():
    refuse("public_computation", files=files_for(digest="0" * 63 + "1"))
    other = next(row for row in load_registry() if row.source_id == "visits_phcc")
    refuse("public_computation", files=files_for(entry=other))
    # The same columns under another name are not this table.
    for name in ({"key": "visits_museum/other"}, {"source_id": "visits_phcc"}):
        entry = replace(museum_entry(), **name)
        refuse("public_computation", files=files_for(entry=entry))


@pytest.mark.parametrize("files", [(), [], None, (1,), ((1, 2),)])
def test_t12_one_file_and_no_other_form(files):
    with pytest.raises(ValueError, match=r"^public_files$"):
        month_shape.visitor_month_shape(files, YEARS, reviewed_bytes())
    with pytest.raises(ValueError, match=r"^public_files$"):
        month_shape.visitor_month_shape(files_for() * 2, YEARS, reviewed_bytes())


@pytest.mark.parametrize(
    "changed",
    [
        {"excluded_years": []},
        {"excluded_years": ["2029"]},
        {"closures": [{**CLOSURE, "words": " "}]},
        {"closures": [{k: v for k, v in CLOSURE.items() if k != "page"}]},
        {"closures": [{**CLOSURE, "read_on": "yesterday"}]},
        {"missing_forms": "-"},
        {"missing_forms": []},
        {"missing_forms": ["-", 3]},
        {"venues": []},
        {"venues": [["Hall A"]]},
        {"venues": [["Hall A", " "]]},
        {"venues": [*REVIEWED["venues"], ["Hall A", "venue:visits_museum:2"]]},
        {"more": 1},
    ],
)
def test_t13_the_reviewed_list_has_one_form(changed):
    refuse("public_reviewed", reviewed=reviewed_bytes(**changed))


def test_t14_a_missing_reviewed_list_refuses():
    for reviewed in (b"", b"[]", b"nothing", "text"):
        refuse("public_reviewed", reviewed=reviewed)
    with pytest.raises(ValueError, match=r"^public_reviewed$"):
        month_shape.visitor_month_shape(files_for(), YEARS, None)


def test_t15_the_reviewed_list_is_what_the_repository_holds():
    review = ROOT / "custodian/publicdata/review"
    years = ROOT / "custodian/worldgen/visitor_years.yaml"
    body = month_shape.month_reviewed_bytes(review, years)
    assert body == month_shape.month_reviewed_bytes(review, years)
    held = json.loads(body)
    named = yaml.safe_load(years.read_text(encoding="utf-8"))
    assert held["excluded_years"] == named["excluded_years"] == [2022]
    assert held["closures"] == named["closures"]
    assert held["missing_forms"][:2] == ["-", "--"]
    assert len(held["missing_forms"]) == 6
    keys = {key for _name, key in held["venues"]}
    assert keys and all(key.startswith("venue:visits_museum:") for key in keys)
    # The real list reads the invented table only when it knows its halls.
    refuse("public_computation", reviewed=body)


def test_t16_an_unreadable_or_unproved_list_refuses(tmp_path):
    review = ROOT / "custodian/publicdata/review"
    held = yaml.safe_load(
        (ROOT / "custodian/worldgen/visitor_years.yaml").read_text(encoding="utf-8")
    )
    held["closures"][0]["words"] = ""
    years = tmp_path / "years.yaml"
    years.write_text(yaml.safe_dump(held), encoding="utf-8")
    with pytest.raises(ValueError, match=r"^public_reviewed$"):
        month_shape.month_reviewed_bytes(review, years)
    with pytest.raises(ValueError, match=r"^public_reviewed$"):
        month_shape.month_reviewed_bytes(tmp_path, tmp_path / "none.yaml")


def declared(years):
    return validate_manifest(
        yaml.safe_dump(
            {
                LINE: {
                    "status": "ANCHORED",
                    "computed_by": "museum_month_shape",
                    "computed_version": "v1",
                    "complete_years": list(years),
                    "source_keys": ["visits_museum"],
                    "source_ids": ["S37"],
                    "unit": UNIT,
                    "rule": "Mean over the complete years of each month's share.",
                }
            }
        ).encode(),
        (files_for()[0][1],),
        public_entries.PUBLIC_ENTRIES,
    )


def test_t17_the_row_runs_the_whole_way_and_stays_off():
    row = next(row for row in public_entries.PUBLIC_ENTRIES if row.key == LINE)
    assert row.function is month_shape.visitor_month_shape
    assert row.result == ("month", MONTHS)
    assert row.needs_complete_years is True
    assert computed.COMPUTED == ()
    files = files_for()  # with the entry of the registry, unchanged
    ((_entry, source),) = files
    reviewed = {"museum_month_shape": reviewed_bytes()}
    table_of = public_entries.PUBLIC_ENTRIES
    (result,) = run_computed(declared(YEARS), files, reviewed, table_of)
    assert result.value == EXPECTED
    assert result.record.sources[0].sha256 == source.sha256
    assert result.record.reviewed_list_sha256 == sha256_hex(reviewed_bytes())
    with pytest.raises(ComputedRunError, match=r"^COMPUTED_FUNCTION$"):
        run_computed(declared((2031, 2032)), files, reviewed, table_of)
