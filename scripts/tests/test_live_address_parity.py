"""Offline proofs for the lead's live structured-address parity command."""

from __future__ import annotations

import io
import sys
import unittest
from collections.abc import Iterator
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import TYPE_CHECKING, cast
from unittest.mock import MagicMock

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import live_address_parity as live
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_product.api.address_search import AddressQuery, Reader, prepare_read
from store_spike_fixture import database_target

if TYPE_CHECKING:
    import duckdb


class MainHarness(unittest.TestCase):
    def call_main(self, args: list[str], env: dict[str, str]) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = live.main(args, env)
        return code, out.getvalue(), err.getvalue()


class ContractTests(MainHarness):
    def test_missing_environment(self) -> None:
        self.assertEqual(
            self.call_main([], {}),
            (1, "FAIL address-parity: database environment missing\n", ""),
        )

    @settings(max_examples=40, derandomize=True, database=None)
    @given(
        st.lists(st.text(max_size=24), min_size=1, max_size=4).filter(
            lambda args: args != ["--diverge"]
        )
    )
    def test_unknown_arguments_never_connect(self, args: list[str]) -> None:
        from unittest.mock import patch

        with patch("psycopg.connect") as connect:
            self.assertEqual(
                self.call_main(args, valid_env()),
                (
                    2,
                    "FAIL address-parity: usage: live_address_parity.py [--diverge]\n",
                    "",
                ),
            )
            connect.assert_not_called()

    def test_usage(self) -> None:
        for args in (["unknown"], ["--diverge", "--diverge"]):
            self.assertEqual(
                self.call_main(args, {}),
                (
                    2,
                    "FAIL address-parity: usage: live_address_parity.py [--diverge]\n",
                    "",
                ),
            )

    def test_invalid_and_non_loopback_environment(self) -> None:
        from unittest.mock import patch

        for raw, reason in (
            ("SYN-malformed", "database configuration invalid"),
            (
                synthetic_url("example.invalid:55440"),
                "database target is not project loopback",
            ),
        ):
            with patch("psycopg.connect") as connect:
                self.assertEqual(
                    self.call_main([], {"EII_DATABASE_URL": raw}),
                    (1, f"FAIL address-parity: {reason}\n", ""),
                )
                connect.assert_not_called()

    def test_engine_exception_is_redacted(self) -> None:
        from unittest.mock import patch

        with patch.object(
            live, "run_live", side_effect=RuntimeError("SYN-secret-canary")
        ):
            self.assertEqual(
                self.call_main([], valid_env()),
                (1, "FAIL address-parity: engine operation failed\n", ""),
            )

    def test_configuration_exception_is_redacted(self) -> None:
        from unittest.mock import patch

        with patch.object(
            live, "database_target", side_effect=ValueError("SYN-canary")
        ):
            self.assertEqual(
                self.call_main([], valid_env()),
                (1, "FAIL address-parity: engine operation failed\n", ""),
            )

    def test_missing_driver(self) -> None:
        from unittest.mock import patch

        with patch.object(live, "run_live", side_effect=ImportError("SYN-canary")):
            self.assertEqual(
                self.call_main([], valid_env()),
                (
                    1,
                    "FAIL address-parity: driver missing; install the engine group\n",
                    "",
                ),
            )


def synthetic_url(authority: str) -> str:
    return "postgresql://SYN-user" + "@" + authority + "/SYN-db"


def valid_env() -> dict[str, str]:
    return {"EII_DATABASE_URL": synthetic_url("127.0.0.1:55440")}


class FixtureTests(unittest.TestCase):
    def test_duck_every_case_and_exact_decimal(self) -> None:
        from decimal import Decimal

        from eii_product.api.address_search import AddressIndex, StoredAddressSearch

        with live.duck_fixture() as duck:
            search = StoredAddressSearch("embedded", live.reader(duck), live.LINEAGE)
            for name, query in live.CASES:
                with self.subTest(case=name):
                    self.assertEqual(
                        search.search(query), AddressIndex(live.ROWS).search(query)
                    )
            exact = search.search(live.CASES[0][1])
            self.assertEqual(exact.candidates[0].terms_read_on, "1999-12-31")
            self.assertEqual(
                exact.candidates[0].terms_read_on, live.LINEAGE["terms_read_on"]
            )
            self.assertNotEqual(
                exact.candidates[0].terms_read_on, exact.candidates[0].retrieved_on
            )
            self.assertEqual(exact.candidates[0].lon, Decimal("1.123456"))
            self.assertEqual(exact.candidates[0].lat, Decimal("2.654321"))
            cap = search.search(live.CASES[3][1])
            self.assertTrue(cap.truncated)
            self.assertEqual(len(cap.candidates), 5)
            self.assertEqual(
                [r.feature_key for r in cap.candidates],
                [f"fea-SYN-cap-{letter}" for letter in "abcde"],
            )
            subtypes = search.search(live.CASES[2][1])
            self.assertEqual(
                [r.building_subtype for r in subtypes.candidates], [None, "2"]
            )
            self.assertEqual(search.search(live.CASES[1][1]).status, "not-found")
            self.assertEqual(
                duck.execute(
                    "SELECT current_setting('enable_external_access'), current_setting('lock_configuration')"
                ).fetchall(),
                [(False, True)],
            )
            import duckdb

            for sql in ("SET threads = 1", "DELETE FROM app.pub_address_point"):
                with self.assertRaises(duckdb.Error):
                    duck.execute(sql)

    def test_diverged_fixture_differs_only_in_last_coordinate_decimal(self) -> None:
        from dataclasses import replace
        from decimal import Decimal

        from eii_product.api.address_search import StoredAddressSearch

        with live.duck_fixture() as base, live.duck_fixture(diverge=True) as changed:
            before = StoredAddressSearch(
                "embedded", live.reader(base), live.LINEAGE
            ).search(live.CASES[0][1])
            after = StoredAddressSearch(
                "embedded", live.reader(changed), live.LINEAGE
            ).search(live.CASES[0][1])
            self.assertNotEqual(before, after)
            self.assertEqual(
                after.candidates,
                (replace(before.candidates[0], lon=Decimal("1.123457")),),
            )

    def test_duck_files_removed_after_body_and_setup_failure(self) -> None:
        from unittest.mock import MagicMock, patch

        import duckdb

        real_connect = duckdb.connect
        with patch("duckdb.connect", wraps=real_connect) as connect:
            with self.assertRaisesRegex(RuntimeError, "SYN-body"):
                with live.duck_fixture():
                    path = Path(connect.call_args.args[0])
                    raise RuntimeError("SYN-body")
            self.assertFalse(path.parent.exists())
        for phase in (0, 1):
            writer, reader = MagicMock(), MagicMock()
            (writer, reader)[phase].execute.side_effect = RuntimeError("SYN-setup")
            with patch("duckdb.connect", side_effect=[writer, reader]) as connect:
                with (
                    self.assertRaisesRegex(RuntimeError, "SYN-setup"),
                    live.duck_fixture(),
                ):
                    self.fail("setup must refuse")
                writer.close.assert_called_once()
                if phase:
                    reader.close.assert_called_once()
                self.assertFalse(Path(connect.call_args.args[0]).parent.exists())


class PostgresTests(unittest.TestCase):
    def test_rollback_close_when_case_raises(self) -> None:
        from unittest.mock import patch

        pg, cleanup = fake_pg(), fake_pg()
        with patch("psycopg.connect", side_effect=[pg, cleanup]) as connect:
            with self.assertRaisesRegex(RuntimeError, "SYN-case"):
                with live.postgres_fixture(database_target(valid_env())):
                    raise RuntimeError("SYN-case")
        pg.rollback.assert_called_once()
        pg.close.assert_called_once()
        pg.commit.assert_not_called()
        cleanup.rollback.assert_called_once()
        cleanup.close.assert_called_once()
        self.assertEqual(connect.call_count, 2)
        self.assertEqual(connect.call_args.kwargs["connect_timeout"], 5)

    def test_schema_present_refuses_before_create(self) -> None:
        from unittest.mock import patch

        pg = fake_pg(present=True)
        with patch("psycopg.connect", return_value=pg) as connect:
            with self.assertRaisesRegex(live.ParityRefusal, "^target schema present$"):
                with live.postgres_fixture(database_target(valid_env())):
                    self.fail("existing schema must refuse")
        self.assertFalse(
            any("CREATE" in call.args[0] for call in pg.execute.call_args_list)
        )
        self.assertEqual(connect.call_count, 1)
        pg.rollback.assert_called_once()
        pg.close.assert_called_once()

    def test_cleanup_present_refuses(self) -> None:
        from unittest.mock import patch

        pg, cleanup = fake_pg(), fake_pg(present=True)
        with patch("psycopg.connect", side_effect=[pg, cleanup]):
            with self.assertRaisesRegex(live.ParityRefusal, "^cleanup not proved$"):
                with live.postgres_fixture(database_target(valid_env())):
                    pass
        cleanup.rollback.assert_called_once()
        cleanup.close.assert_called_once()

    def test_setup_and_rollback_failures_close_and_check_cleanup(self) -> None:
        from unittest.mock import patch

        for phase in ("setup", "rollback"):
            pg, cleanup = fake_pg(), fake_pg()
            if phase == "setup":
                pg.execute.side_effect = RuntimeError("SYN-setup")
            else:
                pg.rollback.side_effect = RuntimeError("SYN-rollback")
            with patch("psycopg.connect", side_effect=[pg, cleanup]):
                with self.assertRaisesRegex(RuntimeError, f"SYN-{phase}"):
                    with live.postgres_fixture(database_target(valid_env())):
                        pass
            pg.rollback.assert_called_once()
            pg.close.assert_called_once()


def fake_pg(*, present: bool = False) -> MagicMock:
    from unittest.mock import MagicMock

    pg = MagicMock()
    pg.execute.return_value.fetchall.return_value = [(present,)]
    pg.info.server_version = 180000
    return pg


class OrchestrationTests(MainHarness):
    def run_fake(
        self,
        args: list[str],
        *,
        mismatch_case: str | None = None,
        suppress_divergence: bool = False,
    ) -> tuple[tuple[int, str, str], list[tuple[str, str, str]]]:
        from contextlib import contextmanager
        from unittest.mock import patch

        from eii_product.api.address_search import AddressIndex

        pg, cleanup = fake_pg(), fake_pg()
        queries: list[tuple[str, str, str]] = []

        def pg_read(sql: str, values: tuple[str, str, str]) -> list[tuple[object, ...]]:
            bound = values
            queries.append(bound)
            query = AddressQuery(*bound)
            if mismatch_case and query == dict(live.CASES)[mismatch_case]:
                return (
                    []
                    if AddressIndex(live.ROWS).search(query).candidates
                    else [(live.VALUES[0][0], *bound, *live.VALUES[0][4:])]
                )
            return [
                live.row_values(row)
                for row in live.ROWS
                if (row.zone_number, row.street_number, row.building_number) == bound
            ][:6]

        original_reader, original_duck = live.reader, live.duck_fixture

        def read(connection: object) -> Reader:
            return (
                pg_read
                if connection is pg
                else original_reader(cast("duckdb.DuckDBPyConnection", connection))
            )

        @contextmanager
        def duck(*, diverge: bool = False) -> Iterator[duckdb.DuckDBPyConnection]:
            with original_duck(diverge=diverge and not suppress_divergence) as opened:
                yield opened

        with (
            patch("psycopg.connect", side_effect=[pg, cleanup]),
            patch.object(live, "reader", side_effect=read),
            patch.object(live, "duck_fixture", side_effect=duck),
        ):
            result = self.call_main(args, valid_env())
        return result, queries

    def test_every_case_is_compared(self) -> None:
        for name, _ in live.CASES:
            with self.subTest(case=name):
                (code, out, err), _ = self.run_fake([], mismatch_case=name)
                self.assertEqual(
                    (code, out, err), (3, f"FAIL address-parity: {name} differs\n", "")
                )

    def test_independent_index_is_compared(self) -> None:
        from unittest.mock import patch

        from eii_product.api.address_search import AddressResult

        with patch.object(live, "AddressIndex") as index:
            index.return_value.search.return_value = AddressResult("missing-source")
            (code, out, err), _ = self.run_fake([])
        self.assertEqual(
            (code, out, err),
            (3, "FAIL address-parity: exact-match differs\n", ""),
        )

    def test_pass_metadata_and_all_cases(self) -> None:
        import hashlib
        import json

        (code, out, err), queries = self.run_fake([])
        self.assertEqual((code, err), (0, ""))
        lines = out.splitlines()
        self.assertEqual(lines[0], "PASS address-parity: both engines match")
        self.assertEqual(len(lines), 2)
        evidence = json.loads(lines[1])
        self.assertEqual(
            evidence["fixture_sha256"], hashlib.sha256(live.FIXTURE_BYTES).hexdigest()
        )
        self.assertEqual(evidence["case_count"], len(live.CASES))
        for engine in ("postgres", "embedded"):
            sql, _ = prepare_read(engine, live.CASES[0][1])
            self.assertEqual(
                evidence[f"{engine}_read_sha256"],
                hashlib.sha256(sql.encode()).hexdigest(),
            )
        self.assertEqual(evidence["postgresql_server_version"], 180000)
        self.assertEqual(len(queries), len(live.CASES))
        for row in live.ROWS:
            self.assertNotIn(row.feature_key, out)
        self.assertEqual(
            set(evidence),
            {
                "fixture_sha256",
                "postgres_read_sha256",
                "embedded_read_sha256",
                "case_count",
                "duckdb",
                "psycopg",
                "postgresql_server_version",
            },
        )

    def test_divergence_detected(self) -> None:
        (code, out, err), _ = self.run_fake(["--diverge"])
        self.assertEqual(
            (code, out, err), (3, "FAIL address-parity: exact-match differs\n", "")
        )

    def test_undetected_divergence_refuses(self) -> None:
        (code, out, err), _ = self.run_fake(["--diverge"], suppress_divergence=True)
        self.assertEqual(
            (code, out, err),
            (1, "FAIL address-parity: divergence was not detected\n", ""),
        )
