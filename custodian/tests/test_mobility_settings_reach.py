"""Invented run inputs prove that manifest settings reach admission."""

import inspect
from dataclasses import replace

import pytest
from custodian.tests.cache_admission_fixtures import busyness_cache
from custodian.tests.mobility_fixtures import (
    bound_seasons,
    bound_shapes,
    two_zone_request,
)
from custodian.tests.test_mobility_presence_settings import changed

from eii_custodian.mobility import cache_admission, inputs
from eii_custodian.mobility.models import MobilityRefusal
from eii_custodian.mobility.presence_settings import (
    AGE_KEY,
    MIN_VENUES_KEY,
    read_min_venues,
)


def test_manifest_sweep_reaches_pool_and_cube_weights(tmp_path):
    assert (
        "minimum_venues"
        in inspect.signature(cache_admission.bind_hourly_calibration).parameters
    )
    request = two_zone_request(tmp_path)
    spec = busyness_cache(tmp_path, categories=("retail", "mosque"))
    cache = cache_admission._admitted(tmp_path / "cache", tmp_path / "repo", spec, None)
    weights = {}
    for minimum in (3, 4, 5):
        manifest = changed(tmp_path, MIN_VENUES_KEY, value=str(minimum))
        binding = cache_admission.bind_hourly_calibration(
            cache, spec, "off", minimum_venues=read_min_venues(manifest)
        )
        pooled = cache_admission.read_hourly_calibration(
            tmp_path / "cache",
            tmp_path / "repo",
            spec,
            minimum_venues=minimum,
        )
        declaration = cache_admission.declare_hourly_shape_weather(
            tmp_path / "cache",
            tmp_path / "repo",
            spec,
            minimum_venues=minimum,
        )
        assert all(day.kept_venues == 3 for day in pooled.days)
        assert all(day.pooled is (minimum == 3) for day in pooled.days)
        assert all(pooled is (minimum == 3) for _, _, pooled in declaration.eligibility)
        run = replace(
            request,
            manifest_path=manifest,
            visitor_seasons=bound_seasons(manifest),
            public_cache=cache,
            calibration=replace(
                request.calibration, shapes=tuple(binding), shape_binding=binding
            ),
        )
        weights[minimum] = inputs.admit_inputs(run).shapes
    assert weights[3] != weights[4]
    assert weights[4] == weights[5]
    assert set(weights[4].values()) == {1}


def test_manifest_minimum_rejects_binding_from_three(tmp_path):
    request = two_zone_request(tmp_path)
    binding = bound_shapes(("retail", "mosque"), hours=(1, 2, 3) * 8)
    manifest = changed(tmp_path, MIN_VENUES_KEY, value="4")
    request = replace(
        request,
        manifest_path=manifest,
        visitor_seasons=bound_seasons(manifest),
        public_cache=binding.cache,
        calibration=replace(
            request.calibration, shapes=tuple(binding), shape_binding=binding
        ),
    )
    with pytest.raises(MobilityRefusal, match=r"^hourly_binding_weights$"):
        inputs.admit_inputs(request)


def test_changed_minimum_refuses_even_when_weights_are_identical(tmp_path):
    request = two_zone_request(tmp_path)
    manifest = changed(tmp_path, MIN_VENUES_KEY, value="4")
    request = replace(
        request, manifest_path=manifest, visitor_seasons=bound_seasons(manifest)
    )
    # These venue profiles are flat: both thresholds would produce the same weights.
    assert set(row.weight for row in request.calibration.shapes) == {1}
    with pytest.raises(MobilityRefusal, match=r"^hourly_binding_weights$"):
        inputs.admit_inputs(request)


@pytest.mark.parametrize("fields", [{}, {"value": "2"}])
def test_missing_or_invalid_minimum_refuses_in_admission(tmp_path, fields):
    request = two_zone_request(tmp_path)
    manifest = changed(tmp_path, MIN_VENUES_KEY, **fields)
    request = replace(
        request, manifest_path=manifest, visitor_seasons=bound_seasons(manifest)
    )
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        inputs.admit_inputs(request)


@pytest.mark.parametrize("fields", [{}, {"value": "seven_bands_from_15"}])
def test_missing_or_changed_age_word_refuses_in_admission(tmp_path, fields):
    request = two_zone_request(tmp_path)
    manifest = changed(tmp_path, AGE_KEY, **fields)
    request = replace(
        request, manifest_path=manifest, visitor_seasons=bound_seasons(manifest)
    )
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        inputs.admit_inputs(request)


@pytest.mark.parametrize("change", ["split", "missing"])
def test_contract_must_agree_before_any_age_is_folded(tmp_path, monkeypatch, change):
    request = two_zone_request(tmp_path)
    bands = inputs.CONTRACT_AGE_BANDS - {"15-24"}
    if change == "split":
        bands |= {"15-19", "20-24"}
    monkeypatch.setattr(inputs, "CONTRACT_AGE_BANDS", bands)

    def premature_fold(_rows):
        pytest.fail("fold_age ran before the manifest/contract comparison")

    monkeypatch.setattr(inputs, "fold_age", premature_fold)
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        inputs.admit_inputs(request)


@pytest.mark.parametrize(
    "function",
    [
        cache_admission.read_hourly_calibration,
        cache_admission.bind_hourly_calibration,
        cache_admission.declare_hourly_shape_weather,
    ],
)
def test_venue_minimum_is_required_keyword_only(function):
    parameters = inspect.signature(function).parameters
    assert "minimum_venues" in parameters
    minimum = parameters["minimum_venues"]
    assert minimum.kind is inspect.Parameter.KEYWORD_ONLY
    assert minimum.default is inspect.Parameter.empty
