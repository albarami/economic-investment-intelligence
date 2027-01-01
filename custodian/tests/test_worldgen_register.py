"""Invented register adapter tests on the checked bundle (S4-T02)."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.invented_register import (
    FRAME_CELLS,
    STANDIN_FILES,
    loaded_bundle,
    stage_bundle,
    standin_bytes,
    write_activity_map,
)
from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from eii_custodian.publicdata.registers.contracts import row_identity
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.register.reader import read_registers

ROOT = repository_root(Path(__file__))
CONFIG = ROOT / "custodian/worldgen/register"


def read(tmp_path: Path, mapping: object | None = None):
    bundle, pin, cells = stage_bundle(tmp_path)
    return read_registers(bundle, pin, cells, write_activity_map(tmp_path, mapping))


def test_register_membership_and_links(tmp_path: Path):
    loaded, _bundle, _pin, _cells = loaded_bundle(tmp_path)
    result = read(tmp_path)
    bundle_rows = loaded.tables["pub_register_company"]
    assert len(result.rows) == len(bundle_rows)
    assert result.counts["without_usable_number"] == 4
    assert result.counts["fc_register"] == 2
    assert result.counts["biz_register"] == 12
    assert result.counts["no_date"] == 2
    assert result.counts["later_issue"] == 1
    shared = [
        row
        for row in result.rows
        if row.name in {"SYN Register Shared Left", "SYN Register Shared Right"}
    ]
    assert len(shared) == 2
    assert shared[0].key != shared[1].key
    assert shared[0].legal_key != shared[1].legal_key
    assert shared[0].legal_key == shared[0].key
    assert shared[1].legal_key == shared[1].key
    assert all(row.key.startswith("ROW-") for row in shared)
    bundle_keys = {row["registration_number"] for row in bundle_rows}
    assert {row.key for row in result.rows} == bundle_keys
    assert any(row.cell is None for row in result.rows)
    assert any(row.cell is not None for row in result.rows)
    text = json.dumps(result.counts)
    assert all(row.key not in text for row in result.rows)
    assert all(row.name not in text for row in result.rows)


def test_english_name_wins_and_arabic_falls_back(tmp_path: Path):
    result = read(tmp_path)
    mapped = next(row for row in result.rows if row.key == "701001")
    arabic_only = next(row for row in result.rows if row.key == "701004")
    assert mapped.name == "SYN Register Mapped"
    assert arabic_only.name == "SYN سجل عربي فقط"


def test_activity_date_and_cell_counts(tmp_path: Path):
    result = read(tmp_path)
    by_key = {row.key: row for row in result.rows}
    assert by_key["701001"].activity_text == "SYN category"
    assert by_key["701001"].section == "A"
    assert by_key["701004"].activity_text == "SYN type"
    assert by_key["701004"].section == "B"
    assert by_key["701005"].activity_text is None
    assert by_key["701005"].section is None
    assert by_key["701006"].section is None
    assert by_key["701007"].eligible is False
    assert by_key["701001"].eligible is True
    centre = next(row for row in result.rows if row.key == "70101")
    assert centre.activity_text is None
    assert centre.eligible is True
    assert centre.cell is None
    assert result.counts["missing_activity"] == 3
    assert result.counts["unmapped_activity"] == 1
    assert result.counts["pending_activity"] == 0
    assert result.counts["no_point"] == 1
    assert result.counts["outside_frame"] == 1
    assert result.counts["later_issue"] == 1
    for key in (
        "without_usable_number",
        "no_point",
        "outside_frame",
        "missing_activity",
        "unmapped_activity",
        "pending_activity",
        "later_issue",
        "no_date",
        "biz_register",
        "fc_register",
    ):
        assert key in result.counts
        assert isinstance(result.counts[key], int)


def test_rows_sorted_by_source_and_key(tmp_path: Path):
    result = read(tmp_path)
    ordered = tuple((row.source, row.key) for row in result.rows)
    assert ordered == tuple(sorted(ordered))


def test_hashes_hold_no_company_value(tmp_path: Path):
    bundle, pin, cells = stage_bundle(tmp_path)
    mapping = write_activity_map(tmp_path)
    result = read_registers(bundle, pin, cells, mapping)
    loaded, *_ = loaded_bundle(tmp_path / "again")
    assert result.hashes["manifest"] == loaded.manifest_sha256
    assert result.hashes["pin"] == loaded.pin_sha256
    assert (
        result.hashes["pub_register_company"]
        == loaded.table_sha256["pub_register_company"]
    )
    assert (
        result.hashes["activity_map"]
        == hashlib.sha256(mapping.read_bytes()).hexdigest()
    )
    assert result.hashes["frame"] == loaded.manifest["frame_sha256"]
    blob = json.dumps(result.hashes)
    assert all(row.key not in blob for row in result.rows)
    assert all(row.name not in blob for row in result.rows)


def test_excluded_rows_still_reach_name_check(tmp_path: Path):
    result = read(tmp_path)
    english, arabic = result.names["biz_register"]
    assert len(english) == 12
    assert len(arabic) == 12
    assert "SYN Register No Activity" in english
    centre_en, centre_ar = result.names["fc_register"]
    assert len(centre_en) == 2
    assert len(centre_ar) == 2


def test_status_and_nationality_columns_are_read(tmp_path: Path):
    first = read(tmp_path)
    biz, fc = standin_bytes()
    text = biz["establishments"].decode("utf-8").splitlines()
    header = text[0].split(",")
    rows = list(csv.DictReader(text))
    for row in rows:
        for field in (
            "registration_status",
            "licence_status",
            "registration_expiry_date",
            "licence_expiry_date",
            "licence_issue_date",
            "nationality_group",
            "establishment_nationality",
            "branches",
        ):
            if field == "branches":
                continue
            row[field] = "SYN-ignored" if "date" not in field else "2025-11-01"
            if field in {
                "registration_expiry_date",
                "licence_expiry_date",
                "licence_issue_date",
            }:
                row[field] = "2025-11-01"
            elif field in {"registration_status", "licence_status"}:
                row[field] = "SYN-ignored"
    from custodian.tests.test_registers import csv_bytes

    planted = csv_bytes("establishments", rows)
    other = tmp_path / "other"
    other.mkdir()
    bundle, pin, cells = stage_bundle(other, biz_files={"establishments": planted})
    second = read_registers(bundle, pin, cells, write_activity_map(other))
    assert [(r.key, r.name, r.cell, r.eligible) for r in first.rows] == [
        (r.key, r.name, r.cell, r.eligible) for r in second.rows
    ]
    assert first.counts == second.counts
    planted_row = next(row for row in second.rows if row.source == "biz_register")
    assert planted_row.licence_status == "SYN-ignored"
    assert planted_row.registration_status == "SYN-ignored"
    assert planted_row.establishment_nationality == "SYN-ignored"
    assert planted_row.licence_issue_date == "2025-11-01"
    del header, fc


@pytest.mark.parametrize(
    "plant,reason",
    [
        ("missing_bundle", "register_bundle_missing"),
        ("frame", "frame_hash_mismatch"),
        ("map_shape", "source_shape"),
        ("map_missing", "register_input"),
    ],
)
def test_register_plants(tmp_path: Path, plant: str, reason: str):
    bundle, pin, cells = stage_bundle(tmp_path)
    mapping = write_activity_map(tmp_path)
    if plant == "missing_bundle":
        bundle = tmp_path / "absent"
    if plant == "frame":
        cells = frozenset({next(iter(FRAME_CELLS))})
    if plant == "map_shape":
        mapping = write_activity_map(tmp_path, ["SYN"])
    if plant == "map_missing":
        mapping = tmp_path / "missing-map.json"
    with pytest.raises(WorldRefusal) as caught:
        read_registers(bundle, pin, cells, mapping)
    assert str(caught.value) == reason
    assert caught.value.__cause__ is None
    text = str(caught.value)
    assert "SYN" not in text
    assert "701001" not in text
    assert str(tmp_path) not in text


def test_missing_name_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    loaded, bundle, pin, cells = loaded_bundle(tmp_path)
    rows = [dict(row) for row in loaded.tables["pub_register_company"]]
    rows[0]["name_en"] = None
    rows[0]["name_ar"] = None
    planted = type(loaded)(
        tables={**loaded.tables, "pub_register_company": tuple(rows)},
        manifest=loaded.manifest,
        manifest_sha256=loaded.manifest_sha256,
        pin_sha256=loaded.pin_sha256,
        table_sha256=loaded.table_sha256,
        coverage=loaded.coverage,
        receipts=loaded.receipts,
        current=loaded.current,
    )
    monkeypatch.setattr(
        "eii_custodian.worldgen.register.reader.load_bundle",
        lambda *_args, **_kwargs: planted,
        raising=False,
    )
    with pytest.raises(WorldRefusal) as caught:
        read_registers(bundle, pin, cells, write_activity_map(tmp_path))
    assert str(caught.value) == "missing_name"
    assert "SYN" not in str(caught.value)


def test_repeated_key_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    loaded, bundle, pin, cells = loaded_bundle(tmp_path)
    rows = list(loaded.tables["pub_register_company"])
    planted_rows = (*rows, dict(rows[0]))
    planted = type(loaded)(
        tables={**loaded.tables, "pub_register_company": planted_rows},
        manifest=loaded.manifest,
        manifest_sha256=loaded.manifest_sha256,
        pin_sha256=loaded.pin_sha256,
        table_sha256=loaded.table_sha256,
        coverage=loaded.coverage,
        receipts=loaded.receipts,
        current=loaded.current,
    )
    monkeypatch.setattr(
        "eii_custodian.worldgen.register.reader.load_bundle",
        lambda *_args, **_kwargs: planted,
        raising=False,
    )
    with pytest.raises(WorldRefusal) as caught:
        read_registers(bundle, pin, cells, write_activity_map(tmp_path))
    assert str(caught.value) == "duplicate_key"


def test_loader_other_failure_is_register_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    bundle, pin, cells = stage_bundle(tmp_path)

    def boom(*_args, **_kwargs):
        raise TypeError("planted")

    monkeypatch.setattr(
        "eii_custodian.worldgen.register.reader.load_bundle", boom, raising=False
    )
    with pytest.raises(WorldRefusal) as caught:
        read_registers(bundle, pin, cells, write_activity_map(tmp_path))
    assert str(caught.value) == "register_input"
    assert caught.value.__cause__ is None
    assert "planted" not in str(caught.value)


def test_malformed_company_row_is_register_input(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    loaded, bundle, pin, cells = loaded_bundle(tmp_path)
    rows = [dict(row) for row in loaded.tables["pub_register_company"]]
    del rows[0]["source_id"]
    planted = type(loaded)(
        tables={**loaded.tables, "pub_register_company": tuple(rows)},
        manifest=loaded.manifest,
        manifest_sha256=loaded.manifest_sha256,
        pin_sha256=loaded.pin_sha256,
        table_sha256=loaded.table_sha256,
        coverage=loaded.coverage,
        receipts=loaded.receipts,
        current=loaded.current,
    )
    monkeypatch.setattr(
        "eii_custodian.worldgen.register.reader.load_bundle",
        lambda *_args, **_kwargs: planted,
        raising=False,
    )
    with pytest.raises(WorldRefusal) as caught:
        read_registers(bundle, pin, cells, write_activity_map(tmp_path))
    assert str(caught.value) == "register_input"
    assert caught.value.__cause__ is None


def test_fine_cell_inside_frame(tmp_path: Path):
    result = read(tmp_path)
    slash = next(row for row in result.rows if row.key == "701008/2")
    assert slash.cell == h3_cell_nine()


def h3_cell_nine() -> int:
    import h3

    return h3.str_to_int(h3.latlng_to_cell(4.25, 3.25, 9))


def test_standin_has_declared_number_forms():
    rows = list(
        csv.DictReader(STANDIN_FILES["establishments.csv"].read_text().splitlines())
    )
    numbers = [row["registration_number"] for row in rows]
    assert any(n.isascii() and n.isdigit() and len(n) == 6 for n in numbers)
    assert any(n.isascii() and n.isdigit() and len(n) != 6 for n in numbers)
    assert any(n and not n.replace("/", "").isdigit() for n in numbers)
    assert "" in numbers
    assert any("/" in n for n in numbers)


def test_byte_inputs_are_hashed_before_use(tmp_path: Path):
    bundle, pin, cells = stage_bundle(tmp_path)
    mapping = tmp_path / "activity.json"
    mapping.write_text('{ "syn category" : "A", "syn type" : "B" }')
    result = read_registers(bundle, pin, cells, mapping)
    assert (
        result.hashes["activity_map"]
        == hashlib.sha256(mapping.read_bytes()).hexdigest()
    )
    other = frozenset({next(iter(cells))})
    with pytest.raises(WorldRefusal) as caught:
        read_registers(bundle, pin, other, mapping)
    assert str(caught.value) == "frame_hash_mismatch"


@pytest.mark.parametrize(
    "bad", [[], {"SYN": 1}, {"SYN": False}, {"SYN": []}, {"SYN": {}}]
)
def test_activity_map_shape_refusal(tmp_path: Path, bad: object):
    bundle, pin, cells = stage_bundle(tmp_path)
    mapping = write_activity_map(tmp_path, bad)
    with pytest.raises(WorldRefusal) as caught:
        read_registers(bundle, pin, cells, mapping)
    assert str(caught.value) == "source_shape"


@pytest.mark.parametrize("bad", [frozenset(), "not-cells"])
def test_frame_shape_refusal(tmp_path: Path, bad: object):
    bundle, pin, cells = stage_bundle(tmp_path)
    mapping = write_activity_map(tmp_path)
    with pytest.raises(WorldRefusal) as caught:
        read_registers(bundle, pin, bad, mapping)  # type: ignore[arg-type]
    assert str(caught.value) in {
        "frame_schema",
        "register_input",
        "frame_hash_mismatch",
    }
    del cells


def test_register_and_calibration_values_leave_no_output_path(tmp_path: Path) -> None:
    """Register refusals emit no company value, key or path."""
    bundle, pin, cells = stage_bundle(tmp_path)
    mapping = write_activity_map(tmp_path)
    result = read_registers(bundle, pin, cells, mapping)
    assert result.rows
    with pytest.raises(WorldRefusal) as caught:
        read_registers(bundle, pin, frozenset({next(iter(cells))}), mapping)
    text = str(caught.value)
    for row in result.rows:
        assert row.key not in text
        assert row.name not in text
    assert str(bundle) not in text
    assert str(pin) not in text


_IDENTIFIER_SHAPED = re.compile(
    r"(?<![0-9A-Za-z,.:/_#-])(?:\d{8}|\d{11})(?![0-9A-Za-z,_-]|\.\d)"
)
_TOKEN_BOUNDARY = r"(?<![0-9A-Za-z_-]){}(?![0-9A-Za-z_-])"


def _standin_numbers() -> frozenset[str]:
    numbers: set[str] = set()
    with STANDIN_FILES["establishments.csv"].open(
        newline="", encoding="utf-8"
    ) as handle:
        for row in csv.DictReader(handle):
            value = (row.get("registration_number") or "").strip()
            if value:
                numbers.add(value)
    with STANDIN_FILES["companies.csv"].open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            value = (row.get("qfc_number") or "").strip()
            if value:
                numbers.add(value)
    return frozenset(numbers)


_BINARY_SUFFIXES = {".pyc", ".png", ".whl", ".zip"}


def _custodian_text_files() -> list[Path]:
    return sorted(
        path
        for path in (ROOT / "custodian").rglob("*")
        if path.is_file()
        and "__pycache__" not in path.parts
        and path.suffix not in _BINARY_SUFFIXES
    )


def _standin_syn_cells() -> frozenset[str]:
    cells: set[str] = set()
    for path in STANDIN_FILES.values():
        with path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                cells.update(
                    value.strip()
                    for value in row.values()
                    if value and value.strip().startswith("SYN Register")
                )
    return frozenset(cells)


def _standin_rows() -> frozenset[str]:
    return frozenset(
        line
        for path in STANDIN_FILES.values()
        for line in path.read_text(encoding="utf-8").splitlines()[1:]
        if line
    )


_EXCLUDED_PARTS = {
    ".agents",
    ".claude",
    ".devin",
    ".git",
    ".hypothesis",
    ".mypy_cache",
    ".overnight",
    ".pytest_cache",
    ".ruff_cache",
    ".venv",
    "__pycache__",
    "data",
    "node_modules",
}


def _repository_surfaces() -> list[Path]:
    surfaces: list[Path] = []
    for folder, dirs, files in os.walk(ROOT):
        dirs[:] = [name for name in dirs if name not in _EXCLUDED_PARTS]
        for name in files:
            path = Path(folder) / name
            if any(part in _EXCLUDED_PARTS for part in path.relative_to(ROOT).parts):
                continue
            surfaces.append(path)
    return sorted(surfaces)


def _is_built_page(path: Path) -> bool:
    """Whether the file is output of the web build, which holds library code.

    A minified library has numbers of eight digits of its own, such as a power
    of two. Its sources are scanned in full; the built files are still searched
    for every value of the invented register.
    """
    return path.relative_to(ROOT).parts[:2] == ("web", "dist")


_ALLOWED_TOKEN_SURFACES = frozenset(
    {
        ROOT / "PROGRESS.md",
        ROOT / "custodian/tests/test_worldgen_register.py",
        ROOT / "custodian/tests/worldgen/invented_register.py",
        ROOT / "custodian/tests/worldgen/test_register_no_base_cell.py",
        ROOT / "custodian/tests/worldgen/test_register_own_key.py",
        ROOT / "custodian/tests/worldgen/test_register_names.py",
        ROOT / "custodian/tests/worldgen/test_register_source_guard.py",
        *STANDIN_FILES.values(),
    }
)


def test_standin_register_values_never_leave_the_register() -> None:
    numbers = _standin_numbers()
    assert numbers
    assert all(
        token.startswith("SYN")
        or (
            token.replace("/", "").isascii()
            and token.replace("/", "").isdigit()
            and len(token.replace("/", "")) < 8
        )
        for token in numbers
    )
    wide = [
        re.compile(_TOKEN_BOUNDARY.format(re.escape(token)))
        for token in (
            {number for number in numbers if number.startswith("SYN")}
            | set(_standin_syn_cells())
        )
    ]
    rows = _standin_rows()
    digit = [
        re.compile(_TOKEN_BOUNDARY.format(re.escape(token)))
        for token in numbers
        if not token.startswith("SYN")
    ]
    for path in _repository_surfaces():
        text = path.read_text(encoding="utf-8", errors="replace")
        if not _is_built_page(path):
            assert _IDENTIFIER_SHAPED.search(text) is None, path
        if path in _ALLOWED_TOKEN_SURFACES:
            continue
        assert all(pattern.search(text) is None for pattern in wide), path
        assert all(row not in text for row in rows), path
    for path in _custodian_text_files():
        text = path.read_text(encoding="utf-8", errors="replace")
        if path in _ALLOWED_TOKEN_SURFACES:
            continue
        assert all(pattern.search(text) is None for pattern in digit), path


def test_repository_scan_inventory_is_nonempty_and_tracked() -> None:
    surfaces = _repository_surfaces()
    assert surfaces
    for expected in (
        ROOT / "TASKS.md",
        ROOT / "AGENTS.md",
        Path(__file__).resolve(),
        *STANDIN_FILES.values(),
    ):
        assert expected in surfaces
    assert all(
        part not in _EXCLUDED_PARTS
        for path in surfaces
        for part in path.relative_to(ROOT).parts
    )


def test_scan_refuses_a_log_leak_under_an_overnight_ancestor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / ".overnight" / "worktrees" / "checkout"
    repo.mkdir(parents=True)
    (repo / "TASKS.md").write_text("tasks\n", encoding="utf-8")
    leaked = repo / "brief.log"
    leaked.write_text(
        "planted " + sorted(_standin_syn_cells())[0] + "\n", encoding="utf-8"
    )
    monkeypatch.setattr(sys.modules[__name__], "ROOT", repo)
    with pytest.raises(AssertionError):
        test_standin_register_values_never_leave_the_register()
    leaked.unlink()
    test_standin_register_values_never_leave_the_register()


def test_a_built_page_is_searched_for_values_and_not_for_number_shapes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "repository"
    built = repo / "web/dist/assets/library.js"
    source = repo / "web/src/library.ts"
    near = repo / "web/distance/library.js"
    for path in (built, source, near):
        path.parent.mkdir(parents=True)
    monkeypatch.setattr(sys.modules[__name__], "ROOT", repo)
    shape = "const size = " + str(2**25) + ";\n"

    built.write_text(shape, encoding="utf-8")
    test_standin_register_values_never_leave_the_register()

    for elsewhere in (source, near):
        elsewhere.write_text(shape, encoding="utf-8")
        with pytest.raises(AssertionError, match=re.escape(elsewhere.name)):
            test_standin_register_values_never_leave_the_register()
        elsewhere.unlink()

    built.write_text(sorted(_standin_syn_cells())[0], encoding="utf-8")
    with pytest.raises(AssertionError, match=re.escape(built.name)):
        test_standin_register_values_never_leave_the_register()


_TREE_PARTS = (
    "a",
    "src",
    "docs",
    ".git",
    ".overnight",
    "data",
    "__pycache__",
    "datax",
    "x.data",
    "note.log",
    "TASKS.md",
)


@given(
    st.lists(
        st.lists(st.sampled_from(_TREE_PARTS), min_size=1, max_size=3).map(tuple),
        min_size=0,
        max_size=12,
        unique=True,
    )
)
@settings(
    max_examples=25,
    deadline=None,
    suppress_health_check=[HealthCheck.function_scoped_fixture],
)
def test_repository_surfaces_lists_exactly_the_unexcluded_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, paths: list[tuple[str, ...]]
) -> None:
    import tempfile

    import hypothesis

    files = set(paths)
    hypothesis.assume(
        all(
            tuple(parts[:index]) not in files
            for parts in paths
            for index in range(1, len(parts))
        )
    )
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder) / ".overnight" / "checkout"
        root.mkdir(parents=True)
        expected: set[Path] = set()
        for parts in paths:
            target = root.joinpath(*parts)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text("x\n", encoding="utf-8")
            if not any(part in _EXCLUDED_PARTS for part in parts):
                expected.add(target)
        monkeypatch.setattr(sys.modules[__name__], "ROOT", root)
        surfaces = _repository_surfaces()
    assert set(surfaces) == expected
    assert surfaces == sorted(surfaces)
    del tmp_path


def test_shared_number_row_identities_match_the_bundle(tmp_path: Path):
    loaded, *_ = loaded_bundle(tmp_path)
    result = read(tmp_path)
    expected = {
        row_identity("b2c3d4e5f6a7b8c9d0e1"),
        row_identity("c3d4e5f6a7b8c9d0e1f2"),
    }
    got = {
        row.key
        for row in result.rows
        if row.name in {"SYN Register Shared Left", "SYN Register Shared Right"}
    }
    assert got == expected
    assert expected <= {
        row["registration_number"] for row in loaded.tables["pub_register_company"]
    }


def test_pending_activity_is_known_but_not_mapped(tmp_path):
    result = read(tmp_path, {"syn category": None, "syn type": "B"})
    pending = [
        row
        for row in result.rows
        if row.activity_text
        and " ".join(row.activity_text.casefold().split()) == "syn category"
    ]
    assert pending and all(row.section is None for row in pending)
    assert result.counts["pending_activity"] == len(pending)
    assert result.counts["unmapped_activity"] == 1
    assert result.counts["missing_activity"] == 3


@given(
    st.dictionaries(
        st.text(alphabet="abc", min_size=1, max_size=8),
        st.one_of(st.none(), st.sampled_from(["A", "B"])),
        max_size=12,
    )
)
@settings(max_examples=30, deadline=None)
def test_activity_map_accepts_only_text_or_pending(mapping):
    import tempfile

    from eii_custodian.worldgen.register.reader import _activity_map

    with tempfile.TemporaryDirectory() as folder:
        path = write_activity_map(Path(folder), mapping)
        parsed, digest = _activity_map(path)
        assert parsed == mapping
        assert digest == hashlib.sha256(path.read_bytes()).hexdigest()


def test_activity_map_duplicate_folded_word_refused(tmp_path):
    from eii_custodian.worldgen.register.reader import _activity_map

    path = write_activity_map(tmp_path, {"SYN Pending": None, " syn  pending ": "A"})
    with pytest.raises(WorldRefusal, match=r"^source_shape$"):
        _activity_map(path)
