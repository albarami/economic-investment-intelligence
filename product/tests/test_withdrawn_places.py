"""Invented points keep a withdrawn gazetteer row out of every visitor path."""

from dataclasses import replace
from decimal import Decimal

import pytest
from product.tests.public_layer_render_fixture import seed_contract_rows
from product.tests.test_resolve_http import ResolveStore, request
from product.tests.test_resolve_http import service as service
from product.tests.test_tools_http import CardStore
from product.tests.test_view_credit_http import (
    GAZETTEER_SOURCE,
    ROADS_SOURCE,
    SPINE_SOURCE,
)
from product.tests.test_view_credit_http import mounted as mounted

from eii_product.api.public_layers import public_point_snapshot, read_layer
from eii_product.store.registry import PACKAGED
from eii_product.tools.make_area import make_area, validate_request
from eii_product.tools.resolve import load_index

OLD = "landmark:0"
DISTRICT = "district:QAT001069812"


@pytest.fixture
def namesakes(mounted, monkeypatch):
    """Use the existing invented mount and its registry, changing only point rows."""
    client, store, _ = mounted
    projection = ResolveStore()
    base = projection.tables["gazetteer"][0]
    rows = []
    for key, en, ar, source in (
        ("landmark:3", "The Pearl", "اللؤلؤة", "src-activity-spine"),
        ("district:INVENTED-pearl", "The Pearl", "اللؤلؤة", "src-activity-spine"),
        ("lm-INVENTED-pearl", "The Pearl", "اللؤلؤة", "gis_landmarks"),
        ("landmark:2", "Msheireb", "مشيرب", "src-activity-spine"),
        ("lm-8ca0-c7ea-cb8a-759e", "Musheireb", "مشيرب", "gis_landmarks"),
        ("lm-INVENTED-other", "INVENTED Other", "مشيرب", "gis_landmarks"),
    ):
        rows.append(
            {
                **base,
                "place_key": key,
                "name_en": en,
                "name_ar": ar,
                "aliases": None,
                "source_id": source,
                "lon": base["lon"] + (Decimal(".1") if key.startswith("lm-") else 0),
            }
        )
    projection.tables["gazetteer"] = rows
    _project_places(store, projection, monkeypatch)
    return client, projection


def _project_places(store, projection, monkeypatch, *extra):
    original_fetch = store.fetch

    def fetch(query, params):
        if query.name in {"resolve_gazetteer", "make_area_gazetteer_point", *extra}:
            return projection.fetch(query, params)
        return original_fetch(query, params)

    monkeypatch.setattr(store, "fetch", fetch)


@pytest.mark.parametrize("source", ["roads_osm", "src-activity-spine", "SYN-missing"])
def test_t9_within_sources_follow_candidates_once(mounted, monkeypatch, source):
    client, store, _ = mounted
    projection = ResolveStore()
    base = projection.tables["gazetteer"][0]
    projection.tables["gazetteer"] = [
        base,
        {
            **base,
            "place_key": "INVENTED-second",
            "lon": base["lon"] + Decimal(".1"),
            "source_id": "src-activity-spine",
        },
    ]
    projection.tables["district"] = [
        {
            **projection.tables["district"][0],
            "geometry": projection.tables["municipality"][0]["geometry"],
            "source_id": source,
        }
    ]
    _project_places(store, projection, monkeypatch, "resolve_district")
    response = client.post("/api/tools/resolve", json=request())
    if source == "SYN-missing":
        assert response.status_code == 500
        assert response.json()["error"]["message_key"] == "chain_refused"
        return
    assert response.status_code == 200
    payload = response.json()["payload"]
    expected = [GAZETTEER_SOURCE, SPINE_SOURCE]
    if source == "roads_osm":
        expected.append(ROADS_SOURCE)
    assert payload["sources"] == expected
    assert [c.get("within") for c in payload["candidates"]] == [
        {
            "label_en": "INVENTED-district-a",
            "label_ar": "INVENTED-district-a",
            "source_id": source,
        }
    ] * 2


@pytest.mark.parametrize(
    "lang,text,key",
    [
        ("en", "The Pearl", "landmark:3"),
        ("ar", "اللؤلؤة", "landmark:3"),
        ("ar", "مشيرب", "landmark:2"),
    ],
)
def test_namesake_http_source_and_selected_point(namesakes, lang, text, key):
    client, store = namesakes
    response = client.post("/api/tools/resolve", json=request(text, lang))
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "OK"
    assert [c["key"] for c in body["payload"]["candidates"]] == [key]
    assert body["payload"]["sources"] == [SPINE_SOURCE]
    candidate = body["payload"]["candidates"][0]
    row = next(r for r in store.tables["gazetteer"] if r["place_key"] == key)
    assert (candidate["label_en"], candidate["label_ar"], candidate["source_id"]) == (
        row["name_en"],
        row["name_ar"],
        row["source_id"],
    )
    made = client.post(
        "/api/tools/make_area",
        json={"place_key": candidate["key"], "mode": "distance", "cutoff": 250},
    ).json()
    assert made["status"] == "OK"
    assert made["payload"]["outline"]["coordinates"] == [
        float(row["lon"]),
        float(row["lat"]),
    ]


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_namesake_search_replacement_owns_all_fields(namesakes, lang):
    client, _ = namesakes
    body = client.post("/api/tools/resolve", json=request("Musheireb", lang)).json()
    assert body["status"] == "OK"
    assert body["payload"]["candidates"] == [
        {
            "kind": "place",
            "place_kind": "landmark",
            "within": None,
            "key": "landmark:2",
            "label_en": "Msheireb",
            "label_ar": "مشيرب",
            "source": "gazetteer",
            "match": "exact",
            "source_id": "src-activity-spine",
        }
    ]
    assert body["payload"]["sources"] == [SPINE_SOURCE]


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_namesake_missing_search_replacement_never_falls_back(namesakes, lang):
    client, store = namesakes
    store.tables["gazetteer"] = [
        r for r in store.tables["gazetteer"] if r["place_key"] != "landmark:2"
    ]
    body = client.post("/api/tools/resolve", json=request("Musheireb", lang)).json()
    assert body["status"] == "NO_DATA"
    assert body["payload"] is None


def test_namesake_search_replacement_keeps_original_make_area(namesakes):
    client, store = namesakes
    key = "lm-8ca0-c7ea-cb8a-759e"
    row = next(r for r in store.tables["gazetteer"] if r["place_key"] == key)
    response = client.post(
        "/api/tools/make_area",
        json={"place_key": key, "mode": "distance", "cutoff": 250},
    )
    assert response.status_code == 200
    made = response.json()
    assert made["status"] == "OK"
    assert made["payload"]["outline"]["coordinates"] == [
        float(row["lon"]),
        float(row["lat"]),
    ]


@pytest.fixture
def places(service):
    client, store, _, _ = service
    base = store.tables["gazetteer"][0]
    withdrawn = {
        **base,
        "place_key": OLD,
        "name_en": "Lusail",
        "name_ar": "لوسيل",
        "aliases": "INVENTED-Alias;اسم مخترع",
        "lon": Decimal("1.5"),
        "lat": Decimal("1.25"),
        "source_id": base["source_id"],
    }
    district = {
        **base,
        "place_key": DISTRICT,
        "kind": "district",
        "name_en": "INVENTED-District 69",
        "name_ar": "حي مخترع ٦٩",
        "aliases": "INVENTED-District-Alias",
        "lon": Decimal("2.5"),
        "lat": Decimal("2.5"),
        "cell": None,
        "source_id": "INVENTED-district-source",
    }
    original_source = next(
        r
        for r in store.tables["source_registry"]
        if r["source_id"] == base["source_id"]
    )
    store.tables["source_registry"] = [
        *store.tables["source_registry"],
        {**original_source, "source_id": district["source_id"]},
    ]
    original_lineage = next(
        r for r in store.tables["fact_lineage"] if r["table_name"] == "gazetteer"
    )
    store.tables["fact_lineage"] = [
        *store.tables["fact_lineage"],
        {**original_lineage, "source_id": district["source_id"]},
    ]
    store.tables["gazetteer"] = [withdrawn, district, base]
    return client, store, withdrawn, district


@pytest.mark.parametrize("lang,label", [("en", "Lusail"), ("ar", "لوسيل")])
def test_name_to_district_area(places, lang, label, service):
    client, _, withdrawn, district = places
    found = client.post("/api/tools/resolve", json=request(label, lang))
    assert found.status_code == 200
    assert found.json()["status"] == "OK"
    candidates = found.json()["payload"]["candidates"]
    assert [candidate["key"] for candidate in candidates] == [DISTRICT]
    assert candidates == [
        {
            "kind": "place",
            "place_kind": "district",
            "within": None,
            "key": DISTRICT,
            "label_en": "Lusail",
            "label_ar": "لوسيل",
            "source": "gazetteer",
            "match": "exact",
            "source_id": district["source_id"],
        }
    ]
    made = client.post(
        "/api/tools/make_area",
        json={
            "place_key": candidates[0]["key"],
            "mode": "distance",
            "cutoff": 250,
        },
    )
    assert made.status_code == 200
    assert made.json()["status"] == "OK"
    outline = made.json()["payload"]["outline"]
    assert outline["type"] == "Circle" and outline["radius_m"] == 250
    assert Decimal(str(outline["coordinates"][0])) == district["lon"]
    assert Decimal(str(outline["coordinates"][1])) == district["lat"]
    assert Decimal(str(outline["coordinates"][0])) != withdrawn["lon"]
    assert Decimal(str(outline["coordinates"][1])) != withdrawn["lat"]
    assert made.json()["payload"]["record"]["anchor_cell"] is None
    assert made.json()["payload"]["record"]["shape"] == "radius"
    assert service[3] == []


@pytest.mark.parametrize("lang,label", [("en", "Lusail"), ("ar", "لوسيل")])
def test_withdrawn_point_outside_land(places, lang, label, service):
    places[2].update(lon=Decimal("50"), lat=Decimal("50"))
    test_name_to_district_area(places, lang, label, service)


@pytest.mark.parametrize("lang,label", [("en", "Lusail"), ("ar", "لوسيل")])
def test_missing_district_has_no_fallback(places, lang, label):
    client, store, _, _ = places
    store.tables["gazetteer"] = [
        r for r in store.tables["gazetteer"] if r["place_key"] != DISTRICT
    ]
    body = client.post("/api/tools/resolve", json=request(label, lang)).json()
    assert body["status"] == "NO_DATA"
    assert body["payload"] is None


def test_replacement_copies_only_names_and_aliases(places):
    _, store, withdrawn, district = places
    index = load_index(store, PACKAGED)
    replaced = [r for r in index.places if r.name_en == "Lusail"]
    assert len(replaced) == 1
    row = replaced[0]
    assert (row.key, row.longitude, row.latitude, row.cell, row.source_id) == (
        DISTRICT,
        district["lon"],
        district["lat"],
        district["cell"],
        district["source_id"],
    )
    assert row.name_ar == withdrawn["name_ar"]
    assert row.aliases == ("INVENTED-Alias", "اسم مخترع")
    original = [r for r in index.places if r.name_en == district["name_en"]]
    assert len(original) == 1 and original[0].key == DISTRICT


@pytest.mark.parametrize("label", ["INVENTED-Alias", "اسم مخترع"])
def test_withdrawn_alias_reaches_district(places, label):
    client = places[0]
    body = client.post("/api/tools/resolve", json=request(label)).json()
    assert body["status"] == "OK"
    assert [r["key"] for r in body["payload"]["candidates"]] == [DISTRICT]


@pytest.mark.parametrize(
    "label", ["INVENTED-District 69", "حي مخترع ٦٩", "INVENTED-District-Alias"]
)
def test_district_digit_labels_stay_out(places, label):
    response = places[0].post("/api/tools/resolve", json=request(label))
    assert response.status_code == 200
    assert response.json()["status"] == "NO_DATA"


def test_old_key_refused_before_point_read(places):
    client, store, _, _ = places
    args = {"place_key": OLD, "mode": "distance", "cutoff": 250}
    assert validate_request(args, None).place_key == OLD
    context = replace(
        client.app.state.area_contexts.for_playbook("site_check"), point_snapshot=None
    )
    missing = make_area(
        store, {**args, "place_key": "landmark:INVENTED-absent"}, context
    )
    store.calls.clear()
    old = make_area(store, args, context)
    assert old.status == missing.status == "INVALID_ARGUMENT"
    assert old.reason == missing.reason
    assert old.payload == missing.payload
    assert "make_area_gazetteer_point" not in store.calls


@pytest.fixture
def layer_store():
    store = CardStore()
    seed_contract_rows(store)
    base = store.tables["gazetteer"][0]
    store.tables["gazetteer"] = [
        {**base, "place_key": OLD, "name_en": "Lusail", "name_ar": "لوسيل"},
        {
            **base,
            "place_key": "landmark:INVENTED-control",
            "name_en": "INVENTED-Control",
        },
    ]
    store.tables["fdi_projects"] = []
    return store


def test_landmark_row_leaves_no_feature_fact_or_identity(layer_store):
    body = read_layer(layer_store, "landmarks")
    assert [r["feature_id"] for r in body["payload"]["layers"][0]["features"]] == [
        "landmarks:landmark:INVENTED-control",
    ]
    layer_store.tables["gazetteer"] = layer_store.tables["gazetteer"][1:]
    assert body == read_layer(layer_store, "landmarks")
    assert body["status"] == "ok"
    assert body["payload"].get("withheld", []) == []


def test_membership_snapshot_keeps_working(layer_store):
    snapshot = public_point_snapshot(layer_store)
    assert [row[0] for row in snapshot["landmarks"]] == [
        "landmarks:landmark:INVENTED-control",
    ]
    assert set(snapshot) == {
        "public_places",
        "commercial_points",
        "address_points",
        "landmarks",
        "fdi_projects",
    }


@pytest.mark.parametrize("direct", [False, True])
def test_project_cannot_borrow_withdrawn_point(layer_store, direct):
    other = CardStore()
    seed_contract_rows(other)
    row = other.tables["fdi_projects"][0]
    row.update(place_key=OLD)
    if not direct:
        row.update(lng=None, lat=None)
    layer_store.tables["fdi_projects"] = [row]
    body = read_layer(layer_store, "fdi_projects")
    feature = body["payload"]["layers"][0]["features"][0]
    assert feature.get("position") == (
        [float(row["lng"]), float(row["lat"])] if direct else None
    )
    assert body["payload"]["gazetteer_points"] == []
    row["place_key"] = "landmark:INVENTED-missing"
    missing = read_layer(layer_store, "fdi_projects")["payload"]["layers"][0][
        "features"
    ][0]
    assert feature.get("position") == missing.get("position")


def test_other_place_keeps_its_answer(places):
    client, store, _, _ = places
    base = store.tables["gazetteer"][-1]
    body = client.post("/api/tools/resolve", json=request(base["name_en"])).json()
    assert body["status"] == "OK"
    assert body["payload"]["candidates"] == [
        {
            "kind": "place",
            "place_kind": base["kind"],
            "within": None,
            "key": base["place_key"],
            "label_en": base["name_en"],
            "label_ar": base["name_ar"],
            "source": "gazetteer",
            "match": "exact",
            "source_id": base["source_id"],
        }
    ]


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_t8_published_outer_space_and_shown_name(service, lang):
    client, store, _, _ = service
    base = store.tables["gazetteer"][0]
    store.tables["gazetteer"] = [
        {
            **base,
            "place_key": "landmark:2",
            "name_en": "Musheireb ",
            "name_ar": "اسم مخترع ",
            "aliases": None,
        },
        {
            **base,
            "place_key": "landmark:INVENTED-space",
            "name_en": "\tINVENTED Outer\u2003",
            "name_ar": "\u2003معلم مخترع\t",
            "aliases": None,
        },
    ]
    for text in ("Musheireb", "musheireb", " \tMusheireb\u2003", "اسم مخترع"):
        body = client.post("/api/tools/resolve", json=request(text, lang)).json()
        assert body["status"] == "OK"
        assert [c["key"] for c in body["payload"]["candidates"]] == ["landmark:2"]
        candidate = body["payload"]["candidates"][0]
        assert candidate["label_en"] == "Musheireb "
        assert candidate["label_ar"] == "اسم مخترع "
    for text in ("INVENTED Outer", "معلم مخترع"):
        body = client.post("/api/tools/resolve", json=request(text, lang)).json()
        assert body["status"] == "OK"
        assert [c["key"] for c in body["payload"]["candidates"]] == [
            "landmark:INVENTED-space"
        ]
        assert body["payload"]["candidates"][0]["label_en"] == "\tINVENTED Outer\u2003"
    for text in ("INVENTED  Outer", " ", "\t\u2003"):
        body = client.post("/api/tools/resolve", json=request(text, lang)).json()
        assert body["status"] == "NO_DATA"


def test_t8_all_python_outer_whitespace_preserves_internal_spaces():
    from eii_product.tools.resolve import _best, _names_of, _same_name

    whitespace = (chr(n) for n in range(0x110000) if chr(n).isspace())
    for space in whitespace:
        assert (
            _best(space + "INVENTED Name" + space, ("INVENTED Name" + space,))
            == "exact"
        )
        assert (
            _best("invented name", (space + "INVENTED Name" + space,)) == "normalised"
        )
        assert _best(space, (space, "")) is None
        assert _best(space, ("ـ",)) is None
        assert _best("ـ", (space,)) is None
        assert _best("INVENTED  Name", ("INVENTED Name" + space,)) is None
        names = _names_of({"label_en": space + "INVENTED Name" + space, "label_ar": ""})
        assert names == ("invented name", "")
        assert _same_name((space + "invented name", ""), ("invented name" + space, ""))


@pytest.mark.parametrize("lang", ["en", "ar"])
def test_t8_replaced_published_name_keeps_its_outer_space(namesakes, lang):
    client, store = namesakes
    published = next(
        row
        for row in store.tables["gazetteer"]
        if row["place_key"] == "lm-8ca0-c7ea-cb8a-759e"
    )
    published["name_en"] = "Musheireb "
    for text in ("Musheireb", "musheireb", "\u00a0Musheireb\t"):
        body = client.post("/api/tools/resolve", json=request(text, lang)).json()
        assert body["status"] == "OK"
        assert [row["key"] for row in body["payload"]["candidates"]] == ["landmark:2"]
        assert body["payload"]["candidates"][0]["label_en"] == "Msheireb"
    assert published["name_en"] == "Musheireb "
