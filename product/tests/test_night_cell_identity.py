"""Coverage-only identity proof using topological, invented night-light rows."""

from product.tests.test_tools_http import service as service

from h3 import cell_to_center_child, get_res0_cells, int_to_str, str_to_int


def test_night_response_keeps_source_cell_strings_exactly(service):
    client, _ledger, store, _calls = service
    cells = [
        str_to_int(cell_to_center_child(root, resolution))
        for root, resolution in zip(get_res0_cells()[:3], (8, 8, 9), strict=True)
    ]
    template = store.tables["pub_night_lights"][0]
    store.tables["pub_night_lights"] = [
        {**template, "cell": cell, "period": "2026-03"} for cell in cells
    ]
    response = client.get("/api/layers/night_lights?month_key=2026-03")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    features = body["payload"]["layers"][0]["features"]
    assert sorted(feature["cell"] for feature in features) == sorted(
        int_to_str(cell) for cell in cells
    )
    assert all(type(feature["cell"]) is str for feature in features)
