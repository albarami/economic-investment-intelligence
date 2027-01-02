"""Register bounds and sealed employment on invented inputs only."""

from __future__ import annotations

import calendar
import csv
import hashlib
import json
import subprocess
import sys
from collections import Counter
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from custodian.tests.test_worldgen_stock import stock_record
from custodian.tests.work_place import work_place
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.conformance.coverage_check import GENDER_GAP
from eii_custodian.conformance.feed_hash import feed_sha256
from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.worldgen.calibration.values import (
    CalibrationTable,
    CompanyCell,
    DeclaredFormat,
    WorkerGroups,
    WorkforceCell,
)
from eii_custodian.worldgen.employment import feed, spells
from eii_custodian.worldgen.employment.gender import ABSENT_GENDER, prepare_gender
from eii_custodian.worldgen.employment.inputs import FlowRates, Parameters, WorldRefusal
from eii_custodian.worldgen.employment.month_producer import (
    ConformanceFailure,
    MonthInputs,
    MonthResult,
    produce_months,
)
from eii_custodian.worldgen.employment.stock import build_december_stock
from eii_custodian.worldgen.register.reader import RegisterCompany, RegisterInputs
from eii_custodian.worldgen.register.snapshot import identifier_mapping

SEED = "SYN-month-world"
OTHER = "SYN-second-world"
TITLES = {"1": "SYN Weaver", "2": "SYN Potter", "3": "SYN Painter"}
PERIODS = tuple(f"{y}-{m:02d}" for y in (2024, 2025) for m in range(1, 13))
RATES = FlowRates(Fraction(3, 200), Fraction(3, 200), Fraction(3, 10), "a" * 64)
GROUPS = WorkerGroups(("syn_a", "syn_b"), (Fraction(1), Fraction(0)), "b" * 64)


def _company(key, section, issued, eligible=True):
    return RegisterCompany(
        "biz_register",
        key,
        f"SYN Studio {key}",
        "SYN activity",
        section,
        None,
        eligible,
        key,
        registration_issue_date=issued,
    )


def _case(root: Path, *, seed=SEED, issue="2025-01-19", size=1) -> MonthInputs:
    rows = (
        _company("SYN-mid", "A", issue),
        _company("SYN-undated", "B", None),
        _company("SYN-excluded", "C", "2024-01-01", False),
        _company("SYN-idle", None, "2023-12-31"),
        replace(
            _company("SYN-early", "C", "2023-06-01"),
            registration_status="cancelled",
            licence_expiry_date="2024-01-31",
        ),
    )
    hashes = {
        "frame": "a" * 64,
        "activity_map": "b" * 64,
        "pin": "c" * 64,
        "manifest": "d" * 64,
        "pub_register_company": hashlib.sha256(
            str((issue, "SYN-five")).encode()
        ).hexdigest(),
    }
    registers = RegisterInputs(
        rows,
        {"no_date": 1},
        hashes,
        hashes["frame"],
        {"biz_register": (("SYN Second Spelling",), ("دار الألوان",))},
    )
    band = "s01_09" if size == 1 else "s10_49"
    table = CalibrationTable(
        tuple(
            CompanyCell(s, "national", b, 1, i)
            for i, (s, b) in enumerate(
                (("A", "s01_09"), ("B", "s01_09"), ("C", band)), 1
            )
        ),
        (
            WorkforceCell("1", "A", "s01_09", 1, Decimal(7), 1),
            WorkforceCell("2", "B", "s01_09", 1, Decimal(14), 2),
            WorkforceCell("3", "C", band, size, Decimal(21), 3),
        ),
        {"companies.csv": "1" * 64, "workforce.csv": "2" * 64},
        DeclaredFormat(1, 1, Decimal(7), "e" * 64),
        ("A", "B", "C"),
    )
    bands = Path("custodian/worldgen/register/size_bands.csv")
    lineage = {
        key: dict(
            publisher="SYN",
            dataset="SYN",
            licence="SYN",
            retrieved_at="2025-01-01",
            sha256=digest,
        )
        for key, digest in (
            ("frame", hashes["frame"]),
            ("activity_map", hashes["activity_map"]),
            ("size_map", hashlib.sha256(bands.read_bytes()).hexdigest()),
        )
    }
    december = build_december_stock(
        registers,
        table,
        Parameters(Decimal(0), "excluded", "licences", "f" * 64),
        bands,
        GROUPS,
        lineage,
        seed=seed,
        destination=root / "stock",
        input_record=stock_record(table),
    )
    return MonthInputs(
        registers=registers,
        december=december,
        rates=RATES,
        groups=GROUPS,
        prepared=ABSENT_GENDER,
        titles=TITLES,
        seed=seed,
        scratch=root / "scratch",
        destination=root / "feed",
        work_parent=work_place(root),
    )


def _rows(root):
    with (root / "employment_spell.csv").open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, strict=True))


def _bytes(root):
    return {path.name: path.read_bytes() for path in root.iterdir()}


def _success(case):
    result = produce_months(case)
    assert isinstance(result, MonthResult)
    assert repr(result) == str(result) == "MonthResult()"
    assert not case.scratch.exists()
    return result


def _refuses(case, code):
    error = None
    try:
        produce_months(case)
    except Exception as caught:
        error = caught
    assert type(error) is WorldRefusal
    assert str(error) == code
    assert repr(error) == f"WorldRefusal({code!r})"
    assert error.__cause__ is error.__context__ is None
    assert not case.destination.exists()
    assert not case.scratch.exists()


def _watch_writer(monkeypatch):
    observed = {}
    write = feed.write_employment_feed

    def watch(walk, titles, register_months, nationality_groups, *args, **kwargs):
        observed.update(
            walk=walk,
            months=tuple(register_months),
            groups=nationality_groups,
            **kwargs,
        )
        written = write(
            walk, titles, register_months, nationality_groups, *args, **kwargs
        )
        observed["report"] = written.report
        return written

    monkeypatch.setattr(feed, "write_employment_feed", watch)
    return observed


def test_t2_hand_register_and_rows(tmp_path, monkeypatch):
    case = _case(tmp_path)
    observed = _watch_writer(monkeypatch)
    result = _success(case)
    ids = identifier_mapping(case.registers, SEED)
    late, undated, excluded, idle, early = (
        ids[f"{c.source}:{c.key}"][0] for c in case.registers.rows
    )
    old = frozenset({early, idle, undated})
    both = old | {late}
    assert observed["months"] == tuple(
        RegisterMonth(month, members)
        for month, members in zip(
            PERIODS,
            (
                old,
                old,
                old,
                old,
                old,
                old,
                old,
                old,
                old,
                old,
                old,
                old,
                both,
                both,
                both,
                both,
                both,
                both,
                both,
                both,
                both,
                both,
                both,
                both,
            ),
            strict=True,
        )
    )
    assert all(excluded not in m.establishment_ids for m in observed["months"])
    assert observed["groups"] == ("syn_a", "syn_b")
    assert result.counts == dict.fromkeys(PERIODS[:12], 2) | dict.fromkeys(
        PERIODS[12:], 3
    )
    assert result.companies_without_date == 1
    assert result.companies_without_jobs == 1
    assert result.version == "va"
    assert result.feed_sha256 == feed_sha256(case.destination, "employment.v1")
    people = {job["establishment_id"]: job["person_id"] for job in case.december.stock}
    rows = _rows(case.destination)
    expected = [
        ("2024-12", undated, "SYN Potter", "2024-01-01"),
        ("2024-12", early, "SYN Painter", "2024-01-01"),
        ("2025-01", undated, "SYN Potter", "2024-01-01"),
        ("2025-01", early, "SYN Painter", "2024-01-01"),
        ("2025-01", late, "SYN Weaver", "2025-01-01"),
        ("2025-12", undated, "SYN Potter", "2024-01-01"),
        ("2025-12", early, "SYN Painter", "2024-01-01"),
        ("2025-12", late, "SYN Weaver", "2025-01-01"),
    ]
    sample = [
        r for r in rows if r["reference_month"] in {"2024-12", "2025-01", "2025-12"}
    ]
    assert len(sample) == len(expected)
    for month, company, title, start in expected:
        assert (
            dict(
                reference_month=month,
                person_id=people[company],
                establishment_id=company,
                occupation_text=title,
                occupation_code="",
                spell_start=start,
                spell_end="",
                nationality_group="syn_a",
                gender="",
                employer_sector="private",
                worksite_basis="unknown",
                origin="synthetic",
                generator_name="worldgen",
                generator_version="va",
            )
            in sample
        )


def _assert_december(case, rows):
    expected = {
        job["person_id"]: (
            job["establishment_id"],
            case.titles[job["occupation_group"]],
            job["employer_sector"],
            job["worksite_basis"],
            job["nationality_group"],
            job["gender"],
        )
        for job in case.december.stock
    }
    for row in rows:
        if row["reference_month"] == "2025-12":
            assert expected.pop(row["person_id"]) == (
                row["establishment_id"],
                row["occupation_text"],
                row["employer_sector"],
                row["worksite_basis"],
                row["nationality_group"],
                row["gender"],
            )
    assert not expected


@settings(deadline=None)
@given(st.sampled_from(PERIODS), st.integers(34, 49), st.integers(0, 999))
def test_t3_drawn_months(month, size, seed):
    with TemporaryDirectory() as folder:
        case = _case(Path(folder), seed=f"SYN-{seed}", issue=month + "-23", size=size)
        result = _success(case)
        rows = _rows(case.destination)
        identifiers = identifier_mapping(case.registers, case.seed)
        dates = {
            identifiers[f"{c.source}:{c.key}"][0]: (c.registration_issue_date or "")[:7]
            for c in case.registers.rows
            if c.eligible
        }
        assert Counter(r["reference_month"] for r in rows) == result.counts
        assert len({(r["person_id"], r["reference_month"]) for r in rows}) == len(rows)
        _assert_december(case, rows)
        actual = set()
        for row in rows:
            employer, current = row["establishment_id"], row["reference_month"]
            assert current >= dates[employer]
            actual.add(
                (
                    row["person_id"],
                    employer,
                    current,
                    row["spell_start"],
                    row["spell_end"],
                )
            )
        walk = spells.derive_spells(
            case.december,
            spells.company_months(case.registers, identifiers),
            case.rates,
            case.groups,
            seed=case.seed,
        )
        assert any(spell.last for spell in walk.spells)
        expected = set()
        for spell in walk.spells:
            for i in range(spell.first, (spell.last or 24) + 1):
                current = PERIODS[i - 1]
                end = ""
                if i == spell.last:
                    day = calendar.monthrange(*map(int, current.split("-")))[1]
                    end = f"{current}-{day:02d}"
                expected.add(
                    (
                        spell.row["person_id"],
                        spell.row["establishment_id"],
                        current,
                        PERIODS[spell.first - 1] + "-01",
                        end,
                    )
                )
        assert actual == expected


def test_t4_register_catches_what_spell_months_accept(tmp_path, monkeypatch):
    from custodian.tests.worldgen.test_month_feed import registers

    case = _case(tmp_path)
    derive = spells.derive_spells
    changed = []

    def early(*args, **kwargs):
        walk = derive(*args, **kwargs)
        (late,) = (s for s in walk.spells if s.first == 13)
        bad = replace(
            walk,
            spells=tuple(replace(s, first=12) if s is late else s for s in walk.spells),
            flows=tuple(
                replace(f, stock=3, starts=1, openings=1)
                if f.month == 12
                else replace(f, starts=0, openings=0)
                if f.month == 13
                else f
                for f in walk.flows
            ),
        )
        changed.append(bad)
        return bad

    monkeypatch.setattr(spells, "derive_spells", early)
    result = produce_months(case)
    assert result == ConformanceFailure("DAT-30")
    assert not case.destination.exists()
    assert not case.scratch.exists()
    (bad,) = changed
    other = tmp_path / "blind"
    accepted = feed.write_employment_feed(
        bad,
        case.titles,
        registers(bad),
        case.groups.keys,
        tmp_path / "blind-scratch",
        other,
        work_parent=case.work_parent,
        seed=case.seed,
    )
    assert accepted.report.verdict == "pass"
    assert len(_rows(other)) == 61


@pytest.fixture
def before_walk(tmp_path, monkeypatch):
    case = _case(tmp_path)

    def unexpected_walk(*args, **kwargs):
        raise AssertionError("invalid input reached the walk")

    monkeypatch.setattr(spells, "derive_spells", unexpected_walk)
    return case


@pytest.mark.parametrize(
    "name", ["pin", "pub_register_company", "frame", "activity_map"]
)
def test_t5_register_hash(before_walk, name):
    case = before_walk
    registers = case.registers
    changed = replace(registers, hashes={**registers.hashes, name: "e" * 64})
    _refuses(replace(case, registers=changed), "register_hash")


def test_t5_register_missing_hash(before_walk):
    case = before_walk
    hashes = dict(case.registers.hashes)
    del hashes["pub_register_company"]
    _refuses(
        replace(case, registers=replace(case.registers, hashes=hashes)), "register_hash"
    )


def test_t5_frame_identity(before_walk):
    case = before_walk
    _refuses(
        replace(case, registers=replace(case.registers, frame_hash="e" * 64)),
        "register_hash",
    )


def test_t5_other_seed(before_walk):
    _refuses(replace(before_walk, seed=OTHER), "invalid_continuation")


@pytest.mark.parametrize("kind", ["E", "L", "P"])
@pytest.mark.parametrize("field", ["seed_hash", "counter"])
def test_t5_stock_continuation(before_walk, kind, field):
    case = before_walk
    sidecar = dict(case.december.sidecar)
    states = dict(sidecar["continuation"])
    states[kind] = {**states[kind], field: 0 if field == "counter" else "a" * 64}
    sidecar["continuation"] = states
    _refuses(
        replace(case, december=replace(case.december, sidecar=sidecar)),
        "invalid_continuation",
    )


@pytest.mark.parametrize(
    "field,value,code",
    [
        ("establishment_id", "SYN-E-7MQE8B", "ineligible_employer"),
        ("registration_number", "SYN-foreign", "registration_unknown"),
        ("nationality_group", "syn_outside", "NATIONALITY_NOT_IN_LIST"),
    ],
)
def test_t5_stock_row(before_walk, field, value, code):
    case = before_walk
    *head, last = case.december.stock
    changed = replace(case.december, stock=(*head, {**last, field: value}))
    _refuses(replace(case, december=changed), code)


def test_t5_ineligible_employer(before_walk):
    case = before_walk
    first, *others = case.registers.rows
    registers = replace(case.registers, rows=(replace(first, eligible=False), *others))
    _refuses(replace(case, registers=registers), "ineligible_employer")


@pytest.mark.parametrize(
    "groups,code",
    [
        (replace(GROUPS, sha256="e" * 64), "NATIONALITY_LIST_INVALID"),
        (replace(GROUPS, keys=(), weights=()), "NATIONALITY_LIST_ABSENT"),
        (None, "NATIONALITY_LIST_ABSENT"),
        (replace(GROUPS, keys=("syn_a", "syn_a")), "nationality_key"),
    ],
)
def test_t5_worker_groups(before_walk, groups, code):
    _refuses(replace(before_walk, groups=groups), code)


def test_t5_check_receives_even_unused_groups(tmp_path, monkeypatch):
    case = _case(tmp_path)
    assert {row["nationality_group"] for row in case.december.stock} == {"syn_a"}
    observed = _watch_writer(monkeypatch)
    _success(case)
    assert observed["groups"] == ("syn_a", "syn_b")


@pytest.mark.parametrize(
    "titles,code",
    [
        ({"1": TITLES["1"], "2": TITLES["2"]}, "occupation_title_groups"),
        ({**TITLES, "4": "SYN extra"}, "occupation_title_groups"),
        ({**TITLES, "1": ""}, "occupation_title_missing"),
        ({**TITLES, "1": "  "}, "occupation_title_missing"),
        ({**TITLES, "1": None}, "occupation_title_missing"),
        ({**TITLES, "1": "SYN Studio SYN-mid"}, "occupation_title_name"),
        ({**TITLES, "1": "Manager (STUDIO   SYN-excluded)"}, "occupation_title_name"),
        ({**TITLES, "1": "SYN job at second spelling today"}, "occupation_title_name"),
        ({**TITLES, "1": "SYN مصمم دار الالوان"}, "occupation_title_name"),
    ],
    ids=[
        "missing",
        "foreign",
        "empty",
        "blank",
        "wrong-type",
        "name",
        "embedded",
        "alias",
        "arabic",
    ],
)
def test_t5_titles(before_walk, titles, code):
    _refuses(replace(before_walk, titles=titles), code)


@pytest.mark.parametrize(
    "title", ["SYN Second Spellings", "SYN Millisecond Spelling", "SYN ودار الألوان"]
)
def test_t5_title_distinct_words(tmp_path, title):
    case = _case(tmp_path)
    _success(replace(case, titles={**TITLES, "1": title}))


@pytest.mark.parametrize("folder", ["scratch", "destination"])
def test_t5_existing_paths_are_untouched(tmp_path, folder):
    case = _case(tmp_path)
    path = getattr(case, folder)
    path.mkdir()
    (path / "kept").write_bytes(b"SYN")
    with pytest.raises(WorldRefusal, match=r"^destination_exists$"):
        produce_months(case)
    assert _bytes(path) == {"kept": b"SYN"}
    assert not (case.scratch if path == case.destination else case.destination).exists()


def test_t5_overlap(tmp_path):
    case = _case(tmp_path)
    _refuses(replace(case, destination=case.scratch / "feed"), "REPRO_DESTINATION")


def test_t5_error_chain_and_cleanup(tmp_path, monkeypatch):
    case = _case(tmp_path)
    write = feed.write_employment_feed

    def interrupted(*args, **kwargs):
        write(*args, **kwargs)
        raise OSError("SYN secret path") from ValueError(TITLES["1"])

    monkeypatch.setattr(feed, "write_employment_feed", interrupted)
    _refuses(case, "month_input")


def _alter(root, fault):
    coverage_path = root / "coverage.json"
    manifest_path = root / "feed_manifest.json"
    csv_path = root / "employment_spell.csv"
    coverage = json.loads(coverage_path.read_bytes())
    manifest = json.loads(manifest_path.read_bytes())
    if fault == "months":
        coverage["months"].pop(0)
    elif fault == "gender":
        coverage["known_gaps"].remove(GENDER_GAP)
    elif fault == "coverage_period":
        coverage["reference_period"] = "2025-12"
    elif fault == "period":
        manifest["reference_period"] = "2025-12"
    elif fault == "seed":
        manifest["seed"] = OTHER
    elif fault == "coverage_version":
        coverage["generator_version"] = "vb"
    elif fault == "version":
        manifest["generator_version"] = "vb"
    elif fault == "digest":
        manifest["tables"][0]["sha256"] = "a" * 64
    elif fault == "unreadable":
        csv_path.unlink()
    else:
        rows = _rows(root)
        if fault == "counts":
            rows[0]["reference_month"] = "2024-02"
        elif fault == "short":
            rows.pop()
        elif fault == "extra":
            rows.append(rows[-1])
        elif fault == "earlier":
            rows[0]["occupation_text"] = "SYN different"
        elif fault == "december":
            assert rows[-1]["reference_month"] == "2025-12"
            rows[-1]["occupation_text"] = "SYN different"
        elif fault == "duplicate":
            rows[-1] = rows[-2]
        with csv_path.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, list(rows[0]), lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        manifest["tables"][0]["sha256"] = hashlib.sha256(
            csv_path.read_bytes()
        ).hexdigest()
    coverage_path.write_text(json.dumps(coverage))
    manifest_path.write_text(json.dumps(manifest))


@pytest.mark.parametrize(
    "fault,code",
    [
        ("months", "sealed_months"),
        ("period", "sealed_months"),
        ("coverage_period", "sealed_months"),
        ("gender", "GENDER_COVERAGE_MISMATCH"),
        ("version", "sealed_version"),
        ("coverage_version", "sealed_version"),
        ("seed", "sealed_seed"),
        ("counts", "sealed_counts"),
        ("short", "sealed_counts"),
        ("extra", "sealed_counts"),
        ("earlier", "sealed_rows"),
        ("december", "sealed_december"),
        ("duplicate", "sealed_december"),
        ("digest", "sealed_digest"),
        ("unreadable", "month_input"),
    ],
)
def test_t5_sealed_readback(tmp_path, monkeypatch, fault, code):
    case = _case(tmp_path)
    write = feed.write_employment_feed

    def tamper(walk, titles, months, groups, scratch, destination, **kwargs):
        result = write(walk, titles, months, groups, scratch, destination, **kwargs)
        assert result.report.verdict == "pass"
        _alter(destination, fault)
        return result

    monkeypatch.setattr(feed, "write_employment_feed", tamper)
    _refuses(case, code)


@pytest.mark.parametrize(
    "change,code",
    [
        ("flow", "sealed_counts"),
        ("stock", "sealed_december"),
        ("omitted", "sealed_december"),
    ],
)
def test_t5_walk_readback(tmp_path, monkeypatch, change, code):
    case = _case(tmp_path)
    derive = spells.derive_spells

    def alter(*args, **kwargs):
        walk = derive(*args, **kwargs)
        if change == "flow":
            first, *rest = walk.flows
            return replace(walk, flows=(replace(first, stock=first.stock + 1), *rest))
        first, *rest = walk.spells
        if change == "omitted":
            *previous, last = walk.flows
            return replace(
                walk,
                spells=(replace(first, last=23), *rest),
                flows=(*previous, replace(last, stock=last.stock - 1)),
            )
        changed = replace(first, row={**first.row, "nationality_group": "syn_b"})
        return replace(walk, spells=(changed, *rest))

    monkeypatch.setattr(spells, "derive_spells", alter)
    _refuses(case, code)


def test_t5_writer_never_publishes_unverified_bytes(tmp_path, monkeypatch):
    case = _case(tmp_path)
    write = feed.write_employment_feed

    def observe(*args, **kwargs):
        written = write(*args, **kwargs)
        assert not case.destination.exists()
        return written

    monkeypatch.setattr(feed, "write_employment_feed", observe)
    _success(case)


def test_t6_order_processes_and_seed(tmp_path):
    case = _case(tmp_path / "one", size=36)
    first = _success(case)
    reverse = replace(case.registers, rows=tuple(reversed(case.registers.rows)))
    second = replace(case, registers=reverse, destination=tmp_path / "two")
    assert first == _success(second)
    expected = _bytes(case.destination)
    assert _bytes(second.destination) == expected
    program = """
from pathlib import Path
import sys
from custodian.tests.worldgen.test_month_producer import _case, _success
_success(_case(Path(sys.argv[1]), size=36))
"""
    for hash_seed in ("17", "81"):
        folder = tmp_path / hash_seed
        subprocess.run(
            [sys.executable, "-P", "-c", program, str(folder)],
            env={"PYTHONHASHSEED": hash_seed, "PYTHONPATH": ".:custodian/src:core/src"},
            check=True,
        )
        assert _bytes(folder / "feed") == expected
    other = _case(tmp_path / "other", seed=OTHER, size=36)
    _refuses(replace(other, december=case.december), "invalid_continuation")
    _success(other)
    assert {row["establishment_id"] for row in _rows(other.destination)}.isdisjoint(
        row["establishment_id"] for row in _rows(case.destination)
    )


def _full_window(folder):
    from custodian.tests.test_registers import csv_bytes
    from custodian.tests.worldgen.invented_register import (
        stage_bundle,
        standin_bytes,
        write_activity_map,
    )

    from eii_custodian.worldgen.register.reader import read_registers

    biz, _ = standin_bytes()
    rows = list(csv.DictReader(biz["establishments"].decode().splitlines()))
    for row in rows:
        row["registration_issue_date"] = "2023-12-01"
    companies = csv_bytes("establishments", rows)
    bundle, pin, cells = stage_bundle(folder, biz_files={"establishments": companies})
    return read_registers(bundle, pin, cells, write_activity_map(folder))


@pytest.mark.parametrize("drawn", [False, True])
@pytest.mark.parametrize("full_window", [False, True])
def test_t7_prepared_gender(tmp_path, monkeypatch, drawn, full_window):
    from custodian.tests.test_worldgen_stock import stock_inputs
    from custodian.tests.worldgen.test_employment_gender import invented_gender

    args = stock_inputs(tmp_path)
    if full_window:
        args = (_full_window(tmp_path / "earlier"), *args[1:])
    state, declaration = invented_gender(tmp_path / "mix")
    ready = prepare_gender(state, declaration)
    stock = build_december_stock(
        *args,
        seed=SEED,
        destination=tmp_path / "stock",
        **({"gender": state, "gender_declaration": declaration} if drawn else {}),
        input_record=stock_record(
            args[1], {"gender_mix": state.table.sha256} if drawn else None
        ),
    )
    case = MonthInputs(
        registers=args[0],
        december=stock,
        rates=RATES,
        groups=args[4],
        prepared=ready if drawn else ABSENT_GENDER,
        titles=TITLES,
        seed=SEED,
        scratch=tmp_path / "scratch",
        destination=tmp_path / "feed",
        work_parent=work_place(tmp_path),
    )
    _refuses(
        replace(case, prepared=ABSENT_GENDER if drawn else ready),
        "GENDER_COVERAGE_MISMATCH",
    )
    observed = _watch_writer(monkeypatch)
    if not full_window:
        # The shared stock fixture only has employed companies in December.
        assert produce_months(case) == ConformanceFailure("DAT-05")
        assert observed["report"].entries[0].reason == "PERIOD_MONTH_MISSING"
        assert not case.destination.exists()
        assert not case.scratch.exists()
        return
    _success(case)
    assert observed["gender_status"] == stock.sidecar["gender"]["status"]
    assert observed["gender_declaration"] is case.prepared.declaration
    coverage = json.loads((case.destination / "coverage.json").read_bytes())
    assert (GENDER_GAP in coverage["known_gaps"]) is (not drawn)
    actual = _rows(case.destination)
    _assert_december(case, actual)
    by_person = {job["person_id"]: job["gender"] for job in stock.stock}
    assert all(r["gender"] == by_person[r["person_id"]] for r in actual)
    assert all(bool(g) == drawn for g in by_person.values())
