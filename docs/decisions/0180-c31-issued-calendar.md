# Decision 0180: Card C31's issued-series calendar for the bulk-month rule

| | |
|---|---|
| Status | Method choice of 2026-12-13, made by the advisor (Codex) and the observer (Claude), acting on the owner's delegated authority; recorded by the lead as lead ruling L-5284. The refusal it replaces is cleared only after a reviewer of a different maker approves the exact implementation |
| Date | 2026-12-13 |
| Owner | The lead, recording the delegated method choice |
| Amends | Document 07 card C31, its Formula (the words "(ASSUMPTION)" after the issued series' own national monthly totals become a pointer to this record); `OPEN_ITEMS.md` (one dated line under the S2-T50 C22/C30/C31 bulk-months entry); [docs/README.md](../README.md) (one decision-index row) |
| Does not amend | [Decision 0078](0078-c2-bulk-months-by-the-centred-median.md), C2's calendar, factor, window, zero-fill of C2's own missing months and the version `C2-v2`; cards C22 and C30; [decision 0175](0175-slice-s2-open-items-outside-decision-0146-carried-to-their-first-consumer.md) and its table; the `NO_DATA` answer for an activity the issued series does not cover (MTH-101, PUB-69); AGENTS.md and CLAUDE.md |
| Purpose | Fix the calendar on which card C31's issues take decision 0078's bulk rule. Decision 0078's change trigger requires a new decision record for a different calendar |
| Read first | Decision 0078 items 1 and 2 and its change triggers; decision 0175 item 4; document 07 card C31; document 04 rows `lic_issued` and PUB-69; `OPEN_ITEMS.md`, the S2-T50 C22/C30/C31 bulk-months entry |

## Context and evidence

- Card C31 says that issues take "the same bulk rule over the issued series' own national monthly totals". It marks this as an ASSUMPTION. It names whose totals feed the rule, but not their calendar.
- Decision 0078 item 1 fixes C2's calendar (January 2015 through May 2025), counts a calendar month without rows as zero, and gives windows of 7 to 13 months. Its change triggers say that a different factor, calendar or window needs a new decision record.
- Decision 0175 item 4 carries the S2-T50 item on the bulk months of C22, C30 and C31 to S3-T11.
- The S3-T11 packet PK-SERIES first read the calendar as the issued series' own first-to-last span. Its review (rv1, findings F2 and F3) rejected that reading as a new calendar rather than a reading of the text. The packet then made the issued route refuse until this decision was taken.
- The publisher states only the end of the issued series ("to May 2025", document 04 row `lic_issued`) and marks the series incomplete (PUB-69). The start of the calendar is therefore a method choice, not a publisher fact.
- An independent aggregate-only check found 125 of 125 months of January 2015 through May 2025 present in the receipted bytes of the issued series. The receipt hash prefix is `39d4087e27845c70`. No row value is recorded here.

## Decision

1. **The calendar.** Card C31's issued calendar is January 2015 through May 2025, both months included. On this calendar the issues take decision 0078's centred, end-cut thirteen-month median, factor 3 and strict comparison, unchanged.
2. **A missing month.** A month of that calendar with no issued row is no data. It is never counted as zero. The rule refuses with the named reason `c31_issued_month_missing`, and no bulk month of the issued series is returned. A month with a row whose count is zero is present.
3. **A short calendar.** A calendar shorter than seven months is refused (`short month calendar`), so every window stays within decision 0078's range of 7 to 13 months.
4. **Months outside the calendar.** Issued months before January 2015 stay available, for the D6 view of card C22 and for audit only. The C31 rule ignores them and does not delete them. A month after May 2025 is likewise outside the C31 rule.
5. **What stays.** C2, C22 and C30 keep C2's calendar and its zero-fill under decision 0078. An activity the issued series does not cover keeps `NO_DATA` with `openings_not_published_for_activity`.

## What does not change

- No source, pin, receipt, release table, privacy rule or slice gate changes.
- Rows are deleted from no table.

## Sources

- The advisor's message of 2026-12-13, 19:42:23 (Qatar time), agreeing the observer's four terms, and lead ruling L-5284.
- Document 07 card C31 and document 04 rows `lic_issued` and PUB-69.
- Decision 0078 items 1 and 2 and its change triggers; decision 0175 item 4.
- The PK-SERIES review findings F2 and F3 (rv1), and the packet's question record of the same date.
