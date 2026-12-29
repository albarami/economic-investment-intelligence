"""Every query a public layer runs is named by that layer's descriptor."""

from product.tests.test_mounted_release_http import loaded as loaded
from product.tests.test_mounted_release_http import mounted as mounted

from eii_product.store.parity import TracingStore
from eii_product.tools.registry import public_layer_descriptors

NIGHT_LIGHTS_MONTH = "2026-03"


def _ran(store, tool):
    found: list[str] = []
    inputs = (
        {"month_key": NIGHT_LIGHTS_MONTH} if tool.key == "layer:night_lights" else {}
    )
    tool.run(TracingStore(store, found), inputs)
    return found


def test_every_query_a_layer_ran_is_named_by_its_descriptor(mounted):
    """None that ran is missing from the descriptor, for every public layer."""
    _client, store, _rows = mounted
    missing = {}
    for tool in public_layer_descriptors():
        unnamed = set(_ran(store, tool)) - set(tool.queries)
        if unnamed:
            missing[tool.key] = sorted(unnamed)
    assert missing == {}


def test_land_prices_queries_that_ran_are_already_named(mounted):
    """Counter-case: land_prices already names every query it runs."""
    _client, store, _rows = mounted
    tool = next(
        item for item in public_layer_descriptors() if item.key == "layer:land_prices"
    )
    ran = set(_ran(store, tool))
    assert ran <= set(tool.queries)
    assert "layer_land_prices" in ran
    assert "layer_district_geometry" in ran
