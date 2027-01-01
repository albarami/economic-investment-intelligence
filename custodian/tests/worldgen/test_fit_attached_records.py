"""F16 reads the first table and counts the December attached records. Invented."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import MISSING, fields, replace
from decimal import Decimal
from fractions import Fraction as F
from pathlib import Path
from types import MappingProxyType, SimpleNamespace

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.test_calibration_fit_guards import evaluate
from custodian.tests.test_worldgen_register import read
from custodian.tests.test_worldgen_stock import stock_record
from custodian.tests.worldgen.fit_people_support import _entries, _plan
from custodian.tests.worldgen.test_sealed_world_fidelity import history
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen import fidelity, input_record
from eii_custodian.worldgen.calibration import fit, fit_report
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
from eii_custodian.worldgen.calibration.table import load_table
from eii_custodian.worldgen.calibration.values import WorkerGroups
from eii_custodian.worldgen.employment.inputs import WorldRefusal, read_parameters
from eii_custodian.worldgen.employment.stock import StockResult, build_december_stock
from eii_custodian.worldgen.isic import load_isic
from eii_custodian.worldgen.register.reader import RegisterCompany, RegisterInputs
from eii_custodian.worldgen.wages.reference import PayResult

ROOT = repository_root(Path(__file__))
SIZE_FILE = ROOT / "custodian/worldgen/register/size_bands.csv"
ISIC = load_isic(ROOT / "custodian/worldgen/isic_rev4.toml")
DECLARED = b'{"min_companies":1,"min_employees":1,"salary_rounding_unit":"100"}'
COMPANIES = (
    b"activity,area,size_band,companies\n"
    b"A,national,s01_09,1\n"
    b"A,national,s10_49,1\n"
    b"B,national,s01_09,1\n"
)
WORKFORCE = (
    b"occupation_group,activity,size_band,employees,salary_level_qar\n"
    b"1,A,s01_09,3,1400\n"
    b"2,A,s01_09,2,2100\n"
    b"1,A,s10_49,10,1500\n"
    b"1,*,s01_09,2,1700\n"
    b"3,*,*,2,1900\n"
)
# By hand, rounding unit 100: SYN-RA 5 staff, SYN-RB 10, SYN-RC 3, SYN-RD 1.
# Medians 1400, (2000+2200)/2=2100, 1500, (1600+1800)/2=1700 and 1900.
HAND = (
    ("SYN-RA", "A", "1", "A", "s01_09", "1400", ("1300", "1400", "1700")),
    ("SYN-RA", "A", "2", "A", "s01_09", "2100", ("2000", "2200")),
    (
        "SYN-RB",
        "A",
        "1",
        "A",
        "s10_49",
        "1500",
        (
            "1200",
            "1200",
            "1200",
            "1200",
            "1500",
            "1500",
            "1800",
            "1800",
            "1800",
            "1800",
        ),
    ),
    ("SYN-RC", "B", "1", "*", "s01_09", "1700", ("1600", "1800")),
    ("SYN-RC", "B", "3", "*", "*", "1900", ("1900",)),
    ("SYN-RD", "B", "3", "*", "*", "1900", ("1900",)),
)
GRANT = SandboxGrant(frozenset({"invented"}), "invented")


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _company(key, section):
    return RegisterCompany(
        "biz_register", key, "SYN firm", "syn", section, 1, True, key
    )


def _person(pid, company, occupation):
    return MappingProxyType(
        {
            "person_id": pid,
            "registration_number": company,
            "establishment_id": "SYN-E-" + company[-2:],
            "occupation_group": occupation,
            "employer_sector": "private",
            "worksite_basis": "unknown",
            "gender": "",
            "nationality_group": "syn_a",
        }
    )


def _claim(pid, occupation, activity, band, level):
    return MappingProxyType(
        {
            "person_id": pid,
            "occupation_group": occupation,
            "activity": activity,
            "size_band": band,
            "salary_target_qar": level,
        }
    )


def _pay_row(pid, net, month="2025-12"):
    return {
        "person_id": pid,
        "establishment_id": "SYN-E-RA",
        "reference_month": month,
        "reference_net_qar": net,
        "reference_basic_qar": net,
    }


def _built(
    *,
    companies=COMPANIES,
    workforce=WORKFORCE,
    declared=DECLARED,
    rows=HAND,
    sections=None,
    reverse=False,
    stock_month="2025-12",
    pay_month="2025-12",
    declarations=None,
    compatibility=None,
    pay=True,
    sidecar_change=None,
    pay_hash_change=None,
    drop_hash=None,
):
    stock_rows, claims, pay_rows = _records(rows, pay_month)
    registers = _registers(rows, sections)
    record = _record(companies, workforce, declared)
    if drop_hash in OLD_NAMES:
        role = RECORD_ROLES[OLD_NAMES.index(drop_hash)]
        record = _record(companies, workforce, declared, sums={role: None})
    sidecar = _sidecar(record, registers, stock_month)
    tables = sidecar["tables"]
    if sidecar_change:
        sidecar = sidecar_change(sidecar)
    if drop_hash:
        sidecar["input_hashes"] = dict(sidecar["input_hashes"])
        sidecar["input_hashes"].pop(drop_hash, None)
        sidecar["tables"] = dict(sidecar["tables"])
        sidecar["tables"].pop(drop_hash, None)
    stock = StockResult(tuple(stock_rows), tuple(claims), sidecar)
    pay_hashes = {
        "stock": tables["december_stock.csv"],
        "targets": tables["december_salary_targets.csv"],
    }
    if pay_hash_change:
        pay_hashes = pay_hash_change(pay_hashes)
    pay_result = (
        PayResult((), tuple(pay_rows), {"input_hashes": pay_hashes}) if pay else None
    )
    evidence = fit.AttachedEvidence(
        companies,
        workforce,
        declared,
        stock,
        registers,
        pay_result,
        _entries("F16") if declarations is None else declarations,
        record,
        fit.Compatibility() if compatibility is None else compatibility,
    )
    return _reverse_evidence(evidence) if reverse else evidence


def _records(rows, pay_month):
    stock_rows = []
    claims = []
    pay_rows = []
    n = 0
    for company, _section, occupation, activity, band, level, nets in rows:
        for net in nets:
            n += 1
            pid = f"p{n}"
            stock_rows.append(_person(pid, company, occupation))
            claims.append(_claim(pid, occupation, activity, band, level))
            pay_rows.append(_pay_row(pid, net, pay_month))
    return tuple(stock_rows), tuple(claims), tuple(pay_rows)


def _registers(rows, sections):
    sections = sections or {}
    keys = []
    seen = set()
    for company, section, *_rest in rows:
        if company not in seen:
            seen.add(company)
            keys.append((company, sections.get(company, section)))
    registers = RegisterInputs(
        tuple(_company(key, section) for key, section in keys),
        {},
        {
            "manifest": "1" * 64,
            "pin": "2" * 64,
            "pub_register_company": "3" * 64,
            "activity_map": "4" * 64,
            "frame": "5" * 64,
        },
        "5" * 64,
        {},
    )
    return registers


def _sidecar(record, registers, stock_month):
    hashes = {
        "size_mapping": _sha(SIZE_FILE.read_bytes()),
        "pin": registers.hashes["pin"],
        "pub_register_company": registers.hashes["pub_register_company"],
        "activity_map": registers.hashes["activity_map"],
        "frame": registers.hashes["frame"],
        "manifest": "9" * 64,
    }
    tables = {"december_stock.csv": "a" * 64, "december_salary_targets.csv": "b" * 64}
    sidecar = {
        "month": stock_month,
        "input_hashes": hashes,
        "tables": tables,
        "input_record": {"build_identity_sha256": record.build_identity_sha256},
    }
    return sidecar


def _reverse_evidence(evidence):
    stock, registers, pay_result = evidence.stock, evidence.registers, evidence.pay
    if pay_result is not None:
        pay_result = replace(pay_result, reference=pay_result.reference[::-1])
    companies_lines = evidence.companies.splitlines()
    workforce_lines = evidence.workforce.splitlines()
    companies = b"\n".join([companies_lines[0], *companies_lines[:0:-1]]) + b"\n"
    workforce = b"\n".join([workforce_lines[0], *workforce_lines[:0:-1]]) + b"\n"
    record = _record(companies, workforce, evidence.declared)
    return replace(
        evidence,
        companies=companies,
        workforce=workforce,
        stock=StockResult(
            stock.stock[::-1],
            stock.targets[::-1],
            {
                **stock.sidecar,
                "input_record": {"build_identity_sha256": record.build_identity_sha256},
            },
        ),
        input_record=record,
        registers=replace(registers, rows=registers.rows[::-1]),
        pay=pay_result,
    )


def _found(summary):
    found = {row.check_id: row.passed for row in summary.checks}
    found |= {
        row.check_id: row.gap_reason for row in summary.gaps if row.check_id == "F16"
    }
    return found.get("F16")


def _verdict(evidence):
    return _found(evaluate(_plan(), fit.FitInputs(attached=evidence)))


def test_t1_the_hand_example_passes_and_reversed_lists_change_nothing():
    assert _verdict(_built()) is True
    assert _verdict(_built(reverse=True)) is True
    loaded = load_table(COMPANIES, WORKFORCE, DECLARED, ISIC)
    assert loaded.workforce[0].employees == 3
    assert loaded.workforce[0].salary_level_qar == Decimal(1400)


def test_t2_a_person_in_another_company_changes_the_band():
    evidence = _built()
    stock = []
    moved = False
    for row in evidence.stock.stock:
        if not moved and row["registration_number"] == "SYN-RB":
            stock.append(replace_map(row, registration_number="SYN-RA"))
            moved = True
        else:
            stock.append(row)
    evidence = replace(
        evidence,
        stock=StockResult(tuple(stock), evidence.stock.targets, evidence.stock.sidecar),
    )
    # SYN-RA then has 6 staff and SYN-RB 9: both sit in s01_09, so the R3 claims fail.
    assert moved is True
    assert _verdict(evidence) is False
    # Five SYN-RB persons in SYN-RA keep every row count and change both bands.
    evidence = _built()
    stock = []
    moved_n = 0
    for row in evidence.stock.stock:
        if moved_n < 5 and row["registration_number"] == "SYN-RB":
            stock.append(replace_map(row, registration_number="SYN-RA"))
            moved_n += 1
        else:
            stock.append(row)
    evidence = replace(
        evidence,
        stock=StockResult(tuple(stock), evidence.stock.targets, evidence.stock.sidecar),
    )
    assert moved_n == 5
    assert _verdict(evidence) is False


def replace_map(row, **change):
    data = dict(row)
    data.update(change)
    return MappingProxyType(data)


def test_t3_a_pooled_claim_holds_only_without_a_row_of_its_own():
    assert _verdict(_built(sections={"SYN-RC": "A"})) is False
    assert _verdict(_built(sections={"SYN-RC": "C"})) is True
    assert _verdict(_built(sections={"SYN-RC": None})) is False
    # A row of its own holds only in its own section: SYN-RB names A and is B here.
    assert _verdict(_built(sections={"SYN-RB": "B"})) is False


def test_t3_a_row_without_staff_a_foreign_row_and_the_other_register_fail():
    # A row of the table that nobody fills counts as nought against its one.
    nobody = WORKFORCE + b"4,A,s01_09,1,1500\n"
    assert _verdict(_built(workforce=nobody)) is False
    # One more person in a company with room, whose claim is no row of the table.
    foreign = (*HAND, ("SYN-RD", "B", "3", "*", "*", "1800", ("1800",)))
    assert _verdict(_built(rows=foreign)) is False
    # Staff belong to companies of biz_register alone.
    evidence = _built()
    companies = tuple(
        replace(row, source="fc_register") if row.key == "SYN-RD" else row
        for row in evidence.registers.rows
    )
    registers = replace(evidence.registers, rows=companies)
    assert _verdict(replace(evidence, registers=registers)) is False


def test_t4_occupation_comes_from_the_stock_not_the_claim():
    evidence = _built()
    stock = list(evidence.stock.stock)
    first = next(i for i, row in enumerate(stock) if row["occupation_group"] == "1")
    second = next(i for i, row in enumerate(stock) if row["occupation_group"] == "2")
    stock[first] = replace_map(stock[first], occupation_group="2")
    stock[second] = replace_map(stock[second], occupation_group="1")
    evidence = replace(
        evidence,
        stock=StockResult(tuple(stock), evidence.stock.targets, evidence.stock.sidecar),
    )
    assert _verdict(evidence) is False


def test_t5_the_number_of_persons_fails_alone():
    rows = list(HAND)
    rows[-1] = (*rows[-1][:6], ())
    rows = [row for row in rows if row[6]]
    left = _built(rows=tuple(rows))
    assert _verdict(left) is False
    extra = list(HAND)
    extra[0] = (*extra[0][:6], extra[0][6] + ("1300",))
    more = _built(rows=tuple(extra))
    assert _verdict(more) is False


def test_t6_the_level_of_the_table_fails_alone():
    workforce = WORKFORCE.replace(b"1,A,s01_09,3,1400", b"1,A,s01_09,3,1500")
    rows = list(HAND)
    rows[0] = (*rows[0][:5], "1500", rows[0][6])
    assert _verdict(_built(workforce=workforce, rows=tuple(rows))) is False


@pytest.mark.parametrize(
    "kind",
    [
        "table",
        "declaration",
        "register",
        "size",
        "stock",
        "targets",
        "missing",
    ],
)
def test_t7_a_digest_that_differs_or_is_missing_refuses(kind):
    if kind == "table":
        companies = COMPANIES.replace(b"A,national,s01_09,1", b"A,national,s01_09,2")
        evidence = _built()
        evidence = replace(evidence, companies=companies)
    elif kind == "declaration":
        declared = (
            b'{"min_companies":1,"min_employees":1,"salary_rounding_unit":"100"}\n'
        )
        evidence = replace(_built(), declared=declared)
    elif kind == "register":
        evidence = _built()
        hashes = dict(evidence.registers.hashes)
        hashes["pin"] = "f" * 64
        evidence = replace(
            evidence, registers=replace(evidence.registers, hashes=hashes)
        )
    elif kind == "size":

        def change(sidecar):
            hashes = dict(sidecar["input_hashes"])
            hashes["size_mapping"] = "e" * 64
            return {**sidecar, "input_hashes": hashes}

        evidence = _built(sidecar_change=change)
    elif kind == "stock":
        evidence = _built(pay_hash_change=lambda h: {**h, "stock": "c" * 64})
    elif kind == "targets":
        evidence = _built(pay_hash_change=lambda h: {**h, "targets": "d" * 64})
    else:
        evidence = _built(drop_hash="declared_format")
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$") as error:
        _verdict(evidence)
    assert str(error.value) == "FIT_INPUT"
    assert "1400" not in str(error.value)


def test_t8_gaps_wrong_type_and_person_mismatches():
    (entry,) = _entries("F16")
    assert _found(evaluate(_plan(), fit.FitInputs())) == entry.gap
    assert _verdict(_built(declarations=())) == entry.gap
    assert _verdict(_built(pay=False)) == "MISSING_INPUT"
    assert (
        _verdict(_built(compatibility=fit.Compatibility(period=False)))
        == "MISMATCHED_PERIOD"
    )
    assert _verdict(_built(stock_month="2025-11")) == "MISMATCHED_PERIOD"
    assert _verdict(_built(pay_month="2025-11")) == "MISMATCHED_PERIOD"
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        _verdict(
            SimpleNamespace(
                **{f.name: getattr(_built(), f.name) for f in fields(_built())}
            )
        )
    evidence = _built()
    doubled = StockResult(
        evidence.stock.stock + evidence.stock.stock[:1],
        evidence.stock.targets,
        evidence.stock.sidecar,
    )
    assert _verdict(replace(evidence, stock=doubled)) is False
    other = list(evidence.pay.reference)
    other[0] = {**other[0], "person_id": "p-other"}
    assert (
        _verdict(
            replace(evidence, pay=PayResult((), tuple(other), evidence.pay.metadata))
        )
        is False
    )


@pytest.mark.parametrize("target", [1, 2], ids=["equal", "unequal"])
def test_t9_a_handed_target_for_f16_stays_a_gap(target):
    (entry,) = _entries("F16")
    handed = fit.FixedEvidence("F16", (F(1),), (F(target),), declaration=entry)
    summary = evaluate(_plan(), fit.FitInputs(fixed=(handed,)))
    assert all(row.check_id != "F16" for row in summary.checks)
    assert _found(summary) == entry.gap


def test_t9_a_handed_target_beside_attached_refuses():
    (entry,) = _entries("F16")
    handed = fit.FixedEvidence("F16", (F(1),), (F(1),), declaration=entry)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        evaluate(_plan(), fit.FitInputs(fixed=(handed,), attached=_built()))


def test_t10_the_real_build_passes_and_exchanged_pooled_pay_fails(tmp_path):
    companies = (
        b"activity,area,size_band,companies\nA,national,s01_09,2\nB,national,s01_09,2\n"
    )
    workforce = (
        b"occupation_group,activity,size_band,employees,salary_level_qar\n"
        b"1,A,s01_09,3,1400\n"
        b"2,A,s01_09,3,2100\n"
        b"3,B,s01_09,3,2800\n"
        b"1,*,s01_09,2,2100\n"
        b"1,*,s01_09,2,2800\n"
    )
    declared = DECLARED
    table = load_table(companies, workforce, declared, ISIC)
    registers = read(tmp_path)
    mapping = tmp_path / "bands.csv"
    mapping.write_bytes(SIZE_FILE.read_bytes())
    parameters = replace(
        read_parameters(ROOT / "custodian/worldgen/calibration_manifest.yaml"),
        dormant_share=Decimal(0),
    )
    keys = tuple("syn_" + key for key in "abcdefgh")
    groups = WorkerGroups(keys, tuple(F(1, 8) for _ in keys), "d" * 64)
    public = {
        "publisher": "SYN publisher",
        "dataset": "SYN fixture",
        "licence": "SYN permission",
        "retrieved_at": "2025-01-01",
        "sha256": "a" * 64,
    }
    lineage = {
        "frame": {**public, "sha256": registers.frame_hash},
        "activity_map": {**public, "sha256": registers.hashes["activity_map"]},
        "size_map": {
            **public,
            "sha256": hashlib.sha256(mapping.read_bytes()).hexdigest(),
        },
    }
    result = build_december_stock(
        registers,
        table,
        parameters,
        mapping,
        groups,
        lineage,
        seed="SYN-seed",
        destination=tmp_path / "out",
        input_record=stock_record(table),
    )
    pay_rows = tuple(
        {
            "person_id": row["person_id"],
            "establishment_id": next(
                s["establishment_id"]
                for s in result.stock
                if s["person_id"] == row["person_id"]
            ),
            "reference_month": "2025-12",
            "reference_net_qar": row["salary_target_qar"],
            "reference_basic_qar": row["salary_target_qar"],
        }
        for row in result.targets
    )
    pay = PayResult(
        (),
        pay_rows,
        {
            "input_hashes": {
                "stock": result.sidecar["tables"]["december_stock.csv"],
                "targets": result.sidecar["tables"]["december_salary_targets.csv"],
            }
        },
    )
    evidence = fit.AttachedEvidence(
        companies,
        workforce,
        declared,
        result,
        registers,
        pay,
        _entries("F16"),
        stock_record(table),
    )
    assert _verdict(evidence) is True
    pooled = [row for row in result.targets if row["activity"] == "*"]
    levels = {row["salary_target_qar"] for row in pooled}
    assert levels == {"2100", "2800"}
    first = next(row for row in pooled if row["salary_target_qar"] == "2100")
    second = next(row for row in pooled if row["salary_target_qar"] == "2800")
    swapped = []
    for row in pay_rows:
        if row["person_id"] == first["person_id"]:
            swapped.append({**row, "reference_net_qar": "2800"})
        elif row["person_id"] == second["person_id"]:
            swapped.append({**row, "reference_net_qar": "2100"})
        else:
            swapped.append(row)
    failed = replace(evidence, pay=PayResult((), tuple(swapped), pay.metadata))
    assert _verdict(failed) is False


def test_t11_a_wrong_world_stops_without_showing_a_number(tmp_path):
    root = tmp_path / "repo"
    _, head = history(root)
    frozen = fidelity.prepare_fidelity(root, head, ())
    workforce = WORKFORCE.replace(b"1,A,s01_09,3,1400", b"1,A,s01_09,3,1500")
    rows = list(HAND)
    rows[0] = (*rows[0][:5], "1500", rows[0][6])
    evidence = _built(workforce=workforce, rows=tuple(rows))
    output = tmp_path / "fit.json"
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_EXACT_MISMATCH$") as error:
        fidelity.evaluate_fidelity(
            root,
            frozen,
            lambda _undeclared: fit.FitInputs(attached=evidence),
            output,
            grant=GRANT,
            needed_mounts=GRANT.mounts,
            needed_role=GRANT.role,
        )
    assert str(error.value) == "FIT_EXACT_MISMATCH"
    report = output.read_text()
    proof = output.with_suffix(".proof.txt").read_text()
    body = output.with_suffix(".fidelity.json").read_text()
    leaked = ("1400", "1500", "2100", "SYN-RA", "s01_09")
    for text in (report, proof, body, str(error.value), repr(evidence)):
        assert all(token not in text for token in leaked)
    assert repr(evidence) == object.__repr__(evidence)
    document = json.loads(report)
    assert {
        "check_id": "F16",
        "tolerance_ref": "document05.section9.F16",
        "passed": False,
    } in document["checks"]
    assert fit_report.report_document(
        evaluate(_plan(), fit.FitInputs(attached=_built()))
    )


def test_the_printed_form_of_the_evidence_shows_nothing():
    evidence = _built()
    assert repr(evidence) == object.__repr__(evidence)
    names = {field.name for field in fields(evidence)}
    assert names == {
        "companies",
        "workforce",
        "declared",
        "stock",
        "registers",
        "pay",
        "declarations",
        "input_record",
        "compatibility",
    }


def _input_refuses(evidence):
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$") as error:
        _verdict(evidence)
    _closed_input(error.value)


def _record_refuses(evidence):
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$") as error:
        fit.attached_outcomes(evidence)
    _closed_input(error.value)
    _input_refuses(evidence)


def _closed_input(error):
    assert str(error) == "FIT_INPUT"
    shown = str(error)
    cause = error.__cause__
    context = error.__context__
    if cause is not None:
        shown += str(cause)
    elif context is not None and not error.__suppress_context__:
        shown += str(context)
    assert re.search(r"[a-fA-F0-9]{64}", shown) is None
    assert all(role not in shown for role in ("companies", "workforce", "declaration"))
    assert error.__cause__ is None


@pytest.mark.parametrize(
    "occupation,band,level", [("1", "s01_09", "1700"), ("3", "*", "1900")]
)
@pytest.mark.parametrize("spelling", [".0", "leading_zero", ".00"])
@pytest.mark.parametrize("before", [True, False])
@pytest.mark.parametrize("employees", [3, 2])
def test_t13_equal_numeric_rows_refuse(
    occupation, band, level, spelling, before, employees
):
    written = "0" + level if spelling == "leading_zero" else level + spelling
    original = f"{occupation},*,{band},2,{level}\n".encode()
    duplicate = f"{occupation},*,{band},{employees},{written}\n".encode()
    pair = duplicate + original if before else original + duplicate
    _input_refuses(_built(workforce=WORKFORCE.replace(original, pair)))


REGISTER_DIGESTS = ("pin", "pub_register_company", "activity_map", "frame")


@pytest.mark.parametrize("name", [*REGISTER_DIGESTS, "manifest", "all"])
@pytest.mark.parametrize("both", [False, True])
def test_t14_required_register_digests_refuse_when_missing(name, both):
    evidence = _built()
    missing = set(evidence.registers.hashes) if name == "all" else {name}
    hashes = {k: v for k, v in evidence.registers.hashes.items() if k not in missing}
    registers = replace(evidence.registers, hashes=hashes)
    sidecar = dict(evidence.stock.sidecar)
    if both:
        sidecar["input_hashes"] = {
            k: v for k, v in sidecar["input_hashes"].items() if k not in missing
        }
    stock = replace(evidence.stock, sidecar=sidecar)
    _input_refuses(replace(evidence, registers=registers, stock=stock))


def test_t14_frame_hash_must_equal_its_register_digest():
    evidence = _built()
    _input_refuses(
        replace(evidence, registers=replace(evidence.registers, frame_hash="f" * 64))
    )


@pytest.mark.parametrize("source", ["biz_register", "fc_register"])
@pytest.mark.parametrize("section", ["B", "A"])
@pytest.mark.parametrize("before", [True, False])
def test_t15_duplicate_company_refuses(source, section, before):
    evidence = _built()
    company = replace(evidence.registers.rows[0], source=source)
    others = (
        evidence.registers.rows
        if source == "fc_register"
        else evidence.registers.rows[1:]
    )
    control = replace(evidence.registers, rows=(company, *others))
    assert _verdict(replace(evidence, registers=control)) is True
    duplicate = replace(company, section=section)
    pair = (duplicate, company) if before else (company, duplicate)
    registers = replace(evidence.registers, rows=pair + others)
    _input_refuses(replace(evidence, registers=registers))


@pytest.mark.parametrize(
    "field,bad",
    [
        ("companies", "bytes"),
        ("workforce", "bytes"),
        ("declared", "bytes"),
        ("stock", object()),
        ("registers", object()),
        ("pay", object()),
        ("declarations", []),
        ("declarations", (object(),)),
        ("compatibility", object()),
    ],
)
def test_t16_each_evidence_field_type_refuses(field, bad):
    _input_refuses(replace(_built(), **{field: bad}))


@pytest.mark.parametrize("field", ["input_hashes", "tables", "pay_hashes"])
@pytest.mark.parametrize("bad", [None, [], "not-a-map"])
def test_t16_metadata_maps_refuse(field, bad):
    evidence = _built()
    if field == "pay_hashes":
        evidence = replace(
            evidence, pay=replace(evidence.pay, metadata={"input_hashes": bad})
        )
    else:
        evidence = replace(
            evidence,
            stock=replace(
                evidence.stock, sidecar={**evidence.stock.sidecar, field: bad}
            ),
        )
    _input_refuses(evidence)


def test_t16_workforce_digest_alone_refuses():
    evidence = _with_record(_built(), _record(sums={"workforce": "e" * 64}))
    _input_refuses(evidence)


@pytest.mark.parametrize(
    "table,pay_key",
    [("december_stock.csv", "stock"), ("december_salary_targets.csv", "targets")],
)
def test_t16_jointly_missing_stock_digest_refuses(table, pay_key):
    evidence = _built()
    tables = {k: v for k, v in evidence.stock.sidecar["tables"].items() if k != table}
    hashes = {
        k: v for k, v in evidence.pay.metadata["input_hashes"].items() if k != pay_key
    }
    stock = replace(
        evidence.stock, sidecar={**evidence.stock.sidecar, "tables": tables}
    )
    pay = replace(evidence.pay, metadata={"input_hashes": hashes})
    _input_refuses(replace(evidence, stock=stock, pay=pay))


@pytest.mark.parametrize("kind", ["duplicate_claim", "duplicate_pay", "foreign_claim"])
def test_t16_person_identity_mismatches_fail(kind):
    evidence = _built()
    if kind == "duplicate_pay":
        evidence = replace(
            evidence,
            pay=replace(
                evidence.pay,
                reference=evidence.pay.reference + evidence.pay.reference[:1],
            ),
        )
    else:
        claims = evidence.stock.targets
        if kind == "duplicate_claim":
            claims += claims[:1]
        else:
            claims = (replace_map(claims[0], person_id="p-other"), *claims[1:])
        evidence = replace(evidence, stock=replace(evidence.stock, targets=claims))
    assert _verdict(evidence) is False


def test_t16_unknown_company_section_fails():
    assert _verdict(_built(sections={"SYN-RC": "SYN-unknown"})) is False


@given(leading=st.integers(0, 5), trailing=st.integers(1, 6))
@settings(max_examples=20, derandomize=True, deadline=None)
def test_t13_generated_equal_decimal_spellings_refuse(leading, trailing):
    written = "0" * leading + "1700." + "0" * trailing
    original = b"1,*,s01_09,2,1700\n"
    duplicate = f"1,*,s01_09,2,{written}\n".encode()
    workforce = WORKFORCE.replace(original, duplicate + original)
    # The pinned reader accepts each generated spelling; only F16 rejects its identity.
    load_table(COMPANIES, workforce, DECLARED, ISIC)
    _input_refuses(_built(workforce=workforce))


@pytest.mark.parametrize("missing", [True, False])
def test_t14_additional_register_digest_is_compared(missing):
    evidence = _built()
    registers = replace(
        evidence.registers, hashes={**evidence.registers.hashes, "extra": "6" * 64}
    )
    hashes = dict(evidence.stock.sidecar["input_hashes"])
    if not missing:
        hashes["extra"] = "7" * 64
    stock = replace(
        evidence.stock, sidecar={**evidence.stock.sidecar, "input_hashes": hashes}
    )
    _input_refuses(replace(evidence, registers=registers, stock=stock))


def test_t15_the_same_key_in_different_registers_is_not_a_duplicate():
    evidence = _built()
    other = replace(evidence.registers.rows[0], source="fc_register")
    registers = replace(evidence.registers, rows=(*evidence.registers.rows, other))
    assert _verdict(replace(evidence, registers=registers)) is True


@pytest.mark.parametrize("name", REGISTER_DIGESTS)
def test_t14_missing_sidecar_register_digest_refuses(name):
    _input_refuses(_built(drop_hash=name))


@pytest.mark.parametrize("name", ["stock", "targets"])
def test_t16_missing_pay_digest_refuses(name):
    _input_refuses(
        _built(
            pay_hash_change=lambda hashes: {
                k: v for k, v in hashes.items() if k != name
            }
        )
    )


def test_t16_an_empty_table_is_undefined():
    workforce = WORKFORCE.splitlines(keepends=True)[0]
    evidence = _built(workforce=workforce, rows=())
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_UNDEFINED$") as error:
        _verdict(evidence)
    assert str(error.value) == "FIT_UNDEFINED"


def test_t17_an_absent_extra_key_cannot_equal_a_null_register_value():
    evidence = _built()
    registers = replace(
        evidence.registers, hashes={**evidence.registers.hashes, "extra": None}
    )
    _input_refuses(replace(evidence, registers=registers))


RECORD_ROLES = ("companies", "workforce", "declaration")
OLD_NAMES = ("companies.csv", "workforce.csv", "declared_format")
T17_FAULTS = ("none", "mapping", "object")
T18_FAULTS = (
    "foreign",
    "missing_link",
    "identity",
    "extra_link",
    "damaged",
    "damaged_identity",
    "unreadable",
    "body_type",
    "nonfinite",
    "missing_body",
    "missing_identity",
)
T19_FAULTS = tuple(
    f"{kind}_{role}" for kind in ("different", "absent") for role in RECORD_ROLES
)
T20_FAULTS = tuple(
    f"legacy_{kind}_{role}"
    for kind in ("different", "absent", "right")
    for role in RECORD_ROLES
)


def _record(companies=COMPANIES, workforce=WORKFORCE, declared=DECLARED, **changes):
    return stock_record(load_table(companies, workforce, declared, ISIC), **changes)


def _with_record(evidence, record, *, bind=True):
    if not bind:
        return replace(evidence, input_record=record)
    sidecar = {
        **evidence.stock.sidecar,
        "input_record": {"build_identity_sha256": record.build_identity_sha256},
    }
    return replace(
        evidence, input_record=record, stock=replace(evidence.stock, sidecar=sidecar)
    )


def _record_fault(fault):
    evidence = _with_record(_built(), _record())
    if fault in T17_FAULTS:
        bad = {"none": None, "mapping": {}, "object": object()}[fault]
        return replace(evidence, input_record=bad)
    if fault == "foreign":
        other = _record(seed="SYN-other-build")
        assert (
            other.build_identity_sha256 != evidence.input_record.build_identity_sha256
        )
        assert all(
            input_record.calibration_digest(other, role)
            == input_record.calibration_digest(evidence.input_record, role)
            for role in RECORD_ROLES
        )
        return _with_record(evidence, other, bind=False)
    if fault in ("missing_body", "missing_identity"):
        member = "_body" if fault == "missing_body" else "build_identity_sha256"
        object.__delattr__(evidence.input_record, member)
        return evidence
    if fault in ("damaged_identity", "unreadable", "body_type", "nonfinite"):
        record = evidence.input_record
        body = input_record.to_bytes(record)
        if fault == "damaged_identity":
            body = body.replace(record.build_identity_sha256.encode(), b"f" * 64)
        elif fault == "unreadable":
            body = b"{"
        elif fault == "nonfinite":
            body = body.replace(b'"scale":"1/2"', b'"scale":NaN')
        else:
            body = body.decode()
        object.__setattr__(record, "_body", body)
        return evidence
    if fault == "damaged":
        record = evidence.input_record
        body = input_record.to_bytes(record).replace(b'"scale":"1/2"', b'"scale":"1"')
        assert body != input_record.to_bytes(record)
        object.__setattr__(record, "_body", body)
        return evidence
    if fault in ("missing_link", "identity", "extra_link"):
        sidecar = dict(evidence.stock.sidecar)
        if fault == "missing_link":
            sidecar.pop("input_record")
        elif fault == "identity":
            sidecar["input_record"] = {"build_identity_sha256": "f" * 64}
        else:
            sidecar["input_record"] = {**sidecar["input_record"], "extra": True}
        return replace(evidence, stock=replace(evidence.stock, sidecar=sidecar))
    legacy = fault.startswith("legacy_")
    kind, role = fault.removeprefix("legacy_").split("_", 1)
    if kind != "right":
        sums = {role: None if kind == "absent" else "f" * 64}
        evidence = _with_record(evidence, _record(sums=sums))
    if legacy:
        hashes = dict(evidence.stock.sidecar["input_hashes"])
        for name, body in zip(
            OLD_NAMES,
            (evidence.companies, evidence.workforce, evidence.declared),
            strict=True,
        ):
            if kind != "right" or name == OLD_NAMES[RECORD_ROLES.index(role)]:
                hashes[name] = _sha(body)
        sidecar = {**evidence.stock.sidecar, "input_hashes": hashes}
        evidence = replace(evidence, stock=replace(evidence.stock, sidecar=sidecar))
    return evidence


def test_t17_the_record_is_a_required_typed_field():
    found = {field.name: field for field in fields(fit.AttachedEvidence)}
    assert "input_record" in found
    field = found["input_record"]
    assert field.type == "UnsignedInputRecord"
    assert field.default is MISSING
    assert field.default_factory is MISSING


@pytest.mark.parametrize("fault", T17_FAULTS)
def test_t17_wrong_record_types_refuse(fault):
    _record_refuses(_record_fault(fault))


@pytest.mark.parametrize("fault", T18_FAULTS)
def test_t18_the_record_and_december_must_name_the_same_intact_build(fault):
    _record_refuses(_record_fault(fault))


@pytest.mark.parametrize("fault", ("foreign", "damaged"))
def test_t18_build_identity_is_checked_before_calibration_sums(fault, monkeypatch):
    evidence = _record_fault(fault)

    def unexpected(*args):
        pytest.fail("calibration sum read before record identity")

    monkeypatch.setattr(input_record, "calibration_digest", unexpected)
    # Also observe a directly imported helper when the implementation uses one.
    if hasattr(fit, "calibration_digest"):
        monkeypatch.setattr(fit, "calibration_digest", unexpected)
    _record_refuses(evidence)


@pytest.mark.parametrize("fault", T19_FAULTS)
def test_t19_each_record_sum_is_required_and_compared_alone(fault):
    _record_refuses(_record_fault(fault))


@pytest.mark.parametrize("fault", T20_FAULTS)
def test_t20_the_old_sum_home_is_never_accepted(fault):
    _record_refuses(_record_fault(fault))


@pytest.mark.parametrize("fault", (*T17_FAULTS, *T18_FAULTS, *T19_FAULTS, *T20_FAULTS))
def test_t21_every_record_refusal_is_closed(fault):
    _record_refuses(_record_fault(fault))


def test_t21_a_record_refusal_cannot_show_its_cause(monkeypatch):
    evidence = _with_record(_built(), _record())

    def private_refusal(*args):
        raise WorldRefusal("companies /SYN-private/ " + "f" * 64)

    monkeypatch.setattr(input_record, "calibration_digest", private_refusal)
    if hasattr(fit, "calibration_digest"):
        monkeypatch.setattr(fit, "calibration_digest", private_refusal)
    _record_refuses(evidence)


@given(role=st.sampled_from(RECORD_ROLES), salt=st.binary(min_size=1, max_size=32))
@settings(max_examples=20, derandomize=True, deadline=None)
def test_t19_generated_foreign_sums_refuse(role, salt):
    evidence = _with_record(_built(), _record())
    bodies = dict(zip(RECORD_ROLES, (COMPANIES, WORKFORCE, DECLARED), strict=True))
    digest = _sha(b"SYN-foreign-" + salt)
    assert digest != _sha(bodies[role])
    _record_refuses(_with_record(evidence, _record(sums={role: digest})))
