"""H3: invented inputs only; exact margins, hash-first readers, centre eligibility."""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from dataclasses import replace
from decimal import Decimal
from pathlib import Path
from random import Random

import duckdb
import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from shapely.geometry import Polygon, box

import h3
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.streams import stream
from eii_custodian.worldgen.residence import margins, public
from eii_custodian.worldgen.residence.classes import HousingClass, draw_classes
from eii_custodian.worldgen.residence.parameters import read_parameters

MANIFEST = Path(__file__).resolve().parents[2] / "worldgen/calibration_manifest.yaml"
KINDS = ("family_housing", "labour_accommodation", "institution")
ZONES = {str(i): f"M{(i - 1) // 2 + 1}" for i in range(1, 7)}
MAPPING_COLUMNS = (
    "size,source_field,unit,disjoint,basis,evidence,proposed_by,read_by,read_on".split(
        ","
    )
)
LAND_COLUMNS = "source_layer,zoning_code,published_designation,designation_source,class,proposed_by,read_by,read_on".split(
    ","
)
PRICE_COLUMNS = "district_key,municipality_code,period,property_type,deal_count,median_price_per_m2,as_of".split(
    ","
)


def _hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _csv(path, columns, rows):
    with path.open("w", newline="", encoding="utf-8") as target:
        writer = csv.DictWriter(target, fieldnames=columns)
        writer.writeheader()
        writer.writerows(rows)
    return path


def _mapping_rows():
    # Deliberately opposite to the proposed interpretation of the held layer.
    return [
        dict(zip(MAPPING_COLUMNS, row, strict=True))
        for row in (
            (
                "small",
                "labor_gathering",
                "gatherings",
                "yes",
                "inference",
                "SYN-evidence",
                "SYN-proposer",
                "SYN-reader",
                "2026-01-01",
            ),
            (
                "large",
                "Small_gathering",
                "gatherings",
                "yes",
                "published",
                "SYN-page",
                "SYN-proposer",
                "SYN-reader",
                "2026-01-01",
            ),
        )
    ]


def _mapping(tmp_path, rows=None):
    path = _csv(
        tmp_path / "mapping.csv",
        MAPPING_COLUMNS,
        _mapping_rows() if rows is None else rows,
    )
    return public.read_gathering_mapping(path, _hash(path))


def _payload(counts, zones=ZONES):
    return {
        "count": len(counts),
        "features": [
            {
                "attributes": {
                    "ZONE_NO": int(zone),
                    "MUNICIPAL_CODE": zones.get(str(zone), "M1"),
                    "OBJECTID": int(zone),
                    "Shape__Area": 1,
                    "Shape__Length": 1,
                    "labor_gathering": a,
                    "Small_gathering": b,
                },
                "geometry": {"rings": []},
            }
            for zone, (a, b) in counts.items()
        ],
    }


def _gatherings(tmp_path, counts, zones=ZONES):
    path = tmp_path / "gatherings.json"
    path.write_text(json.dumps(_payload(counts, zones)))
    return public.read_gatherings(path, _hash(path), zones)


def _caps(labour=(4, 8, 3), family=500):
    return {
        f"M{i}": dict(zip(KINDS, (family, cap, 0), strict=True))
        for i, cap in enumerate(labour, 1)
    }


def _classes(group_counts=(6, 3, 1)):
    people = {
        f"SYN-person-{group}-{i}": group
        for group, n in zip(("9", "8", "5"), group_counts, strict=True)
        for i in range(n)
    }
    return tuple(
        HousingClass(person, "labour_accommodation") for person in people
    ), people


def _allocate(tmp_path, n, counts, caps=None, parameters=None):
    return margins.zone_labour_totals(
        n,
        ZONES,
        _gatherings(tmp_path, counts),
        _mapping(tmp_path),
        _caps() if caps is None else caps,
        read_parameters(MANIFEST) if parameters is None else parameters,
    )


def _prices(path, rows):
    with duckdb.connect() as connection:
        connection.execute(
            "CREATE TABLE prices (district_key VARCHAR, municipality_code VARCHAR, period VARCHAR, property_type VARCHAR, deal_count INTEGER, median_price_per_m2 DECIMAL(12,2), as_of DATE)"
        )
        if rows:
            connection.executemany(
                "INSERT INTO prices VALUES (?, ?, ?, ?, ?, ?, ?)",
                [tuple(row[column] for column in PRICE_COLUMNS) for row in rows],
            )
        connection.table("prices").write_parquet(str(path))
    return path


def _price_row(
    district="D1", period="2025", kind="residential", deals=1, price=Decimal("12.50")
):
    return dict(
        zip(
            PRICE_COLUMNS,
            (
                district,
                "M1",
                period,
                kind,
                deals,
                price,
                "2026-01-01" if deals else None,
            ),
            strict=True,
        )
    )


def _land_rows(spec=(("Zoning", "X", "eligible"),)):
    return [
        dict(
            zip(
                LAND_COLUMNS,
                (
                    layer,
                    code,
                    "SYN-designation",
                    "SYN-source",
                    kind,
                    "SYN-proposer",
                    "SYN-reader",
                    "2026-01-01",
                ),
                strict=True,
            )
        )
        for layer, code, kind in spec
    ]


def _land(tmp_path, spec=(("Zoning", "X", "eligible"),)):
    path = _csv(tmp_path / "land.csv", LAND_COLUMNS, _land_rows(spec))
    return public.read_land_use(path, _hash(path))


def _cells():
    # Invented patch of the sphere: grid cells, never real records.
    centre = h3.latlng_to_cell(1, 1, 9)
    return {
        h3.str_to_int(cell): str(i % 6 + 1)
        for i, cell in enumerate(sorted(h3.grid_disk(centre, 3))[:24])
    }


def _centre(cell):
    lat, lon = h3.cell_to_latlng(h3.int_to_str(cell))
    return lon, lat


@pytest.mark.parametrize(
    "total,counts,drift,expected",
    [
        (100, (50, 45, 5), "0", (50, 45, 5)),
        (100, (50, 45, 5), "5", (45, 50, 5)),
        (10, (2, 1, 0), "0", (7, 3, 0)),
        (20, (3, 97, 0), "0", (1, 19, 0)),
        (100, (5, 95, 0), "5", (0, 100, 0)),
        (5, (1, 1, 0), "0", (3, 2, 0)),
        (1, (0, 1, 1), "0", (0, 1, 0)),
        (20, (3, 97, 0), "5", "housing_share_out_of_range"),
        (20, (97, 3, 0), "-5", "housing_share_out_of_range"),
    ],
)
def test_capacities_by_hand(total, counts, drift, expected):
    if isinstance(expected, str):
        with pytest.raises(WorldRefusal, match=f"^{expected}$"):
            margins.housing_capacities(
                {"M1": total}, {"M1": dict(zip(KINDS, counts, strict=True))}, drift
            )
        return
    result = margins.housing_capacities(
        {"M1": total}, {"M1": dict(zip(KINDS, counts, strict=True))}, drift
    )
    assert tuple(result["M1"][kind] for kind in KINDS) == expected
    assert sum(result["M1"].values()) == total


@pytest.mark.parametrize("counts,drift", [((3, 97, 0), "5"), ((97, 3, 0), "-5")])
@pytest.mark.parametrize("beside", [False, True])
def test_capacities_by_hand_refuse(counts, drift, beside):
    totals, census = {"M3": 20}, {"M3": dict(zip(KINDS, counts, strict=True))}
    if beside:
        totals.update(M1=100, M2=10)
        census.update(
            M1=dict(zip(KINDS, (50, 45, 5), strict=True)),
            M2=dict(zip(KINDS, (2, 1, 0), strict=True)),
        )
    with pytest.raises(WorldRefusal, match=r"^housing_share_out_of_range$"):
        margins.housing_capacities(totals, census, drift)


def test_labour_yields_to_the_anchored_total():
    parameters = read_parameters(MANIFEST)
    parameters = replace(
        parameters,
        residence_not_measured="0",
        labour_accommodation_share=dict.fromkeys(
            parameters.labour_accommodation_share, "0.90"
        ),
    )
    persons = [(f"SYN-person-{i}", "9") for i in range(100)]
    classes = draw_classes(persons, parameters, "SYN-yield")
    result = margins.yield_to_total(
        classes, dict(persons), _caps((20, 20, 20)), "SYN-yield"
    )
    assert Counter(row.housing_class for row in result.classes) == {
        "labour_accommodation": 60,
        "family_housing": 40,
    }
    assert result.yielded_total == 30 and result.yielded_by_group == {"9": 30}


def test_yield_by_hand():
    classes, groups = _classes()
    result = margins.yield_to_total(classes, groups, _caps((7, 0, 0)), "SYN-yield")
    assert result.yielded_total == 3
    assert result.yielded_by_group == {"9": 2, "8": 1, "5": 0}
    assert Counter(
        groups[row.person_id]
        for row in result.classes
        if row.housing_class == "labour_accommodation"
    ) == {"9": 4, "8": 2, "5": 1}


def test_yield_names_its_stream():
    classes, groups = _classes()
    result = margins.yield_to_total(classes, groups, _caps((7, 0, 0)), "SYN-yield")
    expected = set()
    for group, count in {"9": 2, "8": 1, "5": 0}.items():
        people = sorted(person for person in groups if groups[person] == group)
        stream("SYN-yield", f"homes.v1.yield:{group}").shuffle(people)
        expected.update(people[:count])
    assert {
        row.person_id for row in result.classes if row.housing_class == "family_housing"
    } == expected


def test_nothing_yields_is_reported():
    classes, groups = _classes()
    result = margins.yield_to_total(classes, groups, _caps(), "SYN-yield")
    assert result.classes == tuple(sorted(classes, key=lambda row: row.person_id))
    assert result.yielded_total == 0 and result.yielded_by_group == {
        "9": 0,
        "8": 0,
        "5": 0,
    }


@pytest.mark.parametrize("kind", ["family_housing", "unknown"])
def test_family_margin(kind):
    classes = tuple(HousingClass(f"SYN-person-{i}", kind) for i in range(4))
    with pytest.raises(WorldRefusal, match=r"^homes_family_margin$"):
        margins.yield_to_total(
            classes,
            {row.person_id: "9" for row in classes},
            _caps(family=1),
            "SYN-family",
        )


def test_unknown_never_changes():
    classes, groups = _classes()
    unknown = HousingClass("SYN-unknown", "unknown")
    result = margins.yield_to_total(
        (*classes, unknown),
        {**groups, unknown.person_id: "9"},
        _caps((0, 0, 0)),
        "SYN-yield",
    )
    assert unknown in result.classes and result.yielded_total == 10
    assert len(result.classes) == len(classes) + 1


def test_overflow_by_hand(tmp_path):
    parameters = replace(
        read_parameters(MANIFEST),
        persons_per_small_gathering="31",
        persons_per_large_gathering="31",
    )
    counts = {
        "1": (1, 1),
        "2": (0, 0),
        "3": (1, 0),
        "4": (0, 0),
        "5": (1, 0),
        "6": (0, 0),
    }
    result = _allocate(tmp_path, 10, counts, parameters=parameters)
    assert result.weights == {"1": 62, "2": 0, "3": 31, "4": 0, "5": 31, "6": 0}
    assert result.totals == {"1": 4, "2": 0, "3": 3, "4": 0, "5": 3, "6": 0}
    with pytest.raises(WorldRefusal, match=r"^homes_labour_margin$"):
        _allocate(tmp_path, 16, counts, parameters=parameters)
    simultaneous = _allocate(
        tmp_path, 10, {"1": (9, 0), "3": (9, 0), "5": (2, 0)}, _caps((2, 2, 10))
    )
    assert simultaneous.totals == {"1": 2, "2": 0, "3": 2, "4": 0, "5": 6, "6": 0}
    zero_counts = dict.fromkeys(ZONES, (0, 0))
    assert _allocate(tmp_path, 0, zero_counts).totals == dict.fromkeys(ZONES, 0)
    with pytest.raises(WorldRefusal, match=r"^homes_zone_weight_zero$"):
        _allocate(tmp_path, 1, zero_counts)
    # The brief's four-zone example, alongside the six-zone fixture above.
    four_zones = {"1": "M1", "2": "M1", "3": "M2", "4": "M3"}
    gatherings = _gatherings(
        tmp_path, {"1": (2, 0), "2": (0, 0), "3": (1, 0), "4": (1, 0)}, four_zones
    )
    mapping = _mapping(tmp_path)
    exact = margins.zone_labour_totals(
        10, four_zones, gatherings, mapping, _caps(), parameters
    )
    assert exact.weights == {"1": 62, "2": 0, "3": 31, "4": 31}
    assert exact.totals == {"1": 4, "2": 0, "3": 3, "4": 3}
    with pytest.raises(WorldRefusal, match=r"^homes_labour_margin$"):
        margins.zone_labour_totals(
            16, four_zones, gatherings, mapping, _caps(), parameters
        )


@settings(deadline=None)
@given(
    weights=st.lists(st.integers(0, 20), min_size=6, max_size=6),
    caps=st.lists(st.integers(0, 100), min_size=3, max_size=3),
    data=st.data(),
)
def test_municipal_overflow_moves_on(tmp_path_factory, weights, caps, data):
    room = sum(cap for i, cap in enumerate(caps) if sum(weights[i * 2 : i * 2 + 2]))
    count = data.draw(st.integers(0, min(room, 500)))
    result = _allocate(
        tmp_path_factory.mktemp("SYN-overflow"),
        count,
        {str(i + 1): (weight, 0) for i, weight in enumerate(weights)},
        _caps(caps),
    )
    assert sum(result.totals.values()) == count and set(result.totals) == set(ZONES)
    for i, cap in enumerate(caps, 1):
        assert (
            sum(n for zone, n in result.totals.items() if ZONES[zone] == f"M{i}") <= cap
        )
    assert all(n >= 0 for n in result.totals.values())


def test_simultaneous_overflow(tmp_path):
    result = _allocate(
        tmp_path, 10, {"1": (9, 0), "3": (9, 0), "5": (2, 0)}, _caps((2, 2, 10))
    )
    assert result.totals == {"1": 2, "2": 0, "3": 2, "4": 0, "5": 6, "6": 0}


def test_weighted_room_is_required(tmp_path):
    with pytest.raises(WorldRefusal, match=r"^homes_labour_margin$"):
        _allocate(tmp_path, 5, {"1": (1, 0)}, _caps((4, 10, 10)))


def test_weight_in_a_municipality_without_a_capacity(tmp_path):
    zones = {"1": "M1", "2": "M9"}
    mapping, parameters = _mapping(tmp_path), read_parameters(MANIFEST)
    weighted = _gatherings(tmp_path, {"1": (1, 0), "2": (1, 0)}, zones)
    with pytest.raises(WorldRefusal, match=r"^homes_labour_margin$"):
        margins.zone_labour_totals(3, zones, weighted, mapping, _caps(), parameters)
    # A zone without weight there loses nobody, and is still given back.
    empty = _gatherings(tmp_path, {"1": (1, 0), "2": (0, 0)}, zones)
    result = margins.zone_labour_totals(3, zones, empty, mapping, _caps(), parameters)
    assert result.totals == {"1": 3, "2": 0}


def test_zone_weight_from_gatherings(tmp_path):
    assert _allocate(tmp_path, 3, {"1": (3, 2), "3": (1, 1)}).weights["1"] == 62
    changed = replace(
        read_parameters(MANIFEST),
        persons_per_small_gathering="2",
        persons_per_large_gathering="10",
    )
    assert _allocate(tmp_path, 3, {"1": (3, 2)}, parameters=changed).weights["1"] == 26


def test_zero_weights(tmp_path):
    assert _allocate(tmp_path, 3, {"1": (0, 0), "3": (1, 1)}).totals["1"] == 0
    with pytest.raises(WorldRefusal, match=r"^homes_zone_weight_zero$"):
        _allocate(tmp_path, 1, dict.fromkeys(ZONES, (0, 0)))
    assert _allocate(tmp_path, 0, dict.fromkeys(ZONES, (0, 0))).totals == dict.fromkeys(
        ZONES, 0
    )


def test_empty_counts(tmp_path):
    counts = {
        "1": (None, 2),
        "2": (None, None),
        "3": (0, 0),
        "4": (3, None),
        "5": (1, 1),
    }
    gatherings = _gatherings(tmp_path, counts)
    assert gatherings.counts["1"] == {"labor_gathering": None, "Small_gathering": 2}
    assert gatherings.counts["2"] == {"labor_gathering": None, "Small_gathering": None}
    assert gatherings.counts["3"] == {"labor_gathering": 0, "Small_gathering": 0}
    assert "6" not in gatherings.counts
    assert (
        gatherings.one_empty_count,
        gatherings.both_empty_count,
        gatherings.absent_zone_count,
    ) == (2, 1, 1)
    assert _allocate(tmp_path, 0, counts).weights == {
        "1": 50,
        "2": 0,
        "3": 0,
        "4": 12,
        "5": 29,
        "6": 0,
    }


def test_mapping_alone_sets_sizes(tmp_path):
    gatherings = _gatherings(tmp_path, {"1": (3, 2)})
    first = _mapping(tmp_path)
    assert public.gathering_sizes(gatherings, first)["1"] == (3, 2)
    rows = _mapping_rows()
    rows[0]["source_field"], rows[1]["source_field"] = (
        rows[1]["source_field"],
        rows[0]["source_field"],
    )
    second = _mapping(tmp_path, rows)
    assert public.gathering_sizes(gatherings, second)["1"] == (2, 3)
    parameters = read_parameters(MANIFEST)
    assert (
        margins.zone_labour_totals(
            0, ZONES, gatherings, first, _caps(), parameters
        ).weights["1"]
        == 62
    )
    assert (
        margins.zone_labour_totals(
            0, ZONES, gatherings, second, _caps(), parameters
        ).weights["1"]
        == 83
    )
    assert (
        first.rows[0]["basis"] == "inference"
        and first.rows[0]["evidence"] == "SYN-evidence"
    )


def test_mapping_files_to_zone_weight(tmp_path):
    gatherings = _gatherings(tmp_path, {"1": (3, 2)})
    rows = _mapping_rows()
    parameters = read_parameters(MANIFEST)
    first = margins.zone_labour_totals(
        0, ZONES, gatherings, _mapping(tmp_path, rows), _caps(), parameters
    )
    assert first.weights["1"] == 62
    rows[0]["source_field"], rows[1]["source_field"] = (
        rows[1]["source_field"],
        rows[0]["source_field"],
    )
    second = margins.zone_labour_totals(
        0, ZONES, gatherings, _mapping(tmp_path, rows), _caps(), parameters
    )
    assert second.weights["1"] == 83


def test_price_selection(tmp_path):
    rows = [
        _price_row(),
        _price_row("D2", "2024"),
        _price_row("D3", kind="commercial"),
        _price_row("D4", deals=0, price=None),
    ]
    path = _prices(tmp_path / "prices.parquet", rows)
    result = public.read_prices(
        path, _hash(path), [f"D{i}" for i in range(1, 13)], "2025", "residential"
    )
    assert result.calculated_median_price_per_m2 == {"D1": Decimal("12.50")}
    assert result.missing_district_count == 11
    assert result.period == "2025" and result.property_type == "residential"
    assert result.sha256 == _hash(path)


def test_missing_or_changed_price_file(tmp_path):
    path = tmp_path / "absent.parquet"
    with pytest.raises(WorldRefusal, match=r"^homes_prices_missing$"):
        public.read_prices(path, "0" * 64, ["D1"], "2025", "residential")
    _prices(path, [_price_row()])
    digest = _hash(path)
    path.write_bytes(path.read_bytes() + b" ")
    with pytest.raises(WorldRefusal, match=r"^homes_prices_hash$"):
        public.read_prices(path, digest, ["D1"], "2025", "residential")


def test_land_use_list_is_closed(tmp_path):
    cell = next(iter(_cells()))
    with pytest.raises(WorldRefusal, match=r"^homes_land_use_unknown$"):
        public.eligible_cells(
            {cell: "1"}, [("Zoning", "FOREIGN", box(0, 0, 2, 2).wkb)], _land(tmp_path)
        )


def test_unknown_code_without_a_centre(tmp_path):
    with pytest.raises(WorldRefusal, match=r"^homes_land_use_unknown$"):
        public.eligible_cells(
            _cells(), [("Zoning", "FOREIGN", box(5, 5, 6, 6).wkb)], _land(tmp_path)
        )


@pytest.mark.parametrize(
    "case",
    ["touch", "edge", "none", "unclassified", "same", "different", "different_edge"],
)
def test_centre_decides(tmp_path, case):
    cell = next(iter(_cells()))
    x, y = _centre(cell)
    land = _land(
        tmp_path,
        (
            ("Zoning", "X", "eligible"),
            ("Zoning", "U", "unclassified"),
            ("Zoning", "N", "not_eligible"),
        ),
    )
    cover = box(x - 0.001, y - 0.001, x + 0.001, y + 0.001)
    if case == "touch":
        polygon = Polygon(
            [(lon, lat) for lat, lon in h3.cell_to_boundary(h3.int_to_str(cell))]
        )
        cover = polygon.intersection(box(x + 0.000001, y - 0.001, x + 0.001, y + 0.001))
    elif case in {"edge", "different_edge"}:
        cover = box(x, y - 0.001, x + 0.001, y + 0.001)
    elif case == "none":
        cover = box(5, 5, 6, 6)
    areas = [("Zoning", "U" if case == "unclassified" else "X", cover.wkb)]
    if case in {"same", "different", "different_edge"}:
        other = (
            box(x - 0.001, y - 0.001, x, y + 0.001)
            if case == "different_edge"
            else cover
        )
        areas.append(("Zoning", "X" if case == "same" else "N", other.wkb))
    if case.startswith("different"):
        with pytest.raises(WorldRefusal, match=r"^homes_land_use_conflict$"):
            public.eligible_cells({cell: "1"}, areas, land)
        return
    result = public.eligible_cells({cell: "1"}, areas, land)
    assert result.by_zone == {"1": (cell,) if case in {"edge", "same"} else ()}
    assert result.unclassified_count == int(case == "unclassified")
    assert result.uncovered_count == int(case in {"touch", "none"})
    assert result.not_eligible_count == 0


def test_one_code_on_two_layers(tmp_path):
    land = _land(
        tmp_path,
        (
            ("Zoning", "X", "eligible"),
            ("Khor_Wakra_Zoning", "X", "not_eligible"),
            ("Zoning", " ", "unclassified"),
            ("Zoning", " X", "not_eligible"),
        ),
    )
    cell = next(iter(_cells()))
    for layer, code, admitted, rejected, unclassified in [
        ("Zoning", "X", True, 0, 0),
        ("Khor_Wakra_Zoning", "X", False, 1, 0),
        ("Zoning", " ", False, 0, 1),
        ("Zoning", " X", False, 1, 0),
    ]:
        result = public.eligible_cells(
            {cell: "1"}, [(layer, code, box(0, 0, 2, 2).wkb)], land
        )
        assert result.by_zone == {"1": (cell,) if admitted else ()}
        assert (
            result.not_eligible_count == rejected
            and result.unclassified_count == unclassified
        )


def test_order_does_not_matter(tmp_path):
    classes, groups = _classes()
    expected = margins.yield_to_total(classes, groups, _caps((7, 0, 0)), "SYN-order")
    counts = {
        "1": (3, 2),
        "2": (1, 1),
        "3": (1, 1),
        "4": (2, 2),
        "5": (1, 0),
        "6": (0, 1),
    }
    gatherings, mapping = _gatherings(tmp_path, counts), _mapping(tmp_path)
    parameters = read_parameters(MANIFEST)
    expected_totals = margins.zone_labour_totals(
        12, ZONES, gatherings, mapping, _caps(), parameters
    )
    cells, areas = (
        _cells(),
        [("Zoning", "X", box(0, 0, 2, 2).wkb), ("Zoning", "X", box(0, 0, 3, 3).wkb)],
    )
    land = _land(tmp_path)
    expected_cells = public.eligible_cells(cells, areas, land)
    for seed in range(5):
        rng, shuffled = Random(seed), list(classes)
        rng.shuffle(shuffled)
        assert (
            margins.yield_to_total(
                shuffled,
                dict(reversed(list(groups.items()))),
                dict(reversed(list(_caps((7, 0, 0)).items()))),
                "SYN-order",
            )
            == expected
        )
        zone_rows, count_rows, cell_rows = (
            list(ZONES.items()),
            list(counts.items()),
            list(cells.items()),
        )
        rng.shuffle(zone_rows)
        rng.shuffle(count_rows)
        rng.shuffle(cell_rows)
        g = _gatherings(tmp_path, dict(count_rows))
        assert (
            margins.zone_labour_totals(
                12, dict(zone_rows), g, mapping, _caps(), parameters
            )
            == expected_totals
        )
        rng.shuffle(areas)
        assert public.eligible_cells(dict(cell_rows), areas, land) == expected_cells


MAPPING_FAULTS = [
    "missing",
    "hash",
    "decode",
    "columns",
    "duplicate_column",
    "extra_cell",
    "empty_cell",
    "row_missing",
    "row_extra",
    "size",
    "source_field",
    "same_field",
    "unit",
    "disjoint",
    "basis",
    "same_reader",
    "negative",
    "negative_large",
]


@pytest.mark.parametrize("fault", MAPPING_FAULTS)
def test_gathering_mapping(tmp_path, fault):
    rows, columns = _mapping_rows(), list(MAPPING_COLUMNS)
    if fault == "columns":
        columns = columns[:-1]
        for row in rows:
            row.pop("read_on")
    elif fault == "duplicate_column":
        columns[-1] = columns[0]
        for row in rows:
            row.pop("read_on")
    elif fault == "row_missing":
        rows.pop()
    elif fault == "row_extra":
        rows.append(rows[0].copy())
    elif fault in {"size", "source_field", "unit", "disjoint", "basis"}:
        rows[0][fault] = "SYN-foreign"
    elif fault == "same_field":
        rows[1]["source_field"] = rows[0]["source_field"]
    elif fault == "same_reader":
        rows[0]["read_by"] = rows[0]["proposed_by"]
    elif fault == "empty_cell":
        rows[0]["evidence"] = ""
    path = _csv(tmp_path / "mapping.csv", columns, rows)
    if fault == "decode":
        path.write_bytes(b"\xff")
    elif fault == "extra_cell":
        path.write_text(
            path.read_text().replace("SYN-evidence,", "SYN-evidence,extra,", 1)
        )
    digest = _hash(path)
    if fault == "missing":
        path = tmp_path / "absent.csv"
    elif fault == "hash":
        digest = "0" * 64
    with pytest.raises(WorldRefusal, match=r"^homes_gatherings_mapping$"):
        if fault in {"negative", "negative_large"}:
            _gatherings(tmp_path, {"1": (-1, 2) if fault == "negative" else (3, -1)})
        else:
            public.read_gathering_mapping(path, digest)


READER_FAULTS = (
    [
        ("prices", fault, "homes_prices_" + code)
        for fault, code in [
            ("missing", "missing"),
            ("hash", "hash"),
            ("decode", "shape"),
            ("columns", "shape"),
            ("duplicate", "shape"),
            ("zero_price", "shape"),
            ("negative_price", "shape"),
            ("median_no_deals", "shape"),
            ("negative_deals", "shape"),
            ("missing_median", "shape"),
            ("empty_key", "shape"),
            ("null_key", "shape"),
        ]
    ]
    + [
        ("gatherings", fault, "homes_gatherings_" + code)
        for fault, code in [
            ("missing", "missing"),
            ("hash", "hash"),
            ("decode", "shape"),
            ("columns", "shape"),
            ("duplicate", "shape"),
            ("type", "shape"),
            ("missing_field", "shape"),
            ("count_mismatch", "shape"),
            ("zone", "zone"),
            ("negative", "mapping"),
        ]
    ]
    + [
        ("land", fault, "homes_land_use_" + code)
        for fault, code in [
            ("missing", "missing"),
            ("hash", "hash"),
            ("decode", "shape"),
            ("columns", "shape"),
            ("duplicate", "shape"),
            ("class", "shape"),
            ("same_reader", "shape"),
            ("empty_cell", "shape"),
            ("empty_code", "shape"),
            ("layer", "shape"),
            ("utf8", "shape"),
            ("ragged", "shape"),
        ]
    ]
)


@pytest.mark.parametrize(
    "reader,fault,code", READER_FAULTS, ids=[f"{r}-{f}" for r, f, _ in READER_FAULTS]
)
def test_readers_refuse(tmp_path, reader, fault, code):
    path = tmp_path / "handed"
    if reader == "prices":
        rows = [_price_row()]
        if fault == "duplicate":
            rows.append(rows[0].copy())
        for name, value in {
            "zero_price": 0,
            "negative_price": -1,
            "missing_median": None,
        }.items():
            if fault == name:
                rows[0]["median_price_per_m2"] = value
        if fault == "median_no_deals":
            rows[0]["deal_count"] = 0
        elif fault == "negative_deals":
            rows[0]["deal_count"] = -1
        elif fault in {"empty_key", "null_key"}:
            rows[0]["district_key"] = "" if fault == "empty_key" else None
        _prices(path, rows)
        if fault == "columns":
            with duckdb.connect() as connection:
                connection.execute("CREATE TABLE prices (district_key VARCHAR)")
                connection.execute("INSERT INTO prices VALUES ('D1')")
                connection.table("prices").write_parquet(str(path))
    elif reader == "gatherings":
        document = _payload({"1": (3, 2)})
        row = document["features"][0]["attributes"]
        if fault == "columns":
            row["SYN-extra"] = 1
        elif fault == "duplicate":
            document["features"].append(document["features"][0])
            document["count"] = 2
        elif fault == "type":
            row["labor_gathering"] = "3"
        elif fault == "missing_field":
            row.pop("Small_gathering")
        elif fault == "count_mismatch":
            document["count"] = 2
        elif fault == "zone":
            row["ZONE_NO"] = 7
        elif fault == "negative":
            row["labor_gathering"] = -1
        path.write_text(json.dumps(document))
    else:
        rows, columns = _land_rows(), list(LAND_COLUMNS)
        if fault == "columns":
            columns.pop()
            rows[0].pop("read_on")
        elif fault == "duplicate":
            rows.append(rows[0].copy())
        elif fault in {"class", "layer"}:
            rows[0]["class" if fault == "class" else "source_layer"] = "SYN-foreign"
        elif fault == "same_reader":
            rows[0]["read_by"] = rows[0]["proposed_by"]
        elif fault in {"empty_cell", "empty_code"}:
            rows[0][
                "designation_source" if fault == "empty_cell" else "zoning_code"
            ] = ""
        _csv(path, columns, rows)
    if fault == "decode":
        path.write_bytes(b"SYN-bad-shape")
    elif fault == "utf8":
        path.write_bytes(b"\xff")
    elif fault == "ragged":
        path.write_text(path.read_text().replace("SYN-source,", "SYN-source,extra,", 1))
    digest = _hash(path)
    if fault == "missing":
        path = tmp_path / "absent"
    elif fault == "hash":
        digest = "0" * 64
    with pytest.raises(WorldRefusal, match=f"^{code}$") as caught:
        if reader == "prices":
            public.read_prices(path, digest, ["D1"], "2025", "residential")
        elif reader == "gatherings":
            public.read_gatherings(path, digest, ZONES)
        else:
            public.read_land_use(path, digest)
    assert str(caught.value) == code and caught.value.__cause__ is None
    if caught.value.__context__ is not None:
        assert caught.value.__suppress_context__


@pytest.mark.parametrize("kind", ["yield", "mapping", "land"])
def test_no_value_in_text(tmp_path, capsys, kind):
    classes, groups = _classes()
    person = next(iter(groups))
    if kind == "yield":
        result = margins.yield_to_total(classes, groups, _caps((7, 0, 0)), "SYN-yield")
    elif kind == "mapping":
        rows = _mapping_rows()
        rows[0]["proposed_by"] = person
        result = _mapping(tmp_path, rows)
        assert result.rows[0]["proposed_by"] == person
    else:
        rows = _land_rows()
        rows[0]["proposed_by"] = person
        path = _csv(tmp_path / "land.csv", LAND_COLUMNS, rows)
        result = public.read_land_use(path, _hash(path))
        assert result.rows[0]["proposed_by"] == person
    assert all(
        person not in str(result) and person not in repr(result) for person in groups
    )
    captured = capsys.readouterr()
    assert captured.out == "" and captured.err == ""


@settings(deadline=None)
@given(
    counts=st.lists(
        st.tuples(
            st.one_of(st.none(), st.integers(0, 50)),
            st.one_of(st.none(), st.integers(0, 50)),
        ),
        min_size=6,
        max_size=6,
    )
)
def test_generated_gathering_nulls(tmp_path_factory, counts):
    tmp_path = tmp_path_factory.mktemp("SYN-nulls")
    result = _gatherings(tmp_path, dict(zip(ZONES, counts, strict=True)))
    assert result.one_empty_count == sum((a is None) != (b is None) for a, b in counts)
    assert result.both_empty_count == sum(a is None and b is None for a, b in counts)
    assert result.absent_zone_count == 0
    assert public.gathering_sizes(result, _mapping(tmp_path)) == dict(
        zip(ZONES, counts, strict=True)
    )


def test_no_reviewed_real_list_is_added():
    folder = MANIFEST.parent.parent / "src/eii_custodian/worldgen/residence"
    assert list(folder.glob("*.csv")) == []


@pytest.mark.parametrize("fault", ["keys", "negative", "bool", "empty", "drift"])
def test_capacities_invalid(tmp_path, fault):
    totals = {"M1": 10}
    counts = {"M1": dict(zip(KINDS, (2, 1, 0), strict=True))}
    drift = "0"
    if fault == "keys":
        counts = {}
    elif fault == "negative":
        counts["M1"]["family_housing"] = -1
    elif fault == "bool":
        totals["M1"] = True
    elif fault == "empty":
        counts["M1"] = dict.fromkeys(KINDS, 0)
    else:
        drift = "SYN-foreign"
    with pytest.raises(WorldRefusal, match=r"^housing_share_out_of_range$"):
        margins.housing_capacities(totals, counts, drift)


@pytest.mark.parametrize(
    "fault,code",
    [
        ("duplicate", "homes_person_duplicate"),
        ("person_set", "homes_person_set"),
        ("group", "homes_group_unknown"),
        ("class", "homes_class_infeasible"),
    ],
)
def test_yield_invalid(fault, code):
    classes, groups = _classes()
    if fault == "duplicate":
        classes = (*classes, classes[0])
    elif fault == "person_set":
        groups.pop(classes[0].person_id)
    elif fault == "group":
        groups[classes[0].person_id] = "0"
    else:
        classes = (replace(classes[0], housing_class="SYN-foreign"), *classes[1:])
    with pytest.raises(WorldRefusal, match=f"^{code}$"):
        margins.yield_to_total(classes, groups, _caps(), "SYN-yield")


@pytest.mark.parametrize("value", ["SYN-foreign", "-1", "1/0"])
def test_weight_factor_refuses(tmp_path, value):
    parameters = replace(read_parameters(MANIFEST), persons_per_small_gathering=value)
    with pytest.raises(WorldRefusal, match=r"^invalid_calibration$"):
        _allocate(tmp_path, 0, {"1": (1, 1)}, parameters=parameters)


@pytest.mark.parametrize("count", [-1, True])
def test_labour_count_invalid(tmp_path, count):
    with pytest.raises(WorldRefusal, match=r"^homes_labour_margin$"):
        _allocate(tmp_path, count, {"1": (1, 1)})


def test_hash_compared_before_values(tmp_path, monkeypatch):
    def parsed_early(*args):
        raise AssertionError("parser called before hash admission")

    path = tmp_path / "unparsed"
    path.write_bytes(b"SYN-not-a-table")
    monkeypatch.setattr(public, "read_parquet", parsed_early, raising=False)
    monkeypatch.setattr(public, "layer_rows", parsed_early, raising=False)
    monkeypatch.setattr(public, "_csv", parsed_early, raising=False)
    with pytest.raises(WorldRefusal, match=r"^homes_prices_hash$"):
        public.read_prices(path, "0" * 64, ["D1"], "2025", "residential")
    with pytest.raises(WorldRefusal, match=r"^homes_gatherings_hash$"):
        public.read_gatherings(path, "0" * 64, ZONES)
    with pytest.raises(WorldRefusal, match=r"^homes_gatherings_mapping$"):
        public.read_gathering_mapping(path, "0" * 64)
    with pytest.raises(WorldRefusal, match=r"^homes_land_use_hash$"):
        public.read_land_use(path, "0" * 64)


def test_empty_price_columns(tmp_path):
    path = tmp_path / "empty.parquet"
    _prices(path, [])
    assert (
        public.read_prices(
            path, _hash(path), ["D1"], "2025", "residential"
        ).missing_district_count
        == 1
    )
    with duckdb.connect() as connection:
        connection.execute("CREATE TABLE missing_columns (district_key VARCHAR)")
        connection.table("missing_columns").write_parquet(str(path))
    with pytest.raises(WorldRefusal, match=r"^homes_prices_shape$"):
        public.read_prices(path, _hash(path), ["D1"], "2025", "residential")
