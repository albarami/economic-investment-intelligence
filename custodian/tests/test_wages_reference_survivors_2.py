"""Hand-calculated ranks and final mean inputs with bounded deterministic shuffles."""

from dataclasses import replace
from fractions import Fraction
from unittest.mock import Mock, call

import pytest
from custodian.tests.test_wages_reference_survivors import inputs_only
from custodian.tests.test_worldgen_wages_guards import build, fixture, mean_case

from eii_custodian.worldgen.wages import reference


class ReverseRanks:
    def shuffle(self, values):
        values.reverse()


@pytest.mark.parametrize(
    "count,expected",
    [
        (1, [("2000.00", "3000.00")]),
        (2, [("3400.00", "3000.00"), ("1000.00", "3000.00")]),
        (
            4,
            [
                ("3400.00", "4337.50"),
                ("2583.33", "3000.00"),
                ("1541.67", "3000.00"),
                ("1000.00", "1837.50"),
            ],
        ),
    ],
)
def test_candidate_ranks_streams_and_amounts(tmp_path, monkeypatch, count, expected):
    inputs = fixture(tmp_path)
    context = reference._prepare(**inputs_only(inputs))
    people = tuple(sorted(context.memberships))[:count]
    stock = replace(
        context.stock,
        stock=context.stock.stock[:count],
        targets=context.stock.targets[:count],
    )
    context = replace(
        context,
        stock=stock,
        coverage=context.coverage[:count],
        memberships={p: ("1", "A", "micro") for p in people},
    )
    streams = Mock(side_effect=lambda seed, scope: ReverseRanks())
    monkeypatch.setattr(reference, "stream", streams)
    rows = reference._candidate(context, "SYN-hand-ranks")
    assert [
        (r["reference_basic_qar"], r["reference_net_qar"]) for r in rows
    ] == expected
    streams.assert_has_calls(
        [
            call("SYN-hand-ranks", 'wages.a2.v1.rank:["1","A","micro"]'),
            call("SYN-hand-ranks", 'wages.a2.v1.tie:["1","A","micro"]'),
        ]
    )
    assert streams.call_count == 2


def test_remeasurement_receives_rounded_floor_values(tmp_path, monkeypatch):
    inputs = fixture(tmp_path)
    context = reference._prepare(**inputs_only(inputs))
    _, _, admissions, _ = mean_case()
    admission = replace(admissions[0], basis="basic")
    # Direct candidate seam supplies an admission solely for the final remeasurement;
    # apply_means is independently exercised with real selected anchors elsewhere.
    monkeypatch.setattr(reference, "apply_means", lambda *args: None)
    context = replace(context, admissions=(admission,))
    monkeypatch.setattr(reference, "stream", lambda *args: ReverseRanks())
    original = reference.remeasure_means
    results = []

    def measure(values, admissions, memberships):
        result = original(values, admissions, memberships)
        results.append(result)
        return result

    monkeypatch.setattr(reference, "remeasure_means", measure)
    reference._candidate(context, "SYN-measure")
    # (3400 + 2583.33 + 1541.67 + 1000) / 4 = 2131.25.
    assert results == [(Fraction(8525, 4),)]


def test_build_forwards_seed(tmp_path, monkeypatch):
    inputs = fixture(tmp_path)
    candidate = Mock(wraps=reference._candidate)
    monkeypatch.setattr(reference, "_candidate", candidate)
    build(inputs)
    assert candidate.call_count == 1
    assert candidate.call_args.args[1] == "SYN-pay"
