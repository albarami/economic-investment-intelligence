"""December register month on invented companies."""

from __future__ import annotations

import csv
import json
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace

import pytest
from custodian.tests.worldgen.invented_register import FRAME_CELLS
from custodian.tests.worldgen.month_support import (
    ACTIVITY,
    SEED,
    commerce_company,
    month_args,
    month_rows,
    registers_of,
    template_rows,
)

from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.register.snapshot import (
    identifier_mapping,
    write_december_month,
)


def _write(args, *, interim: bool = True, seed: str = SEED):
    return write_december_month(*args, seed=seed, interim=interim)


def test_december_month_complete_on_invented_companies(tmp_path: Path) -> None:
    args = month_args(tmp_path)
    result = _write(args)
    assert result.report.verdict == "pass", result.report.text()
    assert result.finished is True
    coverage = json.loads((args[5] / "coverage.json").read_text(encoding="utf-8"))
    assert coverage["months"] == [{"month": "2025-12", "status": "complete"}]
    establishments = list(
        csv.DictReader((args[5] / "establishment.csv").open(encoding="utf-8"))
    )
    activities = {
        row["establishment_id"]: row
        for row in csv.DictReader(
            (args[5] / "establishment_activity.csv").open(encoding="utf-8")
        )
    }
    legal = {
        row["legal_entity_id"]: row
        for row in csv.DictReader((args[5] / "legal_entity.csv").open(encoding="utf-8"))
    }
    by_name = {row.name: row for row in args[0].rows if row.eligible}
    assert len(establishments) == 62
    for written in establishments:
        company = next(
            row for row in by_name.values() if row.name == written["trade_name"]
        )
        eid, lid = args[1][company.source + ":" + company.key]
        assert written["establishment_id"] == eid
        assert written["legal_entity_id"] == lid
        assert written["registration_number"] == company.key
        assert written["registered_cell"] == (
            str(company.cell) if company.cell is not None else ""
        )
        assert activities[eid]["activity_text"] == ACTIVITY
        assert activities[eid]["is_primary"] == "true"
        assert lid in legal
        assert legal[lid]["group_id"] == ""
    names = {row["trade_name"] for row in establishments}
    assert "SYN Month Later Issue" not in names
    assert any(row.source == "fc_register" for row in args[0].rows)


def test_same_seed_writes_equal_bytes(tmp_path: Path) -> None:
    first = tmp_path / "one"
    second = tmp_path / "two"
    first.mkdir()
    second.mkdir()
    args_a = month_args(first)
    args_b = month_args(second)
    assert _write(args_a).report.verdict == "pass"
    assert _write(args_b).report.verdict == "pass"
    for name in (
        "legal_entity.csv",
        "establishment.csv",
        "establishment_activity.csv",
        "feed_manifest.json",
        "coverage.json",
    ):
        assert (args_a[5] / name).read_bytes() == (args_b[5] / name).read_bytes()


def test_generated_month_leaves_address_type_empty_for_both_registers(tmp_path: Path):
    args = month_args(tmp_path)
    result = _write(args)
    assert result.report.verdict == "pass", result.report.text()
    companies = {
        args[1][company.source + ":" + company.key][0]: company
        for company in args[0].rows
        if company.eligible
    }
    with (args[5] / "establishment.csv").open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        assert reader.fieldnames is not None and "address_type" in reader.fieldnames
        written = list(reader)
    assert {row["establishment_id"] for row in written} == set(companies)
    assert {companies[row["establishment_id"]].source for row in written} == {
        "biz_register",
        "fc_register",
    }
    assert all(row["address_type"] == "" for row in written)


def test_month_ids_follow_the_stock_order(tmp_path: Path) -> None:
    args = month_args(tmp_path)
    establishments, legal = IdentifierSequence(SEED, "E"), IdentifierSequence(SEED, "L")
    entities: dict[str, str] = {}
    expected: dict[str, tuple[str, str]] = {}
    for row in sorted(args[0].rows, key=lambda item: (item.source, item.key)):
        if row.legal_key not in entities:
            entities[row.legal_key] = legal.next()
        expected[row.source + ":" + row.key] = (
            establishments.next(),
            entities[row.legal_key],
        )
    assert identifier_mapping(args[0], SEED) == expected
    result = _write(args)
    assert result.report.verdict == "pass"
    written = {
        row["registration_number"]: (row["establishment_id"], row["legal_entity_id"])
        for row in csv.DictReader(
            (args[5] / "establishment.csv").open(encoding="utf-8")
        )
    }
    for row in args[0].rows:
        if not row.eligible:
            continue
        assert written[row.key] == expected[row.source + ":" + row.key]


def test_shared_published_number_keeps_two_legal_entities(tmp_path: Path) -> None:
    biz, fc = template_rows(tmp_path)
    cell = next(iter(FRAME_CELLS))
    rows = list(month_rows(tmp_path, later=False, unresolved=0))
    left = commerce_company(
        biz,
        1,
        cell=cell,
        key="SYN-SHARE-L",
        legal_key="SYN-SHARE-L",
        name="SYN Month Shared Left",
    )
    right = commerce_company(
        biz,
        2,
        cell=cell,
        key="SYN-SHARE-R",
        legal_key="SYN-SHARE-R",
        name="SYN Month Shared Right",
    )
    rows[0] = left
    rows[1] = right
    ordered = tuple(sorted(rows, key=lambda row: (row.source, row.key)))
    folder = tmp_path / "shared"
    folder.mkdir()
    args = month_args(folder, ordered)
    result = _write(args)
    assert result.report.verdict == "pass", result.report.text()
    legal_ids = {
        row["legal_entity_id"]
        for row in csv.DictReader((args[5] / "legal_entity.csv").open(encoding="utf-8"))
    }
    written = {
        row["trade_name"]: row["legal_entity_id"]
        for row in csv.DictReader(
            (args[5] / "establishment.csv").open(encoding="utf-8")
        )
    }
    assert written["SYN Month Shared Left"] != written["SYN Month Shared Right"]
    assert written["SYN Month Shared Left"] in legal_ids
    assert written["SYN Month Shared Right"] in legal_ids
    del fc


def test_legal_key_that_is_not_the_row_key_refuses(tmp_path: Path) -> None:
    rows = list(month_rows(tmp_path, later=False, unresolved=0))
    rows[0] = replace(rows[0], legal_key="SYN-OTHER-LEGAL")
    folder = tmp_path / "legal"
    folder.mkdir()
    args = month_args(
        folder, tuple(sorted(rows, key=lambda row: (row.source, row.key)))
    )
    with pytest.raises(WorldRefusal, match="invented_legal_link"):
        write_december_month(*args, seed=SEED, interim=True)
    assert not args[5].exists()


def test_later_issue_is_absent_from_the_month(tmp_path: Path) -> None:
    args = month_args(tmp_path)
    result = _write(args)
    assert result.report.verdict == "pass"
    names = {
        row["trade_name"]
        for row in csv.DictReader(
            (args[5] / "establishment.csv").open(encoding="utf-8")
        )
    }
    assert "SYN Month Later Issue" not in names
    assert result.counts["later_issue"] == 1


@pytest.mark.parametrize(
    "plant",
    [
        "changed_copy",
        "wrong_month",
        "unresolved",
        "legal_link",
        "missing_identifier",
        "duplicate_identifier",
        "destination_exists",
    ],
)
def test_month_plants(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, plant: str
) -> None:
    from eii_custodian.worldgen.register import snapshot

    args = list(month_args(tmp_path))
    if plant == "unresolved":
        args[0] = replace(
            args[0],
            rows=tuple(
                replace(row, cell=None, cell_gap="no_point") for row in args[0].rows
            ),
        )
        args[1] = identifier_mapping(args[0], SEED)
        result = snapshot.write_december_month(*args, seed=SEED, interim=True)
        assert result.report.verdict == "refuse"
        assert any(entry.rule_id == "DAT-24" for entry in result.report.entries)
        assert not args[5].exists()
        return
    if plant == "legal_link":
        key = next(iter(args[1]))
        _eid, lid = args[1][key]
        other = next(item for item in args[1] if item != key)
        args[1] = dict(args[1])
        args[1][other] = (args[1][other][0], lid)
        with pytest.raises(WorldRefusal, match="invented_legal_link"):
            snapshot.write_december_month(*args, seed=SEED, interim=True)
        assert not args[5].exists()
        return
    if plant == "missing_identifier":
        args[1] = dict(args[1])
        args[1].pop(next(iter(args[1])))
        with pytest.raises(WorldRefusal, match="missing_identifier"):
            snapshot.write_december_month(*args, seed=SEED, interim=True)
        return
    if plant == "duplicate_identifier":
        args[1] = dict(args[1])
        keys = list(args[1])
        args[1][keys[1]] = (args[1][keys[0]][0], args[1][keys[1]][1])
        with pytest.raises(WorldRefusal, match="duplicate_identifier"):
            snapshot.write_december_month(*args, seed=SEED, interim=True)
        return
    if plant == "destination_exists":
        args[5].mkdir()
        with pytest.raises(WorldRefusal, match="destination_exists"):
            snapshot.write_december_month(*args, seed=SEED, interim=True)
        return
    if plant == "changed_copy":
        original = snapshot.shutil.copytree

        def tamper(source, destination):
            copied = original(source, destination)
            path = destination / "establishment.csv"
            path.write_bytes(path.read_bytes() + b"\n")
            return copied

        monkeypatch.setattr(snapshot.shutil, "copytree", tamper)
        with pytest.raises(WorldRefusal, match="seal_hash"):
            snapshot.write_december_month(*args, seed=SEED, interim=True)
        assert not args[5].exists()
        return
    original = snapshot.check_feed

    def check(bundle, *pos, **kw):
        path = bundle / "establishment.csv"
        path.write_text(path.read_text().replace("2025-12-31", "2025-11-30"))
        return original(bundle, *pos, **kw)

    monkeypatch.setattr(snapshot, "check_feed", check)
    result = snapshot.write_december_month(*args, seed=SEED, interim=True)
    assert result.report.verdict == "refuse"
    assert not args[5].exists()


def test_month_seed_and_linear_membership(tmp_path: Path) -> None:
    rows = month_rows(tmp_path, commerce=51, centre=0, unresolved=1, later=False)
    folder = tmp_path / "fifty"
    folder.mkdir()
    args = month_args(folder, rows)
    result = _write(args)
    assert result.report.verdict == "pass", result.report.text()
    manifest = json.loads((args[5] / "feed_manifest.json").read_bytes())
    assert manifest["seed"] == SEED
    with (args[5] / "legal_entity.csv").open(encoding="utf-8") as handle:
        assert len(list(csv.DictReader(handle))) == 51


def test_month_twenty_thousand_membership(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eii_custodian.worldgen.register import snapshot

    biz, _fc = template_rows(tmp_path)
    cell = next(iter(FRAME_CELLS))
    rows = tuple(
        commerce_company(
            biz,
            1,
            cell=cell,
            key=f"SYN-S{index:05d}",
            legal_key=f"SYN-S{index:05d}",
            name=f"SYN Month Scale {index:05d}",
            eligible=index < 19999,
        )
        for index in range(20000)
    )
    folder = tmp_path / "scale"
    folder.mkdir()
    registers = registers_of(rows)
    mapping = snapshot.identifier_mapping(registers, "SYN")

    class Counted(str):
        comparisons = 0
        ordering = False
        __hash__ = str.__hash__

        def __eq__(self, other):
            if not Counted.ordering:
                Counted.comparisons += 1
                assert Counted.comparisons <= 4 * 20000
            return super().__eq__(other)

        def __lt__(self, other):
            Counted.ordering = True
            return super().__lt__(other)

    mapping = {key: (eid, Counted(lid)) for key, (eid, lid) in mapping.items()}
    monkeypatch.setattr(
        snapshot, "check_feed", lambda *pos, **kw: SimpleNamespace(verdict="refuse")
    )
    args = list(month_args(folder, rows))
    args[0] = registers
    args[1] = mapping
    snapshot.write_december_month(*args, seed="SYN", interim=True)
    with (args[4] / "legal_entity.csv").open(encoding="utf-8") as handle:
        assert len(list(csv.DictReader(handle))) == 19999
    assert not args[5].exists()


def test_undated_company_count_reaches_the_generated_month_report(
    tmp_path: Path,
) -> None:
    rows = month_rows(tmp_path, later=False, unresolved=0)
    undated = {rows[0].key, rows[1].key, rows[-1].key}
    rows = tuple(
        replace(
            row,
            registration_issue_date=None if row.key in undated else "2024-05-01",
        )
        for row in rows
    )
    folder = tmp_path / "undated"
    folder.mkdir()
    args = list(month_args(folder, rows))
    assert {row.source for row in rows if row.key in undated} == {
        "biz_register",
        "fc_register",
    }
    args[0] = replace(args[0], counts={**args[0].counts, "no_date": 3})
    result = _write(args)
    assert result.report.verdict == "pass", result.report.text()
    assert result.counts["no_date"] == 3
    coverage = json.loads((args[5] / "coverage.json").read_bytes())
    assert "3 companies without a registration date." in coverage["known_gaps"]
