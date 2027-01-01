"""Second-pass planted guards and bounded allocation, invented inputs only."""

import hashlib
import time
from collections import Counter
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.test_worldgen_register import read
from custodian.tests.test_worldgen_stock import stock_inputs, stock_record

from eii_custodian.worldgen.calibration.table import load_table
from eii_custodian.worldgen.calibration.values import WorkforceCell
from eii_custodian.worldgen.employment import stock
from eii_custodian.worldgen.employment.inputs import read_parameters
from eii_custodian.worldgen.employment.stock import (
    _allocate,
    _expand_pooled,
    build_december_stock,
    select_employers,
)
from eii_custodian.worldgen.employment.streams import stream
from eii_custodian.worldgen.isic import IsicReference


def _two_a(args):
    row = next(item for item in args[0].rows if item.section == "A")
    return tuple(replace(row, key=f"SYN-{i}", legal_key=f"SYN-{i}") for i in range(2))


def test_allocation_scales_and_counts_steps(tmp_path):
    args = stock_inputs(tmp_path)
    row = args[0].rows[0]
    employers = tuple(
        replace(row, key=f"SYN-{i}", legal_key=f"SYN-{i}") for i in range(1000)
    )
    table = replace(args[1], workforce=(replace(args[1].workforce[0], employees=3),))
    stats = {}
    matrix, caps = _allocate(
        table, employers, (("SYN", 1, 1, "s01_09"),), "SYN", steps=stats
    )
    selected = sum(n > 0 for n in caps)
    assert selected == 3
    assert sum(caps) == 3
    assert tuple(sum(row.values()) for row in matrix) == (3,)
    assert stats["draw"] == len(employers) + 1
    assert stats["rake"] == len(table.workforce) * selected
    assert stats["round"] == 0
    assert sum(len(row) for row in matrix) == len(table.workforce) * selected


def test_allocation_three_cells_keeps_exact_step_counts(tmp_path):
    args = stock_inputs(tmp_path)
    row = args[0].rows[0]
    employers = tuple(
        replace(row, key=f"SYN-{i}", legal_key=f"SYN-{i}") for i in range(1000)
    )
    table = replace(
        args[1],
        workforce=(
            WorkforceCell("1", "A", "s01_09", 1, Decimal(14), 1),
            WorkforceCell("2", "A", "s01_09", 1, Decimal(21), 2),
            WorkforceCell("3", "A", "s01_09", 1, Decimal(28), 3),
        ),
        sections=("A",),
    )
    stats = {}
    matrix, caps = _allocate(
        table, employers, (("SYN", 1, 3, "s01_09"),), "SYN", steps=stats
    )
    selected = sum(n > 0 for n in caps)
    assert selected == 1
    assert sum(caps) == 3
    assert tuple(sum(row.values()) for row in matrix) == (1, 1, 1)
    assert stats["draw"] == len(employers) + 1
    assert stats["rake"] == len(table.workforce) * selected
    assert stats["round"] == 0
    assert sum(len(row) for row in matrix) == len(table.workforce) * selected


def test_allocation_seed_exchangeability(tmp_path):
    args = stock_inputs(tmp_path)
    row = args[0].rows[0]
    employers = tuple(
        replace(row, key=f"SYN-{i}", legal_key=f"SYN-{i}") for i in range(200)
    )
    table = replace(args[1], workforce=(replace(args[1].workforce[0], employees=2000),))
    bands = (("SYN", 1, 2000, "s01_09"),)
    sets = []
    for seed in ("SYN-a", "SYN-b"):
        _, caps = _allocate(table, employers, bands, seed, steps={})
        chosen = {i for i, n in enumerate(caps) if n}
        assert chosen != set(range(len(chosen)))
        sets.append(chosen)
    assert sets[0] != sets[1]


def test_infeasible_section_before_placement(tmp_path):
    args = stock_inputs(tmp_path)
    table = replace(args[1], workforce=(replace(args[1].workforce[0], employees=3),))
    with pytest.raises(ValueError, match=r"^infeasible_capacities$"):
        _allocate(table, _two_a(args), (("SYN", 1, 1, "s01_09"),), "SYN")


def test_missing_section_named_refusal(tmp_path):
    args = stock_inputs(tmp_path)
    employers = tuple(replace(r, section=None) for r in args[0].rows)
    with pytest.raises(ValueError, match=r"^no_company_for_activity$"):
        _allocate(args[1], employers, (("SYN", 1, 3, "s01_09"),), "SYN")


def test_dormancy_counts_disjoint(tmp_path):
    reg = read(tmp_path)
    active, counts = select_employers(reg, Decimal(1), "SYN")
    assert not active
    # Hand-worked: 11 eligible biz rows, 2 financial-centre rows.
    assert counts["drawn_dormant"] == 11
    assert counts["financial_centre_without_jobs"] == 2


def test_parameter_hash_ignores_sibling(tmp_path):
    raw = yaml.safe_load(
        (
            repository_root(Path(__file__))
            / "custodian/worldgen/calibration_manifest.yaml"
        ).read_bytes()
    )
    path = tmp_path / "parameters.json"
    path.write_text(__import__("json").dumps(raw))
    first = read_parameters(path)
    raw["syn.unrelated"] = {"value": "changed"}
    path.write_text(__import__("json").dumps(raw))
    assert read_parameters(path).sha256 == first.sha256


@pytest.mark.parametrize("mode", ["named", "licences", "zero", "double"])
def test_residual_spread_excludes_named_cells(tmp_path, mode):
    args = stock_inputs(tmp_path)
    cell = WorkforceCell
    table = replace(
        args[1],
        sections=("A", "B", "C"),
        workforce=(
            cell("1", "A", "s01_09", 3, Decimal(14), 1),
            cell("2", "B", "s01_09", 2, Decimal(21), 2),
            cell("2", "C", "s01_09", 4, Decimal(28), 3),
            cell("1", "*", "*" if mode == "double" else "s01_09", 6, Decimal(35), 4),
        ),
    )
    params = args[2]
    cache = tmp_path / "licences.json"
    cache.write_text(
        __import__("json").dumps(
            [
                {
                    "lbldy": "SYN",
                    "rmz_lnsht_ltjry": "SYN-code",
                    "lnsht_ltjry": "SYN",
                    "dd_lrkhs_lnsht": 0 if mode == "zero" else 1,
                }
            ]
        )
    )
    if mode in ("licences", "zero"):
        params = replace(params, pooled_spread="licences")
    if mode == "zero":
        with pytest.raises(ValueError, match="missing_pooled_calibration"):
            _expand_pooled(
                table,
                params,
                cache,
                hashlib.sha256(cache.read_bytes()).hexdigest(),
                {"SYN-code": "C"},
            )
        return
    expanded, _ = _expand_pooled(
        table,
        params,
        cache,
        hashlib.sha256(cache.read_bytes()).hexdigest(),
        {"SYN-code": "C"},
    )
    residual = [c for c in expanded.workforce if c.row == 4]
    assert sum(c.employees for c in residual) == 6
    assert all((c.activity, c.size_band) != ("A", "s01_09") for c in residual)
    assert all(c.size_band != "*" for c in residual)
    assert all(c.salary_level_qar == Decimal(35) for c in residual)
    if mode == "named":
        assert {c.activity: c.employees for c in residual} == {"B": 2, "C": 4}
    if mode == "licences":
        assert {c.activity: c.employees for c in residual} == {"C": 6}


def test_schema_file_enforced(tmp_path, monkeypatch):
    import json

    schema = json.loads(
        (
            repository_root(Path(__file__))
            / "custodian/worldgen/employment/stock.schema.json"
        ).read_bytes()
    )
    schema["properties"]["december_stock"]["items"]["required"].append(
        "SYN-planted-column"
    )
    path = tmp_path / "schema.json"
    path.write_text(json.dumps(schema))
    monkeypatch.setattr(stock, "schema_path", lambda: path, raising=False)
    with pytest.raises(ValueError, match="seam_schema"):
        stock.build_december_stock(
            *stock_inputs(tmp_path),
            seed="SYN",
            destination=tmp_path / "out",
            input_record=stock_record(stock_inputs(tmp_path)[1]),
        )


@pytest.mark.parametrize("companies", [5000, 20000])
def test_whole_stock_scale(tmp_path, companies):
    args = list(stock_inputs(tmp_path))
    row = args[0].rows[0]
    args[0] = replace(
        args[0],
        rows=tuple(
            replace(
                row,
                key=f"SYN-row-{i}",
                legal_key=f"SYN-row-{i}",
                section="ABCDEF"[i % 6],
            )
            for i in range(companies)
        ),
    )
    cells = tuple(
        WorkforceCell(
            str(i % 10),
            "ABCDEF"[i // 10],
            ("s01_09", "s10_49", "s50_plus")[i % 3],
            12,
            Decimal(14),
            i + 1,
        )
        for i in range(60)
    )
    args[1] = replace(args[1], workforce=cells, sections=tuple("ABCDEF"))
    args[3].write_text(
        "size_class,min_jobs,max_jobs,size_band\nSYN-empty,0,0,no_payroll\nSYN-a,1,3,s01_09\nSYN-b,4,6,s10_49\nSYN-c,7,12,s50_plus\n"
    )
    args[5]["size_map"]["sha256"] = hashlib.sha256(args[3].read_bytes()).hexdigest()
    started = time.perf_counter()
    result = build_december_stock(
        *args,
        seed="SYN-scale",
        destination=tmp_path / "out",
        input_record=stock_record(args[1]),
    )
    elapsed = time.perf_counter() - started
    assert len(result.stock) == 720
    assert (
        sum(
            result.sidecar["counts"][k]
            for k in (
                "drawn_dormant",
                "financial_centre_without_jobs",
                "not_dormant_without_jobs",
                "with_jobs",
            )
        )
        == companies
    )
    print(f"SYN scale companies={companies} seconds={elapsed:.6f}")


def test_sibling_parameter_seam_bytes(tmp_path):
    import json

    args = list(stock_inputs(tmp_path))
    raw = yaml.safe_load(
        (
            repository_root(Path(__file__))
            / "custodian/worldgen/calibration_manifest.yaml"
        ).read_bytes()
    )
    path = tmp_path / "parameters.json"
    for folder, value in (("one", "before"), ("two", "after")):
        raw["syn.sibling"] = value
        path.write_text(json.dumps(raw))
        args[2] = replace(read_parameters(path), dormant_share=Decimal(0))
        build_december_stock(
            *args,
            seed="SYN",
            destination=tmp_path / folder,
            input_record=stock_record(args[1]),
        )
    for path in (tmp_path / "one").iterdir():
        assert path.read_bytes() == (tmp_path / "two" / path.name).read_bytes()


def test_fractional_dormancy_four_counts(tmp_path):
    args = list(stock_inputs(tmp_path))
    row = args[0].rows[0]
    rows = tuple(replace(row, key=f"SYN-{i}", legal_key=f"SYN-{i}") for i in range(6))
    fc = replace(row, source="fc_register", key="SYN-fc", legal_key="SYN-fc")
    args[0] = replace(args[0], rows=(*rows, fc))
    args[1] = replace(
        args[1],
        workforce=tuple(replace(cell, activity="A") for cell in args[1].workforce),
        sections=("A",),
    )
    args[2] = replace(args[2], dormant_share=Decimal("0.5"))
    rng = stream("SYN-count", "dormancy")
    expected = sum(rng.randrange(2) < 1 for _ in rows)
    rng.randrange(2)
    result = build_december_stock(
        *args,
        seed="SYN-count",
        destination=tmp_path / "out",
        input_record=stock_record(args[1]),
    )
    counts = result.sidecar["counts"]
    assert counts["drawn_dormant"] == expected
    assert counts["financial_centre_without_jobs"] == 1
    assert counts["with_jobs"] == len({r["establishment_id"] for r in result.stock})
    assert counts["not_dormant_without_jobs"] == 6 - expected - counts["with_jobs"]
    assert (
        sum(
            counts[k]
            for k in (
                "drawn_dormant",
                "financial_centre_without_jobs",
                "not_dormant_without_jobs",
                "with_jobs",
            )
        )
        == 7
    )


def test_pooled_residual_shape_and_duplicates(tmp_path):
    companies = (
        b"activity,area,size_band,companies\nA,national,s01_09,2\nB,national,s10_49,2\n"
    )
    declared = b'{"min_companies":1,"min_employees":1,"salary_rounding_unit":"7"}'
    header = "occupation_group,activity,size_band,employees,salary_level_qar\n"
    rows = "1,A,s01_09,1,14\n1,*,s01_09,1,21\n1,*,s01_09,1,28\n1,*,*,1,35\n"
    ref = IsicReference(("A", "B"), {}, {})
    workforce = (header + rows).encode()
    assert len(load_table(companies, workforce, declared, ref).workforce) == 4
    for extra in ("1,*,s01_09,1,21\n", "1,A,s01_09,1,42\n"):
        planted = (header + rows + extra).encode()
        with pytest.raises(ValueError, match=r"one_row_per_cell|overlapping_cells"):
            load_table(companies, planted, declared, ref)


def test_duplicate_employer_refused(tmp_path):
    args = list(stock_inputs(tmp_path))
    args[0] = replace(args[0], rows=(*args[0].rows, args[0].rows[0]))
    with pytest.raises(ValueError, match="duplicate_row_key"):
        build_december_stock(
            *args,
            seed="SYN",
            destination=tmp_path / "out",
            input_record=stock_record(args[1]),
        )


def test_integrated_joint_rounding_employer_totals(tmp_path):
    args = list(stock_inputs(tmp_path))
    row = next(item for item in args[0].rows if item.section == "A")
    args[0] = replace(
        args[0],
        rows=tuple(
            replace(row, key=f"SYN-employer-{i}", legal_key=f"SYN-employer-{i}")
            for i in range(2)
        ),
    )
    args[1] = replace(
        args[1],
        workforce=(
            WorkforceCell("1", "A", "s01_09", 1, Decimal(14), 1),
            WorkforceCell("2", "A", "s01_09", 1, Decimal(21), 2),
            WorkforceCell("3", "A", "s01_09", 1, Decimal(28), 3),
        ),
        sections=("A",),
    )
    args[3].write_text(
        "size_class,min_jobs,max_jobs,size_band\nSYN-empty,0,0,no_payroll\nSYN-small,1,2,s01_09\n"
    )
    args[5]["size_map"]["sha256"] = hashlib.sha256(args[3].read_bytes()).hexdigest()
    result = build_december_stock(
        *args,
        seed="SYN",
        destination=tmp_path / "out",
        input_record=stock_record(args[1]),
    )
    counts = Counter(row["registration_number"] for row in result.stock)
    assert counts == {"SYN-employer-0": 1, "SYN-employer-1": 2}
    assert sorted(row["occupation_group"] for row in result.stock) == ["1", "2", "3"]


@pytest.mark.parametrize(
    "band,lower,upper", [("s01_09", 1, 3), ("s10_49", 4, 6), ("s50_plus", 7, 12)]
)
@pytest.mark.parametrize("edge", ["lower", "upper"])
def test_named_band_edges_through_builder(tmp_path, band, lower, upper, edge):
    args = list(stock_inputs(tmp_path))
    row = next(item for item in args[0].rows if item.section == "A")
    args[0] = replace(args[0], rows=(row,))
    demand = lower if edge == "lower" else upper
    args[1] = replace(
        args[1],
        workforce=(replace(args[1].workforce[0], size_band=band, employees=demand),),
        sections=("A",),
    )
    args[3].write_text(
        f"size_class,min_jobs,max_jobs,size_band\nSYN-empty,0,0,no_payroll\nSYN-edge,{lower},{upper},{band}\n"
    )
    args[5]["size_map"]["sha256"] = hashlib.sha256(args[3].read_bytes()).hexdigest()
    result = build_december_stock(
        *args,
        seed="SYN",
        destination=tmp_path / "out",
        input_record=stock_record(args[1]),
    )
    assert len(result.stock) == demand
    assert len({row["establishment_id"] for row in result.stock}) == 1
    assert {row["size_band"] for row in result.targets} == {band}


@pytest.mark.parametrize("preferred", [True, False])
def test_double_pool_prefers_unpooled_bands(tmp_path, preferred):
    args = stock_inputs(tmp_path)
    cells = [
        WorkforceCell("1", "A", "s01_09", 2, Decimal(14), 1),
        WorkforceCell("1", "*", "s01_09", 2, Decimal(21), 2),
        WorkforceCell("2", "B", "s01_09", 2, Decimal(28), 3),
        WorkforceCell("1", "*", "*", 6, Decimal(35), 4),
        WorkforceCell("2", "B", "s10_49", 3, Decimal(42), 5),
    ]
    if not preferred:
        cells.extend(
            [
                WorkforceCell("1", "*", band, 2, Decimal(49), i)
                for i, band in enumerate(("s10_49", "s50_plus"), 6)
            ]
        )
    table = replace(args[1], workforce=tuple(cells), sections=("A", "B"))
    cache = tmp_path / "licences.json"
    cache.write_text(
        __import__("json").dumps(
            [
                {
                    "lbldy": "SYN",
                    "rmz_lnsht_ltjry": "SYN",
                    "lnsht_ltjry": "SYN",
                    "dd_lrkhs_lnsht": 1,
                }
            ]
        )
    )
    expanded, sources = _expand_pooled(
        table,
        args[2],
        cache,
        hashlib.sha256(cache.read_bytes()).hexdigest(),
        {"SYN": "B"},
    )
    residual = [c for c in expanded.workforce if c.row == 4]
    assert sum(c.employees for c in residual) == 6
    assert sources[4] == "activity_mix"
    assert all((c.activity, c.size_band) != ("A", "s01_09") for c in residual)
    assert (any(c.size_band == "s01_09" for c in residual)) is not preferred


@pytest.mark.parametrize("source", ["activity_map", "size_map", "frame"])
def test_supplied_source_hash_cannot_override_bytes(tmp_path, source):
    args = list(stock_inputs(tmp_path))
    args[5][source]["sha256"] = "b" * 64
    with pytest.raises(ValueError, match=r"source_hash|frame_hash"):
        build_december_stock(
            *args,
            seed="SYN",
            destination=tmp_path / "out",
            input_record=stock_record(args[1]),
        )
