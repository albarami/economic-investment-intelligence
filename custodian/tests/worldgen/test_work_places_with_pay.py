"""The place of work meets the pay of the ordinary linkage (decision 0138).

Invented jobs, pay and homes go through the real linkage. The pay of each linked
job is then given to the place of that job: once, or not at all.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path

import pytest
from builders import person
from custodian.tests.worldgen.test_month_feed import rows as job_rows
from custodian.tests.worldgen.test_swaps_on_generated_feeds import (
    LAST,
    copy_case,
    expect_refusal,
    invented_jobs,
    invented_pay,
    job_request,
    pay_request,
)
from custodian.tests.worldgen.test_window_linkage import (
    Window,
    generate,
    invented_walk,
    linked,
    table,
    unlinked,
)
from custodian.tests.worldgen.test_window_rows import token
from linkage_fixtures import (
    CELL_A,
    CELL_B,
    CELL_C,
    E_A,
    E_B,
    E_C,
    INVENTED_LINK_KEY,
    WORKER_NATIONALITIES,
    link_work,
    register_rows,
    residence,
    salary_file,
    salary_record,
    shown_months,
    spell,
    write_feeds,
)

from eii_custodian.linkage import link
from eii_custodian.worldgen.adapters.employment_swap import inject_employment_swap
from eii_custodian.worldgen.adapters.wage_swap import inject_wage_swap
from eii_custodian.worldgen.employment.places import (
    LOCATED,
    MODELLED,
    RELIABLE,
    SUPPORTED,
    UNKNOWN,
    UNSUPPORTED,
    JobMonth,
    PlaceInputs,
    PlaceTable,
    SiteRecord,
    place_table,
    wage_places,
)

JAN, FEB = "2026-01", "2026-02"
AT, AWAY, NOT_KNOWN = "registered_address", "deployed_elsewhere", "unknown"
SITE_X, SITE_Y = "51", "52"
(
    KNOWN,
    NO_PLACE,
    POSTED,
    MOVED,
    MODEL,
    TWICE,
    TWO_PLACES,
    ONE_PLACE,
    ONE_OWNER,
    HOMELESS,
    UNPAID,
    PAID_BEFORE,
    MODEL_WINS,
) = (person(number) for number in range(1, 14))
CELLS = {
    (site, month): cell
    for site, cell in ((E_A, CELL_A), (E_B, CELL_B), (E_C, CELL_C))
    for month in (JAN, FEB)
}

# person, employer, month, flag, and the (net, basic) of each pay record
WORLD = (
    (KNOWN, E_A, JAN, AT, ("3000.00", "2500.00")),
    (NO_PLACE, E_A, JAN, NOT_KNOWN, ("2000.00", "1800.00")),
    (POSTED, E_A, JAN, AWAY, ("2100.00", "1900.00")),
    (MOVED, E_A, JAN, AWAY, ("2200.00", "2000.00")),
    (MOVED, E_A, FEB, AWAY, ("2300.00", "2000.00")),
    (MODEL, E_A, JAN, NOT_KNOWN, ("2400.00", "2050.00")),
    (TWICE, E_A, JAN, AT, ("2500.00", "2100.00"), ("2500.00", "2100.00")),
    (TWO_PLACES, E_A, JAN, AT, ("4000.00", "3200.00")),
    (TWO_PLACES, E_B, JAN, AT, ("1500.00", "1400.00")),
    (ONE_PLACE, E_A, JAN, AWAY, ("2600.00", "2150.00")),
    (ONE_PLACE, E_B, JAN, AWAY, ("1600.00", "1450.00")),
    # E_B and E_C belong to one owner: one job, at the site that pays more.
    (ONE_OWNER, E_B, JAN, AT, ("1000.00", "900.00")),
    (ONE_OWNER, E_C, JAN, AT, ("5000.00", "4500.00")),
    # The site that pays more stands in the earlier file; the basic is the latest.
    (PAID_BEFORE, E_B, JAN, AT, ("5000.00", "4000.00")),
    (PAID_BEFORE, E_C, JAN, AT, ("1000.00", "700.00")),
    # The site that pays more has a modelled place, the other a registered one.
    (MODEL_WINS, E_B, JAN, AT, ("1000.00", "900.00")),
    (MODEL_WINS, E_C, JAN, NOT_KNOWN, ("3000.00", "2600.00")),
    (HOMELESS, E_A, JAN, AT, ("2700.00", "2300.00")),
    (UNPAID, E_A, JAN, AT),
)


def site(job: JobMonth, cell: str, kind: str = "supported") -> SiteRecord:
    noted = kind == "modelled"
    return SiteRecord(
        job=job,
        cell=cell,
        source="SYN-roster",
        method="SYN-listed",
        version="SYN-1",
        kind=kind,
        assumption="SYN-assumed" if noted else "",
        scenario="SYN-scenario" if noted else "",
    )


SITES = (
    site((MOVED, E_A, JAN), SITE_X),
    site((MOVED, E_A, FEB), SITE_Y),
    site((ONE_PLACE, E_A, JAN), SITE_X),
    site((ONE_PLACE, E_B, JAN), SITE_X),
    site((MODEL, E_A, JAN), SITE_Y, "modelled"),
    site((MODEL_WINS, E_C, JAN), SITE_Y, "modelled"),
)


def world(folder: Path) -> tuple[Path, PlaceTable]:
    """The four invented feeds, linked, beside the places of the same jobs."""
    legal, sites, activities = register_rows()
    spells = [spell(m, p, e) | {"worksite_basis": f} for p, e, m, f, *_ in WORLD]
    # Each employer has two pay files a month; the second holds a repeated pay.
    held: dict[tuple[str, str, int], list[tuple[str, str, str]]] = defaultdict(list)
    for who, employer, month, _flag, *pay in WORLD:
        for copy, (net, basic) in enumerate(pay):
            held[employer, month, copy].append((who, net, basic))
    files, records = [], []
    for number, ((employer, month, _copy), rows) in enumerate(held.items(), 1):
        total = sum(Decimal(net) for _who, net, _basic in rows)
        file = salary_file(number, employer, month, f"{total}", f"{len(rows)}")
        # The basic of one owner is the latest: no two files share their time.
        files.append(file | {"file_created_at": f"2026-03-0{number}T00:00:00Z"})
        records += [
            salary_record(number, f"{at}", who, net=net, basic=basic)
            for at, (who, net, basic) in enumerate(rows, 1)
        ]
    lived = {(who, month) for who, _e, month, *_ in WORLD if who != HOMELESS}
    bundles = write_feeds(
        folder / "in",
        legal=legal,
        sites=sites,
        activities=activities,
        spells=spells,
        files=files,
        records=records,
        homes=[residence(month, who, CELL_C) for who, month in sorted(lived)],
    )
    output = folder / "linked"
    link(
        bundles,
        shown_months(),
        INVENTED_LINK_KEY,
        output,
        WORKER_NATIONALITIES,
        work_parent=link_work(output),
    )
    return output, place_table(spells, inputs(CELLS, SITES))


def inputs(cells, sites=()) -> PlaceInputs:
    return PlaceInputs(
        employer_cells=cells,
        register_source="SYN-register",
        employment_source="SYN-employment",
        sites=sites,
    )


def linked_pay(output: Path, places: PlaceTable) -> dict[JobMonth, dict[str, str]]:
    """The linked row of each paid job; a job that stands twice in a month refuses."""
    names = {
        (token("person", who), token("establishment", employer), month): (
            who,
            employer,
            month,
        )
        for who, employer, month in (row.job for row in places.rows)
    }
    rows = [
        (names[row["person_token"], row["establishment_token"], row["month"]], row)
        for row in table(output / "linked_job_month.csv")
    ]
    stands = Counter(job for job, _row in rows)
    assert [job for job, count in stands.items() if count > 1] == []
    return {job: row for job, row in rows if row["net_salary"]}


def pay_by_place(
    output: Path, places: PlaceTable
) -> tuple[dict[tuple[str, str], tuple[int, Decimal, Decimal]], Counter[str]]:
    """Jobs, net and basic of each cell and month, and the jobs left out by word."""
    paid = linked_pay(output, places)
    cells = wage_places(places, sorted(paid))
    basis = {row.job: row.basis for row in places.rows}
    sums: dict[tuple[str, str], tuple[int, Decimal, Decimal]] = {}
    for job, cell in cells.items():
        count, net, basic = sums.get((cell, job[2]), (0, Decimal(0), Decimal(0)))
        sums[cell, job[2]] = (
            count + 1,
            net + Decimal(paid[job]["net_salary"]),
            basic + Decimal(paid[job]["basic_salary"]),
        )
    return sums, Counter(basis[job] for job in paid if job not in cells)


def tally(count: int, net: str, basic: str) -> tuple[int, Decimal, Decimal]:
    return count, Decimal(net), Decimal(basic)


def test_t1_each_pay_stands_at_one_place_or_at_none(tmp_path):
    sums, left = pay_by_place(*world(tmp_path))
    assert sums == {
        # known, the first of two employers, and the person without a home
        (CELL_A, JAN): tally(3, "9700.00", "8000.00"),
        # the second of two employers, and one owner whose earlier file pays more:
        # both nets at that site, with the basic of the later file
        (CELL_B, JAN): tally(2, "7500.00", "2100.00"),
        # one owner: both pays once, at the site that pays more
        (CELL_C, JAN): tally(1, "6000.00", "4500.00"),
        # the moved person in January, and two employers at one site
        (SITE_X, JAN): tally(3, "6400.00", "5600.00"),
        (SITE_Y, FEB): tally(1, "2300.00", "2000.00"),
    }
    # One owner with a modelled place: the pay does not go to the other site.
    assert left == {UNKNOWN: 1, UNSUPPORTED: 1, MODELLED: 2}


def test_t2_the_places_of_the_same_jobs_by_word(tmp_path):
    _output, places = world(tmp_path)
    found = {row.job: (row.basis, row.cell) for row in places.rows}
    assert found == {
        (KNOWN, E_A, JAN): (RELIABLE, CELL_A),
        (NO_PLACE, E_A, JAN): (UNKNOWN, ""),
        (POSTED, E_A, JAN): (UNSUPPORTED, ""),
        (MOVED, E_A, JAN): (SUPPORTED, SITE_X),
        (MOVED, E_A, FEB): (SUPPORTED, SITE_Y),
        (MODEL, E_A, JAN): (MODELLED, SITE_Y),
        (TWICE, E_A, JAN): (RELIABLE, CELL_A),
        (TWO_PLACES, E_A, JAN): (RELIABLE, CELL_A),
        (TWO_PLACES, E_B, JAN): (RELIABLE, CELL_B),
        (ONE_PLACE, E_A, JAN): (SUPPORTED, SITE_X),
        (ONE_PLACE, E_B, JAN): (SUPPORTED, SITE_X),
        (ONE_OWNER, E_B, JAN): (RELIABLE, CELL_B),
        (ONE_OWNER, E_C, JAN): (RELIABLE, CELL_C),
        (PAID_BEFORE, E_B, JAN): (RELIABLE, CELL_B),
        (PAID_BEFORE, E_C, JAN): (RELIABLE, CELL_C),
        (MODEL_WINS, E_B, JAN): (RELIABLE, CELL_B),
        (MODEL_WINS, E_C, JAN): (MODELLED, SITE_Y),
        (HOMELESS, E_A, JAN): (RELIABLE, CELL_A),
        (UNPAID, E_A, JAN): (RELIABLE, CELL_A),
    }


def test_t3_a_repeated_pay_and_a_missing_home(tmp_path):
    output, _places = world(tmp_path)
    jobs = {
        (row["person_token"], row["establishment_token"]): row
        for row in table(output / "linked_job_month.csv")
    }
    twice = jobs[token("person", TWICE), token("establishment", E_A)]
    assert (twice["net_salary"], twice["basic_salary"]) == ("", "")
    lived = {row["person_token"] for row in table(output / "linked_resident_month.csv")}
    assert (token("person", HOMELESS), token("establishment", E_A)) in jobs
    assert token("person", HOMELESS) not in lived
    # A resident stands once, however many jobs the person has.
    assert Counter(
        row["person_token"]
        for row in table(output / "linked_resident_month.csv")
        if row["month"] == JAN
    ) == dict.fromkeys(lived, 1)


@pytest.mark.parametrize("who", [KNOWN, UNPAID], ids=["paid", "unpaid"])
def test_t3_a_linked_job_that_stands_twice_in_a_month_is_seen(tmp_path, who):
    output, places = world(tmp_path)
    path = output / "linked_job_month.csv"
    lines = path.read_text("utf-8").splitlines(keepends=True)
    (row,) = (line for line in lines if token("person", who) in line)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(row)
    with pytest.raises(AssertionError) as seen:
        pay_by_place(output, places)
    assert repr((who, E_A, JAN)) in str(seen.value)


@pytest.fixture(scope="module")
def window(tmp_path_factory) -> Window:
    return generate(tmp_path_factory.mktemp("generated"), *invented_walk())


def flagged(made: Window) -> tuple[Mapping[str, str | None], ...]:
    """The invented jobs of the swap; in the last month every flag occurs."""
    flags = (AT, AWAY, NOT_KNOWN)
    people = sorted({row["person_id"] for row in job_rows(made.root)})
    turn = {who: flags[at % len(flags)] for at, who in enumerate(people)}
    return tuple(
        row | {"worksite_basis": turn[row["person_id"]]}
        if row["reference_month"] == LAST
        else row
        for row in invented_jobs(made)
    )


def cells_of(rows) -> dict[tuple[str, str], str]:
    """An invented cell of its own for every employer."""
    names = sorted({row["establishment_id"] for row in rows})
    return {
        (name, row["reference_month"]): f"{names.index(name) + 100}"
        for row in rows
        for name in [row["establishment_id"]]
    }


def sites_of(rows) -> tuple[SiteRecord, ...]:
    """A source of its own for every second posted job of the last month."""
    posted = sorted(
        (row["person_id"], row["establishment_id"], LAST)
        for row in rows
        if row["worksite_basis"] == AWAY
    )
    return tuple(site(job, SITE_X) for job in posted[::2])


def test_t4_a_handed_jobs_file_gives_the_same_places_through_the_door(window, tmp_path):
    made = copy_case(window, tmp_path / "jobs")
    handed = flagged(made)
    beside = inputs(cells_of(handed), sites_of(handed))
    result = inject_employment_swap(job_request(made, handed))
    assert result.conformance.verdict == "pass"
    written = table(result.bundle / "employment_spell.csv")
    places = place_table(written, beside)
    assert places.rows == place_table(handed, beside).rows
    last = Counter(row.basis for row in places.rows if row.job[2] == LAST)
    assert set(last) == {RELIABLE, SUPPORTED, UNSUPPORTED, UNKNOWN}
    # Another handed file with the same meaning: other titles, rows turned round.
    other = tuple(row | {"occupation_text": "invented other"} for row in handed[::-1])
    again = inject_employment_swap(job_request(made, other, "again"))
    assert (
        place_table(table(again.bundle / "employment_spell.csv"), beside).rows
        == places.rows
    )
    assert pay_by_place(again.link_output, places) == pay_by_place(
        result.link_output, places
    )


def test_t5_an_unknown_flag_stops_at_the_door(window, tmp_path):
    made = copy_case(window, tmp_path / "flag")
    first, *rest = flagged(made)
    request = job_request(made, (first | {"worksite_basis": "invented word"}, *rest))
    expect_refusal(
        lambda: inject_employment_swap(request), "FEED_REFUSED", request.link_output
    )


def test_t6_a_handed_pay_file_changes_the_pay_and_not_one_place(window, tmp_path):
    made = copy_case(window, tmp_path / "pay")
    assert unlinked(linked(made, "without")) == {}
    jobs = [dict(row) for row in flagged(made)]
    places = place_table(jobs, inputs(cells_of(jobs), sites_of(jobs)))
    raw, expected = invented_pay(made)
    result = inject_wage_swap(pay_request(made, raw))
    assert result.conformance.verdict == "pass"
    before, left_before = pay_by_place(made.root / "without", places)
    after, left_after = pay_by_place(result.link_output, places)
    assert left_after == left_before
    assert set(after) == set(before)
    # Ten more of basic and of net for each job of the last month, once.
    for key, (count, net, basic) in after.items():
        more = 10 * count if key[1] == LAST else 0
        assert (count, net - more, basic - more) == before[key]
    basis = {row.job: row for row in places.rows}
    by_hand: dict[str, tuple[int, Decimal, Decimal]] = {}
    for (employer, who), record in expected.items():
        row = basis[who, employer, LAST]
        if row.basis in LOCATED:
            count, net, basic = by_hand.get(row.cell, tally(0, "0", "0"))
            by_hand[row.cell] = (
                count + 1,
                net + Decimal(record["net_salary"]),
                basic + Decimal(record["basic_salary"]),
            )
    assert {key[0]: value for key, value in after.items() if key[1] == LAST} == by_hand
    assert by_hand
