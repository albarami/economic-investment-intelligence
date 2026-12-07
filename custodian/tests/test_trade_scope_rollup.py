"""Invented leaf binding, complete row accounting and exact scope roll-up."""

from collections import Counter
from dataclasses import replace

import pytest
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.publicdata import trade_expansion as te
from eii_custodian.publicdata import trade_reconciliation as tr

from . import test_trade_expansion_native as f


def directive_inputs():
    mapping, native = f.complete_native()
    mapping["scopes"] = ["TOTAL", "pending:all_present_hs2"]
    baci = native[f.KEYS[3]]
    native[f.KEYS[3]] = replace(
        baci,
        trade=(
            *baci.trade,
            f.trade("X00", "X01"),
            f.trade("X02"),
            replace(f.trade(), year=2019),
            f.trade(code="TOTAL"),
        ),
    )
    return mapping, native


def test_directive_roundtrip(tmp_path, monkeypatch):
    mapping, native = directive_inputs()
    selected = f.prepare(mapping, native)
    f.install_readers(monkeypatch, native)
    digest = tr.build_reconciliation(
        tmp_path, selected, comtrade_policy=f.invented_policy()
    )
    result = tr.read_reconciliation(
        tmp_path, digest, comtrade_policy=f.invented_policy()
    )
    baci_pairs = [p for p in result.comparisons if p.right_role == "baci"]
    assert {p.scope for p in baci_pairs} == {"01", "TOTAL"}
    assert all(
        p.right_input_id is not None
        for p in baci_pairs
        if p.partner == "FRA" and p.year == 2020
    )
    calculated = [
        i.figure
        for i in result.inputs
        if i.figure.figure_kind == "calculated" and i.figure.role == "baci"
    ]
    assert {r.product_scope for r in calculated} == {"01", "TOTAL"}
    for row in calculated:
        assert row.lineage == (f"cepii_baci:baci:{0 if row.year == 2020 else 1}",)
    assert {(e.row_key, e.reason) for e in selected.exclusions} == {
        ("2", "flow_not_selected"),
        ("3", "partner_not_selected"),
        ("4", "year_not_selected"),
        ("5", "published_aggregate"),
    }
    assert result.manifest["owner_report"]["excluded_counts"] == [
        {"source_id": "cepii_baci", "role": "baci", "reason": reason, "count": 1}
        for reason in sorted({e.reason for e in selected.exclusions})
    ]
    keys = [
        (b.source_id, b.role, b.row_key)
        for b in (*selected.bindings, *selected.exclusions)
    ]
    assert all(n == 1 for n in Counter(keys).values())
    assert len(keys) == 12


def portal_args():
    mapping, native = f.complete_native()
    selected = f.prepare(mapping, native)
    return f.producer_args(selected, "portal")


@pytest.mark.parametrize("field", ["currency", "hs_revision", "unit"])
@pytest.mark.parametrize("case", ["missing_review", "disagreement"])
def test_portal_reviewed_metadata(field, case):
    args = portal_args()
    rows = [f.portal()]
    assert te.portal_bindings(rows, **args)
    if case == "missing_review":
        del args[field]
    else:
        rows[0][field] = "invented-disagreement"
    with pytest.raises(ValueError, match=rf"\Aportal_binding_{field}\Z"):
        te.portal_bindings(rows, **args)


@pytest.mark.parametrize(
    "field,reason",
    [
        ("currency", "binding_currency"),
        ("hs_revision", "binding_revision"),
        ("unit", "binding_unit"),
    ],
)
@pytest.mark.parametrize("case", ["inherit", "missing_review", "disagreement"])
def test_materialize_reviewed_metadata(tmp_path, monkeypatch, field, reason, case):
    mapping, native = f.complete_native()
    selected = f.prepare(mapping, native)
    f.install_readers(monkeypatch, native)
    result = tr._materialize(tmp_path, selected, f.invented_policy())
    assert getattr(result[0].figure, field) == getattr(
        f.reviewed_sources()[f.KEYS[0]], field
    )
    if case == "inherit":
        return
    if case == "missing_review":
        selected = replace(
            selected,
            bindings=(
                replace(selected.bindings[0], **{field: ""}),
                *selected.bindings[1:],
            ),
        )
    else:
        native[f.KEYS[0]][0][field] = "invented-disagreement"
    with pytest.raises(ValueError, match=rf"\A{reason}\Z"):
        tr._materialize(tmp_path, selected, f.invented_policy())


def test_binding_chapter_mismatch():
    mapping, native = directive_inputs()
    mapping["scopes"] = ["TOTAL", "01", "02"]
    selected = f.prepare(mapping, native)
    from dataclasses import asdict

    data = asdict(selected)
    data["bindings"][0]["chapter"] = "02"
    with pytest.raises(ValueError, match=r"\Abinding_chapter\Z"):
        tr.Selection.from_mapping(data)


@pytest.mark.parametrize(
    "case,reason",
    [
        ("missing", "native_row_binding_missing"),
        ("both", "native_row_accounting"),
        ("unused", "unused_exclusion"),
        ("duplicate", "exclusion_schema"),
        ("reason", "exclusion_schema"),
    ],
)
def test_native_accounting(tmp_path, monkeypatch, case, reason):
    mapping, native = directive_inputs()
    selected = f.prepare(mapping, native)
    f.install_readers(monkeypatch, native)
    assert tr._materialize(tmp_path, selected, f.invented_policy())
    exclusions = list(selected.exclusions)
    if case == "missing":
        exclusions.pop()
    elif case == "both":
        b = selected.bindings[0]
        exclusions.append(
            tr.Exclusion(b.source_id, b.role, b.row_key, "partner_not_selected")
        )
    elif case == "unused":
        exclusions.append(replace(exclusions[0], row_key="invented-unused"))
    elif case == "duplicate":
        exclusions.append(exclusions[0])
    else:
        exclusions[0] = replace(exclusions[0], reason="invented-reason")
    with pytest.raises(ValueError, match=rf"\A{reason}\Z"):
        tr._materialize(
            tmp_path,
            replace(selected, exclusions=tuple(exclusions)),
            f.invented_policy(),
        )


@pytest.mark.parametrize(
    "case",
    [
        "duplicate",
        "reason",
        "source",
        "row_key",
        "reason_type",
        "source_type",
        "row_type",
    ],
)
def test_exclusion_schema(case):
    from dataclasses import asdict

    mapping, native = directive_inputs()
    data = asdict(f.prepare(mapping, native))
    if case == "duplicate":
        data["exclusions"] = (*data["exclusions"], data["exclusions"][0])
    elif case.endswith("_type"):
        field = {
            "reason_type": "reason",
            "source_type": "source_id",
            "row_type": "row_key",
        }[case]
        data["exclusions"][0][field] = []
    else:
        data["exclusions"][0][
            {"reason": "reason", "source": "source_id", "row_key": "row_key"}[case]
        ] = "" if case == "row_key" else "invented-invalid"
    with pytest.raises(ValueError, match=r"\Aexclusion_schema\Z"):
        tr.Selection.from_mapping(data)


def test_reference_coverage():
    mapping, native = f.complete_native()
    assert f.prepare(mapping, native)
    with pytest.raises(ValueError, match=r"\Aactivation_country\Z"):
        f.prepare(mapping, native, reference_iso3=frozenset({"FRA"}))


def test_null_origin():
    args = portal_args()
    assert te.portal_bindings([f.portal()], **args)
    result = te.portal_bindings([f.portal(None)], **args)
    assert result == ()
    assert result.exclusions == (
        tr.Exclusion("cus_imp_2025", "portal", "0", "origin_not_attributed"),
    )


@given(st.integers(min_value=1, max_value=20))
def test_exclusion_counts(n):
    rows = [f.portal("ITA") for _ in range(n)]
    result = te.portal_bindings(rows, **portal_args())
    assert result == ()
    assert [(e.source_id, e.role, e.row_key, e.reason) for e in result.exclusions] == [
        ("cus_imp_2025", "portal", str(i), "partner_not_selected") for i in range(n)
    ]
    assert result.counts == [
        {
            "source_id": "cus_imp_2025",
            "role": "portal",
            "reason": "partner_not_selected",
            "count": n,
        }
    ]


def test_portal_and_comtrade_exclusions():
    args = portal_args()
    rows = [
        f.portal(),
        {**f.portal(), "period": "2019-01"},
        f.portal("ITA"),
        {**f.portal(), "tariff_code": "TOTAL"},
    ]
    args.update(scopes=("01", "TOTAL"), chapter_shape=replace(f.SHAPE, leaf_length=12))
    portal = te.portal_bindings(rows, **args)
    assert len(portal) == 1
    assert [(e.row_key, e.reason) for e in portal.exclusions] == [
        ("1", "year_not_selected"),
        ("2", "partner_not_selected"),
        ("3", "published_aggregate"),
    ]
    mapping, native = f.complete_native()
    selected = f.prepare(mapping, native)
    args = f.producer_args(selected, "reporter")
    args.update(scopes=("01", "TOTAL"), chapter_shape=f.SHAPE)
    rows = [
        f.comtrade(),
        f.comtrade(period="2019"),
        f.comtrade(partner_code="X02"),
        f.comtrade(product_code="TOTAL"),
    ]
    args["partners"] = ("FRA",)
    comtrade = te.comtrade_bindings(rows, **args)
    assert len(comtrade) == 1
    assert [(e.row_key, e.reason) for e in comtrade.exclusions] == [
        ("1", "year_not_selected"),
        ("2", "partner_not_selected"),
        ("3", "published_aggregate"),
    ]


@pytest.mark.parametrize("field", ["partners", "years", "scopes"])
def test_empty_baci_selection(field):
    from .test_trade_expansion import arguments, invented_release

    args = arguments()
    assert te.baci_bindings(invented_release(), **args)
    args[field] = ()
    with pytest.raises(ValueError, match=r"\Abaci_binding_outside_selection\Z"):
        te.baci_bindings(invented_release(), **args)


def test_unrelated_baci_target():
    from .test_trade_expansion import arguments, invented_release

    rows = invented_release()
    assert te.baci_bindings(rows, **arguments())
    rows = replace(
        rows, trade=(replace(rows.trade[0], importer_code="invented-other"),)
    )
    with pytest.raises(ValueError, match=r"\Abaci_row_outside_target\Z"):
        te.baci_bindings(rows, **arguments())


@pytest.mark.parametrize("role", ["portal", "reporter"])
def test_flow_exclusion(role):
    mapping, native = f.complete_native()
    selected = f.prepare(mapping, native)
    args = f.producer_args(selected, role)
    args["flows"] = ("export",)
    producer = te.portal_bindings if role == "portal" else te.comtrade_bindings
    rows = [f.portal()] if role == "portal" else [f.comtrade()]
    output = producer(rows, **args)
    assert output == ()
    assert len(output.exclusions) == 1
    assert output.exclusions[0].reason == "flow_not_selected"
    assert output.exclusions[0].row_key == "0"
    assert output.counts[0]["count"] == 1


def test_mixed_explicit_leaf_and_chapter():
    mapping, native = directive_inputs()
    mapping["scopes"] = ["TOTAL", "01", "010101"]
    selected = f.prepare(mapping, native)
    assert all(b.chapter == "01" for b in selected.bindings)


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("chapter_length", 3, "binding_chapter"),
        ("leaf_length", 5, "activation_product"),
    ],
)
def test_binding_retains_source_shape(field, value, reason):
    from dataclasses import asdict

    mapping, native = directive_inputs()
    selected = f.prepare(mapping, native)
    data = asdict(selected)
    data["bindings"][0][field] = value
    with pytest.raises(ValueError, match=rf"\A{reason}\Z"):
        tr.Selection.from_mapping(data)


def test_known_baci_scope_values_reach_pairs(tmp_path, monkeypatch):
    mapping, native = f.complete_native()
    mapping["inputs"] = [
        item for item in mapping["inputs"] if item["role"] in {"portal", "baci"}
    ]
    mapping["scopes"] = ["TOTAL", "pending:all_present_hs2"]
    baci = native[f.KEYS[3]]
    leaves = tuple(replace(row, valuation_basis="invented-basis") for row in baci.trade)
    native[f.KEYS[3]] = replace(
        baci, trade=(*leaves, *(replace(row, hs_code="020101") for row in leaves))
    )
    selected = f.prepare(mapping, native)
    f.install_readers(monkeypatch, native)
    digest = tr.build_reconciliation(tmp_path, selected)
    result = tr.read_reconciliation(tmp_path, digest)
    totals = [
        item.figure
        for item in result.inputs
        if item.figure.role == "baci" and item.figure.product_scope == "TOTAL"
    ]
    assert len(totals) == 2
    assert all(row.value == "2" for row in totals)
    assert {row.lineage for row in totals} == {
        ("cepii_baci:baci:0", "cepii_baci:baci:2"),
        ("cepii_baci:baci:1", "cepii_baci:baci:3"),
    }
    by_id = {row.input_id: row for row in totals}
    pairs = [
        p
        for p in result.comparisons
        if p.scope == "TOTAL" and (p.partner, p.year) in {("FRA", 2020), ("DEU", 2021)}
    ]
    assert len(pairs) == 2
    assert all(by_id[p.right_input_id].value == "2" for p in pairs)


def test_unselected_flow_dictionary_refusal():
    rows = f.release(f.trade("X00", "X01"))
    from .test_trade_expansion import arguments

    args = arguments()
    args.update(
        target_code="X00", flows=("import",), partners=("FRA",), scopes=("010101",)
    )
    assert te.baci_bindings(rows, **args).exclusions[0].reason == "flow_not_selected"
    rows = replace(
        rows, country=tuple(c for c in rows.country if c.country_code != "X01")
    )
    with pytest.raises(ValueError, match=r"\Abaci_partner_not_in_dictionary\Z"):
        te.baci_bindings(rows, **args)
