"""The payroll window, checked against both sealed feeds. Invented inputs only."""

from __future__ import annotations

import csv
import hashlib
import json
import sys
from collections import Counter, defaultdict
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from custodian.tests.test_worldgen_stock import stock_inputs, stock_record
from custodian.tests.work_place import work_place
from custodian.tests.worldgen import test_month_producer as employment
from custodian.tests.worldgen.test_employment_gender import invented_gender
from custodian.tests.worldgen.test_wage_month_rows import (
    invented_level_rates,
    invented_wage_rates,
)
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.conformance.feed import check_feed
from eii_custodian.conformance.feed_hash import feed_sha256
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.worldgen.calibration.values import CompanyCell, WorkforceCell
from eii_custodian.worldgen.employment import spells
from eii_custodian.worldgen.employment.gender import ABSENT_GENDER, prepare_gender
from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.inputs import FlowRates, WorldRefusal
from eii_custodian.worldgen.employment.month_producer import (
    ConformanceFailure,
    MonthInputs,
    MonthResult,
    produce_months,
)
from eii_custodian.worldgen.employment.stock import build_december_stock
from eii_custodian.worldgen.register.snapshot import identifier_mapping
from eii_custodian.worldgen.wages import feed, months, reference, spell_levels
from eii_custodian.worldgen.wages.coverage import (
    MARKERS,
    CoveragePolicy,
    Employer,
    classify_coverage,
)
from eii_custodian.worldgen.wages.month_producer import (
    WageMonthInputs,
    WageMonthResult,
    home_pay,
    produce_wage_months,
)

WINDOW = employment.PERIODS
DECEMBER = "2025-12"
SEED = "SYN-pay-window"


def _read(folder, name):
    with (folder / f"{name}.csv").open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, strict=True))


def _payments(folder):
    headers = _read(folder, "salary_file")
    index = {
        row["file_id"]: (row["salary_month"], row["employer_establishment_id"])
        for row in headers
    }
    assert len(index) == len(headers) == len(set(index.values()))
    return [
        ((*index[row["file_id"]], row["person_id"]), row)
        for row in _read(folder, "salary_record")
    ]


def _rewrite(folder, name, rows):
    table = folder / f"{name}.csv"
    with table.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    # A fresh seal means a hash failure cannot answer for the semantic check.
    path = folder / "feed_manifest.json"
    manifest = json.loads(path.read_bytes())
    entry = next(item for item in manifest["tables"] if item["name"] == name)
    entry.update(
        sha256=hashlib.sha256(table.read_bytes()).hexdigest(), row_count=len(rows)
    )
    path.write_text(json.dumps(manifest), encoding="utf-8")


def _inputs(source, employers, pairs, housing, excluded=()):
    result = produce_months(source)
    assert isinstance(result, MonthResult)
    policy = CoveragePolicy(
        True,
        {e.section: False for e in employers},
        {person: person in excluded for person in housing},
    )
    stock = source.december
    coverage = classify_coverage(stock.stock, employers, policy)
    rows = tuple(
        dict(
            person_id=row["person_id"],
            establishment_id=row["establishment_id"],
            reference_month=DECEMBER,
            reference_net_qar=pairs[row["person_id"]][0],
            reference_basic_qar=pairs[row["person_id"]][1],
            **MARKERS,
        )
        for row in coverage
    )
    hashes = {
        "stock": stock.sidecar["tables"]["december_stock.csv"],
        "targets": stock.sidecar["tables"]["december_salary_targets.csv"],
        "stock_metadata": reference._digest(stock.sidecar),
        "employers": reference._digest(
            sorted(employers, key=lambda e: e.establishment_id)
        ),
    }
    pay = reference.PayResult(
        coverage, rows, dict(input_hashes=hashes, reference_month=DECEMBER)
    )
    return WageMonthInputs(
        employment=source,
        sealed=result,
        reference=pay,
        employers=employers,
        policy=policy,
        housing=housing,
        rates=invented_wage_rates(),
        level_rates=invented_level_rates(),
        late_filing_rate=Fraction(0),
        seed=SEED,
        scratch=source.destination.parent / "writing",
        destination=source.destination.parent / "wages",
        work_parent=source.work_parent,
    )


def _hand(root, monkeypatch, *, boundary=False, extra=0, drawn=False):
    registers, table, parameters, bands, groups, lineage = stock_inputs(root)
    registers = replace(
        registers, rows=tuple(employment._company(f"SYN-{k}", k, None) for k in "ABC")
    )
    band = "s10_49" if boundary else "s01_09"
    table = replace(
        table,
        companies=(
            CompanyCell("A", "national", "s01_09", 1, 1),
            CompanyCell("B", "national", band, 1, 2),
        ),
        workforce=(
            WorkforceCell("1", "A", "s01_09", 1, Decimal(3000), 1),
            WorkforceCell("2", "A", "s01_09", 2, Decimal(4300), 2),
            WorkforceCell("1", "B", band, 1, Decimal(3800), 3),
            WorkforceCell("3", "B", band, 9 if boundary else 1, Decimal(1600), 4),
        ),
        declared_format=replace(table.declared_format, salary_rounding_unit=Decimal(1)),
        sections=("A", "B", "C"),
    )
    options = {}
    sums = None
    ready = ABSENT_GENDER
    if drawn:
        state, declaration = invented_gender(root / "mix")
        ready = prepare_gender(state, declaration)
        options = dict(gender=state, gender_declaration=declaration)
        sums = {"gender_mix": state.table.sha256}
    stock = build_december_stock(
        registers,
        table,
        parameters,
        bands,
        groups,
        lineage,
        seed=SEED,
        destination=root / "december",
        input_record=stock_record(table, sums),
        **options,
    )
    source = MonthInputs(
        registers=registers,
        december=stock,
        rates=employment.RATES,
        groups=groups,
        prepared=ready,
        titles=employment.TITLES,
        seed=SEED,
        scratch=root / "building",
        destination=root / "jobs",
        work_parent=work_place(root),
    )
    return _hand_history(source, monkeypatch, boundary, extra)


def _hand_history(source, monkeypatch, boundary, extra):
    ids = identifier_mapping(source.registers, SEED)
    a, b, c = (ids[f"biz_register:SYN-{key}"][0] for key in "ABC")
    employers = (
        Employer(a, "A", "A"),
        Employer(b, "A" if boundary else "B", "B"),
        Employer(c, "A", "C"),
    )
    sequence = IdentifierSequence("SYN-earlier", "P")
    first, second, third, mover, *new = sorted(
        source.december.stock,
        key=lambda r: (r["registration_number"], r["occupation_group"]),
    )
    fixed = [first, second, third, mover, *new]
    pairs = dict(
        zip(
            (r["person_id"] for r in fixed),
            [
                ("3000.00", "2222.00"),
                ("4200.00", "3030.00"),
                ("4400.00", "3232.00"),
                ("3800.00", "3030.00"),
                *[("1600.00", "1000.00")] * len(new),
            ],
            strict=True,
        )
    )
    history = [
        spells.Spell(row, row["person_id"], 1 if row in fixed[:3] else 24, None)
        for row in fixed
    ]
    old = dict(mover, establishment_id=c, registration_number="SYN-C")
    leaver = dict(old, person_id=sequence.next())
    history.extend(
        [
            spells.Spell(old, old["person_id"], 1, 23),
            spells.Spell(leaver, leaver["person_id"], 1, 12),
        ]
    )
    if boundary:
        # C has ten staff in November, fewer in October. A has ten in
        # November but only three in December. B has ten in December.
        for template, start, end, count in (
            (old, 1, 23, 8),
            (old, 23, 23, 1),
            (first, 1, 23, 7),
            (first, 1, 12, extra),
        ):
            for _ in range(count):
                p = sequence.next()
                history.append(spells.Spell(dict(template, person_id=p), p, start, end))
    people = {s.row["person_id"]: "family_housing" for s in history}
    people[mover["person_id"]] = "labour_accommodation"
    people[leaver["person_id"]] = "unknown"
    people[new[0]["person_id"]] = "institution"
    flows = tuple(
        spells.Flow(
            i,
            sum(s.first <= i <= (s.last or 24) for s in history),
            sum(s.first == i for s in history),
            0,
            sum(s.last == i for s in history),
            int(i == 23),
        )
        for i in range(1, 25)
    )
    walk = spells.SpellWalk(
        tuple(sorted(history, key=lambda s: s.row["person_id"])), flows, {}, 3, 0, (), 0
    )
    # The backward draw cannot populate an employer absent from December.
    # Hand its input history to the actual producer. Keep its register checks,
    # conformance, seal and read-back. T3 also runs the real backward draw.
    with monkeypatch.context() as patch:
        patch.setattr(spells, "derive_spells", lambda *args, **kwargs: walk)
        case = _inputs(source, employers, pairs, people)
    return case, (a, b, c), tuple(r["person_id"] for r in [*fixed, leaver])


def _drawn(root, seed=0):
    source = employment._case(root, seed=f"SYN-walk-{seed}", issue="2023-01-01")
    source = replace(
        source, rates=FlowRates(Fraction(1, 3), Fraction(1, 3), Fraction(0), "a" * 64)
    )
    stock = source.december.stock
    employers = tuple(Employer(r["establishment_id"], "A", "A") for r in stock)
    pairs = {r["person_id"]: ("1550.00", "1000.00") for r in stock}
    # The draw adds one distinct earlier leaver at each step.
    sequence = IdentifierSequence(
        source.seed, "P", dict(source.december.sidecar["continuation"]["P"])
    )
    earlier = [sequence.next() for _ in WINDOW[:-1]]
    housing = dict.fromkeys([*pairs, *earlier], "family_housing")
    return _inputs(source, employers, pairs, housing, earlier[:1])


def _success(case):
    result = produce_wage_months(case)
    assert isinstance(result, WageMonthResult)
    assert repr(result) == str(result) == "WageMonthResult()"
    assert result.feed_sha256 == feed_sha256(case.destination, "wages.v1")
    assert not case.scratch.exists()
    return result


def _refuses(case, code):
    try:
        produce_wage_months(case)
    except Exception as error:
        assert type(error) is WorldRefusal
        assert error.args == (code,)
        assert str(error) == code
        assert repr(error) == f"WorldRefusal({code!r})"
        assert error.__cause__ is error.__context__ is None
    else:
        pytest.fail(f"Expected {code}")
    assert not case.scratch.exists()
    if code != "destination_exists":
        assert not case.destination.exists()


def test_t2_four_months_by_hand(tmp_path, monkeypatch):
    case, (a, b, c), (one, two, three, move, new, leave) = _hand(tmp_path, monkeypatch)
    result = _success(case)
    # Basic, allowances, deductions, net. No drawn amounts in this case.
    before = {
        (a, one): ("2200.00", "800.00", "22.00", "2978.00"),
        (a, two): ("3000.00", "1170.00", "0.00", "4170.00"),
        (a, three): ("3200.00", "1168.00", "0.00", "4368.00"),
        (c, move): ("2200.00", "778.00", "0.00", "2978.00"),
        (c, leave): ("2200.00", "800.00", "22.00", "2978.00"),
    }
    after = {
        (a, one): ("2222.00", "800.00", "22.00", "3000.00"),
        (a, two): ("3030.00", "1170.00", "0.00", "4200.00"),
        (a, three): ("3232.00", "1168.00", "0.00", "4400.00"),
    }
    through_november = after | {(c, move): ("2222.00", "778.00", "0.00", "3000.00")}
    december = after | {
        (b, move): ("3030.00", "770.00", "0.00", "3800.00"),
        (b, new): ("1000.00", "800.00", "200.00", "1600.00"),
    }
    expected = {
        "2024-12": before,
        "2025-01": through_november,
        "2025-11": through_november,
        "2025-12": december,
    }
    rows = _payments(case.destination)
    for month, pay in expected.items():
        seen = [(e, p, r) for (m, e, p), r in rows if m == month]
        assert len(seen) == len(pay)
        assert {
            (e, p): (
                r["basic_salary"],
                r["extra_income"],
                r["deductions"],
                r["net_salary"],
            )
            for e, p, r in seen
        } == pay
    assert result.records == dict.fromkeys(WINDOW[:12], 5) | dict.fromkeys(
        WINDOW[12:-1], 4
    ) | {DECEMBER: 5}
    assert result.files == dict.fromkeys(WINDOW, 2)
    assert (result.standing_deductions, result.donor_jobs, result.late_employers) == (
        3,
        2,
        0,
    )


@settings(deadline=None)
@given(st.integers(0, 1000), st.integers(0, 4), st.integers(0, 15))
@example(5, 4, 9)
@example(17, 0, 0)
def test_t3_drawn_window(seed, late, sigma):
    with TemporaryDirectory() as directory:
        case = _drawn(Path(directory), seed)
        case = replace(
            case,
            seed=f"SYN-wages-{seed}",
            late_filing_rate=Fraction(late, 4),
            level_rates=replace(
                case.level_rates, employer_effect_sigma=Decimal(sigma) / 100
            ),
        )
        result = _success(case)
        jobs = _read(case.employment.destination, "employment_spell")
        covered = {
            (j["reference_month"], j["establishment_id"], j["person_id"]): j[
                "spell_start"
            ]
            for j in jobs
            if not case.policy.job_excluded[j["person_id"]]
        }
        assert len(covered) < len(jobs)
        payments = _payments(case.destination)
        employers = {e for m, e, _ in covered if m == DECEMBER}
        filed = {e for (m, e, _), _row in payments if m == DECEMBER}
        assert filed <= employers
        assert result.late_employers == len(employers - filed)
        if late == 4:
            assert result.late_employers == 3
        if late == 0:
            assert filed == employers
        expected = Counter(
            (m, e, p) for m, e, p in covered if m != DECEMBER or e in filed
        )
        assert Counter(key for key, _ in payments) == expected
        assert result.records == dict.fromkeys(WINDOW, 0) | Counter(
            m for (m, _, _), _row in payments
        )
        parts = defaultdict(set)
        for key, r in payments:
            month, employer, person = key
            if month.startswith("2024"):
                assert Decimal(r["basic_salary"]) >= case.rates.minimum
            parts[(employer, person, covered[key])].add(
                (r["extra_income"], r["deductions"])
            )
        assert all(len(amounts) == 1 for amounts in parts.values())
        assert len(parts) < len(payments)


def test_t3_one_draw_then_all_checked_months(tmp_path, monkeypatch):
    case = replace(_drawn(tmp_path), late_filing_rate=Fraction(1))
    events = []
    levels = spell_levels.spell_levels
    records = months.month_records

    def draw(*args, **kwargs):
        events.append("draw")
        return levels(*args, **kwargs)

    def month(seed, month, *args, **kwargs):
        events.append(month)
        return records(seed, month, *args, **kwargs)

    monkeypatch.setattr(spell_levels, "spell_levels", draw)
    monkeypatch.setattr(months, "month_records", month)
    result = _success(case)
    assert events == ["draw", *WINDOW]
    assert result.donor_jobs == 22
    assert result.late_employers == 3
    assert result.records[DECEMBER] == result.files[DECEMBER] == 0


@pytest.mark.parametrize(
    "part", ["overtime_incidence", "deduction_incidence", "zero_pay_rate"]
)
def test_t3_december_draws_are_not_reference_pay(tmp_path, part):
    case = _drawn(tmp_path)
    _success(replace(case, rates=replace(case.rates, **{part: Fraction(1)})))
    december = [r for (m, _, _), r in _payments(case.destination) if m == DECEMBER]
    assert len(december) == 3
    assert all(r["net_salary"] != "1550.00" for r in december)


def test_t4_complete_staff_in_the_right_month(tmp_path, monkeypatch):
    for extra in (0, 4):
        case, (a, _, c), people = _hand(
            tmp_path / str(extra), monkeypatch, boundary=True, extra=extra
        )
        # One of C's ten employees is outside coverage. Both classes still
        # use full headcounts, even with extra A jobs in an earlier month.
        jobs = _read(case.employment.destination, "employment_spell")
        november = [
            r["person_id"]
            for r in jobs
            if r["reference_month"] == "2025-11"
            and r["establishment_id"] == c
            and r["person_id"] != people[3]
        ]
        assert len(november) == 9
        policy = replace(
            case.policy,
            job_excluded=dict(case.policy.job_excluded) | {november[0]: True},
        )
        _success(replace(case, policy=policy))
        rows = _payments(case.destination)
        empty = [r["net_salary"] for (m, e, _), r in rows if e == c and m == "2025-11"]
        staffed = [
            r["net_salary"]
            for (m, e, p), r in rows
            if e == a and m == "2025-11" and p not in people
        ]
        assert empty == ["3800.00"] * 9
        assert staffed == ["3000.00"] * 7


def test_december_conformance(tmp_path):
    case = _drawn(tmp_path)
    _success(case)
    registers = tuple(
        RegisterMonth(m, frozenset(e.establishment_id for e in case.employers))
        for m in WINDOW
    )
    unread = tmp_path / "unread"
    report = check_feed(
        case.destination,
        "wages.v1",
        unread,
        unread,
        None,
        FeedDependencies(register_months=registers, release_window=WINDOW),
        case.employment.groups.keys,
    )
    assert [(e.rule_id, e.reason) for e in report.entries if e.verdict == "refuse"] == [
        ("DAT-45", "INCOMPLETE_MONTH_IN_WINDOW")
    ]


@pytest.mark.parametrize(
    ("fault", "code"),
    [
        ("remove", "WAGE_SEALED_RECORD"),
        ("double", "WAGE_SEALED_RECORD"),
        ("net", "WAGE_SEALED_NET"),
        ("orphan", "WAGE_SEALED_RECORD"),
        ("file", "WAGE_SEALED_FILE"),
        ("alias", "WAGE_SEALED_FILE"),
        ("tail", "WAGE_SEALED_EXTRA"),
        ("complete", "WAGE_SEALED_COVERAGE"),
        ("counts", "WAGE_SEALED_COUNTS"),
        ("digest", "sealed_digest"),
        ("unreadable", "WAGE_MONTH_INPUT"),
    ],
)
def test_t5_read_back_the_seal(tmp_path, monkeypatch, fault, code):
    case = _drawn(tmp_path)
    write = feed.write_wage_feed

    def alter(*args, **kwargs):
        result = write(*args, **kwargs)
        assert result.report.verdict == "pass"
        folder = args[5]
        assert not case.destination.exists()
        table = "salary_file" if fault == "file" else "salary_record"
        rows = _read(folder, table)
        if fault == "remove":
            rows.pop(0)
        elif fault == "double":
            rows.insert(1, rows[0])
        elif fault == "net":
            assert rows[-1]["net_salary"] == "1550.00"
            rows[-1]["net_salary"] = "1550.01"
        elif fault == "orphan":
            rows[0]["person_id"] = IdentifierSequence("SYN-stray", "P").next()
        elif fault == "file":
            rows[0]["salary_month"] = "2025-01"
        elif fault == "alias":
            # Reusing a file id makes each record join to two employer-months.
            headers = _read(folder, "salary_file")
            old = headers[1]["file_id"]
            headers[1]["file_id"] = headers[0]["file_id"]
            for r in rows:
                if r["file_id"] == old:
                    r["file_id"] = headers[0]["file_id"]
            _rewrite(folder, "salary_file", headers)
            _rewrite(folder, "salary_record", rows)
            feed_sha256(folder, "wages.v1")
        elif fault == "tail":
            rows.append(rows[-1])
        elif fault == "complete":
            path = folder / "coverage.json"
            coverage = json.loads(path.read_bytes())
            coverage["months"][-1]["status"] = "complete"
            path.write_text(json.dumps(coverage), encoding="utf-8")
        elif fault == "counts":
            return replace(result, late_employers=1)
        elif fault == "digest":
            (folder / "feed_manifest.json").write_text("{}", encoding="utf-8")
        elif fault == "unreadable":
            (folder / "coverage.json").write_bytes(b"SYN-private")
        if fault in {"remove", "double", "net", "orphan", "file", "tail"}:
            _rewrite(folder, table, rows)
            feed_sha256(folder, "wages.v1")
        return result

    monkeypatch.setattr(feed, "write_wage_feed", alter)
    _refuses(case, code)


def test_t5_writer_conformance_refusal(tmp_path, monkeypatch):
    case = _drawn(tmp_path)
    check = feed.check_feed

    def wrong_month(bundle, contract, *args, **kwargs):
        dependencies = replace(args[-2], release_window=WINDOW)
        return check(bundle, contract, *args[:-2], dependencies, args[-1], **kwargs)

    monkeypatch.setattr(feed, "check_feed", wrong_month)
    assert produce_wage_months(case) == ConformanceFailure("DAT-45")
    assert not case.destination.exists()
    assert not case.scratch.exists()


def test_t6_other_digest_before_work(tmp_path, monkeypatch):
    case = _drawn(tmp_path)
    seen = []
    original = spell_levels.spell_levels

    def observe(*args, **kwargs):
        seen.append(True)
        return original(*args, **kwargs)

    monkeypatch.setattr(spell_levels, "spell_levels", observe)
    sealed = replace(case.sealed, feed_sha256="a" * 64)
    _refuses(replace(case, sealed=sealed), "WAGE_EMPLOYMENT_DIGEST")
    assert seen == []


@pytest.mark.parametrize(
    ("fault", "code"),
    [
        ("missing", "WAGE_HOUSING_MISSING"),
        ("foreign", "WAGE_HOUSING_FOREIGN"),
        ("word", "WAGE_HOUSING_CLASS"),
    ],
)
def test_t6_housing(tmp_path, fault, code):
    case = _drawn(tmp_path)
    housing = dict(case.housing)
    # Even the earlier-only excluded worker needs a declared class.
    person = next(p for p, excluded in case.policy.job_excluded.items() if excluded)
    if fault == "missing":
        del housing[person]
    elif fault == "foreign":
        housing["SYN-stray"] = "unknown"
    else:
        housing[person] = "SYN-unknown"
    _refuses(replace(case, housing=housing), code)


def test_t6_no_donor(tmp_path, monkeypatch):
    case, (_, _, c), (*_, leave) = _hand(tmp_path, monkeypatch)
    folder = case.employment.destination
    jobs = _read(folder, "employment_spell")
    for row in jobs:
        if row["person_id"] == leave:
            assert row["establishment_id"] == c
            row["occupation_text"] = employment.TITLES["3"]
    _rewrite(folder, "employment_spell", jobs)
    sealed = replace(case.sealed, feed_sha256=feed_sha256(folder, "employment.v1"))
    _refuses(replace(case, sealed=sealed), "WAGE_LEVEL_UNAVAILABLE")


def test_t6_another_employer_map(tmp_path, monkeypatch):
    case, _, _ = _hand(tmp_path, monkeypatch)
    employers = (*case.employers[:2], replace(case.employers[2], activity="SYN-alone"))
    _refuses(replace(case, employers=employers), "PAY_INPUT_HASH")


def test_t6_another_stock(tmp_path):
    case = _drawn(tmp_path)
    other = _drawn(tmp_path / "other", seed=1)
    _refuses(replace(case, reference=other.reference), "PAY_INPUT_HASH")


def test_t6_reference_keys(tmp_path):
    case = _drawn(tmp_path)
    ref = case.reference
    _refuses(
        replace(
            case, reference=replace(ref, reference=ref.reference + ref.reference[:1])
        ),
        "WAGE_REFERENCE_KEYS",
    )


def test_t6_reference_coverage(tmp_path):
    case = _drawn(tmp_path)
    person = case.reference.reference[0]["person_id"]
    policy = replace(
        case.policy, job_excluded=dict(case.policy.job_excluded) | {person: True}
    )
    _refuses(replace(case, policy=policy), "PAY_COVERAGE")


def test_t6_existing_destination(tmp_path):
    case = _drawn(tmp_path)
    case.destination.mkdir()
    _refuses(case, "destination_exists")
    assert list(case.destination.iterdir()) == []


def test_t6_ambiguous_title(tmp_path):
    case = _drawn(tmp_path)
    titles = dict(case.employment.titles)
    titles["1"] = titles["2"]
    _refuses(
        replace(case, employment=replace(case.employment, titles=titles)),
        "WAGE_OCCUPATION_MISSING",
    )


@pytest.mark.parametrize(
    ("fault", "code"),
    [
        ("start", "WAGE_EMPLOYMENT_SPELL"),
        ("end", "WAGE_EMPLOYMENT_SPELL"),
        ("changed", "WAGE_EMPLOYMENT_SPELL"),
        ("gap", "WAGE_EMPLOYMENT_SPELL"),
        ("unfinished", "WAGE_EMPLOYMENT_SPELL"),
        ("repeat", "WAGE_MONTH_REPEATED"),
        ("december", "WAGE_DECEMBER_STOCK"),
        ("december-end", "WAGE_DECEMBER_STOCK"),
    ],
)
def test_t6_disagreeing_jobs(tmp_path, monkeypatch, fault, code):
    case, _, (one, *_) = _hand(tmp_path, monkeypatch)
    folder = case.employment.destination
    rows = _read(folder, "employment_spell")
    row = next(
        r for r in rows if r["person_id"] == one and r["reference_month"] == "2024-02"
    )
    if fault == "start":
        row["spell_start"] = "2024-01-02"
    elif fault == "end":
        row["spell_end"] = "2024-03-15"
    elif fault == "changed":
        row["occupation_text"] = employment.TITLES["2"]
    elif fault == "gap":
        rows.remove(row)
    elif fault == "unfinished":
        last = next(r for r in rows if r["spell_end"] == "2024-12-31")
        rows.remove(last)
    elif fault == "repeat":
        rows.insert(rows.index(row), row)
    elif fault == "december-end":
        # The job stays in the stock with its group; only an end date is added.
        last = next(
            r
            for r in rows
            if r["person_id"] == one and r["reference_month"] == WINDOW[-1]
        )
        assert last["spell_end"] == ""
        last["spell_end"] = "2025-12-31"
    else:
        for r in rows:
            if r["person_id"] == one:
                r["occupation_text"] = employment.TITLES["2"]
    _rewrite(folder, "employment_spell", rows)
    sealed = replace(
        case.sealed,
        feed_sha256=feed_sha256(folder, "employment.v1"),
        counts=Counter(r["reference_month"] for r in rows),
    )
    _refuses(replace(case, sealed=sealed), code)


def test_t6_month_counts(tmp_path):
    case = _drawn(tmp_path)
    _refuses(
        replace(case, sealed=replace(case.sealed, counts={})), "WAGE_EMPLOYMENT_MONTHS"
    )


def test_t6_missing_confirmation(tmp_path, monkeypatch):
    case, _, _ = _hand(tmp_path, monkeypatch, drawn=True)
    source = case.employment
    changed = replace(source, prepared=replace(source.prepared, declaration=None))
    _refuses(replace(case, employment=changed), "GENDER_DECLARATION_REQUIRED")


def test_t7_bytes_and_every_swap(tmp_path, monkeypatch):
    case, _, _ = _hand(tmp_path, monkeypatch, drawn=True)
    case = replace(
        case,
        rates=invented_wage_rates(
            overtime_incidence=Fraction(1, 3),
            deduction_incidence=Fraction(1, 4),
            zero_pay_rate=Fraction(1, 8),
        ),
        level_rates=replace(case.level_rates, employer_effect_sigma=Decimal("0.1")),
    )
    source, ref = case.employment, case.reference
    stock = source.december
    result = _success(case)
    expected = employment._bytes(case.destination)

    def compare(name, **changes):
        other = replace(case, destination=tmp_path / name, **changes)
        assert _success(other) == result
        assert employment._bytes(other.destination) == expected

    compare("repeat")
    compare(
        "reverse",
        employment=replace(
            source,
            december=replace(stock, stock=stock.stock[::-1]),
            registers=replace(source.registers, rows=source.registers.rows[::-1]),
            titles=dict(reversed(source.titles.items())),
        ),
        employers=case.employers[::-1],
        reference=replace(
            ref, reference=ref.reference[::-1], coverage=ref.coverage[::-1]
        ),
        housing=dict(reversed(case.housing.items())),
    )
    for field in ("gender", "nationality_group"):
        assert len({r[field] for r in stock.stock}) > 1
        for i, left in enumerate(stock.stock):
            for j, right in enumerate(stock.stock[:i]):
                rows = list(stock.stock)
                rows[i] = dict(left, **{field: right[field]})
                rows[j] = dict(right, **{field: left[field]})
                compare(
                    f"{field}-{i}-{j}",
                    employment=replace(
                        source, december=replace(stock, stock=tuple(rows))
                    ),
                )
    other = tmp_path / "other"
    different = _success(replace(case, destination=other, seed="SYN-other-pay"))
    assert different.feed_sha256 != result.feed_sha256
    assert [row["net_salary"] for _, row in _payments(other)] != [
        row["net_salary"] for _, row in _payments(case.destination)
    ]


def test_t2_finished_reference(tmp_path, monkeypatch):
    from custodian.tests import test_worldgen_wages_guards as reference_fixture

    from eii_custodian.worldgen.employment.stock import read_december_stock

    args = stock_inputs(tmp_path / "sample")
    registers = employment._full_window(tmp_path / "earlier")
    # Give the existing reference fixture a register open throughout the window.
    monkeypatch.setattr(
        reference_fixture, "stock_inputs", lambda _: (registers, *args[1:])
    )
    kwargs = reference_fixture.fixture(tmp_path)
    reference.build_reference(**kwargs)
    folder = kwargs.pop("destination")
    kwargs.pop("seed")
    pay = reference.read_reference(folder, **kwargs)
    stock = read_december_stock(
        kwargs["stock_folder"],
        kwargs["register_keys"],
        input_record=kwargs["input_record"],
    )
    source = MonthInputs(
        registers=registers,
        december=stock,
        rates=employment.RATES,
        groups=args[4],
        prepared=ABSENT_GENDER,
        titles={"1": "SYN Weaver"},
        seed="SYN-stock",
        scratch=tmp_path / "building",
        destination=tmp_path / "jobs",
        work_parent=work_place(tmp_path),
    )
    housing = {r["person_id"]: "unknown" for r in stock.stock}
    pairs = {
        r["person_id"]: (r["reference_net_qar"], r["reference_basic_qar"])
        for r in pay.reference
    }
    case = _inputs(source, kwargs["employers"], pairs, housing)
    before = employment._bytes(folder)
    _success(replace(case, reference=pay, policy=kwargs["policy"]))
    assert employment._bytes(folder) == before
    assert {
        p: r["net_salary"]
        for (m, _, p), r in _payments(case.destination)
        if m == DECEMBER
    } == {p: amounts[0] for p, amounts in pairs.items()}


def test_t6_wages_cannot_write_into_employment(tmp_path):
    case = _drawn(tmp_path)
    _refuses(
        replace(case, destination=case.employment.destination / "wages"),
        "WAGE_DESTINATION",
    )


def test_t6_changed_after_digest(tmp_path, monkeypatch):
    case = _drawn(tmp_path)
    write = feed.write_wage_feed

    def alter(*args, **kwargs):
        result = write(*args, **kwargs)
        path = case.employment.destination / "employment_spell.csv"
        path.write_bytes(path.read_bytes() + b"\n")
        return result

    monkeypatch.setattr(feed, "write_wage_feed", alter)
    _refuses(case, "sealed_digest")


def test_t2_only_ended_jobs_request_donors(tmp_path, monkeypatch):
    case, (_, _, c), (_, _, _, move, _, leave) = _hand(tmp_path, monkeypatch)
    lookups = []
    choose = spell_levels._index

    def observe(seed, person, company, start, size):
        lookups.append((person, company))
        return choose(seed, person, company, start, size)

    # A December job could accidentally draw its own pair. Check the requests
    # themselves, including both jobs of the mover, even in that case.
    monkeypatch.setattr(spell_levels, "_index", observe)
    result = _success(case)
    assert len(lookups) == result.donor_jobs == 2
    assert set(lookups) == {(move, c), (leave, c)}


def test_t8_the_pay_that_the_homes_read_by_hand(tmp_path, monkeypatch):
    case, _companies, (one, two, three, move, new, leave) = _hand(tmp_path, monkeypatch)
    # No home is known yet, so no housing class is handed in.
    pay = home_pay(replace(case, housing={}))
    assert dict(pay) == {
        one: 3000,
        two: 4200,
        three: 4400,
        # The December job, not the job at 3000 before it.
        move: 3800,
        new: 1600,
        # Left in December 2024: the level of 2025, without the step of the year.
        leave: 3000,
    }
    assert not case.scratch.exists() and not case.destination.exists()


def test_t8_a_person_who_is_not_covered_has_no_pay(tmp_path):
    case = _drawn(tmp_path)
    (outside,) = (p for p, excluded in case.policy.job_excluded.items() if excluded)
    pay = home_pay(case)
    assert set(pay) == set(case.housing) - {outside}
    assert {type(amount) for amount in pay.values()} == {Fraction}


def test_t8_a_last_job_outside_the_cover_is_not_replaced_by_an_older_one(
    tmp_path, monkeypatch
):
    case, (_a, b, _c), (*_others, move, new, _leave) = _hand(tmp_path, monkeypatch)
    stock = case.employment.december.stock
    # A list of the covered jobs without the December job of the mover.
    covered = months._covered_keys

    def without_the_last(jobs, employers, policy):
        return covered(jobs, employers, policy) - {(move, b)}

    monkeypatch.setattr(months, "_covered_keys", without_the_last)
    pay = home_pay(case)
    assert move not in pay and new in pay and len(stock) == 5


@pytest.mark.parametrize("order", [(0, 1), (1, 0)])
def test_t8_the_later_of_two_jobs_of_one_month_gives_the_pay(
    tmp_path, monkeypatch, order
):
    """Two covered jobs that start on two days of one month, written by hand."""
    case = _drawn(tmp_path)
    module = sys.modules[home_pay.__module__]
    pairs = (("SYN-one", "2025-03-04", 2000), ("SYN-two", "2025-03-21", 5000))
    jobs = [
        dict(person_id="SYN-p", establishment_id=company, start=start)
        for company, start, _net in (pairs[n] for n in order)
    ]
    levels = tuple(
        spell_levels.SpellLevel("SYN-p", company, start, Decimal(net), Decimal(net) / 2)
        for company, start, net in (pairs[n] for n in order)
    )
    monkeypatch.setattr(module, "_jobs", lambda _inputs, _path: (jobs, {}))
    monkeypatch.setattr(module, "_paid_levels", lambda *_given: (jobs, levels))
    assert dict(home_pay(case)) == {"SYN-p": 5000}


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ("digest", "WAGE_EMPLOYMENT_DIGEST"),
        ("employers", "PAY_INPUT_HASH"),
        ("register", "register_hash"),
        ("shape", "WAGE_MONTH_INPUT"),
    ],
)
def test_t8_the_pay_for_the_homes_keeps_the_refusals(tmp_path, change, code):
    case = _drawn(tmp_path)
    if change == "digest":
        case = replace(case, sealed=replace(case.sealed, feed_sha256="0" * 64))
    elif change == "employers":
        case = replace(case, employers=case.employers[1:])
    elif change == "register":
        source = case.employment
        registers = replace(source.registers, frame_hash="0" * 64)
        case = replace(case, employment=replace(source, registers=registers))
    else:
        case = replace(case, employers=None)
    caught: Exception = Exception("nothing refused")
    try:
        home_pay(case)
    except Exception as error:
        caught = error
    assert (type(caught), caught.args) == (WorldRefusal, (code,))
    assert caught.__cause__ is caught.__context__ is None
