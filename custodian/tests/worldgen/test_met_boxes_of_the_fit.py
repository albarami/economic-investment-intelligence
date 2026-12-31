"""Missing behavioural proofs for the met S4-T12 boxes; invented inputs only."""

from dataclasses import replace
from fractions import Fraction as F

from eii_custodian.worldgen import fidelity
from eii_custodian.worldgen.calibration import fit


def test_f15_lower_tolerance_boundary_is_inclusive():
    wages = tuple(map(F, (1, 2, 3, 4, 5)))
    prices = tuple(map(F, (4, 1, 2, 5, 3)))
    assert fit.spearman_cmp(wages, prices, F(1, 5)) == 0
    assert fit.f15_check(wages, prices, F(3, 10)) == fit.PASS


def test_declaration_fingerprint_binds_roster_tolerance_reference():
    plan = fit.prepare_fit(fit.load_roster())
    changed = replace(plan.roster[0], tolerance_ref="invented")
    altered = replace(plan, roster=(changed, *plan.roster[1:]))
    assert fidelity._declaration_hash(altered) != fidelity._declaration_hash(plan)
