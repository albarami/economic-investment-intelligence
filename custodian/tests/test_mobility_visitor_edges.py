"""Inputs that separate a surviving mutant from the original visitor code.

Expected numbers are hand-worked literals. A refusal is the reason the input earns.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests.visitor_fixtures import (
    HOLD_OUT,
    HOTEL_SOURCE,
    chain_for,
    hotel_row,
    occupancy_chain,
    write_manifest,
)

from eii_custodian.mobility.models import CellWeight, MobilityRefusal
from eii_custodian.mobility.visitors import (
    Figure,
    HealthZones,
    Scorecard,
    ScorecardRow,
    ZonePresence,
    _allocate,
    _assumed,
    _average_ranks,
    _centre_links,
    _chain,
    _clock_day,
    _entry_value,
    _hotel_supply,
    _level_result,
    _one_lineage_hash,
    _pearson,
    _project_visit,
    _report_row,
    _require_hotel_source,
    _reviewed,
    _scorecard_row,
    _sort_key,
    _tolerance,
    annual_crosscheck,
    calibration_report,
    load_scorecard,
    read_complete_years,
    scorecard_row,
    seasonal_gap,
    simulated_month_shape,
)

SCORECARD = Path(__file__).resolve().parents[1] / "mobility" / "scorecard.yaml"
_TWELVE = (Fraction(1, 12),) * 12
_F20_ANCHOR = "S39 ### 12.8 Visitors: level, municipal share and season"


def _refused(reason: str, call: Callable[[], object]) -> None:
    with pytest.raises(MobilityRefusal) as caught:
        call()
    assert caught.value.reason == reason


def _card(year: int) -> Scorecard:
    fitted = ScorecardRow(
        "F19",
        "gap",
        "calibration_fit",
        (("S37", "section"),),
        None,
        "",
        year,
        "fit",
    )
    return Scorecard((fitted,), ())


def test_sort_key_prefers_the_indicator_and_blanks_a_number() -> None:
    """The indicator wins when both names are present. A number is not an identity."""
    assert _sort_key(
        {
            "venue_key": "hall",
            "indicator": "visitors",
            "facility_type": "Hotels",
            "period": "2024",
        }
    ) == ("hall", "2024", "visitors")
    assert _sort_key({"municipality_code": 1, "period": "2024"}) == ("", "2024", "")


def test_review_defaults_and_a_bad_date_stay_unreviewed() -> None:
    """A missing role is unreviewed. A date that does not parse is unreviewed."""
    assert _reviewed({"reviewed_on": "2026-01-02"}) is False
    assert (
        _reviewed({"reviewer_role": "reviewer", "reviewed_on": "not-a-date"}) is False
    )


def test_centre_link_needs_both_names() -> None:
    """A reviewed row with one name missing is an unmapped centre."""
    reviewed = {"reviewer_role": "reviewer", "reviewed_on": "2026-01-02"}
    _refused(
        "unmapped_centre",
        lambda: _centre_links(({**reviewed, "zone": "zone-alpha"},)),
    )
    _refused(
        "unmapped_centre",
        lambda: _centre_links(({**reviewed, "venue_key": "syn_centre"},)),
    )


def test_blank_venue_stays_unmapped_when_a_blank_link_exists() -> None:
    """An empty venue is refused before a link with an empty key can match."""
    link = {
        "venue_key": "",
        "reviewer_role": "reviewer",
        "reviewed_on": "2026-01-02",
    }
    _refused(
        "unmapped_venue_name",
        lambda: _project_visit({"venue_key": ""}, (link,)),
    )


def test_chain_keeps_the_retrieval_the_basis_and_the_source() -> None:
    """The first row supplies the date, the basis and the source id."""
    row = hotel_row("muni-north", "2024", "Hotels", 1)
    chain = _chain((row,))
    assert chain.retrieval_date == "2026-01-15T00:00:00Z"
    assert chain.basis == "fixture"
    assert chain.source_id == HOTEL_SOURCE


def test_two_licences_are_not_one_lineage() -> None:
    """Publishers can match and the licences still differ."""
    row = hotel_row("muni-north", "2024", "Hotels", 1)
    other = dict(row)
    other["licence_id"] = "other-fixture"
    _refused("source_hash", lambda: _one_lineage_hash((row, other)))


def test_hotel_count_of_zero_is_not_negative() -> None:
    """Zero facilities are kept. An empty hotel list is missing."""
    row = hotel_row("muni-north", "2024", "Hotels", 0)
    _require_hotel_source(chain_for((row,), HOTEL_SOURCE), (row,))
    _refused("missing_calibration", lambda: _hotel_supply((), {}))


def test_clock_accepts_the_leap_day_and_refuses_a_double_space() -> None:
    """29 February is a day. Two spaces are not one separator. June 1 is not a day-first date."""
    assert _clock_day("29 February") == (2, 29)
    _refused("missing_calibration", lambda: _clock_day("1  June"))
    _refused("missing_calibration", lambda: _clock_day("June 1"))


def test_tie_of_two_and_a_later_tie_share_the_middle_ranks() -> None:
    """Two equal values share 3/2. A later pair shares ranks 2 and 3."""
    assert _average_ranks((Fraction(1), Fraction(1))) == (
        Fraction(3, 2),
        Fraction(3, 2),
    )
    assert _average_ranks((Fraction(1), Fraction(2), Fraction(2))) == (
        Fraction(1),
        Fraction(5, 2),
        Fraction(5, 2),
    )


def test_pearson_of_a_unit_pair_is_one_and_a_flat_right_side_is_undefined() -> None:
    """Deviations of one half. The product of the squares is 1/4, and the correlation is 1."""
    pair = (Fraction(0), Fraction(1))
    assert _pearson(pair, pair) == Decimal(1)
    _refused(
        "undefined_correlation",
        lambda: _pearson(pair, (Fraction(2), Fraction(2))),
    )


def test_level_uses_rooms_times_occupancy_times_guests() -> None:
    """4 facilities, 2 rooms, occupancy 1/2, 3 guests: the level is 12."""
    levels, fallback = _allocate(
        {"m": 4},
        Fraction(1, 2),
        Fraction(2),
        Fraction(3),
        (("z", 1, "lodging", 2),),
        {1: ("z", "m")},
    )
    assert fallback == ()
    assert levels["m"] == [("z", 1, Fraction(12), 2)]


def test_fallback_ignores_a_zero_count() -> None:
    """No positive lodging. The zero cell is not a share."""
    levels, fallback = _allocate(
        {"m": 4},
        Fraction(1, 2),
        Fraction(2),
        Fraction(3),
        (("z", 1, "lodging", 0), ("z", 1, "other", 2), ("z", 2, "other", 0)),
        {1: ("z", "m"), 2: ("z", "m")},
    )
    assert fallback == ("m",)
    assert levels["m"] == [("z", 1, Fraction(12), 2)]


def test_two_cells_in_one_zone_add(tmp_path: Path) -> None:
    """Visitors 2 and 2 add to 4. The supply share of the only municipality is 1."""
    manifest = tmp_path / "manifest.yaml"
    write_manifest(manifest, years=(2024,))
    hotels = chain_for((hotel_row("m", "2024", "Hotels", 4),), HOTEL_SOURCE)
    occupied = occupancy_chain("1/3")
    result = _level_result(
        {"m": [("z", 1, Fraction(2), 3), ("z", 2, Fraction(2), 1)]},
        {"m": 4},
        (),
        hotels,
        occupied,
        manifest,
        frozenset(),
    )
    assert result.zone_visitors == (("z", Fraction(4)),)
    assert result.supply_shares == (("m", Fraction(1)),)
    assert result.simulated_shares == (("m", Fraction(1)),)
    assert result.figures[0] == Figure(
        "area", "m", Fraction(1), "Public", "observed", "calculated"
    )
    assert result.figures[1] == Figure(
        "area", "m", Fraction(1), "Simulated", "observed", ""
    )
    assert result.figures[2] == Figure(
        "area", "z", Fraction(4), "Simulated", "observed", ""
    )
    assert result.cell_weights == (
        CellWeight("z", 1, "lodging", Decimal(3)),
        CellWeight("z", 2, "lodging", Decimal(1)),
    )
    assert result.digests == (
        hotels.sha256,
        occupied.sha256,
        hashlib.sha256(manifest.read_bytes()).hexdigest(),
    )


def test_a_zero_level_or_a_zero_supply_is_missing(tmp_path: Path) -> None:
    """Either total being zero refuses. The reason stays missing calibration."""
    manifest = tmp_path / "manifest.yaml"
    write_manifest(manifest, years=(2024,))
    hotels = chain_for((hotel_row("m", "2024", "Hotels", 1),), HOTEL_SOURCE)
    occupied = occupancy_chain("1/3")

    def call(visitors: Fraction, supply: int) -> None:
        _level_result(
            {"m": [("z", 1, visitors, 1)]},
            {"m": supply},
            (),
            hotels,
            occupied,
            manifest,
            frozenset(),
        )

    _refused("missing_calibration", lambda: call(Fraction(0), 4))
    _refused("missing_calibration", lambda: call(Fraction(2), 0))


def test_june_of_year_one_takes_the_summer_rate(tmp_path: Path) -> None:
    """1 June through 30 June is 30 days. June is 60 of 395 visitor-days. January is 31."""
    manifest = tmp_path / "manifest.yaml"
    write_manifest(manifest, years=(1,), summer_end="30 June")
    daily = {"regular": Fraction(1), "summer": Fraction(2), "ramadan": Fraction(0)}
    shape = simulated_month_shape(daily, manifest, _card(1))
    assert shape.shares[0] == Fraction(31, 395)
    assert shape.shares[5] == Fraction(12, 79)
    assert shape.caveat == ""
    assert shape.digests == (hashlib.sha256(manifest.read_bytes()).hexdigest(),)


def test_crosscheck_keeps_a_zero_and_passes_at_the_limit() -> None:
    """Ranks of (1, 2) against (1, 2) correlate at 1. Equality with the limit passes."""
    health = HealthZones("2024", (("a", Fraction(1)), ("b", Fraction(2))), ())
    presence = (
        ZonePresence("a", "2024", Fraction(0)),
        ZonePresence("b", "2024", Fraction(1)),
    )
    result = annual_crosscheck(health, presence, Fraction(1))
    assert result.coefficient == Decimal(1)
    assert result.passed is True
    assert result.ran is True


def test_fallback_line_keeps_its_anchor_and_a_blank_class() -> None:
    """The unrun fallback names the F20 anchor and a blank classification."""
    card = load_scorecard(SCORECARD)
    report = calibration_report(card, f19=None, f20=None, fallback_count=None, x1=None)
    assert report.calibration[2].source_anchors == (_F20_ANCHOR,)
    assert report.calibration[2].classification == ""
    assert report.calibration[2].result == ""


def test_unrun_report_row_keeps_the_anchor() -> None:
    """An unrun row still names its source."""
    row = ScorecardRow(
        "F19",
        "gap",
        "calibration_fit",
        (("S37", "section"),),
        None,
        "",
        2025,
        "fit",
    )
    gap = seasonal_gap(_TWELVE, _TWELVE, Fraction(0))
    blank = _report_row(row, None, gap)
    assert blank.source_anchors == ("S37 section",)
    assert blank.ran is False
    assert blank.result == ""


def _row_yaml(identifier: str, kind: str, *, year: bool) -> str:
    year_line = "    year: 2025\n" if year else ""
    return (
        f"  - identifier: {identifier}\n"
        "    target: named\n"
        f"    kind: {kind}\n"
        "    source_anchors:\n"
        "      - section: S\n"
        "    tolerance: 0\n"
        "    tie_rule: average_ranks\n"
        f"{year_line}"
        "    classification: fit\n"
    )


def test_scorecard_refuses_a_swapped_pair_and_a_wrong_cross_check(
    tmp_path: Path,
) -> None:
    body = (
        "calibration:\n"
        + _row_yaml("F20", "calibration_fit", year=False)
        + _row_yaml("F19", "calibration_fit", year=True)
        + "cross_check:\n"
        + _row_yaml("X1", "annual_cross_check", year=True)
        + HOLD_OUT
    )
    _refused(
        "unknown_enum",
        lambda: _write_and_load(tmp_path / "swapped.yaml", body),
    )
    ordered = (
        "calibration:\n"
        + _row_yaml("F19", "calibration_fit", year=True)
        + _row_yaml("F20", "calibration_fit", year=False)
        + "cross_check:\n"
        + _row_yaml("F19", "annual_cross_check", year=True)
        + HOLD_OUT
    )
    _refused(
        "unknown_enum",
        lambda: _write_and_load(tmp_path / "cross.yaml", ordered),
    )
    _refused(
        "missing_calibration",
        lambda: _write_and_load(tmp_path / "list.yaml", "[]\n"),
    )
    _refused(
        "missing_calibration",
        lambda: _write_and_load(tmp_path / "keys.yaml", "other: 1\n"),
    )


def _write_and_load(path: Path, text: str) -> None:
    path.write_text(text, encoding="utf-8")
    load_scorecard(path)


def test_scorecard_row_rejects_an_unknown_name_and_a_missing_one() -> None:
    """NO is not a row. F19 absent from the card is not a row."""
    present = ScorecardRow(
        "F20",
        "exact",
        "calibration_fit",
        (("S", "section"),),
        Fraction(0),
        "",
        None,
        "fit",
    )
    card = Scorecard((present,), ())
    _refused("unknown_enum", lambda: scorecard_row(load_scorecard(SCORECARD), "NO"))
    _refused("unknown_enum", lambda: scorecard_row(card, "F19"))


def test_row_parser_keeps_a_blank_tie_rule_and_the_kind() -> None:
    """An omitted tie rule is blank. The kind written on the row is the kind returned."""
    row = _scorecard_row(
        {
            "identifier": "F20",
            "target": "exact",
            "kind": "calibration_fit",
            "source_anchors": [{"section": "S"}],
            "tolerance": 0,
            "classification": "fit",
        },
        "calibration_fit",
    )
    assert row.tie_rule == ""
    assert row.kind == "calibration_fit"
    _refused(
        "unknown_enum",
        lambda: _scorecard_row(
            {
                "identifier": "F99",
                "target": "exact",
                "kind": "calibration_fit",
                "source_anchors": [{"section": "S"}],
                "tolerance": 0,
                "classification": "fit",
            },
            "calibration_fit",
        ),
    )
    _refused(
        "missing_calibration",
        lambda: _scorecard_row(
            {
                "identifier": "F20",
                "target": 1,
                "kind": "calibration_fit",
                "source_anchors": [{"section": "S"}],
                "tolerance": 0,
                "classification": "fit",
            },
            "calibration_fit",
        ),
    )
    _refused("missing_calibration", lambda: _scorecard_row("row", "calibration_fit"))
    _refused(
        "missing_calibration",
        lambda: _scorecard_row(
            {
                "identifier": "F20",
                "target": "exact",
                "kind": "calibration_fit",
                "source_anchors": [{"section": "S"}],
                "tolerance": 0,
                "classification": "fit",
                "tie_rule": 1,
            },
            "calibration_fit",
        ),
    )


def test_entry_without_a_value_and_a_float_tolerance_refuse(tmp_path: Path) -> None:
    """A mapping with no value is missing. A float is not a tolerance."""
    path = tmp_path / "entry.yaml"
    path.write_text(
        "sched.summer_start:\n  status: ANCHORED\n",
        encoding="utf-8",
    )
    _refused("missing_calibration", lambda: _entry_value(path, "sched.summer_start"))
    _refused("missing_calibration", lambda: _tolerance(1.5))


def test_assumed_value_may_equal_the_high_end() -> None:
    """4 is inside 2 to 4. A sweep that is not a list is missing."""
    document = {
        "mob.rooms_per_hotel_facility": {
            "status": "ASSUMED",
            "value": "4",
            "range": "2 to 4",
            "sweep": ["4"],
        }
    }
    assert _assumed(document, "mob.rooms_per_hotel_facility") == 4
    broken = {
        "mob.rooms_per_hotel_facility": {
            "status": "ASSUMED",
            "value": "4",
            "range": "2 to 4",
            "sweep": 1,
        }
    }
    _refused(
        "missing_calibration",
        lambda: _assumed(broken, "mob.rooms_per_hotel_facility"),
    )


def test_empty_year_list_is_missing(tmp_path: Path) -> None:
    """An empty year list is not a complete set of years."""
    path = tmp_path / "years.yaml"
    path.write_text(
        "mob.visitor_month_shape:\n  complete_years: []\n",
        encoding="utf-8",
    )
    _refused("missing_calibration", lambda: read_complete_years(path))


def test_hotel_supply_refuses_if_the_latest_rows_disappear() -> None:
    """A single-pass input is exhausted after finding the latest period."""
    rows = (hotel_row("m", "2024", "Hotels", 1),)
    located = {1: ("z", "m")}
    assert _hotel_supply(rows, located) == {"m": 1}
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        _hotel_supply(iter(rows), located)


def test_unknown_identifier_refuses_even_if_the_card_contains_it() -> None:
    row = replace(_card(2025).calibration[0], identifier="F99")
    with pytest.raises(MobilityRefusal, match=r"^unknown_enum$"):
        scorecard_row(Scorecard((row,), ()), "F99")


def test_calibration_rows_cannot_replace_the_scorecard_mapping(tmp_path: Path) -> None:
    """The section names alone are insufficient without their mapping."""
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        _write_and_load(tmp_path / "keys.yaml", "[calibration, cross_check]")


def test_a_hotel_row_with_only_the_wrong_source_refuses() -> None:
    rows = (hotel_row("m", "2024", "Hotels", 1),)
    chain = chain_for(rows, HOTEL_SOURCE)
    with pytest.raises(MobilityRefusal, match=r"^wrong_source$"):
        _require_hotel_source(replace(chain, source_id="other"), rows)


def test_short_partition_refuses_even_when_the_shares_sum_to_one() -> None:
    from eii_custodian.mobility.visitors import _partition

    with pytest.raises(MobilityRefusal, match=r"^shape_not_partition$"):
        _partition((Fraction(1, 11),) * 11)


def test_an_unlisted_year_is_filtered_before_reading_the_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Only a selected year may supply counts, even before the monthly sums."""
    from custodian.tests.test_mobility_visitors import _manifest, _museum

    from eii_custodian.mobility import visitors

    projected = visitors.project_venue_visits(*_museum(tmp_path / "museum"))
    manifest = _manifest(tmp_path)
    read = visitors._whole
    assert any(row["period"] == "2030-01" for row in projected.rows)

    def read_selected(row: dict[str, object], key: str) -> int:
        assert row["period"] != "2030-01"
        return read(row, key)

    monkeypatch.setattr(visitors, "_whole", read_selected)
    shape = visitors.month_shape(projected.rows, projected.chain, manifest)
    assert shape.shares[0] == Fraction(47, 168)


def test_blank_range_endpoint_cannot_be_a_number() -> None:
    from eii_custodian.mobility.visitors import _range_ends

    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        _range_ends(" to 1")


def test_invalid_rational_text_is_refused() -> None:
    from eii_custodian.mobility.visitors import _number

    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        _number("1/0")


def test_zero_length_date_is_unreviewed() -> None:
    assert _reviewed({"reviewer_role": "reviewer", "reviewed_on": ""}) is False


def test_unknown_identifier_against_a_complete_scorecard_refuses() -> None:
    with pytest.raises(MobilityRefusal, match=r"^unknown_enum$"):
        scorecard_row(load_scorecard(SCORECARD), "F99")


def test_extra_place_id_alone_is_named() -> None:
    from eii_custodian.mobility.visitors import _place_counts

    row = {"zone": "zone-alpha", "cell": 1, "kind": "lodging", "count": 1}
    with pytest.raises(MobilityRefusal, match=r"^named_place$"):
        _place_counts(({**row, "place_id": "syn-place"},))


def test_incomplete_partition_refuses_on_the_short_length_or_total() -> None:
    from eii_custodian.mobility.visitors import _partition

    with pytest.raises(MobilityRefusal, match=r"^shape_not_partition$"):
        _partition((Fraction(1, 12),) * 11)
