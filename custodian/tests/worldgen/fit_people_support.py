"""Shared invented helpers for the people and housing fit tests."""

from decimal import Decimal as D

from custodian.tests.worldgen.test_residents_inputs import _level

from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.residence.check_declarations import declare_home_checks
from eii_custodian.worldgen.residence.people import ResidentCount


def _source(**change):
    chain = fit.SourceChain(
        "pop_muni", "syn", "syn", "syn", "2026-01-01", "a" * 64, "2025", "syn", "1"
    )
    from dataclasses import replace

    return replace(chain, **change)


def _people(zone, activity, people, housing="family_housing", sector="private"):
    work = ("1", sector) if activity == "employed" else (None, None)
    return ResidentCount(zone, housing, activity, *work, people)


def _row(municipality, indicator, value, **change):
    row = _level(municipality, indicator, D(value), change.pop("period", "2025"))
    return {**row, "source_id": "pop_muni", **change}


def _inputs(**parts):
    """The evidence beside the written declarations that the plan has frozen."""
    return fit.FitInputs(home_checks=declare_home_checks(), **parts)


def _homes_plan():
    return fit.prepare_fit(fit.load_roster(), home_checks=declare_home_checks())


def _plan():
    return fit.prepare_fit(fit.load_roster())


def _entries(*names):
    return tuple(e for e in fit.load_roster() if e.check_id in names)
