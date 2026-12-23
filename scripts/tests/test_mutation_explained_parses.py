"""Keep the real mutation ledger in ordinary unittest discovery (S2-T43)."""

import importlib
import re
import tomllib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

LEDGER = Path(__file__).resolve().parents[1] / "mutation_explained.toml"


def check_ledger(path: Path) -> None:
    """Parse and check the ledger shape consumed by mutation.judge."""
    # judge is importable without mutmut, but returns a verdict, not parsed rows.
    # Use tomllib for shape inspection and the real judge for runner compatibility.
    document = tomllib.loads(path.read_text(encoding="utf-8"))
    if set(document) != {"survivors"}:
        raise ValueError("Ledger must contain only the survivors array")
    rows = document["survivors"]
    if not isinstance(rows, list) or not rows:
        raise ValueError("Ledger must contain at least one survivor row")
    for row in rows:
        if not isinstance(row, dict) or set(row) != {"module", "mutation", "reason"}:
            raise ValueError("Survivor rows need module, mutation and reason")
        if any(
            not isinstance(value, str) or not value.strip() for value in row.values()
        ):
            raise ValueError("Survivor fields must be nonempty strings")
    runner = importlib.import_module("scripts.mutation")
    if runner.judge(rows, path) != 0:
        raise ValueError("Ledger rows must be accepted by the mutation runner")


class MutationExplainedParsesTests(unittest.TestCase):
    def assert_refused(self, text: str, error: type[Exception], message: str) -> None:
        with TemporaryDirectory(prefix="synthetic-ledger-") as temporary:
            copy = Path(temporary) / "mutation_explained.toml"
            copy.write_text(text, encoding="utf-8")
            with self.assertRaisesRegex(error, rf"^{re.escape(message)}$"):
                check_ledger(copy)

    def assert_module_overwrite(self, text: str) -> None:
        # Both plants repeat module, at different positions in the real ledger.
        lines = text.splitlines()
        repeated = [
            n for n, line in enumerate(lines, 1) if line.startswith("module = ")
        ][1]
        column = len(lines[repeated - 1]) + 1
        self.assert_refused(
            text,
            tomllib.TOMLDecodeError,
            f"Cannot overwrite a value (at line {repeated}, column {column})",
        )

    def test_real_repository_ledger_parses(self) -> None:
        check_ledger(LEDGER)

    def test_duplicate_key_inside_row_is_refused(self) -> None:
        text = LEDGER.read_text(encoding="utf-8")
        broken = text.replace(
            "[[survivors]]\n",
            '[[survivors]]\nmodule = "synthetic-duplicate"\n',
            1,
        )
        self.assertNotEqual(broken, text)
        self.assert_module_overwrite(broken)

    def test_removed_row_header_is_refused(self) -> None:
        text = LEDGER.read_text(encoding="utf-8")
        prefix, first_row, rest = text.split("[[survivors]]", 2)
        broken = prefix + "[[survivors]]" + first_row + rest
        self.assert_module_overwrite(broken)

    def test_stray_key_without_header_is_refused(self) -> None:
        text = LEDGER.read_text(encoding="utf-8")
        broken = 'reason = "Synthetic stray line without a row header."\n' + text
        self.assert_refused(
            broken, ValueError, "Ledger must contain only the survivors array"
        )

    def test_invalid_runner_shapes_are_refused(self) -> None:
        valid_row = (
            'module = "synthetic/module.py"\n'
            'mutation = "synthetic diff"\n'
            'reason = "Synthetic shape fixture."\n'
        )
        valid = "[[survivors]]\n" + valid_row
        array = "Ledger must contain at least one survivor row"
        row = "Survivor rows need module, mutation and reason"
        field_error = "Survivor fields must be nonempty strings"
        invalid = [
            ("", "Ledger must contain only the survivors array"),
            ("survivors = []\n", array),
            ('survivors = "wrong type"\n', array),
            ('survivors = ["wrong row type"]\n', row),
            ("[survivors]\n" + valid_row, array),
        ]
        for field in ("module", "mutation", "reason"):
            line = next(
                line for line in valid.splitlines(True) if line.startswith(field)
            )
            invalid.extend(
                (
                    (valid.replace(line, ""), row),
                    (valid.replace(line, field + " = 1\n"), field_error),
                    (valid.replace(line, field + ' = " "\n'), field_error),
                )
            )
        for text, message in invalid:
            with self.subTest(text=text):
                self.assert_refused(text, ValueError, message)


if __name__ == "__main__":
    unittest.main()
