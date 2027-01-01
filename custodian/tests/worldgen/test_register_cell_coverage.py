"""Invented monthly location reasons, DAT-24 bases and value-free coverage."""

from __future__ import annotations

import csv
import json
from dataclasses import replace
from pathlib import Path

import pytest
from custodian.tests.worldgen.month_support import (
    ACTIVITY,
    GROUPS,
    LICENCE_BIZ,
    LICENCE_FC,
    PUBLIC,
    REVIEWED,
    SEED,
    STATUS_ACTIVE,
    default_word_rows,
    month_args,
    registers_of,
    template_rows,
    write_words,
)
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.register.months import write_register_window
from eii_custodian.worldgen.register.reader import RegisterCompany
from eii_custodian.worldgen.register.snapshot import (
    TABLES,
    _assign,
    _coverage,
    _month_rows,
    identifier_mapping,
    write_december_month,
)
from eii_custodian.worldgen.register.words import (
    RegisterWords,
    WordRow,
    read_register_words,
)


def coverage_args(folder: Path):
    biz, fc = template_rows(folder)
    biz = replace(
        biz,
        registration_status=STATUS_ACTIVE,
        licence_status=LICENCE_BIZ,
        establishment_nationality=None,
        registration_issue_date="2024-01-01",
    )
    fc = replace(
        fc,
        cell=biz.cell,
        cell_gap=None,
        activity_text=ACTIVITY,
        licence_status=LICENCE_FC,
        registration_status=None,
        establishment_nationality=None,
        registration_issue_date="2024-01-01",
    )
    rows = [
        replace(
            biz,
            key=f"SYN-PLACED-{i + 123:04d}",
            legal_key=f"SYN-PLACED-{i + 123:04d}",
            registration_issue_date="2024-01-01",
        )
        for i in range(399)
    ]
    rows.append(replace(fc, key="SYN-CENTRE", legal_key="SYN-CENTRE"))
    # Three without a point: one active, two inactive. Five outside: two active.
    for i, (gap, status) in enumerate(
        [
            ("no_point", None),
            ("no_point", "SYN Cancelled"),
            ("no_point", "SYN Suspended"),
            ("outside_frame", None),
            ("outside_frame", "SYN No Value"),
            ("outside_frame", "SYN Cancelled"),
            ("outside_frame", "SYN Suspended"),
            ("outside_frame", "SYN Suspended"),
        ]
    ):
        # The first missing-point company uses the template's mapped active word.
        status = biz.licence_status if i == 0 else status
        rows.append(
            replace(
                biz,
                key=f"SYN-GAP-{i + 123:04d}",
                legal_key=f"SYN-GAP-{i + 123:04d}",
                cell=None,
                cell_gap=gap,
                licence_status=status,
            )
        )
    rows.extend(
        [
            replace(
                biz,
                key="SYN-LATER",
                legal_key="SYN-LATER",
                cell=None,
                cell_gap="no_point",
                eligible=False,
                registration_issue_date="2026-01-01",
            ),
            replace(
                fc,
                key="SYN-NO-ACTIVITY",
                legal_key="SYN-NO-ACTIVITY",
                cell=None,
                cell_gap="outside_frame",
                activity_text=None,
            ),
        ]
    )
    args = list(month_args(folder, tuple(rows)))
    args[2] = _coverage_words(folder)
    return args


def _coverage_words(folder: Path) -> RegisterWords:
    words = default_word_rows()
    words.extend(
        [
            (
                "licence_status",
                "biz_register",
                "SYN Cancelled",
                PUBLIC,
                "cancelled",
                "mapped",
                REVIEWED,
            ),
            (
                "licence_status",
                "biz_register",
                "SYN Suspended",
                PUBLIC,
                "suspended",
                "mapped",
                REVIEWED,
            ),
            (
                "licence_status",
                "biz_register",
                "SYN No Value",
                PUBLIC,
                "",
                "no_value",
                REVIEWED,
            ),
        ]
    )
    return read_register_words(write_words(folder / "coverage_words.csv", words))


def counted(args):
    return _month_rows(_assign(args[0], args[1]), args[2], GROUPS)


def test_month_counts_have_distinct_hand_written_totals(tmp_path: Path) -> None:
    args = coverage_args(tmp_path)
    month, counts = counted(args)
    assert len(month) == 408
    assert {
        key: counts.get(key)
        for key in (
            "in_month",
            "active",
            "no_cell",
            "no_point",
            "outside_frame",
            "no_point_active",
            "outside_frame_active",
        )
    } == dict(
        in_month=408,
        active=403,
        no_cell=8,
        no_point=3,
        outside_frame=5,
        no_point_active=1,
        outside_frame_active=2,
    )
    assert counts["later_issue"] == 1
    assert counts["left_out_fc_register"] == 1


def test_active_includes_empty_and_mapped_no_value(tmp_path: Path) -> None:
    month, counts = counted(coverage_args(tmp_path))
    empty = [item for item in month if item[0].key in {"SYN-GAP-0126", "SYN-GAP-0127"}]
    assert [item[3]["licence_status"] for item in empty] == ["", ""]
    assert counts.get("outside_frame_active") == 2
    assert counts.get("active") == 403


def test_cancelled_and_suspended_are_not_active(tmp_path: Path) -> None:
    _, counts = counted(coverage_args(tmp_path))
    assert counts.get("no_point_active") == 1
    assert counts.get("active") == 403


def test_excluded_companies_enter_none_of_the_location_counts(tmp_path: Path) -> None:
    args = coverage_args(tmp_path)
    _, with_excluded = counted(args)
    args[0] = replace(args[0], rows=args[0].rows[:-2])
    _, without = counted(args)
    keys = (
        "in_month",
        "active",
        "no_cell",
        "no_point",
        "outside_frame",
        "no_point_active",
        "outside_frame_active",
    )
    assert {key: with_excluded.get(key) for key in keys} == {
        key: without.get(key) for key in keys
    }


def test_sentences_name_the_month_and_their_own_bases(tmp_path: Path) -> None:
    _, counts = counted(coverage_args(tmp_path))
    gaps = _coverage(counts, False, "2025-12/2025-12")["known_gaps"]
    assert gaps[:4] == [
        "1 fc_register companies left out for want of an activity.",
        "3 of 408 companies in 2025-12 have no registered point.",
        "1 of 403 active companies in 2025-12 have no registered point.",
        "5 of 408 companies in 2025-12 have a registered point outside every base cell.",
    ]
    assert gaps[4] == (
        "2 of 403 active companies in 2025-12 have a registered point outside every base cell."
    )


@pytest.mark.parametrize("kept", ["no_point", "outside_frame"])
def test_zero_reason_is_still_said(tmp_path: Path, kept: str) -> None:
    args = coverage_args(tmp_path)
    args[0] = replace(
        args[0],
        rows=tuple(
            row for row in args[0].rows if row.cell is not None or row.cell_gap == kept
        ),
    )
    _, counts = counted(args)
    gaps = _coverage(counts, False, "2025-12/2025-12")["known_gaps"]
    assert sum(sentence.startswith("0 of ") for sentence in gaps) == 2


@pytest.mark.parametrize(
    "target,gap",
    [(400, None), (0, "no_point"), (400, "SYN Unexpected"), (0, "outside_frame")],
)
def test_inconsistent_cell_reason_refuses_without_values(
    tmp_path: Path, target, gap
) -> None:
    args = coverage_args(tmp_path)
    rows = list(args[0].rows)
    rows[target] = replace(rows[target], cell_gap=gap)
    args[0] = replace(args[0], rows=tuple(rows))
    with pytest.raises(WorldRefusal, match=r"^register_cell_unexplained$"):
        counted(args)


def test_writers_have_equal_location_sentences_and_keep_empty_cells(
    tmp_path: Path,
) -> None:
    args = coverage_args(tmp_path)
    single = write_december_month(*args, seed=SEED, interim=True)
    assert single.report.verdict == "pass", single.report.text()
    window = tmp_path / "window"
    result = write_register_window(
        *args[:4], tmp_path / "window-scratch", window, args[6], seed=SEED, interim=True
    )
    assert result.report.verdict == "pass", result.report.text()
    one = json.loads((args[5] / "coverage.json").read_bytes())["known_gaps"]
    many = json.loads((window / "coverage.json").read_bytes())["known_gaps"]
    assert [gap for gap in many if "registered point" in gap] == [
        gap for gap in one if "registered point" in gap
    ]
    for name in TABLES:
        with (args[5] / f"{name}.csv").open(newline="") as handle:
            december = list(csv.DictReader(handle))
        with (window / f"{name}.csv").open(newline="") as handle:
            last = [
                row
                for row in csv.DictReader(handle)
                if row["as_of_date"] == "2025-12-31"
            ]
        assert december == last
    with (args[5] / "establishment.csv").open(newline="") as handle:
        gaps = [
            row
            for row in csv.DictReader(handle)
            if row["registration_number"].startswith("SYN-GAP-")
        ]
    assert len(gaps) == 8
    assert {row["registered_cell"] for row in gaps} == {""}
    assert {row["address_status"] for row in gaps} == {"unresolved"}


def test_coverage_counts_and_refusals_contain_no_company_values(tmp_path: Path) -> None:
    args = coverage_args(tmp_path)
    _, counts = counted(args)
    surfaces = json.dumps([counts, _coverage(counts, False, "2025-12/2025-12")])
    for row in args[0].rows:
        assert row.key not in surfaces
        assert row.name not in surfaces
        if row.cell is not None:
            assert str(row.cell) not in surfaces


@given(
    st.lists(
        st.tuples(
            st.sampled_from([None, "no_point", "outside_frame"]),
            st.booleans(),
            st.booleans(),
        ),
        max_size=40,
    )
)
def test_location_partition_and_active_subset(generated) -> None:
    rows = tuple(
        RegisterCompany(
            "biz_register",
            f"SYN-P-{i}",
            "SYN Property",
            "SYN Activity",
            "A",
            1 if gap is None else None,
            eligible,
            f"SYN-P-{i}",
            licence_status=None if active else "SYN Inactive",
            cell_gap=gap,
        )
        for i, (gap, active, eligible) in enumerate(generated)
    )
    inputs = registers_of(rows)
    words = RegisterWords(
        (
            WordRow(
                "licence_status",
                "biz_register",
                "syn inactive",
                PUBLIC,
                "cancelled",
                "mapped",
                REVIEWED,
            ),
        )
    )
    assigned = _assign(inputs, identifier_mapping(inputs, SEED))
    _, counts = _month_rows(assigned, words, GROUPS)
    assert counts["no_cell"] == counts["no_point"] + counts["outside_frame"]
    assert 0 <= counts["active"] <= counts["in_month"]
    for reason in ("no_point", "outside_frame"):
        assert 0 <= counts[reason + "_active"] <= counts[reason]
    assert _month_rows(list(reversed(assigned)), words, GROUPS)[1] == counts
