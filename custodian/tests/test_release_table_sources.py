"""Every released table owns its sources; invented phase writers and records."""

import json

import pytest
from custodian.tests import test_assembly_native as native
from custodian.tests import test_assembly_producers as phases
from custodian.tests.test_assembly_minwage import wage_build
from hypothesis import given
from hypothesis import strategies as st
from public_assembly_fixture import approve, dump, inputs

from eii_custodian.publicdata.assembly_adapters import Production
from eii_custodian.release import producer, spec_draft

PHASE = "assembly/gis_property_singles.json"


@pytest.mark.parametrize(
    "phase", ["reviewed_selections", "frame", "additions", "fsq", "series_stage"]
)
def test_phase_writer_binds_every_table(tmp_path, monkeypatch, phase):
    records = []
    record = Production.record

    def capture(build, name, value):
        result = record(build, name, value)
        if name == phase:
            records.append(
                json.loads((build.cache / ("assembly/" + name + ".json")).read_bytes())
            )
        return result

    monkeypatch.setattr(Production, "record", capture)
    if phase == "reviewed_selections":
        native.test_reviewed_native_manifest_runs_real_reader(
            tmp_path, "baci", "stream_transport"
        )
    elif phase == "frame":
        phases.test_frame_credits_a_grid_table_whose_sources_are_keyed_by_entry_key(
            tmp_path, monkeypatch
        )
    elif phase == "additions":
        build, _ = phases._property_additions_build(tmp_path)
        build.additions()
    elif phase == "fsq":
        phases.test_fsq_reads_real_manifest_and_file_archive(tmp_path)
    else:
        wage_build(tmp_path, False)
    assert records
    for data in records:
        assert data["tables"]
        assert set(data["table_sources"]) == set(data["tables"])
        for keys in data["table_sources"].values():
            assert keys and len(keys) == len(set(keys))
            assert set(keys) <= data["source_chain"].keys()


def phase_inputs(cache, binding, rows):
    spec = inputs(cache)
    data = json.loads((cache / PHASE).read_bytes())
    data["tables"]["pub_bank_credit"] = rows
    data.pop("table_sources")
    if binding == "table_sources":
        data[binding] = {"pub_bank_credit": ["INVENTED-source"]}
    elif binding == "source_tables":
        data[binding] = {"INVENTED-source": ["pub_bank_credit"]}
    elif binding == "other_table":
        data["table_sources"] = {"pub_health_centre": ["INVENTED-source"]}
    elif binding == "other_declaration":
        data["source_tables"] = {"INVENTED-source": ["pub_health_centre"]}
    elif binding in ("empty", "duplicate"):
        data["table_sources"] = {
            "pub_bank_credit": [] if binding == "empty" else ["INVENTED-source"] * 2
        }
    dump(cache / PHASE, data)
    listing = {
        key: dict(
            format=ref["format"],
            receipt=ref["receipt"]["path"],
            body=ref["body"]["path"],
        )
        for key, ref in spec["sources"].items()
    }
    return listing


@pytest.mark.parametrize(
    "binding", ["missing", "other_table", "other_declaration", "empty", "duplicate"]
)
@pytest.mark.parametrize("empty", [False, True])
def test_draft_refuses_missing_empty_or_duplicate_table_keys(tmp_path, binding, empty):
    listing = phase_inputs(
        tmp_path, binding, [] if empty else [dict(period="2026", value="25.00")]
    )
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        spec_draft.draft(tmp_path, listing)


@pytest.mark.parametrize(
    "binding", ["missing", "other_table", "other_declaration", "empty"]
)
def test_produce_refuses_unbound_table(tmp_path, binding):
    phase_inputs(tmp_path, binding, [dict(period="2026", value="25.00")])
    with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
        producer.produce(tmp_path)


@pytest.mark.parametrize("binding", ["table_sources", "source_tables"])
def test_explicit_binding_passes_draft_and_produce(tmp_path, binding):
    listing = phase_inputs(tmp_path, binding, [dict(period="2026", value="25.00")])
    assert spec_draft.draft(tmp_path, listing)["tables"][0]["source_keys"] == [
        "INVENTED-source"
    ]
    approve(tmp_path)
    assert producer.produce(tmp_path)["tables"]


@given(
    st.lists(st.sampled_from(["INVENTED-a", "INVENTED-b", "INVENTED-c"]), max_size=8)
)
def test_keys_preserve_explicit_set_without_inheriting_chain(keys):
    data = dict(
        table_sources={"pub_wage_table": keys}, source_chain={"INVENTED-unrelated": {}}
    )
    if not keys or len(keys) != len(set(keys)):
        with pytest.raises(ValueError, match=r"\Aproducer_chain_incomplete\Z"):
            spec_draft._keys("pub_wage_table", data)
    else:
        assert spec_draft._keys("pub_wage_table", data) == sorted(keys)
