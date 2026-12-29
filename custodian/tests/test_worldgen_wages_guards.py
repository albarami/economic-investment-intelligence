"""Planted A2 guards, using invented same-shape inputs throughout."""

import csv
import hashlib
import io
import json
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction

import pytest
from custodian.tests.stock_register_keys import stock_register_keys
from custodian.tests.test_worldgen_stock import stock_inputs, stock_record
from custodian.tests.worldgen.further_support import completed
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.worldgen.calibration.values import DeclaredFormat
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.stock import build_december_stock
from eii_custodian.worldgen.wages.levels import exact_median, money, repair_median


def test_wages_shifted_nonpositive():
    with pytest.raises(WorldRefusal, match=r"^PAY_REFERENCE_DOMAIN$"):
        repair_median(
            list(map(Fraction, (100, 2000, 3000))),
            Decimal(1000),
            Decimal(".01"),
            DeclaredFormat(1, 1, Decimal(100), "a" * 64),
        )


@given(st.lists(st.integers(1000, 4000), min_size=1, max_size=40))
def test_wages_central_values_and_precision(values):
    result = repair_median(
        list(map(Fraction, values)),
        Decimal(10000),
        Decimal(".01"),
        DeclaredFormat(1, 1, Decimal(100), "a" * 64),
    )
    assert len(result) == len(values)
    assert result == sorted(result)
    assert result[len(result) // 2] == 10000
    if len(result) % 2 == 0:
        assert result[len(result) // 2 - 1] == 10000
    assert all(v > 0 and v * 100 == int(v * 100) for v in result)


@pytest.mark.parametrize(("value", "expected"), [("1.005", "1.00"), ("1.015", "1.02")])
def test_wages_half_even(value, expected):
    assert money(Fraction(value), Decimal(".01")) == Decimal(expected)


def pay_confirmation():
    """The invented record that confirms the three words of the pay declaration."""
    from eii_custodian.worldgen.wages.pay_declaration import ConfirmationRecord

    return ConfirmationRecord(
        "invented-pay-confirmation",
        "build_observer",
        "2026-12-30",
        {
            "percentile_method": "as_tabulated",
            "net_meaning": "monthly_basic_plus_allowances_plus_overtime_minus_deductions",
            "absent_group_rule": "refuse",
        },
    )


def invented_set():
    """The further tables of the pay fixture and their declaration, as bytes."""
    columns = [
        ("act", "activity"),
        ("occ", "occupation_group"),
        ("size", "size"),
        ("basis", "measure"),
        ("pct", "percentile"),
        ("pay", "amount"),
    ]
    entries = [
        {
            "role": "salary_spread",
            "file": "spread.csv",
            "period": "2025-12",
            "population": "covered_private",
            "columns": [{"name": a, "kind": b} for a, b in columns],
        },
        {
            "role": "nationality_mix",
            "file": "mix.csv",
            "columns": [
                {"name": "act", "kind": "activity"},
                {"name": "grp", "kind": "category"},
                {"name": "n", "kind": "whole"},
            ],
        },
    ]
    tables = {
        "nationality_mix": b"act,grp,n\nA,syn_group,4\n",
        "salary_spread": (
            "act,occ,size,basis,pct,pay\n"
            + "".join(
                f"A,1,micro,{basis},{pct},{amount}\n"
                for basis in ("basic", "net")
                for pct, amount in [("p10", 900), ("p50", 2000), ("p90", 3400)]
            )
        ).encode(),
    }
    confirmation = pay_confirmation()
    declaration = completed(
        {
            "min_companies": 1,
            "min_employees": 1,
            "salary_rounding_unit": "100",
            "further_tables": entries,
            "pay_declaration": {
                field: {
                    "value": word,
                    "confirmed_by": {
                        "role": confirmation.role,
                        "date": confirmation.date,
                        "record": confirmation.key,
                    },
                }
                for field, word in confirmation.words.items()
            },
        },
        tables,
        period="2025-12",
        population="covered_private",
    )
    return tables, declaration


def pay_parts():
    """The parts of the pay fixture that are no stock, no table and no record."""
    from datetime import date

    from eii_custodian.worldgen.calibration.relations import PayMap
    from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
    from eii_custodian.worldgen.wages.levels import FitSpec, PayFormat

    grant = SandboxGrant(
        mounts=frozenset({"calibration_mount"}), role="invented_reader"
    )
    return dict(
        # The declaration of the pay words is checked against this record on this day.
        confirmation_records=(pay_confirmation(),),
        build_date=date(2026, 12, 30),
        pay_format=PayFormat(
            Decimal(".01"),
            "QAR/month",
            ("p10", "p50", "p90"),
            {"micro": "micro", "small": "small", "medium": "medium", "large": "large"},
        ),
        fit=FitSpec(
            "invented_estimator",
            "covered_private",
            "2025-12",
            "invented_ratio",
            "invented_tolerance",
        ),
        offers=(),
        mean_admissions=(),
        pay_map=PayMap(True, {"A": "A"}, frozenset({"A"})),
        grant=grant,
        needed_mounts=grant.mounts,
        needed_role=grant.role,
    )


def fixture(tmp_path):
    from eii_custodian.worldgen.calibration.declared import read_declaration
    from eii_custodian.worldgen.calibration.further import load_further
    from eii_custodian.worldgen.isic import IsicReference
    from eii_custodian.worldgen.wages.coverage import CoveragePolicy, Employer

    args = list(stock_inputs(tmp_path))
    table = args[1]
    args[1] = replace(
        table,
        workforce=(
            replace(table.workforce[0], employees=4, salary_level_qar=Decimal(3000)),
        ),
        declared_format=replace(
            table.declared_format, salary_rounding_unit=Decimal(100)
        ),
    )
    folder = tmp_path / "stock"
    tables, declaration = invented_set()
    declared = read_declaration(declaration)
    args[1] = replace(args[1], declared_format=declared)
    # The record holds the raw sum of each handed file of the invented set.
    record = stock_record(
        args[1],
        {role: hashlib.sha256(body).hexdigest() for role, body in tables.items()},
    )
    stock = build_december_stock(
        *args, seed="SYN-stock", destination=folder, input_record=record
    )
    parts = pay_parts()
    grant = parts["grant"]
    further = load_further(
        tables,
        declared,
        IsicReference(("A",), {}, {}),
        grant,
        needed_mounts=grant.mounts,
        needed_role=grant.role,
    )
    employers = tuple(
        Employer(e, "A", "A")
        for e in sorted({r["establishment_id"] for r in stock.stock})
    )
    policy = CoveragePolicy(
        True, {"A": False}, {r["person_id"]: False for r in stock.stock}
    )
    kwargs = dict(
        stock_folder=folder,
        register_keys=stock_register_keys(args[0], "SYN-stock"),
        input_record=record,
        destination=tmp_path / "pay",
        seed="SYN-pay",
        employers=employers,
        policy=policy,
        further=further,
        declared=declared,
        **parts,
    )
    return kwargs


def build(kwargs):
    from eii_custodian.worldgen.wages.reference import build_reference

    return build_reference(**kwargs)


def snapshot(folder):
    return {p.name: p.read_bytes() for p in folder.iterdir()}


def test_wages_build_deterministic_and_stock_unchanged(tmp_path):
    kwargs = fixture(tmp_path)
    before = snapshot(kwargs["stock_folder"])
    result = build(kwargs)
    assert snapshot(kwargs["stock_folder"]) == before
    assert all(Decimal(r["reference_basic_qar"]) >= 1000 for r in result.reference)
    assert result.metadata["checks"][0] == {
        "check_id": "PAY_EXACT_MEDIANS",
        "tolerance_ref": "exact",
        "passed": True,
    }
    assert all(not c["passed"] for c in result.metadata["checks"][1:])
    assert result.spread_status == result.mean_status == "pending S4-T12"
    other = {
        **kwargs,
        "destination": tmp_path / "again",
        "employers": tuple(reversed(kwargs["employers"])),
    }
    other["further"] = replace(
        kwargs["further"],
        salary=replace(
            kwargs["further"].salary,
            rows=tuple(reversed(kwargs["further"].salary.rows)),
        ),
    )
    build(other)
    assert snapshot(kwargs["destination"]) == snapshot(other["destination"])
    build({**kwargs, "destination": tmp_path / "new-seed", "seed": "SYN-other"})
    assert snapshot(kwargs["stock_folder"]) == before


@pytest.mark.parametrize(
    ("plant", "rule"),
    [
        ("policy", "COVERAGE_POLICY_MISSING"),
        ("job", "COVERAGE_JOB_UNRESOLVED"),
        ("exclude", "PAY_CALIBRATION_POPULATION"),
        ("employer", "PAY_CELL_MAPPING"),
        ("ambiguous", "PAY_CELL_MAPPING"),
        ("class", "PAY_CELL_MAPPING"),
        ("missing", "PAY_SPREAD_UNAVAILABLE"),
        ("suppressed", "PAY_SPREAD_UNAVAILABLE"),
        ("descending", "PAY_SPREAD_INVALID"),
        ("duplicate", "PAY_SPREAD_INVALID"),
        ("endpoint", "PAY_SPREAD_INVALID"),
        ("unit", "PAY_SPREAD_INVALID"),
        ("fit", "PAY_FIT_SPEC_MISSING"),
        ("precision", "PAY_REFERENCE_DOMAIN"),
        ("stock_byte", "seam_hash"),
        ("stock_hash", "seam_hash"),
    ],
)
def test_wages_input_plants(tmp_path, plant, rule):
    kwargs = fixture(tmp_path)
    salary = kwargs["further"].salary
    if plant == "policy":
        kwargs["policy"] = None
    elif plant == "job":
        kwargs["policy"] = replace(kwargs["policy"], job_excluded={})
    elif plant == "exclude":
        kwargs["policy"] = replace(kwargs["policy"], activity_excluded={"A": True})
    elif plant == "employer":
        kwargs["employers"] = ()
    elif plant == "ambiguous":
        kwargs["employers"] += kwargs["employers"][:1]
    elif plant == "class":
        kwargs["pay_format"] = replace(
            kwargs["pay_format"], size_classes={"micro": "large"}
        )
    elif plant == "missing":
        salary = replace(salary, rows=())
    elif plant == "suppressed":
        salary = replace(salary, rows=tuple({**r, "pay": ""} for r in salary.rows))
    elif plant == "descending":
        salary = replace(
            salary,
            rows=tuple(
                {**r, "pay": "1"} if r["pct"] == "p90" else r for r in salary.rows
            ),
        )
    elif plant == "duplicate":
        salary = replace(salary, rows=(*salary.rows, salary.rows[0]))
    elif plant == "endpoint":
        salary = replace(
            salary, rows=tuple(r for r in salary.rows if r["pct"] != "p90")
        )
    elif plant == "unit":
        kwargs["pay_format"] = replace(kwargs["pay_format"], unit="annual")
    elif plant == "fit":
        kwargs["fit"] = None
    elif plant == "precision":
        kwargs["pay_format"] = replace(kwargs["pay_format"], quantum=Decimal(".001"))
    elif plant == "stock_byte":
        p = kwargs["stock_folder"] / "december_stock.csv"
        p.write_bytes(p.read_bytes() + b"\n")
    elif plant == "stock_hash":
        p = kwargs["stock_folder"] / "december.json"
        value = json.loads(p.read_bytes())
        value["sha256"] = "b" * 64
        p.write_text(json.dumps(value))
    kwargs["further"] = replace(kwargs["further"], salary=salary)
    before = snapshot(kwargs["stock_folder"])
    with pytest.raises(WorldRefusal, match=f"^{rule}$"):
        build(kwargs)
    assert snapshot(kwargs["stock_folder"]) == before
    assert not kwargs["destination"].exists()


def test_wages_unmapped_spread_row_size(tmp_path):
    kwargs = fixture(tmp_path)
    salary = kwargs["further"].salary
    salary = replace(
        salary,
        rows=({**salary.rows[0], "size": "unmapped"}, *salary.rows[1:]),
    )
    kwargs["further"] = replace(kwargs["further"], salary=salary)
    before = snapshot(kwargs["stock_folder"])
    with pytest.raises(WorldRefusal, match=r"^PAY_CELL_MAPPING$"):
        build(kwargs)
    assert snapshot(kwargs["stock_folder"]) == before
    assert not kwargs["destination"].exists()


def test_wages_non_private_and_excluded_coverage(tmp_path):
    from eii_custodian.worldgen.employment.stock import read_december_stock
    from eii_custodian.worldgen.wages.coverage import classify_coverage

    kwargs = fixture(tmp_path)
    stock = read_december_stock(
        kwargs["stock_folder"],
        kwargs["register_keys"],
        input_record=kwargs["input_record"],
    )
    rows = classify_coverage(
        stock.stock,
        kwargs["employers"],
        replace(kwargs["policy"], activity_excluded={"A": True}),
    )
    assert {r["coverage_class"] for r in rows} == {"not_measured"}
    with pytest.raises(WorldRefusal, match=r"^non_private_sector$"):
        classify_coverage(
            tuple({**r, "employer_sector": "other"} for r in stock.stock),
            kwargs["employers"],
            kwargs["policy"],
        )


def rewrite_csv(folder, name, mutate):
    path = folder / name
    reader = csv.DictReader(io.StringIO(path.read_text()))
    rows = list(reader)
    headers = list(reader.fieldnames)
    mutate(rows, headers)
    handle = io.StringIO()
    writer = csv.DictWriter(handle, headers, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    path.write_text(handle.getvalue())
    meta = json.loads((folder / "pay_reference.json").read_bytes())
    meta["output_hashes"]["coverage" if "coverage" in name else "reference"] = (
        hashlib.sha256(path.read_bytes()).hexdigest()
    )
    (folder / "pay_reference.json").write_text(json.dumps(meta))


@pytest.mark.parametrize(
    "table", ["december_coverage.csv", "december_pay_reference.csv"]
)
@pytest.mark.parametrize(
    ("plant", "rule"),
    [
        ("missing", "PAY_KEYS"),
        ("duplicate", "PAY_KEYS"),
        ("orphan", "PAY_KEYS"),
        ("extra", "PAY_SCHEMA"),
        ("gender", "PAY_SCHEMA"),
        ("origin", "PAY_SCHEMA"),
        ("sentinel", "PAY_SCHEMA"),
    ],
)
def test_wages_csv_plants(tmp_path, table, plant, rule):
    from eii_custodian.worldgen.wages.reference import read_reference

    kwargs = fixture(tmp_path)
    build(kwargs)

    def mutate(rows, headers):
        if plant == "missing":
            rows.pop()
        elif plant == "duplicate":
            rows.append(dict(rows[0]))
        elif plant == "orphan":
            rows[0]["person_id"] = rows[0]["person_id"].replace("SYN-P-", "SYN-E-")
        elif plant in ("extra", "gender"):
            headers.append(plant)
            for row in rows:
                row[plant] = "SYN-private-sentinel"
        elif plant == "origin":
            headers.remove("origin")
            for row in rows:
                del row["origin"]
        else:
            rows[0]["generator_name"] = "SYN-private-sentinel"

    rewrite_csv(kwargs["destination"], table, mutate)
    before = snapshot(kwargs["stock_folder"])
    with pytest.raises(WorldRefusal, match=f"^{rule}$") as caught:
        read_reference(
            kwargs["destination"],
            **{k: v for k, v in kwargs.items() if k not in ("destination", "seed")},
        )
    assert "SYN-private-sentinel" not in str(caught.value)
    assert snapshot(kwargs["stock_folder"]) == before


@pytest.mark.parametrize("part", ["checks", "input_hashes", "streams", "output_hashes"])
def test_wages_nested_schema_plant(tmp_path, part):
    from eii_custodian.worldgen.wages.reference import read_reference

    kwargs = fixture(tmp_path)
    build(kwargs)
    path = kwargs["destination"] / "pay_reference.json"
    raw = json.loads(path.read_bytes())
    node = raw[part][0] if part == "checks" else raw[part]
    node["SYN-private-sentinel"] = "SYN-private-sentinel"
    path.write_text(json.dumps(raw))
    with pytest.raises(WorldRefusal, match=r"^PAY_SCHEMA$"):
        read_reference(
            kwargs["destination"],
            **{k: v for k, v in kwargs.items() if k not in ("destination", "seed")},
        )


@pytest.mark.parametrize(
    ("column", "value", "rule"),
    [
        ("reference_net_qar", "1.00", "PAY_MEDIAN"),
        ("reference_basic_qar", "999.00", "PAY_FLOOR"),
        ("reference_month", "2025-11", "PAY_PERIOD"),
        ("reference_net_qar", "3000.001", "PAY_REFERENCE_DOMAIN"),
    ],
)
def test_wages_reference_value_plants(tmp_path, column, value, rule):
    from eii_custodian.worldgen.wages.reference import read_reference

    kwargs = fixture(tmp_path)
    build(kwargs)

    def mutate(rows, headers):
        for row in rows:
            row[column] = value

    rewrite_csv(kwargs["destination"], "december_pay_reference.csv", mutate)
    with pytest.raises(WorldRefusal, match=f"^{rule}$"):
        read_reference(
            kwargs["destination"],
            **{k: v for k, v in kwargs.items() if k not in ("destination", "seed")},
        )


@pytest.mark.parametrize("value", [1.5, True])
def test_wages_money_rejects_nonexact_types(value):
    with pytest.raises(WorldRefusal, match=r"^PAY_REFERENCE_DOMAIN$"):
        money(value, Decimal(".01"))


def test_wages_read_rejects_unpinned_central_value(tmp_path):
    from eii_custodian.worldgen.wages.reference import read_reference

    kwargs = fixture(tmp_path)
    build(kwargs)

    def mutate(rows, headers):
        for row in rows:
            if row["reference_net_qar"] == "3000.00":
                row["reference_net_qar"] = "3001.00"

    rewrite_csv(kwargs["destination"], "december_pay_reference.csv", mutate)
    with pytest.raises(WorldRefusal, match=r"^PAY_MEDIAN$"):
        read_reference(
            kwargs["destination"],
            **{k: v for k, v in kwargs.items() if k not in ("destination", "seed")},
        )


def mean_case():
    from eii_custodian.worldgen.calibration.selection import (
        Anchor,
        Selection,
        SourceChain,
    )
    from eii_custodian.worldgen.wages.levels import MeanAdmission

    chain = SourceChain(
        "wage_occ",
        "SYN publisher",
        "SYN dataset",
        "SYN licence",
        "2025-12-31",
        "a" * 64,
        "2025-12",
        "SYN method",
        "1",
    )
    anchor = Anchor(
        "pay",
        "wage_occ",
        "2025-12",
        "monthly_average_wage",
        "covered_private",
        "syn_category",
        "syn_category",
        "",
        Fraction(6000),
        "public",
        chain,
    )
    admission = MeanAdmission(
        "wage_occ",
        "syn_category",
        "net",
        "covered_private",
        "2025-12",
        "occupation",
        ("1",),
        True,
    )
    values = {
        "syn_a": {"net": Fraction(2000), "basic": Fraction(1000)},
        "syn_b": {"net": Fraction(4000), "basic": Fraction(2000)},
    }
    memberships = {p: ("1", "A", "micro") for p in values}
    return values, Selection((anchor,), (), "not_drawn"), (admission,), memberships


@pytest.mark.parametrize(
    ("plant", "rule"),
    [
        ("priority", "PAY_MEAN_PRIORITY"),
        ("basis", "PAY_MEAN_COMPATIBILITY"),
        ("period", "PAY_MEAN_COMPATIBILITY"),
        ("population", "PAY_MEAN_COMPATIBILITY"),
        ("unconfirmed", "PAY_MEAN_COMPATIBILITY"),
        ("lineage", "PAY_MEAN_COMPATIBILITY"),
    ],
)
def test_wages_mean_plants(plant, rule):
    from eii_custodian.worldgen.wages.levels import apply_means

    values, selection, admissions, memberships = mean_case()
    anchor = selection.anchors[0]
    admission = admissions[0]
    if plant == "priority":
        anchor = replace(anchor, origin="private_missing_detail")
    elif plant == "basis":
        admission = replace(admission, basis="monthly_average_wage")
    elif plant == "period":
        admission = replace(admission, period="2025")
    elif plant == "population":
        admission = replace(admission, population="all_workers")
    elif plant == "unconfirmed":
        admission = replace(admission, confirmed=False)
    elif plant == "lineage":
        anchor = replace(anchor, chain=None)
    with pytest.raises(WorldRefusal, match=rf"^{rule}$"):
        apply_means(
            values, replace(selection, anchors=(anchor,)), (admission,), memberships
        )


def test_wages_mean_scale_then_median_repair_is_not_fit():
    from eii_custodian.worldgen.wages.levels import apply_means, remeasure_means

    values, selection, admissions, memberships = mean_case()
    apply_means(values, selection, admissions, memberships)
    assert [values[p]["net"] for p in sorted(values)] == [4000, 8000]
    repaired = repair_median(
        [values[p]["net"] for p in sorted(values)],
        Decimal(3000),
        Decimal(".01"),
        DeclaredFormat(1, 1, Decimal(100), "a" * 64),
    )
    assert repaired == [3000, 3000]
    for p, value in zip(sorted(values), repaired, strict=True):
        values[p]["net"] = Fraction(value)
    assert remeasure_means(values, admissions, memberships) == (Fraction(3000),)
    assert (
        remeasure_means(values, admissions, memberships)[0]
        != selection.anchors[0].value
    )


@pytest.mark.parametrize(
    ("count", "band"),
    [
        (1, "micro"),
        (9, "micro"),
        (10, "small"),
        (49, "small"),
        (50, "medium"),
        (99, "medium"),
        (100, "large"),
    ],
)
def test_wages_complete_headcount_bands(count, band):
    from eii_custodian.worldgen.wages.coverage import Employer, spread_memberships

    rows = [
        {
            "person_id": f"SYN-person-{i}",
            "establishment_id": "SYN-employer",
            "occupation_group": "1",
        }
        for i in range(count)
    ]
    assert set(
        spread_memberships(rows, (Employer("SYN-employer", "A", "A"),)).values()
    ) == {("1", "A", band)}


def test_wages_interpolation_and_flat_tails():
    from eii_custodian.worldgen.wages.levels import interpolate

    series = (
        (Fraction(1, 10), Fraction(900)),
        (Fraction(1, 2), Fraction(2000)),
        (Fraction(9, 10), Fraction(3400)),
    )
    assert [
        interpolate(series, p)
        for p in (
            Fraction(0),
            Fraction(3, 10),
            Fraction(1, 2),
            Fraction(7, 10),
            Fraction(1),
        )
    ] == [900, 1450, 2000, 2700, 3400]


def test_wages_floor_conflict_is_not_spread_fit(tmp_path):
    kwargs = fixture(tmp_path)
    result = build(kwargs)
    assert min(Decimal(r["reference_basic_qar"]) for r in result.reference) == 1000
    assert any(
        r["pay"] == "900" and r["basis"] == "basic"
        for r in kwargs["further"].salary.rows
    )
    assert all(
        not check["passed"]
        for check in result.metadata["checks"]
        if check["check_id"] != "PAY_EXACT_MEDIANS"
    )
    assert result.spread_status == result.mean_status == "pending S4-T12"


def test_wages_public_selection_build_with_confirmed_receipt(tmp_path):
    from custodian.tests.test_calibration_selection import _approved, _offer

    from eii_custodian.worldgen.wages.levels import MeanAdmission

    kwargs = fixture(tmp_path)
    rows = (
        {
            "year": "2025-12",
            "gender": "total",
            "lnw": "total",
            "occupation": "syn_category",
            "lmhn": "syn_category",
            "paid_employment_workers": 4,
            "monthly_average_wage_qr": Decimal(4000),
        },
    )
    kwargs["offers"] = (
        _offer(
            "wage_occ",
            "monthly_average_wage",
            rows,
            population="covered_private",
            period="2025-12",
            cache=tmp_path / "public",
        ),
    )
    kwargs["resolution"] = _approved(tmp_path)
    kwargs["mean_admissions"] = (
        MeanAdmission(
            "wage_occ",
            "syn_category",
            "net",
            "covered_private",
            "2025-12",
            "occupation",
            ("1",),
            True,
        ),
    )
    result = build(kwargs)
    assert result.mean_status == "pending S4-T12"
    assert all(not c["passed"] for c in result.metadata["checks"][1:])


@pytest.fixture(autouse=True)
def unchanged_stock_on_every_call(monkeypatch):
    """Compare every member's bytes on success and every raised refusal."""
    from eii_custodian.worldgen.wages import reference

    for name in ("build_reference", "read_reference"):
        original = getattr(reference, name)

        def wrap(*args, _original=original, **kwargs):
            folder = kwargs["stock_folder"]
            before = snapshot(folder)
            try:
                return _original(*args, **kwargs)
            finally:
                assert snapshot(folder) == before

        monkeypatch.setattr(reference, name, wrap)


@pytest.mark.parametrize("part", ["coverage", "reference", "metadata", "error"])
def test_wages_private_sentinel_never_reported(tmp_path, capsys, part):
    from eii_custodian.worldgen.wages.reference import read_reference

    kwargs = fixture(tmp_path)
    if part == "error":
        kwargs["pay_format"] = replace(
            kwargs["pay_format"], unit="SYN-private-sentinel"
        )
        with pytest.raises(WorldRefusal) as caught:
            build(kwargs)
    else:
        build(kwargs)
        if part == "metadata":
            path = kwargs["destination"] / "pay_reference.json"
            raw = json.loads(path.read_bytes())
            raw["checks"][0]["tolerance_ref"] = "SYN-private-sentinel"
            path.write_text(json.dumps(raw))
        else:
            table = (
                "december_coverage.csv"
                if part == "coverage"
                else "december_pay_reference.csv"
            )

            def mutate(rows, headers):
                rows[0]["origin"] = "SYN-private-sentinel"

            rewrite_csv(kwargs["destination"], table, mutate)
        with pytest.raises(WorldRefusal) as caught:
            read_reference(
                kwargs["destination"],
                **{k: v for k, v in kwargs.items() if k not in ("destination", "seed")},
            )
    assert "SYN-private-sentinel" not in str(caught.value)
    output = capsys.readouterr()
    assert output.out == output.err == ""


@pytest.mark.parametrize(
    "plant",
    [
        "nested_destination",
        "existing_destination",
        "input_hash",
        "output_hash",
        "fit_pass",
        "metadata_origin",
    ],
)
def test_wages_artifact_guards(tmp_path, plant):
    from eii_custodian.worldgen.wages.reference import read_reference

    kwargs = fixture(tmp_path)
    if plant == "nested_destination":
        kwargs["destination"] = kwargs["stock_folder"] / "pay"
        with pytest.raises(WorldRefusal, match=r"^PAY_DESTINATION$"):
            build(kwargs)
        return
    build(kwargs)
    if plant == "existing_destination":
        before = snapshot(kwargs["destination"])
        with pytest.raises(WorldRefusal, match=r"^PAY_DESTINATION$"):
            build(kwargs)
        assert snapshot(kwargs["destination"]) == before
        return
    path = kwargs["destination"] / "pay_reference.json"
    raw = json.loads(path.read_bytes())
    if plant == "input_hash":
        raw["input_hashes"]["policy"] = "b" * 64
        rule = "PAY_INPUT_HASH"
    elif plant == "output_hash":
        raw["output_hashes"]["coverage"] = "b" * 64
        rule = "PAY_OUTPUT_HASH"
    elif plant == "fit_pass":
        raw["checks"][1]["passed"] = True
        rule = "PAY_SCHEMA"
    else:
        del raw["origin"]
        rule = "PAY_SCHEMA"
    path.write_text(json.dumps(raw))
    with pytest.raises(WorldRefusal, match=rf"^{rule}$"):
        read_reference(
            kwargs["destination"],
            **{k: v for k, v in kwargs.items() if k not in ("destination", "seed")},
        )


def test_wages_pooled_cell_crosses_spread_groups(tmp_path):
    from eii_custodian.worldgen.wages.reference import (
        _candidate,
        _prepare,
    )

    kwargs = fixture(tmp_path)
    context = _prepare(
        **{k: v for k, v in kwargs.items() if k not in ("destination", "seed")}
    )
    persons = sorted(context.memberships)
    memberships = {
        p: ("1", "A" if i % 2 else "B", "micro") for i, p in enumerate(persons)
    }
    series = dict(context.series)
    for basis in ("net", "basic"):
        series[(("1", "B", "micro"), basis)] = tuple(
            (q, v + 100) for q, v in series[(("1", "A", "micro"), basis)]
        )
    targets = tuple(
        {**r, "activity": "*", "size_band": "s50_plus"} for r in context.stock.targets
    )
    context = replace(
        context,
        memberships=memberships,
        series=series,
        stock=replace(context.stock, targets=targets),
    )
    rows = _candidate(context, "SYN-pooled")
    values = sorted(Decimal(r["reference_net_qar"]) for r in rows)
    assert values[1:3] == [3000, 3000]
    assert len(rows) == len(persons)
    assert {r["person_id"] for r in rows} == set(persons)


def test_wages_declared_format_bound_to_stock(tmp_path):
    kwargs = fixture(tmp_path)
    kwargs["declared"] = replace(kwargs["declared"], sha256="b" * 64)
    with pytest.raises(WorldRefusal, match=r"^PAY_DECLARED_FORMAT$"):
        build(kwargs)


@given(st.integers(1, 1000000), st.sampled_from(["1", "0.1", "0.01"]))
def test_wages_floor_and_quantum_property(cents, quantum):
    floor = Fraction(1000)
    value = money(max(Fraction(cents, 100), floor), Decimal(quantum))
    assert value >= 1000
    assert (Fraction(value) / Fraction(quantum)).denominator == 1


@given(
    st.permutations(
        [
            "person_id",
            "establishment_id",
            "coverage_class",
            "origin",
            "generator_name",
            "generator_version",
        ]
    )
)
def test_wages_serialization_ignores_mapping_order(order):
    from eii_custodian.worldgen.wages.reference import COVERAGE, _csv

    row = {
        "person_id": "SYN-P-ABCDEFGHJK",
        "establishment_id": "SYN-E-ABCDEFGH",
        "coverage_class": "covered_private",
        "origin": "synthetic",
        "generator_name": "worldgen.wages",
        "generator_version": "a2.v1",
    }
    assert _csv(({k: row[k] for k in order},), COVERAGE) == _csv((row,), COVERAGE)


def test_wages_overlapping_mean_margins_remeasured_in_fixed_order():
    from eii_custodian.worldgen.wages.levels import apply_means, remeasure_means

    values, selection, admissions, memberships = mean_case()
    second = replace(
        admissions[0], category="syn_second", dimension="activity", members=("B",)
    )
    anchor = replace(
        selection.anchors[0],
        activity="syn_second",
        group="syn_second",
        value=Fraction(12000),
    )
    selection = replace(selection, anchors=(*selection.anchors, anchor))
    memberships["syn_b"] = ("1", "B", "micro")
    apply_means(values, selection, (second, *admissions), memberships)
    assert remeasure_means(values, (*admissions, second), memberships) == (8000, 12000)
    assert values["syn_a"]["basic"] == 1000
    assert values["syn_b"]["basic"] == 2000


@pytest.mark.parametrize("column", ["nationality_group", "age", "sex"])
@pytest.mark.parametrize(
    "table", ["december_coverage.csv", "december_pay_reference.csv"]
)
def test_wages_forbidden_attributes(tmp_path, column, table):
    from eii_custodian.worldgen.wages.reference import read_reference

    kwargs = fixture(tmp_path)
    build(kwargs)

    def mutate(rows, headers):
        headers.append(column)
        for row in rows:
            row[column] = "SYN-forbidden"

    rewrite_csv(kwargs["destination"], table, mutate)
    with pytest.raises(WorldRefusal, match=r"^PAY_SCHEMA$"):
        read_reference(
            kwargs["destination"],
            **{k: v for k, v in kwargs.items() if k not in ("destination", "seed")},
        )


@pytest.mark.parametrize("basis,public_mean", [("basic", 5000), ("net", 4300)])
def test_wages_public_mean_reaches_written_reference(tmp_path, basis, public_mean):
    from custodian.tests.test_calibration_selection import _approved, _offer

    kwargs = fixture(tmp_path)
    build(kwargs)
    _, _, admissions, _ = mean_case()
    adjusted = {
        **kwargs,
        "destination": tmp_path / "public-mean-pay",
        "offers": (
            _offer(
                "wage_occ",
                "monthly_average_wage",
                (
                    {
                        "year": "2025-12",
                        "gender": "total",
                        "lnw": "total",
                        "occupation": "syn_category",
                        "lmhn": "syn_category",
                        "paid_employment_workers": 4,
                        "monthly_average_wage_qr": Decimal(public_mean),
                    },
                ),
                population="covered_private",
                period="2025-12",
                cache=tmp_path / "public",
            ),
        ),
        "resolution": _approved(tmp_path),
        "mean_admissions": (replace(admissions[0], basis=basis),),
    }
    build(adjusted)
    written = []
    for folder in (kwargs["destination"], adjusted["destination"]):
        rows = list(
            csv.DictReader(
                io.StringIO((folder / "december_pay_reference.csv").read_text())
            )
        )
        assert len(rows) == 4
        written.append(
            {
                b: [Fraction(row[f"reference_{b}_qar"]) for row in rows]
                for b in ("basic", "net")
            }
        )
    plain, admitted = written
    assert admitted[basis] != plain[basis]
    if basis == "basic":
        assert abs(sum(admitted["basic"]) / 4 - public_mean) <= Fraction(1, 200)
        assert sum(admitted["basic"]) != sum(plain["basic"])
        assert min(admitted["basic"]) > 1000
        assert min(plain["basic"]) == 1000
        assert admitted["net"] == plain["net"]
    else:
        assert admitted["basic"] == plain["basic"]
        # Exact-cell median repair runs last and can move the admitted net mean.
        assert exact_median(admitted["net"]) == Fraction(3000)
