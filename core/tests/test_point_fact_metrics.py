"""Point-read facts: three closed metrics and the qualifier of a feature."""

from hashlib import sha256

import pytest

RELEASE = sha256(b"SYN-release").hexdigest()
AREA = f"ma1/{RELEASE[:16]}/distance/500/none/0.515625/0.140625"


def distance_row(**changes):
    row = dict(
        fact_id="f_" + "a" * 32,
        value=111,
        unit="metres",
        period="period_not_published",
        geography={"kind": "area_shape", "area_id": AREA},
        provenance="public",
        input_classes=["public", "user_input"],
        evidence_status="inferred",
        reliability="not_applicable",
        coverage_keys=[],
        caveat_keys=["your_inputs"],
        label_en="Straight-line distance",
        label_ar="المسافة بخط مستقيم",
        lineage_ref="lin_pub_health_centre",
        release_id=RELEASE,
    )
    row.update(changes)
    return row


def count_row(**changes):
    row = dict(
        fact_id="f_" + "b" * 32,
        value=4,
        unit="count",
        period="period_not_published",
        geography={"kind": "area_shape", "area_id": AREA},
        provenance="public",
        input_classes=["public"],
        evidence_status="observed",
        reliability="not_applicable",
        coverage_keys=[],
        caveat_keys=["calculated"],
        label_en="Centres inside the closed distance",
        label_ar="المراكز داخل المسافة المغلقة",
        lineage_ref="lin_pub_health_centre",
        release_id=RELEASE,
    )
    row.update(changes)
    return row


def test_point_distance_and_count_facts_are_admitted():
    from eii_core.facts import Fact

    distance = Fact.model_validate(distance_row())
    count = Fact.model_validate(count_row())
    assert distance.unit == "metres"
    assert distance.input_classes == ["public", "user_input"]
    assert count.unit == "count" and count.value == 4


def test_point_metrics_and_feature_qualifier_are_closed():
    from eii_core.facts import METRIC_KEYS, QUALIFIER_KEYS, fact_id

    assert {"centre_distance", "station_distance", "centres_in_radius"} <= METRIC_KEYS
    assert "feature_key" in QUALIFIER_KEYS
    geography = {"kind": "area_shape", "area_id": AREA}
    centre = fact_id(
        release_id=RELEASE,
        metric_key="centre_distance",
        geography=geography,
        period="period_not_published",
        qualifiers={"feature_key": "fea-c0a1c0a1c0a1c0a1"},
    )
    station = fact_id(
        release_id=RELEASE,
        metric_key="station_distance",
        geography=geography,
        period="period_not_published",
        qualifiers={"feature_key": "fea-d0a1d0a1d0a1d0a1"},
    )
    count = fact_id(
        release_id=RELEASE,
        metric_key="centres_in_radius",
        geography=geography,
        period="period_not_published",
        qualifiers={},
    )
    assert len({centre, station, count}) == 3
    with pytest.raises(ValueError, match="qualifier_unknown"):
        fact_id(
            release_id=RELEASE,
            metric_key="centre_distance",
            geography=geography,
            period="period_not_published",
            qualifiers={"feature": "fea-c0a1c0a1c0a1c0a1"},
        )


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"input_classes": ["public"]}, "geography_invalid"),
        ({"evidence_status": "observed"}, "geography_invalid"),
        ({"caveat_keys": ["calculated"]}, "geography_invalid"),
        ({"unit": "count", "value": 1}, "geography_invalid"),
        (
            {
                "geography": {
                    "kind": "area_shape",
                    "area_id": AREA,
                    "apportioned_from": "zone:INVENTED",
                }
            },
            "geography_invalid",
        ),
    ],
)
def test_point_distance_refuses_a_looser_binding(changes, reason):
    from eii_core.facts import Fact

    with pytest.raises(ValueError, match=reason):
        Fact.model_validate(distance_row(**changes))


def test_present_area_shape_forms_stay_closed():
    from eii_core.facts import Fact

    night = dict(
        fact_id="f_" + "c" * 32,
        value=1.5,
        unit="radiance_nw_cm2_sr",
        period="2026-03",
        geography={"kind": "area_shape", "area_id": AREA},
        provenance="public",
        input_classes=["public"],
        evidence_status="observed",
        reliability="not_applicable",
        coverage_keys=[],
        caveat_keys=["calculated", "night_lights_not_activity"],
        label_en="Night lights",
        label_ar="أضواء الليل",
        lineage_ref="lin_pub_night_lights",
        release_id=RELEASE,
    )
    assert Fact.model_validate(night).unit == "radiance_nw_cm2_sr"
    with pytest.raises(ValueError, match="geography_invalid"):
        Fact.model_validate(
            dict(
                night,
                input_classes=["public", "user_input"],
                evidence_status="inferred",
            )
        )


# --- The two point forms are open to the three point metrics alone ------------

DRAWN = f"ma1/{RELEASE[:16]}/polygon/{'0' * 64}"
WALKED = f"ma1/{RELEASE[:16]}/walk/5/none/0.515625/0.140625"
DRIVEN = f"ma1/{RELEASE[:16]}/drive/10/none/0.515625/0.140625"


def shape(area_id):
    return {"geography": {"kind": "area_shape", "area_id": area_id}}


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({}, id="centre from a closed distance"),
        pytest.param({"lineage_ref": "lin_pub_rail_plan"}, id="station"),
        pytest.param(shape(WALKED), id="centre from a walk"),
        pytest.param(
            {**shape(DRIVEN), "lineage_ref": "lin_pub_rail_plan"},
            id="station from a drive",
        ),
    ],
)
def test_point_distance_is_open_to_its_two_metrics(changes):
    from eii_core.facts import Fact

    assert Fact.model_validate(distance_row(**changes)).unit == "metres"


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param(shape(DRAWN), id="from a drawn shape"),
        pytest.param({"lineage_ref": "lin_pub_night_lights"}, id="of night lights"),
        pytest.param({"lineage_ref": "lin_zone"}, id="of the zones"),
        pytest.param(
            {"lineage_ref": "lin_pub_health_centre_other"}, id="of a longer name"
        ),
    ],
)
def test_point_distance_is_closed_to_another_metric(changes):
    from eii_core.facts import Fact

    with pytest.raises(ValueError, match="geography_invalid"):
        Fact.model_validate(distance_row(**changes))


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param(shape(DRAWN), id="in a drawn shape"),
        pytest.param(shape(WALKED), id="of a walk"),
        pytest.param(shape(DRIVEN), id="of a drive"),
        pytest.param({"lineage_ref": "lin_pub_rail_plan"}, id="of the rail plan"),
        pytest.param(
            {"lineage_ref": "lin_pub_pop_agesex_grid"},
            id="of people without the caveat of its cells",
        ),
        pytest.param(
            {**shape(DRAWN), "lineage_ref": "lin_pub_pop_agesex_grid"},
            id="of people in a drawn shape without the caveat of its cells",
        ),
    ],
)
def test_point_count_is_closed_to_another_metric(changes):
    from eii_core.facts import Fact

    with pytest.raises(ValueError, match="geography_invalid"):
        Fact.model_validate(count_row(**changes))


@pytest.mark.parametrize("area_id", [AREA, DRAWN, WALKED])
def test_count_of_people_keeps_the_caveat_of_its_cells(area_id):
    """The opposite: the count of another kind is admitted in its own form."""
    from eii_core.facts import Fact

    people = count_row(
        **shape(area_id),
        lineage_ref="lin_pub_pop_agesex_grid",
        caveat_keys=["calculated", "grid_cells_summed"],
    )
    assert Fact.model_validate(people).unit == "count"
