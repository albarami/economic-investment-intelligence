"""S4-T11 further calibration tables: declared format, hashes, sentinels, sandbox."""

from __future__ import annotations

import csv
import hashlib
import json
import shutil
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.test_calibration import handed
from custodian.tests.worldgen.further_support import Recorded, handed_further

from eii_custodian.worldgen.calibration.declared import read_declaration
from eii_custodian.worldgen.calibration.further import load_further
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
from eii_custodian.worldgen.calibration.table import CalibrationError, load_table
from eii_custodian.worldgen.isic import IsicReference

ROOT = repository_root(Path(__file__))
REFERENCE = IsicReference(sections=("A", "B", "C"), section_of_division={}, classes={})
MOUNTS = frozenset({"calibration_mount"})
ROLE = "invented_reader"
GRANT = SandboxGrant(mounts=MOUNTS, role=ROLE)
NAT_COLUMNS = (("act", "activity"), ("grp", "category"), ("n", "whole"))
PAY_COLUMNS = (
    ("act", "activity"),
    ("basis", "measure"),
    ("pct", "percentile"),
    ("pay", "amount"),
)
GENDER_COLUMNS = (
    ("occ", "occupation_group"),
    ("act", "activity"),
    ("grp", "category"),
    ("n", "whole"),
)


def _decl(role: str, file_name: str, columns: tuple[tuple[str, str], ...]) -> dict:
    return {
        "role": role,
        "file": file_name,
        "columns": [{"name": name, "kind": kind} for name, kind in columns],
    }


def _write(
    path: Path, header: tuple[str, ...], rows: tuple[tuple[str, ...], ...]
) -> None:
    with path.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(header)
        writer.writerows(rows)


def _world(
    folder: Path,
    *,
    nat_file: str = "invented_mix.csv",
    pay_file: str = "invented_spread.csv",
    gender: dict | None = None,
    nat_rows: tuple[tuple[str, ...], ...] = (("A", "sentinel_alpha", "41"),),
    pay_rows: tuple[tuple[str, ...], ...] = (("A", "basic", "p50", "47.5"),),
    extra_header: str | None = None,
    drop_column: str | None = None,
) -> Path:
    tables = [
        _decl("nationality_mix", nat_file, NAT_COLUMNS),
        _decl("salary_spread", pay_file, PAY_COLUMNS),
    ]
    if gender is not None:
        tables.append(gender)
    payload = {
        "min_companies": 1,
        "min_employees": 1,
        "salary_rounding_unit": "1",
        "further_tables": tables,
    }
    (folder / "declared_format.json").write_text(json.dumps(payload))
    header = tuple(name for name, _kind in NAT_COLUMNS)
    rows = nat_rows
    if extra_header is not None:
        header = (*header, extra_header)
        rows = tuple((*row, "sentinel_cell") for row in rows)
    if drop_column is not None:
        index = header.index(drop_column)
        header = tuple(name for name in header if name != drop_column)
        rows = tuple(
            tuple(cell for i, cell in enumerate(row) if i != index) for row in rows
        )
    _write(folder / nat_file, header, rows)
    _write(
        folder / pay_file,
        tuple(name for name, _kind in PAY_COLUMNS),
        pay_rows,
    )
    return folder


def _load(folder: Path, grant: SandboxGrant | None = GRANT, **kwargs: object):
    tables, declaration = handed_further(folder)
    return load_further(
        tables,
        read_declaration(declaration),
        REFERENCE,
        grant,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
        **kwargs,
    )


def test_unknown_column_fails_closed_without_the_cell(tmp_path: Path) -> None:
    folder = _world(tmp_path, extra_header="sentinel_extra")
    with pytest.raises(CalibrationError, match="columns_known") as caught:
        _load(folder)
    assert "sentinel_extra" not in str(caught.value)
    assert "sentinel_cell" not in str(caught.value)
    assert "sentinel_alpha" not in str(caught.value)


def test_missing_column_fails_closed(tmp_path: Path) -> None:
    _world(tmp_path, drop_column="grp")
    with pytest.raises(CalibrationError, match="columns_present") as caught:
        _load(tmp_path)
    assert "sentinel_alpha" not in str(caught.value)


def test_malformed_bytes_fail_closed(tmp_path: Path) -> None:
    _world(tmp_path)
    (tmp_path / "invented_mix.csv").write_bytes(b"\xff")
    with pytest.raises(CalibrationError, match="readable") as caught:
        _load(tmp_path)
    assert "sentinel" not in str(caught.value)


def test_missing_required_file_fails_closed(tmp_path: Path) -> None:
    _world(tmp_path)
    (tmp_path / "invented_mix.csv").unlink()
    with pytest.raises(CalibrationError, match="readable") as caught:
        _load(tmp_path)
    assert "sentinel" not in str(caught.value)


def test_missing_required_declaration_fails_closed(tmp_path: Path) -> None:
    _world(tmp_path)
    path = tmp_path / "declared_format.json"
    payload = json.loads(path.read_text())
    payload["further_tables"] = [
        item for item in payload["further_tables"] if item["role"] != "nationality_mix"
    ]
    path.write_text(json.dumps(payload))
    with pytest.raises(CalibrationError, match="missing_further_entry") as caught:
        _load(tmp_path)
    assert "sentinel" not in str(caught.value)


def test_duplicate_cell_fails_closed(tmp_path: Path) -> None:
    _world(
        tmp_path,
        nat_rows=(("A", "sentinel_alpha", "41"), ("A", "sentinel_alpha", "43")),
    )
    with pytest.raises(CalibrationError, match="one_row_per_cell") as caught:
        _load(tmp_path)
    assert "sentinel_alpha" not in str(caught.value)


def test_invalid_activity_and_category_fail_closed(tmp_path: Path) -> None:
    _world(tmp_path, nat_rows=(("Z", "sentinel_alpha", "41"),))
    with pytest.raises(CalibrationError, match="codes") as caught:
        _load(tmp_path)
    assert "sentinel_alpha" not in str(caught.value)
    _world(tmp_path, nat_rows=(("A", "NotAToken", "41"),))
    with pytest.raises(CalibrationError, match="codes") as caught:
        _load(tmp_path)
    assert "NotAToken" not in str(caught.value)


def test_declared_names_hash_and_successful_read(tmp_path: Path) -> None:
    _world(tmp_path, nat_file="other_mix.csv", pay_file="other_spread.csv")
    loaded = _load(tmp_path)
    assert loaded.nationality.file_name == "other_mix.csv"
    assert loaded.salary.file_name == "other_spread.csv"
    for table, name in (
        (loaded.nationality, "other_mix.csv"),
        (loaded.salary, "other_spread.csv"),
    ):
        digest = hashlib.sha256((tmp_path / name).read_bytes()).hexdigest()
        assert table.sha256 == digest
    assert loaded.nationality.rows[0]["grp"] == "sentinel_alpha"
    assert loaded.gender.status == "not_drawn"
    assert loaded.gender.table is None


def test_absent_gender_entry_is_not_drawn(tmp_path: Path) -> None:
    _world(tmp_path)
    loaded = _load(tmp_path)
    assert loaded.gender.status == "not_drawn"
    assert loaded.gender.table is None


def test_absent_gender_file_is_not_drawn(tmp_path: Path) -> None:
    _world(
        tmp_path,
        gender=_decl("gender_mix", "invented_gender.csv", GENDER_COLUMNS),
    )
    loaded = _load(tmp_path)
    assert loaded.gender.status == "not_drawn"
    assert loaded.gender.table is None


def test_malformed_present_gender_fails(tmp_path: Path) -> None:
    _world(
        tmp_path,
        gender=_decl("gender_mix", "invented_gender.csv", GENDER_COLUMNS),
    )
    (tmp_path / "invented_gender.csv").write_bytes(b"\xffsentinel_gender")
    with pytest.raises(CalibrationError) as caught:
        _load(tmp_path)
    assert "not_drawn" not in str(caught.value)
    assert "sentinel_gender" not in str(caught.value)


def test_present_gender_draws_from_the_private_file_only(tmp_path: Path) -> None:
    _world(
        tmp_path,
        gender=_decl("gender_mix", "invented_gender.csv", GENDER_COLUMNS),
    )
    _write(
        tmp_path / "invented_gender.csv",
        tuple(name for name, _kind in GENDER_COLUMNS),
        (("1", "A", "sentinel_gamma", "47"),),
    )
    loaded = _load(tmp_path)
    assert loaded.gender.status == "drawn"
    assert loaded.gender.table is not None
    assert loaded.gender.table.rows[0]["grp"] == "sentinel_gamma"


@pytest.mark.parametrize(
    "grant,mounts,role",
    [
        (None, MOUNTS, ROLE),
        (SandboxGrant(MOUNTS, "other_role"), MOUNTS, ROLE),
        (SandboxGrant(frozenset({"other_mount"}), ROLE), MOUNTS, ROLE),
        (GRANT, MOUNTS, ""),
        (GRANT, frozenset(), ROLE),
    ],
)
def test_sandbox_refusal_does_not_read(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    grant: SandboxGrant | None,
    mounts: frozenset[str],
    role: str,
) -> None:
    _world(tmp_path)
    tables, declaration = handed_further(tmp_path)
    declared = read_declaration(declaration)
    seen: list[str] = []
    real_is_file = Path.is_file

    def is_file(self: Path) -> bool:
        seen.append("is_file")
        return real_is_file(self)

    def read_bytes(self: Path) -> bytes:
        seen.append("read_bytes")
        raise AssertionError("direct_read")

    monkeypatch.setattr(Path, "is_file", is_file)
    monkeypatch.setattr(Path, "read_bytes", read_bytes)
    with pytest.raises(CalibrationError, match="sandbox_refused") as caught:
        load_further(
            Recorded(tables, seen),
            declared,
            REFERENCE,
            grant,
            needed_mounts=mounts,
            needed_role=role,
        )
    assert seen == []
    assert "sentinel_alpha" not in str(caught.value)


def test_sentinels_stay_out_of_reports_and_errors(tmp_path: Path) -> None:
    _world(
        tmp_path,
        nat_rows=(("A", "sentinel_alpha", "41"), ("B", "sentinel_beta", "43")),
        pay_rows=(("A", "basic", "p50", "47.5"), ("B", "net", "p50", "48.5")),
        gender=_decl("gender_mix", "invented_gender.csv", GENDER_COLUMNS),
    )
    _write(
        tmp_path / "invented_gender.csv",
        tuple(name for name, _kind in GENDER_COLUMNS),
        (("1", "A", "sentinel_gamma", "47"),),
    )
    log: list[str] = []
    loaded = _load(tmp_path, log=log)
    parts = list(log)
    for report in loaded.reports:
        parts.append(report.file)
        parts.extend(report.column_names)
        for rule in report.rules:
            parts.append(rule.rule)
            parts.extend(rule.places)
            parts.extend(rule.problems)
    blob = "\n".join(parts)
    for sentinel in (
        "sentinel_alpha",
        "sentinel_beta",
        "sentinel_gamma",
        "47.5",
        "48.5",
    ):
        assert sentinel not in blob
        assert sentinel in str(loaded.nationality.rows) + str(loaded.salary.rows) + str(
            loaded.gender.table.rows if loaded.gender.table else ""
        )
    path = tmp_path / "invented_mix.csv"
    rows = list(csv.reader(path.read_text().splitlines()))
    rows.append(rows[1])
    with path.open("w", newline="") as handle:
        csv.writer(handle).writerows(rows)
    with pytest.raises(CalibrationError) as caught:
        _load(tmp_path)
    chain = [str(caught.value)]
    if caught.value.__cause__ is not None:
        chain.append(str(caught.value.__cause__))
    if caught.value.__context__ is not None:
        chain.append(str(caught.value.__context__))
    for text in chain:
        assert "sentinel_alpha" not in text


def test_committed_standin_is_invented_only() -> None:
    folder = ROOT / "custodian/worldgen/calibration/standin"
    expected = {
        "companies.csv": {
            ("A", "national", "s01_09", "3"),
            ("B", "national", "s10_49", "4"),
            ("C", "national", "s50_plus", "2"),
            ("A", "national", "no_payroll", "2"),
        },
        "workforce.csv": {
            ("1", "A", "s01_09", "3", "14"),
            ("2", "B", "s10_49", "3", "21"),
            ("3", "C", "s50_plus", "3", "28"),
            ("4", "*", "*", "3", "35"),
            ("1", "*", "s01_09", "3", "21"),
            ("1", "*", "s01_09", "3", "28"),
        },
    }
    for name, cells in expected.items():
        text = (folder / name).read_text()
        assert "8" * 8 not in text
        assert "1" * 11 not in text
        rows = list(csv.reader(text.splitlines()))
        assert {tuple(row) for row in rows[1:]} == cells
    raw = json.loads((folder / "declared_format.json").read_text())
    assert set(raw) == {"min_companies", "min_employees", "salary_rounding_unit"}


def test_original_loader_accepts_an_extended_format(tmp_path: Path) -> None:
    folder = tmp_path / "sentinel-folder"
    shutil.copytree(ROOT / "custodian/worldgen/calibration/standin", folder)
    path = folder / "declared_format.json"
    raw = json.loads(path.read_text())
    raw["further_tables"] = []
    path.write_text(json.dumps(raw))
    assert load_table(*handed(folder), REFERENCE).companies


def test_path_like_file_name_is_refused(tmp_path: Path) -> None:
    _world(tmp_path)
    path = tmp_path / "declared_format.json"
    raw = json.loads(path.read_text())
    raw["further_tables"][0]["file"] = "invented/mix.csv"
    path.write_text(json.dumps(raw))
    _tables, declaration = handed_further(tmp_path)
    with pytest.raises(CalibrationError, match="declared_format_shape") as caught:
        read_declaration(declaration)
    assert str(caught.value) == "declared_format_shape"


def test_pooled_activity_is_a_valid_code(tmp_path: Path) -> None:
    _world(tmp_path, nat_rows=(("*", "sentinel_alpha", "41"),))
    loaded = _load(tmp_path)
    assert loaded.nationality.rows[0]["act"] == "*"


def test_period_and_share_kinds(tmp_path: Path) -> None:
    columns = (
        ("act", "activity"),
        ("grp", "category"),
        ("n", "whole"),
        ("when", "period"),
        ("part", "share"),
    )
    payload = {
        "min_companies": 1,
        "min_employees": 1,
        "salary_rounding_unit": "1",
        "further_tables": [
            _decl("nationality_mix", "invented_mix.csv", columns),
            _decl("salary_spread", "invented_spread.csv", PAY_COLUMNS),
        ],
    }
    (tmp_path / "declared_format.json").write_text(json.dumps(payload))
    _write(
        tmp_path / "invented_mix.csv",
        tuple(name for name, _kind in columns),
        (("A", "sentinel_alpha", "41", "2018", "0.5"),),
    )
    _write(
        tmp_path / "invented_spread.csv",
        tuple(name for name, _kind in PAY_COLUMNS),
        (("A", "basic", "p50", "47.5"),),
    )
    assert _load(tmp_path).nationality.rows[0]["part"] == "0.5"
    _write(
        tmp_path / "invented_mix.csv",
        tuple(name for name, _kind in columns),
        (("A", "sentinel_alpha", "41", "2018", "1.5"),),
    )
    with pytest.raises(CalibrationError, match="shares") as caught:
        _load(tmp_path)
    assert "1.5" not in str(caught.value)
    _write(
        tmp_path / "invented_mix.csv",
        tuple(name for name, _kind in columns),
        (("A", "sentinel_alpha", "41", "bad-period", "0.5"),),
    )
    with pytest.raises(CalibrationError, match="codes") as caught:
        _load(tmp_path)
    assert "bad-period" not in str(caught.value)


def test_non_positive_amount_uses_the_amount_rule(tmp_path: Path) -> None:
    _world(tmp_path, pay_rows=(("A", "basic", "p50", "0"),))
    with pytest.raises(CalibrationError, match="amounts") as caught:
        _load(tmp_path)
    assert "0" not in str(caught.value).split(";")


def test_identifying_header_is_value_free(tmp_path: Path) -> None:
    _world(tmp_path, extra_header="sentinel_name")
    with pytest.raises(CalibrationError, match="no_identifying_column") as caught:
        _load(tmp_path)
    assert "sentinel_name" not in str(caught.value)
    assert "sentinel_cell" not in str(caught.value)
