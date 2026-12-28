"""The municipality sum is the only point metric using this method."""

import pytest

from eii_product.api import release


def test_licence_method_is_exclusive() -> None:
    assert release.method_key_of("municipality_licences_active") == "licences_added"
    assert {
        metric
        for metric, method in release._METHOD_OF_METRIC.items()
        if method == "licences_added"
    } == {"municipality_licences_active"}


def test_unknown_licence_method_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(
        release._METHOD_OF_METRIC, "municipality_licences_active", "unknown"
    )
    with pytest.raises(ValueError, match=r"^chain_refused$"):
        release.method_key_of("municipality_licences_active")
