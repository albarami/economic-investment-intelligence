"""The years of the museum shape follow the rule of decision 0314. Invented venues."""

from __future__ import annotations

import re
from fractions import Fraction
from functools import partial
from pathlib import Path

import pytest
import yaml
from custodian.tests.test_additions_property_venues import (
    _LINKS,
    _entry,
    _field_map,
    _museum_row,
    _venues,
)
from custodian.tests.visitor_fixtures import MONTH_NAMES

from eii_custodian.conformance.locate import repository_root
from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.mobility.visitors import (
    load_scorecard,
    read_complete_years,
    require_tolerance,
)
from eii_custodian.publicdata.additions.common import AdditionError
from eii_custodian.publicdata.additions.property_venues import museum_cells
from eii_custodian.worldgen.calibration.visitor_years import (
    CLOSURE,
    EXCLUDED,
    GAP,
    INCOMPLETE,
    _shares,
    check_manifest_years,
    read_exclusions,
    sensitivity,
    year_rule,
)

NONE: frozenset[int] = frozenset()
CUP = frozenset({2022})
TRACKED = repository_root() / "custodian" / "worldgen"


def cells_of(year, venue="hall", first=10, **changed):
    """Twelve counts; m05=None takes a count away and m05="gone" the whole row."""
    made = []
    for month in range(1, 13):
        value = changed.get(f"m{month:02d}", first + month)
        if value == "gone":
            continue
        text = ""
        if isinstance(value, str):
            value, text = None, value
        made.append((venue, f"{year}-{month:02d}", value, text))
    return made


def refusal(call) -> str:
    """The word of the refusal; any other error is named, so that a case fails."""
    try:
        call()
    except MobilityRefusal as error:
        return error.reason
    except Exception as error:
        return f"open error {type(error).__name__}"
    return "not refused"


def parse_refusal(call) -> str:
    try:
        call()
    except AdditionError as error:
        return error.name
    except Exception as error:
        return f"open error {type(error).__name__}"
    return "not refused"


def test_t1_each_reason_by_hand():
    cells = [
        *cells_of(2013),
        *cells_of(2014, m05="-"),
        *cells_of(2015, m05="gone"),
        *cells_of(2017),
        *cells_of(2017, "late", m01="gone", m02="gone", m03="gone", m04="gone"),
        *cells_of(2018, m07=0),
        *cells_of(2019, m03="INVENTED NOTE closed"),
        *cells_of(2020),
        *cells_of(2022),
        *cells_of(2023),
    ]
    rule = year_rule(cells, CUP, frozenset({2020}))
    assert rule.admitted == (2013, 2018, 2023)
    assert rule.out == {
        2014: (INCOMPLETE,),
        2015: (INCOMPLETE,),
        2016: (INCOMPLETE,),
        2017: (INCOMPLETE,),
        2019: (INCOMPLETE, CLOSURE),
        2020: (CLOSURE,),
        2021: (INCOMPLETE,),
        2022: (EXCLUDED,),
    }
    assert rule.incomplete_venues[2017] == ("late",)
    assert rule.gap == ""


def test_t2_two_years_are_a_gap_and_none_is_taken_back():
    cells = [*cells_of(2020), *cells_of(2022), *cells_of(2023), *cells_of(2024)]
    rule = year_rule(cells, CUP, frozenset({2020}))
    assert rule.admitted == (2023, 2024)
    assert rule.gap == GAP


def test_t3_a_venue_without_one_count_all_year_keeps_the_year_out():
    empty = {f"m{month:02d}": "--" for month in range(1, 13)}
    cells = [*cells_of(2023), *cells_of(2023, "shut", **empty)]
    rule = year_rule(cells, CUP, NONE)
    assert rule.out == {2023: (INCOMPLETE,)}
    assert rule.incomplete_venues[2023] == ("shut",)


def test_t4_faulty_cells_refuse():
    doubled = [*cells_of(2023), *cells_of(2023)]
    assert refusal(lambda: year_rule(doubled, CUP, NONE)) == "visit_doubled"
    below = cells_of(2023, m01=-1)
    assert refusal(lambda: year_rule(below, CUP, NONE)) == "negative_count"
    assert refusal(lambda: year_rule([], CUP, NONE)) == "missing_calibration"
    for period in ("2023", "2023-13", "2023-1", "x-01", "٢٠٢٣-01"):
        cells = [("hall", period, 1, "")]
        assert refusal(lambda c=cells: year_rule(c, CUP, NONE)) == "missing_month"


def peaked(year, month):
    return [
        ("hall", f"{year}-{m:02d}", 20 if m == month else 10, "") for m in range(1, 13)
    ]


def test_t5_the_sensitivity_is_shown_and_moves_no_year():
    cells = [c for y in (2013, 2014, 2015) for c in peaked(y, 1)]
    cells += [*peaked(2016, 7), *cells_of(2017, m01="-")]
    rule = year_rule(cells, CUP, frozenset({2016}))
    shown = sensitivity(cells, rule)
    years = (2013, 2014, 2015)
    assert rule.admitted == years
    # A peak is 20 of 130 and every other month 10 of 130. Against the mean of the
    # others, the three equal years miss by a third of 10/130, the fourth by all.
    assert shown == {
        years: Fraction(0),
        (2014, 2015): None,
        (2013, 2015): None,
        (2013, 2014): None,
        (*years, 2016): Fraction(1, 39),
    }
    assert year_rule(cells, CUP, frozenset({2016})) == rule


def test_t5_the_share_of_a_month_is_that_of_all_venues_together():
    """Two unlike venues: 10 and 30 a month, the small one with 130 in its peak."""
    cells = []
    for year, peak in ((2013, 1), (2014, 1), (2015, 7)):
        for month in range(1, 13):
            period = f"{year}-{month:02d}"
            cells.append(("small", period, 130 if month == peak else 10, ""))
            cells.append(("large", period, 30, ""))
    # A year has 240 + 360 = 600 visits: 160 of 600 in its peak, 40 of 600 in any
    # other month, so a peak stands 1/5 above. Each of the two like years misses
    # the mean of the others by half of that, the third by all: the middle is 1/10.
    rule = year_rule(cells, CUP, NONE)
    years = (2013, 2014, 2015)
    assert rule.admitted == years
    assert _shares(cells, 2013) == [Fraction(4, 15), *[Fraction(1, 15)] * 11]
    shown = sensitivity(cells, rule)
    assert shown[years] == Fraction(1, 10)
    turned = cells[::-1]
    assert year_rule(turned, CUP, NONE) == rule
    assert sensitivity(turned, rule) == shown


def test_t5_a_share_without_a_count_or_a_visit_refuses():
    three = [c for y in (2013, 2014, 2015) for c in cells_of(y)]
    rule = year_rule(three, CUP, NONE)
    gone = [*three[:-1], ("hall", "2015-12", None, "-")]
    assert refusal(lambda: sensitivity(gone, rule)) == "missing_month"
    nought = [(venue, at, 0, "") for venue, at, _count, _text in three]
    assert refusal(lambda: sensitivity(nought, rule)) == "missing_calibration"


def written(folder: Path, **changed) -> Path:
    evidence = {
        "year": 2020,
        "venue": "SYN Hall",
        "publisher": "SYN Publisher",
        "page": "SYN page",
        "read_on": "2026-12-30",
        "words": "SYN closed",
        "dated_by": "SYN day on the page",
    }
    entry = {"excluded_years": [2022], "closures": [evidence]} | changed
    path = folder / "exclusions.yaml"
    path.write_text(yaml.safe_dump(entry))
    return path


def manifest(folder: Path, *years: int) -> Path:
    path = folder / "manifest.yaml"
    entry = {"complete_years": list(years)}
    path.write_text(yaml.safe_dump({"mob.visitor_month_shape": entry}))
    return path


def whole_years():
    return [c for y in (2013, 2014, 2015, 2020, 2022) for c in cells_of(y)]


def test_t6_the_years_of_the_manifest_are_the_answer_of_the_rule(tmp_path):
    held = whole_years() + cells_of(2016, m01="-")
    beside = written(tmp_path)
    rule = check_manifest_years(manifest(tmp_path, 2015, 2013, 2014), beside, held)
    assert rule.admitted == (2013, 2014, 2015)
    for years in ((2013, 2014), (2013, 2014, 2015, 2020), (2013, 2014, 2022)):
        path = manifest(tmp_path, *years)
        found = refusal(lambda p=path: check_manifest_years(p, beside, held))
        assert found == "years_not_by_rule"
    few = [cell for cell in held if not cell[1].startswith("2013")]
    path = manifest(tmp_path, 2014, 2015)
    assert refusal(lambda: check_manifest_years(path, beside, few)) == GAP


def test_t6_the_written_years_are_the_answer_of_the_rule_on_the_written_closures(
    tmp_path,
):
    """Decision 0332 item 4, on invented counts and the tracked lists of both files."""
    written_years = TRACKED / "calibration_manifest.yaml"
    beside = TRACKED / "visitor_years.yaml"
    held = [cell for year in range(2013, 2025) for cell in cells_of(year)]
    incomplete = {2014, 2013, 2016, 2018, 2019}
    held = [
        cell
        for cell in held
        if not (int(cell[1][:4]) in incomplete and cell[1].endswith("-05"))
    ]
    assert check_manifest_years(written_years, beside, held).admitted == (
        2015,
        2023,
        2024,
    )
    text = written_years.read_text(encoding="utf-8")
    line = "complete_years: [2015, 2023, 2024]"
    assert text.count(line) == 1
    for years in ("[2015, 2023, 2024, 2016]", "[2023, 2024]"):
        path = tmp_path / "changed.yaml"
        path.write_text(text.replace(line, f"complete_years: {years}"), "utf-8")
        found = refusal(lambda p=path: check_manifest_years(p, beside, held))
        assert found == "years_not_by_rule"


def test_t6_the_number_of_f19_is_the_fraction_of_its_record():
    """The scorecard, document 05 and decision 0332 hold one number and its years."""
    root = repository_root()
    (record,) = (root / "docs/decisions").glob("0332-*.md")
    text = record.read_text(encoding="utf-8")
    (number,) = set(re.findall(r"\b\d+/\d+\b", text))
    card = load_scorecard(root / "custodian/mobility/scorecard.yaml")
    assert require_tolerance(card, "F19") == Fraction(number)
    numerator, denominator = (int(part) for part in number.split("/"))
    assert Fraction(number).denominator == denominator, "the fraction is in full"
    assert Fraction(number).numerator == numerator
    (row,) = (
        line
        for line in (root / "docs/05_SYNTHETIC_WORLD_AND_SIMULATION.md")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.startswith("| F19 |")
    )
    assert number in row
    years = read_complete_years(TRACKED / "calibration_manifest.yaml")
    assert "**The years.** The list is " + ", ".join(map(str, years)) in text
    assert "from the years {}, {} and {},".format(*years) in row


@pytest.mark.parametrize(
    "name",
    ["year", "venue", "publisher", "page", "read_on", "words", "dated_by"],
)
def test_t7_a_closure_without_its_evidence_refuses(tmp_path, name):
    held = yaml.safe_load(written(tmp_path).read_text())
    (evidence,) = held["closures"]
    without = {key: value for key, value in evidence.items() if key != name}
    for closure in (without, evidence | {name: ""}, evidence | {"more": "x"}, None):
        path = written(tmp_path, closures=[closure])
        assert refusal(lambda p=path: read_exclusions(p)) == "closure_without_evidence"
    path = written(tmp_path, closures=[evidence | {"read_on": "30 December"}])
    assert refusal(lambda: read_exclusions(path)) == "closure_without_evidence"


@pytest.mark.parametrize("name", ["excluded_years", "closures"])
def test_t7_a_missing_list_refuses(tmp_path, name):
    path = written(tmp_path, **{name: None})
    assert refusal(lambda: read_exclusions(path)) == "missing_calibration"
    for changed in ({"excluded_years": []}, {"excluded_years": ["2022"]}, {"more": 1}):
        path = written(tmp_path, **changed)
        assert refusal(lambda p=path: read_exclusions(p)) == "missing_calibration"


def test_t8_the_tracked_file_holds_the_evidence_and_no_year_left_out_is_written():
    excluded, closed = read_exclusions(TRACKED / "visitor_years.yaml")
    assert excluded == {2022}
    assert closed == {2017, 2020, 2021, 2022}
    years = read_complete_years(TRACKED / "calibration_manifest.yaml")
    assert not set(years) & (excluded | closed)


def raw_cells(folder: Path, rows, links=_LINKS):
    return museum_cells(
        _entry("visits_museum"), rows, _field_map(), {"venues": _venues(folder, links)}
    )


def test_t9_a_cell_without_a_count_is_kept_with_its_text(tmp_path):
    forms = _field_map()["missing_measures"][_entry("visits_museum").key]["forms"]
    notes = [form for form in forms if form not in ("-", "--")]
    texts = ["0", "4", "-", "--", *notes]
    rows = [
        _museum_row(month=MONTH_NAMES[at], number=text) for at, text in enumerate(texts)
    ]
    cells = raw_cells(tmp_path, rows)
    assert [cell[2] for cell in cells] == [0, 4, *[None] * (len(texts) - 2)]
    assert [cell[3] for cell in cells] == ["", "", *texts[2:]]
    assert {cell[0] for cell in cells} == {"venue:visits_museum:1"}
    assert [cell[1] for cell in cells] == [
        f"2024-{at + 1:02d}" for at in range(len(texts))
    ]
    assert notes
    for note in notes:
        one = raw_cells(tmp_path, [_museum_row(number=note)])
        assert year_rule(one, CUP, NONE).out == {2024: (INCOMPLETE, CLOSURE)}
    for dash in ("-", "--"):
        one = raw_cells(tmp_path, [_museum_row(number=dash)])
        assert year_rule(one, CUP, NONE).out == {2024: (INCOMPLETE,)}


def test_t9_faulty_rows_refuse(tmp_path):
    other = _LINKS.replace(
        "SYN Hall AR,venue:visits_museum:1", "SYN Hall AR,venue:visits_museum:2"
    )
    place = _LINKS.replace(
        "SYN Hall,venue:visits_museum:1,", "SYN Hall,venue:visits_museum:1,p1"
    )
    place = place.replace(
        "SYN Hall AR,venue:visits_museum:1,", "SYN Hall AR,venue:visits_museum:1,p2"
    )
    for rows, links, word in (
        ([_museum_row()], other, "venue_name_conflict"),
        ([_museum_row()], place, "venue_place_conflict"),
        ([_museum_row(number="-")], place, "venue_place_conflict"),
        ([_museum_row(), _museum_row()], _LINKS, "duplicate_key"),
        ([_museum_row(), _museum_row(number="-")], _LINKS, "duplicate_key"),
        ([_museum_row(museum="SYN Other")], _LINKS, "unmapped_venue_name"),
        ([_museum_row(number="shut")], _LINKS, "measure_unparsed"),
        ([_museum_row(more="1")], _LINKS, "unknown_source_field"),
    ):
        found = parse_refusal(lambda r=rows, k=links: raw_cells(tmp_path, r, k))
        assert found == word


def test_t9_no_crosswalk_refuses():
    entry, fields = _entry("visits_museum"), _field_map()
    for crosswalks in ({}, {"venues": []}):
        call = partial(museum_cells, entry, [_museum_row()], fields, crosswalks)
        assert parse_refusal(call) == "venue_crosswalk"
