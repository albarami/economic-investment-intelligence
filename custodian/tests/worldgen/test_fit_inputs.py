"""The finished world hands its evidence to the fit. Every value is invented."""

from __future__ import annotations

import hashlib
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction as F
from pathlib import Path
from types import MappingProxyType

import pytest
from custodian.tests.test_calibration_fit_guards import CHECKS, OPEN
from custodian.tests.worldgen.fit_people_support import _entries, _people, _row, _source
from custodian.tests.worldgen.test_fit_exact_targets import MA, MB, Z1, Z2, Z3
from custodian.tests.worldgen.test_input_record import build as build_record
from custodian.tests.worldgen.test_residents_inputs import _zone
from custodian.tests.worldgen.test_sealed_world_fidelity import history

from eii_custodian.worldgen import fidelity
from eii_custodian.worldgen import fit_inputs as assembling
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.calibration.further import (
    FurtherInputs,
    FurtherTable,
    GenderState,
)
from eii_custodian.worldgen.calibration.relations import PayMap
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
from eii_custodian.worldgen.calibration.selection import (
    Anchor,
    PrivateCheck,
    Selection,
    SourceChain,
)
from eii_custodian.worldgen.calibration.values import ColumnDecl, DeclaredFormat
from eii_custodian.worldgen.employment.stock import StockResult
from eii_custodian.worldgen.family_declarations import declare_public_mean
from eii_custodian.worldgen.input_record import CALIBRATION_ROLES, UnsignedInputRecord
from eii_custodian.worldgen.register.reader import RegisterCompany, RegisterInputs
from eii_custodian.worldgen.residence.check_declarations import declare_home_checks
from eii_custodian.worldgen.residence.people import PeopleTable
from eii_custodian.worldgen.wages.check_declarations import declare_pay_checks
from eii_custodian.worldgen.wages.coverage import (
    CoveragePolicy,
    Employer,
    classify_coverage,
)
from eii_custodian.worldgen.wages.levels import FitSpec, MeanAdmission, PayFormat
from eii_custodian.worldgen.wages.reference import PayResult, private_inputs_digest

GRANT = SandboxGrant(frozenset({"invented"}), "invented")
MOUNTS = GRANT.mounts
ROLE = GRANT.role
PRIVATE_MEAN = F(3141)
PRIVATE_OTHER = F(2718)
PUBLIC_MEAN = F(3000)
PUBLIC_OTHER = F(2800)
WORLD_BANDS = ("s01_09", "s10_49", "s50_plus", "no_payroll")
PUBLIC_SIZE_CLASSES = tuple("syn_" + letter for letter in "abcdefg")
COMPANIES = ("SYN-RA", "SYN-RB", "SYN-RC", "SYN-RD")
STOCK_HASH = "a" * 64
TARGET_HASH = "b" * 64
OTHER_STOCK_HASH = "c" * 64
SALARY_HASH = "d" * 64
NAT_HASH = "e" * 64
PAY_CHAIN = "f" * 64


def _chain(source_id: str, digest: str, period: str = "2025-12") -> SourceChain:
    return SourceChain(
        source_id, "syn", "syn", "syn", "2026-01-01", digest, period, "syn", "1"
    )


def _anchor(
    *,
    consumer: str,
    source_id: str,
    measure: str,
    value: F,
    origin: str,
    digest: str,
    period: str = "2025-12",
    activity: str = "A",
    group: str = "1",
    class_label: str = "",
    population: str = "covered_private",
) -> Anchor:
    chain = _chain(source_id, digest, period)
    return Anchor(
        consumer,
        source_id,
        period,
        measure,
        population,
        activity,
        group,
        class_label,
        value,
        origin,
        chain,
    )


def _pay_check(
    public_value: F = PUBLIC_MEAN,
    private_value: F = PRIVATE_MEAN,
    *,
    activity: str = "A",
    public_period: str = "2025-12",
    private_period: str = "2025-12",
) -> PrivateCheck:
    public = _anchor(
        consumer="pay",
        source_id="wage_occ",
        measure="monthly_average_wage",
        value=public_value,
        origin="public",
        digest=PAY_CHAIN,
        period=public_period,
        activity=activity,
    )
    private = _anchor(
        consumer="pay",
        source_id="salary_spread",
        measure="mean",
        value=private_value,
        origin="private_missing_detail",
        digest=SALARY_HASH,
        period=private_period,
        activity=activity,
    )
    return PrivateCheck(public, private)


def _unmapped_check() -> PrivateCheck:
    public = _anchor(
        consumer="census",
        source_id="est_census",
        measure="establishments",
        value=F(4),
        origin="public",
        digest=PAY_CHAIN,
        population="invented_paid",
        activity="",
        group="",
    )
    private = _anchor(
        consumer="census",
        source_id="salary_spread",
        measure="establishments",
        value=F(4),
        origin="private_missing_detail",
        digest=SALARY_HASH,
        population="invented_paid",
        activity="",
        group="",
    )
    return PrivateCheck(public, private)


def _table(role: str, digest: str, rows: tuple[dict[str, str], ...]) -> FurtherTable:
    kinds = {
        "nationality_mix": (
            ("act", "activity"),
            ("grp", "category"),
            ("n", "whole"),
        ),
        "salary_spread": (
            ("act", "activity"),
            ("occ", "occupation_group"),
            ("size", "size"),
            ("basis", "measure"),
            ("pct", "percentile"),
            ("pay", "amount"),
        ),
    }[role]
    return FurtherTable(
        role,
        role + ".csv",
        digest,
        tuple(ColumnDecl(name, kind) for name, kind in kinds),
        rows,
        "2025-12",
        "covered_private",
    )


def _further(
    *,
    salary_hash: str = SALARY_HASH,
    nat_rows: tuple[dict[str, str], ...] | None = None,
) -> FurtherInputs:
    nationality = _table(
        "nationality_mix",
        NAT_HASH,
        nat_rows
        or (
            {"act": "A", "grp": "qatari", "n": "2"},
            {"act": "A", "grp": "non_qatari", "n": "2"},
        ),
    )
    salary = _table(
        "salary_spread",
        salary_hash,
        (
            {
                "act": "A",
                "occ": "1",
                "size": "micro",
                "basis": "mean",
                "pct": "p50",
                "pay": "3141",
            },
        ),
    )
    return FurtherInputs(nationality, salary, GenderState("not_drawn", None), ())


def _record(salary_hash: str = SALARY_HASH) -> UnsignedInputRecord:
    """The invented record of one run: the raw sums of its private tables."""
    held = {
        **dict.fromkeys(("companies", "workforce", "declaration"), OTHER_STOCK_HASH),
        "salary_spread": salary_hash,
        "nationality_mix": NAT_HASH,
    }
    return build_record(
        calibration_set=tuple(
            (role, (f"/calibration/{role}", held[role]) if role in held else "absent")
            for role in sorted(CALIBRATION_ROLES)
        ),
        groups="absent",
    )


def _company(key: str) -> RegisterCompany:
    return RegisterCompany("biz_register", key, "SYN firm", "syn", "A", 1, True, key)


def _register(keys: tuple[str, ...] = COMPANIES) -> RegisterInputs:
    return RegisterInputs(
        tuple(_company(key) for key in keys),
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


def _person(pid: str, company: str) -> MappingProxyType[str, str]:
    return MappingProxyType(
        {
            "person_id": pid,
            "registration_number": company,
            "establishment_id": "SYN-E-" + company[-2:],
            "occupation_group": "1",
            "employer_sector": "private",
            "worksite_basis": "unknown",
            "gender": "",
            "nationality_group": "syn_a",
        }
    )


def _stock(
    *,
    stock_hash: str = STOCK_HASH,
    companies: tuple[str, ...] = COMPANIES,
    register: RegisterInputs | None = None,
) -> StockResult:
    held = register or _register(companies)
    rows = tuple(_person("SYN-P-" + key[-2:], key) for key in companies)
    sidecar = {
        "month": "2025-12",
        "input_record": {"build_identity_sha256": _record().build_identity_sha256},
        "input_hashes": {
            "pin": held.hashes["pin"],
            "pub_register_company": held.hashes["pub_register_company"],
            "activity_map": held.hashes["activity_map"],
            "frame": held.hashes["frame"],
            "manifest": "9" * 64,
        },
        "tables": {
            "december_stock.csv": stock_hash,
            "december_salary_targets.csv": TARGET_HASH,
        },
    }
    return StockResult(rows, (), sidecar)


def _pay(stock_hash: str = STOCK_HASH) -> PayResult:
    rows = tuple(
        {
            "person_id": "SYN-P-" + key[-2:],
            "establishment_id": "SYN-E-" + key[-2:],
            "reference_month": "2025-12",
            "reference_net_qar": "3141",
            "reference_basic_qar": "3141",
        }
        for key in COMPANIES
    )
    return PayResult(
        (),
        rows,
        {
            "input_hashes": {
                "stock": stock_hash,
                "targets": TARGET_HASH,
                "private_inputs": "0" * 64,
            }
        },
    )


def _people_table() -> PeopleTable:
    return PeopleTable(
        (
            _people(Z1, "employed", 4),
            _people(Z2, "employed", 2),
            _people(Z3, "not_employed_or_student", 6),
        ),
        None,
    )


def _public_rows() -> tuple[dict[str, object], ...]:
    # By hand: SYN-MA holds Z1 and Z2, so 4 + 2 = 6 residents and 6 employed;
    # SYN-MB holds Z3, so 6 residents and 0 employed.
    return (
        {**_row(MA, "residents", 6), "source": _source()},
        {**_row(MA, "employed", 6), "source": _source()},
        {**_row(MB, "residents", 6), "source": _source()},
        {**_row(MB, "employed", 0), "source": _source()},
    )


def _selection(checks: tuple[PrivateCheck, ...] | None = None) -> Selection:
    held = (
        checks
        if checks is not None
        else (
            _pay_check(),
            _pay_check(PUBLIC_OTHER, PRIVATE_OTHER, activity="B"),
            _unmapped_check(),
        )
    )
    size = tuple(
        _anchor(
            consumer="size",
            source_id="sec_hr_size",
            measure="establishments",
            value=F(1000),
            origin="public",
            digest="9" * 64,
            activity="A",
            group=name,
            class_label=name,
            population="invented_paid",
        )
        for name in PUBLIC_SIZE_CLASSES
    )
    return Selection(size, (), "not_drawn", held)


def _run(**change: object) -> dict[str, object]:
    register = _register()
    held: dict[str, object] = {
        "selection": _selection(),
        "further": _further(),
        "stock": _stock(register=register),
        "register": register,
        "pay": _pay(),
        "input_record": _record(),
        "people": _people_table(),
        "public_rows": _public_rows(),
        "zone_rows": (_zone(Z1, MA), _zone(Z2, MA), _zone(Z3, MB)),
        "people_source": _source(),
        "declarations": _entries("F1", "F2"),
    }
    held.update(change)
    return held


def _complete_run() -> dict[str, object]:
    stock = _stock()
    employers = tuple(
        Employer(row["establishment_id"], "A", "A") for row in stock.stock
    )
    policy = CoveragePolicy(
        True, {"A": False}, {row["person_id"]: False for row in stock.stock}
    )
    targets = tuple(
        {
            "person_id": row["person_id"],
            "occupation_group": "1",
            "activity": "A",
            "size_band": "s01_09",
            "salary_target_qar": str(PRIVATE_MEAN),
        }
        for row in stock.stock
    )
    further = _further()
    salary = further.salary
    percentiles = ("p10", "p50", "p90")
    spreads = tuple(
        {**salary.rows[0], "basis": basis, "pct": pct}
        for basis in ("basic", "net")
        for pct in percentiles
    )
    further = replace(further, salary=replace(salary, rows=salary.rows + spreads))
    pay = replace(_pay(), coverage=classify_coverage(stock.stock, employers, policy))
    sizes = ("micro", "small", "medium", "large")
    pay_format = PayFormat(
        Decimal(".01"), "QAR/month", percentiles, {s: s for s in sizes}
    )
    declared = DeclaredFormat(1, 1, Decimal(1), "6" * 64)
    pay_map = PayMap(True, {"A": "A"}, frozenset({"A"}))
    pay.metadata["input_hashes"]["private_inputs"] = private_inputs_digest(
        _record(),
        declared=declared,
        pay_format=pay_format,
        salary=further.salary,
        pay_map=pay_map,
    )
    selection = _selection()
    mean = selection.checks[0].public
    admission = MeanAdmission(
        mean.source_id,
        mean.group,
        "net",
        mean.population,
        mean.period,
        "occupation",
        ("1",),
        True,
    )
    return _run(
        selection=replace(selection, anchors=(*selection.anchors, mean)),
        stock=replace(stock, targets=targets),
        further=further,
        pay=pay,
        employers=employers,
        policy=policy,
        pay_format=pay_format,
        pay_map=pay_map,
        spec=FitSpec(
            "hyndman_fan_type7",
            mean.population,
            mean.period,
            "Qhat(p)/Qstar(p)",
            "fit.salary_spread.tolerance",
        ),
        admissions=(admission,),
        declared=declared,
    )


def _assembled(**change: object) -> fit.FitInputs:
    return assembling.fit_inputs(**_run(**change))


def test_r1_one_pure_function_returns_fit_inputs(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    source = Path(assembling.__file__).read_text(encoding="utf-8")
    opened: list[object] = []

    def blocked(*_args: object, **_kwargs: object) -> object:
        opened.append("open")
        raise AssertionError("file opened")

    monkeypatch.setattr("builtins.open", blocked)
    result = _assembled()
    assert type(result) is fit.FitInputs
    assert opened == []
    assert "open(" not in source
    assert "read_bytes" not in source
    assert "read_text" not in source


def test_r2_each_mapped_check_is_one_match_public_then_private() -> None:
    selection = _selection()
    result = _assembled(selection=selection)
    mapped = [
        check
        for check in selection.checks
        if (check.public.consumer, check.public.measure)
        == ("pay", "monthly_average_wage")
    ]
    unmapped = [
        check
        for check in selection.checks
        if (check.public.consumer, check.public.measure)
        != ("pay", "monthly_average_wage")
    ]
    # By hand: two pay checks map to MEANS; one census check has no mapping line.
    assert len(mapped) == 2
    assert len(unmapped) == 1
    assert len(result.matches) == 2
    assert len(result.matches) + len(unmapped) == len(selection.checks)
    for match, check in zip(result.matches, mapped, strict=True):
        public, private, check_id, policy = match
        assert public is check.public
        assert private is check.private
        assert public.origin == "public"
        assert private.origin == "private_missing_detail"
        assert check_id == "MEANS"
        assert policy == fit.SourcePolicy()
    source = Path(assembling.__file__).read_text(encoding="utf-8")
    assert '("pay", "monthly_average_wage"): "MEANS"' in source


def test_r2_unmapped_check_is_a_named_gap_not_a_guess() -> None:
    selection = _selection()
    result = _assembled(selection=selection)
    assert all(match[2] == "MEANS" for match in result.matches)
    # By hand: of the three checks one is no pay check.
    assert assembling.unmatched_checks(selection) == (("census", "establishments"),)
    assert assembling.unmatched_checks(None) == ()


def test_r2_a_pair_of_two_periods_is_named_by_the_fit_and_stops_nothing() -> None:
    checks = (
        _pay_check(public_period="2023", private_period="2025-12"),
        _pay_check(PUBLIC_OTHER, PRIVATE_OTHER, activity="B"),
    )
    result = _assembled(selection=_selection(checks))
    assert len(result.matches) == 2
    public, private, check_id, policy = result.matches[0]
    outcome = fit.matched_outcome(public, private, check_id, policy=policy)
    assert outcome == "MISMATCHED_PERIOD"


def test_r3_public_size_classes_are_not_put_into_world_bands() -> None:
    result = _assembled()
    assert result.public_size is None
    summary = fit.evaluate_fit(
        fit.prepare_fit(fit.load_roster()),
        result,
        grant=GRANT,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
    )
    size_gaps = [row for row in summary.gaps if row.check_id == "SIZE"]
    assert size_gaps == [fit.FitGapRow("SIZE", "MISSING_DECLARATIONS")]
    assert all(band not in PUBLIC_SIZE_CLASSES for band in WORLD_BANDS)
    source = Path(assembling.__file__).read_text(encoding="utf-8")
    assert "s01_09" not in source
    assert "s10_49" not in source
    assert "s50_plus" not in source


def test_r4_a_missing_part_stays_missing() -> None:
    result = assembling.fit_inputs(
        selection=_selection(),
        further=None,
        stock=None,
        register=None,
        pay=None,
        people=None,
        public_rows=None,
    )
    assert result.further is None
    assert result.pay is None
    assert result.people is None
    assert result.attached is None
    assert result.public_size is None
    assert result.shares == ()
    summary = fit.evaluate_fit(
        fit.prepare_fit(fit.load_roster()),
        result,
        grant=GRANT,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
    )
    assert fit.FitGapRow("SPREAD", "MISSING_DECLARATIONS") in summary.gaps
    assert fit.FitGapRow("F1", "MISSING_DECLARATIONS") in summary.gaps
    empty_pay = assembling.fit_inputs(selection=_selection(), pay=None, stock=_stock())
    assert empty_pay.pay is None


def test_r5_parts_of_two_runs_refuse_by_digest() -> None:
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        _assembled(pay=_pay(OTHER_STOCK_HASH))
    other_register = replace(
        _register(),
        hashes={
            "manifest": "1" * 64,
            "pin": "8" * 64,
            "pub_register_company": "3" * 64,
            "activity_map": "4" * 64,
            "frame": "5" * 64,
        },
    )
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        _assembled(register=other_register)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$"):
        _assembled(further=_further(salary_hash="0" * 64))


def test_r6_no_private_value_in_refusal_text_or_repr() -> None:
    result = _assembled()
    blob = " ".join(
        (
            repr(result),
            str(result),
            repr(result.matches),
            str(result.matches),
        )
    )
    for token in ("3141", "2718", str(PRIVATE_MEAN), str(PRIVATE_OTHER)):
        assert token not in blob
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_INPUT$") as caught:
        _assembled(pay=_pay(OTHER_STOCK_HASH))
    text = " ".join(
        (str(caught.value), repr(caught.value), *map(str, caught.value.args))
    )
    for token in ("3141", "2718"):
        assert token not in text
    assert caught.value.args == ("FIT_INPUT",)


def _nationality(private_group: str) -> Selection:
    public = _anchor(
        consumer="employment.stock._groups",
        source_id="comp_nat_act",
        measure="nationality_share",
        value=F(1, 2),
        origin="public",
        digest=PAY_CHAIN,
        group="qatari",
        population="invented_paid",
    )
    private = _anchor(
        consumer="employment.stock._groups",
        source_id="nationality_mix",
        measure="nationality_share",
        value=F(1, 4),
        origin="private_missing_detail",
        digest=NAT_HASH,
        group=private_group,
        population="invented_paid",
    )
    return Selection((public,), (), "not_drawn", (PrivateCheck(public, private),))


def test_r6_nationality_subdivision_is_refused() -> None:
    selection = _nationality("syn_group")
    with pytest.raises(
        fit.CalibrationFitError, match=r"^FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION$"
    ):
        _assembled(selection=selection)


def test_r6_record_join_is_refused() -> None:
    rows = ({"person_id": "SYN-P-RA", "zone": Z1, "source": _source()},)
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_RECORD_JOIN_FORBIDDEN$"):
        _assembled(public_rows=rows)


def test_r6_public_sex_anchor_is_refused() -> None:
    rows = ({**_row(MA, "residents", 6), "sex": "invented", "source": _source()},)
    with pytest.raises(fit.CalibrationFitError, match=r"^PUBLIC_SEX_JOIN_FORBIDDEN$"):
        _assembled(public_rows=rows)


def test_r7_fidelity_report_from_four_companies_holds_no_private_value(
    tmp_path: Path,
) -> None:
    root = tmp_path / "repo"
    _, head = history(root)
    declared = declare_pay_checks()
    homes = declare_home_checks()
    held = _complete_run()
    admitted = assembling.fit_inputs(**held).pay
    assert admitted is not None
    means = tuple(declare_public_mean(item) for item in admitted.admissions)
    frozen = fidelity.prepare_fidelity(
        root,
        head,
        (),
        pay_checks=declared,
        public_means=means,
        home_checks=homes,
    )
    destination = tmp_path / "fit.json"
    received: list[fit.FitInputs] = []

    def callback(undeclared: frozenset[str]) -> fit.FitInputs:
        assert "MEANS" not in undeclared
        result = assembling.fit_inputs(
            **held,
            pay_checks=declared,
            public_means=means,
            home_checks=homes,
            undeclared=undeclared,
        )
        received.append(result)
        return result

    summary = fidelity.evaluate_fidelity(
        root,
        frozen,
        callback,
        destination,
        grant=GRANT,
        needed_mounts=MOUNTS,
        needed_role=ROLE,
    )
    (assembled,) = received
    assert assembled.pay is not None
    assert fit.pay_outcomes(assembled.pay) == {"SPREAD": "PASS", "MEANS": "PASS"}
    # The private cells say "mean", not the public monthly_average_wage.
    # The admitted pay mean passes, but the two pairs still leave MEANS open.
    passed = {"F1", "F2", "SPREAD"}
    assert {row.check_id: row.passed for row in summary.checks} == dict.fromkeys(
        passed, True
    )
    assert summary.gaps == tuple(
        fit.FitGapRow(name, OPEN.get(name, "MISSING_DECLARATIONS"))
        for name in CHECKS
        if name not in passed
    )
    # By hand: two MEANS pairs; one unmapped census check; SIZE stays a gap
    # because public classes are not put into the four world bands.
    selection = held["selection"]
    assert type(selection) is Selection
    unmapped = [
        check
        for check in selection.checks
        if (check.public.consumer, check.public.measure)
        != ("pay", "monthly_average_wage")
    ]
    assert len(assembled.matches) == 2
    assert len(unmapped) == 1
    assert len(assembled.matches) + len(unmapped) == 3
    written = b"".join(
        path.read_bytes()
        for path in (
            destination,
            destination.with_suffix(".fidelity.json"),
            destination.with_suffix(".proof.txt"),
        )
    )
    for token in (b"3141", b"2718", b"3000", b"2800"):
        assert token not in written
    assert summary.gaps
    companies = {
        row["registration_number"]
        for row in held["stock"].stock  # type: ignore[union-attr]
    }
    assert companies == set(COMPANIES)
    assert hashlib.sha256(written).hexdigest()
