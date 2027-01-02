"""Invented four-feed controls for registration-only company attachment."""

import csv
from collections import defaultdict
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from builders import ident, person, token, write_catalogue
from feed_builders import activity, establishment, legal_entity, rehash
from hypothesis import given, settings
from hypothesis import strategies as st
from linkage_fixtures import (
    AS_OF,
    E_A,
    E_B,
    E_C,
    INVENTED_LINK_KEY,
    L_TWO,
    MONTHS,
    P_JOINER,
    P_LEAVER,
    P_STAYER,
    P_TWO,
    REG_A,
    REG_B,
    REG_C,
    WORKER_NATIONALITIES,
    clean_world,
    link_work,
    residence,
    salary_file,
    salary_record,
    spell,
    write_feeds,
)
from registration_witness import Tables, Witness, linked_witness, source_witness

from eii_custodian.conformance import check_feed
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.conformance.schema_check import load_schema
from eii_custodian.linkage import LinkageRefusal, link


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def replace_csv(bundle: Path, table: str, rows: list[dict[str, str]]) -> None:
    path = bundle / f"{table}.csv"
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=tuple(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    rehash(bundle, table)


@pytest.mark.parametrize(
    "case,reason",
    [
        ("shared", "REGISTRATION_REPEATED"),
        ("canonical", "REGISTRATION_REPEATED"),
        ("shared_other_day", "REGISTRATION_REPEATED"),
        ("duplicate_equal", "DUPLICATE_ESTABLISHMENT_MONTH"),
        ("duplicate_other_number", "DUPLICATE_ESTABLISHMENT_MONTH"),
        ("duplicate_other_day", "DUPLICATE_ESTABLISHMENT_MONTH"),
    ],
)
def test_t1_register_refuses_without_values_or_output(
    tmp_path: Path, case: str, reason: str
) -> None:
    bundles, months = clean_world(tmp_path / "inputs")
    register = bundles["business_register.v1"]
    rows = read_csv(register / "establishment.csv")
    if case in {"shared", "shared_other_day"}:
        rows[1]["registration_number"] = rows[0]["registration_number"]
        if case == "shared_other_day":
            rows[1]["as_of_date"] = "2026-01-15"
    elif case == "canonical":
        rows[1]["registration_number"] = " " + REG_A.lower() + " "
    else:
        duplicate = dict(rows[0])
        if case == "duplicate_other_number":
            duplicate["registration_number"] = token("REG", "DELTA")
        if case == "duplicate_other_day":
            duplicate["as_of_date"] = "2026-01-15"
        rows.insert(1, duplicate)
    replace_csv(register, "establishment", rows)
    output = tmp_path / "SYN-output"
    output.mkdir()
    with pytest.raises(LinkageRefusal) as caught:
        link(
            bundles,
            months,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            work_parent=link_work(output),
        )
    error = caught.value
    assert error.reason == reason
    assert str(error) == reason
    assert error.args == (reason,)
    assert error.__cause__ is None
    assert error.__context__ is None
    forbidden = [str(output), str(register)] + [
        row[field]
        for row in rows
        for field in ("registration_number", "establishment_id", "trade_name")
    ]
    for value in forbidden:
        assert value not in str(error)
        assert value not in repr(error.args)
    assert list(output.iterdir()) == []


def raw_tables(bundles: dict[str, Path]) -> Tables:
    return {
        table: read_csv(bundles[contract] / f"{table}.csv")
        for contract, tables in (
            ("business_register.v1", ("legal_entity", "establishment")),
            ("employment.v1", ("employment_spell",)),
            ("wages.v1", ("salary_file", "salary_record")),
            ("residence.v1", ("residence",)),
        )
        for table in tables
    }


def run_world(
    bundles: dict[str, Path], months: tuple[RegisterMonth, ...], output: Path
) -> tuple[Witness, Witness]:
    tables = raw_tables(bundles)
    expected = source_witness(tables)
    link(
        bundles,
        months,
        INVENTED_LINK_KEY,
        output,
        WORKER_NATIONALITIES,
        work_parent=link_work(output),
    )
    jobs = read_csv(output / "linked_job_month.csv")
    homes = read_csv(output / "linked_resident_month.csv")
    for rows in (jobs, homes):
        assert "registration_number" not in rows[0]
        assert "trade_name" not in rows[0]
        assert {
            row["registration_number"] for row in tables["establishment"]
        }.isdisjoint(value for row in rows for value in row.values())
    return expected, linked_witness(tables, jobs, homes, INVENTED_LINK_KEY)


def test_t1_same_number_in_different_months_links(tmp_path: Path) -> None:
    bundles, months = clean_world(tmp_path / "inputs")
    # A number may name a different establishment in a later month.
    register = bundles["business_register.v1"]
    rows = read_csv(register / "establishment.csv")
    for row in rows:
        if row["as_of_date"][:7] == "2026-02":
            row["registration_number"] = {E_A: REG_B, E_B: REG_A, E_C: REG_C}[
                row["establishment_id"]
            ]
    replace_csv(register, "establishment", rows)
    expected, actual = run_world(bundles, months, tmp_path / "out")
    assert actual == expected
    assert len(actual.jobs) == 8


@pytest.mark.parametrize("number", ["", "N/A"])
def test_t1_unusable_registration_is_left_out_and_counted(
    tmp_path: Path, number: str
) -> None:
    bundles, months = clean_world(tmp_path / "inputs")
    register = bundles["business_register.v1"]
    rows = read_csv(register / "establishment.csv")
    # C has no job in January; leaving it out preserves the other eight jobs.
    rows[2]["registration_number"] = number
    replace_csv(register, "establishment", rows)
    report = link(
        bundles,
        months,
        INVENTED_LINK_KEY,
        tmp_path / "out",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "out"),
    )
    assert report.rejected_identifiers == 1
    assert report.linked_job_months == 8


# person, month, company, net QAR, basic QAR/month: independently hand-written.
EXPECTED_PAY = (
    (P_STAYER, "2026-01", REG_A, "3000.00", "2500.00"),
    (P_LEAVER, "2026-01", REG_A, "2000.00", "1800.00"),
    (P_TWO, "2026-01", REG_A, "4000.00", "3200.00"),
    (P_TWO, "2026-01", REG_B, "1500.00", "1400.00"),
    (P_STAYER, "2026-02", REG_A, "3100.00", "2500.00"),
    (P_JOINER, "2026-02", REG_C, "2500.00", "2200.00"),
    (P_TWO, "2026-02", REG_A, "4000.00", "3200.00"),
    (P_TWO, "2026-02", REG_B, "5000.00", "4100.00"),
)


def test_t2_jobs_reach_the_eight_hand_written_companies(tmp_path: Path) -> None:
    bundles, months = clean_world(tmp_path / "inputs")
    expected, actual = run_world(bundles, months, tmp_path / "out")
    hand = {
        (person, month, number) for person, month, number, _net, _basic in EXPECTED_PAY
    }
    assert set(expected.jobs) == hand
    assert set(actual.jobs) == hand


def test_t3_pay_and_file_totals_reach_the_hand_written_companies(
    tmp_path: Path,
) -> None:
    bundles, months = clean_world(tmp_path / "inputs")
    expected, actual = run_world(bundles, months, tmp_path / "out")
    hand = {
        (person, month, number): (Decimal(net), Decimal(basic))
        for person, month, number, net, basic in EXPECTED_PAY
    }
    assert expected.jobs == hand
    assert actual.jobs == hand
    totals: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for (_person, month, number), (net, _basic) in actual.jobs.items():
        assert net is not None
        totals[(number, month)] += net
    hand_totals = {
        (REG_A, "2026-01"): Decimal("9000.00"),
        (REG_B, "2026-01"): Decimal("1500.00"),
        (REG_A, "2026-02"): Decimal("7100.00"),
        (REG_B, "2026-02"): Decimal("5000.00"),
        (REG_C, "2026-02"): Decimal("2500.00"),
    }
    tables = raw_tables(bundles)
    file_totals: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
    for file in tables["salary_file"]:
        site = next(
            row
            for row in tables["establishment"]
            if row["as_of_date"][:7] == file["salary_month"]
            and row["establishment_id"] == file["employer_establishment_id"]
        )
        file_totals[(site["registration_number"], file["salary_month"])] += Decimal(
            file["total_salaries"]
        )
    assert dict(totals) == hand_totals == dict(file_totals)


def test_t4_home_of_two_job_person_follows_highest_net(tmp_path: Path) -> None:
    bundles, months = clean_world(tmp_path / "inputs")
    expected, actual = run_world(bundles, months, tmp_path / "out")
    hand = {
        (P_STAYER, "2026-01"): (REG_A, Decimal("3000.00")),
        (P_LEAVER, "2026-01"): (REG_A, Decimal("2000.00")),
        (P_TWO, "2026-01"): (REG_A, Decimal("4000.00")),
        (P_STAYER, "2026-02"): (REG_A, Decimal("3100.00")),
        (P_JOINER, "2026-02"): (REG_C, Decimal("2500.00")),
        (P_TWO, "2026-02"): (REG_B, Decimal("5000.00")),
    }
    assert expected.homes == hand
    assert actual.homes == hand


@st.composite
def drawn_worlds(draw: st.DrawFn) -> Tables:
    companies = draw(st.integers(min_value=2, max_value=4))
    people = draw(st.integers(min_value=1, max_value=4))
    tables: Tables = {
        name: []
        for name in (
            "legal_entity",
            "establishment",
            "establishment_activity",
            "employment_spell",
            "salary_file",
            "salary_record",
            "residence",
        )
    }
    file_index = 0
    for month_index, month in enumerate(MONTHS):
        for company in range(companies):
            site, entity = (
                ident("E", f"AB{company:02d}QR"),
                ident("L", f"CD{company:02d}ST"),
            )
            tables["legal_entity"].append(
                legal_entity(AS_OF[month], legal_entity_id=entity)
            )
            # Deliberately rotate the registration-to-establishment map by month.
            number = token("REG", f"DRAW{(company + month_index) % companies}")
            tables["establishment"].append(
                establishment(
                    AS_OF[month],
                    establishment_id=site,
                    legal_entity_id=entity,
                    registration_number=number,
                )
            )
            tables["establishment_activity"].append(
                activity(AS_OF[month], establishment_id=site)
            )
        for worker in range(people):
            member = person(worker + 1)
            employers = draw(
                st.sets(st.integers(min_value=0, max_value=companies - 1), min_size=1)
            )
            tables["residence"].append(residence(month, member, "42"))
            for company in sorted(employers):
                site = ident("E", f"AB{company:02d}QR")
                net = str(draw(st.integers(min_value=1000, max_value=1005)))
                basic = str(draw(st.integers(min_value=900, max_value=905)))
                file_index += 1
                tables["employment_spell"].append(spell(month, member, site))
                tables["salary_file"].append(
                    salary_file(file_index, site, month, net, "1")
                )
                tables["salary_record"].append(
                    salary_record(file_index, "1", member, net=net, basic=basic)
                )
    return tables


def write_drawn(
    folder: Path, tables: Tables
) -> tuple[dict[str, Path], tuple[RegisterMonth, ...]]:
    bundles = write_feeds(
        folder,
        legal=tables["legal_entity"],
        sites=tables["establishment"],
        activities=tables["establishment_activity"],
        spells=tables["employment_spell"],
        files=tables["salary_file"],
        records=tables["salary_record"],
        homes=tables["residence"],
    )
    months = tuple(
        RegisterMonth(
            month,
            frozenset(
                row["establishment_id"]
                for row in tables["establishment"]
                if row["as_of_date"][:7] == month
            ),
        )
        for month in MONTHS
    )
    return bundles, months


@settings(deadline=None)
@given(drawn_worlds())
def test_t5_drawn_witness_renaming_and_registration_exchange(tables: Tables) -> None:
    with TemporaryDirectory() as temporary:
        folder = Path(temporary)
        bundles, months = write_drawn(folder / "base", tables)
        expected, actual = run_world(bundles, months, folder / "base-out")
        assert actual == expected
        # Order-preserving establishment renaming keeps both tie rules intact.
        renaming = {
            value: ident("E", f"EF{index:02d}VW")
            for index, value in enumerate(
                sorted({row["establishment_id"] for row in tables["establishment"]})
            )
        }
        renamed = {
            name: [
                {field: renaming.get(value, value) for field, value in row.items()}
                for row in rows
            ]
            for name, rows in tables.items()
        }
        renamed_bundles, renamed_months = write_drawn(folder / "renamed", renamed)
        renamed_expected, renamed_actual = run_world(
            renamed_bundles, renamed_months, folder / "renamed-out"
        )
        assert renamed_expected == expected
        assert renamed_actual == actual
        # Only the two register numbers move. All jobs, rates and homes follow.
        exchange = {
            token("REG", "DRAW0"): token("REG", "DRAW1"),
            token("REG", "DRAW1"): token("REG", "DRAW0"),
        }
        exchanged = {name: [dict(row) for row in rows] for name, rows in tables.items()}
        for row in exchanged["establishment"]:
            row["registration_number"] = exchange.get(
                row["registration_number"], row["registration_number"]
            )
        exchanged_bundles, exchanged_months = write_drawn(
            folder / "exchanged", exchanged
        )
        exchanged_expected, exchanged_actual = run_world(
            exchanged_bundles, exchanged_months, folder / "exchanged-out"
        )
        moved = Witness(
            {
                (person, month, exchange.get(number, number)): pay
                for (person, month, number), pay in actual.jobs.items()
            },
            {
                key: (exchange.get(number, number), net)
                for key, (number, net) in actual.homes.items()
            },
        )
        assert exchanged_expected == moved
        assert exchanged_actual == moved


def feed_report(
    bundles: dict[str, Path],
    months: tuple[RegisterMonth, ...],
    contract: str,
    folder: Path,
):
    cells = folder / "SYN-cells.csv"
    write_catalogue(cells, tuple((cell, "9", "true") for cell in ("42", "43", "44")))
    return check_feed(
        bundles[contract],
        contract,
        folder / "SYN-unread-a",
        folder / "SYN-unread-b",
        cells,
        FeedDependencies(register_months=months),
        WORKER_NATIONALITIES.values,
    )


def without_unused_january_site(
    bundles: dict[str, Path], months: tuple[RegisterMonth, ...]
) -> tuple[RegisterMonth, ...]:
    """Make C a February-only company before planting a wrong-month pay file."""
    register = bundles["business_register.v1"]
    for table in ("establishment", "establishment_activity"):
        rows = read_csv(register / f"{table}.csv")
        replace_csv(
            register,
            table,
            [
                row
                for row in rows
                if not (
                    row["establishment_id"] == E_C
                    and row["as_of_date"][:7] == "2026-01"
                )
            ],
        )
    return tuple(
        RegisterMonth(
            item.month,
            item.establishment_ids - ({E_C} if item.month == "2026-01" else set()),
            tuple(
                (entity, members - ({E_C} if item.month == "2026-01" else set()))
                for entity, members in item.legal_entity_establishments
            ),
            item.linked_groups,
        )
        for item in months
    )


@pytest.mark.parametrize(
    "case,contract,feed_reason,counter,rejected",
    [
        ("file_other_month", "wages.v1", "WRONG_MONTH", "EMPLOYER_ABSENT", 0),
        ("job_absent", "employment.v1", "ESTABLISHMENT_ABSENT", "EMPLOYER_ABSENT", 0),
        ("number_for_job", "employment.v1", "IDENTIFIER_KIND", "WAGE_WITHOUT_SPELL", 1),
        ("number_for_file", "wages.v1", "IDENTIFIER_KIND", "WAGE_FILE_ABSENT", 1),
        ("legal_two", "wages.v1", "AMBIGUOUS_REGISTRATION", "", 0),
        ("files_exchanged", "wages.v1", "", "WAGE_WITHOUT_SPELL", 0),
    ],
)
def test_t6_crossed_keys_linkage_accepts_with_closed_counts_except_ambiguous_legal(
    tmp_path: Path,
    case: str,
    contract: str,
    feed_reason: str,
    counter: str,
    rejected: int,
) -> None:
    bundles, months = clean_world(tmp_path / "inputs")
    if case == "file_other_month":
        months = without_unused_january_site(bundles, months)
    assert feed_report(bundles, months, contract, tmp_path).verdict == "pass"
    table = "employment_spell" if contract == "employment.v1" else "salary_file"
    rows = read_csv(bundles[contract] / f"{table}.csv")
    if case == "file_other_month":
        rows[0]["employer_establishment_id"] = E_C
    elif case == "job_absent":
        rows[0]["establishment_id"] = ident("E", "ZZ9K2Q")
    elif case == "number_for_job":
        rows[0]["establishment_id"] = REG_A
    elif case == "number_for_file":
        rows[0]["employer_establishment_id"] = REG_A
    elif case == "legal_two":
        rows[0]["employer_establishment_id"] = L_TWO
    else:
        # Swap employers of January's A and B files, leaving person/file rows.
        rows[0]["employer_establishment_id"], rows[1]["employer_establishment_id"] = (
            rows[1]["employer_establishment_id"],
            rows[0]["employer_establishment_id"],
        )
    replace_csv(bundles[contract], table, rows)
    report = feed_report(bundles, months, contract, tmp_path)
    reasons = {entry.reason for entry in report.entries}
    if feed_reason:
        assert report.verdict == "refuse"
        assert feed_reason in reasons
    else:
        assert report.verdict == "pass"
        assert reasons == set()
    output = tmp_path / "out"
    if case == "legal_two":
        with pytest.raises(LinkageRefusal, match=r"^AMBIGUOUS_REGISTRATION$"):
            link(
                bundles,
                months,
                INVENTED_LINK_KEY,
                output,
                WORKER_NATIONALITIES,
                work_parent=link_work(output),
            )
        assert not output.exists()
        return
    linked = link(
        bundles,
        months,
        INVENTED_LINK_KEY,
        output,
        WORKER_NATIONALITIES,
        work_parent=link_work(output),
    )
    assert linked.rejected_identifiers == rejected
    assert dict(linked.unlinked)[counter] > 0
    expected_counts = dict.fromkeys(dict(linked.unlinked), 0)
    if case == "file_other_month":
        expected_counts.update(EMPLOYER_ABSENT=3, SPELL_WITHOUT_WAGE=3)
    elif case == "job_absent":
        expected_counts.update(
            EMPLOYER_ABSENT=1, WAGE_WITHOUT_SPELL=1, RESIDENCE_WITHOUT_JOB=1
        )
    elif case == "number_for_job":
        expected_counts.update(WAGE_WITHOUT_SPELL=1, RESIDENCE_WITHOUT_JOB=1)
    elif case == "number_for_file":
        expected_counts.update(WAGE_FILE_ABSENT=3, SPELL_WITHOUT_WAGE=3)
    else:
        expected_counts.update(WAGE_WITHOUT_SPELL=2, SPELL_WITHOUT_WAGE=2)
    assert dict(linked.unlinked) == expected_counts
    jobs = read_csv(output / "linked_job_month.csv")
    assert len(
        {(row["person_token"], row["month"], row["group_token"]) for row in jobs}
    ) == len(jobs)
    if case == "files_exchanged":
        assert dict(linked.unlinked)["SPELL_WITHOUT_WAGE"] == 2
        assert dict(linked.unlinked)["WAGE_WITHOUT_SPELL"] == 2
        expected_jobs = {
            (person, month, number)
            for person, month, number, _net, _basic in EXPECTED_PAY
        }
        decoded = linked_witness(
            raw_tables(bundles),
            jobs,
            read_csv(output / "linked_resident_month.csv"),
            INVENTED_LINK_KEY,
        )
        assert set(decoded.jobs) == expected_jobs


@pytest.mark.parametrize(
    "table,contract",
    [
        ("employment_spell", "employment.v1"),
        ("salary_file", "wages.v1"),
        ("salary_record", "wages.v1"),
        ("residence", "residence.v1"),
    ],
)
@pytest.mark.parametrize("column", ["registration_number", "trade_name"])
def test_t7_company_columns_refuse_in_linkage_and_feed(
    tmp_path: Path, table: str, contract: str, column: str
) -> None:
    bundles, months = clean_world(tmp_path / "inputs")
    assert feed_report(bundles, months, contract, tmp_path).verdict == "pass"
    rows = read_csv(bundles[contract] / f"{table}.csv")
    rows[0][column] = (
        REG_A if column == "registration_number" else "SYN invented company"
    )
    replace_csv(bundles[contract], table, rows)
    output = tmp_path / "out"
    with pytest.raises(LinkageRefusal, match=r"^HEADER_OUTSIDE_SCHEMA$"):
        link(
            bundles,
            months,
            INVENTED_LINK_KEY,
            output,
            WORKER_NATIONALITIES,
            work_parent=link_work(output),
        )
    assert not output.exists()
    report = feed_report(bundles, months, contract, tmp_path)
    assert report.verdict == "refuse"
    expected_reasons = {"HEADER_MISSING"}
    if table == "salary_file":
        expected_reasons |= {"ORPHAN_RECORD", "QUARANTINE_THRESHOLD"}
    if table == "salary_record":
        expected_reasons |= {"RECORD_COUNT", "WAGE_TOTAL", "QUARANTINE_THRESHOLD"}
    assert {entry.reason for entry in report.entries} == expected_reasons


def test_t7_only_declared_establishment_columns_name_a_company() -> None:
    expected = {
        "employment_spell": ["establishment_id"],
        "salary_file": ["employer_establishment_id"],
        "salary_record": [],
        "residence": [],
    }
    actual = {}
    for table, contract in (
        ("employment_spell", "employment.v1"),
        ("salary_file", "wages.v1"),
        ("salary_record", "wages.v1"),
        ("residence", "residence.v1"),
    ):
        columns = load_schema(contract, table)["properties"]
        actual[table] = [
            column
            for column in columns
            if any(
                word in column
                for word in (
                    "establishment",
                    "employer",
                    "company",
                    "registration",
                    "trade_name",
                    "legal_entity",
                    "group_id",
                )
            )
            and column != "employer_sector"
        ]
    assert actual == expected
