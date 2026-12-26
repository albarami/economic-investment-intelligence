"""Direct spell contracts for the S4-T03 survivor rows."""

from collections.abc import Callable
from dataclasses import replace

import pytest

from eii_custodian.linkage.refusals import LinkageRefusal
from eii_custodian.linkage.spells import (
    OpenMonth,
    TaggedSpell,
    _beats,
    _cluster,
    _end_key,
    _merged_end,
    _require_date,
    _require_month,
    month_spells,
    overlaps,
)


def _period_refusal(call: Callable[[], object]) -> None:
    with pytest.raises(LinkageRefusal) as caught:
        call()
    assert str(caught.value) == "PERIOD_SHAPE"


def test_overlap_edges() -> None:
    """Survivors 1-2: an open end and a shared last day overlap."""
    assert overlaps(None, "2026-02-01") is True
    assert overlaps("2026-01-31", "2026-01-31") is True


def test_empty_merged_end() -> None:
    """Survivor 3: the empty sequence has no end."""
    assert _merged_end(()) is None


def test_short_month() -> None:
    """Survivor 4: refuse before indexing the empty month."""
    _period_refusal(lambda: _require_month(""))


def test_week_date() -> None:
    """Survivor 5: ISO week dates are not calendar-date feed text."""
    _period_refusal(lambda: _require_date("2026-W01-1"))


def test_short_date() -> None:
    """Survivor 6: refuse before indexing an empty date."""
    _period_refusal(lambda: _require_date(""))


def test_cluster_with_equal_start_and_open_end() -> None:
    """Survivor 8: dated and absent ends have a total ordering."""
    dated = TaggedSpell("2026-01-01", "2026-01-20", "2026-01", "1111", "")
    opened = replace(dated, end=None)
    assert _cluster((opened, dated)) == [[dated, opened]]


def test_absent_end_key() -> None:
    """Survivors 9-10: retain the returned key, including its sentinel text."""
    assert _end_key(None) == (1, "")


def test_equal_row_does_not_beat_itself() -> None:
    """Survivor 14: the strict comparison reports no replacement on a tie."""
    row = TaggedSpell("2026-01-01", None, "2026-01", "1111", "")
    assert _beats(row, row) is False


def test_later_end_does_not_beat_earlier_end() -> None:
    """Survivor 15: earlier end wins when all previous tie fields agree."""
    row = TaggedSpell("2026-01-01", "2026-01-10", "2026-01", "1111", "")
    assert _beats(replace(row, end="2026-01-20"), row) is False


def test_outside_month_does_not_stop_later_month() -> None:
    """Survivor 16: one outside row then one open row gives one of each."""
    row = TaggedSpell("2026-02-01", None, "2026-01", "1111", "")
    # January is outside; February contains the sole open row; no overlap.
    assert month_spells((row, replace(row, month="2026-02"))) == (
        {"2026-02": OpenMonth("1111", "", 1, "2026-02-01", None)},
        0,
        1,
    )


def test_winner_uses_its_own_cluster_bounds_and_all_open_rows() -> None:
    """Survivors 18-19: two disjoint clusters share a month, not their bounds."""
    first = TaggedSpell("2026-01-01", "2026-01-10", "2026-01", "1111", "")
    last = replace(first, start="2026-01-20", end="2026-01-31")
    # Two open rows, zero overlaps/outside rows; the latest start wins.
    assert month_spells((first, last)) == (
        {"2026-01": OpenMonth("1111", "", 2, "2026-01-20", "2026-01-31")},
        0,
        0,
    )
