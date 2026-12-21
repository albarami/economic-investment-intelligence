"""Invented-fixture proof of accept6.py. Loopback only."""

from __future__ import annotations

import hashlib
import json
import os
import subprocess
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import urlparse

OUT = os.path.dirname(os.path.abspath(__file__))
ACCEPT6 = os.path.join(OUT, "accept6.py")
EXPECT_PATH = os.path.join(OUT, "expect.invented.json")
PROOF_TSV = os.path.join(OUT, "proof.tsv")
IDENTITY = hashlib.sha256(b"INVENTED-release-identity").hexdigest()
OTHER_IDENTITY = hashlib.sha256(b"INVENTED-other-identity").hexdigest()
FC_BODY = b'{"status":"NO_DATA","reason":"missing_input","facts":[]}'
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
SLOW_LAYER = "landmarks"
FAULT_LAYER = "commercial_points"
SLOW_S = 12.5
REFUSAL_BOUND_S = 30.0
PROXY_ENV_NAMES = (
    "http_proxy",
    "https_proxy",
    "all_proxy",
    "no_proxy",
    "HTTP_PROXY",
    "HTTPS_PROXY",
    "ALL_PROXY",
    "NO_PROXY",
)


def invented_source(layer: str, credit: bool = True) -> dict[str, str]:
    source = {
        "sourceId": "INVENTED-source-" + layer,
        "licenceBasis": "INVENTED-licence-basis",
        "termsWords": "INVENTED-terms-words",
        "termsReadOn": "INVENTED-terms-read-on",
        "retrievalDate": "INVENTED-retrieval-date",
    }
    if not credit:
        del source["termsWords"]
    return source


def invented_layer(
    layer: str, features: int = 1, credit: bool = True
) -> dict[str, Any]:
    feature_rows = []
    facts = []
    for index in range(features):
        fact_id = "INVENTED-fact-" + layer + "-" + str(index)
        feature_rows.append(
            {
                "feature_id": "INVENTED-feature-" + layer + "-" + str(index),
                "metric_key": METRICS[layer],
                "fact_id": fact_id,
            }
        )
        facts.append({"fact_id": fact_id, "value": "INVENTED"})
    return {
        "status": "ok",
        "facts": facts,
        "coverage_report": {"counts": {}},
        "payload": {
            "layers": [
                {
                    "key": layer,
                    "visible": True,
                    "source_chain_fact_id": facts[0]["fact_id"] if facts else "",
                    "source_id": "INVENTED-source-" + layer,
                    "features": feature_rows,
                }
            ],
            "sources": [invented_source(layer, credit=credit)],
            "gazetteer_points": [],
            "withheld": [{"reason_key": "INVENTED-withheld-reason"}],
        },
    }


def expect_document(empty_layer: str | None = None) -> dict[str, Any]:
    document = {}
    for key in LAYER_KEYS:
        count = 0 if key == empty_layer else 1
        document[key] = {
            "feature_count": count,
            "source_ids": ["INVENTED-source-" + key],
        }
    return document


class FixtureState:
    def __init__(self) -> None:
        self.mode = "good"
        self.requests = 0
        self.requests_by_mode: dict[str, int] = {}
        self.release_hits = 0
        self.lock = threading.Lock()


STATE = FixtureState()


class Handler(BaseHTTPRequestHandler):
    def log_message(self, format: str, *args: object) -> None:
        return

    def do_GET(self) -> None:
        with STATE.lock:
            STATE.requests += 1
            mode = STATE.mode
            STATE.requests_by_mode[mode] = STATE.requests_by_mode.get(mode, 0) + 1
        parsed = urlparse(self.path)
        path = parsed.path
        if path == "/api/release":
            self._release(mode)
            return
        if path == "/api/layers/fc_firms_per_tower":
            self._fc(mode)
            return
        prefix = "/api/layers/"
        if path.startswith(prefix):
            self._layer(mode, path[len(prefix) :])
            return
        self._send(404, b'{"error":{"code":"NOT_FOUND"}}', "application/json")

    def _release(self, mode: str) -> None:
        with STATE.lock:
            STATE.release_hits += 1
            hits = STATE.release_hits
        identity = IDENTITY
        if mode == "wrong_release" and hits >= 2:
            identity = OTHER_IDENTITY
        body = json.dumps(
            {"release_id": identity, "release_kind": "public_only"},
            separators=(",", ":"),
        ).encode("utf-8")
        self._send(200, body, "application/json")

    def _fc(self, mode: str) -> None:
        body = FC_BODY
        if mode == "fc_changed":
            body = b"X" + FC_BODY[1:]
        self._send(200, body, "application/json")

    def _layer(self, mode: str, layer: str) -> None:
        if layer not in LAYER_KEYS:
            self._send(404, b'{"error":{"code":"NOT_FOUND"}}', "application/json")
            return
        if mode == "slow_layer" and layer == SLOW_LAYER:
            time.sleep(SLOW_S)
        if mode == "redirect" and layer == FAULT_LAYER:
            self.send_response(302)
            self.send_header("Location", "/api/layers/" + layer + "/followed")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        if mode == "placeholder" and layer == FAULT_LAYER:
            body = b'{"error":{"code":"NOT_IMPLEMENTED","reason":"not_implemented"}}'
            self._send(501, body, "application/json")
            return
        if mode == "error_envelope" and layer == FAULT_LAYER:
            body = b'{"error":{"code":"INTERNAL","reason":"INVENTED"}}'
            self._send(200, body, "application/json")
            return
        features = 1
        credit = True
        if mode == "empty_success" and layer == FAULT_LAYER:
            payload = invented_layer(layer, features=0)
            payload["status"] = "ok"
            raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
            self._send(200, raw, "application/json")
            return
        if mode == "count_changed" and layer == FAULT_LAYER:
            features = 2
        if mode == "credit_missing" and layer == FAULT_LAYER:
            credit = False
        payload = invented_layer(layer, features=features, credit=credit)
        raw = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        self._send(200, raw, "application/json")

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def write_expect(empty_layer: str | None = None) -> None:
    with open(EXPECT_PATH, "w", encoding="utf-8") as handle:
        json.dump(expect_document(empty_layer), handle, indent=2)
        handle.write("\n")


def checker_env() -> dict[str, str]:
    cleaned: dict[str, str] = {}
    for name, value in os.environ.items():
        if name in PROXY_ENV_NAMES or name.lower().endswith("_proxy"):
            continue
        cleaned[name] = value
    return cleaned


def proxy_cleared(env: dict[str, str]) -> bool:
    for name in env:
        if name in PROXY_ENV_NAMES or name.lower().endswith("_proxy"):
            return False
    return True


def run_checker(
    origin: str, identity: str, bound_s: float | None = None
) -> tuple[subprocess.CompletedProcess[str], float, bool]:
    env = checker_env()
    cleared = proxy_cleared(env)
    sys.stdout.write("proxy_cleared " + ("true" if cleared else "false") + "\n")
    if not cleared:
        raise AssertionError("proxy remains")
    started = time.monotonic()
    timed_out = False
    try:
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                ACCEPT6,
                "--origin",
                origin,
                "--identity",
                identity,
                "--expect",
                EXPECT_PATH,
            ],
            check=False,
            capture_output=True,
            text=True,
            env=env,
            timeout=bound_s,
        )
    except subprocess.TimeoutExpired as expired:
        timed_out = True
        stdout = (
            expired.stdout.decode("utf-8")
            if isinstance(expired.stdout, bytes)
            else (expired.stdout or "")
        )
        stderr = (
            expired.stderr.decode("utf-8")
            if isinstance(expired.stderr, bytes)
            else (expired.stderr or "")
        )
        result = subprocess.CompletedProcess(
            args=expired.cmd,
            returncode=1,
            stdout=stdout,
            stderr=stderr,
        )
    elapsed = time.monotonic() - started
    return result, elapsed, timed_out


def failed_checks(stdout: str) -> list[str]:
    names = []
    for raw in stdout.splitlines():
        parts = raw.split()
        if len(parts) >= 3 and parts[2] == "FAIL":
            names.append(parts[0] + ":" + parts[1])
    return names


def parse_args_origin(port: int) -> str:
    return "http://127.0.0.1:" + str(port)


MODES: list[tuple[str, int, list[str]]] = [
    ("good", 0, []),
    ("wrong_release", 1, ["release:after_identity"]),
    (
        "slow_layer",
        1,
        ["landmarks:within_12s"],
    ),
    ("error_envelope", 1, ["commercial_points:status_ok"]),
    ("empty_success", 1, ["commercial_points:nonempty"]),
    (
        "placeholder",
        1,
        ["commercial_points:http_200", "commercial_points:status_ok"],
    ),
    (
        "fc_changed",
        1,
        [
            "fc_firms_per_tower:before_sha256",
            "fc_firms_per_tower:after_sha256",
        ],
    ),
    ("count_changed", 1, ["commercial_points:count"]),
    ("credit_missing", 1, ["commercial_points:sources"]),
    ("redirect", 1, ["commercial_points:http_200"]),
]


def assert_mode(
    mode: str,
    expected_exit: int,
    expected_fail: list[str],
    result: subprocess.CompletedProcess[str],
) -> None:
    observed_fail = failed_checks(result.stdout)
    if result.returncode != expected_exit:
        raise AssertionError(
            mode
            + " exit expected "
            + str(expected_exit)
            + " observed "
            + str(result.returncode)
        )
    if observed_fail != expected_fail:
        raise AssertionError(
            mode
            + " failing checks expected "
            + ",".join(expected_fail)
            + " observed "
            + ",".join(observed_fail)
        )


def run_refusal(
    origin: str, identity: str, port: int
) -> tuple[subprocess.CompletedProcess[str], float, int]:
    write_expect()
    before = STATE.requests
    result, elapsed, timed_out = run_checker(origin, identity, bound_s=REFUSAL_BOUND_S)
    arrived = STATE.requests - before
    sys.stdout.write(
        "refusal_elapsed "
        + f"{elapsed:.2f}"
        + " fixture_requests "
        + str(arrived)
        + "\n"
    )
    if timed_out or elapsed > REFUSAL_BOUND_S:
        raise AssertionError("refusal exceeded bound " + f"{elapsed:.2f}")
    if STATE.requests != before:
        raise AssertionError("refusal made a request")
    if result.returncode != 2:
        raise AssertionError("refusal exit " + str(result.returncode))
    if "PASS" in result.stdout or "FAIL" in result.stdout:
        raise AssertionError("refusal printed a check line")
    _ = port
    return result, elapsed, arrived


def refusal_row(
    mode: str,
    result: subprocess.CompletedProcess[str],
    before: int,
) -> tuple[str, bool]:
    observed_fail = failed_checks(result.stdout)
    match = result.returncode == 2 and observed_fail == [] and STATE.requests == before
    row = "\t".join(
        [
            mode,
            "2",
            str(result.returncode),
            "",
            ",".join(observed_fail),
            "yes" if match else "no",
        ]
    )
    return row, match


def run_refusals(origin: str, port: int, rows: list[str]) -> None:
    with STATE.lock:
        STATE.mode = "non_loopback_origin"
        STATE.release_hits = 0
        STATE.requests_by_mode["non_loopback_origin"] = 0
    write_expect()
    before = STATE.requests
    result, _elapsed, arrived = run_refusal(
        "http://0.0.0.0:" + str(port), IDENTITY, int(port)
    )
    sys.stdout.write("non_loopback_origin fixture_requests " + str(arrived) + "\n")
    row, match = refusal_row("non_loopback_origin", result, before)
    rows.append(row)
    if not match:
        raise AssertionError("non_loopback_origin")
    with STATE.lock:
        STATE.mode = "bad_identity"
        STATE.release_hits = 0
        STATE.requests_by_mode["bad_identity"] = 0
    before = STATE.requests
    result, _elapsed, arrived = run_refusal(origin, "not-a-64-hex-identity", int(port))
    sys.stdout.write("bad_identity fixture_requests " + str(arrived) + "\n")
    row, match = refusal_row("bad_identity", result, before)
    rows.append(row)
    if not match:
        raise AssertionError("bad_identity")


def main() -> int:
    refusals_only = "--refusals-only" in sys.argv[1:]
    write_expect()
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    host, port = server.server_address[:2]
    if host != "127.0.0.1":
        server.shutdown()
        raise AssertionError("fixture host")
    origin = parse_args_origin(int(port))
    rows = ["mode\texpected_exit\tobserved_exit\texpected_fail\tobserved_fail\tmatch"]
    failed = False
    try:
        if not refusals_only:
            for mode, expected_exit, expected_fail in MODES:
                with STATE.lock:
                    STATE.mode = mode
                    STATE.release_hits = 0
                empty = FAULT_LAYER if mode == "empty_success" else None
                write_expect(empty_layer=empty)
                result, _elapsed, _timed_out = run_checker(origin, IDENTITY)
                observed_fail = failed_checks(result.stdout)
                match = (
                    result.returncode == expected_exit
                    and observed_fail == expected_fail
                )
                rows.append(
                    "\t".join(
                        [
                            mode,
                            str(expected_exit),
                            str(result.returncode),
                            ",".join(expected_fail),
                            ",".join(observed_fail),
                            "yes" if match else "no",
                        ]
                    )
                )
                try:
                    assert_mode(mode, expected_exit, expected_fail, result)
                except AssertionError as error:
                    sys.stderr.write(str(error) + "\n")
                    sys.stderr.write(result.stdout)
                    sys.stderr.write(result.stderr)
                    failed = True
                    break
        if not failed:
            run_refusals(origin, int(port), rows)
    except AssertionError as error:
        sys.stderr.write(str(error) + "\n")
        failed = True
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)
    with STATE.lock:
        counts = dict(STATE.requests_by_mode)
    for mode_name in sorted(counts):
        sys.stdout.write(
            "mode_requests " + mode_name + " " + str(counts[mode_name]) + "\n"
        )
    with open(PROOF_TSV, "w", encoding="utf-8") as handle:
        handle.write("\n".join(rows) + "\n")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
