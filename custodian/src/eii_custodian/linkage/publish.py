"""Write the two tables and the report only after the guard has passed."""

import csv
import json
import os
from collections.abc import Mapping, Sequence
from pathlib import Path

from eii_custodian.linkage.link_report import LinkageReport
from eii_custodian.linkage.refusals import LinkageRefusal, raise_closed, raise_named

Row = Mapping[str, str]
OUTPUT_NAMES = (
    "linked_job_month.csv",
    "linked_resident_month.csv",
    "linkage_report.json",
)


def write_outputs(
    output: Path,
    job_header: tuple[str, ...],
    job_rows: Sequence[Row],
    resident_header: tuple[str, ...],
    resident_rows: Sequence[Row],
    report: LinkageReport,
) -> None:
    """Stage the three files and publish them only as a complete set.

    Staging names are created exclusively. Publication never overwrites a
    name that is already there. On failure every path this call created is
    removed, and a file it did not create is left untouched. When one of
    those removals fails, the result is one closed IO_FAILURE. When every
    removal succeeds, the original closed refusal is kept.
    """
    reason = _make_directory(output)
    if reason:
        raise_named(reason)
    planned = (
        ("linked_job_month.csv", job_header, job_rows),
        ("linked_resident_month.csv", resident_header, resident_rows),
    )
    created: list[Path] = []
    caught: BaseException | None = None
    try:
        staged = _stage(output, planned, report, created)
        _publish(staged, created)
    except BaseException as error:
        caught = error
    if caught is None:
        return
    if _discard_created(created):
        raise_closed("IO_FAILURE")
    if isinstance(caught, LinkageRefusal):
        raise caught
    if isinstance(caught, OSError):
        raise_closed("IO_FAILURE")
    raise caught


def place_staged(source: Path, destination: Path) -> None:
    """Publish one staged file by a hard link. An existing name is left as it is."""
    reason = ""
    try:
        os.link(source, destination)
    except FileExistsError:
        reason = "OUTPUT_NOT_EMPTY"
    except OSError:
        reason = "IO_FAILURE"
    if reason:
        raise_named(reason)


def _make_directory(output: Path) -> str:
    try:
        output.mkdir(parents=True, exist_ok=True)
    except OSError:
        return "IO_FAILURE"
    return ""


def _stage(
    output: Path,
    planned: tuple[tuple[str, tuple[str, ...], Sequence[Row]], ...],
    report: LinkageReport,
    created: list[Path],
) -> list[Path]:
    staged: list[Path] = []
    for name, header, rows in planned:
        path = output / f".{name}.staging"
        _create_exclusive(path)
        created.append(path)
        staged.append(path)
        _write_csv(path, header, rows)
    report_path = output / ".linkage_report.json.staging"
    _create_exclusive(report_path)
    created.append(report_path)
    staged.append(report_path)
    report_path.write_text(_report_text(report), encoding="utf-8")
    return staged


def _publish(staged: Sequence[Path], created: list[Path]) -> None:
    for path in staged:
        final = path.with_name(path.name.removeprefix(".").removesuffix(".staging"))
        place_staged(path, final)
        created.append(final)
        path.unlink()
        created.remove(path)


def _create_exclusive(path: Path) -> None:
    reason = ""
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
    except FileExistsError:
        reason = "OUTPUT_NOT_EMPTY"
    except OSError:
        reason = "IO_FAILURE"
    else:
        os.close(descriptor)
        return
    raise_named(reason)


def _discard_created(created: Sequence[Path]) -> bool:
    """Remove only the paths this call created. Another writer's file stays.

    Every path is attempted. The return is true when any removal failed.
    """
    failed = False
    for path in created:
        try:
            path.unlink(missing_ok=True)
        except OSError:
            failed = True
    return failed


def _write_csv(path: Path, header: tuple[str, ...], rows: Sequence[Row]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=header, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow({name: row.get(name, "") for name in header})


def _report_text(report: LinkageReport) -> str:
    payload = {
        "combined_biweekly": report.combined_biweekly,
        "deduplicated_rows": report.deduplicated_rows,
        "linked_job_months": report.linked_job_months,
        "linked_resident_months": report.linked_resident_months,
        "merged_spells": report.merged_spells,
        "rejected_identifiers": report.rejected_identifiers,
        "unlinked": dict(report.unlinked),
    }
    return json.dumps(payload, indent=2, sort_keys=True) + "\n"
