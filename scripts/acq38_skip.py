"""Restrict an already parsed ACQ38 outcome using independently bound inputs."""

from __future__ import annotations

from collections.abc import Mapping
from typing import TypedDict

from eii_custodian.publicdata.benchmarks import config
from eii_custodian.publicdata.benchmarks.contracts import TABLES
from eii_custodian.publicdata.benchmarks.fetch import CAPTURE_BEFORE_SKIP
from eii_custodian.publicdata.fetch.allowlist import host_of
from eii_custodian.publicdata.fetch.build import BuildOutcome
from eii_custodian.publicdata.fetch.certificate_pins import (
    Capture,
    Pin,
    admit_capture,
    validate_pin,
)
from eii_custodian.publicdata.fetch.registry import Entry
from eii_custodian.publicdata.fetch.report import skip_line
from eii_custodian.publicdata.fetch.snapshots import Snapshot, utc

_PENDING = "benchmark_metadata_unconfirmed"


class CaptureInputs(TypedDict):
    """Independent writer inputs, never inferred from log lines or current storage.

    Pins are the resolved non-null map. For a pinned key, an explicit None
    records checked absence. A missing observation proves nothing.
    """

    pins: dict[str, Pin]
    held: dict[str, tuple[Capture, Snapshot] | None]


def _route(entry: Entry, inputs: CaptureInputs) -> str:
    key = entry.key
    pins, held = inputs["pins"], inputs["held"]
    if not held.keys() <= pins.keys() <= CAPTURE_BEFORE_SKIP:
        raise ValueError("retained_log_skip")
    if key not in pins:
        return "no_pinned_host"

    pin = pins[key]
    validate_pin(host_of(entry.landing_url), pin)
    observation = held[key]
    if observation is None:
        return "tried_absent"

    capture, snapshot = observation
    response, evidence = admit_capture(capture, entry.landing_url)
    stamp = snapshot.sidecar["retrieved_utc"]
    utc(stamp)
    expected = dict(
        evidence, source_id=key, key=key, retrieved_utc=stamp, bytes=len(response.body)
    )
    if (
        capture.pin != pin
        or snapshot.sha256 != capture.sha256
        or snapshot.path.parent.parent.parts[-2:] != (key, "held")
        or snapshot.sidecar != expected
    ):
        raise ValueError("retained_log_skip")
    return "captured_pending_confirmation"


def _matches(
    entry: Entry, line: str, policy: config.Policy, inputs: CaptureInputs | None
) -> bool:
    key = entry.key
    if not (
        key == entry.source_id == policy.source_id
        and key in CAPTURE_BEFORE_SKIP
        and inputs is not None
    ):
        return False

    route = _route(entry, inputs)
    if policy.confirmed:
        return (
            not entry.skip_reason
            and policy.access == "visitor"
            and route == "tried_absent"
            and any(
                line == skip_line(key, reason, capture_route=route)
                for reason in ("network_exhausted", "access_obstacle")
            )
        )
    return line == skip_line(key, _PENDING, capture_route=route)


def admit_skips(
    entries: tuple[Entry, ...], outcome: BuildOutcome, inputs: CaptureInputs | None
) -> BuildOutcome:
    """Intersect the inner grammar with the writer's policy before assembly."""
    registry = {entry.key: entry for entry in entries}
    policies = None
    try:
        for line in outcome.lines:
            if not line.startswith("SKIP "):
                continue
            key = line.split(" ", 2)[1]
            entry = registry[key]
            if (
                entry.source_id not in TABLES
                and key not in TABLES
                and entry.skip_reason != _PENDING
            ):
                continue
            if policies is None:
                policies = config.load_policies()
            if not _matches(entry, line, policies[key], inputs):
                raise ValueError("retained_log_skip")
    except (AttributeError, KeyError, TypeError, ValueError):
        raise ValueError("retained_log_skip") from None
    return outcome


def check_binding(record: object, expected: object) -> None:
    """Compare independent commitments only. A match grants no SKIP exception."""
    names = ("ordinal_convention", "digest_convention", "writer", "key")
    hashes = ("digest", "policy_sha256", "evidence_sha256")
    fields = {"ordinal", *names, *hashes}

    def valid(item: Mapping[str, object]) -> bool:
        ordinal = item.get("ordinal")
        return (
            item.keys() == fields
            and type(ordinal) is int
            and ordinal >= 0
            and all(isinstance(v := item[k], str) and v.strip() for k in names)
            and all(
                isinstance(v := item[k], str) and config.digest_ok(v) for k in hashes
            )
        )

    if not (
        isinstance(record, Mapping)
        and isinstance(expected, Mapping)
        and valid(record)
        and valid(expected)
        and all(record[k] == expected[k] for k in fields)
    ):
        raise ValueError("admission_skip_unbound")
