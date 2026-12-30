"""Each invented residents figure keeps exactly its contributing publications."""

import json
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager, nullcontext
from dataclasses import fields, replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from hypothesis import given, settings
from hypothesis import strategies as st
from product.tests.market_reads_support import (
    base_tables,
    context,
    lineage_row,
    source_row,
)
from product.tests.public_http_support import Client
from product.tests.residents_reads_support import ResidentsStore, answer
from product.tests.test_market_reads import mount_for

from eii_product.api.release import build_release_router
from eii_product.api.results import PublicResult
from eii_product.api.tools import build_tools_router
from eii_product.ledger.local import LocalLedger

AMOUNTS = json.loads(Path("product/tests/fixtures/residents-amounts.json").read_text())
EXPECTED = json.loads(Path("web/tests/fixtures/residents-sources.json").read_text())


@contextmanager
def served(store, tmp_path):
    mount = mount_for(store)
    app = FastAPI()
    ledger = LocalLedger(tmp_path / "ledger.sqlite")
    app.include_router(
        build_tools_router(
            store, ledger, None, SimpleNamespace(dependency=context), mount=mount
        )
    )
    app.include_router(build_release_router(mount))
    try:
        yield Client(app), mount
    finally:
        ledger.close()


def posted(client, chosen=None, *, fixed=False):
    with (
        patch(
            "eii_product.api.results.uuid4",
            return_value="bbbbbbbb-bbbb-4bbb-bbbb-bbbbbbbbbbbb",
        )
        if fixed
        else nullcontext()
    ):
        response = client.post(
            "/api/tools/residents_sheet",
            json={"municipality_code": chosen} if chosen else {},
        )
    assert response.status_code == 200
    return response.json()


def opened(client, identity):
    response = client.get("/api/facts/" + identity + "/lineage")
    assert response.status_code == 200
    return response.json()


def invented(case="split", engine="embedded"):
    spec = AMOUNTS[case]
    tables = base_tables()
    tables["fact_lineage"] = []
    tables["source_registry"] = []
    for table, sources in spec["declared sources of each table"].items():
        tables[table] = [
            dict(
                municipality_code=row["place"],
                period=row["year"],
                value=row["amount"],
                source_id=row["published in"],
                indicator="residents",
                unit="persons",
                **({"age_group": row["age group"]} if "age group" in row else {}),
                **({"sex": row["sex"]} if "sex" in row else {}),
            )
            for row in spec["amounts, persons"][table]
        ]
        tables["fact_lineage"].extend(lineage_row(table, source) for source in sources)
        tables["release_manifest"].append(
            dict(tables["release_manifest"][0], table_name=table)
        )
    tables["source_registry"] = [
        source_row(source, digest)
        for source, digest in spec["digest of each source"].items()
    ]
    for row in tables["release_manifest"]:
        row["release_id"] = spec["release"]
    store = ResidentsStore(tables, engine)
    store.release_id = spec["release"]
    return store


@pytest.mark.parametrize("engine", ["embedded", "postgres"])
@pytest.mark.parametrize("chosen", [None, "SYN-m2"])
def test_sex_count_excludes_other_file(engine, chosen):
    store = invented(engine=engine)
    result = answer(store, **({"municipality_code": chosen} if chosen else {}))
    mount = mount_for(store)
    mount.prepare_card(result)()
    entry = next(
        e
        for e in result.payload["entries"]
        if e["kind"] == "age_sex" and e["sex"] == "male"
    )
    chain = mount.opened(entry["fact_id"], None)
    assert chain["lineage"]["sourceIds"] == ["SYN-men"]
    assert [source["sourceId"] for source in chain["sources"]] == ["SYN-men"]


@pytest.mark.parametrize("engine", ["embedded", "postgres"])
@pytest.mark.parametrize(
    "case,count", [("plain", 19), ("split", 19), ("split, one place", 16)]
)
def test_shared_fixture_over_routes(tmp_path, engine, case, count):
    store = invented("plain" if case == "plain" else "split", engine)
    with served(store, tmp_path) as (client, _):
        body = posted(
            client, "SYN-m2" if case == "split, one place" else None, fixed=True
        )
        expected_body = dict(EXPECTED[case]["body"], engine=engine)
        assert body == expected_body
        chains = [opened(client, f["fact_id"]) for f in body["facts"]]
        assert len(chains) == count
        for chain, expected in zip(chains, EXPECTED[case]["chains"], strict=True):
            assert chain == expected


@pytest.mark.parametrize("engine", ["embedded", "postgres"])
@pytest.mark.parametrize("chosen", [None, "SYN-m2"])
def test_zero_contributes_and_share_uses_total(tmp_path, engine, chosen):
    store = invented(engine=engine)
    # This zero is the only contribution of a second file to the first age count.
    store.tables["pub_population_age"][1].update(value=0, source_id="SYN-age-old")
    with served(store, tmp_path) as (client, _):
        body = posted(client, chosen)
        age = next(e for e in body["payload"]["entries"] if e["kind"] == "age")
        count = opened(client, age["fact_id"])
        share = opened(client, age["share_fact_id"])
        assert count["lineage"]["sourceIds"] == (
            ["SYN-age", "SYN-age-old"] if chosen is None else ["SYN-age-old"]
        )
        assert share["lineage"]["sourceIds"] == ["SYN-age", "SYN-age-old"]


@pytest.mark.parametrize("engine", ["embedded", "postgres"])
@pytest.mark.parametrize("chosen", [None, "SYN-m2"])
@pytest.mark.parametrize(
    "table,kind",
    [
        ("pub_population_municipality", "country_year"),
        ("pub_population_age", "age"),
        ("pub_population_age_sex", "age_sex"),
    ],
)
@pytest.mark.parametrize("source", ["SYN-undeclared", "SYN-other-table"])
def test_undeclared_contribution_is_refused(
    tmp_path, engine, chosen, table, kind, source
):
    store = invented(engine=engine)
    if source == "SYN-other-table":
        source = "SYN-age" if table == "pub_population_municipality" else "SYN-count"
    row = next(r for r in store.tables[table] if r["municipality_code"] == "SYN-m2")
    row["source_id"] = source
    result = answer(store, **({"municipality_code": chosen} if chosen else {}))
    assert any(
        (e["status"], e.get("reason_key")) == ("NO_DATA", "chain_refused")
        for e in result.payload["entries"]
    )
    with served(store, tmp_path) as (client, _):
        body = posted(client, chosen)
        entries = body["payload"]["entries"]
        affected_kind = "year" if chosen and kind == "country_year" else kind
        failed = [
            e
            for e in entries
            if e["kind"] == affected_kind
            and e["period"] == row["period"]
            and (
                kind != "age_sex"
                or (e["age_group"], e["sex"]) == (row["age_group"], row["sex"])
            )
        ]
        assert failed
        assert all(
            (e["status"], e.get("reason_key")) == ("NO_DATA", "chain_refused")
            for e in failed
        )
        assert all(not {"bar", "fact_id", "share_fact_id"} & e.keys() for e in failed)
        assert all(e["status"] == "OK" for e in entries if e["kind"] != affected_kind)
        if kind == "age_sex":
            assert all(
                e["status"] == "OK"
                for e in entries
                if e["kind"] == "age_sex"
                and (e["age_group"], e["sex"]) != (row["age_group"], row["sex"])
            )


@pytest.mark.parametrize("engine", ["embedded", "postgres"])
def test_order_and_four_openings_are_independent(tmp_path, engine):
    store = invented(engine=engine)
    with served(store, tmp_path) as (client, _):
        country = posted(client)
        ids = [f["fact_id"] for f in country["facts"]]
        expected = {c["fact_id"]: c for c in EXPECTED["split"]["chains"]}
        assert {
            identity: opened(client, identity) for identity in reversed(ids)
        } == expected
        posted(client, "SYN-m2")
        with ThreadPoolExecutor(max_workers=4) as pool:
            assert (
                dict(
                    zip(
                        ids,
                        pool.map(lambda identity: opened(client, identity), ids),
                        strict=True,
                    )
                )
                == expected
            )
        posted(client)
        assert {identity: opened(client, identity) for identity in ids} == expected


@settings(max_examples=12, deadline=None)
@given(st.permutations(["SYN-men", "SYN-women", "SYN-women-m2"]))
def test_table_source_order_does_not_change_one_count(order):
    store = invented()
    rows = store.tables["fact_lineage"]
    rows.sort(
        key=lambda row: (
            order.index(row["source_id"]) if row["source_id"] in order else -1
        )
    )
    result = answer(store)
    mount = mount_for(store)
    mount.prepare_card(result)()
    entry = next(
        e
        for e in result.payload["entries"]
        if e["kind"] == "age_sex" and e["sex"] == "female"
    )
    assert mount.opened(entry["fact_id"], None)["lineage"]["sourceIds"] == [
        "SYN-women",
        "SYN-women-m2",
    ]


def test_answer_without_contribution_evidence_is_refused():
    store = invented()
    result = answer(store)
    missing = PublicResult(
        **{f.name: getattr(result, f.name) for f in fields(PublicResult)}
    )
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        mount_for(store).prepare_card(missing)


@pytest.mark.parametrize("sources", [(), ("SYN-count",)])
def test_projection_rechecks_own_table_source_membership(sources):
    store = invented()
    result = answer(store)
    mount = mount_for(store)
    mount.prepare_card(result)()
    fact = next(
        f for f in result.facts if f.lineage_ref == "lin_pub_population_age_sex"
    )
    # Change one private companion; keep its fact, table, identity and registry valid.
    _, binding = mount.emitted[fact.fact_id]
    binding = binding.model_copy(update={"rowSourceIds": sources})
    with pytest.raises(ValueError, match=r"^source_missing$"):
        mount.project(fact, binding)


@pytest.mark.parametrize("engine", ["embedded", "postgres"])
@pytest.mark.parametrize(
    "sources",
    [(), ("SYN-undeclared",), ("SYN-count",)],
    ids=["empty", "undeclared", "other-table"],
)
def test_opening_refuses_missing_figure_sources(tmp_path, engine, sources):
    store = invented(engine=engine)
    with served(store, tmp_path) as (client, mount):
        body = posted(client)
        age = next(e for e in body["payload"]["entries"] if e["kind"] == "age")
        identity = age["share_fact_id"]
        others = {
            f["fact_id"]: opened(client, f["fact_id"])
            for f in body["facts"]
            if f["fact_id"] != identity
        }
        fact, binding = mount.emitted[identity]
        mount.emitted[identity] = (
            fact,
            binding.model_copy(update={"rowSourceIds": sources}),
        )
        response = client.get("/api/facts/" + identity + "/lineage")
        assert response.status_code == 500
        assert response.json()["error"]["code"] == "INTERNAL"
        assert response.json()["error"]["message_key"] == "source_missing"
        assert {key: opened(client, key) for key in others} == others


@pytest.mark.parametrize("engine", ["embedded", "postgres"])
@pytest.mark.parametrize(
    "slots",
    [("value",), ("share",), ("value", "share")],
    ids=["count-only", "share-only", "both"],
)
@pytest.mark.parametrize(
    "sources", [(), ("SYN-undeclared",)], ids=["empty", "undeclared"]
)
def test_emit_withholds_the_whole_pair(monkeypatch, engine, slots, sources):
    from eii_product.tools import residents_reads

    store = invented(engine=engine)
    sound = answer(store)
    target = next(e for e in sound.payload["entries"] if e["kind"] == "age")
    original = residents_reads._contributions

    def changed(entry, *args, share, **kwargs):
        if entry["kind"] == "age" and entry["age_group"] == target["age_group"]:
            if ("share" if share else "value") in slots:
                return sources
        return original(entry, *args, share=share, **kwargs)

    monkeypatch.setattr(residents_reads, "_contributions", changed)
    result = answer(store)
    failed = next(
        e
        for e in result.payload["entries"]
        if e["kind"] == "age" and e["age_group"] == target["age_group"]
    )
    assert (failed["status"], failed.get("reason_key")) == ("NO_DATA", "chain_refused")
    assert not {"bar", "fact_id", "share_fact_id"} & failed.keys()
    withheld = {target["fact_id"], target["share_fact_id"]}
    assert {f.fact_id for f in result.facts} == {
        f.fact_id for f in sound.facts
    } - withheld
    assert dict(result.sources) == {
        key: value for key, value in sound.sources.items() if key not in withheld
    }
    assert [e for e in result.payload["entries"] if e is not failed] == [
        e for e in sound.payload["entries"] if e is not target
    ]
    assert all(
        e["status"] == "OK" for e in result.payload["entries"] if e is not failed
    )


def test_entry_missing_from_answer_is_refused():
    store = invented()
    result = answer(store)
    payload = dict(result.payload, entries=[])
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        mount_for(store).prepare_card(replace(result, payload=payload))


@pytest.mark.parametrize("engine", ["embedded", "postgres"])
@pytest.mark.parametrize("chosen", [None, "SYN-m2"])
def test_age_count_and_share_have_separate_sources(engine, chosen):
    store = invented(engine=engine)
    result = answer(store, **({"municipality_code": chosen} if chosen else {}))
    mount = mount_for(store)
    mount.prepare_card(result)()
    age = next(e for e in result.payload["entries"] if e["kind"] == "age")
    assert mount.opened(age["fact_id"], None)["lineage"]["sourceIds"] == ["SYN-age"]
    assert mount.opened(age["share_fact_id"], None)["lineage"]["sourceIds"] == [
        "SYN-age",
        "SYN-age-old",
    ]


@pytest.mark.parametrize("engine", ["embedded", "postgres"])
@pytest.mark.parametrize("chosen", [None, "SYN-m2"])
def test_multi_file_count_keeps_both_sources(engine, chosen):
    store = invented(engine=engine)
    result = answer(store, **({"municipality_code": chosen} if chosen else {}))
    mount = mount_for(store)
    mount.prepare_card(result)()
    female = next(
        e
        for e in result.payload["entries"]
        if e["kind"] == "age_sex" and e["sex"] == "female"
    )
    assert mount.opened(female["fact_id"], None)["lineage"]["sourceIds"] == (
        ["SYN-women", "SYN-women-m2"] if chosen is None else ["SYN-women-m2"]
    )


@pytest.mark.parametrize("engine", ["embedded", "postgres"])
@pytest.mark.parametrize("chosen", [None, "SYN-m2"])
def test_selection_order_and_bar_sources_are_not_operands(engine, chosen):
    store = invented(engine=engine)
    table = "pub_population_age_sex"
    store.tables["source_registry"].append(source_row("SYN-old-cube", "b" * 64))
    store.tables["fact_lineage"].append(lineage_row(table, "SYN-old-cube"))
    store.tables[table].extend(
        dict(r, period="2021", source_id="SYN-old-cube")
        for r in list(store.tables[table])
    )
    result = answer(store, **({"municipality_code": chosen} if chosen else {}))
    mount = mount_for(store)
    mount.prepare_card(result)()
    male = next(
        e
        for e in result.payload["entries"]
        if e["kind"] == "age_sex" and e["sex"] == "male"
    )
    assert mount.opened(male["fact_id"], None)["lineage"]["sourceIds"] == ["SYN-men"]
