"""Reviewed section maps, on invented words and checked invented companies only."""

from __future__ import annotations

import ast
import csv
import hashlib
import itertools
import json
import re
import tempfile
import traceback
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.invented_register import stage_bundle
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.isic import load_isic
from eii_custodian.worldgen.register import activity_sections as sections
from eii_custodian.worldgen.register.reader import _activity_map, read_registers
from eii_custodian.worldgen.start_conditions import StartInputs, _map_there

ROOT = repository_root(Path(__file__))
PACKAGE = ROOT / "custodian/src/eii_custodian"
MODULE = "worldgen/register/activity_sections.py"
REVIEWED = ROOT / "custodian/publicdata/review/activity_sections.map.csv"
ISIC = load_isic(ROOT / "custodian/worldgen/isic_rev4.toml")
HEADER = (
    "activity_text",
    "section",
    "decision",
    "basis",
    "source_id",
    "written_by_maker",
    "read_by_maker",
    "read_on",
)


def row(text: str = "SYN Alpha", **changes: str) -> dict[str, str]:
    return (
        dict(
            zip(
                HEADER,
                (
                    text,
                    "A",
                    "mapped",
                    "text_and_code",
                    "lic_active",
                    "openai",
                    "anthropic",
                    "2031-01-02",
                ),
                strict=True,
            )
        )
        | changes
    )


def write_csv(path: Path, rows: list[dict[str, str]], header=HEADER) -> Path:
    with path.open("w", encoding="utf-8", newline="") as handle:
        handle.write('# Invented credit head with an unmatched "\n')
        writer = csv.DictWriter(handle, fieldnames=header)
        writer.writeheader()
        writer.writerows(rows)
    return path


def read(tmp_path: Path, rows: list[dict[str, str]]):
    return sections.read_activity_sections(
        write_csv(tmp_path / "review.csv", rows), ISIC
    )


def test_committed_file_holds_its_credit_and_only_twice_read_rows(
    tmp_path: Path,
) -> None:
    assert sections.COLUMNS == HEADER
    rows = sections.read_activity_sections(REVIEWED, ISIC)
    # OI-188: one maker writes, another reads every row; doubtful rows stay unmapped.
    assert {row.written_by_maker for row in rows} == {"openai"}
    assert {row.read_by_maker for row in rows} == {"google", "moonshot"}
    counts = sections.count_activity_sections(rows)
    assert counts.mapped == 2287
    assert counts.unmapped_by_basis == {"doubtful": 501, "makers_differ": 34}
    head = [
        line
        for line in REVIEWED.read_text(encoding="utf-8").splitlines()
        if line.startswith("#")
    ]
    assert any(line.startswith("# Retrieval date: 2026-11-23") for line in head)
    assert any("CC-BY-4.0 https://" in line for line in head)
    assert any(line.startswith("# Changes: a section was added") for line in head)
    # The publisher's seven-digit codes never travel with the names.
    assert not [row for row in rows if re.search(r"\d{6}", row.activity_text)]
    made = sections.write_section_map(REVIEWED, tmp_path / "map.json", ISIC)
    assert len(json.loads(made.read_text(encoding="utf-8"))) == counts.mapped
    # A changed or swapped letter leaves every count as it is; this does not.
    assert hashlib.sha256(made.read_bytes()).hexdigest()[:16] == "b0d4d4a67ebb60b8"


def test_valid_rows_and_separate_counts(tmp_path: Path) -> None:
    rows = [
        row(),
        row("SYN Beta", basis="two_texts"),
        row("SYN Doubt", section="", decision="unmapped", basis="doubtful"),
        row("SYN Dispute", section="", decision="unmapped", basis="makers_differ"),
        row("SYN Other", section="", decision="unmapped", basis="doubtful"),
    ]
    parsed = read(tmp_path, rows)
    counts = sections.count_activity_sections(parsed)
    assert counts.mapped == 2
    assert counts.unmapped_by_basis == {"doubtful": 2, "makers_differ": 1}
    assert sections.count_activity_sections(()).unmapped_by_basis == {
        "doubtful": 0,
        "makers_differ": 0,
    }
    assert sections.count_activity_sections(()).mapped == 0
    assert sections.count_activity_sections(parsed) == counts
    assert "SYN" not in repr(parsed)


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("activity_text", "", "activity_sections_text"),
        ("activity_text", " \u00a0 ", "activity_sections_text"),
        ("section", "Z", "activity_sections_section"),
        ("section", "", "activity_sections_section"),
        ("section", "a", "activity_sections_section"),
        ("section", "AB", "activity_sections_section"),
        ("decision", "mapping", "activity_sections_decision"),
        ("basis", "doubtful", "activity_sections_basis"),
        ("source_id", "lic_cancelled", "activity_sections_source"),
        ("written_by_maker", "", "activity_sections_writer"),
        ("read_by_maker", "", "activity_sections_reader"),
        ("read_by_maker", "OpEnAI", "activity_sections_same_maker"),
        ("read_on", "2031/01/02", "activity_sections_date"),
        ("read_on", "2031-1-02", "activity_sections_date"),
        ("read_on", "2031-02-30", "activity_sections_date"),
    ],
)
def test_row_refusals(tmp_path: Path, field: str, value: str, reason: str) -> None:
    with pytest.raises(WorldRefusal, match=f"^{reason}$"):
        read(tmp_path, [row(**{field: value})])


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"section": "A"}, "activity_sections_section"),
        ({"basis": "two_texts"}, "activity_sections_basis"),
    ],
)
def test_unmapped_refusals(
    tmp_path: Path, changes: dict[str, str], reason: str
) -> None:
    valid = row(section="", decision="unmapped", basis="doubtful")
    with pytest.raises(WorldRefusal, match=f"^{reason}$"):
        read(tmp_path, [valid | changes])


@pytest.mark.parametrize(
    "character",
    ["\x00", "\t", "\n", "\r", "\u200b", "\u200e", "\u2028", "\u2029", "\ufeff"],
)
@pytest.mark.parametrize("field", HEADER)
def test_invisible_cells(tmp_path: Path, character: str, field: str) -> None:
    valid = row()
    with pytest.raises(WorldRefusal, match=r"^activity_sections_invisible$"):
        read(tmp_path, [valid | {field: valid[field] + character}])


def test_nbsp_is_allowed_and_fold_matches_reader(tmp_path: Path) -> None:
    parsed = read(tmp_path, [row("SYN\u00a0Alpha")])
    assert parsed[0].activity_text == "SYN\u00a0Alpha"
    source = write_csv(tmp_path / "review.csv", [row("SYN\u00a0Alpha")])
    target = sections.write_section_map(source, tmp_path / "map.json", ISIC)
    assert _activity_map(target)[0] == {"syn alpha": "A"}


@pytest.mark.parametrize(
    "header", [(*HEADER, "extra"), HEADER[:-1], tuple(reversed(HEADER)), ()]
)
def test_header_refused(tmp_path: Path, header: tuple[str, ...]) -> None:
    path = write_csv(tmp_path / "review.csv", [], header)
    with pytest.raises(WorldRefusal, match=r"^activity_sections_header$"):
        sections.read_activity_sections(path, ISIC)


@pytest.mark.parametrize(
    "cells", [[*row().values(), "extra"], list(row().values())[:-1], []]
)
def test_row_width_refused(tmp_path: Path, cells: list[str]) -> None:
    path = write_csv(tmp_path / "review.csv", [])
    with path.open("a", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerow(cells)
    with pytest.raises(Exception) as caught:
        sections.read_activity_sections(path, ISIC)
    assert type(caught.value) is WorldRefusal
    assert str(caught.value) == "activity_sections_cells"


@pytest.mark.parametrize("text", ["SYN Alpha", "  syn  ALPHA ", "syn\u00a0alpha"])
@pytest.mark.parametrize("unmapped", [False, True])
def test_duplicate_folded_text_refused(
    tmp_path: Path, text: str, unmapped: bool
) -> None:
    second = row(text)
    if unmapped:
        second.update(section="", decision="unmapped", basis="doubtful")
    with pytest.raises(WorldRefusal, match=r"^activity_sections_duplicate$"):
        read(tmp_path, [row(), second])


@pytest.mark.parametrize(
    "content,reason",
    [(b"\xff", "activity_sections_file"), (b'"unfinished', "activity_sections_file")],
)
def test_broken_file(tmp_path: Path, content: bytes, reason: str) -> None:
    path = tmp_path / "review.csv"
    path.write_bytes(content)
    with pytest.raises(Exception) as caught:
        sections.read_activity_sections(path, ISIC)
    assert type(caught.value) is WorldRefusal
    assert str(caught.value) == reason


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(WorldRefusal, match=r"^activity_sections_file$"):
        sections.read_activity_sections(tmp_path / "absent", ISIC)


def test_oversized_cell_is_screened(tmp_path: Path) -> None:
    path = write_csv(
        tmp_path / "review.csv", [row("SYN " + "x" * csv.field_size_limit())]
    )
    with pytest.raises(WorldRefusal, match=r"^activity_sections_file$"):
        sections.read_activity_sections(path, ISIC)


@pytest.mark.parametrize("section", ISIC.sections)
def test_every_existing_section_is_accepted(tmp_path: Path, section: str) -> None:
    assert read(tmp_path, [row(section=section)])[0].section == section


def test_counting_one_doubtful_row_and_two_companies(tmp_path: Path) -> None:
    from custodian.tests.test_registers import csv_bytes
    from custodian.tests.worldgen.invented_register import standin_bytes

    biz, _centre = standin_bytes()
    records = list(csv.DictReader(biz["establishments"].decode().splitlines()))
    for record in records:
        if record["business_category"] == "SYN category":
            record["business_category"] = "SYN unmapped"
            break
    bundle, pin, cells = stage_bundle(
        tmp_path, biz_files={"establishments": csv_bytes("establishments", records)}
    )
    source = write_csv(
        tmp_path / "review.csv",
        [
            row("SYN category"),
            row("SYN type", section="B"),
            row("SYN unmapped", section="", decision="unmapped", basis="doubtful"),
        ],
    )
    target = sections.write_section_map(source, tmp_path / "map.json", ISIC)
    result = read_registers(bundle, pin, cells, target)
    counts = sections.count_activity_sections(
        sections.read_activity_sections(source, ISIC)
    )
    assert result.counts["unmapped_activity"] == 2
    assert counts.unmapped_by_basis == {"doubtful": 1, "makers_differ": 0}


def test_refusal_chain_holds_no_row_text(tmp_path: Path) -> None:
    marker = "SYN-SCREENED-WORD"
    path = write_csv(tmp_path / "review.csv", [row(marker, section="Z")])
    with pytest.raises(WorldRefusal, match=r"^activity_sections_section$") as caught:
        sections.read_activity_sections(path, ISIC)
    assert caught.value.__cause__ is None
    assert marker not in "".join(traceback.format_exception(caught.value))
    path.write_bytes(b"\xff" + marker.encode())
    with pytest.raises(WorldRefusal, match=r"^activity_sections_file$") as broken:
        sections.read_activity_sections(path, ISIC)
    assert broken.value.__cause__ is None
    assert marker not in "".join(traceback.format_exception(broken.value))


def test_json_contains_mapped_rows_only(tmp_path: Path) -> None:
    source = write_csv(
        tmp_path / "review.csv",
        [row(), row("SYN Doubt", section="", decision="unmapped", basis="doubtful")],
    )
    target = sections.write_section_map(source, tmp_path / "map.json", ISIC)
    assert json.loads(target.read_bytes()) == {"syn alpha": "A"}
    inputs = StartInputs(
        tmp_path, target, source, ISIC, tmp_path, (), frozenset(), tmp_path
    )
    assert _map_there(inputs)


@pytest.mark.parametrize(
    "rows", [[], [row(section="", decision="unmapped", basis="doubtful")]]
)
def test_no_mapped_rows_no_output(tmp_path: Path, rows: list[dict[str, str]]) -> None:
    source = write_csv(tmp_path / "review.csv", rows)
    target = tmp_path / "map.json"
    with pytest.raises(WorldRefusal, match=r"^activity_sections_no_mapped$"):
        sections.write_section_map(source, target, ISIC)
    assert not target.exists()


def test_existing_target_unchanged(tmp_path: Path) -> None:
    source = write_csv(tmp_path / "review.csv", [row()])
    target = tmp_path / "map.json"
    original = b"SYN previous map bytes"
    target.write_bytes(original)
    with pytest.raises(WorldRefusal, match=r"^activity_sections_target_exists$"):
        sections.write_section_map(source, target, ISIC)
    assert target.read_bytes() == original


def test_row_order_cannot_change_bytes(tmp_path: Path) -> None:
    rows = [
        row("SYN zeta"),
        row("SYN alpha", section="B"),
        row("SYN omega", section="", decision="unmapped", basis="makers_differ"),
    ]
    bodies = set()
    for index, order in enumerate(itertools.permutations(rows)):
        source = write_csv(tmp_path / "review.csv", list(order))
        bodies.add(
            sections.write_section_map(
                source, tmp_path / f"map-{index}.json", ISIC
            ).read_bytes()
        )
    assert len(bodies) == 1
    (body,) = bodies
    assert body.index(b"syn alpha") < body.index(b"syn zeta")


def test_roundtrip_is_compared(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source = write_csv(tmp_path / "review.csv", [row()])
    target = tmp_path / "map.json"
    monkeypatch.setattr(
        sections, "_activity_map", lambda path: ({"syn alpha": "B"}, "")
    )
    with pytest.raises(WorldRefusal, match=r"^activity_sections_roundtrip$"):
        sections.write_section_map(source, target, ISIC)
    assert not target.exists()


def test_roundtrip_refusal_is_screened(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = write_csv(tmp_path / "review.csv", [row()])
    target = tmp_path / "map.json"

    def broken(path: Path):
        raise WorldRefusal("SYN-SCREENED-WORD")

    monkeypatch.setattr(sections, "_activity_map", broken)
    with pytest.raises(WorldRefusal, match=r"^activity_sections_roundtrip$") as caught:
        sections.write_section_map(source, target, ISIC)
    assert caught.value.__cause__ is None
    assert not target.exists()


def test_output_failure_is_closed(tmp_path: Path) -> None:
    source = write_csv(tmp_path / "review.csv", [row()])
    target = tmp_path / "missing" / "map.json"
    with pytest.raises(Exception) as caught:
        sections.write_section_map(source, target, ISIC)
    assert type(caught.value) is WorldRefusal
    assert str(caught.value) == "activity_sections_output"
    assert not target.exists()


def test_write_failure_removes_partial_target(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    source = write_csv(tmp_path / "review.csv", [row()])
    target = tmp_path / "map.json"
    original = Path.open

    class BrokenWriter:
        def __init__(self, handle):
            self.handle = handle

        def __enter__(self):
            self.handle.__enter__()
            return self

        def __exit__(self, *args):
            return self.handle.__exit__(*args)

        def write(self, body: bytes) -> None:
            raise OSError("SYN-SCREENED-WORD")

    def opened(path: Path, *args, **kwargs):
        return (
            BrokenWriter(original(path, *args, **kwargs))
            if path == target
            else original(path, *args, **kwargs)
        )

    monkeypatch.setattr(Path, "open", opened)
    with pytest.raises(Exception) as caught:
        sections.write_section_map(source, target, ISIC)
    assert type(caught.value) is WorldRefusal
    assert str(caught.value) == "activity_sections_output"
    assert caught.value.__cause__ is None
    assert not target.exists()


def test_mapped_and_unmapped_companies(tmp_path: Path) -> None:
    bundle, pin, cells = stage_bundle(tmp_path)
    source = write_csv(
        tmp_path / "review.csv",
        [
            row("SYN category"),
            row("SYN type", section="B"),
            row("SYN unmapped", section="", decision="unmapped", basis="doubtful"),
        ],
    )
    target = sections.write_section_map(source, tmp_path / "map.json", ISIC)
    result = read_registers(bundle, pin, cells, target)
    by_activity = {company.activity_text: company.section for company in result.rows}
    assert by_activity["SYN category"] == "A"
    assert by_activity["SYN unmapped"] is None
    assert result.counts["unmapped_activity"] == 1
    counts = sections.count_activity_sections(
        sections.read_activity_sections(source, ISIC)
    )
    assert counts.mapped == 2
    assert counts.unmapped_by_basis == {"doubtful": 1, "makers_differ": 0}


def section_map_writers(folder: Path) -> list[str]:
    """Find named reviewed-file access or section-map writes outside its owner."""
    failures = []
    for path in sorted(folder.rglob("*.py")):
        relative = path.relative_to(folder).as_posix()
        if relative == MODULE:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        named_paths = set()
        for node in ast.walk(tree):
            if (
                isinstance(node, (ast.Assign, ast.AnnAssign))
                and node.value is not None
                and any(
                    isinstance(part, ast.Constant)
                    and isinstance(part.value, str)
                    and "activity_sections.map.csv" in part.value
                    for part in ast.walk(node.value)
                )
            ):
                targets = (
                    node.targets if isinstance(node, ast.Assign) else [node.target]
                )
                named_paths.update(ast.unparse(target) for target in targets)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = ast.unparse(node.func)
            if name.endswith(("open", "read_csv", "read_text", "read_bytes")) and (
                "activity_sections.map.csv" in ast.unparse(node)
                or any(
                    isinstance(part, ast.Name) and part.id in named_paths
                    for part in ast.walk(node)
                )
            ):
                failures.append(f"{relative}:{node.lineno}:reviewed_file")
            writing = (
                name.endswith((".write_text", ".write_bytes", ".dump"))
                or "write_section_map" in name
            )
            if name.endswith("open"):
                writing = any(
                    isinstance(arg, ast.Constant)
                    and isinstance(arg.value, str)
                    and any(mode in arg.value for mode in "wax+")
                    for arg in [
                        *node.args[1:],
                        *(kw.value for kw in node.keywords if kw.arg == "mode"),
                    ]
                )
            if writing and any(
                token in ast.unparse(node)
                for token in ("activity_map", "section_map", "activity_sections")
            ):
                failures.append(f"{relative}:{node.lineno}:section_map_writer")
    return failures


def test_only_reviewed_module_owns_section_map_io() -> None:
    assert section_map_writers(PACKAGE) == []


@pytest.mark.parametrize(
    "body",
    [
        'open("activity_sections.map.csv")',
        'path = Path("activity_sections.map.csv"); path.read_bytes()',
        'section_map.write_text("{}")',
        "path.write_bytes(json.dumps(activity_map).encode())",
        'open(section_map, "w")',
        'open(section_map, mode="x")',
    ],
)
def test_guard_names_second_module(tmp_path: Path, body: str) -> None:
    (tmp_path / "other.py").write_text(body)
    assert section_map_writers(tmp_path)[0].startswith("other.py:1:")


@settings(deadline=None)
@given(
    st.text(alphabet='abc XYZ\u00a0éع,"', min_size=1, max_size=150).filter(
        lambda word: bool(word.strip())
    )
)
def test_generated_words_roundtrip_through_existing_reader(text: str) -> None:
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder)
        source = write_csv(root / "review.csv", [row("SYN " + text)])
        target = sections.write_section_map(source, root / "map.json", ISIC)
        oracle = root / "oracle.json"
        oracle.write_text(json.dumps({"SYN " + text: "A"}))
        assert _activity_map(target)[0] == _activity_map(oracle)[0]


def test_writer_uses_the_shared_reviewed_mapping(tmp_path: Path, monkeypatch) -> None:
    assert hasattr(sections, "section_mapping")
    parsed = read(tmp_path, [row()])
    calls = []

    def derive(rows):
        calls.append(rows)
        return {"syn shared derivation": "B"}

    monkeypatch.setattr(sections, "section_mapping", derive)
    target = sections.write_section_map(
        tmp_path / "review.csv", tmp_path / "map.json", ISIC
    )
    assert calls == [parsed]
    assert target.read_bytes() == b'{"syn shared derivation": "B"}\n'


def test_shared_mapping_is_pure_and_omits_unmapped_rows(tmp_path: Path) -> None:
    assert hasattr(sections, "section_mapping")
    rows = read(
        tmp_path,
        [
            row(" SYN  ALPHA "),
            row("SYN Beta", section="B"),
            row("SYN doubt", section="", decision="unmapped", basis="doubtful"),
        ],
    )
    original = tuple(rows)
    first = sections.section_mapping(rows)
    assert first == {"syn alpha": "A", "syn beta": "B"}
    first["syn alpha"] = "B"
    assert sections.section_mapping(tuple(reversed(rows))) == {
        "syn alpha": "A",
        "syn beta": "B",
    }
    assert rows == original
    assert sections.section_mapping(()) == {}
