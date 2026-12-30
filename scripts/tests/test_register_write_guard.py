"""No program that opens a register file writes to it or to a snapshot (ARC-02).

Each program below runs in a process of its own over invented files, inside a
sandbox without a network that shows it the code and its own temporary folder
alone. The watched files stay writable there, so that nothing but the hook
stops a planted write: a hook on the interpreter's audit events ends the first
call that would write, cut, rename, delete, link or re-date anything in the
watched folder, or add to it. A second proof compares the folder before and
after the run.

The proof covers the four programs of ``PROGRAMS`` and the paths these runs
take, no other. The hook does not see an owner change, an extended attribute
or a call from outside the interpreter. The list test reads four folders of
Python code for the two setting names. A new program that names one fails it;
a new caller of a present configuration helper does not.
"""

from __future__ import annotations

import hashlib
import json
import os
import socket
import subprocess
import sys
from importlib import import_module
from pathlib import Path
from typing import Any

import pytest

import sandbox_launch
import sandbox_profiles
from pytest_no_provider import provider_request_log

# The test needs both planes, so it lives here and not under product/tests.
REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

# Loaded by name so the type check of scripts/ does not follow the planes' tests.
_INTAKE: Any = import_module("custodian.tests.test_registers_intake")
FIXTURE: Path = import_module("product.tests.test_fc_register_read").FIXTURE

__all__ = ["provider_request_log"]
REASON = "register-write-refused"
DONE = "program-done"
SETTINGS = ("EII_REGISTER_FILE", "EII_FC_REGISTER_FILE")

_HOOK = r"""
import os
import pathlib
import sys

WATCH = pathlib.Path(os.environ["RW_WATCH"]).resolve()
WRITES = (
    os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND
)
# The place of each path in the event, and of the folder it is relative to.
PATHS = {
    "os.truncate": ((0, None),),
    "os.rename": ((0, 2), (1, 3)),
    "os.remove": ((0, 1),),
    "os.mkdir": ((0, 2),),
    "os.link": ((0, 2), (1, 3)),
    "os.symlink": ((1, 2),),
    "os.chmod": ((0, 2),),
    "os.utime": ((0, 3),),
}


# The path of an open folder, asked of the kernel; there is no /proc here.
def place_of(folder):
    here = os.open(".", os.O_RDONLY)
    try:
        os.fchdir(folder)
        return pathlib.Path(os.getcwd())
    finally:
        os.fchdir(here)
        os.close(here)


# Whether a call would touch the watched folder; what cannot be told is a yes.
def watched(path, folder):
    try:
        if isinstance(path, int):
            return any(
                os.path.samestat(os.fstat(path), known.lstat())
                for known in (WATCH, *WATCH.rglob("*"))
            )
        place = pathlib.Path(os.fsdecode(os.fspath(path)))
        if not place.is_absolute() and isinstance(folder, int) and folder >= 0:
            place = place_of(folder) / place
        # The entry itself is judged, and what a link leads to.
        entry = place.parent.resolve() / place.name
        return entry.is_relative_to(WATCH) or place.resolve().is_relative_to(WATCH)
    except OSError:
        return True


def refuse():
    raise SystemExit("register-write-refused")


def audit(event, args):
    if event == "open":
        path, mode, flags = args
        # The event does not name the folder that os.open takes a relative path
        # from, so such an opening for writing is refused wherever it leads.
        if mode is None and flags & WRITES and not os.path.isabs(os.fsdecode(path)):
            refuse()
        places = ((0, None),) if flags & WRITES else ()
    else:
        places = PATHS.get(event, ())
    for at, folder in places:
        if watched(args[at], None if folder is None else args[folder]):
            refuse()


if os.environ["RW_HOOK"] == "on":
    sys.addaudithook(audit)
"""

# Puts one line into the reader's own source before it is compiled.
_PLANT = r"""
import importlib.machinery
import importlib.util


class Planted(importlib.machinery.SourceFileLoader):
    def get_code(self, fullname):
        text = pathlib.Path(self.path).read_text(encoding="utf-8")
        assert text.count(os.environ["RW_OLD"]) == 1
        text = text.replace(os.environ["RW_OLD"], os.environ["RW_NEW"])
        return compile(text, self.path, "exec")


class Finder:
    @staticmethod
    def find_spec(fullname, path, target=None):
        if fullname != os.environ["RW_MODULE"]:
            return None
        found = importlib.machinery.PathFinder.find_spec(fullname, path)
        return importlib.util.spec_from_file_location(
            fullname, found.origin, loader=Planted(fullname, found.origin)
        )


if os.environ["RW_MODULE"]:
    sys.meta_path.insert(0, Finder)
"""

INTAKE = "eii_custodian.publicdata.registers.intake"
PRODUCT = "eii_product.register_file"
COMPANY_WEB = "eii_custodian.publicdata.company_web.build"

# program: the module that opens the register file, and one whole run of it
PROGRAMS: dict[str, tuple[str, str]] = {
    "register_projection": (
        INTAKE,
        r"""
import json
from eii_custodian.publicdata.registers.__main__ import main
assert main(json.loads(os.environ["RW_ARGUMENTS"])) == 0
""",
    ),
    "product_rows": (
        PRODUCT,
        r"""
from eii_product.config import read_fc_register_file
from eii_product.register_file import read_fc_register_rows
bundle = read_fc_register_rows(
    read_fc_register_file(), listed_sha256=os.environ["RW_LISTED"]
)
assert bundle is not None and bundle.rows
""",
    ),
    "release_file_hash": (
        PRODUCT,
        r"""
sys.path.insert(0, "scripts")
from operations.build import fc_register_sha256
assert fc_register_sha256() == os.environ["RW_LISTED"]
""",
    ),
    "company_web_input": (
        COMPANY_WEB,
        r"""
import json
from types import SimpleNamespace
from eii_custodian.publicdata.company_web import build
from eii_custodian.publicdata.name_inventory import Contribution
names = {"company_name": "Fenzavix Systems", "company_name_ar": "SYN alternate"}
build.financial_contribution = lambda *_: Contribution(
    "fc_register", tuple(names.values()), {"snapshot_identity": "a" * 64}
)
build.selected_page = lambda *_: SimpleNamespace(
    sha256="a" * 64, body=json.dumps({"rows": [names]}).encode()
)
assert len(build.input_companies(pathlib.Path("unused"), os.environ)) == 2
""",
    ),
}

# module: the one line after which the reader holds the file, and its path's name
_ANCHORS = {
    INTAKE: ('        with os.fdopen(descriptor, "rb") as handle:\n', "path"),
    PRODUCT: ("        return _regular_file_bytes(descriptor, path)\n", "path"),
    COMPANY_WEB: ("        reader = csv.DictReader(stream)\n", "register_path"),
}
# {p} is the path that the reader has open, {o} is the interpreter's os module
_ACTS = {
    "write": 'open({p}, "r+b").write(b"SYN")',
    "append": 'open({p}, "ab").write(b"SYN")',
    "descriptor_write": "{o}.write({o}.open({p}, {o}.O_WRONLY), b'SYN')",
    "folder_handle": (
        "{o}.write({o}.open({o}.path.basename({p}), {o}.O_WRONLY, "
        "dir_fd={o}.open({o}.path.dirname({p}), {o}.O_RDONLY)), b'SYN')"
    ),
    "truncate": "{o}.truncate({p}, 0)",
    "rename_away": '{o}.rename({p}, {o}.fspath({p}) + ".old")',
    "move_out": '{o}.rename({p}, {o}.environ["RW_SPARE"])',
    "replace_over": '{o}.replace({o}.environ["RW_SPARE"], {p})',
    "delete": "{o}.unlink({p})",
    "delete_by_handle": (
        "{o}.unlink({o}.path.basename({p}), "
        "dir_fd={o}.open({o}.path.dirname({p}), {o}.O_RDONLY))"
    ),
    "new_neighbour": 'open({o}.fspath({p}) + ".new", "xb").close()',
    "hard_link": '{o}.link({p}, {o}.fspath({p}) + ".link")',
    "soft_link": '{o}.symlink({p}, {o}.fspath({p}) + ".link")',
    "new_folder": '{o}.mkdir({o}.fspath({p}) + ".folder")',
    "new_mode": "{o}.chmod({p}, 0o640)",
    "mode_by_handle": "{o}.chmod({o}.open({p}, {o}.O_RDONLY), 0o640)",
    "new_time": "{o}.utime({p}, (1, 1))",
}
_FILES = {
    "register_projection": (
        "biz_register/establishments.csv",
        "biz_register/establishments.csv.register.json",
        "biz_register/2026-11.establishments.csv",
        "fc_register/qfc_companies.csv",
        "fc_register/2026-11.companies.csv",
    ),
    "product_rows": ("stand_in.json",),
    "release_file_hash": ("stand_in.json",),
    "company_web_input": ("companies.csv",),
}
_CASES = [
    (program, name, act)
    for program in PROGRAMS
    for name in _FILES[program]
    for act in _ACTS
]


def _state(folder: Path) -> dict[str, tuple[object, ...]]:
    found: dict[str, tuple[object, ...]] = {}
    for path in sorted([folder, *folder.rglob("*")]):
        info = path.lstat()
        body = path.read_bytes() if path.is_file() else b""
        found[str(path.relative_to(folder))] = (
            info.st_ino,
            info.st_mode,
            info.st_mtime_ns,
            hashlib.sha256(body).hexdigest(),
        )
    return found


def _inside(
    program: str, folder: Path, environment: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    """Run a program with the code to read, one folder to write and no network."""
    interpreter = sandbox_launch.interpreter_for(sandbox_launch.current_venv())
    code = [REPO_ROOT / plane / "src" for plane in ("core", "custodian", "product")]
    read_only = [
        *map(Path, sandbox_profiles.SYSTEM_READ_ONLY),
        interpreter.real,
        interpreter.venv,
        *code,
        REPO_ROOT / "custodian/publicdata",
        REPO_ROOT / "scripts",
    ]
    argv = [sandbox_profiles.BWRAP, *sandbox_profiles.ISOLATION]
    names = {
        **dict(sandbox_profiles.FIXED_ENVIRONMENT),
        "PYTHONPATH": os.pathsep.join(map(str, code)),
        **environment,
    }
    for name, value in names.items():
        argv += ["--setenv", name, value]
    argv += ["--dev", sandbox_profiles.DEVICES, "--tmpfs", sandbox_profiles.SCRATCH]
    argv += ["--symlink", *sandbox_profiles.LOADER_LINK]
    if interpreter.alias is not None:
        argv += ["--symlink", str(interpreter.real), str(interpreter.alias)]
    for path in read_only:
        argv += ["--ro-bind", str(path), str(path)]
    argv += ["--bind", str(folder), str(folder), "--chdir", str(REPO_ROOT)]
    argv += [str(interpreter.venv / "bin/python"), "-c", program]
    return subprocess.run(argv, env={}, capture_output=True, text=True, check=False)


def _run(
    tmp_path: Path,
    program: str,
    *,
    plant: tuple[str, str, str] = ("", "", ""),
    hook: bool = True,
) -> tuple[subprocess.CompletedProcess[str], bool]:
    """Run one program over invented files; say whether the folder changed."""
    watch = tmp_path / "registers"
    watch.mkdir()
    environment, indexes = _INTAKE.write_inputs(watch)
    stand_in = watch / "stand_in.json"
    stand_in.write_bytes(FIXTURE.read_bytes())
    companies = watch / "companies.csv"
    companies.write_text(
        "company_name,registration_number\nSYN Invented Works,syn-key\n"
    )
    spare = tmp_path / "spare"
    spare.write_bytes(b"SYN other bytes\n")
    frame = tmp_path / "frame.json"
    frame.write_text(json.dumps(sorted(_INTAKE.frame_value().cells)))
    pins = _INTAKE.index_pins(indexes)
    arguments = {
        "--frame-cells": str(frame),
        "--frame-sha256": hashlib.sha256(frame.read_bytes()).hexdigest(),
        "--biz-index-sha256": pins["biz_register"],
        "--fc-index-sha256": pins["fc_register"],
        "--output": str(tmp_path / "release"),
        "--release-kind": "public_only",
    }
    if program == "company_web_input":
        environment = {SETTINGS[0]: str(companies)}
    elif program != "register_projection":
        environment = {SETTINGS[1]: str(stand_in)}
    before = _state(watch)
    done = _inside(
        _HOOK + _PLANT + PROGRAMS[program][1] + f'print("{DONE}")\n',
        tmp_path,
        {
            **environment,
            "RW_WATCH": str(watch),
            "RW_HOOK": "on" if hook else "off",
            "RW_LISTED": hashlib.sha256(FIXTURE.read_bytes()).hexdigest(),
            "RW_ARGUMENTS": json.dumps([x for pair in arguments.items() for x in pair]),
            "RW_SPARE": str(spare),
            "RW_MODULE": plant[0],
            "RW_OLD": plant[1],
            "RW_NEW": plant[2],
        },
    )
    return done, _state(watch) != before


def _plant(program: str, name: str, act: str) -> tuple[str, str, str]:
    """The act, put into the reader just after it has opened the named file."""
    module = PROGRAMS[program][0]
    anchor, path = _ANCHORS[module]
    line = _ACTS[act].format(p=path, o="__import__('os')")
    chosen = f"        if str({path}).endswith({'/' + name!r}):\n            {line}\n"
    return module, anchor, chosen + anchor


@pytest.mark.parametrize("program", PROGRAMS)
def test_each_program_reads_and_writes_nothing(tmp_path: Path, program: str) -> None:
    done, changed = _run(tmp_path, program)
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.splitlines()[-1] == DONE
    assert not changed


@pytest.mark.parametrize(("program", "name", "act"), _CASES)
def test_a_write_planted_in_the_reader_is_refused(
    tmp_path: Path, program: str, name: str, act: str
) -> None:
    done, changed = _run(tmp_path, program, plant=_plant(program, name, act))
    assert done.returncode == 1
    assert done.stderr.splitlines() == [REASON]
    assert DONE not in done.stdout
    assert not changed


def test_a_call_whose_place_cannot_be_told_is_refused(tmp_path: Path) -> None:
    module, anchor = INTAKE, _ANCHORS[INTAKE][0]
    line = "        os.unlink('invented', dir_fd=1_000_000)\n"
    plant = (module, anchor, line + anchor)
    done, _ = _run(tmp_path, "register_projection", plant=plant)
    assert (done.returncode, done.stderr.splitlines()) == (1, [REASON])


@pytest.mark.parametrize("act", _ACTS)
def test_without_the_hook_the_folder_shows_the_plant(tmp_path: Path, act: str) -> None:
    """The plants are real changes, and the second proof sees each of them."""
    name = "biz_register/2026-11.establishments.csv"
    plant = _plant("register_projection", name, act)
    _, changed = _run(tmp_path, "register_projection", plant=plant, hook=False)
    assert changed


@pytest.mark.parametrize(
    ("program", "old", "new"),
    [
        ("register_projection", "os.O_RDONLY | os.O_NOFOLLOW", "os.O_RDWR"),
        ("product_rows", "_OPEN_FLAGS = os.O_RDONLY", "_OPEN_FLAGS = os.O_RDWR"),
        ("release_file_hash", "_OPEN_FLAGS = os.O_RDONLY", "_OPEN_FLAGS = os.O_RDWR"),
        (
            "company_web_input",
            'Path(register_path).open(encoding="utf-8"',
            'Path(register_path).open("r+", encoding="utf-8"',
        ),
    ],
)
def test_a_reader_that_opens_for_writing_is_refused(
    tmp_path: Path, program: str, old: str, new: str
) -> None:
    done, _ = _run(tmp_path, program, plant=(PROGRAMS[program][0], old, new))
    assert (done.returncode, done.stderr.splitlines()) == (1, [REASON])


def test_the_sandbox_hides_other_files_settings_and_the_network(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    own, other = tmp_path / "own", tmp_path / "other"
    own.mkdir()
    other.mkdir()
    (own / "file").write_text("SYN")
    (other / "file").write_text("SYN")
    monkeypatch.setenv(SETTINGS[0], str(other / "file"))
    with socket.create_server(("127.0.0.1", 0)) as server:
        server.settimeout(0.2)
        port = server.getsockname()[1]
        done = _inside(
            f"""
import os, pathlib, socket
print(pathlib.Path({str(own / "file")!r}).read_text())
print(pathlib.Path({str(other / "file")!r}).exists())
print({SETTINGS[0]!r} in os.environ)
try:
    pathlib.Path("scripts/planted").write_text("SYN")
except OSError:
    print("code is read-only")
try:
    socket.create_connection(("127.0.0.1", {port}), 1)
except OSError:
    print("no network")
""",
            own,
            {},
        )
        with pytest.raises(TimeoutError):
            server.accept()
        socket.create_connection(("127.0.0.1", port), 1).close()
        server.accept()[0].close()
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.splitlines() == [
        "SYN",
        "False",
        "False",
        "code is read-only",
        "no network",
    ]


def _naming(root: Path) -> set[str]:
    folders = ("core/src", "custodian/src", "product/src", "scripts")
    return {
        path.relative_to(root).as_posix()
        for folder in folders
        for path in (root / folder).rglob("*.py")
        if "tests" not in path.relative_to(root).parts
        and any(name in path.read_text(encoding="utf-8") for name in SETTINGS)
    }


# What may name a register setting. The first three hand its path to a reader
# that runs above; the others hold the name alone, in a message or a closed list.
NAMING = {
    "custodian/src/eii_custodian/publicdata/company_web/build.py",
    "custodian/src/eii_custodian/publicdata/registers/intake.py",
    "product/src/eii_product/config.py",
    "core/src/eii_core/reason_codes.py",
    "product/src/eii_product/api/app.py",
    "scripts/check_tree.py",
    "scripts/commit_guard.py",
    "scripts/operations/build.py",
    "scripts/operations/config.py",
}


def test_no_other_program_names_a_register_setting(tmp_path: Path) -> None:
    assert _naming(REPO_ROOT) == NAMING
    planted = tmp_path / "custodian/src/invented.py"
    planted.parent.mkdir(parents=True)
    planted.write_text(f'path = os.environ["{SETTINGS[0]}"]\n')
    assert _naming(tmp_path) == {"custodian/src/invented.py"}
