"""Invented whole-cell population sums for SYN-85."""

from decimal import Decimal

import pytest


def test_the_fixture_cell_of_syn_85_collapses_to_14():
    from eii_custodian.publicdata.grids.collapse import collapse

    rows = [
        {
            "grid_key": "wa_0_0",
            "lon": Decimal("1"),
            "lat": Decimal("2"),
            "age_band": band,
            "sex": sex,
            "people": Decimal(value),
            "period": "2025",
            "source_id": "worldpop_qat_agesex",
        }
        for band, sex, value in (
            ("25", "male", "3"),
            ("25", "female", "5"),
            ("30", "male", "2"),
            ("30", "female", "4"),
        )
    ]
    assert collapse(rows) == [
        {
            "grid_key": "wa_0_0",
            "lon": Decimal("1"),
            "lat": Decimal("2"),
            "weight": Decimal("14"),
        }
    ]


def specimen():
    return [
        dict(
            grid_key="wa_0_0",
            lon=Decimal("1"),
            lat=Decimal("2"),
            age_band=band,
            sex=sex,
            people=Decimal(value),
            period="2025",
            source_id="worldpop_qat_agesex",
        )
        for band, sex, value in (
            ("25", "male", "3"),
            ("25", "female", "5"),
            ("30", "male", "2"),
            ("30", "female", "4"),
        )
    ]


def test_collapse_is_exact_in_decimal():
    from eii_custodian.publicdata.grids.collapse import collapse

    rows = specimen()
    for row, value in zip(rows, ("0.1001", "0.2002", "0.3003", "0.4004"), strict=True):
        row["people"] = Decimal(value)
    assert collapse(rows)[0]["weight"] == Decimal("1.0010")


def test_collapse_refusals_and_coverage_hold_no_band_or_sex_value():
    import pytest

    from eii_custodian.publicdata.grids.collapse import collapse
    from eii_custodian.publicdata.grids.contracts import GridError

    for change, reason in (
        ({"sex": "SYN-third"}, "collapse_category"),
        ({"lon": Decimal("9")}, "collapse_centre"),
        ({"people": Decimal("-1")}, "collapse_weight"),
        ({"people": Decimal("NaN")}, "collapse_weight"),
        ({"people": Decimal("Infinity")}, "collapse_weight"),
        ({"period": "2024"}, "collapse_period"),
    ):
        rows = specimen()
        rows[-1].update(change)
        with pytest.raises(GridError, match=r"^" + reason + "$"):
            collapse(rows)


def test_repeated_cell_band_and_sex_is_refused():
    import pytest

    from eii_custodian.publicdata.grids.collapse import collapse
    from eii_custodian.publicdata.grids.contracts import GridError

    rows = specimen()
    rows.append(rows[0].copy())
    with pytest.raises(GridError, match=r"^collapse_duplicate$"):
        collapse(rows)


def test_written_file_holds_exactly_the_closed_columns(tmp_path):
    import json

    from eii_custodian.publicdata.grids.collapse import write_collapsed

    result = write_collapsed(tmp_path, specimen(), True, {})
    doc = json.loads((tmp_path / "population_weights.json").read_bytes())
    assert set(doc) == {"source_id", "period", "columns", "rows"}
    assert doc["columns"] == ["grid_key", "lon", "lat", "weight"]
    assert doc["rows"] == [["wa_0_0", "1", "2", "14"]]
    assert result["file"] == "population_weights.json"


def test_manifest_records_the_collapsed_file_hash(tmp_path):
    import hashlib

    from eii_custodian.publicdata.grids.collapse import write_collapsed

    result = write_collapsed(tmp_path, specimen(), True, {})
    assert result == {
        "file": "population_weights.json",
        "sha256": hashlib.sha256(
            (tmp_path / "population_weights.json").read_bytes()
        ).hexdigest(),
        "period": "2025",
        "source_id": "worldpop_qat_agesex",
    }


def test_two_builds_write_identical_bytes(tmp_path):
    from eii_custodian.publicdata.grids.collapse import write_collapsed

    rows = specimen()
    write_collapsed(tmp_path, rows, True, {})
    first = (tmp_path / "population_weights.json").read_bytes()
    write_collapsed(tmp_path, list(reversed(rows)), True, {})
    assert (tmp_path / "population_weights.json").read_bytes() == first


def test_missing_rows_write_no_file(tmp_path):
    from eii_custodian.publicdata.grids.collapse import write_collapsed

    coverage = {}
    assert write_collapsed(tmp_path, [], True, coverage) is None
    assert coverage == {"population_weights": "collapse_no_rows"}
    assert not (tmp_path / "population_weights.json").exists()


def test_incomplete_year_writes_no_file(tmp_path):
    from eii_custodian.publicdata.grids.collapse import write_collapsed

    coverage = {}
    assert write_collapsed(tmp_path, specimen(), False, coverage) is None
    assert coverage == {"population_weights": "collapse_incomplete"}
    assert not (tmp_path / "population_weights.json").exists()


def test_multiple_years_write_no_file(tmp_path):
    from eii_custodian.publicdata.grids.collapse import write_collapsed

    coverage = {}
    rows = specimen()
    rows[-1]["period"] = "2024"
    assert write_collapsed(tmp_path, rows, True, coverage) is None
    assert coverage == {"population_weights": "collapse_multiple_periods"}
    assert not (tmp_path / "population_weights.json").exists()


def test_build_records_collapsed_hash(tmp_path):
    import hashlib

    from custodian.tests.fixtures.grids.invented import population_file, store
    from custodian.tests.test_population_grid import _population_row

    from eii_custodian.publicdata.grids.build import build_grids

    row = _population_row()
    store(tmp_path, row, population_file(tmp_path / "SYN.tif").read_bytes())
    result = build_grids(tmp_path, (row,), {})
    assert (
        result.manifest["collapsed"]["sha256"]
        == hashlib.sha256(
            (tmp_path / "grids" / "population_weights.json").read_bytes()
        ).hexdigest()
    )


def test_build_missing_cached_file_names_coverage(tmp_path):
    from dataclasses import replace

    from custodian.tests.fixtures.grids.invented import population_file, store
    from custodian.tests.test_population_grid import _population_row

    from eii_custodian.publicdata.grids.build import build_grids

    row = _population_row()
    other = replace(
        row,
        key="worldpop_qat_agesex/2025/m/25",
        sex="m",
        url="https://data.worldpop.org/SYN/qat_m_25_2025_SYN.tif",
    )
    store(tmp_path, row, population_file(tmp_path / "SYN.tif").read_bytes())
    result = build_grids(tmp_path, (row, other), {})
    assert result.coverage["population_weights"] == "collapse_incomplete"
    assert result.manifest["collapsed"] is None
    assert not (tmp_path / "grids" / "population_weights.json").exists()


def test_real_registry_build_writes_no_collapsed_file(tmp_path):
    from eii_custodian.publicdata.fetch.registry import load_registry
    from eii_custodian.publicdata.grids.build import build_grids

    result = build_grids(tmp_path, load_registry(), {})
    assert result.coverage["population_weights"] == "collapse_no_rows"
    assert result.manifest["collapsed"] is None
    assert not (tmp_path / "grids" / "population_weights.json").exists()


def test_decimal_sum_never_rounds_to_the_callers_precision():
    from decimal import localcontext

    from eii_custodian.publicdata.grids.collapse import collapse

    rows = specimen()
    for row in rows:
        row["people"] = Decimal("1.0001")
    with localcontext() as context:
        context.prec = 3
        assert collapse(rows)[0]["weight"] == Decimal("4.0004")


def test_text_key_sort_and_distinct_centres():
    from eii_custodian.publicdata.grids.collapse import collapse

    rows = specimen()
    other = [{**row, "grid_key": "wa_0_10", "lon": Decimal("3")} for row in rows]
    result = collapse(other + rows)
    assert [row["grid_key"] for row in result] == ["wa_0_0", "wa_0_10"]
    assert result[1]["lon"] == Decimal("3")


def test_latitude_disagreement_refused():
    import pytest

    from eii_custodian.publicdata.grids.collapse import collapse
    from eii_custodian.publicdata.grids.contracts import GridError

    rows = specimen()
    rows[-1]["lat"] = Decimal("3")
    with pytest.raises(GridError, match=r"^collapse_centre$"):
        collapse(rows)


def test_cached_unconfirmed_build_writes_no_collapsed_file(tmp_path):
    from dataclasses import replace

    from custodian.tests.fixtures.grids.invented import population_file, store
    from custodian.tests.test_population_grid import _population_row

    from eii_custodian.publicdata.grids.build import build_grids

    row = replace(_population_row(), doi_confirmed=False)
    store(tmp_path, row, population_file(tmp_path / "SYN.tif").read_bytes())
    result = build_grids(tmp_path, (row,), {})
    assert result.manifest["collapsed"] is None
    assert result.coverage == {row.source_id: "units or DOI unconfirmed"}
    assert not (tmp_path / "grids/population_weights.json").exists()


def test_total_file_refused_through_build(tmp_path):
    from dataclasses import replace

    import pytest
    from custodian.tests.fixtures.grids.invented import population_file, store
    from custodian.tests.test_population_grid import _population_row

    from eii_custodian.publicdata.grids.build import build_grids
    from eii_custodian.publicdata.grids.contracts import GridError

    row = replace(_population_row(), sex="t")
    store(tmp_path, row, population_file(tmp_path / "SYN.tif").read_bytes())
    with pytest.raises(
        GridError, match=r"^worldpop_qat_agesex: both-sexes or total file$"
    ):
        build_grids(tmp_path, (row,), {})
    assert not (tmp_path / "grids/population_weights.json").exists()


def test_collapse_preserves_more_than_default_precision():
    from eii_custodian.publicdata.grids.collapse import collapse

    rows = specimen()[:2]
    rows[0]["people"] = Decimal("1000000000000000000000000000000")
    rows[1]["people"] = Decimal("1")
    assert collapse(rows)[0]["weight"] == Decimal("1000000000000000000000000000001")


def test_collapse_accepts_zero_population():
    from eii_custodian.publicdata.grids.collapse import collapse

    rows = specimen()[:1]
    rows[0]["people"] = Decimal("0")
    assert collapse(rows)[0]["weight"] == Decimal("0")


def test_writer_emits_fixed_point_for_small_values(tmp_path):
    import json

    from eii_custodian.publicdata.grids.collapse import write_collapsed

    rows = specimen()[:1]
    rows[0].update(lon=Decimal("1E-8"), lat=Decimal("2E-8"), people=Decimal("3E-8"))
    write_collapsed(tmp_path, rows, True, {})
    result = json.loads((tmp_path / "population_weights.json").read_bytes())
    assert result["rows"] == [["wa_0_0", "0.00000001", "0.00000002", "0.00000003"]]


@pytest.mark.parametrize(
    "reason", ["collapse_no_rows", "collapse_incomplete", "collapse_multiple_periods"]
)
def test_incomplete_rebuild_leaves_no_previous_surface(tmp_path, reason):
    from eii_custodian.publicdata.grids.collapse import write_collapsed

    rows = specimen()
    write_collapsed(tmp_path, rows, True, {})
    path = tmp_path / "population_weights.json"
    assert path.is_file()
    coverage = {}
    if reason == "collapse_no_rows":
        rows.clear()
    elif reason == "collapse_multiple_periods":
        rows[-1]["period"] = "2024"
    complete = reason != "collapse_incomplete"
    assert write_collapsed(tmp_path, rows, complete, coverage) is None
    assert coverage == {"population_weights": reason}
    assert not path.exists()


def test_missing_population_preserves_the_public_frame_report(tmp_path):
    from custodian.tests.test_frame_live_survivors import _world
    from custodian.tests.test_population_grid import _population_row

    from eii_custodian.publicdata.frame.build import build_frame

    prepared = _world(tmp_path)
    row = _population_row()
    registry = (*prepared.entries, row)
    result = build_frame(prepared.cache, registry, prepared.review)
    lines = [line for line in result.report if line.startswith("grids: ")]
    assert lines == [f"grids: {row.key}:omitted NO_CACHE"]


@pytest.mark.parametrize("target", ["folder", "partial"])
def test_writer_refuses_redirected_output(tmp_path, target):
    from eii_custodian.publicdata.grids.collapse import write_collapsed
    from eii_custodian.publicdata.grids.contracts import GridError

    folder = tmp_path / "grids"
    sibling = tmp_path / "SYN-other"
    sibling.mkdir()
    if target == "folder":
        folder.symlink_to(sibling, target_is_directory=True)
    else:
        folder.mkdir()
        (folder / ".population_weights.json.partial").symlink_to(sibling / "copy")
    with pytest.raises(GridError, match=r"^collapse_path$"):
        write_collapsed(folder, specimen(), True, {})
    assert not list(sibling.iterdir())


def test_only_the_complete_compact_table_reaches_the_reader(tmp_path):
    from dataclasses import replace

    from custodian.tests.fixtures.grids.invented import population_file, store
    from custodian.tests.test_population_grid import _population_row
    from custodian.tests.test_population_weights import parameters

    from eii_custodian.publicdata.grids.build import POPULATION_TABLE, build_grids
    from eii_custodian.publicdata.grids.population import PopulationTable
    from eii_custodian.worldgen.population_weights import read_weights

    first = _population_row()
    second = replace(
        first,
        key="worldpop_qat_agesex/2025/f/30",
        age_code="30",
        url="https://data.worldpop.org/SYN/qat_f_30_2025_SYN.tif",
    )
    body = population_file(tmp_path / "SYN.tif").read_bytes()
    store(tmp_path, first, body)
    partial = build_grids(tmp_path, (first, second), {})
    assert not (tmp_path / "grids/population_weights.json").exists()
    assert partial.coverage.get("population_weights") == "collapse_incomplete"
    store(tmp_path, second, body)
    complete = build_grids(tmp_path, (first, second), {})
    table = complete.tables[POPULATION_TABLE]
    assert isinstance(table, PopulationTable)
    assert [row["people"] for row in table] == [Decimal("10.4000")] * 2
    result = read_weights(tmp_path, parameters())
    assert [row.weight for row in result.rows] == [Decimal("20.8000")]
    assert result.provenance.sha256 == complete.manifest["collapsed"]["sha256"]
