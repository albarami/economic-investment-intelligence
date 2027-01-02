"""Fix-pass guards. Each test names one ruling and fails until that guard holds."""

from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import MANIFEST, ages

from eii_custodian.mobility.inputs import fold_age, load_events, load_split_rule
from eii_custodian.mobility.models import AgeCount, MobilityRefusal


def test_five_year_ages_sum_into_the_contract_band() -> None:
    """15-19 and 20-24 lie wholly inside 15-24. A crossed label is not an interval."""
    folded = fold_age(
        (
            AgeCount("15-19", Decimal("10")),
            AgeCount("20-24", Decimal("30")),
        )
    )
    assert folded["muni-north"]["15-24"] == Decimal("40")
    assert folded["muni-north"]["other"] == Decimal("0")
    with pytest.raises(MobilityRefusal, match="unknown_age_category"):
        fold_age((AgeCount("15-24|male", Decimal("1")),))


def test_event_entry_rejects_a_place_key(tmp_path: Path) -> None:
    """Allowed entry keys are base_day_type and cells. Anything else is a venue attribute."""
    path = tmp_path / "events.json"
    path.write_text(
        '{"national_day": {"base_day_type": "friday", "cells": [], "place_key": "x"},'
        ' "match_day": {"base_day_type": "weekday", "cells": []},'
        ' "ramadan_day": {"base_day_type": "weekday", "cells": []}}',
        encoding="utf-8",
    )
    with pytest.raises(MobilityRefusal, match="venue_attribute"):
        load_events(path)


def test_manifest_guard_reads_a_quoted_key(tmp_path: Path) -> None:
    """A quoted slice-S1 key is still that key."""
    path = tmp_path / "manifest.yaml"
    path.write_text(
        MANIFEST.read_text(encoding="utf-8")
        + '\n"emp.municipal_share_census_weight": 3\n',
        encoding="utf-8",
    )
    with pytest.raises(MobilityRefusal, match="s1_value_written"):
        load_split_rule(path)


def test_manifest_guard_accepts_the_ruled_name_distance() -> None:
    assert load_split_rule(MANIFEST) == "simulated_people"


def test_under_fifteen_is_other_and_the_fixture_ages_still_fold() -> None:
    """Groups wholly under 15 join other. The fixture's own bands stay put."""
    folded = fold_age(ages())
    assert folded["muni-north"]["other"] == Decimal("20")
    assert folded["muni-north"]["15-24"] == Decimal("20")
