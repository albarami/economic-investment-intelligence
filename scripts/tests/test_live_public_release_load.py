"""Offline halves of the public release load. No database and no skip."""

from __future__ import annotations

import ast
import json
import shutil
import tempfile
from collections.abc import Callable, Mapping, Sequence
from decimal import Decimal
from pathlib import Path

import live_public_release_load as live
import pytest

from eii_core.manifest import ColumnSpec
from eii_product.store.embedded import EmbeddedStore
from eii_product.store.loader import _parquet_rows, owner_connect_kwargs, run_load
from eii_product.store.registry import PACKAGED
from eii_product.store.release_check import (
    RELEASE_MANIFEST_COLUMNS,
    check_release,
    digest_rows,
    manifest_rows,
)

IDENTITY = "ab" * 32
SIX_PLACE_WAGE = Decimal("9876543210123456.987654")
URL = "postgresql://owner:invented-secret-token" + "@" + "127.0.0.1:55440/postgres"
OFF = "postgresql://owner:invented-secret-token" + "@" + "10.1.1.1:55440/postgres"


def test_usage_exits_2(capsys: pytest.CaptureFixture[str]) -> None:
    code = live.main(["--bogus"], {"EII_DATABASE_URL": URL}, connect=_boom)
    assert code == 2
    assert (
        capsys.readouterr().out
        == "FAIL public-release-load: usage: live_public_release_load.py [--diverge]\n"
    )


def test_parser_refusal_is_its_own_reason(capsys: pytest.CaptureFixture[str]) -> None:
    code = live.main([], {"EII_DATABASE_URL": "not-a-url"}, connect=_boom)
    assert code == 1
    assert (
        capsys.readouterr().out
        == "FAIL public-release-load: scheme is not postgresql or postgres\n"
    )


def test_host_off_loopback_never_connects(capsys: pytest.CaptureFixture[str]) -> None:
    code = live.main([], {"EII_DATABASE_URL": OFF}, connect=_boom)
    assert code == 1
    assert (
        capsys.readouterr().out
        == "FAIL public-release-load: EII_DATABASE_URL host is not 127.0.0.1\n"
    )


def test_proof_database_name() -> None:
    assert live.proof_database(IDENTITY) == "invented_r_" + IDENTITY[:16]


def test_drop_is_bound_to_the_fixture() -> None:
    database, schema, staging = live.drop_names(IDENTITY)
    assert database == "invented_r_" + IDENTITY[:16]
    assert schema == "r_" + IDENTITY[:16]
    assert staging == schema + "__loading"
    assert "postgres" not in {database, schema, staging}


def test_no_collected_test_needs_a_database() -> None:
    source = Path(__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    for node in ast.walk(tree):
        if isinstance(node, ast.Attribute) and node.attr in {"skip", "environ", "mark"}:
            message = "a collected test reaches the process environment or skips"
            raise AssertionError(message)
    del source


def test_manifest_only_load_both_stores(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    live.require_same_identity(IDENTITY, IDENTITY, IDENTITY)
    with pytest.raises(live._Stop):
        live.require_same_identity(IDENTITY, "cd" * 32, IDENTITY)
    assert _drive(monkeypatch, capsys, [])[0] == 0
    failed = _drive(monkeypatch, capsys, [], extra_table=True)
    assert failed[0] == 1
    assert "FAIL public-release-load: manifest_tables_mismatch\n" in failed[1]


def test_manifest_only_left_out_of_sequence(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    failed = _drive(monkeypatch, capsys, [], extra_table=True)
    assert failed[0] == 1
    assert failed[1].splitlines()[0] == (
        "FAIL public-release-load: manifest_tables_mismatch"
    )


def test_public_tables_parity(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    columns = (ColumnSpec("value", "int", False),)
    left = digest_rows(({"value": 15},), columns, ("value",))
    right = digest_rows(({"value": 15},), columns, ("value",))
    live.require_parity(left, right, 1, 1)
    changed = digest_rows(({"value": 16},), columns, ("value",))
    with pytest.raises(live._Stop):
        live.require_parity(left, changed, 1, 1)
    assert _drive(monkeypatch, capsys, [])[0] == 0
    valued = _drive(monkeypatch, capsys, [], rows=_changed_integer())
    assert valued[0] == 1
    assert "FAIL public-release-load: store_verification_failed\n" in valued[1]
    shaped = _drive(monkeypatch, capsys, [], rows=_changed_geometry())
    assert shaped[0] == 1
    assert "FAIL public-release-load: store_verification_failed\n" in shaped[1]


def test_wage_value_raw_both_stores() -> None:
    import public_release_fixture as fixture

    exact = ({"value": fixture.WAGE_RAW},)
    live.require_raw_value(exact, exact, "value", fixture.WAGE_RAW)
    integral, fractional = format(fixture.WAGE_RAW, "f").split(".")
    assert len(integral) == 16
    assert len(fractional) == 17
    six = ({"value": SIX_PLACE_WAGE},)
    columns = (ColumnSpec("value", "decimal(33,17)", False),)
    # The digest normaliser keeps six places, so it cannot tell the two apart.
    assert digest_rows(exact, columns, ("value",)) == digest_rows(
        six, columns, ("value",)
    )
    extra_zero = ({"value": Decimal(f"{fixture.WAGE_RAW:f}0")},)
    for left, right in (
        (exact, six),
        (six, exact),
        (exact, exact * 2),
        (exact, ()),
        (exact, extra_zero),
    ):
        with pytest.raises(live._Stop) as refused:
            live.require_raw_value(left, right, "value", fixture.WAGE_RAW)
        assert refused.value.reason == "wage_value_not_exact"
    text = ({"value": format(fixture.WAGE_RAW, "f")},)
    with pytest.raises(live._Stop, match=r"^wage_value_not_exact$"):
        live.require_raw_value(exact, text, "value", fixture.WAGE_RAW)


def test_wage_value_raw_refuses_a_six_place_store(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from functools import partial

    import public_release_fixture as fixture

    # Give even the pre-check command the same input as the PostgreSQL preset.
    monkeypatch.setattr(
        fixture, "build_fixture", partial(fixture.build_fixture, wage_raw=True)
    )
    assert _drive(monkeypatch, capsys, [])[0] == 0
    failed = _drive(monkeypatch, capsys, [], rows=_six_place_wage())
    assert failed[0] == 1
    assert failed[1].splitlines()[0] == (
        "FAIL public-release-load: wage_value_not_exact"
    )


def test_fixture_wage_raw_only_on_request(tmp_path: Path) -> None:
    import public_release_fixture as fixture

    from eii_custodian.release.public_only import TableWrite

    columns = (ColumnSpec("value", "decimal(33,17)", False),)
    wage = TableWrite("pub_wage_table", columns, ({"value": Decimal("1.2500")},))
    other = TableWrite("pub_other_invented", columns, ({"value": Decimal("1.2500")},))
    assert fixture._with_wage_raw(other) is other
    assert fixture._with_wage_raw(wage).rows == ({"value": fixture.WAGE_RAW},)
    preset = _preset()
    assert preset.rows["pub_wage_table"][0]["value"] == fixture.WAGE_RAW
    fixture.build_fixture(tmp_path)
    default = _parquet_rows(
        tmp_path / "tables/pub_wage_table.parquet", preset.columns[fixture.WAGE_TABLE]
    )
    assert default[0][fixture.WAGE_COLUMN] == Decimal("1.2500")


def test_each_store_holds_the_raw_wage(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    import public_release_fixture as fixture

    from eii_product.store.loader import _read_embedded, _read_postgres
    from eii_product.store.postgres import release_schema

    checks: list[str] = []
    readers: list[_RecordingPostgres] = []
    owners: list[_RecordingPostgres] = []
    readbacks: list[Sequence[Mapping[str, object]]] = []

    def before(name: str, folder: Path) -> None:
        checks.append(name)
        if name != "wage_value_raw_both_stores":
            return
        snapshot = tmp_path / "release.duckdb"
        shutil.copyfile(folder / "release.duckdb", snapshot)
        checked = check_release(folder)
        readbacks.append(_read_embedded(snapshot, checked)[fixture.WAGE_TABLE])
        schema = release_schema(str(checked.document["release_id"]))
        reader = readers[0]
        returned = _read_postgres(reader, checked, schema, live._postgis_schema(reader))
        readbacks.append(returned[fixture.WAGE_TABLE])

    code, out = _drive(
        monkeypatch, capsys, [], before_check=before, readers=readers, owners=owners
    )
    assert code == 0, out
    assert checks[:3] == [
        "manifest_only_load_both_stores",
        "wage_value_raw_both_stores",
        "public_tables_parity",
    ]
    assert json.loads(out.splitlines()[1])["checks_run"] == len(checks)
    embedded, returned = readbacks
    for rows in (embedded, _received_rows(owners[0], fixture.WAGE_TABLE), returned):
        (row,) = rows
        value = row[fixture.WAGE_COLUMN]
        assert type(value) is Decimal
        assert value == fixture.WAGE_RAW
        assert value.as_tuple() == fixture.WAGE_RAW.as_tuple()


def test_public_tables_parity_left_out_of_sequence(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    failed = _drive(monkeypatch, capsys, [], rows=_changed_integer())
    assert failed[0] == 1
    assert failed[1].splitlines()[0] == (
        "FAIL public-release-load: store_verification_failed"
    )


def test_receipt_complete_not_artefact(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    live.require_receipt("complete", IDENTITY, IDENTITY, False)
    with pytest.raises(live._Stop):
        live.require_receipt("complete", IDENTITY, IDENTITY, True)
    assert _drive(monkeypatch, capsys, [])[0] == 0
    failed = _drive(monkeypatch, capsys, [], before_check=_name_receipt)
    assert failed[0] == 1
    assert "FAIL public-release-load: receipt_not_complete\n" in failed[1]


def test_receipt_complete_left_out_of_sequence(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    failed = _drive(monkeypatch, capsys, [], before_check=_name_receipt)
    assert failed[0] == 1
    assert failed[1].splitlines()[0] == (
        "FAIL public-release-load: receipt_not_complete"
    )


def test_same_release_identity(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    live.require_same_identity(IDENTITY, IDENTITY, IDENTITY)
    assert _drive(monkeypatch, capsys, [])[0] == 0
    failed = _drive(monkeypatch, capsys, [], rows=_other_identity())
    assert failed[0] == 1
    assert "FAIL public-release-load: store_verification_failed\n" in failed[1]


def test_same_release_identity_left_out_of_sequence(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    failed = _drive(monkeypatch, capsys, [], rows=_other_identity())
    assert failed[0] == 1
    assert failed[1].splitlines()[0] == (
        "FAIL public-release-load: store_verification_failed"
    )


def test_loaded_geometry_has_srid_4326(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    live.require_srids((4326, 4326))
    with pytest.raises(live._Stop):
        live.require_srids((4326, 0))
    assert _drive(monkeypatch, capsys, [])[0] == 0
    failed = _drive(monkeypatch, capsys, [], srids=(0,))
    assert failed[0] == 1
    assert "FAIL public-release-load: store_verification_failed\n" in failed[1]


def test_loaded_geometry_left_out_of_sequence(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    failed = _drive(monkeypatch, capsys, [], srids=(0,))
    assert failed[0] == 1
    assert failed[1].splitlines()[0] == (
        "FAIL public-release-load: store_verification_failed"
    )


def test_configured_preflight_passes(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert _drive(monkeypatch, capsys, [])[0] == 0
    failed = _drive(monkeypatch, capsys, [], before_check=_pending_receipt)
    assert failed[0] == 1
    assert "FAIL public-release-load: preflight_failed\n" in failed[1]


def test_configured_preflight_left_out_of_sequence(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    failed = _drive(monkeypatch, capsys, [], before_check=_pending_receipt)
    assert failed[0] == 1
    assert failed[1].splitlines()[0] == "FAIL public-release-load: preflight_failed"


def test_unlisted_table_loads_nowhere_live(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    live.require_unlisted_refused(4, "unlisted_table extra_table")
    with pytest.raises(live._Stop):
        live.require_unlisted_refused(0, "unlisted_table extra_table")
    assert _drive(monkeypatch, capsys, [])[0] == 0
    failed = _drive(monkeypatch, capsys, [], schema_left=True)
    assert failed[0] == 1
    assert "FAIL public-release-load: unlisted_table\n" in failed[1]


def test_unlisted_table_left_out_of_sequence(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    failed = _drive(monkeypatch, capsys, [], schema_left=True)
    assert failed[0] == 1
    assert failed[1].splitlines()[0] == "FAIL public-release-load: unlisted_table"


def test_pass_output_is_the_same_bytes_twice(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    first = _drive(monkeypatch, capsys, [])
    second = _drive(monkeypatch, capsys, [])
    assert first[0] == 0
    assert second[0] == 0
    assert first[1] == second[1]
    lines = first[1].splitlines()
    assert len(lines) == 2
    assert lines[0] == "PASS public-release-load: both stores match"
    payload = json.loads(lines[1])
    assert set(payload) == {
        "checks_run",
        "digests_identical",
        "tables_compared",
        "tables_loaded",
    }
    for value in payload.values():
        assert type(value) is int or type(value) is bool


def test_diverge_exits_3_only_when_detected() -> None:
    assert live.classify_divergence(True, True) == 3
    assert live.classify_divergence(True, False) == 1
    assert live.classify_divergence(False, True) == 1


def test_diverge_on_equal_stores_exits_3(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = _drive(monkeypatch, capsys, ["--diverge"])
    assert code == 3
    assert out == "FAIL public-release-load: store_verification_failed\n"


def test_diverge_zero_changed_rows_exits_1(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = _drive(monkeypatch, capsys, ["--diverge"], before_check=_empty_reader)
    assert code == 1
    assert out == "FAIL public-release-load: divergence not detected\n"


def test_diverge_failing_baseline_exits_1(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code, out = _drive(monkeypatch, capsys, ["--diverge"], extra_table=True)
    assert code == 1
    assert out == "FAIL public-release-load: manifest_tables_mismatch\n"


def test_url_user_does_not_reach_the_loader() -> None:
    database = "invented_r_" + IDENTITY[:16]
    arguments = live.load_arguments("127.0.0.1", 55440, database)
    assert arguments == {"database": database, "host": "127.0.0.1", "port": 55440}
    kwargs = owner_connect_kwargs("127.0.0.1", 55440, database)
    assert "password" not in kwargs
    assert kwargs["user"] == "eii_owner"


def test_each_store_holds_the_fixture_receipt_terms(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    tmp_path: Path,
) -> None:
    """DuckDB and PostgreSQL each keep the fixture receipt's own terms pair."""
    import public_release_fixture as fixture

    from eii_product.store.loader import _read_embedded
    from eii_product.store.release_check import CheckedRelease, check_release

    copied = _copied_rows()
    readers: list[_RecordingPostgres] = []
    owners: list[_RecordingPostgres] = []
    snapshot = tmp_path / "release.duckdb"
    checked_hold: list[CheckedRelease] = []

    def before(name: str, folder: Path) -> None:
        if name != "source_registry_terms":
            return
        shutil.copyfile(folder / "release.duckdb", snapshot)
        checked_hold.append(check_release(folder))

    code, out = _drive(
        monkeypatch,
        capsys,
        [],
        rows=copied,
        before_check=before,
        readers=readers,
        owners=owners,
    )
    receipts = fixture.source_receipts()
    duckdb_rows = _read_embedded(snapshot, checked_hold[0])["source_registry"]
    _assert_receipt_terms(duckdb_rows, receipts)
    _assert_receipt_terms(readers[0].rows["source_registry"], receipts)
    _assert_receipt_terms(_received_rows(owners[0], "source_registry"), receipts)
    assert code == 0
    assert "source_terms_mismatch" not in out


def test_duckdb_terms_discrepancy_names_duckdb(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A DuckDB terms readback that is not the receipt names only that store."""
    code, out = _drive(
        monkeypatch,
        capsys,
        [],
        before_check=_terms_before(duckdb=True, postgres_rows=None),
    )
    assert code == 1
    assert out == "FAIL public-release-load: source_terms_mismatch duckdb\n"


def test_postgres_terms_discrepancy_names_postgres(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """A PostgreSQL terms readback that is not the receipt names only that store."""
    copied = _copied_rows()
    code, out = _drive(
        monkeypatch,
        capsys,
        [],
        rows=copied,
        before_check=_terms_before(duckdb=False, postgres_rows=copied),
    )
    assert code == 1
    assert out == "FAIL public-release-load: source_terms_mismatch postgres\n"


def test_both_stores_terms_discrepancy_names_both(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Terms readbacks that differ in both stores name duckdb and postgres."""
    copied = _copied_rows()
    code, out = _drive(
        monkeypatch,
        capsys,
        [],
        rows=copied,
        before_check=_terms_before(duckdb=True, postgres_rows=copied),
    )
    assert code == 1
    assert out == "FAIL public-release-load: source_terms_mismatch duckdb postgres\n"


def test_terms_column_gap_loads_in_neither_duckdb_nor_postgres(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A registry missing terms_words is refused before either store loads."""
    _assert_omitted_terms_column_refuses_load(
        tmp_path / "release", monkeypatch, capsys, "terms_words"
    )


def test_terms_read_on_column_gap_loads_in_neither_store(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A registry missing terms_read_on is refused before either store loads."""
    _assert_omitted_terms_column_refuses_load(
        tmp_path / "release", monkeypatch, capsys, "terms_read_on"
    )


_NOT_ON_RECEIPT = "INVENTED terms not on this receipt"


def _terms_before(
    *,
    duckdb: bool,
    postgres_rows: dict[str, tuple[dict[str, object], ...]] | None,
) -> Callable[[str, Path], None]:
    def before(name: str, folder: Path) -> None:
        if name != "source_registry_terms":
            return
        if duckdb:
            _shift_duckdb_terms(folder)
        if postgres_rows is not None:
            _shift_registry_terms(postgres_rows)

    return before


def _shift_registry_terms(rows: dict[str, tuple[dict[str, object], ...]]) -> None:
    table = [dict(row) for row in rows["source_registry"]]
    table[0]["terms_words"] = _NOT_ON_RECEIPT
    rows["source_registry"] = tuple(table)


def _shift_duckdb_terms(folder: Path) -> None:
    import duckdb

    connection = duckdb.connect(str(folder / "release.duckdb"))
    try:
        connection.execute(
            "UPDATE source_registry SET terms_words = ?",
            [_NOT_ON_RECEIPT],
        )
    finally:
        connection.close()


def _assert_receipt_terms(
    rows: Sequence[Mapping[str, object]],
    receipts: Sequence[Mapping[str, str]],
) -> None:
    by_source: dict[str, Mapping[str, object]] = {}
    for row in rows:
        source_id = row.get("source_id")
        if type(source_id) is not str:
            message = "source_id is not text"
            raise AssertionError(message)
        by_source[source_id] = row
    assert tuple(by_source) == tuple(item["source_id"] for item in receipts)
    for receipt in receipts:
        row = by_source[receipt["source_id"]]
        assert row.get("terms_words") == receipt["terms_words"]
        assert row.get("terms_read_on") == receipt["terms_read_on"]


def _received_rows(
    connection: _RecordingPostgres, table: str
) -> tuple[dict[str, object], ...]:
    columns = connection.columns[table]
    stored = connection.received.get(table, ())
    return tuple(
        {column.name: values[index] for index, column in enumerate(columns)}
        for values in stored
    )


def _assert_omitted_terms_column_refuses_load(
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    column: str,
) -> None:
    from unittest.mock import Mock

    from public_release_fixture import invented_terms_release

    from eii_product.store import loader

    invented_terms_release(folder, omit=column)
    connect, postgres, embedded = Mock(), Mock(), Mock()
    monkeypatch.setattr(loader, "_stage_postgres", postgres)
    monkeypatch.setattr(loader, "_stage_embedded", embedded)
    code = loader.run_load(
        folder, host="127.0.0.1", port=1, database="INVENTED", connect=connect
    )
    captured = capsys.readouterr()
    connect.assert_not_called()
    postgres.assert_not_called()
    embedded.assert_not_called()
    assert not (folder / loader.READER_NAME).exists()
    assert not (folder / loader.PARTIAL_READER).exists()
    assert not (folder / "load_receipt.json").exists()
    assert code == 4
    refused = f"FAIL load-release: source_terms_column {column}"
    assert refused in captured.err.splitlines()


def _boom(*_args: object, **_kwargs: object) -> object:
    message = "connection was opened"
    raise AssertionError(message)


class _Preset:
    def __init__(
        self,
        rows: dict[str, tuple[dict[str, object], ...]],
        names: tuple[str, ...],
        columns: dict[str, tuple[ColumnSpec, ...]],
    ) -> None:
        self.rows = rows
        self.names = names
        self.columns = columns


_CACHED: _Preset | None = None


def _preset() -> _Preset:
    global _CACHED
    if _CACHED is not None:
        return _CACHED
    import public_release_fixture as fixture

    from eii_product.store.loader import _parquet_rows
    from eii_product.store.release_check import check_release

    folder = Path(tempfile.mkdtemp(prefix="invented-preset-"))
    try:
        fixture.build_fixture(folder, wage_raw=True)
        checked = check_release(folder)
        rows: dict[str, tuple[dict[str, object], ...]] = {}
        tables = checked.document["tables"]
        for name, columns in checked.schemas.items():
            file = ""
            if type(tables) is list:
                for entry in tables:
                    if type(entry) is dict and entry.get("name") == name:
                        found = entry.get("file")
                        if type(found) is str:
                            file = found
            rows[name] = tuple(
                dict(row) for row in _parquet_rows(folder / file, columns)
            )
        rows["release_manifest"] = tuple(
            dict(row) for row in manifest_rows(checked.document)
        )
        _CACHED = _Preset(rows, tuple(sorted(rows)), dict(checked.schemas))
        return _CACHED
    finally:
        shutil.rmtree(folder, ignore_errors=True)


def _copied_rows() -> dict[str, tuple[dict[str, object], ...]]:
    preset = _preset()
    return {
        name: tuple(dict(row) for row in table) for name, table in preset.rows.items()
    }


def _changed_integer() -> dict[str, tuple[dict[str, object], ...]]:
    rows = _copied_rows()
    table = [dict(row) for row in rows["pub_licence_active"]]
    value = table[0]["active_count"]
    if type(value) is not int:
        message = "active_count is not an integer"
        raise AssertionError(message)
    table[0]["active_count"] = value + 1
    rows["pub_licence_active"] = tuple(table)
    return rows


def _six_place_wage() -> dict[str, tuple[dict[str, object], ...]]:
    import public_release_fixture as fixture

    rows = _copied_rows()
    table = [dict(row) for row in rows[fixture.WAGE_TABLE]]
    value = table[0][fixture.WAGE_COLUMN]
    if value != fixture.WAGE_RAW:
        message = "the preset wage value is not the 17-place fixture value"
        raise AssertionError(message)
    table[0][fixture.WAGE_COLUMN] = SIX_PLACE_WAGE
    rows[fixture.WAGE_TABLE] = tuple(table)
    return rows


def _changed_geometry() -> dict[str, tuple[dict[str, object], ...]]:
    rows = _copied_rows()
    table = [dict(row) for row in rows["district"]]
    value = table[0]["geometry"]
    if type(value) is not bytes or len(value) == 0:
        message = "district geometry is not bytes"
        raise AssertionError(message)
    raw = bytearray(value)
    raw[-1] ^= 1
    table[0]["geometry"] = bytes(raw)
    rows["district"] = tuple(table)
    return rows


def _other_identity() -> dict[str, tuple[dict[str, object], ...]]:
    rows = _copied_rows()
    table = [dict(row) for row in rows["release_manifest"]]
    for row in table:
        row["release_id"] = "cd" * 32
    rows["release_manifest"] = tuple(table)
    return rows


def _name_receipt(name: str, folder: Path) -> None:
    if name != "receipt_complete_not_artefact":
        return
    path = folder / "manifest.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    if type(document) is not dict:
        message = "manifest is not an object"
        raise AssertionError(message)
    artefacts = document.get("artefacts")
    if type(artefacts) is not list:
        artefacts = []
    artefacts.append({"path": "load_receipt.json", "sha256": "ab" * 32})
    document["artefacts"] = artefacts
    path.write_text(json.dumps(document), encoding="utf-8")


def _pending_receipt(name: str, folder: Path) -> None:
    if name != "configured_preflight_passes":
        return
    path = folder / "load_receipt.json"
    document = json.loads(path.read_text(encoding="utf-8"))
    if type(document) is not dict:
        message = "receipt is not an object"
        raise AssertionError(message)
    document["state"] = "pending"
    path.write_text(json.dumps(document), encoding="utf-8")


def _empty_reader(name: str, folder: Path) -> None:
    if name != "diverge":
        return
    import duckdb

    connection = duckdb.connect(str(folder / "release.duckdb"))
    try:
        listed = connection.execute(
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'main' AND table_type = 'BASE TABLE'"
        ).fetchall()
        for (table,) in listed:
            if type(table) is str and table != "release_manifest":
                connection.execute(f'DELETE FROM "{table}"')
    finally:
        connection.close()


def _drive(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    args: list[str],
    *,
    rows: Mapping[str, Sequence[Mapping[str, object]]] | None = None,
    extra_table: bool = False,
    srids: tuple[int, ...] | None = None,
    schema_left: bool = False,
    before_check: Callable[[str, Path], None] | None = None,
    readers: list[_RecordingPostgres] | None = None,
    owners: list[_RecordingPostgres] | None = None,
) -> tuple[int, str]:
    preset = _preset()
    supplied = preset.rows if rows is None else rows
    state = {"n": 0}

    def connect(_target: object, _database: str) -> object:
        state["n"] += 1
        if state["n"] == 3:
            reader = _RecordingPostgres(
                supplied,
                names=preset.names,
                columns=preset.columns,
                extra_table=extra_table,
                srids=srids,
                schema_left=schema_left,
            )
            if readers is not None:
                readers.append(reader)
            return reader
        return _ControlConnection()

    def owner_connect() -> Callable[..., object]:
        def inner(**_kwargs: object) -> object:
            owner = _RecordingPostgres(
                preset.rows, names=preset.names, columns=preset.columns
            )
            if owners is not None:
                owners.append(owner)
            return owner

        return inner

    monkeypatch.setattr(live, "_owner_connect", owner_connect)
    code = live.main(
        args,
        {"EII_DATABASE_URL": URL},
        connect=connect,
        before_check=before_check,
    )
    return code, capsys.readouterr().out


class _ControlConnection:
    stand_in = True
    autocommit = True

    def execute(self, sql: str, _params: object = None) -> list[tuple[object, ...]]:
        if "pg_database" in sql:
            return []
        if "pg_roles" in sql:
            return [(1,)]
        return []

    def close(self) -> None:
        """The command closes every connection it opened."""


class _Cursor:
    def __init__(self, owner: _RecordingPostgres) -> None:
        self._owner = owner
        self._rows: list[tuple[object, ...]] = []
        self.description: tuple[tuple[str], ...] | None = None

    def execute(self, sql: str, params: object = None) -> object:
        self._rows = self._owner.execute(sql, params)
        self.description = None if len(self._rows) == 0 else (("value",),)
        return None

    def fetchone(self) -> tuple[object, ...] | None:
        if len(self._rows) == 0:
            return None
        return self._rows[0]

    def fetchall(self) -> list[tuple[object, ...]]:
        return list(self._rows)

    def close(self) -> None:
        """The adapter closes the cursor it opened."""


class _RecordingPostgres:
    stand_in = True
    autocommit = True

    def __init__(
        self,
        rows: Mapping[str, Sequence[Mapping[str, object]]],
        *,
        names: Sequence[str],
        columns: Mapping[str, Sequence[ColumnSpec]],
        extra_table: bool = False,
        srids: tuple[int, ...] | None = None,
        schema_left: bool = False,
    ) -> None:
        self.rows = rows
        self.names = list(names)
        if extra_table:
            self.names.append("invented_extra")
        self.columns = columns
        self.srids = srids
        self.schema_left = schema_left
        self.received: dict[str, tuple[tuple[object, ...], ...]] = {}

    def execute(self, sql: str, params: object = None) -> list[tuple[object, ...]]:
        if "rolsuper" in sql:
            return [("eii_owner", False)]
        if "extnamespace" in sql:
            return [("public",)]
        if "pg_extension" in sql:
            return [("plpgsql",), ("postgis",)]
        if "pg_namespace" in sql:
            if self.schema_left:
                return [("r_left",)]
            return []
        if "pg_database" in sql:
            return []
        if "pg_roles" in sql:
            return [(1,)]
        if "set_config" in sql and type(params) is tuple and len(params) > 0:
            return [(params[0],)]
        if "ST_SRID" in sql:
            table = _quoted_table(sql)
            if self.srids is not None and table in {"district", "grid_cell"}:
                return [(value,) for value in self.srids]
            return [(4326,) for _ in self.rows.get(table, ())]
        if "information_schema.tables" in sql:
            return [(name,) for name in self.names]
        if sql.strip() == "SELECT 1":
            return [(1,)]
        if sql.startswith("SELECT"):
            table = _quoted_table(sql)
            columns: Sequence[ColumnSpec] | None
            if table == "release_manifest":
                columns = RELEASE_MANIFEST_COLUMNS
            else:
                columns = self.columns.get(table)
            if columns is None:
                return []
            return [
                tuple(row[column.name] for column in columns)
                for row in self.rows.get(table, ())
            ]
        return []

    def copy_rows(self, sql: str, rows: object) -> None:
        if type(rows) is not list:
            message = "copied rows are not a list"
            raise AssertionError(message)
        name, _separator, _rest = sql.split('."', 1)[1].partition('"')
        self.received[name] = tuple(tuple(row) for row in rows)

    def cursor(self) -> _Cursor:
        return _Cursor(self)

    def close(self) -> None:
        """The command closes every connection it opened."""


def _quoted_table(sql: str) -> str:
    marker = '."'
    if marker not in sql:
        return ""
    return sql.rsplit(marker, 1)[1].rstrip('"')


def load_recorded_release(folder: Path) -> None:
    """Replay one built folder through the recording stand-in. No database is opened."""
    checked = check_release(folder)
    rows: dict[str, tuple[dict[str, object], ...]] = {}
    tables = checked.document["tables"]
    for name, columns in checked.schemas.items():
        file = ""
        if type(tables) is list:
            for entry in tables:
                if type(entry) is dict and entry.get("name") == name:
                    found = entry.get("file")
                    if type(found) is str:
                        file = found
        rows[name] = tuple(dict(row) for row in _parquet_rows(folder / file, columns))
    rows["release_manifest"] = tuple(
        dict(row) for row in manifest_rows(checked.document)
    )
    connection = _RecordingPostgres(rows, names=tuple(rows), columns=checked.schemas)
    if (
        run_load(
            folder,
            host="invented.invalid",
            port=1,
            database="INVENTED",
            connect=lambda **kw: connection,
        )
        != 0
    ):
        raise RuntimeError("invented_release_load_refused")


def embedded_fixture_store(folder: Path, release_id: str) -> EmbeddedStore:
    """Replay a built fixture through the real loader onto the embedded store.

    The recorded Postgres stand-in drives ``run_load`` exactly as the mounted
    offline tests do; no database or network is touched.
    """
    load_recorded_release(folder)
    return EmbeddedStore(folder / "release.duckdb", release_id, PACKAGED)


def test_parser_fixed_outcomes_stay_distinct(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert live._target({"EII_DATABASE_URL": URL}).host == "127.0.0.1"
    for url, expected in (
        (
            URL.replace("postgresql:", "https:", 1),
            "scheme is not postgresql or postgres",
        ),
        (URL + "?extra=INVENTED", "query or fragment not allowed"),
        (URL.replace("127.0.0.1", "127.0.0.1,127.0.0.2"), "more than one host"),
        (URL.replace("127.0.0.1", ""), "no host"),
        (URL.replace("127.0.0.1", "[127.0.0.1"), "cannot be parsed"),
        (URL.replace(":55440", ":wrong"), "port is not a number from 1 to 65535"),
        (URL.replace(":55440", ""), "no port"),
        (URL.replace("owner:invented-secret-token@", ""), "no user"),
        (URL.replace("/postgres", "/"), "no database name"),
        (
            URL.replace("owner:", "own%00er:", 1),
            "user, password or database holds a NUL character",
        ),
        (OFF, "EII_DATABASE_URL host is not 127.0.0.1"),
    ):
        assert live.main([], {"EII_DATABASE_URL": url}, connect=_boom) == 1
        assert capsys.readouterr().out == "FAIL public-release-load: " + expected + "\n"
