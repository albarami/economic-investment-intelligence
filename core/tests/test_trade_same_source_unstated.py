"""Invented same-source sums; no currency conversion or absent-cell filling."""

import hashlib
import json
from dataclasses import asdict, replace
from fractions import Fraction

import pytest
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_core.calc import trade_reconciliation as tr

from .test_trade_reconciliation import figure


def monthly_rows(presence=(7,) * 12, values=None):
    return tuple(
        replace(
            figure(),
            input_id=f"invented-line-{line}-month-{month:02}",
            product_scope=f"invented-line-{line}",
            periods=(f"2020-{month:02}",),
            value=str(values[(month - 1) * 3 + line]) if values else "0.25",
        )
        for month, mask in enumerate(presence, 1)
        for line in range(3)
        if mask & (1 << line)
    )


def chapters(rows):
    return {
        r.input_id: "invented-chapter-b"
        if r.product_scope == "invented-line-2"
        else "invented-chapter-a"
        for r in rows
    }


def prepare(rows):
    return tr.comparison_figures(rows, chapters=chapters(rows))


def scope_row(prepared, scope="TOTAL"):
    return next(r for r in prepared if r.product_scope == scope)


def pairs(prepared, scopes=("TOTAL",)):
    return tr.all_pairs(
        prepared,
        (("invented-source", "reporter"), ("invented-other", "mirror")),
        ("invented-partner",),
        (2020,),
        ("import",),
        scopes,
    )


def snapshot(rows):
    prepared = prepare(rows)
    body = {
        "figures": [asdict(r) for r in prepared],
        "pairs": [asdict(p) for p in pairs(prepared)],
        "gap_reasons": prepared.gap_reasons,
    }
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def mixed_rows():
    rows = monthly_rows((2,) * 12)
    return (replace(monthly_rows((1,))[0], periods=("2020",)), *rows)


@pytest.mark.parametrize("field", ["valuation_basis", "hs_revision"])
@pytest.mark.parametrize("word", ["not stated by the source", "unknown", "", "pending"])
def test_n1_uniform_unstated_annual(field, word):
    rows = tuple(replace(r, **{field: word}) for r in monthly_rows((1,) * 12))
    result = tr.annual_trade_sum(rows, output_id="invented-annual")
    assert Fraction(result.value) == sum((Fraction(r.value) for r in rows), Fraction())
    assert getattr(result, field) == word
    assert result.periods == ("2020",)


@pytest.mark.parametrize("field", ["valuation_basis", "hs_revision"])
@pytest.mark.parametrize(
    "first,last",
    [("invented-known", "unknown"), ("unknown", "not stated by the source")],
)
@pytest.mark.parametrize("kind", ["annual", "scope"])
def test_n2_differing_unstated_refuses(field, first, last, kind):
    rows = monthly_rows((1,) * 12) if kind == "annual" else monthly_rows((7,))
    rows = tuple(replace(r, **{field: first}) for r in rows)
    rows = (*rows[:-1], replace(rows[-1], **{field: last}))
    with pytest.raises(ValueError, match=rf"^{kind}_compatibility$"):
        if kind == "annual":
            tr.annual_trade_sum(rows, output_id="invented-annual")
        else:
            tr.scope_trade_sum(
                rows, output_id="invented-scope", scope="TOTAL", chapters=chapters(rows)
            )


@pytest.mark.parametrize(
    "field", ["currency", "unit", "scale", "classification", "coverage_key"]
)
@pytest.mark.parametrize("kind", ["annual", "scope"])
def test_n3_other_unknown_refuses(field, kind):
    rows = monthly_rows((1,) * 12) if kind == "annual" else monthly_rows((7,))
    rows = tuple(replace(r, **{field: "unknown"}) for r in rows)
    with pytest.raises(ValueError, match=rf"^{kind}_compatibility$"):
        if kind == "annual":
            tr.annual_trade_sum(rows, output_id="invented-annual")
        else:
            tr.scope_trade_sum(
                rows, output_id="invented-scope", scope="TOTAL", chapters=chapters(rows)
            )


def test_n4_unknown_between_sources_is_still_mismatch():
    rows = tuple(replace(r, valuation_basis="unknown") for r in monthly_rows())
    other = tuple(
        replace(
            r,
            input_id="invented-other:" + r.input_id,
            source_id="invented-other",
            role="mirror",
        )
        for r in rows
    )
    prepared = prepare(rows + other)
    pair = pairs(prepared)[0]
    assert pair.left_input_id is not None and pair.right_input_id is not None
    assert scope_row(prepared).value is not None
    assert pair.gap is None
    assert "valuation_basis" in pair.mismatch_codes


def test_n5_sparse_total_exact_leaf_lineage():
    # Three leaves have three, seven and twelve published months respectively.
    rows = monthly_rows(
        (7,) * 3 + (6,) * 4 + (4,) * 5, tuple(f"{i}.125" for i in range(36))
    )
    total = scope_row(prepare(rows))
    assert total.value is not None
    assert Fraction(total.value) == sum((Fraction(r.value) for r in rows), Fraction())
    assert total.periods == ("2020",)
    assert set(total.lineage) == {r.input_id for r in rows}
    assert len(total.lineage) == len(rows)


def test_n5_lineage_guard_withholds_corrupt_sum(monkeypatch):
    original = tr.scope_trade_sum

    def corrupt(*args, **kwargs):
        result = original(*args, **kwargs)
        return (
            replace(result, lineage=result.lineage[:-1])
            if len(result.lineage) > 1
            else result
        )

    monkeypatch.setattr(tr, "scope_trade_sum", corrupt)
    rows = monthly_rows((7,) * 3 + (6,) * 4 + (4,) * 5)
    prepared = prepare(rows)
    assert scope_row(prepared).value is None
    assert "incomplete_calendar" in pairs(prepared)[0].mismatch_codes


@pytest.mark.parametrize("case", ["duplicate_id", "duplicate_cell", "unknown_scope"])
def test_n5_month_first_keeps_leaf_refusals(case):
    rows = monthly_rows()
    change = (
        {"input_id": rows[0].input_id}
        if case == "duplicate_id"
        else {"periods": rows[-4].periods}
        if case == "duplicate_cell"
        else {"product_scope": "unknown"}
    )
    rows = (*rows[:-1], replace(rows[-1], **change))
    prepared = prepare(rows)
    assert scope_row(prepared).value is None
    assert "scope_compatibility" in pairs(prepared)[0].mismatch_codes


def test_n6_missing_whole_month_withholds_scope():
    prepared = prepare(monthly_rows((7,) * 11))
    total = scope_row(prepared)
    assert total.value is None
    assert dict(prepared.gap_reasons)[total.input_id] == "incomplete_calendar"
    pair = pairs(prepared)[0]
    assert "incomplete_calendar" in pair.mismatch_codes
    assert pair.gap is None


def test_n7_month_first_chapters():
    rows = monthly_rows((7,) * 3 + (6,) * 4 + (2,) * 5)
    prepared = prepare(rows)
    complete = scope_row(prepared, "invented-chapter-a")
    withheld = scope_row(prepared, "invented-chapter-b")
    selected = tuple(
        r for r in rows if chapters(rows)[r.input_id] == complete.product_scope
    )
    assert complete.value is not None
    assert Fraction(complete.value) == sum(
        (Fraction(r.value) for r in selected), Fraction()
    )
    assert set(complete.lineage) == {r.input_id for r in selected}
    assert len(complete.lineage) == len(selected)
    assert withheld.value is None
    assert dict(prepared.gap_reasons)[withheld.input_id] == "incomplete_calendar"


def test_n8_mixed_group_base_output():
    assert (
        snapshot(mixed_rows())
        == "3700b3498b96af505110cf7de36ff0415984a5b431c8e880456f5e4749f8104c"
    )


@settings(deadline=None)
@example(presence=(7,) * 3 + (6,) * 4 + (4,) * 5, values=("0.125",) * 36)
@example(presence=(7,) * 11 + (0,), values=("-0.25",) * 36)
@given(
    presence=st.lists(st.integers(0, 7), min_size=12, max_size=12)
    .filter(any)
    .map(tuple),
    values=st.lists(
        st.integers(-1000, 1000).map(lambda n: f"{n}.125"), min_size=36, max_size=36
    ).map(tuple),
)
def test_n9_sparse_month_property(presence, values):
    rows = monthly_rows(presence, values)
    total = scope_row(prepare(rows))
    if all(presence):
        assert total.value is not None
        assert Fraction(total.value) == sum(
            (Fraction(r.value) for r in rows), Fraction()
        )
        assert set(total.lineage) == {r.input_id for r in rows}
        assert len(total.lineage) == len(rows)
    else:
        assert total.value is None


def test_n10_complete_calendar_base_output():
    assert (
        snapshot(monthly_rows())
        == "f23fd3e3dde05d0d022e1589bbb30e54b916559e37825bc9169027d963e62e06"
    )
