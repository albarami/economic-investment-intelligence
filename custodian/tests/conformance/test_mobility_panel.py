"""Count-table floor, kept cells and split sums stay apart."""

from pathlib import Path

from builders import CELL, GROUPS, write_bundle, write_catalogue

from eii_custodian.conformance import check_feed

ORIGIN = "43"
DEST = "44"


def _presence(
    panel: str, segments: tuple[str, ...] = ("resident", "worker", "visitor")
) -> list[dict[str, str]]:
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
            "expanded_presence": "20",
        }
        for segment in segments
    ]


def _splits(kind_rows: dict[str, tuple[tuple[str, str], ...]]) -> list[dict[str, str]]:
    rows = []
    for kind, values in kind_rows.items():
        for value, panel in values:
            rows.append(
                {
                    "observation_start": "2026-01-01",
                    "observation_end": "2026-01-31",
                    "cell": CELL,
                    "day_type": "weekday",
                    "summer": "false",
                    "hour": "8",
                    "split_kind": kind,
                    "split_value": value,
                    "count": "30" if kind != "age_band" else "20",
                    "panel_devices": panel,
                }
            )
    return rows


def _catalogue(directory: Path) -> Path:
    path = directory / "cells.csv"
    write_catalogue(
        path, ((CELL, "9", "true"), (ORIGIN, "7", "false"), (DEST, "7", "false"))
    )
    return path


def _check(bundle: Path, catalogue: Path) -> object:
    return check_feed(
        bundle,
        "mobility.v1",
        catalogue.parent / "a.csv",
        catalogue.parent / "b.csv",
        catalogue,
        None,
        GROUPS,
    )


def test_a_count_row_at_nineteen_fails(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = write_bundle(
        tmp_path / "feed",
        "mobility.v1",
        {
            "presence_hourly": _presence("19"),
            "od_hourly": [],
            "presence_split_hourly": [],
            "od_split_hourly": [],
        },
    )
    report = _check(bundle, catalogue)
    assert any(entry.reason == "PANEL_BELOW_MINIMUM" for entry in report.entries)


def test_a_split_row_at_nineteen_in_a_kept_cell_passes(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    splits = []
    for kind, values in {
        "age_band": (("other", "19"), ("65+", "20")),
        "gender": (("other", "19"),),
        "nationality_group": ((GROUPS[0], "19"), (GROUPS[1], "20")),
    }.items():
        remaining = 150
        for index, (value, panel) in enumerate(values):
            count = "20" if index == 0 and len(values) > 1 else str(remaining)
            remaining -= int(count)
            splits.append(
                {
                    "observation_start": "2026-01-01",
                    "observation_end": "2026-01-31",
                    "cell": CELL,
                    "day_type": "weekday",
                    "summer": "false",
                    "hour": "8",
                    "split_kind": kind,
                    "split_value": value,
                    "count": count,
                    "panel_devices": panel,
                }
            )
    presence = _presence("25")
    for row in presence:
        row["expanded_presence"] = "50"
    bundle = write_bundle(
        tmp_path / "feed",
        "mobility.v1",
        {
            "presence_hourly": presence,
            "od_hourly": [],
            "presence_split_hourly": splits,
            "od_split_hourly": [],
        },
    )
    report = _check(bundle, catalogue)
    assert report.verdict == "pass"


def test_a_split_for_an_omitted_cell_fails(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = write_bundle(
        tmp_path / "feed",
        "mobility.v1",
        {
            "presence_hourly": [],
            "od_hourly": [],
            "presence_split_hourly": _splits({"age_band": (("other", "19"),)}),
            "od_split_hourly": [],
        },
    )
    report = _check(bundle, catalogue)
    assert any(entry.reason == "SPLIT_ORPHAN_CELL" for entry in report.entries)


def test_deleting_a_below_minimum_split_value_fails_the_sum(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    splits = []
    for kind in ("age_band", "gender", "nationality_group"):
        splits.append(
            {
                "observation_start": "2026-01-01",
                "observation_end": "2026-01-31",
                "cell": CELL,
                "day_type": "weekday",
                "summer": "false",
                "hour": "8",
                "split_kind": kind,
                "split_value": "other" if kind != "nationality_group" else GROUPS[0],
                "count": "40",
                "panel_devices": "20",
            }
        )
    bundle = write_bundle(
        tmp_path / "feed",
        "mobility.v1",
        {
            "presence_hourly": _presence("20"),
            "od_hourly": [],
            "presence_split_hourly": splits,
            "od_split_hourly": [],
        },
    )
    report = _check(bundle, catalogue)
    assert any(entry.reason == "SPLIT_SUM_MISMATCH" for entry in report.entries)


def test_deleting_a_required_kind_fails(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    splits = [
        {
            "observation_start": "2026-01-01",
            "observation_end": "2026-01-31",
            "cell": CELL,
            "day_type": "weekday",
            "summer": "false",
            "hour": "8",
            "split_kind": kind,
            "split_value": "other",
            "count": "60",
            "panel_devices": "20",
        }
        for kind in ("age_band", "gender")
    ]
    bundle = write_bundle(
        tmp_path / "feed",
        "mobility.v1",
        {
            "presence_hourly": _presence("20"),
            "od_hourly": [],
            "presence_split_hourly": splits,
            "od_split_hourly": [],
        },
    )
    report = _check(bundle, catalogue)
    assert any(entry.reason == "SPLIT_KIND_MISSING" for entry in report.entries)


def test_removing_one_parent_segment_drops_the_split_rows(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    splits = [
        {
            "observation_start": "2026-01-01",
            "observation_end": "2026-01-31",
            "cell": CELL,
            "day_type": "weekday",
            "summer": "false",
            "hour": "8",
            "split_kind": "age_band",
            "split_value": "other",
            "count": "40",
            "panel_devices": "20",
        }
    ]
    bundle = write_bundle(
        tmp_path / "feed",
        "mobility.v1",
        {
            "presence_hourly": _presence("20", ("resident", "worker")),
            "od_hourly": [],
            "presence_split_hourly": splits,
            "od_split_hourly": [],
        },
    )
    report = _check(bundle, catalogue)
    assert any(entry.reason == "SPLIT_ORPHAN_CELL" for entry in report.entries)


def test_a_stored_share_fails(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    bundle = write_bundle(
        tmp_path / "feed",
        "mobility.v1",
        {
            "presence_hourly": _presence("20"),
            "od_hourly": [],
            "presence_split_hourly": [
                {
                    "observation_start": "2026-01-01",
                    "observation_end": "2026-01-31",
                    "cell": CELL,
                    "day_type": "weekday",
                    "summer": "false",
                    "hour": "8",
                    "split_kind": "age_band",
                    "split_value": "other",
                    "count": "60",
                    "panel_devices": "20",
                    "share": "1",
                }
            ],
            "od_split_hourly": [],
        },
        extra_columns={"presence_split_hourly": ("share",)},
    )
    report = _check(bundle, catalogue)
    assert any(entry.reason == "STORED_SHARE" for entry in report.entries)


def _flow(panel: str, expanded: str) -> dict[str, str]:
    return {
        "observation_start": "2026-01-01",
        "observation_end": "2026-01-31",
        "origin_cell": ORIGIN,
        "destination_cell": DEST,
        "day_type": "weekday",
        "summer": "false",
        "hour": "8",
        "panel_devices": panel,
        "expansion_factor": "1",
        "expanded_trips": expanded,
    }


def _flow_splits(count: str) -> list[dict[str, str]]:
    return [
        {
            "observation_start": "2026-01-01",
            "observation_end": "2026-01-31",
            "origin_cell": ORIGIN,
            "destination_cell": DEST,
            "day_type": "weekday",
            "summer": "false",
            "hour": "8",
            "split_kind": kind,
            "split_value": "other" if kind != "nationality_group" else GROUPS[0],
            "count": count,
            "panel_devices": "19",
        }
        for kind in ("age_band", "gender", "nationality_group")
    ]


def test_origin_destination_sums_use_expanded_person_trips(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    matched = write_bundle(
        tmp_path / "matched",
        "mobility.v1",
        {
            "presence_hourly": [],
            "od_hourly": [_flow("25", "30")],
            "presence_split_hourly": [],
            "od_split_hourly": _flow_splits("30"),
        },
    )
    panel_only = write_bundle(
        tmp_path / "panel",
        "mobility.v1",
        {
            "presence_hourly": [],
            "od_hourly": [_flow("25", "30")],
            "presence_split_hourly": [],
            "od_split_hourly": _flow_splits("25"),
        },
    )
    matched_report = _check(matched, catalogue)
    panel_report = _check(panel_only, catalogue)
    assert matched_report.verdict == "pass"
    assert any(entry.reason == "SPLIT_SUM_MISMATCH" for entry in panel_report.entries)


def test_presence_sums_use_the_three_segments_expanded_total(tmp_path: Path) -> None:
    catalogue = _catalogue(tmp_path)
    presence = _presence("25")
    for row in presence:
        row["expanded_presence"] = "50"

    def splits(count: str) -> list[dict[str, str]]:
        return [
            {
                "observation_start": "2026-01-01",
                "observation_end": "2026-01-31",
                "cell": CELL,
                "day_type": "weekday",
                "summer": "false",
                "hour": "8",
                "split_kind": kind,
                "split_value": "other" if kind != "nationality_group" else GROUPS[0],
                "count": count,
                "panel_devices": "20",
            }
            for kind in ("age_band", "gender", "nationality_group")
        ]

    matched = write_bundle(
        tmp_path / "matched",
        "mobility.v1",
        {
            "presence_hourly": presence,
            "od_hourly": [],
            "presence_split_hourly": splits("150"),
            "od_split_hourly": [],
        },
    )
    one_segment = write_bundle(
        tmp_path / "segment",
        "mobility.v1",
        {
            "presence_hourly": presence,
            "od_hourly": [],
            "presence_split_hourly": splits("50"),
            "od_split_hourly": [],
        },
    )
    assert _check(matched, catalogue).verdict == "pass"
    segment_report = _check(one_segment, catalogue)
    assert any(entry.reason == "SPLIT_SUM_MISMATCH" for entry in segment_report.entries)
