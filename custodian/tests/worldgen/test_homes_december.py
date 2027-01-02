"""Join the approved homes parts on invented populations only."""

from __future__ import annotations

import json
from collections import Counter
from dataclasses import asdict, replace
from decimal import ROUND_HALF_EVEN, Decimal
from fractions import Fraction
from types import MappingProxyType

import pytest
from custodian.tests.worldgen.test_homes_families import (
    BASE,
    _base_weights,
    _occupations,
)
from custodian.tests.worldgen.test_homes_months import spell, walk_of
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.all_residents import PlacementError, place_residents
from eii_custodian.worldgen.employment.constants import WINDOW_MONTHS
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.residence import december as producer
from eii_custodian.worldgen.residence.months import (
    LABOUR,
    monthly_homes,
    movers,
    stale_movers,
)
from eii_custodian.worldgen.residence.people import PeopleTable, ResidentCount
from eii_custodian.worldgen.residence.public import (
    EligibleCells,
    GatheringMapping,
    Gatherings,
    Prices,
)

SEED = "SYN-december"
ZONES = {"SYN-zone-a": "SYN-municipal-a", "SYN-zone-b": "SYN-municipal-b"}
CELLS = {
    zone: tuple(range(101 + index * 100, 125 + index * 100))
    for index, zone in enumerate(ZONES)
}


def rules(**changes):
    return replace(
        BASE,
        residence_not_measured="0.01",
        labour_accommodation_share=MappingProxyType({"1": "0.5"}),
        employers_per_accommodation="2",
        accommodation_site_size="7",
        address_staleness="0",
        **changes,
    )


def sources(capacity=40, cells=CELLS, zones=ZONES):
    return producer.HomesSources(
        occupations=_occupations(dict.fromkeys(zones, 100)),
        zone_municipalities=zones,
        gatherings=Gatherings(
            {zone: {"small": 1, "large": 0} for zone in zones},
            0,
            0,
            0,
            "SYN-gatherings",
        ),
        gathering_mapping=GatheringMapping(
            {"small": "small", "large": "large"}, (), "SYN-mapping"
        ),
        capacities={
            m: {LABOUR: capacity, "family_housing": 500, "institution": 0}
            for m in zones.values()
        },
        base_weights=_base_weights(
            (zone, cell, 1) for zone in zones for cell in cells[zone]
        ),
        cell_districts={
            cell: f"SYN-district-{i}"
            for zone in zones
            for i, cell in enumerate(cells[zone])
        },
        prices=Prices(
            {f"SYN-district-{i}": Decimal(1000 + i * 100) for i in range(24)},
            0,
            "2025",
            "residential",
            "SYN-prices",
        ),
        eligible_cells=EligibleCells(cells, 0, 0, 0),
    )


def job(person, employer, first=1, last=None, group="1"):
    value = spell(person, employer, first, last)
    return replace(value, row={**value.row, "occupation_group": group})


def case(earlier=120):
    rows = tuple(
        job(f"SYN-current-{i:03d}", f"SYN-employer-{i % 4}") for i in range(200)
    )
    rows += tuple(
        job(f"SYN-earlier-{i:03d}", f"SYN-employer-{i % 3}", last=20)
        for i in range(earlier)
    )
    pay = {
        s.row["person_id"]: Fraction(1000 + i * 20) for i, s in enumerate(rows) if i % 7
    }
    return walk_of(*rows), pay


def build(earlier=120, **changes):
    walk, pay = case(earlier)
    return producer.december_homes(
        walk, pay, sources(), rules(), changes.get("seed", SEED)
    )


def count_classes(homes):
    return Counter(row.housing_class for row in homes)


def _half_even(count, share):
    return int(
        (Decimal(count) * Decimal(share)).to_integral_value(rounding=ROUND_HALF_EVEN)
    )


def test_each_population_is_recounted_from_outside(monkeypatch):
    placed = []
    real = producer.place_sites

    def record(*args):
        value = real(*args)
        placed.append((args, value))
        return value

    monkeypatch.setattr(producer, "place_sites", record)
    result = build()
    for prefix, n, labour, yielded, report in (
        ("SYN-current-", 200, 80, 20, result.report.december),
        ("SYN-earlier-", 120, 60, 0, result.report.earlier),
    ):
        homes = [h for h in result.december if h.person_id.startswith(prefix)]
        counts = count_classes(homes)
        assert counts["unknown"] == _half_even(n, "0.01")
        assert counts[LABOUR] == labour
        assert sum(counts.values()) == n == report.persons
        assert dict(report.persons_by_class) == dict(counts)
        assert report.yielded_by_group == {"1": yielded}
        assert labour + yielded == _half_even(n, "0.5")
        assert report.sort.unknown_count == counts["unknown"]
        assert report.sort.without_reference_count > 0
        by_zone = Counter()
        family_cells = Counter()
        zone_of = {cell: zone for zone, cells in CELLS.items() for cell in cells}
        for home in homes:
            by_zone[zone_of[home.cell], home.housing_class == LABOUR] += 1
            if home.housing_class != LABOUR:
                family_cells[home.cell] += 1
        # Uniform occupation weights, equal labour weights: each zone receives
        # half of each population, with labour subtracted before family placement.
        for zone, cells in CELLS.items():
            assert by_zone[zone, True] == labour // 2
            assert by_zone[zone, False] == (n - labour) // 2
            base, residual = divmod((n - labour) // 2, len(cells))
            for index, cell in enumerate(cells):
                assert family_cells[cell] == base + (index < residual)
    for (args, sites), total in zip(placed[:2], (80, 60), strict=True):
        labour, totals, cells, params, _seed = args
        assert Counter(s.zone for s in sites for _ in s.persons) == dict.fromkeys(
            ZONES, total // 2
        )
        assert Counter(p for s in sites for p, _ in s.persons) == Counter(
            p for p, _ in labour
        )
        assert sum(totals.values()) == total
        for site in sites:
            assert 0 < len(site.persons) <= int(params.accommodation_site_size)
            assert len({e for _, e in site.persons}) <= int(
                params.employers_per_accommodation
            )
            assert site.cell in cells[site.zone]
    assert result.report.december.sites.persons == 80
    assert result.report.earlier.sites.persons == 60
    for report in (result.report.december, result.report.earlier):
        assert report.sites.mean == Fraction(report.sites.persons, report.sites.sites)
        assert report.sites.target == "7"


def test_every_person_once_unknown_has_a_resolved_family_home():
    walk, pay = case()
    result = producer.december_homes(walk, pay, sources(), rules(), SEED)
    assert Counter(h.person_id for h in result.december) == Counter(
        s.row["person_id"] for s in walk.spells
    )
    assert all(h.status == "resolved" and type(h.cell) is int for h in result.december)
    unknown = [h for h in result.december if h.housing_class == "unknown"]
    assert len(unknown) == 3
    for home in unknown:
        assert home.cell in sources().cell_districts
    assert result.previous == ()


def test_yielded_classes_are_the_classes_of_the_homes():
    result = build()
    counts = count_classes(
        h for h in result.december if h.person_id.startswith("SYN-current-")
    )
    assert counts[LABOUR] == 80
    assert counts["family_housing"] == 118
    assert result.report.december.yielded_by_group == {"1": 20}


def test_empty_second_population_skips_its_steps(monkeypatch):
    calls = []
    real = producer.draw_classes

    def record(*args):
        calls.append(args[0])
        return real(*args)

    monkeypatch.setattr(producer, "draw_classes", record)
    result = build(0)
    assert len(calls) == 1
    assert result.report.earlier.persons == 0
    assert sum(result.report.earlier.persons_by_class.values()) == 0
    assert sum(result.report.earlier.yielded_by_group.values()) == 0
    assert result.report.earlier.sites.sites == 0
    assert result.report.earlier.sort.pair_count == 0


def test_change_among_those_who_left_moves_no_december_home():
    first, second = build(120), build(140)

    def current(result):
        return tuple(
            h for h in result.december if h.person_id.startswith("SYN-current-")
        )

    assert current(first) == current(second)
    assert first.report.december == second.report.december
    assert first.worker_homes == second.worker_homes


def test_residents_handoff_counts_only_december_and_unknown_as_family():
    result = build()
    counts = Counter()
    cell_zones = {cell: zone for zone, cells in CELLS.items() for cell in cells}
    for home in result.december:
        if home.person_id.startswith("SYN-current-"):
            counts[
                cell_zones[home.cell],
                LABOUR if home.housing_class == LABOUR else "family_housing",
                home.cell,
            ] += 1
    assert dict(result.worker_homes) == dict(counts)
    assert sum(counts.values()) == 200
    local = Counter()
    for (zone, housing, _cell), n in counts.items():
        local[zone, housing] += n
    table = PeopleTable(
        tuple(
            ResidentCount(zone, housing, "employed", "1", "private", n)
            for (zone, housing), n in sorted(local.items())
        ),
        None,
    )
    placed = place_residents(table, sources().base_weights, CELLS, result.worker_homes)
    assert {(r.zone, r.housing, r.cell): r.people for r in placed.counts} == dict(
        counts
    )
    first, *rest = table.counts
    too_small = replace(table, counts=(replace(first, people=first.people - 1), *rest))
    with pytest.raises(PlacementError, match=r"^placement_workers_exceed$"):
        place_residents(too_small, sources().base_weights, CELLS, result.worker_homes)


def all_labour(**changes):
    return replace(
        rules(),
        residence_not_measured="0",
        labour_accommodation_share=MappingProxyType({"1": "1"}),
        **changes,
    )


def moving_case():
    # A former employer has December staff; another has only earlier staff.
    return walk_of(
        job("SYN-stay-a", "SYN-A"),
        job("SYN-stay-b", "SYN-B"),
        job("SYN-mover", "SYN-A", last=10),
        job("SYN-mover", "SYN-B", first=11),
        job("SYN-gone", "SYN-B", last=5),
        job("SYN-gone", "SYN-X", first=6, last=20),
        job("SYN-no-room", "SYN-X", last=10),
        job("SYN-no-room", "SYN-B", first=11),
        job("SYN-only-earlier", "SYN-X", last=20),
    )


def test_last_employer_sites_movers_stale_and_earlier_only_former(monkeypatch):
    handed = []
    real = producer.place_sites

    def record(*args):
        value = real(*args)
        handed.append((args[0], value))
        return value

    monkeypatch.setattr(producer, "place_sites", record)
    params = all_labour(address_staleness="1", accommodation_site_size="1")
    result = producer.december_homes(moving_case(), {}, sources(), params, SEED)
    assert dict(handed[0][0])["SYN-mover"] == "SYN-B"
    assert {p for p, _ in handed[0][0]} == {
        "SYN-stay-a",
        "SYN-stay-b",
        "SYN-mover",
        "SYN-no-room",
    }
    assert result.report.movers == result.report.stale == 3
    homes = monthly_homes(moving_case(), result.december, result.previous, params, SEED)
    assert homes.stale == stale_movers(
        movers(moving_case(), result.december), params, SEED
    )
    before = {h.person_id: h.cell for h in result.previous}
    # X has only earlier people; its separate former site is never an earlier site.
    december_sites = handed[0][1]
    assert result.report.without_room == 1  # A's sole place is full.
    assert len(before) == 3
    assert homes.rows(24)
    expected = Counter()
    zone_of = {cell: zone for zone, cells in CELLS.items() for cell in cells}
    for row in homes.rows(24):
        assert row.cell == before.get(row.person_id, homes.homes[row.person_id].cell)
        expected[zone_of[row.cell], LABOUR, row.cell] += 1
    assert dict(result.worker_homes) == dict(expected)
    assert sum(len(s.persons) for s in december_sites) == 4


def test_only_the_stale_half_of_the_movers_is_counted_at_the_former_home():
    """The stale and the other movers live apart in the table of residents."""
    people = [f"SYN-mover-{i}" for i in range(8)]
    walk = walk_of(
        job("SYN-stay-a", "SYN-A"),
        job("SYN-stay-b", "SYN-B"),
        *(job(p, "SYN-A", last=10) for p in people),
        *(job(p, "SYN-B", first=11) for p in people),
    )
    params = all_labour(address_staleness="0.5")
    result = producer.december_homes(walk, {}, sources(), params, SEED)
    stale = monthly_homes(walk, result.december, result.previous, params, SEED).stale
    assert (result.report.movers, result.report.stale, len(stale)) == (8, 4, 4)
    december = {home.person_id: home.cell for home in result.december}
    former = {home.person_id: home.cell for home in result.previous}
    assert former.keys() == set(people)
    moved = Counter(december[p] for p in people if p not in stale)
    assert moved != Counter(former[p] for p in people if p not in stale)
    zone_of = {cell: zone for zone, cells in CELLS.items() for cell in cells}
    expected = Counter(
        (zone_of[cell], LABOUR, cell)
        for person, home in december.items()
        for cell in (former[person] if person in stale else home,)
    )
    assert dict(result.worker_homes) == dict(expected)


def test_a_spell_closed_in_the_last_month_is_a_december_person():
    walk = walk_of(
        job("SYN-open", "SYN-A"),
        job("SYN-last-month", "SYN-A", last=WINDOW_MONTHS),
        job("SYN-month-before", "SYN-A", last=WINDOW_MONTHS - 1),
    )
    result = producer.december_homes(walk, {}, sources(), all_labour(), SEED)
    assert result.report.december.persons == 2
    assert result.report.earlier.persons == 1
    assert sum(result.worker_homes.values()) == 2


def test_former_employer_with_only_earlier_staff_is_not_a_december_site(monkeypatch):
    observed = []
    real = producer.former_homes

    def record(pairs, stale, sites, *args):
        observed.append(tuple(sites))
        return real(pairs, stale, sites, *args)

    monkeypatch.setattr(producer, "former_homes", record)
    result = producer.december_homes(moving_case(), {}, sources(), all_labour(), SEED)
    assert result.report.movers == 3
    assert all(e != "SYN-X" for site in observed[0] for _, e in site.persons)


def test_former_spread_counts_movers_without_room(monkeypatch):
    real = producer.former_homes

    def record(pairs, stale, sites, spread, *args):
        for count in (0, 1, 2, 3):
            assert sum(spread(count).values()) == count
        return real(pairs, stale, sites, spread, *args)

    monkeypatch.setattr(producer, "former_homes", record)
    result = producer.december_homes(
        moving_case(),
        {},
        sources(),
        all_labour(address_staleness="1", accommodation_site_size="1"),
        SEED,
    )
    assert result.report.without_room == 1


def test_assignment_check_refuses_a_former_home_that_breaks_a_margin(monkeypatch):
    from eii_custodian.worldgen.residence.former import FormerHomes
    from eii_custodian.worldgen.residence.sites import Site

    real = producer.former_homes

    def crossed(pairs, stale, sites, spread, cells, params, seed):
        # Only the former-home output is corrupted; all input sources stay valid.
        result = real(pairs, stale, sites, spread, cells, params, seed)
        before = dict(result.homes)
        before["SYN-no-room"] = Site(
            100, "SYN-zone-b", CELLS["SYN-zone-b"][0], (("SYN-no-room", "SYN-X"),)
        )
        return FormerHomes(before, result.opened, result.crowded)

    monkeypatch.setattr(producer, "former_homes", crossed)
    src = sources()
    # Draw all December labour in A; the planted former site in B has no room.
    src = replace(
        src,
        gatherings=Gatherings(
            {
                "SYN-zone-a": {"small": 1, "large": 0},
                "SYN-zone-b": {"small": 0, "large": 0},
            },
            0,
            0,
            0,
            "SYN-gatherings",
        ),
        capacities={
            "SYN-municipal-a": {LABOUR: 40, "family_housing": 500, "institution": 0},
            "SYN-municipal-b": {LABOUR: 0, "family_housing": 500, "institution": 0},
        },
    )
    with pytest.raises(WorldRefusal, match=r"^homes_former_margin$"):
        producer.december_homes(
            moving_case(), {}, src, all_labour(address_staleness="1"), SEED
        )


def _bytes(result):
    def default(value):
        if isinstance(value, Fraction):
            return [value.numerator, value.denominator]
        if isinstance(value, MappingProxyType):
            return dict(value)
        raise TypeError

    # Serialize only typed fields; worker keys are tuples, encoded as ordered rows.
    return json.dumps(
        {
            "homes": [asdict(h) for h in result.december],
            "previous": [asdict(h) for h in result.previous],
            "report": asdict(result.report),
            "workers": list(result.worker_homes.items()),
        },
        default=default,
        sort_keys=True,
    ).encode()


def test_three_orders_same_bytes_two_seeds_change_homes():
    walk, pay = case()
    src, params = sources(), rules()
    expected = producer.december_homes(walk, pay, src, params, SEED)
    for rows in (walk.spells[::-1], walk.spells[::2] + walk.spells[1::2], walk.spells):

        def reverse(m):
            return dict(reversed(tuple(m.items())))

        shuffled = replace(
            src,
            zone_municipalities=reverse(src.zone_municipalities),
            capacities=reverse(src.capacities),
            occupations=replace(
                src.occupations, counts=reverse(src.occupations.counts)
            ),
            gatherings=replace(src.gatherings, counts=reverse(src.gatherings.counts)),
            base_weights=replace(src.base_weights, rows=src.base_weights.rows[::-1]),
            cell_districts=reverse(src.cell_districts),
            prices=replace(
                src.prices,
                calculated_median_price_per_m2=reverse(
                    src.prices.calculated_median_price_per_m2
                ),
            ),
            eligible_cells=replace(
                src.eligible_cells,
                by_zone={
                    z: c[::-1]
                    for z, c in reversed(tuple(src.eligible_cells.by_zone.items()))
                },
            ),
        )
        assert _bytes(
            producer.december_homes(
                replace(walk, spells=rows), reverse(pay), shuffled, params, SEED
            )
        ) == _bytes(expected)
    assert (
        expected.december
        != producer.december_homes(walk, pay, src, params, "SYN-other").december
    )


@settings(deadline=None, max_examples=12)
@given(order=st.permutations(tuple(range(8))))
def test_generated_spell_orders_preserve_the_whole_result(order):
    rows = tuple(job(f"SYN-generated-{i}", f"SYN-employer-{i % 3}") for i in range(8))
    params = all_labour()
    assert producer.december_homes(
        walk_of(*(rows[i] for i in order)), {}, sources(), params, SEED
    ) == producer.december_homes(walk_of(*rows), {}, sources(), params, SEED)


@pytest.mark.parametrize(
    "fault,code",
    (
        ("group", "homes_group_unknown"),
        ("missing_group", "homes_group_unknown"),
        ("overlap", "homes_walk_invalid"),
        ("changed_group", "homes_walk_invalid"),
    ),
)
def test_closed_refusals_and_silence(fault, code):
    good = job("SYN-secret-person", "SYN-secret-employer")
    rows = (good,)
    if fault == "group":
        rows = (replace(good, row={**good.row, "occupation_group": "SYN-invalid"}),)
    elif fault == "missing_group":
        rows = (
            replace(
                good, row={k: v for k, v in good.row.items() if k != "occupation_group"}
            ),
        )
    elif fault == "overlap":
        rows = (good, good)
    else:
        rows = (
            replace(good, last=10),
            job(good.row["person_id"], "SYN-next", first=11, group="2"),
        )
    with pytest.raises(WorldRefusal, match=f"^{code}$") as caught:
        producer.december_homes(walk_of(*rows), {}, sources(), all_labour(), SEED)
    assert caught.value.args == (code,)
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    shown = str(caught.value) + repr(caught.value)
    assert "SYN-secret" not in shown


def test_sort_report_missing_pay_is_not_zero_and_text_is_quiet():
    result = build()
    assert result.report.december.sort.without_reference_count > 0
    assert result.report.earlier.sort.without_reference_count > 0
    shown = str(result) + repr(result) + repr(result.report) + repr(sources())
    walk, pay = case()
    for s in walk.spells:
        assert s.row["person_id"] not in shown
        assert s.row["establishment_id"] not in shown
    for cell in sources().cell_districts:
        assert str(cell) not in shown
    assert str(next(iter(pay.values()))) not in shown


def test_invented_run_accepts_the_producer_and_residence_conforms(
    tmp_path, monkeypatch
):
    from custodian.tests.worldgen.test_invented_run import (
        CELL_A,
        CELL_B,
        inputs_of,
        rows,
    )

    from eii_custodian.conformance import check_feed
    from eii_custodian.conformance.models import FeedDependencies
    from eii_custodian.worldgen.invented_run import HandedHomes, run_invented

    params = all_labour(address_staleness="0", accommodation_site_size="50")
    local_cells = {"SYN-zone-a": (CELL_A,), "SYN-zone-b": (CELL_B,)}
    src = sources(capacity=1000, cells=local_cells)

    def homes(walk, pay):
        generated = producer.december_homes(walk, pay, src, params, "SYN-417")
        return HandedHomes(generated.december, generated.previous)

    inputs = inputs_of(tmp_path, monkeypatch, homes=homes, homes_parameters=params)
    result = run_invented(inputs)
    report = check_feed(
        result.feeds["residence.v1"],
        "residence.v1",
        tmp_path / "unread-a",
        tmp_path / "unread-b",
        inputs.cell_catalogue,
        FeedDependencies(),
        (),
    )
    assert report.verdict == "pass"
    assert Counter(
        (r["reference_month"], r["person_id"])
        for r in rows(result.feeds["employment.v1"], "employment_spell")
    ) == Counter(
        (r["as_of_date"][:7], r["person_id"])
        for r in rows(result.feeds["residence.v1"], "residence")
    )


@pytest.mark.parametrize("group_only", (False, True))
def test_empty_december_or_entire_walk_has_zero_december_report(group_only):
    walk, pay = case()
    earlier = tuple(s for s in walk.spells if s.last is not None) if group_only else ()
    result = producer.december_homes(walk_of(*earlier), pay, sources(), rules(), SEED)
    assert result.report.december.persons == 0
    assert result.report.december.sites.sites == 0
    assert result.report.december.sort.pair_count == 0
    assert result.worker_homes == {}
    assert len(result.december) == len(earlier)


def test_gathering_coverage_is_carried_separately_and_empty_populations_report_zero():
    src = sources()
    src = replace(
        src,
        gatherings=replace(
            src.gatherings, one_empty_count=1, both_empty_count=2, absent_zone_count=3
        ),
    )
    walk, pay = case(0)
    result = producer.december_homes(walk, pay, src, rules(), SEED)
    report = result.report.december
    assert (
        report.one_empty_gathering_count,
        report.both_empty_gathering_count,
        report.absent_gathering_zone_count,
    ) == (1, 2, 3)
    zero = result.report.earlier
    assert (
        zero.one_empty_gathering_count,
        zero.both_empty_gathering_count,
        zero.absent_gathering_zone_count,
    ) == (0, 0, 0)


def test_closed_part_refusal_is_preserved_without_context():
    src = sources()
    src = replace(
        src, eligible_cells=replace(src.eligible_cells, by_zone={z: () for z in ZONES})
    )
    walk, pay = case()
    with pytest.raises(WorldRefusal, match=r"^homes_zone_no_cell$") as caught:
        producer.december_homes(walk, pay, src, rules(), SEED)
    assert caught.value.args == ("homes_zone_no_cell",)
    assert caught.value.__context__ is None


def test_invalid_spell_end_refuses_without_echoing_values():
    row = job("SYN-private-person", "SYN-private-employer", last=25)
    with pytest.raises(WorldRefusal, match=r"^homes_walk_invalid$"):
        producer.december_homes(walk_of(row), {}, sources(), all_labour(), SEED)
