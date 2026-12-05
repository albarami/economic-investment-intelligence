"""Prove the custodian part-table generator and its refusals."""

from __future__ import annotations

import importlib
import sys
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path

import runner_support as support
from hypothesis import given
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

    @given(module_times())
    def test_every_module_is_in_one_nonempty_part(
        self, case: tuple[dict[str, Decimal], int]
    ) -> None:
        times, parts = case
        assigned = self.generator.assign_parts(times, parts)
        self.assertEqual(set(assigned), set(times))
        self.assertEqual(len(assigned), len(set(times)))
        self.assertEqual(set(assigned.values()), set(range(1, parts + 1)))
        totals = [Decimal(0)] * parts
        for path, part in assigned.items():
            totals[part - 1] += times[path]
        average = sum(times.values(), Decimal(0)) / parts
        self.assertLessEqual(max(totals), max(times.values()) + average)
