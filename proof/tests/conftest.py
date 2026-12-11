"""Fixture-owned miniature repository and invented caches for the places proof.

Before each pytest process run ``uv run --locked python
proof/tests/prepare_sources.py``. Fixtures read that untracked code snapshot;
all loaded production bindings and all mutations belong to each test's root.
"""

from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / ".overnight/tmp/proof-fixture-source"
PROOF = SOURCE / "proof"

# Review files the stage and the frame grid read. The tuple is the test's own
# list; stage_contract.REVIEW_INPUTS must equal it.
REVIEW_INPUTS = (
    "custodian/publicdata/review/arabic_tag.txt",
    "custodian/publicdata/review/district_layer_aliases.csv",
    "custodian/publicdata/review/flagship.yaml",
    "custodian/publicdata/review/flagship_candidates.yaml",
    "custodian/publicdata/review/greater_doha_municipalities.csv",
    "custodian/publicdata/review/municipality_names.csv",
    "custodian/publicdata/review/places_ovt_attribution.csv",
    "custodian/publicdata/review/places_ovt_categories.csv",
    "custodian/publicdata/review/population_indicators.csv",
    "custodian/publicdata/review/showcase_areas.yaml",
    "custodian/publicdata/review/showcase_gazetteer.yaml",
    "custodian/publicdata/review/verified_places.csv",
    "custodian/publicdata/review/zone_crosswalk.csv",
    "custodian/publicdata/review/zones_without_districts.csv",
)

# Cache files the stage reads. Not taken from the checker's name list.
CACHE_INPUTS = (
    "snapshot_pins.json",
    "places_ovt/part-00014",
    "bldg_ovt/part-00384",
    "bldg_ovt/part-00385",
    "places_fsq/copy",
    "roads_osm/graph",
    "places_s2_t06/areas/manifest.json",
    "places_s2_t06/areas/cells.json",
    "review/district_layer_aliases.csv",
    "bnd_hdx/tile",
    "bnd_zone_2020/tile",
    "bnd_district_2020/tile",
    "census_district_pop/tile",
    "bnd_muni_2025/tile",
    "pop_muni/tile",
    "build-run.json",
)

# Frame, graph, fsq, draw, the draw copy, the gazetteer consumer, municipalities.
UNREACHED = (
    "assembly/build.json",
    "assembly/draw.json",
    "assembly/draw_review_values.json",
    "assembly/draw_values.json",
    "assembly/frame.json",
    "assembly/fsq.json",
    "assembly/gis_property_singles.json",
    "assembly/graph/graph_edge.parquet",
    "assembly/graph/graph_node.parquet",
    "assembly/s2_t08_draw.json",
    "assembly/spine_graph.json",
    "frame_s2_t02/municipalities.json",
)

UNTOUCHED = "notes/kept.txt"
KIND = "places_stage_scoped"


@dataclass(frozen=True)
class Slot:
    """One temporary root: a miniature git repository and sibling caches."""

    root: Path
    mini: Path
    reference: Path
    copy: Path
    shell: Path
    check: Path
    module: Path


def load_module(path: Path, name: str):
    """Load a proof module by path. Tests do not import the checker's names."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(name)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def producer_outputs() -> tuple[str, ...]:
    """Places outputs parsed from stage.py, not from the checker."""
    source = (
        SOURCE / "custodian/src/eii_custodian/publicdata/places/stage.py"
    ).read_text(encoding="utf-8")
    tree = __import__("ast").parse(source)
    for node in tree.body:
        if isinstance(node, __import__("ast").Assign):
            for target in node.targets:
                if (
                    isinstance(target, __import__("ast").Name)
                    and target.id == "_OUTPUTS"
                ):
                    names = __import__("ast").literal_eval(node.value)
                    return tuple(f"places_s2_t06/{name}" for name in names)
    raise AssertionError("producer outputs")


def _git(mini: Path, *args: str) -> str:
    result = subprocess.run(
        ["git", "-C", str(mini), *args],
        check=False,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise AssertionError(result.stderr)
    return result.stdout.strip()


def _commit(mini: Path) -> None:
    subprocess.run(["git", "-C", str(mini), "init", "-q"], check=True)
    subprocess.run(["git", "-C", str(mini), "add", "--all"], check=True)
    subprocess.run(
        [
            "git",
            "-C",
            str(mini),
            "-c",
            "user.name=Fixture",
            "-c",
            "user.email=fixture@invalid",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-q",
            "-m",
            "invented",
        ],
        check=True,
    )


def _write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def fill_caches(reference: Path, copy: Path) -> None:
    """Invented bytes, the same in both caches."""
    files = (
        *producer_outputs(),
        *CACHE_INPUTS,
        *UNREACHED,
        UNTOUCHED,
    )
    for name in files:
        if name == "build-run.json":
            body = (
                json.dumps({"started_utc": "2001-02-03T04:05:06Z"}, sort_keys=True)
                + "\n"
            )
        else:
            body = f"invented {name}\n"
        _write(reference / name, body)
        _write(copy / name, body)


def build_report() -> str:
    """A build report whose protected key matches the producer constant."""
    payload = {
        "caveat_key": "open_listings_incomplete",
        "complete": True,
        "decision": "pending",
        "report": [],
        "required_verification": {"by_area": {}, "total": 0},
        "resolved": [],
        "shown": [],
    }
    return json.dumps(payload, sort_keys=True) + "\n"


def flagship_check() -> str:
    """A flagship check whose protected keys are the ones review cannot set."""
    payload = {
        "body": {"candidates": [], "method": "places.flagship.v1"},
        "caveat_key": "open_listings_incomplete",
        "digest": "",
        "manifest_sha256": "abc",
        "passed_keys": [],
        "passing_evidence": False,
    }
    return json.dumps(payload, sort_keys=True) + "\n"


@pytest.fixture
def slot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Miniature repository and caches inside pytest's temporary root."""
    mini = tmp_path / "mini"
    (mini / "proof").mkdir(parents=True)
    for name in (
        "scoped_replay.sh",
        "coverage_check.py",
        "places_stage_call.py",
        "stage_contract.py",
        "closure.py",
        "repo_root.py",
    ):
        source = PROOF / name
        if source.is_file():
            shutil.copy(source, mini / "proof" / name)
    for rel in REVIEW_INPUTS:
        _write(mini / rel, f"invented {rel}\n")
    # Seed code, never live data/configuration. Every tested origin and every
    # mutated binding below is then a member of this fixture's own checkout.
    for rel in ("custodian/src", "core/src"):
        shutil.copytree(SOURCE / rel, mini / rel)
    _write(mini / "custodian/publicdata/sources.yaml", "sources: []\n")
    _write(mini / "uv.lock", "")
    reference = tmp_path / "reference"
    copy = tmp_path / "copy"
    fill_caches(reference, copy)
    _write(reference / "places_s2_t06" / "build_report.json", build_report())
    _write(copy / "places_s2_t06" / "build_report.json", build_report())
    _write(reference / "places_s2_t06" / "flagship_check.json", flagship_check())
    _write(copy / "places_s2_t06" / "flagship_check.json", flagship_check())
    _commit(mini)
    saved = {
        name: module
        for name, module in sys.modules.copy().items()
        if name == "eii_custodian"
        or name.startswith("eii_custodian.")
        or name == "eii_core"
        or name.startswith("eii_core.")
        or name in {"closure", "stage_contract", "repo_root", "coverage_check"}
    }
    for name in saved:
        del sys.modules[name]
    monkeypatch.syspath_prepend(str(mini / "core/src"))
    monkeypatch.syspath_prepend(str(mini / "custodian/src"))
    monkeypatch.syspath_prepend(str(mini / "proof"))
    try:
        yield Slot(
            root=tmp_path,
            mini=mini,
            reference=reference,
            copy=copy,
            shell=mini / "proof" / "scoped_replay.sh",
            check=mini / "proof" / "coverage_check.py",
            module=mini / "proof" / "places_stage_call.py",
        )
    finally:
        for name in list(sys.modules):
            if (
                name == "eii_custodian"
                or name.startswith("eii_custodian.")
                or name == "eii_core"
                or name.startswith("eii_core.")
                or name in {"closure", "stage_contract", "repo_root", "coverage_check"}
            ):
                del sys.modules[name]
        sys.modules.update(saved)


def run(
    args: list[str], env: dict[str, str] | None = None
) -> subprocess.CompletedProcess[str]:
    """Run a command from the clone so the locked project resolves."""
    merged = os.environ.copy()
    if env is not None:
        merged.update(env)
        for key in [key for key in merged if key not in env]:
            del merged[key]
    for arg in args:
        path = Path(arg)
        if path.is_absolute() and path.parent.name == "proof":
            mini = path.parent.parent
            merged["PYTHONPATH"] = os.pathsep.join(
                (str(mini / "custodian/src"), str(mini / "core/src"))
            )
            break
    return subprocess.run(
        args,
        cwd=ROOT,
        env=merged,
        capture_output=True,
        text=True,
        check=False,
    )


def reason(result: subprocess.CompletedProcess[str]) -> str:
    lines = [line for line in result.stdout.splitlines() if line != ""]
    return lines[-1] if lines else ""


def git_value(mini: Path, revision: str) -> str:
    return _git(mini, "rev-parse", revision)


def contract(slot: Slot):
    path = slot.mini / "proof" / "stage_contract.py"
    if not path.is_file():
        return None
    return load_module(path, "stage_contract")


def receipt_payload(slot: Slot, module_sha: str) -> dict[str, object]:
    book = contract(slot)
    if book is None:
        return {
            "copy_listing_sha256": "cd",
            "copy_output_manifest_sha256": "ef",
            "ended_at": "t1",
            "head": git_value(slot.mini, "HEAD"),
            "inputs_sha256": {},
            "kind": KIND,
            "reference_listing_sha256": "ab",
            "seed": None,
            "stage_calling_module_sha256": module_sha,
            "stage_rc": 0,
            "started_at": "t0",
            "tree": git_value(slot.mini, "HEAD^{tree}"),
            "verdict": "PASS",
        }
    return {
        "copy_listing_sha256": book.listing_digest(slot.copy, "inputs"),
        "copy_output_manifest_sha256": book.listing_digest(slot.copy, "outputs"),
        "ended_at": "t1",
        "head": git_value(slot.mini, "HEAD"),
        "inputs_sha256": book.input_map(slot.mini, slot.copy),
        "kind": KIND,
        "reference_listing_sha256": book.listing_digest(slot.reference, "full"),
        "seed": None,
        "stage_calling_module_sha256": module_sha,
        "stage_rc": 0,
        "started_at": "t0",
        "tree": git_value(slot.mini, "HEAD^{tree}"),
        "verdict": "PASS",
    }


def write_receipt(
    slot: Slot, module_sha: str, **overrides: object
) -> tuple[Path, str, str]:
    payload = receipt_payload(slot, module_sha)
    parent = str(payload["reference_listing_sha256"])
    payload.update(overrides)
    path = slot.root / "receipt.json"
    path.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    return path, parent, module_sha


def module_sha(slot: Slot) -> str:
    if not slot.module.is_file():
        return "0" * 64
    return hashlib.sha256(slot.module.read_bytes()).hexdigest()


def check(
    slot: Slot, receipt: Path, parent: str, module: str
) -> subprocess.CompletedProcess[str]:
    return run(
        [
            "uv",
            "run",
            "--offline",
            "--locked",
            "python",
            str(slot.check),
            str(slot.reference),
            str(slot.copy),
            str(receipt),
            parent,
            module,
        ]
    )


def shell(
    slot: Slot,
    module: str,
    out: Path,
    *,
    copy: Path | None = None,
    reference: Path | None = None,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return run(
        [
            "bash",
            str(slot.shell),
            str(slot.copy if copy is None else copy),
            str(slot.reference if reference is None else reference),
            module,
            str(out),
        ],
        env=env,
    )


def row(result: subprocess.CompletedProcess[str], name: str) -> list[str]:
    prefix = name + " "
    for line in result.stdout.splitlines():
        if line.startswith(prefix):
            return line.split(" ")
    pytest.fail(f"missing row {name}")
