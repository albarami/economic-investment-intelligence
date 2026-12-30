"""S4-T16. Invented address text must stay out of files and refusals."""

import json
import re
from dataclasses import fields, replace
from pathlib import Path

import pytest
from custodian.tests.worldgen.test_pay_register_keys import _said
from employment_swap_fixture import tree_bytes
from residence_swap_fixture import base_request, with_extra

from eii_custodian.conformance.constants import RESIDENCE_DENY_COLUMNS
from eii_custodian.worldgen.adapters.residence_swap import (
    RawResidence,
    SwapRefusal,
    inject_residence_swap,
)

ADDRESSES = (
    'InventedArch, "مدخلخيالي" ٤٣٢١٧\nQuillCourt 954172',
    'InventedTurret 835271, "برجموهوم"\nAmberWing ٩٥٧٣٤',
    'InventedBridge "ممرخيالي", ٧٣٥٩٢\nLavenderWalk 825139',
    'InventedLoft, 913782 "طابقوهمي"\nTopazAnnex ٨٤٣٥١',
    'InventedAtrium "بهوخيالي" ٦٢٥٧٩,\nBerylGrove 748319',
    'InventedSpire, "مبنىوهمي" 639824\nIndigoRise ٥٩٧٣٢',
)
# No exemptions. The invented parts avoid contract words, even housing classes.
CONTRACT_WORDS: frozenset[str] = frozenset()
FIELDS = {
    "raw_address_text": None,
    "person_id": "REALISTIC_PERSON",
    "property_type": "PROPERTY_TYPE",
    "as_of_date": "MONTH_COVERAGE",
    "region": "CELL_FORM",
    "extra": "RAW_FIELD_REJECTED",
}


def _needles(address: str) -> set[bytes]:
    """Keep the whole text, punctuated pieces and their individual words."""
    parts = {*address.split(), *re.findall(r"\w+", address)}
    pieces = {p for p in parts - CONTRACT_WORDS if len(p) > 3}
    return {
        encoded.encode()
        for part in pieces | {address}
        for encoded in (
            part,
            json.dumps(part)[1:-1],
            json.dumps(part, ensure_ascii=False)[1:-1],
            part.replace('"', '""'),
        )
    }


@pytest.mark.parametrize("index", range(len(ADDRESSES)))
@pytest.mark.parametrize(
    "field,reason",
    [
        *FIELDS.items(),
        ("extra_name", "RAW_FIELD_REJECTED"),
        *((name, "DAT50_EMITTED") for name in sorted(RESIDENCE_DENY_COLUMNS)),
    ],
)
def test_t6_address_bytes_never_leave_intake(
    tmp_path: Path, field: str, reason: str | None, index: int
) -> None:
    assert {item.name for item in fields(RawResidence)} == FIELDS.keys()
    request = base_request(tmp_path)
    before = tree_bytes(tmp_path)
    address = ADDRESSES[index]
    if field == "extra_name":
        request = with_extra(request, ((address, "unused"),))
    elif field == "extra" or field in RESIDENCE_DENY_COLUMNS:
        request = with_extra(request, ((field, address),))
    else:
        row = replace(request.raw_rows[0], **{field: address})
        request = replace(request, raw_rows=(row,))

    refusal = None
    try:
        result = inject_residence_swap(request)
    except SwapRefusal as error:
        refusal = error

    # Include any scratch files and the fixture tree, even after a late refusal.
    after = tree_bytes(tmp_path)
    surfaces = after.copy()
    if refusal is not None:
        surfaces["refusal chain"] = (_said(refusal) + repr(vars(refusal))).encode()
    needles = _needles(address)
    leaked = [
        name for name, data in surfaces.items() if any(part in data for part in needles)
    ]
    actual = refusal.reason if refusal is not None else None
    if refusal is not None:
        changed = sorted(
            k for k in before.keys() | after.keys() if before.get(k) != after.get(k)
        )
        assert (leaked, changed, actual) == ([], [], reason)
    else:
        assert (leaked, actual) == ([], reason)
        assert result.feed_verdict == "pass" and result.linked_resident_months == 1
        assert {
            "swap/adapter_manifest.json",
            "swap/bundle/feed_manifest.json",
            "swap/bundle/coverage.json",
            "swap/bundle/residence.csv",
            "link/linked_job_month.csv",
            "link/linked_resident_month.csv",
            "link/linkage_report.json",
        } <= after.keys() - before.keys()
