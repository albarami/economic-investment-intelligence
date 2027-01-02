"""S3-T12 box 12: the commerce register's establishment points (`company_points`).

Invented register rows only (the cards fixture); no register file is read.
The plants put a wage, a labour or residence detail, a Simulated figure and a
Synthetic figure other than `employee_count` on a point, a label or a card;
each is refused before emission.
"""

import json
from copy import deepcopy
from hashlib import sha256

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st
from product.tests.test_mounted_release_http import loaded as loaded
from product.tests.test_mounted_release_http import mounted as mounted
from product.tests.test_mounted_release_http import unasked as unasked
from product.tests.test_tools_http import CardStore
from product.tests.test_tools_http import service as service
from public_release_fixture import _cards_tables, invented_register_cards

from eii_core.facts import Fact, validate_chain
from eii_product.api.public_layers import (
    COMPANY_ABSENT_REASON,
    METRICS,
    TABLES,
    CompanyPointRefusal,
    LayerRead,
    read_layer,
    seal_company_points,
)
from eii_product.api.results import wire_fact
from eii_product.store.protocol import QueryResult
from eii_product.store.registry import PACKAGED
from eii_product.tools.registry import public_layer_descriptors


def _body(store=None):
    return read_layer(store or CardStore(), "company_points")


def _seal(body, store=None):
    return seal_company_points(body, store or CardStore())


def test_company_points_served_from_registered_cell(service):
    import h3

    client, ledger, store, _calls = service
    response = client.get("/api/layers/company_points")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    layer = body["payload"]["layers"][0]
    assert layer["key"] == "company_points"
    held = [
        r
        for r in store.tables["pub_register_company"]
        if r["registered_cell"] is not None
    ]
    assert len(layer["features"]) == len(held) == 1
    feature = layer["features"][0]
    lat, lon = h3.cell_to_latlng(h3.int_to_str(held[0]["registered_cell"]))
    assert feature["position"] == [lon, lat]
    assert feature["geometry_kind"] == "point"
    assert feature["subject"] == "business"
    assert feature["provenance"] == "public"
    assert feature["metric_key"] == "register_company_point"
    assert "words" not in feature and "label_key" not in feature
    for row in store.tables["pub_register_company"]:
        _assert_registration_scope(body, row)
    for item in body["facts"]:
        fact = Fact.model_validate_json(json.dumps(item))
        assert fact.provenance == "public" and fact.input_classes == ["public"]
        assert (
            validate_chain(
                fact.lineage_ref,
                store.tables["fact_lineage"],
                store.tables["source_registry"],
                numerator_table="pub_register_company",
            )
            is None
        )
    assert ledger.rows() == []


def test_card_shows_published_fields_and_absent_employee_count(service):
    client, *_ = service
    body = client.get("/api/layers/company_points").json()
    feature = body["payload"]["layers"][0]["features"][0]
    cards = body["payload"]["company_cards"]
    assert [card["feature_id"] for card in cards] == [feature["feature_id"]]
    card = cards[0]
    assert set(card) == {"feature_id", "row_id", "fields", "employee_count"}
    assert [field["key"] for field in card["fields"]] == [
        "name_ar",
        "registration_number",
        "establishment_nationality",
        "registered_cell",
        "source_id",
    ]
    # public_only holds no register_company_list: the count is absent, with its
    # reason, never a zero and never a figure.
    assert card["employee_count"] == {
        "state": "absent",
        "reason_key": COMPANY_ABSENT_REASON,
    }


def test_unresolved_cell_is_not_drawn(service):
    client, _ledger, store, _calls = service
    for row in store.tables["pub_register_company"]:
        row["registered_cell"] = None
    body = client.get("/api/layers/company_points").json()
    assert body["status"] == "NO_DATA"
    assert body["payload"]["layers"][0]["features"] == []
    assert body["payload"]["company_cards"] == []


def test_broken_chain_draws_no_point(service):
    client, _ledger, store, _calls = service
    store.tables["fact_lineage"] = [
        r
        for r in store.tables["fact_lineage"]
        if r["table_name"] != "pub_register_company"
    ]
    body = client.get("/api/layers/company_points").json()
    assert body["facts"] == [] and body["payload"]["layers"][0]["features"] == []


def test_success_chain_through_production_fact_chain_route(mounted):
    """Builder-audit item: an invented loaded register, a successful chain read."""
    client, store, rows = mounted
    assert any(r["registered_cell"] is not None for r in rows["pub_register_company"])
    body = client.get("/api/layers/company_points").json()
    assert body["status"] == "ok" and body["facts"]
    fact = body["facts"][0]
    response = client.get("/api/facts/" + fact["fact_id"] + "/lineage")
    assert response.status_code == 200
    chain = response.json()
    assert chain["lineage"]["tableName"] == "pub_register_company"
    assert chain["binding"]["metricKey"] == "register_company_point"
    assert chain["release_id"] == store.release_id
    assert chain["sources"] and all(
        source["inputClass"] == "public" for source in chain["sources"]
    )


# Plants. Each one is refused by the seal that every response passes through.
def _plant_card_field(body, key):
    body["payload"]["company_cards"][0]["fields"].append(
        {"key": key, "segments": [{"kind": "plain", "text": "INVENTED"}]}
    )


def _plant_feature_words(body, key):
    body["payload"]["layers"][0]["features"][0]["words"] = {key: "INVENTED"}


def _plant_fact_provenance(body, provenance, metric):
    fact = deepcopy(body["facts"][0])
    fact["provenance"] = provenance
    fact["input_classes"] = [provenance]
    fact["fact_id"] = "f_" + "c" * 32
    body["facts"].append(fact)
    body["payload"]["layers"][0]["features"][0]["metric_key"] = metric
    body["payload"]["layers"][0]["features"][0]["fact_id"] = fact["fact_id"]


PLANTS = {
    "wage_on_card": lambda b: _plant_card_field(b, "wage"),
    "wage_bill_on_point": lambda b: _plant_feature_words(b, "wage_bill"),
    "occupation_on_card": lambda b: _plant_card_field(b, "occupation"),
    "residence_on_label": lambda b: b["payload"]["layers"][0]["features"][0].update(
        label_key="residence"
    ),
    "home_municipality_on_point": lambda b: _plant_feature_words(
        b, "home_municipality"
    ),
    "simulated_figure": lambda b: _plant_fact_provenance(
        b, "simulated", "register_company_point"
    ),
    "synthetic_other_than_employee_count": lambda b: _plant_fact_provenance(
        b, "synthetic", "employees"
    ),
    "synthetic_feature_provenance": lambda b: b["payload"]["layers"][0]["features"][
        0
    ].update(provenance="synthetic"),
    "released_count_in_public_only": lambda b: b["payload"]["company_cards"][0].update(
        employee_count={"state": "released", "value": 7}
    ),
    "zero_for_absent_count": lambda b: b["payload"]["company_cards"][0].update(
        employee_count={
            "state": "absent",
            "reason_key": COMPANY_ABSENT_REASON,
            "value": 0,
        }
    ),
}


def test_seal_passes_the_clean_body():
    body = _body()
    assert _seal(deepcopy(body)) == body


@pytest.mark.parametrize("plant", sorted(PLANTS))
def test_planted_violation_is_refused(plant):
    body = _body()
    PLANTS[plant](body)
    with pytest.raises(CompanyPointRefusal):
        _seal(body)


def test_descriptor_declares_every_query_the_reader_runs():
    descriptor = next(
        d for d in public_layer_descriptors() if d.key == "layer:company_points"
    )
    assert descriptor.queries == (
        "layer_company_points",
        "public_release_manifest",
        "public_lineage_for_table",
        "sector_facts_sources",
    )


def test_parity_inventory_holds_exactly_the_traced_reads():
    """An omitted query in the parity inventory is refused (traced, not declared)."""
    from live_public_playbook import public_query_names

    from eii_product.store.parity import TracingStore

    found: list[str] = []
    read_layer(TracingStore(CardStore(), found), "company_points")
    descriptor = next(
        d for d in public_layer_descriptors() if d.key == "layer:company_points"
    )
    assert set(found) == set(descriptor.queries)
    assert set(found) <= set(public_query_names())


# Review round 2. F1: the card is closed at every nesting level. F2: a card
# reference binds a fact the response carries. F3: the production read seals.
def _card(body):
    return body["payload"]["company_cards"][0]


def _field(body):
    return _card(body)["fields"][0]


def _segment(body):
    return _field(body)["segments"][0]


def _reference(record, value="INVENTED 7", kind="published_text"):
    return {
        "kind": "reference",
        "referenceKind": kind,
        "value": value,
        "recordId": record,
    }


NESTED_PLANTS = {
    "nested_wage_key_in_field": lambda b: _field(b).update(wage="INVENTED"),
    "nested_unknown_key_in_field": lambda b: _field(b).update(note="INVENTED"),
    "nested_wage_key_in_segment": lambda b: _segment(b).update(wage="INVENTED"),
    "nested_unknown_key_in_segment": lambda b: _segment(b).update(note="INVENTED"),
    "nested_object_as_segment_text": lambda b: _segment(b).update(
        text={"wage": "INVENTED"}
    ),
    "nested_object_as_row_id": lambda b: _card(b).update(row_id={"wage": "INVENTED"}),
    "nested_object_as_feature_id": lambda b: _card(b).update(
        feature_id={"wage": "INVENTED"}
    ),
    "text_beside_segments": lambda b: _field(b).update(text="INVENTED"),
    "segments_not_a_list": lambda b: _field(b).update(segments={"wage": "INVENTED"}),
    "field_without_segments": lambda b: _field(b).update(segments=[]),
    "fields_not_a_list": lambda b: _card(b).update(
        fields={"key": "establishment_nationality", "wage": "INVENTED"}
    ),
    "unknown_segment_kind": lambda b: _segment(b).update(kind="wage"),
    "nested_object_as_segment_kind": lambda b: _segment(b).update(
        kind={"wage": "INVENTED"}
    ),
    "numeral_in_plain_segment": lambda b: _segment(b).update(text="INVENTED 7"),
    "reference_with_absent_fact": lambda b: _field(b).update(
        segments=[_reference("f_" + "d" * 32)]
    ),
    "reference_to_the_feature_not_a_fact": lambda b: _field(b).update(
        segments=[_reference(_card(b)["feature_id"])]
    ),
    "reference_value_differs_from_its_fact": lambda b: _field(b).update(
        segments=[
            _reference(b["facts"][0]["fact_id"], "1999-01-01", b["facts"][0]["unit"])
        ]
    ),
    "reference_kind_differs_from_its_fact": lambda b: _field(b).update(
        segments=[_reference(b["facts"][0]["fact_id"], str(b["facts"][0]["value"]))]
    ),
    "reference_with_nested_wage_key": lambda b: _field(b).update(
        segments=[
            dict(
                _reference(
                    b["facts"][0]["fact_id"],
                    str(b["facts"][0]["value"]),
                    b["facts"][0]["unit"],
                ),
                wage="INVENTED",
            )
        ]
    ),
}


def _point(body):
    return body["payload"]["layers"][0]["features"][0]


@pytest.mark.parametrize(
    "position",
    [
        [],
        [1.0],
        [1.0, 2.0, 3.0],
        None,
        (1.0, 2.0),
        "ab",
        {"a": 1.0, "b": 2.0},
        [True, 2.0],
        [1, 2.0],
        [1.0, {"wage": "INVENTED"}],
    ],
)
def test_malformed_point_position_has_specific_refusal(position):
    body = _body()
    _point(body)["position"] = position
    with pytest.raises(CompanyPointRefusal, match=r"^detail_on_point$"):
        _seal(body)


# Each example reads the whole layer and seals it: the time says how busy the
# machine is, and nothing about the position (OI-621).
@settings(deadline=None)
@given(
    st.one_of(
        st.recursive(
            st.none() | st.booleans() | st.integers() | st.floats() | st.text(),
            lambda child: st.lists(child) | st.dictionaries(st.text(), child),
        ),
        st.tuples(st.floats(), st.floats()),
        st.lists(st.floats()),
    )
)
@example([0.0, 0.0])
@example([float("inf"), float("nan")])
@example([-0.0, 1.0])
def test_position_contract_over_json_values(position):
    body = _body()
    _point(body)["position"] = position
    valid = (
        isinstance(position, list)
        and len(position) == 2
        and all(type(value) is float for value in position)
    )
    if valid:
        assert _seal(body) is body
    else:
        with pytest.raises(CompanyPointRefusal, match=r"^detail_on_point$"):
            _seal(body)


# The same closure on the point: every value is a string, the position a pair.
NESTED_PLANTS.update(
    {
        "nested_object_as_point_source": lambda b: _point(b).update(
            source_id={"wage": "INVENTED"}
        ),
        "nested_object_as_point_fact": lambda b: _point(b).update(
            fact_id={"wage": "INVENTED"}
        ),
        "nested_object_in_point_position": lambda b: _point(b).update(
            position=[*_point(b)["position"], {"wage": "INVENTED"}]
        ),
        "nested_object_as_point_position": lambda b: _point(b).update(
            position={"wage": "INVENTED"}
        ),
    }
)


@pytest.mark.parametrize("plant", sorted(NESTED_PLANTS))
def test_nested_plant_is_refused(plant):
    body = _body()
    NESTED_PLANTS[plant](body)
    with pytest.raises(CompanyPointRefusal):
        _seal(body)


def test_seal_passes_a_reference_bound_to_a_carried_fact():
    """The refusals above are of the unbound reference, not of every reference."""
    body = _body()
    fact = body["facts"][0]
    _field(body).update(
        segments=[_reference(fact["fact_id"], str(fact["value"]), fact["unit"])]
    )
    assert _seal(deepcopy(body)) == body


# Review round 3 (F2, server tier). A wire fact names no table and no metric:
# its table is its lineage and its metric key is held by its identifier. A
# reference binds only a fact of the `company_points` entry's table and metric.
def _carried(body, table, metric, code):
    """Another Public fact in the response, of the first fact's unit and value."""
    first = body["facts"][0]
    fact = LayerRead(CardStore(), "company_points").fact(
        table, metric, first["value"], first["unit"], first["period"], code
    )
    assert fact is not None and fact.fact_id != first["fact_id"]
    carried = wire_fact(fact)
    assert (carried["unit"], carried["value"]) == (first["unit"], first["value"])
    assert carried["provenance"] == "public" and carried["input_classes"] == ["public"]
    body["facts"].append(carried)
    return carried, first


def _carry(body, table, metric, code):
    """The same further fact, named by a card reference."""
    carried, first = _carried(body, table, metric, code)
    _field(body).update(
        segments=[
            _reference(carried["fact_id"], str(carried["value"]), carried["unit"])
        ]
    )
    return carried, first


def test_reference_to_a_public_fact_of_another_table_is_refused():
    body = _body()
    # The entry's own metric on an invented further point: only the table differs.
    carried, first = _carry(
        body, "pub_place", METRICS["company_points"], "feature:company-invented"
    )
    assert TABLES["company_points"] != "pub_place"
    assert carried["lineage_ref"] != first["lineage_ref"]
    with pytest.raises(CompanyPointRefusal) as refusal:
        _seal(body)
    assert refusal.value.reason == "card_reference_unbound"


def test_reference_to_a_public_fact_of_another_metric_is_refused():
    body = _body()
    # The entry's own table, period and point: only the metric differs.
    carried, first = _carry(
        body,
        TABLES["company_points"],
        "landmark_name",
        body["facts"][0]["geography"]["public_code"],
    )
    assert METRICS["company_points"] != "landmark_name"
    assert carried["lineage_ref"] == first["lineage_ref"]
    assert carried["geography"] == first["geography"]
    with pytest.raises(CompanyPointRefusal) as refusal:
        _seal(body)
    assert refusal.value.reason == "card_reference_unbound"


def test_reference_is_refused_when_the_register_chain_is_broken():
    """Without the register's lineage no fact is of the entry's table."""
    body = _body()
    fact = body["facts"][0]
    _field(body).update(
        segments=[_reference(fact["fact_id"], str(fact["value"]), fact["unit"])]
    )
    store = CardStore()
    store.tables["fact_lineage"] = [
        r
        for r in store.tables["fact_lineage"]
        if r["table_name"] != TABLES["company_points"]
    ]
    with pytest.raises(CompanyPointRefusal) as refusal:
        _seal(body, store)
    assert refusal.value.reason == "card_reference_unbound"


def _planted_builder(monkeypatch):
    import eii_product.api.public_layers as module

    clean = module.company_points

    def planted(ctx):
        body = clean(ctx)
        _plant_card_field(body, "wage")
        return body

    monkeypatch.setattr(module, "company_points", planted)


def test_production_read_seals_the_builders_body(monkeypatch):
    """F3: the read every production caller uses refuses what the seal refuses."""
    _planted_builder(monkeypatch)
    with pytest.raises(CompanyPointRefusal):
        read_layer(CardStore(), "company_points")


def test_route_refuses_an_unsealed_body(service, monkeypatch):
    client, *_ = service
    assert client.get("/api/layers/company_points").status_code == 200
    _planted_builder(monkeypatch)
    response = client.get("/api/layers/company_points")
    assert response.status_code == 500
    assert "wage" not in response.text and "INVENTED" not in response.text


def test_layer_descriptor_refuses_an_unsealed_body(monkeypatch):
    _planted_builder(monkeypatch)
    descriptor = next(
        d for d in public_layer_descriptors() if d.key == "layer:company_points"
    )
    with pytest.raises(CompanyPointRefusal):
        descriptor.run(CardStore(), {})


def test_digit_bearing_card_field_is_refused_by_the_production_read(
    service, monkeypatch, caplog
):
    """T6. Keep the numeral and remove exactly its carried binding."""
    import eii_product.api.public_layers as module

    client, ledger, store, _calls = service
    for row in store.tables["pub_register_company"]:
        row["establishment_nationality"] = "INVENTED 7 nationality"
    response = client.get("/api/layers/company_points")
    assert response.status_code == 200
    body = response.json()
    segment = _only_segment(_card(body), "establishment_nationality")
    assert segment["value"] == "INVENTED 7 nationality"
    assert _bound_fact(body, segment)["value"] == segment["value"]
    clean = module.company_points

    def missing(ctx):
        built = clean(ctx)
        built["facts"].remove(_bound_fact(built, segment))
        return built

    monkeypatch.setattr(module, "company_points", missing)
    with pytest.raises(CompanyPointRefusal) as refusal:
        read_layer(store, "company_points")
    assert refusal.value.reason == "card_reference_unbound"
    response = client.get("/api/layers/company_points")
    assert response.status_code == 500
    assert "INVENTED 7" not in response.text
    assert ledger.rows() == []
    for row in store.tables["pub_register_company"]:
        assert row["registration_number"] not in response.text + caplog.text


# Review round 4 (server tier, rules 7 and 19). A point's `fact_id` is held to
# the same binding as a card reference: a carried fact of the entry's own table
# and metric. Each case leaves the point's own metric key and provenance clean.
def test_point_whose_fact_is_not_carried_is_refused():
    body = _body()
    carried = {fact["fact_id"] for fact in body["facts"]}
    _point(body).update(fact_id="fact:invented-not-carried")
    assert _point(body)["fact_id"] not in carried
    with pytest.raises(CompanyPointRefusal) as refusal:
        _seal(body)
    assert refusal.value.reason == "point_fact_unbound"


def test_point_that_names_no_fact_is_refused():
    body = _body()
    del _point(body)["fact_id"]
    with pytest.raises(CompanyPointRefusal) as refusal:
        _seal(body)
    assert refusal.value.reason == "point_fact_unbound"


def test_point_naming_a_public_fact_of_another_table_is_refused():
    body = _body()
    carried, first = _carried(
        body, "pub_place", METRICS["company_points"], "feature:company-invented"
    )
    assert TABLES["company_points"] != "pub_place"
    assert carried["lineage_ref"] != first["lineage_ref"]
    _point(body).update(fact_id=carried["fact_id"])
    with pytest.raises(CompanyPointRefusal) as refusal:
        _seal(body)
    assert refusal.value.reason == "point_fact_unbound"


def test_point_naming_a_public_fact_of_another_metric_is_refused():
    body = _body()
    carried, first = _carried(
        body,
        TABLES["company_points"],
        "landmark_name",
        body["facts"][0]["geography"]["public_code"],
    )
    assert METRICS["company_points"] != "landmark_name"
    assert carried["lineage_ref"] == first["lineage_ref"]
    _point(body).update(fact_id=carried["fact_id"])
    with pytest.raises(CompanyPointRefusal) as refusal:
        _seal(body)
    assert refusal.value.reason == "point_fact_unbound"


def test_point_is_refused_when_the_register_chain_is_broken():
    """Without the register's lineage no point's fact is of the entry's table."""
    store = CardStore()
    store.tables["fact_lineage"] = [
        r
        for r in store.tables["fact_lineage"]
        if r["table_name"] != TABLES["company_points"]
    ]
    with pytest.raises(CompanyPointRefusal) as refusal:
        _seal(_body(), store)
    assert refusal.value.reason == "point_fact_unbound"


def test_seal_passes_a_further_carried_fact_no_point_names():
    """The refusals above are of the point's binding, not of the carried fact."""
    body = _body()
    _carried(body, "pub_place", METRICS["company_points"], "feature:company-invented")
    assert _seal(deepcopy(body)) == body


# S3-CPABS: a release whose sealed manifest omits `pub_register_company` must
# answer the same `NO_DATA` envelope with `missing_input` whether the
# register's lineage is absent or retained, and never query the undeclared
# table (retained lineage must not reach it).
class _RegisterlessStore:
    """Drops `pub_register_company` from manifest and lineage reads; records."""

    def __init__(self, store, *, lineage):
        self._lineage = lineage
        self.read = store.fetch  # bound before any patch, so no recursion
        self.engine, self.release_id = store.engine, store.release_id
        self.names: list[str] = []

    def fetch(self, query, params):
        self.names.append(query.name)
        if query.name == "layer_company_points":
            raise AssertionError("undeclared register table queried")
        result = self.read(query, params)
        if query.name == "public_release_manifest" or (
            not self._lineage and query.name == "public_lineage_for_table"
        ):
            index = result.columns.index("table_name")
            return QueryResult(
                result.columns,
                tuple(
                    row for row in result.rows if row[index] != "pub_register_company"
                ),
            )
        return result


def _assert_registerless_no_data(body, traced):
    assert body["status"] == "NO_DATA"
    assert body["facts"] == []
    assert body["payload"]["layers"][0]["features"] == []
    assert body["payload"]["company_cards"] == []
    assert body["payload"]["withheld"] == [{"reason_key": "missing_input"}]
    assert "layer_company_points" not in traced.names


@pytest.mark.parametrize("engine", ["embedded", "in_memory"])
@pytest.mark.parametrize("lineage", ["absent", "retained"])
def test_undeclared_register_answers_no_data_without_its_query(
    mounted, engine, lineage
):
    """The sealed manifest decides before the chain or any register read."""
    store = mounted[1] if engine == "embedded" else CardStore()
    traced = _RegisterlessStore(store, lineage=lineage == "retained")
    _assert_registerless_no_data(read_layer(traced, "company_points"), traced)


@pytest.mark.parametrize("lineage", ["absent", "retained"])
def test_undeclared_register_route_answers_http_200(
    service, unasked, monkeypatch, lineage
):
    """The mounted route returns the envelope, never an internal error."""
    for client, store in ((service[0], service[2]), (unasked[0], unasked[1])):
        traced = _RegisterlessStore(store, lineage=lineage == "retained")
        with monkeypatch.context() as patch:
            patch.setattr(store, "fetch", traced.fetch)
            response = client.get("/api/layers/company_points")
        assert response.status_code == 200
        _assert_registerless_no_data(response.json(), traced)


def test_declared_register_table_failure_is_unchanged(service, monkeypatch):
    """Only the manifest check is new: a declared table's failure still 500s."""
    client, _ledger, store, _calls = service
    fetch = store.fetch

    def failed(query, params):
        if query.name == "layer_company_points":
            raise RuntimeError("INVENTED-missing-table")
        return fetch(query, params)

    monkeypatch.setattr(store, "fetch", failed)
    response = client.get("/api/layers/company_points")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL"
    assert "INVENTED-missing-table" not in response.text


def test_source_credit():
    store = CardStore()
    body = _body(store)
    source_id = _point(body)["source_id"]
    original = next(
        row for row in store.tables["source_registry"] if row["source_id"] == source_id
    )
    sent = next(
        row for row in body["payload"]["sources"] if row["sourceId"] == source_id
    )
    assert sent["datasetOrPage"] == original["title"]
    assert sent["licenceOrTerms"] == original["licence"]
    assert sent["licenceBasis"] == original["licence_basis"]
    assert sent["termsWords"] == original["terms_words"]
    assert sent["termsReadOn"] == original["terms_read_on"]
    assert sent["retrievalDate"] == str(original["retrieved_on"])
    assert sent["publisher"] == [{"kind": "plain", "text": original["publisher"]}]
    assert sent["attribution"] == [{"kind": "plain", "text": original["title"]}]


def _plant_carried_provenance(body, metric, provenance):
    # Start with a valid further fact. The original compound plants also
    # change the point binding, which could mask the reason for refusal.
    carried, _ = _carried(
        body, TABLES["company_points"], metric, "feature:company-extra"
    )
    assert _seal(body) is body
    carried["provenance"] = provenance


_EXACT_PLANTS = {
    **PLANTS,
    **NESTED_PLANTS,
    "extra_point": lambda b: _point(b).update(wage="INVENTED"),
    "extra_card": lambda b: _card(b).update(wage="INVENTED"),
    "personal_field": lambda b: _field(b).update(key="person_name"),
    "simulated_fact_only": lambda b: b["facts"][0].update(provenance="simulated"),
    "synthetic_input_only": lambda b: b["facts"][0].update(input_classes=["synthetic"]),
    "simulated_point_only": lambda b: _point(b).update(provenance="simulated"),
    "simulated_figure": lambda b: _plant_carried_provenance(
        b, "register_company_point", "simulated"
    ),
    "synthetic_other_than_employee_count": lambda b: _plant_carried_provenance(
        b, "employees", "synthetic"
    ),
    "point_metric": lambda b: _point(b).update(metric_key="wage"),
    "point_subject": lambda b: _point(b).update(subject="place"),
    "point_geometry": lambda b: _point(b).update(geometry_kind="fill"),
    "wrong_reason": lambda b: _card(b)["employee_count"].update(reason_key="other"),
    "wrong_state": lambda b: _card(b)["employee_count"].update(state="shown"),
    "count_value": lambda b: _card(b)["employee_count"].update(value=7),
    "row_shape": lambda b: b["payload"].update(company_cards=[None]),
    "field_shape": lambda b: _card(b).update(fields=[None]),
    "segment_shape": lambda b: _field(b).update(segments=[None]),
    "digit_plain_ar": lambda b: _segment(b).update(text="\u0667"),
}

_CASES_BY_REASON = {
    "detail_on_card": (
        "extra_card",
        "field_shape",
        "field_without_segments",
        "fields_not_a_list",
        "nested_object_as_feature_id",
        "nested_object_as_row_id",
        "nested_object_as_segment_kind",
        "nested_object_as_segment_text",
        "nested_unknown_key_in_field",
        "nested_unknown_key_in_segment",
        "nested_wage_key_in_field",
        "nested_wage_key_in_segment",
        "occupation_on_card",
        "personal_field",
        "reference_with_nested_wage_key",
        "row_shape",
        "segment_shape",
        "segments_not_a_list",
        "text_beside_segments",
        "unknown_segment_kind",
        "wage_on_card",
    ),
    "not_public": (
        "point_geometry",
        "point_metric",
        "point_subject",
        "simulated_fact_only",
        "simulated_figure",
        "simulated_point_only",
        "synthetic_feature_provenance",
        "synthetic_input_only",
        "synthetic_other_than_employee_count",
    ),
    "detail_on_point": (
        "extra_point",
        "home_municipality_on_point",
        "nested_object_as_point_fact",
        "nested_object_as_point_position",
        "nested_object_as_point_source",
        "nested_object_in_point_position",
        "residence_on_label",
        "wage_bill_on_point",
    ),
    "employee_count_not_released": (
        "count_value",
        "released_count_in_public_only",
        "wrong_reason",
        "wrong_state",
        "zero_for_absent_count",
    ),
    "numeral_in_plain_segment": (
        "digit_plain_ar",
        "numeral_in_plain_segment",
    ),
    "card_reference_unbound": (
        "reference_kind_differs_from_its_fact",
        "reference_to_the_feature_not_a_fact",
        "reference_value_differs_from_its_fact",
        "reference_with_absent_fact",
    ),
}


@pytest.mark.parametrize(
    ("key", "expected"),
    [
        pytest.param(key, reason, id=key)
        for reason, keys in _CASES_BY_REASON.items()
        for key in keys
    ],
)
def test_exact_refusal(key, expected):
    body = _body()
    _EXACT_PLANTS[key](body)
    with pytest.raises(CompanyPointRefusal) as exc:
        _seal(body)
    assert exc.value.reason == expected


# S3-T12 box 6, cells 11 to 13: an estimate, a share and a score on an INVENTED
# Business. Each point field is decimal text: the seal separately refuses a
# non-string point field with the same reason, so the text form keeps the key
# guard the refusing one.
def _planted_point_field(monkeypatch, key, value):
    """Wrap the real builder and add one point field, as `_planted_builder` does."""
    import eii_product.api.public_layers as module

    clean = module.company_points

    def planted(ctx):
        body = clean(ctx)
        _point(body).update({key: value})
        return body

    monkeypatch.setattr(module, "company_points", planted)


def _body_tokens(node):
    """Every key and scalar of a decoded body, so a marker is matched whole."""
    if isinstance(node, dict):
        return list(node) + [
            token for value in node.values() for token in _body_tokens(value)
        ]
    if isinstance(node, list):
        return [token for value in node for token in _body_tokens(value)]
    return [node]


def _named_business_cell(service, monkeypatch, key, value):
    """One box 6 business cell: the seal's key guard refuses the added field."""
    client, *_ = service
    assert client.get("/api/layers/company_points").status_code == 200
    _planted_point_field(monkeypatch, key, value)
    with pytest.raises(CompanyPointRefusal) as refusal:
        read_layer(CardStore(), "company_points")
    assert refusal.value.reason == "detail_on_point"
    response = client.get("/api/layers/company_points")
    assert response.status_code == 500
    body = response.json()
    # No returned point at all, so neither the marker nor an invented name sits
    # on one. A bare "0" or "5" occurs inside the opaque `error_id`, so the value
    # is matched as a whole token of the decoded body and the field name as text.
    assert set(body) == {"error"}
    tokens = _body_tokens(body)
    assert key not in tokens and value not in tokens
    assert key not in response.text and "INVENTED" not in response.text


def test_business_point_carries_no_estimate(service, monkeypatch):
    """Cell 11, Business x estimate."""
    _named_business_cell(service, monkeypatch, "estimate_low", "12.5")


def test_business_point_carries_no_share(service, monkeypatch):
    """Cell 12, Business x share; no share even at zero."""
    _named_business_cell(service, monkeypatch, "share", "0")


def test_business_point_carries_no_score(service, monkeypatch):
    """Cell 13, Business x score; no subject proof can exist for this cell."""
    _named_business_cell(service, monkeypatch, "score", "5")


def _both_registers(store):
    rows = invented_register_cards()
    table = "pub_register_company"
    store.tables[table] = rows
    sources = store.tables["source_registry"]
    lines = store.tables["fact_lineage"]
    original = next(line for line in lines if line["table_name"] == table)
    source = next(s for s in sources if s["source_id"] == original["source_id"])
    store.tables["source_registry"] = [
        *sources,
        *[dict(source, source_id=row["source_id"]) for row in rows],
    ]
    store.tables["fact_lineage"] = [
        *[line for line in lines if line["table_name"] != table],
        *[dict(original, source_id=row["source_id"]) for row in rows],
    ]
    return rows


def _own_card(body, row):
    token = sha256(row["registration_number"].encode()).hexdigest()[:16]
    cards = [
        card
        for card in body["payload"]["company_cards"]
        if card["feature_id"] == "company_points:" + token
    ]
    assert len(cards) == 1
    assert cards[0]["row_id"] == "company-" + token
    return cards[0]


def _only_segment(card, key):
    fields = [field for field in card["fields"] if field["key"] == key]
    assert len(fields) == 1
    assert len(fields[0]["segments"]) == 1
    return fields[0]["segments"][0]


def _bound_fact(body, segment):
    matches = [f for f in body["facts"] if f["fact_id"] == segment["recordId"]]
    assert len(matches) == 1
    return matches[0]


@pytest.mark.parametrize("index", [0, 1], ids=["establishments", "financial_centre"])
def test_all_published_fields_in_source_order(service, index):
    client, _ledger, store, _calls = service
    row = _both_registers(store)[index]
    assert row["branches"] is None
    response = client.get("/api/layers/company_points")
    assert response.status_code == 200
    body = response.json()
    assert len(body["payload"]["company_cards"]) == 2
    card = _own_card(body, row)
    expected = [key for key, value in row.items() if value is not None]
    assert [field["key"] for field in card["fields"]] == expected
    for key in expected:
        value = str(row[key])
        part = _only_segment(card, key)
        if not any(c.isdigit() for c in value):
            assert part == {"kind": "plain", "text": value}
            continue
        assert part["kind"] == "reference"
        fact = _bound_fact(body, part)
        assert fact["value"] == part["value"] == value
        assert fact["unit"] == part["referenceKind"] == "published_text"
        assert fact["geography"]["public_code"] == f"feature:{card['row_id']}:{key}"
        assert fact["provenance"] == "public"
        assert (
            validate_chain(
                fact["lineage_ref"],
                store.tables["fact_lineage"],
                store.tables["source_registry"],
                numerator_table="pub_register_company",
            )
            is None
        )


@pytest.mark.parametrize(
    "key",
    [
        "person_name",
        "person_name_en",
        "person_name_ar",
        "owner_name",
        "owner_name_en",
        "owner_name_ar",
    ],
)
def test_person_name_is_excluded(key):
    body = _body()
    _plant_card_field(body, key)
    with pytest.raises(CompanyPointRefusal, match=r"^detail_on_card$"):
        _seal(body)


def test_absent_count_envelope_in_builder_and_response():
    from eii_product.api.public_layers import company_points

    body = company_points(LayerRead(CardStore(), "company_points"))
    assert _card(body)["employee_count"] == {
        "state": "absent",
        "reason_key": "protected_not_in_public_release",
    }
    assert _seal(deepcopy(body)) == body


@pytest.mark.parametrize("target", [_card, _field])
def test_unlisted_card_key_has_exact_refusal(target):
    body = _body()
    target(body)["unlisted"] = "INVENTED"
    with pytest.raises(CompanyPointRefusal, match=r"^detail_on_card$"):
        _seal(body)


def _assert_registration_scope(body, row):
    # Remove only the two authorised leaves, leaving all other lists, fields,
    # point metadata and even the rest of the same fact in the negative check.
    outside = deepcopy(body)
    number = row["registration_number"]
    if row["registered_cell"] is not None:
        segment = _only_segment(_own_card(outside, row), "registration_number")
        if any(c.isdigit() for c in number):
            assert segment["kind"] == "reference"
            bound = _bound_fact(outside, segment)
            assert bound.pop("value") == segment.pop("value") == number
        else:
            assert segment.pop("text") == number
    assert number not in json.dumps(outside)


def test_registration_only_on_own_card_and_fact(service, caplog):
    client, ledger, store, _calls = service
    rows = _both_registers(store)
    response = client.get("/api/layers/company_points")
    assert response.status_code == 200
    for row in rows:
        _assert_registration_scope(response.json(), row)
        assert row["registration_number"] not in caplog.text
    assert ledger.rows() == []


def test_registration_cannot_borrow_a_different_company_fact():
    store = CardStore()
    first, second = _both_registers(store)
    body = _body(store)
    target = _only_segment(_own_card(body, first), "registration_number")
    target.update(_only_segment(_own_card(body, second), "registration_number"))
    with pytest.raises(CompanyPointRefusal, match=r"^card_reference_unbound$"):
        _seal(body, store)


def test_mounted_field_has_register_binding(mounted):
    client, store, _rows = mounted
    response = client.get("/api/layers/company_points")
    assert response.status_code == 200
    body = response.json()
    part = _only_segment(_card(body), "registered_cell")
    fact = _bound_fact(body, part)
    result = client.get("/api/facts/" + fact["fact_id"] + "/lineage")
    assert result.status_code == 200
    chain = result.json()
    assert chain["lineage"]["tableName"] == "pub_register_company"
    assert chain["binding"]["metricKey"] == "register_company_point"
    assert chain["release_id"] == store.release_id
    assert _point(body)["source_id"] in chain["lineage"]["sourceIds"]


def test_card_fixture_matches_query_and_published_contract():
    columns = next(
        t.columns for t in _cards_tables() if t.name == "pub_register_company"
    )
    query = PACKAGED.get("layer_company_points")
    assert query is not None
    published = tuple(invented_register_cards()[0])
    assert tuple(col.name for col in columns) == published
    assert [(c.name, c.logical_type, c.nullable) for c in columns] == [
        (c.name, c.type_name, c.nullable) for c in query.tables[0].columns
    ]
    returns = {
        "cell": "bigint",
        "int": "bigint",
        "string": "text",
        "decimal(15,12)": "numeric",
    }
    assert [(c.name, c.type_name) for c in query.returns] == [
        (c.name, returns[c.logical_type]) for c in columns
    ]


def test_registration_cannot_move_to_another_point():
    store = CardStore()
    first, second = _both_registers(store)
    body = _body(store)
    target = _own_card(body, first)
    assert _only_segment(target, "registration_number")["kind"] == "reference"
    target["feature_id"] = _own_card(body, second)["feature_id"]
    with pytest.raises(CompanyPointRefusal, match=r"^card_reference_unbound$"):
        _seal(body, store)


def test_unrepresentable_card_numeral_has_no_raw_fallback(service, caplog):
    client, ledger, store, _calls = service
    row = next(r for r in store.tables["pub_register_company"] if r["registered_cell"])
    row["establishment_nationality"] = "INVENTED \u0667"
    with pytest.raises(CompanyPointRefusal, match=r"^card_reference_unbound$"):
        _body(store)
    response = client.get("/api/layers/company_points")
    assert response.status_code == 500
    assert row["establishment_nationality"] not in response.text + caplog.text
    assert row["registration_number"] not in response.text + caplog.text
    assert ledger.rows() == []


def test_scoped_fact_of_another_metric_is_refused():
    store = CardStore()
    body = _body(store)
    part = _only_segment(_card(body), "registered_cell")
    fact = _bound_fact(body, part)
    other = LayerRead(store, "company_points").fact(
        TABLES["company_points"],
        "landmark_name",
        fact["value"],
        fact["unit"],
        fact["period"],
        fact["geography"]["public_code"],
    )
    assert other is not None
    body["facts"].append(wire_fact(other))
    part["recordId"] = other.fact_id
    with pytest.raises(CompanyPointRefusal, match=r"^card_reference_unbound$"):
        _seal(body, store)


def test_unrelated_plain_registration_does_not_belong_to_card():
    body = _body()
    segment = _only_segment(_card(body), "registration_number")
    segment["text"] = "INVENTED-unrelated"
    with pytest.raises(CompanyPointRefusal, match=r"^card_reference_unbound$"):
        _seal(body)


def test_registration_fact_cannot_be_reused_as_another_field():
    store = CardStore()
    row, _ = _both_registers(store)
    body = _body(store)
    card = _own_card(body, row)
    _only_segment(card, "zone").update(_only_segment(card, "registration_number"))
    with pytest.raises(CompanyPointRefusal, match=r"^card_reference_unbound$"):
        _seal(body, store)
