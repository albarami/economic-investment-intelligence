"""Decision 0187 from invented reviewed walks to the release boundary."""

import json
from datetime import date
from decimal import Decimal

import pytest
from custodian.tests import test_places_stage as stage
from custodian.tests.fixtures.places.invented import place_row, write_places
from custodian.tests.test_places_build_survivors2 import _Areas, _build, _pub_place
from custodian.tests.test_places_display import _area
from custodian.tests.test_production_adapters import context
from product.tests.test_tools_http import service as service
from public_assembly_fixture import dump, inputs

from eii_core.calc import scan_places
from eii_custodian.publicdata.places import display
from eii_custodian.publicdata.places.stage import run_places_stage
from eii_custodian.release import producer
from eii_product.api.public_layers import public_point_snapshot

_TRANSFORM = (
    "eii_custodian.publicdata.assembly_adapters.Production.frame.display_context."
    "PUB52_reviewed_walk_10min.places.area.v1.PUB51_resolve_duplicates@1"
)


def test_duplicate_context_precedes_walk_and_status():
    keeper = _pub_place()
    other = _pub_place(place_id="SYN-B", confidence=Decimal("0.7500"))
    inside = _pub_place(place_id="SYN-C", name="SYN Other")
    outcome = display.resolve_duplicates(
        [keeper, other, inside], frozenset({"SYN-C"}), {"SYN-B": "verified_open"}
    )
    assert outcome.display_context == {
        keeper.place_id: "outside",
        "SYN-B": "absorbed",
        "SYN-C": "showcase",
    }
    assert outcome.shown == {keeper.place_id}
    assert display.CONFIDENCE_MIN is scan_places.CONFIDENCE_MIN


@pytest.mark.parametrize(
    "provider, areas, reason",
    [
        (None, True, "showcase_areas_pending"),
        (_Areas(), False, None),
        (_Areas(stand_in=True), True, None),
        (_Areas(fails=("SYN-LAND",)), True, "showcase area error: engine_failed"),
    ],
    ids=["no_provider", "no_walks", "stand_in", "blocked"],
)
def test_unproven_walk_keeps_reason(tmp_path, provider, areas, reason):
    path = tmp_path / "places.parquet"
    write_places(path, [place_row()])
    built = _build(
        path,
        area_provider=provider,
        showcase_areas=(_area("SYN-P-A"),) if areas else (),
    )
    if reason is None:
        assert not any(note.startswith("showcase") for note in built.report)
    else:
        assert reason in built.report
    assert built.display_context == {"SYN-P-A": None}


def test_pending_stage_writes_null(tmp_path):
    review = stage._review(tmp_path, verified="", candidates=False, areas=False)
    places = stage._places(tmp_path, stage._food()[:1])
    outcome = run_places_stage(stage._config(tmp_path, review, places))
    assert "showcase_areas_pending" in outcome.report
    (row,) = stage._lines(outcome.directory / "pub_place.jsonl")
    assert "display_context" in row and row["display_context"] is None


@pytest.fixture
def reviewed(tmp_path):
    verified = stage._verified_filled() + stage._verified("SYN-DROP")
    review = stage._review(tmp_path, verified=verified)
    edges = stage._edges()
    drop = dict(edges[1], id="SYN-DROP", place_id="SYN-DROP", confidence=0.75)
    places = stage._places(tmp_path, [*stage._food(), *edges, drop])
    stage._buildings(tmp_path)
    stage._areas(tmp_path)
    return run_places_stage(stage._config(tmp_path, review, places, fsq=True)).directory


def test_reviewed_stage_context(reviewed):
    rows = stage._lines(reviewed / "pub_place.jsonl")
    contexts = {r["place_id"]: r.get("display_context") for r in rows}
    assert contexts["SYN-IN"] == "showcase"
    assert contexts["SYN-OUT"] == "outside"
    assert contexts["SYN-DROP"] == "absorbed"
    assert (
        next(r for r in rows if r["place_id"] == "SYN-OUT")["merged_ids"] == "SYN-DROP"
    )


def test_stage_http_and_snapshot_agree_on_one_outline(reviewed, service):
    """The test bridges invented rows. The product receives only typed store reads."""
    client, _, store, _ = service
    report = json.loads((reviewed / "build_report.json").read_text())
    expected = {"public_places:" + key for key in report["shown"]}
    source = store.tables["pub_place"][0]["source_id"]
    store.tables["pub_place_fsq"] = []
    store.tables["pub_place"] = [
        dict(
            row,
            source_id=source,
            confidence=Decimal(row["confidence"]),
            lon=Decimal(row["lon"]),
            lat=Decimal(row["lat"]),
        )
        for row in stage._lines(reviewed / "pub_place.jsonl")
    ]
    store.tables["pub_place_verification"] = [
        dict(row, source_id=source, check_date=date.fromisoformat(row["check_date"]))
        for row in stage._lines(reviewed / "pub_place_verification.jsonl")
    ]
    layer = client.get("/api/layers/public_places").json()["payload"]["layers"][0]
    snapshot = public_point_snapshot(store)["public_places"]
    assert {f["feature_id"] for f in layer["features"]} == expected
    assert {p[0] for p in snapshot} == expected


def _frame(tmp_path, value="showcase", *, nullable=True):
    spec = inputs(tmp_path)
    phase = json.loads((tmp_path / "assembly/gis_property_singles.json").read_bytes())
    build = context(tmp_path)
    build.receipts = phase["source_chain"]
    key = "INVENTED-source"
    row = dict(place_id="SYN-A", display_context=value, source_id=key)
    build.table("pub_place", [row], (key,))
    build.record("frame", {"tables": build.tables})
    spec["tables"].append(
        dict(
            name="pub_place",
            phase="frame",
            columns=[
                dict(name="place_id", logical_type="string", nullable=False),
                dict(name="display_context", logical_type="string", nullable=nullable),
            ],
            source_keys=[key],
        )
    )
    dump(tmp_path / producer.SPEC, spec)
    return tmp_path / "assembly/frame.json"


@pytest.mark.parametrize("value", ["absorbed", "showcase", "outside", None])
def test_reviewed_walk_and_pub51_method_lineage(tmp_path, value):
    path = _frame(tmp_path, value)
    record = json.loads(path.read_bytes())
    assert record.get("display_context_transform") == _TRANSFORM
    tables = {t["name"]: t for t in producer._candidate(tmp_path, None)["tables"]}
    assert tables["pub_place"]["rows"][0]["display_context"] == value
    assert tables["pub_place"]["columns"][1]["nullable"] is True
    assert [
        row["transform"]
        for row in tables["fact_lineage"]["rows"]
        if row["table_name"] == "pub_place"
    ] == [_TRANSFORM]


def test_unknown_release_context(tmp_path):
    _frame(tmp_path, "outside_area")
    with pytest.raises(ValueError, match=r"^producer_schema_refused$"):
        producer._candidate(tmp_path, None)


def test_reviewed_column_must_be_nullable(tmp_path):
    _frame(tmp_path, nullable=False)
    with pytest.raises(ValueError, match=r"^producer_schema_refused$"):
        producer._candidate(tmp_path, None)


def test_unbound_walk_version(tmp_path):
    path = _frame(tmp_path)
    record = json.loads(path.read_bytes())
    record["display_context_transform"] = _TRANSFORM.replace("area.v1", "area.v2")
    dump(path, record)
    with pytest.raises(ValueError, match=r"^producer_chain_incomplete$"):
        producer._candidate(tmp_path, None)
