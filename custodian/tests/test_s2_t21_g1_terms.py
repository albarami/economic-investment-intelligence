"""S2-T21 box 1 gap G1: the business-register terms reading of 2026-12-05.

The literals are the lead's reading, supplied as text. No request is made.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root

from eii_custodian.publicdata.fetch.registry import (
    RegistryError,
    load_registry,
    read_yaml,
    registry_path,
)

# Lead reading of 2026-12-05. Literals live in this behaviour test only.
_PUBLISHER = (
    "Ministry of Commerce and Industry (Qatar Business Map, "
    "https://businessmap.moci.gov.qa/)"
)
_LANDING = "https://businessmap.moci.gov.qa/"
_TERMS = "Ministry of Commerce and Industry © 2026. All rights are reserved."
_READ_ON = "2026-12-05"
_LIMIT = (
    "This reading does not attest the endpoint of the historical capture "
    "or which terms applied on its date."
)
_PENDING_ROW = "to be recorded in `source_registry` when the file is first read"
_DATASET = "Public establishment records of the public business register"


def _identity_row(pack: str) -> str:
    rows = [
        line
        for line in pack.splitlines()
        if line.startswith("| `biz_register` |") and _DATASET in line
    ]
    assert len(rows) == 1, "biz_register identity row"
    return rows[0]


def _permission_row(text: str) -> str:
    rows = [
        line
        for line in text.splitlines()
        if line.startswith("|") and "`biz_register`" in line
    ]
    assert len(rows) == 1, "biz_register permission row"
    return rows[0]


def test_r1_biz_register_records_the_2026_12_05_terms_reading() -> None:
    """The registry row holds the lead's publisher, landing address, words and date."""
    entry = next(item for item in load_registry() if item.key == "biz_register")
    assert (
        entry.terms_read_on,
        entry.terms_words,
        entry.publisher,
        entry.landing_url,
        entry.terms_url,
        entry.fetch_host,
    ) == (
        _READ_ON,
        _TERMS,
        _PUBLISHER,
        _LANDING,
        "",
        "",
    )


def test_r2_documents_record_the_biz_register_terms_reading() -> None:
    """Document 04's identity row and document 17's list hold the same reading."""
    root = repository_root(Path(__file__))
    pack = (root / "docs" / "04_PUBLIC_DATA_PACK.md").read_text(encoding="utf-8")
    hardening = (root / "docs" / "17_DEPLOYMENT_HARDENING.md").read_text(
        encoding="utf-8"
    )
    row = _identity_row(pack)
    assert _PENDING_ROW not in row
    permission = _permission_row(hardening)
    assert _TERMS in row
    assert _READ_ON in row
    assert _LIMIT in row
    assert "no separate terms page published" in row
    assert _TERMS in permission
    assert _READ_ON in permission
    assert _LIMIT in permission


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("url", "https://example.invalid/invented"),
        ("fetch_host", "example.invalid"),
        ("terms_url", "https://example.invalid/invented"),
    ],
)
def test_biz_register_address_fields_stay_refused(
    tmp_path: Path, field: str, value: str
) -> None:
    """A landing address does not admit a fetch address on the register file."""
    document = read_yaml(registry_path())
    assert isinstance(document, dict)
    row = next(item for item in document["sources"] if item["key"] == "biz_register")
    planted = dict(row)
    planted[field] = value
    path = tmp_path / "registry.yaml"
    path.write_text(yaml.safe_dump({"sources": [planted]}), encoding="utf-8")
    with pytest.raises(RegistryError, match=r"^register file declaration$"):
        load_registry(path)
