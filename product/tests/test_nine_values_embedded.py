"""I01 Public rows, through the real checker, embedded load and registered reads."""

from pathlib import Path

import pytest

from eii_product.store import loader
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.registry import PACKAGED
from eii_product.store.release_check import check_release

# Standalone -P runs see only this test tree. Scope the sibling test import
# to its directory and leave the application import path unchanged.
with pytest.MonkeyPatch.context() as imports:
    imports.syspath_prepend(
        str(Path(__file__).resolve().parents[2] / "custodian/tests/conformance")
    )
    from nine_values import (
        CASES,
        PUBLIC,
        assert_exact,
        examples,
        public_tables,
        stored_rows,
        write_public,
    )


@pytest.fixture(scope="module")
def loaded(tmp_path_factory):
    folder = tmp_path_factory.mktemp("public-values")
    rows = examples()
    identity = write_public(folder, rows)
    checked = check_release(folder)
    assert checked.document["release_id"] == identity
    geometry = next(c for c in checked.schemas["pub_parcel"] if c.name == "geometry")
    assert (geometry.logical_type, geometry.srid) == ("geometry", 4326)
    path = folder / loader.PARTIAL_READER
    stored = loader._stage_embedded(checked, path)
    store = EmbeddedStore(path, identity, PACKAGED)
    try:
        yield rows, stored, store
    finally:
        store.close()


@pytest.mark.parametrize("kind", PUBLIC)
def test_t2_embedded(loaded, kind):
    """Check native types and scale before the adapter's numeric normalisation."""
    rows, stored, _ = loaded
    table = CASES[kind].table
    actual = stored[table]
    assert_exact(actual, stored_rows(public_tables(rows)[table]))
    if kind == "missing":
        assert actual[0]["accident_count"] is None
    if kind == "zero":
        assert type(actual[1]["accident_count"]) is int
        assert actual[1]["accident_count"] == 0


READS = {
    "single": ("point_here_census_zone", {"zone_code": ["zone-alpha"]}),
    "range": ("layer_land_prices", {}),
    "text": ("scan_places_visits", {"places": ["invented-alpha"]}),
    "class": ("point_here_permits", {"municipality_code": ["muni-alpha"]}),
    "shape": ("layer_parcels", {}),
    "series": ("sector_facts_utility", {"periods": ["2022", "2023", "2024"]}),
    "missing": ("layer_accidents", {}),
    "zero": ("layer_accidents", {}),
}


@pytest.mark.parametrize(
    "kind,query,params",
    [
        *(pytest.param(kind, *READS[kind], id=kind) for kind in PUBLIC),
        pytest.param(
            "shape",
            "point_here_parcels",
            {"feature_key": ["fea-invented-alpha"]},
            id="shape-by-key",
        ),
        pytest.param(
            "class",
            "construction_pipeline_permits",
            {
                "document_type": "building_permit",
                "permit_type": "all",
                "building_type": "all",
            },
            id="class-by-key",
        ),
    ],
)
def test_t2_registered_read(loaded, kind, query, params):
    rows, _, store = loaded
    result = store.fetch(PACKAGED.lookup(query), params)
    expected = stored_rows(public_tables(rows)[CASES[kind].table])
    for row in expected:
        # These fields are outside these particular query projections.
        if kind in {"range", "missing", "zero"}:
            del row["as_of"]
        if kind == "range":
            assert row.pop("outline_meets_district") is True
            row["outline_relation"] = "meets"
        if kind == "text":
            del row["source_id"]
        if kind == "series":
            row["completeness"] = "partial" if row.pop("partial_year") else "complete"
    actual = [dict(zip(result.columns, row, strict=True)) for row in result.rows]
    assert actual == expected


def test_t2_point_query_has_both_range_ends(loaded):
    """The layer returns both ends, and so does the point projection, beside
    the null single: the same values under the same types, in the same place."""
    rows, _, store = loaded
    result = store.fetch(PACKAGED.lookup("point_here_land_prices"), {})
    (row,) = result.rows
    (expected,) = stored_rows(rows["range"])
    del expected["as_of"]
    assert expected.pop("outline_meets_district") is True
    expected["outline_relation"] = "meets"
    found = dict(zip(result.columns, row, strict=True))
    ends = ("guide_price_low", "guide_price_high")
    assert [name for name in result.columns if name in ends] == list(ends)
    assert found == expected
    assert found["guide_price"] is None
    layer = store.fetch(PACKAGED.lookup("layer_land_prices"), {})
    (drawn,) = layer.rows
    on_map = dict(zip(layer.columns, drawn, strict=True))
    assert [(found[e], type(found[e])) for e in ends] == [
        (on_map[e], type(on_map[e])) for e in ends
    ]
    at = result.columns.index("guide_price")
    assert result.columns[at : at + 3] == layer.columns[at : at + 3]
    assert rows["range"][0]["guide_price_low"] < rows["range"][0]["guide_price_high"]
