"""Admitted people reach the flows of their own home and activity."""

from dataclasses import dataclass, fields, replace
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import (
    ZONE_A,
    ZONE_B,
    one_zone_request,
    two_zone_request,
)
from custodian.tests.test_mobility_second_half import _activity_totals
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.mobility import cube, inputs
from eii_custodian.mobility.models import (
    EXACT,
    HALF_HOURS,
    WORKER_ACTIVITIES,
    LabourPlacement,
    MobilityRefusal,
    PresenceRequest,
    ZoneStock,
)


def _refusal(request: PresenceRequest, reason: str, *, door: bool = False) -> None:
    with pytest.raises(MobilityRefusal, match=f"^{reason}$") as caught:
        if door:
            inputs.admit_inputs(request)
        else:
            cube.build_presence(request)
    error = caught.value
    assert error.reason == str(error) == reason
    assert error.args == (reason,)
    assert repr(error) == f"MobilityRefusal('{reason}')"
    assert error.__cause__ is error.__context__ is None


@settings(deadline=None, max_examples=5)
@example(count=Decimal("1E-400"))
@given(count=st.decimals(min_value="0.01", max_value="999999999999.99", places=2))
def test_t2_labour_needs_a_workplace(
    tmp_path_factory: pytest.TempPathFactory, count: Decimal
) -> None:
    request = one_zone_request(tmp_path_factory.mktemp("labour"))
    (stock,) = request.stocks
    assert stock.labour_outdoor_home == 0
    assert inputs.admit_inputs(request).stocks == (stock,)
    for value, reason in (
        (-count, "negative_count"),
        (count, "labour_without_workplace"),
    ):
        row = replace(stock, labour_outdoor_home=value)
        _refusal(replace(request, stocks=(row,)), reason, door=True)


def test_t2_unplaced_count_cannot_populate_an_activity(tmp_path: Path) -> None:
    checked = inputs.admit_inputs(one_zone_request(tmp_path))
    (stock,) = checked.stocks
    unplaced = replace(stock, labour_outdoor_home=Decimal(1))
    assert "outdoor_worker" in cube.activities_without_people(
        replace(checked, stocks=(unplaced,))
    )


def _increase(
    base: PresenceRequest,
    changed: PresenceRequest,
    activity: str,
    count: Decimal,
    *,
    family: bool,
) -> None:
    """Compare both halves of every hour, including the summer absence."""
    expected = _activity_totals(cube.build_presence(base))
    actual = _activity_totals(cube.build_presence(changed))
    for day, season in inputs.admit_inputs(base).profiles:
        extra = count
        if season == "summer" and family:
            extra *= 1 - base.calibration.summer_resident_absence
        for slot in range(HALF_HOURS):
            key = day, season, slot, activity
            expected[key] = expected.get(key, Decimal(0)) + extra
    assert actual == expected, f"missing increase for {activity}"


def _count_fields(kind: type[ZoneStock]) -> list[str]:
    return [item.name for item in fields(kind) if item.name != "zone"]


def _raise_stock(request: PresenceRequest, name: str) -> None:
    (stock,) = request.stocks
    count = Decimal(250)
    changes = {name: getattr(stock, name) + count}
    raised = replace(request, stocks=(replace(stock, **changes),))
    if name == "labour_outdoor_home":
        _refusal(raised, "labour_without_workplace")
        return

    kind = name.removeprefix("jobs_").removeprefix("family_")
    activity = {
        "not_working": "resident_not_working",
        "student": "student",
        "visitors": "visitor",
    }.get(kind, f"{kind}_worker")
    if activity in WORKER_ACTIVITIES:
        # An extra job alone cannot add a person. Exercise both margins together.
        if name.startswith("jobs_"):
            _refusal(raised, "impossible_margin")
        for field in (f"family_{kind}", f"jobs_{kind}"):
            changes[field] = getattr(stock, field) + count
        raised = replace(request, stocks=(replace(stock, **changes),))
    _increase(request, raised, activity, count, family=name != "visitors")


@pytest.mark.parametrize("name", _count_fields(ZoneStock))
def test_t3_each_stock_count(tmp_path: Path, name: str) -> None:
    _raise_stock(one_zone_request(tmp_path), name)


def test_t3_an_unused_new_count_fails_the_same_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    @dataclass(frozen=True)
    class ExtendedStock(ZoneStock):
        unused: Decimal = Decimal(0)

    request = one_zone_request(tmp_path)
    row = ExtendedStock(**vars(request.stocks[0]))
    # The door demands the exact declared class, even for the test schema.
    monkeypatch.setattr(inputs, "ZoneStock", ExtendedStock)
    (added,) = set(_count_fields(ExtendedStock)) - set(_count_fields(ZoneStock))
    with pytest.raises(AssertionError, match="missing increase for unused_worker"):
        _raise_stock(replace(request, stocks=(row,)), added)


def _alter_flow(
    monkeypatch: pytest.MonkeyPatch, activity: str, family: bool, change: str | Decimal
) -> None:
    make = cube._group_flows

    def altered(checked: inputs.CheckedInputs) -> tuple[inputs.GroupFlow, ...]:
        rows = list(make(checked))
        for index, row in enumerate(rows):
            if (row.home_zone, row.activity, row.family) != (ZONE_A, activity, family):
                continue
            if change == "drop":
                rows.pop(index)
            elif change == "double":
                rows.append(row)
            elif change == "move":
                rows[index] = replace(row, home_zone=ZONE_B)
            elif change == "extra":
                rows.append(replace(row, home_zone=ZONE_B))
            elif change == "relabel":
                rows[index] = replace(row, activity="resident_not_working")
            else:
                assert isinstance(change, Decimal)
                rows[index] = replace(row, count=EXACT.add(row.count, change))
            return tuple(rows)
        raise AssertionError("missing fixture flow")

    monkeypatch.setattr(cube, "_group_flows", altered)


@pytest.mark.parametrize("activity", sorted(WORKER_ACTIVITIES))
def test_t4_each_labour_placement(
    tmp_path: Path, activity: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = one_zone_request(tmp_path)
    placement = LabourPlacement(ZONE_A, ZONE_A, activity, Decimal(250))
    placed = replace(request, labour=(placement,))
    _increase(request, placed, activity, placement.count, family=False)
    _alter_flow(monkeypatch, activity, False, Decimal("0.01"))
    _refusal(placed, "people_lost")


@pytest.mark.parametrize(
    ("activity", "family", "change"),
    [
        ("student", True, "drop"),
        ("resident_not_working", True, "double"),
        ("visitor", False, "move"),
        ("office_worker", True, "drop"),
        ("outdoor_worker", False, "move"),
        ("outdoor_worker", False, "extra"),
        ("student", True, "relabel"),
        ("student", True, Decimal("1E-30")),
        ("resident_not_working", True, Decimal("0.01")),
        ("visitor", False, Decimal("0.01")),
    ],
)
def test_t5_people_lost(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    activity: str,
    family: bool,
    change: str | Decimal,
) -> None:
    request = two_zone_request(tmp_path)
    _alter_flow(monkeypatch, activity, family, change)
    _refusal(request, "people_lost")


@pytest.mark.parametrize("sign", [-1, 1])
def test_t5_only_gravity_has_the_existing_margin(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, sign: int
) -> None:
    request = one_zone_request(tmp_path)
    # The fixture has 250 office workers. Exactly 0.1% is still in bounds.
    with monkeypatch.context() as patch:
        _alter_flow(patch, "office_worker", True, sign * Decimal("0.25"))
        assert cube.build_presence(request).half_hours
    _alter_flow(monkeypatch, "office_worker", True, sign * Decimal("0.2501"))
    _refusal(request, "people_lost")
