"""Strict version 2 installation and independent served-projection stage checks."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from test_s3_t28_withholding import IDENTITY, LAYERS, PATH, valid_record

from eii_core.manifest import canonical_json
from operations.common import Refusal
from operations.install import read_layer_withholding

QUARANTINE_KEYS = (
    "pub_place.name",
    "pub_place_fsq.name",
    "gazetteer_landmark.name_en",
    "fdi_projects.description",
)
TABLES = (
    "pub_poi_comm",
    "gazetteer",
    "fdi_projects",
    "pub_place",
    "pub_place_fsq",
    "pub_health_centre",
    "pub_rail_plan",
)


def valid_v2() -> dict[str, Any]:
    record = valid_record()
    record["version"] = 2
    record["quarantine"] = {key: 0 for key in QUARANTINE_KEYS}
    record["quarantine"]["pub_place.name"] = 1
    return record


def checked(tmp_path: Path, record: dict[str, Any]) -> SimpleNamespace:
    body = json.dumps(
        record, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    report = tmp_path / PATH
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_bytes(body)
    return SimpleNamespace(
        folder=tmp_path,
        document=dict(
            release_id=IDENTITY,
            artefacts=[dict(path=PATH, sha256=hashlib.sha256(body).hexdigest())],
        ),
    )


def read_or_none(checked_record: Any) -> tuple[dict[str, Any], ...] | None:
    try:
        return read_layer_withholding(checked_record, IDENTITY)
    except Refusal:
        return None


def mutate(record: dict[str, Any], case: str) -> None:
    if case == "missing-root":
        del record["quarantine"]
    elif case == "extra-root":
        record["INVENTED-extra"] = 0
    elif case == "missing-quarantine":
        del record["quarantine"]["pub_place.name"]
    elif case == "extra-quarantine":
        record["quarantine"]["INVENTED-extra"] = 0
    elif case == "boolean":
        record["quarantine"]["pub_place.name"] = True
    elif case == "negative":
        record["quarantine"]["pub_place.name"] = -1
    elif case == "string":
        record["quarantine"]["pub_place.name"] = "1"
    elif case == "float":
        record["quarantine"]["pub_place.name"] = 1.0
    elif case == "all-zero":
        record["quarantine"] = {key: 0 for key in QUARANTINE_KEYS}
    elif case == "all-zero-later-invalid":
        record["quarantine"] = {key: 0 for key in QUARANTINE_KEYS}
        record["quarantine"]["fdi_projects.description"] = False
    elif case == "wrong-version":
        record["version"] = 3
    else:
        raise AssertionError(case)


@pytest.mark.parametrize(
    "case",
    [
        "missing-root",
        "extra-root",
        "missing-quarantine",
        "extra-quarantine",
        "boolean",
        "negative",
        "string",
        "float",
        "all-zero",
        "all-zero-later-invalid",
        "wrong-version",
    ],
)
def test_v2_schema_refusals_after_a_valid_v2_control(tmp_path: Path, case: str) -> None:
    control = valid_v2()
    valid = read_or_none(checked(tmp_path, control))
    assert (tmp_path / PATH).read_bytes() == canonical_json(control).encode("utf-8"), (
        "valid version 2 schema control was not written as canonical bytes"
    )
    assert valid is not None, "a valid version 2 record was refused"
    assert len(valid) == 6

    corrupt = valid_v2()
    mutate(corrupt, case)
    with pytest.raises(Refusal, match=r"\Awithholding_record_invalid\Z"):
        read_layer_withholding(checked(tmp_path, corrupt), IDENTITY)


def test_v1_read_and_rollback_rows_stay_unchanged(tmp_path: Path) -> None:
    v2_record = valid_v2()
    v2 = read_or_none(checked(tmp_path, v2_record))
    assert (tmp_path / PATH).read_bytes() == canonical_json(v2_record).encode(
        "utf-8"
    ), "valid version 2 rollback control was not written as canonical bytes"
    assert v2 is not None, "version 2 support is missing"
    v1_record = valid_record()
    v1 = read_layer_withholding(checked(tmp_path, v1_record), IDENTITY)
    assert (tmp_path / PATH).read_bytes() == canonical_json(v1_record).encode(
        "utf-8"
    ), "valid version 1 rollback control was not written as canonical bytes"
    assert v2 == v1
    assert all(
        set(row) == {"release_id", "layer_key", "withheld_count", "by_reason_key"}
        for row in v1
    )


def stage_record(quarantine_field: str | None = None) -> dict[str, Any]:
    record = valid_record()
    for layer in record["layers"].values():
        layer["withheld_count"] = 0
        layer["by_reason_key"] = {key: 0 for key in layer["by_reason_key"]}
    if quarantine_field is not None:
        record["version"] = 2
        record["quarantine"] = {key: 0 for key in QUARANTINE_KEYS}
        record["quarantine"][quarantine_field] = 1
    return record


def stage_inputs(
    *,
    stored: dict[str, list[dict[str, Any]]] | None = None,
    served: dict[str, list[dict[str, Any]]] | None = None,
) -> tuple[dict[str, list[dict[str, Any]]], dict[str, list[dict[str, Any]]]]:
    stored_rows: dict[str, list[dict[str, Any]]] = {name: [] for name in TABLES}
    served_features: dict[str, list[dict[str, Any]]] = {name: [] for name in LAYERS}
    stored_rows.update(stored or {})
    served_features.update(served or {})
    return stored_rows, served_features


def stage_function() -> Callable[..., dict[str, Any]]:
    from operations import install

    function = getattr(install, "withholding_stage_check", None)
    assert callable(function), "the independent stage check is missing"
    return cast(Callable[..., dict[str, Any]], function)


def assert_count_digest_only(result: Any) -> None:
    if isinstance(result, dict):
        for key, value in result.items():
            assert key in {
                "layers",
                "fdi_descriptions",
                "expected",
                "actual",
                "sha256",
                *LAYERS,
            }
            assert_count_digest_only(value)
    elif isinstance(result, int):
        assert result >= 0
    else:
        assert isinstance(result, str) and len(result) == 64
        int(result, 16)


def test_stage_check_refuses_a_wrong_feature_count_and_leaks_no_text() -> None:
    check = stage_function()
    stored, served = stage_inputs(
        stored={
            "pub_place": [
                {"place_id": "SYN-quarantined", "name": "SYN Place 2A\u0661B"},
                {"place_id": "SYN-clean", "name": "SYN Clean 2"},
            ]
        },
        served={"public_places": [{"feature_id": "public_places:SYN-clean"}]},
    )
    record = stage_record("pub_place.name")
    result = check(record, stored, served, [])
    assert result["layers"]["public_places"] == {
        "expected": 1,
        "actual": 1,
        "sha256": result["layers"]["public_places"]["sha256"],
    }
    assert_count_digest_only(result)
    assert "SYN-clean" not in json.dumps(result)

    served["public_places"] = []
    with pytest.raises(Refusal, match=r"\Awithholding_record_invalid\Z"):
        check(record, stored, served, [])


def test_stage_check_refuses_a_wrong_fdi_description_count() -> None:
    check = stage_function()
    stored, served = stage_inputs(
        stored={
            "fdi_projects": [
                {
                    "project_key": "SYN-project-a",
                    "company": "SYN Company 2",
                    "description": "SYN Description 2A\u00adB",
                },
                {
                    "project_key": "SYN-project-b",
                    "company": "SYN Company 3",
                    "description": "SYN Description 3",
                },
            ]
        },
        served={
            "fdi_projects": [
                {"feature_id": "SYN-project-a", "field_segments": {}, "words": {}},
                {
                    "feature_id": "SYN-project-b",
                    "field_segments": {"description": [{"kind": "reference"}]},
                    "words": {},
                },
            ]
        },
    )
    expected_keys = ["SYN-project-a", "SYN-project-b"]
    record = stage_record("fdi_projects.description")
    result = check(record, stored, served, expected_keys)
    assert result["fdi_descriptions"]["expected"] == 1
    assert result["fdi_descriptions"]["actual"] == 1
    assert_count_digest_only(result)

    served["fdi_projects"][0]["field_segments"]["description"] = [{"kind": "reference"}]
    with pytest.raises(Refusal, match=r"\Awithholding_record_invalid\Z"):
        check(record, stored, served, expected_keys)


def test_stage_check_refuses_duplicate_and_missing_fdi_keys_at_equal_counts() -> None:
    check = stage_function()
    stored, served = stage_inputs(
        stored={
            "fdi_projects": [
                {"project_key": "SYN-project-a", "company": "SYN Company 2"},
                {"project_key": "SYN-project-b", "company": "SYN Company 3"},
            ]
        },
        served={
            "fdi_projects": [
                {"feature_id": "SYN-project-a", "field_segments": {}, "words": {}},
                {"feature_id": "SYN-project-b", "field_segments": {}, "words": {}},
            ]
        },
    )
    expected_keys = ["SYN-project-a", "SYN-project-b"]
    record = stage_record()
    check(record, stored, served, expected_keys)

    served["fdi_projects"][1]["feature_id"] = "SYN-project-a"
    assert len(served["fdi_projects"]) == len(expected_keys)
    with pytest.raises(Refusal, match=r"\Awithholding_record_invalid\Z"):
        check(record, stored, served, expected_keys)
