"""Population-grid labels stay out of the draw; people keeps its stored token."""

import json
from decimal import Decimal
from pathlib import Path

import pytest
from custodian.tests.test_production_adapters import context
from custodian.tests.test_source_completeness import entry, receipt

from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.assembly_reports import draw_tables


def population_grid(tmp_path: Path, rows: list[dict[str, object]]):
    state = context(tmp_path)
    sources = []
    for index in range(3):
        source = entry(f"grid{index}", url=f"https://example.org/grid/{index}")
        state.receipts[source.key] = receipt(source)
        state.receipts[source.key]["sha256"] = f"{index + 1:064x}"
        state.receipts[source.key]["fetch_url"] = source.url
        sources.append(source)
    for row in rows:
        row["source_key"] = sources[0].key
    state.table("pub_pop_agesex_grid", rows, tuple(source.key for source in sources))
    state.record(
        "frame",
        {"tables": {"pub_pop_agesex_grid": state.tables["pub_pop_agesex_grid"]}},
    )
    return state, sources


def _rows() -> list[dict[str, object]]:
    people = (
        Decimal("1.2500"),
        Decimal("12345678901234.5678"),
        "0.0001",
        "10",
    )
    bands = ("0", "15", "00", "5")
    return [
        {
            "grid_key": f"wa_0_{index}",
            "lon": "51.500000",
            "lat": "25.300000",
            "age_band": band,
            "sex": "female",
            "people": value,
            "period": "2020",
            "source_id": "grid0",
        }
        for index, (band, value) in enumerate(zip(bands, people, strict=True))
    ]


def test_population_grid_keeps_people_token_and_skips_numeric_age_band(
    tmp_path: Path,
) -> None:
    state, sources = population_grid(tmp_path, _rows())
    try:
        figures = draw_tables(state)["pub_pop_agesex_grid"]()
    except AssemblyError as error:
        raise AssertionError(str(error)) from error
    assert [figure.figure_id for figure in figures] == [
        f"pub_pop_agesex_grid:{index}:people" for index in range(4)
    ]
    assert [figure.value for figure in figures] == [
        "1.2500",
        "12345678901234.5678",
        "0.0001",
        "10",
    ]
    assert {figure.kind for figure in figures} == {"count"}
    receipt = state.receipts[sources[0].key]
    links = [
        {
            "fetch_url": state.receipts[source.key]["fetch_url"],
            "sha256": state.receipts[source.key]["sha256"],
            "source_id": state.receipts[source.key]["source_id"],
        }
        for source in sources
    ]
    assert figures[0].filter == (
        "snapshot="
        + receipt["sha256"]
        + ";table=pub_pop_agesex_grid;row=0;field=people;inputs="
        + json.dumps(links, sort_keys=True)
    )
    assert figures[0].source_id == receipt["source_id"]
    assert figures[0].url == receipt["fetch_url"]
    assert figures[0].provenance == "Public"


def test_population_grid_unknown_numeric_field_still_refuses(tmp_path: Path) -> None:
    state, _sources = population_grid(tmp_path, _rows())
    state.tables["pub_pop_agesex_grid"][0]["novel_measure"] = "1.50"
    state.record(
        "frame",
        {"tables": {"pub_pop_agesex_grid": state.tables["pub_pop_agesex_grid"]}},
    )
    with pytest.raises(AssemblyError, match=r"^assembly_draw_field_unknown$"):
        draw_tables(state)["pub_pop_agesex_grid"]()
