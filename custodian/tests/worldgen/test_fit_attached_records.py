"""F16 reads the first table and counts the December attached records. Invented."""

from __future__ import annotations

import hashlib
import json
from dataclasses import fields, replace
from decimal import Decimal
from fractions import Fraction as F
from pathlib import Path
from types import MappingProxyType, SimpleNamespace

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.test_calibration_fit_guards import evaluate
from custodian.tests.test_worldgen_register import read
from custodian.tests.worldgen.fit_people_support import _entries, _plan
from custodian.tests.worldgen.test_sealed_world_fidelity import history

from eii_custodian.worldgen import fidelity
from eii_custodian.worldgen.calibration import fit, fit_report
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
from eii_custodian.worldgen.calibration.table import load_table
from eii_custodian.worldgen.calibration.values import WorkerGroups
from eii_custodian.worldgen.employment.inputs import read_parameters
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
    sections = sections or {}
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
    hashes = {
        "companies.csv": _sha(companies),
        "workforce.csv": _sha(workforce),
        "declared_format": _sha(declared),
        "size_mapping": _sha(SIZE_FILE.read_bytes()),
        "pin": registers.hashes["pin"],
        "pub_register_company": registers.hashes["pub_register_company"],
        "activity_map": registers.hashes["activity_map"],
        "frame": registers.hashes["frame"],
        "manifest": "9" * 64,
    }
    tables = {"december_stock.csv": "a" * 64, "december_salary_targets.csv": "b" * 64}
    sidecar = {"month": stock_month, "input_hashes": hashes, "tables": tables}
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
    if reverse:
        stock = StockResult(stock.stock[::-1], stock.targets[::-1], stock.sidecar)
        registers = replace(registers, rows=registers.rows[::-1])
        if pay_result is not None:
            pay_result = PayResult(
                pay_result.coverage,
                pay_result.reference[::-1],
                pay_result.metadata,
            )
        companies_lines = companies.splitlines()
        workforce_lines = workforce.splitlines()
        companies = b"\n".join([companies_lines[0], *companies_lines[:0:-1]]) + b"\n"
        workforce = b"\n".join([workforce_lines[0], *workforce_lines[:0:-1]]) + b"\n"
        hashes = dict(stock.sidecar["input_hashes"])
        hashes["companies.csv"] = _sha(companies)
        hashes["workforce.csv"] = _sha(workforce)
        stock = StockResult(
            stock.stock,
            stock.targets,
            {**dict(stock.sidecar), "input_hashes": hashes},
        )
    evidence = fit.AttachedEvidence(
        companies,
        workforce,
        declared,
        stock,
        registers,
        pay_result,
        _entries("F16") if declarations is None else declarations,
        fit.Compatibility() if compatibility is None else compatibility,
    )
    return evidence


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
            lambda: fit.FitInputs(attached=evidence),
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
        "compatibility",
    }
