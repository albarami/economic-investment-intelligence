"""Current generator byte identity and shared active-set omission (S4-T17)."""

import json
from collections import defaultdict
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from custodian.tests.mobility_fixtures import (
    GROUPS,
    RULES,
    clear_commute,
    feed_support,
    two_zone_request,
)
from custodian.tests.mobility_swap_fixtures import (
    KEYS,
    VOLUMES,
    change_table,
    read_tables,
    sha,
    swap_request,
    tree_bytes,
    write_generated,
)
from custodian.tests.test_mobility_finalizer import result_digest
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.mobility import cube, feed, finalize, swap
from eii_custodian.mobility.cube import build_presence
from eii_custodian.mobility.feed import write_feed
from eii_custodian.mobility.models import HourlyAggregates, MobilityRefusal, TripStart
from eii_custodian.privacy.rules_config import compute_gate_record


def _request(directory, seed, parameter_set):
    request = two_zone_request(directory)
    rules = directory / "rules.toml"
    rules.write_text(
        RULES.read_text().replace(
            'rule_code = "export_parameter_set"\nvalue = "A"',
            f'rule_code = "export_parameter_set"\nvalue = "{parameter_set}"',
            1,
        )
    )
    # Keep both large and small cells in every run, including a dial window.
    first, second = request.stocks
    return replace(
        request,
        stocks=(replace(first, visitors=Decimal(100)), second),
        rules_path=rules,
        gate_record=compute_gate_record(rules),
        metadata=replace(request.metadata, seed=seed),
    )


def _rounded_sums(rows, parts):
    """The rows as the cube pin knows them: summed with 28 digits, not exactly.

    Each exact row must be the same number up to that rounding.
    """
    totals = defaultdict(Decimal)
    exact = defaultdict(Fraction)
    for (day, season, slot, activity, cell, _zone), count in sorted(parts.items()):
        totals[cell, day, season, slot, activity] += count
        exact[cell, day, season, slot, activity] += Fraction(count)
    old = []
    for row in rows:
        key = row.cell, row.day_type, row.season, row.slot, row.activity
        assert Fraction(row.people) == exact[key]
        assert abs(row.people - totals[key]) < Decimal("1E-20")
        old.append(replace(row, people=totals.pop(key)))
    assert not totals
    return tuple(old)


def _fingerprints(request, directory):
    seen = []
    with pytest.MonkeyPatch.context() as patch:
        real = feed._half_hours
        patch.setattr(feed, "_half_hours", lambda p: (seen.append(dict(p)), real(p))[1])
        build = build_presence(request)
    (parts,) = seen
    bundle = directory / "bundle"
    report = write_feed(
        build, bundle, request.metadata, *feed_support(directory), GROUPS
    )
    assert report.verdict == "pass"
    assert (
        build.situations and build.withheld_presence_rows and build.withheld_flow_rows
    )
    payloads = tree_bytes(bundle)
    coverage = payloads["coverage.json"]
    added_gaps = [
        "For national_day, no dated event was chosen.",
        "For match_day, no dated event was chosen.",
        "The calendar is not claimed to hold every event.",
    ]
    assert json.loads(coverage)["known_gaps"][-len(added_gaps) :] == added_gaps
    added_bytes = ("," + ",".join(json.dumps(gap) for gap in added_gaps)).encode()
    assert coverage.count(added_bytes) == 1
    # Keep the original byte pins: remove only the separately checked addition.
    payloads["coverage.json"] = coverage.replace(added_bytes, b"", 1)
    files = {name: sha(data) for name, data in payloads.items()}
    assert build.dated_events is request.dated_events
    assert not build.dated_events
    del build.dated_events  # The old cube pin predates this context-only field.
    build.half_hours = _rounded_sums(build.half_hours, parts)
    return files, result_digest(build)


# Invented movement bytes. The cube also holds means that are absent from CSV.
BASE = {
    ("A", "fixture-seed"): (
        {
            "coverage.json": "e8f4c22f97397e7fa906c60dcfd167e281c5a4ab7c24f4d42f3c22679957adfa",
            "feed_manifest.json": "b1fd4a7e260433b1e0710fa0ab68e68b5a7db58c3781153ef36fef5db69acd91",
            "od_hourly.csv": "1345cc4f578f136f6f35f576491bbdfd400e01acfadfa00c565a9117f30ce32b",
            "od_split_hourly.csv": "262caf9ecfb26852af4db6d74f9fb618366402a200b49d3c1a16a8597a227a10",
            "presence_hourly.csv": "546982a2150e05e5f0ff9e2eb9409d76212d278bdd1d4901932c9e47aa793757",
            "presence_split_hourly.csv": "a29cd060269dfb0089ca6cedac87b1e4f815e4e89fd4ffa9a46be6e1c4370b2b",
        },
        "61172616e5eb262968f9cf75d0ba0eb347f56a0ca15d38df9b27313fb513de8e",
    ),
    ("A", "SYN-next-seed"): (
        {
            "coverage.json": "e8f4c22f97397e7fa906c60dcfd167e281c5a4ab7c24f4d42f3c22679957adfa",
            "feed_manifest.json": "02758d194462e96c69680ef3cc043ec4b2232f5174848513c40208e0ee73c156",
            "od_hourly.csv": "1ec608cc749d86c4b770dee72cf9db59877283600b340ac97c15ffcaa9c708d1",
            "od_split_hourly.csv": "e9c28a038c421e93a06b9aa46c078883a6e2c8c89aae08182030e78305f843b8",
            "presence_hourly.csv": "a869e1373b416340b2b3112a482d051f1ddf72f97dd8f792c4ac4e1619c554e8",
            "presence_split_hourly.csv": "53cec57bc15c39a6c967529a37f7f28d22ebb030ad850ac3b9e70af202428723",
        },
        "cad9c0bf5bccdabdc2973b2fc3eba4149f0d35c66710bd19449c51c663953a3a",
    ),
    ("B", "fixture-seed"): (
        {
            "coverage.json": "f89ee31c036bd7b337f52c44e5dd4da4aeae47c02cf311de32f70209e9781458",
            "feed_manifest.json": "873d9712d281ccb9dc84fa69da0ae5faa6f82e46fb2c7daa4c7d66dd3993a1a0",
            "od_hourly.csv": "705dda53716ddcf88869906b82de151a607498fc22614595ae7ec7a52409a749",
            "od_split_hourly.csv": "3c938b88dd8cc9ee31242574d4bd39faa427a0952e34491c01fcfe607d00b372",
            "presence_hourly.csv": "546982a2150e05e5f0ff9e2eb9409d76212d278bdd1d4901932c9e47aa793757",
            "presence_split_hourly.csv": "a29cd060269dfb0089ca6cedac87b1e4f815e4e89fd4ffa9a46be6e1c4370b2b",
        },
        "2bd98e846556d42dcab18ec5b7500b334eb73b226dfada1904bb6dbfc3870b5f",
    ),
    ("B", "SYN-next-seed"): (
        {
            "coverage.json": "f89ee31c036bd7b337f52c44e5dd4da4aeae47c02cf311de32f70209e9781458",
            "feed_manifest.json": "99db669475a25c1e936bf6f8fdcd2902c83c62d72a86988c7b2decce009d70a9",
            "od_hourly.csv": "15091b677c17a7a7040ae51bea738cc58214aa72dd78e60cd45eee73d71cbdba",
            "od_split_hourly.csv": "e934a964d9e054d6261af4fde0c95e9e20abc73b9c8e2d6d79541f7c32a07557",
            "presence_hourly.csv": "a869e1373b416340b2b3112a482d051f1ddf72f97dd8f792c4ac4e1619c554e8",
            "presence_split_hourly.csv": "53cec57bc15c39a6c967529a37f7f28d22ebb030ad850ac3b9e70af202428723",
        },
        "8ac332ae9f1e0dfcd9965b8dae40a9b88afeafe64e1eab52c552f275a2872de5",
    ),
}


def fingerprint_case(directory, seed, parameter_set, published):
    """A request and what it must give.

    With windows clear of the ways to work the stored pins hold. With the
    published ones the pins move, to what a timetable by hand gives: the bus
    leaves at 05:30 and runs back at 15:00.
    """
    request = _request(directory, seed, parameter_set)
    stored = BASE[parameter_set, seed]
    if not published:
        return clear_commute(request, directory), stored
    by_hand = directory / "by-hand"
    by_hand.mkdir()
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(cube, "employer_bus_slots", lambda windows, work: (11, 30))
        expected = _fingerprints(request, by_hand)
    assert expected[0] != stored[0] and expected[1] != stored[1]
    return request, expected


@pytest.mark.parametrize("published", [False, True])
@pytest.mark.parametrize("parameter_set,seed", BASE)
def test_joined_generator_files_and_cube(
    tmp_path, monkeypatch, parameter_set, seed, published
):
    calls = []
    real = finalize.finalize_aggregates

    def record(inputs, aggregates):
        assert type(aggregates) is HourlyAggregates
        result = real(inputs, aggregates)
        calls.append(result.parameter_set)
        return result

    request, expected = fingerprint_case(tmp_path, seed, parameter_set, published)
    monkeypatch.setattr(finalize, "finalize_aggregates", record)
    files, whole = _fingerprints(request, tmp_path)
    assert calls == [parameter_set]
    expected_files, expected_whole = expected
    assert files == expected_files
    assert whole == expected_whole


def _small_cell(request, panel):
    """Change the visitor segment and OD pair at noon, conserving every margin."""

    def at_noon(row):
        return (row["day_type"], row["summer"], row["hour"]) == (
            "weekday",
            "false",
            "12",
        )

    def resize(rows):
        seen = set()
        for row in rows:
            if not at_noon(row):
                continue
            if "split_kind" in row:
                kind = row["split_kind"]
                devices = 0
                if kind not in seen:
                    devices = panel + (200 if "cell" in row else 0)
                    seen.add(kind)
                row.update(panel_devices=str(devices), count=f"{4 * devices}.00")
            elif row.get("segment", "visitor") == "visitor":
                expanded = "expanded_presence" if "cell" in row else "expanded_trips"
                row.update(panel_devices=str(panel), **{expanded: f"{4 * panel}.00"})
        return rows

    for table in feed.TABLES:
        request = change_table(request, table, resize)
    return request


@pytest.mark.parametrize("parameter_set,minimum", [("A", 20), ("B", 30)])
def test_both_callers_withhold_the_same_cell(
    tmp_path, monkeypatch, parameter_set, minimum
):
    real = finalize.finalize_aggregates
    assert swap.finalize_aggregates is real
    calls = []

    def record(inputs, aggregates):
        calls.append(aggregates)
        return real(inputs, aggregates)

    monkeypatch.setattr(finalize, "finalize_aggregates", record)
    monkeypatch.setattr(swap, "finalize_aggregates", record)
    request = swap_request(tmp_path)
    inputs = replace(
        request.inputs,
        gate=replace(request.inputs.gate, export_parameter_set=parameter_set),
    )
    source = replace(
        request.source, context_sha256=swap.context_identity(inputs, request.metadata)
    )
    panel = minimum - 1
    request = _small_cell(replace(request, inputs=inputs, source=source), panel)
    # The fixture panel samples exactly a tenth of these integer amounts.
    presence = {
        ("weekday", "regular", slot, activity, 101, "zone-alpha"): Decimal(devices * 10)
        for slot in (24, 25)
        for activity, devices in (
            ("resident_not_working", 100),
            ("office_worker", 100),
            ("visitor", panel),
        )
    }
    trips = [
        TripStart(
            71,
            71,
            "weekday",
            "regular",
            24,
            Decimal(panel * 10),
            origin_zone="zone-alpha",
            home_zone="zone-alpha",
        )
    ]
    generated = feed.project_hourly(
        inputs, presence, trips, feed.event_computation_keys()
    )
    imported = swap.inject_movement_swap(request)
    assert len(calls) == 2
    assert calls[0].aggregate_splits is None
    assert calls[1].aggregate_splits is not None

    def noon(rows):
        return [
            row
            for row in rows
            if (row.day_type, row.summer, row.hour) == ("weekday", False, 12)
        ]

    for raw, build in zip(calls, (generated, imported.build), strict=True):
        assert [
            row.panel_devices for row in noon(raw.presence) if row.segment == "visitor"
        ] == [panel]
        assert [row.panel_devices for row in noon(raw.flows)] == [panel]
        assert build.minimum == minimum
        assert {row.segment for row in noon(build.presence)} == {"resident", "worker"}
        assert not noon(build.flows)
        assert not noon(build.presence_splits)
        assert not noon(build.flow_splits)
        assert build.withheld_presence_rows == build.withheld_flow_rows == 1


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("inputs", {"worker_id": "SYN-worker"}, "person_row"),
        ("aggregate_splits", {"worker_id": "SYN-worker"}, "person_row"),
        ("home_people", {("worker_id",): {}}, "joining_key"),
    ],
)
def test_aggregate_boundary(tmp_path, field, value, reason):
    from custodian.tests.test_mobility_finalizer import fixture_aggregates

    inputs, aggregates = fixture_aggregates(tmp_path)
    if field == "inputs":
        inputs = value
    else:
        aggregates = replace(aggregates, **{field: value})
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        finalize.finalize_aggregates(inputs, aggregates)


@pytest.mark.parametrize("field", ["presence", "flows"])
def test_unknown_cell_is_refused(tmp_path, field):
    from custodian.tests.test_mobility_finalizer import fixture_aggregates

    inputs, aggregates = fixture_aggregates(tmp_path)
    first, *rest = getattr(aggregates, field)
    cell = "cell" if field == "presence" else "destination_cell"
    bad = replace(first, **{cell: 999})
    with pytest.raises(MobilityRefusal, match=r"^outside_frame$"):
        finalize.finalize_aggregates(
            inputs, replace(aggregates, **{field: (bad, *rest)})
        )


def test_contributions_reuse_the_closed_door():
    from custodian.tests.mobility_fixtures import nationality

    from eii_custodian.mobility.splits import _check_contributions

    parts = {"visitor": {"zone-alpha": Decimal(1)}}
    margin = nationality(("zone-alpha",))
    _check_contributions(parts, margin)
    with pytest.raises(MobilityRefusal, match=r"^missing_nationality_margin$"):
        _check_contributions(parts, (*margin, margin[0]))
    with pytest.raises(MobilityRefusal, match=r"^joining_key$"):
        _check_contributions({"worker_id": {}}, margin)


def test_aggregate_splits_are_typed(tmp_path):
    request = swap_request(tmp_path)
    inputs, aggregates = swap._decode(request)
    bad = replace(aggregates.aggregate_splits, flows=({"person_id": "SYN-person"},))
    with pytest.raises(MobilityRefusal, match=r"^person_row$"):
        finalize.finalize_aggregates(inputs, replace(aggregates, aggregate_splits=bad))


def test_one_split_value_cannot_be_counted_twice(tmp_path):
    inputs, aggregates = swap._decode(swap_request(tmp_path))
    splits = aggregates.aggregate_splits
    # Add a zero contribution so the total alone cannot detect the duplicate.
    duplicate = replace(splits.flows[0], count=Decimal(0), panel_devices=0)
    bad = replace(splits, flows=(*splits.flows, duplicate))
    with pytest.raises(MobilityRefusal, match=r"^split_total_mismatch$"):
        finalize.finalize_aggregates(inputs, replace(aggregates, aggregate_splits=bad))


def test_source_date_is_checked(tmp_path):
    request = swap_request(tmp_path)
    source = replace(request.source, retrieval_date="2026-02-31")
    with pytest.raises(MobilityRefusal, match=r"^source_identity$"):
        swap.inject_movement_swap(replace(request, source=source))


def test_adapter_manifest_requires_valid_json(tmp_path):
    output = swap.inject_movement_swap(swap_request(tmp_path))
    output.adapter_manifest.write_text("{")
    with pytest.raises(MobilityRefusal, match=r"^adapter_manifest$"):
        swap.verify_adapter_manifest(output.output)


@pytest.mark.parametrize(
    "plant,reason",
    [("seed", "source_identity"), ("upstream", "source_chain")],
)
def test_generator_requires_matching_source(tmp_path, monkeypatch, plant, reason):
    from custodian.tests.mobility_swap_fixtures import capture_generated

    request = swap_request(tmp_path)
    inputs, aggregates, _ = capture_generated(tmp_path / "generated", monkeypatch)
    metadata = request.metadata
    upstream = request.source.upstream
    if plant == "seed":
        metadata = replace(metadata, seed="SYN-different")
    if plant == "upstream":
        upstream = ()
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        swap.write_generated_movement(
            inputs,
            aggregates,
            metadata,
            request.output,
            request.catalogue,
            request.register_file,
            request.fc_register_file,
            request.nationality_groups,
            upstream,
        )
    assert not request.output.exists()


def test_joined_producers_bind_both_inventories(tmp_path, monkeypatch):
    from eii_custodian.mobility.swap import (
        inject_movement_swap,
        verify_adapter_manifest,
    )

    request = swap_request(tmp_path / "swap")
    swap = inject_movement_swap(request)
    generated, _, _, _ = write_generated(request, tmp_path / "generated", monkeypatch)
    for result, origin, producer in (
        (swap, "synthetic", "movement_swap_fixture"),
        (generated, "simulated", "mobility_cpu"),
    ):
        verify_adapter_manifest(result.output)
        sidecar = json.loads(result.adapter_manifest.read_text())
        assert sidecar["origin"] == origin
        assert sidecar["generator_name"] == producer
        assert sidecar["generator_version"] == "1"
        assert sidecar["provenance"] == origin.capitalize()
        assert sidecar["method"] and sidecar["method_version"]
        rows = read_tables(result.bundle)
        assert set(rows) == set(sidecar["tables"]) == set(feed.TABLES)
        assert set(sidecar["files"]) == set(tree_bytes(result.bundle))
        for name, binding in sidecar["tables"].items():
            assert binding["sha256"] == sha(
                (result.bundle / f"{name}.csv").read_bytes()
            )
            assert binding["key_fields"] == list(KEYS[name])
            assert binding["row_count"] == len(rows[name])
            assert all(
                all(row[key] == value for key, value in feed.MARKS.items())
                for row in rows[name]
            )
            if result is swap or name.startswith("presence"):
                assert binding["row_count"] == VOLUMES[name]
        for name, digest in sidecar["files"].items():
            assert digest == sha((result.bundle / name).read_bytes())
    source = json.loads(swap.adapter_manifest.read_text())["source"]
    assert {row["source_id"] for row in source["tables"]} == {
        "SYN-MOV-PRESENCE",
        "SYN-MOV-OD",
    }
    assert source["tables"] == [
        {"name": entry.name, "source_id": entry.source_id, "sha256": entry.sha256}
        for entry in request.source.tables
    ]
    assert source["publisher"] == request.marker.generator_name
    assert source["licence"] == "fixture"
    assert source["retrieval_date"] == request.source.retrieval_date


def test_joined_stage_order_and_objects(tmp_path, monkeypatch):
    from eii_custodian.conformance.feed import check_feed
    from eii_custodian.mobility import feed, finalize, panel, swap

    assert feed.check_feed is check_feed
    assert finalize.retain_feeds is panel.retain_feeds
    assert swap.finalize_aggregates is finalize.finalize_aggregates
    assert swap.write_feed is feed.write_feed
    calls = []
    for module, name in (
        (swap, "finalize_aggregates"),
        (finalize, "retain_feeds"),
        (finalize, "_situations"),
        (swap, "write_feed"),
        (feed, "check_feed"),
    ):
        real = getattr(module, name)

        def record(*args, _real=real, _name=name, **kwargs):
            calls.append((_name, args))
            return _real(*args, **kwargs)

        monkeypatch.setattr(module, name, record)
    request = swap_request(tmp_path / "swap")
    _, inputs, aggregates, _ = write_generated(
        request, tmp_path / "generated", monkeypatch
    )
    stages = [
        "finalize_aggregates",
        "retain_feeds",
        "_situations",
        "write_feed",
        "check_feed",
    ]
    assert [name for name, _ in calls[-5:]] == stages
    assert calls[-5][1][0] is inputs
    assert calls[-5][1][1] is aggregates
    assert calls[-4][1][0] is aggregates.presence
    assert calls[-4][1][1] is aggregates.flows
    calls.clear()
    swap.inject_movement_swap(request)
    assert [name for name, _ in calls] == stages
    assert calls[0][1][1].presence is calls[1][1][0]
    assert calls[0][1][1].flows is calls[1][1][1]
    assert calls[0][1][1].aggregate_splits.presence is calls[1][1][2]
    assert calls[0][1][1].aggregate_splits.flows is calls[1][1][3]
    assert calls[1][1][-1] == request.inputs.gate.export_parameter_set
    assert calls[-1][1][1:] == (
        feed.CONTRACT,
        request.register_file,
        request.fc_register_file,
        request.catalogue,
        None,
        request.nationality_groups,
    )


@given(places=st.integers(min_value=30, max_value=390))
def test_split_totals_do_not_round_away_small_disagreements(places):
    from eii_custodian.mobility.models import FlowCount, SplitCount

    flow = FlowCount(71, 71, "weekday", False, 0, 20, Decimal(200))
    rows = tuple(
        SplitCount(None, 71, 71, "weekday", False, 0, kind, value, Decimal(200), 20)
        for kind, value in (
            ("age_band", "other"),
            ("gender", "female"),
            ("nationality_group", "group_alpha"),
        )
    )
    finalize._split_totals((), (flow,), (), rows)
    small = replace(
        rows[1], split_value="male", panel_devices=0, count=Decimal(f"1e-{places}")
    )
    with pytest.raises(MobilityRefusal, match=r"^split_total_mismatch$"):
        finalize._split_totals((), (flow,), (), (*rows, small))


def test_duplicate_origin_in_sidecar_is_refused(tmp_path):
    output = swap.inject_movement_swap(swap_request(tmp_path))
    sidecar = output.adapter_manifest
    # The original origin still comes last and the old binding would still match.
    sidecar.write_text('{"origin":"public",' + sidecar.read_text()[1:])
    with pytest.raises(MobilityRefusal, match=r"^adapter_manifest$"):
        swap.verify_adapter_manifest(output.output)


def test_source_table_cannot_carry_a_join_key(tmp_path):
    from dataclasses import dataclass

    @dataclass(frozen=True)
    class JoinedTable(swap.InputTable):
        worker_id: str = "SYN-worker"

    request = swap_request(tmp_path)
    first, *rest = request.source.tables
    tables = (JoinedTable(first.name, first.source_id, first.sha256), *rest)
    source = replace(request.source, tables=tables)
    with pytest.raises(MobilityRefusal, match=r"^source_identity$"):
        swap.inject_movement_swap(replace(request, source=source))
    assert not request.output.exists()


def test_malformed_row_is_refused_before_hashing(tmp_path, monkeypatch):
    request = swap_request(tmp_path)
    rows = request.tables["od_hourly"]
    tables = {**request.tables, "od_hourly": (b"SYN-malformed", *rows[1:])}
    real = swap._bytes

    def observe(value):
        assert value is not tables["od_hourly"], "malformed row reached hashing"
        return real(value)

    monkeypatch.setattr(swap, "_bytes", observe)
    with pytest.raises(MobilityRefusal, match=r"^aggregate_schema$"):
        swap.inject_movement_swap(replace(request, tables=tables))
    assert not request.output.exists()


@pytest.mark.parametrize("level", ["context", "count", "splits", "split"])
def test_extra_field_on_typed_handoff(tmp_path, level):
    inputs, aggregates = swap._decode(swap_request(tmp_path))
    splits = aggregates.aggregate_splits

    def joined(row):
        class Joined(type(row)):
            worker_id = "SYN-worker"

        return Joined(**vars(row))

    if level == "context":
        inputs = joined(inputs)
    if level == "count":
        first, *rest = aggregates.presence
        aggregates = replace(aggregates, presence=(joined(first), *rest))
    if level == "splits":
        aggregates = replace(aggregates, aggregate_splits=joined(splits))
    if level == "split":
        first, *rest = splits.flows
        splits = replace(splits, flows=(joined(first), *rest))
        aggregates = replace(aggregates, aggregate_splits=splits)
    with pytest.raises(MobilityRefusal, match=r"^person_row$"):
        finalize.finalize_aggregates(inputs, aggregates)


def test_malformed_slot_with_all_required_events(tmp_path):
    from custodian.tests.test_mobility_finalizer import fixture_aggregates

    inputs, aggregates = fixture_aggregates(tmp_path)
    extra = ("weekday", "regular", 48, "visitor")
    with pytest.raises(MobilityRefusal, match=r"^event_slot_missing$"):
        finalize.finalize_aggregates(
            inputs, replace(aggregates, computed=aggregates.computed | {extra})
        )


def test_one_missing_grid_key(tmp_path):
    from custodian.tests.test_mobility_finalizer import fixture_aggregates

    inputs, aggregates = fixture_aggregates(tmp_path)
    grid = dict(aggregates.event_grid)
    del grid["national_day", "visitor", 0]
    with pytest.raises(MobilityRefusal, match=r"^event_slot_missing$"):
        finalize.finalize_aggregates(inputs, replace(aggregates, event_grid=grid))
