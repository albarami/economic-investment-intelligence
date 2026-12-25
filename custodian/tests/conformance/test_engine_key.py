"""One engine key: main's `postgis_target` (document 03 section 8, DAT-80).

Two guards refuse another key, each with its own reason: the manifest schema
(`DAT-70 MANIFEST_INVALID`, and `MANIFEST_FIELD` for a missing key) and the
manifest bind (`DAT-80 ENGINE_VERSIONS`). Each case asserts both.
"""

import json
from pathlib import Path

import pytest
from builders import write_release
from release_builders import restate_manifest

from eii_custodian.conformance.release import check_release
from eii_custodian.conformance.schema_check import document_errors, load_json_schema

ENGINE = ("DAT-80", "ENGINE_VERSIONS")
INVALID = ("DAT-70", "MANIFEST_INVALID")
FIELD = ("DAT-70", "MANIFEST_FIELD")
MAIN = {"duckdb": "2.0.0", "postgis_target": "3", "python": "3.11"}
OLD = {"duckdb": "2.0.0", "postgis": "3", "python": "3.11"}
BOTH = {"duckdb": "2.0.0", "postgis": "3", "postgis_target": "3", "python": "3.11"}
NEITHER = {"duckdb": "2.0.0", "python": "3.11"}


def _pairs(release: Path) -> set[tuple[str, str]]:
    return {(entry.rule_id, entry.reason) for entry in check_release(release).entries}


def _schema_errors(document: dict[str, object]) -> tuple[str, ...]:
    return document_errors(load_json_schema("release.v1", "manifest"), document)


@pytest.mark.parametrize("kind", ["public_only", "protected"])
def test_a_release_with_the_engine_key_of_main_passes(
    tmp_path: Path, kind: str
) -> None:
    from eii_core.manifest import engine_versions_reason

    release = write_release(tmp_path / kind, kind, {}, complete=True)
    document = restate_manifest(release, engine_versions=dict(MAIN))
    assert _pairs(release) == set()
    assert _schema_errors(document) == ()
    assert engine_versions_reason(MAIN) is None


@pytest.mark.parametrize(
    ("engines", "schema", "reasons", "main"),
    [
        (
            OLD,
            ("additional:postgis", "required:postgis_target"),
            {ENGINE, INVALID, FIELD},
            "unknown_manifest_key",
        ),
        (BOTH, ("additional:postgis",), {ENGINE, INVALID}, "unknown_manifest_key"),
        (
            NEITHER,
            ("required:postgis_target",),
            {ENGINE, INVALID, FIELD},
            "manifest_type_invalid",
        ),
    ],
    ids=["old key", "both keys", "neither key"],
)
def test_a_release_without_exactly_the_engine_key_of_main_is_refused(
    tmp_path: Path,
    engines: dict[str, str],
    schema: tuple[str, ...],
    reasons: set[tuple[str, str]],
    main: str,
) -> None:
    """One change, the engine keys; main's own rule refuses the same object."""
    from eii_core.manifest import engine_versions_reason

    release = write_release(tmp_path / "release", "public_only", {}, complete=True)
    document = restate_manifest(release, engine_versions=dict(engines))
    assert _pairs(release) == reasons
    assert _schema_errors(document) == schema
    assert engine_versions_reason(engines) == main


def test_the_suite_the_schema_and_the_specimens_name_the_engine_keys_of_main(
    tmp_path: Path,
) -> None:
    from eii_core.manifest import ENGINE_VERSION_KEYS
    from eii_custodian.conformance.release_bind import _ENGINE_KEYS

    assert frozenset(ENGINE_VERSION_KEYS) == _ENGINE_KEYS
    schema = load_json_schema("release.v1", "manifest")["properties"]["engine_versions"]
    assert schema["required"] == list(ENGINE_VERSION_KEYS)
    assert tuple(schema["properties"]) == ENGINE_VERSION_KEYS
    assert schema["additionalProperties"] is False
    for kind in ("public_only", "protected"):
        release = write_release(tmp_path / kind, kind, {}, complete=True)
        manifest = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
        assert tuple(manifest["engine_versions"]) == ENGINE_VERSION_KEYS, kind
