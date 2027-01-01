"""Wage writer boundaries on the existing invented world."""

from __future__ import annotations

import traceback
from collections.abc import Iterator
from dataclasses import replace
from decimal import Decimal, localcontext
from fractions import Fraction
from hashlib import sha256
from pathlib import Path
from weakref import ref

import pytest
from custodian.tests.work_place import work_place
from custodian.tests.worldgen import test_wage_feed as world
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.wages.months import MonthRecord


def _assert_t3_private(error: WorldRefusal, code: str, root: Path) -> None:
    assert error.__cause__ is None
    assert error.__context__ is None
    assert error.args == (code,)
    assert str(error) == code
    assert repr(error) == f"WorldRefusal({code!r})"
    assert not vars(error)
    printed = "".join(traceback.format_exception(error))
    for marker in (str(root), world.SEED, "SYN-", "3120.00", "3440.00", "bad-amount"):
        assert marker not in printed


def _assert_t4_unpublished(root: Path) -> None:
    assert not (root / "feed").exists()


def _refused(root: Path, code: str, **inputs) -> None:
    failure = None
    try:
        world.write(root, **inputs)
    except Exception as error:
        failure = error
    assert isinstance(failure, WorldRefusal), f"expected {code}"
    assert str(failure) == code
    _assert_t3_private(failure, code, root)
    _assert_t4_unpublished(root)


@pytest.mark.parametrize("reverse", [False, True])
@pytest.mark.parametrize(
    "alias", [world.EMP_A.lower(), " " + world.EMP_A], ids=["case", "space"]
)
def test_t2_employer_spelling(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, reverse: bool, alias: str
) -> None:
    other, first, second = world.hand_records()
    pair = (first, replace(second, establishment_id=alias))
    # Even the unrelated employer must not get a file for the refused month.
    rows = (other, *(reversed(pair) if reverse else pair))
    months = world.one_month(rows, world.MARCH)

    def stays(*_args: object, **_more: object) -> None:
        raise OSError("invented fault")

    # A refusal takes its tables away; here they stay, so that they can be read.
    with monkeypatch.context() as held:
        held.setattr("os.unlink", stays)
        _refused(tmp_path, "WAGE_FEED_EMPLOYER_SPELLING", months=months)
    for name in world.TABLES:
        assert world.table(tmp_path / "scratch", name) == []

    # A single spelling, including the lower-case one, is written as supplied.
    same = (replace(first, establishment_id=alias), pair[1])
    root = tmp_path / "control"
    result = world.write(root, world.one_month(same, world.MARCH))
    assert result.report.verdict == "pass"
    (file,) = world.table(root / "feed", "salary_file")
    assert file["employer_establishment_id"] == alias


@pytest.mark.parametrize("seed", [None, 7, "", " \t\n"])
def test_t2_seed_before_any_folder(tmp_path: Path, seed: object) -> None:
    root = tmp_path / "new"
    _refused(root, "WAGE_FEED_SEED", seed=seed)
    assert not root.exists()


@pytest.mark.parametrize("month,rate", [(world.MARCH, 0), (world.DECEMBER, 1)])
def test_t2_net_including_late_december(tmp_path: Path, month: str, rate: int) -> None:
    good = world.hand_records()[-1]
    # Gross pay instead of net, with the nonzero deduction still present.
    bad = replace(good, salary_month=month, pay=replace(good.pay, net_salary="3440.00"))
    _refused(
        tmp_path,
        "PAY_IDENTITY",
        months=world.one_month((bad,), month),
        rate=Fraction(rate),
    )


def test_t2_net_is_independent_of_caller_precision(tmp_path: Path) -> None:
    row = world.hand_records()[-1]
    bad = replace(row, pay=replace(row.pay, net_salary="3100.00"))
    with localcontext() as context:
        context.prec = 2  # The rounded expression would agree with the wrong net.
        _refused(tmp_path, "PAY_IDENTITY", months=world.one_month((bad,), world.MARCH))


@settings(max_examples=12, deadline=None)
@given(
    month=st.sampled_from(world.WINDOW),
    cents=st.integers(min_value=1, max_value=10**9),
)
def test_t2_net_discrepancy(
    tmp_path_factory: pytest.TempPathFactory, month: str, cents: int
) -> None:
    row = world.small_month(month)[0]
    net = str(Decimal(row.pay.net_salary) + Decimal(world.cents_text(cents)))
    bad = replace(row, pay=replace(row.pay, net_salary=net))
    _refused(
        tmp_path_factory.mktemp("wage-net"),
        "PAY_IDENTITY",
        months=world.one_month((bad,), month),
    )


@pytest.mark.parametrize(
    "fault,value",
    [
        ("record", None),
        ("pay", None),
        ("net_salary", "bad-amount"),
        pytest.param("net_salary", (), id="malformed-amount-tuple"),
        ("basic_salary", "bad-amount"),
        ("extra_income", None),
        ("deductions", "bad-amount"),
        ("food_allowance", "bad-amount"),
        ("net_salary", "NaN"),
        ("food_allowance", "NaN"),
    ],
)
def test_t2_broken_row(tmp_path: Path, fault: str, value: object) -> None:
    row = world.hand_records()[-1]
    if fault == "record":
        bad = None
    elif fault == "pay":
        bad = replace(row, pay=None)
    else:
        bad = replace(row, pay=replace(row.pay, **{fault: value}))
    _refused(tmp_path, "WAGE_FEED_ROW", months=world.one_month((bad,), world.MARCH))


@pytest.mark.parametrize(
    "name,code", [("scratch", "WAGE_FEED_IO"), ("feed", "seal_hash")]
)
def test_t2_t3_t4_dangling_link(tmp_path: Path, name: str, code: str) -> None:
    link = tmp_path / name
    target = tmp_path / "missing"
    link.symlink_to(target, target_is_directory=True)
    _refused(tmp_path, code)
    assert link.is_symlink()
    assert not target.exists()


@pytest.mark.parametrize("method", ["mkdir", "write_text"])
def test_t2_t3_t4_disk_fault(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, method: str
) -> None:
    place = work_place(tmp_path)  # of the caller: it stands before the writer starts

    def fail(path: Path, *args, **kwargs) -> None:
        if path == place:
            return
        if method == "mkdir":
            raise PermissionError(13, world.EMP_A, str(path))
        raise OSError(28, f"{world.P_STAY} 3120.00", str(path))

    monkeypatch.setattr(Path, method, fail)
    _refused(tmp_path, "WAGE_FEED_IO")


def test_t3_t4_seal_read_failure(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    opened = Path.open

    def fail_after_copy(path: Path, *args: object, **kwargs: object) -> object:
        if path.parent == tmp_path / "feed":
            raise OSError(5, world.P_STAY, str(path))
        return opened(path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", fail_after_copy)
    _refused(tmp_path, "seal_hash")


def test_previous_month_released_before_next_request(tmp_path: Path) -> None:
    def months() -> Iterator[tuple[MonthRecord, ...]]:
        for month in world.WINDOW:
            rows = world.small_month(month)
            held = [ref(row) for row in rows]
            yield rows
            del rows
            assert all(item() is None for item in held)

    assert world.write(tmp_path, months()).report.verdict == "pass"


# Taken before the writer changed, with the first employer late at the middle rate.
COVERAGE = "6e7a5ba50ea1829803e0e3333fd3ebf7010249ccc6113745aed5737d8fbeeb66"
BASE = {
    Fraction(0): (
        "d1a731b1d4544f8243f04e0595177aa52c0185dc00121bf904da91cf31996003",
        "2100515a9e464a4b8683dd6722af32876163213f970c2de17a2efb4d49d70dc4",
        "4f3950a785cc88efd8268a9649627595033182a21384b2234c91775eaf2e9217",
    ),
    Fraction(1, 2): (
        "c1d731655aa132d4035ea42b64abd9b9a44b4fb8aa9f88b301e54485112e216e",
        "7089e05faba5b0f40368c91a7d263c4e17a1d1ea3701e07158aa43c44ed0c0ae",
        "9f327f15fb0a90339b6b283144dc2957eb4308e611b7f64fd881ab93cfb2667b",
    ),
    Fraction(1): (
        "f82de978a9eead5a89b36d7ff8b06defd7fcd11fdfcaab90635435efd72ebd34",
        "0522f0b9cb6182394b7ff2ac2dcc08cfb1f5ff755b11c670a943c1a988ada24f",
        "d1e707dc6b5b5085ee6da5fe00b6dec67d89d41e8e42b5e3b8966f931c62a3d1",
    ),
}


def test_t5_four_files_at_three_rates(tmp_path: Path) -> None:
    for index, (rate, expected) in enumerate(BASE.items()):
        root = tmp_path / str(index)
        result = world.write(root, rate=rate, seed=" SYN-wage-edges-0 ")
        assert result.report.verdict == "pass"
        assert tuple(result.files) == world.WINDOW
        paths = sorted((root / "feed").iterdir())
        assert [path.name for path in paths] == [
            "coverage.json",
            "feed_manifest.json",
            "salary_file.csv",
            "salary_record.csv",
        ]
        actual = tuple(sha256(path.read_bytes()).hexdigest() for path in paths)
        assert actual == (COVERAGE, *expected)
