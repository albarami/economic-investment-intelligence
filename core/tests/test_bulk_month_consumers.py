"""Cards C22, C30 and C31 on decision 0078's centred bulk-month rule (S3-T11).

Invented, hand-computable fixtures only. C22, C30 and C31 flag cancellations
by C2's own calendar. C31's issues take the same rule on decision 0180's
calendar, January 2015 through May 2025, where a missing month refuses.
"""

from decimal import Decimal

import pytest

from eii_core.calc.public_series import (
    C2_CALENDAR,
    C31_ISSUED_CALENDAR,
    C31_ISSUED_FIRST,
    C31_ISSUED_LAST,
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


SEVEN = ("2020-01", "2020-02", "2020-03", "2020-04", "2020-05", "2020-06", "2020-07")


def test_centred_rule_refuses_a_calendar_with_a_gap_or_a_month_outside_it():
    with pytest.raises(ValueError, match=r"^invalid month calendar$"):
        centred_bulk_months({}, (*SEVEN[:3], *SEVEN[4:], "2020-08"))
    with pytest.raises(ValueError, match=r"^invalid month calendar$"):
        centred_bulk_months({}, ())
    with pytest.raises(ValueError, match=r"^invalid monthly count$"):
        centred_bulk_months({"2020-08": D(1)}, SEVEN)
    with pytest.raises(ValueError, match=r"^invalid monthly count$"):
        centred_bulk_months({"UNDATED": D(1)}, SEVEN)
    for value in (D(-1), D("1.5")):
        with pytest.raises(ValueError, match=r"^invalid monthly count$"):
            centred_bulk_months({"2020-01": value}, SEVEN)
    for value in (D("NaN"), D("Infinity")):
        with pytest.raises(ValueError, match=r"^finite Decimal required$"):
            centred_bulk_months({"2020-01": value}, SEVEN)


def test_centred_rule_refuses_a_calendar_shorter_than_seven_months():
    # Decision 0078 item 1 gives windows of 7 to 13 months; a shorter
    # calendar would need a window rule the pack does not state (F2, the
    # open question of this packet), so it is refused, never guessed.
    with pytest.raises(ValueError, match=r"^short month calendar$"):
        centred_bulk_months({"2020-06": D(4)}, SEVEN[:6])
    rows = {month: D(1) for month in SEVEN}
    rows["2020-07"] = D(4)
    assert centred_bulk_months(rows, SEVEN) == ("2020-07",)
    rows["2020-07"] = D(3)  # equality is not bulk
    assert centred_bulk_months(rows, SEVEN) == ()


def test_a_missing_month_inside_a_stated_calendar_counts_as_zero():
    # Zero-filled, the window holds 0, 0, 0, 0, 2, 2, 7: median 0, so all
    # three months with rows are bulk. Omitting the missing months instead
    # would give median 2 and flag only 7: the case discriminates.
    rows = {"2020-05": D(2), "2020-06": D(2), "2020-07": D(7)}
    assert centred_bulk_months(rows, SEVEN) == ("2020-05", "2020-06", "2020-07")


def full_issued(level: int = 5) -> dict[str, Decimal]:
    """Invented national issue totals for every month of C31's calendar."""
    return {month: D(level) for month in month_span("2015-01", "2025-05")}


def test_c31_issued_calendar_is_the_fixed_inclusive_span():
    # Decision 0180 (a): January 2015 through May 2025 inclusive.
    assert (C31_ISSUED_FIRST, C31_ISSUED_LAST) == ("2015-01", "2025-05")
    assert C31_ISSUED_CALENDAR == month_span("2015-01", "2025-05")
    assert len(C31_ISSUED_CALENDAR) == 125
    assert C31_ISSUED_CALENDAR[0] == "2015-01"
    assert C31_ISSUED_CALENDAR[-1] == "2025-05"


@pytest.mark.parametrize("month", ["2015-01", "2025-05"])
def test_c31_issued_bounds_are_inclusive(month):
    # A spike on either bound is inside the calendar and is flagged.
    totals = full_issued()
    totals[month] = D(16)  # window median 5, threshold 15
    assert issued_bulk_months(totals) == (month,)


@pytest.mark.parametrize("month", ["2014-12", "2025-06"])
def test_c31_issued_months_outside_the_calendar_are_ignored(month):
    # Decision 0180 (a) and (d): a month before the start or after the end
    # never enters a window or a flag, and is not refused.
    # Review rv4 F1: the caller's whole mapping is unchanged, the outside row
    # included; a snapshot of every key is compared, not selected keys.
    totals = full_issued()
    totals[month] = D(999)
    before = dict(totals)
    assert issued_bulk_months(totals) == ()
    assert totals == before
    assert totals[month] == D(999)
    totals["2015-01"] = D(16)
    before = dict(totals)
    assert issued_bulk_months(totals) == ("2015-01",)
    assert totals == before
    assert totals[month] == D(999)


@pytest.mark.parametrize("month", ["2015-01", "2020-06", "2025-05"])
def test_c31_issued_missing_month_is_refused_by_name(month):
    # Decision 0180 (b): a missing calendar month is no data, never zero.
    totals = full_issued()
    del totals[month]
    with pytest.raises(ValueError, match=r"^c31_issued_month_missing$"):
        issued_bulk_months(totals)


@pytest.mark.parametrize(
    "totals",
    [
        {"2025-03": D(2), "2025-04": D(2), "2025-05": D(4)},
        {month: D(5) for month in month_span("2024-01", "2024-12")},
    ],
)
def test_c31_issued_base_inputs_are_missing_months(totals):
    # Review rv4 F2: the two exact inputs of b7140374's parent, which refused
    # as c31_issued_calendar_undecided, now refuse by decision 0180 (b) as
    # missing calendar months: the direct three-month input and the route's
    # year-only issued mapping.
    with pytest.raises(ValueError, match=r"^c31_issued_month_missing$"):
        issued_bulk_months(totals)


def test_c31_issued_zero_row_is_present_not_missing():
    totals = full_issued()
    totals["2020-06"] = D(0)
    assert issued_bulk_months(totals) == ()


def test_c31_issued_refusals_keep_their_exact_reasons():
    with pytest.raises(ValueError, match=r"^c31_issued_month_missing$"):
        issued_bulk_months({})
    totals = full_issued()
    totals["UNDATED"] = D(1)
    with pytest.raises(ValueError, match=r"^invalid monthly count$"):
        issued_bulk_months(totals)
    totals = full_issued()
    totals["2020-06"] = D(-1)
    with pytest.raises(ValueError, match=r"^invalid monthly count$"):
        issued_bulk_months(totals)
    totals["2020-06"] = D("NaN")
    with pytest.raises(ValueError, match=r"^finite Decimal required$"):
        issued_bulk_months(totals)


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


def test_span_counts_refuses_rows_outside_the_stated_span_and_undated_rows():
    span = month_span("2020-02", "2020-03")
    # In-span positive control: a flag outside the span changes nothing and a
    # missing month counts zero.
    assert span_counts({"2020-02": D(4), "2020-03": D(1)}, span, ("2020-01",)) == (
        D(5),
        D(5),
    )
    assert span_counts({"2020-03": D(1)}, span, ("2020-03",)) == (D(1), D(0))
    for month in ("2020-01", "2020-04", "UNDATED"):  # before, after, undated
        with pytest.raises(ValueError, match=r"^invalid monthly count$"):
            span_counts({"2020-02": D(4), month: D(9)}, span, ())
    for value in (D(-1), D("0.5")):
        with pytest.raises(ValueError, match=r"^invalid monthly count$"):
            span_counts({"2020-02": value}, span, ())
    for value in (D("Infinity"), D("NaN")):
        with pytest.raises(ValueError, match=r"^finite Decimal required$"):
            span_counts({"2020-02": value}, span, ())
    with pytest.raises(ValueError, match=r"^invalid month calendar$"):
        span_counts({}, ("2020-02", "2020-04"), ())


def test_c31_routes_take_their_own_flags():
    # C31: cancellations exclude C2's national bulk months; issues exclude the
    # bulk months of the issued series' own totals on decision 0180's calendar.
    national_cancelled = {month: D(10) for month in C2_CALENDAR}
    national_cancelled["2024-09"] = D(95)
    national_issued = full_issued()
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
