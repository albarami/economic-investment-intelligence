"""Only the reviewed Gravity page selector extends the generic URL policy."""

from dataclasses import replace

import pytest

from eii_custodian.publicdata.fetch import allowlist
from eii_custodian.publicdata.fetch.allowlist import reviewed_url
from eii_custodian.publicdata.fetch.bounded import CHUNK_BYTES
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.fetch.transport import Response
from eii_custodian.publicdata.gravity.config import SOURCE_ID, load_config, safe_url
from eii_custodian.publicdata.gravity.fetch import _metadata
from eii_custodian.publicdata.gravity.first_read import _identity

GRAVITY_PAGE_URL = "https://www.cepii.fr/CEPII/en/bdd_modele/bdd_modele_item.asp?id=8"


def test_committed_row_passes_first_read_identity():
    entry = next(row for row in load_registry() if row.source_id == SOURCE_ID)
    config = load_config()
    _identity(entry, config)


def test_committed_page_metadata_read():
    config = load_config()
    # Match the bounded configuration passed by first_read_gravity.
    assert (
        _metadata(
            config.page,
            lambda url: Response(url, b"invented page", ()),
            replace(
                config,
                archive_bytes=(
                    config.first_read_bytes,
                    max(CHUNK_BYTES, config.first_read_bytes),
                ),
            ),
            lambda _: None,
        )
        == b"invented page"
    )


@pytest.mark.parametrize(
    "url",
    [
        GRAVITY_PAGE_URL.replace("id=8", "id=9"),
        GRAVITY_PAGE_URL + "&extra=invented",
        GRAVITY_PAGE_URL + "&id=8",
        GRAVITY_PAGE_URL.replace("id=8", "id=%38"),
        GRAVITY_PAGE_URL.replace("bdd_modele_item.asp", "other.asp"),
        GRAVITY_PAGE_URL.replace("https://", "https://invented:@"),
        GRAVITY_PAGE_URL.replace("https:", "http:"),
        GRAVITY_PAGE_URL + "#invented",
    ],
)
def test_gravity_page_selector_variants(url):
    assert not safe_url(url)
    assert not reviewed_url(GRAVITY_PAGE_URL)


def test_exact_gravity_page_still_requires_host_admission(monkeypatch):
    monkeypatch.setattr(
        allowlist, "ALLOWED_HOSTS", allowlist.ALLOWED_HOSTS - {"www.cepii.fr"}
    )
    assert not safe_url(GRAVITY_PAGE_URL)
