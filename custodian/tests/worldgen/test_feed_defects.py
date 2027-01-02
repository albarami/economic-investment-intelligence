"""S4-T04, SYN-46: the faults of an administrative feed, planted at a stated rate and counted.

Invented rows only. The feed check and the linkage are called as they stand.
"""

import csv
import hashlib
import io
import re
from collections.abc import Iterator
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import pytest
import yaml
from builders import ident, person, write_catalogue
from custodian.tests.repository_root import repository_root
from hypothesis import given
from hypothesis import strategies as st
from linkage_fixtures import (
    CELL_A,
    E_A,
    INVENTED_LINK_KEY,
    WORKER_NATIONALITIES,
    link_work,
    one_establishment_world,
    residence,
    salary_file,
    salary_record,
    spell,
)

from eii_custodian.conformance.constants import (
    CONTRACT_TABLES,
    CROCKFORD,
    PLACEHOLDERS,
)
from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.identifiers import normalise
from eii_custodian.conformance.models import FeedDependencies
from eii_custodian.conformance.report import Report
from eii_custodian.linkage import link
from eii_custodian.linkage.link_report import LinkageReport
from eii_custodian.worldgen.feed_defects import (
    FREE_TITLE,
    KINDS,
    NOISE_FORMS,
    RATE_KEYS,
    REFUSALS,
    DefectCounts,
    FeedDefectRefusal,
    noisy,
    planned_counts,
    plant_defects,
)

Row = dict[str, str]
ROOT = repository_root(Path(__file__))
MANIFEST = ROOT / "custodian/worldgen/calibration_manifest.yaml"
DOCUMENT = ROOT / "docs/05_SYNTHETIC_WORLD_AND_SIMULATION.md"
MONTH = "2026-01"
PEOPLE = 1000
TABLES = ("employment_spell", "salary_file", "salary_record", "residence")
IDENTIFIERS = ("person_id", "establishment_id", "employer_establishment_id", "file_id")
LINKED = ("linked_job_month.csv", "linked_resident_month.csv", "linkage_report.json")
FEEDS = ("employment.v1", "wages.v1", "residence.v1")

# Document 05, section 3.1, the four `feed.` rows, typed by hand as exact fractions:
# the default, the two ends of the range, and the sweep in rising order.
BY_HAND = {
    "feed.identifier_noise_rate": ("1/100", ("1/200", "1/50")),
    "feed.placeholder_rate": ("1/500", ("1/1000", "1/200")),
    "feed.unmapped_occupation_rate": ("1/50", ("1/100", "1/20")),
    "feed.duplicate_person_rate": ("1/200", ("1/500", "1/100")),
}
MIDDLE = {key: Fraction(value) for key, (value, _ends) in BY_HAND.items()}
UPPER = {key: Fraction(ends[1]) for key, (_value, ends) in BY_HAND.items()}
DOCUMENT_ROW = re.compile(
    r"^\| `(feed\.[a-z_]+)` \| ASSUMED \| ([0-9.]+)% "
    r"\(([0-9.]+)% to ([0-9.]+)%; sweep ([0-9.]+)/([0-9.]+)/([0-9.]+)\) ",
    re.MULTILINE,
)


def _rates(**kinds: Fraction) -> dict[str, Fraction]:
    """All four rates, nought unless a kind is named."""
    return {key: kinds.get(kind, Fraction(0)) for kind, key in RATE_KEYS.items()}


def _sweep(key: str) -> tuple[Fraction, Fraction, Fraction]:
    value, (low, high) = BY_HAND[key]
    return Fraction(low), Fraction(value), Fraction(high)


def _rows(table: str, count: int) -> list[Row]:
    """Invented rows of one table, one person or file each."""
    people = [person(index) for index in range(1, count + 1)]
    if table == "employment_spell":
        return [spell(MONTH, item, E_A) for item in people]
    if table == "salary_record":
        return [
            salary_record(1, str(index), item) for index, item in enumerate(people, 1)
        ]
    if table == "residence":
        return [residence(MONTH, item, CELL_A) for item in people]
    return [
        salary_file(index, E_A, MONTH, "0.00", "0") for index in range(1, count + 1)
    ]


def _drain(stream: Iterator[Row]) -> tuple[list[Row], DefectCounts]:
    rows: list[Row] = []
    while True:
        try:
            rows.append(next(stream))
        except StopIteration as stop:
            return rows, stop.value


def _planted(
    table: str, source: list[Row], rates: dict[str, Fraction], seed: str = "seed-one"
) -> tuple[list[Row], DefectCounts]:
    return _drain(plant_defects(table, iter(source), len(source), rates, seed))


def _bytes(rows: list[Row]) -> bytes:
    handle = io.StringIO()
    writer = csv.writer(handle)
    for row in rows:
        writer.writerow([f"{name}={value}" for name, value in row.items()])
    return handle.getvalue().encode("utf-8")


def _faults(source: list[Row], out: list[Row]) -> dict[int, set[str]]:
    """Tell from the output alone what was done to each source row, in its order."""
    found: dict[int, set[str]] = {}
    cursor = 0
    for position, row in enumerate(source):
        got = out[cursor]
        cursor += 1
        kinds: set[str] = set()
        if cursor < len(out) and out[cursor] == got:
            kinds.add("duplicate")
            cursor += 1
        for name in row:
            if got[name] == row[name]:
                continue
            if name in IDENTIFIERS:
                kinds.add("placeholder" if got[name] in PLACEHOLDERS else "noise")
            elif name in ("occupation_text", "occupation_code"):
                kinds.add("free_title")
            else:
                kinds.add("another field")
        assert list(got) == list(row)
        if kinds:
            found[position] = kinds
    assert cursor == len(out)
    return found


def _total(counts: DefectCounts) -> int:
    return counts.noise + counts.placeholder + counts.free_title + counts.duplicate


# T1 ------------------------------------------------------------------------


def test_t1_the_four_entries_equal_the_document() -> None:
    manifest = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
    written = {key: entry for key, entry in manifest.items() if key.startswith("feed.")}
    assert sorted(written) == sorted(BY_HAND) == sorted(RATE_KEYS.values())
    document = {
        match.group(1): tuple(Fraction(text) / 100 for text in match.groups()[1:])
        for match in DOCUMENT_ROW.finditer(DOCUMENT.read_text(encoding="utf-8"))
    }
    assert sorted(document) == sorted(BY_HAND)
    for key, entry in written.items():
        low, value, high = _sweep(key)
        assert entry["status"] == "ASSUMED", key
        assert sorted(entry) == ["range", "rule", "status", "sweep", "value"], key
        assert all(type(text) is str for text in (entry["value"], *entry["range"]))
        assert Fraction(entry["value"]) == value, key
        assert [Fraction(text) for text in entry["range"]] == [low, high], key
        assert [Fraction(text) for text in entry["sweep"]] == [low, value, high], key
        assert document[key] == (value, low, high, low, value, high), key


# Table, rows, kind, and the count by hand at the low end, the default and the high end.
# employment_spell has two identifier fields a row; the other tables one.
HAND_COUNTS = (
    ("employment_spell", 1000, "noise", (10, 20, 40)),
    ("employment_spell", 1000, "placeholder", (2, 4, 10)),
    ("employment_spell", 1000, "free_title", (10, 20, 50)),
    ("employment_spell", 1000, "duplicate", (2, 5, 10)),
    # 80 fields: 0.4, 0.8 and 1.6 fields of noise; 0.08, 0.16 and 0.4 placeholders.
    ("employment_spell", 40, "noise", (1, 1, 2)),
    ("employment_spell", 40, "placeholder", (1, 1, 1)),
    # 40 rows: 0.4, 0.8 and 2 titles; 0.08, 0.2 and 0.4 doubled rows.
    ("employment_spell", 40, "free_title", (1, 1, 2)),
    ("employment_spell", 40, "duplicate", (1, 1, 1)),
    ("salary_record", 1000, "noise", (5, 10, 20)),
    ("salary_record", 1000, "placeholder", (1, 2, 5)),
    ("salary_record", 1000, "free_title", (0, 0, 0)),
    ("salary_record", 1000, "duplicate", (2, 5, 10)),
    ("salary_record", 40, "noise", (1, 1, 1)),
    ("salary_record", 40, "placeholder", (1, 1, 1)),
    ("salary_record", 40, "duplicate", (1, 1, 1)),
    ("residence", 1000, "noise", (5, 10, 20)),
    ("residence", 1000, "placeholder", (1, 2, 5)),
    ("residence", 1000, "free_title", (0, 0, 0)),
    ("residence", 1000, "duplicate", (2, 5, 10)),
    ("residence", 40, "noise", (1, 1, 1)),
    ("residence", 40, "placeholder", (1, 1, 1)),
    ("residence", 40, "duplicate", (1, 1, 1)),
    ("salary_file", 1000, "noise", (5, 10, 20)),
    ("salary_file", 1000, "placeholder", (0, 0, 0)),
    ("salary_file", 1000, "free_title", (0, 0, 0)),
    ("salary_file", 1000, "duplicate", (0, 0, 0)),
    ("salary_file", 40, "noise", (1, 1, 1)),
)


@pytest.mark.parametrize("table,rows,kind,expected", HAND_COUNTS)
def test_t1_counts_by_hand(
    table: str, rows: int, kind: str, expected: tuple[int, int, int]
) -> None:
    manifest = yaml.safe_load(MANIFEST.read_text(encoding="utf-8"))
    key = RATE_KEYS[kind]
    sweep = [Fraction(text) for text in manifest[key]["sweep"]]
    assert tuple(sweep) == _sweep(key)
    for rate, by_hand in zip(sweep, expected, strict=True):
        counts = planned_counts(table, rows, _rates(**{kind: rate}))
        assert getattr(counts, kind) == by_hand, (table, rows, kind, str(rate))
        assert _total(counts) == by_hand


def test_t1_half_goes_up_and_nought_stays_nought() -> None:
    half = _rates(duplicate=Fraction(1, 200))
    # 2.5, 1.5 and 0.5 doubled rows.
    assert planned_counts("residence", 500, half).duplicate == 3
    assert planned_counts("residence", 300, half).duplicate == 2
    assert planned_counts("residence", 100, half).duplicate == 1
    # 2.4 doubled rows stay 2.
    assert planned_counts("residence", 480, half).duplicate == 2
    assert planned_counts("residence", 0, MIDDLE) == DefectCounts(0, 0, 0, 0)
    assert planned_counts("residence", 1000, _rates()) == DefectCounts(0, 0, 0, 0)
    assert planned_counts("employment_spell", 1000, MIDDLE) == DefectCounts(
        20, 4, 20, 5
    )
    assert planned_counts("residence", 1000, MIDDLE) == DefectCounts(10, 2, 0, 5)


# T2 ------------------------------------------------------------------------

# The choice of one seed, written down once: another build must make the same one.
PINNED = "229c57d5b6e7243bafce6fece9c2c182c17451a0980902f5fe224ccf64cd76e4"


@pytest.mark.parametrize("table", TABLES)
def test_t2_one_seed_one_choice_and_the_other_rows_untouched(table: str) -> None:
    source = _rows(table, 1000)
    kept = [dict(row) for row in source]
    first, counted = _planted(table, source, MIDDLE, "seed-one")
    again, recounted = _planted(table, source, MIDDLE, "seed-one")
    other, other_counted = _planted(table, source, MIDDLE, "seed-two")
    assert source == kept
    assert counted == recounted == other_counted == planned_counts(table, 1000, MIDDLE)
    assert _bytes(first) == _bytes(again)
    assert _bytes(first) != _bytes(other)
    faults = _faults(source, first)
    # Every row without a fault is the source row, at its place in the order.
    assert len(faults) == _total(counted)
    assert len(first) == len(source) + counted.duplicate
    # Spread over the table, and not the first rows.
    assert sorted(faults) != list(range(len(faults)))
    assert {position * 4 // len(source) for position in faults} == {0, 1, 2, 3}
    assert set(faults) != set(_faults(source, other))


def test_t2_the_choice_is_the_same_in_every_build() -> None:
    source = _rows("employment_spell", 1000)
    first, _counts = _planted("employment_spell", source, MIDDLE, "seed-one")
    assert hashlib.sha256(_bytes(first)).hexdigest() == PINNED


def test_t2_another_table_gets_another_choice() -> None:
    source = _rows("residence", 1000)
    record_like, _ = _planted("salary_record", source, MIDDLE, "seed-one")
    home, _ = _planted("residence", source, MIDDLE, "seed-one")
    assert set(_faults(source, record_like)) != set(_faults(source, home))


# N8: a case of its own ------------------------------------------------------


@pytest.mark.parametrize("table", ("employment_spell", "salary_record", "residence"))
def test_no_row_carries_two_kinds(table: str) -> None:
    source = _rows(table, 400)
    rates = _rates(
        noise=Fraction(1, 10),
        placeholder=Fraction(1, 400),
        free_title=Fraction(1, 10),
        duplicate=Fraction(1, 400),
    )
    for number in range(25):
        out, counts = _planted(table, source, rates, f"seed-{number}")
        faults = _faults(source, out)
        assert all(len(kinds) == 1 for kinds in faults.values())
        assert all(kinds <= set(KINDS) for kinds in faults.values())
        assert len(faults) == _total(counts)
        for kind in KINDS:
            held = sum(1 for kinds in faults.values() if kinds == {kind})
            assert held == getattr(counts, kind), (kind, number)


# T3 ------------------------------------------------------------------------

BODY = st.text(alphabet=CROCKFORD, min_size=8, max_size=8).filter(
    lambda body: len(set(body)) > 1
)


def _form_of(text: str) -> str:
    if "\u00a0" in text:
        return "no_break_space"
    if " " in text:
        return "space"
    if any("\u0660" <= character <= "\u0669" for character in text):
        return "arabic_indic_digits"
    assert text == text.lower()
    return "lower_case"


@given(BODY, st.sampled_from(NOISE_FORMS), st.integers(min_value=0, max_value=10**9))
def test_t3_each_form_normalises_back(body: str, form: str, pick: int) -> None:
    first = ident("P", body)
    made = noisy(first, form, pick)
    assert made != first
    assert normalise(made) == first


@given(
    st.lists(BODY, min_size=1, max_size=12, unique=True),
    st.text(min_size=1, max_size=8),
)
def test_t3_drawn_noise_normalises_back(bodies: list[str], seed: str) -> None:
    source = [residence(MONTH, ident("P", body), CELL_A) for body in bodies]
    out, counts = _planted("residence", source, _rates(noise=Fraction(1)), seed)
    assert counts == DefectCounts(len(source), 0, 0, 0)
    for before, after in zip(source, out, strict=True):
        assert after["person_id"] != before["person_id"]
        assert normalise(after["person_id"]) == before["person_id"]
        assert {**after, "person_id": before["person_id"]} == before


def test_t3_each_of_the_four_forms_is_used_where_the_number_allows() -> None:
    source = _rows("employment_spell", 400)
    for wanted, rate in (
        (1, Fraction(1, 800)),
        (2, Fraction(1, 400)),
        (3, Fraction(3, 800)),
    ):
        out, counts = _planted("employment_spell", source, _rates(noise=rate))
        assert counts.noise == wanted
        forms = _noise_forms(source, out)
        assert len(forms) == wanted and len(set(forms)) == wanted
    out, counts = _planted("employment_spell", source, _rates(noise=Fraction(1, 20)))
    forms = _noise_forms(source, out)
    assert counts.noise == len(forms) == 40
    assert {form: forms.count(form) for form in NOISE_FORMS} == dict.fromkeys(
        NOISE_FORMS, 10
    )
    assert {name for name, _form in _noise_fields(source, out)} == {
        "person_id",
        "establishment_id",
    }


def _noise_fields(source: list[Row], out: list[Row]) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for before, after in zip(source, out, strict=True):
        for name in IDENTIFIERS:
            if name in before and after[name] != before[name]:
                assert normalise(after[name]) == before[name]
                found.append((name, _form_of(after[name])))
    return found


def _noise_forms(source: list[Row], out: list[Row]) -> list[str]:
    return [form for _name, form in _noise_fields(source, out)]


# T4 to T7: through the feed check and the linkage ---------------------------


def _clean(count: int) -> dict[str, list[Row]]:
    people = [person(index) for index in range(1, count + 1)]
    return {
        "employment_spell": [spell(MONTH, item, E_A) for item in people],
        "salary_file": [salary_file(1, E_A, MONTH, f"{3000 * count}.00", str(count))],
        "salary_record": [
            salary_record(1, str(index), item) for index, item in enumerate(people, 1)
        ],
        "residence": [residence(MONTH, item, CELL_A) for item in people],
    }


class _World:
    """The four invented bundles of one month, checked and, on pass alone, linked."""

    def __init__(self, folder: Path, tables: dict[str, list[Row]]) -> None:
        self.folder = folder
        self.bundles, self.structure = one_establishment_world(
            folder / "in",
            spells=tables["employment_spell"],
            files=tables["salary_file"],
            records=tables["salary_record"],
            homes=tables["residence"],
        )
        cells = folder / "cells.csv"
        write_catalogue(cells, ((CELL_A, "9", "true"),))
        self.reports: dict[str, Report] = {
            contract: check_feed(
                self.bundles[contract],
                contract,
                folder / "unread-a",
                folder / "unread-b",
                cells,
                FeedDependencies(register_months=self.structure),
                WORKER_NATIONALITIES.values,
            )
            for contract in FEEDS
        }
        self.out = folder / "out"

    def count(self, contract: str, rule_id: str, reason: str) -> int:
        return sum(
            entry.count
            for entry in self.reports[contract].entries
            if (entry.rule_id, entry.reason) == (rule_id, reason)
        )

    def link_on_pass(self) -> LinkageReport | None:
        """The writers' rule at the base: a feed that is refused goes no further."""
        if any(report.verdict != "pass" for report in self.reports.values()):
            return None
        return link(
            self.bundles,
            self.structure,
            INVENTED_LINK_KEY,
            self.out,
            WORKER_NATIONALITIES,
            work_parent=link_work(self.out),
        )

    def linked(self) -> dict[str, bytes]:
        return {name: (self.out / name).read_bytes() for name in LINKED}


@pytest.fixture(scope="module")
def clean_world(tmp_path_factory: pytest.TempPathFactory) -> _World:
    world = _World(tmp_path_factory.mktemp("clean"), _clean(PEOPLE))
    assert {report.verdict for report in world.reports.values()} == {"pass"}
    report = world.link_on_pass()
    assert report is not None
    assert (report.linked_job_months, report.linked_resident_months) == (PEOPLE, PEOPLE)
    assert (report.merged_spells, report.rejected_identifiers) == (0, 0)
    return world


def _with(
    tables: dict[str, list[Row]], rates: dict[str, Fraction], *names: str
) -> tuple[dict[str, list[Row]], dict[str, DefectCounts]]:
    """Plant in the named tables alone and leave the others as they are."""
    made = dict(tables)
    counts: dict[str, DefectCounts] = {}
    for name in names:
        made[name], counts[name] = _planted(name, tables[name], rates, "world-seed")
    return made, counts


def test_t4_noise_alone_passes_and_links_like_the_clean_feed(
    tmp_path: Path, clean_world: _World
) -> None:
    tables = _clean(PEOPLE)
    made, counts = _with(tables, _rates(noise=Fraction(1, 20)), *TABLES)
    assert {name: held.noise for name, held in counts.items()} == {
        "employment_spell": 100,
        "salary_file": 1,
        "salary_record": 50,
        "residence": 50,
    }
    assert all(_total(held) == held.noise for held in counts.values())
    for name in TABLES:
        assert len(_noise_forms(tables[name], made[name])) == counts[name].noise
    assert set(
        _noise_forms(tables["employment_spell"], made["employment_spell"])
    ) == set(NOISE_FORMS)
    world = _World(tmp_path, made)
    assert {contract: report.verdict for contract, report in world.reports.items()} == {
        contract: "pass" for contract in FEEDS
    }
    # Each repaired field is counted in a note of its table, and a note refuses
    # nothing. The counts are those planted above, typed here by hand.
    assert {contract: report.text() for contract, report in world.reports.items()} == {
        "employment.v1": "DAT-02 SPELLING_REPAIRED_EMPLOYMENT_SPELL 100 pass\nfeed",
        "wages.v1": (
            "DAT-02 SPELLING_REPAIRED_SALARY_FILE 1 pass\n"
            "DAT-02 SPELLING_REPAIRED_SALARY_RECORD 50 pass\n"
            "feed"
        ),
        "residence.v1": "DAT-02 SPELLING_REPAIRED_RESIDENCE 50 pass\nfeed",
    }
    assert world.link_on_pass() is not None
    assert world.linked() == clean_world.linked()


def test_t5_free_titles_pass_and_stand_without_a_group(
    tmp_path: Path, clean_world: _World
) -> None:
    tables = _clean(PEOPLE)
    made, counts = _with(tables, _rates(free_title=Fraction(1, 50)), "employment_spell")
    planted = counts["employment_spell"]
    assert planted == DefectCounts(0, 0, 20, 0)
    free = [
        row for row in made["employment_spell"] if row["occupation_text"] == FREE_TITLE
    ]
    assert len(free) == 20 and all(row["occupation_code"] == "" for row in free)
    assert all(
        row["occupation_text"] != FREE_TITLE for row in tables["employment_spell"]
    )
    world = _World(tmp_path, made)
    assert world.reports["employment.v1"].verdict == "pass"
    # The twenty planted titles are counted in one note, and nothing else is said.
    assert world.reports["employment.v1"].text() == (
        "DAT-31 TITLE_NOT_LISTED 20 pass\nfeed"
    )
    report = world.link_on_pass()
    assert report is not None

    def without_group(body: bytes) -> int:
        rows = csv.DictReader(io.StringIO(body.decode("utf-8")))
        return sum(1 for row in rows if row["occupation_code"] == "")

    assert without_group(clean_world.linked()["linked_job_month.csv"]) == 0
    assert without_group(world.linked()["linked_job_month.csv"]) == planted.free_title
    # The linkage report stays as it is; the feed report counts the free titles.
    assert (
        world.linked()["linkage_report.json"]
        == clean_world.linked()["linkage_report.json"]
    )


@pytest.mark.parametrize(
    "table,contract,expected",
    [
        ("employment_spell", "employment.v1", 4),
        ("salary_record", "wages.v1", 2),
        ("residence", "residence.v1", 2),
    ],
)
def test_t6_placeholders_are_counted_and_the_feed_is_refused(
    tmp_path: Path, table: str, contract: str, expected: int
) -> None:
    tables = _clean(PEOPLE)
    rate = MIDDLE["feed.placeholder_rate"]
    made, counts = _with(tables, _rates(placeholder=rate), table)
    assert counts[table] == DefectCounts(0, expected, 0, 0)
    held = [
        row[name]
        for row in made[table]
        for name in IDENTIFIERS
        if name in row and row[name] in PLACEHOLDERS
    ]
    assert len(held) == expected and "" not in held
    world = _World(tmp_path, made)
    assert world.count(contract, "DAT-02", "PLACEHOLDER") == counts[table].placeholder
    assert world.count(contract, "DAT-10", "QUARANTINE_THRESHOLD") == 0
    assert world.reports[contract].verdict == "refuse"
    assert world.link_on_pass() is None
    assert not world.out.exists()


@pytest.mark.parametrize(
    "table,contract,rule_id,reason",
    [
        ("salary_record", "wages.v1", "DAT-42", "DUPLICATE_PERSON_FILE"),
        ("residence", "residence.v1", "DAT-52", "DUPLICATE_PERSON_MONTH"),
    ],
)
def test_t7_doubled_rows_are_counted_in_wages_and_residence(
    tmp_path: Path, table: str, contract: str, rule_id: str, reason: str
) -> None:
    tables = _clean(PEOPLE)
    rate = MIDDLE["feed.duplicate_person_rate"]
    made, counts = _with(tables, _rates(duplicate=rate), table)
    assert counts[table] == DefectCounts(0, 0, 0, 5)
    assert len(made[table]) == PEOPLE + 5
    world = _World(tmp_path, made)
    assert world.count(contract, rule_id, reason) == counts[table].duplicate
    assert world.reports[contract].verdict == "refuse"
    assert world.link_on_pass() is None
    assert not world.out.exists()


def test_t7_a_doubled_spell_passes_the_check_and_is_one_job(
    tmp_path: Path, clean_world: _World
) -> None:
    tables = _clean(PEOPLE)
    rate = MIDDLE["feed.duplicate_person_rate"]
    made, counts = _with(tables, _rates(duplicate=rate), "employment_spell")
    assert counts["employment_spell"] == DefectCounts(0, 0, 0, 5)
    assert len(made["employment_spell"]) == PEOPLE + 5
    world = _World(tmp_path, made)
    # The feed check marks no doubled spell today, so the feed passes.
    assert world.reports["employment.v1"].verdict == "pass"
    assert world.reports["employment.v1"].entries == ()
    report = world.link_on_pass()
    assert report is not None
    # The linkage counts each as a merged spell, and no job is there twice.
    assert report.merged_spells == counts["employment_spell"].duplicate
    assert report.linked_job_months == PEOPLE
    assert report.deduplicated_rows == 0
    for name in ("linked_job_month.csv", "linked_resident_month.csv"):
        assert world.linked()[name] == clean_world.linked()[name]


# T8: the refusals -----------------------------------------------------------


_AS_COUNTED = object()


class _Source:
    """Rows from a generator that counts how many were asked for."""

    def __init__(self, rows: list[Row]) -> None:
        self.rows = rows
        self.asked = 0

    def __iter__(self) -> Iterator[Row]:
        for row in self.rows:
            self.asked += 1
            yield row


def _refused(
    code: str,
    table: str,
    count: int,
    rates: object,
    *,
    seed: object = "seed-one",
    row_count: object = _AS_COUNTED,
) -> None:
    source = _Source(_rows(table, count) if table in TABLES else [])
    with pytest.raises(FeedDefectRefusal, match=f"^{code}$") as caught:
        plant_defects(
            table,
            iter(source),
            count if row_count is _AS_COUNTED else row_count,  # type: ignore[arg-type]
            rates,  # type: ignore[arg-type]
            seed,  # type: ignore[arg-type]
        )
    assert caught.value.args == (code,)
    assert source.asked == 0


# Refused combinations of the two sweeps in a table of 1,000 rows, by hand:
# (placeholder rate, doubled-row rate) in thousandths.
REFUSED_BY_HAND = {
    "employment_spell": {(1, 10), (2, 10), (5, 2), (5, 5), (5, 10)},
    "salary_record": {(1, 10), (2, 10), (5, 10)},
    "residence": {(1, 10), (2, 10), (5, 10)},
    "salary_file": set(),
}


def test_t8_too_many_is_refused_before_a_row_comes_out() -> None:
    for table in ("employment_spell", "salary_record", "residence"):
        _refused("DEFECTS_TOO_MANY", table, 1000, UPPER)
        # The middle values of the document are not refused in a thousand rows.
        out, counts = _planted(table, _rows(table, 1000), MIDDLE)
        assert counts == planned_counts(table, 1000, MIDDLE)
        assert len(out) == 1000 + counts.duplicate
        # A table of 40 rows cannot hold one placeholder and one doubled row.
        _refused("DEFECTS_TOO_MANY", table, 40, MIDDLE)


@pytest.mark.parametrize("table", TABLES)
def test_t8_each_combination_of_the_sweep(table: str) -> None:
    refused: set[tuple[int, int]] = set()
    for placeholder in _sweep("feed.placeholder_rate"):
        for duplicate in _sweep("feed.duplicate_person_rate"):
            rates = {
                **MIDDLE,
                RATE_KEYS["placeholder"]: placeholder,
                RATE_KEYS["duplicate"]: duplicate,
            }
            source = _Source(_rows(table, 1000))
            try:
                stream = plant_defects(table, iter(source), 1000, rates, "seed-one")
            except FeedDefectRefusal as refusal:
                assert refusal.args == ("DEFECTS_TOO_MANY",)
                assert source.asked == 0
                refused.add((int(placeholder * 1000), int(duplicate * 1000)))
            else:
                _rows_out, counts = _drain(stream)
                marked = counts.placeholder + counts.duplicate
                assert marked * 100 <= 1000 + counts.duplicate
    assert refused == REFUSED_BY_HAND[table]


def test_t8_the_limit_is_one_row_in_a_hundred_as_the_check_counts() -> None:
    # 200 rows: one placeholder and one doubled row are 2 of 201 rows, under the limit.
    rates = _rates(placeholder=Fraction(1, 200), duplicate=Fraction(1, 200))
    out, counts = _planted("residence", _rows("residence", 200), rates)
    assert (counts.placeholder, counts.duplicate, len(out)) == (1, 1, 201)
    # 198 rows: 2 of 199 rows pass one in a hundred.
    _refused("DEFECTS_TOO_MANY", "residence", 198, rates)
    out, counts = _planted("residence", _rows("residence", 199), rates)
    assert (counts.placeholder, counts.duplicate, len(out)) == (1, 1, 200)


@pytest.mark.parametrize(
    "rate",
    [
        Fraction(-1, 1000),
        Fraction(1001, 1000),
        0.01,
        "0.01",
        Decimal("0.01"),
        None,
        1,
        True,
    ],
    ids=["below", "above", "float", "text", "decimal", "none", "int", "bool"],
)
@pytest.mark.parametrize("key", sorted(RATE_KEYS.values()))
def test_t8_a_wrong_rate_is_refused(key: str, rate: object) -> None:
    _refused("DEFECT_RATE_INVALID", "residence", 1000, {**MIDDLE, key: rate})


@pytest.mark.parametrize("key", sorted(RATE_KEYS.values()))
def test_t8_no_rate_is_refused(key: str) -> None:
    missing = {name: rate for name, rate in MIDDLE.items() if name != key}
    _refused("DEFECT_RATE_KEYS", "residence", 1000, missing)


def test_t8_an_unknown_rate_and_no_mapping_are_refused() -> None:
    _refused(
        "DEFECT_RATE_KEYS", "residence", 1000, {**MIDDLE, "feed.other": Fraction(0)}
    )
    _refused("DEFECT_RATE_KEYS", "residence", 1000, None)
    _refused("DEFECT_RATE_KEYS", "residence", 1000, sorted(MIDDLE.items()))


def test_t8_the_rates_nought_and_one_are_taken() -> None:
    source = _rows("residence", 50)
    out, counts = _planted("residence", source, _rates())
    assert counts == DefectCounts(0, 0, 0, 0) and out == source
    out, counts = _planted("residence", source, _rates(noise=Fraction(1)))
    assert counts == DefectCounts(50, 0, 0, 0)
    # An empty table takes no fault at any rate.
    for table in TABLES:
        assert _planted(table, [], UPPER) == ([], DefectCounts(0, 0, 0, 0))


@pytest.mark.parametrize("table", CONTRACT_TABLES["business_register.v1"])
def test_t8_the_tables_of_the_register_are_refused(table: str) -> None:
    assert table in ("legal_entity", "establishment", "establishment_activity")
    _refused("DEFECT_REGISTER_TABLE", table, 1000, MIDDLE)
    _refused("DEFECT_REGISTER_TABLE", table, 0, _rates())
    with pytest.raises(FeedDefectRefusal, match=r"^DEFECT_REGISTER_TABLE$"):
        planned_counts(table, 1000, MIDDLE)


@pytest.mark.parametrize(
    "table",
    [*CONTRACT_TABLES["mobility.v1"], "employment_spells", "", "Residence"],
    ids=[*CONTRACT_TABLES["mobility.v1"], "plural", "empty", "capital"],
)
def test_t8_an_unknown_table_is_refused(table: str) -> None:
    _refused("DEFECT_TABLE_UNKNOWN", table, 1000, MIDDLE)
    with pytest.raises(FeedDefectRefusal, match=r"^DEFECT_TABLE_UNKNOWN$"):
        planned_counts(table, 1000, MIDDLE)


@pytest.mark.parametrize(
    "row_count",
    [-1, 1000.0, "1000", None, True],
    ids=["negative", "float", "text", "none", "bool"],
)
def test_t8_a_wrong_size_is_refused(row_count: object) -> None:
    _refused("DEFECT_ROW_COUNT", "residence", 1000, MIDDLE, row_count=row_count)
    with pytest.raises(FeedDefectRefusal, match=r"^DEFECT_ROW_COUNT$"):
        planned_counts("residence", row_count, MIDDLE)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "seed", ["", None, 7, b"seed-one"], ids=["empty", "none", "int", "bytes"]
)
def test_t8_a_wrong_seed_is_refused(seed: object) -> None:
    _refused("DEFECT_SEED", "residence", 1000, MIDDLE, seed=seed)


def test_t8_more_faults_than_rows_are_refused() -> None:
    # 80 identifier fields at a rate of one are 80 faults for 40 rows.
    _refused("DEFECTS_EXCEED_ROWS", "employment_spell", 40, _rates(noise=Fraction(1)))
    out, counts = _planted(
        "employment_spell", _rows("employment_spell", 40), _rates(noise=Fraction(1, 2))
    )
    assert counts == DefectCounts(40, 0, 0, 0) and len(out) == 40


@pytest.mark.parametrize("given_rows", [999, 1001, 0])
def test_t8_another_size_than_handed_in_is_refused(given_rows: int) -> None:
    source = _rows("residence", given_rows)
    stream = plant_defects("residence", iter(source), 1000, MIDDLE, "seed-one")
    out: list[Row] = []
    with pytest.raises(FeedDefectRefusal, match=r"^DEFECT_ROWS_MISMATCH$") as caught:
        for row in stream:
            out.append(row)
    _value_free(caught.value, "DEFECT_ROWS_MISMATCH", source)
    # No row beyond the size handed in comes out before the refusal: 5 are doubled.
    assert len(out) <= min(given_rows, 1000) + 5
    assert given_rows != 1001 or len(out) == 1005


def test_t8_a_field_that_cannot_carry_its_fault_is_refused() -> None:
    cases = {
        "lower case already": lambda row: {
            **row,
            "person_id": row["person_id"].lower(),
        },
        "empty": lambda row: {**row, "person_id": ""},
        "a placeholder already": lambda row: {**row, "person_id": "N/A"},
        "no such field": lambda row: {
            name: value for name, value in row.items() if name != "person_id"
        },
    }
    for name, change in cases.items():
        for kind in ("noise", "placeholder"):
            source = [change(row) for row in _rows("residence", 200)]
            rates = _rates(**{kind: Fraction(1, 200)})
            stream = plant_defects("residence", iter(source), 200, rates, "seed-one")
            with pytest.raises(
                FeedDefectRefusal, match=r"^DEFECT_FIELD_UNFIT$"
            ) as caught:
                _drain(stream)
            _value_free(caught.value, "DEFECT_FIELD_UNFIT", source)
            assert name in cases


def test_t8_a_title_that_cannot_be_made_free_is_refused() -> None:
    spells = _rows("employment_spell", 50)
    cases = (
        [{**row, "occupation_text": FREE_TITLE} for row in spells],
        [{k: v for k, v in row.items() if k != "occupation_code"} for row in spells],
        [{k: v for k, v in row.items() if k != "occupation_text"} for row in spells],
    )
    for titled in cases:
        rates = _rates(free_title=Fraction(1, 50))
        stream = plant_defects("employment_spell", iter(titled), 50, rates, "s")
        with pytest.raises(FeedDefectRefusal, match=r"^DEFECT_FIELD_UNFIT$") as caught:
            _drain(stream)
        _value_free(caught.value, "DEFECT_FIELD_UNFIT", titled)


# Result 8: nothing shows a value of a row -----------------------------------


def _value_free(refusal: FeedDefectRefusal, code: str, source: list[Row]) -> None:
    assert refusal.args == (code,) and str(refusal) == code
    assert refusal.__cause__ is None and refusal.__context__ is None
    shown = repr(refusal) + str(refusal)
    for row in source[:50]:
        for value in row.values():
            assert len(value) < 6 or value not in shown


def test_the_refusal_words_are_closed_and_show_no_value() -> None:
    assert REFUSALS == {
        "DEFECT_REFUSED",
        "DEFECT_REGISTER_TABLE",
        "DEFECT_TABLE_UNKNOWN",
        "DEFECT_ROW_COUNT",
        "DEFECT_SEED",
        "DEFECT_RATE_KEYS",
        "DEFECT_RATE_INVALID",
        "DEFECTS_TOO_MANY",
        "DEFECTS_EXCEED_ROWS",
        "DEFECT_ROWS_MISMATCH",
        "DEFECT_FIELD_UNFIT",
    }
    for word in REFUSALS:
        assert FeedDefectRefusal(word).args == (word,)
    value = person(7)
    for unknown in (value, "defect_seed", "", None, [value], "DEFECT_SEED "):
        refusal = FeedDefectRefusal(unknown)  # type: ignore[arg-type]
        assert refusal.args == ("DEFECT_REFUSED",)
        assert value not in repr(refusal)


def test_the_counts_and_the_stream_show_no_value() -> None:
    source = _rows("residence", 1000)
    stream = plant_defects("residence", iter(source), 1000, MIDDLE, "seed-one")
    out, counts = _drain(stream)
    assert (
        repr(counts)
        == "DefectCounts(noise=10, placeholder=2, free_title=0, duplicate=5)"
    )
    shown = repr(stream) + repr(counts) + str(counts)
    for row in out:
        assert row["person_id"] not in shown


# T9: the memory -------------------------------------------------------------


class _Counted(dict):  # type: ignore[type-arg]
    """A row that counts how many of its kind are alive."""

    alive = 0
    most = 0

    def __init__(self, **fields: str) -> None:
        super().__init__(**fields)
        _Counted.alive += 1
        _Counted.most = max(_Counted.most, _Counted.alive)

    def __del__(self) -> None:
        _Counted.alive -= 1


def test_t9_a_large_table_passes_through_row_by_row() -> None:
    size = 200_000
    made = 0

    def source() -> Iterator[Row]:
        nonlocal made
        for index in range(size):
            made += 1
            yield _Counted(
                reference_month=MONTH,
                person_id=ident("P", f"K{index:07d}Q"),
                establishment_id=E_A,
                occupation_text="stand in title",
                occupation_code="",
            )

    _Counted.alive = _Counted.most = 0
    expected = planned_counts("employment_spell", size, MIDDLE)
    assert expected == DefectCounts(4000, 800, 4000, 1000)
    stream = plant_defects("employment_spell", source(), size, MIDDLE, "seed-one")
    seen = 0
    while True:
        try:
            next(stream)
        except StopIteration as stop:
            counts = stop.value
            break
        seen += 1
    assert made == size
    assert counts == expected
    assert seen == size + expected.duplicate
    # A list of the rows would hold 200,000 alive at once.
    assert _Counted.most <= 3
    assert _Counted.alive == 0
