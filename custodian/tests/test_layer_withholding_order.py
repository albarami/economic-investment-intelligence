"""No-digit reviewed characters add neither a withholding event nor a quarantine."""

from __future__ import annotations

from custodian.tests.test_layer_quarantine import QUARANTINE_KEYS, _with_value
from custodian.tests.test_layer_withholding import invented_layers

from eii_custodian.release.layer_withholding import _by_name, _events


def test_no_digit_reviewed_characters_add_no_event_and_no_quarantine():
    clean_events, clean_quarantine = _events(_by_name(invented_layers()))
    assert clean_quarantine == {key: 0 for key in QUARANTINE_KEYS}

    fsq_tables = _with_value(
        invented_layers(), "pub_place_fsq", "name", "SYN Place\u200f"
    )
    fsq_events, fsq_quarantine = _events(_by_name(fsq_tables))
    assert fsq_quarantine == clean_quarantine
    assert fsq_events == clean_events

    fdi_tables = _with_value(
        invented_layers(), "fdi_projects", "description", "SYN Desc\u00ad"
    )
    fdi_events, fdi_quarantine = _events(_by_name(fdi_tables))
    assert fdi_quarantine == clean_quarantine
    assert fdi_events == clean_events
