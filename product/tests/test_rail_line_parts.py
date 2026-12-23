"""The rail route fans out paths without adding facts or new wire kinds."""

import pytest
from product.tests.test_shapes_http import refused
from product.tests.test_tools_http import service as service
from shapely.geometry import LineString, MultiLineString

PATHS = [[[1, 2], [3, 4]], [[5, 6], [7, 8], [8, 9]], [[9, 10], [11, 12]]]


def rail(client, store, geometry):
    (row,) = store.tables["pub_rail_plan"]
    row.update(feature_kind="line", name_en="SYN Rail", geometry=geometry.wkb)
    return client.get("/api/layers/rail_plan")


def test_rail_parts_keep_one_fact_and_source(service):
    client, _, store, _ = service
    single = rail(client, store, LineString(PATHS[0]))
    assert single.status_code == 200
    body = single.json()
    layer = body["payload"]["layers"][0]
    (first,) = layer["features"]
    identifier = "rail_plan:" + store.tables["pub_rail_plan"][0]["feature_key"]
    assert first["feature_id"] == identifier
    assert first["geometry_kind"] == "line"
    assert first["path"] == PATHS[0]
    assert first["fact_id"] == body["facts"][0]["fact_id"]
    assert first["name_segments"] and first["source_id"] == layer["source_id"]

    response = rail(client, store, MultiLineString(PATHS))
    assert response.status_code == 200
    layer["features"] = [
        first,
        {**first, "feature_id": identifier + ":part-2", "path": PATHS[1]},
        {**first, "feature_id": identifier + ":part-3", "path": PATHS[2]},
    ]
    assert response.json() == body


def test_single_rail_path_keeps_the_same_response(service):
    client, _, store, _ = service
    single = rail(client, store, LineString(PATHS[0]))
    response = rail(client, store, MultiLineString([PATHS[0]]))
    assert response.status_code == 200
    assert response.json() == single.json()


def test_empty_rail_multiline_refuses(service):
    client, _, store, _ = service
    refused(rail(client, store, MultiLineString([])), 500, "INTERNAL")


@pytest.mark.parametrize("index", range(len(PATHS)))
def test_bad_part_refuses_whole_rail_layer(service, index):
    client, _, store, _ = service
    paths = PATHS.copy()
    paths[index] = [[1, 2], [3, 91]]
    refused(rail(client, store, MultiLineString(paths)), 500, "INTERNAL")


def test_zoning_still_refuses_multiline(service):
    client, _, store, _ = service
    store.tables["pub_zoning"][0]["geometry"] = MultiLineString(PATHS).wkb
    refused(client.get("/api/layers/zoning"), 500, "INTERNAL")
