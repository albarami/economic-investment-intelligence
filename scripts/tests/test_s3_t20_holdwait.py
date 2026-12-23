"""Decision 0205: private hold and bounded wait of the live public entry."""

from __future__ import annotations

import contextlib
import hashlib
import io
import itertools
import socket
import threading
import time
from collections.abc import Mapping, Sequence
from typing import Any
from unittest.mock import patch

from s3_t20_support import (
    REMOTE,
    Deployment,
    EntryCase,
    LiveState,
    Upstream,
    parsed,
)
from s3_t28_support import ROOT

import preflight
from commands.main import main
from operations import remote
from operations.activation import entries
from operations.common import Refusal
from operations.runbook import require_tunnel_start

HOLD_LINE = (
    "PASS up: the backend is ready on its private port; no public entry was started"
)
WAIT_LINE = "WAIT up: waiting for port 8088"
READY_LINE = "PASS up: owned loopback entry is ready on the authorised release"
STEPS = ("live_start_held", "tunnel_stopped", "live_start", "handover")
FORBIDDEN_PORTS = frozenset({8088, 8089, 8095, 18088, 18089})


def label_of(live: LiveState) -> str:
    return hashlib.sha256(str(live.state).encode()).hexdigest()


def present_order(rows: Sequence[Mapping[str, Any]], state: str) -> str | None:
    """The base require_tunnel_start answers, written as returned reasons."""
    own: list[tuple[str, int]] = []
    allowed = {"tunnel_stopped", "live_start", "handover"}
    for row in rows:
        if (
            set(row) != {"step", "state", "exit_code"}
            or row["step"] not in allowed
            or type(row["exit_code"]) is not int
            or type(row["state"]) is not str
            or len(row["state"]) != 64
        ):
            return "runbook_result_invalid"
        if row["state"] == state:
            own.append((row["step"], row["exit_code"]))
    if own[:1] != [("tunnel_stopped", 0)]:
        return "tunnel_stop_missing"
    started, exposure, before = False, None, False
    for step, code in own:
        started = started or (step, code) == ("live_start", 0)
        if step == "handover":
            exposure, before = code, started
    if exposure is None:
        return "tunnel_start_before_exposure"
    if exposure != 0:
        return "tunnel_start_after_failed_exposure"
    if not before:
        return "runbook_step_missing"
    return None


def held_order(own: Sequence[tuple[str, int]]) -> str | None:
    """Second statement of the new order, unlike the production walk."""
    names = [step for step, _code in own]
    if "live_start" in names and "live_start_held" in names:
        return "runbook_step_missing"
    held_ok = [
        i
        for i, (step, code) in enumerate(own)
        if (step, code) == ("live_start_held", 0)
    ]
    if not held_ok:
        return "runbook_step_missing"
    stop_ok = [
        i
        for i, (step, code) in enumerate(own)
        if (step, code) == ("tunnel_stopped", 0) and i > held_ok[0]
    ]
    last_handover = max(
        (i for i, (step, _) in enumerate(own) if step == "handover"), default=None
    )
    if last_handover is None:
        return "tunnel_start_before_exposure"
    if not stop_ok or stop_ok[0] > last_handover:
        return "tunnel_stop_missing"
    if own[last_handover][1] != 0:
        return "tunnel_start_after_failed_exposure"
    if held_ok[0] > last_handover:
        return "runbook_step_missing"
    return None


def oracle(rows: Sequence[Mapping[str, Any]], state: str) -> str | None:
    own: list[tuple[str, int]] = []
    for row in rows:
        if (
            set(row) != {"step", "state", "exit_code"}
            or row["step"] not in STEPS
            or type(row["exit_code"]) is not int
            or type(row["state"]) is not str
            or len(row["state"]) != 64
        ):
            return "runbook_result_invalid"
        if row["state"] == state:
            own.append((str(row["step"]), int(row["exit_code"])))
    names = [step for step, _code in own]
    if "live_start" in names and "live_start_held" in names:
        return "runbook_step_missing"
    if own[:1] and own[0][0] == "live_start_held":
        return held_order(own)
    return present_order(rows, state)


def answer_of(rows: Sequence[Mapping[str, Any]], state: str) -> str | None:
    try:
        require_tunnel_start(rows, state)
    except Refusal as refusal:
        return refusal.reason
    return None


class HoldWait(EntryCase):
    def setUp(self) -> None:
        super().setUp()
        self.live = LiveState(self)
        self.upstream = Upstream(self)
        self.dep = Deployment(self, self.live, self.upstream)
        self.state = label_of(self.live)
        ready = patch(
            "preflight.run_preflight",
            side_effect=lambda *a, **k: preflight.Report((), "postgres", 0),
        )
        ready.start()
        self.addCleanup(ready.stop)

    def dispatch(
        self,
        args: tuple[str, ...],
        operation: str,
        host: str | None = None,
        environment: str = "live",
        stdout: io.StringIO | None = None,
    ) -> tuple[int, str, str]:
        self.live.request(operation)
        self.live.fixture.bind()
        environ = {
            "EII_ENVIRONMENT": environment,
            "EII_RELEASE_DIR": str(self.dep.env.release),
        }
        if host is not None:
            environ[remote.HOST_NAME] = host
        out = stdout if stdout is not None else io.StringIO()
        err = io.StringIO()
        with (
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            code = main(["up", *args], environ, ROOT)
        return code, out.getvalue(), err.getvalue()

    def page_answers(self) -> bool:
        port = self.dep.public_port
        assert port is not None
        with socket.create_connection(("127.0.0.1", port), timeout=2.0) as client:
            client.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
            data = client.recv(65_536)
        return b"INVENTED-old-page" in data

    def test_usage_forms(self) -> None:
        hold, _out, hold_err = self.dispatch(("--entry", "hold"), "restart")
        self.assertNotEqual(hold, 2, hold_err)
        wait, _out, wait_err = self.dispatch(
            ("--entry", "wait"), "expose_public", REMOTE
        )
        self.assertNotEqual(wait, 2, wait_err)
        for args in (
            ("--entry",),
            ("--entry", "hold", "extra"),
            ("--entry", "wait", "extra"),
            ("--entry", "other"),
            ("--embedded", "--entry", "hold"),
        ):
            with self.subTest(args=args):
                code, _out, err = self.dispatch(args, "restart")
                self.assertEqual(code, 2, err)
                self.assertIn("usage error", err)

    def test_hold_outside_live_refuses(self) -> None:
        before = list(entries(self.live.state))
        code, _out, err = self.dispatch(
            ("--entry", "hold"), "restart", environment="staging"
        )
        self.assertEqual(code, 4, err)
        self.assertIn("activation_target_mismatch", err)
        self.assertEqual(entries(self.live.state), before)

    def test_wait_outside_live_refuses(self) -> None:
        before = list(entries(self.live.state))
        code, _out, err = self.dispatch(
            ("--entry", "wait"), "expose_public", REMOTE, environment="staging"
        )
        self.assertEqual(code, 4, err)
        self.assertIn("activation_target_mismatch", err)
        self.assertEqual(entries(self.live.state), before)

    def test_hold_refuses_public_request(self) -> None:
        before = list(entries(self.live.state))
        code, _out, err = self.dispatch(("--entry", "hold"), "expose_public", REMOTE)
        self.assertEqual(code, 4, err)
        self.assertIn("activation_target_mismatch", err)
        self.assertEqual(entries(self.live.state), before)
        self.assertNotIn(("start", 8088), self.dep.events)

    def test_wait_refuses_loopback_request(self) -> None:
        before = list(entries(self.live.state))
        code, _out, err = self.dispatch(("--entry", "wait"), "restart")
        self.assertEqual(code, 4, err)
        self.assertIn("activation_target_mismatch", err)
        self.assertEqual(entries(self.live.state), before)

    def test_hold_refuses_running_own_entry(self) -> None:
        self.dep.up("restart")
        before = list(entries(self.live.state))
        code, _out, err = self.dispatch(("--entry", "hold"), "restart")
        self.assertEqual(code, 4, err)
        self.assertIn("activation_target_mismatch", err)
        self.assertEqual(entries(self.live.state), before)

    def test_hold_starts_no_entry(self) -> None:
        self.dep.hold_page()
        code, out, err = self.dispatch(("--entry", "hold"), "restart")
        self.assertEqual(code, 0, err)
        self.assertIn(HOLD_LINE, out)
        self.assertNotIn(READY_LINE, out)
        self.assertNotIn(("start", 8088), self.dep.events)
        self.assertTrue(self.page_answers())
        self.assertFalse((self.live.state / "process-8088.json").exists())

    def test_whole_switch_through_dispatcher(self) -> None:
        self.dep.hold_page()
        code, out, err = self.dispatch(("--entry", "hold"), "restart")
        self.assertEqual(code, 0, err)
        self.assertIn(HOLD_LINE, out)
        self.assertTrue(self.page_answers())
        seen = threading.Event()
        result: dict[str, Any] = {}
        watched = io.StringIO()

        def waiter() -> None:
            result["code"], result["out"], result["err"] = self.dispatch(
                ("--entry", "wait"), "expose_public", REMOTE, stdout=watched
            )
            seen.set()

        with patch("operations.deploy.ENTRY_WAIT_SECONDS", 8.0, create=True):
            thread = threading.Thread(target=waiter)
            thread.start()
            deadline = time.monotonic() + 5.0
            while time.monotonic() < deadline and WAIT_LINE not in watched.getvalue():
                time.sleep(0.05)
            self.assertIn(WAIT_LINE, watched.getvalue())
            self.assertNotIn(("start", 8088), self.dep.events)
            self.assertTrue(self.page_answers())
            self.dep.close_page()
            thread.join(10)
        self.assertTrue(seen.is_set())
        self.assertEqual(result["code"], 0, result.get("err"))
        self.assertEqual(parsed(self.dep.ask(REMOTE))[0], 200)
        rows = [
            dict(step="live_start_held", state=self.state, exit_code=0),
            dict(step="tunnel_stopped", state=self.state, exit_code=0),
            dict(step="handover", state=self.state, exit_code=0),
        ]
        require_tunnel_start(rows, self.state)

    def test_time_wait_does_not_hold_wait(self) -> None:
        port = self.dep.hold_page()
        with socket.create_connection(("127.0.0.1", port), timeout=2.0) as client:
            client.sendall(b"GET / HTTP/1.1\r\nHost: localhost\r\n\r\n")
            client.recv(65_536)
        self.dispatch(("--entry", "hold"), "restart")
        self.dep.close_page()
        with patch("operations.deploy.ENTRY_WAIT_SECONDS", 2.0, create=True):
            code, _out, err = self.dispatch(
                ("--entry", "wait"), "expose_public", REMOTE
            )
        self.assertEqual(code, 0, err)
        self.assertEqual(parsed(self.dep.ask(REMOTE))[0], 200)

    def test_busy_port_times_out(self) -> None:
        self.dep.hold_page()
        self.dispatch(("--entry", "hold"), "restart")
        result: dict[str, Any] = {}

        def waiter() -> None:
            with patch("operations.deploy.ENTRY_WAIT_SECONDS", 0.3, create=True):
                result["code"], result["out"], result["err"] = self.dispatch(
                    ("--entry", "wait"), "expose_public", REMOTE
                )

        thread = threading.Thread(target=waiter)
        thread.start()
        thread.join(5)
        try:
            self.assertFalse(thread.is_alive())
            self.assertEqual(result.get("code"), 5, result.get("err"))
            self.assertIn("entry_port_busy", result.get("err", ""))
            self.assertIn(WAIT_LINE, result.get("out", ""))
            self.assertNotIn(("start", 8088), self.dep.events)
            self.assertFalse((self.live.state / "process-8088.json").exists())
            self.assertTrue(self.page_answers())
        finally:
            self.dep.close_page()
            thread.join(5)
        with patch("operations.deploy.ENTRY_WAIT_SECONDS", 2.0, create=True):
            again, _out, again_err = self.dispatch(
                ("--entry", "wait"), "expose_public", REMOTE
            )
        self.assertEqual(again, 0, again_err)
        self.assertEqual(parsed(self.dep.ask(REMOTE))[0], 200)

    def test_down_during_wait(self) -> None:
        self.dep.hold_page()
        self.dispatch(("--entry", "hold"), "restart")
        result: dict[str, Any] = {}
        watched = io.StringIO()

        def waiter() -> None:
            with patch("operations.deploy.ENTRY_WAIT_SECONDS", 8.0, create=True):
                result["code"], result["out"], result["err"] = self.dispatch(
                    ("--entry", "wait"), "expose_public", REMOTE, stdout=watched
                )

        thread = threading.Thread(target=waiter)
        thread.start()
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline and WAIT_LINE not in watched.getvalue():
            time.sleep(0.05)
        self.assertIn(WAIT_LINE, watched.getvalue())
        started = time.monotonic()
        try:
            self.dep.down()
        except Refusal as error:
            self.fail(f"down refused during wait: {error.reason}")
        self.assertLess(time.monotonic() - started, 2.0)
        self.assertTrue(thread.is_alive())
        self.dep.close_page()
        thread.join(10)
        self.assertNotEqual(result.get("code"), 0)
        self.assertNotIn(("start", 8088), self.dep.events)

    def test_route_changed_during_wait(self) -> None:
        self.dep.hold_page()
        self.dispatch(("--entry", "hold"), "restart")
        result: dict[str, Any] = {}
        watched = io.StringIO()

        def waiter() -> None:
            with patch("operations.deploy.ENTRY_WAIT_SECONDS", 8.0, create=True):
                result["code"], result["out"], result["err"] = self.dispatch(
                    ("--entry", "wait"), "expose_public", REMOTE, stdout=watched
                )

        thread = threading.Thread(target=waiter)
        thread.start()
        deadline = time.monotonic() + 5.0
        while time.monotonic() < deadline and WAIT_LINE not in watched.getvalue():
            time.sleep(0.05)
        self.live.restart()
        self.dep.close_page()
        thread.join(10)
        self.assertEqual(result.get("code"), 4, result.get("err"))
        self.assertIn("activation_target_mismatch", result.get("err", ""))
        self.assertNotIn(("start", 8088), self.dep.events)

    def test_held_order_requires_stopped_tunnel(self) -> None:
        rows = [
            dict(step="live_start_held", state=self.state, exit_code=0),
            dict(step="handover", state=self.state, exit_code=0),
        ]
        self.assertEqual(answer_of(rows, self.state), "tunnel_stop_missing")

    def test_mixture_refused(self) -> None:
        rows = [
            dict(step="live_start_held", state=self.state, exit_code=0),
            dict(step="tunnel_stopped", state=self.state, exit_code=0),
            dict(step="live_start", state=self.state, exit_code=0),
            dict(step="handover", state=self.state, exit_code=0),
        ]
        self.assertEqual(answer_of(rows, self.state), "runbook_step_missing")

    def test_order_equals_second_statement(self) -> None:
        state = self.state
        for length in range(0, 6):
            for steps in itertools.product(STEPS, repeat=length):
                for codes in itertools.product((0, 5), repeat=length):
                    rows = [
                        dict(step=step, state=state, exit_code=code)
                        for step, code in zip(steps, codes, strict=True)
                    ]
                    self.assertEqual(answer_of(rows, state), oracle(rows, state), rows)
                    if all(row["step"] != "live_start_held" for row in rows):
                        self.assertEqual(
                            answer_of(rows, state), present_order(rows, state), rows
                        )

    def test_no_forbidden_port_in_this_module(self) -> None:
        source = (ROOT / "scripts/tests/test_s3_t20_holdwait.py").read_text()
        helper = (ROOT / "scripts/tests/s3_t20_support.py").read_text()
        for port in FORBIDDEN_PORTS:
            self.assertNotIn(f'bind(("127.0.0.1", {port}))', source)
            self.assertNotIn(f'bind(("127.0.0.1", {port}))', helper)
            self.assertNotIn(f"bind(('127.0.0.1', {port}))", source)
