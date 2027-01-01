"""Unsigned, vault-only world inputs; no acquisition, tracing or key handling.

The caller hands fixed sandbox places and the complete opened-file inventory.
Only comparison words may leave the custodian plane. Bytes and digest properties
are private build evidence, never display text or an authenticity claim.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any, Literal

from eii_custodian.worldgen.calibration.declared import ROLES
from eii_custodian.worldgen.calibration.groups import ConfirmedGroups
from eii_custodian.worldgen.calibration.values import _hidden
from eii_custodian.worldgen.computed_part import (
    ComputedEntryRecord,
    encode_computed_entries,
    validate_computed_entries,
)
from eii_custodian.worldgen.employment.constants import (
    RECORD_FILE_PLACE_PARTS,
    RECORD_PAIR,
)
from eii_custodian.worldgen.scenario import AdmittedScenario
from eii_custodian.worldgen.sealed import (
    SealedWorldError,
    canonical,
    json_object,
    refuse,
    relative_path,
    sha256,
    valid_hash,
    write_new_file,
)

VERSION = "unsigned-world-input-record.v2"
ABSENT: Literal["absent"] = "absent"
CALIBRATION_ROLES = ROLES | {"declaration", "companies", "workforce"}
FILE_PARTS = (
    "calibration_manifest",
    "scenario_plaintext",
    "scenario_commitment",
    "group_list",
)
INPUT_PARTS = frozenset(
    {
        "version",
        "command",
        "public_files",
        "computed_entries",
        "calibration_manifest",
        "scenario_plaintext",
        "scenario_commitment",
        "code_commit",
        "seed",
        "calibration_set",
        "groups",
        "group_list",
        "scale",
    }
)
FileDigest = tuple[str, str]
OptionalFile = FileDigest | Literal["absent"]


def _absent(value: object) -> bool:
    return type(value) is str and value == ABSENT


def _place(value: object, roots: frozenset[str], code: str, *, file: bool) -> None:
    if type(value) is not str or not value.startswith("/"):
        refuse(code)
    failed = False
    parts: tuple[str, ...] = ()
    try:
        parts = relative_path(value[1:]).parts
    except (SealedWorldError, IndexError):
        failed = True
    if (
        failed
        or not parts
        or parts[0] not in roots
        or (file and len(parts) < RECORD_FILE_PLACE_PARTS)
    ):
        refuse(code)


def _roots(roots: frozenset[str]) -> None:
    if type(roots) is not frozenset or not roots:
        refuse("RECORD_SHAPE")
    for root in roots:
        _place(
            "/" + root if type(root) is str else root, roots, "RECORD_PLACE", file=False
        )
        if "/" in root:
            refuse("RECORD_PLACE")


def _command(words: object, roots: frozenset[str]) -> None:
    if type(words) is not list or not words or any(type(w) is not str for w in words):
        refuse("RECORD_SHAPE")
    for word in words:
        if "/" in word and word != "/":
            _place(word, roots, "RECORD_COMMAND", file=False)


def _file(value: object, roots: frozenset[str]) -> FileDigest | None:
    if _absent(value):
        return None
    if type(value) is not list or len(value) != RECORD_PAIR:
        refuse("RECORD_SHAPE")
    place, digest = value
    _place(place, roots, "RECORD_PLACE", file=True)
    if not valid_hash(digest):
        refuse("RECORD_DIGEST")
    return place, digest


def _files(document: dict[str, Any], roots: frozenset[str]) -> dict[str, str]:
    public = document["public_files"]
    calibration = document["calibration_set"]
    if (
        (not _absent(public) and (type(public) is not list or not public))
        or type(calibration) is not dict
        or set(calibration) != CALIBRATION_ROLES
    ):
        refuse("RECORD_SHAPE")
    public_entries = [] if _absent(public) else public
    if any(_absent(row) for row in public_entries):
        refuse("RECORD_SHAPE")
    values = [
        *public_entries,
        *(document[key] for key in FILE_PARTS),
        *calibration.values(),
    ]
    found: dict[str, str] = {}
    for value in values:
        entry = _file(value, roots)
        if entry is None:
            continue
        place, digest = entry
        if place in found:
            refuse("RECORD_PLACE_TWICE")
        found[place] = digest
    document["public_files"] = ABSENT if _absent(public) else sorted(public)
    return found


def _groups(document: dict[str, Any]) -> None:
    groups = document["groups"]
    if _absent(groups):
        return
    if (
        type(groups) is not dict
        or set(groups) != {"status", "declaration_sha256", "mix_sha256", "words_sha256"}
        or groups["status"] != "passed"
    ):
        refuse("RECORD_SHAPE")
    if any(not valid_hash(groups[key]) for key in groups if key != "status"):
        refuse("RECORD_DIGEST")
    calibration = document["calibration_set"]
    declaration, mix = calibration["declaration"], calibration["nationality_mix"]
    if (
        _absent(declaration)
        or _absent(mix)
        or groups["declaration_sha256"] != declaration[1]
        or groups["mix_sha256"] != mix[1]
    ):
        refuse("RECORD_BINDING")


def scale_text(value: object) -> str:
    if type(value) is not str and type(value) is not Fraction:
        refuse("RECORD_SCALE")
    failed = False
    text = ""
    try:
        # Unit: dimensionless exact fraction of the full world, in (0, 1].
        ratio = Fraction(value)
        text = str(ratio)
        failed = not 0 < ratio <= 1 or (type(value) is str and text != value)
    except (ValueError, ZeroDivisionError):
        failed = True
    if failed:
        refuse("RECORD_SCALE")
    return text


def _identity(document: dict[str, Any]) -> str:
    inputs = {
        key: value for key, value in document.items() if key != "build_identity_sha256"
    }
    return sha256(canonical(inputs))


def _read(body: bytes, roots: frozenset[str]) -> str:
    _roots(roots)
    if type(body) is not bytes:
        refuse("RECORD_SHAPE")
    document = json_object(body, "RECORD_SHAPE")
    if (
        set(document) != INPUT_PARTS | {"build_identity_sha256"}
        or document["version"] != VERSION
    ):
        refuse("RECORD_SHAPE")
    _command(document["command"], roots)
    _files(document, roots)
    validate_computed_entries(document)
    _groups(document)
    if (
        type(document["code_commit"]) is not str
        or re.fullmatch(r"[a-f0-9]{40}", document["code_commit"]) is None
    ):
        refuse("RECORD_COMMIT")
    if type(document["seed"]) is not str or not document["seed"].strip():
        refuse("RECORD_SEED")
    scale_text(document["scale"])
    if not valid_hash(document["build_identity_sha256"]):
        refuse("RECORD_DIGEST")
    identity = _identity(document)
    if document["build_identity_sha256"] != identity:
        refuse("RECORD_IDENTITY")
    if canonical(document) != body:
        refuse("RECORD_SHAPE")
    return identity


@dataclass(frozen=True, slots=True, repr=False, init=False)
class UnsignedInputRecord:
    """Validated immutable bytes, with every text form deliberately empty."""

    _body: bytes
    build_identity_sha256: str

    def __init__(self, body: bytes, *, roots: frozenset[str]) -> None:
        identity = _read(body, roots)
        object.__setattr__(self, "_body", body)
        object.__setattr__(self, "build_identity_sha256", identity)

    def __repr__(self) -> str:
        return _hidden("UnsignedInputRecord")

    def __str__(self) -> str:
        return _hidden("UnsignedInputRecord")


def _scenario(
    scenario: AdmittedScenario | str, places: tuple[str, str] | str
) -> tuple[OptionalFile, OptionalFile]:
    if _absent(scenario) and _absent(places):
        return ABSENT, ABSENT
    if (
        type(scenario) is not AdmittedScenario
        or type(places) is not tuple
        or len(places) != RECORD_PAIR
    ):
        refuse("RECORD_SHAPE")
    if (
        type(scenario.body) is not bytes
        or sha256(scenario.body) != scenario.plaintext_sha256
    ):
        refuse("RECORD_DIGEST")
    return (places[0], scenario.plaintext_sha256), (
        places[1],
        scenario.commitment_file_sha256,
    )


def build_identity(
    *,
    command: tuple[str, ...],
    public_files: tuple[FileDigest, ...] | Literal["absent"],
    computed_entries: tuple[ComputedEntryRecord, ...] | Literal["absent"],
    calibration_manifest: OptionalFile,
    scenario: AdmittedScenario | Literal["absent"],
    scenario_places: tuple[str, str] | Literal["absent"],
    code_commit: str,
    seed: str,
    calibration_set: tuple[tuple[str, OptionalFile], ...],
    groups: ConfirmedGroups | Literal["absent"],
    group_list: OptionalFile,
    scale: Fraction,
    roots: frozenset[str],
) -> UnsignedInputRecord:
    """Extend the older build identity with every input, never a caller identity."""
    _roots(roots)
    if (
        type(command) is not tuple
        or (type(public_files) is not tuple and not _absent(public_files))
        or type(calibration_set) is not tuple
    ):
        refuse("RECORD_SHAPE")
    calibration: dict[str, OptionalFile] = {}
    for row in calibration_set:
        if (
            type(row) is not tuple
            or len(row) != RECORD_PAIR
            or type(row[0]) is not str
            or row[0] in calibration
        ):
            refuse("RECORD_SHAPE")
        calibration[row[0]] = row[1]
    if type(scale) is not Fraction:
        refuse("RECORD_SCALE")
    plaintext, commitment = _scenario(scenario, scenario_places)
    confirmation: dict[str, str] | str = ABSENT
    if not _absent(groups):
        if type(groups) is not ConfirmedGroups:
            refuse("RECORD_SHAPE")
        confirmation = {
            "status": "passed",
            "declaration_sha256": groups.declaration_sha256,
            "mix_sha256": groups.mix_sha256,
            "words_sha256": groups.words_sha256,
        }
    document = {
        "version": VERSION,
        "command": command,
        "public_files": public_files,
        "computed_entries": encode_computed_entries(computed_entries),
        "calibration_manifest": calibration_manifest,
        "scenario_plaintext": plaintext,
        "scenario_commitment": commitment,
        "code_commit": code_commit,
        "seed": seed,
        "calibration_set": calibration,
        "groups": confirmation,
        "group_list": group_list,
        "scale": scale_text(scale),
    }
    # Convert handed tuples to the wire lists with the existing encoding only.
    failed = False
    try:
        document = json_object(canonical(document), "RECORD_SHAPE")
    except (TypeError, ValueError, OverflowError, RecursionError):
        failed = True
    if failed:
        refuse("RECORD_SHAPE")
    _files(document, roots)
    validate_computed_entries(document)
    document["build_identity_sha256"] = _identity(document)
    return UnsignedInputRecord(canonical(document), roots=roots)


def to_bytes(record: UnsignedInputRecord) -> bytes:
    if type(record) is not UnsignedInputRecord:
        refuse("RECORD_SHAPE")
    return record._body


def from_bytes(body: bytes, *, roots: frozenset[str]) -> UnsignedInputRecord:
    return UnsignedInputRecord(body, roots=roots)


def calibration_digest(record: UnsignedInputRecord, role: str) -> str:
    """Give the raw digest of one calibration member, for a comparison only.

    The record is its one home (decision 0241 item 8): a caller compares it and
    writes it into no file, log or error. The record is unsigned.
    """
    document = json_object(to_bytes(record), "RECORD_SHAPE")
    if type(role) is not str or role not in CALIBRATION_ROLES:
        refuse("RECORD_SHAPE")
    entry = document["calibration_set"][role]
    if _absent(entry):
        refuse("RECORD_BINDING")
    digest: str = entry[1]
    return digest


def present_roles(record: UnsignedInputRecord) -> tuple[str, ...]:
    """Name the calibration members that the record holds, in a fixed order.

    Names only: a caller asks `calibration_digest` for each raw digest that it
    compares, under the terms written there.
    """
    held = json_object(to_bytes(record), "RECORD_SHAPE")["calibration_set"]
    return tuple(role for role in sorted(CALIBRATION_ROLES) if not _absent(held[role]))


def check_opened(record: UnsignedInputRecord, opened: tuple[FileDigest, ...]) -> None:
    """Check a complete handed inventory, not the trace mechanism itself."""
    document = json_object(to_bytes(record), "RECORD_SHAPE")
    values = [
        *([] if _absent(document["public_files"]) else document["public_files"]),
        *(document[key] for key in FILE_PARTS),
        *document["calibration_set"].values(),
    ]
    expected = {row[0]: row[1] for row in values if not _absent(row)}
    if type(opened) not in (tuple, list):
        refuse("RECORD_SHAPE")
    actual: dict[str, str] = {}
    for row in opened:
        if (
            type(row) not in (tuple, list)
            or len(row) != RECORD_PAIR
            or type(row[0]) is not str
        ):
            refuse("RECORD_SHAPE")
        if not valid_hash(row[1]):
            refuse("RECORD_DIGEST")
        if row[0] in actual:
            refuse("RECORD_PLACE_TWICE")
        actual[row[0]] = row[1]
    if actual.keys() - expected.keys():
        refuse("RECORD_OPENED_EXTRA")
    if expected.keys() - actual.keys():
        refuse("RECORD_OPENED_MISSING")
    if any(
        actual[place] != expected[place] for place in actual.keys() & expected.keys()
    ):
        refuse("RECORD_OPENED_CHANGED")


def compare(
    first: UnsignedInputRecord, second: UnsignedInputRecord
) -> Literal["equal", "not equal"]:
    to_bytes(first)
    to_bytes(second)
    return (
        "equal"
        if first.build_identity_sha256 == second.build_identity_sha256
        else "not equal"
    )


def write_build_identity(folder: Path, record: UnsignedInputRecord) -> Path:
    """Create only the unsigned record in the caller's vault folder, once."""
    if not isinstance(folder, Path):
        refuse("RECORD_SHAPE")
    destination = folder / "unsigned-input-record.json"
    write_new_file(destination, to_bytes(record))
    return destination
