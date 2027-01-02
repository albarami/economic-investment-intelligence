"""One raw invented file drives the lodging and the trip attraction together."""

import hashlib
import json
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from custodian.tests import join_places as handoff
from custodian.tests.test_mobility_place_groups import encode, rows
from custodian.tests.test_mobility_world_request import (
    CELL_A,
    MUNICIPALITY,
    ZONE_A,
    ZONE_B,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.mobility.cell_weights import cell_pull
from eii_custodian.mobility.models import CategoryWeight, MobilityRefusal
from eii_custodian.mobility.place_counts import count_places, read_places


def staged_keys(path):
    return tuple(json.loads(line)["place_id"] for line in path.read_text().splitlines())


def test_whole_crossing_counts_same_rows_and_hand_worked_weights(tmp_path, monkeypatch):
    """R1-R5: four raw = three kept + one missing; one read feeds both users."""
    raw, built, staged = handoff.crossing(tmp_path)
    assert len(raw) == 4  # hotel + shop + museum + missing = 4 places.
    assert built.excluded == {"category_missing": 1}
    assert len(built.places) == 3  # hotel + shop + museum = 3 places.
    assert len(raw) == len(built.places) + built.excluded["category_missing"]
    keys = staged_keys(staged)
    assert keys == ("SYN-hotel", "SYN-museum", "SYN-shop")
    seen = handoff.observe(monkeypatch, staged)
    selected = handoff.groups()
    result = handoff.request(tmp_path, staged, selected)
    assert len(seen.reads) == 1
    assert len(seen.visitors) == len(seen.attraction) == 1
    assert seen.visitors[0] is seen.attraction[0]
    assert tuple(row.place_id for row in seen.visitors[0]) == keys
    assert tuple(row.place_id for row in seen.attraction[0]) == keys
    assert result.pull.places_unlisted == result.pull.places_without_group == 0
    # 3 facilities * 1 room/facility * occupancy 1 * 1 guest/room = 3 visitors.
    # One lodging in square A and none in B: all 3 visitors stand at the hotel.
    assert result.visitors.cell_visitors == ((ZONE_A, handoff.CELLS[0], Fraction(3)),)
    assert {s.zone: s.visitors for s in result.request.stocks} == {
        ZONE_A: Decimal(3),
        ZONE_B: Decimal(0),
    }
    lodging = tuple(r for r in result.request.cell_weights if r.kind == "lodging")
    assert [(r.cell, r.weight) for r in lodging] == [(handoff.CELLS[0], Decimal(1))]
    # Square A: 1 hotel * other 1.5 + 1 shop * retail 5 = attraction 6.5.
    # Square B: 1 museum * culture 5.5 = attraction 5.5. These are not people.
    assert result.request.calibration.attraction == tuple(
        sorted(
            (
                CategoryWeight(handoff.CELLS[0], "other", Decimal("1.5")),
                CategoryWeight(handoff.CELLS[0], "retail", Decimal("5")),
                CategoryWeight(handoff.CELLS[1], "culture", Decimal("5.5")),
            ),
            key=lambda row: (row.cell, row.category),
        )
    )
    assert result.pull.attraction is result.request.calibration.attraction
    assert {
        cell: sum(r.weight for r in result.pull.attraction if r.cell == cell)
        for cell in handoff.CELLS
    } == {handoff.CELLS[0]: Decimal("6.5"), handoff.CELLS[1]: Decimal("5.5")}
    assert result.pull.mapping_sha256 == selected.categories.sha256


def test_staging_does_not_repair_the_fourth_category(tmp_path):
    raw, built, staged = handoff.crossing(tmp_path)
    assert raw[-1].place_id == handoff.MISSING
    assert raw[-1].category == ""
    assert built.excluded == {"category_missing": 1}
    keys = staged_keys(staged)
    assert len(keys) == 3  # four raw minus one category_missing = three staged.
    assert len(raw) == len(keys) + 1
    assert handoff.MISSING not in keys
    assert keys == tuple(place.place_id for place in built.places)


@pytest.mark.parametrize("variant", ("null", "absent", "blank"))
def test_reader_refuses_category_variants(tmp_path, variant):
    _, _, staged = handoff.crossing(tmp_path)
    changed = handoff.changed_category(staged, variant)
    # Preserve the distinct malformed inputs; null must actually reach the reader.
    if variant == "absent":
        assert "category" not in changed
    else:
        assert changed["category"] == {"null": None, "blank": ""}[variant]
    with pytest.raises(MobilityRefusal, match=r"^input_shape$"):
        read_places(staged)


def test_unreviewed_category_refuses_visitors_and_is_counted_by_attraction(tmp_path):
    raw = handoff.raw_places()
    raw[1]["basic_category"] = "SYN_unreviewed_category"
    _, built, staged = handoff.crossing(tmp_path, raw)
    assert len(built.places) == 3  # a valid spelling is kept, not silently erased.
    with pytest.raises(MobilityRefusal, match=r"^unknown_enum$"):
        handoff.request(tmp_path, staged)
    places = read_places(staged)
    selected = handoff.groups()
    # The independent attraction consumer admits an unlisted category, counted.
    # Reuse the request's valid frame, homes, jobs and manifest from its control.
    control_dir = tmp_path / "SYN-control"
    control_dir.mkdir()
    _, _, control = handoff.crossing(control_dir)
    result = handoff.request(control_dir, control)
    pull = cell_pull(
        frame=result.request.frame,
        stocks=result.request.stocks,
        homes=tuple(
            replace(r, cell=c)
            for r, c in zip(handoff.HOMES, handoff.CELLS, strict=True)
        ),
        jobs=tuple(
            replace(r, cell=c) for r, c in zip(handoff.JOBS, handoff.CELLS, strict=True)
        ),
        jobs_without_cell=0,
        places=places,
        mapping=selected.categories,
        manifest=result.request.manifest_path,
        sweep_points={},
    )
    assert pull.places_unlisted == 1  # the shop alone is not reviewed.
    assert pull.places_without_group == 0
    assert CategoryWeight(handoff.CELLS[0], "other", Decimal("3")) in pull.attraction
    # 1 hotel + 1 unlisted shop, each * other 1.5 = 3 attraction units.


def test_both_users_receive_the_staged_keys_not_another_same_length_list(
    tmp_path, monkeypatch
):
    _, _, staged = handoff.crossing(tmp_path)
    keys = staged_keys(staged)
    seen = handoff.observe(monkeypatch, staged)
    handoff.request(tmp_path, staged)
    assert len(seen.visitors[0]) == len(seen.attraction[0]) == 3
    assert tuple(r.place_id for r in seen.visitors[0]) == keys
    assert tuple(r.place_id for r in seen.attraction[0]) == keys


def test_venues_replace_old_groups_and_preserve_every_other_column():
    selected = handoff.groups()
    before = rows(handoff.VENUES)
    after = rows(handoff.venues_for_trips(selected))
    assert len(before) == len(after)
    mapping = dict(selected.venue_groups)
    for original, grouped in zip(before, after, strict=True):
        assert grouped["category_group"] == mapping[original["category_group"]]
        assert {k: v for k, v in grouped.items() if k != "category_group"} == {
            k: v for k, v in original.items() if k != "category_group"
        }
    assert any(
        a["category_group"] != b["category_group"]
        for a, b in zip(before, after, strict=True)
    )


def test_reason_changes_table_bytes_but_not_the_category_mapping():
    original = handoff.groups()
    changed = rows(handoff.TABLE)
    row = next(r for r in changed if r["name"] == "science_attraction")
    row["reason"] = "SYN second valid explanation of the same assumption"
    table = encode(changed)
    revised = handoff.groups(table)
    assert original.table_sha256 == hashlib.sha256(handoff.TABLE).hexdigest()
    assert revised.table_sha256 == hashlib.sha256(table).hexdigest()
    assert original.table_sha256 != revised.table_sha256
    assert original.categories == revised.categories


def test_missing_science_category_is_refused():
    table = encode(
        [r for r in rows(handoff.TABLE) if r["name"] != "science_attraction"]
    )
    with pytest.raises(MobilityRefusal, match=r"^unmapped_category$"):
        handoff.groups(table)


def test_duplicate_inventory_name_is_refused():
    header, first, *_ = handoff.CATEGORIES.splitlines(keepends=True)
    assert header.startswith(b"basic_category,")
    with pytest.raises(MobilityRefusal, match=r"^cache_schema$"):
        handoff.groups(categories=handoff.CATEGORIES + first)


def test_two_requests_read_once_each(tmp_path, monkeypatch):
    _, _, staged = handoff.crossing(tmp_path)
    seen = handoff.observe(monkeypatch, staged)
    first = handoff.request(tmp_path, staged)
    assert len(seen.reads) == 1
    second = handoff.request(tmp_path, staged)
    assert len(seen.reads) == 2  # one reading + one reading = two, not four.
    assert first.pull == second.pull
    assert first.visitors == second.visitors
    assert (
        seen.visitors[0] == seen.visitors[1] == seen.attraction[0] == seen.attraction[1]
    )


@settings(deadline=None)
@given(st.permutations(("hotel", "department_store", "museum")))
def test_category_order_preserves_one_lodging_and_three_total(categories):
    """Generate every ordering through the real counter, not a mock."""
    from eii_custodian.mobility.models import FrameCell
    from eii_custodian.mobility.place_counts import PlaceRow

    frame = (FrameCell(CELL_A, 71, ZONE_A, 9, MUNICIPALITY),)
    places = tuple(
        PlaceRow(f"SYN-order-{i}", cat, CELL_A) for i, cat in enumerate(categories)
    )
    counts = count_places(
        places,
        frame,
        frozenset(r.category for r in handoff.groups().categories.rows),
        frozenset({"hotel"}),
    )
    assert {r.kind: r.count for r in counts} == {"all": 3, "lodging": 1}
    # One hotel + one shop + one museum = three places, of which one is lodging.
