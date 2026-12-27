"""One admission rule for every card: a figure keeps the chain of the table it read.

All rows, sources and figures are invented.
"""

from dataclasses import replace

import pytest
from product.tests.market_reads_support import M1, lineage_row, source_row
from product.tests.pay_reads_support import BothStore, PayStore
from product.tests.residents_reads_support import ResidentsStore
from product.tests.test_licence_changes import ChangeStore, t1_tables
from product.tests.test_market_reads import InventedStore, card, mount_for

from eii_core.facts import METRIC_KEYS
from eii_product.api.release import CARD_TABLES, Artefact, Binding, card_binding

SAME = "SYN-one-publisher"
OTHER = "SYN-other-publisher"
NIGHT = "ntl_blackmarble"  # the monthly files are read under their family word


MEDICAL = {"trade": "medical_equipment"}


def _changes():
    """The publisher marks one cancelled month as a clearing of its list."""
    tables = t1_tables()
    first = min(r["period"] for r in tables["pub_licence_cancelled"])
    tables["pub_licence_cancelled"] = [
        dict(r, bulk_month=r["period"] == first)
        for r in tables["pub_licence_cancelled"]
    ]
    return ChangeStore(tables)


ANSWERS = {
    "imports": (InventedStore, "imports_sheet", {"goods": "medical_equipment"}),
    "licences": (InventedStore, "licence_table", MEDICAL),
    "occupancy": (InventedStore, "hotel_sheet", {"indicator": "occupancy"}),
    "adr": (InventedStore, "hotel_sheet", {"indicator": "adr"}),
    "revpar": (InventedStore, "hotel_sheet", {"indicator": "revpar"}),
    "changes": (_changes, "licence_changes", MEDICAL),
    "changes here": (_changes, "licence_changes", {**MEDICAL, "municipality_code": M1}),
    "residents": (ResidentsStore, "residents_sheet", {}),
    "residents here": (ResidentsStore, "residents_sheet", {"municipality_code": M1}),
    "pay": (PayStore, "pay_sheet", {}),
    "pay of a group": (PayStore, "pay_sheet", {"occupation": "clerks"}),
    # Its last figure is the mean of the other published table of pay.
    "pay beside the other table": (BothStore, "pay_sheet", {}),
}
# The figures whose cards need an area, a venue or a district to answer.
ELSEWHERE = {
    "night_lights_radiance": "pub_night_lights",
    "population_grid_people": "pub_pop_agesex_grid",
    "venue_busyness_index": "pub_venue_busyness",
    "place_listing": "pub_place",
    "district_residents": "pub_census_district",
}


def _answer(name):
    make, tool, args = ANSWERS[name]
    store = make()
    return store, card(store, tool, args)


@pytest.mark.parametrize("name", ANSWERS)
def test_each_answer_is_admitted_and_its_chain_names_the_table_it_read(name):
    store, result = _answer(name)
    mount = mount_for(store)
    mount.prepare_card(result)()
    assert result.facts
    assert set(mount.emitted) == {f.fact_id for f in result.facts}
    for fact in result.facts:
        opened = mount.opened(fact.fact_id, None)
        assert opened["lineage"]["tableName"] == mount.emitted[fact.fact_id][1].table
        assert fact.lineage_ref == "lin_" + opened["lineage"]["tableName"]
        # The declared table is not sent: the page's reader knows three keys.
        assert set(opened["binding"]) == {"metricKey", "presentation", "qualifiers"}


@pytest.mark.parametrize("source", [SAME, OTHER])
@pytest.mark.parametrize("name", ANSWERS)
def test_a_figure_under_another_registered_table_is_refused(name, source):
    """Once a table of the same publication, once one of another publication."""
    store, result = _answer(name)
    own = next(
        r["source_id"]
        for r in store.tables["fact_lineage"]
        if r["lineage_id"] == result.facts[-1].lineage_ref
    )
    source = own if source == SAME else source
    store.tables["pub_invented_table"] = []
    store.tables["fact_lineage"].append(lineage_row("pub_invented_table", source))
    if source != own:
        store.tables["source_registry"].append(source_row(source, "e" * 64))
    last = result.facts[-1]
    moved = last.model_copy(update={"lineage_ref": "lin_pub_invented_table"})
    mount = mount_for(store)
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        mount.prepare_card(replace(result, facts=(*result.facts[:-1], moved)))
    assert mount.emitted == {}
    # The chain itself is whole: without a card's binding it can be opened.
    plain = Binding(metricKey="active_count", qualifiers={})
    assert mount.project(moved, plain)["lineage"]["tableName"] == "pub_invented_table"


def test_the_last_figure_of_pay_beside_the_other_table_is_the_other_tables():
    """The cases above move the last figure of an answer: here it is the mean
    of the other publication, which opens on that publication alone."""
    store, result = _answer("pay beside the other table")
    last = result.facts[-1]
    assert result.bindings[last.fact_id] == {
        "table_code": "wage_act",
        "breakdown_key": "all_activities",
        "period": "2025",
    }
    assert result.bindings[result.facts[0].fact_id]["table_code"] == "wage_occ"
    mount = mount_for(store)
    mount.prepare_card(result)()
    opened = mount.opened(last.fact_id, None)
    assert opened["lineage"]["sourceIds"] == ["wage_act"]
    assert [s["sourceId"] for s in opened["sources"]] == ["wage_act"]
    assert mount.opened(result.facts[0].fact_id, None)["lineage"]["sourceIds"] == [
        "wage_occ"
    ]


def _under_a_file(name):
    """An answer whose last figure names a file of the release as its chain."""
    store, result = _answer(name)
    path, digest = "artefacts/SYN-invented.json", "ab" * 32
    moved = result.facts[-1].model_copy(update={"lineage_ref": "lin_syn_file"})
    mount = mount_for(store)
    file = Artefact(releaseId=store.release_id, path=path, sha256=digest)
    mount.artefacts = (file,)
    mount.artefact_lineages["lin_syn_file"] = [
        {
            "lineage_id": "lin_syn_file",
            "release_id": store.release_id,
            "artefact_path": path,
            "artefact_sha256": digest,
            "method": "invented.file",
            "method_version": "v1",
            "input_class": "public",
            "source_id": store.tables["source_registry"][0]["source_id"],
        }
    ]
    # The chain itself is whole: without a card's binding it can be opened.
    plain = Binding(metricKey="active_count", qualifiers={})
    assert mount.project(moved, plain)["lineage"]["artefactPath"] == path
    return mount, result, moved


@pytest.mark.parametrize("name", ANSWERS)
def test_a_figure_under_a_file_of_the_release_is_refused(name):
    """A card reads tables only."""
    mount, result, moved = _under_a_file(name)
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        mount.prepare_card(replace(result, facts=(*result.facts[:-1], moved)))
    assert mount.emitted == {}


@pytest.mark.parametrize("name", ANSWERS)
def test_a_figure_under_a_file_is_refused_when_it_is_opened(name):
    """The same at a later opening, had such a figure ever been let in."""
    mount, result, moved = _under_a_file(name)
    mount.prepare_card(result)()
    _, declared = mount.emitted[moved.fact_id]
    mount.emitted[moved.fact_id] = (moved, declared)
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        mount.opened(moved.fact_id, None)


@pytest.mark.parametrize("metric", sorted(CARD_TABLES))
def test_each_metric_of_a_card_is_bound_to_its_one_table(metric):
    assert metric in METRIC_KEYS
    store = InventedStore()
    for table in sorted({*CARD_TABLES.values(), "pub_invented_table"}):
        store.tables.setdefault(table, [])
        if not any(r["table_name"] == table for r in store.tables["fact_lineage"]):
            store.tables["fact_lineage"].append(
                lineage_row(table, NIGHT if table == "pub_night_lights" else SAME)
            )
    for source, digit in ((SAME, "f"), (NIGHT, "d")):
        store.tables["source_registry"].append(source_row(source, digit * 64))
    template = card(store, "licence_table", {"trade": "medical_equipment"}).facts[0]
    binding = card_binding(metric, {})
    assert binding.table == CARD_TABLES[metric]
    for table in sorted({*CARD_TABLES.values(), "pub_invented_table"}):
        fact = template.model_copy(update={"lineage_ref": "lin_" + table})
        mount = mount_for(store)
        mount.citations = {
            fact.fact_id: {"rowRetrievalDate": fact.period, "providerUpdatedOn": None}
        }
        if table == CARD_TABLES[metric]:
            mount.prepare([(fact, binding)])()
            assert list(mount.emitted) == [fact.fact_id]
        else:
            with pytest.raises(ValueError, match=r"^chain_refused$"):
                mount.prepare([(fact, binding)])


def test_every_declared_table_is_proved_by_an_answer_or_written_here():
    proved = {}
    for name in ANSWERS:
        store, result = _answer(name)
        mount = mount_for(store)
        mount.prepare_card(result)()
        for fact, binding in mount.emitted.values():
            if result.tool != "residents_sheet":
                proved[binding.metricKey] = fact.lineage_ref.removeprefix("lin_")
    assert {**proved, **ELSEWHERE} == CARD_TABLES


def test_a_metric_without_a_table_never_becomes_a_card_figure():
    with pytest.raises(ValueError, match=r"^metric_unbound$"):
        card_binding("residents_count", {})
    with pytest.raises(ValueError, match=r"^metric_unbound$"):
        card_binding("unlisted", {})
