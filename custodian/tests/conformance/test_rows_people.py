"""The row form of the residence and employment rules answers as the old walks."""

from __future__ import annotations

import gc
import os
import random
import traceback
import tracemalloc
import weakref
from collections import Counter
from collections.abc import Callable
from pathlib import Path

import pytest
from builders import ESTABLISHMENT, PERSON, employment_row, ident
from feed_builders import occupation_map, residence_row
from held_folder import held

from eii_custodian.conformance import key_log, rows_employment
from eii_custodian.conformance.models import (
    FeedDependencies,
    GenderDeclaration,
    NationalityList,
    RegisterMonth,
)
from eii_custodian.conformance.report import Entry
from eii_custodian.conformance.rows_employment import EmploymentRows
from eii_custodian.conformance.rows_residence import ResidenceRows
from eii_custodian.conformance.rules_employment import check_employment
from eii_custodian.conformance.rules_register import MapRows
from eii_custodian.conformance.rules_residence import check_residence
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]
CELL = "42"
CATALOGUE = {CELL: ("9", "true")}
GROUPS = ("invented_group_alpha", "invented_group_beta")
NATIONALITY = NationalityList(GROUPS)
E2 = ident("E", "BC7K2Q")
E3 = ident("E", "CD7K2Q")
P2 = ident("P", "K7Q2M9XE")
FEED_COUNT = 2000
SMALL_RUN = 80
RESIDENCE_MEMORY_RUN = 300_000
EMPLOYMENT_MEMORY_RUN = 350_000
MEMORY_SMALL = 4_000
MEMORY_LARGE = 12_000
SHARE_LIMIT = 10
ONE_KEY_RUN = 30  # bytes for each row: as many runs, each with a buffer, for any count
ONE_KEY_BYTES = 16  # for each further row: less than one held number needs
FEW_ROWS = 8
LIST_REFUSALS = (
    "NATIONALITY_LIST_ABSENT",
    "NATIONALITY_LIST_INVALID",
    "NATIONALITY_LIST_STAND_IN",
)
CONTRACT_MESSAGE = "the table is not of the contract"


def _entries(tally: Tally) -> list[tuple[str, str, int, str]]:
    return [(e.rule_id, e.reason, e.count, e.verdict) for e in tally.entries()]


def _view(tally: Tally) -> tuple[list[tuple[str, str, int, str]], set[tuple[str, int]]]:
    return _entries(tally), set(tally.quarantine)


def _run_residence_rows(
    rows: tuple[Row, ...],
    catalogue: dict[str, tuple[str, str]] | None,
    folder: Path | None,
    run_bytes: int,
    tally: Tally | None = None,
) -> Tally:
    used = tally if tally is not None else Tally()
    with ResidenceRows(
        catalogue, work_folder=held(folder), run_bytes=run_bytes
    ) as checker:
        for index, row in enumerate(rows):
            checker.row(used, "residence", index, row)
        checker.end(used)
    return used


def _run_employment_rows(
    rows: tuple[Row, ...],
    dependencies: FeedDependencies,
    nationality: NationalityList,
    adapter: str,
    folder: Path | None,
    run_bytes: int,
    tally: Tally | None = None,
) -> Tally:
    used = tally if tally is not None else Tally()
    with EmploymentRows(
        dependencies,
        nationality,
        adapter,
        work_folder=held(folder),
        run_bytes=run_bytes,
    ) as checker:
        for index, row in enumerate(rows):
            checker.row(used, "employment_spell", index, row)
        checker.end(used)
    return used


def _old_residence(
    rows: tuple[Row, ...], catalogue: dict[str, tuple[str, str]] | None
) -> Tally:
    tally = Tally()
    check_residence(tally, rows, catalogue)
    return tally


def _old_employment(
    rows: tuple[Row, ...],
    dependencies: FeedDependencies,
    nationality: NationalityList,
    adapter: str,
) -> Tally:
    tally = Tally()
    check_employment(tally, rows, dependencies, nationality, adapter)
    return tally


def _peak(work: Callable[[], None]) -> int:
    gc.collect()
    tracemalloc.start()
    try:
        work()
        _, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    return peak


def _residence_bulk(count: int) -> tuple[Row, ...]:
    return tuple(
        residence_row(
            person_id=ident("P", f"AA{index:04d}ZZ"),
            as_of_date="2026-01-31" if index % 2 == 0 else "2026-02-28",
        )
        for index in range(count)
    )


def _employment_bulk(count: int) -> tuple[Row, ...]:
    return tuple(
        employment_row(
            person_id=ident("P", f"AA{index:04d}ZZ"),
            establishment_id=ESTABLISHMENT if index % 2 == 0 else E2,
        )
        for index in range(count)
    )


def _runs_written(folder: Path) -> int:
    return sum(1 for path in folder.rglob("*") if path.is_file())


def _files_left(folder: Path) -> list[Path]:
    return [path for path in folder.rglob("*") if path.is_file()]


def _declaration() -> GenderDeclaration:
    return GenderDeclaration(
        confirmed=True,
        version="1",
        columns=(("gender", "text"),),
        codes=("male", "female"),
        category_codes=(("m", "male"), ("f", "female")),
        occupations=(("1111", "1"),),
        activities=(("1234567", "a"),),
        weight_kind="whole",
        normalisation="count",
        null="",
        period="2026-01",
        population="workers",
    )


def _known_employer() -> FeedDependencies:
    return FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),),
        gender_status="not_drawn",
    )


class _WeakRow(dict[str, str]):
    """A feed row that a weak reference can name."""


# ---- T1: memory ----


def test_residence_memory_grows_less_than_a_tenth_of_the_old_rules(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # More rows are more runs, and each open run has a buffer: a small one here, so
    # that the buffers do not hide what the walk itself holds.
    real = os.fdopen
    monkeypatch.setattr(
        key_log.os, "fdopen", lambda *a, **k: real(*a, buffering=512, **k)
    )
    small = _residence_bulk(MEMORY_SMALL)
    large = _residence_bulk(MEMORY_LARGE)
    old_small = _peak(lambda: check_residence(Tally(), small, CATALOGUE))
    old_large = _peak(lambda: check_residence(Tally(), large, CATALOGUE))
    work = tmp_path / "residence"
    work.mkdir()
    seen_runs = {"n": 0}

    def new_run(rows: tuple[Row, ...]) -> None:
        with ResidenceRows(
            CATALOGUE, work_folder=held(work), run_bytes=RESIDENCE_MEMORY_RUN
        ) as checker:
            tally = Tally()
            for index, row in enumerate(rows):
                checker.row(tally, "residence", index, row)
            seen_runs["n"] = max(seen_runs["n"], _runs_written(work))
            checker.end(tally)

    new_small = _peak(lambda: new_run(small))
    new_large = _peak(lambda: new_run(large))
    assert seen_runs["n"] >= 3
    assert (new_large - new_small) * SHARE_LIMIT < (old_large - old_small)


def test_employment_memory_grows_less_than_a_tenth_of_the_old_rules(
    tmp_path: Path,
) -> None:
    deps = FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT, E2})),),
        gender_status="not_drawn",
    )
    small = _employment_bulk(MEMORY_SMALL)
    large = _employment_bulk(MEMORY_LARGE)
    old_small = _peak(
        lambda: check_employment(Tally(), small, deps, NATIONALITY, "synthetic")
    )
    old_large = _peak(
        lambda: check_employment(Tally(), large, deps, NATIONALITY, "synthetic")
    )
    work = tmp_path / "employment"
    work.mkdir()
    seen_runs = {"n": 0}

    def new_run(rows: tuple[Row, ...]) -> None:
        with EmploymentRows(
            deps,
            NATIONALITY,
            "synthetic",
            work_folder=held(work),
            run_bytes=EMPLOYMENT_MEMORY_RUN,
        ) as checker:
            tally = Tally()
            for index, row in enumerate(rows):
                checker.row(tally, "employment_spell", index, row)
            seen_runs["n"] = max(seen_runs["n"], _runs_written(work))
            checker.end(tally)

    new_small = _peak(lambda: new_run(small))
    new_large = _peak(lambda: new_run(large))
    assert seen_runs["n"] >= 3
    assert (new_large - new_small) * SHARE_LIMIT < (old_large - old_small)


def _end_peak(rows: int, folder: Path) -> int:
    """The most memory of the closing walk when all rows are of one person and month."""
    deps = FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),),
        gender_status="not_drawn",
    )
    tally = Tally()
    with EmploymentRows(
        deps,
        NATIONALITY,
        "synthetic",
        work_folder=held(folder),
        run_bytes=ONE_KEY_RUN * rows,
    ) as checker:
        for index in range(rows):
            shop = f"invented-shop-{index}" if index else ESTABLISHMENT
            checker.row(
                tally,
                "employment_spell",
                index,
                employment_row(establishment_id=shop),
            )
        assert _runs_written(folder) >= 3
        peak = _peak(lambda: checker.end(tally))
    assert ("DAT-04", "MISSING_REGISTER_SNAPSHOT", 1, "refuse") in _entries(tally)
    return peak


def test_employment_memory_does_not_grow_with_the_spells_of_one_person_and_month(
    tmp_path: Path,
) -> None:
    growth = _end_peak(MEMORY_LARGE, tmp_path) - _end_peak(MEMORY_SMALL, tmp_path)
    assert growth < ONE_KEY_BYTES * (MEMORY_LARGE - MEMORY_SMALL)


# ---- T2: the old rules are the measure ----

RESIDENCE_REASONS = frozenset(
    {
        "DUPLICATE_PERSON_MONTH",
        "UNRESOLVED_PLACED",
        "RESOLVED_WITHOUT_CELL",
        "MISSING_CELL_CATALOGUE",
        "CELL_NOT_IN_CATALOGUE",
        "CATALOGUE_RESOLUTION_MISSING",
        "QUALITY_SHARE_MISMATCH",
    }
)
EMPLOYMENT_REASONS = frozenset(
    {
        "EMPLOYER_SECTOR",
        "SPELL_REVERSED",
        "MISSING_REGISTER_SNAPSHOT",
        "SPELL_OUTSIDE_MONTH",
        "WRONG_MONTH",
        "ESTABLISHMENT_ABSENT",
        "MAP_HEADER",
        "INVALID_OCCUPATION_TARGET",
        "AMBIGUOUS_MAPPING",
        "UNREVIEWED_MAPPING",
        "UNMAPPED_COUNTED",
        "INVALID_MAJOR_GROUP",
        "MAJOR_GROUP_MISMATCH",
        "INTERNATIONAL_VISITORS_ON_WORKER",
        *LIST_REFUSALS,
        "NATIONALITY_NOT_IN_LIST",
        "QUALITY_SHARE_MISMATCH",
        "GENDER_COVERAGE_MISMATCH",
        "GENDER_DECLARATION_REQUIRED",
        "GENDER_DECLARATION_INVALID",
        "GENDER_CODE_UNCONFIRMED",
        "TITLE_NOT_LISTED",
    }
)
# A title and a code. The map "good" lists the title "1111".
OCCUPATIONS = (
    ("stand in title", "1111"),
    ("x", "9999"),
    ("1111", ""),
    ("stand in title", ""),
    ("   ", ""),
    ("", ""),
)
SETTINGS = (("each", 1), ("some", 400), ("memory", 20_000_000))


def _residence_feed(
    rng: random.Random,
) -> tuple[tuple[Row, ...], dict[str, tuple[str, str]] | None]:
    people = (PERSON, PERSON.lower(), P2, " " + PERSON)
    dates = ("2026-01-31", "2026-02-28")
    cells = (CELL, "99", "", "42")
    statuses = ("resolved", "unresolved", "other")
    housing = ("family_housing", "unknown")
    catalogues: tuple[dict[str, tuple[str, str]] | None, ...] = (
        CATALOGUE,
        None,
        {CELL: ("6", "true")},
        {CELL: ("9", "maybe")},
    )
    catalogue = catalogues[rng.randrange(len(catalogues))]
    rows = tuple(
        residence_row(
            person_id=rng.choice(people),
            as_of_date=rng.choice(dates),
            residence_cell=rng.choice(cells),
            cell_status=rng.choice(statuses),
            housing_class=rng.choice(housing),
        )
        for _ in range(rng.randint(0, 8))
    )
    return rows, catalogue


def _employment_feed(
    rng: random.Random, maps: dict[str, Path]
) -> tuple[tuple[Row, ...], FeedDependencies, NationalityList, str]:
    people = (PERSON, PERSON.lower(), P2)
    establishments = (ESTABLISHMENT, ESTABLISHMENT.lower(), E2, E3)
    months = ("2026-01", "2026-02", "2026-13")
    starts = ("2026-01-01", "2026-01-20", "2026-03-01", "2025-12-01", "nope")
    ends = ("", "2026-01-15", "2025-12-31", "2026-02-01")
    nationalities = (*GROUPS, "international_visitors", "absent", "")
    genders = ("", "male", "other")
    sectors = ("private", "public", "")
    adapters = ("synthetic", "other")
    month_sets = (
        (),
        (RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),),
        (
            RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),
            RegisterMonth("2026-02", frozenset({E2})),
        ),
        (
            RegisterMonth(
                "2026-01",
                frozenset({ESTABLISHMENT, E2}),
                linked_groups=frozenset({frozenset({ESTABLISHMENT, E2})}),
            ),
        ),
    )
    # Half of the drawn feeds keep a list, half have one of the three refusals.
    lists = (
        *(NATIONALITY for _ in LIST_REFUSALS),
        *(NationalityList(refusal=refusal) for refusal in LIST_REFUSALS),
    )
    gender_states: tuple[tuple[str, GenderDeclaration | None], ...] = (
        ("not_drawn", None),
        ("drawn", _declaration()),
        ("drawn", None),
        ("odd", None),
        (
            "drawn",
            GenderDeclaration(
                confirmed=True,
                version="1",
                columns=(),
                codes=(),
                category_codes=(),
                occupations=(),
                activities=(),
                weight_kind="whole",
                normalisation="count",
                null="",
                period="2026-01",
                population="workers",
            ),
        ),
    )
    map_choice = rng.choice(tuple(maps))
    status, declaration = rng.choice(gender_states)
    titles = [rng.choice(OCCUPATIONS) for _ in range(rng.randint(0, 8))]
    rows = tuple(
        employment_row(
            person_id=rng.choice(people),
            establishment_id=rng.choice(establishments),
            reference_month=rng.choice(months),
            spell_start=rng.choice(starts),
            spell_end=rng.choice(ends),
            nationality_group=rng.choice(nationalities),
            gender=rng.choice(genders),
            occupation_text=occ[0],
            occupation_code=occ[1],
            employer_sector=rng.choice(sectors),
        )
        for occ in titles
    )
    deps = FeedDependencies(
        register_months=rng.choice(month_sets),
        occupation_map=maps[map_choice],
        occupation_release=rng.choice(
            (
                (),
                (("1111", "1"),),
                (("1111", "2"),),
                (("unknown", "2"),),
                (("1111", "x"),),
            )
        ),
        gender_status=status,  # type: ignore[arg-type]
        gender_declaration=declaration,
    )
    return rows, deps, rng.choice(lists), rng.choice(adapters)


def _planted_residence() -> list[
    tuple[tuple[Row, ...], dict[str, tuple[str, str]] | None]
]:
    return [
        ((residence_row(), residence_row(residence_cell="99")), CATALOGUE),
        ((residence_row(cell_status="unresolved"),), CATALOGUE),
        ((residence_row(residence_cell=""),), CATALOGUE),
        ((residence_row(),), None),
        ((residence_row(),), {CELL: ("6", "true")}),
        ((residence_row(housing_class="unknown"),), CATALOGUE),
        ((residence_row(cell_status="unresolved", residence_cell=""),), CATALOGUE),
    ]


EmploymentFeed = tuple[tuple[Row, ...], FeedDependencies, NationalityList, str]


def _planted_spells_and_employers(
    known: FeedDependencies, maps: dict[str, Path]
) -> list[EmploymentFeed]:
    return [
        ((employment_row(employer_sector="public"),), known, NATIONALITY, "synthetic"),
        (
            (employment_row(spell_start="2026-01-20", spell_end="2026-01-01"),),
            known,
            NATIONALITY,
            "synthetic",
        ),
        (
            (
                employment_row(establishment_id=E2),
                employment_row(establishment_id=ESTABLISHMENT),
            ),
            known,
            NATIONALITY,
            "synthetic",
        ),
        (
            (employment_row(spell_start="2026-03-01"),),
            known,
            NATIONALITY,
            "synthetic",
        ),
        (
            (employment_row(reference_month="2026-02"),),
            FeedDependencies(
                register_months=(
                    RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),
                    RegisterMonth("2026-02", frozenset({E2})),
                ),
                occupation_map=maps["good"],
                gender_status="not_drawn",
            ),
            NATIONALITY,
            "synthetic",
        ),
        ((employment_row(establishment_id=E3),), known, NATIONALITY, "synthetic"),
        (
            (employment_row(),),
            FeedDependencies(gender_status="not_drawn"),
            NATIONALITY,
            "synthetic",
        ),
    ]


def _planted_occupations(
    known: FeedDependencies, maps: dict[str, Path]
) -> list[EmploymentFeed]:
    return [
        (
            (employment_row(),),
            FeedDependencies(
                register_months=known.register_months,
                occupation_map=maps["header"],
                gender_status="not_drawn",
            ),
            NATIONALITY,
            "synthetic",
        ),
        (
            (employment_row(),),
            FeedDependencies(
                register_months=known.register_months,
                occupation_map=maps["invalid"],
                gender_status="not_drawn",
            ),
            NATIONALITY,
            "synthetic",
        ),
        (
            (employment_row(),),
            FeedDependencies(
                register_months=known.register_months,
                occupation_map=maps["ambiguous"],
                gender_status="not_drawn",
            ),
            NATIONALITY,
            "synthetic",
        ),
        (
            (employment_row(),),
            FeedDependencies(
                register_months=known.register_months,
                occupation_map=maps["pending"],
                occupation_release=(("1111", "1"),),
                gender_status="not_drawn",
            ),
            NATIONALITY,
            "synthetic",
        ),
        (
            (employment_row(),),
            FeedDependencies(
                register_months=known.register_months,
                occupation_map=maps["good"],
                occupation_release=(("unknown", "2"),),
                gender_status="not_drawn",
            ),
            NATIONALITY,
            "synthetic",
        ),
        (
            (employment_row(),),
            FeedDependencies(
                register_months=known.register_months,
                occupation_map=maps["good"],
                occupation_release=(("1111", "x"),),
                gender_status="not_drawn",
            ),
            NATIONALITY,
            "synthetic",
        ),
        (
            (employment_row(),),
            FeedDependencies(
                register_months=known.register_months,
                occupation_map=maps["good"],
                occupation_release=(("1111", "2"),),
                gender_status="not_drawn",
            ),
            NATIONALITY,
            "synthetic",
        ),
        (
            (employment_row(occupation_text="", occupation_code=""),),
            known,
            NATIONALITY,
            "synthetic",
        ),
    ]


def _planted_nationalities(known: FeedDependencies) -> list[EmploymentFeed]:
    return [
        (
            (employment_row(nationality_group="international_visitors"),),
            known,
            NATIONALITY,
            "synthetic",
        ),
        *(
            (
                (employment_row(nationality_group=group),),
                known,
                NationalityList(refusal=refusal),
                "synthetic",
            )
            for refusal in LIST_REFUSALS
            for group in (GROUPS[0], "international_visitors")
        ),
        (
            (employment_row(nationality_group="absent"),),
            known,
            NATIONALITY,
            "synthetic",
        ),
    ]


def _planted_genders(
    known: FeedDependencies, maps: dict[str, Path]
) -> list[EmploymentFeed]:
    return [
        (
            (employment_row(gender="male"),),
            known,
            NATIONALITY,
            "synthetic",
        ),
        (
            (employment_row(),),
            FeedDependencies(
                register_months=known.register_months,
                occupation_map=maps["good"],
                gender_status="drawn",
                gender_declaration=None,
            ),
            NATIONALITY,
            "synthetic",
        ),
        (
            (employment_row(gender="male"),),
            FeedDependencies(
                register_months=known.register_months,
                occupation_map=maps["good"],
                gender_status="drawn",
                gender_declaration=GenderDeclaration(
                    confirmed=True,
                    version="1",
                    columns=(),
                    codes=(),
                    category_codes=(),
                    occupations=(),
                    activities=(),
                    weight_kind="whole",
                    normalisation="count",
                    null="",
                    period="2026-01",
                    population="workers",
                ),
            ),
            NATIONALITY,
            "synthetic",
        ),
        (
            (employment_row(gender="male"),),
            FeedDependencies(
                register_months=known.register_months,
                occupation_map=maps["good"],
                gender_status="drawn",
                gender_declaration=_declaration(),
            ),
            NATIONALITY,
            "synthetic",
        ),
        (
            (employment_row(gender="other"),),
            FeedDependencies(
                register_months=known.register_months,
                occupation_map=maps["good"],
                gender_status="drawn",
                gender_declaration=_declaration(),
            ),
            NATIONALITY,
            "synthetic",
        ),
    ]


def _planted_employment(
    maps: dict[str, Path],
) -> list[EmploymentFeed]:
    known = FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),),
        occupation_map=maps["good"],
        gender_status="not_drawn",
    )
    return [
        *_planted_spells_and_employers(known, maps),
        *_planted_occupations(known, maps),
        *_planted_nationalities(known),
        *_planted_genders(known, maps),
    ]


def test_seeded_feeds_match_the_old_residence_and_employment_rules(
    tmp_path: Path,
) -> None:
    maps = {
        "good": occupation_map(
            tmp_path / "good.csv", (("1111", "1", "mapped", "2026-01-01"),)
        ),
        "header": tmp_path / "header.csv",
        "invalid": occupation_map(
            tmp_path / "invalid.csv", (("1111", "invalid", "mapped", "2026-01-01"),)
        ),
        "ambiguous": occupation_map(
            tmp_path / "ambiguous.csv",
            (
                ("1111", "1234", "mapped", "2026-01-01"),
                ("1111", "5678", "mapped", "2026-01-01"),
            ),
        ),
        "pending": occupation_map(
            tmp_path / "pending.csv", (("1111", "1234", "pending", ""),)
        ),
    }
    maps["header"].write_text("wrong,header\n", encoding="utf-8")
    rng = random.Random(202612291)
    seen_residence: Counter[str] = Counter()
    seen_employment: Counter[str] = Counter()
    refused_with_visitors: Counter[str] = Counter()
    drawn_with_a_list: Counter[tuple[str, str]] = Counter()
    planted_r = _planted_residence()
    planted_e = _planted_employment(maps)
    for serial in range(FEED_COUNT):
        if serial % 40 < len(planted_r):
            r_rows, catalogue = planted_r[serial % 40]
        else:
            r_rows, catalogue = _residence_feed(rng)
        if serial % 40 < len(planted_e):
            e_rows, deps, nationality, adapter = planted_e[serial % 40]
        else:
            e_rows, deps, nationality, adapter = _employment_feed(rng, maps)
        if deps.occupation_map == maps["good"]:
            drawn_with_a_list.update(
                (row["occupation_text"], row["occupation_code"]) for row in e_rows
            )
        old_r = _view(_old_residence(r_rows, catalogue))
        old_e = _view(_old_employment(e_rows, deps, nationality, adapter))
        for reason in {item[1] for item in old_r[0]}:
            seen_residence[reason] += 1
        for reason in {item[1] for item in old_e[0]}:
            seen_employment[reason] += 1
        if any(item[1] == "INTERNATIONAL_VISITORS_ON_WORKER" for item in old_e[0]):
            refused_with_visitors.update(
                item[1] for item in old_e[0] if item[1] in LIST_REFUSALS
            )
        for name, run_bytes in SETTINGS:
            folder = None if name == "memory" else tmp_path / f"r-{serial}-{name}"
            if folder is not None:
                folder.mkdir()
            new_r = _view(_run_residence_rows(r_rows, catalogue, folder, run_bytes))
            assert new_r == old_r
            folder_e = None if name == "memory" else tmp_path / f"e-{serial}-{name}"
            if folder_e is not None:
                folder_e.mkdir()
            new_e = _view(
                _run_employment_rows(
                    e_rows, deps, nationality, adapter, folder_e, run_bytes
                )
            )
            assert new_e == old_e
    missing_r = [reason for reason in RESIDENCE_REASONS if seen_residence[reason] < 20]
    missing_e = [
        reason for reason in EMPLOYMENT_REASONS if seen_employment[reason] < 20
    ]
    assert missing_r == []
    assert missing_e == []
    assert set(refused_with_visitors) == set(LIST_REFUSALS)
    assert all(drawn_with_a_list[occ] >= 20 for occ in OCCUPATIONS)


# ---- the count of titles that no list holds ----

# The rows of test_t4_with_no_list_every_title_without_a_code_counts.
NO_LIST_ROWS = tuple(
    employment_row(
        person_id=ident("P", f"AA000{index}ZZ"),
        occupation_text=title,
        occupation_code=code,
    )
    for index, (title, code) in enumerate(
        (
            ("invented listed title", ""),
            ("invented absent title", ""),
            ("invented listed title", "1111"),
        )
    )
)
# One free title in another case and one of blanks; the rest is listed, coded or empty.
LISTED_ROWS = tuple(
    employment_row(
        person_id=ident("P", f"AA{index:04d}ZZ"),
        occupation_text=title,
        occupation_code=code,
    )
    for index, (title, code) in enumerate(
        (
            ("invented listed title", ""),
            ("INVENTED LISTED TITLE", ""),
            ("   ", ""),
            ("", ""),
            *(("invented absent title", "1111") for _ in range(36)),
        )
    )
)
TWO_FREE = [Entry("DAT-31", "TITLE_NOT_LISTED", 2, "pass")]


def _title_list(folder: Path) -> FeedDependencies:
    titles = (("invented listed title", "1111", "mapped", "2026-01-01"),)
    return FeedDependencies(
        register_months=_known_employer().register_months,
        occupation_map=occupation_map(folder / "titles.csv", titles),
        gender_status="not_drawn",
    )


@pytest.mark.parametrize("name,run_bytes", SETTINGS)
@pytest.mark.parametrize("listed", [False, True], ids=["no-list", "with-a-list"])
def test_free_titles_are_counted_as_by_the_old_rules(
    tmp_path: Path, name: str, run_bytes: int, listed: bool
) -> None:
    deps = _title_list(tmp_path) if listed else _known_employer()
    rows = LISTED_ROWS if listed else NO_LIST_ROWS
    assert _old_employment(rows, deps, NATIONALITY, "synthetic").entries() == TWO_FREE
    work = tmp_path / "work"
    work.mkdir()
    folder = None if name == "memory" else work
    got = _run_employment_rows(rows, deps, NATIONALITY, "synthetic", folder, run_bytes)
    assert got.entries() == TWO_FREE
    assert got.quarantine == set()


ONE_FREE = Entry("DAT-31", "TITLE_NOT_LISTED", 1, "pass")
NO_HEADER = Entry("DAT-03", "MAP_HEADER", 1, "refuse")


@pytest.mark.parametrize(
    "header,expected",
    [("whole", [ONE_FREE]), ("broken", [NO_HEADER, ONE_FREE])],
    ids=["whole", "broken"],
)
def test_the_list_of_titles_is_read_once(
    tmp_path: Path, header: str, expected: list[Entry]
) -> None:
    """A list exchanged between the rows and the end changes nothing in the report."""
    deps = _title_list(tmp_path)
    path = deps.occupation_map
    assert path is not None
    if header == "broken":
        path.write_text("another header\n", encoding="utf-8")
    rows = (employment_row(occupation_code="", occupation_text="free title"),)
    wanted = _old_employment(rows, deps, NATIONALITY, "synthetic")
    tally = Tally()
    with EmploymentRows(deps, NATIONALITY, "synthetic") as checker:
        checker.row(tally, "employment_spell", 0, rows[0])
        path.write_text(
            "another header\n"
            if header == "whole"
            else "raw_normalised,target_code,status,reviewed_on\n",
            encoding="utf-8",
        )
        checker.end(tally)
    assert tally.entries() == expected
    assert wanted.entries() == expected


def _counted_reads(monkeypatch: pytest.MonkeyPatch) -> list[Path | None]:
    """Every reading of the list of titles by the row form, in its order."""
    seen: list[Path | None] = []
    real = rows_employment.load_map

    def counted(path: Path | None, name: str) -> MapRows:
        seen.append(path)
        return real(path, name)

    monkeypatch.setattr(rows_employment, "load_map", counted)
    return seen


def test_the_list_of_titles_is_opened_one_time_for_each_checker(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Many rows, a table given up, a second table and the closing: one reading."""
    seen = _counted_reads(monkeypatch)
    deps = _title_list(tmp_path)
    with EmploymentRows(deps, NATIONALITY, "synthetic") as checker:
        for index, row in enumerate(LISTED_ROWS):
            checker.row(Tally(), "employment_spell", index, row)
        assert seen == [deps.occupation_map]
        checker.forget("employment_spell")
        tally = Tally()
        for index, row in enumerate(LISTED_ROWS):
            checker.row(tally, "employment_spell", index, row)
        checker.end(tally)
        checker.close()
        assert tally.entries() == TWO_FREE
    assert seen == [deps.occupation_map]


def test_the_list_of_titles_is_opened_one_time_for_a_table_without_rows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _counted_reads(monkeypatch)
    deps = _title_list(tmp_path)
    with EmploymentRows(deps, NATIONALITY, "synthetic") as checker:
        checker.end(Tally())
    assert seen == [deps.occupation_map]


@pytest.mark.parametrize("name,run_bytes", SETTINGS)
@pytest.mark.parametrize("after", [(), NO_LIST_ROWS], ids=["nothing", "a-new-table"])
def test_a_forgotten_table_leaves_no_count_of_titles(
    tmp_path: Path, name: str, run_bytes: int, after: tuple[Row, ...]
) -> None:
    deps = _known_employer()
    folder = None if name == "memory" else tmp_path
    fresh = Tally()
    with EmploymentRows(
        deps, NATIONALITY, "synthetic", work_folder=held(folder), run_bytes=run_bytes
    ) as checker:
        for index, row in enumerate(NO_LIST_ROWS):
            checker.row(Tally(), "employment_spell", index, row)
        checker.forget("employment_spell")
        for index, row in enumerate(after):
            checker.row(fresh, "employment_spell", index, row)
        checker.end(fresh)
    assert fresh.entries() == (TWO_FREE if after else [])
    assert _view(fresh) == _view(_old_employment(after, deps, NATIONALITY, "synthetic"))


@pytest.mark.parametrize("refusal", LIST_REFUSALS)
def test_visitors_are_said_when_the_nationality_list_is_refused(refusal: str) -> None:
    deps = _known_employer()
    rows = (employment_row(nationality_group="international_visitors"),)
    nationality = NationalityList(refusal=refusal)
    expected = [
        Entry("DAT-169", "INTERNATIONAL_VISITORS_ON_WORKER", 1, "refuse"),
        Entry("DAT-169", refusal, 1, "refuse"),
    ]
    assert _old_employment(rows, deps, nationality, "synthetic").entries() == expected
    got = _run_employment_rows(rows, deps, nationality, "synthetic", None, 20_000_000)
    assert got.entries() == expected


# ---- T3: drafts and forget ----


def test_drafts_and_forget_match_the_old_rules(tmp_path: Path) -> None:
    rows = (
        residence_row(),
        residence_row(residence_cell="99"),
        residence_row(person_id=P2, housing_class="unknown"),
    )
    parent = Tally()
    draft = parent.draft()
    (tmp_path / "rd").mkdir()
    with ResidenceRows(
        CATALOGUE, work_folder=held(tmp_path / "rd"), run_bytes=SMALL_RUN
    ) as checker:
        for index, row in enumerate(rows):
            checker.row(draft, "residence", index, row)
        checker.end(draft)
    parent.take(draft)
    assert _view(parent) == _view(_old_residence(rows, CATALOGUE))

    deps = FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),),
        gender_status="not_drawn",
    )
    spells = (
        employment_row(establishment_id=E2),
        employment_row(),
        employment_row(person_id=P2, employer_sector="public"),
    )
    parent_e = Tally()
    draft_e = parent_e.draft()
    work = tmp_path / "ed"
    work.mkdir()
    with EmploymentRows(
        deps, NATIONALITY, "synthetic", work_folder=held(work), run_bytes=SMALL_RUN
    ) as checker:
        for index, row in enumerate(spells):
            checker.row(draft_e, "employment_spell", index, row)
        checker.end(draft_e)
    parent_e.take(draft_e)
    assert _view(parent_e) == _view(
        _old_employment(spells, deps, NATIONALITY, "synthetic")
    )

    forgotten = Tally()
    (tmp_path / "rf").mkdir()
    with ResidenceRows(
        CATALOGUE, work_folder=held(tmp_path / "rf"), run_bytes=SMALL_RUN
    ) as checker:
        checker.row(forgotten, "residence", 0, residence_row(residence_cell="99"))
        checker.forget("residence")
        checker.end(forgotten)
    empty_r = Tally()
    check_residence(empty_r, (), CATALOGUE)
    # Row hits already said stay on this tally; late reasons of the forgotten table do not.
    late = [
        entry
        for entry in forgotten.entries()
        if entry.reason in {"DUPLICATE_PERSON_MONTH", "QUALITY_SHARE_MISMATCH"}
    ]
    assert late == []
    assert _view(empty_r) == ([], set())

    forgotten_e = Tally()
    work_f = tmp_path / "ef"
    work_f.mkdir()
    with EmploymentRows(
        deps, NATIONALITY, "synthetic", work_folder=held(work_f), run_bytes=SMALL_RUN
    ) as checker:
        checker.row(
            forgotten_e, "employment_spell", 0, employment_row(establishment_id=E2)
        )
        checker.row(forgotten_e, "employment_spell", 1, employment_row())
        checker.forget("employment_spell")
        checker.end(forgotten_e)
    late_e = [
        entry
        for entry in forgotten_e.entries()
        if entry.reason
        in {
            "MISSING_REGISTER_SNAPSHOT",
            "QUALITY_SHARE_MISMATCH",
            "INTERNATIONAL_VISITORS_ON_WORKER",
        }
    ]
    # Empty employment still asks occupation, nationality list and gender status.
    empty_e = _old_employment((), deps, NATIONALITY, "synthetic")
    end_only = Tally()
    with EmploymentRows(
        deps, NATIONALITY, "synthetic", work_folder=held(work_f), run_bytes=SMALL_RUN
    ) as checker:
        checker.forget("employment_spell")
        checker.end(end_only)
    assert _view(end_only) == _view(empty_e)
    assert late_e == []


def test_forget_against_empty_table_on_a_fresh_tally(tmp_path: Path) -> None:
    work = tmp_path / "fresh"
    work.mkdir()
    with ResidenceRows(
        CATALOGUE, work_folder=held(work), run_bytes=SMALL_RUN
    ) as checker:
        scratch = Tally()
        checker.row(scratch, "residence", 0, residence_row())
        checker.row(scratch, "residence", 1, residence_row())
        checker.forget("residence")
        fresh = Tally()
        checker.end(fresh)
    empty = Tally()
    check_residence(empty, (), CATALOGUE)
    assert _view(fresh) == _view(empty)


FORGOTTEN_SPELLS = (
    employment_row(nationality_group="international_visitors"),
    employment_row(person_id=P2, occupation_text="", occupation_code=""),
    employment_row(establishment_id=E2),
)
SPELLS_AFTER_FORGET = (employment_row(), employment_row(person_id=P2))


@pytest.mark.parametrize(
    "after", [(), SPELLS_AFTER_FORGET], ids=["nothing-after", "new-feed-after"]
)
def test_employment_forget_then_the_same_checker_matches_the_old_rules(
    tmp_path: Path, after: tuple[Row, ...]
) -> None:
    deps = _known_employer()
    unforgotten = _old_employment(FORGOTTEN_SPELLS, deps, NATIONALITY, "synthetic")
    assert {
        "INTERNATIONAL_VISITORS_ON_WORKER",
        "QUALITY_SHARE_MISMATCH",
        "MISSING_REGISTER_SNAPSHOT",
    } <= {entry.reason for entry in unforgotten.entries()}
    with EmploymentRows(
        deps, NATIONALITY, "synthetic", work_folder=held(tmp_path), run_bytes=SMALL_RUN
    ) as checker:
        scratch = Tally()
        for index, row in enumerate(FORGOTTEN_SPELLS):
            checker.row(scratch, "employment_spell", index, row)
        checker.forget("employment_spell")
        fresh = Tally()
        for index, row in enumerate(after):
            checker.row(fresh, "employment_spell", index, row)
        checker.end(fresh)
    assert _view(fresh) == _view(_old_employment(after, deps, NATIONALITY, "synthetic"))


def test_forget_of_a_foreign_table_is_refused_by_both_classes() -> None:
    with pytest.raises(ValueError) as residence_caught:
        ResidenceRows(CATALOGUE).forget("employment_spell")
    assert str(residence_caught.value) == CONTRACT_MESSAGE
    with pytest.raises(ValueError) as employment_caught:
        EmploymentRows(_known_employer(), NATIONALITY, "synthetic").forget("residence")
    assert str(employment_caught.value) == CONTRACT_MESSAGE


# ---- T4: files and refusal ----


def test_no_file_is_left_and_a_foreign_table_is_refused(tmp_path: Path) -> None:
    work = tmp_path / "files"
    work.mkdir()
    rows = _residence_bulk(40)
    checker = ResidenceRows(CATALOGUE, work_folder=held(work), run_bytes=SMALL_RUN)
    tally = Tally()
    for index, row in enumerate(rows):
        checker.row(tally, "residence", index, row)
    checker.end(tally)
    assert _files_left(work) == []

    checker = ResidenceRows(CATALOGUE, work_folder=held(work), run_bytes=SMALL_RUN)
    for index, row in enumerate(rows):
        checker.row(Tally(), "residence", index, row)
    checker.close()
    assert _files_left(work) == []

    checker = ResidenceRows(CATALOGUE, work_folder=held(work), run_bytes=SMALL_RUN)
    for index, row in enumerate(rows):
        checker.row(Tally(), "residence", index, row)
    assert _runs_written(work) >= 3
    with pytest.raises(RuntimeError, match=r"^row failed$"):
        checker.row(Tally(), "residence", len(rows), _Boom())
    checker.close()
    assert _files_left(work) == []

    checker = ResidenceRows(CATALOGUE, work_folder=held(work), run_bytes=SMALL_RUN)
    for index, row in enumerate(rows):
        checker.row(Tally(), "residence", index, row)
    for path in work.rglob("*"):
        if path.is_file():
            path.write_bytes(b"\xff\xfe")
    with pytest.raises(Exception, match=r"the key log could not be used"):
        checker.end(Tally())
    checker.close()
    assert _files_left(work) == []

    with pytest.raises(ValueError, match=r"^the table is not of the contract$"):
        ResidenceRows(CATALOGUE).row(Tally(), "employment_spell", 0, residence_row())
    with pytest.raises(ValueError, match=r"^the table is not of the contract$"):
        EmploymentRows(FeedDependencies(), NATIONALITY, "synthetic").row(
            Tally(), "residence", 0, employment_row()
        )


class _Boom(dict[str, str]):
    def get(self, key: str, default: str | None = None) -> str:  # type: ignore[override]
        raise RuntimeError("row failed")


class _RaisingRow(dict[str, str]):
    """A row that raises the very error it was given."""

    def __init__(self, error: RuntimeError) -> None:
        super().__init__()
        self.error = error

    def get(self, key: str, default: str | None = None) -> str:  # type: ignore[override]
        raise self.error


def _open_checker(
    table: str, folder: Path
) -> tuple[ResidenceRows | EmploymentRows, Row]:
    """A checker outside a ``with`` that spills every line, and a row for it."""
    if table == "residence":
        checker = ResidenceRows(CATALOGUE, work_folder=held(folder), run_bytes=1)
        return checker, residence_row()
    known = _known_employer()
    return EmploymentRows(
        known, NATIONALITY, "synthetic", work_folder=held(folder), run_bytes=1
    ), employment_row()


@pytest.mark.parametrize("table", ["residence", "employment_spell"])
def test_a_fault_at_the_end_leaves_no_file(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, table: str
) -> None:
    def broken(*_: object, **__: object) -> None:
        raise RuntimeError("invented fault at the end")

    checker, row = _open_checker(table, tmp_path)
    checker.row(Tally(), table, 0, row)
    assert list(tmp_path.iterdir())
    monkeypatch.setattr(Tally, "at", broken)
    with pytest.raises(RuntimeError, match=r"^invented fault at the end$"):
        checker.end(Tally())
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("table", ["residence", "employment_spell"])
def test_a_failed_removal_hides_no_error_and_is_tried_again(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, table: str
) -> None:
    checker, row = _open_checker(table, tmp_path)
    checker.row(Tally(), table, 0, row)
    remove = os.unlink
    asked: list[str] = []

    def fail_first(name: str, *, dir_fd: int) -> None:
        asked.append(name)
        if len(asked) == 1:
            raise OSError("invented removal fault")
        remove(name, dir_fd=dir_fd)

    monkeypatch.setattr(key_log.os, "unlink", fail_first)
    # The first error stays the one that is told, not the failed removal.
    with pytest.raises(
        ValueError, match=r"^the table is not of the contract\n"
    ) as caught:
        checker.forget("extension")
    assert [path.name for path in tmp_path.iterdir()] == asked[:1]
    assert str(caught.value) == "the table is not of the contract"
    told = "".join(traceback.format_exception(caught.value))
    assert told.count(key_log.HELD_NOTE) == 1  # the caller learns that files stayed
    checker.close()
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("call", ["row", "table", "forget"])
@pytest.mark.parametrize("table", ["residence", "employment_spell"])
def test_a_refused_call_leaves_no_file(tmp_path: Path, table: str, call: str) -> None:
    # Outside a ``with``, so that nothing but the refused call can clean up.
    checker, row = _open_checker(table, tmp_path)
    checker.row(Tally(), table, 0, row)
    assert _files_left(tmp_path)
    if call == "row":
        error = RuntimeError("row failed")
        with pytest.raises(RuntimeError) as caught:
            checker.row(Tally(), table, 1, _RaisingRow(error))
        assert caught.value is error
    else:
        with pytest.raises(ValueError, match=r"^the table is not of the contract$"):
            if call == "table":
                checker.row(Tally(), "extension", 1, row)
            else:
                checker.forget("extension")
    assert not list(tmp_path.iterdir())


def _fail_after_runs(
    checker: ResidenceRows | EmploymentRows,
    table: str,
    rows: tuple[Row, ...],
    work: Path,
    source: str,
    error: RuntimeError,
) -> BaseException:
    """Write runs inside the open `with`, fail there, and give back what came out."""
    tally = Tally()
    with pytest.raises(RuntimeError, match=r"^failed after runs$") as caught:
        with checker:
            for index, row in enumerate(rows):
                checker.row(tally, table, index, row)
            assert _runs_written(work) >= 3
            if source == "row":
                checker.row(tally, table, len(rows), _RaisingRow(error))
            else:
                raise error
    return caught.value


def _watch_rows(
    checker: ResidenceRows | EmploymentRows, table: str, rows: tuple[Row, ...]
) -> list[weakref.ref[_WeakRow]]:
    """Hand over rows that nobody else owns; only weak references come back."""
    tally = Tally()
    refs: list[weakref.ref[_WeakRow]] = []
    for index, plain in enumerate(rows):
        row = _WeakRow(plain)
        refs.append(weakref.ref(row))
        checker.row(tally, table, index, row)
    return refs


def _living(refs: list[weakref.ref[_WeakRow]]) -> int:
    gc.collect()
    return sum(1 for ref in refs if ref() is not None)


@pytest.mark.parametrize("source", ["row", "body"])
def test_residence_error_after_runs_empties_the_folder(
    tmp_path: Path, source: str
) -> None:
    checker = ResidenceRows(CATALOGUE, work_folder=held(tmp_path), run_bytes=SMALL_RUN)
    error = RuntimeError("failed after runs")
    rows = _residence_bulk(FEW_ROWS)
    came_out = _fail_after_runs(checker, "residence", rows, tmp_path, source, error)
    assert came_out is error
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("source", ["row", "body"])
def test_employment_error_after_runs_empties_the_folder(
    tmp_path: Path, source: str
) -> None:
    checker = EmploymentRows(
        _known_employer(),
        NATIONALITY,
        "synthetic",
        work_folder=held(tmp_path),
        run_bytes=SMALL_RUN,
    )
    error = RuntimeError("failed after runs")
    rows = _employment_bulk(FEW_ROWS)
    came_out = _fail_after_runs(
        checker, "employment_spell", rows, tmp_path, source, error
    )
    assert came_out is error
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("on_disk", [True, False])
def test_residence_holds_no_row_while_the_checker_is_open(
    tmp_path: Path, on_disk: bool
) -> None:
    folder = tmp_path if on_disk else None
    with ResidenceRows(
        CATALOGUE, work_folder=held(folder), run_bytes=SMALL_RUN
    ) as checker:
        refs = _watch_rows(checker, "residence", _residence_bulk(FEW_ROWS))
        assert len(refs) == FEW_ROWS
        assert _living(refs) == 0


@pytest.mark.parametrize("on_disk", [True, False])
def test_employment_holds_no_row_while_the_checker_is_open(
    tmp_path: Path, on_disk: bool
) -> None:
    folder = tmp_path if on_disk else None
    with EmploymentRows(
        _known_employer(),
        NATIONALITY,
        "synthetic",
        work_folder=held(folder),
        run_bytes=SMALL_RUN,
    ) as checker:
        refs = _watch_rows(checker, "employment_spell", _employment_bulk(FEW_ROWS))
        assert len(refs) == FEW_ROWS
        assert _living(refs) == 0


# ---- T5: hand cases, whole report ----


def _hand_residence_duplicates() -> None:
    tally = _old_residence(
        (residence_row(), residence_row(residence_cell="99")), CATALOGUE
    )
    expected = [
        Entry("DAT-52", "DUPLICATE_PERSON_MONTH", 1, "refuse"),
        Entry("DAT-51", "CELL_NOT_IN_CATALOGUE", 1, "refuse"),
        Entry("DAT-54", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ]
    assert tally.entries() == expected
    got = _run_residence_rows(
        (residence_row(), residence_row(residence_cell="99")),
        CATALOGUE,
        None,
        20_000_000,
    )
    assert got.entries() == expected
    assert got.quarantine == {("residence", 1)}

    spellings = (
        residence_row(person_id=PERSON),
        residence_row(person_id=PERSON.lower()),
    )
    expected_s = [Entry("DAT-52", "DUPLICATE_PERSON_MONTH", 1, "refuse")]
    assert _old_residence(spellings, CATALOGUE).entries() == expected_s
    assert (
        _run_residence_rows(spellings, CATALOGUE, None, 20_000_000).entries()
        == expected_s
    )


def _hand_residence_catalogue() -> None:
    catalogue_rows = (
        residence_row(residence_cell=""),
        residence_row(),
        residence_row(cell_status="unresolved"),
    )
    expected_c = [
        Entry("DAT-51", "RESOLVED_WITHOUT_CELL", 1, "refuse"),
        Entry("DAT-52", "DUPLICATE_PERSON_MONTH", 2, "refuse"),
        Entry("DAT-51", "MISSING_CELL_CATALOGUE", 1, "refuse"),
        Entry("DAT-53", "UNRESOLVED_PLACED", 1, "refuse"),
        Entry("DAT-54", "QUALITY_SHARE_MISMATCH", 1, "refuse"),
    ]
    assert _old_residence(catalogue_rows, None).entries() == expected_c
    assert (
        _run_residence_rows(catalogue_rows, None, None, 20_000_000).entries()
        == expected_c
    )


def _hand_employment_spells(deps: FeedDependencies) -> None:
    mixed = (
        employment_row(
            establishment_id=E2,
            spell_start="2026-03-01",
            spell_end="2026-02-01",
        ),
        employment_row(),
    )
    expected_m = [
        Entry("DAT-32", "SPELL_REVERSED", 1, "refuse"),
        Entry("DAT-04", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        Entry("DAT-32", "SPELL_OUTSIDE_MONTH", 1, "refuse"),
        Entry("DAT-30", "ESTABLISHMENT_ABSENT", 1, "refuse"),
    ]
    assert (
        _old_employment(mixed, deps, NATIONALITY, "synthetic").entries() == expected_m
    )
    assert (
        _run_employment_rows(
            mixed, deps, NATIONALITY, "synthetic", None, 20_000_000
        ).entries()
        == expected_m
    )

    split = (
        employment_row(establishment_id=E2),
        employment_row(spell_start="2026-01-20", spell_end="2026-01-01"),
        employment_row(establishment_id=E2),
    )
    expected_split = [
        Entry("DAT-04", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        Entry("DAT-32", "SPELL_REVERSED", 1, "refuse"),
        Entry("DAT-30", "ESTABLISHMENT_ABSENT", 2, "refuse"),
    ]
    got_split = _run_employment_rows(
        split, deps, NATIONALITY, "synthetic", None, 20_000_000
    )
    assert (
        _old_employment(split, deps, NATIONALITY, "synthetic").entries()
        == expected_split
    )
    assert got_split.entries() == expected_split


def _hand_employment_second_employers(deps: FeedDependencies) -> None:
    before = (employment_row(establishment_id=E2), employment_row())
    expected_b = [
        Entry("DAT-04", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        Entry("DAT-30", "ESTABLISHMENT_ABSENT", 1, "refuse"),
    ]
    assert (
        _old_employment(before, deps, NATIONALITY, "synthetic").entries() == expected_b
    )
    got_b = _run_employment_rows(
        before, deps, NATIONALITY, "synthetic", None, 20_000_000
    )
    assert got_b.entries() == expected_b
    assert got_b.quarantine == {("employment_spell", 0)}

    after = (employment_row(), employment_row(establishment_id=E2))
    expected_a = [
        Entry("DAT-04", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        Entry("DAT-30", "ESTABLISHMENT_ABSENT", 1, "refuse"),
    ]
    assert (
        _old_employment(after, deps, NATIONALITY, "synthetic").entries() == expected_a
    )
    got_a = _run_employment_rows(
        after, deps, NATIONALITY, "synthetic", None, 20_000_000
    )
    assert got_a.entries() == expected_a
    assert got_a.quarantine == {("employment_spell", 1)}

    both = (
        employment_row(establishment_id=E2),
        employment_row(),
        employment_row(establishment_id=E2),
    )
    expected_both = [
        Entry("DAT-04", "MISSING_REGISTER_SNAPSHOT", 1, "refuse"),
        Entry("DAT-30", "ESTABLISHMENT_ABSENT", 2, "refuse"),
    ]
    got_both = _run_employment_rows(
        both, deps, NATIONALITY, "synthetic", None, 20_000_000
    )
    assert (
        _old_employment(both, deps, NATIONALITY, "synthetic").entries() == expected_both
    )
    assert got_both.entries() == expected_both

    twice = (employment_row(), employment_row())
    assert _old_employment(twice, deps, NATIONALITY, "synthetic").entries() == []
    assert (
        _run_employment_rows(
            twice, deps, NATIONALITY, "synthetic", None, 20_000_000
        ).entries()
        == []
    )


def _hand_employment_months() -> None:
    months = (
        RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),
        RegisterMonth("2026-02", frozenset({E2})),
    )
    deps2 = FeedDependencies(register_months=months, gender_status="not_drawn")
    two_months = (
        employment_row(reference_month="2026-01", establishment_id=ESTABLISHMENT),
        employment_row(
            reference_month="2026-02",
            establishment_id=E2,
            spell_start="2026-02-01",
        ),
    )
    assert _old_employment(two_months, deps2, NATIONALITY, "synthetic").entries() == []
    assert (
        _run_employment_rows(
            two_months, deps2, NATIONALITY, "synthetic", None, 20_000_000
        ).entries()
        == []
    )

    month_matters = (
        employment_row(reference_month="2026-01", establishment_id=E2),
        employment_row(
            reference_month="2026-02",
            establishment_id=ESTABLISHMENT,
            spell_start="2026-02-01",
        ),
    )
    expected_mm = [Entry("DAT-30", "WRONG_MONTH", 2, "refuse")]
    assert (
        _old_employment(month_matters, deps2, NATIONALITY, "synthetic").entries()
        == expected_mm
    )
    assert (
        _run_employment_rows(
            month_matters, deps2, NATIONALITY, "synthetic", None, 20_000_000
        ).entries()
        == expected_mm
    )


def test_hand_cases_write_the_whole_report() -> None:
    _hand_residence_duplicates()
    _hand_residence_catalogue()
    deps = _known_employer()
    _hand_employment_spells(deps)
    _hand_employment_second_employers(deps)
    _hand_employment_months()


# ---- T6: these rules read no amount ----


def test_these_rules_read_no_amount_or_number() -> None:
    rows = (residence_row(residence_cell="not-a-number"),)
    tally = _run_residence_rows(rows, CATALOGUE, None, 20_000_000)
    assert tally.entries() == _old_residence(rows, CATALOGUE).entries()
    spells = (employment_row(occupation_code="no-number", spell_start="no-number"),)
    deps = FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),),
        gender_status="not_drawn",
    )
    got = _run_employment_rows(spells, deps, NATIONALITY, "synthetic", None, 20_000_000)
    assert (
        got.entries()
        == _old_employment(spells, deps, NATIONALITY, "synthetic").entries()
    )
