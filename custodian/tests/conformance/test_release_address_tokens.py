"""Release checks refuse invented address tokens and keep the old prefixes."""

from __future__ import annotations

import json
from pathlib import Path

from builders import ident, write_release

from eii_custodian.conformance import check_release
from eii_custodian.conformance.constants import SYNTHETIC_PREFIXES
from eii_custodian.conformance.report import refuse, scrub

TOKEN = "INVZ-ABCDEF"
SMALL = "invz-abcdef"
OLD = (
    ident("E", "AB7K2Q"),
    ident("L", "Q4W8NB"),
    ident("G", "H2MX7R"),
    ident("P", "K7Q2M9XD"),
    ident("F", "ZT8KQ4WN"),
)


def _presence(estimate: str = "2", unit_id: str = "unit-alpha") -> dict[str, str]:
    return {
        "unit_id": unit_id,
        "day_type": "weekday",
        "hour": "8",
        "summer": "false",
        "segment": "resident",
        "status": "published",
        "estimate": estimate,
        "low": "1",
        "high": "3",
        "suppression_reason_code": "",
    }


def _reasons(release: Path) -> set[str]:
    return {entry.reason for entry in check_release(release).entries}


def test_raw_part_in_a_release(tmp_path: Path) -> None:
    valued = write_release(
        tmp_path / "value",
        "protected",
        {"presence_count": [_presence(unit_id=TOKEN)]},
    )
    assert "IDENTIFIER_IN_RELEASE" in _reasons(valued)
    manifest_release = write_release(
        tmp_path / "manifest",
        "protected",
        {"presence_count": [_presence()]},
    )
    document = json.loads(
        (manifest_release / "manifest.json").read_text(encoding="utf-8")
    )
    document["note"] = TOKEN
    (manifest_release / "manifest.json").write_text(
        json.dumps(document), encoding="utf-8"
    )
    assert "IDENTIFIER_IN_RELEASE" in _reasons(manifest_release)
    columned = write_release(
        tmp_path / "column",
        "protected",
        {"presence_count": [_presence() | {"lon": "1"}]},
    )
    assert "COLUMN_NOT_ALLOWED" in _reasons(columned)


def test_small_letters_are_refused_too(tmp_path: Path) -> None:
    valued = write_release(
        tmp_path / "small-value",
        "protected",
        {"presence_count": [_presence(unit_id=SMALL)]},
    )
    assert "IDENTIFIER_IN_RELEASE" in _reasons(valued)
    sentence = write_release(
        tmp_path / "sentence",
        "protected",
        {"presence_count": [_presence(unit_id=f"see {SMALL} inside")]},
    )
    assert "IDENTIFIER_IN_RELEASE" in _reasons(sentence)
    manifest_release = write_release(
        tmp_path / "small-manifest",
        "protected",
        {"presence_count": [_presence()]},
    )
    document = json.loads(
        (manifest_release / "manifest.json").read_text(encoding="utf-8")
    )
    document["note"] = f"held {SMALL} in the manifest"
    (manifest_release / "manifest.json").write_text(
        json.dumps(document), encoding="utf-8"
    )
    assert "IDENTIFIER_IN_RELEASE" in _reasons(manifest_release)
    report = scrub(
        [refuse("DAT-83", f"held {SMALL} in a report")],
        "release",
        (),
    )
    assert report.entries[0].reason == "REPORT_VALUE_SUPPRESSED"
    assert SMALL not in report.text()
    assert TOKEN not in report.text()


def test_old_prefixes_still_refused_e(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "old-e",
        "protected",
        {"presence_count": [_presence(unit_id=OLD[0])]},
    )
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_old_prefixes_still_refused_l(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "old-l",
        "protected",
        {"presence_count": [_presence(unit_id=OLD[1])]},
    )
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_old_prefixes_still_refused_g(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "old-g",
        "protected",
        {"presence_count": [_presence(unit_id=OLD[2])]},
    )
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_old_prefixes_still_refused_p(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "old-p",
        "protected",
        {"presence_count": [_presence(unit_id=OLD[3])]},
    )
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_old_prefixes_still_refused_f(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "old-f",
        "protected",
        {"presence_count": [_presence(unit_id=OLD[4])]},
    )
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_old_prefix_tuple_is_unchanged() -> None:
    assert SYNTHETIC_PREFIXES == (
        "SYN-E-",
        "SYN-L-",
        "SYN-G-",
        "SYN-P-",
        "SYN-F-",
    )
