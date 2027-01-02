"""Visitor season, municipal share and the annual cross-check. Values are invented."""

from __future__ import annotations

import ast
import calendar
import hashlib
import json
import math
from dataclasses import fields, replace
from decimal import Decimal, localcontext
from fractions import Fraction
from pathlib import Path
from typing import cast

import pytest
import yaml
from custodian.tests.mobility_fixtures import (
    CELL_A,
    CELL_B,
    MANIFEST,
    ZONE_A,
    bound_seasons,
    one_zone_request,
    two_zone_request,
)
from custodian.tests.repository_root import repository_root
from custodian.tests.visitor_fixtures import (
    HEALTH_SOURCE,
    HOTEL_SOURCE,
    MUSEUM_SOURCE,
    bound_month_shape,
    chain_for,
    frame_for,
    health_links,
    health_raw,
    hotel_rows,
    lineage,
    museum_links,
    museum_raw,
    occupancy_chain,
    place,
    places_for,
    write_build_manifest,
    write_manifest,
    write_scorecard,
)
from hypothesis import example, given
from hypothesis import strategies as st

from eii_custodian.mobility.cube import (
    CubeResult,
    build_presence,
)
from eii_custodian.mobility.inputs import admit_inputs, load_schedule, load_split_rule
from eii_custodian.mobility.models import (
    EMPTY_SEASONS,
    S1_UNWRITTEN,
    BoundSeasons,
    EventNumbers,
    FrameCell,
    MobilityRefusal,
    PresenceRequest,
    SeasonFactor,
    SourceChain,
)
from eii_custodian.mobility.visitors import (
    AnnualCrossCheck,
    Figure,
    HealthZones,
    RoomGuestCarry,
    Scorecard,
    ScorecardRow,
    ZonePresence,
    admit_rows,
    admit_simulated_figure,
    annual_crosscheck,
    calibration_report,
    canonical_rows,
    fraction_to_decimal,
    health_visits_by_zone,
    load_scorecard,
    month_shape,
    municipal_share_check,
    project_venue_visits,
    read_complete_years,
    read_room_guest,
    read_summer_window,
    require_tolerance,
    scorecard_row,
    season_factors,
    seasonal_gap,
    share_digest,
    simulated_month_shape,
    visitor_entry_keys,
    visitor_levels,
)
from eii_custodian.publicdata.additions.common import AdditionError, FamilyParse
from eii_custodian.publicdata.additions.property_venues import (
    load_venue_crosswalk,
    parse_health_centres,
    parse_museum,
)
from eii_custodian.publicdata.fetch.registry import load_registry

SCORECARD = Path(__file__).resolve().parents[1] / "mobility" / "scorecard.yaml"
NARROWED = S1_UNWRITTEN - {
    "mob.rooms_per_hotel_facility",
    "mob.guests_per_occupied_room",
}
REVIEW = Path(__file__).resolve().parents[1] / "publicdata" / "review"
RECEIPT = {"retrieved_utc": "2026-03-04T05:06:07Z", "sha256": "ab" * 32}


def test_seasonal_gap_reproduces_the_worked_fixture() -> None:
    """Card C26: D is exactly 10/1,200. Equal to the tolerance passes; one unit above fails."""
    public = (Fraction(1, 12),) * 12
    simulated = (Fraction(110), Fraction(90), *([Fraction(100)] * 10))
    gap = Fraction(10, 1200)
    matched = seasonal_gap(public, simulated, gap)
    assert matched.gap == gap
    assert matched.passed is True
    assert matched.ran is True
    above = seasonal_gap(public, simulated, gap - Fraction(1, 1200))
    assert above.gap == gap
    assert above.passed is False
    with pytest.raises(MobilityRefusal) as missing:
        seasonal_gap(public, simulated, None)
    assert missing.value.reason == "missing_calibration"


def test_equal_season_values_follow_day_counts(tmp_path: Path) -> None:
    """A flat daily rate gives the day-count shape. The gap fixture uses the same share rule."""
    year = _f19_year()
    daily = {season: Fraction(4) for season in ("regular", "summer", "ramadan")}
    shape = simulated_month_shape(daily, MANIFEST, load_scorecard(SCORECARD))
    days = 366 if calendar.isleap(year) else 365
    expected = tuple(
        Fraction(calendar.monthrange(year, month)[1], days) for month in range(1, 13)
    )
    assert shape.shares == expected
    assert shape.provenance == "Simulated"
    assert shape.evidence == "observed"
    gap = seasonal_gap(
        (Fraction(1, 12),) * 12,
        (Fraction(110), Fraction(90), *([Fraction(100)] * 10)),
        Fraction(10, 1200),
    )
    assert gap.gap == Fraction(10, 1200)
    _ = tmp_path


def test_projection_keeps_the_parser_value_and_drops_names(tmp_path: Path) -> None:
    """Invented museum rows pass the reviewed crosswalk and become month shares."""
    manifest = _manifest(tmp_path)
    projected = project_venue_visits(*_museum(tmp_path / "museum"))
    for row in projected.rows:
        assert NAME_FIELDS.isdisjoint(row)
    shape = month_shape(projected.rows, projected.chain, manifest)
    assert shape.shares[0] == Fraction(47, 168)
    assert shape.shares[1] == Fraction(11, 168)
    assert sum(shape.shares, Fraction(0)) == 1
    assert shape.shares[0] != Fraction(44, 132)
    assert shape.provenance == "Public"
    assert shape.evidence == "observed"
    assert shape.caveat == "calculated"
    assert all(figure.provenance == "Public" for figure in shape.figures)


def test_month_shares_enter_the_manifest_as_the_visitor_season(
    tmp_path: Path,
) -> None:
    """The manifest binds the museum month shares to the resolved season."""
    manifest = _build_manifest(tmp_path)
    projected = project_venue_visits(*_museum(tmp_path / "museum"))
    shape = month_shape(projected.rows, projected.chain, manifest)
    # All twelve shares are bound to the resolved entry.
    assert shape.shares == (Fraction(47, 168),) + (Fraction(11, 168),) * 11
    # The manifest entry admits the shares: its declared years pick the rows
    # and its bytes sit in the shape's digests beside the source payload's
    # own hash and the canonical hash of the shares themselves.
    assert read_complete_years(manifest) == (2031, 2032)
    assert shape.digests == (
        projected.chain.sha256,
        hashlib.sha256(manifest.read_bytes()).hexdigest(),
        share_digest(shape.shares),
    )
    assert shape.payload == projected.chain.payload
    factors = season_factors(shape, manifest, load_scorecard(SCORECARD))
    assert load_split_rule(manifest) == "simulated_people"
    schedule = load_schedule(manifest)
    assert schedule.morning_start == 450
    assert schedule.friday_closure_minutes == 80
    expected = {
        "regular": fraction_to_decimal(factors.regular),
        "summer": fraction_to_decimal(factors.summer),
        "ramadan": fraction_to_decimal(factors.regular),
    }
    assert {item.season: item.factor for item in factors.decimal_factors} == expected
    # The wrapper carries the complete resolved calibration:
    # all twelve resolved shares, the (source, manifest, share) digest triple,
    # the source payload the resolution read and the calendar year the
    # factors were resolved under.
    bound = factors.decimal_factors
    assert bound.shares == shape.shares
    assert bound.digests == shape.digests
    assert bound.payload == shape.payload
    assert bound.year == _f19_year()
    source, manifest_sha, checksum = bound.digests
    request = replace(
        one_zone_request(tmp_path / "build"),
        manifest_path=manifest,
        visitor_seasons=factors.decimal_factors,
    )
    inputs = admit_inputs(request)
    _check_damaged_bindings(request)
    assert inputs.split_rule == "simulated_people"
    assert inputs.schedule.morning_start == 450
    assert inputs.schedule.friday_closure_minutes == 80
    assert inputs.visitor_seasons == expected
    # The three digest members are checked when the shape itself
    # enters factor resolution: each damaged MonthShape changes one member
    # and keeps the resolved shares and payload.
    for damaged_shape in (
        replace(shape, digests=("", manifest_sha, checksum)),
        replace(shape, digests=("0" * 64, manifest_sha, checksum)),
        replace(shape, digests=(source, "0" * 64, checksum)),
        replace(shape, digests=(source, manifest_sha, "")),
        replace(shape, digests=(source, manifest_sha, "0" * 64)),
        replace(shape, digests=(source, manifest_sha)),
        replace(shape, payload=b""),
    ):
        with pytest.raises(MobilityRefusal, match="source_hash"):
            season_factors(damaged_shape, manifest, load_scorecard(SCORECARD))
    result = build_presence(request)
    flat = build_presence(one_zone_request(tmp_path / "flat"))
    assert _visitor_people(result, "weekday", "summer", 0) == _visitor_people(
        flat, "weekday", "summer", 0
    ) * fraction_to_decimal(factors.summer)
    # A substituted manifest, or factors detached from this one, refuse.
    substituted = tmp_path / "substituted.yaml"
    substituted.write_text(
        manifest.read_text(encoding="utf-8").replace(
            'source_ids: ["S37"]', 'source_ids: ["S99"]'
        ),
        encoding="utf-8",
    )
    with pytest.raises(MobilityRefusal, match="source_hash"):
        season_factors(shape, substituted, load_scorecard(SCORECARD))
    detached = bound_month_shape(shape.shares, substituted)
    with pytest.raises(MobilityRefusal, match="source_hash"):
        season_factors(detached, manifest, load_scorecard(SCORECARD))
    with pytest.raises(MobilityRefusal, match="source_hash"):
        season_factors(shape.shares, manifest, load_scorecard(SCORECARD))
    _check_detached_seasons(request, substituted, tmp_path / "removed.yaml")


def _check_damaged_bindings(request: PresenceRequest) -> None:
    """Change only one part of each binding so the intended check is reached."""
    bound = request.visitor_seasons
    source, manifest_sha, checksum = bound.digests
    for damaged, reason in (
        (_rebound(bound, shares=()), "shape_not_partition"),
        (_rebound(bound, digests=(source, manifest_sha)), "source_hash"),
        (_rebound(bound, digests=("", manifest_sha, checksum)), "source_hash"),
        (
            _rebound(bound, digests=("0" * 64, manifest_sha, checksum)),
            "source_hash",
        ),
        (
            _rebound(bound, digests=(source, "0" * 64, checksum)),
            "source_hash",
        ),
        (_rebound(bound, digests=(source, manifest_sha, "")), "source_hash"),
        (
            _rebound(bound, digests=(source, manifest_sha, "0" * 64)),
            "source_hash",
        ),
        (_rebound(bound, payload=b""), "source_hash"),
        (_rebound(bound, year=None), "missing_calibration"),
        (
            _rebound(
                bound,
                rows=tuple(
                    SeasonFactor(item.season, item.factor * Decimal(2))
                    for item in bound
                ),
            ),
            "source_hash",
        ),
    ):
        with pytest.raises(MobilityRefusal, match=reason):
            build_presence(replace(request, visitor_seasons=damaged))


def _check_detached_seasons(
    request: PresenceRequest, substituted: Path, removed: Path
) -> None:
    """A season cannot travel to a substituted manifest or shed its binding."""
    manifest = request.manifest_path
    bound = request.visitor_seasons
    with pytest.raises(MobilityRefusal, match="source_hash"):
        build_presence(replace(request, manifest_path=substituted))
    document = yaml.safe_load(manifest.read_text(encoding="utf-8"))
    del document["mob.visitor_month_shape"]
    removed.write_text(yaml.safe_dump(document), encoding="utf-8")
    with pytest.raises(MobilityRefusal, match="source_hash"):
        build_presence(replace(request, manifest_path=removed))
    # Factors resolved against the substituted manifest are detached from the
    # admitted one and refuse at the same boundary.
    detached_factors = season_factors(
        bound_month_shape(bound.shares, substituted),
        substituted,
        load_scorecard(SCORECARD),
    )
    with pytest.raises(MobilityRefusal, match="source_hash"):
        build_presence(
            replace(request, visitor_seasons=detached_factors.decimal_factors)
        )
    # Plain tuples carry no binding, including a tuple of the original rows.
    with pytest.raises(MobilityRefusal, match="source_hash"):
        build_presence(
            replace(request, visitor_seasons=tuple(detached_factors.decimal_factors))
        )
    with pytest.raises(MobilityRefusal, match="source_hash"):
        build_presence(replace(request, visitor_seasons=tuple(bound)))
    with pytest.raises(MobilityRefusal, match="source_hash"):
        build_presence(replace(request, visitor_seasons=()))


def test_distinct_source_payloads_keep_their_source_identity(
    tmp_path: Path,
) -> None:
    """Two valid payloads with equal month shares keep their own source digest."""
    manifest = _build_manifest(tmp_path)
    projected = project_venue_visits(*_museum(tmp_path / "museum"))
    doubled = tuple({**row, "value": row["value"] * 2} for row in projected.rows)
    other = chain_for(doubled, projected.chain.source_id)
    assert other.sha256 != projected.chain.sha256
    original = month_shape(projected.rows, projected.chain, manifest)
    changed = month_shape(doubled, other, manifest)
    # The normalized shares and the factors they resolve stay equal; only the
    # carried source identity and its payload differ.
    assert original.shares == changed.shares
    assert original.digests[1:] == changed.digests[1:]
    assert original.digests[0] == projected.chain.sha256
    assert changed.digests[0] == other.sha256
    card = load_scorecard(SCORECARD)
    first = season_factors(original, manifest, card)
    second = season_factors(changed, manifest, card)
    assert (first.regular, first.summer) == (second.regular, second.summer)
    assert first.decimal_factors.shares == second.decimal_factors.shares
    assert first.decimal_factors.digests[0] != second.decimal_factors.digests[0]


def test_only_an_unlisted_year_cannot_supply_the_season(tmp_path: Path) -> None:
    """A full year of rows cannot stand in for a different year in the manifest."""
    manifest = tmp_path / "manifest.yaml"
    rows = tuple(
        _visit_row(
            "syn_hall", f"2031-{month:02d}", "museum_or_exhibition", "visitors", 1
        )
        for month in range(1, 13)
    )
    chain = chain_for(rows, MUSEUM_SOURCE)
    write_manifest(manifest, years=(2031,))
    assert month_shape(rows, chain, manifest).shares == (Fraction(1, 12),) * 12
    write_manifest(manifest, years=(2032,))
    with pytest.raises(MobilityRefusal, match=r"^missing_month$"):
        month_shape(rows, chain, manifest)


@given(places=st.integers(min_value=2, max_value=60))
@example(places=40)
def test_f20_rejects_even_a_tiny_transfer_between_municipalities(places: int) -> None:
    """The total is unchanged. Both differences must still count."""
    half = Fraction(1, 2)
    change = Fraction(1, 10**places)
    actual = {"north": half - change, "south": half + change}
    check = municipal_share_check(actual, {"north": half, "south": half})
    assert check.matched is False
    assert check.passed is False
    assert check.ran is True


def test_f21_tolerance_is_unwritten() -> None:
    card = load_scorecard(SCORECARD)
    assert scorecard_row(card, "F21").tolerance is None
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        require_tolerance(card, "F21")


def test_wrong_cross_check_alone_refuses(tmp_path: Path) -> None:
    card = _rewritten_scorecard(tmp_path, "identifier: X1", "identifier: F20", 1)
    with pytest.raises(MobilityRefusal, match=r"^unknown_enum$"):
        load_scorecard(card)


def test_event_entry_refuses_with_room_keys_admitted(tmp_path: Path) -> None:
    manifest = _manifest(tmp_path)
    assert read_room_guest(manifest, refused_keys=NARROWED).rooms == 1
    with manifest.open("a", encoding="utf-8") as handle:
        handle.write("nested:\n  - Event.invented: 1\n")
    with pytest.raises(MobilityRefusal, match=r"^s1_value_written$"):
        read_room_guest(manifest, refused_keys=NARROWED)


def test_cross_check_requires_a_tolerance_with_distinct_ranks() -> None:
    presence = (
        ZonePresence("zone-alpha", "2024", Fraction(1)),
        ZonePresence("zone-beta", "2024", Fraction(2)),
    )
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        annual_crosscheck(_two_zone_health(), presence, None)


def test_bound_seasons_requires_the_scorecard_year(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from custodian.tests import mobility_fixtures

    monkeypatch.setattr(
        mobility_fixtures, "load_scorecard", lambda _path: _year_card(None)
    )
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        bound_seasons()


def test_bound_seasons_refuses_a_nonpositive_annual_weight() -> None:
    assert [row.factor for row in bound_seasons()] == [Decimal(1)] * 3
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        bound_seasons(regular=Fraction(-1))


def test_a_year_outside_the_list_and_a_missing_month_are_not_filled(
    tmp_path: Path,
) -> None:
    """An extra year is ignored. A claimed year with a hole is refused."""
    manifest = _manifest(tmp_path)
    projected = project_venue_visits(*_museum(tmp_path / "museum"))
    assert month_shape(projected.rows, projected.chain, manifest).shares[0] == Fraction(
        47, 168
    )
    kept = tuple(
        row for row in projected.rows if not str(row["period"]).startswith("2031-06")
    )
    payload = _rechain(kept, MUSEUM_SOURCE)
    with pytest.raises(MobilityRefusal) as missing:
        month_shape(kept, payload, manifest)
    assert missing.value.reason == "missing_month"


def test_unmapped_and_unreviewed_names_stop_before_a_share(tmp_path: Path) -> None:
    """The parser refuses an unmapped name. The loader refuses an empty review mark."""
    with pytest.raises(AdditionError) as unmapped:
        _museum(tmp_path / "unmapped", museum="SYN Other")
    assert unmapped.value.name == "unmapped_venue_name"
    with pytest.raises(AdditionError) as unreviewed:
        _venues(tmp_path / "blank", museum_links().replace(",reviewer,", ",,"))
    assert unreviewed.value.name == "unreviewed_venue"


def test_projection_refuses_an_unreviewed_or_unknown_key(tmp_path: Path) -> None:
    """A hand-built crosswalk still has to be marked, and the key has to be in it."""
    row = _visit_row("syn_hall", "2031-01", "museum_or_exhibition", "visitors", 4)
    parsed = FamilyParse("pub_venue_visits", (row,), (), "2031-01", "2031-01", ())
    unmarked = ({**_link("syn_hall"), "reviewer_role": ""},)
    with pytest.raises(MobilityRefusal) as role:
        project_venue_visits(parsed, unmarked)
    assert role.value.reason == "unreviewed_venue"
    with pytest.raises(MobilityRefusal) as missing:
        project_venue_visits(parsed, (_link("syn_other"),))
    assert missing.value.reason == "unmapped_venue_name"


def test_a_name_put_back_on_a_projected_row_is_refused(tmp_path: Path) -> None:
    """The only road into the share is the projection, and a name does not re-enter."""
    projected = project_venue_visits(*_museum(tmp_path / "museum"))
    tainted = dict(projected.rows[0])
    tainted["name"] = "SYN Hall"
    with pytest.raises(MobilityRefusal) as named:
        month_shape(
            (tainted, *projected.rows[1:]), projected.chain, _manifest(tmp_path)
        )
    assert named.value.reason == "named_place"


def test_health_rows_do_not_enter_the_month_shape(tmp_path: Path) -> None:
    """The health series is not a monthly shape."""
    projected = project_venue_visits(*_health(tmp_path / "health"))
    with pytest.raises(MobilityRefusal) as refused:
        month_shape(projected.rows, projected.chain, _manifest(tmp_path))
    assert refused.value.reason == "wrong_series"


def test_the_shape_of_the_months_is_of_all_museums_and_of_none_alone(
    tmp_path: Path,
) -> None:
    """Two museums with opposite seasons: their visits are added, then divided."""
    rows = []
    for year in ("2031", "2032"):
        for month in range(1, 13):
            period = f"{year}-{month:02d}"
            for venue, value in (
                ("syn_hall", 13 if month == 1 else 1),
                ("syn_fort", 26 if month == 12 else 2),
            ):
                rows.append(
                    _visit_row(venue, period, "museum_or_exhibition", "visitors", value)
                )
    parsed = FamilyParse("pub_venue_visits", tuple(rows), (), "2031-01", "2032-12", ())
    both = project_venue_visits(parsed, (_link("syn_hall"), _link("syn_fort")))
    shares = month_shape(both.rows, both.chain, _manifest(tmp_path)).shares
    assert shares == (
        Fraction(15, 72),
        *(Fraction(3, 72) for _ in range(10)),
        Fraction(27, 72),
    )
    turned = tuple(reversed(both.rows))
    again = month_shape(turned, _rechain(turned, MUSEUM_SOURCE), _manifest(tmp_path))
    assert again.shares == shares


def test_a_changed_payload_or_digest_is_refused(tmp_path: Path) -> None:
    """The admitted numbers are the hashed bytes, not the row objects beside them."""
    projected = project_venue_visits(*_museum(tmp_path / "museum"))
    raw = bytearray(projected.chain.payload)
    raw[raw.index(ord("1"))] = ord("2")
    stale = replace(projected.chain, payload=bytes(raw))
    with pytest.raises(MobilityRefusal) as payload:
        admit_rows(stale)
    assert payload.value.reason == "source_hash"
    retitled = replace(projected.chain, sha256="cd" * 32)
    with pytest.raises(MobilityRefusal) as digest:
        admit_rows(retitled)
    assert digest.value.reason == "source_hash"


def test_lineage_hashes_must_agree(tmp_path: Path) -> None:
    """Rows of one source share one non-empty lineage hash."""
    _ = tmp_path
    first = _visit_row("syn_hall", "2031-01", "museum_or_exhibition", "visitors", 4)
    second = _visit_row(
        "syn_hall", "2031-02", "museum_or_exhibition", "visitors", 4, digest="cd" * 32
    )
    parsed = FamilyParse(
        "pub_venue_visits", (first, second), (), "2031-01", "2031-02", ()
    )
    with pytest.raises(MobilityRefusal) as differed:
        project_venue_visits(parsed, (_link("syn_hall"),))
    assert differed.value.reason == "source_hash"
    empty = _visit_row(
        "syn_hall", "2031-01", "museum_or_exhibition", "visitors", 4, digest=""
    )
    parsed_empty = FamilyParse(
        "pub_venue_visits", (empty,), (), "2031-01", "2031-01", ()
    )
    with pytest.raises(MobilityRefusal) as blank:
        project_venue_visits(parsed_empty, (_link("syn_hall"),))
    assert blank.value.reason == "missing_calibration"


def test_september_is_split_and_the_factors_keep_the_annual_mean() -> None:
    """The summer window includes 15 September. Ramadan takes the regular factor."""
    year = _f19_year()
    shares = (Fraction(2, 33),) * 8 + (Fraction(1, 3),) + (Fraction(2, 33),) * 3
    factors = season_factors(
        bound_month_shape(shares, MANIFEST), MANIFEST, load_scorecard(SCORECARD)
    )
    window = read_summer_window(MANIFEST)
    assert window == ((6, 1), (9, 15))
    regular, summer = _mean_factors(shares, year, window[1][1])
    assert factors.regular == regular
    assert factors.summer == summer
    assert factors.ramadan == factors.regular
    whole = _mean_factors(shares, year, 30)
    assert factors.summer != whole[1]
    days = 366 if calendar.isleap(year) else 365
    summer_days = _season_days(year, window[1][1])
    weighted = (
        factors.summer * summer_days + factors.regular * (days - summer_days)
    ) / days
    assert weighted == 1


def test_a_shape_that_is_not_a_partition_is_refused() -> None:
    """Twelve shares must sum to one. A negative share is refused."""
    with pytest.raises(MobilityRefusal) as negative:
        season_factors(
            bound_month_shape((Fraction(-1),) + (Fraction(1, 11),) * 11, MANIFEST),
            MANIFEST,
            load_scorecard(SCORECARD),
        )
    assert negative.value.reason == "shape_not_partition"
    with pytest.raises(MobilityRefusal) as short:
        season_factors(
            bound_month_shape((Fraction(1, 12),) * 11, MANIFEST),
            MANIFEST,
            load_scorecard(SCORECARD),
        )
    assert short.value.reason == "shape_not_partition"


def test_factor_one_keeps_the_one_zone_cube(tmp_path: Path) -> None:
    """Factor 1 leaves the fixture cube on its previous visitor count."""
    result = build_presence(one_zone_request(tmp_path))
    noon = [
        row
        for row in result.presence
        if row.day_type == "weekday" and row.summer is False and row.hour == 12
    ]
    assert {row.segment: row.panel_devices for row in noon} == {
        "resident": 25,
        "worker": 25,
        "visitor": 25,
    }
    assert _visitor_people(result, "weekday", "regular", 0) == Decimal(250)
    assert _visitor_people(result, "weekday", "summer", 0) == Decimal(250)


def test_summer_factor_scales_visitors_only(tmp_path: Path) -> None:
    """A summer factor of 2 doubles summer visitors. Residents and workers stay put."""
    base = one_zone_request(tmp_path)
    low = build_presence(base)
    # The weights 13892:52947 resolve the summer factor to exactly two.
    high = build_presence(
        replace(
            base,
            visitor_seasons=bound_seasons(
                regular=Fraction(13892), summer=Fraction(52947)
            ),
        )
    )
    assert _visitor_people(high, "weekday", "summer", 0) == Decimal(500)
    assert _visitor_people(low, "weekday", "summer", 0) == Decimal(250)
    assert _activity_rows(high, "resident_not_working") == _activity_rows(
        low, "resident_not_working"
    )
    assert _activity_rows(high, "office_worker") == _activity_rows(low, "office_worker")
    assert _segment_rows(high, "resident") == _segment_rows(low, "resident")
    assert _segment_rows(high, "worker") == _segment_rows(low, "worker")


def test_an_event_day_moves_the_regular_scaled_visitors(tmp_path: Path) -> None:
    """Event days use the regular factor. The moved visitors are that scaled stock."""
    request = two_zone_request(tmp_path)
    events = dict(request.events)
    events["national_day"] = EventNumbers(
        attendance=Decimal("100"),
        start_slot=10,
        end_slot=14,
        arrival_slots=0,
        departure_slots=0,
    )
    # The weights 92:19 resolve the regular factor to exactly five quarters.
    scaled_request = replace(
        request,
        events=events,
        visitor_seasons=bound_seasons(regular=Fraction(92), summer=Fraction(19)),
    )
    scaled = build_presence(scaled_request)
    found = _cell_people(scaled, "national_day", "regular", 12, "visitor", CELL_A)
    assert found == Decimal("4994.053071053544053272135809")
    assert found != _remaining_unscaled(scaled_request)
    unscaled = build_presence(replace(scaled_request, visitor_seasons=bound_seasons()))
    assert _cell_people(
        unscaled, "national_day", "regular", 12, "visitor", CELL_A
    ) == Decimal("3995.081793639054470284781489")
    assert found != _cell_people(
        unscaled, "national_day", "regular", 12, "visitor", CELL_A
    )


def test_cube_visitor_months_use_the_tolerance_written_beforehand(
    tmp_path: Path,
) -> None:
    """F19 reads half-hour visitor people, then the scorecard tolerance written first."""
    public = (Fraction(1, 12),) * 12
    expected = simulated_month_shape(
        {"regular": Fraction(250), "summer": Fraction(500), "ramadan": Fraction(250)},
        MANIFEST,
        load_scorecard(SCORECARD),
    )
    gap = seasonal_gap(public, expected.shares, Fraction(1)).gap
    assert gap > 0
    card_path = tmp_path / "scorecard.yaml"
    write_scorecard(card_path, f19=str(gap), x1="1/5")
    # The weights 92:199 resolve to a summer factor of exactly twice the
    # regular factor, so the simulated month shape keeps the flat
    # (1, 2, 1)-proportional daily levels the expected gap is computed from.
    request = replace(
        one_zone_request(tmp_path),
        visitor_seasons=bound_seasons(regular=Fraction(92), summer=Fraction(199)),
    )
    result = build_presence(request)
    daily = {
        "regular": Fraction(_visitor_people(result, "weekday", "regular", 0)),
        "summer": Fraction(_visitor_people(result, "weekday", "summer", 0)),
        "ramadan": Fraction(_visitor_people(result, "weekday", "ramadan", 0)),
    }
    simulated = simulated_month_shape(daily, MANIFEST, load_scorecard(SCORECARD))
    tolerance = require_tolerance(load_scorecard(card_path), "F19")
    assert seasonal_gap(public, simulated.shares, tolerance).passed is True
    tight = tmp_path / "tight.yaml"
    write_scorecard(tight, f19=str(gap - Fraction(1, 1200)), x1="1/5")
    smaller = require_tolerance(load_scorecard(tight), "F19")
    assert seasonal_gap(public, simulated.shares, smaller).passed is False


def test_admission_refuses_empty_repeated_unknown_and_negative_factors(
    tmp_path: Path,
) -> None:
    """The four season plants: empty, repeated, unknown, negative."""
    request = one_zone_request(tmp_path)
    with pytest.raises(MobilityRefusal) as empty:
        admit_inputs(replace(request, visitor_seasons=()))
    assert empty.value.reason == "source_hash"
    with pytest.raises(MobilityRefusal) as repeated:
        admit_inputs(
            replace(
                request,
                visitor_seasons=_rebound(
                    request.visitor_seasons,
                    rows=(
                        SeasonFactor("regular", Decimal(1)),
                        SeasonFactor("regular", Decimal(1)),
                        SeasonFactor("summer", Decimal(1)),
                    ),
                ),
            )
        )
    assert repeated.value.reason == "missing_calibration"
    with pytest.raises(MobilityRefusal) as unknown:
        admit_inputs(
            replace(
                request,
                visitor_seasons=_rebound(
                    request.visitor_seasons,
                    rows=(
                        SeasonFactor("regular", Decimal(1)),
                        SeasonFactor("summer", Decimal(1)),
                        SeasonFactor("autumn", Decimal(1)),
                    ),
                ),
            )
        )
    assert unknown.value.reason == "unknown_enum"
    with pytest.raises(MobilityRefusal) as negative:
        admit_inputs(
            replace(
                request,
                visitor_seasons=_rebound(
                    request.visitor_seasons,
                    rows=(
                        SeasonFactor("regular", Decimal(1)),
                        SeasonFactor("summer", Decimal(1)),
                        SeasonFactor("ramadan", Decimal(-1)),
                    ),
                ),
            )
        )
    assert negative.value.reason == "invalid_factor"


@pytest.mark.parametrize("case", ["duplicate", "missing"])
def test_one_season_row_change_reaches_its_own_guard(tmp_path: Path, case: str) -> None:
    """One row change of a valid binding: a repeated season, or one season missing.

    Shares, the three digests, the year and the payload stay as resolved, so the
    refusal comes from the duplicate guard or the complete-set guard alone.
    """
    request = one_zone_request(tmp_path)
    bound = request.visitor_seasons
    admit_inputs(request)
    rows = (*bound, bound[0]) if case == "duplicate" else tuple(bound)[:-1]
    damaged = _rebound(bound, rows=rows)
    assert (damaged.shares, damaged.digests, damaged.year, damaged.payload) == (
        bound.shares,
        bound.digests,
        bound.year,
        bound.payload,
    )
    with pytest.raises(MobilityRefusal) as refused:
        admit_inputs(replace(request, visitor_seasons=damaged))
    assert refused.value.reason == "missing_calibration"


@pytest.mark.parametrize(
    ("member", "reason"),
    [
        ("wrapper", "source_hash"),
        ("row", "person_row"),
        ("extra_digest", "source_hash"),
        ("digests", "source_hash"),
        ("shares", "shape_not_partition"),
        ("payload", "source_hash"),
        ("year", "missing_calibration"),
        ("flag", "missing_calibration"),
        ("season", "unknown_enum"),
    ],
)
def test_malformed_season_members_refuse(
    tmp_path: Path, member: str, reason: str
) -> None:
    class OtherBinding(BoundSeasons):
        pass

    class OtherRow(SeasonFactor):
        pass

    request = one_zone_request(tmp_path)
    bound = request.visitor_seasons
    damaged = {
        "wrapper": OtherBinding(
            bound, bound.shares, bound.digests, bound.year, bound.payload
        ),
        "row": _rebound(bound, rows=(OtherRow("regular", Decimal(1)), *bound[1:])),
        "extra_digest": _rebound(bound, digests=(*bound.digests, "extra")),
        "flag": _rebound(bound, year=True),
        "digests": _rebound(bound, digests=list(bound.digests)),
        "shares": _rebound(bound, shares=list(bound.shares)),
        "payload": _rebound(bound, payload=bytearray(bound.payload)),
        "year": _rebound(bound, year=0),
        "season": _rebound(bound, rows=(replace(bound[0], season=[]), *bound[1:])),
    }
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        admit_inputs(replace(request, visitor_seasons=damaged[member]))


def test_omitting_the_visitor_season_refuses(tmp_path: Path) -> None:
    values = vars(one_zone_request(tmp_path)).copy()
    values.pop("visitor_seasons", None)
    request = PresenceRequest(**values)
    with pytest.raises(MobilityRefusal, match=r"^source_hash$"):
        admit_inputs(request)
    assert request.visitor_seasons is EMPTY_SEASONS


def test_hotel_supply_sets_the_level_and_the_share(tmp_path: Path) -> None:
    """Latest year, both facility types, equal share per place, exact municipal shares."""
    levels = _levels(tmp_path)
    by_cell = {(zone, cell): visitors for zone, cell, visitors in levels.cell_visitors}
    assert by_cell[("zone-alpha", 201)] == Fraction(1, 3)
    assert by_cell[("zone-alpha", 202)] == Fraction(2, 3)
    assert by_cell[("zone-beta", 203)] == Fraction(2)
    assert by_cell[("zone-east", 205)] == Fraction(1, 4)
    assert by_cell[("zone-east", 206)] == Fraction(3, 4)
    assert levels.fallback_codes == ("muni-east",)
    shares = dict(levels.supply_shares)
    assert shares["muni-north"] == Fraction(1, 4)
    assert shares["muni-south"] == Fraction(1, 2)
    check = municipal_share_check(
        dict(levels.simulated_shares), dict(levels.supply_shares)
    )
    assert check.matched is True
    assert check.passed is True
    assert all(row.kind == "lodging" for row in levels.cell_weights)
    assert {(row.zone, row.cell): row.weight for row in levels.cell_weights}[
        ("zone-alpha", 201)
    ] == Decimal(1)
    assert all(figure.subject_kind == "area" for figure in levels.figures)
    assert all("name" not in figure.subject_key for figure in levels.figures)


def test_level_inputs_that_are_missing_negative_or_named_are_refused(
    tmp_path: Path,
) -> None:
    """Each planted bad input refuses, including a venue chain used as hotels."""
    manifest = _manifest(tmp_path)
    hotels = chain_for(hotel_rows(), HOTEL_SOURCE)
    occupied = occupancy_chain("1/3")
    frame = frame_for()
    places = places_for()
    museum = project_venue_visits(*_museum(tmp_path / "museum"))
    with pytest.raises(MobilityRefusal) as source:
        visitor_levels(
            museum.chain,
            occupied,
            manifest,
            frame,
            places,
            refused_keys=NARROWED,
            venue_keys=frozenset(),
        )
    assert source.value.reason == "wrong_source"
    with pytest.raises(MobilityRefusal) as fields:
        visitor_levels(
            hotels,
            occupied,
            manifest,
            frame,
            museum.rows,
            refused_keys=NARROWED,
            venue_keys=frozenset(),
        )
    assert fields.value.reason == "wrong_source"
    with pytest.raises(MobilityRefusal) as absent:
        visitor_levels(
            hotels,
            None,
            manifest,
            frame,
            places,
            refused_keys=NARROWED,
            venue_keys=frozenset(),
        )
    assert absent.value.reason == "missing_calibration"
    with pytest.raises(MobilityRefusal) as high:
        visitor_levels(
            hotels,
            occupancy_chain("2"),
            manifest,
            frame,
            places,
            refused_keys=NARROWED,
            venue_keys=frozenset(),
        )
    assert high.value.reason == "missing_calibration"
    ghost = (*hotel_rows(), _hotel("muni-ghost", "2024", "Hotels", 1))
    with pytest.raises(MobilityRefusal) as unmapped:
        visitor_levels(
            chain_for(ghost, HOTEL_SOURCE),
            occupied,
            manifest,
            frame,
            places,
            refused_keys=NARROWED,
            venue_keys=frozenset(),
        )
    assert unmapped.value.reason == "unmapped_municipality"
    named = (
        *places,
        {
            "zone": "zone-alpha",
            "cell": 201,
            "kind": "lodging",
            "count": 1,
            "place_id": "syn-place",
        },
    )
    with pytest.raises(MobilityRefusal) as place:
        visitor_levels(
            hotels,
            occupied,
            manifest,
            frame,
            named,
            refused_keys=NARROWED,
            venue_keys=frozenset(),
        )
    assert place.value.reason == "named_place"
    negative = (place_row for place_row in places if False)
    _ = negative
    bad_count = tuple(
        {**row, "count": -1} if row["cell"] == 201 else row for row in places
    )
    with pytest.raises(MobilityRefusal) as below:
        visitor_levels(
            hotels,
            occupied,
            manifest,
            frame,
            bad_count,
            refused_keys=NARROWED,
            venue_keys=frozenset(),
        )
    assert below.value.reason == "negative_count"


def test_a_zone_in_two_municipalities_is_refused(tmp_path: Path) -> None:
    """One zone cannot take a level from two municipalities."""
    frame = (*frame_for(), FrameCell(207, 76, "zone-alpha", 9, "muni-south"))
    with pytest.raises(MobilityRefusal) as mixed:
        visitor_levels(
            chain_for(hotel_rows(), HOTEL_SOURCE),
            occupancy_chain("1/3"),
            _manifest(tmp_path),
            frame,
            places_for(),
            refused_keys=NARROWED,
            venue_keys=frozenset(),
        )
    assert mixed.value.reason == "mixed_municipality"


def test_default_guard_reads_room_entries_and_refuses_an_unwritten_key(
    tmp_path: Path,
) -> None:
    """Decision 0334 wrote the two keys. A key without a record still refuses."""
    path = _manifest(tmp_path)
    assert read_room_guest(path).rooms == 1
    committed = yaml.safe_load(MANIFEST.read_bytes())
    with path.open("a", encoding="utf-8") as handle:
        handle.write(
            yaml.safe_dump(
                {
                    key: committed[key]
                    for key in (
                        "name.min_edit_distance",
                        "mob.split_nationality_from_simulated",
                    )
                }
            )
        )
    assert load_split_rule(path) == "simulated_people"
    assert read_room_guest(path).rooms == 1
    with path.open("a", encoding="utf-8") as handle:
        handle.write("emp.municipal_share_census_weight: 1\n")
    with pytest.raises(MobilityRefusal) as blocked:
        load_split_rule(path)
    assert blocked.value.reason == "s1_value_written"
    with pytest.raises(MobilityRefusal) as reader:
        read_room_guest(path)
    assert reader.value.reason == "s1_value_written"
    read = read_room_guest(path, refused_keys=frozenset())
    assert read.rooms == 1
    assert read.guests == 1


def test_room_entries_refuse_a_broken_contract(tmp_path: Path) -> None:
    """Missing range, missing sweep, a value outside its range, a bad carry, a bad hash."""
    missing_range = tmp_path / "range.yaml"
    write_manifest(missing_range, years=(2031, 2032), room_range=None)
    with pytest.raises(MobilityRefusal) as no_range:
        read_room_guest(missing_range, refused_keys=NARROWED)
    assert no_range.value.reason == "missing_calibration"
    missing_sweep = tmp_path / "sweep.yaml"
    write_manifest(missing_sweep, years=(2031, 2032), room_sweep=None)
    with pytest.raises(MobilityRefusal) as no_sweep:
        read_room_guest(missing_sweep, refused_keys=NARROWED)
    assert no_sweep.value.reason == "missing_calibration"
    outside = tmp_path / "outside.yaml"
    write_manifest(
        outside,
        years=(2031, 2032),
        rooms="5",
        room_range="1 to 3",
        room_sweep='["1", "5", "3"]',
    )
    with pytest.raises(MobilityRefusal) as high:
        read_room_guest(outside, refused_keys=NARROWED)
    assert high.value.reason == "missing_calibration"
    path = _manifest(tmp_path / "carry")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    with pytest.raises(MobilityRefusal) as unlike:
        read_room_guest(
            path,
            refused_keys=NARROWED,
            carry=RoomGuestCarry(Fraction(2), Fraction(1), digest),
        )
    assert unlike.value.reason == "missing_calibration"
    with pytest.raises(MobilityRefusal) as wrong:
        read_room_guest(
            path,
            refused_keys=NARROWED,
            carry=RoomGuestCarry(Fraction(1), Fraction(1), "00"),
        )
    assert wrong.value.reason == "source_hash"


def test_production_code_does_not_narrow_the_unwritten_set(tmp_path: Path) -> None:
    """Only a test may pass the guard argument. A planted file is caught."""
    root = repository_root(Path(__file__))
    assert _guard_calls(root / "custodian" / "src") == ()
    assert _guard_calls(root / "scripts") == ()
    planted = tmp_path / "plant.py"
    planted.write_text(
        "load_split_rule(path, refused_keys=narrowed)\n", encoding="utf-8"
    )
    assert _guard_calls(tmp_path) == ("load_split_rule(path, refused_keys=narrowed)",)


def test_health_cross_check_uses_average_ranks_and_the_latest_year(
    tmp_path: Path,
) -> None:
    """A tie uses average ranks. An earlier year is not the period. An extra zone drops."""
    projected = project_venue_visits(*_health(tmp_path / "health"))
    zones = health_visits_by_zone(projected.rows, projected.chain, _mapping())
    assert zones.period == "2024"
    assert dict(zones.totals)["zone-alpha"] == 5
    presence = (
        ZonePresence("zone-alpha", "2024", Fraction(1)),
        ZonePresence("zone-beta", "2024", Fraction(2)),
        ZonePresence("zone-gamma", "2024", Fraction(3)),
    )
    expected = (Decimal(3) / Decimal(2)) / Decimal(3).sqrt()
    result = annual_crosscheck(zones, presence, Fraction(0))
    assert result.coefficient == expected
    assert result.passed is True
    assert result.ran is True
    assert [item.name for item in fields(AnnualCrossCheck)] == [
        "coefficient",
        "passed",
        "ran",
    ]
    extra = (*presence, ZonePresence("zone-delta", "2024", Fraction(7)))
    assert annual_crosscheck(zones, extra, Fraction(0)).coefficient == expected
    with pytest.raises(MobilityRefusal) as other_year:
        annual_crosscheck(
            zones,
            (ZonePresence("zone-alpha", "2023", Fraction(1)), *presence[1:]),
            Fraction(0),
        )
    assert other_year.value.reason == "mixed_period"


def test_cross_check_plants_refuse(tmp_path: Path) -> None:
    """Unreviewed mapping, a museum row, a constant series, and a null tolerance."""
    unmarked = ({**_mapping()[0], "reviewer_role": ""}, *_mapping()[1:])
    projected = project_venue_visits(*_health(tmp_path / "health"))
    with pytest.raises(MobilityRefusal) as role:
        health_visits_by_zone(projected.rows, projected.chain, unmarked)
    assert role.value.reason == "unreviewed_venue"
    museum = project_venue_visits(*_museum(tmp_path / "museum"))
    with pytest.raises(MobilityRefusal) as museum_row:
        health_visits_by_zone(museum.rows, museum.chain, _mapping())
    assert museum_row.value.reason == "wrong_series"
    monthly = _visit_row(
        "venue:visits_phcc:1", "2032-06", "health_centre", "patient_visits", 5
    )
    chained = chain_for((monthly,), HEALTH_SOURCE)
    with pytest.raises(MobilityRefusal) as period:
        health_visits_by_zone((monthly,), chained, _mapping())
    assert period.value.reason == "not_annual"
    zones = health_visits_by_zone(projected.rows, projected.chain, _mapping())
    flat = (
        ZonePresence("zone-alpha", "2024", Fraction(4)),
        ZonePresence("zone-beta", "2024", Fraction(4)),
        ZonePresence("zone-gamma", "2024", Fraction(4)),
    )
    with pytest.raises(MobilityRefusal) as constant:
        annual_crosscheck(zones, flat, Fraction(1, 5))
    assert constant.value.reason == "undefined_correlation"
    with pytest.raises(MobilityRefusal) as missing:
        annual_crosscheck(zones, flat, None)
    assert missing.value.reason == "missing_calibration"


def test_labels_subjects_and_the_report_keep_the_two_sections(tmp_path: Path) -> None:
    """Provenance and evidence stay apart. An unrun check has no outcome."""
    gap = seasonal_gap((Fraction(1, 12),) * 12, (Fraction(1, 12),) * 12, Fraction(0))
    assert gap.caveat == "seasonal_shape_only"
    assert gap.public_provenance == "Public"
    assert gap.public_evidence == "observed"
    assert gap.public_caveat == "calculated"
    assert gap.simulated_provenance == "Simulated"
    assert gap.simulated_evidence == "observed"
    assert "Inferred" not in (gap.provenance, gap.evidence, gap.public_provenance)
    card = load_scorecard(SCORECARD)
    report = calibration_report(card, f19=gap, f20=None, fallback_count=1, x1=None)
    assert [row.target for row in report.calibration][:1] == [
        "largest monthly difference"
    ]
    assert report.calibration[0].classification == "calibration fit, not a hold-out"
    assert report.cross_check[0].target == "Spearman rank correlation"
    assert report.cross_check[0].classification == "annual cross-check, not a hold-out"
    assert report.cross_check[0].ran is False
    assert report.cross_check[0].passed is None
    assert report.calibration[2].result == "1"
    for row in (*report.calibration, *report.cross_check):
        assert [item.name for item in fields(row)] == [
            "source_anchors",
            "target",
            "classification",
            "result",
            "ran",
            "passed",
        ]
    with pytest.raises(MobilityRefusal) as place:
        admit_simulated_figure(
            Figure(
                "place_public", "syn_hall", Fraction(1), "Simulated", "observed", ""
            ),
            frozenset(),
        )
    assert place.value.reason == "named_place"
    with pytest.raises(MobilityRefusal) as venue:
        admit_simulated_figure(
            Figure("area", "syn_hall", Fraction(1), "Simulated", "observed", ""),
            frozenset({"syn_hall"}),
        )
    assert venue.value.reason == "named_place"
    text = " ".join(
        f"{row.source_anchors} {row.target} {row.result}"
        for row in (*report.calibration, *report.cross_check)
    )
    for word in _banned():
        assert word not in text.casefold()
    source = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "eii_custodian"
        / "mobility"
        / "visitors.py"
    ).read_text(encoding="utf-8")
    for word in _banned():
        assert word not in source.casefold()
    for name in globals():
        if name.startswith("test_"):
            for word in _banned():
                assert word not in name
    _ = tmp_path


def test_committed_files_hold_the_values_of_0332_and_refuse_the_unwritten_one() -> None:
    """The committed files load. F19 and the years are written. X1 stays absent."""
    assert load_split_rule(MANIFEST)
    load_schedule(MANIFEST)
    assert visitor_entry_keys(MANIFEST) == (
        "mob.hotel_occupancy",
        "mob.visitor_month_shape",
        "mob.visitor_share_by_municipality",
        "sched.summer_end",
        "sched.summer_start",
    )
    assert tuple(read_complete_years(MANIFEST)) == (2015, 2023, 2024)
    assumed = read_room_guest(MANIFEST)
    assert (assumed.rooms, assumed.guests) == (203, Fraction(7, 5))
    card = load_scorecard(SCORECARD)
    assert scorecard_row(card, "F19").year == 2025
    assert scorecard_row(card, "X1").tie_rule == "average_ranks"
    assert scorecard_row(card, "F20").target == "exact"
    assert require_tolerance(card, "F19") == Fraction(
        891549565257038, 25922592791532855
    )
    assert scorecard_row(card, "X1").tolerance is None
    with pytest.raises(MobilityRefusal) as x1:
        require_tolerance(card, "X1")
    assert x1.value.reason == "missing_calibration"
    assert require_tolerance(card, "F20") == 0


def test_a_stand_in_scorecard_gives_its_tolerances_and_rejects_a_broken_shape(
    tmp_path: Path,
) -> None:
    """Invented tolerances are returned. Each break of the row shape refuses."""
    path = tmp_path / "card.yaml"
    write_scorecard(path, f19="1/50", x1="1/5")
    card = load_scorecard(path)
    assert require_tolerance(card, "F19") == Fraction(1, 50)
    assert require_tolerance(card, "X1") == Fraction(1, 5)
    broken = tmp_path / "broken.yaml"
    broken.write_text(
        path.read_text(encoding="utf-8").replace("F19", "F21"), encoding="utf-8"
    )
    with pytest.raises(MobilityRefusal) as unknown:
        load_scorecard(broken)
    assert unknown.value.reason == "unknown_enum"
    dropped = tmp_path / "dropped.yaml"
    dropped.write_text(
        path.read_text(encoding="utf-8").replace('    tolerance: "1/50"\n', ""),
        encoding="utf-8",
    )
    with pytest.raises(MobilityRefusal) as missing_field:
        load_scorecard(dropped)
    assert missing_field.value.reason == "missing_calibration"
    no_section = tmp_path / "section.yaml"
    no_section.write_text(
        "calibration:\n"
        + path.read_text(encoding="utf-8")
        .split("cross_check:")[0]
        .split("calibration:\n", 1)[1],
        encoding="utf-8",
    )
    with pytest.raises(MobilityRefusal) as missing_section:
        load_scorecard(no_section)
    assert missing_section.value.reason == "missing_calibration"
    ordinal = tmp_path / "ordinal.yaml"
    write_scorecard(ordinal, f19="1/50", x1="1/5", tie_rule="ordinal")
    with pytest.raises(MobilityRefusal) as tie:
        load_scorecard(ordinal)
    assert tie.value.reason == "unknown_enum"


def test_the_visitor_path_is_byte_identical(tmp_path: Path) -> None:
    """Two runs of the visitor path produce the same canonical bytes."""
    assert _canonical(tmp_path / "one") == _canonical(tmp_path / "two")


def test_planted_f20_differing_shares_fail() -> None:
    """F20 with unequal shares reports both flags false."""
    result = municipal_share_check(
        {"muni-north": Fraction(1, 2), "muni-south": Fraction(1, 2)},
        {"muni-north": Fraction(1, 3), "muni-south": Fraction(2, 3)},
    )
    assert result.matched is False
    assert result.passed is False
    assert result.ran is True


def test_planted_f20_differing_municipalities_refuse() -> None:
    """A municipality on only one side of F20 refuses."""
    with pytest.raises(MobilityRefusal) as caught:
        municipal_share_check({"muni-north": Fraction(1)}, {"muni-south": Fraction(1)})
    assert caught.value.reason == "missing_calibration"


def test_planted_f20_empty_municipalities_refuse() -> None:
    """An empty municipality set refuses."""
    with pytest.raises(MobilityRefusal) as caught:
        municipal_share_check({}, {})
    assert caught.value.reason == "missing_calibration"


def test_planted_centre_zone_missing_from_presence_refuses() -> None:
    """A centre zone with no presence row refuses."""
    health = _two_zone_health()
    with pytest.raises(MobilityRefusal) as caught:
        annual_crosscheck(
            health,
            (ZonePresence("zone-alpha", "2024", Fraction(1)),),
            Fraction(0),
        )
    assert caught.value.reason == "missing_calibration"


def test_planted_fewer_than_two_zones_refuse() -> None:
    """One centre zone leaves the correlation undefined."""
    health = HealthZones("2024", (("zone-alpha", Fraction(3)),), ("ab",))
    with pytest.raises(MobilityRefusal) as caught:
        annual_crosscheck(
            health,
            (ZonePresence("zone-alpha", "2024", Fraction(1)),),
            Fraction(0),
        )
    assert caught.value.reason == "undefined_correlation"


def test_planted_constant_health_series_refuses() -> None:
    """Equal patient totals on two zones leave the correlation undefined."""
    health = HealthZones(
        "2024",
        (("zone-alpha", Fraction(3)), ("zone-beta", Fraction(3))),
        ("ab",),
    )
    with pytest.raises(MobilityRefusal) as caught:
        annual_crosscheck(
            health,
            (
                ZonePresence("zone-alpha", "2024", Fraction(1)),
                ZonePresence("zone-beta", "2024", Fraction(2)),
            ),
            Fraction(0),
        )
    assert caught.value.reason == "undefined_correlation"


def test_planted_f19_row_without_a_year_refuses(tmp_path: Path) -> None:
    """An F19 row that omits the year refuses."""
    path = tmp_path / "card.yaml"
    write_scorecard(path, f19="1/50", x1="1/5")
    path.write_text(
        path.read_text(encoding="utf-8").replace("    year: 2025\n", ""),
        encoding="utf-8",
    )
    with pytest.raises(MobilityRefusal) as caught:
        load_scorecard(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_scorecard_kind_mismatch_refuses(tmp_path: Path) -> None:
    """A calibration row of the cross-check kind refuses."""
    path = _rewritten_scorecard(
        tmp_path, "    kind: calibration_fit\n", "    kind: annual_cross_check\n", 1
    )
    with pytest.raises(MobilityRefusal) as caught:
        load_scorecard(path)
    assert caught.value.reason == "unknown_enum"


def test_planted_scorecard_extra_field_refuses(tmp_path: Path) -> None:
    """A row field outside the closed set refuses."""
    path = _rewritten_scorecard(
        tmp_path, "  - identifier: F19\n", "  - identifier: F19\n    note: extra\n", 1
    )
    with pytest.raises(MobilityRefusal) as caught:
        load_scorecard(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_scorecard_row_that_is_not_an_object_refuses(tmp_path: Path) -> None:
    """A calibration entry that is not an object refuses."""
    path = _rewritten_scorecard(
        tmp_path,
        "  - identifier: F20\n"
        "    target: exact\n"
        "    kind: calibration_fit\n"
        "    source_anchors:\n"
        "      - source_id: S39\n"
        '        section: "### 12.8 Visitors: level, municipal share and season"\n'
        "    tolerance: 0\n"
        '    classification: "calibration fit, not a hold-out"\n',
        "  - 3\n",
        1,
    )
    with pytest.raises(MobilityRefusal) as caught:
        load_scorecard(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_anchors_that_are_not_a_list_refuse(tmp_path: Path) -> None:
    """A source-anchor value that is not a list refuses."""
    path = _rewritten_scorecard(
        tmp_path,
        "    source_anchors:\n"
        "      - source_id: S37\n"
        '        section: "### 12.8 Visitors: level, municipal share and season"\n',
        "    source_anchors: 3\n",
        1,
    )
    with pytest.raises(MobilityRefusal) as caught:
        load_scorecard(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_empty_anchors_refuse(tmp_path: Path) -> None:
    """An empty source-anchor list refuses."""
    path = _rewritten_scorecard(
        tmp_path,
        "    source_anchors:\n"
        "      - source_id: S37\n"
        '        section: "### 12.8 Visitors: level, municipal share and season"\n',
        "    source_anchors: []\n",
        1,
    )
    with pytest.raises(MobilityRefusal) as caught:
        load_scorecard(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_anchor_item_that_is_not_an_object_refuses(tmp_path: Path) -> None:
    """A source-anchor item that is not an object refuses."""
    path = _rewritten_scorecard(
        tmp_path,
        "      - source_id: S37\n"
        '        section: "### 12.8 Visitors: level, municipal share and season"\n',
        "      - S37\n",
        1,
    )
    with pytest.raises(MobilityRefusal) as caught:
        load_scorecard(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_anchor_source_that_is_not_text_refuses(tmp_path: Path) -> None:
    """A source id that is not text refuses."""
    path = _rewritten_scorecard(tmp_path, "source_id: S37\n", "source_id: 37\n", 1)
    with pytest.raises(MobilityRefusal) as caught:
        load_scorecard(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_anchor_blank_source_refuses(tmp_path: Path) -> None:
    """A blank anchor source id refuses."""
    path = _rewritten_scorecard(tmp_path, "source_id: S37\n", 'source_id: ""\n', 1)
    with pytest.raises(MobilityRefusal) as caught:
        load_scorecard(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_anchor_blank_section_refuses(tmp_path: Path) -> None:
    """A blank anchor section refuses."""
    path = _rewritten_scorecard(
        tmp_path,
        'section: "### 12.8 Visitors: level, municipal share and season"\n',
        'section: ""\n',
        1,
    )
    with pytest.raises(MobilityRefusal) as caught:
        load_scorecard(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_bool_tolerance_refuses(tmp_path: Path) -> None:
    """A boolean tolerance refuses."""
    path = _rewritten_scorecard(tmp_path, 'tolerance: "1/50"\n', "tolerance: true\n", 1)
    with pytest.raises(MobilityRefusal) as caught:
        load_scorecard(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_float_tolerance_refuses(tmp_path: Path) -> None:
    """A float tolerance refuses."""
    path = _rewritten_scorecard(tmp_path, 'tolerance: "1/50"\n', "tolerance: 1.5\n", 1)
    with pytest.raises(MobilityRefusal) as caught:
        load_scorecard(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_unparseable_tolerance_refuses(tmp_path: Path) -> None:
    """A tolerance string that is not a rational refuses."""
    path = _rewritten_scorecard(tmp_path, 'tolerance: "1/50"\n', "tolerance: nope\n", 1)
    with pytest.raises(MobilityRefusal) as caught:
        load_scorecard(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_zero_year_total_refuses(tmp_path: Path) -> None:
    """A complete year whose months sum to zero refuses."""
    path = tmp_path / "manifest.yaml"
    write_manifest(path, years=(2031,))
    rows = tuple(
        _visit_row(
            "syn_hall", f"2031-{month:02d}", "museum_or_exhibition", "visitors", 0
        )
        for month in range(1, 13)
    )
    with pytest.raises(MobilityRefusal) as caught:
        month_shape(rows, chain_for(rows, MUSEUM_SOURCE), path)
    assert caught.value.reason == "missing_calibration"


def test_planted_unparseable_period_refuses(tmp_path: Path) -> None:
    """A monthly period that is not a year-month refuses."""
    path = tmp_path / "manifest.yaml"
    write_manifest(path, years=(2031,))
    row = _visit_row("syn_hall", "2031/01", "museum_or_exhibition", "visitors", 4)
    with pytest.raises(MobilityRefusal) as caught:
        month_shape((row,), chain_for((row,), MUSEUM_SOURCE), path)
    assert caught.value.reason == "missing_calibration"


def test_planted_non_integer_complete_year_refuses(tmp_path: Path) -> None:
    """A complete-year entry that is not an integer refuses."""
    path = tmp_path / "manifest.yaml"
    write_manifest(path, years=(2031, 2032))
    path.write_text(
        path.read_text(encoding="utf-8").replace(
            "complete_years: [2031, 2032]", 'complete_years: [2031, "2032"]'
        ),
        encoding="utf-8",
    )
    with pytest.raises(MobilityRefusal) as caught:
        read_complete_years(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_unknown_facility_type_refuses(tmp_path: Path) -> None:
    """A facility type outside the closed pair refuses."""
    rows = (_hotel("muni-north", "2024", "Inn", 1),)
    with pytest.raises(MobilityRefusal) as caught:
        _levels_of(tmp_path, rows, places_for())
    assert caught.value.reason == "unknown_enum"


def test_planted_negative_facility_count_refuses(tmp_path: Path) -> None:
    """A negative facility count refuses."""
    rows = (_hotel("muni-north", "2024", "Hotels", -1),)
    with pytest.raises(MobilityRefusal) as caught:
        _levels_of(tmp_path, rows, places_for())
    assert caught.value.reason == "negative_count"


def test_planted_place_cell_outside_the_frame_refuses(tmp_path: Path) -> None:
    """A place whose cell is not in its zone refuses."""
    places = (place("zone-beta", 201, "lodging", 1),)
    with pytest.raises(MobilityRefusal) as caught:
        _levels_of(tmp_path, hotel_rows(), places)
    assert caught.value.reason == "outside_frame"


def test_planted_hotel_municipality_without_places_refuses(tmp_path: Path) -> None:
    """A hotel municipality with no place rows refuses."""
    rows = (
        _hotel("muni-north", "2024", "Hotels", 2),
        _hotel("muni-south", "2024", "Hotels", 2),
    )
    places = (place("zone-beta", 203, "lodging", 1),)
    with pytest.raises(MobilityRefusal) as caught:
        _levels_of(tmp_path, rows, places)
    assert caught.value.reason == "missing_calibration"


def test_planted_occupancy_empty_basis_refuses(tmp_path: Path) -> None:
    """An occupancy chain with an empty basis refuses."""
    with pytest.raises(MobilityRefusal) as caught:
        _levels_of(tmp_path, hotel_rows(), places_for(), basis="")
    assert caught.value.reason == "missing_calibration"


def test_planted_occupancy_empty_digest_refuses(tmp_path: Path) -> None:
    """An occupancy chain with an empty digest refuses."""
    with pytest.raises(MobilityRefusal) as caught:
        _levels_of(tmp_path, hotel_rows(), places_for(), digest="")
    assert caught.value.reason == "missing_calibration"


def test_planted_occupancy_payload_that_is_not_an_object_refuses(
    tmp_path: Path,
) -> None:
    """An occupancy payload that is not an object refuses."""
    with pytest.raises(MobilityRefusal) as caught:
        _levels_of(tmp_path, hotel_rows(), places_for(), payload=b"[1]")
    assert caught.value.reason == "source_hash"


def test_planted_occupancy_value_that_is_not_text_refuses(tmp_path: Path) -> None:
    """An occupancy value that is not text refuses."""
    payload = json.dumps({"value": 1}, separators=(",", ":")).encode("utf-8")
    with pytest.raises(MobilityRefusal) as caught:
        _levels_of(tmp_path, hotel_rows(), places_for(), payload=payload)
    assert caught.value.reason == "missing_calibration"


def test_planted_occupancy_value_that_is_not_a_rational_refuses(tmp_path: Path) -> None:
    """An occupancy value that is not a rational refuses."""
    payload = json.dumps({"value": "nope"}, separators=(",", ":")).encode("utf-8")
    with pytest.raises(MobilityRefusal) as caught:
        _levels_of(tmp_path, hotel_rows(), places_for(), payload=payload)
    assert caught.value.reason == "missing_calibration"


def test_planted_room_status_other_than_assumed_refuses(tmp_path: Path) -> None:
    """A room entry whose status is not ASSUMED refuses."""
    path = tmp_path / "manifest.yaml"
    write_manifest(path, years=(2031,), room_status="ANCHORED")
    with pytest.raises(MobilityRefusal) as caught:
        read_room_guest(path, refused_keys=NARROWED)
    assert caught.value.reason == "missing_calibration"


def test_planted_non_positive_room_value_refuses(tmp_path: Path) -> None:
    """A room value that is not positive refuses."""
    path = tmp_path / "manifest.yaml"
    write_manifest(
        path,
        years=(2031,),
        rooms="0",
        room_range="0 to 3",
        room_sweep='["0", "1", "3"]',
    )
    with pytest.raises(MobilityRefusal) as caught:
        read_room_guest(path, refused_keys=NARROWED)
    assert caught.value.reason == "missing_calibration"


def test_planted_room_value_absent_from_the_sweep_refuses(tmp_path: Path) -> None:
    """A room value inside its range but absent from the sweep refuses."""
    path = tmp_path / "manifest.yaml"
    write_manifest(
        path,
        years=(2031,),
        rooms="2",
        room_range="1 to 3",
        room_sweep='["1", "3"]',
    )
    with pytest.raises(MobilityRefusal) as caught:
        read_room_guest(path, refused_keys=NARROWED)
    assert caught.value.reason == "missing_calibration"


def test_planted_missing_season_key_refuses(tmp_path: Path) -> None:
    """A daily map that omits a season refuses."""
    _ = tmp_path
    with pytest.raises(MobilityRefusal) as caught:
        simulated_month_shape(
            {"regular": Fraction(1), "summer": Fraction(1)},
            MANIFEST,
            load_scorecard(SCORECARD),
        )
    assert caught.value.reason == "missing_calibration"


def test_planted_negative_daily_level_refuses(tmp_path: Path) -> None:
    """A negative daily level refuses."""
    _ = tmp_path
    with pytest.raises(MobilityRefusal) as caught:
        simulated_month_shape(
            {"regular": Fraction(-1), "summer": Fraction(1), "ramadan": Fraction(1)},
            MANIFEST,
            load_scorecard(SCORECARD),
        )
    assert caught.value.reason == "invalid_factor"


def test_planted_simulated_year_zero_refuses() -> None:
    """Year zero refuses before a simulated month is counted."""
    with pytest.raises(MobilityRefusal) as caught:
        simulated_month_shape(
            {"regular": Fraction(1), "summer": Fraction(1), "ramadan": Fraction(1)},
            MANIFEST,
            _year_card(0),
        )
    assert caught.value.reason == "missing_calibration"


def test_planted_factor_year_zero_refuses() -> None:
    """Year zero refuses before a season factor is counted."""
    with pytest.raises(MobilityRefusal) as caught:
        season_factors(
            bound_month_shape((Fraction(1, 12),) * 12, MANIFEST),
            MANIFEST,
            _year_card(0),
        )
    assert caught.value.reason == "missing_calibration"


def test_planted_whole_year_summer_window_refuses(tmp_path: Path) -> None:
    """A summer window that covers every day refuses."""
    path = _window_manifest(tmp_path, "1 January", "31 December")
    with pytest.raises(MobilityRefusal) as caught:
        season_factors(
            bound_month_shape((Fraction(1, 12),) * 12, path),
            path,
            load_scorecard(SCORECARD),
        )
    assert caught.value.reason == "missing_calibration"


def test_planted_missing_summer_entry_refuses(tmp_path: Path) -> None:
    """A manifest without the summer end refuses."""
    path = tmp_path / "manifest.yaml"
    write_manifest(path, years=(2031,))
    text = path.read_text(encoding="utf-8").split("sched.summer_end:")[0]
    path.write_text(text, encoding="utf-8")
    with pytest.raises(MobilityRefusal) as caught:
        read_summer_window(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_summer_value_that_is_not_text_refuses(tmp_path: Path) -> None:
    """A summer clock that is not text refuses."""
    path = _window_manifest(tmp_path, "1 June", "ENDTOKEN")
    path.write_text(
        path.read_text(encoding="utf-8").replace('value: "ENDTOKEN"', "value: 15", 1),
        encoding="utf-8",
    )
    with pytest.raises(MobilityRefusal) as caught:
        read_summer_window(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_malformed_summer_value_refuses(tmp_path: Path) -> None:
    """A summer clock with the wrong number of words refuses."""
    path = _window_manifest(tmp_path, "1 June", "September")
    with pytest.raises(MobilityRefusal) as caught:
        read_summer_window(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_unknown_summer_month_refuses(tmp_path: Path) -> None:
    """An unknown month name refuses."""
    path = _window_manifest(tmp_path, "1 June", "1 Smarch")
    with pytest.raises(MobilityRefusal) as caught:
        read_summer_window(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_impossible_summer_day_refuses(tmp_path: Path) -> None:
    """A day that the month does not contain refuses."""
    path = _window_manifest(tmp_path, "1 June", "31 November")
    with pytest.raises(MobilityRefusal) as caught:
        read_summer_window(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_summer_start_after_end_refuses(tmp_path: Path) -> None:
    """A summer window that starts after it ends refuses."""
    path = _window_manifest(tmp_path, "15 September", "1 June")
    with pytest.raises(MobilityRefusal) as caught:
        read_summer_window(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_gap_of_the_wrong_length_refuses() -> None:
    """Eleven shares are not a month shape."""
    with pytest.raises(MobilityRefusal) as caught:
        seasonal_gap((Fraction(1),) * 11, (Fraction(1),) * 11, Fraction(0))
    assert caught.value.reason == "shape_not_partition"


def test_planted_negative_gap_share_refuses() -> None:
    """A negative monthly value refuses before the gap is taken."""
    public = (Fraction(-1),) + (Fraction(1),) * 11
    with pytest.raises(MobilityRefusal) as caught:
        seasonal_gap(public, (Fraction(1),) * 12, Fraction(0))
    assert caught.value.reason == "shape_not_partition"


def test_planted_zero_gap_total_refuses() -> None:
    """Twelve zeros refuse."""
    with pytest.raises(MobilityRefusal) as caught:
        seasonal_gap((Fraction(0),) * 12, (Fraction(1),) * 12, Fraction(0))
    assert caught.value.reason == "shape_not_partition"


def test_planted_twelve_shares_that_do_not_sum_to_one_refuse() -> None:
    """Twelve positive shares that do not sum to one refuse."""
    with pytest.raises(MobilityRefusal) as caught:
        season_factors(
            bound_month_shape((Fraction(1, 6),) * 12, MANIFEST),
            MANIFEST,
            load_scorecard(SCORECARD),
        )
    assert caught.value.reason == "shape_not_partition"


def test_planted_payload_that_is_not_a_list_refuses() -> None:
    """A digest-matched payload that is not a list refuses."""
    with pytest.raises(MobilityRefusal) as caught:
        admit_rows(_bytes_chain(b"1"))
    assert caught.value.reason == "source_hash"


def test_planted_payload_list_of_non_objects_refuses() -> None:
    """A digest-matched list of non-objects refuses."""
    with pytest.raises(MobilityRefusal) as caught:
        admit_rows(_bytes_chain(b"[1]"))
    assert caught.value.reason == "source_hash"


def test_planted_undecodable_payload_refuses() -> None:
    """Payload bytes that are not UTF-8 refuse."""
    with pytest.raises(MobilityRefusal) as caught:
        admit_rows(_bytes_chain(b"\xff"))
    assert caught.value.reason == "source_hash"


def test_planted_unparseable_payload_refuses() -> None:
    """Payload text that is not JSON refuses."""
    with pytest.raises(MobilityRefusal) as caught:
        admit_rows(_bytes_chain(b"{"))
    assert caught.value.reason == "source_hash"


def test_planted_empty_payload_basis_refuses() -> None:
    """An empty basis refuses before the payload is read."""
    chain = replace(chain_for(hotel_rows(), HOTEL_SOURCE), basis="")
    with pytest.raises(MobilityRefusal) as caught:
        admit_rows(chain)
    assert caught.value.reason == "missing_calibration"


def test_planted_empty_payload_digest_refuses() -> None:
    """An empty digest refuses before the payload is read."""
    chain = replace(chain_for(hotel_rows(), HOTEL_SOURCE), sha256="")
    with pytest.raises(MobilityRefusal) as caught:
        admit_rows(chain)
    assert caught.value.reason == "missing_calibration"


def test_planted_unmapped_centre_refuses() -> None:
    """A centre absent from the mapping refuses."""
    row = _visit_row("syn_other", "2024", "health_centre", "patient_visits", 4)
    with pytest.raises(MobilityRefusal) as caught:
        health_visits_by_zone((row,), chain_for((row,), HEALTH_SOURCE), _mapping())
    assert caught.value.reason == "unmapped_centre"


def test_planted_duplicate_centre_key_refuses() -> None:
    """A mapping that repeats a venue key refuses."""
    row = _visit_row(
        "venue:visits_phcc:1", "2024", "health_centre", "patient_visits", 4
    )
    duplicated = (_mapping()[0], dict(_mapping()[0]))
    with pytest.raises(MobilityRefusal) as caught:
        health_visits_by_zone((row,), chain_for((row,), HEALTH_SOURCE), duplicated)
    assert caught.value.reason == "missing_calibration"


def test_planted_empty_centre_venue_refuses() -> None:
    """A mapping row with an empty venue refuses."""
    row = _visit_row(
        "venue:visits_phcc:1", "2024", "health_centre", "patient_visits", 4
    )
    blank = (_mapping()[0], {**_mapping()[0], "venue_key": ""})
    with pytest.raises(MobilityRefusal) as caught:
        health_visits_by_zone((row,), chain_for((row,), HEALTH_SOURCE), blank)
    assert caught.value.reason == "unmapped_centre"


def test_planted_empty_centre_zone_refuses() -> None:
    """A mapping row with an empty zone refuses."""
    row = _visit_row(
        "venue:visits_phcc:1", "2024", "health_centre", "patient_visits", 4
    )
    blank = ({**_mapping()[0], "zone": ""},)
    with pytest.raises(MobilityRefusal) as caught:
        health_visits_by_zone((row,), chain_for((row,), HEALTH_SOURCE), blank)
    assert caught.value.reason == "unmapped_centre"


def test_planted_wrong_table_refuses() -> None:
    """A parse of another table refuses before a row is kept."""
    row = _visit_row("syn_hall", "2031-01", "museum_or_exhibition", "visitors", 4)
    parsed = FamilyParse("pub_other", (row,), (), "2031-01", "2031-01", ())
    with pytest.raises(MobilityRefusal) as caught:
        project_venue_visits(parsed, (_link("syn_hall"),))
    assert caught.value.reason == "wrong_series"


def test_planted_empty_projection_refuses() -> None:
    """A visit parse with no rows refuses."""
    parsed = FamilyParse("pub_venue_visits", (), (), "2031-01", "2031-01", ())
    with pytest.raises(MobilityRefusal) as caught:
        project_venue_visits(parsed, (_link("syn_hall"),))
    assert caught.value.reason == "missing_calibration"


def test_planted_non_season_factor_item_refuses(tmp_path: Path) -> None:
    """An item that is not a season factor refuses."""
    request = one_zone_request(tmp_path)
    with pytest.raises(MobilityRefusal) as caught:
        admit_inputs(
            replace(
                request,
                visitor_seasons=_rebound(
                    request.visitor_seasons, rows=("not-a-factor",)
                ),
            )
        )
    assert caught.value.reason == "person_row"


def test_planted_missing_appended_key_refuses(tmp_path: Path) -> None:
    """A manifest that drops one appended visitor key refuses."""
    path = tmp_path / "manifest.yaml"
    write_manifest(path, years=(2031,))
    path.write_text(
        path.read_text(encoding="utf-8").replace(
            "mob.hotel_occupancy:\n"
            "  status: ANCHORED\n"
            '  source_ids: ["S36"]\n'
            "  rule: typed input\n",
            "",
        ),
        encoding="utf-8",
    )
    with pytest.raises(MobilityRefusal) as caught:
        visitor_entry_keys(path)
    assert caught.value.reason == "missing_calibration"


def test_planted_non_scalar_canonical_value_refuses() -> None:
    """A nested value cannot enter the canonical payload."""
    row = {
        "venue_key": "syn_hall",
        "period": "2031-01",
        "indicator": "visitors",
        "value": Fraction(1),
    }
    with pytest.raises(MobilityRefusal) as caught:
        canonical_rows((row,))
    assert caught.value.reason == "missing_calibration"


def test_fix_repeated_presence_zone_refuses() -> None:
    """A presence zone that appears twice refuses."""
    health = _two_zone_health()
    presence = (
        ZonePresence("zone-alpha", "2024", Fraction(1)),
        ZonePresence("zone-beta", "2024", Fraction(2)),
        ZonePresence("zone-alpha", "2024", Fraction(9)),
    )
    with pytest.raises(MobilityRefusal) as caught:
        annual_crosscheck(health, presence, Fraction(0))
    assert caught.value.reason == "missing_calibration"


def test_fix_presence_value_must_be_a_non_negative_fraction() -> None:
    """A presence value that is not a non-negative fraction refuses."""
    health = _two_zone_health()
    paired = (
        ZonePresence("zone-alpha", "2024", Fraction(1)),
        ZonePresence("zone-beta", "2024", Fraction(2)),
    )
    with pytest.raises(MobilityRefusal) as whole:
        annual_crosscheck(
            health,
            (ZonePresence("zone-alpha", "2024", 1), paired[1]),
            Fraction(0),
        )
    assert whole.value.reason == "missing_calibration"
    with pytest.raises(MobilityRefusal) as negative:
        annual_crosscheck(
            health,
            (ZonePresence("zone-alpha", "2024", Fraction(-1)), paired[1]),
            Fraction(0),
        )
    assert negative.value.reason == "missing_calibration"


def test_fix_repeated_complete_year_refuses(tmp_path: Path) -> None:
    """A complete year listed twice refuses."""
    path = tmp_path / "manifest.yaml"
    write_manifest(path, years=(2031, 2031, 2032))
    with pytest.raises(MobilityRefusal) as caught:
        read_complete_years(path)
    assert caught.value.reason == "missing_calibration"


def test_fix_non_positive_complete_year_refuses(tmp_path: Path) -> None:
    """A complete year that is not positive refuses."""
    path = tmp_path / "manifest.yaml"
    write_manifest(path, years=(0, 2032))
    with pytest.raises(MobilityRefusal) as caught:
        read_complete_years(path)
    assert caught.value.reason == "missing_calibration"


def test_fix_hotel_rows_refuse_a_broken_lineage(tmp_path: Path) -> None:
    """Differing lineage, a bad year and a duplicate facility row refuse."""
    from eii_custodian.mobility.visitors import project_hotels

    mixed = (
        _hotel("muni-north", "2024", "Hotels", 1),
        _hotel("muni-north", "2024", "Hotel Apartments", 1),
    )
    mixed[1]["sha256"] = "cd" * 32
    with pytest.raises(MobilityRefusal) as hashes:
        project_hotels(mixed)
    assert hashes.value.reason == "source_hash"
    blank = replace(chain_for(hotel_rows(), HOTEL_SOURCE), publisher="")
    with pytest.raises(MobilityRefusal) as publisher:
        _levels_with(tmp_path, blank, places_for())
    assert publisher.value.reason == "missing_calibration"
    dated = hotel_rows()
    shifted = tuple(
        {**row, "retrieved_utc": "2020-01-01T00:00:00Z"}
        if row["facility_count"] == 6
        else row
        for row in dated
    )
    with pytest.raises(MobilityRefusal) as retrieval:
        project_hotels(shifted)
    assert retrieval.value.reason == "source_hash"
    monthly = (_hotel("muni-north", "2024-06", "Hotels", 1),)
    with pytest.raises(MobilityRefusal) as period:
        project_hotels(monthly)
    assert period.value.reason == "missing_calibration"
    duplicate = (
        _hotel("muni-north", "2024", "Hotels", 1),
        _hotel("muni-north", "2024", "Hotels", 2),
    )
    with pytest.raises(MobilityRefusal) as repeated:
        project_hotels(duplicate)
    assert repeated.value.reason == "missing_calibration"


def test_fix_empty_chain_licence_or_retrieval_refuses(tmp_path: Path) -> None:
    """An empty licence or retrieval date on the hotel chain refuses."""
    hotels = chain_for(hotel_rows(), HOTEL_SOURCE)
    with pytest.raises(MobilityRefusal) as licence:
        _levels_with(tmp_path, replace(hotels, licence=""), places_for())
    assert licence.value.reason == "missing_calibration"
    with pytest.raises(MobilityRefusal) as dated:
        _levels_with(tmp_path, replace(hotels, retrieval_date=""), places_for())
    assert dated.value.reason == "missing_calibration"


def test_fix_decimal_and_bool_tolerances_refuse() -> None:
    """A tolerance that is not an exact fraction refuses."""
    health = _two_zone_health()
    presence = (
        ZonePresence("zone-alpha", "2024", Fraction(1)),
        ZonePresence("zone-beta", "2024", Fraction(2)),
    )
    shares = (Fraction(1, 12),) * 12
    with pytest.raises(MobilityRefusal) as infinite:
        annual_crosscheck(health, presence, Decimal("-Infinity"))
    assert infinite.value.reason == "missing_calibration"
    with pytest.raises(MobilityRefusal) as nan:
        annual_crosscheck(health, presence, Decimal("NaN"))
    assert nan.value.reason == "missing_calibration"
    with pytest.raises(MobilityRefusal) as flag:
        seasonal_gap(shares, shares, True)
    assert flag.value.reason == "missing_calibration"


def test_fix_f19_year_is_read_from_the_scorecard(tmp_path: Path) -> None:
    """The season factors use the year on the F19 row."""
    shares = (Fraction(1, 12),) * 12
    early = tmp_path / "early.yaml"
    late = tmp_path / "late.yaml"
    write_scorecard(early, f19="1/50", x1="1/5")
    write_scorecard(late, f19="1/50", x1="1/5")
    early.write_text(
        early.read_text(encoding="utf-8").replace("year: 2025", "year: 2024"),
        encoding="utf-8",
    )
    first = season_factors(
        bound_month_shape(shares, MANIFEST), MANIFEST, load_scorecard(early)
    )
    second = season_factors(
        bound_month_shape(shares, MANIFEST), MANIFEST, load_scorecard(late)
    )
    assert first.summer != second.summer


def test_fix_a_missing_f19_year_refuses_the_factor_check() -> None:
    """A scorecard whose F19 row has no year refuses."""
    row = ScorecardRow(
        "F19",
        "largest monthly difference",
        "calibration_fit",
        (("S37", "section"),),
        None,
        "",
        None,
        "calibration fit, not a hold-out",
    )
    with pytest.raises(MobilityRefusal) as caught:
        season_factors(
            bound_month_shape((Fraction(1, 12),) * 12, MANIFEST),
            MANIFEST,
            Scorecard((row,), ()),
        )
    assert caught.value.reason == "missing_calibration"


def test_fix_report_target_is_the_scorecard_target() -> None:
    """The report target is the scorecard target, and the count row has no outcome."""
    gap = seasonal_gap((Fraction(1, 12),) * 12, (Fraction(1, 12),) * 12, Fraction(0))
    card = load_scorecard(SCORECARD)
    report = calibration_report(card, f19=gap, f20=None, fallback_count=1, x1=None)
    assert report.calibration[0].target == "largest monthly difference"
    assert report.calibration[0].classification == "calibration fit, not a hold-out"
    assert report.calibration[1].target == scorecard_row(card, "F20").target
    assert report.calibration[2].passed is None
    assert report.cross_check[0].target == "Spearman rank correlation"
    anchors = scorecard_row(card, "F19").source_anchors
    assert all(source != "F19" for source, _section in anchors)
    assert any(
        source == "" and "fidelity report" in section for source, section in anchors
    )


def test_fix_season_factor_must_be_a_finite_decimal(tmp_path: Path) -> None:
    """A factor that is not a finite decimal refuses."""
    request = one_zone_request(tmp_path)
    samples = (1.5, True, Decimal("Infinity"), Decimal("NaN"), 2)
    for sample in samples:
        seasons = (
            SeasonFactor("regular", sample),
            SeasonFactor("summer", Decimal(1)),
            SeasonFactor("ramadan", Decimal(1)),
        )
        with pytest.raises(MobilityRefusal) as caught:
            admit_inputs(
                replace(
                    request,
                    visitor_seasons=_rebound(request.visitor_seasons, rows=seasons),
                )
            )
        assert caught.value.reason == "invalid_factor"


def test_fix_negative_monthly_counts_refuse(tmp_path: Path) -> None:
    """A negative museum count and a negative patient count refuse."""
    path = tmp_path / "manifest.yaml"
    write_manifest(path, years=(2031,))
    rows = tuple(
        _visit_row(
            "syn_hall",
            f"2031-{month:02d}",
            "museum_or_exhibition",
            "visitors",
            -1 if month == 1 else 1,
        )
        for month in range(1, 13)
    )
    with pytest.raises(MobilityRefusal) as museum:
        month_shape(rows, chain_for(rows, MUSEUM_SOURCE), path)
    assert museum.value.reason == "negative_count"
    centre = _visit_row(
        "venue:visits_phcc:1", "2024", "health_centre", "patient_visits", -1
    )
    with pytest.raises(MobilityRefusal) as health:
        health_visits_by_zone(
            (centre,), chain_for((centre,), HEALTH_SOURCE), _mapping()
        )
    assert health.value.reason == "negative_count"


def test_fix_duplicate_place_kind_refuses(tmp_path: Path) -> None:
    """A repeated zone, cell and kind refuses."""
    places = (*places_for(), place("zone-east", 205, "retail", 2))
    with pytest.raises(MobilityRefusal) as caught:
        _levels_of(tmp_path, hotel_rows(), places)
    assert caught.value.reason == "missing_calibration"


def test_fix_two_kinds_in_one_fallback_cell_make_one_weight(tmp_path: Path) -> None:
    """Two kinds in one fallback cell make one weight and one visitor entry."""
    places = (*places_for(), place("zone-east", 205, "school", 2))
    levels = _levels_of(tmp_path, hotel_rows(), places)
    weights = [row for row in levels.cell_weights if row.cell == 205]
    visitors = [item for item in levels.cell_visitors if item[1] == 205]
    assert len(weights) == 1
    assert weights[0].weight == Decimal(3)
    assert len(visitors) == 1


def test_fix_a_zone_key_equal_to_a_venue_key_refuses(tmp_path: Path) -> None:
    """A simulated zone figure on a projected venue key refuses."""
    with pytest.raises(MobilityRefusal) as caught:
        visitor_levels(
            chain_for(hotel_rows(), HOTEL_SOURCE),
            occupancy_chain("1/3"),
            _manifest(tmp_path),
            frame_for(),
            places_for(),
            refused_keys=NARROWED,
            venue_keys=frozenset({"zone-alpha"}),
        )
    assert caught.value.reason == "named_place"


def test_fix_positional_narrowing_is_found(tmp_path: Path) -> None:
    """A positional refused-set argument is found."""
    planted = tmp_path / "plant.py"
    planted.write_text("_read_room_guest(path, frozenset(), None)\n", encoding="utf-8")
    assert _guard_calls(tmp_path) == ("_read_room_guest(path, frozenset(), None)",)


def test_fix_unpacked_narrowing_is_found(tmp_path: Path) -> None:
    """An unpacked argument list is found."""
    planted = tmp_path / "plant.py"
    planted.write_text("load_split_rule(path, **opts)\n", encoding="utf-8")
    assert _guard_calls(tmp_path) == ("load_split_rule(path, **opts)",)


def test_fix_decimal_context_does_not_change_the_factors() -> None:
    """Precision 5 on the caller leaves the factors and the coefficient unchanged."""
    shares = (Fraction(1, 12),) * 12
    plain = season_factors(
        bound_month_shape(shares, MANIFEST), MANIFEST, load_scorecard(SCORECARD)
    )
    health = HealthZones(
        "2024",
        (
            ("zone-alpha", Fraction(1)),
            ("zone-beta", Fraction(2)),
            ("zone-gamma", Fraction(4)),
        ),
        ("ab",),
    )
    presence = (
        ZonePresence("zone-alpha", "2024", Fraction(1)),
        ZonePresence("zone-beta", "2024", Fraction(3)),
        ZonePresence("zone-gamma", "2024", Fraction(2)),
    )
    coefficient = annual_crosscheck(health, presence, Fraction(0)).coefficient
    with localcontext() as ctx:
        ctx.prec = 5
        narrowed = season_factors(
            bound_month_shape(shares, MANIFEST), MANIFEST, load_scorecard(SCORECARD)
        )
        again = annual_crosscheck(health, presence, Fraction(0)).coefficient
    assert narrowed.decimal_factors == plain.decimal_factors
    assert again == coefficient
    assert fraction_to_decimal(Fraction(1, 3)) == Decimal(1) / Decimal(3)


def test_fix_duplicate_projection_key_refuses() -> None:
    """Two projected rows with one sort key refuse."""
    row = _visit_row("syn_hall", "2031-01", "museum_or_exhibition", "visitors", 4)
    other = _visit_row("syn_hall", "2031-01", "museum_or_exhibition", "visitors", 9)
    parsed = FamilyParse("pub_venue_visits", (row, other), (), "2031-01", "2031-01", ())
    with pytest.raises(MobilityRefusal) as caught:
        project_venue_visits(parsed, (_link("syn_hall"),))
    assert caught.value.reason == "missing_calibration"


def test_fix_simulated_month_shares_are_not_figures() -> None:
    """The simulated month shares have no subject and are the F19 result."""
    daily = {season: Fraction(4) for season in ("regular", "summer", "ramadan")}
    shape = simulated_month_shape(daily, MANIFEST, load_scorecard(SCORECARD))
    assert shape.figures == ()
    assert shape.provenance == "Simulated"
    assert shape.evidence == "observed"
    source = (
        Path(__file__).resolve().parents[1]
        / "src"
        / "eii_custodian"
        / "mobility"
        / "visitors.py"
    ).read_text(encoding="utf-8")
    assert "visitor-season" not in source
    gap = seasonal_gap(shape.shares, shape.shares, Fraction(0))
    assert gap.simulated_shares == shape.shares
    assert gap.simulated_provenance == "Simulated"
    assert gap.simulated_evidence == "observed"


NAME_FIELDS = frozenset({"name", "name_en", "name_ar", "region", "place_id"})


def _manifest(path: Path) -> Path:
    folder = path if path.is_dir() else path.parent
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "manifest.yaml"
    write_manifest(target, years=(2031, 2032))
    return target


def _build_manifest(path: Path) -> Path:
    folder = path if path.is_dir() else path.parent
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "manifest.yaml"
    write_build_manifest(target, years=(2031, 2032))
    return target


def _levels(path: Path):
    return visitor_levels(
        chain_for(hotel_rows(), HOTEL_SOURCE),
        occupancy_chain("1/3"),
        _manifest(path),
        frame_for(),
        places_for(),
        refused_keys=NARROWED,
        venue_keys=frozenset(),
    )


def _levels_of(
    path: Path,
    rows: tuple[dict[str, object], ...],
    places: tuple[dict[str, object], ...],
    *,
    payload: bytes | None = None,
    basis: str = "fixture",
    digest: str | None = None,
):
    """Hotel levels for one planted occupancy or hotel input."""
    if payload is None:
        occupied = occupancy_chain("1/3")
    else:
        occupied = _bytes_chain(payload, source_id="S36")
    if basis != "fixture" or digest is not None:
        occupied = replace(
            occupied,
            basis=basis,
            sha256=occupied.sha256 if digest is None else digest,
        )
    return visitor_levels(
        chain_for(rows, HOTEL_SOURCE),
        occupied,
        _manifest(path),
        frame_for(),
        places,
        refused_keys=NARROWED,
        venue_keys=frozenset(),
    )


def _levels_with(
    path: Path, hotels: SourceChain, places: tuple[dict[str, object], ...]
):
    """Hotel levels for one caller-built chain."""
    return visitor_levels(
        hotels,
        occupancy_chain("1/3"),
        _manifest(path),
        frame_for(),
        places,
        refused_keys=NARROWED,
        venue_keys=frozenset(),
    )


def _bytes_chain(payload: bytes, source_id: str = "invented") -> SourceChain:
    """A chain whose digest is the digest of these exact bytes."""
    return SourceChain(
        publisher="Fixture Publisher",
        dataset=source_id,
        licence="fixture",
        retrieval_date="2026-01-15T00:00:00Z",
        sha256=hashlib.sha256(payload).hexdigest(),
        basis="fixture",
        payload=payload,
        source_id=source_id,
    )


def _two_zone_health() -> HealthZones:
    """Two centre zones with unequal patient totals."""
    return HealthZones(
        "2024",
        (("zone-alpha", Fraction(1)), ("zone-beta", Fraction(4))),
        ("ab",),
    )


def _rewritten_scorecard(folder: Path, old: str, new: str, count: int) -> Path:
    """A stand-in scorecard with one planted break."""
    path = folder / "card.yaml"
    write_scorecard(path, f19="1/50", x1="1/5")
    path.write_text(
        path.read_text(encoding="utf-8").replace(old, new, count), encoding="utf-8"
    )
    return path


def _window_manifest(folder: Path, start: str, end: str) -> Path:
    """A stand-in manifest with one invented summer window."""
    path = folder / "manifest.yaml"
    write_manifest(path, years=(2031,), summer_end="ENDTOKEN")
    text = path.read_text(encoding="utf-8")
    text = text.replace('value: "1 June"', f'value: "{start}"', 1)
    text = text.replace('value: "ENDTOKEN"', f'value: "{end}"', 1)
    path.write_text(text, encoding="utf-8")
    return path


def _hotel(code: str, period: str, facility: str, count: int) -> dict[str, object]:
    row: dict[str, object] = {
        "municipality_code": code,
        "period": period,
        "facility_type": facility,
        "facility_count": count,
    }
    row.update(lineage(HOTEL_SOURCE))
    return row


def _museum(folder: Path, museum: str = "SYN Hall"):
    rows = museum_raw()
    if museum != "SYN Hall":
        rows = [
            {**row, "museum": museum} if row["museum"] == "SYN Hall" else row
            for row in rows
        ]
    return (
        parse_museum(
            _entry("visits_museum"),
            rows,
            RECEIPT,
            _field_map(),
            {"venues": _venues(folder, museum_links())},
        ),
        _venues(folder, museum_links()),
    )


def _health(folder: Path):
    return (
        parse_health_centres(
            _entry("visits_phcc"),
            health_raw(),
            RECEIPT,
            _field_map(),
            {"venues": _venues(folder, health_links())},
        ),
        _venues(folder, health_links()),
    )


def _venues(folder: Path, rows: str):
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / "venue_crosswalk.csv"
    target.write_text(
        "source_key,published_name,venue_key,place_id,reviewer_role,reviewed_on\n"
        + rows,
        encoding="utf-8",
    )
    return load_venue_crosswalk(target)


def _entry(source_id: str):
    return next(entry for entry in load_registry() if entry.source_id == source_id)


def _field_map() -> dict[str, object]:
    loaded = yaml.safe_load(
        (REVIEW / "additions_property_venues.yaml").read_text(encoding="utf-8")
    )
    assert isinstance(loaded, dict)
    return loaded


def _link(venue: str) -> dict[str, str]:
    return {
        "source_key": MUSEUM_SOURCE,
        "published_name": "SYN Hall",
        "venue_key": venue,
        "place_id": "",
        "reviewer_role": "reviewer",
        "reviewed_on": "2026-01-02",
    }


def _mapping() -> tuple[dict[str, str], ...]:
    return (
        {
            "venue_key": "venue:visits_phcc:1",
            "zone": "zone-alpha",
            "reviewer_role": "reviewer",
            "reviewed_on": "2026-01-02",
        },
        {
            "venue_key": "venue:visits_phcc:2",
            "zone": "zone-beta",
            "reviewer_role": "reviewer",
            "reviewed_on": "2026-01-02",
        },
        {
            "venue_key": "venue:visits_phcc:3",
            "zone": "zone-gamma",
            "reviewer_role": "reviewer",
            "reviewed_on": "2026-01-02",
        },
    )


def _visit_row(
    venue: str,
    period: str,
    kind: str,
    indicator: str,
    value: int,
    digest: str = "ab" * 32,
) -> dict[str, object]:
    row: dict[str, object] = {
        "venue_key": venue,
        "venue_kind": kind,
        "period": period,
        "indicator": indicator,
        "value": value,
    }
    source = MUSEUM_SOURCE if kind == "museum_or_exhibition" else HEALTH_SOURCE
    row.update(lineage(source, digest))
    return row


def _rechain(rows: tuple[dict[str, object], ...], source_id: str) -> SourceChain:
    return chain_for(rows, source_id)


def _f19_year() -> int:
    year = scorecard_row(load_scorecard(SCORECARD), "F19").year
    assert year is not None
    return year


def _year_card(year: int | None) -> Scorecard:
    """A scorecard whose only used field is the F19 year."""
    return Scorecard(
        (
            ScorecardRow(
                "F19",
                "largest monthly difference",
                "calibration_fit",
                (("S37", "section"),),
                Fraction(0),
                "",
                year,
                "calibration fit, not a hold-out",
            ),
        ),
        (),
    )


_UNSET = object()


def _rebound(
    bound: BoundSeasons,
    *,
    rows: tuple[object, ...] | None = None,
    shares: tuple[Fraction, ...] | None = None,
    digests: tuple[str, ...] | None = None,
    year: int | object | None = _UNSET,
    payload: bytes | None = None,
) -> BoundSeasons:
    """The explicit corruption path: one member of a resolved binding changed."""
    return BoundSeasons(
        cast("tuple[SeasonFactor, ...]", bound if rows is None else rows),
        bound.shares if shares is None else shares,
        bound.digests if digests is None else digests,
        cast("int | None", bound.year if year is _UNSET else year),
        bound.payload if payload is None else payload,
    )


def _visitor_people(result: CubeResult, day: str, season: str, slot: int) -> Decimal:
    return sum(
        (
            row.people
            for row in result.half_hours
            if row.activity == "visitor"
            and row.day_type == day
            and row.season == season
            and row.slot == slot
        ),
        Decimal(0),
    )


def _cell_people(
    result: CubeResult, day: str, season: str, slot: int, activity: str, cell: int
) -> Decimal:
    return sum(
        (
            row.people
            for row in result.half_hours
            if row.activity == activity
            and row.day_type == day
            and row.season == season
            and row.slot == slot
            and row.cell == cell
        ),
        Decimal(0),
    )


def _activity_rows(result: CubeResult, activity: str) -> tuple[object, ...]:
    return tuple(
        row
        for row in result.half_hours
        if row.activity == activity and row.day_type == "weekday"
    )


def _segment_rows(result: CubeResult, segment: str) -> tuple[object, ...]:
    return tuple(row for row in result.presence if row.segment == segment)


def _remaining(request: PresenceRequest) -> Decimal:
    """Home-only counterfactual at slot 12, excluding free-time placement.

    A is first by zone and visitors last by activity. A gets the floor
    of its share in whole steps. Visitors get what remains after both
    resident groups have taken the floor of their shares.
    """
    regular = next(
        row.factor for row in request.visitor_seasons if row.season == "regular"
    )
    beta = request.calibration.discretionary_beta
    numbers = request.events["national_day"]
    minutes = {
        (cost.origin_zone, cost.destination_zone): cost.minutes
        for cost in request.costs
    }
    zone_of = {cell.cell: cell.zone for cell in request.frame}
    event_zone = zone_of[CELL_B]
    visitors = {row.zone: row.visitors * regular for row in request.stocks}
    audience = {
        row.zone: row.family_not_working + row.family_student + visitors[row.zone]
        for row in request.stocks
    }
    weights = {
        zone: Fraction(people) * Fraction((-beta * minutes[(zone, event_zone)]).exp())
        for zone, people in audience.items()
    }
    steps = 10**12
    draw = math.floor(
        Fraction(numbers.attendance) * steps * weights[ZONE_A] / sum(weights.values())
    )
    origin = next(row for row in request.stocks if row.zone == ZONE_A)
    residents = sum(
        math.floor(draw * Fraction(count) / Fraction(audience[ZONE_A]))
        for count in (origin.family_not_working, origin.family_student)
    )
    return visitors[ZONE_A] - Decimal(draw - residents) / steps


def _remaining_unscaled(request: PresenceRequest) -> Decimal:
    """The same count when the regular visitor season factor does not scale."""
    return _remaining(replace(request, visitor_seasons=bound_seasons()))


def _mean_factors(
    shares: tuple[Fraction, ...], year: int, september_end: int
) -> tuple[Fraction, Fraction]:
    days = 366 if calendar.isleap(year) else 365
    summer = Fraction(0)
    regular = Fraction(0)
    summer_days = 0
    regular_days = 0
    for month in range(1, 13):
        length = calendar.monthrange(year, month)[1]
        daily = Fraction(days) * shares[month - 1] / length
        for day in range(1, length + 1):
            in_summer = (6, 1) <= (month, day) <= (9, september_end)
            if in_summer:
                summer += daily
                summer_days += 1
            else:
                regular += daily
                regular_days += 1
    return regular / regular_days, summer / summer_days


def _season_days(year: int, september_end: int) -> int:
    return sum(
        1
        for month in range(1, 13)
        for day in range(1, calendar.monthrange(year, month)[1] + 1)
        if (6, 1) <= (month, day) <= (9, september_end)
    )


_GUARDED_CALLS = {
    "load_split_rule": 1,
    "read_room_guest": 1,
    "visitor_levels": 5,
    "visitor_levels_from_places": 7,
    "visitor_levels_from_rows": 7,
    "movement_request": 0,
    "_read_room_guest": 1,
    "_document_after_guard": 1,
}
_GUARD_KEYWORDS = frozenset({"refused_keys", "blocked"})
_FORWARD_PAIRS = frozenset(
    {
        ("visitor_levels_from_places", "visitor_levels_from_rows"),
        ("movement_request", "visitor_levels_from_rows"),
        ("visitor_levels_from_rows", "visitor_levels"),
    }
)


def _guard_calls(root: Path) -> tuple[str, ...]:
    """Calls that pass the refused set by position, keyword or unpacking."""
    found: list[str] = []
    for path in sorted(root.rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        tree = ast.parse(source)
        _scan_guards(tree, set(), source, found)
    return tuple(found)


def _scan_guards(
    node: ast.AST,
    params: set[str],
    source: str,
    found: list[str],
    forwarding: str = "",
) -> None:
    current = params
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        current = {
            arg.arg
            for arg in (
                *node.args.posonlyargs,
                *node.args.args,
                *node.args.kwonlyargs,
            )
        }
        forwarding = (
            node.name
            if (
                any(
                    arg.arg == "refused_keys"
                    and isinstance(default, ast.Name)
                    and default.id == "S1_UNWRITTEN"
                    for arg, default in zip(
                        node.args.kwonlyargs, node.args.kw_defaults, strict=True
                    )
                )
                and _bindings(node, "refused_keys") == 1
            )
            else ""
        )
    if isinstance(node, ast.Call) and _call_narrows(node, current, forwarding):
        segment = ast.get_source_segment(source, node)
        if segment is not None:
            found.append(" ".join(segment.split()))
    for child in ast.iter_child_nodes(node):
        _scan_guards(child, current, source, found, forwarding)


def _bindings(node: ast.AST, name: str) -> int:
    """Every place inside a function that binds the name, its own parameter included.

    A lambda, an except, an import, a match and a nested definition bind a
    name without a stored `ast.Name`.
    """
    count = 0
    for child in ast.walk(node):
        if isinstance(child, ast.arg):
            count += child.arg == name
        elif isinstance(child, ast.Name):
            count += child.id == name and not isinstance(child.ctx, ast.Load)
        elif isinstance(child, ast.alias):
            count += (child.asname or child.name.split(".")[0]) == name
        elif isinstance(child, ast.Global | ast.Nonlocal):
            count += name in child.names
        else:
            count += name in (
                getattr(child, "name", None),
                getattr(child, "rest", None),
            )
    return count


def _call_narrows(node: ast.Call, params: set[str], forwarding: str = "") -> bool:
    name = node.func.id if isinstance(node.func, ast.Name) else ""
    if isinstance(node.func, ast.Attribute):
        name = node.func.attr
    limit = _GUARDED_CALLS.get(name)
    if limit is None:
        return False
    for keyword in node.keywords:
        if keyword.arg is None:
            return True
        if keyword.arg in _GUARD_KEYWORDS:
            if (
                (forwarding, name) in _FORWARD_PAIRS
                and keyword.arg == "refused_keys"
                and isinstance(keyword.value, ast.Name)
                and keyword.value.id == "refused_keys"
            ):
                continue
            return True
    if len(node.args) <= limit:
        return False
    extra = node.args[limit]
    return not (isinstance(extra, ast.Name) and extra.id in params)


def _banned() -> tuple[str, ...]:
    return ("valid" + "ated", "accu" + "rate", "meas" + "ured", "real" + "istic")


def _canonical(folder: Path) -> bytes:
    manifest = _manifest(folder)
    projected = project_venue_visits(*_museum(folder / "museum"))
    shape = month_shape(projected.rows, projected.chain, manifest)
    factors = season_factors(shape, manifest, load_scorecard(SCORECARD))
    levels = _levels(folder / "levels")
    zones = health_visits_by_zone(*_health_projection(folder / "health"))
    text = "\n".join(
        (
            str(shape.shares),
            str((factors.regular, factors.summer, factors.ramadan)),
            str(levels.cell_visitors),
            str(levels.fallback_codes),
            str(zones.totals),
        )
    )
    return text.encode("utf-8")


def _health_projection(folder: Path):
    projected = project_venue_visits(*_health(folder))
    return projected.rows, projected.chain, _mapping()
