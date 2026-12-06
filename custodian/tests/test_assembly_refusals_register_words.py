"""Closed register diagnostics, using source literals and invented bundles only."""

import ast
import json
import re
import shutil
from pathlib import Path

import pytest
from custodian.tests.test_assembly_refusals import invented_adapters
from custodian.tests.test_register_tables import _production
from custodian.tests.test_register_tables import frame as register_frame

from eii_custodian.publicdata.assembly_adapters import Production
from eii_custodian.publicdata.assembly_refusal_policy import NAMED_REASONS
from eii_custodian.publicdata.assembly_refusals import stage_refusals
from eii_custodian.publicdata.fetch.build import run_build
from eii_custodian.publicdata.registers import contracts
from eii_custodian.publicdata.registers.bundle import PIN
from eii_custodian.publicdata.registers.contracts import RegisterError, refuse

frame = register_frame
PACKAGE = Path(contracts.__file__).parent


def _literal(node):
    assert isinstance(node, ast.Constant) and isinstance(node.value, str), (
        "untraced refusal literal",
        ast.dump(node),
    )
    return node.value


def _sites(node, scope=()):
    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        scope = (*scope, node.name)
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        if node.func.id == "refuse":
            assert len(node.args) == 1 and not node.keywords
            yield scope, node.args[0]
    for child in ast.iter_child_nodes(node):
        yield from _sites(child, scope)


def _return_words(node):
    if isinstance(node, ast.IfExp):
        return _return_words(node.body) | _return_words(node.orelse)
    if isinstance(node, ast.Constant) and node.value is None:
        return set()
    word = _literal(node)
    return {word} if word else set()


def _variable_words(trees, module, scope, argument):
    if module == "bundle.py" and scope in {
        ("_read",),
        ("_object",),
        ("_object", "pairs"),
    }:
        assert argument.id == "reason"
        helper = scope[0]
        function = next(
            n for n in trees[module].body if getattr(n, "name", None) == helper
        )
        position = next(
            i for i, arg in enumerate(function.args.args) if arg.arg == "reason"
        )
        # These helpers only forward the caller's literal; no local assignment.
        assert not any(
            isinstance(n, ast.Name)
            and n.id == "reason"
            and isinstance(n.ctx, ast.Store)
            for n in ast.walk(function)
        )
        calls = [
            n
            for n in ast.walk(trees[module])
            if isinstance(n, ast.Call)
            and isinstance(n.func, ast.Name)
            and n.func.id == helper
        ]
        assert calls and all(
            len(n.args) == position + 1 and not n.keywords for n in calls
        )
        return {_literal(call.args[position]) for call in calls}
    assert (module, scope, argument.id) == (
        "validate.py",
        ("scan_metadata",),
        "verdict",
    ), ("untraced variable refusal", module, scope, argument.id)
    scan = next(
        n for n in trees[module].body if getattr(n, "name", None) == "scan_metadata"
    )
    assignments = [
        n
        for n in ast.walk(scan)
        if isinstance(n, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "verdict" for t in n.targets)
    ]
    assert len(assignments) == 1
    value = assignments[0].value
    assert isinstance(value, ast.Call) and isinstance(value.func, ast.Name)
    assert value.func.id == "_metadata_verdict"
    verdict = next(
        n for n in trees[module].body if getattr(n, "name", None) == value.func.id
    )
    return set().union(
        *(
            _return_words(n.value)
            for n in ast.walk(verdict)
            if isinstance(n, ast.Return)
        )
    )


def _register_words(package=PACKAGE):
    trees = {p.name: ast.parse(p.read_text()) for p in sorted(package.rglob("*.py"))}
    words = set()
    for module, tree in trees.items():
        for scope, argument in _sites(tree):
            if isinstance(argument, ast.Name):
                words.update(_variable_words(trees, module, scope, argument))
            else:
                words.add(_literal(argument))
    return frozenset(words)


# Source-derived parameters also run before the policy entry exists (the red).
REGISTER_WORDS = _register_words()


@pytest.mark.parametrize("word", sorted(REGISTER_WORDS))
def test_w1_register_word_keeps_exception_and_traceback(word):
    lines = []
    with pytest.raises(RegisterError, match=rf"^{word}$") as raised:
        with stage_refusals(lines, "register_tables"):
            try:
                refuse(word)
            except RegisterError as error:
                original = error
                traceback = error.__traceback__
                raise
    assert raised.value is original
    assert type(raised.value) is RegisterError
    assert raised.value.args == (word,)
    assert str(raised.value) == word
    assert raised.value.__traceback__ is traceback
    assert lines == [f"REFUSED register_tables {word}"]


def test_w2_unknown_word_is_withheld():
    word = "synthetic_unknown_word"
    assert word not in REGISTER_WORDS
    lines = []
    with pytest.raises(RegisterError, match=rf"^{word}$"):
        with stage_refusals(lines, "register_tables"):
            refuse(word)
    assert lines == ["REFUSED register_tables register_tables_unexpected_registererror"]
    assert word not in "\n".join(lines)


def _assert_complete(package):
    found = _register_words(package)
    policy = NAMED_REASONS.get(RegisterError, frozenset())
    assert found == policy, (
        "refusal words differ",
        sorted(found - policy),
        sorted(policy - found),
    )


def test_w3_policy_equals_package_literals():
    _assert_complete(PACKAGE)


def test_w3_new_refusal_in_temporary_copy_fails(tmp_path):
    package = tmp_path / "registers"
    shutil.copytree(PACKAGE, package, ignore=shutil.ignore_patterns("__pycache__"))
    target = package / "handoff.py"
    target.write_text(
        target.read_text()
        + '\ndef synthetic_plant():\n    refuse("synthetic_new_word")\n'
    )
    with pytest.raises(AssertionError, match="synthetic_new_word"):
        _assert_complete(package)


def test_w4_missing_bundle_file_keeps_error_and_build_exit(
    tmp_path, frame, monkeypatch
):
    state = _production(tmp_path, frame)
    (tmp_path / PIN).unlink()
    with pytest.raises(RegisterError, match=r"^register_bundle_missing$") as direct:
        state.register_tables()
    with pytest.raises(RegisterError, match=r"^register_bundle_missing$") as observed:
        with stage_refusals(state.lines, "register_tables"):
            state.register_tables()
    assert type(observed.value) is type(direct.value) is RegisterError
    assert observed.value.args == direct.value.args == ("register_bundle_missing",)
    expected = "REFUSED register_tables register_bundle_missing"
    assert state.lines == [expected]

    def adapters(build):
        result = invented_adapters(build, "synthetic_never", None, [])
        frame_step = result["frame"]

        def invented_frame():
            build.frame_result = state.frame_result
            return frame_step()

        result["frame"] = invented_frame
        result["register_tables"] = build.register_tables
        return result

    monkeypatch.setattr(Production, "adapters", adapters)
    result = run_build(
        (),
        lambda _url: pytest.fail("network called"),
        tmp_path,
        lambda: "2026-12-06T00:00:00Z",
        lambda _delay: None,
        seed=17,
    )
    assert expected in result.lines
    assert result.failure.code == 1
    assert result.failure.check == "assembly_build_refused"
    assert result.lines[-1] == (
        "FAIL assembly assembly_build_refused expected=verified ordered outputs observed=NO_DATA"
    )
    assert expected in json.loads((tmp_path / "build-log.json").read_text())["lines"]


@pytest.mark.parametrize("word", sorted(REGISTER_WORDS))
def test_register_word_near_miss_is_withheld(word):
    from eii_custodian.publicdata.assembly_refusals import closed_reason

    for near_miss in ("synthetic_" + word, word + "_synthetic"):
        assert near_miss not in REGISTER_WORDS
        assert closed_reason("register_tables", RegisterError(near_miss)) == (
            "register_tables_unexpected_registererror"
        )
    assert re.fullmatch("[a-z0-9_]+", word)
