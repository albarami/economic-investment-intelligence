"""S4-T17 M1-M7: source substitution, planted refusals, real CPU replay."""

import json
from dataclasses import replace
from decimal import Decimal

import pytest
from custodian.tests.mobility_swap_fixtures import (
    KEYS,
    VOLUMES,
    capture_generated,
    change_row,
    change_table,
    read_tables,
    sha,
    swap_request,
    tree_bytes,
    write_generated,
)

from eii_custodian.mobility.models import MobilityRefusal


def inject(request):
    from eii_custodian.mobility.swap import inject_movement_swap

    return inject_movement_swap(request)


def _rebind_adapter(result, sidecar):
    sidecar.pop("binding_sha256", None)
    payload = json.dumps(sidecar, sort_keys=True, separators=(",", ":")) + "\n"
    sidecar["binding_sha256"] = sha(payload.encode("utf-8"))
    result.adapter_manifest.write_text(json.dumps(sidecar), encoding="utf-8")


def _digits(length, arabic=False):
    return ("\u0664" if arabic else "4") * length


def _identifier_request(request, location, value):
    if location == "split_value":

        def mutate(rows):
            index = next(
                index
                for index, row in enumerate(rows)
                if row["split_kind"] == "nationality_group"
                and row["split_value"] == "group_alpha"
            )
            rows[index] = {**rows[index], "split_value": value}
            return rows

        return change_table(request, "presence_split_hourly", mutate)
    if location == "seed":
        from eii_custodian.mobility.swap import context_identity

        metadata = replace(request.metadata, seed=value)
        inputs = replace(request.inputs, seed=value)
        source = replace(
            request.source, context_sha256=context_identity(inputs, metadata)
        )
        return replace(request, metadata=metadata, inputs=inputs, source=source)
    if location == "source_id":
        first, *rest = request.source.tables
        source = replace(
            request.source,
            tables=(replace(first, source_id=value), *rest),
        )
        return replace(request, source=source)
    raise AssertionError(location)


def test_m1_fields_volumes_keys_profiles_and_unchanged_values(tmp_path):
    request = swap_request(tmp_path)
    result = inject(request)
    assert result.conformance.verdict == "pass"
    assert result.conformance.entries == ()
    tables = read_tables(result.bundle)
    for name, rows in tables.items():
        assert len(rows) == VOLUMES[name]
        assert len({tuple(row[k] for k in KEYS[name]) for row in rows}) == len(rows)
        assert sorted(rows, key=lambda row: tuple(row.items())) == sorted(
            request.tables[name], key=lambda row: tuple(row.items())
        )
    assert not result.build.half_hours
    assert (
        not result.build.event_grid
    )  # Hourly imports do not invent half-hour diagnostics.


@pytest.mark.parametrize("table", VOLUMES)
@pytest.mark.parametrize(
    "plant",
    [
        "extra",
        "ragged",
        "reordered",
        "duplicate",
        "overflow",
        "empty",
        "missing_hour",
        "missing_profile",
    ],
)
def test_m1_contract_and_volume_plants(tmp_path, table, plant):
    request = swap_request(tmp_path)

    def mutate(rows):
        if plant == "extra":
            rows[0]["unknown_field"] = "SYN-unknown"
        if plant == "ragged":
            rows[0].pop(next(iter(rows[0])))
        if plant == "reordered":
            rows[0] = dict(reversed(tuple(rows[0].items())))
        if plant in {"duplicate", "overflow"}:
            rows.append(dict(rows[0]))
        if plant == "empty":
            rows = []
        if plant == "missing_hour":
            rows = [row for row in rows if row["hour"] != "0"]
        if plant == "missing_profile":
            rows = [row for row in rows if row["day_type"] != "match_day"]
        return rows

    request = change_table(request, table, mutate)
    if plant == "duplicate":
        request = replace(
            request, row_ceilings={**request.row_ceilings, table: VOLUMES[table] + 1}
        )
    reason = {
        "extra": "aggregate_schema",
        "ragged": "aggregate_schema",
        "reordered": "aggregate_schema",
        "duplicate": "duplicate_aggregate",
        "overflow": "volume_envelope",
        "empty": "volume_envelope",
        "missing_hour": "profile_coverage",
        "missing_profile": "profile_coverage",
    }[plant]
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        inject(request)
    assert not request.output.exists()


@pytest.mark.parametrize("plant", ["omitted", "fifth", "ceiling_keys"])
def test_m1_table_inventory_plants(tmp_path, plant):
    request = swap_request(tmp_path)
    tables = dict(request.tables)
    ceilings = dict(request.row_ceilings)
    if plant == "omitted":
        tables.pop("presence_hourly")
        ceilings.pop("presence_hourly")
    if plant == "fifth":
        tables["person_trips"] = ()
        ceilings["person_trips"] = 0
    if plant == "ceiling_keys":
        ceilings.pop("od_hourly")
    request = replace(request, tables=tables, row_ceilings=ceilings)
    with pytest.raises(MobilityRefusal, match=r"^table_inventory$"):
        inject(request)
    assert not request.output.exists()


def test_m1_one_missing_segment_reaches_key_coverage(tmp_path):
    request = change_table(
        swap_request(tmp_path), "presence_hourly", lambda rows: rows[1:]
    )
    with pytest.raises(MobilityRefusal, match=r"^key_coverage$"):
        inject(request)
    assert not request.output.exists()


@pytest.mark.parametrize(
    "changes",
    [
        {"cell": "999"},
        {"cell": "71"},
        {"cell": True},
        {"hour": "24"},
        {"hour": "0.5"},
        {"day_type": "dated-day"},
        {"summer": "yes"},
        {"expansion_factor": "0.5"},
        {"expansion_factor": "NaN"},
        {"expansion_factor": "5.0000"},
        {"expanded_presence": "-1"},
        {"expanded_presence": "Infinity"},
        {"panel_devices": "-1"},
        {"panel_devices": "1.5"},
        {"observation_start": "2026-02-01"},
        {"observation_end": "2026-01-30"},
    ],
)
def test_m1_value_plants(tmp_path, changes):
    request = change_row(swap_request(tmp_path), **changes)
    reason = "aggregate_schema"
    if changes.get("cell") in ("999", "71"):
        reason = "key_coverage"
    if (
        changes.get("expansion_factor") in ("0.5", "5.0000")
        or changes.get("expanded_presence") == "-1"
    ):
        reason = "expansion_factor"
    if "observation_start" in changes or "observation_end" in changes:
        reason = "observation_window"
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        inject(request)
    assert not request.output.exists()


def test_m1_summer_event_plant(tmp_path):
    request = change_table(
        swap_request(tmp_path),
        "od_hourly",
        lambda rows: [
            {**row, "summer": "true"} if row["day_type"] == "match_day" else row
            for row in rows
        ],
    )
    with pytest.raises(MobilityRefusal, match=r"^profile_coverage$"):
        inject(request)


@pytest.mark.parametrize(
    "plant",
    [
        "origin",
        "name",
        "version",
        "method",
        "method_version",
        "hash",
        "context",
        "source_id",
        "lock",
    ],
)
def test_m2_missing_or_broken_lineage_refuses_before_writer(tmp_path, plant):
    request = swap_request(tmp_path)
    if plant in {"origin", "name", "version"}:
        field = {
            "origin": "origin",
            "name": "generator_name",
            "version": "generator_version",
        }[plant]
        request = replace(request, marker=replace(request.marker, **{field: ""}))
    if plant in {"method", "method_version"}:
        request = replace(request, source=replace(request.source, **{plant: ""}))
    if plant in {"hash", "source_id"}:
        first, *rest = request.source.tables
        first = replace(
            first, **({"sha256": "0" * 64} if plant == "hash" else {"source_id": ""})
        )
        request = replace(
            request, source=replace(request.source, tables=(first, *rest))
        )
    if plant in {"context", "lock"}:
        request = replace(
            request, source=replace(request.source, context_sha256="0" * 64)
        )
    reason = (
        "origin_marker" if plant in {"origin", "name", "version"} else "source_identity"
    )
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        inject(request)
    assert not request.output.exists()


@pytest.mark.parametrize("stage", ["retention", "checker", "manifest"])
def test_m4_planted_stage_refusal_is_never_bypassed(tmp_path, monkeypatch, stage):
    from eii_custodian.mobility import feed, finalize, swap

    request = swap_request(tmp_path)

    def refuse(*args, **kwargs):
        raise MobilityRefusal("planted_stage_refusal")

    module, name = {
        "retention": (finalize, "retain_feeds"),
        "checker": (feed, "check_feed"),
        "manifest": (swap, "verify_adapter_manifest"),
    }[stage]
    monkeypatch.setattr(module, name, refuse)
    with pytest.raises(MobilityRefusal, match=r"^planted_stage_refusal$"):
        inject(request)
    assert not request.output.exists()


def test_m4_existing_output_is_never_overwritten(tmp_path):
    request = swap_request(tmp_path)
    request.output.mkdir()
    with pytest.raises(MobilityRefusal, match=r"^file_inventory$"):
        inject(request)
    assert not (request.output / "bundle").exists()


@pytest.mark.parametrize("table", ["presence_split_hourly", "od_split_hourly"])
@pytest.mark.parametrize(
    "plant",
    [
        "cross",
        "unknown_value",
        "share",
        "segment",
        "negative",
        "nonfinite",
        "panel_sum",
        "count_sum",
        "orphan",
        "small_omitted",
    ],
)
def test_m5_only_closed_one_way_complete_splits(tmp_path, table, plant):
    request = swap_request(tmp_path)
    changes = {
        "cross": {"split_kind": "age_band*gender"},
        "unknown_value": {"split_value": "SYN-unknown"},
        "share": {"share": "0.5"},
        "segment": {"segment": "visitor"},
        "negative": {"count": "-1"},
        "nonfinite": {"count": "NaN"},
        "panel_sum": {"panel_devices": "99"},
        "count_sum": {"count": "999.00"},
        "orphan": {("cell" if table.startswith("presence") else "origin_cell"): "999"},
    }
    if plant == "small_omitted":
        request = change_table(
            request,
            table,
            lambda rows: [
                row
                for row in rows
                if not (row["split_kind"] == "gender" and row["split_value"] == "male")
            ],
        )
    else:
        request = change_row(request, table, **changes[plant])
    reason = {
        "cross": "aggregate_schema",
        "unknown_value": "split_shape",
        "share": "aggregate_schema",
        "segment": "aggregate_schema",
        "negative": "split_shape",
        "nonfinite": "aggregate_schema",
        "panel_sum": "split_total_mismatch",
        "count_sum": "split_total_mismatch",
        "orphan": "split_total_mismatch",
        "small_omitted": "split_total_mismatch",
    }[plant]
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        inject(request)
    assert not request.output.exists()


def test_m5_small_splits_and_person_trip_units_survive(tmp_path):
    result = inject(swap_request(tmp_path))
    assert any(row.panel_devices == 3 for row in result.build.presence_splits)
    assert any(row.panel_devices == 1 for row in result.build.flow_splits)
    assert {row.expanded for row in result.build.flows} == {Decimal("400.00")}
    assert {
        row.count for row in result.build.flow_splits if row.split_kind == "gender"
    } == {Decimal("4.00"), Decimal("396.00")}


@pytest.mark.parametrize(
    "column",
    [
        "person_id",
        "device_id",
        "trip_id",
        "sequence",
        "worker_id",
        "residence_id",
        "company_id",
        "purpose",
        "trajectory",
        "minute",
        "payload",
        "opaque_record_key",
    ],
)
@pytest.mark.parametrize("table", VOLUMES)
def test_m6_no_person_or_joining_column_reaches_writer(tmp_path, table, column):
    request = change_row(swap_request(tmp_path), table, **{column: "SYN-forbidden"})
    with pytest.raises(MobilityRefusal, match=r"^aggregate_schema$"):
        inject(request)
    assert not request.output.exists()


@pytest.mark.parametrize(
    "value",
    ["SYN-person", "SYN-worker", {"worker_id": "SYN-worker"}, "4" * 8, "5" * 11],
)
def test_m6_disguised_and_nested_identifiers_refuse(tmp_path, value):
    request = change_row(swap_request(tmp_path), cell=value)
    reason = (
        "identifier_value"
        if isinstance(value, str) and value.isdigit()
        else "aggregate_schema"
    )
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        inject(request)
    assert not request.output.exists()


def test_m6_decimal_count_with_eight_integer_digits_is_admitted(tmp_path):
    request = swap_request(tmp_path)
    parent = request.tables["presence_hourly"][0]
    expanded = Decimal("1" + "0" * 7 + ".00")
    panel = Decimal(1000)
    factor = expanded / panel

    def enlarge(rows):
        return [
            (
                {
                    **row,
                    "expanded_presence": f"{expanded:.2f}",
                    "panel_devices": str(panel),
                    "expansion_factor": f"{factor:.4f}",
                }
                if all(
                    row[key] == parent[key]
                    for key in ("cell", "day_type", "summer", "hour")
                )
                else row
            )
            for row in rows
        ]

    request = change_table(request, "presence_hourly", enlarge)

    def resize(rows):
        resized = []
        for row in rows:
            if all(
                row[key] == parent[key]
                for key in ("cell", "day_type", "summer", "hour")
            ):
                row = {
                    **row,
                    "count": f"{Decimal(row['count']) * Decimal(25000):.2f}",
                    "panel_devices": str(Decimal(row["panel_devices"]) * 10),
                }
            resized.append(row)
        return resized

    request = change_table(request, "presence_split_hourly", resize)
    assert inject(request).conformance.verdict == "pass"


@pytest.mark.parametrize("location", ["split_value", "seed", "source_id"])
@pytest.mark.parametrize("length", [8, 11])
@pytest.mark.parametrize("arabic", [False, True])
def test_m6_identifier_runs_cover_rows_metadata_and_lineage(
    tmp_path, location, length, arabic
):
    request = _identifier_request(
        swap_request(tmp_path), location, _digits(length, arabic=arabic)
    )
    with pytest.raises(MobilityRefusal, match=r"^identifier_value$"):
        inject(request)
    assert not request.output.exists()


@pytest.mark.parametrize("register_field", ["register_file", "fc_register_file"])
def test_m6_register_numbers_are_normalised_collision_tokens(tmp_path, register_field):
    request = swap_request(tmp_path)
    number = "SYN-REGISTER-NUMBER"
    getattr(request, register_field).write_text(
        f"registration_number\n{number}\n", encoding="utf-8"
    )
    request = _identifier_request(request, "split_value", number)
    with pytest.raises(MobilityRefusal, match=r"^identifier_value$"):
        inject(request)
    assert not request.output.exists()


@pytest.mark.parametrize("location", ["split_value", "seed", "source_id"])
def test_m6_forbidden_tokens_normalise_case_and_spaces(tmp_path, location):
    request = replace(
        swap_request(tmp_path),
        forbidden_tokens=frozenset({" GrOuP _ AlPhA "}),
    )
    request = _identifier_request(request, location, "group_alpha")
    with pytest.raises(MobilityRefusal, match=r"^identifier_value$"):
        inject(request)
    assert not request.output.exists()


@pytest.mark.parametrize("location", ["seed", "upstream_source_id"])
def test_m6_generated_metadata_and_lineage_identifier_plants(
    tmp_path, monkeypatch, location
):
    from eii_custodian.mobility import swap

    request = swap_request(tmp_path / "request")
    inputs, aggregates, _ = capture_generated(tmp_path / "events", monkeypatch)
    metadata = request.metadata
    upstream = request.source.upstream
    value = _digits(8, arabic=True)
    if location == "seed":
        metadata = replace(metadata, seed=value)
        inputs = replace(inputs, seed=value)
    else:
        upstream = (replace(upstream[0], source_id=value), *upstream[1:])
    output = tmp_path / "generated-output"
    with pytest.raises(MobilityRefusal, match=r"^identifier_value$"):
        swap.write_generated_movement(
            inputs,
            aggregates,
            metadata,
            output,
            request.catalogue,
            request.register_file,
            request.fc_register_file,
            request.nationality_groups,
            upstream,
        )
    assert not output.exists()


def test_m7_single_cpu_path_full_inventory_repeats(tmp_path, monkeypatch):
    from eii_custodian.mobility.swap import verify_adapter_manifest

    first = swap_request(tmp_path / "first")
    second = swap_request(tmp_path / "second")
    for a, b in (
        (inject(first), inject(second)),
        (
            write_generated(first, tmp_path / "gen-a", monkeypatch)[0],
            write_generated(second, tmp_path / "gen-b", monkeypatch)[0],
        ),
    ):
        left, right = tree_bytes(a.output), tree_bytes(b.output)
        assert left == right
        assert len(left) == 7 and all(left.values())
        verify_adapter_manifest(a.output)
        verify_adapter_manifest(b.output)


def test_m7_default_generator_and_direct_cpu_finalization_match(tmp_path, monkeypatch):
    from eii_custodian.mobility.feed import write_feed

    request = swap_request(tmp_path / "swap")
    written, _, _, default_build = write_generated(
        request, tmp_path / "generated", monkeypatch
    )
    default_bundle = tmp_path / "default-bundle"
    write_feed(
        default_build,
        default_bundle,
        request.metadata,
        request.catalogue,
        request.register_file,
        request.fc_register_file,
        request.nationality_groups,
    )
    assert tree_bytes(written.bundle) == tree_bytes(default_bundle)


@pytest.mark.parametrize(
    "plant",
    [
        "binding",
        "changed",
        "missing",
        "extra",
        "seed",
        "contract_revision",
        "method",
        "method_empty",
        "method_version",
        "method_version_empty",
        "context",
        "source_tables",
        "upstream",
        "marker",
        "record_binding",
        "table_hash",
        "lock",
        "ordering",
    ],
)
def test_m7_stale_bindings_and_inventory_plants(tmp_path, monkeypatch, plant):
    from eii_custodian.mobility import swap

    result = inject(swap_request(tmp_path))
    sidecar = json.loads(result.adapter_manifest.read_text())
    rebind = True
    if plant == "binding":
        sidecar["seed"] = "SYN-new-seed"
        rebind = False
    if plant == "changed":
        (result.bundle / "od_hourly.csv").write_bytes(b"SYN-changed\n")
    if plant == "missing":
        (result.bundle / "od_hourly.csv").unlink()
    if plant == "extra":
        (result.bundle / "unexpected.csv").write_bytes(b"SYN-extra\n")
    if plant == "ordering":
        path = result.bundle / "od_hourly.csv"
        lines = path.read_bytes().splitlines(keepends=True)
        path.write_bytes(b"".join([lines[0], *reversed(lines[1:])]))
    if plant == "seed":
        sidecar["seed"] = "SYN-new-seed"
    if plant == "contract_revision":
        sidecar["contract_revision"] = "SYN-other"
    if plant == "method":
        sidecar["method"] = "SYN-stale-method"
    if plant == "method_empty":
        sidecar["method"] = ""
    if plant == "method_version":
        sidecar["method_version"] = "SYN-stale-version"
    if plant == "method_version_empty":
        sidecar["method_version"] = ""
    if plant == "context":
        sidecar["context_sha256"] = "0" * 64
    if plant == "source_tables":
        sidecar["source"]["tables"] = sidecar["source"]["tables"][:-1]
    if plant == "upstream":
        sidecar["source"]["upstream"] = []
    if plant == "marker":
        sidecar["origin"] = "simulated"
    if plant == "record_binding":
        sidecar["tables"]["od_hourly"]["key_fields"] = ["worker_id"]
    if plant == "table_hash":
        manifest_path = result.bundle / "feed_manifest.json"
        manifest = json.loads(manifest_path.read_text())
        entry = next(row for row in manifest["tables"] if row["name"] == "od_hourly")
        entry["sha256"] = "0" * 64
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        sidecar["files"]["feed_manifest.json"] = sha(manifest_path.read_bytes())
        sidecar["tables"]["od_hourly"]["sha256"] = "0" * 64
    if plant == "lock":
        monkeypatch.setattr(swap, "_lock_sha", lambda: "0" * 64)
    if rebind and plant not in {"changed", "missing", "extra", "ordering", "lock"}:
        _rebind_adapter(result, sidecar)
    else:
        result.adapter_manifest.write_text(json.dumps(sidecar), encoding="utf-8")
    reason = {
        "binding": "adapter_binding",
        "changed": "file_hash",
        "missing": "file_inventory",
        "extra": "file_inventory",
        "record_binding": "record_binding",
        "table_hash": "table_hash",
        "ordering": "file_hash",
    }.get(plant, "adapter_binding")
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        swap.verify_adapter_manifest(result.output)


@pytest.mark.parametrize("plant", ["generator_version", "method_version"])
def test_m7_generated_versions_are_bound(tmp_path, monkeypatch, plant):
    from eii_custodian.mobility.swap import verify_adapter_manifest

    request = swap_request(tmp_path / "request")
    result, *_ = write_generated(request, tmp_path / "generated", monkeypatch)
    sidecar = json.loads(result.adapter_manifest.read_text())
    stale = "SYN-stale-version"
    if plant == "generator_version":
        sidecar["generator_version"] = stale
        sidecar["source"]["producer"]["generator_version"] = stale
    else:
        sidecar["method_version"] = stale
        sidecar["source"]["method_version"] = stale
    _rebind_adapter(result, sidecar)
    with pytest.raises(MobilityRefusal, match=r"^adapter_binding$"):
        verify_adapter_manifest(result.output)


def test_m7_stale_seed_refuses_but_declared_seed_is_valid(tmp_path):
    from eii_custodian.mobility.swap import context_identity

    request = swap_request(tmp_path)
    metadata = replace(request.metadata, seed="SYN-next-seed")
    with pytest.raises(MobilityRefusal, match=r"^source_identity$"):
        inject(replace(request, metadata=metadata))
    changed = replace(
        request, metadata=metadata, inputs=replace(request.inputs, seed=metadata.seed)
    )
    changed = replace(
        changed,
        source=replace(
            changed.source, context_sha256=context_identity(changed.inputs, metadata)
        ),
    )
    assert inject(changed).conformance.verdict == "pass"


def test_m2_upstream_chain_and_attribution_are_required(tmp_path):
    request = swap_request(tmp_path)
    for field, bad in (
        ("publisher", ""),
        ("licence", ""),
        ("retrieval_date", ""),
        ("upstream", ()),
    ):
        with pytest.raises(MobilityRefusal, match=r"^source_identity$"):
            inject(replace(request, source=replace(request.source, **{field: bad})))
    assert not request.output.exists()


def test_m7_actual_changed_lock_refuses_stale_context(tmp_path, monkeypatch):
    from eii_custodian.mobility import swap

    request = swap_request(tmp_path)
    monkeypatch.setattr(swap, "_lock_sha", lambda: "0" * 64)
    with pytest.raises(MobilityRefusal, match=r"^source_identity$"):
        inject(request)
    assert not request.output.exists()


def test_m6_collision_reference_is_refused(tmp_path):
    request = swap_request(tmp_path)
    with pytest.raises(MobilityRefusal, match=r"^identifier_value$"):
        inject(replace(request, forbidden_tokens=frozenset({"group_alpha"})))
    assert not request.output.exists()


def test_m4_imported_splits_never_call_a_draw(tmp_path, monkeypatch):
    from eii_custodian.mobility import feed, finalize

    request = swap_request(tmp_path)

    def forbidden(*args, **kwargs):
        raise AssertionError("imported source must not be redrawn")

    monkeypatch.setattr(finalize, "split_cells", forbidden)
    monkeypatch.setattr(feed, "draw_panel_devices", forbidden)
    assert inject(request).conformance.verdict == "pass"


@pytest.mark.parametrize(
    "parameter_set, panel, kept",
    [("A", 19, False), ("A", 20, True), ("B", 25, False), ("B", 30, True)],
)
def test_m4_imported_counts_use_the_active_minimum(
    tmp_path, parameter_set, panel, kept
):
    """No feed-floor substitution for set B, and no small-split omission."""
    from eii_custodian.mobility import swap

    request = swap_request(tmp_path)
    inputs, aggregates = swap._decode(request)
    presence = tuple(
        replace(row, panel_devices=panel, expanded=Decimal(panel * 4))
        for row in aggregates.presence
    )
    flows = tuple(
        replace(row, panel_devices=panel, expanded=Decimal(panel * 4))
        for row in aggregates.flows
    )

    def resize(rows, parent_multiplier):
        groups = {}

        def key(row):
            return (
                row.cell,
                row.origin_cell,
                row.destination_cell,
                row.day_type,
                row.summer,
                row.hour,
                row.split_kind,
            )

        for row in rows:
            groups.setdefault(key(row), []).append(row)
        found = []
        for row in rows:
            # Each fixture kind sums to the same parent. Allocate only the panel
            # integers; split count values retain their independently supplied mix.
            group = groups[key(row)]
            index = group.index(row)
            allocated = [0] * len(group)
            allocated[-1] = panel * parent_multiplier
            count = row.count * Decimal(panel) / 100
            found.append(replace(row, count=count, panel_devices=allocated[index]))
        return tuple(found)

    imports = replace(
        aggregates.aggregate_splits,
        presence=resize(aggregates.aggregate_splits.presence, 3),
        flows=resize(aggregates.aggregate_splits.flows, 1),
    )
    inputs = replace(
        inputs,
        gate=replace(inputs.gate, export_parameter_set=parameter_set),
    )
    result = swap.finalize_aggregates(
        inputs,
        replace(aggregates, presence=presence, flows=flows, aggregate_splits=imports),
    )
    assert bool(result.presence) is kept
    assert bool(result.flows) is kept
    assert bool(result.presence_splits) is kept
    assert bool(result.flow_splits) is kept
    if kept:
        assert any(row.panel_devices == 0 for row in result.presence_splits)
    else:
        assert result.withheld_presence_rows == VOLUMES["presence_hourly"]
        assert result.withheld_flow_rows == VOLUMES["od_hourly"]


@pytest.mark.parametrize(
    "field",
    [
        "computed",
        "event_grid",
        "half_hours",
        "home_people",
        "flow_people",
        "dropped_zones",
        "withheld_flow_rows",
    ],
)
def test_m4_hourly_import_never_fabricates_generator_diagnostics(tmp_path, field):
    from eii_custodian.mobility import swap

    inputs, aggregates = swap._decode(swap_request(tmp_path))
    plants = {
        "computed": frozenset({("weekday", "regular", 0, "visitor")}),
        "event_grid": {("SYN-event", "visitor", 0): Decimal(1)},
        "half_hours": ({"person_id": "SYN-person"},),
        "home_people": {(101, "weekday", False, 0): {"worker_id": {}}},
        "flow_people": {(71, 71, "weekday", False, 0): {"worker_id": {}}},
        "dropped_zones": ("SYN-worker",),
        "withheld_flow_rows": 1,
    }
    reason = "person_row" if field == "half_hours" else "hourly_diagnostics"
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        swap.finalize_aggregates(inputs, replace(aggregates, **{field: plants[field]}))


@pytest.mark.parametrize(
    "field,bad",
    [
        ("publisher", ""),
        ("dataset", ""),
        ("licence", ""),
        ("retrieval_date", "bad-date"),
        ("sha256", "0" * 64),
        ("payload", b"SYN-changed-anchor"),
    ],
)
def test_m2_upstream_source_bytes_and_fields_are_verified(field, bad):
    from custodian.tests.mobility_fixtures import chain

    from eii_custodian.mobility.swap import source_reference

    with pytest.raises(MobilityRefusal, match=r"^source_chain$"):
        source_reference(replace(chain(), **{field: bad}))


def test_m2_changed_input_keeps_old_hash(tmp_path):
    request = change_table(
        swap_request(tmp_path),
        "od_hourly",
        lambda rows: list(reversed(rows)),
        rebind=False,
    )
    with pytest.raises(MobilityRefusal, match=r"^source_identity$"):
        inject(request)
    assert not request.output.exists()


def test_m2_another_producer_is_refused_before_writing(tmp_path):
    request = swap_request(tmp_path)
    other = replace(request.source.producer, generator_name="SYN-other")
    with pytest.raises(MobilityRefusal, match=r"^source_identity$"):
        inject(replace(request, source=replace(request.source, producer=other)))
    assert not request.output.exists()


@pytest.mark.parametrize("field", ["origin", "generator_name", "generator_version"])
def test_m2_marker_is_checked_before_projection(tmp_path, field):
    request = change_row(swap_request(tmp_path), **{field: ""})
    with pytest.raises(MobilityRefusal, match=r"^origin_marker$"):
        inject(request)
    assert not request.output.exists()


def test_m1_schema_check_precedes_decimal_normalisation(tmp_path):
    # The value is identical after conversion. Only row_errors sees excess scale.
    request = change_row(swap_request(tmp_path), expanded_presence="400.000")
    with pytest.raises(MobilityRefusal, match=r"^aggregate_schema$"):
        inject(request)
    assert not request.output.exists()


def test_m1_oversize_integer_is_a_schema_refusal(tmp_path):
    request = change_row(swap_request(tmp_path), cell="9" * 5000)
    with pytest.raises(MobilityRefusal, match=r"^aggregate_schema$"):
        inject(request)


def test_m2_unknown_marker_even_with_matching_producer(tmp_path):
    request = swap_request(tmp_path)
    other = replace(request.marker, generator_name="SYN-other")
    request = replace(
        request, marker=other, source=replace(request.source, producer=other)
    )
    with pytest.raises(MobilityRefusal, match=r"^origin_marker$"):
        inject(request)


def test_m7_producer_must_match_the_rebound_sidecar(tmp_path):
    from eii_custodian.mobility.swap import verify_adapter_manifest

    result = inject(swap_request(tmp_path))
    sidecar = json.loads(result.adapter_manifest.read_text())
    sidecar["source"]["producer"]["origin"] = "simulated"
    _rebind_adapter(result, sidecar)
    with pytest.raises(MobilityRefusal, match=r"^adapter_binding$"):
        verify_adapter_manifest(result.output)


def test_m7_missing_binding_is_a_closed_refusal(tmp_path):
    from eii_custodian.mobility.swap import verify_adapter_manifest

    result = inject(swap_request(tmp_path))
    sidecar = json.loads(result.adapter_manifest.read_text())
    del sidecar["binding_sha256"]
    result.adapter_manifest.write_text(json.dumps(sidecar))
    with pytest.raises(MobilityRefusal, match=r"^adapter_manifest$"):
        verify_adapter_manifest(result.output)
