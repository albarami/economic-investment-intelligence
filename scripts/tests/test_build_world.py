"""The world build command and the host order of a build, on invented files."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import secrets
import shutil
import tempfile
import unittest
from collections.abc import Callable, Iterator, Mapping
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

import commands_support as support
from versions_support import git, git_init

import sandbox_launch
import sandbox_profiles
import world_inputs
from eii_custodian.worldgen import build
from eii_custodian.worldgen.fidelity import EXACT_CHECKS
from eii_custodian.worldgen.handed_copy import held_file
from eii_custodian.worldgen.history import freeze_specs
from eii_custodian.worldgen.isic import load_isic
from eii_custodian.worldgen.scenario import COMMITMENT_PATH
from eii_custodian.worldgen.start_conditions import missing_conditions
from operations import closed_folder, world
from operations.common import Refusal

ROOT = support.ROOT
SENTINEL = "SYN-unprinted-value"
WORLDS = ("W0", "W1", "W2")


def scenario_body(name: str) -> bytes:
    return json.dumps({"world": name, "seed": f"SYN-seed-{name}"}).encode()


def sha(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


COMMITMENT = json.dumps(
    {
        "schema_version": "sealed-world.v1",
        "worlds": [
            {
                "world": name,
                "seed": f"SYN-seed-{name}",
                "date": "2031-01-02",
                "plaintext_sha256": sha(scenario_body(name)),
            }
            for name in WORLDS
        ],
    }
).encode()


def record(**changed: Any) -> bytes:
    """An input record with the sums of what the build used, as the real one."""
    return json.dumps(
        {
            "scenario_plaintext": ["scenario.bin", sha(scenario_body("W0"))],
            "scenario_commitment": [COMMITMENT_PATH, sha(COMMITMENT)],
            **changed,
        }
    ).encode()


RECORD = record()


def report(checks: dict[str, Any] | None = None) -> bytes:
    rows = dict.fromkeys(sorted(EXACT_CHECKS), True) if checks is None else checks
    listed = [
        {"check_id": check, "tolerance_ref": "SYN", "passed": passed}
        for check, passed in rows.items()
    ]
    return json.dumps({"fit": {"checks": listed, "gaps": []}}).encode()


class Steps:
    """Stands in for the two sandboxed steps: it notes the call and fills the vault."""

    def __init__(self, files: dict[str, bytes], code: Any = "passed") -> None:
        self.files, self.code = files, code
        self.calls: list[tuple[Any, ...]] = []
        self.seen: list[bytes] = []
        self.meanwhile: Callable[[Any], object] = lambda _layout: None

    def __call__(self, *given: Any, **named: Any) -> Any:
        self.calls.append((*given, named))
        self.seen.append(given[2].scenario.read_bytes())
        self.meanwhile(given[2])
        self.seen.append(given[2].scenario.read_bytes())
        for name, body in self.files.items():
            (given[2].vault / name).write_bytes(body)
        if isinstance(self.code, Exception):
            raise self.code
        return SimpleNamespace(code=self.code, gender_drawn=False)


def whole(**changed: bytes | None) -> dict[str, bytes]:
    files = {
        world.INPUT_RECORD: RECORD,
        world.FIDELITY_REPORT: report(),
        world.PROOF_PAGE: b"invented page\n",
    }
    names = {
        "record": world.INPUT_RECORD,
        "report": world.FIDELITY_REPORT,
        "page": world.PROOF_PAGE,
    }
    for key, body in changed.items():
        if body is None:
            del files[names[key]]
        else:
            files[names[key]] = body
    return files


class BuildWorld(unittest.TestCase):
    def setUp(self) -> None:
        self.root = support.make_temp(self, "eii-world-")
        outside = support.make_temp(self, "eii-world-scenario-")
        self.memory = support.make_temp(self, "eii-world-memory-")
        # The disk stands in for the memory of the machine, and says that it is memory.
        for name, stand_in in (
            ("MEMORY", self.memory),
            ("lies_in_memory", lambda _handle: True),
        ):
            patched = patch.object(world, name, stand_in)
            patched.start()
            self.addCleanup(patched.stop)
        self.set = support.make_temp(self, "eii-world-set-")
        self.temporary = support.make_temp(self, "eii-world-temporary-")
        place = patch.object(tempfile, "tempdir", str(self.temporary))
        place.start()
        self.addCleanup(place.stop)
        commitment = self.root / COMMITMENT_PATH
        commitment.parent.mkdir(parents=True)
        commitment.write_bytes(COMMITMENT)
        git_init(self.root)
        git(self.root, "add", ".")
        git(self.root, "commit", "-q", "-m", "the commitment")
        # A specification must stand in a commit before the one of the run.
        git(self.root, "commit", "-q", "--allow-empty", "-m", "the run")
        self.commit = git(self.root, "rev-parse", "HEAD").stdout.strip()
        self.scenario = outside / "scenario.json"
        self.scenario.write_bytes(scenario_body("W0"))

    def handed(self, **changed: Any) -> world.Handover:
        named = str(changed.pop("scenario", self.scenario))
        given = {
            "world": "W0",
            "run_commit": self.commit,
            "environ": {"SYN": SENTINEL, "EII_SCENARIO_FILE": named},
            "step_one": ("first",),
            "step_two": ("second",),
        }
        return world.Handover(**{**given, **changed})

    def build(self, steps: Steps, **named: Any) -> Path:
        handed = named.pop("handed", None) or self.handed()
        named.setdefault("conditions", lambda _root: ())
        return world.build_world(self.root, handed, steps=steps, **named)

    def refused(self, reason: str, steps: Steps, **named: Any) -> None:
        with self.assertRaises(Refusal) as caught:
            self.build(steps, **named)
        self.assertEqual((caught.exception.reason, caught.exception.code), (reason, 1))
        self.assertNotIn(SENTINEL, str(caught.exception))
        self.assertEqual(self.left(), [])
        self.assertEqual(os.listdir(self.memory), [])

    def left(self) -> list[str]:
        folder = self.root / world.VAULTS
        return sorted(os.listdir(folder)) if folder.exists() else []

    def test_a_whole_build_stands_at_the_name_of_its_input_record(self) -> None:
        steps = Steps(whole())
        made = self.build(steps)
        name = hashlib.sha256(RECORD).hexdigest()
        self.assertEqual(made, self.root / "data/vault" / name)
        self.assertEqual(self.left(), [name])
        self.assertEqual(sorted(os.listdir(made)), sorted(whole()))
        ((operation, environ, layout, one, two, seconds, named),) = steps.calls
        self.assertEqual(operation, "build-world")
        self.assertEqual(environ, {"SYN": SENTINEL})
        self.assertEqual((one, two), (("first",), ("second",)))
        self.assertGreater(seconds, 0)
        self.assertEqual(named, {"reviewed_pin_fd": None})
        self.assertEqual(layout.scenario.parent.parent, self.memory)
        self.assertEqual(steps.seen, [scenario_body("W0")] * 2)
        self.assertEqual(os.listdir(self.memory), [])
        self.assertEqual(layout.cache, self.root / "data/public_cache")
        self.assertEqual(layout.vault.parent.parent, self.root / "data/vault")
        self.assertIsNone(layout.staging)

    def test_a_missing_condition_stops_before_the_scenario_is_opened(self) -> None:
        steps = Steps(whole())
        with patch.object(world, "_scenario_bytes") as opened:
            self.refused(
                "start_activity_map",
                steps,
                conditions=lambda _root: ("start_activity_map", "WORLD_RUN_UNJOINED"),
            )
        opened.assert_not_called()
        self.assertEqual(steps.calls, [])

    def test_a_scenario_that_is_not_the_committed_one_is_refused(self) -> None:
        cases: tuple[tuple[str, Callable[[], object]], ...] = (
            (
                "one byte more",
                lambda: self.scenario.write_bytes(scenario_body("W0") + b"\n"),
            ),
            ("another world", lambda: self.scenario.write_bytes(scenario_body("W1"))),
        )
        for name, change in cases:
            with self.subTest(name):
                change()
                steps = Steps(whole())
                self.refused("SCENARIO_COMMITMENT", steps)
                self.assertEqual(steps.calls, [])

    def test_the_commitment_is_the_one_of_the_frozen_commit(self) -> None:
        """A changed commitment beside a scenario that fits it is no commitment."""
        other = json.dumps({"world": "W0", "seed": "SYN-seed-W0", "more": 1}).encode()
        path = self.root / COMMITMENT_PATH
        held = json.loads(path.read_bytes())
        held["worlds"][0]["plaintext_sha256"] = hashlib.sha256(other).hexdigest()
        path.write_text(json.dumps(held))
        self.scenario.write_bytes(other)
        steps = Steps(whole())
        with patch.object(world, "_scenario_bytes") as opened:
            self.refused("SPEC_CHANGED", steps)
        opened.assert_not_called()
        git(self.root, "commit", "-q", "-a", "-m", "the commitment after the run")
        self.refused("SPEC_HISTORY", steps)
        late = git(self.root, "rev-parse", "HEAD").stdout.strip()
        self.refused("SPEC_NOT_BEFORE_RUN", steps, handed=self.handed(run_commit=late))
        self.assertEqual(steps.calls, [])

    def test_a_commitment_exchanged_after_the_freeze_is_refused(self) -> None:
        real = freeze_specs

        def exchanged(*given: Any) -> Any:
            frozen = real(*given)
            (self.root / COMMITMENT_PATH).write_bytes(b"{}")
            return frozen

        with patch.object(world, "freeze_specs", exchanged):
            self.refused("SPEC_CHANGED", Steps(whole()))

    def test_a_link_in_the_place_of_the_commitment_is_not_followed(self) -> None:
        real = freeze_specs

        def linked(*given: Any) -> Any:
            frozen = real(*given)
            kept = self.root / COMMITMENT_PATH
            same = self.scenario.with_name("same-bytes")
            kept.rename(same)
            kept.symlink_to(same)
            return frozen

        with patch.object(world, "freeze_specs", linked):
            self.refused("SPEC_CHANGED", Steps(whole()))

    def test_a_commitment_with_a_second_name_is_not_read(self) -> None:
        """Its bytes are the committed ones, before the freeze and after it."""
        path = self.root / COMMITMENT_PATH
        other = self.scenario.with_name("same-bytes")
        real = freeze_specs

        def shared(*given: Any) -> Any:
            frozen = real(*given)
            other.hardlink_to(path)
            return frozen

        with patch.object(world, "freeze_specs", shared):
            self.refused("SPEC_CHANGED", Steps(whole()))
        self.assertEqual(path.stat().st_nlink, 2)
        self.refused("SPEC_CHANGED", Steps(whole()))

    def test_the_commitment_must_be_there(self) -> None:
        (self.root / COMMITMENT_PATH).unlink()
        steps = Steps(whole())
        self.refused("SPEC_CHANGED", steps)
        self.assertEqual(steps.calls, [])

    def test_both_steps_get_the_verified_bytes_whatever_happens_to_the_file(
        self,
    ) -> None:
        def replaced(_layout: Any) -> None:
            other = self.scenario.with_name("other")
            other.write_bytes(scenario_body("W1"))
            other.replace(self.scenario)

        def changed(_layout: Any) -> None:
            self.scenario.write_bytes(scenario_body("W2"))

        for name, meanwhile in (("replaced", replaced), ("changed", changed)):
            with self.subTest(name):
                self.scenario.write_bytes(scenario_body("W0"))
                steps = Steps(whole(record=record(build=name)))
                steps.meanwhile = meanwhile
                self.build(steps)
                self.assertNotEqual(self.scenario.read_bytes(), scenario_body("W0"))
                self.assertEqual(steps.seen, [scenario_body("W0")] * 2)

    def test_a_copy_that_changed_under_the_steps_stops_the_build(self) -> None:
        def changed(layout: Any) -> None:
            layout.scenario.chmod(0o600)
            layout.scenario.write_bytes(scenario_body("W1"))

        steps = Steps(whole())
        steps.meanwhile = changed
        self.refused("scenario_changed", steps)

    def test_bytes_that_were_changed_and_changed_back_give_no_world(self) -> None:
        """The copy is right before and after; the record says what was used."""

        def changed_back(layout: Any) -> None:
            layout.scenario.chmod(0o600)
            layout.scenario.write_bytes(scenario_body("W1"))
            used = ["scenario.bin", sha(layout.scenario.read_bytes())]
            steps.files[world.INPUT_RECORD] = record(scenario_plaintext=used)
            layout.scenario.write_bytes(scenario_body("W0"))

        steps = Steps(whole())
        steps.meanwhile = changed_back
        self.refused("world_scenario_differs", steps)
        self.assertEqual(steps.seen, [scenario_body("W0")] * 2)

    def test_a_record_names_the_committed_sums_or_there_is_no_world(self) -> None:
        other = sha(SENTINEL.encode())
        right = sha(scenario_body("W0"))
        for name, body in {
            "another commitment": record(scenario_commitment=["c", other]),
            "the two changed over": record(
                scenario_plaintext=["s", sha(COMMITMENT)],
                scenario_commitment=["c", right],
            ),
            "the scenario absent": record(scenario_plaintext="absent"),
            "a sum alone": record(scenario_plaintext=right),
            "one value too many": record(scenario_plaintext=["s", right, SENTINEL]),
            "no commitment": json.dumps({"scenario_plaintext": ["s", right]}).encode(),
            "no object": b"[]",
            "no text": b"\xff",
            "a name twice": RECORD[:-1]
            + b', "scenario_plaintext": ["s", "'
            + right.encode()
            + b'"]}',
        }.items():
            with self.subTest(name):
                self.refused("world_scenario_differs", Steps(whole(record=body)))

    def test_a_record_by_another_way_is_no_record(self) -> None:
        outside = support.make_temp(self, "eii-world-record-")

        def linked(layout: Any) -> None:
            (outside / "linked").write_bytes(RECORD)
            (layout.vault / world.INPUT_RECORD).symlink_to(outside / "linked")

        def second_name(layout: Any) -> None:
            (outside / "second").write_bytes(RECORD)
            (layout.vault / world.INPUT_RECORD).hardlink_to(outside / "second")

        for meanwhile in (linked, second_name):
            with self.subTest(meanwhile.__name__):
                steps = Steps(whole(record=None))
                steps.meanwhile = meanwhile
                self.refused("world_input_record_missing", steps)

    def test_a_scenario_file_of_another_kind_is_refused(self) -> None:
        folder = self.scenario.parent
        link, pipe = folder / "link", folder / "pipe"
        empty, large = folder / "empty", folder / "large"
        link.symlink_to(self.scenario)
        os.mkfifo(pipe)
        empty.write_bytes(b"")
        large.write_bytes(b" " * (world.SCENARIO_LIMIT + 1))
        # A second name could be a file of the repository.
        committed = self.root / "committed"
        committed.write_bytes(scenario_body("W0"))
        second = folder / "second-name"
        second.hardlink_to(committed)
        below = folder / "below"
        below.symlink_to(folder)
        for path in (
            link,
            pipe,
            empty,
            large,
            second,
            below / "scenario.json",
            folder,
            folder / "absent",
        ):
            with self.subTest(path.name):
                self.refused(
                    "scenario_unreadable",
                    Steps(whole()),
                    handed=self.handed(scenario=path),
                )

    def test_the_setting_is_asked_for_last_and_its_name_has_one_form(self) -> None:
        """No refusal repeats what the setting holds, and no step gets it."""
        hidden = f"/{SENTINEL}/scenario"
        cases: tuple[tuple[dict[str, str], str], ...] = (
            ({}, "scenario_not_named"),
            ({world.SCENARIO_SETTING: ""}, "scenario_not_named"),
            ({world.SCENARIO_SETTING: SENTINEL}, "scenario_name_form"),
            ({world.SCENARIO_SETTING: hidden + "/../x"}, "scenario_name_form"),
            ({world.SCENARIO_SETTING: hidden + "\0"}, "scenario_name_form"),
            # No name of a file: its error would hold the whole text.
            ({world.SCENARIO_SETTING: hidden + "\ud800"}, "scenario_name_form"),
            ({world.SCENARIO_SETTING: hidden}, "scenario_unreadable"),
        )
        for environ, reason in cases:
            steps = Steps(whole())
            with self.subTest(reason, names=len(environ)):
                handed = self.handed(environ=environ)
                self.assertEqual(self.reason(steps, handed=handed), reason)
                self.assertEqual((steps.calls, self.left()), ([], []))

        class Asked(Mapping[str, str]):
            """Settings that note each time the one of the scenario is taken."""

            looks = 0

            def __init__(self, held: dict[str, str]) -> None:
                self.held = held

            def __getitem__(self, key: str) -> str:
                self.looks += key == world.SCENARIO_SETTING
                return self.held[key]

            def __iter__(self) -> Iterator[str]:
                return iter(self.held)

            def __len__(self) -> int:
                return len(self.held)

        named = {"SYN": SENTINEL, world.SCENARIO_SETTING: str(self.scenario)}
        settings = Asked(named)
        self.refused(
            "one_waits",
            Steps(whole()),
            handed=self.handed(environ=settings),
            conditions=lambda _root: ("one_waits",),
        )
        kept = (self.root / COMMITMENT_PATH).read_bytes()
        (self.root / COMMITMENT_PATH).write_bytes(b"{}")
        self.refused(
            "SPEC_CHANGED", Steps(whole()), handed=self.handed(environ=settings)
        )
        self.assertEqual(settings.looks, 0)
        (self.root / COMMITMENT_PATH).write_bytes(kept)
        steps = Steps(whole())
        self.build(steps, handed=self.handed(environ=settings))
        self.assertEqual(settings.looks, 1)
        self.assertEqual(steps.calls[0][1], {"SYN": SENTINEL})

    def in_real_memory(self) -> Path:
        """A folder of this test in the memory of the machine."""
        folder = Path(tempfile.mkdtemp(prefix="eii-world-test-", dir="/dev/shm"))
        self.addCleanup(shutil.rmtree, folder)
        return folder

    def opened_by(self, steps: Steps, **named: Any) -> tuple[str, list[object]]:
        """The word of a build, and every file that the command opened as a stream."""
        opened: list[object] = []

        def noted(what: Any, *given: Any, **how: Any) -> Any:
            opened.append(what)
            return open(what, *given, **how)

        with patch.object(world, "open", noted, create=True):
            return self.reason(steps, **named), opened

    def test_a_scenario_that_lies_on_a_disk_is_refused_unread(self) -> None:
        """Another device, and the same device with the real question to the kernel."""
        elsewhere = self.in_real_memory() / "scenario.json"
        elsewhere.write_bytes(scenario_body("W0"))
        self.assertNotEqual(elsewhere.stat().st_dev, self.memory.stat().st_dev)
        self.assertEqual(self.scenario.stat().st_dev, self.memory.stat().st_dev)
        cases = (
            ("another device", elsewhere, lambda _handle: True),
            ("one disk for both", self.scenario, closed_folder.lies_in_memory),
        )
        for name, scenario, asked in cases:
            steps = Steps(whole())
            with self.subTest(name), patch.object(world, "lies_in_memory", asked):
                word, opened = self.opened_by(
                    steps, handed=self.handed(scenario=scenario)
                )
                self.assertEqual(word, "scenario_not_in_memory")
                self.assertEqual((opened, steps.calls), ([], []))
                self.assertEqual(os.listdir(self.memory), [])

    def test_a_copy_that_would_lie_on_a_disk_is_refused_unwritten(self) -> None:
        """The scenario lies in memory, and the file of its copy says that it does not."""
        sizes: list[int] = []
        answers = [True, False]

        def asked(handle: int) -> bool:
            sizes.append(os.fstat(handle).st_size)
            return answers.pop(0)

        steps = Steps(whole())
        with patch.object(world, "lies_in_memory", asked):
            word, opened = self.opened_by(steps)
        self.assertEqual(word, "scenario_not_in_memory")
        self.assertEqual(sizes, [len(scenario_body("W0")), 0])
        # One stream: the read of the scenario. None was opened on the copy.
        self.assertEqual((len(opened), steps.calls), (1, []))
        self.assertEqual(os.listdir(self.memory), [])

    def test_a_whole_build_in_real_memory(self) -> None:
        """Nothing stands in here: the kernel is asked of both files."""
        memory = self.in_real_memory()
        scenario = memory / "scenario.json"
        scenario.write_bytes(scenario_body("W0"))
        steps = Steps(whole())
        with (
            patch.object(world, "MEMORY", memory),
            patch.object(world, "lies_in_memory", closed_folder.lies_in_memory),
        ):
            word, opened = self.opened_by(steps, handed=self.handed(scenario=scenario))
        self.assertEqual(word, "no refusal")
        self.assertEqual(steps.seen, [scenario_body("W0")] * 2)
        # The scenario, its copy written, and the copy read again at the end.
        self.assertEqual(len(opened), 3)
        self.assertEqual(os.listdir(memory), ["scenario.json"])

    def test_a_scenario_file_that_did_not_close_is_not_used(self) -> None:
        """A close that failed is no whole read, and it takes no earlier word away."""
        for in_memory, reason in (
            (True, "scenario_unreadable"),
            (False, "scenario_not_in_memory"),
        ):
            last: list[int] = []
            real = os.close

            def asked(handle: int, _last: Any = last, _so: bool = in_memory) -> bool:
                _last.append(handle)
                return _so

            def close(handle: int, _last: Any = last, _real: Any = real) -> None:
                _real(handle)
                if _last and handle == _last[0]:
                    _last.clear()
                    raise OSError(SENTINEL)

            steps = Steps(whole())
            with (
                self.subTest(reason),
                patch.object(world, "lies_in_memory", asked),
                patch.object(os, "close", close),
            ):
                self.assertEqual(self.reason(steps), reason)
                self.assertEqual(steps.calls, [])

    def test_a_scenario_inside_the_repository_is_refused(self) -> None:
        inside = self.root / "scenario.json"
        inside.write_bytes(scenario_body("W0"))
        away = self.scenario.parent / "way-in"
        away.symlink_to(inside)
        for path in (inside, away):
            with self.subTest(path.name):
                self.refused(
                    "scenario_inside_repository",
                    Steps(whole()),
                    handed=self.handed(scenario=path),
                )

    def test_the_word_of_a_step_is_the_reason_and_its_text_is_not(self) -> None:
        setup = sandbox_launch.SandboxSetupError(SENTINEL)
        private = world_inputs.WorldInputError("WORLD_INPUT_MEMBER")
        cases = (
            ("FIT_OUT_OF_TOLERANCE", "FIT_OUT_OF_TOLERANCE"),
            (private, "WORLD_INPUT_MEMBER"),
            (setup, "sandbox_setup_failed"),
            (ValueError(SENTINEL), "world_step_failed"),
            (7, "world_step_failed"),
            (SENTINEL, "world_step_failed"),
            ("WORLD_INPUT_MEMBER", "world_step_failed"),
            (world_inputs.WorldInputError(SENTINEL), "world_step_failed"),
            (world_inputs.WorldInputError("passed"), "world_step_failed"),
            (world_inputs.WorldInputError("step_failed"), "world_step_failed"),
        )
        for number, (code, reason) in enumerate(cases):
            with self.subTest(number, reason=reason):
                self.refused(reason, Steps(whole(), code))

    def test_every_code_of_an_admission_is_on_its_list(self) -> None:
        """A new code of the two programs must be entered before it can be shown."""
        written = set()
        for name in ("world_inputs", "register_places"):
            text = (ROOT / "scripts" / f"{name}.py").read_text(encoding="utf-8")
            written |= set(re.findall(r'(?:_refuse\(|problem = )"([^"]+)"', text))
        self.assertEqual(written, world_inputs.ADMISSION_CODES)
        self.assertFalse(
            {"passed", *world_inputs.SECOND_STEP_CODES}
            & {code for code in written if code.startswith("WORLD_")}
        )

    def test_a_failed_or_missing_exact_check_stops_the_build(self) -> None:
        for check in sorted(EXACT_CHECKS):
            passed = dict.fromkeys(sorted(EXACT_CHECKS), True)
            with self.subTest(failed=check):
                body = report({**passed, check: False})
                self.refused("world_exact_check_failed", Steps(whole(report=body)))
            with self.subTest(missing=check):
                del passed[check]
                body = report(passed)
                self.refused("world_exact_check_missing", Steps(whole(report=body)))

    def test_a_failed_tolerance_check_does_not_stop_the_build(self) -> None:
        rows = {**dict.fromkeys(sorted(EXACT_CHECKS), True), "F7": False}
        self.assertTrue(self.build(Steps(whole(report=report(rows)))).is_dir())

    def test_a_build_without_its_papers_is_refused(self) -> None:
        twice = json.loads(report())
        twice["fit"]["checks"].append(twice["fit"]["checks"][0])
        cases = (
            ({"report": None}, "world_report_missing"),
            ({"page": None}, "world_report_missing"),
            ({"page": b""}, "world_report_missing"),
            ({"report": b"{"}, "world_report_unreadable"),
            ({"report": b"{}"}, "world_report_unreadable"),
            ({"report": json.dumps(twice).encode()}, "world_report_unreadable"),
            ({"report": report({"F1": "yes"})}, "world_report_unreadable"),
            ({"record": None}, "world_input_record_missing"),
        )
        for changed, reason in cases:
            with self.subTest(changed=changed):
                self.refused(reason, Steps(whole(**changed)))

    def test_the_same_inputs_do_not_write_over_a_world(self) -> None:
        made = self.build(Steps(whole()))
        (made / "kept").write_bytes(b"first")
        with self.assertRaises(Refusal) as caught:
            self.build(Steps(whole()))
        self.assertEqual(caught.exception.reason, "world_already_built")
        self.assertEqual(self.left(), [made.name])
        self.assertEqual((made / "kept").read_bytes(), b"first")

    def test_an_empty_folder_at_the_name_is_a_world_too(self) -> None:
        """A rename would take the place of an empty folder without a word."""
        name = hashlib.sha256(RECORD).hexdigest()
        (self.root / world.VAULTS / name).mkdir(parents=True)
        with self.assertRaises(Refusal) as caught:
            self.build(Steps(whole()))
        self.assertEqual(caught.exception.reason, "world_already_built")
        self.assertEqual(self.left(), [name])
        self.assertEqual(os.listdir(self.root / world.VAULTS / name), [])

    def test_a_refused_vault_goes_with_its_closed_folders(self) -> None:
        def closed(layout: Any) -> None:
            inner = layout.vault / "outer" / "inner"
            inner.mkdir(parents=True)
            (inner / "file").write_bytes(b"invented")
            inner.chmod(0)
            inner.parent.chmod(0)

        steps = Steps(whole(), "digest")
        steps.meanwhile = closed
        self.refused("digest", steps)

    def leftover(self) -> Path:
        folder = self.memory / ("eii-scenario-" + "0a" * 8)
        folder.mkdir(mode=0o700)
        (folder / "scenario.bin").write_bytes(scenario_body("W1"))
        return folder

    def test_what_a_killed_build_left_goes_before_anything_else(self) -> None:
        self.leftover()
        other = self.memory / "of-another-program"
        other.mkdir()

        def asked(_root: Path) -> tuple[str, ...]:
            self.assertEqual(os.listdir(self.memory), [other.name])
            return ("start_activity_map",)

        with self.assertRaises(Refusal) as caught:
            self.build(Steps(whole()), conditions=asked)
        self.assertEqual(caught.exception.reason, "start_activity_map")

    def test_a_leftover_that_stays_refuses_the_next_build(self) -> None:
        def no_conditions(_root: Path) -> tuple[str, ...]:
            raise AssertionError("the conditions were asked")

        def reason() -> str:
            with self.assertRaises(Refusal) as caught:
                self.build(Steps(whole()), conditions=no_conditions)
            self.assertNotIn(SENTINEL, str(caught.exception))
            return caught.exception.reason

        folder = self.leftover()
        for call in ("unlink", "rmdir", "listdir"):
            stuck, real = (folder.name, world.COPY_NAME), getattr(os, call)

            def refuse(
                what: Any,
                *given: Any,
                _real: Any = real,
                _not: Any = stuck,
                **named: Any,
            ) -> Any:
                # The listing of the memory itself goes on, that of the folder not.
                inside = type(what) is int and not any(
                    n.startswith(world.COPY_PREFIX) for n in _real(what)
                )
                if inside or (type(what) is str and what.startswith(_not)):
                    raise OSError(SENTINEL)
                return _real(what, *given, **named)

            before = len(os.listdir("/proc/self/fd"))
            with self.subTest(call), patch.object(os, call, refuse):
                self.assertEqual(reason(), "scenario_leftover")
            # No descriptor stays open, so the lock of the folder is free again.
            self.assertEqual(len(os.listdir("/proc/self/fd")), before)
            (folder,) = self.memory.iterdir()
            if call != "rmdir":
                self.assertEqual(len(os.listdir(folder)), 1)
            else:  # the file went, its empty folder stayed
                self.assertEqual(os.listdir(folder), [])
                (folder / world.COPY_NAME).write_bytes(b"invented")
        for left in folder.iterdir():
            left.unlink()
        folder.rmdir()
        folder.symlink_to(self.scenario.parent)
        self.assertEqual(reason(), "scenario_leftover")
        self.assertEqual(self.scenario.read_bytes(), scenario_body("W0"))

    def test_a_memory_that_cannot_be_listed_refuses(self) -> None:
        """It cannot be opened at all, or it is open and its list fails."""
        folder, real = self.leftover(), os.listdir
        self.memory.chmod(0o300)
        try:
            self.assertEqual(self.reason(), "scenario_leftover")
        finally:
            self.memory.chmod(0o700)

        def fails(what: Any) -> list[str]:
            names = real(what)
            if folder.name in names:
                raise OSError(SENTINEL)
            return names

        with patch.object(os, "listdir", fails):
            self.assertEqual(self.reason(), "scenario_leftover")
        self.assertTrue(folder.is_dir())

    def test_a_folder_with_another_file_is_not_emptied(self) -> None:
        folder = self.leftover()
        (folder / "of-somebody-else").write_bytes(b"kept")
        with self.assertRaises(Refusal) as caught:
            self.build(Steps(whole()), conditions=lambda _root: ("asked",))
        self.assertEqual(caught.exception.reason, "scenario_leftover")
        self.assertEqual(len(os.listdir(folder)), 2)

    def test_something_else_under_the_name_of_our_file_is_not_touched(self) -> None:
        outside = self.scenario.parent

        def folder_of_another(place: Path) -> Path:
            place.mkdir()
            (place / "of-somebody-else").write_bytes(b"kept")
            return place / "of-somebody-else"

        def second_name(place: Path) -> Path:
            (outside / "of-somebody-else").write_bytes(b"kept")
            place.hardlink_to(outside / "of-somebody-else")
            return place

        def link(place: Path) -> Path:
            place.symlink_to(outside / "of-somebody-else")
            return place

        for make in (folder_of_another, second_name, link):
            folder = self.leftover()
            (folder / "scenario.bin").unlink()
            kept = make(folder / "scenario.bin")
            with self.subTest(make.__name__):
                with self.assertRaises(Refusal) as caught:
                    self.build(Steps(whole()), conditions=lambda _root: ("asked",))
                self.assertEqual(caught.exception.reason, "scenario_leftover")
                self.assertTrue(kept.exists(), "the thing of somebody else is gone")
                self.assertEqual(kept.read_bytes(), b"kept")
            shutil.rmtree(folder, ignore_errors=True)

    def test_a_leftover_that_got_a_second_name_meanwhile_is_named(self) -> None:
        folder, real = self.leftover(), os.unlink
        other = self.memory / "elsewhere"

        def unlink(what: Any, **named: Any) -> None:
            if str(what).startswith(world.COPY_NAME):
                other.hardlink_to(folder / what)
            real(what, **named)

        with (
            patch.object(os, "unlink", unlink),
            self.assertRaises(Refusal) as caught,
        ):
            self.build(Steps(whole()), conditions=lambda _root: ("asked",))
        self.assertEqual(caught.exception.reason, "scenario_leftover")
        self.assertTrue(other.is_file())

    def test_a_scenario_that_left_its_folder_is_empty_and_named(self) -> None:
        elsewhere = self.memory / "elsewhere"
        cases: tuple[tuple[str, Callable[[Path], object]], ...] = (
            ("moved", lambda held: held.rename(elsewhere)),
            ("second name", lambda held: elsewhere.hardlink_to(held)),
        )
        for name, leave in cases:
            for code in ("digest", "passed"):
                steps = Steps(whole(), code)

                def gone(layout: Any, _leave: Callable[[Path], object] = leave) -> None:
                    _leave(layout.scenario)

                steps.meanwhile = gone
                with self.subTest(name, code=code), self.assertRaises(Refusal) as got:
                    self.build(steps)
                self.assertEqual(got.exception.reason, "scenario_cleanup_failed")
                self.assertEqual(elsewhere.read_bytes(), b"")
                self.assertEqual(os.listdir(self.memory), ["elsewhere"])
                self.assertEqual(self.left(), [])
                elsewhere.unlink()

    def test_a_copy_that_was_moved_away_is_emptied_and_named(self) -> None:
        moved = self.memory / "elsewhere"

        def move(layout: Any) -> None:
            layout.scenario.parent.rename(moved)

        steps = Steps(whole(), "digest")
        steps.meanwhile = move
        with self.assertRaises(Refusal) as caught:
            self.build(steps)
        self.assertEqual(caught.exception.reason, "scenario_cleanup_failed")
        self.assertEqual(os.listdir(moved), [])

    def reason(self, steps: Steps | None = None, **named: Any) -> str:
        """The word of a refused build; a build that is not refused has none."""
        try:
            self.build(steps or Steps(whole()), **named)
        except Refusal as error:
            self.assertNotIn(SENTINEL, str(error))
            return error.reason
        except (OSError, NotImplementedError, ValueError):
            return "an error without a word"
        return "no refusal"

    def reason_in_a_caller(self) -> str:
        """The same while the caller is handling an error of its own."""
        try:
            raise ValueError("of the caller")
        except ValueError:
            return self.reason()

    def test_another_thing_at_a_name_is_not_removed_and_ours_is_emptied(self) -> None:
        """Each name of both closed folders is exchanged while the steps run."""

        def exchange(path: Path) -> Path:
            path.rename(path.with_name("true-" + path.name))
            path.mkdir()
            (path / "of-somebody-else").write_bytes(b"kept")
            return path

        scenario, vault = "scenario_cleanup_failed", "vault_cleanup_failed"
        cases: tuple[tuple[str, Callable[[Any], Path], str], ...] = (
            ("the file", lambda held: held.scenario, scenario),
            ("its folder", lambda held: held.scenario.parent, scenario),
            ("the vault", lambda held: held.vault, vault),
            ("its folder above", lambda held: held.vault.parent, vault),
        )
        for name, which, word in cases:
            changed: list[Path] = []

            def steps(*given: Any, _which: Any = which, _to: Any = changed, **_: Any):  # type: ignore[no-untyped-def]
                (given[2].vault / "private").write_bytes(b"private")
                _to.append(exchange(_which(given[2])))
                return SimpleNamespace(code="digest")

            with self.subTest(name):
                self.assertEqual(self.reason(steps), word)  # type: ignore[arg-type]
                (other,) = changed
                self.assertTrue(other.is_dir(), "it lost its name")
                self.assertEqual((other / "of-somebody-else").read_bytes(), b"kept")
                true = other.with_name("true-" + other.name)
                held = [f.read_bytes() for f in (true, *true.rglob("*")) if f.is_file()]
                self.assertEqual(b"".join(held), b"")
            for folder in (self.memory, self.root / world.VAULTS):
                shutil.rmtree(folder)
                folder.mkdir()

    def moves(self, when: str, act: Callable[[int, str], None]) -> Any:
        """The real move, with one act of another program right before ``when``."""
        real = closed_folder.move

        def move(source: int, name: str, goal: int, new: str) -> None:
            if (when == "last name") == (source != goal) and not done:
                done.append(name)
                act(source, name)
            real(source, name, goal, new)

        done: list[str] = []
        return patch.object(closed_folder, "move", move)

    def test_only_the_folder_that_was_filled_gets_the_name_of_a_world(self) -> None:
        """Exchanged before it is set aside, or between that and its last name."""
        name = hashlib.sha256(RECORD).hexdigest()
        vaults = self.root / world.VAULTS

        def another(folder: int, entry: str) -> None:
            """A whole copy takes the place: its files alone tell nothing."""
            place = Path(os.readlink(f"/proc/self/fd/{folder}"))
            (place / entry).rename(place / "true")
            shutil.copytree(place / "true", place / entry)

        def emptied() -> None:
            (true,) = vaults.glob("*/true")
            self.assertEqual(os.listdir(true), [], "the true vault was not emptied")

        names = world._build_id

        def before(held: int, *bodies: bytes) -> str:
            made = names(held, *bodies)
            vault = Path(os.readlink(f"/proc/self/fd/{held}"))
            vault.rename(vault.with_name("true"))
            shutil.copytree(vault.with_name("true"), vault)
            return made

        named: list[str] = []
        real = closed_folder.move

        def noted(source: int, old: str, goal: int, new: str) -> None:
            named.append(new)
            real(source, old, goal, new)

        def rollback_fails(source: int, old: str, goal: int, new: str) -> None:
            if source != goal and old == name:
                raise OSError(SENTINEL)
            if source != goal:
                another(source, old)
            real(source, old, goal, new)

        with (
            patch.object(world, "_build_id", before),
            patch.object(closed_folder, "move", noted),
        ):
            self.assertEqual(self.reason(), "vault_cleanup_failed")
        self.assertNotIn(name, named, "a wrong folder had the name of a world")
        emptied()
        shutil.rmtree(vaults)
        with self.moves("last name", another):
            self.assertEqual(self.reason(), "vault_cleanup_failed")
        self.assertNotIn(name, self.left())
        emptied()
        shutil.rmtree(vaults)
        before_it = len(os.listdir("/proc/self/fd"))
        with patch.object(closed_folder, "move", rollback_fails):
            # The true vault has another name now, so its own clean-up fails too.
            word = self.reason()
        self.assertEqual(word, "world_name_holds_another_and_vault_stays")
        self.assertEqual(len(os.listdir("/proc/self/fd")), before_it)
        self.assertEqual(held_file(vaults / name, world.INPUT_RECORD), RECORD)
        emptied()

    def test_a_foreign_world_has_its_own_word_when_the_vault_went(self) -> None:
        def foreign(_own: Any, _target: str) -> None:
            raise Refusal(closed_folder.FOREIGN, 1)

        with patch.object(closed_folder.Closed, "publish", foreign):
            self.assertEqual(self.reason(), "world_name_holds_another")
        self.assertEqual(self.left(), [])

    def test_a_world_stands_when_its_empty_closed_folder_stays(self) -> None:
        """It holds nothing, so its stay does not take the world back."""
        real = os.rmdir

        def rmdir(name: Any, **named: Any) -> None:
            if str(name).startswith(world.VAULT_PREFIX):
                raise OSError(SENTINEL)
            real(name, **named)

        with patch.object(os, "rmdir", rmdir):
            self.assertEqual(self.reason(), "no refusal")
        name = hashlib.sha256(RECORD).hexdigest()
        (left,) = (n for n in self.left() if n != name)
        self.assertIn(name, self.left())
        self.assertEqual(os.listdir(self.root / world.VAULTS / left), [])

    def test_nothing_that_came_to_the_last_name_is_replaced(self) -> None:
        """An empty folder there would be lost by a plain rename without a word."""
        name = hashlib.sha256(RECORD).hexdigest()
        place = self.root / world.VAULTS / name

        def comes(_folder: int, _entry: str) -> None:
            place.mkdir()

        with self.moves("last name", comes):
            self.assertEqual(self.reason(), "world_already_built")
        self.assertEqual((self.left(), os.listdir(place)), ([name], []))

    def test_a_name_that_is_exchanged_at_the_last_moment_is_given_back(self) -> None:
        """The leftover was looked at, then somebody else put a file at its name."""
        folder = self.leftover()
        away = self.memory / "true"

        def another(_folder: int, entry: str) -> None:
            (folder / entry).rename(away)
            (folder / entry).write_bytes(b"kept")

        with self.moves("aside", another):
            self.assertEqual(self.reason(), "scenario_leftover")
        held = [f.read_bytes() for f in folder.iterdir()]
        self.assertEqual(held, [b"kept"], "the file of somebody else")
        self.assertEqual(os.listdir(folder), [world.COPY_NAME])
        self.assertTrue(away.is_file())

    def test_a_leftover_that_was_already_set_aside_goes_too(self) -> None:
        folder = self.leftover()
        (folder / world.COPY_NAME).rename(folder / (world.COPY_NAME + "." + "0a" * 16))
        self.assertEqual(self.reason(), "no refusal")
        self.assertEqual(os.listdir(self.memory), [])

    def test_a_folder_that_cannot_be_opened_is_named_and_not_removed(self) -> None:
        """Its name alone does not say that it is the one that was made."""
        real = closed_folder._open_folder
        for entry, word, folder in (
            (world.COPY_PREFIX, "scenario_cleanup_failed", self.memory),
            (world.VAULT_PREFIX, "vault_cleanup_failed", self.root / world.VAULTS),
        ):

            def closed(name: str, above: int, _entry: str = entry) -> int:
                if name.startswith(_entry):
                    raise OSError(SENTINEL)
                return real(name, above)

            with (
                self.subTest(entry),
                patch.object(closed_folder, "_open_folder", closed),
            ):
                self.assertEqual(self.reason(), word)
                (left,) = (n for n in os.listdir(folder) if n.startswith(entry))
                self.assertEqual(os.listdir(folder / left), [])
                shutil.rmtree(folder)
                folder.mkdir()

    def test_an_opened_folder_that_is_not_ours_and_empty_is_not_used(self) -> None:
        """Another folder stood at the name between its making and its opening.

        It is not ours, so it stays as it is, and so does what it holds.
        """
        real = closed_folder._open_folder

        def full(path: Path) -> None:
            (path / "of-somebody-else").write_bytes(b"kept")

        before = len(os.listdir("/proc/self/fd"))
        vaults = self.root / world.VAULTS
        for start, where, word in (
            (world.COPY_PREFIX, self.memory, "scenario_cleanup_failed"),
            (world.VAULT_PREFIX, vaults, "vault_cleanup_failed"),
            ("vault", vaults, "vault_cleanup_failed"),
        ):
            for what, change in (
                ("full", full),
                ("open to all", lambda p: p.chmod(0o755)),
            ):
                found: list[Path] = []

                def exchanged(
                    name: str,
                    above: int,
                    _start: str = start,
                    _change: Any = change,
                    _found: list[Path] = found,
                ) -> int:
                    if name.startswith(_start):
                        place = Path(os.readlink(f"/proc/self/fd/{above}")) / name
                        _change(place)
                        _found.append(place)
                    return real(name, above)

                steps = Steps(whole())
                with (
                    self.subTest(what, at=start),
                    patch.object(closed_folder, "_open_folder", exchanged),
                ):
                    self.assertEqual(self.reason(steps), word)
                    self.assertEqual(steps.calls, [], "the steps ran on it")
                    (place,) = found
                    self.assertTrue(place.is_dir(), "it was removed")
                    held = [f.read_bytes() for f in place.iterdir()]
                    self.assertEqual(held, [b"kept"] if what == "full" else [])
                    self.assertEqual(len(os.listdir("/proc/self/fd")), before)
                for folder in (where, self.memory):
                    shutil.rmtree(folder)
                    folder.mkdir()

    def test_a_vault_that_a_step_opened_to_others_is_no_world(self) -> None:
        """Its papers are good, but at its last name anybody could read it."""
        name = hashlib.sha256(RECORD).hexdigest()
        for mode in (0o755, 0o710, 0o701, 0o770):
            steps = Steps(whole())

            def opened(layout: Any, _mode: int = mode) -> None:
                layout.vault.chmod(_mode)

            steps.meanwhile = opened
            with self.subTest(oct(mode)):
                self.assertEqual(self.reason(steps), "world_not_published")
                self.assertNotIn(name, self.left())
                self.assertEqual(self.left(), [])

    def test_a_vault_whose_rights_cannot_be_asked_is_no_world(self) -> None:
        real, asked = closed_folder._only_ours, [0]

        def fails(handle: int) -> bool:
            asked[0] += 1
            if asked[0] == 4:  # both closed folders, the vault, then the last look
                raise OSError(SENTINEL)
            return real(handle)

        with patch.object(closed_folder, "_only_ours", fails):
            self.assertEqual(self.reason(), "world_not_published")
        self.assertEqual((asked[0], self.left()), (4, []))

    def test_no_build_where_another_user_could_exchange_a_name(self) -> None:
        """The folder of the vaults or one above it is open to others."""
        vaults = self.root / world.VAULTS
        vaults.mkdir(parents=True)
        for folder in (vaults, vaults.parent, self.root, self.memory):
            for mode, word in (
                (0o770, "private_folder_failed"),
                (0o707, "private_folder_failed"),
                (0o1777, "no refusal"),
            ):
                steps = Steps(whole())
                before = folder.stat().st_mode & 0o7777
                folder.chmod(mode)
                try:
                    with self.subTest(folder.name, mode=oct(mode)):
                        self.assertEqual(self.reason(steps), word)
                        self.assertEqual(bool(steps.calls), word == "no refusal")
                        self.assertEqual(os.listdir(self.memory), [])
                finally:
                    folder.chmod(before)
                shutil.rmtree(vaults)
                vaults.mkdir()

    def test_a_folder_of_another_user_above_is_refused(self) -> None:
        """No second user is here: the kernel's answer about one folder is changed."""
        real, which = os.fstat, os.stat(self.root.parent).st_ino

        def fstat(handle: int) -> Any:
            info = real(handle)
            if info.st_ino != which:
                return info
            return SimpleNamespace(
                st_uid=os.getuid() + 1,
                st_mode=info.st_mode,
                st_ino=info.st_ino,
                st_dev=info.st_dev,
            )

        steps = Steps(whole())
        with patch.object(os, "fstat", fstat):
            self.assertEqual(self.reason(steps), "private_folder_failed")
        self.assertEqual(steps.calls, [])

    def test_a_lock_that_cannot_be_asked_has_a_word(self) -> None:
        before = len(os.listdir("/proc/self/fd"))
        with patch.object(fcntl, "flock", side_effect=OSError(SENTINEL)):
            self.assertEqual(self.reason(), "private_folder_failed")
        self.assertEqual(len(os.listdir("/proc/self/fd")), before)

    def test_a_leftover_that_is_open_to_others_stays(self) -> None:
        for filled in (True, False):
            folder = self.leftover()
            if not filled:
                (folder / world.COPY_NAME).unlink()
            folder.chmod(0o755)
            with self.subTest(filled=filled):
                self.assertEqual(self.reason(), "scenario_leftover")
                self.assertTrue(folder.is_dir(), "it was removed")
                self.assertEqual(len(os.listdir(folder)), int(filled))
            shutil.rmtree(folder, ignore_errors=True)

    def test_a_close_that_failed_deep_in_the_vault_is_named(self) -> None:
        def deep(layout: Any) -> None:
            (layout.vault / "outer" / "inner").mkdir(parents=True)

        steps = Steps(whole(), "digest")
        steps.meanwhile = deep
        with self.closes(lambda seen: seen.endswith("/outer")):
            self.assertEqual(self.reason(steps), "vault_cleanup_failed")
        self.assertEqual(self.left(), [], "the clean-up stopped")

    def step_leftover(self, token: str = "0b" * 8) -> Path:
        """What a first step that was killed can leave, its rights taken off."""
        folder = self.temporary / (world_inputs.STEP_PREFIX + token)
        written = folder / world_inputs.STEP_INSIDE
        (written / "deeper").mkdir(parents=True)
        (written / "deeper" / "copied").write_bytes(scenario_body("W1"))
        folder.chmod(0o700)
        written.chmod(0)
        return folder

    def test_what_a_killed_first_step_left_goes_before_anything_else(self) -> None:
        self.step_leftover()
        other = self.temporary / "of-another-program"
        other.mkdir()
        before = len(os.listdir("/proc/self/fd"))

        def asked(_root: Path) -> tuple[str, ...]:
            self.assertEqual(os.listdir(self.temporary), [other.name])
            return ("start_activity_map",)

        with self.assertRaises(Refusal) as caught:
            world.build_world(self.root, self.handed(), conditions=asked)
        self.assertEqual(caught.exception.reason, "start_activity_map")
        self.assertEqual(len(os.listdir("/proc/self/fd")), before)

    def test_what_is_not_a_leftover_of_the_first_step_stays(self) -> None:
        def open_to_others(folder: Path) -> None:
            folder.chmod(0o755)

        def one_more(folder: Path) -> None:
            (folder / "more").write_bytes(b"")

        def a_file(folder: Path) -> None:
            written = folder / world_inputs.STEP_INSIDE
            written.chmod(0o700)
            written.rename(self.memory / "away")
            written.write_bytes(b"")

        def a_link(folder: Path) -> None:
            written = folder / world_inputs.STEP_INSIDE
            written.chmod(0o700)
            written.rename(self.memory / "away")
            written.symlink_to(self.memory / "away")

        def another_name(folder: Path) -> None:
            folder.rename(folder.with_name(folder.name + "x"))

        for change in (open_to_others, one_more, a_file, a_link, another_name):
            folder = self.step_leftover()
            change(folder)
            before = sorted(os.listdir(self.temporary))
            with self.subTest(change.__name__):
                self.assertEqual(self.reason(), "scenario_leftover")
                self.assertEqual(sorted(os.listdir(self.temporary)), before)
            for place in (self.temporary, self.memory):
                for found in place.iterdir():
                    for part in (found / world_inputs.STEP_INSIDE, found):
                        if part.is_dir() and not part.is_symlink():
                            part.chmod(0o700)
                    shutil.rmtree(found)

    def test_a_temporary_place_that_cannot_be_read_has_a_word(self) -> None:
        with patch.object(tempfile, "tempdir", str(self.temporary / "gone")):
            self.assertEqual(self.reason(), "scenario_leftover")

    def test_a_vault_that_cannot_be_identified_has_a_word(self) -> None:
        steps = Steps(whole())
        fails = patch.object(
            sandbox_launch, "folder_identity", side_effect=OSError(SENTINEL)
        )
        with fails:
            self.assertEqual(self.reason(steps), "world_step_failed")
        self.assertEqual((steps.calls, self.left()), ([], []))

    def test_a_root_that_cannot_be_asked_leaves_nothing_open(self) -> None:
        before, real = len(os.listdir("/proc/self/fd")), os.stat

        def fails(path: Any, *args: Any, **kwargs: Any) -> os.stat_result:
            if path == "/":
                raise OSError(SENTINEL)
            return real(path, *args, **kwargs)

        with patch.object(os, "stat", fails):
            self.assertEqual(self.reason(), "private_folder_failed")
        self.assertEqual(len(os.listdir("/proc/self/fd")), before)

    def test_the_steps_are_told_which_folder_is_held(self) -> None:
        """So the launcher can refuse another one before it binds anything."""
        vaults = self.root / world.VAULTS

        def launcher(layout: Any) -> None:
            path = layout.vault
            held = os.stat(path)
            self.assertEqual(layout.vault_identity, (held.st_dev, held.st_ino))
            path.parent.rename(path.parent.with_name("true"))
            path.mkdir(parents=True)
            descriptor = os.open(path, os.O_RDONLY)
            other = sandbox_launch.folder_identity(descriptor)
            os.close(descriptor)
            self.assertNotEqual(layout.vault_identity, other)
            raise sandbox_launch.SandboxError("another folder")

        steps = Steps(whole())
        steps.meanwhile = launcher
        self.assertEqual(self.reason(steps), "vault_cleanup_failed")
        self.assertEqual([p for p in vaults.rglob("*") if p.is_file()], [])

    def test_the_papers_are_those_of_the_folder_that_is_published(self) -> None:
        """The steps fill another folder, and its papers are good ones."""
        name = hashlib.sha256(RECORD).hexdigest()

        def outer(layout: Any) -> None:
            folder = layout.vault.parent
            folder.rename(folder.with_name("true"))
            layout.vault.mkdir(parents=True)

        def inner(layout: Any) -> None:
            layout.vault.rename(layout.vault.with_name("true"))
            layout.vault.mkdir()

        for exchange in (outer, inner):
            steps = Steps(whole())
            steps.meanwhile = exchange
            with self.subTest(exchange.__name__):
                self.assertEqual(self.reason(steps), "vault_cleanup_failed")
                self.assertNotIn(name, self.left())
            shutil.rmtree(self.root / world.VAULTS)

    def test_each_descriptor_closes_and_each_failure_counts(self) -> None:
        """One call of the clean-up fails; the others still do their work."""
        before = len(os.listdir("/proc/self/fd"))
        for call in ("close", "fstat", "ftruncate"):
            real, armed = getattr(os, call), [False]

            def fails(
                handle: int,
                *given: Any,
                _r: Any = real,
                _a: Any = armed,
                _call: str = call,
            ) -> Any:
                seen = os.readlink(f"/proc/self/fd/{handle}")
                if _a[0] and world.COPY_NAME in seen:
                    if _call == "close":
                        _r(handle)
                    raise OSError(SENTINEL)
                return _r(handle, *given)

            steps = Steps(whole(), "digest")

            def arm(_held: Any, _armed: Any = armed) -> None:
                _armed[0] = True

            with self.subTest(call):
                end = closed_folder.Closed.end

                def ending(own: Any, _armed: Any = armed, _end: Any = end) -> Any:
                    _armed[0] = own.inside.startswith(world.COPY_NAME)
                    try:
                        return _end(own)
                    finally:
                        _armed[0] = False

                with (
                    patch.object(closed_folder.Closed, "end", ending),
                    patch.object(os, call, fails),
                ):
                    # All of it is gone behind a close: the step keeps its word.
                    word = "digest" if call == "close" else "scenario_cleanup_failed"
                    self.assertEqual(self.reason(steps), word)
                self.assertEqual(len(os.listdir("/proc/self/fd")), before)
                self.assertEqual(self.left(), [], "the vault stayed")
            shutil.rmtree(self.memory)
            self.memory.mkdir()

    def test_a_name_that_cannot_be_made_leaves_nothing_open(self) -> None:
        """No source of randomness: at the start, for the copy, for the vault."""
        before = len(os.listdir("/proc/self/fd"))
        real, asked = secrets.token_hex, [0]
        # Names: the vault folder, the copy's folder, then four set aside.
        for error in (OSError(SENTINEL), NotImplementedError(SENTINEL)):
            for which, word in (
                (1, "private_folder_failed"),
                (2, "private_folder_failed"),
                (3, "scenario_cleanup_failed"),
                (4, "scenario_cleanup_failed"),
                (5, "vault_cleanup_failed"),
                (6, "vault_cleanup_failed"),
            ):
                asked[0] = 0

                def fails(size: int, _which: int = which, _error: Any = error) -> str:
                    asked[0] += 1
                    if asked[0] == _which:
                        raise _error
                    return str(real(size))

                with (
                    self.subTest(which, error=type(error).__name__),
                    patch.object(secrets, "token_hex", fails),
                ):
                    self.assertEqual(self.reason(Steps(whole(), "digest")), word)
                    self.assertEqual(len(os.listdir("/proc/self/fd")), before)
                for folder in (self.memory, self.root / world.VAULTS):
                    shutil.rmtree(folder)
                    folder.mkdir()

    def closes(self, which: Callable[[str], bool]) -> Any:
        """Each close of such a thing works and then says that it failed."""
        real = os.close

        def close(handle: int) -> None:
            seen = os.readlink(f"/proc/self/fd/{handle}")
            self.closing = handle
            real(handle)
            if which(seen):
                raise OSError(SENTINEL)

        return patch.object(os, "close", close)

    def test_a_close_that_failed_has_a_word_everywhere(self) -> None:
        before = len(os.listdir("/proc/self/fd"))
        name = hashlib.sha256(RECORD).hexdigest()
        folder = self.leftover()
        cases: tuple[tuple[str, Callable[[str], bool]], ...] = (
            ("the file of a leftover", lambda seen: world.COPY_NAME in seen),
            ("its folder", lambda seen: seen.startswith(f"{folder}.")),
        )
        for what, which in cases:
            with self.subTest(what), self.closes(which):
                self.assertEqual(self.reason(), "scenario_leftover")
                self.assertEqual(os.listdir(self.memory), [])
            folder = self.leftover()
        shutil.rmtree(folder)
        with (
            self.subTest("a world that stands"),
            self.closes(lambda seen: seen.endswith("/" + name)),
        ):
            self.assertEqual(self.reason(), "vault_cleanup_failed")
            self.assertEqual(self.left(), [name])
        shutil.rmtree(self.root / world.VAULTS)
        locked: list[int] = []
        flock = fcntl.flock

        def lock(handle: int, how: int) -> None:
            flock(handle, how)
            locked.append(handle)

        def of_the_lock(_seen: str) -> bool:
            return self.closing in locked

        for how, reason in (("plain", self.reason), ("other", self.reason_in_a_caller)):
            locked.clear()
            with (
                self.subTest("the lock", caller=how),
                patch.object(fcntl, "flock", lock),
                self.closes(of_the_lock),
            ):
                self.assertEqual(reason(), "private_folder_failed")
                self.assertEqual((len(locked), self.left()), (1, [name]))
            shutil.rmtree(self.root / world.VAULTS)
        self.assertEqual(len(os.listdir("/proc/self/fd")), before)

    def test_no_byte_of_a_commitment_is_read_by_an_earlier_name(self) -> None:
        """An ordinary file of the tree that comes first is its second name."""
        path = self.root / COMMITMENT_PATH
        (self.root / "a-first").hardlink_to(path)
        git(self.root, "add", ".")
        git(self.root, "commit", "-q", "-m", "a second name")
        git(self.root, "commit", "-q", "--allow-empty", "-m", "the run")
        self.commit = git(self.root, "rev-parse", "HEAD").stdout.strip()
        self.assertEqual(os.stat(self.root / "a-first").st_nlink, 2)
        self.not_read(path)

    def test_no_byte_of_a_commitment_with_a_second_name_is_read(self) -> None:
        """From the first look at the tree to the end of the freeze."""
        path = self.root / COMMITMENT_PATH
        (self.scenario.parent / "second").hardlink_to(path)
        self.not_read(path)

    def not_read(self, path: Path) -> None:
        which, read_of = os.stat(path).st_ino, []
        real = os.read

        def read(handle: int, size: int) -> bytes:
            read_of.append(os.fstat(handle).st_ino)
            return real(handle, size)

        with patch.object(os, "read", read):
            self.assertEqual(self.reason(), "SPEC_CHANGED")
        self.assertNotIn(which, read_of)

    def test_a_record_that_only_looks_right_is_refused(self) -> None:
        """Two keys unpack like two values, and so do two letters."""
        for field, body in (
            ("scenario_plaintext", scenario_body("W0")),
            ("scenario_commitment", COMMITMENT),
        ):
            for name, value in (
                ("two keys", {"place": "x", sha(body): "y"}),
                ("a place that is no text", [1, sha(body)]),
                ("three values", ["place", sha(body), sha(body)]),
            ):
                with self.subTest(field + ", " + name):
                    wrong = record(**{field: value})
                    self.refused("world_scenario_differs", Steps(whole(record=wrong)))

    def test_a_leftover_without_our_exact_name_stays(self) -> None:
        """Nobody can show that this program made it, so it is not removed."""
        token = world.COPY_PREFIX + "0a" * 8
        for folder_name, file_name in (
            (world.COPY_PREFIX + "killed", world.COPY_NAME),
            (token + ".bak", world.COPY_NAME),
            (token, world.COPY_NAME + ".bak"),
            (token, world.COPY_NAME + "." + "0a" * 15),
        ):
            folder = self.memory / folder_name
            folder.mkdir(mode=0o700)
            (folder / file_name).write_bytes(b"kept")
            with self.subTest(folder_name, file=file_name):
                self.assertEqual(self.reason(), "scenario_leftover")
                self.assertTrue((folder / file_name).is_file(), "it was removed")
                self.assertEqual((folder / file_name).read_bytes(), b"kept")
            shutil.rmtree(folder, ignore_errors=True)

    def test_two_builds_never_meet_while_a_folder_is_made(self) -> None:
        """The second one comes when the folder stands and nothing is in it yet."""
        real = closed_folder._open_folder
        seen: list[str] = []

        def meets(name: str, above: int) -> int:
            if not seen and name.startswith(world.COPY_PREFIX):
                seen.append("")
                seen[0] = self.reason()
                self.assertTrue((self.memory / name).is_dir(), "it was removed")
            return real(name, above)

        with patch.object(closed_folder, "_open_folder", meets):
            self.assertEqual(self.reason(), "no refusal")
        self.assertEqual(seen, ["world_build_running"])

    def test_a_second_build_leaves_the_copy_of_a_running_one(self) -> None:
        seen: list[object] = []

        def another(layout: Any) -> None:
            try:
                seen.append(self.build(Steps(whole())))
            except Refusal as error:
                seen.append(error.reason)
            seen.append(layout.scenario.is_file())

        steps = Steps(whole())
        steps.meanwhile = another
        try:
            seen.append(self.build(steps).is_dir())
        except Refusal as error:
            seen.append(error.reason)
        self.assertEqual(seen, ["world_build_running", True, True])

    def test_a_folder_that_cannot_be_removed_is_named(self) -> None:
        real = closed_folder.Closed._empty
        asked: list[object] = []

        def stuck(which: tuple[int, ...]) -> Callable[[Any], None]:
            def empty(own: Any) -> None:
                asked.append(own)
                if len(asked) in which:
                    raise OSError(SENTINEL)
                real(own)

            return empty

        # The copy in memory is removed first, then the vault.
        cases = (
            ((1,), "scenario_cleanup_failed"),
            ((2,), "vault_cleanup_failed"),
            ((1, 2), "scenario_and_vault_cleanup_failed"),
        )
        for which, reason in cases:
            asked.clear()
            with (
                self.subTest(reason),
                patch.object(closed_folder.Closed, "_empty", stuck(which)),
            ):
                self.assertEqual(self.reason(Steps(whole(), "digest")), reason)
            # A file that stays in memory holds nothing any more.
            for left in self.memory.glob("*/*"):
                self.assertEqual(left.read_bytes(), b"")

    def first_step(
        self, ends: Callable[[Path], object], stays: tuple[str, ...] = ()
    ) -> str:
        """The word of a build whose first step does this, by the real way of it.

        Only the launcher is replaced. What is named in ``stays`` is not removed.
        """
        (self.set / sandbox_profiles.WORLD_DECLARATION_NAME).write_text("{}\n")
        handed = self.handed(
            environ={
                sandbox_profiles.WORLD_SETTING: str(self.set),
                world.SCENARIO_SETTING: str(self.scenario),
            }
        )

        def launcher(_name: str, layout: Any, *_given: Any, **_named: Any) -> Any:
            (layout.vault / "private").write_bytes(b"private")
            ends(layout.vault)
            return sandbox_launch.SandboxResult(0, "", "")

        real = closed_folder.Closed._empty

        def empty(own: Any) -> None:
            if own.inside in stays:
                raise OSError(SENTINEL)
            real(own)

        with (
            patch.object(sandbox_launch, "run_in_sandbox", launcher),
            patch.object(closed_folder.Closed, "_empty", empty),
        ):
            try:
                world.build_world(self.root, handed, conditions=lambda _root: ())
            except Refusal as error:
                self.assertNotIn(SENTINEL, str(error))
                return error.reason
        return "no refusal"

    def test_a_step_folder_that_stays_has_its_word_behind_each_refusal(self) -> None:
        """It can hold private bytes, so no refusal of the step may hide it."""

        def refuses(error: Exception) -> Callable[[Path], object]:
            def ends(_folder: Path) -> None:
                raise error

            return ends

        step, copy, vault = world_inputs.STEP_INSIDE, world.COPY_NAME, "vault"
        sandbox = refuses(sandbox_launch.SandboxError(SENTINEL))
        cases: tuple[tuple[Callable[[Path], object], tuple[str, ...], str], ...] = (
            (sandbox, (), "sandbox_enforcement_failed"),
            (sandbox, (step,), "step_cleanup_failed"),
            (
                refuses(sandbox_launch.SandboxTimeout(SENTINEL)),
                (step,),
                "step_cleanup_failed",
            ),
            (lambda _folder: None, (step,), "step_cleanup_failed"),
            (sandbox, (step, copy), "step_and_scenario_cleanup_failed"),
            (sandbox, (step, vault), "step_and_vault_cleanup_failed"),
            (
                sandbox,
                (step, copy, vault),
                "step_and_scenario_and_vault_cleanup_failed",
            ),
        )
        for ends, stays, word in cases:
            with self.subTest(word, stays=stays):
                self.assertEqual(self.first_step(ends, stays), word)
                left = [
                    path.read_bytes()
                    for path in self.temporary.glob("*/*/*")
                    if path.is_file()
                ]
                self.assertEqual(left, [b"private"] if step in stays else [])
            for folder in (self.temporary, self.memory, self.root / world.VAULTS):
                shutil.rmtree(folder)
                folder.mkdir()

    def test_a_step_folder_that_was_not_made_has_another_word(self) -> None:
        real = secrets.token_hex
        asked = [0]

        def fails(size: int) -> str:
            asked[0] += 1
            if asked[0] == 3:  # after the vault's folder and the copy's
                raise OSError(SENTINEL)
            return str(real(size))

        started: list[object] = []
        with patch.object(secrets, "token_hex", fails):
            word = self.first_step(started.append)
        self.assertEqual((word, started), ("private_folder_failed", []))
        self.assertEqual(os.listdir(self.temporary), [])

    def test_a_close_that_failed_takes_no_word_from_a_refusal(self) -> None:
        """All of it is gone. Alone such a close has the word, also in a caller
        that is handling an error of its own."""
        places = (
            (world.COPY_PREFIX, "scenario_cleanup_failed"),
            (world.VAULT_PREFIX, "vault_cleanup_failed"),
        )
        before = len(os.listdir("/proc/self/fd"))

        for prefix, word in places:

            def which(seen: str, _prefix: str = prefix) -> bool:
                last = Path(seen.removesuffix(" (deleted)")).name
                return last.startswith(_prefix)

            with self.subTest(prefix), self.closes(which):
                self.assertEqual(self.reason(Steps(whole(), "digest")), "digest")
                self.assertEqual((self.left(), os.listdir(self.memory)), ([], []))
                self.assertEqual(self.reason(), word)
                shutil.rmtree(self.root / world.VAULTS)
                self.assertEqual(self.reason_in_a_caller(), word)
            shutil.rmtree(self.root / world.VAULTS)
        self.assertEqual(len(os.listdir("/proc/self/fd")), before)

    def test_a_close_that_failed_takes_no_word_from_a_returned_refusal(self) -> None:
        """A step returns its refusal as a result. A close that fails at the end of
        the step folder may take the place of a pass only."""

        def which(seen: str) -> bool:
            last = Path(seen.removesuffix(" (deleted)")).name
            return last.startswith(world_inputs.STEP_PREFIX)

        cases = (("digest", "digest"), ("passed", "step_cleanup_failed"))
        for code, word in cases:
            ended = world_inputs.WorldStepsResult(code, False)
            with (
                self.subTest(code),
                patch.object(world_inputs, "_run_both_steps", return_value=ended),
                self.closes(which),
            ):
                self.assertEqual(self.first_step(lambda _folder: None), word)
                self.assertEqual(os.listdir(self.temporary), [])


# What the committed state waits for, when the cache holds nothing.
WAITS = (
    "start_activity_map",
    "start_nationality_words",
    "start_source:events_visit_qatar",
    "start_source:fc_register",
    "start_source:weather_openmeteo/2024-2025/point",
    "scenario_commitment",
    "scenario_custody_undecided",
    "WORLD_MOUNT_ROLES_OI185",
    *build.unfinished_world_producers(),
)


class Command(unittest.TestCase):
    def test_it_names_every_condition_and_reads_no_setting(self) -> None:
        class Closed(dict):  # type: ignore[type-arg]
            def _asked(self, *_given: Any) -> Any:
                raise AssertionError("a setting was looked up")

            get = __getitem__ = __contains__ = __iter__ = _asked

        with (
            patch.object(world_inputs, "run_world_steps") as steps,
            patch.object(world, "held_selections", return_value={}),
        ):
            code, stdout, stderr = support.run_main(("build-world",), Closed(), ROOT)
        steps.assert_not_called()
        self.assertEqual(code, 1)
        waits = WAITS
        self.assertEqual(
            stdout, "".join(f"WAITS build-world: {name}\n" for name in waits)
        )
        self.assertTrue(stderr.startswith(f"FAIL build-world: {waits[0]}\n"), stderr)

    def test_the_unfinished_producers_are_all_named(self) -> None:
        with patch.object(world, "held_selections", return_value={}):
            found = world.missing(ROOT)
        self.assertEqual(found, WAITS)
        self.assertEqual(
            found[-len(build.unfinished_world_producers()) :],
            build.unfinished_world_producers(),
        )

    def test_a_held_source_is_asked_for_by_its_selection(self) -> None:
        root = support.make_temp(self, "eii-world-cache-")
        key, chosen = "fc_register", "a" * 64
        cache = root / "data/public_cache"
        cache.mkdir(parents=True)
        pins = cache / "snapshot_pins.json"
        pins.write_text(json.dumps({key: chosen, "not_handed_over": "b" * 64}))
        (copy,) = world._source_copies(root)
        self.assertEqual(
            (copy.key, copy.folder, copy.identity), (key, cache / key, chosen)
        )
        for body in ("[]", "{", json.dumps({key: chosen, "other": SENTINEL})):
            with self.subTest(body[:2]):
                pins.write_text(body)
                self.assertEqual(world._source_copies(root), ())

    def test_a_selection_by_another_way_is_never_read(self) -> None:
        """A link or a second name may lead to a private file: no byte of it.

        The kernel counts what this process reads, by whatever call it is done.
        Its count is not fine enough for one byte, so the usual call is watched too.
        """
        chosen = json.dumps({"fc_register": "a" * 64}) + " " * 100_000

        def read_so_far() -> int:
            first = Path("/proc/self/io").read_text(encoding="ascii").splitlines()[0]
            return int(first.removeprefix("rchar: "))

        def linked_file(root: Path, outside: Path) -> None:
            (outside / "pins").write_text(chosen)
            (root / "data/public_cache").mkdir(parents=True)
            pins = root / "data/public_cache/snapshot_pins.json"
            pins.symlink_to(outside / "pins")

        def second_name(root: Path, outside: Path) -> None:
            (outside / "pins").write_text(chosen)
            (root / "data/public_cache").mkdir(parents=True)
            pins = root / "data/public_cache/snapshot_pins.json"
            pins.hardlink_to(outside / "pins")

        def linked_cache(root: Path, outside: Path) -> None:
            (outside / "snapshot_pins.json").write_text(chosen)
            (root / "data").mkdir()
            (root / "data/public_cache").symlink_to(outside)

        def linked_data(root: Path, outside: Path) -> None:
            (outside / "public_cache").mkdir()
            (outside / "public_cache/snapshot_pins.json").write_text(chosen)
            (root / "data").symlink_to(outside)

        for make in (linked_file, second_name, linked_cache, linked_data):
            root = support.make_temp(self, "eii-world-way-")
            make(root, support.make_temp(self, "eii-world-private-"))
            with self.subTest(make.__name__):
                with patch.object(os, "read", wraps=os.read) as read:
                    before = read_so_far()
                    self.assertEqual(world._source_copies(root), ())
                    after = read_so_far()
                read.assert_not_called()
                # Reading the counter itself costs some hundred bytes.
                self.assertLess(after - before, 1000)

    def test_nothing_left_to_wait_for_still_starts_nothing(self) -> None:
        import commands.build_world as command

        with patch.object(command, "missing", return_value=()):
            code, stdout, stderr = support.run_main(("build-world",), {}, ROOT)
        self.assertEqual((code, stdout), (1, ""))
        self.assertIn("scenario_custody_undecided", stderr)

    def test_conditions_that_cannot_be_read_give_a_word(self) -> None:
        import commands.build_world as command

        with patch.object(command, "missing", side_effect=OSError(SENTINEL)):
            code, _stdout, stderr = support.run_main(("build-world",), {}, ROOT)
        self.assertEqual(code, 1)
        self.assertIn("world_conditions_unreadable", stderr)
        self.assertNotIn(SENTINEL, stderr)

    def start_files(self) -> tuple[Path, list[str]]:
        """A root with copies of the committed files that stand today."""
        root = support.make_temp(self, "eii-world-start-files-")
        names = [name for name in world._start_files(ROOT) if (ROOT / name).is_file()]
        for name in names:
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_bytes((ROOT / name).read_bytes())
        return root, names

    def test_each_start_file_is_read_once_and_judged_on_its_copy(self) -> None:
        root, names = self.start_files()
        numbers = {n.split("/")[-1][:4] for n in names if n.startswith("docs/")}
        self.assertEqual(numbers, {"0030", "0033", "0245"})
        self.assertIn(world.WORDS, names)
        self.assertIn(world.HANDED_SOURCES, names)
        self.assertIn(world.ACTIVITY_SECTIONS, names)
        opened: list[str] = []
        judged: list[Any] = []

        def once(source: Path, name: str) -> bytes | None:
            opened.append(name)
            body = held_file(source, name)
            if source == root and body is not None:
                (source / name).write_bytes(b"exchanged")
            return body

        def judge(inputs: Any) -> tuple[str, ...]:
            judged.append(inputs)
            return missing_conditions(inputs)

        before = world._start_conditions(root)
        listed: list[Path] = []

        def classes(path: Path) -> Any:
            listed.append(path)
            return load_isic(path)

        with (
            patch.object(world, "load_isic", classes),
            patch.object(world, "held_file", once),
            patch.object(world, "missing_conditions", judge),
        ):
            self.assertEqual(world._start_conditions(root), before)
        self.assertEqual(
            sorted(opened), sorted({*names, world.ACTIVITY_MAP, world.ISIC})
        )
        (path,) = listed
        self.assertFalse(path.is_relative_to(world.CODE_ROOT))
        self.assertFalse(path.exists())
        (inputs,) = judged
        for field in (
            "decisions",
            "activity_map",
            "activity_sections",
            "words",
            "handed_sources",
        ):
            path = getattr(inputs, field)
            self.assertFalse(path.is_relative_to(root), field)
            self.assertFalse(path.exists(), field)
        self.assertNotIn("status_words", before)
        self.assertNotIn("decision_0030", before)

    def test_a_start_file_by_another_way_is_missing(self) -> None:
        outside = support.make_temp(self, "eii-world-start-outside-")

        def linked(path: Path) -> None:
            path.replace(outside / path.name)
            path.symlink_to(outside / path.name)

        def second_name(path: Path) -> None:
            (outside / ("second-" + path.name)).hardlink_to(path)

        def below_a_link(path: Path) -> None:
            folder = outside / "folder"
            path.parent.rename(folder)
            path.parent.symlink_to(folder)

        for make in (linked, second_name, below_a_link):
            for start, condition in (
                (world.WORDS, "status_words"),
                (world.DECISIONS + "0030-", "decision_0030"),
            ):
                with self.subTest(make.__name__ + " " + condition):
                    root, names = self.start_files()
                    (name,) = (n for n in names if n.startswith(start))
                    self.assertNotIn(condition, world._start_conditions(root))
                    make(root / name)
                    self.assertIn(condition, world._start_conditions(root))
                    for left in sorted(outside.iterdir()):
                        shutil.rmtree(left) if left.is_dir() else left.unlink()

    def test_only_one_record_of_the_known_form_counts(self) -> None:
        outside = support.make_temp(self, "eii-world-start-outside-")
        body = b"invented"

        def second(folder: Path) -> None:
            (folder / "0030-another.md").write_bytes(body)

        def second_link(folder: Path) -> None:
            (outside / "note").write_bytes(body)
            (folder / "0030-another.md").symlink_to(outside / "note")

        def linked_folder(folder: Path) -> None:
            folder.rename(outside / "moved")
            folder.symlink_to(outside / "moved")

        def other_form(folder: Path) -> None:
            (path,) = folder.glob("0030-*")
            path.rename(folder / "0030-Draft copy.md")

        def no_title(folder: Path) -> None:
            (path,) = folder.glob("0030-*")
            path.rename(folder / "0030-.md")

        for make in (second, second_link, linked_folder, other_form, no_title):
            with self.subTest(make.__name__):
                root, names = self.start_files()
                folder = root / world.DECISIONS
                self.assertNotIn("decision_0030", world._start_conditions(root))
                make(folder)
                self.assertIn("decision_0030", world._start_conditions(root))
                found = [n for n in world._start_files(root) if "/0030-" in n]
                self.assertEqual(found, [])
        # A second record that comes while the files are read counts as well.
        root, names = self.start_files()
        real = held_file

        def comes(source: Path, name: str) -> bytes | None:
            if name == world.HANDED_SOURCES:
                second(root / world.DECISIONS)
            return real(source, name)

        with patch.object(world, "held_file", comes):
            self.assertIn("decision_0030", world._start_conditions(root))
        root, names = self.start_files()
        (root / world.DECISIONS / "0030-notes.bak").write_bytes(b"not a record")
        self.assertEqual(
            sorted(world._start_files(root)), sorted({*names, world.ACTIVITY_MAP})
        )
        self.assertNotIn("decision_0030", world._start_conditions(root))

    def test_an_argument_is_a_usage_error(self) -> None:
        code, stdout, _stderr = support.run_main(("build-world", "--all"), {}, ROOT)
        self.assertEqual((code, stdout), (2, ""))


if __name__ == "__main__":
    unittest.main()
