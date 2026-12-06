"""Invented first-read CSVs only; no network and no real cache."""

from collections import Counter
from contextlib import contextmanager
from dataclasses import replace
from hashlib import md5, sha256
from importlib import import_module
from types import SimpleNamespace

import pytest
from custodian.tests.fixtures.atlas.invented import configuration, entry
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.atlas.config import AtlasError, Config, load_config
from eii_custodian.publicdata.fetch.allowlist import approve

HOST = "dvn-cloud-iqss.s3.amazonaws.com"
STAMP = "2026-11-29T00:00:00Z"
SIGNATURE = "INVENTED-SIGNED-QUERY-DO-NOT-KEEP"
BODIES = (
    b"year,code,value\n2091,QAT,-001.20\n2092,ABC,\n",
    b"partner\nQAT\n",
    b"code,name\nQAT,Invented\n",
)


def api():
    from eii_custodian.publicdata import atlas

    found = getattr(atlas, "first_read", None)
    if found is None:
        try:
            found = import_module("eii_custodian.publicdata.atlas.first_read")
        except ModuleNotFoundError:
            pass
    assert found is not None, "first-read stage is absent"
    return found


def fixture(bodies=BODIES):
    raw = configuration()
    raw.update(confirmed=False, row_bound_origin="pending")
    base = Config.from_mapping(raw)
    files = tuple(
        SimpleNamespace(
            name=f"invented-{i}.csv",
            role="grain" if i < 2 else "country_dictionary",
            grain=base.downloads[min(i, 1)].kind,
            url=f"https://dataverse.harvard.edu/api/access/datafile/{i + 1}",
            bytes=len(body),
            md5=md5(body).hexdigest(),
            dataset="doi:10.0000/INVENTED-A",
            observed_sha256="a" * 64,
            retrieved_on="2091-01-01",
            observed_header=("invented_column",),
        )
        for i, body in enumerate(bodies)
    )
    cfg = SimpleNamespace(**vars(base), bound_origin=base.bound_origin)
    cfg.first_read_files = files
    cfg.first_read_storage_host = HOST
    cfg.reviewed_urls = (*base.reviewed_urls, *(item.url for item in files))
    return replace(entry(), skip_reason="atlas_metadata_unconfirmed"), cfg


class Transport:
    def __init__(self, cfg, bodies=BODIES, hops=None):
        self.bodies = dict(
            zip((f.url for f in cfg.first_read_files), bodies, strict=True)
        )
        self.calls = Counter()
        self.hops = hops

    @contextmanager
    def __call__(self, url):
        self.calls[url] += 1
        final = f"https://{HOST}/invented?signature={SIGNATURE}"
        hops = (final,) if self.hops is None else self.hops
        yield SimpleNamespace(
            final_url=hops[-1],
            hops=hops,
            declared_length=None,
            # Identity negatives must reach the admission assertion, not a fixture KeyError.
            chunks=iter([self.bodies.get(url, BODIES[0])]),
        )


def run(cache, source=None, cfg=None, transport=None):
    if cfg is None:
        source, cfg = fixture()
    transport = transport or Transport(cfg)
    return api().first_read_atlas(
        source, cfg, transport, cache, lambda: STAMP, lambda _: None
    )


def fixture_columns(body):
    import csv
    import io
    import re

    rows = list(csv.reader(io.StringIO(body.decode())))
    columns = {}
    for index, name in enumerate(rows[0]):
        values = [row[index] for row in rows[1:]]
        numbers = [v for v in values if re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", v)]
        others = Counter(v for v in values if v and v not in numbers)
        column = {
            "empty": values.count(""),
            "decimal": len(numbers),
            "other": sum(others.values()),
            "whole_digits": max(
                (len(v.removeprefix("-").split(".")[0]) for v in numbers), default=0
            ),
            "fractional_digits": max(
                (len(v.partition(".")[2]) for v in numbers), default=0
            ),
            "values": dict(list(others.items())[:16]),
            "remaining_distinct": max(0, len(others) - 16),
            "target": values.count("QAT"),
        }
        if name == "year":
            years = [int(v) for v in values if re.fullmatch(r"[0-9]{4}", v)]
            column["year"] = {
                "min": min(years, default=None),
                "max": max(years, default=None),
                "invalid": len(values) - len(years),
            }
        columns[name] = column
    return columns


def test_full_first_read(tmp_path):
    source, cfg = fixture()
    transport = Transport(cfg)
    result = run(tmp_path, source, cfg, transport)
    assert transport.calls == Counter({f.url: 1 for f in cfg.first_read_files})
    assert transport.calls[cfg.page] == 0
    assert [f["name"] for f in result["files"]] == [
        f.name for f in cfg.first_read_files
    ]
    for record, body in zip(result["files"], BODIES, strict=True):
        assert record["bytes"] == len(body)
        assert record["sha256"] == sha256(body).hexdigest()
        assert record["md5"] == md5(body).hexdigest()
        assert record["header"] == body.decode().splitlines()[0].split(",")
        assert record["rows"] == len(body.decode().splitlines()) - 1
        assert record["columns"] == fixture_columns(body)
    columns = result["files"][0]["columns"]
    assert columns["year"]["year"] == {"min": 2091, "max": 2092, "invalid": 0}
    assert columns["code"]["target"] == 1
    assert columns["code"]["values"] == {"QAT": 1, "ABC": 1}
    assert columns["value"]["empty"] == 1
    assert columns["value"]["decimal"] == 1
    assert columns["value"]["whole_digits"] == 3
    assert columns["value"]["fractional_digits"] == 2
    for path in tmp_path.rglob("*"):
        if path.is_file():
            assert SIGNATURE.encode() not in path.read_bytes()
            assert "manifest" not in path.name
            assert "selection" not in path.name
    assert SIGNATURE not in repr(result)
    assert run(tmp_path, source, cfg, Transport(cfg)) == result


@pytest.mark.parametrize("change", ["short", "long", "md5", "duplicate", "empty"])
def test_bad_inventory_and_header(tmp_path, change):
    bodies = list(BODIES)
    if change == "duplicate":
        bodies[0] = b"a,a\nx,y\n"
    if change == "empty":
        bodies[0] = b"\nx,y\n"
    source, cfg = fixture(bodies)
    transport = Transport(cfg, bodies)
    if change == "short":
        transport.bodies[cfg.first_read_files[0].url] = bodies[0][:-1]
    if change == "long":
        transport.bodies[cfg.first_read_files[0].url] = bodies[0] + b"x"
    if change == "md5":
        transport.bodies[cfg.first_read_files[1].url] = bodies[1].replace(b"Q", b"X")
    reason = (
        "archive_bytes"
        if change in {"short", "long"}
        else "first_read_inventory"
        if change == "md5"
        else "first_read_header"
    )
    with pytest.raises(AtlasError, match=f"^{reason}$"):
        run(tmp_path, source, cfg, transport)
    assert not list(tmp_path.rglob("*"))
    assert transport.calls == Counter(
        {f.url: 1 for f in cfg.first_read_files[: 2 if change == "md5" else 1]}
    )


@pytest.mark.parametrize(
    "hop",
    [
        f"https://other.example/path?{SIGNATURE}",
        f"http://{HOST}/path?{SIGNATURE}",
        f"https://{HOST}:443/path?{SIGNATURE}",
        "two",
    ],
)
def test_redirects(tmp_path, hop):
    source, cfg = fixture()
    hops = (f"https://{HOST}/one", f"https://{HOST}/two") if hop == "two" else (hop,)
    transport = Transport(cfg, hops=hops)
    with pytest.raises(AtlasError, match=r"^blocked_host$") as exc:
        run(tmp_path, source, cfg, transport)
    assert SIGNATURE not in str(exc.value)
    assert not list(tmp_path.rglob("*"))
    assert transport.calls == Counter({cfg.first_read_files[0].url: 1})


@pytest.mark.parametrize(
    "field,value",
    [
        ("confirmed", True),
        ("bound_origin", "assumption"),
        ("skip_reason", ""),
        ("finished_only", False),
    ],
)
def test_not_pending(tmp_path, field, value):
    source, cfg = fixture()
    if field == "skip_reason":
        source = replace(source, skip_reason=value)
    else:
        setattr(cfg, field, value)
    transport = Transport(cfg)
    with pytest.raises(AtlasError, match=r"^first_read_not_pending$"):
        run(tmp_path, source, cfg, transport)
    assert not transport.calls


@pytest.mark.parametrize(
    "change",
    ["unreviewed", "page", "form", "bytes", "md5", "duplicate", "empty", "host"],
)
def test_identity(tmp_path, change):
    source, cfg = fixture()
    transport = Transport(cfg)
    first = cfg.first_read_files[0]
    if change == "unreviewed":
        cfg.reviewed_urls = cfg.reviewed_urls[:-3]
    elif change == "page":
        first.url = cfg.page
    elif change == "form":
        first.url = "https://dataverse.harvard.edu/other"
        cfg.reviewed_urls += (first.url,)
    elif change == "bytes":
        first.bytes = 0
    elif change == "md5":
        first.md5 = "a" * 31
    elif change == "duplicate":
        cfg.first_read_files[1].url = first.url
    elif change == "empty":
        cfg.first_read_files = ()
    else:
        cfg.first_read_storage_host = "other.example"
    with pytest.raises(AtlasError, match=r"^first_read_identity$"):
        run(tmp_path, source, cfg, transport)
    assert not transport.calls


def test_distinct_values(tmp_path):
    bodies = (b"label\n" + b"".join(f"invented-{i}\n".encode() for i in range(20)),)
    source, cfg = fixture(bodies)
    transport = Transport(cfg, bodies)
    result = run(tmp_path, source, cfg, transport)
    assert transport.calls == Counter({cfg.first_read_files[0].url: 1})
    col = result["files"][0]["columns"]["label"]
    assert len(col["values"]) == 16
    assert col["remaining_distinct"] == 4


def test_reuse(tmp_path):
    source, cfg = fixture()
    initial = Transport(cfg)
    expected = run(tmp_path, source, cfg, initial)
    assert initial.calls == Counter({f.url: 1 for f in cfg.first_read_files})
    hashes = {p.name for p in (tmp_path / "atlas_complexity").glob("*.firstread.json")}
    transport = Transport(cfg)
    assert run(tmp_path, source, cfg, transport) == expected
    assert {
        p.name for p in (tmp_path / "atlas_complexity").glob("*.firstread.json")
    } == hashes
    assert not transport.calls
    digest = expected["files"][0]["sha256"]
    held = tmp_path / "atlas_complexity" / f"{digest}.csv"
    held.write_bytes(b"x" + BODIES[0][1:])
    with pytest.raises(AtlasError, match=r"^cache_integrity$"):
        run(tmp_path, source, cfg, transport)
    assert not transport.calls


def test_committed_configuration():
    cfg = load_config()
    files = getattr(cfg, "first_read_files", ())
    assert len(files) == 9
    assert sum(f.bytes for f in files) == 16_044_269_413
    assert cfg.confirmed is True
    assert cfg.bound_origin == "lead_counted"


@pytest.mark.parametrize("host", ["dataverse.harvard.edu", HOST])
def test_hosts(host):
    assert approve(f"https://{host}/invented").ok
    assert not approve(f"https://{host}.example/invented").ok
    assert approve(f"https://{host}.example/invented").reason == "host_refused"
    assert not approve("https://dvn-cloud-iqss.s3.us-east-1.amazonaws.com/invented").ok
    assert (
        approve("https://dvn-cloud-iqss.s3.us-east-1.amazonaws.com/invented").reason
        == "host_refused"
    )


def test_partly_held(tmp_path):
    source, cfg = fixture()
    result = run(tmp_path, source, cfg)
    digest = result["files"][1]["sha256"]
    directory = tmp_path / "atlas_complexity"
    for path in directory.rglob(f"{digest}.csv"):
        path.unlink()
    transport = Transport(cfg)
    assert run(tmp_path, source, cfg, transport) == result
    assert transport.calls == Counter({cfg.first_read_files[1].url: 1})


def test_only_ordinary_helper_files_and_no_release(tmp_path):
    import json

    from eii_custodian.publicdata.atlas.contracts import read_selected
    from eii_custodian.publicdata.fetch.snapshots import publish_file

    source, cfg = fixture()
    cache = tmp_path / "cache"
    result = run(cache, source, cfg)
    directory = cache / "atlas_complexity"
    reference = tmp_path / "reference"
    for record in result["files"]:
        digest = record["sha256"]
        body = directory / f"{digest}.csv"
        side = json.loads((directory / f"{digest}.meta.json").read_text())
        publish_file(reference, "csv", body, side, compatibility=True)
        with pytest.raises(AtlasError, match=r"^selected_manifest_invalid$"):
            read_selected(cache, digest)
    body = next(directory.glob("*.firstread.json"))
    side = json.loads((directory / f"{body.name.split('.')[0]}.meta.json").read_text())
    publish_file(reference, "firstread.json", body, side, compatibility=True)
    assert {
        str(p.relative_to(directory)) for p in directory.rglob("*") if p.is_file()
    } == {str(p.relative_to(reference)) for p in reference.rglob("*") if p.is_file()}


@settings(deadline=None)
@given(
    st.lists(
        st.sampled_from(["", "QAT", "ABC", "-001.20", "0", "NaN", "+1", "1e2", "word"]),
        max_size=40,
    )
)
def test_measure_cells_generated(values):
    import tempfile
    from pathlib import Path

    body = ("value\n" + "".join('"' + value + '"\n' for value in values)).encode()
    expected = SimpleNamespace(
        name="invented.csv",
        role="grain",
        grain="country_product_year",
        bytes=len(body),
        md5=md5(body).hexdigest(),
    )
    with tempfile.TemporaryDirectory() as folder:
        path = Path(folder) / "invented.csv"
        path.write_bytes(body)
        record = api().measure_file(path, expected)
    column = record["columns"]["value"]
    assert record["rows"] == len(values)
    assert column["empty"] + column["decimal"] + column["other"] == len(values)
    assert column["target"] == values.count("QAT")


def test_offline_inventory_stops_at_one_over(tmp_path):
    body = BODIES[0]
    _, cfg = fixture()
    target = tmp_path / "invented.csv"
    target.write_bytes(body + b"x")
    with pytest.raises(AtlasError, match=r"^first_read_inventory$"):
        api().measure_file(target, cfg.first_read_files[0])


@pytest.mark.parametrize(
    "change",
    [
        "access",
        "role",
        "grain",
        "name",
        "source",
        "policy",
        "publisher",
        "licence",
        "licence_id",
        "title",
        "landing",
        "nightly",
        "key",
        "duplicate_name",
        "allowed_host",
        "page_address",
        "bytes_type",
        "empty_name",
        "decision_dataset",
        "decision",
        "terms",
        "terms_form",
    ],
)
def test_additional_identity_guards(tmp_path, change):
    source, cfg = fixture()
    transport = Transport(cfg)
    if change == "access":
        cfg.access = "paid_tier"
    elif change == "role":
        cfg.first_read_files[0].role = "invented_unknown"
    elif change == "grain":
        cfg.first_read_files[0].grain = "invented_unknown"
    elif change == "name":
        cfg.first_read_files[0].name = "../invented.csv"
    elif change == "duplicate_name":
        cfg.first_read_files[1].name = cfg.first_read_files[0].name
    elif change == "allowed_host":
        cfg.first_read_storage_host = "invented.example"
    elif change == "page_address":
        cfg.page = cfg.first_read_files[0].url
        source = replace(source, landing_url=cfg.page)
    elif change == "bytes_type":
        cfg.first_read_files[0].bytes = float(cfg.first_read_files[0].bytes)
    elif change == "empty_name":
        cfg.first_read_files[0].name = ""
    elif change == "decision_dataset":
        source = replace(source, licence_basis="dataset", decision_record="0026")
    elif change == "licence":
        source = replace(source, licence_basis="dataset", decision_record="")
        api()._identity(source, cfg)
        source = replace(source, licence_basis="invented_unknown")
    else:
        field, value = {
            "source": ("source_id", "invented_unknown"),
            "policy": ("commit_allowed", True),
            "publisher": ("publisher", "invented_other"),
            "licence_id": ("licence_id", ""),
            "title": ("title_en", ""),
            "landing": ("landing_url", "https://invented.example/page"),
            "nightly": ("nightly_live_fetch", False),
            "key": ("key", "invented_unknown"),
            "decision": ("decision_record", ""),
            "terms": ("terms_read_on", "not-a-date"),
            "terms_form": ("terms_read_on", "2091-W01-1"),
        }[change]
        source = replace(source, **{field: value})
    with pytest.raises(AtlasError, match=r"^first_read_identity$"):
        run(tmp_path, source, cfg, transport)
    assert not transport.calls


@pytest.mark.parametrize(
    "field,value",
    [
        ("fetch_url", "https://dataverse.harvard.edu/api/access/datafile/999"),
        ("fetch_host", "other.example"),
        ("bytes", 1),
        ("md5", "a" * 32),
        ("sha256", "a" * 64),
        ("retrieved_utc", "not-a-date"),
        ("source_id", "invented_other"),
    ],
)
def test_held_receipt_refuses(tmp_path, field, value):
    import json

    source, cfg = fixture()
    result = run(tmp_path, source, cfg)
    side = tmp_path / "atlas_complexity" / f"{result['files'][0]['sha256']}.meta.json"
    row = json.loads(side.read_text())
    row[field] = value
    side.write_text(json.dumps(row))
    transport = Transport(cfg)
    with pytest.raises(AtlasError, match=r"^first_read_receipt$"):
        run(tmp_path, source, cfg, transport)
    assert not transport.calls


def test_invalid_clock(tmp_path):
    source, cfg = fixture()
    transport = Transport(cfg)
    with pytest.raises(AtlasError, match=r"^first_read_receipt$"):
        api().first_read_atlas(
            source, cfg, transport, tmp_path, lambda: "not-a-date", lambda _: None
        )
    assert transport.calls == Counter({cfg.first_read_files[0].url: 1})
    assert not list(tmp_path.rglob("*"))


@pytest.mark.parametrize(
    "hop",
    [
        f"https://{HOST}/invented\x01",
        f"https://{HOST}:invalid/invented",
        f"https://invented@{HOST}/invented",
    ],
)
def test_additional_redirect_guards(tmp_path, hop):
    source, cfg = fixture()
    transport = Transport(cfg, hops=(hop,))
    with pytest.raises(AtlasError, match=r"^blocked_host$"):
        run(tmp_path, source, cfg, transport)
    assert transport.calls == Counter({cfg.first_read_files[0].url: 1})
    assert not list(tmp_path.rglob("*"))


def test_initial_address_guard():
    _, cfg = fixture()
    transport = Transport(cfg)
    checked = api()._transport(transport, cfg.first_read_files[0], HOST)
    with pytest.raises(AtlasError, match=r"^blocked_host$"):
        with checked(cfg.first_read_files[1].url):
            raise AssertionError("wrong initial address admitted")
    assert not transport.calls


@pytest.mark.parametrize("body", [b"a,b\nx\n", b"\xff\nx\n"])
def test_malformed_csv(tmp_path, body):
    source, cfg = fixture((body,))
    transport = Transport(cfg, (body,))
    with pytest.raises(AtlasError, match=r"^first_read_header$"):
        run(tmp_path, source, cfg, transport)
    assert not list(tmp_path.rglob("*"))
    assert transport.calls == Counter({cfg.first_read_files[0].url: 1})


@pytest.mark.parametrize("body", ["[]", "{invalid"])
def test_malformed_receipt(tmp_path, body):
    source, cfg = fixture()
    result = run(tmp_path, source, cfg)
    side = tmp_path / "atlas_complexity" / f"{result['files'][0]['sha256']}.meta.json"
    side.write_text(body)
    transport = Transport(cfg)
    with pytest.raises(AtlasError, match=r"^first_read_receipt$"):
        run(tmp_path, source, cfg, transport)
    assert not transport.calls


def test_publication_refuses_without_retaining_attempt(tmp_path, monkeypatch):
    from eii_custodian.publicdata.fetch.snapshots import SnapshotError

    module = api()
    source, cfg = fixture()
    transport = Transport(cfg)

    def fail(*args, **kwargs):
        raise SnapshotError(SIGNATURE)

    monkeypatch.setattr(module, "publish_file", fail)
    with pytest.raises(AtlasError, match=r"^cache_integrity$") as exc:
        run(tmp_path, source, cfg, transport)
    assert SIGNATURE not in str(exc.value)
    assert not list(tmp_path.rglob("*"))
    assert transport.calls == Counter({f.url: 1 for f in cfg.first_read_files})


def test_link_failure_removes_only_attempt(tmp_path, monkeypatch):
    module = api()
    staged = tmp_path / "staged"
    staged.mkdir()
    (staged / "first").write_bytes(b"invented first")
    (staged / "second").write_bytes(b"invented second")
    destination = tmp_path / "destination"
    original = module.os.link
    calls = []

    def fail_second(source, target):
        calls.append(target)
        if len(calls) == 2:
            raise OSError(SIGNATURE)
        original(source, target)

    monkeypatch.setattr(module.os, "link", fail_second)
    with pytest.raises(AtlasError, match=r"^cache_integrity$") as exc:
        module._publish_all(staged, destination)
    assert SIGNATURE not in str(exc.value)
    assert not list(destination.rglob("*"))
    assert (staged / "first").read_bytes() == b"invented first"


def test_held_digest_shape(tmp_path):
    import json

    source, cfg = fixture()
    expected = cfg.first_read_files[0]
    directory = tmp_path / "atlas_complexity"
    directory.mkdir()
    side = {
        "source_id": source.source_id,
        "key": source.key,
        "first_read_name": expected.name,
        "fetch_url": expected.url,
        "fetch_host": HOST,
        "bytes": expected.bytes,
        "md5": expected.md5,
        "sha256": "not-a-hash",
        "retrieved_utc": STAMP,
    }
    (directory / "not-a-hash.meta.json").write_text(json.dumps(side))
    transport = Transport(cfg)
    with pytest.raises(AtlasError, match=r"^first_read_receipt$"):
        run(tmp_path, source, cfg, transport)
    assert not transport.calls


def test_missing_body_index_path(tmp_path):
    import json

    source, cfg = fixture()
    result = run(tmp_path, source, cfg)
    digest = result["files"][0]["sha256"]
    directory = tmp_path / "atlas_complexity"
    (directory / f"{digest}.csv").unlink()
    index = directory / "index" / f"{digest}.json"
    row = json.loads(index.read_text())
    row["path"] = "invalid"
    index.write_text(json.dumps(row))
    before = {
        str(p.relative_to(directory)): p.read_bytes()
        for p in directory.rglob("*")
        if p.is_file()
    }
    transport = Transport(cfg)
    with pytest.raises(AtlasError, match=r"^first_read_receipt$"):
        run(tmp_path, source, cfg, transport)
    assert transport.calls == Counter({cfg.first_read_files[0].url: 1})
    assert {
        str(p.relative_to(directory)): p.read_bytes()
        for p in directory.rglob("*")
        if p.is_file()
    } == before


def test_held_receipt_canonical_parity(tmp_path, monkeypatch):
    module = api()
    source, cfg = fixture()
    run(tmp_path, source, cfg)
    original = module.read_snapshot

    def different_sidecar(directory, identity):
        snapshot = original(directory, identity)
        return replace(
            snapshot, sidecar={**snapshot.sidecar, "invented_extra": "different"}
        )

    monkeypatch.setattr(module, "read_snapshot", different_sidecar)
    transport = Transport(cfg)
    with pytest.raises(AtlasError, match=r"^first_read_receipt$"):
        run(tmp_path, source, cfg, transport)
    assert not transport.calls


def test_first_read_list_is_closed():
    raw = configuration()
    raw["first_read_files"] = "not-a-list"
    with pytest.raises(AtlasError, match=r"^configuration_type$"):
        Config.from_mapping(raw)


@pytest.mark.parametrize(
    "case", ["control", "k2", "k4", "k5", "k9", "k10", "k11", "k16a", "k16b", "k26"]
)
def test_identity_direct(case):
    from eii_custodian.publicdata.atlas.config import SOURCE_ID, FirstReadFile

    # Use Entry and Config, as first_read_atlas does at first_read.py:340 (L-2798).
    source = entry()
    _, pending = fixture()
    cfg = replace(
        Config.from_mapping(configuration()),
        first_read_files=tuple(
            FirstReadFile(**vars(f)) for f in pending.first_read_files
        ),
        first_read_storage_host=pending.first_read_storage_host,
        reviewed_urls=pending.reviewed_urls,
    )
    api()._identity(source, cfg)
    files = cfg.first_read_files
    if case == "k2":
        cfg = replace(cfg, first_read_files=())
    elif case == "k4":
        cfg = replace(
            cfg,
            first_read_files=(
                files[0],
                replace(files[1], url=files[0].url),
                *files[2:],
            ),
        )
    elif case == "k5":
        cfg = replace(cfg, first_read_storage_host="invented.example")
    elif case in {"k9", "k10", "k11"}:
        # True compares above zero, isolating the exact-int check from positivity.
        changes = {"k9": {"bytes": True}, "k10": {"bytes": 0}, "k11": {"md5": "A" * 32}}
        cfg = replace(
            cfg, first_read_files=(replace(files[0], **changes[case]), *files[1:])
        )
    elif case == "k16a":
        source = replace(source, source_id="invented_other", key=SOURCE_ID)
    elif case == "k16b":
        source = replace(source, source_id="invented_other", key="invented_other")
    elif case == "k26":
        source = replace(source, terms_read_on="2026-02-30")
    if case == "control":
        api()._identity(source, cfg)
    else:
        with pytest.raises(AtlasError, match=r"^first_read_identity$"):
            api()._identity(source, cfg)


def test_inventory_byte_count_alone(tmp_path):
    from eii_custodian.publicdata.atlas.config import FirstReadFile

    body = BODIES[0] + b"x"
    _, cfg = fixture()
    expected = replace(
        FirstReadFile(**vars(cfg.first_read_files[0])), md5=md5(body).hexdigest()
    )
    target = tmp_path / "invented.csv"
    target.write_bytes(body)
    # Direct bounded inventory (first_read.py:51): all declared bytes plus one
    # are hashed, so the MD5 require at :63 passes if the byte guard is removed.
    with pytest.raises(AtlasError, match=r"^first_read_inventory$"):
        api()._inventory(target, expected)


def test_activated_atlas_refuses_pending_first_read(tmp_path):
    from eii_custodian.publicdata.fetch.registry import load_registry

    source = next(row for row in load_registry() if row.key == "atlas_complexity")
    assert source.skip_reason == ""

    def forbidden(*args):
        raise AssertionError("activated source requested by pending first read")

    with pytest.raises(AtlasError, match=r"^first_read_not_pending$"):
        api().first_read_atlas(
            source, load_config(), forbidden, tmp_path, forbidden, forbidden
        )
    assert not list(tmp_path.iterdir())
