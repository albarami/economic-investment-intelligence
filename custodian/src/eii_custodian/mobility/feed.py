"""Hourly projection and the mobility.v1 bundle. The grain of the feed is the hour."""

import csv
import hashlib
import json
import random
import shutil
from collections import defaultdict
from collections.abc import Mapping, Sequence
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.conformance.schema_check import header_names, load_schema
from eii_custodian.mobility.cube import (
    CubeResult,
    hourly_presence_mean,
    hourly_trip_sum,
    placements_in_order,
    situation_mean,
)
from eii_custodian.mobility.events import event_summer_disabled, require_event_grid
from eii_custodian.mobility.inputs import CheckedInputs
from eii_custodian.mobility.models import (
    ACTIVITY_SEGMENTS,
    COUNT_QUANTUM,
    DIAL,
    DRAW_SCALE,
    EXPANSION_QUANTUM,
    FEED_SEGMENTS,
    HALF_HOURS,
    HOURS,
    ROLLUP,
    BuildMetadata,
    FlowCount,
    HalfHourPresence,
    MobilityRefusal,
    PresenceCount,
    SituationValue,
    SplitCount,
    TripStart,
)
from eii_custodian.mobility.panel import draw_panel_devices, retain_feeds, zone_factor
from eii_custodian.mobility.splits import split_cells

CONTRACT = "mobility.v1"
RELEASED = {
    ("weekday", "regular"): ("weekday", False),
    ("weekday", "summer"): ("weekday", True),
    ("friday", "regular"): ("friday", False),
    ("friday", "summer"): ("friday", True),
    ("saturday", "regular"): ("saturday", False),
    ("saturday", "summer"): ("saturday", True),
    ("weekday", "ramadan"): ("ramadan_day", False),
    ("national_day", "regular"): ("national_day", False),
    ("match_day", "regular"): ("match_day", False),
}
EVENT_SOURCES = (
    ("national_day", "regular", "national_day"),
    ("match_day", "regular", "match_day"),
    ("weekday", "ramadan", "ramadan_day"),
)
TABLES = (
    "presence_hourly",
    "od_hourly",
    "presence_split_hourly",
    "od_split_hourly",
)
SCOPE_SENTENCE = "In scope: devices of one simulated operator panel."
DECLARED_GAPS = (
    "Devices are not people.",
    "Expansion carries panel bias.",
    "Visitors without a local subscription are modelled, not observed.",
    "Event arrival and departure trips and return trips are not built here; trip generation is task S4-T08.",
)
MARKS = CONTRACT_MARKERS[CONTRACT]
SlotKey = tuple[str, str, int, str, int, str]


def project_hourly(
    inputs: CheckedInputs,
    presence: dict[SlotKey, Decimal],
    trips: list[TripStart],
    computed: set[tuple[str, str, int, str]] | None = None,
) -> CubeResult:
    """Average half-hours, draw panel devices on that mean, then omit."""
    require_event_grid(
        _labels_from_computation(computed or set()),
        tuple(label for _, _, label in EVENT_SOURCES),
    )
    result = CubeResult()
    result.movement_base_a = inputs.gate.movement_base_a
    result.movement_base_b = inputs.gate.movement_base_b
    result.parameter_set = inputs.gate.export_parameter_set
    result.split_rule = inputs.split_rule
    factors, dropped = _factors(inputs)
    result.dropped_zones = dropped
    zonal = _zonal(presence)
    presence_rows, home_people = _presence_rows(inputs, zonal, factors)
    flow_rows, flow_withheld, flow_people = _flow_rows(inputs, trips, factors)
    municipalities = {
        cell: inputs.municipality_of(cell)
        for cell in sorted({row.cell for row in presence_rows})
    }
    flow_municipalities: dict[int, str] = {}
    for row in flow_rows:
        for flow_cell in (row.origin_cell, row.destination_cell):
            flow_municipalities[flow_cell] = inputs.flow_municipality(flow_cell)
    presence_splits, flow_splits = split_cells(
        tuple(presence_rows),
        tuple(flow_rows),
        inputs.ages,
        inputs.genders,
        inputs.nationality,
        home_people,
        municipalities=municipalities,
        flow_people=flow_people,
        flow_municipalities=flow_municipalities,
    )
    kept = retain_feeds(
        presence_rows,
        flow_rows,
        presence_splits,
        flow_splits,
        inputs.gate.export_parameter_set,
    )
    result.presence = kept.presence
    result.flows = kept.flows
    result.presence_splits = kept.presence_splits
    result.flow_splits = kept.flow_splits
    result.withheld_presence_rows = kept.withheld_presence_rows
    result.withheld_flow_rows = kept.withheld_flow_rows + flow_withheld
    result.minimum = kept.minimum
    result.situations = _situations(kept.presence)
    result.event_grid = _event_grid(presence)
    result.half_hours = _half_hours(presence)
    require_event_grid(
        set(result.event_grid), tuple(label for _, _, label in EVENT_SOURCES)
    )
    return result


def write_feed(
    build: CubeResult,
    staging: Path,
    metadata: BuildMetadata,
    catalogue: Path,
    register_file: Path,
    fc_register_file: Path,
    nationality_groups: Sequence[str] | None = None,
) -> object:
    """Write the bundle beside the target and move it only after a pass."""
    if staging.exists():
        raise MobilityRefusal("destination_exists")
    scratch = staging.parent / f".{staging.name}.writing"
    if scratch.exists():
        raise MobilityRefusal("destination_exists")
    refused = ""
    report: object = None
    try:
        report = _write_checked(
            build,
            scratch,
            metadata,
            catalogue,
            register_file,
            fc_register_file,
            nationality_groups,
        )
        scratch.replace(staging)
    except MobilityRefusal as error:
        refused = error.reason
    except OSError:
        refused = "feed_write"
    if refused:
        _remove_tree(scratch)
        raise MobilityRefusal(refused)
    return report


def _write_checked(
    build: CubeResult,
    scratch: Path,
    metadata: BuildMetadata,
    catalogue: Path,
    register_file: Path,
    fc_register_file: Path,
    nationality_groups: Sequence[str] | None,
) -> object:
    """Write one scratch bundle and refuse unless the feed check passes."""
    scratch.mkdir(parents=True)
    rows = {
        "presence_hourly": [_presence_dict(row, metadata) for row in build.presence],
        "od_hourly": [_flow_dict(row, metadata) for row in build.flows],
        "presence_split_hourly": [
            _split_dict(row, metadata, flow=False) for row in build.presence_splits
        ],
        "od_split_hourly": [
            _split_dict(row, metadata, flow=True) for row in build.flow_splits
        ],
    }
    listed: list[dict[str, object]] = []
    for name in TABLES:
        header = header_names(load_schema(CONTRACT, name))
        path = scratch / f"{name}.csv"
        _write_csv(path, header, rows[name])
        payload = path.read_bytes()
        listed.append(
            {
                "file": path.name,
                "format": "csv",
                "name": name,
                "row_count": len(rows[name]),
                "sha256": hashlib.sha256(payload).hexdigest(),
                **MARKS,
            }
        )
    manifest = {
        "adapter": "synthetic",
        "contract": CONTRACT,
        "contract_revision": metadata.contract_revision,
        "produced_at": metadata.produced_at,
        "reference_period": metadata.reference_period,
        "seed": metadata.seed,
        "tables": listed,
        **MARKS,
    }
    (scratch / "feed_manifest.json").write_text(
        json.dumps(manifest, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    coverage = {
        "contract": CONTRACT,
        "exclusions": [
            {
                "code": "below_active_minimum",
                "description": "Count rows under the active parameter-set minimum.",
                "estimated_share": None,
            }
        ],
        "exclusions_none_reason": None,
        "in_scope": SCOPE_SENTENCE,
        "known_gaps": _known_gaps(build),
        "months": [
            {"month": month, "status": "complete"}
            for month in _window_months(
                metadata.observation_start, metadata.observation_end
            )
        ],
        "reference_period": metadata.reference_period,
        **MARKS,
    }
    (scratch / "coverage.json").write_text(
        json.dumps(coverage, sort_keys=True, separators=(",", ":")) + "\n",
        encoding="utf-8",
    )
    report = check_feed(
        scratch,
        CONTRACT,
        register_file,
        fc_register_file,
        catalogue,
        None,
        nationality_groups,
    )
    if report.verdict != "pass":
        raise MobilityRefusal("feed_refused")
    return report


def _remove_tree(path: Path) -> None:
    """Remove a folder this writer created. A missing path is already clean."""
    if path.exists():
        shutil.rmtree(path)


def count_feed_defects(
    bundle: Path,
    catalogue: Path,
    register_file: Path,
    fc_register_file: Path,
    nationality_groups: Sequence[str] | None = None,
) -> tuple[int, tuple[str, ...]]:
    """Count refusing conformance entries and return their reason codes."""
    report = check_feed(
        bundle,
        CONTRACT,
        register_file,
        fc_register_file,
        catalogue,
        None,
        nationality_groups,
    )
    reasons = tuple(
        entry.reason for entry in report.entries if entry.verdict == "refuse"
    )
    count = sum(entry.count for entry in report.entries if entry.verdict == "refuse")
    return count, reasons


def _factors(
    inputs: CheckedInputs,
) -> tuple[dict[str, dict[str, Decimal | None]], tuple[str, ...]]:
    residents: dict[str, Decimal] = defaultdict(Decimal)
    visitors: dict[str, Decimal] = {}
    for stock in inputs.stocks:
        residents[stock.zone] = (
            stock.family_office
            + stock.family_shift
            + stock.family_outdoor
            + stock.family_not_working
            + stock.family_student
        )
        visitors[stock.zone] = stock.visitors
    for placement in placements_in_order(inputs):
        residents[placement.home_zone] += placement.count
    factors: dict[str, dict[str, Decimal | None]] = {}
    dropped: list[str] = []
    for zone in sorted(residents):
        people = residents[zone]
        resident_factor = _one_factor(inputs, zone, people, "resident")
        visitor_factor = _one_factor(
            inputs, zone, visitors.get(zone, Decimal(0)), "visitor"
        )
        if people > 0 and resident_factor is None:
            dropped.append(zone)
        if (
            visitors.get(zone, Decimal(0)) > 0
            and visitor_factor is None
            and zone not in dropped
        ):
            dropped.append(zone)
        factors[zone] = {"resident": resident_factor, "visitor": visitor_factor}
    return factors, tuple(sorted(dropped))


def _one_factor(
    inputs: CheckedInputs, zone: str, people: Decimal, kind: str
) -> Decimal | None:
    if people == 0:
        return None
    members = draw_panel_devices(
        people,
        inputs.calibration.panel_penetration,
        _unit(inputs.seed, f"zone|{kind}|{zone}"),
    )
    return zone_factor(people, members, inputs.calibration.expansion_cap)


def _unit(seed: str, key: str) -> Decimal:
    digest = hashlib.sha256(f"{seed}|panel|{key}".encode()).hexdigest()
    generator = random.Random(int(digest[:16], 16))
    return Decimal(generator.randrange(DRAW_SCALE)) / Decimal(DRAW_SCALE)


def _zonal(
    presence: Mapping[SlotKey, Decimal],
) -> dict[tuple[str, str, int, str, int], dict[str, Decimal]]:
    found: dict[tuple[str, str, int, str, int], dict[str, Decimal]] = defaultdict(
        lambda: defaultdict(Decimal)
    )
    for (day, season, slot, activity, cell, zone), count in sorted(presence.items()):
        found[(day, season, slot, activity, cell)][zone] += count
    return found


def _presence_rows(
    inputs: CheckedInputs,
    zonal: Mapping[tuple[str, str, int, str, int], Mapping[str, Decimal]],
    factors: Mapping[str, Mapping[str, Decimal | None]],
) -> tuple[
    list[PresenceCount],
    dict[tuple[int, str, bool, int], dict[str, dict[str, Decimal]]],
]:
    totals: dict[
        tuple[str, bool, int, int, str], dict[str, tuple[Decimal, Decimal]]
    ] = {}
    home: dict[tuple[int, str, bool, int], dict[str, dict[str, Decimal]]] = defaultdict(
        lambda: {"resident": defaultdict(Decimal), "visitor": defaultdict(Decimal)}
    )
    cells = sorted({key[4] for key in zonal})
    for (src_day, season), (feed_day, summer) in RELEASED.items():
        if event_summer_disabled(feed_day) and summer:
            continue
        for cell in cells:
            for hour in range(HOURS):
                for segment in FEED_SEGMENTS:
                    zone_counts: dict[str, Decimal] = defaultdict(Decimal)
                    for activity in ACTIVITY_SEGMENTS:
                        if ROLLUP[activity] != segment:
                            continue
                        first = zonal.get(
                            (src_day, season, hour * 2, activity, cell), {}
                        )
                        second = zonal.get(
                            (src_day, season, hour * 2 + 1, activity, cell), {}
                        )
                        for zone in sorted(set(first) | set(second)):
                            zone_counts[zone] += hourly_presence_mean(
                                first.get(zone, Decimal(0)),
                                second.get(zone, Decimal(0)),
                            )
                    if not zone_counts:
                        continue
                    totals[(feed_day, summer, hour, cell, segment)] = {
                        zone: (count, count) for zone, count in zone_counts.items()
                    }
                    bucket = "visitor" if segment == "visitor" else "resident"
                    for zone in sorted(zone_counts):
                        home[(cell, feed_day, summer, hour)][bucket][zone] += (
                            zone_counts[zone]
                        )
    rows: list[PresenceCount] = []
    for (feed_day, summer, hour, cell, segment), zone_pairs in sorted(totals.items()):
        people = sum((zone_pairs[zone][0] for zone in sorted(zone_pairs)), Decimal(0))
        if people == 0:
            continue
        devices, expanded = _expand(
            inputs,
            zone_pairs,
            factors,
            segment,
            f"{feed_day}|{summer}|{hour}|{cell}|{segment}",
        )
        if devices == 0:
            rows.append(
                PresenceCount(
                    cell=cell,
                    day_type=feed_day,
                    summer=summer,
                    hour=hour,
                    segment=segment,
                    panel_devices=0,
                    expanded=Decimal(0),
                )
            )
            continue
        rows.append(
            PresenceCount(
                cell=cell,
                day_type=feed_day,
                summer=summer,
                hour=hour,
                segment=segment,
                panel_devices=devices,
                expanded=_quantize(expanded, COUNT_QUANTUM),
            )
        )
    return rows, home


def _expand(
    inputs: CheckedInputs,
    by_zone: Mapping[str, tuple[Decimal, Decimal]],
    factors: Mapping[str, Mapping[str, Decimal | None]],
    segment: str,
    key: str,
) -> tuple[int, Decimal]:
    devices = 0
    expanded = Decimal(0)
    kind = "visitor" if segment == "visitor" else "resident"
    for zone in sorted(by_zone):
        people, _other = by_zone[zone]
        factor = factors.get(zone, {}).get(kind)
        if factor is None or people == 0:
            continue
        drawn = draw_panel_devices(
            people,
            inputs.calibration.panel_penetration,
            _unit(inputs.seed, f"cell|{key}|{zone}"),
        )
        devices += drawn
        expanded += Decimal(drawn) * factor
    return devices, expanded


def _flow_rows(
    inputs: CheckedInputs,
    trips: list[TripStart],
    factors: Mapping[str, Mapping[str, Decimal | None]],
) -> tuple[
    list[FlowCount],
    int,
    dict[tuple[int, int, str, bool, int], dict[str, dict[str, Decimal]]],
]:
    """Draw each origin zone, then combine one row for the cell pair."""
    slot_people: dict[tuple[int, int, str, str, int], dict[str, dict[str, Decimal]]] = (
        defaultdict(lambda: defaultdict(_kind_bucket))
    )
    for trip in trips:
        if trip.origin_zone == "":
            raise MobilityRefusal("outside_frame")
        kind = "visitor" if trip.visitor else "resident"
        slot_people[
            (
                trip.origin_flow,
                trip.destination_flow,
                trip.day_type,
                trip.season,
                trip.slot,
            )
        ][trip.origin_zone][kind] += trip.trips
    by_slot: dict[
        tuple[int, int, str, bool, int], dict[int, dict[str, dict[str, Decimal]]]
    ] = defaultdict(dict)
    for (origin, destination, day, season, slot), zones in slot_people.items():
        released = RELEASED.get((day, season))
        if released is None:
            continue
        feed_day, summer = released
        by_slot[(origin, destination, feed_day, summer, slot // 2)][slot] = zones
    rows: list[FlowCount] = []
    withheld = 0
    flow_people: dict[
        tuple[int, int, str, bool, int], dict[str, dict[str, Decimal]]
    ] = {}
    for (origin, destination, feed_day, summer, hour), slots in sorted(by_slot.items()):
        zone_names: set[str] = set()
        for zones in slots.values():
            zone_names.update(zones)
        devices = 0
        expanded = Decimal(0)
        kept: dict[str, dict[str, Decimal]] = {
            "resident": {},
            "visitor": {},
        }
        for zone in sorted(zone_names):
            first = slots.get(hour * 2, {}).get(zone, _kind_bucket())
            second = slots.get(hour * 2 + 1, {}).get(zone, _kind_bucket())
            for kind, people in (
                ("resident", hourly_trip_sum(first["resident"], second["resident"])),
                ("visitor", hourly_trip_sum(first["visitor"], second["visitor"])),
            ):
                if people == 0:
                    continue
                factor = factors.get(zone, {}).get(kind)
                if factor is None:
                    withheld += 1
                    continue
                drawn = draw_panel_devices(
                    people,
                    inputs.calibration.panel_penetration,
                    _unit(
                        inputs.seed,
                        f"flow|{origin}|{destination}|{feed_day}|{summer}|{hour}|{kind}|{zone}",
                    ),
                )
                devices += drawn
                expanded += Decimal(drawn) * factor
                kept[kind][zone] = people
        if (
            devices == 0
            and expanded == 0
            and not kept["resident"]
            and not kept["visitor"]
        ):
            continue
        rows.append(
            FlowCount(
                origin_cell=origin,
                destination_cell=destination,
                day_type=feed_day,
                summer=summer,
                hour=hour,
                panel_devices=devices,
                expanded=_quantize(expanded, COUNT_QUANTUM) if devices else Decimal(0),
            )
        )
        flow_people[(origin, destination, feed_day, summer, hour)] = kept
    return rows, withheld, flow_people


def _kind_bucket() -> dict[str, Decimal]:
    return {"resident": Decimal(0), "visitor": Decimal(0)}


def _labels_from_computation(
    computed: set[tuple[str, str, int, str]],
) -> set[tuple[str, str, int]]:
    """Event labels generation actually computed. A missing key is not filled here."""
    index = {(day, season): label for day, season, label in EVENT_SOURCES}
    found: set[tuple[str, str, int]] = set()
    for day, season, slot, activity in computed:
        label = index.get((day, season))
        if label is None:
            continue
        found.add((label, activity, slot))
    return found


def event_computation_keys() -> set[tuple[str, str, int, str]]:
    """Every event profile, segment and half-hour generation has to cover."""
    return {
        (day, season, slot, activity)
        for day, season, _label in EVENT_SOURCES
        for activity in ACTIVITY_SEGMENTS
        for slot in range(HALF_HOURS)
    }


def _situations(rows: tuple[PresenceCount, ...]) -> tuple[SituationValue, ...]:
    found: list[SituationValue] = []
    for name, day, summer, hours in DIAL:
        cells = {
            row.cell for row in rows if row.day_type == day and row.summer == summer
        }
        for cell in sorted(cells):
            for segment in FEED_SEGMENTS:
                values = tuple(
                    row.expanded
                    for row in rows
                    if row.cell == cell
                    and row.day_type == day
                    and row.summer == summer
                    and row.segment == segment
                    and row.hour in hours
                )
                if len(values) != len(hours):
                    continue
                found.append(
                    SituationValue(
                        name=name,
                        cell=cell,
                        day_type=day,
                        summer=summer,
                        segment=segment,
                        value=situation_mean(values),
                    )
                )
    return tuple(found)


def _event_grid(
    presence: Mapping[SlotKey, Decimal],
) -> dict[tuple[str, str, int], Decimal]:
    grid = {
        (label, activity, slot): Decimal(0)
        for _, _, label in EVENT_SOURCES
        for activity in ACTIVITY_SEGMENTS
        for slot in range(HALF_HOURS)
    }
    for (day, season, slot, activity, _cell, _zone), count in sorted(presence.items()):
        for src_day, src_season, label in EVENT_SOURCES:
            if day == src_day and season == src_season:
                grid[(label, activity, slot)] += count
    return grid


def _half_hours(presence: Mapping[SlotKey, Decimal]) -> tuple[HalfHourPresence, ...]:
    totals: dict[tuple[int, str, str, int, str], Decimal] = defaultdict(Decimal)
    for (day, season, slot, activity, cell, _zone), count in sorted(presence.items()):
        totals[(cell, day, season, slot, activity)] += count
    return tuple(
        HalfHourPresence(
            cell=cell,
            day_type=day,
            season=season,
            slot=slot,
            activity=activity,
            people=people,
        )
        for (cell, day, season, slot, activity), people in sorted(totals.items())
    )


def _known_gaps(build: CubeResult) -> list[str]:
    """Declared gaps, the trip-generation gap, and one sentence per withheld fact."""
    return [
        *DECLARED_GAPS,
        f"The active parameter set is {build.parameter_set}.",
        f"The active minimum is {build.minimum} panel devices.",
        f"Withheld presence rows: {build.withheld_presence_rows}.",
        f"Withheld flow rows: {build.withheld_flow_rows}.",
        f"Dropped zones: {len(build.dropped_zones)}.",
    ]


def _window_months(start: str, end: str) -> tuple[str, ...]:
    """Every month from the observation start through the observation end."""
    year, month = int(start[:4]), int(start[5:7])
    last_year, last_month = int(end[:4]), int(end[5:7])
    months: list[str] = []
    while (year, month) <= (last_year, last_month):
        months.append(f"{year:04d}-{month:02d}")
        month += 1
        if month == 13:
            month = 1
            year += 1
        if len(months) > 36:
            break
    return tuple(months)


def _quantize(value: Decimal, quantum: Decimal) -> Decimal:
    return value.quantize(quantum, rounding=ROUND_HALF_UP)


def _presence_dict(row: PresenceCount, metadata: BuildMetadata) -> dict[str, str]:
    factor = _row_factor(row.expanded, row.panel_devices)
    return {
        "observation_start": metadata.observation_start,
        "observation_end": metadata.observation_end,
        "cell": str(row.cell),
        "day_type": row.day_type,
        "summer": "true" if row.summer else "false",
        "hour": str(row.hour),
        "segment": row.segment,
        "panel_devices": str(row.panel_devices),
        "expansion_factor": format(_quantize(factor, EXPANSION_QUANTUM), "f"),
        "expanded_presence": format(row.expanded, "f"),
        **MARKS,
    }


def _flow_dict(row: FlowCount, metadata: BuildMetadata) -> dict[str, str]:
    factor = _row_factor(row.expanded, row.panel_devices)
    return {
        "observation_start": metadata.observation_start,
        "observation_end": metadata.observation_end,
        "origin_cell": str(row.origin_cell),
        "destination_cell": str(row.destination_cell),
        "day_type": row.day_type,
        "summer": "true" if row.summer else "false",
        "hour": str(row.hour),
        "panel_devices": str(row.panel_devices),
        "expansion_factor": format(_quantize(factor, EXPANSION_QUANTUM), "f"),
        "expanded_trips": format(row.expanded, "f"),
        **MARKS,
    }


def _split_dict(
    row: SplitCount, metadata: BuildMetadata, *, flow: bool
) -> dict[str, str]:
    body = {
        "observation_start": metadata.observation_start,
        "observation_end": metadata.observation_end,
        "day_type": row.day_type,
        "summer": "true" if row.summer else "false",
        "hour": str(row.hour),
        "split_kind": row.split_kind,
        "split_value": row.split_value,
        "count": format(row.count, "f"),
        "panel_devices": str(row.panel_devices),
        **MARKS,
    }
    if flow:
        body["origin_cell"] = str(row.origin_cell)
        body["destination_cell"] = str(row.destination_cell)
    else:
        body["cell"] = str(row.cell)
    return body


def _row_factor(expanded: Decimal, devices: int) -> Decimal:
    if devices <= 0:
        raise MobilityRefusal("expansion_factor")
    factor = expanded / Decimal(devices)
    if factor < 1:
        raise MobilityRefusal("expansion_factor")
    return factor


def _write_csv(path: Path, header: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    ordered = sorted(rows, key=lambda row: tuple(row[name] for name in header))
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(header), lineterminator="\n")
        writer.writeheader()
        for row in ordered:
            if any(name.endswith("share") or name == "share" for name in row):
                raise MobilityRefusal("stored_share")
            writer.writerow({name: row[name] for name in header})
