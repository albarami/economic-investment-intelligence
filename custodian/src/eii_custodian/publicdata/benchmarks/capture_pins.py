"""Closed, tracked capture-pin specifications; DER loading belongs to load_pin."""

from pathlib import Path

import yaml

from .fetch import CAPTURE_BEFORE_SKIP


def load_capture_pins(path: Path | None = None) -> dict[str, dict[str, str] | None]:
    """Read specifications only; never open intake, certificate or cache files."""
    target = path or (
        Path(__file__).resolve().parents[4]
        / "publicdata/review/benchmark_capture_pins.yaml"
    )
    try:
        data = yaml.safe_load(target.read_text(encoding="utf-8"))
        if not isinstance(data, dict) or set(data) != CAPTURE_BEFORE_SKIP:
            raise ValueError("benchmark capture_pins_unreadable")
        for spec in data.values():
            if spec is None:
                continue
            if not isinstance(spec, dict) or set(spec) != {
                "host",
                "sha256",
                "file",
                "security_review",
            }:
                raise ValueError("benchmark capture_pins_unreadable")
            if any(not isinstance(value, str) for value in spec.values()):
                raise ValueError("benchmark capture_pins_unreadable")
        return data
    except (OSError, UnicodeError, yaml.YAMLError):
        raise ValueError("benchmark capture_pins_unreadable") from None
