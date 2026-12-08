"""One result line per source. Lines never carry an environment value."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Literal

if TYPE_CHECKING:
    from eii_custodian.publicdata.fetch.registry import Entry

LocalFileStatus = Literal["present", "absent", "invalid"]

_SOURCE_KEY = re.compile(r"^[a-z][a-z0-9_.-]*(?:/[a-z][a-z0-9_.-]*)*$")
_BARE_DIGITS = re.compile(r"(?<![0-9])(?:[0-9]{8}|[0-9]{11})(?![0-9])")
_EVIDENCE_STATES = frozenset(
    {
        "retained",
        "missing_evidence",
        "failed",
        "unattempted",
        "held_hidden",
        "held_withdrawn",
    }
)
_EVIDENCE_REASONS = frozenset(
    {
        "",
        "fetch_failed",
        "publication_failed",
        "not_attempted_after_fail_fast",
        "snapshot_selection_missing",
        "publisher_rows_hidden",
        "publisher_withdrawn",
    }
)


def local_file_statuses(cache: Path, review: Path) -> dict[str, LocalFileStatus]:
    """Describe the two hand-written local inputs without exporting their values.

    The production readers alone decide validity. Reporting a refusal does not
    replace the stage's own refusal or make an absent alias file a build error.
    """
    from eii_custodian.publicdata.frame.live import district_aliases
    from eii_custodian.publicdata.stage import LOCAL_EXPECTATIONS_DIR, _local_expected

    def status(path: Path, reader: Callable[[], object]) -> LocalFileStatus:
        if not path.is_file():
            return "absent"
        try:
            reader()
        except (OSError, ValueError):
            return "invalid"
        return "present"

    expectations = f"{LOCAL_EXPECTATIONS_DIR}/PUB-71.json"
    aliases = "review/district_layer_aliases.csv"
    return {
        expectations: status(
            cache / expectations, lambda: _local_expected(cache, "PUB-71")
        ),
        aliases: status(cache / aliases, lambda: district_aliases(review, cache)),
    }


def evidence_line(
    key: str,
    status: str,
    reason: str = "",
    *,
    registry_keys: frozenset[str] | None = None,
) -> str:
    """Return an evidence outcome only for validated keys and closed reasons."""
    if registry_keys is None:
        from eii_custodian.publicdata.fetch.registry import load_registry

        registry_keys = frozenset(entry.key for entry in load_registry())
    if (
        _SOURCE_KEY.fullmatch(key) is None
        or key not in registry_keys
        or status not in _EVIDENCE_STATES
        or reason not in _EVIDENCE_REASONS
        or _BARE_DIGITS.search(key) is not None
        or _BARE_DIGITS.search(reason) is not None
    ):
        raise ValueError("unsafe_report")
    suffix = f" reason={reason}" if reason else ""
    return f"EVIDENCE {key} {status}{suffix}"


def skip_line(key: str, reason: str, *, capture_route: str | None = None) -> str:
    """Return the skip line for a row that this task does not fetch."""
    if capture_route is None:
        return f"SKIP {key} {reason}"
    if capture_route not in {
        "tried_absent",
        "no_pinned_host",
        "captured_pending_confirmation",
    }:
        raise ValueError("unsafe_report")
    return f"SKIP {key} {reason} capture_route={capture_route}"


def pass_line(key: str, digest: str, host: str) -> str:
    """Return the pass line for one stored file."""
    return f"PASS {key} sha256={digest} host={host}"


def held_line(
    key: str, digest: str, host: str, *, reason: str = "publisher_rows_hidden"
) -> str:
    """A verified historical selection is never a fresh PASS."""
    if reason not in {"publisher_rows_hidden", "publisher_withdrawn"}:
        raise ValueError("unsafe_report")
    return f"HELD {key} sha256={digest} host={host} reason={reason}"


def publisher_hidden_line(
    key: str, observed: str, retrieved: str, last_checked: str, kept: str
) -> str:
    """Keep the live observation, original retrieval and check dates separate."""
    return (
        f"COVERAGE {key} publisher_rows_hidden observed={observed} "
        f"retrieved={retrieved} last_checked={last_checked} kept={kept}"
    )


def publisher_withdrawn_line(
    key: str, observed: str, retrieved: str, last_checked: str, kept: str
) -> str:
    """Date the withdrawal separately from the retained snapshot's checks."""
    return (
        f"COVERAGE {key} publisher_withdrawn observed={observed} "
        f"retrieved={retrieved} last_checked={last_checked} kept={kept}"
    )


def selected_result(
    lines: Sequence[str], key: str
) -> tuple[str, dict[str, str] | None]:
    """Require one fetch result; a closed historical result needs dated coverage."""
    from .checks import PUBLISHER_HIDDEN_KEYS, PUBLISHER_WITHDRAWN_KEYS
    from .snapshots import utc

    passed = [line for line in lines if line.startswith(f"PASS {key} sha256=")]
    held = [line for line in lines if line.startswith(f"HELD {key} ")]
    reason = (
        "publisher_withdrawn"
        if key in PUBLISHER_WITHDRAWN_KEYS
        else "publisher_rows_hidden"
    )
    coverage = [line for line in lines if line.startswith(f"COVERAGE {key} {reason} ")]
    if len(passed) + len(held) != 1:
        raise ValueError("selected receipt missing")
    if not held:
        if coverage:
            raise ValueError("selected receipt missing")
        return passed[0].split("sha256=", 1)[1].split(" ", 1)[0], None
    if (
        key not in PUBLISHER_HIDDEN_KEYS and key not in PUBLISHER_WITHDRAWN_KEYS
    ) or len(coverage) != 1:
        raise ValueError("selected receipt missing")
    match = re.fullmatch(
        rf"HELD {re.escape(key)} sha256=([a-f0-9]{{64}}) host=[a-z0-9.-]+ reason={reason}",
        held[0],
    )
    dates = re.fullmatch(
        rf"COVERAGE {re.escape(key)} {reason} observed=(\S+) retrieved=(\S+) last_checked=(\S+) kept=([a-f0-9]{{64}})",
        coverage[0],
    )
    if match is None or dates is None or match[1] != dates[4]:
        raise ValueError("selected receipt missing")
    for stamp in dates.groups()[:3]:
        utc(stamp)
    return match[1], dict(
        zip(
            ("observed", "retrieved", "last_checked", "kept"),
            dates.groups(),
            strict=True,
        )
    )


def fail_line(key: str, url: str, check: str, expected: str, observed: str) -> str:
    """Return the failure line naming the check, the expected value and the observed value."""
    from eii_custodian.publicdata.fetch.transport import public_address

    comparison = (
        f" expected={expected} observed={observed}" if expected or observed else ""
    )
    address = public_address(url)
    address_slot = f" {address}" if address else ""
    return f"FAIL {key}{address_slot} {check}{comparison}"


def terms_changed_line(key: str, terms_url: str) -> str:
    """Return the line when a terms page differs from the previous build."""
    return f"TERMS {key} changed since the last build ({terms_url})"


def terms_host_line(key: str, host: str, terms_url: str) -> str:
    """Return the advisory when a terms host is not on the allow-list."""
    return f"TERMS {key} not read: host {host} is not on the allow-list ({terms_url})"


def terms_unread_line(key: str, check: str, terms_url: str) -> str:
    """Return the advisory when a terms page cannot be read."""
    return f"TERMS {key} not read: {check} ({terms_url})"


def licence_pending_line(
    key: str, licence_id: str, observed: str, date_read: str
) -> str:
    """Return the advisory when a fetched licence differs from the registry.

    Ruling L-1001 (decision 0059, the PUB-09 and PUB-97 passages): a licence
    different from the registry is recorded with the date read, pending a
    reviewer's record, and fails nothing.
    """
    return (
        f"LICENCE {key} read {date_read}: observed {observed} "
        f"differs from registry {licence_id}; pending a reviewer's record"
    )


def licence_unstated_line(key: str, licence_id: str, date_read: str) -> str:
    """Return the advisory when a portal states no licence at all.

    Ruling L-1016 (applying L-1001): a publisher-terms reading is a record,
    never a gate; a dataset-basis portal row that states no licence is
    recorded with the date read, pending a reviewer's record, and fails
    nothing. publisher_missing and publisher_mismatch stay refusals.
    """
    return (
        f"LICENCE {key} read {date_read}: no licence stated where registry "
        f"{licence_id} was expected; pending a reviewer's record"
    )


TERMS_HOST_NOT_LISTED = "host_not_allow_listed"


def terms_attempt_record(
    entry: Entry, reason: str, attempted_utc: str
) -> dict[str, object]:
    """Return one unread-terms attempt for the build log (S2-T08 part B, class 9).

    The attempt time and reason are kept apart from the row's recorded
    ``terms_read_on`` and own words, which are copied unchanged: an attempt is
    never a reading, so no reading date is made from it.
    """
    return {
        "key": entry.key,
        "terms_url": entry.terms_url,
        "terms_attempted_utc": attempted_utc,
        "terms_unread_reason": reason,
        "terms_read_on": entry.terms_read_on,
        "terms_words": entry.terms_words,
    }


def citation_line(key: str) -> str:
    """Return the line for a citation-only row."""
    return f"PASS {key} sha256=CITATION_ONLY host="


def coverage_line(figure_id: str) -> str:
    """Return the coverage line for a section 10 figure that is not measured yet."""
    return f"COVERAGE {figure_id} not_measured"


def coverage_count_line(key: str, reason: str, count: int) -> str:
    """Return the coverage line counting rows not kept for a named reason."""
    return f"COVERAGE {key} {reason} {count}"


def pin_share_line(inside: int, total: int) -> str:
    """Return the same-PIN address share line of LR-G4 for the build report."""
    return f"address_points_inside_same_pin: {inside}/{total}"


def log_line(relative: str) -> str:
    """Return the build-log path line. The path is relative to the repository."""
    return f"build-log: {relative}"
