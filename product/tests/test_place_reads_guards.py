"""Planted producer and projection faults still withhold every unbound fact."""

from dataclasses import replace

from product.tests.test_place_reads import district_tables, mounted_memory
from product.tests.test_tools_http import service as service

from eii_core.facts import Fact
from eii_product.api.results import PublicResult
from eii_product.tools.public_context_tools import CARD_MODELS, run_card


def failure(call):
    try:
        call()
    except Exception as error:
        return type(error).__name__, str(error)
    return "returned", ""


def inputs(service):
    assert "district_compare" in CARD_MODELS
    _client, _ledger, store, _calls = service
    keys = district_tables(store)
    result = run_card(
        store, "district_compare", {"districts": keys, "kind": "cafes"}, None
    )
    count_id = result.payload["entries"][0]["listed"]["fact_id"]
    fact = next(f for f in result.facts if f.fact_id == count_id)
    return store, result, fact, mounted_memory(store)


def test_t8_plain_result_cannot_supply_unbound_place_facts(service):
    _store, result, _fact, mount = inputs(service)
    plain = PublicResult(
        result.tool, result.status, result.release_id, result.payload, result.facts
    )
    assert failure(lambda: mount.prepare_card(plain)) == ("ValueError", "chain_refused")
    assert mount.emitted == {}
    empty = PublicResult(
        result.tool, "NO_DATA", result.release_id, reason="missing_input"
    )
    mount.prepare_card(empty)()
    assert mount.emitted == {}


def test_t8_missing_binding_refuses_before_any_admission(service):
    _store, result, _fact, mount = inputs(service)
    changed = replace(result, bindings={})
    assert failure(lambda: mount.prepare_card(changed)) == (
        "ValueError",
        "chain_refused",
    )
    assert mount.emitted == {}


def test_t8_runtime_reference_must_match_its_checked_inputs(service):
    _store, result, fact, mount = inputs(service)
    changed_fact = Fact.model_validate(
        {**fact.model_dump(), "lineage_ref": "lin_pub_place_wrong"}
    )
    changed = replace(
        result,
        facts=tuple(
            changed_fact if f.fact_id == fact.fact_id else f for f in result.facts
        ),
    )
    assert failure(lambda: mount.prepare_card(changed)) == (
        "ValueError",
        "chain_refused",
    )
    assert mount.emitted == {}


def test_t8_missing_verified_input_row_refuses(service):
    _store, result, _fact, mount = inputs(service)
    mount.rows["fact_lineage"] = [
        row
        for row in mount.rows["fact_lineage"]
        if row["table_name"] != "pub_place_fsq"
    ]
    assert failure(lambda: mount.prepare_card(result)) == (
        "ValueError",
        "chain_refused",
    )


def test_t8_a_cached_projection_cannot_drop_the_selected_source(service):
    from eii_product.api.release import _TableProjection

    _store, result, fact, mount = inputs(service)
    mount.prepare_card(result)()
    binding = mount.emitted[fact.fact_id][1]
    line = next(
        row
        for row in mount.rows["fact_lineage"]
        if row["table_name"] == "pub_place_fsq"
    )
    projection = mount._table_projection(line["lineage_id"], mount.summary())
    dropped = _TableProjection(projection.lineage, [])
    tables = {line["lineage_id"]: dropped}
    assert failure(
        lambda: mount._project_place_read(fact, binding, mount.summary(), tables)
    ) == ("ValueError", "chain_refused")


def test_t8_empty_runtime_input_chain_refuses(service):
    _store, result, fact, mount = inputs(service)
    from eii_product.api.release import _PlaceReadBinding
    from eii_product.tools.place_reads import ReadBinding, runtime_ref

    original = result.bindings[fact.fact_id]
    empty = ReadBinding(original.metric, original.qualifiers, (), original.method)
    changed = Fact.model_validate(
        {**fact.model_dump(), "lineage_ref": runtime_ref(empty)}
    )
    binding = _PlaceReadBinding(
        metricKey=original.metric,
        qualifiers=dict(original.qualifiers),
        inputs=(),
        method=original.method,
    )
    assert failure(lambda: mount.project(changed, binding)) == (
        "ValueError",
        "chain_refused",
    )


def test_t8_failed_count_fact_builder_is_a_closed_refusal(service, monkeypatch):
    from eii_product.api.public_layers import LayerRead

    store, _result, _fact, _mount = inputs(service)
    original = LayerRead.fact

    def withheld(self, table, metric, *args, **kwargs):
        return (
            None
            if metric == "listed_place_count"
            else original(self, table, metric, *args, **kwargs)
        )

    monkeypatch.setattr(LayerRead, "fact", withheld)

    def call():
        return run_card(
            store,
            "district_compare",
            {"districts": ["INVENTED-A"], "kind": "cafes"},
            None,
        )

    assert failure(call) == ("ValueError", "chain_refused")
