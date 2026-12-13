"""A just-launched child is bound only once the kernel publishes its command line.

Popen returns when exec closes the close-on-exec error pipe; the kernel sets the
new command line a little later, so /proc/PID/cmdline can still read empty.
These cases use an invented proc folder; no real process is touched.
"""

import hashlib
import os
import threading
import time

import pytest

from operations.common import Refusal
from operations.process import published_identity

PID = 4242
ARGV = ("/invented/python", "-I", "-B", "-S", "scripts/operations/serve.py")
EXPECTED = hashlib.sha256(b"".join(a.encode() + b"\0" for a in ARGV)).hexdigest()


def proc(tmp_path, cmdline: bytes):
    folder = tmp_path / str(PID)
    folder.mkdir()
    fields = ["S"] + [str(n) for n in range(1, 19)] + ["987654"] + ["0"] * 30
    (folder / "stat").write_text(f"{PID} (py thon) " + " ".join(fields) + "\n")
    (folder / "cmdline").write_bytes(cmdline)
    return tmp_path


def test_waits_for_the_kernel_to_publish_the_command_line(tmp_path):
    root = proc(tmp_path, b"")

    def publish():
        time.sleep(0.05)
        (root / str(PID) / "cmdline").write_bytes(
            b"".join(a.encode() + b"\0" for a in ARGV)
        )

    writer = threading.Thread(target=publish)
    writer.start()
    try:
        ticks, command = published_identity(
            PID, ARGV, lambda: True, proc_root=root, seconds=5.0
        )
    finally:
        writer.join()
    assert ticks == "ticks:987:654"
    assert command == EXPECTED


def test_an_empty_command_line_is_never_accepted_after_the_bound(tmp_path):
    root = proc(tmp_path, b"")
    outcome = []

    def bounded():
        try:
            published_identity(PID, ARGV, lambda: True, proc_root=root, seconds=0.05)
            outcome.append("accepted")
        except Refusal as refusal:
            outcome.append(refusal.reason)

    # A daemon thread with a hard join limit makes a missing bound fail, not hang.
    worker = threading.Thread(target=bounded, daemon=True)
    worker.start()
    worker.join(timeout=2.0)
    assert not worker.is_alive(), "the publication wait has no bound"
    assert outcome == ["process_identity_mismatch"]


def test_a_child_that_exited_is_refused_without_waiting(tmp_path):
    root = proc(tmp_path, b"")
    started = time.monotonic()
    with pytest.raises(Refusal, match="process_identity_mismatch"):
        published_identity(PID, ARGV, lambda: False, proc_root=root, seconds=5.0)
    assert time.monotonic() - started < 1.0


def test_a_published_command_line_must_equal_the_launched_argv(tmp_path):
    other = (*ARGV[:-1], "scripts/operations/entry.py")
    root = proc(tmp_path, b"".join(a.encode() + b"\0" for a in other))
    with pytest.raises(Refusal, match="process_identity_mismatch"):
        published_identity(PID, ARGV, lambda: True, proc_root=root, seconds=5.0)


def test_a_folder_of_another_owner_stays_refused(tmp_path, monkeypatch):
    root = proc(tmp_path, b"".join(a.encode() + b"\0" for a in ARGV))
    real = os.getuid()
    monkeypatch.setattr(os, "getuid", lambda: real + 1)
    with pytest.raises(Refusal, match="process_identity_mismatch"):
        published_identity(PID, ARGV, lambda: True, proc_root=root, seconds=5.0)
