"""Invented release rows through C18 to the web component fixture."""

import json
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch

import pytest

from eii_core.calc.apportion import Lineage, Result
from eii_core.calc.shape_overlap import (
    Geography,
    MultiPolygonShape,
    PolygonShape,
    shape_overlap,
)
from eii_core.facts import Fact
from eii_product.api.construction_pipeline import (
    CreditedLineage,
    ReleasedPermit,
    read_construction_pipeline,
)

FIXTURE = Path("web/tests/fixtures/construction-pipeline.json")
RELEASE = "ab" * 32
AREA = f"ma1/{RELEASE[:16]}/polygon/" + "d" * 64
CODE = "municipality:SYN-aleph"
OTHER = "municipality:SYN-beth"
DRAWN = PolygonShape((((1, 3), (1, 4), (2, 4), (2, 3), (1, 3)),))
BOUNDARY = PolygonShape((((1, 3), (1, 5), (3, 5), (3, 3), (1, 3)),))
DISTANT = PolygonShape((((6, 7), (6, 8), (7, 8), (7, 7), (6, 7)),))


def credit(key):
    return CreditedLineage(
        source_id="SYN-" + key,
        publisher="Invented publisher",
        page="Invented " + key,
        licence="Invented licence",
        retrieved="2025-04-06",
        sha256=sha256(key.encode()).hexdigest(),
        method="invented." + key,
        method_version="v1",
        url="https://example.invalid/" + key,
        kind="public_dataset",
        licence_basis="dataset",
        terms_words="Invented terms",
        terms_read_on="2025-04-05",
    )


BOUNDARIES = (
    Geography(OTHER, (DISTANT,), credit("boundary")),
    Geography(CODE, (BOUNDARY,), credit("boundary")),
)
PERMIT = ReleasedPermit(
    municipality_code=CODE,
    period="2025-03",
    document_type="building_permit",
    permit_type="all",
    building_type="all",
    document_count=120,
    lineage=credit("permits"),
    table="pub_building_permits",
)
ROWS = (PERMIT, replace(PERMIT, municipality_code=OTHER, document_count=800))


def read(rows=(PERMIT,), geographies=BOUNDARIES, shape=DRAWN):
    return read_construction_pipeline(
        shape, geographies, rows, area_id=AREA, release_id=RELEASE
    )


def test_multiple_municipalities_including_a_miss():
    distant, local = shape_overlap(DRAWN, BOUNDARIES)
    assert distant.intersection_m2 == 0 < local.intersection_m2
    # C18 retains even the miss. The single published row is supplied explicitly.
    assert read(ROWS) == {"status": "REFUSED", "reason": "multiple_municipalities"}


def test_connected_permits():
    body = read()
    assert body["status"] == "ok"
    (layer,) = body["payload"]["layers"]
    assert layer["key"] == "construction_pipeline"
    official, drawn = layer["features"]
    assert official["geometry"] == {
        "type": "Polygon",
        "coordinates": [[[3, 1], [5, 1], [5, 3], [3, 3], [3, 1]]],
    }
    assert official["geography_code"] == CODE
    assert official["provenance"] == "public"
    assert official["evidence_status"] == "observed"
    assert "apportioned_from" not in official
    assert drawn.get("evidence_status") == "inferred"
    assert drawn.get("method_id") == "area@C18-v1"
    assert drawn["geography_code"] == drawn["apportioned_from"] == CODE
    assert drawn["geometry"] == {
        "type": "Polygon",
        "coordinates": [[[3, 1], [4, 1], [4, 2], [3, 2], [3, 1]]],
    }
    registry = body["registry"]
    published, allocated = [Fact.model_validate(b["fact"]) for b in registry["facts"]]
    assert published.fact_id == official["fact_id"]
    assert published.geography == {"kind": "public", "public_code": CODE}
    assert published.value == PERMIT.document_count
    assert published.evidence_status == "observed"
    assert allocated.fact_id == drawn["fact_id"]
    assert allocated.value == 30
    assert allocated.geography == {
        "kind": "area_shape",
        "area_id": AREA,
        "apportioned_from": CODE,
    }
    assert allocated.evidence_status == "inferred"
    assert allocated.caveat_keys == ["apportioned_estimate"]
    count, estimate = registry["lineages"]
    assert count["lineageId"] == published.lineage_ref
    assert count["method"] == PERMIT.lineage.method
    assert count["sourceIds"] == ["SYN-permits"]
    assert estimate["lineageId"] == allocated.lineage_ref
    assert (estimate["method"], estimate["methodVersion"]) == ("area", "C18-v1")
    assert estimate["sourceIds"] == ["SYN-permits", "SYN-boundary"]
    assert json.dumps(json.loads(FIXTURE.read_text())) == json.dumps(body)


def test_uses_one_row_per_source_and_keeps_the_published_grain():
    body = read()
    assert body["status"] == "ok"
    for field in ("permit_type", "building_type"):
        changed = read((replace(PERMIT, **{field: "SYN-category"}),))
        for before, after in zip(
            body["registry"]["facts"], changed["registry"]["facts"], strict=True
        ):
            assert before["fact"]["fact_id"] != after["fact"]["fact_id"]


@pytest.mark.parametrize(
    "changes",
    [
        pytest.param({"split": "sex"}, id="split"),
        pytest.param({"table": "employment"}, id="protected"),
        {"provenance": "synthetic"},
        {"lineage": replace(PERMIT.lineage, method_version="")},
    ],
)
def test_ineligible_row_has_no_feature(changes):
    assert read((replace(PERMIT, **changes),)) == {"status": "REFUSED"}


def test_no_released_count():
    assert read(()) == {"status": "NO_DATA"}


def test_panel_minimum_is_passed_through_without_features():
    # Only a non-permit C18 source can currently produce this status.
    with patch(
        "eii_product.api.construction_pipeline.apportion",
        return_value=Result("BELOW_PANEL_MINIMUM"),
    ):
        assert read() == {"status": "BELOW_PANEL_MINIMUM"}


def test_completion_is_not_a_building_permit():
    row = replace(PERMIT, document_type="completion_certificate")
    assert read((row,)) == {"status": "REFUSED", "reason": "document_type"}


@pytest.mark.parametrize("boundaries", [BOUNDARIES[:1], (*BOUNDARIES, BOUNDARIES[1])])
def test_boundary_must_match_once(boundaries):
    assert read(geographies=boundaries) == {
        "status": "REFUSED",
        "reason": "municipality_boundary",
    }


def test_boundary_must_have_released_credits():
    bare = Lineage(
        **{k: getattr(credit("boundary"), k) for k in Lineage.__annotations__}
    )
    boundary = replace(BOUNDARIES[1], lineage=bare)
    assert read(geographies=(boundary,)) == {
        "status": "REFUSED",
        "reason": "credit_missing",
    }


def test_incomplete_credit_refuses_both_features():
    row = replace(PERMIT, lineage=replace(PERMIT.lineage, terms_words=""))
    assert read((row,)) == {"status": "REFUSED", "reason": "source_terms_words_invalid"}


def test_two_supplied_rows_refuse_before_boundary_selection():
    assert read(ROWS, BOUNDARIES[1:]) == {
        "status": "REFUSED",
        "reason": "multiple_municipalities",
    }


def test_geometries_retain_holes_and_disjoint_parts():
    hole = ((1.3, 3.1), (1.4, 3.1), (1.4, 3.7), (1.3, 3.7), (1.3, 3.1))
    boundary = replace(
        BOUNDARIES[1], parts=(PolygonShape((*BOUNDARY.rings, hole)), DISTANT)
    )
    body = read(geographies=(boundary,), shape=MultiPolygonShape((DRAWN, DISTANT)))
    assert body["status"] == "ok"
    published, drawn = body["payload"]["layers"][0]["features"]
    assert published["geometry"]["type"] == drawn["geometry"]["type"] == "MultiPolygon"
    assert published["geometry"]["coordinates"][0][1] == [
        [lon, lat] for lat, lon in hole
    ]
    assert (
        drawn["geometry"]["coordinates"][1] == published["geometry"]["coordinates"][1]
    )


def test_boundary_credit_is_checked_before_either_fact():
    boundary = replace(BOUNDARIES[1], lineage=replace(credit("boundary"), sha256="bad"))
    assert read(geographies=(boundary,)) == {
        "status": "REFUSED",
        "reason": "source_hash_missing",
    }
