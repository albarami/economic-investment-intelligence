"""Source guards for the captured-metadata pin refusal."""

from __future__ import annotations

import ast
from pathlib import Path

from eii_custodian.publicdata.benchmarks import fetch as benchmark_fetch

_PARENT = "_fetch_benchmark"
_FUNCTION = "captured_metadata"
_REASON = "benchmark_validation_failed"
_LOAD = "certificate_pins.load_capture"


def _source_tree() -> ast.Module:
    location = benchmark_fetch.__file__
    if not isinstance(location, str):
        raise AssertionError(f"{_FUNCTION} is missing its module file")
    path = Path(location)
    return ast.parse(path.read_text(encoding="utf-8"), filename=path.as_posix())


def _single_function(tree: ast.AST, name: str) -> ast.FunctionDef:
    found = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == name
    ]
    assert len(found) == 1, f"{name} is missing as a single function"
    return found[0]


def _nested_function(parent: ast.FunctionDef, name: str) -> ast.FunctionDef:
    found = [
        node
        for node in parent.body
        if isinstance(node, ast.FunctionDef) and node.name == name
    ]
    assert len(found) == 1, f"{name} is missing as a function nested in {parent.name}"
    return found[0]


def _captured_metadata(tree: ast.AST) -> ast.FunctionDef:
    return _nested_function(_single_function(tree, _PARENT), _FUNCTION)


def _own_nodes(function: ast.FunctionDef) -> list[ast.AST]:
    """Statements of the function, excluding nested functions and classes."""
    nodes: list[ast.AST] = []

    def visit(node: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(
                child,
                ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda,
            ):
                continue
            nodes.append(child)
            visit(child)

    visit(function)
    return nodes


def _pin_is_none(test: ast.expr) -> bool:
    return (
        isinstance(test, ast.Compare)
        and isinstance(test.left, ast.Name)
        and test.left.id == "pin"
        and len(test.ops) == 1
        and isinstance(test.ops[0], ast.Is)
        and len(test.comparators) == 1
        and isinstance(test.comparators[0], ast.Constant)
        and test.comparators[0].value is None
    )


def _refuse_validation(statement: ast.stmt) -> bool:
    if not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
        return False
    call = statement.value
    if call.keywords or len(call.args) != 1:
        return False
    argument = call.args[0]
    return (
        isinstance(call.func, ast.Name)
        and call.func.id == "refuse"
        and isinstance(argument, ast.Constant)
        and argument.value == _REASON
    )


def _missing_pin_refusals(function: ast.FunctionDef) -> list[ast.If]:
    refusals: list[ast.If] = []
    for node in _own_nodes(function):
        if not isinstance(node, ast.If) or node.orelse or len(node.body) != 1:
            continue
        if _pin_is_none(node.test) and _refuse_validation(node.body[0]):
            refusals.append(node)
    return refusals


def _is_load_capture(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return False
    owner = node.func.value
    return (
        node.func.attr == "load_capture"
        and isinstance(owner, ast.Name)
        and owner.id == "certificate_pins"
    )


def _load_capture_calls(function: ast.FunctionDef) -> list[ast.Call]:
    return [
        node
        for node in _own_nodes(function)
        if isinstance(node, ast.Call) and _is_load_capture(node)
    ]


def _pin_is_none_tests(function: ast.FunctionDef) -> list[ast.If]:
    return [
        node
        for node in ast.walk(function)
        if isinstance(node, ast.If) and _pin_is_none(node.test)
    ]


def test_captured_metadata_holds_no_assert() -> None:
    found = [
        node
        for node in ast.walk(_captured_metadata(_source_tree()))
        if isinstance(node, ast.Assert)
    ]
    assert not found, (
        f"{_FUNCTION} is missing a body with no assert"
        f" (assert at line {found[0].lineno})"
    )


def test_captured_metadata_refuses_missing_pin_before_load() -> None:
    function = _captured_metadata(_source_tree())
    refusals = _missing_pin_refusals(function)
    own_calls = _load_capture_calls(function)
    every_call = [node for node in ast.walk(function) if _is_load_capture(node)]
    pin_tests = _pin_is_none_tests(function)
    assert len(refusals) == 1, (
        f"{_FUNCTION} is missing the single closed refusal of a missing pin"
    )
    assert len(pin_tests) == 1, f"{_FUNCTION} is missing a single pin-is-none test"
    assert len(own_calls) == 1 and len(every_call) == 1, (
        f"{_FUNCTION} is missing the single {_LOAD} call"
    )
    assert refusals[0].lineno < own_calls[0].lineno, (
        f"{_FUNCTION} is missing the closed refusal before {_LOAD}"
    )
