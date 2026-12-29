"""SYN-85: collapse Public population cells before any generator reads them."""

from collections.abc import Sequence
from decimal import MAX_PREC, Context, Decimal, localcontext
from pathlib import Path
from typing import Any

from eii_custodian.publicdata.fetch.receipts import sha256_hex

from .contracts import GridError

COLUMNS = ("grid_key", "lon", "lat", "weight")
NAME = "population_weights.json"
SOURCE = "worldpop_qat_agesex"


def collapse(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    """Sum one year's cells exactly, retaining no category in the result."""
    if len({row["period"] for row in rows}) != 1:
        raise GridError("collapse_period")
    return _sum_cells(rows)


def _sum_cells(rows: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    # One bit per category in each square, not a set of all input rows.
    categories: dict[tuple[str, str], int] = {}
    seen: dict[str, int] = {}
    with localcontext(Context(prec=MAX_PREC)):
        for row in rows:
            if row["sex"] not in {"female", "male"}:
                raise GridError("collapse_category")
            key = row["grid_key"]
            pair = (row["age_band"], row["sex"])
            bit = 1 << categories.setdefault(pair, len(categories))
            mask = seen.get(key, 0)
            if mask & bit:
                raise GridError("collapse_duplicate")
            seen[key] = mask | bit
            value = row["people"]
            if not value.is_finite() or value < 0:
                raise GridError("collapse_weight")
            target = found.setdefault(
                key,
                {
                    "grid_key": key,
                    "lon": row["lon"],
                    "lat": row["lat"],
                    "weight": Decimal(0),
                },
            )
            if (target["lon"], target["lat"]) != (row["lon"], row["lat"]):
                raise GridError("collapse_centre")
            target["weight"] += value
    return [found[key] for key in sorted(found)]


def write_collapsed(
    folder: Path,
    rows: Sequence[dict[str, Any]],
    complete: bool,
    coverage: dict[str, str],
) -> dict[str, str] | None:
    """Write one canonical file, or record why there is no complete surface."""
    from .build import _write

    path = folder / NAME
    if folder.is_symlink() or (folder / f".{NAME}.partial").is_symlink():
        raise GridError("collapse_path")
    if not rows:
        if SOURCE not in coverage:
            coverage["population_weights"] = "collapse_no_rows"
        path.unlink(missing_ok=True)
        return None
    if not complete:
        coverage["population_weights"] = "collapse_incomplete"
        path.unlink(missing_ok=True)
        return None
    periods = {row["period"] for row in rows}
    if len(periods) != 1:
        coverage["population_weights"] = "collapse_multiple_periods"
        path.unlink(missing_ok=True)
        return None
    period = next(iter(periods))
    collapsed = _sum_cells(rows)
    document = {
        "source_id": SOURCE,
        "period": period,
        "columns": list(COLUMNS),
        "rows": [
            [row["grid_key"], *(format(row[name], "f") for name in COLUMNS[1:])]
            for row in collapsed
        ],
    }
    _write(path, document)
    return {
        "file": NAME,
        "sha256": sha256_hex(path.read_bytes()),
        "period": period,
        "source_id": SOURCE,
    }
