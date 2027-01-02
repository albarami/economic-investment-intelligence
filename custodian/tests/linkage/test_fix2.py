"""Plants for S4-T03 fix pass 2. The guard's exemption limit and closed IO."""

import os
from pathlib import Path

import pytest
from fix1_support import (
    JOB_HEADER,
    RESIDENT_HEADER,
    WORKER_NATIONALITIES,
    _job,
    _no_output,
    _quiet,
)
from linkage_fixtures import INVENTED_LINK_KEY, link_work, one_establishment_world

from eii_custodian.linkage import LinkageRefusal, guard, link
from eii_custodian.linkage.link_report import LinkageReport
from eii_custodian.linkage.publish import OUTPUT_NAMES, write_outputs

_OTHER_TOKEN = "cd" * 32
_MARKER_NATIONALITY = "invented_group_alpha"


def _report() -> LinkageReport:
    return LinkageReport(0, 0, (), 0, 0, 0, 0)


def _published_absent(path: Path) -> None:
    for name in OUTPUT_NAMES:
        assert not (path / name).exists()
        assert not (path / f".{name}.staging").exists()


def test_forged_nationality_mark_does_not_exempt_a_registration() -> None:
    """An allowed nationality equal to a registration refuses despite a forged mark."""
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            JOB_HEADER,
            [_job(nationality_group=_MARKER_NATIONALITY)],
            RESIDENT_HEADER,
            [],
            frozenset(),
            frozenset({_MARKER_NATIONALITY}),
            WORKER_NATIONALITIES,
            (frozenset({"nationality_group"}),),
        )
    assert caught.value.reason == "RAW_IDENTIFIER"


def test_forged_token_mark_does_not_exempt_a_registration() -> None:
    """A token equal to a registration refuses despite a forged mark on that column."""
    with pytest.raises(LinkageRefusal) as caught:
        guard(
            JOB_HEADER,
            [_job(person_token=_OTHER_TOKEN)],
            RESIDENT_HEADER,
            [],
            frozenset(),
            frozenset({_OTHER_TOKEN}),
            WORKER_NATIONALITIES,
            (frozenset({"person_token"}),),
        )
    assert caught.value.reason == "RAW_IDENTIFIER"


def test_manifest_resolve_failure_is_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An OSError from resolving a manifest is IO_FAILURE and names no path."""
    root = tmp_path / "SYN-RESOLVE-MANIFEST"
    bundles, structure = one_establishment_world(root)
    real = Path.resolve

    def fail(self: Path, strict: bool = False) -> Path:
        if self.name == "feed_manifest.json":
            raise OSError(13, "denied", str(root / "SYN-RESOLVE-MANIFEST"))
        return real(self, strict)

    monkeypatch.setattr(Path, "resolve", fail)
    output = tmp_path / "out"
    with pytest.raises(LinkageRefusal) as caught:
        link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            work_parent=link_work(output),
        )
    assert caught.value.reason == "IO_FAILURE"
    _quiet(caught.value, "SYN-RESOLVE-MANIFEST")
    _no_output(output)


def test_table_resolve_failure_is_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An OSError from resolving a table is IO_FAILURE and names no path."""
    root = tmp_path / "SYN-RESOLVE-TABLE"
    bundles, structure = one_establishment_world(root)
    real = Path.resolve

    def fail(self: Path, strict: bool = False) -> Path:
        if self.suffix == ".csv":
            raise OSError(13, "denied", str(root / "SYN-RESOLVE-TABLE"))
        return real(self, strict)

    monkeypatch.setattr(Path, "resolve", fail)
    output = tmp_path / "out"
    with pytest.raises(LinkageRefusal) as caught:
        link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            work_parent=link_work(output),
        )
    assert caught.value.reason == "IO_FAILURE"
    _quiet(caught.value, "SYN-RESOLVE-TABLE")
    _no_output(output)


def test_output_iterdir_failure_is_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An OSError from listing the output folder is IO_FAILURE and names no path."""
    root = tmp_path / "SYN-ITERDIR"
    bundles, structure = one_establishment_world(root)
    output = root / "out"
    output.mkdir()
    real = Path.iterdir

    def fail(self: Path) -> object:
        if self == output:
            raise OSError(13, "denied", str(output / "SYN-ITERDIR"))
        return real(self)

    monkeypatch.setattr(Path, "iterdir", fail)
    with pytest.raises(LinkageRefusal) as caught:
        link(
            bundles,
            structure,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            work_parent=link_work(output),
        )
    assert caught.value.reason == "IO_FAILURE"
    _quiet(caught.value, "SYN-ITERDIR")
    _published_absent(output)


def test_write_failure_and_cleanup_unlink_failure_is_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A write OSError whose cleanup unlink also fails stays IO_FAILURE.

    The foreign file this call did not create stays. Published names are absent.
    The staging file whose unlink failed remains, because that removal failed.
    """
    output = tmp_path / "SYN-CSV-CLEANUP"
    foreign = output / "notes.txt"
    output.mkdir()
    foreign.write_text("kept\n", encoding="utf-8")

    def fail_write(path: Path, header: tuple[str, ...], rows: object) -> None:
        raise OSError(13, "denied", str(output / "SYN-CSV-CLEANUP"))

    def fail_unlink(self: Path, missing_ok: bool = False) -> None:
        raise OSError(13, "denied", str(output / "SYN-CSV-CLEANUP"))

    monkeypatch.setattr("eii_custodian.linkage.publish._write_csv", fail_write)
    monkeypatch.setattr(Path, "unlink", fail_unlink)
    with pytest.raises(LinkageRefusal) as caught:
        write_outputs(
            output, ("month",), [{"month": "2026-01"}], ("month",), [], _report()
        )
    assert caught.value.reason == "IO_FAILURE"
    _quiet(caught.value, "SYN-CSV-CLEANUP")
    for name in OUTPUT_NAMES:
        assert not (output / name).exists()
    assert foreign.read_text(encoding="utf-8") == "kept\n"
    assert (output / ".linked_job_month.csv.staging").is_file()


def test_second_link_failure_then_staging_unlink_removes_the_first_final(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A second-link failure then one staging-unlink failure still removes owned files.

    The first final is removed. The later staging file, which can be removed, is
    removed. The staging file whose unlink failed stays. A foreign file stays.
    """
    output = tmp_path / "SYN-LINK-CLEANUP"
    foreign = output / "notes.txt"
    output.mkdir()
    foreign.write_text("kept\n", encoding="utf-8")
    real_link = os.link
    real_unlink = Path.unlink
    state = {"staging_unlinks": 0}

    def fail_second(source: str, destination: str) -> None:
        if Path(destination).name == "linked_resident_month.csv":
            raise OSError(13, "denied", str(output / "SYN-LINK-CLEANUP"))
        real_link(source, destination)

    def fail_one_staging(self: Path, missing_ok: bool = False) -> None:
        if self.name.endswith(".staging"):
            state["staging_unlinks"] += 1
            if state["staging_unlinks"] == 2:
                raise OSError(13, "denied", str(output / "SYN-LINK-CLEANUP"))
        real_unlink(self, missing_ok=missing_ok)

    monkeypatch.setattr(os, "link", fail_second)
    monkeypatch.setattr(Path, "unlink", fail_one_staging)
    with pytest.raises(LinkageRefusal) as caught:
        write_outputs(
            output, ("month",), [{"month": "2026-01"}], ("month",), [], _report()
        )
    assert caught.value.reason == "IO_FAILURE"
    _quiet(caught.value, "SYN-LINK-CLEANUP")
    assert not (output / "linked_job_month.csv").exists()
    assert not (output / "linked_resident_month.csv").exists()
    assert not (output / "linkage_report.json").exists()
    assert not (output / ".linkage_report.json.staging").exists()
    assert not (output / ".linked_job_month.csv.staging").exists()
    assert (output / ".linked_resident_month.csv.staging").is_file()
    assert foreign.read_text(encoding="utf-8") == "kept\n"
