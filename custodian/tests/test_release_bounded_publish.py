"""Bounded canonical publication and approval reads over invented inputs."""

from __future__ import annotations

from unittest.mock import patch

import pytest
from public_assembly_fixture import approve, inputs

from eii_core.manifest import ManifestRefusal, canonical_json
from eii_custodian.release import assembly, producer


def _whole_buffer_encoder_called(*args: object, **kwargs: object) -> None:
    raise AssertionError("whole-buffer encoder called")


def test_write_streams_canonical_bytes(tmp_path) -> None:
    value = {
        "rows": [
            {"position": position, "text": "INVENTED-" + "x" * 80}
            for position in range(1_000)
        ]
    }
    expected = canonical_json(value).encode("utf-8")
    assert len(expected) > 64 * 1024
    cache = tmp_path / "INVENTED-cache"
    cache.mkdir()
    with patch.object(
        producer, "canonical_json", _whole_buffer_encoder_called, create=True
    ):
        producer._write(cache, "assembly/bounded.json", value)
    assert (cache / "assembly/bounded.json").read_bytes() == expected


def test_produce_and_read_stream_approval_digests(tmp_path) -> None:
    cache = tmp_path / "INVENTED-cache"
    inputs(cache)
    with (
        patch.object(
            producer, "canonical_json", _whole_buffer_encoder_called, create=True
        ),
        patch.object(
            assembly, "canonical_json", _whole_buffer_encoder_called, create=True
        ),
    ):
        expected = approve(cache)
        assert producer.produce(cache) == expected
        assert assembly.read_assembly(cache) == expected


def test_late_refusal_keeps_previous_destination(tmp_path) -> None:
    cache = tmp_path / "INVENTED-cache"
    cache.mkdir()
    name = "assembly/bounded.json"
    producer._write(cache, name, {"INVENTED-valid": [1, 2, 3]})
    destination = cache / name
    expected = destination.read_bytes()
    late_float = {
        "rows": ["INVENTED-" * 40 for _ in range(100)],
        "zz_late": 1.5,
    }
    with pytest.raises(ManifestRefusal) as caught:
        producer._write(cache, name, late_float)
    assert caught.value.reason == "float_refused"
    assert destination.read_bytes() == expected
    assert list(destination.parent.iterdir()) == [destination]
