"""Loopback acceptance checker for six Public layers, release identity and FC."""

from __future__ import annotations

import argparse
import hashlib
import ipaddress
import json
import sys
import time
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urlparse

LAYER_KEYS = (
    "commercial_points",
    "landmarks",
    "public_places",
    "fdi_projects",
    "health_centres",
    "rail_plan",
)
METRICS = {
    "commercial_points": "poi_category",
    "landmarks": "landmark_name",
    "public_places": "place_listing",
    "fdi_projects": "fdi_company",
    "health_centres": "health_centre_name",
    "rail_plan": "rail_feature",
}
LAYER_CHECKS = (
    "http_200",
    "within_12s",
    "status_ok",
    "schema",
    "nonempty",
    "count",
    "sources",
    "withholding",
)
FC_BODY_LEN = 56
FC_SHA256 = "f05a1ea4ee0540474c9065d0fb1f1b407b776d8a1199b5913d3e32ec3ce634c2"
LIMIT_S = 12.0
# Bound a hung peer above the 12.5 s slow-layer fixture so within_12s can fail
# on elapsed time after a completed HTTP 200, as the proof mode requires.
REQUEST_TIMEOUT_S = 20.0
IDENTITY_LEN = 64
HEX = frozenset("0123456789abcdef")
SOURCE_CREDIT_FIELDS = ("licenceBasis", "termsWords", "termsReadOn", "retrievalDate")


class RefuseRedirect(urllib.request.HTTPRedirectHandler):
    """Treat every redirect as the response of that check."""

    def redirect_request(
        self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str
    ) -> None:
        raise urllib.error.HTTPError(req.full_url, code, msg, headers, fp)


def refuse(reason: str) -> int:
    """Print one closed refusal and exit 2."""
    sys.stdout.write(reason + "\n")
    return 2


def identity_ok(value: str) -> bool:
    return len(value) == IDENTITY_LEN and all(ch in HEX for ch in value)


def origin_refusal(origin: str) -> str | None:
    parsed = urlparse(origin)
    if parsed.scheme != "http":
        return "origin_scheme"
    if parsed.path not in ("",) or parsed.query or parsed.fragment or parsed.params:
        return "origin_path"
    if parsed.username is not None or parsed.password is not None:
        return "origin_userinfo"
    host = parsed.hostname
    if host is None or parsed.port is None:
        return "origin_host"
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return "origin_not_loopback"
    if not address.is_loopback:
        return "origin_not_loopback"
    return None


def load_expect(path: str) -> dict[str, dict[str, Any]] | str:
    try:
        with open(path, encoding="utf-8") as handle:
            raw = handle.read()
    except OSError:
        return "expect_unreadable"
    try:
        data = json.loads(raw)
    except json.JSONDecodeError:
        return "expect_unreadable"
    if not isinstance(data, dict):
        return "expect_keys"
    if set(data) != set(LAYER_KEYS):
        return "expect_keys"
    parsed: dict[str, dict[str, Any]] = {}
    for key in LAYER_KEYS:
        entry = data[key]
        if not isinstance(entry, dict):
            return "expect_keys"
        if set(entry) != {"feature_count", "source_ids"}:
            return "expect_keys"
        count = entry["feature_count"]
        source_ids = entry["source_ids"]
        if type(count) is not int or count < 0:
            return "expect_keys"
        if not isinstance(source_ids, list) or any(
            not isinstance(item, str) or item == "" for item in source_ids
        ):
            return "expect_keys"
        if source_ids != sorted(source_ids):
            return "expect_keys"
        parsed[key] = {"feature_count": count, "source_ids": list(source_ids)}
    return parsed


def fetch(origin: str, path: str) -> tuple[int, bytes, float, bool]:
    """GET path. Return status, body, elapsed seconds, timed_out."""
    url = origin + path
    opener = urllib.request.build_opener(
        urllib.request.ProxyHandler({}), RefuseRedirect
    )
    request = urllib.request.Request(url, method="GET")
    started = time.monotonic()
    timed_out = False
    status = 0
    body = b""
    try:
        with opener.open(request, timeout=REQUEST_TIMEOUT_S) as response:
            status = int(response.status)
            body = response.read()
    except urllib.error.HTTPError as error:
        status = int(error.code)
        try:
            body = error.read()
        except OSError:
            body = b""
    except TimeoutError:
        timed_out = True
    except urllib.error.URLError as error:
        if isinstance(error.reason, TimeoutError) or "timed out" in str(error.reason):
            timed_out = True
        else:
            status = 0
    elapsed = time.monotonic() - started
    if timed_out and elapsed < LIMIT_S:
        elapsed = LIMIT_S
    return status, body, elapsed, timed_out


def parse_json(body: bytes) -> Any:
    try:
        return json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError):
        return None


def line(key: str, check: str, passed: bool, status: int, elapsed: float) -> str:
    verdict = "PASS" if passed else "FAIL"
    return f"{key} {check} {verdict} {status} {elapsed:.2f}"


def check_release(origin: str, identity: str, name: str) -> tuple[list[str], bool]:
    status, body, elapsed, timed_out = fetch(origin, "/api/release")
    parsed = parse_json(body)
    http_ok = status == 200 and not timed_out
    json_ok = isinstance(parsed, dict)
    ident_ok = json_ok and parsed.get("release_id") == identity
    rows = [
        line("release", name + "_http_200", http_ok, status, elapsed),
        line("release", name + "_json", json_ok, status, elapsed),
        line("release", name + "_identity", ident_ok, status, elapsed),
        line(
            "release",
            name + "_within_12s",
            (not timed_out) and elapsed < LIMIT_S,
            status,
            elapsed,
        ),
    ]
    return rows, http_ok and json_ok and ident_ok and (
        not timed_out
    ) and elapsed < LIMIT_S


def check_fc(origin: str, name: str) -> tuple[list[str], bool]:
    status, body, elapsed, timed_out = fetch(origin, "/api/layers/fc_firms_per_tower")
    digest = hashlib.sha256(body).hexdigest()
    http_ok = status == 200 and not timed_out
    length_ok = len(body) == FC_BODY_LEN
    hash_ok = digest == FC_SHA256
    time_ok = (not timed_out) and elapsed < LIMIT_S
    rows = [
        line("fc_firms_per_tower", name + "_http_200", http_ok, status, elapsed),
        line("fc_firms_per_tower", name + "_length", length_ok, status, elapsed),
        line("fc_firms_per_tower", name + "_sha256", hash_ok, status, elapsed),
        line("fc_firms_per_tower", name + "_within_12s", time_ok, status, elapsed),
    ]
    return rows, http_ok and length_ok and hash_ok and time_ok


def layer_features(parsed: Any, key: str) -> list[Any] | None:
    if not isinstance(parsed, dict):
        return None
    payload = parsed.get("payload")
    if not isinstance(payload, dict):
        return None
    layers = payload.get("layers")
    if not isinstance(layers, list) or not layers:
        return None
    first = layers[0]
    if not isinstance(first, dict) or first.get("key") != key:
        return None
    features = first.get("features")
    if not isinstance(features, list):
        return None
    return features


def schema_ok(parsed: Any, key: str) -> bool:
    features = layer_features(parsed, key)
    if features is None:
        return False
    if not isinstance(parsed, dict) or not isinstance(parsed.get("facts"), list):
        return False
    metric = METRICS[key]
    for feature in features:
        if not isinstance(feature, dict) or feature.get("metric_key") != metric:
            return False
    return True


def sources_ok(parsed: Any, expected_ids: list[str]) -> bool:
    if not isinstance(parsed, dict):
        return False
    payload = parsed.get("payload")
    if not isinstance(payload, dict):
        return False
    sources = payload.get("sources")
    if not isinstance(sources, list):
        return False
    found: list[str] = []
    for source in sources:
        if not isinstance(source, dict):
            return False
        source_id = source.get("sourceId")
        if not isinstance(source_id, str) or source_id == "":
            return False
        found.append(source_id)
        for field in SOURCE_CREDIT_FIELDS:
            value = source.get(field)
            if not isinstance(value, str) or value == "":
                return False
    return sorted(found) == expected_ids


def withholding_result(parsed: Any) -> tuple[bool, bool]:
    """Return (passed, withheld_present)."""
    if not isinstance(parsed, dict):
        return True, False
    payload = parsed.get("payload")
    if not isinstance(payload, dict) or "withheld" not in payload:
        return True, False
    withheld = payload["withheld"]
    if not isinstance(withheld, list):
        return False, True
    for entry in withheld:
        if not isinstance(entry, dict) or "reason_key" not in entry:
            return False, True
        reason_key = entry["reason_key"]
        if not isinstance(reason_key, str) or reason_key == "":
            return False, True
    return True, True


def usable_ok(status: int, parsed: Any, timed_out: bool) -> bool:
    return (
        status == 200
        and not timed_out
        and isinstance(parsed, dict)
        and parsed.get("status") == "ok"
    )


def check_layer(
    origin: str, key: str, expect: dict[str, Any]
) -> tuple[list[str], bool, bool]:
    status, body, elapsed, timed_out = fetch(origin, "/api/layers/" + key)
    parsed = parse_json(body)
    http_ok = status == 200 and not timed_out
    time_ok = (not timed_out) and elapsed < LIMIT_S
    if status in (301, 302, 303, 307, 308) or timed_out:
        status_ok = True
    else:
        status_ok = isinstance(parsed, dict) and parsed.get("status") == "ok"
    apply_shape = usable_ok(status, parsed, timed_out)
    if apply_shape:
        shape_ok = schema_ok(parsed, key)
        features = layer_features(parsed, key) or []
        nonempty_ok = len(features) >= 1
        count_ok = len(features) == expect["feature_count"]
        source_ok = sources_ok(parsed, expect["source_ids"])
        withheld_ok, withheld_present = withholding_result(parsed)
    else:
        shape_ok = True
        nonempty_ok = True
        count_ok = True
        source_ok = True
        withheld_ok = True
        withheld_present = False
    results = {
        "http_200": http_ok,
        "within_12s": time_ok,
        "status_ok": status_ok,
        "schema": shape_ok,
        "nonempty": nonempty_ok,
        "count": count_ok,
        "sources": source_ok,
        "withholding": withheld_ok,
    }
    rows = [line(key, name, results[name], status, elapsed) for name in LAYER_CHECKS]
    rows.append(
        f"{key} withheld_present {'true' if withheld_present else 'false'} {status} {elapsed:.2f}"
    )
    return rows, all(results.values()), withheld_present


def parse_args(argv: list[str]) -> argparse.Namespace | str:
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument("--origin")
    parser.add_argument("--identity")
    parser.add_argument("--expect")
    try:
        args, extra = parser.parse_known_args(argv)
    except SystemExit:
        return "usage"
    if extra or args.origin is None or args.identity is None or args.expect is None:
        return "usage"
    return args


def main(argv: list[str]) -> int:
    parsed_args = parse_args(argv)
    if isinstance(parsed_args, str):
        return refuse(parsed_args)
    origin_reason = origin_refusal(parsed_args.origin)
    if origin_reason is not None:
        return refuse(origin_reason)
    if not identity_ok(parsed_args.identity):
        return refuse("identity_invalid")
    expect = load_expect(parsed_args.expect)
    if isinstance(expect, str):
        return refuse(expect)

    rows: list[str] = []
    failed = 0
    passed = 0

    def absorb(chunk: list[str], ok: bool) -> None:
        nonlocal failed, passed
        rows.extend(chunk)
        if ok:
            passed += 1
        else:
            failed += 1

    release_rows, release_ok = check_release(
        parsed_args.origin, parsed_args.identity, "before"
    )
    absorb(release_rows, release_ok)
    fc_rows, fc_ok = check_fc(parsed_args.origin, "before")
    absorb(fc_rows, fc_ok)
    for key in LAYER_KEYS:
        layer_rows, layer_ok, _present = check_layer(
            parsed_args.origin, key, expect[key]
        )
        rows.extend(layer_rows)
        if layer_ok:
            passed += 1
        else:
            failed += 1
    fc_rows, fc_ok = check_fc(parsed_args.origin, "after")
    absorb(fc_rows, fc_ok)
    release_rows, release_ok = check_release(
        parsed_args.origin, parsed_args.identity, "after"
    )
    absorb(release_rows, release_ok)

    for row in rows:
        sys.stdout.write(row + "\n")
    sys.stdout.write(f"summary passed={passed} failed={failed}\n")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
