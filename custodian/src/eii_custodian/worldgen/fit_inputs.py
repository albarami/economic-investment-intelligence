"""Hand the finished results of one world run to the calibration fit.

The function opens no file and draws nothing. Private figures stay inside
FitInputs; refusals carry a closed code only.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from types import MappingProxyType

from eii_custodian.worldgen.calibration.fit import (
    CalibrationFitError,
    CheckEntry,
    FitInputs,
    PayEvidence,
    PeopleEvidence,
    SourcePolicy,
)
from eii_custodian.worldgen.calibration.further import FurtherInputs, FurtherTable
from eii_custodian.worldgen.calibration.selection import (
    Anchor,
    PrivateCheck,
    Selection,
    SourceChain,
)
from eii_custodian.worldgen.calibration.values import DeclaredFormat
from eii_custodian.worldgen.employment.constants import SHA256_HEX_LENGTH
from eii_custodian.worldgen.employment.stock import StockResult
from eii_custodian.worldgen.register.reader import RegisterInputs
from eii_custodian.worldgen.residence.people import PeopleTable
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
) -> FitInputs:
    """Return FitInputs for one finished run. Missing parts stay missing."""
    _require_types(selection, further, stock, register, pay, people, public_rows)
    _refuse_record_join(public_rows)
    _refuse_public_sex(public_rows)
    _refuse_nationality_subdivision(selection, further, public_rows)
    _require_one_run(selection, further, stock, register, pay)
    matches = _matches(selection)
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
        matches=matches,
        public_size=None,
        people=_people_evidence(
            people, public_rows, zone_rows, people_source, declarations
        ),
        attached=None,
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
    further: FurtherInputs | None,
    public_rows: Sequence[Mapping[str, object]] | None,
) -> None:
    if selection is not None:
        for check in selection.checks:
            if type(check) is not PrivateCheck:
                raise CalibrationFitError("FIT_INPUT")
            if check.public.measure != "nationality_share":
                continue
            if check.public.group != check.private.group:
                raise CalibrationFitError("FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION")
            if (
                check.private.group
                and check.private.group not in PUBLIC_NATIONALITY
                and check.public.group in PUBLIC_NATIONALITY
            ):
                raise CalibrationFitError("FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION")
        public_groups = {
            anchor.group
            for anchor in selection.anchors
            if anchor.measure == "nationality_share" and anchor.origin == "public"
        }
        if (
            public_groups
            and public_groups <= PUBLIC_NATIONALITY
            and further is not None
        ):
            if type(further.nationality) is FurtherTable:
                held = {
                    row.get("grp") or row.get("category") or row.get("group")
                    for row in further.nationality.rows
                }
                extra = {
                    item for item in held if item and item not in PUBLIC_NATIONALITY
                }
                if extra and any(
                    check.public.measure == "nationality_share"
                    for check in selection.checks
                ):
                    raise CalibrationFitError("FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION")
    if public_rows is None:
        return
    for row in public_rows:
        group = row.get("nationality_group") or row.get("nationality")
        if type(group) is str and group and group not in PUBLIC_NATIONALITY:
            if any(key in row for key in ("share", "nationality_share")):
                raise CalibrationFitError("FIT_UNSUPPORTED_NATIONALITY_SUBDIVISION")


def _require_one_run(
    selection: Selection | None,
    further: FurtherInputs | None,
    stock: StockResult | None,
    register: RegisterInputs | None,
    pay: PayResult | None,
) -> None:
    if stock is not None and pay is not None:
        _require_pay_stock(stock, pay)
    if stock is not None and register is not None:
        _require_register_stock(stock, register)
    if selection is not None and further is not None:
        _require_further_checks(selection, further)


def _digest(value: object) -> str:
    if type(value) is not str or len(value) != SHA256_HEX_LENGTH:
        raise CalibrationFitError("FIT_INPUT")
    return value


def _require_pay_stock(stock: StockResult, pay: PayResult) -> None:
    tables = stock.sidecar.get("tables")
    hashes = pay.metadata.get("input_hashes")
    if not isinstance(tables, Mapping) or not isinstance(hashes, Mapping):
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
