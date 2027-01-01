"""Planted-fault gaps in the record-limit boxes, using invented contracts only."""

from pathlib import Path

import pytest
from custodian.tests.test_dat141_schema_scan import (
    PLANTED_CONTRACT_FIELDS,
    _copy_contracts,
    _plant_property,
    scan_tree,
)


@pytest.mark.parametrize("relative", [case[0] for case in PLANTED_CONTRACT_FIELDS])
@pytest.mark.parametrize(
    ("field", "category"),
    [
        ("sexes", "sex"),
        ("genders", "sex"),
        ("nationalities", "nationality"),
        ("age_bands", "age"),
        ("ages", "age"),
        ("ethnicities", "ethnicity"),
        ("religions", "religion"),
        ("languages", "language"),
        ("dates_of_birth", "age"),
    ],
)
def test_each_json_contract_refuses_plural_personal_fields(
    tmp_path: Path, relative: str, field: str, category: str
) -> None:
    contracts = _copy_contracts(tmp_path)
    assert scan_tree((contracts,), repository=tmp_path).violations == ()
    path = contracts / relative
    _plant_property(path, field)

    assert [
        (item.path, item.field, item.category)
        for item in scan_tree((contracts,), repository=tmp_path).violations
    ] == [(str(path), field, category)]
