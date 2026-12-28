"""Pins the visitor results a surviving mutant would change.

Expected numbers are hand-worked literals. A refusal is the reason the input earns.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import MANIFEST
from custodian.tests.test_mobility_visitors import (
    NARROWED,
    _manifest,
)
from custodian.tests.visitor_fixtures import (
    HOTEL_SOURCE,
    bound_month_shape,
    chain_for,
    frame_for,
    hotel_row,
    occupancy_chain,
    places_for,
    write_manifest,
)

from eii_custodian.mobility.models import MobilityRefusal, SourceChain
from eii_custodian.mobility.visitors import (
    RoomGuestCarry,
    ScorecardRow,
    _allocate,
    _anchor_text,
    _anchors,
    _as_shares,
    _centre_links,
    _chain,
    _clock_day,
    _daily_levels,
    _factor_pair,
    _hotel_periods,
    _lineage_text,
    _number,
    _occupancy,
    _one_lineage_hash,
    _optional_year,
    _partition,
    _project_visit,
    _range_ends,
    _read_room_guest,
    _report_row,
    _require_hotel_source,
    _require_visit,
    _reviewed,
    _scorecard_rows,
    _sort_key,
    _text,
    _tolerance,
    _whole,
    _year_month,
    _year_text,
    load_scorecard,
    read_complete_years,
    read_summer_window,
    season_factors,
    seasonal_gap,
    simulated_month_shape,
    visitor_levels,
)

SCORECARD = Path(__file__).resolve().parents[1] / "mobility" / "scorecard.yaml"
_TWELVE = (Fraction(1, 12),) * 12


def _refused(reason: str, call: Callable[[], object]) -> None:
    with pytest.raises(MobilityRefusal) as caught:
        call()
    assert caught.value.reason == reason


def test_sort_key_uses_the_municipality_when_the_venue_is_blank() -> None:
    """An empty venue is not an identity. A non-text indicator sorts as blank."""
    assert _sort_key(
        {
            "venue_key": "",
            "municipality_code": "m",
            "period": "2024",
            "facility_type": "Hotels",
        }
    ) == ("m", "2024", "Hotels")
    assert _sort_key(
        {"municipality_code": "m", "period": 2024, "facility_type": 1}
    ) == (
        "m",
        "",
        "",
    )


def test_text_number_and_range_refuse_the_wrong_shape() -> None:
    """A blank, a bool, and a second ' to ' do not become a number."""
    _refused("missing_calibration", lambda: _text({}, "period"))
    _refused("missing_calibration", lambda: _text({"period": ""}, "period"))
    _refused("missing_calibration", lambda: _text({"period": 1}, "period"))
    assert _text({"period": "2024"}, "period") == "2024"
    _refused("missing_calibration", lambda: _whole({"value": True}, "value"))
    _refused("missing_calibration", lambda: _whole({"value": "1"}, "value"))
    assert _whole({"value": 0}, "value") == 0
    _refused("missing_calibration", lambda: _number(True))
    _refused("missing_calibration", lambda: _number(1.5))
    _refused("missing_calibration", lambda: _number(None))
    assert _number("1/2") == Fraction(1, 2)
    _refused("missing_calibration", lambda: _range_ends("1 to 2 to 3"))
    assert _range_ends("1/2 to 3/4") == (Fraction(1, 2), Fraction(3, 4))
    _refused("missing_calibration", lambda: _range_ends(" to 1"))
    _refused(
        "missing_calibration", lambda: _lineage_text({"publisher": ""}, "publisher")
    )
    _refused(
        "missing_calibration", lambda: _lineage_text({"publisher": 1}, "publisher")
    )
    assert (
        _lineage_text({"publisher": "Fixture Publisher"}, "publisher")
        == "Fixture Publisher"
    )


def test_year_text_and_year_month_need_both_digit_parts() -> None:
    """Five digits are not a year. A letter in the month is not a month."""
    assert _year_text("2024") == "2024"
    assert _year_text("12345") is None
    assert _year_text("203a") is None
    assert _year_month("2031-06") == (2031, 6)
    assert _year_month("2031-0a") is None
    assert _year_month("abcd-01") is None
    assert _year_month("2031-13") is None


def test_clock_day_reads_one_june_and_refuses_a_bare_month() -> None:
    """1 June is month 6, day 1. One token is not a day."""
    assert _clock_day("1 June") == (6, 1)
    _refused("missing_calibration", lambda: _clock_day("June"))
    _refused("missing_calibration", lambda: _clock_day(1))


def test_shares_keep_a_zero_month_and_reject_a_negative() -> None:
    """Eleven twelfths and a zero still sum to one. A negative share does not."""
    shares = (Fraction(0),) + (Fraction(1, 11),) * 11
    assert _as_shares(shares)[0] == 0
    assert _partition(shares)[0] == 0
    _refused(
        "shape_not_partition", lambda: _as_shares((Fraction(-1),) + (Fraction(1),) * 11)
    )
    _refused(
        "shape_not_partition", lambda: _partition((Fraction(-1),) + (Fraction(1),) * 11)
    )
    _refused(
        "invalid_factor",
        lambda: _daily_levels(
            {"regular": Fraction(0), "summer": Fraction(-1), "ramadan": Fraction(0)}
        ),
    )
    assert (
        _daily_levels(
            {"regular": Fraction(0), "summer": Fraction(0), "ramadan": Fraction(0)}
        )["summer"]
        == 0
    )


def test_one_summer_day_in_a_leap_year_uses_366() -> None:
    """1 January 2024 is one of 366 days. Its daily rate is 366 / (12 * 31)."""
    _regular, summer = _factor_pair(_TWELVE, ((1, 1), (1, 1)), 2024)
    assert summer == Fraction(366, 12 * 31)
    _refused("missing_calibration", lambda: _factor_pair(_TWELVE, ((1, 1), (1, 1)), 0))
    worked, _summer = _factor_pair(_TWELVE, ((1, 1), (1, 1)), 1)
    assert worked > 0


def test_season_decimal_names_stay_regular_summer_ramadan() -> None:
    """Ramadan copies the regular factor. The three names are not blank."""
    factors = season_factors(
        bound_month_shape(_TWELVE, MANIFEST), MANIFEST, load_scorecard(SCORECARD)
    )
    assert [item.season for item in factors.decimal_factors] == [
        "regular",
        "summer",
        "ramadan",
    ]
    assert factors.ramadan == factors.regular
    assert all(isinstance(item.factor, Decimal) for item in factors.decimal_factors)


def test_simulated_shape_accepts_year_one_and_refuses_year_zero(tmp_path: Path) -> None:
    """Year 1 is a calendar. Year 0 is not. A zero daily rate is an allowed factor."""
    from custodian.tests.test_mobility_visitors import _year_card

    manifest = _manifest(tmp_path)
    daily = {"regular": Fraction(4), "summer": Fraction(4), "ramadan": Fraction(0)}
    _refused(
        "missing_calibration",
        lambda: simulated_month_shape(daily, manifest, _year_card(0)),
    )
    shape = simulated_month_shape(daily, manifest, _year_card(1))
    assert shape.shares[0] == Fraction(31, 365)
    assert sum(shape.shares, Fraction(0)) == 1
    assert shape.figures == ()


def test_anchor_text_joins_a_source_and_keeps_a_blank_source() -> None:
    """No source is the section alone. A source is source, space, section."""
    row = ScorecardRow(
        "F19",
        "target",
        "calibration_fit",
        (("", "section"), ("S37", "section")),
        Fraction(0),
        "",
        2025,
        "calibration fit, not a hold-out",
    )
    assert _anchor_text(row) == ("section", "S37 section")
    assert _anchors([{"section": "one"}, {"source_id": "S1", "section": "two"}]) == (
        ("", "one"),
        ("S1", "two"),
    )


def test_review_link_defaults_and_a_missing_key_are_blank() -> None:
    """A row without the key is unreviewed. An explicit blank zone is unmapped."""
    assert _reviewed({}) is False
    assert _reviewed({"reviewer_role": "reviewer", "reviewed_on": "2026-01-02"}) is True
    _refused(
        "unmapped_centre",
        lambda: _centre_links(
            ({"reviewer_role": "reviewer", "reviewed_on": "2026-01-02"},)
        ),
    )
    links = _centre_links(
        (
            {
                "venue_key": "syn_centre",
                "zone": "zone-alpha",
                "reviewer_role": "reviewer",
                "reviewed_on": "2026-01-02",
            },
        )
    )
    assert links == {"syn_centre": "zone-alpha"}


def test_project_visit_drops_a_name_and_refuses_a_blank_venue() -> None:
    """The kept row has no name field. An empty venue is unmapped."""
    row = {
        "venue_key": "syn_hall",
        "indicator": "visitors",
        "venue_kind": "museum_or_exhibition",
        "name": "SYN Hall",
        "value": 1,
        "period": "2031-01",
        "publisher": "Fixture Publisher",
        "licence_id": "fixture",
        "licence_basis": "fixture",
        "retrieved_utc": "2026-01-15T00:00:00Z",
        "sha256": "ab" * 32,
        "source_key": "visits_museum",
        "method": "invented",
    }
    link = {
        "venue_key": "syn_hall",
        "reviewer_role": "reviewer",
        "reviewed_on": "2026-01-02",
    }
    projected = _project_visit(row, (link,))
    assert "name" not in projected
    assert projected["venue_key"] == "syn_hall"
    _refused(
        "unmapped_venue_name", lambda: _project_visit({**row, "venue_key": ""}, (link,))
    )
    _refused(
        "wrong_series",
        lambda: _require_visit(
            {"venue_kind": "museum_or_exhibition", "indicator": "other"},
            "museum_or_exhibition",
            "visitors",
        ),
    )


def test_hotel_source_refuses_one_venue_field() -> None:
    """A venue key, a venue kind, or an indicator on a hotel row is the wrong source."""
    row = hotel_row("muni-north", "2024", "Hotels", 1)
    chain = chain_for((row,), HOTEL_SOURCE)
    _require_hotel_source(chain, (row,))
    for key in ("venue_key", "venue_kind", "indicator"):
        bad = {**row, key: "x"}
        _refused("wrong_source", lambda bad=bad: _require_hotel_source(chain, (bad,)))


def test_chain_reads_the_first_row_and_one_hash() -> None:
    """The chain publisher is the first row. Two publishers are a broken lineage."""
    row = hotel_row("muni-north", "2024", "Hotels", 1)
    chain = _chain((row,))
    assert chain.publisher == "Fixture Publisher"
    assert chain.dataset == HOTEL_SOURCE
    other = dict(row)
    other["publisher"] = "Other Publisher"
    _refused("source_hash", lambda: _one_lineage_hash((row, other)))
    _refused("missing_calibration", lambda: _hotel_periods((row, row)))


def test_occupancy_accepts_zero_and_one_and_refuses_either_blank() -> None:
    """0 and 1 are in the closed interval. A blank basis or digest is missing."""
    assert _occupancy(occupancy_chain("0")) == 0
    assert _occupancy(occupancy_chain("1")) == 1
    blank = occupancy_chain("1/2")
    _refused("missing_calibration", lambda: _occupancy(replace_basis(blank, "")))
    _refused("missing_calibration", lambda: _occupancy(replace_digest(blank, "")))


def test_complete_years_and_summer_window_keep_the_boundary(tmp_path: Path) -> None:
    """Year 1 is complete. A summer day that starts when it ends is that one day."""
    path = tmp_path / "manifest.yaml"
    write_manifest(path, years=(1,))
    assert read_complete_years(path) == (1,)
    same = tmp_path / "same.yaml"
    write_manifest(same, years=(2031,), summer_end="1 June")
    assert read_summer_window(same) == ((6, 1), (6, 1))
    _refused(
        "missing_calibration",
        lambda: read_complete_years(_manifest_years(tmp_path / "zero.yaml", (0,))),
    )


def test_room_carry_must_match_both_entries(tmp_path: Path) -> None:
    """A carry with the other guest count is missing, and the digest is the file."""
    path = tmp_path / "manifest.yaml"
    write_manifest(path, years=(2031,))
    read = _read_room_guest(path, NARROWED, None)
    assert read.rooms == 1
    assert read.guests == 1
    assert read.manifest_sha256 == hashlib.sha256(path.read_bytes()).hexdigest()
    _refused(
        "missing_calibration",
        lambda: _read_room_guest(
            path,
            NARROWED,
            RoomGuestCarry(Fraction(1), Fraction(2), read.manifest_sha256),
        ),
    )


def test_allocate_splits_by_positive_counts_only() -> None:
    """Two lodging cells, weights 1 and 2, of level 3, are 1 and 2. A zero cell is out."""
    supplies = {"muni-north": 3}
    places = (
        ("zone-alpha", 1, "lodging", 1),
        ("zone-alpha", 2, "lodging", 2),
        ("zone-alpha", 3, "lodging", 0),
    )
    located = {
        1: ("zone-alpha", "muni-north"),
        2: ("zone-alpha", "muni-north"),
        3: ("zone-alpha", "muni-north"),
    }
    levels, fallback = _allocate(
        supplies, Fraction(1), Fraction(1), Fraction(1), places, located
    )
    assert fallback == ()
    assert levels["muni-north"] == [
        ("zone-alpha", 1, Fraction(1), 1),
        ("zone-alpha", 2, Fraction(2), 2),
    ]


def test_scorecard_helpers_refuse_a_bool_and_an_empty_list() -> None:
    """A bool is not a year or a tolerance. An empty anchor list is missing."""
    _refused("missing_calibration", lambda: _optional_year(True))
    _refused("missing_calibration", lambda: _optional_year("2024"))
    assert _optional_year(0) == 0
    _refused("missing_calibration", lambda: _tolerance(True))
    assert _tolerance(None) is None
    assert _tolerance("1/2") == Fraction(1, 2)
    _refused("missing_calibration", lambda: _scorecard_rows([], "calibration"))
    _refused("missing_calibration", lambda: _scorecard_rows("rows", "calibration"))
    _refused("missing_calibration", lambda: _anchors([]))


def test_report_row_is_unrun_when_either_side_is_absent() -> None:
    """A result without an outcome, or an outcome without a result, did not run."""
    row = ScorecardRow(
        "F19",
        "largest monthly difference",
        "calibration_fit",
        (("S37", "section"),),
        Fraction(0),
        "",
        2025,
        "calibration fit, not a hold-out",
    )
    gap = seasonal_gap(_TWELVE, _TWELVE, Fraction(0))
    assert _report_row(row, None, gap).ran is False
    assert _report_row(row, "0", None).ran is False
    ran = _report_row(row, "0", gap)
    assert ran.ran is True
    assert ran.passed is True
    assert ran.result == "0"
    assert ran.source_anchors == ("S37 section",)


def test_visitor_levels_honour_a_mismatched_carry(tmp_path: Path) -> None:
    """The carry is read. A different guest count is missing calibration."""
    path = tmp_path / "levels"
    manifest = _manifest(path)
    digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
    _refused(
        "missing_calibration",
        lambda: visitor_levels(
            chain_for((hotel_row("muni-north", "2024", "Hotels", 1),), HOTEL_SOURCE),
            occupancy_chain("1/3"),
            manifest,
            frame_for(),
            places_for(),
            refused_keys=NARROWED,
            carry=RoomGuestCarry(Fraction(1), Fraction(2), digest),
            venue_keys=frozenset(),
        ),
    )


def replace_basis(chain: SourceChain, basis: str) -> SourceChain:
    """A chain with one basis replaced. The other fields stay."""
    return SourceChain(
        chain.publisher,
        chain.dataset,
        chain.licence,
        chain.retrieval_date,
        chain.sha256,
        basis,
        chain.payload,
        chain.source_id,
    )


def replace_digest(chain: SourceChain, digest: str) -> SourceChain:
    """A chain with one digest replaced."""
    return SourceChain(
        chain.publisher,
        chain.dataset,
        chain.licence,
        chain.retrieval_date,
        digest,
        chain.basis,
        chain.payload,
        chain.source_id,
    )


def _manifest_years(path: Path, years: tuple[int, ...]) -> Path:
    write_manifest(path, years=years)
    return path
