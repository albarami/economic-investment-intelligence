"""The DAT-82 digest has one encoding, even where the declarations disagree."""

import hashlib
from dataclasses import replace
from difflib import SequenceMatcher

import public_release_fixture as fixture
import pytest

from eii_core.manifest import ColumnSpec, ManifestRefusal, canonical_json, schema_hash
from eii_custodian.conformance.release_bind import (
    compare_file_schema,
    file_schema_sha256,
    schema_sha256,
)
from eii_custodian.conformance.release_tables import REGISTRY, schema_document
from eii_custodian.conformance.tally import Tally
from eii_custodian.publicdata.accident_phase import POST_FETCH_PHASES
from eii_custodian.release.producer import _LINEAGE_COLUMNS, _REGISTRY_COLUMNS
from eii_product.store.release_check import RELEASE_MANIFEST_COLUMNS

# One-based spans, registry first. A question mark marks nullable columns.
# Both the names and the differences within a known table are closed here.
_OPEN = {
    "road_link": ("3 length_m:int -> 3 length_m:string",),
    "worker_pay": ("7 wage_bill:decimal(16,0)? -> 7 wage_bill:string",),
    "occupation_pay": ("9 wage_bill:decimal(16,0)? -> 9 wage_bill:string",),
    "month_change": ("10 - -> 10 openings:string closures:string",),
    "flow_hourly": ("4 hour:int summer:bool -> 4 hour:string summer:string",),
    "presence_split": ("1 unit_id:string day_type:string hour:int summer:bool -> 1 -",),
    "flow_split": (
        "1 origin_unit_id:string destination_unit_id:string day_type:string hour:int summer:bool -> 1 -",
        "10 suppression_reason_code:string? -> 5 suppression_reason_code:string",
    ),
    "traffic_hourly": ("3 hour:int summer:bool -> 3 hour:string summer:string",),
    "access_score": ("5 day_type:string -> 5 day_type:int",),
    "pub_register_snapshot": ("4 registered_cell:cell? -> 4 registered_cell:cell",),
    "pub_property_quarter": (
        "13 as_of:date? as_of_prop_sales:date? as_of_prop_resi_units:date? -> 13 as_of:string as_of_prop_sales:string as_of_prop_resi_units:string",
    ),
    "pub_land_price": ("10 as_of:date -> 10 as_of:string",),
    "pub_tender": ("10 text_cleaned:bool -> 10 text_cleaned:string",),
    "fdi_projects": (
        "52 caveat_keys:list of strings -> 52 caveat_keys:string",
        "65 mapping_coverage:object of string values crosswalk_sha256:string? -> 65 mapping_coverage:string crosswalk_sha256:string",
    ),
    "pub_venue_busyness": (
        "6 provider_updated_on:date? -> 6 provider_updated_on:date",
    ),
    "pub_comtrade_trade": (
        "11 aggregation_level:int -> 11 aggregation_level:string",
        "17 value:number? -> 17 value:string",
    ),
    "pub_baci_country": ("1 source_id:string -> 1 -", "4 - -> 3 source_id:string"),
    "pub_baci_product": ("1 source_id:string -> 1 -", "5 - -> 4 source_id:string"),
    "pub_gravity_bilateral": (
        "10 contig:string? common_language:string? colonial_link:string? trade_agreement:string? -> 10 -",
        "20 - -> 16 contig:string common_language:string colonial_link:string trade_agreement:string",
    ),
    "pub_atlas_country_product_year": (
        "1 source_id:string -> 1 -",
        "4 hs_revision:string hs_detail:string -> 3 -",
        "13 - -> 10 hs_revision:string hs_detail:string source_id:string",
    ),
    "pub_atlas_country_partner_product_year": (
        "1 source_id:string -> 1 -",
        "4 hs_revision:string hs_detail:string -> 3 -",
        "14 - -> 11 hs_revision:string hs_detail:string source_id:string",
    ),
    "pub_atlas_cpy_country": ("1 source_id:string -> 1 -", "6 - -> 5 source_id:string"),
    "pub_atlas_cpy_product": ("1 source_id:string -> 1 -", "7 - -> 6 source_id:string"),
    "pub_atlas_cppy_country": (
        "1 source_id:string -> 1 -",
        "6 - -> 5 source_id:string",
    ),
    "pub_atlas_cppy_product": (
        "1 source_id:string -> 1 -",
        "7 - -> 6 source_id:string",
    ),
    "graph_edge": (
        "8 - -> 8 attr_unit:string? attr_unit_2:string? source_id:string?",
        "9 attr_unit:string? -> 12 -",
        "11 attr_unit_2:string? source_id:string -> 13 -",
    ),
    "producer.source_registry": (
        "5 url:string? -> 5 url:string",
        "7 licence_basis:string? -> 7 licence_basis:string",
    ),
}


def _span(columns, start, end):
    values = []
    for column in columns[start:end]:
        text = f"{column.name}:{column.logical_type}"
        if column.geometry_type is not None or column.srid is not None:
            text += f"/{column.geometry_type}@{column.srid}"
        values.append(text + ("?" if column.nullable else ""))
    return f"{start + 1} {' '.join(values) or '-'}"


def _differences(left, right):
    return tuple(
        f"{_span(left, i, j)} -> {_span(right, k, end)}"
        for op, i, j, k, end in SequenceMatcher(
            None, left, right, autojunk=False
        ).get_opcodes()
        if op != "equal"
    )


def _specs(table):
    # Section 7.3 defines Cnt as an int. Section 1.2 specifies Geometry,4326.
    return tuple(
        ColumnSpec(
            column.name,
            "int" if column.logical == "cnt" else column.logical,
            column.null != "never",
            "Geometry" if column.logical == "geometry" else None,
            4326 if column.logical == "geometry" else None,
        )
        for column in table.columns
    )


def test_t2_every_registry_digest_and_all_open_differences():
    # Core has no fixed column catalogue. Exercise the independent writer
    # fixtures, including their implicit source_id and section 10 columns.
    writer = fixture._column_index()
    for table in (*fixture.fixture_tables(), *fixture._playbook_frames()):
        writer[table.name] = table.columns
    writer["release_manifest"] = RELEASE_MANIFEST_COLUMNS
    differences = {}
    for name, table in REGISTRY.items():
        columns = _specs(table)
        if name in {"fdi_projects", "pub_comtrade_trade"}:
            assert (
                tuple(ColumnSpec(**item) for item in schema_document(table)) == columns
            )
            # Section 7.3 uses non-core type names. Never recast them to string.
            with pytest.raises(ManifestRefusal, match=r"^unknown_logical_type$"):
                schema_hash(columns)
        else:
            assert schema_sha256(name) == schema_hash(columns), name
        if columns != writer[name]:
            differences[name] = _differences(columns, writer[name])
            assert schema_sha256(name) != schema_hash(writer[name]), name
        else:
            assert schema_sha256(name) == schema_hash(writer[name]), name
    for name, declared in (
        ("source_registry", _REGISTRY_COLUMNS),
        ("fact_lineage", _LINEAGE_COLUMNS),
        ("pub_accident_zone", POST_FETCH_PHASES[0].schema),
    ):
        columns = _specs(REGISTRY[name])
        if declared != columns:
            differences["producer." + name] = _differences(columns, declared)
    assert differences == _OPEN


_PARCEL = "pub_parcel"
_DIGEST = "75b1a28342a3cbfab25d22d01898e2b8b4602aed13ec5d17088e1cd90ea8107a"
_WRAPPED = "58a1ec07979af2e238dd4d58866712e7d15238e46c72aa299f20eeced4695d42"
_HEADER = ("feature_key", "area_m2", "start_date", "end_date", "geometry", "source_id")
_TYPES = ("VARCHAR", "DECIMAL(14,2)", "DATE", "DATE", "GEOMETRY", "VARCHAR")


def test_t3_parcel_canonical_text_and_digest():
    literal = (
        '[{"logical_type":"string","name":"feature_key","nullable":false},'
        '{"logical_type":"decimal(14,2)","name":"area_m2","nullable":false},'
        '{"logical_type":"date","name":"start_date","nullable":true},'
        '{"logical_type":"date","name":"end_date","nullable":true},'
        '{"geometry_type":"Geometry","logical_type":"geometry","name":"geometry","nullable":false,"srid":4326},'
        '{"logical_type":"string","name":"source_id","nullable":false}]'
    )
    assert hashlib.sha256(literal.encode()).hexdigest() == _DIGEST
    assert canonical_json(schema_document(REGISTRY[_PARCEL])) == literal
    assert (
        schema_sha256(_PARCEL)
        == file_schema_sha256(_PARCEL, _HEADER, _TYPES)
        == _DIGEST
    )


def _refusals(header, types, declared):
    tally = Tally()
    compare_file_schema(_PARCEL, header, types, declared, tally)
    return [(entry.rule_id, entry.reason) for entry in tally.entries()]


@pytest.mark.parametrize(
    "change", ["move", "rename", "type", "nullable", "kind", "srid", "wrapped"]
)
def test_t5_file_and_declaration_are_both_bound(change):
    header, types, declared = _HEADER, _TYPES, _DIGEST
    assert _refusals(header, types, declared) == []
    columns = list(_specs(REGISTRY[_PARCEL]))
    if change == "move":
        header = (*header[:2], "end_date", "start_date", *header[4:])
    elif change == "rename":
        header = ("renamed", *header[1:])
    elif change == "type":
        types = (types[0], "DECIMAL(14,3)", *types[2:])
    elif change == "wrapped":
        declared = _WRAPPED
    else:
        if change == "nullable":
            columns[0] = replace(columns[0], nullable=True)
        elif change == "kind":
            columns[4] = replace(columns[4], geometry_type="Polygon")
        else:
            columns[4] = replace(columns[4], srid=3857)
        declared = schema_hash(columns)
    actual = file_schema_sha256(_PARCEL, header, types)
    assert actual != declared
    assert _refusals(header, types, declared) == [("DAT-82", "SCHEMA_SHA")]
    if actual != _DIGEST:
        assert _refusals(header, types, actual) == [("DAT-82", "SCHEMA_SHA")]
