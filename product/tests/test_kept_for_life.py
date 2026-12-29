"""What a serving process keeps for life leaves the full memory clean-ups."""

import ast
import subprocess
import sys
import threading
from pathlib import Path

import pytest

from eii_product import kept
from eii_product.api.area_context import ReadOnce
from eii_product.tools import plot_index

ROOT = Path(__file__).resolve().parents[2]
LIMIT = 30  # seconds: a fault in the helper fails here and never hangs the part


def _end(index):
    """Wait for the thread of an index, and never without a limit."""
    index.join(LIMIT)
    assert not index._thread.is_alive(), "the index did not end in time"


class _OlderIndex:
    """An index whose thread began before this test counted freeze calls."""

    def __init__(self, index, release, outcome):
        self._index = index
        self._release = release
        self._outcome = outcome
        self._told = False

    def waits(self):
        """Whether the older thread still stands at settle."""
        return self._index._thread.is_alive() and not self._outcome

    def settle_now(self):
        """Let the older thread settle and end; what failed there is raised here."""
        if self._told:
            return
        self._release.set()
        _end(self._index)
        self._told = True
        assert self._outcome, "the older index did not reach settle"
        if self._outcome[0] is not None:
            raise self._outcome[0]


@pytest.fixture
def older_index(monkeypatch):
    """Hold an index thread at settle until the test lets it go."""
    entered = threading.Event()
    release = threading.Event()
    outcome = []
    real_settle = plot_index.settle
    monkeypatch.setattr(plot_index, "prepare_areas", lambda *_: None)
    monkeypatch.setattr(plot_index, "build_tables", lambda *_: {})
    index = plot_index.PlotIndex(ROOT, {}, {})

    def held_settle():
        # An index that another application left behind passes and signals nothing.
        if threading.current_thread() is not index._thread:
            real_settle()
            return
        failure = None
        try:
            entered.set()
            assert release.wait(LIMIT), "the older index was never let go"
            real_settle()
        except BaseException as error:
            failure = error
        outcome.append(failure)

    monkeypatch.setattr(plot_index, "settle", held_settle)
    held = _OlderIndex(index, release, outcome)
    index.start()
    try:
        assert entered.wait(LIMIT), "the older index did not reach settle in time"
        yield held
    finally:
        held.settle_now()
        monkeypatch.setattr(plot_index, "settle", kept.settle)


@pytest.fixture
def settled(monkeypatch, request):
    """Count freeze calls of this test thread and of threads begun in the test."""
    if "older_index" in request.fixturenames:
        request.getfixturevalue("older_index")
    calls = []
    owner = threading.current_thread()
    born_before = frozenset(threading.enumerate())

    def freeze():
        current = threading.current_thread()
        if current is owner or current not in born_before:
            calls.append(1)

    # Undone in the other order: nobody serves any more when the real freeze is back.
    monkeypatch.setattr(kept.gc, "freeze", freeze)
    monkeypatch.setattr(kept, "_serving", False)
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
    _end(index)
    assert index.ready() == {} and settled == [1]


def test_a_failed_plot_index_settles_nothing(settled, monkeypatch):
    def refuse(*_):
        raise ValueError("refused")

    kept.serve_for_life()
    monkeypatch.setattr(plot_index, "prepare_areas", refuse)
    index = plot_index.PlotIndex(ROOT, {}, {})
    index.start()
    _end(index)
    assert index.ready() is None and settled == []


def test_an_older_index_does_not_add_to_the_plot_index_count(
    settled, older_index, monkeypatch
):
    kept.serve_for_life()
    older_index.settle_now()
    monkeypatch.setattr(plot_index, "prepare_areas", lambda *_: None)
    monkeypatch.setattr(plot_index, "build_tables", lambda *_: {})
    monkeypatch.setattr(plot_index, "settle", kept.settle)
    index = plot_index.PlotIndex(ROOT, {}, {})
    index.start()
    _end(index)
    assert index.ready() == {} and settled == [1]


def test_an_older_index_does_not_add_to_the_kept_read_count(settled, older_index):
    kept.serve_for_life()
    older_index.settle_now()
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


def test_an_older_index_does_not_add_to_the_failed_index_count(
    settled, older_index, monkeypatch
):
    def refuse(*_):
        raise ValueError("refused")

    kept.serve_for_life()
    older_index.settle_now()
    monkeypatch.setattr(plot_index, "prepare_areas", refuse)
    monkeypatch.setattr(plot_index, "settle", kept.settle)
    index = plot_index.PlotIndex(ROOT, {}, {})
    index.start()
    _end(index)
    assert index.ready() is None and settled == []


def test_another_caller_passes_and_does_not_let_the_older_index_go(older_index):
    other = threading.Thread(target=plot_index.settle, daemon=True)
    other.start()
    other.join(LIMIT)
    assert not other.is_alive(), "the other caller was held"
    assert older_index.waits()


def test_a_failure_of_the_older_index_is_raised_in_the_test(
    settled, older_index, monkeypatch
):
    def refuse():
        raise ValueError("invented failure")

    kept.serve_for_life()
    monkeypatch.setattr(kept.gc, "freeze", refuse)
    with pytest.raises(ValueError, match="invented failure"):
        older_index.settle_now()
    assert settled == []


def test_an_index_of_this_test_that_settles_twice_is_counted_twice(
    settled, monkeypatch
):
    kept.serve_for_life()
    real_settle = plot_index.settle

    def twice():
        real_settle()
        real_settle()

    monkeypatch.setattr(plot_index, "prepare_areas", lambda *_: None)
    monkeypatch.setattr(plot_index, "build_tables", lambda *_: {})
    monkeypatch.setattr(plot_index, "settle", twice)
    index = plot_index.PlotIndex(ROOT, {}, {})
    index.start()
    _end(index)
    assert index.ready() == {} and settled == [1, 1]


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
