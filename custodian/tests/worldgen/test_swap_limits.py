"""S4-T14, S4-T15. Swap doors close unwritable cells and foreign names."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import employment_swap_fixture as employment
import pytest
import residence_swap_fixture as residence
import wage_swap_fixture as wage

from eii_custodian.conformance.schema_check import header_names, load_schema
from eii_custodian.linkage.refusals import LinkageRefusal
from eii_custodian.worldgen.adapters.employment_swap import inject_employment_swap
from eii_custodian.worldgen.adapters.residence_swap import (
    SwapRefusal,
    inject_residence_swap,
)
from eii_custodian.worldgen.adapters.wage_swap import RawWageFixture, inject_wage_swap

from .test_residence_swap_address import _request as address_request
from .test_swap_no_trace import SWAPS, _closed, _tree

SURROGATE = "\ud800"
CELL = f"invented-{SURROGATE}-cell"


def _no_cell(error: BaseException) -> None:
    shown = "".join(
        (
            str(error),
            repr(error),
            repr(error.args),
            repr(error.__cause__),
            repr(error.__context__),
        )
    )
    assert SURROGATE not in shown
    assert CELL not in shown
    assert error.__cause__ is None
    assert error.__context__ is None


def _plant_cell(row: dict[str, str | None], field: str) -> dict[str, str | None]:
    planted = dict(row)
    planted[field] = CELL
    return planted


def _fields(contract: str, table: str) -> tuple[str, str, str]:
    names = header_names(load_schema(contract, table))
    return names[0], names[len(names) // 2], names[-1]


@pytest.mark.parametrize("which", ("first", "middle", "last"))
def test_t3_employment_surrogate_is_closed(tmp_path: Path, which: str) -> None:
    request = employment.base_request(tmp_path)
    first, middle, last = _fields("employment.v1", "employment_spell")
    field = {"first": first, "middle": middle, "last": last}[which]
    rows = tuple(_plant_cell(dict(row), field) for row in request.raw_rows)
    before = _tree(tmp_path)
    with _closed(SwapRefusal, "RAW_FIELD_REJECTED") as caught:
        inject_employment_swap(replace(request, raw_rows=rows))
    _no_cell(caught.value)
    assert _tree(tmp_path) == before


@pytest.mark.parametrize("table", ("salary_files", "salary_records"))
@pytest.mark.parametrize("which", ("first", "middle", "last"))
def test_t3_wage_surrogate_is_closed(tmp_path: Path, table: str, which: str) -> None:
    request = wage.base_request(tmp_path)
    schema_table = "salary_file" if table == "salary_files" else "salary_record"
    first, middle, last = _fields("wages.v1", schema_table)
    field = {"first": first, "middle": middle, "last": last}[which]
    raw = request.raw
    if table == "salary_files":
        planted = RawWageFixture(
            tuple(_plant_cell(dict(row), field) for row in raw.salary_files),
            raw.salary_records,
        )
    else:
        planted = RawWageFixture(
            raw.salary_files,
            tuple(_plant_cell(dict(row), field) for row in raw.salary_records),
        )
    before = _tree(tmp_path)
    with _closed(SwapRefusal, "RAW_FIELD_REJECTED") as caught:
        inject_wage_swap(replace(request, raw=planted))
    _no_cell(caught.value)
    assert _tree(tmp_path) == before


@pytest.mark.parametrize("form", ("cell", "address"))
@pytest.mark.parametrize("place", (0, -1))
def test_t3_residence_person_with_a_surrogate_is_closed(
    tmp_path: Path, form: str, place: int
) -> None:
    """The guard of the identifiers comes first and has a word of its own."""
    make = residence.base_request if form == "cell" else address_request
    request = make(tmp_path)
    rows = list(request.raw_rows)
    rows[place] = replace(rows[place], person_id=CELL)
    before = _tree(tmp_path)
    with _closed(SwapRefusal, "REALISTIC_PERSON") as caught:
        inject_residence_swap(replace(request, raw_rows=tuple(rows)))
    _no_cell(caught.value)
    assert _tree(tmp_path) == before


def test_t3_residence_date_and_address_surrogates(tmp_path: Path) -> None:
    """A date is refused; a part of an address is only looked up, never written."""
    request = residence.base_request(tmp_path)
    first, *rest = request.raw_rows
    before = _tree(tmp_path)
    with _closed(SwapRefusal, "RAW_FIELD_REJECTED") as caught:
        inject_residence_swap(
            replace(request, raw_rows=(replace(first, as_of_date=CELL), *rest))
        )
    _no_cell(caught.value)
    assert _tree(tmp_path) == before
    inject_residence_swap(
        replace(request, raw_rows=(replace(first, raw_address_text=CELL), *rest))
    )
    written = b"".join(p.read_bytes() for p in tmp_path.rglob("*") if p.is_file())
    assert b"invented-" + b"\\ud800" not in written and b"\xed\xa0\x80" not in written


@pytest.mark.parametrize("name", tuple(SWAPS))
@pytest.mark.parametrize("where", ("swap/other", "swap/bundle/other"))
@pytest.mark.parametrize("kind", ("file", "folder"))
def test_t4_foreign_name_stays(
    tmp_path: Path, name: str, where: str, kind: str
) -> None:
    make, inject = SWAPS[name]
    request = make(tmp_path)
    path = tmp_path / where
    path.parent.mkdir(parents=True, exist_ok=True)
    if kind == "file":
        path.write_bytes(b"invented-foreign")
        kept = path.read_bytes()
    else:
        path.mkdir()
        (path / "held").write_bytes(b"invented-foreign")
        kept = (path / "held").read_bytes()
    before = _tree(tmp_path)
    with _closed(LinkageRefusal, "OUTPUT_NOT_EMPTY"):
        inject(request)
    assert _tree(tmp_path) == before
    if kind == "file":
        assert path.read_bytes() == kept
    else:
        assert (path / "held").read_bytes() == kept


@pytest.mark.parametrize("name", tuple(SWAPS))
@pytest.mark.parametrize("target", ("filled", "empty", "gone"))
def test_t4_a_link_in_the_place_of_the_feed_is_not_followed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, name: str, target: str
) -> None:
    make, inject = SWAPS[name]
    request = make(tmp_path)
    theirs = tmp_path / "theirs"
    if target != "gone":
        theirs.mkdir()
    if target == "filled":
        (theirs / "held").write_bytes(b"invented-foreign")
    (tmp_path / "swap").mkdir(exist_ok=True)
    bundle = tmp_path / "swap" / "bundle"
    bundle.symlink_to(theirs)
    looked: list[Path] = []
    real = Path.iterdir

    def seen(folder: Path) -> object:
        looked.append(folder)
        return real(folder)

    before = _tree(tmp_path)
    with monkeypatch.context() as patch, _closed(LinkageRefusal, "OUTPUT_NOT_EMPTY"):
        patch.setattr(Path, "iterdir", seen)
        inject(request)
    assert bundle not in looked and theirs not in looked
    assert bundle.is_symlink() and bundle.readlink() == theirs
    assert _tree(tmp_path) == before


def test_ill_formed_wage_swap_names_dat08(tmp_path: Path) -> None:
    request = wage.change_row(
        wage.base_request(tmp_path), "salary_records", net_salary="invented-amount"
    )
    before = _tree(tmp_path)
    with _closed(SwapRefusal, "FEED_REFUSED") as caught:
        inject_wage_swap(request)
    assert "DAT-08" in caught.value.rule_ids
    assert _tree(tmp_path) == before
