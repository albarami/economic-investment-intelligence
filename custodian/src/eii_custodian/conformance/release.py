"""Structural release-input checks. Specimens are not engine-generated release evidence."""

import json
from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, cast

from eii_custodian.conformance.constants import (
    EVENT_DAY_TYPES,
    FORBIDDEN_RELEASE_COLUMNS,
    INTERNATIONAL_VISITORS,
    MOBILITY_DENY_COLUMNS,
    MOVEMENT_RELEASE_TABLES,
    PARAMETER_SET_RULES,
    PUBLIC_SPLIT_TABLES,
    REGISTRATION_TABLES,
    RELEASE_CATALOGUE,
    SHARED_RULES,
    SITUATION_KEYS,
    SUPPRESSION_CODES,
)
from eii_custodian.conformance.identifiers import holds_identifier
from eii_custodian.conformance.locate import PathRefusal, resolve_inside, under_vault
from eii_custodian.conformance.marker import MARKER_KEYS, MISSING_AT, check_level
from eii_custodian.conformance.models import NationalityList, ReleaseDependencies
from eii_custodian.conformance.nationality import resolve_nationality_groups
from eii_custodian.conformance.readers import (
    ParquetReader,
    ReadFailure,
    parquet_footer,
    parquet_kv,
    read_table,
    sha256_file,
)
from eii_custodian.conformance.release_agree import release_agreements
from eii_custodian.conformance.release_bind import (
    bind_manifest,
    compare_file_schema,
    registry_rows,
    registry_types,
    take_declared_schemas,
)
from eii_custodian.conformance.release_checks import (
    count_shape,
    duplicate_names,
    inventory,
    presence_shape,
    public_separation,
    required_columns,
    rules,
    units,
)
from eii_custodian.conformance.release_pass import (
    identifier_walk,
    split_units,
    structural_rules,
)
from eii_custodian.conformance.release_tables import (
    ALLOW,
    FEED_SPLIT_TABLES,
    HOUSING,
    KEYS,
    OCCUPATION,
    PROTECTED,
    PUBLIC_ONLY_FORBIDDEN,
    REGISTRY,
    SIMULATED,
    _attribute_parts,
    _extra_files,
    _manifest_fields,
    _period,
    _split_value,
    _window,
)
from eii_custodian.conformance.report import Report, refuse, scrub
from eii_custodian.conformance.tally import Tally

Row = dict[str, str]
Json = dict[str, Any]


def check_release(
    release: Path,
    dependencies: ReleaseDependencies | None = None,
    nationality_groups: Sequence[str] | None = None,
) -> Report:
    """Check a release directory as a validator specimen, never as engine output."""
    supplied = dependencies or ReleaseDependencies()
    nationality = resolve_nationality_groups(nationality_groups)
    if under_vault(release):
        return scrub([refuse("DAT-09", "VAULT_PATH")], "validator_specimen", ())
    tally = Tally()
    manifest = _manifest(release, tally)
    if manifest is None:
        return scrub(tally.entries(), "validator_specimen", ())
    kind = str(manifest.get("release_kind", ""))
    declared = _declared_names(manifest)
    with ParquetReader() as reader:
        tables, headers, physical, metadata, metadata_pairs = _load_tables(
            release, manifest, tally, reader
        )
    _markers(manifest, tables, headers, metadata, tally)
    duplicate_names(declared, tally)
    inventory(kind, declared, supplied, tally)
    units(tables, tally)
    take_declared_schemas()
    bind_manifest(manifest, kind, tally, tables.get("source_registry", ()))
    schemas = take_declared_schemas()
    if "rules_version" in tables:
        rules(tables["rules_version"], tally)
    _extra_files(release, manifest, tally)
    _membership(kind, tables, supplied, tally)
    window = _window(manifest.get("window_period"))
    for name, rows in tables.items():
        header = headers.get(name, ())
        _columns(name, rows, header, supplied, tally)
        registry_types(name, header, physical.get(name, ()), tally)
        compare_file_schema(
            name, header, physical.get(name, ()), schemas.get(name), tally
        )
        registry_rows(name, rows, tally)
        _values(name, rows, nationality, window, tally)
    structural_rules(kind, tables, manifest, metadata, supplied, tally, metadata_pairs)
    release_agreements(tables, manifest, supplied, tally)
    parents: dict[tuple[str, ...], str] = {
        cast(tuple[str, ...], key): value
        for key, value in _presence(tables.get("presence_count", ()), tally).items()
    }
    _splits(tables.get("presence_split", ()), tally, ("unit_id",), parents)
    _splits(
        tables.get("flow_split", ()),
        tally,
        ("origin_unit_id", "destination_unit_id"),
        cast(
            dict[tuple[str, ...], str],
            {
                (
                    row.get("origin_unit_id", ""),
                    row.get("destination_unit_id", ""),
                    row.get("day_type", ""),
                    row.get("hour", ""),
                    row.get("summer", ""),
                ): row.get("status") or "published"
                for row in tables.get("flow_hourly", ())
            },
        ),
    )
    split_units(tables, tally)
    if "suppression_reason" in tables:
        _suppression(tables["suppression_reason"], tally)
    return scrub(tally.entries(), "validator_specimen", ())


def _marker_level(
    contract: str, document: Json, parent: Json | None, tally: Tally, level: str
) -> None:
    """Validate this level in its own right before comparing it with its parent."""
    check_level(
        tally,
        contract,
        document,
        parent,
        "DAT-174",
        "MARKER_MISSING",
        level=level,
        marker_rule="DAT-174",
        independent=True,
    )


def _markers(
    manifest: Json,
    tables: dict[str, tuple[Row, ...]],
    headers: dict[str, tuple[str, ...]],
    metadata: dict[str, dict[str, str]],
    tally: Tally,
) -> None:
    """Each release level states its own marker; no value is filled from a parent."""
    raw = manifest.get("tables")
    entries = (
        [item for item in raw if isinstance(item, dict)]
        if isinstance(raw, list)
        else []
    )
    public_only = manifest.get("release_kind") == "public_only"
    generators: dict[str, Json] = {}
    for item in entries:
        name = str(item.get("name", ""))
        contract = (
            "business_register.v1"
            if public_only
            else "employment.v1"
            if name in PROTECTED
            else "mobility.v1"
            if name in SIMULATED
            else "business_register.v1"
        )
        reference = None
        if contract != "business_register.v1":
            reference = generators.setdefault(contract, item)
        _marker_level(contract, item, reference, tally, "table")
        _marker_level(contract, metadata.get(name, {}), item, tally, "file")
        if contract == "business_register.v1":
            columns: Json = dict.fromkeys(headers.get(name, ()))
            _marker_level(contract, columns, None, tally, "record")
        elif name in PROTECTED:
            if any(key not in headers.get(name, ()) for key in MARKER_KEYS):
                tally.once("DAT-174", "MARKER_MISSING")
                tally.once("DAT-174", MISSING_AT["record"])
            for row in tables.get(name, ()):
                _marker_level(contract, row, item, tally, "record")
    root_contract = (
        "business_register.v1"
        if public_only
        else "mobility.v1"
        if any(str(item.get("name")) in SIMULATED for item in entries)
        else "employment.v1"
    )
    parent = generators.get(root_contract)
    _marker_level(root_contract, manifest, parent, tally, "release")


def _wkb_rejected(path: Path, exc: ReadFailure, reader: ParquetReader) -> bool:
    """DuckDB refuses a GeoParquet value whose well-known binary does not parse."""
    if "geo" not in parquet_kv(path, reader, keys_only=True):
        return False
    cause = exc.__cause__
    text = str(cause) if cause is not None else ""
    return "WKB" in text or "binary data" in text


def _release_metadata(
    path: Path, reader: ParquetReader, tally: Tally
) -> tuple[dict[str, str], tuple[tuple[str, str], ...]]:
    """The metadata as a dictionary and as every pair, repeated keys kept.

    An unreadable footer is refused. Undecodable metadata is refused too, and its
    own key presence stays for the Public checks.
    """
    try:
        footer = parquet_footer(path, reader)
    except UnicodeError:
        tally.once("DAT-82", "PARQUET_UNREADABLE")
        return parquet_kv(path, reader, keys_only=True), ()
    if footer is None:
        tally.once("DAT-82", "PARQUET_UNREADABLE")
        return {}, ()
    return dict(footer), footer


def _declared_names(manifest: Json) -> tuple[str, ...]:
    raw = manifest.get("tables")
    if not isinstance(raw, list):
        return ()
    return tuple(str(item.get("name", "")) for item in raw if isinstance(item, dict))


class _DoubledMember(ValueError):
    """A JSON object names one member twice."""


def _members_once(pairs: list[tuple[str, Any]], tally: Tally) -> Json:
    """One JSON object of the manifest. A member written twice is refused.

    The refused object reaches no later check, so its identifiers are named here.
    """
    found: Json = dict(pairs)
    if len(found) != len(pairs):
        for name, value in pairs:
            identifier_walk({name: value}, tally)
        raise _DoubledMember
    return found


def _manifest(release: Path, tally: Tally) -> Json | None:
    path = release / "manifest.json"
    if not path.is_file():
        tally.once("DAT-70", "MISSING_FILE")
        return None

    def members(pairs: list[tuple[str, Any]]) -> Json:
        return _members_once(pairs, tally)

    try:
        loaded = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=members)
    except (json.JSONDecodeError, _DoubledMember):
        tally.once("DAT-70", "MANIFEST_INVALID")
        return None
    if not isinstance(loaded, dict):
        tally.once("DAT-70", "MANIFEST_INVALID")
        return None
    document = cast(Json, loaded)
    if not _manifest_fields(document, tally):
        tally.once("DAT-70", "MANIFEST_INVALID")
    return document


def _load_tables(
    release: Path, manifest: Json, tally: Tally, reader: ParquetReader
) -> tuple[
    dict[str, tuple[Row, ...]],
    dict[str, tuple[str, ...]],
    dict[str, tuple[str, ...]],
    dict[str, dict[str, str]],
    dict[str, tuple[tuple[str, str], ...]],
]:
    raw = manifest.get("tables")
    tables: dict[str, tuple[Row, ...]] = {}
    headers: dict[str, tuple[str, ...]] = {}
    physicals: dict[str, tuple[str, ...]] = {}
    metadata: dict[str, dict[str, str]] = {}
    metadata_pairs: dict[str, tuple[tuple[str, str], ...]] = {}
    if not isinstance(raw, list):
        tally.once("DAT-70", "MANIFEST_INVALID")
        return tables, headers, physicals, metadata, metadata_pairs
    for item in raw:
        if not isinstance(item, dict):
            tally.once("DAT-70", "MANIFEST_INVALID")
            continue
        name = str(item.get("name", ""))
        relative = item.get("file")
        if (
            name not in RELEASE_CATALOGUE
            and name not in FEED_SPLIT_TABLES
            and name != "release_manifest"
        ):
            tally.once("DAT-83", "UNKNOWN_TABLE")
        if name in {"release_manifest"} or name in FEED_SPLIT_TABLES:
            tally.once(
                "DAT-70",
                "SPLIT_FEED_AS_RELEASE"
                if name in FEED_SPLIT_TABLES
                else "RELEASE_MANIFEST_FILE",
            )
        if not isinstance(relative, str):
            tally.once("DAT-81", "PATH_OUTSIDE_BUNDLE")
            continue
        try:
            path = resolve_inside(release, relative)
        except PathRefusal as exc:
            tally.once("DAT-81", exc.reason)
            continue
        if path.suffix != ".parquet":
            tally.once("DAT-70", "FORMAT_NOT_PARQUET")
            continue
        try:
            header, rows, physical = read_table(path, reader)
        except ReadFailure as exc:
            if _wkb_rejected(path, exc, reader):
                tally.once("DAT-82", "WKB_INVALID")
            else:
                tally.once("DAT-82", "PARQUET_UNREADABLE")
            continue
        if name in tables:
            tables[name] = tables[name] + rows
        else:
            tables[name] = rows
            headers[name] = header
            physicals[name] = physical
            metadata[name], metadata_pairs[name] = _release_metadata(
                path, reader, tally
            )
        expected_hash = item.get("sha256")
        if not isinstance(expected_hash, str):
            tally.once("DAT-82", "MANIFEST_INVALID")
        elif expected_hash != sha256_file(path):
            tally.once("DAT-82", "HASH_MISMATCH")
        expected_rows = item.get("row_count")
        if isinstance(expected_rows, bool) or not isinstance(expected_rows, int):
            tally.once("DAT-82", "MANIFEST_INVALID")
        elif expected_rows != len(rows):
            tally.once("DAT-82", "ROW_COUNT_MISMATCH")
    return tables, headers, physicals, metadata, metadata_pairs


def _membership(
    kind: str,
    tables: dict[str, tuple[Row, ...]],
    dependencies: ReleaseDependencies,
    tally: Tally,
) -> None:
    for name in tables:
        if kind == "public_only" and name in PUBLIC_ONLY_FORBIDDEN:
            tally.once("DAT-70", "PUBLIC_ONLY_FORBIDDEN_TABLE")
        if name == "access_score_grid" and not dependencies.access_score_grid_named:
            tally.once("DAT-70", "ACCESS_GRID_UNNAMED")


def _columns(
    name: str,
    rows: tuple[Row, ...],
    header_names: tuple[str, ...],
    dependencies: ReleaseDependencies,
    tally: Tally,
) -> None:
    header = set(header_names)
    if not header and rows:
        header = set(rows[0])
    required_columns(name, header, tally)
    public_separation(name, header, tally)
    if not header:
        return
    allowed = ALLOW.get(name)
    opened = REGISTRY.get(name)
    if name in PROTECTED and allowed is None:
        tally.once("DAT-71", "COLUMN_NOT_ALLOWED")
    if (
        allowed is not None
        and header - allowed
        and not (opened is not None and opened.open)
    ):
        tally.once("DAT-71", "COLUMN_NOT_ALLOWED")
    if header & FORBIDDEN_RELEASE_COLUMNS:
        tally.once("DAT-83", "FORBIDDEN_IDENTIFIER_COLUMN")
    for column in header:
        if holds_identifier(column):
            tally.once("DAT-83", "IDENTIFIER_IN_RELEASE")
    if "firm_key" in header:
        tally.once("DAT-83", "FIRM_KEY")
    if "registration_number" in header and name not in REGISTRATION_TABLES:
        tally.once("DAT-83", "REGISTRATION_COLUMN")
    if "sex" in header and name not in PUBLIC_SPLIT_TABLES:
        tally.once("DAT-141", "SEX_OR_GENDER_COLUMN")
    if "gender" in header or "age" in header:
        tally.once("DAT-141", "SEX_OR_GENDER_COLUMN")
    if (
        "nationality_group" in header
        and name not in PUBLIC_SPLIT_TABLES
        and name not in MOVEMENT_RELEASE_TABLES
    ):
        tally.once("DAT-141", "NATIONALITY_COLUMN")
    _attribute_parts(name, header, tally)
    if name in SIMULATED and header & MOBILITY_DENY_COLUMNS:
        tally.once("DAT-61", "MOVEMENT_IDENTIFIER")
    _keys(name, rows, tally)
    if name == "register_company_list" and rows:
        _company_numbers(rows, dependencies, tally)


def _keys(name: str, rows: tuple[Row, ...], tally: Tally) -> None:
    columns = KEYS.get(name)
    if columns is None:
        return
    seen: set[tuple[str, ...]] = set()
    for row in rows:
        key = tuple(row.get(column, "") for column in columns)
        if any(part == "" for part in key):
            tally.once("DAT-75", "NULL_KEY")
        if key in seen:
            tally.once("DAT-75", "DUPLICATE_KEY")
        seen.add(key)


def _company_numbers(
    rows: tuple[Row, ...], dependencies: ReleaseDependencies, tally: Tally
) -> None:
    if dependencies.register_numbers is None:
        tally.once("DAT-140", "MISSING_REGISTER_FILE")
        return
    for row in rows:
        code = row.get("suppression_reason_code", "")
        count = row.get("employee_count", "")
        if code != "" and count != "":
            tally.once("DAT-140", "COUNT_AND_CODE")
        if row.get("registration_number", "") not in dependencies.register_numbers:
            tally.once("DAT-140", "REGISTRATION_ABSENT")


def _values(
    name: str,
    rows: tuple[Row, ...],
    nationality: NationalityList,
    window: tuple[int, int] | None,
    tally: Tally,
) -> None:
    for row in rows:
        for value in row.values():
            if holds_identifier(value):
                tally.once("DAT-83", "IDENTIFIER_IN_RELEASE")
        if "housing_class" in row and row["housing_class"] not in HOUSING:
            tally.once("DAT-127", "HOUSING_CLASS")
        if "occupation_group" in row and row["occupation_group"] not in OCCUPATION:
            tally.once("DAT-127", "OCCUPATION_GROUP")
        if "period" in row and name in PROTECTED:
            _period(name, row["period"], window, tally)
        if name != "presence_count":
            count_shape(row, tally)
        if name in MOVEMENT_RELEASE_TABLES:
            _split_value(name, row, nationality, tally)
        if row.get("summer") == "true" and row.get("day_type") in EVENT_DAY_TYPES:
            tally.once("DAT-76", "SUMMER_EVENT_DAY")
        for field in ("situation", "situation_key"):
            if field in row and row[field] not in SITUATION_KEYS:
                tally.once("DAT-76", "SITUATION_KEY")
        if (
            row.get("split_value") == INTERNATIONAL_VISITORS
            or row.get("nationality_group") == INTERNATIONAL_VISITORS
        ) and name not in MOVEMENT_RELEASE_TABLES:
            tally.once("DAT-169", "INTERNATIONAL_VISITORS_ON_WORKER")
        if (
            name in MOVEMENT_RELEASE_TABLES
            and row.get("split_kind") == "nationality_group"
        ):
            if nationality.refusal is not None:
                tally.once("DAT-169", nationality.refusal)
            elif row.get("split_value") not in set(nationality.values or ()) | {
                INTERNATIONAL_VISITORS,
                "other",
            }:
                tally.once("DAT-169", "NATIONALITY_NOT_IN_LIST")
        if name == "rules_version":
            _rule_row(row, tally)


def _rule_row(row: Row, tally: Tally) -> None:
    parameter_set = row.get("parameter_set", "")
    code = row.get("rule_code", "")
    if parameter_set not in {"A", "B", "shared"}:
        tally.once("DAT-129", "PARAMETER_SET")
        return
    allowed = SHARED_RULES if parameter_set == "shared" else PARAMETER_SET_RULES
    if code not in allowed:
        tally.once("DAT-129", "RULE_CODE")


def _presence(
    rows: tuple[Row, ...], tally: Tally
) -> dict[tuple[str, str, str, str], str]:
    grouped: dict[tuple[str, str, str, str], list[Row]] = defaultdict(list)
    for row in rows:
        presence_shape(row, tally)
        grouped[
            (
                row.get("unit_id", ""),
                row.get("day_type", ""),
                row.get("hour", ""),
                row.get("summer", ""),
            )
        ].append(row)
        status = row.get("status", "")
        estimate, low, high = (
            row.get("estimate", ""),
            row.get("low", ""),
            row.get("high", ""),
        )
        if status not in {"published", "withheld"}:
            tally.once("DAT-138", "STATUS_VALUE")
        elif status == "withheld":
            if "0" in {estimate, low, high}:
                tally.once("DAT-07", "OMISSION_AS_ZERO")
            if (
                estimate != ""
                or low != ""
                or high != ""
                or row.get("suppression_reason_code") != "BELOW_PANEL_MINIMUM"
            ):
                tally.once("DAT-138", "WITHHELD_PRESENCE")
        elif status == "published":
            if row.get("suppression_reason_code", "") != "":
                tally.once("DAT-138", "PUBLISHED_HAS_CODE")
            if estimate == "" or low == "" or high == "":
                tally.once("DAT-138", "PUBLISHED_PRESENCE")
            elif not (_ordered(low, estimate) and _ordered(estimate, high)):
                tally.once("DAT-138", "PRESENCE_RANGE")
    parents: dict[tuple[str, str, str, str], str] = {}
    for key, members in grouped.items():
        statuses = {row.get("status", "") for row in members}
        segments = {row.get("segment", "") for row in members}
        if segments != {"resident", "worker", "visitor"}:
            tally.once("DAT-138", "SEGMENT_MISSING")
        if len(statuses) > 1:
            tally.once("DAT-138", "MIXED_SEGMENT_STATUS")
        elif statuses == {"published"} and segments == {
            "resident",
            "worker",
            "visitor",
        }:
            parents[key] = "published"
        elif "withheld" in statuses:
            parents[key] = "withheld"
    return parents


def _ordered(left: str, right: str) -> bool:
    """True when both texts are decimals and the first is at most the second."""
    try:
        return Decimal(left) <= Decimal(right)
    except InvalidOperation:
        return False


def _splits(
    rows: tuple[Row, ...],
    tally: Tally,
    area: tuple[str, ...],
    parents: dict[tuple[str, ...], str] | None,
) -> None:
    grouped: dict[tuple[str, ...], set[str]] = defaultdict(set)
    for row in rows:
        key = tuple(
            row.get(name, "")
            for name in (*area, "day_type", "hour", "summer", "split_kind")
        )
        status = row.get("status", "")
        grouped[key].add(status)
        if status not in {"published", "withheld"}:
            tally.once("DAT-169", "STATUS_VALUE")
        elif status == "withheld":
            if row.get("count", "") == "0":
                tally.once("DAT-07", "OMISSION_AS_ZERO")
            if (
                row.get("count", "") != ""
                or row.get("suppression_reason_code") != "BELOW_PANEL_MINIMUM"
            ):
                tally.once("DAT-169", "WITHHELD_SPLIT")
        elif status == "published" and row.get("count", "") == "":
            tally.once("DAT-169", "PUBLISHED_SPLIT_COUNT")
        elif row.get("suppression_reason_code", "") != "":
            tally.once("DAT-169", "PUBLISHED_HAS_CODE")
        if parents is not None:
            parent = tuple(
                row.get(name, "") for name in (*area, "day_type", "hour", "summer")
            )
            parent_status = parents.get(parent)
            withheld_flow = area != ("unit_id",) and status == "withheld"
            if parent_status is None and not withheld_flow:
                tally.once("DAT-169", "PARENT_ABSENT")
            elif (
                parent_status is not None
                and status == "published"
                and parent_status != "published"
            ):
                tally.once("DAT-169", "SPLIT_PARENT_WITHHELD")
        if "share" in row or "panel_devices" in row or "low" in row or "high" in row:
            tally.once("DAT-169", "SPLIT_RELEASE_COLUMN")
    for statuses in grouped.values():
        if len(statuses) > 1:
            tally.once("DAT-169", "MIXED_SPLIT_STATUS")


def _suppression(rows: tuple[Row, ...], tally: Tally) -> None:
    codes = [row.get("code", "") for row in rows]
    if set(codes) != SUPPRESSION_CODES or len(codes) != len(SUPPRESSION_CODES):
        tally.once("DAT-130", "SUPPRESSION_SET")
