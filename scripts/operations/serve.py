"""Installed application entry; isolated Python never loads checkout packages."""

from __future__ import annotations

import fcntl
import gc
import importlib.metadata
import json
import logging
import os
import stat
import sys
from collections.abc import Callable, Mapping
from contextlib import ExitStack, suppress
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from eii_product.store.protocol import ReleaseStore
    from eii_product.store.release_check import CheckedRelease
    from eii_product.store.startup import Snapshot
    from operations.config import Environment

# This bootstrap also runs with -S, so no editable-package .pth is evaluated.
APPLICATION_ROOT = Path(__file__).resolve().parents[2]
# The event loop needs short turns while a worker holds the interpreter.
SWITCH_INTERVAL_S = 0.001
sys.path[:0] = [
    str(APPLICATION_ROOT / name)
    for name in ("runtime/site-packages", "core/src", "product/src", "scripts")
]


def require_bound_identity(
    checked_id: str, startup_id: str, mounted_release_id: str
) -> None:
    """Refuse before any mounted-row read when the checked id is not both bindings."""
    from operations.common import Refusal

    if checked_id != startup_id or checked_id != mounted_release_id:
        raise Refusal("startup_identity_mismatch")


def verify_mounted_release(
    folder: Path,
    identity: str,
    mounted_release_id: str,
    select_snapshot: Callable[[CheckedRelease], Snapshot],
) -> None:
    """Refuse a checked release that is not the identity captured at startup and mounted."""
    from eii_product.store.receipt import read_receipt
    from eii_product.store.release_check import check_release, manifest_rows
    from eii_product.store.startup import StartupRefusal, require_manifest_identity
    from operations.common import Refusal

    read_receipt(folder, identity)
    checked = check_release(folder)
    require_bound_identity(
        str(checked.document["release_id"]), identity, mounted_release_id
    )
    # A health check retains the store and verifies active identity, while
    # full data parity was checked immediately before serving.
    # The public-context query is not on this base, so the check uses the
    # same manifest comparison the startup verifier already applies.
    expected = manifest_rows(checked.document)
    snapshot = select_snapshot(checked)
    try:
        require_manifest_identity(snapshot, expected)
    except StartupRefusal as refusal:
        raise Refusal(refusal.reason) from None


def verify_runtime() -> None:
    from operations.common import Refusal, read_json

    manifest = read_json(
        APPLICATION_ROOT / "application.json", "application_verification_failed"
    )
    if manifest["python_version"] != ".".join(map(str, sys.version_info[:3])):
        raise Refusal("offline_python_mismatch")
    dependencies = read_json(
        APPLICATION_ROOT / "runtime/dependencies.json", "offline_dependency_missing"
    )
    for name, version in dependencies["packages"].items():
        try:
            installed = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            raise Refusal("offline_dependency_missing") from None
        if installed != version:
            raise Refusal("offline_dependency_missing")
    # Import all serving dependencies before any socket is bound.
    __import__("eii_product.api.app")
    __import__("duckdb")
    __import__("psycopg")
    __import__("uvicorn")
    __import__("shapely")


def server_options(port: int) -> dict[str, Any]:
    """The one set of server options: numeric loopback bind, no proxy trust."""
    return dict(
        host="127.0.0.1",
        port=port,
        access_log=False,
        log_config=None,
        # The entry drops forwarding headers; the server never interprets one.
        proxy_headers=False,
    )


def receipt_valid(folder: Path, release_id: str, store: ReleaseStore) -> None:
    """Read the receipt, hash every release file, and match the mounted rows."""
    from eii_product.store.receipt import read_receipt
    from eii_product.store.release_check import check_release
    from eii_product.store.startup import StartupRefusal, verify_artefacts
    from operations.common import Refusal

    read_receipt(folder, release_id)
    checked = check_release(folder)
    try:
        verify_artefacts(checked)
    except StartupRefusal as refusal:
        raise Refusal(refusal.reason) from None
    require_bound_identity(
        str(checked.document["release_id"]), release_id, store.release_id
    )
    confirm_mounted_identity(folder, release_id, checked.document, store)


def confirm_mounted_identity(
    folder: Path, release_id: str, document: Mapping[str, object], store: ReleaseStore
) -> None:
    """Check the receipt and mounted rows against the release verified at startup."""
    from eii_product.store.receipt import read_receipt
    from eii_product.store.release_check import manifest_rows
    from eii_product.tools.public_context_tools import read
    from operations.common import Refusal

    read_receipt(folder, release_id)
    expected = manifest_rows(document)
    if read(store, "public_release_manifest") != sorted(
        expected, key=lambda row: str(row["table_name"])
    ):
        raise Refusal("startup_identity_mismatch")


def _environment() -> tuple[Environment, dict[str, str]]:
    from operations.config import read_environment

    clean = {key: value for key, value in os.environ.items() if key != "EII_STORE"}
    return read_environment(clean), clean


def _start_reason(env: Environment, report: dict[str, object] | None) -> None:
    from operations.common import Refusal, atomic_json
    from operations.config import write_target

    with suppress(OSError, Refusal):
        path = write_target(env, env.state / "start-refused.json")
        if report is None:
            path.unlink(missing_ok=True)
        else:
            atomic_json(path, report)


def _close(close: Callable[[], None], failures: list[Exception]) -> None:
    # An exception escaping an ExitStack callback would replace the start error.
    try:
        close()
    except Exception as error:
        failures.append(error)


_HEALTH_LOGGER = "eii_product.api.health"
_HEALTH_FILE_BYTES = 1024 * 1024


def _health_fields(record: logging.LogRecord) -> dict[str, str | int]:
    """Accept only the warning call in _Observation.read. Never format a record."""
    from eii_core.reasons import closed_code

    args = record.args
    if (
        record.name != _HEALTH_LOGGER
        or record.levelno != logging.WARNING
        or type(record.msg) is not str
        or record.msg != "%s %s %s %d %d"
        or record.exc_info is not None
        or record.exc_text is not None
        or record.stack_info is not None
        or type(args) is not tuple
    ):
        raise ValueError
    event, step, reason, database_ms, comparison_ms = args
    code = closed_code(reason, "")
    if (
        type(event) is not str
        or event not in ("health_probe_refused", "health_probe_slow")
        or type(step) is not str
        or step not in ("database", "comparison")
        or not code
        or type(database_ms) is not int
        or database_ms < 0
        or type(comparison_ms) is not int
        or comparison_ms < 0
    ):
        raise ValueError
    return dict(
        at=datetime.fromtimestamp(record.created, UTC).isoformat(
            timespec="milliseconds"
        ),
        event=event,
        step=step,
        reason=code,
        database_ms=database_ms,
        comparison_ms=comparison_ms,
    )


class _HealthLines(logging.Handler):
    def __init__(self, env: Environment, release_id: str) -> None:
        super().__init__()
        self.env = env
        self.release_id = release_id
        self.dropped = 0

    def handle(self, record: logging.LogRecord) -> bool:
        # Use the nonblocking directory lock instead of waiting on Handler's lock.
        self.emit(record)
        return True

    def _open(self, files: ExitStack, directory: int) -> tuple[str, int, int]:
        from operations.config import write_target

        path = write_target(self.env, self.env.state / "health.jsonl")
        flags = os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW | os.O_NONBLOCK
        fd = os.open(path.name, flags, 0o600, dir_fd=directory)
        files.callback(os.close, fd)
        info = os.fstat(fd)
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or info.st_uid != os.geteuid()
        ):
            raise OSError
        if stat.S_IMODE(info.st_mode) != 0o600:
            os.fchmod(fd, 0o600)
        return path.name, fd, info.st_size

    def emit(self, record: logging.LogRecord) -> None:
        from operations.common import encoded
        from operations.config import write_target

        try:
            fields = _health_fields(record)
            with ExitStack() as files:
                previous = write_target(self.env, self.env.state / "health.1.jsonl")
                directory = os.open(previous.parent, os.O_DIRECTORY | os.O_NOFOLLOW)
                files.callback(os.close, directory)
                fcntl.flock(directory, fcntl.LOCK_EX | fcntl.LOCK_NB)
                with suppress(FileNotFoundError):
                    if previous.lstat().st_nlink != 1:
                        raise OSError
                dropped = self.dropped
                fields.update(release_id=self.release_id, dropped=dropped)
                line = encoded(fields) + b"\n"
                name, fd, size = self._open(files, directory)
                if size + len(line) > _HEALTH_FILE_BYTES:
                    os.replace(
                        name, previous.name, src_dir_fd=directory, dst_dir_fd=directory
                    )
                    _, fd, size = self._open(files, directory)
                if os.write(fd, line) != len(line):
                    os.ftruncate(fd, size)
                    raise OSError
                self.dropped -= dropped
        except (OSError, ValueError, TypeError, OverflowError):
            # Never invoke logging.handleError: it can print the rejected record.
            self.dropped += 1


def main(*, close_errors: list[Exception] | None = None) -> int:
    if sys.argv[1:] == ["--verify-runtime"]:
        verify_runtime()
        return 0
    from eii_product.api.app import create_app
    from eii_product.api.area_context import routing_from_release
    from eii_product.api.health import HealthSource, local_assets
    from eii_product.api.map_assets import map_asset_paths
    from eii_product.api.startup import ServingPolicy
    from eii_product.config import read_esri_api_key
    from eii_product.kept import serve_for_life, settle
    from eii_product.ledger.local import LocalLedger
    from eii_product.store.embedded import EmbeddedStore
    from eii_product.store.postgres import PostgresStore
    from eii_product.store.registry import PACKAGED
    from eii_product.store.startup import postgres_snapshot, verify_startup
    from operations.activation import entries
    from operations.common import Refusal
    from operations.config import fc_setting_reader, persistent_paths
    from operations.deploy import request_for, staging_probe
    from operations.evidence import exposure, verify_evidence
    from operations.runtime import app_connection, building_limit, installed

    verify_runtime()
    env, clean = _environment()
    _start_reason(env, None)
    request = request_for(env, clean)
    exposure(env.home, request)
    if (
        sys.argv[sys.argv.index("--release-id") + 1] != request["release_id"]
        or sys.argv[sys.argv.index("--application-sha256") + 1]
        != request["application_sha256"]
        or int(sys.argv[sys.argv.index("--port") + 1]) != request["backend_port"]
    ):
        raise Refusal("activation_target_mismatch")
    application, manifest = installed(env, request)
    if application.resolve() != APPLICATION_ROOT:
        raise Refusal("mutable_application_refused")
    log = entries(env.state)
    # The command and direct installed entry share the durable authorisation.
    authorization = next((entry for entry in log if entry["request"] == request), None)
    if authorization is None:
        raise Refusal("promotion_log_mismatch")
    if env.name == "live":
        reports = verify_evidence(
            env.home,
            request,
            features=manifest["features"],
            staging_probe=lambda report: staging_probe(env, report),
        )
        if authorization["results"] != {
            item: dict(result="passed", report=report)
            for item, report in reports.items()
        }:
            raise Refusal("promotion_log_mismatch")
    embedded = os.environ.get("EII_STORE") == "embedded"
    if env.name in {"live", "staging"} and embedded:
        raise Refusal("embedded_environment_refused")
    if close_errors is None:
        close_errors = []
    with ExitStack() as resources:

        def connect() -> Any:
            connection = app_connection(os.environ)
            resources.callback(_close, connection.close, close_errors)
            return connection

        connection = None if embedded else connect()

        checked: CheckedRelease

        def verify() -> None:
            nonlocal checked
            checked = verify_startup(
                env.release,
                environment=env.name,
                embedded=embedded,
                postgres_reader=None
                if connection is None
                else lambda checked: postgres_snapshot(checked, connection),
            )

        verify()
        assets = map_asset_paths(checked)
        identity = request["release_id"]
        standby = EmbeddedStore(env.release / "release.duckdb", identity, PACKAGED)
        resources.callback(_close, standby.close, close_errors)
        store = standby if embedded else PostgresStore(connection, identity, PACKAGED)
        probe_store = (
            standby if embedded else PostgresStore(connect(), identity, PACKAGED)
        )
        ledger_path, count_path = persistent_paths(env)
        ledger = LocalLedger(ledger_path)
        resources.callback(_close, ledger.close, close_errors)
        policy = ServingPolicy(env.name, identity, verify)  # type: ignore[arg-type]

        def bound_receipt() -> None:
            receipt_valid(env.release, identity, probe_store)

        health = HealthSource(
            probe_store,
            bound_receipt,
            ledger.row_count,
            lambda: local_assets(checked, application / "web/dist"),
            serving_closed=lambda: connection is not None and connection.closed,
        )
        serve_for_life()
        with building_limit(connection):
            app = create_app(
                assets.tile_dir,
                store=store,
                ledger=ledger,
                count_path=count_path,
                web_dir=application / "web/dist",
                release_dir=env.release,
                routing=routing_from_release(checked),
                font_dir=assets.font_dir,
                basemap_name=assets.basemap_name,
                startup_policy=policy,
                health_source=health,
                key_reader=read_esri_api_key,
                fc_setting_reader=fc_setting_reader(env.name),
            )
        settle()
        gc.set_threshold(*gc.get_threshold()[:2], 50)
        import uvicorn

        logger = logging.getLogger(_HEALTH_LOGGER)
        handler = _HealthLines(env, identity)
        resources.callback(handler.close)
        resources.callback(setattr, logger, "propagate", logger.propagate)
        logger.propagate = False
        logger.addHandler(handler)
        resources.callback(logger.removeHandler, handler)
        sys.setswitchinterval(SWITCH_INTERVAL_S)
        uvicorn.run(app, **server_options(int(sys.argv[sys.argv.index("--port") + 1])))
    if close_errors:
        raise close_errors.pop(0)
    return 0


if __name__ == "__main__":
    close_errors: list[Exception] = []
    try:
        raise SystemExit(main(close_errors=close_errors))
    except Exception as error:
        from eii_core.reasons import reason

        # Never render driver text, credentials, request text or private paths.
        report: dict[str, object] = {"error_code": reason(error)}
        if close_errors:
            report["close_error_codes"] = [reason(exc) for exc in close_errors]
        if sys.argv[1:] != ["--verify-runtime"]:
            with suppress(OSError, ValueError):
                env, _ = _environment()
                _start_reason(env, report)
        print(
            json.dumps({"status": "startup_refused", **report}),
            file=sys.stderr,
        )
        raise SystemExit(4) from None
