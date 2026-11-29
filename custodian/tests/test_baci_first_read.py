"""Invented-only first-read behaviour and immutable reuse proofs."""

import csv
import hashlib
import importlib
import importlib.util
import io
import json
from contextlib import contextmanager
from dataclasses import fields, replace
from types import SimpleNamespace
from zipfile import ZipFile

import pytest
from custodian.tests.fixtures.baci.invented import (
    MEMBERS,
    archive,
    configuration,
    entry,
    metadata,
)

from eii_custodian.publicdata.baci.config import BaciError, Config
from eii_custodian.publicdata.baci.fetch import fetch_baci

STAMP = "2026-11-16T00:00:00Z"
LATER = "2026-11-17T00:00:00Z"


def fixture(texts=None):
    default_texts = texts is None
    texts = dict(MEMBERS if texts is None else texts)
    if default_texts:
        texts["invented-country.csv"] = texts["invented-country.csv"].replace(
            "00Q,Invented target,", "00Q,Invented target,QAT"
        )
    body = archive(texts)
    raw = configuration()
    if "first_read_sha256" in {field.name for field in fields(Config)}:
        raw["first_read_sha256"] = ""
    raw.update(confirmed=False, raw_rows=None, archive_bytes=[len(body)] * 2)
    with ZipFile(io.BytesIO(body)) as zipped:
        for member in raw["members"]:
            info = zipped.getinfo(member["name"])
            member.update(
                bytes=[info.file_size] * 2,
                compressed_bytes=[info.compress_size] * 2,
                rows=None,
            )
    return texts, body, Config.from_mapping(raw)


class Calls:
    def __init__(self, body):
        self.body = body
        self.archives = 0
        self.pages = 0

    def metadata(self, url):
        self.pages += 1
        return metadata(url)

    @contextmanager
    def stream(self, url):
        self.archives += 1
        yield SimpleNamespace(
            final_url=url, hops=(), declared_length=None, chunks=iter([self.body])
        )


def first(cache, config, calls, source=None, stamp=STAMP):
    """The absent base capability is an assertion result, never an import error."""
    name = "eii_custodian.publicdata.baci.first_read"
    if importlib.util.find_spec(name) is None:
        return "first_read_absent", None
    module = importlib.import_module(name)
    try:
        result = module.first_read_baci(
            replace(entry(), skip_reason="baci_metadata_unconfirmed")
            if source is None
            else source,
            config,
            calls.metadata,
            calls.stream,
            cache,
            lambda: stamp,
            lambda _: None,
        )
        return "ok", result
    except BaciError as exc:
        return str(exc), None


def record(cache, digest):
    return json.loads((cache / "cepii_baci" / f"{digest}.firstread.json").read_bytes())


def files(cache):
    return {str(p.relative_to(cache)) for p in cache.rglob("*") if p.is_file()}


def confirmed(config, measured):
    updates = dict(
        confirmed=True,
        raw_rows=(measured["raw"],) * 2,
        qatar_key=measured["qatar_key"],
        missing_quantity=tuple(measured["quantity_tokens"]),
        members=tuple(
            replace(m, rows=(r["rows"],) * 2, sha256=r["sha256"])
            for m, r in zip(config.members, measured["members"], strict=True)
        ),
    )
    if "first_read_sha256" in {field.name for field in fields(Config)}:
        updates["first_read_sha256"] = measured["archive_sha256"]
    return replace(config, **updates)


def publish(cache, config, calls, stamp=STAMP):
    return fetch_baci(
        entry(),
        config,
        calls.metadata,
        calls.stream,
        cache,
        lambda: stamp,
        lambda _: None,
    )


def test_first_read_measures_and_keeps_only_helper_objects(tmp_path):
    texts, body, config = fixture()
    calls = Calls(body)
    status, digest = first(tmp_path / "cache", config, calls)
    assert status == "ok"
    assert calls.archives == 1
    measured = record(tmp_path / "cache", digest)
    expected = []
    with ZipFile(io.BytesIO(body)) as zipped:
        for m in config.members:
            rows = list(csv.reader(io.StringIO(texts[m.name])))
            info = zipped.getinfo(m.name)
            expected.append(
                dict(
                    name=m.name,
                    bytes=len(texts[m.name].encode()),
                    compressed_bytes=info.compress_size,
                    rows=len(rows) - 1,
                    sha256=hashlib.sha256(texts[m.name].encode()).hexdigest(),
                )
            )
    assert measured["members"] == expected
    trade = list(csv.DictReader(io.StringIO(texts["invented-year.csv"])))
    assert measured["raw"] == len(trade)
    assert measured["quantity_tokens"] == {"NA": 1}
    for column in ("value", "quantity"):
        cells = [row[column] for row in trade if row[column] != "NA"]
        assert measured["digits"][column] == dict(
            total=max(sum(c.isdigit() for c in cell) for cell in cells),
            fractional=max(len(cell.partition(".")[2]) for cell in cells),
        )
    assert measured["code_lengths"] == {
        "country_code": [3, 3],
        "exporter_code": [3, 3],
        "importer_code": [3, 3],
        "hs_code": [6, 6],
        "iso3": [0, 3],
    }
    assert measured["qatar_key"] == "00Q"
    assert measured["archive_sha256"] == hashlib.sha256(body).hexdigest()
    assert measured["archive_bytes"] == len(body)
    from eii_custodian.publicdata.baci.contracts import read_selected
    from eii_custodian.publicdata.baci.fetch import _publish

    directory = tmp_path / "cache/cepii_baci"
    objects = [p for p in directory.iterdir() if p.suffix in {"zip", ".zip"}]
    objects += list(directory.glob("*.acquisition.json"))
    objects += list(directory.glob("*.firstread.json"))
    assert len(objects) == 3
    expected_folder = tmp_path / "expected"
    for path in objects:
        receipt = json.loads(
            (directory / f"{path.name.split('.')[0]}.meta.json").read_bytes()
        )
        _publish(path, expected_folder / path.name, receipt)
        with pytest.raises(BaciError, match="selected_manifest_invalid"):
            read_selected(tmp_path / "cache", path.name.split(".")[0])
    assert files(directory) == files(expected_folder)


@pytest.mark.parametrize("difference", [-1, 1])
def test_first_read_stream_bounds(tmp_path, difference):
    _, body, config = fixture()
    calls = Calls(body[:-1] if difference < 0 else body + b"x")
    status, _ = first(tmp_path, config, calls)
    assert status == "archive_bytes"
    assert calls.archives == 1
    assert files(tmp_path) == set()


@pytest.mark.parametrize("case", ["missing", "extra", "expanded", "compressed"])
def test_first_read_inventory(tmp_path, case):
    texts, body, config = fixture()
    if case == "missing":
        del texts["invented-year.csv"]
        body = archive(texts)
        config = replace(config, archive_bytes=(len(body),) * 2)
    elif case == "extra":
        texts["invented-extra.txt"] = "Invented extra"
        body = archive(texts)
        config = replace(config, archive_bytes=(len(body),) * 2)
    else:
        member = config.members[0]
        key = "bytes" if case == "expanded" else "compressed_bytes"
        span = getattr(member, key)
        config = replace(
            config,
            members=(replace(member, **{key: (span[0] + 1,) * 2}), *config.members[1:]),
        )
    calls = Calls(body)
    status, _ = first(tmp_path, config, calls)
    assert files(tmp_path) == set()
    assert status == "first_read_inventory"
    assert calls.archives == 1


@pytest.mark.parametrize(
    "case,reason",
    [
        ("header", "first_read_header"),
        ("tokens", "first_read_tokens"),
        ("target_none", "first_read_target"),
        ("target_two", "first_read_target"),
    ],
)
def test_first_read_member_refusals(tmp_path, case, reason):
    texts, _, _ = fixture()
    if case == "header":
        texts["invented-year.csv"] = texts["invented-year.csv"].replace(
            "year,", "wrong,", 1
        )
    elif case == "tokens":
        header = texts["invented-year.csv"].splitlines()[0]
        texts["invented-year.csv"] = (
            header
            + "\n"
            + "".join(
                f"2091,00Q,00A,000001,1,missing-{i},invented-HS-A\n" for i in range(9)
            )
        )
    elif case == "target_none":
        texts["invented-country.csv"] = texts["invented-country.csv"].replace("QAT", "")
    else:
        texts["invented-country.csv"] += "00B,Invented duplicate,QAT\n"
    _, body, config = fixture(texts)
    calls = Calls(body)
    status, _ = first(tmp_path, config, calls)
    assert status == reason
    assert calls.archives == 1
    assert files(tmp_path) == set()


@pytest.mark.parametrize(
    "case,reason",
    [
        ("confirmed", "first_read_not_pending"),
        ("skip", "first_read_not_pending"),
        ("url", "first_read_identity"),
        ("range", "first_read_identity"),
        ("compressed", "first_read_identity"),
    ],
)
def test_first_read_admission(tmp_path, case, reason):
    _, body, config = fixture()
    source = replace(entry(), skip_reason="baci_metadata_unconfirmed")
    if case == "confirmed":
        config = replace(config, confirmed=True)
    elif case == "skip":
        source = replace(source, skip_reason="")
    elif case == "url":
        source = replace(source, url="https://www.data.gov.qa/invented-unreviewed.zip")
    elif case == "range":
        config = replace(config, archive_bytes=(1, len(body)))
    else:
        config = replace(
            config,
            members=(
                replace(config.members[0], compressed_bytes=None),
                *config.members[1:],
            ),
        )
    calls = Calls(body)
    status, _ = first(tmp_path, config, calls, source)
    assert status == reason
    assert calls.archives == calls.pages == 0
    assert files(tmp_path) == set()


def test_first_read_reuse_and_rehash(tmp_path):
    _, body, config = fixture()
    calls = Calls(body)
    status, digest = first(tmp_path, config, calls)
    assert status == "ok"
    again = Calls(body)
    assert first(tmp_path, config, again, stamp=LATER) == ("ok", digest)
    assert again.archives == 0
    path = tmp_path / "cepii_baci" / f"{hashlib.sha256(body).hexdigest()}.zip"
    path.write_bytes(body[:-1] + bytes([body[-1] ^ 1]))
    corrupt = Calls(body)
    status, _ = first(tmp_path, config, corrupt)
    assert status == "cache_integrity"
    assert corrupt.archives == 0


def test_publish_held_bytes_and_first_retrieval(tmp_path):
    _, body, config = fixture()
    calls = Calls(body)
    status, digest = first(tmp_path / "held", config, calls)
    assert status == "ok"
    config = confirmed(config, record(tmp_path / "held", digest))
    held = Calls(body)
    outcome = publish(tmp_path / "held", config, held)
    assert held.archives == 0
    direct = publish(tmp_path / "direct", config, Calls(body))
    assert outcome.digest == direct.digest
    manifest = json.loads(
        (tmp_path / "held/cepii_baci" / f"{outcome.digest}.manifest.json").read_bytes()
    )
    for table in manifest["outputs"].values():
        name = f"{table['sha256']}.jsonl"
        assert (tmp_path / "held/cepii_baci" / name).read_bytes() == (
            tmp_path / "direct/cepii_baci" / name
        ).read_bytes()
    later = publish(tmp_path / "held", config, held, stamp=LATER)
    manifest = json.loads(
        (tmp_path / "held/cepii_baci" / f"{later.digest}.manifest.json").read_bytes()
    )
    assert manifest["receipt"]["retrieved_utc"] == STAMP
    assert held.archives == 0


def test_changed_count_stays_required(tmp_path):
    _, body, config = fixture()
    calls = Calls(body)
    status, digest = first(tmp_path, config, calls)
    assert status == "ok"
    config = confirmed(config, record(tmp_path, digest))
    members = tuple(
        replace(m, rows=(5, 5)) if m.kind == "trade" else m for m in config.members
    )
    calls = Calls(body)
    with pytest.raises(BaciError, match=r"^trade_count$"):
        publish(tmp_path, replace(config, members=members), calls)
    assert calls.archives == 0
    assert not list(tmp_path.rglob("*.manifest.json"))


def test_changed_archive_refused_before_parse(tmp_path):
    texts, body, config = fixture()
    from eii_custodian.publicdata.baci.parse import parse_archive

    original = tmp_path / "original.zip"
    original.write_bytes(body)
    # The base parser supplies confirmed counts without relying on first read.
    raw = configuration()
    raw.update(archive_bytes=[len(body)] * 2)
    config = Config.from_mapping(raw)
    parsed = parse_archive(original, config, tmp_path / "parsed")
    assert parsed["raw"] == 4
    if "first_read_sha256" in {f.name for f in fields(Config)}:
        config = replace(config, first_read_sha256=hashlib.sha256(body).hexdigest())
    texts["invented-year.csv"] = texts["invented-year.csv"].replace(
        "123456789012", "123456789013"
    )
    changed = archive(texts)
    assert len(changed) == len(body)
    calls = Calls(changed)
    reason = "ok"
    try:
        publish(tmp_path / "cache", config, calls)
    except BaciError as exc:
        reason = str(exc)
    assert reason == "archive_changed_since_first_read"
    assert calls.archives == 1
    assert not list((tmp_path / "cache").rglob("*.manifest.json"))


def test_generated_written_digit_extents(tmp_path):
    # Cartesian generator varies written zeroes independently of numeric magnitude.
    for whole in ("0", "001", "12345"):
        for fraction in ("", ".0", ".000123"):
            texts, _, _ = fixture()
            value = whole + fraction
            header = texts["invented-year.csv"].splitlines()[0]
            texts["invented-year.csv"] = (
                header + f"\n2091,00Q,00A,000001,{value},{value},invented-HS-A\n"
            )
            _, body, config = fixture(texts)
            cache = tmp_path / (whole + fraction)
            calls = Calls(body)
            status, digest = first(cache, config, calls)
            assert status == "ok"
            result = record(cache, digest)
            assert calls.archives == 1
            assert result["raw"] == 1
            assert (
                result["digits"]["value"]
                == result["digits"]["quantity"]
                == {
                    "total": len(whole) + len(fraction.lstrip(".")),
                    "fractional": len(fraction.lstrip(".")),
                }
            )


@pytest.mark.parametrize(
    "field,value,reason",
    [
        (
            "fetch_url",
            "https://www.data.gov.qa/invented-other.zip",
            "first_read_receipt",
        ),
        ("fetch_host", "unreviewed.invalid", "first_read_receipt"),
        ("fetch_host", [], "first_read_receipt"),
        ("sha256", "f" * 64, "first_read_receipt"),
        ("bytes", 1, "cache_integrity"),
        ("retrieved_utc", "invented-invalid-time", "first_read_receipt"),
    ],
)
def test_held_receipt_refuses_without_download(tmp_path, field, value, reason):
    _, body, config = fixture()
    status, _ = first(tmp_path, config, Calls(body))
    assert status == "ok"
    receipt = tmp_path / "cepii_baci" / f"{hashlib.sha256(body).hexdigest()}.meta.json"
    content = json.loads(receipt.read_bytes())
    content[field] = value
    receipt.write_text(json.dumps(content))
    before = files(tmp_path)
    calls = Calls(body)
    status, _ = first(tmp_path, config, calls)
    assert status == reason
    assert calls.archives == 0
    assert files(tmp_path) == before


def test_native_code_lengths_and_text_member(tmp_path):
    from custodian.tests.test_baci_archive_review import native_archive

    raw, original = native_archive()
    with ZipFile(io.BytesIO(original)) as zipped:
        texts = {name: zipped.read(name).decode() for name in zipped.namelist()}
    texts["invented-country.csv"] = texts["invented-country.csv"].replace("QQQ", "QAT")
    body = archive(texts)
    raw.update(confirmed=False, raw_rows=None, archive_bytes=[len(body)] * 2)
    with ZipFile(io.BytesIO(body)) as zipped:
        for member in raw["members"]:
            info = zipped.getinfo(member["name"])
            member.update(
                bytes=[info.file_size] * 2,
                compressed_bytes=[info.compress_size] * 2,
                rows=None,
            )
    calls = Calls(body)
    status, digest = first(tmp_path, Config.from_mapping(raw), calls)
    assert status == "ok"
    measured = record(tmp_path, digest)
    assert calls.archives == 1
    assert measured["code_lengths"].get("iso2") == [2, 2]
    assert measured["code_lengths"].get("iso3") == [3, 3]
    assert measured["raw"] == 1
    text = next(m for m in measured["members"] if m["name"] == "Readme.txt")
    assert text["rows"] is None
    assert text["sha256"] == hashlib.sha256(texts["Readme.txt"].encode()).hexdigest()


def test_held_archive_keeps_new_auxiliary_retrieval_times(tmp_path):
    _, body, config = fixture()
    terms_url = "https://www.data.gov.qa/invented-baci-terms"
    config = replace(config, reviewed_urls=(*config.reviewed_urls, terms_url))
    source = replace(entry(), terms_url=terms_url)
    status, digest = first(
        tmp_path,
        config,
        Calls(body),
        source=replace(source, skip_reason="baci_metadata_unconfirmed"),
        stamp=STAMP,
    )
    assert status == "ok"
    config = confirmed(config, record(tmp_path, digest))
    calls = Calls(body)
    outcome = fetch_baci(
        source,
        config,
        calls.metadata,
        calls.stream,
        tmp_path,
        lambda: LATER,
        lambda _: None,
    )
    directory = tmp_path / "cepii_baci"
    archive_receipt = json.loads(
        (directory / f"{config.first_read_sha256}.meta.json").read_bytes()
    )
    manifest = json.loads((directory / f"{outcome.digest}.manifest.json").read_bytes())
    assert archive_receipt["retrieved_utc"] == STAMP
    assert manifest["receipt"]["retrieved_utc"] == STAMP
    assert outcome.retrieved_utc == STAMP
    metadata_receipts = list((directory / "metadata").rglob("*.meta.json"))
    assert len(metadata_receipts) == 1
    metadata_receipt = json.loads(metadata_receipts[0].read_bytes())
    assert metadata_receipt["retrieved_utc"] == LATER
    terms_receipts = list((directory / "terms").rglob("*.meta.json"))
    assert len(terms_receipts) == 1
    terms_receipt = json.loads(terms_receipts[0].read_bytes())
    assert terms_receipt["retrieved_utc"] == LATER
    assert calls.archives == 0
