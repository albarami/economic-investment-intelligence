"""Decision 0245 beside DAT-120: a register feed from before the mark stays valid."""

import csv
import hashlib
import json

import pytest
from builders import write_parquet
from feed_builders import activity, catalogue, parquet_feed, register_feed
from feed_builders import registers as register_files
from test_activity_basis import CANARIES, TABLE, _activity, _tables
from test_rows_register import _new, _old
from test_set_aside import _admit, _call, _report, _rows

from eii_custodian.conformance import set_aside as step
from eii_custodian.conformance.feed import _header_ok, check_feed
from eii_custodian.conformance.readers import parquet_kv
from eii_custodian.conformance.schema_check import (
    header_names,
    load_schema,
    parquet_type,
)
from eii_custodian.conformance.tally import Tally

CONTRACT = "business_register.v1"
MIXED = (("DAT-21", "ACTIVITY_BASIS_MISSING"),)


def _check(feed, tmp_path):
    """The whole check of one register feed, as its words and its verdict."""
    main, centre = register_files(tmp_path / "regs")
    report = check_feed(feed, CONTRACT, main, centre, catalogue(tmp_path / "cells"))
    return report.verdict, [
        (entry.rule_id, entry.reason)
        for entry in report.entries
        if entry.verdict == "refuse"
    ]


def _rewrite(feed, change):
    """Change the header and rows of the activity file and hold the manifest true."""
    path = feed / f"{TABLE}.csv"
    with path.open(newline="", encoding="utf-8") as handle:
        header, *rows = csv.reader(handle)
    with path.open("w", newline="", encoding="utf-8") as handle:
        csv.writer(handle).writerows(change(header, rows))
    _hold(feed, path)
    return feed


def _told(feed):
    return json.loads((feed / "feed_manifest.json").read_text())


def _hold(feed, path):
    """Write the true hash of the changed file into the manifest."""
    told = _told(feed)
    (item,) = [item for item in told["tables"] if item["name"] == TABLE]
    item["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
    (feed / "feed_manifest.json").write_text(json.dumps(told))


def _types(name):
    schema = load_schema(CONTRACT, name)
    return {column: parquet_type(schema, column) for column in header_names(schema)}


def _without(name):
    def change(header, rows):
        at = header.index(name)
        return [line[:at] + line[at + 1 :] for line in (header, *rows)]

    return change


def _former_turned(header, rows):
    """The former names, each there once, in another order."""
    former, *rest = _without("activity_basis")(header, rows)
    return [former[::-1], *(line[::-1] for line in rest)]


def _former_doubled(header, rows):
    """As many columns as now, but one former name twice and no mark."""
    former, *rest = _without("activity_basis")(header, rows)
    return [[*former, former[-1]], *([*line, line[-1]] for line in rest)]


def _former_feed(folder, **fields):
    """The file as the contract had it before: the column is not there at all."""
    return _rewrite(
        register_feed(folder, activity_rows=[activity(**fields)]),
        _without("activity_basis"),
    )


def test_a_feed_from_before_the_mark_is_admitted(tmp_path):
    feed = _former_feed(tmp_path / "in", activity_text="SYN text")
    assert "activity_basis" not in _rows(feed / f"{TABLE}.csv")[0]
    whole = register_feed(
        tmp_path / "now", activity_rows=[activity(activity_text="SYN text")]
    )
    assert _check(feed, tmp_path) == _check(whole, tmp_path)
    assert _check(feed, tmp_path)[0] == "pass"


def _unmarked_rows():
    return [
        activity(activity_text="SYN text", activity_basis=""),
        activity(activity_text="SYN other", is_primary="false", activity_basis=""),
    ]


def test_a_whole_feed_with_an_empty_mark_in_every_row_is_admitted(tmp_path):
    feed = register_feed(tmp_path / "in", activity_rows=_unmarked_rows())
    assert {row["activity_basis"] for row in _rows(feed / f"{TABLE}.csv")} == {""}
    assert _check(feed, tmp_path) == ("pass", [])


@pytest.mark.parametrize("column", ["empty", "absent"])
@pytest.mark.parametrize("text,verdict", [("SYN text", "pass"), ("", "refuse")])
def test_a_whole_parquet_feed_without_marks(tmp_path, column, text, verdict):
    """The same old rule in the other file form, by the whole check."""
    plain = register_feed(
        tmp_path / "csv", activity_rows=[activity(activity_text=text)]
    )
    names = [item["name"] for item in _told(plain)["tables"]]
    rows = {name: _rows(plain / f"{name}.csv") for name in names}
    for row in rows[TABLE]:
        row["activity_basis"] = ""
    typed = {name: _types(name) for name in names}
    feed = parquet_feed(tmp_path / "in", CONTRACT, typed, rows)
    if column == "absent":
        path = feed / f"{TABLE}.parquet"
        kept = tuple(name for name in typed[TABLE] if name != "activity_basis")
        marks = parquet_kv(path)
        path.unlink()
        types = {name: typed[TABLE][name] for name in kept}
        write_parquet(path, kept, rows[TABLE], types, metadata=marks)
        _hold(feed, path)
    found, faults = _check(feed, tmp_path)
    assert found == verdict, faults
    assert (("DAT-21", "ACTIVITY_BOTH_NULL") in faults) == (verdict == "refuse")
    assert not [fault for fault in faults if fault[0] == "DAT-08"]


def test_an_empty_row_from_before_the_mark_is_still_refused(tmp_path):
    feed = _former_feed(tmp_path / "in", activity_text="")
    verdict, faults = _check(feed, tmp_path)
    assert verdict == "refuse"
    assert ("DAT-21", "ACTIVITY_BOTH_NULL") in faults


def test_a_feed_from_before_the_mark_passes_the_set_aside_step(tmp_path):
    feed = _former_feed(tmp_path / "in", activity_text="SYN text")
    cells = catalogue(tmp_path / "cells")
    _call(feed, tmp_path / "out", CONTRACT, tmp_path, catalogue_path=cells)
    _admit(tmp_path / "out", CONTRACT, tmp_path, catalogue_path=cells)
    assert _report(tmp_path / "out")["tables"][TABLE]["affected"] == 0
    (row,) = _rows(tmp_path / "out" / "feed" / f"{TABLE}.csv")
    assert row["activity_text"] == "SYN text"
    assert "activity_basis" not in row, "no mark is written into an old feed"


@pytest.mark.parametrize(
    "change,reason",
    [
        (_without("is_primary"), "HEADER_MISSING"),
        (_without("activity_text"), "HEADER_MISSING"),
        (lambda header, rows: [header[::-1], *rows], "HEADER_MISMATCH"),
        (_former_turned, "HEADER_MISMATCH"),
        (_former_doubled, "HEADER_MISSING"),
    ],
    ids=[
        "primary-gone",
        "text-gone",
        "order-turned",
        "former-turned",
        "former-doubled",
    ],
)
def test_no_other_header_is_taken(tmp_path, change, reason):
    feed = _rewrite(register_feed(tmp_path / "in"), change)
    verdict, faults = _check(feed, tmp_path)
    assert verdict == "refuse"
    assert ("DAT-08", reason) in faults


def test_the_former_header_is_taken_for_this_table_only():
    for table, last in (
        ("establishment", "establishment_nationality"),
        ("legal_entity", "group_id"),
        (TABLE, "is_primary"),
    ):
        schema = load_schema(CONTRACT, table)
        cut = tuple(name for name in header_names(schema) if name != last)
        assert not _header_ok(Tally(), cut, schema, ".csv")


@pytest.mark.parametrize("marked_first", [True, False])
@pytest.mark.parametrize("empty", ["", None])
def test_a_feed_marks_all_of_its_rows_or_none(tmp_path, marked_first, empty):
    """A missing mark in a marked feed is still refused, in both checks."""
    plain = _activity(activity_text=CANARIES[2], is_primary="false")
    if empty is None:
        plain.pop("activity_basis")
    else:
        plain["activity_basis"] = empty
    rows = [_activity(activity_text="SYN text"), plain]
    tables = _tables(rows if marked_first else rows[::-1])
    old = _old(tables)
    assert _new(tables, folder=tmp_path, run_bytes=1) == old
    assert [(entry.rule_id, entry.reason) for entry in old[0]] == list(MIXED)
    assert old[0][0].count == 1 and old[0][0].table == TABLE
    assert old[1] == set()


def test_a_company_marked_as_unpublished_beside_an_unmarked_row(tmp_path):
    plain = _activity(activity_text="SYN text", is_primary="false")
    plain.pop("activity_basis")
    silent = _activity(activity_text="", is_primary="true")
    silent["activity_basis"] = "not_published"
    tables = _tables([silent, plain])
    old = _old(tables)
    assert _new(tables, folder=tmp_path, run_bytes=1) == old
    assert [(entry.rule_id, entry.reason) for entry in old[0]] == [
        ("DAT-23", "NOT_PUBLISHED_NOT_ALONE"),
        *MIXED,
    ]


def test_the_set_aside_step_refuses_a_feed_with_some_marks(tmp_path):
    feed = register_feed(
        tmp_path / "in",
        activity_rows=[
            activity(activity_text="SYN text"),
            activity(activity_text="SYN other", is_primary="false", activity_basis=""),
        ],
    )
    assert _check(feed, tmp_path) == ("refuse", list(MIXED))
    with pytest.raises(step.SetAsideRefusal, match=r"^CHECK_UNLISTED$"):
        _call(
            feed,
            tmp_path / "out",
            CONTRACT,
            tmp_path,
            catalogue_path=catalogue(tmp_path / "cells"),
        )
    assert not (tmp_path / "out").exists()
