"""Public activity shares lead; private counts divide only their remainder.

All inputs are handed values. This module opens and writes no files. The list
bytes belong only in the caller's vault, bound to its signed input record.
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence
from dataclasses import dataclass
from fractions import Fraction
from typing import cast

from eii_core.manifest import canonical_json
from eii_custodian.worldgen.calibration.declared import _SHA256, _parse_object
from eii_custodian.worldgen.calibration.further import _CATEGORY, FurtherTable
from eii_custodian.worldgen.calibration.groups import ConfirmedGroups, _mix_columns
from eii_custodian.worldgen.calibration.private_detail import _metadata
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant, require_grant
from eii_custodian.worldgen.calibration.selection import (
    CoverageGap,
    SelectionRequest,
    SourceChain,
)
from eii_custodian.worldgen.calibration.share_read import SUM_METHOD, share_chain
from eii_custodian.worldgen.calibration.table import _whole_ok
from eii_custodian.worldgen.calibration.values import (
    CalibrationError,
    WorkerGroups,
    _hidden,
    check_worker_groups,
)

_LIST_FIELDS = frozenset(
    {
        "codes",
        "qatari_code",
        "build",
        "declaration_sha256",
        "mix_sha256",
        "words_sha256",
    }
)


@dataclass(frozen=True, slots=True, repr=False)
class PublicShare:
    """A cited employee share, never an inferred subdivision.

    `chains` holds the chain of each source that the share was summed from or
    agrees with. A share whose own chain is a sum refuses without them, and no
    source is itself a sum.
    """

    activity: str
    qatari_share: Fraction
    population: str
    period: str
    measure: str
    chain: SourceChain
    chains: tuple[SourceChain, ...] = ()

    def __post_init__(self) -> None:
        if not _public_valid(self):
            raise CalibrationError("missing_calibration")

    def __repr__(self) -> str:
        return _hidden("PublicShare")

    def __str__(self) -> str:
        return _hidden("PublicShare")


def _public_valid(value: PublicShare) -> bool:
    return (
        type(value.qatari_share) is Fraction
        and 0 <= value.qatari_share <= 1
        and all(
            isinstance(text, str) and bool(text.strip()) and _encodable(text)
            for text in (value.activity, value.population, value.period, value.measure)
        )
        and _chain_valid(value.chain, value.period)
        and isinstance(value.chains, tuple)
        and all(_chain_valid(chain, value.period) for chain in value.chains)
        and all(chain.method != SUM_METHOD for chain in value.chains)
        and (
            share_chain(value.chains) == value.chain
            if value.chains
            else value.chain.method != SUM_METHOD
        )
    )


def _chain_valid(chain: SourceChain, period: str) -> bool:
    return (
        isinstance(chain, SourceChain)
        and all(isinstance(text, str) and _encodable(text) for text in chain._fields())
        and chain.complete()
        and chain.period == period
    )


def _encodable(text: str) -> bool:
    """Only Unicode that has an exact UTF-8 written form enters canonical bytes."""
    try:
        text.encode()
    except UnicodeError:
        return False
    return True


@dataclass(frozen=True, slots=True, repr=False)
class ActivityShare:
    """Weights and their public anchor, alongside an unjudged private check.

    A zero private total has no share: mix_share is then None, never an assumed
    zero. It is usable only when the public share leaves no remainder to divide.
    """

    activity: str
    groups: WorkerGroups
    public: PublicShare
    mix_share: Fraction | None

    def __repr__(self) -> str:
        return _hidden("ActivityShare")

    def __str__(self) -> str:
        return _hidden("ActivityShare")


@dataclass(frozen=True, slots=True, repr=False)
class WorkerGroupList:
    """The unchanging membership and private input identities of one build."""

    codes: tuple[str, ...]
    qatari_code: str
    build: str
    declaration_sha256: str
    mix_sha256: str
    words_sha256: str

    def __repr__(self) -> str:
        return _hidden("WorkerGroupList")

    def __str__(self) -> str:
        return _hidden("WorkerGroupList")


def _codes_valid(codes: tuple[str, ...], qatari_code: str) -> bool:
    return (
        isinstance(codes, tuple)
        and bool(codes)
        and all(
            isinstance(code, str)
            and _CATEGORY.fullmatch(code) is not None
            and code not in {"other", "international_visitors"}
            and not code.startswith("invented_")
            for code in codes
        )
        and codes == tuple(sorted(set(codes)))
        and isinstance(qatari_code, str)
        and qatari_code in codes
    )


def _counts(
    confirmed: ConfirmedGroups, mix: FurtherTable, *, period: str, population: str
) -> dict[str, dict[str, int]]:
    if mix.sha256 != confirmed.mix_sha256:
        raise CalibrationError("digest")
    names = _mix_columns(mix)
    gaps: list[CoverageGap] = []
    request = SelectionRequest(population, period, "employees", frozenset())
    if _metadata(mix, request, gaps) is None:
        raise CalibrationError(gaps[0].reason)
    if not _codes_valid(confirmed.codes, confirmed.qatari_code):
        raise CalibrationError("unmapped_category")
    counts: dict[str, dict[str, int]] = {}
    for row in mix.rows:
        code, activity, count = (
            row[names["category"]],
            row[names["activity"]],
            row[names["whole"]],
        )
        if code not in confirmed.codes:
            raise CalibrationError("unmapped_category")
        bucket = counts.setdefault(activity, {})
        if code in bucket:
            raise CalibrationError("one_row_per_cell")
        if not _whole_ok(count):
            raise CalibrationError("whole_numbers")
        bucket[code] = int(count)
    return counts


def _offers(
    public: Sequence[PublicShare],
    needed: tuple[str, ...],
    *,
    period: str,
    population: str,
) -> dict[str, PublicShare]:
    found: dict[str, PublicShare] = {}
    for offer in public:
        if offer.activity not in needed:
            continue
        if (
            not _public_valid(offer)
            or offer.activity in found
            or offer.activity == "*"
            or offer.population != population
            or offer.period != period
            or offer.measure != "employees"
        ):
            raise CalibrationError("missing_calibration")
        found[offer.activity] = offer
    if set(found) != set(needed):
        raise CalibrationError("missing_calibration")
    return found


def _activity(
    confirmed: ConfirmedGroups, counts: dict[str, int], offer: PublicShare
) -> ActivityShare:
    # Counts are employees; each ratio and weight is dimensionless.
    qatari_count = counts.get(confirmed.qatari_code, 0)
    total = sum(counts.values())
    non_qatari = total - qatari_count
    share = offer.qatari_share
    if share < 1 and non_qatari == 0:
        raise CalibrationError("missing_calibration")
    weights = tuple(
        share
        if code == confirmed.qatari_code
        else (1 - share) * Fraction(counts.get(code, 0), non_qatari)
        if non_qatari
        else Fraction(0)
        for code in confirmed.codes
    )
    body = {
        "activity": offer.activity,
        "declaration_sha256": confirmed.declaration_sha256,
        "mix_sha256": confirmed.mix_sha256,
        "words_sha256": confirmed.words_sha256,
        "chain": offer.chain._fields(),
        "population": offer.population,
        "period": offer.period,
        "measure": offer.measure,
        "codes": confirmed.codes,
        # Hex is exact and has no decimal integer-to-text conversion limit.
        "weights": tuple((hex(w.numerator), hex(w.denominator)) for w in weights),
    }
    groups = WorkerGroups(
        confirmed.codes,
        weights,
        hashlib.sha256(canonical_json(body).encode()).hexdigest(),
    )
    check_worker_groups(groups)
    return ActivityShare(
        offer.activity, groups, offer, Fraction(qatari_count, total) if total else None
    )


def activity_shares(
    confirmed: ConfirmedGroups,
    mix: FurtherTable,
    public: Sequence[PublicShare],
    needed_activities: Sequence[str],
    grant: SandboxGrant | None,
    *,
    period: str,
    population: str,
    needed_mounts: frozenset[str],
    needed_role: str,
) -> tuple[ActivityShare, ...]:
    """Ask for the grant before inspecting any handed calibration value."""
    require_grant(grant, needed_mounts=needed_mounts, needed_role=needed_role)
    failure: str | None = None
    try:
        counts = _counts(confirmed, mix, period=period, population=population)
        needed = tuple(sorted(set(needed_activities)))
        offers = _offers(public, needed, period=period, population=population)
        return tuple(
            _activity(confirmed, counts.get(activity, {}), offers[activity])
            for activity in needed
        )
    except CalibrationError as error:
        failure = str(error)
    # Raising after the handler also discards the private exception context.
    raise CalibrationError(failure)


def _list_valid(value: WorkerGroupList) -> bool:
    return (
        _codes_valid(value.codes, value.qatari_code)
        and isinstance(value.build, str)
        and bool(value.build.strip())
        and _encodable(value.build)
        and all(
            isinstance(digest, str) and _SHA256.fullmatch(digest) is not None
            for digest in (
                value.declaration_sha256,
                value.mix_sha256,
                value.words_sha256,
            )
        )
    )


def list_bytes(value: WorkerGroupList) -> bytes:
    """One canonical written form and one closing newline; write nothing."""
    if not _list_valid(value):
        raise CalibrationError("NATIONALITY_LIST_INVALID")
    return (
        canonical_json({name: getattr(value, name) for name in _LIST_FIELDS}) + "\n"
    ).encode()


def _read_list(data: bytes, expected_sha256: str, build: str) -> WorkerGroupList:
    if (
        not isinstance(data, bytes)
        or hashlib.sha256(data).hexdigest() != expected_sha256
    ):
        raise CalibrationError("NATIONALITY_LIST_INVALID")
    raw, fault = _parse_object(data)
    if fault is not None or raw is None or set(raw) != _LIST_FIELDS:
        raise CalibrationError("NATIONALITY_LIST_INVALID")
    if not isinstance(raw["codes"], list):
        raise CalibrationError("NATIONALITY_LIST_INVALID")
    # A closed shape and explicit types keep decoded JSON away from constructors.
    codes = raw["codes"]
    if not all(isinstance(code, str) for code in codes) or not all(
        isinstance(raw[name], str) for name in _LIST_FIELDS - {"codes"}
    ):
        raise CalibrationError("NATIONALITY_LIST_INVALID")
    value = WorkerGroupList(
        tuple(codes),
        cast(str, raw["qatari_code"]),
        cast(str, raw["build"]),
        cast(str, raw["declaration_sha256"]),
        cast(str, raw["mix_sha256"]),
        cast(str, raw["words_sha256"]),
    )
    if value.build != build or not _list_valid(value):
        raise CalibrationError("NATIONALITY_LIST_INVALID")
    return value


def read_list(data: bytes | None, expected_sha256: str, build: str) -> WorkerGroupList:
    """Validate handed bytes and build identity, with value-free refusals."""
    if data is None:
        raise CalibrationError("NATIONALITY_LIST_ABSENT")
    try:
        return _read_list(data, expected_sha256, build)
    except CalibrationError:
        pass
    raise CalibrationError("NATIONALITY_LIST_INVALID")
