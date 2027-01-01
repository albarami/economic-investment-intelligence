"""Invented declarations cross the pay boundary before any pay row is used."""

import inspect
import json
from dataclasses import replace
from unittest.mock import Mock

import pytest
from custodian.tests.test_worldgen_wages_guards import fixture
from custodian.tests.worldgen.test_pay_declaration import (
    BUILD_DATE,
    INVALID,
    REQUIRED,
    assert_refusal,
    encoded,
    whole,
)
from custodian.tests.worldgen.test_pay_declaration import (
    test_a_block_too_deep_to_write_back_refuses_by_its_code as assert_depth_refusal,
)

from eii_custodian.worldgen.calibration import declared as reader
from eii_custodian.worldgen.calibration.values import CalibrationError
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.wages import reference


def handed(tmp_path, monkeypatch, fault):
    """Change the declaration before the fixture builds its bound stock."""
    original = reader.read_declaration

    def read(data):
        document = json.loads(data)
        if "pay_declaration" in document:
            if fault == "missing":
                del document["pay_declaration"]
            elif fault == "wrong":
                document["pay_declaration"]["net_meaning"]["value"] = "SYN-wrong"
            elif fault == "deep":
                return original(
                    json.dumps(
                        {k: v for k, v in document.items() if k != "pay_declaration"}
                    ).encode()[:-1]
                    + b', "pay_declaration": '
                    + b"[" * 600
                    + b"null"
                    + b"]" * 600
                    + b"}"
                )
            data = json.dumps(document).encode()
        return original(data)

    with monkeypatch.context() as patch:
        patch.setattr(reader, "read_declaration", read)
        return fixture(tmp_path)


def call(operation, inputs, read_folder=None):
    if operation == "build":
        return reference.build_reference(**inputs)
    return reference.read_reference(
        read_folder or inputs["destination"],
        **{
            key: value
            for key, value in inputs.items()
            if key not in {"destination", "seed"}
        },
    )


def snapshot(root):
    return {
        path.relative_to(root): path.read_bytes()
        for path in root.rglob("*")
        if path.is_file()
    }


@pytest.mark.parametrize("operation", ["build", "read"])
@pytest.mark.parametrize("fault,code", [("missing", REQUIRED), ("wrong", INVALID)])
@pytest.mark.parametrize("second", ["none", "digest", "fit", "row"])
def test_refusal_order_and_no_artifacts(
    tmp_path, monkeypatch, operation, fault, code, second
):
    older = fixture(tmp_path / "older")
    reference.build_reference(**older)
    inputs = handed(tmp_path / "current", monkeypatch, fault)
    if second == "digest":
        inputs["declared"] = replace(inputs["declared"], sha256="a" * 64)
        code = "PAY_DECLARED_FORMAT"
    elif second == "fit":
        inputs["fit"] = None
    elif second == "row":
        salary = inputs["further"].salary
        inputs["further"] = replace(
            inputs["further"],
            salary=replace(salary, rows=({**salary.rows[0], "pay": "SYN-bad"},)),
        )
    before = snapshot(tmp_path)
    directories = {p.relative_to(tmp_path) for p in tmp_path.rglob("*") if p.is_dir()}
    spread = Mock(wraps=reference.spread_series)
    monkeypatch.setattr(reference, "spread_series", spread)
    assert_refusal(lambda: call(operation, inputs, older["destination"]), code)
    spread.assert_not_called()
    assert not inputs["destination"].exists()
    assert snapshot(tmp_path) == before
    assert {
        p.relative_to(tmp_path) for p in tmp_path.rglob("*") if p.is_dir()
    } == directories


@pytest.mark.parametrize("operation", ["build", "read"])
@pytest.mark.parametrize("missing", ["confirmation_records", "build_date"])
def test_missing_required_input(tmp_path, operation, missing):
    inputs = fixture(tmp_path)
    del inputs[missing]
    with pytest.raises(WorldRefusal, match=r"^PAY_INPUT$") as caught:
        call(operation, inputs)
    assert caught.value.args == ("PAY_INPUT",)


@pytest.mark.parametrize("name", ["confirmation_records", "build_date"])
def test_prepare_has_no_input_default(name):
    parameter = inspect.signature(reference._prepare).parameters[name]
    assert parameter.kind is inspect.Parameter.KEYWORD_ONLY
    assert parameter.default is inspect.Parameter.empty


@pytest.mark.parametrize("operation", ["build", "read"])
@pytest.mark.parametrize(
    "field,value",
    [
        ("confirmation_records", ()),
        ("build_date", "SYN-date"),
    ],
)
def test_handed_confirmation_inputs_are_checked(tmp_path, operation, field, value):
    inputs = fixture(tmp_path)
    inputs[field] = value
    assert_refusal(lambda: call(operation, inputs), INVALID)


def test_valid_build_and_read(tmp_path):
    inputs = fixture(tmp_path)
    assert inputs["build_date"] == BUILD_DATE
    built = call("build", inputs)
    assert call("read", inputs) == built


@pytest.mark.parametrize("operation", ["build", "read"])
def test_accepted_deep_block_is_invalid_before_rows(tmp_path, monkeypatch, operation):
    inputs = handed(tmp_path, monkeypatch, "deep")
    spread = Mock(wraps=reference.spread_series)
    monkeypatch.setattr(reference, "spread_series", spread)
    before = snapshot(tmp_path)
    assert_refusal(lambda: call(operation, inputs), INVALID)
    spread.assert_not_called()
    assert snapshot(tmp_path) == before


@pytest.mark.parametrize(
    "data",
    [
        b"not JSON",
        encoded(whole()).replace(b'"role":', b'"role":null,"role":', 1),
    ],
)
def test_malformed_never_reaches_pay(monkeypatch, data):
    prepare = Mock(side_effect=AssertionError("pay must not be reached"))
    monkeypatch.setattr(reference, "_prepare", prepare)
    assert_refusal(
        lambda: reader.read_declaration(data), "declared_format_shape", CalibrationError
    )
    prepare.assert_not_called()


def test_too_deep_never_reaches_pay(monkeypatch):
    prepare = Mock(side_effect=AssertionError("pay must not be reached"))
    monkeypatch.setattr(reference, "_prepare", prepare)
    assert_depth_refusal(monkeypatch)
    prepare.assert_not_called()
