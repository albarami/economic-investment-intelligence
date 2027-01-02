"""Decision 0245: invented register rows, both checks, and the month writers."""

import csv
import json
from collections import Counter
from dataclasses import replace

import pytest
from custodian.tests.worldgen.month_support import SEED, month_args, month_rows
from feed_builders import activity, catalogue, register_feed
from test_rows_register import _new, _old
from test_set_aside import _admit, _call, _report, _rows

from eii_custodian.conformance import set_aside as step
from eii_custodian.conformance.report import scrub
from eii_custodian.conformance.schema_check import load_schema, row_errors
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.register import months, snapshot
from eii_custodian.worldgen.wages.feed import WINDOW

TABLE = "establishment_activity"
CANARIES = ("SYN Activity Canary Name", "SYN-CANARY-KEY", "SYN Canary Text")


def _tables(rows):
    return {
        "legal_entity": ({"legal_entity_id": "SYN-entity", "as_of_date": "jan"},),
        "establishment": (
            {
                "legal_entity_id": "SYN-entity",
                "establishment_id": CANARIES[1],
                "as_of_date": "jan",
                "registered_cell": "cell",
                "address_status": "resolved",
                "trade_name": CANARIES[0],
            },
        ),
        TABLE: tuple(rows),
    }


def _activity(**fields):
    return activity(
        "jan", establishment_id=CANARIES[1], activity_basis="register", **fields
    )


CASES = (
    ("register", "SYN text", "", "true", 1, ()),
    ("register", "", "SYN code", "true", 1, ()),
    ("", "SYN text", "", "true", 1, ()),
    (None, "SYN text", "", "true", 1, ()),
    (None, "", "SYN code", "true", 1, ()),
    ("", "", "", "true", 1, (("DAT-21", "ACTIVITY_BOTH_NULL"),)),
    (None, "", "", "true", 1, (("DAT-21", "ACTIVITY_BOTH_NULL"),)),
    ("register", "", "", "true", 1, (("DAT-21", "ACTIVITY_BOTH_NULL"),)),
    ("not_published", "", "", "true", 1, ()),
    (
        "not_published",
        "SYN text",
        "",
        "true",
        1,
        (("DAT-21", "ACTIVITY_BASIS_CONFLICT"),),
    ),
    (
        "not_published",
        "",
        "SYN code",
        "true",
        1,
        (("DAT-21", "ACTIVITY_BASIS_CONFLICT"),),
    ),
    ("not_published", "", "", "true", 2, (("DAT-23", "NOT_PUBLISHED_NOT_ALONE"),)),
    ("not_published", "", "", "false", 1, (("DAT-23", "PRIMARY_ACTIVITY"),)),
    ("register", "SYN text", "", "true", 0, (("DAT-23", "PRIMARY_ACTIVITY"),)),
)


@pytest.mark.parametrize("basis,text,code,primary,count,expected", CASES)
def test_both_checks(
    basis, text, code, primary, count, expected, tmp_path, caplog, capsys
):
    row = _activity(activity_text=text, activity_code=code, is_primary=primary)
    if basis is None:
        row.pop("activity_basis")
    else:
        row["activity_basis"] = basis
    rows = [row] if count else []
    if count == 2:
        rows.append(_activity(activity_text=CANARIES[2], is_primary="false"))
    tables = _tables(rows)
    old = _old(tables)
    new = _new(tables, folder=tmp_path, run_bytes=1)
    assert new == old, "whole-table and streaming checks must agree"
    assert [(entry.rule_id, entry.reason) for entry in old[0]] == list(expected)
    assert all(entry.count == 1 and entry.table == TABLE for entry in old[0])
    row_fault = any(rule == "DAT-21" for rule, _reason in expected)
    assert old[1] == ({(TABLE, 0)} if row_fault else set())
    told = scrub(old[0], "invented", ()).text() + caplog.text
    captured = capsys.readouterr()
    told += captured.out + captured.err
    if expected:
        assert TABLE in told
    assert all(canary not in told for canary in CANARIES)


@pytest.mark.parametrize("word", ["unknown", "company_web", "register_extra", ""])
def test_schema_closed_basis(word):
    row = _activity()
    row["as_of_date"] = "2025-12-31"
    row["activity_basis"] = word
    errors = row_errors(load_schema("business_register.v1", TABLE), row)
    assert errors == (() if word == "" else ("enum:activity_basis",))


def test_nullable_addition():
    schema = load_schema("business_register.v1", TABLE)
    assert list(schema["properties"])[-2:] == ["is_primary", "activity_basis"]
    assert schema["properties"]["activity_basis"] == {
        "type": ["string", "null"],
        "enum": ["register", "not_published", None],
    }
    assert "activity_basis" not in schema["required"]


def test_good_not_published_never_set_aside(tmp_path):
    feed = register_feed(
        tmp_path / "in",
        activity_rows=[activity(activity_text="", activity_basis="not_published")],
    )
    destination = tmp_path / "out"
    cells = catalogue(tmp_path / "cells.csv")
    _call(feed, destination, "business_register.v1", tmp_path, catalogue_path=cells)
    _admit(destination, "business_register.v1", tmp_path, catalogue_path=cells)
    report = _report(destination)["tables"][TABLE]
    assert report["affected"] == report["by_fault"]["ACTIVITY_BOTH_NULL"] == 0
    assert report["rows_left"] == 1
    assert (
        _rows(destination / "feed" / f"{TABLE}.csv")[0]["activity_basis"]
        == "not_published"
    )


def test_a_conflicting_mark_is_unlisted(tmp_path):
    feed = register_feed(
        tmp_path / "in",
        activity_rows=[
            activity(activity_text="SYN text", activity_basis="not_published")
        ],
    )
    with pytest.raises(step.SetAsideRefusal, match=r"^CHECK_UNLISTED$"):
        _call(
            feed,
            tmp_path / "out",
            "business_register.v1",
            tmp_path,
            catalogue_path=catalogue(tmp_path / "cells.csv"),
        )
    assert not (tmp_path / "out").exists()


def _month_args(folder):
    rows = list(month_rows(folder, unresolved=0, later=False))
    for index, row in enumerate(rows):
        if row.source == "fc_register" or index == 0:
            rows[index] = replace(
                row, activity_text=None, section=None, registration_issue_date=None
            )
        else:
            rows[index] = replace(
                row, registration_issue_date="2025-07-01" if index == 1 else None
            )
    return month_args(folder, tuple(rows))


@pytest.mark.parametrize(
    "writer", [snapshot.write_december_month, months.write_register_window]
)
def test_writer_keeps_and_marks(tmp_path, writer):
    args = _month_args(tmp_path)
    result = writer(*args, seed=SEED, interim=False)
    assert result.finished and result.report.verdict == "pass", result.report.text()
    with (args[5] / f"{TABLE}.csv").open() as handle:
        activities = list(csv.DictReader(handle))
    sources = {args[1][row.source + ":" + row.key][0]: row for row in args[0].rows}
    dates = {row["as_of_date"] for row in activities}
    assert len(dates) == (len(WINDOW) if writer is months.write_register_window else 1)
    for day in dates:
        standing = {
            key: row
            for key, row in sources.items()
            if not row.registration_issue_date or row.registration_issue_date <= day
        }
        selected = [row for row in activities if row["as_of_date"] == day]
        assert Counter(row["establishment_id"] for row in selected) == Counter(
            dict.fromkeys(standing, 1)
        )
        for row in selected:
            source = standing[row["establishment_id"]]
            assert row["activity_basis"] == (
                "register" if source.activity_text else "not_published"
            )
            assert row["activity_text"] == (source.activity_text or "")
            assert row["activity_code"] == "" and row["is_primary"] == "true"
    assert result.counts["not_published_biz_register"] == 1
    assert result.counts["not_published_fc_register"] == 2
    assert result.counts["register_biz_register"] == 59
    assert result.counts["register_fc_register"] == 0
    assert not any(key.startswith("left_out_") for key in result.counts)
    assert json.loads(str(result)) == {"finished": True, "verdict": "pass"}
    assert "not_published" not in repr(result)
    coverage = json.loads((args[5] / "coverage.json").read_text())
    assert "publish an activity text" not in coverage["in_scope"]
    assert not any(
        "left out" in gap or "not_published" in gap for gap in coverage["known_gaps"]
    )


@pytest.mark.parametrize("writer_module", [snapshot, months])
@pytest.mark.parametrize(
    "fault",
    [
        "missing_centre",
        "wrong_basis",
        "invented_text",
        "duplicate",
        "wrong_establishment_date",
        "wrong_activity_date",
        "missing_legal",
        "missing_basis",
        "every_basis_empty",
        "every_basis_gone",
        "not_primary",
    ],
)
def test_register_is_authority(tmp_path, monkeypatch, writer_module, fault):
    args = _month_args(tmp_path)
    original = writer_module._tables
    missing = next(
        args[1][row.source + ":" + row.key][0]
        for row in args[0].rows
        if row.source == "fc_register"
    )

    def changed(*values):
        tables = original(*values)
        rows = tables[TABLE]
        if fault == "missing_centre":
            for name in ("establishment", TABLE):
                tables[name] = [
                    row for row in tables[name] if row["establishment_id"] != missing
                ]
        elif fault == "wrong_basis":
            row = next(row for row in rows if row["activity_text"])
            row.update(activity_basis="not_published", activity_text="")
        elif fault == "invented_text":
            row = next(row for row in rows if row["establishment_id"] == missing)
            row.update(activity_basis="register", activity_text="SYN accepted web text")
        elif fault.startswith("wrong_") and fault.endswith("_date"):
            name = "establishment" if fault == "wrong_establishment_date" else TABLE
            tables[name][0]["as_of_date"] = "2023-12-31"
        elif fault == "missing_legal":
            tables["legal_entity"].pop()
        elif fault == "missing_basis":
            rows[0].pop("activity_basis")
        elif fault == "every_basis_empty":
            for row in rows:
                row["activity_basis"] = ""
        elif fault == "every_basis_gone":
            for row in rows:
                row.pop("activity_basis")
        elif fault == "not_primary":
            rows[0]["is_primary"] = "false"
        else:
            rows.append(dict(rows[0]))
        return tables

    monkeypatch.setattr(writer_module, "_tables", changed)
    reason = (
        "activity_basis_disagrees"
        if fault == "invented_text" or "_basis" in fault
        else "register_month_incomplete"
    )
    writer = (
        writer_module.write_december_month
        if writer_module is snapshot
        else writer_module.write_register_window
    )
    with pytest.raises(WorldRefusal, match=f"^{reason}$") as caught:
        writer(*args, seed=SEED, interim=False)
    assert all(canary not in str(caught.value) for canary in CANARIES)
    assert not args[5].exists()


@pytest.mark.parametrize(
    "basis,text,expected",
    [
        ("not_published", "", ()),
        ("register", "SYN text", ()),
        ("register", "", ("ACTIVITY_BOTH_NULL",)),
        ("", "SYN text", ()),
        ("", "", ("ACTIVITY_BOTH_NULL",)),
        ("not_published", "SYN text", ()),
    ],
)
def test_set_aside_row_faults(basis, text, expected):
    row = _activity(activity_text=text)
    row["activity_basis"] = basis
    assert step._row_faults(TABLE, row, {}, 0) == expected


def test_dat24_keeps_its_base_and_threshold(tmp_path):
    rows = list(month_rows(tmp_path, later=False, unresolved=1))
    # One added company has no activity or resolved address. The old base was
    # 61 resolved of 62 active; the kept company makes it 61 of 63, below .98.
    rows.append(
        replace(
            rows[0],
            key="SYN-UNPLACED",
            legal_key="SYN-UNPLACED",
            name="SYN Unplaced Silent",
            activity_text=None,
            section=None,
            cell=None,
            cell_gap="no_point",
        )
    )
    args = month_args(tmp_path, tuple(rows))
    result = snapshot.write_december_month(*args, seed=SEED, interim=False)
    assert result.finished
    assert [(entry.rule_id, entry.reason) for entry in result.report.entries] == [
        ("DAT-24", "QUALITY_SHARE_MISMATCH")
    ]
    with (args[4] / "establishment.csv").open() as handle:
        written = list(csv.DictReader(handle))
    assert len(written) == 63
    assert sum(row["address_status"] == "resolved" for row in written) == 61
    assert not args[5].exists()


def _activity_stock_inputs(tmp_path, monkeypatch):

    from custodian.tests.test_worldgen_stock import stock_inputs
    from custodian.tests.worldgen.invented_register import (
        loaded_bundle,
        write_activity_map,
    )

    from eii_custodian.worldgen.register import reader

    args = list(stock_inputs(tmp_path / "stock-inputs"))
    loaded, bundle, pin, cells = loaded_bundle(tmp_path / "register-inputs")
    template = next(
        row
        for row in loaded.tables["pub_register_company"]
        if row["source_id"] == "biz_register"
    )
    raw = [
        dict(
            template,
            registration_number=f"SYN-ACT-{index:02d}",
            name_en=f"SYN Activity Company {index:02d}",
            business_category="SYN mapped",
            business_type=None,
            registration_issue_date=None,
        )
        for index in range(30)
    ]
    # The four populations are disjoint; these six keys are non-dormant under
    # the fixed stock seed. The activity map does not supply a missing text.
    for index, word in enumerate(
        [
            None,
            "SYN unknown",
            "SYN unknown",
            "SYN pending",
            "SYN pending",
            "SYN pending",
        ],
        start=1,
    ):
        raw[index]["business_category"] = word
    (tmp_path / "accepted-company-web.json").write_text(
        json.dumps({"SYN-ACT-01": {"text": "SYN accepted web text", "section": "A"}})
    )
    supplied = replace(
        loaded, tables={**loaded.tables, "pub_register_company": tuple(raw)}
    )
    monkeypatch.setattr(reader, "_load", lambda *_: supplied)
    mapping = write_activity_map(tmp_path, {"syn mapped": "A", "syn pending": None})
    registers = reader.read_registers(bundle, pin, cells, mapping)
    return args, registers


def test_missing_unmapped_pending_and_dormant_have_no_jobs(tmp_path, monkeypatch):
    from decimal import Decimal

    from custodian.tests.test_worldgen_stock import stock_record

    from eii_custodian.worldgen.employment.stock import (
        build_december_stock,
        select_employers,
    )

    args, registers = _activity_stock_inputs(tmp_path, monkeypatch)
    assert {
        key: registers.counts[key]
        for key in ("missing_activity", "unmapped_activity", "pending_activity")
    } == {"missing_activity": 1, "unmapped_activity": 2, "pending_activity": 3}
    assert all(row.section is None for row in registers.rows[1:7])
    args[0] = registers
    args[5] = {
        **args[5],
        "activity_map": {
            **args[5]["activity_map"],
            "sha256": registers.hashes["activity_map"],
        },
    }
    args[1] = replace(
        args[1],
        workforce=tuple(replace(cell, activity="A") for cell in args[1].workforce),
    )
    args[2] = replace(args[2], dormant_share=Decimal("0.15"))
    active, counts = select_employers(
        registers, args[2].dormant_share, "SYN-activity-stock"
    )
    dormant = {row.key for row in registers.rows} - {row.key for row in active}
    assert counts["drawn_dormant"] == 5
    assert dormant.isdisjoint(row.key for row in registers.rows[1:7]), dormant
    result = build_december_stock(
        *args,
        seed="SYN-activity-stock",
        destination=tmp_path / "stock",
        input_record=stock_record(args[1]),
    )
    assert result.stock
    without_activity = {row.key for row in registers.rows if row.section is None}
    assert without_activity.isdisjoint(dormant)
    assert not {row["registration_number"] for row in result.stock} & (
        without_activity | dormant
    )
    assert {
        key: result.sidecar["counts"][key]
        for key in (
            "missing_activity",
            "unmapped_activity",
            "pending_activity",
            "drawn_dormant",
        )
    } == {
        "missing_activity": 1,
        "unmapped_activity": 2,
        "pending_activity": 3,
        "drawn_dormant": 5,
    }


def test_set_aside_count_ignores_good_not_published(tmp_path):
    feed = register_feed(
        tmp_path / "in",
        activity_rows=[activity(activity_text="", activity_basis="not_published")],
    )
    # The business-register counter never uses the desk descriptor: it opens no
    # salary or residence duplicate log. No owned-folder guard is bypassed.
    desk = step._Folder(-1, "SYN unused desk", -1, (0, 0))
    counts = step._count_faults(feed, "business_register.v1", desk)
    assert counts[("DAT-21", "ACTIVITY_BOTH_NULL")] == 0
    assert set(step.LISTED) == {
        ("DAT-02", "PLACEHOLDER"),
        ("DAT-21", "ACTIVITY_BOTH_NULL"),
        ("DAT-42", "DUPLICATE_PERSON_FILE"),
        ("DAT-52", "DUPLICATE_PERSON_MONTH"),
    }


def test_new_fault_report_is_unlisted():
    from eii_custodian.conformance.report import Report

    row = _activity(activity_text="SYN text")
    row["activity_basis"] = "not_published"
    entries, _ = _old(_tables([row]))
    report = Report(verdict="refuse", entries=entries, evidence_class="feed")
    assert [(entry.rule_id, entry.reason) for entry in entries] == [
        ("DAT-21", "ACTIVITY_BASIS_CONFLICT")
    ]
    with pytest.raises(step.SetAsideRefusal, match=r"^CHECK_UNLISTED$"):
        step._accept_first(report)
