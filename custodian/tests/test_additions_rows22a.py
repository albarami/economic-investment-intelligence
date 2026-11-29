"""Twelve additions slugs store the rows their contracts name. Fixtures are invented.

G1 to G4 are behaviour tests. They use the committed review files and invented
cells in the shape of the lead's structure profile. No published cell is copied.
"""

from __future__ import annotations

import json
import re
import shutil
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from eii_custodian.publicdata.additions.build import build_additions
from eii_custodian.publicdata.additions.common import (
    AdditionError,
    Coverage,
    FamilyParse,
)
from eii_custodian.publicdata.additions.industry import (
    parse_establishment_size,
    parse_logistics,
)
from eii_custodian.publicdata.additions.municipal import PARSERS as MUNICIPAL
from eii_custodian.publicdata.additions.splits import PARSERS as SPLITS
from eii_custodian.publicdata.fetch.registry import Entry, load_registry
from eii_custodian.publicdata.review.cache_fixture import write_cached

REVIEW = Path(__file__).resolve().parents[1] / "publicdata" / "review"
RECEIPT = {
    "retrieved_utc": "2026-03-04T05:06:07Z",
    "sha256": "ab" * 32,
    "source_modified": "2099-01-01",
}
_ISO3 = re.compile(r"[A-Z]{3}")
_REVIEW_FILES = (
    "additions_property_venues.yaml",
    "additions_industry.yaml",
    "additions_municipal.yaml",
    "additions_splits.yaml",
    "venue_crosswalk.csv",
)
# Codes are the name-list codes of each slug's own municipality. They are not
# read back from published_names, so a swapped pair fails this test.
_MONTHLY = (
    (
        "building-permits-issued-by-type-of-permit-and-month-al-daayen-municipality",
        "5",
    ),
    (
        "building-permits-issued-by-type-of-permit-and-month-al-khor-and-al-thakhira-municipality",
        "6",
    ),
    (
        "building-permits-issued-by-type-of-permit-and-month-al-rayyan-municipality",
        "2",
    ),
    (
        "building-permits-issued-by-type-of-permit-and-month-al-shahhaniya-municipality",
        "8",
    ),
    (
        "building-permits-issued-by-type-of-permit-and-month-al-shamal-municipality",
        "7",
    ),
    (
        "building-permits-issued-by-type-of-permit-and-month-al-wakrah-municipality",
        "3",
    ),
    ("building-permits-issued-by-type-of-permit-and-month-doha-municipality", "1"),
    (
        "building-permits-issued-by-type-of-permit-and-month-umm-slal-municipality",
        "4",
    ),
)
_FEMALE = "female-population-and-labour-force-by-municipality"
_MALE = "male-population-and-labour-force-by-municipality"
_BUSINESS = (
    "establishments-employees-and-compensation-of-employees-"
    "by-economic-activity-business-services"
)
_TWO = (
    "number-of-establishments-and-employees-by-size-of-establishment-"
    "and-main-economic-activity-two"
)
_PREVIOUS = (
    "arriving-vessels-gross-and-net-tonnage-by-type-of-vessel-"
    "and-country-of-previous-port"
)
_SIZE = "Establishments with 10 Employees and More"
_SIZE_AR = "المنشآت 10 مشتغلين فأكثر"
_REGION_KEYS = {
    "African Countries": "african_countries",
    "Asian Countries": "asian_countries",
    "Central American & Caribbean Countries": "central_american_and_caribbean_countries",
    "European Countries": "european_countries",
    "G.C.C Countries": "gcc_countries",
    "North American Countries": "north_american_countries",
    "Ocean Countries": "ocean_countries",
    "Other Arab Countries": "other_arab_countries",
    "Other Countries": "other_countries",
    "South American Countries": "south_american_countries",
}
_LABOUR_LABELS = (
    ("Economically Active", "labour_force", 11),
    ("Economically Inactive", "economically_inactive", 12),
    ("Female Population (15 Years & above)", "population_15_plus", 13),
    ("Female Population", "population", 14),
    ("Male Population (15 Years & above)", "population_15_plus", 23),
    ("Male Population", "population", 24),
)


def _coverage(parsed: FamilyParse, reason: str) -> int:
    return sum(item.count for item in parsed.coverage if item.reason == reason)


def _entry(source_id: str, slug: str) -> Entry:
    return next(
        entry
        for entry in load_registry()
        if entry.source_id == source_id and entry.slug == slug
    )


def _cross(folder: Path) -> dict[str, Path]:
    return {"frame": folder, "review": REVIEW}


@pytest.mark.parametrize(("slug", "code"), _MONTHLY)
def test_g1_monthly_slug_stores_its_municipality(slug: str, code: str) -> None:
    """Each monthly permit row is stored under that slug's own municipality."""
    entry = _entry("permits_muni", slug)
    kind = dict(entry.columns)["number"]
    number: object = 6.0 if kind == "number" else 6
    row = {
        "year": "2018",
        "month": "JANUARY",
        "lshhr": "يناير",
        "type_of_permit": "New Building",
        "nw_lrkhs": "مباني جديدة",
        "number": number,
    }
    parsed = MUNICIPAL["permits_muni"](entry, [row], RECEIPT, {}, _cross(REVIEW))
    assert _coverage(parsed, "municipality_absent") == 0
    assert len(parsed.rows) == 1
    stored = parsed.rows[0]
    assert stored["municipality_code"] == code
    assert stored["period"] == "2018-01"
    assert stored["document_type"] == "building_permit"
    assert stored["permit_type"] == "New Building"
    assert stored["building_type"] == "all"
    assert stored["document_count"] == 6
    assert stored["source_key"] == entry.key
    assert not any(
        "no municipality field" in item.inventory for item in parsed.questions
    )
    assert any("published key" in item.contract for item in parsed.questions)


def test_g2_population_labels_store_four_indicators(tmp_path: Path) -> None:
    """Six population labels are stored. Employed is counted and nothing else is."""
    frame = tmp_path / "frame"
    frame.mkdir()
    (frame / "municipality_names.csv").write_text(
        "name,municipality_code\nNorth Ward,north_ward\nحي مخترع,north_ward\n",
        encoding="utf-8",
    )
    sexes = {_FEMALE: "female", _MALE: "male"}
    stored: list[tuple[object, ...]] = []
    counted = 0
    for slug, sex in sexes.items():
        labels = [
            (label, indicator, value)
            for label, indicator, value in _LABOUR_LABELS
            if not label.startswith("Female ") or sex == "female"
            if not label.startswith("Male ") or sex == "male"
        ]
        rows = [_labour_row(label, value) for label, _indicator, value in labels]
        rows.append(_labour_row("Employed", 15 if sex == "female" else 25))
        parsed = SPLITS["lf_muni_sex"](
            _entry("lf_muni_sex", slug), rows, RECEIPT, {}, _cross(frame)
        )
        assert parsed.coverage == (Coverage("published_twice", 1),)
        assert len(parsed.questions) == 1
        assert parsed.questions[0].change == (
            "keep those Employed rows unstored and counted published_twice"
        )
        counted += _coverage(parsed, "published_twice")
        for row in parsed.rows:
            stored.append(
                (
                    row["municipality_code"],
                    row["period"],
                    row["sex"],
                    row["indicator"],
                    row["value"],
                    row["unit"],
                    row["source_key"],
                )
            )
    expected = []
    for slug, sex in sexes.items():
        entry = _entry("lf_muni_sex", slug)
        for label, indicator, value in _LABOUR_LABELS:
            if label.startswith("Female ") and sex != "female":
                continue
            if label.startswith("Male ") and sex != "male":
                continue
            expected.append(
                (
                    "north_ward",
                    "2018",
                    sex,
                    indicator,
                    Decimal(value),
                    "persons",
                    entry.key,
                )
            )
    assert counted == 2
    assert sorted(stored) == sorted(expected)


def test_g2_other_sex_population_label_refuses(tmp_path: Path) -> None:
    """A female population label in the male slug is refused, not stored as male."""
    frame = tmp_path / "frame"
    frame.mkdir()
    (frame / "municipality_names.csv").write_text(
        "name,municipality_code\nNorth Ward,north_ward\nحي مخترع,north_ward\n",
        encoding="utf-8",
    )
    with pytest.raises(AdditionError) as caught:
        SPLITS["lf_muni_sex"](
            _entry("lf_muni_sex", _MALE),
            [_labour_row("Female Population", 9)],
            RECEIPT,
            {},
            _cross(frame),
        )
    assert caught.value.name == "category_unlisted"


def test_g3_business_services_uses_size_class_all() -> None:
    """A bulletin with no size field stores size_class all. A sized bulletin does not."""
    parsed = parse_establishment_size(
        _entry("est_size_act", _BUSINESS),
        [_business("62", "Compensation of Employees", 80, "SYN Section")],
        RECEIPT,
        {},
        {"review": REVIEW},
    )
    assert len(parsed.rows) == 1
    stored = parsed.rows[0]
    assert stored["table_code"] == _BUSINESS
    assert stored["activity_key"] == "62"
    assert stored["size_class"] == "all"
    assert stored["period"] == "2018"
    assert stored["indicator"] == "compensation"
    assert stored["value"] == Decimal("80.00")
    assert stored["unit"] == "to_be_confirmed"
    assert stored["source_key"] == f"est_size_act/{_BUSINESS}"
    assert "group" not in stored
    assert "lmjmw" not in stored
    assert _coverage(parsed, "missing_size_class") == 0
    assert parsed.questions == ()
    control = parse_establishment_size(
        _entry("est_size_act", _TWO),
        [_sized()],
        RECEIPT,
        {},
        {"review": REVIEW},
    )
    assert control.rows[0]["size_class"] == _SIZE
    assert control.rows[0]["indicator"] == "employees"
    assert control.rows[0]["value"] == Decimal("14.00")
    with pytest.raises(AdditionError) as duplicate:
        parse_establishment_size(
            _entry("est_size_act", _BUSINESS),
            [
                _business("62", "Employees", 3, "SYN Section"),
                _business("62", "Employees", 3, "SYN Other"),
            ],
            RECEIPT,
            {},
            {"review": REVIEW},
        )
    assert duplicate.value.name == "duplicate_key"


def test_g4_previous_port_stores_region_dimension() -> None:
    """The ten region labels use their own dimension. The null measure is counted."""
    rows = [
        _vessel(label, "Oil Tanker", "Number of Vessels", 101 + index)
        for index, label in enumerate(_REGION_KEYS)
    ]
    rows.append(_vessel("Ocean Countries", "Bulk", "Net Tonnage", None))
    parsed = parse_logistics(
        _entry("trade_logistics", _PREVIOUS),
        rows,
        RECEIPT,
        {},
        {"review": REVIEW},
    )
    assert _coverage(parsed, "measure_missing") == 1
    assert len(parsed.rows) == 10
    assert _coverage(parsed, "region_not_country") == 0
    for row in parsed.rows:
        text = str(row["breakdown_key"])
        assert "country_of_previous_port" not in text
        assert "country_of_registration" not in text
        assert "importing_country" not in text
        assert _ISO3.search(text) is None
    found = {row["breakdown_key"]: row for row in parsed.rows}
    assert len(found) == 10
    for label, key in _REGION_KEYS.items():
        breakdown = f"region_of_previous_port={key}|vessel_type=Oil Tanker"
        stored = found[breakdown]
        assert stored["table_code"] == _PREVIOUS
        assert stored["period"] == "2018"
        assert stored["indicator"] == "vessels"
        assert stored["unit"] == "to_be_confirmed"
        assert stored["source_key"] == f"trade_logistics/{_PREVIOUS}"
        assert label not in str(stored["breakdown_key"])
    values = sorted(row["value"] for row in parsed.rows)
    assert values == [Decimal(f"{101 + index}.00") for index in range(10)]


def test_r2_slug_key_is_credited_to_its_declared_table(tmp_path: Path) -> None:
    """One invented slug of each group is credited to the table it declares."""
    specs = (
        (
            "permits_muni",
            _MONTHLY[0][0],
            {
                "year": "2018",
                "month": "JANUARY",
                "lshhr": "يناير",
                "type_of_permit": "New Building",
                "nw_lrkhs": "مباني جديدة",
                "number": 6,
            },
        ),
        (
            "lf_muni_sex",
            _FEMALE,
            _labour_row("Economically Active", 11),
        ),
        (
            "est_size_act",
            _BUSINESS,
            _business("62", "Establishments", 4, "SYN Section"),
        ),
        (
            "trade_logistics",
            _PREVIOUS,
            _vessel("African Countries", "Oil Tanker", "Number of Vessels", 7),
        ),
    )
    cache = tmp_path / "cache"
    review = tmp_path / "review"
    review.mkdir()
    for name in _REVIEW_FILES:
        shutil.copyfile(REVIEW / name, review / name)
    frame = tmp_path / "frame"
    frame.mkdir()
    names = (REVIEW / "municipality_names.csv").read_text(encoding="utf-8")
    if not names.endswith("\n"):
        names += "\n"
    names += "North Ward,north_ward\nحي مخترع,north_ward\n"
    (frame / "municipality_names.csv").write_text(names, encoding="utf-8")
    entries = []
    selection: dict[str, str] = {}
    for source_id, slug, row in specs:
        entry = _entry(source_id, slug)
        body = json.dumps([row]).encode("utf-8")
        digest = write_cached(
            cache, entry, body, retrieved_utc=RECEIPT["retrieved_utc"]
        ).stem
        entries.append(entry)
        selection[entry.key] = digest
    destination = build_additions(
        cache, tuple(entries), selection, review, frame, tmp_path / "out"
    )
    for entry in entries:
        table = entry.release_tables[0]
        path = destination / "tables" / f"{table}.parquet"
        found = duckdb.sql(
            f"SELECT source_key FROM read_parquet('{path.as_posix()}')"
        ).fetchall()
        assert entry.key in {item[0] for item in found}


def _labour_row(label: str, count: int) -> dict[str, object]:
    return {
        "year": "2018",
        "municipality": "North Ward",
        "lbldy": "حي مخترع",
        "indicator": label,
        "lmw_shr": "مؤشر",
        "count": count,
    }


def _business(code: str, indicator: str, value: int, group: str) -> dict[str, object]:
    return {
        "year": "2018",
        "activity_code": code,
        "economic_activity": "SYN Activity",
        "lnsht_lqtsdy": "SYN-AR",
        "indicator": indicator,
        "lbyn": "SYN-IND",
        "group": group,
        "lmjmw": "SYN-AR",
        "value": value,
    }


def _sized() -> dict[str, object]:
    return {
        "year": "2018",
        "activity_code": "11",
        "main_economic_activity": "SYN Activity",
        "lnsht_lqtsdy_lry_ysy": "SYN-AR",
        "size_of_establishment": _SIZE,
        "hjm_lmnsh": _SIZE_AR,
        "indicator": "Employees",
        "lbyn": "SYN-IND",
        "value": 14,
    }


def _vessel(
    label: str, vessel: str, indicator: str, number: object
) -> dict[str, object]:
    return {
        "year": "2018",
        "country_of_previous_port": label,
        "bld_lmyn_lsbq": "SYN-AR",
        "vessel_type": vessel,
        "nw_lsfyn": "SYN-AR",
        "indicator": indicator,
        "lbyn": "SYN-AR",
        "number": number,
    }
