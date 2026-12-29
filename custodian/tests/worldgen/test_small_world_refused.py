"""Reduced invented worlds refuse at the sealed entry, before any side effect."""

from dataclasses import fields, replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest
from custodian.tests.worldgen.test_input_record import build as record_scale
from custodian.tests.worldgen.test_world_build_start import (
    MOUNTS,
    PRODUCERS,
    SENTINEL,
    assert_closed,
    request,
    watch,
)
from hypothesis import example, given, settings
from hypothesis import strategies as st

from eii_custodian.worldgen import build
from eii_custodian.worldgen.input_record import to_bytes
from eii_custodian.worldgen.sealed import SealedWorldError, json_object

REDUCED = "WORLD_REDUCED_UNAVAILABLE"
SMALL = (Fraction(1, 100), Fraction(1, 20), Fraction(1, 2), Fraction(999, 1000))


@pytest.mark.parametrize("scale", SMALL)
def test_t1_reduced_before_mounts(tmp_path, scale):
    inputs = replace(request(tmp_path), scale=scale)
    with watch(tmp_path, sealed=True) as children:
        with pytest.raises(build.WorldBuildError, match=f"^{REDUCED}$") as caught:
            build.build_sealed_world(inputs)
        assert_closed(caught.value, REDUCED)
    assert not children


@pytest.mark.parametrize("scale", SMALL)
@pytest.mark.parametrize("producers_granted", [False, True])
def test_t2_reduced_with_grants(tmp_path, monkeypatch, scale, producers_granted):
    inputs = replace(request(tmp_path), scale=scale)
    monkeypatch.setattr(build, "require_world_mounts", lambda: None)
    if producers_granted:
        monkeypatch.setattr(build, "require_world_producers", lambda: None)
    with watch(tmp_path, sealed=True) as children:
        with pytest.raises(build.WorldBuildError, match=f"^{REDUCED}$") as caught:
            build.build_sealed_world(inputs)
        assert_closed(caught.value, REDUCED)
    assert not children


@pytest.mark.parametrize(
    "scale",
    [
        Fraction(0),
        Fraction(-1),
        Fraction(2),
        0,
        1,
        0.5,
        Decimal("0.5"),
        False,
        True,
        "1/2",
        "1",
        SENTINEL,
        None,
    ],
    ids=[
        "zero_fraction",
        "negative_fraction",
        "above_one",
        "zero_int",
        "one_int",
        "float",
        "decimal",
        "false",
        "true",
        "half_text",
        "whole_text",
        "other_text",
        "none",
    ],
)
def test_t3_wrong_scale_is_closed(tmp_path, scale):
    inputs = replace(request(tmp_path), scale=scale)
    with watch(tmp_path, sealed=True) as children:
        with pytest.raises(SealedWorldError, match=r"^RECORD_SCALE$") as caught:
            build.build_sealed_world(inputs)
        assert type(caught.value) is SealedWorldError
        assert_closed(caught.value, "RECORD_SCALE")
        assert vars(caught.value) == {}
    assert not children


class ChildWorldInputs(build.WorldInputs):
    pass


@pytest.mark.parametrize("grant", [False, True])
@pytest.mark.parametrize("kind", ["whole", "default_scale", "none", "other", "child"])
def test_t4_old_requests_keep_order(tmp_path, monkeypatch, grant, kind):
    inputs = request(tmp_path)
    supplied = {
        "whole": replace(inputs, scale=Fraction(1)),
        "default_scale": inputs,
        "none": None,
        "other": SENTINEL,
        "child": replace(
            ChildWorldInputs(*(getattr(inputs, f.name) for f in fields(inputs))),
            scale=Fraction(1, 2),
        ),
    }[kind]
    if grant:
        monkeypatch.setattr(build, "require_world_mounts", lambda: None)
    word = PRODUCERS[0] if grant else MOUNTS
    with watch(tmp_path, sealed=True) as children:
        with pytest.raises(build.WorldBuildError, match=f"^{word}$") as caught:
            build.build_sealed_world(supplied)
        assert_closed(caught.value, word)
        if kind == "none":
            with pytest.raises(build.WorldBuildError, match=f"^{word}$"):
                build.build_sealed_world()
    assert not children


@pytest.mark.parametrize("grant", [False, True])
def test_t5_preparing_half_keeps_record(tmp_path, monkeypatch, grant):
    inputs = request(tmp_path)
    whole = build.prepare_world(inputs)
    half = build.prepare_world(replace(inputs, scale=Fraction(1, 2)))
    full_record = json_object(to_bytes(whole.identity), "RECORD_SHAPE")
    half_record = json_object(to_bytes(half.identity), "RECORD_SHAPE")
    assert half_record.pop("scale") == "1/2"
    assert full_record.pop("scale") == "1"
    assert half_record.pop("build_identity_sha256") != full_record.pop(
        "build_identity_sha256"
    )
    assert half_record == full_record
    if grant:
        monkeypatch.setattr(build, "require_world_mounts", lambda: None)
    word = PRODUCERS[0] if grant else MOUNTS
    with watch(tmp_path, sealed=True) as children:
        with pytest.raises(build.WorldBuildError, match=f"^{word}$") as caught:
            build.build_sealed_world(half)
        assert_closed(caught.value, word)
    assert not children


@settings(deadline=None)
@example(scale=Fraction(-1))
@example(scale=Fraction(0))
@example(scale=Fraction(1, 2))
@example(scale=Fraction(1))
@example(scale=Fraction(2))
@given(scale=st.fractions(min_value=-1, max_value=2))
def test_t6_generated_scale_agrees_with_record(scale):
    with TemporaryDirectory() as folder:
        root = Path(folder)
        inputs = replace(request(root), scale=scale)
        if 0 < scale <= 1:
            record = json_object(to_bytes(record_scale(scale=scale)), "RECORD_SHAPE")
            assert record["scale"] == str(scale)
            word = REDUCED if scale < 1 else MOUNTS
            error = build.WorldBuildError
        else:
            with pytest.raises(SealedWorldError, match=r"^RECORD_SCALE$"):
                record_scale(scale=scale)
            word = "RECORD_SCALE"
            error = SealedWorldError
        with watch(root, sealed=True) as children:
            with pytest.raises(error, match=f"^{word}$") as caught:
                build.build_sealed_world(inputs)
            assert type(caught.value) is error
            assert_closed(caught.value, word)
        assert not children
