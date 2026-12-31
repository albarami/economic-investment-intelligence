"""The release build refuses a table with an empty or a repeated declared key."""

from __future__ import annotations

from datetime import date

import pytest
from licence_release_fixture import prepare_inputs
from public_assembly_fixture import approve

from eii_core.manifest import CATALOGUE, ColumnSpec, by_name, written_by_privacy
from eii_custodian.conformance.release import _keys
from eii_custodian.conformance.release_tables import KEYS
from eii_custodian.conformance.tally import Tally
from eii_custodian.release import assembly, producer
from eii_custodian.release.declared_keys import OPEN_KEYS, refuse_key_faults
from eii_custodian.release.public_only import TableWrite
from eii_product.store.release_check import digest_rows

KEYED = tuple(
    table
    for table in CATALOGUE
    if table.manifest_class in {"public", "frame"}
    and not written_by_privacy(table)
    and table.name not in OPEN_KEYS
)


def _table(name: str, key: tuple[str, ...], *rows: tuple[object, ...]) -> TableWrite:
    columns = tuple(ColumnSpec(column, "string", True) for column in key)
    return TableWrite(
        name, columns, tuple(dict(zip(key, row, strict=True)) for row in rows)
    )


def _row(key: tuple[str, ...], number: int) -> tuple[object, ...]:
    return tuple(f"INVENTED-{number}-{column}" for column in key)


def test_only_the_two_tables_of_the_open_items_are_left_out() -> None:
    assert OPEN_KEYS == {"pub_customs_import", "pub_licence_cancelled"}
    assert len(KEYED) > 70
    assert "pub_dated_event" in {table.name for table in KEYED}


@pytest.mark.parametrize("table", KEYED, ids=lambda table: table.name)
def test_every_other_table_is_refused_on_an_empty_and_on_a_repeated_key(table) -> None:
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


def test_a_key_column_that_the_table_does_not_have_stops_the_loader() -> None:
    table = _table("pub_dated_event", ("source_key", "start"), ("INVENTED", "1"))
    refuse_key_faults(table)
    key = by_name(table.name).key
    with pytest.raises(KeyError, match="title"):
        digest_rows(table.rows, table.columns, key)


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


@pytest.mark.parametrize("name", sorted(OPEN_KEYS))
def test_the_two_open_tables_pass_as_they_are_released_today(name) -> None:
    key = next(table.key for table in CATALOGUE if table.name == name)
    refuse_key_faults(_table(name, key, _row(key, 1), _row(key, 1)))


def _repeat(record) -> str:
    """Repeat the first row of the first keyed table that has one."""
    names = {table.name for table in KEYED}
    for name, rows in sorted(record["tables"].items()):
        if name in names and rows:
            rows.append(dict(rows[0]))
            tags = record.get("row_sources", {}).get(name)
            if tags is not None:
                tags.append(tags[0])
            return name
    raise AssertionError("the invented inputs hold no keyed table")


def test_the_producer_refuses_a_repeated_key(tmp_path) -> None:
    prepare_inputs(tmp_path, change=_repeat)
    with pytest.raises(ValueError, match=r"^duplicate_key$"):
        producer.prepare(tmp_path)
    assert not (tmp_path / "assembly/release_candidate.json").exists()


def test_the_release_build_refuses_an_older_approved_envelope(
    tmp_path, monkeypatch
) -> None:
    prepare_inputs(tmp_path, change=_repeat)
    with monkeypatch.context() as older:
        older.setattr(producer, "refuse_key_faults", lambda table: None)
        approve(tmp_path)
        producer.produce(tmp_path)
    destination = tmp_path / "INVENTED-release"
    destination.mkdir()
    with pytest.raises(ValueError, match=r"^duplicate_key$"):
        assembly.build(tmp_path, destination)
    assert not list(destination.iterdir())
