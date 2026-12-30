"""S4-T09 (SYN-86, MTH-92): the level of a venue reaches no simulated figure.

The generator itself runs here, from the hourly rows of invented venues to the
people and the trips of an area. The venues of one kind are made busier or quieter
as a whole, each by itself; the level of the kind in the calibration stays. Every
figure must stay too. The controls show that the figures do follow the pooled shape
of the kind and the level of the kind, so that nothing is equal for want of effect.
"""

from __future__ import annotations

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.hourly_fixtures import busyness_rows, cache_bytes, links
from custodian.tests.mobility_fixtures import CELL_A, CELL_B, two_zone_request

from eii_custodian.mobility.cube import CubeResult, build_presence
from eii_custodian.mobility.hourly import pool_hourly_shape, pooled_shape_weights

DAYS = ("monday", "friday", "saturday")
MORNING = tuple(9 if 8 <= hour < 12 else 1 for hour in range(24))
EVENING = tuple(8 if 17 <= hour < 23 else 2 for hour in range(24))
NOON = tuple(7 if 11 <= hour < 14 else 1 for hour in range(24))
# Two shops with hours of their own and two mosques with one profile.
VENUES = {
    "venue-a": ("retail", MORNING),
    "venue-b": ("retail", EVENING),
    "venue-c": ("mosque", NOON),
    "venue-d": ("mosque", NOON),
}
KINDS = {"retail": "1", "mosque": "1"}


def simulated(
    folder: Path,
    busy: dict[str, int] | None = None,
    venues: dict[str, tuple[str, tuple[int, ...]]] | None = None,
    levels: dict[str, str] | None = None,
) -> CubeResult:
    """One run; ``busy`` multiplies the whole index of a venue."""
    held = venues or VENUES
    rows = tuple(
        row
        for place, (_kind, profile) in held.items()
        for day in DAYS
        for row in busyness_rows(
            place,
            tuple(value * (busy or {}).get(place, 1) for value in profile),
            day=day,
        )
    )
    pooled = pool_hourly_shape(
        rows,
        links(*((place, kind) for place, (kind, _profile) in held.items())),
        2,
        entry=cache_bytes("busyness.bin", b"invented-venues"),
    )
    assert all(day.pooled for day in pooled.days)
    folder.mkdir()
    request = two_zone_request(folder)
    calibration = request.calibration
    return build_presence(
        replace(
            request,
            calibration=replace(
                calibration,
                shapes=pooled_shape_weights(pooled),
                attraction=tuple(
                    replace(calibration.attraction[0], cell=cell, category=kind)
                    for cell in (CELL_A, CELL_B)
                    for kind in KINDS
                ),
                category_levels=tuple(
                    replace(row, level=Decimal((levels or KINDS)[row.category]))
                    for row in calibration.category_levels
                ),
            ),
        )
    )


def figures(result: CubeResult) -> tuple[object, ...]:
    found = (
        result.presence,
        result.flows,
        result.presence_splits,
        result.flow_splits,
        result.situations,
        tuple(sorted(result.event_grid.items())),
    )
    assert all(found)
    return found


@pytest.fixture(scope="module")
def plain(tmp_path_factory) -> tuple[object, ...]:
    return figures(simulated(tmp_path_factory.mktemp("plain") / "run"))


@pytest.mark.parametrize(
    "busy",
    [
        {"venue-a": 11},
        {"venue-b": 7},
        {"venue-a": 3, "venue-b": 12},
        {"venue-c": 14},
        {place: 5 for place in VENUES},
    ],
    ids=lambda busy: "-".join(busy),
)
def test_a_busier_venue_changes_no_simulated_figure(
    tmp_path: Path, plain: tuple[object, ...], busy: dict[str, int]
) -> None:
    assert figures(simulated(tmp_path / "run", busy)) == plain


def test_the_figures_follow_the_pooled_shape(
    tmp_path: Path, plain: tuple[object, ...]
) -> None:
    other = {**VENUES, "venue-a": ("retail", EVENING)}
    assert figures(simulated(tmp_path / "run", venues=other)) != plain


def test_the_level_of_the_kind_moves_the_figures_whatever_the_venues_do(
    tmp_path: Path, plain: tuple[object, ...]
) -> None:
    raised = {"retail": "4", "mosque": "1"}
    first = figures(simulated(tmp_path / "one", levels=raised))
    second = figures(simulated(tmp_path / "two", {"venue-b": 9}, levels=raised))
    assert first != plain
    assert first == second


def test_no_figure_names_a_venue(plain: tuple[object, ...]) -> None:
    text = repr(plain)
    assert not any(place in text for place in VENUES)
