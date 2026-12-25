"""Exact refusal for caller-supplied licence mappings that fail on lookup."""

import hashlib
import json
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest
from custodian.tests.test_worldgen_stock_survivors_seam import cell, licence_row

from eii_custodian.worldgen.calibration.values import CalibrationTable, DeclaredFormat
from eii_custodian.worldgen.employment.inputs import Parameters, WorldRefusal
from eii_custodian.worldgen.employment.stock import _expand_pooled


@pytest.mark.parametrize("error_type", [TypeError, ValueError, KeyError, OSError])
def test_licence_mapping_lookup_has_exact_refusal(
    tmp_path: Path, error_type: type[Exception]
) -> None:
    lookups: list[str] = []

    class FailingLookup(dict[str, str]):
        def get(self, key: Any, default: Any = None) -> Any:
            lookups.append(key)
            raise error_type("SYN-lookup-failure")

    table = CalibrationTable(
        (),
        (cell("1", "*", "s01_09", 1, 1),),
        {},
        DeclaredFormat(1, 1, Decimal(7), "a" * 64),
        ("A",),
    )
    parameters = Parameters(Decimal(0), "excluded", "licences", "b" * 64)
    cache = tmp_path / "SYN-licences.json"
    cache.write_text(json.dumps([licence_row("SYN-code", 1)]))
    digest = hashlib.sha256(cache.read_bytes()).hexdigest()
    mapping = FailingLookup({"SYN-code": "A"})
    assert dict(mapping) == {"SYN-code": "A"}

    with pytest.raises(WorldRefusal) as caught:
        _expand_pooled(table, parameters, cache, digest, mapping)

    assert type(caught.value) is WorldRefusal
    assert str(caught.value) == "licence_input"
    assert lookups == ["SYN-code"]
    assert type(caught.value.__context__) is error_type
