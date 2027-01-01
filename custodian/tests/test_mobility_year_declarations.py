"""F19, F20 and X1 declarations, using invented visitor inputs only."""

from dataclasses import FrozenInstanceError, asdict, fields, replace
from fractions import Fraction
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.visitor_fixtures import (
    HEALTH_SOURCE,
    HOTEL_SOURCE,
    MONTH_NAMES,
    MUSEUM_SOURCE,
    chain_for,
    frame_for,
    health_raw,
    hotel_rows,
    lineage,
    museum_raw,
    occupancy_chain,
    places_for,
    write_manifest,
)
from hypothesis import given
from hypothesis import strategies as st

from eii_custodian.mobility.models import S1_UNWRITTEN, MobilityRefusal, SourceChain
from eii_custodian.mobility.visitors import (
    HealthZones,
    MonthShape,
    VisitorLevels,
    health_visits_by_zone,
    load_scorecard,
    month_shape,
    simulated_month_shape,
    visitor_levels,
)
from eii_custodian.mobility.year_declarations import (
    HealthPresenceDeclaration,
    MunicipalShareDeclaration,
    VisitorMonthDeclaration,
    declare_health_presence,
    declare_municipal_shares,
    declare_visitor_month_shape,
    health_presence_outcome,
    municipal_share_outcome,
    visitor_month_outcome,
)
from eii_custodian.worldgen.calibration import fit
from eii_custodian.worldgen.employment.constants import FIT_MIN_SHAPE_ROWS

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
    "population_rule",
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
    "population_rule",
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


def _visitor_outcome(declaration: object) -> str:
    """The outcome with the smallest number of years that the fit itself holds."""
    return visitor_month_outcome(declaration, minimum_years=FIT_MIN_SHAPE_ROWS)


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
    assert declaration.population_rule == row["population"]
    assert declaration.numerator == "visits of the month, summed over venues"
    assert declaration.population == (
        "public visits of the complete years, each year a row of twelve shares; "
        "simulated visitor presence by month of the simulated year"
    )
    assert _visitor_outcome(declaration) == "MISSING_INPUT"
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
    assert declaration.population_rule == row["population"]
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
        _visitor_outcome(replace(declaration, **{name: empty}))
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
    assert _visitor_outcome(value) == "MISSING_DECLARATIONS"
    assert health_presence_outcome(value) == "MISSING_DECLARATIONS"


def test_other_declaration_type_is_missing(visitor_input, health_input) -> None:
    visitor = declare_visitor_month_shape(*visitor_input, YEARS, SIMULATED_YEAR)
    health = declare_health_presence(*health_input)
    assert _visitor_outcome(health) == "MISSING_DECLARATIONS"
    assert health_presence_outcome(visitor) == "MISSING_DECLARATIONS"


@pytest.mark.parametrize("name", ["name", "source_id", "population_rule"])
def test_wrong_visitor_identity_is_spec_missing(visitor_input, name: str) -> None:
    declaration = declare_visitor_month_shape(*visitor_input, YEARS, SIMULATED_YEAR)
    assert (
        _visitor_outcome(replace(declaration, **{name: "wrong"})) == "FIT_SPEC_MISSING"
    )


@pytest.mark.parametrize("name", ["name", "source_id", "population_rule"])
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
        (YEARS, "MISSING_INPUT"),
    ],
)
def test_year_coverage_never_passes(visitor_input, years, expected: str) -> None:
    declaration = declare_visitor_month_shape(*visitor_input, years, SIMULATED_YEAR)
    assert _visitor_outcome(declaration) == expected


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
            _visitor_outcome,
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
    assert _visitor_outcome(declaration) in {
        "UNSUPPORTED_COVERAGE",
        "MISSING_INPUT",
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
# What each check still lacks once its declaration is sound: decision 0332 wrote
# the number of F19, and nobody has written a number for X1.
LACKS = {"F19": "MISSING_INPUT", "X1": "MISSING_TOLERANCE"}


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
    assert {check: gaps.get(check) for check in ROWS.values()} == LACKS
    assert not {row.check_id for row in summary.checks} & set(ROWS.values())


@pytest.mark.parametrize(
    ("years", "expected"),
    [(YEARS[:2], "UNSUPPORTED_COVERAGE"), (YEARS, "MISSING_INPUT")],
)
def test_the_fit_asks_for_its_own_smallest_number_of_years(
    visitor_input, years, expected
) -> None:
    handed = {
        "visitor_months": declare_visitor_month_shape(
            *visitor_input, years, SIMULATED_YEAR
        )
    }
    summary = _summary(fit.prepare_fit(fit.load_roster(), **handed), **handed)
    gaps = {row.check_id: row.gap_reason for row in summary.gaps}
    assert gaps.get("F19") == expected


@pytest.mark.parametrize("name", ROWS)
@pytest.mark.parametrize("word", ["method", "denominator", "population"])
def test_the_fit_names_a_declaration_with_an_empty_word(declared, name, word) -> None:
    """Each of the two rows alone; the other one keeps its own answer."""
    short = {**declared, name: replace(declared[name], **{word: ""})}
    summary = _summary(fit.prepare_fit(fit.load_roster(), **short), **short)
    gaps = {row.check_id: row.gap_reason for row in summary.gaps}
    assert {check: gaps.get(check) for check in ROWS.values()} == {
        check: "MISSING_DECLARATIONS" if key == name else LACKS[check]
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


MUNICIPAL_FIELDS = (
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
    "population_rule",
    "municipality_count",
    "units",
    "estimator",
)


@pytest.fixture(scope="module")
def municipal_input(tmp_path_factory) -> tuple[VisitorLevels, SourceChain]:
    manifest = tmp_path_factory.mktemp("invented-municipal") / "manifest.yaml"
    write_manifest(manifest, years=YEARS)
    chain = chain_for(hotel_rows(), HOTEL_SOURCE)
    levels = visitor_levels(
        chain,
        occupancy_chain("1/3"),
        manifest,
        frame_for(),
        places_for(),
        refused_keys=S1_UNWRITTEN
        - {
            "mob.rooms_per_hotel_facility",
            "mob.guests_per_occupied_room",
        },
        venue_keys=frozenset(),
    )
    return levels, chain


def test_municipal_declaration_words_and_lineage(municipal_input) -> None:
    levels, chain = municipal_input
    declaration = declare_municipal_shares(levels, chain, "2024")
    row = _roster("F20")
    assert type(declaration) is MunicipalShareDeclaration
    assert declaration.name == row["required_declaration"][0]
    _assert_source(declaration, chain)
    assert declaration.digests == levels.digests
    assert declaration.period == "2024"
    for name in ("method", "version", "denominator", "units", "estimator"):
        assert getattr(declaration, name) == row[name]
    assert declaration.population_rule == row["population"]
    assert declaration.numerator == (
        "hotel and hotel-apartment facilities in each municipality"
    )
    assert declaration.comparison == (
        "simulated mean daily visitors in each municipality, summed over allocated cells"
    )
    assert declaration.population == (
        "municipalities in the level allocation, including those without lodging "
        "places that use all their public places; both shares use only this same "
        "set, with public facilities and simulated visitors each summed over it"
    )
    assert declaration.municipality_count == len(levels.supply_shares) == 3
    # The fallback municipality remains in both denominators.
    assert levels.fallback_codes == ("muni-east",)
    assert "muni-east" in dict(levels.supply_shares)
    assert "muni-east" in dict(levels.simulated_shares)
    assert municipal_share_outcome(declaration) == "MISSING_INPUT"
    with pytest.raises(FrozenInstanceError):
        declaration.period = "2023"


def test_municipal_field_inventory_is_exhaustive() -> None:
    assert (
        tuple(field.name for field in fields(MunicipalShareDeclaration))
        == MUNICIPAL_FIELDS
    )


@pytest.mark.parametrize("name", MUNICIPAL_FIELDS)
def test_each_municipal_field_is_required(municipal_input, name) -> None:
    declaration = declare_municipal_shares(*municipal_input, "2024")
    value = getattr(declaration, name)
    empty = () if isinstance(value, tuple) else 0 if isinstance(value, int) else ""
    assert (
        municipal_share_outcome(replace(declaration, **{name: empty}))
        == "MISSING_DECLARATIONS"
    )


@pytest.mark.parametrize("value", [None, {}, "", object()])
def test_wrong_municipal_outcome_type_is_missing(value) -> None:
    assert municipal_share_outcome(value) == "MISSING_DECLARATIONS"


@pytest.mark.parametrize("name", ["name", "source_id", "population_rule"])
def test_wrong_municipal_identity_is_spec_missing(municipal_input, name) -> None:
    declaration = declare_municipal_shares(*municipal_input, "2024")
    assert (
        municipal_share_outcome(replace(declaration, **{name: "wrong"}))
        == "FIT_SPEC_MISSING"
    )


@pytest.mark.parametrize("position", [0, 1, 2])
@pytest.mark.parametrize("wrong", [None, True, {}, 2024])
def test_municipal_wrong_type_is_refused(municipal_input, position, wrong) -> None:
    arguments = [*municipal_input, "2024"]
    arguments[position] = wrong
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        declare_municipal_shares(*arguments)


@pytest.mark.parametrize("position", [0, 1])
def test_municipal_impostor_type_is_refused(municipal_input, position) -> None:
    arguments = [*municipal_input, "2024"]
    value = arguments[position]
    other_type = type("InventedImpostor", (type(value),), {})
    arguments[position] = other_type(**vars(value))
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        declare_municipal_shares(*arguments)


def test_municipal_changed_chain_digest_is_refused(municipal_input) -> None:
    levels, chain = municipal_input
    with pytest.raises(MobilityRefusal, match=r"^source_hash$"):
        declare_municipal_shares(levels, replace(chain, sha256="cd" * 32), "2024")


def test_municipal_no_municipalities_is_refused(municipal_input) -> None:
    levels, chain = municipal_input
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        declare_municipal_shares(
            replace(levels, supply_shares=(), simulated_shares=()), chain, "2024"
        )


@pytest.mark.parametrize("side", ["supply_shares", "simulated_shares"])
@pytest.mark.parametrize("change", ["short", "renamed", "reordered"])
def test_municipal_different_lists_are_refused(municipal_input, side, change) -> None:
    levels, chain = municipal_input
    original = getattr(levels, side)
    different = {
        "short": original[:-1],
        "renamed": (("invented-different", original[0][1]), *original[1:]),
        "reordered": original[::-1],
    }[change]
    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        declare_municipal_shares(replace(levels, **{side: different}), chain, "2024")


@pytest.mark.parametrize(
    "period", ["", "2024-01", "2024-01-01", "annual", "202", "20245"]
)
def test_municipal_nonannual_period_is_refused(municipal_input, period) -> None:
    with pytest.raises(MobilityRefusal, match=r"^not_annual$"):
        declare_municipal_shares(*municipal_input, period)


def test_municipal_period_impostor_is_refused(municipal_input) -> None:
    class InventedPeriod(str):
        pass

    with pytest.raises(MobilityRefusal, match=r"^missing_calibration$"):
        declare_municipal_shares(*municipal_input, InventedPeriod("2024"))


def test_municipal_text_has_no_codes_or_shares(municipal_input) -> None:
    levels, chain = municipal_input
    declaration = declare_municipal_shares(levels, chain, "2024")
    text = repr(declaration)
    for code, share in (*levels.supply_shares, *levels.simulated_shares):
        assert code not in text
        assert repr(share) not in text
    assert (
        not {"supply_shares", "simulated_shares", "payload", "fallback_codes"}
        & asdict(declaration).keys()
    )
    changed = replace(
        levels,
        supply_shares=tuple(
            (f"invented-{i}", Fraction(700 + i, 997)) for i in range(3)
        ),
        simulated_shares=tuple(
            (f"invented-{i}", Fraction(900 + i, 991)) for i in range(3)
        ),
    )
    assert declare_municipal_shares(changed, chain, "2024") == declaration


@given(st.integers(min_value=1, max_value=20))
def test_generated_municipality_counts_never_pass(municipal_input, count) -> None:
    levels, chain = municipal_input
    shares = tuple((f"invented-only-{i}", Fraction(1, count)) for i in range(count))
    declaration = declare_municipal_shares(
        replace(levels, supply_shares=shares, simulated_shares=shares), chain, "2024"
    )
    assert declaration.municipality_count == count
    assert "invented-only" not in repr(declaration)
    assert municipal_share_outcome(declaration) == "MISSING_INPUT"


@pytest.fixture(scope="module")
def municipal_declaration(municipal_input):
    return declare_municipal_shares(*municipal_input, "2024")


@pytest.mark.parametrize("fixed", [False, True])
def test_the_fit_reads_municipal_declaration_as_one_gap(
    municipal_declaration, fixed
) -> None:
    roster = fit.load_roster()
    entry = next(row for row in roster if row.check_id == "F20")
    handed = {"visitor_municipal_shares": municipal_declaration}
    if fixed:
        handed["fixed"] = (
            fit.FixedEvidence("F20", (Fraction(1),), (Fraction(1),), declaration=entry),
        )
    summary = _summary(
        fit.prepare_fit(roster, visitor_municipal_shares=municipal_declaration),
        **handed,
    )
    assert [row for row in summary.gaps if row.check_id == "F20"] == [
        fit.FitGapRow("F20", "MISSING_INPUT")
    ]
    assert "F20" not in {row.check_id for row in summary.checks}


def test_the_fit_reads_each_empty_municipal_word(municipal_declaration) -> None:
    short = replace(municipal_declaration, denominator="")
    summary = _summary(
        fit.prepare_fit(fit.load_roster(), visitor_municipal_shares=short),
        visitor_municipal_shares=short,
    )
    assert fit.FitGapRow("F20", "MISSING_DECLARATIONS") in summary.gaps


@pytest.mark.parametrize("other", [None, "different", True])
def test_the_fit_refuses_another_municipal_declaration(
    municipal_declaration, other
) -> None:
    if other == "different":
        other = replace(municipal_declaration, period="2023")
    plan = fit.prepare_fit(
        fit.load_roster(), visitor_municipal_shares=municipal_declaration
    )
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        _summary(plan, visitor_municipal_shares=other)


def test_the_fit_refuses_a_late_municipal_declaration(municipal_declaration) -> None:
    with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
        _summary(
            fit.prepare_fit(fit.load_roster()),
            visitor_municipal_shares=municipal_declaration,
        )


def test_the_plan_refuses_wrong_municipal_type(
    visitor_input, municipal_declaration
) -> None:
    impostor = type("InventedImpostor", (MunicipalShareDeclaration,), {})(
        **asdict(municipal_declaration)
    )
    assert municipal_share_outcome(impostor) == "MISSING_DECLARATIONS"
    for wrong in (
        True,
        declare_visitor_month_shape(*visitor_input, YEARS, SIMULATED_YEAR),
        impostor,
    ):
        with pytest.raises(fit.CalibrationFitError, match=r"^FIT_SPEC_MISSING$"):
            fit.prepare_fit(fit.load_roster(), visitor_municipal_shares=wrong)


def test_the_two_words_of_the_roster_are_not_taken_for_each_other(
    visitor_input, health_input, municipal_input
) -> None:
    visitor = declare_visitor_month_shape(*visitor_input, YEARS, SIMULATED_YEAR)
    health = declare_health_presence(*health_input)
    municipal = declare_municipal_shares(*municipal_input, "2024")
    assert visitor.population_rule == municipal.population_rule
    assert visitor.population_rule != health.population_rule
    swapped = (
        _visitor_outcome(replace(visitor, population_rule=health.population_rule)),
        municipal_share_outcome(
            replace(municipal, population_rule=health.population_rule)
        ),
        health_presence_outcome(
            replace(health, population_rule=visitor.population_rule)
        ),
    )
    assert swapped == ("FIT_SPEC_MISSING",) * 3
