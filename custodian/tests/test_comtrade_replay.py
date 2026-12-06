"""Invented attested folders only; no acquisition or held response reads."""

from __future__ import annotations

import ast
import builtins
import importlib
import importlib.util
import inspect
import json
from collections.abc import Callable
from dataclasses import FrozenInstanceError
from hashlib import sha256
from pathlib import Path
from typing import Any
from unittest.mock import patch
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import pytest
from custodian.tests.fixtures.comtrade.invented import (
    CHAPTER,
    FLOW_IN,
    HOST,
    PARTNER,
    YEAR,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.comtrade import policy

RUN = "2099-01-02T03-04-05.123456Z-abcdefabcdefabcd"
ITEM_KEYS = """aggrLevel altQty altQtyUnitAbbr altQtyUnitCode cifvalue classificationCode
classificationSearchCode cmdCode cmdDesc customsCode customsDesc flowCode flowDesc fobvalue
freqCode grossWgt isAggregate isAltQtyEstimated isGrossWgtEstimated isLeaf isNetWgtEstimated
isOriginalClassification isQtyEstimated isReported legacyEstimationFlag mosCode motCode motDesc
netWgt partner2Code partner2Desc partner2ISO partnerCode partnerDesc partnerISO period primaryValue
qty qtyUnitAbbr qtyUnitCode refMonth refPeriodId refYear reporterCode reporterDesc reporterISO typeCode""".split()


def reader() -> Any:
    name = "eii_custodian.publicdata.comtrade.replay"
    assert importlib.util.find_spec(name) is not None, (
        "offline replay reader does not exist"
    )
    return importlib.import_module(name)


def encoded(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":")).encode()


def skeleton(role: str, year: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """Independent attestation skeleton; quantities are invented records per call."""
    item = dict.fromkeys(ITEM_KEYS)
    for key in (
        "motCode",
        "partnerCode",
        "partner2Code",
        "refMonth",
        "refPeriodId",
        "refYear",
        "reporterCode",
    ):
        item[key] = 1
    item["primaryValue"] = 1.25
    objects = {
        "count": {"count": 4, "data": item, "elapsedTime": "invented", "error": ""},
        "data": {
            "count": 4,
            "data": [dict(item) for _ in range(4)],
            "elapsedTime": "invented",
            "error": "",
        },
    }
    receipts: dict[str, Any] = {}
    for sequence, kind in enumerate(("count", "data")):
        query = dict(
            reporterCode="ZZB",
            period=year,
            cmdCode=CHAPTER,
            flowCode=FLOW_IN,
            partnerCode=PARTNER,
        )
        query.update(
            {"countOnly": "true"}
            if kind == "count"
            else {"maxRecords": "7", "includeDesc": "false"}
        )
        receipt = dict(
            bytes=len(encoded(objects[kind])),
            classification="HS",
            count_field=4,
            data_items=None if kind == "count" else 4,
            error_field_present=True,
            host=HOST,
            json_top_keys=["count", "data", "elapsedTime", "error"],
            key_sent="absent",
            key_slot="primary",
            marker_headers={},
            method="GET",
            name="invented-" + kind,
            outcome="staged",
            period=year,
            request_kind=kind,
            requested_cap_records=7,
            response_header_names=[],
            role=role,
            run_id="invented-run",
            sequence=sequence,
            sha256=sha256(encoded(objects[kind])).hexdigest(),
            source="un_comtrade",
            status=200,
            t_completed="invented-completion-" + kind,
            t_first_byte="invented-first-" + kind,
            t_request_start="invented-start-" + kind,
            url=f"https://{HOST}/data/v1/get/C/A/HS?{urlencode(query)}",
            user_agent="invented-agent",
        )
        if kind == "count":
            receipt.update(count_fields=1, single_integer_count=True)
        else:
            receipt["item_keys"] = ITEM_KEYS
        receipts[kind] = receipt
    return receipts, objects


def write_pair(
    folder: Path,
    role: str,
    year: str,
    receipts: dict[str, Any],
    objects: dict[str, Any],
) -> None:
    for kind in ("count", "data"):
        body = encoded(objects[kind])
        digest = sha256(body).hexdigest()
        receipts[kind]["sha256"] = digest
        receipts[kind]["bytes"] = len(body)
        (folder / "objects" / (digest + ".json")).write_bytes(body)
    pair = dict(
        receipts["data"],
        count_first=receipts["count"]["sequence"] < receipts["data"]["sequence"],
        count_receipt=receipts["count"],
        data_receipt=receipts["data"],
    )
    for kind, receipt in (*receipts.items(), ("pair", pair)):
        (folder / "receipts" / f"{role}_{year}.{kind}.json").write_bytes(
            encoded(receipt)
        )


def fixture(
    tmp_path: Path,
    *,
    roles: tuple[str, ...] = ("reporter",),
    years: tuple[str, ...] = (YEAR,),
) -> Path:
    folder = tmp_path / RUN
    (folder / "receipts").mkdir(parents=True)
    (folder / "objects").mkdir()
    for role in roles:
        for year in years:
            write_pair(folder, role, year, *skeleton(role, year))
    return folder


def test_T1_control_full_lineage(tmp_path: Path) -> None:
    folder = fixture(tmp_path, roles=("reporter", "mirror"), years=(YEAR, "2098"))
    result = reader().replay_run_folder(folder, tier_limit=9)
    assert [(p.role, p.year, p.outcome) for p in result.pairs] == [
        (role, year, "consistent_below_cap")
        for role in ("mirror", "reporter")
        for year in ("2098", YEAR)
    ]
    assert dict(result.outcome_counts) == {"consistent_below_cap": 4}
    for pair in result.pairs:
        assert pair.run_folder == RUN
        assert pair.statement == "read offline, no request"
        assert len(pair.receipts) == 3
        for lineage in pair.receipts:
            path = folder / "receipts" / f"{pair.role}_{pair.year}.{lineage.kind}.json"
            receipt = json.loads(path.read_bytes())
            assert lineage.receipt_sha256 == sha256(path.read_bytes()).hexdigest()
            assert lineage.object_sha256 == receipt["sha256"]
            for key in ("run_id", "host", "t_request_start", "t_completed"):
                assert getattr(lineage, key) == receipt[key]
    unknown = reader().replay_run_folder(folder, tier_limit=None)
    assert [p.outcome for p in unknown.pairs] == ["cap_unknown"] * 4
    assert dict(unknown.outcome_counts) == {"cap_unknown": 4}


# Remaining tests are behaviour tests, except source-boundary guards G1--G3,
# which are coverage-only invariants and are also exercised with planted violations.


def pair_case(
    tmp_path: Path, change: Callable[[dict[str, Any], dict[str, Any]], None]
) -> Path:
    folder = tmp_path / RUN
    (folder / "receipts").mkdir(parents=True)
    (folder / "objects").mkdir()
    receipts, objects = skeleton("reporter", YEAR)
    change(receipts, objects)
    write_pair(folder, "reporter", YEAR, receipts, objects)
    return folder


def replace_query(receipt: dict[str, Any], key: str, value: str) -> None:
    parts = urlsplit(receipt["url"])
    query = dict(parse_qsl(parts.query))
    query[key] = value
    receipt["url"] = urlunsplit(parts._replace(query=urlencode(query)))


def outcome_case(case: str, receipts: dict[str, Any], objects: dict[str, Any]) -> None:
    if case == "count_missing":
        objects["count"]["count"] = None
    elif case == "selector_mismatch":
        replace_query(receipts["data"], "cmdCode", CHAPTER + "-other")
    elif case == "vintage_run":
        receipts["data"]["run_id"] = "other-invented-run"
    elif case == "vintage_order":
        receipts["count"]["sequence"] = 2
    elif case == "count_at_cap":
        objects["count"]["count"] = receipts["count"]["count_field"] = 7
    elif case == "data_capped":
        objects["data"]["data"] *= 2
        objects["data"]["data"].pop()
        receipts["data"]["data_items"] = 7
    elif case == "record_count_mismatch":
        objects["data"]["data"].pop()
        receipts["data"]["data_items"] = 3


@pytest.mark.parametrize(
    "case,expected",
    [
        ("cap_unknown", "cap_unknown"),
        ("count_missing", "count_missing"),
        ("selector_mismatch", "selector_mismatch"),
        ("vintage_run", "vintage_mismatch"),
        ("vintage_order", "vintage_mismatch"),
        ("count_at_cap", "count_at_cap"),
        ("data_capped", "data_capped"),
        ("record_count_mismatch", "record_count_mismatch"),
        ("control", "consistent_below_cap"),
    ],
)
def test_0149_outcomes(tmp_path: Path, case: str, expected: str) -> None:
    folder = pair_case(tmp_path, lambda r, o: outcome_case(case, r, o))
    result = reader().replay_run_folder(
        folder, tier_limit=None if case == "cap_unknown" else 9
    )
    assert result.pairs[0].outcome == expected
    assert dict(result.outcome_counts) == {expected: 1}


def refusal(folder: Path, expected: str) -> None:
    """Assert the specific closed reason, including against accidental raw errors."""
    error: Exception | None = None
    try:
        reader().replay_run_folder(folder, tier_limit=9)
    except Exception as caught:
        error = caught
    assert isinstance(error, reader().ReplayRefused), (
        f"expected {expected}, got {error!r}"
    )
    assert error.code == expected


@pytest.mark.parametrize("kind", ("count", "data", "pair"))
def test_refused_recorded_never_checked(tmp_path: Path, kind: str) -> None:
    def change(receipts: dict[str, Any], objects: dict[str, Any]) -> None:
        if kind != "pair":
            receipts[kind]["outcome"] = "invented-refused"

    folder = pair_case(tmp_path, change)
    if kind == "pair":
        rewrite_receipt(folder, "pair", lambda r: r.update(outcome="invented-refused"))
    with patch.object(
        reader(), "selection_completeness", wraps=reader().selection_completeness
    ) as checked:
        result = reader().replay_run_folder(folder, tier_limit=9)
    assert checked.call_count == 0, "refused pair checked"
    assert result.pairs[0].outcome == "refused_recorded"
    assert dict(result.outcome_counts) == {"refused_recorded": 1}
    assert dict(result.pairs[0].recorded_outcomes)[kind] == "invented-refused"
    assert len(result.pairs[0].receipts) == 3


def rewrite_receipt(
    folder: Path, kind: str, change: Callable[[dict[str, Any]], None]
) -> None:
    path = folder / "receipts" / f"reporter_{YEAR}.{kind}.json"
    receipt = json.loads(path.read_bytes())
    change(receipt)
    path.write_bytes(encoded(receipt))


def tree_snapshot(folder: Path) -> dict[str, tuple[bytes | None, int]]:
    return {
        str(p.relative_to(folder)): (
            p.read_bytes() if p.is_file() else None,
            p.stat().st_mtime_ns,
        )
        for p in (folder, *folder.rglob("*"))
    }


def test_read_only_and_frozen(tmp_path: Path) -> None:
    folder = fixture(tmp_path)
    before = tree_snapshot(folder)
    path_open, builtin_open = Path.open, builtins.open
    modes = []

    def checked_path(path: Path, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        modes.append(mode)
        assert mode == "rb", "reader opened a file other than binary read"
        return path_open(path, mode, *args, **kwargs)

    def checked_builtin(file: Any, mode: str = "r", *args: Any, **kwargs: Any) -> Any:
        modes.append(mode)
        assert mode == "rb", "reader opened a file other than binary read"
        return builtin_open(file, mode, *args, **kwargs)

    module = reader()
    with (
        patch.object(Path, "open", checked_path),
        patch.object(builtins, "open", checked_builtin),
    ):
        result = module.replay_run_folder(folder, tier_limit=9)
    assert modes and set(modes) == {"rb"}
    assert tree_snapshot(folder) == before
    with pytest.raises(FrozenInstanceError):
        result.pairs[0].outcome = "other"


def test_G1_import_boundary() -> None:
    tree = ast.parse(Path(reader().__file__).read_bytes())
    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported.extend(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            imported.append(node.module or "")
    assert set(imported) <= {
        "__future__",
        "json",
        "re",
        "collections",
        "dataclasses",
        "hashlib",
        "pathlib",
        "typing",
        "urllib.parse",
        "eii_custodian.publicdata.comtrade.policy",
    }


def test_G2_no_production_importer() -> None:
    root = Path(__file__).resolve().parents[2]
    violations = []
    for directory in ("custodian/src", "core/src", "product/src", "scripts"):
        for path in (root / directory).rglob("*.py"):
            for node in ast.walk(ast.parse(path.read_bytes())):
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [
                        node.module or "",
                        *(
                            (node.module or "") + "." + alias.name
                            for alias in node.names
                        ),
                    ]
                else:
                    continue
                if any(
                    name.endswith("comtrade.replay") or ".comtrade.replay." in name
                    for name in names
                ):
                    violations.append(str(path.relative_to(root)))
    assert violations == []


def test_G3_policy_unchanged(tmp_path: Path) -> None:
    import yaml

    root = Path(__file__).resolve().parents[2]
    path = root / "custodian/publicdata/sources.yaml"
    before = path.read_bytes()
    document = yaml.safe_load(before)
    # Registry shape is read independently; no network or fetch is invoked.
    rows = document["sources"] if isinstance(document, dict) else document
    row = next(
        row for row in rows if row.get("key", row.get("source_id")) == "un_comtrade"
    )
    assert isinstance(
        policy.parse_policy(row["comtrade_policy"]), policy.UnconfirmedPolicy
    )
    reader().replay_run_folder(fixture(tmp_path), tier_limit=None)
    assert path.read_bytes() == before


def test_G4_required_tier() -> None:
    parameter = inspect.signature(reader().replay_run_folder).parameters["tier_limit"]
    assert parameter.default is inspect.Parameter.empty
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY


@pytest.mark.parametrize(
    "key", ("second_partner", "customs", "transport_mode", "aggregation", "breakdown")
)
def test_mapping_does_not_infer(tmp_path: Path, key: str) -> None:
    folder = fixture(tmp_path)
    original = reader().selection_completeness
    with patch.object(reader(), "selection_completeness", wraps=original) as checked:
        reader().replay_run_folder(folder, tier_limit=9)
    arguments = checked.call_args.kwargs
    assert key not in arguments["count_selectors"]
    assert key not in arguments["data_selectors"]
    assert arguments["count_marker"] is None and arguments["data_marker"] is None
    assert arguments["count_selectors"] == dict(
        type="C",
        frequency="A",
        classification="HS",
        reporter="ZZB",
        period=YEAR,
        commodity=CHAPTER,
        flow=FLOW_IN,
        partner=PARTNER,
    )


@pytest.mark.parametrize(
    "headers,other,expected",
    [
        ({}, {}, "consistent_below_cap"),
        (
            {"z": "invented", "a": "marker"},
            {"a": "marker", "z": "invented"},
            "consistent_below_cap",
        ),
        ({"a": "marker"}, {"a": "different"}, "vintage_mismatch"),
        ({}, {"a": "marker"}, "vintage_mismatch"),
    ],
)
def test_marker_mapping(
    tmp_path: Path, headers: dict[str, str], other: dict[str, str], expected: str
) -> None:
    def change(r: dict[str, Any], o: dict[str, Any]) -> None:
        r["count"]["marker_headers"] = headers
        r["data"]["marker_headers"] = other

    folder = pair_case(tmp_path, change)
    # Preserve deliberately different key orders on disk, rather than letting
    # the general canonical fixture writer erase the marker-sort control.
    path = folder / "receipts" / f"reporter_{YEAR}.count.json"
    count_receipt = json.loads(path.read_bytes())
    count_receipt["marker_headers"] = headers
    path.write_bytes(json.dumps(count_receipt, sort_keys=False).encode())
    original = reader().selection_completeness
    with patch.object(reader(), "selection_completeness", wraps=original) as checked:
        result = reader().replay_run_folder(folder, tier_limit=9)
    assert result.pairs[0].outcome == expected
    assert checked.call_args.kwargs["count_marker"] == (
        encoded(headers).decode() if headers else None
    )


def test_count_ambiguous_refuses_structure(tmp_path: Path) -> None:
    folder = pair_case(tmp_path, lambda r, o: o["count"].update(COUNT=4))
    with patch.object(
        reader(),
        "selection_completeness",
        side_effect=AssertionError("ambiguous count checked"),
    ):
        refusal(folder, "object_keys")


@pytest.mark.parametrize(
    "case,code",
    [
        ("folder_name", "folder_name"),
        ("symlink", "symlink"),
        ("root_symlink", "symlink"),
        ("dir_symlink", "symlink"),
        ("extra_entry", "folder_entries"),
        ("receipt_name", "receipt_name"),
        ("object_name", "object_name"),
        ("receipt_set", "receipt_set"),
        ("orphan_object", "orphan_object"),
        ("missing_object", "missing_object"),
        ("object_hash", "object_hash"),
        ("receipt_keys", "receipt_keys"),
        ("receipt_type", "receipt_type"),
        ("receipt_list_type", "receipt_type"),
        ("receipt_code", "receipt_code"),
        ("request_kind", "receipt_code"),
        ("receipt_role", "receipt_identity"),
        ("receipt_period", "receipt_identity"),
        ("object_keys", "object_keys"),
        ("json_top_keys", "object_keys"),
        ("data_shape", "data_shape"),
        ("data_row", "data_shape"),
        ("data_keys", "data_shape"),
        ("count_shape", "data_shape"),
        ("nested_receipt", "nested_receipt"),
        ("url_scheme", "url_shape"),
        ("url_path", "url_shape"),
        ("url_query", "url_query"),
        ("url_duplicate", "url_query"),
        ("count_max", "url_query"),
        ("data_count_only", "url_query"),
        ("request_cap", "request_cap"),
        ("count_field", "count_field"),
        ("data_items", "data_items"),
        ("count_first", "count_first"),
        ("json_duplicate", "json_duplicate"),
        ("json_constant", "json_constant"),
        ("json_invalid", "json_invalid"),
        ("json_mapping", "json_invalid"),
    ],
)
def test_structure_refusal(tmp_path: Path, case: str, code: str) -> None:
    r, o = skeleton("reporter", YEAR)
    receipt_changes = {
        "receipt_keys": lambda x: x.update(unexpected=None),
        "receipt_type": lambda x: x.update(status=True),
        "receipt_list_type": lambda x: x.update(response_header_names=[False]),
        "receipt_code": lambda x: x.update(method="POST"),
        "request_kind": lambda x: x.update(request_kind="other"),
        "receipt_role": lambda x: x.update(role="mirror"),
        "receipt_period": lambda x: x.update(period="2097"),
        "json_top_keys": lambda x: x.update(json_top_keys=["count"]),
        "url_scheme": lambda x: x.update(url=x["url"].replace("https:", "http:")),
        "url_path": lambda x: x.update(url=x["url"].replace("/get/C/", "/get/CC/")),
        "url_query": lambda x: replace_query(x, "second_partner", "invented"),
        "url_duplicate": lambda x: x.update(url=x["url"] + "&cmdCode=other"),
        "count_max": lambda x: replace_query(x, "maxRecords", "7"),
        "request_cap": lambda x: x.update(requested_cap_records=8),
        "count_field": lambda x: x.update(count_field=5),
    }
    if case in receipt_changes:
        receipt_changes[case](r["count"])
        if case == "request_cap":
            r["count"]["requested_cap_records"] = 7
            r["data"]["requested_cap_records"] = 8
    if case == "data_count_only":
        replace_query(r["data"], "countOnly", "true")
    if case == "object_keys":
        o["count"]["extra"] = None
    if case == "data_shape":
        o["data"]["data"] = {}
    if case == "data_row":
        o["data"]["data"][0] = None
    if case == "data_keys":
        o["data"]["data"][0]["extra"] = None
    if case == "count_shape":
        o["count"]["data"] = []
    if case == "data_items":
        r["data"]["data_items"] = 5
    folder = tmp_path / RUN
    (folder / "receipts").mkdir(parents=True)
    (folder / "objects").mkdir()
    write_pair(folder, "reporter", YEAR, r, o)
    count_path = folder / "receipts" / f"reporter_{YEAR}.count.json"
    object_path = folder / "objects" / (r["count"]["sha256"] + ".json")
    if case == "folder_name":
        folder = folder.rename(tmp_path / "invalid")
    elif case in ("symlink", "dir_symlink", "root_symlink"):
        target = (
            count_path
            if case == "symlink"
            else folder / "receipts"
            if case == "dir_symlink"
            else folder
        )
        saved = target.rename(tmp_path / "CT0158-b2-link-target")
        target.symlink_to(saved, target_is_directory=case != "symlink")
    elif case == "extra_entry":
        (folder / "unexpected").mkdir()
    elif case == "receipt_name":
        count_path.rename(count_path.with_name("unknown.json"))
    elif case == "object_name":
        object_path.rename(object_path.with_name("invalid.json"))
    elif case == "receipt_set":
        (folder / "receipts" / f"reporter_{YEAR}.pair.json").unlink()
    elif case == "orphan_object":
        body = b"{}"
        (folder / "objects" / (sha256(body).hexdigest() + ".json")).write_bytes(body)
    elif case == "missing_object":
        object_path.unlink()
    elif case == "object_hash":
        object_path.write_bytes(b"{}")
    elif case == "nested_receipt":
        rewrite_receipt(
            folder, "pair", lambda x: x["count_receipt"].update(name="other")
        )
    elif case == "count_first":
        rewrite_receipt(folder, "pair", lambda x: x.update(count_first=False))
    elif case == "json_duplicate":
        count_path.write_bytes(count_path.read_bytes()[:-1] + b',"status":200}')
    elif case == "json_constant":
        count_path.write_bytes(
            count_path.read_bytes().replace(b'"status":200', b'"status":NaN')
        )
    elif case == "json_invalid":
        count_path.write_bytes(b"{")
    elif case == "json_mapping":
        count_path.write_bytes(b"[]")
    refusal(folder, code)


@pytest.mark.parametrize(
    "field,allowed",
    [
        ("classification", "HS"),
        ("method", "GET"),
        ("source", "un_comtrade"),
        ("key_slot", "primary"),
        ("role", "reporter"),
    ],
)
def test_closed_words(tmp_path: Path, field: str, allowed: str) -> None:
    folder = pair_case(
        tmp_path, lambda r, o: r["count"].update({field: allowed + "-near-miss"})
    )
    refusal(folder, "receipt_code")


@given(
    st.sampled_from(("count", "data", "pair")),
    st.sampled_from(("status", "count_field", "sequence", "requested_cap_records")),
    st.one_of(st.booleans(), st.text(), st.none(), st.lists(st.integers())),
)
@settings(max_examples=32, deadline=None)
def test_wrong_integer_types_property(kind: str, key: str, value: object) -> None:
    """Exact integer receipt fields reject every generated noninteger JSON value."""
    r, _ = skeleton("reporter", YEAR)
    raw = r["count"] if kind == "count" else r["data"]
    if kind == "pair":
        raw = dict(
            raw, count_first=True, count_receipt=r["count"], data_receipt=r["data"]
        )
    raw = dict(raw, **{key: value})
    with pytest.raises(reader().ReplayRefused) as caught:
        reader()._receipt(raw, kind, "invented.json", "reporter", YEAR)
    assert caught.value.code == "receipt_type"


@pytest.mark.parametrize("operation", ("entries", "read"))
def test_io_refusal(tmp_path: Path, operation: str) -> None:
    folder = fixture(tmp_path)
    target = "iterdir" if operation == "entries" else "open"
    with patch.object(Path, target, side_effect=OSError("invented-value-never-echoed")):
        refusal(folder, "io")


@pytest.mark.parametrize("section", ("objects", "receipts"))
def test_nonregular_entry(tmp_path: Path, section: str) -> None:
    folder = fixture(tmp_path)
    name = "0" * 64 + ".json" if section == "objects" else f"reporter_{YEAR}.pair.json"
    path = folder / section / name
    if path.exists():
        path.unlink()
    path.mkdir()
    refusal(folder, "folder_entries")


def test_root_entry_type(tmp_path: Path) -> None:
    folder = fixture(tmp_path)
    for path in (folder / "receipts").iterdir():
        path.unlink()
    (folder / "receipts").rmdir()
    (folder / "receipts").write_bytes(b"invented")
    refusal(folder, "folder_entries")


@pytest.mark.parametrize(
    "body", (b"\xff", b'{"status":Infinity}', b'{"status":-Infinity}')
)
def test_json_invalid_bytes_constants(tmp_path: Path, body: bytes) -> None:
    folder = fixture(tmp_path)
    (folder / "receipts" / f"reporter_{YEAR}.count.json").write_bytes(body)
    refusal(folder, "json_invalid" if body == b"\xff" else "json_constant")


@pytest.mark.parametrize(
    "url",
    (
        "https://[invalid/data",
        "https://invented.example/data/v1/get/C/A/HS?bad",
        "https://invented.example/data/v1/get/C/A/HS?cmdCode=%FF",
    ),
)
def test_url_parse_refusal(tmp_path: Path, url: str) -> None:
    folder = pair_case(tmp_path, lambda r, o: r["count"].update(url=url))
    refusal(folder, "url_shape")


def test_exception_code_closed() -> None:
    with pytest.raises(ValueError, match=r"^unknown replay refusal code$"):
        reader().ReplayRefused("invented-unknown", "file: key")


def test_exact_decoded_selectors(tmp_path: Path) -> None:
    def change(r: dict[str, Any], o: dict[str, Any]) -> None:
        r["count"]["url"] = r["count"]["url"].replace("cmdCode=ch-a", "cmdCode=%63h-a")

    folder = pair_case(tmp_path, change)
    assert (
        reader().replay_run_folder(folder, tier_limit=9).pairs[0].outcome
        == "consistent_below_cap"
    )


def test_nested_exact_type(tmp_path: Path) -> None:
    folder = fixture(tmp_path)
    # Python considers True == 1: equality alone does not prove attested types.
    rewrite_receipt(
        folder, "pair", lambda r: r["count_receipt"].update(count_fields=True)
    )
    refusal(folder, "receipt_type")


def test_deep_json_unknown_receipt(tmp_path: Path) -> None:
    folder = fixture(tmp_path)
    # Large valid JSON with an unknown receipt shape uses the existing refusal.
    body = b'{"invented":' + b"[" * 10000 + b"0" + b"]" * 10000 + b"}"
    (folder / "receipts" / f"reporter_{YEAR}.count.json").write_bytes(body)
    refusal(folder, "receipt_keys")


@pytest.mark.parametrize(
    "port",
    (
        pytest.param(":443", id="numeric"),
        pytest.param(":0", id="zero"),
        pytest.param(":", id="bare-colon"),
        pytest.param(":invalid", id="non-numeric"),
        pytest.param(":65536", id="out-of-range"),
    ),
)
def test_url_port_refusal(tmp_path: Path, port: str) -> None:
    def change(r: dict[str, Any], o: dict[str, Any]) -> None:
        parts = urlsplit(r["count"]["url"])
        r["count"]["url"] = urlunsplit(parts._replace(netloc=parts.netloc + port))

    folder = pair_case(tmp_path, change)
    refusal(folder, "url_shape")


def test_url_port_refusal_on_data_receipt(tmp_path: Path) -> None:
    def change(r: dict[str, Any], o: dict[str, Any]) -> None:
        parts = urlsplit(r["data"]["url"])
        r["data"]["url"] = urlunsplit(parts._replace(netloc=parts.netloc + ":443"))

    folder = pair_case(tmp_path, change)
    refusal(folder, "url_shape")
