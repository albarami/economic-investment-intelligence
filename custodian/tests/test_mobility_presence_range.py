"""Exact ranges on invented inputs, with an independent square-comparison oracle."""

import copy
import inspect
import re
from dataclasses import FrozenInstanceError
from fractions import Fraction
from types import SimpleNamespace

import pytest
import yaml
from custodian.tests.mobility_fixtures import MANIFEST, RULES
from custodian.tests.test_mobility_presence_settings import changed
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.mobility.presence_range import (
    PresenceRangeRules,
    presence_ends,
    read_presence_range_rules,
)


def test_rule_object_cannot_take_caller_numbers():
    with pytest.raises(TypeError, match="unexpected keyword argument 'multiple'"):
        PresenceRangeRules(multiple=2, penetration=Fraction(1, 10), base=50)


@pytest.mark.parametrize(
    "field, value", [("multiple", 2), ("penetration", Fraction(1, 10)), ("base", 50)]
)
def test_each_numeric_field_is_closed(tmp_path, field, value):
    manifest, rules = range_files(tmp_path)
    with pytest.raises(TypeError, match=f"unexpected keyword argument '{field}'"):
        PresenceRangeRules(manifest, rules, "A", **{field: value})


def range_files(directory, *, multiple=2, penetration=Fraction(1, 10), base=50):
    manifest = directory / "range-manifest.yaml"
    manifest.write_text(
        yaml.safe_dump(
            {
                "mob.range_multiple": {
                    "status": "ASSUMED",
                    "value": str(multiple),
                    "range": "1 to 3",
                    "sweep": ["1", "2", "3"],
                },
                "mob.panel_penetration": {
                    "status": "ASSUMED",
                    "value": str(penetration),
                    "range": ["1/10000", "1"],
                    "sweep": ["1/10000", str(penetration), "1"],
                },
            }
        )
    )
    rules = directory / "range-rules.toml"
    rules.write_text(
        re.sub(
            r'(parameter_set = "A"\nrule_code = "round_movement"\nvalue = )"50"',
            rf'\g<1>"{base}"',
            RULES.read_text(),
        )
    )
    return manifest, rules


@pytest.mark.parametrize(
    "multiple, expected", [(1, (900, 1100)), (2, (800, 1200)), (3, (700, 1300))]
)
def test_decision_example_by_hand(tmp_path, multiple, expected):
    # 1 / 0.1 = 10; 1000 * 10 = 10000; 100 * 100 = 10000.
    # Spread = 100 people; subtract/add multiple * 100 to 1000 people.
    # Each end is already a multiple of 50, so it stays there.
    rules = read_presence_range_rules(*range_files(tmp_path, multiple=multiple), "A")
    assert presence_ends(1000, rules) == expected


@pytest.mark.parametrize(
    "multiple, expected", [(1, (0, 100)), (2, (0, 150)), (3, (0, 150))]
)
def test_low_end_cut_at_zero_by_hand(tmp_path, multiple, expected):
    # 50 / 0.05 = 1000; 31**2 < 1000 < 32**2.
    # With multiples 2 and 3 the spread exceeds 50: cut the low end at zero.
    # High ends lie in (81,82), (112,114), (143,146); round up by 50.
    files = range_files(tmp_path, multiple=multiple, penetration=Fraction(1, 20))
    assert presence_ends(50, read_presence_range_rules(*files, "A")) == expected


@pytest.mark.parametrize(
    "multiple, expected", [(1, (100, 200)), (2, (50, 250)), (3, (0, 300))]
)
def test_both_ends_round_outward_by_hand(tmp_path, multiple, expected):
    # 150 / 0.1 = 1500; 38**2 < 1500 < 39**2.
    # For multiple 2 the raw low is (72,74), the high (226,228).
    # Rounding outward by 50 gives 50 and 250 people.
    files = range_files(tmp_path, multiple=multiple)
    assert presence_ends(150, read_presence_range_rules(*files, "A")) == expected


def assert_exact_ends(estimate, rules, ends):
    low, high = ends
    base, penetration, multiple = rules.base, rules.penetration, rules.multiple
    assert 0 <= low <= estimate <= high
    assert low % base == high % base == 0
    # Compare squared integer distances, using the penetration's exact ratio.
    target = multiple**2 * estimate * penetration.denominator
    if low > 0:
        assert (estimate - low) ** 2 * penetration.numerator >= target
    assert (high - estimate) ** 2 * penetration.numerator >= target
    if low + base <= estimate:
        assert (estimate - low - base) ** 2 * penetration.numerator < target
    if high > estimate:
        assert (high - base - estimate) ** 2 * penetration.numerator < target


@settings(max_examples=100, deadline=None)
@given(
    units=st.integers(min_value=0, max_value=10**100),
    base=st.integers(min_value=1, max_value=100),
    multiple=st.integers(min_value=1, max_value=3),
    numerator=st.integers(min_value=1, max_value=1000),
)
@example(units=0, base=50, multiple=2, numerator=100)
@example(units=20, base=50, multiple=2, numerator=100)
@example(units=10**80, base=1, multiple=2, numerator=1000)
@example(units=10**80 + 1, base=1, multiple=2, numerator=1000)
def test_square_oracle_and_monotonicity(
    tmp_path_factory, units, base, multiple, numerator
):
    directory = tmp_path_factory.mktemp("range-property")
    penetration = Fraction(numerator, 1000)
    files = range_files(
        directory, multiple=multiple, penetration=penetration, base=base
    )
    rules = read_presence_range_rules(*files, "A")
    estimate = units * base
    ends = presence_ends(estimate, rules)
    assert_exact_ends(estimate, rules, ends)
    for wider_multiple, wider_penetration in (
        (min(3, multiple + 1), penetration),
        (multiple, penetration / 2),
    ):
        files = range_files(
            directory, multiple=wider_multiple, penetration=wider_penetration, base=base
        )
        wider = read_presence_range_rules(*files, "A")
        low, high = presence_ends(estimate, wider)
        assert_exact_ends(estimate, wider, (low, high))
        assert low <= ends[0] and high >= ends[1]


@pytest.mark.parametrize(
    "estimate", [-50, 1, True, False, 1000.0, "1000", Fraction(1000), None]
)
def test_invalid_estimate_refuses(tmp_path, estimate):
    rules = read_presence_range_rules(*range_files(tmp_path), "A")
    with pytest.raises(Exception) as caught:
        presence_ends(estimate, rules)
    assert type(caught.value) is MobilityRefusal
    assert caught.value.reason == "invalid_presence_estimate"


@pytest.mark.parametrize(
    "field, value",
    [
        ("base", 0),
        ("base", -1),
        ("base", True),
        ("base", 1.0),
        ("multiple", 0),
        ("multiple", -1),
        ("multiple", True),
        ("multiple", Fraction(2)),
        ("penetration", Fraction(0)),
        ("penetration", Fraction(-1, 10)),
        ("penetration", Fraction(11, 10)),
        ("penetration", True),
        ("penetration", 0.1),
        ("penetration", 1),
    ],
)
def test_invalid_rule_value_refuses(tmp_path, field, value):
    rules = read_presence_range_rules(*range_files(tmp_path), "A")
    # Deliberately corrupt one frozen field to exercise the endpoint's boundary too.
    damaged = copy.copy(rules)
    object.__setattr__(damaged, field, value)
    with pytest.raises(Exception) as caught:
        presence_ends(1000, damaged)
    assert type(caught.value) is MobilityRefusal
    assert caught.value.reason == "invalid_presence_rules"


@pytest.mark.parametrize(
    "rules",
    [
        None,
        {},
        2,
        True,
        SimpleNamespace(base=50, multiple=2, penetration=Fraction(1, 10)),
    ],
)
def test_unbound_rules_refuse(rules):
    with pytest.raises(MobilityRefusal, match=r"^invalid_presence_rules$"):
        presence_ends(1000, rules)


def test_no_feed_row_or_numeric_override_is_an_argument(tmp_path):
    assert tuple(inspect.signature(presence_ends).parameters) == ("estimate", "rules")
    rules = read_presence_range_rules(*range_files(tmp_path), "A")
    with pytest.raises(FrozenInstanceError):
        rules.multiple = 3


@pytest.mark.parametrize("key", ["mob.range_multiple", "mob.panel_penetration"])
def test_missing_assumed_entry_refuses(tmp_path, key):
    manifest = changed(tmp_path, key)
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        read_presence_range_rules(manifest, RULES, "A")


@pytest.mark.parametrize("key", ["mob.range_multiple", "mob.panel_penetration"])
def test_changed_assumed_status_refuses(tmp_path, key):
    manifest = changed(tmp_path, key, status="ANCHORED")
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        read_presence_range_rules(manifest, RULES, "A")


@pytest.mark.parametrize("parameter_set", ["A", "B"])
def test_selected_rounding_base_is_from_rules(tmp_path, parameter_set):
    rules = read_presence_range_rules(MANIFEST, RULES, parameter_set)
    assert rules.base == {"A": 50, "B": 100}[parameter_set]
    # sqrt(1500) * 2 is in (76,78): A -> (50,250); B uses estimate 200.
    estimate = 150 if parameter_set == "A" else 200
    expected = (50, 250) if parameter_set == "A" else (100, 300)
    assert presence_ends(estimate, rules) == expected


@pytest.mark.parametrize("parameter_set", ["C", "shared", "", None, True])
def test_unknown_parameter_set_refuses(parameter_set):
    with pytest.raises(MobilityRefusal, match=r"^parameter_set$"):
        read_presence_range_rules(MANIFEST, RULES, parameter_set)


@pytest.mark.parametrize("setting", ["multiple", "penetration", "base"])
def test_each_file_value_moves_the_ends(tmp_path, setting):
    manifest, rules_path = range_files(tmp_path)
    original = presence_ends(150, read_presence_range_rules(manifest, rules_path, "A"))
    if setting == "multiple":
        manifest = changed(tmp_path, "mob.range_multiple", value="3")
    elif setting == "penetration":
        manifest = changed(tmp_path, "mob.panel_penetration", value="0.05")
    else:
        manifest, rules_path = range_files(tmp_path, base=10)
    actual = presence_ends(150, read_presence_range_rules(manifest, rules_path, "A"))
    assert original == (50, 250)
    assert (
        actual
        == {"multiple": (0, 300), "penetration": (0, 300), "base": (70, 230)}[setting]
    )
    assert actual != original


def test_missing_rounding_base_refuses(tmp_path):
    manifest, rules = range_files(tmp_path)
    rules.write_text(
        re.sub(
            r'\[\[rules_version\]\]\nrules_version_id = "[^"\n]+"\nparameter_set = "A"\nrule_code = "round_movement"\n[^\[]*',
            "",
            rules.read_text(),
        )
    )
    with pytest.raises(Exception) as caught:
        read_presence_range_rules(manifest, rules, "A")
    assert type(caught.value) is MobilityRefusal
    assert caught.value.reason == "gate_altered"


@pytest.mark.parametrize("bounds", [[], ["0.05"], ["0.05", "0.1", "0.2"], [True, "1"]])
def test_malformed_penetration_range_refuses(tmp_path, bounds):
    manifest = changed(tmp_path, "mob.panel_penetration", range=bounds)
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        read_presence_range_rules(manifest, RULES, "A")


@pytest.mark.parametrize(
    "fields, reason",
    [
        ({"value": "0"}, "missing_calibration"),
        ({"value": True}, "missing_calibration"),
        ({"value": "0.15"}, "missing_calibration"),
        ({"value": "0.3"}, "missing_calibration"),
        (
            {"value": "1.1", "range": ["0.05", "1.1"], "sweep": ["0.05", "1.1"]},
            "invalid_presence_rules",
        ),
    ],
)
def test_invalid_penetration_entry_refuses(tmp_path, fields, reason):
    manifest = changed(tmp_path, "mob.panel_penetration", **fields)
    with pytest.raises(MobilityRefusal, match=f"^{reason}$"):
        read_presence_range_rules(manifest, RULES, "A")


def test_textual_penetration_range_still_works(tmp_path):
    manifest = changed(tmp_path, "mob.panel_penetration", range="0.05 to 0.2")
    assert presence_ends(1000, read_presence_range_rules(manifest, RULES, "A")) == (
        800,
        1200,
    )
