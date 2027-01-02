"""The shared order, using only the existing invented-run inputs."""

import ast
from dataclasses import FrozenInstanceError, fields, replace
from pathlib import Path

import pytest
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.test_invented_run import (
    again,
    homes,
    inputs_of,
    nothing_left,
)

from eii_custodian.linkage import LinkageRefusal
from eii_custodian.worldgen import build, invented_run, run_steps
from eii_custodian.worldgen.employment.inputs import WorldRefusal
from eii_custodian.worldgen.employment.month_producer import ConformanceFailure


@pytest.fixture(scope="module")
def ready(tmp_path_factory):
    with pytest.MonkeyPatch.context() as patch:
        yield inputs_of(tmp_path_factory.mktemp("steps"), patch)


def steps_of(inputs):
    return run_steps.StepInputs(
        gender=inputs.gender,
        gender_declaration=inputs.gender_declaration,
        **{
            field.name: getattr(inputs, field.name)
            for field in fields(run_steps.StepInputs)
            if field.name not in {"gender", "gender_declaration"}
        },
    )


def test_standalone_steps_write_the_four_feeds_and_link_them(ready, tmp_path):
    root = tmp_path / "steps"
    result = run_steps.run_steps(steps_of(ready), root)
    assert result.linkage is not None, "the linkage step did not return its report"
    world = invented_run.run_invented(again(ready, tmp_path / "caller"))
    assert result.linkage == world.linkage
    assert result.finished is True
    assert {name: count for name, count in result.linkage.unlinked if count} == {}
    for contract, folder in run_steps.FEEDS.items():
        expected = world.feeds[contract]
        names = sorted(
            p.relative_to(expected) for p in expected.rglob("*") if p.is_file()
        )
        assert names
        assert names == sorted(
            p.relative_to(root / folder)
            for p in (root / folder).rglob("*")
            if p.is_file()
        )
        for name in names:
            assert (root / folder / name).read_bytes() == (expected / name).read_bytes()
    assert (root / "linked" / "linkage_report.json").is_file()


def test_the_refusal_of_the_join_is_not_hidden_by_its_folder(
    ready, tmp_path, monkeypatch
):
    """What lies in the work folder stays, and the word of the join comes out."""

    def refuses(*_given, work_parent):
        (work_parent / "left").write_bytes(b"another writer")
        raise LinkageRefusal("MONEY_TEXT")

    monkeypatch.setattr(run_steps, "link", refuses)
    try:
        run_steps.run_steps(steps_of(ready), tmp_path / "steps")
    except Exception as error:
        assert type(error) is LinkageRefusal, f"{type(error).__name__} came out"
        assert error.reason == "MONEY_TEXT"
    else:
        raise AssertionError("the refusal of the join was lost")
    assert (tmp_path / "steps/step-work/left").read_bytes() == b"another writer"


def test_each_producer_runs_in_the_existing_order(ready, tmp_path, monkeypatch):
    calls, active = [], []

    def watch(target, attribute, name):
        real = getattr(target, attribute)

        def watched(*args, **kwargs):
            if not active and name is not None:
                calls.append(name)
                if name == "pay":
                    assert "homes_feed" in calls, "pay preceded the checked homes"
            active.append(name)
            try:
                return real(*args, **kwargs)
            finally:
                active.pop()

        monkeypatch.setattr(target, attribute, watched)

    for target, attribute, name in (
        (run_steps, "build_december_stock", "stock"),
        (run_steps.spells, "company_months", "company_months"),
        (run_steps.spells, "derive_spells", "walk"),
        (run_steps, "write_register_window", "register"),
        (run_steps, "produce_months", "jobs"),
        (run_steps, "build_reference", "pay_reference"),
        # This preparatory helper also reads company months internally.
        (run_steps, "home_pay", None),
        (run_steps, "monthly_homes", "homes"),
        (run_steps, "write_residence_feed", "homes_feed"),
        (run_steps, "produce_wage_months", "pay"),
        (run_steps, "link", "linkage"),
    ):
        watch(target, attribute, name)
    run_steps.run_steps(steps_of(ready), tmp_path / "steps")
    assert calls == [
        "stock",
        "company_months",
        "walk",
        "register",
        "jobs",
        "pay_reference",
        "homes",
        "homes_feed",
        "pay",
        "linkage",
    ]


@pytest.mark.parametrize("step", ["register", "homes", "jobs", "pay"])
@pytest.mark.parametrize("caller", [False, True], ids=["steps", "invented"])
def test_refusals_keep_the_step_and_the_old_callers_word(
    ready, tmp_path, monkeypatch, step, caller
):
    inputs = again(ready, tmp_path / "caller")
    rule = ""
    if step == "register":
        lost = tuple(
            replace(row, cell=None, cell_gap="no_point") for row in ready.registers.rows
        )
        inputs = replace(inputs, registers=replace(ready.registers, rows=lost))
    elif step == "homes":

        def nowhere(walk, pay):
            handed = homes(walk, pay)
            return replace(
                handed,
                december=[
                    replace(home, cell=None, status="unresolved")
                    for home in handed.december
                ],
            )

        inputs = replace(inputs, homes=nowhere)
    else:
        producer = "produce_months" if step == "jobs" else "produce_wage_months"
        monkeypatch.setattr(
            invented_run if caller else run_steps,
            producer,
            lambda _inputs: ConformanceFailure("DAT-00"),
        )
        rule = ":DAT-00"
    word = "invented_run_refused" if caller else "run_step_refused"

    def went_on(*_args, **_kwargs):
        raise AssertionError(f"a refused {step} reached the next step")

    if step == "register":
        target = invented_run if caller else run_steps
        monkeypatch.setattr(target, "produce_months", went_on)
    elif step == "homes":
        target = invented_run if caller else run_steps
        monkeypatch.setattr(target, "produce_wage_months", went_on)
    elif step == "jobs":
        target = invented_run if caller else run_steps
        monkeypatch.setattr(target, "_homes_and_pay", went_on)
    else:
        monkeypatch.setattr(run_steps, "link", went_on)

    with pytest.raises(WorldRefusal, match=rf"^{word}:{step}{rule}$") as caught:
        if caller:
            invented_run.run_invented(inputs)
        else:
            run_steps.run_steps(steps_of(inputs), tmp_path / "steps")
    assert caught.value.args == (f"{word}:{step}{rule}",)
    assert caught.value.__cause__ is None
    assert caught.value.__context__ is None
    if caller:
        assert nothing_left(inputs)


@pytest.mark.parametrize("caller", [False, True], ids=["steps", "invented"])
def test_a_handed_homes_error_escapes_unchanged(ready, tmp_path, caller):
    class HandedError(Exception):
        pass

    error = HandedError("SYN handed error")

    def broken(_walk, _pay):
        raise error

    inputs = again(ready, tmp_path / "caller", homes=broken)
    with pytest.raises(HandedError, match=r"^SYN handed error$") as caught:
        if caller:
            invented_run.run_invented(inputs)
        else:
            run_steps.run_steps(steps_of(inputs), tmp_path / "steps")
    assert caught.value is error
    if caller:
        assert nothing_left(inputs)


def test_only_two_callers_import_steps_and_build_stays_closed():
    root = repository_root(Path(__file__))
    importers = set()
    for folder in ("core", "custodian", "gateway", "product", "scripts", "evals"):
        source = (
            root / folder / "src" if (root / folder / "src").is_dir() else root / folder
        )
        for path in source.rglob("*.py"):
            if "tests" in path.relative_to(root).parts:
                continue
            tree = ast.parse(path.read_text("utf-8"))
            for node in ast.walk(tree):
                names = []
                if isinstance(node, ast.Import):
                    names = [alias.name for alias in node.names]
                elif isinstance(node, ast.ImportFrom):
                    names = [node.module or ""]
                    if (node.module or "").endswith("worldgen") or node.module is None:
                        names.extend(alias.name for alias in node.names)
                if any(
                    name == "run_steps" or name.endswith("worldgen.run_steps")
                    for name in names
                ):
                    importers.add(path.relative_to(root).as_posix())
    # The second one is the door that holds the opened files against the identity.
    assert importers == {
        "custodian/src/eii_custodian/worldgen/invented_run.py",
        "custodian/src/eii_custodian/worldgen/run_start.py",
    }
    assert build.unfinished_world_producers() == (
        "WORLD_RESIDENCE_PRODUCER_UNFINISHED",
        "WORLD_TRAFFIC_CONVERSION_UNFINISHED",
        "WORLD_RUN_UNJOINED",
    )
    with pytest.raises(WorldRefusal, match=r"^WORLD_MOUNT_ROLES_OI185$"):
        build.build_sealed_world()
    with pytest.raises(WorldRefusal, match=r"^WORLD_RESIDENCE_PRODUCER_UNFINISHED$"):
        build.require_world_producers()


def test_the_handoff_dataclasses_are_frozen_and_print_no_values(ready, tmp_path):
    inputs = steps_of(ready)
    result = run_steps.run_steps(inputs, tmp_path / "steps")
    assert {field.name for field in fields(inputs)} == {
        field.name for field in fields(ready)
    } - {"scratch", "destination", "fit", "movement"}
    for instance in (inputs, result):
        assert repr(instance) == f"{type(instance).__name__}()"
        field = fields(instance)[0]
        with pytest.raises(FrozenInstanceError):
            setattr(instance, field.name, None)
