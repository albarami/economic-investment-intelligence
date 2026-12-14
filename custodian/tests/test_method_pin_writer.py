"""S2-P63: the production writer of the S2-T09 pin pair, all inputs invented.

The ``method_pins`` phase persists the pin artifact and the recorded
generation configuration as one pair from producer inputs bound to the build.
The gather_audit consumer stays the only gate; no live value, public snapshot
or review document is read by the writer or these tests.
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
from pathlib import Path
from typing import Any

import pytest
from custodian.tests.method_card_pin_fixtures import (
    PINS,
    case,
    digest,
    methods_document,
    pending,
    producer_rows,
)
from custodian.tests.method_pin_gather_fixtures import (
    gathered_s2_t09_confirmation,
    otherwise_complete_audit_with_s2_t09,
    stage_method_pin_gather_build,
)
from custodian.tests.test_production_adapters import context
from hypothesis import example, given
from hypothesis import settings as hypothesis_settings
from hypothesis import strategies as st

from eii_custodian.publicdata.assembly import PHASES, AssemblyError
from eii_custodian.publicdata.assembly_adapters import Production
from eii_custodian.publicdata.assembly_inventory import INVENTORY
from eii_custodian.publicdata.assembly_io import bound_files, write_record
from eii_custodian.publicdata.assembly_reports import require_complete
from eii_custodian.publicdata.method_card_validation import completion_evidence

PIN_ARTIFACT = "assembly/s2_t09_pin_artifact.json"
PIN_CONFIG = "assembly/s2_t09_pin_generation_config.json"
PIN_MANIFEST = "assembly/method_pins.json"
PHASE_OUTPUTS = (PIN_MANIFEST, PIN_ARTIFACT, PIN_CONFIG)

# Decision 0094: only these five result pins may stay pending at the S2 gate.
DEFERRED_TO_S7 = (
    "c6.expected_clq",
    "c6.expected_p",
    "c6.expected_q",
    "c7.shared_b_given_a",
    "c7.shared_a_given_b",
)
OI_283_REASON = "OI-283: computed by a later slice task, decision 0094"


def _staged_phase_build(
    tmp_path: Path, *, mutate: Any = None
) -> tuple[Any, dict[str, Any], dict[str, Any], dict[str, Any]]:
    """A gather-rooted Production whose method_pins phase can run on inputs."""
    build, record, artifact, config = stage_method_pin_gather_build(
        tmp_path, mutate=mutate, stage_outputs=False
    )
    build.pin_generation_config = config
    build.pin_rows = producer_rows(artifact["pins"])
    return build, record, artifact, config


def _completion_paths(build: Any) -> tuple[Path, Path, Path, Path]:
    return (
        build.review / "s2_t09_source_checks.yaml",
        build.cache / PIN_ARTIFACT,
        build.cache / PIN_CONFIG,
        build.root / "docs/07_ECONOMIC_METHODS.md",
    )


def _no_credited_output(build: Any) -> None:
    assert not any(name in build.files for name in PHASE_OUTPUTS)
    assert not any((build.cache / name).exists() for name in PHASE_OUTPUTS)


def test_method_pins_phase_writes_pair_binds_hashes_and_evidence(
    tmp_path: Path,
) -> None:
    """The actual Production phase; red on the missing phase, green after."""
    build, record, artifact, config = _staged_phase_build(tmp_path)
    assert record["pins"] and artifact["pins"]
    output = build.method_pins()
    assert set(output) == set(PHASE_OUTPUTS)
    assert set(build.files) >= set(PHASE_OUTPUTS)
    for name in PHASE_OUTPUTS:
        assert build.files[name] == output[name]
    bound_files(build.cache, build.files)
    assert json.loads((build.cache / PIN_ARTIFACT).read_text(encoding="utf-8")) == (
        artifact
    )
    assert json.loads((build.cache / PIN_CONFIG).read_text(encoding="utf-8")) == config
    manifest = json.loads((build.cache / PIN_MANIFEST).read_text(encoding="utf-8"))
    assert manifest["method"] == "public-assembly.method_pins"
    assert manifest["outputs"] == sorted((PIN_ARTIFACT, PIN_CONFIG))
    s2_t09 = gathered_s2_t09_confirmation(build)
    assert s2_t09["state"] == "recorded"
    require_complete(otherwise_complete_audit_with_s2_t09(s2_t09))


def test_method_pins_is_declared_after_busyness_and_before_final_audit() -> None:
    assert (
        PHASES.index("busyness")
        < PHASES.index("method_pins")
        < PHASES.index("final_audit")
    )
    item = next(item for item in INVENTORY if item.name == "method_pins")
    assert item.outputs == PHASE_OUTPUTS
    assert item.inputs
    final_audit = next(item for item in INVENTORY if item.name == "final_audit")
    assert "method_pins" in final_audit.inputs


def test_new_run_removes_stale_pin_outputs_before_any_source_read(
    tmp_path: Path,
) -> None:
    from eii_custodian.publicdata.fetch.build import BuildOutcome, FetchFailure

    for name in PHASE_OUTPUTS:
        write_record(tmp_path, name, {"SYN": "stale earlier run"})
    build = context(tmp_path)

    def refuse():
        assert not any((tmp_path / name).exists() for name in PHASE_OUTPUTS)
        return BuildOutcome((), FetchFailure(6, "invented", "", "unreachable", "", ""))

    build.fetcher = refuse
    with pytest.raises(AssemblyError, match=r"^assembly_fetch_refused$"):
        build.run()
    assert not any((tmp_path / name).exists() for name in PHASE_OUTPUTS)


# S2-P63 round 3 (ruling L-1494): while the S2-T08 part B inputs are not
# bound, the phase never stops the live build. It writes no pair, records its
# closed pending reason for the build report, and the gate refuses the pending
# build after reports.
def test_phase_pends_unbound_generation_configuration(tmp_path: Path) -> None:
    build, *_ = _staged_phase_build(tmp_path)
    build.pin_generation_config = None
    assert build.method_pins() == {}
    _no_credited_output(build)
    assert build.pin_pending_reason == "pin_inputs_missing"


def test_phase_pends_missing_producer_rows(tmp_path: Path) -> None:
    build, *_ = _staged_phase_build(tmp_path)
    build.pin_rows = ()
    assert build.method_pins() == {}
    _no_credited_output(build)
    assert build.pin_pending_reason == "pin_inputs_missing"


def test_phase_pends_a_configuration_that_is_no_mapping(tmp_path: Path) -> None:
    build, *_ = _staged_phase_build(tmp_path)
    build.pin_generation_config = [{"SYN": "not a recorded mapping"}]
    assert build.method_pins() == {}
    _no_credited_output(build)
    assert build.pin_pending_reason == "pin_inputs_missing"


# The bound pair of the boundness boundary: the only shape that still writes.
def test_bound_inputs_still_write_the_pair_with_no_pending_reason(
    tmp_path: Path,
) -> None:
    build, *_ = _staged_phase_build(tmp_path)
    output = build.method_pins()
    assert set(output) == set(PHASE_OUTPUTS)
    assert build.pin_pending_reason == ""
    s2_t09 = gathered_s2_t09_confirmation(build)
    assert s2_t09["state"] == "recorded"
    assert "details" not in s2_t09


# The writer's own closed refusal for direct callers stays: the phase decides
# pending, the writer never accepts an unbound input.
def test_writer_refuses_unbound_inputs_directly(tmp_path: Path) -> None:
    from eii_custodian.publicdata.assembly_method_pins import write_pin_pair

    _paths, _record, artifact, config = case(tmp_path / "case-root")
    with pytest.raises(AssemblyError, match=r"^pin_inputs_missing$"):
        write_pin_pair(tmp_path / "cache", None, producer_rows(artifact["pins"]))
    with pytest.raises(AssemblyError, match=r"^pin_inputs_missing$"):
        write_pin_pair(tmp_path / "cache", config, ())
    assert not (tmp_path / "cache").exists()


@hypothesis_settings(deadline=None, max_examples=40)
@given(
    config=st.one_of(
        st.none(),
        st.booleans(),
        st.integers(),
        st.text(max_size=4),
        st.lists(st.integers(), max_size=3),
    ),
    rows=st.lists(
        st.dictionaries(st.text(max_size=3), st.text(max_size=3)), max_size=2
    ),
)
def test_property_an_unbound_configuration_never_writes_a_pair(config, rows):
    # Oracle written from the plan's words, never from the module's code:
    # without a recorded mapping configuration no pair is written, whatever
    # producer rows are bound, and the closed pending reason is recorded.
    with tempfile.TemporaryDirectory() as folder:
        build, *_ = _staged_phase_build(Path(folder))
        build.pin_generation_config = config
        build.pin_rows = tuple(rows)
        assert build.method_pins() == {}
        _no_credited_output(build)
        assert build.pin_pending_reason == "pin_inputs_missing"


def _pending_run_build(
    tmp_path: Path, *, stale_pair: bool = False, rewrite_pair: bool = False
) -> tuple[Any, dict[str, Any], dict[str, Any], dict[str, Any]]:
    """A gather-rooted Production whose head phases are invented stubs.

    The real ``method_pins``, ``final_audit``, ``draw`` and ``reports``
    adapters run in their production order through ``Production.run``; every
    earlier phase is replaced by a stub that writes only its declared invented
    outputs, and one stub registers an invented 25-row table so the figure
    draw has its review universe. The pin inputs stay unbound: the pending
    state of ruling L-1494, entered the way the live build enters it. With
    ``rewrite_pair`` a stub rewrites a valid pair after the run's sweep, the
    stale-credit shape of round 4 (review N1).
    """
    build, record, artifact, config = stage_method_pin_gather_build(
        tmp_path, stage_outputs=False
    )
    if stale_pair:
        for name in PHASE_OUTPUTS:
            write_record(build.cache, name, {"SYN": "stale earlier run"})
    for item in INVENTORY:
        if item.name in {"method_pins", "final_audit", "draw", "reports"}:
            continue

        def stub(item=item):
            output: dict[str, str] = {}
            for name in item.outputs:
                output.update(write_record(build.cache, name, {"SYN": item.name}))
            return output

        setattr(build, item.name, stub)
    key, sidecar = next(iter(build.receipts.items()))

    def gis_property_singles() -> dict[str, str]:
        # run() clears the bound receipts; the stub rebinds the invented
        # receipt of the fixture before any table or audit reads it.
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
    if rewrite_pair:
        from eii_custodian.publicdata.assembly_method_pins import write_pin_pair

        busyness = build.busyness

        def rewrite_and_stub() -> dict[str, str]:
            # Round 4 (review N1): a valid pair written after the run's sweep
            # by a phase that is not the pin phase. The pending pin phase must
            # still never credit it.
            write_pin_pair(build.cache, config, producer_rows(artifact["pins"]))
            return busyness()

        build.busyness = rewrite_and_stub
    return build, record, artifact, config


def _s2_t09_row(cache: Path, name: str) -> dict[str, Any]:
    rows = json.loads((cache / name).read_text(encoding="utf-8"))
    return next(item for item in rows if item["task"] == "S2-T09")


def test_pending_pin_state_build_reaches_reports_and_records_its_reason(
    tmp_path: Path,
) -> None:
    build, *_ = _pending_run_build(tmp_path)
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        build.run()
    # The run continued past the pending phase to the report writer.
    for name in (
        "assembly/final_audit.json",
        "assembly/draw_values.json",
        "assembly/s2_t08_completeness.json",
        "assembly/s2_t08_terms.json",
        "assembly/s2_t08_coverage.json",
        "assembly/s2_t08_oi03.json",
        "assembly/s2_t08_confirmations.json",
        "assembly/s2_t08_investment.json",
        "assembly/s2_t08_draw.json",
    ):
        assert (build.cache / name).is_file(), name
    row = _s2_t09_row(build.cache, "assembly/s2_t08_confirmations.json")
    assert row["state"] == "pending"
    assert row["details"] == {"pending_reason": "pin_inputs_missing"}
    _no_credited_output(build)


def test_require_complete_refuses_the_pending_pin_state(tmp_path: Path) -> None:
    build, *_ = _staged_phase_build(tmp_path)
    build.pin_generation_config = None
    assert build.method_pins() == {}
    build.final_audit()
    row = next(
        item for item in build.audit["confirmations"] if item["task"] == "S2-T09"
    )
    assert row["state"] == "pending"
    assert row["details"] == {"pending_reason": "pin_inputs_missing"}
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        require_complete(otherwise_complete_audit_with_s2_t09(row))


def test_pending_pin_state_never_credits_a_stale_pair_of_an_earlier_run(
    tmp_path: Path,
) -> None:
    build, *_ = _pending_run_build(tmp_path, stale_pair=True)
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        build.run()
    # The new run removed the stale pair before any source read, the pending
    # phase wrote nothing over it, and the report credits no pin output.
    _no_credited_output(build)
    row = _s2_t09_row(build.cache, "assembly/s2_t08_confirmations.json")
    assert row["state"] == "pending"
    assert row["details"] == {"pending_reason": "pin_inputs_missing"}


# S2-P63 round 4 (review N1): one input changed from the round-3 pending
# plant — the pair on disk is a *valid* pair of an earlier run, not junk that
# would fail validation anyway. The pending phase wrote nothing, so the S2-T09
# row stays pending whatever the disk holds, and the gate keeps refusing.
def test_pending_pin_state_never_credits_a_valid_stale_pair_on_disk(
    tmp_path: Path,
) -> None:
    build, *_ = stage_method_pin_gather_build(tmp_path)
    assert (build.cache / PIN_ARTIFACT).is_file()
    assert (build.cache / PIN_CONFIG).is_file()
    build.pin_generation_config = None
    build.pin_rows = ()
    assert build.method_pins() == {}
    row = gathered_s2_t09_confirmation(build)
    assert row["state"] == "pending"
    assert row["details"] == {"pending_reason": "pin_inputs_missing"}
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        require_complete(otherwise_complete_audit_with_s2_t09(row))


def test_pending_pin_state_never_credits_a_pair_rewritten_after_the_sweep(
    tmp_path: Path,
) -> None:
    build, *_ = _pending_run_build(tmp_path, rewrite_pair=True)
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        build.run()
    # The rewritten pair is on disk, but the pending phase did not write it:
    # the report row stays pending and the gate keeps refusing.
    assert (build.cache / PIN_ARTIFACT).is_file()
    assert (build.cache / PIN_CONFIG).is_file()
    row = _s2_t09_row(build.cache, "assembly/s2_t08_confirmations.json")
    assert row["state"] == "pending"
    assert row["details"] == {"pending_reason": "pin_inputs_missing"}


@hypothesis_settings(deadline=None, max_examples=20)
@given(
    disk=st.sampled_from(("absent", "junk", "valid", "artifact_only", "config_only"))
)
def test_property_a_pending_phase_never_credits_whatever_pair_is_on_disk(disk):
    # Oracle written from ruling L-1494 and review N1, never from the module's
    # code: a pending phase wrote no pair, so whatever state the disk holds —
    # no pair, junk, a valid pair of an earlier run, or either half alone —
    # the S2-T09 row is pending with the closed reason and the gate refuses.
    with tempfile.TemporaryDirectory() as folder:
        build, *_ = stage_method_pin_gather_build(Path(folder))
        artifact_file = build.cache / PIN_ARTIFACT
        config_file = build.cache / PIN_CONFIG
        if disk == "absent":
            artifact_file.unlink()
            config_file.unlink()
        elif disk == "junk":
            artifact_file.write_text("SYN junk of an earlier run", encoding="utf-8")
            config_file.write_text("SYN junk of an earlier run", encoding="utf-8")
        elif disk == "artifact_only":
            config_file.unlink()
        elif disk == "config_only":
            artifact_file.unlink()
        build.pin_generation_config = None
        build.pin_rows = ()
        assert build.method_pins() == {}
        row = gathered_s2_t09_confirmation(build)
        assert row["state"] == "pending"
        assert row["details"] == {"pending_reason": "pin_inputs_missing"}
        with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
            require_complete(otherwise_complete_audit_with_s2_t09(row))


def test_a_later_bound_run_leaves_no_stale_pending_reason(tmp_path: Path) -> None:
    build, _record, artifact, config = _pending_run_build(tmp_path)
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        build.run()
    build.pin_generation_config = config
    build.pin_rows = producer_rows(artifact["pins"])
    try:
        build.run()
    except AssemblyError as exc:
        # Other gates may still be pending on invented inputs; no pin reason
        # may survive the bound run.
        assert str(exc) == "assembly_gate_pending"
    assert set(PHASE_OUTPUTS) <= set(build.files)
    assert (build.cache / PIN_ARTIFACT).is_file()
    row = next(
        item for item in build.audit["confirmations"] if item["task"] == "S2-T09"
    )
    assert row["state"] == "recorded"
    assert "details" not in row


def test_phase_refuses_missing_producer_row(tmp_path: Path) -> None:
    build, *_ = _staged_phase_build(tmp_path)
    build.pin_rows = build.pin_rows[:-1]
    with pytest.raises(ValueError, match=r"^pin_missing_or_duplicate$"):
        build.method_pins()
    _no_credited_output(build)


def test_phase_refuses_missing_configuration_pin(tmp_path: Path) -> None:
    build, _, _, config = _staged_phase_build(tmp_path)
    del config["pins"]["wilson.period"]
    with pytest.raises(ValueError, match=r"^pin_artifact_missing$"):
        build.method_pins()
    _no_credited_output(build)


def test_phase_refuses_unknown_pin_row(tmp_path: Path) -> None:
    build, *_ = _staged_phase_build(tmp_path)
    build.pin_rows = [
        *build.pin_rows,
        {"pin_id": "invented.extra", "values": {}, "source_lineage": []},
    ]
    with pytest.raises(ValueError, match=r"^pin_artifact_duplicate_or_unknown$"):
        build.method_pins()
    _no_credited_output(build)


def test_phase_refuses_failed_second_write_and_leaves_no_half_pair(
    tmp_path: Path,
) -> None:
    build, *_ = _staged_phase_build(tmp_path)
    # The artifact write succeeds; the configuration write cannot start.
    (build.cache / PIN_CONFIG).mkdir(parents=True)
    with pytest.raises(AssemblyError, match=r"^pin_output_pair_unwritten$"):
        build.method_pins()
    assert not (build.cache / PIN_ARTIFACT).exists()
    assert PIN_ARTIFACT not in build.files


def test_second_write_refusal_keeps_no_output_in_the_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """S3L2-PKASMIO.rv4: the artifact write succeeds and the configuration
    write refuses; the refusal keeps its type and closed word, leaves no half
    pair, and no frame keeps the first write's name and digest."""
    from custodian.tests.test_grid_rows_memory import assert_no_record_locals

    from eii_custodian.publicdata import assembly_method_pins

    build, *_ = _staged_phase_build(tmp_path)
    monkeypatch.setattr(assembly_method_pins, "pin_inputs_bound", lambda *_: True)
    monkeypatch.setattr(
        assembly_method_pins,
        "produce_pin_artifact",
        lambda *_args: {"pins": {"SYN-ART": "SYN-ART"}},
    )
    written: list[str] = []
    real_write = assembly_method_pins.write_record

    def recording(cache: Path, name: str, value: object) -> dict[str, str]:
        written.append(name)
        return real_write(cache, name, value)

    monkeypatch.setattr(assembly_method_pins, "write_record", recording)
    with pytest.raises(AssemblyError, match=r"^pin_output_pair_unwritten$") as caught:
        assembly_method_pins.write_pin_pair(
            build.cache, {"SYN-MARK": "SYN-MARK\ud800"}, build.pin_rows
        )
    assert written == [PIN_ARTIFACT, PIN_CONFIG]
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    assert_no_record_locals(caught.value, "SYN-MARK")
    _no_credited_output(build)


def test_unencodable_artifact_refuses_with_no_record_in_the_traceback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """FRAMEMEM R5: the translated refusal keeps its type and closed word, and
    neither it nor its traceback keeps the record (S3L2-PKASMIO.rv3)."""
    from custodian.tests.test_grid_rows_memory import assert_no_record_locals

    from eii_custodian.publicdata import assembly_method_pins

    build, *_ = _staged_phase_build(tmp_path)
    monkeypatch.setattr(
        assembly_method_pins,
        "produce_pin_artifact",
        lambda *_args: {"pins": {"SYN-MARK": "SYN-MARK\ud800"}},
    )
    with pytest.raises(AssemblyError, match=r"^pin_output_pair_unwritten$") as caught:
        assembly_method_pins.write_pin_pair(
            build.cache, build.pin_generation_config, build.pin_rows
        )
    assert caught.value.__context__ is None
    assert caught.value.__cause__ is None
    assert_no_record_locals(caught.value, "SYN-MARK")
    _no_credited_output(build)


# S2-P63 round 2 (review RV1 F1, RV2): only the configuration output is a
# symlink to a file outside the cache. The refused second write must leave no
# half pair under any refusal: the new artifact is removed, the symlink itself
# is removed without following it, and its target survives.
def test_phase_refuses_symlinked_configuration_output_and_leaves_no_half_pair(
    tmp_path: Path,
) -> None:
    build, *_ = _staged_phase_build(tmp_path)
    outside = tmp_path / "outside-the-cache.json"
    outside.write_text("SYN body outside the cache", encoding="utf-8")
    (build.cache / PIN_CONFIG).symlink_to(outside)
    with pytest.raises(AssemblyError, match=r"^pin_output_pair_unwritten$"):
        build.method_pins()
    _no_credited_output(build)
    assert not (build.cache / PIN_ARTIFACT).exists()
    assert not (build.cache / PIN_CONFIG).is_symlink()
    assert not (build.cache / PIN_CONFIG).exists()
    assert outside.read_text(encoding="utf-8") == "SYN body outside the cache"


# S2-P63 round 4 (review N2): the assembly folder itself is a symlink to a
# folder outside the cache. The refused write never deletes through the
# symlinked parent: nothing was written inside the cache envelope, so there is
# no half pair to remove, and the outside file survives with its body
# unchanged.
def test_phase_refuses_a_symlinked_assembly_folder_and_never_touches_outside(
    tmp_path: Path,
) -> None:
    build, *_ = _staged_phase_build(tmp_path)
    outside = tmp_path / "outside-cache"
    outside.mkdir()
    body = "SYN body outside the cache"
    victim = outside / "s2_t09_pin_artifact.json"
    victim.write_text(body, encoding="utf-8")
    assembly = build.cache / "assembly"
    shutil.rmtree(assembly)
    assembly.symlink_to(outside)
    with pytest.raises(AssemblyError, match=r"^pin_output_pair_unwritten$"):
        build.method_pins()
    assert victim.read_text(encoding="utf-8") == body
    assert assembly.is_symlink()
    assert PIN_ARTIFACT not in build.files
    assert PIN_CONFIG not in build.files


@hypothesis_settings(deadline=None, max_examples=30)
@given(
    cache_is_link=st.booleans(),
    parent_is_link=st.booleans(),
    artifact_shape=st.sampled_from(("absent", "file", "link")),
    config_shape=st.sampled_from(("absent", "file", "link")),
)
def test_property_half_pair_cleanup_never_reaches_past_the_cache(
    cache_is_link, parent_is_link, artifact_shape, config_shape
):
    # Oracle written from rule 13 and review N2, never from the module's code:
    # the best-effort cleanup may remove a half only inside a cache whose root
    # and assembly folder resolve without a symlink; nothing is ever deleted
    # through a symlinked root or parent, so every regular file outside the
    # cache survives with its body unchanged, and when the envelope is real
    # no half pair survives inside it.
    from eii_custodian.publicdata.assembly_method_pins import _drop_half_pair

    with tempfile.TemporaryDirectory() as folder:
        tmp = Path(folder)
        store = tmp / "store"
        outside = tmp / "outside"
        store.mkdir()
        outside.mkdir()
        cache = tmp / "cache"
        if cache_is_link:
            cache.symlink_to(store)
        else:
            cache.mkdir()
        holder = store if cache_is_link else cache
        assembly = holder / "assembly"
        if parent_is_link:
            assembly.symlink_to(outside)
        else:
            assembly.mkdir()
        for name, shape in (
            (PIN_ARTIFACT, artifact_shape),
            (PIN_CONFIG, config_shape),
        ):
            if shape == "file":
                (assembly / Path(name).name).write_text(
                    "SYN half body of " + name, encoding="utf-8"
                )
            elif shape == "link":
                victim = outside / ("victim-" + Path(name).name)
                victim.write_text("SYN victim body of " + name, encoding="utf-8")
                (assembly / Path(name).name).symlink_to(victim)
        before = {
            entry.name: (
                entry.read_text(encoding="utf-8")
                if entry.is_file() and not entry.is_symlink()
                else None
            )
            for entry in outside.iterdir()
        }
        _drop_half_pair(cache)
        after = {
            entry.name: (
                entry.read_text(encoding="utf-8")
                if entry.is_file() and not entry.is_symlink()
                else None
            )
            for entry in outside.iterdir()
        }
        assert after == before
        if not cache_is_link and not parent_is_link:
            for name in (PIN_ARTIFACT, PIN_CONFIG):
                assert not (cache / name).exists()


# S2-P63 round 2 (review RV1 F1): the widened pair guard also covers the
# serialization refusals of either write. One input changed: one recorded
# setting carries a value the canonical JSON writer must refuse.
def test_phase_refuses_unserializable_setting_and_leaves_no_half_pair(
    tmp_path: Path,
) -> None:
    build, *_ = _staged_phase_build(tmp_path)
    build.pin_generation_config["pins"]["wilson.period"]["nan_setting"] = float("nan")
    with pytest.raises(AssemblyError, match=r"^pin_output_pair_unwritten$"):
        build.method_pins()
    _no_credited_output(build)


# S2-P63 round 3 (ruling L-1494): the unbound-input case no longer refuses at
# the phase; the pending build runs on and the run's own gate refuses, and the
# command reports that closed reason, never the generic assembly_build_refused.
@pytest.mark.parametrize(
    "planted,reason",
    [
        ("pending_inputs", "assembly_gate_pending"),
        ("failed_second_write", "pin_output_pair_unwritten"),
    ],
)
def test_build_public_reports_the_phase_s_own_closed_pin_refusals(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, planted: str, reason: str
) -> None:
    from custodian.tests.test_source_completeness import entry

    from eii_custodian.publicdata.fetch.build import run_build

    if planted == "pending_inputs":

        def run(build: Production) -> dict[str, str]:
            # The live command binds no pin input: the phase stays pending,
            # writes no pair, and the run's own gate refuses after reports.
            assert build.method_pins() == {}
            assert not (build.cache / PIN_ARTIFACT).exists()
            require_complete(build.audit)

    else:
        # Bound, schema-valid inputs; only the second write of the pair fails.
        _paths, _record, artifact, config = case(tmp_path / "case-root")
        (tmp_path / PIN_CONFIG).mkdir(parents=True)

        def run(build: Production) -> dict[str, str]:
            build.pin_generation_config = config
            build.pin_rows = producer_rows(artifact["pins"])
            return build.method_pins()

    monkeypatch.setattr(Production, "run", run)
    outcome = run_build(
        (entry(),),
        lambda url: pytest.fail("network called"),
        tmp_path,
        lambda: "2026-11-22T00:00:00Z",
        lambda seconds: None,
        seed=36,
    )
    assert outcome.failure is not None
    assert outcome.failure.check == reason
    assert outcome.lines == (
        f"FAIL assembly {reason} expected=verified ordered outputs observed=NO_DATA",
    )


def test_consumer_refuses_changed_receipt_hash_of_written_pair(
    tmp_path: Path,
) -> None:
    build, *_ = _staged_phase_build(tmp_path)
    build.method_pins()
    key = next(iter(build.receipts))
    build.receipts[key] = {**build.receipts[key], "sha256": digest(b"other body")}
    with pytest.raises(ValueError, match=r"^pin_lineage_receipt_mismatch$"):
        completion_evidence(
            *_completion_paths(build),
            gate="S2",
            registry=build.entries,
            receipts=build.receipts,
        )
    s2_t09 = gathered_s2_t09_confirmation(build)
    assert s2_t09["state"] == "pending"
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        require_complete(otherwise_complete_audit_with_s2_t09(s2_t09))


def test_consumer_refuses_mismatched_configuration_settings(tmp_path: Path) -> None:
    build, *_ = _staged_phase_build(tmp_path)
    build.pin_generation_config["pins"]["wilson.period"]["fixture_setting"] = (
        "invented-other"
    )
    build.method_pins()
    with pytest.raises(ValueError, match=r"^pin_settings_hash_mismatch$"):
        completion_evidence(
            *_completion_paths(build),
            gate="S2",
            registry=build.entries,
            receipts=build.receipts,
        )
    s2_t09 = gathered_s2_t09_confirmation(build)
    assert s2_t09["state"] == "pending"
    with pytest.raises(AssemblyError, match=r"^assembly_gate_pending$"):
        require_complete(otherwise_complete_audit_with_s2_t09(s2_t09))


def _pend_deferred(paths, record, artifact, config):
    """The five decision-0094 result pins stay pending everywhere, not stand-ins."""
    for row in record["pins"]:
        if row["pin_id"] in DEFERRED_TO_S7:
            pending(row)
            row["unpinned_reason"] = OI_283_REASON
    for produced in artifact["pins"]:
        if produced["pin_id"] in DEFERRED_TO_S7:
            produced["values"] = {}
            produced["source_lineage"] = []
    paths[3].write_text(methods_document(record["pins"]), encoding="utf-8")


def test_deferred_pending_pair_reaches_s2_and_is_refused_at_s7(
    tmp_path: Path,
) -> None:
    build, *_ = _staged_phase_build(tmp_path, mutate=_pend_deferred)
    build.method_pins()
    written = json.loads((build.cache / PIN_ARTIFACT).read_text(encoding="utf-8"))
    pending_rows = [row for row in written["pins"] if row["pin_id"] in DEFERRED_TO_S7]
    assert len(pending_rows) == len(DEFERRED_TO_S7)
    assert all(
        row["values"] == {} and row["source_lineage"] == [] for row in pending_rows
    )
    assert set(
        completion_evidence(
            *_completion_paths(build),
            gate="S2",
            registry=build.entries,
            receipts=build.receipts,
        )
    ) == set(PINS)
    refusal = "S7:unpinned:" + ",".join(sorted(DEFERRED_TO_S7))
    with pytest.raises(ValueError, match=r"^" + re.escape(refusal) + "$"):
        completion_evidence(
            *_completion_paths(build),
            gate="S7",
            registry=build.entries,
            receipts=build.receipts,
        )
    s2_t09 = gathered_s2_t09_confirmation(build)
    assert s2_t09["state"] == "recorded"
    require_complete(otherwise_complete_audit_with_s2_t09(s2_t09))


def _ordinary_pin_build(tmp_path, monkeypatch, *, mutate=None):
    """Use the ordinary command and constructor; replace only unrelated phases."""
    from commands import build_public

    staged, record, artifact, config = _staged_phase_build(tmp_path, mutate=mutate)
    seen = []

    def run(build):
        assert build.pin_generation_config is config
        assert build.pin_rows is staged.pin_rows
        # The other producers' invented receipt handoff, already exercised by
        # their adapter tests. The pin phase and its consumer stay real.
        build.root = staged.root
        build.review = staged.review
        build.receipts.update(staged.receipts)
        build.method_pins()
        seen.append(build)
        return ()

    monkeypatch.setattr(build_public, "load_registry", lambda: staged.entries)
    monkeypatch.setattr(build_public, "CACHE_RELATIVE", "cache")
    monkeypatch.setattr(Production, "run", run)
    result = build_public.run(
        tmp_path,
        {},
        [],
        transport=lambda url: pytest.fail("network called"),
        pin_generation_config=config,
        pin_rows=staged.pin_rows,
    )
    assert result == 0
    assert len(seen) == 1
    return seen[0], record, artifact, config


def test_ordinary_entrypoint_binds_pin_inputs_and_persisted_config_hash(
    tmp_path, monkeypatch
):
    build, record, artifact, config = _ordinary_pin_build(tmp_path, monkeypatch)
    assert json.loads((build.cache / PIN_ARTIFACT).read_bytes()) == artifact
    assert json.loads((build.cache / PIN_CONFIG).read_bytes()) == config
    assert {row["settings_sha256"] for row in record["pins"]} == {
        digest((build.cache / PIN_CONFIG).read_bytes())
    }
    assert set(
        completion_evidence(
            *_completion_paths(build),
            gate="S2",
            registry=build.entries,
            receipts=build.receipts,
        )
    ) == set(PINS)


@pytest.mark.parametrize(
    "change,reason",
    [
        ("missing_binding", "pin_lineage_receipt_missing"),
        ("foreign_binding", "pin_lineage_source_unknown"),
        ("stale_binding", "pin_lineage_receipt_mismatch"),
        ("artifact_removed", "pin_input_unreadable"),
        ("configuration_removed", "pin_input_unreadable"),
        ("configuration_changed", "pin_settings_hash_mismatch"),
    ],
)
def test_ordinary_pair_consumer_refuses_one_changed_input(
    tmp_path, monkeypatch, change, reason
):
    build, *_ = _ordinary_pin_build(tmp_path, monkeypatch)
    key = next(iter(build.receipts))
    if change == "missing_binding":
        del build.receipts[key]
    elif change == "foreign_binding":
        build.entries = tuple(e for e in build.entries if e.key != key)
    elif change == "stale_binding":
        build.receipts[key] = {**build.receipts[key], "sha256": digest(b"SYN stale")}
    elif change == "artifact_removed":
        (build.cache / PIN_ARTIFACT).unlink()
    elif change == "configuration_removed":
        (build.cache / PIN_CONFIG).unlink()
    else:
        # Change only the bytes after the review hash: settings still agree.
        # Removing the hash guard alone must admit this otherwise valid pair.
        path = build.cache / PIN_CONFIG
        path.write_bytes(path.read_bytes() + b" \n")
    with pytest.raises(ValueError, match="^" + reason + "$"):
        completion_evidence(
            *_completion_paths(build),
            gate="S2",
            registry=build.entries,
            receipts=build.receipts,
        )


def test_ordinary_entrypoint_allows_only_the_decision_0094_pending_pins(
    tmp_path, monkeypatch
):
    build, *_ = _ordinary_pin_build(tmp_path, monkeypatch, mutate=_pend_deferred)
    written = json.loads((build.cache / PIN_ARTIFACT).read_bytes())
    assert {row["pin_id"] for row in written["pins"] if not row["values"]} == set(
        DEFERRED_TO_S7
    )
    assert set(
        completion_evidence(
            *_completion_paths(build),
            gate="S2",
            registry=build.entries,
            receipts=build.receipts,
        )
    ) == set(PINS)


@hypothesis_settings(deadline=None, max_examples=30)
@example(setting={}, reverse=False)
@example(setting={"SYN one": None}, reverse=True)
@example(setting={"SYN a": "same", "SYN b": "same"}, reverse=True)
@given(
    setting=st.dictionaries(
        st.text(alphabet='SYN abcéع\n"\\', max_size=12),
        st.one_of(st.none(), st.booleans(), st.integers(), st.text(max_size=30)),
        max_size=6,
    ),
    reverse=st.booleans(),
)
def test_property_ordinary_configuration_bytes_bind_the_review_hash(setting, reverse):
    """Serialization preserves arbitrary settings and hashes the persisted bytes."""
    with tempfile.TemporaryDirectory() as folder, pytest.MonkeyPatch.context() as patch:

        def configure(paths, record, artifact, config):
            config["pins"]["wilson.period"]["SYN settings"] = setting
            # The reviewer binds the explicitly recorded bytes before the run.
            write_record(paths[2].parent, paths[2].name, config)
            for row in record["pins"]:
                row["settings_sha256"] = digest(paths[2].read_bytes())
            if reverse:
                config["pins"] = dict(reversed(tuple(config["pins"].items())))
            artifact["pins"][0]["settings"] = config["pins"]["wilson.period"]

        root = Path(folder)
        build, record, _, config = _ordinary_pin_build(root, patch, mutate=configure)
        body = (build.cache / PIN_CONFIG).read_bytes()
        assert json.loads(body) == config
        assert {row["settings_sha256"] for row in record["pins"]} == {digest(body)}
        assert set(
            completion_evidence(
                *_completion_paths(build),
                gate="S2",
                registry=build.entries,
                receipts=build.receipts,
            )
        ) == set(PINS)
