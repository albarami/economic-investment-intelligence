"""The December pay reference takes the pairs of establishment and number as an input.

Every record, name and number here is invented. The pairs of a test come from the
invented register alone, through the present helper, and never from a written stock.
"""

from __future__ import annotations

import csv
import inspect
import itertools
import json
from collections.abc import Callable, Sequence
from pathlib import Path
from types import MappingProxyType
from typing import Any

import pytest
from custodian.tests.stock_register_keys import stock_register_keys
from custodian.tests.test_wages_reference_survivors import inputs_only
from custodian.tests.test_worldgen_stock import stock_inputs
from custodian.tests.test_worldgen_stock_survivors_seam import rewrite_table
from custodian.tests.test_worldgen_wages_guards import fixture
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.employment.stock import read_december_stock
from eii_custodian.worldgen.wages import reference

STOCK_SEED = "SYN-stock"  # the seed of the stock that the pay fixture builds
FUNCTIONS = ("build_reference", "read_reference")
PASSED = "passed"
ABSENT_NUMBER = "SYN-REG-absent"
WRITTEN = ["december_coverage.csv", "december_pay_reference.csv", "pay_reference.json"]
# The four sums of the private parts (calibration, declared_format, pay_format
# and pay_map) left as separate sums: `private_inputs` stands in their place.
INPUT_HASHES = [
    "employers",
    "fit_spec",
    "manifest",
    "mean_admissions",
    "policy",
    "private_inputs",
    "public_receipts",
    "stock",
    "stock_metadata",
    "targets",
]


def _case(tmp_path: Path) -> tuple[dict[str, Any], dict[str, str]]:
    """The inputs of the pay fixture and the pairs of its whole register month."""
    inputs = fixture(tmp_path)
    month = stock_register_keys(stock_inputs(tmp_path)[0], STOCK_SEED)
    return inputs, month


def _raised(
    function: Callable[..., Any], *args: Any, **kwargs: Any
) -> BaseException | None:
    """What a call raised, or nothing; each test asserts its kind and its code."""
    try:
        function(*args, **kwargs)
    except Exception as error:
        return error
    return None


def _code(error: BaseException | None) -> str:
    return PASSED if error is None else f"{type(error).__name__}:{error}"


def _call(name: str, inputs: dict[str, Any]) -> BaseException | None:
    """Call one of the two functions; the reader takes no seed and no destination."""
    if name == "build_reference":
        return _raised(reference.build_reference, **inputs)
    return _raised(
        reference.read_reference, inputs["destination"], **inputs_only(inputs)
    )


def _tree(root: Path) -> dict[str, bytes | None]:
    """Every folder and file under a root, each file with its bytes."""
    return {
        str(path.relative_to(root)): path.read_bytes() if path.is_file() else None
        for path in sorted(root.rglob("*"))
    }


def _said(error: BaseException | None) -> str:
    """The text of a refusal, of its cause and of its context, along both chains."""
    texts: list[str] = []
    pending, done = [error], set[int]()
    while pending:
        item = pending.pop()
        if item is not None and id(item) not in done:
            done.add(id(item))
            texts += [str(item), repr(item)]
            pending += [item.__cause__, item.__context__]
    return "\n".join(texts)


def _renumber(folder: Path, numbers: Sequence[str], every: bool) -> tuple[str, str]:
    """Renumber the last stock row, or every row of its establishment; rehash."""
    rows = list(csv.reader((folder / "december_stock.csv").read_text().splitlines()))
    number = rows[0].index("registration_number")
    place = rows[0].index("establishment_id")
    old = rows[-1][number]
    new = next(other for other in numbers if other != old)
    for row in rows[1:] if every else rows[-1:]:
        if row[place] == rows[-1][place]:
            row[number] = new
    rewrite_table(folder, "december_stock.csv", [rows[0], *sorted(rows[1:])])
    return old, new


def _plant(
    fault: str, inputs: dict[str, Any], month: dict[str, str], every: bool
) -> tuple[dict[str, str], list[str]]:
    """Plant one fault; give the pairs for the call and what no refusal may say."""
    if fault == "ineligible_employer":
        missing = inputs["employers"][0].establishment_id
        lacking = {e: number for e, number in month.items() if e != missing}
        return lacking, [missing, month[missing]]
    numbers = (
        sorted(month.values())
        if fault == "registration_other_company"
        else [ABSENT_NUMBER]
    )
    return dict(month), list(_renumber(inputs["stock_folder"], numbers, every))


def _refuses_with_the_code_of_the_stock_reader(
    tmp_path: Path, name: str, fault: str, every: bool = False
) -> None:
    inputs, month = _case(tmp_path)
    inputs["register_keys"] = month
    if name == "read_reference":
        assert _code(_raised(reference.build_reference, **inputs)) == PASSED
    inputs["register_keys"], unsaid = _plant(fault, inputs, month, every)
    before = _tree(tmp_path)
    error = _call(name, inputs)
    assert _code(error) == "WorldRefusal:" + fault
    assert _tree(tmp_path) == before
    assert inputs["destination"].exists() is (name == "read_reference")
    assert [text for text in unsaid if text in _said(error)] == []


@pytest.mark.parametrize("name", FUNCTIONS)
@pytest.mark.parametrize("every", [False, True], ids=["one-row", "all-its-rows"])
def test_t1_a_row_with_the_number_of_another_company_refuses(
    tmp_path: Path, name: str, every: bool
) -> None:
    # With all the rows of an establishment renumbered the stock agrees with itself:
    # only pairs that do not come from it can tell.
    _refuses_with_the_code_of_the_stock_reader(
        tmp_path, name, "registration_other_company", every
    )


@pytest.mark.parametrize("name", FUNCTIONS)
@pytest.mark.parametrize("fault", ["registration_unknown", "ineligible_employer"])
def test_t2_an_unknown_number_and_a_missing_establishment_refuse(
    tmp_path: Path, name: str, fault: str
) -> None:
    _refuses_with_the_code_of_the_stock_reader(tmp_path, name, fault)


def test_t3_prepare_takes_the_pairs_by_name_and_has_no_default() -> None:
    parameter = inspect.signature(reference._prepare).parameters.get("register_keys")
    assert parameter is not None
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
    assert parameter.default is inspect.Parameter.empty


@pytest.mark.parametrize("name", FUNCTIONS)
@pytest.mark.parametrize("handed", ["absent", "none", "sequence"])
def test_t3_a_call_without_the_pairs_refuses_as_pay_input(
    tmp_path: Path, name: str, handed: str
) -> None:
    inputs, month = _case(tmp_path)
    inputs["register_keys"] = month
    if name == "read_reference":
        assert _code(_raised(reference.build_reference, **inputs)) == PASSED
    if handed == "absent":
        del inputs["register_keys"]
    else:
        inputs["register_keys"] = None if handed == "none" else sorted(month.items())
    before = _tree(tmp_path)
    error = _call(name, inputs)
    assert _code(error) == "WorldRefusal:PAY_INPUT"
    assert _tree(tmp_path) == before
    assert inputs["destination"].exists() is (name == "read_reference")
    assert [number for number in month.values() if number in _said(error)] == []


@pytest.mark.parametrize("case", ["month", "elsewhere", "empty"])
def test_t4_the_stock_reader_gets_the_pairs_that_the_caller_handed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    inputs, month = _case(tmp_path)
    stock = read_december_stock(
        inputs["stock_folder"], month, input_record=inputs["input_record"]
    )
    handed = {
        "month": dict(month),
        "elsewhere": {"SYN-E-elsewhere": "SYN-REG-elsewhere"},
        "empty": {},
    }[case]
    copy = dict(handed)
    seen: list[tuple[Path, Any, Any]] = []

    def record(folder: Path, register_keys: Any, *, input_record: Any) -> Any:
        seen.append((folder, register_keys, input_record))
        return stock

    monkeypatch.setattr(reference, "read_december_stock", record)
    inputs["register_keys"] = handed
    codes = [_code(_call(name, inputs)) for name in FUNCTIONS]
    assert [
        (folder, pairs is handed, held is inputs["input_record"])
        for folder, pairs, held in seen
    ] == [(inputs["stock_folder"], True, True)] * len(FUNCTIONS)
    assert handed == copy
    assert codes == [PASSED] * len(FUNCTIONS)


def test_t5_a_rightful_build_writes_the_same_files_for_both_sets_of_pairs(
    tmp_path: Path,
) -> None:
    inputs, month = _case(tmp_path)
    employing = {
        e.establishment_id: month[e.establishment_id] for e in inputs["employers"]
    }
    assert 0 < len(employing) < len(month)
    written: list[dict[str, bytes | None]] = []
    for pairs in (employing, month, MappingProxyType(month)):
        inputs["register_keys"] = pairs
        inputs["destination"] = tmp_path / f"pay-{len(written)}"
        codes = [_code(_call(name, inputs)) for name in FUNCTIONS]
        assert codes == [PASSED] * len(FUNCTIONS)
        written.append(_tree(inputs["destination"]))
    assert written[0] == written[1] == written[2]
    assert sorted(written[1]) == WRITTEN
    metadata = written[1]["pay_reference.json"]
    assert metadata is not None
    assert sorted(json.loads(metadata)["input_hashes"]) == INPUT_HASHES
    # A reference built under one set of pairs is read under the other.
    inputs["register_keys"] = employing
    assert _code(_call("read_reference", inputs)) == PASSED


def test_any_pairs_refuse_or_pass_exactly_as_the_stock_reader_does(
    tmp_path: Path,
) -> None:
    inputs, month = _case(tmp_path)
    inputs["register_keys"] = month
    assert _code(_raised(reference.build_reference, **inputs)) == PASSED
    rightful = _tree(inputs["destination"])
    places = st.sampled_from(sorted(month))
    edit = st.tuples(places, st.one_of(st.none(), st.just(ABSENT_NUMBER), places))
    serial, codes = itertools.count(), set[str]()

    @settings(deadline=None)
    @given(st.lists(edit, max_size=4))
    def check(edits: list[tuple[str, str | None]]) -> None:
        # An edit drops a pair, gives it a number that no company has, or
        # exchanges the numbers of two establishments.
        handed = dict(month)
        for place, other in edits:
            if other is None:
                handed.pop(place, None)
            elif other == ABSENT_NUMBER:
                handed[place] = other
            elif place in handed and other in handed:
                handed[place], handed[other] = handed[other], handed[place]
        expected = _code(
            _raised(
                read_december_stock,
                inputs["stock_folder"],
                handed,
                input_record=inputs["input_record"],
            )
        )
        codes.add(expected)
        drawn = {
            **inputs,
            "register_keys": handed,
            "destination": tmp_path / f"drawn-{next(serial)}",
        }
        assert _code(_call("build_reference", drawn)) == expected
        assert _tree(drawn["destination"]) == (rightful if expected == PASSED else {})

    check()
    assert PASSED in codes and len(codes) > 1
