"""The shared steps carry only the handed, invented employment gender draw."""

from __future__ import annotations

import json
from collections import defaultdict
from dataclasses import MISSING, fields, replace
from functools import partial
from pathlib import Path

import pytest
from custodian.tests.test_worldgen_stock import stock_record
from custodian.tests.worldgen.test_employment_gender import (
    changed_rows,
    invented_gender,
)
from custodian.tests.worldgen.test_invented_run import again, inputs_of, rows
from custodian.tests.worldgen.test_run_steps import steps_of
from hypothesis import given, settings
from hypothesis import strategies as st

from eii_custodian.conformance.coverage_check import GENDER_GAP
from eii_custodian.worldgen import run_steps
from eii_custodian.worldgen.calibration.further import GenderState
from eii_custodian.worldgen.employment.gender import prepare_gender
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.input_record import calibration_digest, present_roles
from eii_custodian.worldgen.invented_run import run_invented
from eii_custodian.worldgen.wages.reference import build_reference


@pytest.fixture(scope="module")
def invented(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        yield inputs_of(tmp_path_factory.mktemp("steps-gender"), patch)


@pytest.fixture(scope="module")
def ready(invented):
    return steps_of(invented)


@pytest.fixture(scope="module")
def drawn(ready, tmp_path_factory):
    # This existing helper calls the real load_further on invented CSV bytes.
    state, declaration = invented_gender(tmp_path_factory.mktemp("mix"))
    return with_gender(ready, state, declaration)


def with_gender(ready, state, declaration):
    sums = {
        role: calibration_digest(ready.input_record, role)
        for role in present_roles(ready.input_record)
    }
    sums["gender_mix"] = state.table.sha256
    return replace(
        ready,
        gender=state,
        gender_declaration=declaration,
        input_record=stock_record(ready.table, sums),
    )


def contents(root):
    return {
        path.relative_to(root).as_posix(): path.read_bytes()
        for path in sorted(root.rglob("*"))
        if path.is_file()
    }


def no_files(root):
    return not root.exists() or not any(root.iterdir())


def test_case1_fields_are_required(ready):
    members = {field.name: field for field in fields(run_steps.StepInputs)}
    values = {name: getattr(ready, name) for name in members}
    for name in ("gender", "gender_declaration"):
        assert members[name].default is MISSING
        assert members[name].default_factory is MISSING
        with pytest.raises(TypeError, match=name):
            run_steps.StepInputs(**{k: v for k, v in values.items() if k != name})


def test_case2_loaded_state_reaches_stock_walk_and_every_month(
    drawn, tmp_path, monkeypatch
):
    seen = []
    stock = run_steps.build_december_stock
    derive = run_steps.spells.derive_spells
    months = run_steps.produce_months

    def stock_watch(*args, **kwargs):
        state = kwargs.get("gender", GenderState("not_drawn", None))
        assert state.status == "drawn", "stock got not_drawn instead of drawn"
        assert state is drawn.gender
        assert kwargs.get("gender_declaration") is drawn.gender_declaration
        result = stock(*args, **kwargs)
        assert result.sidecar["gender"]["status"] == "drawn"
        assert all(
            row["gender"] in drawn.gender_declaration.codes for row in result.stock
        )
        seen.append("stock")
        return result

    def walk_watch(*args, **kwargs):
        assert kwargs["gender"].status == "drawn", "walk got not_drawn instead of drawn"
        result = derive(*args, **kwargs)
        assert all(
            s.row["gender"] in drawn.gender_declaration.codes for s in result.spells
        )
        seen.append("walk")
        return result

    def month_watch(inputs):
        assert inputs.prepared.status == "drawn", (
            "months got not_drawn instead of drawn"
        )
        seen.append("months")
        return months(inputs)

    monkeypatch.setattr(run_steps, "build_december_stock", stock_watch)
    monkeypatch.setattr(run_steps.spells, "derive_spells", walk_watch)
    monkeypatch.setattr(run_steps, "produce_months", month_watch)
    root = tmp_path / "drawn"
    run_steps.run_steps(drawn, root)
    assert seen[0] == "stock" and seen.count("months") == 1
    assert seen.count("walk") >= 2
    jobs = rows(root / "jobs", "employment_spell")
    coverage = json.loads((root / "jobs/coverage.json").read_bytes())
    assert {row["reference_month"] for row in jobs} == {
        month["month"] for month in coverage["months"]
    }
    assert GENDER_GAP not in coverage["known_gaps"]
    assert all(row["gender"] in drawn.gender_declaration.codes for row in jobs)
    genders = defaultdict(set)
    for row in jobs:
        genders[row["person_id"]].add(row["gender"])
    assert all(len(codes) == 1 for codes in genders.values())


def test_case3_steps_prepare_once_and_share_the_value(drawn, tmp_path, monkeypatch):
    prepared, handed = [], []
    stock, derive, months = (
        run_steps.build_december_stock,
        run_steps.spells.derive_spells,
        run_steps.produce_months,
    )

    def prepare_watch(state, declaration):
        assert not handed, "preparation must precede the first producer"
        result = prepare_gender(state, declaration)
        prepared.append(result)
        return result

    def stock_watch(*args, **kwargs):
        state = kwargs.get("gender", GenderState("not_drawn", None))
        assert state.status == "drawn", "stock got not_drawn instead of drawn"
        assert kwargs["gender_declaration"] is drawn.gender_declaration
        assert len(prepared) == 1
        handed.append("stock")
        return stock(*args, **kwargs)

    def walk_watch(*args, **kwargs):
        assert kwargs["gender"] is prepared[0]
        handed.append("walk")
        return derive(*args, **kwargs)

    def month_watch(inputs):
        assert inputs.prepared is prepared[0]
        handed.append("months")
        return months(inputs)

    # Also works in the fields-only red state, where the steps do not import it.
    monkeypatch.setattr(run_steps, "prepare_gender", prepare_watch, raising=False)
    monkeypatch.setattr(run_steps, "build_december_stock", stock_watch)
    monkeypatch.setattr(run_steps.spells, "derive_spells", walk_watch)
    monkeypatch.setattr(run_steps, "produce_months", month_watch)
    run_steps.run_steps(drawn, tmp_path / "shared")
    assert len(prepared) == 1
    assert handed[0] == "stock" and "walk" in handed and "months" in handed


@pytest.mark.parametrize(
    "fault,reason",
    [
        ("missing", "GENDER_DECLARATION_REQUIRED"),
        ("unconfirmed", "GENDER_DECLARATION_REQUIRED"),
        ("orphan", "GENDER_COVERAGE_MISMATCH"),
        ("state_type", "GENDER_SOURCE_FORBIDDEN"),
        ("declaration_type", "GENDER_DECLARATION_INVALID"),
    ],
)
def test_case4_refusals_precede_producers_and_leave_empty_root(
    drawn, ready, tmp_path, monkeypatch, fault, reason
):
    inputs = drawn
    if fault == "missing":
        inputs = replace(drawn, gender_declaration=None)
    elif fault == "unconfirmed":
        inputs = replace(
            drawn, gender_declaration=replace(drawn.gender_declaration, confirmed=False)
        )
    elif fault == "orphan":
        inputs = replace(ready, gender_declaration=drawn.gender_declaration)
    elif fault == "state_type":
        inputs = replace(drawn, gender=object())
    elif fault == "declaration_type":
        inputs = replace(drawn, gender_declaration=object())
    root = tmp_path / "refused"
    called = []
    stock = run_steps.build_december_stock

    def observed(*args, **kwargs):
        called.append(True)
        return stock(*args, **kwargs)

    monkeypatch.setattr(run_steps, "build_december_stock", observed)
    error = None
    try:
        run_steps.run_steps(inputs, root)
    except Exception as caught:
        error = caught
    assert no_files(root), "a refused draw left output in the root"
    assert called == [], "a producer ran before gender admission"
    assert type(error) is WorldRefusal
    assert str(error) == reason
    assert error.__cause__ is None
    # The existing declaration validator suppresses a ValueError containing
    # the same closed word; it carries neither a private value nor a path.
    if error.__context__ is not None:
        assert repr(error.__context__) == f"ValueError({reason!r})"
    assert repr(error) == f"WorldRefusal({reason!r})"


def test_case5_gender_changes_no_other_feed_or_linkage_counts(ready, drawn, tmp_path):
    roots = [tmp_path / name for name in ("absent", "drawn")]
    absent, present = [
        run_steps.run_steps(inputs, root)
        for inputs, root in zip((ready, drawn), roots, strict=True)
    ]
    # These feeds have no employment/input checksum fields to exclude.
    for name in ("register", "homes", "pay"):
        assert contents(roots[0] / name) == contents(roots[1] / name), name
    assert absent.linkage == present.linkage
    assert all(row["gender"] == "" for row in absent.december.stock)
    jobs = rows(roots[0] / "jobs", "employment_spell")
    assert all(row["gender"] == "" for row in jobs)
    coverage = json.loads((roots[0] / "jobs/coverage.json").read_bytes())
    assert {r["reference_month"] for r in jobs} == {
        m["month"] for m in coverage["months"]
    }
    assert GENDER_GAP in coverage["known_gaps"]


def test_case6_pay_refuses_a_drawn_stock_without_the_bound_reader(drawn, tmp_path):
    handed = []

    def plain(*, read_stock, **inputs):
        handed.append(read_stock)
        return build_reference(**inputs)

    with pytest.raises(WorldRefusal, match=r"^GENDER_DECLARATION_REQUIRED$"):
        run_steps.run_steps(
            drawn,
            tmp_path / "plain-reader",
            homes_and_pay=partial(run_steps._homes_and_pay, reference_producer=plain),
        )
    assert len(handed) == 1
    assert handed[0].func is run_steps.read_december_stock
    assert handed[0].keywords == {"gender_declaration": drawn.gender_declaration}


def test_case7_job_changes_and_later_entries_keep_one_code(
    drawn, tmp_path, monkeypatch
):
    walks = []
    derive = run_steps.spells.derive_spells

    def observed(*args, **kwargs):
        walk = derive(*args, **kwargs)
        walks.append(walk)
        return walk

    monkeypatch.setattr(run_steps.spells, "derive_spells", observed)
    result = run_steps.run_steps(drawn, tmp_path / "changes")
    people = defaultdict(list)
    for spell in walks[0].spells:
        people[spell.row["person_id"]].append(spell)
    changed = [
        ss for ss in people.values() if len({s.row["establishment_id"] for s in ss}) > 1
    ]
    entered = [ss for ss in people.values() if min(s.first for s in ss) > 1]
    assert changed, "the invented walk must exercise a change of job"
    assert entered, "the invented walk must exercise an entry after its opening"
    for spells in (*changed, *entered):
        assert len({spell.row["gender"] for spell in spells}) == 1
        assert all(
            spell.row["gender"] in drawn.gender_declaration.codes for spell in spells
        )
    assert result.december.sidecar["gender"]["status"] == "drawn"


def test_case8_drawn_run_repeats_its_bytes(drawn, tmp_path):
    first, second = tmp_path / "first", tmp_path / "second"
    run_steps.run_steps(drawn, first)
    run_steps.run_steps(drawn, second)
    assert contents(first) == contents(second)


def test_case9_missing_occupation_refuses_before_output(drawn, tmp_path):
    state = changed_rows(
        drawn.gender,
        lambda records: records.__setitem__(
            slice(None), [r for r in records if r["invented_occ"] != "1"]
        ),
    )
    root = tmp_path / "missing-stratum"
    with pytest.raises(WorldRefusal, match=r"^GENDER_STRATUM_MISSING$") as caught:
        run_steps.run_steps(replace(drawn, gender=state), root)
    assert caught.value.__cause__ is caught.value.__context__ is None
    assert no_files(root)


@given(
    st.one_of(
        st.none(),
        st.booleans(),
        st.integers(),
        st.text(),
        st.lists(st.text(), max_size=3),
    )
)
@settings(max_examples=25, deadline=None, database=None)
def test_case10_wrong_state_types_never_echo_values(ready, value):
    # No work-folder fixture: only the input type changes, and preparation must
    # refuse without looking at a root or an unrelated input.
    root = Path("wrong-state-never-created")
    with pytest.raises(WorldRefusal, match=r"^GENDER_SOURCE_FORBIDDEN$") as caught:
        run_steps.run_steps(replace(ready, gender=value), root)
    assert repr(caught.value) == "WorldRefusal('GENDER_SOURCE_FORBIDDEN')"
    assert caught.value.__cause__ is caught.value.__context__ is None
    assert not root.exists()


def test_case10_markers_stay_in_the_employment_places(
    invented, drawn, tmp_path, capsys
):
    marker = "syn_gender_marker"
    weight_marker = "137137137137137137"
    declaration = replace(
        drawn.gender_declaration,
        codes=(marker, "g2"),
        category_codes=(("c1", marker), ("c2", "g2")),
    )
    state = changed_rows(
        drawn.gender, lambda records: records[0].update(invented_weight=weight_marker)
    )
    inputs = replace(drawn, gender=state, gender_declaration=declaration)
    assert marker not in repr(inputs) + repr(state) + repr(declaration)
    caller = again(
        invented,
        tmp_path / "marker",
        gender=state,
        gender_declaration=declaration,
        input_record=drawn.input_record,
    )
    result = run_invented(caller)
    root = caller.destination
    assert (root / "run_record.json").is_file()
    assert any(
        row["gender"] == marker for row in rows(root / "stock", "december_stock")
    )
    for name, body in contents(root).items():
        assert marker not in name and weight_marker not in name
        # The sealed job table is the same employment feed as its scratch copy.
        if name not in {"stock/december_stock.csv", "jobs/employment_spell.csv"}:
            assert marker.encode() not in body, name
        assert b'"invented_weight"' not in body, name
        assert weight_marker.encode() not in body, name
    assert marker not in repr(result)
    output = capsys.readouterr()
    assert marker not in output.out + output.err
    assert weight_marker not in output.out + output.err
    refused = tmp_path / "marker-refused"
    broken = changed_rows(
        state, lambda records: records[0].update(invented_weight="syn_weight_marker")
    )
    with pytest.raises(WorldRefusal, match=r"^GENDER_WEIGHT_INVALID$") as caught:
        run_steps.run_steps(replace(inputs, gender=broken), refused)
    assert caught.value.__cause__ is caught.value.__context__ is None
    assert repr(caught.value) == "WorldRefusal('GENDER_WEIGHT_INVALID')"
    assert no_files(refused)


@pytest.mark.parametrize(
    "field,marker,reason",
    [
        ("invented_weight", "syn_weight_marker", "GENDER_WEIGHT_INVALID"),
        ("invented_cat", "syn_category_marker", "GENDER_CODE_UNCONFIRMED"),
    ],
)
def test_case10_refused_markers_are_not_echoed(
    drawn, tmp_path, capsys, field, marker, reason
):
    state = changed_rows(
        drawn.gender, lambda records: records[0].update({field: marker})
    )
    inputs = replace(drawn, gender=state)
    root = tmp_path / "marker-refused"
    with pytest.raises(WorldRefusal, match=f"^{reason}$") as caught:
        run_steps.run_steps(inputs, root)
    assert repr(caught.value) == f"WorldRefusal({reason!r})"
    assert caught.value.__cause__ is caught.value.__context__ is None
    assert marker not in repr(inputs) + repr(state)
    assert no_files(root)
    output = capsys.readouterr()
    assert marker not in output.out + output.err
