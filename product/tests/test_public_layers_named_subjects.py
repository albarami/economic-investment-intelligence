"""S3-T12 box 6: the named-subject route coverage of the Public layers.

Coverage-only tests (ruling L-2356): the base already refuses or never emits
these values, so no test here is red on the base. Each is proved by base green,
its own one-line plant red at the named assertion, and green again after the
byte-for-byte restore (ruling L-2381).

Every subject is invented: the fixture rows already carry ``INVENTED-*`` names
and the one row this file extends stays invented and is named as such. The
markers ``12.5``, ``Decimal(0)`` and ``5`` are reused fixture literals, never
facts.
"""

import json
from decimal import Decimal

import pytest
from product.tests.public_layer_render_fixture import seed_contract_rows
from product.tests.test_tools_http import service as service

from eii_product.api.public_layers import METRICS, LayerRead, read_layer

# INVENTED Place: a single named point per Places branch. `public_places` holds
# both a `pub_place` and a `pub_place_fsq` row (`seed_contract_rows`).
_PLACE_BRANCHES = (
    ("public_places", ("pub_place", "pub_place_fsq")),
    ("health_centres", ("pub_health_centre",)),
    ("commercial_points", ("pub_poi_comm",)),
    ("landmarks", ("gazetteer",)),
    ("rail_plan", ("pub_rail_plan",)),
)

# INVENTED Building: a named `gazetteer` row with its `place_key`, and a
# separate named `pub_address_point` row with its existing zone, street and
# building numbers. The two representations need no join.
_BUILDING_BRANCHES = (
    ("landmarks", ("gazetteer",)),
    ("address_points", ("pub_address_point",)),
)

# "score" covers any score, rank, fit, index or confidence value that reaches a
# named feature (L-6761 item 4, F8).
_SCORED_NAMES = ("score", "rank", "fit", "index", "confidence")

# The challenged row key, its marker value, and the marker's distinctive text
# form where one exists. `Decimal(0)` and `5` have no distinctive text form: a
# bare "0" or "5" occurs inside opaque identifiers, so their absence is carried
# by the whole-body equality with the clean control instead.
_SYNTHETIC = ({"provenance": "synthetic"}, "provenance", "synthetic", "synthetic")
_SIMULATED = ({"provenance": "simulated"}, "provenance", "simulated", "simulated")
_ESTIMATE = ({"estimate_low": 12.5}, "estimate_low", 12.5, "12.5")
_SHARE = ({"share": Decimal(0)}, "share", Decimal(0), None)
_SCORE = ({"score": 5}, "score", 5, None)


def _features(body):
    return body["payload"]["layers"][0]["features"]


def _facts(body):
    return {fact["fact_id"]: fact for fact in body["facts"]}


def _inject(monkeypatch, tables, challenge):
    """Give exactly the target reads the challenged row; every other read passes.

    `CardStore.fetch` projects a row to the fixed read's declared columns, so a
    store-side extra column never reaches the builder; patching `LayerRead.rows`
    is what proves the builder received the challenge.
    """
    clean = LayerRead.rows

    def challenged(self, table, query, **params):
        rows = clean(self, table, query, **params)
        if table not in tables:
            return rows
        return [{**row, **challenge} for row in rows]

    monkeypatch.setattr(LayerRead, "rows", challenged)


def _projection(challenged, clean, key, challenged_key, marker, text_marker):
    """The route's own projection of a challenged named point, at the builder."""
    assert challenged["status"] == "ok"
    controls = {feature["feature_id"]: feature for feature in _features(clean)}
    control_facts = _facts(clean)
    features = _features(challenged)
    assert features
    assert {feature["feature_id"] for feature in features} == set(controls)
    facts = _facts(challenged)
    for feature in features:
        control = controls[feature["feature_id"]]
        # The named point keeps its place point, its metric and its own name.
        assert feature["subject"] == "place"
        assert feature["geometry_kind"] == "point"
        assert feature["position"] == control["position"]
        assert feature["metric_key"] == METRICS[key]
        assert feature["name_segments"] == control["name_segments"]
        if "address" in control:
            assert feature["address"] == control["address"]
        # The public labels are the constructor constants, never the row's origin.
        assert feature["provenance"] == "public"
        if challenged_key != "provenance":
            assert challenged_key not in feature
        for name in _SCORED_NAMES:
            assert feature.get(name) != marker
        assert feature == control
        fact = facts[feature["fact_id"]]
        assert fact["provenance"] == "public"
        assert fact["input_classes"] == ["public"]
        if challenged_key != "provenance":
            assert challenged_key not in fact
        for name in _SCORED_NAMES:
            assert fact.get(name) != marker
        assert fact == control_facts[control["fact_id"]]
    for fact in challenged["facts"]:
        assert fact["provenance"] == "public"
        assert fact["input_classes"] == ["public"]
        if challenged_key != "provenance":
            assert challenged_key not in fact
    if text_marker is not None:
        assert text_marker not in json.dumps(challenged)
    # The complete feature, its linked fact and the full fact list equal the
    # clean control, so nothing the challenge carried reached the response.
    assert challenged["facts"] == clean["facts"]
    assert challenged == clean


def _subject_cell(
    service, monkeypatch, branches, challenge, challenged_key, marker, text_marker
):
    """One named-subject cell over its branches: clean control, then challenge."""
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    controls = {}
    for key, _tables in branches:
        clean = client.get("/api/layers/" + key)
        assert clean.status_code == 200
        controls[key] = read_layer(store, key)
        assert clean.json() == controls[key]
    _inject(
        monkeypatch,
        tuple(table for _key, tables in branches for table in tables),
        challenge,
    )
    for key, _tables in branches:
        # F5 order: the builder-level comparison is the named red and runs before
        # the GET. The handler passes the body straight to JSONResponse, so an
        # unencoded Decimal marker would fail the GET as a 500 and the red would
        # fall on "require success" instead of on the marker's absence.
        _projection(
            read_layer(store, key),
            controls[key],
            key,
            challenged_key,
            marker,
            text_marker,
        )
        challenged = client.get("/api/layers/" + key)
        assert challenged.status_code == 200
        assert challenged.json() == controls[key]


def test_place_carries_no_synthetic_origin(service, monkeypatch):
    """Cell 1, Place x Synthetic, on every Places branch."""
    _subject_cell(service, monkeypatch, _PLACE_BRANCHES, *_SYNTHETIC)


def test_place_carries_no_simulated_origin(service, monkeypatch):
    """Cell 2, Place x Simulated, on every Places branch."""
    _subject_cell(service, monkeypatch, _PLACE_BRANCHES, *_SIMULATED)


def test_place_carries_no_estimate(service, monkeypatch):
    """Cell 3, Place x estimate, on every Places branch."""
    _subject_cell(service, monkeypatch, _PLACE_BRANCHES, *_ESTIMATE)


def test_place_carries_no_share(service, monkeypatch):
    """Cell 4, Place x share, on every Places branch; no share even at zero."""
    _subject_cell(service, monkeypatch, _PLACE_BRANCHES, *_SHARE)


def test_place_carries_no_score(service, monkeypatch):
    """Cell 5, Place x score, on every Places branch."""
    _subject_cell(service, monkeypatch, _PLACE_BRANCHES, *_SCORE)


def test_building_carries_no_synthetic_origin(service, monkeypatch):
    """Cell 6, Building x Synthetic, on both building representations."""
    _subject_cell(service, monkeypatch, _BUILDING_BRANCHES, *_SYNTHETIC)


def test_building_carries_no_simulated_origin(service, monkeypatch):
    """Cell 7, Building x Simulated, on both building representations."""
    _subject_cell(service, monkeypatch, _BUILDING_BRANCHES, *_SIMULATED)


def test_building_carries_no_estimate(service, monkeypatch):
    """Cell 8, Building x estimate, on both building representations."""
    _subject_cell(service, monkeypatch, _BUILDING_BRANCHES, *_ESTIMATE)


def test_building_carries_no_share(service, monkeypatch):
    """Cell 9, Building x share, on both building representations."""
    _subject_cell(service, monkeypatch, _BUILDING_BRANCHES, *_SHARE)


def test_building_carries_no_score(service, monkeypatch):
    """Cell 10, Building x score, on both building representations."""
    _subject_cell(service, monkeypatch, _BUILDING_BRANCHES, *_SCORE)


def _fdi_cell(service, monkeypatch, challenge):
    """One INVENTED Project cell: a complete row plus one key the route leaves off."""
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    clean = client.get("/api/layers/fdi_projects")
    assert clean.status_code == 200
    assert len(_features(clean.json())) == 4
    _inject(monkeypatch, ("fdi_projects",), challenge)
    # `fdi_field_problem` returns the problem and `fdi_fields` raises it. The
    # reason string is never asserted at HTTP: it is not a registered code and
    # projects through the generic boundary (record F6).
    with pytest.raises(ValueError) as raised:
        read_layer(store, "fdi_projects")
    assert raised.value.args[0] == "fdi_field_unexpected"
    response = client.get("/api/layers/fdi_projects")
    assert response.status_code == 500
    assert set(response.json()) == {"error"}


def test_fdi_project_carries_no_synthetic_origin(service, monkeypatch):
    """Cell 14, FDI project x Synthetic."""
    _fdi_cell(service, monkeypatch, {"provenance": "synthetic"})


def test_fdi_project_carries_no_simulated_origin(service, monkeypatch):
    """Cell 15, FDI project x Simulated."""
    _fdi_cell(service, monkeypatch, {"provenance": "simulated"})


def test_fdi_project_carries_no_estimate(service, monkeypatch):
    """FDI project x an estimate that is not one of the source's own fields."""
    _fdi_cell(service, monkeypatch, _ESTIMATE[0])


def test_fdi_project_carries_no_share(service, monkeypatch):
    """Cell 16, FDI project x share; no share even at zero."""
    _fdi_cell(service, monkeypatch, {"share": Decimal(0)})


def test_fdi_project_carries_no_score(service, monkeypatch):
    """Cell 17, FDI project x score."""
    _fdi_cell(service, monkeypatch, {"score": 5})


def test_public_places_confidence_reaches_no_feature_or_fact(service):
    """Cell 5's named F8 case: the source's own confidence column stays off the wire.

    The fixed read returns a `confidence` column. The marker is the seeded
    `pub_place` row's own value, read from that row and never hardcoded. The
    route's actual behaviour at this head is absence: the builder copies only the
    named feature fields and the fact value is the name or the source's retrieval
    date, so confidence reaches neither feature nor fact.
    """
    client, _ledger, store, _calls = service
    seed_contract_rows(store)
    row = store.tables["pub_place"][0]
    marker = row["confidence"]
    body = read_layer(store, "public_places")
    named = "public_places:" + str(row["place_id"])
    feature = next(f for f in _features(body) if f["feature_id"] == named)
    assert "confidence" not in feature
    assert marker not in list(feature.values())
    for fact in body["facts"]:
        assert "confidence" not in fact
        assert marker not in list(fact.values())
    for name in _SCORED_NAMES:
        assert name not in feature
    text = json.dumps(body, default=str)
    assert "confidence" not in text
    assert str(marker) not in text
    response = client.get("/api/layers/public_places")
    assert response.status_code == 200
    assert "confidence" not in response.text
    assert str(marker) not in response.text


def _lineage_class_case(service, input_class):
    """One F4 case: the gazetteer lineage line's own class refuses the layer."""
    client, _ledger, store, _calls = service
    # The named building keeps its own invented name. The appended digit keeps
    # the row on the fact-build path, where the withheld outcome below is
    # produced; a digit-free name takes the date fallback's direct `chain()`
    # call instead, which raises out of the builder and never withholds.
    store.tables["gazetteer"] = [
        {**row, "name_en": row["name_en"] + " 7"} for row in store.tables["gazetteer"]
    ]
    clean = read_layer(store, "landmarks")
    assert clean["status"] == "ok" and _features(clean)
    store.tables["fact_lineage"] = [
        {**line, "input_class": input_class}
        if line["table_name"] == "gazetteer"
        else line
        for line in store.tables["fact_lineage"]
    ]
    body = read_layer(store, "landmarks")
    assert _features(body) == []
    assert body["payload"]["withheld"] == [{"reason_key": "lineage_class_invalid"}]
    response = client.get("/api/layers/landmarks")
    assert response.status_code == 200
    assert _features(response.json()) == []
    assert response.json()["payload"]["withheld"] == [
        {"reason_key": "lineage_class_invalid"}
    ]


def test_landmarks_withhold_a_synthetic_lineage_class(service):
    """F4 case synthetic: `input_class` "synthetic" on the gazetteer lineage line.

    Both refusal sites of the same value are named (ruling L-2359): (1) the
    `validate_chain` inside `chain`, reached from `LayerRead.checked` with the
    reason preserved by `reason(error)`; and (2) the second `validate_chain` in
    `checked`, returned as `closed_code(broken, "chain_refused")`. Each site
    planted alone still refuses; only both together let the feature appear.
    """
    _lineage_class_case(service, "synthetic")


def test_landmarks_withhold_a_simulated_lineage_class(service):
    """F4 case simulated: `input_class` "simulated" on the gazetteer lineage line.

    Both refusal sites are the ones the synthetic case names (ruling L-2359).
    """
    _lineage_class_case(service, "simulated")
