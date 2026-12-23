"""Bounded, read-only evidence for a failed hosted bubblewrap install."""

from __future__ import annotations

import os
import re
import subprocess
from os import stat
from textwrap import shorten

import ci_environment

LINES = 20
WIDTH = 160
BYTE_LIMIT = 65536
COMMANDS = {
    "apt history": ("/usr/bin/tail", "-c", str(BYTE_LIMIT), "/var/log/apt/history.log"),
    "apt terminal": ("/usr/bin/tail", "-c", str(BYTE_LIMIT), "/var/log/apt/term.log"),
    "processes": ("/usr/bin/ps", "-e", "-o", "comm=,state="),
    "locks": ("/usr/bin/head", "-c", str(BYTE_LIMIT + 1), "/proc/locks"),
    "AppArmor": (
        "/usr/bin/journalctl",
        "--kernel",
        "--no-pager",
        "--output=cat",
        r"--grep=(?i)\bapparmor\b",
        f"--lines={LINES}",
    ),
}
LOCK_FILES = {
    "dpkg": "/var/lib/dpkg/lock",
    "dpkg frontend": "/var/lib/dpkg/lock-frontend",
    "apt lists": "/var/lib/apt/lists/lock",
    "apt archives": "/var/cache/apt/archives/lock",
}
# Linux comm can truncate the unattended-upgrade name to fifteen bytes.
STATES = frozenset("RSDZTtXIPKW")
PROCESSES = frozenset(
    "apt apt-get apt-cache dpkg dpkg-deb dpkg-query unattended-upgr unattended-upgrade unattended-upgrades".split()
)
LOG_WORDS = frozenset(
    """Start-Date: End-Date: Commandline: Requested-By: Install: Upgrade: Remove: Error:
    Log started: ended: Preparing to unpack Unpacking Setting up Processing triggers for
    bubblewrap bubblewrap:amd64 apparmor apparmor-profiles apparmor-profiles:amd64
    dpkg: error: warning: E: W: Could not get lock Unable acquire Failed fetch
    Temporary failure resolving Connection timed out Permission denied
    audit: AppArmor: apparmor="DENIED" apparmor="ALLOWED" apparmor="STATUS"
    operation="open" operation="exec" operation="profile_load" operation="userns_create" """.split()
)


def safe_line(line: str) -> str:
    """Keep only whole known event words. No arbitrary text reaches the runner log."""
    words = (word if word in LOG_WORDS else "[redacted]" for word in line.split())
    return shorten(" ".join(words), width=WIDTH, placeholder="")


def processes(lines: list[str]) -> list[str]:
    """Report a fixed process name and one state, never an argument or owner."""
    found = []
    for line in lines:
        fields = line.split()
        if len(fields) == 2 and fields[0] in PROCESSES and fields[1] in STATES:
            found.append(" ".join(fields))
    return found or ["no matching processes"]


def locks(lines: list[str]) -> list[str]:
    """Compare kernel device and inode identities without acquiring any locks."""
    held = set()
    for line in lines:
        fields = line.split()
        if len(fields) not in (8, 9) or not re.fullmatch(
            r"[0-9a-f]{2,}:[0-9a-f]{2,}:[0-9]+", fields[-3]
        ):
            return ["unavailable (invalid lock record)"]
        if fields[1] != "->":  # A waiter does not own the lock.
            held.add(fields[-3])
    result = []
    for label, path in LOCK_FILES.items():
        try:
            file = stat(path)
        except OSError:
            result.append(f"{label} unavailable")
            continue
        key = f"{os.major(file.st_dev):02x}:{os.minor(file.st_dev):02x}:{file.st_ino}"
        result.append(f"{label} held" if key in held else f"{label} not held")
    return result


def section(name: str) -> list[str]:
    if not ci_environment.is_hosted_runner(os.environ):
        return ["unavailable (outside hosted runner)"]
    try:
        output = subprocess.run(
            COMMANDS[name],
            env={"LC_ALL": "C"},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=5,
            check=True,
        ).stdout
    except subprocess.TimeoutExpired:
        return ["timed out"]
    except (OSError, subprocess.CalledProcessError):
        return ["unavailable"]
    lines = output.decode("utf-8", errors="replace").splitlines()
    if name == "locks":
        if len(output) > BYTE_LIMIT:
            return ["unavailable (truncated)"]
        return locks(lines)
    if not lines:
        return ["unavailable (no entries returned)"]
    if name == "processes":
        return processes(lines)
    return [safe_line(line) for line in lines[-LINES:]]


def main() -> None:
    for name in COMMANDS:
        print(f"[{name}]")
        for line in section(name)[-LINES:]:
            print(line)


if __name__ == "__main__":
    main()
