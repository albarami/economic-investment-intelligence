"""Staged, closed December reference artifacts; never modify the stock seam."""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import tempfile
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, is_dataclass
from datetime import date
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any

import yaml

from eii_custodian.conformance.identifiers import classify
from eii_custodian.conformance.locate import repository_root
from eii_custodian.conformance.schema_check import document_errors
from eii_custodian.publicdata.series.reconcile import Resolution
from eii_custodian.worldgen.calibration.further import FurtherInputs, FurtherTable
from eii_custodian.worldgen.calibration.relations import PayMap
from eii_custodian.worldgen.calibration.sandbox import SandboxGrant
from eii_custodian.worldgen.calibration.selection import (
    PublicOffer,
    Selection,
    SelectionRequest,
    select_calibration,
)
from eii_custodian.worldgen.calibration.values import DeclaredFormat, rounded_median
from eii_custodian.worldgen.employment.constants import MEDIAN_DIVISOR
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.stock import StockResult, read_december_stock
from eii_custodian.worldgen.employment.streams import stream
from eii_custodian.worldgen.input_record import UnsignedInputRecord, calibration_digest
from eii_custodian.worldgen.wages.coverage import (
    MARKERS,
    CoveragePolicy,
    Employer,
    classify_coverage,
    spread_memberships,
)
from eii_custodian.worldgen.wages.levels import (
    FitSpec,
    MeanAdmission,
    PayFormat,
    Series,
    SpreadKey,
    apply_means,
    exact_median,
    interpolate,
    money,
    remeasure_means,
    repair_median,
    require_fit,
    spread_series,
)
from eii_custodian.worldgen.wages.pay_declaration import (
    ConfirmationRecord,
    check_pay_declaration,
)

COVERAGE = ("person_id", "establishment_id", "coverage_class", *MARKERS)
REFERENCE = (
    "person_id",
    "establishment_id",
    "reference_month",
    "reference_net_qar",
    "reference_basic_qar",
    *MARKERS,
)
TABLES = {"december_coverage.csv": COVERAGE, "december_pay_reference.csv": REFERENCE}
STREAMS = {"rank": "wages.a2.v1.rank", "tie": "wages.a2.v1.tie"}
CHECKS = [
    {"check_id": "PAY_EXACT_MEDIANS", "tolerance_ref": "exact", "passed": True},
    {
        "check_id": "PAY_SPREAD_PENDING",
        "tolerance_ref": "pending S4-T12",
        "passed": False,
    },
    {
        "check_id": "PAY_MEAN_PENDING",
        "tolerance_ref": "pending S4-T12",
        "passed": False,
    },
]


@dataclass(frozen=True, repr=False)
class PayResult:
    coverage: tuple[dict[str, str], ...]
    reference: tuple[dict[str, str], ...]
    metadata: dict[str, Any]
    spread_status: str = "pending S4-T12"
    mean_status: str = "pending S4-T12"


@dataclass(frozen=True, repr=False)
class _Context:
    stock: StockResult
    coverage: tuple[dict[str, str], ...]
    memberships: dict[str, SpreadKey]
    series: dict[tuple[SpreadKey, str], Series]
    hashes: dict[str, str]
    selection: Selection
    declared: DeclaredFormat
    pay_format: PayFormat
    minimum: Decimal
    admissions: Sequence[MeanAdmission]


def _plain(value: Any) -> Any:
    if is_dataclass(value) and not isinstance(value, type):
        return _plain(asdict(value))
    if isinstance(value, Mapping):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [_plain(v) for v in value]
    if isinstance(value, (set, frozenset)):
        return sorted(_plain(v) for v in value)
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, Fraction):
        return [value.numerator, value.denominator]
    return value


def _canonical(value: Any) -> bytes:
    return json.dumps(
        _plain(value),
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        allow_nan=False,
    ).encode()


def _digest(value: Any) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _public_hash(
    selection: Selection,
    offers: Sequence[PublicOffer],
    resolution: Resolution | None,
) -> str:
    selected = {
        (a.source_id, a.chain.sha256)
        for a in selection.anchors
        if a.origin == "public" and a.chain is not None
    }
    receipts = []
    for offer in offers:
        if (offer.source_id, offer.chain.sha256) not in selected:
            continue
        if offer.entry is None or offer.cache is None:
            raise WorldRefusal("PAY_MEAN_COMPATIBILITY")
        receipt = offer.cache / offer.entry.key / (offer.chain.sha256 + ".meta.json")
        receipts.append(
            {
                "chain": _plain(offer.chain),
                "receipt": hashlib.sha256(receipt.read_bytes()).hexdigest(),
            }
        )
    approval = None
    if selected and resolution is not None:
        approval = {
            "record": hashlib.sha256(resolution.record.read_bytes()).hexdigest(),
            "sign_off": hashlib.sha256(resolution.sign_off.read_bytes()).hexdigest(),
        }
    return _digest({"receipts": sorted(receipts, key=_canonical), "approval": approval})


def private_inputs_digest(
    input_record: UnsignedInputRecord,
    *,
    declared: DeclaredFormat,
    pay_format: PayFormat,
    salary: FurtherTable,
    pay_map: PayMap | None,
) -> str:
    """Give the one digest over the parts that hold content of the private set.

    The parts keep no digest of their own in the file (decision 0241 item 8): one
    digest stands over all of them and the build identity of the unsigned input
    record, so none can be compared with a guess by itself. A reader that holds the
    same parts and the same record comes to the same digest.
    """
    return _digest(
        {
            "input_record": input_record.build_identity_sha256,
            "declared_format": _digest(declared),
            "pay_format": _digest(pay_format),
            "calibration": _digest(
                {
                    "sha256": salary.sha256,
                    "rows": sorted((_plain(r) for r in salary.rows), key=_canonical),
                    "columns": salary.columns,
                }
            ),
            "pay_map": _digest(pay_map),
        }
    )


def _prepare(
    *,
    stock_folder: Path,
    register_keys: Mapping[str, str],
    input_record: UnsignedInputRecord,
    employers: Sequence[Employer],
    policy: CoveragePolicy | None,
    further: FurtherInputs,
    declared: DeclaredFormat,
    confirmation_records: Sequence[ConfirmationRecord],
    build_date: date,
    pay_format: PayFormat,
    fit: FitSpec | None,
    offers: Sequence[PublicOffer],
    mean_admissions: Sequence[MeanAdmission],
    pay_map: PayMap | None,
    grant: SandboxGrant | None,
    needed_mounts: frozenset[str],
    needed_role: str,
    resolution: Resolution | None = None,
    read_stock: Callable[..., StockResult] | None = None,
) -> _Context:
    # The caller's pairs of the register month, handed on as they are: never
    # built, completed or repaired here, and never read from the stock they check.
    if not isinstance(register_keys, Mapping):
        raise WorldRefusal("PAY_INPUT")
    # A caller that holds more terms of the stock file than the pay may know hands
    # the same reader with them bound. The plain reader refuses a file that needs them.
    read = read_stock or read_december_stock
    stock = read(stock_folder, register_keys, input_record=input_record)
    # The raw digests of the declaration and of the salary table stand in the
    # unsigned input record alone (decision 0241 item 8).
    if declared.sha256 != calibration_digest(input_record, "declaration"):
        raise WorldRefusal("PAY_DECLARED_FORMAT")
    if further.salary.sha256 != calibration_digest(input_record, "salary_spread"):
        raise WorldRefusal("PAY_INPUT_HASH")
    check_pay_declaration(declared, confirmation_records, build_date)
    require_fit(fit)
    coverage = classify_coverage(stock.stock, employers, policy)
    target_people = [r["person_id"] for r in stock.targets]
    people = {r["person_id"] for r in stock.stock}
    if len(target_people) != len(set(target_people)) or set(target_people) != people:
        raise WorldRefusal("PAY_KEYS")
    covered = {
        r["person_id"] for r in coverage if r["coverage_class"] == "covered_private"
    }
    if not set(target_people) <= covered:
        raise WorldRefusal("PAY_CALIBRATION_POPULATION")
    occupations = {r["person_id"]: r["occupation_group"] for r in stock.stock}
    if any(occupations[r["person_id"]] != r["occupation_group"] for r in stock.targets):
        raise WorldRefusal("PAY_CELL_MAPPING")
    memberships = spread_memberships(stock.stock, employers)
    series = spread_series(further.salary, pay_format, set(memberships.values()))
    # Selection keeps its existing sandbox guard and Public-first source readers.
    selection = select_calibration(
        further,
        offers,
        SelectionRequest(
            "covered_private", "2025-12", "monthly_average_wage", frozenset()
        ),
        None,
        grant,
        needed_mounts=needed_mounts,
        needed_role=needed_role,
        pay_map=pay_map,
        resolution=resolution,
    )
    manifest_path = repository_root() / "custodian/worldgen/calibration_manifest.yaml"
    manifest_bytes = manifest_path.read_bytes()
    manifest = yaml.safe_load(manifest_bytes)
    try:
        floor = manifest["wage.minimum"]
        if (
            floor["status"] != "ANCHORED"
            or floor["value"] != "1000"
            or floor["unit"] != "QAR/month"
        ):
            raise WorldRefusal("PAY_MANIFEST")
        minimum = Decimal(floor["value"])
        if manifest["pop.coverage_exclusions"]["value"] != "reviewed_injected_policy":
            raise WorldRefusal("PAY_MANIFEST")
    except (KeyError, TypeError):
        raise WorldRefusal("PAY_MANIFEST") from None
    hashes = {
        "stock": hashlib.sha256(
            (stock_folder / "december_stock.csv").read_bytes()
        ).hexdigest(),
        "targets": hashlib.sha256(
            (stock_folder / "december_salary_targets.csv").read_bytes()
        ).hexdigest(),
        "stock_metadata": hashlib.sha256(
            (stock_folder / "december.json").read_bytes()
        ).hexdigest(),
        "employers": _digest(sorted(employers, key=lambda e: e.establishment_id)),
        "policy": _digest(policy),
        "manifest": hashlib.sha256(manifest_bytes).hexdigest(),
        "public_receipts": _public_hash(selection, offers, resolution),
        "fit_spec": _digest(fit),
        "mean_admissions": _digest(
            sorted(mean_admissions, key=lambda a: (a.source_id, a.category, a.basis))
        ),
        "private_inputs": private_inputs_digest(
            input_record,
            declared=declared,
            pay_format=pay_format,
            salary=further.salary,
            pay_map=pay_map,
        ),
    }
    return _Context(
        stock,
        coverage,
        memberships,
        series,
        hashes,
        selection,
        declared,
        pay_format,
        minimum,
        mean_admissions,
    )


def _cells(stock: StockResult) -> dict[tuple[str, ...], list[str]]:
    cells: dict[tuple[str, ...], list[str]] = defaultdict(list)
    for row in stock.targets:
        key = tuple(
            row[k]
            for k in ("occupation_group", "activity", "size_band", "salary_target_qar")
        )
        cells[key].append(row["person_id"])
    return cells


def _candidate(context: _Context, seed: str) -> tuple[dict[str, str], ...]:
    groups: dict[SpreadKey, list[str]] = defaultdict(list)
    for person, group in context.memberships.items():
        groups[group].append(person)
    values: dict[str, dict[str, Fraction]] = {}
    ties = {}
    for group, members in sorted(groups.items()):
        people = sorted(members)
        scope = _canonical(group).decode()
        rank_rng = stream(seed, STREAMS["rank"] + ":" + scope)
        tie_rng = stream(seed, STREAMS["tie"] + ":" + scope)
        shuffled = people.copy()
        rank_rng.shuffle(shuffled)
        tie_order = people.copy()
        tie_rng.shuffle(tie_order)
        ties.update({person: index for index, person in enumerate(tie_order)})
        for index, person in enumerate(shuffled):
            # Dimensionless evenly spaced ranks include flat tails; singleton is p50.
            rank = (
                Fraction(index, len(people) - 1)
                if len(people) > 1
                else Fraction(1, MEDIAN_DIVISOR)
            )
            values[person] = {
                basis: interpolate(context.series[group, basis], rank)
                for basis in ("basic", "net")
            }
    apply_means(values, context.selection, context.admissions, context.memberships)
    for key, persons in sorted(_cells(context.stock).items()):
        ordered = sorted(persons, key=lambda p: (values[p]["net"], ties[p], p))
        repaired = repair_median(
            [values[p]["net"] for p in ordered],
            Decimal(key[-1]),
            context.pay_format.quantum,
            context.declared,
        )
        for person, value in zip(ordered, repaired, strict=True):
            values[person]["net"] = Fraction(value)
    output = []
    for row in context.coverage:
        person = row["person_id"]
        basic = money(
            max(values[person]["basic"], Fraction(context.minimum)),
            context.pay_format.quantum,
        )
        values[person]["basic"] = Fraction(basic)
        net = money(values[person]["net"], context.pay_format.quantum)
        output.append(
            dict(
                person_id=person,
                establishment_id=row["establishment_id"],
                reference_month=context.stock.sidecar["month"],
                reference_net_qar=str(net),
                reference_basic_qar=str(basic),
                **MARKERS,
            )
        )
    # Recompute all supported margins after rounding, floor and median repair.
    # These internal QAR/month results are not fit verdicts or artifact fields.
    remeasure_means(values, context.admissions, context.memberships)
    return tuple(output)


def _csv(rows: Sequence[Mapping[str, str]], columns: tuple[str, ...]) -> bytes:
    handle = io.StringIO(newline="")
    writer = csv.DictWriter(handle, columns, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return handle.getvalue().encode()


def _validate(result: PayResult, context: _Context) -> None:
    schema = json.loads(
        (
            repository_root() / "custodian/worldgen/wages/pay_reference.schema.json"
        ).read_bytes()
    )
    document = {
        "coverage": list(result.coverage),
        "reference": list(result.reference),
        "metadata": result.metadata,
    }
    if document_errors(schema, document):
        raise WorldRefusal("PAY_SCHEMA")
    if result.metadata["input_hashes"] != context.hashes:
        raise WorldRefusal("PAY_INPUT_HASH")
    if result.metadata["streams"] != STREAMS or result.metadata["checks"] != CHECKS:
        raise WorldRefusal("PAY_SCHEMA")
    if result.metadata["reference_month"] != context.stock.sidecar["month"]:
        raise WorldRefusal("PAY_PERIOD")
    expected = {(r["person_id"], r["establishment_id"]) for r in context.coverage}
    for rows in (result.coverage, result.reference):
        keys = [(r["person_id"], r["establishment_id"]) for r in rows]
        if len(keys) != len(set(keys)) or set(keys) != expected:
            raise WorldRefusal("PAY_KEYS")
        if keys != sorted(keys):
            raise WorldRefusal("PAY_ORDER")
        for person, employer in keys:
            if classify("P", person) is not None or classify("E", employer) is not None:
                raise WorldRefusal("PAY_KEYS")
    if result.coverage != context.coverage:
        raise WorldRefusal("PAY_COVERAGE")
    nets = {}
    for row in result.reference:
        if row["reference_month"] != context.stock.sidecar["month"]:
            raise WorldRefusal("PAY_PERIOD")
        amounts = {}
        for basis in ("basic", "net"):
            text = row["reference_" + basis + "_qar"]
            if re.fullmatch(r"(?:0|[1-9][0-9]*)\.[0-9]{2}", text) is None:
                raise WorldRefusal("PAY_REFERENCE_DOMAIN")
            value = Fraction(text)
            if Fraction(money(value, context.pay_format.quantum)) != value:
                raise WorldRefusal("PAY_REFERENCE_DOMAIN")
            amounts[basis] = Decimal(text)
        if amounts["basic"] < context.minimum:
            raise WorldRefusal("PAY_FLOOR")
        nets[row["person_id"]] = amounts["net"]
    for key, persons in _cells(context.stock).items():
        if exact_median(
            [Fraction(nets[p]) for p in persons], require_pinned=True
        ) != Fraction(key[-1]):
            raise WorldRefusal("PAY_MEDIAN")
        if len(persons) < context.declared.min_employees or rounded_median(
            [nets[p] for p in persons], context.declared
        ) != Decimal(key[-1]):
            raise WorldRefusal("PAY_MEDIAN")


def _read(folder: Path, context: _Context) -> PayResult:
    if {p.name for p in folder.iterdir()} != {*TABLES, "pay_reference.json"}:
        raise WorldRefusal("PAY_MEMBERS")
    metadata = json.loads((folder / "pay_reference.json").read_bytes())
    tables = []
    hashes = {}
    for name, columns in TABLES.items():
        data = (folder / name).read_bytes()
        reader = csv.DictReader(io.StringIO(data.decode()))
        if reader.fieldnames != list(columns):
            raise WorldRefusal("PAY_SCHEMA")
        rows = tuple(dict(row) for row in reader)
        if any(
            set(row) != set(columns)
            or any(not isinstance(v, str) for v in row.values())
            for row in rows
        ):
            raise WorldRefusal("PAY_SCHEMA")
        tables.append(rows)
        hashes["coverage" if "coverage" in name else "reference"] = hashlib.sha256(
            data
        ).hexdigest()
    result = PayResult(tables[0], tables[1], metadata)
    _validate(result, context)
    if metadata["output_hashes"] != hashes:
        raise WorldRefusal("PAY_OUTPUT_HASH")
    return result


def read_reference(folder: Path, **inputs: Any) -> PayResult:
    """Read with the original typed inputs, rechecking hashes, population and medians."""
    try:
        return _read(folder, _prepare(**inputs))
    except WorldRefusal:
        raise
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, csv.Error):
        raise WorldRefusal("PAY_INPUT") from None


def build_reference(*, destination: Path, seed: str, **inputs: Any) -> PayResult:
    """Validate a sibling staging directory before publishing; no stock writes."""
    try:
        stock_folder = inputs["stock_folder"].resolve()
        resolved = destination.resolve()
        if (
            resolved == stock_folder
            or stock_folder in resolved.parents
            or resolved in stock_folder.parents
        ):
            raise WorldRefusal("PAY_DESTINATION")
        if destination.exists() or destination.is_symlink():
            raise WorldRefusal("PAY_DESTINATION")
        context = _prepare(**inputs)
        reference = _candidate(context, seed)
        payloads = {
            "december_coverage.csv": _csv(context.coverage, COVERAGE),
            "december_pay_reference.csv": _csv(reference, REFERENCE),
        }
        metadata = dict(
            version="a2.v1",
            reference_month=context.stock.sidecar["month"],
            input_hashes=context.hashes,
            streams=STREAMS,
            output_hashes={
                key: hashlib.sha256(payloads[name]).hexdigest()
                for key, name in [
                    ("coverage", "december_coverage.csv"),
                    ("reference", "december_pay_reference.csv"),
                ]
            },
            checks=CHECKS,
            **MARKERS,
        )
        result = PayResult(context.coverage, reference, metadata)
        _validate(result, context)
        with tempfile.TemporaryDirectory(
            prefix="pay-stage-", dir=destination.parent
        ) as temporary:
            stage = Path(temporary) / "bundle"
            stage.mkdir()
            for name, data in payloads.items():
                (stage / name).write_bytes(data)
            (stage / "pay_reference.json").write_bytes(_canonical(metadata))
            verified = _read(stage, context)
            if destination.exists():
                raise WorldRefusal("PAY_DESTINATION")
            stage.rename(destination)
        return verified
    except WorldRefusal:
        raise
    except (OSError, ValueError, KeyError, TypeError, ArithmeticError, csv.Error):
        raise WorldRefusal("PAY_INPUT") from None
