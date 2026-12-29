"""Exact private gender draw, with injected confirmed format (decision 0037)."""

import re
from dataclasses import dataclass
from fractions import Fraction
from math import lcm
from random import Random

from eii_custodian.conformance.models import GenderDeclaration, GenderStatus
from eii_custodian.conformance.models import validate_declaration as check_declaration
from eii_custodian.worldgen.calibration.further import FurtherTable, GenderState
from eii_custodian.worldgen.calibration.private_detail import (
    _private_chain,
    _source_period,
)
from eii_custodian.worldgen.employment.inputs import WorldRefusal


@dataclass(frozen=True, repr=False)
class PreparedGender:
    status: GenderStatus
    strata: dict[tuple[str, str], tuple[tuple[str, int], ...]]
    declaration: GenderDeclaration | None = None

    def metadata(self) -> dict[str, str]:
        return {
            "status": self.status,
            "method": "employment.gender",
            "version": "1",
        }


ABSENT_GENDER = PreparedGender("not_drawn", {})


def validate_declaration(declaration: GenderDeclaration | None) -> GenderDeclaration:
    try:
        return check_declaration(declaration)
    except ValueError as exc:
        raise WorldRefusal(str(exc)) from None


def prepare_gender(
    state: GenderState, declaration: GenderDeclaration | None = None
) -> PreparedGender:
    """Prepare admitted rows; no file read, Public fallback or pooled stratum."""
    if not isinstance(state, GenderState):
        raise WorldRefusal("GENDER_SOURCE_FORBIDDEN")
    if state.status not in ("drawn", "not_drawn") or (
        (state.table is None) != (state.status == "not_drawn")
    ):
        raise WorldRefusal("GENDER_STATE_INVALID")
    if state.table is None:
        if state.chain:
            raise WorldRefusal("GENDER_STATE_INVALID")
        return PreparedGender("not_drawn", {})
    table = state.table
    if table.role != "gender_mix":
        raise WorldRefusal("GENDER_SOURCE_FORBIDDEN")
    declared = validate_declaration(declaration)
    period = _source_period(table, [])
    if (
        period != declared.period
        or table.population != declared.population
        or tuple((c.name, c.kind) for c in table.columns) != declared.columns
    ):
        raise WorldRefusal("GENDER_SHAPE_UNSUPPORTED")
    if len(state.chain) != 1:
        raise WorldRefusal("incomplete_source_chain")
    for chain in state.chain:
        if not chain.complete() or re.fullmatch("[a-f0-9]{64}", chain.sha256) is None:
            raise WorldRefusal("incomplete_source_chain")
        if chain.publisher != "synthetic" or chain.licence != "synthetic":
            raise WorldRefusal("PUBLIC_SEX_JOIN_FORBIDDEN")
        if chain.source_id != "gender_mix" or chain.dataset != "gender_mix":
            raise WorldRefusal("GENDER_SOURCE_FORBIDDEN")
        if chain != _private_chain(table, declared.period):
            raise WorldRefusal("incomplete_source_chain")
    kinds = [kind for _, kind in declared.columns]
    expected = {"occupation_group", "activity", "category", declared.weight_kind}
    if "period" in kinds:
        expected.add("period")
    if len(kinds) != len(expected) or set(kinds) != expected:
        raise WorldRefusal("GENDER_SHAPE_UNSUPPORTED")
    names = {kind: name for name, kind in declared.columns}
    if len(set(names.values())) != len(names):
        raise WorldRefusal("GENDER_SHAPE_UNSUPPORTED")
    return _weights(table, declared, names)


def _weights(
    table: FurtherTable, declared: GenderDeclaration, names: dict[str, str]
) -> PreparedGender:
    categories = dict(declared.category_codes)
    occupations = dict(declared.occupations)
    activities = dict(declared.activities)
    strata: dict[tuple[str, str], dict[str, Fraction]] = {}
    seen = set()
    for row in table.rows:
        if set(row) != set(names.values()):
            raise WorldRefusal("GENDER_SHAPE_UNSUPPORTED")
        occupation, activity = row[names["occupation_group"]], row[names["activity"]]
        if (
            occupation not in occupations
            or activity not in activities
            or "*"
            in (occupation, activity, occupations[occupation], activities[activity])
        ):
            raise WorldRefusal("GENDER_SHAPE_UNSUPPORTED")
        category = row[names["category"]]
        if category not in categories:
            raise WorldRefusal("GENDER_CODE_UNCONFIRMED")
        key = (occupations[occupation], activities[activity])
        code = categories[category]
        token = (key, code)
        if token in seen:
            raise WorldRefusal("GENDER_WEIGHT_INVALID")
        seen.add(token)
        raw = row[names[declared.weight_kind]]
        pattern = (
            r"[0-9]+"
            if declared.weight_kind == "whole"
            else r"[0-9]+(?:\.[0-9]+|/[1-9][0-9]*)?"
        )
        if not isinstance(raw, str) or re.fullmatch(pattern, raw) is None:
            raise WorldRefusal("GENDER_WEIGHT_INVALID")
        try:
            strata.setdefault(key, {})[code] = Fraction(raw)
        except ValueError:
            raise WorldRefusal("GENDER_WEIGHT_INVALID") from None
    if not strata:
        raise WorldRefusal("GENDER_WEIGHT_INVALID")
    weights = {}
    for key, values in sorted(strata.items()):
        total = sum(values.values(), Fraction(0))
        if total <= 0 or (declared.weight_kind == "share" and total != 1):
            raise WorldRefusal("GENDER_WEIGHT_INVALID")
        denominator = lcm(*(value.denominator for value in values.values()))
        weights[key] = tuple(
            (code, int(value * denominator)) for code, value in sorted(values.items())
        )
    return PreparedGender("drawn", weights, declared)


def draw_gender(
    prepared: PreparedGender, occupation: str, activity: str, rng: Random
) -> str:
    if prepared.status == "not_drawn":
        return ""
    values = prepared.strata.get((occupation, activity))
    if values is None:
        raise WorldRefusal("GENDER_STRATUM_MISSING")
    draw = rng.randrange(sum(weight for _, weight in values))
    cumulative = 0
    for code, weight in values:
        cumulative += weight
        if draw < cumulative:
            return code
    raise WorldRefusal("GENDER_WEIGHT_INVALID")
