"""Read the four feed bundles. Hashes and headers are checked before any row."""

import codecs
import csv
import json
from collections import defaultdict
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from pathlib import Path

from eii_custodian.conformance.constants import CONTRACT_TABLES
from eii_custodian.conformance.identifiers import classify, normalise, placeholder
from eii_custodian.conformance.readers import (
    ReadFailure,
    read_parquet_table,
    sha256_file,
)
from eii_custodian.conformance.schema_check import header_names
from eii_custodian.linkage.domains import load_contract
from eii_custodian.linkage.refusals import LinkageRefusal, raise_closed, raise_named
from eii_custodian.linkage.tokens import keyed_token

FEEDS = (
    "business_register.v1",
    "employment.v1",
    "wages.v1",
    "residence.v1",
)
_NAMESPACE = {
    "P": "person",
    "E": "establishment",
    "L": "legal_entity",
    "G": "group",
    "F": "file",
}
Row = dict[str, str]


@dataclass(frozen=True)
class Loaded:
    """Tables linkage keeps, plus the identifiers the output guard must reject.

    Identifier fields on the tables are keyed tokens. ``tie`` maps a token to
    the ordinal of its normalised identifier among its kind, and to that kind.
    ``fallback_group`` maps a legal-entity token to the group-namespace token
    of the same identifier. ``shared_entities`` holds the month and token of
    every legal entity that the register names with more than one establishment,
    counted before any row is rejected. The two guard sets are the only raw forms.
    """

    legal_entity: tuple[Row, ...]
    establishment: tuple[Row, ...]
    employment_spell: tuple[Row, ...]
    salary_file: tuple[Row, ...]
    salary_record: tuple[Row, ...]
    residence: tuple[Row, ...]
    seen_identifiers: frozenset[str]
    registration_numbers: frozenset[str]
    rejected_identifiers: int
    tie: Mapping[str, tuple[int, str]] = field(default_factory=dict)
    fallback_group: Mapping[str, str] = field(default_factory=dict)
    shared_entities: frozenset[tuple[str, str]] = frozenset()


@dataclass
class _Intake:
    seen: set[str]
    registrations: set[str]
    rejected: int

    def keep_synthetic(
        self, row: Row, field_name: str, kind: str, *, blank_ok: bool
    ) -> bool:
        """Canonicalise one identifier. A blank group is null, not a rejection."""
        raw = row.get(field_name, "")
        if raw == "" and blank_ok:
            row[field_name] = ""
            return True
        if raw:
            self.seen.add(raw)
        if classify(kind, raw) is not None:
            self.rejected += 1
            return False
        canonical = normalise(raw)
        self.seen.add(canonical)
        row[field_name] = canonical
        return True

    def keep_employer(self, row: Row) -> bool:
        """Accept an establishment identifier or a legal-entity identifier."""
        raw = row.get("employer_establishment_id", "")
        if raw:
            self.seen.add(raw)
        if classify("E", raw) is None or classify("L", raw) is None:
            canonical = normalise(raw)
            self.seen.add(canonical)
            row["employer_establishment_id"] = canonical
            return True
        self.rejected += 1
        return False

    def keep_registration(self, row: Row) -> bool:
        """Normalise a registration number, reject a placeholder, and keep it."""
        raw = row.get("registration_number", "")
        if raw:
            self.registrations.add(raw)
        canonical = normalise(raw)
        if placeholder(canonical):
            self.rejected += 1
            return False
        self.registrations.add(canonical)
        row["registration_number"] = canonical
        return True


def _inside(bundle: Path, relative: str) -> Path:
    raw = Path(relative)
    if raw.is_absolute() or ".." in raw.parts:
        raise LinkageRefusal("PATH_OUTSIDE_BUNDLE")
    located: tuple[Path, Path] | None = None
    try:
        base = bundle.resolve()
        located = (base, (base / raw).resolve())
    except OSError:
        located = None
    if located is None:
        raise_closed("IO_FAILURE")
    base, candidate = located
    if not candidate.is_relative_to(base):
        raise LinkageRefusal("PATH_OUTSIDE_BUNDLE")
    return candidate


def _read_text(path: Path, decode_reason: str) -> str:
    reason = ""
    try:
        text = path.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        reason = decode_reason
    except OSError:
        reason = "IO_FAILURE"
    else:
        return text
    raise_named(reason)


def _manifest(bundle: Path, contract: str) -> dict[str, object]:
    path = _inside(bundle, "feed_manifest.json")
    if not path.is_file():
        raise LinkageRefusal("MISSING_MANIFEST")
    text = _read_text(path, "MISSING_MANIFEST")
    reason = ""
    loaded: object = None
    try:
        loaded = json.loads(text)
    except json.JSONDecodeError:
        reason = "MISSING_MANIFEST"
    if reason:
        raise_named(reason)
    if not isinstance(loaded, dict) or not isinstance(loaded.get("contract"), str):
        raise LinkageRefusal("MISSING_MANIFEST")
    named = loaded["contract"]
    if named not in FEEDS:
        raise LinkageRefusal("CONTRACT_REFUSED")
    if named != contract:
        raise LinkageRefusal("CONTRACT_MISMATCH")
    return loaded


def _listed(manifest: dict[str, object]) -> dict[str, tuple[str, str]]:
    tables = manifest.get("tables")
    if not isinstance(tables, list):
        raise LinkageRefusal("MISSING_TABLE")
    found: dict[str, tuple[str, str]] = {}
    for item in tables:
        if not isinstance(item, dict):
            raise LinkageRefusal("MISSING_TABLE")
        name = item.get("name")
        file_name = item.get("file")
        digest = item.get("sha256")
        if (
            isinstance(name, str)
            and isinstance(file_name, str)
            and isinstance(digest, str)
        ):
            found[name] = (file_name, digest)
    return found


def _parquet(path: Path) -> tuple[tuple[str, ...], tuple[Row, ...]]:
    """Read one Parquet table as the feed check reads it: text, and a blank null."""
    try:
        header, rows, _types = read_parquet_table(path)
    except ReadFailure:
        pass
    else:
        return header, rows
    raise_closed("ROW_SHAPE")


def _utf8(path: Path) -> None:
    """Judge all bytes before a CSV header, without keeping the file in memory."""
    reason = ""
    try:
        decoder = codecs.getincrementaldecoder("utf-8")()
        with path.open("rb") as handle:
            while block := handle.read(64 * 1024):
                decoder.decode(block)
            decoder.decode(b"", final=True)
    except UnicodeDecodeError:
        reason = "ROW_SHAPE"
    except OSError:
        reason = "IO_FAILURE"
    if reason:
        raise_named(reason)


def _header(path: Path) -> tuple[str, ...]:
    if path.suffix == ".parquet":
        return _parquet(path)[0]
    _utf8(path)
    first = ""
    reason = ""
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            first = handle.readline()
    except UnicodeDecodeError:
        reason = "ROW_SHAPE"
    except OSError:
        reason = "IO_FAILURE"
    if reason:
        raise_named(reason)
    parsed: list[str] = []
    try:
        parsed = next(csv.reader([first]))
    except csv.Error:
        reason = "ROW_SHAPE"
    except StopIteration:
        parsed = []
    if reason:
        raise_named(reason)
    return tuple(parsed)


def _read_csv(path: Path) -> tuple[str, tuple[Row, ...]]:
    with path.open(encoding="utf-8", newline="") as handle:
        reader = csv.reader(handle)
        try:
            header = next(reader)
        except StopIteration:
            return "ROW_SHAPE", ()
        records: list[Row] = []
        width = len(header)
        for cells in reader:
            if len(cells) != width:
                return "ROW_SHAPE", ()
            records.append(
                {key: value for key, value in zip(header, cells, strict=True) if key}
            )
        return "", tuple(records)


def _rows(path: Path) -> tuple[Row, ...]:
    if path.suffix == ".parquet":
        return _parquet(path)[1]
    held: tuple[Row, ...] | None = None
    reason = ""
    try:
        reason, held = _read_csv(path)
    except UnicodeDecodeError:
        reason = "ROW_SHAPE"
    except csv.Error:
        reason = "ROW_SHAPE"
    except OSError:
        reason = "IO_FAILURE"
    if reason or held is None:
        raise_named(reason or "ROW_SHAPE")
    return held


def _digest(path: Path) -> str:
    """SHA-256 of the file in blocks. The whole file is never held as one buffer."""
    reason = ""
    try:
        return sha256_file(path)
    except OSError:
        reason = "IO_FAILURE"
    raise_named(reason)


def iter_rows(path: Path) -> Iterator[Row]:
    """Yield one data row at a time. Parquet is read whole: its reader has no batch form that keeps whole-second instants."""
    if path.suffix == ".parquet":
        yield from _rows(path)
        return
    held_reason = ""
    try:
        with path.open(encoding="utf-8", newline="") as handle:
            reader = csv.reader(handle)
            try:
                header = next(reader)
            except StopIteration:
                held_reason = "ROW_SHAPE"
                header = []
            if not held_reason:
                width = len(header)
                for cells in reader:
                    if len(cells) != width:
                        held_reason = "ROW_SHAPE"
                        break
                    yield {
                        key: value
                        for key, value in zip(header, cells, strict=True)
                        if key
                    }
    except UnicodeDecodeError:
        held_reason = "ROW_SHAPE"
    except csv.Error:
        held_reason = "ROW_SHAPE"
    except OSError:
        held_reason = "IO_FAILURE"
    if held_reason:
        raise_named(held_reason)


def _checked(
    bundle: Path, contract: str, name: str, listed: Mapping[str, tuple[str, str]]
) -> Path:
    """Verify one table's path, hash and header. Do not read a data row."""
    item = listed.get(name)
    if item is None:
        raise LinkageRefusal("MISSING_TABLE")
    path = _inside(bundle, item[0])
    if not path.is_file():
        raise LinkageRefusal("MISSING_TABLE")
    if _digest(path) != item[1]:
        raise LinkageRefusal("HASH_MISMATCH")
    header = _header(path)
    schema = load_contract(contract, name)
    allowed = set(header_names(schema))
    if any(column not in allowed for column in header):
        raise LinkageRefusal("HEADER_OUTSIDE_SCHEMA")
    required = schema.get("required", ())
    if header and isinstance(required, list):
        missing = [
            column
            for column in required
            if isinstance(column, str) and column not in header
        ]
        if missing:
            raise_closed("SCHEMA_REJECTED")
    return path


def _accept(intake: _Intake, table: str, rows: tuple[Row, ...]) -> tuple[Row, ...]:
    kept: list[Row] = []
    for source in rows:
        row = dict(source)
        if not _fields(intake, table, row):
            continue
        kept.append(row)
    return tuple(kept)


def _fields(intake: _Intake, table: str, row: Row) -> bool:
    if table == "legal_entity":
        return intake.keep_synthetic(row, "legal_entity_id", "L", blank_ok=False) and (
            intake.keep_synthetic(row, "group_id", "G", blank_ok=True)
        )
    if table == "establishment":
        return (
            intake.keep_synthetic(row, "establishment_id", "E", blank_ok=False)
            and intake.keep_synthetic(row, "legal_entity_id", "L", blank_ok=False)
            and intake.keep_registration(row)
        )
    if table == "employment_spell":
        return intake.keep_synthetic(row, "person_id", "P", blank_ok=False) and (
            intake.keep_synthetic(row, "establishment_id", "E", blank_ok=False)
        )
    if table == "salary_file":
        return intake.keep_synthetic(row, "file_id", "F", blank_ok=False) and (
            intake.keep_employer(row)
        )
    if table == "salary_record":
        return intake.keep_synthetic(row, "file_id", "F", blank_ok=False) and (
            intake.keep_synthetic(row, "person_id", "P", blank_ok=False)
        )
    if table == "residence":
        return intake.keep_synthetic(row, "person_id", "P", blank_ok=False)
    return True


def _slots(table: str, row: Row) -> tuple[tuple[str, str], ...]:
    """Identifier fields of one kept row, each with its kind."""
    if table == "legal_entity":
        slots = [("legal_entity_id", "L")]
        if row.get("group_id"):
            slots.append(("group_id", "G"))
        return tuple(slots)
    if table == "establishment":
        return (("establishment_id", "E"), ("legal_entity_id", "L"))
    if table == "employment_spell":
        return (("person_id", "P"), ("establishment_id", "E"))
    if table == "salary_file":
        slots = [("file_id", "F")]
        employer = row.get("employer_establishment_id", "")
        if employer:
            kind = "E" if classify("E", employer) is None else "L"
            slots.append(("employer_establishment_id", kind))
        return tuple(slots)
    if table == "salary_record":
        return (("file_id", "F"), ("person_id", "P"))
    if table == "residence":
        return (("person_id", "P"),)
    return ()


def _tokenize(
    kept: dict[str, tuple[Row, ...]],
    link_key: bytes,
    extra: Mapping[str, set[str]] | None = None,
) -> tuple[dict[str, tuple[int, str]], dict[str, str]]:
    """Replace every kept identifier with its token. Ordinals follow kind order."""
    by_kind: dict[str, set[str]] = defaultdict(set)
    for table, rows in kept.items():
        for row in rows:
            for field_name, kind in _slots(table, row):
                value = row.get(field_name, "")
                if value:
                    by_kind[kind].add(value)
    if extra is not None:
        for kind, values in extra.items():
            by_kind[kind].update(values)
    ordinal_of = {
        kind: {value: index for index, value in enumerate(sorted(values))}
        for kind, values in by_kind.items()
    }
    tie: dict[str, tuple[int, str]] = {}
    fallback: dict[str, str] = {}
    for table, rows in kept.items():
        replaced: list[Row] = []
        for source in rows:
            row = dict(source)
            for field_name, kind in _slots(table, row):
                canonical = row.get(field_name, "")
                if not canonical:
                    continue
                token = keyed_token(link_key, _NAMESPACE[kind], canonical)
                row[field_name] = token
                tie[token] = (ordinal_of[kind][canonical], kind)
                if kind == "L":
                    group_token = keyed_token(link_key, "group", canonical)
                    fallback[token] = group_token
                    tie[group_token] = (ordinal_of[kind][canonical], kind)
            row.pop("registration_number", None)
            replaced.append(row)
        kept[table] = tuple(replaced)
    return tie, fallback


def _registration_months(rows: tuple[Row, ...]) -> None:
    """One accepted establishment and canonical number per snapshot month."""
    establishments: set[tuple[str, str]] = set()
    registrations: set[tuple[str, str]] = set()
    for row in rows:
        month = row["as_of_date"][:7]
        establishment = (month, row["establishment_id"])
        registration = (month, row["registration_number"])
        if establishment in establishments:
            raise LinkageRefusal("DUPLICATE_ESTABLISHMENT_MONTH")
        establishments.add(establishment)
        if registration in registrations:
            raise LinkageRefusal("REGISTRATION_REPEATED")
        registrations.add(registration)


def _shared_entities(
    rows: tuple[Row, ...], link_key: bytes
) -> frozenset[tuple[str, str]]:
    """Months and legal entities with more than one establishment as supplied.

    A row that intake rejects later still counts here: without it, a legal
    entity of two establishments would look like one of one (DAT-01).
    """
    members: dict[tuple[str, str], set[str]] = defaultdict(set)
    for row in rows:
        entity = row.get("legal_entity_id", "")
        if classify("L", entity) is None:
            month = row["as_of_date"][:7]
            members[(month, normalise(entity))].add(
                normalise(row.get("establishment_id", ""))
            )
    return frozenset(
        (month, keyed_token(link_key, _NAMESPACE["L"], entity))
        for (month, entity), sites in members.items()
        if len(sites) > 1
    )


def verify_bundles(bundles: Mapping[str, Path]) -> list[tuple[str, Path, str]]:
    """Check the whole bundle set once; keep each table's admitted hash."""
    for contract in FEEDS:
        if contract not in bundles:
            raise LinkageRefusal("MISSING_BUNDLE")
    checked: list[tuple[str, Path, str]] = []
    for contract in FEEDS:
        manifest = _manifest(bundles[contract], contract)
        listed = _listed(manifest)
        for name in CONTRACT_TABLES[contract]:
            path = _checked(bundles[contract], contract, name, listed)
            checked.append((name, path, listed[name][1]))
    return checked


def load_bundles(bundles: Mapping[str, Path], link_key: bytes) -> Loaded:
    """Verify every bundle, then read rows. A bad manifest, hash or header stops.

    Each identifier is normalised, validated and tokenised once, here.
    """
    checked = verify_bundles(bundles)
    intake = _Intake(set(), set(), 0)
    kept: dict[str, tuple[Row, ...]] = {}
    shared: frozenset[tuple[str, str]] = frozenset()
    for name, path, _digest in checked:
        rows = _rows(path)
        if name == "establishment_activity":
            continue
        if name == "establishment":
            shared = _shared_entities(rows, link_key)
        kept[name] = _accept(intake, name, rows)
    _registration_months(kept["establishment"])
    tie, fallback = _tokenize(kept, link_key)
    return Loaded(
        legal_entity=kept["legal_entity"],
        establishment=kept["establishment"],
        employment_spell=kept["employment_spell"],
        salary_file=kept["salary_file"],
        salary_record=kept["salary_record"],
        residence=kept["residence"],
        seen_identifiers=frozenset(item for item in intake.seen if item),
        registration_numbers=frozenset(item for item in intake.registrations if item),
        rejected_identifiers=intake.rejected,
        tie=tie,
        fallback_group=fallback,
        shared_entities=shared,
    )
