"""Workflow contract tests for S0-T07."""

from __future__ import annotations

import difflib
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import unittest
from collections.abc import Callable
from pathlib import Path
from unittest.mock import patch

import ci_support as support
import ci_workflow_rules as rules


class WorkflowRules(unittest.TestCase):
    def test_pinned_text_of_the_three_workflows(self) -> None:
        self.assertEqual(set(rules.PINNED_SHA256), rules.WORKFLOW_NAMES)
        for name in rules.WORKFLOW_NAMES:
            with self.subTest(name=name):
                digest = hashlib.sha256(
                    (support.WORKFLOW_DIR / name).read_bytes()
                ).hexdigest()
                self.assertEqual(rules.PINNED_SHA256[name], digest)

    def test_removed_test_command_is_refused_even_as_its_own_reference(self) -> None:
        home, _env = support.temp_home(self)
        folder = support.workflow_fixture(home)
        path = folder / "ci.yml"
        lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
        kept = [line for line in lines if "./eii test" not in line]
        self.assertEqual(len(lines) - len(kept), 1)
        path.write_text("".join(kept), encoding="utf-8")
        with patch.object(rules, "WORKFLOW_DIR", folder):
            problems = rules.validate(folder)
        self.assertTrue(
            any(
                item.startswith("required-steps:") and "ci.yml" in item
                for item in problems
            ),
            problems,
        )

    def test_action_pin_must_be_exact(self) -> None:
        for mutation in ("trailing-character", "local-action"):
            with self.subTest(mutation=mutation):
                home, _env = support.temp_home(self)
                folder = support.workflow_fixture(home)
                path = folder / "ci.yml"
                text = path.read_text(encoding="utf-8")
                if mutation == "trailing-character":
                    planted, count = re.subn(
                        r"(uses:\s*\S+@[0-9a-f]{40})",
                        r"\g<1>x",
                        text,
                        count=1,
                    )
                else:
                    planted, count = re.subn(
                        r"(uses:\s*)\S+", r"\g<1>./local-action", text, count=1
                    )
                self.assertEqual(count, 1)
                path.write_text(planted, encoding="utf-8")
                self.assertTrue(rules.rule_problems("no-weakeners", folder))

    def test_real_files_pass(self) -> None:
        self.assertEqual(rules.validate(support.WORKFLOW_DIR), [])

    def test_suite_checkout_full_history(self) -> None:
        workflows = rules._reference_workflows()
        self.assertEqual(rules.check_required_steps(workflows, workflows), [])
        checkout = workflows["ci.yml"]["jobs"]["suite"]["steps"][0]["with"]
        self.assertEqual(
            checkout.get("fetch-depth"),
            "${{ !startsWith(matrix.suite, 'python-guards-') && 1 || 0 }}",
        )
        self.assertIs(checkout.get("persist-credentials"), False)

    def test_suite_checkout_history_plants(self) -> None:
        expression = "${{ !startsWith(matrix.suite, 'python-guards-') && 1 || 0 }}"
        for value in (
            None,
            "${{ startsWith(matrix.suite, 'python-guards-') && 0 || 1 }}",
            1,
        ):
            with self.subTest(value=value):
                workflows = rules._reference_workflows()
                checkout = workflows["ci.yml"]["jobs"]["suite"]["steps"][0]["with"]
                if value is None:
                    checkout.pop("fetch-depth", None)
                else:
                    checkout["fetch-depth"] = value
                self.assertEqual(
                    rules.check_required_steps(workflows, workflows),
                    ["ci.yml: suite checkout lacks python-guards parts full history"],
                )
        for credentials in (None, True):
            with self.subTest(credentials=credentials):
                workflows = rules._reference_workflows()
                checkout = workflows["ci.yml"]["jobs"]["suite"]["steps"][0]["with"]
                checkout["fetch-depth"] = expression
                if credentials is None:
                    checkout.pop("persist-credentials")
                else:
                    checkout["persist-credentials"] = credentials
                self.assertIn(
                    "ci.yml: suite checkout lacks python-guards parts full history",
                    rules.check_required_steps(workflows, workflows),
                )

    def test_bubblewrap_timeout_committed_control(self) -> None:
        self.assertEqual(
            rules.rule_problems("bubblewrap-timeout", support.WORKFLOW_DIR), []
        )
        for filename in ("ci.yml", "sandbox.yml"):
            document = rules._parse_workflow(
                (support.WORKFLOW_DIR / filename).read_text(encoding="utf-8")
            )
            for job in document["jobs"].values():
                for step in job["steps"]:
                    if (
                        "apt-get install" in step.get("run", "")
                        and "bubblewrap" in step["run"]
                    ):
                        with self.subTest(filename=filename, step=step["name"]):
                            self.assertEqual(step.get("timeout-minutes"), 15)

    def bubblewrap_timeout_problems(self, value: str | None) -> list[str]:
        home, _env = support.temp_home(self)
        folder = support.workflow_fixture(home)
        path = folder / "ci.yml"
        text = path.read_text(encoding="utf-8")
        anchor = "      - name: Install bubblewrap and AppArmor profiles\n"
        # Start from a valid install step even during the red-first run.
        text = text.replace(anchor + "        timeout-minutes: 15\n", anchor, 1)
        replacement = anchor
        if value is not None:
            replacement += f"        timeout-minutes: {value}\n"
        path.write_text(text.replace(anchor, replacement, 1), encoding="utf-8")
        return [
            item.removeprefix("bubblewrap-timeout: ")
            for item in rules.validate(folder)
            if item.startswith("bubblewrap-timeout: ")
        ]

    def test_bubblewrap_timeout_missing(self) -> None:
        self.assertEqual(
            self.bubblewrap_timeout_problems(None),
            [
                "ci.yml: job suite step Install bubblewrap and AppArmor profiles: missing timeout-minutes"
            ],
        )

    def test_bubblewrap_timeout_above_bound(self) -> None:
        self.assertEqual(
            self.bubblewrap_timeout_problems("90"),
            [
                "ci.yml: job suite step Install bubblewrap and AppArmor profiles: timeout-minutes must be an integer from 1 to 15"
            ],
        )

    def test_bubblewrap_timeout_zero(self) -> None:
        self.assertEqual(
            self.bubblewrap_timeout_problems("0"),
            [
                "ci.yml: job suite step Install bubblewrap and AppArmor profiles: timeout-minutes must be an integer from 1 to 15"
            ],
        )

    def test_bubblewrap_timeout_non_integer(self) -> None:
        self.assertEqual(
            self.bubblewrap_timeout_problems("ten"),
            [
                "ci.yml: job suite step Install bubblewrap and AppArmor profiles: timeout-minutes must be an integer from 1 to 15"
            ],
        )

    def test_browser_timeout_committed_control(self) -> None:
        self.assertEqual(
            rules.rule_problems("browser-timeout", support.WORKFLOW_DIR), []
        )
        jobs = rules._reference_workflows()["ci.yml"]["jobs"]
        self.assertEqual(
            [
                (job_id, step.get("timeout-minutes"))
                for job_id, job in jobs.items()
                for step in job["steps"]
                if step.get("run") == "npm run spike:glyphs:install-browser"
            ],
            [("suite", 30), ("web-spikes", 30)],
        )

    def test_browser_timeout_plants(self) -> None:
        label = "docs.yml: job invented step browser: "
        invalid = label + "timeout-minutes must be an integer from 1 to 30"
        for value, expected in (
            (None, [label + "missing timeout-minutes"]),
            (31, [invalid]),
            (0, [invalid]),
            ("30", [invalid]),
            (True, [invalid]),
            (30.0, [invalid]),
            (1, []),
            (30, []),
        ):
            with self.subTest(value=value):
                home, _ = support.temp_home(self)
                folder = support.workflow_fixture(home)
                limit = "" if value is None else f"        timeout-minutes: {value!r}\n"
                (folder / "docs.yml").write_text(
                    "jobs:\n  invented:\n    steps:\n      - name: browser\n"
                    "        run: cd web && npm run spike:glyphs:install-browser\n"
                    + limit
                )
                self.assertEqual(
                    rules.rule_problems("browser-timeout", folder), expected
                )

    def test_pilot_install_limits_and_whole_commands(self) -> None:
        home, _ = support.temp_home(self)
        folder = support.workflow_fixture(home)
        command = "npm run spike:glyphs:install-browser"
        for run in (command, "x" + command, command + "x", command + "-extra"):
            with self.subTest(run=run):
                (folder / rules.PILOT_WORKFLOW).write_text(
                    f"jobs:\n  pilot:\n    steps:\n      - name: spike\n        run: {run}\n"
                )
                self.assertEqual(
                    rules.rule_problems("browser-timeout", folder),
                    [
                        "mutation-pilot.yml: job pilot step spike: missing timeout-minutes"
                    ]
                    if run == command
                    else [],
                )

    def test_install_diagnostics_require_whole_tokens(self) -> None:
        command = "apt-get install bubblewrap"
        for token in command.split():
            for other in ("x" + token, token + "x"):
                step = {"run": command.replace(token, other)}
                doc = {"jobs": {"job": {"steps": [step]}}}
                self.assertEqual(
                    rules.check_install_diagnostics({"extra.yml": doc}), []
                )

    def test_install_diagnostics_committed_control(self) -> None:
        self.assertEqual(
            rules.rule_problems("install-diagnostics", support.WORKFLOW_DIR), []
        )
        found = []
        for filename, document in rules._reference_workflows().items():
            for job_id, job in document["jobs"].items():
                steps = job["steps"]
                for index, step in enumerate(steps):
                    if (
                        "apt-get install" in step.get("run", "")
                        and "bubblewrap" in step["run"]
                    ):
                        found.append((filename, job_id))
                        self.assertEqual(step.get("id"), "install_bubblewrap")
                        self.assertEqual(
                            steps[index + 1],
                            {
                                "name": "Diagnose bubblewrap install failure",
                                "if": "failure() && steps.install_bubblewrap.outcome == 'failure'",
                                "timeout-minutes": 2,
                                "run": "python3 scripts/ci_install_diagnostics.py",
                            },
                        )
        self.assertEqual(
            found,
            [
                ("ci.yml", "suite"),
                ("ci.yml", "web-spikes"),
                ("sandbox.yml", "sandbox-proof"),
            ],
        )

    def test_install_diagnostics_plants(self) -> None:
        home, _ = support.temp_home(self)
        folder = support.workflow_fixture(home)
        path = folder / "sandbox.yml"
        text = path.read_text(encoding="utf-8")
        label = "sandbox.yml: job sandbox-proof step Install bubblewrap and the AppArmor profiles: "
        install = label + "install must fail the job and have id install_bubblewrap"
        follow = label + "expected immediate failure-only install diagnostics"
        condition = (
            "        if: failure() && steps.install_bubblewrap.outcome == 'failure'\n"
        )
        command = "        run: python3 scripts/ci_install_diagnostics.py\n"
        step = "      - name: Diagnose bubblewrap install failure\n"
        ident = "        id: install_bubblewrap\n"
        limit = "        timeout-minutes: 2\n"
        soften = "        continue-on-error: true\n"
        for old, new, problem in (
            (ident, "", install),
            (
                "bubblewrap apparmor-profiles",
                "bubblewrap apparmor-profiles || true",
                install,
            ),
            (ident, ident + soften, install),
            (ident, ident + "        if: false\n", install),
            ("    steps:\n", "    continue-on-error: true\n    steps:\n", install),
            (step + condition + limit + command, "", follow),
            (step, "      - run: echo intervening\n" + step, follow),
            (condition, "", follow),
            (condition, "        if: always()\n", follow),
            (condition, condition.replace("install_bubblewrap", "other"), follow),
            (limit, "", follow),
            (limit, limit.replace("2", "2.0"), follow),
            (limit, limit.replace("2", "3"), follow),
            (command, command + soften, follow),
            (command, command.replace("python3", "echo"), follow),
        ):
            with self.subTest(old=old, new=new):
                self.assertIn(old, text)
                path.write_text(text.replace(old, new, 1))
                self.assertEqual(
                    rules.rule_problems("install-diagnostics", folder), [problem]
                )

    def test_sandbox_requires_the_diagnostics_condition(self) -> None:
        from sandbox_workflow import check_workflow

        text = (support.WORKFLOW_DIR / "sandbox.yml").read_text()
        condition = (
            "        if: failure() && steps.install_bubblewrap.outcome == 'failure'\n"
        )
        self.assertIn(condition, text)
        version = text.split('version: "', 1)[1].split('"', 1)[0]
        series = (support.ROOT / ".python-version").read_text().strip()
        self.assertEqual(
            check_workflow(text.replace(condition, ""), version, series),
            ["workflow: missing failure-only install diagnostics"],
        )

    def test_malformed_pilot_install_rules(self) -> None:
        home, _ = support.temp_home(self)
        folder = support.workflow_fixture(home)
        (folder / rules.PILOT_WORKFLOW).write_text("jobs: [")
        for rule in ("browser-timeout", "install-diagnostics"):
            self.assertEqual(
                rules.rule_problems(rule, folder),
                ["workflow files are missing or not valid YAML"],
            )

    def test_diagnostic_condition_cannot_guard_another_step(self) -> None:
        condition = (
            "        if: failure() && steps.install_bubblewrap.outcome == 'failure'\n"
        )
        for filename in ("ci.yml", "sandbox.yml"):
            with self.subTest(filename=filename):
                text = (support.WORKFLOW_DIR / filename).read_text()
                misplaced = text.replace(condition, "", 1).replace(
                    "      - name: Check out\n",
                    "      - name: Check out\n" + condition,
                    1,
                )
                self.assertEqual(
                    rules.check_no_weakeners({filename: misplaced}),
                    [f"{filename}: step or job condition"],
                )

    def test_exact_six_check_names(self) -> None:
        self.assertEqual(
            rules.required_check_names(),
            [
                "check-docs",
                "static-checks",
                "tests",
                "secret-scan",
                "planted-failures",
                "sandbox proof",
            ],
        )

    def test_exact_action_pins(self) -> None:
        self.assertEqual(
            rules.pin_commit_hashes(),
            frozenset(
                {
                    "3d3c42e5aac5ba805825da76410c181273ba90b1",
                    "68559e99cc807c1eb7e9238fd43a15bba460eec2",
                    "949feb2413d6458794dcd2491c4babbbce0c15c1",
                    "cf430e030ddbb5b0abf93d22962f4752f3646cd9",
                }
            ),
        )

    def test_exact_scanner_ordering(self) -> None:
        problems = rules.rule_problems("required-steps", support.WORKFLOW_DIR)
        weakened = [
            item
            for item in problems
            if "fetch the scanner" in item or "before fetching" in item
        ]
        self.assertEqual(weakened, [])

    def test_unchanged_sandbox_file(self) -> None:
        self.assertEqual(rules.sandbox_unchanged(support.WORKFLOW_DIR), [])
        home, _env = support.temp_home(self)
        folder = support.workflow_fixture(home)
        path = folder / "sandbox.yml"
        path.write_text(
            path.read_text(encoding="utf-8") + "# planted comment\n",
            encoding="utf-8",
        )
        self.assertTrue(rules.sandbox_unchanged(folder))

    def test_one_plant_per_rule(self) -> None:
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home, True)
        base = support.workflow_fixture(home)

        def plant_extra(folder: Path) -> None:
            (folder / "extra.yml").write_text("name: x\n", encoding="utf-8")

        def plant_events(folder: Path) -> None:
            text = (folder / "ci.yml").read_text(encoding="utf-8")
            (folder / "ci.yml").write_text(
                text.replace("pull_request:", "workflow_dispatch:", 1),
                encoding="utf-8",
            )

        def plant_jobs(folder: Path) -> None:
            text = (folder / "ci.yml").read_text(encoding="utf-8")
            (folder / "ci.yml").write_text(
                text.replace("\n  secret-scan:\n", "\n", 1),
                encoding="utf-8",
            )

        def plant_steps(folder: Path) -> None:
            text = (folder / "ci.yml").read_text(encoding="utf-8")
            (folder / "ci.yml").write_text(
                text.replace("fetch-depth: 0\n", "", 1),
                encoding="utf-8",
            )

        def plant_weakeners(folder: Path) -> None:
            text = (folder / "ci.yml").read_text(encoding="utf-8")
            (folder / "ci.yml").write_text(
                text.replace(
                    "timeout-minutes: 25\n",
                    "timeout-minutes: 25\n        continue-on-error: true\n",
                    1,
                ),
                encoding="utf-8",
            )

        def plant_bubblewrap_timeout(folder: Path) -> None:
            path = folder / "ci.yml"
            text = path.read_text(encoding="utf-8")
            path.write_text(
                text.replace("        timeout-minutes: 15\n", "", 1),
                encoding="utf-8",
            )

        def plant_browser_timeout(folder: Path) -> None:
            path = folder / "ci.yml"
            text = path.read_text(encoding="utf-8")
            path.write_text(text.replace("        timeout-minutes: 30\n", "", 1))

        def plant_diagnostics(folder: Path) -> None:
            path = folder / "sandbox.yml"
            text = path.read_text(encoding="utf-8")
            path.write_text(text.replace("failure() && ", "", 1))

        plants: list[tuple[str, Callable[[Path], None]]] = [
            ("workflow-files", plant_extra),
            ("events-and-permissions", plant_events),
            ("required-jobs", plant_jobs),
            ("required-steps", plant_steps),
            ("no-weakeners", plant_weakeners),
            ("bubblewrap-timeout", plant_bubblewrap_timeout),
            ("browser-timeout", plant_browser_timeout),
            ("install-diagnostics", plant_diagnostics),
        ]
        for rule, plant in plants:
            with self.subTest(rule=rule):
                self.assertIn(rule, rules.RULES)
                folder = home / rule
                shutil.copytree(base, folder)
                plant(folder)
                problems = rules.rule_problems(rule, folder)
                self.assertTrue(problems, rule)

    def test_public_release_load_steps(self) -> None:
        text = (support.WORKFLOW_DIR / "ci.yml").read_text(encoding="utf-8")
        self.assertEqual(public_load_problems(text), [])
        planted = text.replace('test "$code" -eq 3\n', "CREATE DATABASE planted;\n", 1)
        self.assertIn(
            "workflow creates a database or extension", public_load_problems(planted)
        )
        conditional = text.replace(
            "      - name: Load the public release\n",
            "      - name: Load the public release\n        if: false\n",
            1,
        )
        self.assertIn("step or job condition", public_load_problems(conditional))
        serviced = text.replace("  tests:\n", "  tests:\n    services: {}\n", 1)
        self.assertIn("service block", public_load_problems(serviced))

    def test_hosted_parity_pairs(self) -> None:
        text = (support.WORKFLOW_DIR / "ci.yml").read_text(encoding="utf-8")
        steps = rules._parse_workflow(text)["jobs"]["web-spikes"]["steps"]
        pairs = steps[-6:]
        scripts = ("public_release_load", "store_registry", "public_playbook")
        self.assertEqual(pairs[0]["name"], "Load the public release")
        prefix = pairs[0]["run"].splitlines()[:3]
        self.assertEqual(prefix[0], "set -euo pipefail")
        self.assertEqual(prefix[1], 'export PGPASSFILE="$RUNNER_TEMP/pgpass"')
        self.assertTrue(prefix[2].startswith("export EII_DATABASE_URL="))
        from ci_aggregate import step_problems as check

        self.assertEqual(check("web-spikes", steps), [])
        for index, script in enumerate(scripts):
            plain, planted = pairs[2 * index : 2 * index + 2]
            command = f"uv run --locked python scripts/tests/live_{script}.py"
            self.assertEqual(plain["run"].splitlines(), [*prefix, command])
            self.assertEqual(
                planted["run"].splitlines(),
                [
                    *prefix,
                    "code=0",
                    command + " --diverge || code=$?",
                    'test "$code" -eq 3',
                ],
            )
            for step in (plain, planted):
                missing = [s for s in steps if s is not step]
                self.assertEqual(
                    check("web-spikes", missing),
                    [f"FAIL step-missing: web-spikes: {step['name']}"],
                )
            for bad in (
                command + " --diverge\n",
                "code=0\n" + command + " --diverge || code=$?\n",
            ):
                unchecked = {**planted, "run": "\n".join(prefix) + "\n" + bad}
                self.assertEqual(
                    check(
                        "web-spikes", [unchecked if s is planted else s for s in steps]
                    ),
                    [f"FAIL step-missing: web-spikes: {planted['name']}"],
                )
        self.assertEqual(
            check("web-spikes", steps[:-6] + pairs[-2:] + pairs[:4]),
            ["FAIL step-order: web-spikes: the steps are not in declared order"],
        )

    def test_malformed_workflow_refuses(self) -> None:
        home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, home, True)
        folder = support.workflow_fixture(home)
        (folder / "ci.yml").write_text("jobs: [", encoding="utf-8")
        problems = rules.validate(folder)
        self.assertTrue(any("not valid YAML" in item for item in problems))


class PilotWorkflowRules(unittest.TestCase):
    def fixture(self) -> tuple[Path, Path, str]:
        home, _env = support.temp_home(self)
        folder = support.workflow_fixture(home)
        path = folder / "mutation-pilot.yml"
        text = (support.WORKFLOW_DIR / path.name).read_text(encoding="utf-8")
        path.write_text(text, encoding="utf-8")
        return folder, path, text

    def test_valid_pilot_and_separate_pin(self) -> None:
        folder, path, text = self.fixture()
        self.assertEqual(rules.validate(folder), [])
        path.write_text(text + "# changed bytes\n", encoding="utf-8")
        self.assertIn(
            "pin: workflow text differs",
            "\n".join(rules.rule_problems("pilot-workflow", folder)),
        )

    def test_unknown_extra_workflow_still_refused(self) -> None:
        folder, _path, _text = self.fixture()
        (folder / "extra.yml").write_text("name: extra\n", encoding="utf-8")
        self.assertEqual(
            rules.rule_problems("workflow-files", folder),
            ["unexpected workflow files: extra.yml"],
        )

    def test_pilot_refusals_reach_named_lines(self) -> None:
        checkout = "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1"
        plants = [
            ("trigger", "  workflow_dispatch:", "  push:"),
            ("workflow-permissions", "  contents: read", "  contents: write"),
            (
                "workflow-permissions",
                "permissions:\n  contents: read",
                "permissions: read-all",
            ),
            (
                "job-permissions",
                "  discovery:\n",
                "  discovery:\n    permissions:\n      contents: write\n",
            ),
            (
                "job-permissions",
                "  discovery:\n",
                "  discovery:\n    permissions: write-all\n",
            ),
            ("secrets-reference", "${{ inputs.module }}", "${{ secrets.PLANTED }}"),
            ("action-pin", checkout, "actions/checkout@v7"),
            ("action-pin", checkout, checkout + "a"),
            ("action-pin", checkout, "./local-action"),
            ("action-allowlist", checkout, "invented/action@" + "a" * 40),
            ("runner", "runs-on: ubuntu-24.04", "runs-on: self-hosted"),
            (
                "continue-on-error",
                "    timeout-minutes: 90",
                "    continue-on-error: true\n    timeout-minutes: 90",
            ),
            ("softened-command", "set -euo pipefail", "set -euo pipefail || true"),
            ("softened-command", "set -euo pipefail", "set -euo pipefail ||true"),
            ("softened-command", "set -euo pipefail", "set +e"),
            ("retry", "set -euo pipefail", "retry command"),
            ("required-check", "  discovery:\n", "  tests:\n"),
            (
                "required-check",
                "  discovery:\n",
                "  discovery:\n    name: sandbox proof\n",
            ),
            (
                "checkout-credentials",
                "persist-credentials: false",
                "persist-credentials: true",
            ),
            ("checkout-credentials", "          persist-credentials: false\n", ""),
            ("yaml", "jobs:\n", "jobs: [\n"),
        ]
        for refusal, before, after in plants:
            with self.subTest(refusal=refusal, after=after):
                folder, path, text = self.fixture()
                self.assertIn(before, text)
                path.write_text(text.replace(before, after, 1), encoding="utf-8")
                problems = rules.rule_problems("pilot-workflow", folder)
                self.assertTrue(
                    any(item.startswith(refusal + ":") for item in problems), problems
                )

    def test_missing_pilot(self) -> None:
        folder, path, _text = self.fixture()
        path.unlink()
        self.assertIn(
            "missing: pilot workflow", rules.rule_problems("pilot-workflow", folder)
        )


def public_load_problems(text: str) -> list[str]:
    """Problems in the public-load steps of a workflow copy."""
    problems: list[str] = []
    if text.count("./eii test") != 1:
        problems.append("test command count")
    start = text.find("name: Start the database service")
    tail = text[start:] if start != -1 else ""
    secret = tail.find("\n  tests:")
    block = tail[:secret] if secret != -1 else tail
    for name in (
        "name: Start the database service",
        "name: Create the owner role",
        "name: Load the public release",
        "name: Load the public release with a planted difference",
    ):
        if name not in block:
            problems.append(f"missing {name}")
    if re.search(r"(?m)^\s*if:\s*", block) or (
        "ci.yml: step or job condition" in rules.check_no_weakeners({"ci.yml": text})
    ):
        problems.append("step or job condition")
    if re.search(r"(?m)^\s*services:\s*", text):
        problems.append("service block")
    if "CREATE DATABASE" in text or "CREATE EXTENSION" in text:
        problems.append("workflow creates a database or extension")
    if "POSTGRES_PASSWORD=" in text:
        problems.append("password on a command line")
    digest = (
        "postgis/postgis@sha256:"
        "4a43e3c3e5d55b9208240fc71db543b79c638766280c625a425bd0a2390989c4"
    )
    if digest not in text:
        problems.append("image digest")
    if "127.0.0.1:55440:5432" not in text:
        problems.append("loopback port")
    if "--diverge" not in block or 'test "$code" -eq 3' not in block:
        problems.append("diverge exit")
    return problems


P9_L0 = "Prove the source terms plant (P9) L0"
P9_L1 = "Prove the source terms plant (P9) L1"
P9_L2 = "Prove the source terms plant (P9) L2"
P9_NAMES = (P9_L0, P9_L1, P9_L2)
P9_COPY_DRIVER = (
    "uv run --locked python scripts/p9_source_terms_plant/live_public_release_load.py"
)
P9_FAIL_LINE = "FAIL public-release-load: source_terms_mismatch duckdb postgres"
P9_PASS_LINE = "PASS public-release-load: both stores match"
P9_ORIGINAL = (
    "grep -c -F -x '        row[\"terms_read_on\"] = SOURCE_TERMS_READ_ON' "
    "scripts/p9_source_terms_plant/public_release_fixture.py"
)
P9_PENDING = (
    'grep -c -F -x \'        row["terms_read_on"] = "pending"\' '
    "scripts/p9_source_terms_plant/public_release_fixture.py"
)


class SourceTermsPlantSteps(unittest.TestCase):
    def _steps(self) -> list[object]:
        text = (support.WORKFLOW_DIR / "ci.yml").read_text(encoding="utf-8")
        parsed = rules._parse_workflow(text)
        steps = parsed["jobs"]["web-spikes"]["steps"]
        if not isinstance(steps, list):
            self.fail("web-spikes steps are not a list")
        return [item for item in steps]

    def _run_named(self, name: str) -> str:
        found = [
            step
            for step in self._steps()
            if isinstance(step, dict) and step.get("name") == name
        ]
        self.assertEqual(len(found), 1)
        return str(found[0]["run"])

    def test_p9_steps_sit_between_owner_role_and_public_load(self) -> None:
        names = [step["name"] for step in self._steps() if isinstance(step, dict)]
        owner = names.index("Create the owner role")
        load = names.index("Load the public release")
        self.assertEqual(list(names[owner + 1 : load]), list(P9_NAMES))

    def test_p9_steps_keep_the_three_opening_lines(self) -> None:
        for name in P9_NAMES:
            lines = self._run_named(name).splitlines()
            self.assertEqual(lines[0], "set -euo pipefail", name)
            self.assertEqual(lines[1], 'export PGPASSFILE="$RUNNER_TEMP/pgpass"', name)
            self.assertTrue(lines[2].startswith("export EII_DATABASE_URL="), name)

    def test_p9_l0_runs_the_plain_form_and_checks_the_pass_line(self) -> None:
        run = self._run_named(P9_L0)
        self.assertIn(
            "uv run --locked python scripts/tests/live_public_release_load.py",
            run,
        )
        self.assertIn(f"grep -c -F -x '{P9_PASS_LINE}'", run)
        self.assertIn("! grep -F 'source_terms_mismatch'", run)

    def test_p9_l1_creates_the_folder_under_scripts(self) -> None:
        run = self._run_named(P9_L1)
        self.assertIn("test ! -e scripts/p9_source_terms_plant\n", run)
        self.assertIn("mkdir scripts/p9_source_terms_plant\n", run)

    def test_p9_l1_runs_the_copied_driver(self) -> None:
        run = self._run_named(P9_L1)
        executed = [
            line.strip()
            for line in run.splitlines()
            if line.strip().startswith("uv run --locked python ")
        ]
        self.assertEqual(len(executed), 1)
        self.assertEqual(executed[0].split(" > ", 1)[0], P9_COPY_DRIVER)

    def test_p9_l1_requires_exit_exactly_one(self) -> None:
        run = self._run_named(P9_L1)
        self.assertIn('test "$code" -eq 1\n', run)
        self.assertNotIn('test "$code" -eq 0', run)

    def test_p9_l1_matches_the_fail_line_as_a_whole_line(self) -> None:
        run = self._run_named(P9_L1)
        self.assertIn(f"grep -c -F -x '{P9_FAIL_LINE}'", run)

    def test_p9_l1_proves_one_original_line_and_one_replacement(self) -> None:
        run = self._run_named(P9_L1)
        self.assertIn(P9_ORIGINAL, run)
        self.assertIn(P9_PENDING, run)

    def test_p9_l1_stages_copy_cmp_and_diff(self) -> None:
        run = self._run_named(P9_L1)
        self.assertIn(
            "cp scripts/tests/live_public_release_load.py "
            "scripts/p9_source_terms_plant/live_public_release_load.py",
            run,
        )
        self.assertIn(
            "cp scripts/tests/public_release_fixture.py "
            "scripts/p9_source_terms_plant/public_release_fixture.py",
            run,
        )
        self.assertIn(
            "cmp scripts/tests/live_public_release_load.py "
            "scripts/p9_source_terms_plant/live_public_release_load.py",
            run,
        )
        self.assertIn('test "$diff_code" -eq 1\n', run)
        self.assertIn(
            "grep -c -F -x -- '-        row[\"terms_read_on\"] = SOURCE_TERMS_READ_ON'",
            run,
        )
        self.assertIn(
            'grep -c -F -x -- \'+        row["terms_read_on"] = "pending"\'',
            run,
        )

    def test_p9_l2_compares_tracked_files_with_head_blobs(self) -> None:
        run = self._run_named(P9_L2)
        self.assertIn(
            "git show HEAD:scripts/tests/public_release_fixture.py",
            run,
        )
        self.assertIn(
            "git show HEAD:scripts/tests/live_public_release_load.py",
            run,
        )
        self.assertIn(
            'cmp "$RUNNER_TEMP/p9-head-fixture.py" '
            "scripts/tests/public_release_fixture.py",
            run,
        )
        self.assertIn(
            'cmp "$RUNNER_TEMP/p9-head-driver.py" '
            "scripts/tests/live_public_release_load.py",
            run,
        )
        self.assertIn("git status --porcelain --untracked-files=all", run)

    def test_p9_l2_removes_the_folder_and_reruns_the_plain_form(self) -> None:
        run = self._run_named(P9_L2)
        self.assertIn("rm -r scripts/p9_source_terms_plant\n", run)
        self.assertIn("test ! -e scripts/p9_source_terms_plant\n", run)
        self.assertIn(
            "uv run --locked python scripts/tests/live_public_release_load.py",
            run,
        )
        self.assertIn(f"grep -c -F -x '{P9_PASS_LINE}'", run)

    def test_p9_aggregate_declares_the_three_steps(self) -> None:
        from ci_aggregate import JOB_STEPS, step_problems

        steps = self._steps()
        declared = [str(step["name"]) for step in JOB_STEPS["web-spikes"]]
        self.assertEqual(
            [name for name in declared if name in P9_NAMES], list(P9_NAMES)
        )
        self.assertEqual(step_problems("web-spikes", steps), [])
        by_name = {
            str(step["name"]): str(step["run"])
            for step in JOB_STEPS["web-spikes"]
            if "run" in step
        }
        self.assertIn(P9_COPY_DRIVER, by_name[P9_L1])
        self.assertIn('test "$code" -eq 1\n', by_name[P9_L1])
        self.assertIn(f"grep -c -F -x '{P9_FAIL_LINE}'", by_name[P9_L1])
        self.assertIn("mkdir scripts/p9_source_terms_plant\n", by_name[P9_L1])
        self.assertIn(P9_ORIGINAL, by_name[P9_L1])
        self.assertIn(
            'cmp "$RUNNER_TEMP/p9-head-fixture.py" '
            "scripts/tests/public_release_fixture.py",
            by_name[P9_L2],
        )

    def _p9_lines(self, name: str) -> dict[str, list[str]]:
        from ci_aggregate import JOB_STEPS

        declared = next(
            step for step in JOB_STEPS["web-spikes"] if step["name"] == name
        )
        return {
            "ci.yml": self._run_named(name).splitlines(),
            "ci_aggregate.py": str(declared["run"]).splitlines(),
        }

    def _p9_shell(self, command: str, home: Path, path: str = os.defpath) -> int:
        result = subprocess.run(
            ["/bin/bash", "-c", "set -euo pipefail\n" + command],
            cwd=home,
            env={"RUNNER_TEMP": str(home), "PATH": path},
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(result.stderr, "")
        return result.returncode

    def test_p9_l1_counts_blank_changes(self) -> None:
        original = ['        row["terms_read_on"] = SOURCE_TERMS_READ_ON\n']
        pending = ['        row["terms_read_on"] = "pending"\n']
        for source, lines in self._p9_lines(P9_L1).items():
            (command,) = (
                line
                for line in lines
                if line.endswith('> "$RUNNER_TEMP/p9-diff-changes"')
            )
            for before, after, expected in (
                (original, pending, 2),
                (original, [*pending, "\n"], 3),
                ([*original, "\n"], pending, 3),
            ):
                with self.subTest(source=source, before=before, after=after):
                    home, _ = support.temp_home(self)
                    diff = difflib.unified_diff(before, after, "original", "planted")
                    (home / "p9-fixture.diff").write_text(
                        "".join(diff), encoding="utf-8"
                    )
                    self.assertEqual(self._p9_shell(command, home), 0)
                    count = (home / "p9-diff-changes").read_text(encoding="utf-8")
                    self.assertEqual(int(count), expected)

    def test_p9_l2_requires_successful_empty_status(self) -> None:
        for source, lines in self._p9_lines(P9_L2).items():
            command = "\n".join(
                line for line in lines if "git status " in line or "p9-status" in line
            )
            for stub, expected in (
                ("exit 0", 0),
                ("exit 1", 1),
                ("echo '?? extra'", 1),
            ):
                with self.subTest(source=source, stub=stub):
                    home, _ = support.temp_home(self)
                    git = home / "git"
                    git.write_text(f"#!/bin/sh\n{stub}\n", encoding="utf-8")
                    git.chmod(0o700)
                    # Only the stub is on PATH. The status check needs no other tool.
                    self.assertEqual(self._p9_shell(command, home, str(home)), expected)

    def test_p9_complete_comparisons(self) -> None:
        counts = {
            P9_L0: {"l0-pass-count": 1},
            P9_L1: {
                "original-count": 1,
                "pending-count": 1,
                "diff-changes": 2,
                "diff-removed": 1,
                "diff-added": 1,
                "l1-fail-count": 1,
            },
            P9_L2: {"l2-pass-count": 1},
        }
        for name, files in counts.items():
            for source, lines in self._p9_lines(name).items():
                for suffix, total in files.items():
                    with self.subTest(source=source, step=name, suffix=suffix):
                        self.assertIn(
                            f"""test "$(tr -d '[:space:]' < "$RUNNER_TEMP/p9-{suffix}")" -eq {total}""",
                            lines,
                        )
        for source, lines in self._p9_lines(P9_L2).items():
            for command in (
                'git status --porcelain --untracked-files=all > "$RUNNER_TEMP/p9-status"',
                'test ! -s "$RUNNER_TEMP/p9-status"',
            ):
                with self.subTest(source=source, command=command):
                    self.assertIn(command, lines)
