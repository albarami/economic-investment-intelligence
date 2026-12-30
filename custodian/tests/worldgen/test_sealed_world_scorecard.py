"""H4 has its own plausibility role, never independent evidence."""

from dataclasses import replace
from fractions import Fraction as F

import pytest
from custodian.tests.worldgen.test_sealed_world_manifest import anchor

from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.fidelity import (
    FidelityError,
    H4Evidence,
    fidelity_document,
    h4_comparison,
    scorecard,
)


def evidence():
    source = anchor("S34")
    return H4Evidence(
        slow_distance=F(6),
        fast_distance=F(10),
        published_ratio=F(1, 2),
        assignment_sha256="a" * 64,
        conversion_sha256="b" * 64,
        source_id="S34",
        source_sha256=source.sha256,
        road_classes=("motorway", "primary"),
        duration_minutes=F(15),
        parameters_fixed=True,
        calibrated_to_comparison=False,
        source=source,
    )


def test_h4_boundary_outside_and_claim_exclusion():
    row = h4_comparison(evidence())
    assert row.passed is True
    assert row.role == "plausibility" and not row.counts_toward_claim
    assert not h4_comparison(replace(evidence(), slow_distance=F(61, 10))).passed
    composed = scorecard((row,))
    assert composed["hold_out"] == ()
    assert composed["plausibility"] == (row,)


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"conversion_sha256": ""}, "H4_CONVERSION_MISSING"),
        ({"assignment_sha256": ""}, "H4_ASSIGNMENT_MISSING"),
        ({"parameters_fixed": False}, "H4_INPUT"),
        ({"calibrated_to_comparison": True}, "H4_INPUT"),
        ({"road_classes": ("residential",)}, "H4_INPUT"),
        ({"duration_minutes": F(10)}, "H4_INPUT"),
    ],
)
def test_unwired_or_tuned_traffic_is_not_a_result(change, reason):
    with pytest.raises(FidelityError, match=f"^{reason}$"):
        h4_comparison(replace(evidence(), **change))


def test_relabel_count_and_circular_evidence_refused():
    row = h4_comparison(evidence())
    for bad in (replace(row, role="hold_out"), replace(row, counts_toward_claim=True)):
        with pytest.raises(FidelityError, match=r"^SCORECARD_ROLE$"):
            scorecard((bad,))
    with pytest.raises(FidelityError, match=r"^SCORECARD_CIRCULAR_SOURCE$"):
        scorecard((row,), calibration_sources=frozenset({"S34"}))


def test_forged_h4_pass_and_omitted_lineage_refuse():
    row = h4_comparison(evidence())
    for bad in (
        replace(row, passed=False),
        replace(row, source=None),
        replace(row, result=F(61, 100)),
    ):
        with pytest.raises(FidelityError, match=r"^SCORECARD_ROLE$"):
            scorecard((bad,))


def test_road_count_error_cannot_be_scored_without_a_public_count():
    row = replace(h4_comparison(evidence()), check_id="ROAD_COUNT")
    with pytest.raises(FidelityError, match=r"^SCORECARD_ROLE$"):
        scorecard((row,))


@pytest.mark.parametrize("with_h4", [False, True])
def test_road_count_is_not_measured_and_carries_no_error_figure(with_h4):
    summary = fit.FitSummary(
        (), tuple(fit.FitGapRow(e.check_id, e.gap) for e in fit.load_roster())
    )
    row = h4_comparison(evidence()) if with_h4 else None
    sections = fidelity_document(summary, row)["scorecard"]
    assert "not_measured" in sections
    assert sections["not_measured"] == [
        {
            "check_id": "ROAD_COUNT",
            "gap_reason": "NO_PUBLIC_ROAD_COUNT_HELD",
            "counts_toward_claim": False,
        }
    ]
