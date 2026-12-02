"""Restricted GIS replay through the real writer, with invented responses only."""

import json
from urllib.parse import urlsplit

import pytest
from custodian.data_tests import local_expectations as local
from custodian.data_tests.restricted_cases import case_by_id
from custodian.tests.test_gis_boundaries_registered import _feature
from custodian.tests.test_gis_paged import _clock, _LayerTransport, _sleep

from eii_custodian.publicdata.fetch.build import fetch_entry
from eii_custodian.publicdata.fetch.receipts import commit_pair, sha256_hex
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.fetch.snapshots import read_snapshot

CASES = (
    ("GIS-ZONES", "gis_boundaries"),
    ("GIS-MUNICIPALITIES", "gis_municipalities"),
    ("GIS-DISTRICTS", "gis_districts"),
)


NEW_METADATA = {
    "gis_municipalities": (
        "MunicipalityA",
        "Municipality",
        2000,
        (
            ("MNCP_KEY", "esriFieldTypeInteger"),
            ("MNCP_NO", "esriFieldTypeInteger"),
            ("STARTDATE", "esriFieldTypeDate"),
            ("ENDDATE", "esriFieldTypeDate"),
            ("CODE", "esriFieldTypeString"),
            ("ANAME", "esriFieldTypeString"),
            ("ENAME", "esriFieldTypeString"),
            ("SOURCE", "esriFieldTypeInteger"),
            ("RELIABLE", "esriFieldTypeInteger"),
            ("SHAPE", "esriFieldTypeGeometry"),
            ("SHAPE.AREA", "esriFieldTypeDouble"),
            ("SHAPE.LEN", "esriFieldTypeDouble"),
        ),
    ),
    "gis_districts": (
        "DistrictsAr",
        "Landplan District Area",
        1000,
        (
            ("DIST_KEY", "esriFieldTypeInteger"),
            ("DIST_NO", "esriFieldTypeInteger"),
            ("STARTDATE", "esriFieldTypeDate"),
            ("ENDDATE", "esriFieldTypeDate"),
            ("CODE", "esriFieldTypeString"),
            ("ANAME", "esriFieldTypeString"),
            ("ENAME", "esriFieldTypeString"),
            ("SOURCE", "esriFieldTypeInteger"),
            ("RELIABLE", "esriFieldTypeInteger"),
            ("KEY_NO", "esriFieldTypeDouble"),
            ("SHAPE", "esriFieldTypeGeometry"),
            ("SHAPE.AREA", "esriFieldTypeDouble"),
            ("SHAPE.LEN", "esriFieldTypeDouble"),
        ),
    ),
}


def expected_new_row(boundaries, key):
    service, _, _, fields = NEW_METADATA[key]
    kinds = {
        "esriFieldTypeInteger": "integer",
        "esriFieldTypeDate": "integer",
        "esriFieldTypeString": "string",
        "esriFieldTypeGeometry": "object",
        "esriFieldTypeDouble": "number",
    }
    url = f"https://services.gisqatar.org.qa/server/rest/services/Vector/{service}/MapServer"
    return dict(
        boundaries,
        key=key,
        source_id=key,
        title_en=service,
        url=url,
        landing_url=url,
        layer=1,
        nightly_live_fetch=False,
        columns=[{"name": name, "type": kinds[kind]} for name, kind in fields],
        basis_note="Boundary polygons; kept fields from the service metadata read on 2026-11-17 without sign-in; EMP_NUM, GFCODE, GLOBALID and the service row id OBJECTID left out.",
    )


def written(cache, case_id):
    case = case_by_id(case_id)
    entry = next(row for row in load_registry() if row.key == case.source_key)
    feature = _feature(entry.columns)
    transport = _LayerTransport([feature, feature, feature], max_count=7)
    assert fetch_entry(entry, transport, cache, _clock, _sleep) is None
    indexes = list((cache / entry.key / "index").glob("*.json"))
    assert len(indexes) == 1
    digest = indexes[0].stem
    snapshot = read_snapshot(cache / entry.key, digest)
    (cache / "method_pins.json").write_text(json.dumps({entry.key: digest}))
    return case, entry, snapshot, transport


@pytest.mark.parametrize("case_id,key", CASES)
def test_writer_to_replay(tmp_path, case_id, key):
    case, entry, snapshot, transport = written(tmp_path, case_id)
    result = local.replay(tmp_path, case)
    assert result.values == {"rows": "3"}
    assert case.source_key == key
    assert case.source_ids == (key,)
    assert case.geography == (key,)
    assert result.lineage[0].source_key == key
    assert result.lineage[0].sha256 == sha256_hex(snapshot.body)
    pages = [url for url in transport.urls if "outFields" in url]
    assert len(pages) == 1
    assert result.lineage[0].fetch_url == pages[0]
    assert urlsplit(pages[0]).path == urlsplit(case.selectors[0]).path + "/query"
    assert entry.release_tables == ()


@pytest.mark.parametrize("key", ["gis_municipalities", "gis_districts"])
def test_new_registry_rows(key):
    entries = {row.key: row for row in load_registry()}
    assert key in entries
    row = entries[key]
    assert row.source_id == key
    assert row.layer == 1
    assert row.fetch_host == "services.gisqatar.org.qa"
    assert row.licence_basis == "owner_decision"
    assert row.decision_record == "0026"
    assert row.nightly_live_fetch is False
    assert row.commit_allowed is False
    assert row.release_tables == ()


def altered(cache, entry, snapshot, *, body=None, fetch_url=None):
    """Change one input of a writer-produced snapshot, retaining valid hashes."""
    body = snapshot.body if body is None else body
    digest = sha256_hex(body)
    receipt = dict(snapshot.sidecar, sha256=digest, bytes=len(body))
    if fetch_url is not None:
        receipt["fetch_url"] = fetch_url
    # Isolate the changed snapshot from the immutable original.
    target = cache / "altered"
    commit_pair(target / entry.key, digest, "json", body, receipt)
    (target / "method_pins.json").write_text(json.dumps({entry.key: digest}))
    return target


@pytest.mark.parametrize("case_id,key", CASES)
@pytest.mark.parametrize(
    "change", ["service", "bare", "layer", "host", "missing", "undeclared"]
)
def test_written_receipt_refusals(tmp_path, case_id, key, change):
    case, entry, snapshot, _ = written(tmp_path, case_id)
    assert local.replay(tmp_path, case).values == {"rows": "3"}
    address = snapshot.sidecar["fetch_url"]
    body = None
    reason = "service_mismatch"
    if change == "service":
        address = address.replace("/Vector/", "/Vector/SYN-OTHER/")
    elif change == "bare":
        address = entry.url
    elif change == "layer":
        address = address.replace(f"/{entry.layer}/query", "/9/query")
    elif change == "host":
        address = address.replace(entry.fetch_host, "example.invalid")
    else:
        payload = json.loads(snapshot.body)
        if change == "missing":
            payload["layers"][0]["layer_id"] = 9
            reason = "layer_missing"
        else:
            payload = {"count": 3, "features": payload["layers"][0]["features"]}
            reason = "source_invalid"
        body = json.dumps(payload).encode()
    target = altered(tmp_path, entry, snapshot, body=body, fetch_url=address)
    with pytest.raises(local.ExpectationError, match=f"^{case_id}:{reason}$"):
        local.replay(target, case)


@pytest.mark.parametrize("key", NEW_METADATA)
def test_new_declarations_and_exact_rows(key):
    from eii_custodian.publicdata.fetch.registry import read_yaml, registry_path
    from eii_custodian.publicdata.gis.fields import declaration_for

    rows = read_yaml(registry_path())["sources"]
    boundaries = next(row for row in rows if row["key"] == "gis_boundaries")
    assert [row for row in rows if row["key"] == key] == [
        expected_new_row(boundaries, key)
    ]
    declaration = declaration_for(key)
    assert declaration is not None
    assert len(declaration.layers) == 1
    layer = declaration.layers[0]
    service, name, limit, fields = NEW_METADATA[key]
    assert layer.service_path == f"/server/rest/services/Vector/{service}/MapServer"
    assert layer.layer_id == 1
    assert layer.layer_name == name
    assert layer.page_limit == limit
    assert layer.geometry == "polygon"
    assert tuple((field.name, field.esri_type) for field in layer.fields) == fields


def test_new_sources_have_pack_and_registry_rows():
    from pathlib import Path

    from eii_custodian.publicdata import completeness as c
    from eii_custodian.publicdata.assembly_sources import FAMILY_COUNTS

    pack = c.pack_sources(
        Path("docs/04_PUBLIC_DATA_PACK.md").read_text(), FAMILY_COUNTS
    )
    record = c.check(
        entries=load_registry(),
        pack=pack,
        inventory=dict.fromkeys(c.TASK_SOURCES, ()),
        catalogue=set(),
        receipts={},
        outputs={},
        absences={},
        cached_source_ids=(),
    )
    assert not [
        row
        for row in record
        if row["id"] in NEW_METADATA
        and row["reason"].startswith("source_completeness:")
    ]


@pytest.mark.parametrize("key", NEW_METADATA)
def test_task_inventory_requires_missing_sources(key):
    from eii_custodian.publicdata import completeness as c

    record = c.check(
        entries=[],
        pack=c.Pack({}, frozenset()),
        inventory=dict.fromkeys(c.TASK_SOURCES, ()),
        catalogue=set(),
        receipts={},
        outputs={},
        absences={},
        cached_source_ids=(),
    )
    for reason in ("missing registry source", "missing pack source"):
        assert {
            "id": key,
            "state": "failed",
            "reason": "source_completeness: " + reason,
        } in record


@pytest.mark.parametrize(
    "address",
    [
        "https://[broken",
        "http://services.gisqatar.org.qa/server/rest/services/Vector/ZonesA/MapServer/0/query",
        "https://services.gisqatar.org.qa:443/server/rest/services/Vector/ZonesA/MapServer/0/query",
        "credentials",
        "https://services.gisqatar.org.qa/server/rest/services/Vector/ZonesA/MapServer/0/query#SYN-fragment",
    ],
)
def test_non_writer_addresses_refuse(tmp_path, address):
    case, entry, snapshot, _ = written(tmp_path, "GIS-ZONES")
    if address == "credentials":
        address = snapshot.sidecar["fetch_url"].replace(
            "https://", "https://SYN-user" + chr(64)
        )
    target = altered(tmp_path, entry, snapshot, fetch_url=address)
    with pytest.raises(local.ExpectationError, match=r"^GIS-ZONES:service_mismatch$"):
        local.replay(target, case)


def test_only_query_string_is_ignored(tmp_path, monkeypatch):
    from hypothesis import given, settings
    from hypothesis import strategies as st

    case, entry, snapshot, _ = written(tmp_path, "GIS-ZONES")
    _, chain = local.read_gis(tmp_path, case)
    path = urlsplit(chain.fetch_url).path
    entries = load_registry()
    # Hold the actual committed registry fixed while varying only the query.
    # Repeated whole-registry parsing is unrelated to this property.
    monkeypatch.setattr(local, "load_registry", lambda: entries)

    @settings(max_examples=15, deadline=None)
    @given(st.text(alphabet="abcXYZ123=&%", min_size=0, max_size=20))
    def check(query):
        # Each generated case has an isolated snapshot; no mutable production cache.
        target = tmp_path / ("SYN-" + sha256_hex(query.encode()))
        address = f"https://{entry.fetch_host}{path}?{query}"
        cache = altered(target, entry, snapshot, fetch_url=address)
        assert local.replay(cache, case).values == {"rows": "3"}

    check()


@pytest.mark.parametrize(
    "case_id,other_id",
    [
        ("GIS-ZONES", "GIS-MUNICIPALITIES"),
        ("GIS-MUNICIPALITIES", "GIS-DISTRICTS"),
        ("GIS-DISTRICTS", "GIS-ZONES"),
    ],
)
def test_other_service_bytes_under_the_right_key(tmp_path, case_id, other_id):
    case, entry, snapshot, _ = written(tmp_path / "right", case_id)
    _, _, other, _ = written(tmp_path / "other", other_id)
    assert local.replay(tmp_path / "right", case).values == {"rows": "3"}
    # Substitute one source snapshot: its actual writer-produced body and URL,
    # under the case's correct key with valid body/receipt hashes.
    target = altered(
        tmp_path,
        entry,
        snapshot,
        body=other.body,
        fetch_url=other.sidecar["fetch_url"],
    )
    with pytest.raises(local.ExpectationError, match=f"^{case_id}:service_mismatch$"):
        local.replay(target, case)
