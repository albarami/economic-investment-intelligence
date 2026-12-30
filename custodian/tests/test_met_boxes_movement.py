"""Regression proofs for ticked movement boxes, on invented inputs only."""

from __future__ import annotations

import pytest
from custodian.tests.test_mobility_visitors import _link, _visit_row

from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.mobility.visitors import project_venue_visits
from eii_custodian.publicdata.additions.common import FamilyParse


def test_projection_requires_the_exact_reviewed_venue_key() -> None:
    row = {
        **_visit_row("syn_hall", "2031-01", "museum_or_exhibition", "visitors", 4),
        "venue_key": "SYN_HALL",
    }
    parsed = FamilyParse("pub_venue_visits", (row,), (), "2031-01", "2031-01", ())
    with pytest.raises(MobilityRefusal) as refused:
        project_venue_visits(parsed, (_link("syn_hall"),))
    assert refused.value.reason == "unmapped_venue_name"
