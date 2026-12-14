"""Release source_registry terms stay each receipt's own words and date read."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.test_release_producer import change_phase, two_source_inputs
from public_assembly_fixture import dump, inputs

from eii_core.manifest import ColumnSpec
from eii_core.source_chain import SOURCE_KEYS
from eii_custodian.release import producer
from eii_custodian.release.public_only import TableWrite, write_public_only
from eii_product.store.release_check import ReleaseRefusal, check_release

_WORDS = "terms to be read"
_READ_ON = "pending"
_OTHER_WORDS = "INVENTED other publisher terms"
_OTHER_READ_ON = "2026-06-07"
_RETRIEVED = "2026-01-02"
_SOURCE = "INVENTED-source"
_SECOND = "INVENTED-second"


def test_two_invented_sources_keep_their_own_terms(tmp_path: Path) -> None:
    """Each source's registry row keeps that receipt's pair, not the other's."""
    spec = two_source_inputs(tmp_path)
    change_phase(
        tmp_path,
        lambda phase: phase["tables"]["pub_bank_credit"][0].update(source_id=_SOURCE),
    )
    _set_terms(tmp_path, spec, _SOURCE, _WORDS, _READ_ON)
    _set_terms(tmp_path, spec, _SECOND, _OTHER_WORDS, _OTHER_READ_ON)
    document = producer.prepare(tmp_path)
    first = _registry_row(document, _SOURCE)
    second = _registry_row(document, _SECOND)
    assert first.get("terms_words") == _WORDS
    assert first.get("terms_read_on") == _READ_ON
    assert second.get("terms_words") == _OTHER_WORDS
    assert second.get("terms_read_on") == _OTHER_READ_ON
    assert first.get("retrieved_on") == _RETRIEVED
    assert first.get("terms_read_on") != first.get("retrieved_on")
    assert second.get("terms_read_on") != second.get("retrieved_on")
    names = _column_names(document)
    basis = names.index("licence_basis")
    assert names[basis + 1 : basis + 4] == [
        "terms_words",
        "terms_read_on",
        "retrieved_on",
    ]
    for field in ("terms_words", "terms_read_on"):
        column = _column(document, field)
        assert column["logical_type"] == "string"
        assert column["nullable"] is True


@pytest.mark.parametrize("field", ["terms_words", "terms_read_on"])
def test_terms_field_not_given_is_refused(tmp_path: Path, field: str) -> None:
    """One absent terms field refuses the release before any file is written."""
    spec = inputs(tmp_path)
    _set_terms(tmp_path, spec, _SOURCE, _WORDS, _READ_ON)
    _change_term(tmp_path, spec, _SOURCE, field, None, drop=True)
    _expect_chain(tmp_path)


@pytest.mark.parametrize("field", ["terms_words", "terms_read_on"])
def test_terms_field_not_a_string_is_refused(tmp_path: Path, field: str) -> None:
    """One non-string terms field refuses. The other field stays valid."""
    spec = inputs(tmp_path)
    _set_terms(tmp_path, spec, _SOURCE, _WORDS, _READ_ON)
    _change_term(tmp_path, spec, _SOURCE, field, 5)
    _expect_chain(tmp_path)


@pytest.mark.parametrize(
    ("field", "value"),
    [("terms_words", ""), ("terms_read_on", ""), ("terms_words", "   ")],
)
def test_terms_field_empty_is_refused(tmp_path: Path, field: str, value: str) -> None:
    """An empty or blank terms field refuses. The other field stays valid."""
    spec = inputs(tmp_path)
    _set_terms(tmp_path, spec, _SOURCE, _WORDS, _READ_ON)
    _change_term(tmp_path, spec, _SOURCE, field, value)
    _expect_chain(tmp_path)


@pytest.mark.parametrize(
    "read_on",
    ["2026/06/07", "2026-13-01", "2026-02-31", "2026" + "0607"],
)
def test_terms_read_on_wrong_form_is_refused(tmp_path: Path, read_on: str) -> None:
    """A terms-read value that is not a calendar date or pending refuses."""
    spec = inputs(tmp_path)
    _set_terms(tmp_path, spec, _SOURCE, _WORDS, _READ_ON)
    _change_term(tmp_path, spec, _SOURCE, "terms_read_on", read_on)
    _expect_chain(tmp_path)


def test_retrieved_on_placed_in_terms_read_on_is_refused(tmp_path: Path) -> None:
    """The receipt holds pending. The retrieval instant is not the terms date."""
    spec = inputs(tmp_path)
    _set_terms(tmp_path, spec, _SOURCE, _WORDS, _READ_ON)
    receipt = _change_term(
        tmp_path, spec, _SOURCE, "terms_read_on", "2026-01-02T00:00:00Z"
    )
    assert receipt["retrieved_utc"] == "2026-01-02T00:00:00Z"
    assert receipt["terms_read_on"] != _READ_ON
    _expect_chain(tmp_path)


def test_terms_read_on_stays_the_receipt_not_the_retrieval_date(
    tmp_path: Path,
) -> None:
    """pending is kept. The retrieval date 2026-01-02 is a different value."""
    spec = inputs(tmp_path)
    _set_terms(tmp_path, spec, _SOURCE, _WORDS, _READ_ON)
    document = producer.prepare(tmp_path)
    row = _registry_row(document, _SOURCE)
    assert row.get("terms_read_on") == _READ_ON, "producer_chain_incomplete"
    assert row.get("retrieved_on") == _RETRIEVED
    assert row.get("terms_read_on") != row.get("retrieved_on")


@pytest.mark.parametrize("column", ["terms_words", "terms_read_on"])
def test_release_missing_one_terms_column_is_refused(
    tmp_path: Path, column: str
) -> None:
    """A source_registry schema without one terms column is refused by name."""
    release_missing_terms_column(tmp_path, column)
    with pytest.raises(ReleaseRefusal) as caught:
        check_release(tmp_path)
    assert caught.value.reason == "source_terms_column"
    assert caught.value.detail == column


@pytest.mark.parametrize("column", ["terms_words", "terms_read_on"])
def test_public_row_null_terms_is_refused(tmp_path: Path, column: str) -> None:
    """A Public row with one null terms value is refused by name."""
    _release(tmp_path, null=column)
    with pytest.raises(ReleaseRefusal) as caught:
        check_release(tmp_path)
    assert caught.value.reason == "source_terms_empty"
    assert caught.value.detail == column


@pytest.mark.parametrize("column", ["terms_words", "terms_read_on"])
def test_public_row_empty_terms_is_refused(tmp_path: Path, column: str) -> None:
    """A Public row with one empty terms value is refused by name."""
    _release(tmp_path, empty=column)
    with pytest.raises(ReleaseRefusal) as caught:
        check_release(tmp_path)
    assert caught.value.reason == "source_terms_empty"
    assert caught.value.detail == column


def test_chain_rows_include_both_terms_columns(tmp_path: Path) -> None:
    """The source-chain read of source_registry selects both terms columns."""
    from eii_product.store.release_shape import _chain_rows

    _release(tmp_path)
    checked = check_release(tmp_path)
    path = tmp_path / "tables" / "source_registry.parquet"
    rows = _chain_rows(path, "source_registry", checked.schemas["source_registry"])
    assert rows[0].get("terms_words") == "INVENTED terms of this receipt"
    assert rows[0].get("terms_read_on") == "2026-04-05"


def release_missing_terms_column(folder: Path, column: str) -> None:
    """Write a public release whose source_registry schema omits one column."""
    _release(folder, drop=column)


def _expect_chain(cache: Path) -> None:
    with pytest.raises(ValueError, match=r"^producer_chain_incomplete$"):
        producer.prepare(cache)
    for name in ("release_candidate.json", "release.json", "release_review.json"):
        assert not (cache / "assembly" / name).exists()


def _set_terms(
    cache: Path, spec: dict[str, object], source_id: str, words: str, read_on: str
) -> None:
    _change_term(cache, spec, source_id, "terms_words", words)
    _change_term(cache, spec, source_id, "terms_read_on", read_on)


def _change_term(
    cache: Path,
    spec: dict[str, object],
    source_id: str,
    field: str,
    value: object,
    *,
    drop: bool = False,
) -> dict[str, object]:
    sources = spec["sources"]
    if not isinstance(sources, dict):
        message = "spec sources"
        raise AssertionError(message)
    held = sources[source_id]
    if not isinstance(held, dict):
        message = "spec source"
        raise AssertionError(message)
    ref = held["receipt"]
    if not isinstance(ref, dict) or not isinstance(ref.get("path"), str):
        message = "receipt ref"
        raise AssertionError(message)
    path = cache / ref["path"]
    receipt = json.loads(path.read_bytes())
    if not isinstance(receipt, dict):
        message = "receipt"
        raise AssertionError(message)
    if drop:
        receipt.pop(field, None)
    else:
        receipt[field] = value
    ref["sha256"] = dump(path, receipt)
    dump(cache / "review/release_spec.json", spec)
    return receipt


def _registry_row(document: dict[str, object], source_id: str) -> dict[str, object]:
    tables = document["tables"]
    if not isinstance(tables, list):
        message = "tables"
        raise AssertionError(message)
    for item in tables:
        if isinstance(item, dict) and item.get("name") == "source_registry":
            rows = item["rows"]
            if isinstance(rows, list):
                for row in rows:
                    if isinstance(row, dict) and row.get("source_id") == source_id:
                        return row
    message = "registry row"
    raise AssertionError(message)


def _column_names(document: dict[str, object]) -> list[str]:
    columns = _registry_columns(document)
    names: list[str] = []
    for column in columns:
        name = column.get("name")
        if isinstance(name, str):
            names.append(name)
    return names


def _column(document: dict[str, object], field: str) -> dict[str, object]:
    for column in _registry_columns(document):
        if column.get("name") == field:
            return column
    message = field
    raise AssertionError(message)


def _registry_columns(document: dict[str, object]) -> list[dict[str, object]]:
    tables = document["tables"]
    if not isinstance(tables, list):
        message = "tables"
        raise AssertionError(message)
    for item in tables:
        if isinstance(item, dict) and item.get("name") == "source_registry":
            columns = item["columns"]
            if isinstance(columns, list):
                return [column for column in columns if isinstance(column, dict)]
    message = "columns"
    raise AssertionError(message)


def _release(
    folder: Path,
    *,
    drop: str | None = None,
    null: str | None = None,
    empty: str | None = None,
) -> None:
    source = {
        "licence": "INVENTED-licence",
        "licence_basis": "INVENTED-basis",
        "publisher": "INVENTED-publisher",
        "retrieved_on": "2026-01-02",
        "sha256": "ab" * 32,
        "source_id": "src-invented",
        "title": "INVENTED-dataset",
        "url": "https://invented.invalid/page",
    }
    terms: dict[str, object] = {
        "terms_words": "INVENTED terms of this receipt",
        "terms_read_on": "2026-04-05",
    }
    if empty is not None:
        terms[empty] = ""
    if null is not None:
        terms[null] = None
    if drop is not None:
        del terms[drop]
    row: dict[str, object] = dict(source)
    row.update(terms)
    row["kind"] = "public_dataset"
    columns = [ColumnSpec(key, "string", False) for key in SOURCE_KEYS]
    columns.extend(ColumnSpec(name, "string", True) for name in terms if name != "kind")
    columns.append(ColumnSpec("kind", "string", False))
    census = TableWrite(
        "pub_census_national",
        (
            ColumnSpec("period", "string", False),
            ColumnSpec("indicator", "string", False),
            ColumnSpec("value", "decimal(18,4)", False),
            ColumnSpec("unit", "string", False),
            ColumnSpec("source_id", "string", False),
        ),
        (
            {
                "indicator": "INVENTED-indicator",
                "period": "2020",
                "source_id": "src-invented",
                "unit": "persons",
                "value": Decimal("1.2500"),
            },
        ),
    )
    registry = TableWrite("source_registry", tuple(columns), (row,))
    lineage = TableWrite(
        "fact_lineage",
        (
            ColumnSpec("lineage_id", "string", False),
            ColumnSpec("source_id", "string", False),
            ColumnSpec("table_name", "string", False),
            ColumnSpec("transform", "string", False),
        ),
        (
            {
                "lineage_id": "lin_pub_census_national",
                "source_id": "src-invented",
                "table_name": "pub_census_national",
                "transform": "invented.module.hold@v1",
            },
        ),
    )
    write_public_only(
        folder,
        {
            "build_id": "build-invented",
            "built_at": "2026-01-02T00:00:00Z",
            "code_version": "invented-code",
            "engine_versions": {
                "duckdb": "2.0.0",
                "postgis_target": "3.6",
                "python": "3.14",
            },
            "release_contract_version": "release.v1",
            "release_kind": "public_only",
            "rules_version_id": "invented-rules",
        },
        (source,),
        (census, registry, lineage),
    )
