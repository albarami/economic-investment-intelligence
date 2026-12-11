"""Manifest checks on plain values. No release table is written here."""

from __future__ import annotations

from pathlib import Path

import pytest

from eii_core.manifest import FORBIDDEN_PUBLIC_ONLY, release_hash
from eii_product.store.release_check import (
    ReleaseRefusal,
    check_release,
    refuse_document,
    require_count,
    require_hash,
)


def test_release_missing() -> None:
    with pytest.raises(ReleaseRefusal) as caught:
        check_release(Path("invented-missing-release"))
    assert caught.value.reason == "release_missing"
    assert caught.value.exit_code == 4


def test_release_kind_unsupported() -> None:
    document = _document()
    document["release_kind"] = "protected_window"
    with pytest.raises(ReleaseRefusal) as caught:
        refuse_document(document)
    assert caught.value.reason == "release_kind_unsupported"
    assert caught.value.exit_code == 1


def test_forbidden_manifest_field() -> None:
    assert len(FORBIDDEN_PUBLIC_ONLY) == 8
    for field in sorted(FORBIDDEN_PUBLIC_ONLY):
        document = _document()
        document[field] = "invented"
        with pytest.raises(ReleaseRefusal) as caught:
            refuse_document(document)
        assert caught.value.reason == "forbidden_manifest_field"
        assert caught.value.exit_code == 4


def test_empty_table_list() -> None:
    document = _document()
    document["tables"] = []
    with pytest.raises(ReleaseRefusal) as caught:
        refuse_document(document)
    assert caught.value.reason == "empty_table_list"
    assert caught.value.exit_code == 4


def test_unknown_table() -> None:
    for name in ("release_manifest", "not_a_table"):
        document = _document()
        document["tables"] = [{"name": name, "provenance_class": "public"}]
        with pytest.raises(ReleaseRefusal) as caught:
            refuse_document(document)
        assert caught.value.reason == "unknown_table"
        assert caught.value.exit_code == 4


def test_forbidden_table_class() -> None:
    document = _document()
    document["tables"] = [{"name": "resident_pay", "provenance_class": "protected"}]
    with pytest.raises(ReleaseRefusal) as caught:
        refuse_document(document)
    assert caught.value.reason == "forbidden_table_class"
    assert caught.value.exit_code == 4


def test_table_class_invalid() -> None:
    document = _document()
    document["tables"][0]["provenance_class"] = "Public (split)"
    with pytest.raises(ReleaseRefusal) as caught:
        refuse_document(document)
    assert caught.value.reason == "table_class_invalid"
    assert caught.value.exit_code == 4


def test_receipt_listed_as_artefact() -> None:
    document = _document()
    document["artefacts"] = [{"path": "load_receipt.json", "sha256": "ab" * 32}]
    with pytest.raises(ReleaseRefusal) as caught:
        refuse_document(document)
    assert caught.value.reason == "receipt_listed_as_artefact"
    assert caught.value.exit_code == 4


def test_release_incomplete(tmp_path: Path) -> None:
    document = _document()
    document["release_id"] = release_hash(document)
    (tmp_path / "manifest.json").write_text(_json(document), encoding="utf-8")
    (tmp_path / "tables").mkdir()
    with pytest.raises(ReleaseRefusal) as caught:
        check_release(tmp_path)
    assert caught.value.reason == "release_incomplete"
    assert caught.value.exit_code == 4


def test_unlisted_table(tmp_path: Path) -> None:
    """An extra parquet name is refused. The file is not a release table."""
    document = _document()
    document["release_id"] = release_hash(document)
    (tmp_path / "manifest.json").write_text(_json(document), encoding="utf-8")
    (tmp_path / "tables").mkdir()
    (tmp_path / "tables" / "extra_table.parquet").write_bytes(b"invented")
    with pytest.raises(ReleaseRefusal) as caught:
        check_release(tmp_path)
    assert caught.value.reason == "unlisted_table"
    assert caught.value.detail == "extra_table"
    assert caught.value.exit_code == 4


def test_count_one_higher_and_one_lower() -> None:
    with pytest.raises(ReleaseRefusal) as higher:
        require_count(2, 1)
    with pytest.raises(ReleaseRefusal) as lower:
        require_count(1, 2)
    assert higher.value.reason == "digest_mismatch"
    assert lower.value.reason == "digest_mismatch"
    require_count(2, 2)


def test_each_hash_refuses_one_changed_character() -> None:
    recorded = "ab" * 32
    for label in ("release", "file", "schema"):
        flipped = "b" + recorded[1:]
        with pytest.raises(ReleaseRefusal) as caught:
            require_hash(flipped, recorded)
        assert caught.value.reason == "digest_mismatch", label
        assert caught.value.exit_code == 4
    require_hash(recorded, recorded)


def _document() -> dict:
    return {
        "artefacts": [],
        "build_id": "build-invented",
        "built_at": "2026-01-02T00:00:00Z",
        "code_version": "invented-code",
        "engine_versions": {
            "duckdb": "2.0.0",
            "postgis_target": "3.6",
            "python": "3.14",
        },
        "release_contract_version": "release.v1",
        "release_id": "ab" * 32,
        "release_kind": "public_only",
        "rules_version_id": "invented-rules",
        "sources": [],
        "tables": [
            {
                "file": "tables/pub_census_national.parquet",
                "grain": "invented",
                "name": "pub_census_national",
                "provenance_class": "public",
                "row_count": 1,
                "schema_sha256": "cd" * 32,
                "sha256": "ab" * 32,
            }
        ],
    }


def _json(document: dict) -> str:
    import json

    return json.dumps(document)
