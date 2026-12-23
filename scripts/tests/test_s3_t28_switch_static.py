"""Static switch proof: install_release withholding order and archive-tool pins."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import s3_t28_support as support
from test_s3_t28_withholding import IDENTITY, PATH, _drivers_denied

from eii_core.manifest import canonical_json, release_hash
from eii_product.store.startup import StartupRefusal
from operations.common import Refusal
from operations.config import Environment
from operations.install import install_release, read_layer_withholding

INVENTED_SHA256 = "a1" * 32
DEPLOY_SHA256 = "72dc9dc67f2991ce0bcaf5fd39c12ab8faad0af999b2b5abf59e61221c52e382"
PACKAGE_SHA256 = "b25b4df319b596972ebe97404cf1a0cb43fb94316508dfc175bc9a63f88c0938"


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class SwitchStatic(unittest.TestCase):
    def setUp(self) -> None:
        self.scratch = tempfile.TemporaryDirectory(
            dir=support.ROOT / ".overnight" / "tmp"
        )
        self.addCleanup(self.scratch.cleanup)

    def _legacy_source(self) -> tuple[Path, str]:
        """Build the unlisted legacy release of the withholding install route."""
        if _drivers_denied():
            from test_s3_t28_identity_binding import (
                _unchecked_release,
                _write_manifest_only,
            )

            release_id = IDENTITY
            source = Path(self.scratch.name) / "exports" / release_id
            _write_manifest_only(source, release_id, "cd" * 20)
            self.enterContext(
                patch(
                    "eii_product.store.release_check.check_release",
                    _unchecked_release,
                )
            )
            return source, release_id

        import public_release_fixture as fixture

        from eii_custodian.release.public_only import write_public_only

        held = Path(self.scratch.name) / "INVENTED-held"
        release_id = write_public_only(
            held,
            dict(fixture._scalars(), code_version="cd" * 20),
            fixture._cards_sources(),
            fixture._cards_tables(),
        )
        source = Path(self.scratch.name) / release_id
        held.rename(source)
        return source, release_id

    def _environment(self, release_id: str) -> tuple[Environment, Path]:
        env = Environment(
            "staging",
            Path(self.scratch.name) / "staging" / "releases" / release_id,
            Path(self.scratch.name) / "staging" / "state",
            8089,
            ("127.0.0.1", 5432, "INVENTED_staging"),
        )
        application = Path(self.scratch.name) / "INVENTED-application"
        return env, application

    def _list_missing_withholding(
        self, source: Path, release_id: str
    ) -> tuple[Path, str]:
        """List the withholding path with an invented digest and write no file."""
        manifest_path = source / "manifest.json"
        document = json.loads(manifest_path.read_text(encoding="utf-8"))
        if type(document) is not dict:
            raise AssertionError("invented manifest")
        artefacts = document.get("artefacts", [])
        if type(artefacts) is not list:
            raise AssertionError("invented artefacts")
        listed = list(artefacts)
        listed.append({"path": PATH, "sha256": INVENTED_SHA256})
        document["artefacts"] = listed
        if not _drivers_denied():
            document["release_id"] = release_hash(document)
            identity = document["release_id"]
            if type(identity) is not str:
                raise AssertionError("invented release id")
            release_id = identity
        manifest_path.write_bytes(canonical_json(document).encode("utf-8"))
        if source.name != release_id:
            renamed = source.with_name(release_id)
            source.rename(renamed)
            source = renamed
        self.assertFalse((source / PATH).exists())
        return source, release_id

    def test_listed_missing_withholding_refuses_before_read(self) -> None:
        source, release_id = self._legacy_source()
        source, release_id = self._list_missing_withholding(source, release_id)
        env, application = self._environment(release_id)
        with patch(
            "operations.install.read_layer_withholding",
            wraps=read_layer_withholding,
        ) as spy:
            raised: StartupRefusal | Refusal | None = None
            try:
                install_release(source, env, application)
            except (StartupRefusal, Refusal) as error:
                raised = error
            self.assertIsNotNone(raised)
            assert raised is not None
            self.assertIs(type(raised), StartupRefusal)
            assert isinstance(raised, StartupRefusal)
            self.assertEqual(raised.reason, "startup_artefact_mismatch")
            self.assertEqual(spy.call_count, 0)
        self.assertFalse(env.release.exists())

    def test_unlisted_legacy_install_skips_withholding_read(self) -> None:
        source, release_id = self._legacy_source()
        self.assertFalse((source / PATH).exists())
        env, application = self._environment(release_id)
        with patch(
            "operations.install.read_layer_withholding",
            wraps=read_layer_withholding,
        ) as spy:
            try:
                install_release(source, env, application)
            finally:
                self.assertEqual(spy.call_count, 0)
        self.assertTrue(env.release.exists())
        self.assertFalse((env.release / PATH).exists())

    def test_archive_tools_match_pinned_digests(self) -> None:
        deploy = support.ROOT / "scripts" / "operations" / "deploy.py"
        package = support.ROOT / "scripts" / "operations" / "package.py"
        self.assertEqual(_file_sha256(deploy), DEPLOY_SHA256)
        self.assertEqual(_file_sha256(package), PACKAGE_SHA256)


if __name__ == "__main__":
    unittest.main()
