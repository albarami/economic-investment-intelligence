"""Invented stand-in bundles for linkage. No builder is copied or changed."""

from pathlib import Path

from builders import employment_row, ident, person, token, write_bundle
from feed_builders import activity, establishment, legal_entity, residence_row

from eii_custodian.conformance.models import NationalityList, RegisterMonth

# 32 bytes. The name says the constant is invented.
INVENTED_LINK_KEY = b"INVENTED-LINK-KEY-NOT-A-SECRET!!"
WORKER_NATIONALITIES = NationalityList(
    values=("invented_group_alpha", "invented_group_beta")
)
INVENTED_LINK_KEY_OTHER = b"INVENTED-SECOND-KEY-NOT-SECRET!!"

E_A = ident("E", "AB7K2Q")
E_B = ident("E", "CD8M3R")
E_C = ident("E", "EF9N4S")
E_ABSENT = ident("E", "ZZ9K2Q")
L_ONE = ident("L", "Q4W8NB")
L_TWO = ident("L", "H5P2TX")
G_ONE = ident("G", "H2MX7R")
P_STAYER = person(1)
P_LEAVER = person(2)
P_JOINER = person(3)
P_TWO = person(4)
REG_A = token("REG", "ALPHA")
REG_B = token("REG", "BETA")
REG_C = token("REG", "GAMMA")
CELL_A = "42"
CELL_B = "43"
CELL_C = "44"
MONTHS = ("2026-01", "2026-02")
AS_OF = {"2026-01": "2026-01-31", "2026-02": "2026-02-28"}
PERIOD = "2026-01/2026-02"


def file_id(index: int) -> str:
    """One invented salary-file identifier."""
    return ident("F", f"AA{index:04d}ZZ")


def salary_file(
    index: int,
    employer: str,
    month: str,
    total: str,
    count: str,
) -> dict[str, str]:
    """One salary-file row. The file identifier is dropped by linkage."""
    return {
        "file_id": file_id(index),
        "employer_establishment_id": employer,
        "salary_month": month,
        "file_created_at": "2026-02-01T00:00:00Z",
        "total_salaries": total,
        "record_count": count,
        "sif_version": "0",
    }


def salary_record(
    index: int,
    sequence: str,
    person_id: str,
    *,
    frequency: str = "M",
    days: str = "20",
    net: str = "3000.00",
    basic: str = "2500.00",
    extra: str = "0.00",
    deductions: str = "0.00",
) -> dict[str, str]:
    """One salary-record row on the invented pay fields only."""
    return {
        "file_id": file_id(index),
        "record_sequence": sequence,
        "person_id": person_id,
        "payment_frequency": frequency,
        "working_days": days,
        "net_salary": net,
        "basic_salary": basic,
        "extra_hours": "0.00",
        "extra_income": extra,
        "deductions": deductions,
        "payment_type": "normal",
    }


def spell(
    month: str,
    person_id: str,
    establishment_id: str,
    *,
    start: str | None = None,
    end: str = "",
    occupation: str = "1111",
    nationality: str = "invented_group_alpha",
) -> dict[str, str]:
    """One private-sector spell in the invented stand-in."""
    return employment_row(
        reference_month=month,
        person_id=person_id,
        establishment_id=establishment_id,
        spell_start=start or f"{month}-01",
        spell_end=end,
        occupation_code=occupation,
        nationality_group=nationality,
    )


def residence(month: str, person_id: str, cell: str) -> dict[str, str]:
    """One residence row reduced to a cell and a housing class."""
    return residence_row(
        AS_OF[month],
        person_id=person_id,
        residence_cell=cell,
        cell_status="resolved",
        housing_class="family_housing",
    )


def register_rows(
    months: tuple[str, ...] = MONTHS,
    *,
    group_for_one: str = "",
) -> tuple[list[dict[str, str]], list[dict[str, str]], list[dict[str, str]]]:
    """Two legal entities: one establishment, and two the caller must show."""
    legal: list[dict[str, str]] = []
    sites: list[dict[str, str]] = []
    activities: list[dict[str, str]] = []
    sites_of = (
        (L_ONE, E_A, REG_A, CELL_A, group_for_one),
        (L_TWO, E_B, REG_B, CELL_B, ""),
        (L_TWO, E_C, REG_C, CELL_C, ""),
    )
    for month in months:
        as_of = AS_OF[month]
        seen: set[str] = set()
        for legal_id, site, number, cell, group in sites_of:
            if legal_id not in seen:
                legal.append(
                    legal_entity(as_of, legal_entity_id=legal_id, group_id=group)
                )
                seen.add(legal_id)
            sites.append(
                establishment(
                    as_of,
                    establishment_id=site,
                    legal_entity_id=legal_id,
                    registration_number=number,
                    registered_cell=cell,
                    trade_name=token("FIRM", site[-2:]),
                )
            )
            activities.append(activity(as_of, establishment_id=site))
    return legal, sites, activities


def shown_months(
    months: tuple[str, ...] = MONTHS,
    *,
    legal: tuple[tuple[str, frozenset[str]], ...] | None = None,
    groups: frozenset[frozenset[str]] = frozenset(),
    establishments: frozenset[str] | None = None,
) -> tuple[RegisterMonth, ...]:
    """The register structure the tests hand to linkage."""
    entities = legal if legal is not None else ((L_TWO, frozenset({E_B, E_C})),)
    known = establishments if establishments is not None else frozenset({E_A, E_B, E_C})
    return tuple(RegisterMonth(month, known, entities, groups) for month in months)


def write_feeds(
    directory: Path,
    *,
    legal: list[dict[str, str]],
    sites: list[dict[str, str]],
    activities: list[dict[str, str]],
    spells: list[dict[str, str]],
    files: list[dict[str, str]],
    records: list[dict[str, str]],
    homes: list[dict[str, str]],
    period: str = PERIOD,
    extra_columns: dict[str, dict[str, tuple[str, ...]]] | None = None,
) -> dict[str, Path]:
    """Write the four invented bundles under the test directory."""
    extras = extra_columns or {}
    register = write_bundle(
        directory / "register",
        "business_register.v1",
        {
            "legal_entity": legal,
            "establishment": sites,
            "establishment_activity": activities,
        },
        extra_columns=extras.get("business_register.v1"),
        reference_period=period,
    )
    employment = write_bundle(
        directory / "employment",
        "employment.v1",
        {"employment_spell": spells},
        extra_columns=extras.get("employment.v1"),
        reference_period=period,
    )
    wages = write_bundle(
        directory / "wages",
        "wages.v1",
        {"salary_file": files, "salary_record": records},
        extra_columns=extras.get("wages.v1"),
        reference_period=period,
    )
    residence_bundle = write_bundle(
        directory / "residence",
        "residence.v1",
        {"residence": homes},
        extra_columns=extras.get("residence.v1"),
        reference_period=period,
    )
    return {
        "business_register.v1": register,
        "employment.v1": employment,
        "wages.v1": wages,
        "residence.v1": residence_bundle,
    }


def clean_world(
    directory: Path,
) -> tuple[dict[str, Path], tuple[RegisterMonth, ...]]:
    """Two months: a joiner, a leaver, and a person with two jobs."""
    legal, sites, activities = register_rows()
    spells = [
        spell("2026-01", P_STAYER, E_A, occupation="1111"),
        spell("2026-01", P_LEAVER, E_A, end="2026-01-31", occupation="1111"),
        spell(
            "2026-01",
            P_TWO,
            E_A,
            occupation="1111",
            nationality="invented_group_alpha",
        ),
        spell(
            "2026-01",
            P_TWO,
            E_B,
            occupation="2222",
            nationality="invented_group_beta",
        ),
        spell("2026-02", P_STAYER, E_A, occupation="1111"),
        spell("2026-02", P_JOINER, E_C, occupation="3333"),
        spell(
            "2026-02",
            P_TWO,
            E_A,
            occupation="1111",
            nationality="invented_group_alpha",
        ),
        spell(
            "2026-02",
            P_TWO,
            E_B,
            occupation="2222",
            nationality="invented_group_beta",
        ),
    ]
    files = [
        salary_file(1, E_A, "2026-01", "9000.00", "3"),
        salary_file(2, E_B, "2026-01", "1500.00", "1"),
        salary_file(3, E_A, "2026-02", "7100.00", "2"),
        salary_file(4, E_B, "2026-02", "5000.00", "1"),
        salary_file(5, E_C, "2026-02", "2500.00", "1"),
    ]
    records = [
        salary_record(1, "1", P_STAYER, net="3000.00", basic="2500.00"),
        salary_record(1, "2", P_LEAVER, net="2000.00", basic="1800.00"),
        salary_record(1, "3", P_TWO, net="4000.00", basic="3200.00"),
        salary_record(2, "1", P_TWO, net="1500.00", basic="1400.00"),
        salary_record(3, "1", P_STAYER, net="3100.00", basic="2500.00"),
        salary_record(3, "2", P_TWO, net="4000.00", basic="3200.00"),
        salary_record(4, "1", P_TWO, net="5000.00", basic="4100.00"),
        salary_record(5, "1", P_JOINER, net="2500.00", basic="2200.00"),
    ]
    homes = [
        residence("2026-01", P_STAYER, CELL_A),
        residence("2026-01", P_LEAVER, CELL_B),
        residence("2026-01", P_TWO, CELL_C),
        residence("2026-02", P_STAYER, CELL_A),
        residence("2026-02", P_JOINER, CELL_C),
        residence("2026-02", P_TWO, CELL_B),
    ]
    bundles = write_feeds(
        directory,
        legal=legal,
        sites=sites,
        activities=activities,
        spells=spells,
        files=files,
        records=records,
        homes=homes,
    )
    return bundles, shown_months()


def one_establishment_world(
    directory: Path,
    *,
    employer: str | None = None,
    person_id: str = P_STAYER,
    extra_columns: dict[str, dict[str, tuple[str, ...]]] | None = None,
    spells: list[dict[str, str]] | None = None,
    files: list[dict[str, str]] | None = None,
    records: list[dict[str, str]] | None = None,
    homes: list[dict[str, str]] | None = None,
    months: tuple[str, ...] = ("2026-01",),
) -> tuple[dict[str, Path], tuple[RegisterMonth, ...]]:
    """One legal entity of one establishment, for a single month unless extended."""
    legal = [legal_entity(AS_OF[month], legal_entity_id=L_ONE) for month in months]
    sites = [
        establishment(
            AS_OF[month],
            establishment_id=E_A,
            legal_entity_id=L_ONE,
            registration_number=REG_A,
            registered_cell=CELL_A,
        )
        for month in months
    ]
    activities = [activity(AS_OF[month], establishment_id=E_A) for month in months]
    used_spells = [spell("2026-01", person_id, E_A)] if spells is None else spells
    used_files = (
        [salary_file(1, employer or E_A, "2026-01", "3000.00", "1")]
        if files is None
        else files
    )
    used_records = [salary_record(1, "1", person_id)] if records is None else records
    used_homes = [residence("2026-01", person_id, CELL_A)] if homes is None else homes
    period = months[0] + "/" + months[-1]
    bundles = write_feeds(
        directory,
        legal=legal,
        sites=sites,
        activities=activities,
        spells=used_spells,
        files=used_files,
        records=used_records,
        homes=used_homes,
        period=period,
        extra_columns=extra_columns,
    )
    structure = tuple(
        RegisterMonth(month, frozenset({E_A}), (), frozenset()) for month in months
    )
    return bundles, structure


def link_work(output: Path) -> Path:
    """Give each invented join an existing work parent apart from its bundles."""
    parent = output.parent / (output.name + "-work")
    parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    return parent
