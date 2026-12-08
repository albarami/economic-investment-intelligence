# Decision 0166: The IMF WEO and ILOSTAT parts of S2-T29's capture box move to S7-T25, and the World Development Indicators, Tawteen and school-directory parts stay in slice S2

| | |
|---|---|
| Status | Accepted, 2026-12-09, by the owner's word of 01:12 ("i agree should i tell him directly or you will"), answering the lead's grouped question of 2026-12-08 23:38, which put this carry to him with its value deferred; relayed by the observer at 01:12 and recorded by the advisor at 01:13; condition (item 7): neither S2-T26 box 1 nor S2-T29 box 19 is ticked until the lead reads TASKS.md on the merged head and confirms in writing that S7-T25 and S3-T06 each hold every carried criterion; if either lacks one, the lead reports the missing criterion to the owner and ticks neither, and decision 0165 point 10 states the same joint condition (lead rulings L-4357 and L-4365). Prepared as the documents-only carry record proposed in lead ruling L-4176 item 2; item 1 takes effect after the independent check of item 5 |
| Date | 2026-12-09 |
| Owner | The owner |
| Amends | [TASKS.md](../../TASKS.md): S2-T29 (one line after the decision 0064 item 28 amendment line; the words of every box kept) and S7-T25 (one new box after the box "Moved from S2-T26 by decision 0159 item 3"); document 12 TST-168, for slice S2 and one identity only, with no line of document 12 edited (item 6) |
| Does not amend | The words of any S2-T29 box, including the decision 0064 item 28 amendment box; the World Development Indicators (`wb_wdi`) capture, which stays in S2-T29; the Tawteen supplier (`suppliers_tawteen`) and private-school directory (`schools_private_directory`) questions (ii) and (iii) of the T29 analysis; decision 0159 and its moved box; S2-T26's ticked fourth box (ILOSTAT stays unavailable, never replaced); decision 0064 items 21, 22 and 28; `custodian/publicdata/review/benchmark_capture_pins.yaml`; `PIN_HOSTS`; the registry rows of `custodian/publicdata/sources.yaml`; AGENTS.md and CLAUDE.md; any pin, host, bound, code, test, plant or tolerance |
| Purpose | Move, unticked and word for word, the capture-attempt obligation of S2-T29's decision 0064 item 28 box for IMF WEO and ILOSTAT to S7-T25, the task designated to receive them and the task that already holds their readings under decision 0159, so that S7-T25 cannot pass without the attempt, while slice S2 keeps each source's dated skip line and the owner listing of any login route |
| Read first | TASKS.md **S2-T29 — The public sources outside every registry** (the line "Amendment (decision 0064 item 28)") and **S7-T25 — Cross-country comparison of starting a business (later card)**; [decision 0159](0159-s2-t26-box-3-three-benchmark-readings-moved-to-s7-t25.md); [decision 0064](0064-the-narrowing-rows-decided.md) items 21 and 28 |

## Context and evidence

1. **The box.** S2-T29 carries, under decision 0064 item 28, the box: "every source that refuses automated reading is
   tried by the browser-capture route through the receipt seam before any dated skip stands; where a login is
   required, the account is a set-up or spend choice the lead lists for the owner, and nothing is read behind a login
   until the owner holds it." (TASKS.md S2-T29, the line "Amendment (decision 0064 item 28)"; decision 0064 item 28,
   "Row 28, RESTORE ... Carried by S2-T29".) It is the nineteenth box of the task (the lane's kit for S2-T29 box
   19, section 1, its box-number exhibit).
2. **What is null, and why.**
   - The tracked capture-pin map `custodian/publicdata/review/benchmark_capture_pins.yaml` holds `null` for
     `wb_wdi`, `imf_weo` and `ilostat_qat`; its header reads "the lead fills a value only after an independent
     security review of the DER file's hash and host; null means no pinned host".
   - OPEN_ITEMS.md **S2-T29CAPPIN.b2 — reviewed benchmark capture pins remain pending**: all three values remain null
     until the lead places a reviewed DER file in the source's intake and records an APPROVED security review by
     another maker, and no host outside `PIN_HOSTS` can be pinned without a separate reviewed change to `PIN_HOSTS`.
   - The registry rows `imf_weo` and `ilostat_qat` of `custodian/publicdata/sources.yaml` have `url` and
     `fetch_host` empty and `skip_reason` `benchmark_metadata_unconfirmed`, so no capture host is chosen for them
     (the lane's analysis of S2-T29, item 1(a)).
   - So the ordinary build records `capture_route=no_pinned_host` before the skip (L-4200 item 6), which records no
     capture attempt (the comparison of Context item 3, section "Where base_is differs from the exhibits", "Capture-route status
     now exists").
3. **What the comparison found for the two sources.** The counted independent comparison (L-4039 item 1) records for
   each a dated refusal and no capture-attempt receipt, so its dated skip "does not stand" (the comparison, rows `imf_weo`
   and `ilostat_qat`; L-4039 item 2):
   - `imf_weo`: dated refusals read 2026-11-20 and 2026-12-04; a sign-in redirect recorded for the API-portal path,
     dated 2026-12-03 and not followed; "Mandatory login for every WEO route is not established" (comparison, `imf_weo`
     row, login column; L-4039 item 3; L-4176 item 2).
   - `ilostat_qat`: dated refusals read 2026-11-20 and 2026-12-04, and an unreviewed redirect kept; login "Not
     recorded as required" (comparison, `ilostat_qat` row; L-4176 item 2).
   - Box 19 stays OPEN on five sources: `suppliers_tawteen`, `schools_private_directory`, `wb_wdi`, `imf_weo` and
     `ilostat_qat` (L-4040 item 5; `unctad_fdi` was resolved for box 19 by L-4040 item 1).
4. **Who needs the two sources.** Decision 0064 item 21 assigns the cross-country card to S7-T25, the receiving task
   this record designates; it makes no task the only consumer. S7-T08 (its sub-step **held labour-table questions**)
   keeps its use of confirmed ILOSTAT, and S7-T12 (its sub-step **national benchmark context**) keeps its use of
   historical WEO; this record changes neither obligation. Decision 0159 item 1 moved the reading of IMF WEO and ILOSTAT (S2-T26's third box) to S7-T25,
   and S7-T25 returns `NO_DATA` with its reason for a benchmark that is not read (TASKS.md S7-T25, box "Moved from
   S2-T26 by decision 0159 item 3"). No screen of slice S2 shows an IMF WEO or ILOSTAT figure (decision 0159, Context
   item 4). The earlier-consumer checks on WEO and ILOSTAT are preserved (L-4040 item 4).
5. **Why decision 0159 does not already cover it.** Decision 0159 moved the reading to S7-T25 but amends no host and
   no T29 box, so S2-T29 box 19 still reaches these sources in S2 (L-4176 item 2, rows `imf_weo` and `ilostat_qat`;
   decision 0159, "Does not amend" row).
6. **The authority proposed.** L-4176 item 2 proposes this carry under "the owner's authority of 5 December 20:47";
   the lead applied those words as "every hold gets a named way around it ... Paid spend, security and privacy, and
   value cuts stay reserved to the owner" (L-4054 item 6). A deferral is a value question reserved to the owner
   (OWNER_RULES 9), so this record rests on the owner's word of 2026-12-09 01:12 and not on the 20:47 words alone (L-4349 item 2).

## Options

- **A (accepted).** Move the IMF WEO and ILOSTAT parts of the decision 0064 item 28 box to S7-T25, beside the
  readings decision 0159 already moved. Keep the World Development Indicators, Tawteen supplier and private-school
  directory parts in slice S2.
- **B.** Keep all five in slice S2. Then the capture-host task (input (i) of L-4176 item 2, the lane analysis's
  S2-T29CAPHOST.b1) covers the WEO and ILOSTAT hosts as well as the WDI host, each with its host read, reviewed DER pin
  and lead browser capture in S2 (the lane's analysis of S2-T29, items 3 and 4).

**Value deferred under option A (OWNER_RULES 9).** Slice S2 makes no browser-capture attempt for IMF WEO or ILOSTAT,
so their dated skips do not stand in S2 under the box; the attempt is owed at S7-T25 instead. Nothing is removed
(L-4176 item 2), and no S2 screen loses a figure (Context item 4).

## Decision (option A, accepted)

1. **What moves.** For IMF WEO (`imf_weo`) and ILOSTAT (`ilostat_qat`), the capture-attempt obligation of S2-T29's
   decision 0064 item 28 box moves unticked and word for word to S7-T25 (item 3). This record ticks nothing.
2. **What stays in slice S2.**
   - (a) **The dated skip line.** Each ordinary `./eii build-public` keeps printing, for each of the two keys, its
     `SKIP` line with the registry reason `benchmark_metadata_unconfirmed` and `capture_route=no_pinned_host`, as now
     (Context item 2; L-4200 item 6). The per-run route receipts of L-4200 item 6 keep recording those lines. The line
     is a dated record, never a claim that a capture was tried.
   - (b) **The login need, listed for the owner (decision 0064 item 28).** The lead lists for the owner, as a set-up
     or spend choice, the WEO API-portal sign-in route recorded on 2026-12-03 and not followed (Context item 3). No
     login requirement is inferred for any other WEO route or for ILOSTAT, no account is assumed held, and nothing is
     read behind a login until the owner holds it.
   - (c) **The other parts of the box.** The World Development Indicators (`wb_wdi`), Tawteen supplier
     (`suppliers_tawteen`) and private-school directory (`schools_private_directory`) parts stay in S2-T29 with their
     open records (L-4040 items 2, 3 and 5). The box is ticked only when those parts are met and items 2(a) and 2(b)
     are recorded; the gate record never records a moved part as met.
3. **S7-T25 gains one box**, placed immediately after its box "Moved from S2-T26 by decision 0159 item 3". In
   TASKS.md the decision link reads from the repository root (`docs/decisions/...`); every other byte is as quoted:
   "- Moved from S2-T29 by [decision 0166](0166-s2-t29-box-19-imf-weo-and-ilostat-capture-moved-to-s7-t25.md) item 3: [ ] S2-T29's box of decision 0064 item 28, word for word: "every source that refuses automated reading is tried by the browser-capture route through the receipt seam before any dated skip stands; where a login is required, the account is a set-up or spend choice the lead lists for the owner, and nothing is read behind a login until the owner holds it.", here for IMF WEO and ILOSTAT, before a refusal of either source's page stands as that source's `NO_DATA` reason under the box above."
4. **How TASKS.md shows it.** S2-T29 gains one line immediately after its line "Amendment (decision 0064 item 28)",
   byte for byte, with its link read from the repository root:
   "- Moved part ([decision 0166](0166-s2-t29-box-19-imf-weo-and-ilostat-capture-moved-to-s7-t25.md) item 1): the IMF WEO and ILOSTAT parts of the decision 0064 item 28 box are a criterion of S7-T25; their dated skip lines and the owner listing of the recorded WEO API-portal sign-in route stay here (item 2). The World Development Indicators, Tawteen supplier and private-school directory parts stay here. The words of every box are unchanged."
5. **The independent check.** One counted reader of a maker other than Anthropic (Anthropic is the maker of the lane that prepared it; L-4176 item 2)
   returns CONFIRMED or REFUTED for each statement of Context items 2 to 5 against the cited files at the base commit
   of the change, and for the byte-for-byte lines of items 3 and 4 in TASKS.md. If any is REFUTED, item 1 does not
   take effect until it is corrected and re-read.
6. **How the slice S2 gate counts the move.** TST-168 counts at slice S2 the carries of decision 0098 and those that
   later records add, as decision 0159 item 6 did for its one identity. This record amends that counting for slice S2
   and exactly one identity: the IMF WEO and ILOSTAT parts of S2-T29's decision 0064 item 28 box.
7. **The owner's condition before S2-T29 box 19 or S2-T26 box 1 is ticked.** The owner's word of 2026-12-09 01:12 is conditional, and the condition names S2-T29 box 19 and S2-T26 box 1. Neither box is ticked, on this record or on decision 0165, until both of these hold. First, the lines of items 3 and 4 and of decision 0165 point 9 are on the merged head. Second, the lead reads TASKS.md on that merged head and confirms in writing that S7-T25 and S3-T06 each hold every carried criterion: in S7-T25, the box of item 3 and the two boxes of decision 0165 point 8, wiring item 1; in S3-T06, the box of decision 0165 point 8, wiring item 2, and the pre-use line of its point 2. If either task lacks any of these criteria, the lead reports the missing criterion to the owner and ticks neither box. Decision 0165 point 10 states the same joint condition. Even then, box 19 is ticked only when the parts of item 2(c) are met and items 2(a) and 2(b) are recorded.

## What does not change

- Every S2-T29 box keeps its words; the decision 0064 item 28 box stays unticked.
- The World Development Indicators capture stays in S2-T29, with the receipt specification recorded in
  the lane's WDI evidence and intake check (L-4040 item 2) and the inputs (i) to (iii) of
  L-4176 item 2.
- The Tawteen question (ii) and the school-directory bound question (iii) of the lane analysis
  (item 1) are untouched: Tawteen's no-connection ruling and its reconciliation with the
  attempt obligation (the comparison, "The Tawteen question"; L-4039 item 3), and the school hold with no retained
  basis for a byte bound (L-4040 item 3).
- Decision 0159 and its moved S7-T25 box stay as recorded; S2-T26's fourth box stays ticked and ILOSTAT stays
  unavailable, never replaced (L-4176 item 2; L-4346 item 7).
- `benchmark_capture_pins.yaml` keeps its three keys and their `null` values; `PIN_HOSTS`, every registry row, host,
  bound, pin, code, test, plant and tolerance are unchanged. OPEN_ITEMS.md S2-T29CAPPIN.b2 stays open.

## Consequences

- **Effect.** The capture-host build of the lane analysis (S2-T29CAPHOST.b1) and the lead-shell host read that comes before it shrink to
  the World Development Indicators host only (the lane's analysis of S2-T29, item 3, "In parallel"). Box 19 stays OPEN in
  S2 on `wb_wdi`, `suppliers_tawteen` and `schools_private_directory`, with items 2(a) and 2(b) recorded for the two
  moved sources. At S7-T25 the capture-host read, the reviewed pin and the browser capture for WEO and ILOSTAT are
  owed before a refusal stands as either source's `NO_DATA` reason.
- Box 19 does not close this week on the current state (L-4349 item 6; L-4346 item 1).

## The owner's word

The owner gave his word on 2026-12-09 at 01:12 (OWNER_RULES 9; L-4349 item 2; L-4357).

## Sources

- Lead rulings L-4349 item 2(b); L-4357; L-4176 item 2; L-4200 item 6; L-4039 items 1 to 3; L-4040 items 1 to 5; L-4346 items 1
  and 7; L-4054 item 6.
- OWNER_RULES 9.
- TASKS.md S2-T29 (the decision 0064 item 28 amendment line) and S7-T25 (the box "Moved from S2-T26 by decision 0159
  item 3"), at main `d546fd2a`.
- [Decision 0064](0064-the-narrowing-rows-decided.md) items 21 and 28;
  [decision 0159](0159-s2-t26-box-3-three-benchmark-readings-moved-to-s7-t25.md), its "Does not amend" row and items 1,
  3, 4 and 6, the pattern for this move.
- `custodian/publicdata/review/benchmark_capture_pins.yaml` header; `custodian/publicdata/sources.yaml` rows
  `imf_weo` and `ilostat_qat`; OPEN_ITEMS.md S2-T29CAPPIN.b2; document 12 TST-168; all at main `d546fd2a`.
- The owner's word of 2026-12-09 01:12, relayed by the observer at 01:12 and recorded by the advisor at 01:13.
- The lane's kit for S2-T29 box 19, section 1 (its box-number exhibit).
- The lane's counted comparison of S2-T29 box 19 (L-4039 item 1), rows `imf_weo` and `ilostat_qat` and "The Tawteen question"; the lane's analysis of S2-T29.
