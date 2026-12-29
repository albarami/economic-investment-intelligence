"""The register predicates, one row at a time and whole keys in sorted logs."""

from contextlib import ExitStack, closing
from itertools import groupby
from operator import itemgetter
from pathlib import Path
from typing import Self

from eii_custodian.conformance.constants import (
    ADDRESS_RESOLVED_MINIMUM,
    CONTRACT_TABLES,
    INTERNATIONAL_VISITORS,
    TABLE_ORDINALS,
    Step,
)
from eii_custodian.conformance.key_log import KeyLog, walk
from eii_custodian.conformance.models import FeedDependencies, NationalityList
from eii_custodian.conformance.quality import share_below
from eii_custodian.conformance.rules_register import (
    Row,
    _activity_map,
    _cells,
    _map_rows,
)
from eii_custodian.conformance.tally import Tally


class _CellTally(Tally):
    """Keep the existing single-row cell predicate at the incoming row number."""

    def __init__(self, target: Tally, index: int) -> None:
        self._target = target
        self._index = index

    def at(self, step: int, table: int, part: int = 0) -> None:
        self._target.at(step, table, part)

    def hit(
        self,
        rule_id: str,
        reason: str,
        table: str | None = None,
        index: int | None = None,
    ) -> None:
        self._target.hit(rule_id, reason, table, self._index)

    def once(self, rule_id: str, reason: str, index: int | None = None) -> None:
        self._target.once(rule_id, reason, self._index)


class RegisterRows:
    """Reference inputs, bounded log buffers and only the current key group.

    Table drafts belong to the caller. Forgetting a refused table drops its logs
    and counters; the caller also discards the draft receiving its row hits.
    """

    def __init__(
        self,
        dependencies: FeedDependencies,
        nationality: NationalityList,
        catalogue: dict[str, tuple[str, str]] | None,
        *,
        work_folder: Path | None = None,
        run_bytes: int = 20_000_000,
    ) -> None:
        self._dependencies = dependencies
        self._nationality = nationality
        self._catalogue = catalogue
        self._folder = work_folder
        self._run_bytes = run_bytes
        self._logs: dict[str, dict[str, KeyLog]] = {
            "legal_entity": self._make_logs("dated_entity", "entity"),
            "establishment": self._make_logs(
                "registration", "dated_entity", "entity", "activity"
            ),
            "establishment_activity": self._make_logs("activity"),
        }
        self._groups = KeyLog(work_folder, run_bytes)
        self._map_tally = Tally()
        self._map_tally.at(
            Step.REGISTER_ACTIVITY_MAP, TABLE_ORDINALS["establishment_activity"]
        )
        self._mapping = _map_rows(
            dependencies.activity_map, "activity", self._map_tally
        )
        self._reset_counts()

    def _make_logs(self, *names: str) -> dict[str, KeyLog]:
        return {name: KeyLog(self._folder, self._run_bytes) for name in names}

    def _reset_counts(self) -> None:
        self._active = 0
        self._resolved = 0
        self._present = False
        self._visitors = False
        self._unknown_nationality = False

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_raised: object) -> None:
        self.close()

    def row(self, tally: Tally, table: str, index: int, row: Row) -> None:
        """Judge independent predicates and log only fields needed at the end."""
        try:
            self._check_table(table)
            logs = self._logs[table]
            entity = row.get("legal_entity_id", "")
            date = row.get("as_of_date", "")
            shop = row.get("establishment_id", "")
            if table == "legal_entity":
                logs["dated_entity"].add((date, entity), index, table)
                logs["entity"].add((entity,), index, table, row.get("group_id", ""))
            elif table == "establishment":
                registration = row.get("registration_number", "")
                if registration:
                    logs["registration"].add((date, registration), index, shop)
                logs["dated_entity"].add((date, entity), index, table)
                logs["entity"].add((entity,), index, table, shop)
                logs["activity"].add((shop, date), index, table, "")
                _cells(_CellTally(tally, index), (row,), self._catalogue)
                self._count(row)
            else:
                tally.at(Step.REGISTER_ACTIVITY_ROWS, TABLE_ORDINALS[table])
                if (
                    row.get("activity_code", "") == ""
                    and row.get("activity_text", "") == ""
                ):
                    tally.hit("DAT-21", "ACTIVITY_BOTH_NULL", table, index)
                _activity_map(tally, row, self._mapping, self._dependencies, index)
                logs["activity"].add(
                    (shop, date), index, table, row.get("is_primary", "")
                )
        except BaseException:
            self.close()
            raise

    def _count(self, row: Row) -> None:
        if row.get("licence_status", "") in {"", "active"}:
            self._active += 1
            self._resolved += row.get("address_status") == "resolved"
        value = row.get("establishment_nationality", "")
        self._present |= bool(value)
        self._visitors |= value == INTERNATIONAL_VISITORS
        self._unknown_nationality |= bool(value) and value not in (
            self._nationality.values or ()
        )

    @staticmethod
    def _check_table(table: str) -> None:
        if table not in CONTRACT_TABLES["business_register.v1"]:
            raise ValueError("unknown register table")

    def forget(self, table: str) -> None:
        """A refused table contributes no keys or counts to the final walks."""
        try:
            self._check_table(table)
            logs = self._logs[table]
            with ExitStack() as closed:
                for log in logs.values():
                    closed.callback(log.close)
        except BaseException:
            self.close()
            raise
        self._logs[table] = self._make_logs(*logs)
        if table == "establishment":
            self._reset_counts()

    def end(self, tally: Tally) -> None:
        """Say deferred reasons at original places, then remove every log."""
        try:
            self._registrations(tally)
            self._entities(tally)
            self._entity_groups()
            self._linked_groups(tally)
            tally.at(
                Step.REGISTER_ACTIVITY_MAP, TABLE_ORDINALS["establishment_activity"]
            )
            for entry in self._map_tally.entries():
                tally.once(entry.rule_id, entry.reason)
            self._activities(tally)
            self._quality(tally)
            self._nationalities(tally)
        finally:
            self.close()

    def _registrations(self, tally: Tally) -> None:
        tally.at(Step.REGISTER_REGISTRATION_GROUPS, TABLE_ORDINALS["establishment"])
        with closing(walk(self._logs["establishment"]["registration"])) as lines:
            for _key, group in groupby(lines, itemgetter(0)):
                indices: list[int] = []
                first: str | None = None
                conflict = False
                for _key, index, (shop,) in group:
                    if first is None:
                        first = shop
                    conflict |= shop != first
                    indices.append(index)
                if conflict:
                    for index in indices:
                        tally.hit(
                            "DAT-12", "REGISTRATION_REPEATED", "establishment", index
                        )

    def _entities(self, tally: Tally) -> None:
        tally.at(Step.REGISTER_LINK_ESTABLISHMENTS, TABLE_ORDINALS["establishment"])
        with closing(
            walk(
                self._logs["legal_entity"]["dated_entity"],
                self._logs["establishment"]["dated_entity"],
            )
        ) as lines:
            for _key, group in groupby(lines, itemgetter(0)):
                present = False
                indices = []
                for _key, index, (kind,) in group:
                    if kind == "legal_entity":
                        present = True
                    else:
                        indices.append(index)
                if not present:
                    for index in indices:
                        tally.hit(
                            "DAT-20", "LEGAL_ENTITY_ABSENT", "establishment", index
                        )

    def _entity_groups(self) -> None:
        with closing(
            walk(
                self._logs["legal_entity"]["entity"],
                self._logs["establishment"]["entity"],
            )
        ) as lines:
            for _key, group in groupby(lines, itemgetter(0)):
                latest = -1
                chosen = ""
                members: set[str] = set()
                for _key, index, (kind, value) in group:
                    if kind == "legal_entity":
                        if value and index > latest:
                            latest, chosen = index, value
                    else:
                        members.add(value)
                if chosen:
                    for member in members:
                        self._groups.add((chosen,), 0, member)

    def _linked_groups(self, tally: Tally) -> None:
        tally.at(Step.REGISTER_LINK_GROUPS, TABLE_ORDINALS["establishment"])
        known = {
            frozenset(group)
            for month in self._dependencies.register_months
            for group in month.linked_groups
        }
        with closing(walk(self._groups)) as lines:
            for _key, group in groupby(lines, itemgetter(0)):
                members = frozenset(rest[0] for _key, _index, rest in group)
                if not known:
                    tally.once("DAT-20", "MISSING_REGISTER_LINKS")
                elif members not in known:
                    tally.once("DAT-20", "UNLINKED_GROUP")

    def _activities(self, tally: Tally) -> None:
        with closing(
            walk(
                self._logs["establishment"]["activity"],
                self._logs["establishment_activity"]["activity"],
            )
        ) as lines:
            for _key, group in groupby(lines, itemgetter(0)):
                expected = seen = False
                primary = 0
                for _key, _index, (kind, value) in group:
                    if kind == "establishment":
                        expected = True
                    else:
                        seen = True
                        primary += value == "true"
                if expected and primary != 1:
                    tally.at(
                        Step.REGISTER_ACTIVITY_PRIMARY, TABLE_ORDINALS["establishment"]
                    )
                    tally.once("DAT-23", "PRIMARY_ACTIVITY")
                if seen and not expected:
                    tally.at(
                        Step.REGISTER_ACTIVITY_ORPHANS,
                        TABLE_ORDINALS["establishment_activity"],
                    )
                    tally.once("DAT-23", "ACTIVITY_WITHOUT_ESTABLISHMENT")

    def _quality(self, tally: Tally) -> None:
        tally.at(Step.REGISTER_QUALITY_END, TABLE_ORDINALS["establishment"])
        if self._active and share_below(
            self._resolved, self._active, ADDRESS_RESOLVED_MINIMUM
        ):
            tally.once("DAT-24", "QUALITY_SHARE_MISMATCH")

    def _nationalities(self, tally: Tally) -> None:
        tally.at(Step.REGISTER_NATIONALITY_VISITORS, TABLE_ORDINALS["establishment"])
        if self._visitors:
            tally.once("DAT-141", "INTERNATIONAL_VISITORS_ON_COMPANY")
        if not self._present:
            return
        tally.at(Step.REGISTER_NATIONALITY_LIST, TABLE_ORDINALS["establishment"])
        if self._nationality.refusal is not None:
            tally.once("DAT-169", self._nationality.refusal)
            return
        tally.at(Step.REGISTER_NATIONALITY_ALLOWED, TABLE_ORDINALS["establishment"])
        if self._unknown_nationality:
            tally.once("DAT-141", "NATIONALITY_NOT_IN_LIST")

    def close(self) -> None:
        """Close all logs even when closing one of them raises."""
        with ExitStack() as closed:
            closed.callback(self._groups.close)
            for logs in self._logs.values():
                for log in logs.values():
                    closed.callback(log.close)
        self._reset_counts()
