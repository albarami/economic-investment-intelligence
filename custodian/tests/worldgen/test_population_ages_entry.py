"""Residents by age and by sex as a computed entry; invented counts (S4-T07)."""

from __future__ import annotations

import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.test_sealed_world_manifest import anchor

from eii_custodian.mobility.inputs import fold_age, fold_gender
from eii_custodian.mobility.models import AgeCount, GenderCount
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.worldgen.calibration import (
    computed,
    population_ages,
    public_entries,
)
from eii_custodian.worldgen.calibration.manifest import validate_manifest
from eii_custodian.worldgen.computed_run import run_computed
from eii_custodian.worldgen.sealed import canonical

ROOT = repository_root(Path(__file__))
REVIEW = ROOT / "custodian/publicdata/review"
LINE = "mob.split_anchor.population_age_sex"
REGISTRY = {entry.key: entry for entry in load_registry()}
SLUG = "population-by-municipality-and-age-groups-december-2020"
KEYS = tuple(f"pop_muni_age_sex/{sex}-{SLUG}" for sex in ("females", "males"))
# The spellings and labels of the source; the two files differ in both.
PLACES = {
    "1": ("Doha", "الدوحة"),
    "2": ("Al Rayyan", "الريان"),
    "3": ("Al Wakra", "الوكرة"),
    "4": ("Umm Salal", "أم صلال"),
    "5": ("Al Dayyan", "الظعاين"),
    "6": ("Al Khor", "الخور"),
    "7": ("Al Shamal", "الشمال"),
    "8": ("Al Sheehaniya", "الشيحانية"),
}
LABELS = ("0", "1 - 4", "5 - 9", *(f"{low} - {low + 4}" for low in range(10, 80, 5)))
AGES = ("0-0", "1-4", "5-9", *(f"{low}-{low + 4}" for low in range(10, 80, 5)), "80+")
# Invented: municipality m, age group at place a (0 to 17):
# m + a women and 10 * m men. So age a of municipality 1 has 1 + a + 10 residents;
# its women are 18 * 1 + (0 + ... + 17) = 171 and its men 18 * 10 = 180.
WOMEN = {code: 18 * int(code) + 153 for code in PLACES}
MEN = {code: 180 * int(code) for code in PLACES}


def table(sex, year="2020", more=0):
    last, twin = ("80 +", "80 +") if sex == "female" else ("80 and Over", "80 فأكثر")
    rows = []
    for code, (english, arabic) in PLACES.items():
        for place, label in enumerate((*LABELS, last)):
            name = "AL Khor" if sex == "female" and code == "6" else english
            count = int(code) + place if sex == "female" else 10 * int(code)
            row = {
                "age_groups_in_years": label,
                "fy_t_l_mr_blsnwt": twin if label == last else label,
                "municipality": name,
                "lbldy": arabic,
                "value": count + more,
            }
            if sex == "female":
                row |= {"years": year, "geo_point": None, "geo_shape": {"of": "it"}}
            else:
                row |= {"year": year}
            rows.append(row)
    return rows


def tables():
    """The year of the entry, and a later and an earlier one with other counts."""
    return tuple(
        [*table(sex, "2023", 7), *table(sex), *table(sex, "2014", 3)]
        for sex in ("female", "male")
    )


def files_for(both=None, *, body=None, digest=None):
    handed = []
    for number, key in enumerate(KEYS):
        entry = REGISTRY[key]
        payload = json.dumps((both or tables())[number]).encode()
        if body is not None and number == 1:
            payload = body
        held = replace(
            anchor("pop_muni_age_sex"),
            publisher=entry.publisher,
            dataset=entry.title_en,
            url=entry.url,
            payload=payload,
            sha256=digest or sha256_hex(payload),
        )
        fields = ("source_id", "publisher", "dataset", "url", "licence")
        receipt = {
            name: getattr(held, name) for name in (*fields, "retrieved_on", "sha256")
        }
        handed.append((entry, replace(held, receipt=canonical(receipt))))
    return tuple(handed)


def reviewed_bytes(**changed):
    held = json.loads(population_ages.ages_reviewed_bytes(REVIEW))
    return json.dumps({**held, **changed}, ensure_ascii=False).encode()


def compute(both=None, reviewed=None, files=None, years=()):
    return population_ages.population_by_age_and_sex(
        files_for(both) if files is None else files,
        years,
        reviewed_bytes() if reviewed is None else reviewed,
    )


def refuse(word, **given):
    with pytest.raises(ValueError, match=rf"^{word}$") as caught:
        compute(**given)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def expected():
    rows = []
    for code in PLACES:
        rows += [
            (f"{code} {age}", 11 * int(code) + place) for place, age in enumerate(AGES)
        ]
        rows += [(f"{code} female", WOMEN[code]), (f"{code} male", MEN[code])]
    return tuple(rows)


def test_p1_counts_of_2020_by_hand():
    found = compute()
    assert found == expected()
    held = dict(found)
    assert held["1 0-0"] == 11
    assert held["1 80+"] == 28
    assert held["1 female"] == 171
    assert held["1 male"] == 180
    assert all(type(count) is int for _label, count in found)


def test_p2_ages_and_sexes_count_the_same_people():
    held = dict(compute())
    for code in PLACES:
        by_age = sum(held[f"{code} {age}"] for age in AGES)
        assert by_age == held[f"{code} female"] + held[f"{code} male"]


def test_p3_no_row_names_an_age_and_a_sex_together():
    for label, _count in compute():
        _code, part = label.split(" ")
        assert part in (*AGES, "female", "male")


def test_p4_the_movement_reads_every_age_and_sex():
    split = [(*label.split(" "), Decimal(count)) for label, count in compute()]
    ages = fold_age(
        tuple(AgeCount(part, n, code) for code, part, n in split if part in AGES)
    )
    sexes = fold_gender(
        tuple(GenderCount(part, n, code) for code, part, n in split if part not in AGES)
    )
    assert sorted(ages) == sorted(sexes) == sorted(PLACES)
    # Under fifteen: the first four places, 11 + 12 + 13 + 14 in municipality 1.
    assert ages["1"]["other"] == 50
    assert sum(ages["1"].values()) == 171 + 180
    assert sexes["1"] == {"female": 171, "male": 180}


def test_p5_the_order_of_rows_changes_nothing():
    assert compute(tuple(rows[::-1] for rows in tables())) == expected()


@pytest.mark.parametrize("number", [0, 1], ids=["women", "men"])
@pytest.mark.parametrize(
    "change",
    [
        {"municipality": "Invented place"},
        {"lbldy": "الريان"},
        {"age_groups_in_years": "81 +"},
        {"fy_t_l_mr_blsnwt": "1 - 4"},
        {"value": -1},
        {"value": 1.5},
        {"value": None},
        {"value": "7"},
        {"more": 1},
    ],
    ids=lambda change: "-".join(f"{key} {value}" for key, value in change.items()),
)
def test_p6_a_row_that_does_not_fit_refuses(number, change):
    both = tables()
    place = len(table("male"))  # the first row of the year 2020: Doha, age 0
    both[number][place] = {**both[number][place], **change}
    refuse("public_computation", both=both)


@pytest.mark.parametrize("number", [0, 1], ids=["women", "men"])
def test_p7_a_row_missing_or_twice_refuses(number):
    place = len(table("male"))
    for change in ("missing", "twice", "no year"):
        both = tables()
        if change == "missing":
            del both[number][place]
        elif change == "twice":
            both[number].append(both[number][place])
        else:
            both[number][:] = both[number][:place]
        refuse("public_computation", both=both)


def test_p8_the_two_files_in_their_order_and_nothing_else():
    women, men = files_for()
    for files in ((), (women,), (men, women), (women, women), (women, men, men)):
        refuse("public_files", files=files)
    refuse("public_files", files=[women, men])
    refuse("public_files", files=(women, 1))
    other = (replace(men[0], source_id="pop_muni"), men[1])
    refuse("public_files", files=(women, other))
    # The bodies exchanged under the right names: the year columns tell them apart.
    swapped = ((women[0], men[1]), (men[0], women[1]))
    refuse("public_computation", files=swapped)


def test_p9_a_changed_hash_and_a_foreign_form_refuse():
    refuse("public_computation", files=files_for(digest="0" * 63 + "1"))
    for body in (b"[]", b"{}", b"[1]", b"x"):
        refuse("public_computation", files=files_for(body=body))


@pytest.mark.parametrize("years", [(2020,), [], None])
def test_p10_no_years_are_taken(years):
    refuse("public_years", years=years)


def test_p11_the_reviewed_list_has_one_form():
    held = json.loads(population_ages.ages_reviewed_bytes(REVIEW))
    ages, names = held["ages"], held["names"]
    for wrong in (
        b"",
        b"[]",
        "text",
        reviewed_bytes(more=1),
        reviewed_bytes(ages=[]),
        reviewed_bytes(ages=ages[1:]),
        reviewed_bytes(ages=[*ages, ages[0]]),
        reviewed_bytes(ages=[*ages, ["81 +", "81+"]]),
        reviewed_bytes(names=[pair for pair in names if pair[1] != "7"]),
        reviewed_bytes(names=[*names, ["Invented place", "9"]]),
        # The same spelling for another municipality of the list.
        reviewed_bytes(
            names=[*names, [names[0][0], "1" if names[0][1] != "1" else "2"]]
        ),
    ):
        refuse("public_reviewed", reviewed=wrong)


def test_p12_missing_review_files_refuse(tmp_path):
    with pytest.raises(ValueError, match=r"^public_reviewed$"):
        population_ages.ages_reviewed_bytes(tmp_path)


def test_p13_the_row_runs_the_whole_way_and_stays_off():
    table_of = public_entries.PUBLIC_ENTRIES
    row = next(row for row in table_of if row.key == LINE)
    assert row.function is population_ages.population_by_age_and_sex
    assert row.source_keys == ("pop_muni_age_sex",)
    assert row.file_keys == KEYS
    assert row.source_ids == ("S1",)
    assert row.needs_complete_years is False
    assert computed.COMPUTED == ()
    files = files_for()
    manifest = validate_manifest(
        yaml.safe_dump(
            {
                LINE: {
                    "status": "ANCHORED",
                    "computed_by": "population_by_age_and_sex",
                    "computed_version": "v1",
                    "source_keys": ["pop_muni_age_sex"],
                    "source_ids": ["S1"],
                    "unit": "persons",
                    "rule": "Residents of 2020 by age and by sex, two files.",
                }
            }
        ).encode(),
        tuple(source for _entry, source in files),
        table_of,
    )
    reviewed = {"population_by_age_and_sex": reviewed_bytes()}
    (result,) = run_computed(manifest, files[::-1], reviewed, table_of)
    assert result.value == expected()
    assert [source.sha256 for source in result.record.sources] == [
        source.sha256 for _entry, source in files
    ]
    assert result.record.reviewed_list_sha256 == sha256_hex(reviewed_bytes())
