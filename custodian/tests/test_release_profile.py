"""Proposed decision 0126: one closed assembly profile, invented fixtures only.

``full`` is the assembly as it was. ``first-release`` omits only the closed
units, each as NO_DATA with its own closed reason and the coverage key
``not_measured``; the build may then be released, the S2 gate stays unpassed.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from custodian.tests.method_pin_gather_fixtures import (
    otherwise_complete_audit_with_s2_t09,
)
from custodian.tests.test_build_resume import Harness, record
from custodian.tests.test_build_resume import harness as harness
from custodian.tests.test_production_adapters import context
from custodian.tests.test_register_tables import _frame_result, _production
from hypothesis import given, settings
from hypothesis import strategies as st

import h3
from eii_custodian.publicdata import assembly_adapters
from eii_custodian.publicdata.assembly import AssemblyError
from eii_custodian.publicdata.assembly_adapters import Production as Production_
from eii_custodian.publicdata.assembly_io import write_record
from eii_custodian.publicdata.assembly_reports import (
    golive_deferrals,
    release_input,
    release_may_be_built,
    require_complete,
)
from eii_custodian.publicdata.completeness import Pack, check
from eii_custodian.publicdata.fetch.registry import load_registry
from eii_custodian.publicdata.registers.bundle import PIN
from eii_custodian.publicdata.registers.contracts import RegisterError
from eii_custodian.publicdata.registers.provenance import Frame
from eii_custodian.publicdata.release_profile import (
    TASK_UNITS,
    UNITS,
    Profile,
    absence,
    fetch_omitted,
    parse,
    plan,
    read,
    scope,
)
from eii_custodian.publicdata.series import section10

_INVENTED_MARKER = "SYN-secret-marker-0001"  # invented marker; passed by name as main's other secret fixtures are

FIRST = Profile.FIRST_RELEASE
FULL = Profile.FULL
REGISTER_TABLES = ("pub_register_company", "pub_register_snapshot")


def _cells() -> frozenset[int]:
    return frozenset({h3.str_to_int(h3.latlng_to_cell(2.25, 1.25, 8))})


def _first(tmp_path: Path, omitted: frozenset[str] = frozenset(UNITS)) -> Any:
    state = context(tmp_path, load_registry())
    state.frame_result = _frame_result(Frame(_cells()))
    state.profile = FIRST
    state.omitted = omitted
    return state


# --- the setting -----------------------------------------------------------


def test_unset_setting_is_full_and_both_values_parse() -> None:
    assert read({}) is FULL
    assert read({"EII_PUBLIC_ASSEMBLY_PROFILE": "first-release"}) is FIRST
    assert parse("full") is FULL


@pytest.mark.parametrize(
    "value", ["", "First-Release", "first_release", "partial", 1, None, ["full"]]
)
def test_unknown_profile_value_refuses(value: object) -> None:
    with pytest.raises(AssemblyError, match=r"^assembly_profile_invalid$"):
        parse(value)


def test_unknown_profile_refuses_before_any_stage(tmp_path: Path) -> None:
    state = context(tmp_path)
    state.profile = "partial"  # type: ignore[assignment]
    with pytest.raises(AssemblyError, match=r"^assembly_profile_invalid$"):
        state.run()
    assert not (tmp_path / "assembly/build.json").exists()


def test_plan_is_closed_and_full_omits_nothing() -> None:
    assert plan(FULL, pub71_expected=False, pins_pending=True) == frozenset()
    assert plan(FIRST, pub71_expected=True, pins_pending=False) == {
        "register_tables",
        "busyness",
        "fsq",
    }
    assert plan(
        FIRST, pub71_expected=False, pins_pending=True, social_unconfirmed=True
    ) == set(UNITS)
    assert "industry_additions" not in plan(
        FIRST, pub71_expected=False, pins_pending=True
    )


def test_run_binds_the_profile_into_the_build_record(tmp_path: Path) -> None:
    state = context(tmp_path)
    state.profile = FIRST
    write_record(tmp_path, "assembly/build.json", {"figure_seed": 17})
    assert state._build_record() == {"figure_seed": 17, "profile": "first-release"}
    state.profile = FULL
    # full keeps today's record byte for byte.
    assert state._build_record() == {"figure_seed": 17}


def test_plan_omits_pub71_only_while_its_expectations_are_absent(
    tmp_path: Path,
) -> None:
    state = context(tmp_path)
    state.profile = FIRST
    assert "pub71" in state._plan()
    (tmp_path / "local_expectations").mkdir()
    (tmp_path / "local_expectations/PUB-71.json").write_text("{}")
    assert "pub71" not in state._plan()


def test_plan_refuses_an_expectations_path_that_is_not_a_file(tmp_path: Path) -> None:
    state = context(tmp_path)
    state.profile = FIRST
    (tmp_path / "local_expectations/PUB-71.json").mkdir(parents=True)
    with pytest.raises(AssemblyError, match=r"^assembly_input_refused$"):
        state._plan()


def test_plan_omits_pins_only_in_the_planned_no_output_form(tmp_path: Path) -> None:
    state = context(tmp_path)
    state.profile = FIRST
    assert "method_pins" in state._plan()  # unbound inputs declare no outputs
    state.pin_generation_config = {"SYN": "bound"}
    state.pin_rows = ({"SYN": "row"},)
    assert "method_pins" not in state._plan()


# --- register tables and cards ---------------------------------------------


def test_first_release_omits_register_tables_without_a_bundle(tmp_path: Path) -> None:
    state = _first(tmp_path)
    output = state.register_tables()
    assert set(output) == {"assembly/register_tables.json"}
    stored = json.loads((tmp_path / "assembly/register_tables.json").read_text())
    assert stored["state"] == "NO_DATA"
    assert stored["reason"] == "register_tables_deferred_first_release"
    assert stored["coverage"] == "not_measured"
    assert stored["tables"] == {}
    assert not set(REGISTER_TABLES) & set(state.tables)
    assert not {"biz_register", "fc_register/file"} & set(state.receipts)
    assert "NO_DATA register_tables register_tables_deferred_first_release" in (
        state.lines
    )


def test_full_without_a_bundle_still_refuses(tmp_path: Path) -> None:
    state = _first(tmp_path, frozenset())
    state.profile = FULL
    with pytest.raises(RegisterError, match=r"^register_bundle_missing$"):
        state.register_tables()


def test_first_release_still_refuses_a_corrupt_bundle(tmp_path: Path) -> None:
    frame = Frame(_cells())
    state = _production(tmp_path, frame)
    state.profile, state.omitted = FIRST, frozenset(UNITS)
    pin = json.loads((tmp_path / PIN).read_text())
    pin["manifest_sha256"] = "0" * 64
    (tmp_path / PIN).write_text(json.dumps(pin))
    with pytest.raises(RegisterError, match=r"^register_bundle_pin$"):
        state.register_tables()


def test_first_release_refuses_half_a_bundle(tmp_path: Path) -> None:
    state = _first(tmp_path)
    (tmp_path / PIN).write_text(
        json.dumps({"version": "register_bundle_pin_v1", "manifest_sha256": "0" * 64})
    )
    with pytest.raises(RegisterError, match=r"^register_bundle_missing$"):
        state.register_tables()


def test_first_release_verifies_a_valid_bundle_but_publishes_nothing(
    tmp_path: Path,
) -> None:
    state = _production(tmp_path, Frame(_cells()))
    state.profile, state.omitted = FIRST, frozenset(UNITS)
    state.register_tables()
    assert not set(REGISTER_TABLES) & set(state.tables)
    assert PIN not in state.files


# --- busyness ----------------------------------------------------------------


def _spy(calls: list[str]) -> Any:
    def build_busyness(entry: Any, *args: Any) -> str:
        calls.append(entry.key)
        raise AssertionError("SYN provider request")

    return build_busyness


def test_first_release_makes_no_busyness_request(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        "eii_custodian.publicdata.busyness.build.build_busyness", _spy(calls)
    )
    state = _first(tmp_path)
    state.busyness()
    assert calls == []
    stored = json.loads((tmp_path / "assembly/busyness.json").read_text())
    assert stored["reason"] == "busyness_deferred_first_release"
    assert "pub_venue_busyness" not in state.tables


def test_full_still_reaches_the_busyness_provider(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    monkeypatch.setattr(
        "eii_custodian.publicdata.busyness.build.build_busyness", _spy(calls)
    )
    state = _first(tmp_path, frozenset())
    state.profile = FULL
    state.environ = {
        "BESTTIME_API_KEY_PRIVATE": "SYN-private",
        "BESTTIME_API_KEY_PUBLIC": "SYN-public",
    }
    with pytest.raises(AssertionError, match="SYN provider request"):
        state.busyness()
    assert calls == ["busy_besttime"]


def test_first_release_busyness_keeps_the_secret_output_check(
    tmp_path: Path,
) -> None:
    state = _first(tmp_path)
    state.environ = {"BESTTIME_API_KEY_PRIVATE": _INVENTED_MARKER}
    state.lines.append("SYN line SYN-secret-marker-0001")
    with pytest.raises(ValueError, match=r" secret_in_output$"):
        state.busyness()


# --- PUB-71 --------------------------------------------------------------------


def test_withheld_figure_is_computed_but_not_written(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(section10, "INPUTS", {"PUB-71": ("SYN",)})
    monkeypatch.setattr(section10, "pub71", lambda selected: {"SYN": "1"})
    monkeypatch.setattr(section10, "validate_figure", lambda envelope: None)
    monkeypatch.setattr(section10, "_chain", lambda entry, receipt: {})
    monkeypatch.setattr(section10, "FIELD_MAPPING", {"SYN": {}})
    entry = load_registry()[0]
    inputs = {"SYN": (entry, b"", {})}
    assert section10.produce(tmp_path, tmp_path, inputs, withheld=frozenset()) == (
        "PUB-71",
    )
    (tmp_path / "series/regression/PUB-71.json").unlink()
    withheld = frozenset({"PUB-71"})
    assert section10.produce(tmp_path, tmp_path, inputs, withheld=withheld) == ()
    assert not (tmp_path / "series/regression/PUB-71.json").exists()


# --- completeness ----------------------------------------------------------------


def _rows(*keys: str) -> list[Any]:
    return [e for e in load_registry() if e.key in keys]


def _check(**kwargs: Any) -> list[dict[str, Any]]:
    base: dict[str, Any] = {
        "entries": _rows("biz_register", "fc_register/file", "busy_besttime"),
        "pack": Pack({}, frozenset()),
        "inventory": {},
        "catalogue": {*REGISTER_TABLES, "pub_venue_busyness"},
        "receipts": {},
        "outputs": {},
        "absences": {},
        "cached_source_ids": (),
    }
    return check(**{**base, **kwargs})


def test_completeness_records_each_omitted_source() -> None:
    omitted = {
        "biz_register": "register_tables",
        "fc_register/file": "register_tables",
        "busy_besttime": "busyness",
    }
    rows = {row["id"]: row for row in _check(omitted=omitted)}
    assert rows == {key: {"id": key, **absence(unit)} for key, unit in omitted.items()}


def test_completeness_without_profile_still_fails_the_same_rows() -> None:
    rows = {row["id"]: row for row in _check()}
    assert rows["biz_register"]["reason"] == (
        "source_receipt_missing: missing or invalid receipt"
    )
    assert rows["busy_besttime"]["state"] == "failed"


def test_completeness_omission_never_hides_an_output() -> None:
    rows = {
        row["id"]: row
        for row in _check(
            omitted={"biz_register": "register_tables"},
            outputs={"biz_register": list(REGISTER_TABLES)},
        )
    }
    assert rows["biz_register"] == {
        "id": "biz_register",
        "state": "failed",
        "reason": "source_completeness: evidence for omitted source",
    }


# --- the two decisions -------------------------------------------------------------


def _first_audit(
    omitted: frozenset[str] = frozenset(UNITS),
) -> dict[str, Any]:
    audit = otherwise_complete_audit_with_s2_t09(
        {"task": "S2-T09", "state": "recorded"}
    )
    audit["confirmations"] = [
        {"task": row["task"], **absence(TASK_UNITS[row["task"]])}
        if TASK_UNITS.get(row["task"]) in omitted
        else row
        for row in audit["confirmations"]
    ]
    audit["release_scope"] = scope(FIRST, omitted)
    audit["completeness"] = [
        {"state": "in use"},
        *(
            {"id": key, **absence(unit)}
            for unit in sorted(omitted)
            for key in UNITS[unit]
        ),
    ]
    audit["regressions"] = {
        "missing": ["PUB-71"] if "pub71" in omitted else [],
        "mismatch": "",
    }
    return audit


def test_first_release_audit_may_be_built_but_never_passes_s2() -> None:
    audit = _first_audit()
    release_may_be_built(audit, FIRST)
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        require_complete(audit)
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        release_may_be_built(audit, FULL)


def test_the_unscoped_complete_audit_passes_both() -> None:
    audit = otherwise_complete_audit_with_s2_t09(
        {"task": "S2-T09", "state": "recorded"}
    )
    require_complete(audit)
    release_may_be_built(audit, FULL)
    release_may_be_built(audit, FIRST)


def test_release_input_takes_the_profile_its_own_scope_names() -> None:
    """R1-CHAIN.c1 A: build-release checks a first-release audit as one."""
    audit = _first_audit()
    release_input(audit)
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        require_complete(audit)


def test_release_input_without_a_scope_is_the_s2_gate() -> None:
    complete = otherwise_complete_audit_with_s2_t09(
        {"task": "S2-T09", "state": "recorded"}
    )
    release_input(complete)
    audit = _first_audit()
    del audit["release_scope"]
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        release_input(audit)


@pytest.mark.parametrize("value", ["full", "partial", None, 7, ["first-release"]])
def test_release_input_refuses_a_scope_profile_outside_the_closed_list(
    value: object,
) -> None:
    audit = _first_audit()
    audit["release_scope"]["profile"] = value
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        release_input(audit)


@pytest.mark.parametrize("audit", [[], "first-release", {"release_scope": []}])
def test_release_input_refuses_a_malformed_audit(audit: Any) -> None:
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        release_input(audit)


def test_release_input_refuses_a_malformed_nested_audit_by_its_reason() -> None:
    """R1-FIXA.rv1 F1: one malformed value refuses, never as a Python error."""
    audit = _first_audit()
    audit["oi03"] = None
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        release_input(audit)
    audit = _first_audit()
    audit["completeness"][0]["state"] = []
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        release_input(audit)


def test_release_input_keeps_the_closed_omission_list() -> None:
    # L-1987 (owner rule 38): a failed row is a written go-live deferral under
    # first-release; the closed omission forms still refuse.
    audit = _first_audit()
    audit["completeness"].append(
        {"id": "pop_muni", "state": "failed", "reason": "source_receipt_missing"}
    )
    release_input(audit)
    assert golive_deferrals(audit) == ("completeness:pop_muni:source_receipt_missing",)
    audit["completeness"].append({"id": "pop_muni", **absence("register_tables")})
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        release_input(audit)


def _refuses(audit: dict[str, Any]) -> None:
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        release_may_be_built(audit, FIRST)


def test_a_failed_row_is_a_go_live_deferral_only_under_first_release() -> None:
    # L-1987 (owner rule 38, register D18): listed, never silent; full and the
    # S2 gate still refuse it.
    audit = _first_audit()
    audit["completeness"].append(
        {"id": "pop_muni", "state": "failed", "reason": "source_receipt_missing"}
    )
    release_may_be_built(audit, FIRST)
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        release_may_be_built(audit, FULL)
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        require_complete(audit)


def test_pending_oi03_and_confirmation_are_listed_go_live_deferrals() -> None:
    audit = _first_audit()
    audit["oi03"] = {**audit["oi03"], "state": "pending"}
    audit["confirmations"] = [
        {"task": "S2-T19", "state": "pending", "reason": "confirmation_pending"}
        if row["task"] == "S2-T19"
        else row
        for row in audit["confirmations"]
    ]
    release_may_be_built(audit, FIRST)
    assert golive_deferrals(audit) == ("oi03:pending", "confirmation:S2-T19:pending")
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        release_may_be_built(audit, FULL)


@pytest.mark.parametrize(
    "plant",
    [
        {"id": "pop_muni", "state": "broken", "reason": "x"},
        {"id": "pop_muni", "state": "failed"},
        {"id": 7, "state": "failed", "reason": "x"},
    ],
)
def test_only_the_failed_row_form_is_deferrable(plant: dict[str, Any]) -> None:
    audit = _first_audit()
    audit["completeness"].append(plant)
    _refuses(audit)
    assert golive_deferrals(audit) == ()


@pytest.mark.parametrize("state", ["open", None, 3])
def test_oi03_other_than_recorded_or_pending_still_refuses(state: object) -> None:
    audit = _first_audit()
    audit["oi03"] = {**audit["oi03"], "state": state}
    _refuses(audit)


def test_an_unlisted_unit_in_the_scope_refuses() -> None:
    audit = _first_audit()
    audit["release_scope"]["omitted"].append(
        {
            "unit": "additions",
            "state": "NO_DATA",
            "reason": "additions_deferred_first_release",
        }
    )
    _refuses(audit)


def test_an_omission_row_for_a_key_outside_its_unit_refuses() -> None:
    audit = _first_audit()
    audit["completeness"].append({"id": "pop_muni", **absence("register_tables")})
    _refuses(audit)


def test_an_omission_row_with_another_label_refuses() -> None:
    audit = _first_audit()
    audit["completeness"][1] = {**audit["completeness"][1], "coverage": "zero"}
    _refuses(audit)


def test_a_missing_omission_row_refuses() -> None:
    audit = _first_audit()
    del audit["completeness"][1]
    _refuses(audit)


def test_a_generic_pending_s2_t09_row_refuses() -> None:
    audit = _first_audit()
    audit["confirmations"][0] = {"task": "S2-T09", "state": "pending"}
    _refuses(audit)


def test_the_pin_form_on_another_task_refuses() -> None:
    audit = _first_audit()
    audit["confirmations"] = [
        {"task": row["task"], **absence("method_pins")}
        if row["task"] == "S2-T19"
        else row
        for row in audit["confirmations"]
    ]
    _refuses(audit)


@pytest.mark.parametrize("missing", [[], ["PUB-72"], ["PUB-71", "PUB-72"]])
def test_pub71_omission_accepts_only_exactly_pub71_missing(missing: list[str]) -> None:
    audit = _first_audit()
    audit["regressions"]["missing"] = missing
    _refuses(audit)


def test_pub71_missing_without_its_omission_refuses() -> None:
    audit = _first_audit(frozenset({"register_tables", "busyness", "fsq"}))
    release_may_be_built(audit, FIRST)
    audit["regressions"]["missing"] = ["PUB-71"]
    _refuses(audit)


@pytest.mark.parametrize(
    "plant",
    [
        {"profile": "full", "omitted": []},
        {"profile": "partial", "omitted": []},
        "first-release",
        {"profile": "first-release", "omitted": [{"unit": ["busyness"]}]},
    ],
)
def test_a_malformed_scope_refuses(plant: object) -> None:
    audit = _first_audit()
    audit["release_scope"] = plant
    _refuses(audit)


_UNITS = sorted(UNITS)


@settings(deadline=None, max_examples=80)
@given(
    omitted=st.sets(st.sampled_from(_UNITS), min_size=1),
    scoped=st.booleans(),
)
def test_property_the_two_decisions_differ_only_by_the_profile_list(
    omitted: set[str], scoped: bool
) -> None:
    audit = _first_audit(frozenset(omitted))
    if not scoped:
        del audit["release_scope"]

    def outcome(call: Any, *args: Any) -> str:
        try:
            call(audit, *args)
        except AssemblyError as error:
            return str(error)
        return "built"

    # full is the S2 gate, exactly.
    assert outcome(release_may_be_built, FULL) == outcome(require_complete)
    # A scoped audit within the list is buildable and never passes S2.
    assert outcome(release_may_be_built, FIRST) == (
        "built" if scoped else "assembly_gate_pending"
    )
    assert outcome(require_complete) == "assembly_gate_pending"


# --- the bound profile -------------------------------------------------------------


def test_final_audit_refuses_a_changed_build_record(tmp_path: Path) -> None:
    state = context(tmp_path)
    state.profile = FIRST
    state.omitted = state._plan()
    write_record(tmp_path, "assembly/build.json", {"figure_seed": 17})
    with pytest.raises(AssemblyError, match=r"^assembly_profile_mismatch$"):
        state._check_profile()
    write_record(tmp_path, "assembly/build.json", state._build_record())
    state._check_profile()


def test_final_audit_refuses_a_changed_plan(tmp_path: Path) -> None:
    state = context(tmp_path)
    state.profile = FIRST
    state.omitted = state._plan()
    write_record(tmp_path, "assembly/build.json", state._build_record())
    (tmp_path / "local_expectations").mkdir()
    (tmp_path / "local_expectations/PUB-71.json").write_text("{}")
    with pytest.raises(AssemblyError, match=r"^assembly_profile_mismatch$"):
        state._check_profile()


def test_final_audit_refuses_an_omitted_table_that_appeared(tmp_path: Path) -> None:
    state = context(tmp_path)
    state.profile = FIRST
    state.omitted = state._plan()
    write_record(tmp_path, "assembly/build.json", state._build_record())
    state.tables["pub_register_company"] = [{"SYN": "row"}]
    with pytest.raises(AssemblyError, match=r"^assembly_output_invalid$"):
        state._check_profile()


def test_production_reads_the_profile_module_once() -> None:
    assert assembly_adapters.parse is parse


# --- resume ------------------------------------------------------------------------


@pytest.mark.parametrize(
    "first,second",
    [("full", "first-release"), ("first-release", "full")],
)
def test_a_profile_change_between_run_and_resume_refuses(
    harness: Harness, first: str, second: str
) -> None:
    setting = "EII_PUBLIC_ASSEMBLY_PROFILE"
    outcome = harness.run(environ={setting: first})
    assert outcome.failure is not None and outcome.failure.code == 6
    harness.fail = False
    harness.seen.clear()
    outcome = harness.run(resume=True, environ={setting: second})
    assert outcome.failure is not None
    assert outcome.failure.check == "resume_profile_mismatch"
    assert harness.seen == []


def test_the_same_profile_resumes(harness: Harness) -> None:
    setting = {"EII_PUBLIC_ASSEMBLY_PROFILE": "first-release"}
    harness.run(environ=setting)
    assert record(harness)["assembly_profile"] == "first-release"
    harness.fail = False
    outcome = harness.run(resume=True, environ=setting)
    assert outcome.failure is None


def test_a_full_journal_carries_no_profile_key(harness: Harness) -> None:
    harness.run()
    assert "assembly_profile" not in record(harness)


def test_an_unknown_setting_refuses_before_the_journal(harness: Harness) -> None:
    with pytest.raises(AssemblyError, match=r"^assembly_profile_invalid$"):
        harness.run(environ={"EII_PUBLIC_ASSEMBLY_PROFILE": "partial"})
    assert not (harness.cache / "build-run.json").exists()
    assert harness.seen == []


def test_full_refuses_any_omission_at_the_final_audit(tmp_path: Path) -> None:
    state = context(tmp_path)
    state.omitted = frozenset({"busyness"})
    with pytest.raises(AssemblyError, match=r"^assembly_profile_mismatch$"):
        state._check_profile()


def _first_run_build(tmp_path: Path) -> Any:
    """Real register, busyness, pins, audit, draw and reports; others stubbed.

    Adapted from the S2-T09 pending-run helper of test_method_pin_writer; the
    stubs write only their declared invented outputs.
    """
    from custodian.tests.method_pin_gather_fixtures import (
        stage_method_pin_gather_build,
    )

    from eii_custodian.publicdata.assembly_inventory import INVENTORY

    build, *_ = stage_method_pin_gather_build(tmp_path, stage_outputs=False)
    build.profile = FIRST
    real = {
        "register_tables",
        "busyness",
        "fsq",
        "method_pins",
        "final_audit",
        "draw",
        "reports",
    }
    for item in INVENTORY:
        if item.name in real:
            continue

        def stub(item: Any = item) -> dict[str, str]:
            output: dict[str, str] = {}
            for name in item.outputs:
                output.update(write_record(build.cache, name, {"SYN": item.name}))
            if item.name == "frame":
                build.frame_result = _frame_result(Frame(_cells()))
            return output

        setattr(build, item.name, stub)
    key, sidecar = next(iter(build.receipts.items()))

    def gis_property_singles() -> dict[str, str]:
        build.receipts[key] = sidecar
        build.table(
            "pub_invented",
            [{"period": "2026", "value": str(i), "cell": i} for i in range(25)],
            (key,),
        )
        return build.record(
            "gis_property_singles",
            {"tables": build.tables, "source_tables": build.source_tables},
        )

    build.gis_property_singles = gis_property_singles
    return build


def test_run_checks_the_profile_aware_release_decision(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The runner gates on the profile-aware check, never the bare S2 gate."""
    from eii_custodian.publicdata import assembly_reports

    build = _first_run_build(tmp_path)
    calls: list[tuple[dict[str, Any], Profile]] = []

    def spy(audit: dict[str, Any], profile: Profile) -> None:
        calls.append((audit, profile))
        raise AssemblyError("assembly_gate_pending")

    monkeypatch.setattr(assembly_reports, "require_complete", lambda audit: None)
    monkeypatch.setattr(assembly_reports, "release_may_be_built", spy)
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        build.run()
    assert [profile for _, profile in calls] == [FIRST]


def test_first_release_run_lists_every_omission_in_the_gate_report(
    tmp_path: Path,
) -> None:
    build = _first_run_build(tmp_path)
    pending = _pending_social_review(tmp_path)
    (build.review / "additions_industry.yaml").write_bytes(
        (pending / "additions_industry.yaml").read_bytes()
    )
    # The invented root leaves unrelated sources unread, so the release
    # decision still refuses; every omission is nonetheless written.
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        build.run()
    assert build.omitted == frozenset(UNITS)
    bound = json.loads((build.cache / "assembly/build.json").read_text())
    # The draw adds its figure ids after the final audit checked the record.
    assert bound["figure_seed"] == build.seed
    assert bound["profile"] == "first-release"
    coverage = json.loads((build.cache / "assembly/s2_t08_coverage.json").read_text())
    assert coverage["release_scope"] == {
        **scope(FIRST, frozenset(UNITS)),
        "s2_gate": "not_passed",
    }
    rows = json.loads((build.cache / "assembly/s2_t08_completeness.json").read_text())
    omitted = {row["id"]: row for row in rows if row.get("coverage")}
    assert omitted == {
        "biz_register": {"id": "biz_register", **absence("register_tables")},
        "fc_register/file": {"id": "fc_register/file", **absence("register_tables")},
        "busy_besttime": {"id": "busy_besttime", **absence("busyness")},
        "places_fsq": {"id": "places_fsq", **absence("fsq")},
        "places_fsq/copy": {"id": "places_fsq/copy", **absence("fsq")},
        SOCIAL: {"id": SOCIAL, **absence("industry_additions")},
    }
    pins = json.loads((build.cache / "assembly/s2_t08_confirmations.json").read_text())
    by_task = {row["task"]: row for row in pins}
    assert by_task["S2-T09"] == {"task": "S2-T09", **absence("method_pins")}
    assert by_task["S2-T15"] == {"task": "S2-T15", **absence("fsq")}
    assert not set(REGISTER_TABLES) & set(build.tables)
    assert "pub_venue_busyness" not in build.tables
    # The gathered audit with only its unrelated rows completed: buildable
    # under first-release, never the S2 gate; the difference is the list.
    audit = dict(build.audit)
    audit["completeness"] = [
        row if row.get("coverage") else {"state": "in use"} for row in rows
    ]
    audit["terms"] = [{"own_words_state": "recorded"}]
    audit["oi03"] = {"state": "recorded"}
    audit["confirmations"] = [
        row if row["task"] in TASK_UNITS else {"task": row["task"], "state": "recorded"}
        for row in pins
    ]
    audit["regressions"] = {"missing": ["PUB-71"], "mismatch": ""}
    release_may_be_built(audit, FIRST)
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        require_complete(audit)


# --- fsq -----------------------------------------------------------------------------


def test_first_release_omits_fsq_without_a_selection(tmp_path: Path) -> None:
    state = _first(tmp_path)
    state.fsq()
    stored = json.loads((tmp_path / "assembly/fsq.json").read_text())
    assert stored["reason"] == "fsq_deferred_first_release"
    assert "pub_place_fsq" not in state.tables


def test_full_without_an_fsq_selection_still_refuses(tmp_path: Path) -> None:
    state = _first(tmp_path, frozenset())
    state.profile = FULL
    with pytest.raises(AssemblyError, match=r"^assembly_fsq_missing$"):
        state.fsq()


def _selection_build(tmp_path: Path, omitted: frozenset[str]) -> Any:
    from dataclasses import replace

    from custodian.tests.test_production_adapters import entry

    from eii_custodian.publicdata.review.cache_fixture import write_cached

    row = entry()
    stem = write_cached(tmp_path, row, b'[{"amount":1}]').stem
    (tmp_path / "snapshot_pins.json").write_text(json.dumps({row.key: stem}))
    copy = next(e for e in load_registry() if e.key == "places_fsq/copy")
    state = context(tmp_path, (row, replace(copy)))
    state.omitted = omitted
    return state


def test_first_release_selection_skips_the_unpinned_fsq_copy(tmp_path: Path) -> None:
    state = _selection_build(tmp_path, frozenset({"fsq"}))
    state.reviewed_selections()
    assert "places_fsq/copy" not in state.receipts


def test_full_selection_still_refuses_the_unpinned_fsq_copy(tmp_path: Path) -> None:
    state = _selection_build(tmp_path, frozenset())
    with pytest.raises(AssemblyError, match=r"^snapshot_selection_invalid$"):
        state.reviewed_selections()


def test_first_release_still_verifies_a_pinned_fsq_copy(tmp_path: Path) -> None:
    state = _selection_build(tmp_path, frozenset({"fsq"}))
    pins = json.loads((tmp_path / "snapshot_pins.json").read_text())
    pins["places_fsq/copy"] = "0" * 64
    (tmp_path / "snapshot_pins.json").write_text(json.dumps(pins))
    with pytest.raises(AssemblyError, match=r"^assembly_lineage_missing$"):
        state.reviewed_selections()


def test_only_the_unconditional_units_are_never_fetched() -> None:
    assert fetch_omitted(FULL) == frozenset()
    assert fetch_omitted(FIRST) == {
        "biz_register",
        "fc_register/file",
        "busy_besttime",
        "places_fsq",
        "places_fsq/copy",
    }


def test_first_release_never_requests_the_fsq_copy(harness: Harness) -> None:
    from custodian.tests.test_build_resume import entry as fetch_entry

    harness.entries = (*harness.entries, fetch_entry("places_fsq/copy"))
    harness.run(environ={"EII_PUBLIC_ASSEMBLY_PROFILE": "first-release"})
    assert harness.entries[2].url not in harness.seen
    assert "places_fsq/copy" not in record(harness)["entries"]
    harness.seen.clear()
    harness.run()
    assert harness.entries[2].url in harness.seen


# --- the social-and-personal-services additions slug ----------------------------------

(SOCIAL,) = UNITS["industry_additions"]
REVIEW = Path("custodian/publicdata/review")


def _social() -> Any:
    return next(e for e in load_registry() if e.key == SOCIAL)


def _social_row(**change: object) -> dict[str, object]:
    row: dict[str, object] = {
        "year": "2020",
        "activity_code": "45",
        "main_economic_activity": "SYN activity",
        "lnsht_lqtsdy_lry_ysy": "SYN نشاط",
        "establishment_size": "SYN size",
        "hjm_lmnsh": "SYN حجم",
        "indicator": "SYN indicator",
        "lbyn": "SYN بيان",
        "value": 7,
    }
    row.update(change)
    return {key: value for key, value in row.items() if value is not None}


def _pending_social_review(tmp_path: Path) -> Path:
    review = tmp_path / "SYN-pending-review"
    review.mkdir()
    source = REVIEW / "additions_industry.yaml"
    text = source.read_text(encoding="utf-8")
    head, slug, tail = text.partition(_social().slug + ":")
    assert slug
    assert "    indicators: *s2_indicators\n" in tail
    tail = tail.replace(
        "    indicators: *s2_indicators\n", "    indicators: to_be_confirmed\n", 1
    )
    (review / source.name).write_text(head + slug + tail, encoding="utf-8")
    return review


def test_the_social_slug_is_omitted_only_while_its_indicators_are_open(
    tmp_path: Path,
) -> None:
    from eii_custodian.publicdata.additions.industry import indicators_unconfirmed

    # Main reviewed these labels; pending behaviour uses an invented review.
    assert not indicators_unconfirmed(_social(), REVIEW)
    pending = _pending_social_review(tmp_path)
    assert indicators_unconfirmed(_social(), pending)
    state = context(tmp_path, (_social(),))
    state.profile = FIRST
    assert "industry_additions" not in state._plan()
    state.review = pending
    assert "industry_additions" in state._plan()
    # The same slug under an invented review whose mapping is confirmed.
    review = tmp_path / "review"
    review.mkdir()
    text = (pending / "additions_industry.yaml").read_text(encoding="utf-8")
    head, slug, tail = text.partition(_social().slug + ":")
    confirmed = tail.replace(
        "    indicators: to_be_confirmed\n",
        '    indicators:\n      "SYN indicator": establishments\n',
        1,
    )
    (review / "additions_industry.yaml").write_text(head + slug + confirmed)
    assert not indicators_unconfirmed(_social(), review)
    state.review = review
    assert "industry_additions" not in state._plan()


def test_validate_unlabelled_accepts_the_published_shape() -> None:
    from eii_custodian.publicdata.additions.industry import validate_unlabelled

    validate_unlabelled(_social(), [_social_row(), _social_row(year="2021")], REVIEW)


@pytest.mark.parametrize(
    "change,code",
    [
        ({"lbyn": ""}, "arabic_twin_missing"),
        ({"lbyn": None}, "source_field_absent"),
        ({"SYN_extra": "x"}, "unknown_source_field"),
        ({"activity_code": 45}, "activity_code_form"),
    ],
)
def test_validate_unlabelled_refuses_a_changed_shape(
    change: dict[str, object], code: str
) -> None:
    from eii_custodian.publicdata.additions.common import AdditionError
    from eii_custodian.publicdata.additions.industry import validate_unlabelled

    with pytest.raises(AdditionError) as caught:
        validate_unlabelled(_social(), [_social_row(**change)], REVIEW)
    assert caught.value.name == code


def _additions_spy(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, omitted: frozenset[str]
) -> dict[str, str]:
    seen: dict[str, str] = {}

    def build_additions(cache: Any, entries: Any, selected: Any, *rest: Any) -> Any:
        seen.update(selected)
        raise AssertionError("SYN additions stop")

    monkeypatch.setattr(
        "eii_custodian.publicdata.additions.build.build_additions", build_additions
    )
    validated: list[str] = []
    monkeypatch.setattr(
        Production_,
        "_validate_omitted_additions",
        lambda self, keys: validated.extend(keys),
    )
    state = context(tmp_path, (_social(),))
    state.selected = {SOCIAL: "0" * 64}
    state.omitted = omitted
    with pytest.raises(AssertionError, match="SYN additions stop"):
        state.additions()
    seen["validated"] = ",".join(validated)
    return seen


def test_first_release_additions_leave_the_social_slug_out(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _additions_spy(tmp_path, monkeypatch, frozenset({"industry_additions"}))
    assert SOCIAL not in seen
    assert seen["validated"] == SOCIAL


def test_full_additions_keep_the_social_slug(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen = _additions_spy(tmp_path, monkeypatch, frozenset())
    assert seen[SOCIAL] == "0" * 64
    assert seen["validated"] == ""


def test_final_audit_refuses_a_receipt_for_the_omitted_slug(tmp_path: Path) -> None:
    state = context(tmp_path, (_social(),))
    state.review = _pending_social_review(tmp_path)
    state.profile = FIRST
    state.omitted = state._plan()
    write_record(tmp_path, "assembly/build.json", state._build_record())
    state._check_profile()
    state.receipts[SOCIAL] = {"SYN": "receipt"}
    with pytest.raises(AssemblyError, match=r"^assembly_output_invalid$"):
        state._check_profile()
