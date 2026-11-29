"""Batch draw matches the list path, including skipped kinds and receipt slots."""

from pathlib import Path

import pytest
from custodian.tests.test_production_adapters import context
from custodian.tests.test_source_completeness import entry

from eii_custodian.publicdata.assembly_reports import draw_tables
from eii_custodian.publicdata.draw import EligibleFigures, Figure, draw

_SHA_A = "ab" * 32
_SHA_B = "cd" * 32
_SOURCE_A = "publisher-a"
_SOURCE_B = "publisher-b"
_URL_A = "https://example.org/row-zero"
_URL_B = "https://example.org/row-one"
_URL_PLAIN = "http://example.org/row-one"
_INPUTS = (
    '[{"fetch_url": "https://example.org/row-zero", '
    '"sha256": "abababababababababababababababababababababababababababababababab", '
    '"source_id": "publisher-a"}]'
)
_FILTER_ROW_0 = (
    "snapshot=abababababababababababababababababababababababababababababababab"
    ";table=pub_invented;row=0;field=employees;inputs=" + _INPUTS
)
_FILTER_ROW_1 = (
    "snapshot=cdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcd"
    ";table=pub_invented;row=1;field=employees;inputs=" + _INPUTS
)
_SKIPPED = ("administrative_count", "hash", "key")
_SEEDS = tuple(range(50))
# One source key is read three times for the link fields, then once per row,
# then three times for each lineage signature. The second row is call 5.
_SECOND_ROW_CALL = 5


class _VaryingReceipts:
    """One source key whose receipt changes on the calls named by the test."""

    def __init__(
        self,
        key: str,
        stable: dict[str, str],
        second: dict[str, str],
        second_calls: frozenset[int],
    ) -> None:
        self._key = key
        self._stable = stable
        self._second = second
        self._second_calls = second_calls
        self.calls = 0

    def __getitem__(self, key: str) -> dict[str, str]:
        if key != self._key:
            raise KeyError(key)
        self.calls += 1
        if self.calls in self._second_calls:
            return self._second
        return self._stable

    def __contains__(self, key: object) -> bool:
        return key == self._key

    def __iter__(self):
        yield self._key

    def __len__(self) -> int:
        return 1


def _batch(rows: list[tuple[str, str, str]]) -> EligibleFigures:
    batch = EligibleFigures("pub_invented", "inputs=invented")
    slot = batch.add_receipt("invented-source", "https://example.org/source", _SHA_A)
    for figure_id, value, kind in rows:
        batch.add(figure_id, value, kind, slot)
    return batch


def _skipped_universe() -> tuple[EligibleFigures, list[Figure]]:
    rows = [
        (f"pub_invented:{index}:employees", str(index), "count") for index in range(24)
    ]
    rows.extend(
        (f"pub_invented:s{index}:employees", "1", kind)
        for index, kind in enumerate(_SKIPPED)
    )
    batch = _batch(rows)
    return batch, [batch.materialize(index) for index in range(len(batch))]


def _shared_universe(first: str, second: str) -> tuple[EligibleFigures, list[Figure]]:
    rows = [
        ("pub_invented:0:employees", "1", first),
        ("pub_invented:0:employees", "2", second),
    ]
    rows.extend(
        (f"pub_invented:{index}:employees", str(index), "count")
        for index in range(1, 20)
    )
    batch = _batch(rows)
    return batch, [batch.materialize(index) for index in range(len(batch))]


def _refusal(rows: EligibleFigures | list[Figure], log: Path) -> str | None:
    try:
        draw({"pub_invented": lambda: rows}, 17, log)
    except ValueError as error:
        return str(error)
    return None


def _receipt_table(
    tmp_path: Path, second_url: str, second_calls: frozenset[int], count: int
):
    state = context(tmp_path)
    source = entry("invented", url=_URL_A)
    stable = {"source_id": _SOURCE_A, "fetch_url": _URL_A, "sha256": _SHA_A}
    state.receipts[source.key] = stable
    state.table(
        "pub_invented",
        [{"employees": str(index + 1)} for index in range(count)],
        (source.key,),
    )
    state.record("frame", {"tables": {"pub_invented": state.tables["pub_invented"]}})
    second = {"source_id": _SOURCE_B, "fetch_url": second_url, "sha256": _SHA_B}
    mapping = _VaryingReceipts(source.key, stable, second, second_calls)
    state.receipts = mapping
    return state, mapping


def test_batch_and_list_agree_when_skipped_kinds_are_present(tmp_path: Path) -> None:
    batch, listed = _skipped_universe()
    assert set(_SKIPPED) <= set(batch.kinds)
    for seed in _SEEDS:
        from_list = draw(
            {"pub_invented": lambda: listed}, seed, tmp_path / f"list-{seed}.json"
        )
        from_batch = draw(
            {"pub_invented": lambda: batch}, seed, tmp_path / f"batch-{seed}.json"
        )
        assert [item.figure_id for item in from_list] == [
            item.figure_id for item in from_batch
        ]
        assert from_list == from_batch
        assert (tmp_path / f"list-{seed}.json").read_bytes() == (
            tmp_path / f"batch-{seed}.json"
        ).read_bytes()


def test_identity_shared_only_with_a_skipped_figure_is_kept(tmp_path: Path) -> None:
    batch, listed = _shared_universe("key", "count")
    assert _refusal(listed, tmp_path / "list.json") is None
    assert _refusal(batch, tmp_path / "batch.json") is None
    duplicated, duplicated_list = _shared_universe("count", "count")
    assert (
        _refusal(duplicated_list, tmp_path / "list-dup.json")
        == "figure_identity_duplicate"
    )
    assert (
        _refusal(duplicated, tmp_path / "batch-dup.json") == "figure_identity_duplicate"
    )


def test_changed_receipt_is_kept_on_its_own_row(tmp_path: Path) -> None:
    state, mapping = _receipt_table(tmp_path, _URL_B, frozenset({_SECOND_ROW_CALL}), 2)
    batch = draw_tables(state)["pub_invented"]()
    assert mapping.calls == 11
    figures = [batch[index] for index in range(len(batch))]
    assert figures[0].source_id == _SOURCE_A
    assert figures[0].url == _URL_A
    assert figures[0].filter == _FILTER_ROW_0
    assert figures[1].source_id == _SOURCE_B
    assert figures[1].url == _URL_B
    assert figures[1].filter == _FILTER_ROW_1
    assert len(batch.receipts) == 2


def test_changed_non_https_receipt_refuses(tmp_path: Path) -> None:
    state, _mapping = _receipt_table(
        tmp_path, _URL_PLAIN, frozenset({_SECOND_ROW_CALL}), 2
    )
    try:
        draw(draw_tables(state), 17, tmp_path / "log.json")
    except ValueError as error:
        assert str(error) == "figure_invalid"
    else:
        raise AssertionError("figure_invalid expected")


def test_repeated_receipt_uses_one_slot_for_many_rows(tmp_path: Path) -> None:
    # Rows are calls 4 through 9. Calls 6 to 9 repeat the second receipt.
    state, mapping = _receipt_table(tmp_path, _URL_B, frozenset({6, 7, 8, 9}), 6)
    batch = draw_tables(state)["pub_invented"]()
    assert mapping.calls == 15
    assert len(batch) == 6
    assert batch[0].source_id == _SOURCE_A
    assert batch[0].url == _URL_A
    assert batch[5].source_id == _SOURCE_B
    assert batch[5].url == _URL_B
    assert len(batch.receipts) == 2


def test_equal_batches_compare_by_their_figures() -> None:
    left = _batch(
        [
            ("pub_invented:0:employees", "1", "count"),
            ("pub_invented:1:employees", "2", "count"),
        ]
    )
    right = _batch(
        [
            ("pub_invented:0:employees", "1", "count"),
            ("pub_invented:1:employees", "2", "count"),
        ]
    )
    assert left.__eq__(object()) is NotImplemented
    assert left == right
    right.values[0] = "9"
    assert left != right


def test_batch_equals_its_list_form_in_both_orders() -> None:
    batch = _batch(
        [
            ("pub_invented:0:employees", "1", "count"),
            ("pub_invented:1:employees", "2", "count"),
            ("pub_invented:2:employees", "3", "count"),
        ]
    )
    listed = [batch.materialize(index) for index in range(len(batch))]
    assert batch == listed
    assert listed == batch


def test_materialize_and_getitem_honor_sequence_bounds() -> None:
    batch = _batch(
        [
            ("pub_invented:0:employees", "1", "count"),
            ("pub_invented:1:employees", "2", "count"),
            ("pub_invented:2:employees", "3", "count"),
        ]
    )
    last = len(batch) - 1
    assert batch.materialize(0) == batch[0]
    assert batch.materialize(last) == batch[last]
    assert batch.materialize(-1) == batch[last]
    assert batch.materialize(-len(batch)) == batch[0]
    assert batch[0].figure_id == "pub_invented:0:employees"
    assert batch[-1].figure_id == "pub_invented:2:employees"
    assert list(batch[:2]) == [batch.materialize(0), batch.materialize(1)]
    with pytest.raises(IndexError) as past_end:
        batch.materialize(len(batch))
    assert past_end.value.args == (len(batch),)
    with pytest.raises(IndexError) as below:
        batch.materialize(-len(batch) - 1)
    assert below.value.args == (-1,)
    with pytest.raises(IndexError) as item_past_end:
        batch[len(batch)]
    assert item_past_end.value.args == (len(batch),)
    with pytest.raises(IndexError) as item_below:
        batch[-len(batch) - 1]
    assert item_below.value.args == (-1,)
