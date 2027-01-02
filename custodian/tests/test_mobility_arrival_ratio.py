"""Every count, date, label, hash and factor below is invented; no held inputs."""

import hashlib
import itertools
import json
from dataclasses import FrozenInstanceError, replace
from datetime import date
from decimal import Decimal
from fractions import Fraction as F

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.mobility import arrival_ratio as ar
from eii_custodian.mobility.declarations import AssumedParameter
from eii_custodian.mobility.inputs import admit_arrivals_anchor
from eii_custodian.mobility.models import MobilityRefusal, SourceChain

MODES = ("air", "land", "sea")


def anchor(year=2024, counts=(366, 244, 122), modes=MODES, start=None, end=None):
    payload = json.dumps(
        dict(
            table="invented-arrivals",
            period=str(year),
            geography="invented-country",
            period_start=start or f"{year}-01-01",
            period_end=end or f"{year}-12-31",
            unit="arrivals",
            categories=[
                dict(category=mode, count=str(count))
                for mode, count in zip(modes, counts, strict=True)
            ],
        )
    ).encode()
    source = SourceChain(
        "Invented publisher",
        "Invented dataset",
        "fixture",
        "2026-01-01",
        hashlib.sha256(payload).hexdigest(),
        "invented",
        payload,
        "invented_visitors_markets",
    )
    return admit_arrivals_anchor(source)


def evidence(year=2024, **changes):
    values = dict(
        first=date(year, 1, 1),
        last=date(year, 12, 31),
        words="Invented publisher: for that entire year",
        page="invented-page",
        published=date(2026, 1, 1),
        sha256="a" * 64,
        annual_total=F(732),
    )
    return ar.PeriodEvidence(**(values | changes))


def ratio(mean=F(10), stay=F(2), **changes):
    values = dict(
        anchor=anchor(),
        evidence=evidence(),
        modes=MODES,
        mean_visitors=mean,
        derived_stay=stay,
    )
    return ar.compute_ratio(**(values | changes))


def refused(reason, call):
    error = None
    try:
        call()
    except Exception as caught:
        error = caught
    assert type(error) is MobilityRefusal
    assert error.reason == reason
    assert error.__cause__ is None
    assert error.__context__ is None
    return error


def test_small_country_two_municipalities():
    # North has cells 2 and 3, south has cell 5; two daily flows have 7 and 8.
    # 732 arrivals * 2 nights / 366 nights = 4 people; 4 / 10 = 2/5.
    result = ratio()
    assert result.ratio == F(2, 5)
    assert result.mean_international == F(4)
    assert result.stay_form == "derived"
    cells = ar.cell_parts(
        {"north-a": F(2), "north-b": F(3), "south": F(5)}, result.ratio
    )
    flows = ar.flow_parts({"north-south": F(7), "south-north": F(8)}, result.ratio)
    assert [p.international for p in cells.values()] == [F(4, 5), F(6, 5), F(2)]
    assert [p.international for p in flows.values()] == [F(14, 5), F(16, 5)]
    assert sum(p.international for p in cells.values()) == F(4)
    assert sum(p.international for p in flows.values()) == F(6)
    assert sum(p.rest for p in cells.values()) == F(6)


def test_exact_third():
    result = ratio(mean=F(12))
    assert type(result.ratio) is F
    assert result.ratio == F(1, 3)
    assert ar.cell_parts({"third": F(1)}, result.ratio)["third"].international == F(
        1, 3
    )


@pytest.mark.parametrize("factor", [F(3, 2), F(4, 3), F(5, 4), F(7, 3)])
def test_stay_and_day_factors(factor):
    # Friday, Saturday, summer, National Day: both halves get the same factor.
    # Stay=3: 732*3/(366*15)=2/5. No stay enters the daily 7 and 11 trips again.
    result = ratio(mean=F(15), stay=F(3))
    assert result.ratio == F(2, 5)
    counts = {"out": 7 * factor, "back": 11 * factor}
    parts = ar.flow_parts(counts, result.ratio)
    for key, base in (("out", 7), ("back", 11)):
        assert parts[key].international == F(
            2 * base * factor.numerator, 5 * factor.denominator
        )
        assert parts[key].rest == F(3 * base * factor.numerator, 5 * factor.denominator)
    assert sum(p.international for p in parts.values()) == F(36, 5) * factor


def test_visitors_only_and_zeros():
    mixed = {"residents": F(9), "visitors": F(6)}
    parts = ar.cell_parts({"mixed": mixed["visitors"], "empty": F(0)}, F(2, 5))
    assert parts["mixed"].international == F(12, 5)
    assert parts["mixed"].rest == F(18, 5)
    assert parts["empty"].international == parts["empty"].rest == F(0)
    assert ar.flow_parts({"empty": F(0)}, F(2, 5))["empty"].international == 0
    # Full segment rows cannot accidentally divide residents together with visitors.
    refused("input_shape", lambda: ar.cell_parts({"mixed": mixed}, F(2, 5)))
    refused("FIT_UNDEFINED", lambda: ratio(mean=F(0)))
    assert ar.round_parts(parts["empty"]) == (0, 0)


def test_ratio_boundary():
    assert ratio(mean=F(4)).ratio == 1
    assert ratio(mean=F(4_000_000, 999_999)).ratio == F(999_999, 1_000_000)
    refused("FIT_EXACT_MISMATCH", lambda: ratio(mean=F(4_000_000, 1_000_001)))
    for split in (ar.cell_parts, ar.flow_parts):
        refused(
            "FIT_EXACT_MISMATCH",
            lambda split=split: split({"a": F(1)}, F(1_000_001, 1_000_000)),
        )


@pytest.mark.parametrize("year,nights", [(2024, 366), (2023, 365)])
def test_calendar_nights(year, nights):
    result = ratio(anchor=anchor(year), evidence=evidence(year))
    assert result.nights == F(nights)
    assert result.ratio == F(732 * 2, nights * 10)


@pytest.mark.parametrize("end", ["2024-03-31", "2024-12-30"])
def test_partial_year(end):
    refused(
        "MISMATCHED_PERIOD",
        lambda: ratio(
            anchor=anchor(end=end), evidence=evidence(last=date.fromisoformat(end))
        ),
    )


def test_period_days_must_match():
    refused(
        "MISMATCHED_PERIOD", lambda: ratio(evidence=evidence(first=date(2024, 1, 2)))
    )


@pytest.mark.parametrize("words", ["", "   ", None])
def test_closeness_without_words(words):
    refused("missing_provenance", lambda: ratio(evidence=evidence(words=words)))


def test_words_without_closeness():
    refused("FIT_EXACT_MISMATCH", lambda: ratio(evidence=evidence(annual_total=F(771))))


@pytest.mark.parametrize("count", [950, 1050])
def test_exact_five_percent(count):
    result = ratio(
        anchor=anchor(counts=(count, 0, 0)), evidence=evidence(annual_total=F(1000))
    )
    assert result.total_comparison == "compared"


def test_no_publisher_total():
    assert ratio(evidence=evidence(annual_total=None)).total_comparison == "not_given"


@pytest.mark.parametrize(
    "modes", [MODES[:2], (*MODES, "air"), (*MODES, "rail"), ("air", "land", "total")]
)
def test_mode_argument(modes):
    refused("unknown_enum", lambda: ratio(modes=modes))


@pytest.mark.parametrize(
    "modes,counts",
    [
        (MODES[:2], (366, 366)),
        ((*MODES, "total"), (366, 244, 122, 732)),
        (("air", "land", "total"), (366, 244, 122)),
    ],
)
def test_anchor_modes(modes, counts):
    refused(
        "unknown_enum",
        lambda: ratio(
            anchor=anchor(modes=modes, counts=counts),
            evidence=evidence(annual_total=None),
        ),
    )


def test_repeated_mode_row():
    refused("MISSING_DECLARATIONS", lambda: anchor(modes=("air", "air", "sea")))


def test_stay_exclusive():
    assumed = AssumedParameter(
        Decimal(2), (Decimal(1), Decimal(4)), tuple(map(Decimal, (1, 2, 4)))
    )
    result = ratio(stay=None, assumed_stay=assumed)
    assert result.ratio == F(2, 5)
    assert result.stay_form == "assumed"
    refused("MISSING_DECLARATIONS", lambda: ratio(assumed_stay=assumed))
    refused("MISSING_DECLARATIONS", lambda: ratio(stay=None))
    refused(
        "MISSING_DECLARATIONS",
        lambda: ratio(stay=None, assumed_stay=replace(assumed, sweep=())),
    )


def test_rounding_is_local():
    parts = ar.cell_parts({str(i): F(1) for i in range(5)}, F(2, 5))
    assert sum(p.international for p in parts.values()) == F(2)
    # By design each cell rounds down: there is no claimed national whole number.
    assert sum(ar.round_parts(p)[0] for p in parts.values()) == 0
    assert all(sum(ar.round_parts(p)) == 1 for p in parts.values())


def sweep_inputs(mean=None):
    return dict(
        anchor=anchor(),
        evidence=evidence(),
        modes=MODES,
        stays=(F(1), F(2), F(4)),
        rooms=(F(1), F(2), F(3)),
        guests=(F(1), F(2), F(3)),
        mean_visitors=mean or (lambda rooms, guests: rooms * guests),
    )


def test_sweep_all_outcomes():
    values = sweep_inputs()
    outcomes = ar.sweep(**values)
    expected = tuple(
        itertools.product(values["stays"], values["rooms"], values["guests"])
    )
    assert tuple((o.stay, o.rooms, o.guests) for o in outcomes) == expected
    assert len(set(expected)) == len(outcomes) == 27
    for outcome in outcomes:
        oracle = F(2) * outcome.stay / (outcome.rooms * outcome.guests)
        assert outcome.ratio == (oracle if oracle <= 1 else None)
        assert outcome.refusal == (None if oracle <= 1 else "FIT_EXACT_MISMATCH")


def test_sweep_central_refusal():
    calls = []

    def mean(rooms, guests):
        calls.append((rooms, guests))
        return F(3)

    refused("FIT_EXACT_MISMATCH", lambda: ar.sweep(**sweep_inputs(mean)))
    assert calls == [(F(2), F(2))]  # No substitute stay or population is tried.


@settings(deadline=None)
@given(
    counts=st.lists(st.integers(0, 1000), min_size=1, max_size=8),
    flows=st.lists(st.integers(0, 1000), min_size=1, max_size=8),
    numerator=st.integers(0, 100),
    denominator=st.integers(1, 100),
)
def test_generated_countries(counts, flows, numerator, denominator):
    share = F(numerator, denominator)
    national_ok = share <= 1
    cell_ok = all(share * count <= count for count in [1, *counts])
    assert national_ok == cell_ok
    if not national_ok:
        refused("FIT_EXACT_MISMATCH", lambda: ar.cell_parts({"a": F(1)}, share))
        return
    for split, values in ((ar.cell_parts, counts), (ar.flow_parts, flows)):
        parts = split({str(i): F(c) for i, c in enumerate(values)}, share)
        assert sum(p.international for p in parts.values()) == share * sum(values)
        assert sum(p.rest for p in parts.values()) == (1 - share) * sum(values)
        for p, count in zip(parts.values(), values, strict=True):
            assert 0 <= p.international <= count
            whole = ar.round_parts(p)
            assert sum(whole) == count
            assert abs(whole[0] - p.international) < 1


@settings(deadline=None)
@given(count=st.integers(1, 500), mean=st.integers(1, 500), stay=st.integers(1, 20))
def test_generated_national_check(count, mean, stay):
    # Independently cross-multiplied whole-number check for the full country.
    ok = count * stay <= 366 * mean
    if ok:
        assert ratio(
            mean=F(mean),
            stay=F(stay),
            anchor=anchor(counts=(count, 0, 0)),
            evidence=evidence(annual_total=None),
        ).ratio == F(count * stay, 366 * mean)
    else:
        refused(
            "FIT_EXACT_MISMATCH",
            lambda: ratio(
                mean=F(mean),
                stay=F(stay),
                anchor=anchor(counts=(count, 0, 0)),
                evidence=evidence(annual_total=None),
            ),
        )


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("first", "2024-01-01", "input_shape"),
        ("last", "marker-name", "input_shape"),
        ("published", None, "input_shape"),
        ("page", "", "missing_provenance"),
        ("sha256", "wrong", "source_hash"),
        ("annual_total", 1.0, "input_shape"),
        ("annual_total", F(0), "FIT_UNDEFINED"),
    ],
)
def test_evidence_door(field, value, reason):
    refused(reason, lambda: evidence(**{field: value}))


@pytest.mark.parametrize(
    "changes,reason",
    [
        ({"anchor": None}, "input_shape"),
        ({"evidence": None}, "input_shape"),
        ({"modes": ["air", "land", "sea"]}, "unknown_enum"),
        ({"mean_visitors": 1.0}, "input_shape"),
        ({"mean_visitors": F(-1)}, "negative_count"),
        ({"derived_stay": F(0)}, "FIT_UNDEFINED"),
        ({"derived_stay": 1.0}, "input_shape"),
        ({"derived_stay": None, "assumed_stay": {}}, "input_shape"),
    ],
)
def test_ratio_door(changes, reason):
    refused(reason, lambda: ratio(**changes))


def test_tampered_anchor():
    refused(
        "lineage_altered", lambda: ratio(anchor=replace(anchor(), table="marker-name"))
    )


@pytest.mark.parametrize("split", [ar.cell_parts, ar.flow_parts])
@pytest.mark.parametrize(
    "value,reason", [(1.0, "input_shape"), (F(-1), "negative_count")]
)
def test_part_count_door(split, value, reason):
    refused(reason, lambda: split({"marker-name": value}, F(2, 5)))


@pytest.mark.parametrize("split", [ar.cell_parts, ar.flow_parts])
def test_part_mapping_door(split):
    refused("input_shape", lambda: split([], F(2, 5)))
    refused("input_shape", lambda: split({1: F(1)}, F(2, 5)))


def test_round_door():
    refused("input_shape", lambda: ar.round_parts(None))
    p = ar.cell_parts({"a": F(1, 3)}, F(2, 5))["a"]
    refused("input_shape", lambda: ar.round_parts(p))


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("stays", (F(1), F(2)), "MISSING_DECLARATIONS"),
        ("rooms", (F(1), F(1), F(3)), "MISSING_DECLARATIONS"),
        ("guests", (F(1), F(0), F(3)), "MISSING_DECLARATIONS"),
        ("mean_visitors", None, "input_shape"),
    ],
)
def test_sweep_door(field, value, reason):
    refused(reason, lambda: ar.sweep(**(sweep_inputs() | {field: value})))


def test_markers_never_in_refusals_or_repr():
    marker, count = "marker-name", F(918273645)
    p = ar.cell_parts({marker: count}, F(2, 5))[marker]
    objects = [p, ratio(), evidence(words=marker), *ar.sweep(**sweep_inputs())]
    error = refused("negative_count", lambda: ar.cell_parts({marker: -count}, F(2, 5)))
    objects.append(error)
    for obj in objects:
        assert marker not in repr(obj)
        assert str(count) not in repr(obj)
    with pytest.raises(FrozenInstanceError):
        p.rest = F(0)


def test_sum_guard(monkeypatch):
    from types import SimpleNamespace

    monkeypatch.setattr(
        ar,
        "ExactParts",
        lambda international, rest: SimpleNamespace(
            international=international + F(1), rest=rest
        ),
    )
    refused("FIT_EXACT_MISMATCH", lambda: ar.cell_parts({"a": F(1)}, F(2, 5)))


def test_callback_exception_is_screened():
    def failing(rooms, guests):
        raise MobilityRefusal("marker-name-918273645")

    refused("input_shape", lambda: ar.sweep(**sweep_inputs(failing)))


@pytest.mark.parametrize("value", [0.5, True, None, "marker-name"])
def test_ratio_fraction_door(value):
    refused("input_shape", lambda: ar.flow_parts({"a": F(1)}, value))


def test_total_token_near_miss():
    modes = ("air", "land", "totality")
    assert ratio(anchor=anchor(modes=modes), modes=modes).ratio == F(2, 5)


def test_round_negative_parts():
    refused("negative_count", lambda: ar.round_parts(ar.ExactParts(F(-1), F(2))))
