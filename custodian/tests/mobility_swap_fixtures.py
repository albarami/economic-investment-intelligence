"""S4-T17 invented aggregate fixtures; no operator records or private inputs."""

import copy
import csv
import hashlib
import json
from dataclasses import fields, replace
from decimal import Decimal

from custodian.tests.mobility_fixtures import one_zone_request

from eii_custodian.conformance.schema_check import header_names, load_schema
from eii_custodian.mobility.feed import CONTRACT, MARKS, RELEASED, TABLES
from eii_custodian.mobility.models import HOURS

VOLUMES = dict(zip(TABLES, (648, 216, 2592, 2592), strict=True))
KEYS = {
    "presence_hourly": ("cell", "day_type", "summer", "hour", "segment"),
    "od_hourly": ("origin_cell", "destination_cell", "day_type", "summer", "hour"),
    "presence_split_hourly": (
        "cell",
        "day_type",
        "summer",
        "hour",
        "split_kind",
        "split_value",
    ),
    "od_split_hourly": (
        "origin_cell",
        "destination_cell",
        "day_type",
        "summer",
        "hour",
        "split_kind",
        "split_value",
    ),
}


def fixture_tables():
    """SYN-MOV-PRESENCE and SYN-MOV-OD: independently authored hourly counts.

    The envelope is this fixture's own size, not an operator volume. Key support
    was measured before implementation on the fixed one-zone CPU specimen.
    Splits are authored here with distinct weights, without generator draws.
    """
    from custodian.tests.mobility_fixtures import metadata

    meta = metadata()
    tables = {name: [] for name in TABLES}
    for day, summer in RELEASED.values():
        for hour in range(HOURS):
            common = {
                "observation_start": meta.observation_start,
                "observation_end": meta.observation_end,
                "day_type": day,
                "summer": str(summer).lower(),
                "hour": str(hour),
                **MARKS,
            }
            for segment in ("resident", "worker", "visitor"):
                tables["presence_hourly"].append(
                    {
                        **common,
                        "cell": "101",
                        "segment": segment,
                        "panel_devices": "100",
                        "expansion_factor": "4.0000",
                        "expanded_presence": "400.00",
                    }
                )
            tables["od_hourly"].append(
                {
                    **common,
                    "origin_cell": "71",
                    "destination_cell": "71",
                    "panel_devices": "100",
                    "expansion_factor": "4.0000",
                    "expanded_trips": "400.00",
                }
            )
            for name, multiplier, area in (
                ("presence_split_hourly", 3, {"cell": "101"}),
                ("od_split_hourly", 1, {"origin_cell": "71", "destination_cell": "71"}),
            ):
                for kind, values in (
                    (
                        "age_band",
                        (
                            ("15-24", 10),
                            ("25-34", 20),
                            ("35-44", 20),
                            ("45-54", 10),
                            ("55-64", 10),
                            ("65+", 10),
                            ("other", 20),
                        ),
                    ),
                    ("gender", (("male", 1), ("female", 99))),
                    (
                        "nationality_group",
                        (
                            ("group_alpha", 20),
                            ("group_beta", 40),
                            ("international_visitors", 40),
                        ),
                    ),
                ):
                    for value, panel in values:
                        tables[name].append(
                            {
                                **common,
                                **area,
                                "split_kind": kind,
                                "split_value": value,
                                "count": f"{panel * multiplier * 4}.00",
                                "panel_devices": str(panel * multiplier),
                            }
                        )
    return {
        name: tuple(
            {field: row[field] for field in header_names(load_schema(CONTRACT, name))}
            for row in rows
        )
        for name, rows in tables.items()
    }


def swap_request(directory):
    from custodian.tests.mobility_fixtures import GROUPS, chain, metadata
    from custodian.tests.test_mobility_feeds import _support

    from eii_custodian.mobility.inputs import admit_inputs
    from eii_custodian.mobility.swap import (
        OriginMarker,
        SourceIdentity,
        SwapRequest,
        context_identity,
        source_reference,
        table_identity,
    )

    directory.mkdir(parents=True, exist_ok=True)
    inputs = admit_inputs(generated_request(directory / "events"))
    tables = fixture_tables()
    marker = OriginMarker("synthetic", "movement_swap_fixture", "1")
    source = SourceIdentity(
        producer=marker,
        method="invented_movement_aggregates",
        method_version="1",
        tables=table_identity(tables, "SYN-MOV-PRESENCE", "SYN-MOV-OD"),
        context_sha256=context_identity(inputs, metadata()),
        publisher=marker.generator_name,
        licence="fixture",
        retrieval_date=metadata().produced_at[:10],
        upstream=(source_reference(chain()),),
    )
    catalogue, main, centre = _support(directory)
    return SwapRequest(
        inputs=inputs,
        tables=tables,
        metadata=metadata(),
        marker=marker,
        source=source,
        row_ceilings=VOLUMES,
        output=directory / "output",
        catalogue=catalogue,
        register_file=main,
        fc_register_file=centre,
        nationality_groups=GROUPS,
    )


def change_table(request, table, transform, *, rebind=True):
    from eii_custodian.mobility.swap import table_identity

    tables = copy.deepcopy(request.tables)
    tables[table] = tuple(transform(list(tables[table])))
    source = request.source
    if rebind:
        source = replace(
            source, tables=table_identity(tables, "SYN-MOV-PRESENCE", "SYN-MOV-OD")
        )
    return replace(request, tables=tables, source=source)


def change_row(request, table="presence_hourly", **changes):
    return change_table(
        request, table, lambda rows: [{**rows[0], **changes}, *rows[1:]]
    )


def tree_bytes(directory):
    return {
        path.relative_to(directory).as_posix(): path.read_bytes()
        for path in sorted(directory.rglob("*"))
        if path.is_file()
    }


def read_tables(bundle):
    return {
        name: tuple(csv.DictReader((bundle / f"{name}.csv").read_text().splitlines()))
        for name in TABLES
    }


def comparison_view(result):
    return {
        "tables": read_tables(result.bundle),
        "coverage": json.loads((result.bundle / "coverage.json").read_text()),
        "lineage": json.loads(result.adapter_manifest.read_text()),
    }


def assert_swap_invariants(left, right):
    assert left["coverage"] == right["coverage"], "coverage"
    for name in TABLES:
        a, b = left["tables"][name], right["tables"][name]
        assert len(a) == len(b) == VOLUMES[name], "shape"
        assert all(
            tuple(row) == header_names(load_schema(CONTRACT, name)) for row in (*a, *b)
        ), "schema"
        assert {tuple(row[k] for k in KEYS[name]) for row in a} == {
            tuple(row[k] for k in KEYS[name]) for row in b
        }, "keys"
        assert a != b, "values"
        assert (
            left["lineage"]["tables"][name]["sha256"]
            != right["lineage"]["tables"][name]["sha256"]
        ), "hashes"
    assert left["lineage"]["context_sha256"] == right["lineage"]["context_sha256"], (
        "lineage"
    )
    assert left["lineage"]["upstream"] == right["lineage"]["upstream"], "lineage"


def write_generated(request, directory, monkeypatch):
    from eii_custodian.mobility.swap import write_generated_movement

    inputs, aggregates, result = capture_generated(directory / "events", monkeypatch)
    written = write_generated_movement(
        inputs,
        aggregates,
        request.metadata,
        directory / "output",
        request.catalogue,
        request.register_file,
        request.fc_register_file,
        request.nationality_groups,
        request.source.upstream,
    )
    return written, inputs, aggregates, result


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def generated_request(directory):
    request = one_zone_request(directory)
    # Invented fixture scale keeps positive count rows away from the privacy floor.
    stocks = tuple(
        replace(
            stock,
            **{
                field.name: getattr(stock, field.name) * Decimal(100)
                for field in fields(stock)
                if field.name != "zone"
            },
        )
        for stock in request.stocks
    )
    events = {
        name: replace(event, attendance=event.attendance * Decimal(100))
        for name, event in request.events.items()
    }
    return replace(request, stocks=stocks, events=events)


def capture_generated(directory, monkeypatch):
    from eii_custodian.mobility import finalize
    from eii_custodian.mobility.cube import build_presence

    captures = []
    real = finalize.finalize_aggregates

    def record(inputs, aggregates):
        captures.append((inputs, aggregates))
        return real(inputs, aggregates)

    with monkeypatch.context() as patch:
        patch.setattr(finalize, "finalize_aggregates", record)
        result = build_presence(generated_request(directory))
    assert len(captures) == 1
    return *captures[0], result
