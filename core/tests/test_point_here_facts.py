"""The Facts of the listed places at a pressed spot: two more closed point forms."""

import pytest
from core.tests.test_point_fact_metrics import AREA, RELEASE, count_row, distance_row
from pydantic import ValidationError

from eii_core.facts import METRIC_KEYS, Fact, fact_id

PLACE_LINEAGES = ("lin_pub_place", "lin_pub_place_fsq")
NEW_KEYS = {
    "place_straight_distance",
    "places_in_reach",
    "parcel_date",
    "census_residents",
    "municipality_residents",
    "municipality_licences_active",
    "municipality_permit_documents",
}


def pin(mode):
    return {"kind": "area_shape", "area_id": AREA.replace("/distance/", f"/{mode}/")}


def admitted(row):
    try:
        return Fact.model_validate(row)
    except ValidationError as error:
        pytest.fail("refused: " + str(error.errors()[0]["msg"]))


def test_the_metric_keys_of_the_spot_are_in_the_closed_list():
    assert NEW_KEYS <= METRIC_KEYS


@pytest.mark.parametrize("lineage", PLACE_LINEAGES)
@pytest.mark.parametrize("mode", ["distance", "walk", "drive"])
def test_place_distance_and_count_are_admitted_on_the_pin(lineage, mode):
    distance = admitted(distance_row(lineage_ref=lineage, geography=pin(mode)))
    count = admitted(count_row(lineage_ref=lineage, geography=pin(mode)))
    assert (distance.unit, count.unit) == ("metres", "count")


def test_place_fact_identity_holds_the_feature_and_its_table():
    if not NEW_KEYS <= METRIC_KEYS:
        pytest.fail("the metric keys of the spot are not in the closed list")
    ids = {
        fact_id(
            release_id=RELEASE,
            metric_key="place_straight_distance",
            geography=pin("distance"),
            period="period_not_published",
            qualifiers={"feature_key": key, "source_table": table},
        )
        for key in ("INVENTED-shop-a", "INVENTED-shop-b")
        for table in ("pub_place", "pub_place_fsq")
    }
    assert len(ids) == 4


@pytest.mark.parametrize(
    "change",
    [
        {"lineage_ref": "lin_pub_parcel"},
        {"lineage_ref": "lin_pub_place_other"},
        {"caveat_keys": ["your_inputs", "calculated"]},
        {"input_classes": ["public"], "evidence_status": "observed"},
        {"unit": "count"},
        {"geography": {"kind": "area_shape", "area_id": AREA.replace("0.515", "x")}},
    ],
)
def test_place_distance_keeps_every_other_refusal(change):
    row = distance_row(**{"lineage_ref": "lin_pub_place", **change})
    with pytest.raises(ValidationError, match="geography_invalid"):
        Fact.model_validate(row)


@pytest.mark.parametrize(
    "change",
    [
        {"lineage_ref": "lin_pub_zoning"},
        {"caveat_keys": ["calculated", "grid_cells_summed"], "unit": "metres"},
        {"evidence_status": "inferred"},
        {"caveat_keys": ["your_inputs"]},
    ],
)
def test_place_count_keeps_every_other_refusal(change):
    row = count_row(**{"lineage_ref": "lin_pub_place_fsq", **change})
    with pytest.raises(ValidationError, match="geography_invalid"):
        Fact.model_validate(row)


@pytest.mark.parametrize("mode", ["walk", "drive"])
def test_the_count_of_centres_stays_refused_on_a_routed_pin(mode):
    """The new form is of the place tables alone: the health table gains nothing."""
    with pytest.raises(ValidationError, match="geography_invalid"):
        Fact.model_validate(count_row(geography=pin(mode)))
    with pytest.raises(ValidationError, match="geography_invalid"):
        Fact.model_validate(count_row(lineage_ref="lin_pub_rail_plan"))
