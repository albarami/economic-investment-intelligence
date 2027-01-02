"""The batch feed check answers as the whole-table measure, on invented feeds."""

from __future__ import annotations

import hashlib
import json
import os
import random
import stat
import sys
import weakref
from collections import Counter
from collections.abc import Iterator
from decimal import Decimal, InvalidOperation
from pathlib import Path

import pytest
import whole_feed
from builders import (
    CELL,
    ESTABLISHMENT,
    GROUPS,
    PERSON,
    SALARY_FILE,
    employment_row,
    person,
    write_bundle,
    write_catalogue,
    write_parquet,
)
from feed_builders import (
    catalogue,
    legal_entity,
    mobility_catalogue,
    mobility_feed,
    occupation_map,
    parquet_feed,
    presence_row,
    register_feed,
    residence_feed,
    residence_row,
    split_row,
    write_coverage,
)
from feed_builders import (
    registers as _registers,
)
from test_rows_wages import _file as wage_file
from test_rows_wages import _record as wage_record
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
            wage_file(
                file_id=SALARY_FILE,
                employer_establishment_id=ESTABLISHMENT,
                file_created_at="2026-01-31T00:00:00Z",
                total_salaries="3000.00",
                sif_version="1",
            )
        ],
        "salary_record": records
        or [
            wage_record(
                file_id=SALARY_FILE,
                person_id=PERSON,
                payment_frequency="M",
                net_salary="3000.00",
                basic_salary="2500.00",
                extra_hours="0.00",
                extra_income="0.00",
                deductions="0.00",
                payment_type="normal",
            )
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


def _fault_hash(root: Path) -> tuple[Path, str, Path | None, FeedDependencies | None]:
    bundle = write_bundle(
        root / "hash", "employment.v1", {"employment_spell": [employment_row()]}
    )
    manifest = json.loads((bundle / "feed_manifest.json").read_text())
    manifest["tables"][0]["sha256"] = "0" * 64
    (bundle / "feed_manifest.json").write_text(json.dumps(manifest))
    return bundle, "employment.v1", None, _deps()


def _fault_reversed(
    root: Path,
) -> tuple[Path, str, Path | None, FeedDependencies | None]:
    bundle = write_bundle(
        root / "reversed",
        "employment.v1",
        {
            "employment_spell": [employment_row(spell_end="2025-12-01")],
        },
    )
    return bundle, "employment.v1", None, _deps()


def _fault_placed(root: Path) -> tuple[Path, str, Path | None, FeedDependencies | None]:
    cells = root / "cells.csv"
    write_catalogue(cells, ((CELL, "9", "true"),))
    bundle = residence_feed(root / "placed", [residence_row(cell_status="unresolved")])
    return bundle, "residence.v1", cells, None


def _fault_wage(root: Path) -> tuple[Path, str, Path | None, FeedDependencies | None]:
    bundle = write_bundle(root / "wage", "wages.v1", _wage_tables())
    manifest = json.loads((bundle / "feed_manifest.json").read_text())
    manifest["tables"][0]["row_count"] = 9
    (bundle / "feed_manifest.json").write_text(json.dumps(manifest))
    return bundle, "wages.v1", None, _deps()


def _fault_pending(
    root: Path,
) -> tuple[Path, str, Path | None, FeedDependencies | None]:
    titles = occupation_map(
        root / "titles.csv", (("stand in title", "1111", "pending", "2026-01-01"),)
    )
    bundle = write_bundle(
        root / "pending", "employment.v1", {"employment_spell": [employment_row()]}
    )
    deps = FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),),
        occupation_map=titles,
        occupation_release=(("stand in title", "unmapped"),),
    )
    return bundle, "employment.v1", None, deps


def _fault_grain(root: Path) -> tuple[Path, str, Path | None, FeedDependencies | None]:
    cells = root / "grain-cells.csv"
    write_catalogue(cells, ((CELL, "9", "true"),))
    bundle = register_feed(root / "grain", legal_rows=[legal_entity(), legal_entity()])
    return bundle, "business_register.v1", cells, None


def _fault_mixed(
    root: Path, other_rows: tuple[int, ...]
) -> tuple[Path, str, Path | None, FeedDependencies | None]:
    bundle = write_bundle(
        root / f"mixed-{other_rows[0]}",
        "employment.v1",
        {
            "employment_spell": [
                employment_row(person_id=person(index)) for index in range(3)
            ],
        },
    )
    path = bundle / "employment_spell.csv"
    lines = path.read_text().splitlines()
    header = lines[0].split(",")
    for line_no in other_rows:
        cells = lines[line_no].split(",")
        cells[header.index("generator_version")] = "vb"
        lines[line_no] = ",".join(cells)
    path.write_text("\n".join(lines) + "\n")
    return bundle, "employment.v1", None, _deps()


def _fault_ordered(
    root: Path,
) -> tuple[Path, str, Path | None, FeedDependencies | None]:
    bundle = write_bundle(
        root / "ordered",
        "employment.v1",
        {
            "employment_spell": [
                employment_row(employer_sector="other"),
                employment_row(person_id=person(2)),
                employment_row(person_id=person(3), reference_month="1999-01"),
            ]
        },
    )
    return bundle, "employment.v1", None, _deps()


def _fault_crowded(
    root: Path,
) -> tuple[Path, str, Path | None, FeedDependencies | None]:
    rows = [
        employment_row(
            person_id=person(index),
            employer_sector="other" if index in {0, 2} else "private",
        )
        for index in range(101)
    ]
    bundle = write_bundle(root / "crowded", "employment.v1", {"employment_spell": rows})
    return bundle, "employment.v1", None, _deps()


FAULT_CASES = {
    "hash": _fault_hash,
    "reversed": _fault_reversed,
    "placed": _fault_placed,
    "wage": _fault_wage,
    "pending": _fault_pending,
    "grain": _fault_grain,
    "mixed-first": lambda root: _fault_mixed(root, (1, 2)),
    "mixed-last": lambda root: _fault_mixed(root, (3,)),
    "ordered": _fault_ordered,
    "crowded": _fault_crowded,
}


@pytest.mark.parametrize("case", tuple(FAULT_CASES))
def test_planted_feed_faults_match_the_measure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    bundle, contract, cat, deps = FAULT_CASES[case](tmp_path)
    _each_batch(monkeypatch, bundle, contract, tmp_path, cat, deps)


def test_a_column_reason_stands_with_the_files_as_before(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The old walk asked for the columns twice; its first asking gave the place."""
    bundle = write_bundle(tmp_path / "columns", "wages.v1", _wage_tables())
    path = bundle / "salary_record.csv"
    header, *rows = path.read_text(encoding="utf-8").splitlines()
    lines = [f"{header},pay_share", *(f"{row},1" for row in rows)]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    manifest = json.loads((bundle / "feed_manifest.json").read_text(encoding="utf-8"))
    manifest["reference_period"] = "2026-01/2026-03"
    (bundle / "feed_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    main, centre = _registers(tmp_path / "regs")
    args = (bundle, "wages.v1", main, centre, None, _deps(), GROUPS)
    actual = check_feed(*args)
    assert actual == whole_check(*args)
    reasons = [entry.reason for entry in actual.entries]
    assert reasons[:3] == ["STORED_SHARE", "HEADER_MISSING", "COVERAGE_PERIOD"]
    _each_batch(monkeypatch, bundle, "wages.v1", tmp_path, None, _deps())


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
        real_mkdir(path, mode, **kwargs)
        parent = kwargs.get("dir_fd")
        if parent is not None and os.path.samestat(os.fstat(parent), work.stat()):
            seen_mode.append(stat.S_IMODE(os.stat(path, dir_fd=parent).st_mode))
        elif Path(path).parent == work:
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


@pytest.mark.parametrize("table", ["presence_hourly", "presence_split_hourly"])
@pytest.mark.parametrize("broken", [False, True])
def test_nan_waits_for_the_table_end(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, table: str, broken: bool
) -> None:
    monkeypatch.setattr(feed, "FEED_BATCH", 2)
    presence = [presence_row(expansion_factor="NaN"), presence_row("worker")]
    splits = [split_row("gender", "other", "NaN"), split_row("age_band", "other", "60")]
    bundle = mobility_feed(
        tmp_path / "feed",
        presence=presence if table == "presence_hourly" else None,
        presence_split=splits if table == "presence_split_hourly" else None,
    )
    if broken:
        path = bundle / f"{table}.csv"
        with path.open("a") as handle:
            handle.write("too,few\n")
    main, centre = _registers(tmp_path / "regs")
    args = (bundle, "mobility.v1", main, centre, None, None, GROUPS)
    if broken:
        expected = whole_check(*args)
        actual = check_feed(*args)
        assert actual == expected
        assert "ROW_WIDTH" in {entry.reason for entry in actual.entries}
    else:
        with pytest.raises(InvalidOperation):
            whole_check(*args)
        with pytest.raises(InvalidOperation):
            check_feed(*args)


@pytest.mark.parametrize("place", ["bundle", "inside", "above", "link", "outside"])
def test_work_parent_is_apart_from_the_bundle(tmp_path: Path, place: str) -> None:
    from eii_custodian.release.work_folder import WorkFolderRefusal

    bundle, cells, deps = _clean(tmp_path, "employment.v1")
    parents = {
        "bundle": bundle,
        "inside": bundle / "inside",
        "above": bundle.parent,
        "outside": tmp_path / "work",
    }
    parents["inside"].mkdir()
    parents["outside"].mkdir()
    link = tmp_path / "link"
    link.symlink_to(parents["inside"], target_is_directory=True)
    parents["link"] = link
    main, centre = _registers(tmp_path / "regs")
    before = _digest_tree(bundle)
    args = (bundle, "employment.v1", main, centre, cells, deps, GROUPS)
    if place == "outside":
        assert check_feed(*args, work_parent=parents[place]) == whole_check(*args)
    else:
        word = "WORK_PLACE" if place == "link" else "WORK_INSIDE_INPUT"
        with pytest.raises(WorkFolderRefusal, match=f"^{word}$"):
            check_feed(*args, work_parent=parents[place])
    assert _digest_tree(bundle) == before
    assert list(parents["inside"].iterdir()) == []
    assert list(parents["outside"].iterdir()) == []


def test_grain_closes_when_table_end_raises(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundle, cells, deps = _clean(tmp_path, "business_register.v1")
    main, centre = _registers(tmp_path / "regs")
    made: list[KeyLog] = []
    original = feed.KeyLog

    def log(folder: int | None = None) -> KeyLog:
        value = original(folder)
        made.append(value)
        return value

    def fail(*args: object) -> None:
        raise RuntimeError("table-end")

    monkeypatch.setattr(feed, "KeyLog", log)
    monkeypatch.setattr(feed, "_hash_and_count", fail)
    with pytest.raises(RuntimeError, match=r"^table-end$"):
        check_feed(bundle, "business_register.v1", main, centre, cells, deps, GROUPS)
    assert made
    assert all(not log._waiting and not log.files_held for log in made)


def test_the_last_row_dies_before_the_next_batch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    class Watched(dict[str, str]):
        pass

    bundle, cells, deps = _clean(tmp_path, "employment.v1")
    main, centre = _registers(tmp_path / "regs")
    write_bundle(
        bundle,
        "employment.v1",
        {
            "employment_spell": [
                employment_row(person_id=person(index)) for index in range(3)
            ]
        },
    )
    real = readers.csv_batches

    def batches(path: Path, size: int) -> Iterator[object]:
        stream = real(path, 1)
        yield next(stream)
        previous = None
        for batch in stream:
            if previous is not None:
                assert previous() is None, "the last row outlived its batch"
            rows = [Watched(row) for row in batch]
            previous = weakref.ref(rows[-1])
            yield rows
        assert previous is not None and previous() is None

    monkeypatch.setattr(readers, "csv_batches", batches)
    check_feed(bundle, "employment.v1", main, centre, cells, deps, GROUPS)


def test_a_broken_tables_months_are_forgotten(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bundle = write_bundle(
        tmp_path / "feed",
        "employment.v1",
        {"employment_spell": [employment_row(), employment_row(person_id=person(2))]},
        reference_period="2026-01/2026-02",
    )
    write_coverage(
        bundle,
        [
            {"month": "2026-01", "status": "complete"},
            {"month": "2026-02", "status": "complete"},
        ],
        known_gaps=["Employment gender: not drawn"],
    )
    with (bundle / "employment_spell.csv").open("a") as handle:
        handle.write("too,few\n")
    monkeypatch.setattr(feed, "FEED_BATCH", 2)
    _pair(bundle, "employment.v1", tmp_path, None, _deps())
    main, centre = _registers(tmp_path / "regs")
    actual = check_feed(bundle, "employment.v1", main, centre, None, _deps(), GROUPS)
    assert "PERIOD_MONTH_MISSING" not in {entry.reason for entry in actual.entries}


def test_months_are_prepared_once_for_many_batches(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rows = [employment_row(person_id=person(index)) for index in range(9)]
    bundle = write_bundle(
        tmp_path / "feed", "employment.v1", {"employment_spell": rows}
    )
    calls: list[str] = []
    original = feed.span_months

    def months(period: str) -> tuple[str, ...]:
        calls.append(period)
        return original(period)

    monkeypatch.setattr(feed, "span_months", months)
    monkeypatch.setattr(feed, "FEED_BATCH", 2)
    _pair(bundle, "employment.v1", tmp_path, None, _deps())
    assert calls == ["2026-01/2026-01"]


@pytest.mark.parametrize(
    "period",
    [
        "2026-01/2026-02",
        "2026-02/2026-01",
        "2026-01",
        "",
        None,
        7,
    ],
)
def test_period_edges_have_the_same_report_hash(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, period: object
) -> None:
    rows = [
        employment_row(person_id=person(index), reference_month=month)
        for index, month in enumerate(("2025-12", "2026-01", "2026-02", "2026-03", ""))
    ]
    rows.insert(2, dict(rows[1]))
    bundle = write_bundle(
        tmp_path / "feed", "employment.v1", {"employment_spell": rows}
    )
    path = bundle / "feed_manifest.json"
    manifest = json.loads(path.read_text())
    manifest["reference_period"] = period
    path.write_text(json.dumps(manifest))
    main, centre = _registers(tmp_path / "regs")
    args = (bundle, "employment.v1", main, centre, None, _deps(), GROUPS)
    monkeypatch.setattr(feed, "FEED_BATCH", 2)
    expected, actual = whole_check(*args), check_feed(*args)
    assert (
        hashlib.sha256(repr(actual).encode()).hexdigest()
        == hashlib.sha256(repr(expected).encode()).hexdigest()
    )
    assert actual == expected


def test_each_wage_condition_is_asked_once(monkeypatch: pytest.MonkeyPatch) -> None:
    from test_rows_wages import _record

    from eii_custodian.conformance import rows_wages, rules_wages
    from eii_custodian.conformance.tally import Tally

    calls: Counter[str] = Counter()
    real_amount = rules_wages.readable_amount
    real_full = rules_wages._full_month

    class Amount(Decimal):
        def __lt__(self, other: object) -> bool:
            calls["below_floor"] += 1
            return super().__lt__(other)

    def amount(text: str) -> Decimal | None:
        calls["readable_amount"] += 1
        value = real_amount(text)
        return None if value is None else Amount(str(value))

    def full(row: Row) -> bool:
        calls["full_month"] += 1
        return real_full(row)

    monkeypatch.setattr(rules_wages, "readable_amount", amount)
    monkeypatch.setattr(rules_wages, "_full_month", full)
    if hasattr(rows_wages, "readable_amount"):
        monkeypatch.setattr(rows_wages, "readable_amount", amount)
    if hasattr(rows_wages, "_full_month"):
        monkeypatch.setattr(rows_wages, "_full_month", full)
    with rows_wages.WageRows(_deps(), ()) as checker:
        for index in range(9):
            checker.row(Tally(), "salary_record", index, _record())
    assert calls == {"readable_amount": 18, "full_month": 9, "below_floor": 9}


def test_wage_row_reason_order_and_feed_share(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from test_rows_wages import _file, _record

    rows = [
        _record(basic_salary="-1", deductions="2"),
        _record(person_id=person(2), record_sequence="2", basic_salary="1"),
        _record(person_id=person(3), record_sequence="3", basic_salary="NaN"),
    ]
    bundle = write_bundle(tmp_path / "feed", "wages.v1", _wage_tables([_file()], rows))
    main, centre = _registers(tmp_path / "regs")
    args = (bundle, "wages.v1", main, centre, None, _deps(), GROUPS)
    monkeypatch.setattr(feed, "FEED_BATCH", 2)
    actual, expected = check_feed(*args), whole_check(*args)
    assert actual == expected
    assert (
        hashlib.sha256(repr(actual).encode()).digest()
        == hashlib.sha256(repr(expected).encode()).digest()
    )
    reasons = [entry.reason for entry in actual.entries]
    assert reasons.index("BASIC_NOT_POSITIVE") < reasons.index("DEDUCTION_REASON")
    assert "QUALITY_SHARE_MISMATCH" in reasons


@pytest.mark.parametrize("earlier", [False, True])
def test_folder_removal_failure_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, earlier: bool
) -> None:
    from eii_custodian.conformance.rows_employment import EmploymentRows
    from eii_custodian.release.work_folder import WorkFolderRefusal

    bundle, cells, deps = _clean(tmp_path, "employment.v1")
    main, centre = _registers(tmp_path / "regs")
    work = tmp_path / "work"
    work.mkdir()

    def removal(*args: object, **kwargs: object) -> None:
        raise OSError("removal")

    def end(self: EmploymentRows, *args: object) -> None:
        raise RuntimeError("earlier")

    monkeypatch.setattr(os, "rmdir", removal)
    if earlier:
        monkeypatch.setattr(EmploymentRows, "end", end)
    error = RuntimeError if earlier else WorkFolderRefusal
    # A note beside the error is part of the text that is compared here.
    message = "^earlier\nWORK_CLEANUP$" if earlier else "^WORK_CLEANUP$"
    with pytest.raises(error, match=message) as caught:
        check_feed(
            bundle, "employment.v1", main, centre, cells, deps, GROUPS, work_parent=work
        )
    if earlier:
        assert "WORK_CLEANUP" in getattr(caught.value, "__notes__", ())


def test_an_exchanged_work_folder_and_its_contents_stay(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eii_custodian.release.work_folder import WorkFolderRefusal

    bundle, cells, deps = _clean(tmp_path, "employment.v1")
    main, centre = _registers(tmp_path / "regs")
    work = tmp_path / "work"
    work.mkdir()
    names: list[Path] = []
    original = feed._hash_and_count

    def exchange(*args: object) -> None:
        original(*args)
        (folder,) = work.iterdir()
        folder.rename(tmp_path / "moved")
        folder.mkdir()
        (folder / "foreign").write_text("theirs")
        names.append(folder)

    monkeypatch.setattr(feed, "_hash_and_count", exchange)
    with pytest.raises(WorkFolderRefusal, match=r"^WORK_CLEANUP$"):
        check_feed(
            bundle, "employment.v1", main, centre, cells, deps, GROUPS, work_parent=work
        )
    assert (names[0] / "foreign").read_text() == "theirs"
    assert list((tmp_path / "moved").iterdir()) == []


def test_failed_folder_rights_leave_no_work_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eii_custodian.release.work_folder import WorkFolderRefusal

    bundle, cells, deps = _clean(tmp_path, "employment.v1")
    main, centre = _registers(tmp_path / "regs")
    work = tmp_path / "work"
    work.mkdir()
    real = os.mkdir

    def wrong_mode(path: object, mode: int = 0o777, **kwargs: object) -> None:
        real(path, mode, **kwargs)
        if kwargs.get("dir_fd") is not None:
            os.chmod(path, 0o755, dir_fd=kwargs["dir_fd"])

    monkeypatch.setattr(os, "mkdir", wrong_mode)
    with pytest.raises(WorkFolderRefusal, match=r"^WORK_LOST$"):
        check_feed(
            bundle, "employment.v1", main, centre, cells, deps, GROUPS, work_parent=work
        )
    assert list(work.iterdir()) == []


def test_a_failed_spilled_log_close_still_releases_the_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eii_custodian.conformance.key_log import KeyLogFailure

    bundle, cells, deps = _clean(tmp_path, "business_register.v1")
    main, centre = _registers(tmp_path / "regs")
    work = tmp_path / "work"
    work.mkdir()
    original = feed.KeyLog
    close = KeyLog.close
    spilled: list[bool] = []

    def log(folder: int | None = None) -> KeyLog:
        return original(folder, run_bytes=1)

    def fail_after_close(self: KeyLog) -> None:
        failed = self.files_held and not spilled
        close(self)
        if failed:
            spilled.append(True)
            raise KeyLogFailure("planted-close")

    monkeypatch.setattr(feed, "KeyLog", log)
    monkeypatch.setattr(KeyLog, "close", fail_after_close)
    with pytest.raises(KeyLogFailure, match=r"^planted-close$"):
        check_feed(
            bundle,
            "business_register.v1",
            main,
            centre,
            cells,
            deps,
            GROUPS,
            work_parent=work,
        )
    assert spilled == [True]
    assert list(work.iterdir()) == []
