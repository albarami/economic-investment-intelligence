"""Source guards for the captured-metadata pin refusal."""

from __future__ import annotations

import ast
from pathlib import Path

from eii_custodian.publicdata.benchmarks import fetch as benchmark_fetch

_PARENT = "_fetch_benchmark"
_FUNCTION = "captured_metadata"
_REASON = "benchmark_validation_failed"
_LOAD = "certificate_pins.load_capture"
_LOADER = "load_capture"
_REFUSE = "refuse"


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
        and call.func.id == _REFUSE
        and isinstance(argument, ast.Constant)
        and argument.value == _REASON
    )


def _not_attempted(test: ast.expr) -> bool:
    return (
        isinstance(test, ast.UnaryOp)
        and isinstance(test.op, ast.Not)
        and isinstance(test.operand, ast.Name)
        and test.operand.id == "attempted"
    )


def _attempt_blocks(function: ast.FunctionDef) -> list[ast.If]:
    return [
        statement
        for statement in function.body
        if isinstance(statement, ast.If) and _not_attempted(statement.test)
    ]


def _attempted_true(statement: ast.stmt) -> bool:
    if not isinstance(statement, ast.Assign) or len(statement.targets) != 1:
        return False
    target = statement.targets[0]
    value = statement.value
    return (
        isinstance(target, ast.Name)
        and target.id == "attempted"
        and isinstance(value, ast.Constant)
        and value.value is True
    )


def _pin_refusal_if(statement: ast.stmt) -> ast.If | None:
    if not isinstance(statement, ast.If) or statement.orelse:
        return None
    if not _pin_is_none(statement.test) or len(statement.body) != 1:
        return None
    return statement


def _assigned_capture_call(statement: ast.stmt) -> ast.Call | None:
    if not isinstance(statement, ast.Assign) or len(statement.targets) != 1:
        return None
    target = statement.targets[0]
    value = statement.value
    if not isinstance(target, ast.Name) or target.id != "capture":
        return None
    if not isinstance(value, ast.Call) or not isinstance(value.func, ast.Attribute):
        return None
    owner = value.func.value
    if (
        value.func.attr != _LOADER
        or not isinstance(owner, ast.Name)
        or owner.id != "certificate_pins"
    ):
        return None
    return value


def _assert_exact_shape(function: ast.FunctionDef) -> ast.Call:
    blocks = _attempt_blocks(function)
    assert len(blocks) == 1, (
        f"{_FUNCTION} is missing the single direct if-not-attempted statement"
    )
    block = blocks[0]
    assert not block.orelse, (
        f"{_FUNCTION} is missing an else-free if-not-attempted statement"
    )
    body = block.body
    assert len(body) >= 3, (
        f"{_FUNCTION} is missing the three leading statements of the attempt block"
    )
    assert _attempted_true(body[0]), (
        f"{_FUNCTION} is missing the assignment attempted = True"
    )
    refusal = _pin_refusal_if(body[1])
    assert refusal is not None, f"{_FUNCTION} is missing the direct missing-pin refusal"
    assert _refuse_validation(refusal.body[0]), (
        f"{_FUNCTION} is missing the call refuse({_REASON!r})"
    )
    call = _assigned_capture_call(body[2])
    assert call is not None, f"{_FUNCTION} is missing the capture assignment of {_LOAD}"
    return call


def _alias_bound_name(alias: ast.alias) -> str:
    if alias.asname is not None:
        return alias.asname
    return alias.name.split(".", 1)[0]


def _other_refuse_bindings(tree: ast.AST) -> list[ast.AST]:
    found: list[ast.AST] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store | ast.Del):
            if node.id == _REFUSE:
                found.append(node)
        elif isinstance(node, ast.arg) and node.arg == _REFUSE:
            found.append(node)
        elif isinstance(node, ast.ExceptHandler) and node.name == _REFUSE:
            found.append(node)
        elif isinstance(node, ast.Import | ast.ImportFrom):
            for alias in node.names:
                if _alias_bound_name(alias) == _REFUSE:
                    found.append(alias)
        elif isinstance(node, ast.Global | ast.Nonlocal) and _REFUSE in node.names:
            found.append(node)
        elif isinstance(node, ast.MatchAs | ast.MatchStar) and node.name == _REFUSE:
            found.append(node)
        elif isinstance(node, ast.MatchMapping) and node.rest == _REFUSE:
            found.append(node)
    return found


def _refuse_defs(
    tree: ast.AST,
) -> list[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef]:
    found: list[ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef] = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
            and node.name == _REFUSE
        ):
            found.append(node)
    return found


def _assert_one_refuse(parent: ast.FunctionDef) -> None:
    assert not _other_refuse_bindings(parent), (
        f"{_PARENT} is missing a single binding of refuse"
    )
    defs = _refuse_defs(parent)
    assert len(defs) == 1, f"{_PARENT} is missing the single function refuse"
    definition = defs[0]
    assert isinstance(definition, ast.FunctionDef), (
        f"{_PARENT} is missing the function refuse"
    )
    assert any(statement is definition for statement in parent.body), (
        f"{_PARENT} is missing refuse as a direct statement"
    )
    returns = definition.returns
    assert isinstance(returns, ast.Name) and returns.id == "NoReturn", (
        f"{_PARENT} is missing the NoReturn return of refuse"
    )


def _load_attributes(tree: ast.AST) -> list[ast.Attribute]:
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute) and node.attr == _LOADER
    ]


def _call_function_ids(tree: ast.AST) -> set[int]:
    return {id(node.func) for node in ast.walk(tree) if isinstance(node, ast.Call)}


def _spelled_names(tree: ast.AST) -> list[ast.Name]:
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and node.id == _LOADER
    ]


def _spelled_strings(tree: ast.AST) -> list[ast.Constant]:
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and node.value == _LOADER
    ]


def _loader_imports(tree: ast.AST) -> list[ast.alias]:
    found: list[ast.alias] = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.Import | ast.ImportFrom):
            continue
        for alias in node.names:
            parts = alias.name.split(".")
            wildcard = alias.name == "*"
            if wildcard or _LOADER in parts or alias.asname == _LOADER:
                found.append(alias)
    return found


def _loader_calls(tree: ast.AST) -> list[ast.Call]:
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == _LOADER
    ]


def _assert_loader_routes(
    tree: ast.AST, parent: ast.FunctionDef, call: ast.Call
) -> None:
    loose = [
        node
        for node in _load_attributes(tree)
        if id(node) not in _call_function_ids(tree)
    ]
    assert not loose, (
        f"{_FUNCTION} is missing the rule that every load_capture attribute is a call"
    )
    assert not _spelled_names(tree), (
        f"{_FUNCTION} is missing a module that never names load_capture"
    )
    assert not _spelled_strings(tree), (
        f"{_FUNCTION} is missing a module that never spells load_capture"
    )
    assert not _loader_imports(tree), (
        f"{_FUNCTION} is missing a module that never imports load_capture"
    )
    calls = _loader_calls(parent)
    assert len(calls) == 1, f"{_PARENT} is missing the single {_LOAD} call"
    assert calls[0] is call, (
        f"{_PARENT} is missing the {_LOAD} call of the attempt block"
    )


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
    tree = _source_tree()
    parent = _single_function(tree, _PARENT)
    function = _nested_function(parent, _FUNCTION)
    call = _assert_exact_shape(function)
    _assert_one_refuse(parent)
    _assert_loader_routes(tree, parent, call)


def test_loader_imports_refuse_a_wildcard_import() -> None:
    wildcard = ast.parse("from invented_package.invented_module import *\n")
    found = [alias.name for alias in _loader_imports(wildcard)]
    assert found == ["*"], (
        f"_loader_imports is missing the refusal of a wildcard import (found {found})"
    )
    plain = ast.parse(
        "from invented_package import invented_name\nimport invented_other\n"
    )
    assert not _loader_imports(plain), (
        "_loader_imports is missing the admission of an import that names no loader"
    )
