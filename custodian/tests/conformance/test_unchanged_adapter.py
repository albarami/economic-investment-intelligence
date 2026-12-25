"""The same suite serves every adapter, and the computed quality figures are tested."""

from decimal import Decimal
from pathlib import Path

from builders import GROUPS, employment_row, write_bundle, write_parquet

from eii_custodian.conformance import check_feed
from eii_custodian.conformance.models import FeedDependencies, RegisterMonth
from eii_custodian.conformance.quality import (
    band_month_total,
    displayed_percent,
    half_up_whole,
)
from eii_custodian.conformance.schema_check import load_schema


def test_wage_bands_follow_the_published_boundaries() -> None:
    bands = (
        (Decimal("4999.49"), "B02"),
        (Decimal("4999.50"), "B03"),
        (Decimal("50000"), "B12"),
    )
    assert [band_month_total((amount,)) for amount, _band in bands] == [
        band for _amount, band in bands
    ]
    assert half_up_whole(Decimal("4999.50")) == 5000
    assert half_up_whole(Decimal("2.5")) == 3
    assert band_month_total((Decimal("2600"), Decimal("2600"))) == "B03"


def test_displayed_activity_percentages_match_the_pack_and_sum_to_one_hundred() -> None:
    total = 249622
    counts = (211277, 11276, 26844, 225)
    shown = [displayed_percent(count, total) for count in counts]
    assert shown == [Decimal("84.6"), Decimal("4.5"), Decimal("10.8"), Decimal("0.1")]
    assert sum(shown, Decimal("0")) == Decimal("100.0")


def test_nationality_list_absence_is_named_and_visitors_fail_on_a_worker(
    tmp_path: Path,
) -> None:
    absent = write_bundle(
        tmp_path / "absent", "employment.v1", {"employment_spell": [employment_row()]}
    )
    absent_report = check_feed(
        absent,
        "employment.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        None,
        FeedDependencies(
            register_months=(
                RegisterMonth(
                    "2026-01", frozenset({employment_row()["establishment_id"]})
                ),
            )
        ),
    )
    assert any(
        entry.reason == "NATIONALITY_LIST_ABSENT" for entry in absent_report.entries
    )
    planted = write_bundle(
        tmp_path / "planted",
        "employment.v1",
        {
            "employment_spell": [
                employment_row(nationality_group="international_visitors")
            ]
        },
    )
    planted_report = check_feed(
        planted,
        "employment.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        None,
        FeedDependencies(
            register_months=(
                RegisterMonth(
                    "2026-01", frozenset({employment_row()["establishment_id"]})
                ),
            )
        ),
        GROUPS,
    )
    assert any(
        entry.reason == "INTERNATIONAL_VISITORS_ON_WORKER"
        for entry in planted_report.entries
    )


def test_a_readable_parquet_member_is_not_headerless_and_a_defective_one_is_refused(
    tmp_path: Path,
) -> None:
    schema = load_schema("employment.v1", "employment_spell")
    columns = tuple(schema["properties"].keys())
    row = {column: "" for column in columns}
    row.update(employment_row())
    good = tmp_path / "good"
    good.mkdir()
    parquet = good / "employment_spell.parquet"
    write_parquet(
        parquet,
        columns,
        [row],
        {"spell_start": "DATE", "spell_end": "DATE"},
    )
    import hashlib
    import json

    payload = parquet.read_bytes()
    manifest = {
        "contract": "employment.v1",
        "contract_revision": "1",
        "reference_period": "2026-01/2026-01",
        "adapter": "synthetic",
        "produced_at": "2026-02-01T00:00:00Z",
        "seed": "stand-in",
        "tables": [
            {
                "name": "employment_spell",
                "file": "employment_spell.parquet",
                "format": "parquet",
                "row_count": 1,
                "sha256": hashlib.sha256(payload).hexdigest(),
            }
        ],
    }
    (good / "feed_manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (good / "coverage.json").write_text(
        json.dumps(
            {
                "exclusions": [
                    {
                        "code": "outside",
                        "description": "Stand-in.",
                        "estimated_share": None,
                    }
                ],
                "months": [{"month": "2026-01", "status": "complete"}],
            }
        ),
        encoding="utf-8",
    )
    good_report = check_feed(
        good,
        "employment.v1",
        tmp_path / "a.csv",
        tmp_path / "b.csv",
        None,
        FeedDependencies(
            register_months=(
                RegisterMonth("2026-01", frozenset({row["establishment_id"]})),
            )
        ),
        GROUPS,
    )
    assert not any(
        entry.reason in {"HEADER_MISSING", "PARQUET_UNREADABLE", "PARQUET_TYPE"}
        for entry in good_report.entries
    )
    bad = tmp_path / "bad"
    bad.mkdir()
    (bad / "employment_spell.parquet").write_bytes(b"not-a-parquet-member")
    (bad / "feed_manifest.json").write_text(
        json.dumps(
            {
                "contract": "employment.v1",
                "contract_revision": "1",
                "reference_period": "2026-01/2026-01",
                "adapter": "synthetic",
                "produced_at": "2026-02-01T00:00:00Z",
                "seed": "stand-in",
                "tables": [
                    {
                        "name": "employment_spell",
                        "file": "employment_spell.parquet",
                        "format": "parquet",
                        "row_count": 1,
                        "sha256": "00",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )
    (bad / "coverage.json").write_text(
        '{"exclusions":[{"code":"outside","description":"Stand-in.","estimated_share":null}]}',
        encoding="utf-8",
    )
    bad_report = check_feed(
        bad, "employment.v1", tmp_path / "a.csv", tmp_path / "b.csv", None
    )
    assert any(entry.reason == "PARQUET_UNREADABLE" for entry in bad_report.entries)
