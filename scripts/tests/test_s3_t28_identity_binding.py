"""The health check binds a checked release to the startup identity and the mounted store."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import cast
from unittest.mock import patch

from public_release_fixture import build_fixture

from eii_core.manifest import canonical_json, release_hash
from eii_product.store.receipt import ReceiptRefusal, write_receipt
from eii_product.store.release_check import (
    CheckedRelease,
    check_release,
    manifest_rows,
)
from eii_product.store.startup import (
    Snapshot,
    StartupRefusal,
    require_manifest_identity,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
from operations.common import Refusal

_Selector = Callable[[CheckedRelease], Snapshot]
_CODE_VERSION_B = "invented-code-b"


class IdentityBinding(unittest.TestCase):
    folder_a: Path
    identity_a: str
    folder_b: Path
    identity_b: str
    _built: tempfile.TemporaryDirectory[str]

    @classmethod
    def setUpClass(cls) -> None:
        cls._built = tempfile.TemporaryDirectory()
        root = Path(cls._built.name)
        cls.folder_a = root / "release-a"
        cls.folder_b = root / "release-b"
        if _drivers_denied():
            cls.identity_a = "aa" * 32
            cls.identity_b = "bb" * 32
            _write_manifest_only(cls.folder_a, cls.identity_a, "invented-code-a")
            _write_manifest_only(cls.folder_b, cls.identity_b, _CODE_VERSION_B)
        else:
            cls.identity_a = build_fixture(cls.folder_a)
            shutil.copytree(cls.folder_a, cls.folder_b)
            cls.identity_b = _retarget_code_version(cls.folder_b, _CODE_VERSION_B)
        _complete_receipt(cls.folder_a, cls.identity_a)
        _complete_receipt(cls.folder_b, cls.identity_b)
        if cls.identity_a == cls.identity_b:
            raise AssertionError("invented releases are not distinct")

    @classmethod
    def tearDownClass(cls) -> None:
        cls._built.cleanup()

    def test_receipt_a_mounted_a_checked_b_refuses_before_snapshot(self) -> None:
        """Receipt A and store A, with the folder checked as B, refuse before a snapshot."""
        folder = self._copy(self.folder_b, "checked-b")
        shutil.copyfile(
            self.folder_a / "load_receipt.json", folder / "load_receipt.json"
        )
        caught, selected = _observe(folder, self.identity_a, self.identity_a)
        assert type(caught) is Refusal
        assert caught.reason == "startup_identity_mismatch"
        assert selected == []

    def test_matching_identity_passes(self) -> None:
        """Receipt A, store A and checked A pass, and the snapshot is selected."""
        folder = self._copy(self.folder_a, "checked-a")
        caught, selected = _observe(folder, self.identity_a, self.identity_a)
        assert caught is None
        assert selected == [self.identity_a]

    def test_missing_receipt_refuses_receipt_missing(self) -> None:
        """A missing receipt keeps the existing receipt reason."""
        folder = self._copy(self.folder_a, "missing-receipt")
        (folder / "load_receipt.json").unlink()
        caught, _selected = _observe(folder, self.identity_a, self.identity_a)
        assert type(caught) is ReceiptRefusal
        assert caught.reason == "receipt_missing"

    def test_receipt_of_another_identity_refuses_release_mismatch(self) -> None:
        """A receipt of another identity keeps the existing receipt reason."""
        folder = self._copy(self.folder_a, "other-receipt")
        shutil.copyfile(
            self.folder_b / "load_receipt.json", folder / "load_receipt.json"
        )
        caught, _selected = _observe(folder, self.identity_a, self.identity_a)
        assert type(caught) is ReceiptRefusal
        assert caught.reason == "receipt_release_mismatch"

    def test_mounted_release_differs_from_startup_identity(self) -> None:
        """A mounted release id other than the startup identity is refused."""
        folder = self._copy(self.folder_a, "mounted-b")
        caught, selected = _observe(folder, self.identity_a, self.identity_b)
        assert type(caught) is Refusal
        assert caught.reason == "startup_identity_mismatch"
        assert selected == []

    def _copy(self, source: Path, name: str) -> Path:
        destination = Path(tempfile.mkdtemp()) / name
        shutil.copytree(source, destination)

        def remove(path: Path = destination) -> None:
            shutil.rmtree(path.parent)

        self.addCleanup(remove)
        return destination


def _observe(
    folder: Path, identity: str, mounted_release_id: str
) -> tuple[BaseException | None, list[str]]:
    selected: list[str] = []

    def select_snapshot(checked: CheckedRelease) -> Snapshot:
        selected.append(str(checked.document["release_id"]))
        return Snapshot(
            {"release_manifest": manifest_rows(checked.document)},
            frozenset({"release_manifest"}),
        )

    caught: BaseException | None = None
    try:
        _invoke(folder, identity, mounted_release_id, select_snapshot)
    except (Refusal, ReceiptRefusal) as refusal:
        caught = refusal
    return caught, selected


def _invoke(
    folder: Path,
    identity: str,
    mounted_release_id: str,
    select_snapshot: _Selector,
) -> None:
    from operations import serve

    checker = getattr(serve, "verify_mounted_release", None)
    if checker is None:
        _base_health_check(folder, identity, select_snapshot)
        return
    if _drivers_denied():
        with patch("eii_product.store.release_check.check_release", _unchecked_release):
            cast(_SelectorRunner, checker)(
                folder, identity, mounted_release_id, select_snapshot
            )
        return
    cast(_SelectorRunner, checker)(
        folder, identity, mounted_release_id, select_snapshot
    )


class _SelectorRunner:
    def __call__(
        self,
        folder: Path,
        identity: str,
        mounted_release_id: str,
        select_snapshot: _Selector,
    ) -> None:
        """Structural type of the health check. The class is not constructed."""


def _base_health_check(folder: Path, identity: str, select_snapshot: _Selector) -> None:
    """Base composition: check the folder and select its snapshot, with no identity bind."""
    from eii_product.store.receipt import read_receipt

    read_receipt(folder, identity)
    checked = check_release(folder)
    expected = manifest_rows(checked.document)
    snapshot = select_snapshot(checked)
    try:
        require_manifest_identity(snapshot, expected)
    except StartupRefusal as refusal:
        raise Refusal(refusal.reason) from None


def _drivers_denied() -> bool:
    """The driver-free discovery installs this finder and forbids both store drivers."""
    return any(getattr(finder, "s3_t28_tripwire", False) for finder in sys.meta_path)


def _unchecked_release(folder: Path) -> CheckedRelease:
    """Read the written manifest when the store drivers are refused."""
    document = json.loads((folder / "manifest.json").read_text(encoding="utf-8"))
    if type(document) is not dict:
        raise AssertionError("invented manifest")
    return CheckedRelease(folder, document, {})


def _write_manifest_only(folder: Path, release_id: str, code_version: str) -> None:
    """One manifest and no parquet, used only while the store drivers are refused."""
    folder.mkdir(parents=True)
    document = {
        "artefacts": [],
        "build_id": "build-invented",
        "built_at": "2026-01-02T00:00:00Z",
        "code_version": code_version,
        "engine_versions": {
            "duckdb": "2.0.0",
            "postgis_target": "3.6",
            "python": "3.14",
        },
        "release_contract_version": "release.v1",
        "release_id": release_id,
        "release_kind": "public_only",
        "rules_version_id": "invented-rules",
        "sources": [],
        "tables": [
            {
                "file": "tables/invented.parquet",
                "grain": "invented",
                "name": "invented_table",
                "provenance_class": "public",
                "row_count": 1,
                "schema_sha256": "ab" * 32,
                "sha256": "cd" * 32,
            }
        ],
    }
    (folder / "manifest.json").write_bytes(canonical_json(document).encode("utf-8"))


def write_health_release(folder: Path) -> str:
    """Write one invented public release and the local files a healthy response needs."""
    import hashlib

    from eii_core.manifest import ColumnSpec, canonical_json, release_hash
    from eii_core.source_chain import SOURCE_KEYS
    from eii_custodian.release.public_only import TableWrite, write_public_only

    source = {
        "licence": "INVENTED-licence",
        "licence_basis": "INVENTED-basis",
        "publisher": "INVENTED-publisher",
        "retrieved_on": "2026-01-02",
        "sha256": "ab" * 32,
        "source_id": "src-invented",
        "title": "INVENTED-dataset",
        "url": "https://invented.invalid/page",
    }
    census = TableWrite(
        "pub_census_national",
        (
            ColumnSpec("period", "string", False),
            ColumnSpec("indicator", "string", False),
            ColumnSpec("value", "decimal(18,4)", False),
            ColumnSpec("unit", "string", False),
            ColumnSpec("source_id", "string", False),
        ),
        (
            {
                "indicator": "INVENTED-indicator",
                "period": "2020",
                "source_id": "src-invented",
                "unit": "persons",
                "value": Decimal("1.2500"),
            },
        ),
    )
    registry_row = dict(source)
    registry_row["terms_words"] = "INVENTED terms of this receipt"
    registry_row["terms_read_on"] = "2026-04-05"
    registry_columns = [ColumnSpec(key, "string", False) for key in SOURCE_KEYS]
    registry_columns.append(ColumnSpec("terms_words", "string", True))
    registry_columns.append(ColumnSpec("terms_read_on", "string", True))
    registry = TableWrite(
        "source_registry",
        tuple(registry_columns),
        (registry_row,),
    )
    lineage = TableWrite(
        "fact_lineage",
        (
            ColumnSpec("lineage_id", "string", False),
            ColumnSpec("source_id", "string", False),
            ColumnSpec("table_name", "string", False),
            ColumnSpec("transform", "string", False),
        ),
        (
            {
                "lineage_id": "lin_pub_census_national",
                "source_id": "src-invented",
                "table_name": "pub_census_national",
                "transform": "invented.module.hold@v1",
            },
        ),
    )
    write_public_only(
        folder,
        {
            "build_id": "build-invented",
            "built_at": "2026-01-02T00:00:00Z",
            "code_version": "invented-code",
            "engine_versions": {
                "duckdb": "2.0.0",
                "postgis_target": "3.6",
                "python": "3.14",
            },
            "release_contract_version": "release.v1",
            "release_kind": "public_only",
            "rules_version_id": "invented-rules",
        },
        (source,),
        (census, registry, lineage),
    )
    tile = folder / "tiles" / "basemap.pmtiles"
    tile.parent.mkdir()
    tile.write_bytes(b"INVENTED-tile")
    (folder / "fonts").mkdir()
    manifest_path = folder / "manifest.json"
    document = json.loads(manifest_path.read_text(encoding="utf-8"))
    if type(document) is not dict or type(document.get("artefacts")) is not list:
        raise AssertionError("invented manifest")
    document["artefacts"].append(
        {
            "path": "tiles/basemap.pmtiles",
            "sha256": hashlib.sha256(b"INVENTED-tile").hexdigest(),
        }
    )
    document["release_id"] = release_hash(document)
    manifest_path.write_bytes(canonical_json(document).encode("utf-8"))
    identity = document["release_id"]
    if type(identity) is not str:
        raise AssertionError("invented release id")
    return identity


def _complete_receipt(folder: Path, release_id: str) -> None:
    write_receipt(folder, release_id, {}, {}, {})


def _retarget_code_version(folder: Path, code_version: str) -> str:
    path = folder / "manifest.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    if type(document) is not dict:
        raise AssertionError("invented manifest")
    document["code_version"] = code_version
    document["release_id"] = release_hash(document)
    path.write_bytes(canonical_json(document).encode("utf-8"))
    identity = document["release_id"]
    if type(identity) is not str:
        raise AssertionError("invented release id")
    checked = check_release(folder)
    if checked.document["release_id"] != identity:
        raise AssertionError("retarget did not check")
    return identity
