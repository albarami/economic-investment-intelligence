"""Check the expected commit independently of archive and installed file integrity."""

from __future__ import annotations

from unittest.mock import patch

import test_s3_t28_install as install_fixture
from s3_t28_support import COMMIT, WorkspaceCase

from operations.common import Refusal, sha
from operations.install import install_application, verify_application

OTHER = "dc" * 20


class ArchiveVersion(WorkspaceCase):
    def setUp(self) -> None:
        super().setUp()
        self.archive = install_fixture.archive_fixture(self.root)
        fixture = install_fixture.Install()
        fixture.root = self.root
        self.env = fixture.env("staging")
        self.enterContext(patch("operations.install.verify_runtime"))

    def test_install_refuses_other_commit_before_copying(self) -> None:
        digest = sha(self.archive)
        with self.assertRaises(Refusal) as refused:
            install_application(self.archive, self.env, OTHER)
        self.assertEqual(refused.exception.reason, "application_commit_mismatch")
        target = self.env.applications / digest
        self.assertFalse(target.exists())
        # A later refusal during staged verification would leave the saved archive.
        self.assertFalse(target.with_suffix(".zip").exists())

    def test_verify_refuses_other_commit_on_intact_install(self) -> None:
        folder, digest = install_application(self.archive, self.env, COMMIT)
        with self.assertRaises(Refusal) as refused:
            verify_application(folder, code_version=OTHER, application_sha256=digest)
        self.assertEqual(refused.exception.reason, "application_commit_mismatch")

    def test_matching_commit_installs_and_verifies(self) -> None:
        folder, digest = install_application(self.archive, self.env, COMMIT)
        self.assertEqual(digest, sha(self.archive))
        manifest = verify_application(
            folder, code_version=COMMIT, application_sha256=digest
        )
        self.assertEqual(manifest["code_version"], COMMIT)
