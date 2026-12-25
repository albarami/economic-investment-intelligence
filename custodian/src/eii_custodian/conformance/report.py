"""Conformance reports name rules and counts and never a field value."""

from dataclasses import dataclass

from eii_custodian.conformance.constants import ADDRESS_TOKEN_PREFIXES

IDENTIFIER_MARK = "SYN-"


@dataclass(frozen=True)
class Entry:
    """One rule result. `count` is a row or occurrence count, never a field value."""

    rule_id: str
    reason: str
    count: int
    verdict: str


@dataclass(frozen=True)
class Report:
    """Pass or refuse for one suite run."""

    verdict: str
    entries: tuple[Entry, ...]
    evidence_class: str

    def text(self) -> str:
        """Render rule identifiers, reasons and counts only."""
        lines = [
            f"{entry.rule_id} {entry.reason} {entry.count} {entry.verdict}"
            for entry in self.entries
        ]
        lines.append(self.evidence_class)
        return "\n".join(lines)


def refuse(rule_id: str, reason: str, count: int = 1) -> Entry:
    """Build a refusing entry."""
    return Entry(rule_id=rule_id, reason=reason, count=count, verdict="refuse")


def scrub(
    entries: list[Entry], evidence_class: str, forbidden: tuple[str, ...]
) -> Report:
    """Drop any report whose text would carry an identifier or a supplied field value."""
    verdict = (
        "refuse" if any(entry.verdict == "refuse" for entry in entries) else "pass"
    )
    report = Report(
        verdict=verdict, entries=tuple(entries), evidence_class=evidence_class
    )
    rendered = report.text()
    folded = rendered.upper()
    leaked = (
        IDENTIFIER_MARK in rendered
        or any(prefix in folded for prefix in ADDRESS_TOKEN_PREFIXES)
        or any(token and token in rendered for token in forbidden)
    )
    if leaked:
        return Report(
            verdict="refuse",
            entries=(refuse("DAT-10", "REPORT_VALUE_SUPPRESSED", 1),),
            evidence_class=evidence_class,
        )
    return report
