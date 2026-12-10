"""One reviewed age equivalence; invented counts and geography only."""

from pathlib import Path

import pytest
import yaml
from custodian.tests.test_additions_splits import (
    RECEIPT,
    REVIEW,
    _cross,
    _pop,
    _population_age_sex_row,
)

from eii_custodian.publicdata.additions.build import parsers
from eii_custodian.publicdata.additions.common import AdditionError


def _age(tmp_path: Path, labels: list[tuple[object, object]], review=None):
    entry = _pop()
    raw = [
        {
            **_population_age_sex_row(entry),
            "age_groups_in_years": age,
            "fy_t_l_mr_blsnwt": twin,
        }
        for age, twin in labels
    ]
    parser = parsers()[entry.source_id]
    return parser(entry, raw, RECEIPT, review or {}, _cross(tmp_path))


@pytest.mark.parametrize(
    "age,twin",
    [
        ("80 and Over", "80 and Over"),
        ("80 and Over", "80 +"),
        ("80 +", "80 and Over"),
        ("80 +", "80 +"),
    ],
)
def test_alias_and_twins_probe(tmp_path: Path, age: str, twin: str) -> None:
    parsed = _age(tmp_path, [(age, twin)])
    assert parsed.rows[0]["age_group"] == "80 +"


@pytest.mark.parametrize(
    "label", ["SYN unlisted", "80 and over", "80  and Over", "80 and Over "]
)
def test_unlisted_and_near_alias_refuse(tmp_path: Path, label: str) -> None:
    with pytest.raises(AdditionError, match=r"^category_unlisted$"):
        _age(tmp_path, [(label, "")])


def test_other_twin_refuses(tmp_path: Path) -> None:
    with pytest.raises(AdditionError, match=r"^category_unlisted$"):
        _age(tmp_path, [("80 +", "75 - 79")])


@pytest.mark.parametrize("other", ["80 +", "80 and Over"])
def test_duplicate_resolved_key_refuses(tmp_path: Path, other: str) -> None:
    with pytest.raises(AdditionError, match=r"^duplicate_key$"):
        _age(tmp_path, [("80 +", "80 +"), (other, "80 +")])


def _review():
    return yaml.safe_load((REVIEW / "additions_splits.yaml").read_text())


def test_alias_map_is_two_reviewed_pairs() -> None:
    assert _review()["vocab"]["ages_population_aliases"] == {
        "80 and Over": "80 +",
        "80 فأكثر": "80 +",
    }


@pytest.mark.parametrize(
    "bad",
    [None, [], "SYN", {1: "80 +"}, {"SYN": 1}, {"SYN": "SYN absent"}, {"80 +": "80 +"}],
)
def test_malformed_alias_map_refuses_on_load(tmp_path: Path, bad: object) -> None:
    review = _review()
    review["vocab"]["ages_population_aliases"] = bad
    # No alias-bearing row: validation must occur at load, before any row.
    with pytest.raises(AdditionError, match=r"^field_map_unreadable$"):
        _age(tmp_path, [("1 - 4", "1 - 4")], review)
