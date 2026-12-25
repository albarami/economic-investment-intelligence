"""Strict version 2 installation and independent served-projection stage checks."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import s3_t28_support as support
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


def checked(folder: Path, record: dict[str, Any]) -> SimpleNamespace:
    body = json.dumps(
        record, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode("utf-8")
    report = folder / PATH
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_bytes(body)
    return SimpleNamespace(
        folder=folder,
        document=dict(
            release_id=IDENTITY,
            artefacts=[dict(path=PATH, sha256=hashlib.sha256(body).hexdigest())],
        ),
    )


def read_or_none(
    folder: Path, record: dict[str, Any]
) -> tuple[dict[str, Any], ...] | None:
    checked_record = checked(folder, record)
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


class QuarantineRecord(unittest.TestCase):
    def setUp(self) -> None:
        self.scratch = tempfile.TemporaryDirectory(
            dir=support.ROOT / ".overnight" / "tmp"
        )
        self.addCleanup(self.scratch.cleanup)
        self.folder = Path(self.scratch.name) / IDENTITY
        self.folder.mkdir()

    def assert_v2_refusal(self, case: str) -> None:
        control = valid_v2()
        valid = read_or_none(self.folder, control)
        self.assertEqual(
            (self.folder / PATH).read_bytes(),
            canonical_json(control).encode("utf-8"),
            "valid version 2 schema control was not written as canonical bytes",
        )
        self.assertIsNotNone(valid, "a valid version 2 record was refused")
        valid = cast(tuple[dict[str, Any], ...], valid)
        self.assertEqual(len(valid), 6)

        corrupt = valid_v2()
        mutate(corrupt, case)
        with self.assertRaisesRegex(Refusal, r"\Awithholding_record_invalid\Z"):
            read_layer_withholding(checked(self.folder, corrupt), IDENTITY)

    def test_v2_schema_refusals_after_a_valid_v2_control_missing_root(self) -> None:
        self.assert_v2_refusal("missing-root")

    def test_v2_schema_refusals_after_a_valid_v2_control_extra_root(self) -> None:
        self.assert_v2_refusal("extra-root")

    def test_v2_schema_refusals_after_a_valid_v2_control_missing_quarantine(
        self,
    ) -> None:
        self.assert_v2_refusal("missing-quarantine")

    def test_v2_schema_refusals_after_a_valid_v2_control_extra_quarantine(self) -> None:
        self.assert_v2_refusal("extra-quarantine")

    def test_v2_schema_refusals_after_a_valid_v2_control_boolean(self) -> None:
        self.assert_v2_refusal("boolean")

    def test_v2_schema_refusals_after_a_valid_v2_control_negative(self) -> None:
        self.assert_v2_refusal("negative")

    def test_v2_schema_refusals_after_a_valid_v2_control_string(self) -> None:
        self.assert_v2_refusal("string")

    def test_v2_schema_refusals_after_a_valid_v2_control_float(self) -> None:
        self.assert_v2_refusal("float")

    def test_v2_schema_refusals_after_a_valid_v2_control_all_zero(self) -> None:
        self.assert_v2_refusal("all-zero")

    def test_v2_schema_refusals_after_a_valid_v2_control_all_zero_later_invalid(
        self,
    ) -> None:
        self.assert_v2_refusal("all-zero-later-invalid")

    def test_v2_schema_refusals_after_a_valid_v2_control_wrong_version(self) -> None:
        self.assert_v2_refusal("wrong-version")

    def test_v1_read_and_rollback_rows_stay_unchanged(self) -> None:
        v2_record = valid_v2()
        v2 = read_or_none(self.folder, v2_record)
        self.assertEqual(
            (self.folder / PATH).read_bytes(),
            canonical_json(v2_record).encode("utf-8"),
            "valid version 2 rollback control was not written as canonical bytes",
        )
        self.assertIsNotNone(v2, "version 2 support is missing")
        v1_record = valid_record()
        v1 = read_layer_withholding(checked(self.folder, v1_record), IDENTITY)
        self.assertEqual(
            (self.folder / PATH).read_bytes(),
            canonical_json(v1_record).encode("utf-8"),
            "valid version 1 rollback control was not written as canonical bytes",
        )
        self.assertEqual(v2, v1)
        self.assertTrue(
            all(
                set(row)
                == {"release_id", "layer_key", "withheld_count", "by_reason_key"}
                for row in v1
            )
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


class StageCheck(unittest.TestCase):
    def test_stage_check_refuses_a_wrong_feature_count_and_leaks_no_text(self) -> None:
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
        self.assertEqual(
            result["layers"]["public_places"],
            {
                "expected": 1,
                "actual": 1,
                "sha256": result["layers"]["public_places"]["sha256"],
            },
        )
        assert_count_digest_only(result)
        self.assertNotIn("SYN-clean", json.dumps(result))

        served["public_places"] = []
        with self.assertRaisesRegex(Refusal, r"\Awithholding_record_invalid\Z"):
            check(record, stored, served, [])

    def test_stage_check_refuses_a_wrong_fdi_description_count(self) -> None:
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
        self.assertEqual(result["fdi_descriptions"]["expected"], 1)
        self.assertEqual(result["fdi_descriptions"]["actual"], 1)
        assert_count_digest_only(result)

        served["fdi_projects"][0]["field_segments"]["description"] = [
            {"kind": "reference"}
        ]
        with self.assertRaisesRegex(Refusal, r"\Awithholding_record_invalid\Z"):
            check(record, stored, served, expected_keys)

    def test_stage_check_refuses_duplicate_and_missing_fdi_keys_at_equal_counts(
        self,
    ) -> None:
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
        self.assertEqual(len(served["fdi_projects"]), len(expected_keys))
        with self.assertRaisesRegex(Refusal, r"\Awithholding_record_invalid\Z"):
            check(record, stored, served, expected_keys)

    def test_stage_check_expects_no_feature_for_a_withdrawn_landmark(self) -> None:
        """Decision 0248: the stored row stays, and the product serves no feature."""
        from eii_product.tools.withdrawn_places import WITHDRAWN_PLACES

        check = stage_function()
        withdrawn = sorted(WITHDRAWN_PLACES)
        self.assertEqual(withdrawn, ["landmark:0"])
        stored, served = stage_inputs(
            stored={
                "gazetteer": [
                    {"kind": "landmark", "place_key": key, "name_en": "SYN Landmark"}
                    for key in (*withdrawn, "landmark:SYN-kept")
                ]
            },
            served={"landmarks": [{"feature_id": "SYN-kept"}]},
        )
        result = check(stage_record(), stored, served, [])
        self.assertEqual(result["layers"]["landmarks"]["expected"], 1)
        self.assertEqual(result["layers"]["landmarks"]["actual"], 1)
        assert_count_digest_only(result)

        for features in ([], [{"feature_id": "SYN-kept"}, {"feature_id": "SYN-old"}]):
            with (
                self.subTest(served=len(features)),
                self.assertRaisesRegex(Refusal, r"\Awithholding_record_invalid\Z"),
            ):
                check(stage_record(), stored, {**served, "landmarks": features}, [])

        stored["gazetteer"][0]["name_en"] = "SYN\tLandmark 2"
        with self.assertRaisesRegex(Refusal, r"\Awithholding_record_invalid\Z"):
            check(stage_record(), stored, served, [])
        check(stage_record("gazetteer_landmark.name_en"), stored, served, [])
