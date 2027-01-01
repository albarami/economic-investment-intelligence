"""The register predicates, one row at a time and whole keys in sorted logs."""

from contextlib import closing
from itertools import groupby
from operator import itemgetter
from typing import Self

from eii_custodian.conformance.constants import (
    ADDRESS_RESOLVED_MINIMUM,
    CONTRACT_TABLES,
    INTERNATIONAL_VISITORS,
    TABLE_ORDINALS,
    Step,
)
from eii_custodian.conformance.key_log import KeyLogs, walk
from eii_custodian.conformance.models import FeedDependencies, NationalityList
from eii_custodian.conformance.quality import share_below
from eii_custodian.conformance.rules_register import (
    Row,
    _active,
    _activity_map,
    _cells,
    _map_rows,
    activity_marks,
    activity_not_alone,
    activity_row_reason,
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


LOGS = (  # each log belongs to one table and serves one walk
    ("legal_entity", "dated_entity"),
    ("legal_entity", "entity"),
    ("establishment", "registration"),
    ("establishment", "dated_entity"),
    ("establishment", "entity"),
    ("establishment", "activity"),
    ("establishment_activity", "activity"),
)
GROUPS = ("", "groups")  # made at the end, from the two entity logs
REPEATS = ("", "repeats")  # made at the end, from the registrations that come twice
# The last field of a key orders the lines of one group, so that each row is judged as
# it comes and no group is held.
ENTITY_LINE = "1 legal entity"
SHOP_LINE = "2 establishment"
SEVERAL_LINE = "1 several shops"
REPEAT_LINE = "2 repeated row"


def _without_order(line: tuple[tuple[str, ...], int, tuple[str, ...]]) -> object:
    return line[0][:-1]


class RegisterRows:
    """Reference inputs, bounded log buffers and a few values of the current key.

    Table drafts belong to the caller. Forgetting a refused table drops its logs
    and counters; the caller also discards the draft receiving its row hits.
    """

    def __init__(
        self,
        dependencies: FeedDependencies,
        nationality: NationalityList,
        catalogue: dict[str, tuple[str, str]] | None,
        *,
        work_folder: int | None = None,
        run_bytes: int = 20_000_000,
    ) -> None:
        self._dependencies = dependencies
        self._nationality = nationality
        self._catalogue = catalogue
        self._allowed = frozenset(nationality.values or ())  # once, never for a row
        self._logs = KeyLogs((*LOGS, GROUPS, REPEATS), work_folder, run_bytes)
        self._map_tally = Tally()
        self._map_tally.at(
            Step.REGISTER_ACTIVITY_MAP, TABLE_ORDINALS["establishment_activity"]
        )
        self._mapping = _map_rows(
            dependencies.activity_map, "activity", self._map_tally
        )
        self._reset_counts()

    def _reset_counts(self) -> None:
        self._active = 0
        self._resolved = 0
        self._present = False
        self._visitors = False
        self._unknown_nationality = False

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, kind: object, problem: BaseException | None, trace: object
    ) -> None:
        self._logs.__exit__(kind, problem, trace)

    def row(self, tally: Tally, table: str, index: int, row: Row) -> None:
        """Judge independent predicates and log only fields needed at the end."""
        with self._logs.closed_on_error():
            self._check_table(table)
            entity = row.get("legal_entity_id", "")
            date = row.get("as_of_date", "")
            shop = row.get("establishment_id", "")
            if table == "legal_entity":
                self._logs[table, "dated_entity"].add(
                    (date, entity, ENTITY_LINE), index
                )
                self._logs[table, "entity"].add(
                    (entity, ENTITY_LINE), index, row.get("group_id", "")
                )
            elif table == "establishment":
                registration = row.get("registration_number", "")
                if registration:
                    self._logs[table, "registration"].add(
                        (date, registration), index, shop
                    )
                self._logs[table, "dated_entity"].add((date, entity, SHOP_LINE), index)
                self._logs[table, "entity"].add((entity, SHOP_LINE), index, shop)
                self._logs[table, "activity"].add((shop, date), index, table, "", "")
                _cells(_CellTally(tally, index), (row,), self._catalogue)
                self._count(row)
            else:
                tally.at(Step.REGISTER_ACTIVITY_ROWS, TABLE_ORDINALS[table])
                reason = activity_row_reason(row)
                if reason:
                    tally.hit("DAT-21", reason, table, index)
                _activity_map(tally, row, self._mapping, self._dependencies, index)
                self._logs[table, "activity"].add(
                    (shop, date),
                    index,
                    table,
                    row.get("is_primary", ""),
                    row.get("activity_basis", ""),
                )

    def _count(self, row: Row) -> None:
        if _active(row):
            self._active += 1
            self._resolved += row.get("address_status") == "resolved"
        value = row.get("establishment_nationality", "")
        self._present |= bool(value)
        self._visitors |= value == INTERNATIONAL_VISITORS
        self._unknown_nationality |= bool(value) and value not in self._allowed

    @staticmethod
    def _check_table(table: str) -> None:
        if table not in CONTRACT_TABLES["business_register.v1"]:
            raise ValueError("unknown register table")

    def forget(self, table: str) -> None:
        """A refused table contributes no keys or counts to the final walks."""
        with self._logs.closed_on_error():
            self._check_table(table)
            self._logs.renew(*(name for name in LOGS if name[0] == table))
        if table == "establishment":
            self._reset_counts()

    def end(self, tally: Tally) -> None:
        """Say deferred reasons at original places, then remove every log."""
        with self._logs.closed_at_end():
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

    def _registrations(self, tally: Tally) -> None:
        tally.at(Step.REGISTER_REGISTRATION_GROUPS, TABLE_ORDINALS["establishment"])
        with closing(walk(self._logs["establishment", "registration"])) as lines:
            for key, group in groupby(lines, itemgetter(0)):
                _key, first, (shop,) = next(group)
                conflict = False
                for position, (_key, index, (other,)) in enumerate(group):
                    if position == 0:
                        self._logs[REPEATS].add((*key, REPEAT_LINE), first)
                    self._logs[REPEATS].add((*key, REPEAT_LINE), index)
                    conflict |= other != shop
                if conflict:
                    self._logs[REPEATS].add((*key, SEVERAL_LINE), first)
        several: tuple[str, ...] | None = None  # the registration with several shops
        with closing(walk(self._logs[REPEATS])) as lines:
            for key, index, _rest in lines:
                if key[-1] == SEVERAL_LINE:
                    several = key[:-1]
                elif key[:-1] == several:
                    tally.hit("DAT-12", "REGISTRATION_REPEATED", "establishment", index)

    def _entities(self, tally: Tally) -> None:
        tally.at(Step.REGISTER_LINK_ESTABLISHMENTS, TABLE_ORDINALS["establishment"])
        with closing(
            walk(
                self._logs["legal_entity", "dated_entity"],
                self._logs["establishment", "dated_entity"],
            )
        ) as lines:
            for _key, group in groupby(lines, _without_order):
                present = False
                for key, index, _rest in group:
                    if key[-1] == ENTITY_LINE:
                        present = True
                    elif not present:
                        tally.hit(
                            "DAT-20", "LEGAL_ENTITY_ABSENT", "establishment", index
                        )

    def _entity_groups(self) -> None:
        with closing(
            walk(
                self._logs["legal_entity", "entity"],
                self._logs["establishment", "entity"],
            )
        ) as lines:
            for _key, group in groupby(lines, _without_order):
                chosen = ""  # the last group that a row of this entity names
                for key, _index, (value,) in group:
                    if key[-1] == ENTITY_LINE:
                        chosen = value or chosen
                    elif chosen:
                        self._logs[GROUPS].add((chosen,), 0, value)

    def _linked_groups(self, tally: Tally) -> None:
        tally.at(Step.REGISTER_LINK_GROUPS, TABLE_ORDINALS["establishment"])
        known = {
            frozenset(group)
            for month in self._dependencies.register_months
            for group in month.linked_groups
        }
        longest = max(map(len, known), default=0)
        with closing(walk(self._logs[GROUPS])) as lines:
            for _key, group in groupby(lines, itemgetter(0)):
                members: set[str] = set()
                for _key, _index, (shop,) in group:
                    # One shop more than the longest known group tells it is none.
                    if len(members) <= longest:
                        members.add(shop)
                if not known:
                    tally.once("DAT-20", "MISSING_REGISTER_LINKS")
                elif frozenset(members) not in known:
                    tally.once("DAT-20", "UNLINKED_GROUP")

    def _activities(self, tally: Tally) -> None:
        marked: set[bool] = set()
        with closing(
            walk(
                self._logs["establishment", "activity"],
                self._logs["establishment_activity", "activity"],
            )
        ) as lines:
            for _key, group in groupby(lines, itemgetter(0)):
                expected = seen = False
                primary = 0
                total, unpublished = 0, False
                for _key, _index, (kind, value, basis) in group:
                    if kind == "establishment":
                        expected = True
                    else:
                        seen = True
                        primary += value == "true"
                        total += 1
                        unpublished |= basis == "not_published"
                        marked.add(bool(basis))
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
                if activity_not_alone(total, unpublished):
                    tally.at(
                        Step.REGISTER_ACTIVITY_ALONE,
                        TABLE_ORDINALS["establishment_activity"],
                    )
                    tally.once("DAT-23", "NOT_PUBLISHED_NOT_ALONE")
        activity_marks(tally, marked)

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
        """Remove every run file; a log that could not be closed is tried again."""
        self._logs.close()
        self._reset_counts()
