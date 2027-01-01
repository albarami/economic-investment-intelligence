"""The start of a world run: what was opened is what the identity names (OI-622).

`check_opened` holds the whole handed inventory against the record. That alone
trusts the caller to list the very files that its readers read. So the sums that
the readers kept of their own bytes, and of the two files that a step opens later
by name, are compared with the record too, each at its own place. Nothing is drawn,
written or called before both have passed.

The word table and the other values of the steps carry no sum of their source. They
are held by the inventory alone.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from eii_custodian.publicdata.fetch.bounded import file_hash
from eii_custodian.worldgen.input_record import (
    FileDigest,
    UnsignedInputRecord,
    check_opened,
    to_bytes,
)
from eii_custodian.worldgen.run_steps import StepInputs, StepResult, run_steps
from eii_custodian.worldgen.sealed import json_object, refuse


@dataclass(frozen=True, slots=True)
class ReadPlaces:
    """The places in the record of the files whose readers keep a sum."""

    register_manifest: str
    register_pin: str
    register_companies: str
    activity_map: str
    size_mapping: str
    cell_catalogue: str


def start_steps(
    inputs: StepInputs,
    opened: tuple[FileDigest, ...],
    places: ReadPlaces,
    root: Path,
) -> StepResult:
    """Check the opened files against the identity, then run the shared steps."""
    record = inputs.input_record
    if type(record) is not UnsignedInputRecord or type(places) is not ReadPlaces:
        refuse("RECORD_SHAPE")
    check_opened(record, opened)
    _require_own_readings(inputs, places)
    return run_steps(inputs, root)


def _file_sum(path: Path) -> str | None:
    """The sum of a file as it stands now; None when it cannot be read."""
    try:
        return file_hash(path)
    except OSError:
        return None


def _require_own_readings(inputs: StepInputs, places: ReadPlaces) -> None:
    document = json_object(to_bytes(inputs.input_record), "RECORD_SHAPE")
    if inputs.seed != document["seed"]:
        refuse("RECORD_BINDING")
    public = document["public_files"]
    named = dict(public) if type(public) is list else {}
    sums = inputs.registers.hashes
    readings = (
        (places.register_manifest, sums["manifest"]),
        (places.register_pin, sums["pin"]),
        (places.register_companies, sums["pub_register_company"]),
        (places.activity_map, sums["activity_map"]),
        (places.size_mapping, _file_sum(inputs.size_mapping)),
        (places.cell_catalogue, _file_sum(inputs.cell_catalogue)),
    )
    if any(found is None or named.get(place) != found for place, found in readings):
        refuse("RECORD_OPENED_CHANGED")
    if document["group_list"][1] != inputs.groups.sha256:
        refuse("RECORD_OPENED_CHANGED")
