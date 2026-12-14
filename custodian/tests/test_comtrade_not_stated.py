"""PO-S2-80: an unstated reset rule and quota scope activate held-only assembly.

Invented policies and readings only. Decision 0155 item 4 forbids activating a
reset rule or a quota scope as a value the publisher does not state, so each
field may instead carry the typed value ``not_stated`` with the cited reading
that found it absent. That value admits assembly from held answers only: it
never plans a live fetch, never opens a budget window and never derives a quota.
"""

from __future__ import annotations

from dataclasses import replace
from hashlib import sha256
from pathlib import Path

import pytest
from custodian.tests.fixtures.comtrade.invented import (
    invented_entry,
    invented_policy,
    policy_document,
)

from eii_custodian.publicdata.comtrade.fetch import _slot, fetch_source
from eii_custodian.publicdata.comtrade.policy import (
    NOT_STATED,
    NOT_STATED_BASIS,
    Policy,
    PolicyError,
    StatedAbsence,
    activation_check,
    held_activation_check,
    parse_policy,
    period_ends,
    policy_sha256,
)
from eii_custodian.publicdata.comtrade.state import (
    StateError,
    fresh,
    load_or_new,
    roll_budget,
)
from eii_custodian.publicdata.fetch.transport import (
    AttemptResult,
    PreparedRequest,
    SlotSecrets,
)

READING_KEY = "invented_budget_reading"
READING_SHA = sha256(b"invented-budget-reading").hexdigest()
OTHER_SHA = sha256(b"invented-other-reading").hexdigest()
FIELDS = ("reset_rule", "quota_scope")


def _absent(key: str = READING_KEY, digest: str = READING_SHA) -> dict[str, str]:
    return {"basis": NOT_STATED_BASIS, "reading_key": key, "reading_sha256": digest}


def _held(**overrides: object) -> Policy:
    base: dict[str, object] = {"reset_rule": _absent(), "quota_scope": _absent()}
    base.update(overrides)
    return invented_policy(**base)


def _check(policy: Policy, *, held: bool) -> str | None:
    first, last = period_ends(policy.periods)
    check = held_activation_check if held else activation_check
    return check(
        policy,
        row_count_min=policy.count_bounds.minimum,
        row_count_max=policy.count_bounds.maximum,
        period_first=first,
        period_last=last,
        licence_basis="provider_terms",
        decision_record="",
    )


def _clock() -> str:
    return "2026-11-16T08:00:00Z"


def _sleep(_seconds: float) -> None:
    return None


def test_not_stated_parses_with_its_cited_reading_and_binds_the_hash() -> None:
    policy = _held()
    assert policy.reset_rule == NOT_STATED
    assert policy.quota_scope == NOT_STATED
    assert policy.reset_rule_reading == StatedAbsence(READING_KEY, READING_SHA)
    assert policy.quota_scope_reading == StatedAbsence(READING_KEY, READING_SHA)
    moved = _held(reset_rule=_absent(digest=OTHER_SHA))
    assert policy_sha256(moved) != policy_sha256(policy)
    renamed = _held(quota_scope=_absent(key="invented_other_reading"))
    assert policy_sha256(renamed) != policy_sha256(policy)
    stated = invented_policy()
    assert stated.reset_rule_reading is None
    assert stated.quota_scope_reading is None


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize(
    "value",
    [
        NOT_STATED,
        NOT_STATED_BASIS,
        {"basis": NOT_STATED_BASIS},
        {"basis": NOT_STATED_BASIS, "reading_key": READING_KEY},
        {"basis": NOT_STATED_BASIS, "reading_sha256": READING_SHA},
        {"basis": NOT_STATED_BASIS, "reading_key": "", "reading_sha256": READING_SHA},
    ],
)
def test_plant_one_not_stated_without_a_reading_is_refused(
    field: str, value: object
) -> None:
    """Plant 1: an absence is never activated without the reading that found it."""
    with pytest.raises(PolicyError) as raised:
        parse_policy(policy_document(**{**_both_absent(), field: value}))
    assert raised.value.detail == "not_stated_reading_missing"


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize(
    "value",
    [
        _absent(digest="not-a-hash"),
        _absent(key="Invented Key"),
        {
            "basis": "other_basis",
            "reading_key": READING_KEY,
            "reading_sha256": READING_SHA,
        },
    ],
)
def test_plant_one_a_malformed_reading_is_refused(field: str, value: object) -> None:
    with pytest.raises(PolicyError) as raised:
        parse_policy(policy_document(**{**_both_absent(), field: value}))
    assert raised.value.detail == "not_stated_reading"


@pytest.mark.parametrize("field", FIELDS)
def test_plant_one_a_built_policy_cannot_drop_its_reading(field: str) -> None:
    with pytest.raises(PolicyError) as raised:
        replace(_held(), **{f"{field}_reading": None})
    assert raised.value.detail == "not_stated_reading_missing"
    with pytest.raises(PolicyError) as stray:
        replace(
            invented_policy(),
            **{f"{field}_reading": StatedAbsence(READING_KEY, READING_SHA)},
        )
    assert stray.value.detail == "not_stated_reading_stray"


def test_plant_two_not_stated_refuses_every_live_fetch_plan(tmp_path: Path) -> None:
    """Plant 2: held-only activation never reaches a request, a lock or a ledger."""
    sent: list[str] = []

    def opener(request: PreparedRequest) -> AttemptResult:
        sent.append(request.url)
        raise AssertionError("no request may be prepared")

    policy = _held()
    assert _check(policy, held=False) == "held_only"
    assert _check(policy, held=True) is None
    for api_class in ("keyed", "public"):
        cache = tmp_path / api_class
        result = fetch_source(
            invented_entry(policy),
            cache,
            _clock,
            _sleep,
            opener,
            SlotSecrets("primary-marker", ""),
            api_class=api_class,
        )
        assert result.failure is not None
        assert result.failure.check == "held_only"
        assert not cache.exists()
    assert sent == []


def test_held_check_keeps_every_other_activation_refusal() -> None:
    assert _check(invented_policy(), held=True) is None
    assert _check(invented_policy(reset_rule="rolling_window"), held=True) == (
        "reset_rule"
    )
    assert _check(invented_policy(quota_scope="account"), held=True) == "quota_scope"
    assert _check(_held(schema_reviewed=False), held=True) == "schema_pending"
    policy = _held()
    first, last = period_ends(policy.periods)
    assert (
        held_activation_check(
            policy,
            row_count_min=policy.count_bounds.minimum + 1,
            row_count_max=policy.count_bounds.maximum,
            period_first=first,
            period_last=last,
            licence_basis="provider_terms",
            decision_record="",
        )
        == "count_bounds"
    )
    assert (
        held_activation_check(
            None,
            row_count_min=1,
            row_count_max=1,
            period_first=first,
            period_last=last,
            licence_basis="provider_terms",
            decision_record="",
        )
        == "metadata_unconfirmed"
    )


@pytest.mark.parametrize(
    ("reset", "quota"),
    [(_absent(), "keyed_slot"), ("calendar_day", _absent())],
)
def test_plant_three_stated_and_not_stated_are_never_combined(
    reset: object, quota: object
) -> None:
    """Plant 3: the budget combines both fields, so a half-stated pair is refused."""
    with pytest.raises(PolicyError) as raised:
        parse_policy(policy_document(reset_rule=reset, quota_scope=quota))
    assert raised.value.detail == "not_stated_mixed"


@pytest.mark.parametrize("field", FIELDS)
def test_plant_three_one_field_cannot_hold_a_value_and_an_absence(field: str) -> None:
    value = {
        **_absent(),
        "value": "calendar_day" if field == "reset_rule" else "keyed_slot",
    }
    with pytest.raises(PolicyError) as raised:
        parse_policy(policy_document(**{**_both_absent(), field: value}))
    assert raised.value.detail == "not_stated_mixed"


def test_plant_three_a_built_policy_cannot_mix_the_two() -> None:
    with pytest.raises(PolicyError) as raised:
        replace(_held(), quota_scope="keyed_slot", quota_scope_reading=None)
    assert raised.value.detail == "not_stated_mixed"


def test_plant_four_no_live_window_or_quota_comes_from_absence(tmp_path: Path) -> None:
    """Plant 4: the ledger and the slot chooser refuse an unstated rule or scope."""
    directory = tmp_path / "ledger"
    directory.mkdir()
    with pytest.raises(StateError) as fresh_window:
        load_or_new(
            directory,
            policy_sha256="a" * 64,
            selection_sha256="b" * 64,
            pending=("one",),
            today="2026-11-16",
            reset_rule=NOT_STATED,
        )
    assert fresh_window.value.check == "not_stated_window"
    assert list(directory.iterdir()) == []
    ledger = fresh("a" * 64, "b" * 64, ("one",), "2026-11-15")
    with pytest.raises(StateError) as rolled:
        roll_budget(ledger, "2026-11-16", NOT_STATED)
    assert rolled.value.check == "not_stated_window"
    policy = _held()
    for api_class in ("keyed", "public"):
        assert _slot(ledger, policy, api_class, None) == "fail:not_stated_quota"
        assert _slot(ledger, policy, api_class, "secondary") == (
            "fail:not_stated_quota"
        )
    assert _slot(ledger, invented_policy(), "keyed", None) == "primary"


def _both_absent() -> dict[str, object]:
    return {"reset_rule": _absent(), "quota_scope": _absent()}


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize(
    ("key", "digest", "detail"),
    [
        ("", READING_SHA, "not_stated_reading_missing"),
        (READING_KEY, "", "not_stated_reading_missing"),
        ("Invented Key", READING_SHA, "not_stated_reading"),
        (READING_KEY, "not-a-hash", "not_stated_reading"),
        ([], READING_SHA, "not_stated_reading"),
        (READING_KEY, {}, "not_stated_reading"),
    ],
)
def test_plant_one_a_built_citation_is_validated_like_a_parsed_one(
    field: str, key: object, digest: object, detail: str
) -> None:
    """Fix F1: a constructed citation passes the same key and hash validation."""
    with pytest.raises(PolicyError) as raised:
        replace(_held(), **{f"{field}_reading": StatedAbsence(key, digest)})  # type: ignore[arg-type]
    assert raised.value.detail == detail


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("member", ["reading_key", "reading_sha256"])
@pytest.mark.parametrize("value", [[], {}, ["x"], {"x": 1}, 7])
def test_plant_one_an_unhashable_or_typed_member_is_a_policy_error(
    field: str, member: str, value: object
) -> None:
    """Fix F2: lists and maps never reach set membership; they refuse cleanly."""
    with pytest.raises(PolicyError) as raised:
        parse_policy(
            policy_document(**{**_both_absent(), field: {**_absent(), member: value}})
        )
    assert raised.value.detail == "not_stated_reading"


@pytest.mark.parametrize("field", FIELDS)
@pytest.mark.parametrize("value", [None, 7, [], ["calendar_day"], True])
def test_a_field_that_is_neither_text_nor_a_map_refuses_by_name(
    field: str, value: object
) -> None:
    """Fix F3: the field-name refusal is pinned for both fields."""
    with pytest.raises(PolicyError) as raised:
        parse_policy(policy_document(**{**_both_absent(), field: value}))
    assert raised.value.detail == field
