"""ACQ38 only. Authenticate the interrupted run and assemble without transport."""

from __future__ import annotations

import argparse
import json
import re
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from os import PathLike
from pathlib import Path
from typing import Any, NoReturn, Self

import acq38_skip as skip_admission
from eii_custodian.publicdata import release_profile
from eii_custodian.publicdata.assembly_adapters import Production
from eii_custodian.publicdata.assembly_io import local
from eii_custodian.publicdata.assembly_native import NATIVE_SOURCES
from eii_custodian.publicdata.benchmarks.contracts import TABLES
from eii_custodian.publicdata.busyness.keys import BESTTIME_KEYS_ABSENT
from eii_custodian.publicdata.completeness import receipt_disagreement
from eii_custodian.publicdata.fetch.bounded import file_hash
from eii_custodian.publicdata.fetch.build import BuildOutcome, _token_file, utc_now
from eii_custodian.publicdata.fetch.checks import (
    CITATION_CLASS_DEFERRALS,
    CITATION_HTTP_DEFERRALS,
)
from eii_custodian.publicdata.fetch.own_run import is_own_run_entry
from eii_custodian.publicdata.fetch.page_acquire import METHOD, validate_entry
from eii_custodian.publicdata.fetch.page_records import load_declaration, selected_page
from eii_custodian.publicdata.fetch.receipts import sha256_hex
from eii_custodian.publicdata.fetch.registry import Entry, load_registry
from eii_custodian.publicdata.fetch.report import (
    citation_line,
    fail_line,
    selected_result,
    skip_line,
    terms_attempt_record,
)
from eii_custodian.publicdata.fetch.resume import RunRecord
from eii_custodian.publicdata.fetch.snapshots import Snapshot, read_snapshot, utc
from eii_custodian.publicdata.fetch.terms_text import FINGERPRINT_VISIBLE_TEXT
from eii_custodian.publicdata.investment_build import INVESTMENT_SOURCES
from eii_custodian.publicdata.investment_contracts import FetchAttempt
from eii_custodian.publicdata.method_pin_config import load_generation_config

type Row = dict[str, Any]
ACQ38_SEED = 3637683673
ACQ38_HEAD = "b929c2577b3b761007090f173b682dada4903f9f"
PAGE = "landmark_wikiarquitectura"
RASTERS = {"worldpop_qat_2020", "worldpop_qat_agesex"}
ARTIFACTS = {"build-run.json", "snapshot_pins.json", "build-log.json"}
PRIOR = {"acq32_saved", "acq38_pre_run"}
PIN = {"identity", "body_sha256", "receipt_sha256", "index_sha256"}


class RetainedError(RuntimeError):
    """Only closed reasons may reach the command output."""


def _require(condition: object, reason: str) -> None:
    if not condition:
        raise RetainedError("retained_" + reason)


@contextmanager
def _boundary(reason: str) -> Iterator[None]:
    try:
        yield
    except RetainedError:
        raise
    except Exception:
        raise RetainedError("retained_" + reason) from None


def _hex(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value) is not None


def _object(pairs: list[tuple[str, Any]]) -> Row:
    converted = dict(pairs)
    if len(converted) != len(pairs):
        raise ValueError("duplicate")
    return converted


def _json(body: bytes) -> Row:
    value = json.loads(body, object_pairs_hook=_object)
    if not isinstance(value, dict):
        raise ValueError("object")
    json.dumps(value, allow_nan=False)
    return value


@dataclass
class Proof:
    files: dict[Path, tuple[str, str]] = field(default_factory=dict)
    indexes: dict[Path, str] = field(default_factory=dict)

    def verify(self) -> None:
        with _boundary("input_unreadable"):
            for path, (label, digest) in self.files.items():
                _require(
                    file_hash(local(path.parent, path.name)) == digest,
                    label + "_changed",
                )


def _artifact(path: Path, pin: str, label: str, proof: Proof) -> tuple[Row, bytes]:
    with _boundary(label + "_unreadable"):
        body = local(path.parent, path.name).read_bytes()
    _require(sha256_hex(body) == pin, label + "_not_intended")
    with _boundary(label + "_invalid"):
        document = _json(body)
    proof.files[path] = (label, pin)
    return document, body


def _digests(data: object, keys: set[str]) -> bool:
    return (
        isinstance(data, dict) and data.keys() == keys and all(map(_hex, data.values()))
    )


def _evidence(doc: Row) -> release_profile.Profile:
    with _boundary("evidence_shape"):
        run = doc["run"]
        _require(
            doc.keys()
            == {
                "version",
                "ruling",
                "run",
                "profile",
                "reviewed_invocation_sha256",
                "run_status_sha256",
                "prior_build_log_sha256",
                "original_artifact_sha256",
                "failed",
            }
            and type(doc["version"]) is int
            and doc["version"] == 1
            and doc["ruling"] == "L-6906"
            and _hex(doc["reviewed_invocation_sha256"])
            and _hex(doc["run_status_sha256"])
            and _digests(doc["prior_build_log_sha256"], PRIOR)
            and _digests(doc["original_artifact_sha256"], ARTIFACTS)
            and isinstance(doc["failed"], list)
            and run.keys() == {"head", "seed", "version", "state", "started_utc"}
            and utc(run["started_utc"]),
            "evidence_shape",
        )
    _require(
        type(run["version"]) is int
        and run["version"] == 2
        and type(run["seed"]) is int
        and run["seed"] == ACQ38_SEED
        and run["head"] == ACQ38_HEAD
        and run["state"] == "interrupted",
        "run_identity",
    )
    with _boundary("profile_invalid"):
        return release_profile.parse(doc["profile"])


def _snapshot_shape(pin: Row, page: bool) -> bool:
    if not page:
        return _digests(pin, PIN)
    return (
        pin.keys() == PIN | {"page_version", "references"}
        and all(_hex(pin[k]) for k in PIN)
        and type(pin["page_version"]) is int
        and pin["page_version"] == 2
        and isinstance(pin["references"], list)
        and len(pin["references"]) == 2
        and all(
            ref.keys() == PIN | {"reference_key", "upstream_sha256"}
            and ref["reference_key"] == f"inputs/input-{i}"
            and all(_hex(ref[k]) for k in PIN | {"upstream_sha256"})
            for i, ref in enumerate(pin["references"])
        )
    )


def _signed(item: Row, page: bool) -> Row:
    with _boundary("snapshot_shape"):
        pins = item["verified_snapshots"]
        _require(all(_snapshot_shape(pin, page) for pin in pins), "snapshot_shape")
    by_id: dict[str, Row] = {pin["identity"]: pin for pin in pins}
    identity = item["selected_identity"]
    _require(
        len(by_id) == len(pins)
        and by_id.keys() == {identity, *item["prior_pass_identities"].values()},
        "snapshot_set",
    )
    return by_id[identity]


def _failures(doc: Row, registry: dict[str, Entry]) -> dict[str, Row]:
    selected: dict[str, Row] = {}
    pages = set()
    for item in doc["failed"]:
        _require(
            isinstance(item, dict)
            and item.keys()
            == {
                "key",
                "original_completed",
                "original_outcome",
                "prior_pass_identities",
                "selected_identity",
                "verified_snapshots",
            }
            and isinstance(item["key"], str)
            and item["original_completed"] is False
            and _hex(item["selected_identity"])
            and _digests(item["prior_pass_identities"], PRIOR)
            and isinstance(item["verified_snapshots"], list),
            "failed_shape",
        )
        key = item["key"]
        _require(key not in selected, "failed_duplicate")
        entry = registry.get(key)
        page = entry is not None and entry.source_id == PAGE
        _require(
            entry is not None
            and not entry.skip_reason
            and (
                (page and entry.kind == "public_page" and entry.extension == "html")
                or (
                    entry.source_id in RASTERS
                    and entry.kind == "https_file"
                    and entry.extension == "tif"
                )
            ),
            "failed_class",
        )
        expected: Row = {"result": "FAIL", "reason": "unreachable"}
        if page:
            pages.add(key)
            expected = {"result": "FAIL", "reason": "http_status", "http_status": 403}
        _require(
            json.dumps(item["original_outcome"], sort_keys=True)
            == json.dumps(expected, sort_keys=True),
            "failed_outcome",
        )
        selected[key] = _signed(item, page)
    rasters = {
        k for k, e in registry.items() if e.source_id in RASTERS and not e.skip_reason
    }
    _require(
        len(pages) == 1
        and selected.keys() == rasters | pages
        and {registry[k].source_id for k in rasters} == RASTERS,
        "failed_scope",
    )
    return selected


def _journal(
    doc: Row, run: Row, profile: release_profile.Profile, registry: dict[str, Entry]
) -> Row:
    with _boundary("profile_mismatch"):
        # Version 2 omits this field precisely for full. Never infer a profile
        # from the environment or from the size of the registry.
        explicit = "assembly_profile" in doc
        _require(
            (
                release_profile.parse(doc["assembly_profile"]) is profile
                if explicit
                else profile is release_profile.Profile.FULL
            ),
            "profile_mismatch",
        )
    _require(
        doc.keys()
        == run.keys() | {"entries"} | ({"assembly_profile"} if explicit else set())
        and all(type(doc[k]) is type(v) and doc[k] == v for k, v in run.items()),
        "run_mismatch",
    )
    rows: Row = doc["entries"]
    _require(isinstance(rows, dict) and rows.keys() == registry.keys(), "journal_keys")
    _require(
        all(
            isinstance(row, dict) and type(row.get("completed")) is bool
            for row in rows.values()
        ),
        "completion_type",
    )
    return rows


def _skip(entry: Entry, line: str) -> bool:
    if is_own_run_entry(entry):
        return line == skip_line(entry.key, "own_run")
    if entry.source_id in TABLES:
        return bool(
            re.fullmatch(
                rf"SKIP {re.escape(entry.key)} (benchmark_metadata_unconfirmed"
                r" capture_route=(tried_absent|no_pinned_host|captured_pending_confirmation)"
                r"|(network_exhausted|access_obstacle) capture_route=tried_absent)",
                line,
            )
        )
    reason = {
        "cepii_baci": "baci_metadata_unconfirmed",
        "cepii_gravity": "gravity_metadata_unconfirmed",
        "atlas_complexity": "atlas_metadata_unconfirmed",
    }.get(entry.source_id, entry.skip_reason)
    if entry.kind == "besttime":
        reason = BESTTIME_KEYS_ABSENT
    return bool(reason) and line == skip_line(entry.key, reason)


def _unavailable(entry: Entry, line: str) -> str:
    allowed = set(CITATION_CLASS_DEFERRALS.get(entry.source_id, ()))
    allowed.update(
        f"http_status observed={status}"
        for status in CITATION_HTTP_DEFERRALS.get(entry.source_id, ())
    )
    return next(
        (
            reason.split()[0]
            for reason in allowed
            if entry.kind == "public_page"
            and not entry.skip_reason
            and line
            == f"UNAVAILABLE {entry.key} {reason} coverage=NO_DATA refetch=after_go_live"
        ),
        "",
    )


def _results(
    lines: list[str], registry: dict[str, Entry], failures: dict[str, Row]
) -> dict[str, str]:
    results: dict[str, str] = {}
    for position, line in enumerate(lines):
        if (
            line == "REFUSED fetch_archive assembly_fetch_refused"
            and position == len(lines) - 1
        ):
            continue
        tag, sep, detail = line.partition(" ")
        key, space, tail = detail.partition(" ")
        _require(
            (
                sep
                and space
                and key
                and tail
                and line == line.strip()
                and len(line.splitlines()) == 1
                and tag
                in {
                    "PASS",
                    "SKIP",
                    "FAIL",
                    "UNAVAILABLE",
                    "HELD",
                    "TERMS",
                    "LICENCE",
                    "EVIDENCE",
                    "COVERAGE",
                    "OMIT",
                }
            )
            or re.fullmatch(r"fdi_projects empty_coordinates=[0-9]+", line),
            "log_malformed",
        )
        if tag not in {"PASS", "SKIP", "FAIL", "HELD", "UNAVAILABLE"}:
            continue
        _require(key in registry, "log_key")
        _require(key not in results, "log_duplicate")
        results[key] = line
    failed = {k for k, v in results.items() if v.startswith("FAIL ")}
    _require(failed == failures.keys(), "log_failures")
    for key in failed:
        entry = registry[key]
        expected = (
            fail_line(key, "", "http_status", "http success", "403")
            if entry.source_id == PAGE
            else fail_line(
                key, entry.url, "unreachable", "reachable host", "unreachable"
            )
        )
        _require(results[key] == expected, "log_failure")
    # Unreachable entries are deferred. The page failure ends the first
    # pass before the retry pass. Never turn the untouched suffix into FAIL.
    order = []
    omitted = [line for line in lines if line.startswith("OMIT ")]
    for key, entry in registry.items():
        if omitted and _token_file(entry):
            continue
        if entry.kind == "besttime" and key not in results:
            continue
        order.append(key)
        if key in failed and entry.source_id == PAGE:
            break
    _require(
        list(results) == order
        and (
            not omitted
            or (
                len(omitted) == 1
                and re.fullmatch(
                    r"OMIT ntl_blackmarble: [A-Z_]+ absent; night-lights layer left out",
                    omitted[0],
                )
            )
        ),
        "log_contradiction",
    )
    return results


def _terms(log: Row, registry: dict[str, Entry], results: dict[str, str]) -> None:
    with _boundary("terms_invalid"):
        seen = set()
        for name in ("terms", "terms_attempts"):
            for row in log[name]:
                key = row["key"]
                entry = registry[key]
                valid: object = (
                    key in results
                    and key not in seen
                    and results[key].startswith(("PASS ", "SKIP "))
                )
                seen.add(key)
                if name == "terms_attempts":
                    stamp = row["terms_attempted_utc"]
                    reason = row["terms_unread_reason"]
                    valid = (
                        valid
                        and isinstance(reason, str)
                        and reason
                        and utc(stamp)
                        and row == terms_attempt_record(entry, reason, stamp)
                    )
                else:
                    valid = (
                        valid
                        and utc(row["retrieved_utc"])
                        and _hex(row["terms_sha256"])
                        and row
                        == {
                            "key": key,
                            "terms_sha256": row["terms_sha256"],
                            "terms_words": entry.terms_words,
                            "terms_read_on": entry.terms_read_on,
                            "terms_url": entry.terms_url,
                            "terms_fingerprint": FINGERPRINT_VISIBLE_TEXT,
                            "retrieved_utc": row["retrieved_utc"],
                        }
                    )
                _require(valid, "terms_invalid")


def _pass(entry: Entry, line: str, journal: Row) -> str:
    match = re.fullmatch(r"PASS \S+ sha256=([0-9a-f]{64}) host=([^\s]*)", line)
    _require(
        not is_own_run_entry(entry)
        and entry.kind not in {"register_file", "besttime"}
        and not entry.skip_reason
        and (
            line == citation_line(entry.key) if entry.kind == "citation_only" else match
        ),
        "log_pass",
    )
    digest = match[1] if match else "CITATION_ONLY"
    if "fetch" in journal:
        state = journal["fetch"]
        _require(
            RunRecord._valid_state(state)
            and state["digest"] == digest
            and match
            and state["fetch_host"] == match[2],
            "acquisition_mismatch",
        )
    return digest


def _outcome(
    log: Row, registry: dict[str, Entry], rows: Row, failures: dict[str, Row]
) -> BuildOutcome:
    _require(
        log.keys() == {"lines", "terms", "terms_attempts", "local_files"}
        and isinstance(log["lines"], list)
        and all(isinstance(line, str) for line in log["lines"])
        and isinstance(log["terms"], list)
        and isinstance(log["terms_attempts"], list)
        and isinstance(log["local_files"], dict)
        and log["local_files"].keys()
        == {"local_expectations/PUB-71.json", "review/district_layer_aliases.csv"}
        and all(
            s in ("present", "absent", "invalid") for s in log["local_files"].values()
        ),
        "log_shape",
    )
    lines = log["lines"]
    results = _results(lines, registry, failures)
    completed = {
        k
        for k, line in results.items()
        if line.startswith("PASS ") or is_own_run_entry(registry[k])
    }
    recorded = {k for k, row in rows.items() if row["completed"]}
    _require(len(recorded) == len(completed), "completion_count")
    _require(
        recorded == completed
        and all(rows[k] == {"completed": False} for k in rows.keys() - recorded),
        "completion_state",
    )
    manifests = {}
    attempts = []
    unavailable = {}
    audit = []
    for key, line in results.items():
        entry = registry[key]
        if line.startswith("PASS "):
            digest = _pass(entry, line, rows[key])
            if entry.source_id in NATIVE_SOURCES or entry.kind in {
                "public_page",
                "awards_intake",
            }:
                manifests[
                    key
                    if entry.kind in {"public_page", "awards_intake"}
                    else entry.source_id
                ] = digest
            if entry.source_id in INVESTMENT_SOURCES:
                attempts.append(
                    FetchAttempt(entry.source_id, key, "success", digest, "")
                )
                audit.append(f"EVIDENCE {key} retained")
        elif line.startswith("SKIP "):
            _require(_skip(entry, line), "log_skip")
        elif line.startswith("UNAVAILABLE "):
            reason = _unavailable(entry, line)
            _require(reason, "log_unavailable")
            unavailable[key] = reason
        elif line.startswith("HELD "):
            with _boundary("log_held"):
                selected_result(lines, key)
                tag = (
                    "held_hidden reason=publisher_rows_hidden"
                    if line.endswith("reason=publisher_rows_hidden")
                    else "held_withdrawn reason=publisher_withdrawn"
                )
                audit.append(f"EVIDENCE {key} {tag}")
    _require(
        sorted(audit) == sorted(line for line in lines if line.startswith("EVIDENCE ")),
        "log_evidence",
    )
    _terms(log, registry, results)
    retained = tuple(
        f"RETAINED {key} sha256={pin['body_sha256']} reason=failed_fetch_selected_receipt"
        for key, pin in sorted(failures.items())
    )
    return BuildOutcome(
        lines=tuple(lines) + retained,
        failure=None,
        manifests=manifests,
        investment_attempts=tuple(attempts),
        terms=tuple(log["terms"]),
        terms_attempts=tuple(log["terms_attempts"]),
        reused_times={},
        unavailable=tuple(unavailable),
        unavailable_reasons=unavailable,
    )


class _BoundCache(Path):
    """Keep the ordinary Path interface, including child paths made by readers.

    reviewed_selections reads snapshot_pins.json via Path.read_bytes. Supply
    exactly the bytes already admitted. A separate plain Path verifies disk.
    """

    pins: bytes
    proof: Proof

    def with_segments(self, *pathsegments: str | PathLike[str]) -> Self:
        path = super().with_segments(*pathsegments)
        path.pins = self.pins
        path.proof = self.proof
        return path

    def exists(self, *, follow_symlinks: bool = True) -> bool:
        if self.proof.files.get(self, ("", ""))[0] == "selection":
            return True
        return super().exists(follow_symlinks=follow_symlinks)

    def read_bytes(self) -> bytes:
        bound = self.proof.files.get(self)
        if bound and bound[0] == "selection":
            return self.pins
        identity = self.proof.indexes.get(self.parent)
        _require(identity is None or self.name == identity + ".json", "foreign_refused")
        body = super().read_bytes()
        if bound:
            _require(sha256_hex(body) == bound[1], "read_changed")
        return body


def _snapshot(
    directory: Path, pin: Row, proof: Proof, *, page: bool = False
) -> Snapshot:
    identity = pin["identity"]
    with _boundary("snapshot_path"):
        index = local(directory, f"index/{identity}.json")
    with _boundary("page_refused" if page else "snapshot_refused"):
        snap = read_snapshot(directory, identity)
        receipt = local(directory, snap.receipt_path.relative_to(directory).as_posix())
        body = local(directory, snap.path.relative_to(directory).as_posix())
        for label, path in (("receipt", receipt), ("index", index), ("body", body)):
            expected = pin[label + "_sha256"]
            _require(file_hash(path) == expected, label + "_pin")
            proof.files[path] = (label, expected)
        proof.indexes[index.parent] = identity
    _require(snap.sha256 == identity, "identity_mismatch")
    return snap


def _receipt(entry: Entry, snapshot: Snapshot) -> None:
    with _boundary("receipt_invalid"):
        reason = receipt_disagreement(entry, snapshot.sidecar)
    _require(not reason, "receipt_refused")


def _page(cache: _BoundCache, entry: Entry, pin: Row, snap: Snapshot) -> None:
    with _boundary("page_refused"):
        declaration = load_declaration(entry.key)
        validate_entry(entry, declaration)
        page = _json(snap.body)
        items = page["inputs"]
        stamp = page["retrieved_utc"]
        _require(
            type(page["version"]) is int
            and page["version"] == 2
            and page["source_id"] == entry.source_id
            and page["method"] == snap.sidecar["method"] == METHOD
            and page["as_of"] == utc(stamp).date().isoformat()
            and stamp == snap.sidecar["retrieved_utc"]
            and snap.sidecar["fetch_url"] == entry.url
            and snap.sidecar["row_count"] == 0
            and type(snap.sidecar["row_count"]) is int
            and page["publisher_date"] == declaration["publisher_date"]
            and page["rows"] == []
            and page["coverage"] == []
            and page["period_first"] is None
            and page["period_last"] is None
            and page["provenance"] == "Public"
            and page["completeness"] == "unknown"
            and isinstance(items, list)
            and declaration["reviewed_urls"] == [entry.url, entry.terms_url],
            "page_refused",
        )
        for item, ref, url in zip(
            items, pin["references"], declaration["reviewed_urls"], strict=True
        ):
            raw = _snapshot(
                Path(cache) / entry.key / ref["reference_key"],
                ref,
                cache.proof,
                page=True,
            )
            side = raw.sidecar
            _require(
                item["key"] == ref["reference_key"]
                and item["identity"] == ref["identity"]
                and item["sha256"] == ref["body_sha256"]
                and item["upstream_sha256"]
                == ref["upstream_sha256"]
                == side["upstream_sha256"]
                and item["url"] == side["fetch_url"] == url
                and item["extension"] == raw.path.suffix[1:] == "html"
                and item["representation"]
                == side["representation"]
                == "form_secret_removed"
                and side["key"] == entry.key
                and side["as_of"] == utc(side["retrieved_utc"]).date().isoformat()
                and not receipt_disagreement(entry, side),
                "page_refused",
            )
        selected_page(cache, entry)


@dataclass(frozen=True, repr=False)
class Prepared:
    entries: tuple[Entry, ...]
    profile: release_profile.Profile
    cache: _BoundCache
    outcome: BuildOutcome
    retained: int


def _prepare(cache: Path, evidence: Path, expected: str) -> Prepared:
    with _boundary("registry_refused"):
        entries = tuple(
            entry
            for entry in load_registry()
            if entry.kind not in {"cdse_backup", "company_web"}
        )
    proof = Proof()
    doc, _ = _artifact(evidence, expected, "evidence", proof)
    profile = _evidence(doc)
    omitted = release_profile.fetch_omitted(profile)
    registry = {e.key: e for e in entries if e.key not in omitted}
    pins = _failures(doc, registry)
    hashes = doc["original_artifact_sha256"]
    journal, _ = _artifact(
        cache / "build-run.json", hashes["build-run.json"], "journal", proof
    )
    rows = _journal(journal, doc["run"], profile, registry)
    log, _ = _artifact(
        cache / "build-log.json", hashes["build-log.json"], "failure_log", proof
    )
    outcome = _outcome(log, registry, rows, pins)
    selected, data = _artifact(
        cache / "snapshot_pins.json", hashes["snapshot_pins.json"], "selection", proof
    )
    _require(selected and all(map(_hex, selected.values())), "selection_shape")
    _require(pins.keys() <= selected.keys(), "selection_missing")
    _require(
        all(selected[k] == pin["identity"] for k, pin in pins.items()),
        "selection_mismatch",
    )
    bound = _BoundCache(cache)
    bound.proof = proof
    bound.pins = data
    for key, pin in pins.items():
        entry = registry[key]
        snap = _snapshot(cache / key, pin, proof)
        _receipt(entry, snap)
        if entry.source_id == PAGE:
            _page(bound, entry, pin, snap)
    return Prepared(entries, profile, bound, outcome, len(pins))


def _forbidden_transport(_request: object) -> NoReturn:
    raise RetainedError("retained_network_refused")


def run(
    cache: Path,
    evidence: Path,
    expected: str,
    *,
    captures: skip_admission.CaptureInputs | None = None,
) -> int:
    root = Path(__file__).resolve().parents[1]
    prepared = _prepare(cache, evidence, expected)
    with _boundary("config_refused"):
        configuration = load_generation_config(root)

    # Production.run binds its adapters before creating or clearing any output.
    # Check the same frozen outcome supplied to fetch_archive below.
    class RetainedProduction(Production):
        def adapters(self) -> dict[str, Callable[[], Mapping[str, str]]]:
            with _boundary("log_skip"):
                skip_admission.admit_skips(prepared.entries, prepared.outcome, captures)
            return super().adapters()

    try:
        with _boundary("assembly_refused"):
            build = RetainedProduction(
                prepared.entries,
                prepared.cache,
                root / "custodian/publicdata/review",
                root,
                _forbidden_transport,
                utc_now,
                lambda _seconds: None,
                ACQ38_SEED,
                {},
                fetcher=lambda: prepared.outcome,
                pin_generation_config=configuration,
                pin_auto_supply=True,
                profile=prepared.profile,
            )
            build.run()
    finally:
        prepared.cache.proof.verify()
    print(f"RETAINED ACQ38 entries={prepared.retained} assembly=complete")
    return 0


def _hash_argument(value: str) -> str:
    if not _hex(value):
        raise argparse.ArgumentTypeError("expected 64 lowercase hexadecimal digits")
    return value


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("cache", type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--expect-evidence-sha256", required=True, type=_hash_argument)
    args = parser.parse_args(argv)
    try:
        return run(args.cache, args.evidence, args.expect_evidence_sha256)
    except RetainedError as error:
        print(f"refused={error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
