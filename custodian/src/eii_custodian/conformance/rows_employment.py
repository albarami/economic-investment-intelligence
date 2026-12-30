"""Judge employment.v1 one row at a time, with the report of check_employment."""

from pathlib import Path
from typing import Self

from eii_custodian.conformance.constants import (
    INTERNATIONAL_VISITORS,
    SYNTHETIC_ADAPTER,
    TABLE_ORDINALS,
    Step,
)
from eii_custodian.conformance.identifiers import normalise
from eii_custodian.conformance.key_log import KeyLogs, walk
from eii_custodian.conformance.models import FeedDependencies, NationalityList
from eii_custodian.conformance.rules_employment import (
    _gender_reason,
    _gender_setup,
    _nationality_refused,
    _occupation,
    _occupation_end,
    _occupation_gaps,
    _register_reason,
    _register_sets,
    _sector_refused,
    _spell_reversed,
    _spell_window,
    establishment_groups,
)
from eii_custodian.conformance.rules_register import MapRows, load_map
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]
TABLE = "employment_spell"
CONTRACT_REFUSAL = "the table is not of the contract"
# Step 202: reversed, then the missing group known at the end, then the window.
REVERSED_PART = 0
MISSING_GROUP_PART = 1
WINDOW_PART = 2


class EmploymentRows:
    """Employment rules over single rows. A work folder bounds the key log."""

    def __init__(
        self,
        dependencies: FeedDependencies,
        nationality: NationalityList,
        adapter: str,
        *,
        work_folder: Path | None = None,
        run_bytes: int = 20_000_000,
    ) -> None:
        self._dependencies = dependencies
        self._nationality = nationality
        self._adapter = adapter
        self._groups = establishment_groups(dependencies)
        self._known, self._anywhere = _register_sets(dependencies)
        self._ask_nationality = nationality.refusal is None
        self._allowed = set(nationality.values or ())
        self._gender_refusal, self._declaration = _gender_setup(dependencies)
        self._logs = KeyLogs((TABLE,), work_folder, run_bytes)
        self._rows = 0
        self._map: MapRows | None = None
        self._listed: frozenset[str] | None = None
        self._missing_occupation = 0
        self._unlisted_titles = 0
        self._visitors = False

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, kind: object, problem: BaseException | None, trace: object
    ) -> None:
        self._logs.__exit__(kind, problem, trace)

    def row(self, tally: Tally, table: str, index: int, row: Row) -> None:
        """Say what this row tells alone, keep the counts, and write its key."""
        with self._logs.closed_on_error():
            self._check_table(table)
            self._keep_row(tally, index, row)

    @staticmethod
    def _check_table(table: str) -> None:
        if table != TABLE:
            raise ValueError(CONTRACT_REFUSAL)

    def _keep_row(self, tally: Tally, index: int, row: Row) -> None:
        ordinal = TABLE_ORDINALS[TABLE]
        if self._adapter == SYNTHETIC_ADAPTER:
            tally.at(Step.EMPLOYMENT_SECTOR, ordinal)
            if _sector_refused(row):
                tally.hit("DAT-33", "EMPLOYER_SECTOR", TABLE, index)
        tally.at(Step.EMPLOYMENT_DATES, ordinal, REVERSED_PART)
        if _spell_reversed(row):
            tally.hit("DAT-32", "SPELL_REVERSED", TABLE, index)
        tally.at(Step.EMPLOYMENT_DATES, ordinal, WINDOW_PART)
        _spell_window(tally, row, index)
        month = row.get("reference_month", "")
        person = normalise(row.get("person_id", ""))
        establishment = normalise(row.get("establishment_id", ""))
        self._logs[TABLE].add((person, month), index, establishment)
        self._register_row(tally, index, month, establishment)
        if row.get("nationality_group") == INTERNATIONAL_VISITORS:
            self._visitors = True
        if self._ask_nationality:
            tally.at(Step.EMPLOYMENT_NATIONALITY_ROWS, ordinal)
            if _nationality_refused(row, self._allowed):
                tally.hit("DAT-169", "NATIONALITY_NOT_IN_LIST", TABLE, index)
        self._occupation_row(row)
        if self._gender_refusal is None:
            tally.at(Step.EMPLOYMENT_GENDER_ROWS, ordinal)
            reason = _gender_reason(row, self._declaration)
            if reason is not None:
                tally.hit("DAT-170", reason, TABLE, index)
        self._rows += 1

    def forget(self, table: str) -> None:
        """Drop every line, count and flag of a table refused after some rows."""
        with self._logs.closed_on_error():
            self._check_table(table)
            self._logs.renew(TABLE)
        self._rows = 0
        self._missing_occupation = 0
        self._unlisted_titles = 0
        self._visitors = False

    def end(self, tally: Tally) -> None:
        """Say what only the end can tell, then leave no log and no file."""
        with self._logs.closed_at_end():
            self._missing_group(tally)
            _occupation(tally, (), self._dependencies, self._held_map())
            self._nationality_end(tally)
            self._quality_end(tally)
            self._gender_end(tally)

    def close(self) -> None:
        """Remove every run file; a log that could not be closed is tried again."""
        self._logs.close()

    def _held_map(self) -> MapRows:
        """The handed list of titles, read once: rows and end use the same copy."""
        if self._map is None:
            self._map = load_map(self._dependencies.occupation_map, "occupation")
        return self._map

    def _occupation_row(self, row: Row) -> None:
        """Count a row without a code: no title, or a title that no list holds."""
        if self._listed is None:
            # Only the set is kept here; end says what the handed list itself lacks.
            self._listed = _occupation(
                Tally(), (), self._dependencies, self._held_map()
            )
        no_title, free_title = _occupation_gaps(row, self._listed)
        self._missing_occupation += no_title
        self._unlisted_titles += free_title

    def _register_row(
        self, tally: Tally, index: int, month: str, establishment: str
    ) -> None:
        if not self._dependencies.register_months:
            return
        tally.at(Step.EMPLOYMENT_REGISTER_ROWS, TABLE_ORDINALS[TABLE])
        reason = _register_reason(month, establishment, self._known, self._anywhere)
        if reason is not None:
            tally.hit("DAT-30", reason, TABLE, index)

    def _missing_group(self, tally: Tally) -> None:
        """Say the first row without a group where a person has several employers.

        Of one person and month it holds the first establishment, whether another
        came, and the first row without a group, however many spells there are.
        """
        if self._rows:
            tally.at(Step.EMPLOYMENT_REGISTER_CHECK, TABLE_ORDINALS[TABLE])
            if not self._dependencies.register_months:
                tally.once("DAT-30", "MISSING_REGISTER_SNAPSHOT")
        tally.at(Step.EMPLOYMENT_DATES, TABLE_ORDINALS[TABLE], MISSING_GROUP_PART)
        current: tuple[str, ...] | None = None
        first = ""
        several = False
        missing: int | None = None
        for key, index, (establishment,) in walk(self._logs[TABLE]):
            if key != current:
                if several and missing is not None:
                    tally.once("DAT-04", "MISSING_REGISTER_SNAPSHOT", missing)
                current, first, several, missing = key, establishment, False, None
            several |= establishment != first
            if missing is None and (key[1], establishment) not in self._groups:
                missing = index
        if several and missing is not None:
            tally.once("DAT-04", "MISSING_REGISTER_SNAPSHOT", missing)

    def _nationality_end(self, tally: Tally) -> None:
        ordinal = TABLE_ORDINALS[TABLE]
        tally.at(Step.EMPLOYMENT_NATIONALITY_VISITORS, ordinal)
        if self._visitors:
            tally.once("DAT-169", "INTERNATIONAL_VISITORS_ON_WORKER")
        tally.at(Step.EMPLOYMENT_NATIONALITY_LIST, ordinal)
        if self._nationality.refusal is not None:
            tally.once("DAT-169", self._nationality.refusal)

    def _quality_end(self, tally: Tally) -> None:
        if self._rows:
            _occupation_end(
                tally, self._missing_occupation, self._unlisted_titles, self._rows
            )

    def _gender_end(self, tally: Tally) -> None:
        tally.at(Step.EMPLOYMENT_GENDER_STATUS, TABLE_ORDINALS[TABLE])
        if self._gender_refusal is not None:
            tally.once("DAT-170", self._gender_refusal)
