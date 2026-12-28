"""Current generator byte identity and shared active-set omission (S4-T17)."""

import json
from dataclasses import replace
from decimal import Decimal

import pytest
from custodian.tests.mobility_fixtures import (
    GROUPS,
    RULES,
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

from eii_custodian.mobility import feed, finalize, swap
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


def _fingerprints(request, directory):
    build = build_presence(request)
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
    return files, result_digest(build)


# Measured before extraction. The cube also holds means that are absent from CSV.
BASE = {
    ("A", "fixture-seed"): (
        {
            "coverage.json": "2eb4ce0464f93d115ab30786d27cf3d3223d4518e7cc9567b24f3604793fc21e",
            "feed_manifest.json": "6c365a883f2b19f68fd0356bc43c506c1772c04cf0d2cae366fce4c442beb15d",
            "od_hourly.csv": "e5ed0969c1e5f0ed0202e6a5ff01a90385fc3522c5bc71db2c1d0470752b0c7c",
            "od_split_hourly.csv": "8d1ede68a7161a9b88d6a78ce15323b6f54bc5250974ace7f4f40ea0f8d26581",
            "presence_hourly.csv": "a25fcb4abe867987db1d42be3b83afd9988953428f959ffda091d1ec6f6577dd",
            "presence_split_hourly.csv": "5f1095c4367025317ead055e54c47aa52b0067ec7e33ba91f7afa915847923bc",
        },
        "021d8a6e764e4afa9fa64831469dc5bdbfb4ab3ae1213b929f9fd52dfd4939a0",
    ),
    ("A", "SYN-next-seed"): (
        {
            "coverage.json": "a7e504b6ba84c99240e99efb4f19b98ea7aa6955d501e4a74c45eaa887428bce",
            "feed_manifest.json": "a7e2e1d23dfc78955228c6b3177a65640143f8bc6312785fc2412afe6519b1ac",
            "od_hourly.csv": "493504dcf35973b5c7e4b4c4fbd5297d898c47b6bf085db2b10d986d8548a84a",
            "od_split_hourly.csv": "aa374bac4280e08e1664d83f55e1fc8770a755e67ea8c6c5b288641b2fd18897",
            "presence_hourly.csv": "bbae29024271139ebca0a3c8c434b18d4aa1b074a223724e82dfbc17f1301b66",
            "presence_split_hourly.csv": "78211883f32dd1f07fdfa438b4c7e39f985a5588cbf0a919a82f1f539bad9553",
        },
        "ddb06bf1a1840039c19aa06eb1f73fdc6cce88d4596ecea08110a855c98035f6",
    ),
    ("B", "fixture-seed"): (
        {
            "coverage.json": "bb6469bb422bc5d0eb4b419507aa7db0c26f4c3b7b353102a21909f8699d16c8",
            "feed_manifest.json": "2b52e7740d0e28e67f4d85f370d0fd19e632eec7e2b221b112af6d4836ca58cb",
            "od_hourly.csv": "bfde3b00c0271006df1e2c669c1be87b0100373f81519b4c920be93287e863e6",
            "od_split_hourly.csv": "a4d5878de4161299e80677023ff80250fef537bc9abbc55ce8e167f522c3b848",
            "presence_hourly.csv": "a25fcb4abe867987db1d42be3b83afd9988953428f959ffda091d1ec6f6577dd",
            "presence_split_hourly.csv": "5f1095c4367025317ead055e54c47aa52b0067ec7e33ba91f7afa915847923bc",
        },
        "725171702def0b0ac52e15d2588a6c3e9d99f2b2bdd6988b83a07cc902ac7c50",
    ),
    ("B", "SYN-next-seed"): (
        {
            "coverage.json": "bb6469bb422bc5d0eb4b419507aa7db0c26f4c3b7b353102a21909f8699d16c8",
            "feed_manifest.json": "9ae182bd450085ff306ef806706d6f0a3dfd68ec1387951907de38e98045e54e",
            "od_hourly.csv": "2ea7753480f721fde8d224e926998529edf75c830fd66c10e207b7f4a044a8dc",
            "od_split_hourly.csv": "ec1136fae84a57d33e6ef7315a8854df16f5e30d9984007ff5dadc888604b882",
            "presence_hourly.csv": "bbae29024271139ebca0a3c8c434b18d4aa1b074a223724e82dfbc17f1301b66",
            "presence_split_hourly.csv": "78211883f32dd1f07fdfa438b4c7e39f985a5588cbf0a919a82f1f539bad9553",
        },
        "ca068b2f0b253eec473766379fe8e569bda476413be2a4e80684cc6bf6fb9138",
    ),
}


@pytest.mark.parametrize("parameter_set,seed", BASE)
def test_joined_generator_files_and_cube(tmp_path, monkeypatch, parameter_set, seed):
    calls = []
    real = finalize.finalize_aggregates

    def record(inputs, aggregates):
        assert type(aggregates) is HourlyAggregates
        result = real(inputs, aggregates)
        calls.append(result.parameter_set)
        return result

    monkeypatch.setattr(finalize, "finalize_aggregates", record)
    request = _request(tmp_path, seed, parameter_set)
    files, cube = _fingerprints(request, tmp_path)
    assert calls == [parameter_set]
    expected_files, expected_cube = BASE[parameter_set, seed]
    assert files == expected_files
    assert cube == expected_cube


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
