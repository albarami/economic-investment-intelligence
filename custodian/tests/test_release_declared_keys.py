"""The release build refuses a table with an empty or a repeated declared key."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from licence_release_fixture import prepare_inputs, undated_row_reviewed
from public_assembly_fixture import approve

from eii_core.manifest import CATALOGUE, ColumnSpec, by_name, written_by_privacy
from eii_custodian.conformance.release import _keys
from eii_custodian.conformance.release_tables import KEYS
from eii_custodian.conformance.tally import Tally
from eii_custodian.release import assembly, declared_keys, producer
from eii_custodian.release.declared_keys import (
    KNOWN_ROWS,
    known_rows,
    refuse_key_faults,
)
from eii_custodian.release.public_only import TableWrite

KEYED = tuple(
    table
    for table in CATALOGUE
    if table.manifest_class in {"public", "frame"} and not written_by_privacy(table)
)


# The entries of the published files, before a test adds an invented one.
PUBLISHED = dict(KNOWN_ROWS)


@pytest.fixture(autouse=True)
def _undated_row_reviewed():
    with undated_row_reviewed():
        yield


def _table(name: str, key: tuple[str, ...], *rows: tuple[object, ...]) -> TableWrite:
    columns = tuple(ColumnSpec(column, "string", True) for column in key)
    return TableWrite(
        name, columns, tuple(dict(zip(key, row, strict=True)) for row in rows)
    )


def _row(key: tuple[str, ...], number: int) -> tuple[object, ...]:
    return tuple(f"INVENTED-{number}-{column}" for column in key)


def test_only_the_two_tables_of_the_open_items_hold_reviewed_rows() -> None:
    assert {name: count for name, (count, _) in PUBLISHED.items()} == {
        "pub_customs_import": 499,
        "pub_licence_cancelled": 1221,
    }
    assert len(KEYED) > 70
    assert "pub_dated_event" in {table.name for table in KEYED}


@pytest.mark.parametrize("table", KEYED, ids=lambda table: table.name)
def test_every_table_is_refused_on_an_empty_and_on_a_repeated_key(table) -> None:
    key = table.key
    first, second = _row(key, 1), _row(key, 2)
    refuse_key_faults(_table(table.name, key, first, second))
    with pytest.raises(ValueError, match=r"^duplicate_key$"):
        refuse_key_faults(_table(table.name, key, first, second, first))
    for place in range(len(key)):
        for empty in (None, "", " \t"):
            row = (*first[:place], empty, *first[place + 1 :])
            with pytest.raises(ValueError, match=r"^null_not_allowed$"):
                refuse_key_faults(_table(table.name, key, second, row))


def test_every_table_of_the_release_declares_a_key() -> None:
    assert [table.name for table in KEYED if not table.key] == []
    assert {table.name: table.key for table in KEYED} == {
        table.name: KEYS[table.name] for table in KEYED
    }


@pytest.mark.parametrize("table", KEYED, ids=lambda table: table.name)
def test_a_table_without_one_of_its_key_columns_is_refused(table) -> None:
    for left_out in table.key:
        rest = tuple(name for name in table.key if name != left_out)
        for rows in ((), (_row(rest, 1),)):
            with pytest.raises(ValueError, match=r"^column_mismatch$"):
                refuse_key_faults(_table(table.name, rest, *rows))


def test_keys_are_compared_as_values_of_their_own_kind() -> None:
    key = ("source_key", "start", "title")
    day = date(2026, 1, 1)
    refuse_key_faults(
        _table("pub_dated_event", key, ("a", day, "b"), ("a", date(2026, 1, 2), "b"))
    )
    with pytest.raises(ValueError, match=r"^duplicate_key$"):
        refuse_key_faults(
            _table("pub_dated_event", key, ("a", day, "b"), ("a", day, "b"))
        )


def test_the_checker_finds_the_same_faults() -> None:
    key = by_name("pub_dated_event").key
    good, empty = _row(key, 1), ("", *_row(key, 2)[1:])
    for rows, found in (
        ((good, _row(key, 2)), []),
        ((good, good), ["DUPLICATE_KEY"]),
        ((good, empty), ["NULL_KEY"]),
    ):
        tally = Tally()
        texts = tuple(dict(zip(key, row, strict=True)) for row in rows)
        _keys("pub_dated_event", texts, tally)
        assert [entry.reason for entry in tally.entries()] == found


KNOWN = (
    ("2026-01", "INVENTED-1", Decimal("5.00")),
    ("2026-01", "INVENTED-1", Decimal("7.50")),
    (None, "INVENTED-2", Decimal("0.00")),
)
SOUND = ("2026-01", "INVENTED-2", Decimal("5.00"))


@pytest.fixture(params=sorted(KNOWN_ROWS))
def reviewed(request, monkeypatch):
    """One open table whose reviewed rows are the three invented ones."""
    first, *others = by_name(request.param).key
    names = (first, *others, "value")

    def build(*rows: tuple[object, ...]) -> TableWrite:
        return _table(
            request.param,
            names,
            *((row[0], *(row[1] for _ in others), row[2]) for row in rows),
        )

    known = known_rows(list(build(*KNOWN).rows))
    monkeypatch.setitem(declared_keys.KNOWN_ROWS, request.param, known)
    return build


def test_the_reviewed_rows_pass_in_any_order_and_beside_sound_rows(reviewed) -> None:
    refuse_key_faults(reviewed(*KNOWN))
    refuse_key_faults(reviewed(SOUND, *reversed(KNOWN)))
    refuse_key_faults(reviewed(SOUND))
    same = (("2026-01", "INVENTED-1", Decimal("5")), *KNOWN[1:])
    refuse_key_faults(reviewed(*same))


EMPTY = "null_not_allowed"  # an empty key is named before a repeated one


@pytest.mark.parametrize(
    ("rows", "code"),
    [
        pytest.param((*KNOWN, SOUND, SOUND), EMPTY, id="one more pair"),
        pytest.param((*KNOWN, KNOWN[0]), EMPTY, id="a reviewed pair three times"),
        pytest.param((*KNOWN, KNOWN[2]), EMPTY, id="a reviewed empty row twice"),
        pytest.param(
            (*KNOWN, (" ", "INVENTED-3", Decimal("1"))), EMPTY, id="one more empty row"
        ),
        pytest.param(
            (*KNOWN[:2], (None, "INVENTED-2", Decimal("0.01"))),
            EMPTY,
            id="another value without a key",
        ),
        pytest.param(
            ((*KNOWN[0][:2], Decimal("5.01")), *KNOWN[1:]),
            EMPTY,
            id="another value in a pair",
        ),
        pytest.param(KNOWN[:2], "duplicate_key", id="the empty row gone"),
        pytest.param(KNOWN[2:], EMPTY, id="the pair gone"),
    ],
)
def test_anything_but_the_reviewed_rows_is_refused(reviewed, rows, code) -> None:
    with pytest.raises(ValueError, match=rf"^{code}$"):
        refuse_key_faults(reviewed(*rows))


def test_a_repeated_key_beside_geometry_is_named_as_a_repeated_key() -> None:
    """Stored geometry is bytes, which the digest of reviewed rows cannot write."""
    name = next(table.name for table in KEYED if table.name not in KNOWN_ROWS)
    key = by_name(name).key
    row = (*_row(key, 1), b"INVENTED-geometry")
    with pytest.raises(ValueError, match=r"^duplicate_key$"):
        refuse_key_faults(_table(name, (*key, "geometry"), row, row))


def _first(record, names):
    for name, rows in sorted(record["tables"].items()):
        if name in names and rows:
            return name, rows
    raise AssertionError("the invented inputs hold no such table")


def _repeat(record) -> None:
    """Repeat the first row of the first keyed table that has one."""
    name, rows = _first(record, {table.name for table in KEYED} - set(KNOWN_ROWS))
    _again(record, name, rows)


def _repeat_open(record) -> None:
    """Repeat one row of a table that holds reviewed rows."""
    _again(record, *_first(record, set(KNOWN_ROWS)))


def _again(record, name, rows) -> None:
    rows.append(dict(rows[0]))
    tags = record.get("row_sources", {}).get(name)
    if tags is not None:
        tags.append(tags[0])


def _drop_key_column(record) -> None:
    """Take the last key column out of every row of one keyed table."""
    name, rows = _first(record, {table.name for table in KEYED} - set(KNOWN_ROWS))
    column = by_name(name).key[-1]
    for row in rows:
        del row[column]


FAULTS = [
    pytest.param(_repeat, "duplicate_key", id="repeated key"),
    # The open table also holds a reviewed empty key, and an empty key is named first.
    pytest.param(_repeat_open, "null_not_allowed", id="repeated row of an open table"),
    pytest.param(_drop_key_column, "column_mismatch", id="missing key column"),
]


@pytest.mark.parametrize(("change", "code"), FAULTS)
def test_the_producer_refuses_a_planted_key_fault(tmp_path, change, code) -> None:
    prepare_inputs(tmp_path, change=change)
    with pytest.raises(ValueError, match=rf"^{code}$"):
        producer.prepare(tmp_path)
    assert not (tmp_path / "assembly/release_candidate.json").exists()


@pytest.mark.parametrize(("change", "code"), FAULTS)
def test_the_release_build_refuses_an_older_approved_envelope(
    tmp_path, monkeypatch, change, code
) -> None:
    prepare_inputs(tmp_path, change=change)
    with monkeypatch.context() as older:
        older.setattr(producer, "refuse_key_faults", lambda table: None)
        approve(tmp_path)
        producer.produce(tmp_path)
    destination = tmp_path / "INVENTED-release"
    destination.mkdir()
    with pytest.raises(ValueError, match=rf"^{code}$"):
        assembly.build(tmp_path, destination)
    assert not list(destination.iterdir())
