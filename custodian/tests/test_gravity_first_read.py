"""Invented-only bounded first-read proofs; no publisher data or network."""

from __future__ import annotations

import csv
import hashlib
import importlib
import io
import json
import struct
from collections import Counter
from contextlib import contextmanager
from dataclasses import replace
from types import SimpleNamespace
from zipfile import ZipFile, ZipInfo

import pytest
from custodian.tests.fixtures.gravity import invented as fx
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.gravity.config import SOURCE_ID, Config, GravityError
from eii_custodian.publicdata.gravity.contracts import read_selected
from eii_custodian.publicdata.gravity.fetch import _publish, fetch_gravity

TIME = "2026-11-16T00:00:00Z"
LATER = "2026-11-17T00:00:00Z"
TEXTS = {
    "one.CSV": "year,target,value\n2091,QAT,001.20\n2092,,0\nno,QAT,-2.003\n",
    "two.csv": "name\nInvented\n",
    "note.txt": "invented non-csv\n",
}


def sha(body):
    return hashlib.sha256(body).hexdigest()


def config(body, **changes):
    row = fx.configuration()
    # Test-local compatibility lets the behaviour assertion, rather than a new
    # closed-schema field, be the red on the base.
    row = {key: value for key, value in row.items() if key in Config.__annotations__}
    result = Config.from_mapping(row)
    values = dict(
        confirmed=False,
        bound_origin="pending",
        first_read_url=fx.URL,
        first_read_bytes=len(body),
        first_read_sha256="",
    )
    values.update(changes)
    for key, value in values.items():
        object.__setattr__(result, key, value)
    return result


class Network:
    def __init__(self, body):
        self.body = body
        self.archives = 0
        self.pages = 0
        self.record_hashes = []

    def page(self, url):
        self.pages += 1
        return fx.metadata(url)

    @contextmanager
    def stream(self, url):
        self.archives += 1
        yield SimpleNamespace(
            final_url=url, hops=(), declared_length=None, chunks=iter([self.body])
        )


def first(cache, cfg, net, source=None, time=TIME):
    module = "eii_custodian.publicdata.gravity.first_read"
    result = None
    if importlib.util.find_spec(module) is not None:
        result = importlib.import_module(module).first_read_gravity(
            source or replace(fx.entry(), skip_reason="gravity_metadata_unconfirmed"),
            cfg,
            net.page,
            net.stream,
            cache,
            lambda: time,
            lambda _: None,
        )
    assert result is not None, "first-read state/result absent on base"
    assert result.digest == sha(
        (json.dumps(result.record, sort_keys=True) + "\n").encode()
    )
    net.record_hashes.append(result.digest)
    return result.record


def files(cache):
    return {str(path.relative_to(cache)) for path in cache.rglob("*") if path.is_file()}


def column_truth(name, values):
    # Independent textual oracle: no production decimal reader or measures.
    def decimal_text(value):
        whole, dot, fraction = value.removeprefix("-").partition(".")
        return (
            whole.isascii()
            and whole.isdigit()
            and (not dot or (fraction.isascii() and fraction.isdigit()))
        )

    numbers = [value for value in values if decimal_text(value)]
    written = [value.removeprefix("-").partition(".") for value in numbers]
    other = Counter(value for value in values if value and not decimal_text(value))
    truth = dict(
        name=name,
        empty=values.count(""),
        decimal=len(numbers),
        other=sum(other.values()),
        whole_digits=max((len(parts[0]) for parts in written), default=0),
        fractional_digits=max((len(parts[2]) for parts in written), default=0),
        values=dict(list(other.items())[:16]),
        remaining_distinct=max(0, len(other) - 16),
        target_count=values.count("QAT"),
    )
    if name == "year":
        years = [
            int(value)
            for value in values
            if len(value) == 4 and value.isascii() and value.isdigit()
        ]
        truth.update(
            year_min=min(years, default=None),
            year_max=max(years, default=None),
            year_invalid=len(values) - len(years),
        )
    return truth


def test_measure_and_three_objects(tmp_path):
    body = fx.archive(TEXTS)
    net = Network(body)
    result = first(tmp_path, config(body), net)
    assert net.archives == 1
    assert result["sha256"] == sha(body)
    assert result["bytes"] == len(body)
    assert [m["name"] for m in result["members"]] == list(TEXTS)
    for member in result["members"]:
        text = TEXTS[member["name"]]
        assert member["bytes"] == member["declared_bytes"] == len(text.encode())
        assert member["compressed_bytes"] == len(text.encode())
        assert member["sha256"] == sha(text.encode())
        if not member["name"].lower().endswith(".csv"):
            assert "header" not in member
            continue
        rows = list(csv.reader(io.StringIO(text)))
        assert member["header"] == rows[0]
        assert member["rows"] == len(rows) - 1
        assert [column["name"] for column in member["columns"]] == rows[0]
        for index, column in enumerate(member["columns"]):
            values = [row[index] for row in rows[1:]]
            assert column["target_count"] == values.count("QAT")
            assert column["empty"] == values.count("")
            assert column == column_truth(rows[0][index], values)
    directory = tmp_path / SOURCE_ID
    receipt_path = next(directory.glob("*.acquisition.json"))
    record_path = next(directory.glob("*.firstread.json"))
    assert record_path.name.split(".")[0] == net.record_hashes[0]
    assert json.loads(record_path.read_bytes()) == result
    receipt = json.loads(receipt_path.read_bytes())
    assert receipt["fetch_url"] == fx.URL
    assert receipt["retrieved_utc"] == TIME
    expected = tmp_path / "expected"
    for path in (directory / f"{sha(body)}.zip", receipt_path, record_path):
        _publish(path, expected / path.name, receipt)
        with pytest.raises(GravityError, match=r"^selected_manifest_invalid$"):
            read_selected(tmp_path, path.name.split(".")[0])
    assert files(directory) == files(expected)
    assert not any(
        "manifest" in name or "selection" in name or "jsonl" in name
        for name in files(directory)
    )


@pytest.mark.parametrize("delta", [-1, 1])
def test_exact_stream_bound(tmp_path, delta):
    body = fx.archive(TEXTS)
    net = Network(body[:-1] if delta == -1 else body + b"x")
    with pytest.raises(GravityError, match=r"^archive_bytes$"):
        first(tmp_path, config(body), net)
    assert net.archives == 1
    assert files(tmp_path) == set()


def bad_inventory(kind):
    if kind == "longer":
        body = bytearray(fx.archive({"note.txt": "abc"}))
        start = body.index(b"PK\x01\x02")
        struct.pack_into("<I", body, start + 24, 2)
        return bytes(body)
    if kind == "duplicate":
        buffer = io.BytesIO()
        with ZipFile(buffer, "w") as zipped:
            for _ in range(2):
                zipped.writestr(ZipInfo("same.txt"), "x")
        return buffer.getvalue()
    if kind == "empty":
        return fx.archive({})
    return fx.archive({kind: "x"})


@pytest.mark.parametrize(
    "kind", ["longer", "duplicate", "../escape.txt", "empty", "/absolute"]
)
def test_inventory(tmp_path, kind):
    body = bad_inventory(kind)
    net = Network(body)
    with pytest.raises(GravityError, match=r"^first_read_inventory$"):
        first(tmp_path, config(body), net)
    assert net.archives == 1
    assert files(tmp_path) == set(), "refused inventory must leave an empty cache"


@pytest.mark.parametrize("header", ["a,a\nx,y\n", "\nx\n"])
def test_header(tmp_path, header):
    body = fx.archive({"one.csv": header})
    net = Network(body)
    with pytest.raises(GravityError, match=r"^first_read_header$"):
        first(tmp_path, config(body), net)
    assert net.archives == 1
    assert files(tmp_path) == set()


def test_twenty_values(tmp_path):
    values = [f"token-{i}" for i in range(20)] + ["token-0"]
    body = fx.archive({"one.csv": "name\n" + "\n".join(values) + "\n"})
    net = Network(body)
    result = first(tmp_path, config(body), net)
    column = result["members"][0]["columns"][0]
    assert column["values"] == dict(Counter([*values[:16], "token-0"]))
    assert column["remaining_distinct"] == 4
    assert net.archives == 1


@pytest.mark.parametrize("change", ["confirmed", "bound_origin", "skip"])
def test_pending_only(tmp_path, change):
    body = fx.archive(TEXTS)
    net = Network(body)
    cfg = config(
        body,
        **(
            {change: True if change == "confirmed" else "assumption"}
            if change != "skip"
            else {}
        ),
    )
    source = replace(
        fx.entry(),
        skip_reason="" if change == "skip" else "gravity_metadata_unconfirmed",
    )
    with pytest.raises(GravityError, match=r"^first_read_not_pending$"):
        first(tmp_path, cfg, net, source)
    assert net.archives == net.pages == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"first_read_url": "https://www.data.gov.qa/unreviewed.zip"},
        {"first_read_url": fx.PAGE},
        {"first_read_bytes": 0},
    ],
)
def test_reviewed_identity(tmp_path, changes):
    body = fx.archive(TEXTS)
    net = Network(body)
    with pytest.raises(GravityError, match=r"^first_read_identity$"):
        first(tmp_path, config(body, **changes), net)
    assert net.archives == net.pages == 0


def test_reuse_and_corruption(tmp_path):
    body = fx.archive(TEXTS)
    cfg = config(body)
    net = Network(body)
    first_record = first(tmp_path, cfg, net)
    net.archives = 0
    again = first(tmp_path, cfg, net, time=LATER)
    assert net.archives == 0
    assert again == first_record
    assert len(net.record_hashes) == 2
    assert net.record_hashes[0] == net.record_hashes[1]
    path = tmp_path / SOURCE_ID / f"{sha(body)}.zip"
    changed = bytearray(path.read_bytes())
    changed[-1] ^= 1
    path.write_bytes(changed)
    before = files(tmp_path)
    with pytest.raises(GravityError, match=r"^cache_integrity$"):
        first(tmp_path, cfg, net)
    assert net.archives == 0
    assert files(tmp_path) == before


def confirmed(body):
    cfg = config(body)
    object.__setattr__(cfg, "confirmed", True)
    object.__setattr__(cfg, "bound_origin", "assumption")
    object.__setattr__(cfg, "first_read_sha256", sha(body))
    return cfg


def test_publish_held(tmp_path):
    body = fx.archive()
    net = Network(body)
    record = first(tmp_path, config(body), net)
    cfg = confirmed(body)
    measured = {member["name"]: member for member in record["members"]}
    object.__setattr__(cfg, "archive_bytes", (record["bytes"], record["bytes"]))
    object.__setattr__(cfg, "member_count", (len(measured), len(measured)))
    object.__setattr__(
        cfg,
        "members",
        tuple(
            replace(
                member,
                bytes=(measured[member.name]["bytes"],) * 2,
                rows=(measured[member.name]["rows"],) * 2,
                sha256=measured[member.name]["sha256"],
                header=tuple(measured[member.name]["header"]),
                columns={
                    name: member.columns[name]
                    for name in measured[member.name]["header"]
                },
            )
            for member in cfg.members
        ),
    )
    bilateral = measured["invented-bilateral.csv"]
    year = next(column for column in bilateral["columns"] if column["name"] == "year")
    object.__setattr__(cfg, "raw_rows", (bilateral["rows"],) * 2)
    object.__setattr__(cfg, "period_first", year["year_min"])
    object.__setattr__(cfg, "period_last", year["year_max"])
    object.__setattr__(cfg, "first_read_sha256", record["sha256"])
    source = replace(
        fx.entry(),
        row_count_min=cfg.raw_rows[0],
        row_count_max=cfg.raw_rows[1],
        period_first=str(cfg.period_first),
        period_last=str(cfg.period_last),
    )
    assert record["sha256"] == cfg.first_read_sha256
    net.archives = 0
    result = fetch_gravity(
        source, cfg, net.page, net.stream, tmp_path, lambda: LATER, lambda _: None
    )
    assert net.archives == 0, "publishing must use held verified bytes"
    manifest = json.loads(
        (tmp_path / SOURCE_ID / f"{result.digest}.manifest.json").read_bytes()
    )
    assert manifest["receipt"]["retrieved_utc"] == TIME
    page_receipt = next((tmp_path / SOURCE_ID / "metadata" / "index").glob("*.json"))
    assert json.loads(page_receipt.read_bytes())["retrieved_utc"] == LATER
    direct = tmp_path / "direct"
    second = fetch_gravity(
        source, cfg, net.page, net.stream, direct, lambda: TIME, lambda _: None
    )
    assert net.archives == 1
    assert result.digest == second.digest
    release = read_selected(tmp_path, result.digest)
    other = read_selected(direct, second.digest)
    assert release.manifest["outputs"] == other.manifest["outputs"]


def test_changed_archive(tmp_path):
    body = fx.archive()
    changed = fx.archive(
        {
            name: text.replace("123456.789", "123456.780")
            for name, text in fx.MEMBERS.items()
        }
    )
    assert len(changed) == len(body)
    net = Network(changed)
    with pytest.raises(GravityError, match=r"^archive_changed_since_first_read$"):
        fetch_gravity(
            fx.entry(),
            confirmed(body),
            net.page,
            net.stream,
            tmp_path,
            lambda: TIME,
            lambda _: None,
        )
    assert net.archives == 1
    assert files(tmp_path) == set()


@pytest.mark.parametrize(
    "changes",
    [
        {"access": "registration"},
        {"page_sha256": "bad"},
        {"first_read_bytes": True},
        {"source_version": ""},
        {"licence_words": ""},
    ],
)
def test_other_identity_fields(tmp_path, changes):
    body = fx.archive(TEXTS)
    net = Network(body)
    with pytest.raises(GravityError, match=r"^first_read_identity$"):
        first(tmp_path, config(body, **changes), net)
    assert net.pages == net.archives == 0


@pytest.mark.parametrize(
    "changes",
    [
        {"source_id": "wrong"},
        {"key": "wrong"},
        {"commit_allowed": True},
        {"nightly_live_fetch": False},
        {"licence_basis": "wrong"},
        {"licence_id": ""},
        {"decision_record": "wrong"},
        {"terms_read_on": "bad"},
        {"publisher": "wrong"},
        {"title_en": ""},
        {"landing_url": "https://www.data.gov.qa/wrong"},
        {"release_tables": ()},
        {"terms_url": "https://www.data.gov.qa/unreviewed"},
    ],
)
def test_entry_identity(tmp_path, changes):
    body = fx.archive(TEXTS)
    net = Network(body)
    source = replace(fx.entry(), skip_reason="gravity_metadata_unconfirmed", **changes)
    with pytest.raises(GravityError, match=r"^first_read_identity$"):
        first(tmp_path, config(body), net, source)
    assert net.pages == net.archives == 0


@pytest.mark.parametrize("kind", ["shorter", "crc", "not-zip"])
def test_more_inventory(tmp_path, kind):
    body = bytearray(fx.archive({"note.txt": "abc"}))
    offset = body.index(b"PK\x01\x02")
    if kind == "shorter":
        struct.pack_into("<I", body, offset + 24, 4)
    elif kind == "crc":
        struct.pack_into("<I", body, offset + 16, 0)
    else:
        body = bytearray(b"invented broken ZIP directory")
    net = Network(bytes(body))
    with pytest.raises(GravityError, match=r"^first_read_inventory$"):
        first(tmp_path, config(body), net)
    assert net.archives == 1
    assert files(tmp_path) == set()


def test_invalid_receipt_time(tmp_path):
    body = fx.archive(TEXTS)
    net = Network(body)
    with pytest.raises(GravityError, match=r"^first_read_receipt$"):
        first(tmp_path, config(body), net, time="invalid")
    assert net.archives == 1
    assert files(tmp_path) == set()


@pytest.mark.parametrize(
    "change,reason",
    [
        ("fetch_url", "first_read_receipt"),
        ("fetch_host", "first_read_receipt"),
        ("sha256", "first_read_receipt"),
        ("bytes", "first_read_receipt"),
        ("malformed", "first_read_receipt"),
        ("not_object", "first_read_receipt"),
        ("compatibility_receipt", "cache_integrity"),
        ("native_host", "first_read_receipt"),
        ("missing_archive", "first_read_receipt"),
        ("orphan", "first_read_receipt"),
        ("corrupt_receipt", "cache_integrity"),
    ],
)
def test_held_receipt(tmp_path, change, reason):
    from eii_custodian.publicdata.fetch.receipts import sidecar_for

    body = fx.archive(TEXTS)
    cfg = config(body)
    directory = tmp_path / SOURCE_ID
    staged = tmp_path / "staged"
    staged.write_bytes(body)
    side = sidecar_for(
        fx.entry(),
        digest=sha(body),
        nbytes=len(body),
        fetch_url=fx.URL,
        fetch_host="www.data.gov.qa",
        retrieved_utc=TIME,
        publisher=cfg.publisher,
        source_modified=cfg.source_version,
        row_count=None,
        terms_sha256="",
    )
    if change == "native_host":
        side["fetch_host"] = "unreviewed.invalid"
    if change != "missing_archive":
        _publish(staged, directory / f"{sha(body)}.zip", side)
    staged.unlink()
    payload = dict(side)
    if change in {"fetch_url", "fetch_host", "sha256"}:
        payload[change] = "wrong"
    if change == "bytes":
        payload["bytes"] = len(body) - 1
    staged.write_text(
        "not json"
        if change == "malformed"
        else "[]"
        if change == "not_object"
        else json.dumps(payload)
    )
    acquisition = directory / f"{sha(staged.read_bytes())}.acquisition.json"
    if change != "orphan":
        _publish(staged, acquisition, side)
    if change == "corrupt_receipt":
        acquisition.write_text("corrupt")
    if change == "compatibility_receipt":
        acquisition.unlink()
        acquisition.write_text("corrupt")
    staged.unlink()
    before = files(tmp_path)
    net = Network(body)
    if change == "not_object":
        observed = "accepted"
        try:
            first(tmp_path, cfg, net)
        except GravityError as exc:
            observed = str(exc)
        except AttributeError:
            observed = "unconverted_object_error"
        assert observed == reason
    else:
        with pytest.raises(GravityError, match=rf"^{reason}$"):
            first(tmp_path, cfg, net)
    assert net.archives == 0
    assert files(tmp_path) == before


def test_publish_failure_rolls_back(tmp_path, monkeypatch):
    module = "eii_custodian.publicdata.gravity.first_read"
    if importlib.util.find_spec(module) is None:
        assert importlib.util.find_spec(module) is not None, (
            "first-read rollback absent on base"
        )
    implementation = importlib.import_module(module)
    calls = 0

    def refuse_second(*args):
        nonlocal calls
        calls += 1
        if calls == 2:
            raise GravityError("cache_integrity")
        _publish(*args)

    monkeypatch.setattr(implementation, "_publish", refuse_second)
    body = fx.archive(TEXTS)
    net = Network(body)
    with pytest.raises(GravityError, match=r"^cache_integrity$"):
        first(tmp_path, config(body), net)
    assert net.archives == 1
    assert files(tmp_path) == set()


@settings(deadline=None)
@given(st.lists(st.integers(min_value=1000, max_value=9999), min_size=1, max_size=30))
def test_generated_years(years):
    # Isolated temp directories avoid a function-scoped fixture in a property.
    import tempfile
    from pathlib import Path

    body = fx.archive({"one.csv": "year\n" + "\n".join(map(str, years)) + "\n"})
    with tempfile.TemporaryDirectory() as folder:
        net = Network(body)
        record = first(Path(folder), config(body), net)
        member = record["members"][0]
        assert member["rows"] == len(years)
        assert member["columns"][0]["year_min"] == min(years)
        assert member["columns"][0]["year_max"] == max(years)
        assert member["columns"][0]["decimal"] == len(years)
        assert member["columns"][0]["year_invalid"] == 0
        assert net.archives == 1


@pytest.mark.parametrize("text", ["a,b\nx\n", ",b\nx,y\n"])
def test_header_shape(tmp_path, text):
    body = fx.archive({"one.csv": text})
    net = Network(body)
    with pytest.raises(GravityError, match=r"^first_read_header$"):
        first(tmp_path, config(body), net)
    assert net.archives == 1
    assert files(tmp_path) == set()


def test_held_size_bound(tmp_path):
    body = fx.archive(TEXTS)
    net = Network(body)
    first(tmp_path, config(body), net)
    net.archives = 0
    with pytest.raises(GravityError, match=r"^cache_integrity$"):
        first(tmp_path, config(body, first_read_bytes=len(body) + 1), net)
    assert net.archives == 0


def test_staging_io_refusal(tmp_path, monkeypatch):
    module = "eii_custodian.publicdata.gravity.first_read"
    if importlib.util.find_spec(module) is None:
        first(tmp_path, config(fx.archive(TEXTS)), Network(fx.archive(TEXTS)))
    implementation = importlib.import_module(module)

    def broken_stage(**kwargs):
        raise OSError("invented staging failure")

    monkeypatch.setattr(
        implementation, "tempfile", SimpleNamespace(TemporaryDirectory=broken_stage)
    )
    body = fx.archive(TEXTS)
    net = Network(body)
    reason = "accepted"
    try:
        first(tmp_path, config(body), net)
    except GravityError as exc:
        reason = str(exc)
    except OSError:
        reason = "unconverted_io_error"
    assert reason == "cache_integrity"
    assert net.archives == 0
    assert files(tmp_path) == set()


@pytest.mark.parametrize(
    "change,reason",
    [
        ({"first_read_bytes": -1}, "configuration_count"),
        ({"first_read_sha256": "invalid"}, "archive_checksum"),
    ],
)
def test_config_guards(change, reason):
    net = Network(fx.archive(TEXTS))
    with pytest.raises(GravityError, match=rf"^{reason}$"):
        Config.from_mapping({**fx.configuration(), **change})
    assert net.archives == net.pages == 0


def test_page_change(tmp_path):
    body = fx.archive(TEXTS)
    net = Network(body)
    with pytest.raises(GravityError, match=r"^metadata_changed_review_needed$"):
        first(tmp_path, config(body, page_sha256="0" * 64), net)
    assert net.pages == 1
    assert net.archives == 0
    assert files(tmp_path) == set()


def test_held_escape(tmp_path):
    body = fx.archive(TEXTS)
    net = Network(body)
    first(tmp_path, config(body), net)
    path = tmp_path / SOURCE_ID / f"{sha(body)}.zip"
    outside_source = tmp_path / "invented.zip"
    outside_source.write_bytes(path.read_bytes())
    path.unlink()
    path.symlink_to(outside_source)
    net.archives = 0
    with pytest.raises(GravityError, match=r"^cache_integrity$"):
        first(tmp_path, config(body), net)
    assert net.archives == 0


def test_native_only_cache_refuses_refetch(tmp_path):
    body = fx.archive(TEXTS)
    net = Network(body)
    first(tmp_path, config(body), net)
    directory = tmp_path / SOURCE_ID
    (directory / f"{sha(body)}.zip").unlink()
    next(directory.glob("*.acquisition.json")).unlink()
    before = files(tmp_path)
    net.archives = 0
    observed = "accepted"
    try:
        first(tmp_path, config(body), net)
    except GravityError as exc:
        observed = str(exc)
    assert observed == "first_read_receipt"
    assert net.archives == 0
    assert files(tmp_path) == before


def test_native_publication_stages_on_cache_filesystem(tmp_path, monkeypatch):
    module = "eii_custodian.publicdata.gravity.first_read"
    body = fx.archive(TEXTS)
    net = Network(body)
    if importlib.util.find_spec(module) is None:
        first(tmp_path, config(body), net)
    implementation = importlib.import_module(module)
    staged = []

    def watch(path, destination, receipt):
        staged.append((path, destination.parent))
        _publish(path, destination, receipt)

    monkeypatch.setattr(implementation, "_publish", watch)
    first(tmp_path, config(body), net)
    assert staged
    assert all(path.is_relative_to(directory) for path, directory in staged)
    assert net.archives == 1


def test_committed_row_activated_and_pending_shape_first_read(tmp_path):
    from eii_custodian.publicdata.fetch.registry import load_registry

    entry = next(row for row in load_registry() if row.source_id == SOURCE_ID)
    assert entry.columns
    assert entry.row_count_min == entry.row_count_max == 4_699_296
    assert (entry.period_first, entry.period_last) == ("1948", "2021")
    source = replace(
        fx.entry(),
        skip_reason="gravity_metadata_unconfirmed",
        columns=(),
        row_count_min=None,
        row_count_max=None,
        period_first="",
        period_last="",
    )
    body = fx.archive(TEXTS)
    net = Network(body)
    record = first(tmp_path, config(body), net, source)
    assert net.archives == 1
    assert record["sha256"] == sha(body)
    assert record["bytes"] == len(body)


def test_first_read_committed_confirmed_refuses_before_request(tmp_path):
    from eii_custodian.publicdata.fetch.registry import load_registry
    from eii_custodian.publicdata.gravity.config import load_config

    def forbidden(*args, **kwargs):
        raise AssertionError("confirmed first read requested transport")

    source = next(row for row in load_registry() if row.source_id == SOURCE_ID)
    with pytest.raises(GravityError, match=r"^first_read_not_pending$"):
        importlib.import_module(
            "eii_custodian.publicdata.gravity.first_read"
        ).first_read_gravity(
            source,
            load_config(),
            forbidden,
            forbidden,
            tmp_path,
            lambda: TIME,
            lambda _: None,
        )
