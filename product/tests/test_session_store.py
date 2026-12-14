"""Bounded, locked admission with no fixation, eviction or shared state."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest

from eii_core.shapes import canonical_ring
from eii_product.api.session_store import CapReached, SessionStore
from eii_product.config import ConfigError
from eii_product.tools.make_area import ShapeMiss


@pytest.mark.parametrize("cap", [0, -1, True, 1.5, "3", None])
def test_bad_cap(cap):
    with pytest.raises(ConfigError):
        SessionStore(cap)


def test_admission_cap_no_fixation_no_eviction_restart():
    store = SessionStore(3)
    held = [store.admit("INVENTED-client") for _ in range(3)]
    assert len({s.key for s in held}) == 3
    assert all(s.key != "INVENTED-client" and len(s.key) >= 43 for s in held)
    ring = canonical_ring(((1, 1), (1, 2), (2, 2), (1, 1)))
    identity = held[0].shapes.add(ring)
    assert isinstance(store.admit(None), CapReached)
    assert isinstance(store.admit("INVENTED-unknown"), CapReached)
    assert store.count == 3
    assert store.admit(held[0].key).shapes.find(identity).ring == ring
    assert isinstance(held[1].shapes.find(identity), ShapeMiss)
    assert isinstance(SessionStore(3).shapes(held[0].key).find(identity), ShapeMiss)
    assert isinstance(store.shapes(None).find(identity), ShapeMiss)
    assert store.count == 3


def test_race_for_last_slot():
    store = SessionStore(3)
    store.admit(None)
    store.admit(None)
    barrier = Barrier(2)

    def admit(_):
        barrier.wait()
        return store.admit(None)

    with ThreadPoolExecutor(2) as pool:
        result = list(pool.map(admit, range(2)))
    assert sum(isinstance(item, CapReached) for item in result) == 1
    assert store.count == 3
