"""Batch and list draws agree when a skipped figure shares an accepted identity."""

from __future__ import annotations

import tempfile
from dataclasses import dataclass
from pathlib import Path

from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.draw import EligibleFigures, Figure, draw

_ACCEPTED_KINDS = ("count", "money", "ratio", "number")
_SKIPPED_KINDS = ("administrative_count", "hash", "key")
_TABLE_NAMES = ("a", "b", "c")
_MIN_TABLES = 1
_MAX_TABLES = 3
_REVIEW_MINIMUM = 20
_SHARED_ACCEPTED = 1
_MIXED_ACCEPTED = len(_ACCEPTED_KINDS)
_ACCEPTED_BASE = _SHARED_ACCEPTED + _MIXED_ACCEPTED
_FEW_EXTRA_MAX = _REVIEW_MINIMUM - _ACCEPTED_BASE - 1
_ENOUGH_EXTRA_MIN = _REVIEW_MINIMUM - _ACCEPTED_BASE
_ENOUGH_EXTRA_SPAN = 15
_EXAMPLES = 300
_SEED_MAX = 10_000
_NAMED_SEED = 17
_SNAPSHOT_HEX_LENGTH = 64
_SNAPSHOT = "0" * _SNAPSHOT_HEX_LENGTH
_URL = "https://example.invalid/invented"
_SOURCE = "src_invented"
_INPUTS = "[]"
_SHARED_ID = "t:0:f"
_SHARED_ACCEPTED_VALUE = "5"
_SHARED_SKIPPED_VALUE = "7"

_DRAW_SHARED = settings(
    derandomize=True,
    max_examples=_EXAMPLES,
    deadline=None,
    database=None,
    print_blob=True,
)


@dataclass(frozen=True)
class _Universe:
    """One generated draw: tables, shared-identity layout, and the draw seed."""

    n_tables: int
    same_table: bool
    accepted_first: bool
    duplicate: bool
    few: bool
    accepted_kind: str
    shared_skip_kind: str
    skip_left: str
    skip_right: str
    extra: int
    seed: int


@dataclass(frozen=True)
class _Outcome:
    refused: bool
    refusal: str | None
    figures: tuple[Figure, ...]
    log: bytes


def _batch(table: str, rows: list[tuple[str, str, str]]) -> EligibleFigures:
    batch = EligibleFigures(table, _INPUTS)
    slot = batch.add_receipt(_SOURCE, _URL, _SNAPSHOT)
    for figure_id, value, kind in rows:
        batch.add(figure_id, value, kind, slot)
    return batch


def _list_reader(batch: EligibleFigures):
    figures = [batch.materialize(index) for index in range(len(batch))]

    def read() -> list[Figure]:
        return figures

    return read


def _batch_reader(batch: EligibleFigures):
    def read() -> EligibleFigures:
        return batch

    return read


def _run(tables: dict, seed: int, log: Path) -> _Outcome:
    try:
        figures = draw(tables, seed, log)
    except ValueError as error:
        return _Outcome(True, str(error), (), log.read_bytes())
    return _Outcome(False, None, tuple(figures), log.read_bytes())


def _pair(
    batches: dict[str, EligibleFigures], seed: int, root: Path
) -> tuple[_Outcome, _Outcome]:
    listed = {name: _list_reader(batch) for name, batch in batches.items()}
    batched = {name: _batch_reader(batch) for name, batch in batches.items()}
    with tempfile.TemporaryDirectory(dir=root) as directory:
        folder = Path(directory)
        return (
            _run(listed, seed, folder / "list.json"),
            _run(batched, seed, folder / "batch.json"),
        )


def _assert_same(left: _Outcome, right: _Outcome) -> None:
    assert left.refused == right.refused
    assert left.refusal == right.refusal
    assert left.figures == right.figures
    assert left.log == right.log


def _lead_others() -> list[tuple[str, str, str]]:
    return [
        (f"t:{index}:f", str(index), "count") for index in range(1, _REVIEW_MINIMUM)
    ]


def _assert_shared_accepted(figures: tuple[Figure, ...]) -> None:
    shared = [figure for figure in figures if figure.figure_id == _SHARED_ID]
    assert len(shared) == 1
    assert shared[0].kind == "count"
    assert shared[0].value == _SHARED_ACCEPTED_VALUE


def test_one_batch_accepted_before_skipped_matches_the_list(tmp_path: Path) -> None:
    """Accepted row, then the skipped row of the same identity, in one batch."""
    rows = [
        (_SHARED_ID, _SHARED_ACCEPTED_VALUE, "count"),
        (_SHARED_ID, _SHARED_SKIPPED_VALUE, "key"),
        *_lead_others(),
    ]
    left, right = _pair({"t": _batch("t", rows)}, _NAMED_SEED, tmp_path)
    _assert_same(left, right)
    _assert_shared_accepted(right.figures)


def test_accepted_table_before_skipped_table_matches_the_list(tmp_path: Path) -> None:
    """Accepted table sorts before the table that holds the skipped figure."""
    accepted = _batch(
        "t",
        [(_SHARED_ID, _SHARED_ACCEPTED_VALUE, "count"), *_lead_others()],
    )
    skipped = _batch("t", [(_SHARED_ID, _SHARED_SKIPPED_VALUE, "key")])
    left, right = _pair({"a": accepted, "b": skipped}, _NAMED_SEED, tmp_path)
    _assert_same(left, right)
    _assert_shared_accepted(right.figures)


@st.composite
def _universes(draw: st.DrawFn) -> _Universe:
    """One to three tables, every skipped kind, and both shared-identity orders."""
    n_tables = draw(st.integers(min_value=_MIN_TABLES, max_value=_MAX_TABLES))
    same_table = draw(st.booleans())
    if n_tables == 1:
        same_table = True
    few = draw(st.booleans())
    extra = draw(
        st.integers(min_value=0, max_value=_FEW_EXTRA_MAX)
        if few
        else st.integers(
            min_value=_ENOUGH_EXTRA_MIN,
            max_value=_ENOUGH_EXTRA_MIN + _ENOUGH_EXTRA_SPAN,
        )
    )
    return _Universe(
        n_tables=n_tables,
        same_table=same_table,
        accepted_first=draw(st.booleans()),
        duplicate=draw(st.booleans()),
        few=few,
        accepted_kind=draw(st.sampled_from(_ACCEPTED_KINDS)),
        shared_skip_kind=draw(st.sampled_from(_SKIPPED_KINDS)),
        skip_left=draw(st.sampled_from(_SKIPPED_KINDS)),
        skip_right=draw(st.sampled_from(_SKIPPED_KINDS)),
        extra=extra,
        seed=draw(st.integers(min_value=0, max_value=_SEED_MAX)),
    )


def _tables(universe: _Universe) -> dict[str, EligibleFigures]:
    names = _TABLE_NAMES[: universe.n_tables]
    rows: dict[str, list[tuple[str, str, str]]] = {name: [] for name in names}
    accepted = ("share:0:f", _SHARED_ACCEPTED_VALUE, universe.accepted_kind)
    skipped = ("share:0:f", _SHARED_SKIPPED_VALUE, universe.shared_skip_kind)
    if universe.same_table:
        pair = (accepted, skipped) if universe.accepted_first else (skipped, accepted)
        rows[names[0]].extend(pair)
    elif universe.accepted_first:
        rows[names[0]].append(accepted)
        rows[names[1]].append(skipped)
    else:
        rows[names[0]].append(skipped)
        rows[names[1]].append(accepted)
    rows[names[0]].append(("skip:0:f", "1", universe.skip_left))
    rows[names[0]].append(("skip:0:f", "2", universe.skip_right))
    for index, kind in enumerate(_SKIPPED_KINDS):
        rows[names[index % universe.n_tables]].append((f"sk:{index}:f", "3", kind))
    for index, kind in enumerate(_ACCEPTED_KINDS):
        rows[names[index % universe.n_tables]].append(
            (f"mix:{index}:f", str(10 + index), kind)
        )
    if universe.duplicate:
        rows[names[0]].append(("dup:0:f", "4", "count"))
        rows[names[-1]].append(("dup:0:f", "6", "money"))
    for index in range(universe.extra):
        rows[names[index % universe.n_tables]].append(
            (
                f"row:{index}:f",
                str(index),
                _ACCEPTED_KINDS[index % len(_ACCEPTED_KINDS)],
            )
        )
    return {name: _batch(name, rows[name]) for name in names}


@_DRAW_SHARED
@given(_universes())
def test_batch_path_matches_list_path_for_every_shared_identity(
    universe: _Universe,
) -> None:
    """List path is the oracle for identities, fields, logs and refusals."""
    with tempfile.TemporaryDirectory() as directory:
        left, right = _pair(_tables(universe), universe.seed, Path(directory))
        _assert_same(left, right)
