"""Offline first-read contract; every response value is invented."""

from __future__ import annotations

import importlib
import json
import socket
from dataclasses import replace
from hashlib import sha256
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlencode

import pytest
import yaml
from custodian.tests.fixtures.comtrade.invented import invented_entry, invented_policy
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.publicdata.comtrade.policy import UnconfirmedPolicy
from eii_custodian.publicdata.fetch.registry import load_registry

MODULE = "eii_custodian.publicdata.comtrade.first_read"
CONFIG = Path("custodian/publicdata/comtrade_first_read.yaml")
STAMP = "2026-11-29T05:36:16Z"
KEYS = "aggrLevel altQty altQtyUnitAbbr altQtyUnitCode cifvalue classificationCode classificationSearchCode cmdCode cmdDesc customsCode customsDesc flowCode flowDesc fobvalue freqCode grossWgt isAggregate isAltQtyEstimated isGrossWgtEstimated isLeaf isNetWgtEstimated isOriginalClassification isQtyEstimated isReported legacyEstimationFlag mosCode motCode motDesc netWgt partner2Code partner2Desc partner2ISO partnerCode partnerDesc partnerISO period primaryValue qty qtyUnitAbbr qtyUnitCode refMonth refPeriodId refYear reporterCode reporterDesc reporterISO typeCode".split()


def module():
    try:
        found = importlib.import_module(MODULE)
    except ModuleNotFoundError:
        found = None
    assert found is not None, "offline first-read stage exists"
    return found


def address(role, period):
    return "https://comtradeapi.un.org/data/v1/get/C/A/HS?" + urlencode(
        [
            ("reporterCode" if role == "reporter" else "partnerCode", "634"),
            ("period", period),
            ("flowCode", "M" if role == "reporter" else "X"),
            ("cmdCode", "TOTAL,AG2"),
            ("maxRecords", 100000),
            ("includeDesc", "false"),
        ]
    )


def fixture(tmp_path, change=None, config_change=None, count_rows=20):
    held = tmp_path / "held"
    held.mkdir()
    document = dict(
        host="comtradeapi.un.org",
        path="/data/v1/get/C/A/HS",
        periods=["2099"],
        flows=dict(reporter="M", mirror="X"),
        fixed_code="634",
        cmd_selector="TOTAL,AG2",
        record_cap=100000,
        top_keys=["count", "data", "elapsedTime", "error"],
        totals=dict(partner2Code=0, customsCode="C00", motCode=0),
        evidence_url="https://uncomtrade.org/docs/un-comtrade-api/",
        evidence_sha256="a" * 64,
        answers=[],
    )
    bodies = []
    for role in ("reporter", "mirror"):
        data = []
        for index in range(count_rows):
            row = dict.fromkeys(KEYS)
            row.update(
                period="2099",
                reporterCode=634 if role == "reporter" else 999,
                partnerCode=999 if role == "reporter" else 634,
                flowCode="M" if role == "reporter" else "X",
                cmdCode="TOTAL" if index == 0 else "01",
                classificationCode="H4" if index % 2 else "H6",
                partner2Code=0 if index % 2 else 1,
                customsCode="C00",
                motCode=0,
                cmdDesc=f"invented-{index}",
                qty=index,
                primaryValue=1.5,
                isReported=True,
            )
            data.append(row)
        payload = dict(count=len(data), data=data, elapsedTime="invented", error="")
        if change and role == "mirror":
            change(payload)
        body = json.dumps(payload).encode()
        digest = sha256(body).hexdigest()
        (held / f"{digest}.json").write_bytes(body)
        document["answers"].append(
            dict(
                name=role,
                role=role,
                period="2099",
                url=address(role, "2099"),
                bytes=len(body),
                sha256=digest,
                retrieved_utc=STAMP,
            )
        )
        bodies.append(payload)
    if config_change:
        config_change(document)
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml.safe_dump(document))
    entry = replace(
        invented_entry(invented_policy()),
        comtrade_policy=UnconfirmedPolicy(),
        skip_reason="metadata_unconfirmed",
        url="",
    )
    return entry, document, held, tmp_path / "cache", config_path, bodies


def run_fixture(values):
    entry, _, held, cache, path, _ = values
    api = module()
    return api.first_read_comtrade(
        entry, api.load_first_read(path), held, cache, lambda: STAMP
    )


def refuse(values, reason):
    _reason(lambda: run_fixture(values), reason)
    directory = values[3] / values[0].key
    assert not directory.exists() or not list(directory.rglob("*")), (
        "refusal leaves cache empty"
    )


def test_full(tmp_path):
    values = fixture(tmp_path)
    result = run_fixture(values)
    assert result["sha256"]
    records = result["record"]["answers"]
    for record, payload in zip(records, values[5], strict=True):
        assert record["count"] == len(payload["data"])
        assert set(record["item_keys"]) == set(KEYS)
        assert set(record["top_keys"]) == set(payload)
        assert record["sha256"] == values[1]["answers"][records.index(record)]["sha256"]
        assert record["bytes"] == values[1]["answers"][records.index(record)]["bytes"]
        for key in KEYS:
            fields = [row[key] for row in payload["data"]]
            counts = {}
            for value in fields:
                if value is not None:
                    text = json.dumps(value, sort_keys=True, separators=(",", ":"))
                    counts[text] = counts.get(text, 0) + 1
            profile = record["fields"][key]
            assert profile["nulls"] == sum(v is None for v in fields)
            assert profile["integers"] == sum(type(v) is int for v in fields)
            assert profile["numbers"] == sum(type(v) is float for v in fields)
            assert profile["texts"] == sum(type(v) is str for v in fields)
            assert profile["booleans"] == sum(type(v) is bool for v in fields)
            assert profile["distinct"] == len(counts)
            expected = sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))[:16]
            assert profile["top"] == [[text, count] for text, count in expected]
            assert profile["remaining_distinct"] == max(0, len(counts) - 16)
        assert record["classification_counts"] == {'"H4"': 10, '"H6"': 10}
        assert record["totals_count"] == record["other_count"] == 10
    directory = values[3] / values[0].key
    assert not {"manifest.json", "coverage.json", "selection.json", "state.json"} & {
        p.name for p in directory.rglob("*")
    }
    before = {
        p.relative_to(directory): p.read_bytes()
        for p in directory.rglob("*")
        if p.is_file()
    }
    assert run_fixture(values) == result
    api = module()
    assert (
        api.first_read_comtrade(
            values[0],
            api.load_first_read(values[4]),
            values[2],
            values[3],
            lambda: "2026-11-30T05:36:16Z",
        )
        == result
    )
    assert before == {
        p.relative_to(directory): p.read_bytes()
        for p in directory.rglob("*")
        if p.is_file()
    }


def test_no_socket(tmp_path):
    values = fixture(tmp_path)
    with patch.object(socket, "socket", side_effect=AssertionError("socket used")):
        assert run_fixture(values)["sha256"]


@pytest.mark.parametrize("delta", [-1, 1])
def test_inventory(tmp_path, delta):
    values = fixture(tmp_path)
    answer = values[1]["answers"][1]
    path = values[2] / (answer["sha256"] + ".json")
    body = path.read_bytes()
    path.write_bytes(body[:-1] if delta == -1 else body + b" ")
    refuse(values, "first_read_inventory")


def test_hash(tmp_path):
    values = fixture(tmp_path)
    answer = values[1]["answers"][1]
    path = values[2] / (answer["sha256"] + ".json")
    body = path.read_bytes()
    path.write_bytes(body.replace(b"invented", b"Invented", 1))
    refuse(values, "first_read_inventory")


@pytest.mark.parametrize(
    "change",
    [
        lambda p: p.update(extra=True),
        lambda p: p.update(count=p["count"] + 1),
        lambda p: p.update(error="invented error"),
        lambda p: p["data"][1].pop("qty"),
    ],
    ids=["top", "count", "error", "item"],
)
def test_shape(tmp_path, change):
    refuse(fixture(tmp_path, change), "first_read_shape")


def test_empty(tmp_path):
    refuse(fixture(tmp_path, lambda p: p.update(data=[], count=0)), "first_read_empty")


def test_cap(tmp_path):
    refuse(
        fixture(
            tmp_path,
            count_rows=3,
            config_change=lambda d: (
                d.update(record_cap=3),
                [
                    a.update(url=a["url"].replace("maxRecords=100000", "maxRecords=3"))
                    for a in d["answers"]
                ],
            ),
        ),
        "first_read_truncation",
    )


@pytest.mark.parametrize(
    "key,value",
    [("period", "2098"), ("flowCode", "M"), ("partnerCode", 999), ("cmdCode", "0101")],
)
def test_selector(tmp_path, key, value):
    refuse(
        fixture(tmp_path, lambda p: p["data"][0].update({key: value})),
        "first_read_selector",
    )


@pytest.mark.parametrize(
    "change",
    [
        dict(comtrade_policy=invented_policy()),
        dict(skip_reason=""),
        dict(url="https://invented.invalid"),
    ],
)
def test_state(tmp_path, change):
    values = list(fixture(tmp_path))
    values[0] = replace(values[0], **change)
    with patch.object(Path, "open", side_effect=AssertionError("read before state")):
        api = module()
        # Load before installing the read sentinel.
    config = api.load_first_read(values[4])
    with patch.object(Path, "open", side_effect=AssertionError("read before state")):
        with pytest.raises(ValueError, match=r"^first_read_not_pending$"):
            api.first_read_comtrade(
                values[0], config, values[2], values[3], lambda: STAMP
            )


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d["answers"][0].update(
            url=address("reporter", "2099").replace(
                "reporterCode=634&period=2099", "period=2099&reporterCode=634"
            )
        ),
        lambda d: d["answers"][0].update(
            url=address("reporter", "2099") + "&subscription-key=x"
        ),
        lambda d: d["answers"][0].update(period="2098"),
        lambda d: d["answers"][0].update(bytes=0),
        lambda d: d["answers"][0].update(sha256="a" * 63),
        lambda d: d["answers"].append(dict(d["answers"][0], name="duplicate")),
        lambda d: d.update(answers=[]),
        lambda d: d.update(host="comtradeapi.un.org.example"),
    ],
    ids=["order", "key", "period", "bytes", "hash", "duplicate", "empty", "host"],
)
def test_identity(tmp_path, change):
    values = fixture(tmp_path, config_change=change)
    refuse(values, "first_read_identity")


def test_missing(tmp_path):
    values = fixture(tmp_path)
    next(values[2].iterdir()).unlink()
    refuse(values, "first_read_missing")


def test_reuse_hash(tmp_path):
    values = fixture(tmp_path)
    run_fixture(values)
    directory = values[3] / values[0].key
    # Corrupt every hard-linked occurrence of one held body, preserving its size.
    digest = values[1]["answers"][0]["sha256"]
    body = next(directory.glob(f"????-??-??/{digest}.json"))
    body.write_bytes(body.read_bytes().replace(b"invented", b"Invented", 1))
    with pytest.raises(ValueError, match=r"^cache_integrity$"):
        run_fixture(values)


def test_committed_file():
    api = module()
    config = api.load_first_read(CONFIG)
    entry = next(row for row in load_registry() if row.key == "un_comtrade")
    assert isinstance(entry.comtrade_policy, UnconfirmedPolicy)
    assert len(config.answers) == 12
    assert [a.bytes for a in config.answers] == [
        3391317,
        3269372,
        3408043,
        3510303,
        3393089,
        4023021,
        16_066_423,
        16_240_534,
        16_897_657,
        17_213_138,
        18_677_327,
        17_931_723,
    ]
    assert sum(a.bytes for a in config.answers) == 124_021_947
    for answer in config.answers:
        assert answer.url == address(answer.role, answer.period)
        assert "subscription-key" not in answer.url


def test_partial_reuse(tmp_path):
    values = fixture(tmp_path)
    original = run_fixture(values)
    directory = values[3] / values[0].key
    missing = values[1]["answers"][1]["sha256"]
    for path in list(directory.rglob("*")):
        if not path.is_file():
            continue
        body = path.read_bytes()
        try:
            value = json.loads(body)
        except ValueError:
            value = None
        if path.stem == missing or (
            isinstance(value, dict) and value.get("sha256") == missing
        ):
            path.unlink()
    kept = {p: p.read_bytes() for p in directory.rglob("*") if p.is_file()}
    assert run_fixture(values) == original
    assert all(p.read_bytes() == body for p, body in kept.items())


@pytest.mark.parametrize(
    "key,value", [("fetch_host", "other.invalid"), ("bytes", 1), ("sha256", "b" * 64)]
)
def test_reuse_receipt(tmp_path, key, value):
    values = fixture(tmp_path)
    run_fixture(values)
    directory = values[3] / values[0].key
    receipt = next(
        p
        for p in directory.glob("*.meta.json")
        if json.loads(p.read_bytes())["fetch_url"] == values[1]["answers"][0]["url"]
    )
    data = json.loads(receipt.read_bytes())
    data[key] = value
    receipt.write_text(json.dumps(data))
    with pytest.raises(ValueError, match=r"^first_read_receipt$"):
        run_fixture(values)


@pytest.mark.parametrize(
    "change",
    [
        lambda d: d.update(unknown=True),
        lambda d: d.pop("host"),
        lambda d: d["answers"][0].update(unknown=True),
    ],
    ids=["extra", "missing", "answer-extra"],
)
def test_closed_loader(tmp_path, change):
    values = fixture(tmp_path, config_change=change)
    refuse(values, "first_read_identity")


@pytest.mark.parametrize("key,value", [("reporterCode", 999), ("flowCode", "X")])
def test_reporter_selector(tmp_path, key, value):
    values = fixture(tmp_path)
    answer = values[1]["answers"][0]
    path = values[2] / (answer["sha256"] + ".json")
    payload = json.loads(path.read_bytes())
    payload["data"][0][key] = value
    body = json.dumps(payload).encode()
    path.unlink()
    answer.update(bytes=len(body), sha256=sha256(body).hexdigest())
    (values[2] / (answer["sha256"] + ".json")).write_bytes(body)
    values[4].write_text(yaml.safe_dump(values[1]))
    refuse(values, "first_read_selector")


@pytest.mark.parametrize(
    "change",
    [
        lambda p: p.update(data={}),
        lambda p: p.update(count=True),
        lambda p: p["data"].__setitem__(0, None),
    ],
    ids=["data-object", "boolean-count", "item-null"],
)
def test_other_shape(tmp_path, change):
    refuse(fixture(tmp_path, change), "first_read_shape")


def test_invalid_json(tmp_path):
    values = fixture(tmp_path)
    answer = values[1]["answers"][1]
    old = values[2] / (answer["sha256"] + ".json")
    old.unlink()
    body = b"[]"
    answer.update(bytes=len(body), sha256=sha256(body).hexdigest())
    (values[2] / (answer["sha256"] + ".json")).write_bytes(body)
    values[4].write_text(yaml.safe_dump(values[1]))
    refuse(values, "first_read_shape")


def test_helper_layout(tmp_path):
    from eii_custodian.publicdata.fetch.receipts import commit_pair

    values = fixture(tmp_path)
    run_fixture(values)
    directory = values[3] / values[0].key
    expected = tmp_path / "ordinary-helper-layout"
    for receipt in directory.glob("*.meta.json"):
        side = json.loads(receipt.read_bytes())
        digest = receipt.name.removesuffix(".meta.json")
        body = (directory / f"{digest}.json").read_bytes()
        commit_pair(expected, digest, "json", body, side)
    assert {p.relative_to(directory) for p in directory.rglob("*")} == {
        p.relative_to(expected) for p in expected.rglob("*")
    }


def test_write_refusal_cleans_attempt(tmp_path):
    values = fixture(tmp_path)
    api = module()
    original = api.commit_pair
    calls = []

    def fail_second(*args, **kwargs):
        calls.append(True)
        if len(calls) == 2:
            raise OSError("invented write failure")
        return original(*args, **kwargs)

    with patch.object(api, "commit_pair", fail_second):
        refuse(values, "first_read_receipt")


@given(
    st.lists(
        st.one_of(
            st.none(),
            st.booleans(),
            st.integers(),
            st.floats(allow_nan=False, allow_infinity=False),
            st.text(),
        ),
        max_size=40,
    )
)
def test_profile_conservation(values):
    profile = module()._profile(values)
    assert sum(
        profile[key] for key in ("nulls", "integers", "numbers", "texts", "booleans")
    ) == len(values)
    assert profile == module()._profile(list(reversed(values)))
    assert len(profile["top"]) + profile["remaining_distinct"] == profile["distinct"]
    assert sum(count for _, count in profile["top"]) <= len(values) - profile["nulls"]


def _reason(call, expected):
    try:
        call()
    except Exception as error:
        assert isinstance(error, ValueError), "closed refusal type"
        assert str(error) == expected, "closed refusal reason"
    else:
        pytest.fail("closed refusal required: " + expected)


def test_loader_read_error(tmp_path):
    _reason(
        lambda: module().load_first_read(tmp_path / "absent.yaml"),
        "first_read_identity",
    )


def test_inventory_read_error(tmp_path):
    values = fixture(tmp_path)
    api = module()
    config = api.load_first_read(values[4])
    with patch.object(Path, "open", side_effect=OSError("invented read error")):
        _reason(
            lambda: api.measure_answer(
                values[2] / (config.answers[0].sha256 + ".json"), config.answers[0]
            ),
            "first_read_inventory",
        )


def test_json_decode_error(tmp_path):
    values = fixture(tmp_path)
    answer = values[1]["answers"][1]
    body = b"{"
    answer.update(bytes=len(body), sha256=sha256(body).hexdigest())
    (values[2] / (answer["sha256"] + ".json")).write_bytes(body)
    values[4].write_text(yaml.safe_dump(values[1]))
    _reason(lambda: run_fixture(values), "first_read_shape")


def test_receipt_object_required(tmp_path):
    values = fixture(tmp_path)
    run_fixture(values)
    receipt = next((values[3] / values[0].key).glob("*.meta.json"))
    receipt.write_text("[]")
    _reason(lambda: run_fixture(values), "first_read_receipt")


def test_receipt_hash_required(tmp_path):
    values = fixture(tmp_path)
    run_fixture(values)
    receipt = next(
        p
        for p in (values[3] / values[0].key).glob("*.meta.json")
        if json.loads(p.read_bytes())["fetch_url"] == values[1]["answers"][0]["url"]
    )
    side = json.loads(receipt.read_bytes())
    side["title_en"] = "changed invented title"
    receipt.write_text(json.dumps(side))
    _reason(lambda: run_fixture(values), "first_read_receipt")


def test_receipt_time_required(tmp_path):
    values = fixture(tmp_path)
    run_fixture(values)
    directory = values[3] / values[0].key
    receipt = next(
        p
        for p in directory.glob("*.meta.json")
        if json.loads(p.read_bytes())["fetch_url"] == values[1]["answers"][0]["url"]
    )
    side = json.loads(receipt.read_bytes())
    side["retrieved_utc"] = None
    encoded = (json.dumps(side, sort_keys=True, ensure_ascii=True) + "\n").encode()
    digest = sha256(encoded).hexdigest()
    body = receipt.with_name(
        receipt.name.removesuffix(".meta.json") + ".json"
    ).read_bytes()
    receipt.unlink()
    (directory / (digest + ".meta.json")).write_bytes(encoded)
    (directory / (digest + ".json")).write_bytes(body)
    _reason(lambda: run_fixture(values), "first_read_receipt")


def test_record_hash_required(tmp_path):
    values = fixture(tmp_path)
    run_fixture(values)
    directory = values[3] / values[0].key
    receipt = next(
        p
        for p in directory.glob("*.meta.json")
        if json.loads(p.read_bytes())["source_modified"] == "first-read"
    )
    body = receipt.with_name(receipt.name.removesuffix(".meta.json") + ".json")
    body.write_bytes(body.read_bytes() + b" ")
    _reason(lambda: run_fixture(values), "first_read_receipt")


def test_publisher_year_text_is_admitted(tmp_path):
    test_full(tmp_path)


def test_integer_year_is_refused(tmp_path):
    refuse(
        fixture(tmp_path, lambda p: p["data"][0].update(period=2099)),
        "first_read_selector",
    )
