"""Workflow contract tests for S0-T07."""

from __future__ import annotations

import hashlib
import re
import shutil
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
            "${{ matrix.suite != 'python-guards' && 1 || 0 }}",
        )
        self.assertIs(checkout.get("persist-credentials"), False)

    def test_suite_checkout_history_plants(self) -> None:
        expression = "${{ matrix.suite != 'python-guards' && 1 || 0 }}"
        for value in (None, "${{ matrix.suite == 'python-guards' && 0 || 1 }}", 1):
            with self.subTest(value=value):
                workflows = rules._reference_workflows()
                checkout = workflows["ci.yml"]["jobs"]["suite"]["steps"][0]["with"]
                if value is None:
                    checkout.pop("fetch-depth", None)
                else:
                    checkout["fetch-depth"] = value
                self.assertEqual(
                    rules.check_required_steps(workflows, workflows),
                    ["ci.yml: suite checkout lacks python-guards full history"],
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
                    "ci.yml: suite checkout lacks python-guards full history",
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

        plants: list[tuple[str, Callable[[Path], None]]] = [
            ("workflow-files", plant_extra),
            ("events-and-permissions", plant_events),
            ("required-jobs", plant_jobs),
            ("required-steps", plant_steps),
            ("no-weakeners", plant_weakeners),
            ("bubblewrap-timeout", plant_bubblewrap_timeout),
        ]
        for rule, plant in plants:
            with self.subTest(rule=rule):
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
