# Decision 0167: The Comtrade part and the World Development Indicators live-build read of S2-T26's box of decision 0064 item 22 move to S3-T06, its UNCTAD FDI, IMF WEO and ILOSTAT parts move to S7-T25, and the World Development Indicators URL and byte bound stay in slice S2

| | |
|---|---|
| Status | Accepted by the owner, 2026-12-09, option A, by the owner's word of 02:27 Qatar ("Accept option A"), relayed by the advisor's note of 02:27 with its receipt in the advisor's owner folder of 02:27 (lead ruling L-4376). It covers S2-T26's box of decision 0064 item 22 (its tenth box) only; it ticks no box and activates no source. Prepared as the documents-only carry record proposed in lead ruling L-4358 item 4, in the form of [decision 0159](0159-s2-t26-box-3-three-benchmark-readings-moved-to-s7-t25.md); item 1 takes effect after the independent check of item 7, item 2 only after the concurrence it names returns CONFIRMED, and the S2 box is ticked only under the lead's safeguard of item 9 |
| Date | 2026-12-09 |
| Owner | The owner |
| Amends | [TASKS.md](../../TASKS.md): S2-T26 (one line after its line "Amendment (decision 0064 item 22)"; the words of every box kept), S3-T06 (two new boxes in its **public-source fact bindings** sub-step) and S7-T25 (one new box); document 12 TST-168, for slice S2 and the identities of item 8 only, with no line of document 12 edited |
| Does not amend | The words of any S2-T26 box, including the box of decision 0064 item 22; decision 0064 items 21 and 22; decisions 0155, 0159, 0165 and 0166 and the boxes and lines they added; gap G8 and its closing proposition (decision 0165 point 1); the pre-use boundary of decision 0165 point 2; S2-T26's ticked fourth box (ILOSTAT stays unavailable, never replaced); the S2-T26 gate record line of entry E31; OI-309, which stays carried to S3-T11 under decision 0146 item 4; the S2-T24, S2-T25 and S2-T28 parts of decision 0064 item 22; the registry rows of `custodian/publicdata/sources.yaml`; `custodian/publicdata/review/trade_publisher_readings.yaml`; AGENTS.md and CLAUDE.md; any code, test, plant, bound, host or tolerance |
| Purpose | Let S2-T26's box of decision 0064 item 22 be judged in slice S2 on the one part slice S2 holds, the World Development Indicators URL and byte bound, while each part slice S2 cannot give moves unticked and word for word to the later task that consumes it, beside the boxes that task already holds for the same source, so that the receiving task cannot pass without it |
| Read first | TASKS.md **S2-T26 — Benchmark sources and trade mirror reconciliation** (the line "Amendment (decision 0064 item 22)" and the lines "S2 gate record, entry E31" and "S2 gate record, catalogue evidence for box 10"), **S3-T06 — `sector_facts`** (sub-step **public-source fact bindings**) and **S7-T25 — Cross-country comparison of starting a business (later card)**; [decision 0064](0064-the-narrowing-rows-decided.md) items 21 and 22; [decision 0155](0155-s2-t23-selected-comtrade-stage-moved-to-s3.md); [decision 0159](0159-s2-t26-box-3-three-benchmark-readings-moved-to-s7-t25.md); [decision 0165](0165-s2-t26-g8-and-box-1-selected-exports-carried.md); [decision 0166](0166-s2-t29-box-19-imf-weo-and-ilostat-capture-moved-to-s7-t25.md); [the retained catalogue evidence for box 10](../gate/S2-T26-10-CATALOGUE-EVIDENCE-2026-12-02.md) |

## Context and evidence

1. **The box, which is the criterion that moves.** S2-T26 carries, under decision 0064 item 22, this box (its
   tenth), quoted word for word from TASKS.md S2-T26, the line "Amendment (decision 0064 item 22)", at `d546fd2a`:
   "the lead confirms the URL and byte bound of Comtrade, World Development Indicators, UNCTAD FDI, IMF WEO and ILOSTAT from the publisher's metadata, no bound invented, and the live build reads them (OI-309); the cross-country comparison card of S7-T25 waits on these benchmarks (item 21)."
   The box's words are what this record moves, in part, and what every receiving box below quotes. For context only,
   and not as a moved criterion, decision 0064 item 22 reads: "The lead confirms the URL and the byte bound of each
   registry row not read by the live build from the publisher's metadata, and no bound is invented. Then S2-T24 reads
   BACI, S2-T25 Gravity and the Atlas of complexity, S2-T26 Comtrade, World Development Indicators, UNCTAD FDI, IMF
   WEO and ILOSTAT, and S2-T28 the accident table (activated through S2-T29's amendment of 2026-11-16)." The box
   holds two phrases for each of its five sources: the URL and byte bound confirmed from the publisher's metadata
   with no bound invented, and "and the live build reads them".
2. **What the registry rows hold** (`custodian/publicdata/sources.yaml` at `d546fd2a`, fields `url`, `fetch_host` and
   `skip_reason` only; lead ruling L-4358 item 3):
   - `un_comtrade`: `url` and `fetch_host` empty; `skip_reason` `metadata_unconfirmed`. Decision 0155 carried S2-T23's
     selected Comtrade stage to slice S3 but names no phrase of decision 0064 item 22. Unmet in slice S2.
   - `wb_wdi`: `url` and `fetch_host` set, on the World Bank data catalog file host; `skip_reason`
     `benchmark_metadata_unconfirmed`, which decision 0165 point 2 now holds while gap G8 is open. So no live-build
     read of the World Development Indicators can happen in slice S2 (L-4358 item 2).
   - `unctad_fdi` and `imf_weo`: `url` and `fetch_host` empty; `skip_reason` `benchmark_metadata_unconfirmed`. The
     S2-T26 gate record line of entry E31 says "UNCTAD FDI and IMF WEO have no reviewed export address or redirect,
     so no origin is owed; they stay open under box 10 as recorded for S7-T25 (L-3996 item 5)". That is a record,
     not a carry (L-4358 item 3). Unmet in slice S2.
   - `ilostat_qat`: `url` and `fetch_host` empty; `skip_reason` `benchmark_metadata_unconfirmed`. ILOSTAT stays
     unavailable under S2-T26's ticked fourth box, never replaced. Unmet in slice S2.
3. **What slice S2 holds for the World Development Indicators URL and byte bound.** Lead ruling L-4358 item 2 reads
   the item 22 phrase "confirms the URL and the byte bound ... from the publisher's metadata, and no bound is
   invented" as met for the World Development Indicators by an existing reading on main `d546fd2a`, subject to one
   independent concurrence (lead ruling L-4082 item 2, for a holdings-first equivalent):
   - `custodian/publicdata/review/trade_publisher_readings.yaml`, the page reading `wdi_catalog_r1204`: a publisher
     catalog page read on 2026-12-04, status 200, with a complete body. Its `export_file` fact gives the CSV address
     and the byte size as the catalog's own distribution record.
   - `custodian/publicdata/sources.yaml`, registry row `wb_wdi`: its `url` and `stream_max_bytes` carry that same
     address and size.
   No value is copied here: each is cited as held at its anchor. No new request is needed or made (L-4358 item 2).
   The phrase left unmet for the World Development Indicators is the second one, "and the live build reads them".
4. **The receiving boxes already in place, and why they do not already cover box 10.**
   - S3-T06, **public-source fact bindings**, holds the box "Moved from S2-T23 by decision 0155 item 5" (the first
     selected Comtrade export and its ordinary build) and the box "Moved from S2-T26 by decision 0165 item 8" (the
     selected World Development Indicators export, bound by an ordinary build receipt) with the line "Pre-use
     boundary (decision 0165 item 2)".
   - S7-T25 holds the boxes "Moved from S2-T26 by decision 0159 item 3" (S2-T26's third box), "Moved from S2-T29 by
     decision 0166 item 3" (the capture attempt) and "Moved from S2-T26 by decision 0165 item 8" (S2-T26's first box,
     selected exports).
   - None of those boxes quotes S2-T26's box of decision 0064 item 22: none requires the URL and byte bound to be
     confirmed from the publisher's metadata with no bound invented, and none names the item 22 live-build read
     (L-4358 item 3). The owner's word of 2026-12-09 01:12 covers S2-T26's first box and S2-T29's box of decision
     0064 item 28 only; it does not move box 10 (L-4358 item 3, the advisor's note of 01:20 agreed).
5. **Who needs it.** Decision 0064 item 21 assigns the cross-country card to S7-T25, the receiving task designated by
   this record. TASKS.md S7-T08 (its sub-step **held labour-table questions**) retains its use of confirmed ILOSTAT,
   and S7-T12 (its sub-step **national benchmark context**) retains its use of UNCTADstat and historical WEO; this
   record changes neither obligation nor its required evidence (decision 0166, Context item 4). S3-T06's **public-source fact bindings** sub-step names S2-T26 as an
   input and is the slice S3 binding of Comtrade (decision 0155 item 5) and of the World Development Indicators
   (decision 0165 point 2 and point 8). No screen of slice S2 shows a Comtrade figure (decision 0155, Context item
   4), a UNCTAD FDI, IMF WEO or ILOSTAT figure (decision 0159, Context item 4) or a World Development Indicators
   figure while G8 is open (decision 0165 point 4).

## Options

- **A (accepted).** Move the Comtrade part of the box, and the World Development Indicators live-build read, to
  S3-T06; move the UNCTAD FDI, IMF WEO and ILOSTAT parts to S7-T25; keep the World Development Indicators URL and
  byte bound in slice S2, recorded as met once the concurrence of item 2 returns CONFIRMED.
- **B.** Keep all five sources in slice S2. The S2 gate then waits on a completed publisher-metadata confirmation of
  the selected exports that slice S2 does not hold for four sources (their registry rows have no `url`, Context item
  2) and on a World Development Indicators
  live-build read that decision 0165 point 2 forbids while G8 is open.

## Decision (option A, accepted)

1. **What moves.** These parts of S2-T26's box of decision 0064 item 22 move unticked and word for word:
   - the Comtrade (`un_comtrade`) part, both phrases, to S3-T06's **public-source fact bindings** sub-step (item 3);
   - the World Development Indicators (`wb_wdi`) live-build read, "and the live build reads them", to the same
     sub-step, opened when G8 closes (item 4);
   - the UNCTAD FDI (`unctad_fdi`), IMF WEO (`imf_weo`) and ILOSTAT (`ilostat_qat`) parts, both phrases, to S7-T25
     (item 5).

   This record ticks nothing.
2. **What stays in slice S2, and its evidence.** The World Development Indicators URL and byte
   bound stay, with the evidence of Context item 3. They are recorded as met in slice S2 only when the one
   independent concurrence that lead ruling L-4082 item 2 requires returns CONFIRMED: one counted reader of a maker
   other than Anthropic, reading the cited files at `d546fd2a`, joined to the counted reading of decision 0165 as one
   extra statement (lead ruling L-4358 items 2 and 6). Until then they are not recorded as met. If it returns
   REFUTED, they are not recorded as met, they stay open in this box in slice S2, no part of them moves by this
   record, and the lead puts the question back to the owner.
3. **S3-T06 gains one box** in its **public-source fact bindings** sub-step, placed immediately after its box "Moved
   from S2-T23 by decision 0155 item 5". In TASKS.md the decision link reads from the repository root
   (`docs/decisions/...`); every other byte is as quoted:
   "- Moved from S2-T26 by [decision 0167](0167-s2-t26-box-10-item-22-parts-moved-to-s3-t06-and-s7-t25.md) item 3: [ ] S2-T26's box of decision 0064 item 22, word for word: "the lead confirms the URL and byte bound of Comtrade, World Development Indicators, UNCTAD FDI, IMF WEO and ILOSTAT from the publisher's metadata, no bound invented, and the live build reads them (OI-309); the cross-country comparison card of S7-T25 waits on these benchmarks (item 21).", here for Comtrade (registry row `un_comtrade`): its URL and byte bound are confirmed from the publisher's metadata with no bound invented, and the live build reads the export of the box above with an ordinary build receipt, before any Comtrade figure is bound to a typed fact."
4. **S3-T06 gains a second box** in the same sub-step, placed immediately after its line "Pre-use boundary (decision
   0165 item 2)", with the same link rule:
   "- Moved from S2-T26 by [decision 0167](0167-s2-t26-box-10-item-22-parts-moved-to-s3-t06-and-s7-t25.md) item 4: [ ] S2-T26's box of decision 0064 item 22, word for word: "the lead confirms the URL and byte bound of Comtrade, World Development Indicators, UNCTAD FDI, IMF WEO and ILOSTAT from the publisher's metadata, no bound invented, and the live build reads them (OI-309); the cross-country comparison card of S7-T25 waits on these benchmarks (item 21).", here for the World Development Indicators (registry row `wb_wdi`) and its words "and the live build reads them" only: the live build reads the selected export at the URL and byte bound of the registry row with an ordinary build receipt. It is not started while gap G8 is open (the pre-use boundary above) and opens when G8 closes."
5. **S7-T25 gains one box**, placed immediately after its second box "Moved from S2-T26 by decision 0165 item 8" (the
   IMF WEO and ILOSTAT publisher-identity box), with the same link rule:
   "- Moved from S2-T26 by [decision 0167](0167-s2-t26-box-10-item-22-parts-moved-to-s3-t06-and-s7-t25.md) item 5: [ ] S2-T26's box of decision 0064 item 22, word for word: "the lead confirms the URL and byte bound of Comtrade, World Development Indicators, UNCTAD FDI, IMF WEO and ILOSTAT from the publisher's metadata, no bound invented, and the live build reads them (OI-309); the cross-country comparison card of S7-T25 waits on these benchmarks (item 21).", here for UNCTAD FDI, IMF WEO and ILOSTAT: each source's URL and byte bound are confirmed from the publisher's metadata with no bound invented, and the live build reads that source with an ordinary build receipt, before the card shows any figure of that source; until then that source returns `NO_DATA` with its reason, and no figure of another source stands in for it."
6. **How TASKS.md shows it.** S2-T26 gains one line immediately after its line "Amendment (decision 0064 item 22)",
   byte for byte, with its link read from the repository root:
   "- Moved part ([decision 0167](0167-s2-t26-box-10-item-22-parts-moved-to-s3-t06-and-s7-t25.md) item 1): in the box of decision 0064 item 22, the Comtrade part and the World Development Indicators live-build read are a criterion of S3-T06, and the UNCTAD FDI, IMF WEO and ILOSTAT parts are a criterion of S7-T25; the World Development Indicators URL and byte bound stay here (item 2). The words of every box are unchanged."
7. **The independent check.** One counted reader of a maker other than Anthropic (Anthropic is the maker of the lane
   that drafted it) returns CONFIRMED or REFUTED for each statement of Context items 2 to 4 against the cited files at
   the base commit of the change, and for the byte-for-byte lines of items 3 to 6 in TASKS.md. If any is REFUTED,
   item 1 does not take effect until it is corrected and re-read. This check is separate from the concurrence of
   item 2.
8. **How the slice S2 gate counts the move.** TST-168 counts at slice S2 the carries of decision 0098 and those that
   later records add, as decision 0159 item 6, decision 0165 point 7 and decision 0166 item 6 did for their
   identities. This record amends that counting for slice S2 and exactly these identities of S2-T26's box of
   decision 0064 item 22: its Comtrade part, its World Development Indicators live-build read, and its UNCTAD FDI,
   IMF WEO and ILOSTAT parts.
9. **The lead's safeguard before the S2 box is ticked.** This condition is the lead's own safeguard, not a
   condition the owner set; it follows the form of decision 0165 point 10. The owner's word of
   2026-12-09 02:27, "Accept option A", did not strike it, so it holds. S2-T26's box of decision 0064 item 22 is not ticked
   on this record until three things hold. First, the concurrence of item 2 has returned CONFIRMED. Second, the lines
   of items 3 to 6 are on the merged head. Third, the lead reads TASKS.md on that merged head and confirms in writing
   that every receiving task holds every carried criterion: S3-T06 the boxes of items 3 and 4, and S7-T25 the box of
   item 5. If either task lacks any of them, the lead reports the missing criterion to the owner and nothing is
   ticked. Otherwise the gate record entry ticks the box on the World
   Development Indicators URL and byte bound only. The gate record lists every moved identity as moved and never as
   met.

## Value lost (rule 9, for the owner)

What slice S2 no longer shows or proves, source by source, and what it keeps. Nothing else is cut.

- **Comtrade (`un_comtrade`).** Slice S2 no longer proves a Comtrade URL or byte bound confirmed from the publisher's
  metadata, nor a live-build read of Comtrade. It holds neither today: the registry row has no `url` or
  `fetch_host` and keeps `metadata_unconfirmed`. Slice S2 keeps the publisher and held-read stage of S2-T23's first
  box, as decision 0155 item 3 records it.
- **World Development Indicators (`wb_wdi`).** Slice S2 no longer proves that the live build reads the World
  Development Indicators. It cannot do so while G8 is open (decision 0165 point 2). Slice S2 keeps the URL and byte
  bound of Context item 3, recorded as met only once item 2's concurrence is CONFIRMED; if it is REFUTED, slice S2
  proves neither phrase and this part returns to the owner (item 2).
- **UNCTAD FDI (`unctad_fdi`).** Slice S2 no longer proves its URL, its byte bound or a live-build read. It holds none
  of them today: the registry row has no `url` or `fetch_host` and keeps `benchmark_metadata_unconfirmed`. Slice S2
  keeps its registry row as it stands and the entry E31 line "as recorded for S7-T25 (L-3996 item 5)".
- **IMF WEO (`imf_weo`).** Slice S2 no longer proves its URL, its byte bound or a live-build read. It retains
  catalogue evidence identifying a workbook (`docs/gate/S2-T26-10-CATALOGUE-EVIDENCE-2026-12-02.md`, its **IMF World
  Economic Outlook** row) and a recorded refused read of a workbook address (`trade_publisher_readings.yaml`,
  `sources.imf_weo.pages.weo_all_xlsx_r1204`), but no reviewed registry export URL, publisher byte bound or
  live-build proof: the registry row has no `url` or `fetch_host` and keeps `benchmark_metadata_unconfirmed`. Slice
  S2 keeps its registry row as it stands and the entry E31 line.
- **ILOSTAT (`ilostat_qat`).** The same: no URL, byte bound or live-build read is proved in slice S2, and none is held
  today. Slice S2 keeps the ticked fourth box: ILOSTAT stays unavailable and is never replaced.
- The proof of every moved part is owed at S3-T06 or S7-T25, each of which cannot pass without it. No S2 screen loses
  a figure (Context item 5).

## What does not change

Every S2-T26 box keeps its words; the box of decision 0064 item 22 stays unticked until item 2 is CONFIRMED and
item 9 is met. The boxes and lines added by decisions 0155, 0159, 0165 and 0166 stay as
recorded. G8 stays named and open with its closing
proposition (decision 0165 point 1), and the pre-use boundary of decision 0165 point 2 holds. OI-309 stays carried to
S3-T11 under decision 0146 item 4. The `NO_DATA` rule of S7-T25 keeps its reason. No registry row, reading, check,
test, plant, bound, host or tolerance changes. No URL or bound is invented, and a field the publisher does not state
never becomes a value.

## The owner's word

The owner gave his word on 2026-12-09 at 02:27 Qatar: "Accept option A" (OWNER_RULES 9; L-4376). It was relayed by
the advisor's note of 02:27, with its receipt in the advisor's owner folder of 02:27. It covers S2-T26's box of
decision 0064 item 22 only; it ticks no box and activates no source (L-4376 item 4).

## Sources

- Lead rulings L-4357; L-4358 (items 2, 3, 4 and 6); L-4367; L-4376; L-4082 item 2; L-3996 item 5.
- The owner's word of 2026-12-09 02:27 Qatar, "Accept option A", relayed by the advisor's note of 02:27 with its
  receipt in the advisor's owner folder of 02:27.
- The advisor's note of 2026-12-09 01:20 on S2-T26 box 10.
- OWNER_RULES 9.
- TASKS.md S2-T26 (the lines "Amendment (decision 0064 item 22)", "S2 gate record, entry E31" and "S2 gate record,
  catalogue evidence for box 10"), S3-T06 and S7-T25, at main `d546fd2a` and with the lines of decisions 0165 and
  0166.
- `custodian/publicdata/sources.yaml` rows `un_comtrade`, `wb_wdi`, `unctad_fdi`, `imf_weo` and `ilostat_qat`;
  `custodian/publicdata/review/trade_publisher_readings.yaml` page reading `wdi_catalog_r1204` and its `export_file`
  fact; both at main `d546fd2a`.
- [Decision 0064](0064-the-narrowing-rows-decided.md) items 21 and 22.
- [Decision 0155](0155-s2-t23-selected-comtrade-stage-moved-to-s3.md),
  [decision 0159](0159-s2-t26-box-3-three-benchmark-readings-moved-to-s7-t25.md) (the form of this record),
  [decision 0165](0165-s2-t26-g8-and-box-1-selected-exports-carried.md) (point 10 read at pull request 303's head
  `ce38cc49`, the joint form of item 9) and
  [decision 0166](0166-s2-t29-box-19-imf-weo-and-ilostat-capture-moved-to-s7-t25.md).
- Document 12 TST-168.
