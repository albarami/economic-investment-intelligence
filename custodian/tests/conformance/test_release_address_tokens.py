"""Release checks refuse invented address tokens and keep the old prefixes."""

from __future__ import annotations

import hashlib
import importlib
import json
import struct
from pathlib import Path
from typing import Any

import pytest
from builders import ident, write_release
from release_builders import finish_manifest
from test_fifth_specimen import COMPANY_A, _row

from eii_custodian.conformance import check_release
from eii_custodian.conformance import release as release_module
from eii_custodian.conformance.constants import SYNTHETIC_PREFIXES
from eii_custodian.conformance.readers import ParquetReader, ReadFailure
from eii_custodian.conformance.release_pass import identifier_text
from eii_custodian.conformance.report import refuse, scrub
from eii_custodian.conformance.tally import Tally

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


def _company() -> dict[str, str]:
    return _row(
        "pub_register_company",
        registration_number=COMPANY_A,
        source_id="src-alpha",
    )


def _rewrite_manifest(release: Path, update) -> None:
    path = release / "manifest.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    update(document)
    path.write_text(json.dumps(document), encoding="utf-8")


def _stamp_pair(release: Path, name: str, key: str, value: str) -> None:
    path = release / "tables" / f"{name}.parquet"
    staged = release.parent / f"{name}.stamp.parquet"
    source = str(path).replace("'", "''")
    target = str(staged).replace("'", "''")
    payload = value.replace("'", "''")
    quoted = key.replace("'", "''")
    duckdb = importlib.import_module("duckdb")
    duckdb.connect().execute(
        "COPY (SELECT * FROM read_parquet('"
        + source
        + "')) TO '"
        + target
        + f"' (FORMAT parquet, KV_METADATA {{'{quoted}': '{payload}'}})"
    )
    staged.replace(path)

    def update(document: dict[str, Any]) -> None:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        for item in document["tables"]:
            if item["name"] == name:
                item["sha256"] = digest

    _rewrite_manifest(release, update)


def _quote_ident(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _rewrite_with_column(
    release: Path, name: str, column: str, value: str, *, empty: bool
) -> None:
    path = release / "tables" / f"{name}.parquet"
    staged = release.parent / f"{name}.column.parquet"
    duckdb = importlib.import_module("duckdb")
    source = str(path).replace("'", "''")
    target = str(staged).replace("'", "''")
    quoted = _quote_ident(column)
    payload = value.replace("'", "''")
    if empty:
        select = f"SELECT *, CAST(NULL AS VARCHAR) AS {quoted} FROM read_parquet('{source}') WHERE FALSE"
    else:
        select = (
            f"SELECT *, CAST('{payload}' AS VARCHAR) AS {quoted} "
            f"FROM read_parquet('{source}')"
        )
    duckdb.connect().execute(f"COPY ({select}) TO '{target}' (FORMAT parquet)")
    staged.replace(path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()

    def update(document: dict[str, Any]) -> None:
        for item in document["tables"]:
            if item["name"] == name:
                item["sha256"] = digest
                if empty:
                    item["row_count"] = 0

    _rewrite_manifest(release, update)


def _thrift_binary(text: str) -> bytes:
    raw = text.encode("utf-8")
    if len(raw) > 255:
        raise AssertionError("fixture text is too long")
    return b"\x18" + bytes([len(raw)]) + raw


def _duplicate_metadata_key(path: Path, key: str, first: str, second: str) -> None:
    data = bytearray(path.read_bytes())
    first_struct = _thrift_binary(key) + _thrift_binary(first) + b"\x00"
    second_struct = _thrift_binary(key) + _thrift_binary(second) + b"\x00"
    index = data.find(first_struct)
    if index < 1 or data[index - 1] != 0x1C:
        raise AssertionError("fixture metadata list was not found")
    rebuilt = bytearray()
    rebuilt += data[: index - 1]
    rebuilt += bytes([0x2C])
    rebuilt += first_struct
    rebuilt += second_struct
    rebuilt += data[index + len(first_struct) : -8]
    footer_len = struct.unpack_from("<I", data, len(data) - 8)[0]
    rebuilt += struct.pack("<I", footer_len + len(second_struct))
    rebuilt += b"PAR1"
    path.write_bytes(rebuilt)


def test_a_token_as_a_column_name(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "column-name",
        "public_only",
        {"pub_register_company": [_company()]},
        complete=True,
    )
    _rewrite_with_column(
        release, "pub_register_company", TOKEN, "stand-in", empty=False
    )
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_a_token_as_the_column_name_of_an_empty_table(tmp_path: Path) -> None:
    header = (
        "registration_number",
        "registered_cell",
        "establishment_nationality",
        "source_id",
    )
    release = write_release(
        tmp_path / "empty-column",
        "public_only",
        {"pub_register_company": []},
        empty_columns={"pub_register_company": header},
        complete=True,
    )
    _rewrite_with_column(release, "pub_register_company", TOKEN, "stand-in", empty=True)
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_a_token_as_a_manifest_key_three_levels_deep(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "manifest-key",
        "protected",
        {"presence_count": [_presence()]},
        complete=True,
    )
    document = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    document["spare_seeds"] = [{TOKEN: "stand-in-spare"}]
    (release / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_a_token_as_a_metadata_key(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "meta-key",
        "protected",
        {"presence_count": [_presence()]},
        complete=True,
    )
    _stamp_pair(release, "presence_count", TOKEN, "stand-in-note")
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_a_token_in_the_first_of_two_equal_metadata_keys(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "meta-dup",
        "protected",
        {"presence_count": [_presence()]},
        complete=True,
    )
    _stamp_pair(release, "presence_count", "note", TOKEN)
    path = release / "tables" / "presence_count.parquet"
    _duplicate_metadata_key(path, "note", TOKEN, "stand-in")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()

    def update(document: dict[str, Any]) -> None:
        for item in document["tables"]:
            if item["name"] == "presence_count":
                item["sha256"] = digest

    _rewrite_manifest(release, update)
    duckdb = importlib.import_module("duckdb")
    found = (
        duckdb.connect()
        .execute(
            "SELECT key, value FROM parquet_kv_metadata(?)",
            [str(path)],
        )
        .fetchall()
    )
    keys = [
        (key.decode("utf-8") if isinstance(key, bytes) else str(key))
        for key, _value in found
    ]
    values = [
        (value.decode("utf-8") if isinstance(value, bytes) else str(value))
        for _key, value in found
    ]
    assert keys.count("note") == 2
    assert values[0] == TOKEN
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_a_token_as_the_class_of_a_dropped_report() -> None:
    report = scrub(
        [refuse("DAT-83", f"held {TOKEN} in a report")],
        TOKEN,
        (),
    )
    assert report.entries[0].reason == "REPORT_VALUE_SUPPRESSED"
    assert TOKEN not in report.text()
    assert TOKEN not in report.evidence_class
    assert SMALL not in report.text()


def test_a_street_token_as_a_column_name(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "street-column",
        "public_only",
        {"pub_register_company": [_company()]},
        complete=True,
    )
    _rewrite_with_column(
        release, "pub_register_company", "INVS-ABCDEF", "stand-in", empty=False
    )
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_a_building_token_as_a_manifest_key(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "building-key",
        "protected",
        {"presence_count": [_presence()]},
        complete=True,
    )
    document = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    document["spare_seeds"] = [{"INVB-ABCDEF": "stand-in-spare"}]
    (release / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_an_old_prefix_as_a_column_name(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "old-column",
        "public_only",
        {"pub_register_company": [_company()]},
        complete=True,
    )
    _rewrite_with_column(
        release, "pub_register_company", OLD[0], "stand-in", empty=False
    )
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_an_old_prefix_as_the_column_name_of_an_empty_table(tmp_path: Path) -> None:
    header = (
        "registration_number",
        "registered_cell",
        "establishment_nationality",
        "source_id",
    )
    release = write_release(
        tmp_path / "old-empty",
        "public_only",
        {"pub_register_company": []},
        empty_columns={"pub_register_company": header},
        complete=True,
    )
    _rewrite_with_column(
        release, "pub_register_company", OLD[1], "stand-in", empty=True
    )
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_an_old_prefix_as_a_manifest_key_three_levels_deep(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "old-manifest-key",
        "protected",
        {"presence_count": [_presence()]},
        complete=True,
    )
    document = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    document["spare_seeds"] = [{OLD[2]: "stand-in-spare"}]
    (release / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_an_old_prefix_as_a_metadata_key(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "old-meta-key",
        "protected",
        {"presence_count": [_presence()]},
        complete=True,
    )
    _stamp_pair(release, "presence_count", OLD[3], "stand-in-note")
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_an_old_prefix_in_the_first_of_two_equal_metadata_keys(
    tmp_path: Path,
) -> None:
    release = write_release(
        tmp_path / "old-meta-dup",
        "protected",
        {"presence_count": [_presence()]},
        complete=True,
    )
    _stamp_pair(release, "presence_count", "note", OLD[4])
    path = release / "tables" / "presence_count.parquet"
    _duplicate_metadata_key(path, "note", OLD[4], "stand-in")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()

    def update(document: dict[str, Any]) -> None:
        for item in document["tables"]:
            if item["name"] == "presence_count":
                item["sha256"] = digest

    _rewrite_manifest(release, update)
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_an_old_prefix_as_the_class_of_a_dropped_report() -> None:
    report = scrub(
        [refuse("DAT-83", f"held {OLD[0]} in a report")],
        OLD[0],
        (),
    )
    assert report.entries[0].reason == "REPORT_VALUE_SUPPRESSED"
    assert OLD[0] not in report.text()
    assert OLD[0] not in report.evidence_class


def _plain_release(path: Path) -> Path:
    """A whole release that passes."""
    rows = [
        {**_presence(), "segment": segment}
        for segment in ("resident", "worker", "visitor")
    ]
    return write_release(path, "protected", {"presence_count": rows}, complete=True)


def test_the_plain_release_passes(tmp_path: Path) -> None:
    assert check_release(_plain_release(tmp_path / "plain")).verdict == "pass"


def _break_text(release: Path, old: bytes, new: bytes) -> None:
    """Make one metadata field of the presence table invalid UTF-8."""
    path = release / "tables" / "presence_count.parquet"
    payload = path.read_bytes()
    assert payload.count(old) == 1 and len(old) == len(new)
    path.write_bytes(payload.replace(old, new))
    digest = hashlib.sha256(path.read_bytes()).hexdigest()

    def update(document: dict[str, Any]) -> None:
        for item in document["tables"]:
            if item["name"] == "presence_count":
                item["sha256"] = digest
        finish_manifest(document)

    _rewrite_manifest(release, update)


@pytest.mark.parametrize(
    ("old", "new"),
    [(b"marker", b"mark\xff\xfe"), (b"INVZ-ABCDEFAA", b"INVZ-ABCDEF\xff\xfe")],
    ids=["key", "value"],
)
@pytest.mark.parametrize("table_fails", [False, True])
def test_metadata_that_is_no_text_is_an_unreadable_footer(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    old: bytes,
    new: bytes,
    table_fails: bool,
) -> None:
    release = _plain_release(tmp_path / "bytes")
    _stamp_pair(release, "presence_count", "marker", TOKEN + "AA")
    _break_text(release, old, new)
    if table_fails:
        real = release_module.read_table

        def failing(path: Path, reader: ParquetReader):
            if path.name == "presence_count.parquet":
                raise ReadFailure("planted")
            return real(path, reader)

        monkeypatch.setattr(release_module, "read_table", failing)
    report = check_release(release)
    assert "PARQUET_UNREADABLE" in {entry.reason for entry in report.entries}
    assert TOKEN not in report.text()


@pytest.mark.parametrize(
    "earlier", [f'"{TOKEN}"', f'["a", {{"b": "{TOKEN}"}}]', f'{{"b": ["{SMALL}"]}}']
)
def test_a_token_in_a_replaced_manifest_value(tmp_path: Path, earlier: str) -> None:
    release = _plain_release(tmp_path / "displaced")
    assert "IDENTIFIER_IN_RELEASE" not in _reasons(release)
    path = release / "manifest.json"
    text = path.read_text(encoding="utf-8").lstrip()
    assert text.startswith("{") and '"build_id"' in text
    path.write_text('{"build_id": ' + earlier + "," + text[1:], encoding="utf-8")
    assert TOKEN not in json.dumps(json.loads(path.read_text(encoding="utf-8")))
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)


def test_a_token_in_a_replaced_value_deep_in_the_manifest(tmp_path: Path) -> None:
    release = _plain_release(tmp_path / "displaced-deep")
    path = release / "manifest.json"
    text = path.read_text(encoding="utf-8").lstrip()
    path.write_text(
        '{"spare_seeds": [{"a": "' + TOKEN + '", "a": "clean"}],' + text[1:],
        encoding="utf-8",
    )
    assert "IDENTIFIER_IN_RELEASE" in _reasons(release)
    clean = _plain_release(tmp_path / "clean-deep")
    path = clean / "manifest.json"
    text = path.read_text(encoding="utf-8").lstrip()
    path.write_text(
        '{"spare_seeds": [{"a": "older", "a": "clean"}],' + text[1:], encoding="utf-8"
    )
    reasons = _reasons(clean)  # a member written twice is refused by itself
    assert "MANIFEST_INVALID" in reasons and "IDENTIFIER_IN_RELEASE" not in reasons


def test_the_metadata_is_read_once_and_a_failed_read_refuses(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = _plain_release(tmp_path / "footer")
    clean = _reasons(release)
    assert "PARQUET_UNREADABLE" not in clean
    calls: dict[str, int] = {}
    real = ParquetReader._metadata

    def counted(self: ParquetReader, path: Path):
        calls[path.name] = calls.get(path.name, 0) + 1
        return real(self, path)

    monkeypatch.setattr(ParquetReader, "_metadata", counted)
    assert _reasons(release) == clean
    assert calls and set(calls.values()) == {1}
    monkeypatch.setattr(ParquetReader, "_metadata", lambda self, path: None)
    assert "PARQUET_UNREADABLE" in _reasons(release)


@pytest.mark.parametrize(
    ("metadata", "pairs"),
    [
        ({"presence_count": {"note": TOKEN}}, {"presence_count": ()}),
        ({"presence_count": {"note": TOKEN}}, None),
        ({"presence_count": {}}, {"presence_count": (("note", TOKEN),)}),
    ],
)
def test_either_form_of_the_metadata_is_asked(
    metadata: dict[str, dict[str, str]],
    pairs: dict[str, tuple[tuple[str, str], ...]] | None,
) -> None:
    tally = Tally()
    identifier_text({}, metadata, tally, pairs)
    assert {entry.reason for entry in tally.entries()} == {"IDENTIFIER_IN_RELEASE"}
