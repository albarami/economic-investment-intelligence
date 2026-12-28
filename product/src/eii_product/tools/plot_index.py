"""The index of the parcels and the zoning polygons of one serving process.

Per row it holds the key, the box and the digest, and no geometry. It is made
once, beside the requests, by one read of the two tables from the verified
files of the mounted release. A press takes its candidates here, reads those
rows by key and tests them exactly; the index answers no press by itself.
"""

from __future__ import annotations

import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

from eii_core.calc.point_here import TableBoxes, box_of
from eii_core.calc.point_reads import check_outline
from eii_core.manifest import CatalogueTable, ColumnSpec, by_name
from eii_core.reasons import reason
from eii_product.kept import settle
from eii_product.store.loader import _parquet_rows
from eii_product.store.registry import PACKAGED, QuerySpec
from eii_product.store.release_check import digest_rows

# Each of the two large tables and the read that takes its rows by key.
PLOT_READS = {"pub_parcel": "point_here_parcels", "pub_zoning": "point_here_zoning"}
PLOT_TABLES = tuple(PLOT_READS)
# The few large outlines that every press asks about, prepared before the first.
AREA_TABLES = ("municipality", "district", "zone", "pub_land_price")
ABANDONED = "operation_failed"


@dataclass(frozen=True)
class TableIndex:
    """The boxes of one table and the digest of each of its rows, by key."""

    boxes: TableBoxes
    digests: Mapping[str, str]


def outline_parts(geometry: object) -> tuple[Any, ...]:
    """The parts of one stored outline, decoded as the point read decodes a zone."""
    from eii_product.tools.point_context import _fields, _parts

    return _parts(_fields(_stored_text(geometry)))


def _stored_text(geometry: object) -> object:
    """The text of an outline as both stores hand it over."""
    return geometry.hex().upper() if type(geometry) is bytes else geometry


def prepare_areas(
    folder: Path, schemas: Mapping[str, Sequence[ColumnSpec]], stop: threading.Event
) -> None:
    """Decode and check the area outlines once, so that no visitor waits for it.

    The point read keeps them by their stored text. Nothing is answered from
    here: a press reads its own rows, and refuses a broken outline itself.
    """
    from eii_product.tools.point_context import _outline

    for name, columns in schemas.items():
        for row in _parquet_rows(folder / ("tables/" + name + ".parquet"), columns):
            if stop.is_set():
                return
            try:
                for rings in _outline(_stored_text(row["geometry"]))[1]:
                    check_outline(rings)
            except ValueError:
                continue


def build_tables(
    folder: Path,
    schemas: Mapping[str, Sequence[ColumnSpec]],
    digests: Mapping[str, str],
    stop: threading.Event,
) -> dict[str, TableIndex]:
    """One read of each of the two tables that the release holds, verified
    against the digest of the loader's receipt before any row is indexed."""
    made: dict[str, TableIndex] = {}
    for name in PLOT_TABLES:
        if name not in schemas:
            continue
        columns = schemas[name]
        key = cast(CatalogueTable, by_name(name)).key
        rows = _parquet_rows(folder / ("tables/" + name + ".parquet"), columns)
        if digest_rows(rows, columns, key) != digests[name]:
            raise ValueError("chain_refused")
        # The digest of one row covers what the read by key returns of it.
        returned = {
            item.name
            for item in cast(QuerySpec, PACKAGED.get(PLOT_READS[name])).returns
        }
        read = [column for column in columns if column.name in returned]
        boxes: list[tuple[str, tuple[float, float, float, float]]] = []
        held: dict[str, str] = {}
        for row in rows:
            if stop.is_set():
                raise ValueError(ABANDONED)
            feature = str(row["feature_key"])
            boxes.append((feature, box_of(outline_parts(row["geometry"]))))
            held[feature] = digest_rows([row], read, key)
        made[name] = TableIndex(TableBoxes.of(boxes), held)
    return made


class PlotIndex:
    """The making of the index in a thread of its own, and what a press may take."""

    def __init__(
        self,
        folder: Path,
        schemas: Mapping[str, Sequence[ColumnSpec]],
        digests: Mapping[str, str],
        areas: Mapping[str, Sequence[ColumnSpec]] | None = None,
    ) -> None:
        self._inputs = (folder, schemas, digests)
        self._areas = areas or {}
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._tables: Mapping[str, TableIndex] | None = None
        self._failure: str | None = None

    def start(self) -> None:
        """Begin one making, unless one runs, one is done or the end was asked."""
        with self._lock:
            running = self._thread is not None and self._thread.is_alive()
            if running or self._tables is not None or self._stop.is_set():
                return
            self._failure = None
            self._thread = threading.Thread(
                target=self._run, name="plot-index", daemon=True
            )
            self._thread.start()

    def _run(self) -> None:
        try:
            prepare_areas(self._inputs[0], self._areas, self._stop)
            tables = build_tables(*self._inputs, self._stop)
        except Exception as error:
            with self._lock:
                self._failure = reason(error)
            return
        with self._lock:
            self._tables = tables
        settle()

    def ready(self) -> Mapping[str, TableIndex] | None:
        """The finished index, or None; it starts nothing and refuses nothing."""
        with self._lock:
            return self._tables

    def tables(self) -> Mapping[str, TableIndex] | None:
        """The finished index, or None while it is made; it never waits.

        A making that failed is refused here with its own reason and begun
        again, so the next press finds an index or a making, never a gap.
        """
        with self._lock:
            if self._tables is not None:
                return self._tables
            failure = self._failure
        if failure is None:
            return None
        self.start()
        raise ValueError(failure)

    def stop(self) -> None:
        """Ask a running making to end; the application does not wait for it."""
        self._stop.set()

    @property
    def stopped(self) -> bool:
        return self._stop.is_set()

    def join(self, timeout: float | None = None) -> None:
        """Wait for the making that runs now. No request calls this."""
        thread = self._thread
        if thread is not None:
            thread.join(timeout)
