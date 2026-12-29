"""The place of work of a job in a month, with its basis (decision 0138).

One row for each job and month of an employment feed, on the custodian side
alone. A row says in one of six closed words what is known about the place,
with source, method and version. Only two of the words carry a place that
wages may use. Nothing is drawn here and no gap is filled: what no source
supports stays without a place and is counted.

The rows come from the records of a feed, generated or handed in, so equal
feeds give equal tables. Every refusal is a closed word without a value.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from eii_custodian.worldgen.employment.inputs import WorldRefusal

RELIABLE = "registered_reliable"
SUPPORTED = "deployed_supported"
MODELLED = "modelled"
UNKNOWN = "unknown"
AMBIGUOUS = "ambiguous"
UNSUPPORTED = "unsupported"
BASES = (RELIABLE, SUPPORTED, MODELLED, UNKNOWN, AMBIGUOUS, UNSUPPORTED)
LOCATED = frozenset({RELIABLE, SUPPORTED})
WITH_CELL = LOCATED | {MODELLED}

AT_REGISTERED = "registered_address"
DEPLOYED = "deployed_elsewhere"
FLAGS = frozenset({AT_REGISTERED, DEPLOYED, UNKNOWN})
METHOD = "recorded_basis"
METHOD_VERSION = "v1"

REFUSALS = frozenset(
    {
        "place_basis",
        "place_cell",
        "place_doubled",
        "place_employer_absent",
        "place_job_absent",
        "place_missing",
        "place_modelled",
        "place_note",
        "place_origin",
        "place_support",
    }
)

# person, establishment, month
JobMonth = tuple[str, str, str]


class PlaceError(WorldRefusal):
    def __init__(self, code: str) -> None:
        super().__init__(code if code in REFUSALS else "place_basis")


class _Silent:
    __slots__ = ()

    def __repr__(self) -> str:
        return ""


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class SiteRecord(_Silent):
    """One place that a source of its own, or a model, gives to a job and month."""

    job: JobMonth
    cell: str
    source: str
    method: str
    version: str
    kind: Literal["supported", "modelled"]
    assumption: str = ""
    scenario: str = ""


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class PlaceRow(_Silent):
    job: JobMonth
    basis: str
    cell: str
    source: str
    method: str
    version: str
    assumption: str = ""
    scenario: str = ""


@dataclass(frozen=True, slots=True, repr=False, kw_only=True)
class PlaceInputs(_Silent):
    """What stands beside the feed: each employer's cell by month, and records."""

    employer_cells: Mapping[tuple[str, str], str]
    register_source: str
    employment_source: str
    sites: Sequence[SiteRecord] = ()


@dataclass(frozen=True, slots=True, repr=False)
class PlaceTable(_Silent):
    rows: tuple[PlaceRow, ...]
    counts: Mapping[str, int]


def job_months(records: Iterable[Mapping[str, str]]) -> dict[JobMonth, frozenset[str]]:
    """The flags of each job and month. Two spells of one month are one job."""
    found: dict[JobMonth, set[str]] = {}
    for row in records:
        key = (row["person_id"], row["establishment_id"], row["reference_month"])
        flag = row["worksite_basis"]
        if flag not in FLAGS:
            raise PlaceError("place_basis")
        found.setdefault(key, set()).add(flag)
    return {key: frozenset(flags) for key, flags in found.items()}


def place_table(
    records: Iterable[Mapping[str, str]], inputs: PlaceInputs
) -> PlaceTable:
    """One row for each job and month of the feed, checked before it is given."""
    jobs = job_months(records)
    supported: dict[JobMonth, list[SiteRecord]] = {}
    modelled: dict[JobMonth, list[SiteRecord]] = {}
    for site in inputs.sites:
        if site.job not in jobs:
            raise PlaceError("place_job_absent")
        if site.kind not in ("supported", "modelled"):
            raise PlaceError("place_basis")
        if not (site.cell and site.source and site.method and site.version):
            raise PlaceError("place_support")
        kept = supported if site.kind == "supported" else modelled
        kept.setdefault(site.job, []).append(site)
    rows = tuple(
        _place(job, jobs[job], supported.get(job, []), modelled.get(job, []), inputs)
        for job in sorted(jobs)
    )
    return check_places(rows, jobs, inputs)


def _place(
    job: JobMonth,
    flags: frozenset[str],
    supported: Sequence[SiteRecord],
    modelled: Sequence[SiteRecord],
    inputs: PlaceInputs,
) -> PlaceRow:
    own = _employer_cell(job, inputs)
    named = {site.cell for site in supported}
    if len(flags) > 1 or len(named) > 1:
        return _without(job, AMBIGUOUS, inputs)
    if flags == {AT_REGISTERED}:
        if named - {own}:
            return _without(job, AMBIGUOUS, inputs)
        if own:
            return PlaceRow(
                job=job,
                basis=RELIABLE,
                cell=own,
                source=inputs.register_source,
                method=METHOD,
                version=METHOD_VERSION,
            )
    elif flags == {DEPLOYED} and named:
        if own in named:
            return _without(job, AMBIGUOUS, inputs)
        return _from_record(job, SUPPORTED, supported)
    if modelled:
        if len({(site.cell, site.scenario) for site in modelled}) > 1:
            return _without(job, AMBIGUOUS, inputs)
        return _from_record(job, MODELLED, modelled)
    return _without(job, UNKNOWN if flags == {UNKNOWN} else UNSUPPORTED, inputs)


def _employer_cell(job: JobMonth, inputs: PlaceInputs) -> str:
    _person, employer, month = job
    if (employer, month) not in inputs.employer_cells:
        raise PlaceError("place_employer_absent")
    return inputs.employer_cells[employer, month]


def _from_record(job: JobMonth, basis: str, sites: Sequence[SiteRecord]) -> PlaceRow:
    # Records that name one place may differ in source: the first by name stands.
    site = min(sites, key=lambda s: (s.source, s.method, s.version, s.assumption))
    return PlaceRow(
        job=job,
        basis=basis,
        cell=site.cell,
        source=site.source,
        method=site.method,
        version=site.version,
        assumption=site.assumption,
        scenario=site.scenario,
    )


def _without(job: JobMonth, basis: str, inputs: PlaceInputs) -> PlaceRow:
    return PlaceRow(
        job=job,
        basis=basis,
        cell="",
        source=inputs.employment_source,
        method=METHOD,
        version=METHOD_VERSION,
    )


def check_places(
    rows: Sequence[PlaceRow],
    jobs: Mapping[JobMonth, frozenset[str]],
    inputs: PlaceInputs,
) -> PlaceTable:
    """Refuse a table, made here or handed in, that breaks one rule."""
    seen: set[JobMonth] = set()
    support = {
        (site.job, site.cell, site.source, site.method, site.version)
        for site in inputs.sites
        if site.kind == "supported"
    }
    for row in rows:
        if row.job not in jobs:
            raise PlaceError("place_job_absent")
        if row.job in seen:
            raise PlaceError("place_doubled")
        seen.add(row.job)
        _check_row(row, jobs[row.job], support, inputs)
    if len(seen) != len(jobs):
        raise PlaceError("place_missing")
    counts = Counter(row.basis for row in rows)
    return PlaceTable(
        tuple(sorted(rows, key=lambda row: row.job)),
        {basis: counts[basis] for basis in BASES},
    )


def _check_row(
    row: PlaceRow,
    flags: frozenset[str],
    support: set[tuple[JobMonth, str, str, str, str]],
    inputs: PlaceInputs,
) -> None:
    if row.basis not in BASES:
        raise PlaceError("place_basis")
    if not (row.source and row.method and row.version):
        raise PlaceError("place_origin")
    if bool(row.cell) != (row.basis in WITH_CELL):
        raise PlaceError("place_cell")
    noted = (bool(row.assumption), bool(row.scenario))
    if noted != ((True, True) if row.basis == MODELLED else (False, False)):
        raise PlaceError("place_note")
    own = _employer_cell(row.job, inputs)
    if row.basis == RELIABLE and (flags != {AT_REGISTERED} or row.cell != own):
        raise PlaceError("place_support")
    if row.basis == SUPPORTED:
        named = (row.job, row.cell, row.source, row.method, row.version)
        if flags != {DEPLOYED} or row.cell == own or named not in support:
            raise PlaceError("place_support")


def first_world(table: PlaceTable) -> PlaceTable:
    """The first world holds no modelled place until a later decision."""
    if any(row.basis == MODELLED for row in table.rows):
        raise PlaceError("place_modelled")
    return table


def wage_places(table: PlaceTable, paid: Sequence[JobMonth]) -> dict[JobMonth, str]:
    """The place of each paid job and month that wages by place may use.

    Every other paid job stays out and is counted by its word in the table.
    """
    if len(set(paid)) != len(paid):
        raise PlaceError("place_doubled")
    rows = {row.job: row for row in table.rows}
    if not rows.keys() >= set(paid):
        raise PlaceError("place_missing")
    return {job: rows[job].cell for job in paid if rows[job].basis in LOCATED}
