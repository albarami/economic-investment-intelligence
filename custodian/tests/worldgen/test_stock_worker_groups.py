"""WorkerGroups refusals: one changed input for each closed code."""

from fractions import Fraction

import pytest

from eii_custodian.worldgen.calibration.values import WorkerGroups, check_worker_groups
from eii_custodian.worldgen.employment.inputs import WorldRefusal

KEYS = ("syn_a", "syn_b")
WEIGHTS = (Fraction(1, 2), Fraction(1, 2))
DIGEST = "a" * 64


def groups(
    keys: tuple[str, ...] = KEYS,
    weights: tuple[object, ...] = WEIGHTS,
) -> WorkerGroups:
    return WorkerGroups(keys, weights, DIGEST)  # type: ignore[arg-type]


def refuses(expected: str, value: WorkerGroups) -> None:
    with pytest.raises(WorldRefusal) as caught:
        check_worker_groups(value)
    assert str(caught.value) == expected
    assert caught.value.__cause__ is None


def test_worker_groups_valid_pair_is_accepted() -> None:
    check_worker_groups(groups())


def test_worker_groups_no_key() -> None:
    refuses("nationality_key", groups(keys=(), weights=()))


def test_worker_groups_empty_key() -> None:
    refuses("nationality_key", groups(keys=("", "syn_b")))


def test_worker_groups_blank_key() -> None:
    refuses("nationality_key", groups(keys=(" ", "syn_b")))


def test_worker_groups_repeated_key() -> None:
    refuses("nationality_key", groups(keys=("syn_a", "syn_a")))


def test_worker_groups_other_key() -> None:
    refuses("nationality_key", groups(keys=("other", "syn_b")))


def test_worker_groups_international_visitors_key() -> None:
    refuses("nationality_key", groups(keys=("international_visitors", "syn_b")))


def test_worker_groups_invented_prefix_key() -> None:
    refuses("nationality_key", groups(keys=("invented_a", "syn_b")))


def test_worker_groups_keys_not_ascending() -> None:
    refuses("nationality_key", groups(keys=("syn_b", "syn_a")))


def test_worker_groups_weight_not_fraction() -> None:
    refuses("nationality_weights", groups(weights=("0.5", Fraction(1, 2))))


def test_worker_groups_negative_weight() -> None:
    refuses(
        "nationality_weights",
        groups(weights=(Fraction(-1, 2), Fraction(3, 2))),
    )


def test_worker_groups_weight_count_mismatch() -> None:
    refuses("nationality_weights", groups(weights=(Fraction(1),)))


def test_worker_groups_weight_sum_not_one() -> None:
    refuses(
        "nationality_weights",
        groups(weights=(Fraction(1, 3), Fraction(1, 3))),
    )


def test_worker_groups_zero_weight_is_allowed() -> None:
    check_worker_groups(groups(weights=(Fraction(0), Fraction(1))))
