"""Link the four source feeds into the two tokenised tables."""

from collections.abc import Mapping
from pathlib import Path

from eii_custodian.conformance.models import NationalityList, RegisterMonth
from eii_custodian.linkage.assemble import Built, Resident, assemble
from eii_custodian.linkage.bundles import load_bundles
from eii_custodian.linkage.counts import count_linked, count_rejected, count_unlinked
from eii_custodian.linkage.dedup import Job
from eii_custodian.linkage.domains import require_employment_closed
from eii_custodian.linkage.guard import guard
from eii_custodian.linkage.link_report import LinkageReport
from eii_custodian.linkage.publish import write_outputs
from eii_custodian.linkage.refusals import LinkageRefusal, raise_closed
from eii_custodian.linkage.schemas import JOB_TABLE, RESIDENT_TABLE, linked_header
from eii_custodian.linkage.structure import check_structure
from eii_custodian.linkage.tokens import require_key

Row = dict[str, str]


def link(
    bundles: Mapping[str, Path],
    register_months: tuple[RegisterMonth, ...],
    link_key: bytes,
    output: Path,
    nationality_groups: NationalityList,
) -> LinkageReport:
    """Link four bundle folders and write the two tables plus the count report."""
    _require_fresh(output)
    require_key(link_key)
    loaded = load_bundles(bundles, link_key)
    check_structure(loaded, register_months, link_key)
    require_employment_closed(loaded.employment_spell, nationality_groups)
    built = assemble(loaded)
    job_header = linked_header(JOB_TABLE)
    resident_header = linked_header(RESIDENT_TABLE)
    job_rows, job_marks = _jobs(built)
    resident_rows, resident_marks = _residents(built)
    guard(
        job_header,
        job_rows,
        resident_header,
        resident_rows,
        loaded.seen_identifiers,
        loaded.registration_numbers,
        nationality_groups,
        job_marks,
        resident_marks,
    )
    report = LinkageReport(
        linked_job_months=count_linked(job_rows),
        linked_resident_months=count_linked(resident_rows),
        unlinked=count_unlinked(built.unlinked),
        merged_spells=built.merged_spells,
        combined_biweekly=built.combined_biweekly,
        deduplicated_rows=built.deduplicated_rows,
        rejected_identifiers=count_rejected(loaded.rejected_identifiers),
    )
    write_outputs(output, job_header, job_rows, resident_header, resident_rows, report)
    return report


def _jobs(built: Built) -> tuple[list[Row], tuple[frozenset[str], ...]]:
    paired = [
        (_job(job), mark) for job, mark in zip(built.jobs, built.job_marks, strict=True)
    ]
    paired.sort(
        key=lambda item: (
            item[0]["month"],
            item[0]["person_token"],
            item[0]["group_token"],
            item[0]["establishment_token"],
        )
    )
    return [row for row, _mark in paired], tuple(mark for _row, mark in paired)


def _residents(built: Built) -> tuple[list[Row], tuple[frozenset[str], ...]]:
    paired = [
        (_resident(row), mark)
        for row, mark in zip(built.residents, built.resident_marks, strict=True)
    ]
    paired.sort(key=lambda item: (item[0]["month"], item[0]["person_token"]))
    return [row for row, _mark in paired], tuple(mark for _row, mark in paired)


def _job(job: Job) -> Row:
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


def _resident(row: Resident) -> Row:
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
