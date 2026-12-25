"""H2 housing classes on invented persons and exact manifest shares."""

from __future__ import annotations

import hashlib
import importlib.util
import json
from collections import Counter
from dataclasses import FrozenInstanceError, replace
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from pathlib import Path
from types import MappingProxyType
from unittest.mock import Mock, call

import pytest
import yaml
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.conformance.tally import Tally
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.residence import classes
from eii_custodian.worldgen.residence.classes import HousingClass, draw_classes
from eii_custodian.worldgen.residence.parameters import GROUPS, read_parameters

MANIFEST = Path(__file__).resolve().parents[2] / "worldgen/calibration_manifest.yaml"
BASE = read_parameters(MANIFEST)
SEEDS = st.text(alphabet="SYN-invented-abcdefgh", min_size=1, max_size=16)


def _persons(size, groups=GROUPS):
    return tuple(
        (f"SYN-invented-{group}-{index:03d}", group)
        for group in groups
        for index in range(size)
    )


def _parameters(unknown="0", shares=None):
    return replace(
        BASE,
        residence_not_measured=unknown,
        labour_accommodation_share=MappingProxyType(
            dict(BASE.labour_accommodation_share) if shares is None else shares
        ),
    )


def _expected(size, share):
    # An independent decimal oracle; the producer uses exact rational arithmetic.
    with localcontext() as context:
        context.prec = 100
        return int((size * Decimal(share)).to_integral_value(rounding=ROUND_HALF_EVEN))


def _counts(persons, result):
    groups = dict(persons)
    return Counter((groups[row.person_id], row.housing_class) for row in result)


@settings(deadline=None)
@example(size=10, seed="SYN-half-up")
@example(size=30, seed="SYN-half-down")
@given(size=st.integers(min_value=10, max_value=40), seed=SEEDS)
def test_labour_count_is_exact_in_each_group(size, seed):
    persons = _persons(size)
    for shares, unknown in (
        (dict.fromkeys(GROUPS, "0"), BASE.residence_not_measured),
        (dict(BASE.labour_accommodation_share), BASE.residence_not_measured),
        (dict.fromkeys(GROUPS, "0.90"), "0"),
    ):
        parameters = _parameters(unknown=unknown, shares=shares)
        result = draw_classes(persons, parameters, seed)
        assert len(result) == len(persons)
        counts = _counts(persons, result)
        for group in GROUPS:
            assert counts[group, "labour_accommodation"] == _expected(
                size, shares[group]
            )
            assert (
                sum(
                    counts[group, kind]
                    for kind in ("unknown", "family_housing", "labour_accommodation")
                )
                == size
            )


def test_counts_follow_a_changed_manifest(tmp_path):
    document = yaml.safe_load(MANIFEST.read_bytes())
    for index, group in enumerate(GROUPS, start=1):
        value = str(Decimal(index) / Decimal(40))
        entry = document[f"res.labour_accommodation_share.{group}"]
        entry["value"] = value
        entry["sweep"].append(value)
    changed = tmp_path / "SYN-invented-calibration.yaml"
    changed.write_text(yaml.safe_dump(document))
    parameters = read_parameters(changed)
    persons = _persons(40)
    original = _counts(persons, draw_classes(persons, BASE, "SYN-changed-manifest"))
    counts = _counts(persons, draw_classes(persons, parameters, "SYN-changed-manifest"))
    for index, group in enumerate(GROUPS, start=1):
        assert counts[group, "labour_accommodation"] == index
        assert (
            counts[group, "labour_accommodation"]
            != original[group, "labour_accommodation"]
        )


@settings(deadline=None)
@example(size=50, share="0.01", seed="SYN-half-down")
@example(size=150, share="0.01", seed="SYN-half-up")
@example(size=10, share="0.149999999999999999999999999999", seed="SYN-exact")
@example(size=10, share="1", seed="SYN-all-unknown")
@given(
    size=st.integers(min_value=10, max_value=400),
    share=st.sampled_from(("0", "0.01", "0.03", "0.08", "0.5", "1")),
    seed=SEEDS,
)
def test_unknown_count_is_exact(size, share, seed):
    persons = _persons(size, ("1",))
    result = draw_classes(persons, _parameters(unknown=share, shares={"1": "0"}), seed)
    counts = Counter(row.housing_class for row in result)
    assert counts["unknown"] == _expected(size, share)
    assert counts["family_housing"] == size - _expected(size, share)
    assert counts["labour_accommodation"] == counts["institution"] == 0
    assert len(result) == len({row.person_id for row in result}) == size
    assert {row.person_id for row in result} == {person for person, _group in persons}
    assert tuple(row.person_id for row in result) == tuple(sorted(dict(persons)))
    if share in {"0.01", "0.03", "0.08"}:
        parameters = _parameters(unknown=share, shares={"1": "0.5"})
        mixed = draw_classes(persons, parameters, seed)
        assert Counter(row.housing_class for row in mixed)[
            "labour_accommodation"
        ] == _expected(size, "0.5")


@pytest.mark.parametrize("unknown", (3, 4, 6, 16))
def test_suite_refuses_unknown_at_two_percent(tmp_path, unknown):
    # Copy the existing guard: its deletion plant never edits conformance/.
    source = MANIFEST.parent.parent / "src/eii_custodian/conformance/rules_residence.py"
    copied = tmp_path / "SYN_invented_rules.py"
    copied.write_bytes(source.read_bytes())
    spec = importlib.util.spec_from_file_location("SYN_invented_rules", copied)
    assert spec is not None and spec.loader is not None
    rules = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rules)
    rows = tuple(
        {
            "person_id": f"SYN-invented-person-{index}",
            "as_of_date": "2026-12-31",
            "residence_cell": "SYN-invented-cell",
            "cell_status": "resolved",
            "housing_class": "unknown" if index < unknown else "family_housing",
        }
        for index in range(200)
    )
    tally = Tally()
    rules.check_residence(tally, rows, {"SYN-invented-cell": ("8", "true")})
    reasons = [(entry.rule_id, entry.reason) for entry in tally.entries()]
    assert reasons == ([] if unknown == 3 else [("DAT-54", "QUALITY_SHARE_MISMATCH")])


@settings(deadline=None)
@given(order=st.permutations(tuple(range(40))), seed=SEEDS)
def test_input_order_changes_nothing(order, seed):
    persons = _persons(40, ("1",))
    parameters = _parameters(unknown="0.08", shares={"1": "0.5"})
    expected = draw_classes(persons, parameters, seed)
    assert (
        draw_classes((persons[index] for index in order), parameters, seed) == expected
    )
    assert draw_classes(reversed(persons), parameters, seed) == expected
    assert tuple(row.person_id for row in expected) == tuple(sorted(dict(persons)))


def test_too_few_known_persons():
    persons = _persons(10, ("1",))
    parameters = _parameters(unknown="0.5", shares={"1": "0.90"})
    with pytest.raises(WorldRefusal, match=r"^homes_class_infeasible$"):
        draw_classes(persons, parameters, "SYN-infeasible")
    feasible = replace(parameters, residence_not_measured="0")
    result = draw_classes(persons, feasible, "SYN-infeasible")
    assert Counter(row.housing_class for row in result)["labour_accommodation"] == 9
    edge = replace(parameters, residence_not_measured="0.1")
    assert Counter(
        row.housing_class for row in draw_classes(persons, edge, "SYN-infeasible")
    ) == {"unknown": 1, "labour_accommodation": 9}


@pytest.mark.parametrize("group", ("0", "SYN-foreign", "10", "missing_share"))
def test_foreign_group(group):
    parameters = _parameters(shares={"unmapped": "0", "0": "0"})
    persons = _persons(10, ("unmapped",))
    assert len(draw_classes(persons, parameters, "SYN-group")) == 10
    foreign = "1" if group == "missing_share" else group
    planted = ((persons[0][0], foreign), *persons[1:])
    with pytest.raises(WorldRefusal, match=r"^homes_group_unknown$"):
        draw_classes(planted, parameters, "SYN-group")


@pytest.mark.parametrize("group", ("1", "2"))
def test_duplicate_person_refused(group):
    persons = _persons(10, ("1",))
    parameters = _parameters()
    assert len(draw_classes(persons, parameters, "SYN-duplicate")) == 10
    duplicate = (persons[0][0], group)
    with pytest.raises(WorldRefusal, match=r"^homes_person_duplicate$"):
        draw_classes((*persons, duplicate), parameters, "SYN-duplicate")


@pytest.mark.parametrize("share", ("SYN-invalid", "1/0", "-0.01", "1.01", 0.15, None))
@pytest.mark.parametrize("field", ("unknown", "labour"))
def test_invalid_share_refused(field, share):
    parameters = _parameters(shares={"1": "0"})
    persons = _persons(10, ("1",))
    assert len(draw_classes(persons, parameters, "SYN-share")) == 10
    if field == "unknown":
        parameters = replace(parameters, residence_not_measured=share)
    else:
        parameters = replace(
            parameters, labour_accommodation_share=MappingProxyType({"1": share})
        )
    with pytest.raises(Exception) as error:
        draw_classes(persons, parameters, "SYN-share")
    assert isinstance(error.value, WorldRefusal)
    assert str(error.value) == "homes_share_invalid"


def test_frozen_class_fraction_shares_and_keyed_groups():
    parameters = _parameters(unknown="1/8", shares={"1": "1/4", "2": "1/4"})
    persons = _persons(40, ("1", "2"))
    result = draw_classes(persons, parameters, "SYN-fraction")
    assert isinstance(result, tuple)
    assert all(isinstance(row, HousingClass) for row in result)
    assert Counter(row.housing_class for row in result) == {
        "unknown": 10,
        "labour_accommodation": 20,
        "family_housing": 50,
    }
    assert _counts(persons, result)["1", "labour_accommodation"] == 10
    with pytest.raises(FrozenInstanceError):
        result[0].housing_class = "institution"
    assert draw_classes((), parameters, "SYN-fraction") == ()
    # The same person identifiers in different groups must use different draws.
    first = _persons(40, ("1",))
    second = tuple((person, "2") for person, _group in first)
    parameters = _parameters(shares={"1": "0.5", "2": "0.5"})
    assert draw_classes(first, parameters, "SYN-keyed") != draw_classes(
        second, parameters, "SYN-keyed"
    )
    assert draw_classes(first, parameters, "SYN-keyed") != draw_classes(
        first, parameters, "SYN-other-seed"
    )


class _Reverse:
    def shuffle(self, values):
        values.reverse()


def test_each_draw_names_its_own_stream(monkeypatch):
    streams = Mock(side_effect=lambda seed, name: _Reverse())
    monkeypatch.setattr(classes, "stream", streams)
    persons = _persons(10, ("1", "2"))
    parameters = _parameters(unknown="0.1", shares={"1": "0.5", "2": "0.5"})
    result = draw_classes(persons, parameters, "SYN-names")
    assert streams.call_args_list == [
        call("SYN-names", "homes.v1.unknown"),
        call("SYN-names", "homes.v1.class:1"),
        call("SYN-names", "homes.v1.class:2"),
    ]
    assert [row.person_id for row in result if row.housing_class == "unknown"] == [
        "SYN-invented-2-008",
        "SYN-invented-2-009",
    ]


CLASS_DRAW_SHA256 = "4ac6fa8112f9466e73888bc2ef5925edd98f9d2884a29676062677bf41687f78"


def test_class_draw_is_unchanged():
    persons = _persons(40)
    result = draw_classes(persons, BASE, "SYN-pinned")
    payload = json.dumps(
        [(row.person_id, row.housing_class) for row in result],
        separators=(",", ":"),
    ).encode()
    assert hashlib.sha256(payload).hexdigest() == CLASS_DRAW_SHA256
