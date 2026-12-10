# Decision 0168: One unavailable landmark citation snapshot moved after go-live

| | |
|---|---|
| Status | Owner decision of 2026-12-09, relayed at 20:40, scoped to the one registered citation snapshot named below (lead ruling L-4620 item 6); rule text r6 under L-4486 and L-4488; implemented by pull request 315, merged as `b5692dde841d998e0a149bbbf0e8ad859c5a6192`, with its merge record in pull request 316; it gives no checkbox credit |
| Date | 2026-12-09 |
| Scope | One registered citation snapshot; S2-T20; C-20; document 04 |
| Amends | Decision 0093 items 2 and 3 for this one snapshot only |
| Does not amend | Decisions 0085 and 0107; no approved decision record or dated paper under `docs/gate/` is edited; no box or gate is claimed |

## Context and authority

The owner said: "this is not a blocker we agreed . it can be part of the enhamcents afte r go live".
The word was relayed on 2026-12-09 at 20:40 and applied in lead ruling L-4481 items 1 to 3.
The following decision carries rule text revision r6 under L-4486 and L-4488.
The existing request path was confirmed offline to make four opener calls on
`unreachable`, using `MAX_RETRIES = 3` and `ATTEMPT_LIMIT = MAX_RETRIES + 1`.
The historical acquisition and probe findings in item 4 are the lead's reported evidence,
not a new live reading by this offline implementation.

## Decision

1. **Scope.** This applies only to the registered key `landmark_nabk_mast_climber_rental_qatar`. When its citation page ends with HTTP 500, 502 or 504, or with the observed fetch class `unreachable`, after the existing bounded request attempts (up to four, `ATTEMPT_LIMIT` in the fetch transport):
   - the fetch pass records the source as unavailable, with NO_DATA coverage and an after-go-live refetch obligation;
   - the absence is shown in the build log and in release coverage;
   - the record names the class the build observed: the HTTP status, or `unreachable`. An `unreachable` record is never described as HTTP 504 or as a timeout, because that class also covers connection and name-resolution failures;
   - the fetch pass then continues with the other sources.
   A 503 keeps the existing capture route. A `blocked_host` fault stays terminal. Every other status and class, and every other key, keeps the existing terminal rule.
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
   - The owner's list named HTTP 500, 502 and 504. Under the owner's delegation of S2 decisions of 9 December 02:26, the list was extended for this same key only to the observed `unreachable` class: the build's read timeout is 60 seconds and, in one measurement by the lead on 9 December, the publisher's gateway answered 504 after about 60.5 seconds. So the same outage can appear to the build as either `http_status` or `unreachable`, and the build does not tell which an `unreachable` result was.
5. **Closing check, after go-live.** A fresh bounded refetch of the registered page passes, with a verified hash, the licence basis and the normal receipt. The deferral path for this key is then removed.
6. **Rollback.** Revert the change; the key returns to the terminal rule. Remove the single-key `unreachable` case to return that class to the terminal rule.
7. **Date.** 2026-12-09. The owner's word was relayed on 2026-12-09 at 20:40.

## Implementation and follow-up

The closed `CITATION_HTTP_DEFERRALS` and sibling `CITATION_CLASS_DEFERRALS` literals
in `fetch/checks.py` match exact `source_id` and kind `public_page` after the existing
bounded request attempts. The HTTP path requires reason `http_status` and its listed
status; the class path requires reason `unreachable` and no HTTP status.
The HTTP line remains `UNAVAILABLE <key> http_status observed=<status> coverage=NO_DATA refetch=after_go_live`.
The class line is `UNAVAILABLE <key> unreachable coverage=NO_DATA refetch=after_go_live`.
The HTTP deferral writes no failure snapshot; the class keeps the existing capture
route's `failures` record, reason `unreachable`, coverage `NO_DATA`, without treating
it as a receipt. This run carries its unavailable keys and observed reasons through
assembly, excludes the key from selections and citation credit, and releases `NO_DATA`
through `Absence(observed_reason, "citation_page_not_served")`, where `observed_reason`
is `http_status` or `unreachable` from this run, never reconstructed from the cache.
The b1 registry change is that caveat key in this row's `caveat_keys`; this extension
changes no registry field.
A height citing this run's unavailable key refuses `landmark_heights_citation` with detail
`page_unavailable` before any page snapshot read, on warm and cold caches.

OI-494 stays OPEN with item 5's closing check in document 14 **ENHANCEMENT BACKLOG**,
**Work moved by decision 0168**, released after go-live. The deferral removes no other
citation or height requirement. The independent code review and the decision-text review
remain separate; this record claims neither and no gate evidence.

## Sources

- The owner's word, relayed on 2026-12-09 at 20:40; lead ruling L-4481 items 1 to 3.
- Lead rulings L-4480 items 1 to 4, L-4482 item 2, L-4483 items 1 to 4 and L-4484 items 2 and 3;
  lead rulings L-4486 items 1 to 4 and L-4488 items 1 to 3;
  rule text r6, source SHA-256 95cff3474ad96889e7f415e820dbef89d73410f4de9171561c462ee192d561a5.
- [Decision 0093](0093-landmark-hand-list-in-one-reviewed-cache-record.md) items 2 and 3;
  [decision 0107](0107-a-citation-page-the-publisher-no-longer-serves.md) items 1 and 3
  (the existing absence and early height-refusal precedent).
- TASKS.md **S2-T20 — Building heights for all of Qatar**; document 04
  **S2-P53 landmark hand-list placement and citation snapshots**; document 14
  **ENHANCEMENT BACKLOG**, **Work moved by decision 0168**; OPEN_ITEMS.md OI-494.
