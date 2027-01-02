"""Fixed ledger clock for tests that search ledger text for a chosen point."""

from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any

from pytest import MonkeyPatch

import eii_product.ledger.local as ledger_local

# Time zone and six decimals, matching datetime.now(UTC).isoformat() in service.
# Digits chosen so the written text holds none of the invented point strings
# of the point-context and point-here privacy searches.
LEDGER_CLOCK = datetime(2026, 3, 17, 8, 9, 10, 111213, tzinfo=UTC)


class _FixedDateTime(datetime):
    """datetime stand-in whose now() is LEDGER_CLOCK."""

    @classmethod
    def now(cls, tz: Any = None) -> datetime:
        if tz is None:
            return LEDGER_CLOCK.replace(tzinfo=None)
        return LEDGER_CLOCK.astimezone(tz)


def written_ledger_clock() -> str:
    """The occurred_at text that tool_entry writes under the fixed clock."""
    return LEDGER_CLOCK.isoformat()


def freeze_ledger_clock(monkeypatch: MonkeyPatch) -> str:
    """Replace only ledger.local.datetime so tool_entry writes the fixed moment.

    Args:
        monkeypatch: The pytest fixture that restores the module clock after the test.

    Returns:
        The written occurred_at text of the fixed moment.
    """
    written = written_ledger_clock()
    if LEDGER_CLOCK.tzinfo is None or LEDGER_CLOCK.microsecond == 0:
        raise AssertionError(
            "fixed ledger clock must carry a time zone and six decimals"
        )
    monkeypatch.setattr(ledger_local, "datetime", _FixedDateTime)
    return written


def freeze_searched_log_clocks(monkeypatch: MonkeyPatch) -> None:
    """Set the log clocks whose ts enters the texts these tests search.

    playbooks, answers and startup write datetime.now(UTC).isoformat() into
    stdout. A live value can hold a short point such as 1.5. Session, limit
    and store clocks are left alone.
    """
    import eii_product.api.answers as answers
    import eii_product.api.playbooks as playbooks
    import eii_product.api.startup as startup

    monkeypatch.setattr(playbooks, "datetime", _FixedDateTime)
    monkeypatch.setattr(answers, "datetime", _FixedDateTime)
    monkeypatch.setattr(startup, "datetime", _FixedDateTime)


def prove_fixed_ledger_clock(
    entries: Sequence[Mapping[str, Any]], looked_for: Iterable[str]
) -> None:
    """Fail unless searched entries carry the fixed moment and it holds none of looked_for.

    Args:
        entries: The ledger rows whose text the caller is about to search.
        looked_for: The texts that search will look for, including the point numbers.
    """
    written = written_ledger_clock()
    held = [text for text in looked_for if text in written]
    if held:
        raise AssertionError(
            "fixed ledger clock text holds a searched text: "
            + ", ".join(repr(text) for text in held)
        )
    rows = list(entries)
    if not rows:
        raise AssertionError(
            "searched ledger entries are empty, so the fixed clock cannot be proved"
        )
    for row in rows:
        occurred = row.get("occurred_at")
        if occurred != written:
            raise AssertionError(
                "searched ledger entry does not carry the fixed moment "
                + written
                + "; found "
                + repr(occurred)
            )
