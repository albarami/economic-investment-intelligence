"""The finished producers called in their order, on invented inputs alone."""

from __future__ import annotations

import csv
import json
from collections import Counter
from collections.abc import Iterator
from dataclasses import replace
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests import test_worldgen_wages_guards as reference_fixture
from custodian.tests.test_worldgen_stock import stock_inputs
from custodian.tests.worldgen import test_month_producer as employment
from custodian.tests.worldgen.month_support import (
    month_rows,
    write_catalogue,
    write_words,
)
from custodian.tests.worldgen.test_homes_months import (
    CELL_A,
    CELL_B,
    FAMILY,
    LABOUR,
    RESOLVED,
    with_share,
)
from custodian.tests.worldgen.test_month_spells import rates
from custodian.tests.worldgen.test_wage_month_rows import (
    invented_level_rates,
    invented_wage_rates,
)
from linkage_fixtures import INVENTED_LINK_KEY

from eii_custodian.worldgen import build, invented_run
from eii_custodian.worldgen.calibration.further import GenderState
from eii_custodian.worldgen.employment import spells
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.month_producer import ConformanceFailure
from eii_custodian.worldgen.invented_run import (
    FEEDS,
    HandedHomes,
    InventedInputs,
    InventedRun,
    run_invented,
)
from eii_custodian.worldgen.register.reader import RegisterInputs
from eii_custodian.worldgen.register.snapshot import identifier_mapping
from eii_custodian.worldgen.register.words import read_register_words
from eii_custodian.worldgen.residence.months import DecemberHome, PreviousHome, movers
from eii_custodian.worldgen.sealed import SealedWorldError
from eii_custodian.worldgen.wages.coverage import CoveragePolicy
from eii_custodian.worldgen.wages.feed import WINDOW

SEED = "SYN-417"
PEOPLE = 200
# Handed by the run itself, never by the caller.
RUN_KEYS = (
    "stock_folder",
    "register_keys",
    "destination",
    "seed",
    "employers",
    "policy",
    "input_record",
)


def people(walk) -> list[str]:
    return sorted({spell.row["person_id"] for spell in walk.spells})


def policy(walk) -> CoveragePolicy:
    return CoveragePolicy(
        True, {"A": False, "B": False}, dict.fromkeys(people(walk), False)
    )


def homes(walk, _pay) -> HandedHomes:
    december = [
        DecemberHome(person, CELL_A, RESOLVED, FAMILY if index % 2 else LABOUR)
        for index, person in enumerate(people(walk))
    ]
    return HandedHomes(
        december,
        [PreviousHome(person, CELL_B, RESOLVED) for person in movers(walk, december)],
    )


def clean_register(root: Path) -> RegisterInputs:
    """62 invented companies that the quality rules accept, some registered late."""
    issued = {3: "2024-01-31", 4: "2024-02-01", 5: "2025-07-15", 6: "2025-12-31"}
    rows = tuple(
        replace(row, registration_issue_date=issued.get(int(row.key[-2:])))
        if row.source == "biz_register"
        else row
        for row in month_rows(root / "rows", later=False)
    )
    return replace(employment._full_window(root / "earlier"), rows=rows)


def words_of(folder: Path, registers, *more: tuple[str, ...]) -> Path:
    """One reviewed row for each word that the invented register publishes."""
    rows = set(more)
    for row in registers.rows:
        for field, value in (
            ("registration_status", "active"),
            ("licence_status", "active"),
            ("establishment_nationality", "syn_a"),
        ):
            published = getattr(row, field)
            if published:
                rows.add(
                    (
                        field,
                        row.source,
                        published,
                        "SYN list",
                        value,
                        "mapped",
                        "2026-12-01",
                    )
                )
    return write_words(folder / "words.csv", sorted(rows))


def inputs_of(root: Path, monkeypatch, **changes: object) -> InventedInputs:
    registers = clean_register(root)
    handed: list[object] = []

    def stock(folder: Path):
        args = stock_inputs(folder)
        return (registers, *args[1:])

    def december(*args, **_kwargs):
        handed[:] = args
        return real(*args, **_kwargs)

    # The fixture of the pay reference makes its own tables; the run takes them.
    real = reference_fixture.build_december_stock
    with monkeypatch.context() as patch:
        patch.setattr(reference_fixture, "stock_inputs", stock)
        patch.setattr(reference_fixture, "build_december_stock", december)
        (root / "sample").mkdir()
        pay = reference_fixture.fixture(root / "sample")
    _registers, table, parameters, mapping, groups, lineage = handed
    table = replace(
        table,
        companies=(replace(table.companies[0], companies=40),),
        workforce=(replace(table.workforce[0], employees=PEOPLE),),
    )
    return replace(
        InventedInputs(
            registers=registers,
            words=read_register_words(words_of(root, registers)),
            cell_catalogue=write_catalogue(root / "cells.csv"),
            table=table,
            gender=GenderState("not_drawn", None),
            gender_declaration=None,
            parameters=parameters,
            size_mapping=mapping,
            groups=groups,
            lineage=lineage,
            input_record=pay["input_record"],
            interim_register=False,
            rates=rates("0.05", "0.05", "0.5"),
            titles={"1": "SYN Weaver"},
            policy=policy,
            pay={key: value for key, value in pay.items() if key not in RUN_KEYS},
            homes=homes,
            homes_parameters=with_share("1"),
            wage_rates=invented_wage_rates(),
            level_rates=invented_level_rates(),
            late_filing_rate=Fraction(0),
            link_key=INVENTED_LINK_KEY,
            seed=SEED,
            scratch=root / "building",
            destination=root / "world",
        ),
        **changes,
    )


@pytest.fixture(scope="module")
def ready(tmp_path_factory) -> Iterator[InventedInputs]:
    with pytest.MonkeyPatch.context() as patch:
        yield inputs_of(tmp_path_factory.mktemp("run"), patch)


@pytest.fixture(scope="module")
def world(ready) -> InventedRun:
    return run_invented(ready)


def rows(folder: Path, name: str) -> list[dict[str, str]]:
    with (folder / f"{name}.csv").open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_the_four_feeds_hold_the_same_people_in_every_month(world):
    jobs = Counter(
        (row["reference_month"], row["person_id"])
        for row in rows(world.feeds["employment.v1"], "employment_spell")
    )
    lived = Counter(
        (row["as_of_date"][:7], row["person_id"])
        for row in rows(world.feeds["residence.v1"], "residence")
    )
    assert {month for month, _person in jobs} == set(WINDOW)
    assert jobs == lived


def test_the_record_says_what_was_handed_in_and_what_was_not_called(world, ready):
    record = json.loads((ready.destination / "run_record.json").read_text("utf-8"))
    assert record == dict(world.record)
    assert record["homes"] == invented_run.HOMES_HANDED_IN
    assert record["standing"] == invented_run.NO_WORLD
    assert record["steps_not_called"] == [
        "december_homes",
        "movement",
        "vehicle_trips",
        "calibration_fit",
        "fidelity_report",
    ]
    assert record["register"] == "finished"
    assert set(record["feeds"]) == set(FEEDS)
    assert str(ready.destination.parent) not in json.dumps(record)


def again(ready: InventedInputs, folder: Path, **changes: object) -> InventedInputs:
    return replace(
        ready, scratch=folder / "building", destination=folder / "world", **changes
    )


def unsettled(ready: InventedInputs, folder: Path) -> dict[str, object]:
    """One company shows a nationality that the review has not settled yet."""
    first, *others = ready.registers.rows
    word = "SYN Nation Unsettled"
    waits = replace(first, establishment_nationality=word)
    row = (first.source, word, "SYN list", "", "unsettled", "2026-12-01")
    words = words_of(folder, ready.registers, ("establishment_nationality", *row))
    return {
        "registers": replace(ready.registers, rows=(waits, *others)),
        "words": read_register_words(words),
    }


def nothing_left(inputs: InventedInputs) -> bool:
    return not inputs.scratch.exists() and not inputs.destination.exists()


def test_every_job_finds_its_home_its_pay_and_its_company(world):
    assert {name: count for name, count in world.linkage.unlinked if count} == {}
    jobs = rows(world.feeds["employment.v1"], "employment_spell")
    # Without a past, leavers and movers the join would be shown on nothing hard.
    december = {r["person_id"] for r in jobs if r["reference_month"] == WINDOW[-1]}
    assert len(december) == PEOPLE
    assert {row["person_id"] for row in jobs} > december
    assert any(row["spell_end"] for row in jobs)
    companies = {
        (row["as_of_date"][:7], row["establishment_id"])
        for row in rows(world.feeds["business_register.v1"], "establishment")
    }
    assert {(row["reference_month"], row["establishment_id"]) for row in jobs} <= (
        companies
    )


def test_the_pay_reads_the_housing_class_of_each_person(world):
    """A person whom the employer houses gets no housing allowance; others do."""
    classes = {
        row["person_id"]: row["housing_class"]
        for row in rows(world.feeds["residence.v1"], "residence")
    }
    allowed = {
        (classes[row["person_id"]], row["housing_allowance"] != "")
        for row in rows(world.feeds["wages.v1"], "salary_record")
    }
    assert allowed == {(LABOUR, False), (FAMILY, True)}


def test_two_runs_of_one_seed_write_the_same_bytes(ready, world, tmp_path):
    second = again(ready, tmp_path)
    run_invented(second)
    names = sorted(p.relative_to(second.destination) for p in files(second.destination))
    assert names == sorted(
        p.relative_to(ready.destination) for p in files(ready.destination)
    )
    for name in names:
        assert (second.destination / name).read_bytes() == (
            ready.destination / name
        ).read_bytes(), name


def files(folder: Path) -> list[Path]:
    return [path for path in folder.rglob("*") if path.is_file()]


def test_a_register_with_one_unmarked_name_is_refused_before_a_file(ready, tmp_path):
    first, *others = ready.registers.rows
    named = replace(first, name="Unmarked Trading")
    inputs = again(
        ready, tmp_path, registers=replace(ready.registers, rows=(named, *others))
    )
    with pytest.raises(WorldRefusal, match=r"^invented_run_real_register$") as caught:
        run_invented(inputs)
    assert nothing_left(inputs) and "Unmarked" not in str(caught.value)


def test_an_empty_register_is_refused(ready, tmp_path):
    inputs = again(ready, tmp_path, registers=replace(ready.registers, rows=()))
    with pytest.raises(WorldRefusal, match=r"^invented_run_real_register$"):
        run_invented(inputs)


@pytest.mark.parametrize(
    "seed",
    [
        "stock",
        "417",
        "SYN-",
        "SYN-/invented/register.csv",
        "SYN-Unmarked Trading",
        "SYN-417\n",
        "SYN-4 17",
        "SYN-4170417",
        "SYN-٤١٧",
        "xSYN-417",
    ],
)
def test_a_seed_that_could_carry_a_text_is_refused_before_a_file(ready, tmp_path, seed):
    inputs = again(ready, tmp_path, seed=seed)
    with pytest.raises(WorldRefusal) as caught:
        run_invented(inputs)
    assert caught.value.args == ("invented_run_seed",)
    assert nothing_left(inputs)


def test_an_error_of_a_handed_function_gets_out_and_leaves_nothing(ready, tmp_path):
    class Planted(Exception):
        pass

    def broken(*_args):
        raise Planted

    for name in ("policy", "homes"):
        inputs = again(ready, tmp_path, **{name: broken})
        with pytest.raises(Planted):
            run_invented(inputs)
        assert nothing_left(inputs), name


def test_a_walk_that_is_not_the_walk_of_the_jobs_is_refused(
    ready, tmp_path, monkeypatch
):
    real, drawn = spells.derive_spells, []

    def first_one_short(*args, **kwargs):
        walk = real(*args, **kwargs)
        drawn.append(walk)
        if len(drawn) > 1:
            return walk
        lost = walk.spells[0].row["person_id"]
        kept = tuple(s for s in walk.spells if s.row["person_id"] != lost)
        return replace(walk, spells=kept)

    monkeypatch.setattr(spells, "derive_spells", first_one_short)
    inputs = again(ready, tmp_path)
    with pytest.raises(WorldRefusal) as caught:
        run_invented(inputs)
    assert caught.value.args == ("COVERAGE_JOB_UNRESOLVED",)
    assert drawn[0] == drawn[1]
    assert nothing_left(inputs)


def test_the_run_draws_its_walk_with_the_gender_of_the_jobs(
    ready, tmp_path, monkeypatch
):
    real, given = spells.derive_spells, []

    def watched(*args, **kwargs):
        given.append(kwargs)
        return real(*args, **kwargs)

    monkeypatch.setattr(spells, "derive_spells", watched)
    run_invented(again(ready, tmp_path))
    # The default could change; both calls name what they take.
    assert [set(kwargs) for kwargs in given] == [{"seed", "gender"}] * 2
    assert given[0] == given[1]


def test_the_pay_takes_the_homes_that_the_homes_step_has_checked(
    ready, world, tmp_path
):
    def once(walk, pay) -> HandedHomes:
        handed = homes(walk, pay)
        return HandedHomes(iter(handed.december), iter(handed.previous))

    inputs = again(ready, tmp_path, homes=once)
    second = run_invented(inputs)
    for name in FEEDS:
        assert rows_of(second, name) == rows_of(world, name), name


def rows_of(run: InventedRun, feed: str) -> dict[str, bytes]:
    folder = run.feeds[feed]
    return {str(p.relative_to(folder)): p.read_bytes() for p in files(folder)}


@pytest.mark.parametrize("standing", ["scratch", "destination"])
def test_a_standing_folder_is_refused_and_kept(ready, tmp_path, standing):
    inputs = again(ready, tmp_path)
    folder = getattr(inputs, standing)
    folder.mkdir()
    (folder / "kept.txt").write_text("SYN kept", encoding="utf-8")
    with pytest.raises(WorldRefusal, match=r"^destination_exists$"):
        run_invented(inputs)
    assert [path.name for path in folder.iterdir()] == ["kept.txt"]


def inside(folder: Path) -> tuple[Path, Path]:
    return folder / "world" / "building", folder / "world"


def around(folder: Path) -> tuple[Path, Path]:
    return folder / "building", folder / "building" / "world"


def the_same(folder: Path) -> tuple[Path, Path]:
    return folder / "world", folder / "world"


def through_a_link(folder: Path) -> tuple[Path, Path]:
    (folder / "elsewhere").mkdir()
    (folder / "link").symlink_to(folder / "elsewhere", target_is_directory=True)
    return folder / "building", folder / "link" / "world"


@pytest.mark.parametrize("places", [inside, around, the_same, through_a_link])
def test_two_folders_that_touch_or_a_link_are_refused_before_a_file(
    ready, tmp_path, places
):
    """The working folder is removed at the end; it must never hold the result."""
    scratch, destination = places(tmp_path)
    before = sorted(tmp_path.rglob("*"))
    inputs = replace(ready, scratch=scratch, destination=destination)
    with pytest.raises(SealedWorldError, match=r"^REPRO_DESTINATION$"):
        run_invented(inputs)
    assert sorted(tmp_path.rglob("*")) == before


def test_a_person_without_a_handed_home_stops_the_run_and_leaves_nothing(
    ready, tmp_path
):
    def one_short(walk, pay) -> HandedHomes:
        handed = homes(walk, pay)
        return replace(handed, december=handed.december[1:])

    inputs = again(ready, tmp_path, homes=one_short)
    with pytest.raises(WorldRefusal, match=r"^homes_month_home_missing$"):
        run_invented(inputs)
    assert nothing_left(inputs)


def test_homes_that_the_feed_check_refuses_stop_the_run(ready, tmp_path):
    def nowhere(walk, pay) -> HandedHomes:
        handed = homes(walk, pay)
        lost = [replace(h, cell=None, status="unresolved") for h in handed.december]
        return replace(handed, december=lost)

    inputs = again(ready, tmp_path, homes=nowhere)
    with pytest.raises(WorldRefusal, match=r"^invented_run_refused:homes$"):
        run_invented(inputs)
    assert nothing_left(inputs)


def test_companies_that_the_feed_check_refuses_stop_the_run(ready, tmp_path):
    lost = tuple(
        replace(row, cell=None, cell_gap="no_point") for row in ready.registers.rows
    )
    inputs = again(ready, tmp_path, registers=replace(ready.registers, rows=lost))
    with pytest.raises(WorldRefusal, match=r"^invented_run_refused:register$"):
        run_invented(inputs)
    assert nothing_left(inputs)


@pytest.mark.parametrize(
    ("step", "producer"), [("jobs", "produce_months"), ("pay", "produce_wage_months")]
)
def test_a_feed_refused_inside_its_producer_stops_the_run(
    ready, tmp_path, monkeypatch, step, producer
):
    monkeypatch.setattr(
        invented_run, producer, lambda _inputs: ConformanceFailure("DAT-00")
    )
    inputs = again(ready, tmp_path)
    with pytest.raises(WorldRefusal, match=rf"^invented_run_refused:{step}:DAT-00$"):
        run_invented(inputs)
    assert nothing_left(inputs)


def test_an_unfinished_register_needs_the_open_word_and_is_named(ready, tmp_path):
    inputs = again(ready, tmp_path, **unsettled(ready, tmp_path))
    with pytest.raises(WorldRefusal, match=r"^register_month_unfinished$"):
        run_invented(inputs)
    assert nothing_left(inputs)


def test_the_homes_are_asked_with_the_walk_and_the_pay_of_every_person(ready, tmp_path):
    asked = []

    def noting(walk, pay) -> HandedHomes:
        asked.append((people(walk), dict(pay)))
        return homes(walk, pay)

    run_invented(again(ready, tmp_path, homes=noting))
    ((walked, paid),) = asked
    # Those who left before December are asked for too.
    assert set(paid) == set(walked) and len(walked) > PEOPLE
    assert min(paid.values()) > 0


def test_the_world_build_keeps_its_refusals_and_does_not_call_this_run():
    with pytest.raises(WorldRefusal):
        build.build_sealed_world()
    assert "WORLD_RESIDENCE_PRODUCER_UNFINISHED" in build.unfinished_world_producers()
    package = Path(build.__file__).parents[1]
    callers = [
        path.name
        for path in package.rglob("*.py")
        if "invented_run" in path.read_text(encoding="utf-8")
        and path.name != "invented_run.py"
    ]
    assert callers == []


def test_an_unfinished_register_runs_through_with_the_open_word(ready, tmp_path):
    changes = unsettled(ready, tmp_path)
    run = run_invented(again(ready, tmp_path, interim_register=True, **changes))
    assert run.record["register"] == "interim"
    first = ready.registers.rows[0]
    number, _legal = identifier_mapping(ready.registers, SEED)[
        f"{first.source}:{first.key}"
    ]
    shown = {
        row["establishment_id"]: row["establishment_nationality"]
        for row in rows(run.feeds["business_register.v1"], "establishment")
    }
    # The company stands in the register and its open word is not guessed.
    assert shown[number] == ""
    assert {name: count for name, count in run.linkage.unlinked if count} == {}


def test_a_company_without_a_published_activity_is_marked_and_has_no_job(
    ready, tmp_path
):
    """It stays in the register, which is finished; the pay misses nobody for it."""
    first, *others = ready.registers.rows
    bare = replace(first, activity_text=None, section=None)
    registers = replace(ready.registers, rows=(bare, *others))
    run = run_invented(again(ready, tmp_path, registers=registers))
    assert bare.eligible
    assert run.record["register"] == "finished"
    number, _legal = identifier_mapping(registers, SEED)[f"{bare.source}:{bare.key}"]
    feed = run.feeds["business_register.v1"]
    assert number in {row["establishment_id"] for row in rows(feed, "establishment")}
    marks = {
        (row["activity_basis"], row["activity_text"])
        for row in rows(feed, "establishment_activity")
        if row["establishment_id"] == number
    }
    assert marks == {("not_published", "")}
    jobs = rows(run.feeds["employment.v1"], "employment_spell")
    assert jobs
    assert number not in {row["establishment_id"] for row in jobs}
    assert {name: count for name, count in run.linkage.unlinked if count} == {}


def test_a_company_whose_activity_has_no_section_stands_in_the_register_without_a_job(
    ready, tmp_path
):
    """Its text is known and no section belongs to it: listed, and nobody works there."""
    first, *others = ready.registers.rows
    bare = replace(first, section=None)
    registers = replace(ready.registers, rows=(bare, *others))
    run = run_invented(again(ready, tmp_path, registers=registers))
    assert bare.eligible and bare.activity_text
    assert run.record["register"] == "finished"
    number, _legal = identifier_mapping(registers, SEED)[f"{bare.source}:{bare.key}"]
    listed = rows(run.feeds["business_register.v1"], "establishment")
    assert number in {row["establishment_id"] for row in listed}
    jobs = rows(run.feeds["employment.v1"], "employment_spell")
    assert jobs
    assert number not in {row["establishment_id"] for row in jobs}
    assert {name: count for name, count in run.linkage.unlinked if count} == {}


def test_a_company_that_can_hold_no_job_is_no_employer_for_the_pay(ready):
    first, *others = ready.registers.rows
    assert first.eligible and first.section
    names = identifier_mapping(ready.registers, SEED)
    handed = invented_run._employers(ready.registers, names)
    for shut in (replace(first, eligible=False), replace(first, section=None)):
        registers = replace(ready.registers, rows=(shut, *others))
        left = invented_run._employers(registers, names)
        assert left == handed[1:]
