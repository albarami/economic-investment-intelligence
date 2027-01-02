"""S4-T04, S4-T01, SYN-46: a feed report counts the repaired spellings and the free titles.

Invented rows only. The two counts are notes: they refuse nothing and mark no row.
"""

import importlib
import string
import sys
from fractions import Fraction
from pathlib import Path
from typing import Any

import pytest
from builders import (
    GROUP,
    GROUPS,
    ident,
    person,
    token,
    write_catalogue,
    write_register,
)
from feed_builders import (
    activity,
    establishment,
    legal_entity,
    mobility_catalogue,
    mobility_feed,
    occupation_map,
    presence_table,
)
from hypothesis import given, reject, settings
from hypothesis import strategies as st

from eii_custodian.conformance import constants
from eii_custodian.conformance.constants import CONTRACT_TABLES, IDENTIFIER_COLUMNS
from eii_custodian.conformance.feed import _identifiers, check_feed
from eii_custodian.conformance.identifiers import normalise
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.conformance.report import Entry, Report
from eii_custodian.conformance.schema_check import load_schema
from eii_custodian.conformance.tally import Tally
from eii_custodian.worldgen.feed_defects import (
    FREE_TITLE,
    NOISE_FORMS,
    RATE_KEYS,
    DefectCounts,
    FeedDefectRefusal,
    plant_defects,
)

Row = dict[str, str]


def _linkage_fixtures() -> Any:
    """The invented world of the linkage tests, used where it lies and not copied."""
    folder = str(Path(__file__).resolve().parent.parent / "linkage")
    if folder not in sys.path:
        sys.path.insert(0, folder)
    return importlib.import_module("linkage_fixtures")


FX = _linkage_fixtures()
MONTH = "2026-01"
AS_OF = "2026-01-31"
PERIOD = "2026-01/2026-01"
# A stand-in registration token with letters and a digit, so each form changes it.
NUMBER = token("REG", "ALPHA7")
ROW_IDENTITY = "ROW-" + "abcdefghijklmnopabcd"
STRUCTURE = (RegisterMonth(MONTH, frozenset({FX.E_A}), (), frozenset()),)
# The register feed names a group, so its month shows that group's establishments.
GROUPED = (
    RegisterMonth(MONTH, frozenset({FX.E_A}), (), frozenset({frozenset({FX.E_A})})),
)
REVIEWED = "2026-01-15"
LISTED = "invented listed title"

# The closed table, typed by hand: one fixed reason for each table that holds an identifier.
REPAIRED = {
    "legal_entity": "SPELLING_REPAIRED_LEGAL_ENTITY",
    "establishment": "SPELLING_REPAIRED_ESTABLISHMENT",
    "establishment_activity": "SPELLING_REPAIRED_ESTABLISHMENT_ACTIVITY",
    "employment_spell": "SPELLING_REPAIRED_EMPLOYMENT_SPELL",
    "salary_file": "SPELLING_REPAIRED_SALARY_FILE",
    "salary_record": "SPELLING_REPAIRED_SALARY_RECORD",
    "residence": "SPELLING_REPAIRED_RESIDENCE",
}
CONTRACT_OF = {
    table: contract for contract, tables in CONTRACT_TABLES.items() for table in tables
}
CONTRACTS = ("business_register.v1", "employment.v1", "wages.v1", "residence.v1")
# Every identifier field of every table, the registration number of a company among them.
FIELDS = (
    ("legal_entity", "legal_entity_id"),
    ("legal_entity", "group_id"),
    ("establishment", "establishment_id"),
    ("establishment", "legal_entity_id"),
    ("establishment", "registration_number"),
    ("establishment_activity", "establishment_id"),
    ("employment_spell", "person_id"),
    ("employment_spell", "establishment_id"),
    ("salary_file", "file_id"),
    ("salary_file", "employer_establishment_id"),
    ("salary_record", "file_id"),
    ("salary_record", "person_id"),
    ("residence", "person_id"),
)


def _digits(text: str, start: int) -> str:
    return "".join(
        chr(start + int(character)) if character in string.digits else character
        for character in text
    )


# The four forms of the planting function, each made by hand and alone in its field,
# and the second run of digits that the check turns back as well.
FORMS = {
    "space": lambda text: text[:5] + " " + text[5:],
    "no_break_space": lambda text: text[:5] + "\u00a0" + text[5:],
    "lower_case": str.lower,
    "arabic_indic_digits": lambda text: _digits(text, 0x0660),
    "extended_arabic_indic_digits": lambda text: _digits(text, 0x06F0),
}


def _clean(people: int = 2, number: str = NUMBER) -> dict[str, list[Row]]:
    """The seven tables of one month, one establishment and some people, with no fault."""
    held = [person(index) for index in range(1, people + 1)]
    return {
        "legal_entity": [legal_entity(AS_OF, legal_entity_id=FX.L_ONE, group_id=GROUP)],
        "establishment": [
            establishment(
                AS_OF,
                establishment_id=FX.E_A,
                legal_entity_id=FX.L_ONE,
                registration_number=number,
                registered_cell=FX.CELL_A,
            )
        ],
        "establishment_activity": [activity(AS_OF, establishment_id=FX.E_A)],
        "employment_spell": [FX.spell(MONTH, item, FX.E_A) for item in held],
        "salary_file": [
            FX.salary_file(1, FX.E_A, MONTH, f"{3000 * people}.00", str(people))
        ],
        "salary_record": [
            FX.salary_record(1, str(index), item) for index, item in enumerate(held, 1)
        ],
        "residence": [FX.residence(MONTH, item, FX.CELL_A) for item in held],
    }


def _write(folder: Path, tables: dict[str, list[Row]]) -> dict[str, Path]:
    return FX.write_feeds(
        folder / "in",
        legal=tables["legal_entity"],
        sites=tables["establishment"],
        activities=tables["establishment_activity"],
        spells=tables["employment_spell"],
        files=tables["salary_file"],
        records=tables["salary_record"],
        homes=tables["residence"],
        period=PERIOD,
    )


def _check(
    folder: Path,
    tables: dict[str, list[Row]],
    contract: str,
    *,
    numbers: tuple[str, ...] | None = (NUMBER,),
    centres: tuple[str, ...] = (),
    **dependencies: Any,
) -> Report:
    """Write the four bundles and check one of them, as the feed check stands."""
    bundle = _write(folder, tables)[contract]
    main, centre, cells = (folder / name for name in ("main", "centre", "cells"))
    if numbers is not None:
        write_register(main, numbers)
        write_register(centre, centres)
    write_catalogue(cells, ((FX.CELL_A, "9", "true"),))
    return check_feed(
        bundle,
        contract,
        main,
        centre,
        cells,
        FeedDependencies(
            register_months=GROUPED if contract == CONTRACTS[0] else STRUCTURE,
            **dependencies,
        ),
        FX.WORKER_NATIONALITIES.values,
    )


def _changed(rows: list[Row], index: int, **fields: str) -> None:
    rows[index] = {**rows[index], **fields}


def _titled(index: int, title: str, code: str = "") -> Row:
    return {
        **FX.spell(MONTH, person(index), FX.E_A),
        "occupation_text": title,
        "occupation_code": code,
    }


def _note(rule_id: str, reason: str, count: int) -> Entry:
    return Entry(rule_id=rule_id, reason=reason, count=count, verdict="pass")


def _count(report: Report, rule_id: str, reason: str) -> int:
    return sum(
        entry.count
        for entry in report.entries
        if (entry.rule_id, entry.reason) == (rule_id, reason)
    )


@pytest.fixture(scope="module")
def clean_reports(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Report]:
    folder = tmp_path_factory.mktemp("clean")
    return {
        contract: _check(folder / contract, _clean(), contract)
        for contract in CONTRACTS
    }


# The closed table ------------------------------------------------------------


def test_the_reasons_are_one_closed_table_of_the_tables_with_an_identifier() -> None:
    assert getattr(constants, "SPELLING_REPAIRED_REASONS", None) == REPAIRED
    looked_at = {*IDENTIFIER_COLUMNS, "registration_number"}
    holders = {
        table
        for table, contract in CONTRACT_OF.items()
        if looked_at & set(load_schema(contract, table)["properties"])
    }
    assert holders == set(REPAIRED) == {table for table, _field in FIELDS}
    assert set(NOISE_FORMS) < set(FORMS)
    for table, reason in REPAIRED.items():
        assert reason == "SPELLING_REPAIRED_" + table.upper()


# T1 --------------------------------------------------------------------------


@pytest.mark.parametrize("form", FORMS)
@pytest.mark.parametrize("table,field", FIELDS)
def test_t1_one_field_of_each_form_in_each_table_counts_one(
    tmp_path: Path, clean_reports: dict[str, Report], table: str, field: str, form: str
) -> None:
    tables = _clean()
    first = tables[table][0][field]
    made = FORMS[form](first)
    assert made != first and normalise(made) == first
    _changed(tables[table], 0, **{field: made})
    contract = CONTRACT_OF[table]
    report = _check(tmp_path, tables, contract)
    # The report of the clean feed, and one note more at its end.
    assert clean_reports[contract].entries == ()
    assert report.entries == (_note("DAT-02", REPAIRED[table], 1),)
    assert report.verdict == "pass"


def test_t1_fields_are_counted_and_not_rows(tmp_path: Path) -> None:
    tables = _clean()
    low, spaced = FORMS["lower_case"], FORMS["space"]
    _changed(
        tables["legal_entity"], 0, legal_entity_id=low(FX.L_ONE), group_id=spaced(GROUP)
    )
    _changed(
        tables["establishment"],
        0,
        establishment_id=low(FX.E_A),
        legal_entity_id=spaced(FX.L_ONE),
        registration_number=low(NUMBER),
    )
    _changed(tables["establishment_activity"], 0, establishment_id=spaced(FX.E_A))
    # Two fields in the first row and one in the second: three fields in two rows.
    _changed(
        tables["employment_spell"],
        0,
        person_id=low(person(1)),
        establishment_id=spaced(FX.E_A),
    )
    _changed(tables["employment_spell"], 1, person_id=spaced(person(2)))
    _changed(
        tables["salary_file"],
        0,
        file_id=low(FX.file_id(1)),
        employer_establishment_id=low(FX.E_A),
    )
    # Two fields in the first row and none in the second: two fields in one row.
    _changed(
        tables["salary_record"],
        0,
        file_id=spaced(FX.file_id(1)),
        person_id=low(person(1)),
    )
    _changed(tables["residence"], 0, person_id=low(person(1)))
    _changed(tables["residence"], 1, person_id=spaced(person(2)))
    by_hand = {
        "business_register.v1": (
            "DAT-02 SPELLING_REPAIRED_LEGAL_ENTITY 2 pass\n"
            "DAT-02 SPELLING_REPAIRED_ESTABLISHMENT 3 pass\n"
            "DAT-02 SPELLING_REPAIRED_ESTABLISHMENT_ACTIVITY 1 pass\n"
            "feed"
        ),
        "employment.v1": "DAT-02 SPELLING_REPAIRED_EMPLOYMENT_SPELL 3 pass\nfeed",
        "wages.v1": (
            "DAT-02 SPELLING_REPAIRED_SALARY_FILE 2 pass\n"
            "DAT-02 SPELLING_REPAIRED_SALARY_RECORD 2 pass\n"
            "feed"
        ),
        "residence.v1": "DAT-02 SPELLING_REPAIRED_RESIDENCE 2 pass\nfeed",
    }
    for contract, text in by_hand.items():
        report = _check(tmp_path / contract, tables, contract)
        assert report.text() == text, contract
        assert report.verdict == "pass", contract


# T2 --------------------------------------------------------------------------


def test_t2_a_clean_feed_has_the_report_it_had(
    clean_reports: dict[str, Report],
) -> None:
    assert sorted(clean_reports) == sorted(CONTRACTS)
    for contract, report in clean_reports.items():
        assert report.text() == "feed", contract
        assert report == Report(verdict="pass", entries=(), evidence_class="feed")


def test_t2_the_other_lines_of_a_report_stay_as_they_were(tmp_path: Path) -> None:
    # A placeholder alone, on one row of two: its refusal and the share of marked rows.
    tables = _clean()
    _changed(tables["residence"], 0, person_id="N/A")
    report = _check(tmp_path / "placeholder", tables, "residence.v1")
    assert report.text() == (
        "DAT-02 PLACEHOLDER 1 refuse\nDAT-10 QUARANTINE_THRESHOLD 1 refuse\nfeed"
    )
    # The two notes of the wage feed, with no repaired spelling: nothing is added.
    report = _check(
        tmp_path / "wages",
        _clean(),
        "wages.v1",
        normalisation_sif=3,
        normalisation_payment=4,
    )
    assert report.text() == (
        "DAT-43 NORMALISATION_SIF_VERSION 3 pass\n"
        "DAT-43 NORMALISATION_PAYMENT_TYPE 4 pass\n"
        "feed"
    )
    # Titles on the handed list, and a title beside a code: no title is free.
    titles = occupation_map(
        tmp_path / "titles.csv", ((LISTED, "1111", "mapped", REVIEWED),)
    )
    tables = _clean()
    tables["employment_spell"] = [_titled(1, LISTED), _titled(2, "any title", "2222")]
    report = _check(tmp_path / "titles", tables, "employment.v1", occupation_map=titles)
    assert report.text() == "feed"


# T3 --------------------------------------------------------------------------


def test_t3_a_refused_identifier_and_a_placeholder_are_not_counted(
    tmp_path: Path,
) -> None:
    tables = _clean(people=4)
    rows = tables["residence"]
    # The one accepted repair, which is counted.
    _changed(rows, 0, person_id=person(1).lower())
    # Too short, with a space: refused, so no repair.
    _changed(rows, 1, person_id=ident("P", "AA0002Z") + " ")
    # Two placeholders with a space: a closed word and a repeated body.
    _changed(rows, 2, person_id=" N/A")
    _changed(rows, 3, person_id=ident("P", "AAAA AAAA"))
    report = _check(tmp_path, tables, "residence.v1")
    assert report.text() == (
        "DAT-12 IDENTIFIER_LENGTH 1 refuse\n"
        "DAT-02 PLACEHOLDER 2 refuse\n"
        "DAT-10 QUARANTINE_THRESHOLD 1 refuse\n"
        "DAT-02 SPELLING_REPAIRED_RESIDENCE 1 pass\n"
        "feed"
    )


@pytest.mark.parametrize(
    "number,numbers,refusal",
    [
        # A number with a space that the register does not hold.
        ("reg-other 9", (NUMBER,), "DAT-12 REGISTRATION_ABSENT 1 refuse"),
        # A placeholder with a space.
        (" n/a", (NUMBER,), "DAT-02 PLACEHOLDER 1 refuse"),
        # A card row identity with a space is no exact identity any more.
        (ROW_IDENTITY + " ", (ROW_IDENTITY,), "DAT-12 REGISTRATION_ABSENT 1 refuse"),
        # No register to accept a number against: no number is accepted.
        (NUMBER.lower(), None, "DAT-12 MISSING_REGISTER_FILE 1 refuse"),
    ],
)
def test_t3_a_number_that_is_not_accepted_is_not_counted(
    tmp_path: Path, number: str, numbers: tuple[str, ...] | None, refusal: str
) -> None:
    tables = _clean(number=number)
    # The one accepted repair of the same row, which is counted.
    _changed(tables["establishment"], 0, establishment_id=FX.E_A.lower())
    report = _check(tmp_path, tables, "business_register.v1", numbers=numbers)
    lines = report.text().split("\n")
    assert refusal in lines
    assert lines[-2:] == ["DAT-02 SPELLING_REPAIRED_ESTABLISHMENT 1 pass", "feed"]
    assert [entry for entry in report.entries if entry.verdict == "pass"] == [
        _note("DAT-02", REPAIRED["establishment"], 1)
    ]


def test_t3_an_identifier_column_in_a_movement_table_is_refused_and_not_counted(
    tmp_path: Path,
) -> None:
    assert "presence_hourly" not in REPAIRED
    rows = presence_table()
    rows[0] = {**rows[0], "person_id": person(1).lower()}
    bundle = mobility_feed(
        tmp_path / "feed",
        presence=rows,
        extra_columns={"presence_hourly": ("person_id",)},
    )
    report = check_feed(
        bundle,
        "mobility.v1",
        tmp_path / "main",
        tmp_path / "centre",
        mobility_catalogue(tmp_path / "cells"),
        None,
        GROUPS,
    )
    # The report that this feed had before the counts, typed here.
    assert report.text() == (
        "DAT-61 MOVEMENT_IDENTIFIER 1 refuse\n"
        "DAT-08 HEADER_MISSING 1 refuse\n"
        "DAT-169 SPLIT_ORPHAN_CELL 1 refuse\n"
        "feed"
    )
    assert report.verdict == "refuse"


def test_t3_a_table_without_a_reason_writes_no_note(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    arguments = (
        mobility_feed(tmp_path / "feed"),
        "mobility.v1",
        tmp_path / "main",
        tmp_path / "centre",
        mobility_catalogue(tmp_path / "cells"),
        None,
        GROUPS,
    )
    before = check_feed(*arguments)
    walked: list[str] = []

    def one_repaired(_tally: Tally, table: str, *_rest: object) -> int:
        walked.append(table)
        return 1

    # No movement table holds an identifier, so no row of one can be repaired.
    # Were one counted all the same, the report would stay as it is.
    monkeypatch.setattr("eii_custodian.conformance.feed._identifiers", one_repaired)
    assert check_feed(*arguments) == before
    assert walked and set(walked) <= set(CONTRACT_TABLES["mobility.v1"])
    assert not set(walked) & set(REPAIRED)


# T4 --------------------------------------------------------------------------


def test_t4_titles_on_the_list_pending_absent_and_beside_a_code(tmp_path: Path) -> None:
    titles = occupation_map(
        tmp_path / "titles.csv",
        (
            (LISTED, "1111", "mapped", REVIEWED),
            # The same title and target a second time is still one target.
            (LISTED, "1111", "mapped", REVIEWED),
            ("invented pending title", "2222", "pending", ""),
            ("invented undated title", "3333", "mapped", ""),
        ),
    )
    tables = _clean()
    tables["employment_spell"] = [
        _titled(1, LISTED),
        _titled(2, "invented pending title"),
        _titled(3, "invented undated title"),
        _titled(4, "invented absent title"),
        _titled(5, "invented absent title", "4444"),
        _titled(6, LISTED),
        # A title is held as it is written: another case is another title.
        _titled(7, LISTED.upper()),
    ]
    report = _check(tmp_path, tables, "employment.v1", occupation_map=titles)
    # Pending, undated, absent and the other case: four. Listed twice and coded once: none.
    assert report.text() == "DAT-31 TITLE_NOT_LISTED 4 pass\nfeed"
    assert report.verdict == "pass"


def test_t4_a_title_with_two_targets_counts_as_not_listed(tmp_path: Path) -> None:
    titles = occupation_map(
        tmp_path / "titles.csv",
        (
            ("invented double title", "1111", "mapped", REVIEWED),
            ("invented double title", "2222", "mapped", REVIEWED),
            (LISTED, "1111", "mapped", REVIEWED),
        ),
    )
    tables = _clean()
    tables["employment_spell"] = [
        _titled(1, "invented double title"),
        _titled(2, "invented double title"),
        _titled(3, LISTED),
    ]
    report = _check(tmp_path, tables, "employment.v1", occupation_map=titles)
    # The refusal of the list is the one of before; the two rows are counted beside it.
    assert report.text() == (
        "DAT-03 AMBIGUOUS_MAPPING 1 refuse\nDAT-31 TITLE_NOT_LISTED 2 pass\nfeed"
    )


def test_t4_a_reviewed_row_with_an_unfit_target_still_holds_its_title(
    tmp_path: Path,
) -> None:
    titles = occupation_map(
        tmp_path / "titles.csv", ((LISTED, "abc", "mapped", REVIEWED),)
    )
    tables = _clean()
    tables["employment_spell"] = [
        _titled(1, LISTED),
        _titled(2, "invented absent title"),
    ]
    report = _check(tmp_path, tables, "employment.v1", occupation_map=titles)
    assert report.text() == (
        "DAT-31 INVALID_OCCUPATION_TARGET 1 refuse\n"
        "DAT-31 TITLE_NOT_LISTED 1 pass\n"
        "feed"
    )


def test_t4_with_no_list_every_title_without_a_code_counts(tmp_path: Path) -> None:
    tables = _clean()
    tables["employment_spell"] = [
        _titled(1, LISTED),
        _titled(2, "invented absent title"),
        _titled(3, LISTED, "1111"),
    ]
    report = _check(tmp_path, tables, "employment.v1")
    assert report.text() == "DAT-31 TITLE_NOT_LISTED 2 pass\nfeed"
    assert report.verdict == "pass"


def test_t4_a_title_of_blanks_is_a_title_and_an_empty_one_is_none(
    tmp_path: Path,
) -> None:
    rows = [_titled(index, LISTED, "1111") for index in range(1, 41)]
    # Blanks alone are a title to the present code: it is not missing, so it is free.
    rows[0] = _titled(1, "   ")
    # An empty title without a code is the missing occupation of before: one row in forty.
    rows[1] = _titled(2, "")
    tables = _clean()
    tables["employment_spell"] = rows
    report = _check(tmp_path / "few", tables, "employment.v1")
    assert report.text() == "DAT-31 TITLE_NOT_LISTED 1 pass\nfeed"
    # Three empty titles in forty are over the share of before, and are still no free title.
    rows[2], rows[3] = _titled(3, ""), _titled(4, "")
    report = _check(tmp_path / "many", tables, "employment.v1")
    assert report.text() == (
        "DAT-34 QUALITY_SHARE_MISMATCH 1 refuse\nDAT-31 TITLE_NOT_LISTED 1 pass\nfeed"
    )


# T5 --------------------------------------------------------------------------


def test_t5_every_row_noisy_still_passes(tmp_path: Path) -> None:
    people = 50
    tables = _clean(people)
    # Every spell has a title that no list holds, and every row a noisy field.
    tables["employment_spell"] = [
        _titled(index + 1, FREE_TITLE) for index in range(people)
    ]
    for table in ("employment_spell", "salary_record", "residence"):
        for index in range(people):
            form = tuple(FORMS)[index % len(FORMS)]
            _changed(tables[table], index, person_id=FORMS[form](person(index + 1)))
    by_hand = {
        "employment.v1": (
            "DAT-02 SPELLING_REPAIRED_EMPLOYMENT_SPELL 50 pass\n"
            "DAT-31 TITLE_NOT_LISTED 50 pass\n"
            "feed"
        ),
        "wages.v1": "DAT-02 SPELLING_REPAIRED_SALARY_RECORD 50 pass\nfeed",
        "residence.v1": "DAT-02 SPELLING_REPAIRED_RESIDENCE 50 pass\nfeed",
    }
    for contract, text in by_hand.items():
        report = _check(tmp_path / contract, tables, contract)
        assert report.text() == text, contract
        assert report.verdict == "pass", contract


@pytest.mark.parametrize("source", ["main", "centre"])
@pytest.mark.parametrize(
    ("contract", "number", "left"),
    [
        ("residence.v1", "REPAIRED", "feed"),
        ("residence.v1", "RESIDENCE", "feed"),
        (
            "employment.v1",
            "LISTED",
            "DAT-02 SPELLING_REPAIRED_EMPLOYMENT_SPELL 1 pass\nfeed",
        ),
        ("employment.v1", "REPAIRED", "DAT-31 TITLE_NOT_LISTED 1 pass\nfeed"),
    ],
)
def test_t5_a_count_that_holds_a_register_number_is_left_out_alone(
    tmp_path: Path, source: str, contract: str, number: str, left: str
) -> None:
    """The stand-in numbers overlap a word of a count; the feed passes as before."""
    tables = _clean()
    tables["employment_spell"][0] = _titled(1, FREE_TITLE)
    for table in ("employment_spell", "residence"):
        _changed(tables[table], 0, person_id=person(1).lower())
    main, centre = (
        ((NUMBER, number), ()) if source == "main" else ((NUMBER,), (number,))
    )
    report = _check(tmp_path, tables, contract, numbers=main, centres=centre)
    assert report.text() == left
    assert report.verdict == "pass"
    assert number not in report.text()


def test_t5_a_refusal_that_holds_a_register_number_is_still_suppressed(
    tmp_path: Path,
) -> None:
    """The counts are screened alone; what refuses a feed keeps the older guard."""
    tables = _clean()
    _changed(tables["residence"], 0, person_id=person(1).lower())
    _changed(tables["residence"], 1, person_id="")
    plain = _check(tmp_path / "plain", tables, "residence.v1")
    assert plain.verdict == "refuse"
    word = max(
        (
            part
            for entry in plain.entries
            if entry.verdict == "refuse"
            for part in entry.reason.split("_")
        ),
        key=len,
    )
    assert len(word) >= 6
    report = _check(tmp_path / "held", tables, "residence.v1", numbers=(NUMBER, word))
    assert report.entries == (Entry("DAT-10", "REPORT_VALUE_SUPPRESSED", 1, "refuse"),)


def test_t5_a_repair_marks_no_row_and_says_nothing() -> None:
    tally = Tally()
    row = {"person_id": person(1).lower(), "establishment_id": " " + FX.E_A}
    assert _identifiers(tally, "employment_spell", 0, row, None, None) == 2
    assert row == {"person_id": person(1), "establishment_id": FX.E_A}
    assert tally.marked("employment_spell") == 0
    # The registration number of a company, repaired: no mark there either.
    row = {"registration_number": NUMBER.lower()}
    held = frozenset({NUMBER})
    assert _identifiers(tally, "establishment", 0, row, held, frozenset()) == 1
    assert row == {"registration_number": NUMBER}
    assert tally.marked("establishment") == 0
    assert tally.quarantine == set()
    assert tally.entries() == []


# T6 --------------------------------------------------------------------------


def test_t6_no_value_in_the_text_the_printed_form_or_a_reason(tmp_path: Path) -> None:
    tables = _clean(people=9)
    rows = tables["employment_spell"]
    _changed(rows, 7, person_id=person(8).lower())
    rows[5] = _titled(6, FREE_TITLE)
    report = _check(tmp_path, tables, "employment.v1")
    assert report.evidence_class == "feed"
    assert report.entries == (
        _note("DAT-02", "SPELLING_REPAIRED_EMPLOYMENT_SPELL", 1),
        _note("DAT-31", "TITLE_NOT_LISTED", 1),
    )
    shown = "\n".join(
        (report.text(), repr(report), str(report), *map(repr, report.entries))
    ).casefold()
    header = load_schema("employment.v1", "employment_spell")["properties"]
    values = {value for row in rows for value in row.values() if len(value) > 3}
    assert {FREE_TITLE, person(8).lower()} <= values
    for held in (*values, *header, person(8)):
        assert held.casefold() not in shown, "a value or a header stands in the report"
    for entry in report.entries:
        # A fixed word of the closed table: no row number and nothing of a row.
        assert entry.reason in {*REPAIRED.values(), "TITLE_NOT_LISTED"}
        assert not any(character.isdigit() for character in entry.reason)


# T7 --------------------------------------------------------------------------

PEOPLE = 1000
# Document 05 section 3.1, the default of each rate, as exact fractions.
RATES = {
    "noise": Fraction(1, 100),
    "placeholder": Fraction(1, 500),
    "free_title": Fraction(1, 50),
    "duplicate": Fraction(1, 200),
}


def _rates(*kinds: str) -> dict[str, Fraction]:
    return {
        key: RATES[kind] if kind in kinds else Fraction(0)
        for kind, key in RATE_KEYS.items()
    }


def _planted(
    table: str, source: list[Row], rates: dict[str, Fraction], seed: str
) -> tuple[list[Row], DefectCounts]:
    rows: list[Row] = []
    stream = plant_defects(table, iter(source), len(source), rates, seed)
    while True:
        try:
            rows.append(next(stream))
        except StopIteration as stop:
            return rows, stop.value


def _placeholders(rows: list[Row]) -> list[str]:
    return [
        row["person_id"] for row in rows if row["person_id"] in constants.PLACEHOLDERS
    ]


def test_t7_the_four_kinds_together_in_employment(tmp_path: Path) -> None:
    kinds = ("noise", "placeholder", "free_title", "duplicate")
    tables = _clean(PEOPLE)
    made, counts = _planted(
        "employment_spell", tables["employment_spell"], _rates(*kinds), "world-seed"
    )
    assert counts == DefectCounts(noise=20, placeholder=4, free_title=20, duplicate=5)
    tables["employment_spell"] = made
    report = _check(tmp_path / "four", tables, "employment.v1")
    assert _count(report, "DAT-02", REPAIRED["employment_spell"]) == counts.noise
    assert _count(report, "DAT-31", "TITLE_NOT_LISTED") == counts.free_title
    assert _count(report, "DAT-02", "PLACEHOLDER") == counts.placeholder
    assert report.verdict == "refuse"
    # The feed check counts no doubled spell: the linkage does, on a feed that passes.
    # So the three kinds that refuse nothing are planted once more, and linked.
    tables = _clean(PEOPLE)
    made, counts = _planted(
        "employment_spell",
        tables["employment_spell"],
        _rates("noise", "free_title", "duplicate"),
        "world-seed",
    )
    assert counts == DefectCounts(noise=20, placeholder=0, free_title=20, duplicate=5)
    tables["employment_spell"] = made
    report = _check(tmp_path / "three", tables, "employment.v1")
    assert report.text() == (
        "DAT-02 SPELLING_REPAIRED_EMPLOYMENT_SPELL 20 pass\n"
        "DAT-31 TITLE_NOT_LISTED 20 pass\n"
        "feed"
    )
    assert report.verdict == "pass"
    linkage = importlib.import_module("eii_custodian.linkage")
    linked = linkage.link(
        _write(tmp_path / "linked", tables),
        GROUPED,
        FX.INVENTED_LINK_KEY,
        tmp_path / "out",
        FX.WORKER_NATIONALITIES,
        work_parent=FX.link_work(tmp_path / "out"),
    )
    assert linked.merged_spells == counts.duplicate
    assert linked.linked_job_months == PEOPLE


@pytest.mark.parametrize(
    "table,contract,doubled",
    [
        ("salary_record", "wages.v1", ("DAT-42", "DUPLICATE_PERSON_FILE")),
        ("residence", "residence.v1", ("DAT-52", "DUPLICATE_PERSON_MONTH")),
    ],
)
def test_t7_the_kinds_together_in_wages_and_residence(
    tmp_path: Path, table: str, contract: str, doubled: tuple[str, str]
) -> None:
    kinds = ("noise", "placeholder", "duplicate")
    tables = _clean(PEOPLE)
    made, counts = _planted(table, tables[table], _rates(*kinds), "world-seed")
    assert counts == DefectCounts(noise=10, placeholder=2, free_title=0, duplicate=5)
    tables[table] = made
    noisy_files = DefectCounts(0, 0, 0, 0)
    if contract == "wages.v1":
        tables["salary_file"], noisy_files = _planted(
            "salary_file", tables["salary_file"], _rates("noise"), "world-seed"
        )
        assert noisy_files == DefectCounts(
            noise=1, placeholder=0, free_title=0, duplicate=0
        )
    report = _check(tmp_path, tables, contract)
    assert _count(report, "DAT-02", REPAIRED[table]) == counts.noise
    assert _count(report, "DAT-02", REPAIRED["salary_file"]) == noisy_files.noise
    assert _count(report, "DAT-02", "PLACEHOLDER") == counts.placeholder
    # Two placeholders of one text would be one person twice in the file or the month,
    # and one doubled row more. Here the two texts differ: the sum by hand is 5 + 0.
    assert len(set(_placeholders(made))) == len(_placeholders(made)) == 2
    assert _count(report, *doubled) == counts.duplicate + 0 == 5
    assert _count(report, "DAT-31", "TITLE_NOT_LISTED") == 0
    assert report.verdict == "refuse"


# T8 --------------------------------------------------------------------------


def test_t8_an_exact_row_identity_keeps_its_spelling_and_is_no_repair(
    tmp_path: Path,
) -> None:
    assert normalise(ROW_IDENTITY) != ROW_IDENTITY
    tables = _clean(number=ROW_IDENTITY)
    report = _check(
        tmp_path / "alone", tables, "business_register.v1", numbers=(ROW_IDENTITY,)
    )
    assert report.text() == "feed"
    # Beside a repaired field of the same row, the identity still adds nothing.
    _changed(tables["establishment"], 0, establishment_id=FX.E_A.lower())
    report = _check(
        tmp_path / "beside", tables, "business_register.v1", numbers=(ROW_IDENTITY,)
    )
    assert report.text() == "DAT-02 SPELLING_REPAIRED_ESTABLISHMENT 1 pass\nfeed"
    tally = Tally()
    row = {"registration_number": ROW_IDENTITY}
    held = frozenset({ROW_IDENTITY})
    assert _identifiers(tally, "establishment", 0, row, held, frozenset()) == 0
    assert row == {"registration_number": ROW_IDENTITY} and tally.entries() == []
    # An ordinary number in small letters is repaired and counted.
    row = {"registration_number": NUMBER.lower()}
    assert _identifiers(tally, "establishment", 0, row, frozenset({NUMBER}), held) == 1
    assert row == {"registration_number": NUMBER} and tally.entries() == []


# T9 --------------------------------------------------------------------------


@settings(deadline=None, max_examples=60)
@given(
    table=st.sampled_from(
        ("employment_spell", "salary_file", "salary_record", "residence")
    ),
    people=st.integers(min_value=1, max_value=12),
    rate=st.fractions(min_value=0, max_value=1),
    seed=st.text(min_size=1, max_size=8),
)
def test_t9_planted_noise_of_any_seed_and_rate_is_found_again(
    tmp_path_factory: pytest.TempPathFactory,
    table: str,
    people: int,
    rate: Fraction,
    seed: str,
) -> None:
    tables = _clean(people)
    rates = {key: Fraction(0) for key in RATE_KEYS.values()}
    rates[RATE_KEYS["noise"]] = rate
    try:
        made, counts = _planted(table, tables[table], rates, seed)
    except FeedDefectRefusal as refusal:
        # More noisy fields than rows: the function takes no such rate.
        assert str(refusal) == "DEFECTS_EXCEED_ROWS"
        reject()
    assert counts == DefectCounts(counts.noise, 0, 0, 0)
    changed = sum(
        row[name] != first[name]
        for row, first in zip(made, tables[table], strict=True)
        for name in row
    )
    assert changed == counts.noise
    tables[table] = made
    report = _check(tmp_path_factory.mktemp("drawn"), tables, CONTRACT_OF[table])
    expected = (_note("DAT-02", REPAIRED[table], counts.noise),) if counts.noise else ()
    assert report.entries == expected
    assert report.verdict == "pass"
