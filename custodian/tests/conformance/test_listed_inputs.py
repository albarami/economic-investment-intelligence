"""The closed list `listed_inputs` of a manifest (document 03 section 8).

A manifest may name a file that the release build read outside the release
folder, by name and hash only. The only name is `fc_register`. The schema
refuses a wrong entry (`DAT-70 MANIFEST_INVALID`); the manifest bind refuses
an empty list and a repeated name (`DAT-80 LISTED_INPUTS`), which the schema
subset cannot state. Each refused case changes one thing, and main's own rule
refuses the same value.
"""

import json
from pathlib import Path

import pytest
from builders import write_release
from release_builders import restate_manifest

from eii_custodian.conformance.release import check_release
from eii_custodian.conformance.schema_check import document_errors, load_json_schema

LISTED = ("DAT-80", "LISTED_INPUTS")
INVALID = ("DAT-70", "MANIFEST_INVALID")
FIELD = ("DAT-70", "MANIFEST_FIELD")
IDENTITY = ("DAT-80", "RELEASE_ID_MISMATCH")
ENTRY = {"name": "fc_register", "sha256": "ab" * 32}
OTHER_HASH = {"name": "fc_register", "sha256": "cd" * 32}


def _pairs(release: Path) -> set[tuple[str, str]]:
    return {(entry.rule_id, entry.reason) for entry in check_release(release).entries}


def _schema_errors(document: dict[str, object]) -> tuple[str, ...]:
    return document_errors(load_json_schema("release.v1", "manifest"), document)


@pytest.mark.parametrize("kind", ["public_only", "protected"])
def test_a_release_that_lists_the_register_file_by_hash_passes(
    tmp_path: Path, kind: str
) -> None:
    from eii_core.manifest import listed_inputs_reason

    release = write_release(tmp_path / kind, kind, {}, complete=True)
    document = restate_manifest(release, listed_inputs=[dict(ENTRY)])
    assert _pairs(release) == set()
    assert _schema_errors(document) == ()
    assert listed_inputs_reason([dict(ENTRY)]) is None


def test_a_release_that_lists_nothing_has_no_such_field(tmp_path: Path) -> None:
    release = write_release(tmp_path / "release", "public_only", {}, complete=True)
    document = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    assert "listed_inputs" not in document
    assert _pairs(release) == set()


@pytest.mark.parametrize(
    ("listed", "schema", "reasons", "main"),
    [
        ([], (), {LISTED}, "manifest_type_invalid"),
        ([ENTRY, OTHER_HASH], (), {LISTED}, "duplicate_key"),
        (
            [{**ENTRY, "name": "biz_register"}],
            ("enum:name",),
            {INVALID},
            "unknown_manifest_key",
        ),
        (
            [{**ENTRY, "path": "alpha"}],
            ("additional:path",),
            {INVALID},
            "unknown_manifest_key",
        ),
        (
            [{"Name": "fc_register", "sha256": "ab" * 32}],
            ("additional:Name", "required:name"),
            {INVALID, FIELD},
            "manifest_key_case",
        ),
        (
            [{**ENTRY, "sha256": "AB" * 32}],
            ("pattern:sha256",),
            {INVALID},
            "manifest_type_invalid",
        ),
        (
            [{**ENTRY, "sha256": "ab" * 31}],
            ("pattern:sha256",),
            {INVALID},
            "manifest_type_invalid",
        ),
        (dict(ENTRY), ("type:listed_inputs",), {INVALID}, "manifest_type_invalid"),
        (["fc_register"], ("type:item",), {INVALID}, "manifest_type_invalid"),
    ],
    ids=[
        "an empty list",
        "a repeated name",
        "an unknown name",
        "an extra key",
        "a wrongly cased key",
        "an upper-case hash",
        "a short hash",
        "no list",
        "an entry that is no object",
    ],
)
def test_a_wrong_list_of_listed_inputs_is_refused(
    tmp_path: Path,
    listed: object,
    schema: tuple[str, ...],
    reasons: set[tuple[str, str]],
    main: str,
) -> None:
    """One change, the list; main's own rule refuses the same value."""
    from eii_core.manifest import listed_inputs_reason

    release = write_release(tmp_path / "release", "public_only", {}, complete=True)
    document = restate_manifest(release, listed_inputs=listed)
    assert _pairs(release) == reasons
    assert _schema_errors(document) == schema
    assert listed_inputs_reason(listed) == main


def test_the_listed_hash_takes_part_in_the_release_identity(tmp_path: Path) -> None:
    release = write_release(tmp_path / "release", "public_only", {}, complete=True)
    document = restate_manifest(release, listed_inputs=[dict(ENTRY)])
    document["listed_inputs"] = [dict(OTHER_HASH)]
    (release / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    assert _pairs(release) == {IDENTITY}


def test_the_schema_names_the_listed_inputs_of_main() -> None:
    from eii_core.manifest import LISTED_INPUT_NAMES

    schema = load_json_schema("release.v1", "manifest")
    assert "listed_inputs" not in schema["required"]
    assert "listed_inputs" in schema["properties"]
    items = schema["properties"]["listed_inputs"]["items"]
    assert items["additionalProperties"] is False
    assert items["required"] == ["name", "sha256"]
    assert tuple(items["properties"]) == ("name", "sha256")
    assert frozenset(items["properties"]["name"]["enum"]) == LISTED_INPUT_NAMES
    assert items["properties"]["sha256"]["pattern"] == "^[0-9a-f]{64}$"
