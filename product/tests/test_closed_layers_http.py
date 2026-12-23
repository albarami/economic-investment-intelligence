"""A layer without a reader stays closed on a mounted release (ruling L-7269)."""

import pytest
from product.tests.test_mounted_release_http import loaded as loaded
from product.tests.test_mounted_release_http import mounted as mounted

from eii_product.api.layers import CLOSED_LAYER_KEYS, LAYER_KEY
from eii_product.api.public_layers import PUBLIC_LAYER_KEYS

# Written out, not derived: whoever opens a layer changes this list by hand.
WITHOUT_A_READER = (
    "closures",
    "crowd_density",
    "firm_density",
    "flows",
    "licence_density",
    "openings",
    "presence",
    "release_units",
    "traffic",
    "transit_riders",
)


@pytest.mark.parametrize("key", WITHOUT_A_READER)
def test_a_layer_without_a_reader_answers_501(mounted, key):
    client, *_ = mounted
    response = client.get("/api/layers/" + key)
    assert response.status_code == 501
    assert response.json() == {
        "error": {"code": "NOT_IMPLEMENTED", "reason": "not_implemented"}
    }


def test_the_list_holds_every_closed_layer_without_a_reader():
    without = CLOSED_LAYER_KEYS - set(PUBLIC_LAYER_KEYS) - {LAYER_KEY}
    assert set(WITHOUT_A_READER) == without
