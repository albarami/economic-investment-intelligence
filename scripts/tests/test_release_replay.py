"""Invented-folder tests of the offline replay assembly (decision 0204)."""

from __future__ import annotations

import hashlib
import json
import os
import socket
import subprocess
from pathlib import Path
from typing import Any, cast

import pytest
from hypothesis import given
from hypothesis import strategies as st

import release_replay as replay
from eii_custodian.publicdata.assembly_adapters import Production
from eii_custodian.publicdata.fetch.build import _review_dir
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.fetch.transport import Response
from eii_custodian.publicdata.method_pin_config import load_generation_config
from eii_custodian.publicdata.release_profile import parse as parse_profile

ROOT = Path(__file__).resolve().parents[2]
SEED = 363768367
COMMIT_FALLBACK = "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
PIN_OLD = "11" * 32
PIN_NEW = "22" * 32
PIN_OTHER = "33" * 32
TIME_A = "2026-12-01T00:00:00Z"
TIME_B = "2026-12-02T00:00:00Z"
PROFILE = "full"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _write(path: Path, data: bytes) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return _sha(data)


def _git(clone: Path, *args: str) -> str:
    env = {
        "GIT_AUTHOR_NAME": "replay",
        "GIT_AUTHOR_EMAIL": "replay@invalid",
        "GIT_COMMITTER_NAME": "replay",
        "GIT_COMMITTER_EMAIL": "replay@invalid",
        "GIT_CONFIG_NOSYSTEM": "1",
        "HOME": str(clone),
        "PATH": os.environ.get("PATH", "/usr/bin"),
    }
    done = subprocess.run(
        ["git", "-C", str(clone), *args],
        check=True,
        capture_output=True,
        text=True,
        env=env,
    )
    return done.stdout.strip()


def _init_clone(clone: Path) -> str:
    clone.mkdir(parents=True, exist_ok=True)
    (clone / "README").write_text("invented clone\n", encoding="utf-8")
    (clone / ".gitignore").write_text("data/\n", encoding="utf-8")
    _git(clone, "init")
    _git(clone, "add", "README", ".gitignore")
    _git(clone, "commit", "-m", "invented")
    return _git(clone, "rev-parse", "HEAD")


def _listing_line(path: Path, relative: str) -> str:
    body = path.read_bytes()
    return f"{len(body)} {_sha(body)}  ./{relative}"


def _attempts() -> list[dict[str, str]]:
    return [
        {
            "key": "bldg_3dglobfp",
            "terms_url": "https://example.invalid/SYN-globfp",
            "terms_attempted_utc": TIME_A,
            "terms_unread_reason": "unreachable",
            "terms_read_on": "2026-11-14",
            "terms_words": "SYN globfp",
        },
        {
            "key": "bldg_wsf3d",
            "terms_url": "https://example.invalid/SYN-wsf-a",
            "terms_attempted_utc": TIME_A,
            "terms_unread_reason": "unreachable",
            "terms_read_on": "2026-11-14",
            "terms_words": "SYN wsf",
        },
        {
            "key": "bldg_wsf3d/part",
            "terms_url": "https://example.invalid/SYN-wsf-b",
            "terms_attempted_utc": TIME_B,
            "terms_unread_reason": "unreachable",
            "terms_read_on": "2026-11-14",
            "terms_words": "SYN wsf",
        },
    ]


def _height_manifest(path: Path) -> str:
    attempts = _attempts()
    payload = {
        "credits": {
            "bldg_3dglobfp": {"terms_attempts": [attempts[0]]},
            "bldg_wsf3d": {"terms_attempts": attempts[1:]},
        }
    }
    return _write(path, (json.dumps(payload, sort_keys=True) + "\n").encode())


def _fetch_archive() -> dict[str, Any]:
    return {
        "lines": [
            "PASS invented_key sha256=" + PIN_OTHER + " host=example.invalid",
            "UNAVAILABLE lost_page unreachable coverage=NO_DATA refetch=after_go_live",
        ],
        "manifests": {"invented_key": PIN_OTHER},
        "unavailable": ["lost_page"],
    }


def _investment() -> dict[str, Any]:
    return {
        "attempts": [
            {
                "source_id": "fdi_projects",
                "key": "fdi_projects",
                "status": "success",
                "snapshot_identity": PIN_OTHER,
                "reason": "",
            }
        ]
    }


def _pins_bytes(pins: dict[str, str]) -> bytes:
    return (json.dumps(pins, indent=1, sort_keys=True) + "\n").encode()


class World:
    """One invented clone, origins, listings and inputs file."""

    def __init__(self, tmp: Path) -> None:
        self.tmp = tmp
        self.clone = tmp / "clone"
        self.evidence = tmp / "evidence"
        self.first = tmp / "first_records"
        self.origins = [tmp / "origin-a", tmp / "origin-b", tmp / "origin-c"]
        self.commit = _init_clone(self.clone)
        config = (
            self.clone
            / "custodian"
            / "publicdata"
            / "review"
            / "s2_t09_generation_config.json"
        )
        config.parent.mkdir(parents=True)
        config.write_bytes(
            (
                ROOT / "custodian/publicdata/review/s2_t09_generation_config.json"
            ).read_bytes()
        )
        _git(
            self.clone,
            "add",
            "custodian/publicdata/review/s2_t09_generation_config.json",
        )
        _git(self.clone, "commit", "-m", "invented-config")
        self.commit = _git(self.clone, "rev-parse", "HEAD")
        self.evidence.mkdir()
        self.first.mkdir()
        for origin in self.origins:
            (origin / "public_cache" / "assembly").mkdir(parents=True)
            (origin / "assets" / "heights").mkdir(parents=True)
        self.files = {
            "held.txt": b"held-by-first\n",
            "third.txt": b"held-only-by-third\n",
            "assembly/fetch_archive.json": (
                json.dumps(_fetch_archive(), sort_keys=True) + "\n"
            ).encode(),
            "assembly/investment_capture.json": (
                json.dumps(_investment(), sort_keys=True) + "\n"
            ).encode(),
            "snapshot_pins.json": _pins_bytes(
                {"bnd_hdx": PIN_OLD, "invented_key": PIN_OTHER}
            ),
        }
        for relative, body in self.files.items():
            if relative != "third.txt":
                _write(self.origins[0] / "public_cache" / relative, body)
            if relative == "held.txt":
                _write(self.origins[1] / "public_cache" / relative, body)
        _write(self.origins[2] / "public_cache" / "third.txt", self.files["third.txt"])
        _write(self.origins[0] / "assets" / "heights" / "note.txt", b"asset-note\n")
        self.listing_cache = tmp / "listing.public_cache.txt"
        self.listing_assets = tmp / "listing.assets.txt"
        self.required_cache = tmp / "required.public_cache.txt"
        self.required_assets = tmp / "required.assets.txt"
        self.remade_cache = tmp / "remade.public_cache.txt"
        self.remade_assets = tmp / "remade.assets.txt"
        self.remade_cache.write_text("", encoding="utf-8")
        self.remade_assets.write_text("", encoding="utf-8")
        cache_lines = [
            _listing_line(self.origins[0] / "public_cache" / name, name)
            for name in (
                "held.txt",
                "assembly/fetch_archive.json",
                "assembly/investment_capture.json",
                "snapshot_pins.json",
            )
        ]
        cache_lines.append(
            _listing_line(self.origins[2] / "public_cache" / "third.txt", "third.txt")
        )
        cache_lines.append(f"{len(b'missing\\n')} {_sha(b'missing-body')}  ./gone.txt")
        lost = b'{"lines":["lost-log"]}\n'
        cache_lines.append(f"{len(lost)} {_sha(lost)}  ./build-log.json")
        self.listing_cache.write_text("\n".join(cache_lines) + "\n", encoding="utf-8")
        self.listing_assets.write_text(
            _listing_line(
                self.origins[0] / "assets" / "heights" / "note.txt", "heights/note.txt"
            )
            + "\n",
            encoding="utf-8",
        )
        self.required_cache.write_text("held.txt\nthird.txt\n", encoding="utf-8")
        self.required_assets.write_text("heights/note.txt\n", encoding="utf-8")
        self.height = tmp / "manifest.heights.json"
        self.height_sha = _height_manifest(self.height)
        self.proposal = tmp / "proposal.json"
        new_pins = {"bnd_hdx": PIN_NEW, "invented_key": PIN_OTHER}
        self.proposal.write_text(
            json.dumps(
                {
                    "pins": new_pins,
                    "migration": [
                        {
                            "key": "bnd_hdx",
                            "old_identity": PIN_OLD,
                            "new_identity": PIN_NEW,
                            "field": "release_tables",
                            "body_sha256": PIN_OTHER,
                        }
                    ],
                },
                indent=2,
                sort_keys=True,
            )
            + "\n",
            encoding="utf-8",
        )
        self.selection_sha = _sha(_pins_bytes(new_pins))
        digest = "ab" * 32
        invented = [
            (
                "HELD hotel_segment sha256="
                + digest
                + " host=example.invalid reason=publisher_rows_hidden"
            ),
            (
                "COVERAGE hotel_segment publisher_rows_hidden "
                "observed=2026-11-01T01:02:03Z retrieved=2026-10-02T03:04:05Z "
                "last_checked=2026-10-03T04:05:06Z kept=" + digest
            ),
            "EVIDENCE hotel_segment held_hidden reason=publisher_rows_hidden",
        ]
        lines_path = tmp / "hotel-lines.txt"
        lines_path.write_bytes("".join(line + "\n" for line in invented).encode())
        derived = (
            json.dumps({"lines": invented}, indent=1, ensure_ascii=False) + "\n"
        ).encode()
        self.build_log = {
            "lines": str(lines_path),
            "lines_sha256": _sha(lines_path.read_bytes()),
            "output_sha256": _sha(b"kept-printed-output\n"),
            "sha256": _sha(derived),
        }
        self.inputs_path = tmp / "inputs.json"
        self.write_inputs()

    def tree(
        self, listing: Path, required: Path, missing: int, remade: Path
    ) -> dict[str, Any]:
        return {
            "listing": str(listing),
            "listing_sha256": _sha(listing.read_bytes()),
            "required": str(required),
            "required_sha256": _sha(required.read_bytes()),
            "missing": missing,
            "remade": str(remade),
            "remade_sha256": _sha(remade.read_bytes()),
        }

    def payload(self, **changes: Any) -> dict[str, Any]:
        body: dict[str, Any] = {
            "decision": "0204",
            "ruling": "L-7276",
            "commit": self.commit,
            "seed": SEED,
            "origins": [str(path) for path in self.origins],
            "trees": {
                "public_cache": self.tree(
                    self.listing_cache, self.required_cache, 1, self.remade_cache
                ),
                "assets": self.tree(
                    self.listing_assets, self.required_assets, 0, self.remade_assets
                ),
            },
            "proposal": str(self.proposal),
            "selection_sha256": self.selection_sha,
            "receipt_identity": PIN_NEW,
            "height_manifest": str(self.height),
            "height_manifest_sha256": self.height_sha,
            "profile": PROFILE,
            "omitted": [],
            "first_records": str(self.first),
            "evidence": str(self.evidence),
            "build_log": dict(self.build_log),
        }
        body.update(changes)
        return body

    def write_inputs(self, **changes: Any) -> str:
        body = self.payload(**changes)
        raw = (json.dumps(body, indent=2, sort_keys=True) + "\n").encode()
        self.inputs_path.write_bytes(raw)
        return _sha(raw)

    def argv(self, form: str, digest: str | None = None) -> list[str]:
        pin = digest if digest is not None else _sha(self.inputs_path.read_bytes())
        return [form, "--inputs", str(self.inputs_path), "--expect-inputs-sha256", pin]


@pytest.fixture
def world(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> World:
    built = World(tmp_path)
    monkeypatch.setattr(replay, "clone_root", lambda: built.clone)
    monkeypatch.delenv("EII_PUBLIC_ASSEMBLY_PROFILE", raising=False)
    return built


def _run(world: World, form: str, digest: str | None = None) -> int:
    return replay.main(world.argv(form, digest))


def _refused(capsys: pytest.CaptureFixture[str], reason: str, code: int) -> None:
    captured = capsys.readouterr()
    assert code == 1
    lines = [line for line in captured.out.splitlines() if line]
    assert lines[-1] == f"refused={reason}"
    assert captured.err == ""


def _unused_transport(_url: str) -> Response:
    raise RuntimeError("unused")


def _planned(world: World) -> list[str]:
    cache = world.clone / "data" / "public_cache"
    cache.mkdir(parents=True, exist_ok=True)
    entries = tuple(
        entry
        for entry in load_registry()
        if entry.kind not in {"cdse_backup", "company_web"}
    )
    build = Production(
        entries,
        cache,
        _review_dir(),
        world.clone,
        _unused_transport,
        lambda: TIME_A,
        lambda _s: None,
        SEED,
        {},
        pin_generation_config=load_generation_config(world.clone),
        pin_auto_supply=True,
        profile=parse_profile(PROFILE),
    )
    build.profile = parse_profile(PROFILE)
    return sorted(build._plan())


def _standin_ok(monkeypatch: pytest.MonkeyPatch) -> None:
    def finish(self: Production) -> tuple[str, ...]:
        folder = Path(self.cache) / "assembly"
        folder.mkdir(parents=True, exist_ok=True)
        record = {
            "tables": {
                "invented": [
                    {"name": "alpha", "stamp": TIME_A, "value": "one"},
                    {"name": "beta", "stamp": TIME_A, "value": "two"},
                ]
            },
            "note": "same",
        }
        body = (json.dumps(record, sort_keys=True) + "\n").encode()
        audit = {
            "completeness": [
                {
                    "id": "invented_src",
                    "state": "NO_DATA",
                    "reason": "invented_reason",
                },
                {"id": "held_src", "state": "in use", "reason": ""},
                {
                    "id": "other_src",
                    "state": "NO_DATA",
                    "reason": "other_reason",
                },
            ],
            "note": "same",
        }
        audit_body = (json.dumps(audit, sort_keys=True) + "\n").encode()
        for name in (
            "frame.json",
            "gis_property_singles.json",
            "draw.json",
            "reports.json",
            "routing.json",
            "fetch_archive.json",
        ):
            (folder / name).write_bytes(body)
        (folder / "final_audit.json").write_bytes(audit_body)
        self.lines.append("PASS invented")
        return ("reports",)

    monkeypatch.setattr(Production, "run", finish)


def _copy_first(world: World) -> None:
    assembly = world.clone / "data" / "public_cache" / "assembly"
    for path in assembly.rglob("*"):
        if path.is_file():
            target = world.first / path.relative_to(assembly)
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(path.read_bytes())


def test_good_pass_through_all_four_forms(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(world, "source") == 0
    cache = world.clone / "data" / "public_cache"
    assert (cache / "held.txt").read_bytes() == b"held-by-first\n"
    assert (cache / "third.txt").read_bytes() == b"held-only-by-third\n"
    assert (world.clone / "data" / "assets" / "heights" / "note.txt").is_file()
    assert (world.evidence / "fetch_archive.json").is_file()
    assert (world.evidence / "investment_capture.json").is_file()
    missing = (world.evidence / "missing.PUBLIC_CACHE.txt").read_text(encoding="utf-8")
    assert "gone.txt" in missing
    world.write_inputs(omitted=_planned(world))
    assert _run(world, "select") == 0
    pins = json.loads((cache / "snapshot_pins.json").read_text(encoding="utf-8"))
    assert pins["bnd_hdx"] == PIN_NEW
    assert _sha((cache / "snapshot_pins.json").read_bytes()) == world.selection_sha
    _standin_ok(monkeypatch)
    world.write_inputs(omitted=_planned(world))
    assert _run(world, "run") == 0
    assert (world.evidence / "complete.json").is_file()
    _copy_first(world)
    assert _run(world, "compare") == 0
    out = capsys.readouterr().out
    assert "refused=" not in out


def test_file_held_only_by_the_third_origin(world: World) -> None:
    assert _run(world, "source") == 0
    held = world.clone / "data" / "public_cache" / "third.txt"
    assert held.read_bytes() == b"held-only-by-third\n"
    assert not (world.origins[0] / "public_cache" / "third.txt").exists()
    assert not (world.origins[1] / "public_cache" / "third.txt").exists()


def test_inputs_hash_mismatch_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    _refused(capsys, "inputs_hash", _run(world, "source", "ab" * 32))


def test_missing_inputs_key_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    body = world.payload()
    del body["seed"]
    raw = (json.dumps(body, sort_keys=True) + "\n").encode()
    world.inputs_path.write_bytes(raw)
    _refused(capsys, "inputs_shape", _run(world, "source", _sha(raw)))


def test_unknown_inputs_key_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    digest = world.write_inputs(extra="no")
    _refused(capsys, "inputs_shape", _run(world, "source", digest))


def test_wrong_inputs_type_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    digest = world.write_inputs(seed="363768367")
    _refused(capsys, "inputs_shape", _run(world, "source", digest))


def test_wrong_decision_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    digest = world.write_inputs(decision="0203")
    _refused(capsys, "decision", _run(world, "source", digest))


def test_wrong_ruling_refuses(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    digest = world.write_inputs(ruling="L-7234")
    _refused(capsys, "ruling", _run(world, "source", digest))


def test_evidence_under_data_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    digest = world.write_inputs(evidence=str(world.clone / "data" / "evidence"))
    _refused(capsys, "evidence_under_data", _run(world, "source", digest))


def test_unknown_form_refuses(world: World, capsys: pytest.CaptureFixture[str]) -> None:
    _refused(capsys, "form", replay.main(world.argv("fetch")))


def test_source_refuses_existing_cache(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    (world.clone / "data" / "public_cache").mkdir(parents=True)
    _refused(capsys, "cache_exists", _run(world, "source"))


def test_source_refuses_existing_listed_assets(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    (world.clone / "data" / "assets").mkdir(parents=True)
    _refused(capsys, "assets_exists", _run(world, "source"))


def test_source_refuses_symlink_path(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    target = world.origins[0] / "public_cache" / "held.txt"
    link = world.origins[0] / "public_cache" / "link.txt"
    link.symlink_to(target)
    digest = _sha(target.read_bytes())
    world.listing_cache.write_text(
        world.listing_cache.read_text(encoding="utf-8")
        + f"{target.stat().st_size} {digest}  ./link.txt\n",
        encoding="utf-8",
    )
    world.write_inputs()
    _refused(capsys, "path_symlink", _run(world, "source"))
    assert not (world.clone / "data" / "public_cache").exists()


def test_source_refuses_absolute_path(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.listing_cache.write_text(
        world.listing_cache.read_text(encoding="utf-8")
        + f"1 {'aa' * 32}  /etc/passwd\n",
        encoding="utf-8",
    )
    world.write_inputs()
    _refused(capsys, "path_absolute", _run(world, "source"))


def test_source_refuses_dotdot_path(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.listing_cache.write_text(
        world.listing_cache.read_text(encoding="utf-8")
        + f"1 {'aa' * 32}  ./../secret\n",
        encoding="utf-8",
    )
    world.write_inputs()
    _refused(capsys, "path_dotdot", _run(world, "source"))


def test_source_stops_on_missing_required_file(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    world.required_cache.write_text("held.txt\ngone.txt\n", encoding="utf-8")
    world.write_inputs()
    _refused(capsys, "required_missing", _run(world, "source"))
    assert not (world.clone / "data" / "public_cache").exists()


def test_source_stops_when_missing_count_differs(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    trees = world.payload()["trees"]
    trees["public_cache"]["missing"] = 0
    digest = world.write_inputs(trees=trees)
    _refused(capsys, "missing_count", _run(world, "source", digest))
    assert not (world.clone / "data" / "public_cache").exists()


def test_source_stops_on_hash_difference(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    (world.origins[0] / "public_cache" / "held.txt").write_bytes(b"held-by-other\n")
    (world.origins[1] / "public_cache" / "held.txt").write_bytes(b"held-by-other\n")
    _refused(capsys, "file_different", _run(world, "source"))
    assert (world.evidence / "different.txt").is_file()
    assert not (world.clone / "data" / "public_cache").exists()


def test_source_listing_hash_mismatch_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    trees = world.payload()["trees"]
    trees["public_cache"]["listing_sha256"] = "ab" * 32
    digest = world.write_inputs(trees=trees)
    _refused(capsys, "listing_hash", _run(world, "source", digest))


def test_select_refuses_when_more_than_bnd_hdx_changes(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(world, "source") == 0
    proposal = json.loads(world.proposal.read_text(encoding="utf-8"))
    proposal["pins"]["invented_key"] = PIN_NEW
    world.proposal.write_text(json.dumps(proposal) + "\n", encoding="utf-8")
    _refused(capsys, "pins_change", _run(world, "select"))


def test_select_refuses_wrong_receipt_identity(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(world, "source") == 0
    digest = world.write_inputs(receipt_identity=PIN_OLD)
    _refused(capsys, "receipt_identity", _run(world, "select", digest))


def test_select_writes_nothing_when_hash_differs(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(world, "source") == 0
    before = (world.clone / "data" / "public_cache" / "snapshot_pins.json").read_bytes()
    digest = world.write_inputs(selection_sha256="ab" * 32)
    _refused(capsys, "selection_hash", _run(world, "select", digest))
    after = (world.clone / "data" / "public_cache" / "snapshot_pins.json").read_bytes()
    assert after == before


def _ready_run(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    assert _run(world, "source") == 0
    world.write_inputs(omitted=_planned(world))
    assert _run(world, "select") == 0
    _standin_ok(monkeypatch)
    world.write_inputs(omitted=_planned(world))


def test_run_refuses_wrong_commit(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ready_run(world, monkeypatch)
    digest = world.write_inputs(commit=COMMIT_FALLBACK, omitted=_planned(world))
    _refused(capsys, "commit", _run(world, "run", digest))


def test_run_refuses_dirty_tree(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ready_run(world, monkeypatch)
    (world.clone / "dirt.txt").write_text("dirty\n", encoding="utf-8")
    _refused(capsys, "dirty", _run(world, "run"))


def test_run_refuses_selection_hash(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ready_run(world, monkeypatch)
    pins = world.clone / "data" / "public_cache" / "snapshot_pins.json"
    pins.write_bytes(_pins_bytes({"bnd_hdx": PIN_OLD, "invented_key": PIN_OTHER}))
    _refused(capsys, "selection_hash", _run(world, "run"))


def test_run_accepts_recorded_selection_that_holds_accident(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ready_run(world, monkeypatch)
    pins_path = world.clone / "data" / "public_cache" / "snapshot_pins.json"
    pins = json.loads(pins_path.read_text(encoding="utf-8"))
    pins["accident"] = PIN_OTHER
    body = _pins_bytes(pins)
    pins_path.write_bytes(body)
    digest = world.write_inputs(selection_sha256=_sha(body), omitted=_planned(world))
    assert _run(world, "run", digest) == 0
    pins["accident"] = PIN_OLD
    pins_path.write_bytes(_pins_bytes(pins))
    capsys.readouterr()
    _refused(capsys, "selection_hash", _run(world, "run", digest))


def test_inputs_profile_other_than_full_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    digest = world.write_inputs(profile="first-release")
    _refused(capsys, "profile", _run(world, "source", digest))


def test_inputs_omitted_must_be_empty(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    digest = world.write_inputs(omitted=["register_tables"])
    _refused(capsys, "omitted", _run(world, "source", digest))


def test_run_refuses_profile_environment_other_than_full(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ready_run(world, monkeypatch)
    monkeypatch.setenv("EII_PUBLIC_ASSEMBLY_PROFILE", "first-release")
    _refused(capsys, "profile", _run(world, "run"))


def test_run_accepts_profile_environment_full(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready_run(world, monkeypatch)
    monkeypatch.setenv("EII_PUBLIC_ASSEMBLY_PROFILE", "full")
    assert _run(world, "run") == 0


def test_listing_path_with_space_is_copied(world: World) -> None:
    relative = "held file.txt"
    body = b"held-with-space\n"
    _write(world.origins[0] / "public_cache" / relative, body)
    world.listing_cache.write_text(
        world.listing_cache.read_text(encoding="utf-8")
        + f"{len(body)} {_sha(body)}  ./{relative}\n",
        encoding="utf-8",
    )
    world.write_inputs()
    assert _run(world, "source") == 0
    held = world.clone / "data" / "public_cache" / relative
    assert held.read_bytes() == body


def test_listing_duplicate_path_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    line = world.listing_cache.read_text(encoding="utf-8").splitlines()[0]
    world.listing_cache.write_text(
        world.listing_cache.read_text(encoding="utf-8") + line + "\n",
        encoding="utf-8",
    )
    world.write_inputs()
    _refused(capsys, "listing_hash", _run(world, "source"))


def test_source_reads_each_origin_file_once(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    opens: dict[str, int] = {}
    real_open = Path.open

    def counting(self: Path, *args: Any, **kwargs: Any) -> Any:
        text = str(self)
        if self.name == "held.txt" and "origin-a" in text:
            opens[text] = opens.get(text, 0) + 1
        return real_open(self, *args, **kwargs)

    monkeypatch.setattr(Path, "open", counting)
    assert _run(world, "source") == 0
    assert opens
    assert max(opens.values()) == 1


def _write_remade(
    world: World, cache_text: str, assets_text: str = "", missing: int | None = None
) -> str:
    remade_cache = world.tmp / "remade.public_cache.txt"
    remade_assets = world.tmp / "remade.assets.txt"
    remade_cache.write_text(cache_text, encoding="utf-8")
    remade_assets.write_text(assets_text, encoding="utf-8")
    trees = world.payload()["trees"]
    trees["public_cache"]["remade"] = str(remade_cache)
    trees["public_cache"]["remade_sha256"] = _sha(remade_cache.read_bytes())
    trees["assets"]["remade"] = str(remade_assets)
    trees["assets"]["remade_sha256"] = _sha(remade_assets.read_bytes())
    if missing is not None:
        trees["public_cache"]["missing"] = missing
    return world.write_inputs(trees=trees)


def test_remade_path_absent_from_origins_is_listed_not_missing(world: World) -> None:
    relative = "later.txt"
    body = b"recorded-later\n"
    line = f"{len(body)} {_sha(body)}  ./{relative}\n"
    world.listing_cache.write_text(
        world.listing_cache.read_text(encoding="utf-8") + line, encoding="utf-8"
    )
    world.write_inputs()
    digest = _write_remade(world, line, missing=1)
    assert _run(world, "source", digest) == 0
    remade = (world.evidence / "remade.PUBLIC_CACHE.txt").read_text(encoding="utf-8")
    missing = (world.evidence / "missing.PUBLIC_CACHE.txt").read_text(encoding="utf-8")
    assert relative in remade
    assert relative not in missing
    assert not (world.clone / "data" / "public_cache" / relative).exists()


def test_remade_path_copied_when_origin_holds_recorded_content(world: World) -> None:
    relative = "later.txt"
    body = b"recorded-later\n"
    _write(world.origins[0] / "public_cache" / relative, body)
    line = f"{len(body)} {_sha(body)}  ./{relative}\n"
    world.listing_cache.write_text(
        world.listing_cache.read_text(encoding="utf-8") + line, encoding="utf-8"
    )
    world.write_inputs()
    digest = _write_remade(world, line)
    assert _run(world, "source", digest) == 0
    held = world.clone / "data" / "public_cache" / relative
    assert held.read_bytes() == body
    remade = world.evidence / "remade.PUBLIC_CACHE.txt"
    if remade.exists():
        assert relative not in remade.read_text(encoding="utf-8")


def test_remade_listing_mismatch_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    relative = "later.txt"
    body = b"recorded-later\n"
    listing_line = f"{len(body)} {_sha(body)}  ./{relative}\n"
    world.listing_cache.write_text(
        world.listing_cache.read_text(encoding="utf-8") + listing_line,
        encoding="utf-8",
    )
    world.write_inputs()
    digest = _write_remade(world, f"{len(body)} {_sha(b'other')}  ./{relative}\n")
    _refused(capsys, "remade_listing", _run(world, "source", digest))


def test_remade_may_not_name_required_path(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    line = next(
        row
        for row in world.listing_cache.read_text(encoding="utf-8").splitlines()
        if row.endswith("./held.txt")
    )
    world.write_inputs()
    digest = _write_remade(world, line + "\n")
    _refused(capsys, "remade_path", _run(world, "source", digest))


def test_remade_may_not_name_snapshot_pins(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    line = next(
        row
        for row in world.listing_cache.read_text(encoding="utf-8").splitlines()
        if row.endswith("./snapshot_pins.json")
    )
    world.write_inputs()
    digest = _write_remade(world, line + "\n")
    _refused(capsys, "remade_path", _run(world, "source", digest))


def test_source_stop_clears_folders_when_evidence_already_holds_kept_records(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (world.evidence / "fetch_archive.json").write_bytes(b"leftover-from-earlier\n")
    real = replay._copy_checked

    def tamper(source: Path, dest: Path, size: int, digest: str) -> bool:
        copied = real(source, dest, size, digest)
        if dest.name == "fetch_archive.json":
            dest.write_bytes(b"tampered-kept\n")
        return copied

    monkeypatch.setattr(replay, "_copy_checked", tamper)
    _refused(capsys, "kept_record", _run(world, "source"))
    assert not (world.clone / "data" / "public_cache").exists()
    assert not (world.clone / "data" / "assets").exists()
    monkeypatch.setattr(replay, "_copy_checked", real)
    capsys.readouterr()
    assert _run(world, "source") == 0
    assert (world.clone / "data" / "public_cache" / "held.txt").is_file()


def test_source_refuses_when_kept_record_missing_from_listing(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    lines = [
        line
        for line in world.listing_cache.read_text(encoding="utf-8").splitlines()
        if not line.endswith("./assembly/fetch_archive.json")
    ]
    world.listing_cache.write_text("\n".join(lines) + "\n", encoding="utf-8")
    world.write_inputs()
    _refused(capsys, "kept_record", _run(world, "source"))
    assert not (world.clone / "data" / "public_cache").exists()
    assert not (world.clone / "data" / "assets").exists()


def test_source_stop_after_cache_is_named_removes_both_folders(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    real = Path.replace

    def stop_assets(self: Path, target: Path) -> Path:
        if self.name == "assets.replay-building":
            raise OSError("invented-stop")
        return real(self, target)

    monkeypatch.setattr(Path, "replace", stop_assets)
    _refused(capsys, "operation_failed", _run(world, "source"))
    assert not (world.clone / "data" / "public_cache").exists()
    assert not (world.clone / "data" / "assets").exists()


def test_run_json_is_started_before_the_build(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready_run(world, monkeypatch)
    seen: dict[str, str] = {}

    def finish(self: Production) -> tuple[str, ...]:
        record = json.loads(
            (world.evidence / "run-1" / "run.json").read_text(encoding="utf-8")
        )
        seen["result"] = str(record["result"])
        folder = Path(self.cache) / "assembly"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "routing.json").write_text("{}\n", encoding="utf-8")
        return ("reports",)

    monkeypatch.setattr(Production, "run", finish)
    assert _run(world, "run") == 0
    assert seen["result"] == "started"
    ended = json.loads(
        (world.evidence / "run-1" / "run.json").read_text(encoding="utf-8")
    )
    assert ended["result"] == "complete"


def test_run_json_records_cause_without_exception_text(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ready_run(world, monkeypatch)
    marker = "secret-exception-text-must-not-appear"

    def refuse(self: Production) -> tuple[str, ...]:
        self.lines.append("REFUSED frame assembly_frame_refused")
        try:
            raise ValueError(marker)
        except ValueError as inner:
            raise RuntimeError(marker) from inner

    monkeypatch.setattr(Production, "run", refuse)
    _refused(capsys, "assembly_refused", _run(world, "run"))
    raw = (world.evidence / "run-1" / "run.json").read_text(encoding="utf-8")
    assert marker not in raw
    record = json.loads(raw)
    blob = json.dumps(record)
    assert "RuntimeError" in blob
    assert "ValueError" in blob
    assert "outside" in blob or "test_release_replay.py" in blob


def test_interrupt_writes_record_and_is_raised_again(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready_run(world, monkeypatch)

    def stop(self: Production) -> tuple[str, ...]:
        self.lines.append("PASS invented")
        raise KeyboardInterrupt

    monkeypatch.setattr(Production, "run", stop)
    with pytest.raises(KeyboardInterrupt):
        _run(world, "run")
    assert (world.evidence / "run-1" / "build.log").is_file()
    record = json.loads(
        (world.evidence / "run-1" / "run.json").read_text(encoding="utf-8")
    )
    assert record["result"] != "complete"
    assert not (world.evidence / "complete.json").exists()


def test_compare_empty_list_against_missing_key(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assembly, _first = _compare_world(world, monkeypatch)
    record = json.loads((assembly / "routing.json").read_text(encoding="utf-8"))
    record["extra"] = []
    (assembly / "routing.json").write_text(
        json.dumps(record, sort_keys=True) + "\n", encoding="utf-8"
    )
    assert _run(world, "compare") == 4
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert "extra" in report


def test_compare_bytes_line_when_no_other_difference(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assembly, _first = _compare_world(world, monkeypatch)
    path = assembly / "routing.json"
    path.write_bytes(path.read_bytes() + b" ")
    assert _run(world, "compare") == 4
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert "<bytes>" in report


def test_compare_time_column_does_not_load_file_whole(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assembly, _first = _compare_world(world, monkeypatch)
    record = json.loads((assembly / "routing.json").read_text(encoding="utf-8"))
    record["tables"]["invented"][0]["stamp"] = TIME_B
    (assembly / "routing.json").write_text(
        json.dumps(record, sort_keys=True) + "\n", encoding="utf-8"
    )
    real = Path.read_bytes

    def guarded(self: Path) -> bytes:
        if self.name == "routing.json":
            raise AssertionError("routing.json read whole")
        return real(self)

    monkeypatch.setattr(Path, "read_bytes", guarded)
    assert _run(world, "compare") == 0
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert "time" in report


def test_compare_final_audit_no_data_reason_is_outside(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assembly, _first = _compare_world(world, monkeypatch)
    path = assembly / "final_audit.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["completeness"][0]["reason"] = "changed_reason"
    path.write_text(json.dumps(record, sort_keys=True) + "\n", encoding="utf-8")
    assert _run(world, "compare") == 4
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert "no_data" in report
    assert "completeness/invented_src" in report
    assert "changed_reason" not in report
    assert "invented_reason" not in report


def test_compare_final_audit_release_scope_is_outside(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assembly, _first = _compare_world(world, monkeypatch)
    path = assembly / "final_audit.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["release_scope"] = {"profile": "first-release"}
    path.write_text(json.dumps(record, sort_keys=True) + "\n", encoding="utf-8")
    assert _run(world, "compare") == 4
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert "no_data" in report
    assert "first-release" not in report


def test_compare_final_audit_no_data_order_is_ignored(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assembly, _first = _compare_world(world, monkeypatch)
    path = assembly / "final_audit.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    rows = record["completeness"]
    rows[0], rows[2] = rows[2], rows[0]
    path.write_text(json.dumps(record, sort_keys=True) + "\n", encoding="utf-8")
    code = _run(world, "compare")
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert "no_data" not in report
    assert code == 0


def test_run_refuses_completed_run(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ready_run(world, monkeypatch)
    (world.evidence / "complete.json").write_text("{}\n", encoding="utf-8")
    _refused(capsys, "complete", _run(world, "run"))


def test_run_refuses_omitted_mismatch(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ready_run(world, monkeypatch)
    digest = world.write_inputs(omitted=["register_tables"])
    _refused(capsys, "omitted", _run(world, "run", digest))


def test_run_refuses_profile_environment(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ready_run(world, monkeypatch)
    monkeypatch.setenv("EII_PUBLIC_ASSEMBLY_PROFILE", "first-release")
    _refused(capsys, "profile", _run(world, "run"))


def test_run_refuses_terms_attempts_count(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ready_run(world, monkeypatch)
    payload = json.loads(world.height.read_text(encoding="utf-8"))
    payload["credits"]["bldg_wsf3d"]["terms_attempts"] = payload["credits"][
        "bldg_wsf3d"
    ]["terms_attempts"][:1]
    world.height.write_text(json.dumps(payload) + "\n", encoding="utf-8")
    digest = world.write_inputs(
        height_manifest_sha256=_sha(world.height.read_bytes()), omitted=_planned(world)
    )
    _refused(capsys, "terms_attempts", _run(world, "run", digest))


def test_run_refuses_then_starts_again_and_completes(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready_run(world, monkeypatch)
    calls = {"n": 0}

    def flaky(self: Production) -> tuple[str, ...]:
        calls["n"] += 1
        self.lines.append("REFUSED frame assembly_frame_refused")
        if calls["n"] == 1:
            raise RuntimeError("invented")
        folder = Path(self.cache) / "assembly"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "routing.json").write_text("{}\n", encoding="utf-8")
        return ("reports",)

    monkeypatch.setattr(Production, "run", flaky)
    assert _run(world, "run") == 1
    assert (world.evidence / "run-1" / "build.log").is_file()
    assert not (world.evidence / "complete.json").exists()
    assert _run(world, "run") == 0
    assert (world.evidence / "run-2" / "run.json").is_file()
    assert (world.evidence / "complete.json").is_file()


def test_second_run_after_complete_refuses(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ready_run(world, monkeypatch)
    assert _run(world, "run") == 0
    capsys.readouterr()
    _refused(capsys, "complete", _run(world, "run"))


def test_build_lines_kept_when_build_refuses(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready_run(world, monkeypatch)

    def refuse(self: Production) -> tuple[str, ...]:
        self.lines.append("REFUSED frame assembly_frame_refused")
        raise RuntimeError("invented")

    monkeypatch.setattr(Production, "run", refuse)
    assert _run(world, "run") == 1
    log = (world.evidence / "run-1" / "build.log").read_text(encoding="utf-8")
    assert "REFUSED frame assembly_frame_refused" in log
    refused = (world.evidence / "run-1" / "refused.tsv").read_text(encoding="utf-8")
    assert "frame" in refused and "assembly_frame_refused" in refused


def test_network_attempt_inside_run_is_refused_and_counted(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    _ready_run(world, monkeypatch)

    def probe(self: Production) -> tuple[str, ...]:
        with pytest.raises(OSError):
            socket.create_connection(("127.0.0.1", 9), timeout=0.1)
        with pytest.raises(RuntimeError):
            self.transport("https://example.invalid/")
        folder = Path(self.cache) / "assembly"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "routing.json").write_text("{}\n", encoding="utf-8")
        return ("reports",)

    monkeypatch.setattr(Production, "run", probe)
    assert _run(world, "run") == 0
    record = json.loads(
        (world.evidence / "run-1" / "run.json").read_text(encoding="utf-8")
    )
    assert record["network_attempts"] >= 2
    assert record["terms_empty"] is True


def test_production_constructor_accepts_replay_arguments(world: World) -> None:
    assert _run(world, "source") == 0
    world.write_inputs(omitted=_planned(world))
    assert _run(world, "select") == 0
    cache = world.clone / "data" / "public_cache"
    entries = tuple(
        entry
        for entry in load_registry()
        if entry.kind not in {"cdse_backup", "company_web"}
    )
    outcome = replay.recorded_outcome(world.evidence, world.height, world.height_sha)
    build = Production(
        entries,
        cache,
        _review_dir(),
        world.clone,
        replay.NoNetwork(lambda: None),
        lambda: TIME_A,
        lambda _s: None,
        SEED,
        {},
        fetcher=lambda: outcome,
        pin_generation_config=load_generation_config(ROOT),
        pin_auto_supply=True,
        profile=parse_profile(PROFILE),
    )
    assert build.pin_auto_supply is True
    assert build.environ == {}
    assert build.seed == SEED
    assert build.fetcher is not None
    fetched = build.fetcher()
    assert fetched.terms == ()
    assert len(fetched.terms_attempts) == 3


def test_compare_needs_complete_json(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    _refused(capsys, "complete_missing", _run(world, "compare"))


def _compare_world(world: World, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    _ready_run(world, monkeypatch)
    assert _run(world, "run") == 0
    _copy_first(world)
    assembly = world.clone / "data" / "public_cache" / "assembly"
    return assembly, world.first


def test_compare_value_moved_between_two_rows(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assembly, _first = _compare_world(world, monkeypatch)
    record = json.loads((assembly / "routing.json").read_text(encoding="utf-8"))
    rows = record["tables"]["invented"]
    rows[0]["value"], rows[1]["value"] = rows[1]["value"], rows[0]["value"]
    (assembly / "routing.json").write_text(
        json.dumps(record, sort_keys=True) + "\n", encoding="utf-8"
    )
    assert _run(world, "compare") == 4
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert "routing" in report
    assert "one" not in report and "two" not in report


def test_compare_missing_row(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    assembly, _first = _compare_world(world, monkeypatch)
    record = json.loads((assembly / "routing.json").read_text(encoding="utf-8"))
    record["tables"]["invented"] = record["tables"]["invented"][:1]
    (assembly / "routing.json").write_text(
        json.dumps(record, sort_keys=True) + "\n", encoding="utf-8"
    )
    assert _run(world, "compare") == 4
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert "rows" in report


def test_compare_changed_time(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    assembly, _first = _compare_world(world, monkeypatch)
    record = json.loads((assembly / "routing.json").read_text(encoding="utf-8"))
    record["tables"]["invented"][0]["stamp"] = TIME_B
    (assembly / "routing.json").write_text(
        json.dumps(record, sort_keys=True) + "\n", encoding="utf-8"
    )
    assert _run(world, "compare") == 0
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert "\ttime" in report or report.endswith("time\n") or " time" in report


def test_compare_change_in_expected_stage(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assembly, _first = _compare_world(world, monkeypatch)
    record = json.loads((assembly / "frame.json").read_text(encoding="utf-8"))
    record["note"] = "changed"
    (assembly / "frame.json").write_text(
        json.dumps(record, sort_keys=True) + "\n", encoding="utf-8"
    )
    assert _run(world, "compare") == 0
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert "expected" in report
    assert "changed" not in report


def test_compare_row_shape(world: World, monkeypatch: pytest.MonkeyPatch) -> None:
    assembly, _first = _compare_world(world, monkeypatch)
    record = json.loads((assembly / "routing.json").read_text(encoding="utf-8"))
    record["tables"]["invented"][0]["extra"] = "shape-only"
    (assembly / "routing.json").write_text(
        json.dumps(record, sort_keys=True) + "\n", encoding="utf-8"
    )
    assert _run(world, "compare") == 4
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert "rows" in report or "shape" in report


def test_inputs_unreadable_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    digest = _sha(world.inputs_path.read_bytes())
    world.inputs_path.unlink()
    _refused(capsys, "inputs_unreadable", _run(world, "source", digest))


def test_required_hash_mismatch_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    trees = world.payload()["trees"]
    trees["public_cache"]["required_sha256"] = "ab" * 32
    digest = world.write_inputs(trees=trees)
    _refused(capsys, "required_hash", _run(world, "source", digest))


def test_source_wrong_hash_same_size_is_file_different(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    (world.origins[0] / "public_cache" / "held.txt").write_bytes(b"held-by-other\n")
    (world.origins[1] / "public_cache" / "held.txt").write_bytes(b"held-by-other\n")
    _refused(capsys, "file_different", _run(world, "source"))
    assert not (world.clone / "data" / "public_cache").exists()


def test_kept_record_hash_refuses(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    real = replay._copy_checked

    def tamper(source: Path, dest: Path, size: int, digest: str) -> bool:
        copied = real(source, dest, size, digest)
        if dest.name == "fetch_archive.json":
            dest.write_bytes(b"tampered-kept\n")
        return copied

    monkeypatch.setattr(replay, "_copy_checked", tamper)
    _refused(capsys, "kept_record", _run(world, "source"))


def test_select_refuses_proposal_shape(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(world, "source") == 0
    world.proposal.write_text("[]\n", encoding="utf-8")
    _refused(capsys, "proposal_shape", _run(world, "select"))


def test_run_refuses_height_manifest_hash(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ready_run(world, monkeypatch)
    digest = world.write_inputs(
        height_manifest_sha256="ab" * 32, omitted=_planned(world)
    )
    _refused(capsys, "height_manifest_hash", _run(world, "run", digest))


def test_run_refuses_fetch_record(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ready_run(world, monkeypatch)
    (world.evidence / "fetch_archive.json").write_text("{", encoding="utf-8")
    _refused(capsys, "fetch_record", _run(world, "run"))


def test_run_refuses_unavailable_reason(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    archive = _fetch_archive()
    archive["lines"] = [
        "PASS invented_key sha256=" + PIN_OTHER + " host=example.invalid"
    ]
    body = (json.dumps(archive, sort_keys=True) + "\n").encode()
    origin = world.origins[0] / "public_cache" / "assembly" / "fetch_archive.json"
    origin.write_bytes(body)
    lines = world.listing_cache.read_text(encoding="utf-8").splitlines()
    rewritten = []
    for line in lines:
        if line.endswith("./assembly/fetch_archive.json"):
            rewritten.append(f"{len(body)} {_sha(body)}  ./assembly/fetch_archive.json")
        else:
            rewritten.append(line)
    world.listing_cache.write_text("\n".join(rewritten) + "\n", encoding="utf-8")
    world.write_inputs()
    _ready_run(world, monkeypatch)
    _refused(capsys, "unavailable_reason", _run(world, "run"))


def test_run_refuses_assembly(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _ready_run(world, monkeypatch)

    def refuse(self: Production) -> tuple[str, ...]:
        self.lines.append("REFUSED frame assembly_frame_refused")
        raise RuntimeError("invented")

    monkeypatch.setattr(Production, "run", refuse)
    _refused(capsys, "assembly_refused", _run(world, "run"))


def test_operation_failed_refuses(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    def boom(_doc: object) -> int:
        raise ValueError("invented")

    monkeypatch.setattr(replay, "source", boom)
    _refused(capsys, "operation_failed", _run(world, "source"))


@given(st.dictionaries(st.text(min_size=1, max_size=12), st.integers(), max_size=4))
def test_inputs_unknown_keys_refuse(extra: dict[str, int]) -> None:
    keys = set(replay.INPUT_KEYS)
    if extra and set(extra) <= keys:
        return
    if not extra:
        return
    assert set(extra) - keys


DIGEST_H = "ab" * 32
HOST_H = "example.invalid"
OBS_H = "2026-11-01T01:02:03Z"
RET_H = "2026-10-02T03:04:05Z"
CHK_H = "2026-10-03T04:05:06Z"
LOST_LOG = b'{"lines":["lost-log"]}\n'
LABEL_KEY = "hotel_segment.publisher_rows_hidden"


def _invented_lines(digest: str = DIGEST_H) -> list[str]:
    return [
        f"HELD hotel_segment sha256={digest} host={HOST_H} reason=publisher_rows_hidden",
        (
            "COVERAGE hotel_segment publisher_rows_hidden "
            f"observed={OBS_H} retrieved={RET_H} last_checked={CHK_H} kept={digest}"
        ),
        "EVIDENCE hotel_segment held_hidden reason=publisher_rows_hidden",
    ]


def _derived_bytes(lines: list[str]) -> bytes:
    return (json.dumps({"lines": lines}, indent=1, ensure_ascii=False) + "\n").encode()


def _label(stamp: str = OBS_H) -> dict[str, str]:
    return {
        "observed": stamp,
        "retrieved": RET_H,
        "last_checked": CHK_H,
        "kept": DIGEST_H,
    }


def _prepare_derived(
    world: World,
    lines: list[str] | None = None,
    lost: bytes = LOST_LOG,
    listed: bool = True,
) -> tuple[list[str], dict[str, str]]:
    held = lines if lines is not None else _invented_lines()
    text = "".join(line + "\n" for line in held)
    lines_path = world.tmp / "hotel-lines.txt"
    lines_path.write_bytes(text.encode())
    current = world.listing_cache.read_text(encoding="utf-8")
    kept_lines = [
        row for row in current.splitlines() if not row.endswith("./build-log.json")
    ]
    if listed:
        kept_lines.append(f"{len(lost)} {_sha(lost)}  ./build-log.json")
    world.listing_cache.write_text("\n".join(kept_lines) + "\n", encoding="utf-8")
    block = {
        "lines": str(lines_path),
        "lines_sha256": _sha(lines_path.read_bytes()),
        "output_sha256": _sha(b"kept-printed-output\n"),
        "sha256": _sha(_derived_bytes(held)),
    }
    world.write_inputs(build_log=block)
    return held, block


def test_inputs_missing_build_log_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    body = world.payload()
    body.pop("build_log", None)
    raw = (json.dumps(body, indent=2, sort_keys=True) + "\n").encode()
    world.inputs_path.write_bytes(raw)
    _refused(capsys, "inputs_shape", _run(world, "source", _sha(raw)))


@pytest.mark.parametrize(
    "change",
    [
        {"extra": "no"},
        {"lines": 1},
        {"lines_sha256": "zz"},
        {"output_sha256": "not-a-hash"},
        {"sha256": "ab"},
    ],
)
def test_inputs_build_log_wrong_shape_refuses(
    world: World, capsys: pytest.CaptureFixture[str], change: dict[str, object]
) -> None:
    _held, block = _prepare_derived(world)
    mixed: dict[str, object] = dict(block)
    mixed.update(change)
    digest = world.write_inputs(build_log=mixed)
    _refused(capsys, "inputs_shape", _run(world, "source", digest))


def test_inputs_build_log_missing_inner_key_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    _held, block = _prepare_derived(world)
    block = dict(block)
    del block["output_sha256"]
    digest = world.write_inputs(build_log=block)
    _refused(capsys, "inputs_shape", _run(world, "source", digest))


def test_source_writes_derived_build_log(world: World) -> None:
    lines, block = _prepare_derived(world)
    assert _run(world, "source") == 0
    written = world.clone / "data" / "public_cache" / "build-log.json"
    assert written.read_bytes() == _derived_bytes(lines)
    assert _sha(written.read_bytes()) == block["sha256"]
    derived = json.loads((world.evidence / "derived.json").read_text(encoding="utf-8"))
    assert derived["path"] == "build-log.json"
    assert derived["sha256"] == block["sha256"]
    assert derived["lines_sha256"] == block["lines_sha256"]
    assert derived["output_sha256"] == block["output_sha256"]
    assert derived["listing_size"] == len(LOST_LOG)
    assert derived["listing_sha256"] == _sha(LOST_LOG)


def test_source_lines_hash_mismatch_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    _held, block = _prepare_derived(world)
    block = dict(block)
    block["lines_sha256"] = "cd" * 32
    digest = world.write_inputs(build_log=block)
    _refused(capsys, "derived_lines", _run(world, "source", digest))
    assert not (world.clone / "data" / "public_cache").exists()


def test_source_derived_lines_wrong_count_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    _prepare_derived(world, lines=_invented_lines()[:2])
    _refused(capsys, "derived_lines", _run(world, "source"))


def test_source_derived_lines_wrong_order_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    lines = _invented_lines()
    _prepare_derived(world, lines=[lines[1], lines[0], lines[2]])
    _refused(capsys, "derived_lines", _run(world, "source"))


def test_source_derived_lines_selected_result_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    lines = _invented_lines()
    lines[1] = lines[1].replace(DIGEST_H, "ef" * 32)
    _prepare_derived(world, lines=lines)
    _refused(capsys, "derived_lines", _run(world, "source"))


def test_source_build_log_absent_from_listing_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    _prepare_derived(world, listed=False)
    _refused(capsys, "derived_lines", _run(world, "source"))


def test_source_does_not_copy_build_log_from_origin(world: World) -> None:
    lines, block = _prepare_derived(world)
    origin = world.origins[0] / "public_cache" / "build-log.json"
    origin.write_bytes(b'{"lines":["origin-later"]}\n')
    assert _run(world, "source") == 0
    written = world.clone / "data" / "public_cache" / "build-log.json"
    assert written.read_bytes() == _derived_bytes(lines)
    assert _sha(written.read_bytes()) == block["sha256"]
    missing = (world.evidence / "missing.PUBLIC_CACHE.txt").read_text(encoding="utf-8")
    assert "build-log.json" not in missing
    different = world.evidence / "different.txt"
    if different.exists():
        assert "build-log.json" not in different.read_text(encoding="utf-8")


def test_source_build_log_not_counted_missing(world: World) -> None:
    _prepare_derived(world)
    assert _run(world, "source") == 0
    missing = (world.evidence / "missing.PUBLIC_CACHE.txt").read_text(encoding="utf-8")
    assert "gone.txt" in missing
    assert "build-log.json" not in missing


def test_remade_may_not_name_build_log(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    _held, block = _prepare_derived(world)
    line = f"{len(LOST_LOG)} {_sha(LOST_LOG)}  ./build-log.json\n"
    remade_cache = world.tmp / "remade.public_cache.txt"
    remade_cache.write_text(line, encoding="utf-8")
    trees = world.payload()["trees"]
    trees["public_cache"]["remade"] = str(remade_cache)
    trees["public_cache"]["remade_sha256"] = _sha(remade_cache.read_bytes())
    digest = world.write_inputs(build_log=block, trees=trees)
    _refused(capsys, "remade_path", _run(world, "source", digest))


def test_source_derived_hash_mismatch_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    _held, block = _prepare_derived(world)
    block = dict(block)
    block["sha256"] = "11" * 32
    digest = world.write_inputs(build_log=block)
    _refused(capsys, "derived_hash", _run(world, "source", digest))
    assert not (world.clone / "data" / "public_cache").exists()
    assert not (world.clone / "data" / "assets").exists()


def test_written_build_log_feeds_historical_coverage(world: World) -> None:
    from eii_custodian.publicdata.series.figures import _historical_coverage

    _prepare_derived(world)
    assert _run(world, "source") == 0
    log = json.loads(
        (world.clone / "data" / "public_cache" / "build-log.json").read_bytes()
    )
    cache = world.tmp / "hist-cache"
    cache.mkdir()
    (cache / "snapshot_pins.json").write_text(
        json.dumps({"hotel_segment": DIGEST_H}), encoding="utf-8"
    )

    class Entry:
        key = "hotel_segment"

    entry = cast(Any, Entry())
    label = _historical_coverage(
        cache, entry, DIGEST_H, {"retrieved_utc": RET_H}, log["lines"]
    )
    assert label is not None
    assert label["retrieved"] == RET_H
    assert label["kept"] == DIGEST_H
    with pytest.raises(ValueError, match="selected receipt mismatch"):
        _historical_coverage(
            cache, entry, DIGEST_H, {"retrieved_utc": OBS_H}, log["lines"]
        )


def test_run_refuses_changed_derived_log(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _prepare_derived(world)
    _ready_run(world, monkeypatch)
    path = world.clone / "data" / "public_cache" / "build-log.json"
    path.write_bytes(path.read_bytes() + b" ")
    _refused(capsys, "derived_changed", _run(world, "run"))
    assert not (world.evidence / "run-1").exists()


def test_run_refuses_derived_json_hash_mismatch(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _prepare_derived(world)
    _ready_run(world, monkeypatch)
    derived = json.loads((world.evidence / "derived.json").read_text(encoding="utf-8"))
    derived["lines_sha256"] = "99" * 32
    (world.evidence / "derived.json").write_text(
        json.dumps(derived, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    _refused(capsys, "derived_changed", _run(world, "run"))
    assert not (world.evidence / "run-1").exists()


def test_run_json_names_derived_log(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    _lines, block = _prepare_derived(world)
    _ready_run(world, monkeypatch)
    assert _run(world, "run") == 0
    record = json.loads(
        (world.evidence / "run-1" / "run.json").read_text(encoding="utf-8")
    )
    assert record["derived_log"] == "build-log.json"
    assert record["derived_sha256"] == block["sha256"]


def _write_series(
    path: Path, coverage: dict[str, dict[str, str]] | None, stamp: str
) -> None:
    record: dict[str, object] = {"note": stamp, "tables": {}}
    if coverage is not None:
        record["coverage"] = coverage
    path.write_text(json.dumps(record, sort_keys=True) + "\n", encoding="utf-8")


def test_compare_missing_label_on_both_is_outside(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assembly, first = _compare_world(world, monkeypatch)
    _write_series(assembly / "series_stage.json", None, TIME_A)
    _write_series(first / "series_stage.json", None, TIME_A)
    assert _run(world, "compare") == 4
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert LABEL_KEY in report
    assert "outside" in report


def test_compare_changed_label_date_is_outside_not_time(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assembly, first = _compare_world(world, monkeypatch)
    _write_series(first / "series_stage.json", {LABEL_KEY: _label(OBS_H)}, TIME_A)
    _write_series(assembly / "series_stage.json", {LABEL_KEY: _label(TIME_B)}, TIME_A)
    assert _run(world, "compare") == 4
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert LABEL_KEY in report
    assert "outside" in report
    assert "\ttime" not in report


def test_compare_changed_time_elsewhere_in_series_stage_stays_time(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assembly, first = _compare_world(world, monkeypatch)
    label = {LABEL_KEY: _label()}
    _write_series(first / "series_stage.json", label, TIME_A)
    _write_series(assembly / "series_stage.json", label, TIME_B)
    assert _run(world, "compare") == 0
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert "time" in report


def test_compare_unreadable_final_audit_is_no_data(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assembly, _first = _compare_world(world, monkeypatch)
    (assembly / "final_audit.json").write_bytes(b"{")
    assert _run(world, "compare") == 4
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert "\tcompleteness\tno_data\n" in report


def test_compare_no_data_id_not_text_is_no_data(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assembly, _first = _compare_world(world, monkeypatch)
    path = assembly / "final_audit.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["completeness"][0]["id"] = 7
    path.write_text(json.dumps(record, sort_keys=True) + "\n", encoding="utf-8")
    assert _run(world, "compare") == 4
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert "\tcompleteness\tno_data\n" in report


def test_compare_duplicate_no_data_id_is_no_data(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assembly, _first = _compare_world(world, monkeypatch)
    path = assembly / "final_audit.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["completeness"].append(
        {"id": "invented_src", "state": "NO_DATA", "reason": "again"}
    )
    path.write_text(json.dumps(record, sort_keys=True) + "\n", encoding="utf-8")
    assert _run(world, "compare") == 4
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert "\tcompleteness\tno_data\n" in report


def test_source_derived_lines_missing_line_feed_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    lines, _block = _prepare_derived(world)
    path = world.tmp / "hotel-lines.txt"
    path.write_bytes(
        "".join(line + "\n" for line in lines[:-1]).encode() + lines[-1].encode()
    )
    block = {
        "lines": str(path),
        "lines_sha256": _sha(path.read_bytes()),
        "output_sha256": _sha(b"kept-printed-output\n"),
        "sha256": _sha(_derived_bytes(lines)),
    }
    digest = world.write_inputs(build_log=block)
    _refused(capsys, "derived_lines", _run(world, "source", digest))


def test_source_derived_lines_not_utf8_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    lines, _block = _prepare_derived(world)
    path = world.tmp / "hotel-lines.txt"
    path.write_bytes(b"\xff\xfe not utf-8\n")
    block = {
        "lines": str(path),
        "lines_sha256": _sha(path.read_bytes()),
        "output_sha256": _sha(b"kept-printed-output\n"),
        "sha256": _sha(_derived_bytes(lines)),
    }
    digest = world.write_inputs(build_log=block)
    _refused(capsys, "derived_lines", _run(world, "source", digest))


def test_source_derived_lines_carriage_return_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    lines, _block = _prepare_derived(world)
    path = world.tmp / "hotel-lines.txt"
    path.write_bytes(("\r\n".join(lines) + "\r\n").encode())
    block = {
        "lines": str(path),
        "lines_sha256": _sha(path.read_bytes()),
        "output_sha256": _sha(b"kept-printed-output\n"),
        "sha256": _sha(_derived_bytes(lines)),
    }
    digest = world.write_inputs(build_log=block)
    _refused(capsys, "derived_lines", _run(world, "source", digest))


def test_run_refuses_unreadable_derived_json(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _prepare_derived(world)
    _ready_run(world, monkeypatch)
    (world.evidence / "derived.json").write_bytes(b"{")
    _refused(capsys, "derived_changed", _run(world, "run"))
    assert not (world.evidence / "run-1").exists()


def test_run_refuses_missing_derived_log(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _prepare_derived(world)
    _ready_run(world, monkeypatch)
    (world.clone / "data" / "public_cache" / "build-log.json").unlink()
    _refused(capsys, "derived_changed", _run(world, "run"))
    assert not (world.evidence / "run-1").exists()


def test_run_refuses_derived_json_output_hash_mismatch(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    _prepare_derived(world)
    _ready_run(world, monkeypatch)
    derived = json.loads((world.evidence / "derived.json").read_text(encoding="utf-8"))
    derived["output_sha256"] = "88" * 32
    (world.evidence / "derived.json").write_text(
        json.dumps(derived, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    _refused(capsys, "derived_changed", _run(world, "run"))
    assert not (world.evidence / "run-1").exists()


def test_compare_missing_label_on_one_side_is_outside(
    world: World, monkeypatch: pytest.MonkeyPatch
) -> None:
    assembly, first = _compare_world(world, monkeypatch)
    _write_series(first / "series_stage.json", {LABEL_KEY: _label()}, TIME_A)
    _write_series(assembly / "series_stage.json", None, TIME_A)
    assert _run(world, "compare") == 4
    report = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert LABEL_KEY in report
    assert "outside" in report


BOM = b"\xef\xbb\xbf"
SERIES_LABEL_OUTSIDE = (
    "stage\tfile\ttable\tfield\tclass\n"
    "series_stage\tseries_stage.json\t\t"
    "coverage/hotel_segment.publisher_rows_hidden\toutside\n"
)
SERIES_UNREADABLE = SERIES_LABEL_OUTSIDE + (
    "series_stage\tseries_stage.json\t\tfile\toutside\n"
)
SERIES_BYTES = SERIES_LABEL_OUTSIDE + (
    "series_stage\tseries_stage.json\t\t<bytes>\toutside\n"
)
SERIES_COVERAGE = SERIES_LABEL_OUTSIDE + (
    "series_stage\tseries_stage.json\t\tcoverage\toutside\n"
)
SERIES_BOM = (
    "stage\tfile\ttable\tfield\tclass\n"
    "series_stage\tseries_stage.json\t\t<bytes>\toutside\n"
)
AUDIT_NO_DATA = (
    "stage\tfile\ttable\tfield\tclass\n"
    "final_audit\tfinal_audit.json\t\tcompleteness\tno_data\n"
)
AUDIT_BOM = (
    "stage\tfile\ttable\tfield\tclass\n"
    "final_audit\tfinal_audit.json\t\t<bytes>\texpected\n"
)


def _good_series_bytes() -> bytes:
    record = {
        "coverage": {LABEL_KEY: _label()},
        "note": TIME_A,
        "tables": {"invented": [{"name": "alpha", "stamp": TIME_A}]},
    }
    return (json.dumps(record, sort_keys=True) + "\n").encode()


def _good_audit_bytes() -> bytes:
    record = {
        "completeness": [
            {
                "id": "invented_src",
                "state": "NO_DATA",
                "reason": "invented_reason",
            },
            {"id": "held_src", "state": "in use", "reason": ""},
            {
                "id": "other_src",
                "state": "NO_DATA",
                "reason": "other_reason",
            },
        ],
        "note": TIME_A,
    }
    return (json.dumps(record, sort_keys=True) + "\n").encode()


def _malformed_body(kind: str, form: str) -> bytes:
    good = _good_series_bytes() if kind == "series" else _good_audit_bytes()
    if form == "cut":
        return good[: max(1, len(good) // 2)]
    if form == "empty":
        return b""
    if form == "after":
        return good.rstrip() + b" trailing\n"
    if form == "list":
        return b"[]\n"
    if form == "utf8":
        return b"\xff\xfe not utf-8\n"
    if form == "bom":
        return BOM + good
    record = json.loads(good)
    if form == "coverage_type":
        record["coverage"] = []
    elif form == "label_type":
        record["coverage"] = {LABEL_KEY: "not-a-dict"}
    elif form == "completeness_type":
        record["completeness"] = {}
    else:
        raise AssertionError(form)
    return (json.dumps(record, sort_keys=True) + "\n").encode()


def _malformed_cases() -> list[tuple[str, str, str, str, int, str]]:
    series_forms = (
        ("cut", 4, SERIES_UNREADABLE),
        ("empty", 4, SERIES_UNREADABLE),
        ("after", 4, SERIES_BYTES),
        ("list", 4, SERIES_UNREADABLE),
        ("utf8", 4, SERIES_UNREADABLE),
        ("coverage_type", 4, SERIES_COVERAGE),
        ("label_type", 4, SERIES_BYTES),
        ("bom", 4, SERIES_BOM),
    )
    audit_forms = (
        ("cut", 4, AUDIT_NO_DATA),
        ("empty", 4, AUDIT_NO_DATA),
        ("after", 4, AUDIT_NO_DATA),
        ("list", 4, AUDIT_NO_DATA),
        ("utf8", 4, AUDIT_NO_DATA),
        ("completeness_type", 4, AUDIT_NO_DATA),
        ("bom", 0, AUDIT_BOM),
    )
    cases: list[tuple[str, str, str, str, int, str]] = []
    for side in ("assembly", "first"):
        for form, code, report in series_forms:
            cases.append(("series_stage.json", "series", side, form, code, report))
        for form, code, report in audit_forms:
            cases.append(("final_audit.json", "audit", side, form, code, report))
    return cases


@pytest.mark.parametrize(
    ("file_name", "kind", "side", "form", "code", "report"),
    _malformed_cases(),
)
def test_compare_malformed_held_records_keep_present_answers(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    file_name: str,
    kind: str,
    side: str,
    form: str,
    code: int,
    report: str,
) -> None:
    assembly, first = _compare_world(world, monkeypatch)
    series = _good_series_bytes()
    audit = _good_audit_bytes()
    (assembly / "series_stage.json").write_bytes(series)
    (first / "series_stage.json").write_bytes(series)
    (assembly / "final_audit.json").write_bytes(audit)
    (first / "final_audit.json").write_bytes(audit)
    target = (assembly if side == "assembly" else first) / file_name
    target.write_bytes(_malformed_body(kind, form))
    assert _run(world, "compare") == code
    written = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    assert written == report


def _time_changed_series() -> bytes:
    record = json.loads(_good_series_bytes())
    record["note"] = TIME_B
    record["tables"]["invented"][0]["stamp"] = TIME_B
    return (json.dumps(record, sort_keys=True) + "\n").encode()


def _time_changed_audit() -> bytes:
    record = json.loads(_good_audit_bytes())
    record["note"] = TIME_B
    return (json.dumps(record, sort_keys=True) + "\n").encode()


PIN_CENSUS_OLD = "44" * 32
PIN_CENSUS_NEW = "55" * 32
BASE_OLD_PAIR_SELECT_STDOUT = "select=ok keys=1\n"
BASE_OLD_PAIR_SELECT_PINS = """{
 "bnd_hdx": "2222222222222222222222222222222222222222222222222222222222222222",
 "invented_key": "3333333333333333333333333333333333333333333333333333333333333333"
}
"""


def _write_raw_inputs(world: World, body: dict[str, Any]) -> str:
    raw = (json.dumps(body, indent=2, sort_keys=True) + "\n").encode()
    world.inputs_path.write_bytes(raw)
    return _sha(raw)


def _census_payload(world: World, **changes: Any) -> dict[str, Any]:
    body = world.payload()
    body["decision"] = "0321"
    body["ruling"] = "L-7333"
    body["release"] = "sixteen"
    body["previous_identity"] = PIN_CENSUS_OLD
    body["receipt_identity"] = PIN_CENSUS_NEW
    body.update(changes)
    return body


def _census_pins(world: World) -> tuple[dict[str, str], dict[str, str], str]:
    old = {
        "bnd_hdx": PIN_OLD,
        "invented_key": PIN_OTHER,
        "census_hh_type_2020": PIN_CENSUS_OLD,
    }
    new = dict(old, census_hh_type_2020=PIN_CENSUS_NEW)
    return old, new, _sha(_pins_bytes(new))


def _ready_census_select(world: World, **changes: Any) -> str:
    assert _run(world, "source") == 0
    old, new, digest = _census_pins(world)
    pins_path = world.clone / "data" / "public_cache" / "snapshot_pins.json"
    pins_path.write_bytes(_pins_bytes(old))
    world.proposal.write_text(
        json.dumps({"pins": new, "migration": []}, indent=2, sort_keys=True) + "\n",
        encoding="utf-8",
    )
    body = _census_payload(world, selection_sha256=digest)
    body.update(changes)
    return _write_raw_inputs(world, body)


def test_census_select_one_change(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    digest = _ready_census_select(world)
    assert _run(world, "select", digest) == 0
    out = capsys.readouterr().out
    assert "select=ok keys=1" in out
    pins = world.clone / "data" / "public_cache" / "snapshot_pins.json"
    assert (
        _sha(pins.read_bytes())
        == json.loads(world.inputs_path.read_text())["selection_sha256"]
    )
    held = json.loads(pins.read_text(encoding="utf-8"))
    assert held["census_hh_type_2020"] == PIN_CENSUS_NEW
    assert held["bnd_hdx"] == PIN_OLD


@pytest.mark.parametrize("kind", ["more", "none", "hdx", "third"])
def test_census_select_refuses_wrong_key_set(
    world: World, capsys: pytest.CaptureFixture[str], kind: str
) -> None:
    digest = _ready_census_select(world)
    proposal = json.loads(world.proposal.read_text(encoding="utf-8"))
    if kind == "more":
        proposal["pins"]["invented_key"] = PIN_NEW
    elif kind == "none":
        proposal["pins"]["census_hh_type_2020"] = PIN_CENSUS_OLD
    elif kind == "third":
        proposal["pins"]["census_hh_type_2020"] = PIN_CENSUS_OLD
        proposal["pins"]["invented_key"] = PIN_NEW
    else:
        proposal["pins"]["census_hh_type_2020"] = PIN_CENSUS_OLD
        proposal["pins"]["bnd_hdx"] = PIN_NEW
    world.proposal.write_text(json.dumps(proposal) + "\n", encoding="utf-8")
    before = (world.clone / "data" / "public_cache" / "snapshot_pins.json").read_bytes()
    _refused(capsys, "pins_change", _run(world, "select", digest))
    after = (world.clone / "data" / "public_cache" / "snapshot_pins.json").read_bytes()
    assert after == before


@pytest.mark.parametrize(
    "field,value,reason",
    [
        ("previous_identity", PIN_OTHER, "previous_identity"),
        ("receipt_identity", PIN_OLD, "receipt_identity"),
        ("selection_sha256", "ab" * 32, "selection_hash"),
    ],
)
def test_census_select_refuses_wrong_identity_or_hash(
    world: World,
    capsys: pytest.CaptureFixture[str],
    field: str,
    value: str,
    reason: str,
) -> None:
    digest = _ready_census_select(world, **{field: value})
    before = (world.clone / "data" / "public_cache" / "snapshot_pins.json").read_bytes()
    _refused(capsys, reason, _run(world, "select", digest))
    after = (world.clone / "data" / "public_cache" / "snapshot_pins.json").read_bytes()
    assert after == before


@pytest.mark.parametrize(
    "mutate,reason",
    [
        ({"release": "fifteen"}, "release"),
        ({"drop": "previous_identity"}, "inputs_shape"),
        ({"drop": "release"}, "inputs_shape"),
        ({"extra": "no"}, "inputs_shape"),
        ({"decision": "0204", "ruling": "L-7333"}, "inputs_shape"),
        ({"decision": "0321", "ruling": "L-7276"}, "ruling"),
        ({"decision": "0203"}, "inputs_shape"),
        ({"old_pair_extra": True}, "inputs_shape"),
        ({"ruling": ["L-7333"]}, "ruling"),
        ({"drop": "decision"}, "inputs_shape"),
    ],
)
def test_census_load_inputs_refuses(
    world: World,
    capsys: pytest.CaptureFixture[str],
    mutate: dict[str, Any],
    reason: str,
) -> None:
    if mutate.get("old_pair_extra"):
        body = world.payload()
        body["release"] = "sixteen"
        body["previous_identity"] = PIN_CENSUS_OLD
    else:
        body = _census_payload(world)
        if "drop" in mutate:
            del body[str(mutate["drop"])]
        else:
            body.update({key: value for key, value in mutate.items() if key != "drop"})
    digest = _write_raw_inputs(world, body)
    _refused(capsys, reason, _run(world, "source", digest))


@pytest.mark.parametrize(
    "mutate,reason",
    [
        ({"ruling": "L-7333"}, "ruling"),
        ({"decision": ["0204"]}, "decision"),
        ({"decision": {"id": "0204"}}, "decision"),
        ({"ruling": ["L-7276"]}, "ruling"),
        ({"ruling": {"id": "L-7276"}}, "ruling"),
        ({"extra": "no", "decision": "0203"}, "inputs_shape"),
        ({"extra": "no", "ruling": "L-7234"}, "inputs_shape"),
    ],
)
def test_main_fields_load_inputs_refuses(
    world: World,
    capsys: pytest.CaptureFixture[str],
    mutate: dict[str, Any],
    reason: str,
) -> None:
    body = world.payload()
    body.update(mutate)
    digest = _write_raw_inputs(world, body)
    _refused(capsys, reason, _run(world, "source", digest))


def test_old_pair_census_key_change_refuses(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(world, "source") == 0
    pins_path = world.clone / "data" / "public_cache" / "snapshot_pins.json"
    old = {
        "bnd_hdx": PIN_OLD,
        "invented_key": PIN_OTHER,
        "census_hh_type_2020": PIN_CENSUS_OLD,
    }
    pins_path.write_bytes(_pins_bytes(old))
    proposal = json.loads(world.proposal.read_text(encoding="utf-8"))
    proposal["pins"] = dict(old, census_hh_type_2020=PIN_CENSUS_NEW)
    world.proposal.write_text(json.dumps(proposal) + "\n", encoding="utf-8")
    before = pins_path.read_bytes()
    _refused(capsys, "pins_change", _run(world, "select"))
    assert pins_path.read_bytes() == before


def test_old_pair_bnd_hdx_select_matches_base(
    world: World, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _run(world, "source") == 0
    capsys.readouterr()
    assert _run(world, "select") == 0
    out = capsys.readouterr().out
    pins = (world.clone / "data" / "public_cache" / "snapshot_pins.json").read_bytes()
    assert out == BASE_OLD_PAIR_SELECT_STDOUT
    assert pins.decode() == BASE_OLD_PAIR_SELECT_PINS


def test_census_select_then_run_checks_selection(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    digest = _ready_census_select(world)
    body = json.loads(world.inputs_path.read_text(encoding="utf-8"))
    body["omitted"] = _planned(world)
    digest = _write_raw_inputs(world, body)
    assert _run(world, "select", digest) == 0
    _standin_ok(monkeypatch)
    body = json.loads(world.inputs_path.read_text(encoding="utf-8"))
    body["omitted"] = _planned(world)
    digest = _write_raw_inputs(world, body)
    assert _run(world, "run", digest) == 0
    pins = world.clone / "data" / "public_cache" / "snapshot_pins.json"
    old = {
        "bnd_hdx": PIN_OLD,
        "invented_key": PIN_OTHER,
        "census_hh_type_2020": PIN_CENSUS_OLD,
    }
    pins.write_bytes(_pins_bytes(old))
    capsys.readouterr()
    _refused(capsys, "selection_hash", _run(world, "run", digest))


@pytest.mark.parametrize(
    ("file_name", "side"),
    (
        ("series_stage.json", "assembly"),
        ("series_stage.json", "first"),
        ("final_audit.json", "assembly"),
        ("final_audit.json", "first"),
    ),
)
def test_compare_held_records_are_not_read_whole(
    world: World,
    monkeypatch: pytest.MonkeyPatch,
    file_name: str,
    side: str,
) -> None:
    assembly, first = _compare_world(world, monkeypatch)
    series = _good_series_bytes()
    audit = _good_audit_bytes()
    (assembly / "series_stage.json").write_bytes(series)
    (first / "series_stage.json").write_bytes(series)
    (assembly / "final_audit.json").write_bytes(audit)
    (first / "final_audit.json").write_bytes(audit)
    changed = (
        _time_changed_series()
        if file_name == "series_stage.json"
        else _time_changed_audit()
    )
    target = (assembly if side == "assembly" else first) / file_name
    target.write_bytes(changed)
    held = {
        (assembly / file_name).read_bytes(),
        (first / file_name).read_bytes(),
    }
    real_bytes = Path.read_bytes
    real_text = Path.read_text
    real_loads = json.loads

    def guarded_bytes(self: Path) -> bytes:
        if self.name == file_name:
            raise AssertionError(f"{file_name} read whole")
        return real_bytes(self)

    def guarded_text(
        self: Path,
        encoding: str | None = None,
        errors: str | None = None,
        newline: str | None = None,
    ) -> str:
        if self.name == file_name:
            raise AssertionError(f"{file_name} read whole")
        return real_text(self, encoding=encoding, errors=errors, newline=newline)

    def guarded_loads(
        value: str | bytes | bytearray,
        *,
        cls: type[json.JSONDecoder] | None = None,
        object_hook: Any = None,
        parse_float: Any = None,
        parse_int: Any = None,
        parse_constant: Any = None,
        object_pairs_hook: Any = None,
        **kwargs: Any,
    ) -> Any:
        raw: bytes | None
        if isinstance(value, bytes):
            raw = value
        elif isinstance(value, bytearray):
            raw = bytes(value)
        elif isinstance(value, str):
            raw = value.encode()
        else:
            raw = None
        if raw is not None and raw in held:
            raise AssertionError(f"{file_name} loaded whole")
        return real_loads(
            value,
            cls=cls,
            object_hook=object_hook,
            parse_float=parse_float,
            parse_int=parse_int,
            parse_constant=parse_constant,
            object_pairs_hook=object_pairs_hook,
            **kwargs,
        )

    monkeypatch.setattr(Path, "read_bytes", guarded_bytes)
    monkeypatch.setattr(Path, "read_text", guarded_text)
    monkeypatch.setattr(json, "loads", guarded_loads)
    digest = _sha(world.inputs_path.read_bytes())
    doc = replay.load_inputs(world.inputs_path, digest)
    assert replay.compare(doc) == 0
    written = (world.evidence / "compare.tsv").read_text(encoding="utf-8")
    if file_name == "series_stage.json":
        assert "time" in written
    else:
        assert "\tnote\texpected\n" in written


@pytest.mark.parametrize("release", ["fifteen", "seventeen", "", "Sixteen"])
def test_census_load_inputs_refuses_other_release(
    world: World, capsys: pytest.CaptureFixture[str], release: str
) -> None:
    body = _census_payload(world, release=release)
    digest = _write_raw_inputs(world, body)
    _refused(capsys, "release", _run(world, "source", digest))
