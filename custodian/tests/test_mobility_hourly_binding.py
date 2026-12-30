"""The generator admits only the replay of its verified hourly cache."""

from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.mobility_fixtures import two_zone_request, with_shapes
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.mobility.inputs import admit_inputs
from eii_custodian.mobility.models import BoundShapes, MobilityRefusal, ShapeWeight


def test_weights_without_a_binding_are_refused(tmp_path):
    request = two_zone_request(tmp_path)
    request = replace(
        request, calibration=replace(request.calibration, shape_binding=None)
    )
    with pytest.raises(MobilityRefusal, match=r"^hourly_binding_missing$"):
        admit_inputs(request)


def test_bound_calibration_can_be_serialized(tmp_path):
    from eii_custodian.mobility.swap import _plain

    request = two_zone_request(tmp_path)
    try:
        document = _plain(request.calibration)
    except TypeError:
        pytest.fail("bound calibration must serialize")
    assert document["shapes"] == document["shape_binding"]


@pytest.mark.parametrize("fault", ["changed", "missing", "extra", "old_zero_day"])
def test_changed_weights_are_refused(tmp_path, fault):
    request = two_zone_request(tmp_path)
    rows = request.calibration.shapes
    if fault == "changed":
        rows = (replace(rows[0], weight=Decimal(2)), *rows[1:])
    elif fault == "missing":
        rows = rows[1:]
    elif fault == "extra":
        rows = (*rows, ShapeWeight("park", "weekday", 0, Decimal(1)))
    else:
        rows = tuple(
            replace(row, weight=Decimal(0)) if row.hour == 2 else row for row in rows
        )
    with pytest.raises(MobilityRefusal, match=r"^hourly_binding_weights$"):
        admit_inputs(
            replace(request, calibration=replace(request.calibration, shapes=rows))
        )


def _binding_copy(request):
    old = request.calibration.shape_binding
    return BoundShapes(
        tuple(old), old.cache, old.busyness_spec, old.weather_spec, old.weather_source
    )


@pytest.mark.parametrize("fault", ["missing", "different"])
def test_binding_names_the_request_cache(tmp_path, fault):
    request = two_zone_request(tmp_path)
    if fault == "missing":
        request = replace(request, public_cache=None)
    else:
        binding = _binding_copy(request)
        binding.public_cache_identity = "f" * 64
        request = replace(
            request, calibration=replace(request.calibration, shape_binding=binding)
        )
    with pytest.raises(MobilityRefusal, match=r"^hourly_binding_cache$"):
        admit_inputs(request)


def test_exchanged_projection_is_refused(tmp_path):
    request = two_zone_request(tmp_path)
    binding = _binding_copy(request)
    binding.projection = replace(binding.projection, sha256="f" * 64)
    with pytest.raises(MobilityRefusal, match=r"^hourly_binding_projection$"):
        admit_inputs(
            replace(
                request, calibration=replace(request.calibration, shape_binding=binding)
            )
        )


def _evening(request):
    """An invented day whose visits stand at 19, 20 and 21 o'clock alone."""
    return with_shapes(
        request,
        tuple(
            replace(row, weight=Decimal(int(19 <= row.hour < 22)))
            for row in request.calibration.shapes
        ),
    )


def test_the_same_weights_at_other_hours_are_refused(tmp_path):
    request = _evening(two_zone_request(tmp_path))
    rows = request.calibration.shapes
    assert len({row.weight for row in rows}) == 2
    admit_inputs(request)
    later = tuple(replace(row, hour=(row.hour + 1) % 24) for row in rows)
    with pytest.raises(MobilityRefusal, match=r"^hourly_binding_weights$"):
        admit_inputs(
            replace(request, calibration=replace(request.calibration, shapes=later))
        )


def test_weights_of_another_cache_under_this_identity_are_refused(tmp_path):
    request = two_zone_request(tmp_path)
    other = _evening(request)
    assert (
        other.public_cache.public_cache_identity
        != request.public_cache.public_cache_identity
    )
    binding = _binding_copy(other)
    binding.public_cache_identity = request.public_cache.public_cache_identity
    with pytest.raises(MobilityRefusal, match=r"^cache_identity_mismatch$"):
        admit_inputs(
            replace(
                request,
                calibration=replace(
                    request.calibration,
                    shapes=other.calibration.shapes,
                    shape_binding=binding,
                ),
            )
        )


@pytest.mark.parametrize("fault", ["source", "status"])
def test_weather_binding_is_replayed(tmp_path, fault):
    request = two_zone_request(tmp_path)
    binding = _binding_copy(request)
    if fault == "status":
        binding.weather_status = "used"
    else:
        binding.weather_source = "invented-exchanged-lineage"
    with pytest.raises(MobilityRefusal, match=r"^hourly_binding_weather$"):
        admit_inputs(
            replace(
                request, calibration=replace(request.calibration, shape_binding=binding)
            )
        )


@settings(max_examples=12, deadline=None)
@given(offset=st.integers(min_value=0, max_value=140), reverse=st.booleans())
def test_binding_ignores_row_order(tmp_path_factory, offset, reverse):
    request = two_zone_request(tmp_path_factory.mktemp("order-binding"))
    rows = request.calibration.shapes
    turned = rows[offset:] + rows[:offset]
    if reverse:
        turned = tuple(reversed(turned))
    expected = admit_inputs(request)
    actual = admit_inputs(
        replace(request, calibration=replace(request.calibration, shapes=turned))
    )
    assert actual.shapes == expected.shapes


def test_only_one_hourly_generator_maker():
    import ast

    root = Path(__file__).resolve().parents[1] / "src"
    callers = {
        "ShapeWeight": set(),
        "pooled_shape_weights": set(),
        "BoundShapes": set(),
        "bind_hourly_calibration": set(),
    }
    for path in root.rglob("*.py"):
        tree = ast.parse(path.read_bytes())
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                name = (
                    node.func.id
                    if isinstance(node.func, ast.Name)
                    else getattr(node.func, "attr", "")
                )
                if name in callers:
                    callers[name].add(path.relative_to(root).as_posix())
    assert callers == {
        "ShapeWeight": {"eii_custodian/mobility/hourly.py"},
        "pooled_shape_weights": {"eii_custodian/mobility/cache_admission.py"},
        "BoundShapes": {"eii_custodian/mobility/cache_admission.py"},
        "bind_hourly_calibration": {"eii_custodian/mobility/cache_admission.py"},
    }
