"""Written declarations of the seven pay checks of the fit.

Each sentence follows document 05, decision 0051 or decision 0062. No pay
amount, target or tolerance number is written here. Fit acceptance stays
with S4-T12.
"""

from dataclasses import dataclass, fields

from eii_custodian.worldgen.employment.inputs import WorldRefusal

VERSION = "s4t03.paychecks.v1"
PAY_CHECK_IDS = ("F9", "F10", "F11", "F12", "F13", "SPREAD", "MEANS")


@dataclass(frozen=True, repr=False)
class PayCheckDeclaration:
    """One pay check: method, denominator and population, with no pay value."""

    check_id: str
    method: str
    version: str
    numerator: str
    denominator: str
    population: str
    period: str
    units: str
    estimator: str
    eligibility: str
    comparison: str
    tolerance_ref: str

    def __post_init__(self) -> None:
        for field in fields(self):
            value = getattr(self, field.name)
            if type(value) is not str or not value or value.strip() != value:
                raise WorldRefusal("FIT_SPEC_MISSING")


def _row(
    check_id: str,
    method: str,
    numerator: str,
    denominator: str,
    population: str,
    period: str,
    units: str,
    estimator: str,
    eligibility: str,
    comparison: str,
    tolerance_ref: str,
) -> PayCheckDeclaration:
    return PayCheckDeclaration(
        check_id=check_id,
        method=method,
        version=VERSION,
        numerator=numerator,
        denominator=denominator,
        population=population,
        period=period,
        units=units,
        estimator=estimator,
        eligibility=eligibility,
        comparison=comparison,
        tolerance_ref=tolerance_ref,
    )


def declare_pay_checks() -> tuple[PayCheckDeclaration, ...]:
    """Return the seven declarations in their closed order."""
    return (
        _row(
            "F9",
            "document05.section9",
            (
                "wage records on which net is not equal to basic plus "
                "allowances plus overtime minus deductions"
            ),
            "every wage record of a covered private spell in the declared period",
            "covered_private",
            "2025-12",
            "records",
            "fixed_pack",
            (
                "every wage record of the covered private stock; a person "
                "outside that stock has no wage record of this check; a "
                "zero-pay month is still a wage record and the identity still holds"
            ),
            (
                "exact: the check passes only when net equals basic plus "
                "allowances plus overtime minus deductions on every record "
                "of the denominator"
            ),
            "document05.section9.F9",
        ),
        _row(
            "F10",
            "document05.section9",
            (
                "non-zero-pay records whose basic is below the named minimum, "
                "and family-housing records, including the classes unknown and "
                "institution, whose allowances are below the named housing-and-food floor"
            ),
            "every non-zero-pay wage record of a covered private spell in the declared period",
            "covered_private",
            "2025-12",
            "records",
            "fixed_pack",
            (
                "a zero-pay month is out of this floor check; labour-accommodation "
                "workers are treated as provided with housing and food, so the "
                "allowance floor is not applied to them; the two floor amounts "
                "are read from their named keys and are not written here"
            ),
            (
                "exact: the check passes only when no record of the denominator "
                "misses a floor that applies to it"
            ),
            "document05.section9.F10",
        ),
        _row(
            "F11",
            "document05.section9",
            "sum of the monthly wages of covered private workers over the months of the reference year",
            "covered worker-months of those same months",
            "covered_private",
            "2025_months_anchor_2023",
            "QAR/month",
            "fixed_pack",
            (
                "a worker of the covered private stock is in; a worker outside "
                "that stock is out; the documents leave open whether a month "
                "without pay counts in this mean; the months are "
                "the months of the reference year, not the Public anchor year; "
                "the documents leave open whether this monthly wage is basic or net"
            ),
            (
                "the covered mean monthly wage, the numerator divided by the "
                "denominator, against the named Public private-sector mean, "
                "within the tolerance named by tolerance_ref; the Public figure is monthly"
            ),
            "document05.section9.F11",
        ),
        _row(
            "F12",
            "document05.section9",
            "the covered mean of each occupation, taken only to order the occupations",
            "the covered workers of that occupation",
            "covered_private",
            "2025-12",
            "order of occupation means",
            "strict_occupation_mean_order",
            (
                "covered private workers; a worker outside the covered stock is "
                "out; the documents leave open whether a month without pay "
                "counts in this mean and whether the occupation means are "
                "basic or net"
            ),
            (
                "identical order of the covered occupation means with the named "
                "Public occupation means; this check compares order and no level"
            ),
            "document05.section9.F12",
        ),
        _row(
            "F13",
            "document05.section9",
            "sum of the annual pay of covered private workers of restaurant activity ISIC 5610",
            "those same covered restaurant workers",
            "covered_private",
            "annual_anchor_2022",
            "QAR/year",
            "fixed_pack",
            (
                "covered private workers whose employer activity is restaurant "
                "ISIC 5610; a worker of another activity is out; a worker outside "
                "the covered stock is out; the documents leave open whether a "
                "month without pay counts in this mean, "
                "how annual pay is formed from the monthly "
                "records and which world year is the annual figure"
            ),
            (
                "the restaurant mean annual pay, the numerator divided by the "
                "denominator, against the named Public annual restaurant figure, "
                "within the tolerance named by tolerance_ref; this figure is "
                "annual and is never treated as monthly"
            ),
            "document05.section9.F13",
        ),
        _row(
            "SPREAD",
            "decision0062.value4",
            (
                "the Hyndman-Fan type 7 percentile of the final values of one "
                "basis, basic or net, in one spread group"
            ),
            (
                "the declared value of the owner's series at the same percentile, "
                "the same basis and the same group"
            ),
            (
                "covered jobs of each nonempty spread group of occupation group, "
                "actual activity and world band"
            ),
            "2025-12",
            "QAR/month",
            "hyndman_fan_type7",
            (
                "basic and net apart; every spread group with at least one job; "
                "a group with no job has no SPREAD row"
            ),
            (
                "each declared percentile is compared by the ratio of the "
                "estimated percentile divided by the declared percentile; basic "
                "and net are never one series"
            ),
            "fit.salary_spread.tolerance",
        ),
        _row(
            "MEANS",
            "decision0062.value5",
            (
                "the remeasured final covered synthetic mean of the admitted "
                "Public monthly mean, on the same basis, population and period"
            ),
            "the admitted Public monthly mean of the same basis, population and period",
            "covered workers of the admitted Public mean's own population",
            "the admitted Public mean's own period",
            "QAR/month",
            "remeasured_final_mean",
            (
                "only a Public monthly mean admitted with confirmed basis, "
                "population, period and category; an annual figure is never "
                "compared as monthly; a worker outside the covered stock is out; "
                "the documents leave open whether a month without pay counts in "
                "this mean"
            ),
            (
                "the remeasured covered mean against the Public monthly mean, "
                "within the tolerance named by tolerance_ref"
            ),
            "fit.public_mean.tolerance",
        ),
    )
