"""SYN-08 sweep list and one-run settings; invented values only."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest
import yaml
from custodian.tests.repository_root import repository_root
from custodian.tests.worldgen.test_sealed_world_manifest import anchor

from eii_custodian.worldgen.calibration.manifest import (
    ManifestError,
    validate_manifest,
)
from eii_custodian.worldgen.calibration.sweep import (
    SweepError,
    SweepRun,
    settings_for_run,
    sweep_runs,
)

ALPHA = b""""test.alpha":
  status: ASSUMED
  value: "mid"
  range: ["low", "mid", "high"]
  sweep: ["low", "mid", "high"]
"""
BETA = b""""test.beta":
  status: ASSUMED
  value: "left"
  range: ["left", "right"]
  sweep: ["left", "right"]
"""
GAMMA = b""""test.gamma":
  status: ASSUMED
  value: only
  range: [only]
  sweep: [only]
"""
ANCHORED = b""""test.anchor":
  status: ANCHORED
  value: public_value
  source_ids: [test_public]
"""
PINNED = b""""sched.block_lunch_start":
  status: ASSUMED
  value: "12:00"
  pinned_to: weekday_lunch
"""
T1_BODY = ALPHA + BETA + GAMMA + ANCHORED + PINNED
T1_REORDERED = PINNED + ANCHORED + GAMMA + BETA + ALPHA
SOURCE = (anchor(),)
TRACKED_IDS = (
    "lic_active",
    "S8",
    "S10",
    "S17",
    "S23",
    "S25",
    "S37",
    "S39",
    "S36",
    "S41",
    "S43",
    "S1",
    "S5",
    "S6",
    "worldpop_qat_agesex",
)
SECRET_KEY = "secret.alpha"
SECRET_VALUE = "hidden_token"


def _manifest(body: bytes, sources: tuple = ()):
    return validate_manifest(body, sources)


def _runs(body: bytes, sources: tuple = ()):
    return sweep_runs(_manifest(body, sources))


def _expected_t1(sha256: str) -> tuple[SweepRun, ...]:
    return (
        SweepRun("test.alpha", 0, "low", False, sha256),
        SweepRun("test.alpha", 1, "mid", True, sha256),
        SweepRun("test.alpha", 2, "high", False, sha256),
        SweepRun("test.beta", 0, "left", True, sha256),
        SweepRun("test.beta", 1, "right", False, sha256),
        SweepRun("test.gamma", 0, "only", True, sha256),
    )


def _value_span(text: str, key: str) -> tuple[int, int]:
    document = yaml.compose(text, Loader=yaml.SafeLoader)
    assert isinstance(document, yaml.MappingNode)
    for key_node, row in document.value:
        if key_node.value != key:
            continue
        assert isinstance(row, yaml.MappingNode)
        for field, value_node in row.value:
            if field.value == "value":
                return value_node.start_mark.index, value_node.end_mark.index
    raise AssertionError("missing value")


def _without_sha(runs: tuple[SweepRun, ...]) -> tuple[tuple, ...]:
    return tuple((run.key, run.place, run.value, run.is_default) for run in runs)


def _refusal_text(error: BaseException) -> str:
    parts = [str(error), repr(error), "".join(str(arg) for arg in error.args)]
    cause = error.__cause__
    context = error.__context__
    if cause is not None:
        parts.extend((str(cause), repr(cause)))
    if context is not None:
        parts.extend((str(context), repr(context)))
    return "\n".join(parts)


def test_t1_six_runs_defaults_and_pinned_named():
    manifest = _manifest(T1_BODY, SOURCE)
    runs, pinned = sweep_runs(manifest)
    assert runs == _expected_t1(manifest.sha256)
    assert sum(1 for run in runs if run.is_default) == 3
    assert pinned == ("sched.block_lunch_start",)
    other = _manifest(T1_REORDERED, SOURCE)
    other_runs, other_pinned = sweep_runs(other)
    assert other.sha256 != manifest.sha256
    assert _without_sha(other_runs) == _without_sha(runs)
    assert other_pinned == pinned
    assert all(run.sha256 == other.sha256 for run in other_runs)


@pytest.mark.parametrize(
    "body",
    [
        b""""test.rate":
  status: ASSUMED
  value: "0.5"
  range: ["0.5", "1"]
  sweep: ["0.5", "0.5", "1"]
""",
        b""""test.rate":
  status: ASSUMED
  value: 0.5
  range: [0.5, 1]
  sweep: [0.5, 0.50, 1]
""",
        b""""test.rate":
  status: ASSUMED
  value: "0.5"
  range: ["0.5", "1"]
  sweep: ["0.5", "0.50", "1"]
""",
    ],
)
def test_t2_duplicate_list_value_refused(body):
    manifest = _manifest(body, ())
    with pytest.raises(SweepError, match=r"^SWEEP_DUPLICATE$") as caught:
        sweep_runs(manifest)
    assert caught.value.args == ("SWEEP_DUPLICATE",)
    assert caught.value.__cause__ is caught.value.__context__ is None


def test_t3_each_run_changes_only_that_value():
    manifest = _manifest(T1_BODY, SOURCE)
    runs, _pinned = sweep_runs(manifest)
    parent = T1_BODY.decode()
    for run in runs:
        changed = settings_for_run(T1_BODY, SOURCE, run)
        if run.is_default:
            assert changed == T1_BODY
            continue
        text = changed.decode()
        start, end = _value_span(parent, run.key)
        new_start, new_end = _value_span(text, run.key)
        assert parent[:start] == text[:new_start]
        assert parent[end:] == text[new_end:]
        before = _manifest(T1_BODY, SOURCE)
        after = validate_manifest(changed, SOURCE)
        differed = [
            (left.key, left.value, right.value)
            for left, right in zip(before.parameters, after.parameters, strict=True)
            if left.value != right.value
            or left.sweep != right.sweep
            or left.status != right.status
            or left.source_ids != right.source_ids
        ]
        assert differed == [(run.key, before.parameter(run.key).value, run.value)]
        assert after.parameter(run.key).value == run.value


def test_t4_comments_unicode_quotes_unquoted_and_multiline_list():
    body = (
        "# café comment before the entries\n"
        '"test.quoted":\n'
        "  status: ASSUMED\n"
        '  value: "keep"\n'
        "  range: [\"keep\", 'swap']\n"
        "  sweep:\n"
        '    - "keep"\n'
        "    - 'swap'\n"
        '"test.number":\n'
        "  status: ASSUMED\n"
        "  value: 0.5\n"
        "  range: [0.5, 1]\n"
        "  sweep: [0.5, 1]\n"
        '"test.single":\n'
        "  status: ASSUMED\n"
        "  value: 'here'\n"
        "  range: ['here', 'there']\n"
        "  sweep: ['here', 'there']\n"
    ).encode()
    manifest = _manifest(body, ())
    runs, pinned = sweep_runs(manifest)
    assert pinned == ()
    parent = body.decode()
    assert "café" in parent
    for run in runs:
        changed = settings_for_run(body, (), run)
        if run.is_default:
            assert changed == body
            continue
        text = changed.decode()
        start, end = _value_span(parent, run.key)
        new_start, new_end = _value_span(text, run.key)
        assert parent[:start] == text[:new_start]
        assert parent[end:] == text[new_end:]
        after = validate_manifest(changed, ())
        assert after.parameter(run.key).value == run.value
        others = [
            entry.key
            for entry in after.parameters
            if entry.key != run.key
            and entry.value != manifest.parameter(entry.key).value
        ]
        assert others == []


def test_t5_same_text_elsewhere_does_not_move():
    body = b""""test.other":
  status: ASSUMED
  value: "mid"
  range: ["low", "mid"]
  sweep: ["low", "mid"]
# mid appears in this comment before the target
"test.target":
  status: ASSUMED
  value: "low"
  range: ["low", "mid"]
  sweep: ["low", "mid"]
  rule: keep mid as a word
"""
    manifest = _manifest(body, ())
    runs, _pinned = sweep_runs(manifest)
    target = next(
        run for run in runs if run.key == "test.target" and run.value == "mid"
    )
    changed = settings_for_run(body, (), target)
    parent = body.decode()
    text = changed.decode()
    start, end = _value_span(parent, "test.target")
    new_start, new_end = _value_span(text, "test.target")
    assert parent[:start] == text[:new_start]
    assert parent[end:] == text[new_end:]
    assert 'value: "mid"' in text.split('"test.target":', 1)[1]
    assert text.split('"test.target":', 1)[0] == parent.split('"test.target":', 1)[0]
    after = validate_manifest(changed, ())
    assert after.parameter("test.other").value == "mid"
    assert after.parameter("test.target").value == "mid"
    assert after.parameter("test.target").sweep == ("low", "mid")


def test_t6_default_run_returns_parent_bytes():
    manifest = _manifest(T1_BODY, SOURCE)
    runs, _pinned = sweep_runs(manifest)
    defaults = [run for run in runs if run.is_default]
    assert len(defaults) == 3
    for run in defaults:
        assert settings_for_run(T1_BODY, SOURCE, run) == T1_BODY


def test_t7_foreign_and_ill_fitting_runs_refused():
    manifest = _manifest(T1_BODY, SOURCE)
    runs, _pinned = sweep_runs(manifest)
    run = next(item for item in runs if item.key == "test.alpha" and item.place == 0)
    other = T1_BODY + b"# other file\n"
    other_manifest = _manifest(other, SOURCE)
    assert other_manifest.sha256 != manifest.sha256
    with pytest.raises(SweepError, match=r"^SWEEP_PARENT$"):
        settings_for_run(other, SOURCE, run)
    with pytest.raises(SweepError, match=r"^SWEEP_KEY$"):
        settings_for_run(T1_BODY, SOURCE, replace(run, key="missing.key"))
    with pytest.raises(SweepError, match=r"^SWEEP_ANCHORED$"):
        settings_for_run(
            T1_BODY,
            SOURCE,
            SweepRun("test.anchor", 0, "public_value", True, manifest.sha256),
        )
    with pytest.raises(SweepError, match=r"^SWEEP_VALUE$"):
        settings_for_run(T1_BODY, SOURCE, replace(run, value="absent"))
    with pytest.raises(SweepError, match=r"^SWEEP_PLACE$"):
        settings_for_run(T1_BODY, SOURCE, replace(run, place=2))
    with pytest.raises(ManifestError, match=r"^MANIFEST_SHAPE$"):
        settings_for_run(b"not: valid: yaml: [", SOURCE, run)


def test_t8_alias_and_block_never_change_another_setting():
    alias_body = b""""test.hold":
  status: ASSUMED
  value: "keep"
  range: ["keep", "held"]
  sweep: ["keep", "held"]
"test.alias":
  status: ASSUMED
  value: &shared "held"
  range: ["keep", "held"]
  sweep: ["keep", *shared]
"""
    block_body = b""""test.hold":
  status: ASSUMED
  value: "keep"
  range: ["keep", "held"]
  sweep: ["keep", "held"]
"test.block":
  status: ASSUMED
  value: |-
    keep
  range: ["keep", "held"]
  sweep: ["keep", "held"]
"""
    for body, key in ((alias_body, "test.alias"), (block_body, "test.block")):
        manifest = validate_manifest(body, ())
        runs, _pinned = sweep_runs(manifest)
        run = next(item for item in runs if item.key == key and not item.is_default)
        with pytest.raises(SweepError, match=r"^SWEEP_REPLACE$"):
            settings_for_run(body, (), run)
        held = validate_manifest(body, ()).parameter("test.hold").value
        assert held == "keep"
    twin = b""""test.hold":
  status: ASSUMED
  value: "low"
  range: ["low", "mid"]
  sweep: ["low", "mid"]
"test.target":
  status: ASSUMED
  value: "low"
  range: ["low", "mid"]
  sweep: ["low", "mid"]
"""
    manifest = validate_manifest(twin, ())
    runs, _pinned = sweep_runs(manifest)
    run = next(
        item for item in runs if item.key == "test.target" and item.value == "mid"
    )
    changed = settings_for_run(twin, (), run)
    after = validate_manifest(changed, ())
    assert after.parameter("test.hold").value == "low"
    assert after.parameter("test.target").value == "mid"


def test_t9_tracked_parts_run_count_and_each_run_file():
    root = repository_root(Path(__file__))
    body = (root / "custodian/worldgen/calibration_manifest.yaml").read_bytes()
    sources = tuple(anchor(name) for name in TRACKED_IDS)
    text = body.decode()
    document = yaml.compose(text, Loader=yaml.SafeLoader)
    assert isinstance(document, yaml.MappingNode)
    expected_runs = 0
    for key, row in document.value:
        part = text[key.start_mark.index : row.end_mark.index].encode()
        loaded = yaml.safe_load(part)
        entry = loaded[key.value]
        if type(entry) is dict and type(entry.get("sweep")) is list:
            expected_runs += len(entry["sweep"])
        try:
            manifest = validate_manifest(part, sources)
        except ManifestError:
            continue
        runs, pinned = sweep_runs(manifest)
        counted = 0
        if type(entry) is dict and type(entry.get("sweep")) is list:
            counted = len(entry["sweep"])
        assert len(runs) == counted
        if type(entry) is dict and "pinned_to" in entry:
            assert pinned == (key.value,)
        else:
            assert pinned == ()
        for run in runs:
            changed = settings_for_run(part, sources, run)
            after = validate_manifest(changed, sources)
            assert after.parameter(run.key).value == run.value
            if run.is_default:
                assert changed == part
    whole = 0
    loaded_whole = yaml.compose(text, Loader=yaml.SafeLoader)
    assert isinstance(loaded_whole, yaml.MappingNode)
    for key, row in loaded_whole.value:
        part = text[key.start_mark.index : row.end_mark.index].encode()
        loaded = yaml.safe_load(part)
        entry = loaded.get(key.value) if type(loaded) is dict else None
        if type(entry) is dict and type(entry.get("sweep")) is list:
            whole += len(entry["sweep"])
    assert expected_runs == whole
    assert expected_runs > 0


def test_t10_refusal_hides_key_and_value():
    body = f'''"{SECRET_KEY}":
  status: ASSUMED
  value: "{SECRET_VALUE}"
  range: ["{SECRET_VALUE}", "other"]
  sweep: ["{SECRET_VALUE}", "{SECRET_VALUE}", "other"]
'''.encode()
    manifest = _manifest(body, ())
    with pytest.raises(SweepError, match=r"^SWEEP_DUPLICATE$") as listed:
        sweep_runs(manifest)
    shown = _refusal_text(listed.value)
    assert SECRET_KEY not in shown
    assert SECRET_VALUE not in shown
    clean = f'''"{SECRET_KEY}":
  status: ASSUMED
  value: "{SECRET_VALUE}"
  range: ["{SECRET_VALUE}", "other"]
  sweep: ["{SECRET_VALUE}", "other"]
'''.encode()
    ready = _manifest(clean, ())
    runs, _pinned = sweep_runs(ready)
    run = next(item for item in runs if not item.is_default)
    with pytest.raises(SweepError, match=r"^SWEEP_PARENT$") as parent:
        settings_for_run(clean + b"#\n", (), run)
    shown = _refusal_text(parent.value)
    assert SECRET_KEY not in shown
    assert SECRET_VALUE not in shown
    with pytest.raises(SweepError, match=r"^SWEEP_VALUE$") as value:
        settings_for_run(clean, (), replace(run, value=SECRET_VALUE + "_no"))
    shown = _refusal_text(value.value)
    assert SECRET_KEY not in shown
    assert SECRET_VALUE not in shown
    assert (SECRET_VALUE + "_no") not in shown


def test_sweep_runs_refuses_non_manifest():
    with pytest.raises(SweepError, match=r"^SWEEP_SHAPE$"):
        sweep_runs(object())  # type: ignore[arg-type]


def test_settings_for_run_refuses_non_run_and_pinned_key():
    manifest = _manifest(T1_BODY, SOURCE)
    runs, _pinned = sweep_runs(manifest)
    run = runs[0]
    with pytest.raises(SweepError, match=r"^SWEEP_SHAPE$"):
        settings_for_run(T1_BODY, SOURCE, object())  # type: ignore[arg-type]
    with pytest.raises(SweepError, match=r"^SWEEP_PINNED$"):
        settings_for_run(
            T1_BODY,
            SOURCE,
            SweepRun("sched.block_lunch_start", 0, "12:00", True, manifest.sha256),
        )
    with pytest.raises(ManifestError, match=r"^MANIFEST_SHAPE$"):
        settings_for_run("not-bytes", SOURCE, run)  # type: ignore[arg-type]


def test_closed_sweep_words():
    for unknown in ("unrecognised/input", "SWEEP", ["SWEEP_SHAPE"]):
        error = SweepError(unknown)
        assert error.args == ("SWEEP_SHAPE",)
    from eii_custodian.worldgen.calibration import sweep as gate

    expected = {
        "SWEEP_SHAPE",
        "SWEEP_DUPLICATE",
        "SWEEP_PARENT",
        "SWEEP_KEY",
        "SWEEP_ANCHORED",
        "SWEEP_PINNED",
        "SWEEP_VALUE",
        "SWEEP_PLACE",
        "SWEEP_REPLACE",
        "SWEEP_PROOF",
    }
    assert gate.REFUSALS == expected
    for word in expected:
        assert SweepError(word).args == (word,)


def test_decimal_duplicate_uses_numeric_equality():
    body = b""""test.rate":
  status: ASSUMED
  value: 0.5
  range: [0.5, 1]
  sweep: [0.5, 0.50, 1]
"""
    with pytest.raises(SweepError, match=r"^SWEEP_DUPLICATE$"):
        sweep_runs(_manifest(body, ()))
