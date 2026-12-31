"""Weekly hours by activity section as a computed entry; invented counts (S4-T07)."""

from __future__ import annotations

import json
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.test_sealed_world_manifest import anchor

from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.worldgen.calibration import computed, public_entries, weekly_hours
from eii_custodian.worldgen.calibration.manifest import validate_manifest
from eii_custodian.worldgen.computed_run import run_computed
from eii_custodian.worldgen.sealed import canonical

ROOT = repository_root(Path(__file__))
LIST = ROOT / "custodian/worldgen/weekly_hours_sections.yaml"
LINE = "mob.weekly_hours_by_activity"
UNIT = "average actual hours in a week for each employed person"
SECTIONS = tuple("BCDEFGHIJKLMNOPQRSU")
# The place of a section gives its invented counts: place 0 (B) has 1 woman at 40
# hours and 3 men at 48; place n has 1 + n women at the same hours and 3 men.
# B: (40 + 144) / 4 = 46. C: (80 + 144) / 5 = 224/5. U, place 18: (760 + 144) / 22 = 452/11.
EXPECTED = tuple(
    (section, Fraction(40 * (1 + place) + 144, 4 + place))
    for place, section in enumerate(SECTIONS)
)


def names():
    """Section to the name in the committed list."""
    held = yaml.safe_load(LIST.read_text(encoding="utf-8"))
    return {section: name for name, section in held["activities"].items()}


def hour_row(activity, category, persons, hours, year="2023"):
    return {
        "year": year,
        "gender": category,
        "ljns": "invented label",
        "economic_activity": activity,
        "lnsht_lqtsdy": "invented label",
        "employed_persons": persons,
        "average_work_hours": hours,
    }


def table():
    rows = []
    for place, section in enumerate(SECTIONS):
        name = names()[section]
        rows.append(hour_row(name, "Females", 1 + place, 40))
        rows.append(hour_row(name, "Males", 3, 48))
        rows.append(hour_row(name, "Females", 500, 10, "2022"))
    return rows


def files_for(rows=None, *, body=None, digest=None):
    payload = body
    if payload is None:
        payload = json.dumps(table() if rows is None else rows).encode()
    entry = next(row for row in load_registry() if row.key == "work_hours_act")
    source = replace(
        anchor("work_hours_act"),
        publisher=entry.publisher,
        dataset=entry.title_en,
        payload=payload,
        sha256=sha256_hex(payload) if digest is None else digest,
    )
    fields = ("source_id", "publisher", "dataset", "url", "licence", "retrieved_on")
    receipt = {name: getattr(source, name) for name in (*fields, "sha256")}
    return ((entry, replace(source, receipt=canonical(receipt))),)


def reviewed_bytes(**changed):
    held = json.loads(weekly_hours.hours_reviewed_bytes(LIST))
    return json.dumps({**held, **changed}, ensure_ascii=False).encode()


def compute(rows=None, reviewed=None, files=None, years=()):
    return weekly_hours.weekly_hours_by_section(
        files_for(rows) if files is None else files,
        years,
        reviewed_bytes() if reviewed is None else reviewed,
    )


def refuse(word, **given):
    with pytest.raises(ValueError, match=rf"^{word}$") as caught:
        compute(**given)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None


def test_t1_hours_weighted_by_persons_by_hand():
    found = compute()
    assert found == EXPECTED
    assert found[0] == ("B", Fraction(46))
    assert found[1] == ("C", Fraction(224, 5))
    assert found[-1] == ("U", Fraction(452, 11))
    assert all(type(value) is Fraction for _section, value in found)


def test_t2_the_order_of_rows_changes_nothing():
    assert compute(table()[::-1]) == EXPECTED


def test_t3_no_category_leaves():
    text = repr(compute())
    assert "ales" not in text
    assert {len(pair) for pair in compute()} == {2}


def test_t4_the_committed_list_by_hand():
    named = names()
    assert tuple(sorted(named)) == SECTIONS
    # Written here apart from the list, one short word for each section of ISIC Rev.4.
    words = {
        "B": "Mining",
        "C": "Manufacturing",
        "D": "Electricity",
        "E": "Water",
        "F": "Construction",
        "G": "Wholesale",
        "H": "Transportation",
        "I": "Accommodation",
        "J": "Information",
        "K": "Financial",
        "L": "Real estate",
        "M": "Professional",
        "N": "Administrative",
        "O": "Public administration",
        "P": "Education",
        "Q": "Human health",
        "R": "Arts",
        "S": "Other service",
        "U": "Activities of extraterritorial",
    }
    assert {key: named[key].startswith(word) for key, word in words.items()} == (
        dict.fromkeys(SECTIONS, True)
    )


@pytest.mark.parametrize("place", range(3))
def test_t5_a_missing_row_of_the_year_refuses(place):
    rows = table()
    if place == 2:
        rows = [row for row in rows if row["year"] != "2023"]
    else:
        del rows[place]
    refuse("public_computation", rows=rows)


@pytest.mark.parametrize(
    "change",
    [
        {"economic_activity": "Invented trade"},
        {"gender": "Total"},
        {"employed_persons": -1},
        {"average_work_hours": 169},
        {"year": "23"},
        {"more": 1},
    ],
)
def test_t6_a_row_that_does_not_fit_refuses(change):
    rows = table()
    rows[0] = {**rows[0], **change}
    refuse("public_computation", rows=rows)


def test_t7_a_row_twice_refuses():
    refuse("public_computation", rows=[*table(), table()[0]])


def test_t8_the_hash_and_the_source_are_checked():
    refuse("public_computation", files=files_for(digest="0" * 63 + "1"))
    refuse("public_computation", files=files_for(body=b"[]"))
    ((entry, source),) = files_for()
    for name in ({"key": "transit_monthly"}, {"source_id": "transit_monthly"}):
        refuse("public_computation", files=((replace(entry, **name), source),))


@pytest.mark.parametrize("files", [(), [], None, (1,), ((1, 2),)])
def test_t9_one_file_and_no_other_form(files):
    with pytest.raises(ValueError, match=r"^public_files$"):
        weekly_hours.weekly_hours_by_section(files, (), reviewed_bytes())
    refuse("public_files", files=files_for() * 2)


@pytest.mark.parametrize("years", [(2023,), [], None])
def test_t10_no_years_are_taken(years):
    refuse("public_years", years=years)


def changed_pairs(change):
    held = json.loads(weekly_hours.hours_reviewed_bytes(LIST))["activities"]
    return reviewed_bytes(activities=change(held))


@pytest.mark.parametrize(
    "change",
    [
        lambda held: held[1:],
        lambda held: [*held, ["Agriculture, forestry and fishing", "A"]],
        lambda held: [[held[0][0], held[1][1]], *held[1:]],
        lambda held: [[held[1][0], held[0][1]], *held[1:]],
        lambda held: [[" ", held[0][1]], *held[1:]],
        lambda held: [[held[0][0]], *held[1:]],
        lambda held: [*held, ["Invented building trade", "F"]],
        lambda held: [[held[0][0], held[1][1]], *held],
        lambda held: {},
        lambda held: [],
    ],
    ids=(
        "one section less",
        "a section that the source has not",
        "a section twice",
        "a name twice",
        "a blank name",
        "a name alone",
        "a second name for a section",
        "one name with two sections",
        "no list",
        "empty",
    ),
)
def test_t11_each_section_has_one_name(change):
    refuse("public_reviewed", reviewed=changed_pairs(change))


@pytest.mark.parametrize(
    "reviewed",
    [
        b"",
        b"[]",
        "text",
        reviewed_bytes(categories=[]),
        reviewed_bytes(categories=["Females", "Females"]),
        reviewed_bytes(categories="Females"),
        reviewed_bytes(more=1),
    ],
)
def test_t12_the_reviewed_list_has_one_form(reviewed):
    refuse("public_reviewed", reviewed=reviewed)


def test_t13_a_changed_list_file_refuses(tmp_path):
    held = yaml.safe_load(LIST.read_text(encoding="utf-8"))
    changes = (
        {"source_key": "transit_monthly"},
        {"more": 1},
        {"categories": []},
        {"activities": []},
        {"activities": {"Construction": "F"}},
    )
    for number, change in enumerate(changes):
        path = tmp_path / f"{number}.yaml"
        path.write_text(yaml.safe_dump({**held, **change}), encoding="utf-8")
        with pytest.raises(ValueError, match=r"^public_reviewed$"):
            weekly_hours.hours_reviewed_bytes(path)
    with pytest.raises(ValueError, match=r"^public_reviewed$"):
        weekly_hours.hours_reviewed_bytes(tmp_path / "none.yaml")


def test_t14_the_row_runs_the_whole_way_and_stays_off():
    table_of = public_entries.PUBLIC_ENTRIES
    row = next(row for row in table_of if row.key == LINE)
    assert row.function is weekly_hours.weekly_hours_by_section
    assert row.result == ("isic_section", SECTIONS)
    assert row.needs_complete_years is False
    assert computed.COMPUTED == ()
    files = files_for()
    manifest = validate_manifest(
        yaml.safe_dump(
            {
                LINE: {
                    "status": "ANCHORED",
                    "computed_by": "weekly_hours_by_section",
                    "computed_version": "v1",
                    "source_keys": ["work_hours_act"],
                    "source_ids": ["S14"],
                    "unit": UNIT,
                    "rule": "Hours of 2023, combined over the categories by persons.",
                }
            }
        ).encode(),
        (files[0][1],),
        table_of,
    )
    reviewed = {"weekly_hours_by_section": reviewed_bytes()}
    (result,) = run_computed(manifest, files, reviewed, table_of)
    assert result.value == EXPECTED
    assert result.record.sources[0].sha256 == files[0][1].sha256
    assert result.record.reviewed_list_sha256 == sha256_hex(reviewed_bytes())
