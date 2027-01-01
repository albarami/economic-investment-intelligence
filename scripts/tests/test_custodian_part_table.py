"""Prove the custodian part-table generator and its refusals."""

from __future__ import annotations

import importlib
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr
from decimal import MAX_EMAX, Context, Decimal, localcontext
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import runner_support as support
from hypothesis import given, settings
from hypothesis import strategies as st

sys.path.insert(0, str(support.SCRIPTS))

JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites><testsuite tests="1">{cases}</testsuite></testsuites>
"""


def junit(*cases: str) -> str:
    body = "".join(
        f'<testcase classname="{classname}" time="{time}"/>'
        for classname, time in (case.split(" ", 1) for case in cases)
    )
    return JUNIT.format(cases=body)


class CustodianPartTableTests(unittest.TestCase):
    def setUp(self) -> None:
        script = support.ROOT / "scripts" / "custodian_part_table.py"
        self.assertTrue(script.is_file(), "custodian_part_table.py is missing")
        self.generator = importlib.import_module("custodian_part_table")

    def write_inputs(self, folder: Path, documents: dict[str, str]) -> list[Path]:
        paths = []
        for name, text in documents.items():
            path = folder / name
            path.write_text(text, encoding="utf-8")
            paths.append(path)
        return paths

    def test_classname_keeps_the_module_and_drops_the_class(self) -> None:
        module_of = self.generator.module_from_classname
        self.assertEqual(
            module_of("custodian.tests.test_alpha"),
            "custodian/tests/test_alpha.py",
        )
        self.assertEqual(
            module_of("custodian.tests.test_alpha.TestBeta"),
            "custodian/tests/test_alpha.py",
        )
        self.assertEqual(
            module_of("custodian.tests.group.alpha_test.Case"),
            "custodian/tests/group/alpha_test.py",
        )

    def test_classname_without_a_test_module_is_refused(self) -> None:
        for classname in ("custodian.tests.helper.Case", "custodian.tests.testing"):
            with (
                self.subTest(classname=classname),
                self.assertRaisesRegex(
                    self.generator.TableError,
                    "classname has no test module component",
                ),
            ):
                self.generator.module_from_classname(classname)

    def test_an_empty_classname_is_refused(self) -> None:
        for classname in ("", None):
            with (
                self.subTest(classname=classname),
                self.assertRaisesRegex(
                    self.generator.TableError,
                    "classname has no test module component",
                ),
            ):
                self.generator.module_from_classname(classname)

    def test_times_sum_as_exact_decimals(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            paths = self.write_inputs(
                Path(temporary),
                {
                    "one.xml": junit(
                        "custodian.tests.test_a 0.1",
                        "custodian.tests.test_a.TestCase 0.2",
                    )
                },
            )
            totals, _inputs = self.generator.read_inputs(paths)
        self.assertEqual(totals, {"custodian/tests/test_a.py": Decimal("0.3")})

    def test_B1_two_zero_modules_refuse_through_build_table(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            paths = self.write_inputs(
                Path(temporary),
                {
                    "zero.xml": junit(
                        "custodian.tests.test_zero_a 0", "custodian.tests.test_zero_b 0"
                    )
                },
            )
            with self.assertRaises(self.generator.TableError) as caught:
                self.generator.build_table(paths, 2)
            self.assertEqual(str(caught.exception), "assignment has an empty part")

    def test_B2_exact_tie_reordered_cases_and_ambient_contexts(self) -> None:
        variants = (
            ("1", "4e-28", "4e-28", "1", "8e-28"),
            ("4e-28", "4e-28", "1", "8e-28", "1"),
        )
        expected = {"custodian/tests/test_a.py": 1, "custodian/tests/test_b.py": 2}
        contexts = (
            Context(),
            Context(prec=3),
            Context(prec=3, Emin=-1, Emax=1, clamp=1),
        )
        with tempfile.TemporaryDirectory() as temporary:
            for variant in variants:
                paths = self.write_inputs(
                    Path(temporary),
                    {
                        "tie.xml": junit(
                            *(
                                f"custodian.tests.test_{name} {value}"
                                for name, value in zip("aaabb", variant, strict=True)
                            )
                        )
                    },
                )
                rendered = []
                for context in contexts:
                    with (
                        self.subTest(variant=variant, context=context),
                        localcontext(context),
                    ):
                        totals, _ = self.generator.read_inputs(paths)
                        self.assertEqual(
                            totals,
                            dict.fromkeys(
                                expected, Decimal("1.0000000000000000000000000008")
                            ),
                        )
                        table = self.generator.build_table(paths, 2)
                        self.assertEqual(table["modules"], expected)
                        self.assertEqual(
                            list(self.generator.assign_parts(totals, 2).items()),
                            list(expected.items()),
                        )
                        rendered.append(self.generator.render_table(table))
                self.assertEqual(rendered, [rendered[0]] * len(contexts))

    def test_B2_assignment_running_totals_ignore_ambient_context(self) -> None:
        times = {
            f"custodian/tests/test_{name}.py": Decimal(time)
            for name, time in (
                ("a", "1.0000000000000000000000000008"),
                ("b", "1.0000000000000000000000000004"),
                ("c", "1e-29"),
                ("d", "1e-29"),
            )
        }
        expected = {
            "custodian/tests/test_a.py": 1,
            "custodian/tests/test_b.py": 2,
            "custodian/tests/test_c.py": 2,
            "custodian/tests/test_d.py": 2,
        }
        with localcontext(Context(prec=3, Emin=-1, Emax=1)):
            self.assertEqual(self.generator.assign_parts(times, 2), expected)

    def test_B2_decimal_platform_limit_is_refused_exactly(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            paths = self.write_inputs(
                Path(temporary),
                {"limit.xml": junit(f"custodian.tests.test_a 1e{MAX_EMAX}")},
            )
            with self.assertRaises(self.generator.TableError) as caught:
                self.generator.build_table(paths, 1)
            self.assertEqual(
                str(caught.exception),
                "testcase times exceed exact decimal context limits",
            )

    def test_N2_generator_writes_source_bound_duration_evidence(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            paths = self.write_inputs(
                folder,
                {
                    "times.xml": junit(
                        "custodian.tests.test_a 0.1", "custodian.tests.test_a 0.2"
                    )
                },
            )
            output, evidence = folder / "table.json", folder / "seconds.json"
            self.assertEqual(
                self.generator.main(
                    [
                        "--parts",
                        "1",
                        "--output",
                        str(output),
                        "--durations-output",
                        str(evidence),
                        *map(str, paths),
                    ]
                ),
                0,
            )
            document = json.loads(evidence.read_text(encoding="utf-8"))
            self.assertEqual(
                document,
                {
                    "inputs": self.generator.build_table(paths, 1)["inputs"],
                    "seconds": {"custodian/tests/test_a.py": "0.3"},
                },
            )

    def test_plain_command_still_needs_junit(self) -> None:
        err = StringIO()
        with redirect_stderr(err), self.assertRaises(SystemExit) as caught:
            self.generator.main(["--parts", "2", "--output", "unused"])
        self.assertEqual(caught.exception.code, 2)
        self.assertIn("the following arguments are required: junit", err.getvalue())

    def test_plain_custodian_table_reproduces_exact_bytes(self) -> None:
        evidence = json.loads(
            (support.SCRIPTS / "custodian_part_durations.json").read_text()
        )
        # The original junit files are not committed. Supply only their recorded
        # totals and identities at the reader boundary, then run the plain CLI.
        cases = {k: [Decimal(v)] for k, v in evidence["seconds"].items()}
        with (
            tempfile.TemporaryDirectory() as directory,
            patch.object(
                self.generator, "_read_cases", return_value=(cases, evidence["inputs"])
            ),
        ):
            output = Path(directory) / "table.json"
            from custodian_part_support import CUSTODIAN_COUNT

            argv = [
                "--parts",
                str(CUSTODIAN_COUNT),
                "--output",
                str(output),
                "original.xml",
            ]
            self.assertEqual(self.generator.main(argv), 0)
            self.assertEqual(
                output.read_bytes(),
                (support.SCRIPTS / "custodian_part_table.json").read_bytes(),
            )

    def test_duration_input_rebuilds_the_same_bytes_without_junit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            paths = self.write_inputs(
                folder,
                {
                    "times.xml": junit(
                        "custodian.tests.test_a 2.01", "custodian.tests.test_b 1.02"
                    )
                },
            )
            output, durations = folder / "table.json", folder / "seconds.json"
            argv = ["--parts", "2", "--output", str(output)]
            self.assertEqual(
                self.generator.main(
                    [*argv, "--durations-output", str(durations), *map(str, paths)]
                ),
                0,
            )
            original, evidence = output.read_bytes(), durations.read_bytes()
            result = subprocess.run(
                [
                    sys.executable,
                    str(support.SCRIPTS / "custodian_part_table.py"),
                    *argv,
                    "--durations-input",
                    str(durations),
                ],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(output.read_bytes(), original)
            self.assertEqual(durations.read_bytes(), evidence)

    def test_duration_input_and_product_weights_are_mutually_exclusive(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            self.weighted_inputs(folder)
            err = StringIO()
            with redirect_stderr(err), self.assertRaises(SystemExit) as caught:
                self.generator.main(
                    [
                        "--parts",
                        "2",
                        "--output",
                        str(folder / "table.json"),
                        "--durations-input",
                        str(folder / "durations.json"),
                        "--product-weights",
                        str(folder / "durations.json"),
                        str(folder / "hosted.json"),
                        str(folder / "local.json"),
                    ]
                )
            self.assertEqual(caught.exception.code, 2)
            self.assertIn("not allowed with argument", err.getvalue())
            self.assertFalse((folder / "table.json").exists())

    def run_weighted(
        self, folder: Path, *junit_paths: Path
    ) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [
                sys.executable,
                str(support.SCRIPTS / "custodian_part_table.py"),
                "--parts",
                "2",
                "--output",
                str(folder / "table.json"),
                "--durations-output",
                str(folder / "combined.json"),
                "--product-weights",
                str(folder / "durations.json"),
                str(folder / "hosted.json"),
                str(folder / "local.json"),
                *map(str, junit_paths),
            ],
            capture_output=True,
            text=True,
        )

    def weighted_inputs(self, folder: Path) -> Path:
        previous = {
            "inputs": [{"name": "first.xml", "sha256": "a" * 64}],
            "seconds": {"test_a.py": "6.000", "test_b.py": "2.00"},
        }
        measured = {
            "format": 1,
            "commit": "b" * 40,
            "modules": {"test_a.py": 1, "test_b.py": 2, "test_c.py": 3},
        }
        for name, values in (("hosted", "162"), ("local", "342")):
            seconds = {str(i): v for i, v in enumerate(values, 1)}
            (folder / f"{name}.json").write_text(
                json.dumps({**measured, "seconds": seconds})
            )
        (folder / "durations.json").write_text(json.dumps(previous))
        return self.write_inputs(folder, {"new.xml": junit("test_c 1.5")})[0]

    def test_product_weights_append_once_and_replay_without_junit(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            extra = self.weighted_inputs(folder)
            result = self.run_weighted(folder, extra)
            self.assertEqual(result.returncode, 0, result.stderr)
            table_path = folder / "table.json"
            original = table_path.read_bytes()
            table = json.loads(original)
            previous = json.loads((folder / "durations.json").read_text())
            combined = json.loads((folder / "combined.json").read_text())
            _, inputs = self.generator.read_inputs([extra])
            self.assertEqual(combined["inputs"], previous["inputs"] + inputs)
            self.assertEqual(table["inputs"], combined["inputs"])
            self.assertEqual(
                combined["seconds"], {**previous["seconds"], "test_c.py": "1.5"}
            )
            self.assertEqual(
                table["modules"], {"test_a.py": 2, "test_b.py": 1, "test_c.py": 2}
            )
            (folder / "durations.json").write_text(json.dumps(combined))
            result = self.run_weighted(folder)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(table_path.read_bytes(), original)

    def test_appending_an_already_timed_module_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            extra = self.weighted_inputs(folder)
            extra.write_text(junit("test_c 1.5", "test_a 6.0"))
            result = self.run_weighted(folder, extra)
            self.assertEqual(result.returncode, 2)
            self.assertEqual(
                result.stderr.strip(), "module appears in more than one input file"
            )
            self.assertFalse((folder / "combined.json").exists())
            self.assertFalse((folder / "table.json").exists())

    def test_invalid_duration_evidence_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            extra = self.weighted_inputs(folder)
            path = folder / "durations.json"
            document = json.loads(path.read_text())
            for key, value in (
                ("seconds", []),
                ("inputs", [{}]),
                ("seconds", {**document["seconds"], "test_a.py": 6}),
                ("extra", True),
            ):
                with self.subTest(key=key, value=value):
                    path.write_text(json.dumps({**document, key: value}))
                    result = self.run_weighted(folder, extra)
                    self.assertEqual(result.returncode, 2)
                    self.assertEqual(result.stderr.strip(), "durations required shape")

    def test_equal_times_break_toward_the_lowest_part(self) -> None:
        assigned = self.generator.assign_parts(
            {
                "custodian/tests/test_c.py": Decimal("5"),
                "custodian/tests/test_a.py": Decimal("5"),
                "custodian/tests/test_b.py": Decimal("5"),
            },
            2,
        )
        self.assertEqual(
            assigned,
            {
                "custodian/tests/test_a.py": 1,
                "custodian/tests/test_b.py": 2,
                "custodian/tests/test_c.py": 1,
            },
        )

    def test_a_module_joins_the_smallest_running_total(self) -> None:
        assigned = self.generator.assign_parts(
            {
                "custodian/tests/test_a.py": Decimal("10"),
                "custodian/tests/test_b.py": Decimal("3"),
                "custodian/tests/test_c.py": Decimal("3"),
            },
            2,
        )
        self.assertEqual(assigned["custodian/tests/test_a.py"], 1)
        self.assertEqual(assigned["custodian/tests/test_c.py"], 2)

    def test_longer_modules_are_placed_before_shorter_ones(self) -> None:
        assigned = self.generator.assign_parts(
            {
                "custodian/tests/test_a.py": Decimal("1"),
                "custodian/tests/test_b.py": Decimal("9"),
                "custodian/tests/test_c.py": Decimal("8"),
            },
            2,
        )
        self.assertEqual(assigned["custodian/tests/test_b.py"], 1)
        self.assertEqual(assigned["custodian/tests/test_a.py"], 2)

    def test_the_same_inputs_render_the_same_bytes(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            documents = {
                "b.xml": junit("custodian.tests.test_b 2"),
                "a.xml": junit("custodian.tests.test_a 1"),
            }
            first = folder / "first.json"
            second = folder / "second.json"
            forward = self.write_inputs(folder, documents)
            reverse = list(reversed(forward))
            self.assertEqual(
                self.generator.main(
                    ["--parts", "2", "--output", str(first), *map(str, forward)]
                ),
                0,
            )
            self.assertEqual(
                self.generator.main(
                    ["--parts", "2", "--output", str(second), *map(str, forward)]
                ),
                0,
            )
            self.assertEqual(first.read_bytes(), second.read_bytes())
            reversed_table = self.generator.build_table(reverse, 2)
            forward_table = self.generator.build_table(forward, 2)
            self.assertEqual(reversed_table["modules"], forward_table["modules"])

    def test_missing_time_is_refused(self) -> None:
        with self.assertRaisesRegex(
            self.generator.TableError, "testcase time is missing"
        ):
            self.generator.parse_time(None)

    def test_negative_time_is_refused(self) -> None:
        with self.assertRaisesRegex(
            self.generator.TableError, "testcase time is negative"
        ):
            self.generator.parse_time("-0.1")

    def test_non_finite_time_is_refused(self) -> None:
        with self.assertRaisesRegex(
            self.generator.TableError, "testcase time is not finite"
        ):
            self.generator.parse_time("NaN")

    def test_unparsable_time_is_refused(self) -> None:
        with self.assertRaisesRegex(
            self.generator.TableError, "testcase time is not a decimal"
        ):
            self.generator.parse_time("soon")

    def test_a_module_in_two_files_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            paths = self.write_inputs(
                Path(temporary),
                {
                    "one.xml": junit("custodian.tests.test_a 1"),
                    "two.xml": junit("custodian.tests.test_a 1"),
                },
            )
            with self.assertRaisesRegex(
                self.generator.TableError,
                "module appears in more than one input file",
            ):
                self.generator.read_inputs(paths)

    def test_an_input_with_no_testcase_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            paths = self.write_inputs(
                Path(temporary),
                {"empty.xml": "<testsuites></testsuites>"},
            )
            with self.assertRaisesRegex(
                self.generator.TableError, "input has no testcase"
            ):
                self.generator.read_inputs(paths)

    def test_parts_below_one_are_refused(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            paths = self.write_inputs(
                Path(temporary),
                {"one.xml": junit("custodian.tests.test_a 1")},
            )
            with self.assertRaisesRegex(
                self.generator.TableError, "--parts is below 1"
            ):
                self.generator.build_table(paths, 0)

    def test_more_parts_than_modules_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            paths = self.write_inputs(
                Path(temporary),
                {"one.xml": junit("custodian.tests.test_a 1")},
            )
            with self.assertRaisesRegex(
                self.generator.TableError,
                "--parts is greater than the module count",
            ):
                self.generator.build_table(paths, 2)

    def test_an_empty_part_is_refused(self) -> None:
        with self.assertRaisesRegex(
            self.generator.TableError, "assignment has an empty part"
        ):
            self.generator.refuse_empty_part({"custodian/tests/test_a.py": 1}, 2)

    def test_malformed_xml_is_refused(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            paths = self.write_inputs(Path(temporary), {"bad.xml": "<testcase"})
            with self.assertRaisesRegex(
                self.generator.TableError, "input is not junit XML"
            ):
                self.generator.read_inputs(paths)


@st.composite
def module_times(draw: st.DrawFn) -> tuple[dict[str, Decimal], int]:
    rows = draw(
        st.lists(
            st.tuples(
                st.text(alphabet="abcdefghij", min_size=1, max_size=6),
                st.integers(min_value=0, max_value=1000),
            ),
            min_size=1,
            max_size=8,
            unique_by=lambda item: item[0],
        )
    )
    parts = draw(st.integers(min_value=1, max_value=len(rows)))
    times = {f"custodian/tests/test_{name}.py": Decimal(value) for name, value in rows}
    return times, parts


class CustodianPartTableProperties(unittest.TestCase):
    def setUp(self) -> None:
        script = support.ROOT / "scripts" / "custodian_part_table.py"
        self.assertTrue(script.is_file(), "custodian_part_table.py is missing")
        self.generator = importlib.import_module("custodian_part_table")

    @settings(deadline=None)
    @given(module_times())
    def test_every_module_is_in_one_nonempty_part(
        self, case: tuple[dict[str, Decimal], int]
    ) -> None:
        times, parts = case
        # B1: zeros remain accepted; an independent integer greedy result decides
        # whether build_table must succeed or give the exact empty-part refusal.
        loads = [0] * parts
        expected = {}
        for path in sorted(
            sorted(times), key=lambda path: int(times[path]), reverse=True
        ):
            index = min(range(parts), key=lambda index: (loads[index], index))
            expected[path] = index + 1
            loads[index] += int(times[path])
        with tempfile.TemporaryDirectory() as temporary:
            input_path = Path(temporary) / "property.xml"
            input_path.write_text(
                junit(
                    *(
                        f"{module.removesuffix('.py').replace('/', '.')} {time}"
                        for module, time in times.items()
                    )
                ),
                encoding="utf-8",
            )
            if set(expected.values()) != set(range(1, parts + 1)):
                with self.assertRaises(self.generator.TableError) as caught:
                    self.generator.build_table([input_path], parts)
                self.assertEqual(str(caught.exception), "assignment has an empty part")
                return
            assigned = self.generator.build_table([input_path], parts)["modules"]
        self.assertEqual(assigned, expected)
        self.assertEqual(set(assigned), set(times))
        self.assertEqual(len(assigned), len(set(times)))
        self.assertEqual(set(assigned.values()), set(range(1, parts + 1)))
        totals = [Decimal(0)] * parts
        for path, part in assigned.items():
            totals[part - 1] += times[path]
        average = sum(times.values(), Decimal(0)) / parts
        self.assertLessEqual(max(totals), max(times.values()) + average)
