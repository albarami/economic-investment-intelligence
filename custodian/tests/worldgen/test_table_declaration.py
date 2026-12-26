"""Each declaration refusal changes one input; two faults give the earlier code."""

from __future__ import annotations

import hashlib
import json

import pytest

from eii_custodian.worldgen.calibration.declared import read_declaration
from eii_custodian.worldgen.calibration.values import CalibrationError

UNIT = "7"
BASE = {
    "min_companies": 2,
    "min_employees": 3,
    "salary_rounding_unit": UNIT,
}
SHA = "a" * 64
FURTHER = [
    {
        "role": "nationality_mix",
        "file": "SYN-nat.csv",
        "columns": [{"name": "activity", "kind": "activity"}],
        "sha256": SHA,
        "period": "SYN-period",
        "population": "SYN-pop",
    },
    {
        "role": "gender_mix",
        "file": "SYN-gender.csv",
        "columns": [{"name": "activity", "kind": "activity"}],
        "sha256": "b" * 64,
        "period": "SYN-period",
        "population": "SYN-pop",
    },
    {
        "role": "salary_spread",
        "file": "SYN-spread.csv",
        "columns": [{"name": "activity", "kind": "activity"}],
        "sha256": "c" * 64,
        "period": "SYN-period",
        "population": "SYN-pop",
    },
]


def _bytes(raw: object) -> bytes:
    return json.dumps(raw, separators=(",", ":")).encode()


def _refuse(data: bytes, code: str) -> CalibrationError:
    with pytest.raises(CalibrationError) as caught:
        read_declaration(data)
    assert str(caught.value) == code
    assert caught.value.args == (code,)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    return caught.value


def test_standin_declaration_without_further_tables_is_valid() -> None:
    declared = read_declaration(_bytes(BASE))
    assert declared.min_companies == 2
    assert declared.min_employees == 3
    assert declared.further == ()
    assert declared.sha256 == hashlib.sha256(_bytes(BASE)).hexdigest()


def test_valid_declaration_with_three_further_tables() -> None:
    raw = {**BASE, "further_tables": FURTHER}
    declared = read_declaration(_bytes(raw))
    assert tuple(item.role for item in declared.further) == (
        "nationality_mix",
        "gender_mix",
        "salary_spread",
    )


def test_digest_is_of_the_handed_bytes() -> None:
    data = _bytes(BASE)
    declared = read_declaration(data)
    assert declared.sha256 == hashlib.sha256(data).hexdigest()
    other = json.dumps(BASE, indent=2).encode()
    assert hashlib.sha256(other).hexdigest() != declared.sha256
    again = read_declaration(other)
    assert again.sha256 == hashlib.sha256(other).hexdigest()


def test_utf8_bom_is_accepted_and_digest_keeps_the_mark() -> None:
    data = b"\xef\xbb\xbf" + _bytes(BASE)
    declared = read_declaration(data)
    assert declared.sha256 == hashlib.sha256(data).hexdigest()


def test_not_utf8_is_shape() -> None:
    _refuse(b"\xff", "declared_format_shape")


def test_not_json_object_is_shape() -> None:
    _refuse(b"[]", "declared_format_shape")


def test_missing_field_is_shape() -> None:
    raw = dict(BASE)
    del raw["min_companies"]
    _refuse(_bytes(raw), "declared_format_shape")


def test_unknown_field_is_shape() -> None:
    _refuse(_bytes({**BASE, "SYN_extra": 1}), "declared_format_shape")


def test_field_written_twice_at_the_top_is_shape() -> None:
    data = (
        b'{"min_companies":2,"min_companies":3,"min_employees":3,'
        b'"salary_rounding_unit":"7"}'
    )
    _refuse(data, "declared_format_shape")


def test_field_written_twice_in_an_entry_is_shape() -> None:
    data = (
        b'{"min_companies":2,"min_employees":3,"salary_rounding_unit":"7",'
        b'"further_tables":[{"role":"nationality_mix","role":"gender_mix",'
        b'"file":"SYN-nat.csv","columns":[{"name":"activity","kind":"activity"}],'
        b'"sha256":"' + SHA.encode() + b'","period":"SYN-period",'
        b'"population":"SYN-pop"}]}'
    )
    _refuse(data, "declared_format_shape")


def test_field_written_twice_in_a_column_is_shape() -> None:
    data = (
        b'{"min_companies":2,"min_employees":3,"salary_rounding_unit":"7",'
        b'"further_tables":[{"role":"nationality_mix","file":"SYN-nat.csv",'
        b'"columns":[{"name":"activity","name":"area","kind":"activity"}],'
        b'"sha256":"' + SHA.encode() + b'","period":"SYN-period",'
        b'"population":"SYN-pop"}]}'
    )
    _refuse(data, "declared_format_shape")


def test_nesting_too_deep_is_shape() -> None:
    data = b'{"min_companies":' + (b"[" * 200) + b"2" + (b"]" * 200) + b"}"
    _refuse(data, "declared_format_shape")


def test_null_further_tables_is_shape() -> None:
    """The field may stay out. A field that is there holds a list."""
    raw = {**BASE, "further_tables": None}
    _refuse(_bytes(raw), "declared_format_shape")
    assert read_declaration(_bytes({**BASE, "further_tables": []})).further == ()


def test_entry_of_wrong_form_is_shape() -> None:
    raw = {**BASE, "further_tables": ["SYN-not-an-object"]}
    _refuse(_bytes(raw), "declared_format_shape")


def test_role_given_twice_is_shape() -> None:
    first = dict(FURTHER[0])
    second = dict(FURTHER[0])
    second["file"] = "SYN-other.csv"
    raw = {**BASE, "further_tables": [first, second]}
    _refuse(_bytes(raw), "declared_format_shape")


def test_two_roles_with_one_file_is_shape() -> None:
    first = dict(FURTHER[0])
    second = dict(FURTHER[1])
    second["file"] = first["file"]
    raw = {**BASE, "further_tables": [first, second]}
    _refuse(_bytes(raw), "declared_format_shape")


@pytest.mark.parametrize(
    "name", ["companies.csv", "workforce.csv", "declared_format.json"]
)
def test_further_table_reserved_name_is_shape(name: str) -> None:
    entry = dict(FURTHER[0])
    entry["file"] = name
    raw = {**BASE, "further_tables": [entry]}
    _refuse(_bytes(raw), "declared_format_shape")


def test_sha256_not_sixty_four_small_hex_is_shape() -> None:
    entry = dict(FURTHER[0])
    entry["sha256"] = "A" * 64
    raw = {**BASE, "further_tables": [entry]}
    _refuse(_bytes(raw), "declared_format_shape")


def test_blank_period_is_shape() -> None:
    entry = dict(FURTHER[0])
    entry["period"] = ""
    raw = {**BASE, "further_tables": [entry]}
    _refuse(_bytes(raw), "declared_format_shape")


def test_blank_population_is_shape() -> None:
    entry = dict(FURTHER[0])
    entry["population"] = "   "
    raw = {**BASE, "further_tables": [entry]}
    _refuse(_bytes(raw), "declared_format_shape")


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(True, id="boolean"),
        pytest.param(0, id="zero"),
        pytest.param(-1, id="negative"),
        pytest.param(1.5, id="fraction"),
        pytest.param("2", id="text"),
    ],
)
def test_minimum_not_whole_from_one(value: object) -> None:
    raw = {**BASE, "min_companies": value}
    _refuse(_bytes(raw), "declared_format_minimum")


@pytest.mark.parametrize(
    "value",
    [
        pytest.param(1, id="int"),
        pytest.param(0, id="int-zero"),
        pytest.param("0", id="text-zero"),
        pytest.param("-1", id="negative"),
        pytest.param("1e2", id="exponent"),
        pytest.param("Infinity", id="infinity"),
        pytest.param("NaN", id="nan"),
    ],
)
def test_rounding_unit_not_plain_decimal_above_zero(value: object) -> None:
    raw = {**BASE, "salary_rounding_unit": value}
    _refuse(_bytes(raw), "declared_format_unit")


def test_entry_without_sha256_is_missing_sha256() -> None:
    entry = dict(FURTHER[0])
    del entry["sha256"]
    raw = {**BASE, "further_tables": [entry]}
    _refuse(_bytes(raw), "missing_sha256")


def test_entry_without_period_is_missing_metadata() -> None:
    entry = dict(FURTHER[0])
    del entry["period"]
    raw = {**BASE, "further_tables": [entry]}
    _refuse(_bytes(raw), "missing_metadata")


def test_entry_without_population_is_missing_metadata() -> None:
    entry = dict(FURTHER[0])
    del entry["population"]
    raw = {**BASE, "further_tables": [entry]}
    _refuse(_bytes(raw), "missing_metadata")


def test_two_faults_shape_before_minimum() -> None:
    raw = {**BASE, "SYN_extra": 1, "min_companies": True}
    _refuse(_bytes(raw), "declared_format_shape")


def test_two_faults_minimum_before_unit() -> None:
    raw = {**BASE, "min_companies": True, "salary_rounding_unit": 1}
    _refuse(_bytes(raw), "declared_format_minimum")


def test_two_faults_unit_before_missing_sha256() -> None:
    entry = dict(FURTHER[0])
    del entry["sha256"]
    raw = {**BASE, "salary_rounding_unit": "0", "further_tables": [entry]}
    _refuse(_bytes(raw), "declared_format_unit")


def test_two_faults_missing_sha256_before_missing_metadata() -> None:
    entry = dict(FURTHER[0])
    del entry["sha256"]
    del entry["period"]
    raw = {**BASE, "further_tables": [entry]}
    _refuse(_bytes(raw), "missing_sha256")
