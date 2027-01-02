"""Fixed clocks and ids for tests that search whole ledger and log text."""

import json
from collections.abc import Iterable, Mapping, Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

import pytest
from pytest import MonkeyPatch

import eii_product.ledger.local as ledger_local

# Time zone and six decimals, matching datetime.now(UTC).isoformat() in service.
# Digits chosen so the written text holds none of the invented point strings
# of the point-context and point-here privacy searches.
LEDGER_CLOCK = datetime(2026, 3, 17, 8, 9, 10, 111213, tzinfo=UTC)
SEARCHED_LOG_ID = UUID("aabbccdd-eeff-4abc-8def-aabbccddeeff")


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


def freeze_searched_log_ids(monkeypatch: MonkeyPatch) -> None:
    """Fix the refusal ids in answers and stdout; pytest restores each writer."""
    import eii_product.api.answers as answers
    import eii_product.api.playbooks as playbooks
    import eii_product.api.startup as startup

    for module in (playbooks, answers, startup):
        monkeypatch.setattr(module, "uuid4", lambda: SEARCHED_LOG_ID)


def prove_fixed_log_clock_and_id(
    logged_text: str, error: Mapping[str, Any], looked_for: Iterable[str]
) -> None:
    """Prove the searched refusal lines exist and their volatile fields are safe."""
    moment, identity = written_ledger_clock(), str(SEARCHED_LOG_ID)
    looked_for = tuple(looked_for)
    assert SEARCHED_LOG_ID.version == 4, "fixed log id must be a valid version-4 UUID"
    for field, fixed in (("clock", moment), ("id", identity)):
        held = [text for text in looked_for if text in fixed]
        assert not held, f"fixed log {field} holds a searched text: {held!r}"
    lines = logged_text.splitlines()
    assert lines, "searched refusal log has no line"
    for line in lines:
        row = json.loads(line)
        assert row.get("ts") == moment, "searched log time is not the fixed moment"
        assert row.get("error_id") == identity, "searched log id is not the fixed id"
    assert error["error_id"] == identity, "searched answer id is not the fixed id"


@pytest.fixture(scope="module", autouse=True)
def _fixed_clock_for_shared_ledger():
    """Earlier tests of this module write the ledger that a later search reads."""
    patch = pytest.MonkeyPatch()
    freeze_ledger_clock(patch)
    freeze_searched_log_clocks(patch)
    yield
    patch.undo()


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
