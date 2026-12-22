"""Decision 0187 from invented reviewed walks to the release boundary."""

import json
from decimal import Decimal

import pytest
from custodian.tests import test_places_stage as stage
from custodian.tests.fixtures.places.invented import place_row, write_places
from custodian.tests.test_places_build_survivors2 import _Areas, _build, _pub_place
from custodian.tests.test_places_display import _area
from custodian.tests.test_production_adapters import context
from custodian.tests.test_release_spec_draft import setup as draft_inputs
from public_assembly_fixture import dump

from eii_core.calc import scan_places
from eii_custodian.publicdata.places import display
from eii_custodian.publicdata.places.stage import run_places_stage
from eii_custodian.release import producer
from eii_custodian.release.spec_draft import DRAFT, draft

_REPORT = "places_s2_t06/build_report.json"
_TRANSFORM = (
    "eii_custodian.publicdata.assembly_adapters.Production.frame.display_context."
    "PUB52_reviewed_walk_10min.places.area.v1.PUB51_resolve_duplicates@1"
)
_OTHER_WALK = _TRANSFORM.replace("area.v1", "area.v2")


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
    report = json.loads((reviewed / "build_report.json").read_bytes())
    assert report.get("display_context_transform") == _TRANSFORM


def _frame(tmp_path, value="showcase", *, nullable=True, report=None, phase="frame"):
    spec, listing = draft_inputs(tmp_path)
    gis = json.loads((tmp_path / "assembly/gis_property_singles.json").read_bytes())
    build = context(tmp_path)
    build.receipts = gis["source_chain"]
    key = "INVENTED-source"
    row = dict(place_id="SYN-A", display_context=value, source_id=key)
    build.table("pub_place", [row], (key,))
    if report is None:
        report = {"display_context_transform": _TRANSFORM}
    files = {_REPORT: dump(tmp_path / _REPORT, report)}
    build.record(phase, {"tables": build.tables, "files": files})
    spec["tables"].append(
        dict(
            name="pub_place",
            phase=phase,
            columns=[
                dict(name="place_id", logical_type="string", nullable=False),
                dict(name="display_context", logical_type="string", nullable=nullable),
            ],
            source_keys=[key],
        )
    )
    dump(tmp_path / producer.SPEC, spec)
    return tmp_path / f"assembly/{phase}.json", listing


def _set_record_transform(path, transform):
    record = json.loads(path.read_bytes())
    record["display_context_transform"] = transform
    dump(path, record)


@pytest.mark.parametrize("value", ["absorbed", "showcase", "outside", None])
def test_reviewed_walk_and_pub51_method_lineage(tmp_path, value):
    path, _ = _frame(tmp_path, value)
    record = json.loads(path.read_bytes())
    assert "display_context_transform" not in record
    candidate = producer._candidate(tmp_path, None)
    assert candidate["files"][_REPORT] == record["files"][_REPORT]
    tables = {t["name"]: t for t in candidate["tables"]}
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


def test_missing_display_column(tmp_path):
    path, _ = _frame(tmp_path)
    record = json.loads(path.read_bytes())
    del record["tables"]["pub_place"][0]["display_context"]
    dump(path, record)
    spec = json.loads((tmp_path / producer.SPEC).read_bytes())
    spec["tables"][-1]["columns"].pop()
    dump(tmp_path / producer.SPEC, spec)
    with pytest.raises(ValueError, match=r"^producer_schema_refused$"):
        producer._candidate(tmp_path, None)


@pytest.mark.parametrize("misplaced", [False, True], ids=["absent", "under_assembly"])
def test_missing_places_report(tmp_path, misplaced):
    _frame(tmp_path)
    report = tmp_path / _REPORT
    if misplaced:
        other = tmp_path / "assembly" / _REPORT
        other.parent.mkdir()
        report.rename(other)
    else:
        report.unlink()
    with pytest.raises(ValueError, match=r"^producer_receipt_missing$"):
        producer._candidate(tmp_path, None)


def test_changed_places_report(tmp_path):
    _frame(tmp_path)
    report = tmp_path / _REPORT
    report.write_bytes(report.read_bytes() + b" ")
    with pytest.raises(ValueError, match=r"^producer_hash_mismatch$"):
        producer._candidate(tmp_path, None)


@pytest.mark.parametrize("files", [{}, None, []], ids=["no_entry", "null", "list"])
def test_unbound_places_report(tmp_path, files):
    path, _ = _frame(tmp_path)
    record = json.loads(path.read_bytes())
    record["files"] = files
    dump(path, record)
    with pytest.raises(ValueError, match=r"^producer_schema_refused$"):
        producer._candidate(tmp_path, None)


def test_report_without_transform(tmp_path):
    path, _ = _frame(tmp_path, report={})
    _set_record_transform(path, _TRANSFORM)
    with pytest.raises(ValueError, match=r"^producer_chain_incomplete$"):
        producer._candidate(tmp_path, None)


def test_unbound_walk_version(tmp_path):
    _frame(tmp_path, report={"display_context_transform": _OTHER_WALK})
    with pytest.raises(ValueError, match=r"^producer_chain_incomplete$"):
        producer._candidate(tmp_path, None)


def test_frame_cannot_override_report(tmp_path):
    path, _ = _frame(tmp_path)
    _set_record_transform(path, _OTHER_WALK)
    candidate = producer._candidate(tmp_path, None)
    lineage = next(t for t in candidate["tables"] if t["name"] == "fact_lineage")
    (place,) = [row for row in lineage["rows"] if row["table_name"] == "pub_place"]
    assert place["transform"] == _TRANSFORM


def test_pub_place_must_come_from_frame(tmp_path):
    path, _ = _frame(tmp_path, phase="series_stage")
    _set_record_transform(path, _TRANSFORM)
    with pytest.raises(ValueError, match=r"^producer_schema_refused$"):
        producer._candidate(tmp_path, None)


def test_draft_and_producer_require_same_walk_version(tmp_path):
    _, listing = _frame(tmp_path, report={"display_context_transform": _OTHER_WALK})
    with pytest.raises(ValueError, match=r"^producer_chain_incomplete$"):
        draft(tmp_path, listing)
    assert not (tmp_path / DRAFT).exists()
    with pytest.raises(ValueError, match=r"^producer_chain_incomplete$"):
        producer._candidate(tmp_path, None)
