"""C36 over night rows that carry one source a month, as a real release does.

Every source, value and month is invented; only the form of the key is real.
"""

from dataclasses import replace
from datetime import date
from decimal import Decimal
from unittest.mock import patch

import public_release_fixture as fixture
import pytest
from hypothesis import given
from hypothesis import strategies as st
from product.tests.public_http_support import Client
from product.tests.public_opening_server import build_fixture_app
from product.tests.test_playbook_lineage_http import AREA, frames
from product.tests.test_public_context import AREA as READER_AREA
from product.tests.test_public_context import RELEASE, context, square
from product.tests.test_shapes_http import refused
from product.tests.test_tools_http import service as service
from product.tests.test_tools_http import shape_area

from eii_core.calc.public_context import calc_night_lights
from eii_core.facts import Fact, fact_id
from eii_product.api.public_layers import own_month_sources, read_layer
from eii_product.store.protocol import QueryResult
from eii_product.tools.public_context import read_night_lights

FAMILY = "ntl_blackmarble"
TABLE = "pub_night_lights"
MONTHS = ("2026-01", "2026-02", "2026-03")
# The mean of the frame cells inside AREA, by month: one cell lies in it.
VALUES = {"2026-01": Decimal(2), "2026-02": Decimal(3), "2026-03": Decimal(4)}
MISMATCH = "^Public context release schema mismatch$"
# A second contributor of the table, with a hash and a date of its own.
SECOND = fixture.SOURCE_ID


def key_of(month):
    return FAMILY + "/" + month


def monthly_source(source, month):
    """One file a month: its own key, hash and title."""
    return dict(
        source,
        source_id=key_of(month),
        title="INVENTED radiance of " + month,
        sha256=f"{MONTHS.index(month) + 1}c" * 32,
        retrieved_on=RETRIEVED[month],
    )


RETRIEVED = {"2026-01": "2026-04-01", "2026-02": "2026-04-12", "2026-03": "2026-04-23"}


def in_months(name, rows, *, monthly=True, second=None):
    """The table rows of the invented release, with three months of night rows."""
    if name == TABLE:
        first = next(row for row in rows if row["period"] == "2026-02")
        rows = [*rows, dict(first, period="2026-01", radiance=Decimal("2.0000"))]
        return [
            dict(row, source_id=key_of(row["period"]) if monthly else FAMILY)
            for row in rows
        ]
    if not monthly:
        return rows
    if name == "fact_lineage":
        return [
            dict(row, source_id=source)
            for row in rows
            for source in (
                (*map(key_of, MONTHS), *filter(None, [second]))
                if row["table_name"] == TABLE
                else (row["source_id"],)
            )
        ]
    if name == "source_registry":
        family = next(row for row in rows if row["source_id"] == FAMILY)
        files = [monthly_source(family, month) for month in MONTHS]
        return [row for row in rows if row["source_id"] != FAMILY] + [
            dict(row, retrieved_on=date.fromisoformat(row["retrieved_on"]))
            for row in files
        ]
    return rows


@pytest.fixture
def months(service):
    """The in-memory cards store, in the form of a real release."""
    client, ledger, store, _calls = service
    for name, rows in store.tables.items():
        store.tables[name] = in_months(name, rows)
    return client, ledger, store


@pytest.fixture(scope="module")
def mounts(tmp_path_factory):
    """Verified mounts of the same values: monthly keys, and the bare word.

    A third one holds the monthly keys and a second contributor of the table.
    """
    write = fixture.write_public_only
    opened = {}
    for monthly, second in ((True, None), (False, None), (True, SECOND)):

        def written(
            folder, scalars, sources, tables, monthly=monthly, second=second, **kwargs
        ):
            if monthly:
                family = next(s for s in sources if s["source_id"] == FAMILY)
                sources = [s for s in sources if s["source_id"] != FAMILY]
                sources += [monthly_source(family, month) for month in MONTHS]
            tables = [
                replace(
                    t,
                    rows=tuple(
                        in_months(t.name, t.rows, monthly=monthly, second=second)
                    ),
                )
                for t in tables
            ]
            return write(folder, scalars, tuple(sources), tuple(tables), **kwargs)

        work = tmp_path_factory.mktemp("night-monthly" if monthly else "night-bare")
        with patch.object(fixture, "write_public_only", written):
            opened[second or monthly] = build_fixture_app(work, work / "web")
    yield {monthly: Client(app) for monthly, (app, _, _) in opened.items()}
    for _, store, ledger in opened.values():
        ledger.close()
        store.close()


def night_tool(client, area, month):
    return client.post(
        "/api/tools/night_lights", json={"area_id": area, "month_key": month}
    )


def lineage_of(client, fact):
    response = client.get("/api/facts/" + fact["fact_id"] + "/lineage")
    assert response.status_code == 200, response.text
    return response.json()


def require_same_figure(fact, bare, month):
    """Value, unit, period, wording and identity rule of the bare word's figure."""
    own = {"fact_id", "release_id", "geography", "source_chain"}
    assert {k: v for k, v in fact.items() if k not in own} == {
        k: v for k, v in bare.items() if k not in own
    }
    assert Decimal(fact["value"]) == VALUES[month]
    assert (fact["period"], fact["unit"]) == (month, "radiance_nw_cm2_sr")
    for held in (fact, bare):
        assert held["fact_id"] == fact_id(
            release_id=held["release_id"],
            metric_key="night_lights_radiance",
            geography=held["geography"],
            period=month,
            qualifiers={},
        )


def file_of(month):
    """The file of one month: its key, its hash and its date."""
    return key_of(month), f"{MONTHS.index(month) + 1}c" * 32, RETRIEVED[month]


def require_sources(chain, *dated):
    """What a visitor opens names exactly these, each with its hash and date."""
    assert chain["lineage"]["sourceIds"] == [key for key, _, _ in dated]
    assert [
        (s["sourceId"], s["sha256"], s["retrievalDate"]) for s in chain["sources"]
    ] == list(dated)


def require_own_file(chain, month):
    """What a visitor opens names the one file of the figure's own month."""
    require_sources(chain, file_of(month))


def require_family_word(chain, client):
    """Rows that carry the bare word open that word, as the registry holds it."""
    (held,) = (
        row
        for row in client.app.state.release_mount.rows["source_registry"]
        if row["source_id"] == FAMILY
    )
    assert chain["lineage"]["sourceIds"] == [FAMILY]
    assert [
        (s["sourceId"], s["sha256"], s["retrievalDate"]) for s in chain["sources"]
    ] == [(FAMILY, held["sha256"], str(held["retrieved_on"]))]


@pytest.mark.parametrize("month", MONTHS)
@pytest.mark.parametrize("lang", ["en", "ar"])
@pytest.mark.parametrize("activity", [None, "INVENTED-activity"])
def test_the_story_answers_with_its_night_card(
    mounts, monkeypatch, month, lang, activity
):
    answers = {}
    for monthly in (True, False):
        client = mounts[monthly]
        changed_reads(
            monkeypatch,
            client,
            "layer_night_lights_months",
            lambda rows: [row for row in rows if row["period"] <= month],
        )
        chosen = {} if activity is None else {"activity": activity}
        started = client.post(
            "/api/playbooks/site_check", json={"lang": lang, **AREA, **chosen}
        )
        assert started.status_code == 202, started.text
        answers[monthly] = frames(client, started)
    kinds = [[kind for kind, _ in answer] for answer in answers.values()]
    assert kinds[0] == kinds[1] and kinds[0][-1] == "done"
    card, bare = (
        next(
            data
            for kind, data in answers[monthly]
            if kind == "evidence" and data["kind"] == "night_lights"
        )
        for monthly in (True, False)
    )
    assert card["status"] == bare["status"] == "OK"
    assert card["caveat_keys"] == bare["caveat_keys"]
    (fact,), (bare_fact,) = card["facts"], bare["facts"]
    require_same_figure(fact, bare_fact, month)
    require_own_file(lineage_of(mounts[True], fact), month)
    require_family_word(lineage_of(mounts[False], bare_fact), mounts[False])


@pytest.mark.parametrize("month", MONTHS)
def test_the_mounted_card_reads_each_month(mounts, month):
    facts = {}
    for monthly in (True, False):
        client = mounts[monthly]
        area = made_area(client)
        response = night_tool(client, area, month)
        assert response.status_code == 200, response.text
        (facts[monthly],) = response.json()["facts"]
    require_same_figure(facts[True], facts[False], month)
    require_own_file(lineage_of(mounts[True], facts[True]), month)
    require_family_word(lineage_of(mounts[False], facts[False]), mounts[False])


def night_layer(client, month):
    """The night layer of the map: the last month, or the chosen one."""
    query = "" if month is None else "?month_key=" + month
    response = client.get("/api/layers/night_lights" + query)
    assert response.status_code == 200, response.text
    body = response.json()
    (layer,) = body["payload"]["layers"]
    return body, layer


@pytest.mark.parametrize("month", [None, *MONTHS])
def test_the_layer_names_the_file_of_the_month_it_draws(mounts, month):
    """The key of the page takes its title and date from the source so named."""
    drawn = month or MONTHS[-1]
    body, layer = night_layer(mounts[True], month)
    assert layer["features"] and body["payload"]["night"]["month"] == drawn
    assert layer["source_id"] == key_of(drawn)
    sources = body["payload"]["sources"]
    assert [source["sourceId"] for source in sources] == [key_of(drawn)]
    (named,) = (s for s in sources if s["sourceId"] == layer["source_id"])
    assert (named["datasetOrPage"], named["retrievalDate"]) == (
        "INVENTED radiance of " + drawn,
        RETRIEVED[drawn],
    )
    assert layer["source_chain_fact_id"] == body["facts"][0]["fact_id"]
    for fact in body["facts"]:
        assert fact["period"] == drawn
        require_own_file(lineage_of(mounts[True], fact), drawn)


@pytest.mark.parametrize("month", [None, *MONTHS])
def test_the_layer_names_the_bare_word_that_its_rows_carry(mounts, month):
    """The name is the word of the drawn rows, never one made from the month."""
    body, layer = night_layer(mounts[False], month)
    assert layer["features"]
    assert layer["source_id"] == FAMILY
    assert [s["sourceId"] for s in body["payload"]["sources"]] == [FAMILY]
    for fact in body["facts"]:
        require_family_word(lineage_of(mounts[False], fact), mounts[False])


def test_the_layer_names_no_source_without_a_drawn_row(mounts):
    """A month without rows answers as before: no feature and no source."""
    body, layer = night_layer(mounts[True], "2030-01")
    assert (body["status"], layer["features"]) == ("NO_DATA", [])
    assert (layer["source_id"], body["payload"]["sources"]) == ("", [])


def made_area(client):
    made = client.post(
        "/api/tools/make_area",
        json={"latitude": 1, "longitude": 1, "mode": "walk", "cutoff": 15},
    )
    return made.json()["payload"]["area_id"]


def card_fact(client, month):
    """The figure of the night card of one month, as its route answers."""
    response = night_tool(client, made_area(client), month)
    assert response.status_code == 200, response.text
    (fact,) = response.json()["facts"]
    return fact


def changed_reads(monkeypatch, client, name, change):
    """One fixed read of the store answers other rows; every other read stays."""
    store = client.app.state.release_mount.store
    fetch = store.fetch

    def fetched(query, params):
        result = fetch(query, params)
        if query.name != name:
            return result
        rows = change([dict(zip(result.columns, r, strict=True)) for r in result.rows])
        return QueryResult(
            result.columns, tuple(tuple(r[c] for c in result.columns) for r in rows)
        )

    monkeypatch.setattr(store, "fetch", fetched)


def without(source_id):
    return lambda rows: [row for row in rows if row["source_id"] != source_id]


def refused_with(response, message_key):
    refused(response, 500, "INTERNAL")
    assert response.json()["error"]["message_key"] == message_key


@pytest.mark.parametrize("month", MONTHS)
def test_a_card_whose_chain_lost_the_file_of_its_month_has_no_figure(
    mounts, monkeypatch, month
):
    """The other months are whole and checked; none of them stands in."""
    client = mounts[True]
    area = made_area(client)
    changed_reads(monkeypatch, client, "sector_facts_lineage", without(key_of(month)))
    refused_with(night_tool(client, area, month), "source_missing")


def test_an_opened_figure_whose_chain_lost_the_file_of_its_month_is_refused(
    mounts, monkeypatch
):
    client = mounts[True]
    fact = card_fact(client, "2026-02")
    require_own_file(lineage_of(client, fact), "2026-02")
    changed_reads(
        monkeypatch, client, "sector_facts_lineage", without(key_of("2026-02"))
    )
    refused_with(
        client.get("/api/facts/" + fact["fact_id"] + "/lineage"), "source_missing"
    )


def test_the_layer_whose_chain_lost_the_file_of_its_month_is_refused(
    mounts, monkeypatch
):
    """The layer's own read is whole; the read that opens its figures is not."""
    client = mounts[True]
    changed_reads(
        monkeypatch, client, "sector_facts_lineage", without(key_of("2026-03"))
    )
    refused_with(
        client.get("/api/layers/night_lights?month_key=2026-03"), "source_missing"
    )


@pytest.mark.parametrize(
    "month,other",
    [("2026-02", "2026-01"), ("2026-02", "2026-03"), ("2026-03", "2026-02")],
)
def test_the_layer_draws_no_row_that_names_the_file_of_another_month(
    mounts, monkeypatch, month, other
):
    """The chain holds that file, and it is right in itself: it is not this row's."""
    client = mounts[True]
    drawn, _ = night_layer(client, month)
    changed_reads(
        monkeypatch,
        client,
        "layer_night_lights",
        lambda rows: [dict(row, source_id=key_of(other)) for row in rows],
    )
    body, layer = night_layer(client, month)
    assert (body["status"], layer["features"], body["facts"]) == ("NO_DATA", [], [])
    assert (layer["source_id"], body["payload"]["sources"]) == ("", [])
    assert body["payload"]["withheld"] == [{"reason_key": "source_missing"}] * len(
        drawn["facts"]
    )


def emitted(client, month):
    """The figure of one month and its binding, as the mount admitted them."""
    fact = card_fact(client, month)
    return client.app.state.release_mount.emitted[fact["fact_id"]]


def in_one_request(mount, facts):
    """What one request opens for each figure, or the closed reason it refuses with."""
    tables = {}
    try:
        return [
            mount._project(fact, binding, mount.summary, tables).model_dump()
            for fact, binding in facts
        ]
    except ValueError as error:
        return str(error)


def test_two_months_in_one_request_are_each_held_to_their_own_file(mounts):
    """One request keeps one read of the table; each figure still has its month."""
    mount = mounts[True].app.state.release_mount
    held = [emitted(mounts[True], month) for month in MONTHS]
    for order in (held, held[::-1]):
        chains = in_one_request(mount, order)
        assert not isinstance(chains, str), chains
        for (fact, _), chain in zip(order, chains, strict=True):
            require_own_file(chain, fact.period)
    assert set(mount.checked(held)) == {fact.fact_id for fact, _ in held}
    january, binding = held[0]
    absent = Fact.model_validate({**january.model_dump(), "period": "2026-04"})
    for order in ([held[0], (absent, binding)], [(absent, binding), held[0]]):
        assert in_one_request(mount, order) == "source_missing"
        with pytest.raises(ValueError, match=r"^source_missing$"):
            mount.checked(order)


def test_a_card_and_the_layer_of_another_month_each_open_their_own_file(mounts):
    """One page: the card of January beside the layer of March; nothing refuses."""
    client = mounts[True]
    card = card_fact(client, "2026-01")
    body, layer = night_layer(client, "2026-03")
    key = {"fact_id": layer["source_chain_fact_id"]}
    for _ in range(2):
        require_own_file(lineage_of(client, card), "2026-01")
        require_own_file(lineage_of(client, key), "2026-03")
    assert [s["sourceId"] for s in body["payload"]["sources"]] == [key_of("2026-03")]
    later = card_fact(client, "2026-02")
    require_own_file(lineage_of(client, later), "2026-02")
    require_own_file(lineage_of(client, card), "2026-01")


@pytest.mark.parametrize("month", MONTHS)
def test_a_second_contributor_keeps_its_credit_beside_the_file_of_the_month(
    mounts, month
):
    """Only the files of the other months are left out, in card, layer and key."""
    client = mounts[SECOND]
    dated = [file_of(month), (SECOND, fixture.SOURCE_SHA, fixture.SOURCE_RETRIEVED)]
    kept = [key for key, _, _ in dated]
    body, layer = night_layer(client, month)
    assert layer["features"] and layer["source_id"] == key_of(month)
    assert [s["sourceId"] for s in body["payload"]["sources"]] == kept
    assert [s["retrievalDate"] for s in body["payload"]["sources"]] == [
        day for _, _, day in dated
    ]
    for fact in (card_fact(client, month), *body["facts"]):
        require_sources(lineage_of(client, fact), *dated)


def test_the_first_row_cannot_name_a_second_contributor(mounts, monkeypatch):
    client = mounts[SECOND]
    original, original_layer = night_layer(client, "2026-03")
    first, *remaining = original_layer["features"]
    changed_reads(
        monkeypatch,
        client,
        "layer_night_lights",
        lambda rows: [dict(rows[0], source_id=SECOND), *rows[1:]],
    )
    body, layer = night_layer(client, "2026-03")
    assert [f["feature_id"] for f in layer["features"]] == [
        f["feature_id"] for f in remaining
    ]
    assert layer["source_id"] == key_of("2026-03")
    assert body["payload"]["sources"] == original["payload"]["sources"]
    assert body["payload"]["withheld"] == [{"reason_key": "source_missing"}]
    assert first["fact_id"] not in {f["fact_id"] for f in body["facts"]}
    assert body["status"] == "ok"


CREDIT_CHANGES = {
    "licence_basis": "provider_terms",
    "terms_words": "INVENTED different but nonblank terms",
    "terms_read_on": "2026-05-19",
}


@pytest.mark.parametrize("column", CREDIT_CHANGES)
@pytest.mark.parametrize("target", [key_of("2026-01"), SECOND])
def test_the_whole_first_credit_read_is_compared(mounts, monkeypatch, column, target):
    client = mounts[SECOND]
    mount = client.app.state.release_mount
    monkeypatch.setattr(mount, "emitted", {})
    control = read_layer(mount.store, "night_lights", "2026-03")
    expected = [f["fact_id"] for f in control["facts"]]
    assert expected
    original = next(
        r for r in mount.rows["source_registry"] if r["source_id"] == target
    )
    assert original[column] != CREDIT_CHANGES[column]
    reads = []

    def first_only(rows):
        reads.append(rows)
        if len(reads) != 1:
            return rows
        return [
            dict(row, **{column: CREDIT_CHANGES[column]})
            if row["source_id"] == target
            else row
            for row in rows
        ]

    changed_reads(monkeypatch, client, "sector_facts_sources", first_only)
    response = client.get("/api/layers/night_lights?month_key=2026-03")
    refused_with(response, "chain_refused")
    assert mount.emitted == {}
    for identifier in expected:
        refused(client.get("/api/facts/" + identifier + "/lineage"), 404, "NOT_FOUND")
    # The next read is clean: a lasting substitution cannot satisfy this case.
    clean, _ = night_layer(client, "2026-03")
    assert [f["fact_id"] for f in clean["facts"]] == expected
    assert len(reads) >= 2
    assert (
        next(r for r in reads[1] if r["source_id"] == target)[column]
        == original[column]
    )


def test_the_night_reader_and_route_keep_their_exact_public_keys(mounts):
    client = mounts[SECOND]
    mount = client.app.state.release_mount
    body = read_layer(mount.store, "night_lights", "2026-03")
    assert set(body) == {"status", "facts", "coverage_report", "payload"}
    assert set(body["payload"]) == {"layers", "sources", "gazetteer_points", "night"}
    response, layer = night_layer(client, "2026-03")
    assert set(response) == {"status", "facts", "coverage_report", "payload"}
    assert set(response["payload"]) == set(body["payload"])
    assert set(layer) == {
        "key",
        "visible",
        "source_chain_fact_id",
        "source_id",
        "features",
        "class_breaks",
    }
    assert response["payload"]["sources"] == body["payload"]["sources"]
    assert [s["sourceId"] for s in body["payload"]["sources"]] == [
        key_of("2026-03"),
        SECOND,
    ]
    for source in body["payload"]["sources"]:
        assert set(source) == {
            "sourceId",
            "attribution",
            "publisher",
            "datasetOrPage",
            "licenceOrTerms",
            "licenceBasis",
            "termsWords",
            "termsReadOn",
            "retrievalDate",
        }
    assert len(response["facts"]) == len(layer["features"]) > 0


def test_a_night_body_without_its_whole_credit_read_is_refused(mounts, monkeypatch):
    client = mounts[SECOND]
    mount = client.app.state.release_mount
    monkeypatch.setattr(mount, "emitted", {})
    body = dict(read_layer(mount.store, "night_lights", "2026-03"))
    assert body["payload"]["layers"][0]["features"]
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        mount.layer(body)
    assert mount.emitted == {}


def test_a_displaced_child_in_only_the_whole_credit_read_is_refused(
    mounts, monkeypatch
):
    client = mounts[True]
    mount = client.app.state.release_mount
    monkeypatch.setattr(mount, "emitted", {})

    class SubmittedRead(dict):
        """A caller keeps the first credit read outside the outgoing mapping."""

    body = SubmittedRead(read_layer(mount.store, "night_lights", "2026-03"))
    bare = read_layer(
        mounts[False].app.state.release_mount.store, "night_lights", "2026-03"
    )
    (parent,) = bare["payload"]["sources"]
    (registered,) = (
        r
        for r in mounts[False].app.state.release_mount.rows["source_registry"]
        if r["source_id"] == FAMILY
    )
    monkeypatch.setitem(
        mount.rows, "source_registry", [*mount.rows["source_registry"], registered]
    )
    body.whole_sources = [*body["payload"]["sources"], parent]
    assert FAMILY not in {s["sourceId"] for s in body["payload"]["sources"]}
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        mount.layer(body)
    assert mount.emitted == {}


NEAR = (FAMILY + "/2026-02/part", FAMILY + "/", FAMILY + "-b/2026-02", "a/" + FAMILY)


@pytest.mark.parametrize("month", MONTHS)
def test_only_the_files_of_the_other_months_are_left_out(month):
    """Every other word stays, in its order, also one that only looks alike."""
    cited = ["a-first", key_of("2026-02"), *NEAR, key_of("2026-01"), SECOND]
    cited += [key_of("2026-03"), "z-last"]
    others = {key_of(other) for other in MONTHS if other != month}
    kept = own_month_sources(TABLE, cited, month)
    assert kept == [key for key in cited if key not in others]
    assert own_month_sources(TABLE, iter(cited), month, key_of(month)) == kept
    with pytest.raises(ValueError, match=r"^source_missing$"):
        own_month_sources(TABLE, cited, month, SECOND)


def test_a_chain_under_the_family_word_keeps_that_word():
    assert own_month_sources(TABLE, [FAMILY, SECOND], "2026-02") == [FAMILY, SECOND]
    assert own_month_sources(TABLE, [SECOND, FAMILY], "2026-02", FAMILY) == [
        SECOND,
        FAMILY,
    ]
    # No verified chain holds both forms; alone, the rule lets no month stand in.
    both = [FAMILY, key_of("2026-01"), SECOND]
    assert own_month_sources(TABLE, both, "2026-02") == [FAMILY, SECOND]


@pytest.mark.parametrize(
    "cited",
    [
        [],
        [SECOND],
        [key_of("2026-01"), key_of("2026-03"), SECOND],
        [*NEAR, SECOND],
    ],
)
def test_a_month_without_its_file_and_without_the_family_word_has_no_source(cited):
    with pytest.raises(ValueError, match=r"^source_missing$"):
        own_month_sources(TABLE, cited, "2026-02")


@pytest.mark.parametrize(
    "named", [key_of("2026-01"), key_of("2026-03"), FAMILY, SECOND, *NEAR]
)
def test_a_row_that_names_another_word_than_its_own_has_no_source(named):
    cited = [*map(key_of, MONTHS), SECOND]
    assert own_month_sources(TABLE, cited, "2026-02", key_of("2026-02"))
    with pytest.raises(ValueError, match=r"^source_missing$"):
        own_month_sources(TABLE, cited, "2026-02", named)


@pytest.mark.parametrize("table", ["pub_pop_agesex_grid", "pub_place_fsq", ""])
def test_every_other_table_keeps_all_its_files(table):
    """The population card is loaded together: its figures keep every file."""
    cited = [*map(key_of, MONTHS), FAMILY, "places_fsq/copy", SECOND]
    for period in ("2026-02", "2030-01", ""):
        assert own_month_sources(table, cited, period) == cited
        assert own_month_sources(table, cited, period, "not-cited") == cited


@given(
    cited=st.lists(
        st.sampled_from([*map(key_of, MONTHS), FAMILY, SECOND, "a-first", *NEAR]),
        unique=True,
    ),
    month=st.sampled_from([*MONTHS, "2026-04", "", "2026-02/part"]),
)
def test_the_rule_holds_for_every_chain_of_these_words(cited, month):
    """A figure has a source exactly when its month or the family word stands."""
    stands = (month in MONTHS and key_of(month) in cited) or FAMILY in cited
    if not stands:
        with pytest.raises(ValueError, match=r"^source_missing$"):
            own_month_sources(TABLE, cited, month)
        return
    kept = own_month_sources(TABLE, cited, month)
    files = set(map(key_of, MONTHS)) - {key_of(month)}
    assert kept == [key for key in cited if key not in files]
    assert own_month_sources(TABLE, kept, month) == kept


def other_file(change):
    """Break the registry row of January; the figure under test is March's."""

    def changed(rows):
        new = [
            change(row) if row["source_id"] == key_of("2026-01") else row
            for row in rows
        ]
        return [row for row in new if row is not None]

    return changed


BROKEN = {
    "another hash": lambda row: dict(row, sha256="ab" * 32),
    "no words of the terms": lambda row: dict(row, terms_words=" "),
    "lost": lambda row: None,
}


def break_january(monkeypatch, client, broken):
    changed_reads(
        monkeypatch, client, "sector_facts_sources", other_file(BROKEN[broken])
    )


@pytest.mark.parametrize(
    "broken,message_key",
    [
        ("another hash", "chain_refused"),
        ("no words of the terms", "chain_refused"),
        ("lost", "source_missing"),
    ],
)
def test_a_card_is_refused_for_a_broken_file_of_another_month(
    mounts, monkeypatch, broken, message_key
):
    """The whole chain is checked before the files of other months are left out."""
    client = mounts[True]
    area = made_area(client)
    assert night_tool(client, area, "2026-03").status_code == 200
    break_january(monkeypatch, client, broken)
    refused_with(night_tool(client, area, "2026-03"), message_key)


@pytest.mark.parametrize("broken", BROKEN)
def test_an_opened_figure_is_refused_for_a_broken_file_of_another_month(
    mounts, monkeypatch, broken
):
    client = mounts[True]
    fact = card_fact(client, "2026-03")
    lineage_of(client, fact)
    break_january(monkeypatch, client, broken)
    refused_with(
        client.get("/api/facts/" + fact["fact_id"] + "/lineage"), "chain_refused"
    )


def withheld_layer(body, reason_key, rows):
    assert (body["status"], body["facts"]) == ("NO_DATA", [])
    (layer,) = body["payload"]["layers"]
    assert (layer["features"], layer["source_id"]) == ([], "")
    assert body["payload"]["sources"] == []
    assert body["payload"]["withheld"] == [{"reason_key": reason_key}] * rows


LAYER_BROKEN = [
    ("no words of the terms", "chain_refused"),
    ("lost", "source_missing"),
]


@pytest.mark.parametrize("broken,reason_key", LAYER_BROKEN)
@pytest.mark.parametrize("way", ["route", "reader"])
def test_the_layer_is_withheld_for_a_broken_file_of_another_month(
    mounts, monkeypatch, broken, reason_key, way
):
    """The reader of the layer refuses by itself, before the mount reads again."""
    client = mounts[True]
    drawn, _ = night_layer(client, "2026-03")
    break_january(monkeypatch, client, broken)
    if way == "route":
        body, _ = night_layer(client, "2026-03")
    else:
        store = client.app.state.release_mount.store
        body = read_layer(store, "night_lights", "2026-03")
    withheld_layer(body, reason_key, len(drawn["facts"]))


def test_the_layer_is_refused_for_another_hash_of_another_month(mounts, monkeypatch):
    """The layer's own read cannot see it; the comparison with the release does."""
    client = mounts[True]
    break_january(monkeypatch, client, "another hash")
    refused_with(
        client.get("/api/layers/night_lights?month_key=2026-03"), "chain_refused"
    )


def test_a_row_without_a_value_gives_no_cell_and_a_real_zero_is_drawn(
    mounts, monkeypatch
):
    """A blank spot is no zero and no lowest class; a published zero is a value."""
    client = mounts[True]
    whole, _ = night_layer(client, "2026-03")
    cells = [f["feature_id"] for f in whole["payload"]["layers"][0]["features"]]
    blank, zero, *others = cells
    assert len(others) == 2

    def blank_and_zero(rows):
        first, second, *rest = rows
        return [dict(first, radiance=None), dict(second, radiance=Decimal(0)), *rest]

    changed_reads(monkeypatch, client, "layer_night_lights", blank_and_zero)
    body, layer = night_layer(client, "2026-03")
    assert [f["feature_id"] for f in layer["features"]] == [zero, *others]
    facts = {f["fact_id"]: f for f in body["facts"]}
    assert set(facts) == {f["fact_id"] for f in layer["features"]}
    assert "cell:" + blank.removeprefix("night:") not in {
        f["geography"]["public_code"] for f in body["facts"]
    }
    assert "withheld" not in body["payload"]
    drawn = layer["features"][0]
    assert Decimal(str(facts[drawn["fact_id"]]["value"])) == 0
    assert drawn["class_id"] == "band_low"
    classed = [band["fact_id"] for band in layer["class_breaks"][0]["breaks"]]
    assert classed and set(classed) <= set(facts)


@pytest.mark.parametrize("radiance", [None, Decimal(0)])
def test_the_card_of_a_blank_spot_has_no_figure_and_a_real_zero_has_one(
    mounts, monkeypatch, radiance
):
    """One cell lies in the area: without a value it gives no mean, never zero."""
    client = mounts[True]
    area = made_area(client)
    changed_reads(
        monkeypatch,
        client,
        "night_lights_cells",
        lambda rows: [dict(row, radiance=radiance) for row in rows],
    )
    response = night_tool(client, area, "2026-03")
    assert response.status_code == 200, response.text
    body = response.json()
    if radiance is None:
        assert (body["status"], body["facts"]) == ("NO_DATA", [])
        assert body["payload"] == {
            "entries": [{"status": "NO_DATA", "reason_key": "missing_input"}]
        }
    else:
        (fact,) = body["facts"]
        assert (body["status"], Decimal(fact["value"])) == ("OK", 0)


@pytest.mark.parametrize("month", MONTHS)
def test_the_calculation_gets_the_source_of_the_month_read(months, month):
    client, _ledger, _store = months
    area = shape_area(client)
    with patch(
        "eii_product.tools.public_context.calc_night_lights", wraps=calc_night_lights
    ) as calculated:
        response = night_tool(client, area, month)
    assert response.status_code == 200, response.text
    ((_cells, source, period), _), *others = calculated.call_args_list
    assert others == []
    assert period == month
    assert (source.dataset, source.sha256, source.retrieved) == (
        "INVENTED radiance of " + month,
        f"{MONTHS.index(month) + 1}c" * 32,
        RETRIEVED[month],
    )
    assert (source.table, source.lineage_ref) == (TABLE, "lin_" + TABLE)


def test_a_month_without_rows_stays_no_data(months):
    client, ledger, _store = months
    response = night_tool(client, shape_area(client), "2030-01")
    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["facts"]) == ("NO_DATA", [])
    assert body["payload"] == {
        "entries": [{"status": "NO_DATA", "reason_key": "missing_input"}]
    }
    assert ledger.rows()[-1]["status"] == "NO_DATA"


def with_source(store, source_id):
    store.tables[TABLE] = [
        dict(row, source_id=source_id) for row in store.tables[TABLE]
    ]


def test_the_route_refuses_the_source_of_another_month(months):
    client, ledger, store = months
    area = shape_area(client)
    before = ledger.rows()
    with_source(store, key_of("2026-02"))
    response = night_tool(client, area, "2026-03")
    refused(response, 500, "INTERNAL")
    assert response.json()["error"]["message_key"] == "operation_failed"
    assert ledger.rows() == before


def test_the_route_refuses_a_family_word_that_the_lineage_does_not_hold(months):
    client, ledger, store = months
    area = shape_area(client)
    before = ledger.rows()
    with_source(store, FAMILY)
    response = night_tool(client, area, "2026-03")
    refused(response, 500, "INTERNAL")
    assert response.json()["error"]["message_key"] == "source_missing"
    assert ledger.rows() == before


def row(cell, period, source_id):
    return dict(cell=cell, radiance=Decimal(4), period=period, source_id=source_id)


def read(rows, *, held, period="2026-02"):
    """The reader itself; `held` is what the table's lineage names."""
    given_ = context(TABLE)
    (line,), (source,) = given_["lineage_rows"], given_["source_rows"]
    given_["lineage_rows"] = [dict(line, source_id=key) for key in held]
    given_["source_rows"] = [dict(source, source_id=key) for key in held]
    return read_night_lights(
        rows,
        centres={1: (0, 0), 2: (1, 1)},
        area=square(0, 0, 1, 1),
        area_id=READER_AREA,
        period=period,
        **given_,
    )


OWN = key_of("2026-02")


@pytest.mark.parametrize("other", [key_of("2026-03"), FAMILY])
def test_the_reader_accepts_the_month_of_the_row(other):
    """Another month may use either form; the two never meet in one month."""
    rows = [row(1, "2026-02", OWN), row(2, "2026-02", OWN), row(1, "2026-03", other)]
    fact = read(rows, held=[OWN, other])
    assert (fact.value, fact.period, fact.release_id) == (
        Decimal(4),
        "2026-02",
        RELEASE,
    )


@pytest.mark.parametrize(
    "source_id",
    [
        "INVENTED-family/2026-02",
        FAMILY + "_other/2026-02",
        FAMILY + "2026-02",
        "x" + OWN,
        key_of("2026-03"),
        OWN + "/part",
        OWN + "/",
        FAMILY + "//2026-02",
        FAMILY + "/",
        OWN + " ",
        OWN.upper(),
        "",
    ],
)
def test_the_reader_refuses_a_source_that_is_not_of_the_row(source_id):
    """The lineage holds each of them, so only the word itself can refuse."""
    rows = [row(1, "2026-02", OWN), row(2, "2026-02", source_id)]
    with pytest.raises(ValueError, match=MISMATCH):
        read(rows, held=[OWN, source_id])
    with pytest.raises(ValueError, match=MISMATCH):
        read(rows[1:], held=[OWN, source_id])


@pytest.mark.parametrize("source_id", [OWN, FAMILY])
def test_the_reader_refuses_a_source_that_the_lineage_does_not_hold(source_id):
    with pytest.raises(ValueError, match=MISMATCH):
        read(
            [row(1, "2026-02", source_id)],
            held=[key_of("2026-01"), key_of("2026-03")],
        )


@pytest.mark.parametrize("source_id", [OWN, FAMILY])
def test_the_reader_refuses_a_source_that_only_another_lineage_holds(source_id):
    given_ = context(TABLE)
    (line,), (source,) = given_["lineage_rows"], given_["source_rows"]
    given_["lineage_rows"] = [
        dict(line, source_id=key_of("2026-01")),
        dict(line, source_id=source_id, lineage_id=line["lineage_id"] + "_other"),
    ]
    given_["source_rows"] = [
        dict(source, source_id=key) for key in (key_of("2026-01"), source_id)
    ]
    with pytest.raises(ValueError, match=MISMATCH):
        read_night_lights(
            [row(1, "2026-02", source_id)],
            centres={1: (0, 0)},
            area=square(0, 0, 1, 1),
            area_id=READER_AREA,
            period="2026-02",
            **given_,
        )


@pytest.mark.parametrize("order", [1, -1])
def test_the_reader_refuses_the_two_forms_in_one_month(order):
    rows = [row(1, "2026-02", OWN), row(2, "2026-02", FAMILY)][::order]
    with pytest.raises(ValueError, match=MISMATCH):
        read(rows, held=[OWN, FAMILY])


@pytest.mark.parametrize("period", ["", "2026-13", "2026-02/part", "2026"])
def test_the_reader_refuses_a_period_that_is_no_month(period):
    source_id = FAMILY + "/" + period
    with pytest.raises(ValueError, match=MISMATCH):
        read([row(1, period, source_id)], held=[source_id], period=period)


@pytest.mark.parametrize("change", ["missing", "extra"])
def test_the_reader_checks_the_columns_of_a_monthly_row(change):
    planted = row(1, "2026-02", OWN)
    if change == "missing":
        del planted["radiance"]
    else:
        planted["extra"] = "INVENTED"
    with pytest.raises(ValueError, match=MISMATCH):
        read([planted], held=[OWN])


@given(
    period=st.sampled_from(MONTHS),
    source_id=st.one_of(
        st.sampled_from([FAMILY, *map(key_of, MONTHS)]),
        st.builds("".join, st.tuples(st.just(FAMILY), st.text(max_size=9))),
        st.builds("".join, st.tuples(st.just(FAMILY + "/"), st.text(max_size=9))),
        st.builds(
            "".join,
            st.tuples(st.sampled_from([*map(key_of, MONTHS)]), st.text(max_size=3)),
        ),
        st.text(),
    ),
)
def test_only_the_family_word_and_its_own_month_are_read(period, source_id):
    """Every held word but two refuses, whatever stands around the family."""
    rows = [row(1, period, source_id)]
    if source_id in (FAMILY, key_of(period)):
        assert read(rows, held=[source_id], period=period).value == Decimal(4)
    else:
        with pytest.raises(ValueError, match=MISMATCH):
            read(rows, held=[source_id], period=period)
