"""Document 05 §16, SYN-61. H1, H2 and H3 together in the named scorecard.

The pairs come from the producers on invented figures. The judge and the page
are the ones of the world build. A hold-out without its input is named there as
a gap, never left out and never passed.
"""

import json
from itertools import product

import pytest
from custodian.tests.worldgen.test_holdout_districts import pair as districts
from custodian.tests.worldgen.test_holdout_districts import placed
from custodian.tests.worldgen.test_holdouts import _cell, _ends, _rides, _trip

from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.fidelity import (
    FidelityError,
    fidelity_document,
    proof_page,
    require_fidelity_acceptance,
    write_fidelity_report,
)

NAMES = ("H1", "H2", "H3")
MISSING = "MISSING_DECLARATIONS"  # The word of the committed list of checks.
IDS = range(1, 5)
# Four places in the order 1, 2, 3, 4 against these figures. The rank
# correlation is 0.8 and 0.6 for H1, whose limit is 0.80, and 0.6 and 0.4 for H2,
# whose limit is 0.60. H3 has 200 trips a day, of which 5 in a hundred are rides.
FIGURES = {
    ("H1", True): (1, 2, 4, 3),
    ("H1", False): (2, 1, 4, 3),
    ("H2", True): (2, 1, 4, 3),
    ("H2", False): (2, 3, 1, 4),
    ("H3", True): 3650,
    ("H3", False): 7300,
}


def _pair(name, near):
    figures = FIGURES[name, near]
    if name == "H1":
        zones = dict.fromkeys(IDS, "41")
        return districts(
            placed=placed({i: i for i in IDS}, zones),
            zones_of_cells=zones,
            districts_of_cells={i: str(i) for i in IDS},
            population_2020={"41": sum(IDS)},
            census={str(i): n for i, n in zip(IDS, figures, strict=True)},
        )
    if name == "H2":
        return _ends(
            trips=tuple(_trip(i, i, i) for i in IDS),
            frame=tuple(_cell(i, str(i)) for i in IDS),
            crosswalk={i: str(i) for i in IDS},
            accidents=dict(zip(IDS, figures, strict=True)),
        )
    return _rides(riders=figures).scorecard


def _judged(handed, *, declared=True):
    """The summary of the world build's own judge for these hold-outs alone."""
    roster = {entry.check_id: entry for entry in fit.load_roster()}
    fixed = []
    for name, near in handed.items():
        pair = _pair(name, near)
        assert pair.check_id == name
        fixed.append(
            fit.FixedEvidence(
                name,
                pair.observed,
                pair.target,
                declaration=roster[name] if declared else None,
            )
        )
    return fit.evaluate_fit(
        fit.prepare_fit(fit.load_roster()),
        fit.FitInputs(fixed=tuple(fixed)),
        grant=fit.SandboxGrant(frozenset({"invented"}), "invented"),
        needed_mounts=frozenset({"invented"}),
        needed_role="invented",
    )


def _row(name, near):
    if near is None:
        return {"check_id": name, "gap_reason": MISSING}
    return {
        "check_id": name,
        "tolerance_ref": "document05.section16." + name,
        "passed": near,
    }


def _hold_outs(summary):
    *rows, review = fidelity_document(summary)["scorecard"]["hold_out"]
    # The fifth is a review by people. Nothing here can close it.
    assert review == {"check_id": "H5", "gap_reason": "H5_REVIEW_NOT_RECORDED"}
    return rows


@pytest.mark.parametrize("outcomes", list(product((True, False, None), repeat=3)))
def test_each_hold_out_stands_under_its_name(tmp_path, outcomes):
    """Near, far or not handed in, for all three at once."""
    wanted = dict(zip(NAMES, outcomes, strict=True))
    handed = {name: near for name, near in wanted.items() if near is not None}
    summary = _judged(handed)
    assert _hold_outs(summary) == [_row(n, near) for n, near in wanted.items()]

    path = tmp_path / "world.fidelity.json"
    write_fidelity_report(path, summary)
    written = json.loads(path.read_text())["scorecard"]
    assert written == json.loads(json.dumps(fidelity_document(summary)["scorecard"]))
    lines = proof_page(summary).splitlines()
    for name, near in wanted.items():
        told = (
            f"gap ({MISSING})"
            if near is None
            else f"{'pass' if near else 'fail'} (document05.section16.{name})"
        )
        assert [line for line in lines if line.startswith(name + ":")] == [
            f"{name}: {told}"
        ]


def test_three_near_hold_outs_do_not_accept_a_world():
    """The other checks and the review are still missing."""
    summary = _judged(dict.fromkeys(NAMES, True))
    assert not summary.complete
    with pytest.raises(FidelityError, match=r"^SCORECARD_REQUIRED_CHECK_MISSING$"):
        require_fidelity_acceptance(summary)


def test_figures_without_their_declaration_stay_a_gap():
    """Near figures alone are not enough: the entry of the list must come along."""
    rows = _hold_outs(_judged(dict.fromkeys(NAMES, True), declared=False))
    assert rows == [_row(name, None) for name in NAMES]
