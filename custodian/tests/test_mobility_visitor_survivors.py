"""Pins the visitor results a surviving mutant would change.

Expected numbers are hand-worked literals. A refusal is the reason the input earns.
"""

from __future__ import annotations

import hashlib
from collections.abc import Callable
from decimal import ROUND_DOWN, Decimal, localcontext
from fractions import Fraction
from pathlib import Path

import pytest
from custodian.tests.test_mobility_visitors import (
    _manifest,
    _museum,
    _rechain,
)
from custodian.tests.visitor_fixtures import (
    HOTEL_SOURCE,
    hotel_row,
)

from eii_custodian.mobility.models import MobilityRefusal, SourceChain
from eii_custodian.mobility.visitors import (
    AnnualCrossCheck,
    Figure,
    ShareCheck,
    _average_ranks,
    _occupancy,
    _pearson,
    _place_counts,
    calibration_report,
    canonical_rows,
    fraction_to_decimal,
    health_visits_by_zone,
    load_scorecard,
    month_shape,
    municipal_share_check,
    project_hotels,
    project_venue_visits,
    seasonal_gap,
    share_digest,
)

SCORECARD = Path(__file__).resolve().parents[1] / "mobility" / "scorecard.yaml"
_TWELVE = (Fraction(1, 12),) * 12


def _refused(reason: str, call: Callable[[], object]) -> None:
    with pytest.raises(MobilityRefusal) as caught:
        call()
    assert caught.value.reason == reason


def test_gap_labels_are_the_empty_check_and_the_two_sources() -> None:
    """Equal twelfths leave a zero gap and the written labels, including the blanks."""
    result = seasonal_gap(_TWELVE, _TWELVE, Fraction(0))
    assert result.gap == 0
    assert result.passed is True
    assert result.ran is True
    assert result.provenance == ""
    assert result.evidence == ""
    assert result.caveat == "seasonal_shape_only"
    assert result.public_provenance == "Public"
    assert result.public_evidence == "observed"
    assert result.public_caveat == "calculated"
    assert result.simulated_provenance == "Simulated"
    assert result.simulated_evidence == "observed"
    assert result.simulated_caveat == ""
    assert result.simulated_shares == _TWELVE


def test_month_figures_name_each_month_and_keep_a_skipped_year(tmp_path: Path) -> None:
    """January is 47/168. A year before the list is ignored, not a stop."""
    manifest = _manifest(tmp_path)
    projected = project_venue_visits(*_museum(tmp_path / "museum"))
    early = dict(projected.rows[0])
    early["period"] = "2020-01"
    rows = (*projected.rows, early)
    chain = _rechain(rows, projected.chain.source_id)
    shape = month_shape(rows, chain, manifest)
    assert shape.shares[0] == Fraction(47, 168)
    assert shape.shares[1] == Fraction(11, 168)
    january = shape.figures[0]
    assert january == Figure(
        "national",
        "month-01",
        Fraction(47, 168),
        "Public",
        "observed",
        "calculated",
    )
    assert [figure.subject_key for figure in shape.figures] == [
        f"month-{month:02d}" for month in range(1, 13)
    ]
    assert shape.digests == (
        chain.sha256,
        hashlib.sha256(manifest.read_bytes()).hexdigest(),
        share_digest(shape.shares),
    )
    assert shape.payload == chain.payload


def test_hotel_projection_keeps_the_row_and_the_chain() -> None:
    """An empty hotel list is missing. One row keeps its count and its publisher."""
    _refused("missing_calibration", lambda: project_hotels(()))
    row = hotel_row("muni-north", "2024", "Hotels", 4)
    projected = project_hotels((row,))
    assert projected.rows[0]["facility_count"] == 4
    assert projected.rows[0]["municipality_code"] == "muni-north"
    assert projected.chain.publisher == "Fixture Publisher"
    assert projected.chain.dataset == HOTEL_SOURCE
    assert projected.chain.licence == "fixture"


def test_canonical_payload_is_sorted_utf8_without_spaces() -> None:
    """Keys are sorted. The hotel name stays a raw UTF-8 character, not an escape."""
    rows = ({"period": "2024", "facility_type": "Hôtel", "municipality_code": "a"},)
    assert (
        canonical_rows(rows)
        == (
            '[{"facility_type":"Hôtel","municipality_code":"a","period":"2024"}]'
        ).encode()
    )


def test_place_counts_refuse_a_venue_field_and_keep_a_zero() -> None:
    """Any one venue field is the wrong source. Zero places are kept. A blank is not."""
    kept = _place_counts(
        ({"zone": "zone-alpha", "cell": 1, "kind": "lodging", "count": 0},)
    )
    assert kept == (("zone-alpha", 1, "lodging", 0),)
    for key in ("venue_key", "indicator", "venue_kind"):
        row = {"zone": "zone-alpha", "cell": 1, "kind": "lodging", "count": 0, key: "x"}
        _refused("wrong_source", lambda row=row: _place_counts((row,)))
    _refused(
        "named_place",
        lambda: _place_counts(({"zone": "z", "cell": 1, "kind": "lodging"},)),
    )
    _refused(
        "missing_calibration",
        lambda: _place_counts(
            ({"zone": "", "cell": 1, "kind": "lodging", "count": 0},)
        ),
    )
    _refused(
        "missing_calibration",
        lambda: _place_counts(({"zone": 1, "cell": 1, "kind": "lodging", "count": 0},)),
    )
    _refused(
        "missing_calibration",
        lambda: _place_counts(
            ({"zone": "z", "cell": True, "kind": "lodging", "count": 0},)
        ),
    )
    _refused(
        "missing_calibration",
        lambda: _place_counts(({"zone": "z", "cell": 1, "kind": "", "count": 0},)),
    )
    _refused(
        "missing_calibration",
        lambda: _place_counts(({"zone": "z", "cell": 1, "kind": 1, "count": 0},)),
    )
    _refused(
        "missing_calibration",
        lambda: _place_counts(
            ({"zone": "z", "cell": 1, "kind": "lodging", "count": True},)
        ),
    )
    _refused(
        "negative_count",
        lambda: _place_counts(
            ({"zone": "z", "cell": 1, "kind": "lodging", "count": -1},)
        ),
    )


def test_report_lines_keep_the_fallback_sentence_and_a_fixed_coefficient() -> None:
    """An unrun check is blank. A run of one prints 1/120. Infinity keeps its spelling."""
    card = load_scorecard(SCORECARD)
    gap = seasonal_gap(_TWELVE, _TWELVE, Fraction(0))
    blank = calibration_report(card, f19=None, f20=None, fallback_count=None, x1=None)
    assert blank.calibration[0].ran is False
    assert blank.calibration[0].result == ""
    assert blank.calibration[1].ran is False
    assert (
        blank.calibration[2].target == "municipalities with hotels and no lodging place"
    )
    assert blank.calibration[2].result == ""
    assert blank.calibration[2].ran is False
    assert blank.cross_check[0].ran is False
    present = calibration_report(
        card,
        f19=seasonal_gap(
            _TWELVE,
            (Fraction(110), Fraction(90), *([Fraction(100)] * 10)),
            Fraction(1),
        ),
        f20=ShareCheck((("a", Fraction(1), Fraction(1)),), True, True, True),
        fallback_count=1,
        x1=AnnualCrossCheck(Decimal(1), True, True),
    )
    assert present.calibration[0].result == "1/120"
    assert present.calibration[0].ran is True
    assert present.calibration[0].passed is True
    assert present.calibration[1].result == "True"
    assert present.calibration[1].ran is True
    assert present.calibration[2].result == "1"
    assert present.calibration[2].ran is True
    assert present.cross_check[0].result == "1"
    assert present.cross_check[0].ran is True
    infinite = calibration_report(
        card,
        f19=gap,
        f20=None,
        fallback_count=0,
        x1=AnnualCrossCheck(Decimal("Infinity"), False, True),
    )
    assert infinite.cross_check[0].result == "Infinity"


def test_cross_check_prints_a_tiny_coefficient_in_fixed_point() -> None:
    """1E-7 in fixed format is 0.0000001. Plain format would keep the exponent."""
    card = load_scorecard(SCORECARD)
    report = calibration_report(
        card,
        f19=None,
        f20=None,
        fallback_count=None,
        x1=AnnualCrossCheck(Decimal("1E-7"), True, True),
    )
    assert report.cross_check[0].result == "0.0000001"


def test_occupancy_of_a_marker_basis_is_one_half() -> None:
    """XXXX is not a blank basis. A digest that matches the payload returns 1/2."""
    payload = b'{"value":"1/2"}'
    chain = SourceChain(
        publisher="p",
        dataset="d",
        licence="l",
        retrieval_date="r",
        sha256=hashlib.sha256(payload).hexdigest(),
        basis="XXXX",
        payload=payload,
        source_id="s",
    )
    assert _occupancy(chain) == Fraction(1, 2)


def test_occupancy_of_a_marker_digest_refuses_source_hash() -> None:
    """XXXX is not the payload digest. The loader refuses source_hash."""
    payload = b'{"value":"1/2"}'
    chain = SourceChain(
        publisher="p",
        dataset="d",
        licence="l",
        retrieval_date="r",
        sha256="XXXX",
        basis="b",
        payload=payload,
        source_id="s",
    )
    _refused("source_hash", lambda: _occupancy(chain))


def test_share_check_keeps_the_paired_rows() -> None:
    """One equal municipality is the row, not a dropped list."""
    check = municipal_share_check({"b": Fraction(1, 2)}, {"b": Fraction(1, 2)})
    assert check.rows == (("b", Fraction(1, 2), Fraction(1, 2)),)
    assert check.matched is True
    assert check.passed is True
    assert check.ran is True


def test_health_totals_add_across_centres_and_keep_zero(tmp_path: Path) -> None:
    """Mapped together, the latest year is 5 + 5 + 9. Zero is allowed."""
    from custodian.tests.test_mobility_visitors import _health_projection

    rows, chain, mapping = _health_projection(tmp_path / "health")
    shared = tuple({**row, "zone": "zone-alpha"} for row in mapping)
    added = health_visits_by_zone(rows, chain, shared)
    assert added.totals == (("zone-alpha", Fraction(19)),)
    assert added.digests == (chain.sha256,)
    zeroed = tuple(
        {**row, "value": 0} if row["venue_key"] == "venue:visits_phcc:1" else row
        for row in rows
    )
    rebuilt = _rechain(zeroed, chain.source_id)
    quiet = health_visits_by_zone(zeroed, rebuilt, mapping)
    assert dict(quiet.totals)["zone-alpha"] == 0
    assert dict(quiet.totals)["zone-beta"] == 5
    assert dict(quiet.totals)["zone-gamma"] == 9


_ONE_SEVENTH = Decimal("0.1428571428571428571428571429")


def test_fraction_to_decimal_keeps_one_seventh_under_a_short_ambient_context() -> None:
    """1/7 at precision 28, half-even, rounds the following 57 upward."""
    plain = fraction_to_decimal(Fraction(1, 7))
    with localcontext() as ambient:
        ambient.prec = 5
        ambient.rounding = ROUND_DOWN
        narrowed = fraction_to_decimal(Fraction(1, 7))
    assert plain == _ONE_SEVENTH
    assert narrowed == _ONE_SEVENTH
    assert format(plain, "f") == format(narrowed, "f") == format(_ONE_SEVENTH, "f")


def test_pearson_keeps_one_seventh_under_a_short_ambient_context() -> None:
    """Means 2 and 3, covariance 2, squares 14 and 14. The correlation is 1/7."""
    left = (Fraction(0), Fraction(1), Fraction(5))
    right = (Fraction(5), Fraction(0), Fraction(4))
    plain = _pearson(left, right)
    with localcontext() as ambient:
        ambient.prec = 5
        ambient.rounding = ROUND_DOWN
        narrowed = _pearson(left, right)
    assert plain == _ONE_SEVENTH
    assert narrowed == _ONE_SEVENTH
    assert format(plain, "f") == format(narrowed, "f") == format(_ONE_SEVENTH, "f")


def test_pearson_of_a_straight_line_is_one_and_an_empty_pair_divides_zero() -> None:
    """Means 2 and 3, covariance 4, squares 2 and 8, correlation 1. Empty divides zero."""
    assert _pearson(
        (Fraction(1), Fraction(2), Fraction(3)),
        (Fraction(1), Fraction(3), Fraction(5)),
    ) == Decimal(1)
    with pytest.raises(ZeroDivisionError):
        _pearson((), ())
    with pytest.raises(ValueError):
        _pearson((Fraction(1), Fraction(2)), (Fraction(1),))
    _refused(
        "undefined_correlation",
        lambda: _pearson((Fraction(1), Fraction(1)), (Fraction(2), Fraction(3))),
    )


def test_average_ranks_of_a_tie_are_three_halves_then_three() -> None:
    """The two ones share ranks 1 and 2. The three takes rank 3."""
    assert _average_ranks((Fraction(1), Fraction(3), Fraction(1))) == (
        Fraction(3, 2),
        Fraction(3),
        Fraction(3, 2),
    )


def test_month_shape_refuses_a_corrupt_year_divisor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A wrong divisor inside resolution cannot publish an incomplete partition."""
    from eii_custodian.mobility import visitors

    class MiscountedYears(tuple[int, ...]):
        def __len__(self) -> int:
            return super().__len__() + 1

    manifest = _manifest(tmp_path)
    projected = project_venue_visits(*_museum(tmp_path / "museum"))
    years = MiscountedYears(visitors.read_complete_years(manifest))
    monkeypatch.setattr(visitors, "read_complete_years", lambda _path: years)
    with pytest.raises(MobilityRefusal, match=r"^shape_not_partition$"):
        month_shape(projected.rows, projected.chain, manifest)
