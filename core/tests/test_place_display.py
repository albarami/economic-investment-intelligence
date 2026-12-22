"""PUB-49 uses the stored unitless confidence and the governing check."""

from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given
from hypothesis import strategies as st

from eii_core.calc import scan_places as calc

_STATUSES = (None, "closed_or_moved", "duplicate", "not_found", "verified_open")
_LOW = Decimal("0.6999")


@given(st.sampled_from(_STATUSES), st.integers(0, 10000))
def test_absorbed_never_shown(status, units):
    assert not calc.place_is_shown(
        "absorbed", confidence=Decimal(units).scaleb(-4), status=status
    )


@pytest.mark.parametrize("status", _STATUSES)
@pytest.mark.parametrize("confidence", [_LOW, Decimal(1)])
def test_showcase_uses_only_status(status, confidence):
    assert calc.place_is_shown("showcase", confidence=confidence, status=status) is (
        status == "verified_open"
    )


def test_later_closure_supersedes_opening():
    opening = {"check_date": date(2026, 1, 1), "status": "verified_open"}
    closure = {"check_date": date(2026, 1, 2), "status": "closed_or_moved"}
    latest = calc.latest_verification([closure, opening])
    assert not calc.place_is_shown("showcase", confidence=1, status=latest["status"])


@pytest.mark.parametrize("status", _STATUSES)
def test_outside_boundary(status):
    assert not calc.place_is_shown("outside", confidence=_LOW, status=status)
    assert calc.place_is_shown("outside", confidence=calc.CONFIDENCE_MIN, status=status)
    assert calc.place_is_shown("outside", confidence=1, status=status)


def test_shared_threshold(monkeypatch):
    assert calc.CONFIDENCE_MIN.as_tuple() == (_LOW + Decimal("0.0001")).as_tuple()
    monkeypatch.setattr(calc, "CONFIDENCE_MIN", Decimal("0.8000"))
    assert not calc.confidence_passes(Decimal("0.7500"))
    assert not calc.place_is_shown("outside", confidence=Decimal("0.7500"))


def test_invalid_outside_confidence():
    with pytest.raises(ValueError, match=r"^confidence_invalid$"):
        calc.place_is_shown("outside", confidence=Decimal("1.2500"))


def test_missing_context():
    with pytest.raises(ValueError, match=r"^release_point_refused$"):
        calc.place_is_shown(confidence=1)


def test_null_context():
    with pytest.raises(ValueError, match=r"^release_point_refused$"):
        calc.place_is_shown(None, confidence=1)


def test_unknown_context():
    with pytest.raises(ValueError, match=r"^release_point_refused$"):
        calc.place_is_shown("outside_area", confidence=1)
