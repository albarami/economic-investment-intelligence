"""The start of a world run: what was opened is what the identity names (OI-622).

`check_opened` holds the whole handed inventory against the record. That alone
trusts the caller to list the very files that its readers read. So the sums that
the readers kept of their own bytes, and of the two files that a step opens later
by name, are compared with the record too, each at its own place. So are the files of
the public wage offers, which are an optional part of the pay: the caller names one
place for each offer, in the order of the offers. The steps get the very offers that were
compared, whatever the caller does to its own list. Nothing is drawn, written or called
before all have passed.

The word table and the other values of the steps carry no sum of their source. They
are held by the inventory alone. A sum of a block of parameters is no sum of a file;
the steps compare those themselves.
"""

from __future__ import annotations

from collections.abc import Mapping
from copy import replace
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import Any

from eii_custodian.publicdata.fetch.bounded import file_hash
from eii_custodian.worldgen.input_record import (
    FileDigest,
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
    wage_offers: tuple[str, ...]


def start_steps(
    inputs: StepInputs,
    opened: tuple[FileDigest, ...],
    places: ReadPlaces,
    root: Path,
) -> StepResult:
    """Check the opened files against the identity, then run the shared steps."""
    if type(places) is not ReadPlaces:
        refuse("RECORD_SHAPE")
    inputs = replace(inputs, pay=_fixed(inputs.pay))
    check_opened(inputs.input_record, opened)
    _require_own_readings(inputs, places)
    return run_steps(inputs, root)


def _fixed(pay: Mapping[str, Any]) -> Mapping[str, Any]:
    """The pay as it is handed in now; nobody can change its list of offers later."""
    if not isinstance(pay, Mapping):
        refuse("RECORD_SHAPE")
    own = dict(pay)
    if "offers" in own:
        own["offers"] = tuple(own["offers"])
    return MappingProxyType(own)


def _file_sum(path: Path) -> str | None:
    """The sum of a file as it stands now; None when it cannot be read."""
    try:
        return file_hash(path)
    except (OSError, ValueError):
        return None


def _require_own_readings(inputs: StepInputs, places: ReadPlaces) -> None:
    document = json_object(to_bytes(inputs.input_record), "RECORD_SHAPE")
    if inputs.seed != document["seed"]:
        refuse("RECORD_BINDING")
    public = document["public_files"]
    named = dict(public) if type(public) is list else {}
    sums = inputs.registers.hashes
    offered = tuple(offer.chain.sha256 for offer in inputs.pay.get("offers", ()))
    if len(offered) != len(places.wage_offers):
        refuse("RECORD_OPENED_CHANGED")
    readings = (
        (places.register_manifest, sums.get("manifest")),
        (places.register_pin, sums.get("pin")),
        (places.register_companies, sums.get("pub_register_company")),
        (places.activity_map, sums.get("activity_map")),
        (places.size_mapping, _file_sum(inputs.size_mapping)),
        (places.cell_catalogue, _file_sum(inputs.cell_catalogue)),
        *zip(places.wage_offers, offered, strict=True),
    )
    if any(found is None or named.get(place) != found for place, found in readings):
        refuse("RECORD_OPENED_CHANGED")
    groups = document["group_list"]
    if type(groups) is not list or groups[1] != inputs.groups.sha256:
        refuse("RECORD_OPENED_CHANGED")
