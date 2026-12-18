"""F1 and F2: the accident producer and the release-build start check.

Invented snapshots, reviews and zone codes only. Helpers are imported from the
existing accident tests and the operations envelope; nothing is copied.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import replace
from datetime import date
from pathlib import Path

import pytest
from custodian.tests.singles_entries import _loaded
from custodian.tests.test_accident_start import (
    CASES,
    RUN_NAME,
    SPANS,
    STAMP,
    _audit,
    _build,
    _requests,
)
from custodian.tests.test_operations_assembly import envelope
from custodian.tests.test_production_adapters import context

from eii_core.manifest import canonical_json
from eii_custodian.publicdata.accident_start import AccidentStartRefused
from eii_custodian.publicdata.accidents import (
    COVERAGE_KEYS,
    SOURCE_MISSING_CAVEAT,
    AccidentRefusal,
)
from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.assembly_adapters import Production
from eii_custodian.publicdata.assembly_io import write_record
from eii_custodian.publicdata.fetch.partitions import partition_spans
from eii_custodian.publicdata.fetch.resume import RUN_NAME as RUN_RECORD
from eii_custodian.publicdata.fetch.snapshots import publish_snapshot
from eii_custodian.release.assembly import build

# read_assembly already refuses these, so the start check cannot be the reason.
UNREACHABLE_FROM_BUILD = frozenset(
    {"audit_missing", "audit_refused", "audit_shape", "selection"}
)
ZONE_A = "INVENTED-zone-a"
ZONE_B = "INVENTED-zone-b"
CODE_VERSION = "cd" * 20


def _rows() -> list[dict[str, object]]:
    return [
        {"accident_year": "2031", "zone": 51, "total": 2},
        {"accident_year": "2031", "zone": 51, "total": 3},
        {"accident_year": "2031", "zone": 52, "total": 0},
        {"accident_year": "2032", "zone": 51, "total": 4},
        {"accident_year": "2032", "zone": 53, "total": 1},
    ]


def _producer(build_state: Production) -> dict[str, str]:
    method = getattr(build_state, "accident_zones", None)
    assert method is not None
    result = method()
    assert isinstance(result, dict)
    return result


def _ready(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    *,
    rows: list[dict[str, object]] | None = None,
    review: dict[str, object] | None = None,
    write_review: bool = True,
    body: bytes | None = None,
) -> tuple[Production, object, Path]:
    entry = replace(_loaded("accident"), release_tables=("pub_accident_zone",))
    monkeypatch.setattr(
        "eii_custodian.publicdata.accident_start.load_partition_spans",
        lambda: partition_spans(SPANS),
    )
    if body is None:
        body = json.dumps(_rows() if rows is None else rows).encode()
    side = {
        "source_id": "accident",
        "key": "accident",
        "retrieved_utc": STAMP,
        "source_modified": "",
        "requests": _requests(),
    }
    cache = tmp_path / "cache"
    snapshot = publish_snapshot(cache / "accident", "json", body, side)
    write_record(cache, "snapshot_pins.json", {"accident": snapshot.sha256})
    write_record(
        cache,
        "assembly/reviewed_selections.json",
        {"selected": {"accident": snapshot.sha256}},
    )
    write_record(cache, "assembly/final_audit.json", _audit())
    write_record(cache, RUN_NAME, {"state": "complete"})
    review_dir = tmp_path / "review"
    review_dir.mkdir()
    if write_review:
        document = {
            "identity": snapshot.sha256,
            "sha256": snapshot.sha256,
            "measure_confirmed": True,
            "crosswalk": {"51": ZONE_A, "52": ZONE_B},
        }
        if review is not None:
            document.update(review)
        (review_dir / "accident_review.json").write_text(json.dumps(document))
    state = context(cache, (entry,))
    state.review = review_dir
    state.selected = {"accident": snapshot.sha256}
    state.tables["zone"] = [{"zone_code": ZONE_A}, {"zone_code": ZONE_B}]
    return state, snapshot, cache


def _expected(as_of: date) -> list[dict[str, object]]:
    common = {"as_of": as_of, "source_id": "accident"}
    return [
        {
            "source_zone": "51",
            "period": "2031",
            "zone_code": ZONE_A,
            "accident_count": 5,
            "coverage_key": "counted",
            **common,
        },
        {
            "source_zone": "51",
            "period": "2032",
            "zone_code": ZONE_A,
            "accident_count": 4,
            "coverage_key": "counted",
            **common,
        },
        {
            "source_zone": "52",
            "period": "2031",
            "zone_code": ZONE_B,
            "accident_count": 0,
            "coverage_key": "counted",
            **common,
        },
        {
            "source_zone": "53",
            "period": "2032",
            "zone_code": None,
            "accident_count": None,
            "coverage_key": "geography_missing",
            **common,
        },
    ]


def test_t1_confirmed_review_rows_keys_and_binding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state, snapshot, cache = _ready(tmp_path, monkeypatch)
    _producer(state)
    rows = state.tables["pub_accident_zone"]
    assert rows == _expected(date(2031, 5, 6))
    assert {key for row in rows for key in row} == {
        "source_zone",
        "period",
        "zone_code",
        "accident_count",
        "coverage_key",
        "as_of",
        "source_id",
    }
    assert {row["coverage_key"] for row in rows} <= set(COVERAGE_KEYS)
    record = json.loads((cache / "assembly/accident_zones.json").read_text())
    assert record["identity"] == snapshot.sha256
    assert record["sha256"] == snapshot.sha256
    assert record["years"] == ["2031", "2032"]
    assert state.selection_reads["accident"] == (snapshot.sha256, snapshot.sha256)
    assert state.receipts["accident"]["sha256"] == snapshot.sha256


def test_t2_absent_review_releases_no_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state, _snapshot, _cache = _ready(tmp_path, monkeypatch, write_review=False)
    _producer(state)
    rows = state.tables["pub_accident_zone"]
    assert rows
    assert {row["coverage_key"] for row in rows} == {"measure_unconfirmed"}
    assert {row["accident_count"] for row in rows} == {None}
    assert {row["zone_code"] for row in rows} == {None}


def test_t3_unconfirmed_measure_releases_no_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state, _snapshot, _cache = _ready(
        tmp_path, monkeypatch, review={"measure_confirmed": False}
    )
    _producer(state)
    rows = state.tables["pub_accident_zone"]
    assert {row["coverage_key"] for row in rows} == {"measure_unconfirmed"}
    assert {row["accident_count"] for row in rows} == {None}


def _attach_release(cache: Path) -> None:
    audit = cache / "assembly/final_audit.json"
    document = {
        "version": 1,
        "scalars": {"code_version": CODE_VERSION},
        "sources": [],
        "tables": [
            {
                "name": "pub_accident_zone",
                "columns": [
                    {"name": "as_of", "logical_type": "date", "nullable": True}
                ],
                "rows": [{"as_of": "2031-05-06"}],
            }
        ],
        "artefacts": [],
        "files": {
            "assembly/final_audit.json": hashlib.sha256(audit.read_bytes()).hexdigest()
        },
    }
    (cache / "assembly/release.json").write_text(json.dumps(document))
    parsed = json.loads((cache / "assembly/release.json").read_text())
    review = {
        "verdict": "APPROVED",
        "builder": "INVENTED-builder",
        "reviewer": "INVENTED-other-maker",
        "code_version": CODE_VERSION,
        "input_sha256": hashlib.sha256(canonical_json(parsed).encode()).hexdigest(),
    }
    (cache / "assembly/release_review.json").write_text(json.dumps(review))


def _expect_start_refusal(cache: Path, tmp_path: Path, reason: str) -> None:
    destination = tmp_path / "release"
    with pytest.raises(AccidentStartRefused) as raised:
        build(cache, destination)
    assert str(raised.value) == reason
    assert not destination.exists()


@pytest.mark.parametrize(
    ("case", "reason"),
    [(case, reason) for case, reason in CASES if case not in UNREACHABLE_FROM_BUILD],
    ids=[case for case, _reason in CASES if case not in UNREACHABLE_FROM_BUILD],
)
def test_t4_refused_snapshot_stops_before_the_table_is_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str, reason: str
) -> None:
    cache, _snapshot = _build(tmp_path, monkeypatch, case)
    _attach_release(cache)
    _expect_start_refusal(cache, tmp_path, reason)


@pytest.mark.parametrize(
    ("case", "reason"),
    [
        ("skipped", "accident_assembly_unconsumed"),
        ("not_in_use", "accident_assembly_unconsumed"),
        ("absent", "accident_assembly_unconsumed"),
        ("duplicate", "accident_assembly_unconsumed"),
        ("run_missing", "accident_build_incomplete"),
        ("run_interrupted", "accident_build_incomplete"),
        ("run_shape", "accident_build_incomplete"),
    ],
)
def test_t4_assembly_record_refusals_stop_the_release(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str, reason: str
) -> None:
    cache, _snapshot = _build(tmp_path, monkeypatch)
    audit = _audit()
    if case == "skipped":
        audit["completeness"][0]["state"] = "NO_DATA"
    elif case == "not_in_use":
        audit["completeness"][0]["state"] = "not yet read"
    elif case == "absent":
        audit["completeness"][0]["id"] = "invented"
    elif case == "duplicate":
        audit["completeness"] *= 2
    elif case == "run_missing":
        (cache / RUN_RECORD).unlink()
    elif case == "run_interrupted":
        write_record(cache, RUN_RECORD, {"state": "interrupted"})
    elif case == "run_shape":
        write_record(cache, RUN_RECORD, [])
    if case not in {"run_missing", "run_interrupted", "run_shape"}:
        write_record(cache, "assembly/final_audit.json", audit)
    _attach_release(cache)
    _expect_start_refusal(cache, tmp_path, reason)


def test_t4_binding_disagreement_publishes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache, snapshot = _build(tmp_path, monkeypatch)
    write_record(
        cache,
        "assembly/accident_zones.json",
        {
            "identity": snapshot.sha256,
            "sha256": "f" * 64,
            "years": ["2031", "2032"],
        },
    )
    _attach_release(cache)
    destination = tmp_path / "release"
    with pytest.raises(AssemblyError, match=r"^accident_binding_disagreement$"):
        build(cache, destination)
    assert not destination.exists()


def test_t5_missing_snapshot_keeps_no_data_and_publishes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cache = tmp_path / "INVENTED-cache"
    envelope(cache)
    assert SOURCE_MISSING_CAVEAT == "accident_source_missing"
    called: list[str] = []

    def spy(path: Path) -> dict[str, object]:
        called.append("called")
        raise AccidentStartRefused("accident_selection_missing")

    monkeypatch.setattr(
        "eii_custodian.publicdata.accident_start.accident_start_check", spy
    )
    destination = tmp_path / "release"
    outcome = "published"
    try:
        build(cache, destination)
    except AccidentStartRefused as error:
        outcome = str(error)
    assert outcome == "published"
    assert called == []
    assert (destination / "manifest.json").is_file()
    absent = context(tmp_path / "producer", ())
    assert _producer(absent) == {}
    assert "pub_accident_zone" not in absent.tables


def test_t6_table_years_equal_the_start_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from eii_custodian.publicdata.accident_start import accident_start_check

    state, _snapshot, cache = _ready(tmp_path, monkeypatch)
    _producer(state)
    checked = accident_start_check(cache)
    assert sorted({row["period"] for row in state.tables["pub_accident_zone"]}) == [
        str(year) for year in checked["years"]
    ]


def test_t7_stale_review_refuses_and_releases_no_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state, snapshot, _cache = _ready(tmp_path, monkeypatch)
    stale = {
        "identity": "ab" * 32,
        "sha256": snapshot.sha256,
        "measure_confirmed": True,
        "crosswalk": {"51": ZONE_A, "52": ZONE_B},
    }
    (state.review / "accident_review.json").write_text(json.dumps(stale))
    with pytest.raises(AssemblyError, match=r"^accident_review_stale$"):
        _producer(state)
    assert "pub_accident_zone" not in state.tables


def test_t7_foreign_review_refuses_and_releases_no_count(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state, snapshot, _cache = _ready(tmp_path, monkeypatch)
    foreign = {
        "identity": snapshot.sha256,
        "sha256": "cd" * 32,
        "measure_confirmed": True,
        "crosswalk": {"51": ZONE_A, "52": ZONE_B},
    }
    (state.review / "accident_review.json").write_text(json.dumps(foreign))
    with pytest.raises(AssemblyError, match=r"^accident_review_foreign$"):
        _producer(state)
    assert "pub_accident_zone" not in state.tables


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"extra": True}, "accident_review_invalid"),
        ({"measure_confirmed": "true"}, "accident_review_invalid"),
        ({"identity": "not-a-digest"}, "accident_review_invalid"),
        ({"sha256": "ff"}, "accident_review_invalid"),
        ({"crosswalk": {"051": ZONE_A}}, "accident_review_invalid"),
        ({"crosswalk": {"51": ""}}, "accident_review_invalid"),
        ({"crosswalk": []}, "accident_review_invalid"),
    ],
)
def test_review_shape_refusals(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    change: dict[str, object],
    reason: str,
) -> None:
    state, snapshot, _cache = _ready(tmp_path, monkeypatch)
    document = {
        "identity": snapshot.sha256,
        "sha256": snapshot.sha256,
        "measure_confirmed": True,
        "crosswalk": {"51": ZONE_A},
    }
    document.update(change)
    (state.review / "accident_review.json").write_text(json.dumps(document))
    with pytest.raises(AssemblyError, match="^" + reason + "$"):
        _producer(state)
    assert "pub_accident_zone" not in state.tables


def test_missing_zone_table_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state, _snapshot, _cache = _ready(tmp_path, monkeypatch)
    state.tables.pop("zone")
    with pytest.raises(AssemblyError, match=r"^accident_zone_table_missing$"):
        _producer(state)


def test_crosswalk_outside_the_zone_table_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    state, _snapshot, _cache = _ready(
        tmp_path,
        monkeypatch,
        review={"crosswalk": {"51": "INVENTED-zone-z"}},
    )
    with pytest.raises(AccidentRefusal, match=r"^accident_crosswalk_invalid$"):
        _producer(state)
    assert "pub_accident_zone" not in state.tables
