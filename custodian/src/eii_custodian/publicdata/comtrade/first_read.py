"""Offline inventory of reviewed held answers; never activates a source."""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

import yaml

from eii_custodian.publicdata.comtrade.policy import UnconfirmedPolicy
from eii_custodian.publicdata.fetch.receipts import commit_pair, sha256_hex, sidecar_for
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.fetch.terms_text import terms_text_sha256


@dataclass(frozen=True)
class Selectors:
    host: str
    path: str
    periods: tuple[str, ...]
    flows: tuple[tuple[str, str], ...]
    fixed_code: str
    cmd_selector: str
    record_cap: int
    top_keys: tuple[str, ...]
    totals: tuple[tuple[str, object], ...]
    evidence_url: str
    evidence_sha256: str


@dataclass(frozen=True)
class Answer:
    name: str
    role: str
    period: str
    url: str
    bytes: int
    sha256: str
    retrieved_utc: str
    selectors: Selectors


@dataclass(frozen=True)
class FirstRead:
    selectors: Selectors
    answers: tuple[Answer, ...]
    sha256: str


def _identity() -> None:
    raise ValueError("first_read_identity")


def _keys(value: object, names: set[str]) -> dict[str, Any]:
    if not isinstance(value, dict) or set(value) != names:
        _identity()
    return value  # type: ignore[return-value]


def load_first_read(path: Path) -> FirstRead:
    """Load a closed immutable configuration, without reading held answers."""
    try:
        body = path.read_bytes()
        value = _keys(
            yaml.safe_load(body),
            {
                "host",
                "path",
                "periods",
                "flows",
                "fixed_code",
                "cmd_selector",
                "record_cap",
                "top_keys",
                "totals",
                "evidence_url",
                "evidence_sha256",
                "answers",
            },
        )
        flows = _keys(value["flows"], {"reporter", "mirror"})
        totals = _keys(value["totals"], {"partner2Code", "customsCode", "motCode"})
        for key in (
            "host",
            "path",
            "fixed_code",
            "cmd_selector",
            "evidence_url",
            "evidence_sha256",
        ):
            if not isinstance(value[key], str):
                _identity()
        for key in ("periods", "top_keys"):
            if not isinstance(value[key], list) or not all(
                isinstance(v, str) for v in value[key]
            ):
                _identity()
        if type(value["record_cap"]) is not int or value["record_cap"] <= 0:
            _identity()
        if not all(isinstance(v, str) for v in flows.values()):
            _identity()
        selectors = Selectors(
            value["host"],
            value["path"],
            tuple(value["periods"]),
            tuple(flows.items()),
            value["fixed_code"],
            value["cmd_selector"],
            value["record_cap"],
            tuple(value["top_keys"]),
            tuple(totals.items()),
            value["evidence_url"],
            value["evidence_sha256"],
        )
        if not isinstance(value["answers"], list):
            _identity()
        answers = []
        for row in value["answers"]:
            row = _keys(
                row,
                {"name", "role", "period", "url", "bytes", "sha256", "retrieved_utc"},
            )
            if (
                any(not isinstance(row[key], str) for key in row if key != "bytes")
                or type(row["bytes"]) is not int
            ):
                _identity()
            answers.append(Answer(**row, selectors=selectors))
        return FirstRead(selectors, tuple(answers), sha256_hex(body))
    except (OSError, yaml.YAMLError, TypeError):
        raise ValueError("first_read_identity") from None


def canonical_address(selectors: Selectors, role: str, period: str) -> str:
    """Build the closed ordered address; there is no credential parameter."""
    parameters = [
        ("reporterCode" if role == "reporter" else "partnerCode", selectors.fixed_code),
        ("period", period),
        ("flowCode", dict(selectors.flows)[role]),
        ("cmdCode", selectors.cmd_selector),
        ("maxRecords", str(selectors.record_cap)),
        ("includeDesc", "false"),
    ]
    return f"https://{selectors.host}{selectors.path}?{urlencode(parameters)}"


def _reviewed(entry: Entry, config: FirstRead) -> None:
    selectors = config.selectors
    if (
        entry.source_id != "un_comtrade"
        or entry.key != "un_comtrade"
        or entry.licence_basis != "provider_terms"
        or entry.decision_record != ""
        or entry.commit_allowed
        or selectors.host != "comtradeapi.un.org"
        or selectors.path != "/data/v1/get/C/A/HS"
        or not config.answers
    ):
        _identity()
    if len({a.name for a in config.answers}) != len(config.answers) or len(
        {(a.role, a.period) for a in config.answers}
    ) != len(config.answers):
        _identity()
    for answer in config.answers:
        if (
            answer.selectors != selectors
            or answer.role not in {"reporter", "mirror"}
            or re.fullmatch(r"[0-9]{4}", answer.period) is None
            or answer.period not in selectors.periods
            or type(answer.bytes) is not int
            or answer.bytes <= 0
            or re.fullmatch(r"[a-f0-9]{64}", answer.sha256) is None
            or re.fullmatch(
                r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
                answer.retrieved_utc,
            )
            is None
        ):
            _identity()
        if answer.url != canonical_address(selectors, answer.role, answer.period):
            _identity()


def _inventory(path: Path, expected: Answer, reason: str) -> bytes:
    try:
        with path.open("rb") as stream:
            body = stream.read(expected.bytes + 1)
    except OSError:
        raise ValueError(reason) from None
    if len(body) != expected.bytes or sha256_hex(body) != expected.sha256:
        raise ValueError(reason)
    return body


def _profile(values: list[Any]) -> dict[str, Any]:
    counts = Counter(_canonical(value) for value in values if value is not None)
    return {
        "nulls": sum(v is None for v in values),
        "integers": sum(type(v) is int for v in values),
        "numbers": sum(type(v) is float for v in values),
        "texts": sum(type(v) is str for v in values),
        "booleans": sum(type(v) is bool for v in values),
        "distinct": len(counts),
        "top": [
            [text, count]
            for text, count in sorted(
                counts.items(), key=lambda pair: (-pair[1], pair[0])
            )[:16]
        ],
        "remaining_distinct": max(0, len(counts) - 16),
    }


def _canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _shape(body: bytes, expected: Answer) -> dict[str, Any]:
    try:
        value = json.loads(body)
    except (ValueError, UnicodeError):
        raise ValueError("first_read_shape") from None
    if not isinstance(value, dict) or set(value) != set(expected.selectors.top_keys):
        raise ValueError("first_read_shape")
    data = value.get("data")
    count = value.get("count")
    if not isinstance(data, list) or type(count) is not int:
        raise ValueError("first_read_shape")
    if count != len(data):
        raise ValueError("first_read_shape")
    if value.get("error") not in (None, "", [], {}):
        raise ValueError("first_read_shape")
    if not data:
        raise ValueError("first_read_empty")
    if count >= expected.selectors.record_cap:
        raise ValueError("first_read_truncation")
    if any(not isinstance(row, dict) for row in data):
        raise ValueError("first_read_shape")
    if any(set(row) != set(data[0]) for row in data):
        raise ValueError("first_read_shape")
    return value


def _selectors(data: list[dict[str, Any]], expected: Answer) -> None:
    selectors = expected.selectors
    for row in data:
        if (
            type(row.get("period")) is not int
            or row["period"] != int(expected.period)
            or row.get("flowCode") != dict(selectors.flows)[expected.role]
            or (
                expected.role == "reporter"
                and row.get("reporterCode") != int(selectors.fixed_code)
            )
            or (
                expected.role == "mirror"
                and row.get("partnerCode") != int(selectors.fixed_code)
            )
            or not isinstance(row.get("cmdCode"), str)
            or re.fullmatch(r"TOTAL|[0-9]{2}", row["cmdCode"]) is None
        ):
            raise ValueError("first_read_selector")


def measure_answer(path: Path, expected: Answer) -> dict[str, Any]:
    """Freshly hash and measure a bounded held response, without side effects."""
    body = _inventory(path, expected, "first_read_inventory")
    value = _shape(body, expected)
    data = value["data"]
    _selectors(data, expected)
    totals = sum(
        all(
            type(row.get(key)) is type(v) and row[key] == v
            for key, v in expected.selectors.totals
        )
        for row in data
    )
    return {
        "name": expected.name,
        "role": expected.role,
        "period": expected.period,
        "bytes": len(body),
        "sha256": sha256_hex(body),
        "count": len(data),
        "top_keys": sorted(value),
        "item_keys": sorted(data[0]),
        "fields": {
            key: _profile([row[key] for row in data]) for key in sorted(data[0])
        },
        "classification_counts": dict(
            sorted(
                Counter(
                    _canonical(row.get("classificationCode")) for row in data
                ).items()
            )
        ),
        "totals_count": totals,
        "other_count": len(data) - totals,
    }


def _reuse(directory: Path, answer: Answer) -> tuple[Path, str] | None:
    for path in sorted(directory.glob("*.meta.json")):
        try:
            side = json.loads(path.read_bytes())
            if not isinstance(side, dict):
                raise ValueError
            if side.get("fetch_url") != answer.url:
                continue
            if (
                side.get("fetch_host") != answer.selectors.host
                or side.get("bytes") != answer.bytes
                or side.get("sha256") != answer.sha256
            ):
                raise ValueError
            if sha256_hex(path.read_bytes()) != path.name.removesuffix(".meta.json"):
                raise ValueError
            body = path.with_name(path.name.removesuffix(".meta.json") + ".json")
            retrieved = side["retrieved_utc"]
            if not isinstance(retrieved, str):
                raise ValueError
            _inventory(body, answer, "cache_integrity")
            return body, retrieved
        except (OSError, ValueError, KeyError) as exc:
            if isinstance(exc, ValueError) and str(exc) == "cache_integrity":
                raise
            raise ValueError("first_read_receipt") from None
    return None


def _side(entry: Entry, answer: Answer, record: dict[str, Any]) -> dict[str, object]:
    side = sidecar_for(
        entry,
        digest=answer.sha256,
        nbytes=answer.bytes,
        fetch_url=answer.url,
        fetch_host=answer.selectors.host,
        retrieved_utc=answer.retrieved_utc,
        publisher=entry.publisher,
        source_modified="",
        row_count=record["count"],
        terms_sha256=terms_text_sha256(entry.terms_words.encode()),
    )
    side.update(
        role=answer.role,
        period=answer.period,
        count=record["count"],
        evidence_url=answer.selectors.evidence_url,
        evidence_sha256=answer.selectors.evidence_sha256,
    )
    return side


def _keep(directory: Path, body: bytes, side: dict[str, object]) -> None:
    text = json.dumps(side, sort_keys=True, ensure_ascii=True) + "\n"
    commit_pair(directory, sha256_hex(text.encode()), "json", body, side)


def _previous_record(
    directory: Path, configuration: str, measured: list[dict[str, Any]]
) -> dict[str, Any] | None:
    for path in sorted(directory.glob("*.meta.json")):
        try:
            side = json.loads(path.read_bytes())
            if side.get("source_modified") != "first-read":
                continue
            body = path.with_name(
                path.name.removesuffix(".meta.json") + ".json"
            ).read_bytes()
            if len(body) != side["bytes"] or sha256_hex(body) != side["sha256"]:
                raise ValueError
            record: dict[str, Any] = json.loads(body)
            if (
                record.get("configuration_sha256") == configuration
                and record.get("answers") == measured
            ):
                return record
        except (OSError, ValueError, KeyError, AttributeError):
            raise ValueError("first_read_receipt") from None
    return None


def first_read_comtrade(
    entry: Entry, config: FirstRead, held: Path, cache: Path, clock: Callable[[], str]
) -> dict[str, Any]:
    """Measure the entire reviewed set before retaining any ordinary cache files."""
    if (
        not isinstance(entry.comtrade_policy, UnconfirmedPolicy)
        or entry.skip_reason != "metadata_unconfirmed"
        or entry.url != ""
    ):
        raise ValueError("first_read_not_pending")
    _reviewed(entry, config)
    directory = cache / entry.key
    measured = []
    pending = []
    for answer in config.answers:
        reused = _reuse(directory, answer)
        path = reused[0] if reused else held / f"{answer.sha256}.json"
        if not path.is_file():
            raise ValueError("first_read_missing")
        record = measure_answer(path, answer)
        record["retrieved_utc"] = reused[1] if reused else answer.retrieved_utc
        measured.append(record)
        if not reused:
            pending.append((answer, path, record))
    previous = _previous_record(directory, config.sha256, measured)
    record = (
        previous
        if previous is not None
        else {
            "answers": measured,
            "configuration_sha256": config.sha256,
            "measured_utc": clock(),
        }
    )
    body = (_canonical(record) + "\n").encode()
    digest = sha256_hex(body)
    initial = set(directory.rglob("*")) if directory.exists() else set()
    try:
        for answer, path, answer_record in pending:
            _keep(
                directory,
                _inventory(path, answer, "first_read_inventory"),
                _side(entry, answer, answer_record),
            )
        side = sidecar_for(
            entry,
            digest=digest,
            nbytes=len(body),
            fetch_url=config.selectors.evidence_url,
            fetch_host="uncomtrade.org",
            retrieved_utc=record["measured_utc"],
            publisher=entry.publisher,
            source_modified="first-read",
            row_count=None,
            terms_sha256="",
        )
        _keep(directory, body, side)
    except (OSError, ValueError):
        for path in sorted(
            set(directory.rglob("*")) - initial,
            key=lambda p: len(p.parts),
            reverse=True,
        ):
            if path.is_file():
                path.unlink()
            elif path.is_dir():
                path.rmdir()
        raise ValueError("first_read_receipt") from None
    return {"sha256": digest, "record": record}
