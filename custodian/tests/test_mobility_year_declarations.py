"""F19 and X1 declarations, using invented visitor inputs only."""

from dataclasses import FrozenInstanceError, asdict, fields, replace
from fractions import Fraction
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.visitor_fixtures import (
    HEALTH_SOURCE,
    MONTH_NAMES,
    MUSEUM_SOURCE,
    chain_for,
    health_raw,
    lineage,
    museum_raw,
    write_manifest,
)
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.mobility.models import MobilityRefusal, SourceChain
from eii_custodian.mobility.visitors import (
    HealthZones,
    MonthShape,
    health_visits_by_zone,
    load_scorecard,
    month_shape,
    simulated_month_shape,
)
from eii_custodian.mobility.year_declarations import (
    HealthPresenceDeclaration,
    VisitorMonthDeclaration,
    declare_health_presence,
    declare_visitor_month_shape,
    health_presence_outcome,
    visitor_month_outcome,
)
from eii_custodian.worldgen.calibration import fit

YEARS = (2031, 2032, 2033)
SIMULATED_YEAR = 2025
VISITOR_FIELDS = (
    "name",
    "source_id",
    "publisher",
    "dataset",
    "licence",
    "retrieval_date",
    "sha256",
    "digests",
    "years",
    "year",
    "method",
    "version",
    "numerator",
    "denominator",
    "population",
    "units",
    "estimator",
)
HEALTH_FIELDS = (
    "name",
    "source_id",
    "publisher",
    "dataset",
    "licence",
    "retrieval_date",
    "sha256",
    "digests",
    "period",
    "method",
    "version",
    "numerator",
    "comparison",
    "denominator",
    "population",
    "zone_count",
    "units",
    "estimator",
)


@pytest.fixture(scope="module")
def visitor_input(tmp_path_factory) -> tuple[MonthShape, SourceChain]:
    rows = []
    raw = museum_raw()
    # Extend the helper's complete invented 2032 to a third complete year.
    raw.extend({**row, "year": "2033"} for row in tuple(raw) if row["year"] == "2032")
    for row in raw:
        rows.append(
            {
                **lineage(MUSEUM_SOURCE),
                "venue_key": "venue:visits_museum:1"
                if row["museum"] == "SYN Hall"
                else "venue:visits_museum:2",
                "venue_kind": "museum_or_exhibition",
                "indicator": "visitors",
                "period": f"{row['year']}-{MONTH_NAMES.index(str(row['month'])) + 1:02d}",
                "value": int(str(row["number"])),
            }
        )
    chain = replace(
        chain_for(tuple(rows), MUSEUM_SOURCE), dataset="Invented museum months"
    )
    manifest = tmp_path_factory.mktemp("invented-months") / "manifest.yaml"
    write_manifest(manifest, years=YEARS)
    return month_shape(rows, chain, manifest), chain


@pytest.fixture(scope="module")
def health_input() -> tuple[HealthZones, SourceChain]:
    codes = {"SYN-A": "1", "SYN-B": "2", "SYN-C": "3"}
    rows = tuple(
        {
            **lineage(HEALTH_SOURCE),
            "venue_key": f"venue:visits_phcc:{codes[str(row['health_center_code'])]}",
            "venue_kind": "health_centre",
            "indicator": "patient_visits",
            "period": row["year"],
            "value": row["number_of_patient_visits"],
        }
        for row in health_raw()
    )
    chain = replace(chain_for(rows, HEALTH_SOURCE), dataset="Invented patient visits")
    mapping = tuple(
        {
            "venue_key": f"venue:visits_phcc:{index}",
            "zone": zone,
            "reviewer_role": "reviewer",
            "reviewed_on": "2026-01-02",
        }
        for index, zone in enumerate(("zone-alpha", "zone-beta", "zone-gamma"), 1)
    )
    return health_visits_by_zone(rows, chain, mapping), chain


def _roster(check_id: str) -> dict:
    path = (
        repository_root(Path(__file__))
        / "custodian/worldgen/calibration_fit_roster.yaml"
    )
    document = yaml.safe_load(path.read_text(encoding="utf-8"))
    return next(row for row in document["checks"] if row["check_id"] == check_id)


def _assert_source(declaration, chain: SourceChain) -> None:
    for name in (
        "source_id",
        "publisher",
        "dataset",
        "licence",
        "retrieval_date",
        "sha256",
    ):
        assert getattr(declaration, name) == getattr(chain, name)


def test_visitor_declaration_words_and_lineage(visitor_input) -> None:
    shape, chain = visitor_input
    declaration = declare_visitor_month_shape(shape, chain, YEARS, SIMULATED_YEAR)
    row = _roster("F19")
    assert type(declaration) is VisitorMonthDeclaration
    assert declaration.name == "inputs.visitor_month_shape"
    assert row["required_declaration"][0] == declaration.name
    _assert_source(declaration, chain)
    assert declaration.digests == shape.digests
    assert declaration.years == YEARS
    assert declaration.year == SIMULATED_YEAR
    for name in ("method", "version", "denominator", "units", "estimator"):
        assert getattr(declaration, name) == row[name]
    assert declaration.numerator == "visits of the month, summed over venues"
    assert declaration.population == (
        "public visits of the complete years, each year a row of twelve shares; "
        "simulated visitor presence by month of the simulated year"
    )
    assert visitor_month_outcome(declaration) == "MISSING_TOLERANCE"
    with pytest.raises(FrozenInstanceError):
        declaration.year = 2030


def test_health_declaration_words_and_lineage(health_input) -> None:
    health, chain = health_input
    declaration = declare_health_presence(health, chain)
    row = _roster("X1")
    assert type(declaration) is HealthPresenceDeclaration
    assert declaration.name == "inputs.health_presence_pairs"
    assert row["required_declaration"][0] == declaration.name
    _assert_source(declaration, chain)
    assert declaration.digests == health.digests
    assert declaration.period == health.period == "2024"
    assert declaration.zone_count == len(health.totals)
    for name in ("method", "version", "denominator", "units", "estimator"):
        assert getattr(declaration, name) == row[name]
    assert declaration.numerator == "patient visits of the latest year summed by zone"
    assert (
        declaration.comparison
        == "simulated annual mean presence of the same zone and period"
    )
    assert declaration.population == "zones that hold a centre"
    assert health_presence_outcome(declaration) == "MISSING_TOLERANCE"
    with pytest.raises(FrozenInstanceError):
        declaration.zone_count = 0


def test_field_inventory_is_exhaustive() -> None:
    assert (
        tuple(field.name for field in fields(VisitorMonthDeclaration)) == VISITOR_FIELDS
    )
    assert (
        tuple(field.name for field in fields(HealthPresenceDeclaration))
        == HEALTH_FIELDS
    )


@pytest.mark.parametrize("name", VISITOR_FIELDS)
def test_each_visitor_field_is_required(visitor_input, name: str) -> None:
    declaration = declare_visitor_month_shape(*visitor_input, YEARS, SIMULATED_YEAR)
    value = getattr(declaration, name)
    empty = () if isinstance(value, tuple) else 0 if isinstance(value, int) else ""
    assert (
        visitor_month_outcome(replace(declaration, **{name: empty}))
        == "MISSING_DECLARATIONS"
    )


@pytest.mark.parametrize("name", HEALTH_FIELDS)
def test_each_health_field_is_required(health_input, name: str) -> None:
    declaration = declare_health_presence(*health_input)
    value = getattr(declaration, name)
    empty = () if isinstance(value, tuple) else 0 if isinstance(value, int) else ""
    assert (
        health_presence_outcome(replace(declaration, **{name: empty}))
        == "MISSING_DECLARATIONS"
    )


@pytest.mark.parametrize("value", [None, {}, "", object()])
def test_wrong_outcome_types_are_missing(value) -> None:
    assert visitor_month_outcome(value) == "MISSING_DECLARATIONS"
    assert health_presence_outcome(value) == "MISSING_DECLARATIONS"


def test_other_declaration_type_is_missing(visitor_input, health_input) -> None:
    visitor = declare_visitor_month_shape(*visitor_input, YEARS, SIMULATED_YEAR)
    health = declare_health_presence(*health_input)
    assert visitor_month_outcome(health) == "MISSING_DECLARATIONS"
    assert health_presence_outcome(visitor) == "MISSING_DECLARATIONS"


@pytest.mark.parametrize("name", ["name", "source_id"])
def test_wrong_visitor_identity_is_spec_missing(visitor_input, name: str) -> None:
    declaration = declare_visitor_month_shape(*visitor_input, YEARS, SIMULATED_YEAR)
    assert (
        visitor_month_outcome(replace(declaration, **{name: "wrong"}))
        == "FIT_SPEC_MISSING"
    )


@pytest.mark.parametrize("name", ["name", "source_id"])
def test_wrong_health_identity_is_spec_missing(health_input, name: str) -> None:
    declaration = declare_health_presence(*health_input)
    assert (
        health_presence_outcome(replace(declaration, **{name: "wrong"}))
        == "FIT_SPEC_MISSING"
    )


@pytest.mark.parametrize(
    "years, expected",
    [
        ((2031, 2032), "UNSUPPORTED_COVERAGE"),
        (YEARS, "MISSING_TOLERANCE"),
    ],
)
def test_year_coverage_never_passes(visitor_input, years, expected: str) -> None:
    declaration = declare_visitor_month_shape(*visitor_input, years, SIMULATED_YEAR)
    assert visitor_month_outcome(declaration) == expected


def test_single_health_zone_has_no_invented_minimum(health_input) -> None:
    health, chain = health_input
    declaration = declare_health_presence(
        replace(health, totals=health.totals[:1]), chain
    )
    assert declaration.zone_count == 1
    assert health_presence_outcome(declaration) == "MISSING_TOLERANCE"


@pytest.mark.parametrize("position", [0, 1])
def test_visitor_wrong_type_is_refused(visitor_input, position: int) -> None:
    arguments = [*visitor_input, YEARS, SIMULATED_YEAR]
    arguments[position] = None
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        declare_visitor_month_shape(*arguments)


@pytest.mark.parametrize("position", [0, 1])
def test_health_wrong_type_is_refused(health_input, position: int) -> None:
    arguments = list(health_input)
    arguments[position] = None
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        declare_health_presence(*arguments)


def test_simulated_shape_is_refused(visitor_input, tmp_path: Path) -> None:
    shape, chain = visitor_input
    manifest = tmp_path / "simulated.yaml"
    write_manifest(manifest, years=YEARS)
    card = load_scorecard(
        repository_root(Path(__file__)) / "custodian/mobility/scorecard.yaml"
    )
    simulated = simulated_month_shape(
        {season: Fraction(1) for season in ("regular", "summer", "ramadan")},
        manifest,
        card,
    )
    # Keep the chain binding valid so only the provenance guard can refuse.
    simulated = replace(simulated, digests=shape.digests)
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        declare_visitor_month_shape(simulated, chain, YEARS, SIMULATED_YEAR)


def test_visitor_changed_chain_digest_is_refused(visitor_input) -> None:
    shape, chain = visitor_input
    with pytest.raises(MobilityRefusal, match=r"^source_hash$"):
        declare_visitor_month_shape(
            shape, replace(chain, sha256="cd" * 32), YEARS, SIMULATED_YEAR
        )


def test_health_changed_chain_digest_is_refused(health_input) -> None:
    health, chain = health_input
    with pytest.raises(MobilityRefusal, match=r"^source_hash$"):
        declare_health_presence(health, replace(chain, sha256="cd" * 32))


@pytest.mark.parametrize(
    "years",
    [
        (),
        (2031, 2031, 2032),
        (2032, 2031, 2033),
        ("2031", 2032, 2033),
        (2031.0, 2032, 2033),
        (True, 2032, 2033),
        (0, 2032, 2033),
        (-1, 2032, 2033),
        [2031, 2032, 2033],
        (2025, 2031, 2032),
    ],
)
def test_invalid_complete_years_are_refused(visitor_input, years) -> None:
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        declare_visitor_month_shape(*visitor_input, years, SIMULATED_YEAR)


@pytest.mark.parametrize("year", [None, "2025", 2025.0, True, 0, -1])
def test_invalid_simulated_year_is_refused(visitor_input, year) -> None:
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        declare_visitor_month_shape(*visitor_input, YEARS, year)


def test_health_no_zones_is_refused(health_input) -> None:
    health, chain = health_input
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        declare_health_presence(replace(health, totals=()), chain)


@pytest.mark.parametrize("position", [0, 1])
def test_visitor_impostor_type_is_refused(visitor_input, position: int) -> None:
    arguments = [*visitor_input, YEARS, SIMULATED_YEAR]
    value = arguments[position]
    other_type = type("InventedImpostor", (type(value),), {})
    arguments[position] = other_type(
        **{field.name: getattr(value, field.name) for field in fields(value)}
    )
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        declare_visitor_month_shape(*arguments)


@pytest.mark.parametrize("position", [0, 1])
def test_health_impostor_type_is_refused(health_input, position: int) -> None:
    arguments = list(health_input)
    value = arguments[position]
    other_type = type("InventedImpostor", (type(value),), {})
    arguments[position] = other_type(
        **{field.name: getattr(value, field.name) for field in fields(value)}
    )
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        declare_health_presence(*arguments)


def test_impostor_declarations_are_missing(visitor_input, health_input) -> None:
    for declaration, outcome in (
        (
            declare_visitor_month_shape(*visitor_input, YEARS, SIMULATED_YEAR),
            visitor_month_outcome,
        ),
        (declare_health_presence(*health_input), health_presence_outcome),
    ):
        other_type = type("InventedImpostor", (type(declaration),), {})
        impostor = other_type(**asdict(declaration))
        assert outcome(impostor) == "MISSING_DECLARATIONS"


def test_health_text_and_serialization_have_no_zone_or_visits(health_input) -> None:
    health, chain = health_input
    declaration = declare_health_presence(health, chain)
    text = repr(declaration)
    for zone, visits in health.totals:
        assert zone not in text
        assert f"Fraction({visits.numerator}, {visits.denominator})" not in text
    assert "totals" not in asdict(declaration)
    # Metadata and count stay identical when only labels/observations change.
    changed = replace(
        health,
        totals=tuple(
            (f"invented-zone-{i}", Fraction(871 + i)) for i in range(len(health.totals))
        ),
    )
    assert declare_health_presence(changed, chain) == declaration


@given(
    st.lists(
        st.integers(min_value=2100, max_value=2500),
        unique=True,
        min_size=1,
        max_size=12,
    )
)
def test_generated_years_preserve_identity_and_never_pass(visitor_input, years) -> None:
    years = tuple(sorted(years))
    declaration = declare_visitor_month_shape(*visitor_input, years, SIMULATED_YEAR)
    assert declaration.years == years
    assert visitor_month_outcome(declaration) in {
        "UNSUPPORTED_COVERAGE",
        "MISSING_TOLERANCE",
    }


@given(st.integers(min_value=1, max_value=20))
def test_generated_zone_counts_keep_gap_without_values(
    health_input, count: int
) -> None:
    health, chain = health_input
    changed = replace(
        health,
        totals=tuple((f"invented-only-{i}", Fraction(989 + i)) for i in range(count)),
    )
    declaration = declare_health_presence(changed, chain)
    assert declaration.zone_count == count
    assert "invented-only" not in repr(declaration)
    assert health_presence_outcome(declaration) == "MISSING_TOLERANCE"


@pytest.fixture(scope="module")
def declared(visitor_input, health_input) -> dict[str, object]:
    return {
        "visitor_months": declare_visitor_month_shape(
            *visitor_input, YEARS, SIMULATED_YEAR
        ),
        "health_presence": declare_health_presence(*health_input),
    }


ROWS = {"visitor_months": "F19", "health_presence": "X1"}


def _summary(plan, **handed):
    grant = fit.SandboxGrant(frozenset({"invented"}), "invented")
    return fit.evaluate_fit(
        plan,
        fit.FitInputs(**handed),
        grant=grant,
        needed_mounts=grant.mounts,
        needed_role=grant.role,
    )


def test_the_fit_reads_both_declarations_and_passes_neither(declared) -> None:
    summary = _summary(fit.prepare_fit(fit.load_roster(), **declared), **declared)
    gaps = {row.check_id: row.gap_reason for row in summary.gaps}
    assert {gaps[check] for check in ROWS.values()} == {"MISSING_TOLERANCE"}
    assert not {row.check_id for row in summary.checks} & set(ROWS.values())


@pytest.mark.parametrize("name", ROWS)
@pytest.mark.parametrize("word", ["method", "denominator", "population"])
def test_the_fit_names_a_declaration_with_an_empty_word(declared, name, word) -> None:
    """Each of the two rows alone; the other one keeps its own answer."""
    short = {**declared, name: replace(declared[name], **{word: ""})}
    summary = _summary(fit.prepare_fit(fit.load_roster(), **short), **short)
    gaps = {row.check_id: row.gap_reason for row in summary.gaps}
    assert {check: gaps[check] for check in ROWS.values()} == {
        check: "MISSING_DECLARATIONS" if key == name else "MISSING_TOLERANCE"
        for key, check in ROWS.items()
    }


@pytest.mark.parametrize("name", ROWS)
def test_the_fit_takes_the_declaration_of_the_plan_alone(declared, name) -> None:
    plan = fit.prepare_fit(fit.load_roster(), **declared)
    late = replace(declared[name], method="late")
    for other in (late, None):
        with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
            _summary(plan, **{**declared, name: other})
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        _summary(fit.prepare_fit(fit.load_roster()), **{name: declared[name]})


@pytest.mark.parametrize("name", ROWS)
def test_the_plan_takes_the_right_type_alone(declared, name) -> None:
    (other,) = set(ROWS) - {name}
    for wrong in (True, declared[other]):
        with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
            fit.prepare_fit(fit.load_roster(), **{name: wrong})
