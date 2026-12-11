"""Call ``run_places_stage`` on one cache copy. Not part of the product.

``run_places_stage(config: StageConfig) -> StageOutcome`` (stage.py) takes no
seed. The receipt field ``seed`` is null for that reason.

Exit 0 and the line ``PASS`` when the stage returns.
Exit 1 and a closed reason when the stage or a prerequisite reader refuses.
Exit 1 also covers ``registry_drift``, ``production_drift``, ``run_record_drift``,
``run_record_missing``, ``run_record_field``, ``run_record_unparsed``,
``registry_refused``, ``read_failed``, ``snapshot_failed``, ``frame_failed``
``parse_failed``, ``hash_failed``, ``unsupported_layout``,
``frame_boundary_missing``, ``arabic_tag_missing``, ``places_file_unreceipted``,
``bad_check_date`` and ``stage_failed``. Unknown PlacesError/AreaError reasons
map to ``stage_failed``. YAML/Unicode errors map to ``parse_failed``; registry,
snapshot, frame and filesystem errors map to their named generic reasons.
Exit 2 for ``usage``, ``network_attempt``, ``git_failed`` or ``module_missing``.
A failed production import at startup is ``production_drift``, exit 2.

The boundary, grid, zones and districts come from ``frame_grid`` with
``output=None``, which writes nothing. Places, buildings and fsq rows come
from ``_place_from_registry``, ``_buildings_from_registry``,
``reviewed_selections`` and ``selected_rows``. ``areas_before_stage`` is not
called. No other stage is called.
"""

from __future__ import annotations

import importlib.util
import socket
import sys
from pathlib import Path
from typing import Any

import yaml

try:
    from eii_custodian.publicdata.fetch.registry import RegistryError, load_registry
    from eii_custodian.publicdata.fetch.snapshots import (
        SnapshotError,
        reviewed_selections,
    )
    from eii_custodian.publicdata.frame.build import FrameResult
    from eii_custodian.publicdata.frame.checks import FrameError
    from eii_custodian.publicdata.frame.live import frame_grid
    from eii_custodian.publicdata.places import PlacesError
    from eii_custodian.publicdata.places.areas import AreaError
    from eii_custodian.publicdata.places.integrate import (
        _boundary,
        _buildings_from_registry,
        _place_from_registry,
        _tag,
    )
    from eii_custodian.publicdata.places.stage import StageConfig, run_places_stage
    from eii_custodian.publicdata.places_fsq.constants import LICENCE_NAME, RELEASE_KEY
    from eii_custodian.publicdata.places_fsq.stage_input import selected_rows
except (ImportError, OSError, UnicodeError, SyntaxError):
    print("production_drift")
    raise SystemExit(2) from None

_ORIGINAL_SOCKET: type | None = None
_ORIGINAL_CREATE: object | None = None
_LOADED: dict[str, Any] = {}
_STAGE_REASONS = frozenset(
    {
        "frame_boundary_missing",
        "arabic_tag_missing",
        "places_file_unreceipted",
        "registry_drift",
        "production_drift",
        "run_record_drift",
        "run_record_missing",
        "run_record_field",
        "run_record_unparsed",
        "hash_failed",
        "unsupported_layout",
        "git_failed",
        "module_missing",
        "bad_check_date",
    }
)


def _sibling(name: str) -> Any:
    loaded = _LOADED.get(name)
    if loaded is not None:
        return loaded
    path = Path(__file__).resolve().parent / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"proof_{name}", path)
    if spec is None or spec.loader is None:
        raise PlacesError("module_missing")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    _LOADED[name] = module
    return module


def refuse_network() -> None:
    """Closed refusal for a socket operation."""
    raise OSError("network_attempt")


def _blocked_connect(*_args: object, **_kwargs: object) -> object:
    refuse_network()
    raise OSError("network_attempt")


def install_network_guard() -> None:
    """Replace socket connect with ``refuse_network``."""
    global _ORIGINAL_SOCKET, _ORIGINAL_CREATE
    if _ORIGINAL_SOCKET is None:
        _ORIGINAL_SOCKET = socket.socket
        _ORIGINAL_CREATE = socket.create_connection
    original = _ORIGINAL_SOCKET

    class _Guarded(original):  # type: ignore[misc, valid-type]
        def connect(self, *_args: object, **_kwargs: object) -> None:
            refuse_network()

        def connect_ex(self, *_args: object, **_kwargs: object) -> int:
            refuse_network()
            return 1

    socket.socket = _Guarded  # type: ignore[misc]
    socket.create_connection = _blocked_connect  # type: ignore[assignment]


def remove_network_guard() -> None:
    """Restore the socket functions this process replaced."""
    global _ORIGINAL_SOCKET, _ORIGINAL_CREATE
    if _ORIGINAL_SOCKET is None or _ORIGINAL_CREATE is None:
        return
    socket.socket = _ORIGINAL_SOCKET  # type: ignore[misc]
    socket.create_connection = _ORIGINAL_CREATE  # type: ignore[assignment]
    _ORIGINAL_SOCKET = None
    _ORIGINAL_CREATE = None


def repository_root() -> Path:
    """Git root of this file. A parent checkout does not count."""
    book = _sibling("repo_root")
    start = Path(__file__).resolve().parents[1]
    try:
        return book.repository_root(start)
    except book.RootError as exc:
        raise PlacesError(exc.reason) from exc


def run_configured_stage(cache: Path, review: Path) -> object:
    """Build ``StageConfig`` with the existing readers and call the stage."""
    book = _sibling("closure")
    try:
        build_date = book.calendar_date(cache)
        taken = book.snapshot(cache)
    except book.BindingError as exc:
        raise PlacesError(exc.reason) from exc
    registry = tuple(load_registry())
    selections = reviewed_selections(cache)
    grid = frame_grid(
        cache,
        registry,
        review,
        selections,
        FrameResult(tables={}, report=[], sources={}),
        output=None,
    )
    boundary = _boundary(tuple(item.geometry for item in grid.municipalities))
    if boundary is None:
        raise PlacesError("frame_boundary_missing")
    tag = _tag(review)
    if tag == "":
        raise PlacesError("arabic_tag_missing")
    located = _place_from_registry(cache, registry)
    if located is None:
        raise PlacesError("places_file_unreceipted")
    path, receipt = located
    building_paths, building_receipts = _buildings_from_registry(cache, registry)
    identity = selections.get(RELEASE_KEY)
    if identity is not None and any(entry.key == RELEASE_KEY for entry in registry):
        fsq_rows, fsq_release = selected_rows(cache, identity)
        fsq_licence = LICENCE_NAME
    else:
        fsq_rows, fsq_release, fsq_licence = None, "", ""
    drifted = book.changed(taken, cache)
    if drifted is not None:
        raise PlacesError(drifted)
    return run_places_stage(
        StageConfig(
            cache=cache,
            review=review,
            arabic_tag=tag,
            boundary=boundary,
            grid=grid.grid,
            zones={item.key: item.geometry for item in grid.zones},
            places_path=path,
            places_receipt=receipt,
            buildings_paths=building_paths,
            buildings_receipts=building_receipts,
            districts=grid.districts,
            fsq_rows=fsq_rows,
            fsq_release=fsq_release,
            fsq_licence=fsq_licence,
            build_date=build_date,
        )
    )


def _reason(error: Exception) -> str:
    """Map operation/type to a finite vocabulary; exception text is never output."""
    if isinstance(error, PlacesError):
        return error.reason if error.reason in _STAGE_REASONS else "stage_failed"
    if isinstance(error, RegistryError):
        return "registry_refused"
    if isinstance(error, SnapshotError):
        return "snapshot_failed"
    if isinstance(error, FrameError):
        return "frame_failed"
    if isinstance(error, (yaml.YAMLError, UnicodeError)):
        return "parse_failed"
    if isinstance(error, OSError):
        return "network_attempt" if str(error) == "network_attempt" else "read_failed"
    return "stage_failed"


def main(argv: list[str]) -> int:
    """Run the places stage for one cache. The cache path is the only argument."""
    install_network_guard()
    if len(argv) != 2:
        print("usage")
        return 2
    cache = Path(argv[1])
    try:
        review = repository_root() / "custodian" / "publicdata" / "review"
        run_configured_stage(cache, review)
    except (
        PlacesError,
        RegistryError,
        FrameError,
        SnapshotError,
        AreaError,
        OSError,
        yaml.YAMLError,
        UnicodeError,
        KeyError,
        TypeError,
        ValueError,
        AttributeError,
    ) as exc:
        reason = _reason(exc)
        print(reason)
        return 2 if reason in {"git_failed", "module_missing", "network_attempt"} else 1
    print("PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
