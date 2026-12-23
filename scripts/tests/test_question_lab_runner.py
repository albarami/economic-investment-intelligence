"""Run-level plants in a disposable git repository, with offline stand-ins."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

# Match the offline eval tests under the runner's safe-path Python.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from evals.question_lab import runner
from evals.question_lab.locks import BUDGET, digest, git_text, locked_budget
from evals.question_lab.packet import write_json
from evals.question_lab.timing import timing_report
from test_question_lab_timing import fixture

ROOT = Path(__file__).resolve().parents[2]


def git(root: Path, *args: str) -> str:
    result = subprocess.run(
        [
            "git",
            "-c",
            "user.name=INVENTED-maker",
            "-c",
            "user.email=INVENTED@invalid",
            *args,
        ],
        cwd=root,
        capture_output=True,
        check=True,
    )
    return result.stdout.decode().strip()


@pytest.fixture
def repository(tmp_path: Path) -> Path:
    root = tmp_path / "repository"
    lab = root / "evals/question_lab"
    lab.mkdir(parents=True)
    # Only tracked lab sources and the explicitly hashed supporting inputs.
    for source in sorted((ROOT / "evals/question_lab").iterdir()):
        if source.suffix in {".json", ".py"}:
            shutil.copyfile(source, lab / source.name)
    (lab / "ledger.jsonl").write_text(
        json.dumps(
            {
                "run": "INVENTED-prior",
                "status": "incomplete",
                "exit": 1,
                "previous_sha256": digest(b""),
            }
        )
        + "\n"
    )
    for name in (
        "scripts/tests/public_release_fixture.py",
        "product/tests/public_opening_server.py",
        "product/tests/public_http_support.py",
        "web/src/brief/catalogue.generated.json",
        "web/src/brief/catalogue.ts",
        "eii",
        "scripts/commands/table.py",
        "scripts/commands/main.py",
        "scripts/commands/question_lab.py",
        "web/playwright.question-lab.config.ts",
        "web/tests/question_lab/answers.spec.ts",
        "web/tests/question_lab/baselines.mjs",
        "web/tests/question_lab/parity.ts",
        "web/tests/question_lab/matrix.ts",
        "web/tests/question_lab/clock.ts",
    ):
        destination = root / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / name, destination)
    (root / ".gitignore").write_text(".overnight/\nevals/question_lab/runs/\n")
    git(root, "init", "--quiet")
    git(root, "add", ".")
    git(root, "commit", "--quiet", "-m", "test: invented fixture")
    return root


@pytest.fixture
def standins(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    state: dict[str, Any] = {"plant": "control", "builder_calls": 0, "closed": 0}
    monkeypatch.setattr(sys, "path", list(sys.path))

    def close() -> None:
        state["closed"] += 1

    def build_fixture_app(work: Path, dist: Path) -> tuple[Any, Any, Any]:
        state["builder_calls"] += 1
        root = dist.parents[1]
        if state["plant"] == "budget":
            path = root / BUDGET
            path.write_bytes(path.read_bytes() + b"\n")
        elif state["plant"] == "input":
            path = root / "product/tests/public_http_support.py"
            path.write_bytes(path.read_bytes() + b"\n")
        elif state["plant"] == "provider":
            (work / "egress-attempts.txt").write_text("INVENTED-attempt")
        return (
            object(),
            SimpleNamespace(release_id="INVENTED-release", close=close),
            SimpleNamespace(close=close),
        )

    def execute_case(
        client: Any, release: str, case: Any, language: str
    ) -> dict[str, Any]:
        return {
            "question_id": case.identity,
            "language": language,
            "family": case.family,
            "scope": "standin_not_application_evidence",
            "status": "OK",
            "problems": ["accuracy:INVENTED"] if state["plant"] == "typed" else [],
            "judgements": {"accuracy": "passed:typed_api_only"},
        }

    def import_module(name: str) -> Any:
        if name == "product.tests.public_opening_server":
            return SimpleNamespace(build_fixture_app=build_fixture_app)
        assert name == "product.tests.public_http_support"
        return SimpleNamespace(Client=lambda app: object())

    monkeypatch.setattr(runner, "import_module", import_module)
    monkeypatch.setattr(runner, "execute_case", execute_case)
    monkeypatch.setattr(
        runner, "capture_answers", lambda *args: ([], ["browser:standin"])
    )
    monkeypatch.setattr(
        runner,
        "plant_results",
        lambda: [
            {
                "control_problems": ["INVENTED-dirty"]
                if state["plant"] == "plant"
                else [],
                "intended_diagnostic": "INVENTED-guard",
                "plant_problems": ["INVENTED-guard"],
            }
        ],
    )
    return state


def qualification(root: Path) -> tuple[Path, dict[str, Any]]:
    folders = list((root / "evals/question_lab/runs").iterdir())
    assert len(folders) == 1
    return folders[0], json.loads((folders[0] / "qualification.json").read_text())


def test_runner_control_binds_inputs_and_keeps_qualification_incomplete(
    repository: Path, standins: dict[str, Any]
) -> None:
    prior = (repository / "evals/question_lab/ledger.jsonl").read_bytes()
    assert runner.run_lab(repository, {}, 100, 17) == 1
    folder, report = qualification(repository)
    assert report["executions"] == 200
    assert report["typed_api_failures"] == 0
    assert "oracle:typed_case_failed" not in report["problems"]
    assert "plants:intended_guard_failed" not in report["problems"]
    assert standins["builder_calls"] == 1 and standins["closed"] == 2
    manifest = json.loads((folder / "manifest.json").read_text())
    name = "product/tests/public_http_support.py"
    assert name in manifest["input_sha256"], "missing input hash"
    assert manifest["input_sha256"][name] == digest((repository / name).read_bytes())
    assert manifest["commit"] == git(repository, "rev-parse", "HEAD")
    ledger = (repository / "evals/question_lab/ledger.jsonl").read_bytes()
    assert ledger.startswith(prior)
    assert len(ledger.splitlines()) == 2


@pytest.mark.parametrize(
    "plant,diagnostic",
    [
        ("budget", "budget:changed_during_run"),
        ("input", "inputs:changed_during_run"),
        ("provider", "provider_attempt"),
        ("typed", "oracle:typed_case_failed"),
        ("plant", "plants:intended_guard_failed"),
    ],
)
def test_runner_aggregates_planted_failures(
    repository: Path, standins: dict[str, Any], plant: str, diagnostic: str
) -> None:
    standins["plant"] = plant
    assert runner.run_lab(repository, {}, 100, 17) == 1
    assert diagnostic in qualification(repository)[1]["problems"]


def test_runner_refuses_edited_committed_ledger_before_output(
    repository: Path, standins: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    ledger = repository / "evals/question_lab/ledger.jsonl"
    ledger.write_bytes(
        ledger.read_bytes().replace(b"INVENTED-prior", b"INVENTED-edited")
    )
    assert runner.run_lab(repository, {}, 100, 17) == 1
    assert "ledger_changed" in capsys.readouterr().err
    assert not (repository / "evals/question_lab/runs").exists()
    assert standins["builder_calls"] == 0


def test_runner_refuses_linked_output_before_writing(
    repository: Path, standins: dict[str, Any], capsys: pytest.CaptureFixture[str]
) -> None:
    target = repository / "INVENTED-output"
    target.mkdir()
    (repository / "evals/question_lab/runs").symlink_to(
        target, target_is_directory=True
    )
    assert runner.run_lab(repository, {}, 100, 17) == 1
    assert "output_path" in capsys.readouterr().err
    assert list(target.iterdir()) == []
    assert standins["builder_calls"] == 0


def test_locked_budget_walks_committed_history(repository: Path) -> None:
    path = repository / BUDGET
    budget = json.loads(path.read_bytes())
    budget["limits_ms"]["map"]["p95"] = 400
    path.write_text(json.dumps(budget))
    git(repository, "add", BUDGET)
    git(repository, "commit", "--quiet", "-m", "test: stricter invented budget")
    assert "budget:loosened_after_run" not in locked_budget(repository)[1]
    budget["limits_ms"]["map"]["p95"] = 450
    path.write_text(json.dumps(budget))
    git(repository, "add", BUDGET)
    git(repository, "commit", "--quiet", "-m", "test: plant invented loosening")
    assert "budget:loosened_after_run" in locked_budget(repository)[1]


@pytest.mark.parametrize("limit", [None, 10, "INVENTED-invalid", []])
def test_malformed_budget_refuses_without_orphan_folder(
    repository: Path,
    standins: dict[str, Any],
    capsys: pytest.CaptureFixture[str],
    limit: Any,
) -> None:
    path = repository / BUDGET
    budget = json.loads(path.read_bytes())
    budget["limits_ms"]["map"] = limit
    path.write_text(json.dumps(budget))
    prior = (repository / "evals/question_lab/ledger.jsonl").read_bytes()
    assert runner.run_lab(repository, {}, 100, 17) == 1
    assert "budget:raised_or_invalid_limit" in capsys.readouterr().err
    assert not (repository / "evals/question_lab/runs").exists()
    assert (repository / "evals/question_lab/ledger.jsonl").read_bytes() == prior
    assert standins["builder_calls"] == 0


def test_git_unavailable_refuses_before_output(
    repository: Path,
    standins: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(runner, "git_text", lambda *args: None)
    assert runner.run_lab(repository, {}, 100, 17) == 1
    assert "git_unavailable" in capsys.readouterr().err
    assert not (repository / "evals/question_lab/runs").exists()
    assert standins["builder_calls"] == 0


def test_unknown_working_tree_status_never_silently_passes(
    repository: Path,
    standins: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    real_git = git_text
    monkeypatch.setattr(
        runner,
        "git_text",
        lambda root, *args: None if args[0] == "status" else real_git(root, *args),
    )
    assert runner.run_lab(repository, {}, 100, 17) == 1
    assert "head:working_tree_unknown" in qualification(repository)[1]["problems"]


def test_missing_git_executable_is_unavailable(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def unavailable(*args: Any, **kwargs: Any) -> Any:
        raise FileNotFoundError("INVENTED-missing-git")

    monkeypatch.setattr(subprocess, "run", unavailable)
    assert git_text(tmp_path, "rev-parse", "HEAD") is None


def run_native_fixture(
    repository: Path,
    monkeypatch: pytest.MonkeyPatch,
    evidence: dict[str, Any],
    raw: bytes,
    prepare: Callable[[Path], None] | None = None,
) -> tuple[int, Path, dict[str, Any], dict[str, Any], dict[str, Any]]:
    (repository / BUDGET).write_bytes(raw)
    git(repository, "add", BUDGET)
    git(repository, "commit", "--quiet", "-m", "test: lock invented budget")
    assert locked_budget(repository) == (raw, [])
    assert git(repository, "status", "--porcelain", "--untracked-files=all") == ""
    assert evidence["budget_sha256"] == digest(raw)
    captured: dict[str, Any] = {"calls": 0, "manifest": False, "completed": False}

    def capture(
        root: Path,
        folder: Path,
        environ: Mapping[str, str],
        waiting: list[str],
    ) -> tuple[list[Any], list[str]]:
        captured["calls"] += 1
        captured["manifest"] = (folder / "manifest.json").is_file()
        captured["waiting"] = list(waiting)
        write_json(folder / "native-evidence.json", evidence)
        print("capture-double: native-evidence.json written", flush=True)
        if prepare is not None:
            prepare(folder / "native-evidence.json")
        captured["completed"] = True
        return [], ["browser:standin"]

    monkeypatch.setattr(runner, "capture_answers", capture)
    result = runner.run_lab(repository, {}, 100, 17)
    folder, qual = qualification(repository)
    timings = json.loads((folder / "timings.json").read_text())
    return result, folder, qual, timings, captured


def assert_native_packet(
    repository: Path,
    folder: Path,
    qual: dict[str, Any],
    evidence: dict[str, Any],
    raw: bytes,
    result: int,
) -> None:
    evidence_path = folder / "native-evidence.json"
    timings = json.loads((folder / "timings.json").read_text())
    expected_report, expected_problems = timing_report(evidence, raw)
    assert json.loads(evidence_path.read_text()) == evidence
    assert timings["scope"] == "native_measurements"
    assert timings["report"] == expected_report
    assert timings["problems"] == expected_problems
    assert timings["evidence_sha256"] == digest(evidence_path.read_bytes())
    assert set(expected_problems) <= set(qual["problems"])
    assert result == 1
    assert qual["status"] == "incomplete" and qual["exit"] == 1
    assert {
        "seal:separate_identity_not_provisioned",
        "pixel:approved_CI_baselines_required",
        "prerequisite:dated_opening_chip",
        "prerequisite:firms_chain",
        "native:stage_and_phone",
        "review:independent_maker",
        "review:native_arabic",
        "review:owner_gallery",
        "browser:full_question_matrix_waiting",
    } <= set(qual["problems"])
    commit = git(repository, "rev-parse", "HEAD")
    manifest = json.loads((folder / "manifest.json").read_text())
    assert manifest["commit"] == commit
    assert manifest["budget_sha256"] == digest(raw)
    ledger_path = repository / "evals/question_lab/ledger.jsonl"
    ledger = ledger_path.read_bytes()
    committed = git_text(repository, "show", "HEAD:evals/question_lab/ledger.jsonl")
    assert committed is not None
    assert ledger.startswith((committed + "\n").encode())
    lines = ledger.splitlines(keepends=True)
    assert len(lines) == 2
    entry = json.loads(lines[-1])
    assert entry["commit"] == commit
    assert entry["budget_sha256"] == digest(raw)
    assert entry["previous_sha256"] == digest(lines[0])
    assert entry["status"] == "incomplete" and entry["exit"] == 1
    for name in ("native-evidence.json", "timings.json"):
        assert entry["artifacts"][name] == digest((folder / name).read_bytes())


def test_runner_publishes_only_graded_native_timing(
    repository: Path, standins: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence, raw = fixture()
    result, folder, qual, timings, captured = run_native_fixture(
        repository, monkeypatch, evidence, raw
    )
    assert timings["status"] == "graded"
    assert captured["calls"] == 1
    assert captured["manifest"] is True and captured["completed"] is True
    assert_native_packet(repository, folder, qual, evidence, raw, result)
    assert timings["problems"] == []
    assert timings["report"]["measured_requests"] == 400
    assert timings["report"]["warmups"] == 40
    assert len(timings["report"]["groups"]) == 4
    for group in timings["report"]["groups"]:
        assert group["metrics"]["map"] == {
            "count": 100,
            "p50": 10.0,
            "p95": 10.0,
            "worst": 10.0,
        }


@pytest.mark.parametrize(
    "fault,diagnostic",
    [
        ("software_renderer", "timing:non_native"),
        ("missing_chip", "timing:missing_chip"),
    ],
    ids=["software_renderer", "missing_chip"],
)
def test_runner_persists_native_timing_refusal(
    repository: Path,
    standins: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
    diagnostic: str,
) -> None:
    evidence, raw = fixture()
    if fault == "software_renderer":
        evidence["traces"][30]["software_renderer"] = True
    else:
        del evidence["traces"][30]["metrics_ms"]["chip"]
    result, folder, qual, timings, captured = run_native_fixture(
        repository, monkeypatch, evidence, raw
    )
    assert diagnostic in timings.get("problems", []) and diagnostic in qual["problems"]
    assert captured["completed"] is True
    assert_native_packet(repository, folder, qual, evidence, raw, result)


@pytest.mark.parametrize("kind", ["link", "broken", "directory", "fifo"])
def test_native_evidence_requires_regular_file(
    repository: Path,
    standins: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    kind: str,
) -> None:
    def prepare(path: Path) -> None:
        target = path.rename(repository / "INVENTED-other-run")
        if kind == "directory":
            path.mkdir()
        elif kind == "fifo":
            os.mkfifo(path)
        else:
            path.symlink_to(target if kind == "link" else repository / "absent")

    result, _, qual, timings, _ = run_native_fixture(
        repository, monkeypatch, *fixture(), prepare
    )
    problem = (
        "timing:evidence_linked"
        if kind in {"link", "broken"}
        else "timing:evidence_form"
    )
    assert timings == {
        "scope": "native_measurements",
        "status": "refused",
        "report": None,
        "problems": [problem],
    }
    assert problem in qual["problems"]
    assert result == qual["exit"] == 1
    ledger = (repository / "evals/question_lab/ledger.jsonl").read_bytes()
    assert (
        "native-evidence.json" not in json.loads(ledger.splitlines()[-1])["artifacts"]
    )


def test_ledger_omits_other_links(
    repository: Path, standins: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def prepare(path: Path) -> None:
        (path.parent / "INVENTED-link").symlink_to(repository / BUDGET)

    result, _, _, timings, _ = run_native_fixture(
        repository, monkeypatch, *fixture(), prepare
    )
    ledger = (repository / "evals/question_lab/ledger.jsonl").read_bytes()
    artifacts = json.loads(ledger.splitlines()[-1])["artifacts"]
    assert "INVENTED-link" not in artifacts
    assert artifacts["native-evidence.json"] == timings["evidence_sha256"]
    assert result == 1


@pytest.mark.parametrize(
    "fault",
    [
        "json",
        "utf8",
        "list",
        "number",
        "traces",
        "trace",
        "request_id",
        "device",
        "language",
        "temperature",
        "layout_shift",
        "surrogate",
        "constant",
        "depth",
        "digits",
    ],
)
def test_malformed_evidence_finishes_with_refusal(
    repository: Path,
    standins: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    fault: str,
) -> None:
    evidence, raw = fixture()

    def prepare(path: Path) -> None:
        malformed = {
            "json": b"{",
            "utf8": b'"\xff"',
            "list": b"[]",
            "number": b"7",
            "constant": b'{"traces":[],"data":NaN}',
            "depth": b"[" * 5000 + b"]" * 5000,
            "digits": b"1" * 5000,
        }
        if fault in malformed:
            path.write_bytes(malformed[fault])
            return
        if fault == "traces":
            evidence["traces"] = {}
        elif fault == "trace":
            evidence["traces"][30] = 7
        elif fault == "surrogate":
            evidence["traces"][30]["device"] = "\ud800"
            path.write_bytes(json.dumps(evidence).encode())
            return
        else:
            evidence["traces"][30][fault] = 10**400 if fault == "layout_shift" else []
        write_json(path, evidence)

    result, folder, qual, timings, _ = run_native_fixture(
        repository, monkeypatch, evidence, raw, prepare
    )
    assert timings == {
        "scope": "native_measurements",
        "status": "refused",
        "report": None,
        "problems": ["timing:evidence_form"],
        "evidence_sha256": digest((folder / "native-evidence.json").read_bytes()),
    }
    assert "timing:evidence_form" in qual["problems"]
    assert result == qual["exit"] == 1
    ledger = (repository / "evals/question_lab/ledger.jsonl").read_bytes()
    assert (
        "native-evidence.json" not in json.loads(ledger.splitlines()[-1])["artifacts"]
    )


def test_missing_traces_keeps_count_problems(
    repository: Path, standins: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    evidence, raw = fixture()
    del evidence["traces"]
    result, folder, qual, timings, _ = run_native_fixture(
        repository, monkeypatch, evidence, raw
    )
    assert timings["status"] == "graded"
    assert timings["problems"] == [
        "timing:evidence_sample_count",
        "timing:invalid_samples",
        "timing:warmup_count",
    ]
    assert_native_packet(repository, folder, qual, evidence, raw, result)


def test_grader_error_is_not_an_evidence_fault(
    repository: Path, standins: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    def broken_grader(*args: Any) -> None:
        raise ValueError("INVENTED-program-error")

    monkeypatch.setattr(runner, "timing_report", broken_grader)
    with pytest.raises(ValueError, match=r"^INVENTED-program-error$"):
        run_native_fixture(repository, monkeypatch, *fixture())


@pytest.mark.parametrize("replacement", ["link", "missing"])
def test_artifact_changes_between_check_and_open(
    repository: Path,
    standins: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
    replacement: str,
) -> None:
    name = "INVENTED-extra"
    is_file = Path.is_file

    def prepare(path: Path) -> None:
        path.with_name(name).write_bytes(b"INVENTED")

    def change_after_check(path: Path, **kwargs: Any) -> bool:
        regular = is_file(path, **kwargs)
        if path.name == name and regular:
            path.unlink()
            if replacement == "link":
                path.symlink_to(repository / BUDGET)
        return regular

    monkeypatch.setattr(Path, "is_file", change_after_check)
    if replacement == "missing":
        with pytest.raises(FileNotFoundError, match=name):
            run_native_fixture(repository, monkeypatch, *fixture(), prepare)
    else:
        result, folder, _, _, _ = run_native_fixture(
            repository, monkeypatch, *fixture(), prepare
        )
        assert result == 1 and (folder / name).is_symlink()
        ledger = (repository / "evals/question_lab/ledger.jsonl").read_bytes()
        assert name not in json.loads(ledger.splitlines()[-1])["artifacts"]
