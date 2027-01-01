"""The batch feed check answers as the whole-table measure, on invented feeds."""

from __future__ import annotations

import hashlib
import json
import os
import random
import stat
import sys
from collections.abc import Iterator
from pathlib import Path

import pytest
import whole_feed
from builders import (
    CELL,
    ESTABLISHMENT,
    GROUPS,
    MAIN_NUMBER,
    PERSON,
    SALARY_FILE,
    employment_row,
    person,
    write_bundle,
    write_catalogue,
    write_parquet,
    write_register,
)
from feed_builders import (
    catalogue,
    legal_entity,
    mobility_catalogue,
    mobility_feed,
    occupation_map,
    parquet_feed,
    register_feed,
    residence_feed,
    residence_row,
)
from whole_feed import check_feed as whole_check

from eii_custodian.conformance import feed, readers
from eii_custodian.conformance.constants import CONTRACT_TABLES
from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.key_log import KeyLog
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.conformance.schema_check import load_schema, parquet_type

SEED = 202701010
MIXTURES = 300
BATCHES = (1, 2, feed.FEED_BATCH)
Row = dict[str, str]


def _deps() -> FeedDependencies:
    return FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),),
        occupation_release=(("stand in title", "unmapped"),),
    )


def _wage_tables(
    files: list[Row] | None = None, records: list[Row] | None = None
) -> dict[str, list[Row]]:
    return {
        "salary_file": files
        or [
            {
                "file_id": SALARY_FILE,
                "employer_establishment_id": ESTABLISHMENT,
                "salary_month": "2026-01",
                "file_created_at": "2026-01-31T00:00:00Z",
                "total_salaries": "3000.00",
                "record_count": "1",
                "sif_version": "1",
            }
        ],
        "salary_record": records
        or [
            {
                "file_id": SALARY_FILE,
                "record_sequence": "1",
                "person_id": PERSON,
                "payment_frequency": "M",
                "working_days": "20",
                "net_salary": "3000.00",
                "basic_salary": "2500.00",
                "extra_hours": "0.00",
                "extra_income": "0.00",
                "deductions": "0.00",
                "payment_type": "normal",
            }
        ],
    }


def _clean(
    root: Path, contract: str
) -> tuple[Path, Path | None, FeedDependencies | None]:
    if contract == "business_register.v1":
        _registers(root)
        return register_feed(root / "feed"), catalogue(root / "cells"), None
    if contract == "employment.v1":
        return (
            write_bundle(
                root / "feed", "employment.v1", {"employment_spell": [employment_row()]}
            ),
            None,
            _deps(),
        )
    if contract == "wages.v1":
        return (
            write_bundle(root / "feed", "wages.v1", _wage_tables()),
            None,
            _deps(),
        )
    if contract == "residence.v1":
        return (
            residence_feed(root / "feed", [residence_row()]),
            catalogue(root / "cells"),
            None,
        )
    return mobility_feed(root / "feed"), mobility_catalogue(root / "cells"), None


def _registers(root: Path) -> tuple[Path, Path]:
    root.mkdir(parents=True, exist_ok=True)
    main = root / "main.csv"
    centre = root / "centre.csv"
    write_register(main, (MAIN_NUMBER,))
    write_register(centre, ())
    return main, centre


def _pair(
    bundle: Path,
    contract: str,
    tmp_path: Path,
    cells: Path | None,
    deps: FeedDependencies | None,
) -> None:
    main, centre = _registers(tmp_path / "regs")
    args = (bundle, contract, main, centre, cells, deps, GROUPS)
    got = check_feed(*args)
    expect = whole_check(*args)
    assert got == expect


def _each_batch(
    monkeypatch: pytest.MonkeyPatch,
    bundle: Path,
    contract: str,
    tmp_path: Path,
    cells: Path | None,
    deps: FeedDependencies | None,
) -> None:
    for size in BATCHES:
        monkeypatch.setattr(feed, "FEED_BATCH", size)
        _pair(bundle, contract, tmp_path, cells, deps)


@pytest.mark.parametrize("contract", tuple(CONTRACT_TABLES))
def test_a_clean_feed_matches_the_whole_table_measure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, contract: str
) -> None:
    bundle, cells, deps = _clean(tmp_path, contract)
    _each_batch(monkeypatch, bundle, contract, tmp_path, cells, deps)
    if contract != "employment.v1":
        return
    headed = write_bundle(
        tmp_path / "headed",
        "employment.v1",
        {"employment_spell": [employment_row(employer_sector="other")]},
    )
    path = headed / "employment_spell.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    lines[0] = lines[0].replace("person_id", "person_key")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _each_batch(monkeypatch, headed, "employment.v1", tmp_path, None, _deps())


def test_planted_feed_faults_match_the_measure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    plants: list[tuple[Path, str, Path | None, FeedDependencies | None]] = []
    bundle = write_bundle(
        tmp_path / "hash", "employment.v1", {"employment_spell": [employment_row()]}
    )
    manifest = json.loads((bundle / "feed_manifest.json").read_text(encoding="utf-8"))
    manifest["tables"][0]["sha256"] = "0" * 64
    (bundle / "feed_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    plants.append((bundle, "employment.v1", None, _deps()))

    reversed_bundle = write_bundle(
        tmp_path / "reversed",
        "employment.v1",
        {"employment_spell": [employment_row(spell_end="2025-12-01")]},
    )
    plants.append((reversed_bundle, "employment.v1", None, _deps()))

    cells = tmp_path / "cells.csv"
    write_catalogue(cells, ((CELL, "9", "true"),))
    placed = residence_feed(
        tmp_path / "placed", [residence_row(cell_status="unresolved")]
    )
    plants.append((placed, "residence.v1", cells, None))

    wages = write_bundle(tmp_path / "wage", "wages.v1", _wage_tables())
    wage_manifest = json.loads(
        (wages / "feed_manifest.json").read_text(encoding="utf-8")
    )
    wage_manifest["tables"][0]["row_count"] = 9
    (wages / "feed_manifest.json").write_text(
        json.dumps(wage_manifest), encoding="utf-8"
    )
    plants.append((wages, "wages.v1", None, _deps()))

    titles = occupation_map(
        tmp_path / "titles.csv",
        (("stand in title", "1111", "pending", "2026-01-01"),),
    )
    pending = write_bundle(
        tmp_path / "pending",
        "employment.v1",
        {"employment_spell": [employment_row()]},
    )
    plants.append(
        (
            pending,
            "employment.v1",
            None,
            FeedDependencies(
                register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),),
                occupation_map=titles,
                occupation_release=(("stand in title", "unmapped"),),
            ),
        )
    )
    grain_cells = tmp_path / "grain-cells.csv"
    write_catalogue(grain_cells, ((CELL, "9", "true"),))
    doubled_grain = register_feed(
        tmp_path / "grain",
        legal_rows=[legal_entity(), legal_entity()],
    )
    plants.append((doubled_grain, "business_register.v1", grain_cells, None))

    for other_rows in ((1, 2), (3,)):
        mixed = write_bundle(
            tmp_path / f"mixed-{other_rows[0]}",
            "employment.v1",
            {
                "employment_spell": [
                    employment_row(person_id=person(index)) for index in range(3)
                ]
            },
        )
        mixed_path = mixed / "employment_spell.csv"
        mixed_lines = mixed_path.read_text(encoding="utf-8").splitlines()
        header = mixed_lines[0].split(",")
        for line_no in other_rows:
            cells = mixed_lines[line_no].split(",")
            cells[header.index("generator_version")] = "vb"
            mixed_lines[line_no] = ",".join(cells)
        mixed_path.write_text("\n".join(mixed_lines) + "\n", encoding="utf-8")
        plants.append((mixed, "employment.v1", None, _deps()))

    ordered = write_bundle(
        tmp_path / "ordered",
        "employment.v1",
        {
            "employment_spell": [
                employment_row(employer_sector="other"),
                employment_row(person_id=person(2)),
                employment_row(person_id=person(3), reference_month="1999-01"),
            ]
        },
    )
    plants.append((ordered, "employment.v1", None, _deps()))

    crowded = [
        employment_row(
            person_id=person(index),
            employer_sector="other" if index in {0, 2} else "private",
        )
        for index in range(101)
    ]
    plants.append(
        (
            write_bundle(
                tmp_path / "crowded",
                "employment.v1",
                {"employment_spell": crowded},
            ),
            "employment.v1",
            None,
            _deps(),
        )
    )

    for bundle, contract, cat, deps in plants:
        _each_batch(monkeypatch, bundle, contract, tmp_path, cat, deps)


def test_two_and_three_faults_in_different_steps_match(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = [
        employment_row(employer_sector="other"),
        employment_row(person_id=person(2), spell_end="2025-12-01"),
        employment_row(person_id=person(3), occupation_code=""),
    ]
    bundle = write_bundle(
        tmp_path / "many", "employment.v1", {"employment_spell": rows}
    )
    manifest = json.loads((bundle / "feed_manifest.json").read_text(encoding="utf-8"))
    del manifest["seed"]
    (bundle / "feed_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    _each_batch(monkeypatch, bundle, "employment.v1", tmp_path, None, _deps())


def test_the_end_of_a_table_speaks_before_its_periods(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One row outside the period, one twice, and one identifier spelled otherwise."""
    usual = legal_entity()
    other = dict(usual, legal_entity_id=usual["legal_entity_id"].lower())
    assert other != usual
    bundle = register_feed(
        tmp_path / "ends", legal_rows=[legal_entity("1999-01-31"), other, usual]
    )
    cells = catalogue(tmp_path / "cells")
    _each_batch(monkeypatch, bundle, "business_register.v1", tmp_path, cells, None)
    main, centre = _registers(tmp_path / "regs")
    report = check_feed(
        bundle, "business_register.v1", main, centre, cells, None, GROUPS
    )
    reasons = [entry.reason for entry in report.entries]
    assert "SPELLING_REPAIRED_LEGAL_ENTITY" in reasons
    assert reasons.index("DUPLICATE_GRAIN") < reasons.index("PERIOD_OUTSIDE")


@pytest.mark.parametrize("place", ["first", "batch_end", "next_first", "last"])
def test_a_fault_at_batch_edges_matches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, place: str
) -> None:
    rows = [employment_row(person_id=person(index)) for index in range(101)]
    index = {"first": 0, "batch_end": 1, "next_first": 2, "last": 100}[place]
    rows[index] = employment_row(person_id=person(index), employer_sector="other")
    bundle = write_bundle(
        tmp_path / "edge", "employment.v1", {"employment_spell": rows}
    )
    _each_batch(monkeypatch, bundle, "employment.v1", tmp_path, None, _deps())


def test_empty_missing_doubled_and_unlisted_tables_match(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    empty = write_bundle(tmp_path / "empty", "employment.v1", {"employment_spell": []})
    _each_batch(monkeypatch, empty, "employment.v1", tmp_path, None, _deps())

    missing = write_bundle(
        tmp_path / "missing", "employment.v1", {"employment_spell": [employment_row()]}
    )
    (missing / "employment_spell.csv").unlink()
    _each_batch(monkeypatch, missing, "employment.v1", tmp_path, None, _deps())

    doubled = write_bundle(
        tmp_path / "doubled", "employment.v1", {"employment_spell": [employment_row()]}
    )
    manifest = json.loads((doubled / "feed_manifest.json").read_text(encoding="utf-8"))
    manifest["tables"].append(dict(manifest["tables"][0]))
    (doubled / "feed_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    _each_batch(monkeypatch, doubled, "employment.v1", tmp_path, None, _deps())

    unlisted = write_bundle(
        tmp_path / "unlisted", "employment.v1", {"employment_spell": [employment_row()]}
    )
    (unlisted / "extra.csv").write_text("a\n", encoding="utf-8")
    _each_batch(monkeypatch, unlisted, "employment.v1", tmp_path, None, _deps())


def _csv_path(bundle: Path, name: str) -> Path:
    return bundle / f"{name}.csv"


def test_broken_csv_and_parquet_match_the_measure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = [
        employment_row(employer_sector="other"),
        employment_row(person_id=person(2), nationality_group="international_visitors"),
        employment_row(person_id=person(3)),
    ]
    width = write_bundle(
        tmp_path / "width", "employment.v1", {"employment_spell": rows}
    )
    path = _csv_path(width, "employment_spell")
    path.write_text(path.read_text(encoding="utf-8") + "too,few\n", encoding="utf-8")
    _each_batch(monkeypatch, width, "employment.v1", tmp_path, None, _deps())

    unread = write_bundle(
        tmp_path / "bytes", "employment.v1", {"employment_spell": rows}
    )
    raw = _csv_path(unread, "employment_spell").read_bytes() + b"\xff\xfe"
    _csv_path(unread, "employment_spell").write_bytes(raw)
    _each_batch(monkeypatch, unread, "employment.v1", tmp_path, None, _deps())

    typed = {
        name: {
            column: parquet_type(load_schema("wages.v1", name), column)
            for column in load_schema("wages.v1", name)["properties"]
        }
        for name in ("salary_file", "salary_record")
    }
    parquet = parquet_feed(tmp_path / "pq", "wages.v1", typed, _wage_tables())
    cut = parquet / "salary_record.parquet"
    cut.write_bytes(cut.read_bytes()[:40])
    _each_batch(monkeypatch, parquet, "wages.v1", tmp_path, None, _deps())

    wrong = parquet_feed(tmp_path / "kind", "wages.v1", typed, _wage_tables())
    schema = load_schema("wages.v1", "salary_file")
    columns = tuple(schema["properties"])
    marks_rows = [
        {
            **{
                key: "synthetic"
                if key == "origin"
                else "worldgen"
                if key == "generator_name"
                else "va"
                for key in ("origin", "generator_name", "generator_version")
            },
            **_wage_tables()["salary_file"][0],
        }
    ]
    write_parquet(
        wrong / "salary_file.parquet",
        columns,
        marks_rows,
        {column: "VARCHAR" for column in columns},
        metadata={
            "origin": "synthetic",
            "generator_name": "worldgen",
            "generator_version": "va",
        },
    )
    _each_batch(monkeypatch, wrong, "wages.v1", tmp_path, None, _deps())

    instant_tables = _wage_tables()
    instant_tables["salary_file"][0]["file_created_at"] = "2026-01-31T00:00:00.800000Z"
    instants = parquet_feed(tmp_path / "instant", "wages.v1", typed, instant_tables)
    _each_batch(monkeypatch, instants, "wages.v1", tmp_path, None, _deps())


def test_an_instant_reaches_the_row_check_as_the_whole_table_reader_spells_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The contract takes a part of a second as well, so no report can tell it."""
    typed = {
        name: {
            column: parquet_type(load_schema("wages.v1", name), column)
            for column in load_schema("wages.v1", name)["properties"]
        }
        for name in ("salary_file", "salary_record")
    }
    tables = _wage_tables()
    written = "2026-01-31T00:00:00.800000Z"
    tables["salary_file"][0]["file_created_at"] = written
    bundle = parquet_feed(tmp_path / "instant", "wages.v1", typed, tables)
    seen: dict[str, list[Row]] = {"whole": [], "batches": []}

    def watch(module: object, way: str) -> None:
        real = module.row_errors  # type: ignore[attr-defined]

        def checked(schema: dict[str, object], row: Row) -> list[str]:
            seen[way].append(dict(row))
            return real(schema, row)

        monkeypatch.setattr(module, "row_errors", checked)

    watch(whole_feed, "whole")
    watch(feed, "batches")
    _pair(bundle, "wages.v1", tmp_path, None, _deps())
    assert len(seen["whole"]) == 2
    assert seen["batches"] == seen["whole"]
    spelled = next(r for r in seen["whole"] if "file_created_at" in r)
    assert spelled["file_created_at"] != written


def test_seeded_mixtures_match_the_measure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rng = random.Random(SEED)
    contracts = tuple(CONTRACT_TABLES)
    for number in range(MIXTURES):
        contract = contracts[number % len(contracts)]
        folder = tmp_path / f"mix-{number}"
        folder.mkdir()
        bundle, cells, deps = _clean(folder, contract)
        faults = rng.randint(0, 4)
        _sprinkle(bundle, contract, rng, faults)
        try:
            _each_batch(monkeypatch, bundle, contract, folder, cells, deps)
        except AssertionError:
            print(f"seed={SEED} feed={number}")
            raise


def _sprinkle(bundle: Path, contract: str, rng: random.Random, faults: int) -> None:
    table = CONTRACT_TABLES[contract][0]
    path = next(bundle.glob(f"{table}.*"))
    if path.suffix != ".csv" or faults == 0:
        if faults and (bundle / "feed_manifest.json").is_file() and rng.random() < 0.5:
            manifest = json.loads(
                (bundle / "feed_manifest.json").read_text(encoding="utf-8")
            )
            if "seed" in manifest:
                del manifest["seed"]
                (bundle / "feed_manifest.json").write_text(
                    json.dumps(manifest), encoding="utf-8"
                )
        return
    lines = path.read_text(encoding="utf-8").splitlines()
    if len(lines) < 2:
        return
    header = lines[0].split(",")
    for _ in range(faults):
        kind = rng.choice(("blank", "sector", "period"))
        cells = lines[1].split(",")
        if kind == "blank" and cells:
            cells[0] = ""
        elif kind == "sector" and "employer_sector" in header:
            cells[header.index("employer_sector")] = "other"
        elif kind == "period" and cells:
            cells[0] = "1999-01"
        lines[1] = ",".join(cells)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    manifest = json.loads((bundle / "feed_manifest.json").read_text(encoding="utf-8"))
    payload = path.read_bytes()
    for item in manifest["tables"]:
        if item.get("name") == table:
            item["sha256"] = hashlib.sha256(payload).hexdigest()
    (bundle / "feed_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")


def test_the_check_holds_no_more_than_one_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = [employment_row(person_id=person(index)) for index in range(6)]
    bundle = write_bundle(
        tmp_path / "bound", "employment.v1", {"employment_spell": rows}
    )
    seen: list[int] = []
    held_peak = {"n": 0}

    def no_whole(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("a table was read whole")

    real_csv = readers.csv_batches
    real_batches = readers.ParquetReader.batches

    def csv_wrap(path: Path, size: int) -> Iterator[object]:
        stream = real_csv(path, size)
        header = next(stream)
        yield header
        for batch in stream:
            seen.append(len(batch))  # type: ignore[arg-type]
            yield batch

    def parquet_wrap(
        self: readers.ParquetReader, path: Path, size: int
    ) -> Iterator[object]:
        stream = real_batches(self, path, size)
        header = next(stream)
        yield header
        for batch in stream:
            seen.append(len(batch))  # type: ignore[arg-type]
            yield batch

    real_add = KeyLog.add

    def add_wrap(self: KeyLog, key: object, row: int, *rest: str) -> None:
        real_add(self, key, row, *rest)  # type: ignore[arg-type]
        held_peak["n"] = max(held_peak["n"], self.held)

    monkeypatch.setattr(readers, "read_table", no_whole)
    monkeypatch.setattr(feed, "read_table", no_whole, raising=False)
    monkeypatch.setattr(readers, "csv_batches", csv_wrap)
    monkeypatch.setattr(readers.ParquetReader, "batches", parquet_wrap)
    monkeypatch.setattr(KeyLog, "add", add_wrap)
    monkeypatch.setattr(feed, "FEED_BATCH", 2)
    work = tmp_path / "work"
    work.mkdir()
    main, centre = _registers(tmp_path / "regs")
    report = check_feed(
        bundle, "employment.v1", main, centre, None, _deps(), GROUPS, work_parent=work
    )
    assert report.verdict == "pass"
    assert seen == [2, 2, 2]
    assert held_peak["n"] <= 20_000_000


def test_the_work_folder_is_private_and_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundle, _cells, deps = _clean(tmp_path, "employment.v1")
    work = tmp_path / "keys"
    work.mkdir()
    main, centre = _registers(tmp_path / "regs")
    seen_mode: list[int] = []
    real_mkdir = os.mkdir

    def mkdir_wrap(
        path: str | os.PathLike[str], mode: int = 0o777, **kwargs: object
    ) -> None:
        real_mkdir(path, mode)
        if Path(path).parent == work:
            seen_mode.append(stat.S_IMODE(os.stat(path).st_mode))

    monkeypatch.setattr(os, "mkdir", mkdir_wrap)
    report = check_feed(
        bundle,
        "employment.v1",
        main,
        centre,
        None,
        deps,
        GROUPS,
        work_parent=work,
    )
    assert report.verdict == "pass"
    assert list(work.iterdir()) == []
    assert seen_mode == [0o700]
    assert "EXTRA_FILE" not in {entry.reason for entry in report.entries}

    refused = write_bundle(
        tmp_path / "bad",
        "employment.v1",
        {"employment_spell": [employment_row(employer_sector="other")]},
    )
    check_feed(
        refused, "employment.v1", main, centre, None, deps, GROUPS, work_parent=work
    )
    assert list(work.iterdir()) == []

    broken = write_bundle(
        tmp_path / "broken", "employment.v1", {"employment_spell": [employment_row()]}
    )
    _csv_path(broken, "employment_spell").write_bytes(b"\xff")
    check_feed(
        broken, "employment.v1", main, centre, None, deps, GROUPS, work_parent=work
    )
    assert list(work.iterdir()) == []

    from eii_custodian.conformance.rows_employment import EmploymentRows

    def boom(self: EmploymentRows, *_args: object, **_kwargs: object) -> None:
        raise RuntimeError("planted-row-check")

    monkeypatch.setattr(EmploymentRows, "row", boom)
    with pytest.raises(RuntimeError, match="planted-row-check"):
        check_feed(
            bundle, "employment.v1", main, centre, None, deps, GROUPS, work_parent=work
        )
    assert list(work.iterdir()) == []


PRODUCER_HASHES = {
    "employment": {
        "coverage.json": "ef72f6d2233bf00ca549e8b0ded65b9749ae3d53fdbbad07869f4a275b1d74a3",
        "employment_spell.csv": "947cc586587c7a448450e83282dd8d8379c129bd7b46615a2b9a257700421858",
        "feed_manifest.json": "286f8b1b66bd0ccab376552423ce300f13ceffb4a27aef59e33e2aa6bc9ab5b2",
    },
    "residence": {
        "coverage.json": "8c520b73ba9820de4464394d20aacf8ca09d7429319076444dc5d0f08a33fb39",
        "feed_manifest.json": "d7a8b3e69587611400daae2c138fc8de46c0e68beb1936e8166dc4cd6ee798de",
        "residence.csv": "ffb83c77008b2e36d5b775acc6d31dde69755c46a360bf400a6773a000bc9a47",
    },
    "wages": {
        "coverage.json": "6e7a5ba50ea1829803e0e3333fd3ebf7010249ccc6113745aed5737d8fbeeb66",
        "feed_manifest.json": "3987bfc1631d9efc463621b8082fba537931ae0dc7e36665dff87ccd414e01de",
        "salary_file.csv": "c9dcd9e0a729b02e6d2334f03cf88ac1f330d3cab3e676dad8d0f7e8d4e73e7f",
        "salary_record.csv": "238bf7ff5126f4a439f1c0087e9c13b0b59867d278c717c2d9081a9be1f5869a",
    },
    "register": {
        "coverage.json": "a85aa191947dbd8bd82da7f562251975e0c0f6c3c99d8d2d58cc96fb69de65f8",
        "establishment.csv": "18700a1d8718a8278946cb67d1376709e5996359b4e493d0ca591a21a9b1a81e",
        "establishment_activity.csv": "329d2a81abd033d84a707c255cb0496da8483bb4add8ac975a6af292c3196bd2",
        "feed_manifest.json": "2a883a621622eedfd9d49be64b558800059233a136ad338351b0cf322ad7823a",
        "legal_entity.csv": "635f5745a7c50a565cd2c9c52a3f7fe8e52f81c6ddd67356f0db0c63a2459618",
    },
}


def _digest_tree(folder: Path) -> dict[str, str]:
    return {
        str(path.relative_to(folder)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(folder.rglob("*"))
        if path.is_file()
    }


def test_producer_files_and_sums_stay_as_before(tmp_path: Path) -> None:
    tests = Path(__file__).resolve().parents[1]
    for folder in (tests / "worldgen", tests / "linkage", tests / "conformance"):
        text = str(folder)
        if text not in sys.path:
            sys.path.insert(0, text)
    from month_support import SEED as MONTH_SEED
    from month_support import month_args
    from test_month_feed import hand_walk
    from test_month_feed import write as write_emp
    from test_residence_feed import publish, stayers
    from test_wage_feed import write as write_wage

    from eii_custodian.worldgen.register.snapshot import write_december_month

    emp_root = tmp_path / "emp"
    emp_root.mkdir()
    write_emp(hand_walk(), emp_root)
    assert _digest_tree(emp_root / "feed") == PRODUCER_HASHES["employment"]

    walk, homes = stayers(3)
    publish(tmp_path / "res", walk, homes)
    assert _digest_tree(tmp_path / "res" / "homes") == PRODUCER_HASHES["residence"]

    wage_root = tmp_path / "wage"
    wage_root.mkdir()
    write_wage(wage_root)
    assert _digest_tree(wage_root / "feed") == PRODUCER_HASHES["wages"]

    reg_root = tmp_path / "reg"
    reg_root.mkdir()
    write_december_month(*month_args(reg_root), seed=MONTH_SEED, interim=True)
    assert _digest_tree(reg_root / "month") == PRODUCER_HASHES["register"]
