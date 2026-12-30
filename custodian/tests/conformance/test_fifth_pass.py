"""Fifth-pass plants. Each break is one defect; the paired value is accepted."""

import json
from pathlib import Path

import pytest
from builders import write_parquet, write_release
from custodian.tests.repository_root import repository_root
from release_builders import finish_manifest
from test_fifth_specimen import COMPANY_A, COMPANY_B, _protected_tables, _row

from eii_custodian.conformance.models import ReleaseDependencies
from eii_custodian.conformance.release import check_release
from eii_custodian.conformance.release_bind import registry_rows
from eii_custodian.conformance.release_parse import parse_release_contract
from eii_custodian.conformance.release_pass import (
    REQUIRED_ARTEFACTS,
    structural_rules,
)
from eii_custodian.conformance.release_tables import REGISTRY
from eii_custodian.conformance.schema_check import value_defect
from eii_custodian.conformance.tally import Tally

DOCUMENT = repository_root(Path(__file__).parent) / "docs" / "03_DATA_CONTRACTS.md"
DEPS = ReleaseDependencies(register_numbers=frozenset({COMPANY_A, COMPANY_B}))


def _reasons(rows_of: dict[str, tuple[dict[str, str], ...]]) -> set[str]:
    tally = Tally()
    for name, rows in rows_of.items():
        registry_rows(name, rows, tally)
    return {entry.reason for entry in tally.entries()}


def _one(name: str, **overrides: str) -> set[str]:
    return _reasons({name: (_row(name, **overrides),)})


def test_geometry_wkb_and_a_bare_blob_are_distinguished(tmp_path: Path) -> None:
    """GeoParquet 1.1 WKB passes; bad bytes and a bare blob are refused."""
    from release_builders import column_types

    columns = tuple(column.name for column in REGISTRY["grid_cell"].columns)
    good = [_row("grid_cell")]
    release = write_release(tmp_path / "good", "public_only", {"grid_cell": good})
    assert "WKB_INVALID" not in _release_reasons(release)
    assert "PARQUET_TYPE" not in _release_reasons(release)
    bad_dir = tmp_path / "bad"
    (bad_dir / "tables").mkdir(parents=True)
    write_parquet(
        bad_dir / "tables" / "grid_cell.parquet",
        columns,
        [_row("grid_cell", geometry="RAW:ffff")],
        column_types("grid_cell", columns, [_row("grid_cell", geometry="RAW:ffff")]),
    )
    _manifest(bad_dir, "grid_cell")
    assert "WKB_INVALID" in _release_reasons(bad_dir)
    bare = write_release(tmp_path / "bare", "public_only", {"grid_cell": good})
    path = bare / "tables" / "grid_cell.parquet"
    from eii_custodian.conformance.readers import read_parquet_table, sha256_file
    from eii_custodian.conformance.release_bind import file_schema_sha256

    write_parquet(
        path, columns, good, column_types("grid_cell", columns, good), geoparquet=False
    )
    header, _bare_rows, physical = read_parquet_table(path)
    document = json.loads((bare / "manifest.json").read_text(encoding="utf-8"))
    for item in document["tables"]:
        if item["name"] == "grid_cell":
            item["sha256"] = sha256_file(path)
            item["schema_sha256"] = file_schema_sha256("grid_cell", header, physical)
    finish_manifest(document)
    (bare / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    assert "PARQUET_TYPE" in _release_reasons(bare)


def test_a_published_flow_split_may_have_a_null_reason_code() -> None:
    """The published code is null, as on presence_split. A code on it is refused."""
    published = _one(
        "flow_split",
        status="published",
        count="1",
        suppression_reason_code="",
        split_value="15-24",
    )
    assert "NULL_COLUMN" not in published
    from eii_custodian.conformance.release import _splits

    tally = Tally()
    _splits(
        (
            _row(
                "flow_split",
                status="published",
                count="1",
                suppression_reason_code="BELOW_PANEL_MINIMUM",
                split_value="15-24",
            ),
        ),
        tally,
        ("origin_unit_id", "destination_unit_id"),
        {},
    )
    assert "PUBLISHED_HAS_CODE" in {entry.reason for entry in tally.entries()}


def test_property_quarter_nulls_follow_the_row_kind() -> None:
    """A column of the other kind of row is null, in both directions."""
    common = {"period": "2026-Q1", "deal_count": "1", "deal_value": "1"}
    unit_row = _one(
        "pub_property_quarter",
        unit_type="villa",
        price_basis="per_unit",
        land_deal_count="",
        median_price="",
        **common,
    )
    assert "NULL_IFF" not in unit_row
    assert "NULL_WHEN" not in unit_row
    all_row = _one(
        "pub_property_quarter",
        unit_type="all",
        price_basis="",
        land_deal_count="1",
        median_price="",
        median_price_per_ft2="",
        **common,
    )
    assert "NULL_IFF" not in all_row
    filled = _one(
        "pub_property_quarter",
        unit_type="all",
        price_basis="per_unit",
        land_deal_count="1",
        **common,
    )
    assert "NULL_IFF" in filled


def test_release_unit_nulls_follow_unit_kind() -> None:
    cell = _one(
        "release_unit",
        unit_kind="cell",
        resolution="9",
        municipality_code="M-ALPHA",
        status="published",
    )
    assert "NULL_IFF" not in cell
    blank = _one(
        "release_unit",
        unit_kind="cell",
        resolution="",
        municipality_code="",
        status="published",
    )
    assert "NULL_IFF" in blank
    national = _one(
        "release_unit",
        unit_kind="national",
        resolution="",
        municipality_code="",
        status="published",
    )
    assert "NULL_IFF" not in national


def test_zone_type_area_type_is_null_exactly_when_untyped() -> None:
    typed = _one("zone_type", type_status="typed", area_type="1")
    assert "NULL_IFF" not in typed
    missing = _one("zone_type", type_status="typed", area_type="")
    assert "NULL_IFF" in missing
    feature = _one("zone_type", type_status="feature_missing", area_type="")
    assert "NULL_IFF" not in feature


def test_each_pattern_refuses_one_break_and_accepts_a_match() -> None:
    cases = (
        ("road_link", "link_id", "road-1", "rl:0000001"),
        ("month_change", "period", "2026-01", "2026-01/2026-02"),
        ("traffic_hourly", "volume_band", "vb0", "vb1"),
        ("pub_licence_cancelled", "period", "2026-1", "2026-01"),
        ("pub_zone_utility", "period", "2026-01", "2026"),
        ("pub_property_quarter", "period", "2026-01", "2026-Q1"),
        ("fdi_projects", "project_key", "fdi_xyz", "fdi_" + "ab" * 8),
        ("fdi_projects", "announced", "January", "2026-01-15"),
        ("access_score_grid", "grid_key", "grid", "wp_00001_00002"),
        ("graph_node", "node_id", "Bad", "activity_class:alpha"),
        ("fact_lineage", "lineage_id", "lin-", "lin_alpha"),
        ("fact_lineage", "transform", "build", "module.function@1"),
        ("source_registry", "public_splits", "gender", "sex"),
    )
    valid = {(name, column): good for name, column, _bad, good in cases}
    for name, column, bad, good in cases:
        base = {
            other: sample
            for (table, other), sample in valid.items()
            if table == name and other != column
        }
        assert "PATTERN" in _one(name, **base, **{column: bad}), column
        assert "PATTERN" not in _one(name, **base, **{column: good}), column


def test_open_public_columns_and_names(tmp_path: Path) -> None:
    """A further protected name, a nested type, a person name, and a benign note."""
    base = _row(
        "pub_register_company",
        registration_number=COMPANY_A,
        source_id="src-alpha",
    )
    protected = write_release(
        tmp_path / "protected-name",
        "public_only",
        {"pub_register_company": [{**base, "employee_count": "1"}]},
    )
    assert "PROTECTED_COLUMN" in _release_reasons(protected)
    named = write_release(
        tmp_path / "person",
        "public_only",
        {"pub_register_company": [{**base, "owner_name": "alpha"}]},
    )
    assert "PERSON_NAME" in _release_reasons(named)
    sex = write_release(
        tmp_path / "sex",
        "public_only",
        {"pub_register_company": [{**base, "owner_sex": "alpha"}]},
    )
    assert "NAME_PART" in _release_reasons(sex)
    forbidden = write_release(
        tmp_path / "file",
        "public_only",
        {"pub_register_company": [{**base, "Person_ID": "alpha"}]},
    )
    assert "FORBIDDEN_NAME" in _release_reasons(forbidden)
    note = write_release(
        tmp_path / "note",
        "public_only",
        {"pub_register_company": [{**base, "brochure_note": "alpha"}]},
        complete=True,
    )
    assert _release_reasons(note) == set()


def test_a_withheld_unit_needs_a_code_and_access_uses_the_panel_code() -> None:
    withheld = _one(
        "release_unit",
        status="withheld",
        suppression_reason_code="",
        unit_kind="cell",
        resolution="9",
        municipality_code="M-ALPHA",
    )
    assert "WITHHELD_NEEDS_CODE" in withheld
    coded = _one(
        "release_unit",
        status="withheld",
        suppression_reason_code="EMPLOYER_DOMINANCE",
        unit_kind="cell",
        resolution="9",
        municipality_code="M-ALPHA",
    )
    assert "WITHHELD_NEEDS_CODE" not in coded
    assert "REASON_CODE" not in coded
    prose = _one(
        "release_unit",
        status="withheld",
        suppression_reason_code="earners=3",
        unit_kind="cell",
        resolution="9",
        municipality_code="M-ALPHA",
    )
    assert "REASON_CODE" in prose


def test_lineage_of_a_protected_table_is_not_public() -> None:
    tally = Tally()
    structural_rules(
        "public_only",
        {
            "fact_lineage": (
                _row(
                    "fact_lineage",
                    lineage_id="lin_alpha",
                    table_name="resident_pay",
                    input_class="public",
                    transform="module.function@1",
                    partition_id="px_base",
                    measure="net",
                    breakdown="none",
                    family_role="single",
                ),
            )
        },
        {"artefacts": [], "sources": []},
        {},
        DEPS,
        tally,
    )
    reasons = {entry.reason for entry in tally.entries()}
    assert "LINEAGE_CLASS" in reasons
    tally = Tally()
    structural_rules(
        "public_only",
        {
            "fact_lineage": (
                _row(
                    "fact_lineage",
                    lineage_id="lin_alpha",
                    table_name="resident_pay",
                    input_class="synthetic",
                    transform="module.function@1",
                    partition_id="px_base",
                    measure="net",
                    breakdown="none",
                    family_role="single",
                ),
            )
        },
        {"artefacts": [], "sources": []},
        {},
        DEPS,
        tally,
    )
    assert "LINEAGE_CLASS" not in {entry.reason for entry in tally.entries()}
    assert "LINEAGE_FORM" not in {entry.reason for entry in tally.entries()}


def test_source_sha_and_date_and_a_manifest_prefix(tmp_path: Path) -> None:
    release = write_release(tmp_path / "src", "public_only", {}, complete=True)
    document = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    document["sources"] = [
        {
            "source_id": "src-alpha",
            "url": "https://example.invalid/alpha",
            "licence": "stand-in",
            "retrieved_on": "2026-02-31",
            "sha256": "AB" * 32,
            "publisher": "stand-in publisher",
            "title": "stand-in dataset",
            "licence_basis": "owner_decision",
        }
    ]
    finish_manifest(document)
    (release / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    reasons = _release_reasons(release)
    assert "SOURCE_SHA" in reasons
    assert "SOURCE_DATE" in reasons
    document["sources"][0]["retrieved_on"] = "2026-01-31"
    document["sources"][0]["sha256"] = "ab" * 32
    document["build_id"] = "SYN-E-ALPHA"
    finish_manifest(document)
    (release / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    reasons = _release_reasons(release)
    assert "SOURCE_SHA" not in reasons
    assert "SOURCE_DATE" not in reasons
    assert "IDENTIFIER_IN_RELEASE" in reasons


def test_a_protected_release_names_only_the_section_8_artefacts(tmp_path: Path) -> None:
    release = write_release(
        tmp_path / "art",
        "protected",
        _protected_tables(),
        window_period="2026-01/2026-02",
        complete=True,
    )
    document = json.loads((release / "manifest.json").read_text(encoding="utf-8"))
    document["artefacts"] = [
        item for item in document["artefacts"] if item["path"] != REQUIRED_ARTEFACTS[0]
    ]
    document["artefacts"].append({"path": "artefacts/note.txt", "sha256": "ab" * 32})
    finish_manifest(document)
    (release / "manifest.json").write_text(json.dumps(document), encoding="utf-8")
    reasons = _release_reasons(release, DEPS)
    assert "ARTEFACT_MISSING" in reasons
    assert "ARTEFACT_PATH" in reasons


def test_graph_columns_come_from_section_10_and_citations_exist() -> None:
    text = DOCUMENT.read_text(encoding="utf-8")
    parsed = parse_release_contract(text)
    node = {column["name"]: column for column in parsed["graph_node"]["columns"]}
    edge = {column["name"]: column for column in parsed["graph_edge"]["columns"]}
    assert "activity_class" in node["node_type"]["closed"]
    assert node["provenance"]["closed"] == ["public", "lineage"]
    assert edge["basis"]["closed"] == [
        "official",
        "computed",
        "editorial_reviewed",
        "lineage",
    ]
    assert edge["source_id"]["null"] == "never"
    assert parsed["release_manifest"]["parquet_catalogue"] is False
    for table in parsed.values():
        for column in table["columns"]:
            cite = column["inherited_from"]
            if not cite:
                continue
            assert cite.startswith("7.3 ")
            place = cite.removeprefix("7.3 ")
            if "." in place:
                table_name, column_name = place.split(".", 1)
                assert f"`{table_name}`" in text
                assert f"`{column_name}`" in text
            else:
                assert "Every Public table also has" in text
                assert "`source_id`" in text


def test_hand_written_expectations_match_the_parser() -> None:
    """Two tables of each class, from the words of document 03, not from the snapshot."""
    parsed = parse_release_contract(DOCUMENT.read_text(encoding="utf-8"))
    expect = {
        "grid_cell": ("geometry", "never"),
        "release_unit": ("unit_kind", "never"),
        "resident_pay": ("measure", "never"),
        "outlet_register": ("size_band", "never"),
        "presence_count": ("status", "never"),
        "access_score": ("provenance", "never"),
        "zone_type": ("area_type", "nullable"),
        "pub_property_quarter": ("price_basis", "nullable"),
        "graph_node": ("node_type", "never"),
        "graph_edge": ("edge_type", "never"),
        "fact_lineage": ("input_class", "never"),
        "source_registry": ("public_splits", "nullable"),
        "suppression_reason": ("code", "never"),
        "rules_version": ("parameter_set", "never"),
    }
    for name, (column_name, null) in expect.items():
        columns = {column["name"]: column for column in parsed[name]["columns"]}
        assert columns[column_name]["null"] == null


def test_a_fractional_timestamp_is_a_real_timestamp() -> None:
    schema = {
        "type": "string",
        "pattern": "^[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\\.[0-9]{1,6})?Z$",
        "format": "timestamp",
    }
    assert value_defect(schema, "2026-01-31T23:59:59.123456Z") is None
    assert value_defect(schema, "2026-01-31T23:59:59Z") is None
    assert value_defect(schema, "2026-01-31T23:59:59.1234567Z") == "pattern"


def _manifest(directory: Path, name: str) -> None:
    path = directory / "tables" / f"{name}.parquet"
    payload = path.read_bytes()
    document = {
        "release_kind": "public_only",
        "release_id": "ab" * 32,
        "release_contract_version": "release.v1",
        "build_id": "stand-in-build",
        "built_at": "2026-01-31T00:00:00Z",
        "code_version": "cd" * 20,
        "rules_version_id": "stand-in-rules",
        "engine_versions": {
            "duckdb": "2.0.0",
            "postgis_target": "3",
            "python": "3.11",
        },
        "tables": [
            {
                "name": name,
                "file": f"tables/{name}.parquet",
                "provenance_class": "frame",
                "sha256": __import__("hashlib").sha256(payload).hexdigest(),
                "row_count": 1,
                "schema_sha256": "00" * 32,
                "grain": "stand-in",
            }
        ],
        "sources": [],
        "artefacts": [],
    }
    finish_manifest(document)
    (directory / "manifest.json").write_text(json.dumps(document), encoding="utf-8")


def test_a_pending_row_beside_a_reviewed_row_is_not_a_refusal(tmp_path: Path) -> None:
    """Occupation and activity: a pending row of a reviewed raw text refuses nothing."""
    from builders import employment_row, write_bundle
    from feed_builders import occupation_map
    from test_contract_plants import _reasons
    from test_fourth_pass import _deps, _employment

    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row()]},
    )
    pending_only = occupation_map(
        tmp_path / "pending.csv",
        (("stand in title", "1111", "pending", ""),),
    )
    report = _employment(
        bundle,
        tmp_path,
        _deps(
            occupation_map=pending_only,
            occupation_release=(("stand in title", "1"),),
        ),
    )
    assert "UNREVIEWED_MAPPING" in _reasons(report)
    both = occupation_map(
        tmp_path / "both.csv",
        (
            ("stand in title", "1111", "mapped", "2026-01-15"),
            ("stand in title", "1111", "pending", ""),
        ),
    )
    report = _employment(
        bundle,
        tmp_path,
        _deps(occupation_map=both, occupation_release=(("stand in title", "1"),)),
    )
    assert "UNREVIEWED_MAPPING" not in _reasons(report)


def test_a_pending_activity_row_beside_a_reviewed_row_is_not_a_refusal(
    tmp_path: Path,
) -> None:
    from builders import ESTABLISHMENT, FC_NUMBER, LEGAL, token, write_bundle
    from test_defects import _registers

    from eii_custodian.conformance import check_feed
    from eii_custodian.conformance.models import FeedDependencies

    main, centre = _registers(tmp_path)
    mapping = tmp_path / "activity_map.csv"
    mapping.write_text(
        "raw_normalised,target_code,status,reviewed_on\n"
        "stand in title,5610,mapped,2026-01-15\n"
        "stand in title,5610,pending,\n",
        encoding="utf-8",
    )
    bundle = write_bundle(
        tmp_path / "register",
        "business_register.v1",
        {
            "legal_entity": [{"as_of_date": "2026-01-31", "legal_entity_id": LEGAL}],
            "establishment": [
                {
                    "as_of_date": "2026-01-31",
                    "establishment_id": ESTABLISHMENT,
                    "legal_entity_id": LEGAL,
                    "registration_number": FC_NUMBER,
                    "trade_name": token("STAND", "IN", "FIRM"),
                    "address_status": "resolved",
                    "licence_status": "active",
                }
            ],
            "establishment_activity": [
                {
                    "as_of_date": "2026-01-31",
                    "establishment_id": ESTABLISHMENT,
                    "activity_code": "5610000",
                    "activity_text": "stand in title",
                    "is_primary": "true",
                    "activity_basis": "register",
                }
            ],
        },
    )
    report = check_feed(
        bundle,
        "business_register.v1",
        main,
        centre,
        None,
        FeedDependencies(activity_map=mapping, isic_classes=frozenset({"5610"})),
    )
    assert "UNREVIEWED_MAPPING" not in {entry.reason for entry in report.entries}


def test_a_gapped_wage_band_table_is_refused(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from builders import write_bundle
    from test_contract_plants import _check_wages, _reasons, _wage_file

    monkeypatch.setattr(
        "eii_custodian.conformance.rules_wages.load_wage_bands",
        lambda: (("B01", None, 1000), ("B02", 1005, None)),
    )
    bundle = write_bundle(
        tmp_path / "wages",
        "wages.v1",
        {"salary_file": [_wage_file()], "salary_record": []},
    )
    assert "BAND_MISSING" in _reasons(_check_wages(bundle, tmp_path))


def _release_reasons(
    release: Path, dependencies: ReleaseDependencies | None = None
) -> set[str]:
    report = check_release(release, dependencies)
    return {entry.reason for entry in report.entries}
