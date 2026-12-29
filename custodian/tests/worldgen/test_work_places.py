"""The basis of each place of work, on invented jobs only (decision 0138)."""

from __future__ import annotations

from collections import Counter
from dataclasses import fields, replace

import pytest
from custodian.tests.worldgen.test_month_feed import rows as feed_rows
from custodian.tests.worldgen.test_month_feed import write
from custodian.tests.worldgen.test_month_spells import walk_for
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.employment.places import (
    AMBIGUOUS,
    BASES,
    LOCATED,
    MODELLED,
    RELIABLE,
    SUPPORTED,
    UNKNOWN,
    UNSUPPORTED,
    PlaceError,
    PlaceInputs,
    PlaceRow,
    SiteRecord,
    check_places,
    first_world,
    job_months,
    place_table,
    wage_places,
)

JAN, FEB = "2025-01", "2025-02"
AT, AWAY = "registered_address", "deployed_elsewhere"


def record(person, employer, month, flag):
    return {
        "person_id": person,
        "establishment_id": employer,
        "reference_month": month,
        "worksite_basis": flag,
    }


def site(job, cell, kind="supported", **more):
    values = {
        "job": job,
        "cell": cell,
        "source": "SYN-roster",
        "method": "SYN-listed",
        "version": "SYN-1",
        "kind": kind,
    }
    if kind == "modelled":
        values |= {"assumption": "SYN-assumed", "scenario": "SYN-scenario"}
    return SiteRecord(**(values | more))


# Two employers: A with a cell in both months, B without one in February.
CELLS = {("A", JAN): "cellA", ("A", FEB): "cellA", ("B", JAN): "cellB", ("B", FEB): ""}
RECORDS = [
    record("p1", "A", JAN, AT),
    record("p1", "B", JAN, AT),  # a second employer in the same month
    record("p2", "B", FEB, AT),  # at an address that has no cell
    record("p3", "A", JAN, AWAY),  # a flag alone
    record("p4", "A", JAN, AWAY),
    record("p4", "A", FEB, AWAY),  # the site changed
    record("p5", "A", JAN, AWAY),  # two sites in one month
    record("p6", "A", JAN, "unknown"),
    record("p7", "A", JAN, "unknown"),  # a model alone
    record("p8", "A", JAN, AT),  # two spells of one month disagree
    record("p8", "A", JAN, AWAY),
    record("p9", "A", JAN, AT),  # a source contradicts the flag
]
SITES = (
    site(("p4", "A", JAN), "cellX"),
    site(("p4", "A", FEB), "cellY"),
    site(("p5", "A", JAN), "cellX"),
    site(("p5", "A", JAN), "cellY"),
    site(("p7", "A", JAN), "cellZ", "modelled"),
    site(("p9", "A", JAN), "cellX"),
)
EXPECTED = {
    ("p1", "A", JAN): (RELIABLE, "cellA"),
    ("p1", "B", JAN): (RELIABLE, "cellB"),
    ("p2", "B", FEB): (UNSUPPORTED, ""),
    ("p3", "A", JAN): (UNSUPPORTED, ""),
    ("p4", "A", JAN): (SUPPORTED, "cellX"),
    ("p4", "A", FEB): (SUPPORTED, "cellY"),
    ("p5", "A", JAN): (AMBIGUOUS, ""),
    ("p6", "A", JAN): (UNKNOWN, ""),
    ("p7", "A", JAN): (MODELLED, "cellZ"),
    ("p8", "A", JAN): (AMBIGUOUS, ""),
    ("p9", "A", JAN): (AMBIGUOUS, ""),
}


def inputs(sites=SITES, cells=None):
    return PlaceInputs(
        employer_cells=CELLS if cells is None else cells,
        register_source="SYN-register",
        employment_source="SYN-employment",
        sites=sites,
    )


def refusal(call):
    """The closed word, or the name of a fault that is no refusal."""
    try:
        call()
    except PlaceError as error:
        assert error.__cause__ is None and error.__context__ is None
        return str(error)
    except Exception as error:
        return type(error).__name__
    return "not refused"


def test_t1_each_word_by_hand():
    table = place_table(RECORDS, inputs())
    assert {row.job: (row.basis, row.cell) for row in table.rows} == EXPECTED
    assert table.counts == {
        RELIABLE: 2,
        SUPPORTED: 2,
        MODELLED: 1,
        UNKNOWN: 1,
        AMBIGUOUS: 3,
        UNSUPPORTED: 2,
    }
    by_job = {row.job: row for row in table.rows}
    assert by_job["p1", "A", JAN].source == "SYN-register"
    assert by_job["p3", "A", JAN].source == "SYN-employment"
    assert by_job["p4", "A", JAN].source == "SYN-roster"
    modelled = by_job["p7", "A", JAN]
    assert (modelled.assumption, modelled.scenario) == ("SYN-assumed", "SYN-scenario")
    for row in table.rows:
        assert row.source and row.method and row.version


@pytest.mark.parametrize(
    ("flag", "own", "sites", "expected"),
    [
        (AT, "cellA", ["cellA"], (RELIABLE, "cellA")),
        (AWAY, "cellA", ["cellA"], (AMBIGUOUS, "")),
        (AT, "", ["cellX"], (AMBIGUOUS, "")),
        (AWAY, "", ["cellX"], (SUPPORTED, "cellX")),
        (AWAY, "cellA", ["cellX", "cellX"], (SUPPORTED, "cellX")),
        ("unknown", "cellA", ["cellX"], (UNKNOWN, "")),
        ("unknown", "cellA", [], (UNKNOWN, "")),
    ],
)
def test_t2_a_flag_and_a_source_together(flag, own, sites, expected):
    job = ("p", "A", JAN)
    table = place_table(
        [record("p", "A", JAN, flag)],
        inputs([site(job, cell) for cell in sites], {("A", JAN): own}),
    )
    assert [(row.basis, row.cell) for row in table.rows] == [expected]


def test_t2_two_sources_of_one_place_do_not_hang_on_their_order():
    job = ("p", "A", JAN)
    pair = [site(job, "cellX", source="SYN-late"), site(job, "cellX", source="SYN-a")]
    for sites in (pair, pair[::-1]):
        (row,) = place_table([record("p", "A", JAN, AWAY)], inputs(sites)).rows
        assert (row.basis, row.cell, row.source) == (SUPPORTED, "cellX", "SYN-a")


def test_t3_a_model_never_displaces_and_never_locates():
    at, away = ("p", "A", JAN), ("q", "A", JAN)
    data = inputs(
        [
            site(at, "cellZ", "modelled"),
            site(away, "cellX"),
            site(away, "cellZ", "modelled"),
        ]
    )
    table = place_table([record("p", "A", JAN, AT), record("q", "A", JAN, AWAY)], data)
    assert [(row.basis, row.cell) for row in table.rows] == [
        (RELIABLE, "cellA"),
        (SUPPORTED, "cellX"),
    ]
    assert first_world(table) is table
    whole = place_table(RECORDS, inputs())
    assert refusal(lambda: first_world(whole)) == "place_modelled"
    assert ("p7", "A", JAN) not in wage_places(whole, sorted(EXPECTED))


@pytest.mark.parametrize("basis", BASES)
@pytest.mark.parametrize("fault", ["cell", "source", "method", "version", "note"])
def test_t4_a_wrong_row_of_each_word_refuses(basis, fault):
    data = inputs()
    good = place_table(RECORDS, data).rows
    at = next(i for i, row in enumerate(good) if row.basis == basis)
    row = good[at]
    if fault == "cell":
        wrong, code = replace(row, cell="" if row.cell else "cellA"), "place_cell"
    elif fault == "note":
        text = "" if basis == MODELLED else "SYN-scenario"
        wrong, code = replace(row, scenario=text), "place_note"
    else:
        wrong, code = replace(row, **{fault: ""}), "place_origin"
    rows = [*good[:at], wrong, *good[at + 1 :]]
    assert refusal(lambda: check_places(rows, job_months(RECORDS), data)) == code


def test_t5_a_place_without_its_ground_refuses():
    data = inputs()
    jobs = job_months(RECORDS)
    good = {row.job: row for row in place_table(RECORDS, data).rows}

    def code(job, **change):
        rows = good | {job: replace(good[job], **change)}
        return refusal(lambda: check_places(list(rows.values()), jobs, data))

    # The employer's cell for a deployed job, under either word.
    assert code(("p3", "A", JAN), basis=RELIABLE, cell="cellA") == "place_support"
    assert code(("p3", "A", JAN), basis=SUPPORTED, cell="cellA") == "place_support"
    # A place that no record names, a flag that does not stand, a wrong cell.
    assert code(("p3", "A", JAN), basis=SUPPORTED, cell="cellX") == "place_support"
    assert code(("p6", "A", JAN), basis=RELIABLE, cell="cellA") == "place_support"
    assert code(("p1", "A", JAN), cell="cellX") == "place_support"
    assert code(("p4", "A", JAN), cell="cellY") == "place_support"
    assert code(("p1", "A", JAN), basis="SYN-other") == "place_basis"


def test_t5_a_model_never_gives_a_deployed_job_the_cell_of_its_employer():
    job, records = ("p", "A", JAN), [record("p", "A", JAN, AWAY)]
    data = inputs([site(job, "cellA", "modelled")])
    (row,) = place_table(records, data).rows
    assert (row.basis, row.cell) == (AMBIGUOUS, "")
    handed = replace(
        row,
        basis=MODELLED,
        cell="cellA",
        source="SYN-roster",
        method="SYN-listed",
        version="SYN-1",
        assumption="SYN-assumed",
        scenario="SYN-scenario",
    )
    jobs = job_months(records)
    assert refusal(lambda: check_places([handed], jobs, data)) == "place_support"
    # An unknown flag contradicts nothing: the model stays a model.
    (other,) = place_table([record("p", "A", JAN, "unknown")], data).rows
    assert (other.basis, other.cell) == (MODELLED, "cellA")


def test_t5_a_table_that_the_evidence_does_not_give_refuses():
    model = site(("p1", "A", JAN), "cellZ", "modelled")
    data = inputs((*SITES, model))
    jobs = job_months(RECORDS)
    good = {row.job: row for row in place_table(RECORDS, data).rows}
    listed = {"source": "SYN-roster", "method": "SYN-listed", "version": "SYN-1"}
    noted = {"assumption": "SYN-assumed", "scenario": "SYN-scenario"}

    def code(job, **change):
        rows = good | {job: replace(good[job], **change)}
        return refusal(lambda: check_places(list(rows.values()), jobs, data))

    assert code(("p1", "A", JAN)) == "not refused"
    # One of two competing sites, and a place that a source contradicts.
    for cell in ("cellX", "cellY"):
        assert code(("p5", "A", JAN), basis=SUPPORTED, cell=cell, **listed) == (
            "place_support"
        )
    register = {"source": "SYN-register", "method": "recorded_basis", "version": "v1"}
    contradicted = ("p9", "A", JAN)
    assert code(contradicted, basis=RELIABLE, cell="cellA", **register) == (
        "place_support"
    )
    # A model in the place of a reliable place, with a record of it and without.
    for job, cell in ((("p1", "A", JAN), "cellZ"), (("p1", "B", JAN), "cellZ")):
        assert code(job, basis=MODELLED, cell=cell, **listed, **noted) == (
            "place_support"
        )
    # A place that stands, called unknown, and one unknown thing called another.
    assert code(("p4", "A", JAN), basis=UNKNOWN, cell="") == "place_support"
    assert code(("p6", "A", JAN), basis=UNSUPPORTED) == "place_support"
    # Another origin or note than the evidence has.
    for job in (("p1", "A", JAN), ("p4", "A", JAN), ("p3", "A", JAN)):
        for name in ("source", "method", "version"):
            assert code(job, **{name: "SYN-other"}) == "place_origin"
    for name in noted:
        assert code(("p7", "A", JAN), **{name: "SYN-other"}) == "place_note"


@pytest.mark.parametrize("name", ["register_source", "employment_source"])
def test_t5_a_table_whose_own_source_has_no_name_refuses(name):
    data = replace(inputs(), **{name: ""})
    assert refusal(lambda: place_table(RECORDS, data)) == "place_origin"


def test_t5_a_check_on_its_own_reads_the_records_as_the_table_does():
    jobs = job_months(RECORDS)
    good = place_table(RECORDS, inputs()).rows
    for extra, code in (
        (site(("p", "Z", JAN), "x"), "place_job_absent"),
        (site(("p3", "A", JAN), "x", "SYN-kind"), "place_basis"),
        (site(("p3", "A", JAN), ""), "place_support"),
    ):
        data = inputs((*SITES, extra))
        assert refusal(lambda d=data: check_places(good, jobs, d)) == code


def test_t2_two_models_that_differ_only_in_their_scenario_are_ambiguous():
    job = ("p", "A", JAN)
    pair = [site(job, "x", "modelled"), site(job, "x", "modelled", scenario="SYN-b")]
    (row,) = place_table([record("p", "A", JAN, "unknown")], inputs(pair)).rows
    assert (row.basis, row.cell) == (AMBIGUOUS, "")


def test_t6_each_job_and_month_once():
    data = inputs()
    jobs = job_months(RECORDS)
    good = place_table(RECORDS, data).rows
    check = lambda rows: refusal(lambda: check_places(rows, jobs, data))  # noqa: E731
    assert check(good[1:]) == "place_missing"
    assert check((*good, good[0])) == "place_doubled"
    assert check((*good[1:], replace(good[0], job=("p1", "A", FEB)))) == (
        "place_job_absent"
    )


@pytest.mark.parametrize(
    ("records", "sites", "cells", "code"),
    [
        ([record("p", "A", JAN, "SYN-flag")], (), CELLS, "place_basis"),
        ([record("p", "C", JAN, AT)], (), CELLS, "place_employer_absent"),
        ([], [site(("p", "A", FEB), "x")], CELLS, "place_job_absent"),
        (None, [site(("p", "A", JAN), "")], CELLS, "place_support"),
        (None, [site(("p", "A", JAN), "x", source="")], CELLS, "place_support"),
        (None, [site(("p", "A", JAN), "x", method="")], CELLS, "place_support"),
        (None, [site(("p", "A", JAN), "x", version="")], CELLS, "place_support"),
        (None, [site(("p", "A", JAN), "x", "SYN-kind")], CELLS, "place_basis"),
        (
            None,
            [site(("p", "A", JAN), "x", "modelled", assumption="")],
            CELLS,
            "place_note",
        ),
        (
            None,
            [site(("p", "A", JAN), "x", "modelled", scenario="")],
            CELLS,
            "place_note",
        ),
    ],
)
def test_t7_an_input_that_says_too_little_refuses(records, sites, cells, code):
    rows = [record("p", "A", JAN, AWAY)] if records is None else records
    assert refusal(lambda: place_table(rows, inputs(sites, cells))) == code


def test_t8_wages_take_a_place_once_and_only_a_located_one():
    table = place_table(RECORDS, inputs())
    assert wage_places(table, sorted(EXPECTED)) == {
        ("p1", "A", JAN): "cellA",
        ("p1", "B", JAN): "cellB",
        ("p4", "A", JAN): "cellX",
        ("p4", "A", FEB): "cellY",
    }
    job = ("p1", "A", JAN)
    assert refusal(lambda: wage_places(table, [job, job])) == "place_doubled"
    absent = ("p1", "A", FEB)
    assert refusal(lambda: wage_places(table, [absent])) == "place_missing"


def test_t9_nothing_is_printed_and_no_personal_field_stands():
    data = inputs()
    table = place_table(RECORDS, data)
    for value in (data, table, *table.rows, *SITES):
        assert repr(value) == str(value) == ""
    assert [field.name for field in fields(PlaceRow)] == [
        "job",
        "basis",
        "cell",
        "source",
        "method",
        "version",
        "assumption",
        "scenario",
    ]


def test_t10_the_generated_feed_gives_unknown_for_every_job(tmp_path):
    assert write(walk_for(300), tmp_path).report.verdict == "pass"
    rows = feed_rows(tmp_path)
    keys = {(r["person_id"], r["establishment_id"], r["reference_month"]) for r in rows}
    cells = {(employer, month): "cellA" for _person, employer, month in keys}
    table = place_table(rows, inputs((), cells))
    assert {row.job for row in table.rows} == keys
    assert table.counts == dict.fromkeys(BASES, 0) | {UNKNOWN: len(keys)}
    assert first_world(table) is table
    assert wage_places(table, sorted(keys)) == {}
    # A handed-in feed of the same shape with the flag, and the rows turned round.
    handed = [row | {"worksite_basis": AT} for row in rows]
    known = place_table(handed, inputs((), cells))
    assert known.counts[RELIABLE] == len(keys)
    assert place_table(handed[::-1], inputs((), cells)).rows == known.rows


@settings(deadline=None, max_examples=150)
@given(st.data())
def test_t11_drawn_every_job_and_month_is_accounted_for(data):
    keys = st.tuples(
        st.sampled_from("pqr"), st.sampled_from("AB"), st.sampled_from([JAN, FEB])
    )
    flags = data.draw(
        st.dictionaries(keys, st.sampled_from([AT, AWAY, "unknown"]), min_size=1)
    )
    drawn = data.draw(
        st.lists(
            st.tuples(
                st.sampled_from(sorted(flags)),
                st.sampled_from(["cellA", "cellX", "cellY"]),
                st.sampled_from(["supported", "modelled"]),
            )
        )
    )
    records = [record(*job, flag) for job, flag in flags.items()]
    given_inputs = inputs([site(*entry) for entry in drawn])
    table = place_table(records, given_inputs)
    assert sum(table.counts.values()) == len(flags) == len(table.rows)
    assert table.counts == dict.fromkeys(BASES, 0) | Counter(
        row.basis for row in table.rows
    )
    for row in table.rows:
        own = CELLS[row.job[1:]]
        named = {
            cell for job, cell, kind in drawn if (job, kind) == (row.job, "supported")
        }
        if row.basis in LOCATED:
            assert row.cell == (own if flags[row.job] == AT else min(named))
            assert flags[row.job] == AT or (named == {row.cell} and row.cell != own)
        elif row.basis == MODELLED:
            assert (row.job, row.cell, "modelled") in drawn
            assert flags[row.job] != AWAY or row.cell != own
        else:
            assert row.cell == ""
    turned = place_table(records[::-1], inputs([site(*entry) for entry in drawn[::-1]]))
    assert turned.rows == table.rows
