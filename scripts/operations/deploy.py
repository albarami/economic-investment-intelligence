"""Product install/load, local readiness and explicit activation wiring."""

from __future__ import annotations

import http.client
import json
import secrets
import socket
import sys
import time
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

from operations import process, remote
from operations.activation import activate, active_route, operation_lock
from operations.common import Refusal, atomic_json, read_json
from operations.config import (
    Environment,
    read_environment,
    runtime_environment,
    write_target,
)
from operations.evidence import operation
from operations.install import install_application, install_release, public_kind
from operations.runtime import check_stores, inspect_schema, installed, verify_peers

# First release parcels answer took about 63 seconds; 120.0 is about twice that.
# A slower parcels answer is still refused.
PARCELS_PROBE_SECONDS = 120.0
PUBLIC_ENTRY_PORT = 8088
# Ten minutes: decision 0205 item 3. The unit is seconds on the monotonic clock.
ENTRY_WAIT_SECONDS = 600.0
ENTRY_WAIT_POLL_SECONDS = 0.05
HOLD_READY_LINE = (
    "PASS up: the backend is ready on its private port; no public entry was started"
)
WAIT_LINE = "WAIT up: waiting for port 8088"


def request_for(env: Environment, environ: Mapping[str, str]) -> dict[str, Any]:
    path = Path(environ.get("EII_OPERATION_RECORD", ""))
    if (
        not path.is_file()
        or not path.resolve().is_relative_to(env.home.resolve())
        or path.is_symlink()
    ):
        raise Refusal("operation_schema_invalid")
    request = operation(read_json(path, "operation_schema_invalid"))
    if (
        request["environment"] != env.name
        or request["release_id"] != env.release.name
        or request["entry_port"] != env.port
    ):
        raise Refusal("activation_target_mismatch")
    if env.name == "staging" and request["backend_port"] != env.port:
        raise Refusal("activation_target_mismatch")
    return request


def load(root: Path, environ: Mapping[str, str], *, connect: Any = None) -> int:
    from eii_product.store.loader import run_load
    from eii_product.store.release_check import check_release

    env = read_environment(environ, installing=True)
    verify_peers(env)
    source_name = environ.get("EII_SOURCE_RELEASE_DIR", "")
    if not source_name:
        raise Refusal("source_release_missing")
    source = Path(source_name)
    document = public_kind(source)
    check_release(source)
    archive_name = environ.get("EII_APPLICATION_ARCHIVE", "")
    if not archive_name:
        if env.name != "staging":
            raise Refusal("application_archive_required")
        from operations.package import prepare_archive

        archive = (
            root / ".operations/archives" / (str(document["code_version"]) + ".zip")
        )
        if not archive.exists():
            prepare_archive(root, str(document["code_version"]), archive, environ)
    else:
        archive = Path(archive_name)
    application, digest = install_application(
        archive, env, str(document["code_version"])
    )
    install_release(source, env, application)
    # Load is the only path receiving the owner connector; the API never does.
    from commands.load_release import _connect

    target = env.database
    if target is None:
        raise Refusal("postgres_required")
    # A durable sibling reservation precedes any database mutation. The
    # deployment lock serializes the peer check and reservation across names.
    with operation_lock(env.home.parent):
        verify_peers(env)
        with operation_lock(env.state):
            atomic_json(
                write_target(env, env.state / "environment.json"),
                dict(
                    environment=env.name,
                    release_id=env.release.name,
                    port=env.port,
                    database=list(target),
                ),
            )
    code = run_load(
        env.release,
        host=target[0],
        port=target[1],
        database=target[2],
        connect=_connect if connect is None else connect,
    )
    if code != 0:
        return code
    clean = {
        k: v
        for k, v in environ.items()
        if k not in {"EII_SOURCE_RELEASE_DIR", "EII_APPLICATION_ARCHIVE"}
    }
    check_stores(env, clean)
    with operation_lock(env.state):
        installations = env.state / "installations"
        installations.mkdir(exist_ok=True)
        atomic_json(
            installations / (env.release.name + ".json"),
            dict(
                release_id=env.release.name,
                application_sha256=digest,
                code_version=document["code_version"],
            ),
        )
    return 0


def get(port: int, path: str, timeout: float = 4.0) -> tuple[int, bytes]:
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=timeout)
    try:
        # The entry admits the local name only, never a numeric Host.
        connection.request("GET", path, headers={"Host": "localhost:" + str(port)})
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def ensure_schema(environ: Mapping[str, str]) -> bool:
    """Up's sole implicit load: verified installation, absent namespace, owner role."""
    from commands.load_release import _connect
    from eii_product.store.loader import perform

    env = read_environment(environ)
    verify_peers(env)
    request = request_for(env, environ)
    installed(env, request)
    if inspect_schema(env, environ):
        return False
    if env.database is None:
        raise Refusal("postgres_required")
    perform(
        env.release,
        host=env.database[0],
        port=env.database[1],
        database=env.database[2],
        connect=_connect,
    )
    check_stores(env, environ)
    return True


def _health_not_yet(http_status: int, health: Any) -> bool:
    """The one 503 answer that means the files are still being proved."""
    postgres_pending = (
        health.store == "embedded" and health.postgres == "not_used"
    ) or (health.store == "postgres" and health.postgres in {"up", "down"})
    return (
        http_status == 503
        and health.status == "degraded"
        and health.parity == "unverified"
        and health.traffic == "simulated"
        and health.model != "live"
        and (health.tiles, health.fonts, health.replays) == ("ok", "ok", "ok")
        and postgres_pending
    )


def health_probe(port: int, timeout: float) -> dict[str, Any] | None:
    from eii_product.api.health import Health

    try:
        status, body = get(port, "/health", timeout)
        document = json.loads(body)
        if not isinstance(document, dict):
            raise Refusal("startup_not_ready")
        health = Health.model_validate(document)
        if _health_not_yet(status, health):
            return health.model_dump()
        if status != 200:
            raise Refusal("startup_not_ready")
        if (
            health.status != "ok"
            or health.parity != "identical"
            or health.traffic != "simulated"
            or health.model == "live"
            or (health.tiles, health.fonts, health.replays) != ("ok", "ok", "ok")
            or (health.store == "postgres" and health.postgres != "up")
            or (health.store == "embedded" and health.postgres != "not_used")
        ):
            raise Refusal("startup_not_ready")
        return health.model_dump()
    except (OSError, http.client.HTTPException):
        return None
    except ValueError:
        raise Refusal("startup_not_ready") from None


def staging_probe(env: Environment, report: Mapping[str, Any]) -> None:
    staging_home = env.home.parent / "staging"
    state = staging_home / "state"
    route = active_route(state)
    if (
        route is None
        or any(
            route[key] != report[key]
            for key in ("release_id", "code_version", "application_sha256")
        )
        or route["backend_port"] != report["port"]
    ):
        raise Refusal("promotion_evidence_staging")
    identity = read_json(state / "environment.json", "environment_database_conflict")
    staged = Environment(
        "staging",
        staging_home / "releases" / report["release_id"],
        state,
        report["port"],
        (identity["database"][0], identity["database"][1], identity["database"][2]),
    )
    installed(staged, route)
    record = read_json(
        process.process_record(state, report["port"]), "process_identity_mismatch"
    )
    process.require_owned(record, "staging")
    try:
        health = health_probe(report["port"], 4.0)
        if (
            health is None
            or health["release_id"] != report["release_id"]
            or health["status"] != "ok"
        ):
            raise ValueError
        for path in ("/", "/api/release", "/api/layers/parcels"):
            if path == "/api/layers/parcels":
                status, body = get(report["port"], path, PARCELS_PROBE_SECONDS)
            else:
                status, body = get(report["port"], path)
            if status != 200:
                raise ValueError
            if (
                path == "/api/release"
                and json.loads(body)["release_id"] != report["release_id"]
            ):
                raise ValueError
    except (OSError, ValueError, KeyError, http.client.HTTPException):
        raise Refusal("promotion_evidence_staging") from None


def entry_probe(port: int, timeout: float) -> str | None:
    """The entry's own closed reason, or an empty answer when it relays."""
    try:
        status, body = get(port, "/health", timeout)
    except (OSError, http.client.HTTPException):
        return None
    return remote.entry_reason(status, body) or ""


def public_handover(env: Environment, request: Mapping[str, Any], raw_host: str) -> Any:
    """Validate the host before anything is appended; retire the entry after."""
    if request["exposure"] != "public_entry":
        return None
    remote.remote_host(raw_host)

    def retire_entry() -> None:
        # Inside activate's lock, after the route switch: no second entry runs.
        path = process.process_record(env.state, 8088)
        if not path.exists():
            return
        record = read_json(path, "process_identity_mismatch")
        if record.get("stopped") is not True:
            process.terminate(record, env.name)
            atomic_json(path, dict(record, stopped=True))

    return retire_entry


def require_retained(env: Environment, target: Mapping[str, Any] | None) -> None:
    """Verify the retained release and archive before any rollback service."""
    if target is None:
        raise Refusal("rollback_retention_failed")
    retained = Environment(
        env.name,
        env.release.parent / target["release_id"],
        env.state,
        env.port,
        env.database,
    )
    try:
        installed(retained, target)
    except Exception:
        raise Refusal("rollback_retention_failed") from None


def public_entry_port() -> int:
    """The loopback port of the one public entry."""
    return PUBLIC_ENTRY_PORT


def try_entry_port(port: int) -> bool:
    """Bind the entry address once, with the entry server's reuse flag, then close."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        probe.bind(("127.0.0.1", port))
        return True
    except OSError:
        return False
    finally:
        probe.close()


def wait_for_public_port() -> None:
    """Wait until the public entry port can be bound, or refuse when the limit ends."""
    print(WAIT_LINE, flush=True)
    deadline = time.monotonic() + ENTRY_WAIT_SECONDS
    port = public_entry_port()
    while True:
        if try_entry_port(port):
            return
        if time.monotonic() >= deadline:
            raise Refusal("entry_port_busy", 5)
        time.sleep(ENTRY_WAIT_POLL_SECONDS)


def require_entry_mode(env: Environment, raw: Mapping[str, Any], entry: str) -> None:
    """Refuse a hold or wait that this environment or request cannot keep."""
    if env.name != "live":
        raise Refusal("activation_target_mismatch")
    if entry == "hold":
        if raw["exposure"] != "loopback":
            raise Refusal("activation_target_mismatch")
        path = process.process_record(env.state, PUBLIC_ENTRY_PORT)
        if path.exists():
            record = read_json(path, "process_identity_mismatch")
            if record.get("stopped") is not True:
                raise Refusal("activation_target_mismatch")
        return
    if entry == "wait" and raw["operation"] != "expose_public":
        raise Refusal("activation_target_mismatch")
    if entry not in {"hold", "wait"}:
        raise Refusal("activation_target_mismatch")


def require_wait_route(env: Environment, route: Mapping[str, Any]) -> None:
    """After the wait, the route and its backend must still be the ones written."""
    current = active_route(env.state)
    if (
        current is None
        or current["sequence"] != route["sequence"]
        or current["authorization"] != route["authorization"]
    ):
        raise Refusal("activation_target_mismatch")
    path = process.process_record(env.state, int(route["backend_port"]))
    record = read_json(path, "process_identity_mismatch")
    if record.get("stopped") is True:
        raise Refusal("process_identity_mismatch")
    process.require_owned(record, env.name)


def up(
    environ: Mapping[str, str], *, handover: Any = None, entry: str | None = None
) -> dict[str, Any]:
    environ, raw_host = remote.take_host(environ)
    env = read_environment(environ)
    verify_peers(env)
    raw = request_for(env, environ)
    if entry is not None:
        require_entry_mode(env, raw, entry)
    if handover is None:
        handover = public_handover(env, raw, raw_host)
    application, manifest = installed(env, raw)
    check_stores(env, environ)
    child_env = runtime_environment(environ)
    child_env["EII_STORE"] = "postgres"

    def start(
        request: Mapping[str, Any], entry: dict[str, Any]
    ) -> tuple[dict[str, Any], bool]:
        del entry
        port = request["backend_port"]
        path = process.process_record(env.state, port)
        if path.exists():
            record = read_json(path, "process_identity_mismatch")
            if record.get("stopped") is not True:
                process.require_owned(record, env.name)
                if any(
                    record.get(key) != request[key]
                    for key in ("release_id", "application_sha256")
                ):
                    if env.name != "staging":
                        raise Refusal("process_identity_mismatch")
                    process.terminate(record, env.name)
                    atomic_json(path, dict(record, stopped=True))
                else:
                    return record, False
        nonce = "operation-" + secrets.token_hex(16)
        argv = (
            sys.executable,
            "-I",
            "-B",
            "-S",
            "scripts/operations/serve.py",
            "--nonce",
            nonce,
            "--environment",
            env.name,
            "--release-id",
            request["release_id"],
            "--application-sha256",
            request["application_sha256"],
            "--port",
            str(port),
        )
        record = process.launch(
            application,
            path,
            argv,
            child_env,
            environment=env.name,
            nonce=nonce,
            port=port,
            release_id=request["release_id"],
            application_sha256=request["application_sha256"],
        )
        return record, True

    def retire(route: Mapping[str, Any]) -> None:
        path = process.process_record(env.state, route["backend_port"])
        record = read_json(path, "process_identity_mismatch")
        if record.get("stopped") is True:
            return
        process.terminate(record, env.name)
        atomic_json(path, dict(record, stopped=True))

    route = activate(
        env.state,
        raw,
        scope=env,
        evidence_root=env.home,
        features=manifest["features"],
        verify_installation=lambda _: check_stores(env, environ),
        staging_probe=lambda report: staging_probe(env, report),
        retain=lambda target: require_retained(env, target),
        start=start,
        ready=lambda record, _: process.wait_ready(
            cast(dict[str, Any], record),
            env.name,
            health_probe,
            startup_seconds=process.SERVICE_READY_SECONDS,
            probe_seconds=process.SERVICE_PROBE_SECONDS,
        ),
        stop=lambda record: process.terminate(cast(dict[str, Any], record), env.name),
        retire=retire,
        handover=handover,
    )
    if entry == "hold":
        return route
    if env.name == "live":
        if entry == "wait":
            wait_for_public_port()
        with operation_lock(env.state):
            if entry == "wait":
                require_wait_route(env, route)
            path = process.process_record(env.state, 8088)
            spawned_entry = False
            if (
                path.exists()
                and read_json(path, "process_identity_mismatch").get("stopped")
                is not True
            ):
                entry_record = read_json(path, "process_identity_mismatch")
                process.require_owned(entry_record, env.name)
            else:
                nonce = "entry-" + secrets.token_hex(16)
                argv = (
                    sys.executable,
                    "-I",
                    "-B",
                    "-S",
                    "scripts/operations/entry.py",
                    "--nonce",
                    nonce,
                    "--environment",
                    env.name,
                    "--port",
                    "8088",
                )
                entry_record = process.launch(
                    application,
                    path,
                    argv,
                    remote.entry_environment(child_env, route["exposure"], raw_host),
                    environment=env.name,
                    nonce=nonce,
                    port=8088,
                    release_id=raw["release_id"],
                    application_sha256=raw["application_sha256"],
                )
                spawned_entry = True
            # The fixed entry can retain its process while its upstream changes.
            expected = dict(entry_record, release_id=raw["release_id"])
            try:
                closed = remote.expected_answer(
                    route["exposure"], remote.bound(env.state)
                )
                if closed is None:
                    process.wait_ready(
                        expected,
                        env.name,
                        health_probe,
                        startup_seconds=process.ENTRY_READY_SECONDS,
                        probe_seconds=process.ENTRY_PROBE_SECONDS,
                    )
                else:
                    process.wait_closed(expected, env.name, entry_probe, closed)
            except BaseException:
                if spawned_entry:
                    process.terminate(entry_record, env.name)
                    atomic_json(path, dict(entry_record, stopped=True))
                raise
    return route


def down(environ: Mapping[str, str], *, previous_boot: bool = False) -> None:
    # Stopping never needs the host and is never refused for holding it.
    env = read_environment(remote.take_host(environ)[0])
    with operation_lock(env.state):
        process.down(env.state, env.name, previous_boot=previous_boot)
