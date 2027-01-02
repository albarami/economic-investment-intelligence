"""Join the finished homes readers on invented files and rows only."""

from __future__ import annotations

import ast
import inspect
import json
import re
from collections import Counter
from collections.abc import Mapping
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from types import MappingProxyType

import pytest
from custodian.tests.worldgen.test_homes_families import (
    _occupation_row,
    _write_occupations,
)
from custodian.tests.worldgen.test_homes_months import spell, walk_of
from custodian.tests.worldgen.test_homes_public import (
    LAND_COLUMNS,
    MAPPING_COLUMNS,
    _csv,
    _hash,
    _land_rows,
    _mapping_rows,
    _price_row,
    _prices,
)
from custodian.tests.worldgen.test_residents_inputs import _chain, _level, _night, _zone
from hypothesis import given, settings
from hypothesis import strategies as st
from shapely.geometry import box

import h3
from eii_custodian.worldgen import population_weights, residents
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.population_weights import (
    Provenance,
    Weight,
    Weights,
    base_weights,
)
from eii_custodian.worldgen.residence import margins, public, sources
from eii_custodian.worldgen.residence.december import december_homes
from eii_custodian.worldgen.residence.margins import housing_capacities
from eii_custodian.worldgen.residence.parameters import GROUPS, read_parameters
from eii_custodian.worldgen.residence.sources import (
    HandedFile,
    HomesHanded,
    read_homes_sources,
)
from eii_custodian.worldgen.residents import level_targets, municipal_part

MANIFEST = Path(__file__).resolve().parents[2] / "worldgen/calibration_manifest.yaml"
ZONE_A, ZONE_B = "1", "2"
MUNI_A, MUNI_B = "SYN-MA", "SYN-MB"
DISTRICT_A, DISTRICT_B = "SYN-D1", "SYN-D2"
PERIOD, KIND = "2025", "residential"
SEED = "SYN-homes-sources"


def _cells() -> tuple[int, int, int, int]:
    centre = h3.latlng_to_cell(1, 1, 9)
    found = tuple(h3.str_to_int(cell) for cell in sorted(h3.grid_disk(centre, 1))[:4])
    assert len(found) == 4
    return found  # type: ignore[return-value]


CELLS = _cells()


def _grid_rows():
    cell_a, cell_b, cell_c, cell_d = CELLS
    return [
        {
            "cell": cell_a,
            "zone_code": ZONE_A,
            "district_key": DISTRICT_A,
            "municipality_code": MUNI_B,
        },
        {
            "cell": cell_b,
            "zone_code": ZONE_A,
            "district_key": DISTRICT_A,
            "municipality_code": MUNI_A,
        },
        {
            "cell": cell_c,
            "zone_code": ZONE_B,
            "district_key": DISTRICT_B,
            "municipality_code": MUNI_B,
        },
        {
            "cell": cell_d,
            "zone_code": ZONE_B,
            "district_key": None,
            "municipality_code": MUNI_B,
        },
    ]


def _areas():
    centres = [h3.cell_to_latlng(h3.int_to_str(cell)) for cell in CELLS]
    lons = [lon for _lat, lon in centres]
    lats = [lat for lat, _lon in centres]
    pad = 0.01
    outline = box(min(lons) - pad, min(lats) - pad, max(lons) + pad, max(lats) + pad)
    return [("Zoning", "X", outline.wkb)]


def _weights() -> Weights:
    rows = []
    for index, cell in enumerate(CELLS):
        lat, lon = h3.cell_to_latlng(h3.int_to_str(cell))
        rows.append(
            Weight(
                f"wa_{index}_0",
                Decimal(str(lon)),
                Decimal(str(lat)),
                Decimal("1"),
            )
        )
    return Weights(
        tuple(rows),
        Provenance("worldpop_qat_agesex", "2025", "SYN-grid", "SYN-manifest"),
    )


def _population():
    return [
        _level(MUNI_A, "residents", Decimal("100")),
        _level(MUNI_A, "employed", Decimal("70")),
        _level(MUNI_B, "residents", Decimal("100")),
        _level(MUNI_B, "employed", Decimal("70")),
    ]


def _census():
    rows = []
    for municipality in (MUNI_A, MUNI_B):
        rows.extend(
            [
                _night(municipality, "households", Decimal("50")),
                _night(municipality, "labour_camps", Decimal("45")),
                _night(municipality, "public_housing", Decimal("5")),
            ]
        )
    return rows


def _zones():
    return [_zone(ZONE_A, MUNI_A), _zone(ZONE_B, MUNI_B)]


def _gathering_payload():
    return {
        "count": 2,
        "features": [
            {
                "attributes": {
                    "ZONE_NO": int(zone),
                    "MUNICIPAL_CODE": muni,
                    "OBJECTID": int(zone),
                    "Shape__Area": 1,
                    "Shape__Length": 1,
                    "labor_gathering": 1,
                    "Small_gathering": 1,
                },
                "geometry": {"rings": []},
            }
            for zone, muni in ((ZONE_A, MUNI_A), (ZONE_B, MUNI_B))
        ],
    }


def _write_files(folder: Path, priced=None) -> dict[str, Path]:
    gatherings = folder / "gatherings.json"
    gatherings.write_text(json.dumps(_gathering_payload()))
    occupations = folder / "occupations.json"
    _write_occupations(
        occupations,
        [_occupation_row(ZONE_A), _occupation_row(ZONE_B)],
    )
    mapping = _csv(folder / "mapping.csv", list(MAPPING_COLUMNS), _mapping_rows())
    land = _csv(folder / "land.csv", LAND_COLUMNS, _land_rows())
    prices = folder / "prices.parquet"
    rows = [_price_row(DISTRICT_A)] if priced is None else priced
    _prices(prices, rows)
    return {
        "gatherings": gatherings,
        "occupations": occupations,
        "gathering_mapping": mapping,
        "land_use": land,
        "prices": prices,
    }


def _handed_file(path: Path) -> HandedFile:
    return HandedFile(path, _hash(path))


def handed(folder: Path, priced=None, **changes) -> HomesHanded:
    files = _write_files(folder, priced)
    value = HomesHanded(
        gatherings=_handed_file(files["gatherings"]),
        occupations=_handed_file(files["occupations"]),
        gathering_mapping=_handed_file(files["gathering_mapping"]),
        land_use=_handed_file(files["land_use"]),
        prices=_handed_file(files["prices"]),
        price_period=PERIOD,
        property_type=KIND,
        grid_rows=_grid_rows(),
        land_use_areas=_areas(),
        population_rows=_population(),
        census_rows=_census(),
        zone_rows=_zones(),
        weights=_weights(),
    )
    return replace(value, **changes) if changes else value


def parameters(**changes):
    value = replace(
        read_parameters(MANIFEST),
        residence_not_measured="0",
        labour_accommodation_share=MappingProxyType(dict.fromkeys(GROUPS, "0.5")),
        employers_per_accommodation="2",
        accommodation_site_size="7",
        address_staleness="0",
    )
    return replace(value, **changes) if changes else value


def _expected(folder: Path, params=None):
    files = _write_files(folder)
    params = parameters() if params is None else params
    grid = _grid_rows()
    zones = {ZONE_A, ZONE_B}
    cells = {row["cell"]: row["zone_code"] for row in grid}
    districts = {
        row["cell"]: row["district_key"] if row["district_key"] else None
        for row in grid
    }
    wanted = {key for key in districts.values() if key}
    land = public.read_land_use(files["land_use"], _hash(files["land_use"]))
    municipal = municipal_part(_population(), _census(), params.housing_split_drift)
    _residents, _employed, zone_municipalities = level_targets(_population(), _zones())
    return {
        "occupations": public.read_occupations(
            files["occupations"], _hash(files["occupations"]), zones
        ),
        "zone_municipalities": zone_municipalities,
        "gatherings": public.read_gatherings(
            files["gatherings"], _hash(files["gatherings"]), zones
        ),
        "gathering_mapping": public.read_gathering_mapping(
            files["gathering_mapping"], _hash(files["gathering_mapping"])
        ),
        "capacities": municipal.capacities,
        "base_weights": base_weights(_weights(), grid),
        "cell_districts": districts,
        "prices": public.read_prices(
            files["prices"],
            _hash(files["prices"]),
            wanted,
            PERIOD,
            KIND,
        ),
        "eligible_cells": public.eligible_cells(cells, _areas(), land),
    }


def _refused(code, call):
    """The refusal, asked for while the caller handles an error of its own."""
    try:
        raise ValueError("/SYN-private/caller")
    except ValueError:
        with pytest.raises(WorldRefusal, match=f"^{code}$") as caught:
            call()
    error = caught.value
    assert error.args == (code,)
    assert str(error) == code
    assert error.__cause__ is None
    assert error.__context__ is None
    assert _chain(error) == [error]
    shown = f"{error!s}{error!r}"
    for leak in (str(CELLS[0]), DISTRICT_A, MUNI_A, "gatherings.json", "/"):
        assert leak not in shown
    return error


def test_1_joined_fields_equal_the_single_readers(tmp_path):
    result = read_homes_sources(handed(tmp_path), parameters())
    expected = _expected(tmp_path)
    assert result.occupations == expected["occupations"]
    assert dict(result.zone_municipalities) == dict(expected["zone_municipalities"])
    assert result.zone_municipalities[ZONE_A] == MUNI_A
    assert _grid_rows()[0]["municipality_code"] == MUNI_B
    assert result.gatherings == expected["gatherings"]
    assert result.gathering_mapping == expected["gathering_mapping"]
    assert result.capacities == expected["capacities"]
    assert result.base_weights == expected["base_weights"]
    assert dict(result.cell_districts) == expected["cell_districts"]
    assert result.prices == expected["prices"]
    assert result.eligible_cells == expected["eligible_cells"]
    assert set(result.eligible_cells.by_zone) == {ZONE_A, ZONE_B}
    assert result.eligible_cells.by_zone[ZONE_A]
    assert result.eligible_cells.by_zone[ZONE_B]


def test_2_december_homes_from_the_joined_value(tmp_path):
    districts = [f"SYN-D{index}" for index in range(4)]
    rows = [
        {**row, "district_key": districts[index]}
        for index, row in enumerate(_grid_rows())
    ]
    params = parameters(
        labour_accommodation_share=MappingProxyType(dict.fromkeys(GROUPS, "0")),
    )
    sources = read_homes_sources(
        handed(
            tmp_path,
            priced=[
                _price_row(district, price=Decimal(12 + index))
                for index, district in enumerate(districts)
            ],
            grid_rows=rows,
        ),
        params,
    )
    people = [f"SYN-person-{index:02d}" for index in range(12)]
    walk = walk_of(
        *[
            replace(
                spell(person, f"SYN-employer-{index % 3}", 1, None),
                row={
                    "person_id": person,
                    "establishment_id": f"SYN-employer-{index % 3}",
                    "occupation_group": "1",
                },
            )
            for index, person in enumerate(people)
        ]
    )
    pay = {person: Fraction(1000 + index * 20) for index, person in enumerate(people)}
    result = december_homes(walk, pay, sources, params, SEED)
    frame = {row["cell"] for row in rows}
    assert {home.person_id for home in result.december} == set(people)
    assert all(home.cell in frame for home in result.december)
    assert all(home.status == "resolved" for home in result.december)


@pytest.mark.parametrize("side", ["grid", "table"])
def test_3_zone_sets_must_match(tmp_path, side):
    value = handed(tmp_path)
    if side == "grid":
        rows = _grid_rows()
        rows[0] = {**rows[0], "zone_code": "9"}
        value = replace(value, grid_rows=rows)
    else:
        value = replace(value, zone_rows=[*_zones(), _zone("9", MUNI_A)])
    _refused(
        "homes_sources_zones",
        lambda: read_homes_sources(value, parameters()),
    )


def test_4_municipality_without_census_counts(tmp_path):
    value = handed(
        tmp_path,
        census_rows=[row for row in _census() if row["municipality_code"] != MUNI_B],
    )
    _refused(
        "residents_places",
        lambda: read_homes_sources(value, parameters()),
    )


def test_4_municipality_without_a_zone(tmp_path):
    extra = "SYN-MC"
    value = handed(
        tmp_path,
        population_rows=[
            *_population(),
            _level(extra, "residents", Decimal("10")),
            _level(extra, "employed", Decimal("7")),
        ],
        census_rows=[
            *_census(),
            _night(extra, "households", Decimal("5")),
            _night(extra, "labour_camps", Decimal("4")),
            _night(extra, "public_housing", Decimal("1")),
        ],
    )
    _refused(
        "residents_places",
        lambda: read_homes_sources(value, parameters()),
    )


@pytest.mark.parametrize(
    "fault,code",
    [
        ("repeat", "homes_sources_cell"),
        ("zone", "homes_sources_zone"),
        ("type", "homes_sources_field"),
    ],
)
def test_5_grid_faults_refuse_before_any_file(tmp_path, monkeypatch, fault, code):
    opened = []
    real = Path.read_bytes

    def record(self):
        opened.append(self)
        return real(self)

    monkeypatch.setattr(Path, "read_bytes", record)
    rows = _grid_rows()
    if fault == "repeat":
        rows.append(dict(rows[0]))
    elif fault == "zone":
        rows[0] = {key: value for key, value in rows[0].items() if key != "zone_code"}
    else:
        rows[0] = {**rows[0], "cell": str(rows[0]["cell"])}
    value = handed(tmp_path, grid_rows=rows)
    params = parameters()
    watched = {
        value.gatherings.path,
        value.occupations.path,
        value.gathering_mapping.path,
        value.land_use.path,
        value.prices.path,
    }
    opened.clear()
    _refused(code, lambda: read_homes_sources(value, params))
    assert [path for path in opened if path in watched] == []


@pytest.mark.parametrize(
    "name,code",
    [
        ("gatherings", "homes_gatherings_hash"),
        ("occupations", "homes_occupation_hash"),
        ("gathering_mapping", "homes_gatherings_mapping"),
        ("land_use", "homes_land_use_hash"),
        ("prices", "homes_prices_hash"),
    ],
)
def test_6_changed_byte_keeps_the_reader_word(tmp_path, name, code):
    value = handed(tmp_path)
    path = getattr(value, name).path
    path.write_bytes(path.read_bytes() + b" ")
    _refused(code, lambda: read_homes_sources(value, parameters()))


def test_6_another_mapping_that_reads_well_is_refused(tmp_path):
    """Its reader has one word for both faults, so the changed file must be whole."""
    value = handed(tmp_path)
    path = value.gathering_mapping.path
    path.write_bytes(path.read_bytes().replace(b"\r\n", b"\n"))
    assert public.read_gathering_mapping(path, _hash(path))
    _refused(
        "homes_gatherings_mapping",
        lambda: read_homes_sources(value, parameters()),
    )


def test_7_price_gap_and_empty_district(tmp_path):
    result = read_homes_sources(handed(tmp_path), parameters())
    expected = public.read_prices(
        tmp_path / "prices.parquet",
        _hash(tmp_path / "prices.parquet"),
        {DISTRICT_A, DISTRICT_B},
        PERIOD,
        KIND,
    )
    assert result.prices.missing_district_count == expected.missing_district_count
    assert result.prices.missing_district_count == 1
    assert DISTRICT_B not in result.prices.calculated_median_price_per_m2
    assert result.cell_districts[CELLS[3]] is None
    assert result.cell_districts[CELLS[0]] == DISTRICT_A


def test_8_row_order_does_not_change_the_result(tmp_path):
    first = read_homes_sources(handed(tmp_path), parameters())
    turned = handed(
        tmp_path,
        grid_rows=list(reversed(_grid_rows())),
        population_rows=list(reversed(_population())),
        census_rows=list(reversed(_census())),
        zone_rows=list(reversed(_zones())),
        land_use_areas=list(reversed(_areas())),
    )
    second = read_homes_sources(turned, parameters())
    assert first == second


def test_9_refusals_carry_no_value_path_cause_or_context(tmp_path, monkeypatch):
    value = handed(tmp_path)
    path = value.gatherings.path
    path.write_bytes(path.read_bytes() + b" ")
    _refused(
        "homes_gatherings_hash",
        lambda: read_homes_sources(value, parameters()),
    )

    def boom(*_args, **_kwargs):
        raise RuntimeError("SYN-secret /tmp/handed")

    monkeypatch.setattr(
        "eii_custodian.worldgen.residence.sources.read_gatherings", boom
    )
    error = _refused(
        "homes_sources_input",
        lambda: read_homes_sources(handed(tmp_path), parameters()),
    )
    assert "SYN-secret" not in str(error)
    assert "/tmp/handed" not in repr(error)


def test_10_printed_form_shows_no_value(tmp_path):
    value = handed(tmp_path)
    result = read_homes_sources(value, parameters())
    shown = " ".join(
        [
            repr(value),
            str(value),
            repr(value.gatherings),
            str(value.prices),
            repr(result),
            str(result),
        ]
    )
    for leak in (
        str(value.gatherings.path),
        value.gatherings.sha256,
        DISTRICT_A,
        MUNI_A,
        PERIOD,
    ):
        assert leak not in shown
    assert repr(value) == "HomesHanded()"
    assert repr(value.gatherings) == "HandedFile()"
    assert repr(result) == "HomesSources()"


def test_11_drift_comes_from_the_parameters(tmp_path):
    value = handed(tmp_path)
    base = parameters()
    moved = parameters(housing_split_drift="5")
    first = read_homes_sources(value, base)
    second = read_homes_sources(value, moved)
    census = {
        MUNI_A: {
            "family_housing": 50,
            "labour_accommodation": 45,
            "institution": 5,
        },
        MUNI_B: {
            "family_housing": 50,
            "labour_accommodation": 45,
            "institution": 5,
        },
    }
    totals = {MUNI_A: 100, MUNI_B: 100}
    assert first.capacities == housing_capacities(totals, census, "0")
    assert second.capacities == housing_capacities(totals, census, "5")
    assert first.capacities != second.capacities
    assert (
        first.capacities
        == municipal_part(_population(), _census(), base.housing_split_drift).capacities
    )
    assert (
        second.capacities
        == municipal_part(
            _population(), _census(), moved.housing_split_drift
        ).capacities
    )


def test_handed_wrong_type_refuses(tmp_path):
    _refused(
        "homes_sources_shape",
        lambda: read_homes_sources(object(), parameters()),  # type: ignore[arg-type]
    )


def test_parameters_wrong_type_refuses(tmp_path):
    _refused(
        "homes_sources_shape",
        lambda: read_homes_sources(handed(tmp_path), object()),  # type: ignore[arg-type]
    )


@pytest.mark.parametrize(
    "change,code",
    [
        ({"gatherings": object()}, "homes_sources_shape"),
        ({"price_period": 2025}, "homes_sources_shape"),
        ({"property_type": 1}, "homes_sources_shape"),
        ({"weights": object()}, "homes_sources_shape"),
        ({"grid_rows": object()}, "homes_sources_shape"),
        ({"land_use_areas": [("Zoning", "X")]}, "homes_sources_shape"),
        ({"population_rows": ["SYN-row"]}, "homes_sources_shape"),
        ({"census_rows": ["SYN-row"]}, "homes_sources_shape"),
        ({"zone_rows": ["SYN-row"]}, "homes_sources_shape"),
    ],
)
def test_handed_field_wrong_type_refuses(tmp_path, change, code):
    _refused(code, lambda: read_homes_sources(handed(tmp_path, **change), parameters()))


def test_handed_file_path_wrong_type_refuses(tmp_path):
    value = handed(tmp_path)
    broken = HandedFile("SYN-path", value.gatherings.sha256)  # type: ignore[arg-type]
    _refused(
        "homes_sources_shape",
        lambda: read_homes_sources(replace(value, gatherings=broken), parameters()),
    )


def test_handed_file_digest_wrong_type_refuses(tmp_path):
    value = handed(tmp_path)
    broken = HandedFile(value.gatherings.path, 1)  # type: ignore[arg-type]
    _refused(
        "homes_sources_shape",
        lambda: read_homes_sources(replace(value, gatherings=broken), parameters()),
    )


@pytest.mark.parametrize(
    "fault,code",
    [
        ("row", "homes_sources_field"),
        ("cell_missing", "homes_sources_field"),
        ("zone_type", "homes_sources_field"),
        ("zone_empty", "homes_sources_zone"),
        ("district_missing", "homes_sources_field"),
        ("district_type", "homes_sources_field"),
        ("municipality_type", "homes_sources_field"),
    ],
)
def test_grid_row_faults_refuse(tmp_path, fault, code):
    rows = _grid_rows()
    first = dict(rows[0])
    if fault == "row":
        rows[0] = "SYN-row"  # type: ignore[call-overload]
    elif fault == "cell_missing":
        first.pop("cell")
        rows[0] = first
    elif fault == "zone_type":
        first["zone_code"] = 1
        rows[0] = first
    elif fault == "zone_empty":
        first["zone_code"] = ""
        rows[0] = first
    elif fault == "district_missing":
        first.pop("district_key")
        rows[0] = first
    elif fault == "district_type":
        first["district_key"] = 1
        rows[0] = first
    else:
        first["municipality_code"] = 1
        rows[0] = first
    _refused(
        code, lambda: read_homes_sources(handed(tmp_path, grid_rows=rows), parameters())
    )


@settings(deadline=None)
@given(order=st.permutations((0, 1, 2, 3)))
def test_generated_grid_order(tmp_path_factory, order):
    folder = tmp_path_factory.mktemp("SYN-order")
    rows = _grid_rows()
    first = read_homes_sources(handed(folder), parameters())
    turned = handed(folder, grid_rows=[rows[index] for index in order])
    assert read_homes_sources(turned, parameters()) == first


class _Changing(Mapping):
    """A row that answers with its second form from the second reading on."""

    def __init__(self, first, later):
        self.forms, self.readings = [first, later], 0

    def _now(self):
        return self.forms[min(max(self.readings - 1, 0), 1)]

    def __getitem__(self, name):
        return self._now()[name]

    def __iter__(self):
        self.readings += 1
        return iter(self._now())

    def __len__(self):
        return len(self._now())


def test_r4_a_changing_row_cannot_pass_two_different_checks(tmp_path):
    """Zones cover A and B, the census A and C: no reading of one row fits both."""
    other = "SYN-MC"

    def moved(rows):
        return [
            {**row, "municipality_code": other}
            if row["municipality_code"] == MUNI_B
            else row
            for row in rows
        ]

    population = [
        _Changing(first, later)
        for first, later in zip(_population(), moved(_population()), strict=True)
    ]
    value = handed(tmp_path, population_rows=population, census_rows=moved(_census()))
    _refused("residents_places", lambda: read_homes_sources(value, parameters()))


@pytest.mark.parametrize(
    "name,rows",
    [
        ("grid_rows", _grid_rows),
        ("population_rows", _population),
        ("census_rows", _census),
        ("zone_rows", _zones),
    ],
)
def test_r4_every_handed_row_is_read_once(tmp_path, name, rows):
    watched = [_Changing(row, {}) for row in rows()]
    result = read_homes_sources(handed(tmp_path, **{name: watched}), parameters())
    assert result == read_homes_sources(handed(tmp_path), parameters())
    assert [row.readings for row in watched] == [1] * len(watched)


class _Refusing(Mapping):
    """A row whose reading raises a refusal with a held value and a cause."""

    def __getitem__(self, name):
        raise KeyError(name)

    def __len__(self):
        return 1

    def __iter__(self):
        raise WorldRefusal("homes_sources_zone", DISTRICT_A) from ValueError(MUNI_A)


@pytest.mark.parametrize(
    "name,code",
    [
        ("grid_rows", "homes_sources_field"),
        ("population_rows", "homes_sources_shape"),
        ("census_rows", "homes_sources_shape"),
        ("zone_rows", "homes_sources_shape"),
    ],
)
def test_r7_a_refusal_raised_by_a_row_keeps_nothing(tmp_path, name, code):
    value = handed(tmp_path, **{name: [_Refusing()]})
    _refused(code, lambda: read_homes_sources(value, parameters()))


@pytest.mark.parametrize("name", ["grid_rows", "zone_rows"])
def test_r7_a_row_with_another_key_type_refuses(tmp_path, name):
    rows = _grid_rows() if name == "grid_rows" else _zones()
    rows[0] = {**rows[0], 1: "SYN-row"}
    code = "homes_sources_field" if name == "grid_rows" else "homes_sources_shape"
    value = handed(tmp_path, **{name: rows})
    _refused(code, lambda: read_homes_sources(value, parameters()))


CALLED = {
    "level_targets": "residents_places",
    "municipal_part": "housing_share_out_of_range",
    "base_weights": "weight_frame_zone",
    "read_gatherings": "homes_gatherings_zone",
    "read_occupations": "homes_occupation_zone",
    "read_gathering_mapping": "homes_gatherings_mapping",
    "read_land_use": "homes_land_use_shape",
    "read_prices": "homes_prices_shape",
    "eligible_cells": "homes_land_use_conflict",
}


class _Word(str):
    __slots__ = ()


@pytest.mark.parametrize("name", CALLED)
def test_r7_only_the_readers_own_single_word_passes(tmp_path, monkeypatch, name):
    own = CALLED[name]
    cases = [
        ((own,), own),
        ((own, DISTRICT_A), "homes_sources_input"),
        ((DISTRICT_A,), "homes_sources_input"),
        ((_Word(own),), "homes_sources_input"),
        (("homes_labour_margin",), "homes_sources_input"),
        ((), "homes_sources_input"),
    ]
    value = handed(tmp_path)
    for given_words, code in cases:

        def refuse(*_args, _words=given_words, **_kwargs):
            raise WorldRefusal(*_words) from ValueError(MUNI_A)

        monkeypatch.setattr(sources, name, refuse)
        _refused(code, lambda: read_homes_sources(value, parameters()))


class _Throwing(WorldRefusal):
    @property
    def args(self):
        raise ValueError(DISTRICT_A)


class _Turning(WorldRefusal):
    """One word at the first look, a held value at every later one."""

    def __init__(self, own):
        self.own, self.looks = own, 0

    @property
    def args(self):
        self.looks += 1
        return (self.own if self.looks == 1 else DISTRICT_A,)


class _Words(tuple):
    """A sequence of one word that changes with each look at it."""

    __slots__ = ()

    def __getitem__(self, _place):
        return DISTRICT_A


class _Listed(WorldRefusal):
    def __init__(self, own):
        self.own = own

    @property
    def args(self):
        return _Words((self.own,))


@pytest.mark.parametrize("name", CALLED)
@pytest.mark.parametrize(
    "kind,passes", [(_Throwing, False), (_Turning, True), (_Listed, False)]
)
def test_r7_a_refusal_whose_words_cannot_be_trusted(
    tmp_path, monkeypatch, name, kind, passes
):
    own = CALLED[name]

    def refuse(*_args, **_kwargs):
        raise kind(own) from ValueError(MUNI_A)

    value = handed(tmp_path)
    monkeypatch.setattr(sources, name, refuse)
    code = own if passes else "homes_sources_input"
    error = _refused(code, lambda: read_homes_sources(value, parameters()))
    assert type(error) is WorldRefusal


@pytest.mark.parametrize(
    "name,foreign",
    [
        ("level_targets", "residents_partial"),
        ("level_targets", "residents_type"),
        ("municipal_part", "residents_partial"),
        ("read_gathering_mapping", "homes_gatherings_zone"),
    ],
)
def test_r7_a_word_of_another_reader_does_not_pass(
    tmp_path, monkeypatch, name, foreign
):
    def refuse(*_args, **_kwargs):
        raise WorldRefusal(foreign)

    value = handed(tmp_path)
    monkeypatch.setattr(sources, name, refuse)
    _refused("homes_sources_input", lambda: read_homes_sources(value, parameters()))


def _words_of(module, name):
    """The closed words that one function and what it calls in its module can say."""
    tree = ast.parse(inspect.getsource(module))
    parts = {
        target: node
        for node in tree.body
        for target in (
            [node.name]
            if isinstance(node, ast.FunctionDef | ast.ClassDef)
            else [one.id for one in getattr(node, "targets", []) if hasattr(one, "id")]
        )
    }
    seen, waiting, words = set(), [name], set()
    while waiting:
        part = waiting.pop()
        if part in seen or part not in parts or part == "REFUSALS":
            continue
        seen.add(part)
        for node in ast.walk(parts[part]):
            if isinstance(node, ast.Name):
                waiting.append(node.id)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if re.fullmatch(
                    r"(homes|weight|residents|housing)_[a-z_]+", node.value
                ):
                    words.add(node.value)
    return words


@pytest.mark.parametrize(
    "module,name,words",
    [
        (residents, "level_targets", "LEVEL_WORDS"),
        (residents, "municipal_part", "MUNICIPAL_WORDS"),
        (population_weights, "base_weights", "WEIGHT_WORDS"),
        (public, "read_gatherings", "GATHERING_WORDS"),
        (public, "read_occupations", "OCCUPATION_WORDS"),
        (public, "read_gathering_mapping", "MAPPING_WORDS"),
        (public, "read_land_use", "LAND_WORDS"),
        (public, "read_prices", "PRICE_WORDS"),
        (public, "eligible_cells", "CELL_WORDS"),
    ],
)
def test_r7_each_word_list_is_that_of_its_reader(module, name, words):
    """A reader that gains or loses a word shows here, not as a lost reason."""
    found = _words_of(module, name)
    if name == "municipal_part":  # it calls one function of another module
        found |= _words_of(margins, "housing_capacities")
    assert found == getattr(sources, words)


@pytest.mark.parametrize(
    "bad", ["land_use_areas", "population_rows", "census_rows", "zone_rows"]
)
def test_r8_every_outer_type_is_checked_before_a_row_is_taken(tmp_path, bad):
    taken = []

    def grid():
        taken.append("grid")
        yield from _grid_rows()

    value = handed(tmp_path, grid_rows=grid(), **{bad: object()})
    _refused("homes_sources_shape", lambda: read_homes_sources(value, parameters()))
    assert taken == []


def test_r8_each_handed_file_is_read_once(tmp_path, monkeypatch):
    value, rules = handed(tmp_path), parameters()
    opened = []
    real = Path.read_bytes

    def record(self):
        opened.append(self)
        return real(self)

    monkeypatch.setattr(Path, "read_bytes", record)
    read_homes_sources(value, rules)
    paths = [
        value.gatherings.path,
        value.occupations.path,
        value.gathering_mapping.path,
        value.land_use.path,
        value.prices.path,
    ]
    assert Counter(path for path in opened if path in paths) == Counter(paths)
