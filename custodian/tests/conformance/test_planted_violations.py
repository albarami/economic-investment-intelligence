"""Planted violations for the guards the fifth pass covered only by a specimen.

Each plant changes one thing in a specimen that passes and asserts the exact
reason the guard records; each control runs the same suite on the conforming
input and asserts no refusal.
"""

import hashlib
import importlib
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

from builders import (
    ESTABLISHMENT,
    _rule_rows,
    employment_row,
    person,
    write_bundle,
    write_parquet,
    write_release,
)
from feed_builders import occupation_map
from release_builders import column_types, finish_manifest, table_markers
from test_contract_plants import _check_employment, _employment_dependencies, _reasons
from test_fifth_specimen import COMPANY_A, COMPANY_B, _protected_tables, _row

from eii_custodian.conformance.constants import PARAMETER_SET_RULES, SHARED_RULES
from eii_custodian.conformance.models import (
    FeedDependencies,
    RegisterMonth,
    ReleaseDependencies,
)
from eii_custodian.conformance.readers import read_parquet_table
from eii_custodian.conformance.release import check_release
from eii_custodian.conformance.release_bind import file_schema_sha256

DEPS = ReleaseDependencies(register_numbers=frozenset({COMPANY_A, COMPANY_B}))
COMPANY_C = "REG-GAMMA-SPECIMEN"
LISTED = ReleaseDependencies(
    register_numbers=frozenset({COMPANY_A, COMPANY_B, COMPANY_C})
)
WINDOW = "2026-01/2026-02"
TREND_COUNT = "3"
OUTSIDE_ARTEFACT = "ab" * 32


def _employment_deps(
    occupation_map: Path | None = None,
    occupation_release: tuple[tuple[str, str], ...] = (),
) -> FeedDependencies:
    return FeedDependencies(
        register_months=(RegisterMonth("2026-01", frozenset({ESTABLISHMENT})),),
        occupation_map=occupation_map,
        occupation_release=occupation_release,
    )


def _rewrite_manifest(release: Path, mutate: Callable[[dict[str, Any]], None]) -> None:
    """Load manifest.json, apply mutate(document), refresh the identities, write it."""
    path = release / "manifest.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    mutate(document)
    finish_manifest(document)
    path.write_text(json.dumps(document), encoding="utf-8")


def _protected_release(
    directory: Path, tables: dict[str, list[dict[str, str]]]
) -> Path:
    """One complete protected release of the fifth-pass specimen shape."""
    return write_release(
        directory,
        "protected",
        tables,
        window_period=WINDOW,
        complete=True,
    )


def test_a_pending_occupation_row_without_a_reviewed_row_is_unreviewed(
    tmp_path: Path,
) -> None:
    """DAT-03/DAT-31: a pending map row that claims the released group is unreviewed."""
    bundle = write_bundle(
        tmp_path / "plant",
        "employment.v1",
        {"employment_spell": [employment_row()]},
    )
    pending = occupation_map(
        tmp_path / "pending.csv",
        (("stand in title", "1111", "pending", ""),),
    )
    report = _check_employment(
        bundle,
        tmp_path,
        _employment_deps(
            occupation_map=pending,
            occupation_release=(("stand in title", "1"),),
        ),
    )
    assert _reasons(report) == {"UNMAPPED_COUNTED", "UNREVIEWED_MAPPING"}
    reviewed = occupation_map(
        tmp_path / "reviewed.csv",
        (
            ("stand in title", "1111", "mapped", "2026-01-15"),
            ("stand in title", "2222", "pending", ""),
        ),
    )
    control = write_bundle(
        tmp_path / "control",
        "employment.v1",
        {
            "employment_spell": [
                employment_row(),
                employment_row(spell_start="2026-01-10", spell_end="2026-01-31"),
            ]
        },
    )
    report = _check_employment(
        control,
        tmp_path,
        _employment_deps(
            occupation_map=reviewed,
            occupation_release=(("stand in title", "1"),),
        ),
    )
    assert _reasons(report) == set()


def test_a_reversed_spell_in_one_month_is_refused(tmp_path: Path) -> None:
    """DAT-32: a spell that ends before it starts is refused, and only for that."""
    spells = [
        employment_row(
            person_id=person(index),
            spell_start="2026-01-20" if index == 0 else "2026-01-01",
            spell_end="2026-01-10" if index == 0 else "",
        )
        for index in range(100)
    ]
    plant = write_bundle(
        tmp_path / "plant",
        "employment.v1",
        {"employment_spell": spells},
    )
    assert _reasons(_check_employment(plant, tmp_path, _employment_dependencies())) == {
        "SPELL_REVERSED"
    }
    control = write_bundle(
        tmp_path / "control",
        "employment.v1",
        {
            "employment_spell": [
                employment_row(spell_start="2026-01-01", spell_end="2026-01-20"),
                employment_row(spell_start="2026-01-10", spell_end="2026-01-31"),
            ]
        },
    )
    assert (
        _reasons(_check_employment(control, tmp_path, _employment_dependencies()))
        == set()
    )


def _index_tables(tier: str, partition: str) -> dict[str, list[dict[str, str]]]:
    tables = _protected_tables()
    tables["release_unit"] = [
        *tables["release_unit"],
        _row(
            "release_unit",
            unit_id="unit-tier",
            partition_id=partition,
            unit_kind="municipality",
            resolution="",
            municipality_code="M-ALPHA",
            rule_tier=tier,
            status="published",
            suppression_reason_code="",
        ),
    ]
    tables["month_change"] = [
        *tables["month_change"],
        _row(
            "month_change",
            unit_id="unit-tier",
            period=WINDOW,
            table_name="resident_pay",
            measure="net",
            status="published",
            stayers="3",
            joiners="3",
            leavers="3",
            stayer_wage_index="1.5",
        ),
    ]
    return tables


def test_an_index_on_a_count_tier_unit_is_refused(tmp_path: Path) -> None:
    """DAT-137: a stayer wage index sits on a money or quartile tier unit."""
    plant = write_release(
        tmp_path / "plant",
        "protected",
        _index_tables("count", "rp_all_count"),
        window_period=WINDOW,
        complete=True,
    )
    assert _reasons(check_release(plant, DEPS)) == {"INDEX_TIER"}
    control = write_release(
        tmp_path / "control",
        "protected",
        _index_tables("money", "rp_all_money"),
        window_period=WINDOW,
        complete=True,
    )
    assert _reasons(check_release(control, DEPS)) == set()


def _window_tables(months: str) -> dict[str, list[dict[str, str]]]:
    rules = _rule_rows(PARAMETER_SET_RULES, SHARED_RULES)
    for row in rules:
        if row["parameter_set"] == "shared" and row["rule_code"] == "window_months":
            row["value"] = months
    return {
        "rules_version": rules,
        "release_unit": [
            _row(
                "release_unit",
                unit_id="unit-alpha",
                partition_id="px_base",
                unit_kind="cell",
                resolution="9",
                municipality_code="M-ALPHA",
                rule_tier="count",
                status="published",
                suppression_reason_code="",
            )
        ],
        "resident_pay": [
            _row(
                "resident_pay",
                unit_id="unit-alpha",
                period="2024-01",
                band_from="ALL",
                band_to="ALL",
                earner_count="2",
            )
        ],
        "register_company_list": [
            _row(
                "register_company_list",
                registration_number=COMPANY_A,
                period="2024-01",
                employee_count="4",
                suppression_reason_code="",
            )
        ],
        "pub_register_company": [
            _row(
                "pub_register_company",
                registration_number=COMPANY_A,
                source_id="src-alpha",
            )
        ],
        "month_change": [],
    }


def test_window_months_against_the_span_is_refused(tmp_path: Path) -> None:
    """DAT-129: window_months equals the inclusive month count of window_period."""
    plant = write_release(
        tmp_path / "plant",
        "protected",
        _window_tables("2"),
        window_period="2024-01/2024-01",
        complete=True,
    )
    assert _reasons(check_release(plant, DEPS)) == {"WINDOW_MONTHS"}
    control = write_release(
        tmp_path / "control",
        "protected",
        _window_tables("1"),
        window_period="2024-01/2024-01",
        complete=True,
    )
    assert _reasons(check_release(control, DEPS)) == set()


def _zone_tables(status: str) -> dict[str, list[dict[str, str]]]:
    tables = _protected_tables()
    tables["zone"] = [
        _row(
            "zone",
            zone_code="zone-alpha",
            name_en="alpha",
            name_ar="alpha",
            municipality_code="M-ALPHA",
            source_id="src-alpha",
        )
    ]
    tables["zone_type"] = [
        _row(
            "zone_type",
            zone_code="zone-alpha",
            area_type="1",
            type_status=status,
            features_version="v1",
            period="2024-01",
            mean_silhouette="0.5000",
            mean_adjusted_rand="0.5000",
            source_id="src-alpha",
        )
    ]
    return tables


def test_a_filled_area_type_on_an_untyped_zone_is_refused(tmp_path: Path) -> None:
    """DAT-152: area_type is null exactly when type_status is not typed."""
    plant = write_release(
        tmp_path / "plant",
        "protected",
        _zone_tables("feature_missing"),
        window_period=WINDOW,
        complete=True,
    )
    assert _reasons(check_release(plant, DEPS)) == {"NULL_IFF"}
    control = write_release(
        tmp_path / "control",
        "protected",
        _zone_tables("typed"),
        window_period=WINDOW,
        complete=True,
    )
    assert _reasons(check_release(control, DEPS)) == set()


def test_a_path_not_on_the_artefact_list_is_refused(tmp_path: Path) -> None:
    """DAT-81: a manifest artefact path that is not a section 8 path is refused."""
    release = write_release(
        tmp_path / "plant",
        "protected",
        _protected_tables(),
        window_period=WINDOW,
        complete=True,
    )
    outside = release / "tables" / "worker_pay.parquet"
    digest = hashlib.sha256(outside.read_bytes()).hexdigest()

    def escape(document: dict[str, Any]) -> None:
        document["artefacts"].append(
            {"path": "tables/worker_pay.parquet", "sha256": digest}
        )

    _rewrite_manifest(release, escape)
    assert _reasons(check_release(release, DEPS)) == {"ARTEFACT_PATH"}
    control = write_release(
        tmp_path / "control",
        "protected",
        _protected_tables(),
        window_period=WINDOW,
        complete=True,
    )
    assert _reasons(check_release(control, DEPS)) == set()


def test_an_artefact_path_that_leaves_the_bundle_is_refused(tmp_path: Path) -> None:
    """DAT-81: an artefact path with a parent segment leaves the bundle."""
    release = _protected_release(tmp_path / "plant", _protected_tables())

    def escape(document: dict[str, Any]) -> None:
        document["artefacts"].append(
            {"path": "../outside.bin", "sha256": OUTSIDE_ARTEFACT}
        )

    _rewrite_manifest(release, escape)
    assert _reasons(check_release(release, DEPS)) == {
        "ARTEFACT_PATH",
        "PATH_OUTSIDE_BUNDLE",
    }
    control = _protected_release(tmp_path / "control", _protected_tables())
    assert _reasons(check_release(control, DEPS)) == set()


def _add_column(release: Path, name: str, column: str, *, declared: bool) -> None:
    """Rewrite one declared table with a further column, then fix its manifest entry."""
    path = release / "tables" / f"{name}.parquet"
    header, rows, _physical = read_parquet_table(path)
    columns = (*header, column)
    filled = [dict(row, **{column: "stand in note"}) for row in rows]
    write_parquet(
        path,
        columns,
        filled,
        column_types(name, columns, filled),
        metadata=table_markers(name),
    )
    payload = path.read_bytes()
    header_now, _rows, physical = read_parquet_table(path)
    digest = file_schema_sha256(name, header_now, physical)

    def update(document: dict[str, Any]) -> None:
        for item in document["tables"]:
            if item["name"] == name:
                item["sha256"] = hashlib.sha256(payload).hexdigest()
                item["row_count"] = len(filled)
                if declared:
                    item["schema_sha256"] = digest

    _rewrite_manifest(release, update)


def test_a_stale_schema_hash_is_refused(tmp_path: Path) -> None:
    """DAT-115/DAT-82: the manifest schema hash is the file's own header and types."""
    plant = write_release(
        tmp_path / "plant",
        "protected",
        _protected_tables(),
        window_period=WINDOW,
        complete=True,
    )
    _add_column(plant, "pub_register_company", "brochure_note", declared=False)
    assert _reasons(check_release(plant, DEPS)) == {"SCHEMA_SHA"}
    control = write_release(
        tmp_path / "control",
        "protected",
        _protected_tables(),
        window_period=WINDOW,
        complete=True,
    )
    _add_column(control, "pub_register_company", "brochure_note", declared=True)
    assert _reasons(check_release(control, DEPS)) == set()


def _access_tables(code: str) -> dict[str, list[dict[str, str]]]:
    tables = _protected_tables()
    tables["access_score"] = [
        _row(
            "access_score",
            unit_id="unit-alpha",
            activity_key="alpha",
            hour="8",
            traffic="free_flow",
            status="published",
            score="1",
            suppression_reason_code="",
        ),
        _row(
            "access_score",
            unit_id="unit-alpha",
            activity_key="alpha",
            hour="9",
            traffic="free_flow",
            status="withheld",
            score="",
            suppression_reason_code=code,
        ),
    ]
    return tables


def test_a_withheld_access_score_without_its_code_is_refused(tmp_path: Path) -> None:
    """DAT-138: a withheld access score carries the panel code and no score."""
    plant = write_release(
        tmp_path / "plant",
        "protected",
        _access_tables(""),
        window_period=WINDOW,
        complete=True,
    )
    assert _reasons(check_release(plant, DEPS)) == {"REASON_WHEN_WITHHELD"}
    control = write_release(
        tmp_path / "control",
        "protected",
        _access_tables("BELOW_PANEL_MINIMUM"),
        window_period=WINDOW,
        complete=True,
    )
    assert _reasons(check_release(control, DEPS)) == set()


def _threshold_tables(stayers: str) -> dict[str, list[dict[str, str]]]:
    """A money-tier index whose exported earner rules are whole numbers."""
    tables = _index_tables("money", "rp_all_money")
    for row in tables["month_change"]:
        if row["unit_id"] == "unit-tier":
            row["stayers"] = stayers
    rules = _rule_rows(PARAMETER_SET_RULES, SHARED_RULES)
    for row in rules:
        if row["parameter_set"] == "A" and row["rule_code"] in {
            "min_earners_trend",
            "min_earners_money",
        }:
            row["value"] = TREND_COUNT
        if row["parameter_set"] == "shared" and row["rule_code"] == "window_months":
            row["value"] = "2"
    tables["rules_version"] = rules
    return tables


def test_an_index_at_the_trend_count_is_refused(tmp_path: Path) -> None:
    """DAT-137: an index needs more stayers than the exported trend count."""
    plant = _protected_release(tmp_path / "plant", _threshold_tables(TREND_COUNT))
    assert _reasons(check_release(plant, DEPS)) == {"INDEX_THRESHOLD"}
    control = _protected_release(tmp_path / "control", _threshold_tables("4"))
    assert _reasons(check_release(control, DEPS)) == set()


def test_an_outlet_on_a_non_activity_node_is_refused(tmp_path: Path) -> None:
    """DAT-141: an outlet points at an activity_class graph node."""
    tables = _protected_tables()
    tables["graph_node"][0]["node_type"] = "place_category"
    plant = _protected_release(tmp_path / "plant", tables)
    assert _reasons(check_release(plant, DEPS)) == {"ACTIVITY_NODE"}
    control = _protected_release(tmp_path / "control", _protected_tables())
    assert _reasons(check_release(control, DEPS)) == set()


def test_a_register_number_in_a_text_cell_is_refused(tmp_path: Path) -> None:
    """DAT-101: a register number stays out of text cells other than the three."""
    tables = _protected_tables()
    tables["graph_node"][0]["label_en"] = COMPANY_A
    plant = _protected_release(tmp_path / "plant", tables)
    assert _reasons(check_release(plant, DEPS)) == {"REGISTER_CODE"}
    control = _protected_release(tmp_path / "control", _protected_tables())
    assert _reasons(check_release(control, DEPS)) == set()


def test_a_listed_company_missing_from_the_card_is_refused(tmp_path: Path) -> None:
    """DAT-140: a company-list number is a row of pub_register_company."""
    tables = _protected_tables()
    tables["register_company_list"].append(
        _row(
            "register_company_list",
            registration_number=COMPANY_C,
            period="2026-02",
            employee_count="4",
            suppression_reason_code="",
        )
    )
    plant = _protected_release(tmp_path / "plant", tables)
    assert _reasons(check_release(plant, LISTED)) == {"REGISTRATION_ABSENT"}
    control = _protected_release(tmp_path / "control", _protected_tables())
    assert _reasons(check_release(control, LISTED)) == set()


def _unit_partition(unit_id: str, partition: str) -> dict[str, list[dict[str, str]]]:
    tables = _protected_tables()
    for row in tables["release_unit"]:
        if row["unit_id"] == unit_id:
            row["partition_id"] = partition
    return tables


def test_an_invented_partition_name_is_refused(tmp_path: Path) -> None:
    """DAT-73: release_unit.partition_id is one of the adopted partition names."""
    plant = _protected_release(
        tmp_path / "plant", _unit_partition("unit-beta", "part-gamma")
    )
    assert _reasons(check_release(plant, DEPS)) == {"PARTITION_ID"}
    control = _protected_release(tmp_path / "control", _protected_tables())
    assert _reasons(check_release(control, DEPS)) == set()


def test_a_published_access_score_off_the_base_cell_is_refused(tmp_path: Path) -> None:
    """DAT-151: a published access score sits on a published px_base unit."""
    tables = _protected_tables()
    for row in tables["access_score"]:
        if row["status"] == "published":
            row["unit_id"] = "unit-home"
    plant = _protected_release(tmp_path / "plant", tables)
    assert _reasons(check_release(plant, DEPS)) == {"ACCESS_UNIT"}
    control = _protected_release(tmp_path / "control", _protected_tables())
    assert _reasons(check_release(control, DEPS)) == set()


def test_a_home_share_pointing_at_a_cell_is_refused(tmp_path: Path) -> None:
    """DAT-127: home_area_share.home_unit_id is a municipality on ha_home."""
    tables = _protected_tables()
    tables["home_area_share"][0]["home_unit_id"] = "unit-alpha"
    plant = _protected_release(tmp_path / "plant", tables)
    assert _reasons(check_release(plant, DEPS)) == {"HOME_UNIT"}
    control = _protected_release(tmp_path / "control", _protected_tables())
    assert _reasons(check_release(control, DEPS)) == set()


def test_a_closed_table_off_the_registry_hash_is_refused(tmp_path: Path) -> None:
    """DAT-82: a closed table's schema hash is the registry hash."""
    plant = _protected_release(tmp_path / "plant", _protected_tables())
    _add_column(plant, "resident_pay", "brochure_note", declared=True)
    assert _reasons(check_release(plant, DEPS)) == {
        "COLUMN_NOT_ALLOWED",
        "SCHEMA_SHA",
    }
    control = _protected_release(tmp_path / "control", _protected_tables())
    assert _reasons(check_release(control, DEPS)) == set()


def _stamp_metadata(release: Path, name: str, key: str, value: str) -> None:
    """Rewrite one table with one Parquet key-value and refresh its file hash."""
    path = release / "tables" / f"{name}.parquet"
    staged = release.parent / f"{name}.stamp.parquet"
    source = str(path).replace("'", "''")
    target = str(staged).replace("'", "''")
    payload = value.replace("'", "''")
    duckdb = importlib.import_module("duckdb")
    duckdb.connect().execute(
        "COPY (SELECT * FROM read_parquet('"
        + source
        + "')) TO '"
        + target
        + f"' (FORMAT parquet, KV_METADATA {{{key}: '{payload}'}})"
    )
    staged.replace(path)

    def update(document: dict[str, Any]) -> None:
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        for item in document["tables"]:
            if item["name"] == name:
                item["sha256"] = digest

    _rewrite_manifest(release, update)


def test_a_forbidden_identifier_in_parquet_metadata_is_refused(
    tmp_path: Path,
) -> None:
    """DAT-83: a synthetic prefix in Parquet key-value metadata is refused."""
    plant = _protected_release(tmp_path / "plant", _protected_tables())
    _stamp_metadata(plant, "rules_version", "note", "SYN-E-ALPHA")
    assert _reasons(check_release(plant, DEPS)) == {"IDENTIFIER_IN_RELEASE"}
    control = _protected_release(tmp_path / "control", _protected_tables())
    assert _reasons(check_release(control, DEPS)) == set()
