"""Planted causes for the verify-runtime child recorder.

Each cause calls the real ``verify_runtime`` on an invented folder. The
refusal stays ``offline_install_verification_failed``. The record, written
before that translation, holds the cause.
"""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from operations.common import Refusal
from operations.install import verify_runtime

OSERROR_ERRNO = 99
TIMEOUT_STDERR = "invented-timeout-stderr\nsecond-line"
TIMEOUT_STDOUT = "invented-timeout-stdout"
EXIT_STDERR = "invented-exit-stderr\nsecond-line"
EXIT_STDOUT = "invented-exit-stdout"
EXIT_CODE = 3
OK_STDERR = "invented-ok-stderr"
OK_STDOUT = "invented-ok-stdout"
VERIFY_FLAG = "--verify-runtime"
CHILD_KEYS = {
    "reason",
    "exit_code",
    "exception_class",
    "errno",
    "elapsed_s",
    "stdout",
    "stderr",
}


def _load_recorder() -> Any:
    path = Path(__file__).resolve().parent / "verify_child_record.py"
    spec = importlib.util.spec_from_file_location("verify_child_record", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("verify_child_record_unreadable")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


verify_child_record = _load_recorder()


def _children(record: Path) -> list[object]:
    if not record.is_file():
        return []
    body = json.loads(record.read_text(encoding="utf-8"))
    children = body.get("children") if isinstance(body, dict) else None
    if not isinstance(children, list):
        return []
    return children


def _only(record: Path) -> dict[str, Any]:
    children = _children(record)
    if len(children) != 1 or not isinstance(children[0], dict):
        return {}
    return children[0]


def _prepare(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, fake: Any
) -> tuple[Path, Path]:
    monkeypatch.setattr(subprocess, "run", fake)
    record = tmp_path / verify_child_record.RECORD_FILENAME
    verify_child_record.install(record)
    folder = tmp_path / "invented-runtime-folder"
    folder.mkdir()
    return record, folder


def _assert_closed_child(child: dict[str, Any]) -> None:
    assert set(child) == CHILD_KEYS
    elapsed = child["elapsed_s"]
    assert isinstance(elapsed, (int, float))
    assert elapsed >= 0


def _assert_no_command_or_environment(record: Path, seen: dict[str, Any]) -> None:
    text = record.read_text(encoding="utf-8")
    assert sys.executable not in text
    assert "serve.py" not in text
    assert VERIFY_FLAG not in text
    env = seen.get("env")
    home = env.get("HOME") if isinstance(env, dict) else None
    if isinstance(home, str) and home:
        assert home not in text


def test_oserror_is_recorded_before_the_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Any] = {}

    def fake(args: object, *rest: object, **kwargs: object) -> object:
        del rest
        seen["args"] = args
        seen["env"] = kwargs.get("env")
        raise OSError(OSERROR_ERRNO, "invented-oserror")

    record, folder = _prepare(monkeypatch, tmp_path, fake)
    with pytest.raises(Refusal) as caught:
        verify_runtime(folder)
    assert caught.value.reason == "offline_install_verification_failed"
    assert any(item == VERIFY_FLAG for item in seen["args"])
    child = _only(record)
    assert child.get("reason") == "verify_child_oserror"
    assert child.get("exception_class") == "OSError"
    assert child.get("errno") == OSERROR_ERRNO
    assert child.get("exit_code") is None
    assert child.get("stdout") == ""
    assert child.get("stderr") == ""
    _assert_closed_child(child)
    _assert_no_command_or_environment(record, seen)


def test_timeout_is_recorded_before_the_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Any] = {}

    def fake(args: object, *rest: object, **kwargs: object) -> object:
        del rest
        seen["args"] = args
        seen["env"] = kwargs.get("env")
        raise subprocess.TimeoutExpired(
            args,
            5,
            output=TIMEOUT_STDOUT.encode(),
            stderr=TIMEOUT_STDERR.encode(),
        )

    record, folder = _prepare(monkeypatch, tmp_path, fake)
    with pytest.raises(Refusal) as caught:
        verify_runtime(folder)
    assert caught.value.reason == "offline_install_verification_failed"
    assert any(item == VERIFY_FLAG for item in seen["args"])
    child = _only(record)
    assert child.get("reason") == "verify_child_timeout"
    assert child.get("exception_class") == "TimeoutExpired"
    assert child.get("exit_code") is None
    assert child.get("errno") is None
    assert child.get("stderr") == TIMEOUT_STDERR
    assert child.get("stdout") == TIMEOUT_STDOUT
    _assert_closed_child(child)
    _assert_no_command_or_environment(record, seen)


def test_nonzero_exit_is_recorded_before_the_refusal(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Any] = {}

    def fake(
        args: object, *rest: object, **kwargs: object
    ) -> subprocess.CompletedProcess[bytes]:
        del rest
        seen["args"] = args
        seen["env"] = kwargs.get("env")
        return subprocess.CompletedProcess(
            args,
            EXIT_CODE,
            stdout=EXIT_STDOUT.encode(),
            stderr=EXIT_STDERR.encode(),
        )

    record, folder = _prepare(monkeypatch, tmp_path, fake)
    with pytest.raises(Refusal) as caught:
        verify_runtime(folder)
    assert caught.value.reason == "offline_install_verification_failed"
    assert any(item == VERIFY_FLAG for item in seen["args"])
    child = _only(record)
    assert child.get("reason") == "verify_child_exit_nonzero"
    assert child.get("exit_code") == EXIT_CODE
    assert child.get("exception_class") is None
    assert child.get("errno") is None
    assert child.get("stderr") == EXIT_STDERR
    assert child.get("stdout") == EXIT_STDOUT
    _assert_closed_child(child)
    _assert_no_command_or_environment(record, seen)


def test_exit_zero_records_verify_child_ok(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, Any] = {}

    def fake(
        args: object, *rest: object, **kwargs: object
    ) -> subprocess.CompletedProcess[bytes]:
        del rest
        seen["args"] = args
        seen["env"] = kwargs.get("env")
        return subprocess.CompletedProcess(
            args,
            0,
            stdout=OK_STDOUT.encode(),
            stderr=OK_STDERR.encode(),
        )

    record, folder = _prepare(monkeypatch, tmp_path, fake)
    verify_runtime(folder)
    assert any(item == VERIFY_FLAG for item in seen["args"])
    child = _only(record)
    assert child.get("reason") == "verify_child_ok"
    assert child.get("exit_code") == 0
    assert child.get("exception_class") is None
    assert child.get("errno") is None
    assert child.get("stderr") == OK_STDERR
    assert child.get("stdout") == OK_STDOUT
    _assert_closed_child(child)
    _assert_no_command_or_environment(record, seen)


def test_run_without_the_flag_is_not_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[object] = []

    def fake(
        args: object, *rest: object, **kwargs: object
    ) -> subprocess.CompletedProcess[bytes]:
        del rest, kwargs
        seen.append(args)
        return subprocess.CompletedProcess(args, 0, stdout=b"", stderr=b"")

    record, _folder = _prepare(monkeypatch, tmp_path, fake)
    subprocess.run(["invented-tool", "plain-argument"])
    assert seen == [["invented-tool", "plain-argument"]]
    assert _children(record) == []


def test_near_miss_flag_is_not_recorded(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake(
        args: object, *rest: object, **kwargs: object
    ) -> subprocess.CompletedProcess[bytes]:
        del rest, kwargs
        return subprocess.CompletedProcess(args, 0, stdout=b"", stderr=b"")

    record, _folder = _prepare(monkeypatch, tmp_path, fake)
    subprocess.run(["invented-tool", "--verify-runtime-extra"])
    assert _children(record) == []


def test_first_child_is_on_disk_before_the_next_call(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls = {"n": 0}

    def fake(
        args: object, *rest: object, **kwargs: object
    ) -> subprocess.CompletedProcess[bytes]:
        del rest, kwargs
        calls["n"] += 1
        if calls["n"] == 1:
            return subprocess.CompletedProcess(args, 0, stdout=b"one", stderr=b"")
        raise subprocess.TimeoutExpired(args, 5, stderr=b"two")

    record, folder = _prepare(monkeypatch, tmp_path, fake)
    verify_runtime(folder)
    assert [
        child.get("reason") for child in _children(record) if isinstance(child, dict)
    ] == ["verify_child_ok"]
    with pytest.raises(Refusal) as caught:
        verify_runtime(folder)
    assert caught.value.reason == "offline_install_verification_failed"
    assert [
        child.get("reason") for child in _children(record) if isinstance(child, dict)
    ] == [
        "verify_child_ok",
        "verify_child_timeout",
    ]


def test_summary_is_not_seen_when_the_file_is_missing(tmp_path: Path) -> None:
    missing = tmp_path / "missing-record.json"
    assert verify_child_record.summary_reason(missing) == "verify_child_not_seen"


def test_summary_is_not_seen_when_no_child_was_recorded(tmp_path: Path) -> None:
    record = tmp_path / verify_child_record.RECORD_FILENAME
    record.write_text('{"children": []}\n', encoding="utf-8")
    assert verify_child_record.summary_reason(record) == "verify_child_not_seen"


def test_summary_is_all_ok_when_every_child_succeeded(tmp_path: Path) -> None:
    record = tmp_path / verify_child_record.RECORD_FILENAME
    record.write_text(
        json.dumps(
            {
                "children": [
                    {"reason": "verify_child_ok"},
                    {"reason": "verify_child_ok"},
                ]
            }
        ),
        encoding="utf-8",
    )
    assert verify_child_record.summary_reason(record) == "verify_child_all_ok"


def test_summary_names_the_first_non_ok_child(tmp_path: Path) -> None:
    record = tmp_path / verify_child_record.RECORD_FILENAME
    record.write_text(
        json.dumps(
            {
                "children": [
                    {"reason": "verify_child_ok"},
                    {"reason": "verify_child_timeout"},
                    {"reason": "verify_child_oserror"},
                ]
            }
        ),
        encoding="utf-8",
    )
    assert verify_child_record.summary_reason(record) == "verify_child_timeout"


def test_whole_text_is_the_record_file(tmp_path: Path) -> None:
    record = tmp_path / verify_child_record.RECORD_FILENAME
    text = '{"children": []}\n'
    record.write_text(text, encoding="utf-8")
    assert verify_child_record.whole_text(record) == text


def test_emit_failure_prints_the_record_and_names_the_reason(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    record = tmp_path / verify_child_record.RECORD_FILENAME
    text = '{"children": []}\n'
    record.write_text(text, encoding="utf-8")
    message = verify_child_record.emit_failure(record)
    captured = capsys.readouterr()
    assert captured.out == text
    beside = record.with_name(record.name + ".beside")
    assert beside.read_text(encoding="utf-8") == text
    assert message == f"{record} verify_child_not_seen"
