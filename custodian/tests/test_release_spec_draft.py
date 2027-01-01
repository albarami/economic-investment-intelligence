"""The release-spec draft over invented phase records passes the producer."""

from __future__ import annotations

import json
import shutil
import struct
import tempfile
from pathlib import Path

import public_release_fixture as fixture
import pytest
from custodian.tests import test_s2_t19_health_areas as health
from hypothesis import example, find, given, settings
from hypothesis import strategies as st
from hypothesis.errors import NoSuchExample
from public_assembly_fixture import dump, inputs

from eii_core.calc.public_series import C2_CALENDAR
from eii_core.manifest import CATALOGUE, schema_document
from eii_custodian.conformance.release_tables import KEYS
from eii_custodian.release import producer
from eii_custodian.release.assembly import decode
from eii_custodian.release.public_only import TableWrite, _refuse_table
from eii_custodian.release.spec_draft import DRAFT, _columns, draft

PHASE = "assembly/gis_property_singles.json"


@pytest.fixture(autouse=True)
def _form_only(monkeypatch):
    """Most of these tests draw invented columns to prove the draft's form, not a key.

    Only a table without all its key columns passes the key check here; one that has
    them is checked as in a release. `test_release_declared_keys.py` proves that the
    producer and the build refuse a table without its declared key.
    """
    check = producer.refuse_key_faults

    def keyed_only(table: TableWrite) -> None:
        if set(KEYS[table.name]) <= {column.name for column in table.columns}:
            check(table)

    monkeypatch.setattr(producer, "refuse_key_faults", keyed_only)


def stored_geometry(kind=1, order=1, flags=0, srid=4326):
    """Hand-built invented WKB: origin point, triangle, or empty collection."""
    endian, byteorder = ("<", "little") if order else (">", "big")
    header = bytes([order]) + (kind | flags).to_bytes(4, byteorder)
    if flags & 0x20000000:
        header += srid.to_bytes(4, byteorder)
    if kind == 1:
        dimensions = 2 + bool(flags & 0x80000000) + bool(flags & 0x40000000)
        body = struct.pack(endian + "d" * dimensions, *([0.0] * dimensions))
    elif kind == 3:
        body = struct.pack(endian + "II8d", 1, 4, 0, 0, 1, 0, 0, 1, 0, 0)
    else:
        body = struct.pack(endian + "I", 0)
    return dict(wkb_hex=(header + body).hex())


@pytest.mark.parametrize("kind, expected", [(1, "Point"), (3, "Polygon")])
@pytest.mark.parametrize("tail", [[], [dict(geometry=None)], [{}]])
def test_geometry_draft_passes_the_producer(tmp_path, kind, expected, tail):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    rows = [dict(geometry=stored_geometry(kind)), *tail]
    rewrite(cache, lambda phase: phase["tables"].update(pub_bank_credit=rows))
    document = draft(cache, listing)
    columns = document["tables"][0]["columns"]
    assert columns == [
        dict(
            name="geometry",
            logical_type="geometry",
            nullable=bool(tail),
            srid=4326,
            geometry_type=expected,
        )
    ]
    assert schema_document(producer._columns(columns)) == columns


@pytest.mark.parametrize(
    "kind, expected",
    list(
        enumerate(
            [
                "Point",
                "LineString",
                "Polygon",
                "MultiPoint",
                "MultiLineString",
                "MultiPolygon",
            ],
            start=1,
        )
    ),
)
@pytest.mark.parametrize("order", [0, 1])
def test_geometry_header_types_match_writer_columns(kind, expected, order):
    rows = [dict(geometry=stored_geometry(kind, order))]
    columns = producer._columns(_columns(rows))
    assert columns[0].geometry_type == expected
    _refuse_table(
        TableWrite(
            "municipality",
            columns,
            ({"geometry": decode(rows[0]["geometry"], columns[0])},),
        )
    )


@pytest.mark.parametrize("flags", [0x20000000, 0x80000000, 0x40000000, 0xE0000000])
@pytest.mark.parametrize("order", [0, 1])
def test_geometry_flags_already_accepted_by_decode_and_writer(flags, order):
    value = stored_geometry(order=order, flags=flags)
    columns = producer._columns(_columns([dict(geometry=value)]))
    assert columns[0].srid == 4326
    assert columns[0].geometry_type == "Point"
    _refuse_table(
        TableWrite("municipality", columns, ({"geometry": decode(value, columns[0])},))
    )


@pytest.mark.parametrize("single, multi", [(1, 4), (2, 5), (3, 6)])
def test_geometry_family_uses_the_multi_type(single, multi):
    values = [stored_geometry(single), stored_geometry(multi)]
    columns = producer._columns(_columns([dict(geometry=v) for v in values]))
    assert (
        columns[0].geometry_type
        == {4: "MultiPoint", 5: "MultiLineString", 6: "MultiPolygon"}[multi]
    )
    _refuse_table(
        TableWrite(
            "municipality",
            columns,
            tuple({"geometry": decode(v, columns[0])} for v in values),
        )
    )


@pytest.mark.parametrize(
    "value",
    [
        {},
        dict(other=stored_geometry()["wkb_hex"]),
        dict(stored_geometry(), extra="INVENTED"),
        dict(wkb_hex="INVENTED-invalid-hex"),
        dict(wkb_hex="0"),
        dict(wkb_hex=""),
        dict(wkb_hex=bytes([1, 1, 0, 0]).hex()),
        dict(wkb_hex="0201000000"),
        dict(wkb_hex="010700000000000000"),
        dict(wkb_hex="0101000010"),
        dict(wkb_hex="0101000020"),
        stored_geometry(flags=0x20000000, srid=3857),
        dict(wkb_hex="01e9030000" + "00" * 24),
        *[dict(wkb_hex=v) for v in [{"toString": None}, 7, None, []]],
    ],
    ids=[
        "empty-object",
        "wrong-key",
        "extra-key",
        "invalid-hex",
        "odd-hex",
        "empty-hex",
        "short-header",
        "byte-order",
        "unknown-type",
        "reserved-flag",
        "short-srid",
        "wrong-srid",
        "iso-z-code",
        "object-leaf",
        "integer-leaf",
        "null-leaf",
        "array-leaf",
    ],
)
def test_geometry_value_refusal_writes_no_partial_draft(tmp_path, value):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    rewrite(
        cache,
        lambda phase: phase["tables"].update(pub_bank_credit=[dict(geometry=value)]),
    )
    with pytest.raises(ValueError, match=r"\Acolumn_type_unknown\Z"):
        draft(cache, listing)
    assert not (cache / DRAFT).exists()


@pytest.mark.parametrize("kind", [1, 2, 3, 4, 5, 6])
@pytest.mark.parametrize("hostile", [{"toString": None}, 7, None, []])
def test_every_geometry_kind_refuses_a_hostile_hex_leaf(kind, hostile):
    value = stored_geometry(kind)
    value["wkb_hex"] = hostile
    with pytest.raises(ValueError, match=r"\Acolumn_type_unknown\Z"):
        _columns([dict(geometry=value)])


@pytest.mark.parametrize("other", ["INVENTED", 1, True, []])
def test_mixed_geometry_column_is_refused(other):
    with pytest.raises(ValueError, match=r"\Acolumn_type_unknown\Z"):
        _columns([dict(geometry=stored_geometry()), dict(geometry=other)])


@pytest.mark.parametrize(
    "kinds", [(1, 3), (1, 2, 5, 3), (2, 3), (4, 6), (1, 5)], ids=str
)
def test_mixed_geometry_families_draft_the_generic_type(kinds):
    """R1 (L-1985): a layer of points, lines and polygons drafts ``Geometry``."""
    values = [stored_geometry(kind) for kind in kinds]
    columns = producer._columns(_columns([dict(geometry=v) for v in values]))
    assert columns[0].geometry_type == "Geometry"
    assert columns[0].srid == 4326
    _refuse_table(
        TableWrite(
            "municipality",
            columns,
            tuple({"geometry": decode(v, columns[0])} for v in values),
        )
    )


def test_mixed_geometry_with_a_hostile_leaf_is_still_refused():
    hostile = dict(stored_geometry(3))
    hostile["wkb_hex"] = "zz"
    with pytest.raises(ValueError, match=r"\Acolumn_type_unknown\Z"):
        _columns([dict(geometry=stored_geometry(1)), dict(geometry=hostile)])


@pytest.mark.parametrize("order", [0, 1])
def test_whole_numbers_and_decimal_text_draft_as_string(order):
    """R1 (L-1985): int and str in one column draft as text for the lead's typing."""
    rows = [dict(value=1), dict(value="2.50"), dict(value=None)]
    rows = rows if order else list(reversed(rows))
    assert _columns(rows) == [dict(name="value", logical_type="string", nullable=True)]


@pytest.mark.parametrize(
    "value", [None, {"INVENTED_source": "INVENTED-map"}], ids=["null", "map"]
)
def test_stored_mapping_coverage_is_left_out_of_the_draft(value):
    rows = [dict(period="2026", mapping_coverage=value), dict(period="2027")]
    assert [column["name"] for column in _columns(rows)] == ["period"]


def test_a_map_under_another_name_is_still_refused():
    with pytest.raises(ValueError, match=r"\Acolumn_type_unknown\Z"):
        _columns([dict(INVENTED_map={"INVENTED_source": "INVENTED-map"})])


@given(
    st.sampled_from([0, 1]),
    st.sampled_from([1, 2, 3, 4, 5, 6]),
    st.lists(st.sampled_from(["value", "null", "absent"]), max_size=12),
)
def test_geometry_typing_is_invariant_to_row_order_and_nulls(order, kind, choices):
    value = dict(geometry=stored_geometry(kind, order))
    rows = [
        value,
        *[
            value if c == "value" else dict(geometry=None) if c == "null" else {}
            for c in choices
        ],
    ]
    columns = _columns(rows)
    assert columns == _columns(list(reversed(rows)))
    assert columns[0]["nullable"] == any(c != "value" for c in choices)
    assert columns[0]["logical_type"] == "geometry"
    assert columns[0]["srid"] == 4326
    assert schema_document(producer._columns(columns)) == columns


def setup(cache: Path) -> tuple[dict, dict]:
    """Invented inputs without a spec: the paths listing carries no hash."""
    spec = inputs(cache)
    (cache / producer.SPEC).unlink()
    listing = {
        key: dict(
            format=ref["format"],
            receipt=ref["receipt"]["path"],
            body=ref["body"]["path"],
        )
        for key, ref in spec["sources"].items()
    }
    return spec, listing


def promote(cache: Path) -> dict:
    """The lead's two steps: fill the scalars and rename the reviewed draft."""
    document = json.loads((cache / DRAFT).read_bytes())
    document["scalars"] = dict(fixture._scalars(), code_version="cd" * 20)
    assert document.pop("unresolved_columns") == []
    assert document.pop("omitted_empty_tables") == []
    dump(cache / producer.SPEC, document)
    (cache / DRAFT).unlink()
    return producer.prepare(cache)


GRAPH_RECORD = "assembly/spine_graph.json"
PLACE_PART = "places_ovt/part-00014"


def spine_inputs(cache):
    """Use the release graph writer and the separate listing and part receipts."""
    from custodian.tests.test_assembly_producers import _spine_build
    from custodian.tests.test_places_listing_parents import _listing

    from eii_custodian.publicdata.fetch.registry import load_registry
    from eii_custodian.publicdata.fetch.snapshots import read_snapshot
    from eii_custodian.publicdata.review.activity import entry_by_key
    from eii_custodian.publicdata.review.cache_fixture import write_cached

    _, listing = setup(cache)
    build = _spine_build(cache)
    part = entry_by_key(load_registry(), PLACE_PART)
    write_cached(cache, part, (cache / "places.parquet").read_bytes())
    _listing(cache, "places_ovt")
    build.entries += (part,)
    build.reviewed_selections()
    build.spine_graph()
    for key, receipt in build.receipts.items():
        held = read_snapshot(cache / receipt["key"], build.selected[key])
        listing[key] = dict(
            format="sidecar",
            receipt=held.receipt_path.relative_to(cache).as_posix(),
            body=held.path.relative_to(cache).as_posix(),
        )
    return listing


def spine_release(cache):
    listing = spine_inputs(cache)
    document = draft(cache, listing)
    # Review the types of the null edge attributes, leaving every key as drafted.
    edge_types = {
        "attr_unit": "string",
        "attr_unit_2": "string",
        "attr_value": "decimal(18,4)",
        "attr_value_2": "decimal(18,4)",
        "period": "string",
    }
    assert document["unresolved_columns"] == [
        "graph_edge." + name for name in edge_types
    ]
    edge = next(t for t in document["tables"] if t["name"] == "graph_edge")
    for column in edge["columns"]:
        if column["logical_type"] == "unresolved":
            column["logical_type"] = edge_types[column["name"]]
    document["unresolved_columns"] = []
    dump(cache / DRAFT, document)
    return listing, document, promote(cache)


def test_spine_draft_and_producer_resolve_every_row(tmp_path):
    from eii_custodian.publicdata.review.cache_fixture import read_parquet

    _, document, candidate = spine_release(tmp_path)
    assert {"places_ovt", PLACE_PART} <= document["sources"].keys()
    specs = {t["name"]: t for t in document["tables"]}
    tables = {t["name"]: t["rows"] for t in candidate["tables"]}
    for name, field, kind in (
        ("graph_node", "node_type", "place_category"),
        ("graph_edge", "edge_type", "listed_as"),
    ):
        path = f"assembly/graph/{name}.parquet"
        original = read_parquet((tmp_path / path).read_bytes())
        assert specs[name]["phase"] == "spine_graph"
        keys = specs[name]["source_keys"]
        assert keys == sorted({row["source_id"] for row in tables[name]})
        assert keys == sorted(
            row["source_id"]
            for row in tables["fact_lineage"]
            if row["table_name"] == name
        )
        assert "places_ovt" not in keys
        places = {r["source_id"] for r in tables[name] if r[field] == kind}
        assert places == {PLACE_PART}
        for before, after in zip(original, tables[name], strict=True):
            tag = before["source_id"]
            assert after["source_id"] == (PLACE_PART if tag == "places_ovt" else tag)


def graph_declarations(document):
    return {
        table["name"]: list(reversed(table["source_keys"]))
        for table in document["tables"]
        if table["phase"] == "spine_graph"
    }


def inverse_declarations(direct, chain):
    return {
        key: [table for table, keys in direct.items() if key in keys] for key in chain
    }


def test_spine_preserves_matching_declarations(tmp_path):
    listing, document, candidate = spine_release(tmp_path)
    path = tmp_path / GRAPH_RECORD
    record = json.loads(path.read_bytes())
    direct = graph_declarations(document)
    record["table_sources"] = direct
    record["source_tables"] = inverse_declarations(direct, record["source_chain"])
    dump(path, record)
    phase = producer._phase(tmp_path, "spine_graph", {})
    assert phase["table_sources"] == direct
    assert phase["source_tables"] == record["source_tables"]
    assert graph_declarations(draft(tmp_path, listing)) == direct
    assert producer.prepare(tmp_path)["tables"] == candidate["tables"]


def spine_refuses(cache, listing, message, code=None):
    from eii_core.reasons import reason

    for call, args in ((draft, (cache, listing)), (producer.prepare, (cache,))):
        with pytest.raises(ValueError, match=f"^{message}$") as error:
            call(*args)
        assert reason(error.value) == (code or message)
    assert not (cache / DRAFT).exists()


@pytest.mark.parametrize(
    "tag", ["lic_active", "lic_cancelled", "cls_isic4", "places_ovt"]
)
def test_spine_missing_chain_key(tmp_path, tag):
    listing, _, _ = spine_release(tmp_path)
    path = tmp_path / GRAPH_RECORD
    record = json.loads(path.read_bytes())
    del record["source_chain"][PLACE_PART if tag == "places_ovt" else tag]
    dump(path, record)
    spine_refuses(
        tmp_path, listing, f"producer_graph_{tag}_unresolved", "source_link_missing"
    )


def test_spine_part_must_identify_places(tmp_path):
    listing, _, _ = spine_release(tmp_path)
    path = tmp_path / GRAPH_RECORD
    record = json.loads(path.read_bytes())
    record["source_chain"][PLACE_PART]["source_id"] = "INVENTED-other"
    dump(path, record)
    spine_refuses(
        tmp_path, listing, "producer_graph_places_ovt_unresolved", "source_link_missing"
    )


def test_spine_ambiguous_even_with_exact_key(tmp_path):
    listing, _, _ = spine_release(tmp_path)
    path = tmp_path / GRAPH_RECORD
    record = json.loads(path.read_bytes())
    chain = record["source_chain"]
    chain["INVENTED-extra"] = chain["lic_active"]
    dump(path, record)
    spine_refuses(
        tmp_path, listing, "producer_graph_lic_active_ambiguous", "lineage_ambiguous"
    )


@pytest.mark.parametrize("binding", ["direct", "inverse", "duplicate"])
def test_spine_contradictory_binding(tmp_path, binding):
    listing, document, _ = spine_release(tmp_path)
    path = tmp_path / GRAPH_RECORD
    record = json.loads(path.read_bytes())
    direct = graph_declarations(document)
    if binding == "inverse":
        record["source_tables"] = inverse_declarations(direct, record["source_chain"])
        record["source_tables"][PLACE_PART].remove("graph_edge")
    else:
        record["table_sources"] = direct
        if binding == "duplicate":
            direct["graph_node"].append(PLACE_PART)
        else:
            direct["graph_node"].remove(PLACE_PART)
    dump(path, record)
    spine_refuses(tmp_path, listing, "lineage_table_mismatch")


@pytest.mark.parametrize("field", ["components", "primary"])
def test_spine_requires_exact_place_mapping(tmp_path, monkeypatch, field):
    from eii_custodian.publicdata.assembly_sources import SOURCE_COMPONENTS

    listing, _, _ = spine_release(tmp_path)
    if field == "components":
        other = frozenset({PLACE_PART, "INVENTED-part"})
        monkeypatch.setitem(SOURCE_COMPONENTS, "places_ovt", other)
    else:
        monkeypatch.setitem(producer._PRIMARY_SOURCE, "pub_place", "places_ovt")
    spine_refuses(tmp_path, listing, "source_link_mismatch")


def test_draft_passes_the_producer_spec_checks_unchanged(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    spec, listing = setup(cache)
    document = draft(cache, listing)
    assert document["scalars"] == dict(release_contract_version="release.v1")
    assert document["sources"] == spec["sources"]
    assert document["tables"] == [
        dict(
            name="pub_bank_credit",
            phase="gis_property_singles",
            columns=[
                dict(name="activity_key", logical_type="string", nullable=False),
                dict(name="period", logical_type="string", nullable=False),
                dict(name="value", logical_type="string", nullable=False),
            ],
            source_keys=["INVENTED-source"],
        )
    ]
    assert document["artefacts"] == []
    assert not (cache / producer.APPROVAL).exists()
    candidate = promote(cache)
    assert {table["name"] for table in candidate["tables"]} == {
        "pub_bank_credit",
        "source_registry",
        "fact_lineage",
    }
    assert not (cache / producer.APPROVAL).exists()


def test_draft_fills_artefacts_from_the_phase_record(tmp_path):
    from eii_custodian.release.artefacts import place_artefact

    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    body = tmp_path / "INVENTED-tiles"
    body.write_bytes(b"INVENTED-tile-extract")
    placed = place_artefact(cache, "artefacts/routing/INVENTED-contract.tar", body)
    document = draft(cache, listing)
    assert document["artefacts"] == [placed]
    candidate = promote(cache)
    assert candidate["artefacts"] == [placed]


def test_draft_refuses_a_malformed_artefacts_record(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    dump(
        cache / "assembly/artefacts.json",
        dict(
            method="public-assembly.artefacts",
            method_version="1",
            tables={},
            artefacts={},
        ),
    )
    with pytest.raises(ValueError, match=r"\Aproducer_schema_refused\Z"):
        draft(cache, listing)
    assert not (cache / DRAFT).exists()


def test_missing_receipt_is_refused(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    (cache / listing["INVENTED-source"]["receipt"]).unlink()
    with pytest.raises(ValueError, match=r"\Aproducer_receipt_missing\Z"):
        draft(cache, listing)
    assert not (cache / DRAFT).exists()


def test_body_hash_mismatch_is_refused(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    (cache / listing["INVENTED-source"]["body"]).write_bytes(b"INVENTED-changed")
    with pytest.raises(ValueError, match=r"\Aproducer_hash_mismatch\Z"):
        draft(cache, listing)
    assert not (cache / DRAFT).exists()


def test_unknown_table_is_refused(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    phase = json.loads((cache / PHASE).read_bytes())
    phase["tables"]["INVENTED_table"] = [dict(period="2026")]
    dump(cache / PHASE, phase)
    with pytest.raises(ValueError, match=r"\Aunknown_table\Z"):
        draft(cache, listing)
    assert not (cache / DRAFT).exists()


def test_existing_draft_is_never_overwritten(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    dump(cache / DRAFT, dict(INVENTED="earlier"))
    before = (cache / DRAFT).read_bytes()
    with pytest.raises(ValueError, match=r"\Aspec_draft_exists\Z"):
        draft(cache, listing)
    assert (cache / DRAFT).read_bytes() == before


def test_listing_key_absent_from_phase_records_is_refused(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    listing["INVENTED-other"] = listing["INVENTED-source"]
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        draft(cache, listing)


def test_table_source_absent_from_listing_is_refused(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, _listing = setup(cache)
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        draft(cache, {})


@pytest.mark.parametrize(
    "rows",
    [
        [dict(value=1.5)],
        [dict(value=1.5), dict(value="1")],
        [dict(value=True), dict(value="1")],
    ],
    ids=["decimal", "mixed", "bool_text"],
)
def test_untypable_column_is_refused(tmp_path, rows):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    phase = json.loads((cache / PHASE).read_bytes())
    phase["tables"]["pub_bank_credit"] = rows
    (cache / PHASE).write_text(json.dumps(phase))  # a float, as a JSON number
    with pytest.raises(ValueError, match=r"\Acolumn_type_unknown\Z"):
        draft(cache, listing)


def rewrite(cache, mutate):
    phase = json.loads((cache / PHASE).read_bytes())
    mutate(phase)
    dump(cache / PHASE, phase)


@pytest.mark.parametrize(
    "mutate",
    [
        lambda phase: phase["tables"].update(pub_bank_credit=["INVENTED-row"]),
        lambda phase: phase.update(tables=["INVENTED-table"]),
        lambda phase: phase["source_chain"].update({"INVENTED-source": "INVENTED"}),
    ],
    ids=["row-not-object", "tables-not-object", "chain-link-not-object"],
)
def test_malformed_phase_record_is_refused(tmp_path, mutate):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    rewrite(cache, mutate)
    with pytest.raises(ValueError, match=r"\Aproducer_schema_refused\Z"):
        draft(cache, listing)


def test_listing_entry_with_a_hash_is_refused(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    listing["INVENTED-source"]["sha256"] = "ab" * 32
    with pytest.raises(ValueError, match=r"\Aproducer_schema_refused\Z"):
        draft(cache, listing)


def test_phase_records_without_tables_are_refused(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    rewrite(cache, lambda phase: phase.update(tables={}))
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        draft(cache, listing)


def test_command_mode_never_writes_the_approval(tmp_path, capsys):
    from commands.main import main

    cache = tmp_path / "data/public_cache"
    _, listing = setup(cache)
    paths = tmp_path / "INVENTED-listing.json"
    paths.write_text(json.dumps(listing))
    assert main(["build-release", "--spec-draft", str(paths)], {}, tmp_path) == 0
    assert (cache / DRAFT).is_file()
    assert not (cache / producer.APPROVAL).exists()
    capsys.readouterr()
    assert main(["build-release", "--spec-draft", str(paths)], {}, tmp_path) == 4
    shown = capsys.readouterr()
    assert "spec_draft_exists" in shown.out + shown.err


_PHASES = ("frame", "gis_property_singles", "fsq")
_PUBLIC_TABLES = sorted(
    row.name
    for row in CATALOGUE
    if row.manifest_class == "public" and row.writer == "publicdata"
)
_KINDS = (
    st.booleans(),
    st.integers(-(2**31), 2**31),
    st.text(alphabet="INVETDab-", min_size=1, max_size=6).map("INVENTED-".__add__),
)


@st.composite
def typed_rows(draw):
    """One to three invented rows with consistently typed extra columns."""
    width = draw(st.integers(1, 3))
    kinds = [draw(st.sampled_from(_KINDS)) for _ in range(width)]
    rows = []
    for _ in range(draw(st.integers(1, 3))):
        row = {}
        for index, kind in enumerate(kinds):
            row["c" + str(index)] = draw(kind)
        rows.append(row)
    return rows


@st.composite
def land_price_rows(draw):
    """Invented QAR per square foot: single prices or strictly ordered bounds."""
    rows = draw(typed_rows())
    for row in rows:
        price = draw(st.integers(1, 1000))
        if draw(st.booleans()):
            row["guide_price"] = price
        else:
            row["guide_price_low"] = price
            row["guide_price_high"] = price + draw(st.integers(1, 100))
    # A single-form table must not gain an entirely null, unresolved column.
    fields = {key for row in rows for key in row if key.startswith("guide_price")}
    return [dict.fromkeys(fields) | row for row in rows]


@st.composite
def cancelled_rows(draw):
    """Invented monthly cancellations; the core computes every flag."""
    rows = draw(typed_rows())
    for row in rows:
        row.update(
            municipality_code="INVENTED-municipality",
            activity_code="INVENTED-activity",
            period=draw(st.sampled_from(C2_CALENDAR)),
            cancelled_count=draw(st.integers(0, 1000)),
        )
    return [dict(row) for row in fixture.flagged_cancellations(rows)]


_ROW_FORMS = {
    "pub_land_price": land_price_rows,
    "pub_licence_cancelled": cancelled_rows,
}


def table_form(name, phase):
    """The row strategy and the closed refusal for an excluded table/phase."""
    exclusions = {
        # Fixed primary sources cannot bind to the invented untagged chain.
        "pub_property_quarter": dict.fromkeys(_PHASES, "producer_chain_incomplete"),
        "pub_place": dict.fromkeys(_PHASES, "producer_schema_refused"),
        # The invented record names no dated-event method and no writer.
        "pub_dated_event": dict.fromkeys(_PHASES, "producer_chain_incomplete"),
        # A health row names the source of its kind; the invented row has neither.
        "pub_health_centre": dict.fromkeys(_PHASES, "producer_chain_incomplete"),
        # The frame review needs its own sources; the other phases do not.
        producer.place_review.VERIFICATION_TABLE: {
            "frame": "producer_chain_incomplete"
        },
    }
    return _ROW_FORMS.get(name, typed_rows), exclusions.get(name, {}).get(phase)


_PUBLIC = [
    name
    for name in _PUBLIC_TABLES
    if any(table_form(name, phase)[1] is None for phase in _PHASES)
]


@st.composite
def table_phase(draw, name):
    """The shared phase and row draw for one catalogue table."""
    homes = [phase for phase in _PHASES if table_form(name, phase)[1] is None]
    phase = draw(st.sampled_from(homes))
    row_form, _ = table_form(name, phase)
    return {phase: {name: draw(row_form())}}


@st.composite
def phase_sets(draw):
    """Distinct catalogue tables spread over phases, each with typed columns."""
    names = draw(
        st.lists(st.sampled_from(_PUBLIC), min_size=1, max_size=3, unique=True)
    )
    phases = {}
    for name in names:
        for phase, tables in draw(table_phase(name)).items():
            phases.setdefault(phase, {}).update(tables)
    return phases


def test_frame_place_review_without_its_own_sources_is_refused(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    chain = json.loads((cache / PHASE).read_bytes())["source_chain"]
    (cache / PHASE).unlink()
    name = producer.place_review.VERIFICATION_TABLE
    assert name in _PUBLIC
    dump(
        cache / "assembly" / "frame.json",
        dict(
            method="public-assembly.frame",
            method_version="1",
            source_chain=chain,
            table_sources={name: ["INVENTED-source"]},
            tables={name: [{"c0": False}]},
        ),
    )
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        draft(cache, listing)
    assert not (cache / DRAFT).exists()


@settings(max_examples=25, deadline=None)
@given(phase_sets())
@example(
    {
        "frame": {
            "pub_land_price": [
                {"c0": False, "guide_price_low": 1, "guide_price_high": 2}
            ]
        }
    }
)
def test_any_phase_record_set_drafts_a_spec_the_producer_accepts(phases):
    with tempfile.TemporaryDirectory(prefix="INVENTED-draft-") as folder:
        cache = Path(folder) / "INVENTED-cache"
        _, listing = setup(cache)
        chain = json.loads((cache / PHASE).read_bytes())["source_chain"]
        (cache / PHASE).unlink()
        for phase, tables in phases.items():
            dump(
                cache / "assembly" / (phase + ".json"),
                dict(
                    method="public-assembly." + phase,
                    method_version="1",
                    source_chain=chain,
                    table_sources={name: ["INVENTED-source"] for name in tables},
                    tables=tables,
                ),
            )
        document = draft(cache, listing)
        owners = {item["name"]: item["phase"] for item in document["tables"]}
        assert owners == {
            name: phase for phase, tables in phases.items() for name in tables
        }
        candidate = promote(cache)
        # D29 retains spec entries for chain checks but omits their output rows.
        assert {table["name"] for table in candidate["tables"]} == {
            *(
                name
                for name, phase in owners.items()
                if name not in producer._DEFERRED.get(phase, frozenset())
            ),
            "source_registry",
            "fact_lineage",
        }
        assert not (cache / producer.APPROVAL).exists()


@pytest.fixture(scope="module")
def drawn_forms():
    """Reuse the immutable code registry and deterministic invented samples."""
    return {}, producer.load_registry()


@pytest.mark.parametrize("name", _PUBLIC_TABLES)
@pytest.mark.parametrize("phase", _PHASES)
def test_every_public_table_phase_uses_its_drawn_form(
    name, phase, drawn_forms, monkeypatch
):
    """Catalogue coverage is exhaustive, including every named exclusion."""
    samples, registry = drawn_forms
    monkeypatch.setattr(producer, "load_registry", lambda: registry)
    row_form, refusal = table_form(name, phase)
    if row_form not in samples:
        samples[row_form] = find(
            row_form(),
            lambda _: True,
            settings=settings(database=None, derandomize=True, deadline=None),
        )
    phases = {phase: {name: samples[row_form]}}
    check = test_any_phase_record_set_drafts_a_spec_the_producer_accepts.hypothesis.inner_test
    if refusal is not None:
        with pytest.raises(ValueError, match=rf"\A{refusal}\Z"):
            check(phases)
    else:
        assert name in _PUBLIC, f"{name} / {phase}: missing from draw"
        try:
            check(phases)
        except (ValueError, AssertionError) as error:
            error.add_note(f"{name} / {phase}: {error}")
            raise


@pytest.mark.parametrize("phase", _PHASES)
def test_land_price_generic_row_is_refused_through_the_draft(phase):
    check = test_any_phase_record_set_drafts_a_spec_the_producer_accepts.hypothesis.inner_test
    with pytest.raises(ValueError, match=r"\Aguide_price_form_invalid\Z"):
        check({phase: {"pub_land_price": [{"c0": False}]}})


@pytest.mark.parametrize("phase", _PHASES)
def test_cancelled_generic_row_is_refused_through_the_draft(phase):
    check = test_any_phase_record_set_drafts_a_spec_the_producer_accepts.hypothesis.inner_test
    with pytest.raises(ValueError, match=r"\Acolumn_mismatch\Z"):
        check({phase: {"pub_licence_cancelled": [{"c0": False}]}})


@pytest.mark.parametrize("phase", _PHASES)
@pytest.mark.parametrize("form", ["bulk", "ordinary", "mixed"])
def test_draw_reaches_each_cancelled_flag_and_a_turned_flag_is_refused(phase, form):
    assert "pub_licence_cancelled" in _PUBLIC

    def contains_form(phases):
        rows = phases.get(phase, {}).get("pub_licence_cancelled", [])
        flags = {row["bulk_month"] for row in rows}
        return (
            flags == {"bulk": {True}, "ordinary": {False}, "mixed": {True, False}}[form]
        )

    phases = find(
        table_phase("pub_licence_cancelled"),
        contains_form,
        settings=settings(
            max_examples=2000, database=None, derandomize=True, deadline=None
        ),
    )
    check = test_any_phase_record_set_drafts_a_spec_the_producer_accepts.hypothesis.inner_test
    check(phases)
    row = phases[phase]["pub_licence_cancelled"][0]
    row["bulk_month"] = not row["bulk_month"]
    with pytest.raises(ValueError, match=r"\Abulk_month_mismatch\Z"):
        check(phases)


@pytest.mark.parametrize("phase", _PHASES)
@pytest.mark.parametrize("form", ["single", "range", "mixed"])
def test_draw_reaches_each_land_price_form_in_each_phase(phase, form):
    assert "pub_land_price" in _PUBLIC

    def contains_form(phases):
        rows = phases.get(phase, {}).get("pub_land_price", [])
        single = any(row.get("guide_price") is not None for row in rows)
        bounds = any(
            row.get("guide_price_low") is not None
            and row.get("guide_price_high") is not None
            for row in rows
        )
        return {"single": single, "range": bounds, "mixed": single and bounds}[form]

    try:
        phases = find(
            table_phase("pub_land_price"),
            contains_form,
            settings=settings(
                max_examples=2000, database=None, derandomize=True, deadline=None
            ),
        )
    except NoSuchExample:
        phases = None
    assert phases is not None, f"pub_land_price / {phase}: draw never reaches {form}"
    assert contains_form(phases)
    assert all(
        any(key.startswith("c") for key in row)
        for row in phases[phase]["pub_land_price"]
    )
    test_any_phase_record_set_drafts_a_spec_the_producer_accepts.hypothesis.inner_test(
        phases
    )


@pytest.mark.parametrize(
    "phase, name, deferred",
    [
        ("frame", "pub_pop_agesex_grid", True),
        ("gis_property_singles", "pub_trade_ext", True),
        ("fsq", "pub_pop_agesex_grid", False),
        ("fsq", "pub_trade_ext", False),
    ],
)
def test_deferred_tables_remain_in_the_spec_but_not_the_candidate(
    tmp_path, phase, name, deferred
):
    """The reported frame/pub_pop_agesex_grid/c0=False case and its phase boundary."""
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    rewrite(
        cache,
        lambda record: record.update(
            table_sources={name: ["INVENTED-source"]},
            method="public-assembly." + phase,
            tables={name: [dict(c0=False)]},
        ),
    )
    (cache / PHASE).rename(cache / "assembly" / (phase + ".json"))
    document = draft(cache, listing)
    assert {table["name"]: table["phase"] for table in document["tables"]} == {
        name: phase
    }
    candidate = promote(cache)
    assert {table["name"] for table in candidate["tables"]} == {
        "source_registry",
        "fact_lineage",
    } | (set() if deferred else {name})
    assert not (cache / producer.APPROVAL).exists()


def test_a_missing_phase_folder_means_no_phase_records(tmp_path):
    """Round 3c: a folder that does not exist is absent, as a file is, not missing."""
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    shutil.rmtree(cache / "assembly")
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        draft(cache, listing)
    assert not (cache / "assembly").exists()


@pytest.mark.parametrize("moment", ["after_the_check", "before_the_rename"])
def test_a_draft_that_appears_before_publication_is_never_replaced(
    tmp_path, monkeypatch, moment
):
    """Round 3d: the publication itself never replaces a draft, whatever the
    earlier absence check said; the draft that appeared is left untouched."""
    from eii_custodian.release import pinned, spec_draft

    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    planted: list[bytes] = []

    def plant() -> None:
        if not planted:
            dump(cache / DRAFT, dict(INVENTED="appeared"))
            planted.append((cache / DRAFT).read_bytes())

    if moment == "after_the_check":
        document = spec_draft._document

        def late(*args):
            result = document(*args)
            plant()
            return result

        monkeypatch.setattr(spec_draft, "_document", late)
    else:
        rename = pinned._renameat2

        def late_rename(*args):
            plant()
            return rename(*args)

        monkeypatch.setattr(pinned, "_renameat2", late_rename)
    with pytest.raises(ValueError, match=r"\Aspec_draft_exists\Z"):
        draft(cache, listing)
    assert len(planted) == 1
    assert (cache / DRAFT).read_bytes() == planted[0]
    assert [p.name for p in (cache / DRAFT).parent.iterdir()] == [Path(DRAFT).name]


def test_an_existing_leaf_without_an_exists_reason_keeps_the_path_refusal(
    tmp_path, monkeypatch
):
    """Round 3d: only a caller that names an ``exists`` reason gets it; any other
    publication meeting an existing leaf keeps ``producer_path_refused``."""
    from eii_custodian.release import pinned

    cache = tmp_path / "INVENTED-cache"
    cache.mkdir()

    def exists(*args):
        raise FileExistsError(17, "INVENTED")

    monkeypatch.setattr(pinned, "_renameat2", exists)
    with pytest.raises(ValueError, match=r"\Aproducer_path_refused\Z"):
        producer._write(cache, "review/INVENTED.json", dict(INVENTED=1))
    with pytest.raises(ValueError, match=r"\Aspec_draft_exists\Z"):
        producer._write(cache, "review/INVENTED.json", {}, exists="spec_draft_exists")
    assert not (cache / "review" / "INVENTED.json").exists()


def test_a_symlinked_draft_is_a_path_refusal(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    target = tmp_path / "INVENTED-existing"
    target.write_bytes(b"INVENTED-unchanged")
    (cache / DRAFT).symlink_to(target)
    with pytest.raises(ValueError, match=r"\Aassembly_output_invalid\Z"):
        draft(cache, listing)
    assert (cache / DRAFT).is_symlink()
    assert target.read_bytes() == b"INVENTED-unchanged"


def test_a_folder_at_the_draft_path_is_a_path_refusal(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    (cache / DRAFT).mkdir()
    with pytest.raises(ValueError, match=r"\Aproducer_path_refused\Z"):
        draft(cache, listing)
    assert (cache / DRAFT).is_dir()
    assert list((cache / DRAFT).iterdir()) == []


def test_an_incomplete_listing_precedes_the_existing_draft_refusal(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    draft(cache, listing)
    before = (cache / DRAFT).read_bytes()
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        draft(cache, {})
    assert (cache / DRAFT).read_bytes() == before


def heights_inputs(cache: Path) -> dict[str, str]:
    """Invented heights files beside ``cache`` and their built phase record."""
    import hashlib

    bodies = {
        "assets/heights/heights.json": b"[]\n",
        "assets/heights/manifest.heights.json": b'{"card": "C47"}\n',
        "assets/buildings/buildings.geojson": b'{"features": []}\n',
        "assets/buildings/manifest.buildings.json": b'{"source_chain": {}}\n',
    }
    digests = {}
    for name, body in bodies.items():
        (cache.parent / name).parent.mkdir(parents=True, exist_ok=True)
        (cache.parent / name).write_bytes(body)
        digests[name] = hashlib.sha256(body).hexdigest()
    dump(
        cache / "assembly/heights.json",
        dict(
            state="built",
            files={
                name.rsplit("/", 1)[1]: digests[name]
                for name in bodies
                if name.startswith("assets/heights/")
            },
            building_files={
                name: digests[name]
                for name in bodies
                if name.startswith("assets/buildings/")
            },
        ),
    )
    return digests


def test_a_built_heights_record_is_staged_as_the_drafts_artefacts(tmp_path):
    """S3-T16: the recorded heights files become bound release artefacts."""
    cache = tmp_path / "INVENTED-cache"
    _spec, listing = setup(cache)
    digests = heights_inputs(cache)
    pin = digests["assets/heights/manifest.heights.json"]
    document = draft(cache, listing)
    expected = sorted(
        [
            dict(path="artefacts/heights/" + pin + ".json", sha256=pin),
            *(
                dict(path="artefacts/heights/" + name.rsplit("/", 1)[1], sha256=digest)
                for name, digest in digests.items()
                if not name.endswith("manifest.heights.json")
            ),
        ],
        key=lambda ref: ref["path"],
    )
    assert document["artefacts"] == expected
    assert promote(cache)["artefacts"] == expected
    # Decision 0096: the heights files entered through the single writer's
    # phase record, which the draft copies.
    record = json.loads((cache / "assembly/artefacts.json").read_bytes())
    assert record["artefacts"] == expected


def test_a_refused_heights_record_writes_no_draft(tmp_path):
    """S3-T16: a heights refusal is the draft's refusal, and no draft is written."""
    cache = tmp_path / "INVENTED-cache"
    _spec, listing = setup(cache)
    heights_inputs(cache)
    (tmp_path / "assets/heights/heights.json").write_bytes(b"[1]\n")
    with pytest.raises(ValueError, match=r"\Aassembly_heights_incomplete\Z"):
        draft(cache, listing)
    assert not (cache / DRAFT).exists()


@pytest.mark.parametrize("tail", [[], [dict(caveat_keys=None)], [{}]])
@pytest.mark.parametrize(
    "caveats", [[], ["INVENTED-caveat"], ["INVENTED-a", "INVENTED-a"]]
)
def test_stored_caveat_lists_are_not_drafted(tail, caveats):
    rows = [dict(value="INVENTED", caveat_keys=caveats), *tail]
    assert _columns(rows) == [
        dict(name="value", logical_type="string", nullable=bool(tail))
    ]


@pytest.mark.parametrize("name", ["caveat_keys", "INVENTED-other"])
@pytest.mark.parametrize("hostile", [{"toString": None}, 7, None, []])
def test_list_with_a_non_string_leaf_is_refused(name, hostile):
    with pytest.raises(ValueError, match=r"\Acolumn_type_unknown\Z"):
        _columns([{name: [hostile]}])


@pytest.mark.parametrize("value", [[], ["INVENTED-caveat"]])
def test_other_stored_list_columns_are_refused(value):
    with pytest.raises(ValueError, match=r"\Acolumn_type_unknown\Z"):
        _columns([dict(INVENTED_other=value)])


@pytest.mark.parametrize(
    "values", [[None], [None, None], [None, "INVENTED"], [None, True], [None, 7]]
)
def test_null_columns_are_unresolved_only_without_a_non_null_value(values):
    expected = {str: "string", bool: "bool", int: "int"}.get(
        type(values[-1]), "unresolved"
    )
    rows = [dict(value=value) for value in values] + [{}]
    assert _columns(rows) == [dict(name="value", logical_type=expected, nullable=True)]


def test_unresolved_columns_are_reported_in_sorted_order(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    rewrite(
        cache,
        lambda phase: phase["tables"].update(
            pub_health_centre=[dict(period=None)],
            pub_bank_credit=[dict(unit=None, value="INVENTED", period=None), {}],
        ),
    )
    rewrite(
        cache,
        lambda phase: phase["table_sources"].update(
            pub_health_centre=["INVENTED-source"]
        ),
    )
    document = draft(cache, listing)
    assert document["unresolved_columns"] == [
        "pub_bank_credit.period",
        "pub_bank_credit.unit",
        "pub_health_centre.period",
    ]
    assert document["omitted_empty_tables"] == []
    for table in document["tables"]:
        for column in table["columns"]:
            if table["name"] + "." + column["name"] in document["unresolved_columns"]:
                assert column == dict(
                    name=column["name"], logical_type="unresolved", nullable=True
                )


def test_empty_tables_are_omitted_and_reported_in_sorted_order(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    rewrite(
        cache,
        lambda phase: phase["tables"].update(pub_trade_wr=[], pub_health_centre=[]),
    )
    rewrite(
        cache,
        lambda phase: phase["table_sources"].update(
            pub_trade_wr=["INVENTED-source"], pub_health_centre=["INVENTED-source"]
        ),
    )
    document = draft(cache, listing)
    assert [table["name"] for table in document["tables"]] == ["pub_bank_credit"]
    assert document["omitted_empty_tables"] == [
        dict(name=name, phase="gis_property_singles", source_keys=["INVENTED-source"])
        for name in ("pub_health_centre", "pub_trade_wr")
    ]
    assert document["unresolved_columns"] == []


@given(
    st.lists(
        st.one_of(st.none(), st.lists(st.text(), max_size=5)), min_size=1, max_size=10
    )
)
@example([[]])
@example([None])
@example([["INVENTED-a", "INVENTED-a"], None, []])
def test_caveat_drafting_preserves_the_projection_and_row_order_invariant(values):
    rows = [dict(value="INVENTED", caveat_keys=value) for value in values] + [{}]
    columns = _columns(rows)
    assert columns == _columns(list(reversed(rows)))
    assert columns[0] == dict(name="value", logical_type="string", nullable=True)
    if all(value is None for value in values):
        assert columns[1:] == [
            dict(name="caveat_keys", logical_type="unresolved", nullable=True)
        ]
    else:
        assert columns[1:] == []


@pytest.mark.parametrize(
    "value, logical", [("INVENTED", "string"), (True, "bool"), (7, "int")]
)
def test_scalar_caveat_columns_are_drafted_without_projection(value, logical):
    assert _columns([dict(caveat_keys=value)]) == [
        dict(name="caveat_keys", logical_type=logical, nullable=False)
    ]


@pytest.mark.parametrize("value", ["INVENTED", 7, True, {"toString": None}])
def test_a_caveat_list_mixed_with_a_non_list_is_refused(value):
    with pytest.raises(ValueError, match=r"\Acolumn_type_unknown\Z"):
        _columns([dict(caveat_keys=["INVENTED"]), dict(caveat_keys=value)])


def test_a_draft_with_only_empty_tables_still_reports_the_omission(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    rewrite(cache, lambda phase: phase.update(tables=dict(pub_trade_wr=[])))
    rewrite(
        cache,
        lambda phase: phase["table_sources"].update(pub_trade_wr=["INVENTED-source"]),
    )
    document = draft(cache, listing)
    assert document["tables"] == []
    assert document["omitted_empty_tables"] == [
        dict(
            name="pub_trade_wr",
            phase="gis_property_singles",
            source_keys=["INVENTED-source"],
        )
    ]
    assert document["unresolved_columns"] == []


@pytest.mark.parametrize(
    "earlier, later", [([dict(value=None)], []), ([], [dict(value="INVENTED")])]
)
def test_only_the_owning_phase_contributes_review_metadata(tmp_path, earlier, later):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    phase = json.loads((cache / PHASE).read_bytes())
    dump(
        cache / "assembly/frame.json",
        dict(
            phase,
            method="public-assembly.frame",
            tables=dict(gazetteer=earlier),
            table_sources=dict(gazetteer=["INVENTED-source"]),
        ),
    )
    rewrite(cache, lambda phase: phase.update(tables=dict(gazetteer=later)))
    rewrite(
        cache,
        lambda phase: phase["table_sources"].update(gazetteer=["INVENTED-source"]),
    )
    document = draft(cache, listing)
    assert document["unresolved_columns"] == []
    assert document["omitted_empty_tables"] == (
        []
        if later
        else [
            dict(
                name="gazetteer",
                phase="gis_property_singles",
                source_keys=["INVENTED-source"],
            )
        ]
    )
    assert [table["name"] for table in document["tables"]] == (
        ["gazetteer"] if later else []
    )


@pytest.mark.parametrize("binding", ["table_sources", "source_tables", "source_chain"])
def test_empty_table_retains_exact_keys_helper_binding(tmp_path, binding):
    from unittest.mock import patch

    from eii_custodian.release import spec_draft

    data = dict(
        method="public-assembly.additions",
        method_version="1",
        tables=dict(pub_trade_wr=[]),
    )
    data[binding] = (
        dict(pub_trade_wr=["INVENTED-b", "INVENTED-a"])
        if binding == "table_sources"
        else {"INVENTED-b": ["pub_trade_wr"], "INVENTED-a": ["pub_trade_wr"]}
    )
    if binding == "source_chain":
        data["table_sources"] = dict(pub_trade_wr=["INVENTED-b", "INVENTED-a"])
    with (
        patch.object(
            spec_draft,
            "_phase",
            side_effect=lambda cache, phase, files: (
                data if phase == "additions" else None
            ),
        ),
        patch.object(
            spec_draft, "_sources", return_value={"INVENTED-a": {}, "INVENTED-b": {}}
        ),
        patch.object(spec_draft, "stage_heights"),
    ):
        first = spec_draft._document(tmp_path, {})
        assert first["omitted_empty_tables"] == [
            dict(
                name="pub_trade_wr",
                phase="additions",
                source_keys=spec_draft._keys("pub_trade_wr", data),
            )
        ]
        if binding == "table_sources":
            data[binding]["pub_trade_wr"] = ["INVENTED-a"]
            assert spec_draft._document(tmp_path, {}) != first


def test_empty_table_unknown_owning_phase_is_refused(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    rewrite(cache, lambda phase: phase["tables"].update(pub_trade_wr=[]))
    rewrite(cache, lambda phase: phase.update(method="public-assembly.INVENTED"))
    with pytest.raises(ValueError, match=r"\Aproducer_schema_refused\Z"):
        draft(cache, listing)
    assert not (cache / DRAFT).exists()


def test_empty_table_without_keys_is_refused(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    rewrite(cache, lambda phase: phase["tables"].update(pub_trade_wr=[]))
    rewrite(cache, lambda phase: phase["table_sources"].update(pub_trade_wr=[]))
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        draft(cache, listing)
    assert not (cache / DRAFT).exists()


def test_empty_table_key_absent_from_listing_is_refused(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    rewrite(cache, lambda phase: phase["tables"].update(pub_trade_wr=[]))
    rewrite(
        cache,
        lambda phase: phase["table_sources"].update(pub_trade_wr=["INVENTED-missing"]),
    )
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        draft(cache, listing)
    assert not (cache / DRAFT).exists()


def test_empty_table_duplicate_keys_are_refused(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    rewrite(cache, lambda phase: phase["tables"].update(pub_trade_wr=[]))
    rewrite(
        cache,
        lambda phase: phase["table_sources"].update(
            pub_trade_wr=["INVENTED-source"] * 2
        ),
    )
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        draft(cache, listing)
    assert not (cache / DRAFT).exists()


def test_empty_table_unknown_method_version_is_refused(tmp_path):
    cache = tmp_path / "INVENTED-cache"
    _, listing = setup(cache)
    rewrite(cache, lambda phase: phase["tables"].update(pub_trade_wr=[]))
    rewrite(cache, lambda phase: phase.update(method_version="INVENTED"))
    with pytest.raises(ValueError, match=r"\Aproducer_schema_refused\Z"):
        draft(cache, listing)
    assert not (cache / DRAFT).exists()


def _health_listing(cache: Path) -> dict:
    """The health pair on its whole way, then the lead's listing without a spec.

    Both keys list the one receipt and the one held body: the areas are read
    from the body of the centres.
    """
    spec = json.loads((cache / producer.SPEC).read_bytes())
    (cache / producer.SPEC).unlink()
    return {
        key: dict(
            format=ref["format"],
            receipt=ref["receipt"]["path"],
            body=ref["body"]["path"],
        )
        for key, ref in spec["sources"].items()
    }


def test_a_held_layer_drafts_the_one_reference_of_its_holder(tmp_path):
    health._whole_way(tmp_path)
    document = draft(tmp_path, _health_listing(tmp_path))
    sources = document["sources"]
    assert set(sources) == {health.CENTRES, health.AREAS}
    assert sources[health.AREAS] == sources[health.CENTRES]


@pytest.mark.parametrize("key", [health.AREAS, health.CENTRES])
def test_a_second_receipt_of_a_held_body_is_refused_by_the_draft(tmp_path, key):
    """The draft refuses what the producer refuses, through the same function."""
    _, snapshot = health._whole_way(tmp_path)
    listing = _health_listing(tmp_path)
    second = health._second_receipt(
        tmp_path, snapshot.sha256, "second.meta.json", terms_read_on="2026-12-01"
    )
    listing[key] = dict(listing[key], receipt=second["receipt"]["path"])
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        draft(tmp_path, listing)
    assert not (tmp_path / DRAFT).exists()


@pytest.mark.parametrize("field", health._OTHER_TERMS)
def test_the_draft_checks_the_shared_receipt_against_the_recorded_terms(
    tmp_path, field
):
    health._replace_pair_receipt(tmp_path, field)
    listing = _health_listing(tmp_path)
    assert listing[health.AREAS] == listing[health.CENTRES]
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        draft(tmp_path, listing)
    assert not (tmp_path / DRAFT).exists()


@pytest.mark.parametrize("key", [health.CENTRES, health.AREAS])
@pytest.mark.parametrize("field", health._OTHER_TERMS)
def test_the_draft_needs_both_recorded_terms_for_each_held_source(tmp_path, key, field):
    health._whole_way(tmp_path)
    listing = _health_listing(tmp_path)
    rewrite(tmp_path, lambda phase: phase["source_chain"][key].pop(field))
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        draft(tmp_path, listing)
    assert not (tmp_path / DRAFT).exists()


def test_a_later_phase_cannot_hide_different_recorded_terms(tmp_path):
    health._whole_way(tmp_path)
    listing = _health_listing(tmp_path)
    chain = json.loads((tmp_path / PHASE).read_bytes())["source_chain"]
    dump(
        tmp_path / "assembly/fsq.json",
        dict(
            method="public-assembly.fsq",
            method_version="1",
            tables={},
            source_chain=chain,
        ),
    )
    rewrite(
        tmp_path,
        lambda phase: phase["source_chain"][health.CENTRES].update(
            terms_words="INVENTED other terms"
        ),
    )
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        draft(tmp_path, listing)
    assert not (tmp_path / DRAFT).exists()


def test_an_ordinary_source_without_recorded_terms_drafts_and_prepares(tmp_path):
    spec, listing = setup(tmp_path)

    def remove_terms(phase):
        link = phase["source_chain"]["INVENTED-source"]
        del link["terms_words"], link["terms_read_on"]

    rewrite(tmp_path, remove_terms)
    assert health._outcome(lambda: draft(tmp_path, listing)) == ("", "")
    assert json.loads((tmp_path / DRAFT).read_bytes())["sources"] == spec["sources"]
    assert promote(tmp_path)["sources"][0]["source_id"] == "INVENTED-source"


def test_the_areas_without_the_centres_are_refused_by_the_draft(tmp_path):
    health._whole_way(tmp_path)
    health._one_source(tmp_path, health.AREAS, row=1)
    listing = _health_listing(tmp_path)
    assert set(listing) == {health.AREAS}
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        draft(tmp_path, listing)
    assert not (tmp_path / DRAFT).exists()
