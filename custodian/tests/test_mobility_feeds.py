"""Active-set omission and mobility.v1 feed checks for task S4-T04."""

import csv
import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import (
    CELL_A,
    FLOW_A,
    GROUPS,
    RULES,
    metadata,
    one_zone_request,
)

from eii_custodian.mobility.cube import build_presence
from eii_custodian.mobility.feed import count_feed_defects, write_feed
from eii_custodian.mobility.models import FlowCount, PresenceCount, SplitCount
from eii_custodian.mobility.panel import Retention, retain_feeds
from eii_custodian.privacy.rules_config import compute_gate_record


def _presence(cell: int, panel: int, segment: str = "resident") -> PresenceCount:
    return PresenceCount(
        cell=cell,
        day_type="weekday",
        summer=False,
        hour=12,
        segment=segment,
        panel_devices=panel,
        expanded=Decimal(panel * 10),
    )


def _segments(cell: int, panel: int) -> tuple[PresenceCount, ...]:
    return tuple(
        _presence(cell, panel, name) for name in ("resident", "worker", "visitor")
    )


def _split(cell: int, panel: int, count: str = "1.00") -> SplitCount:
    return SplitCount(
        cell=cell,
        origin_cell=None,
        destination_cell=None,
        day_type="weekday",
        summer=False,
        hour=12,
        split_kind="nationality_group",
        split_value="group_alpha",
        count=Decimal(count),
        panel_devices=panel,
    )


def _flow(panel: int, origin: int = 71, destination: int = 72) -> FlowCount:
    return FlowCount(
        origin_cell=origin,
        destination_cell=destination,
        day_type="weekday",
        summer=False,
        hour=12,
        panel_devices=panel,
        expanded=Decimal(panel * 10),
    )


def _flow_split(panel: int, origin: int = 71, destination: int = 72) -> SplitCount:
    return SplitCount(
        cell=None,
        origin_cell=origin,
        destination_cell=destination,
        day_type="weekday",
        summer=False,
        hour=12,
        split_kind="age_band",
        split_value="other",
        count=Decimal("1.00"),
        panel_devices=panel,
    )


def test_active_set_boundary_omits_count_rows_and_keeps_small_splits() -> None:
    """Below, at and above each active minimum, including a row of 25 under set B."""
    presence = (
        *_segments(11, 19),
        *_segments(12, 20),
        *_segments(13, 21),
        *_segments(14, 25),
        *_segments(15, 30),
        *_segments(16, 31),
        _presence(17, 30, "resident"),
        _presence(17, 30, "worker"),
        _presence(17, 10, "visitor"),
    )
    presence_splits = (
        _split(15, 5, "10.00"),
        _split(14, 5, "10.00"),
        _split(17, 5, "10.00"),
    )
    flows = (_flow(19), _flow(20, 73, 74), _flow(25, 75, 76), _flow(30, 77, 78))
    flow_splits = (
        _flow_split(3, 77, 78),
        _flow_split(3, 75, 76),
        _flow_split(3, 73, 74),
        _flow_split(3, 71, 72),
    )

    kept_a = retain_feeds(presence, flows, presence_splits, flow_splits, "A")
    kept_b = retain_feeds(presence, flows, presence_splits, flow_splits, "B")

    def presence_panels(result: Retention, cell: int) -> tuple[int, ...]:
        return tuple(row.panel_devices for row in result.presence if row.cell == cell)

    assert presence_panels(kept_a, 11) == ()
    assert presence_panels(kept_a, 12) == (20, 20, 20)
    assert presence_panels(kept_a, 13) == (21, 21, 21)
    assert presence_panels(kept_a, 14) == (25, 25, 25)
    assert presence_panels(kept_a, 15) == (30, 30, 30)
    assert presence_panels(kept_a, 16) == (31, 31, 31)
    assert presence_panels(kept_a, 17) == (30, 30)

    assert presence_panels(kept_b, 12) == ()
    assert presence_panels(kept_b, 13) == ()
    assert presence_panels(kept_b, 14) == ()
    assert presence_panels(kept_b, 15) == (30, 30, 30)
    assert presence_panels(kept_b, 16) == (31, 31, 31)
    assert presence_panels(kept_b, 17) == (30, 30)

    def split_cells(result: Retention) -> set[int]:
        return {row.cell for row in result.presence_splits if row.cell is not None}

    assert split_cells(kept_a) == {14, 15}
    assert split_cells(kept_b) == {15}
    assert any(row.panel_devices == 5 for row in kept_b.presence_splits)

    def flow_panels(result: object) -> set[int]:
        return {row.panel_devices for row in result.flows}

    assert flow_panels(kept_a) == {20, 25, 30}
    assert flow_panels(kept_b) == {30}
    assert len(kept_a.flow_splits) == 3
    assert {row.panel_devices for row in kept_b.flow_splits} == {3}
    assert len(kept_b.flow_splits) == 1
    assert kept_a.withheld_presence_rows == 4
    assert kept_b.withheld_presence_rows == 13
    assert kept_a.withheld_flow_rows == 1
    assert kept_b.withheld_flow_rows == 3


def test_unknown_parameter_set_is_refused() -> None:
    with pytest.raises(Exception, match="parameter_set"):
        retain_feeds((), (), (), (), "C")


def _support(directory: Path) -> tuple[Path, Path, Path]:
    catalogue = directory / "cells.csv"
    with catalogue.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle, fieldnames=["cell", "resolution", "in_greater_doha"]
        )
        writer.writeheader()
        writer.writerow(
            {"cell": str(CELL_A), "resolution": "9", "in_greater_doha": "true"}
        )
        writer.writerow(
            {"cell": str(FLOW_A), "resolution": "7", "in_greater_doha": "false"}
        )
    main = directory / "main.csv"
    centre = directory / "centre.csv"
    for path in (main, centre):
        path.write_text("registration_number\n", encoding="utf-8")
    return catalogue, main, centre


def test_one_zone_feed_passes_and_omits_25_under_set_b(tmp_path: Path) -> None:
    """The suite floor is 20. Set B's omission of a row of 25 is the generator's rule."""
    kept_a = build_presence(one_zone_request(tmp_path / "events-a"))
    assert any(row.panel_devices == 25 for row in kept_a.presence)
    rules_b = tmp_path / "rules-b.toml"
    rules_b.write_text(
        RULES.read_text(encoding="utf-8").replace(
            'rule_code = "export_parameter_set"\nvalue = "A"',
            'rule_code = "export_parameter_set"\nvalue = "B"',
            1,
        ),
        encoding="utf-8",
    )
    request_b = replace(
        one_zone_request(tmp_path / "events-b"),
        rules_path=rules_b,
        gate_record=compute_gate_record(rules_b),
    )
    kept_b = build_presence(request_b)
    assert kept_b.parameter_set == "B"
    assert kept_b.presence == ()
    assert kept_b.presence_splits == ()
    assert kept_b.withheld_presence_rows > 0
    catalogue, main, centre = _support(tmp_path)
    first = tmp_path / "bundle-a"
    second = tmp_path / "bundle-b"
    report = write_feed(kept_a, first, metadata(), catalogue, main, centre, GROUPS)
    assert report.verdict == "pass"
    write_feed(kept_a, second, metadata(), catalogue, main, centre, GROUPS)
    for name in (
        "presence_hourly.csv",
        "od_hourly.csv",
        "presence_split_hourly.csv",
        "od_split_hourly.csv",
        "feed_manifest.json",
        "coverage.json",
    ):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    text = (first / "presence_hourly.csv").read_text(encoding="utf-8")
    assert "purpose" not in text.splitlines()[0]


def test_planted_feed_defects_are_counted(tmp_path: Path) -> None:
    """Each specimen fails for its own reason, and the refusals are counted."""
    build = build_presence(one_zone_request(tmp_path / "events"))
    catalogue, main, centre = _support(tmp_path)
    bundle = tmp_path / "bundle"
    write_feed(build, bundle, metadata(), catalogue, main, centre, GROUPS)

    def reasons_after(mutate) -> tuple[str, ...]:
        copy = tmp_path / mutate.__name__
        _copy_bundle(bundle, copy)
        mutate(copy)
        count, reasons = count_feed_defects(copy, catalogue, main, centre, GROUPS)
        assert count >= 1
        return reasons

    assert "HEADER_MISMATCH" in reasons_after(_bad_header)
    assert "COVERAGE_MISSING" in reasons_after(_drop_coverage)
    assert "NO_REFERENCE_PERIOD" in reasons_after(_blank_period)
    assert "CELL_NOT_IN_CATALOGUE" in reasons_after(_wrong_cell)
    assert "EXPANSION_FACTOR" in reasons_after(_bad_expansion)
    assert "PANEL_BELOW_MINIMUM" in reasons_after(_below_minimum)
    assert "MOVEMENT_IDENTIFIER" in reasons_after(_purpose_column)
    assert "SUMMER_EVENT_DAY" in reasons_after(_summer_event)
    assert "STORED_SHARE" in reasons_after(_share_column)


def _copy_bundle(source: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    for path in source.iterdir():
        (dest / path.name).write_bytes(path.read_bytes())


def _rewrite(bundle: Path, name: str, text: str) -> None:
    path = bundle / name
    path.write_text(text, encoding="utf-8")
    manifest_path = bundle / "feed_manifest.json"
    document = json.loads(manifest_path.read_text(encoding="utf-8"))
    payload = path.read_bytes()
    for item in document["tables"]:
        if item["file"] == name:
            item["sha256"] = __import__("hashlib").sha256(payload).hexdigest()
            item["row_count"] = max(len(payload.decode("utf-8").splitlines()) - 1, 0)
    manifest_path.write_text(json.dumps(document), encoding="utf-8")


def _bad_header(bundle: Path) -> None:
    path = bundle / "presence_hourly.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[0] = ",".join(reversed(lines[0].split(",")))
    _rewrite(bundle, "presence_hourly.csv", "\n".join(lines) + "\n")


def _drop_coverage(bundle: Path) -> None:
    (bundle / "coverage.json").unlink()


def _blank_period(bundle: Path) -> None:
    path = bundle / "feed_manifest.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    document["reference_period"] = ""
    path.write_text(json.dumps(document), encoding="utf-8")


def _wrong_cell(bundle: Path) -> None:
    text = (bundle / "presence_hourly.csv").read_text(encoding="utf-8")
    _rewrite(bundle, "presence_hourly.csv", text.replace(f",{CELL_A},", ",999,"))


def _bad_expansion(bundle: Path) -> None:
    text = (bundle / "presence_hourly.csv").read_text(encoding="utf-8")
    _rewrite(bundle, "presence_hourly.csv", text.replace(",10.0000,", ",0.5000,", 1))


def _below_minimum(bundle: Path) -> None:
    text = (bundle / "presence_hourly.csv").read_text(encoding="utf-8")
    _rewrite(bundle, "presence_hourly.csv", text.replace(",25,", ",19,", 1))


def _purpose_column(bundle: Path) -> None:
    path = bundle / "presence_hourly.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[0] = lines[0] + ",purpose"
    lines[1:] = [line + ",event" for line in lines[1:]]
    _rewrite(bundle, "presence_hourly.csv", "\n".join(lines) + "\n")


def _summer_event(bundle: Path) -> None:
    text = (bundle / "presence_hourly.csv").read_text(encoding="utf-8")
    _rewrite(
        bundle,
        "presence_hourly.csv",
        text.replace("national_day,false", "national_day,true", 1),
    )


def _share_column(bundle: Path) -> None:
    path = bundle / "presence_split_hourly.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[0] = lines[0] + ",share"
    lines[1:] = [line + ",0.5" for line in lines[1:]]
    _rewrite(bundle, "presence_split_hourly.csv", "\n".join(lines) + "\n")
