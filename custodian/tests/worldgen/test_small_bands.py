"""Invented size-band moves of a small world; hand-worked from the checked bands."""

from collections import Counter, defaultdict
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.test_worldgen_stock import stock_inputs, stock_record
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen import small_bands as bands_mod
from eii_custodian.worldgen.calibration.values import (
    CalibrationTable,
    CompanyCell,
    DeclaredFormat,
    WorkforceCell,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.stock import (
    _band,
    _bands,
    build_december_stock,
)

FACTOR = Fraction(1, 2)
PAY = Decimal(14)
OTHER_PAY = Decimal(21)


def _checked():
    root = repository_root(Path(__file__))
    return _bands(root / "custodian/worldgen/register/size_bands.csv")


def _cell(occupation, activity, band, jobs, pay, row):
    return WorkforceCell(occupation, activity, band, jobs, pay, row)


def _table(*cells, companies=None):
    if companies is None:
        companies = (CompanyCell("A", "national", "s01_09", 2, 1),)
    return CalibrationTable(
        companies=companies,
        workforce=tuple(cells),
        sha256={"companies.csv": "b" * 64, "workforce.csv": "c" * 64},
        declared_format=DeclaredFormat(1, 1, Decimal(7), "a" * 64),
        sections=("A", "B"),
    )


def _by_row(table):
    return {cell.row: cell for cell in table.workforce}


def _group_jobs(table):
    jobs = defaultdict(int)
    for cell in table.workforce:
        jobs[cell.activity, cell.size_band] += cell.employees
    return dict(jobs)


def _lowest(bands):
    lowest = {}
    for _name, low, _high, band in bands:
        lowest[band] = low if band not in lowest else min(lowest[band], low)
    return lowest


def _sums(table):
    activity = Counter()
    occupation = Counter()
    pay = Counter()
    for cell in table.workforce:
        activity[cell.activity] += cell.employees
        occupation[cell.activity, cell.occupation_group] += cell.employees
        pay[cell.activity, cell.occupation_group, cell.salary_level_qar] += (
            cell.employees
        )
    return sum(activity.values()), dict(activity), dict(occupation), dict(pay)


def _refusal(table, bands, factor, code):
    try:
        raise ValueError("SYN-sentinel-name-7654321")
    except ValueError:
        with pytest.raises(Exception) as caught:
            bands_mod.small_bands(table, bands, factor)
    error = caught.value
    assert type(error) is WorldRefusal
    assert error.args == (code,)
    assert str(error) == code
    assert error.__cause__ is error.__context__ is None
    assert not vars(error)
    assert "SYN-sentinel" not in repr(error)
    return error


def test_1_thin_group_moves_and_full_group_stays():
    bands = _checked()
    # Hand-worked: s10_49 starts at 10. One job is below 10 and lies in s01_09.
    moved = bands_mod.small_bands(
        _table(_cell("1", "A", "s10_49", 1, PAY, 1)), bands, FACTOR
    )
    assert _by_row(moved)[1].size_band == "s01_09"
    assert _by_row(moved)[1].employees == 1
    # Ten jobs reach 10, so the group stays in s10_49 and the table is unread.
    held = _table(_cell("1", "A", "s10_49", 10, PAY, 1))
    stayed = bands_mod.small_bands(held, bands, FACTOR)
    assert stayed is held
    assert stayed.workforce[0].size_band == "s10_49"
    # Nine jobs are one below 10 and lie in s01_09.
    nine = bands_mod.small_bands(
        _table(_cell("1", "A", "s10_49", 9, PAY, 1)), bands, FACTOR
    )
    assert nine.workforce[0].size_band == "s01_09"


def test_2_top_band_moves_whole_and_lowest_count_is_fifty():
    bands = _checked()
    # Three cells 5+4+3=12. Twelve is below 50 and lies in s10_49, not in s01_09.
    twelve = _table(
        _cell("1", "A", "s50_plus", 5, PAY, 1),
        _cell("2", "A", "s50_plus", 4, OTHER_PAY, 2),
        _cell("3", "A", "s50_plus", 3, PAY, 3),
    )
    moved = bands_mod.small_bands(twelve, bands, FACTOR)
    assert {cell.size_band for cell in moved.workforce} == {"s10_49"}
    assert [cell.employees for cell in moved.workforce] == [5, 4, 3]
    # 3+2+2=7. Seven lies in s01_09, so the whole group moves there.
    seven = bands_mod.small_bands(
        _table(
            _cell("1", "A", "s50_plus", 3, PAY, 1),
            _cell("2", "A", "s50_plus", 2, OTHER_PAY, 2),
            _cell("3", "A", "s50_plus", 2, PAY, 3),
        ),
        bands,
        FACTOR,
    )
    assert {cell.size_band for cell in seven.workforce} == {"s01_09"}
    # Fifty reaches the lowest count of the two top classes (50, not 100).
    fifty = _table(_cell("1", "A", "s50_plus", 50, PAY, 1))
    assert bands_mod.small_bands(fifty, bands, FACTOR) is fifty
    # Forty-nine is below 50 and lies in s10_49.
    forty_nine = bands_mod.small_bands(
        _table(_cell("1", "A", "s50_plus", 49, PAY, 1)), bands, FACTOR
    )
    assert forty_nine.workforce[0].size_band == "s10_49"


def test_3_one_step_and_order_of_cells():
    bands = _checked()
    thin = _cell("1", "A", "s10_49", 9, PAY, 1)
    held = _cell("2", "A", "s01_09", 5, OTHER_PAY, 2)
    # Nine moves to s01_09; five stays. After the step the group holds 9+5=14
    # and is not judged again, so it stays in s01_09 rather than s10_49.
    table = _table(thin, held)
    answer = bands_mod.small_bands(table, bands, FACTOR)
    assert _by_row(answer)[1].size_band == "s01_09"
    assert _by_row(answer)[2].size_band == "s01_09"
    assert _group_jobs(answer) == {("A", "s01_09"): 14}
    reverse = bands_mod.small_bands(_table(held, thin), bands, FACTOR)
    assert _by_row(reverse)[1].size_band == _by_row(answer)[1].size_band
    assert _by_row(reverse)[2].size_band == _by_row(answer)[2].size_band
    # A group of nine that loses nobody and gets nobody: same band in every order.
    alone = _cell("1", "A", "s10_49", 9, PAY, 1)
    other = _cell("1", "B", "s01_09", 3, PAY, 2)
    first = bands_mod.small_bands(_table(alone, other), bands, FACTOR)
    second = bands_mod.small_bands(_table(other, alone), bands, FACTOR)
    assert _by_row(first)[1].size_band == _by_row(second)[1].size_band == "s01_09"
    assert _by_row(first)[2].size_band == _by_row(second)[2].size_band == "s01_09"


def test_4_equal_cells_merge_and_pay_levels_stay():
    bands = _checked()
    # Row 4 holds 4 jobs in s10_49 and moves to s01_09; row 2 already holds 3
    # there with the same occupation, activity and pay. 4+3=7, smaller row 2,
    # and the merged cell stands where row 4 stood.
    merged = bands_mod.small_bands(
        _table(
            _cell("1", "A", "s10_49", 4, PAY, 4),
            _cell("1", "A", "s01_09", 3, PAY, 2),
        ),
        bands,
        FACTOR,
    )
    assert len(merged.workforce) == 1
    assert merged.workforce[0].employees == 7
    assert merged.workforce[0].row == 2
    assert merged.workforce[0].size_band == "s01_09"
    assert merged.workforce[0].salary_level_qar == PAY
    # The same jobs with pay 14 and 21 stay two cells: no pay is averaged.
    split = bands_mod.small_bands(
        _table(
            _cell("1", "A", "s10_49", 4, PAY, 4),
            _cell("1", "A", "s01_09", 3, OTHER_PAY, 2),
        ),
        bands,
        FACTOR,
    )
    assert len(split.workforce) == 2
    assert [cell.salary_level_qar for cell in split.workforce] == [PAY, OTHER_PAY]
    assert [cell.employees for cell in split.workforce] == [4, 3]


def test_5_sums_and_held_objects():
    bands = _checked()
    companies = (CompanyCell("A", "national", "s01_09", 2, 1),)
    table = _table(
        _cell("1", "A", "s01_09", 2, PAY, 1),
        _cell("1", "A", "s10_49", 9, OTHER_PAY, 2),
        _cell("2", "A", "s50_plus", 12, PAY, 3),
        _cell("1", "B", "s01_09", 3, Decimal(28), 4),
        _cell("2", "B", "s10_49", 10, Decimal(28), 5),
        _cell("2", "B", "s50_plus", 7, Decimal(35), 6),
        companies=companies,
    )
    # Hand-worked jobs: 2+9+12+3+10+7=43. A holds 23, B holds 20.
    # A occupation 1 holds 11 and occupation 2 holds 12; B holds 3 and 17.
    before = _sums(table)
    assert before[0] == 43
    assert before[1] == {"A": 23, "B": 20}
    answer = bands_mod.small_bands(table, bands, FACTOR)
    assert _sums(answer) == before
    assert answer.companies is table.companies
    assert answer.sha256 is table.sha256
    assert answer.declared_format is table.declared_format
    assert answer.sections is table.sections
    stayed = _table(_cell("1", "A", "s01_09", 3, PAY, 1), companies=companies)
    assert bands_mod.small_bands(stayed, bands, FACTOR) is stayed
    held = tuple(table.workforce)
    bands_mod.small_bands(table, bands, FACTOR)
    assert table.workforce == held


def test_6_factor_one_and_invalid_factors(monkeypatch):
    bands = _checked()
    table = _table(_cell("1", "A", "s10_49", 1, PAY, 1))

    def forbidden(*_args, **_kwargs):
        pytest.fail("factor one called a later step")

    monkeypatch.setattr(bands_mod, "_band", forbidden, raising=False)
    monkeypatch.setattr(bands_mod, "small_total", forbidden, raising=False)
    assert bands_mod.small_bands(table, bands, Fraction(1)) is table
    monkeypatch.undo()
    for factor in (0.5, True, "1/2", Fraction(0), Fraction(-1), Fraction(2), 1):
        _refusal(table, bands, factor, "RECORD_SCALE")


def test_7_pooled_cells():
    bands = _checked()
    pooled_activity = _table(_cell("1", "*", "s01_09", 3, PAY, 1))
    pooled_band = _table(_cell("1", "A", "*", 3, PAY, 1))
    _refusal(pooled_activity, bands, FACTOR, "SMALL_SHAPE")
    _refusal(pooled_band, bands, FACTOR, "SMALL_SHAPE")
    assert bands_mod.small_bands(pooled_activity, bands, Fraction(1)) is pooled_activity
    assert bands_mod.small_bands(pooled_band, bands, Fraction(1)) is pooled_band


def test_8_december_refused_before_and_built_after(tmp_path):
    registers, base, parameters, mapping, groups, lineage = stock_inputs(tmp_path)
    bands = _bands(mapping)
    # Five jobs in s10_49 cannot fill a company of ten: 5//10=0.
    thin = replace(
        base,
        workforce=(
            _cell("1", "A", "s10_49", 5, PAY, 1),
            _cell("2", "A", "s01_09", 3, OTHER_PAY, 2),
            _cell("3", "B", "s01_09", 1, Decimal(28), 3),
        ),
    )
    with pytest.raises(WorldRefusal, match=r"^infeasible_capacities$"):
        build_december_stock(
            registers,
            thin,
            parameters,
            mapping,
            groups,
            lineage,
            seed="SYN-small-bands",
            destination=tmp_path / "before",
            input_record=stock_record(thin),
        )
    moved = bands_mod.small_bands(thin, bands, FACTOR)
    result = build_december_stock(
        registers,
        moved,
        parameters,
        mapping,
        groups,
        lineage,
        seed="SYN-small-bands",
        destination=tmp_path / "after",
        input_record=stock_record(moved),
    )
    # Smaller jobs stay 5+3+1=9; the factor is not applied again.
    assert len(result.stock) == 9
    counts = Counter(row["establishment_id"] for row in result.stock)
    assert len(counts) >= 2
    assert len(set(counts.values())) >= 2
    targets = {row["person_id"]: row for row in result.targets}
    for row in result.stock:
        jobs = counts[row["establishment_id"]]
        band = _band(jobs, bands)
        assert targets[row["person_id"]]["size_band"] == band
        company_people = [
            item
            for item in result.stock
            if item["establishment_id"] == row["establishment_id"]
        ]
        assert len(company_people) == jobs
        assert all(
            targets[item["person_id"]]["size_band"] == band for item in company_people
        )
    # Activity B has one company. Ten jobs cannot sit in s01_09, whose top is 9.
    crowded = replace(base, workforce=(_cell("3", "B", "s01_09", 10, Decimal(28), 1),))
    after = bands_mod.small_bands(crowded, bands, FACTOR)
    with pytest.raises(WorldRefusal, match=r"^infeasible_capacities$"):
        build_december_stock(
            registers,
            after,
            parameters,
            mapping,
            groups,
            lineage,
            seed="SYN-small-bands",
            destination=tmp_path / "crowded",
            input_record=stock_record(after),
        )
    assert not (tmp_path / "crowded").exists()


def test_9_sentinel_stays_out_of_refusals(capsys):
    bands = _checked()
    sentinel = "SYN-sentinel-name"
    number = 7654321
    table = _table(
        _cell(sentinel, "A", "s10_49", 1, Decimal(number), 1),
        companies=(CompanyCell("A", sentinel, "s01_09", 2, 1),),
    )
    table = replace(
        table, sha256={"companies.csv": sentinel, "workforce.csv": "c" * 64}
    )
    answer = bands_mod.small_bands(table, bands, FACTOR)
    printed = repr(answer) + str(answer) + repr(answer.workforce[0])
    assert sentinel not in printed and str(number) not in printed
    _refusal(
        replace(table, workforce=(replace(table.workforce[0], employees=True),)),
        bands,
        FACTOR,
        "SMALL_SHAPE",
    )
    captured = capsys.readouterr()
    assert captured.out == captured.err == ""


@pytest.mark.parametrize(
    "case",
    [
        "table",
        "bands",
        "band_item",
        "cell",
        "jobs",
        "name",
        "row",
        "salary",
        "band",
        "empty_jobs",
    ],
)
def test_shape_and_uncovered(case):
    bands = _checked()
    table = _table(_cell("1", "A", "s10_49", 1, PAY, 1))
    if case == "table":
        _refusal(object(), bands, FACTOR, "SMALL_SHAPE")
    elif case == "bands":
        _refusal(table, (), FACTOR, "SMALL_SHAPE")
    elif case == "band_item":
        _refusal(table, (("micro", 1, 9),), FACTOR, "SMALL_SHAPE")
    elif case == "cell":
        _refusal(replace(table, workforce=("no-cell",)), bands, FACTOR, "SMALL_SHAPE")
    elif case == "jobs":
        _refusal(
            replace(table, workforce=(replace(table.workforce[0], employees=True),)),
            bands,
            FACTOR,
            "SMALL_SHAPE",
        )
    elif case == "name":
        _refusal(
            replace(
                table, workforce=(replace(table.workforce[0], occupation_group=1),)
            ),
            bands,
            FACTOR,
            "SMALL_SHAPE",
        )
    elif case == "row":
        _refusal(
            replace(table, workforce=(replace(table.workforce[0], row=True),)),
            bands,
            FACTOR,
            "SMALL_SHAPE",
        )
    elif case == "salary":
        _refusal(
            replace(
                table,
                workforce=(
                    replace(table.workforce[0], salary_level_qar=Decimal("NaN")),
                ),
            ),
            bands,
            FACTOR,
            "SMALL_SHAPE",
        )
    elif case == "band":
        _refusal(
            replace(table, workforce=(replace(table.workforce[0], size_band="s99"),)),
            bands,
            FACTOR,
            "SMALL_SHAPE",
        )
    else:
        _refusal(
            replace(table, workforce=(replace(table.workforce[0], employees=0),)),
            bands,
            FACTOR,
            "uncovered_size_class",
        )


@settings(deadline=None)
@given(
    rows=st.lists(
        st.tuples(
            st.sampled_from(("1", "2")),
            st.sampled_from(("A", "B")),
            st.sampled_from(("s01_09", "s10_49", "s50_plus")),
            st.integers(min_value=1, max_value=60),
            st.sampled_from((PAY, OTHER_PAY)),
        ),
        min_size=1,
        max_size=8,
    )
)
def test_10_generated_sums_floors_and_second_call(rows):
    bands = _checked()
    cells = tuple(
        _cell(occupation, activity, band, jobs, pay, row)
        for row, (occupation, activity, band, jobs, pay) in enumerate(rows, 1)
    )
    table = _table(*cells)
    answer = bands_mod.small_bands(table, bands, FACTOR)
    assert _sums(answer) == _sums(table)
    lowest = _lowest(bands)
    for (_activity, band), jobs in _group_jobs(answer).items():
        assert jobs >= lowest[band]
    again = bands_mod.small_bands(answer, bands, FACTOR)
    assert again is answer
