"""Invented parts only: one maker of the movement request from the place file."""

from __future__ import annotations

import json
from contextlib import contextmanager
from dataclasses import FrozenInstanceError, fields, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import (
    GROUPS,
    MANIFEST,
    bound_seasons,
    bound_shapes,
    calibration,
    chain,
    costs,
    gate_record,
    metadata,
    nationality,
    stock,
    write_events,
)
from custodian.tests.test_mobility_cell_weights import (
    VALUES,
    levels_text,
    table,
)
from custodian.tests.visitor_fixtures import (
    HOTEL_SOURCE,
    chain_for,
    hotel_row,
    occupancy_chain,
    write_manifest,
)

from eii_custodian.mobility.cell_weights import CategoryGroup, CellCount
from eii_custodian.mobility.cube import build_presence
from eii_custodian.mobility.dated import EMPTY_EVENTS
from eii_custodian.mobility.models import (
    S1_UNWRITTEN,
    CategoryLevel,
    CategoryWeight,
    CellWeight,
    EventNumbers,
    FrameCell,
    MobilityRefusal,
    PresenceRequest,
)
from eii_custodian.mobility.visitors import GUEST_KEY, ROOM_KEY, fraction_to_decimal
from eii_custodian.mobility.world_request import (
    MovementRequest,
    PlaceInputs,
    RunInputs,
    movement_request,
)

ZONE_A = "zone-alpha"
ZONE_B = "zone-beta"
MUNICIPALITY = "muni-north"
CELL_A = 101
CELL_B = 102
FLOW_A = 71
FLOW_B = 72
REVIEWED = frozenset({"SYN-lodging", "SYN-eatery"})
LODGING = frozenset({"SYN-lodging"})
NARROWED = S1_UNWRITTEN - {ROOM_KEY, GUEST_KEY}
VENUE_KEYS = frozenset()
MAPPING_ROWS = (
    CategoryGroup("SYN-eatery", "restaurant"),
    CategoryGroup("SYN-lodging", "other"),
)
FRAME = (
    FrameCell(CELL_A, FLOW_A, ZONE_A, 9, MUNICIPALITY),
    FrameCell(CELL_B, FLOW_B, ZONE_B, 9, MUNICIPALITY),
    FrameCell(FLOW_A, FLOW_A, ZONE_A, 7, MUNICIPALITY),
    FrameCell(FLOW_B, FLOW_B, ZONE_B, 7, MUNICIPALITY),
)
HOMES = (CellCount(CELL_A, 10), CellCount(CELL_B, 10))
JOBS = (CellCount(CELL_A, 8), CellCount(CELL_B, 8))
STOCKS = (
    stock(ZONE_A, "8", "4", "2", "0", "8"),
    stock(ZONE_B, "8", "4", "2", "0", "8"),
)
# Three hotel rooms, occupancy 1, one guest: three visitors.
# Lodging 1 and 2: zone-alpha 1, zone-beta 2.
# Restaurant level 2.5 on one place: cell 101 attraction 2.5.
# Other level 1.5: cell 101 lodging 1.5, cell 102 two lodgings 3.
HOTELS = 3
FIRST_PLACES = (
    ("SYN-a-lodge", "SYN-lodging", CELL_A),
    ("SYN-a-eat", "SYN-eatery", CELL_A),
    ("SYN-b-lodge-1", "SYN-lodging", CELL_B),
    ("SYN-b-lodge-2", "SYN-lodging", CELL_B),
)
EXTRA_LODGING = ("SYN-a-lodge-2", "SYN-lodging", CELL_A)


def _manifest(directory: Path) -> Path:
    path = directory / "manifest.yaml"
    write_manifest(path, years=(2031, 2032))
    path.write_text(path.read_text(encoding="utf-8") + levels_text(), encoding="utf-8")
    return path


def _places(directory: Path, rows: tuple[tuple[str, str, int], ...]) -> Path:
    path = directory / "places.jsonl"
    path.write_text(
        "".join(
            json.dumps({"place_id": key, "category": category, "cell": cell}) + "\n"
            for key, category, cell in rows
        ),
        encoding="utf-8",
    )
    return path


def _events(directory: Path) -> Path:
    path = directory / "events.json"
    write_events(
        path,
        {"national_day": [CELL_A], "match_day": [CELL_B], "ramadan_day": [CELL_A]},
    )
    return path


def _calibration():
    groups = ("other", "restaurant")
    shapes = bound_shapes(groups)
    return replace(
        calibration(()),
        attraction=(),
        shapes=tuple(shapes),
        category_levels=tuple(
            CategoryLevel(group, Decimal(VALUES[group])) for group in groups
        ),
        shape_binding=shapes,
    )


def _parts(directory: Path, **changed: object) -> dict[str, object]:
    found: dict[str, object] = {
        "rules_path": Path(__file__).resolve().parents[1]
        / "src"
        / "eii_custodian"
        / "privacy"
        / "rules.toml",
        "gate_record": gate_record(),
        "manifest_path": _manifest(directory),
        "events_path": _events(directory),
        "frame": FRAME,
        "stocks": STOCKS,
        "labour": (),
        "costs": costs((ZONE_A, ZONE_B)),
        "calibration": _calibration(),
        "nationality": nationality((ZONE_A, ZONE_B)),
        "age_chain": chain(),
        "events": {
            "national_day": EventNumbers(
                attendance=Decimal("1"),
                start_slot=40,
                end_slot=44,
                arrival_slots=2,
                departure_slots=2,
            ),
            "match_day": EventNumbers(
                attendance=Decimal("1"),
                start_slot=36,
                end_slot=42,
                arrival_slots=2,
                departure_slots=2,
            ),
        },
        "metadata": metadata(),
        "hotels": chain_for(
            (hotel_row(MUNICIPALITY, "2024", "Hotels", HOTELS),), HOTEL_SOURCE
        ),
        "occupancy": occupancy_chain("1"),
        "places_path": (
            changed["places_path"]
            if "places_path" in changed
            else _places(directory, FIRST_PLACES)
        ),
        "reviewed_categories": REVIEWED,
        "lodging_categories": LODGING,
        "mapping": table(MAPPING_ROWS),
        "sweep_points": {},
        "homes": HOMES,
        "jobs": JOBS,
        "jobs_without_cell": 0,
        "carry": None,
        "venue_keys": VENUE_KEYS,
        "visitor_seasons": bound_seasons(),
        "dated_events": EMPTY_EVENTS,
        "home_zone": (),
        "public_cache": bound_shapes(("other", "restaurant")).cache,
        "nationality_groups": GROUPS,
        "arrivals_chain": None,
        "cell_weights": (),
        "refused_keys": NARROWED,
    }
    found.update(changed)
    return found


def _ask(**parts: object) -> MovementRequest:
    """Give the run and the places their own object and the rest by name."""

    def taken(kind: type) -> dict[str, object]:
        names = {item.name for item in fields(kind)}
        return {name: parts.pop(name) for name in sorted(names & parts.keys())}

    run = RunInputs(**taken(RunInputs))  # type: ignore[arg-type]
    places = PlaceInputs(**taken(PlaceInputs))  # type: ignore[arg-type]
    return movement_request(run=run, places=places, **parts)  # type: ignore[arg-type]


def _make(directory: Path, **changed: object):
    return _ask(**_parts(directory, **changed)).request


def _refusal(directory: Path, reason: str, **changed: object) -> None:
    with pytest.raises(MobilityRefusal) as caught:
        _make(directory, **changed)
    assert caught.value.reason == reason


def test_r1_the_maker_returns_a_presence_request(tmp_path: Path) -> None:
    request = _make(tmp_path)
    assert type(request).__name__ == "PresenceRequest"
    assert request.manifest_path == tmp_path / "manifest.yaml"
    assert request.frame == FRAME


def test_r2_visitors_and_lodging_weights_come_from_the_place_reader(
    tmp_path: Path,
) -> None:
    request = _make(tmp_path)
    by_zone = {row.zone: row.visitors for row in request.stocks}
    assert by_zone[ZONE_A] == fraction_to_decimal(Fraction(1))
    assert by_zone[ZONE_B] == fraction_to_decimal(Fraction(2))
    lodging = tuple(row for row in request.cell_weights if row.kind == "lodging")
    assert lodging == (
        CellWeight(ZONE_A, CELL_A, "lodging", Decimal(1)),
        CellWeight(ZONE_B, CELL_B, "lodging", Decimal(2)),
    )


def test_r3_homes_jobs_and_attraction_come_from_cell_pull_of_the_same_file(
    tmp_path: Path,
) -> None:
    request = _make(tmp_path)
    homes_jobs = tuple(
        row for row in request.cell_weights if row.kind in {"residence", "workplace"}
    )
    assert homes_jobs == (
        CellWeight(ZONE_A, CELL_A, "residence", Decimal(10)),
        CellWeight(ZONE_A, CELL_A, "workplace", Decimal(8)),
        CellWeight(ZONE_B, CELL_B, "residence", Decimal(10)),
        CellWeight(ZONE_B, CELL_B, "workplace", Decimal(8)),
    )
    assert request.calibration.attraction == (
        CategoryWeight(CELL_A, "other", Decimal(VALUES["other"])),
        CategoryWeight(CELL_A, "restaurant", Decimal(VALUES["restaurant"])),
        CategoryWeight(CELL_B, "other", Decimal(VALUES["other"]) * 2),
    )


def test_r4_a_stock_that_already_holds_visitors_is_refused(tmp_path: Path) -> None:
    held = (replace(STOCKS[0], visitors=Decimal(1)), STOCKS[1])
    _refusal(tmp_path, "missing_calibration", stocks=held)


def test_r4_a_calibration_that_already_holds_attraction_is_refused(
    tmp_path: Path,
) -> None:
    held = replace(
        _calibration(),
        attraction=(CategoryWeight(CELL_A, "restaurant", Decimal(1)),),
    )
    _refusal(tmp_path, "missing_calibration", calibration=held)


def test_r4_cell_weights_handed_in_are_refused(tmp_path: Path) -> None:
    handed = (CellWeight(ZONE_A, CELL_A, "residence", Decimal(1)),)
    _refusal(tmp_path, "missing_calibration", cell_weights=handed)


def test_r4_two_sources_of_one_cell_weight_are_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import eii_custodian.mobility.world_request as world
    from eii_custodian.mobility.visitors import VisitorLevels

    original = world.visitor_levels_from_rows

    def collide(*args: object, **kwargs: object) -> VisitorLevels:
        levels = original(*args, **kwargs)
        clash = CellWeight(ZONE_A, CELL_A, "residence", Decimal(1))
        return replace(levels, cell_weights=(*levels.cell_weights, clash))

    monkeypatch.setattr(world, "visitor_levels_from_rows", collide)
    _refusal(tmp_path, "repeated_row")


def test_r4_a_missing_hotel_chain_is_refused(tmp_path: Path) -> None:
    _refusal(tmp_path, "missing_calibration", hotels=None)


def test_r4_a_missing_occupancy_chain_is_refused(tmp_path: Path) -> None:
    _refusal(tmp_path, "missing_calibration", occupancy=None)


def test_r4_a_missing_mapping_is_refused(tmp_path: Path) -> None:
    _refusal(tmp_path, "missing_calibration", mapping=None)


def test_r4_a_missing_public_cache_is_refused(tmp_path: Path) -> None:
    _refusal(tmp_path, "missing_calibration", public_cache=None)


def test_r4_missing_visitor_seasons_are_refused(tmp_path: Path) -> None:
    _refusal(tmp_path, "missing_calibration", visitor_seasons=None)


def test_r4_missing_dated_events_are_refused(tmp_path: Path) -> None:
    _refusal(tmp_path, "missing_calibration", dated_events=None)


def test_r2_a_frame_zone_without_lodging_has_no_visitors_and_none_are_lost(
    tmp_path: Path,
) -> None:
    places = tuple(row for row in FIRST_PLACES if row[0] != "SYN-a-lodge")
    request = _make(tmp_path, places_path=_places(tmp_path, places))
    by_zone = {row.zone: row.visitors for row in request.stocks}
    # The three visitors all sleep in the two lodging places of zone beta.
    assert by_zone == {ZONE_A: Decimal(0), ZONE_B: Decimal(3)}


def test_r4_visitors_of_a_zone_without_a_stock_are_refused(tmp_path: Path) -> None:
    _refusal(
        tmp_path,
        "missing_calibration",
        stocks=STOCKS[:1],
    )


def test_place_file_is_opened_exactly_once(tmp_path, monkeypatch):
    parts = _parts(tmp_path)
    original = Path.open
    openings = []

    def opened(path, *args, **kwargs):
        if path == parts["places_path"]:
            openings.append(args)
        return original(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", opened)
    _ask(**parts)
    assert len(openings) == 1


def test_exchange_after_read_keeps_first_visitors_and_attraction(tmp_path, monkeypatch):
    parts = _parts(tmp_path)
    path = parts["places_path"]
    first = path.read_text()
    exchanged = (
        first
        + json.dumps(
            dict(zip(("place_id", "category", "cell"), EXTRA_LODGING, strict=True))
        )
        + "\n"
    )
    original = Path.open
    reads = []

    @contextmanager
    def opened(selected, mode="r", *args, **kwargs):
        with original(selected, mode, *args, **kwargs) as stream:
            yield stream
        if selected == path and mode == "r":
            reads.append(selected)
            with original(path, "w") as output:
                output.write(exchanged if len(reads) == 1 else first)

    monkeypatch.setattr(Path, "open", opened)
    result = _ask(**parts)
    request = getattr(result, "request", result)
    assert tuple(row.visitors for row in request.stocks) == (Decimal(1), Decimal(2))
    assert request.calibration.attraction == (
        CategoryWeight(CELL_A, "other", Decimal("1.5")),
        CategoryWeight(CELL_A, "restaurant", Decimal("2.5")),
        CategoryWeight(CELL_B, "other", Decimal("3")),
    )


def test_repeated_zone_stock_refuses_before_read(tmp_path, monkeypatch):
    parts = _parts(tmp_path, stocks=(*STOCKS, STOCKS[0]))

    def no_open(*args, **kwargs):
        pytest.fail("place input opened before repeated_row refusal")

    monkeypatch.setattr(Path, "open", no_open)
    with pytest.raises(MobilityRefusal, match=r"^repeated_row$"):
        _ask(**parts)


@pytest.mark.parametrize("handed", ("visitors", "attraction", "weights"))
def test_handed_values_refuse_without_opening_any_file(tmp_path, monkeypatch, handed):
    changes = {
        "visitors": {"stocks": (replace(STOCKS[0], visitors=Decimal(1)), STOCKS[1])},
        "attraction": {
            "calibration": replace(
                _calibration(),
                attraction=(CategoryWeight(CELL_A, "restaurant", Decimal(1)),),
            )
        },
        "weights": {
            "cell_weights": (CellWeight(ZONE_A, CELL_A, "residence", Decimal(1)),)
        },
    }
    parts = _parts(tmp_path, **changes[handed])

    def no_open(*args, **kwargs):
        pytest.fail("file opened before handed-value refusal")

    monkeypatch.setattr(Path, "open", no_open)
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        _ask(**parts)


def test_evidence_is_the_exact_frozen_producer_results(tmp_path, monkeypatch):
    import eii_custodian.mobility.world_request as world

    # One unmapped eatery and three listed-but-ungrouped lodging places.
    parts = _parts(
        tmp_path,
        jobs_without_cell=7,
        mapping=table((CategoryGroup("SYN-lodging", None),)),
    )
    pulls, levels = [], []
    original_pull = world.cell_pull
    original_levels = world.visitor_levels_from_rows

    def pull(**kwargs):
        found = original_pull(**kwargs)
        pulls.append(found)
        return found

    def visitors(*args, **kwargs):
        found = original_levels(*args, **kwargs)
        levels.append(found)
        return found

    monkeypatch.setattr(world, "cell_pull", pull)
    monkeypatch.setattr(world, "visitor_levels_from_rows", visitors)
    result = _ask(**parts)
    assert hasattr(result, "request"), "movement result must retain its evidence"
    assert result.pull is pulls[0]
    assert result.visitors is levels[0]
    assert result.pull.jobs_without_cell == 7
    assert result.pull.places_without_group == 3
    assert result.pull.places_unlisted == 1
    assert all(
        (
            result.pull.frame_sha256,
            result.pull.mapping_sha256,
            result.pull.places_sha256,
            result.pull.manifest_sha256,
            result.pull.rows_sha256,
        )
    )
    assert result.visitors.digests == (
        parts["hotels"].sha256,
        parts["occupancy"].sha256,
        result.pull.manifest_sha256,
    )
    with pytest.raises(FrozenInstanceError):
        result.request = None


def test_municipality_without_lodging_keeps_all_places_and_fallback_code(tmp_path):
    rows = tuple((key, "SYN-eatery", cell) for key, _, cell in FIRST_PLACES)
    result = _ask(**_parts(tmp_path, places_path=_places(tmp_path, rows)))
    assert hasattr(result, "visitors"), "fallback evidence must survive"
    assert result.visitors.fallback_codes == (MUNICIPALITY,)
    assert result.visitors.cell_visitors == (
        (ZONE_A, CELL_A, Fraction(3, 2)),
        (ZONE_B, CELL_B, Fraction(3, 2)),
    )
    assert tuple(row.visitors for row in result.request.stocks) == (
        Decimal("1.5"),
        Decimal("1.5"),
    )


HANDED_ON = (
    "rules_path",
    "gate_record",
    "events_path",
    "labour",
    "costs",
    "nationality",
    "age_chain",
    "events",
    "metadata",
    "visitor_seasons",
    "dated_events",
    "home_zone",
    "public_cache",
    "nationality_groups",
    "arrivals_chain",
)


def test_every_input_that_is_only_handed_on_arrives_unchanged(tmp_path: Path) -> None:
    """Each gets a mark of its own, so a lost or exchanged one is seen."""
    marks = {name: object() for name in HANDED_ON}
    request = _make(tmp_path, **marks)
    assert {name: getattr(request, name) for name in HANDED_ON} == marks
    filled = {"manifest_path", "frame", "stocks", "calibration", "cell_weights"}
    left_at_default = {"plant_cells", "plants", "protected_total", "schedule_parts"}
    named = {item.name for item in fields(PresenceRequest)}
    assert named == set(HANDED_ON) | filled | left_at_default


def test_world_request_functions_have_at_most_sixty_lines():
    import ast

    import eii_custodian.mobility.world_request as world

    tree = ast.parse(Path(world.__file__).read_text())
    assert [
        (n.name, n.end_lineno - n.lineno + 1)
        for n in ast.walk(tree)
        if isinstance(n, ast.FunctionDef) and n.end_lineno - n.lineno + 1 > 60
    ] == []


def test_r4_a_stock_outside_the_frame_is_refused(tmp_path: Path) -> None:
    outside = stock("SYN-zone-outside", "8", "4", "2", "0", "8")
    _refusal(tmp_path, "missing_calibration", stocks=(*STOCKS, outside))


def test_r4_an_unreadable_place_file_is_refused(tmp_path: Path) -> None:
    missing = tmp_path / "absent.jsonl"
    parts = _parts(tmp_path, places_path=missing)
    with pytest.raises(MobilityRefusal, match=r"^input_unreadable$") as caught:
        _ask(**parts)
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    assert str(missing) not in repr((caught.value.args, caught.value.__dict__))


def test_r6_build_presence_uses_the_place_file_and_one_more_place_moves_both(tmp_path):
    request = _make(tmp_path)
    by_zone = {row.zone: row.visitors for row in request.stocks}
    attraction = {
        (row.cell, row.category): row.weight for row in request.calibration.attraction
    }
    assert by_zone == {
        ZONE_A: fraction_to_decimal(Fraction(1)),
        ZONE_B: fraction_to_decimal(Fraction(2)),
    }
    assert attraction[(CELL_A, "restaurant")] == Decimal(VALUES["restaurant"])
    assert attraction[(CELL_A, "other")] == Decimal(VALUES["other"])
    _assert_exact_built_visitor_totals(request)

    grown = _make(
        tmp_path, places_path=_places(tmp_path, (*FIRST_PLACES, EXTRA_LODGING))
    )
    grown_zone = {row.zone: row.visitors for row in grown.stocks}
    grown_attraction = {
        (row.cell, row.category): row.weight for row in grown.calibration.attraction
    }
    # Four lodging places, still three visitors: each zone takes 3/2.
    assert grown_zone[ZONE_A] == fraction_to_decimal(Fraction(3, 2))
    assert grown_zone[ZONE_B] == fraction_to_decimal(Fraction(3, 2))
    assert grown_attraction[(CELL_A, "other")] == Decimal(VALUES["other"]) * 2
    assert grown_attraction[(CELL_A, "restaurant")] == Decimal(VALUES["restaurant"])
    _assert_exact_built_visitor_totals(grown)


@pytest.mark.parametrize("grown", (False, True))
def test_exact_built_visitor_totals_for_every_season_and_one_half_hour(
    tmp_path,
    grown,
):
    rows = (*FIRST_PLACES, EXTRA_LODGING) if grown else FIRST_PLACES
    request = _make(tmp_path, places_path=_places(tmp_path, rows))
    _assert_exact_built_visitor_totals(request)


def _assert_exact_built_visitor_totals(request):
    built = build_presence(
        replace(
            request,
            manifest_path=MANIFEST,
            visitor_seasons=bound_seasons(MANIFEST),
        )
    )
    # Three rooms * occupancy one * one guest * seasonal factor one = three
    # visitors. Leisure can move them between cells, but cannot add people.
    for season in ("regular", "summer", "ramadan"):
        visitors = {
            row.cell: Fraction(row.people)
            for row in built.half_hours
            if row.activity == "visitor"
            and row.day_type == "weekday"
            and row.season == season
            and row.slot == 47
        }
        assert visitors[CELL_A] > 0
        assert visitors[CELL_B] > 0
        actual = sum(visitors.values(), Fraction(0))
        assert actual == Fraction(3)


@pytest.mark.parametrize(
    ("change", "words"),
    (
        ("hotels", r"missing 1 required positional argument: 'hotels'$"),
        ("frame", r"missing 1 required keyword-only argument: 'frame'$"),
        ("unexpected", r"got an unexpected keyword argument 'unexpected'$"),
    ),
)
def test_keyword_schema_stays_closed(tmp_path, monkeypatch, change, words):
    """The call itself refuses, names the argument alone and opens no file."""
    parts = _parts(tmp_path)
    if change in parts:
        del parts[change]
    else:
        parts[change] = None

    def no_open(*args, **kwargs):
        pytest.fail("file opened before the call was refused")

    monkeypatch.setattr(Path, "open", no_open)
    with pytest.raises(TypeError, match=words):
        _ask(**parts)


@pytest.mark.parametrize(
    "missing",
    (
        "hotels",
        "occupancy",
        "mapping",
        "visitor_seasons",
        "dated_events",
        "public_cache",
    ),
)
def test_missing_parts_refuse_before_any_file(tmp_path, monkeypatch, missing):
    parts = _parts(tmp_path, **{missing: None})

    def no_open(*args, **kwargs):
        pytest.fail("file opened before missing-part refusal")

    monkeypatch.setattr(Path, "open", no_open)
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        _ask(**parts)


@pytest.mark.parametrize("outside", (False, True))
def test_zone_coverage_refuses_before_cell_pull(tmp_path, monkeypatch, outside):
    import eii_custodian.mobility.world_request as world

    stocks = (
        (*STOCKS, stock("SYN-zone-outside", "8", "4", "2", "0", "8"))
        if outside
        else STOCKS[:1]
    )
    parts = _parts(tmp_path, stocks=stocks)

    def no_pull(**kwargs):
        pytest.fail("cell_pull reached before zone coverage refusal")

    monkeypatch.setattr(world, "cell_pull", no_pull)
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        _ask(**parts)
