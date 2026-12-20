"""F1 and F2: the accident producer and the release-build start check.

Invented snapshots, reviews and zone codes only. Helpers are imported from the
existing accident tests and the operations envelope; nothing is copied.
"""

from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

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
from eii_custodian.publicdata.accident_producer import build_accident_zones
from eii_custodian.publicdata.accident_start import AccidentStartRefused
from eii_custodian.publicdata.accidents import (
    COVERAGE_KEYS,
    SOURCE_MISSING_CAVEAT,
    AccidentRefusal,
)
from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.assembly_adapters import Production
from eii_custodian.publicdata.assembly_io import write_record
from eii_custodian.publicdata.fetch.checks import schema_failure
from eii_custodian.publicdata.fetch.partitions import partition_spans, request_receipt
from eii_custodian.publicdata.fetch.receipts import sha256_hex, sidecar_for
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.fetch.resume import RUN_NAME as RUN_RECORD
from eii_custodian.publicdata.fetch.snapshots import publish_snapshot
from eii_custodian.publicdata.fetch.transport import Response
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
        {"accident_year": "2031", "zone": None, "total": 7},
        {"accident_year": "2032", "zone": 51, "total": 4},
        {"accident_year": "2032", "zone": 53, "total": 1},
        {"accident_year": "2032", "zone": None, "total": 8},
    ]


def _zone_missing() -> dict[str, dict[str, int]]:
    return {
        "2031": {"read": 4, "passed": 3, "null": 1},
        "2032": {"read": 3, "passed": 2, "null": 1},
    }


def _refusal_rows(case: str) -> list[dict[str, object]]:
    rows = _rows()
    row = rows[3] if case.startswith("null_") else rows[0]
    if case == "missing":
        del row["zone"]
    elif case in {"true", "negative", "float", "string"}:
        row["zone"] = {
            "true": True,
            "negative": -1,
            "float": 1.5,
            "string": "51",
        }[case]
    elif case == "null_year":
        row["accident_year"] = "INVENTED-invalid"
    elif case == "null_total":
        row["total"] = None
    elif case == "null_overflow":
        row["total"] = 2**63
    elif case == "null_unknown":
        row["INVENTED_unknown"] = "INVENTED-value"
    return rows


ZONE_REFUSALS = (
    ("missing", "accident_field_missing"),
    ("true", "accident_zone_invalid"),
    ("negative", "accident_zone_invalid"),
    ("float", "accident_zone_invalid"),
    ("string", "accident_zone_invalid"),
    ("null_year", "accident_year_invalid"),
    ("null_total", "accident_total_invalid"),
    ("null_overflow", "accident_count_overflow"),
    ("null_unknown", "accident_field_unknown"),
)


def _producer(build_state: Production) -> dict[str, str]:
    from eii_custodian.publicdata.accident_phase import declaration

    method = declaration().dispatch
    assert method is build_accident_zones
    result = method(build_state)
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
    active: bool = False,
    completed: bool = True,
) -> tuple[Production, object, Path]:
    entry = _loaded("accident")
    assert entry.release_tables == ()
    spans = {2031: [1, 4096], 2032: [1, 4096]} if active else SPANS
    monkeypatch.setattr(
        "eii_custodian.publicdata.accident_start.load_partition_spans",
        lambda: partition_spans(spans),
    )
    monkeypatch.setattr(
        "eii_custodian.publicdata.fetch.partitions.load_partition_spans",
        lambda: partition_spans(spans),
    )
    if active:
        body, side = _active_export(entry, rows)
    else:
        requests = _requests()
        if body is None:
            selected_rows = _rows() if rows is None else rows
            body = json.dumps(selected_rows).encode()
            requests[0]["row_count"] = len(selected_rows)
            for request, year in zip(requests[2:], ("2031", "2032"), strict=True):
                request["row_count"] = sum(
                    row["accident_year"] == year for row in selected_rows
                )
        side = {
            "source_id": "accident",
            "key": "accident",
            "retrieved_utc": STAMP,
            "source_modified": "",
            "requests": requests,
        }
    cache = tmp_path / "cache"
    snapshot = publish_snapshot(cache / "accident", "json", body, side)
    write_record(cache, "snapshot_pins.json", {"accident": snapshot.sha256})
    if completed:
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
    assert record["zone_missing"] == _zone_missing()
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


@pytest.mark.parametrize(("case", "reason"), ZONE_REFUSALS)
def test_zone_and_null_zone_refusals_reach_the_producer(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str, reason: str
) -> None:
    state, _snapshot, _cache = _ready(tmp_path, monkeypatch, rows=_refusal_rows(case))
    with pytest.raises(AccidentRefusal, match="^" + reason + "$"):
        _producer(state)
    assert "pub_accident_zone" not in state.tables


def _active_export(
    entry: Entry, selected_rows: list[dict[str, object]] | None = None
) -> tuple[bytes, dict[str, Any]]:
    """Make all request counts and hashes from the same invented year slices."""
    assert entry.release_tables == ()
    fields = {name: 0 if kind == "integer" else "SYN" for name, kind in entry.columns}
    rows = [{**fields, **row} for row in (selected_rows or _rows())]
    assert schema_failure(entry, rows, entry.url) is None
    groups = []
    pages = []
    for year in (2031, 2032):
        batch = [row for row in rows if row["accident_year"] == str(year)]
        groups.append({"year(accident_year)": year, "n": len(batch)})
        query = urlencode({"where": f"year(accident_year)={year}"})
        pages.append(
            request_receipt(
                Response(entry.url + "?" + query, json.dumps(batch).encode(), ()),
                len(batch),
            )
        )
    base = entry.url.removesuffix("/exports/json")
    meta = {"metas": {"default": {"records_count": len(rows)}}}
    plan = {"total_count": len(groups), "results": groups}
    query = urlencode(
        {"select": "count(*) as n", "group_by": "year(accident_year)", "limit": "50"}
    )
    body = json.dumps(rows, sort_keys=True).encode()
    side = sidecar_for(
        entry,
        digest=sha256_hex(body),
        nbytes=len(body),
        fetch_url=entry.url,
        fetch_host=entry.fetch_host,
        retrieved_utc=STAMP,
        publisher=entry.publisher,
        source_modified="",
        row_count=len(rows),
        terms_sha256="",
    )
    side["requests"] = [
        request_receipt(Response(base, json.dumps(meta).encode(), ()), len(rows)),
        request_receipt(
            Response(base + "/records?" + query, json.dumps(plan).encode(), ()),
            len(groups),
        ),
        *pages,
    ]
    return body, side


def selected_phase(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, zoned_only: bool = False
):
    from eii_custodian.publicdata.accident_start import accident_start_check

    rows = [row for row in _rows() if row["zone"] is not None] if zoned_only else None
    state, snapshot, cache = _ready(tmp_path, monkeypatch, rows=rows, active=True)
    state.record("reviewed_selections", {"selected": state.selected, "tables": {}})
    result = build_accident_zones(state)
    phase = "assembly/accident_zones.json"
    assert result == {phase: sha256_hex((cache / phase).read_bytes())}
    assert state.tables["pub_accident_zone"] == _expected(date(2031, 5, 6))
    assert state.table_sources["pub_accident_zone"] == {"accident"}
    assert accident_start_check(cache) == {
        "state": "start_allowed",
        "years": [2031, 2032],
        "identity": snapshot.sha256,
        "sha256": snapshot.sha256,
        "retrieved_utc": STAMP,
    }
    return state, snapshot


def test_active_declaration_produces_selected_rows(tmp_path, monkeypatch):
    state, snapshot = selected_phase(tmp_path, monkeypatch)
    assert snapshot.sidecar["release_tables"] == []
    assert state.selection_reads["accident"] == (snapshot.sha256, snapshot.sha256)
    assert state.source_tables["accident"] == ["pub_accident_zone"]
