"""December employment stock, without spell or lifecycle generation."""

import csv
import hashlib
import io
import json
import re
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, replace
from decimal import Decimal
from fractions import Fraction
from itertools import accumulate, pairwise
from pathlib import Path
from types import MappingProxyType
from typing import Any, NamedTuple

from eii_custodian.conformance.identifiers import classify
from eii_custodian.conformance.locate import repository_root
from eii_custodian.conformance.models import GenderDeclaration
from eii_custodian.conformance.schema_check import (
    document_errors,
    gender_structure_reason,
)
from eii_custodian.worldgen.calibration.further import GenderState
from eii_custodian.worldgen.calibration.table import COMPANIES_FILE, WORKFORCE_FILE
from eii_custodian.worldgen.calibration.values import (
    CalibrationTable,
    WorkerGroups,
    check_worker_groups,
    rounded_median,
)
from eii_custodian.worldgen.employment.allocation import (
    controlled_round,
)
from eii_custodian.worldgen.employment.constants import PART_A_VERSION, STOCK_PERIOD
from eii_custodian.worldgen.employment.gender import (
    draw_gender,
    prepare_gender,
    validate_declaration,
)
from eii_custodian.worldgen.employment.identifiers import IdentifierSequence
from eii_custodian.worldgen.employment.inputs import Parameters, WorldRefusal
from eii_custodian.worldgen.employment.streams import RNG_STREAMS, stream
from eii_custodian.worldgen.input_record import (
    UnsignedInputRecord,
    calibration_digest,
    present_roles,
    to_bytes,
)
from eii_custodian.worldgen.register.reader import RegisterCompany, RegisterInputs


def select_employers(
    registers: RegisterInputs, dormant_share: Decimal, seed: str
) -> tuple[tuple[RegisterCompany, ...], dict[str, int]]:
    if not dormant_share.is_finite() or not 0 <= dormant_share <= 1:
        raise WorldRefusal("dormant_share")
    rate = Fraction(dormant_share)
    rng = stream(seed, "dormancy")
    active = []
    counts = dict(registers.counts)
    counts["drawn_dormant"] = 0
    counts["financial_centre_without_jobs"] = 0
    for row in sorted(registers.rows, key=lambda r: (r.source, r.key)):
        if row.source == "fc_register":
            counts["financial_centre_without_jobs"] += 1
        if not row.eligible:
            continue
        dormant = rng.randrange(rate.denominator) < rate.numerator
        if dormant and row.source == "biz_register":
            counts["drawn_dormant"] += 1
        if not dormant and row.source == "biz_register":
            active.append(row)
    return tuple(active), counts


DECEMBER_SPELL_COLUMNS = (
    "person_id",
    "registration_number",
    "establishment_id",
    "occupation_group",
    "employer_sector",
    "worksite_basis",
    "gender",
    "nationality_group",
)
ABSENT_GENDER_STATE = GenderState("not_drawn", None)

TARGET_COLUMNS = (
    "person_id",
    "occupation_group",
    "activity",
    "size_band",
    "salary_target_qar",
)
TABLES = {
    "december_stock.csv": DECEMBER_SPELL_COLUMNS,
    "december_salary_targets.csv": TARGET_COLUMNS,
}


@dataclass(frozen=True, repr=False)
class StockResult:
    stock: tuple[Mapping[str, str], ...]
    targets: tuple[Mapping[str, str], ...]
    sidecar: Mapping[str, Any]

    def __repr__(self) -> str:
        return "StockResult()"

    def __str__(self) -> str:
        return "StockResult()"


def _canonical(value: Any) -> bytes:
    return json.dumps(
        value, sort_keys=True, ensure_ascii=True, separators=(",", ":")
    ).encode()


def _bands(path: Path) -> tuple[tuple[str, int, int | None, str], ...]:
    try:
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            if reader.fieldnames != ["size_class", "min_jobs", "max_jobs", "size_band"]:
                raise WorldRefusal("size_mapping_header")
            result = []
            for row in reader:
                low = int(row["min_jobs"])
                high = int(row["max_jobs"]) if row["max_jobs"] else None
                if (
                    low < 0
                    or (high is not None and high < low)
                    or row["size_band"]
                    not in ("no_payroll", "s01_09", "s10_49", "s50_plus")
                    or not row["size_class"]
                ):
                    raise WorldRefusal("size_mapping")
                if row["size_band"] == "no_payroll" and (low != 0 or high != 0):
                    raise WorldRefusal("size_class_straddle")
                if row["size_band"] != "no_payroll" and low == 0:
                    raise WorldRefusal("size_class_straddle")
                result.append((row["size_class"], low, high, row["size_band"]))
        if not result:
            raise WorldRefusal("missing_size_mapping")
        result.sort(key=lambda item: item[1])
        for left, right in pairwise(result):
            _, _, left_high, _ = left
            _, right_low, _, _ = right
            if left_high is None or left_high >= right_low:
                raise WorldRefusal("size_class_straddle")
        if len({r[0] for r in result}) != len(result):
            raise WorldRefusal("size_mapping")
        return tuple(result)
    except WorldRefusal:
        raise
    except (OSError, ValueError, TypeError, KeyError):
        raise WorldRefusal("missing_size_mapping") from None


def _band(count: int, bands: tuple[tuple[str, int, int | None, str], ...]) -> str:
    found = [
        b
        for _, low, high, b in bands
        if low <= count and (high is None or count <= high)
    ]
    if len(found) != 1:
        raise WorldRefusal("uncovered_size_class")
    return found[0]


class BandPlan(NamedTuple):
    band: str
    demand: int
    low: int
    upper: int | None
    minimum: int
    maximum: int


def _allocate(
    table: CalibrationTable,
    employers: tuple[RegisterCompany, ...],
    bands: tuple[tuple[str, int, int | None, str], ...],
    seed: str,
    *,
    steps: dict[str, int] | None = None,
) -> tuple[tuple[dict[int, int], ...], tuple[int, ...]]:
    cells = tuple(
        sorted(
            table.workforce,
            key=lambda c: (
                c.occupation_group,
                c.activity,
                c.size_band,
                c.salary_level_qar,
            ),
        )
    )
    if any(c.activity == "*" for c in cells):
        raise WorldRefusal("missing_pooled_calibration")
    section_employers: dict[str, list[int]] = {}
    for j, employer in enumerate(employers):
        if employer.section is not None:
            section_employers.setdefault(employer.section, []).append(j)
    grouped: dict[tuple[str, str], list[int]] = {}
    for i, cell in enumerate(cells):
        grouped.setdefault((cell.activity, cell.size_band), []).append(i)
    missing = sorted(
        {c.activity for c in cells if c.employees > 0} - section_employers.keys()
    )
    if missing:
        raise WorldRefusal("no_company_for_activity")
    # Reviewed classes of one band must form one contiguous interval.
    bounds: dict[str, tuple[int, int | None]] = {}
    for _, low, high, band in bands:
        if band in bounds:
            previous_low, previous_high = bounds[band]
            if previous_high is None or low != previous_high + 1:
                raise WorldRefusal("uncovered_size_class")
            bounds[band] = previous_low, high
        else:
            bounds[band] = low, high
    plans: dict[str, list[BandPlan]] = {}
    # Prove every section feasible before the first random draw or cell placement.
    for section, indices in section_employers.items():
        plans[section] = []
        for (activity, band), rows in sorted(grouped.items()):
            if activity != section:
                continue
            demand = sum(cells[i].employees for i in rows)
            if band not in bounds:
                raise WorldRefusal("uncovered_size_class")
            low, upper = bounds[band]
            if low <= 0:
                raise WorldRefusal("infeasible_capacities")
            if demand == 0:
                minimum = maximum = 0
            else:
                minimum = 1 if upper is None else (demand + upper - 1) // upper
                maximum = demand // low
            plans[section].append(BandPlan(band, demand, low, upper, minimum, maximum))
        needed = sum(p.minimum for p in plans[section])
        if needed > len(indices) or any(p.minimum > p.maximum for p in plans[section]):
            raise WorldRefusal("infeasible_capacities")
    rng = None
    capacities = [0] * len(employers)
    placements: dict[tuple[str, str], list[int]] = {
        key: []
        for key, row_indices in grouped.items()
        if sum(cells[i].employees for i in row_indices) == 0
    }
    draws = 0
    for section, plan in sorted(plans.items()):
        if not any(p.demand for p in plan):
            continue
        if rng is None:
            rng = stream(seed, "allocation")
        indices = section_employers[section].copy()
        rng.shuffle(indices)
        draws += len(indices)
        later = sum(p.minimum for p in plan)
        offset = 0
        for band, demand, _low, _upper, minimum, maximum in plan:
            later -= minimum
            if demand == 0:
                continue
            count = rng.randint(minimum, min(maximum, len(indices) - offset - later))
            draws += 1
            selected = indices[offset : offset + count]
            offset += count
            placements[section, band] = selected
            quotient, remainder = divmod(demand, count)
            for position, j in enumerate(selected):
                capacities[j] = quotient + int(position < remainder)
    matrix: list[dict[int, int]] = [{} for _ in cells]
    rakes = 0
    for key, row_indices in grouped.items():
        columns = placements[key]
        demands = tuple(cells[i].employees for i in row_indices)
        caps = tuple(capacities[j] for j in columns)
        total = sum(demands)
        if total == 0:
            continue
        fractional = tuple(
            tuple(Fraction(n * capacity, total) for capacity in caps) for n in demands
        )
        rakes += len(demands) * len(caps)
        rounded = controlled_round(fractional, demands, caps, steps=steps)
        for i, row in zip(row_indices, rounded, strict=True):
            for j, value in zip(columns, row, strict=True):
                if value:
                    matrix[i][j] = value
    if steps is not None:
        steps["draw"] = draws
        steps["rake"] = rakes
        steps.setdefault("round", 0)
    return tuple(matrix), tuple(capacities)


def validate_stock(
    rows: tuple[Mapping[str, str], ...],
    register_keys: Mapping[str, str],
    *,
    gender_status: str = "not_drawn",
    gender_declaration: GenderDeclaration | None = None,
) -> None:
    reason = gender_structure_reason(json.loads(schema_path().read_bytes()))
    if reason is not None:
        raise WorldRefusal(reason)
    if gender_status not in ("drawn", "not_drawn"):
        raise WorldRefusal("GENDER_COVERAGE_MISMATCH")
    declaration = (
        validate_declaration(gender_declaration) if gender_status == "drawn" else None
    )
    seen = set()
    known_registrations = set(register_keys.values())
    for row in rows:
        if set(row) != set(DECEMBER_SPELL_COLUMNS):
            raise WorldRefusal("stock_schema")
        if (row["gender"] == "") != (gender_status == "not_drawn"):
            raise WorldRefusal("GENDER_COVERAGE_MISMATCH")
        if declaration is not None and row["gender"] not in declaration.codes:
            raise WorldRefusal("GENDER_CODE_UNCONFIRMED")
        if row["employer_sector"] != "private":
            raise WorldRefusal("non_private_sector")
        if row["worksite_basis"] != "unknown":
            raise WorldRefusal("worksite_basis")
        if (
            classify("P", row["person_id"]) is not None
            or classify("E", row["establishment_id"]) is not None
        ):
            raise WorldRefusal("identifier_form")
        if row["person_id"] in seen:
            raise WorldRefusal("duplicate_person")
        seen.add(row["person_id"])
        if row["establishment_id"] not in register_keys:
            raise WorldRefusal("ineligible_employer")
        if not row["registration_number"] or not row["nationality_group"]:
            raise WorldRefusal("stock_value")
        if row["registration_number"] not in known_registrations:
            raise WorldRefusal("registration_unknown")
        if row["registration_number"] != register_keys[row["establishment_id"]]:
            raise WorldRefusal("registration_other_company")


def _select_nationality_group(
    groups: tuple[str, ...], integer_weights: tuple[int, ...], draw: int
) -> str:
    return next(
        candidate
        for candidate, cumulative in zip(
            groups, accumulate(integer_weights), strict=True
        )
        if draw < cumulative
    )


def whole_number_weights(weights: tuple[Fraction, ...]) -> tuple[int, ...]:
    denominator = 1
    for weight in weights:
        denominator = denominator * weight.denominator
    return tuple(int(weight * denominator) for weight in weights)


def check_table_digests(
    table: CalibrationTable, input_record: UnsignedInputRecord
) -> None:
    """Refuse a table whose raw digests are not those of the unsigned input record.

    Whoever holds the table can make this comparison; no digest is written here.
    """
    handed = {
        "companies": table.sha256.get(COMPANIES_FILE),
        "workforce": table.sha256.get(WORKFORCE_FILE),
        "declaration": table.declared_format.sha256,
    }
    for role, digest in handed.items():
        if digest != calibration_digest(input_record, role):
            raise WorldRefusal("digest")


DECEMBER_ROLES = ("companies", "workforce", "declaration")


def _texts(value: object) -> Iterator[str]:
    """Give every text of a copied value: the names and the members alike."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, Mapping):
        for name, member in value.items():
            yield from _texts(name)
            yield from _texts(member)
    elif isinstance(value, (list, tuple)):
        for member in value:
            yield from _texts(member)


def _private_sums(input_record: UnsignedInputRecord) -> set[str]:
    """Give the raw digest of every member of the private set that the record holds."""
    return {
        calibration_digest(input_record, role) for role in present_roles(input_record)
    }


def check_copied_sums(input_record: UnsignedInputRecord, *copied: object) -> None:
    """Refuse a raw digest of the private set in what the writer copies.

    Decision 0241 item 8: the record is the one home of such a digest, so none
    goes into `december.json` under any name, in small or in capital letters. A
    text is compared as `_canonical` writes it, so an escape that completes a
    digest refuses too. A digest over several parts is another value and
    passes. The refusal shows no value, no role and no place.
    """
    private = _private_sums(input_record)
    for text in _texts(copied):
        written = _canonical(text).decode().lower()
        if any(digest in written for digest in private):
            raise WorldRefusal("private_sum")


def _row_values(
    registers: RegisterInputs,
    table: CalibrationTable,
    worker_groups: WorkerGroups,
    strata: Mapping[tuple[str, str], tuple[tuple[str, int], ...]],
) -> Iterator[object]:
    """Give every handed value that can become a member of a row file."""
    yield worker_groups.keys
    yield [r.key for r in registers.rows if r.eligible and r.source == "biz_register"]
    yield [code for weights in strata.values() for code, _ in weights]
    yield [
        (c.occupation_group, c.activity, c.size_band, str(c.salary_level_qar))
        for c in table.workforce
    ]


def _read_back(data: bytes) -> object:
    """Read a JSON file back with every pair of its objects, the doubled names too."""
    try:
        return json.loads(data, object_pairs_hook=list)
    except ValueError:
        pass
    raise WorldRefusal("private_sum")


def check_written_sums(
    input_record: UnsignedInputRecord, payloads: Mapping[str, bytes]
) -> None:
    """Refuse a raw digest of the private set in the finished bytes of any file.

    The guard at the one door of the December folder (decision 0241 item 8),
    whatever a caller handed in: it looks at the very bytes that `_write_seam`
    writes, in small letters, and at every name and text read back from a JSON
    file, so with its escapes undone. A JSON file that cannot be read back
    refuses too. The refusal shows no value, no role and no place.
    """
    private = _private_sums(input_record)
    for name, data in payloads.items():
        small = data.lower()
        read = _texts(_read_back(data)) if name.endswith(".json") else iter(())
        if any(digest.encode() in small for digest in private) or any(
            digest in text.lower() for text in read for digest in private
        ):
            raise WorldRefusal("private_sum")


def build_december_stock(
    registers: RegisterInputs,
    table: CalibrationTable,
    parameters: Parameters,
    size_mapping: Path,
    worker_groups: WorkerGroups,
    public_lineage: Mapping[str, Mapping[str, str]],
    *,
    seed: str,
    destination: Path,
    input_record: UnsignedInputRecord,
    licence_cache: Path | None = None,
    licence_hash: str | None = None,
    licence_activity_map: Mapping[str, str] | None = None,
    gender: GenderState = ABSENT_GENDER_STATE,
    gender_declaration: GenderDeclaration | None = None,
) -> StockResult:
    """Build only after explicit inputs pass; write canonical vault-internal tables."""
    check_table_digests(table, input_record)
    prepared_gender = prepare_gender(gender, gender_declaration)
    if gender.table is not None and gender.table.sha256 != calibration_digest(
        input_record, "gender_mix"
    ):
        raise WorldRefusal("digest")
    if "gender" in public_lineage or "gender_mix" in public_lineage:
        raise WorldRefusal("PUBLIC_SEX_JOIN_FORBIDDEN")
    if len({(r.source, r.key) for r in registers.rows}) != len(registers.rows):
        raise WorldRefusal("duplicate_row_key")
    check_worker_groups(worker_groups)
    for key in ("frame", "activity_map", "size_map"):
        source = public_lineage.get(key, {})
        if (
            not {"publisher", "dataset", "licence", "retrieved_at", "sha256"}
            <= source.keys()
            or any(not value for value in source.values())
            or not re.fullmatch("[a-f0-9]{64}", source["sha256"])
        ):
            raise WorldRefusal("incomplete_source_chain")
    if registers.frame_hash != public_lineage["frame"]["sha256"]:
        raise WorldRefusal("frame_hash")
    bands = _bands(size_mapping)
    for key, computed in (
        ("activity_map", registers.hashes["activity_map"]),
        ("size_map", hashlib.sha256(size_mapping.read_bytes()).hexdigest()),
    ):
        if public_lineage[key]["sha256"] != computed:
            raise WorldRefusal("source_hash")
    groups, weights = worker_groups.keys, worker_groups.weights
    licence_map_hash = None
    if licence_activity_map is not None:
        canonical_map = _canonical(dict(licence_activity_map))
        licence_map_hash = hashlib.sha256(canonical_map).hexdigest()
    expanded, pooled_sources = _expand_pooled(
        table, parameters, licence_cache, licence_hash, licence_activity_map
    )
    if "lic_active" in pooled_sources.values():
        source = public_lineage.get("lic_active", {})
        if (
            not {"publisher", "dataset", "licence", "retrieved_at", "sha256"}
            <= source.keys()
            or any(not value for value in source.values())
            or source.get("sha256") != licence_hash
        ):
            raise WorldRefusal("incomplete_source_chain")
    if prepared_gender.status == "drawn":
        for cell in expanded.workforce:
            if (
                cell.employees
                and (cell.occupation_group, cell.activity) not in prepared_gender.strata
            ):
                raise WorldRefusal("GENDER_STRATUM_MISSING")
    # The last check of the handed values, and before the first draw.
    check_copied_sums(
        input_record,
        worker_groups.sha256,
        parameters.sha256,
        registers.hashes,
        registers.counts,
        public_lineage,
        *_row_values(registers, table, worker_groups, prepared_gender.strata),
    )
    employers, counts = select_employers(registers, parameters.dormant_share, seed)
    counts["unmapped_companies"] = sum(r.section is None for r in employers)
    allocations, _capacities = _allocate(expanded, employers, bands, seed)
    counts["with_jobs"] = sum(n > 0 for n in _capacities)
    counts["not_dormant_without_jobs"] = len(employers) - counts["with_jobs"]
    sequences = {kind: IdentifierSequence(seed, kind) for kind in ("E", "L", "P")}
    ids: dict[str, str] = {}
    legal_ids: dict[str, str] = {}
    for row in sorted(registers.rows, key=lambda r: (r.source, r.key)):
        ids[row.source + ":" + row.key] = sequences["E"].next()
        if row.legal_key not in legal_ids:
            legal_ids[row.legal_key] = sequences["L"].next()
    register_keys = {ids[r.source + ":" + r.key]: r.key for r in employers}
    cells = sorted(
        expanded.workforce,
        key=lambda c: (c.occupation_group, c.activity, c.size_band, c.salary_level_qar),
    )
    integer_weights = whole_number_weights(weights)
    rng = stream(seed, "nationality")
    gender_rng = stream(seed, "gender")
    jobs = []
    targets = []
    originals = {cell.row: cell for cell in table.workforce}
    for cell, allocated in zip(cells, allocations, strict=True):
        original = originals[cell.row]
        for employer_index, number in sorted(allocated.items()):
            employer = employers[employer_index]
            for _ in range(number):
                draw = rng.randrange(sum(integer_weights))
                group = _select_nationality_group(groups, integer_weights, draw)
                person = sequences["P"].next()
                jobs.append(
                    dict(
                        person_id=person,
                        registration_number=employer.key,
                        establishment_id=ids[employer.source + ":" + employer.key],
                        occupation_group=cell.occupation_group,
                        employer_sector="private",
                        worksite_basis="unknown",
                        gender=draw_gender(
                            prepared_gender,
                            cell.occupation_group,
                            cell.activity,
                            gender_rng,
                        ),
                        nationality_group=group,
                    )
                )
                targets.append(
                    dict(
                        person_id=person,
                        occupation_group=cell.occupation_group,
                        activity=original.activity,
                        size_band=original.size_band,
                        salary_target_qar=str(cell.salary_level_qar),
                    )
                )
    stock = tuple(
        sorted(jobs, key=lambda row: tuple(row[key] for key in DECEMBER_SPELL_COLUMNS))
    )
    salary = tuple(
        sorted(targets, key=lambda row: tuple(row[key] for key in TARGET_COLUMNS))
    )
    validate_stock(
        stock,
        register_keys,
        gender_status=prepared_gender.status,
        gender_declaration=gender_declaration,
    )
    measured = Counter(
        (
            row["occupation_group"],
            row["activity"],
            row["size_band"],
            row["salary_target_qar"],
        )
        for row in salary
    )
    expected = {
        (
            c.occupation_group,
            c.activity,
            c.size_band,
            str(c.salary_level_qar),
        ): c.employees
        for c in table.workforce
    }
    for cell in table.workforce:
        values = [
            Decimal(row["salary_target_qar"])
            for row in salary
            if (
                row["occupation_group"],
                row["activity"],
                row["size_band"],
                row["salary_target_qar"],
            )
            == (
                cell.occupation_group,
                cell.activity,
                cell.size_band,
                str(cell.salary_level_qar),
            )
        ]
        if (
            len(values) < table.declared_format.min_employees
            or rounded_median(values, table.declared_format) != cell.salary_level_qar
        ):
            raise WorldRefusal("salary_median")
    if measured != expected:
        raise WorldRefusal("cell_exactness")
    sidecar: dict[str, Any] = {
        "gender": prepared_gender.metadata(),
        "version": PART_A_VERSION,
        "pooled_sources": sorted(set(pooled_sources.values())),
        "pooled_weightings": {str(key): value for key, value in pooled_sources.items()},
        "month": STOCK_PERIOD,
        "streams": list(RNG_STREAMS),
        "continuation": {
            kind: sequence.state() for kind, sequence in sequences.items()
        },
        "counts": counts,
        "input_hashes": {
            **registers.hashes,
            "worker_groups": worker_groups.sha256,
            "manifest": parameters.sha256,
            "size_mapping": hashlib.sha256(size_mapping.read_bytes()).hexdigest(),
            **(
                {}
                if licence_map_hash is None
                else {"licence_activity_map": licence_map_hash}
            ),
        },
        "input_record": {"build_identity_sha256": input_record.build_identity_sha256},
        "public_lineage": dict(public_lineage),
        "tables": {},
    }
    _write_seam(destination, stock, salary, sidecar, input_record=input_record)
    return read_december_stock(
        destination,
        register_keys,
        input_record=input_record,
        gender_declaration=gender_declaration,
    )


def _write_seam(
    destination: Path,
    stock: tuple[Mapping[str, str], ...],
    targets: tuple[Mapping[str, str], ...],
    sidecar: dict[str, Any],
    *,
    input_record: UnsignedInputRecord,
) -> None:
    if destination.exists():
        raise WorldRefusal("destination_exists")
    payloads = {}
    for (name, columns), rows in zip(TABLES.items(), (stock, targets), strict=True):
        handle = io.StringIO(newline="")
        writer = csv.DictWriter(handle, columns, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
        data = handle.getvalue().encode()
        payloads[name] = data
        sidecar["tables"][name] = hashlib.sha256(data).hexdigest()
    sidecar["sha256"] = hashlib.sha256(_canonical(sidecar)).hexdigest()
    payloads["december.json"] = _canonical(sidecar)
    # The one door: what was looked at is what is written, and no other bytes.
    check_written_sums(input_record, payloads)
    destination.mkdir(parents=True)
    for name, data in payloads.items():
        (destination / name).write_bytes(data)


def schema_path() -> Path:
    return repository_root() / "custodian/worldgen/employment/stock.schema.json"


def _needed_roles(gender: object) -> tuple[str, ...]:
    """Name the members of the record that the rows of a December file came from."""
    drawn = isinstance(gender, dict) and gender.get("status") == "drawn"
    return (*DECEMBER_ROLES, "gender_mix") if drawn else DECEMBER_ROLES


def read_december_stock(
    folder: Path,
    register_keys: Mapping[str, str],
    *,
    input_record: UnsignedInputRecord,
    gender_declaration: GenderDeclaration | None = None,
) -> StockResult:
    """Verify table/header/order/hash integrity before returning immutable rows.

    A caller may pass the companies of the register month; their pairs are checked,
    not which may employ. The file must name the build of the unsigned input
    record in the caller's hand; the raw digests of the table stand in that record
    alone, where `check_table_digests` compares them for whoever holds the table.
    """
    try:
        to_bytes(input_record)
        if {p.name for p in folder.iterdir()} != {*TABLES, "december.json"}:
            raise WorldRefusal("seam_members")
        sidecar = json.loads((folder / "december.json").read_bytes())
        if set(sidecar) != {
            "gender",
            "version",
            "month",
            "streams",
            "continuation",
            "counts",
            "input_hashes",
            "input_record",
            "public_lineage",
            "tables",
            "sha256",
            "pooled_sources",
            "pooled_weightings",
        }:
            raise WorldRefusal("seam_schema")
        if set(sidecar["tables"]) != set(TABLES):
            raise WorldRefusal("seam_schema")
        if set(sidecar["continuation"]) != {"E", "L", "P"}:
            raise WorldRefusal("seam_schema")
        for kind, state in sidecar["continuation"].items():
            if (
                set(state) != {"kind", "counter", "seed_hash", "version"}
                or state["kind"] != kind
                or state["version"] != PART_A_VERSION
                or type(state["counter"]) is not int
                or state["counter"] < 0
            ):
                raise WorldRefusal("invalid_continuation")
        digest = sidecar.pop("sha256")
        if hashlib.sha256(_canonical(sidecar)).hexdigest() != digest:
            raise WorldRefusal("seam_hash")
        sidecar["sha256"] = digest
        if (
            sidecar["version"] != PART_A_VERSION
            or sidecar["month"] != STOCK_PERIOD
            or sidecar["streams"] != list(RNG_STREAMS)
        ):
            raise WorldRefusal("seam_version")
        if sidecar["input_record"] != {
            "build_identity_sha256": input_record.build_identity_sha256
        }:
            raise WorldRefusal("seam_record")
        for role in _needed_roles(sidecar["gender"]):
            calibration_digest(input_record, role)
        tables = []
        for name, columns in TABLES.items():
            data = (folder / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != sidecar["tables"][name]:
                raise WorldRefusal("seam_hash")
            reader = csv.DictReader(io.StringIO(data.decode()))
            if reader.fieldnames != list(columns):
                raise WorldRefusal("seam_schema")
            rows = list(reader)
            if any(
                set(row) != set(columns)
                or any(not isinstance(value, str) for value in row.values())
                for row in rows
            ):
                raise WorldRefusal("seam_schema")
            if rows != sorted(rows, key=lambda row: tuple(row[key] for key in columns)):
                raise WorldRefusal("seam_order")
            tables.append(tuple(MappingProxyType(row) for row in rows))
        schema = json.loads(schema_path().read_bytes())
        document = {
            "december_stock": [dict(row) for row in tables[0]],
            "december_salary_targets": [dict(row) for row in tables[1]],
            "sidecar": sidecar,
        }
        if document_errors(schema, document):
            raise WorldRefusal("seam_schema")
        validate_stock(
            tables[0],
            register_keys,
            gender_status=sidecar["gender"]["status"],
            gender_declaration=gender_declaration,
        )
        if {r["person_id"] for r in tables[0]} != {r["person_id"] for r in tables[1]}:
            raise WorldRefusal("salary_persons")
        return StockResult(tables[0], tables[1], _freeze(sidecar))
    except WorldRefusal:
        raise
    except (OSError, ValueError, KeyError, TypeError, csv.Error):
        raise WorldRefusal("seam_input") from None


def _expand_pooled(
    table: CalibrationTable,
    parameters: Parameters,
    cache: Path | None,
    digest: str | None,
    mapping: Mapping[str, str] | None,
) -> tuple[CalibrationTable, dict[int, str]]:
    result = []
    sources: dict[int, str] = {}
    named = {
        (c.occupation_group, c.activity, c.size_band)
        for c in table.workforce
        if c.activity != "*"
    }
    activity_pools = {
        (c.occupation_group, c.size_band)
        for c in table.workforce
        if c.activity == "*" and c.size_band != "*"
    }
    named_weights: Counter[tuple[str, str]] = Counter()
    for cell in table.workforce:
        if cell.activity != "*":
            named_weights[cell.activity, cell.size_band] += cell.employees
    licence_weights: Counter[str] | None = None
    for cell in table.workforce:
        if cell.activity != "*":
            result.append(cell)
            continue
        bands = (
            (cell.size_band,)
            if cell.size_band != "*"
            else ("s01_09", "s10_49", "s50_plus")
        )
        candidates = [
            (section, band)
            for section in table.sections
            for band in bands
            if (cell.occupation_group, section, band) not in named
        ]
        if cell.size_band == "*":
            preferred = [
                (section, band)
                for section, band in candidates
                if (cell.occupation_group, band) not in activity_pools
            ]
            if preferred:
                candidates = preferred
        weights = {
            pair: named_weights[pair]
            if parameters.pooled_spread == "activity_mix_then_licences"
            else 0
            for pair in candidates
        }
        source = "activity_mix"
        if not sum(weights.values()):
            if cache is None or digest is None or mapping is None:
                raise WorldRefusal("missing_pooled_calibration")
            if licence_weights is None:
                try:
                    data = cache.read_bytes()
                    same = hashlib.sha256(data).hexdigest() == digest
                except (OSError, ValueError, TypeError, KeyError):
                    raise WorldRefusal("licence_input") from None
                if not same:
                    raise WorldRefusal("licence_input")
                try:
                    rows = json.loads(data)
                except (OSError, ValueError, TypeError, KeyError):
                    raise WorldRefusal("licence_input") from None
                if not isinstance(rows, list):
                    raise WorldRefusal("licence_input")
                licence_weights = Counter()
                for row in rows:
                    if (
                        not isinstance(row, dict)
                        or set(row)
                        != {
                            "lbldy",
                            "rmz_lnsht_ltjry",
                            "lnsht_ltjry",
                            "dd_lrkhs_lnsht",
                        }
                        or any(
                            not isinstance(row[key], str)
                            for key in ("lbldy", "rmz_lnsht_ltjry", "lnsht_ltjry")
                        )
                        or type(row["dd_lrkhs_lnsht"]) is not int
                        or row["dd_lrkhs_lnsht"] < 0
                    ):
                        raise WorldRefusal("licence_input")
                    try:
                        section = mapping.get(row["rmz_lnsht_ltjry"])
                        if section is not None:
                            licence_weights[section] += row["dd_lrkhs_lnsht"]
                    except (OSError, ValueError, TypeError, KeyError):
                        raise WorldRefusal("licence_input") from None
            weights = {pair: licence_weights[pair[0]] for pair in candidates}
            source = "lic_active"
        total = sum(weights.values())
        if not total:
            raise WorldRefusal("missing_pooled_calibration")
        sources[cell.row] = source
        exact = {
            key: Fraction(cell.employees * weight, total)
            for key, weight in sorted(weights.items())
        }
        whole = {
            key: value.numerator // value.denominator for key, value in exact.items()
        }
        residual = cell.employees - sum(whole.values())
        order = sorted(exact, key=lambda key: (-(exact[key] - whole[key]), key))
        for key in order[:residual]:
            whole[key] += 1
        for (section, band), count in whole.items():
            if count:
                result.append(
                    replace(cell, activity=section, size_band=band, employees=count)
                )
    return replace(table, workforce=tuple(result)), sources


def _freeze(value: Any) -> Any:
    if isinstance(value, dict):
        return MappingProxyType({key: _freeze(item) for key, item in value.items()})
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value
