"""Call ``run_places_stage`` on one cache copy. Not part of the product.

``run_places_stage(config: StageConfig) -> StageOutcome`` (stage.py) takes no
seed. The receipt field ``seed`` is null for that reason.

Exit 0 and the line ``PASS`` when the stage returns.
Exit 1 and a closed reason when the stage or a prerequisite reader refuses.
Exit 2 for ``usage``, ``network_attempt``, ``git_failed`` or ``module_missing``.

The boundary, grid, zones and districts come from ``frame_grid`` with
``output=None``, which writes nothing. Places, buildings and fsq rows come
from ``_place_from_registry``, ``_buildings_from_registry``,
``reviewed_selections`` and ``selected_rows``. ``areas_before_stage`` is not
called. No other stage is called.
"""

from __future__ import annotations

import socket
import subprocess
import sys
from pathlib import Path

from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.fetch.snapshots import SnapshotError, reviewed_selections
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

_ORIGINAL_SOCKET: type | None = None
_ORIGINAL_CREATE: object | None = None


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
    start = Path(__file__).resolve().parents[1]
    if not (start / ".git").exists():
        raise PlacesError("git_failed")
    try:
        result = subprocess.run(
            ["git", "-C", str(start), "rev-parse", "--show-toplevel"],
            check=True,
            capture_output=True,
            text=True,
        )
    except (OSError, subprocess.CalledProcessError) as exc:
        raise PlacesError("git_failed") from exc
    if Path(result.stdout.strip()).resolve() != start.resolve():
        raise PlacesError("git_failed")
    return start


def run_configured_stage(cache: Path, review: Path) -> object:
    """Build ``StageConfig`` with the existing readers and call the stage."""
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
        )
    )


def _reason(error: Exception) -> str:
    if isinstance(error, PlacesError):
        return error.reason
    text = str(error).strip()
    if text == "":
        return "stage_failed"
    return text.splitlines()[-1]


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
    except PlacesError as exc:
        print(exc.reason)
        return 1 if exc.reason != "git_failed" else 2
    except (FrameError, SnapshotError, AreaError, OSError) as exc:
        if str(exc) == "network_attempt":
            print("network_attempt")
            return 2
        print(_reason(exc))
        return 1
    print("PASS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
