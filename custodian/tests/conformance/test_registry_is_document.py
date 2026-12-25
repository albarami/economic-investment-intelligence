"""The stored registry is document 03, sections 7.2 and 7.3, read whole.

The whole reading is compared with the whole stored file, so the next change of
either section is red here until the registry is written again from it.
"""

import json
import re
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.conformance.constants import RELEASE_CATALOGUE
from eii_custodian.conformance.release_parse import (
    NAME_RE,
    _pieces,
    parse_catalogue,
    parse_columns,
    parse_release_contract,
    parse_segment,
    section,
    split_top,
    write_release_registry,
)
from eii_custodian.conformance.release_tables import REGISTRY, _load_registry

ROOT = repository_root(Path(__file__).parent)
DOCUMENT = ROOT / "docs" / "03_DATA_CONTRACTS.md"
DECISION = (
    ROOT
    / "docs"
    / "decisions"
    / "0200-one-fact-unit-for-atlas-trade-in-whole-current-us-dollars.md"
)
SNAPSHOT = (
    ROOT
    / "custodian"
    / "src"
    / "eii_custodian"
    / "conformance"
    / "release_registry.json"
)
TESTS = Path(__file__).parent
_NO_WRITER = r"^section 7\.2 row of alpha_table names no writer$"

_NAMES = st.from_regex(r"[a-z][a-z0-9_]{0,11}", fullmatch=True)
# The writer forms of section 7.2, as main's catalogue states them.
_WRITERS = frozenset(
    {"publicdata", "privacy", "mobility", "release", "publicdata, release"}
)
# The open disagreements of section 7.3, each with its open item.
_D1 = "disagreement D1, open (OI-556)"
_D3 = "disagreement D3, open (OI-557)"
_GRAVITY_FLAGS = ("contig", "common_language", "colonial_link", "trade_agreement")
_BENCHMARKS = (
    "pub_wdi_benchmark",
    "pub_unctad_fdi_benchmark",
    "pub_weo_benchmark",
    "pub_ilostat_benchmark",
)
_OPEN_MARKS = {
    **{("pub_gravity_bilateral", flag): _D1 for flag in _GRAVITY_FLAGS},
    **{
        (table, column): _D3
        for table in _BENCHMARKS
        for column in ("currency", "price_basis")
    },
}
_ATLAS_TRADE = (
    "pub_atlas_country_product_year",
    "pub_atlas_country_partner_product_year",
)
_MARK = re.compile(r"disagreement D[0-9]+, open(?: \(OI-[0-9]+\))?")
# The settled mark, assembled here so that this file does not hold it.
_SETTLED = "disagreement D" + "2"
# Decision 0200 item 4: the stage that each of the two bounds governs.
_BOUND_WORDS = (
    "configured bounds on the publisher files",
    "retains `total_digits: 12` and `fractional_digits: 6`",
    "maximum fractional digit count within the twelve total digits of that"
    " representation",
    "grants no extra fractional places at input and requires no zero padding",
)


def _text() -> str:
    return DOCUMENT.read_text(encoding="utf-8")


def _column(table: dict[str, object], name: str) -> dict[str, object]:
    columns = table["columns"]
    assert isinstance(columns, list)
    found = [
        column
        for column in columns
        if isinstance(column, dict) and column.get("name") == name
    ]
    assert len(found) == 1, name
    return found[0]


def test_the_whole_reading_is_the_whole_stored_registry() -> None:
    reading = parse_release_contract(_text())
    raw = SNAPSHOT.read_text(encoding="utf-8")
    stored = json.loads(raw)
    assert sorted(set(reading) ^ set(stored)) == []
    assert list(reading) == list(stored)
    assert [name for name in reading if reading[name] != stored[name]] == []
    identical = write_release_registry(reading) == raw
    assert identical, "the stored registry is not what the writer gives for document 03"


def test_the_catalogue_names_are_section_7_2_and_main_holds_the_same() -> None:
    from eii_core.manifest import CATALOGUE

    names = frozenset(parse_catalogue(_text()))
    assert names == RELEASE_CATALOGUE
    assert names | {"release_manifest"} == frozenset(REGISTRY)
    assert names == frozenset(table.name for table in CATALOGUE)


def test_the_registry_names_the_writer_of_each_catalogue_table_as_main_does() -> None:
    from eii_core.manifest import CATALOGUE

    reading = parse_release_contract(_text())
    stored = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    for table in CATALOGUE:
        assert reading[table.name].get("writer") == table.writer, table.name
        assert stored[table.name].get("writer") == table.writer, table.name
        assert REGISTRY[table.name].writer == table.writer, table.name
        assert table.writer in _WRITERS, table.name
    assert reading["release_manifest"].get("writer") == ""
    assert REGISTRY["release_manifest"].writer == ""


def _catalogue(cell: str) -> str:
    """An invented section 7.2 of one row, with the given 'Written by' cell."""
    return (
        "### 7.2 Table catalogue\n\n"
        "| Table | Class | Grain | Key | Written by | Read by (tools) |\n"
        "|---|---|---|---|---|---|\n"
        f"| `alpha_table` | Public | row | `alpha` | {cell} | none |\n\n"
        "### 7.3 Columns\n"
    )


def test_the_writer_is_read_from_the_cell_and_not_from_its_note() -> None:
    cases = {
        "`privacy`": "privacy",
        "`privacy` (from the `mobility` feed)": "privacy",
        "`mobility` (after the privacy engine, from released `presence_count`)": (
            "mobility"
        ),
        "`publicdata`, `release` (lineage nodes)": "publicdata, release",
    }
    for cell, writer in cases.items():
        assert parse_catalogue(_catalogue(cell))["alpha_table"].get("writer") == (
            writer
        ), cell


@pytest.mark.parametrize(
    "cell",
    ["privacy", "", "(from the `mobility` feed)"],
    ids=["no backticks", "empty cell", "a name in the note only"],
)
def test_a_catalogue_row_that_names_no_writer_is_refused(cell: str) -> None:
    """Without its writer a table could not be kept out of a Public release."""
    with pytest.raises(ValueError, match=_NO_WRITER):
        parse_catalogue(_catalogue(cell))


def test_a_catalogue_row_without_the_writer_cell_is_refused() -> None:
    short = _catalogue("`privacy`").replace(" | `privacy` | none |", " |")
    assert "| `alpha_table` | Public | row | `alpha` |\n" in short
    with pytest.raises(ValueError, match=_NO_WRITER):
        parse_catalogue(short)


@given(
    writers=st.lists(
        st.sampled_from(["publicdata", "privacy", "mobility", "release"]),
        min_size=1,
        max_size=3,
        unique=True,
    ),
    note=st.lists(_NAMES, max_size=3),
)
def test_any_note_after_the_writers_leaves_the_writers(
    writers: list[str], note: list[str]
) -> None:
    cell = ", ".join(f"`{writer}`" for writer in writers)
    if note:
        cell += " (from " + " and ".join(f"`{name}`" for name in note) + ")"
    found = parse_catalogue(_catalogue(cell))["alpha_table"].get("writer")
    assert found == ", ".join(writers)


def _columns_section(tables: list[str], reasons: list[str]) -> str:
    """An invented section 7.3: the columns table, then a table of another kind."""
    rows = "".join(f"| `{name}` | `alpha` string |\n" for name in tables)
    other = "".join(f"| `{name}` | Words about `alpha`. |\n" for name in reasons)
    return (
        "### 7.3 Columns\n\n"
        "| Table | Columns |\n|---|---|\n"
        f"{rows}\n"
        "| Reason code | Refusal |\n|---|---|\n"
        f"{other}\n"
        "The following closed lists\n"
    )


def test_a_reason_code_table_inside_section_7_3_is_no_release_table() -> None:
    reading = parse_release_contract(_text())
    assert "accident_zone_reconciliation" not in reading
    assert "pub_accident_zone" in reading
    tables, _notes = parse_columns(_columns_section(["alpha_table"], ["alpha_reason"]))
    assert list(tables) == ["alpha_table"]


@given(
    tables=st.lists(_NAMES, min_size=1, max_size=4, unique=True),
    reasons=st.lists(_NAMES, min_size=1, max_size=4, unique=True),
)
def test_only_the_rows_under_the_columns_header_are_tables(
    tables: list[str], reasons: list[str]
) -> None:
    found, _notes = parse_columns(_columns_section(tables, reasons))
    assert list(found) == tables


def _named(values: list[str]) -> str:
    """Names as the document lists them: `a`, `b` and `c`."""
    ticked = [f"`{value}`" for value in values]
    if len(ticked) == 1:
        return ticked[0]
    return ", ".join(ticked[:-1]) + " and " + ticked[-1]


def test_closed_values_named_in_words_are_the_closed_list() -> None:
    """Section 7.3 pub_place: display_context is one of three values, or null."""
    columns, note = parse_segment(
        "`display_context` string (Y, nullable text with closed values"
        " `absorbed`, `showcase` and `outside`)"
    )
    assert note == ""
    assert [(c["name"], c["logical"], c["null"], c["closed"]) for c in columns] == [
        ("display_context", "string", "nullable", ("absorbed", "showcase", "outside"))
    ]
    column = _column(parse_release_contract(_text())["pub_place"], "display_context")
    assert column["closed"] == ["absorbed", "showcase", "outside"]
    assert column["null"] == "nullable"


def test_a_word_that_only_contains_the_introducer_names_no_closed_list() -> None:
    """`closed values` is matched as whole words: `disclosed values` is prose."""
    columns, note = parse_segment(
        "`alpha` string (Y, text with disclosed values `absorbed` and `outside`)"
    )
    assert note == ""
    assert [(c["name"], c["null"], c["closed"]) for c in columns] == [
        ("alpha", "nullable", ())
    ]


@given(values=st.lists(_NAMES, min_size=1, max_size=5, unique=True))
def test_any_names_after_closed_values_are_the_closed_list(values: list[str]) -> None:
    columns, note = parse_segment(
        f"`alpha` string (Y, nullable text with closed values {_named(values)})"
    )
    assert note == ""
    assert [(c["name"], c["null"], c["closed"]) for c in columns] == [
        ("alpha", "nullable", tuple(values))
    ]


def _pieces_of(text: str) -> dict[tuple[str, str], str]:
    """Each column piece of section 7.3, by table and column."""
    body = section(text, "### 7.3 Columns", "The following closed lists")
    found: dict[tuple[str, str], str] = {}
    for line in body.splitlines():
        if not line.startswith("| `"):
            continue
        cells = [cell.strip() for cell in line.strip().strip("|").split("|")]
        for segment in split_top(cells[1], ";"):
            for piece in _pieces(segment):
                column = NAME_RE.match(piece)
                if column is None:
                    continue
                for table in NAME_RE.findall(cells[0]):
                    found.setdefault((table, column.group(1)), piece)
    return found


def test_the_settled_mark_is_gone_and_the_open_marks_stand_at_their_twelve_columns() -> (
    None
):
    text = _text()
    body = section(text, "### 7.3 Columns", "The following closed lists")
    marks = {
        key: found.group(0)
        for key, piece in _pieces_of(text).items()
        if (found := _MARK.search(piece)) is not None
    }
    assert marks == _OPEN_MARKS
    assert len(re.findall(r"disagreement D[0-9]", body)) == len(_OPEN_MARKS) == 12
    assert _SETTLED not in text
    reading = parse_release_contract(text)
    stored = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    for table, name in _OPEN_MARKS:
        for source in (reading, stored):
            column = _column(source[table], name)
            facets = [column[key] for key in ("null", "closed", "low", "high")]
            assert facets == ["nullable", [], None, None], (table, name)
            assert column["pattern"] == "", (table, name)


def test_no_test_of_the_suite_holds_the_settled_mark() -> None:
    holders = sorted(
        path.name
        for path in TESTS.glob("*.py")
        if _SETTLED in path.read_text(encoding="utf-8")
    )
    assert holders == []


def test_the_atlas_rows_name_the_stage_of_each_bound_in_the_words_of_the_decision() -> (
    None
):
    """Decision 0200 item 4: 12 and 0 at the publisher's input, 12 and 6 finished."""
    decision = " ".join(DECISION.read_text(encoding="utf-8").replace(">", " ").split())
    pieces = _pieces_of(_text())
    for words in _BOUND_WORDS:
        assert words in decision, words
        for table in _ATLAS_TRADE:
            assert words in pieces[(table, "finished_measure")], (table, words)
    for table in _ATLAS_TRADE:
        piece = pieces[(table, "finished_measure")]
        assert "decision 0200 item 4" in piece, table
        assert "`fractional_digits: 0`" in piece, table


def _stored_copy(tmp_path: Path, change: dict[str, object]) -> Path:
    """A copy of the stored registry with one change to the entry of release_unit."""
    stored = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    stored["release_unit"] = {**stored["release_unit"], **change}
    path = tmp_path / "release_registry.json"
    path.write_text(json.dumps(stored, ensure_ascii=False), encoding="utf-8")
    return path


def test_an_unchanged_copy_of_the_stored_registry_loads_as_the_registry(
    tmp_path: Path,
) -> None:
    assert _load_registry(_stored_copy(tmp_path, {})) == REGISTRY


@pytest.mark.parametrize(
    "writer", ["", None, ["privacy"]], ids=["empty", "null", "a list"]
)
def test_a_stored_catalogue_entry_that_names_no_writer_is_refused(
    tmp_path: Path, writer: object
) -> None:
    """One change, the writer: it decides what a public_only release may hold."""
    path = _stored_copy(tmp_path, {"writer": writer})
    with pytest.raises(
        TypeError, match=r"^release registry entry of release_unit names no writer$"
    ):
        _load_registry(path)


def test_a_stored_catalogue_entry_without_the_writer_field_is_refused(
    tmp_path: Path,
) -> None:
    stored = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    del stored["release_unit"]["writer"]
    path = tmp_path / "release_registry.json"
    path.write_text(json.dumps(stored, ensure_ascii=False), encoding="utf-8")
    with pytest.raises(
        TypeError, match=r"^release registry entry of release_unit names no writer$"
    ):
        _load_registry(path)


def _loader_columns() -> list[tuple[str, str, bool]]:
    """Name, logical type and nullability of the store table, as main's loader writes it."""
    from eii_product.store.release_check import RELEASE_MANIFEST_COLUMNS

    return [
        (column.name, column.logical_type, column.nullable)
        for column in RELEASE_MANIFEST_COLUMNS
    ]


def test_the_store_only_table_has_the_loaders_columns_in_the_loaders_order() -> None:
    """Section 7.3 with the scalars of section 8, beside the loader's own list."""
    reading = parse_release_contract(_text())["release_manifest"]
    read = [
        (column["name"], column["logical"], column["null"] != "never")
        for column in reading["columns"]
    ]
    stored = [
        (column.name, column.logical, column.null != "never")
        for column in REGISTRY["release_manifest"].columns
    ]
    assert read == _loader_columns()
    assert stored == _loader_columns()
    assert [name for name, _logical, nullable in read if nullable] == [
        "fc_register_sha256"
    ]
    # It stays a store table: no file of its own in either release kind.
    assert reading["parquet_catalogue"] is False
    assert "release_manifest" not in RELEASE_CATALOGUE


@pytest.mark.parametrize(
    "words",
    ["Its scalar `release_kind` is", "Scalars common to both kinds are"],
    ids=["the kind", "the common scalars"],
)
def test_a_section_8_that_does_not_name_its_scalars_is_refused(words: str) -> None:
    """One change, one sentence of section 8: the store row cannot be read."""
    text = _text()
    assert text.count(words) == 1
    with pytest.raises(ValueError, match=r"^section 8 names no scalar fields$"):
        parse_release_contract(text.replace(words, "Stand-in words"))
