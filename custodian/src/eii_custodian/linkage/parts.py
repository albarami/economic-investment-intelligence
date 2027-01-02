"""Join the four feeds in parts of one month and one range of the person token."""

from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path

from eii_custodian.conformance.models import NationalityList, RegisterMonth
from eii_custodian.linkage.assemble import Built, Resident, assemble
from eii_custodian.linkage.bundles import (
    _NAMESPACE,
    FEEDS,
    Loaded,
    Row,
    _digest,
    _fields,
    _Intake,
    _registration_months,
    _shared_entities,
    _slots,
    _tokenize,
    iter_rows,
    verify_bundles,
)
from eii_custodian.linkage.counts import (
    UNLINKED_REASONS,
    count_linked,
    count_rejected,
    count_unlinked,
)
from eii_custodian.linkage.dedup import Job
from eii_custodian.linkage.domains import require_employment_closed
from eii_custodian.linkage.guard import (
    Seen,
    check_headers,
    guard_rows,
    refuse_doubled,
    seen_forms,
)
from eii_custodian.linkage.link_report import LinkageReport
from eii_custodian.linkage.publish import write_outputs
from eii_custodian.linkage.refusals import LinkageRefusal, raise_closed
from eii_custodian.linkage.rows_on_disk import RowStore
from eii_custodian.linkage.schemas import JOB_TABLE, RESIDENT_TABLE, linked_header
from eii_custodian.linkage.structure import check_structure, month_of
from eii_custodian.linkage.tokens import keyed_token, require_key

# The rows of the three big tables that one part holds, about.
ROWS_IN_PART = 65536
TOKEN_BITS = 256
HELD_TABLES = frozenset({"legal_entity", "establishment", "salary_file"})
BIG_TABLES = ("employment_spell", "salary_record", "residence")
SKIP_TABLES = frozenset({"establishment_activity"})
Part = tuple[str, int]


def range_count(rows: int, limit: int) -> int:
    """How many token ranges follow from the counted rows and the part limit."""
    if rows <= 0 or limit <= 0:
        return 1
    return (rows + limit - 1) // limit


def part_index(person_token: str, ranges: int) -> int:
    """The range of one person token among ``ranges`` ranges."""
    if ranges <= 1:
        return 0
    return int(person_token, 16) * ranges // (1 << TOKEN_BITS)


@dataclass
class _Walk:
    intake: _Intake
    kept: dict[str, list[Row]] = field(default_factory=lambda: defaultdict(list))
    shared: frozenset[tuple[str, str]] = frozenset()
    file_absent: int = 0
    counted: Counter[str] = field(default_factory=Counter)
    files: dict[str, Row] = field(default_factory=dict)
    identifiers: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))
    row_counts: Counter[str] = field(default_factory=Counter)


def link_in_parts(
    bundles: Mapping[str, Path],
    register_months: tuple[RegisterMonth, ...],
    link_key: bytes,
    output: Path,
    nationality_groups: NationalityList,
    rows_in_part: int = ROWS_IN_PART,
    *,
    work_parent: Path,
) -> LinkageReport:
    """Link the four feeds in parts and write the same three files as today."""
    _require_fresh(output)
    require_key(link_key)
    checked = verify_bundles(bundles)
    walk = _first_walk(checked, link_key)
    seen = seen_forms(frozenset(walk.intake.seen), frozenset(walk.intake.registrations))
    store = RowStore(
        work_parent, apart_from=tuple(bundles[c] for c in FEEDS), seen=seen
    )
    caught: BaseException | None = None
    report: LinkageReport | None = None
    try:
        report = _run(
            register_months,
            link_key,
            output,
            nationality_groups,
            rows_in_part,
            store,
            checked,
            walk,
            seen,
        )
    except BaseException as error:
        caught = error
    removed = store.remove()
    if caught is not None and not isinstance(caught, Exception):
        raise caught  # an interruption of the caller keeps its own name
    if not removed:
        raise_closed("IO_FAILURE")
    if caught is not None:
        raise caught
    if report is None:
        raise_closed("IO_FAILURE")
    return report


def _require_fresh(output: Path) -> None:
    """Refuse a folder that already holds any entry, before any input is read."""
    if not output.exists():
        return
    failed = False
    try:
        occupied = any(True for _entry in output.iterdir())
    except OSError:
        failed = True
        occupied = False
    if failed:
        raise_closed("IO_FAILURE")
    if occupied:
        raise LinkageRefusal("OUTPUT_NOT_EMPTY")


def _run(
    register_months: tuple[RegisterMonth, ...],
    link_key: bytes,
    output: Path,
    nationality_groups: NationalityList,
    rows_in_part: int,
    store: RowStore,
    checked: Sequence[tuple[str, Path, str]],
    walk: _Walk,
    seen: Seen,
) -> LinkageReport:
    """Keep the stage order while no assembled part outlives its own call."""
    _registration_months(tuple(walk.kept["establishment"]))
    loaded = _tokenized_register(walk, link_key)
    check_structure(loaded, register_months, link_key)
    register = _by_month(loaded)
    _second_walk(checked, walk, link_key, store)
    parts = _split_ranges(store, register, walk.counted, rows_in_part)
    for month, index in parts:
        _closed_part(store, month, index, nationality_groups)
    job_header, resident_header = (
        linked_header(JOB_TABLE),
        linked_header(RESIDENT_TABLE),
    )
    totals = _assemble_parts(
        store,
        parts,
        register,
        loaded,
        seen,
        nationality_groups,
        (job_header, resident_header),
    )
    for month, index in parts:
        refuse_doubled(
            tuple(store.rows(JOB_TABLE, month, index)),
            tuple(store.rows(RESIDENT_TABLE, month, index)),
        )
    report = _report(totals, loaded.rejected_identifiers, walk.file_absent)
    write_outputs(
        output,
        job_header,
        _written(store, JOB_TABLE, parts),
        resident_header,
        _written(store, RESIDENT_TABLE, parts),
        report,
        before_publish=lambda: _release(store),
    )
    return report


def _closed_part(
    store: RowStore, month: str, index: int, nationality_groups: NationalityList
) -> None:
    require_employment_closed(
        tuple(store.rows("employment_spell", month, index)), nationality_groups
    )


def _release(store: RowStore) -> None:
    if not store.remove():
        raise_closed("IO_FAILURE")


def _first_walk(checked: Sequence[tuple[str, Path, str]], link_key: bytes) -> _Walk:
    walk = _Walk(_Intake(set(), set(), 0))
    for name, path, _hash in checked:
        if name in SKIP_TABLES:
            for _row in iter_rows(path):
                walk.row_counts[name] += 1
            continue
        if name == "establishment":
            raw = tuple(iter_rows(path))
            walk.shared = _shared_entities(raw, link_key)
            rows: Iterable[Row] = raw
        else:
            rows = iter_rows(path)
        for source in rows:
            walk.row_counts[name] += 1
            row = dict(source)
            if not _fields(walk.intake, name, row):
                continue
            for field_name, kind in _slots(name, row):
                value = row.get(field_name, "")
                if value:
                    walk.identifiers[kind].add(value)
            if name in HELD_TABLES:
                walk.kept[name].append(row)
                if name == "salary_file":
                    walk.files[row["file_id"]] = row
                continue
            month = _row_month(name, row, walk.files)
            if month is None:
                walk.file_absent += 1
                continue
            walk.counted[month] += 1
    return walk


def _second_walk(
    checked: Sequence[tuple[str, Path, str]],
    walk: _Walk,
    link_key: bytes,
    store: RowStore,
) -> None:
    """Rehash every admitted file before writing; compare every table's row count."""
    for _name, path, digest in checked:
        if _digest(path) != digest:
            raise LinkageRefusal("HASH_MISMATCH")
    intake = _Intake(set(), set(), 0)
    for name, path, _digest_before in checked:
        count = 0
        for source in iter_rows(path):
            count += 1
            if name not in BIG_TABLES:
                continue
            row = dict(source)
            if not _fields(intake, name, row):
                continue
            month = _row_month(name, row, walk.files)
            if month is not None:
                store.append(name, month, None, _token_row(name, row, link_key))
        if count != walk.row_counts[name]:
            raise_closed("IO_FAILURE")
    store.flush()


def _token_row(table: str, row: Row, link_key: bytes) -> Row:
    replaced = dict(row)
    for field_name, kind in _slots(table, replaced):
        canonical = replaced.get(field_name, "")
        if not canonical:
            continue
        replaced[field_name] = keyed_token(link_key, _NAMESPACE[kind], canonical)
    replaced.pop("registration_number", None)
    return replaced


def _row_month(table: str, row: Row, files: Mapping[str, Row]) -> str | None:
    """The month of one row; none for a pay row whose file does not exist."""
    if table == "employment_spell":
        return row["reference_month"]
    if table == "residence":
        return row["as_of_date"][:7]
    file = files.get(row["file_id"])
    return None if file is None else file["salary_month"]


def _tokenized_register(walk: _Walk, link_key: bytes) -> Loaded:
    kept = {
        "legal_entity": tuple(walk.kept["legal_entity"]),
        "establishment": tuple(walk.kept["establishment"]),
        "salary_file": tuple(walk.kept["salary_file"]),
        "employment_spell": (),
        "salary_record": (),
        "residence": (),
    }
    tie, fallback = _tokenize(kept, link_key, walk.identifiers)
    return Loaded(
        legal_entity=kept["legal_entity"],
        establishment=kept["establishment"],
        employment_spell=(),
        salary_file=kept["salary_file"],
        salary_record=(),
        residence=(),
        seen_identifiers=frozenset(item for item in walk.intake.seen if item),
        registration_numbers=frozenset(
            item for item in walk.intake.registrations if item
        ),
        rejected_identifiers=walk.intake.rejected,
        tie=tie,
        fallback_group=fallback,
        shared_entities=walk.shared,
    )


def _by_month(loaded: Loaded) -> dict[str, Loaded]:
    """The register and the pay files of each month, without the big tables."""
    legal: dict[str, list[Row]] = defaultdict(list)
    sites: dict[str, list[Row]] = defaultdict(list)
    files: dict[str, list[Row]] = defaultdict(list)
    shared: dict[str, set[tuple[str, str]]] = defaultdict(set)
    for row in loaded.legal_entity:
        legal[month_of(row["as_of_date"])].append(row)
    for row in loaded.establishment:
        sites[month_of(row["as_of_date"])].append(row)
    for row in loaded.salary_file:
        files[row["salary_month"]].append(row)
    for month, entity in loaded.shared_entities:
        shared[month].add((month, entity))
    return {
        month: replace(
            loaded,
            legal_entity=tuple(legal[month]),
            establishment=tuple(sites[month]),
            salary_file=tuple(files[month]),
            shared_entities=frozenset(shared[month]),
        )
        for month in legal.keys() | sites.keys() | files.keys()
    }


def _split_ranges(
    store: RowStore,
    register: Mapping[str, Loaded],
    counted: Mapping[str, int],
    rows_in_part: int,
) -> list[Part]:
    """Cut each month by its own count. A month without a big row is one part."""
    # Equal table keys share a month and person token, so always share a part.
    parts: list[Part] = []
    for month in sorted(register.keys() | counted.keys()):
        ranges = range_count(counted.get(month, 0), rows_in_part)
        parts.extend((month, index) for index in range(ranges))
        for table in BIG_TABLES:
            for row in store.rows(table, month, None):
                index = part_index(row["person_id"], ranges)
                store.append(table, month, index, row)
            store.flush()
            store.drop(table, month, None)
    return parts


@dataclass
class _Totals:
    jobs: int = 0
    residents: int = 0
    merged_spells: int = 0
    combined_biweekly: int = 0
    deduplicated_rows: int = 0
    unlinked: dict[str, int] = field(
        default_factory=lambda: dict.fromkeys(UNLINKED_REASONS, 0)
    )


def _totals_of(built: Built) -> _Totals:
    return _Totals(
        jobs=count_linked(built.jobs),
        residents=count_linked(built.residents),
        merged_spells=built.merged_spells,
        combined_biweekly=built.combined_biweekly,
        deduplicated_rows=built.deduplicated_rows,
        unlinked=dict(built.unlinked),
    )


@dataclass
class _HeldFault:
    # Keep only the word. A traceback would keep the rows of an earlier part alive.
    reason: str = ""


def _assemble_parts(
    store: RowStore,
    parts: Sequence[Part],
    register: Mapping[str, Loaded],
    loaded: Loaded,
    seen: Seen,
    nationality_groups: NationalityList,
    headers: tuple[tuple[str, ...], tuple[str, ...]],
) -> _Totals:
    totals = _Totals()
    held = _HeldFault()
    try:
        check_headers(*headers)
    except LinkageRefusal as error:
        held.reason = error.reason
    nothing = replace(loaded, legal_entity=(), establishment=(), salary_file=())
    for month, index in parts:
        _add_totals(
            totals,
            _one_part(
                store,
                month,
                index,
                register.get(month, nothing),
                seen,
                nationality_groups,
                held,
            ),
        )
    if held.reason:
        raise LinkageRefusal(held.reason)
    return totals


def _one_part(
    store: RowStore,
    month: str,
    index: int,
    register: Loaded,
    seen: Seen,
    nationality_groups: NationalityList,
    held: _HeldFault,
) -> _Totals:
    """Read, assemble and guard one part; only totals live into the next call."""
    spells, records, homes = (
        tuple(store.rows(table, month, index)) for table in BIG_TABLES
    )
    built = assemble(
        replace(
            register, employment_spell=spells, salary_record=records, residence=homes
        )
    )
    jobs, residents = _sorted_jobs(built), _sorted_residents(built)
    try:
        guard_rows(
            JOB_TABLE,
            tuple(row for row, _mark in jobs),
            seen,
            nationality_groups,
            tuple(mark for _row, mark in jobs),
        )
        guard_rows(
            RESIDENT_TABLE,
            tuple(row for row, _mark in residents),
            seen,
            nationality_groups,
            tuple(mark for _row, mark in residents),
        )
    except LinkageRefusal as error:
        if not held.reason:
            held.reason = error.reason
    if not held.reason:
        for table, paired in ((JOB_TABLE, jobs), (RESIDENT_TABLE, residents)):
            for row, _mark in paired:
                store.append(table, month, index, row)
        store.flush()
    for table in BIG_TABLES:
        store.drop(table, month, index)
    return _totals_of(built)


def _add_totals(total: _Totals, part: _Totals) -> None:
    total.jobs += part.jobs
    total.residents += part.residents
    total.merged_spells += part.merged_spells
    total.combined_biweekly += part.combined_biweekly
    total.deduplicated_rows += part.deduplicated_rows
    for reason, count in part.unlinked.items():
        total.unlinked[reason] = total.unlinked.get(reason, 0) + count


def _job_row(job: Job) -> Row:
    return {
        "month": job.month,
        "person_token": job.person,
        "group_token": job.group_id,
        "legal_entity_token": job.legal_entity,
        "establishment_token": job.establishment,
        "registered_cell": job.cell,
        "occupation_code": job.occupation,
        "nationality_group": job.nationality,
        "net_salary": job.net_text,
        "basic_salary": job.basic_text,
        "extra_income": job.extra_text,
        "deductions": job.deductions_text,
        "working_days": job.days_text,
        "wage_status": "linked" if job.has_wage else "no_wage",
    }


def _resident_row(row: Resident) -> Row:
    return {
        "month": row.month,
        "person_token": row.person,
        "residence_cell": row.cell,
        "cell_status": row.cell_status,
        "housing_class": row.housing_class,
        "group_token": row.group_id,
        "establishment_token": row.establishment,
        "net_salary": row.net_text,
    }


def _sorted_jobs(built: Built) -> list[tuple[Row, frozenset[str]]]:
    paired = [
        (_job_row(job), mark)
        for job, mark in zip(built.jobs, built.job_marks, strict=True)
    ]
    paired.sort(
        key=lambda item: (
            item[0]["month"],
            item[0]["person_token"],
            item[0]["group_token"],
            item[0]["establishment_token"],
        )
    )
    return paired


def _sorted_residents(built: Built) -> list[tuple[Row, frozenset[str]]]:
    paired = [
        (_resident_row(row), mark)
        for row, mark in zip(built.residents, built.resident_marks, strict=True)
    ]
    paired.sort(key=lambda item: (item[0]["month"], item[0]["person_token"]))
    return paired


def _report(totals: _Totals, rejected: int, file_absent: int) -> LinkageReport:
    unlinked = dict(totals.unlinked)
    unlinked["WAGE_FILE_ABSENT"] = unlinked.get("WAGE_FILE_ABSENT", 0) + file_absent
    return LinkageReport(
        linked_job_months=totals.jobs,
        linked_resident_months=totals.residents,
        unlinked=count_unlinked(unlinked),
        merged_spells=totals.merged_spells,
        combined_biweekly=totals.combined_biweekly,
        deduplicated_rows=totals.deduplicated_rows,
        rejected_identifiers=count_rejected(rejected),
    )


def _written(store: RowStore, table: str, parts: Sequence[Part]) -> Iterator[Row]:
    for month, index in parts:
        yield from store.rows(table, month, index)
        store.drop(table, month, index)
