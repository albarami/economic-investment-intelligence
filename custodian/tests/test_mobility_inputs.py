"""Refusals for anchors, gates, plants and shares."""

from dataclasses import replace

import pytest
from custodian.tests.mobility_fixtures import chain

from eii_custodian.mobility.inputs import admit_anchor, admit_plants
from eii_custodian.mobility.models import MobilityRefusal, PlantedRecord, SourceChain


def test_anchors_admit_only_the_population_role() -> None:
    good = chain()
    admit_anchor("mob.split_anchor.population_age_sex", good)
    with pytest.raises(MobilityRefusal, match="arrivals_not_a_stock"):
        admit_anchor("mob.split_anchor.visitor_arrivals", good)
    with pytest.raises(MobilityRefusal, match="non_anchor_sex_split"):
        admit_anchor("other_sex_table", good)
    with pytest.raises(MobilityRefusal, match="missing_basis"):
        admit_anchor(
            "mob.split_anchor.population_age_sex",
            SourceChain(
                "Fixture Publisher",
                "invented-age-sex",
                "fixture",
                "2026-01-15",
                "",
                "",
                b"",
            ),
        )
    with pytest.raises(MobilityRefusal, match="lineage_altered"):
        admit_anchor(
            "mob.split_anchor.population_age_sex",
            replace(good, sha256="0" * 64),
        )
    with pytest.raises(MobilityRefusal, match="non_anchor_sex_split"):
        admit_anchor(
            "mob.split_anchor.population_age_sex",
            replace(good, source_id="labour_force_by_sex"),
        )


def test_admit_plants_rejects_an_unknown_kind() -> None:
    with pytest.raises(MobilityRefusal, match="unknown_enum"):
        admit_plants((PlantedRecord("rent"),))
    admit_plants((PlantedRecord("record", "other"),))
