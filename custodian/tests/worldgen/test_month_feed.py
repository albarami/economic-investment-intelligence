"""Employment feed dates, boundaries and conformance on invented walks only."""

from __future__ import annotations

import calendar
import csv
import datetime as dt
import json
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path

import pytest
from custodian.tests.work_place import work_place
from custodian.tests.worldgen.test_month_spells import (
    GROUPS,
    SEED,
    rates,
    walk_for,
    world,
)
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.conformance.marker import CONTRACT_MARKERS
from eii_custodian.conformance.models import RegisterMonth
from eii_custodian.conformance.schema_check import load_schema
from eii_custodian.linkage.spells import covers_month
from eii_custodian.worldgen.employment.feed import write_employment_feed
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.spells import Spell, SpellWalk, derive_spells

TITLES = {str(group): f"SYN invented occupation {group}" for group in range(4)}
MARKERS = CONTRACT_MARKERS["employment.v1"]


def period(month: int) -> str:
    return f"{2024 + (month - 1) // 12}-{(month - 1) % 12 + 1:02d}"


def registers(walk: SpellWalk) -> tuple[RegisterMonth, ...]:
    return tuple(
        RegisterMonth(
            period(month),
            frozenset(
                spell.row["establishment_id"]
                for spell in walk.spells
                if spell.first <= month <= (spell.last or 24)
            ),
        )
        for month in range(1, 25)
    )


def write(walk: SpellWalk, root: Path, **kwargs):
    return write_employment_feed(
        walk,
        kwargs.pop("titles", TITLES),
        kwargs.pop("register_months", registers(walk)),
        GROUPS.keys,
        root / "scratch",
        root / "feed",
        work_parent=work_place(root),
        seed=SEED,
        **kwargs,
    )


def rows(root: Path) -> list[dict[str, str]]:
    with (root / "feed/employment_spell.csv").open(newline="") as handle:
        return list(csv.DictReader(handle))


def document(root: Path, name: str):
    return json.loads((root / "feed" / name).read_text())


def refusal_code(operation) -> str:
    try:
        operation()
    except WorldRefusal as error:
        return str(error)
    except Exception as error:
        return type(error).__name__
    return "not_refused"


def test_t1_pass_counts_and_contract_header(tmp_path):
    walk = walk_for(300)
    result = write(walk, tmp_path)
    assert result.report.verdict == "pass", result.report.text()
    assert result.counts == {period(flow.month): flow.stock for flow in walk.flows}
    actual = rows(tmp_path)
    assert Counter(row["reference_month"] for row in actual) == result.counts
    assert list(actual[0]) == list(
        load_schema("employment.v1", "employment_spell")["properties"]
    )
    assert all("registration_number" not in row for row in actual)
    assert [row["reference_month"] for row in actual] == sorted(
        row["reference_month"] for row in actual
    )
    for month in result.counts:
        values = [
            tuple(row.values()) for row in actual if row["reference_month"] == month
        ]
        assert values == sorted(values)


def hand_walk() -> SpellWalk:
    december, _ = world(4, late=0, employers=4)
    mover, target, leaver, late = december.stock
    return SpellWalk(
        (
            Spell(mover, mover["person_id"], 1, 2),
            Spell(
                {**target, "person_id": mover["person_id"]},
                target["person_id"],
                3,
                None,
            ),
            Spell(leaver, leaver["person_id"], 1, 1),
            Spell(leaver, leaver["person_id"], 13, 14),
            Spell(late, late["person_id"], 18, None),
        ),
        (),
        {},
        1,
        0,
        (),
        0,
    )


def test_t2_whole_handwritten_rows(tmp_path):
    walk = hand_walk()
    assert write(walk, tmp_path).report.verdict == "pass"
    actual = rows(tmp_path)
    mover, moved, leaver, returned, late = walk.spells
    for spell, month, start, end in (
        (mover, "2024-01", "2024-01-01", ""),
        (mover, "2024-02", "2024-01-01", "2024-02-29"),
        (moved, "2024-03", "2024-03-01", ""),
        (moved, "2025-12", "2024-03-01", ""),
        (leaver, "2024-01", "2024-01-01", "2024-01-31"),
        (returned, "2025-02", "2025-01-01", "2025-02-28"),
        (late, "2025-06", "2025-06-01", ""),
        (late, "2025-12", "2025-06-01", ""),
    ):
        expected = {
            "reference_month": month,
            "person_id": spell.row["person_id"],
            "establishment_id": spell.row["establishment_id"],
            "spell_start": start,
            "spell_end": end,
            "occupation_text": TITLES[spell.row["occupation_group"]],
            "occupation_code": "",
            "employer_sector": "private",
            "worksite_basis": "unknown",
            "gender": "",
            "nationality_group": spell.row["nationality_group"],
            **MARKERS,
        }
        assert [
            row
            for row in actual
            if row["person_id"] == expected["person_id"]
            and row["reference_month"] == month
        ] == [expected]
    assert not any(
        row["establishment_id"] == late.row["establishment_id"]
        and row["reference_month"] < "2025-06"
        for row in actual
    )


def test_t3_end_only_in_last_month_and_linking(tmp_path):
    walk = walk_for(300)
    assert write(walk, tmp_path).report.verdict == "pass"
    by_key = {
        (
            spell.row["person_id"],
            spell.row["establishment_id"],
            period(spell.first) + "-01",
        ): spell
        for spell in walk.spells
    }
    for row in rows(tmp_path):
        spell = by_key[(row["person_id"], row["establishment_id"], row["spell_start"])]
        if spell.last and row["reference_month"] == period(spell.last):
            year, month = map(int, row["reference_month"].split("-"))
            assert (
                row["spell_end"]
                == f"{row['reference_month']}-{calendar.monthrange(year, month)[1]}"
            )
        else:
            assert row["spell_end"] == ""
        assert covers_month(
            row["spell_start"], row["spell_end"] or None, row["reference_month"]
        )


def test_t4_coverage_gaps_exclusions_and_no_excess(tmp_path):
    december, companies = world(300, late=20)
    walk = derive_spells(december, companies, rates(), GROUPS, seed=SEED)
    assert walk.starts_above_rate
    before = walk.starts_above_rate
    assert write(walk, tmp_path).report.verdict == "pass"
    coverage = document(tmp_path, "coverage.json")
    assert coverage == {
        "contract": "employment.v1",
        "reference_period": "2024-01/2025-12",
        "in_scope": "Synthetic private-sector employment spells, recorded month by month.",
        "exclusions": [
            {
                "code": sector,
                "description": f"Employment in the {sector} sector is excluded.",
                "estimated_share": None,
            }
            for sector in (
                "government_department",
                "government_company",
                "mixed",
                "diplomatic",
                "non_profit",
                "domestic",
            )
        ],
        "exclusions_none_reason": None,
        "known_gaps": [
            "Starts before January 2024 are not known; January starts mark the window boundary.",
            "Ends after December 2025 are not known.",
            "No occupation code is recorded.",
            "Employment gender: not drawn",
            f"{walk.companies_without_date} companies have no registration date.",
        ],
        "months": [
            {"month": period(month), "status": "complete"} for month in range(1, 25)
        ],
        **MARKERS,
    }
    assert walk.starts_above_rate == before


def test_t5_same_bytes_at_another_time_of_day(tmp_path, monkeypatch):
    walk = walk_for(300)
    base = dt.datetime

    class Clock(base):
        hour_value = 1

        @classmethod
        def now(cls, tz=None):
            return cls(2026, 12, 28, cls.hour_value, tzinfo=tz)

        @classmethod
        def today(cls):
            return cls.now()

    monkeypatch.setattr(dt, "datetime", Clock)
    assert write(walk, tmp_path / "a").report.verdict == "pass"
    Clock.hour_value = 23
    assert write(walk, tmp_path / "b").report.verdict == "pass"
    a, b = tmp_path / "a/feed", tmp_path / "b/feed"
    assert {p.name: p.read_bytes() for p in a.iterdir()} == {
        p.name: p.read_bytes() for p in b.iterdir()
    }
    manifest = document(tmp_path / "a", "feed_manifest.json")
    assert manifest["produced_at"] == "2025-12-31T00:00:00Z"
    assert manifest["seed"] == SEED
    assert manifest["adapter"] == "synthetic"
    assert manifest["reference_period"] == "2024-01/2025-12"


@pytest.mark.parametrize("title", [None, "", "   "])
def test_t6_missing_or_empty_title_refuses_before_writing(tmp_path, title):
    walk = walk_for(300)
    titles = dict(TITLES)
    if title is None:
        del titles["0"]
    else:
        titles["0"] = title
    assert (
        refusal_code(lambda: write(walk, tmp_path, titles=titles))
        == "occupation_title_missing"
    )
    assert not (tmp_path / "scratch").exists()
    assert not (tmp_path / "feed").exists()


def test_t7_missing_employer_month_withholds_destination(tmp_path):
    walk = walk_for(300)
    snapshots = list(registers(walk))
    removed = next(iter(snapshots[5].establishment_ids))
    snapshots[5] = replace(
        snapshots[5], establishment_ids=snapshots[5].establishment_ids - {removed}
    )
    result = write(walk, tmp_path, register_months=tuple(snapshots))
    assert result.report.verdict == "refuse"
    assert any(
        entry.rule_id == "DAT-30" and entry.reason == "WRONG_MONTH"
        for entry in result.report.entries
    )
    assert not (tmp_path / "feed").exists()
    assert (tmp_path / "scratch/employment_spell.csv").is_file()


def test_t8_origin_at_every_level(tmp_path):
    walk = walk_for(300)
    result = write(walk, tmp_path)
    # Read scratch even when a deliberately corrupted table marker refuses sealing.
    manifest = json.loads((tmp_path / "scratch/feed_manifest.json").read_text())
    coverage = json.loads((tmp_path / "scratch/coverage.json").read_text())
    for level in (manifest, manifest["tables"][0], coverage):
        assert {key: level.get(key) for key in MARKERS} == MARKERS
    assert result.report.verdict == "pass"
    for row in rows(tmp_path):
        assert {key: row.get(key) for key in MARKERS} == MARKERS


@settings(max_examples=5, deadline=None)
@given(
    size=st.integers(300, 600),
    flow_pair=st.sampled_from(
        [
            ("0.005", "0.005"),
            ("0.005", "0.015"),
            ("0.015", "0.015"),
            ("0.015", "0.030"),
            ("0.030", "0.005"),
            ("0.030", "0.015"),
        ]
    ),
)
def test_t9_property_readback_recovers_spells(tmp_path_factory, size, flow_pair):
    december, companies = world(size)
    walk = derive_spells(december, companies, rates(*flow_pair), GROUPS, seed=SEED)
    root = tmp_path_factory.mktemp("invented-feed")
    assert write(walk, root).report.verdict == "pass"
    actual = defaultdict(list)
    for row in rows(root):
        actual[(row["person_id"], row["establishment_id"], row["spell_start"])].append(
            row
        )
    assert len(actual) == len(walk.spells)
    for spell in walk.spells:
        found = actual[
            (
                spell.row["person_id"],
                spell.row["establishment_id"],
                period(spell.first) + "-01",
            )
        ]
        assert [row["reference_month"] for row in found] == [
            period(month) for month in range(spell.first, (spell.last or 24) + 1)
        ]
        if spell.last is None:
            assert found[-1]["spell_end"] == ""
        else:
            assert found[-1]["spell_end"].startswith(period(spell.last))
        assert all(
            row["occupation_text"] == TITLES[spell.row["occupation_group"]]
            for row in found
        )
        assert all(
            row["nationality_group"] == spell.row["nationality_group"] for row in found
        )


@pytest.mark.parametrize("folder", ["scratch", "feed"])
def test_existing_folder_refuses_without_writing(tmp_path, folder):
    existing = tmp_path / folder
    existing.mkdir()
    (existing / "sentinel").write_text("SYN untouched")
    assert refusal_code(lambda: write(walk_for(300), tmp_path)) == "destination_exists"
    assert (existing / "sentinel").read_text() == "SYN untouched"
    assert list(existing.iterdir()) == [existing / "sentinel"]
    assert not (tmp_path / ("feed" if folder == "scratch" else "scratch")).exists()


def test_result_text_and_refusals_contain_no_identities(tmp_path):
    walk = walk_for(300)
    result = write(walk, tmp_path)
    for text in (repr(result), str(result)):
        assert not any(
            spell.row[key] in text
            for spell in walk.spells
            for key in ("person_id", "establishment_id", "registration_number")
        )
    for code in ("occupation_title_missing", "destination_exists"):
        assert str(WorldRefusal(code)) == code
