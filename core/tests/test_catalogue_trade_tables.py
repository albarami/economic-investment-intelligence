"""Trade catalogue rows equal the entries main defines at 99901c48.

The literals below are copied from ``_RAW`` in ``core/src/eii_core/manifest.py``
at commit 99901c48842620608a609e3d7f7774380445f620. The manifest class is the
class the label ``Public`` maps to.
"""

from __future__ import annotations

import pytest

import eii_core.manifest as manifest

# name, label, grain, key columns, writer, manifest class
_TRADE_TABLES: tuple[tuple[str, str, str, tuple[str, ...], str, str], ...] = (
    (
        "pub_baci_trade",
        "Public",
        "source version x HS revision x year x exporter x importer x HS code",
        (
            "source_version",
            "hs_revision",
            "year",
            "exporter_code",
            "importer_code",
            "hs_code",
        ),
        "publicdata",
        "public",
    ),
    (
        "pub_baci_country",
        "Public",
        "source version x country",
        ("source_version", "country_code"),
        "publicdata",
        "public",
    ),
    (
        "pub_baci_product",
        "Public",
        "source version x HS revision x HS code",
        ("source_version", "hs_revision", "hs_code"),
        "publicdata",
        "public",
    ),
    (
        "pub_gravity_bilateral",
        "Public",
        "source version x HS revision x year x origin x destination",
        ("source_version", "hs_revision", "year", "origin_code", "destination_code"),
        "publicdata",
        "public",
    ),
    (
        "pub_gravity_country",
        "Public",
        "source version x country",
        ("source_version", "country_code"),
        "publicdata",
        "public",
    ),
    (
        "pub_atlas_country_product_year",
        "Public",
        "source version x HS revision x year x country x product x measure",
        (
            "source_version",
            "hs_revision",
            "year",
            "country_code",
            "product_code",
            "measure_key",
        ),
        "publicdata",
        "public",
    ),
    (
        "pub_atlas_country_partner_product_year",
        "Public",
        "source version x HS revision x year x reporter x partner x product x measure",
        (
            "source_version",
            "hs_revision",
            "year",
            "reporter_code",
            "partner_code",
            "product_code",
            "measure_key",
        ),
        "publicdata",
        "public",
    ),
    (
        "pub_atlas_cpy_country",
        "Public",
        "source version x country-product-year grain x country",
        ("source_version", "grain", "country_code", "member_sha256"),
        "publicdata",
        "public",
    ),
    (
        "pub_atlas_cpy_product",
        "Public",
        "source version x country-product-year grain x HS revision x product",
        ("source_version", "grain", "hs_revision", "product_code", "member_sha256"),
        "publicdata",
        "public",
    ),
    (
        "pub_atlas_cppy_country",
        "Public",
        "source version x country-partner-product-year grain x country",
        ("source_version", "grain", "country_code", "member_sha256"),
        "publicdata",
        "public",
    ),
    (
        "pub_atlas_cppy_product",
        "Public",
        "source version x country-partner-product-year grain x HS revision x product",
        ("source_version", "grain", "hs_revision", "product_code", "member_sha256"),
        "publicdata",
        "public",
    ),
)


@pytest.mark.parametrize(
    ("name", "label", "grain", "key", "writer", "manifest_class"),
    _TRADE_TABLES,
    ids=[row[0] for row in _TRADE_TABLES],
)
def test_trade_table_matches_main(
    name: str,
    label: str,
    grain: str,
    key: tuple[str, ...],
    writer: str,
    manifest_class: str,
) -> None:
    """``by_name`` returns the entry main defines for this trade table."""
    row = manifest.by_name(name)
    assert row is not None
    assert row.label == label
    assert row.grain == grain
    assert row.key == key
    assert row.writer == writer
    assert row.manifest_class == manifest_class
