"""Invented-only acceptance and refusal cases for the world label door."""

from __future__ import annotations

import importlib
import json
from collections.abc import Callable
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.invented_register import stage_bundle, write_activity_map

from eii_custodian.publicdata.name_inventory import Contribution
from eii_custodian.publicdata.places_fsq.errors import PlacesFsqError
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.register.reader import read_registers

ROOT = repository_root(Path(__file__))
DOOR = ROOT / "custodian/src/eii_custodian/worldgen/register/labels.py"
SOURCES = frozenset({"syn-register-a", "syn-register-b"})
LABEL = "SYN Zaqnara"
NAME = "SYN Vellumo"
ENTRY = {"status": "ASSUMED", "value": 1, "range": [1, 3], "sweep": [1, 2, 3]}


def door() -> Callable[..., None]:
    assert DOOR.is_file(), "world label door is required"
    module = importlib.import_module("eii_custodian.worldgen.register.labels")
    function = getattr(module, "check_world_labels", None)
    assert callable(function), "one world label door is required"
    return function


def inputs(tmp_path: Path) -> tuple[Path, Path, list[Contribution]]:
    labels = tmp_path / "SYN-labels.json"
    manifest = tmp_path / "SYN-parameters.yaml"
    labels.write_text(json.dumps([LABEL]), encoding="utf-8")
    manifest.write_text(json.dumps({"name.min_edit_distance": ENTRY}), encoding="utf-8")
    contributions = [
        Contribution("syn-register-a", (NAME, NAME, ""), {}),
        Contribution("syn-register-b", ("SYN زقنفل",), {}),
    ]
    return labels, manifest, contributions


def test_good_door(tmp_path: Path) -> None:
    labels, manifest, contributions = inputs(tmp_path)
    assert door()(labels, manifest, contributions, SOURCES) is None


REFUSALS = [
    ("not_list", "label_file_invalid"),
    ("empty_list", "label_file_invalid"),
    ("non_text", "label_file_invalid"),
    ("duplicate_label", "label_file_invalid"),
    ("normalised_duplicate", "label_file_invalid"),
    ("empty_normal_form", "label_file_invalid"),
    ("invalid_json", "label_file_invalid"),
    ("invalid_unicode", "label_file_invalid"),
    ("missing_label_file", "label_file_invalid"),
    ("missing_entry", "missing_calibration"),
    ("missing_parameter_file", "missing_calibration"),
    ("invalid_manifest", "invalid_calibration"),
    ("malformed_yaml", "missing_calibration"),
    ("duplicate_parameter", "invalid_calibration"),
    ("anchored", "invalid_calibration"),
    ("entry_not_mapping", "invalid_calibration"),
    ("status_missing", "invalid_calibration"),
    ("range_missing", "invalid_calibration"),
    ("sweep_missing", "invalid_calibration"),
    ("empty_range", "invalid_calibration"),
    ("empty_sweep", "invalid_calibration"),
    ("bad_range", "invalid_calibration"),
    ("bad_sweep", "invalid_calibration"),
    ("range_not_swept", "invalid_calibration"),
    ("value_not_swept", "invalid_calibration"),
    ("extra_parameter_field", "invalid_calibration"),
    ("boolean", "invalid_calibration"),
    ("zero", "invalid_calibration"),
    ("negative", "invalid_calibration"),
    ("float", "invalid_calibration"),
    ("string", "invalid_calibration"),
    ("null", "invalid_calibration"),
    ("missing_source", "name_source_missing"),
    ("blank_source", "name_source_missing"),
    ("punctuation_source", "name_source_missing"),
    ("unknown_source", "name_source_unknown"),
    ("duplicate_source", "name_source_unknown"),
    ("hidden_duplicate_collision", "name_collision"),
    ("arabic_only_collision", "name_collision"),
    ("syn_collision", "name_collision"),
    ("contained_collision", "name_collision"),
]


def refusal_input(tmp_path: Path, case: str) -> tuple[Path, Path, list[Contribution]]:
    labels, manifest, contributions = inputs(tmp_path)
    label_values: dict[str, object] = {
        "not_list": {"syn": LABEL},
        "empty_list": [],
        "non_text": [True],
        "duplicate_label": [LABEL, LABEL],
        "normalised_duplicate": [LABEL, LABEL.upper()],
        "empty_normal_form": ["S\u0301Y\u200dN"],
    }
    if case in label_values:
        labels.write_text(json.dumps(label_values[case]), encoding="utf-8")
    elif case == "invalid_json":
        labels.write_text("[" + LABEL, encoding="utf-8")
    elif case == "invalid_unicode":
        labels.write_bytes(b"\xff" + LABEL.encode())
    elif case == "missing_label_file":
        labels.unlink()
    elif case == "missing_parameter_file":
        manifest.unlink()
    elif case == "missing_entry":
        manifest.write_text("{}", encoding="utf-8")
    elif case == "invalid_manifest":
        manifest.write_text("[]", encoding="utf-8")
    elif case == "malformed_yaml":
        manifest.write_text("[" + NAME, encoding="utf-8")
    elif case == "duplicate_parameter":
        row = "name.min_edit_distance: " + json.dumps(ENTRY) + "\n"
        manifest.write_text(row + row, encoding="utf-8")
    elif case == "missing_source":
        contributions.pop()
    elif case in {"blank_source", "punctuation_source"}:
        contributions[1] = Contribution(
            "syn-register-b",
            ("", " \t") if case == "blank_source" else ("!!", "\u200f\u064e"),
            {},
        )
    elif case == "unknown_source":
        contributions.append(Contribution("syn-register-c", (NAME,), {}))
    elif case == "duplicate_source":
        contributions.append(contributions[0])
    elif case in {"hidden_duplicate_collision", "syn_collision", "contained_collision"}:
        planted = (
            LABEL
            if case != "contained_collision"
            else "SYN Prefix " + LABEL + " Suffix"
        )
        contributions[0] = Contribution(
            "syn-register-a", (NAME, planted, planted), {"syn-hidden": True}
        )
    elif case == "arabic_only_collision":
        labels.write_text(json.dumps(["SYN زقنفل"]), encoding="utf-8")
    else:
        manifest.write_text(
            json.dumps({"name.min_edit_distance": parameter_entry(case)}),
            encoding="utf-8",
        )
    return labels, manifest, contributions


def parameter_entry(case: str) -> object:
    entry: dict[str, object] = dict(ENTRY)
    if case == "anchored":
        return {"status": "ANCHORED", "value": 1, "source_ids": ["syn-anchor"]}
    if case == "entry_not_mapping":
        return [1]
    if case.endswith("_missing"):
        del entry[case.removesuffix("_missing")]
    elif case == "empty_range":
        entry["range"] = []
    elif case == "empty_sweep":
        entry["sweep"] = []
    elif case == "bad_range":
        entry["range"] = "syn-invalid"
    elif case == "bad_sweep":
        entry["sweep"] = "syn-invalid"
    elif case == "range_not_swept":
        entry["sweep"] = [1, 2]
    elif case == "value_not_swept":
        entry["value"] = 2
        entry["sweep"] = [1, 3]
    elif case == "extra_parameter_field":
        entry["syn-unexpected"] = NAME
    else:
        value = {
            "boolean": True,
            "zero": 0,
            "negative": -1,
            "float": 1.0,
            "string": "1",
            "null": None,
        }[case]
        entry.update(value=value, range=[value], sweep=[value])
    return entry


@pytest.mark.parametrize(("case", "code"), REFUSALS)
def test_refusal_codes(tmp_path: Path, case: str, code: str) -> None:
    labels, manifest, contributions = refusal_input(tmp_path, case)
    function = door()
    with pytest.raises((WorldRefusal, PlacesFsqError)) as caught:
        function(labels, manifest, contributions, SOURCES)
    assert type(caught.value) is WorldRefusal
    assert str(caught.value) == code


@pytest.mark.parametrize(("case", "code"), REFUSALS)
def test_refusals_are_value_free(tmp_path: Path, case: str, code: str) -> None:
    labels, manifest, contributions = refusal_input(tmp_path, case)
    function = door()
    with pytest.raises(WorldRefusal) as caught:
        function(labels, manifest, contributions, SOURCES)
    error = caught.value
    assert error.args == (code,)
    assert error.__cause__ is None
    assert error.__context__ is None
    for secret in (LABEL, NAME, str(labels), str(manifest), str(tmp_path)):
        assert secret not in str(error)
        assert secret not in repr(error.args)


def test_committed_manifest_accepts_ruled_parameter_and_refuses_without_it(
    tmp_path: Path,
) -> None:
    bundle, pin, cells = stage_bundle(tmp_path)
    registers = read_registers(bundle, pin, cells, write_activity_map(tmp_path))
    contributions = [
        Contribution(source, tuple(name for group in groups for name in group), {})
        for source, groups in registers.names.items()
    ]
    function = door()
    committed = ROOT / "custodian/worldgen/calibration_manifest.yaml"
    assert (
        function(
            ROOT / "custodian/worldgen/employment/labels.json",
            committed,
            contributions,
            frozenset(registers.names),
        )
        is None
    )
    # Keep the missing-entry demand after the committed entry was ruled.
    import yaml

    document = yaml.safe_load(committed.read_bytes())
    document.pop("name.min_edit_distance")
    missing = tmp_path / "without-name-distance.yaml"
    missing.write_text(yaml.safe_dump(document), encoding="utf-8")
    with pytest.raises(WorldRefusal) as caught:
        function(
            ROOT / "custodian/worldgen/employment/labels.json",
            missing,
            contributions,
            frozenset(registers.names),
        )
    assert caught.value.args == ("missing_calibration",)
    assert caught.value.__context__ is None


def test_register_inputs_names_go_in_unchanged(tmp_path: Path) -> None:
    bundle, pin, cells = stage_bundle(tmp_path)
    registers = read_registers(bundle, pin, cells, write_activity_map(tmp_path))
    labels, manifest, _ = inputs(tmp_path)
    contributions = [
        Contribution(source, tuple(name for group in groups for name in group), {})
        for source, groups in registers.names.items()
    ]
    assert door()(labels, manifest, contributions, frozenset(registers.names)) is None
    labels.write_text(json.dumps([contributions[0].names[0]]), encoding="utf-8")
    with pytest.raises(WorldRefusal) as caught:
        door()(labels, manifest, contributions, frozenset(registers.names))
    assert caught.value.args == ("name_collision",)
