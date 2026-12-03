"""S2-T06 venue citation pages: each row validates only with its review entry."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from eii_custodian.publicdata.fetch.page_acquire import validate_entry
from eii_custodian.publicdata.fetch.page_html import ShapeError
from eii_custodian.publicdata.fetch.page_records import (
    REVIEW,
    PageError,
    load_declaration,
)
from eii_custodian.publicdata.fetch.registry import load_registry, read_yaml

_SOURCE_IDS = frozenset({"showcase_visit_qatar", "showcase_place_vendome"})


def test_venue_rows_validate_with_their_review_and_refuse_without_it() -> None:
    """Each new row validates with its review; removing its reviewed URL yields blocked_host."""
    reviews = read_yaml(REVIEW)["sources"]
    rows = {
        entry.source_id: entry
        for entry in load_registry()
        if entry.source_id in _SOURCE_IDS
    }
    assert set(rows) == _SOURCE_IDS
    for entry in rows.values():
        declaration = reviews.get(entry.key)
        assert declaration is not None
        validate_entry(entry, declaration)
        removed = dict(declaration)
        removed["reviewed_urls"] = [
            url for url in declaration["reviewed_urls"] if url != entry.url
        ]
        with pytest.raises(ShapeError, match=r"^blocked_host$"):
            validate_entry(entry, removed)


@pytest.mark.parametrize("source_id", sorted(_SOURCE_IDS))
def test_venue_rows_refuse_missing_review_entry(source_id: str, tmp_path: Path) -> None:
    """Deleting only the row's whole review entry yields schema_missing."""
    entry = next(row for row in load_registry() if row.source_id == source_id)
    review = read_yaml(REVIEW)
    assert entry.key in review["sources"]
    copy = tmp_path / "review.yaml"
    copy.write_text(yaml.safe_dump(review), encoding="utf-8")
    assert load_declaration(entry.key, copy) == review["sources"][entry.key]

    del review["sources"][entry.key]
    copy.write_text(yaml.safe_dump(review), encoding="utf-8")
    with pytest.raises(PageError, match=r"^schema_missing$"):
        load_declaration(entry.key, copy)
