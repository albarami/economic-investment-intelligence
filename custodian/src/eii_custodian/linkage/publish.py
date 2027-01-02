"""Write the two tables and the report only after the guard has passed."""

import csv
import json
import os
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import TextIO

from eii_custodian.linkage.link_report import LinkageReport
from eii_custodian.linkage.refusals import LinkageRefusal, raise_closed, raise_named
from eii_custodian.release.work_folder import identity_of

Row = Mapping[str, str]
OUTPUT_NAMES = (
    "linked_job_month.csv",
    "linked_resident_month.csv",
    "linkage_report.json",
)


@dataclass(frozen=True)
class _Created:
    path: Path
    identity: tuple[int, int]
    keeper: int


def _stands(created: _Created) -> bool:
    try:
        return identity_of(created.path.lstat()) == created.identity
    except FileNotFoundError:
        return False


def write_outputs(
    output: Path,
    job_header: tuple[str, ...],
    job_rows: Iterable[Row],
    resident_header: tuple[str, ...],
    resident_rows: Iterable[Row],
    report: LinkageReport,
    *,
    before_publish: Callable[[], None] | None = None,
) -> None:
    """Stage the three files and publish them only as a complete set.

    Staging names are created exclusively. Publication never overwrites a
    name that is already there. On failure every path this call created is
    removed, and a file it did not create is left untouched. When one of
    those removals fails, the result is one closed IO_FAILURE. When every
    removal succeeds, the original closed refusal is kept. Each file is held
    open until the end, so that no other file can take its identity; when one
    of these handles cannot be closed, the set is taken back too.
    """
    reason = _make_directory(output)
    if reason:
        raise_named(reason)
    planned = (
        ("linked_job_month.csv", job_header, job_rows),
        ("linked_resident_month.csv", resident_header, resident_rows),
    )
    created: list[_Created] = []
    caught: BaseException | None = None
    try:
        staged = _stage(output, planned, report, created)
        if before_publish is not None:
            before_publish()
        _publish(staged, created)
    except BaseException as error:
        caught = error
    taken_back = caught is not None
    failed = discard_created(created) if taken_back else False
    for keeper in dict.fromkeys(item.keeper for item in created):
        try:
            os.close(keeper)
        except OSError:
            failed = True
            if not taken_back:
                taken_back = True
                discard_created(created)
    if failed:
        raise_closed("IO_FAILURE")
    if caught is None:
        return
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
    planned: tuple[tuple[str, tuple[str, ...], Iterable[Row]], ...],
    report: LinkageReport,
    created: list[_Created],
) -> list[_Created]:
    staged: list[_Created] = []
    for name, header, rows in planned:
        path = output / f".{name}.staging"
        made = _create_exclusive(path)
        created.append(made)
        staged.append(made)
        _write_csv(made, header, rows)
    report_path = output / ".linkage_report.json.staging"
    made = _create_exclusive(report_path)
    created.append(made)
    staged.append(made)
    with _open_kept(made) as handle:
        handle.write(_report_text(report))
    return staged


def _publish(staged: Sequence[_Created], created: list[_Created]) -> None:
    for made in staged:
        path = made.path
        if not _stands(made):
            raise_closed("IO_FAILURE")
        final = path.with_name(path.name.removeprefix(".").removesuffix(".staging"))
        published = _Created(final, made.identity, made.keeper)
        created.append(published)
        place_staged(path, final)
        if not _stands(published) or not _stands(made):
            raise_closed("IO_FAILURE")
        path.unlink()


def _create_exclusive(path: Path) -> _Created:
    reason = ""
    descriptor = -1
    try:
        descriptor = os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o644)
        return _Created(path, identity_of(os.fstat(descriptor)), descriptor)
    except FileExistsError:
        reason = "OUTPUT_NOT_EMPTY"
    except OSError:
        reason = "IO_FAILURE"
    if descriptor >= 0:  # made, but not asked for its identity: asked once more
        try:
            if identity_of(os.fstat(descriptor)) == identity_of(path.lstat()):
                path.unlink()
        except OSError:
            reason = "IO_FAILURE"
        try:
            os.close(descriptor)
        except OSError:
            reason = "IO_FAILURE"
    raise_named(reason)


def discard_created(created: Sequence[_Created]) -> bool:
    """Try every removal, only while its name still shows our held identity."""
    failed = False
    for item in created:
        try:
            if _stands(item):
                item.path.unlink()
        except OSError:
            failed = True
    return failed


def _open_kept(made: _Created) -> TextIO:
    """Write into the file this call made, whatever stands at its name by now."""
    return os.fdopen(os.dup(made.keeper), "w", encoding="utf-8", newline="")


def _write_csv(made: _Created, header: tuple[str, ...], rows: Iterable[Row]) -> None:
    with _open_kept(made) as handle:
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
