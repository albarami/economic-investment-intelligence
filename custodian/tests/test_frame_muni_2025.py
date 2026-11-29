"""The live frame reads the 2025 municipal polygons and records agreement.

Invented squares only. The licensed archive is the seventh-pass world, or an
eight-municipality world of the same shape when a test needs eight keys.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

from custodian.tests.fixtures.frame.muni_2025 import eight, square, store
from custodian.tests.test_frame_census import entry
from custodian.tests.test_frame_seventh import seventh_build
from custodian.tests.test_source_completeness import failures, receipt

from eii_custodian.publicdata import completeness as completeness
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.frame.build import build_frame
from eii_custodian.publicdata.frame.checks import FrameError
from eii_custodian.publicdata.frame.crosswalk import municipality_key, read_csv
from eii_custodian.publicdata.frame.geometry import Boundary
from eii_custodian.publicdata.frame.municipality_output import write_municipality_output

_RETRIEVED = "2026-11-14T00:00:00Z"
_HALF = (
    "bnd_muni_2025: municipality 9: equal=false "
    "licensed_share=0.5000 published_share=0.5000"
)
_HALF_SUMMARY = "bnd_muni_2025: compared 1 of 1 municipality keys with bnd_hdx; equal 0"
_SQUARE = ((0.0, 0.0), (0.04, 0.0), (0.04, 0.04), (0.0, 0.04), (0.0, 0.0))
_HALF_RING = ((0.02, 0.0), (0.06, 0.0), (0.06, 0.04), (0.02, 0.04), (0.02, 0.0))
_BOWTIE = ((0.0, 0.0), (0.04, 0.04), (0.04, 0.0), (0.0, 0.04), (0.0, 0.0))
_SPELLING = "Unmapped invented label"


def _ring(points):
    return [[lon, lat] for lon, lat in points]


def _row(name, ring, **extra):
    row = {
        "name": name,
        "geo_point": {"lat": 0.02, "lon": 0.02},
        "geo_shape": {
            "type": "Feature",
            "properties": {},
            "geometry": {"type": "Polygon", "coordinates": [_ring(ring)]},
        },
    }
    row.update(extra)
    return row


def _one(tmp_path, payload):
    prepared = seventh_build.__wrapped__(tmp_path)
    source = entry("bnd_muni_2025")
    digest = store(prepared.cache, source, payload)
    entries = (*prepared.entries, source)
    return prepared, entries, digest


def _build(prepared, entries):
    return build_frame(prepared.cache, entries, prepared.review)


def _lines(result):
    return [line for line in result.report if line.startswith("bnd_muni_2025:")]


def _agreement():
    from shapely.geometry import MultiPolygon, box

    from eii_custodian.publicdata.frame import geometry

    function = getattr(geometry, "municipality_agreement", None)
    if function is None:
        return None
    licensed = box(0, 0, 0.04, 0.04)
    published = {
        "1": box(0, 0, 0.04, 0.04),
        "2": box(0.02, 0, 0.06, 0.04),
        "3": box(0.01, 0.01, 0.03, 0.03),
        "4": MultiPolygon([box(0, 0, 0.02, 0.04), box(0.03, 0, 0.05, 0.04)]),
    }

    def boundary(key, polygon):
        return Boundary(key, "Invented", "اسم تجريبي", key, polygon)

    return function(
        [boundary(key, licensed) for key in published],
        [boundary(key, published[key]) for key in published],
    )


def test_agreement_shares_on_invented_squares():
    """Identical, half, inside and MultiPolygon shares are measured, not tuned."""
    rows = _agreement()
    inside = None if rows is None else next(row for row in rows if row.key == "3")
    assert (
        inside is not None
        and inside.equal is False
        and inside.licensed_share == Decimal("0.2500")
        and inside.published_share == Decimal("1.0000")
    )
    by_key = {row.key: row for row in rows}
    assert (
        by_key["1"].equal,
        by_key["1"].licensed_share,
        by_key["1"].published_share,
    ) == (
        True,
        Decimal("1.0000"),
        Decimal("1.0000"),
    )
    assert (
        by_key["2"].equal,
        by_key["2"].licensed_share,
        by_key["2"].published_share,
    ) == (
        False,
        Decimal("0.5000"),
        Decimal("0.5000"),
    )
    assert (
        by_key["4"].equal,
        by_key["4"].licensed_share,
        by_key["4"].published_share,
    ) == (
        False,
        Decimal("0.7500"),
        Decimal("0.7500"),
    )


def test_zero_area_refuses():
    from shapely.geometry import Polygon

    from eii_custodian.publicdata.frame import geometry

    function = getattr(geometry, "municipality_agreement", None)
    empty = Polygon([(0, 0), (1, 0), (0, 0)])
    _call(
        lambda: function(
            [Boundary("1", "Invented", "اسم تجريبي", "1", empty)],
            [Boundary("1", "Invented", "اسم تجريبي", "1", empty)],
        ),
        FrameError,
        "bnd_muni_2025: zero area",
    )


def test_live_half_overlap_records_agreement_and_stores_the_receipt(tmp_path):
    payload = [_row("Invented municipality", _HALF_RING)]
    prepared, entries, digest = _one(tmp_path, payload)
    result = _call(lambda: _build(prepared, entries))
    assert _lines(result) == [_HALF, _HALF_SUMMARY]
    assert result.sources["bnd_muni_2025"]["sha256"] == digest
    assert result.sources["bnd_muni_2025"]["source_id"] == "bnd_muni_2025"
    assert not any("cache_shape_unconfirmed" in line for line in _lines(result))


def test_published_2025_label_resolves_to_code_6():
    from custodian.tests.repository_root import repository_root

    review = repository_root(Path(__file__)) / "custodian/publicdata/review"
    try:
        key = municipality_key(
            "Al Khor and Al Dakhira", read_csv(review / "municipality_names.csv")
        )
    except FrameError:
        key = ""
    assert key == "6"
    assert "Al Khor and Al Dakhira" not in key


def test_adapter_credits_municipality_to_the_2025_source(tmp_path, monkeypatch):
    from custodian.tests.test_production_adapters import context

    from eii_custodian.publicdata.building_inputs import BUILDING_MANIFEST_RELATIVE
    from eii_custodian.publicdata.heights.model import BUILDINGS_RELATIVE

    payload = [_row("Invented municipality", _HALF_RING)]
    prepared, entries, _digest = _one(tmp_path, payload)
    places = prepared.cache / "places_s2_t06"
    places.mkdir()
    for name in (
        "pub_place.jsonl",
        "pub_place_verification.jsonl",
        "place_points.json",
        "build_report.json",
        "flagship_check.json",
    ):
        (places / name).write_text("[]\n", encoding="utf-8")
    building = prepared.cache.parent / BUILDINGS_RELATIVE
    manifest = prepared.cache.parent / BUILDING_MANIFEST_RELATIVE

    def _buildings(*_args, **_kwargs):
        building.parent.mkdir(parents=True, exist_ok=True)
        building.write_text("{}\n", encoding="utf-8")
        manifest.write_text("{}\n", encoding="utf-8")

    monkeypatch.setattr(
        "eii_custodian.publicdata.buildings.build_buildings", _buildings
    )
    monkeypatch.setattr(
        "eii_custodian.publicdata.building_inputs.verify_building_manifest",
        lambda *_args, **_kwargs: {},
    )
    build = context(prepared.cache, entries)
    build.review = prepared.review
    build.reviewed_selections()
    build.frame()
    source = next(row for row in entries if row.source_id == "bnd_muni_2025")
    assert source.key in build.table_sources["municipality"]
    record = completeness.check(
        entries=[source],
        pack=completeness.Pack({source.source_id: ()}, frozenset()),
        inventory={source.source_id: ()},
        catalogue={"municipality"},
        receipts={source.key: build.frame_result.sources["bnd_muni_2025"]},
        outputs={source.key: ("municipality",)},
        absences={},
        cached_source_ids=(),
    )
    assert {"id": source.key, "state": "in use", "reason": ""} in record
    assert not failures(record)


def test_bnd_geob_declares_no_release_table():
    row = next(item for item in load_registry() if item.key == "bnd_geob")
    assert row.release_tables == ()


def test_completeness_passes_bnd_geob_with_nothing_credited():
    row = next(item for item in load_registry() if item.key == "bnd_geob")
    record = completeness.check(
        entries=[row],
        pack=completeness.Pack({row.source_id: ()}, frozenset()),
        inventory={row.source_id: ()},
        catalogue={"zone"},
        receipts={row.key: receipt(row)},
        outputs={},
        absences={},
        cached_source_ids=(),
    )
    assert {"id": row.key, "state": "in use", "reason": ""} in record
    assert not [item for item in failures(record) if item["id"] == row.key]


def _call(function, expected_type=None, expected_text=""):
    """Make absent and wrong exceptions fail at explicit test assertions."""
    caught = None
    result = None
    try:
        result = function()
    except Exception as error:
        caught = error
    assert (type(caught) if caught is not None else None) is expected_type
    if expected_type is not None:
        assert str(caught) == expected_text
        return caught
    return result


def _assert_refusal(tmp_path, payload, expected, *, forbidden):
    prepared, entries, _digest = _one(tmp_path, payload)
    caught = _call(lambda: _build(prepared, entries), FrameError, expected)
    for token in forbidden:
        assert token not in str(caught)


def test_unresolved_name_refuses(tmp_path):
    _assert_refusal(
        tmp_path,
        [_row(_SPELLING, _SQUARE)],
        "bnd_muni_2025: unmapped name",
        forbidden=(_SPELLING, "0.02"),
    )


def test_two_rows_one_key_refuses(tmp_path):
    _assert_refusal(
        tmp_path,
        [
            _row("Invented municipality", _SQUARE),
            _row("Different invented spelling", _SQUARE),
        ],
        "bnd_muni_2025: duplicate key 9",
        forbidden=("Invented municipality", "Different invented spelling", "0.04"),
    )


def test_seven_rows_name_the_missing_key(tmp_path):
    rows = [
        _row(f"Invented municipality {index}", square(index)) for index in range(1, 8)
    ]
    prepared, entries, _digest = eight(tmp_path, rows)
    from eii_custodian.publicdata.frame.muni_2025 import published_boundaries

    expected = "bnd_muni_2025: missing keys 8"
    _call(
        lambda: published_boundaries(
            rows,
            read_csv(prepared.review / "municipality_names.csv"),
            {str(index) for index in range(1, 9)},
        ),
        FrameError,
        expected,
    )
    caught = _call(lambda: _build(prepared, entries), FrameError, expected)
    assert "Invented municipality 8" not in str(caught)


def test_ninth_row_names_the_extra_key(tmp_path):
    rows = [
        _row(f"Invented municipality {index}", square(index)) for index in range(1, 9)
    ]
    rows.append(_row("Outside invented", square(1)))
    prepared, entries, _digest = eight(
        tmp_path, rows, extra_names=("Outside invented,SYN-X",)
    )
    expected = "bnd_muni_2025: extra keys SYN-X"
    caught = _call(lambda: _build(prepared, entries), FrameError, expected)
    assert "Outside invented" not in str(caught)


def test_shape_fails_the_form_check(tmp_path):
    row = _row("Invented municipality", _SQUARE)
    row["geo_shape"] = {
        "type": "Feature",
        "geometry": {"type": "Point", "coordinates": [0, 0]},
    }
    _assert_refusal(
        tmp_path,
        [row],
        "bnd_muni_2025: shape",
        forbidden=("Point", "0, 0", "Invented municipality"),
    )


def test_self_crossing_ring_refuses(tmp_path):
    _assert_refusal(
        tmp_path,
        [_row("Invented municipality", _BOWTIE)],
        "bnd_muni_2025: invalid geometry",
        forbidden=("0.04", "Invented municipality"),
    )


def test_extra_row_key_refuses(tmp_path):
    _assert_refusal(
        tmp_path,
        [_row("Invented municipality", _SQUARE, note="SYN-extra")],
        "bnd_muni_2025: extra row key",
        forbidden=("note", "SYN-extra", "Invented municipality"),
    )


def test_payload_not_a_list_refuses(tmp_path):
    _assert_refusal(
        tmp_path,
        {"name": "Invented municipality"},
        "bnd_muni_2025: payload is not a list",
        forbidden=("Invented municipality",),
    )


def test_row_not_an_object_refuses(tmp_path):
    _assert_refusal(
        tmp_path,
        ["SYN-not-a-row"],
        "bnd_muni_2025: row is not an object",
        forbidden=("SYN-not-a-row",),
    )


def test_missing_row_key_refuses(tmp_path):
    row = _row("Invented municipality", _SQUARE)
    del row["geo_point"]
    _assert_refusal(
        tmp_path,
        [row],
        "bnd_muni_2025: missing row key",
        forbidden=("geo_point", "Invented municipality"),
    )


def test_name_must_be_a_non_empty_string(tmp_path):
    _assert_refusal(
        tmp_path,
        [_row("", _SQUARE)],
        "bnd_muni_2025: name",
        forbidden=("0.02",),
    )


def test_skipped_2025_row_keeps_its_skip_line(tmp_path):
    """Coverage of the skip the base already holds."""
    from dataclasses import replace

    prepared = seventh_build.__wrapped__(tmp_path)
    source = replace(entry("bnd_muni_2025"), skip_reason="SYN-disabled")
    result = build_frame(prepared.cache, (*prepared.entries, source), prepared.review)
    assert "bnd_muni_2025: SYN-disabled" in result.report
    assert "bnd_muni_2025" not in result.sources
    assert not any(
        line.startswith("bnd_muni_2025: municipality") for line in result.report
    )


def test_released_municipality_rows_ignore_the_2025_source(tmp_path):
    """Coverage: released rows and municipality output bytes stay the licensed source."""
    (tmp_path / "without").mkdir()
    (tmp_path / "with").mkdir()
    without = seventh_build.__wrapped__(tmp_path / "without")()
    payload = [_row("Invented municipality", _SQUARE)]
    prepared, entries, _digest = _one(tmp_path / "with", payload)
    with_source = _build(prepared, entries)
    assert [row["source_id"] for row in with_source.tables["municipality"]] == [
        "bnd_hdx"
    ]
    assert [row["source_id"] for row in without.tables["municipality"]] == ["bnd_hdx"]
    left = [
        (row["municipality_code"], row["name_en"], row["name_ar"], row["source_id"])
        for row in without.tables["municipality"]
    ]
    right = [
        (row["municipality_code"], row["name_en"], row["name_ar"], row["source_id"])
        for row in with_source.tables["municipality"]
    ]
    assert left == right
    for plain, other in zip(
        without.tables["municipality"], with_source.tables["municipality"], strict=True
    ):
        assert plain["geometry"].equals(other["geometry"])
    first = tmp_path / "out-a"
    second = tmp_path / "out-b"
    write_municipality_output(first, without.tables["municipality"], without.sources)
    write_municipality_output(
        second, with_source.tables["municipality"], with_source.sources
    )
    assert (first / "frame_s2_t02" / "municipalities.json").read_bytes() == (
        second / "frame_s2_t02" / "municipalities.json"
    ).read_bytes()


def test_frame_grid_without_output_has_no_exception_or_writes(tmp_path):
    from custodian.tests.test_frame_grid_read_only import _tree

    from eii_custodian.publicdata.fetch.snapshots import reviewed_selections
    from eii_custodian.publicdata.frame.build import inspect_cache
    from eii_custodian.publicdata.frame.live import frame_grid

    prepared = seventh_build.__wrapped__(tmp_path)
    before = _tree(tmp_path)
    selections = reviewed_selections(prepared.cache)
    inspected = inspect_cache(
        prepared.cache, prepared.entries, prepared.review, selections
    )
    staged = _call(
        lambda: frame_grid(
            prepared.cache, prepared.entries, prepared.review, selections, inspected
        )
    )
    assert _tree(tmp_path) == before
    assert staged.grid


def test_missing_zone_geometry_refuses_at_assertion(tmp_path):
    prepared = seventh_build.__wrapped__(tmp_path)
    kept = tuple(row for row in prepared.entries if row.source_id != "bnd_zone_2020")
    _call(
        lambda: build_frame(prepared.cache, kept, prepared.review, tmp_path / "output"),
        FrameError,
        "bnd_zone_2020: required join source unavailable",
    )


def test_empty_geometry_candidates_refuse_at_form_check():
    from eii_custodian.publicdata.frame.muni_2025 import _polygon

    for kind, coordinates in (
        ("Polygon", []),
        ("Polygon", [[]]),
        ("MultiPolygon", []),
        ("MultiPolygon", [[]]),
        ("MultiPolygon", [[[]]]),
    ):
        feature = {
            "type": "Feature",
            "properties": {},
            "geometry": {"type": kind, "coordinates": coordinates},
        }
        _call(
            lambda feature=feature: _polygon(feature),
            FrameError,
            "bnd_muni_2025: shape",
        )
