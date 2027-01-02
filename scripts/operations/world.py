"""Host side of ``./eii build-world``: what is missing, the steps, the vault.

The command refuses with every missing condition by its fixed name, and it reads
only committed files and the public cache for that. No private setting is looked
up and no private file is opened while one condition is missing.

``build_world`` holds the order of a build: the conditions, the committed
scenario, the two sandboxed steps, the report, and only then the vault. One setting
of the shell that starts the build names the decrypted scenario. It is looked up
last, once, when nothing else is missing, and no step gets the setting. The kernel
must say of the opened file, and of the opened copy, that it lies in memory, before
a byte is read or written. Its custody is not proven (OI-31), so the command names
that as missing and itself never starts a build.

The scenario is opened once. The bytes that were compared with the commitment of
the frozen commit are written into a file in memory, and both steps get that file.
It and the vault stand in closed folders of this build (``closed_folder.py``, which
says who can write there and who cannot). A refused build empties and removes both.
When one of them cannot be shown to be gone, the build ends with a word that says
so. What a killed build left in memory is removed before the next one does anything
else, or that build is refused.

The build's own input record names the sums of the scenario and the commitment. A
world whose record names other ones than the committed ones is refused. That
compares two recorded sums. It does not prove which bytes a step read at each
moment, so OI-615 stays open. The files of the start conditions are read once,
through no link, into a private folder, and only that copy is judged.
"""

from __future__ import annotations

import contextlib
import os
import re
import tempfile
from collections.abc import Callable, Collection, Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from eii_custodian.worldgen import build
from eii_custodian.worldgen.fidelity import EXACT_CHECKS
from eii_custodian.worldgen.handed_copy import held_file, held_names, held_selections
from eii_custodian.worldgen.history import _file, freeze_specs
from eii_custodian.worldgen.isic import load_isic
from eii_custodian.worldgen.scenario import COMMITMENT_PATH, require_committed_body
from eii_custodian.worldgen.sealed import (
    SealedWorldError,
    error_code,
    json_object,
    sha256,
)
from eii_custodian.worldgen.start_conditions import (
    CONDITIONS,
    SourceCopy,
    StartInputs,
    missing_conditions,
)
from operations.closed_folder import (
    FOLDER,
    FOREIGN,
    LEFTOVER,
    NOT_MADE,
    Closed,
    build_lock,
    close_each,
    closed_folder,
    lies_in_memory,
    remove_leftovers,
)
from operations.common import Refusal

CODE_ROOT = Path(__file__).resolve().parents[2]
DECISIONS = "docs/decisions/"
ACTIVITY_MAP = "custodian/worldgen/register/activity_map.json"
ACTIVITY_SECTIONS = "custodian/publicdata/review/activity_sections.map.csv"
WORDS = "custodian/worldgen/register/register_words.csv"
HANDED_SOURCES = "custodian/worldgen/handed_sources.yaml"
ISIC = "custodian/worldgen/isic_rev4.toml"
DECISION = "decision_"
VAULTS = "data/vault"
INPUT_RECORD = "unsigned-input-record.json"
FIDELITY_REPORT = "fit.fidelity.json"
PROOF_PAGE = "fit.proof.txt"
SCENARIO_LIMIT = 1 << 20
STEP_SECONDS = 6 * 60 * 60
PASSED = "passed"
STEP_FAILED = "world_step_failed"
CUSTODY = "scenario_custody_undecided"
SCENARIO_SETTING = "EII_SCENARIO_FILE"
# Where the scenario and its copy lie. Each opened file is asked whether it is memory.
MEMORY = Path("/dev/shm")
COPY_PREFIX = "eii-scenario-"
COPY_NAME = "scenario.bin"
VAULT_PREFIX = ".building-"
COPY_LEFT = "scenario_cleanup_failed"
VAULT_LEFT = "vault_cleanup_failed"
STEP_LEFT = "step_cleanup_failed"
BOTH_LEFT = "scenario_and_vault_cleanup_failed"
FOREIGN_LEFT = "world_name_holds_another_and_vault_stays"
STEP_AND_COPY_LEFT = "step_and_scenario_cleanup_failed"
# What stays as well, by the word that was on its way: no word of a folder is lost.
COPY_TOO = {STEP_LEFT: STEP_AND_COPY_LEFT}
VAULT_TOO = {
    STEP_LEFT: "step_and_vault_cleanup_failed",
    COPY_LEFT: BOTH_LEFT,
    STEP_AND_COPY_LEFT: "step_and_scenario_and_vault_cleanup_failed",
    FOREIGN: FOREIGN_LEFT,
}


@dataclass(frozen=True, repr=False)
class Handover:
    """What the lead's own shell hands to one build. Nothing here is printed."""

    world: str
    run_commit: str
    environ: Mapping[str, str]
    step_one: Sequence[str]
    step_two: Sequence[str]
    reviewed_pin_fd: int | None = None


def _source_copies(root: Path) -> tuple[SourceCopy, ...]:
    """The selected copy of each source that slice two handed over, when held."""
    cache = root / "data/public_cache"
    selected = held_selections(root / "data")
    return tuple(
        SourceCopy(key, cache / key, selected[key])
        for key in sorted(build.HANDED_OVER)
        if key in selected
    )


def _refused(ask: Callable[[], None]) -> tuple[str, ...]:
    try:
        ask()
    except build.WorldBuildError as error:
        return (str(error.args[0]),)
    return ()


def _start_files(root: Path) -> Iterator[str]:
    """The committed files that the start conditions ask for, by their names."""
    yield from (ACTIVITY_MAP, ACTIVITY_SECTIONS, WORDS, HANDED_SOURCES)
    names = held_names(root, DECISIONS.rstrip("/"))
    for condition in CONDITIONS:
        if condition.startswith(DECISION):
            number = condition.removeprefix(DECISION)
            found = [n for n in names if re.fullmatch(number + r"-.*\.md", n, re.S)]
            # Two records for one number, or a name of another form, are no record.
            known = number + r"-[0-9a-z][0-9a-z-]*\.md"
            if len(found) == 1 and re.fullmatch(known, found[0]):
                yield DECISIONS + found[0]


def _start_conditions(root: Path) -> tuple[str, ...]:
    """The start conditions, judged on one private copy of their files.

    Each file is read once. One that is a link, lies below one or has a second
    name is not copied, so its own condition is missing.
    """
    with tempfile.TemporaryDirectory(prefix="eii-world-start-") as folder:
        copy = Path(folder)
        asked = tuple(_start_files(root))
        for source, names in ((root, asked), (CODE_ROOT, (ISIC,))):
            for name in names:
                body = held_file(source, name)
                if body is not None:
                    (copy / name).parent.mkdir(parents=True, exist_ok=True)
                    (copy / name).write_bytes(body)
        # A list of records that changed meanwhile is judged as no record at all.
        listed = tuple(_start_files(root)) == asked
        return missing_conditions(
            StartInputs(
                decisions=copy / (DECISIONS if listed else "no-decisions"),
                activity_map=copy / ACTIVITY_MAP,
                activity_sections=copy / ACTIVITY_SECTIONS,
                isic=load_isic(copy / ISIC),
                words=copy / WORDS,
                sources=_source_copies(root),
                required_sources=build.HANDED_OVER,
                handed_sources=copy / HANDED_SOURCES,
            )
        )


def missing(root: Path) -> tuple[str, ...]:
    """Every condition that a full build still waits for, in a fixed order."""
    found = [
        "start_" + name if name in CONDITIONS else "start_source:" + name
        for name in _start_conditions(root)
    ]
    if not (root / COMMITMENT_PATH).is_file():
        found.append("scenario_commitment")
    # Who writes the scenario and who holds its key is not proven: no build (OI-31).
    found.append(CUSTODY)
    found.extend(_refused(build.require_world_mounts))
    found.extend(build.unfinished_world_producers())
    return tuple(found)


def _scenario_bytes(root: Path, path: Path) -> bytes:
    """One file in memory, outside the repository, with one name, no link, a limit."""
    import sandbox_launch

    if path.resolve().is_relative_to(root.resolve()):
        raise Refusal("scenario_inside_repository", 1)
    body, in_memory, closed = b"", True, False
    with contextlib.suppress(OSError, sandbox_launch.SandboxError):
        # The launcher's own check of a mount source, on the opened file.
        held = sandbox_launch._open_one(path, False)
        try:
            same_place = os.fstat(held).st_dev == os.stat(MEMORY).st_dev
            in_memory = same_place and lies_in_memory(held)
            if in_memory:
                with open(sandbox_launch.DESCRIPTOR_LINK.format(held), "rb") as stream:
                    body = stream.read(SCENARIO_LIMIT + 1)
        finally:
            os.close(held)
        closed = True
    if not in_memory:
        raise Refusal("scenario_not_in_memory", 1)
    if not closed or not 0 < len(body) <= SCENARIO_LIMIT:
        raise Refusal("scenario_unreadable", 1)
    return body


def _named_scenario(environ: Mapping[str, str]) -> Path:
    """The file that the starting shell names. A refusal never repeats the name."""
    named = environ.get(SCENARIO_SETTING, "")
    if not named:
        raise Refusal("scenario_not_named", 1)
    path, encoded = Path(named), True
    try:
        os.fsencode(named)
    except UnicodeEncodeError:  # it holds the name, so the refusal is raised outside
        encoded = False
    if not encoded or "\0" in named or not path.is_absolute() or ".." in path.parts:
        raise Refusal("scenario_name_form", 1)
    return path


def _committed_scenario(root: Path, handed: Handover) -> tuple[bytes, bytes]:
    """The scenario and the commitment that it fits, as the frozen commit has it."""
    code = None
    try:
        (frozen,) = freeze_specs(root, handed.run_commit, (COMMITMENT_PATH,)).files
        commitment = _file(root, COMMITMENT_PATH)
        if sha256(commitment) != frozen.sha256:
            code = "SPEC_CHANGED"
    except SealedWorldError as error:
        code = error_code(error, "SPEC_HISTORY")
    if code is not None:
        raise Refusal(code, 1)
    body = _scenario_bytes(root, _named_scenario(handed.environ))
    try:
        require_committed_body(body, commitment, handed.world)
    except SealedWorldError as error:
        code = error_code(error, "SCENARIO_COMMITMENT")
    if code is not None:
        raise Refusal(code, 1)
    return body, commitment


def _copy_word(before: object) -> str:
    """The word of a scenario copy that stays, and of a step folder that did."""
    word = before.reason if isinstance(before, Refusal) else ""
    return COPY_TOO.get(word, COPY_LEFT)


@contextlib.contextmanager
def _snapshot(root: Path, body: bytes) -> Iterator[Path]:
    """One file in memory with the verified bytes, still the same at the end."""
    memory = MEMORY.resolve()
    with closed_folder(memory, COPY_PREFIX, COPY_NAME, _copy_word, file=True) as own:
        if not lies_in_memory(own.inner):
            raise Refusal("scenario_not_in_memory", 1)
        with open(own.inner, "wb", closefd=False) as stream:
            stream.write(body)
        yield own.path
        if _scenario_bytes(root, own.path) != body:
            raise Refusal("scenario_changed", 1)


def _vault_word(before: object) -> str:
    """The word of a vault that stays. A worse word on its way is not forgotten."""
    word = before.reason if isinstance(before, Refusal) else ""
    return VAULT_TOO.get(word, VAULT_LEFT)


def _document(vault: int, name: str) -> dict[str, Any]:
    body = held_file(vault, name)
    if body is None:
        raise Refusal("world_report_missing", 1)
    try:
        return json_object(body, "WORLD_INPUT")
    except Exception:
        raise Refusal("world_report_unreadable", 1) from None


def _require_report(vault: int) -> None:
    """Both forms of the report stand there and no exact check failed (SYN-34).

    A tolerance check that failed is no refusal here: it stops the gate of slice
    four. An exact check that nobody made is a gap, and a gap is no pass.
    """
    report = _document(vault, FIDELITY_REPORT)
    if not held_file(vault, PROOF_PAGE):
        raise Refusal("world_report_missing", 1)
    try:
        rows = {row["check_id"]: row["passed"] for row in report["fit"]["checks"]}
        double = len(rows) != len(report["fit"]["checks"])
    except (KeyError, TypeError):
        raise Refusal("world_report_unreadable", 1) from None
    if double or any(type(passed) is not bool for passed in rows.values()):
        raise Refusal("world_report_unreadable", 1)
    if any(rows.get(check) is False for check in EXACT_CHECKS):
        raise Refusal("world_exact_check_failed", 1)
    if not rows.keys() >= EXACT_CHECKS:
        raise Refusal("world_exact_check_missing", 1)


def _build_id(vault: int, scenario: bytes, commitment: bytes) -> str:
    """The build is named by its own input record, so the same inputs name it again.

    The record holds the sums of the scenario and the commitment that the build
    used. They are those of the committed bytes, or this is no world.
    """
    record = held_file(vault, INPUT_RECORD)
    if record is None:
        raise Refusal("world_input_record_missing", 1)
    used: list[object] = []
    try:
        row = json_object(record, "WORLD_INPUT")
        for name in ("scenario_plaintext", "scenario_commitment"):
            pair = row[name]
            if type(pair) is not list or [type(part) for part in pair] != [str, str]:
                raise ValueError
            used.append(pair[1])
    except Exception:  # its text can hold a private value
        used = []
    if used != [sha256(scenario), sha256(commitment)]:
        raise Refusal("world_scenario_differs", 1)
    return sha256(record)


def _run_steps(
    root: Path,
    vault: Closed,
    scenario: Path,
    handed: Handover,
    steps: Callable[..., Any],
) -> None:
    """Both steps passed, or one word of a closed list says why not.

    Three lists stay apart: the one word of success, which only a returned
    result can carry, the failures of the second step, and the refusals that an
    error carries. Every other value is the same word, whatever it holds. The
    write folder of the first step has two words of its own: one when it was not
    made, and one when it stays, because it can hold private bytes.
    """
    import sandbox_launch
    import world_inputs

    code: object = None
    known: Collection[str] = ()
    try:
        layout = sandbox_launch.Layout(
            root,
            root / "data/public_cache",
            vault.path,
            root / "data/engine_extensions",
            scenario=scenario,
            vault_identity=sandbox_launch.folder_identity(vault.inner),
        )
        code = steps(
            "build-world",
            {k: handed.environ[k] for k in handed.environ if k != SCENARIO_SETTING},
            layout,
            handed.step_one,
            handed.step_two,
            STEP_SECONDS,
            reviewed_pin_fd=handed.reviewed_pin_fd,
        ).code
        if type(code) is str and code == PASSED:
            return
        known = world_inputs.SECOND_STEP_CODES
    except world_inputs.WorldInputError as error:
        code, known = error.code, world_inputs.ADMISSION_CODES
    except world_inputs.StepFolderStays:
        code, known = STEP_LEFT, (STEP_LEFT,)
    except world_inputs.StepFolderNotMade:
        code, known = NOT_MADE, (NOT_MADE,)
    except sandbox_launch.SandboxError as error:
        code, known = error.cause, sandbox_launch.SANDBOX_CAUSES
    except Exception:  # its text can hold a private value
        code = None
    raise Refusal(code if type(code) is str and code in known else STEP_FAILED, 1)


def _remove_step_leftovers() -> None:
    """The write folder of a first step that was killed can hold private bytes."""
    import world_inputs

    temporary = -1
    try:
        temporary = os.open(world_inputs.step_place(), FOLDER)
        remove_leftovers(
            temporary, world_inputs.STEP_PREFIX, world_inputs.STEP_INSIDE, file=False
        )
    except OSError:
        raise Refusal(LEFTOVER, 1) from None
    finally:
        closed = close_each(temporary)
    if not closed:
        raise Refusal(LEFTOVER, 1)


def build_world(
    root: Path,
    handed: Handover,
    *,
    conditions: Callable[[Path], tuple[str, ...]] = missing,
    steps: Callable[..., Any] | None = None,
) -> Path:
    """Run one build at a time. The vault gets its own name only when it is whole."""
    with build_lock(MEMORY.resolve()) as memory:
        remove_leftovers(memory, COPY_PREFIX, COPY_NAME, file=True)
        _remove_step_leftovers()
        return _build_alone(root, handed, conditions, steps)


def _build_alone(
    root: Path,
    handed: Handover,
    conditions: Callable[[Path], tuple[str, ...]],
    steps: Callable[..., Any] | None,
) -> Path:
    waits = conditions(root)
    if waits:
        raise Refusal(waits[0], 1)
    body, commitment = _committed_scenario(root, handed)
    if steps is None:
        import world_inputs

        steps = world_inputs.run_world_steps
    vaults = root / VAULTS
    vaults.mkdir(parents=True, exist_ok=True)
    with closed_folder(vaults, VAULT_PREFIX, "vault", _vault_word, file=False) as own:
        with _snapshot(root, body) as scenario:
            _run_steps(root, own, scenario, handed, steps)
        # Read in the held folder, the very one that gets the name of a world.
        _require_report(own.inner)
        target = vaults / _build_id(own.inner, body, commitment)
        own.publish(target.name)
    return target
