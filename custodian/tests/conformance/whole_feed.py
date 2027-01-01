"""Measure for tests only: the whole-table walk of check_feed as it stood.

This module is not used by the product. It holds the present walk so a later
batch walk can be compared with today's report, entry by entry and in order.
"""

import calendar
import json
import re
from collections.abc import Mapping, Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, cast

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
    CONTRACT_MARKERS,
    MARKER_KEYS,
    MISSING_AT,
    NULL_ADAPTERS,
    _differs,
    _footer,
    _formed,
    check_level,
)
from eii_custodian.conformance.models import FeedDependencies, NationalityList
from eii_custodian.conformance.nationality import resolve_nationality_groups
from eii_custodian.conformance.quality import share_exceeds
from eii_custodian.conformance.readers import (
    ParquetReader,
    ReadFailure,
    read_table,
    sha256_file,
)
from eii_custodian.conformance.report import Report, refuse, scrub
from eii_custodian.conformance.rules_employment import check_employment
from eii_custodian.conformance.rules_mobility import check_mobility
from eii_custodian.conformance.rules_register import check_register
from eii_custodian.conformance.rules_residence import check_residence
from eii_custodian.conformance.rules_wages import check_wages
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

REFERENCE_PERIOD = re.compile(r"^[0-9]{4}-(0[1-9]|1[0-2])(/[0-9]{4}-(0[1-9]|1[0-2]))?$")

Row = dict[str, str]
Json = dict[str, Any]


def _csv_marker(rows: tuple[dict[str, str], ...]) -> dict[str, str]:
    """Only a uniform, well-formed column can speak for a CSV file."""
    first: dict[str, str] = {}
    mixed: set[str] = set()  # another value, or a row without the column
    for row in rows:
        for key in MARKER_KEYS:
            if key not in row or first.setdefault(key, row[key]) != row[key]:
                mixed.add(key)
    return {
        key: first[key]
        for key in MARKER_KEYS
        if key in first and key not in mixed and _formed(key, first[key])
    }


def check_file(
    tally: Tally,
    contract: str,
    path: Path,
    rows: tuple[dict[str, str], ...],
    manifest: Mapping[str, object],
    reader: ParquetReader,
) -> None:
    """Read the footer, or the CSV's own rows; never borrow manifest keys."""
    if path.suffix == ".parquet":
        check_level(
            tally,
            contract,
            _footer(path, reader),
            manifest,
            "DAT-173",
            "MARKER_MISSING",
            level="file",
        )
    elif contract in CONTRACT_MARKERS:
        if not rows:
            tally.once("DAT-173", "MARKER_MISSING")
            tally.once("DAT-173", MISSING_AT["file"])
        elif _differs(_csv_marker(rows), manifest, known_only=True):
            tally.once("DAT-173", "MARKER_DIFFERS")


def check_rows(
    tally: Tally,
    contract: str,
    table: str,
    rows: tuple[dict[str, str], ...],
    adapter: str,
    manifest: Mapping[str, object],
) -> None:
    """Compare every row, including rows quarantined by an earlier check."""
    if contract not in CONTRACT_MARKERS:
        return
    for index, row in enumerate(rows):
        if adapter not in NULL_ADAPTERS and any(
            key in row and not row[key].strip() for key in MARKER_KEYS
        ):
            tally.hit("DAT-173", "MARKER_BLANK", table, index)
        if _differs(row, manifest, known_only=True):
            tally.hit("DAT-173", "MARKER_DIFFERS", table, index)


def check_feed(
    bundle: Path,
    contract: str,
    register_file: Path,
    fc_register_file: Path,
    cell_catalogue: Path | None,
    dependencies: FeedDependencies | None = None,
    nationality_groups: Sequence[str] | None = None,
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
    with ParquetReader() as reader:
        tables, headers = _tables(bundle, contract, manifest, adapter, tally, reader)
    reference_period = str(manifest.get("reference_period", ""))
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
    _semantics(
        contract,
        adapter,
        tables,
        headers,
        supplied,
        nationality,
        catalogue,
        main_numbers,
        fc_numbers,
        coverage_months,
        reference_period,
        tally,
    )
    for name, rows in tables.items():
        tally.at(Step.MARKERS, TABLE_ORDINALS[name])
        check_rows(tally, contract, name, rows, adapter, manifest)
    _quarantine(tables, tally)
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


def _tables(
    bundle: Path,
    contract: str,
    manifest: Json,
    adapter: str,
    tally: Tally,
    reader: ParquetReader,
) -> tuple[dict[str, tuple[Row, ...]], dict[str, tuple[str, ...]]]:
    tally.at(Step.FILE_LIST, 0)
    listed = _listed(manifest, tally)
    tables: dict[str, tuple[Row, ...]] = {}
    headers: dict[str, tuple[str, ...]] = {}
    expected = CONTRACT_TABLES[contract]
    named = {str(item.get("name")) for item in listed}
    allowed = {"feed_manifest.json", "coverage.json"}
    extra = False
    seen_names: set[str] = set()
    for item in listed:
        item_name = str(item.get("name", ""))
        if item_name not in expected or item_name in seen_names:
            extra = True
        seen_names.add(item_name)
    for name in expected:
        tally.at(Step.FILES, TABLE_ORDINALS[name])
        if name not in named:
            tally.once("DAT-09", "MISSING_FILE")
        path, located = _locate(bundle, name, listed, tally)
        if located is not None:
            check_level(
                tally,
                contract,
                located,
                manifest,
                "DAT-09",
                "MANIFEST_INVALID",
                level="table",
            )
        if path is not None:
            allowed.add(path.name)
        if path is None:
            continue
        try:
            header, rows, physical = read_table(path, reader)
        except ReadFailure as exc:
            rule_id = "DAT-09" if exc.reason == "MISSING_FILE" else "DAT-08"
            tally.once(rule_id, exc.reason)
            continue
        check_file(tally, contract, path, rows, manifest, reader)
        headers[name] = header
        schema = load_schema(contract, name)
        if physical:
            _parquet_types(schema, header, physical, tally)
        _columns(contract, name, header, adapter, tally)
        if not _header_ok(tally, header, schema, path.suffix):
            continue
        tables[name] = rows
        if located is not None:
            _hash_and_count(tally, path, located, len(rows))
    tally.at(Step.EXTRA_FILES, 0)
    for entry in bundle.iterdir():
        if entry.name not in allowed:
            extra = True
    if extra:
        tally.once("DAT-09", "EXTRA_FILE")
    return tables, headers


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


def _header_ok(
    tally: Tally, header: tuple[str, ...], schema: Mapping[str, Any], suffix: str
) -> bool:
    expected = header_names(cast(dict[str, Any], schema))
    added = ADDED_COLUMN.get(str(schema.get("$id", "")))
    if header in (expected, tuple(name for name in expected if name != added)):
        return True
    same_names = set(header) == set(expected) and len(header) == len(expected)
    reason = (
        "HEADER_MISMATCH" if same_names or suffix == ".parquet" else "HEADER_MISSING"
    )
    tally.once("DAT-08", reason)
    # Every other column stands: what is missing here is a marker of the records.
    if set(header) < set(expected) <= set(header) | set(MARKER_KEYS):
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


def _semantics(
    contract: str,
    adapter: str,
    tables: dict[str, tuple[Row, ...]],
    headers: dict[str, tuple[str, ...]],
    dependencies: FeedDependencies,
    nationality: NationalityList,
    catalogue: dict[str, tuple[str, str]] | None,
    main_numbers: frozenset[str] | None,
    fc_numbers: frozenset[str] | None,
    coverage_months: tuple[tuple[str, str], ...],
    reference_period: str,
    tally: Tally,
) -> None:
    for name, rows in tables.items():
        ordinal = TABLE_ORDINALS[name]
        tally.at(Step.SEMANTICS, 2 * ordinal)
        schema = load_schema(contract, name)
        _columns(contract, name, headers.get(name, ()), adapter, tally)
        repaired = 0
        for index, row in enumerate(rows):
            for defect in row_errors(schema, row):
                tally.hit("DAT-08", _schema_reason(defect), name, index)
            for field in PERIOD_FIELDS[name]:
                if row.get(field, "") == "":
                    tally.hit("DAT-05", "NO_REFERENCE_PERIOD", name, index)
            _omission(tally, schema, name, index, row)
            repaired += _identifiers(tally, name, index, row, main_numbers, fc_numbers)
        # A movement table holds no identifier and has no reason: a column of one
        # there is refused under DAT-61, and nothing of it is counted.
        reason = SPELLING_REPAIRED_REASONS.get(name)
        if repaired and reason is not None:
            tally.note("DAT-02", reason, repaired)
        tally.at(Step.SEMANTICS, 2 * ordinal + 1)
        _grain(tally, name, rows)
    _periods(tally, contract, tables, reference_period)
    if contract == "business_register.v1":
        check_register(tally, tables, dependencies, nationality, catalogue)
    elif contract == "employment.v1":
        check_employment(
            tally,
            tables.get("employment_spell", ()),
            dependencies,
            nationality,
            adapter,
        )
    elif contract == "wages.v1":
        check_wages(
            tally,
            tables.get("salary_file", ()),
            tables.get("salary_record", ()),
            dependencies,
            coverage_months,
            reference_period,
        )
    elif contract == "residence.v1":
        check_residence(tally, tables.get("residence", ()), catalogue)
    elif contract == "mobility.v1":
        check_mobility(tally, tables, catalogue, nationality)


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


def _periods(
    tally: Tally,
    contract: str,
    tables: dict[str, tuple[Row, ...]],
    reference_period: str,
) -> None:
    """A feed holds every month of its period, and no row lies outside it."""
    tally.at(Step.PERIODS, 0)
    if contract not in PERIOD_MONTH_CONTRACTS:
        return
    if span_reversed(reference_period):
        tally.once("DAT-05", "PERIOD_REVERSED")
        return
    span = span_months(reference_period)
    if not span:
        return
    present: dict[str, set[str]] = {}
    for name, rows in tables.items():
        tally.at(Step.PERIODS, TABLE_ORDINALS[name])
        months = present.setdefault(name, set())
        for index, row in enumerate(rows):
            for field in PERIOD_FIELDS[name]:
                value = row.get(field, "")
                if value == "":
                    continue
                month = value[:7]
                if MONTH.fullmatch(month) is None:
                    continue
                months.add(month)
                if month not in span:
                    tally.hit("DAT-05", "PERIOD_OUTSIDE", name, index)
                if contract in AS_OF_DATE_CONTRACTS and field == "as_of_date":
                    parsed = _calendar_date(value)
                    if (
                        parsed is not None
                        and parsed[2] != calendar.monthrange(parsed[0], parsed[1])[1]
                    ):
                        tally.hit("DAT-05", "AS_OF_NOT_MONTH_END", name, index)
    tally.at(Step.PERIODS_END, 0)
    for _name, months in present.items():
        if any(month not in months for month in span):
            tally.once("DAT-05", "PERIOD_MONTH_MISSING")


def _grain(tally: Tally, name: str, rows: tuple[Row, ...]) -> None:
    """One row per declared grain key (document 03 section 6 table grains)."""
    fields = GRAIN_KEYS.get(name)
    if fields is None:
        return
    rule_id = "DAT-61" if name in MOBILITY_GRAIN_TABLES else "DAT-20"
    log = KeyLog()
    for index, row in enumerate(rows):
        log.add(tuple(row.get(field, "") for field in fields), index)
    for index in repeated(log):
        tally.hit(rule_id, "DUPLICATE_GRAIN", name, index)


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


def _quarantine(tables: dict[str, tuple[Row, ...]], tally: Tally) -> None:
    for ordinal, (name, rows) in enumerate(tables.items()):
        tally.at(Step.QUARANTINE, TABLE_ORDINALS.get(name, ordinal))
        marked = tally.marked(name)
        if rows and share_exceeds(marked, len(rows), QUARANTINE_LIMIT):
            tally.once("DAT-10", "QUARANTINE_THRESHOLD")


def _numbers(values: frozenset[str] | None) -> tuple[str, ...]:
    if values is None:
        return ()
    return tuple(values)
