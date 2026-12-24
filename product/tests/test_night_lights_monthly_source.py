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
from eii_core.facts import fact_id
from eii_product.tools.public_context import read_night_lights

FAMILY = "ntl_blackmarble"
TABLE = "pub_night_lights"
MONTHS = ("2026-01", "2026-02", "2026-03")
# The mean of the frame cells inside AREA, by month: one cell lies in it.
VALUES = {"2026-01": Decimal(2), "2026-02": Decimal(3), "2026-03": Decimal(4)}
MISMATCH = "^Public context release schema mismatch$"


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


def in_months(name, rows, *, monthly=True):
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
                map(key_of, MONTHS)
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
    """Two verified mounts of the same values: monthly keys, and the bare word."""
    write = fixture.write_public_only
    opened = {}
    for monthly in (True, False):

        def written(folder, scalars, sources, tables, monthly=monthly, **kwargs):
            if monthly:
                family = next(s for s in sources if s["source_id"] == FAMILY)
                sources = [s for s in sources if s["source_id"] != FAMILY]
                sources += [monthly_source(family, month) for month in MONTHS]
            tables = [
                replace(t, rows=tuple(in_months(t.name, t.rows, monthly=monthly)))
                for t in tables
            ]
            return write(folder, scalars, tuple(sources), tuple(tables), **kwargs)

        work = tmp_path_factory.mktemp("night-monthly" if monthly else "night-bare")
        with patch.object(fixture, "write_public_only", written):
            opened[monthly] = build_fixture_app(work, work / "web")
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


def require_every_file(chain):
    """What a visitor opens names each file of the table with its own hash."""
    assert chain["lineage"]["sourceIds"] == [key_of(month) for month in MONTHS]
    assert {
        s["sourceId"]: (s["sha256"], s["retrievalDate"]) for s in chain["sources"]
    } == {
        key_of(month): (f"{i}c" * 32, RETRIEVED[month])
        for i, month in enumerate(MONTHS, 1)
    }


@pytest.mark.parametrize("lang", ["en", "ar"])
@pytest.mark.parametrize("activity", [None, "INVENTED-activity"])
def test_the_story_answers_with_its_night_card(mounts, lang, activity):
    answers = {}
    for monthly, client in mounts.items():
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
    require_same_figure(fact, bare_fact, "2026-03")
    require_every_file(lineage_of(mounts[True], fact))


@pytest.mark.parametrize("month", MONTHS)
def test_the_mounted_card_reads_each_month(mounts, month):
    facts = {}
    for monthly, client in mounts.items():
        made = client.post(
            "/api/tools/make_area",
            json={"latitude": 1, "longitude": 1, "mode": "walk", "cutoff": 15},
        )
        area = made.json()["payload"]["area_id"]
        response = night_tool(client, area, month)
        assert response.status_code == 200, response.text
        (facts[monthly],) = response.json()["facts"]
    require_same_figure(facts[True], facts[False], month)
    require_every_file(lineage_of(mounts[True], facts[True]))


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
    assert [source["sourceId"] for source in sources] == [key_of(m) for m in MONTHS]
    (named,) = (s for s in sources if s["sourceId"] == layer["source_id"])
    assert (named["datasetOrPage"], named["retrievalDate"]) == (
        "INVENTED radiance of " + drawn,
        RETRIEVED[drawn],
    )


@pytest.mark.parametrize("month", [None, *MONTHS])
def test_the_layer_names_the_bare_word_that_its_rows_carry(mounts, month):
    """The name is the word of the drawn rows, never one made from the month."""
    body, layer = night_layer(mounts[False], month)
    assert layer["features"]
    assert layer["source_id"] == FAMILY
    assert [s["sourceId"] for s in body["payload"]["sources"]] == [FAMILY]


def test_the_layer_names_no_source_without_a_drawn_row(mounts):
    """A month without rows answers as before: no feature and no source."""
    body, layer = night_layer(mounts[True], "2030-01")
    assert (body["status"], layer["features"]) == ("NO_DATA", [])
    assert (layer["source_id"], body["payload"]["sources"]) == ("", [])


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
