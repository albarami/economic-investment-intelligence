"""Each value that the movement generator takes, with its wrong forms.

A case builds one wrong value into a request that passes, so that only the rule
of this value can refuse it. The refusal is a closed code without the value.
"""

from __future__ import annotations

import csv
import hashlib
import json
import traceback
from collections.abc import Callable
from dataclasses import dataclass, fields, replace
from decimal import Decimal
from fractions import Fraction
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from custodian.tests.mobility_fixtures import (
    CELL_A,
    CELL_B,
    FLOW_A,
    FLOW_B,
    MANIFEST,
    MUNICIPALITY,
    ZONE_A,
    ZONE_B,
    ages,
    frame_cell,
    genders,
    nationality,
    request_for,
    stock,
    two_zone_request,
    with_shapes,
    write_events,
)

from eii_custodian.conformance.nationality import ENV_NAME, HEADER
from eii_custodian.mobility.events import _allocate, relocate
from eii_custodian.mobility.inputs import (
    SPLIT_KEY,
    CheckedInputs,
    GroupFlow,
    admit_inputs,
    fold_age,
    load_events,
    load_schedule,
    load_split_rule,
    parse_anchor_payload,
)
from eii_custodian.mobility.models import (
    AgeCount,
    CategoryWeight,
    FlowCount,
    FrameCell,
    GenderCount,
    MobilityRefusal,
    NationalityCount,
    PresenceCount,
    PresenceRequest,
    ShapeWeight,
    ZoneStock,
)
from eii_custodian.mobility.splits import split_cells

CELL_FAR = 909
ZONE_FAR = "zone-far-qx7"
DAYS = ("national_day", "match_day", "ramadan_day")
NAN = Decimal("NaN")
ENDLESS = Decimal("Infinity")
TOO_MANY = Decimal(10) ** 12
TOO_FINE = Decimal("1E-401")
LONG = "9" * 5000
NOUGHT = Decimal(0)
type Change = Callable[[PresenceRequest], PresenceRequest]


def _first(name: str, **values: Any) -> Change:
    """The request with one changed first row of the named tuple."""

    def change(request: PresenceRequest) -> PresenceRequest:
        rows = getattr(request, name)
        return replace(request, **{name: (replace(rows[0], **values), *rows[1:])})

    return change


def _with(**values: Any) -> Change:
    return lambda request: replace(request, **values)


def _more_frame(cell: int, resolution: int) -> Change:
    """The frame with one more cell, in a zone without homes."""
    more = FrameCell(cell, FLOW_A, ZONE_FAR, resolution, MUNICIPALITY)
    return lambda request: replace(request, frame=(*request.frame, more))


def _gate(changed: dict[Any, object]) -> Change:
    """The request with these fields in its gate record."""
    return lambda request: replace(
        request, gate_record={**request.gate_record, **changed}
    )


def _rules(content: bytes) -> Change:
    """The request with a rules file of these bytes, beside its event file."""

    def change(request: PresenceRequest) -> PresenceRequest:
        path = request.events_path.parent / "rules.toml"
        path.write_bytes(content)
        return replace(request, rules_path=path)

    return change


def _rate(**values: Any) -> Change:
    return lambda request: replace(
        request, calibration=replace(request.calibration, **values)
    )


def _more(name: str, row: object) -> Change:
    """The calibration with one more row of the named tuple."""
    return lambda request: replace(
        request,
        calibration=replace(
            request.calibration, **{name: (*getattr(request.calibration, name), row)}
        ),
    )


def _event(**values: Any) -> Change:
    return lambda request: replace(
        request,
        events={
            **request.events,
            "match_day": replace(request.events["match_day"], **values),
        },
    )


def _seed(value: object) -> Change:
    return lambda request: replace(
        request, metadata=replace(request.metadata, **{"seed": value})
    )


def _row(label: str, count: object, **more: str) -> dict[str, object]:
    return {"label": label, "count": count, "municipality": MUNICIPALITY, **more}


def _anchor(
    age_rows: list[dict[str, object]] | None = None,
    gender_rows: list[dict[str, object]] | None = None,
) -> Change:
    """The request with these anchor rows, and with their own hash."""
    document = {
        "ages": [_row("15-24", 5)] if age_rows is None else age_rows,
        "genders": [_row("male", 5)] if gender_rows is None else gender_rows,
    }
    payload = json.dumps(document).encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    return lambda request: replace(
        request, age_chain=replace(request.age_chain, payload=payload, sha256=digest)
    )


def _file(**entry: object) -> Change:
    """The request with an event file whose first day has these members."""
    document = {day: {"base_day_type": "friday", "cells": [CELL_B]} for day in DAYS}
    document[DAYS[0]] = {**document[DAYS[0]], **entry}  # type: ignore[dict-item]
    return _file_text(json.dumps(document))


def _file_text(source: str) -> Change:
    def change(request: PresenceRequest) -> PresenceRequest:
        request.events_path.write_text(source, encoding="utf-8")
        return request

    return change


REQUEST: dict[str, tuple[Change, str]] = {
    "rules_path_text": (_with(rules_path="rules.toml"), "input_shape"),
    "rules_path_absent": (_with(rules_path=Path("no-rules.toml")), "rules_missing"),
    "rules_not_toml": (_rules(b"["), "gate_altered"),
    "rules_long_number": (_rules(f"x = {LONG}".encode()), "gate_altered"),
    "rules_no_text": (_rules(b"\xff\xfe\x00"), "gate_altered"),
    "gate_record_none": (_with(gate_record=None), "input_shape"),
    "gate_record_list": (_with(gate_record=[("task", "x")]), "input_shape"),
    "gate_field_number": (_gate({5: "x"}), "input_shape"),
    "gate_field_more": (_gate({ZONE_FAR: "x"}), "gate_altered"),
    "gate_field_other": (_gate({"task": ZONE_FAR}), "gate_altered"),
    "manifest_path_text": (_with(manifest_path="manifest.yaml"), "input_shape"),
    "events_path_text": (_with(events_path="events.json"), "input_shape"),
    "frame_none": (_with(frame=None), "input_shape"),
    "frame_cell_truth": (_first("frame", cell=True), "input_shape"),
    "frame_cell_below": (_first("frame", cell=-1), "negative_count"),
    "frame_cell_too_large": (_first("frame", cell=2**63), "input_shape"),
    "frame_flow_text": (_first("frame", flow_cell="71"), "input_shape"),
    "frame_zone_blank": (_first("frame", zone="zone-alpha "), "input_shape"),
    "frame_municipality_none": (_first("frame", municipality=None), "input_shape"),
    "frame_resolution": (_first("frame", resolution=6), "cell_resolution"),
    "frame_cell_twice": (
        lambda request: replace(request, frame=(*request.frame, request.frame[0])),
        "outside_frame",
    ),
    "stocks_none": (_with(stocks=None), "input_shape"),
    "stocks_empty": (_with(stocks=(), nationality=()), "missing_nationality_margin"),
    "stock_zone_number": (_first("stocks", zone=5), "input_shape"),
    "stock_zone_outside": (
        lambda request: replace(
            _first("stocks", zone=ZONE_FAR)(request),
            nationality=nationality((ZONE_B,)),
            labour=(),
        ),
        "outside_frame",
    ),
    "stock_below": (_first("stocks", visitors=Decimal(-1)), "negative_count"),
    "stock_too_many": (_first("stocks", visitors=TOO_MANY), "negative_count"),
    "stock_too_fine": (_first("stocks", visitors=TOO_FINE), "negative_count"),
    "stock_whole": (_first("stocks", visitors=5), "negative_count"),
    "labour_none": (_with(labour=None), "input_shape"),
    "labour_visitor": (_first("labour", activity="visitor"), "unknown_enum"),
    "labour_home_outside": (_first("labour", home_zone=ZONE_FAR), "outside_frame"),
    "labour_job_outside": (_first("labour", job_zone=ZONE_FAR), "outside_frame"),
    "labour_below": (_first("labour", count=Decimal(-1)), "unknown_enum"),
    "cost_none": (_with(costs=None), "input_shape"),
    "cost_below": (_first("costs", minutes=Decimal(-1)), "invalid_probability"),
    "cost_origin_empty": (_first("costs", origin_zone=""), "input_shape"),
    "cost_destination_none": (_first("costs", destination_zone=None), "input_shape"),
    "calibration_none": (_with(calibration=None), "person_row"),
    "rate_office_below": (_rate(trip_rate_office=Decimal(-1)), "invalid_probability"),
    "rate_shift_below": (_rate(trip_rate_shift=Decimal(-1)), "invalid_probability"),
    "rate_outdoor_below": (
        _rate(trip_rate_outdoor=Decimal(-1)),
        "invalid_probability",
    ),
    "rate_resident_below": (
        _rate(trip_rate_resident=Decimal(-1)),
        "invalid_probability",
    ),
    "rate_student_below": (
        _rate(trip_rate_student=Decimal(-1)),
        "invalid_probability",
    ),
    "rate_visitor_below": (
        _rate(trip_rate_visitor=Decimal(-1)),
        "invalid_probability",
    ),
    "friday_below": (_rate(friday_factor=Decimal(-1)), "invalid_probability"),
    "saturday_below": (_rate(saturday_factor=Decimal(-1)), "invalid_probability"),
    "work_beta_below": (_rate(work_beta=Decimal(-1)), "invalid_probability"),
    "beta_below": (_rate(discretionary_beta=Decimal(-1)), "invalid_probability"),
    "cap_below": (_rate(expansion_cap=Decimal(-1)), "invalid_probability"),
    "proxy_below": (
        _rate(summer_discretionary_proxy=Decimal(-1)),
        "invalid_probability",
    ),
    "evening_below": (
        _rate(ramadan_evening_factor=Decimal(-1)),
        "invalid_probability",
    ),
    "national_below": (
        _rate(national_day_trip_factor=Decimal(-1)),
        "invalid_probability",
    ),
    "absence_below": (
        _rate(summer_resident_absence=Decimal(-1)),
        "invalid_probability",
    ),
    "absence_above": (
        _rate(summer_resident_absence=Decimal(2)),
        "invalid_probability",
    ),
    "shift_share_below": (_rate(split_shift_share=Decimal(-1)), "invalid_probability"),
    "shift_share_above": (_rate(split_shift_share=Decimal(2)), "invalid_probability"),
    "penetration_nought": (
        _rate(panel_penetration=Decimal(0)),
        "invalid_probability",
    ),
    "penetration_above": (_rate(panel_penetration=Decimal(2)), "invalid_probability"),
    "attraction_none": (_rate(attraction=None), "input_shape"),
    "attraction_empty": (_rate(attraction=()), "missing_calibration"),
    "attraction_kind": (
        _more("attraction", CategoryWeight(CELL_A, "residence", Decimal(1))),
        "unknown_enum",
    ),
    "attraction_outside": (
        _more("attraction", CategoryWeight(CELL_FAR, "retail", Decimal(1))),
        "outside_frame",
    ),
    "attraction_below": (
        _more("attraction", CategoryWeight(CELL_A, "park", Decimal(-1))),
        "invalid_probability",
    ),
    "shapes_none": (_rate(shapes=None), "input_shape"),
    "shape_kind": (
        _more("shapes", ShapeWeight("other-kind", "friday", 9, Decimal(1))),
        "unknown_enum",
    ),
    "shape_day": (
        _more("shapes", ShapeWeight("retail", "monday", 9, Decimal(1))),
        "unknown_enum",
    ),
    "shape_hour": (
        _more("shapes", ShapeWeight("retail", "friday", 24, Decimal(1))),
        "unknown_enum",
    ),
    "shape_below": (
        _more("shapes", ShapeWeight("park", "friday", 9, Decimal(-1))),
        "invalid_probability",
    ),
    "nationality_none": (_with(nationality=None), "input_shape"),
    "nationality_group": (
        _first("nationality", group="group_other"),
        "nationality_not_in_list",
    ),
    "nationality_visitors": (
        _first("nationality", group="international_visitors"),
        "international_visitors_unapproved",
    ),
    "nationality_zone": (
        _first("nationality", zone=ZONE_FAR),
        "nationality_zone_outside_frame",
    ),
    "nationality_below": (_first("nationality", count=Decimal(-1)), "negative_count"),
    "groups_text": (_with(nationality_groups="group_alpha"), "input_shape"),
    "groups_number": (_with(nationality_groups=(1,)), "input_shape"),
    "chain_none": (_with(age_chain=None), "person_row"),
    "chain_text": (_with(age_chain="chain"), "person_row"),
    "chain_payload_text": (
        lambda request: replace(
            request,
            age_chain=replace(request.age_chain, **{"payload": "text"}),
        ),
        "missing_provenance",
    ),
    "anchor_empty": (_anchor([]), "missing_calibration"),
    "anchor_genders_empty": (_anchor(None, []), "missing_calibration"),
    "anchor_age_nan": (_anchor([_row("15-24", "NaN")]), "lineage_altered"),
    "anchor_age_endless": (_anchor([_row("15-24", "Infinity")]), "lineage_altered"),
    "anchor_gender_nan": (_anchor(None, [_row("male", "NaN")]), "lineage_altered"),
    "anchor_gender_endless": (
        _anchor(None, [_row("male", "-Infinity")]),
        "lineage_altered",
    ),
    "anchor_age_words": (_anchor([_row("15-24", "many")]), "lineage_altered"),
    "anchor_age_truth": (_anchor([_row("15-24", True)]), "lineage_altered"),
    "anchor_age_below": (_anchor([_row("15-24", "-1")]), "negative_count"),
    "anchor_gender_below": (_anchor(None, [_row("male", -1)]), "negative_count"),
    "anchor_age_too_many": (_anchor([_row("15-24", "1E+99999")]), "negative_count"),
    "anchor_age_beyond": (
        _anchor([_row("15-24", "1E+1000000")]),
        "negative_count",
    ),
    "anchor_age_nought": (_anchor([_row("15-24", 0)]), "impossible_margin"),
    "anchor_gender_nought": (_anchor(None, [_row("male", 0)]), "impossible_margin"),
    "anchor_age_twice": (
        _anchor([_row("15-24", 5), _row("15-24", 5)]),
        "repeated_row",
    ),
    "anchor_gender_twice": (
        _anchor(None, [_row("male", 5), _row("male", 5)]),
        "repeated_row",
    ),
    "anchor_age_label": (_anchor([_row("10-20", 5)]), "unknown_age_category"),
    "anchor_age_digit": (_anchor([_row("\u00b2-5", 5)]), "unknown_age_category"),
    "anchor_age_long": (_anchor([_row(f"{LONG}+", 5)]), "unknown_age_category"),
    "anchor_age_turned": (_anchor([_row("24-15", 5)]), "unknown_age_category"),
    "anchor_gender_label": (_anchor(None, [_row("other", 5)]), "non_anchor_sex_split"),
    "anchor_person_key": (_anchor([_row("15-24", 5, person_id="x")]), "joining_key"),
    "anchor_place": (
        _anchor([{**_row("15-24", 5), "municipality": "muni-other"}]),
        "anchor_municipality_missing",
    ),
    "anchor_place_empty": (
        _anchor([{**_row("15-24", 5), "municipality": ""}]),
        "input_shape",
    ),
    "events_none": (_with(events=None), "input_shape"),
    "events_empty": (_with(events={}), "event_numeric_unwritten"),
    "events_other_day": (
        lambda request: replace(
            request, events={**request.events, "ramadan_day": request.events[DAYS[0]]}
        ),
        "unknown_enum",
    ),
    "attendance_below": (_event(attendance=Decimal(-1)), "negative_count"),
    "start_text": (_event(start_slot="36"), "input_shape"),
    "start_below": (_event(start_slot=-1), "negative_count"),
    "end_before_start": (_event(end_slot=36), "impossible_margin"),
    "end_after_the_day": (_event(end_slot=49), "impossible_margin"),
    "arrival_below": (_event(arrival_slots=-1), "negative_count"),
    "departure_below": (_event(departure_slots=-1), "negative_count"),
    "metadata_none": (_with(metadata=None), "person_row"),
    "seed_number": (_seed(5), "input_shape"),
    "seed_empty": (_seed(""), "input_shape"),
    "weights_none": (_with(cell_weights=None), "input_shape"),
    "weight_kind": (_first("cell_weights", kind="other-kind"), "unknown_enum"),
    "weight_below": (_first("cell_weights", weight=Decimal(-1)), "invalid_probability"),
    "weight_zone": (_first("cell_weights", zone=ZONE_B), "cell_weight_outside_zone"),
    "arrivals_handed": (
        lambda request: replace(request, arrivals_chain=request.age_chain),
        "arrivals_not_a_stock",
    ),
    "plant_cells_list": (_with(plant_cells=[CELL_A]), "input_shape"),
    "plant_cells_text": (_with(plant_cells=frozenset({"101"})), "input_shape"),
    "plant_cells_event": (
        _with(plant_cells=frozenset({CELL_B})),
        "event_plant_overlap",
    ),
    "plants_none": (_with(plants=None), "input_shape"),
    "file_not_json": (_file_text("{"), "input_unparsable"),
    "file_deep": (_file_text("[" * 200_000), "input_unparsable"),
    "file_long_number": (_file_text(f"[{LONG}]"), "input_unparsable"),
    "file_list": (_file_text("[]"), "unknown_enum"),
    "file_day_missing": (_file_text("{}"), "missing_calibration"),
    "file_day_other": (_file_text('{"other_day": {}}'), "venue_attribute"),
    "file_day_twice": (
        _file_text(
            json.dumps(
                {day: {"base_day_type": "friday", "cells": [CELL_B]} for day in DAYS}
            ).replace("{", '{"ramadan_day": {}, ', 1)
        ),
        "input_unparsable",
    ),
    "file_venue": (_file(venue="x"), "venue_attribute"),
    "file_base_other": (_file(base_day_type="monday"), "unknown_enum"),
    "file_base_list": (_file(base_day_type=["friday"]), "unknown_enum"),
    "file_cells_text": (_file(cells=["102"]), "unknown_enum"),
    "file_cells_truth": (_file(cells=[True]), "unknown_enum"),
    "file_cells_empty": (_file(cells=[]), "event_cell_missing"),
    "file_cell_twice": (_file(cells=[CELL_B, CELL_B]), "repeated_row"),
    "file_cell_outside": (_file(cells=[CELL_FAR]), "outside_frame"),
    "file_cell_for_flows_only": (
        lambda request: _file(cells=[CELL_FAR])(_more_frame(CELL_FAR, 7)(request)),
        "outside_frame",
    ),
}


@pytest.mark.parametrize("name", REQUEST)
def test_wrong_value_of_a_request(tmp_path: Path, name: str) -> None:
    change, code = REQUEST[name]
    request = two_zone_request(tmp_path)
    admit_inputs(request)
    _refused(code, lambda: admit_inputs(change(request)))


@pytest.mark.parametrize(
    "field", [item.name for item in fields(ZoneStock) if item.name != "zone"]
)
def test_each_count_of_a_stock_is_refused_below_nought(
    tmp_path: Path, field: str
) -> None:
    change = _first("stocks", **{field: Decimal(-1)})
    request = change(two_zone_request(tmp_path))
    _refused("negative_count", lambda: admit_inputs(request))


def test_a_request_of_another_type_is_refused(tmp_path: Path) -> None:
    @dataclass(frozen=True)
    class PersonRequest(PresenceRequest):
        person_id: str = "person-qx7"

    request = two_zone_request(tmp_path)
    more = PersonRequest(**{f.name: getattr(request, f.name) for f in fields(request)})
    for handed in (more, None, {}):
        _refused("person_row", partial(admit_inputs, handed))


def _bound_hourly(change: Change) -> Change:
    def apply(request: PresenceRequest) -> PresenceRequest:
        changed = change(request)
        return with_shapes(changed, changed.calibration.shapes)

    return apply


EDGES: dict[str, Change] = {
    "frame_cell_largest": _more_frame(2**63 - 1, 8),
    "frame_flow_resolution": _more_frame(CELL_FAR, 7),
    "stock_nought": _first("stocks", visitors=NOUGHT),
    "stock_largest": _first("stocks", visitors=TOO_MANY - Decimal("0.01")),
    "stock_finest": _first("stocks", visitors=Decimal("1E-400")),
    "stock_nought_with_places": _first("stocks", visitors=Decimal("0E-500")),
    "labour_nought": _first("labour", count=NOUGHT),
    "weight_nought": _first("cell_weights", weight=NOUGHT),
    "shares_whole": _rate(
        summer_resident_absence=Decimal(1),
        split_shift_share=Decimal(1),
        panel_penetration=Decimal(1),
    ),
    "factors_nought": _rate(
        friday_factor=NOUGHT, discretionary_beta=NOUGHT, expansion_cap=NOUGHT
    ),
    "shape_last_hour": _bound_hourly(
        _more("shapes", ShapeWeight("park", "friday", 23, NOUGHT))
    ),
    "event_whole_day": _event(start_slot=0, end_slot=48, arrival_slots=0),
    "attendance_nought": _event(attendance=NOUGHT),
    "anchor_part_nought": _anchor([_row("15-24", 5), _row("0-4", 0)]),
    "anchor_decimal_text": _anchor([_row("15-24", "5.25")]),
    "anchor_just_below_the_limit": _anchor(
        [_row("15-24", "999999999999.99999999999999999")]
    ),
}


@pytest.mark.parametrize("name", EDGES)
def test_a_value_at_its_edge_is_taken(tmp_path: Path, name: str) -> None:
    ended = "taken"
    admitted = False
    try:
        checked = admit_inputs(EDGES[name](two_zone_request(tmp_path)))
        admitted = checked.gate.admitted
    except MobilityRefusal as refusal:
        ended = refusal.reason
    assert ended == "taken"
    assert admitted


def _manifest(old: str, new: str) -> Callable[[str], str]:
    return lambda source: source.replace(old, new, 1)


EVENING = "sched.block_evening_start"
EVENING_ENTRY = (
    f'"{EVENING}":\n  status: ASSUMED\n  value: "19:00"\n  pinned_to: weekday_evening\n'
)
# More digits than the interpreter turns into a text.
LONG_KEY = f"? !!int 0x{'f' * 5000}\n: ok\n"


def _beside(first: str, second: str) -> Callable[[str], str]:
    """The evening entry stands under one key, and another evening under the next."""
    pair = (
        f"x: {{{first}: {{{EVENING}: {{value: '19:00'}}}}, "
        f"{second}: {{{EVENING.upper()}: {{value: '18:00'}}}}}}\n"
    )
    return _manifest(EVENING_ENTRY, pair)


SCHOOL_END = '"sched.school_day_end":\n  status: ASSUMED\n  value: '
CLOCKS: dict[str, tuple[Callable[[str], str], str]] = {
    "clock_digit": (_manifest('"07:00"', '"\u00b2:00"'), "missing_calibration"),
    "clock_hour": (_manifest('"07:00"', '"24:00"'), "missing_calibration"),
    "clock_minute": (_manifest('"07:00"', '"07:60"'), "missing_calibration"),
    "clock_truth": (_manifest('"07:00"', "true"), "missing_calibration"),
    "clock_order": (_manifest('"07:00"', '"23:00"'), "missing_calibration"),
    "school_order": (
        _manifest(f'{SCHOOL_END}"13:30"', f'{SCHOOL_END}"01:30"'),
        "missing_calibration",
    ),
    "closure_below": (_manifest("value: 90", "value: -90"), "missing_calibration"),
    "closure_nought": (_manifest("value: 90", "value: 0"), "missing_calibration"),
    "closure_day": (_manifest("value: 90", "value: 1440"), "missing_calibration"),
    "closure_long": (_manifest("value: 90", f"value: {LONG}"), "input_unparsable"),
    "key_missing": (
        _manifest('"sched.school_day_end"', '"sched.other"'),
        "missing_calibration",
    ),
    "key_twice": (
        lambda source: source + '\n"sched.school_day_end":\n  value: "14:00"\n',
        "input_unparsable",
    ),
    "date_wrong": (lambda source: source + "\nx: 2026-13-45\n", "input_unparsable"),
    "truth_of_no_truth": (
        lambda source: source + f"\nx: !!bool {ZONE_FAR}\n",
        "input_unparsable",
    ),
    "whole_of_nothing": (
        lambda source: source + '\nx: !!int ""\n',
        "input_unparsable",
    ),
    "number_of_many_parts": (
        lambda source: source + f"\nx: 1{':0' * 200}.\n",
        "input_unparsable",
    ),
    "date_of_no_date": (
        lambda source: source + f"\nx: !!timestamp {ZONE_FAR}\n",
        "input_unparsable",
    ),
    "clock_in_capitals_first": (
        lambda source: EVENING.upper() + ': {value: "18:00"}\n' + source,
        "repeated_row",
    ),
    "clock_in_another_block_first": (
        lambda source: f'x:\n  {EVENING}:\n    value: "18:00"\n' + source,
        "repeated_row",
    ),
    "key_of_one_and_of_true": (_beside("1", "true"), "input_unparsable"),
    "key_of_two_numbers": (_beside("1", "1.0"), "input_unparsable"),
    "key_of_many_digits": (lambda source: source + LONG_KEY, "input_unparsable"),
    "key_that_is_a_list": (
        lambda source: source + "!!str [a]: ok\n",
        "input_unparsable",
    ),
    "entry_in_a_set": (
        lambda source: source + f"x: !!set {{{EVENING}}}\n",
        "input_unparsable",
    ),
    "entry_in_a_list_of_pairs": (
        lambda source: source + f"x: !!omap [a: {{{EVENING}: {{value: '18:00'}}}}]\n",
        "input_unparsable",
    ),
    "key_twice_under_text_keys": (_beside("a", "b"), "repeated_row"),
    "holds_itself": (lambda source: "a: &a [*a]\n", "input_unparsable"),
    "empty": (lambda source: "", "missing_calibration"),
}


@pytest.mark.parametrize("name", CLOCKS)
def test_wrong_value_of_the_manifest(tmp_path: Path, name: str) -> None:
    change, code = CLOCKS[name]
    source = MANIFEST.read_text(encoding="utf-8")
    load_schedule(MANIFEST)
    path = tmp_path / "manifest.yaml"
    path.write_text(change(source), encoding="utf-8")
    assert change(source) != source
    _refused(code, lambda: load_schedule(path))


def test_a_file_that_is_no_text_is_refused(tmp_path: Path) -> None:
    request = two_zone_request(tmp_path)
    for path in (request.events_path, tmp_path / "manifest.yaml"):
        path.write_bytes(b"\xff\xfe\x00")
    _refused("input_unreadable", lambda: load_events(request.events_path))
    _refused("input_unreadable", lambda: load_schedule(tmp_path / "manifest.yaml"))


def test_the_split_rule_is_one_text_of_the_manifest(tmp_path: Path) -> None:
    source = MANIFEST.read_text(encoding="utf-8")
    assert load_split_rule(MANIFEST)
    path = tmp_path / "manifest.yaml"
    path.write_text(source + "\nx: 2026-13-45\n", encoding="utf-8")
    _refused("input_unparsable", lambda: load_split_rule(path))
    path.write_text(source + LONG_KEY, encoding="utf-8")
    _refused("input_unparsable", lambda: load_split_rule(path))
    path.write_text(source + f"x: {{1: {{{SPLIT_KEY}: a}}, true: b}}\n", "utf-8")
    _refused("input_unparsable", lambda: load_split_rule(path))
    path.write_text(
        source.replace("mob.split_nationality_from_simulated", "mob.other"),
        encoding="utf-8",
    )
    _refused("missing_calibration", lambda: load_split_rule(path))


def test_a_group_file_that_does_not_parse_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One field is longer than the reader of the file takes."""
    path = tmp_path / "groups.csv"
    long_name = "x" * (csv.field_size_limit() + 1)
    path.write_text(f"{','.join(HEADER)}\n{long_name},a,b\n", encoding="utf-8")
    monkeypatch.setenv(ENV_NAME, str(path))
    request = replace(two_zone_request(tmp_path), nationality_groups=None)
    _refused("nationality_not_in_list", lambda: admit_inputs(request))


HOUR = (CELL_A, "weekday", False, 12)
ROW = PresenceCount(CELL_A, "weekday", False, 12, "resident", 30, Decimal("300"))
PAIR = (CELL_A, CELL_B, "weekday", False, 12)
FLOW = FlowCount(*PAIR, 30, Decimal("300"))
PARTS = {"resident": {ZONE_A: Decimal("300")}, "visitor": {}}
SPLIT: dict[str, Any] = {
    "presence": (ROW,),
    "flows": (FLOW,),
    "ages": ages(),
    "genders": genders(),
    "nationality": nationality((ZONE_A,)),
    "home_people": {HOUR: PARTS},
    "municipalities": {CELL_A: MUNICIPALITY},
    "flow_people": {PAIR: PARTS},
    "flow_municipalities": {CELL_A: MUNICIPALITY},
}


@dataclass(frozen=True)
class PersonPresence(PresenceCount):
    """A presence row that would carry a person."""

    person_id: str = "person-qx7"


@dataclass(frozen=True)
class PersonFlow(FlowCount):
    """A flow row that would carry a person."""

    person_id: str = "person-qx7"


SPLITS: dict[str, tuple[str, object, str]] = {
    "presence_none": ("presence", None, "input_shape"),
    "presence_subclass": (
        "presence",
        (PersonPresence(*HOUR, "resident", 30, Decimal("300")),),
        "person_row",
    ),
    "flow_subclass": ("flows", (PersonFlow(*PAIR, 30, Decimal("300")),), "person_row"),
    "presence_twice": ("presence", (ROW, ROW), "repeated_row"),
    "presence_cell": ("presence", (replace(ROW, cell=True),), "input_shape"),
    "presence_day": ("presence", (replace(ROW, day_type="monday"),), "unknown_enum"),
    "presence_summer": (
        "presence",
        (replace(ROW, **{"summer": 0}),),
        "input_shape",
    ),
    "presence_hour": ("presence", (replace(ROW, hour=24),), "unknown_enum"),
    "presence_segment": (
        "presence",
        (replace(ROW, segment="other-kind"),),
        "unknown_enum",
    ),
    "presence_devices": (
        "presence",
        (replace(ROW, **{"panel_devices": "3"}),),
        "input_shape",
    ),
    "presence_devices_below": (
        "presence",
        (replace(ROW, panel_devices=-1),),
        "negative_count",
    ),
    "presence_nan": ("presence", (replace(ROW, expanded=NAN),), "negative_count"),
    "presence_below": (
        "presence",
        (ROW, replace(ROW, segment="visitor", expanded=Decimal(-1))),
        "negative_count",
    ),
    "flows_none": ("flows", None, "input_shape"),
    "flow_twice": ("flows", (FLOW, FLOW), "repeated_row"),
    "flow_hour": ("flows", (replace(FLOW, hour=24),), "unknown_enum"),
    "flow_day": ("flows", (replace(FLOW, day_type="monday"),), "unknown_enum"),
    "flow_endless": ("flows", (replace(FLOW, expanded=ENDLESS),), "negative_count"),
    "flow_below": ("flows", (replace(FLOW, expanded=Decimal(-1)),), "negative_count"),
    "ages_none": ("ages", None, "input_shape"),
    "ages_empty": ("ages", (), "missing_calibration"),
    "age_nan": (
        "ages",
        (AgeCount("15-24", NAN, MUNICIPALITY),),
        "negative_count",
    ),
    "genders_empty": ("genders", (), "missing_calibration"),
    "gender_endless": (
        "genders",
        (GenderCount("male", ENDLESS, MUNICIPALITY),),
        "negative_count",
    ),
    "margin_none": ("nationality", None, "input_shape"),
    "margin_empty": ("nationality", (), "missing_nationality_margin"),
    "margin_visitors": (
        "nationality",
        (NationalityCount(ZONE_A, "international_visitors", Decimal(1)),),
        "international_visitors_unapproved",
    ),
    "margin_below": (
        "nationality",
        (NationalityCount(ZONE_A, "group_alpha", Decimal(-1)),),
        "negative_count",
    ),
    "home_none": ("home_people", None, "input_shape"),
    "home_parts": ("home_people", {HOUR: [1]}, "input_shape"),
    "home_kind": ("home_people", {HOUR: {"person": {}}}, "joining_key"),
    "home_zones": ("home_people", {HOUR: {"resident": [1]}}, "input_shape"),
    "home_zone": (
        "home_people",
        {HOUR: {"resident": {5: Decimal(1)}}},
        "input_shape",
    ),
    "home_nan": ("home_people", {HOUR: {"resident": {ZONE_A: NAN}}}, "negative_count"),
    "home_below": (
        "home_people",
        {HOUR: {"resident": {ZONE_A: Decimal(-1)}}},
        "negative_count",
    ),
    "places_none": ("municipalities", None, "input_shape"),
    "place_cell": ("municipalities", {"101": MUNICIPALITY}, "input_shape"),
    "place_code": ("municipalities", {CELL_A: 5}, "input_shape"),
    "pairs_list": ("flow_people", [1], "input_shape"),
    "pair_below": (
        "flow_people",
        {PAIR: {"resident": {ZONE_A: Decimal(-1)}}},
        "negative_count",
    ),
    "pair_places_list": ("flow_municipalities", [1], "input_shape"),
    "pair_place_code": ("flow_municipalities", {CELL_A: ""}, "input_shape"),
}


@pytest.mark.parametrize("name", SPLITS)
def test_wrong_value_of_a_split(name: str) -> None:
    field, value, code = SPLITS[name]
    split_cells(**SPLIT)
    _refused(code, lambda: split_cells(**{**SPLIT, field: value}))


@pytest.mark.parametrize("field", ["municipalities", "flow_municipalities"])
def test_a_cell_without_a_municipality_is_refused(field: str) -> None:
    _refused("anchor_municipality_missing", lambda: split_cells(**{**SPLIT, field: {}}))


MORE = "31.000000000000000000000000001"
KINDS: dict[str, tuple[str, str]] = {
    "gender": ("male", "female"),
    "age_band": ("15-24", "25-34"),
    "nationality_group": ("group_alpha", "group_beta"),
}


@pytest.mark.parametrize("kind", KINDS)
def test_a_split_compares_its_remainders_without_rounding(kind: str) -> None:
    """29 and a little more than 31 of 60: the 30 devices are 14 and 16."""
    source = json.dumps(
        {
            "ages": [_row("15-24", 29), _row("25-34", MORE)],
            "genders": [_row("male", 29), _row("female", MORE)],
        }
    )
    aged, sexed = parse_anchor_payload(source.encode("utf-8"))
    margin = (
        NationalityCount(ZONE_A, "group_alpha", Decimal(29)),
        NationalityCount(ZONE_A, "group_beta", Decimal(MORE)),
    )
    handed = {**SPLIT, "ages": aged, "genders": sexed, "nationality": margin}
    presence, _flows = split_cells(**handed)
    assert {
        row.split_value: (row.panel_devices, row.count)
        for row in presence
        if row.split_kind == kind
    } == dict(zip(KINDS[kind], ((14, 140), (16, 160)), strict=True))


def test_a_split_adds_its_segments_without_rounding() -> None:
    """The sum lies just below half a hundredth, so it is 299.99 and not 300."""
    parts = ("299.985", "0.00999999999999999999999999999")
    rows = tuple(
        replace(ROW, segment=segment, expanded=Decimal(part))
        for segment, part in zip(("resident", "visitor"), parts, strict=True)
    )
    presence, _flows = split_cells(**{**SPLIT, "presence": rows})
    counts = [row.count for row in presence if row.split_kind == "gender"]
    assert sum(counts) == Decimal("299.99")


SLOT = ("national_day", "regular", 40, "visitor", CELL_A, ZONE_A)
VISIT = GroupFlow("visitor", ZONE_A, ZONE_A, Decimal("4000"), False)


def _slot(index: int, value: object) -> dict[Any, Decimal]:
    key: list[object] = list(SLOT)
    key[index] = value
    return {tuple(key): Decimal(1)}


MOVES: dict[str, tuple[object, object, str]] = {
    "slots_none": (None, (VISIT,), "input_shape"),
    "slot_short": ({("national_day",): Decimal(1)}, (VISIT,), "input_shape"),
    "slot_day": (_slot(0, "monday"), (VISIT,), "unknown_enum"),
    "slot_season": (_slot(1, "winter"), (VISIT,), "unknown_enum"),
    "slot_late": (_slot(2, 48), (VISIT,), "unknown_enum"),
    "slot_text": (_slot(2, "40"), (VISIT,), "input_shape"),
    "slot_activity": (_slot(3, "other-kind"), (VISIT,), "unknown_enum"),
    "slot_cell": (_slot(4, CELL_FAR), (VISIT,), "outside_frame"),
    "slot_zone": (_slot(5, ZONE_FAR), (VISIT,), "outside_frame"),
    "slot_nan": ({SLOT: NAN}, (VISIT,), "negative_count"),
    "slot_holds_too_few": ({SLOT: Decimal(1)}, (VISIT,), "negative_count"),
    "slot_holds_no_whole_step": (
        {SLOT: Decimal("1E-13")},
        (VISIT,),
        "negative_count",
    ),
    "slot_holds_nobody": ({SLOT: NOUGHT}, (VISIT,), "negative_count"),
    "slot_below": (
        {SLOT: Decimal(4000), (*SLOT[:2], 5, *SLOT[3:]): Decimal(-1)},
        (VISIT,),
        "negative_count",
    ),
    "flows_list": ({SLOT: Decimal(1)}, [VISIT], "input_shape"),
    "flow_row": ({SLOT: Decimal(1)}, (SLOT,), "person_row"),
    "flow_activity": (
        {SLOT: Decimal(1)},
        (replace(VISIT, activity="other-kind"),),
        "unknown_enum",
    ),
    "flow_home": (
        {SLOT: Decimal(1)},
        (replace(VISIT, home_zone=ZONE_FAR),),
        "outside_frame",
    ),
    "flow_job": (
        {SLOT: Decimal(1)},
        (replace(VISIT, job_zone=ZONE_FAR),),
        "outside_frame",
    ),
    "flow_nan": ({SLOT: Decimal(1)}, (replace(VISIT, count=NAN),), "negative_count"),
    "flow_below": (
        {SLOT: Decimal(4000)},
        (replace(VISIT, count=Decimal(4003)), replace(VISIT, count=Decimal(-3))),
        "negative_count",
    ),
    "flow_family": (
        {SLOT: Decimal(1)},
        (replace(VISIT, **{"family": 1}),),
        "input_shape",
    ),
}


@pytest.mark.parametrize("name", MOVES)
def test_wrong_value_of_an_event_move(tmp_path: Path, name: str) -> None:
    slots, flows, code = MOVES[name]
    handed: Any = (slots, flows)
    inputs = admit_inputs(two_zone_request(tmp_path))
    relocate(inputs, {SLOT: Decimal("4000")}, (VISIT,))
    _refused(code, lambda: relocate(inputs, *handed))


def test_an_event_move_takes_admitted_inputs_only(tmp_path: Path) -> None:
    request: Any = two_zone_request(tmp_path)
    _refused("person_row", lambda: relocate(request, {SLOT: Decimal(1)}, (VISIT,)))


def test_an_age_label_outside_a_file_is_refused() -> None:
    _refused("unknown_age_category", lambda: fold_age((AgeCount("\u00b2-5", NOUGHT),)))
    _refused("unknown_age_category", lambda: fold_age((AgeCount(f"{LONG}+", NOUGHT),)))


MANY = json.dumps({"ages": [_row("15-24", "1E+12")], "genders": [_row("male", 5)]})
PAYLOADS: dict[str, tuple[str, str]] = {
    "deep": ("[" * 200_000, "lineage_altered"),
    "long_number": (f'{{"ages": [{LONG}]}}', "lineage_altered"),
    "no_list": ('{"ages": 1}', "lineage_altered"),
    "too_many": (MANY, "negative_count"),
    "no_rows": ('{"ages": [], "genders": []}', "missing_calibration"),
}


@pytest.mark.parametrize("name", PAYLOADS)
def test_an_anchor_that_does_not_parse_is_refused(name: str) -> None:
    source, code = PAYLOADS[name]
    _refused(code, lambda: parse_anchor_payload(source.encode("utf-8")))


def _far_frame() -> tuple[FrameCell, ...]:
    return (
        frame_cell(CELL_A, FLOW_A, ZONE_A),
        frame_cell(CELL_B, FLOW_B, ZONE_B),
        frame_cell(CELL_FAR, FLOW_B, ZONE_FAR),
    )


def test_an_event_cell_needs_a_cost_from_every_home_zone(tmp_path: Path) -> None:
    """The event lies in a zone without homes, and one way to it is missing."""
    request = two_zone_request(tmp_path)
    _file(cells=[CELL_FAR])(request)
    request = replace(request, frame=_far_frame())
    to_far = tuple(
        replace(request.costs[0], origin_zone=zone, destination_zone=ZONE_FAR)
        for zone in (ZONE_A, ZONE_B)
    )
    _refused("missing_cost", lambda: admit_inputs(request))
    _refused(
        "missing_cost",
        lambda: admit_inputs(replace(request, costs=(*request.costs, to_far[0]))),
    )
    checked = admit_inputs(replace(request, costs=(*request.costs, *to_far)))
    after = relocate(checked, {SLOT: Decimal("4000")}, (VISIT,))
    assert after[(*SLOT[:4], CELL_FAR, ZONE_A)] == Decimal(100)


def _far_event(tmp_path: Path) -> CheckedInputs:
    """Both events lie in the second zone, half an hour from the first."""
    request = two_zone_request(tmp_path)
    events = {
        day: replace(numbers, attendance=Decimal(36))
        for day, numbers in request.events.items()
    }
    return admit_inputs(replace(request, events=events))


def _two_events() -> tuple[dict[Any, Decimal], tuple[GroupFlow, ...]]:
    """24 visitors live far from the events and 48 live beside them."""
    people = {ZONE_A: Decimal(24), ZONE_B: Decimal(48)}
    cells = {ZONE_A: CELL_A, ZONE_B: CELL_B}
    presence: dict[Any, Decimal] = {
        (day, "regular", slot, "visitor", cells[zone], zone): count
        for day in ("national_day", "match_day")
        for slot in range(48)
        for zone, count in people.items()
    }
    flows = tuple(
        GroupFlow("visitor", zone, zone, count, False) for zone, count in people.items()
    )
    return presence, flows


def test_a_small_zone_far_from_the_event_keeps_its_total_exactly(
    tmp_path: Path,
) -> None:
    """72 visitors stay 72 in each half-hour. The first build made 72.000...01."""
    presence, flows = _two_events()
    after = relocate(_far_event(tmp_path), presence, flows)
    for day in ("national_day", "match_day"):
        for slot in range(48):
            rows = [count for key, count in after.items() if key[:3:2] == (day, slot)]
            assert sum(map(Fraction, rows)) == 72
            assert min(rows) > 0
    assert after[("national_day", "regular", 40, "visitor", CELL_B, ZONE_A)] > 0
    assert after[("national_day", "regular", 0, "visitor", CELL_A, ZONE_A)] == 24


def test_people_of_a_zone_in_several_cells_keep_their_total_exactly(
    tmp_path: Path,
) -> None:
    """Shares that do not end, and rows with more places than a moved row keeps."""
    whole, flows = _two_events()
    third = Decimal(1) / Decimal(3)
    presence: dict[Any, Decimal] = {}
    for key, count in whole.items():
        for cell, share in ((CELL_A, count * third), (CELL_B, count * third * 2)):
            presence[(*key[:4], cell, key[5])] = share
    after = relocate(_far_event(tmp_path), presence, flows)
    for day in ("national_day", "match_day"):
        for slot in range(48):
            before, moved = (
                sum(Fraction(n) for key, n in rows.items() if key[:3:2] == (day, slot))
                for rows in (presence, after)
            )
            assert before == moved
    assert after != presence


CELL_C = 103
ZONE_C = "zone-gamma"
HOMES = {CELL_A: ZONE_A, CELL_B: ZONE_B, CELL_C: ZONE_C}
type People = tuple[tuple[str, int, str, str], ...]


def _whole_load(tmp_path: Path, zones: dict[int, str], attendance: str) -> Any:
    """Both events lie in the second cell, and every zone is equally near."""
    path = tmp_path / "events.json"
    write_events(path, {day: [CELL_B] for day in DAYS})
    names = tuple(sorted(set(zones.values())))
    request = request_for(
        tuple(stock(zone, "1", "1", "1", "1", "1") for zone in names),
        tuple(frame_cell(cell, FLOW_A, zone) for cell, zone in zones.items()),
        names,
        ((CELL_A, "retail", "6"),),
        events_path=path,
    )
    events = {
        day: replace(numbers, attendance=Decimal(attendance))
        for day, numbers in request.events.items()
    }
    level = _rate(discretionary_beta=NOUGHT)
    return admit_inputs(level(replace(request, events=events)))


def test_a_load_that_no_zone_can_fill_is_refused() -> None:
    """The far zone has people, but its weight is nought."""
    weights = {ZONE_A: Fraction(1), ZONE_B: Fraction(0)}
    rooms = {ZONE_A: 3, ZONE_B: 3}
    assert _allocate(3, weights, rooms) == {ZONE_A: 3, ZONE_B: 0}
    _refused("impossible_margin", lambda: _allocate(5, weights, rooms))


def test_an_attendance_above_the_stock_by_less_than_a_step_is_refused(
    tmp_path: Path,
) -> None:
    """The two numbers hold the same whole steps, and only the exact ones differ."""
    presence: dict[Any, Decimal] = {
        (day, "regular", slot, "visitor", CELL_A, ZONE_A): Decimal(3)
        for day in ("national_day", "match_day")
        for slot in range(48)
    }
    flows = (GroupFlow("visitor", ZONE_A, ZONE_A, Decimal(3), False),)
    zones = {CELL_A: ZONE_A, CELL_B: ZONE_A}
    assert relocate(_whole_load(tmp_path, zones, "3"), presence, flows)
    above = _whole_load(tmp_path, zones, "3.0000000000001")
    _refused("impossible_margin", lambda: relocate(above, presence, flows))


@pytest.mark.parametrize("held", ["0", "0.000000000001"])
def test_one_step_is_not_taken_from_rows_without_people(
    tmp_path: Path, held: str
) -> None:
    """The room for lost parts of a step does not hide an attendance of one step."""
    step = "0.000000000001"
    inputs = _whole_load(tmp_path, {CELL_A: ZONE_A, CELL_B: ZONE_A}, step)
    flows = (GroupFlow("visitor", ZONE_A, ZONE_A, Decimal(step), False),)
    presence: dict[Any, Decimal] = {SLOT: Decimal(held)}
    if held == "0":
        _refused("negative_count", lambda: relocate(inputs, presence, flows))
    else:
        moved = relocate(inputs, presence, flows)
        assert moved == {(*SLOT[:4], CELL_B, ZONE_A): Decimal(step)}


def test_the_order_of_the_zones_does_not_change_their_parts() -> None:
    weights = {ZONE_A: Fraction(1), ZONE_B: Fraction(1)}
    rooms = {ZONE_A: 3, ZONE_B: 3}
    turned = dict(reversed(weights.items()))
    assert _allocate(3, weights, rooms) == _allocate(3, turned, rooms)


# Each row is an activity, a cell, a zone and its people in every half-hour.
# The last two entries are the event cell's people at half load and at full load.
SMALL_PARTS: dict[str, tuple[People, str, str, str]] = {
    "by_hand": (
        (("visitor", CELL_A, ZONE_A, "1"), ("visitor", CELL_B, ZONE_A, "2")),
        "1",
        "2.166666666666",
        "2.333333333333",
    ),
    "a_part_below_one_step": (
        (
            ("visitor", CELL_A, ZONE_A, "1E-24"),
            ("visitor", CELL_B, ZONE_A, "3999.999999999999999999999999"),
        ),
        "100",
        "3999.999999999999999999999999",
        "3999.999999999999999999999999",
    ),
    "a_large_row_between_two_small_ones": (
        (
            ("visitor", CELL_A, ZONE_A, "1"),
            ("visitor", CELL_B, ZONE_A, "900000000001"),
            ("visitor", CELL_C, ZONE_A, "1"),
        ),
        "900000000003",
        "900000000002",
        "900000000003",
    ),
    "rows_of_forty_places": (
        (
            ("visitor", CELL_A, ZONE_A, f"1.{'0' * 39}1"),
            ("visitor", CELL_B, ZONE_A, f"2.{'0' * 39}1"),
        ),
        "1",
        f"2.166666666666{'0' * 27}1",
        f"2.333333333333{'0' * 27}1",
    ),
    "a_last_row_of_one_step": (
        (
            ("visitor", CELL_A, ZONE_A, "1"),
            ("visitor", CELL_B, ZONE_A, "1"),
            ("visitor", CELL_C, ZONE_A, "1E-12"),
        ),
        "2",
        "1.5",
        "2",
    ),
    "two_rows_with_parts_below_a_step": (
        (
            ("visitor", CELL_A, ZONE_A, "1.0000000000005"),
            ("visitor", CELL_B, ZONE_A, "1.0000000000005"),
        ),
        "2.000000000001",
        "1.5000000000005",
        "2.0000000000005",
    ),
    "two_zones_with_parts_below_a_step": (
        (
            ("visitor", CELL_A, ZONE_A, "1.0000000000005"),
            ("visitor", CELL_B, ZONE_B, "1.0000000000005"),
        ),
        "2.000000000001",
        "1.5000000000005",
        "2.0000000000005",
    ),
    "three_zones_that_leave_whole": (
        tuple(
            (activity, cell, zone, people)
            for cell, zone in HOMES.items()
            for activity, people in (
                ("visitor", "6E-13"),
                ("resident_not_working", "0.9999999999994"),
            )
        ),
        "3",
        "2",
        "2.999999999998",
    ),
}


@pytest.mark.parametrize("name", SMALL_PARTS)
def test_an_event_move_keeps_every_part_of_a_person(tmp_path: Path, name: str) -> None:
    """No part is lost or made, and no row falls below nought."""
    people, attendance, half, full = SMALL_PARTS[name]
    zones = {cell: zone for _activity, cell, zone, _count in people}
    presence: dict[Any, Decimal] = {
        (day, "regular", slot, activity, cell, zone): Decimal(count)
        for day in ("national_day", "match_day")
        for slot in range(48)
        for activity, cell, zone, count in people
    }
    flows = tuple(
        GroupFlow(activity, zone, zone, Decimal(count), False)
        for activity, _cell, zone, count in people
    )
    after: dict[Any, Decimal] = {}
    ended = "moved"
    try:
        after = relocate(_whole_load(tmp_path, zones, attendance), presence, flows)
    except MobilityRefusal as refusal:
        ended = refusal.reason
    assert ended == "moved"
    assert min(after.values()) > 0
    for group in {key[:4] for key in presence}:
        before, moved = (
            sum(Fraction(n) for key, n in rows.items() if key[:4] == group)
            for rows in (presence, after)
        )
        assert before == moved
    for slot, expected in ((38, half), (40, full)):
        there = sum(
            Fraction(n)
            for key, n in after.items()
            if key[:3] == ("national_day", "regular", slot) and key[4] == CELL_B
        )
        assert there == Fraction(expected)


def test_an_event_move_leaves_the_handed_rows_as_they_are(tmp_path: Path) -> None:
    presence, flows = _two_events()
    handed = dict(presence)
    after = relocate(_far_event(tmp_path), presence, flows)
    assert presence == handed
    assert after != handed


def _refused(code: str, call: Callable[[], object]) -> None:
    """The code alone: no cause, no context and no handed value in the text."""
    ended: Exception | None = None
    try:
        call()
    except Exception as error:
        ended = error
    assert isinstance(ended, MobilityRefusal), type(ended).__name__
    assert ended.reason == code
    assert ended.__cause__ is None
    assert ended.__context__ is None
    shown = "".join(traceback.format_exception_only(ended))
    for value in (ZONE_FAR, ZONE_A, ZONE_B, "person-qx7", str(CELL_FAR), LONG):
        assert value not in shown
