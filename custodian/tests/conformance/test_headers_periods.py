"""Headers and reference periods are required on every source feed."""

from pathlib import Path

from builders import GROUPS, employment_row, write_bundle

from eii_custodian.conformance import check_feed


def _headerless_bundle(directory: Path, adapter: str) -> Path:
    """One data line used as a header, with a matching hash, count, coverage and seed."""
    import hashlib
    import json

    bundle = write_bundle(
        directory / adapter,
        "employment.v1",
        {"employment_spell": []},
        adapter=adapter,
        file_override={"employment_spell": "employment_spell.csv"},
    )
    table = bundle / "employment_spell.csv"
    table.write_text("2026-01,body,body\n", encoding="utf-8")
    document = json.loads((bundle / "feed_manifest.json").read_text(encoding="utf-8"))
    document["tables"][0]["sha256"] = hashlib.sha256(table.read_bytes()).hexdigest()
    document["tables"][0]["row_count"] = 0
    (bundle / "feed_manifest.json").write_text(json.dumps(document), encoding="utf-8")
    return bundle


def test_misordered_header_fails_with_header_mismatch(tmp_path: Path) -> None:
    bundle = tmp_path / "bundle"
    write_bundle(bundle, "employment.v1", {"employment_spell": [employment_row()]})
    path = bundle / "employment_spell.csv"
    lines = path.read_text(encoding="utf-8").splitlines()
    header = lines[0].split(",")
    path.write_text(
        ",".join([header[1], header[0], *header[2:]]) + "\n" + "\n".join(lines[1:]),
        encoding="utf-8",
    )
    report = check_feed(
        bundle,
        "employment.v1",
        tmp_path / "missing-a.csv",
        tmp_path / "missing-b.csv",
        None,
    )
    assert any(entry.reason == "HEADER_MISMATCH" for entry in report.entries)


def test_rows_without_a_period_fail_even_when_the_manifest_has_one(
    tmp_path: Path,
) -> None:
    bundle = tmp_path / "bundle"
    write_bundle(
        bundle,
        "employment.v1",
        {"employment_spell": [employment_row(reference_month="")]},
    )
    report = check_feed(
        bundle,
        "employment.v1",
        tmp_path / "missing-a.csv",
        tmp_path / "missing-b.csv",
        None,
    )
    assert any(entry.reason == "NO_REFERENCE_PERIOD" for entry in report.entries)


def test_two_adapter_values_share_the_headerless_reason(tmp_path: Path) -> None:
    reasons = []
    for adapter in ("synthetic", "custodian"):
        bundle = _headerless_bundle(tmp_path, adapter)
        report = check_feed(
            bundle,
            "employment.v1",
            tmp_path / "missing-a.csv",
            tmp_path / "missing-b.csv",
            None,
            None,
            GROUPS,
        )
        reasons.append({entry.reason for entry in report.entries})
    assert reasons == [
        {"HEADER_MISSING", "MARKER_MISSING", "MARKER_MISSING_FILE"},
        {"HEADER_MISSING", "MARKER_MISSING", "MARKER_MISSING_FILE"},
    ]


def test_headerless_csv_fails_with_header_missing(tmp_path: Path) -> None:
    bundle = _headerless_bundle(tmp_path, "synthetic")
    report = check_feed(
        bundle,
        "employment.v1",
        tmp_path / "register.csv",
        tmp_path / "fc_register.csv",
        None,
    )
    assert report.verdict == "refuse"
    assert any(entry.reason == "HEADER_MISSING" for entry in report.entries)
