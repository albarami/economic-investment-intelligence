# Decision 0168: One unavailable landmark citation snapshot moved after go-live

| | |
|---|---|
| Status | Owner decision, relayed on 2026-12-09 at 20:40; implementation awaits independent different-maker review |
| Date | 2026-12-09 |
| Scope | One registered citation snapshot; S2-T20; C-20; document 04 |
| Amends | Decision 0093 items 2 and 3 for this one snapshot only |
| Does not amend | Decisions 0085 and 0107; no approved decision record or dated paper under `docs/gate/` is edited; no box or gate is claimed |

## Context and authority

The owner said: "this is not a blocker we agreed . it can be part of the enhamcents afte r go live".
The word was relayed on 2026-12-09 at 20:40 and applied in lead ruling L-4481 items 1 to 3.
The following decision carries rule text revision r4, confirmed under L-4484 item 3.
The historical acquisition and probe findings in item 4 are the lead's reported evidence,
not a new live reading by this offline implementation.

## Decision

1. **Scope.** This applies only to the registered key `landmark_nabk_mast_climber_rental_qatar`. When its citation page ends with HTTP 500, 502 or 504 after the existing bounded attempts:
   - the fetch pass records the source as unavailable, with NO_DATA coverage and an after-go-live refetch obligation;
   - the absence is shown in the build log and in release coverage;
   - the fetch pass then continues with the other sources.
   A 503 keeps the existing capture route. Every other status, and every other key, keeps the existing terminal rule.
2. **What is kept, and what is never done.**
   - The source row, its prior receipt and its original retrieval date are kept.
   - No older page is selected as a fresh response.
   - No height or fact is produced from the unavailable page.
   - A failure record never satisfies the landmark receipt check or a height.
   - A warm cache gives the old page no fresh credit.
3. **Amendment.** This amends decision 0093 items 2 and 3 for this one snapshot only.
   - For S2-T20 and gate condition C-20, this one absent snapshot is a documented after-go-live enhancement, not an S2 blocker, provided every other criterion passes.
   - It closes no box and ticks no gate. S2-T20 and C-20 stay open until every other existing evidence requirement is met.
   - If a reviewed landmark height is later found to depend on this page, this decision does not authorise ticking that height or the gate.
4. **Why.**
   - From the whole acquisition that started at 17:07 on 9 December, every whole acquisition stopped at this one line with the generic reason http_status. The build line carries no number.
   - The lead's independent probes of the registered page read the numeric status: no answer within 90 seconds at 19:33:02, then 504 at every probe up to 20:34:49, except one 500 at 20:01:48.
   - Earlier builds that day had read the page: the whole acquisition that ended at 16:58 on 9 December recorded a PASS for this key.
   - Among the reviewed records held on 9 December, no height cites this page. Those records are the empty tracked sample and the one reviewed cache record, which has one row, cited to another publisher.
   - The page is one of 70 landmark citation entries, so one of 70 citation snapshots is absent.
   - The owner ruled that this is not a blocker and belongs to the enhancements after go-live.
5. **Closing check, after go-live.** A fresh bounded refetch of the registered page passes, with a verified hash, the licence basis and the normal receipt. The deferral path for this key is then removed.
6. **Rollback.** Revert the change; the key returns to the terminal rule.
7. **Date.** 2026-12-09. The owner's word was relayed on 2026-12-09 at 20:40.

## Implementation and follow-up

The closed `CITATION_HTTP_DEFERRALS` literal in `fetch/checks.py` is matched by exact
`source_id` and kind `public_page`, only after the existing bounded request attempts.
The unavailable line is `UNAVAILABLE <key> http_status observed=<status> coverage=NO_DATA refetch=after_go_live`.
No failure snapshot is written by this new path. This run carries an explicit unavailable-key
record through assembly, excludes the key from selections and citation credit, and releases
`NO_DATA` through `Absence("http_status", "citation_page_not_served")`. The one registry
change is that caveat key in this row's `caveat_keys`; all other fields stay.
A height citing this run's unavailable key refuses `landmark_heights_citation` with detail
`page_unavailable` before any page snapshot read, on warm and cold caches.

OI-494 stays OPEN with item 5's closing check in document 14 **ENHANCEMENT BACKLOG**,
**Work moved by decision 0168**, released after go-live. The deferral removes no other
citation or height requirement. The independent code review and the decision-text review
remain separate; this record claims neither and no gate evidence.

## Sources

- The owner's word, relayed on 2026-12-09 at 20:40; lead ruling L-4481 items 1 to 3.
- Lead rulings L-4480 items 1 to 4, L-4482 item 2, L-4483 items 1 to 4 and L-4484 items 2 and 3;
  rule text r4, source SHA-256 c60eaada0dea38954925c06eee3e684c9fbb672df8285835804ab84f61149e80.
- [Decision 0093](0093-landmark-hand-list-in-one-reviewed-cache-record.md) items 2 and 3;
  [decision 0107](0107-a-citation-page-the-publisher-no-longer-serves.md) items 1 and 3
  (the existing absence and early height-refusal precedent).
- TASKS.md **S2-T20 — Building heights for all of Qatar**; document 04
  **S2-P53 landmark hand-list placement and citation snapshots**; document 14
  **ENHANCEMENT BACKLOG**, **Work moved by decision 0168**; OPEN_ITEMS.md OI-494.
