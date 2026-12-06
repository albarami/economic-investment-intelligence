"""Read one retained folder offline; never acquire, assemble or persist anything."""

from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
from typing import Any
from urllib.parse import parse_qsl, urlsplit

from eii_custodian.publicdata.comtrade.policy import selection_completeness

REFUSAL_CODES = frozenset(
    "folder_name symlink folder_entries receipt_name object_name receipt_set "
    "orphan_object missing_object object_hash receipt_keys receipt_type receipt_code "
    "receipt_identity object_keys data_shape nested_receipt url_shape url_query "
    "request_cap count_field data_items count_first json_duplicate json_constant "
    "json_invalid io".split()
)
_RUN = re.compile(
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}-[0-9]{2}-[0-9]{2}\.[0-9]{6}Z-[0-9a-f]{16}"
)
_RECEIPT = re.compile(r"(reporter|mirror)_([0-9]{4})\.(count|data|pair)\.json")
_OBJECT = re.compile(r"[0-9a-f]{64}\.json")
_TOP = {"count", "data", "elapsedTime", "error"}
_STRINGS = frozenset(
    "classification host key_sent key_slot method name outcome period request_kind role "
    "run_id sha256 source t_completed t_first_byte t_request_start url user_agent".split()
)
_INTS = frozenset("bytes count_field requested_cap_records sequence status".split())
_LISTS = frozenset(("json_top_keys", "response_header_names"))
_COMMON = (
    _STRINGS | _INTS | _LISTS | {"data_items", "error_field_present", "marker_headers"}
)
_CODES = {
    "classification": {"HS"},
    "method": {"GET"},
    "source": {"un_comtrade"},
    "key_slot": {"primary"},
    "role": {"reporter", "mirror"},
}
_QUERY = {
    "reporterCode": "reporter",
    "period": "period",
    "cmdCode": "commodity",
    "flowCode": "flow",
    "partnerCode": "partner",
}


class ReplayRefused(ValueError):
    """A closed structural refusal; detail contains file/key names, never values."""

    def __init__(self, code: str, detail: str) -> None:
        if code not in REFUSAL_CODES:
            raise ValueError("unknown replay refusal code")
        self.code = code
        self.detail = detail
        super().__init__(f"{code}: {detail}")


@dataclass(frozen=True)
class ReceiptLineage:
    kind: str
    receipt_sha256: str
    object_sha256: str
    run_id: str
    host: str
    t_request_start: str
    t_completed: str


@dataclass(frozen=True)
class PairResult:
    role: str
    year: str
    outcome: str
    recorded_outcomes: tuple[tuple[str, str], ...]
    receipts: tuple[ReceiptLineage, ...]
    run_folder: str
    statement: str = "read offline, no request"


@dataclass(frozen=True)
class ReplayResult:
    pairs: tuple[PairResult, ...]
    outcome_counts: tuple[tuple[str, int], ...]


def _require(valid: bool, code: str, file: str, key: str) -> None:
    if not valid:
        raise ReplayRefused(code, f"{file}: {key}")


def _entries(folder: Path) -> list[Path]:
    _require(not folder.is_symlink(), "symlink", folder.name, "path")
    try:
        entries = sorted(folder.iterdir())
    except OSError:
        raise ReplayRefused("io", f"{folder.name}: entries") from None
    for entry in entries:
        _require(not entry.is_symlink(), "symlink", entry.name, "path")
    return entries


def _read(path: Path) -> bytes:
    try:
        with path.open("rb") as stream:
            return stream.read()
    except OSError:
        raise ReplayRefused("io", f"{path.name}: bytes") from None


def _json(body: bytes, file: str) -> dict[str, Any]:
    def pairs(items: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in items:
            _require(key not in result, "json_duplicate", file, "keys")
            result[key] = value
        return result

    def constant(word: str) -> Any:
        raise ReplayRefused("json_constant", f"{file}: constant")

    try:
        parsed = json.loads(body, object_pairs_hook=pairs, parse_constant=constant)
    except (ValueError, UnicodeError) as exc:
        if isinstance(exc, ReplayRefused):
            raise
        raise ReplayRefused("json_invalid", f"{file}: json") from None
    _require(isinstance(parsed, dict), "json_invalid", file, "mapping")
    return dict(parsed)


def _receipt(raw: dict[str, Any], kind: str, file: str, role: str, year: str) -> None:
    extras = (
        {"count_fields", "single_integer_count"} if kind == "count" else {"item_keys"}
    )
    if kind == "pair":
        extras |= {"count_first", "count_receipt", "data_receipt"}
    _require(raw.keys() == _COMMON | extras, "receipt_keys", file, "keys")
    types: dict[str, type] = dict.fromkeys(_STRINGS, str)
    types.update(dict.fromkeys(_INTS, int))
    types.update(dict.fromkeys(_LISTS, list))
    types.update(
        data_items=type(None) if kind == "count" else int,
        error_field_present=bool,
        marker_headers=dict,
    )
    if kind == "count":
        types.update(count_fields=int, single_integer_count=bool)
    else:
        types["item_keys"] = list
    if kind == "pair":
        types.update(count_first=bool, count_receipt=dict, data_receipt=dict)
    for key, expected in types.items():
        _require(type(raw[key]) is expected, "receipt_type", file, key)
    for key in _LISTS | ({"item_keys"} if kind != "count" else set()):
        _require(all(type(item) is str for item in raw[key]), "receipt_type", file, key)
    for key, allowed in _CODES.items():
        _require(raw[key] in allowed, "receipt_code", file, key)
    _require(
        raw["request_kind"] == ("count" if kind == "count" else "data"),
        "receipt_code",
        file,
        "request_kind",
    )
    _require(
        raw["role"] == role and raw["period"] == year,
        "receipt_identity",
        file,
        "role/period",
    )

    if kind == "pair":
        _receipt(raw["count_receipt"], "count", file, role, year)
        _receipt(raw["data_receipt"], "data", file, role, year)


def _selectors(receipt: dict[str, Any], kind: str, file: str) -> dict[str, str]:
    try:
        url = urlsplit(receipt["url"])
        port = url.port
        query = parse_qsl(
            url.query,
            keep_blank_values=True,
            strict_parsing=True,
            encoding="utf-8",
            errors="strict",
        )
    except (ValueError, UnicodeError):
        raise ReplayRefused("url_shape", f"{file}: url") from None
    path = re.fullmatch(r"(?:/[^/?#]+)*/data/v1/get/([^/])/([^/])/([^/]{2})", url.path)
    _require(
        url.scheme == "https"
        and bool(url.netloc)
        and port is None
        and not url.netloc.endswith(":")
        and not url.fragment
        and url.username is None
        and url.password is None
        and path is not None,
        "url_shape",
        file,
        "url",
    )
    allowed = set(_QUERY) | (
        {"countOnly"} if kind == "count" else {"maxRecords", "includeDesc"}
    )
    names = [key for key, _ in query]
    _require(
        len(names) == len(set(names)) and set(names) <= allowed,
        "url_query",
        file,
        "query",
    )
    values = dict(query)
    if kind != "count":
        _require(
            values.get("maxRecords") == str(receipt["requested_cap_records"]),
            "request_cap",
            file,
            "maxRecords",
        )
    # Missing request selectors stay absent; never infer them from returned items.
    result = {_QUERY[key]: value for key, value in query if key in _QUERY}
    assert path is not None
    result.update(
        zip(("type", "frequency", "classification"), path.groups(), strict=True)
    )
    return result


def _object(
    receipt: dict[str, Any], body: bytes, kind: str, file: str
) -> dict[str, Any]:
    raw = _json(body, file)
    _require(
        raw.keys() == _TOP and set(receipt["json_top_keys"]) == raw.keys(),
        "object_keys",
        file,
        "keys",
    )
    data = raw["data"]
    if kind == "count":
        _require(type(data) is dict, "data_shape", file, "data")
    else:
        _require(
            isinstance(data, list) and all(isinstance(item, dict) for item in data),
            "data_shape",
            file,
            "data",
        )
        _require(
            all(item.keys() == data[0].keys() for item in data),
            "data_shape",
            file,
            "data.keys",
        )
        _require(receipt["data_items"] == len(data), "data_items", file, "data_items")
    # The count answer itself, including null/noninteger count, goes unchanged to 0149.
    if type(raw["count"]) is int:
        _require(
            receipt["count_field"] == raw["count"], "count_field", file, "count_field"
        )
    return raw


def _marker(receipt: dict[str, Any]) -> str | None:
    headers = receipt["marker_headers"]
    return (
        json.dumps(headers, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
        if headers
        else None
    )


def _pair(
    folder: Path,
    role: str,
    year: str,
    receipts: dict[str, dict[str, Any]],
    receipt_hashes: dict[str, str],
    objects: dict[str, bytes],
    tier_limit: int | None,
) -> PairResult:
    count, data, pair = (receipts[kind] for kind in ("count", "data", "pair"))
    file = f"{role}_{year}.pair.json"
    _require(
        pair["count_receipt"] == count and pair["data_receipt"] == data,
        "nested_receipt",
        file,
        "count_receipt/data_receipt",
    )
    _require(
        pair["count_first"] == (count["sequence"] < data["sequence"]),
        "count_first",
        file,
        "count_first",
    )
    parsed = {}
    selectors = {}
    for kind, receipt in receipts.items():
        name = f"{role}_{year}.{kind}.json"
        selectors[kind] = _selectors(receipt, kind, name)
        parsed[kind] = _object(receipt, objects[receipt["sha256"]], kind, name)
    outcomes = tuple(
        (kind, receipts[kind]["outcome"]) for kind in ("count", "data", "pair")
    )
    if any(word != "staged" for _, word in outcomes):
        outcome = "refused_recorded"
    else:
        outcome = selection_completeness(
            tier_limit=tier_limit,
            max_records=data["requested_cap_records"],
            count_answer=parsed["count"],
            count_selectors=selectors["count"],
            data_selectors=selectors["data"],
            count_run=count["run_id"],
            data_run=data["run_id"],
            count_marker=_marker(count),
            data_marker=_marker(data),
            count_first=pair["count_first"],
            data_record_count=len(parsed["data"]["data"]),
        )
    lineage = tuple(
        ReceiptLineage(
            kind,
            receipt_hashes[kind],
            receipts[kind]["sha256"],
            receipts[kind]["run_id"],
            receipts[kind]["host"],
            receipts[kind]["t_request_start"],
            receipts[kind]["t_completed"],
        )
        for kind in ("count", "data", "pair")
    )
    return PairResult(role, year, outcome, outcomes, lineage, folder.name)


def replay_run_folder(run_folder: Path, *, tier_limit: int | None) -> ReplayResult:
    """Validate one folder and pass each staged pair to the unchanged 0149 check."""
    _require(
        _RUN.fullmatch(run_folder.name) is not None,
        "folder_name",
        run_folder.name,
        "name",
    )
    entries = _entries(run_folder)
    _require(
        {entry.name for entry in entries} == {"receipts", "objects"}
        and all(entry.is_dir() for entry in entries),
        "folder_entries",
        run_folder.name,
        "entries",
    )
    objects: dict[str, bytes] = {}
    for path in _entries(run_folder / "objects"):
        _require(
            _OBJECT.fullmatch(path.name) is not None, "object_name", path.name, "name"
        )
        _require(path.is_file(), "folder_entries", path.name, "type")
        body = _read(path)
        _require(
            sha256(body).hexdigest() == path.stem, "object_hash", path.name, "sha256"
        )
        objects[path.stem] = body
    grouped: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
    hashes: dict[tuple[str, str], dict[str, str]] = {}
    referenced = set()
    for path in _entries(run_folder / "receipts"):
        match = _RECEIPT.fullmatch(path.name)
        _require(match is not None, "receipt_name", path.name, "name")
        _require(path.is_file(), "folder_entries", path.name, "type")
        assert match is not None
        role, year, kind = match.groups()
        body = _read(path)
        receipt = _json(body, path.name)
        _receipt(receipt, kind, path.name, role, year)
        digest = receipt["sha256"]
        _require(digest in objects, "missing_object", path.name, "sha256")
        referenced.add(digest)
        grouped.setdefault((role, year), {})[kind] = receipt
        hashes.setdefault((role, year), {})[kind] = sha256(body).hexdigest()
    _require(referenced == objects.keys(), "orphan_object", "objects", "references")
    pairs = []
    for (role, year), receipts in sorted(grouped.items()):
        _require(
            receipts.keys() == {"count", "data", "pair"},
            "receipt_set",
            "receipts",
            "kinds",
        )
        pairs.append(
            _pair(
                run_folder,
                role,
                year,
                receipts,
                hashes[(role, year)],
                objects,
                tier_limit,
            )
        )
    return ReplayResult(
        tuple(pairs), tuple(sorted(Counter(pair.outcome for pair in pairs).items()))
    )
