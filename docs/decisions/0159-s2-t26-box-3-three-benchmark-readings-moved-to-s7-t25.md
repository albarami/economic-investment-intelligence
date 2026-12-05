# Decision 0159: The UNCTAD FDI, IMF WEO and ILOSTAT parts of S2-T26's third box move to S7-T25, and the World Development Indicators part stays in slice S2

| | |
|---|---|
| Status | Accepted, 2026-12-05, under the owner's words of 09:32 relayed by the observer ("dont ask me s2 must all pass today anything slowing it can go to after go live if no other silces needs it and if other slice needs it it goes to the backgrownd"), with the observer's concurrence of 16:29 for the owner and the advisor's of 16:44; the lead proposed it at 16:26 (lead rulings L-4024 and L-4027) |
| Date | 2026-12-05 |
| Owner | The owner |
| Amends | [TASKS.md](../../TASKS.md): S2-T26 (one line after the acceptance criteria; the words of every box kept), S7-T25 (one new box); document 12 TST-168, for slice S2 and one identity only, with no line of document 12 edited (item 6) |
| Does not amend | The words of any S2-T26 box; S2-T26's ticked fourth box (ILOSTAT stays unavailable, never replaced); decision 0064 items 21 and 22; the box 10 handoff of UNCTAD FDI and IMF WEO to S7-T25 already recorded on entry E31; AGENTS.md and CLAUDE.md; any code, test, plant, bound, host or tolerance |
| Purpose | Keep in slice S2 the World Development Indicators part of S2-T26's third box, whose readings slice S2 holds with the access confirmation still open (gap G8), while the three readings that the publishers' pages have not yet given move word for word to S7-T25, the only card that needs them, so that S7-T25 cannot pass without them |
| Read first | TASKS.md **S2-T26 — Benchmark sources and trade mirror reconciliation** and **S7-T25 — Cross-country comparison of starting a business (later card)**; `custodian/publicdata/review/trade_publisher_readings.yaml` at `a2ab16b7`; [decision 0064](0064-the-narrowing-rows-decided.md) items 21 and 22 |

## Context and evidence

1. **The box.** S2-T26's third box reads: "read each source page independently and confirm Qatar coverage,
   historical versus forecast fields, version, licence and tier". It applies to the benchmark sources of the task's
   goal: World Development Indicators, UNCTADstat (the FDI dataset), IMF WEO and ILOSTAT.
2. **What the reviewed readings establish.** The readings are `trade_publisher_readings.yaml` on main `a2ab16b7`.
   They come from S2-T26SRC.b4 with its counted readers, joined by Train S2-74 (pull request 254).
   - **World Development Indicators (`wb_wdi`), read, with the access confirmation still open:**
     - Qatar coverage: the Qatar key `QAT` and the years of the Qatar series that were read.
     - Version: the release of 2026-11-11.
     - Licence: CC BY 4.0, with its third-party caveat.
     - Access: the publisher classifies the dataset as Public and states access is free of charge. No publisher
       sentence read confirms that no sign-in is needed; visitor access remains the lead's assumption (K4), with gap
       G8 retained.
     - Historical versus forecast: the publisher states no status per value. This is recorded as gap G1, a field the
       publisher does not publish, and the values stay unclassified. Nothing is invented.
   - **UNCTAD FDI (`unctad_fdi`), incomplete:**
     - Confirmed: the licence (CC BY 3.0 IGO), the attribution and portal-level free access.
     - Unread: the selected FDI dataset and its version, the Qatar key and years, and the historical, estimate or
       forecast flags.
     - Portal-level access does not establish the tier of the selected dataset.
   - **IMF WEO (`imf_weo`), incomplete:**
     - Confirmed: the October 2026 release, and the portal's general sentence on coverage and projections.
     - Unread: the licence words (the copyright page answered 403), the tier, Qatar coverage, and the boundary
       between historical and forecast years for Qatar (the dataset, documentation and workbook pages answered 403).
   - **ILOSTAT (`ilostat_qat`), incomplete:**
     - Confirmed: the licence of the databases (CC BY 4.0), API version 1.1.0, and one table-of-contents row for
       Qatar, annual.
     - Unread: the selected series. Historical and projected years are not classified.
     - The source stays unavailable without substitution under the ticked fourth box.
3. **The gaps are the publishers' pages, not a lack of review.** No request goes to the UNCTAD hosts within today's
   budget (L-3996 item 5). The IMF pages refused the reads. No later read can be invented to close them.
4. **Who needs it.** Decision 0064 item 21 makes S7-T25 the only consumer of these benchmarks. Its third box already
   returns `NO_DATA` with its reason for a benchmark that is not read. No screen of slice S2 shows a UNCTAD FDI,
   IMF WEO or ILOSTAT figure. So, under the owner's words of 09:32, the three readings go to the background owner
   S7-T25 and not to the enhancement backlog.

## Options

- **A (accepted).** Move the UNCTAD FDI, IMF WEO and ILOSTAT parts of the third box to S7-T25. Keep the World
  Development Indicators part, with gaps G1 and G8, in slice S2.
- **B.** Keep all four in slice S2. The S2 gate then waits on publisher pages that refuse or are unread, with no
  request admitted today.

## Decision (option A, accepted)

1. **What moves.** For UNCTAD FDI, IMF WEO and ILOSTAT, the third box moves unticked and word for word to S7-T25
   (item 3), with each source's open fields as item 2 lists them. This record ticks nothing.
2. **What stays in slice S2, and its evidence.** The World Development Indicators part stays, with its evidence in
   `trade_publisher_readings.yaml`: the Qatar key and years, the 2026-11-11 release, CC BY 4.0, and gap G1 for
   historical versus forecast. Access: the publisher classifies the dataset as Public and states access is free of
   charge; no publisher sentence read confirms that no sign-in is needed, so visitor access remains the lead's
   assumption (K4), with gap G8 retained. The third box stays unticked while gap G8 is open. G8 closes only by a
   publisher or catalogue sentence in a dated and hashed reading, confirmed by a counted reader of a maker other than
   Anthropic; only then does the gate record entry tick the box, on this part only, and it never records a moved part
   as met.
3. **S7-T25 gains one box**, byte for byte. In TASKS.md the decision link reads from the repository root
   (`docs/decisions/...`); every other byte is as quoted:
   "- Moved from S2-T26 by [decision 0159](0159-s2-t26-box-3-three-benchmark-readings-moved-to-s7-t25.md) item 3: [ ] S2-T26's third box, word for word: "read each source page independently and confirm Qatar coverage, historical versus forecast fields, version, licence and tier", here for UNCTAD FDI, IMF WEO and ILOSTAT, each read from the publisher's own page with a dated and hashed reading before the card shows any figure of that source; until then that source returns `NO_DATA` with its reason, and no figure of another source stands in for it."
4. **How TASKS.md shows it.** S2-T26 gains one line after its acceptance criteria, byte for byte, with its link read
   from the repository root:
   "- Moved part ([decision 0159](0159-s2-t26-box-3-three-benchmark-readings-moved-to-s7-t25.md) item 1): the UNCTAD FDI, IMF WEO and ILOSTAT parts of the third box are a criterion of S7-T25; the World Development Indicators part, with gap G1, stays here. The words of every box are unchanged."
5. **The independent check.** One counted reader of a maker other than Anthropic returns CONFIRMED or REFUTED for
   each statement of item 2 against `trade_publisher_readings.yaml` at `a2ab16b7`, and for the byte-for-byte lines of
   items 3 and 4 in TASKS.md. If any is REFUTED, item 1 reopens before the S2 box is ticked.
6. **How the slice S2 gate counts the move.** At slice S2, TST-168 counts the carries of decision 0098 and those that
   decisions 0146 item 4, 0151 item 4, 0153 item 8, 0154 item 8 and 0155 item 8 add. This record amends that
   counting for slice S2 and exactly one identity: the UNCTAD FDI, IMF WEO and ILOSTAT parts of S2-T26's third box.

## What does not change

Every S2-T26 box keeps its words. The fourth box stays ticked, and ILOSTAT stays unavailable and is never replaced.
The box 10 handoff of UNCTAD FDI and IMF WEO to S7-T25 (entry E31, L-3996 item 5) stays as recorded. The `NO_DATA`
rule of S7-T25 keeps its reason. No check, test, plant, bound, host or tolerance changes. A field the publisher
does not state never becomes a value.

## Sources

- Owner's words of 2026-12-05 09:32, relayed by the observer.
- The observer's paper of 2026-12-05 16:29, item 3.
- The advisor's note of 2026-12-05 16:44.
- Lead rulings L-4024 and L-4027.
- The first independent check under item 5 (2026-12-05 17:19, Codex), which refuted the earlier statement that
  World Development Indicators access needs no registration; item 2 and the context were corrected to the readings'
  own words (K4, G8), and the box stays unticked.
- `custodian/publicdata/review/trade_publisher_readings.yaml` at `a2ab16b7`.
- TASKS.md S2-T26 and S7-T25.
- [Decision 0064](0064-the-narrowing-rows-decided.md) items 21 and 22.
- [Decision 0155](0155-s2-t23-selected-comtrade-stage-moved-to-s3.md), the pattern for this move.
