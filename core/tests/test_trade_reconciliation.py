"""Invented trade figures, exact gaps and compatibility refusals."""

from dataclasses import replace

import pytest


def figure():
    from eii_core.calc.trade_reconciliation import TradeFigure

    return TradeFigure(
        input_id="invented-left",
        source_id="invented-source",
        source_version="invented-v1",
        role="reporter",
        partner="invented-partner",
        flow="import",
        year=2020,
        periods=("2020",),
        classification="invented-class",
        hs_revision="invented-revision",
        product_scope="invented-scope",
        coverage_key="invented-complete",
        currency="invented-currency",
        unit="invented-unit",
        scale="invented-scale",
        valuation_basis="invented-basis",
        value="12.25",
        lineage=("invented-receipt-row",),
    )


def test_mixed_valuation_refuses_gap():
    from eii_core.calc.trade_reconciliation import compare_trade_sources

    left = figure()
    result = compare_trade_sources(
        left, replace(left, input_id="invented-right", valuation_basis="other")
    )
    assert result.gap is None
    assert "valuation_basis" in result.mismatch_codes


def test_exact_gap():
    from eii_core.calc.trade_reconciliation import compare_trade_sources

    left = figure()
    result = compare_trade_sources(
        left, replace(left, input_id="invented-right", value="17.5")
    )
    assert result.gap == "5.25"


@pytest.mark.parametrize(
    "field",
    [
        "partner",
        "flow",
        "year",
        "periods",
        "classification",
        "hs_revision",
        "product_scope",
        "coverage_key",
        "currency",
        "unit",
        "scale",
        "valuation_basis",
    ],
)
def test_each_mismatch(field):
    from eii_core.calc.trade_reconciliation import compare_trade_sources

    left = figure()
    value = (
        2021
        if field == "year"
        else ("2021",)
        if field == "periods"
        else "invented-other"
    )
    result = compare_trade_sources(
        left, replace(left, input_id="invented-right", **{field: value})
    )
    assert result.gap is None
    assert field in result.mismatch_codes


def test_missing_not_zero_and_unknown_not_equal():
    from eii_core.calc.trade_reconciliation import compare_trade_sources

    assert compare_trade_sources(figure(), None).gap is None
    left = replace(figure(), valuation_basis="unknown")
    assert (
        compare_trade_sources(left, replace(left, input_id="invented-right")).gap
        is None
    )


def test_annual_sum_exact_complete_and_incomplete():
    from eii_core.calc.trade_reconciliation import annual_trade_sum

    items = tuple(
        replace(
            figure(),
            input_id=f"invented-{month}",
            periods=(f"2020-{month:02}",),
            value="0.1",
        )
        for month in range(1, 13)
    )
    result = annual_trade_sum(items, output_id="invented-annual")
    assert result.value == "1.2"
    assert result.figure_kind == "calculated"
    assert len(result.lineage) == 12
    with pytest.raises(ValueError, match="annual_coverage"):
        annual_trade_sum(items[:-1], output_id="invented-annual")
    with pytest.raises(ValueError, match="annual_coverage"):
        annual_trade_sum((*items, items[0]), output_id="invented-annual")


def test_all_pair_annual_inputs_resolve():
    from eii_core.calc.trade_reconciliation import all_pairs, comparison_figures

    rows = tuple(
        replace(
            figure(), input_id=f"invented-{m}", periods=(f"2020-{m:02}",), value="0.1"
        )
        for m in range(1, 13)
    )
    prepared = comparison_figures(rows)
    assert len(prepared) == 13
    assert prepared[-1].value == "1.2"
    result = all_pairs(
        prepared,
        (("invented-source", "reporter"), ("invented-other", "mirror")),
        ("invented-partner",),
        (2020,),
        ("import",),
        ("invented-scope",),
    )
    assert result[0].left_input_id in {r.input_id for r in prepared}
    assert len(comparison_figures(rows[:-1])) == 11


def test_all_pairs_incomplete_calendar_is_explicit():
    from eii_core.calc.trade_reconciliation import all_pairs

    rows = (replace(figure(), periods=("2020-01",)),)
    result = all_pairs(
        rows,
        (("invented-source", "reporter"), ("invented-other", "mirror")),
        ("invented-partner",),
        (2020,),
        ("import",),
        ("invented-scope",),
    )
    assert "incomplete_calendar" in result[0].mismatch_codes


@pytest.mark.parametrize("value", ["12,5", "1e5", "+1", ".5", "1.", "", 1])
def test_decimal_format_plant(value):
    from eii_core.calc.trade_reconciliation import compare_trade_sources

    assert compare_trade_sources(figure(), figure()).gap == "0"
    with pytest.raises(ValueError, match=r"^decimal_format$"):
        compare_trade_sources(figure(), replace(figure(), value=value))


def test_nonterminating_plant():
    from fractions import Fraction

    from eii_core.calc.trade_reconciliation import _text

    assert _text(Fraction(1, 2)) == "0.5"
    with pytest.raises(ValueError, match=r"^nonterminating$"):
        _text(Fraction(1, 3))


@pytest.mark.parametrize("side", ["left", "right"])
def test_lineage_plant(side):
    from eii_core.calc.trade_reconciliation import compare_trade_sources

    rows = [figure(), figure()]
    assert compare_trade_sources(*rows).gap == "0"
    rows[0 if side == "left" else 1] = replace(figure(), lineage=())
    with pytest.raises(ValueError, match=r"^lineage_missing$"):
        compare_trade_sources(*rows)


@pytest.mark.parametrize("side", ["left", "right"])
def test_source_missing_plant(side):
    from eii_core.calc.trade_reconciliation import compare_trade_sources

    rows = [figure(), figure()]
    assert compare_trade_sources(*rows).gap == "0"
    rows[0 if side == "left" else 1] = replace(figure(), value=None)
    result = compare_trade_sources(*rows)
    assert result.mismatch_codes == ("source_missing",)
    assert result.gap is None


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("currency", "invented-other", "annual_compatibility"),
        ("currency", "unknown", "annual_compatibility"),
        ("value", None, "annual_coverage"),
        ("figure_kind", "calculated", "annual_coverage"),
        ("lineage", (), "annual_coverage"),
    ],
    ids=["currency", "unknown", "missing", "calculated", "lineage"],
)
def test_annual_row_plants(field, value, reason):
    from eii_core.calc.trade_reconciliation import annual_trade_sum

    rows = [
        replace(
            figure(), input_id=f"invented-{m}", periods=(f"2020-{m:02}",), value="0.1"
        )
        for m in range(1, 13)
    ]
    assert annual_trade_sum(tuple(rows), output_id="invented-annual").value == "1.2"
    rows[-1] = replace(rows[-1], **{field: value})
    with pytest.raises(ValueError, match=rf"^{reason}$"):
        annual_trade_sum(tuple(rows), output_id="invented-annual")


@pytest.mark.parametrize("currency", ["", "unknown"])
def test_annual_unknown_currency(currency):
    from eii_core.calc.trade_reconciliation import annual_trade_sum

    rows = tuple(
        replace(
            figure(), input_id=f"invented-{m}", periods=(f"2020-{m:02}",), value="0.1"
        )
        for m in range(1, 13)
    )
    assert annual_trade_sum(rows, output_id="invented-annual").value == "1.2"
    with pytest.raises(ValueError, match=r"^annual_compatibility$"):
        annual_trade_sum(
            tuple(replace(row, currency=currency) for row in rows),
            output_id="invented-annual",
        )


# Scope roll-up keeps exact native units and a complete leaf lineage.


def scope_leaves():
    return tuple(
        replace(
            figure(), input_id=f"invented-leaf-{i}", product_scope=code, value=value
        )
        for i, (code, value) in enumerate(
            (("010101", "0.1"), ("010102", "0.2"), ("020101", "0.4"))
        )
    )


def test_scope_rollup_exact_total_and_lineage():
    from eii_core.calc.trade_reconciliation import comparison_figures

    leaves = scope_leaves()
    result = comparison_figures(
        leaves, chapters={r.input_id: r.product_scope[:2] for r in leaves}
    )
    calculated = {r.product_scope: r for r in result if r.figure_kind == "calculated"}
    assert {scope: r.value for scope, r in calculated.items()} == {
        "01": "0.3",
        "02": "0.4",
        "TOTAL": "0.7",
    }
    assert calculated["TOTAL"].lineage == tuple(r.input_id for r in leaves)
    assert calculated["01"].lineage == tuple(r.input_id for r in leaves[:2])
    assert calculated["02"].lineage == (leaves[2].input_id,)
    assert all(
        r.unit == "invented-unit" and r.currency == "invented-currency"
        for r in calculated.values()
    )


@pytest.mark.parametrize(
    "field",
    [
        "partner",
        "flow",
        "year",
        "periods",
        "classification",
        "hs_revision",
        "coverage_key",
        "currency",
        "unit",
        "scale",
        "valuation_basis",
        "source_id",
        "source_version",
        "role",
    ],
)
@pytest.mark.parametrize("case", ["mismatch", "unknown"])
def test_scope_compatibility(field, case):
    from eii_core.calc.trade_reconciliation import scope_trade_sum

    rows = scope_leaves()
    chapters = {r.input_id: r.product_scope[:2] for r in rows}
    assert (
        scope_trade_sum(
            rows, output_id="invented-total", scope="TOTAL", chapters=chapters
        ).value
        == "0.7"
    )
    if case == "unknown":
        # Numeric/tuple fields have no UNKNOWN string sentinel; test their mismatch.
        if field == "year":
            changed = (replace(rows[0], year=2021), *rows[1:])
        elif field == "periods":
            changed = (replace(rows[0], periods=("2021",)), *rows[1:])
        else:
            changed = tuple(replace(r, **{field: "unknown"}) for r in rows)
    else:
        value = (
            2021
            if field == "year"
            else ("2021",)
            if field == "periods"
            else "invented-other"
        )
        changed = (replace(rows[0], **{field: value}), *rows[1:])
    if case == "unknown" and field in {"hs_revision", "valuation_basis"}:
        result = scope_trade_sum(
            changed, output_id="invented-total", scope="TOTAL", chapters=chapters
        )
        assert result.value == "0.7"
        assert getattr(result, field) == "unknown"
        return
    with pytest.raises(ValueError, match=r"\Ascope_compatibility\Z"):
        scope_trade_sum(
            changed, output_id="invented-total", scope="TOTAL", chapters=chapters
        )


@pytest.mark.parametrize(
    "case,reason",
    [
        ("empty", "scope_coverage"),
        ("duplicate", "scope_coverage"),
        ("missing", "scope_coverage"),
        ("lineage", "scope_coverage"),
        ("overlap", "scope_coverage"),
        ("aggregate", "scope_leaf_required"),
        ("total", "scope_leaf_required"),
        ("unmapped", "scope_leaf_required"),
        ("empty_chapter", "scope_leaf_required"),
        ("wrong_chapter", "scope_leaf_required"),
    ],
)
def test_scope_refusals(case, reason):
    from eii_core.calc.trade_reconciliation import scope_trade_sum

    rows = scope_leaves()
    chapters = {r.input_id: r.product_scope[:2] for r in rows}
    assert scope_trade_sum(
        rows, output_id="invented-total", scope="TOTAL", chapters=chapters
    )
    scope = "TOTAL"
    if case == "empty":
        rows = ()
    elif case == "duplicate":
        rows = (*rows, rows[0])
    elif case in {"missing", "lineage", "aggregate", "total"}:
        changes = (
            {"value": None}
            if case == "missing"
            else {"lineage": ()}
            if case == "lineage"
            else {"product_scope": "01" if case == "aggregate" else "TOTAL"}
        )
        rows = (replace(rows[0], **changes), *rows[1:])
    elif case == "overlap":
        rows = tuple(
            replace(r, figure_kind="calculated", lineage=("invented-shared",))
            for r in rows
        )
    elif case == "unmapped":
        chapters.pop(rows[0].input_id)
    elif case == "empty_chapter":
        chapters[rows[0].input_id] = ""
    else:
        scope = "01"
    with pytest.raises(ValueError, match=rf"\A{reason}\Z"):
        scope_trade_sum(
            rows, output_id="invented-total", scope=scope, chapters=chapters
        )


@pytest.mark.parametrize("case", ["complete", "incomplete", "unknown"])
def test_monthly_leaf_then_scope(case):
    from eii_core.calc.trade_reconciliation import all_pairs, comparison_figures

    rows = tuple(
        replace(
            r, input_id=f"{r.input_id}-month-{month}", periods=(f"2020-{month:02}",)
        )
        for r in scope_leaves()
        for month in range(1, 13)
    )
    if case == "incomplete":
        rows = rows[:-1]
    elif case == "unknown":
        rows = tuple(replace(r, hs_revision="unknown") for r in rows)
    result = comparison_figures(
        rows, chapters={r.input_id: r.product_scope[:2] for r in rows}
    )
    totals = [r for r in result if r.product_scope == "TOTAL"]
    assert len(totals) == 1
    total = totals[0]
    if case in {"complete", "unknown"}:
        assert total.value == "8.4"
        assert total.periods == ("2020",)
        assert set(total.lineage) == {r.input_id for r in rows}
        assert len(total.lineage) == len(rows)
    if case == "incomplete":
        from fractions import Fraction

        assert total.value is not None
        assert Fraction(total.value) == sum(
            (Fraction(r.value) for r in rows), Fraction()
        )
        assert total.periods == ("2020",)
        assert set(total.lineage) == {r.input_id for r in rows}
        assert len(total.lineage) == len(rows)
        chapter = next(r for r in result if r.product_scope == "02")
        assert chapter.value is None
        pairs = all_pairs(
            result,
            (("invented-source", "reporter"), ("invented-other", "mirror")),
            ("invented-partner",),
            (2020,),
            ("import",),
            ("TOTAL", "02"),
        )
        assert "incomplete_calendar" not in pairs[0].mismatch_codes
        assert "missing_side" in pairs[0].mismatch_codes
        assert "incomplete_calendar" in pairs[1].mismatch_codes
    elif case == "unknown":
        assert total.hs_revision == "unknown"
        pairs = all_pairs(
            (
                *result,
                replace(
                    total,
                    input_id="invented-other-total",
                    source_id="invented-other",
                    role="mirror",
                ),
            ),
            (("invented-source", "reporter"), ("invented-other", "mirror")),
            ("invented-partner",),
            (2020,),
            ("import",),
            ("TOTAL",),
        )
        assert "hs_revision" in pairs[0].mismatch_codes
        assert pairs[0].gap is None


def test_scope_permutation_property():
    from hypothesis import given
    from hypothesis import strategies as st

    from eii_core.calc.trade_reconciliation import comparison_figures

    leaves = scope_leaves()
    chapters = {r.input_id: r.product_scope[:2] for r in leaves}
    expected = {
        r.product_scope: (r.value, r.lineage)
        for r in comparison_figures(leaves, chapters=chapters)
        if r.figure_kind == "calculated"
    }

    @given(st.permutations(leaves))
    def invariant(rows):
        actual = {
            r.product_scope: (r.value, r.lineage)
            for r in comparison_figures(tuple(rows), chapters=chapters)
            if r.figure_kind == "calculated"
        }
        assert actual == expected

    invariant()


def test_scope_never_omits_mixed_calendar_leaf():
    from eii_core.calc.trade_reconciliation import all_pairs, comparison_figures

    leaves = scope_leaves()
    rows = (
        *leaves,
        replace(leaves[0], input_id="invented-extra-month", periods=("2020-01",)),
    )
    result = comparison_figures(
        rows, chapters={r.input_id: r.product_scope[:2] for r in rows}
    )
    total = next(r for r in result if r.product_scope == "TOTAL")
    assert total.value is None
    pairs = all_pairs(
        result,
        (("invented-source", "reporter"), ("invented-other", "mirror")),
        ("invented-partner",),
        (2020,),
        ("import",),
        ("TOTAL",),
    )
    assert pairs[0].mismatch_codes == ("missing_side", "incomplete_calendar")


def test_scope_gap_retains_compatibility_reason():
    from eii_core.calc.trade_reconciliation import all_pairs, comparison_figures

    leaves = scope_leaves()
    rows = (
        leaves[0],
        replace(leaves[1], currency="invented-other-currency"),
        leaves[2],
    )
    result = comparison_figures(
        rows, chapters={r.input_id: r.product_scope[:2] for r in rows}
    )
    total = next(r for r in result if r.product_scope == "TOTAL")
    assert total.value is None
    pairs = all_pairs(
        result,
        (("invented-source", "reporter"), ("invented-other", "mirror")),
        ("invented-partner",),
        (2020,),
        ("import",),
        ("TOTAL",),
    )
    assert pairs[0].mismatch_codes == ("missing_side", "scope_compatibility")
