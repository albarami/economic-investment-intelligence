"""S2-T06 venue citation pages: each row validates only with its review entry."""

from __future__ import annotations

import pytest

from eii_custodian.publicdata.fetch.page_acquire import validate_entry
from eii_custodian.publicdata.fetch.page_html import ShapeError
from eii_custodian.publicdata.fetch.page_records import REVIEW
from eii_custodian.publicdata.fetch.registry import load_registry, read_yaml

_SOURCE_IDS = frozenset({"showcase_visit_qatar", "showcase_place_vendome"})


def test_venue_rows_validate_with_their_review_and_refuse_without_it() -> None:
    """Each new row is accepted with its review entry and refused when that entry is removed."""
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
