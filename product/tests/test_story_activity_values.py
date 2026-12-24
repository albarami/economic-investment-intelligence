"""S3-T10: which values of ``activity`` the inputs of the story take.

Leaving the key out is the one new thing. A key that is there is taken exactly
when the rule that stood before takes it, and that rule is written out here.
"""

from __future__ import annotations

import re

from hypothesis import given, settings
from hypothesis import strategies as st
from pydantic import ValidationError

from eii_product.assistant.playbooks.inputs import Inputs

AREA = {"pin": {"lat": 25.0, "lon": 51.0}}
CODE_LETTERS = "ABCXYZabcxyz0189_-"
DIGITS = "0123456789"


def stood_before(value: object) -> bool:
    """The rule of the field before it became optional, as a literal."""
    return (
        isinstance(value, str)
        and re.fullmatch(r"[A-Za-z0-9_-]+", value) is not None
        and len(value) <= 200
        and not (value.isdigit() and len(value) in {8, 11})
    )


def of_length(alphabet: str, sizes: list[int]) -> st.SearchStrategy[str]:
    return st.sampled_from(sizes).flatmap(
        lambda size: st.text(alphabet, min_size=size, max_size=size)
    )


VALUES = st.one_of(
    st.none(),
    st.booleans(),
    st.integers(),
    st.floats(allow_nan=False),
    st.text(),
    st.text(CODE_LETTERS + " \n\u0661", max_size=12),
    of_length(DIGITS, [7, 8, 9, 10, 11, 12]),
    of_length(CODE_LETTERS, [199, 200, 201]),
    st.lists(st.text(CODE_LETTERS, max_size=4), max_size=2),
    st.dictionaries(st.text(max_size=3), st.text(max_size=3), max_size=1),
)


@settings(max_examples=400, deadline=None)
@given(value=VALUES)
def test_a_given_activity_is_taken_exactly_as_before(value: object) -> None:
    try:
        taken = Inputs.model_validate({**AREA, "activity": value})
    except ValidationError:
        assert not stood_before(value), repr(value)
        return
    assert stood_before(value), repr(value)
    assert type(taken.activity) is str
    assert taken.activity == value
