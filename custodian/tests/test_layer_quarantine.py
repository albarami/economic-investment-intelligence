"""Versioned projection quarantine in release records and assembly replay."""

from __future__ import annotations

import json

import pytest
from custodian.tests.test_layer_withholding import (
    _assembly,
    _expected,
    _replace,
    _row,
    _table,
    invented_layers,
)
from pydantic import ValidationError

from eii_core.manifest import canonical_json
from eii_custodian.release.assembly import build
from eii_custodian.release.layer_withholding import PATH, record_bytes

QUARANTINE_KEYS = (
    "pub_place.name",
    "pub_place_fsq.name",
    "gazetteer_landmark.name_en",
    "fdi_projects.description",
)
CASES = (
    ("pub_place", "pub_place.name", "name", "SYN Place 2A\u0661B"),
    ("pub_place_fsq", "pub_place_fsq.name", "name", "SYN FSQ 2A\u200fB"),
    (
        "gazetteer",
        "gazetteer_landmark.name_en",
        "name_en",
        "SYN Landmark 2A\tB",
    ),
    (
        "fdi_projects",
        "fdi_projects.description",
        "description",
        "SYN Description 2A\u00adB",
    ),
)


def _expected_v2(field: str, layers: dict | None = None) -> dict:
    return {
        "version": 2,
        "layers": _expected()["layers"] if layers is None else layers,
        "quarantine": {key: int(key == field) for key in QUARANTINE_KEYS},
    }


def _record_or_none(tables) -> dict | None:
    try:
        return json.loads(record_bytes(tables))
    except ValidationError:
        return None


def _with_value(tables, table: str, field: str, value: str):
    row = _row(tables, table, **{field: value})
    rows = [row, *list(_table(tables, table).rows[1:])]
    return _replace(tables, table, rows)


@pytest.mark.parametrize("table,field_key,column,value", CASES)
def test_each_admitted_field_writes_v2_without_changing_withheld_or_v1(
    table, field_key, column, value
):
    tables = _with_value(invented_layers(), table, column, value)
    record = _record_or_none(tables)
    assert record is not None, "an admitted character still raises at release build"
    assert record == _expected_v2(field_key)
    assert record["layers"] == _expected()["layers"]
    assert set(record) == {"version", "layers", "quarantine"}
    assert set(record["quarantine"]) == set(QUARANTINE_KEYS)
    assert all(type(count) is int for count in record["quarantine"].values())

    clean = invented_layers()
    assert record_bytes(clean) == canonical_json(_expected()).encode("utf-8")

    if table == "pub_place":
        unlisted = _with_value(invented_layers(), table, column, "SYN Place 2A\u200dB")
        with pytest.raises(ValidationError, match="published_text_character"):
            record_bytes(unlisted)
        for hard_table, hard_column, hard_value in (
            ("pub_poi_comm", "name", "SYN Commercial 2A\u0661B"),
            ("fdi_projects", "company", "SYN Company 2A\u0661B"),
            ("gazetteer", "place_key", "SYN-key-2A\u0661B"),
        ):
            hard = _with_value(invented_layers(), hard_table, hard_column, hard_value)
            with pytest.raises(ValidationError, match="published_text_character"):
                record_bytes(hard)
    if table == "pub_place_fsq":
        mixed = _with_value(invented_layers(), table, column, "SYN FSQ 2A\u0661\u200fB")
        with pytest.raises(ValidationError, match="published_text_character"):
            record_bytes(mixed)


def test_quarantined_fdi_description_keeps_other_field_events():
    tables = invented_layers()
    row = _row(
        tables,
        "fdi_projects",
        description="SYN Description 2A\u00adB",
        sector=" INVENTED Sector 2",
        location_text="x" * 200 + "2",
    )
    tables = _replace(
        tables, "fdi_projects", [row, *list(_table(tables, "fdi_projects").rows[1:])]
    )
    record = _record_or_none(tables)
    assert record is not None, "the quarantined description stopped the FDI project"
    layers = json.loads(json.dumps(_expected()["layers"]))
    layers["fdi_projects"]["withheld_count"] += 2
    layers["fdi_projects"]["by_reason_key"]["published_text_form"] += 1
    layers["fdi_projects"]["by_reason_key"]["published_text_length"] += 1
    assert record == _expected_v2("fdi_projects.description", layers)


def test_assembly_recomputes_v2_and_refuses_a_wrong_quarantine_count(tmp_path):
    tables = _with_value(invented_layers(), "pub_place", "name", "SYN Place 2A\u0661B")
    correct = canonical_json(_expected_v2("pub_place.name")).encode("utf-8")
    correct_cache = tmp_path / "INVENTED-correct-v2"
    _assembly(correct_cache, tables, PATH, correct)
    try:
        build(correct_cache, tmp_path / "INVENTED-correct-output")
        built = True
    except ValueError:
        built = False
    assert built, "assembly did not accept the recomputed version 2 record"

    wrong = _expected_v2("pub_place.name")
    wrong["quarantine"]["pub_place.name"] = 2
    wrong_cache = tmp_path / "INVENTED-wrong-v2"
    _assembly(wrong_cache, tables, PATH, canonical_json(wrong).encode("utf-8"))
    with pytest.raises(ValueError, match=r"\Aassembly_input_refused\Z"):
        build(wrong_cache, tmp_path / "INVENTED-wrong-output")
