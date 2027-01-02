"""The wage feed: files and records of 24 months, on invented rows only."""

from __future__ import annotations

import calendar
import csv
import datetime as dt
import hashlib
import json
import os
import random
import weakref
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from builders import employment_row, ident, person, write_bundle
from custodian.tests.test_worldgen_stock import (
    historical_activity_count_bytes,
    sidecar_before,
    stock_inputs,
    stock_record,
)
from custodian.tests.work_place import work_place
from custodian.tests.worldgen.test_wage_month_rows import (
    ACTIVITY,
    SECTION,
    invented_level_rates,
    invented_wage_rates,
    job_row,
    level_of,
    policy_of,
)
from feed_builders import (
    activity,
    change_marker,
    establishment,
    legal_entity,
    residence_row,
)
from hypothesis import given, settings
from hypothesis import strategies as st
from linkage_fixtures import (
    INVENTED_LINK_KEY,
    REG_A,
    REG_B,
    REG_C,
    WORKER_NATIONALITIES,
    link_work,
)

from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.identifiers import classify
from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.conformance.schema_check import load_schema
from eii_custodian.linkage import link
from eii_custodian.linkage.spells import covers_month
from eii_custodian.worldgen.employment.company_lists import company_lists
from eii_custodian.worldgen.employment.identifiers import ID_STREAMS, IdentifierSequence
from eii_custodian.worldgen.employment.inputs import Parameters, WorldRefusal
from eii_custodian.worldgen.employment.spells import company_months
from eii_custodian.worldgen.employment.stock import build_december_stock
from eii_custodian.worldgen.employment.streams import RNG_STREAMS
from eii_custodian.worldgen.register import RegisterCompany
from eii_custodian.worldgen.wages import feed as wage_feed
from eii_custodian.worldgen.wages.coverage import Employer
from eii_custodian.worldgen.wages.feed import write_wage_feed
from eii_custodian.worldgen.wages.months import MonthRecord, month_records
from eii_custodian.worldgen.wages.parts import MonthPay

SEED = "SYN-wage-feed"
OTHER_SEED = "SYN-wage-feed-other"
BASE_SEED = "SYN-seed"
CONTRACT = "wages.v1"
GROUPS = ("invented_group_alpha", "invented_group_beta")
MARKERS = CONTRACT_MARKERS[CONTRACT]
WINDOW = tuple(f"{2024 + index // 12}-{index % 12 + 1:02d}" for index in range(24))
DECEMBER = "2025-12"
MARCH = "2024-03"
TABLES = ("salary_file", "salary_record")

EMP_A = ident("E", "AB7K2Q")
EMP_B = ident("E", "CD8M3R")
EMP_C = ident("E", "EF9N4S")
EMPLOYER_IDS = (EMP_A, EMP_B, EMP_C)
P_STAY, P_MOVE, P_PART, P_CAMP, P_LATE = (person(index) for index in range(1, 6))
PERSONS = (P_STAY, P_MOVE, P_PART, P_CAMP, P_LATE)
EMPLOYERS = tuple(Employer(eid, ACTIVITY, SECTION) for eid in EMPLOYER_IDS)
REGISTERS = tuple(RegisterMonth(month, frozenset(EMPLOYER_IDS)) for month in WINDOW)
HOUSING = {
    P_STAY: "family_housing",
    P_MOVE: "family_housing",
    P_PART: "family_housing",
    P_CAMP: "labour_accommodation",
    P_LATE: "family_housing",
}
RATES = (Fraction(0), Fraction(1, 4), Fraction(1, 2), Fraction(3, 4), Fraction(1))
EXCLUSIONS = [
    "government_entities",
    "oil_and_derivatives",
    "armed_forces_police",
    "financial_centre_employers",
    "casual_workers",
    "domestic_workers",
    "employer_family_members",
    "agriculture",
]
KNOWN_GAPS = [
    "Late files are missing in the last month.",
    "The number of files that are missing is not given.",
    "Pay covers only the covered jobs of the private sector.",
    "Amounts are generated and were filed by nobody.",
]
# The bytes of the base, taken on the unchanged code before the entry F existed.
BASE_FIRST_HUNDRED = {
    "E": "1cde7c9b75ba77a842ef391e17c96cc014a83bb4e4c25ac816087ef23b248277",
    "L": "97d5d406e55d308899f821a76621c58532db3ccc375e96bfb2af74e316f567e9",
    "P": "358b1eab5287c1202cda5857d0adf07c84f93d4c38c8023f1d08639d2374c347",
    "G": "453b4a11b5d2f5050588973064a00d014de80b2ff4ea7b69a32ad8627479b633",
}
# Recorded before the wage feed, with the empty gender column (S4-T13).
BASE_DECEMBER = {
    "december.json": "9e98b55ea882046f866d6f38f8fc68bd157dc3adcf1dcd10e57140d840545fd5",
    "december_salary_targets.csv": (
        "52f30e25a49435ed72f518922309d996c137eb56a8e5373f3e416cdb1f983c62"
    ),
    "december_stock.csv": (
        "1e86f5bc43e02b81a5ac5befcac53596fb95a8027e604bedb578735896c16896"
    ),
}
# The declarations of that day. Entries were added since; no byte of a record moved.
BASE_DECLARATIONS = "6b28d0069f18c2dd60f18bd41e9cdcdf68dabfbfb87a1a76e086110a05808ddb"
BASE_STOCK_STREAMS = (
    "establishment_ids",
    "legal_ids",
    "person_ids",
    "dormancy",
    "allocation",
    "nationality",
    "gender",
)


def small_jobs() -> list[dict[str, str]]:
    return [
        job_row(P_STAY, EMP_A, start="2024-01-01"),
        job_row(P_MOVE, EMP_A, start="2024-01-01", end="2024-12-31"),
        job_row(P_MOVE, EMP_B, start="2025-01-01"),
        job_row(P_PART, EMP_B, start="2024-06-10", end="2025-03-20"),
        job_row(P_CAMP, EMP_C, start="2024-01-01"),
        job_row(P_LATE, EMP_C, start="2025-02-01"),
    ]


def small_levels():
    rows = (
        level_of(P_STAY, EMP_A, "2024-01-01", "3000.00", "2400.00"),
        level_of(P_MOVE, EMP_A, "2024-01-01", "2800.00", "2400.00"),
        level_of(P_MOVE, EMP_B, "2025-01-01", "2800.00", "2400.00"),
        level_of(P_PART, EMP_B, "2024-06-10", "2800.00", "2400.00"),
        level_of(P_CAMP, EMP_C, "2024-01-01", "1450.00", "1000.00"),
        level_of(P_LATE, EMP_C, "2025-02-01", "1900.00", "1050.00"),
    )
    return {(row.person_id, row.establishment_id, row.spell_start): row for row in rows}


def small_month(
    month: str, *, overtime: Fraction = Fraction(1)
) -> tuple[MonthRecord, ...]:
    """One month of the small world; by default every record draws overtime."""
    return month_records(
        SEED,
        month,
        small_jobs(),
        small_levels(),
        HOUSING,
        EMPLOYERS,
        policy_of(PERSONS),
        RegisterMonth(month, frozenset(EMPLOYER_IDS)),
        invented_wage_rates(
            overtime_incidence=overtime, deduction_incidence=Fraction(1, 2)
        ),
        invented_level_rates(),
    )


def small_world(**kwargs) -> Iterator[tuple[MonthRecord, ...]]:
    for month in WINDOW:
        yield small_month(month, **kwargs)


def all_months() -> list[tuple[MonthRecord, ...]]:
    return list(small_world())


def write(
    root: Path,
    months: Iterable[Iterable[MonthRecord]] | None = None,
    *,
    rate=Fraction(0),
    seed: str = SEED,
    registers: tuple[RegisterMonth, ...] = REGISTERS,
):
    return write_wage_feed(
        small_world() if months is None else months,
        rate,
        registers,
        GROUPS,
        root / "scratch",
        root / "feed",
        work_parent=work_place(root),
        seed=seed,
    )


def refusal_code(operation: Callable[[], object]) -> str:
    try:
        operation()
    except WorldRefusal as error:
        return str(error)
    except Exception as error:
        return type(error).__name__
    return "not_refused"


def header(folder: Path, name: str) -> list[str]:
    with (folder / f"{name}.csv").open(newline="", encoding="utf-8") as handle:
        return next(csv.reader(handle))


def table(folder: Path, name: str) -> list[dict[str, str]]:
    with (folder / f"{name}.csv").open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def document(folder: Path, name: str):
    return json.loads((folder / name).read_text(encoding="utf-8"))


def refused(report) -> set[tuple[str, str]]:
    return {
        (entry.rule_id, entry.reason)
        for entry in report.entries
        if entry.verdict != "pass"
    }


def employers_of(month: str) -> set[str]:
    return {record.establishment_id for record in small_month(month)}


def pay(
    *,
    net: str,
    basic: str = "1000.00",
    extra: str = "5.00",
    overtime: str = "5.00",
    hours: str = "1.00",
    deductions: str = "0.00",
    reason: str | None = None,
    kind: str = "normal",
    housing: str | None = None,
    food: str | None = None,
    days: int = 31,
    standing: str = "0.00",
    standing_deduction: str = "0.00",
) -> MonthPay:
    return MonthPay(
        basic_salary=basic,
        extra_income=extra,
        overtime_allowance=overtime,
        extra_hours=hours,
        deductions=deductions,
        deduction_reason_code=reason,
        net_salary=net,
        payment_type=kind,
        housing_allowance=housing,
        food_allowance=food,
        transport_allowance=None,
        working_days=days,
        standing_allowance=standing,
        standing_deduction=standing_deduction,
    )


def one_month(
    records: tuple[MonthRecord, ...], month: str
) -> Iterator[tuple[MonthRecord, ...]]:
    for current in WINDOW:
        yield records if current == month else ()


def hand_records() -> tuple[MonthRecord, ...]:
    """Three persons with two employers in March 2024, handed in out of order."""
    camp = pay(
        net="1550.00",
        extra="550.00",
        overtime="100.00",
        hours="10.00",
        standing="450.00",
    )
    zero_month = pay(
        net="0.00",
        basic="2400.00",
        extra="800.00",
        overtime="0.00",
        hours="0.00",
        deductions="3200.00",
        reason="01",
        kind="delayed",
        housing="500.00",
        food="300.00",
        standing="800.00",
        standing_deduction="400.00",
    )
    deducted = pay(
        net="3120.00",
        basic="2400.00",
        extra="1040.00",
        overtime="240.00",
        hours="10.00",
        deductions="320.00",
        reason="01",
        housing="500.00",
        food="300.00",
        days=22,
        standing="800.00",
        standing_deduction="200.00",
    )
    return (
        MonthRecord(EMP_B, P_PART, MARCH, camp),
        MonthRecord(EMP_A, P_MOVE, MARCH, zero_month),
        MonthRecord(EMP_A, P_STAY, MARCH, deducted),
    )


def test_t1_the_unchanged_check_passes_24_months_with_the_contract_headers(
    tmp_path: Path,
) -> None:
    result = write(tmp_path)
    assert result.report.verdict == "pass"
    feed = tmp_path / "feed"
    for name in TABLES:
        assert header(feed, name) == list(load_schema(CONTRACT, name)["properties"])
    assert sorted(path.name for path in feed.iterdir()) == [
        "coverage.json",
        "feed_manifest.json",
        "salary_file.csv",
        "salary_record.csv",
    ]
    assert result.files == {month: len(employers_of(month)) for month in WINDOW}
    assert result.records == {month: len(small_month(month)) for month in WINDOW}
    assert list(result.files) == list(WINDOW) == list(result.records)
    assert len(table(feed, "salary_file")) == sum(result.files.values())
    assert len(table(feed, "salary_record")) == sum(result.records.values())
    assert result.late_employers == 0
    for row in table(feed, "salary_record"):
        assert row["payment_frequency"] == "M"
    for row in table(feed, "salary_file"):
        assert row["sif_version"] == "0"


def test_t1_the_result_and_the_documents_show_no_person_employer_or_amount(
    tmp_path: Path,
) -> None:
    result = write(tmp_path)
    feed = tmp_path / "feed"
    assert repr(result) == str(result) == "WageFeedResult()"
    shown = repr(result) + result.report.text()
    shown += (feed / "coverage.json").read_text(encoding="utf-8")
    assert "SYN-" not in shown
    for row in table(feed, "salary_record"):
        assert row["net_salary"] not in shown
    manifest = document(feed, "feed_manifest.json")
    assert {key: value for key, value in manifest.items() if key != "tables"} == {
        "contract": CONTRACT,
        "contract_revision": "1",
        "reference_period": "2024-01/2025-12",
        "adapter": "synthetic",
        "produced_at": "2025-12-31T00:00:00Z",
        "seed": SEED,
        **MARKERS,
    }
    assert [
        {key: value for key, value in entry.items() if key != "sha256"}
        for entry in manifest["tables"]
    ] == [
        {
            "name": name,
            "file": f"{name}.csv",
            "format": "csv",
            "row_count": len(table(feed, name)),
            **MARKERS,
        }
        for name in TABLES
    ]
    coverage = document(feed, "coverage.json")
    assert coverage["contract"] == CONTRACT
    assert coverage["reference_period"] == "2024-01/2025-12"
    assert coverage["known_gaps"] == KNOWN_GAPS
    assert [item["code"] for item in coverage["exclusions"]] == EXCLUSIONS
    assert [item["estimated_share"] for item in coverage["exclusions"]] == [None] * 8
    assert all(item["description"].strip() for item in coverage["exclusions"])
    assert coverage["exclusions_none_reason"] is None
    assert {key: coverage[key] for key in MARKERS} == MARKERS
    shown_words = json.dumps(coverage).lower()
    for word in ("paid", "measured", "observed", "official"):
        assert word not in shown_words


def test_t2_two_employers_three_persons_one_month_compared_whole(
    tmp_path: Path,
) -> None:
    result = write(tmp_path, one_month(hand_records(), MARCH))
    sequence = IdentifierSequence(SEED, "F")
    first, second = sequence.next(), sequence.next()
    marks = "synthetic,worldgen,va"
    created = "2024-04-01T00:00:00Z"
    files = (
        "file_id,employer_establishment_id,salary_month,file_created_at,"
        "total_salaries,record_count,sif_version,origin,generator_name,"
        "generator_version\n"
        f"{first},{EMP_A},{MARCH},{created},3120.00,2,0,{marks}\n"
        f"{second},{EMP_B},{MARCH},{created},1550.00,1,0,{marks}\n"
    )
    records = (
        "file_id,record_sequence,person_id,payment_frequency,working_days,"
        "net_salary,basic_salary,extra_hours,extra_income,deductions,payment_type,"
        "housing_allowance,food_allowance,transport_allowance,overtime_allowance,"
        "deduction_reason_code,origin,generator_name,generator_version\n"
        f"{first},1,{P_STAY},M,22,3120.00,2400.00,10.00,1040.00,320.00,normal,"
        f"500.00,300.00,,240.00,01,{marks}\n"
        f"{first},2,{P_MOVE},M,31,0.00,2400.00,0.00,800.00,3200.00,delayed,"
        f"500.00,300.00,,,01,{marks}\n"
        f"{second},1,{P_PART},M,31,1550.00,1000.00,10.00,550.00,0.00,normal,"
        f",,,100.00,,{marks}\n"
    )
    scratch = tmp_path / "scratch"
    assert (scratch / "salary_file.csv").read_text(encoding="utf-8") == files
    assert (scratch / "salary_record.csv").read_text(encoding="utf-8") == records
    assert result.files[MARCH] == 2
    assert result.records[MARCH] == 3
    assert sum(result.files.values()) == 2
    assert sum(result.records.values()) == 3


def test_t2_a_zero_pay_month_passes_with_an_empty_overtime_amount(
    tmp_path: Path,
) -> None:
    result = write(tmp_path, one_month(hand_records(), MARCH))
    assert result.report.verdict == "pass"
    shown = {
        row["person_id"]: (row["overtime_allowance"], row["extra_hours"])
        for row in table(tmp_path / "feed", "salary_record")
    }
    assert shown == {
        P_STAY: ("240.00", "10.00"),
        P_MOVE: ("", "0.00"),
        P_PART: ("100.00", "10.00"),
    }


def test_t2_a_world_without_any_overtime_passes(tmp_path: Path) -> None:
    result = write(tmp_path, small_world(overtime=Fraction(0)))
    assert result.report.verdict == "pass"
    rows = table(tmp_path / "feed", "salary_record")
    assert rows
    assert {(row["overtime_allowance"], row["extra_hours"]) for row in rows} == {
        ("", "0.00")
    }


def test_t2_a_zero_overtime_text_is_still_refused_by_the_unchanged_check(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A writer that let the zero out would be stopped by the check itself."""

    def as_held(pay_row: MonthPay, name: str) -> str:
        value = getattr(pay_row, name)
        return "" if value is None else str(value)

    monkeypatch.setattr(wage_feed, "_text", as_held)
    result = write(tmp_path, one_month(hand_records(), MARCH))
    assert result.report.verdict == "refuse"
    assert refused(result.report) == {
        ("DAT-07", "OMISSION_AS_ZERO"),
        ("DAT-10", "QUARANTINE_THRESHOLD"),
    }
    assert not (tmp_path / "feed").exists()


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"overtime_allowance": "0.00"}, "WAGE_FEED_OVERTIME_ZERO"),
        ({"housing_allowance": "0.00"}, "WAGE_FEED_PART_ZERO"),
        ({"food_allowance": "0.00"}, "WAGE_FEED_PART_ZERO"),
        ({"transport_allowance": "0.00"}, "WAGE_FEED_PART_ZERO"),
    ],
    ids=["overtime", "housing", "food", "transport"],
)
def test_t5_a_zero_without_its_reason_refuses(
    tmp_path: Path, change: dict[str, str], code: str
) -> None:
    good = hand_records()
    assert good[-1].pay.extra_hours == "10.00"
    bad = replace(good[-1], pay=replace(good[-1].pay, **change))
    months = one_month((*good[:-1], bad), MARCH)
    assert refusal_code(lambda: write(tmp_path, months)) == code
    assert not (tmp_path / "feed").exists()


def test_t3_late_filing_leaves_out_whole_december_files_and_nothing_else(
    tmp_path: Path,
) -> None:
    runs = {}
    for index, rate in enumerate(RATES):
        result = write(tmp_path / str(index), rate=rate)
        assert result.report.verdict == "pass"
        runs[rate] = (tmp_path / str(index) / "feed", result)
    december = employers_of(DECEMBER)
    last_feed, last = runs[Fraction(1)]
    filed_before = december
    for rate in RATES:
        feed, result = runs[rate]
        files = table(feed, "salary_file")
        filed = {
            row["employer_establishment_id"]
            for row in files
            if row["salary_month"] == DECEMBER
        }
        assert filed <= filed_before
        filed_before = filed
        assert result.late_employers == len(december) - len(filed)
        assert result.files == {
            **{month: len(employers_of(month)) for month in WINDOW},
            DECEMBER: len(filed),
        }
        december_ids = {
            row["file_id"] for row in files if row["salary_month"] == DECEMBER
        }
        late_records = [
            row
            for row in table(feed, "salary_record")
            if row["file_id"] in december_ids
        ]
        assert result.records[DECEMBER] == len(late_records)
        assert {row["person_id"] for row in late_records} == {
            record.person_id
            for record in small_month(DECEMBER)
            if record.establishment_id in filed
        }
        assert document(feed, "coverage.json")["months"] == [
            *({"month": month, "status": "complete"} for month in WINDOW[:-1]),
            {"month": DECEMBER, "status": "incomplete"},
        ]
        for name in TABLES:
            assert (
                (feed / f"{name}.csv")
                .read_bytes()
                .startswith((last_feed / f"{name}.csv").read_bytes())
            )
        sequence = IdentifierSequence(SEED, "F")
        assert [row["file_id"] for row in files] == [sequence.next() for _ in files]
    assert runs[Fraction(0)][1].late_employers == 0
    assert last.late_employers == len(december) == 3
    assert last.files[DECEMBER] == 0
    assert last.records[DECEMBER] == 0
    assert DECEMBER not in {
        row["salary_month"] for row in table(last_feed, "salary_file")
    }
    assert any(0 < result.late_employers < 3 for _feed, result in runs.values())


def test_t3_a_release_window_with_december_is_refused_by_the_unchanged_check(
    tmp_path: Path,
) -> None:
    result = write(tmp_path)
    assert result.report.verdict == "pass"
    unread = tmp_path / "no-number-file"
    with_december = check_feed(
        tmp_path / "feed",
        CONTRACT,
        unread,
        unread,
        None,
        FeedDependencies(register_months=REGISTERS, release_window=WINDOW),
        GROUPS,
    )
    assert with_december.verdict == "refuse"
    assert "INCOMPLETE_MONTH_IN_WINDOW" in {
        reason for _rule, reason in refused(with_december)
    }
    without = check_feed(
        tmp_path / "feed",
        CONTRACT,
        unread,
        unread,
        None,
        FeedDependencies(register_months=REGISTERS, release_window=WINDOW[:-1]),
        GROUPS,
    )
    assert without.verdict == "pass"


def test_t4_a_thousand_file_identifiers_are_valid_and_distinct() -> None:
    assert "F" in ID_STREAMS
    assert ID_STREAMS["F"] == "wage_file_ids"
    sequence = IdentifierSequence(BASE_SEED, "F")
    values = [sequence.next() for _ in range(1000)]
    assert len(set(values)) == 1000
    assert [classify("F", value) for value in values] == [None] * 1000
    assert all(value.startswith("SYN-F-") for value in values)
    other = IdentifierSequence(OTHER_SEED, "F")
    assert [other.next() for _ in range(1000)] != values


@pytest.mark.parametrize("name", TABLES)
@pytest.mark.parametrize("column", ("place_key", "gazetteer_key", "name", "lon", "lat"))
def test_generated_wages_refuse_each_place_column_with_a_valid_hash(
    tmp_path: Path, name: str, column: str
) -> None:
    assert write(tmp_path).report.verdict == "pass"
    bundle = tmp_path / "feed"
    unread = tmp_path / "no-number-file"
    args = (
        bundle,
        CONTRACT,
        unread,
        unread,
        None,
        FeedDependencies(register_months=REGISTERS, release_window=WINDOW[:-1]),
        GROUPS,
    )
    assert check_feed(*args).verdict == "pass"
    change_marker(bundle, "record", column, "SYN-invented-place", table=name)
    report = check_feed(*args)
    assert report.verdict == "refuse"
    assert ("DAT-08", "HEADER_MISSING") in refused(report)
    assert ("DAT-09", "HASH_MISMATCH") not in refused(report)


def sidecar_bytes(sidecar: dict[str, Any]) -> bytes:
    return json.dumps(
        sidecar, sort_keys=True, ensure_ascii=True, separators=(",", ":")
    ).encode()


def test_t4_the_four_present_kinds_and_the_december_files_keep_the_base_bytes(
    tmp_path: Path,
) -> None:
    for kind, expected in BASE_FIRST_HUNDRED.items():
        sequence = IdentifierSequence(BASE_SEED, kind)
        text = "\n".join(sequence.next() for _ in range(100))
        assert hashlib.sha256(text.encode()).hexdigest() == expected
    args = stock_inputs(tmp_path)
    (declarations,) = (arg for arg in args if isinstance(arg, Parameters))
    build_december_stock(
        *args,
        seed=BASE_SEED,
        destination=tmp_path / "out",
        input_record=stock_record(args[1]),
    )
    written = {path.name: path.read_bytes() for path in (tmp_path / "out").iterdir()}
    # The pin of december.json was taken while the file held the raw sums of the
    # table: they are laid back. The sidecar also names the declarations and carries a
    # sum over itself: with the old declarations named in it, every other byte has to
    # be the one of the base.
    written["december.json"] = sidecar_before(tmp_path / "out", args[1])
    sidecar = json.loads(written["december.json"])
    assert written["december.json"] == sidecar_bytes(sidecar)
    assert sidecar["input_hashes"]["manifest"] == declarations.sha256
    sidecar["input_hashes"]["manifest"] = BASE_DECLARATIONS
    # The count of companies that wait for a reviewed section is newer than the pin.
    written["december.json"] = historical_activity_count_bytes(sidecar)
    assert {
        name: hashlib.sha256(body).hexdigest() for name, body in written.items()
    } == BASE_DECEMBER
    assert RNG_STREAMS == BASE_STOCK_STREAMS
    assert {kind: ID_STREAMS[kind] for kind in "ELPG"} == {
        "E": "establishment_ids",
        "L": "legal_ids",
        "P": "person_ids",
        "G": "standin_group_ids",
    }


def months_missing() -> list[tuple[MonthRecord, ...]]:
    return all_months()[:-1]


def months_extra() -> list[tuple[MonthRecord, ...]]:
    return [*all_months(), ()]


def months_twice() -> list[tuple[MonthRecord, ...]]:
    rows = all_months()
    rows[3] = rows[2]
    return rows


def months_swapped() -> list[tuple[MonthRecord, ...]]:
    rows = all_months()
    rows[2], rows[3] = rows[3], rows[2]
    return rows


def months_mixed() -> list[tuple[MonthRecord, ...]]:
    rows = all_months()
    rows[2] = (*rows[2], rows[3][0])
    return rows


def months_outside() -> list[tuple[MonthRecord, ...]]:
    rows = all_months()
    rows[0] = tuple(replace(record, salary_month="2023-12") for record in rows[0])
    return rows


def months_person_twice() -> list[tuple[MonthRecord, ...]]:
    rows = all_months()
    rows[2] = (*rows[2], rows[2][0])
    return rows


@pytest.mark.parametrize(
    ("months", "code"),
    [
        (months_missing, "WAGE_FEED_MONTH_MISSING"),
        (months_extra, "WAGE_FEED_MONTH_EXTRA"),
        (months_twice, "WAGE_FEED_MONTH_REPEATED"),
        (months_swapped, "WAGE_FEED_MONTH_ORDER"),
        (months_mixed, "WAGE_FEED_RECORD_MONTH"),
        (months_outside, "WAGE_FEED_RECORD_MONTH"),
        (months_person_twice, "WAGE_MONTH_REPEATED"),
    ],
)
def test_t5_a_fault_of_the_months_refuses_by_its_code(
    tmp_path: Path, months: Callable[[], list[tuple[MonthRecord, ...]]], code: str
) -> None:
    assert refusal_code(lambda: write(tmp_path, iter(months()))) == code
    assert not (tmp_path / "feed").exists()


@pytest.mark.parametrize(
    "rate", [0.5, Fraction(3, 2), Fraction(-1, 2)], ids=["float", "above", "below"]
)
def test_t5_a_rate_outside_zero_to_one_or_no_exact_number_refuses(
    tmp_path: Path, rate: object
) -> None:
    assert refusal_code(lambda: write(tmp_path, rate=rate)) == "WAGE_FEED_RATE"
    assert not (tmp_path / "feed").exists()
    assert not (tmp_path / "scratch").exists()


@pytest.mark.parametrize("present", ["feed", "scratch"])
def test_t5_a_folder_that_exists_refuses(tmp_path: Path, present: str) -> None:
    (tmp_path / present).mkdir()
    assert refusal_code(lambda: write(tmp_path)) == "destination_exists"
    assert list((tmp_path / present).iterdir()) == []
    other = "scratch" if present == "feed" else "feed"
    assert not (tmp_path / other).exists()


def test_t5_a_verdict_that_is_not_pass_leaves_no_destination(tmp_path: Path) -> None:
    registers = tuple(
        RegisterMonth(month, frozenset({EMP_B, EMP_C}))
        if month == MARCH
        else RegisterMonth(month, frozenset(EMPLOYER_IDS))
        for month in WINDOW
    )
    result = write(tmp_path, registers=registers)
    assert result.report.verdict == "refuse"
    assert "WRONG_MONTH" in {reason for _rule, reason in refused(result.report)}
    assert not (tmp_path / "feed").exists()
    assert "SYN-" not in repr(result) + result.report.text()


def registers_of_a(first: str, last: str) -> tuple[RegisterMonth, ...]:
    """The registers of the window: company A stands in them from FIRST to LAST."""
    others = frozenset({EMP_B, EMP_C})
    return tuple(
        RegisterMonth(month, others | {EMP_A} if first <= month <= last else others)
        for month in WINDOW
    )


def months_with_a_only(first: str, last: str) -> list[tuple[MonthRecord, ...]]:
    """The small world, without the pay of company A outside FIRST to LAST."""
    return [
        tuple(
            record
            for record in records
            if record.establishment_id != EMP_A or first <= month <= last
        )
        for month, records in zip(WINDOW, small_world(), strict=True)
    ]


def assert_one_wrong_month(
    root: Path,
    first: str,
    last: str,
    planted: str,
    registers: tuple[RegisterMonth, ...] | None = None,
) -> None:
    """The feed passes; with the pay of A in one month more it is refused."""
    registers = registers or registers_of_a(first, last)
    months = months_with_a_only(first, last)
    assert write(root / "clean", months, registers=registers).report.verdict == "pass"
    index = WINDOW.index(planted)
    months[index] = small_month(planted)
    result = write(root / "planted", months, registers=registers)
    assert result.report.verdict == "refuse"
    # One wrong file of this small world is above the share that may be set aside.
    assert refused(result.report) == {
        ("DAT-46", "WRONG_MONTH"),
        ("DAT-10", "QUARANTINE_THRESHOLD"),
    }
    assert not (root / "planted" / "feed").exists()


def test_t5_pay_before_the_registration_month_refuses_the_feed(tmp_path: Path) -> None:
    """SYN-72, DAT-46: company A is registered in June 2024 and paid in May."""
    assert_one_wrong_month(tmp_path, "2024-06", "2025-12", "2024-05")


def registers_from_dates(dates: dict[str, str | None]) -> tuple[RegisterMonth, ...]:
    """The registers of the window, from the issue dates of an invented register."""
    rows = tuple(
        RegisterCompany(
            "biz_register",
            f"SYN-{index}",
            "Invented",
            "A",
            "A",
            None,
            True,
            f"SYN-{index}",
            registration_issue_date=day,
        )
        for index, day in enumerate(dates.values())
    )
    identifiers = {
        f"biz_register:{row.key}": (establishment, f"SYN-L-{row.key}")
        for row, establishment in zip(rows, dates, strict=True)
    }
    return company_lists(company_months(SimpleNamespace(rows=rows), identifiers))


@pytest.mark.parametrize("day", ["2024-06-01", "2024-06-30"])
def test_t5_the_registration_date_decides_the_first_paid_month(
    tmp_path: Path, day: str
) -> None:
    """SYN-72: the date of the register alone says from which month A may pay."""
    registers = registers_from_dates({EMP_A: day, EMP_B: None, EMP_C: "2019-03-05"})
    assert_one_wrong_month(tmp_path, "2024-06", "2025-12", "2024-05", registers)


def test_t5_pay_after_the_cancellation_month_refuses_the_feed(tmp_path: Path) -> None:
    """SYN-72, DAT-46: company A is cancelled in June 2025 and paid in July."""
    assert_one_wrong_month(tmp_path, "2024-01", "2025-06", "2025-07")


def test_t5_a_fault_in_the_middle_leaves_no_destination(tmp_path: Path) -> None:
    def failing() -> Iterator[tuple[MonthRecord, ...]]:
        for index, month in enumerate(WINDOW):
            if index == 5:
                raise RuntimeError("invented fault")
            yield small_month(month)

    assert refusal_code(lambda: write(tmp_path, failing())) == "RuntimeError"
    assert not (tmp_path / "feed").exists()


def refusing(index_of_fault: int) -> Iterator[tuple[MonthRecord, ...]]:
    for index, month in enumerate(WINDOW):
        if index == index_of_fault:
            raise WorldRefusal("invented_refusal")
        yield small_month(month)


@pytest.mark.parametrize("index_of_fault", [0, 5, len(WINDOW) - 1])
def test_t5_a_refusal_takes_its_own_files_away(
    tmp_path: Path, index_of_fault: int
) -> None:
    beside = tmp_path / "beside.csv"
    beside.write_text("of another run", encoding="utf-8")
    code = refusal_code(lambda: write(tmp_path, refusing(index_of_fault)))
    assert code == "invented_refusal"
    assert tmp_path.is_dir()
    assert [path.name for path in tmp_path.iterdir()] == ["beside.csv"]
    assert beside.read_text(encoding="utf-8") == "of another run"
    assert write(tmp_path).report.verdict == "pass"


def test_t5_a_standing_folder_and_its_files_stay(tmp_path: Path) -> None:
    held = tmp_path / "scratch" / "salary_record.csv"
    held.parent.mkdir()
    held.write_text("of another run", encoding="utf-8")
    code = refusal_code(lambda: write(tmp_path, refusing(5)))
    assert code == "destination_exists"
    assert held.read_text(encoding="utf-8") == "of another run"


def test_t5_a_folder_that_took_the_place_stays(tmp_path: Path) -> None:
    """The folder of this run is moved aside and another one stands at its place."""
    scratch, aside = tmp_path / "scratch", tmp_path / "aside"

    def swapping() -> Iterator[tuple[MonthRecord, ...]]:
        yield small_month(WINDOW[0])
        scratch.rename(aside)
        scratch.mkdir()
        for name in ("salary_file.csv", "salary_record.csv", "notes.txt"):
            (scratch / name).write_text("of another run", encoding="utf-8")
        raise WorldRefusal("invented_refusal")

    assert refusal_code(lambda: write(tmp_path, swapping())) == "invented_refusal"
    assert scratch.is_dir()
    assert {
        path.name: path.read_text(encoding="utf-8") for path in scratch.iterdir()
    } == {
        "salary_file.csv": "of another run",
        "salary_record.csv": "of another run",
        "notes.txt": "of another run",
    }
    assert list(aside.iterdir()) == []


def test_t5_an_empty_folder_that_took_the_place_stays(tmp_path: Path) -> None:
    scratch = tmp_path / "scratch"

    def swapping() -> Iterator[tuple[MonthRecord, ...]]:
        yield small_month(WINDOW[0])
        scratch.rename(tmp_path / "aside")
        scratch.mkdir()
        raise WorldRefusal("invented_refusal")

    assert refusal_code(lambda: write(tmp_path, swapping())) == "invented_refusal"
    assert scratch.is_dir()


def test_t5_a_file_of_another_run_inside_the_folder_stays(tmp_path: Path) -> None:
    scratch = tmp_path / "scratch"

    def nesting() -> Iterator[tuple[MonthRecord, ...]]:
        yield small_month(WINDOW[0])
        (scratch / "nested").mkdir()
        (scratch / "nested" / "salary_file.csv").write_text("other", encoding="utf-8")
        raise WorldRefusal("invented_refusal")

    assert refusal_code(lambda: write(tmp_path, nesting())) == "invented_refusal"
    assert scratch.is_dir()
    assert [path.name for path in scratch.iterdir()] == ["nested"]
    kept = scratch / "nested" / "salary_file.csv"
    assert kept.read_text(encoding="utf-8") == "other"


def test_t5_a_table_that_is_gone_does_not_keep_the_other(tmp_path: Path) -> None:
    scratch = tmp_path / "scratch"

    def taking() -> Iterator[tuple[MonthRecord, ...]]:
        yield small_month(WINDOW[0])
        (scratch / "salary_file.csv").unlink()
        raise WorldRefusal("invented_refusal")

    assert refusal_code(lambda: write(tmp_path, taking())) == "invented_refusal"
    assert tmp_path.is_dir()
    assert list(tmp_path.iterdir()) == []


@pytest.mark.parametrize("name", ["salary_file.csv", "salary_record.csv"])
def test_t5_a_table_that_took_the_place_of_ours_stays(
    tmp_path: Path, name: str
) -> None:
    scratch = tmp_path / "scratch"

    def replacing() -> Iterator[tuple[MonthRecord, ...]]:
        yield small_month(WINDOW[0])
        (scratch / name).unlink()
        (scratch / name).write_text("of another run", encoding="utf-8")
        raise WorldRefusal("invented_refusal")

    assert refusal_code(lambda: write(tmp_path, replacing())) == "invented_refusal"
    assert scratch.is_dir()
    assert [path.name for path in scratch.iterdir()] == [name]
    assert (scratch / name).read_text(encoding="utf-8") == "of another run"


@pytest.mark.parametrize("tables", [0, 1, 2])
def test_t5_a_refusal_before_the_first_month_takes_what_was_made(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, tables: int
) -> None:
    """It comes with no table made, with one, and with both when the months begin."""
    scratch = tmp_path / "scratch"
    seen: list[list[str]] = []
    load = wage_feed.load_schema

    def there() -> None:
        seen.append(sorted(path.name for path in scratch.iterdir()))

    def schema(contract: str, table: str) -> dict[str, Any]:
        if tables < 2 and table == ("salary_file", "salary_record")[tables]:
            there()
            raise WorldRefusal("invented_refusal")
        return load(contract, table)

    class Refusing:
        def __iter__(self) -> Iterator[tuple[MonthRecord, ...]]:
            there()
            raise WorldRefusal("invented_refusal")

    monkeypatch.setattr(wage_feed, "load_schema", schema)
    given = cast("Iterator[tuple[MonthRecord, ...]]", Refusing())
    assert refusal_code(lambda: write(tmp_path, given)) == "invented_refusal"
    monkeypatch.undo()
    assert seen == [["salary_file.csv", "salary_record.csv"][:tables]]
    assert tmp_path.is_dir()
    assert list(tmp_path.iterdir()) == []
    assert write(tmp_path).report.verdict == "pass"


def test_t5_a_table_that_came_before_ours_stays(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    kept = tmp_path / "scratch" / "salary_file.csv"

    def schema(_contract: str, _table: str) -> dict[str, Any]:
        kept.write_text("of another run", encoding="utf-8")
        raise WorldRefusal("invented_refusal")

    monkeypatch.setattr(wage_feed, "load_schema", schema)
    assert refusal_code(lambda: write(tmp_path)) == "invented_refusal"
    assert kept.is_file()
    assert kept.read_text(encoding="utf-8") == "of another run"


def test_t5_the_first_refusal_stays_when_a_close_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    closed: list[int] = []
    close = os.close

    def failing(descriptor: int) -> None:
        closed.append(descriptor)
        close(descriptor)
        raise OSError("invented fault")

    def refusing_then() -> Iterator[tuple[MonthRecord, ...]]:
        yield small_month(WINDOW[0])
        monkeypatch.setattr("os.close", failing)
        raise WorldRefusal("invented_refusal")

    code = refusal_code(lambda: write(tmp_path, refusing_then()))
    monkeypatch.undo()
    assert code == "invented_refusal"
    # The folder and the two tables, each closed once.
    assert len(closed) == len(set(closed)) == 3
    assert list(tmp_path.iterdir()) == []


def test_t5_the_first_refusal_stays_when_a_table_cannot_be_closed(
    tmp_path: Path,
) -> None:
    table = tmp_path / "scratch" / "salary_record.csv"

    def breaking() -> Iterator[tuple[MonthRecord, ...]]:
        yield small_month(WINDOW[0])
        held = [
            int(entry.name)
            for entry in Path("/proc/self/fd").iterdir()
            if entry.is_symlink() and entry.exists() and entry.resolve() == table
        ]
        os.close(min(held))
        raise WorldRefusal("invented_refusal")

    assert refusal_code(lambda: write(tmp_path, breaking())) == "invented_refusal"


def test_t5_a_written_feed_tells_that_a_close_failed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    close = os.close

    def failing(descriptor: int) -> None:
        close(descriptor)
        raise OSError("invented fault")

    def last_month() -> Iterator[tuple[MonthRecord, ...]]:
        for month in WINDOW:
            yield small_month(month)
        monkeypatch.setattr("os.close", failing)

    code = refusal_code(lambda: write(tmp_path, last_month()))
    monkeypatch.undo()
    assert code == "WAGE_FEED_IO"
    assert not (tmp_path / "feed").exists()


def test_t5_the_first_refusal_stays_when_the_folder_cannot_go(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def stuck(*_args: object, **_more: object) -> None:
        raise OSError("invented fault")

    monkeypatch.setattr("os.rmdir", stuck)
    code = refusal_code(lambda: write(tmp_path, refusing(5)))
    assert code == "invented_refusal"


def test_t6_one_month_is_held_at_a_time(tmp_path: Path) -> None:
    seen: list[int | None] = []
    path = tmp_path / "scratch" / "salary_record.csv"

    def counting() -> Iterator[tuple[MonthRecord, ...]]:
        for month in WINDOW:
            written = None
            if path.exists():
                written = len(path.read_text(encoding="utf-8").splitlines()) - 1
            seen.append(written)
            yield small_month(month)

    result = write(tmp_path, counting())
    assert result.report.verdict == "pass"
    sizes = [len(small_month(month)) for month in WINDOW]
    assert seen == [sum(sizes[:index]) for index in range(len(WINDOW))]


def test_t6_the_records_of_a_month_are_let_go_before_the_next(tmp_path: Path) -> None:
    """Nothing keeps a record of a month when the next month is asked for."""
    alive: list[int] = []
    handed: list[weakref.ref[MonthRecord]] = []

    def watching() -> Iterator[tuple[MonthRecord, ...]]:
        for month in WINDOW:
            alive.append(sum(record() is not None for record in handed))
            held = small_month(month)
            handed[:] = [weakref.ref(record) for record in held]
            assert handed
            yield held
            del held

    assert write(tmp_path, watching()).report.verdict == "pass"
    assert alive == [0] * len(WINDOW)


def shuffled_world(order: int) -> Iterator[tuple[MonthRecord, ...]]:
    rng = random.Random(order)
    for month in WINDOW:
        rows = list(small_month(month))
        rng.shuffle(rows)
        yield tuple(rows)


def test_t7_the_same_input_gives_the_same_bytes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    base = dt.datetime

    class Clock(base):
        hour_value = 1

        @classmethod
        def now(cls, tz=None):
            return cls(2031, 5, 6, cls.hour_value, tzinfo=tz)

        @classmethod
        def today(cls):
            return cls.now()

    monkeypatch.setattr(dt, "datetime", Clock)
    assert write(tmp_path / "a").report.verdict == "pass"
    Clock.hour_value = 23
    assert list(shuffled_world(7)) != all_months()
    assert write(tmp_path / "b", shuffled_world(7)).report.verdict == "pass"
    a, b = tmp_path / "a" / "feed", tmp_path / "b" / "feed"
    assert {path.name: path.read_bytes() for path in a.iterdir()} == {
        path.name: path.read_bytes() for path in b.iterdir()
    }
    assert write(tmp_path / "c", seed=OTHER_SEED).report.verdict == "pass"
    ids_a = [row["file_id"] for row in table(a, "salary_file")]
    ids_c = [row["file_id"] for row in table(tmp_path / "c" / "feed", "salary_file")]
    assert len(ids_a) == len(ids_c)
    assert set(ids_a).isdisjoint(ids_c)
    for row in table(a, "salary_file"):
        year, month = (int(part) for part in row["salary_month"].split("-"))
        following = f"{year + month // 12}-{month % 12 + 1:02d}"
        assert row["file_created_at"] == f"{following}-01T00:00:00Z"


def month_end(month: str) -> str:
    year, number = (int(part) for part in month.split("-"))
    return f"{month}-{calendar.monthrange(year, number)[1]:02d}"


def other_feeds(root: Path) -> dict[str, Path]:
    """Register, employment and homes of the same small world, written by hand."""
    period = f"{WINDOW[0]}/{WINDOW[-1]}"
    sites_of = (
        (EMP_A, ident("L", "Q4W8NB"), REG_A, "42"),
        (EMP_B, ident("L", "H5P2TX"), REG_B, "43"),
        (EMP_C, ident("L", "K7R3MD"), REG_C, "44"),
    )
    legal, sites, activities, spells, homes = [], [], [], [], []
    for month in WINDOW:
        as_of = month_end(month)
        for site, legal_id, number, cell in sites_of:
            legal.append(legal_entity(as_of, legal_entity_id=legal_id))
            sites.append(
                establishment(
                    as_of,
                    establishment_id=site,
                    legal_entity_id=legal_id,
                    registration_number=number,
                    registered_cell=cell,
                )
            )
            activities.append(activity(as_of, establishment_id=site))
        open_jobs = [
            job
            for job in small_jobs()
            if covers_month(job["start"], job["end"] or None, month)
        ]
        for job in open_jobs:
            spells.append(
                employment_row(
                    reference_month=month,
                    person_id=job["person_id"],
                    establishment_id=job["establishment_id"],
                    spell_start=job["start"],
                    spell_end=job["end"] if job["end"].startswith(month) else "",
                    nationality_group=GROUPS[0],
                )
            )
        for worker in sorted({job["person_id"] for job in open_jobs}):
            homes.append(
                residence_row(as_of, person_id=worker, housing_class=HOUSING[worker])
            )
    tables = {
        "business_register.v1": {
            "legal_entity": legal,
            "establishment": sites,
            "establishment_activity": activities,
        },
        "employment.v1": {"employment_spell": spells},
        "residence.v1": {"residence": homes},
    }
    return {
        contract: write_bundle(root / contract, contract, rows, reference_period=period)
        for contract, rows in tables.items()
    }


def test_t8_the_unchanged_linking_finds_every_wage_inside_a_job(
    tmp_path: Path,
) -> None:
    result = write(tmp_path)
    assert result.report.verdict == "pass"
    bundles = {**other_feeds(tmp_path / "others"), CONTRACT: tmp_path / "feed"}
    report = link(
        bundles,
        REGISTERS,
        INVENTED_LINK_KEY,
        tmp_path / "linked",
        WORKER_NATIONALITIES,
        work_parent=link_work(tmp_path / "linked"),
    )
    unlinked = dict(report.unlinked)
    assert unlinked["WAGE_WITHOUT_SPELL"] == 0
    assert unlinked["MONTH_OUTSIDE_SPELL"] == 0
    assert unlinked["WAGE_FILE_ABSENT"] == 0
    assert unlinked["EMPLOYER_ABSENT"] == 0
    assert unlinked["SPELL_WITHOUT_WAGE"] == 0
    assert report.linked_job_months == sum(result.records.values())


def cents_text(cents: int) -> str:
    return f"{cents // 100}.{cents % 100:02d}"


def _drawn_pay(net_cents: int) -> MonthPay:
    """Keep every drawn net, including zero, and balance the other amounts."""
    row = pay(net=cents_text(net_cents))
    basic = Decimal(row.basic_salary)
    gap = Decimal(row.net_salary) - basic - Decimal(row.extra_income)
    if gap < 0:
        return replace(row, deductions=str(-gap), deduction_reason_code="01")
    return replace(row, basic_salary=str(basic + gap))


@st.composite
def drawn_months(draw: st.DrawFn) -> list[tuple[MonthRecord, ...]]:
    keys = st.tuples(st.sampled_from(EMPLOYER_IDS), st.sampled_from(PERSONS))
    months = []
    for index, month in enumerate(WINDOW):
        pairs = draw(st.lists(keys, unique=True, min_size=int(index == 0), max_size=6))
        months.append(
            tuple(
                MonthRecord(
                    employer,
                    worker,
                    month,
                    _drawn_pay(draw(st.integers(0, 10**9))),
                )
                for employer, worker in pairs
            )
        )
    return months


@settings(max_examples=10, deadline=None)
@given(months=drawn_months())
def test_t9_property_each_file_holds_the_records_handed_in(
    tmp_path_factory: pytest.TempPathFactory, months: list[tuple[MonthRecord, ...]]
) -> None:
    root = tmp_path_factory.mktemp("invented-wage-feed")
    result = write(root, iter(months))
    assert result.report.verdict == "pass"
    handed: dict[tuple[str, str], list[tuple[str, str]]] = defaultdict(list)
    for month_rows in months:
        for record in month_rows:
            handed[(record.salary_month, record.establishment_id)].append(
                (record.person_id, record.pay.net_salary)
            )
    by_file: dict[str, list[dict[str, str]]] = defaultdict(list)
    for row in table(root / "feed", "salary_record"):
        by_file[row["file_id"]].append(row)
    files = table(root / "feed", "salary_file")
    assert len({row["file_id"] for row in files}) == len(files)
    written = {}
    for row in files:
        rows = by_file.pop(row["file_id"])
        key = (row["salary_month"], row["employer_establishment_id"])
        assert key not in written
        written[key] = [(item["person_id"], item["net_salary"]) for item in rows]
        assert [item["record_sequence"] for item in rows] == [
            str(number) for number in range(1, len(rows) + 1)
        ]
        assert row["record_count"] == str(len(rows))
        total = sum(Decimal(item["net_salary"]) for item in rows)
        assert Decimal(row["total_salaries"]) == total
        assert row["total_salaries"] == f"{total:.2f}"
    assert not by_file
    assert written == {key: sorted(value) for key, value in handed.items()}
    assert result.files == {
        month: len({record.establishment_id for record in rows})
        for month, rows in zip(WINDOW, months, strict=True)
    }
    assert result.records == {
        month: len(rows) for month, rows in zip(WINDOW, months, strict=True)
    }
