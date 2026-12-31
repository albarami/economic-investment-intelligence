"""Name every tracked test case excluded by ordinary file-name discovery."""

import ast
import fnmatch
import json
import subprocess
from pathlib import Path

import pytest
from custodian.tests import places_read_timing as timing
from custodian.tests.repository_root import repository_root

ROOT = repository_root(Path(__file__))
HAND_RUN_CASES = {
    "custodian/tests/places_read_timing.py": (
        "Hand-run untraced timing; load-dependent times set no gate bound",
        "custodian/tests/places_read_timing.py",
    ),
    "scripts/tests/live_preflight_server.py": (
        "Live PostgreSQL and Docker probes need the lead's service; no command",
        None,
    ),
    "scripts/tests/mutation_pilot_runner.py": (
        "Hand-run pinned mutation-tool fixtures need the mutation group",
        "AGENTS.md",
    ),
    "scripts/tests/mutation_runner.py": (
        "Hand-run pinned mutation-tool fixtures need the mutation group",
        "AGENTS.md",
    ),
    "scripts/tests/mutation_web_runner.py": (
        "Hand-run Stryker fixtures; historical combined command in the task log",
        "PROGRESS.md",
    ),
}
COMMAND = (
    "SYN_TIMING_OUTPUT=FILE uv run --locked python -m pytest "
    "custodian/tests/places_read_timing.py -q -p no:cacheprovider"
)


def tracked_files():
    return subprocess.run(
        ["git", "ls-files", "-z"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.split("\0")[:-1]


def test_hand_run_case_list():
    found = set()
    for name in tracked_files():
        path = Path(name)
        if "tests" not in path.parts or path.suffix != ".py":
            continue
        patterns = ("test_*.py", "*_test.py")
        if any(fnmatch.fnmatchcase(path.name, pattern) for pattern in patterns):
            continue
        tree = ast.parse((ROOT / path).read_text(), filename=name)
        if any(
            (
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name.startswith("test_")
            )
            or (isinstance(node, ast.ClassDef) and node.name.startswith("Test"))
            for node in ast.walk(tree)
        ):
            found.add(name)
    expected = set(HAND_RUN_CASES)
    assert found == expected, (
        f"Unnamed hand-run cases: {sorted(found - expected)}; "
        f"listed cases missing or collected: {sorted(expected - found)}"
    )


@pytest.mark.parametrize("cause", ["missing", "empty", "missing_folder"])
def test_timing_output_refused_before_measurement(tmp_path, monkeypatch, cause):
    monkeypatch.setenv("SYN_TIMING_OUTPUT", str(tmp_path / "syn-output.json"))
    if cause == "missing":
        monkeypatch.delenv("SYN_TIMING_OUTPUT")
    elif cause == "empty":
        monkeypatch.setenv("SYN_TIMING_OUTPUT", "")
    else:
        monkeypatch.setenv(
            "SYN_TIMING_OUTPUT", str(tmp_path / "syn-absent" / "syn-output.json")
        )

    def no_measurement(*args, **kwargs):
        pytest.fail("measurement started before SYN_TIMING_OUTPUT refusal")

    with monkeypatch.context() as patch:
        patch.setattr(timing.subprocess, "run", no_measurement)
        with pytest.raises(pytest.fail.Exception) as error:
            timing.test_untraced_timing(tmp_path, "place")
    assert str(error.value) == (
        "Set SYN_TIMING_OUTPUT to a file in an existing folder; run " + COMMAND
    )


@pytest.mark.parametrize("case", HAND_RUN_CASES)
def test_hand_run_command_reference(case):
    reason, command_file = HAND_RUN_CASES[case]
    assert reason, case
    assert (ROOT / case).is_file(), f"Listed case missing: {case}"
    if command_file is None:
        assert "no command" in reason, case
        return
    assert command_file in tracked_files(), f"Command file not tracked: {command_file}"
    reference = ROOT / command_file
    assert reference.is_file(), f"Command file missing: {command_file}"
    text = reference.read_text()
    if case == "custodian/tests/places_read_timing.py":
        assert COMMAND in (ast.get_docstring(ast.parse(text)) or ""), (
            f"First lines of {case} lack the hand-run command"
        )
    module = case.removesuffix(".py").replace("/", ".")
    assert Path(case).name in text or module in text, (
        f"Command reference {command_file} does not name {case}"
    )


@pytest.mark.parametrize("kind", ["place", "building"])
def test_timing_one_sample(tmp_path, monkeypatch, kind):
    output = tmp_path / "syn-timing.json"
    monkeypatch.setenv("SYN_TIMING_OUTPUT", str(output))
    timing.measure_timing(tmp_path, kind, sample_count=1)
    results = json.loads(output.with_name(f"syn-timing-{kind}.json").read_text())
    assert set(results) == {"base", "new"}
    for result in results.values():
        assert set(result) == {"samples", "median", "minimum", "maximum", "spread"}
        assert len(result["samples"]) == 1
    assert results["base"]["samples"][0]["hash"] == results["new"]["samples"][0]["hash"]
