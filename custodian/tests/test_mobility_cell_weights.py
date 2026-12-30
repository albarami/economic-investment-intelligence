"""Homes, jobs and place groups by cell for the hourly model (S4-T04).

Every cell, place, category and count here is invented.
"""

import hashlib
import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import (
    request_for,
    shapes,
    stock,
    with_shapes,
    write_events,
)
from custodian.tests.test_mobility_second_half import _shown
from custodian.tests.visitor_fixtures import (
    HOTEL_SOURCE,
    chain_for,
    hotel_row,
    occupancy_chain,
    place,
    write_manifest,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.mobility.cell_weights import (
    CategoryGroup,
    CellCount,
    CellPull,
    GroupTable,
    cell_pull,
    mapping_digest,
)
from eii_custodian.mobility.cube import build_presence
from eii_custodian.mobility.inputs import admit_inputs
from eii_custodian.mobility.models import (
    S1_UNWRITTEN,
    CategoryLevel,
    CategoryWeight,
    CellWeight,
    FrameCell,
    MobilityRefusal,
)
from eii_custodian.mobility.place_counts import PlaceRow, read_places
from eii_custodian.mobility.visitors import GUEST_KEY, ROOM_KEY, visitor_levels

ZONE_A = "zone-alpha"
ZONE_B = "zone-beta"
MUNICIPALITY = "muni-north"
FLOW_A = 770071
FLOW_B = 770072
# Two zones with five cells.
FRAME = (
    FrameCell(880501, FLOW_A, ZONE_A, 9, MUNICIPALITY),
    FrameCell(880502, FLOW_A, ZONE_A, 9, MUNICIPALITY),
    FrameCell(880503, FLOW_A, ZONE_A, 8, MUNICIPALITY),
    FrameCell(880504, FLOW_B, ZONE_B, 9, MUNICIPALITY),
    FrameCell(880505, FLOW_B, ZONE_B, 9, MUNICIPALITY),
)
# The cell that takes the trips of the first zone. Nobody lives or works on it.
FLOW_ROW = FrameCell(FLOW_A, FLOW_A, ZONE_A, 7, MUNICIPALITY)
HOMES = (
    CellCount(880501, 120),
    CellCount(880502, 0),
    CellCount(880503, 30),
    CellCount(880504, 45),
)
JOBS = (
    CellCount(880502, 200),
    CellCount(880504, 0),
    CellCount(880505, 80),
)
JOBS_WITHOUT_CELL = 17
# office, not working, students, visitors, jobs: 150 and 45 people at home.
STOCKS = (
    stock(ZONE_A, "100", "30", "20", "9", "200"),
    stock(ZONE_B, "25", "15", "5", "4", "80"),
)
# Seven places in four groups; one category without a group, one not listed.
PLACES = (
    PlaceRow("place-inv-0001", "eatery_inv", 880501),
    PlaceRow("place-inv-0002", "eatery_inv", 880501),
    PlaceRow("place-inv-0003", "bistro_inv", 880504),
    PlaceRow("place-inv-0004", "espresso_inv", 880501),
    PlaceRow("place-inv-0005", "prayer_hall_inv", 880503),
    PlaceRow("place-inv-0006", "kiosk_inv", 880505),
    PlaceRow("place-inv-0007", "unlisted_inv", 880505),
)
MAPPING_ROWS = (
    CategoryGroup("eatery_inv", "restaurant"),
    CategoryGroup("bistro_inv", "restaurant"),
    CategoryGroup("espresso_inv", "cafe"),
    CategoryGroup("prayer_hall_inv", "mosque"),
    CategoryGroup("kiosk_inv", None),
    CategoryGroup("garden_inv", "park"),
)
# Invented levels, none of them one, so a left-out level shows in every row.
VALUES = {
    "restaurant": "2.5",
    "cafe": "0.75",
    "grocery": "4",
    "retail": "5",
    "mall": "8",
    "mosque": "7",
    "park": "3",
    "culture": "5.5",
    "entertainment": "6",
    "other": "1.5",
}
INPUT_WORDS = (
    "zone-",
    MUNICIPALITY,
    "place-inv",
    "_inv",
    "restaurant",
    "cafe",
    "mosque",
    "park",
    "other",
    "nightlife",
    "lodging",
)
NARROWED = S1_UNWRITTEN - {ROOM_KEY, GUEST_KEY}


def levels_text() -> str:
    """An invented manifest: the ten levels, each with its range and sweep."""
    return "".join(
        f'"mob.category_attraction.{group}":\n'
        "  status: ASSUMED\n"
        f'  value: "{value}"\n'
        '  range: ["0", "10"]\n'
        f'  sweep: ["0", "{value}", "10"]\n'
        for group, value in VALUES.items()
    )


def write_levels(path: Path, old: str = "", new: str = "") -> Path:
    """Write the invented manifest, with one piece of its text changed."""
    source = levels_text()
    if old:
        assert source.count(old) == 1
        source = source.replace(old, new)
    path.write_text(source, encoding="utf-8")
    return path


def table(rows: tuple[CategoryGroup, ...]) -> GroupTable:
    """A reviewed table: the rows with the digest of exactly these rows."""
    return GroupTable(rows, mapping_digest(rows))


def inputs(directory: Path, **changed: object) -> dict[str, object]:
    """The hand-made world as the arguments of the step, with named changes."""
    found: dict[str, object] = {
        "frame": FRAME,
        "stocks": STOCKS,
        "homes": HOMES,
        "jobs": JOBS,
        "jobs_without_cell": JOBS_WITHOUT_CELL,
        "places": PLACES,
        "mapping": table(MAPPING_ROWS),
        "manifest": write_levels(directory / "levels.yaml"),
        "sweep_points": {},
    }
    found.update(changed)
    return found


def pull(directory: Path, **changed: object) -> CellPull:
    return cell_pull(**inputs(directory, **changed))  # type: ignore[arg-type]


def read_handed_places(directory: Path) -> tuple[PlaceRow, ...]:
    """The seven places as the reader of the place rows hands them on."""
    path = directory / "places.jsonl"
    path.write_text(
        "".join(
            json.dumps(
                {
                    "place_id": row.place_id,
                    "category": row.category,
                    "cell": row.cell,
                    "column_the_reader_drops": "invented",
                }
            )
            + "\n"
            for row in PLACES
        ),
        encoding="utf-8",
    )
    return read_places(path)


def test_two_zones_by_hand_every_row_written_out(tmp_path: Path) -> None:
    """T2: the weight of a home or job cell is its count; a place counts once."""
    places = read_handed_places(tmp_path)
    assert places == PLACES
    result = pull(tmp_path, places=places)
    assert result.cell_weights == (
        CellWeight(ZONE_A, 880501, "residence", Decimal("120")),
        CellWeight(ZONE_A, 880502, "workplace", Decimal("200")),
        CellWeight(ZONE_A, 880503, "residence", Decimal("30")),
        CellWeight(ZONE_B, 880504, "residence", Decimal("45")),
        CellWeight(ZONE_B, 880505, "workplace", Decimal("80")),
    )
    assert result.attraction == (
        CategoryWeight(880501, "cafe", Decimal("0.75")),
        CategoryWeight(880501, "restaurant", Decimal("5.0")),
        CategoryWeight(880503, "mosque", Decimal("7")),
        CategoryWeight(880504, "restaurant", Decimal("2.5")),
        CategoryWeight(880505, "other", Decimal("3.0")),
    )
    # Exact decimals: two places at 2.5 are 5.0, never a rounded or binary number.
    assert [str(row.weight) for row in result.attraction] == [
        "0.75",
        "5.0",
        "7",
        "2.5",
        "3.0",
    ]
    assert [str(row.weight) for row in result.cell_weights] == [
        "120",
        "200",
        "30",
        "45",
        "80",
    ]
    assert result.jobs_without_cell == 17
    assert result.places_without_group == 1
    assert result.places_unlisted == 1


def test_the_printed_form_holds_the_digests_alone(tmp_path: Path) -> None:
    """Result 6: no cell, place, category or count stands in the printed form."""
    result = pull(tmp_path)
    digests = (
        result.frame_sha256,
        result.mapping_sha256,
        result.places_sha256,
        result.manifest_sha256,
        result.rows_sha256,
    )
    for digest in digests:
        assert len(digest) == 64
        assert set(digest) <= set("0123456789abcdef")
    assert len(set(digests)) == 5
    expected = (
        f"CellPull(frame_sha256='{digests[0]}', mapping_sha256='{digests[1]}', "
        f"places_sha256='{digests[2]}', manifest_sha256='{digests[3]}', "
        f"rows_sha256='{digests[4]}')"
    )
    assert repr(result) == expected
    assert str(result) == expected
    assert f"{result}" == expected
    assert result.mapping_sha256 == mapping_digest(MAPPING_ROWS)


CATEGORY_POOL = (
    "eatery_inv",
    "bistro_inv",
    "espresso_inv",
    "prayer_hall_inv",
    "kiosk_inv",
    "unlisted_inv",
)
WITHOUT_GROUP = frozenset({"kiosk_inv"})
UNLISTED = frozenset({"unlisted_inv"})


@st.composite
def worlds(draw: st.DrawFn) -> dict[str, object]:
    """A drawn frame with homes, jobs and places, and the same rows in another order."""
    cells: list[tuple[int, str]] = []
    for zone in range(draw(st.integers(1, 3))):
        for _ in range(draw(st.integers(1, 3))):
            cells.append((880601 + len(cells), f"zone-drawn-{zone}"))
    frame = tuple(
        FrameCell(cell, 770100 + int(zone[-1]), zone, 9, MUNICIPALITY)
        for cell, zone in cells
    )
    numbers = st.integers(0, 10**6)
    homes = tuple(
        CellCount(cell, draw(numbers)) for cell, _ in cells if draw(st.booleans())
    )
    jobs = tuple(
        CellCount(cell, draw(numbers)) for cell, _ in cells if draw(st.booleans())
    )
    places = tuple(
        PlaceRow(
            f"place-inv-{index:04d}",
            draw(st.sampled_from(CATEGORY_POOL)),
            draw(st.sampled_from([cell for cell, _ in cells])),
        )
        for index in range(draw(st.integers(1, 12)))
    )
    people = {zone: 0 for _, zone in cells}
    located = dict(people)
    zone_of = dict(cells)
    for row in homes:
        people[zone_of[row.cell]] += row.count
    for row in jobs:
        located[zone_of[row.cell]] += row.count
    stocks = tuple(
        stock(zone, "0", str(people[zone]), "0", "0", str(located[zone]))
        for zone in people
    )
    return {
        "frame": frame,
        "stocks": stocks,
        "homes": homes,
        "jobs": jobs,
        "jobs_without_cell": draw(numbers),
        "places": places,
        "people": people,
        "located": located,
        "turned": {
            "frame": tuple(draw(st.permutations(frame))),
            "stocks": tuple(draw(st.permutations(stocks))),
            "homes": tuple(draw(st.permutations(homes))),
            "jobs": tuple(draw(st.permutations(jobs))),
            "places": tuple(draw(st.permutations(places))),
            "mapping": table(tuple(draw(st.permutations(MAPPING_ROWS)))),
        },
    }


@settings(deadline=None)
@given(world=worlds())
def test_drawn_worlds_keep_every_person_job_and_place(
    world: dict[str, object], tmp_path_factory: pytest.TempPathFactory
) -> None:
    """T3: the sums by zone, the places over all groups, and the order of the input."""
    directory = tmp_path_factory.mktemp("drawn")
    handed = {
        name: world[name]
        for name in ("frame", "stocks", "homes", "jobs", "jobs_without_cell", "places")
    }
    result = pull(directory, **handed)
    for kind, wanted in (("residence", "people"), ("workplace", "located")):
        sums = {zone: Decimal(0) for zone in world[wanted]}  # type: ignore[attr-defined]
        for row in result.cell_weights:
            if row.kind == kind:
                sums[row.zone] += row.weight
        assert sums == world[wanted]
    assert result.jobs_without_cell == world["jobs_without_cell"]
    places = world["places"]
    assert isinstance(places, tuple)
    counted = sum(
        row.weight / Decimal(VALUES[row.category]) for row in result.attraction
    )
    assert counted == len(places)
    assert result.places_without_group == sum(
        row.category in WITHOUT_GROUP for row in places
    )
    assert result.places_unlisted == sum(row.category in UNLISTED for row in places)
    fallen = result.places_without_group + result.places_unlisted
    assert fallen == sum(
        row.weight / Decimal(VALUES["other"])
        for row in result.attraction
        if row.category == "other"
    )
    turned = pull(directory, **{**handed, **world["turned"]})  # type: ignore[dict-item]
    assert turned.rows_sha256 == result.rows_sha256
    assert turned == result


FRAME_WITH_FLOW = (*FRAME, FLOW_ROW)
PARK = '  value: "3"\n  range: ["0", "10"]\n  sweep: ["0", "3", "10"]\n'
PARK_ENTRY = '"mob.category_attraction.park":\n  status: ASSUMED\n' + PARK
EATERY = '  value: "2.5"\n  range: ["0", "10"]\n  sweep: ["0", "2.5", "10"]\n'
# A third zone without people, jobs or cells: it needs no row.
EMPTY_ZONE = stock("zone-gamma", "0", "0", "0", "0", "0")
# name, the one changed input, the closed word of the refusal
REFUSALS: tuple[tuple[str, dict[str, object], str], ...] = (
    ("home_outside_frame", {"homes": (*HOMES, CellCount(880599, 5))}, "outside_frame"),
    ("job_outside_frame", {"jobs": (*JOBS, CellCount(880599, 5))}, "outside_frame"),
    (
        "place_outside_frame",
        {"places": (*PLACES, PlaceRow("place-inv-0008", "eatery_inv", 880599))},
        "outside_frame",
    ),
    ("home_on_flow_cell", {"homes": (*HOMES, CellCount(FLOW_A, 5))}, "outside_frame"),
    ("job_on_flow_cell", {"jobs": (*JOBS, CellCount(FLOW_A, 5))}, "outside_frame"),
    (
        "place_on_flow_cell",
        {"places": (*PLACES, PlaceRow("place-inv-0008", "eatery_inv", FLOW_A))},
        "outside_frame",
    ),
    (
        "zero_home_outside_frame",
        {"homes": (*HOMES, CellCount(880599, 0))},
        "outside_frame",
    ),
    (
        "frame_cell_twice",
        {"frame": (*FRAME_WITH_FLOW, replace(FRAME[0], zone=ZONE_B))},
        "outside_frame",
    ),
    (
        "place_named_twice",
        {"places": (*PLACES, PlaceRow("place-inv-0001", "bistro_inv", 880504))},
        "repeated_row",
    ),
    ("home_cell_twice", {"homes": (*HOMES, CellCount(880501, 7))}, "repeated_row"),
    ("job_cell_twice", {"jobs": (*JOBS, CellCount(880505, 7))}, "repeated_row"),
    (
        "home_negative",
        {"homes": (CellCount(880501, -120), *HOMES[1:])},
        "negative_count",
    ),
    (
        "home_fraction",
        {"homes": (CellCount(880501, 120.5), *HOMES[1:])},  # type: ignore[arg-type]
        "input_shape",
    ),
    (
        "home_decimal",
        {"homes": (CellCount(880501, Decimal("120")), *HOMES[1:])},  # type: ignore[arg-type]
        "input_shape",
    ),
    ("home_truth", {"homes": (CellCount(880501, True), *HOMES[1:])}, "input_shape"),
    ("job_negative", {"jobs": (CellCount(880502, -200), *JOBS[1:])}, "negative_count"),
    (
        "job_fraction",
        {"jobs": (CellCount(880502, 200.5), *JOBS[1:])},  # type: ignore[arg-type]
        "input_shape",
    ),
    ("job_truth", {"jobs": (CellCount(880502, True), *JOBS[1:])}, "input_shape"),
    ("loose_jobs_negative", {"jobs_without_cell": -17}, "negative_count"),
    ("loose_jobs_fraction", {"jobs_without_cell": 17.5}, "input_shape"),
    ("loose_jobs_truth", {"jobs_without_cell": True}, "input_shape"),
    (
        "home_beyond_the_stored_number",
        {"homes": (CellCount(880501, 10**12), *HOMES[1:])},
        "negative_count",
    ),
    ("homes_not_a_tuple", {"homes": list(HOMES)}, "input_shape"),
    (
        "home_of_another_type",
        {"homes": (*HOMES, PlaceRow("place-inv-0009", "eatery_inv", 880505))},
        "person_row",
    ),
    (
        "group_the_model_does_not_know",
        {"mapping": (*MAPPING_ROWS[:5], CategoryGroup("garden_inv", "nightlife"))},
        "unknown_enum",
    ),
    (
        "group_that_is_a_kind_of_cell_only",
        {"mapping": (*MAPPING_ROWS[:5], CategoryGroup("garden_inv", "lodging"))},
        "unknown_enum",
    ),
    (
        "category_named_twice",
        {"mapping": (*MAPPING_ROWS, CategoryGroup("eatery_inv", "cafe"))},
        "repeated_row",
    ),
    ("mapping_digest_of_other_rows", {"mapping": "digest"}, "source_hash"),
    ("mapping_of_another_type", {"mapping": "rows"}, "person_row"),
    ("zone_with_people_and_no_home_cell", {"homes": HOMES[3:]}, "missing_cell_weight"),
    (
        "zone_with_people_and_a_home_cell_of_zero",
        {"homes": (CellCount(880501, 0), HOMES[3])},
        "missing_cell_weight",
    ),
    ("zone_with_jobs_and_no_job_cell", {"jobs": JOBS[:2]}, "missing_cell_weight"),
    ("no_place", {"places": ()}, "missing_calibration"),
    ("manifest_value_missing", {"manifest": (PARK_ENTRY, "")}, "missing_calibration"),
    (
        "manifest_value_outside_its_range",
        {"manifest": (PARK, PARK.replace('"3"\n', '"11"\n'))},
        "invalid_probability",
    ),
    (
        "manifest_value_below_nought",
        {
            "manifest": (
                PARK,
                PARK.replace('"3"\n', '"-1"\n').replace('["0", "10"]', '["-5", "10"]'),
            )
        },
        "invalid_probability",
    ),
    (
        "manifest_range_of_one_end",
        {"manifest": (PARK, PARK.replace('["0", "10"]', '["0"]'))},
        "missing_calibration",
    ),
    (
        "manifest_value_not_a_text",
        {"manifest": (PARK, PARK.replace('"3"\n', "3\n"))},
        "missing_calibration",
    ),
    ("sweep_of_an_unknown_group", {"sweep_points": {"nightlife": "0"}}, "unknown_enum"),
    (
        "sweep_point_not_written",
        {"sweep_points": {"cafe": "9"}},
        "missing_calibration",
    ),
    (
        "sweep_point_handed_as_a_number",
        {"sweep_points": {"cafe": Decimal("10")}},
        "missing_calibration",
    ),
    ("sweep_points_not_a_mapping", {"sweep_points": ("cafe", "10")}, "input_shape"),
    ("frame_not_a_tuple", {"frame": list(FRAME_WITH_FLOW)}, "input_shape"),
    ("stocks_not_a_tuple", {"stocks": list(STOCKS)}, "input_shape"),
    ("places_not_a_tuple", {"places": list(PLACES)}, "input_shape"),
    ("mapping_rows_not_a_tuple", {"mapping": "list"}, "input_shape"),
    ("manifest_file_absent", {"manifest": "absent"}, "missing_calibration"),
    ("manifest_not_a_path", {"manifest": "text"}, "input_shape"),
    (
        "attraction_beyond_the_stored_number",
        {
            "manifest": (
                EATERY,
                EATERY.replace('"2.5"\n', '"999999999999"\n').replace(
                    '["0", "10"]', '["0", "999999999999"]'
                ),
            )
        },
        "negative_count",
    ),
    *(
        (
            f"zone_with_{field}_and_no_cell",
            {"stocks": (*STOCKS, replace(EMPTY_ZONE, **{field: Decimal(12)}))},
            "missing_cell_weight",
        )
        for field in (
            "family_office",
            "family_shift",
            "family_outdoor",
            "family_not_working",
            "family_student",
            "labour_outdoor_home",
            "jobs_office",
            "jobs_shift",
            "jobs_outdoor",
        )
    ),
)


def _refusal_inputs(directory: Path, changed: dict[str, object]) -> dict[str, object]:
    """The hand-made world on the frame with its flow cell, one input changed."""
    found = dict(changed)
    mapping = found.get("mapping")
    if mapping == "digest":
        found["mapping"] = GroupTable(MAPPING_ROWS, mapping_digest(MAPPING_ROWS[:5]))
    elif mapping == "rows":
        found["mapping"] = MAPPING_ROWS
    elif mapping == "list":
        found["mapping"] = GroupTable(
            list(MAPPING_ROWS),  # type: ignore[arg-type]
            mapping_digest(MAPPING_ROWS),
        )
    elif mapping is not None:
        found["mapping"] = table(mapping)  # type: ignore[arg-type]
    edit = found.pop("manifest", None)
    handed = inputs(directory, **{"frame": FRAME_WITH_FLOW, **found})
    if edit == "absent":
        (directory / "levels.yaml").unlink()
    elif edit == "text":
        handed["manifest"] = str(directory / "levels.yaml")
    elif edit is not None:
        write_levels(directory / "levels.yaml", *edit)  # type: ignore[misc]
    return handed


def test_the_world_of_the_refusals_is_taken_when_nothing_is_changed(
    tmp_path: Path,
) -> None:
    """T4 control: every refusal below comes from its one changed input."""
    result = cell_pull(**_refusal_inputs(tmp_path, {}))  # type: ignore[arg-type]
    assert result.cell_weights == pull(tmp_path).cell_weights
    assert result.attraction == pull(tmp_path).attraction
    assert result.frame_sha256 != pull(tmp_path).frame_sha256
    # A zone without people or jobs needs no row; its visitors lodge elsewhere.
    lodged = replace(EMPTY_ZONE, zone="zone-delta", visitors=Decimal(12))
    wider = pull(tmp_path, stocks=(*STOCKS, EMPTY_ZONE, lodged))
    assert wider == pull(tmp_path)


@pytest.mark.parametrize(
    ("changed", "reason"),
    [pytest.param(changed, reason, id=name) for name, changed, reason in REFUSALS],
)
def test_each_refusal_has_its_own_case_and_names_no_input(
    tmp_path: Path, changed: dict[str, object], reason: str
) -> None:
    """T4: one changed input, one closed word, and nothing of the input shown."""
    handed = _refusal_inputs(tmp_path, changed)
    with pytest.raises(MobilityRefusal) as caught:
        cell_pull(**handed)  # type: ignore[arg-type]
    assert caught.value.reason == reason
    shown = _shown(caught.value)
    assert not any(character.isdigit() for character in shown)
    assert not any(word in shown for word in INPUT_WORDS)


def test_a_named_sweep_point_needs_the_written_sweep(tmp_path: Path) -> None:
    """T4: with the sweep of a group taken away, its named point refuses."""
    named = {"sweep_points": {"park": "10"}}
    assert pull(tmp_path, **named).attraction == pull(tmp_path).attraction
    handed = inputs(tmp_path, **named)
    write_levels(
        tmp_path / "levels.yaml", PARK, PARK.replace('  sweep: ["0", "3", "10"]\n', "")
    )
    with pytest.raises(MobilityRefusal) as caught:
        cell_pull(**handed)  # type: ignore[arg-type]
    assert caught.value.reason == "missing_calibration"
    assert not any(character.isdigit() for character in _shown(caught.value))


def test_rows_pass_the_door_beside_lodging_and_homes_set_the_spread(
    tmp_path: Path,
) -> None:
    """T5: the door takes the rows, and people at home lie in the proportion of homes."""
    frame = (
        FrameCell(101, 71, ZONE_A, 9, MUNICIPALITY),
        FrameCell(104, 71, ZONE_A, 9, MUNICIPALITY),
        FrameCell(102, 72, ZONE_B, 9, MUNICIPALITY),
    )
    stocks = (
        stock(ZONE_A, "4000", "2000", "2000", "4000", "4000"),
        stock(ZONE_B, "4000", "2000", "2000", "4000", "4000"),
    )
    result = pull(
        tmp_path,
        frame=frame,
        stocks=stocks,
        homes=(CellCount(101, 300), CellCount(104, 100), CellCount(102, 250)),
        jobs=(CellCount(101, 50), CellCount(104, 150), CellCount(102, 400)),
        places=(
            PlaceRow("place-inv-0001", "eatery_inv", 101),
            PlaceRow("place-inv-0002", "prayer_hall_inv", 102),
            PlaceRow("place-inv-0003", "unlisted_inv", 104),
        ),
    )
    # The lodging rows come from the step for visitors, on its stand-in manifest.
    visitor_manifest = tmp_path / "visitor_manifest.yaml"
    write_manifest(visitor_manifest, years=None)
    lodging = visitor_levels(
        chain_for((hotel_row(MUNICIPALITY, "2024", "Hotels", 3),), HOTEL_SOURCE),
        occupancy_chain("1/3"),
        visitor_manifest,
        frame,
        (
            place(ZONE_A, 101, "lodging", 1),
            place(ZONE_A, 104, "lodging", 2),
            place(ZONE_B, 102, "lodging", 1),
        ),
        refused_keys=NARROWED,
        venue_keys=frozenset(),
    ).cell_weights
    assert {row.kind for row in lodging} == {"lodging"}
    events_path = tmp_path / "events.json"
    write_events(
        events_path,
        {"national_day": [102], "match_day": [102], "ramadan_day": [102]},
    )
    request = request_for(
        stocks,
        frame,
        (ZONE_A, ZONE_B),
        ((101, "retail", "6"),),
        events_path=events_path,
    )
    groups = tuple(sorted({row.category for row in result.attraction}))
    request = replace(
        request,
        cell_weights=(*result.cell_weights, *lodging),
        calibration=replace(
            request.calibration,
            attraction=result.attraction,
            # No place is busy from 02:00 to 03:00, so nobody is out then.
            shapes=tuple(
                replace(row, weight=Decimal(0)) if row.hour == 2 else row
                for row in shapes(groups)
            ),
            category_levels=tuple(
                CategoryLevel(group, Decimal(VALUES[group])) for group in groups
            ),
        ),
    )
    request = with_shapes(request, request.calibration.shapes)
    admitted = admit_inputs(request)
    assert admitted.cell_weights == (*result.cell_weights, *lodging)
    assert admitted.attraction == {
        101: (("restaurant", Decimal("2.5")),),
        102: (("mosque", Decimal("7")),),
        104: (("other", Decimal("1.5")),),
    }
    built = build_presence(request)
    # 02:00 on a weekday: everybody who does not work is at home.
    at_home = {
        row.cell: row.people
        for row in built.half_hours
        if (row.day_type, row.season, row.slot, row.activity)
        == ("weekday", "regular", 4, "resident_not_working")
    }
    assert at_home == {101: Decimal(1500), 104: Decimal(500), 102: Decimal(2000)}
    assert at_home[101] * 100 == at_home[104] * 300
    assert at_home[101] + at_home[104] == stocks[0].family_not_working


def test_another_sweep_point_moves_the_rows_of_its_group_alone(tmp_path: Path) -> None:
    """T6: the level of one group at another written point of its sweep."""
    base = pull(tmp_path)
    moved = pull(tmp_path, sweep_points={"restaurant": "10"})
    assert [row for row in moved.attraction if row.category != "restaurant"] == [
        row for row in base.attraction if row.category != "restaurant"
    ]
    assert [row for row in moved.attraction if row.category == "restaurant"] == [
        CategoryWeight(880501, "restaurant", Decimal("20")),
        CategoryWeight(880504, "restaurant", Decimal("10")),
    ]
    assert moved.cell_weights == base.cell_weights
    assert moved.rows_sha256 != base.rows_sha256
    assert (
        moved.frame_sha256,
        moved.mapping_sha256,
        moved.places_sha256,
        moved.manifest_sha256,
    ) == (
        base.frame_sha256,
        base.mapping_sha256,
        base.places_sha256,
        base.manifest_sha256,
    )
    # A level of nought keeps the row: the cell still holds places of the group.
    nought = pull(tmp_path, sweep_points={"restaurant": "0"})
    assert [(row.cell, row.category) for row in nought.attraction] == [
        (row.cell, row.category) for row in base.attraction
    ]
    assert [
        str(row.weight) for row in nought.attraction if row.category == "restaurant"
    ] == ["0", "0"]
    # The written value named as a point is the value itself.
    assert pull(tmp_path, sweep_points={"restaurant": "2.5"}) == base


INPUT_DIGESTS = ("frame_sha256", "mapping_sha256", "places_sha256", "manifest_sha256")


@pytest.mark.parametrize(
    ("field", "changed"),
    [
        (
            "frame_sha256",
            {"frame": (replace(FRAME[0], municipality="muni-south"), *FRAME[1:])},
        ),
        (
            "mapping_sha256",
            {"mapping": (*MAPPING_ROWS, CategoryGroup("arcade_inv", "entertainment"))},
        ),
        (
            "places_sha256",
            {
                "places": (
                    *PLACES[:6],
                    PlaceRow("place-inv-0099", "unlisted_inv", 880505),
                )
            },
        ),
        (
            "manifest_sha256",
            {"manifest": ("  status: ASSUMED\n", "  status: ASSUMED \n")},
        ),
    ],
)
def test_a_changed_input_gives_another_digest_in_its_own_field(
    tmp_path: Path, field: str, changed: dict[str, object]
) -> None:
    """T7: frame, mapping, place row and manifest each have a digest of their own."""
    base = pull(tmp_path)
    found = dict(changed)
    if "mapping" in found:
        found["mapping"] = table(found["mapping"])  # type: ignore[arg-type]
    edit = found.pop("manifest", None)
    handed = inputs(tmp_path, **found)
    if edit is not None:
        old, new = edit  # type: ignore[misc]
        path = tmp_path / "levels.yaml"
        path.write_text(levels_text().replace(old, new, 1), encoding="utf-8")
    other = cell_pull(**handed)  # type: ignore[arg-type]
    for name in INPUT_DIGESTS:
        assert (getattr(other, name) != getattr(base, name)) == (name == field)
    # None of the four changes moves a row, so the digest of the rows stays.
    assert other.rows_sha256 == base.rows_sha256
    assert other.cell_weights == base.cell_weights
    assert other.attraction == base.attraction


def test_the_written_form_behind_a_mapping_digest_stands():
    # A review records this digest. Another spacing or order would void it.
    rows = (
        CategoryGroup("eatery_inv", "restaurant"),
        CategoryGroup("bistro_inv", "restaurant"),
        CategoryGroup("é_inv", "cafe"),
    )
    written = rb'[["bistro_inv","restaurant"],["eatery_inv","restaurant"],["\u00e9_inv","cafe"]]'
    assert mapping_digest(rows) == hashlib.sha256(written).hexdigest()
