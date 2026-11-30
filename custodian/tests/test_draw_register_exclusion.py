"""Invented file inputs leave the source-review draw explicitly, never silently."""

import pytest
from custodian.tests.test_assembly_draw_memory import _memory_sources
from custodian.tests.test_register_tables import _production
from custodian.tests.test_register_tables import frame as frame
from custodian.tests.test_registers import capture, commerce, inputs

from eii_custodian.publicdata import draw
from eii_custodian.publicdata.assembly_reports import draw_tables


@pytest.fixture
def staged(tmp_path, request):
    register_frame = request.getfixturevalue("frame")
    state = _memory_sources(tmp_path, sources=1, rows=25)
    register = _production(
        tmp_path,
        register_frame,
        (capture(period="2026-11"),),
        biz_files=inputs("biz_register", [commerce(capital_qar="1000")]),
    )
    state.frame_result = register.frame_result
    state.register_tables()
    return state


def test_register_file_tables_leave_draw_with_recorded_reason(staged, tmp_path):
    figures = draw.draw(draw_tables(staged), 17, tmp_path / "build.json")
    assert len(figures) == 20
    assert all(f.figure_id.startswith("pub_mem:") for f in figures)
    assert staged.draw_exclusions == [
        {
            "table": table,
            "sources": sorted(staged.table_sources[table]),
            "reason": "assembly_draw_register_file_input",
        }
        for table in ("pub_register_company", "pub_register_snapshot")
    ]


def test_mixed_source_table_stays_in_draw_and_refuses(staged, tmp_path):
    staged.table_sources["pub_mem"].add("biz_register")
    staged.tables["pub_mem"][0]["source_key"] = "biz_register"
    staged.record(
        "gis_property_singles", {"tables": {"pub_mem": staged.tables["pub_mem"]}}
    )
    readers = draw_tables(staged)
    assert "pub_mem" in readers
    assert all(row["table"] != "pub_mem" for row in staged.draw_exclusions)
    with pytest.raises(ValueError, match=r"^figure_invalid$"):
        draw.draw(readers, 17, tmp_path / "build.json")


def test_fetched_only_control_matches_direct_reader_draw(tmp_path):
    state = _memory_sources(tmp_path, sources=1, rows=25)
    readers = draw_tables(state)
    expected = draw.draw({"pub_mem": readers["pub_mem"]}, 17, tmp_path / "control.json")
    actual = draw.draw(readers, 17, tmp_path / "build.json")
    assert [f.figure_id for f in actual] == [f.figure_id for f in expected]
    assert state.draw_exclusions == []
