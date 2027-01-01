"""One protected specimen and one public-only specimen, each with no refusal.

The protected specimen has a published row and a withheld or carried-forward row
in every Protected or Simulated table whose columns can say so.
"""

import re
from pathlib import Path

from builders import write_release
from release_builders import POINT
from test_release_flow_units import _tables as flow_tables

from eii_custodian.conformance.marker import CONTRACT_MARKERS, MARKER_KEYS
from eii_custodian.conformance.models import ReleaseDependencies
from eii_custodian.conformance.release import check_release
from eii_custodian.conformance.release_tables import REGISTRY, ReleaseColumn

COMPANY_A = "REG-ALPHA-SPECIMEN"
COMPANY_B = "REG-BETA-SPECIMEN"
NODE = "activity_class:alpha"
_WORLD = CONTRACT_MARKERS["employment.v1"]
# Stand-in values already used by this folder. The first match of a column's
# own pattern wins, so a new patterned column fails T1 by name until it fits.
_PATTERN_SAMPLES = (
    _WORLD["generator_version"],
    "rl:0000001",
    "2026-01/2026-02",
    "2026-01",
    "2026-Q1",
    "2026-01-15",
    "2020",
    "2026",
    "vb1",
    "venue:alpha:1",
    "wp_00001_00002",
    "fdi_" + "ab" * 8,
    "activity_class:alpha",
    "lin_alpha",
    "module.function@1",
    "ab" * 32,
    "ALP",
    "ALPHAA",
    "alpha",
    "aa",
)


def _typed_blank(column: ReleaseColumn) -> str:
    if column.logical in {"int", "cnt", "cell"}:
        return "1"
    if column.logical.startswith("decimal"):
        return "0.500" if column.low == "0+" else "1"
    if column.logical == "date":
        return "2026-01-15"
    return "alpha"


def _fit_pattern(column: ReleaseColumn, value: str) -> str:
    if not column.pattern or re.fullmatch(column.pattern, value) is not None:
        return value
    for sample in _PATTERN_SAMPLES:
        if re.fullmatch(column.pattern, sample) is not None:
            return sample
    return value


def _blank(column: ReleaseColumn) -> str:
    if column.logical == "geometry":
        return POINT
    if column.logical == "bool":
        return "false"
    if column.name == "suppression_reason_code":
        return ""
    if column.closed:
        return column.closed[0]
    if column.null != "never":
        return ""
    if column.name in MARKER_KEYS:
        return _WORLD[column.name]
    return _fit_pattern(column, _typed_blank(column))


def _row(name: str, **overrides: str) -> dict[str, str]:
    row = {column.name: _blank(column) for column in REGISTRY[name].columns}
    row.update(overrides)
    return row


def _cell(unit_id: str, **overrides: str) -> dict[str, str]:
    row = _row(
        "release_unit",
        unit_id=unit_id,
        partition_id="px_base",
        unit_kind="cell",
        resolution="9",
        municipality_code="M-ALPHA",
        rule_tier="count",
        status="published",
        suppression_reason_code="",
    )
    row.update(overrides)
    return row


def _protected_tables() -> dict[str, list[dict[str, str]]]:
    published = [
        _row(
            "presence_count",
            unit_id="unit-alpha",
            hour="8",
            segment=segment,
            status="published",
            estimate="2",
            low="2",
            high="2",
            suppression_reason_code="",
        )
        for segment in ("resident", "worker", "visitor")
    ]
    withheld = [
        _row(
            "presence_count",
            unit_id="unit-alpha",
            hour="9",
            segment=segment,
            status="withheld",
            estimate="",
            low="",
            high="",
            suppression_reason_code="BELOW_PANEL_MINIMUM",
        )
        for segment in ("resident", "worker", "visitor")
    ]
    flow = flow_tables()
    return {
        **flow,
        "release_unit": [
            *flow["release_unit"],
            _cell("unit-alpha"),
            _cell("unit-beta"),
            _cell(
                "unit-held",
                status="withheld",
                suppression_reason_code="EMPLOYER_DOMINANCE",
            ),
            _row(
                "release_unit",
                unit_id="unit-home",
                partition_id="ha_home",
                unit_kind="municipality",
                resolution="",
                municipality_code="M-ALPHA",
                rule_tier="count",
                status="published",
                suppression_reason_code="",
            ),
        ],
        "resident_pay": [
            _row(
                "resident_pay",
                unit_id="unit-alpha",
                period="2026-01",
                band_from="ALL",
                band_to="ALL",
                earner_count="2",
            ),
            _row(
                "resident_pay",
                unit_id="unit-alpha",
                period="2026-02",
                band_from="ALL",
                band_to="ALL",
                earner_count="2",
            ),
        ],
        "worker_pay": [
            _row(
                "worker_pay",
                unit_id="unit-alpha",
                period="2026-01",
                band_from="ALL",
                band_to="ALL",
                earner_count="2",
            ),
        ],
        "home_area_share": [
            _row(
                "home_area_share",
                work_unit_id="unit-alpha",
                home_unit_id="unit-home",
                period="2026-02",
                earner_count="2",
            ),
        ],
        "outlet_register": [
            _row(
                "outlet_register",
                unit_id="unit-alpha",
                period="2026-01",
                activity_node_id=NODE,
                outlet_count="2",
            ),
        ],
        "occupation_pay": [
            _row(
                "occupation_pay",
                unit_id="unit-alpha",
                period="2026-02",
                occupation_group="1",
                band_from="ALL",
                band_to="ALL",
                earner_count="2",
            ),
        ],
        "register_company_list": [
            _row(
                "register_company_list",
                registration_number=COMPANY_A,
                period="2026-02",
                employee_count="4",
                suppression_reason_code="",
            ),
            _row(
                "register_company_list",
                registration_number=COMPANY_B,
                period="2026-02",
                employee_count="",
                suppression_reason_code="CARRIED_FORWARD",
            ),
        ],
        "month_change": [
            _row(
                "month_change",
                unit_id="unit-alpha",
                period="2026-01/2026-02",
                table_name="resident_pay",
                measure="net",
                status="published",
                stayers="3",
                joiners="3",
                leavers="3",
            ),
            _row(
                "month_change",
                unit_id="unit-alpha",
                period="2026-01/2026-02",
                table_name="worker_pay",
                measure="net",
                status="carried_forward",
                stayers="",
                joiners="",
                leavers="",
                stayer_wage_index="",
            ),
        ],
        "presence_count": [*published, *withheld],
        "flow_hourly": [
            _row(
                "flow_hourly",
                origin_unit_id="unit-origin",
                destination_unit_id="unit-destination",
                hour="8",
                estimate="1",
            ),
        ],
        "presence_split": [
            _row(
                "presence_split",
                unit_id="unit-alpha",
                hour="8",
                split_kind="age_band",
                split_value="15-24",
                status="published",
                count="1",
                suppression_reason_code="",
            ),
            _row(
                "presence_split",
                unit_id="unit-alpha",
                hour="9",
                split_kind="age_band",
                split_value="15-24",
                status="withheld",
                count="",
                suppression_reason_code="BELOW_PANEL_MINIMUM",
            ),
        ],
        "flow_split": [
            _row(
                "flow_split",
                origin_unit_id="unit-origin",
                destination_unit_id="unit-destination",
                hour="8",
                split_kind="age_band",
                split_value="15-24",
                status="published",
                count="1",
                suppression_reason_code="",
            ),
            _row(
                "flow_split",
                origin_unit_id="unit-origin",
                destination_unit_id="unit-destination",
                hour="9",
                split_kind="age_band",
                split_value="25-34",
                status="withheld",
                count="",
                suppression_reason_code="BELOW_PANEL_MINIMUM",
            ),
        ],
        "traffic_hourly": [
            _row(
                "traffic_hourly",
                link_id="link-alpha",
                hour="8",
                speed_ratio="0.500",
                volume_band="vb1",
            ),
        ],
        "access_score": [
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
                suppression_reason_code="BELOW_PANEL_MINIMUM",
            ),
        ],
        "graph_node": [
            _row(
                "graph_node",
                node_id=NODE,
                node_type="activity_class",
                code="alpha",
                label_en="alpha",
                label_ar="alpha",
                provenance="lineage",
                source_id="",
            ),
        ],
        "pub_register_company": [
            _row(
                "pub_register_company",
                registration_number=COMPANY_A,
                source_id="src-alpha",
            ),
            _row(
                "pub_register_company",
                registration_number=COMPANY_B,
                source_id="src-beta",
            ),
        ],
    }


def test_a_protected_specimen_with_published_and_withheld_rows_passes(
    tmp_path: Path,
) -> None:
    release = write_release(
        tmp_path / "protected",
        "protected",
        _protected_tables(),
        window_period="2026-01/2026-02",
        complete=True,
    )
    report = check_release(
        release,
        ReleaseDependencies(register_numbers=frozenset({COMPANY_A, COMPANY_B})),
    )
    assert {entry.reason for entry in report.entries} == set()


def test_a_public_only_specimen_passes(tmp_path: Path) -> None:
    release = write_release(tmp_path / "public", "public_only", {}, complete=True)
    report = check_release(release)
    assert {entry.reason for entry in report.entries} == set()
