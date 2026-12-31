"""Declaration-only world-build step; its answer uses the private channel."""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [
    str(ROOT / "core/src"),
    str(ROOT / "custodian/src"),
    str(Path(__file__).parent),
]

import world_channel  # noqa: E402

from eii_custodian.worldgen.calibration.declared import read_declaration  # noqa: E402
from eii_custodian.worldgen.calibration.values import CalibrationError  # noqa: E402

CLOSED_CODES = frozenset(
    {
        "missing_declared_format",
        "missing_sha256",
        "missing_metadata",
        "declared_format_shape",
        "declared_format_minimum",
        "declared_format_unit",
        "digest",
    }
)


def declaration_answer() -> bytes:
    """Inspect the declaration alone, returning only the admitted channel form."""
    declared = read_declaration(world_channel.declaration(None))
    members = [["companies", "companies.csv"], ["workforce", "workforce.csv"]]
    members.extend([item.role, item.file_name] for item in declared.further)
    return json.dumps(
        {"digest": declared.sha256, "members": members}, separators=(",", ":")
    ).encode("ascii")


def main() -> None:
    """Send one bounded answer, with no parser text on either standard stream."""
    payload = b'{"code":"declared_format_shape"}'
    try:
        payload = declaration_answer()
    except CalibrationError as error:
        if (
            len(error.args) == 1
            and type(error.args[0]) is str
            and error.args[0] in CLOSED_CODES
        ):
            payload = json.dumps({"code": error.args[0]}, separators=(",", ":")).encode(
                "ascii"
            )
    except Exception:
        pass
    world_channel.answer(payload)


if __name__ == "__main__":
    main()
