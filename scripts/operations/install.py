"""Exact-byte Public application and release installation, without a builder."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import zipfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from operations.common import Refusal, encoded, read_json, sha
from operations.config import Environment, write_target

HASH = re.compile(r"[0-9a-f]{64}\Z")
COMMIT = re.compile(r"[0-9a-f]{40}\Z")
LOAD_OUTPUTS = frozenset({"release.duckdb", "load_receipt.json"})
WITHHOLDING_PATH = "artefacts/reports/layer_withholding.json"
WITHHOLDING_LAYERS = (
    "commercial_points",
    "landmarks",
    "fdi_projects",
    "public_places",
    "health_centres",
    "rail_plan",
)
WITHHOLDING_REASONS = frozenset(
    {"published_text_length", "published_text_form", "published_text_identifier"}
)
WITHHOLDING_PRIMARY_TABLES = frozenset(
    {
        "pub_poi_comm",
        "gazetteer",
        "fdi_projects",
        "pub_health_centre",
        "pub_rail_plan",
    }
)
WITHHOLDING_PLACE_TABLES = frozenset({"pub_place", "pub_place_fsq"})
WITHHOLDING_QUARANTINE_KEYS = (
    "pub_place.name",
    "pub_place_fsq.name",
    "gazetteer_landmark.name_en",
    "fdi_projects.description",
)


def relative_file(name: str) -> Path:
    path = Path(name)
    if (
        not name
        or path.is_absolute()
        or ".." in path.parts
        or path.as_posix() != name
        or name == "."
        or any(
            p in {".env", ".private", "vault", "custodian", "gateway"}
            for p in path.parts
        )
    ):
        raise Refusal("application_inventory_invalid")
    return path


def file_inventory(
    folder: Path, *, exclude: frozenset[str] = frozenset()
) -> dict[str, str]:
    result = {}
    for path in sorted(folder.rglob("*")):
        name = path.relative_to(folder).as_posix()
        if path.is_symlink():
            raise Refusal("install_symbolic_link")
        if path.is_file() and name not in exclude:
            result[name] = sha(path)
    return result


def public_kind(
    folder: Path, register: Path | None = None, *, parameter_set: str | None = None
) -> dict[str, Any]:
    if parameter_set is not None:
        raise Refusal("public_only_parameter_selection")
    document = read_json(folder / "manifest.json", "release_missing")
    if document.get("release_kind") != "public_only":
        raise Refusal("protected_release_requires_s11_t09")
    if (folder / "freeze.json").exists():
        raise Refusal("public_only_freeze_forbidden")
    if register is not None and register.exists():
        try:
            for line in register.read_bytes().splitlines():
                row = json.loads(line)
                if not isinstance(row, dict):
                    raise ValueError
                if row.get("release_id") == document.get("release_id"):
                    raise Refusal("public_only_register_forbidden")
        except (OSError, ValueError) as error:
            if isinstance(error, Refusal):
                raise
            raise Refusal("application_register_invalid") from None
    return document


def archive_manifest(
    archive: Path, *, expected_sha256: str | None = None
) -> dict[str, Any]:
    try:
        digest = sha(archive)
        checksum = archive.with_suffix(archive.suffix + ".sha256").read_text().strip()
        if checksum != digest or (
            expected_sha256 is not None and digest != expected_sha256
        ):
            raise Refusal("application_checksum_mismatch")
        with zipfile.ZipFile(archive) as source:
            names = source.namelist()
            if len(names) != len(set(names)):
                raise Refusal("application_inventory_invalid")
            document = json.loads(source.read("application.json"))
            if (
                type(document) is not dict
                or set(document)
                != {"code_version", "files", "features", "python_version"}
                or COMMIT.fullmatch(str(document["code_version"])) is None
                or type(document["files"]) is not dict
                or not document["files"]
                or type(document["features"]) is not list
            ):
                raise Refusal("application_inventory_invalid")
            if set(names) != set(document["files"]) | {"application.json"}:
                raise Refusal("application_inventory_invalid")
            for name, expected in document["files"].items():
                relative_file(name)
                mode = source.getinfo(name).external_attr >> 16
                if (
                    stat.S_ISLNK(mode)
                    or not HASH.fullmatch(str(expected))
                    or hashlib.sha256(source.read(name)).hexdigest() != expected
                ):
                    raise Refusal("application_verification_failed")
            for required in (
                "product/src/eii_product/api/app.py",
                "core/src/eii_core/__init__.py",
                "web/dist/index.html",
                "runtime/dependencies.json",
                "scripts/operations/serve.py",
            ):
                if required not in document["files"]:
                    raise Refusal("application_input_missing")
            return document
    except Refusal:
        raise
    except (OSError, ValueError, KeyError, zipfile.BadZipFile):
        raise Refusal("application_verification_failed") from None


def verify_application(
    folder: Path,
    *,
    code_version: str,
    application_sha256: str,
    archive: Path | None = None,
) -> dict[str, Any]:
    if (
        folder.name != application_sha256
        or not HASH.fullmatch(application_sha256)
        or any(part.is_symlink() for part in (folder, *folder.parents))
    ):
        raise Refusal("mutable_application_refused")
    document = read_json(folder / "application.json", "application_verification_failed")
    archived = archive_manifest(
        folder.parent / (application_sha256 + ".zip") if archive is None else archive,
        expected_sha256=application_sha256,
    )
    if document != archived:
        raise Refusal("application_verification_failed")
    if document.get("code_version") != code_version:
        raise Refusal("application_commit_mismatch")
    expected = document.get("files")
    if (
        not isinstance(expected, dict)
        or file_inventory(folder, exclude=frozenset({"application.json"})) != expected
    ):
        raise Refusal("application_verification_failed")
    return document


def verify_runtime(folder: Path) -> None:
    """Prove the extracted dependency closure imports without site or downloads."""
    try:
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                "-B",
                "-S",
                "scripts/operations/serve.py",
                "--verify-runtime",
            ],
            cwd=folder,
            env={
                key: value
                for key, value in os.environ.items()
                if key in {"PATH", "HOME", "LANG", "LC_ALL"}
            },
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
            timeout=15,  # Wall time includes import scheduling on the verification runner.
        )
    except (OSError, subprocess.TimeoutExpired):
        raise Refusal("offline_install_verification_failed") from None
    if result.returncode != 0:
        raise Refusal("offline_install_verification_failed")


def install_application(
    archive: Path, env: Environment, code_version: str
) -> tuple[Path, str]:
    manifest = archive_manifest(archive)
    if manifest["code_version"] != code_version:
        raise Refusal("application_commit_mismatch")
    digest = sha(archive)
    target = write_target(env, env.applications / digest)
    env.applications.mkdir(parents=True, exist_ok=True)
    saved = env.applications / (digest + ".zip")
    if saved.exists() and sha(saved) != digest:
        raise Refusal("install_byte_mismatch")
    if not saved.exists():
        shutil.copyfile(archive, saved)
        saved.with_suffix(".zip.sha256").write_text(digest)
    if target.exists():
        verify_application(target, code_version=code_version, application_sha256=digest)
        if (target / "application.json").read_bytes() != encoded(manifest):
            raise Refusal("install_byte_mismatch")
        return target, digest
    with tempfile.TemporaryDirectory(
        dir=env.applications, prefix=".install-"
    ) as scratch:
        stage = Path(scratch) / digest
        stage.mkdir()
        with zipfile.ZipFile(archive) as source:
            for name in manifest["files"]:
                path = stage / relative_file(name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(source.read(name))
        (stage / "application.json").write_bytes(encoded(manifest))
        verify_application(
            stage, code_version=code_version, application_sha256=digest, archive=saved
        )
        verify_runtime(stage)
        os.rename(stage, target)
    return target, digest


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise Refusal("withholding_record_invalid")
        result[key] = value
    return result


def _withholding_count(value: object) -> int:
    if type(value) is not int or value < 0:
        raise Refusal("withholding_record_invalid")
    return value


def read_layer_withholding(
    checked: Any, expected_id: str
) -> tuple[dict[str, Any], ...]:
    """Read the verified six-layer record; never default a missing count."""
    document = checked.document
    if expected_id != document.get("release_id"):
        raise Refusal("release_folder_identity_mismatch")
    artefacts = document.get("artefacts", [])
    if not isinstance(artefacts, list):
        raise Refusal("withholding_record_invalid")
    refs = [
        item
        for item in artefacts
        if isinstance(item, dict) and item.get("path") == WITHHOLDING_PATH
    ]
    if not refs:
        raise Refusal("withholding_record_missing")
    if len(refs) != 1:
        raise Refusal("withholding_record_invalid")
    try:
        body = (checked.folder / WITHHOLDING_PATH).read_bytes()
    except OSError:
        raise Refusal("withholding_record_missing") from None
    if hashlib.sha256(body).hexdigest() != refs[0].get("sha256"):
        raise Refusal("withholding_record_invalid")
    try:
        record = json.loads(body, object_pairs_hook=_unique_object)
    except Refusal:
        raise
    except (UnicodeError, ValueError, TypeError):
        raise Refusal("withholding_record_invalid") from None
    if not isinstance(record, dict):
        raise Refusal("withholding_record_invalid")
    if "layers" not in record:
        raise Refusal("withholding_record_missing")
    version = record.get("version")
    if type(version) is not int or version not in {1, 2}:
        raise Refusal("withholding_record_invalid")
    expected_root = {"version", "layers"} | ({"quarantine"} if version == 2 else set())
    if set(record) != expected_root or not isinstance(record["layers"], dict):
        raise Refusal("withholding_record_invalid")
    if version == 2:
        quarantine = record["quarantine"]
        if not isinstance(quarantine, dict) or set(quarantine) != set(
            WITHHOLDING_QUARANTINE_KEYS
        ):
            raise Refusal("withholding_record_invalid")
        quarantine_counts = {
            key: _withholding_count(quarantine[key])
            for key in WITHHOLDING_QUARANTINE_KEYS
        }
        if all(count == 0 for count in quarantine_counts.values()):
            raise Refusal("withholding_record_invalid")
    layers = record["layers"]
    result = []
    for key in WITHHOLDING_LAYERS:
        if key not in layers:
            raise Refusal("withholding_record_missing")
        entry = layers[key]
        if not isinstance(entry, dict):
            raise Refusal("withholding_record_invalid")
        if "withheld_count" not in entry or "by_reason_key" not in entry:
            raise Refusal("withholding_record_missing")
        if set(entry) != {"withheld_count", "by_reason_key"}:
            raise Refusal("withholding_record_invalid")
        reasons = entry["by_reason_key"]
        if not isinstance(reasons, dict) or set(reasons) - WITHHOLDING_REASONS:
            raise Refusal("withholding_record_invalid")
        missing = WITHHOLDING_REASONS - set(reasons)
        if missing:
            raise Refusal("withholding_record_missing")
        result.append(
            dict(
                release_id=expected_id,
                layer_key=key,
                withheld_count=_withholding_count(entry["withheld_count"]),
                by_reason_key={
                    reason: _withholding_count(reasons[reason])
                    for reason in sorted(WITHHOLDING_REASONS)
                },
            )
        )
    if set(layers) != set(WITHHOLDING_LAYERS):
        raise Refusal("withholding_record_invalid")
    return tuple(result)


def withholding_rollback_required(
    records: tuple[dict[str, Any], ...],
    observed: dict[str, int],
    expected_id: str,
) -> bool:
    """True only when a same-release observed length differs from the record."""
    if any(row.get("release_id") != expected_id for row in records):
        raise Refusal("release_folder_identity_mismatch")
    expected = {row["layer_key"]: row["withheld_count"] for row in records}
    return any(observed.get(key) != expected.get(key) for key in WITHHOLDING_LAYERS)


def _stage_primary_text(layer: str, row: Mapping[str, Any]) -> str:
    from eii_core.layer_text import _key_published_text_refusal

    raw = (
        row["project_key"]
        if layer == "fdi_projects"
        else next(
            row[key]
            for key in (
                "place_id",
                "fsq_place_id",
                "feature_key",
                "place_key",
                "project_key",
            )
            if key in row
        )
    )
    text = str(raw)
    emitted = (
        text
        if layer not in {"fdi_projects", "landmarks"}
        or _key_published_text_refusal(text) is None
        else "opaque-identity"
    )
    return str(row.get("name") or row.get("name_en") or row.get("company") or emitted)


def _stage_primary_status(
    layer: str, table: str, row: Mapping[str, Any]
) -> tuple[bool, str | None]:
    from eii_core.layer_text import (
        _key_published_text_refusal,
        _published_text_quarantine,
    )

    value = _stage_primary_text(layer, row)
    field_key = (
        table + ".name"
        if table in WITHHOLDING_PLACE_TABLES
        else "gazetteer_landmark.name_en"
        if layer == "landmarks"
        else None
    )
    try:
        refusal = _key_published_text_refusal(value)
    except ValidationError:
        if field_key is not None and _published_text_quarantine(field_key, value):
            return False, field_key
        raise
    return refusal is None, None


def _stage_expected(
    stored_rows: Mapping[str, Sequence[Mapping[str, Any]]],
) -> tuple[dict[str, int], dict[str, int], int]:
    from eii_core.layer_text import (
        _key_published_text_refusal,
        _published_text_quarantine,
    )
    from eii_product.tools.withdrawn_places import WITHDRAWN_PLACES

    features = {key: 0 for key in WITHHOLDING_LAYERS}
    quarantine = {key: 0 for key in WITHHOLDING_QUARANTINE_KEYS}
    for layer, table in (
        ("commercial_points", "pub_poi_comm"),
        ("public_places", "pub_place"),
        ("public_places", "pub_place_fsq"),
        ("health_centres", "pub_health_centre"),
        ("rail_plan", "pub_rail_plan"),
    ):
        for row in stored_rows.get(table, ()):
            served, quarantined = _stage_primary_status(layer, table, row)
            if quarantined is not None:
                quarantine[quarantined] += 1
            if served:
                features[layer] += 1
    for row in stored_rows.get("gazetteer", ()):
        if row.get("kind") != "landmark":
            continue
        served, quarantined = _stage_primary_status("landmarks", "gazetteer", row)
        if quarantined is not None:
            quarantine[quarantined] += 1
        if served and row["place_key"] not in WITHDRAWN_PLACES:
            features["landmarks"] += 1
    descriptions = 0
    for row in stored_rows.get("fdi_projects", ()):
        served, quarantined = _stage_primary_status("fdi_projects", "fdi_projects", row)
        if quarantined is not None or not served:
            continue
        features["fdi_projects"] += 1
        value = row.get("description")
        if value is None:
            continue
        text = str(value)
        try:
            refusal = _key_published_text_refusal(text)
        except ValidationError:
            if _published_text_quarantine("fdi_projects.description", text):
                quarantine["fdi_projects.description"] += 1
                continue
            raise
        if refusal is None:
            descriptions += 1
    return features, quarantine, descriptions


def withholding_stage_check(
    record: Mapping[str, Any],
    stored_rows: Mapping[str, Sequence[Mapping[str, Any]]],
    served_features: Mapping[str, Sequence[Mapping[str, Any]]],
    expected_fdi_project_keys: Sequence[str],
) -> dict[str, Any]:
    """Compare independent row-derived counts; return only counts and digests."""
    try:
        expected, quarantine, expected_descriptions = _stage_expected(stored_rows)
        recorded_quarantine = {key: 0 for key in WITHHOLDING_QUARANTINE_KEYS}
        if record.get("version") == 2:
            supplied = record["quarantine"]
            recorded_quarantine = {
                key: _withholding_count(supplied[key])
                for key in WITHHOLDING_QUARANTINE_KEYS
            }
        identifiers = {
            key: [feature["feature_id"] for feature in served_features.get(key, ())]
            for key in WITHHOLDING_LAYERS
        }
        fdi_identifiers = identifiers["fdi_projects"]
        description_identifiers = []
        for feature in served_features.get("fdi_projects", ()):
            segments = feature.get("field_segments", {})
            words = feature.get("words", {})
            if not isinstance(segments, dict) or not isinstance(words, dict):
                raise TypeError
            if "description" in segments or "description" in words:
                description_identifiers.append(feature["feature_id"])
        counts_differ = any(
            len(identifiers[key]) != expected[key] for key in WITHHOLDING_LAYERS
        )
        keys_differ = (
            len(expected_fdi_project_keys) != len(set(expected_fdi_project_keys))
            or len(expected_fdi_project_keys) != expected["fdi_projects"]
            or len(fdi_identifiers) != len(set(fdi_identifiers))
            or set(fdi_identifiers) != set(expected_fdi_project_keys)
        )
        types_differ = any(
            type(identifier) is not str
            for key in WITHHOLDING_LAYERS
            for identifier in identifiers[key]
        )
        if (
            quarantine != recorded_quarantine
            or counts_differ
            or keys_differ
            or types_differ
            or len(description_identifiers) != expected_descriptions
        ):
            raise Refusal("withholding_record_invalid")
        return {
            "layers": {
                key: {
                    "expected": expected[key],
                    "actual": len(identifiers[key]),
                    "sha256": hashlib.sha256(
                        encoded(sorted(identifiers[key]))
                    ).hexdigest(),
                }
                for key in WITHHOLDING_LAYERS
            },
            "fdi_descriptions": {
                "expected": expected_descriptions,
                "actual": len(description_identifiers),
                "sha256": hashlib.sha256(
                    encoded(sorted(description_identifiers))
                ).hexdigest(),
            },
        }
    except Refusal:
        raise
    except (KeyError, TypeError, StopIteration, ValidationError):
        raise Refusal("withholding_record_invalid") from None


def _withholding_required(document: dict[str, object]) -> bool:
    artefacts = document.get("artefacts", [])
    listed = isinstance(artefacts, list) and any(
        isinstance(item, dict) and item.get("path") == WITHHOLDING_PATH
        for item in artefacts
    )
    if not listed:
        return False
    entries = document.get("tables", [])
    if not isinstance(entries, list):
        return False
    names = {item.get("name") for item in entries if isinstance(item, dict)}
    return WITHHOLDING_PRIMARY_TABLES <= names and bool(
        WITHHOLDING_PLACE_TABLES & names
    )


def install_release(source: Path, env: Environment, application: Path) -> None:
    from eii_product.store.release_check import check_release

    public_kind(source, application / "infra/export_register.jsonl")
    checked = check_release(source)
    from eii_product.store.startup import verify_artefacts

    verify_artefacts(checked)
    identity = str(checked.document["release_id"])
    if source.name != identity or env.release.name != identity:
        raise Refusal("release_folder_identity_mismatch")
    if _withholding_required(checked.document):
        read_layer_withholding(checked, identity)
    expected = file_inventory(source, exclude=LOAD_OUTPUTS)
    write_target(env, env.release)
    env.release.parent.mkdir(parents=True, exist_ok=True)
    if env.release.exists():
        if file_inventory(env.release, exclude=LOAD_OUTPUTS) != expected:
            raise Refusal("install_byte_mismatch")
        public_kind(env.release, application / "infra/export_register.jsonl")
        return
    with tempfile.TemporaryDirectory(
        dir=env.release.parent, prefix=".install-"
    ) as scratch:
        stage = Path(scratch) / identity
        stage.mkdir()
        for name in expected:
            path = stage / name
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source / name, path)
        if file_inventory(stage) != expected:
            raise Refusal("install_byte_mismatch")
        check_release(stage)
        os.rename(stage, env.release)
