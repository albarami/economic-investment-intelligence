"""Each Fact in an honest invented release is named by a slot."""

import pytest
from product.tests.point_here_named_support import honest_answer


@pytest.mark.parametrize(
    "name",
    [
        "unchanged",
        "no electricity, empty",
        "no electricity, water alone",
        "two publishers of stations",
        "changed rows",
        "second line of the utility chain",
        "catchment of 1",
        "catchment of 2",
        "protection zone of 1",
        "protection zone of 2",
    ],
)
def test_every_fact_of_an_honest_answer_is_named_by_a_slot(request, tmp_path, name):
    """The counter-case: an honest answer holds no Fact that no slot names, no
    identifier twice, and no slot that names another figure than its own, at
    every spot of the two files and in both modes."""
    honest_answer(request, tmp_path, name)
