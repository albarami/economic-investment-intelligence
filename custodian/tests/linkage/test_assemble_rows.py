"""Hand-worked assembly fields and counters for S4-T03 survivors."""

from dataclasses import replace
from decimal import Decimal

from linkage_fixtures import (
    E_A,
    E_ABSENT,
    G_ONE,
    L_ONE,
    P_JOINER,
    P_LEAVER,
    P_STAYER,
    register_rows,
    residence,
    salary_file,
    salary_record,
    spell,
)

from eii_custodian.linkage.assemble import (
    Resident,
    _jobs,
    _maps,
    _pay,
    _residents,
    _resolve,
    _spells,
    assemble,
)
from eii_custodian.linkage.bundles import Loaded


def _loaded() -> Loaded:
    """Invented in-memory stage input using the existing fixture builders."""
    legal, sites, _activities = register_rows(("2026-01",))
    return Loaded(
        legal_entity=(legal[0],),
        establishment=(sites[0],),
        employment_spell=(spell("2026-01", P_STAYER, E_A),),
        salary_file=(salary_file(1, E_A, "2026-01", "3000.00", "1"),),
        salary_record=(salary_record(1, "1", P_STAYER),),
        residence=(residence("2026-01", P_STAYER, "42"),),
        seen_identifiers=frozenset(),
        registration_numbers=frozenset(),
        rejected_identifiers=0,
        tie={E_A: (3, "E"), G_ONE: (5, "G")},
        fallback_group={L_ONE: G_ONE},
    )


def test_resolve_missing_month() -> None:
    """Survivors 41-42: an unrepresented month has no employer match."""
    assert _resolve(E_A, "2026-02", {}, {}, frozenset()) is None


def test_spell_optional_fields_default_to_empty() -> None:
    """Survivors 43-48: absent optional source columns stay empty strings."""
    loaded = _loaded()
    row = dict(loaded.employment_spell[0])
    del row["occupation_code"]
    del row["nationality_group"]
    sites, _entities = _maps(loaded)
    assert _spells((row,), sites) == ({(P_STAYER, E_A, "2026-01"): ("", "")}, 0, 0, 0)


def test_outside_counts_accumulate_across_people() -> None:
    """Survivor 49: two outside people contribute one row each."""
    sites, _entities = _maps(_loaded())
    rows = (
        spell("2026-01", P_STAYER, E_A, start="2026-02-01"),
        spell("2026-01", P_LEAVER, E_A, start="2026-02-01"),
    )
    # One outside row plus one outside row = two; no open job or overlap.
    assert _spells(rows, sites) == ({}, 0, 0, 2)


def test_absent_sites_count_every_row_and_keep_later_month() -> None:
    """Survivors 50-52: absent January does not stop the present February."""
    loaded = _loaded()
    site = dict(loaded.establishment[0], as_of_date="2026-02-28")
    sites = {("2026-02", E_A): site}
    rows = (
        spell("2026-01", P_STAYER, E_A),
        spell("2026-02", P_STAYER, E_A),
        spell("2026-01", P_LEAVER, E_A),
    )
    # Two January rows lack a site; February contributes exactly one index key.
    assert _spells(rows, sites) == (
        {(P_STAYER, E_A, "2026-02"): ("1111", "invented_group_alpha")},
        0,
        2,
        0,
    )


def test_missing_pay_partners_do_not_stop_later_records() -> None:
    """Survivors 53-56: two missing files and two absent employers precede pay."""
    loaded = replace(
        _loaded(),
        salary_file=(
            salary_file(1, E_A, "2026-01", "3000.00", "1"),
            salary_file(2, E_ABSENT, "2026-01", "6000.00", "2"),
        ),
        salary_record=(
            salary_record(3, "1", P_STAYER),
            salary_record(3, "2", P_LEAVER),
            salary_record(2, "1", P_STAYER),
            salary_record(2, "2", P_LEAVER),
            salary_record(1, "1", P_STAYER),
        ),
    )
    sites, entities = _maps(loaded)
    paid, absent, combined, file_absent, duplicates = _pay(loaded, sites, entities)
    # Each of the two unmatched categories has two records; the last one links.
    assert (absent, combined, file_absent, duplicates) == (2, 0, 2, 0)
    assert set(paid) == {(P_STAYER, E_A, "2026-01")}
    assert paid[(P_STAYER, E_A, "2026-01")].net_text == "3000.00"


def test_duplicate_buckets_do_not_stop_later_pay() -> None:
    """Survivors 57-58 and 60: reject both duplicate buckets then retain days."""
    loaded = replace(
        _loaded(),
        salary_record=(
            salary_record(1, "1", P_LEAVER),
            salary_record(1, "2", P_LEAVER),
            salary_record(1, "3", P_JOINER),
            salary_record(1, "4", P_JOINER),
            salary_record(1, "5", P_STAYER, days="17"),
        ),
    )
    sites, entities = _maps(loaded)
    paid, absent, combined, file_absent, duplicates = _pay(loaded, sites, entities)
    # Two monthly duplicates for each of two people = four rejected records.
    assert (absent, combined, file_absent, duplicates) == (0, 0, 0, 4)
    assert set(paid) == {(P_STAYER, E_A, "2026-01")}
    assert paid[(P_STAYER, E_A, "2026-01")].days == 17


def test_wage_without_spell_counts_sources_across_people() -> None:
    """Survivor 61: two biweekly sources and one monthly source lack spells."""
    loaded = replace(
        _loaded(),
        employment_spell=(),
        salary_record=(
            salary_record(1, "1", P_LEAVER, frequency="B"),
            salary_record(1, "2", P_LEAVER, frequency="B"),
            salary_record(1, "3", P_JOINER),
        ),
    )
    sites, entities = _maps(loaded)
    paid, *_counts = _pay(loaded, sites, entities)
    # Two sources for the leaver plus one for the joiner = three, not two buckets.
    assert _jobs({}, paid, sites, {}, loaded.tie, loaded.fallback_group) == ([], 3, 0)


def test_job_fields_and_unpaid_count() -> None:
    """Survivors 62-74, 76-89, 91-94: retain every internal field, not just CSV."""
    loaded = _loaded()
    site = dict(loaded.establishment[0])
    del site["registered_cell"]
    loaded = replace(
        loaded,
        establishment=(site,),
        employment_spell=(
            spell("2026-01", P_LEAVER, E_A),
            spell("2026-01", P_JOINER, E_A),
            spell("2026-01", P_STAYER, E_A),
        ),
    )
    built = assemble(loaded)
    # Two spells have no wage; the third has the fixture's one monthly record.
    assert built.unlinked["SPELL_WITHOUT_WAGE"] == 2
    assert [job.person for job in built.jobs] == [P_LEAVER, P_JOINER, P_STAYER]
    for job in built.jobs:
        assert job.cell == ""
        assert (job.establishment_ordinal, job.establishment_kind) == (3, "E")
        assert (job.group_ordinal, job.group_kind) == (5, "G")
    unpaid = built.jobs[0]
    # No wage: numeric staging placeholders are zero, all exported text empty.
    assert (unpaid.net, unpaid.basic, unpaid.extra, unpaid.deductions) == (
        Decimal("0"),
        Decimal("0"),
        Decimal("0"),
        Decimal("0"),
    )
    assert unpaid.days == 0
    assert unpaid.has_wage is False
    assert unpaid.days_exempt is False
    assert (
        unpaid.net_text,
        unpaid.basic_text,
        unpaid.extra_text,
        unpaid.deductions_text,
        unpaid.days_text,
    ) == ("", "", "", "", "")
    assert built.jobs[2].days == 20
    assert built.jobs[2].has_wage is True


def test_resident_defaults_and_missing_count() -> None:
    """Survivors 97-107: two unmatched homes precede one with optional fields absent."""
    jobs = assemble(_loaded()).jobs
    rows = (
        residence("2026-01", P_LEAVER, "42"),
        residence("2026-01", P_JOINER, "42"),
        {"as_of_date": "2026-01-31", "person_id": P_STAYER},
    )
    # The first two people have no job. The third has pay but no residence details.
    assert _residents(rows, jobs) == (
        (Resident("2026-01", P_STAYER, "", "", "", G_ONE, E_A, "3000.00"),),
        2,
    )


def test_unpaid_resident_does_not_copy_stale_pay_text() -> None:
    """Survivor 108: the has_wage flag governs even a supplied stale text field."""
    loaded = _loaded()
    job = replace(assemble(loaded).jobs[0], has_wage=False)
    residents, missing = _residents(loaded.residence, (job,))
    assert missing == 0
    assert residents[0].net_text == ""


def test_paid_marks_are_complete() -> None:
    """Survivors 112, 115-116, 119-120: marks preserve closed-domain evidence."""
    built = assemble(_loaded())
    assert built.job_marks == (
        frozenset(
            {
                "month",
                "registered_cell",
                "occupation_code",
                "wage_status",
                "net_salary",
                "basic_salary",
                "extra_income",
                "deductions",
                "working_days",
            }
        ),
    )
    assert built.resident_marks == (
        frozenset(
            {
                "month",
                "residence_cell",
                "cell_status",
                "housing_class",
                "net_salary",
            }
        ),
    )


def test_unpaid_marks_are_complete_without_pay() -> None:
    """Survivors 117-118, 121: no wage still has a status, but no pay mark."""
    built = assemble(replace(_loaded(), salary_file=(), salary_record=()))
    assert built.job_marks == (
        frozenset(
            {
                "month",
                "registered_cell",
                "occupation_code",
                "wage_status",
            }
        ),
    )
    assert built.resident_marks == (
        frozenset(
            {
                "month",
                "residence_cell",
                "cell_status",
                "housing_class",
            }
        ),
    )
