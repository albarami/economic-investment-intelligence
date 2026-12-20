"""Record-or-stop reading of the six expected layer withholding counts."""

from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import s3_t28_support as support

from eii_core.manifest import canonical_json
from operations.common import Refusal
from operations.config import Environment

PATH = "artefacts/reports/layer_withholding.json"
LAYERS = (
    "commercial_points",
    "landmarks",
    "fdi_projects",
    "public_places",
    "health_centres",
    "rail_plan",
)
REASONS = (
    "published_text_length",
    "published_text_form",
    "published_text_identifier",
)
IDENTITY = "ab" * 32


EXPECTED_TOTALS = {
    "commercial_points": 3,
    "landmarks": 5,
    "fdi_projects": 7,
    "public_places": 2,
    "health_centres": 4,
    "rail_plan": 6,
}
EXPECTED_REASONS = {
    "commercial_points": {
        "published_text_length": 1,
        "published_text_form": 2,
        "published_text_identifier": 0,
    },
    "landmarks": {
        "published_text_length": 2,
        "published_text_form": 1,
        "published_text_identifier": 2,
    },
    "fdi_projects": {
        "published_text_length": 3,
        "published_text_form": 3,
        "published_text_identifier": 1,
    },
    "public_places": {
        "published_text_length": 0,
        "published_text_form": 1,
        "published_text_identifier": 1,
    },
    "health_centres": {
        "published_text_length": 1,
        "published_text_form": 1,
        "published_text_identifier": 2,
    },
    "rail_plan": {
        "published_text_length": 4,
        "published_text_form": 1,
        "published_text_identifier": 1,
    },
}


def _drivers_denied() -> bool:
    return any(getattr(hook, "s3_t28_tripwire", False) for hook in sys.meta_path)


def valid_record() -> dict[str, Any]:
    return {
        "version": 1,
        "layers": {
            key: {
                "withheld_count": EXPECTED_TOTALS[key],
                "by_reason_key": dict(EXPECTED_REASONS[key]),
            }
            for key in LAYERS
        },
    }


class WithholdingRecord(unittest.TestCase):
    def setUp(self) -> None:
        self.scratch = tempfile.TemporaryDirectory(
            dir=support.ROOT / ".overnight" / "tmp"
        )
        self.addCleanup(self.scratch.cleanup)
        self.folder = Path(self.scratch.name) / IDENTITY
        self.folder.mkdir()

    def read(self, checked: Any, expected_id: str) -> tuple[dict[str, Any], ...]:
        from operations.install import read_layer_withholding

        return read_layer_withholding(checked, expected_id)

    def checked(
        self,
        body: bytes,
        *,
        listed: bool = True,
        digest: str | None = None,
        repeated: bool = False,
    ) -> SimpleNamespace:
        report = self.folder / PATH
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_bytes(body)
        ref = dict(
            path=PATH,
            sha256=hashlib.sha256(body).hexdigest() if digest is None else digest,
        )
        artefacts = [ref] if listed else []
        if repeated:
            artefacts.append(dict(ref))
        document = dict(release_id=IDENTITY, artefacts=artefacts)
        return SimpleNamespace(folder=self.folder, document=document)

    def assert_refusal(
        self, reason: str, checked: Any, expected_id: str = IDENTITY
    ) -> None:
        with self.assertRaisesRegex(Refusal, "^" + reason + "$"):
            self.read(checked, expected_id)

    def test_record_or_stop(self) -> None:
        body = canonical_json(valid_record()).encode()
        records = self.read(self.checked(body), IDENTITY)
        self.assertEqual(tuple(row["layer_key"] for row in records), LAYERS)
        for row in records:
            self.assertEqual(
                set(row), {"release_id", "layer_key", "withheld_count", "by_reason_key"}
            )
            self.assertEqual(row["release_id"], IDENTITY)
            self.assertEqual(row["withheld_count"], EXPECTED_TOTALS[row["layer_key"]])
            self.assertEqual(row["by_reason_key"], EXPECTED_REASONS[row["layer_key"]])

        from operations.install import _withholding_required

        tables = [
            *(
                {"name": name}
                for name in (
                    "pub_poi_comm",
                    "gazetteer",
                    "fdi_projects",
                    "pub_health_centre",
                    "pub_rail_plan",
                    "pub_place",
                )
            ),
        ]
        legacy = dict(self.checked(body, listed=False).document, tables=tables)
        current = dict(self.checked(body).document, tables=tables)
        self.assertFalse(_withholding_required(legacy))
        self.assertTrue(_withholding_required(current))

        self.assert_refusal(
            "withholding_record_missing", self.checked(body, listed=False)
        )
        missing_file = self.checked(body)
        (self.folder / PATH).unlink()
        self.assert_refusal("withholding_record_missing", missing_file)

        for key in LAYERS:
            with self.subTest(missing_layer=key):
                value = valid_record()
                del value["layers"][key]
                self.assert_refusal(
                    "withholding_record_missing",
                    self.checked(canonical_json(value).encode()),
                )
            with self.subTest(missing_count=key):
                value = valid_record()
                del value["layers"][key]["withheld_count"]
                self.assert_refusal(
                    "withholding_record_missing",
                    self.checked(canonical_json(value).encode()),
                )

        value = valid_record()
        del value["layers"]["rail_plan"]["by_reason_key"]["published_text_form"]
        self.assert_refusal(
            "withholding_record_missing", self.checked(canonical_json(value).encode())
        )

        duplicate = body.replace(b'"version":1', b'"version":1,"version":1', 1)
        self.assert_refusal("withholding_record_invalid", self.checked(duplicate))

        value = valid_record()
        value["layers"]["fdi_projects"]["by_reason_key"].pop("published_text_form")
        value["layers"]["fdi_projects"]["by_reason_key"]["INVENTED-unknown"] = 0
        self.assert_refusal(
            "withholding_record_invalid", self.checked(canonical_json(value).encode())
        )

        value = valid_record()
        value["layers"]["public_places"]["withheld_count"] = -1
        self.assert_refusal(
            "withholding_record_invalid", self.checked(canonical_json(value).encode())
        )

        value = valid_record()
        value["layers"]["health_centres"]["withheld_count"] = True
        self.assert_refusal(
            "withholding_record_invalid", self.checked(canonical_json(value).encode())
        )

        value = valid_record()
        value["version"] = 2
        self.assert_refusal(
            "withholding_record_invalid", self.checked(canonical_json(value).encode())
        )

        value = valid_record()
        value["release_id"] = IDENTITY
        self.assert_refusal(
            "withholding_record_invalid", self.checked(canonical_json(value).encode())
        )

        value = valid_record()
        value["layers"]["INVENTED-extra"] = value["layers"]["rail_plan"]
        self.assert_refusal(
            "withholding_record_invalid", self.checked(canonical_json(value).encode())
        )

        self.assert_refusal(
            "withholding_record_invalid", self.checked(body, repeated=True)
        )
        self.assert_refusal(
            "withholding_record_invalid", self.checked(body, digest="cd" * 32)
        )
        self.assert_refusal(
            "release_folder_identity_mismatch", self.checked(body), "cd" * 32
        )

        from operations import install

        self.assertTrue(
            callable(getattr(install, "withholding_rollback_required", None))
        )
        equal = {
            "commercial_points": 3,
            "landmarks": 5,
            "fdi_projects": 7,
            "public_places": 2,
            "health_centres": 4,
            "rail_plan": 6,
        }
        unequal = dict(equal)
        unequal["rail_plan"] = 7
        self.assertFalse(
            install.withholding_rollback_required(records, equal, IDENTITY)
        )
        self.assertTrue(
            install.withholding_rollback_required(records, unequal, IDENTITY)
        )
        mismatched = [dict(row) for row in records]
        mismatched[0]["release_id"] = "cd" * 32
        with self.assertRaisesRegex(Refusal, "^release_folder_identity_mismatch$"):
            install.withholding_rollback_required(tuple(mismatched), equal, IDENTITY)

    def test_legacy_pre_report_install_keeps_bytes(self) -> None:
        from operations.install import file_inventory, install_release

        if _drivers_denied():
            from test_s3_t28_identity_binding import (
                _unchecked_release,
                _write_manifest_only,
            )

            release_id = IDENTITY
            source = Path(self.scratch.name) / "exports" / release_id
            _write_manifest_only(source, release_id, "cd" * 20)
            self.assertEqual(set(file_inventory(source)), {"manifest.json"})
            self.enterContext(
                patch(
                    "eii_product.store.release_check.check_release",
                    _unchecked_release,
                )
            )
        else:
            import public_release_fixture as fixture

            from eii_custodian.release.public_only import write_public_only

            tables = fixture._cards_tables()
            held = Path(self.scratch.name) / "INVENTED-held"
            release_id = write_public_only(
                held,
                dict(fixture._scalars(), code_version="cd" * 20),
                fixture._cards_sources(),
                tables,
            )
            source = Path(self.scratch.name) / release_id
            held.rename(source)
            self.assertTrue(any((source / "tables").glob("*.parquet")))

        self.assertFalse((source / PATH).exists())
        original = file_inventory(source)
        env = Environment(
            "staging",
            Path(self.scratch.name) / "staging" / "releases" / release_id,
            Path(self.scratch.name) / "staging" / "state",
            8089,
            ("127.0.0.1", 5432, "INVENTED_staging"),
        )
        application = Path(self.scratch.name) / "INVENTED-application"
        install_release(source, env, application)
        self.assertFalse((env.release / PATH).exists())
        self.assertEqual(file_inventory(env.release), original)


if __name__ == "__main__":
    unittest.main()
