"""Conformance reports name rules and counts and never a field value."""

from dataclasses import dataclass

from eii_custodian.conformance.identifiers import holds_identifier

IDENTIFIER_MARK = "SYN-"
DROPPED_CLASS = "suppressed"


@dataclass(frozen=True)
class Entry:
    """One rule result. `count` is a row or occurrence count, never a field value."""

    rule_id: str
    reason: str
    count: int
    verdict: str

    @property
    def table(self) -> str:
        """Name the closed activity table for its row and primary-row refusals."""
        return "establishment_activity" if self.rule_id in {"DAT-21", "DAT-23"} else ""


@dataclass(frozen=True)
class Report:
    """Pass or refuse for one suite run."""

    verdict: str
    entries: tuple[Entry, ...]
    evidence_class: str

    def text(self) -> str:
        """Render rule identifiers, reasons and counts only."""
        lines = [
            " ".join(
                part
                for part in (
                    entry.rule_id,
                    entry.reason,
                    entry.table,
                    str(entry.count),
                    entry.verdict,
                )
                if part
            )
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
    leaked = (
        IDENTIFIER_MARK in rendered
        or holds_identifier(rendered)
        or any(token and token in rendered for token in forbidden)
    )
    if leaked:
        return Report(
            verdict="refuse",
            entries=(refuse("DAT-10", "REPORT_VALUE_SUPPRESSED", 1),),
            evidence_class=DROPPED_CLASS,
        )
    return report
