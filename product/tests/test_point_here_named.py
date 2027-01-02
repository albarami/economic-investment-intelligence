"""Each Fact in an honest invented release is named by a slot."""

import pytest
from product.tests.point_here_http_support import homes as homes
from product.tests.point_here_http_support import wide as wide
from product.tests.point_here_named_support import honest_answer


@pytest.mark.parametrize(
    "name",
    [
        "wide",
        "homes",
        "empty tables",
        "tables left out",
        "the four tables left out",
        "unreviewed shop",
        "no outlines of buildings",
        "no parcels and no zoning",
        "prices of one year",
        "price per square metre",
        "published ranges",
        "price of an unknown basis",
    ],
)
def test_every_fact_of_an_honest_answer_is_named_by_a_slot(request, tmp_path, name):
    """The counter-case: an honest answer holds no Fact that no slot names, no
    identifier twice, and no slot that names another figure than its own, at
    every spot of the two files and in both modes."""
    honest_answer(request, tmp_path, name)
