"""Third-pass allocation, lineage and reporting guards on invented inputs."""

import hashlib
import json
from collections import Counter
from dataclasses import replace
from decimal import Decimal

import pytest
from custodian.tests.test_worldgen_stock import stock_inputs, stock_record

from eii_custodian.worldgen.calibration.values import WorkforceCell
from eii_custodian.worldgen.employment import stock
from eii_custodian.worldgen.employment.stock import _allocate, build_december_stock


def _one_cell(args, employees):
    return replace(
        args[1],
        workforce=(replace(args[1].workforce[0], employees=employees),),
        sections=("A",),
    )


def test_even_capacities_and_seeded_remainder(tmp_path):
    args = stock_inputs(tmp_path)
    row = args[0].rows[0]
    employers = tuple(
        replace(row, key=f"SYN-row-{i}", legal_key=f"SYN-row-{i}") for i in range(10)
    )
    table = _one_cell(args, 105)
    remainders = []
    for seed in ("SYN-a", "SYN-b", "SYN-a"):
        _, capacities = _allocate(table, employers, (("SYN", 10, 11, "s01_09"),), seed)
        assert sum(capacities) == 105
        assert Counter(capacities) == Counter({10: 5, 11: 5})
        remainders.append({i for i, n in enumerate(capacities) if n == 11})
    assert remainders[0] == {2, 4, 6, 7, 8}
    assert remainders[0] == remainders[2]
    assert remainders[0] != remainders[1]

    open_table = replace(
        table,
        workforce=(replace(table.workforce[0], size_band="s50_plus"),),
    )
    _, open_capacities = _allocate(
        open_table, employers, (("SYN", 10, None, "s50_plus"),), "SYN-open"
    )
    selected = [n for n in open_capacities if n]
    assert sum(selected) == 105
    assert max(selected) - min(selected) <= 1
    assert min(selected) >= 10


def test_infeasible_even_split_asks_no_random_draw(tmp_path, monkeypatch):
    args = stock_inputs(tmp_path)

    def fail_on_call(*_args):
        raise AssertionError("random stream was requested")

    monkeypatch.setattr(stock, "stream", fail_on_call)
    row = next(item for item in args[0].rows if item.section == "A")
    employers = tuple(
        replace(row, key=f"SYN-{i}", legal_key=f"SYN-{i}") for i in range(2)
    )
    with pytest.raises(ValueError, match="infeasible_capacities"):
        _allocate(
            _one_cell(args, 3),
            employers,
            (("SYN", 2, 2, "s01_09"),),
            "SYN",
        )


def test_zero_lower_bound_has_named_refusal(tmp_path):
    args = stock_inputs(tmp_path)
    with pytest.raises(ValueError, match="infeasible_capacities"):
        _allocate(
            _one_cell(args, 3),
            args[0].rows,
            (("SYN", 0, 3, "s01_09"),),
            "SYN",
        )


def test_zero_demand_selects_nothing_and_asks_no_random_draw(tmp_path, monkeypatch):
    args = stock_inputs(tmp_path)
    calls = []

    class RecordingStream:
        def shuffle(self, values):
            calls.append("shuffle")

        def randint(self, low, high):
            calls.append("randint")
            return low

    def record_stream(*_args):
        calls.append("stream")
        return RecordingStream()

    monkeypatch.setattr(stock, "stream", record_stream)
    stats = {}
    row = next(item for item in args[0].rows if item.section == "A")
    employers = tuple(
        replace(row, key=f"SYN-{i}", legal_key=f"SYN-{i}") for i in range(2)
    )
    matrix, capacities = _allocate(
        _one_cell(args, 0),
        employers,
        (("SYN", 1, 3, "s01_09"),),
        "SYN",
        steps=stats,
    )
    assert matrix == ({},)
    assert capacities == (0, 0)
    assert calls == []
    assert stats == {"draw": 0, "rake": 0, "round": 0}


def test_positive_demand_without_a_company_has_named_refusal(tmp_path, monkeypatch):
    args = stock_inputs(tmp_path)

    def fail_on_call(*_args):
        raise AssertionError("random stream was requested")

    monkeypatch.setattr(stock, "stream", fail_on_call)
    with pytest.raises(ValueError, match=r"^no_company_for_activity$"):
        _allocate(_one_cell(args, 3), (), (("SYN", 1, 3, "s01_09"),), "SYN")


def test_two_hundred_company_builds_are_byte_identical(tmp_path):
    args = list(stock_inputs(tmp_path))
    row = args[0].rows[0]
    args[0] = replace(
        args[0],
        rows=tuple(
            replace(row, key=f"SYN-row-{i}", legal_key=f"SYN-row-{i}")
            for i in range(200)
        ),
    )
    args[1] = _one_cell(args, 2000)
    args[3].write_text(
        "size_class,min_jobs,max_jobs,size_band\n"
        "SYN-empty,0,0,no_payroll\nSYN-wide,1,2000,s01_09\n"
    )
    args[5]["size_map"]["sha256"] = hashlib.sha256(args[3].read_bytes()).hexdigest()
    build_december_stock(
        *args,
        seed="SYN-same",
        destination=tmp_path / "one",
        input_record=stock_record(args[1]),
    )
    build_december_stock(
        *args,
        seed="SYN-same",
        destination=tmp_path / "two",
        input_record=stock_record(args[1]),
    )
    first = {path.name: path.read_bytes() for path in (tmp_path / "one").iterdir()}
    second = {path.name: path.read_bytes() for path in (tmp_path / "two").iterdir()}
    assert set(first) == {
        "december_stock.csv",
        "december_salary_targets.csv",
        "december.json",
    }
    assert first == second


def test_cell_assignments_meet_employers_in_employer_order(tmp_path, monkeypatch):
    from eii_custodian.worldgen.employment.constants import PART_A_VERSION

    class OrderedSequence:
        def __init__(self, _seed, kind):
            self.kind = kind
            self.counter = 0

        def next(self):
            self.counter += 1
            body = (
                f"AB{self.counter:04d}CD"
                if self.kind == "P"
                else f"A{self.counter:03d}BC"
            )
            return f"SYN-{self.kind}-{body}"

        def state(self):
            return {
                "kind": self.kind,
                "counter": self.counter,
                "seed_hash": "SYN-ordered-identifiers",
                "version": PART_A_VERSION,
            }

    monkeypatch.setattr(stock, "IdentifierSequence", OrderedSequence)
    args = list(stock_inputs(tmp_path))
    row = args[0].rows[0]
    args[0] = replace(
        args[0],
        rows=tuple(
            replace(
                row,
                key=f"SYN-row-{i}",
                legal_key=f"SYN-employer-{i}",
            )
            for i in range(3)
        ),
    )
    args[0] = replace(
        args[0],
        rows=tuple(
            replace(item, key=f"SYN-employer-{i}")
            for i, item in enumerate(args[0].rows)
        ),
    )
    args[1] = _one_cell(args, 3)

    def shuffled_allocation(*_args):
        return (({2: 1, 0: 1, 1: 1},), (1, 1, 1))

    monkeypatch.setattr(stock, "_allocate", shuffled_allocation)
    first_result = build_december_stock(
        *args,
        seed="SYN-a",
        destination=tmp_path / "one",
        input_record=stock_record(args[1]),
    )
    build_december_stock(
        *args,
        seed="SYN-a",
        destination=tmp_path / "two",
        input_record=stock_record(args[1]),
    )
    first = {path.name: path.read_bytes() for path in (tmp_path / "one").iterdir()}
    second = {path.name: path.read_bytes() for path in (tmp_path / "two").iterdir()}
    assert first == second
    assert [
        (row["person_id"], row["registration_number"]) for row in first_result.stock
    ] == [
        ("SYN-P-AB0001CD", "SYN-employer-0"),
        ("SYN-P-AB0002CD", "SYN-employer-1"),
        ("SYN-P-AB0003CD", "SYN-employer-2"),
    ]


def test_success_reports_unmapped_companies_and_gives_them_no_job(tmp_path):
    args = list(stock_inputs(tmp_path))
    mapped = replace(args[0].rows[0], key="SYN-mapped", legal_key="SYN-mapped")
    second_mapped = replace(
        args[0].rows[1],
        key="SYN-mapped-2",
        legal_key="SYN-mapped-2",
        section="A",
    )
    unmapped = replace(
        args[0].rows[1],
        key="SYN-unmapped",
        legal_key="SYN-unmapped",
        section=None,
    )
    args[0] = replace(args[0], rows=(mapped, second_mapped, unmapped))
    args[1] = replace(
        args[1],
        workforce=tuple(replace(cell, activity="A") for cell in args[1].workforce),
        sections=("A",),
    )
    result = build_december_stock(
        *args,
        seed="SYN",
        destination=tmp_path / "out",
        input_record=stock_record(args[1]),
    )
    assert result.sidecar["counts"]["unmapped_companies"] == 1
    assert "licence_activity_map" not in result.sidecar["input_hashes"]
    assert all(row["registration_number"] != "SYN-unmapped" for row in result.stock)


def test_doubly_pooled_row_runs_through_builder(tmp_path):
    args = list(stock_inputs(tmp_path))
    first = replace(
        next(row for row in args[0].rows if row.section == "A"),
        section="A",
        key="SYN-A",
        legal_key="SYN-A",
    )
    second = replace(
        next(row for row in args[0].rows if row.section == "B"),
        section="B",
        key="SYN-B",
        legal_key="SYN-B",
    )
    third = replace(second, key="SYN-B2", legal_key="SYN-B2")
    args[0] = replace(args[0], rows=(first, second, third))
    args[1] = replace(
        args[1],
        sections=("A", "B"),
        workforce=(
            WorkforceCell("1", "A", "s01_09", 2, Decimal(14), 1),
            WorkforceCell("1", "*", "s01_09", 2, Decimal(21), 2),
            WorkforceCell("2", "B", "s01_09", 2, Decimal(28), 3),
            WorkforceCell("1", "*", "*", 6, Decimal(35), 4),
            WorkforceCell("2", "B", "s10_49", 12, Decimal(42), 5),
        ),
    )
    args[3].write_text(
        "size_class,min_jobs,max_jobs,size_band\n"
        "SYN-empty,0,0,no_payroll\n"
        "SYN-small,1,9,s01_09\n"
        "SYN-medium,10,49,s10_49\n"
        "SYN-large,50,,s50_plus\n"
    )
    args[5]["size_map"]["sha256"] = hashlib.sha256(args[3].read_bytes()).hexdigest()
    result = build_december_stock(
        *args,
        seed="SYN",
        destination=tmp_path / "out",
        input_record=stock_record(args[1]),
    )
    employers = {row["person_id"]: row["registration_number"] for row in result.stock}
    sections = {row.key: row.section for row in args[0].rows}
    pooled = [
        row
        for row in result.targets
        if row["activity"] == "*" and row["size_band"] == "*"
    ]
    assert len(pooled) == 6
    assert {sections[employers[row["person_id"]]] for row in pooled} == {"B"}
    totals = Counter()
    for row in result.stock:
        totals[sections[row["registration_number"]]] += 1
    assert totals == {"A": 2, "B": 22}
    employer_totals = Counter(row["registration_number"] for row in result.stock)
    assert employer_totals["SYN-B"] == 4
    assert employer_totals["SYN-B2"] == 18
    assert result.sidecar["pooled_weightings"]["4"] == "activity_mix"


def test_licence_activity_map_has_canonical_byte_lineage(tmp_path):
    args = list(stock_inputs(tmp_path))
    args[1] = replace(
        args[1],
        workforce=(
            *args[1].workforce,
            WorkforceCell("4", "*", "s01_09", 1, Decimal(35), 4),
        ),
    )
    args[2] = replace(args[2], pooled_spread="licences")
    cache = tmp_path / "licences.json"
    cache.write_text(
        json.dumps(
            [
                {
                    "lbldy": "SYN-area",
                    "rmz_lnsht_ltjry": "SYN-activity",
                    "lnsht_ltjry": "SYN-category",
                    "dd_lrkhs_lnsht": 3,
                }
            ]
        )
    )
    digest = hashlib.sha256(cache.read_bytes()).hexdigest()
    mapping = {"SYN-unused": "B", "SYN-activity": "A"}
    args[5]["lic_active"] = {**args[5]["frame"], "sha256": digest}
    result = build_december_stock(
        *args,
        seed="SYN",
        destination=tmp_path / "out",
        licence_cache=cache,
        licence_hash=digest,
        licence_activity_map=mapping,
        input_record=stock_record(args[1]),
    )
    canonical = json.dumps(
        mapping, sort_keys=True, ensure_ascii=True, separators=(",", ":")
    ).encode()
    assert (
        result.sidecar["input_hashes"]["licence_activity_map"]
        == hashlib.sha256(canonical).hexdigest()
    )


def test_cell_rows_store_only_nonzero_employer_entries(tmp_path):
    args = stock_inputs(tmp_path)
    row = args[0].rows[0]
    employers = tuple(
        replace(row, key=f"SYN-{i}", legal_key=f"SYN-{i}") for i in range(1000)
    )
    matrix, capacities = _allocate(
        _one_cell(args, 3),
        employers,
        (("SYN", 1, 1, "s01_09"),),
        "SYN",
    )
    assert sum(n > 0 for n in capacities) == 3
    assert len(matrix) == 1
    assert len(matrix[0]) == 3
    assert all(n > 0 for n in matrix[0].values())
    assert sum(matrix[0].values()) == 3
