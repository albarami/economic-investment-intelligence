"""The manifest beside each exchanged feed binds its tables and its declarations.

``feed_sha256`` leaves the declaration files out by decision 0220 item 4. The first
test shows that for the fields a reader could be misled by; the others show that the
two plain digests beside it see each of them, in all three exchanges.
"""

import json
from collections.abc import Callable
from pathlib import Path

import employment_swap_fixture
import pytest
import residence_swap_fixture
import wage_swap_fixture

from eii_custodian.conformance.feed_hash import FeedHashRefusal, feed_sha256
from eii_custodian.worldgen.adapters.employment_swap import inject_employment_swap
from eii_custodian.worldgen.adapters.feed_binding import (
    DECLARATION_FILES,
    feed_binding,
)
from eii_custodian.worldgen.adapters.residence_swap import inject_residence_swap
from eii_custodian.worldgen.adapters.wage_swap import inject_wage_swap

Swapped = tuple[str, Path, dict[str, object]]


def _employment(folder: Path) -> Swapped:
    result = inject_employment_swap(employment_swap_fixture.base_request(folder))
    return "employment.v1", result.bundle, _read(result.adapter_manifest)


def _residence(folder: Path) -> Swapped:
    result = inject_residence_swap(residence_swap_fixture.base_request(folder))
    return "residence.v1", result.bundle, _read(result.adapter_manifest)


def _wages(folder: Path) -> Swapped:
    result = inject_wage_swap(wage_swap_fixture.base_request(folder))
    return "wages.v1", result.bundle, _read(result.adapter_manifest)


SWAPS = [_employment, _residence, _wages]
CHANGES: dict[str, object] = {
    "seed": "another-invented-seed",
    "reference_period": "2031-01",
    "produced_at": "2031-01-01T00:00:00Z",
    "adapter": "another_adapter",
    "row_count": 999,
}


def _read(path: Path) -> dict[str, object]:
    loaded = json.loads(path.read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def _change(bundle: Path, field: str) -> None:
    path = bundle / "feed_manifest.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    holder = document["tables"][0] if field == "row_count" else document
    assert holder[field] != CHANGES[field]
    holder[field] = CHANGES[field]
    path.write_text(json.dumps(document, sort_keys=True) + "\n", encoding="utf-8")


@pytest.mark.parametrize("swap", SWAPS)
def test_the_written_manifest_binds_the_bundle(
    tmp_path: Path, swap: Callable[[Path], Swapped]
) -> None:
    contract, bundle, written = swap(tmp_path)
    binding = feed_binding(bundle, contract)
    assert DECLARATION_FILES == ("coverage.json", "feed_manifest.json")
    assert sorted(binding) == ["declarations", "feed_sha256"]
    assert {name: written[name] for name in binding} == binding


@pytest.mark.parametrize("field", sorted(CHANGES))
@pytest.mark.parametrize("swap", SWAPS)
def test_a_change_of_the_manifest_alone_is_seen(
    tmp_path: Path, swap: Callable[[Path], Swapped], field: str
) -> None:
    contract, bundle, written = swap(tmp_path)
    _change(bundle, field)
    after = feed_binding(bundle, contract)
    assert after["feed_sha256"] == written["feed_sha256"]
    before, now = written["declarations"], after["declarations"]
    assert isinstance(before, dict)
    assert isinstance(now, dict)
    assert now["feed_manifest.json"] != before["feed_manifest.json"]
    assert now["coverage.json"] == before["coverage.json"]


@pytest.mark.parametrize("swap", SWAPS)
def test_a_change_of_the_coverage_alone_is_seen(
    tmp_path: Path, swap: Callable[[Path], Swapped]
) -> None:
    contract, bundle, written = swap(tmp_path)
    path = bundle / "coverage.json"
    path.write_bytes(path.read_bytes() + b"\n")
    after = feed_binding(bundle, contract)
    before, now = written["declarations"], after["declarations"]
    assert isinstance(before, dict)
    assert isinstance(now, dict)
    assert now["coverage.json"] != before["coverage.json"]
    assert now["feed_manifest.json"] == before["feed_manifest.json"]


@pytest.mark.parametrize("swap", SWAPS)
def test_a_changed_table_or_a_wrong_table_digest_is_refused(
    tmp_path: Path, swap: Callable[[Path], Swapped]
) -> None:
    contract, bundle, written = swap(tmp_path)
    declared = bundle / "feed_manifest.json"
    original = declared.read_bytes()
    document = json.loads(original)
    table = bundle / document["tables"][0]["file"]
    rows = table.read_bytes()
    table.write_bytes(rows + b"\n")
    with pytest.raises(FeedHashRefusal, match="HASH_MISMATCH"):
        feed_binding(bundle, contract)
    table.write_bytes(rows)
    document["tables"][0]["sha256"] = "0" * 64
    declared.write_text(json.dumps(document), encoding="utf-8")
    with pytest.raises(FeedHashRefusal, match="HASH_MISMATCH"):
        feed_binding(bundle, contract)
    declared.write_bytes(original)
    assert feed_binding(bundle, contract)["feed_sha256"] == written["feed_sha256"]
    assert feed_sha256(bundle, contract) == written["feed_sha256"]
