"""Canonical commitment bytes of the three sealed worlds."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any, NoReturn

from eii_custodian.worldgen.history import FrozenSpecs
from eii_custodian.worldgen.scenario import (
    VERSION,
    WORLDS,
    admit_scenario,
    scan_egress,
)
from eii_custodian.worldgen.sealed import (
    SealedWorldError,
    canonical,
    error_code,
    json_object,
    refuse,
    sha256,
)


def _refuse_plant_text(document: dict[str, Any], seeds: list[str]) -> None:
    """Refuse a public seed that holds any text of a plant, in either case.

    One digit of a band, such as "1", says nothing and may stand in a seed.
    """
    for plant in document["plants"]:
        texts = [text for text in plant.values() if type(text) is str]
        texts += [bound for bound in plant.get("magnitude_band", ()) if len(bound) > 1]
        for text in texts:
            if text and text.casefold() in "\n".join(seeds):
                refuse("SCENARIO_EGRESS")


def _refuse_alone(code: str) -> NoReturn:
    """Refuse, and drop an error that the caller was handling at that moment."""
    try:
        refuse(code)
    except SealedWorldError as error:
        error.__context__ = None
        raise


def commitment_file(
    root: Path,
    specifications: FrozenSpecs,
    *,
    bodies: dict[str, bytes],
    written_on: dict[str, date],
    frame_cells: frozenset[str],
    excluded_cells: frozenset[str],
    public_cache_sha256: str,
) -> bytes:
    """Return the canonical commitment file after the reader admits each world.

    A seed that holds a secret or a plant text of any of the worlds is refused.
    """
    pending: str | None = None
    made: bytes | None = None
    try:
        if (
            type(bodies) is not dict
            or type(written_on) is not dict
            or set(bodies) != set(WORLDS)
            or set(written_on) != set(WORLDS)
        ):
            refuse("SCENARIO_COMMITMENT")
        rows: list[dict[str, object]] = []
        documents: dict[str, dict[str, Any]] = {}
        for world in WORLDS:
            body = bodies[world]
            when = written_on[world]
            if type(body) is not bytes or type(when) is not date:
                refuse("SCENARIO_COMMITMENT")
            document = json_object(body, "SCENARIO_SHAPE")
            documents[world] = document
            rows.append(
                {
                    "date": when.isoformat(),
                    "plaintext_sha256": sha256(body),
                    "seed": document.get("seed"),
                    "world": document.get("world"),
                }
            )
        made = canonical({"schema_version": VERSION, "worlds": rows})
        for world in WORLDS:
            admitted = admit_scenario(
                root,
                specifications,
                body=bodies[world],
                commitment_body=made,
                world=world,
                frame_cells=frame_cells,
                excluded_cells=excluded_cells,
                public_cache_sha256=public_cache_sha256,
            )
            scan_egress(admitted, (made,))
        seeds = [str(row["seed"]).casefold() for row in rows]
        for document in documents.values():
            _refuse_plant_text(document, seeds)
    except SealedWorldError as error:
        pending = error_code(error, "SCENARIO_COMMITMENT")
    except Exception:
        pending = "SCENARIO_SHAPE"
    if pending is not None:
        _refuse_alone(pending)
    if made is None:
        _refuse_alone("SCENARIO_COMMITMENT")
    return made
