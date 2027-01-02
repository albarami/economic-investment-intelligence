"""Invented boundary cases for S4-T15's surviving adapter mutations."""

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest
from wage_swap_fixture import base_request

from eii_custodian.conformance.feed_hash import feed_sha256
from eii_custodian.linkage.link_report import LinkageReport
from eii_custodian.worldgen.adapters import wage_swap as swap


@pytest.mark.parametrize(
    "counts", [(), (("WAGE_WITHOUT_SPELL", 0),), (("MONTH_OUTSIDE_SPELL", 0),)]
)
def test_sparse_zero_linkage_counts(
    tmp_path: Path, counts: tuple[tuple[str, int], ...]
) -> None:
    # The report type permits absent zero entries; retain real feed conformance.
    request = base_request(tmp_path)
    report = LinkageReport(1, 1, counts, 0, 0, 0, 0)
    link = swap.link

    def sparse(*args, **named):
        actual = link(*args, **named)
        assert replace(actual, unlinked=counts) == report
        return report

    with patch.object(swap, "link", sparse):
        result = swap.inject_wage_swap(request)
    assert result.linkage_report == report
    assert result.adapter_manifest == request.output_dir / "adapter_manifest.json"


@pytest.mark.parametrize(
    "field,default", [("sif_version", "0"), ("payment_type", "normal")]
)
def test_normalisation_counts_every_missing_row(field: str, default: str) -> None:
    rows, count = swap._normalise(
        ({field: None}, {}, {field: ""}, {field: "invented-supplied"}), field, default
    )
    assert count == 3
    assert rows == (
        {field: default},
        {field: default},
        {field: default},
        {field: "invented-supplied"},
    )


def test_conformance_receives_supplied_context(tmp_path: Path) -> None:
    request = base_request(tmp_path)
    with patch.object(swap, "check_feed", wraps=swap.check_feed) as checker:
        swap.inject_wage_swap(request)
    assert checker.call_count == 1
    args = checker.call_args.args
    assert len(args) == 7
    assert args[4] == request.cell_catalogue
    assert args[6] == ("invented_group_alpha", "invented_group_beta")


FILE_TEXT = (
    "file_id,employer_establishment_id,salary_month,file_created_at,"
    "total_salaries,record_count,sif_version,origin,generator_name,generator_version\n"
    ",,,,,,invented-é,synthetic,worldgen,va\n"
)
RECORD_TEXT = (
    "file_id,record_sequence,person_id,payment_frequency,working_days,net_salary,"
    "basic_salary,extra_hours,extra_income,deductions,payment_type,housing_allowance,"
    "food_allowance,transport_allowance,overtime_allowance,deduction_reason_code,"
    "origin,generator_name,generator_version\n"
    ",,,,,,,,,,,,,,,,synthetic,worldgen,va\n"
)


def test_exact_written_bundle_and_manifests(tmp_path: Path) -> None:
    import hashlib

    request = replace(base_request(tmp_path), coverage={"z": "invented", "a": []})
    # Exercise writing directly: deliberately sparse rows are refused by the
    # public conformance stage, but are valid inputs of this writer.
    bundle = request.output_dir / "bundle"
    bundle.mkdir(parents=True)
    result = swap._write_bundle(request, ({"sif_version": "invented-é"},), ({},))
    assert result == bundle
    assert {path.name for path in bundle.iterdir()} == {
        "salary_file.csv",
        "salary_record.csv",
        "feed_manifest.json",
        "coverage.json",
    }
    assert (bundle / "salary_file.csv").read_bytes() == FILE_TEXT.encode("utf-8")
    assert (bundle / "salary_record.csv").read_bytes() == RECORD_TEXT.encode("utf-8")
    # Hash independent, hand-authored expected bytes, never the writer's output.
    file_hash = hashlib.sha256(FILE_TEXT.encode("utf-8")).hexdigest()
    record_hash = hashlib.sha256(RECORD_TEXT.encode("utf-8")).hexdigest()
    assert (bundle / "feed_manifest.json").read_text(encoding="utf-8") == (
        '{"adapter": "synthetic", "contract": "wages.v1", "contract_revision": "1", '
        '"generator_name": "worldgen", "generator_version": "va", "origin": "synthetic", '
        '"produced_at": "2026-02-01T00:00:00Z", "reference_period": "2026-01/2026-01", '
        '"seed": "invented-wage-swap-seed", "tables": [{"file": "salary_file.csv", '
        '"format": "csv", "generator_name": "worldgen", "generator_version": "va", '
        '"name": "salary_file", "origin": "synthetic", "row_count": 1, '
        f'"sha256": "{file_hash}"}}, {{"file": "salary_record.csv", '
        '"format": "csv", "generator_name": "worldgen", "generator_version": "va", '
        '"name": "salary_record", "origin": "synthetic", "row_count": 1, '
        f'"sha256": "{record_hash}"}}]}}\n'
    )
    assert (bundle / "coverage.json").read_bytes() == (
        b'{"a": [], "generator_name": "worldgen", "generator_version": "va", '
        b'"origin": "synthetic", "z": "invented"}\n'
    )
    manifest = swap._write_adapter_manifest(request, bundle)
    coverage_hash, manifest_hash = (
        hashlib.sha256((bundle / name).read_bytes()).hexdigest()
        for name in ("coverage.json", "feed_manifest.json")
    )
    whole = feed_sha256(bundle, "wages.v1")
    assert manifest == request.output_dir / "adapter_manifest.json"
    assert manifest.read_text(encoding="utf-8") == (
        f'{{"declarations": {{"coverage.json": "{coverage_hash}", '
        f'"feed_manifest.json": "{manifest_hash}"}}, "feed_sha256": "{whole}", '
        '"fixture_name": "invented_wage_swap", "generator_name": "wage_swap", '
        '"generator_version": "1", "method": "wage_swap", "method_version": "1", '
        '"origin": "synthetic", "provenance": "Synthetic", '
        '"seed": "invented-wage-swap-seed", "tables": '
        f'{{"salary_file": "{file_hash}", "salary_record": "{record_hash}"}}}}\n'
    )


def test_csv_utf8_independent_of_default_encoding(tmp_path: Path) -> None:
    import os
    import subprocess
    import sys

    # Set the real C locale in an isolated interpreter with UTF-8 mode disabled.
    # ASCII source escapes ensure the test program itself needs no locale codec.
    program = r"""
import locale
import sys
from pathlib import Path
from wage_swap_fixture import base_request, change_row
from eii_custodian.worldgen.adapters.wage_swap import inject_wage_swap
locale.setlocale(locale.LC_CTYPE, "C")
assert not sys.flags.utf8_mode
assert locale.getencoding() == "ANSI_X3.4-1968"
request = change_row(base_request(Path(sys.argv[1])), "salary_files", sif_version="invented-\u00e9")
result = inject_wage_swap(request)
assert b"invented-\xc3\xa9,synthetic,worldgen,va\n" in (result.bundle / "salary_file.csv").read_bytes()
"""
    result = subprocess.run(
        [sys.executable, "-X", "utf8=0", "-c", program, str(tmp_path)],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_json_writes_use_explicit_utf8_encoding(tmp_path: Path) -> None:
    import os
    import subprocess
    import sys

    program = r"""
import sys
import warnings
from pathlib import Path
from wage_swap_fixture import base_request
from eii_custodian.worldgen.adapters import wage_swap as swap
request = base_request(Path(sys.argv[1]))
with warnings.catch_warnings():
    warnings.simplefilter("error", EncodingWarning)
    bundle = swap._write_bundle(request, ({"sif_version": "invented-x"},), ({},))
    swap._write_adapter_manifest(request, bundle)
"""
    result = subprocess.run(
        [sys.executable, "-X", "warn_default_encoding", "-c", program, str(tmp_path)],
        env={**os.environ, "PYTHONPATH": os.pathsep.join(sys.path)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr


def test_json_writes_use_explicit_utf8_encoding_in_process(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    request = base_request(tmp_path)
    expected_paths = {
        request.output_dir / "bundle" / "feed_manifest.json",
        request.output_dir / "bundle" / "coverage.json",
        request.output_dir / "adapter_manifest.json",
    }
    writes: list[tuple[Path, str | None]] = []
    original_write_text = Path.write_text

    def record_write_text(
        path: Path,
        data: str,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
    ) -> int:
        if path in expected_paths:
            writes.append((path, encoding))
        return original_write_text(
            path, data, encoding=encoding, errors=errors, newline=newline
        )

    monkeypatch.setattr(Path, "write_text", record_write_text)
    # Keep both writer calls in-process so mutmut records this test for them.
    bundle = swap._write_bundle(request, ({"sif_version": "invented-x"},), ({},))
    swap._write_adapter_manifest(request, bundle)

    assert {path for path, _ in writes} == expected_paths
    for path, encoding in writes:
        assert isinstance(encoding, str) and encoding.casefold() == "utf-8", (
            f"{path.name}: explicit UTF-8 encoding required, got {encoding!r}"
        )


def test_dump_sorts_nested_keys_and_escapes_unicode() -> None:
    assert swap._dump({"z": {"b": "é", "a": 1}, "a": []}) == (
        '{"a": [], "z": {"a": 1, "b": "\\u00e9"}}\n'
    )


def test_csv_preserves_utf8_lf_under_platform_defaults(tmp_path: Path) -> None:
    from typing import Any

    request = base_request(tmp_path)
    original_open = Path.open

    def platform_defaults(path: Path, *args: Any, **kwargs: Any) -> Any:
        # Exercise real TextIOWrapper encoding and translation in this process,
        # with ASCII and CRLF standing in for platform defaults.
        if path.suffix == ".csv" and args == ("w",):
            if kwargs.get("encoding") is None:
                kwargs["encoding"] = "ascii"
            if kwargs.get("newline") is None:
                kwargs["newline"] = "\r\n"
        return original_open(path, *args, **kwargs)

    with patch.object(Path, "open", autospec=True, side_effect=platform_defaults):
        bundle = swap._write_bundle(request, ({"sif_version": "invented-é"},), ({},))
    assert (bundle / "salary_file.csv").read_bytes() == FILE_TEXT.encode("utf-8")
    assert (bundle / "salary_record.csv").read_bytes() == RECORD_TEXT.encode("utf-8")
