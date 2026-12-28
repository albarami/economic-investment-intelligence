"""One admission rule for every card: a figure keeps the chain of the table it read.

All rows, sources and figures are invented.
"""

from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st
from product.tests.market_reads_support import M1, lineage_row, source_row
from product.tests.pay_reads_support import BothStore, PayStore
from product.tests.residents_reads_support import ResidentsStore
from product.tests.size_reads_support import HOTELS, SizeStore
from product.tests.test_licence_changes import ChangeStore, t1_tables
from product.tests.test_market_reads import InventedStore, card, mount_for
from product.tests.test_tools_http import CardStore
from product.tests.transit_reads_support import TransitStore
from product.tests.visit_reads_support import VisitStore, centre, museum

from eii_core.facts import METRIC_KEYS
from eii_product.api.release import CARD_TABLES, Artefact, Binding, card_binding

SAME = "SYN-one-publisher"
OTHER = "SYN-other-publisher"
NIGHT = "ntl_blackmarble"  # the monthly files are read under their family word
BUSY = "pub_venue_busyness"
BUSY_METRIC = "venue_busyness_index"
MONDAY = {"place_keys": ["INVENTED-venue-a"], "weekday": "monday"}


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
    "busyness": (CardStore, "venue_busyness", MONDAY),
    "transit": (TransitStore, "transit_sheet", {}),
    "transit of a mode": (TransitStore, "transit_sheet", {"mode": "metro"}),
}
# The business size card, without a choice and with one.
ANSWERS.update(
    {
        "sizes": (SizeStore, "business_size_sheet", {}),
        "sizes of a pair": (
            SizeStore,
            "business_size_sheet",
            {"table_code": HOTELS, "activity": "561"},
        ),
    }
)
# The visits card: the venues of one kind, and one venue with its change.
ANSWERS.update(
    {
        "visits": (VisitStore, "visits_sheet", {"kind": "health_centres"}),
        "visits of a centre": (
            VisitStore,
            "visits_sheet",
            {"kind": "health_centres", "venue_key": centre(2)},
        ),
        "visits of museums": (VisitStore, "visits_sheet", {"kind": "museums"}),
        "visits of a museum": (
            VisitStore,
            "visits_sheet",
            {"kind": "museums", "venue_key": museum(3)},
        ),
    }
)
# Every card but the one whose table its reader names beside the figures.
OTHER_CARDS = [name for name in ANSWERS if name != "busyness"]
# The figures whose cards need an area or a district to answer.
ELSEWHERE = {
    "night_lights_radiance": "pub_night_lights",
    "population_grid_people": "pub_pop_agesex_grid",
    "place_listing": "pub_place_fsq",
    "district_residents": "pub_census_district",
}
# The list holds no table for the busyness figure: its one reader names it.
DECLARED = {**CARD_TABLES, BUSY_METRIC: BUSY}


def _answer(name):
    make, tool, args = ANSWERS[name]
    store = make()
    return store, card(store, tool, args)


def _moved(store, result, source=SAME, table="pub_invented_table"):
    """The last figure of an answer under another table, registered whole."""
    last = result.facts[-1]
    own = next(
        r["source_id"]
        for r in store.tables["fact_lineage"]
        if r["lineage_id"] == last.lineage_ref
    )
    source = own if source == SAME else source
    added = {"fact_lineage": lineage_row(table, source)}
    if source != own:
        added["source_registry"] = source_row(source, "e" * 64)
    for held, row in added.items():
        # The rows of the cards fixture are held as tuples.
        store.tables[held] = [*store.tables[held], row]
    store.tables[table] = []
    return last.model_copy(update={"lineage_ref": "lin_" + table})


def _carrying(result, table):
    """The same answer with this table beside its figures, or with none."""
    carried = replace(result)
    object.__setattr__(carried, "table", table)  # an answer is frozen
    return carried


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
    moved = _moved(store, result, source)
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


@pytest.mark.parametrize("metric", sorted(DECLARED))
def test_each_metric_of_a_card_is_bound_to_its_one_table(metric):
    assert metric in METRIC_KEYS
    store = InventedStore()
    for table in sorted({*DECLARED.values(), "pub_invented_table"}):
        store.tables.setdefault(table, [])
        if not any(r["table_name"] == table for r in store.tables["fact_lineage"]):
            store.tables["fact_lineage"].append(
                lineage_row(table, NIGHT if table == "pub_night_lights" else SAME)
            )
    for source, digit in ((SAME, "f"), (NIGHT, "d")):
        store.tables["source_registry"].append(source_row(source, digit * 64))
    template = card(store, "licence_table", {"trade": "medical_equipment"}).facts[0]
    # Named for the busyness figure alone, as its answer names it.
    binding = card_binding(metric, {}, BUSY if metric == BUSY_METRIC else None)
    assert binding.table == DECLARED[metric]
    for table in sorted({*DECLARED.values(), "pub_invented_table"}):
        fact = template.model_copy(update={"lineage_ref": "lin_" + table})
        mount = mount_for(store)
        mount.citations = {
            fact.fact_id: {"rowRetrievalDate": fact.period, "providerUpdatedOn": None}
        }
        if table == DECLARED[metric]:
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
    assert {**proved, **ELSEWHERE} == DECLARED


def test_a_metric_without_a_table_never_becomes_a_card_figure():
    with pytest.raises(ValueError, match=r"^metric_unbound$"):
        card_binding("residents_count", {})
    with pytest.raises(ValueError, match=r"^metric_unbound$"):
        card_binding("unlisted", {})


def test_the_busyness_figure_is_bound_to_the_table_that_its_reader_named():
    store, result = _answer("busyness")
    assert getattr(result, "table", None) == BUSY
    assert BUSY_METRIC in METRIC_KEYS and BUSY_METRIC not in CARD_TABLES
    mount = mount_for(store)
    mount.prepare_card(result)()
    assert len(mount.emitted) == len(result.facts) == 24
    for fact, binding in mount.emitted.values():
        assert (binding.metricKey, binding.table) == (BUSY_METRIC, result.table)
        assert mount.opened(fact.fact_id, None)["lineage"]["tableName"] == BUSY


def test_the_busyness_figure_under_each_other_table_is_refused():
    """At the admission and at a later opening, under each other chain of the
    invented release; every one of them is whole."""
    store, result = _answer("busyness")
    last = result.facts[-1]
    others = {
        r["lineage_id"]: r["table_name"]
        for r in store.tables["fact_lineage"]
        if r["table_name"] != BUSY
    }
    assert len(others) > 1
    plain = Binding(metricKey="active_count", qualifiers={})
    for ref, table in sorted(others.items()):
        moved = last.model_copy(update={"lineage_ref": ref})
        mount = mount_for(store)
        assert mount.project(moved, plain)["lineage"]["tableName"] == table, ref
        with pytest.raises(ValueError, match=r"^chain_refused$"):
            mount.prepare_card(replace(result, facts=(*result.facts[:-1], moved)))
        assert mount.emitted == {}, ref
        mount.prepare_card(result)()
        mount.emitted[moved.fact_id] = (moved, mount.emitted[moved.fact_id][1])
        with pytest.raises(ValueError, match=r"^chain_refused$"):
            mount.opened(moved.fact_id, None)


@pytest.mark.parametrize("table", [None, ""])
def test_a_busyness_answer_that_names_no_table_is_refused_and_nothing_is_kept(table):
    store, result = _answer("busyness")
    mount = mount_for(store)
    with pytest.raises(ValueError, match=r"^metric_unbound$"):
        mount.prepare_card(_carrying(result, table))
    assert (mount.emitted, mount.citations, mount.answered) == ({}, {}, {})
    with pytest.raises(ValueError, match=r"^metric_unbound$"):
        card_binding(BUSY_METRIC, {}, table)


@pytest.mark.parametrize(
    "table",
    [
        "pub_invented_table",  # of no chain
        "pub_night_lights",  # of another chain of the release
        "lin_" + BUSY,  # the id of its own chain
        BUSY + " ",
        BUSY.upper(),
        BUSY_METRIC,
    ],
)
def test_a_busyness_answer_that_names_another_table_is_refused(table):
    store, result = _answer("busyness")
    mount = mount_for(store)
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        mount.prepare_card(_carrying(result, table))
    assert (mount.emitted, mount.answered) == ({}, {})


def test_a_named_busyness_answer_without_a_row_date_is_refused_as_before():
    store, result = _answer("busyness")
    bare = [
        {key: value for key, value in entry.items() if key != "retrieved_on"}
        for entry in result.payload["entries"]
    ]
    mount = mount_for(store)
    with pytest.raises(ValueError, match=r"^row_citation_missing$"):
        mount.prepare_card(replace(result, payload={"entries": bare}))
    assert (mount.emitted, mount.citations) == ({}, {})


@pytest.fixture(scope="module")
def busy():
    return _answer("busyness")


@given(table=st.text().filter(lambda name: name != BUSY))
def test_no_other_name_lets_a_busyness_figure_in(busy, table):
    store, result = busy
    mount = mount_for(store)
    with pytest.raises(ValueError) as refusal:
        mount.prepare_card(_carrying(result, table))
    assert str(refusal.value) == ("chain_refused" if table else "metric_unbound")
    assert mount.emitted == {}


@pytest.mark.parametrize("carried", ["pub_invented_table", BUSY])
@pytest.mark.parametrize("name", OTHER_CARDS)
def test_a_table_that_another_cards_answer_carries_is_not_believed(name, carried):
    store, result = _answer(name)
    ref = _moved(store, result, table=carried).lineage_ref
    under = tuple(f.model_copy(update={"lineage_ref": ref}) for f in result.facts)
    mount = mount_for(store)
    # Believed, the carried table would let in every figure under its chain.
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        mount.prepare_card(_carrying(replace(result, facts=under), carried))
    assert mount.emitted == {}
    # Its own figures are bound as the same answer binds them without one.
    plain = mount_for(store)
    plain.prepare_card(result)()
    mount.prepare_card(_carrying(result, carried))()
    assert mount.emitted == plain.emitted != {}
