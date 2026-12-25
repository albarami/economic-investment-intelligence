"""Provenance on an invented, verified mount with two parcel contributors."""

from dataclasses import replace
from datetime import date
from pathlib import Path

import public_release_fixture as fixture
import pytest
from product.tests.test_mounted_release_http import load_cards
from product.tests.test_mounted_release_http import mounted as mounted
from product.tests.test_mounted_release_http import unasked as unasked
from product.tests.test_public_routes_guards import violations

from eii_product.api.address_search import SOURCE_URL
from eii_product.api.public_layers import read_layer
from eii_product.store.protocol import QueryResult

ADDRESS = "gis_address"
ADDRESS_URL = (
    SOURCE_URL + "/0/query?where=1%3D1&outFields=INVENTED_ID%2CINVENTED_ZONE"
    "&orderByFields=INVENTED_ID&resultOffset=0&resultRecordCount=1"
    "&returnGeometry=true&outSR=4326&f=json"
)
QUERY = {"zone": "71", "street": "802", "building": "9"}
FIELDS = {
    "licenceBasis": "licence_basis",
    "termsWords": "terms_words",
    "termsReadOn": "terms_read_on",
}


def _load_credit(folder, terms_words, terms_read_on):
    source = dict(
        fixture._source_record(),
        source_id=ADDRESS,
        sha256="cd" * 32,
        publisher="INVENTED address publisher",
        title="INVENTED address points",
        url=ADDRESS_URL,
        licence_basis="owner_decision",
    )
    tables = []
    for table in fixture._cards_tables():
        rows = list(table.rows)
        if table.name == "source_registry":
            rows.append(
                {
                    **rows[0],
                    **source,
                    "retrieved_on": date.fromisoformat(source["retrieved_on"]),
                    "terms_words": terms_words,
                    "terms_read_on": terms_read_on,
                }
            )
        if table.name == "fact_lineage":
            rows = [
                dict(r, source_id=ADDRESS)
                if r["table_name"] == "pub_address_point"
                else r
                for r in rows
            ]
            parcel = next(r for r in rows if r["table_name"] == "pub_parcel")
            rows.append(dict(parcel, source_id=ADDRESS))
        if table.name == "pub_address_point":
            rows = [
                dict(
                    rows[0],
                    source_id=ADDRESS,
                    feature_key="fea-invented-address",
                    building_subtype=None,
                    **{key + "_number": value for key, value in QUERY.items()},
                )
            ]
        tables.append(replace(table, rows=tuple(rows)))
    identity = fixture.write_public_only(
        folder, fixture._scalars(), (*fixture._cards_sources(), source), tables
    )
    return load_cards(folder, identity)


@pytest.fixture(scope="module")
def loaded(tmp_path_factory):
    folder = tmp_path_factory.mktemp("mounted-credit")
    return _load_credit(folder, "  INVENTED address terms  ", "2025-04-13")


@pytest.fixture(scope="module")
def pending_loaded(tmp_path_factory):
    folder = tmp_path_factory.mktemp("mounted-credit-pending")
    return _load_credit(folder, "terms to be read", "pending")


def projections(client, layer):
    body = client.get("/api/layers/" + layer).json()
    assert body["facts"]
    identifier = body["facts"][0]["fact_id"]
    chain = client.get(f"/api/facts/{identifier}/lineage").json()
    return {"layer": body["payload"]["sources"], "lineage": chain["sources"]}


@pytest.mark.parametrize("view", ["layer", "lineage"])
@pytest.mark.parametrize("field", FIELDS)
def test_p3_each_source_keeps_its_own_credit(mounted, view, field):
    client, _, rows = mounted
    sources = projections(client, "parcels")[view]
    assert sorted(s["sourceId"] for s in sources) == [ADDRESS, fixture.SOURCE_ID]
    by_id = {s["source_id"]: s for s in rows["source_registry"]}
    assert len({by_id[s["sourceId"]][FIELDS[field]] for s in sources}) == 2
    for source in sources:
        original = by_id[source["sourceId"]]
        assert source.get(field) == original[FIELDS[field]]
        if view == "layer":
            assert source["publisher"] == [
                {"kind": "plain", "text": original["publisher"]}
            ]
        else:
            assert source["publisher"] == original["publisher"]


@pytest.mark.parametrize("view", ["layer", "lineage"])
def test_p2_terms_date_is_not_retrieval(mounted, view):
    for source in projections(mounted[0], "parcels")[view]:
        assert source.get("termsReadOn") in {"2025-04-13", fixture.SOURCE_TERMS_READ_ON}
        assert source["termsReadOn"] != source["retrievalDate"]


@pytest.mark.parametrize("view", ["layer", "lineage"])
def test_p8_literal_credit(mounted, view):
    (source,) = projections(mounted[0], "night_lights")[view]
    assert (source.get("termsWords"), source.get("termsReadOn")) == (
        "terms to be read",
        "pending",
    )


@pytest.mark.parametrize("column", [*FIELDS.values(), "retrieved_on"])
def test_p2_p3_fixed_read_substitution_refuses_chain(
    mounted, unasked, monkeypatch, column
):
    client, store, rows = mounted
    fact = client.get("/api/layers/parcels").json()["facts"][0]
    fetch = store.fetch
    sibling = next(r for r in rows["source_registry"] if r["source_id"] == ADDRESS)
    field = "terms_read_on" if column == "retrieved_on" else column
    wrong = str(sibling[column])

    def altered(query, params):
        result = fetch(query, params)
        if query.name != "sector_facts_sources" or field not in result.columns:
            return result
        return QueryResult(
            result.columns,
            tuple(
                tuple(
                    wrong if key == field else v
                    for key, v in zip(result.columns, row, strict=True)
                )
                if row[result.columns.index("source_id")] == fixture.SOURCE_ID
                else row
                for row in result.rows
            ),
        )

    monkeypatch.setattr(store, "fetch", altered)
    mount = client.app.state.release_mount
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        mount.project(*mount.emitted[fact["fact_id"]])
    response = unasked[0].get("/api/layers/parcels")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "INTERNAL"


@pytest.mark.parametrize("field", FIELDS)
def test_p3_layer_credit_checked_even_if_second_read_is_clean(mounted, field):
    client, store, rows = mounted
    body = read_layer(store, "parcels", None)
    sibling = next(r for r in rows["source_registry"] if r["source_id"] == ADDRESS)
    source = next(
        s for s in body["payload"]["sources"] if s["sourceId"] == fixture.SOURCE_ID
    )
    source[field] = sibling[FIELDS[field]]
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        client.app.state.release_mount.layer(body)


def test_mounted_address_credit(mounted):
    client, _, rows = mounted
    held = next(r for r in rows["source_registry"] if r["source_id"] == ADDRESS)
    body = client.post("/api/address-search/structured", json=QUERY).json()
    assert body["status"] == "found"
    (row,) = body["candidates"]
    for key in ("source_id", "publisher", *FIELDS.values()):
        assert row[key] == held[key]
    assert row["source_sha256"] == held["sha256"]
    assert row["retrieved_on"] == str(held["retrieved_on"]) != row["terms_read_on"]
    assert row["source_url"] == SOURCE_URL
    assert held["url"] == ADDRESS_URL
    assert row["licence_id"] == held["licence"]


def credit_violations(path, text):
    found = violations(text, path.name) if path.suffix == ".py" else set()
    if any(token in text for token in ("custodian/", "sources.yaml", "data/vault")):
        found.add("custodian_read")
    if "eii_custodian" in text:
        found.add("custodian")
    return found


@pytest.mark.parametrize(
    "path",
    [
        Path("core/src/eii_core/facts.py"),
        *(
            Path("product/src/eii_product/api", name + ".py")
            for name in ("release", "public_layers", "address_search", "app")
        ),
        *(
            Path("product/src/eii_product/store/sql/sector_facts_sources." + suffix)
            for suffix in ("sql", "toml")
        ),
        *(
            Path("web/src", name)
            for name in (
                "api/release.ts",
                "facts/types.ts",
                "facts/registry.ts",
                "facts/SourceChainDrawer.tsx",
                "facts/SourceCredit.tsx",
                "stage/buildings3d.ts",
                "stage/map-credits.ts",
            )
        ),
    ],
)
def test_p5_credit_path_stays_on_product_plane(path):
    text = path.read_text()
    assert credit_violations(path, text) == set()
    assert credit_violations(path, text + "\nimport eii_custodian") == {"custodian"}
    assert credit_violations(
        path, text + '\nopen("custodian/publicdata/sources.yaml")'
    ) == {"custodian_read"}


def test_layer_rejects_source_outside_held_registry(mounted):
    client, store, _ = mounted
    body = read_layer(store, "parcels")
    body["payload"]["sources"][0]["sourceId"] = "INVENTED-absent"
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        client.app.state.release_mount.layer(body)


def test_missing_read_column_withholds_layer_and_refuses_lineage(mounted, monkeypatch):
    client, store, _ = mounted
    mount = client.app.state.release_mount
    fact = client.get("/api/layers/parcels").json()["facts"][0]
    fetch = store.fetch

    def without_date(query, params):
        result = fetch(query, params)
        if query.name != "sector_facts_sources":
            return result
        index = result.columns.index("terms_read_on")

        def omit(row):
            return row[:index] + row[index + 1 :]

        return QueryResult(omit(result.columns), tuple(map(omit, result.rows)))

    monkeypatch.setattr(store, "fetch", without_date)
    body = read_layer(store, "parcels")
    assert body["status"] == "NO_DATA"
    assert body["facts"] == body["payload"]["layers"][0]["features"] == []
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        mount.project(*mount.emitted[fact["fact_id"]])


def test_layer_with_layers_but_without_sources_refuses_chain(mounted):
    """Behaviour: a non-empty layer body never defaults missing credit to empty."""
    client, store, _ = mounted
    body = read_layer(store, "parcels")
    assert body["payload"]["layers"]
    del body["payload"]["sources"]
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        client.app.state.release_mount.layer(body)


def test_invalid_credit_withholds_parcel_layer(mounted, monkeypatch):
    """A present but invalid basis must refuse before any geometry is emitted."""
    _, store, _ = mounted
    fetch = store.fetch

    def invalid_basis(query, params):
        result = fetch(query, params)
        if query.name != "sector_facts_sources":
            return result
        rows = list(result.rows)
        source = list(rows[0])
        source[result.columns.index("licence_basis")] = "dataset_extra"
        rows[0] = tuple(source)
        return QueryResult(result.columns, tuple(rows))

    assert read_layer(store, "parcels")["status"] == "ok"
    monkeypatch.setattr(store, "fetch", invalid_basis)
    body = read_layer(store, "parcels")
    assert body["status"] == "NO_DATA"
    assert body["payload"]["withheld"] == [{"reason_key": "chain_refused"}]
    assert body["facts"] == body["payload"]["layers"][0]["features"] == []
    assert body["payload"]["sources"] == []
