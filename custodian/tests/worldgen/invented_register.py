"""Build one invented register bundle from the committed stand-in files."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

from custodian.tests.repository_root import repository_root
from custodian.tests.test_registers import capture

import h3
from eii_custodian.publicdata.registers.build import build
from eii_custodian.publicdata.registers.bundle import load_bundle
from eii_custodian.publicdata.registers.provenance import Frame, digest

ROOT = repository_root(Path(__file__))
STANDIN = ROOT / "custodian/worldgen/register"
STANDIN_FILES = {
    name: STANDIN / name
    for name in (
        "establishments.csv",
        "companies.csv",
        "geocoded.csv",
        "events.csv",
    )
}
ACTIVITY_MAP = {"syn category": "A", "syn type": "B"}
FRAME_CELLS = frozenset(
    {
        h3.str_to_int(h3.latlng_to_cell(2.25, 1.25, 8)),
        h3.str_to_int(h3.latlng_to_cell(4.25, 3.25, 9)),
    }
)


def invented_frame() -> Frame:
    return Frame(FRAME_CELLS)


def standin_bytes() -> tuple[dict[str, bytes], dict[str, bytes]]:
    biz = {"establishments": STANDIN_FILES["establishments.csv"].read_bytes()}
    fc = {
        "companies": STANDIN_FILES["companies.csv"].read_bytes(),
        "geocoded": STANDIN_FILES["geocoded.csv"].read_bytes(),
        "events": STANDIN_FILES["events.csv"].read_bytes(),
    }
    return biz, fc


def stage_bundle(
    folder: Path,
    *,
    biz_files: dict[str, bytes] | None = None,
    fc_files: dict[str, bytes] | None = None,
    frame: Frame | None = None,
) -> tuple[Path, Path, frozenset[int]]:
    """Write a checked invented bundle, its pin, and the frame cells."""
    frame = invented_frame() if frame is None else frame
    default_biz, default_fc = standin_bytes()
    stage = folder / "stage"
    cache = folder / "cache"
    cache.mkdir(parents=True, exist_ok=True)
    build(
        stage,
        "public_only",
        frame,
        (
            capture(files=default_biz if biz_files is None else biz_files),
            capture(
                "fc_register",
                files=default_fc if fc_files is None else fc_files,
            ),
        ),
        (),
    )
    bundle = cache / "register_bundle"
    if bundle.exists():
        shutil.rmtree(bundle)
    shutil.copytree(stage / "current", bundle)
    pin = cache / "register_bundle_pin.json"
    pin.write_text(
        json.dumps(
            {
                "version": "register_bundle_pin_v1",
                "manifest_sha256": digest((bundle / "manifest.json").read_bytes()),
            }
        )
    )
    return bundle, pin, frame.cells


def write_activity_map(folder: Path, mapping: object | None = None) -> Path:
    path = folder / "activity.json"
    path.write_text(
        json.dumps(ACTIVITY_MAP if mapping is None else mapping, sort_keys=True)
    )
    return path


def loaded_bundle(folder: Path):
    bundle, pin, cells = stage_bundle(folder)
    return load_bundle(bundle, pin, cells), bundle, pin, cells
