"""Planted feed defects from the internal review. Each refusal names its own reason."""

from pathlib import Path

from builders import (
    CELL,
    ESTABLISHMENT,
    GROUPS,
    LEGAL,
    MAIN_NUMBER,
    PERSON,
    employment_row,
    token,
    write_bundle,
    write_catalogue,
    write_register,
)

from eii_custodian.conformance import check_feed
from eii_custodian.conformance.report import Report

ORIGIN = "43"
DEST = "44"


def _reasons(report: Report) -> set[str]:
    return {entry.reason for entry in report.entries}


def _catalogue(directory: Path) -> Path:
    path = directory / "cells.csv"
    write_catalogue(
        path, ((CELL, "9", "true"), (ORIGIN, "7", "false"), (DEST, "7", "false"))
    )
    return path


def _mobility(bundle: Path, catalogue: Path) -> Report:
    return check_feed(
        bundle,
        "mobility.v1",
        catalogue.parent / "a.csv",
        catalogue.parent / "b.csv",
        catalogue,
        None,
        GROUPS,
    )


def _presence(panel: str = "25", expanded: str = "20") -> list[dict[str, str]]:
    return [
        {
            "observation_start": "2026-01-01",
            "observation_end": "2026-01-31",
            "cell": CELL,
            "day_type": "weekday",
            "summer": "false",
            "hour": "8",
            "segment": segment,
            "panel_devices": panel,
            "expansion_factor": "1",
            "expanded_presence": expanded,
        }
        for segment in ("resident", "worker", "visitor")
    ]


def _split(
    kind: str, value: str, count: str = "60", *, flow: bool = False
) -> dict[str, str]:
    row = {
        "observation_start": "2026-01-01",
        "observation_end": "2026-01-31",
        "day_type": "weekday",
        "summer": "false",
        "hour": "8",
        "split_kind": kind,
        "split_value": value,
        "count": count,
        "panel_devices": "20",
    }
    if flow:
        row["origin_cell"] = ORIGIN
        row["destination_cell"] = DEST
    else:
        row["cell"] = CELL
    return row


def _kinds(
    bad_kind: str, bad_value: str, *, flow: bool = False
) -> list[dict[str, str]]:
    rows = [
        _split("age_band", "15-24", flow=flow),
        _split("gender", "male", flow=flow),
        _split("nationality_group", GROUPS[0], flow=flow),
    ]
    for row in rows:
        if row["split_kind"] == bad_kind:
            row["split_value"] = bad_value
    return rows


def _flow() -> dict[str, str]:
    return {
        "observation_start": "2026-01-01",
        "observation_end": "2026-01-31",
        "origin_cell": ORIGIN,
        "destination_cell": DEST,
        "day_type": "weekday",
        "summer": "false",
        "hour": "8",
        "panel_devices": "25",
        "expansion_factor": "1",
        "expanded_trips": "60",
    }


def _bundle(
    directory: Path,
    presence: list[dict[str, str]],
    splits: list[dict[str, str]],
    flows: list[dict[str, str]] | None = None,
    flow_splits: list[dict[str, str]] | None = None,
) -> Path:
    return write_bundle(
        directory,
        "mobility.v1",
        {
            "presence_hourly": presence,
            "od_hourly": flows or [],
            "presence_split_hourly": splits,
            "od_split_hourly": flow_splits or [],
        },
    )


def test_a_kept_cell_with_closed_split_values_passes(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(
        tmp_path / "feed",
        _presence(),
        [
            _split("age_band", "15-24"),
            _split("gender", "female"),
            _split("nationality_group", GROUPS[0]),
        ],
    )
    assert _mobility(bundle, catalogue).verdict == "pass"


def test_gender_outside_the_closed_list_is_refused(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(tmp_path / "feed", _presence(), _kinds("gender", "nonbinary"))
    assert "SPLIT_VALUE_NOT_IN_LIST" in _reasons(_mobility(bundle, catalogue))


def test_a_cross_of_two_kinds_is_refused(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(tmp_path / "feed", _presence(), _kinds("gender", "male|15-24"))
    assert "SPLIT_VALUE_NOT_IN_LIST" in _reasons(_mobility(bundle, catalogue))


def test_a_cross_with_segment_is_refused(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(tmp_path / "feed", _presence(), _kinds("age_band", "worker:25-34"))
    assert "SPLIT_VALUE_NOT_IN_LIST" in _reasons(_mobility(bundle, catalogue))


def test_a_seventh_age_band_is_refused(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(tmp_path / "feed", _presence(), _kinds("age_band", "0-14"))
    assert "SPLIT_VALUE_NOT_IN_LIST" in _reasons(_mobility(bundle, catalogue))


def test_an_identifier_token_as_a_split_value_is_refused(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(
        tmp_path / "feed", _presence(), _kinds("age_band", "DEVICE-7731-AAQ")
    )
    assert "SPLIT_VALUE_NOT_IN_LIST" in _reasons(_mobility(bundle, catalogue))


def test_od_split_values_outside_the_closed_list_are_refused(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = _bundle(
        tmp_path / "feed",
        [],
        [],
        [_flow()],
        _kinds("gender", "nonbinary", flow=True),
    )
    assert "SPLIT_VALUE_NOT_IN_LIST" in _reasons(_mobility(bundle, catalogue))


def test_a_negative_panel_on_presence_and_flow_is_below_the_floor(
    tmp_path: Path,
) -> None:
    catalogue = _catalogue(tmp_path)
    presence = _presence()
    presence[2]["panel_devices"] = "-5"
    flow = _flow()
    flow["panel_devices"] = "-1"
    bundle = _bundle(tmp_path / "feed", presence, [], [flow])
    assert "PANEL_BELOW_MINIMUM" in _reasons(_mobility(bundle, catalogue))


def test_a_negative_hour_is_out_of_range(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    presence = _presence()
    for row in presence:
        row["hour"] = "-1"
    splits = [
        _split("age_band", "15-24"),
        _split("gender", "male"),
        _split("nationality_group", GROUPS[0]),
    ]
    for row in splits:
        row["hour"] = "-1"
    bundle = _bundle(tmp_path / "feed", presence, splits)
    assert "HOUR_OUT_OF_RANGE" in _reasons(_mobility(bundle, catalogue))


def test_a_negative_split_count_is_refused(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    splits = [
        _split("age_band", "15-24"),
        _split("gender", "male", "90"),
        _split("gender", "female", "-30"),
        _split("nationality_group", GROUPS[0]),
    ]
    bundle = _bundle(tmp_path / "feed", _presence(), splits)
    assert "NEGATIVE_COUNT" in _reasons(_mobility(bundle, catalogue))


def test_trip_purpose_and_device_id_on_a_feed_are_refused(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    planted = write_bundle(
        tmp_path / "purpose",
        "mobility.v1",
        {
            "presence_hourly": _presence(),
            "od_hourly": [_flow()],
            "presence_split_hourly": [],
            "od_split_hourly": [],
        },
        extra_columns={"od_hourly": ("trip_purpose",)},
    )
    device = write_bundle(
        tmp_path / "device",
        "mobility.v1",
        {
            "presence_hourly": [],
            "od_hourly": [],
            "presence_split_hourly": [_split("age_band", "other")],
            "od_split_hourly": [],
        },
        extra_columns={"presence_split_hourly": ("device_id",)},
    )
    assert "MOVEMENT_IDENTIFIER" in _reasons(_mobility(planted, catalogue))
    assert "MOVEMENT_IDENTIFIER" in _reasons(_mobility(device, catalogue))


def test_a_worker_gender_column_is_refused(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row()]},
        extra_columns={"employment_spell": ("worker_gender",)},
    )
    report = check_feed(
        bundle, "employment.v1", tmp_path / "a.csv", tmp_path / "b.csv", None
    )
    assert "SEX_OR_GENDER_COLUMN" in _reasons(report)


def test_a_filled_gender_without_draw_is_refused(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "employment",
        "employment.v1",
        {"employment_spell": [employment_row(gender="g1")]},
    )
    report = check_feed(
        bundle, "employment.v1", tmp_path / "a.csv", tmp_path / "b.csv", None
    )
    assert "GENDER_COVERAGE_MISMATCH" in _reasons(report)


def test_a_nationality_column_on_residence_is_refused(tmp_path: Path) -> None:
    bundle = write_bundle(
        tmp_path / "residence",
        "residence.v1",
        {
            "residence": [
                {
                    "as_of_date": "2026-01-31",
                    "person_id": PERSON,
                    "residence_cell": CELL,
                    "cell_status": "resolved",
                    "housing_class": "family_housing",
                }
            ]
        },
        extra_columns={"residence": ("nationality",)},
    )
    report = check_feed(
        bundle, "residence.v1", tmp_path / "a.csv", tmp_path / "b.csv", None
    )
    assert "NATIONALITY_COLUMN" in _reasons(report)


def test_citizenship_on_establishment_is_refused(tmp_path: Path) -> None:
    main = tmp_path / "main.csv"
    write_register(main, (MAIN_NUMBER,))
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
                    "registration_number": MAIN_NUMBER,
                    "trade_name": token("STAND", "IN", "FIRM"),
                    "address_status": "resolved",
                    "licence_status": "active",
                }
            ],
            "establishment_activity": [
                {
                    "as_of_date": "2026-01-31",
                    "establishment_id": ESTABLISHMENT,
                    "activity_code": "1234",
                    "activity_text": "stand in",
                    "is_primary": "true",
                    "activity_basis": "register",
                }
            ],
        },
        extra_columns={"establishment": ("citizenship",)},
    )
    report = check_feed(
        bundle, "business_register.v1", main, tmp_path / "centre.csv", None
    )
    assert "NATIONALITY_COLUMN" in _reasons(report)
