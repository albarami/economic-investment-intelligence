"""Public licence refusals retain coverage of hashing and weight accumulation."""

from pathlib import Path
from typing import Any

import pytest
from custodian.tests.test_worldgen_stock import stock_record
from custodian.tests.test_worldgen_stock_survivors_seam import (
    fixture,
    licence_arguments,
)

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.stock import build_december_stock


def non_bytes_cache() -> Any:
    class InventedCache:
        def read_bytes(self) -> object:
            return object()

    return InventedCache()


def test_licence_unhashable_section_has_exact_refusal(tmp_path: Path) -> None:
    args = list(fixture(tmp_path))
    kwargs = licence_arguments(args, tmp_path)
    kwargs["licence_activity_map"] = {"SYN-code": []}

    with pytest.raises(WorldRefusal) as caught:
        build_december_stock(
            *args,
            seed="SYN",
            destination=tmp_path / "out",
            **kwargs,
            input_record=stock_record(args[1]),
        )

    assert type(caught.value) is WorldRefusal
    assert str(caught.value) == "licence_input"
    assert type(caught.value.__context__) is TypeError


def test_licence_non_bytes_cache_has_exact_refusal(tmp_path: Path) -> None:
    args = list(fixture(tmp_path))
    kwargs = licence_arguments(args, tmp_path)
    kwargs["licence_cache"] = non_bytes_cache()

    with pytest.raises(WorldRefusal) as caught:
        build_december_stock(
            *args,
            seed="SYN",
            destination=tmp_path / "out",
            **kwargs,
            input_record=stock_record(args[1]),
        )

    assert type(caught.value) is WorldRefusal
    assert str(caught.value) == "licence_input"
    assert type(caught.value.__context__) is TypeError
