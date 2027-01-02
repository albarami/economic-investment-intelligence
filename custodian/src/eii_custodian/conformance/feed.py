"""One feed suite for every adapter. A later adapter calls this function unchanged."""

import calendar
import json
import re
from collections.abc import Mapping, Sequence
from contextlib import closing, nullcontext
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, NamedTuple, cast

from eii_custodian.conformance import readers
from eii_custodian.conformance.constants import (
    ADDED_COLUMN,
    AS_OF_DATE_CONTRACTS,
    ATTRIBUTE_EXCEPTIONS,
    ATTRIBUTE_NATIONALITY,
    ATTRIBUTE_SEX,
    CONTRACT_TABLES,
    COUNT_REASONS,
    GRAIN_KEYS,
    IDENTIFIER_COLUMNS,
    MOBILITY_DENY_COLUMNS,
    MOBILITY_GRAIN_TABLES,
    PERIOD_FIELDS,
    PERIOD_MONTH_CONTRACTS,
    PERSON_CONTRACTS,
    QUARANTINE_LIMIT,
    RESIDENCE_DENY_COLUMNS,
    ROW_KEY,
    SEX_GENDER_COLUMNS,
    SPELLING_REPAIRED_REASONS,
    SYNTHETIC_ADAPTER,
    TABLE_ORDINALS,
    WAGE_DENY_COLUMNS,
    Step,
)
from eii_custodian.conformance.coverage_check import (
    MONTH,
    read_coverage,
    span_months,
    span_reversed,
)
from eii_custodian.conformance.identifiers import (
    classify,
    normalise,
    placeholder,
    read_registration_numbers,
    registration_key,
)
from eii_custodian.conformance.key_log import KeyLog, repeated
from eii_custodian.conformance.locate import PathRefusal, resolve_inside, under_vault
from eii_custodian.conformance.marker import (
    MARKER_KEYS,
    MISSING_AT,
    CsvFileMarker,
    check_csv_file,
    check_file,
    check_level,
    check_row,
)
from eii_custodian.conformance.models import FeedDependencies, NationalityList
from eii_custodian.conformance.nationality import resolve_nationality_groups
from eii_custodian.conformance.quality import share_exceeds
from eii_custodian.conformance.readers import (
    ParquetReader,
    ReadFailure,
    sha256_file,
)
from eii_custodian.conformance.report import Report, refuse, scrub
from eii_custodian.conformance.rows_employment import EmploymentRows
from eii_custodian.conformance.rows_mobility import MobilityRows
from eii_custodian.conformance.rows_register import RegisterRows
from eii_custodian.conformance.rows_residence import ResidenceRows
from eii_custodian.conformance.rows_wages import WageRows
from eii_custodian.conformance.schema_check import (
    gender_structure_reason,
    header_names,
    is_nullable,
    is_numeric,
    load_schema,
    normalise_parquet_type,
    parquet_type,
    row_errors,
)
from eii_custodian.conformance.tally import Tally
from eii_custodian.release.work_folder import work_folder

REFERENCE_PERIOD = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])(/[0-9]{4}-(0[1-9]|1[0-2]))?$")
FEED_BATCH = 1024
_PARQUET_INSTANT = re.compile(
    r"^([0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})\.[0-9]+Z$"
)
_TIMESTAMP_TYPES = frozenset({"TIMESTAMPTZ", "TIMESTAMPWITHTIMEZONE"})

Row = dict[str, str]
Json = dict[str, Any]
RowChecker = EmploymentRows | MobilityRows | RegisterRows | ResidenceRows | WageRows


class PeriodSpan(NamedTuple):
    """The reversed flag and allowed months, prepared once for a feed."""

    reversed: bool
    months: frozenset[str]


def _period_span(contract: str, reference_period: str) -> PeriodSpan:
    if contract not in PERIOD_MONTH_CONTRACTS:
        return PeriodSpan(False, frozenset())
    reversed_period = span_reversed(reference_period)
    months = () if reversed_period else span_months(reference_period)
    return PeriodSpan(reversed_period, frozenset(months))


def check_feed(
    bundle: Path,
    contract: str,
    register_file: Path,
    fc_register_file: Path,
    cell_catalogue: Path | None,
    dependencies: FeedDependencies | None = None,
    nationality_groups: Sequence[str] | None = None,
    *,
    work_parent: Path | None = None,
) -> Report:
    """Check one source bundle. The report names rules and counts only."""
    supplied = dependencies or FeedDependencies()
    nationality = resolve_nationality_groups(nationality_groups)
    if under_vault(bundle):
        return scrub([refuse("DAT-09", "VAULT_PATH")], "feed", ())
    if contract not in CONTRACT_TABLES:
        return scrub([refuse("DAT-09", "UNKNOWN_CONTRACT")], "feed", ())
    tally = Tally()
    tally.at(Step.MANIFEST, 0)
    for name in CONTRACT_TABLES[contract]:
        reason = gender_structure_reason(load_schema(contract, name))
        if reason is not None:
            tally.once("DAT-170", reason)
    manifest = _manifest(bundle, contract, tally)
    if manifest is None:
        return _finish(tally, ())
    adapter = str(manifest.get("adapter", ""))
    reference_period = str(manifest.get("reference_period", ""))
    scope = (
        nullcontext(None)
        if work_parent is None
        else work_folder(work_parent, apart_from=(bundle,))
    )
    with scope as held:
        folder = None if held is None else held.descriptor
        tally.at(Step.COVERAGE, 0)
        coverage_months = read_coverage(
            bundle, tally, contract, reference_period, manifest, supplied.gender_status
        )
        tally.at(Step.CATALOGUE, 0)
        catalogue = _catalogue(cell_catalogue, tally)
        tally.at(Step.REGISTER_NUMBERS, 0)
        if supplied.card_numbers is not None:
            if adapter == SYNTHETIC_ADAPTER:
                main_numbers: frozenset[str] | None = supplied.card_numbers.commerce
                fc_numbers: frozenset[str] | None = supplied.card_numbers.centre
            else:
                main_numbers = fc_numbers = None
                tally.once("DAT-12", "MISSING_REGISTER_FILE")
        else:
            main_numbers = read_registration_numbers(register_file)
            fc_numbers = read_registration_numbers(fc_register_file)
        checker = _checker(
            contract,
            supplied,
            nationality,
            adapter,
            catalogue,
            coverage_months,
            reference_period,
            folder,
        )
        with checker if checker is not None else nullcontext():
            with ParquetReader() as reader:
                counts = _walk_feeds(
                    bundle,
                    contract,
                    manifest,
                    adapter,
                    tally,
                    reader,
                    folder,
                    checker,
                    main_numbers,
                    fc_numbers,
                    reference_period,
                )
                if checker is not None:
                    checker.end(tally)
            _quarantine(counts, tally)
    forbidden = tuple(
        token
        for token in (*_numbers(main_numbers), *_numbers(fc_numbers))
        if len(token) >= 6
    )
    return _finish(tally, forbidden)


def _finish(tally: Tally, forbidden: tuple[str, ...]) -> Report:
    """Scrub the report. A count whose own line would be suppressed is left out alone.

    The words of a count are the check's own, so a register number may stand in them.
    The counts are screened first, each alone, and the rest is scrubbed as it was.
    """
    kept = [
        entry
        for entry in tally.entries()
        if entry.reason not in COUNT_REASONS
        or scrub([entry], "feed", forbidden).entries == (entry,)
    ]
    return scrub(kept, "feed", forbidden)


def _manifest(bundle: Path, contract: str, tally: Tally) -> Json | None:
    path = bundle / "feed_manifest.json"
    if not path.is_file():
        tally.once("DAT-09", "MISSING_FILE")
        return None
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        tally.once("DAT-09", "MANIFEST_INVALID")
        return None
    if not isinstance(loaded, dict):
        tally.once("DAT-09", "MANIFEST_INVALID")
        return None
    manifest = cast(Json, loaded)
    if manifest.get("contract") != contract:
        tally.once("DAT-09", "CONTRACT_MISMATCH")
    for field in (
        "contract",
        "contract_revision",
        "reference_period",
        "adapter",
        "produced_at",
        "tables",
    ):
        if field not in manifest:
            tally.once("DAT-09", "MANIFEST_INVALID")
            continue
        if field == "tables":
            continue
        value = manifest[field]
        if field == "reference_period":
            if not isinstance(value, str) or REFERENCE_PERIOD.fullmatch(value) is None:
                tally.once("DAT-05", "NO_REFERENCE_PERIOD")
            elif span_reversed(value):
                tally.once("DAT-05", "PERIOD_REVERSED")
            continue
        if not isinstance(value, str) or value == "":
            tally.once("DAT-09", "MANIFEST_INVALID")
    adapter = manifest.get("adapter")
    if _adapter_rejected(adapter):
        tally.once("DAT-09", "MANIFEST_INVALID")
    elif adapter == SYNTHETIC_ADAPTER and "seed" not in manifest:
        tally.once("DAT-09", "SEED_MISSING")
    check_level(
        tally,
        contract,
        manifest,
        None,
        "DAT-09",
        "MANIFEST_INVALID",
        level="bundle",
    )
    return manifest


def _adapter_rejected(value: object) -> bool:
    """Refuse an empty adapter, or the synthetic spelling only after folding."""
    if not isinstance(value, str) or value == "":
        return True
    folded = value.strip().casefold()
    return folded == SYNTHETIC_ADAPTER and value != SYNTHETIC_ADAPTER


def _listed(manifest: Json, tally: Tally) -> tuple[Json, ...]:
    raw = manifest.get("tables")
    if not isinstance(raw, list):
        tally.once("DAT-09", "MANIFEST_INVALID")
        return ()
    items: list[Json] = []
    for item in raw:
        if isinstance(item, dict):
            items.append(cast(Json, item))
        else:
            tally.once("DAT-09", "MANIFEST_INVALID")
    return tuple(items)


def _locate(
    bundle: Path,
    name: str,
    listed: tuple[Json, ...],
    tally: Tally,
) -> tuple[Path | None, Json | None]:
    item = next(
        (candidate for candidate in listed if candidate.get("name") == name), None
    )
    if item is not None:
        relative = item.get("file")
        if not isinstance(relative, str):
            tally.once("DAT-09", "MANIFEST_INVALID")
            return None, item
        try:
            return resolve_inside(bundle, relative), item
        except PathRefusal as exc:
            tally.once("DAT-09", exc.reason)
            return None, item
    for suffix in (".csv", ".parquet"):
        candidate = bundle / f"{name}{suffix}"
        if candidate.is_file():
            return candidate, None
    return None, None


def _accepted_headers(schema: Mapping[str, Any]) -> tuple[tuple[str, ...], ...]:
    expected = header_names(cast(dict[str, Any], schema))
    added = ADDED_COLUMN.get(str(schema.get("$id", "")))
    return expected, tuple(name for name in expected if name != added)


def _header_matches(header: tuple[str, ...], schema: Mapping[str, Any]) -> bool:
    return header in _accepted_headers(schema)


def _header_ok(
    tally: Tally, header: tuple[str, ...], schema: Mapping[str, Any], suffix: str
) -> bool:
    accepted = _accepted_headers(schema)
    if header in accepted:
        return True
    same_names = sorted(header) in [sorted(names) for names in accepted]
    reason = (
        "HEADER_MISMATCH" if same_names or suffix == ".parquet" else "HEADER_MISSING"
    )
    tally.once("DAT-08", reason)
    # Every other column stands: what is missing here is a marker of the records.
    if set(header) < set(accepted[0]) <= set(header) | set(MARKER_KEYS):
        tally.once("DAT-173", MISSING_AT["record"])
    return False


def _hash_and_count(tally: Tally, path: Path, item: Json, rows: int) -> None:
    expected_hash = item.get("sha256")
    if not isinstance(expected_hash, str):
        tally.once("DAT-09", "MANIFEST_INVALID")
    elif expected_hash != sha256_file(path):
        tally.once("DAT-09", "HASH_MISMATCH")
    expected_rows = item.get("row_count")
    if isinstance(expected_rows, bool) or not isinstance(expected_rows, int):
        tally.once("DAT-09", "MANIFEST_INVALID")
    elif expected_rows != rows:
        tally.once("DAT-09", "ROW_COUNT_MISMATCH")


def _parquet_types(
    schema: Mapping[str, Any],
    header: tuple[str, ...],
    physical: tuple[str, ...],
    tally: Tally,
) -> None:
    properties = cast(dict[str, Any], schema["properties"])
    for name, declared in zip(header, physical, strict=False):
        if name not in properties:
            continue
        expected = normalise_parquet_type(
            parquet_type(cast(dict[str, Any], schema), name)
        )
        observed = normalise_parquet_type(declared)
        if observed != expected:
            tally.hit("DAT-08", "PARQUET_TYPE")


def _catalogue(path: Path | None, tally: Tally) -> dict[str, tuple[str, str]] | None:
    if path is None or not path.is_file():
        return None
    import csv

    catalogue: dict[str, tuple[str, str]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for index, row in enumerate(csv.DictReader(handle)):
            cell = row.get("cell", "")
            if cell in catalogue:
                tally.once("DAT-51", "CATALOGUE_DUPLICATE_CELL", index)
                continue
            catalogue[cell] = (
                row.get("resolution", ""),
                row.get("in_greater_doha", ""),
            )
    return catalogue


def _attribute_tokens(contract: str, table: str, header: tuple[str, ...]) -> set[str]:
    if contract not in PERSON_CONTRACTS:
        return set()
    tokens: set[str] = set()
    for name in header:
        if (table, name) in ATTRIBUTE_EXCEPTIONS:
            continue
        tokens.update(part for part in name.split("_") if part in SEX_GENDER_COLUMNS)
    return tokens


def _columns(
    contract: str, table: str, header: tuple[str, ...], adapter: str, tally: Tally
) -> None:
    del adapter
    raw = set(header)
    if contract == "employment.v1" and table == "employment_spell":
        raw.discard("gender")
    names = raw | _attribute_tokens(contract, table, header)
    if names & SEX_GENDER_COLUMNS:
        if names & ATTRIBUTE_SEX:
            tally.once("DAT-141", "SEX_OR_GENDER_COLUMN")
        if names & ATTRIBUTE_NATIONALITY:
            tally.once("DAT-141", "NATIONALITY_COLUMN")
    if contract == "wages.v1" and names & WAGE_DENY_COLUMNS:
        tally.once("DAT-40", "WAGE_DENY_COLUMN")
    if contract == "residence.v1" and names & RESIDENCE_DENY_COLUMNS:
        tally.once("DAT-50", "ADDRESS_COLUMN")
    if contract == "mobility.v1" and names & MOBILITY_DENY_COLUMNS:
        tally.once("DAT-61", "MOVEMENT_IDENTIFIER")
    if contract == "employment.v1" and any(
        "worksite" in name and name != "worksite_basis" for name in names
    ):
        tally.once("DAT-33", "WORKSITE_COLUMN")
    if any(name == "share" or name.endswith("_share") for name in names):
        tally.once("DAT-169", "STORED_SHARE")
    del table


def _calendar_date(value: str) -> tuple[int, int, int] | None:
    if re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) is None:
        return None
    year, month, day = (int(part) for part in value.split("-"))
    if month not in range(1, 13):
        return None
    if day not in range(1, calendar.monthrange(year, month)[1] + 1):
        return None
    return year, month, day


def _schema_reason(defect: str) -> str:
    kind, _, field = defect.partition(":")
    if field == "working_days" and kind in {"minimum", "maximum"}:
        return "WORKING_DAYS_RANGE"
    if field == "extra_hours" and kind in {"minimum", "maximum", "precision"}:
        return "EXTRA_HOURS_RANGE"
    if kind == "scale":
        return "DECIMAL_SCALE"
    if kind == "calendar":
        return "IMPOSSIBLE_DATE"
    if kind in {"minimum", "maximum", "precision"}:
        return "VALUE_RANGE"
    return "SCHEMA_REJECTED"


def _zero_amount(value: str) -> bool:
    try:
        return Decimal(value) == 0
    except InvalidOperation:
        return False


def _omission(
    tally: Tally, schema: Mapping[str, Any], table: str, index: int, row: Row
) -> None:
    typed = cast(dict[str, Any], schema)
    for name, value in row.items():
        if name not in typed["properties"] or not is_nullable(typed, name):
            continue
        numeric_zero = is_numeric(typed, name) and _zero_amount(value)
        text_zero = not is_numeric(typed, name) and value == "0"
        if numeric_zero or text_zero:
            tally.hit("DAT-07", "OMISSION_AS_ZERO", table, index)


def _identifiers(
    tally: Tally,
    table: str,
    index: int,
    row: Row,
    main_numbers: frozenset[str] | None,
    fc_numbers: frozenset[str] | None,
) -> int:
    """Check and normalise the identifiers of one row; return its repaired fields.

    The columns looked at are those of `IDENTIFIER_COLUMNS` and the registration
    number of a company. A field is repaired when it is accepted and its normal
    form differs from the text that came. A refused field, a placeholder and a
    number that no register could accept are not counted, and an exact `ROW-`
    identity keeps its spelling, so it is never a repair.
    """
    repaired = 0
    for name, kind in IDENTIFIER_COLUMNS.items():
        if name not in row or row[name] == "":
            continue
        reason = classify(kind, row[name])
        if reason == "PLACEHOLDER":
            tally.hit("DAT-02", "PLACEHOLDER", table, index)
        elif reason is not None:
            tally.hit("DAT-12", reason, table, index)
        else:
            came = row[name]
            row[name] = normalise(came)
            repaired += row[name] != came
    if "registration_number" not in row:
        return repaired
    came = row.get("registration_number", "")
    row["registration_number"] = registration_key(came)
    value = row["registration_number"]
    if main_numbers is None or fc_numbers is None:
        tally.once("DAT-12", "MISSING_REGISTER_FILE", index)
        return repaired
    if normalise(value).startswith("ROW-"):
        if ROW_KEY.fullmatch(value) is None or value not in main_numbers:
            tally.hit("DAT-12", "REGISTRATION_ABSENT", table, index)
    elif placeholder(value):
        tally.hit("DAT-02", "PLACEHOLDER", table, index)
    elif value not in main_numbers and value not in fc_numbers:
        tally.hit("DAT-12", "REGISTRATION_ABSENT", table, index)
    else:
        repaired += value != came
    return repaired


def _numbers(values: frozenset[str] | None) -> tuple[str, ...]:
    if values is None:
        return ()
    return tuple(values)


def _checker(
    contract: str,
    dependencies: FeedDependencies,
    nationality: NationalityList,
    adapter: str,
    catalogue: dict[str, tuple[str, str]] | None,
    coverage_months: tuple[tuple[str, str], ...],
    reference_period: str,
    folder: int | None,
) -> RowChecker | None:
    """The row check of this contract, ready before the first row."""
    if contract == "business_register.v1":
        return RegisterRows(dependencies, nationality, catalogue, work_folder=folder)
    if contract == "employment.v1":
        return EmploymentRows(dependencies, nationality, adapter, work_folder=folder)
    if contract == "wages.v1":
        return WageRows(
            dependencies,
            coverage_months,
            reference_period,
            work_folder=folder,
        )
    if contract == "residence.v1":
        return ResidenceRows(catalogue, work_folder=folder)
    if contract == "mobility.v1":
        return MobilityRows(catalogue, nationality, work_folder=folder)
    return None


def _walk_feeds(
    bundle: Path,
    contract: str,
    manifest: Json,
    adapter: str,
    tally: Tally,
    reader: ParquetReader,
    folder: int | None,
    checker: RowChecker | None,
    main_numbers: frozenset[str] | None,
    fc_numbers: frozenset[str] | None,
    reference_period: str,
) -> dict[str, int]:
    """Read each table once, then say the period reasons that need every table."""
    tally.at(Step.FILE_LIST, 0)
    listed = _listed(manifest, tally)
    expected = CONTRACT_TABLES[contract]
    named = {str(item.get("name")) for item in listed}
    allowed = {"feed_manifest.json", "coverage.json"}
    extra = False
    seen_names: set[str] = set()
    for listed_item in listed:
        item_name = str(listed_item.get("name", ""))
        if item_name not in expected or item_name in seen_names:
            extra = True
        seen_names.add(item_name)
    counts: dict[str, int] = {}
    present: dict[str, set[str]] = {}
    period = _period_span(contract, reference_period)
    for name in expected:
        tally.at(Step.FILES, TABLE_ORDINALS[name])
        if name not in named:
            tally.once("DAT-09", "MISSING_FILE")
        path, item = _locate(bundle, name, listed, tally)
        if item is not None:
            check_level(
                tally,
                contract,
                item,
                manifest,
                "DAT-09",
                "MANIFEST_INVALID",
                level="table",
            )
        if path is not None:
            allowed.add(path.name)
        if path is None:
            continue
        kept = _walk_table(
            contract,
            name,
            path,
            item,
            manifest,
            adapter,
            tally,
            reader,
            folder,
            checker,
            main_numbers,
            fc_numbers,
            period,
            present,
        )
        if kept is not None:
            counts[name] = kept
    tally.at(Step.EXTRA_FILES, 0)
    for entry in bundle.iterdir():
        if entry.name not in allowed:
            extra = True
    if extra:
        tally.once("DAT-09", "EXTRA_FILE")
    _period_end(tally, contract, present, period)
    return counts


def _walk_table(
    contract: str,
    name: str,
    path: Path,
    item: Json | None,
    manifest: Json,
    adapter: str,
    tally: Tally,
    reader: ParquetReader,
    folder: int | None,
    checker: RowChecker | None,
    main_numbers: frozenset[str] | None,
    fc_numbers: frozenset[str] | None,
    period: PeriodSpan,
    present: dict[str, set[str]],
) -> int | None:
    """Walk one table in batches. A break says only the read failure."""
    ordinal = TABLE_ORDINALS[name]
    draft = tally.draft()
    with KeyLog(folder) as grain:
        marker = CsvFileMarker()
        schema = load_schema(contract, name)
        rows_read = 0
        repaired = 0
        header: tuple[str, ...] = ()
        physical: tuple[str, ...] = ()
        try:
            stream = _open_batches(path, reader, FEED_BATCH)
            with closing(stream) as batches:
                header, physical = next(batches)
                header_ok = _header_matches(header, schema)
                for batch in batches:
                    if path.suffix == ".parquet":
                        _today_instants(batch, header, physical)
                    for row in batch:
                        if path.suffix == ".csv":
                            marker.add(row)
                        if header_ok:
                            repaired += _judge_row(
                                contract,
                                name,
                                rows_read,
                                row,
                                schema,
                                draft,
                                checker,
                                grain,
                                main_numbers,
                                fc_numbers,
                                period,
                                present,
                            )
                            draft.at(Step.MARKERS, ordinal)
                            check_row(
                                draft, contract, name, rows_read, row, adapter, manifest
                            )
                        rows_read += 1
                    if batch:
                        del row
                    batch.clear()
        except ReadFailure as exc:
            grain.close()
            if checker is not None:
                checker.forget(name)
            present.pop(name, None)
            tally.at(Step.FILES, TABLE_ORDINALS[name])
            rule_id = "DAT-09" if exc.reason == "MISSING_FILE" else "DAT-08"
            tally.once(rule_id, exc.reason)
            return None
        draft.at(Step.FILES, TABLE_ORDINALS[name])
        if path.suffix == ".parquet":
            check_file(draft, contract, path, (), manifest, reader)
        else:
            check_csv_file(draft, contract, marker, manifest)
        if physical:
            _parquet_types(schema, header, physical, draft)
        _columns(contract, name, header, adapter, draft)
        if not _header_ok(draft, header, schema, path.suffix):
            grain.close()
            if checker is not None:
                checker.forget(name)
            present.pop(name, None)
            tally.take(draft)
            return None
        if item is not None:
            _hash_and_count(draft, path, item, rows_read)
        _table_end(draft, contract, name, header, adapter, repaired, grain)
        tally.at(Step.MARKERS, ordinal)
        tally.take(draft)
        present.setdefault(name, set())
        return rows_read


def _open_batches(path: Path, reader: ParquetReader, size: int) -> Any:
    if path.suffix == ".parquet":
        return reader.batches(path, size)
    if path.suffix == ".csv":
        return readers.csv_batches(path, size)
    raise ReadFailure("FORMAT")


def _today_instants(
    batch: list[Row], header: tuple[str, ...], physical: tuple[str, ...]
) -> None:
    """Spell Parquet instants as today's whole-table reader does."""
    stamps = [
        name
        for name, declared in zip(header, physical, strict=False)
        if declared.upper().replace(" ", "") in _TIMESTAMP_TYPES
    ]
    if not stamps:
        return
    for row in batch:
        for name in stamps:
            matched = _PARQUET_INSTANT.fullmatch(row.get(name, ""))
            if matched is not None:
                row[name] = matched.group(1) + "Z"


def _judge_row(
    contract: str,
    name: str,
    index: int,
    row: Row,
    schema: Mapping[str, Any],
    draft: Tally,
    checker: RowChecker | None,
    grain: KeyLog,
    main_numbers: frozenset[str] | None,
    fc_numbers: frozenset[str] | None,
    period: PeriodSpan,
    present: dict[str, set[str]],
) -> int:
    """Schema, periods, omissions, identifiers and grain, then the row check.

    It gives back how many identifiers of the row were read in a repaired spelling.
    """
    ordinal = TABLE_ORDINALS[name]
    draft.at(Step.SEMANTICS, 2 * ordinal)
    for defect in row_errors(cast(dict[str, Any], schema), row):
        draft.hit("DAT-08", _schema_reason(defect), name, index)
    for field in PERIOD_FIELDS[name]:
        if row.get(field, "") == "":
            draft.hit("DAT-05", "NO_REFERENCE_PERIOD", name, index)
    _omission(draft, schema, name, index, row)
    repaired = _identifiers(draft, name, index, row, main_numbers, fc_numbers)
    _grain_row(grain, name, index, row)
    _period_row(draft, contract, name, index, row, period, present)
    if checker is not None:
        checker.row(draft, name, index, row)
    return repaired


def _period_row(
    tally: Tally,
    contract: str,
    name: str,
    index: int,
    row: Row,
    period: PeriodSpan,
    present: dict[str, set[str]],
) -> None:
    """A feed holds every month of its period, and no row lies outside it."""
    if contract not in PERIOD_MONTH_CONTRACTS:
        return
    if not period.months:
        return
    months = present.setdefault(name, set())
    tally.at(Step.PERIODS, TABLE_ORDINALS[name])
    for field in PERIOD_FIELDS[name]:
        value = row.get(field, "")
        if value == "":
            continue
        month = value[:7]
        if MONTH.fullmatch(month) is None:
            continue
        months.add(month)
        if month not in period.months:
            tally.hit("DAT-05", "PERIOD_OUTSIDE", name, index)
        if contract in AS_OF_DATE_CONTRACTS and field == "as_of_date":
            parsed = _calendar_date(value)
            if (
                parsed is not None
                and parsed[2] != calendar.monthrange(parsed[0], parsed[1])[1]
            ):
                tally.hit("DAT-05", "AS_OF_NOT_MONTH_END", name, index)


def _period_end(
    tally: Tally,
    contract: str,
    present: dict[str, set[str]],
    period: PeriodSpan,
) -> None:
    tally.at(Step.PERIODS, 0)
    if contract not in PERIOD_MONTH_CONTRACTS:
        return
    if period.reversed:
        tally.once("DAT-05", "PERIOD_REVERSED")
        return
    if not period.months:
        return
    tally.at(Step.PERIODS_END, 0)
    for months in present.values():
        if any(month not in months for month in period.months):
            tally.once("DAT-05", "PERIOD_MONTH_MISSING")


def _table_end(
    tally: Tally,
    contract: str,
    name: str,
    header: tuple[str, ...],
    adapter: str,
    repaired: int,
    grain: KeyLog,
) -> None:
    """What a table says once its last row was judged."""
    ordinal = TABLE_ORDINALS[name]
    tally.at(Step.SEMANTICS, 2 * ordinal)
    _columns(contract, name, header, adapter, tally)
    # A movement table holds no identifier and has no reason: a column of one
    # there is refused under DAT-61, and nothing of it is counted.
    reason = SPELLING_REPAIRED_REASONS.get(name)
    if repaired and reason is not None:
        tally.note("DAT-02", reason, repaired)
    tally.at(Step.SEMANTICS, 2 * ordinal + 1)
    _grain_end(tally, name, grain)


def _grain_row(log: KeyLog, name: str, index: int, row: Mapping[str, str]) -> None:
    fields = GRAIN_KEYS.get(name)
    if fields is not None:
        log.add(tuple(row.get(field, "") for field in fields), index)


def _grain_end(tally: Tally, name: str, log: KeyLog) -> None:
    """One row per declared grain key (document 03 section 6 table grains)."""
    if name not in GRAIN_KEYS:
        log.close()
        return
    rule_id = "DAT-61" if name in MOBILITY_GRAIN_TABLES else "DAT-20"
    for index in repeated(log):
        tally.hit(rule_id, "DUPLICATE_GRAIN", name, index)


def _quarantine(counts: dict[str, int], tally: Tally) -> None:
    for ordinal, (name, rows) in enumerate(counts.items()):
        tally.at(Step.QUARANTINE, TABLE_ORDINALS.get(name, ordinal))
        marked = tally.marked(name)
        if rows and share_exceeds(marked, rows, QUARANTINE_LIMIT):
            tally.once("DAT-10", "QUARANTINE_THRESHOLD")
