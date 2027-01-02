"""SYN-36 to SYN-42 seal admission, separate plaintext and commitment digests.

Only the owner decrypts. These routines consume already-mounted bytes inside
the custodian process; they never decrypt, discover paths or publish plants.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction
from pathlib import Path
from typing import Any

from eii_custodian.conformance.schema_check import document_errors
from eii_custodian.worldgen.history import FrozenSpecs, verify_specs
from eii_custodian.worldgen.sealed import (
    SealedWorldError,
    error_code,
    json_object,
    refuse,
    sha256,
    valid_hash,
)

WORLDS = ("W0", "W1", "W2")
VERSION = "sealed-world.v1"
COMMITMENT_PATH = "evals/sealed/commitments.json"
SCHEMA_PATH = "custodian/worldgen/scenario_schema.json"
# PRV-102. The version sealed-world.v1 stays: no scenario exists yet that was
# written against the old pattern.
CANARY_MARKER_PATTERN = "CANARY-[0-9A-HJKMNP-TV-Z]{10}"
_CANARY_MARKER_BYTES = re.compile(CANARY_MARKER_PATTERN.encode("ascii"))


@dataclass(frozen=True, repr=False)
class AdmittedScenario:
    world: str
    seed: str
    schema_version: str
    plaintext_sha256: str
    commitment_file_sha256: str
    # Secret payload retained only for the custodian's plant and egress stages.
    body: bytes = field(repr=False)
    egress_tokens: tuple[bytes, ...] = field(repr=False)

    def __repr__(self) -> str:
        return "AdmittedScenario()"

    def __str__(self) -> str:
        return "AdmittedScenario()"


def _check_commitment_row(row: Any) -> None:
    if (
        type(row) is not dict
        or set(row) != {"world", "seed", "date", "plaintext_sha256"}
        or row["world"] not in WORLDS
        or type(row["seed"]) is not str
        or not row["seed"]
        or not valid_hash(row["plaintext_sha256"])
        or date.fromisoformat(row["date"]).isoformat() != row["date"]
    ):
        refuse("SCENARIO_COMMITMENT")


def _select_commitment(
    document: dict[str, Any], commitment: dict[str, Any], body: bytes, world: str
) -> dict[str, Any]:
    if (
        set(commitment) != {"schema_version", "worlds"}
        or commitment["schema_version"] != VERSION
    ):
        refuse("SCENARIO_COMMITMENT")
    rows = commitment["worlds"]
    if type(rows) is not list or len(rows) != len(WORLDS):
        refuse("SCENARIO_COMMITMENT")
    labels, seeds, hashes = set(), set(), set()
    for row in rows:
        _check_commitment_row(row)
        labels.add(row["world"])
        seeds.add(row["seed"])
        hashes.add(row["plaintext_sha256"])
    if (
        labels != set(WORLDS)
        or len(seeds) != len(WORLDS)
        or len(hashes) != len(WORLDS)
        or world not in WORLDS
    ):
        refuse("SCENARIO_COMMITMENT")
    selected: dict[str, Any] = next(row for row in rows if row["world"] == world)
    if (
        sha256(body) != selected["plaintext_sha256"]
        or document.get("seed") != selected["seed"]
        or document.get("world") != world
    ):
        refuse("SCENARIO_COMMITMENT")
    return selected


def require_committed_body(body: bytes, commitment_body: bytes, world: str) -> None:
    """Refuse a scenario that is not the committed one, before any step (SYN-41)."""
    pending: str | None = None
    try:
        _select_commitment(
            json_object(body, "SCENARIO_SHAPE"),
            json_object(commitment_body, "SCENARIO_COMMITMENT"),
            body,
            world,
        )
    except SealedWorldError as error:
        pending = error_code(error, "SCENARIO_COMMITMENT")
    except Exception:
        pending = "SCENARIO_COMMITMENT"
    if pending is not None:
        refuse(pending)


def _check_plant(
    plant: dict[str, Any],
    frame_cells: frozenset[str],
    excluded_cells: frozenset[str],
    labels: set[str],
    markers: set[str],
    tokens: list[bytes],
) -> None:
    common = {"kind", "layer", "cell"}
    specific = (
        {"label", "marker", "exact_pay", "predicate"}
        if plant["kind"] == "canary"
        else {"indicator", "direction", "magnitude_band"}
    )
    if set(plant) != common | specific or plant["cell"] not in frame_cells:
        refuse("SCENARIO_SHAPE")
    if plant["cell"] in excluded_cells:
        refuse("SCENARIO_EXCLUDED_CELL")
    if plant["kind"] == "canary":
        marker = plant["marker"]
        label = plant["label"]
        if (
            type(marker) is not str
            or type(label) is not str
            or re.fullmatch(CANARY_MARKER_PATTERN, marker) is None
            or re.fullmatch(CANARY_MARKER_PATTERN, label) is not None
            or label in labels
            or marker in markers
            or Fraction(plant["exact_pay"]) <= 0
        ):
            refuse("SCENARIO_SHAPE")
        labels.add(plant["label"])
        markers.add(plant["marker"])
        tokens.extend(
            plant[key].encode("utf-8") for key in ("label", "marker", "exact_pay")
        )
    else:
        band = plant["magnitude_band"]
        low, high = band
        if (
            type(low) is not str
            or type(high) is not str
            or not 0 <= Fraction(low) <= Fraction(high)
        ):
            refuse("SCENARIO_SHAPE")
        if plant["kind"] == "null" and plant["direction"] != "unchanged":
            refuse("SCENARIO_SHAPE")


def admit_scenario(
    root: Path,
    specifications: FrozenSpecs,
    *,
    body: bytes,
    commitment_body: bytes,
    world: str,
    frame_cells: frozenset[str],
    excluded_cells: frozenset[str],
    public_cache_sha256: str,
) -> AdmittedScenario:
    """Use the frozen root's schema; committed admission also proves history."""
    pending: str | None = None
    admitted: AdmittedScenario | None = None
    try:
        document = json_object(body, "SCENARIO_SHAPE")
        commitment = json_object(commitment_body, "SCENARIO_COMMITMENT")
        selected = _select_commitment(document, commitment, body, world)
        schema_body = (root / SCHEMA_PATH).read_bytes()
        entries = {entry.name: entry.sha256 for entry in specifications.files}
        if entries.get(SCHEMA_PATH) != sha256(schema_body):
            refuse("SPEC_CHANGED")
        schema = json.loads(schema_body)
        if document_errors(schema, document) or document["schema_version"] != VERSION:
            refuse("SCENARIO_SHAPE")
        if (
            type(frame_cells) is not frozenset
            or not frame_cells
            or type(excluded_cells) is not frozenset
            or not excluded_cells
            or not excluded_cells <= frame_cells
        ):
            refuse("SCENARIO_SHAPE")
        labels: set[str] = set()
        markers: set[str] = set()
        tokens: list[bytes] = []
        plants = document["plants"]
        if type(plants) is not list or not plants:
            refuse("SCENARIO_SHAPE")
        kinds = {plant["kind"] for plant in plants}
        null_cells = {plant["cell"] for plant in plants if plant["kind"] == "null"}
        planted_cells = {plant["cell"] for plant in plants if plant["kind"] != "null"}
        if (
            kinds != {"truth", "trap", "null", "canary"}
            or len(null_cells) != len(("first", "second"))
            or null_cells & planted_cells
        ):
            refuse("SCENARIO_SHAPE")
        if any(
            re.search(r"(?<!\d)(?:\d{8}|\d{11})(?!\d)", plant.get(key, ""))
            for plant in plants
            for key in ("label", "marker")
        ):
            refuse("SCENARIO_SHAPE")
        for plant in plants:
            _check_plant(plant, frame_cells, excluded_cells, labels, markers, tokens)
        if (
            not valid_hash(public_cache_sha256)
            or document.get("public_cache_sha256") != public_cache_sha256
        ):
            refuse("SCENARIO_CACHE")
        admitted = AdmittedScenario(
            world,
            selected["seed"],
            VERSION,
            sha256(body),
            sha256(commitment_body),
            body,
            tuple(tokens),
        )
    except SealedWorldError as error:
        pending = error_code(error, "SCENARIO_SHAPE")
    except Exception:
        pending = "SCENARIO_SHAPE"
    if pending is not None:
        refuse(pending)
    if admitted is None:
        refuse("SCENARIO_SHAPE")
    return admitted


def admit_committed_scenario(
    root: Path,
    specifications: FrozenSpecs,
    *,
    body: bytes,
    commitment_body: bytes,
    world: str,
    frame_cells: frozenset[str],
    excluded_cells: frozenset[str],
    public_cache_sha256: str,
) -> AdmittedScenario:
    pending: str | None = None
    try:
        verify_specs(root, specifications)
        entries = {entry.name: entry.sha256 for entry in specifications.files}
        if entries.get(COMMITMENT_PATH) != sha256(commitment_body):
            refuse("SCENARIO_COMMITMENT")
        return admit_scenario(
            root,
            specifications,
            body=body,
            commitment_body=commitment_body,
            world=world,
            frame_cells=frame_cells,
            excluded_cells=excluded_cells,
            public_cache_sha256=public_cache_sha256,
        )
    except SealedWorldError as error:
        pending = error_code(error, "SCENARIO_SHAPE")
    except Exception:
        pending = "SCENARIO_SHAPE"
    refuse(pending)


def scan_canary_form(payload: bytes) -> None:
    """Refuse SCENARIO_EGRESS when the bytes hold any PRV-102 canary marker."""
    pending: str | None = None
    try:
        if type(payload) is not bytes:
            refuse("SCENARIO_EGRESS")
        if _CANARY_MARKER_BYTES.search(payload) is not None:
            refuse("SCENARIO_EGRESS")
    except SealedWorldError as error:
        pending = error_code(error, "SCENARIO_EGRESS")
    except Exception:
        pending = "SCENARIO_EGRESS"
    if pending is not None:
        refuse(pending)


def scan_egress(scenario: AdmittedScenario, payloads: Iterable[bytes]) -> None:
    """Find each canary token as a raw byte substring of the given payloads.

    This scan finds each token of a canary in the bytes it is given. It does
    not find a token written in another encoding, a token split across
    payloads, or a token inside a compressed file: the release scan owns those
    cases (PRV-72).
    """
    pending: str | None = None
    try:
        if type(scenario) is not AdmittedScenario:
            refuse("SCENARIO_EGRESS")
        if type(scenario.egress_tokens) is not tuple or any(
            type(token) is not bytes or not token for token in scenario.egress_tokens
        ):
            refuse("SCENARIO_EGRESS")
        for payload in payloads:
            if type(payload) is not bytes or any(
                token in payload for token in scenario.egress_tokens
            ):
                refuse("SCENARIO_EGRESS")
            scan_canary_form(payload)
    except SealedWorldError as error:
        pending = error_code(error, "SCENARIO_EGRESS")
    except Exception:
        pending = "SCENARIO_EGRESS"
    if pending is not None:
        refuse(pending)
