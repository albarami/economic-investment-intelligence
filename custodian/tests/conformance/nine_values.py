"""Invented release.v1 rows shared by the conformance and embedded tests."""

from datetime import date
from decimal import Decimal
from typing import NamedTuple

from hypothesis import strategies as st
from public_release_fixture import _one_row, _scalars
from release_builders import CHAIN_SOURCE, attach_chains
from shapely.geometry import box

from eii_core.manifest import ColumnSpec
from eii_core.source_chain import SOURCE_KEYS
from eii_custodian.conformance.release_tables import REGISTRY
from eii_custodian.release.public_only import TableWrite, write_public_only


class Case(NamedTuple):
    table: str
    value: str
    state: str
    unit: str
    place: str
    period: str
    release_class: str


# Document 03 §7.3. Commas join columns. Fixed meanings start with "=".
# Range means a null single with two bounds. Text is present iff non-null.
# The withheld row is Simulated, only in a protected specimen. The last two
# rows have coverage_key geography_missing and counted, respectively.
# Kind    Table                 Value                             State or reason                 Unit         Place                  Period                Class
KINDS = """
single    pub_census_zone       value                             =required                       unit         zone_code              period                public
range     pub_land_price        guide_price_low,guide_price_high  guide_price                     price_basis  district_key           period                public
text      pub_venue_visits      name_ar                           name_ar                         =text        venue_key              period                public
class     pub_building_permits  document_type                     =required                       =category    municipality_code      period                public
shape     pub_parcel            geometry                          =required                       =degrees     feature_key            start_date,end_date   public
series    pub_zone_utility      value                             partial_year                    unit         zone_code              period                public
withheld  presence_count        estimate,low,high                 status,suppression_reason_code  =count       unit_id                day_type,hour,summer  simulated
missing   pub_accident_zone     accident_count                    coverage_key                    =count       source_zone,zone_code  period                public
zero      pub_accident_zone     accident_count                    coverage_key                    =count       source_zone,zone_code  period                public
"""
CASES = {
    kind: Case(*fields) for kind, *fields in map(str.split, KINDS.strip().splitlines())
}
PUBLIC = tuple(kind for kind, case in CASES.items() if case.release_class == "public")

# The columns that each invented row names itself. The rest come from the fixture.
_NAMED = """
pub_census_zone       source_id,zone_code,period,indicator,value,unit
pub_land_price        source_id,district_key,period,use_category,guide_price,guide_price_low,guide_price_high,price_basis,as_of
pub_venue_visits      source_id,venue_key,venue_kind,name_en,name_ar,region,place_id,period,indicator,value,unit
pub_building_permits  source_id,municipality_code,period,document_type,permit_type,building_type,document_count
pub_parcel            source_id,feature_key,area_m2,start_date,end_date,geometry
pub_zone_utility      source_id,zone_code,period,utility,value,unit,partial_year
pub_accident_zone     source_id,period,as_of,source_zone,zone_code,accident_count,coverage_key
"""
NAMED = {
    table: frozenset(columns.split(","))
    for table, columns in map(str.split, _NAMED.strip().splitlines())
}


def polygon(west=31, south=12):
    """An asymmetric polygon, in longitude/latitude order, in invented space."""
    return box(west, south, west + 2, south + 1).wkb


def examples(
    *,
    amount=Decimal("98765432101234.5678"),
    low=Decimal("12.30"),
    span=Decimal("45.64"),
    title="ساحة «متخيّلة»\n\"قاعة\" 'ألف'",
    document="building_permit",
    geometry=None,
    year=2022,
    first=Decimal("15.01"),
    hour=8,
    label="alpha",
):
    """Whole rows are the oracle. No expected value is read from a written file."""
    source = {"source_id": CHAIN_SOURCE}
    observed = date(2026, 1, 15)
    accident = dict(source, period=str(year), as_of=observed)
    rows = {
        "single": [
            dict(
                source,
                zone_code=f"zone-{label}",
                period="2020",
                indicator="invented_area",
                value=amount,
                unit="km2",
            )
        ],
        "range": [
            dict(
                source,
                district_key=f"district-{label}",
                period=str(year),
                use_category="invented",
                guide_price=None,
                guide_price_low=low,
                guide_price_high=low + span,
                price_basis="per_ft2",
                as_of=observed,
            )
        ],
        "text": [
            dict(
                source,
                venue_key=f"venue:{label}:1",
                venue_kind="museum_or_exhibition",
                name_en="Invented hall",
                name_ar=title,
                region=None,
                place_id=f"invented-{label}",
                period=f"{year}-03",
                indicator="visitors",
                value=17,
                unit="visits",
            )
        ],
        "class": [
            dict(
                source,
                municipality_code=f"muni-{label}",
                period=f"{year}-04",
                document_type=document,
                permit_type="all",
                building_type="all",
                document_count=9,
            )
        ],
        "shape": [
            dict(
                source,
                feature_key=f"fea-invented-{label}",
                area_m2=Decimal("63.75"),
                start_date=date(year, 3, 4),
                end_date=date(year, 9, 7),
                geometry=polygon() if geometry is None else geometry,
            )
        ],
        "series": [
            dict(
                source,
                zone_code=f"series-{label}",
                period=str(year + i),
                utility="electricity",
                value=first + offset,
                unit="kWh",
                partial_year=i == 2,
            )
            for i, offset in enumerate((0, 7, 3))
        ],
        **_states(accident, label, hour),
    }
    for kind in PUBLIC:
        rows[kind] = [whole_row(CASES[kind].table, row) for row in rows[kind]]
    return rows


def whole_row(table, row):
    """Refuse a row that forgets a column or adds one, then fill the other columns.

    A later column of the registry takes the release fixture's invented value.
    """
    missing, unknown = sorted(NAMED[table] - set(row)), sorted(set(row) - NAMED[table])
    if missing or unknown:
        raise ValueError(f"case_columns: {table} missing {missing} unknown {unknown}")
    return {**_one_row(table, _columns(table)), **row}


def _states(accident, label, hour):
    """Vary the time and place while retaining each kind of absence or zero."""
    return {
        "withheld": [
            dict(
                unit_id="unit-alpha",
                day_type="weekday",
                hour=hour,
                summer=False,
                segment=segment,
                status="withheld",
                estimate=None,
                low=None,
                high=None,
                suppression_reason_code="BELOW_PANEL_MINIMUM",
            )
            for segment in ("resident", "worker", "visitor")
        ],
        "missing": [
            dict(
                accident,
                source_zone="901",
                zone_code=None,
                accident_count=None,
                coverage_key="geography_missing",
            )
        ],
        "zero": [
            dict(
                accident,
                source_zone="902",
                zone_code=f"counted-{label}",
                accident_count=0,
                coverage_key="counted",
            )
        ],
    }


DRAWN = st.builds(
    examples,
    amount=st.decimals(min_value="0.0001", max_value="99999999999999.9999", places=4),
    low=st.decimals(min_value="0.01", max_value="9999999900.00", places=2),
    span=st.decimals(min_value="0.01", max_value="99.99", places=2),
    title=st.text(alphabet="ابجدهوزحطي«» '\"\n", max_size=32).map(lambda s: "نص" + s),
    document=st.sampled_from(("building_permit", "completion_certificate")),
    geometry=st.builds(polygon, st.integers(31, 60), st.integers(1, 25)),
    year=st.integers(1990, 2023),
    first=st.decimals(min_value="0.01", max_value="9999999999999992.99", places=2),
    hour=st.integers(0, 23),
    label=st.text(alphabet="abcdef", min_size=1, max_size=8),
)


def public_tables(rows):
    """Group the two accident states without collapsing either or keying by value."""
    tables = {}
    for kind in PUBLIC:
        tables.setdefault(CASES[kind].table, []).extend(rows[kind])
    return tables


def _columns(name):
    return tuple(
        ColumnSpec(c.name, "geometry", False, "Geometry", 4326)
        if c.logical == "geometry"
        else ColumnSpec(c.name, c.logical, c.null != "never")
        for c in REGISTRY[name].columns
    )


def table_write(name, rows):
    return TableWrite(name, _columns(name), tuple(dict(row) for row in rows))


def write_public(folder, rows):
    """Use the release writer and the conformance builders' invented source chain."""
    tables = public_tables(rows)
    chain = attach_chains(dict.fromkeys(tables, ()))
    (source,) = chain["source_registry"]
    citation = {key: source[key] for key in SOURCE_KEYS}
    source.update(
        commit_allowed=True, retrieved_on=date.fromisoformat(source["retrieved_on"])
    )
    for name in ("source_registry", "fact_lineage"):
        tables[name] = [
            {key: None if value == "" else value for key, value in row.items()}
            for row in chain[name]
        ]
    return write_public_only(
        folder,
        _scalars(),
        [citation],
        [table_write(name, records) for name, records in tables.items()],
    )


def as_text(cell):
    """Conformance returns text, including an empty string for a SQL NULL."""
    if cell is None:
        return ""
    if isinstance(cell, bytes):
        return "WKB:" + cell.hex().upper()
    if isinstance(cell, bool):
        return str(cell).lower()
    return str(cell)


def text_rows(rows):
    return [{key: as_text(value) for key, value in row.items()} for row in rows]


def stored_rows(rows):
    """The loader reads WKB in hex. Keep every other scalar in its native type."""
    return [
        {
            key: value.hex().upper() if isinstance(value, bytes) else value
            for key, value in row.items()
        }
        for row in rows
    ]


def assert_exact(actual, expected):
    """Ordinary equality alone accepts 0.0 for 0 and loses a decimal's scale."""
    assert list(actual) == expected, (actual, expected)
    for got, want in zip(actual, expected, strict=True):
        for key, value in want.items():
            assert type(got[key]) is type(value), (key, got[key], value)
            if isinstance(value, Decimal):
                assert got[key].as_tuple() == value.as_tuple(), (key, got[key], value)
