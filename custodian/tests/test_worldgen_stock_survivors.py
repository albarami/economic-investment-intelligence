from collections.abc import Callable
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from custodian.tests.test_worldgen_register import read as read_register_fixture
from custodian.tests.test_worldgen_stock import stock_inputs

from eii_custodian.worldgen.calibration.values import WorkforceCell
from eii_custodian.worldgen.employment import stock
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.stock import (
    _allocate,
    _band,
    _bands,
    _canonical,
    select_employers,
    validate_stock,
)


def refuses(
    expected: str, function: Callable[..., Any], *args: Any, **kwargs: Any
) -> None:
    with pytest.raises(WorldRefusal) as caught:
        function(*args, **kwargs)
    assert str(caught.value) == expected


def fixture(tmp_path: Path) -> tuple[Any, ...]:
    return stock_inputs(tmp_path)


def cell(
    occupation: str,
    activity: str,
    band: str,
    employees: int,
    row: int,
    salary: str = "14",
) -> WorkforceCell:
    return WorkforceCell(occupation, activity, band, employees, Decimal(salary), row)


def employers(args: tuple[Any, ...], sections: tuple[str, ...]) -> tuple[Any, ...]:
    template = args[0].rows[0]
    return tuple(
        replace(
            template,
            key=f"SYN-row-{index}",
            legal_key=f"SYN-row-{index}",
            section=section,
        )
        for index, section in enumerate(sections)
    )


def table(args: tuple[Any, ...], cells: tuple[WorkforceCell, ...]) -> Any:
    return replace(
        args[1],
        workforce=cells,
        sections=tuple(
            sorted({item.activity for item in cells if item.activity != "*"})
        ),
    )


@pytest.mark.parametrize("share", ["NaN", "Infinity", "-0.01", "1.01", "1.25"])
def test_dormancy_domain_and_exact_refusal(tmp_path: Path, share: str) -> None:
    registers = read_register_fixture(tmp_path)
    refuses("dormant_share", select_employers, registers, Decimal(share), "SYN")


def test_financial_centre_count_accumulates(tmp_path: Path) -> None:
    registers = read_register_fixture(tmp_path)
    row = next(row for row in registers.rows if row.source == "fc_register")
    rows = tuple(replace(row, key=f"SYN-centre-{index}") for index in range(3))
    _active, counts = select_employers(replace(registers, rows=rows), Decimal(0), "SYN")
    assert counts["financial_centre_without_jobs"] == 3


def test_canonical_json_escapes_non_ascii() -> None:
    assert _canonical({"SYN": "م"}) == b'{"SYN":"\\u0645"}'


BAND_HEADER = "size_class,min_jobs,max_jobs,size_band\n"


@pytest.mark.parametrize(
    "body,expected",
    [
        ("", "missing_size_mapping"),
        ("wrong,header\n", "size_mapping_header"),
        ("SYN-low,-1,0,no_payroll\n", "size_mapping"),
        ("SYN-high,2,1,s01_09\n", "size_mapping"),
        ("SYN-band,1,2,unknown\n", "size_mapping"),
        (",1,2,s01_09\n", "size_mapping"),
        ("SYN-empty,0,1,no_payroll\n", "size_class_straddle"),
        ("SYN-small,0,2,s01_09\n", "size_class_straddle"),
        (
            "SYN-small,1,3,s01_09\nSYN-next,3,5,s10_49\n",
            "size_class_straddle",
        ),
        (
            "SYN-same,1,3,s01_09\nSYN-same,4,5,s10_49\n",
            "size_mapping",
        ),
    ],
)
def test_band_mapping_refusals(tmp_path: Path, body: str, expected: str) -> None:
    path = tmp_path / "bands.csv"
    path.write_text(body if expected == "size_mapping_header" else BAND_HEADER + body)
    refuses(expected, _bands, path)


def test_band_mapping_missing_file_and_uncovered_messages(tmp_path: Path) -> None:
    refuses("missing_size_mapping", _bands, tmp_path / "absent.csv")
    refuses("uncovered_size_class", _band, 4, (("SYN", 1, 3, "s01_09"),))


def test_band_mapping_preserves_quoted_crlf(tmp_path: Path) -> None:
    path = tmp_path / "bands.csv"
    path.write_bytes(BAND_HEADER.encode() + b'"SYN\r\nclass",1,2,s01_09\r\n')
    assert _bands(path) == (("SYN\r\nclass", 1, 2, "s01_09"),)


def test_band_mapping_explicit_utf8(tmp_path: Path, monkeypatch: Any) -> None:
    path = tmp_path / "bands.csv"
    path.write_text(BAND_HEADER + "SYN-small,1,2,s01_09\n")
    original = Path.open

    def checked_open(self: Path, *args: Any, **kwargs: Any) -> Any:
        if self == path:
            encoding = kwargs.get("encoding")
            assert isinstance(encoding, str)
            assert encoding.replace("_", "-").lower() == "utf-8"
        return original(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", checked_open)
    assert _bands(path)[0][0] == "SYN-small"


def test_allocate_ignores_zero_demand_activity_without_employer(tmp_path: Path) -> None:
    args = fixture(tmp_path)
    matrix, capacities = _allocate(
        table(args, (cell("1", "B", "s01_09", 0, 1),)),
        (),
        (("SYN", 1, 3, "s01_09"),),
        "SYN",
    )
    assert matrix == ({},)
    assert capacities == ()


def test_allocate_rejects_unexpanded_pool_and_names_all_missing(
    tmp_path: Path,
) -> None:
    args = fixture(tmp_path)
    pooled = table(args, (cell("1", "*", "s01_09", 1, 1),))
    refuses(
        "missing_pooled_calibration",
        _allocate,
        pooled,
        (),
        (("SYN", 1, 3, "s01_09"),),
        "SYN",
    )
    missing = table(
        args, (cell("1", "B", "s01_09", 1, 1), cell("1", "A", "s01_09", 1, 2))
    )
    refuses(
        "no_company_for_activity",
        _allocate,
        missing,
        (),
        (("SYN", 1, 3, "s01_09"),),
        "SYN",
    )


def test_allocate_contiguous_classes_form_one_bound(tmp_path: Path) -> None:
    args = fixture(tmp_path)
    matrix, capacities = _allocate(
        table(args, (cell("1", "A", "s01_09", 4, 1),)),
        employers(args, ("A",)),
        (("SYN-small", 1, 3, "s01_09"), ("SYN-next", 4, 6, "s01_09")),
        "SYN",
    )
    assert matrix == ({0: 4},)
    assert capacities == (4,)


@pytest.mark.parametrize(
    "bands",
    [
        (("SYN-open", 1, None, "s01_09"), ("SYN-next", 7, 8, "s01_09")),
        (("SYN-small", 1, 3, "s01_09"), ("SYN-gap", 5, 6, "s01_09")),
    ],
)
def test_allocate_rejects_noncontiguous_band_bounds(
    tmp_path: Path, bands: tuple[tuple[str, int, int | None, str], ...]
) -> None:
    args = fixture(tmp_path)
    refuses(
        "uncovered_size_class",
        _allocate,
        table(args, (cell("1", "A", "s01_09", 4, 1),)),
        employers(args, ("A",)),
        bands,
        "SYN",
    )


def test_allocate_band_and_capacity_refusal_text(tmp_path: Path) -> None:
    args = fixture(tmp_path)
    input_table = table(args, (cell("1", "A", "s10_49", 4, 1),))
    refuses(
        "uncovered_size_class",
        _allocate,
        input_table,
        employers(args, ("A",)),
        (("SYN", 1, 3, "s01_09"),),
        "SYN",
    )
    with pytest.raises(WorldRefusal) as caught:
        _allocate(
            table(args, (cell("1", "A", "s01_09", 4, 1),)),
            employers(args, ("A",)),
            (("SYN", 0, 3, "s01_09"),),
            "SYN",
        )
    assert str(caught.value) == "infeasible_capacities"
    text = str(caught.value)
    assert "A" not in text
    assert "s01_09" not in text
    assert "4" not in text


def test_allocate_zero_demand_has_no_draw_or_selection(tmp_path: Path) -> None:
    args = fixture(tmp_path)
    stats: dict[str, int] = {}
    matrix, capacities = _allocate(
        table(args, (cell("1", "A", "s01_09", 0, 1),)),
        employers(args, ("A", "A")),
        (("SYN", 1, 3, "s01_09"),),
        "SYN",
        steps=stats,
    )
    assert matrix == ({},)
    assert capacities == (0, 0)
    assert stats == {"draw": 0, "rake": 0, "round": 0}


def test_allocate_open_band_can_choose_one_company(tmp_path: Path) -> None:
    args = fixture(tmp_path)
    matrix, capacities = _allocate(
        table(args, (cell("1", "A", "s50_plus", 1, 1),)),
        employers(args, ("A",)),
        (("SYN", 1, None, "s50_plus"),),
        "SYN",
    )
    assert matrix == ({0: 1},)
    assert capacities == (1,)


def test_allocate_skips_zero_section_without_stopping_later_section(
    tmp_path: Path,
) -> None:
    args = fixture(tmp_path)
    matrix, capacities = _allocate(
        table(args, (cell("1", "A", "s01_09", 0, 1), cell("1", "B", "s01_09", 1, 2))),
        employers(args, ("A", "B")),
        (("SYN", 1, 3, "s01_09"),),
        "SYN",
    )
    assert matrix == ({}, {1: 1})
    assert capacities == (0, 1)


def test_allocate_skips_zero_band_and_zero_group(tmp_path: Path) -> None:
    args = fixture(tmp_path)
    cells = (cell("1", "A", "s01_09", 0, 1), cell("1", "A", "s10_49", 1, 2))
    matrix, capacities = _allocate(
        table(args, cells),
        employers(args, ("A",)),
        (("SYN-small", 1, 1, "s01_09"), ("SYN-medium", 1, 1, "s10_49")),
        "SYN",
    )
    assert matrix == ({}, {0: 1})
    assert capacities == (1,)


def test_allocate_step_counts_accumulate_across_sections(tmp_path: Path) -> None:
    args = fixture(tmp_path)
    stats: dict[str, int] = {}
    matrix, _capacities = _allocate(
        table(args, (cell("1", "A", "s01_09", 1, 1), cell("1", "B", "s01_09", 1, 2))),
        employers(args, ("A", "B")),
        (("SYN", 1, 3, "s01_09"),),
        "SYN",
        steps=stats,
    )
    assert tuple(sum(row.values()) for row in matrix) == (1, 1)
    assert stats == {"draw": 4, "rake": 2, "round": 0}


def test_allocate_reserves_remaining_companies_for_later_bands(
    tmp_path: Path, monkeypatch: Any
) -> None:
    args = fixture(tmp_path)
    calls: list[tuple[int, int]] = []

    class UpperStream:
        def shuffle(self, _values: list[int]) -> None:
            return

        def randint(self, low: int, high: int) -> int:
            calls.append((low, high))
            return high

    monkeypatch.setattr(stock, "stream", lambda *_args: UpperStream())
    cells = (cell("1", "A", "s01_09", 3, 1), cell("1", "A", "s10_49", 2, 2))
    _matrix, capacities = _allocate(
        table(args, cells),
        employers(args, ("A", "A", "A")),
        (("SYN-small", 1, 3, "s01_09"), ("SYN-medium", 1, 2, "s10_49")),
        "SYN",
    )
    assert calls == [(1, 2), (1, 1)]
    assert capacities == (2, 1, 2)


def test_allocate_passes_step_counter_through_fractional_rounding(
    tmp_path: Path,
) -> None:
    args = fixture(tmp_path)
    cells = tuple(cell(str(index), "A", "s01_09", 1, index) for index in range(1, 4))
    stats: dict[str, int] = {}
    matrix, capacities = _allocate(
        table(args, cells),
        employers(args, ("A", "A")),
        (("SYN", 1, 2, "s01_09"),),
        "SYN",
        steps=stats,
    )
    assert sorted(capacities) == [1, 2]
    assert tuple(sum(row.values()) for row in matrix) == (1, 1, 1)
    assert stats["draw"] == 3
    assert stats["rake"] == 6
    assert stats["round"] > 0


@pytest.mark.parametrize("outer", [True, False])
def test_allocate_zip_length_checks(
    tmp_path: Path, monkeypatch: Any, outer: bool
) -> None:
    args = fixture(tmp_path)
    rounded: Any = () if outer else ((1, 0),)
    monkeypatch.setattr(stock, "controlled_round", lambda *_args, **_kwargs: rounded)
    with pytest.raises(ValueError) as caught:
        _allocate(
            table(args, (cell("1", "A", "s01_09", 1, 1),)),
            employers(args, ("A",)),
            (("SYN", 1, 1, "s01_09"),),
            "SYN",
        )
    assert type(caught.value) is ValueError


@pytest.fixture
def valid_stock_row() -> dict[str, str]:
    return {
        "person_id": "SYN-P-7WVJ2T3C",
        "registration_number": "SYN-key",
        "establishment_id": "SYN-E-7MQE8B",
        "occupation_group": "1",
        "employer_sector": "private",
        "worksite_basis": "unknown",
        "gender": "",
        "nationality_group": "syn_a",
    }


@pytest.mark.parametrize(
    "field,value,expected",
    [
        ("employer_sector", "other", "non_private_sector"),
        ("worksite_basis", "registered_address", "worksite_basis"),
        ("person_id", "SYN-invalid", "identifier_form"),
        ("establishment_id", "SYN-invalid", "identifier_form"),
        ("registration_number", "", "stock_value"),
        ("nationality_group", "", "stock_value"),
    ],
)
def test_stock_validation_exact_refusals(
    valid_stock_row: dict[str, str], field: str, value: str, expected: str
) -> None:
    row = {**valid_stock_row, field: value}
    register_keys = {
        valid_stock_row["establishment_id"]: valid_stock_row["registration_number"]
    }
    refuses(expected, validate_stock, (row,), register_keys)


def test_stock_schema_duplicate_and_eligibility_refusals(
    valid_stock_row: dict[str, str],
) -> None:
    register_keys = {
        valid_stock_row["establishment_id"]: valid_stock_row["registration_number"]
    }
    refuses(
        "stock_schema",
        validate_stock,
        ({**valid_stock_row, "SYN": "extra"},),
        register_keys,
    )
    refuses(
        "duplicate_person",
        validate_stock,
        (valid_stock_row, valid_stock_row),
        register_keys,
    )
    refuses("ineligible_employer", validate_stock, (valid_stock_row,), {})
