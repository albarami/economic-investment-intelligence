"""Committed movement parameters and estimates without an imposed total (PRV-59).

Rounding to the movement base belongs to the release, S5-T09. The generated
feed and the source-swap feed retain their unrounded, row-local estimates.
All people, panel devices, places and source rows in these tests are invented.
"""

import csv
import io
import json
from dataclasses import replace
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

import pytest
from custodian.tests.mobility_fixtures import (
    GATE,
    GROUPS,
    ZONE_A,
    feed_support,
    two_zone_request,
)
from custodian.tests.mobility_swap_fixtures import (
    KEYS,
    change_table,
    read_tables,
    swap_request,
)
from custodian.tests.test_mobility_joined import _small_cell

from eii_custodian.mobility import feed, finalize, swap
from eii_custodian.mobility import inputs as admission
from eii_custodian.mobility.cube import build_presence
from eii_custodian.mobility.models import ACTIVE_MINIMUM, MobilityRefusal
from eii_custodian.mobility.panel import draw_panel_devices

ROUTES = ("feed", "generated", "handed")


def _capture(request, monkeypatch):
    """Observe the actual CPU contributors and aggregates without changing them."""
    calls, contributors = [], {}
    real_finalize, real_expand = finalize.finalize_aggregates, feed._expand

    def record(inputs, aggregates):
        calls.append((inputs, aggregates))
        return real_finalize(inputs, aggregates)

    def expansion(inputs, by_zone, factors, segment, key):
        contributors[key] = (segment, dict(by_zone))
        return real_expand(inputs, by_zone, factors, segment, key)

    with monkeypatch.context() as patch:
        patch.setattr(finalize, "finalize_aggregates", record)
        patch.setattr(feed, "_expand", expansion)
        build = build_presence(request)
    ((inputs, aggregates),) = calls
    return inputs, aggregates, build, contributors


def _write(route, support, captured):
    inputs, aggregates, build, _ = captured
    catalogue, main, centre = feed_support(support.output.parent)
    support = replace(
        support, catalogue=catalogue, register_file=main, fc_register_file=centre
    )
    if route == "feed":
        report = feed.write_feed(
            build,
            support.output,
            support.metadata,
            support.catalogue,
            support.register_file,
            support.fc_register_file,
            GROUPS,
        )
        assert report.verdict == "pass"
        return support.output
    if route == "generated":
        result = swap.write_generated_movement(
            inputs,
            aggregates,
            support.metadata,
            support.output,
            support.catalogue,
            support.register_file,
            support.fc_register_file,
            GROUPS,
            support.source.upstream,
        )
    else:
        source = replace(
            support.source,
            context_sha256=swap.context_identity(inputs, support.metadata),
        )
        result = swap.inject_movement_swap(
            replace(support, inputs=inputs, source=source)
        )
    assert result.conformance.verdict == "pass"
    return result.bundle


@pytest.mark.parametrize("route", ROUTES)
def test_committed_parameters_reach_each_writer(tmp_path, monkeypatch, route):
    support = swap_request(tmp_path / "support")
    captured = _capture(two_zone_request(tmp_path / "world"), monkeypatch)
    committed = json.loads(GATE.read_text())
    assert (committed["movement_base_a"], committed["movement_base_b"]) == ("50", "100")
    assert committed["exported_set"] == "A"
    seen = []
    real = feed.write_feed

    def writer(build, *args, **kwargs):
        assert build.movement_base_a == committed["movement_base_a"]
        assert build.movement_base_b == committed["movement_base_b"]
        assert build.parameter_set == committed["exported_set"]
        assert build.minimum == ACTIVE_MINIMUM[committed["exported_set"]] == 20
        seen.append(build)
        return real(build, *args, **kwargs)

    monkeypatch.setattr(feed, "write_feed", writer)
    monkeypatch.setattr(swap, "write_feed", writer)
    bundle = _write(route, support, captured)
    assert len(seen) == 1
    assert all(
        int(row["panel_devices"]) >= 20
        for table in ("presence_hourly", "od_hourly")
        for row in read_tables(bundle)[table]
    )


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("panel,kept", [(19, False), (20, True), (29, True)])
def test_committed_set_applies_its_panel_minimum(
    tmp_path, monkeypatch, route, panel, kept
):
    support = _small_cell(swap_request(tmp_path / "support"), panel)
    if route == "handed":
        bundle = swap.inject_movement_swap(support).bundle
    else:
        captured = _capture(two_zone_request(tmp_path / "world"), monkeypatch)
        inputs, aggregates, _, contributors = captured
        # Move a single existing parent to the boundary without changing its
        # estimate or the conserved one-way split counts.
        target = aggregates.flows[0]
        key = (
            target.origin_cell,
            target.destination_cell,
            target.day_type,
            target.summer,
            target.hour,
        )
        changed = replace(target, panel_devices=panel)
        aggregates = replace(aggregates, flows=(changed, *aggregates.flows[1:]))
        real_split = finalize.split_cells

        def split(*args, **kwargs):
            presence, flows = real_split(*args, **kwargs)
            # Allocate the changed parent's panel devices in each one-way split.
            seen = set()
            rewritten = []
            for row in flows:
                row_key = (
                    row.origin_cell,
                    row.destination_cell,
                    row.day_type,
                    row.summer,
                    row.hour,
                )
                if row_key == key:
                    value = panel if row.split_kind not in seen else 0
                    seen.add(row.split_kind)
                    row = replace(row, panel_devices=value)
                rewritten.append(row)
            return presence, tuple(rewritten)

        with monkeypatch.context() as patch:
            patch.setattr(finalize, "split_cells", split)
            build = finalize.finalize_aggregates(inputs, aggregates)
            bundle = _write(route, support, (inputs, aggregates, build, contributors))
        rows = read_tables(bundle)["od_hourly"]
        assert (
            any(
                tuple(row[field] for field in KEYS["od_hourly"])
                == tuple(str(v).lower() for v in key)
                for row in rows
            )
            is kept
        )
        return
    tables = read_tables(bundle)
    for name in ("presence_hourly", "od_hourly"):
        rows = [
            row
            for row in tables[name]
            if row["day_type"] == "weekday"
            and row["summer"] == "false"
            and row["hour"] == "12"
            and row.get("segment", "visitor") == "visitor"
        ]
        assert bool(rows) is kept


def _observe_csv(monkeypatch):
    writes = []
    real = feed._write_csv

    def writer(*args):
        writes.append(args[0])
        return real(*args)

    monkeypatch.setattr(feed, "_write_csv", writer)
    return writes


@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize(
    "field,value",
    [("movement_base_a", "51"), ("movement_base_b", "101"), ("exported_set", "B")],
)
def test_altered_gate_record_refused_before_writing(
    tmp_path, monkeypatch, route, field, value
):
    support = swap_request(tmp_path / "support")
    request = two_zone_request(tmp_path / "world")
    request = replace(request, gate_record={**request.gate_record, field: value})
    writes = _observe_csv(monkeypatch)
    with pytest.raises(MobilityRefusal, match=r"^gate_altered$"):
        captured = _capture(request, monkeypatch)
        _write(route, support, captured)
    assert writes == []
    assert not support.output.exists()


@pytest.mark.parametrize("route", ROUTES)
def test_unadmitted_gate_refused_before_writing(tmp_path, monkeypatch, route):
    support = swap_request(tmp_path / "support")
    request = two_zone_request(tmp_path / "world")
    captured = _capture(request, monkeypatch)
    inputs, aggregates, build, contributors = captured
    inputs = replace(inputs, gate=replace(inputs.gate, admitted=False))
    writes = _observe_csv(monkeypatch)
    with pytest.raises(MobilityRefusal, match=r"^rules_late$"):
        if route == "feed":
            monkeypatch.setattr(admission, "admit_gate", lambda *args: inputs.gate)
            build = build_presence(request)
        _write(route, support, (inputs, aggregates, build, contributors))
    assert writes == []
    assert not support.output.exists()


def _factor(inputs, zone, kind):
    stock = next(row for row in inputs.stocks if row.zone == zone)
    people = (
        stock.visitors
        if kind == "visitor"
        else sum(
            (
                stock.family_office,
                stock.family_shift,
                stock.family_outdoor,
                stock.family_not_working,
                stock.family_student,
            ),
            Decimal(0),
        )
        + sum((row.count for row in inputs.labour if row.home_zone == zone), Decimal(0))
    )
    members = draw_panel_devices(
        people,
        inputs.calibration.panel_penetration,
        feed._unit(inputs.seed, f"zone|{kind}|{zone}"),
    )
    # people / devices: the zone's own expansion factor, without any row total.
    return people / Decimal(members)


def _expected(inputs, parts):
    """Exact sum of devices times their own home-zone people/device factor."""
    devices, expanded = 0, Fraction(0)
    for kind, zone, people, draw_key in parts:
        drawn = draw_panel_devices(
            people,
            inputs.calibration.panel_penetration,
            feed._unit(inputs.seed, draw_key),
        )
        devices += drawn
        expanded += drawn * Fraction(_factor(inputs, zone, kind))
    value = (Decimal(expanded.numerator) / Decimal(expanded.denominator)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )
    return devices, value


def _assert_own_contributors(bundle, captured):
    inputs, aggregates, _, contributors = captured
    tables = read_tables(bundle)
    for row in tables["presence_hourly"]:
        key = f"{row['day_type']}|{row['summer'] == 'true'}|{row['hour']}|{row['cell']}|{row['segment']}"
        segment, by_zone = contributors[key]
        kind = "visitor" if segment == "visitor" else "resident"
        parts = [
            (kind, zone, people, f"cell|{key}|{zone}")
            for zone, (people, _) in sorted(by_zone.items())
        ]
        devices, value = _expected(inputs, parts)
        assert int(row["panel_devices"]) == devices
        assert Decimal(row["expanded_presence"]) == value
    for row in tables["od_hourly"]:
        origin, destination, day, summer, hour = (
            row[field] for field in KEYS["od_hourly"]
        )
        key = (int(origin), int(destination), day, summer == "true", int(hour))
        parts = [
            (
                kind,
                zone,
                people,
                f"flow|{origin}|{destination}|{day}|{summer == 'true'}|{hour}|{kind}|{zone}",
            )
            for kind, zones in aggregates.flow_people[key].items()
            for zone, people in zones.items()
        ]
        devices, value = _expected(inputs, parts)
        assert int(row["panel_devices"]) == devices
        assert Decimal(row["expanded_trips"]) == value
    return tables


@pytest.mark.parametrize("route", ("feed", "generated"))
def test_written_estimates_are_own_contributors_without_base_rounding(
    tmp_path, monkeypatch, route
):
    support = swap_request(tmp_path / "support")
    captured = _capture(two_zone_request(tmp_path / "world"), monkeypatch)
    tables = _assert_own_contributors(_write(route, support, captured), captured)
    for name, field in (
        ("presence_hourly", "expanded_presence"),
        ("od_hourly", "expanded_trips"),
    ):
        assert tables[name]
        assert any(Decimal(row[field]) % 50 for row in tables[name])


def _row_bytes(bundle, table):
    """Index the actual written CSV lines by their contract keys."""
    lines = (bundle / f"{table}.csv").read_bytes().splitlines(keepends=True)
    rows = csv.DictReader(io.StringIO(b"".join(lines).decode()))
    return {
        tuple(row[field] for field in KEYS[table]): line
        for row, line in zip(rows, lines[1:], strict=True)
    }


@pytest.mark.parametrize("route", ("feed", "generated"))
def test_one_home_zone_changes_no_unrelated_written_row(tmp_path, monkeypatch, route):
    request = two_zone_request(tmp_path / "world")
    first, second = request.stocks
    # The second zone's workers have no counterpart in the first zone. Their
    # presence and home-to-home flow have no contributor from that first zone.
    first = replace(first, family_office=Decimal(0), jobs_office=Decimal(0))
    request = replace(request, stocks=(first, second), labour=())
    altered = replace(
        request, stocks=(replace(first, visitors=first.visitors + Decimal(321)), second)
    )
    before = _capture(request, monkeypatch)
    after = _capture(altered, monkeypatch)
    left = _write(route, swap_request(tmp_path / "left"), before)
    right = _write(route, swap_request(tmp_path / "right"), after)
    _assert_own_contributors(left, before)
    _assert_own_contributors(right, after)
    for table in ("presence_hourly", "od_hourly"):
        a, b = _row_bytes(left, table), _row_bytes(right, table)
        untouched = []
        for key in a.keys() | b.keys():
            if table == "presence_hourly":
                cell, day, summer, hour, segment = key
                contributor_key = f"{day}|{summer == 'true'}|{hour}|{cell}|{segment}"
                absent = all(
                    ZONE_A not in capture[3][contributor_key][1]
                    or capture[3][contributor_key][1][ZONE_A][0] == 0
                    for capture in (before, after)
                )
            else:
                origin, destination, day, summer, hour = key
                contributor_key = (
                    int(origin),
                    int(destination),
                    day,
                    summer == "true",
                    int(hour),
                )
                absent = all(
                    all(
                        zones.get(ZONE_A, 0) == 0
                        for zones in capture[1].flow_people[contributor_key].values()
                    )
                    for capture in (before, after)
                )
            if absent:
                untouched.append(key)
                assert key in a and key in b
                assert a[key] == b[key]
        assert untouched, table
        assert any(a[key] != b[key] for key in a.keys() & b.keys()), table


@pytest.mark.parametrize("table", ("presence_hourly", "od_hourly"))
def test_one_handed_row_changes_no_other_estimate(tmp_path, table):
    request = swap_request(tmp_path / "left")
    baseline = swap.inject_movement_swap(request)
    original = request.tables[table][0]
    field = "expanded_presence" if table == "presence_hourly" else "expanded_trips"
    changed = change_table(
        request,
        table,
        lambda rows: [
            {**rows[0], field: "451.00", "expansion_factor": "4.5100"},
            *rows[1:],
        ],
    )
    split_table = (
        "presence_split_hourly" if table == "presence_hourly" else "od_split_hourly"
    )

    def balance(rows):
        seen = set()
        for row in rows:
            if (
                all(
                    row[key] == original[key] for key in KEYS[table] if key != "segment"
                )
                and row["split_kind"] not in seen
            ):
                seen.add(row["split_kind"])
                row["count"] = str(Decimal(row["count"]) + 51)
        return rows

    changed = change_table(changed, split_table, balance)
    changed = replace(changed, output=tmp_path / "right")
    result = swap.inject_movement_swap(changed)
    for name in ("presence_hourly", "od_hourly"):
        before, after = (
            _row_bytes(baseline.bundle, name),
            _row_bytes(result.bundle, name),
        )
        assert before.keys() == after.keys()
        expected = (
            {tuple(original[key] for key in KEYS[table])} if name == table else set()
        )
        assert {key for key in before if before[key] != after[key]} == expected
        for row in read_tables(result.bundle)[name]:
            source = next(
                item
                for item in changed.tables[name]
                if all(item[key] == row[key] for key in KEYS[name])
            )
            assert row == source
    assert any(Decimal(row[field]) % 50 for row in read_tables(result.bundle)[table])


@pytest.mark.parametrize("total", [Decimal(10), Decimal(0)])
def test_generator_refuses_a_protected_total_before_writing(tmp_path, total):
    request = replace(two_zone_request(tmp_path / "world"), protected_total=total)
    catalogue, main, centre = feed_support(tmp_path)
    output = tmp_path / "bundle"
    with pytest.raises(MobilityRefusal, match=r"^protected_total$"):
        build = build_presence(request)
        feed.write_feed(
            build,
            output,
            request.metadata,
            catalogue,
            main,
            centre,
            GROUPS,
        )
    assert not output.exists()
