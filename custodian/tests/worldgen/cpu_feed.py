"""Run one invented feed in a fresh interpreter with child-only CPU affinity."""

import json
import os
import sys
from dataclasses import replace
from pathlib import Path

from custodian.tests.work_place import work_place
from linkage_fixtures import link_work


def _employment(inputs, output, seed, status):
    from custodian.tests.test_worldgen_stock import stock_inputs, stock_record
    from custodian.tests.worldgen.test_employment_gender import invented_gender
    from custodian.tests.worldgen.test_month_feed import TITLES, registers, rows
    from custodian.tests.worldgen.test_month_spells import DEFAULT

    from eii_custodian.worldgen.employment.feed import write_employment_feed
    from eii_custodian.worldgen.employment.gender import prepare_gender
    from eii_custodian.worldgen.employment.spells import CompanyMonths, derive_spells
    from eii_custodian.worldgen.employment.stock import (
        ABSENT_GENDER_STATE,
        build_december_stock,
    )
    from eii_custodian.worldgen.register.snapshot import identifier_mapping

    args = stock_inputs(inputs)
    state, declaration = (
        invented_gender(inputs / "gender")
        if status == "drawn"
        else (ABSENT_GENDER_STATE, None)
    )
    sums = {"gender_mix": state.table.sha256} if status == "drawn" else None
    stock = build_december_stock(
        *args,
        seed=seed,
        destination=output / "stock",
        gender=state,
        gender_declaration=declaration,
        input_record=stock_record(args[1], sums),
    )
    register, groups = args[0], args[4]
    # The stock fixture covers December alone. Supply a separate invented
    # full-window history on its keys, as in the monthly spell tests.
    identifiers = identifier_mapping(register, seed)
    companies = {}
    for row in register.rows:
        site, legal = identifiers[row.source + ":" + row.key]
        companies[site] = CompanyMonths(legal, row.section, None, None, row.key)
    walk = derive_spells(
        stock,
        companies,
        DEFAULT,
        groups,
        seed=seed,
        gender=prepare_gender(state, declaration),
    )
    months = registers(walk)
    result = write_employment_feed(
        walk,
        TITLES,
        months,
        groups.keys,
        output / "scratch",
        output / "feed",
        work_parent=work_place(output),
        seed=seed,
        gender_status=status,
        gender_declaration=declaration,
    )
    assert result.report.verdict == "pass", result.report.text()
    jobs = rows(output)
    assert jobs and all(bool(row["gender"]) == (status == "drawn") for row in jobs)
    bundles = _companions(inputs / "others", jobs, companies)
    return bundles, months, groups.keys


def _companions(folder, jobs, companies):
    """Use the actual generated worker and site keys in the invented linkage inputs."""
    from custodian.tests.worldgen.test_wage_feed import month_end
    from feed_builders import activity, establishment, legal_entity, residence_row
    from linkage_fixtures import salary_file, salary_record, write_feeds

    sites, entities, activities = {}, {}, {}
    homes, files, records = [], [], []
    for index, row in enumerate(jobs, 1):
        site, person, month = (
            row["establishment_id"],
            row["person_id"],
            row["reference_month"],
        )
        day = month_end(month)
        company = companies[site]
        legal = company.legal_entity
        entities[day, legal] = legal_entity(day, legal_entity_id=legal)
        sites[day, site] = establishment(
            day,
            establishment_id=site,
            legal_entity_id=legal,
            registration_number=company.registration_number,
        )
        activities[day, site] = activity(day, establishment_id=site)
        homes.append(residence_row(day, person_id=person))
        files.append(salary_file(index, site, month, "3000.00", "1"))
        records.append(salary_record(index, "1", person))
    return write_feeds(
        folder,
        legal=list(entities.values()),
        sites=list(sites.values()),
        activities=list(activities.values()),
        homes=homes,
        files=files,
        records=records,
        spells=[],
        period="2024-01/2025-12",
    )


def _residence(inputs, output, seed):
    from builders import write_bundle
    from custodian.tests.worldgen.month_support import write_catalogue
    from custodian.tests.worldgen.test_homes_months import BASE, CELL_A, CELL_B
    from custodian.tests.worldgen.test_month_feed import TITLES, registers
    from custodian.tests.worldgen.test_month_spells import GROUPS, SEED, rates, world

    from eii_custodian.worldgen.employment.feed import _row
    from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
    from eii_custodian.worldgen.employment.spells import derive_spells
    from eii_custodian.worldgen.residence.classes import draw_classes
    from eii_custodian.worldgen.residence.feed import write_residence_feed
    from eii_custodian.worldgen.residence.months import (
        DecemberHome,
        PreviousHome,
        monthly_homes,
        movers,
    )
    from eii_custodian.worldgen.residence.sites import place_sites

    # Hold upstream employment fixed so another seed must change the homes themselves.
    december, companies = world(240)
    legal = IdentifierSequence(SEED, "L")
    companies = {
        site: replace(company, legal_entity=legal.next())
        for site, company in sorted(companies.items())
    }
    walk = derive_spells(december, companies, rates(), GROUPS, seed=SEED)
    people = {
        spell.row["person_id"]: spell.row
        for spell in sorted(walk.spells, key=lambda spell: spell.first)
    }
    classes = draw_classes(
        (
            (
                person,
                row["occupation_group"]
                if row["occupation_group"] != "0"
                else "unmapped",
            )
            for person, row in sorted(people.items())
        ),
        BASE,
        seed,
    )
    labour = [
        (row.person_id, people[row.person_id]["establishment_id"])
        for row in classes
        if row.housing_class == "labour_accommodation"
    ]
    assert labour, "generated homes must exercise labour accommodation"
    totals = {
        "SYN-zone-a": len(labour) // 2,
        "SYN-zone-b": len(labour) - len(labour) // 2,
    }
    land_cells = dict.fromkeys(totals, (CELL_A, CELL_B))
    sites = place_sites(labour, totals, land_cells, BASE, seed)
    assert len(sites) >= 2, "generated homes must exercise multiple sites"
    cells = {person: site.cell for site in sites for person, _employer in site.persons}
    # Family cells and movers' previous cells are handed from the invented frame.
    homes = [
        DecemberHome(
            row.person_id,
            cells.get(row.person_id, CELL_A),
            "resolved",
            row.housing_class,
        )
        for row in classes
    ]
    moved = movers(walk, homes)
    assert moved, "generated homes must exercise movers"
    previous = [PreviousHome(person, CELL_B, "resolved") for person in moved]
    monthly = monthly_homes(walk, homes, previous, BASE, seed)
    result = write_residence_feed(
        monthly,
        write_catalogue(inputs / "cells.csv"),
        output / "scratch",
        output / "feed",
        work_parent=work_place(output),
        seed=seed,
    )
    assert result.report.verdict == "pass", result.report.text()
    jobs = [
        _row(spell, TITLES, month)
        for month in range(1, 25)
        for spell in walk.spells
        if spell.first <= month <= (spell.last or 24)
    ]
    bundles = _companions(inputs / "others", jobs, companies)
    bundles["employment.v1"] = write_bundle(
        bundles["employment.v1"],
        "employment.v1",
        {"employment_spell": jobs},
        reference_period="2024-01/2025-12",
    )
    return bundles, registers(walk), GROUPS.keys


def _generated(feed, status, inputs, output, seed):
    from linkage_fixtures import INVENTED_LINK_KEY

    from eii_custodian.conformance.models import NationalityList
    from eii_custodian.linkage import link

    if feed == "employment":
        bundles, months, groups = _employment(inputs, output, seed, status)
    elif feed == "residence":
        bundles, months, groups = _residence(inputs, output, seed)
    else:
        from custodian.tests.worldgen import test_wage_feed as wages

        # small_month reads the fixture's module seed. Keep it aligned with the writer.
        wages.SEED = seed
        result = wages.write(output, seed=seed)
        assert result.report.verdict == "pass", result.report.text()
        bundles = wages.other_feeds(inputs)
        months, groups = wages.REGISTERS, wages.GROUPS
    bundles[feed + ".v1"] = output / "feed"
    report = link(
        bundles,
        months,
        INVENTED_LINK_KEY,
        output / "link",
        NationalityList(values=groups),
        work_parent=link_work(output / "link"),
    )
    assert report.linked_job_months and report.linked_resident_months


def _handed(feed, inputs, output, seed):
    import employment_swap_fixture
    import residence_swap_fixture
    import wage_swap_fixture

    from eii_custodian.worldgen.adapters.employment_swap import inject_employment_swap
    from eii_custodian.worldgen.adapters.residence_swap import inject_residence_swap
    from eii_custodian.worldgen.adapters.wage_swap import inject_wage_swap

    fixture, inject = {
        "employment": (employment_swap_fixture, inject_employment_swap),
        "wages": (wage_swap_fixture, inject_wage_swap),
        "residence": (residence_swap_fixture, inject_residence_swap),
    }[feed]
    request = fixture.base_request(inputs)
    inject(
        replace(
            request, output_dir=output / "swap", link_output=output / "link", seed=seed
        )
    )


def main():
    case, work, seed, processors = sys.argv[1:]
    cpus = json.loads(processors)
    if cpus:
        os.sched_setaffinity(0, cpus)
    libraries = []

    def audit(event, args):
        if event == "ctypes.dlopen" and args[0]:
            libraries.append(Path(os.fsdecode(args[0])).name)

    sys.addaudithook(audit)
    from eii_custodian.conformance.feed import check_feed
    from eii_custodian.linkage.link import link

    feed, status = case.split("-")
    inputs, output = Path(work) / "inputs", Path(work) / "output"
    inputs.mkdir()
    output.mkdir()
    calls = []

    def record(frame, event, arg):
        # Observe the real functions even when their callers imported aliases.
        if event != "call":
            return
        if frame.f_code is check_feed.__code__:
            contract = frame.f_locals["contract"]
            bundle = frame.f_locals["bundle"]
        elif frame.f_code is link.__code__:
            contract = feed + ".v1"
            bundle = frame.f_locals["bundles"][contract]
        else:
            return
        calls.append(
            [frame.f_code.co_name, contract, bundle.relative_to(output).as_posix()]
        )

    sys.setprofile(record)
    try:
        if status == "handed":
            _handed(feed, inputs, output, seed)
        else:
            _generated(feed, status, inputs, output, seed)
    finally:
        sys.setprofile(None)
    actual = sorted(os.sched_getaffinity(0)) if cpus else []
    print(
        json.dumps(
            {
                "modules": sorted(sys.modules),
                "libraries": libraries,
                "calls": calls,
                "cpus": actual,
            }
        )
    )


if __name__ == "__main__":
    main()
