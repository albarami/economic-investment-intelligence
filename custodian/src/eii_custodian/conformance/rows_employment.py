"""Judge employment.v1 one row at a time, with the report of check_employment."""

from pathlib import Path
from typing import Self

from eii_custodian.conformance.constants import (
    INTERNATIONAL_VISITORS,
    OCCUPATION_NULL_MAXIMUM,
    SYNTHETIC_ADAPTER,
    TABLE_ORDINALS,
    Step,
)
from eii_custodian.conformance.identifiers import normalise
from eii_custodian.conformance.key_log import KeyLog, walk
from eii_custodian.conformance.models import (
    FeedDependencies,
    GenderDeclaration,
    NationalityList,
    validate_declaration,
)
from eii_custodian.conformance.quality import share_exceeds
from eii_custodian.conformance.rules_employment import (
    _occupation,
    _spell_window,
    establishment_groups,
)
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
        self._folder = work_folder
        self._run_bytes = run_bytes
        self._groups = establishment_groups(dependencies)
        self._known, self._anywhere = _register_sets(dependencies)
        self._ask_nationality = nationality.refusal is None
        self._allowed = set(nationality.values or ())
        self._ask_gender, self._gender_reason, self._declaration = _gender_setup(
            dependencies
        )
        self._log = KeyLog(work_folder, run_bytes)
        self._rows = 0
        self._missing_occupation = 0
        self._visitors = False

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_raised: object) -> None:
        self.close()

    def row(self, tally: Tally, table: str, index: int, row: Row) -> None:
        """Say what this row tells alone, keep the counts, and write its key."""
        try:
            self._check_table(table)
            self._keep_row(tally, index, row)
        except BaseException:
            self.close()
            raise

    @staticmethod
    def _check_table(table: str) -> None:
        if table != TABLE:
            raise ValueError(CONTRACT_REFUSAL)

    def _keep_row(self, tally: Tally, index: int, row: Row) -> None:
        ordinal = TABLE_ORDINALS[TABLE]
        if self._adapter == SYNTHETIC_ADAPTER:
            tally.at(Step.EMPLOYMENT_SECTOR, ordinal)
            if row.get("employer_sector", "") not in {"", "private"}:
                tally.hit("DAT-33", "EMPLOYER_SECTOR", TABLE, index)
        start = row.get("spell_start", "")
        end = row.get("spell_end", "")
        tally.at(Step.EMPLOYMENT_DATES, ordinal, REVERSED_PART)
        if end and start and end < start:
            tally.hit("DAT-32", "SPELL_REVERSED", TABLE, index)
        tally.at(Step.EMPLOYMENT_DATES, ordinal, WINDOW_PART)
        _spell_window(tally, row, index)
        month = row.get("reference_month", "")
        person = normalise(row.get("person_id", ""))
        establishment = normalise(row.get("establishment_id", ""))
        self._log.add((person, month), index, establishment)
        self._register_row(tally, index, month, establishment)
        if row.get("nationality_group") == INTERNATIONAL_VISITORS:
            self._visitors = True
        if self._ask_nationality:
            tally.at(Step.EMPLOYMENT_NATIONALITY_ROWS, ordinal)
            value = row.get("nationality_group", "")
            if value and value not in self._allowed:
                tally.hit("DAT-169", "NATIONALITY_NOT_IN_LIST", TABLE, index)
        if (
            row.get("occupation_text", "") == ""
            and row.get("occupation_code", "") == ""
        ):
            self._missing_occupation += 1
        if self._ask_gender:
            self._gender_row(tally, index, row)
        self._rows += 1

    def forget(self, table: str) -> None:
        """Drop every line, count and flag of a table refused after some rows."""
        self.close()
        self._check_table(table)
        self._log = KeyLog(self._folder, self._run_bytes)
        self._rows = 0
        self._missing_occupation = 0
        self._visitors = False

    def end(self, tally: Tally) -> None:
        """Say what only the end can tell, then leave no log and no file."""
        try:
            self._missing_group(tally)
            _occupation(tally, (), self._dependencies)
            self._nationality_end(tally)
            self._quality_end(tally)
            self._gender_end(tally)
        finally:
            self.close()

    def close(self) -> None:
        """Remove every file of the key log, also after an error."""
        self._log.close()

    def _register_row(
        self, tally: Tally, index: int, month: str, establishment: str
    ) -> None:
        if not self._dependencies.register_months:
            return
        tally.at(Step.EMPLOYMENT_REGISTER_ROWS, TABLE_ORDINALS[TABLE])
        if establishment in self._known.get(month, ()):
            return
        if establishment in self._anywhere:
            tally.hit("DAT-30", "WRONG_MONTH", TABLE, index)
        else:
            tally.hit("DAT-30", "ESTABLISHMENT_ABSENT", TABLE, index)

    def _gender_row(self, tally: Tally, index: int, row: Row) -> None:
        tally.at(Step.EMPLOYMENT_GENDER_ROWS, TABLE_ORDINALS[TABLE])
        value = row.get("gender", "")
        status = self._dependencies.gender_status
        if (value == "") != (status == "not_drawn"):
            tally.hit("DAT-170", "GENDER_COVERAGE_MISMATCH", TABLE, index)
        elif self._declaration is not None and value not in self._declaration.codes:
            tally.hit("DAT-170", "GENDER_CODE_UNCONFIRMED", TABLE, index)

    def _missing_group(self, tally: Tally) -> None:
        if self._rows:
            tally.at(Step.EMPLOYMENT_REGISTER_CHECK, TABLE_ORDINALS[TABLE])
            if not self._dependencies.register_months:
                tally.once("DAT-30", "MISSING_REGISTER_SNAPSHOT")
        tally.at(Step.EMPLOYMENT_DATES, TABLE_ORDINALS[TABLE], MISSING_GROUP_PART)
        current: tuple[str, ...] | None = None
        establishments: set[str] = set()
        members: list[tuple[int, str, str]] = []

        def flush() -> None:
            if current is None or len(establishments) < 2:
                return
            for index, row_month, establishment in members:
                if (row_month, establishment) not in self._groups:
                    tally.once("DAT-04", "MISSING_REGISTER_SNAPSHOT", index)

        for key, index, rest in walk(self._log):
            if key != current:
                flush()
                current = key
                establishments = set()
                members = []
            establishments.add(rest[0])
            members.append((index, key[1], rest[0]))
        flush()

    def _nationality_end(self, tally: Tally) -> None:
        ordinal = TABLE_ORDINALS[TABLE]
        tally.at(Step.EMPLOYMENT_NATIONALITY_VISITORS, ordinal)
        if self._visitors:
            tally.once("DAT-169", "INTERNATIONAL_VISITORS_ON_WORKER")
        tally.at(Step.EMPLOYMENT_NATIONALITY_LIST, ordinal)
        if self._nationality.refusal is not None:
            tally.once("DAT-169", self._nationality.refusal)

    def _quality_end(self, tally: Tally) -> None:
        if not self._rows:
            return
        tally.at(Step.EMPLOYMENT_QUALITY_END, TABLE_ORDINALS[TABLE])
        if share_exceeds(self._missing_occupation, self._rows, OCCUPATION_NULL_MAXIMUM):
            tally.once("DAT-34", "QUALITY_SHARE_MISMATCH")

    def _gender_end(self, tally: Tally) -> None:
        tally.at(Step.EMPLOYMENT_GENDER_STATUS, TABLE_ORDINALS[TABLE])
        if self._gender_reason is not None:
            tally.once("DAT-170", self._gender_reason)


def _register_sets(
    dependencies: FeedDependencies,
) -> tuple[dict[str, set[str]], set[str]]:
    known = {
        month.month: {normalise(item) for item in month.establishment_ids}
        for month in dependencies.register_months
    }
    anywhere: set[str] = set().union(*known.values()) if known else set()
    return known, anywhere


def _gender_setup(
    dependencies: FeedDependencies,
) -> tuple[bool, str | None, GenderDeclaration | None]:
    status = dependencies.gender_status
    if status not in ("drawn", "not_drawn"):
        return False, "GENDER_COVERAGE_MISMATCH", None
    if status != "drawn":
        return True, None, None
    try:
        return True, None, validate_declaration(dependencies.gender_declaration)
    except ValueError as exc:
        return False, str(exc), None
