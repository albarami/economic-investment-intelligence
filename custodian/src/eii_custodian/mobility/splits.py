"""One-way age, gender and nationality counts. No cross and no share."""

import math
from collections import defaultdict
from collections.abc import Mapping, Sequence
from decimal import Decimal
from fractions import Fraction
from functools import reduce

from eii_custodian.mobility.door import (
    number,
    once,
    text,
    typed_mapping,
    typed_rows,
    whole,
)
from eii_custodian.mobility.inputs import fold_age, fold_gender
from eii_custodian.mobility.models import (
    COUNT_QUANTUM,
    EXACT,
    FEED_DAYS,
    FEED_SEGMENTS,
    GENDER_VALUES,
    HOURS,
    SPLIT_KINDS,
    AgeCount,
    FlowCount,
    GenderCount,
    MobilityRefusal,
    NationalityCount,
    PeopleParts,
    PresenceCount,
    SplitCount,
)


def reject_share_request(*, stored: bool, from_unreleased: bool) -> None:
    """The generator has no share. Both planted requests fail."""
    if stored:
        raise MobilityRefusal("stored_share")
    if from_unreleased:
        raise MobilityRefusal("share_from_unreleased")


def allocate(
    total: Decimal,
    weights: Sequence[tuple[str, Decimal | Fraction]],
    quantum: Decimal,
) -> tuple[tuple[str, Decimal], ...]:
    """Largest-remainder allocation in exact fractions. The parts sum to ``total``."""
    positive = tuple((name, Fraction(weight)) for name, weight in weights if weight > 0)
    if not positive or total < 0:
        raise MobilityRefusal("impossible_margin")
    weight_sum = sum(weight for _, weight in positive)
    units = math.floor(Fraction(total) / Fraction(quantum) + Fraction(1, 2))
    raw = tuple(weight * units / weight_sum for _, weight in positive)
    floors = [math.floor(share) for share in raw]
    order = sorted(
        range(len(raw)), key=lambda index: (floors[index] - raw[index], index)
    )
    for index in order[: units - sum(floors)]:
        floors[index] += 1
    return tuple(
        (positive[index][0], Decimal(floors[index]) * quantum)
        for index in range(len(positive))
        if floors[index] > 0
    )


def split_cells(
    presence: tuple[PresenceCount, ...],
    flows: tuple[FlowCount, ...],
    ages: tuple[AgeCount, ...],
    genders: tuple[GenderCount, ...],
    nationality: tuple[NationalityCount, ...],
    home_people: Mapping[tuple[int, str, bool, int], PeopleParts],
    *,
    municipalities: Mapping[int, str],
    flow_people: Mapping[tuple[int, int, str, bool, int], PeopleParts] | None = None,
    flow_municipalities: Mapping[int, str] | None = None,
    emit_share: bool = False,
    from_unreleased: bool = False,
) -> tuple[tuple[SplitCount, ...], tuple[SplitCount, ...]]:
    """Split cells. A share request is refused. Crosses never reach this function."""
    if emit_share or from_unreleased:
        reject_share_request(stored=emit_share, from_unreleased=from_unreleased)
    _check_margin(nationality)
    _check_rows(presence, flows)
    pairs = {} if flow_people is None else flow_people
    pair_codes = {} if flow_municipalities is None else flow_municipalities
    for people in (home_people, pairs):
        for parts in typed_mapping(people).values():
            _check_parts(parts)
    for codes in (municipalities, pair_codes):
        for cell, code in typed_mapping(codes).items():
            whole(cell)
            text(code)
    age_by_muni = fold_age(ages)
    gender_by_muni = fold_gender(genders)
    presence_rows = _presence_splits(
        presence,
        age_by_muni,
        gender_by_muni,
        nationality,
        home_people,
        municipalities,
    )
    flow_rows = _flow_splits(
        flows,
        age_by_muni,
        gender_by_muni,
        nationality,
        pairs,
        pair_codes,
    )
    return presence_rows, flow_rows


def _presence_splits(
    rows: tuple[PresenceCount, ...],
    ages: Mapping[str, Mapping[str, Decimal]],
    genders: Mapping[str, Mapping[str, Decimal]],
    nationality: tuple[NationalityCount, ...],
    home_people: Mapping[tuple[int, str, bool, int], PeopleParts],
    municipalities: Mapping[int, str],
) -> tuple[SplitCount, ...]:
    grouped: dict[tuple[int, str, bool, int], list[PresenceCount]] = defaultdict(list)
    for row in rows:
        grouped[(row.cell, row.day_type, row.summer, row.hour)].append(row)
    written: list[SplitCount] = []
    for key, members in grouped.items():
        total = reduce(EXACT.add, (row.expanded for row in members), Decimal(0))
        panel = sum(row.panel_devices for row in members)
        parts = home_people.get(key, {})
        weights = _nationality_weights(parts, nationality)
        age_weights, gender_weights = _vectors(key[0], ages, genders, municipalities)
        written.extend(
            _kinds(key, None, total, panel, age_weights, gender_weights, weights)
        )
    return tuple(written)


def _flow_splits(
    rows: tuple[FlowCount, ...],
    ages: Mapping[str, Mapping[str, Decimal]],
    genders: Mapping[str, Mapping[str, Decimal]],
    nationality: tuple[NationalityCount, ...],
    flow_people: Mapping[tuple[int, int, str, bool, int], PeopleParts],
    flow_municipalities: Mapping[int, str],
) -> tuple[SplitCount, ...]:
    written: list[SplitCount] = []
    for row in rows:
        key = (
            row.origin_cell,
            row.destination_cell,
            row.day_type,
            row.summer,
            row.hour,
        )
        parts = flow_people.get(key)
        if not parts:
            raise MobilityRefusal("missing_nationality_margin")
        weights = _nationality_weights(parts, nationality)
        age_weights, gender_weights = _vectors(
            row.origin_cell, ages, genders, flow_municipalities
        )
        written.extend(
            _kinds(
                (0, row.day_type, row.summer, row.hour),
                (row.origin_cell, row.destination_cell),
                row.expanded,
                row.panel_devices,
                age_weights,
                gender_weights,
                weights,
            )
        )
    return tuple(written)


def _vectors(
    cell: int,
    ages: Mapping[str, Mapping[str, Decimal]],
    genders: Mapping[str, Mapping[str, Decimal]],
    municipalities: Mapping[int, str],
) -> tuple[tuple[tuple[str, Decimal], ...], tuple[tuple[str, Decimal], ...]]:
    code = municipalities.get(cell)
    if code is None or code not in ages or code not in genders:
        raise MobilityRefusal("anchor_municipality_missing")
    return tuple(ages[code].items()), tuple(
        (label, genders[code][label]) for label in GENDER_VALUES
    )


def _nationality_weights(
    parts: PeopleParts, nationality: tuple[NationalityCount, ...]
) -> tuple[tuple[str, Fraction], ...]:
    """Resident people take their zone's groups. Visitors are one group."""
    resident = parts.get("resident", {})
    visitor = parts.get("visitor", {})
    if not resident and not visitor:
        raise MobilityRefusal("missing_nationality_margin")
    totals: dict[str, Fraction] = defaultdict(Fraction)
    for zone, people in resident.items():
        if people == 0:
            continue
        rows = tuple(row for row in nationality if row.zone == zone)
        if not rows:
            raise MobilityRefusal("missing_nationality_margin")
        zone_total = sum(Fraction(row.count) for row in rows)
        if zone_total == 0:
            raise MobilityRefusal("impossible_margin")
        for row in rows:
            totals[row.group] += Fraction(people) * Fraction(row.count) / zone_total
    visitor_people = sum((Fraction(n) for n in visitor.values()), Fraction(0))
    if visitor_people > 0:
        totals["international_visitors"] += visitor_people
    if not totals:
        raise MobilityRefusal("impossible_margin")
    return tuple(sorted(totals.items()))


def _kinds(
    key: tuple[int, str, bool, int],
    flow: tuple[int, int] | None,
    total: Decimal,
    panel: int,
    ages: tuple[tuple[str, Decimal], ...],
    genders: tuple[tuple[str, Decimal], ...],
    nationality: tuple[tuple[str, Fraction], ...],
) -> tuple[SplitCount, ...]:
    if total < 0 or panel < 0:
        raise MobilityRefusal("negative_count")
    written: list[SplitCount] = []
    bundles: tuple[tuple[str, Sequence[tuple[str, Decimal | Fraction]]], ...] = (
        ("age_band", ages),
        ("gender", genders),
        ("nationality_group", nationality),
    )
    for kind, weights in bundles:
        if kind not in SPLIT_KINDS:
            raise MobilityRefusal("unknown_enum")
        if total == 0 or panel == 0:
            continue
        panels = allocate(Decimal(panel), weights, Decimal(1))
        if not panels:
            continue
        counts = dict(
            allocate(
                total, tuple((name, devices) for name, devices in panels), COUNT_QUANTUM
            )
        )
        for value, devices in panels:
            device_count = int(devices)
            if device_count == 0:
                continue
            count = counts.get(value, Decimal(0))
            cell = None if flow else key[0]
            origin = flow[0] if flow else None
            destination = flow[1] if flow else None
            written.append(
                SplitCount(
                    cell=cell,
                    origin_cell=origin,
                    destination_cell=destination,
                    day_type=key[1],
                    summer=key[2],
                    hour=key[3],
                    split_kind=kind,
                    split_value=value,
                    count=count,
                    panel_devices=device_count,
                )
            )
    return tuple(written)


def _check_margin(nationality: tuple[NationalityCount, ...]) -> None:
    """Only zone aggregates, each zone and group once."""
    if not typed_rows(nationality, NationalityCount):
        raise MobilityRefusal("missing_nationality_margin")
    margins = tuple((row.zone, row.group) for row in nationality)
    if len(set(margins)) != len(margins):
        raise MobilityRefusal("missing_nationality_margin")
    for row in nationality:
        if row.group == "international_visitors":
            raise MobilityRefusal("international_visitors_unapproved")
        if row.count < 0:
            raise MobilityRefusal("negative_count")


def _check_rows(
    presence: tuple[PresenceCount, ...], flows: tuple[FlowCount, ...]
) -> None:
    """Count rows of the feed's own days, hours and segments, each once."""
    for row in typed_rows(presence, PresenceCount):
        if row.segment not in FEED_SEGMENTS:
            raise MobilityRefusal("unknown_enum")
    rows: tuple[PresenceCount | FlowCount, ...] = (
        *presence,
        *typed_rows(flows, FlowCount),
    )
    for counted in rows:
        if counted.day_type not in FEED_DAYS or counted.hour >= HOURS:
            raise MobilityRefusal("unknown_enum")
        if counted.expanded < 0:
            raise MobilityRefusal("negative_count")
    once(
        tuple(
            (row.cell, row.day_type, row.summer, row.hour, row.segment)
            for row in presence
        )
    )
    once(
        tuple(
            (row.origin_cell, row.destination_cell, row.day_type, row.summer, row.hour)
            for row in flows
        )
    )


def _check_parts(parts: object) -> None:
    """People by home zone, as residents and as visitors, with no other key."""
    kinds = typed_mapping(parts)
    if set(kinds) - {"resident", "visitor"}:
        raise MobilityRefusal("joining_key")
    for zones in kinds.values():
        for zone, count in typed_mapping(zones).items():
            text(zone)
            if number(count) < 0:
                raise MobilityRefusal("negative_count")


def _check_contributions(
    parts: PeopleParts, nationality: tuple[NationalityCount, ...]
) -> None:
    """Only zone aggregates, with no record keys or duplicate margins."""
    _check_parts(parts)
    _check_margin(nationality)
