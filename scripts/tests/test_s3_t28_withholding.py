"""Record-or-stop reading of the six expected layer withholding counts."""

from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import s3_t28_support as support

from eii_core.manifest import canonical_json
from operations.common import Refusal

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


def valid_record() -> dict[str, Any]:
    return {
        "version": 1,
        "layers": {
            key: {
                "withheld_count": index,
                "by_reason_key": {reason: 0 for reason in REASONS},
            }
            for index, key in enumerate(LAYERS)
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

        expected = records[0]["withheld_count"]
        observed: list[dict[str, object]] = [{}] * (expected + 1)
        self.assertNotEqual(len(observed), expected)


if __name__ == "__main__":
    unittest.main()
