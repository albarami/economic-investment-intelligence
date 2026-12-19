"""ACQ38. Compare the pending benchmark writer with retained SKIP admission."""

from __future__ import annotations

from dataclasses import replace
from importlib import import_module
from pathlib import Path
from typing import TYPE_CHECKING, Any

import custodian_tests_support  # noqa: F401 - expose invented fixtures under -P
import pytest
from hypothesis import given
from hypothesis import strategies as st

import acq38_retained as reader
from eii_custodian.publicdata import assembly_adapters, release_profile
from eii_custodian.publicdata.benchmarks import config
from eii_custodian.publicdata.benchmarks.contracts import TABLES
from eii_custodian.publicdata.benchmarks.fetch import CAPTURE_BEFORE_SKIP
from eii_custodian.publicdata.fetch import build, certificate_pins
from eii_custodian.publicdata.fetch.certificate_pins import Pin
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import Entry, load_registry
from eii_custodian.publicdata.fetch.report import skip_line
from eii_custodian.publicdata.fetch.snapshots import read_snapshot

if TYPE_CHECKING:
    from acq38_skip import CaptureInputs

invented = import_module("custodian.tests.test_s2_t29_benchmark_capture")
NONMEMBER = "unctad_fdi"
PENDING = "benchmark_metadata_unconfirmed"
NO_PIN, ABSENT, HELD = "no_pinned_host", "tried_absent", "captured_pending_confirmation"
ROUTES = (NO_PIN, ABSENT, HELD)
REFUSED = "retained_log_skip"


def _entry(key: str) -> Entry:
    return Entry(
        key=key,
        source_id=key,
        slug="",
        kind="https_file",
        title_en="SYN benchmark",
        publisher="SYN publisher",
        licence_id="SYN licence",
        licence_basis="portal_terms",
        decision_record="",
        fetch_host="",
        url="",
        terms_url="",
        nightly_live_fetch=True,
        public_splits=(),
        commit_allowed=False,
        release_tables=(TABLES[key],),
        caveat_keys=("benchmark_coverage_gap",),
        columns=(),
        row_count_min=None,
        row_count_max=None,
        period_first="",
        period_last="",
        period_field="period",
        reconciliation="none",
        skip_reason=PENDING,
        extension="bin",
        landing_url=invented.URL,
        terms_words="SYN terms",
        terms_read_on="pending",
    )


def _writer(path: Path, entry: Entry, pins: dict[str, Pin]) -> build.BuildOutcome:
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(build, "_review_dir", lambda: path / "review")
        return build.run_build(
            (entry,),
            reader._forbidden_transport,
            path,
            lambda: invented.STAMP,
            lambda _: pytest.fail("unexpected retry"),
            benchmark_capture_pins=pins,
            _fetch_only=True,
        )


def _read(entries: list[Entry], lines: list[str]) -> build.BuildOutcome:
    log = {
        "lines": lines,
        "terms": [],
        "terms_attempts": [],
        "local_files": {
            "local_expectations/PUB-71.json": "absent",
            "review/district_layer_aliases.csv": "absent",
        },
    }
    return reader._outcome(
        log,
        {e.key: e for e in entries},
        {e.key: {"completed": False} for e in entries},
        {},
    )


def _inner(entry: Entry, line: str) -> build.BuildOutcome:
    return _read([entry], [line])


def _probe(entry: Entry, line: str, inputs: CaptureInputs | None) -> str:
    # Baseline uses the approved reader. Probe the outer predicate directly
    # once wired, including cases already blocked by the inner layer.
    admission = getattr(reader, "skip_admission", None)
    try:
        if admission is None:
            result = _inner(entry, line)
        else:
            result = admission.admit_skips(
                (entry,), build.BuildOutcome((line,), None), inputs
            )
    except (reader.RetainedError, ValueError) as error:
        return str(error)
    assert result.lines == (line,) and result.failure is None and result.manifests == {}
    return line


@pytest.fixture
def plain(tmp_path: Path) -> str:
    outcome = _writer(tmp_path, _entry(NONMEMBER), {})
    assert outcome.failure is None
    assert outcome.lines == ("SKIP unctad_fdi benchmark_metadata_unconfirmed",)
    return outcome.lines[0]


def test_unctad_plain_stays_refused(plain: str) -> None:
    entry = _entry(NONMEMBER)
    with pytest.raises(reader.RetainedError, match=r"^retained_log_skip$"):
        _inner(entry, plain)
    assert _probe(entry, plain, {"pins": {}, "held": {}}) == REFUSED


@pytest.mark.parametrize("route", (*ROUTES, "extra"))
def test_unctad_suffix_forbidden(plain: str, route: str) -> None:
    entry = _entry(NONMEMBER)
    if route == "extra":
        line = plain + " SYN"
    else:
        line = skip_line(entry.key, PENDING, capture_route=route)
        assert line == plain + " capture_route=" + route
        assert _inner(entry, line).lines == (line,)
    assert _probe(entry, line, {"pins": {}, "held": {}}) == REFUSED


def _pin() -> Pin:
    pin: Pin = invented.pin()
    return replace(pin, host="www.data.gov.qa")


def _write_member(path: Path, entry: Entry, route: str) -> tuple[str, CaptureInputs]:
    key = entry.key
    inputs: CaptureInputs = {"pins": {}, "held": {}}
    if route != NO_PIN:
        pin = _pin()
        inputs["pins"][key] = pin
        if route == HELD:
            invented.intake(path, pin, key)
    outcome = _writer(path, entry, inputs["pins"])
    assert outcome.failure is None
    line = skip_line(key, PENDING, capture_route=route)
    assert outcome.lines == (line,)
    if key in inputs["pins"]:
        capture = certificate_pins.load_capture(path, key, inputs["pins"][key])
        if capture is None:
            assert route == ABSENT
            inputs["held"][key] = None
        else:
            assert route == HELD
            snapshot = read_snapshot(path / key / "held", capture.sha256)
            inputs["held"][key] = (capture, snapshot)
    return line, inputs


@pytest.mark.parametrize("key", sorted(CAPTURE_BEFORE_SKIP))
@pytest.mark.parametrize("route", ROUTES)
@pytest.mark.parametrize("case", ["unchanged", "stripped", "duplicate", "swapped"])
def test_capture_members_require_writer_route(
    tmp_path: Path, key: str, route: str, case: str
) -> None:
    entry = _entry(key)
    line, inputs = _write_member(tmp_path, entry, route)
    plain = skip_line(key, PENDING)
    if case == "unchanged":
        assert _inner(entry, line).lines == (line,)
        assert _probe(entry, line, inputs) == line
        return
    if case == "stripped":
        line = plain
    elif case == "duplicate":
        line += line.removeprefix(plain)
    else:
        other = {NO_PIN: ABSENT, ABSENT: HELD, HELD: NO_PIN}[route]
        line = skip_line(key, PENDING, capture_route=other)
        assert _inner(entry, line).lines == (line,)
    if case != "swapped":
        with pytest.raises(reader.RetainedError, match=r"^retained_log_skip$"):
            _inner(entry, line)
    assert _probe(entry, line, inputs) == REFUSED


def test_unknown_route() -> None:
    with pytest.raises(ValueError, match=r"^unsafe_report$"):
        skip_line("wb_wdi", PENDING, capture_route=NO_PIN + "x")


def test_capture_failure(tmp_path: Path) -> None:
    entry = _entry("wb_wdi")
    pin = _pin()
    invented.intake(tmp_path, pin, entry.key, tls_verified=False)
    outcome = _writer(tmp_path, entry, {entry.key: pin})
    assert outcome.failure and outcome.failure.check == "benchmark_capture_refused"
    assert not any(line.startswith("SKIP ") for line in outcome.lines)


@pytest.mark.parametrize("reason", ["network_exhausted", "access_obstacle"])
@pytest.mark.parametrize("case", ["unchanged", "pending", "wrong_reason", "no_pin"])
def test_confirmed_obstacle(
    monkeypatch: pytest.MonkeyPatch, reason: str, case: str
) -> None:
    entry = replace(_entry("wb_wdi"), skip_reason="")
    key = entry.key
    inputs: CaptureInputs = {"pins": {key: _pin()}, "held": {key: None}}
    if case != "pending":
        monkeypatch.setattr(
            config, "load_policies", lambda: {key: invented.policy(key)}
        )
    if case == "no_pin":
        inputs = {"pins": {}, "held": {}}
    reason = PENDING if case == "wrong_reason" else reason
    line = skip_line(key, reason, capture_route=ABSENT)
    assert _inner(entry, line).lines == (line,)
    assert _probe(entry, line, inputs) == (line if case == "unchanged" else REFUSED)


@pytest.mark.parametrize(
    "fault",
    [
        "map",
        "unproved",
        "pin",
        "source",
        "no_pin",
        "held",
        "capture",
        "policy",
        "key",
        "unknown",
        "contradiction",
    ],
)
def test_independent_inputs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, fault: str
) -> None:
    entry = _entry("imf_weo")
    key = entry.key
    route = {"map": NO_PIN, "unproved": ABSENT, "pin": ABSENT, "contradiction": NO_PIN}
    route_name = route.get(fault, HELD)
    line, inputs = _write_member(tmp_path, entry, route_name)
    if fault == "map":
        assert _probe(entry, line, None) == REFUSED
        return
    if fault == "unproved":
        del inputs["held"][key]
    elif fault == "pin":
        inputs["pins"][key] = replace(inputs["pins"][key], approved=False)
    elif fault == "source":
        entry = replace(entry, source_id="wb_wdi")
    elif fault == "unknown":
        entry = replace(entry, source_id="syn_unknown")
    elif fault == "contradiction":
        inputs["held"][key] = None
    elif fault == "no_pin":
        del inputs["pins"][key]
    elif fault == "policy":
        monkeypatch.setattr(config, "load_policies", lambda: {})
    elif fault == "key":
        monkeypatch.setattr(
            config, "load_policies", lambda: {key: config.Policy("wb_wdi")}
        )
    else:
        pair = inputs["held"][key]
        assert pair is not None
        capture, snapshot = pair
        if fault == "capture":
            capture = replace(capture, tls_verified=False)
        else:
            snapshot = replace(snapshot, sidecar=dict(snapshot.sidecar, key="wb_wdi"))
        inputs["held"][key] = (capture, snapshot)
    assert _probe(entry, line, inputs) == REFUSED


def test_ordinary_skip() -> None:
    key = "syn_ordinary"
    entry = replace(_entry("wb_wdi"), key=key, source_id=key, skip_reason="syn_gap")
    line = skip_line(key, entry.skip_reason)
    assert _inner(entry, line).lines == (line,)
    assert _probe(entry, line, None) == line


@given(st.text(st.characters(categories=("L", "N", "P", "S")), min_size=1))
def test_member_never_accepts_trailing_text(extra: str) -> None:
    entry = _entry("ilostat_qat")
    line = skip_line(entry.key, PENDING, capture_route=NO_PIN)
    assert _probe(entry, line + extra, {"pins": {}, "held": {}}) == REFUSED


def _binding(plain: str) -> dict[str, object]:
    return {
        "ordinal": 1,
        "ordinal_convention": "SYN one-based",
        "digest": sha256_hex(b"SYN " + plain.encode()),
        "digest_convention": "SYN prefix, UTF-8",
        "writer": "SYN writer",
        "key": NONMEMBER,
        "policy_sha256": sha256_hex(b"SYN policy"),
        "evidence_sha256": sha256_hex(b"SYN evidence"),
    }


@pytest.mark.parametrize("field", list(_binding("SYN")))
@pytest.mark.parametrize("case", ["withheld", "changed"])
def test_no_unbound_historical_exception(plain: str, field: str, case: str) -> None:
    expected = _binding(plain)
    record = expected.copy()
    if case == "withheld":
        del record[field]
    elif field == "ordinal":
        record[field] = 2
    elif field in {"digest", "policy_sha256", "evidence_sha256"}:
        record[field] = sha256_hex(b"SYN other")
    else:
        record[field] = "SYN other"
    check = getattr(getattr(reader, "skip_admission", None), "check_binding", None)
    assert callable(check), "missing independent historical comparison"
    with pytest.raises(ValueError, match=r"^admission_skip_unbound$"):
        check(record, expected)


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("ordinal", True),
        ("ordinal", -1),
        ("writer", ""),
        ("digest", "<digits>"),
        ("key", None),
        ("policy_sha256", "bad"),
        ("evidence_sha256", "bad"),
        ("extra", "SYN"),
    ],
)
def test_invalid_even_if_equal(plain: str, field: str, bad: object) -> None:
    record = _binding(plain)
    record[field] = bad
    admission = getattr(reader, "skip_admission", None)
    assert admission is not None, "missing independent historical comparison"
    with pytest.raises(ValueError, match=r"^admission_skip_unbound$"):
        admission.check_binding(record, record.copy())


def test_historical_hold(plain: str) -> None:
    expected = _binding(plain)
    admission = getattr(reader, "skip_admission", None)
    assert admission is not None, "missing independent historical comparison"
    assert admission.check_binding(expected.copy(), expected) is None
    assert _probe(_entry(NONMEMBER), plain, {"pins": {}, "held": {}}) == REFUSED
    with pytest.raises(reader.RetainedError, match=r"^retained_log_skip$"):
        _inner(_entry(NONMEMBER), plain)


@pytest.mark.parametrize("case", ["second_forbidden", "no_evidence", "exact"])
def test_retained_route(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, case: str
) -> None:
    # Invoke Production.run itself. Stop at inventory validation, before any
    # assembly writes, even on a revision missing the admission check.
    entries = [_entry("wb_wdi")]
    if case == "second_forbidden":
        entries.append(_entry(NONMEMBER))
    lines = [skip_line(e.key, PENDING, capture_route=NO_PIN) for e in entries]
    outcome = _read(entries, lines)
    cache = reader._BoundCache(tmp_path)
    cache.proof = reader.Proof()
    prepared = reader.Prepared(
        tuple(entries), release_profile.Profile.FULL, cache, outcome, 0
    )
    monkeypatch.setattr(reader, "_prepare", lambda *_args: prepared)
    monkeypatch.setattr(reader, "load_generation_config", lambda _root: {})
    reached: list[tuple[str, ...]] = []

    def stop(_adapters: object) -> None:
        reached.append(outcome.lines)
        raise RuntimeError("SYN stop before assembly")

    monkeypatch.setattr(assembly_adapters, "validate_inventory", stop)
    kwargs: dict[str, Any] = {}
    if case != "no_evidence" and hasattr(reader, "skip_admission"):
        kwargs["captures"] = {"pins": {}, "held": {}}
    with pytest.raises(reader.RetainedError) as caught:
        reader.run(tmp_path, tmp_path / "SYN", "SYN", **kwargs)
    expected = "retained_assembly_refused" if case == "exact" else REFUSED
    assert str(caught.value) == expected
    assert reached == ([tuple(lines)] if case == "exact" else [])
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize(
    "fault", ["unrelated", "wrong_path", "wrong_pin", "missing_map"]
)
def test_capture_proof_source(tmp_path: Path, fault: str) -> None:
    entry = _entry("wb_wdi")
    key = entry.key
    route = NO_PIN if fault in {"unrelated", "missing_map"} else HELD
    line, inputs = _write_member(tmp_path, entry, route)
    if fault == "unrelated":
        inputs["pins"]["syn_unknown"] = _pin()
    elif fault == "missing_map":
        malformed: Any = {"held": {}}
        assert _probe(entry, line, malformed) == REFUSED
        return
    else:
        pair = inputs["held"][key]
        assert pair is not None
        capture, snapshot = pair
        if fault == "wrong_path":
            snapshot = replace(snapshot, path=tmp_path / "syn" / "day" / "body.bin")
        else:
            der = b"SYN different intermediate"
            inputs["pins"][key] = Pin(capture.pin.host, sha256_hex(der), der, True)
        inputs["held"][key] = (capture, snapshot)
    assert _probe(entry, line, inputs) == REFUSED


@pytest.mark.parametrize("side", ["record", "expected"])
def test_missing_binding_record(plain: str, side: str) -> None:
    from test_acq38_retained import _observed

    valid = _binding(plain)
    left, right = (None, valid) if side == "record" else (valid, None)
    admission = getattr(reader, "skip_admission", None)
    assert admission is not None
    check = admission.check_binding
    error = _observed(lambda: check(left, right))
    assert isinstance(error, ValueError) and str(error) == "admission_skip_unbound"


@pytest.mark.parametrize("layer", ["both", "inner_bypassed", "outer_bypassed"])
@pytest.mark.parametrize("case", ["plain", "extra", "stripped", "duplicate"])
def test_layered_refusal(
    monkeypatch: pytest.MonkeyPatch, layer: str, case: str
) -> None:
    admission = getattr(reader, "skip_admission", None)
    assert admission is not None
    key = NONMEMBER if case in {"plain", "extra"} else "wb_wdi"
    entry = _entry(key)
    line = skip_line(key, PENDING)
    if case == "extra":
        line += " SYN"
    if case == "duplicate":
        line += 2 * skip_line(key, PENDING, capture_route=NO_PIN).removeprefix(line)
    if layer == "inner_bypassed":
        monkeypatch.setattr(reader, "_skip", lambda *_args: True)
    if layer == "outer_bypassed":
        monkeypatch.setattr(admission, "_matches", lambda *_args: True)
    with pytest.raises(
        (reader.RetainedError, ValueError), match=r"^retained_log_skip$"
    ):
        outcome = _inner(entry, line)
        admission.admit_skips((entry,), outcome, {"pins": {}, "held": {}})


def test_original_archive_is_not_admission(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from test_acq38_retained import _invent, _records, _tree

    entries, declarations = _invent(load_registry())
    cache = tmp_path / "cache"
    cache.mkdir()
    world = _records(cache, entries, "full")
    monkeypatch.setattr(reader, "load_registry", lambda: entries)
    monkeypatch.setattr(reader, "load_declaration", declarations.__getitem__)
    monkeypatch.setattr(reader, "load_generation_config", lambda _root: {})
    before = _tree(cache)
    line = skip_line(NONMEMBER, PENDING, capture_route=ABSENT)
    assert line in world.prepare().outcome.lines
    monkeypatch.setattr(
        assembly_adapters,
        "validate_inventory",
        lambda _: pytest.fail("inadmissible archive reached inventory"),
    )
    assert reader.main(world.args()) == 1
    assert capsys.readouterr().out == "refused=retained_log_skip\n"
    assert _tree(cache) == before
