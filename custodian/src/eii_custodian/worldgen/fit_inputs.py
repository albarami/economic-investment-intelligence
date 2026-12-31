"""Hand the finished results of one world run to the calibration fit.

The function opens no file and draws nothing. Private figures stay inside
FitInputs; refusals carry a closed code only.

Resident rows without a source cannot be distinguished by origin. Even
with sourced rows, no run identifier links the people table to the stock.
Indistinguishable whole-group exchanges: people with rows.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from types import MappingProxyType
from typing import cast

from eii_custodian.worldgen.calibration.fit import (
    CalibrationFitError,
    CheckEntry,
    FitInputs,
    PayEvidence,
    PeopleEvidence,
    SourcePolicy,
)
from eii_custodian.worldgen.calibration.further import FurtherInputs
from eii_custodian.worldgen.calibration.selection import (
    Anchor,
    PrivateCheck,
    Selection,
    SourceChain,
)
from eii_custodian.worldgen.calibration.values import DeclaredFormat
from eii_custodian.worldgen.employment.stock import StockResult
from eii_custodian.worldgen.family_declarations import (
    NationalityDrawDeclaration,
    PublicMeanDeclaration,
    PublicSizeDeclaration,
    missing_families,
)
from eii_custodian.worldgen.handed_evidence import (
    declared_further,
    declared_selection,
    nationality_figure,
    settled,
)
from eii_custodian.worldgen.register.reader import RegisterInputs
from eii_custodian.worldgen.residence.people import PeopleTable
from eii_custodian.worldgen.sealed import valid_hash
from eii_custodian.worldgen.wages import reference
from eii_custodian.worldgen.wages.coverage import CoveragePolicy, Employer
from eii_custodian.worldgen.wages.levels import FitSpec, MeanAdmission, PayFormat
from eii_custodian.worldgen.wages.reference import PayResult

# Closed mapping from the public figure's consumer and measure to the fit check.
# A check whose pair is absent here is a named gap; names are never guessed.
CHECK_MAP = MappingProxyType(
    {
        ("pay", "monthly_average_wage"): "MEANS",
    }
)
PUBLIC_NATIONALITY = frozenset({"qatari", "non_qatari"})
PERSON_KEYS = frozenset({"person_id", "person"})
SEX_KEYS = frozenset({"sex"})
REGISTER_HASHES = ("pin", "pub_register_company", "activity_map", "frame")
STOCK_TABLE = "december_stock.csv"
TARGET_TABLE = "december_salary_targets.csv"


def fit_inputs(
    selection: Selection | None = None,
    further: FurtherInputs | None = None,
    stock: StockResult | None = None,
    register: RegisterInputs | None = None,
    pay: PayResult | None = None,
    people: PeopleTable | None = None,
    public_rows: Sequence[Mapping[str, object]] | None = None,
    *,
    zone_rows: Sequence[Mapping[str, object]] | None = None,
    people_source: SourceChain | None = None,
    declarations: tuple[CheckEntry, ...] | None = None,
    employers: tuple[Employer, ...] | None = None,
    policy: CoveragePolicy | None = None,
    pay_format: PayFormat | None = None,
    spec: FitSpec | None = None,
    admissions: tuple[MeanAdmission, ...] | None = None,
    declared: DeclaredFormat | None = None,
    nationality_draw: NationalityDrawDeclaration | None = None,
    public_size_declaration: PublicSizeDeclaration | None = None,
    public_means: tuple[PublicMeanDeclaration, ...] = (),
    undeclared: frozenset[str] = frozenset(),
) -> FitInputs:
    """Return FitInputs for one finished run. Missing parts stay missing.

    Values of a family named in `undeclared` are checked with the run and then
    left out: they never reach the fit.
    """
    _require_types(selection, further, stock, register, pay, people, public_rows)
    # Everything below reads these more than once: it reads the settled copies.
    selection = settled(selection, Selection | None)
    further = settled(further, FurtherInputs | None)
    admissions = settled(admissions, tuple[MeanAdmission, ...] | None)
    public_means = settled(public_means, tuple[PublicMeanDeclaration, ...])
    undeclared = settled(undeclared, frozenset[str])
    # A family is either declared or left out: both at once is a fault of the caller.
    if undeclared - missing_families(
        nationality_draw, public_size_declaration, public_means
    ):
        raise CalibrationFitError("FIT_INPUT")
    _refuse_record_join(public_rows)
    _refuse_public_sex(public_rows)
    matches = _matches(selection)
    _refuse_nationality_subdivision(selection, public_rows)
    _require_one_run(selection, further, stock, register, pay)
    if public_rows is not None and people_source is not None:
        _require_people_source(public_rows, people_source)
    if selection is not None:
        selection = declared_selection(selection, undeclared)
    if further is not None:
        further = declared_further(further, undeclared)
    if admissions is not None and "MEANS" in undeclared:
        admissions = ()
    return FitInputs(
        further=further if type(further) is FurtherInputs else None,
        pay=_pay_evidence(
            pay,
            stock,
            employers,
            policy,
            further,
            pay_format,
            spec,
            selection,
            admissions,
            declared,
        ),
        matches=tuple(match for match in matches if match[2] not in undeclared),
        public_size=None,
        people=_people_evidence(
            people, public_rows, zone_rows, people_source, declarations
        ),
        attached=None,
        nationality_draw=nationality_draw,
        public_size_declaration=public_size_declaration,
        public_means=public_means,
    )


def _require_types(
    selection: object,
    further: object,
    stock: object,
    register: object,
    pay: object,
    people: object,
    public_rows: object,
) -> None:
    expected = (
        (selection, Selection),
        (further, FurtherInputs),
        (stock, StockResult),
        (register, RegisterInputs),
        (pay, PayResult),
        (people, PeopleTable),
    )
    for value, kind in expected:
        if value is not None and type(value) is not kind:
            raise CalibrationFitError("FIT_INPUT")
    if public_rows is not None and (
        type(public_rows) is not tuple and type(public_rows) is not list
    ):
        raise CalibrationFitError("FIT_INPUT")
    if public_rows is not None and any(
        not isinstance(row, Mapping) for row in public_rows
    ):
        raise CalibrationFitError("FIT_INPUT")


def _refuse_record_join(public_rows: Sequence[Mapping[str, object]] | None) -> None:
    if public_rows is None:
        return
    for row in public_rows:
        if PERSON_KEYS.intersection(row):
            raise CalibrationFitError("FIT_RECORD_JOIN_FORBIDDEN")


def _refuse_public_sex(public_rows: Sequence[Mapping[str, object]] | None) -> None:
    if public_rows is None:
        return
    for row in public_rows:
        if SEX_KEYS.intersection(row):
            raise CalibrationFitError("PUBLIC_SEX_JOIN_FORBIDDEN")


def _refuse_nationality_subdivision(
    selection: Selection | None,
    public_rows: Sequence[Mapping[str, object]] | None,
) -> None:
    if selection is not None:
        public_groups = {
            anchor.group
            for anchor in selection.anchors
            if nationality_figure(anchor) and anchor.origin == "public"
        }
        for check in selection.checks:
            if not any(map(nationality_figure, (check.public, check.private))):
                continue
            if check.public.group != check.private.group or (
                check.public.group not in PUBLIC_NATIONALITY
                and check.public.group not in public_groups
            ):
                raise CalibrationFitError("FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION")
    if public_rows is None:
        return
    for row in public_rows:
        group = row.get("nationality_group") or row.get("nationality")
        if type(group) is str and group and group not in PUBLIC_NATIONALITY:
            if any(key in row for key in ("share", "nationality_share")):
                raise CalibrationFitError("FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION")


def _require_people_source(
    rows: Sequence[Mapping[str, object]], source: SourceChain
) -> None:
    if type(source) is not SourceChain:
        raise CalibrationFitError("FIT_INPUT")
    for row in rows:
        if "source" in row:
            chain = row["source"]
            if type(chain) is not SourceChain or (
                chain.source_id,
                chain.sha256,
                chain.period,
            ) != (source.source_id, source.sha256, source.period):
                raise CalibrationFitError("FIT_INPUT")
        if "source_id" in row or "source" in row:
            if (
                row.get("source_id", source.source_id) != source.source_id
                or row.get("period", source.period) != source.period
                or row.get("sha256", source.sha256) != source.sha256
            ):
                raise CalibrationFitError("FIT_INPUT")


def calibration_digest(further: FurtherInputs) -> str:
    # The pinned pay writer sorts by canonical row bytes, not input order.
    salary = further.salary
    rows = sorted(salary.rows, key=reference._canonical)
    return reference._digest(
        {"sha256": salary.sha256, "rows": rows, "columns": salary.columns}
    )


def _require_one_run(
    selection: Selection | None,
    further: FurtherInputs | None,
    stock: StockResult | None,
    register: RegisterInputs | None,
    pay: PayResult | None,
) -> None:
    if pay is not None and (stock is not None or further is not None):
        hashes = pay.metadata.get("input_hashes")
        if not isinstance(hashes, Mapping):
            raise CalibrationFitError("FIT_INPUT")
        if stock is not None:
            _require_pay_stock(stock, hashes)
        if further is not None and _digest(
            hashes.get("calibration")
        ) != calibration_digest(further):
            raise CalibrationFitError("FIT_INPUT")
    if stock is not None and register is not None:
        _require_register_stock(stock, register)
    if selection is not None and further is not None:
        _require_further_checks(selection, further)


def _digest(value: object) -> str:
    if not valid_hash(value):
        raise CalibrationFitError("FIT_INPUT")
    return cast(str, value)


def _require_pay_stock(stock: StockResult, hashes: Mapping[str, object]) -> None:
    tables = stock.sidecar.get("tables")
    if not isinstance(tables, Mapping):
        raise CalibrationFitError("FIT_INPUT")
    if _digest(hashes.get("stock")) != _digest(tables.get(STOCK_TABLE)):
        raise CalibrationFitError("FIT_INPUT")
    if _digest(hashes.get("targets")) != _digest(tables.get(TARGET_TABLE)):
        raise CalibrationFitError("FIT_INPUT")


def _require_register_stock(stock: StockResult, register: RegisterInputs) -> None:
    hashes = stock.sidecar.get("input_hashes")
    if not isinstance(hashes, Mapping):
        raise CalibrationFitError("FIT_INPUT")
    if register.frame_hash != register.hashes.get("frame"):
        raise CalibrationFitError("FIT_INPUT")
    for name in REGISTER_HASHES:
        if name not in register.hashes or hashes.get(name) != register.hashes[name]:
            raise CalibrationFitError("FIT_INPUT")


def _require_further_checks(selection: Selection, further: FurtherInputs) -> None:
    salary = further.salary.sha256
    nationality = further.nationality.sha256
    _digest(salary)
    _digest(nationality)
    for check in selection.checks:
        chain = check.private.chain
        if chain is None:
            raise CalibrationFitError("FIT_INPUT")
        digest = _digest(chain.sha256)
        if check.private.source_id == further.salary.role and digest != salary:
            raise CalibrationFitError("FIT_INPUT")
        if (
            check.private.source_id == further.nationality.role
            and digest != nationality
        ):
            raise CalibrationFitError("FIT_INPUT")


def _matches(
    selection: Selection | None,
) -> tuple[tuple[Anchor, Anchor, str, SourcePolicy], ...]:
    if selection is None:
        return ()
    matches: list[tuple[Anchor, Anchor, str, SourcePolicy]] = []
    for check in selection.checks:
        if type(check) is not PrivateCheck:
            raise CalibrationFitError("FIT_INPUT")
        public, private = check.public, check.private
        if type(public) is not Anchor or type(private) is not Anchor:
            raise CalibrationFitError("FIT_INPUT")
        if public.origin != "public" or private.origin != "private_missing_detail":
            raise CalibrationFitError("FIT_SOURCE_PRIORITY")
        # Two periods are not two runs: the fit names such a pair MISMATCHED_PERIOD.
        check_id = CHECK_MAP.get((public.consumer, public.measure))
        if check_id is None:
            continue
        matches.append((public, private, check_id, SourcePolicy()))
    return tuple(matches)


def unmatched_checks(selection: Selection | None) -> tuple[tuple[str, str], ...]:
    """Name each check without a line in the map by its public consumer and measure.

    With the matches of `fit_inputs` they are all checks of the selection. The
    caller reports them; FitInputs has no place for them.
    """
    if selection is None:
        return ()
    return tuple(
        key
        for check in selection.checks
        if (key := (check.public.consumer, check.public.measure)) not in CHECK_MAP
    )


def _pay_evidence(
    pay: PayResult | None,
    stock: StockResult | None,
    employers: tuple[Employer, ...] | None,
    policy: CoveragePolicy | None,
    further: FurtherInputs | None,
    pay_format: PayFormat | None,
    spec: FitSpec | None,
    selection: Selection | None,
    admissions: tuple[MeanAdmission, ...] | None,
    declared: DeclaredFormat | None,
) -> PayEvidence | None:
    needed = (
        pay,
        stock,
        employers,
        further,
        pay_format,
        selection,
        admissions,
        declared,
    )
    if any(item is None for item in needed):
        return None
    assert pay is not None and stock is not None and further is not None
    assert employers is not None and pay_format is not None
    assert selection is not None and admissions is not None and declared is not None
    return PayEvidence(
        pay,
        stock,
        employers,
        policy,
        further,
        pay_format,
        spec,
        selection,
        admissions,
        declared,
    )


def _people_evidence(
    people: PeopleTable | None,
    public_rows: Sequence[Mapping[str, object]] | None,
    zone_rows: Sequence[Mapping[str, object]] | None,
    people_source: SourceChain | None,
    declarations: tuple[CheckEntry, ...] | None,
) -> PeopleEvidence | None:
    if (
        people is None
        or public_rows is None
        or zone_rows is None
        or people_source is None
        or declarations is None
    ):
        return None
    rows = tuple(
        {key: value for key, value in row.items() if key != "source"}
        for row in public_rows
    )
    return PeopleEvidence(
        people,
        rows,
        tuple(zone_rows),
        people_source,
        declarations,
    )
