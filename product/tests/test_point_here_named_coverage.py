"""Every named-release group is explicit, complete and disjoint."""

import ast
from collections import Counter
from pathlib import Path

from product.tests.point_here_named_support import _RELEASES


def test_named_release_groups_cover_every_release_once():
    names = []
    for path in sorted(Path(__file__).parent.glob("test_point_here_named*.py")):
        for node in ast.parse(path.read_text()).body:
            if not isinstance(node, ast.FunctionDef) or node.name != (
                "test_every_fact_of_an_honest_answer_is_named_by_a_slot"
            ):
                continue
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Call) and ast.unparse(decorator.func) == (
                    "pytest.mark.parametrize"
                ):
                    assert ast.literal_eval(decorator.args[0]) == "name"
                    assert isinstance(decorator.args[1], ast.List), (
                        "release groups must be literal lists"
                    )
                    names.extend(ast.literal_eval(decorator.args[1]))
    assert Counter(names) == Counter(["wide", "homes", *_RELEASES]), (
        "release groups must cover every release exactly once"
    )
