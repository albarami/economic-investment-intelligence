"""What a serving process keeps for life leaves the full memory clean-ups."""

import ast
import subprocess
import sys
from pathlib import Path

import pytest

from eii_product import kept
from eii_product.api.area_context import ReadOnce
from eii_product.tools import plot_index

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def settled(monkeypatch):
    """Count the calls that take the held objects out; none is really made."""
    calls = []
    monkeypatch.setattr(kept, "_serving", False)
    monkeypatch.setattr(kept.gc, "freeze", lambda: calls.append(1))
    return calls


def test_a_process_that_does_not_serve_for_life_settles_nothing(settled):
    assert ReadOnce(lambda: [1])() == [1]
    kept.settle()
    assert settled == []


def test_a_kept_read_settles_once_and_a_refused_read_never(settled):
    kept.serve_for_life()
    answers = iter([ValueError("refused"), ["kept"]])

    def read():
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    once = ReadOnce(read)
    with pytest.raises(ValueError, match="refused"):
        once()
    assert settled == []
    assert once() is once()
    assert settled == [1]


def test_the_plot_index_settles_when_its_tables_stand(settled, monkeypatch):
    kept.serve_for_life()
    monkeypatch.setattr(plot_index, "prepare_areas", lambda *_: None)
    monkeypatch.setattr(plot_index, "build_tables", lambda *_: {})
    index = plot_index.PlotIndex(ROOT, {}, {})
    index.start()
    index.join()
    assert index.ready() == {} and settled == [1]


def test_a_failed_plot_index_settles_nothing(settled, monkeypatch):
    def refuse(*_):
        raise ValueError("refused")

    kept.serve_for_life()
    monkeypatch.setattr(plot_index, "prepare_areas", refuse)
    index = plot_index.PlotIndex(ROOT, {}, {})
    index.start()
    index.join()
    assert index.ready() is None and settled == []


PROGRAM = """
import gc
from eii_product import kept
from eii_product.api.area_context import ReadOnce

kept.serve_for_life()
once = ReadOnce(lambda: [[number] for number in range(100_000)])
value = once()
held = {id(row) for row in value}
assert gc.get_freeze_count() >= 100_000
assert not any(id(item) in held for item in gc.get_objects())
request = [["later"]]
assert any(item is request for item in gc.get_objects())
assert once() is value and value[99_999] == [99_999]
"""


def test_the_real_clean_up_no_longer_visits_a_kept_value_only():
    # A process of its own: what is settled stays so until the process ends.
    subprocess.run([sys.executable, "-P", "-c", PROGRAM], check=True, timeout=120)


def test_the_installed_entry_says_it_before_and_settles_after_the_application():
    tree = ast.parse((ROOT / "scripts/operations/serve.py").read_text("utf-8"))
    main = next(
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef) and node.name == "main"
    )
    calls = sorted(
        (
            node.lineno,
            node.func.id if isinstance(node.func, ast.Name) else node.func.attr,
        )
        for node in ast.walk(main)
        if isinstance(node, ast.Call)
        and (
            (
                (isinstance(node.func, ast.Name))
                and node.func.id in {"serve_for_life", "create_app", "settle"}
            )
            or (
                isinstance(node.func, ast.Attribute)
                and node.func.attr in {"set_threshold", "run"}
            )
        )
    )
    assert [name for _, name in calls] == [
        "serve_for_life",
        "create_app",
        "settle",
        "set_threshold",
        "run",
    ]
