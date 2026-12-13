"""Cards C22, C30 and C31 on decision 0078's centred bulk-month rule (S3-T11).

Invented, hand-computable fixtures only. C22 and C30 flag cancellations by
C2's own calendar; C31 takes the same rule over the issued series' own
national monthly totals (document 07 card C31, its stated ASSUMPTION).
"""

from decimal import Decimal

import pytest

from eii_core.calc.public_series import (
    C2_CALENDAR,
    bulk_months,
    centred_bulk_months,
    issued_bulk_months,
    month_span,
    span_counts,
)

D = Decimal


def test_month_span_reproduces_the_c2_calendar():
    assert month_span("2015-01", "2025-05") == C2_CALENDAR
    assert month_span("2019-12", "2020-02") == ("2019-12", "2020-01", "2020-02")
    assert month_span("2020-03", "2020-03") == ("2020-03",)


@pytest.mark.parametrize(
    "first,last",
    [
        ("2020-02", "2020-01"),  # reversed
        ("2020-13", "2021-01"),  # no such month
        ("2020-00", "2021-01"),
        ("2020-1", "2021-01"),  # not YYYY-MM
        ("UNDATED", "2021-01"),
        ("2020-01", "UNDATED"),
    ],
)
def test_month_span_refuses_a_malformed_or_reversed_span(first, last):
    with pytest.raises(ValueError, match=r"^invalid month span$"):
        month_span(first, last)


def test_c2_route_is_the_same_rule_as_bulk_months():
    # C22 and C30 read C2's flag: over C2's calendar the general rule and
    # bulk_months agree month for month on an invented series with spikes.
    rows = {month: D(10) for month in C2_CALENDAR}
    rows.update({"2016-04": D(31), "2020-07": D(30), "2024-09": D(95)})
    assert bulk_months(rows) == ("2016-04", "2024-09")
    assert centred_bulk_months(rows, C2_CALENDAR) == bulk_months(rows)


def test_centred_rule_refuses_a_calendar_with_a_gap_or_a_month_outside_it():
    with pytest.raises(ValueError, match=r"^invalid month calendar$"):
        centred_bulk_months({}, ("2020-01", "2020-03"))
    with pytest.raises(ValueError, match=r"^invalid month calendar$"):
        centred_bulk_months({}, ())
    with pytest.raises(ValueError, match=r"^invalid monthly count$"):
        centred_bulk_months({"2020-04": D(1)}, ("2020-01", "2020-02"))
    for value in (D(-1), D("1.5"), D("NaN")):
        with pytest.raises(ValueError):
            centred_bulk_months({"2020-01": value}, ("2020-01", "2020-02"))


def test_issued_rule_windows_on_the_issued_series_own_span():
    # The issued series starts in 2025-03. Its own windows hold 2, 2 and 4
    # (median 2, threshold 6): nothing is bulk. On C2's calendar the four
    # zero months before the start would pull every median to 0, so every
    # month would be flagged: the discriminating case for "own totals".
    issued = {"2025-03": D(2), "2025-04": D(2), "2025-05": D(4)}
    assert issued_bulk_months(issued) == ()
    assert centred_bulk_months(issued, C2_CALENDAR) == ("2025-03", "2025-04", "2025-05")


def test_issued_rule_counts_a_missing_month_inside_its_span_as_zero():
    # Own span 2019-01..2019-04: 2019-02 has no row and counts as zero.
    # Window of 2019-04 holds 1, 0, 1, 4 (median 1, threshold 3): 4 is bulk.
    # Equality is not bulk: with 3 in place of 4, nothing is flagged.
    issued = {"2019-01": D(1), "2019-03": D(1), "2019-04": D(4)}
    assert issued_bulk_months(issued) == ("2019-04",)
    issued["2019-04"] = D(3)
    assert issued_bulk_months(issued) == ()


def test_issued_rule_on_no_rows_flags_nothing_and_refuses_undated():
    assert issued_bulk_months({}) == ()
    with pytest.raises(ValueError, match=r"^invalid month span$"):
        issued_bulk_months({"UNDATED": D(1)})


def test_c22_worked_example_with_and_without_bulk_months():
    # Document 07 card C22 fixture: issues 3, 0, 5 and dated cancellations
    # 2, 4, 1 over three months give 8 issues and 7 cancellations. With the
    # invented middle month flagged bulk, cancellations exclude to 3.
    span = month_span("2020-01", "2020-03")
    issues = {"2020-01": D(3), "2020-02": D(0), "2020-03": D(5)}
    cancellations = {"2020-01": D(2), "2020-02": D(4), "2020-03": D(1)}
    assert span_counts(issues, span, ()) == (D(8), D(8))
    assert span_counts(cancellations, span, ()) == (D(7), D(7))
    assert span_counts(cancellations, span, ("2020-02",)) == (D(7), D(3))


def test_span_counts_sums_only_the_stated_span_and_never_undated_rows():
    span = month_span("2020-02", "2020-03")
    cell = {"2020-01": D(9), "2020-02": D(4), "2020-03": D(1), "2020-04": D(9)}
    # A flag outside the span changes nothing; a missing month counts zero.
    assert span_counts(cell, span, ("2020-01", "2020-04")) == (D(5), D(5))
    assert span_counts({"2020-03": D(1)}, span, ("2020-03",)) == (D(1), D(0))
    with pytest.raises(ValueError, match=r"^invalid monthly count$"):
        span_counts({"UNDATED": D(1)}, span, ())
    for value in (D(-1), D("0.5"), D("Infinity")):
        with pytest.raises(ValueError):
            span_counts({"2020-02": value}, span, ())
    with pytest.raises(ValueError, match=r"^invalid month calendar$"):
        span_counts({}, ("2020-02", "2020-04"), ())


def test_c31_issue_and_cancellation_routes_take_their_own_flags():
    # C31: cancellations exclude C2's national bulk months; issues exclude
    # the bulk months of the issued series' own national totals.
    national_cancelled = {month: D(10) for month in C2_CALENDAR}
    national_cancelled["2024-09"] = D(95)
    national_issued = {month: D(5) for month in month_span("2024-01", "2025-05")}
    national_issued["2024-06"] = D(40)
    year = month_span("2024-01", "2024-12")
    cell_cancelled = {"2024-09": D(6), "2024-10": D(1)}
    cell_issued = {"2024-06": D(3), "2024-07": D(2)}
    assert span_counts(cell_cancelled, year, bulk_months(national_cancelled)) == (
        D(7),
        D(1),
    )
    assert span_counts(cell_issued, year, issued_bulk_months(national_issued)) == (
        D(5),
        D(2),
    )
