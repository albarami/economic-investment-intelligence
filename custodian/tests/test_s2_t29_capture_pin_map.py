"""Reviewed benchmark pin handoff; invented intake and base-command oracle only."""

from __future__ import annotations

import hashlib
import tempfile
import types
from dataclasses import replace
from functools import partial, reduce
from pathlib import Path
from unittest.mock import Mock

import pytest
import yaml
from custodian.tests import test_build_resume as resume_tests
from custodian.tests.support.fetch_build import run_build
from custodian.tests.support.payload_leaves import leaves
from custodian.tests.test_build_resume import START, record
from custodian.tests.test_fc_register_capture import pin
from custodian.tests.test_fetch_fingerprint import _stub_roots
from custodian.tests.test_s2_t29_benchmark_capture import intake, registry
from hypothesis import given, settings
from hypothesis import strategies as st

from commands import build_public
from eii_custodian.publicdata.benchmarks import capture_pins
from eii_custodian.publicdata.fetch import resume
from eii_custodian.publicdata.fetch.build import CACHE_RELATIVE, BuildOutcome
from eii_custodian.publicdata.fetch.fingerprint import scan_run

harness = resume_tests.harness

ROOT = Path(__file__).resolve().parents[2]
BASE = "03bd3d370835b6b3a0f9821530cdef55b28fd45f"
# A frozen copy of the base commit's command, so the oracle needs no git history
# (hosted checkouts are shallow); its git blob id pins the exact base bytes.
BASE_SOURCE = ROOT / "custodian/tests/fixtures/capture_pin_map/build_public_base.py"
BASE_BLOB = "849cab5a8180f0d7ffa417362d9fcc7d544847d9"
COMMAND = "scripts/commands/build_public.py"
REVIEW = "review/benchmark_capture_pins.yaml"
SOURCES = ("wb_wdi", "imf_weo", "ilostat_qat")
NULLS = dict.fromkeys(SOURCES)
URL = "https://eservices.qfc.qa/syn-benchmark"


@pytest.fixture
def base_command():
    source = BASE_SOURCE.read_bytes()
    blob = hashlib.sha1(
        b"blob %d\0" % len(source) + source, usedforsecurity=False
    ).hexdigest()
    assert blob == BASE_BLOB, f"base_source_not_base:{blob}"
    module = types.ModuleType("commands._capture_pin_base")
    exec(compile(source, COMMAND, "exec"), module.__dict__)
    return module, source


def write_review(folder, value):
    path = folder / "SYN-review.yaml"
    path.write_text(yaml.safe_dump(value))
    return path


def reviewed(tmp_path):
    p = pin()
    cache = tmp_path / CACHE_RELATIVE
    intake(cache, p)
    (cache / "intake/wb_wdi/SYN-intermediate.der").write_bytes(p.der)
    spec = dict(
        host=p.host,
        sha256=p.sha256,
        file="SYN-intermediate.der",
        security_review="APPROVED",
    )
    return p, {**NULLS, "wb_wdi": spec}


@pytest.fixture
def command_setup(tmp_path, monkeypatch, harness):
    from custodian.tests import test_s2_t29_benchmark_capture as captures

    monkeypatch.setattr(captures, "URL", URL)
    entries = tuple(replace(registry(s), landing_url=URL) for s in SOURCES)
    monkeypatch.setattr(build_public, "load_registry", lambda: entries)
    monkeypatch.setattr(build_public, "utc_now", lambda: START)
    transport = Mock(side_effect=AssertionError("SYN transport forbidden"))
    watched = Mock(wraps=partial(run_build, _fetch_only=True))
    monkeypatch.setattr(build_public, "run_build", watched)

    def run(value):
        path = write_review(tmp_path, value)
        monkeypatch.setattr(
            build_public,
            "load_capture_pins",
            partial(capture_pins.load_capture_pins, path),
        )
        code = build_public.run(
            tmp_path, {}, [], transport=transport, pin_generation_config={}
        )
        return code, transport, watched

    return run


def assert_journals(base, candidate, expected, candidate_head):
    """Permit exactly the proved provenance fields; compare every other leaf."""
    before, after = (
        {path: reduce(lambda v, key: v[key], path, row) for path in leaves(row)}
        for row in (base, candidate)
    )
    assert before.keys() == after.keys(), "journal field inventory changed"
    allowed = {("head",): candidate_head}
    for key, fingerprint in expected.items():
        if "fingerprint" in candidate["entries"][key]:
            for field in ("code", "data"):
                allowed[("entries", key, "fingerprint", field)] = fingerprint[field]
    differing = {path for path in before if before[path] != after[path]}
    assert differing == allowed.keys(), f"differing journal fields: {differing}"
    for path in after:
        assert after[path] == allowed.get(path, before[path]), f"journal field {path}"
    print("N1j differing journal fields:", sorted(differing))
    for path in sorted(differing):
        print(f"N1j {path}: base={before[path]} candidate={after[path]}")


@pytest.mark.real_capture_pins
@pytest.mark.parametrize("candidate_seed", [17, 18])
def test_n1_all_null_base_and_journal(
    tmp_path, monkeypatch, capsys, harness, base_command, candidate_seed
):
    folder = tmp_path / "SYN-null-input"
    folder.mkdir()
    null_input = write_review(folder, NULLS)
    assert capture_pins.load_capture_pins(null_input) == NULLS
    base, base_source = base_command
    roots = _stub_roots(tmp_path, monkeypatch)
    machinery = tmp_path / "code/syn_machinery.py"
    review = roots.publicdata / REVIEW
    harness.fail = False
    harness.entries = (
        harness.entries[0],
        *(replace(registry(s), landing_url=URL) for s in SOURCES),
    )
    candidate_head = resume.repository_head()
    outputs, journals, contents, scans = [], [], [], []
    for index, module in enumerate((base, build_public)):
        source = base_source if index == 0 else (ROOT / COMMAND).read_bytes()
        machinery.write_text(
            f'SYN_COMMAND_SHA256 = "{hashlib.sha256(source).hexdigest()}"\n'
        )
        if index:
            review.parent.mkdir(parents=True)
            review.write_bytes(null_input.read_bytes())
            monkeypatch.setattr(
                build_public,
                "load_capture_pins",
                partial(capture_pins.load_capture_pins, review),
            )
            roots = replace(
                roots,
                tracked=lambda folder=roots.publicdata: frozenset(
                    folder.rglob("*.yaml")
                ),
            )
        monkeypatch.setattr(
            resume,
            "repository_head",
            lambda head=candidate_head if index else "a" * 40: head,
        )
        root = tmp_path / ("candidate" if index else "base")
        harness.cache = root / CACHE_RELATIVE
        harness.cache.mkdir(parents=True)
        monkeypatch.setattr(module, "load_registry", lambda: harness.entries)
        monkeypatch.setattr(module, "utc_now", lambda: START)
        watched = Mock(wraps=partial(run_build, code_roots=roots))
        monkeypatch.setattr(module, "run_build", watched)
        code = module.run(
            root,
            {},
            ["--seed", str(candidate_seed if index else 17)],
            transport=harness.transport,
            pin_generation_config={},
        )
        output = capsys.readouterr()
        outputs.append((code, output.out, output.err))
        if index:
            assert watched.call_args.kwargs["benchmark_capture_pins"] == {}
        journals.append(record(harness))
        scans.append(
            scan_run(harness.entries, roots, large=False, cache=harness.cache).records
        )
        contents.append(
            {
                p.relative_to(harness.cache).as_posix(): p.read_bytes()
                for p in harness.cache.rglob("*")
                if p.is_file() and p.name != "build-run.json"
            }
        )
    assert outputs[0] == outputs[1], "all-null command output/exit differs from base"
    assert outputs[1][0] == 0
    assert contents[0] == contents[1], (
        "all-null payload/receipt/source cache bytes differ"
    )
    assert any(name.endswith(".meta.json") for name in contents[1]), (
        "receipt comparison is empty"
    )
    for source in SOURCES:
        assert (
            f"SKIP {source} benchmark_metadata_unconfirmed capture_route=no_pinned_host\n"
            in outputs[1][1]
        )
    for journal, scan in zip(journals, scans, strict=True):
        assert (
            journal["entries"][harness.entries[0].key]["fingerprint"]
            == scan[harness.entries[0].key]
        )
    if candidate_seed == 17:
        assert_journals(journals[0], journals[1], scans[1], candidate_head)
    else:
        with pytest.raises(AssertionError, match="differing journal fields"):
            assert_journals(journals[0], journals[1], scans[1], candidate_head)
    print(
        "N1 base/candidate: identical payloads, receipts, source cache, stdout, stderr, exit=0"
    )
    print(outputs[1][1], end="")


@pytest.mark.real_capture_pins
def test_n2_reviewed_pin_reaches_capture(tmp_path, command_setup, capsys):
    p, value = reviewed(tmp_path)
    code, transport, watched = command_setup(value)
    assert code == 0
    assert watched.call_args.kwargs["benchmark_capture_pins"] == {"wb_wdi": p}
    output = capsys.readouterr().out
    assert (
        "wb_wdi benchmark_metadata_unconfirmed capture_route=captured_pending_confirmation"
        in output
    )
    for source in SOURCES[1:]:
        assert (
            f"{source} benchmark_metadata_unconfirmed capture_route=no_pinned_host"
            in output
        )
    transport.assert_not_called()


def invalid(case):
    spec = dict(
        host="SYN-host", sha256="SYN-hash", file="SYN.der", security_review="APPROVED"
    )
    value = {**NULLS, "wb_wdi": spec}
    if case == "extra":
        value["SYN-extra"] = None
    elif case == "missing":
        del value["imf_weo"]
    elif case == "list":
        value["wb_wdi"] = ["host", "sha256", "file", "security_review"]
    elif case == "fifth":
        spec["SYN-extra"] = "SYN"
    elif case == "no_file":
        del spec["file"]
    elif case == "sha_type":
        spec["sha256"] = 1
    elif case == "root":
        return []
    return value


@pytest.mark.real_capture_pins
@pytest.mark.parametrize(
    "case", ["extra", "missing", "list", "fifth", "no_file", "sha_type", "root"]
)
def test_n3_schema_refusals(tmp_path, command_setup, capsys, case):
    value = invalid(case)
    with pytest.raises(ValueError, match=r"^benchmark capture_pins_unreadable$"):
        capture_pins.load_capture_pins(write_review(tmp_path, value))
    code, transport, watched = command_setup(value)
    assert code == 1
    assert "benchmark capture_pins_unreadable NO_DATA" in capsys.readouterr().err
    transport.assert_not_called()
    watched.assert_not_called()


@pytest.mark.real_capture_pins
@pytest.mark.parametrize(
    "case,reason",
    [
        ("pending", "certificate_review_pending"),
        ("absent", "certificate_chain_incomplete"),
        ("hash", "certificate_chain_incomplete"),
        ("host", "certificate_host_mismatch"),
        ("path", "intake_path_refused"),
    ],
)
def test_n4_pin_refusals(tmp_path, command_setup, capsys, case, reason):
    _, value = reviewed(tmp_path)
    spec = value["wb_wdi"]
    if case == "pending":
        spec["security_review"] = "PENDING"
    elif case == "absent":
        (tmp_path / CACHE_RELATIVE / "intake/wb_wdi/SYN-intermediate.der").unlink()
    elif case == "hash":
        spec["sha256"] = "0" * 64
    elif case == "host":
        spec["host"] = "syn.example.test"
    else:
        spec["file"] = "../SYN-intermediate.der"
    code, transport, watched = command_setup(value)
    assert code == 1
    assert f"wb_wdi capture_pin_refused {reason} NO_DATA" in capsys.readouterr().err
    transport.assert_not_called()
    watched.assert_not_called()


@pytest.mark.real_capture_pins
def test_n5_tenders_never_loads(tmp_path, monkeypatch, capsys, base_command):
    loader = Mock(
        wraps=partial(capture_pins.load_capture_pins, tmp_path / "SYN-absent.yaml")
    )
    monkeypatch.setattr(build_public, "load_capture_pins", loader)
    outputs = []
    for module in (base_command[0], build_public):
        monkeypatch.setattr(module, "load_registry", lambda: ())
        runner = Mock(return_value=BuildOutcome(("SYN tender result",), None))
        monkeypatch.setattr(module, "run_tenders_only", runner)
        code = module.run(tmp_path, {}, ["--tenders-only"], transport=Mock())
        outputs.append((code, capsys.readouterr()))
        runner.assert_called_once()
    assert outputs[0] == outputs[1]
    assert outputs[1][0] == 0
    loader.assert_not_called()


@pytest.mark.real_capture_pins
@pytest.mark.parametrize("content", [None, "[SYN-invalid", b"\xff"])
def test_unreadable_review(tmp_path, monkeypatch, capsys, content):
    path = tmp_path / "SYN-absent.yaml"
    if content is not None:
        path.write_bytes(content.encode() if isinstance(content, str) else content)
    with pytest.raises(ValueError, match=r"^benchmark capture_pins_unreadable$"):
        capture_pins.load_capture_pins(path)
    monkeypatch.setattr(build_public, "load_registry", lambda: ())
    monkeypatch.setattr(
        build_public, "load_capture_pins", partial(capture_pins.load_capture_pins, path)
    )
    transport = Mock(side_effect=AssertionError("SYN transport forbidden"))
    assert (
        build_public.run(
            tmp_path, {}, [], transport=transport, pin_generation_config={}
        )
        == 1
    )
    assert "benchmark capture_pins_unreadable NO_DATA" in capsys.readouterr().err
    transport.assert_not_called()


@pytest.mark.real_capture_pins
@settings(deadline=None)
@given(
    st.fixed_dictionaries(
        dict.fromkeys(
            SOURCES,
            st.one_of(
                st.none(),
                st.fixed_dictionaries(
                    {
                        key: st.text(max_size=8)
                        for key in ("host", "sha256", "file", "security_review")
                    }
                ),
            ),
        )
    )
)
def test_review_roundtrip(value):
    with tempfile.TemporaryDirectory() as folder:
        assert (
            capture_pins.load_capture_pins(write_review(Path(folder), value)) == value
        )


@pytest.mark.real_capture_pins
@settings(deadline=None)
@given(extra=st.text(max_size=10))
def test_unknown_source_always_refuses(extra):
    with tempfile.TemporaryDirectory() as folder:
        path = write_review(Path(folder), {**NULLS, f"SYN-{extra}": None})
        with pytest.raises(ValueError, match=r"^benchmark capture_pins_unreadable$"):
            capture_pins.load_capture_pins(path)


WDI_SPEC = {
    "host": "datatopics.worldbank.org",
    "sha256": "1dfc1605fbad358d8bc844f76d15203fac9ca5c1a79fd4857ffaf2864fbebf96",
    "file": "wb_wdi.intermediate.der",
    "security_review": "APPROVED",
}


@pytest.mark.real_capture_pins
def test_w1_tracked_wdi_spec():
    from eii_custodian.publicdata.fetch.certificate_pins import BENCHMARK_CAPTURE_HOSTS

    loaded = capture_pins.load_capture_pins()
    assert loaded["wb_wdi"] == WDI_SPEC
    assert loaded["wb_wdi"]["host"] in BENCHMARK_CAPTURE_HOSTS["wb_wdi"]
    assert loaded["imf_weo"] is None
    assert loaded["ilostat_qat"] is None


def test_w2_wdi_spec_control(tmp_path):
    from eii_custodian.publicdata.fetch.certificate_pins import Pin, load_pin

    p, _value = reviewed(tmp_path)
    spec = dict(WDI_SPEC)
    spec["sha256"] = p.sha256
    spec["file"] = "SYN-intermediate.der"
    loaded = load_pin(tmp_path / CACHE_RELATIVE, "wb_wdi", spec)
    assert loaded == Pin("datatopics.worldbank.org", p.sha256, p.der, True)


@pytest.mark.real_capture_pins
@pytest.mark.parametrize(
    "case,reason",
    [
        ("hash", "certificate_chain_incomplete"),
        ("host", "certificate_host_mismatch"),
        ("pending", "certificate_review_pending"),
    ],
)
def test_w3_wdi_spec_refusals(tmp_path, command_setup, capsys, case, reason):
    p, _value = reviewed(tmp_path)
    spec = dict(WDI_SPEC)
    spec["sha256"] = p.sha256
    spec["file"] = "SYN-intermediate.der"
    if case == "hash":
        spec["sha256"] = WDI_SPEC["sha256"]
    elif case == "host":
        spec["host"] = "syn.example.test"
    else:
        spec["security_review"] = "PENDING"
    code, transport, watched = command_setup({**NULLS, "wb_wdi": spec})
    assert code == 1
    assert f"wb_wdi capture_pin_refused {reason} NO_DATA" in capsys.readouterr().err
    transport.assert_not_called()
    watched.assert_not_called()


def test_g3_unmarked_loader_is_all_null():
    from eii_custodian.publicdata.benchmarks.fetch import CAPTURE_BEFORE_SKIP

    assert build_public.load_capture_pins() == dict.fromkeys(CAPTURE_BEFORE_SKIP)
    loaded = capture_pins.load_capture_pins()
    assert loaded["wb_wdi"] == WDI_SPEC


@pytest.mark.real_capture_pins
def test_g1_marked_run_reaches_tracked_wdi_spec(tmp_path, monkeypatch, capsys):
    watched = Mock(return_value=BuildOutcome((), None))
    monkeypatch.setattr(build_public, "load_registry", lambda: ())
    monkeypatch.setattr(build_public, "run_build", watched)
    root = tmp_path / "SYN-g1"
    root.mkdir()
    code = build_public.run(root, {}, [], transport=Mock(), pin_generation_config={})
    assert code == 1
    assert (
        "wb_wdi capture_pin_refused certificate_chain_incomplete NO_DATA"
        in capsys.readouterr().err
    )
    watched.assert_not_called()


def test_g2_marker_modules_are_the_two():
    import ast

    expected = {
        (ROOT / "custodian/tests/test_s2_t29_capture_pin_map.py").resolve(),
        (ROOT / "custodian/tests/test_s2_t29_capture_hosts.py").resolve(),
    }
    marker = "real_capture_pins"
    found: set[Path] = set()
    for folder in (ROOT / "custodian/tests", ROOT / "scripts/tests"):
        for path in folder.rglob("*.py"):
            if path.name == "conftest.py":
                continue
            tree = ast.parse(path.read_text(encoding="utf-8"))
            applies = any(
                (isinstance(node, ast.Attribute) and node.attr == marker)
                or (isinstance(node, ast.Name) and node.id == marker)
                for node in ast.walk(tree)
            )
            if applies:
                found.add(path.resolve())
    assert found == expected
