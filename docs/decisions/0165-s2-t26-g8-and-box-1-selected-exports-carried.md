# Decision 0165: The World Development Indicators part of S2-T26's third box moves with gap G8 to slice S3, and the selected-export fields of S2-T26's first box move to S7-T25 and S3-T06

| | |
|---|---|
| Status | Accepted, 2026-12-09, by the owner's word of 01:12 ("i agree should i tell him directly or you will"), answering the lead's grouped question of 2026-12-08 23:38, which put wording B of point 8 and the six points to him; relayed by the observer at 01:12 and recorded by the advisor at 01:13; condition (point 10): neither S2-T26 box 1 nor S2-T29 box 19 is ticked until the lead reads TASKS.md on the merged head and confirms in writing that S7-T25 and S3-T06 each hold every carried criterion; if either lacks one, the lead reports the missing criterion to the owner and ticks neither, and decision 0166 item 7 states the same joint condition (lead rulings L-4357 and L-4365) |
| Date | 2026-12-09 |
| Owner | The owner |
| Amends | Decision 0159 item 2, the World Development Indicators part of S2-T26's third box only; [TASKS.md](../../TASKS.md): S2-T26 (one line after decision 0159's moved-part line; the words of every box kept), S3-T06 (one pre-use condition line and one new box) and S7-T25 (two new boxes); document 12 TST-165, TST-168 and TST-280, for slice S2 and the identities of points 7 and 8 only, with no line of document 12 edited |
| Purpose | Let S2-T26's first and third boxes be judged on the evidence slice S2 holds, while each proof S2 cannot give moves word for word, unticked, to the later task that consumes it, so that the receiving task cannot pass without it |
| Read first | TASKS.md **S2-T26 — Benchmark sources and trade mirror reconciliation**, **S3-T06 — `sector_facts`** and **S7-T25 — Cross-country comparison of starting a business (later card)**; docs/gate/S2-T26-1-METADATA-INDEX.md; [decision 0159](0159-s2-t26-box-3-three-benchmark-readings-moved-to-s7-t25.md); [decision 0161](0161-wdi-access-confirmation-g8-kept-in-s2.md); [decision 0155](0155-s2-t23-selected-comtrade-stage-moved-to-s3.md) |
| Does not amend | The words of any S2-T26 box; decision 0159 items 1 and 3 to 6; decision 0161 items 2 and 3 (the closing proposition and the candidate pages); proposed decision 0162 (held, L-4272) |

## Context
1. G8 is "an access-tier statement (not read; the export answered an anonymous request)" (trade_publisher_readings.yaml, `sources.wb_wdi.pending`, 2026-12-04; 0161 Context item 1). K4 holds that the catalogue says Public and free of charge, while visitor access is "the lead's ASSUMPTION" (0161 Context item 2).
2. Decision 0159 item 2: "G8 closes only by a publisher or catalogue sentence in a dated and hashed reading, confirmed by a counted reader of a maker other than Anthropic". The box stays unticked while G8 is open.
3. The no-network search of 8 December 2026, finished 14:15 Qatar, found no sentence specific to the file route that states the sign-in condition for the selected bulk file. The places searched are listed in the lane's search record of that day. The retained API sentence (page6, sha256 ae82aa94…) covers the API only.
4. The API route of proposed 0162 does not close G8. Its item 4 comparison found 103 of 198 cells different (73 empty, 22 equal). The unit of IC.BUS.NDNS.ZS is unconfirmed, and the route change is held (L-4272).

## Decision (accepted): the six points named by L-4334 item 3, and the carry of point 8
1. **G8 stays named and open.** Its definition, and the closing proposition of 0161 item 2 as narrowed by L-4334 item 1, are unchanged: a dated, hashed publisher or catalogue sentence that states the sign-in condition for the selected bulk file, confirmed by one counted reader of a maker other than Anthropic.
   - Only G8 moves out of slice S2. It goes to the census lane "background (earliest consuming slice named)", with S3 named as the earliest consuming slice. Its one hard dependency is S3-T06's WDI fact binding (point 2). After the move, G8 has no S2 dependency and blocks no S2 gate. The retained S2 evidence is counted separately, and no source is activated (0161 option B).
   - The S2-T26 third box is not ticked by this record. Its WDI part is recorded as moved, not proved. A deferral is not a proved box (L-4334 item 1).
2. **The S3-T06 pre-use acceptance boundary.** No document defines this phrase today, so this record defines it.
   - Under S3-T06's named sub-step "public-source fact bindings", no WDI figure is bound to a typed fact, and no `pub_wdi_benchmark` row is released, while G8 is open.
   - The WDI mappings stay inactive, the registry row keeps `benchmark_metadata_unconfirmed`, and benchmarks.yaml `wb_wdi` stays `confirmed: false`.
   - TASKS.md S3-T06 gains one line saying so, and the line is checked at that task's acceptance. This line is a new S3-T06 criterion, approved by the owner's word of 2026-12-09 01:12.
3. **The owner of the unresolved sign-in risk.**
   - Until the S2 gate closes, the lead keeps the risk at that gate (0161 item 4; OI-483 OWNER lead 1).
   - After that, the risk passes to the owner of the S3-T06 binding (0161 option B: "The lead and S3 binding owner would carry the risk").
   - TASKS.md does not name that owner today ("personas Methods; status queued"). The owner's word named no role, so the lead records, as an ASSUMPTION the owner may change, the role that decision 0161 option B names: the S3 binding owner, the builder of S3-T06's public-source fact bindings sub-step (lead ruling L-4357 item 2(a)). This adds no obligation.
4. **The blocked WDI publication.** `pub_wdi_benchmark` is not published (doc 03, "S2-T26 offline benchmark contract": "the ordinary build receipt follows confirmation"). Its consumers show no WDI figure while G8 is open:
   - S3-T06 public-source fact bindings;
   - S7-T12 national benchmark context;
   - S7-T25, the cross-country card, which returns `NO_DATA` with its reason;
   - S8-T12, the public-source question matrix.
   The selected slice (`QAT`; NY.GDP.MKTP.CD, NY.GDP.PCAP.CD and IC.BUS.NDNS.ZS; 198 rows) is held unread by the product.
5. **Rollback.**
   - If a reading states that sign-in is required, it is recorded as that obstacle for the owner and the visitor assumption reopens (0161 item 2). WDI stays `NO_DATA` with its reason, with no silent fallback (the 0162 item 5 form).
   - This record is withdrawn by a new record that restores decision 0159 item 2 word for word. No tracked file other than the TASKS.md lines of point 9 and this record changes, so the rollback is a records-only change. The restoring record also withdraws the counting of point 7, so the constituent counts again under TST-165.
6. **Evidence that restores the current treatment.** Either of:
   - (a) on the file route: the closing reading of point 1 on a candidate page of 0161 item 3, with its exact words, page identity, reading date and body hash, plus its counted reader CONFIRMED. The gate entry then ticks the WDI part only.
   - (b) on the API route: proposed 0162 items 2 to 4 met first (the host in box 2, a re-pinned registry row, an exact 198-cell match and confirmed units), then its item 6.
   Until (a) or (b), the treatment of point 2 holds.

7. **How the slice S2 gate counts the move.**
   - At slice S2, TST-168 counts the carries of decision 0098 and those added by decisions 0146 item 4, 0151 item 4, 0153 item 8, 0154 item 8, 0155 item 8 and 0159 item 6. TST-280 speaks of a criterion moved word for word; neither names this constituent.
   - For slice S2 only, this record amends the counting of TST-165, TST-168 and TST-280 for exactly one identity: the World Development Indicators constituent of S2-T26's third box (its gap G8).
   - Only once this record is merged and confirmed on main is that constituent excluded from TST-165's task-completion condition, as TST-280 excludes a moved criterion.
   - Every other constituent of S2-T26's third box, and every other item, check and condition of TST-165 to TST-169 and TST-280, stays as written. No line of document 12 or document 15 is edited.
   - The gate record lists the moved constituent, G8 and OI-483 with its owner role, and never records them as closed.
   - (Form of decision 0153 item 8 and decision 0159 item 6. This point answers the observer's 14:25 finding 1. Rollback of this point is part of the restoring record of point 5.)

## 8. Carry of S2-T26 box 1 (L-4349 item 2(a)), in effect under wording B

**Status of this point.** In effect by the owner's word of 2026-12-09 01:12 on wording B (OWNER_RULES 9: any cut, narrowing or deferral goes to the owner first with the value lost; a move between slices needs the owner's own words, document 14 PLN-32, as decision 0155's Status line records). Rows 1 to 28 carry to the consumer named in each row; rows 29 to 35 record decision 0155's existing carry only. S2-T26 box 1 stays unticked until both receiving boxes below are on the merged head and the lead confirms them in writing.

**The box.** TASKS.md, **S2-T26 — Benchmark sources and trade mirror reconciliation**, Acceptance criteria, first box: "publisher, dataset/page, licence words, retrieval date, version, hash, schema, count bounds and release-table contracts are recorded" (unticked at d546fd2a). The task's goal names four benchmark sources: World Bank WDI, UNCTADstat, IMF WEO and ILOSTAT Qatar.

**Which fields are rows.** A row is a box 1 clause that docs/gate/S2-T26-1-METADATA-INDEX.md records as a selected-export evidence gap of a source: marked **Unsupported** for the selected export, dataset or vintage, or, for the IMF WEO dataset/page, "Established as attempted addresses only" (its per-source headings "WDI — wb_wdi", "UNCTAD FDI — unctad_fdi", "IMF WEO — imf_weo" and "ILOSTAT Qatar — ilostat_qat", and its section **One remaining full-box evidence obligation**). These are seven clauses: dataset/page (the selected export's identity), licence words (their applicability to the selected export), retrieval date, version (the selected vintage), hash, schema (the native export) and count bounds. The other two clauses, publisher and release-table contract, are not selected-export clauses in the index: the release-table contracts are "Technical only" for all four sources (document 03, **S2-T26 offline benchmark contract**). Publisher gaps that are not selected-export fields are listed under "Publisher gaps carried by wording B" below.

**Anchor key.** R = `custodian/publicdata/review/trade_publisher_readings.yaml`, `sources.<key>`; P = `custodian/publicdata/benchmarks.yaml`, `<key>`; G = `custodian/publicdata/sources.yaml`, registry row `<key>`; IX = the metadata index, the source's heading and the clause's bullet. A pending entry of R is named by its opening words. All at d546fd2a. No value is copied here: each holding is cited as "held at" its anchor.

**Index base.** The index was prepared against base 7945b16b, an ancestor of d546fd2a. The `sources.wb_wdi.pending` entries of the lead-shell first read (2026-12-04) and the confirmation read (2026-12-05) were added after that base, so the WDI rows cite them directly. They are lead-shell observations, "not a build-public receipt" in the entries' own words. Document 03, **S2-T26 offline benchmark contract**, holds that for `wb_wdi` "the ordinary build receipt follows confirmation" and "Box 1 stays unticked (L-4061)".

**Consumers, verified in TASKS.md at d546fd2a.**
- S7-T25: heading **S7-T25 — Cross-country comparison of starting a business (later card)**; its third box returns `NO_DATA` with its reason for a benchmark that is not read, and it already holds the box moved by decision 0159 item 3 (the third box only, not box 1).
- S3-T06: heading **S3-T06 — `sector_facts`**, sub-step **public-source fact bindings**; it names S2-T26 as an input and already holds the box moved by decision 0155 item 5. Point 2 of this record sets its WDI pre-use boundary.
- S3-T11: heading **S3-T11 — Review follow-up for slice S3**; it already holds the box moved by decision 0155 item 4.

### Carry table

| # | Source | Field (box 1 clause, selected part) | What S2 holds now (anchor) | Consumer it carries to (anchor) | Carrying record (anchor) | Value lost in S2 (rule 9) |
|---|---|---|---|---|---|---|
| 1 | wb_wdi | dataset/page: selected export identity | Held, lead-shell only: the catalog's distribution record of the CSV file at R `facts.export_file`; the address at G `url` and `fetch_host`; the dataset page and body-hash pair at P `page` and `page_sha256`. No build-public receipt (P `confirmed: false`; G `skip_reason` `benchmark_metadata_unconfirmed`) | S3-T06, **public-source fact bindings** | This record, points 1, 2 and 8 (new S3-T06 box below); G8 kept by point 1 | S2's own receipt proof that the ordinary build reads this selected file |
| 2 | wb_wdi | licence words: applicability to the three selected indicators | Held: licence words at P `licence_words` and G `terms_words`; the series member's licence type for the three indicators in the R pending entry opening "2026-12-04 (UTC), same read, Qatar (QAT)"; terms and dispute terms in the R pending entry marked K5. Lead-shell observation, not receipt-bound | S3-T06, **public-source fact bindings** | This record, points 2 and 8 | S2's receipt-bound proof that the licence applies to the selected rows |
| 3 | wb_wdi | retrieval date of the selected export | Held, lead-shell only: the R pending entry opening "2026-12-04 (UTC), lead-shell first read of the export address above, not a build-public receipt"; P `bound_origin`. No ordinary build receipt date (document 03, **S2-T26 offline benchmark contract**) | S3-T06, **public-source fact bindings** | This record, points 2 and 8 | S2's own build-public retrieval date for the selected export |
| 4 | wb_wdi | version: selected vintage | Held: the release-note label at P `source_version`, its address at P `page`, with the dates in the R pending entry marked K3; gap G2 (no version stamp inside the export) in the R pending entry listing G1 to G8 | S3-T06, **public-source fact bindings** | This record, points 2 and 8 | S2's receipt binding of the release label to the selected bytes |
| 5 | wb_wdi | hash of the selected input, output and receipt | Held, lead-shell only: the export's SHA-256 in the R pending first-read entry (row 3) and P `bound_origin`, recomputed in the entry marked K2; gap G3 (no publisher checksum). No receipt hash and no release-row receipt hash (document 03 Benchmark row "receipt hash") | S3-T06, **public-source fact bindings** | This record, points 2 and 8 | S2's own receipt and release-row hash for the selected export |
| 6 | wb_wdi | schema: native export mapping | Held, lead-shell only: P `member_columns`, `members`, `units`, `statuses`; G `columns`; number format in the R pending entry marked K2. The unit of IC.BUS.NDNS.ZS is unconfirmed (this record, **Prohibitions kept**) and the policy is unconfirmed (P `confirmed: false`) | S3-T06, **public-source fact bindings** | This record, points 2 and 8 | S2's confirmed native mapping, proved by an ordinary build |
| 7 | wb_wdi | count bounds: selected rows and bytes | Held, lead-shell only: P `bytes`, `raw_rows`, `selected_rows`, `members` and `bound_origin`; G `stream_max_bytes`, `row_count_min`, `row_count_max`; gap G4 (the publisher states no row count) | S3-T06, **public-source fact bindings** | This record, points 2 and 8 | S2's receipt admission of these bounds in an ordinary build |
| 8 | unctad_fdi | dataset/page: selected FDI dataset | None: portal pages only at R `pages`; R pending entries opening "Selected FDI dataset/version" and "2026-12-04: the FDI data viewer" (no URL, byte ceiling or host recorded); G `url` empty; IX **Dataset/page** "Unsupported: selected FDI dataset" | S7-T25 | This record, point 8 (new S7-T25 box below), form of decision 0159 items 1 and 3 | S2's proof of which UNCTAD FDI file the build would read |
| 9 | unctad_fdi | licence words: selected-export applicability | Portal-level only: R `facts.licence` and `facts.attribution`; G `terms_words`. Applicability: none (IX **Licence words** "Unsupported: selected-export applicability") | S7-T25 | This record, point 8 | S2's proof that the portal licence covers the selected export |
| 10 | unctad_fdi | retrieval date of the selected export | None: page reads only (R `pages`, `read_on`) | S7-T25 | This record, point 8 | S2's own retrieval date for the selected export |
| 11 | unctad_fdi | version: selected dataset | None (IX **Version** "Unsupported, selected dataset"; R pending entry opening "Selected FDI dataset/version") | S7-T25 | This record, point 8 | S2's selected-dataset version |
| 12 | unctad_fdi | hash of the selected input, output and receipt | None: page-body hashes only (IX **Hash**); the bulk-download body of the R pending entry opening "2026-12-04: the FDI data viewer" was removed unopened, and no address is recorded | S7-T25 | This record, point 8 | S2's own selected-export and receipt hash |
| 13 | unctad_fdi | schema: native export | None: G `columns` empty; R `facts.flow_definition` is not a column mapping (IX **Schema**) | S7-T25 | This record, point 8 | S2's native mapping of the FDI export |
| 14 | unctad_fdi | count bounds | None: G `row_count_min` and `row_count_max` null (IX **Count bounds**) | S7-T25 | This record, point 8 | S2's selected row and byte bounds |
| 15 | imf_weo | dataset/page: selected workbook | None: the R pending entry opening "2026-12-04: the all-countries workbook" (HTTP 403; no URL, byte ceiling or host recorded); G `url` empty; G `title_en` reads "(unverified identity lead)" | S7-T25 | This record, point 8 | S2's proof of which WEO workbook the build would read |
| 16 | imf_weo | licence words | None: the copyright page answered 403 (same R pending entry; R page `imf_terms_r1204`); G `licence_id` `unconfirmed`, `terms_words` "terms to be read" (IX **Licence words** "Unsupported") | S7-T25 | This record, point 8 | S2's licence words for WEO; the card cannot cite terms S2 never read |
| 17 | imf_weo | retrieval date of the selected export | None: attempts only (R `pages`; IX **Retrieval date**) | S7-T25 | This record, point 8 | S2's own retrieval date for the selected workbook |
| 18 | imf_weo | version: selected vintage | Portal-level only: R `facts.release`; selected vintage none (IX **Version** "Unsupported, selected vintage") | S7-T25 | This record, point 8 | S2's binding of the release to the selected bytes |
| 19 | imf_weo | hash of the selected input, output and receipt | None: no selected-workbook, output or receipt hash; R `imf_weo` holds error-body hashes and the hashes of successfully read portal pages (IX **Hash**) | S7-T25 | This record, point 8 | S2's own selected-workbook and receipt hash |
| 20 | imf_weo | schema: native export | None (IX **Schema**; R pending entry opening "Identity remains a lead") | S7-T25 | This record, point 8 | S2's native mapping of the WEO workbook |
| 21 | imf_weo | count bounds | None: G `row_count_min` and `row_count_max` null (IX **Count bounds**) | S7-T25 | This record, point 8 | S2's selected row and byte bounds |
| 22 | ilostat_qat | dataset/page: selected Qatar series | None: the R pending entry opening "2026-12-04: ilostat.ilo.org answered 403" (selected series not established; no URL, byte ceiling or host recorded); R `facts.qatar_annual_series` is a table-of-contents row, not a selected series; G `url` empty | S7-T25 | This record, point 8; the ticked fourth box keeps ILOSTAT unavailable, never replaced | S2's proof of which ILOSTAT series the build would read |
| 23 | ilostat_qat | licence words: selected-series applicability | Database-level only: R `facts.data_licence`; G `terms_words` and `terms_read_on` (S2-T26ILO.b1, TASKS.md S2-T26 Delivery line). Applicability to a selected series: none | S7-T25 | This record, point 8 | S2's proof that the database licence covers the selected series |
| 24 | ilostat_qat | retrieval date of the selected export | None: attempts and table-of-contents reads only (R `pages`; IX **Retrieval date**) | S7-T25 | This record, point 8 | S2's own retrieval date for the selected series |
| 25 | ilostat_qat | version: selected vintage | None: R `facts.api_version` is the API version, not a data vintage (IX **Version** "Unsupported") | S7-T25 | This record, point 8 | S2's selected vintage |
| 26 | ilostat_qat | hash of the selected input, output and receipt | None: no selected-series, output or receipt hash; R `ilostat_qat` holds error-body hashes, one incomplete attempt and the hashes of successfully read metadata and rights pages (IX **Hash**) | S7-T25 | This record, point 8 | S2's own selected-series and receipt hash |
| 27 | ilostat_qat | schema: native export | None (IX **Schema**; G `columns` empty) | S7-T25 | This record, point 8 | S2's native mapping of the selected series |
| 28 | ilostat_qat | count bounds | None: R `facts.qatar_annual_records` holds table-of-contents counts, "not a selected series" in its own words; G `row_count_min` and `row_count_max` null | S7-T25 | This record, point 8 | S2's selected row and byte bounds |
| 29 | un_comtrade | dataset/page: first selected export | Held-read stage only (decision 0155 item 3: `custodian/publicdata/comtrade_first_read.yaml`); G `url` empty; G `skip_reason` `metadata_unconfirmed` | S3-T06, **public-source fact bindings** (box "Moved from S2-T23 by decision 0155 item 5") | Decision 0155 items 1 and 5, accepted; already in effect | Already recorded by decision 0155 Options and Decision; nothing new lost here |
| 30 | un_comtrade | licence words | Held: R `sources.un_comtrade`; G `terms_words` (decision 0155 item 3). Stays in S2 | none (stays in S2) | Decision 0155 item 3 | None |
| 31 | un_comtrade | retrieval date of the selected export | Held-read date only (decision 0155 item 3) | S3-T06, **public-source fact bindings** (decision 0155 item 5 box) | Decision 0155 items 1 and 5 | As row 29 |
| 32 | un_comtrade | version | Recorded as not stated on the publisher's public page (decision 0155 item 2). Stays in S2 | none (stays in S2) | Decision 0155 item 2 | None |
| 33 | un_comtrade | hash of the selected export and comparison inputs | Held-read hashes only (decision 0155 item 3) | S3-T06, **public-source fact bindings** (decision 0155 item 5 box) | Decision 0155 items 1 and 5 | As row 29 |
| 34 | un_comtrade | schema: reviewed native-to-policy mapping | Held-read schema only (decision 0155 item 3) | S3-T11 (box "Moved from S2-T23 by decision 0155 item 4") | Decision 0155 items 1 and 4 | As row 29 |
| 35 | un_comtrade | count bounds: selected count and byte bounds | The requested cap and the truncation basis "not stated" (decision 0155 item 3) | S3-T06 (decision 0155 item 5 box) and S3-T11 (decision 0155 item 4 box) | Decision 0155 items 1, 4 and 5 | As row 29 |

Rows 29 to 35 are outside S2-T26 box 1 as the index and the task's goal define it: Comtrade's box 1 is S2-T23's first box, ticked, and decision 0155 (accepted) already carries its selected stage. They are listed so that the owner sees all five sources in one place; they need no new word. They are a record of the decision 0155 carry only (L-4350 item 1).

### Wiring

1. **S7-T25 gains two boxes**, each in the form of decision 0159 item 3, byte for byte; in TASKS.md the decision link reads from the repository root (`docs/decisions/...`): "- Moved from S2-T26 by [decision 0165](0165-s2-t26-g8-and-box-1-selected-exports-carried.md) item 8: [ ] S2-T26's first box, word for word: "publisher, dataset/page, licence words, retrieval date, version, hash, schema, count bounds and release-table contracts are recorded", here for the selected exports of UNCTAD FDI, IMF WEO and ILOSTAT, each bound by an ordinary build receipt before the card shows any figure of that source; until then that source returns `NO_DATA` with its reason, and no figure of another source stands in for it."
   The second box, immediately after the first: "- Moved from S2-T26 by [decision 0165](0165-s2-t26-g8-and-box-1-selected-exports-carried.md) item 8: [ ] S2-T26's first box, word for word: "publisher, dataset/page, licence words, retrieval date, version, hash, schema, count bounds and release-table contracts are recorded", here for the publisher identity of IMF WEO and of ILOSTAT, carried by wording B: each publisher is confirmed from that publisher's own page with a dated and hashed reading before the card shows any figure of that source; until then that source returns `NO_DATA` with its reason. These are publisher clauses, not selected-export clauses."
2. **S3-T06 gains one box** in its **public-source fact bindings** sub-step, in the form of decision 0155 item 5, byte for byte, with the link read from the repository root: "- Moved from S2-T26 by [decision 0165](0165-s2-t26-g8-and-box-1-selected-exports-carried.md) item 8: [ ] S2-T26's first box, word for word: "publisher, dataset/page, licence words, retrieval date, version, hash, schema, count bounds and release-table contracts are recorded", here for the selected World Development Indicators export: its ordinary build receipt, retrieval date and hash, its confirmed native mapping and its count and byte bounds, bound into `pub_wdi_benchmark`; it is not started while G8 is open (point 2)."
3. **Point 7 then counts these identities too**: the UNCTAD FDI, IMF WEO and ILOSTAT selected-export constituents of S2-T26's first box and its IMF WEO and ILOSTAT publisher constituents (to S7-T25), and its World Development Indicators selected-export constituent (to S3-T06). The gate record lists them as moved and never as met. The Amends row names S7-T25 (two new boxes) and S3-T06 (one new box), and point 5's rollback covers them.
4. **The gate entry** then ticks box 1 only on the fields S2 holds, with their evidence, as decision 0155 item 3 does for S2-T23 (the lane's evidence map of S2-T26 box 1, item 2).

### Publisher gaps carried by wording B (gaps the owner should see)

- **IMF WEO publisher**: G `imf_weo.publisher` and `title_en` read "(unverified identity lead)"; IX **IMF WEO — imf_weo**, **Publisher** "Unsupported by the first-read block".
- **ILOSTAT publisher**: G `ilostat_qat.publisher` and `title_en` read "(unverified identity lead)"; IX **ILOSTAT Qatar — ilostat_qat**, **Publisher** "Unsupported by first read".
- These are box 1 clauses but not selected-export clauses. S2 holds neither. Wording A would not carry them, so box 1 could not tick; wording B, the word put to the owner, carries both identities to S7-T25, and the adopted record gives them their own unticked S7-T25 box, the second box of wiring item 1.
- The release-table contracts of all four sources are "Technical only" in the index; no successful ordinary release is established. This record reads the contract text in document 03 as the clause S2 holds, as decision 0155 item 3 does for Comtrade. The counted reader of 2026-12-08 23:33 (Codex) confirmed this reading (its check 5).

### The owner's word

- **Wording A (not chosen, L-4350 item 2: it would leave box 1 unable to tick):** "Carry the selected-export fields of S2-T26 box 1 to their consumers word for word: UNCTAD FDI, IMF WEO and ILOSTAT to S7-T25 as in decision 0159; World Development Indicators, with G8, to S3-T06 as in decision 0165; Comtrade stays carried to S3 as in decision 0155."
- **Wording B (the word put to the owner, L-4350 item 2):** wording A, plus "and the IMF WEO and ILOSTAT publisher identity with them to S7-T25."

The owner gave wording B on 2026-12-09 at 01:12 (OWNER_RULES 9; L-4349 item 2; L-4357). Neither wording waives decision 0040 item 3; accepting the K4 visitor assumption instead is not advised (the lane's evidence map of S2-T26 box 1, item 2).

**Value lost, for the owner (rule 9).** S2 would no longer prove, with its own ordinary build receipt, the selected-export fields of any of the four benchmarks (rows 1 to 28), nor the IMF WEO and ILOSTAT publisher identities, which move with them to S7-T25 under wording B. For WDI, S2 keeps its lead-shell observations as held evidence, counted separately and never as a receipt (point 1). For UNCTAD FDI, IMF WEO and ILOSTAT, S2 holds none of these fields now. The proof moves to S7-T25 and S3-T06, each of which cannot pass without it.

## Prohibitions kept
- No claim that WDI data can be read without sign-in.
- No unit claim for IC.BUS.NDNS.ZS.
- No adoption of the API route, and no claim of exact agreement between the routes.
- No tick of S2-T26's third box on decision 0159 as it stands.

## Value lost (rule 9, for the owner)
- Slice S2 would no longer prove the WDI access condition in its retained third-box evidence (0161 option B).
- The proof moves to a later boundary, with its own risk owner.
- The value of keeping it (option A) is that S2 proves it now. The cost of option A is the open S2 scheduling dependency, not a waiver of evidence (0161 option A).

## Gaps recorded, not resolved here
- The TASKS.md S2-T26 "Moved part" line of decision 0159 names G1 for the WDI part but not G8; decision 0159 item 2 names both. The line of point 9 item 1 names G8.
- 0161 item 5's independent check is pinned to main cbb641e2, not 313e412f.

## 9. How TASKS.md shows it

Each line below is byte for byte, with its link read from the repository root (`docs/decisions/...`).

1. S2-T26 gains one line immediately after its line "Moved part (decision 0159 item 1)":
   "- Moved part ([decision 0165](0165-s2-t26-g8-and-box-1-selected-exports-carried.md) items 1 and 8): the World Development Indicators part of the third box, with gap G8, moves to the census lane's background with slice S3 as its earliest consuming slice, and S3-T06 binds no WDI figure while G8 is open; the selected-export fields of the first box are a criterion of S7-T25 for UNCTAD FDI, IMF WEO and ILOSTAT, with the IMF WEO and ILOSTAT publisher identities, and of S3-T06 for the World Development Indicators. The words of every box are unchanged."
2. S3-T06 gains, in its **public-source fact bindings** sub-step, immediately after the box "Moved from S2-T23 by decision 0155 item 5", first the box of point 8, wiring item 2, and then this pre-use line of point 2:
   "- Pre-use boundary ([decision 0165](0165-s2-t26-g8-and-box-1-selected-exports-carried.md) item 2): [ ] while gap G8 of the World Development Indicators is open, no WDI figure is bound to a typed fact and no `pub_wdi_benchmark` row is released; the WDI mappings stay inactive, the registry row keeps `benchmark_metadata_unconfirmed` and `benchmarks.yaml` `wb_wdi` stays `confirmed: false`."
3. S7-T25 gains the two boxes of point 8, wiring item 1, in that order, immediately after the box of decision 0166 item 3, which itself sits immediately after S7-T25's box "Moved from S2-T26 by decision 0159 item 3".

## 10. The owner's condition before S2-T26 box 1 or S2-T29 box 19 is ticked

The owner's word of 2026-12-09 01:12 is conditional, and the condition names two boxes: S2-T26 box 1 and S2-T29 box 19. Neither box is ticked, on this record or on decision 0166, until both of these hold:

- the lines of point 9 and of decision 0166 items 3 and 4 are on the merged head; and
- the lead reads TASKS.md on that merged head and confirms in writing that S7-T25 and S3-T06 each hold every carried criterion: in S7-T25, the box of decision 0166 item 3 and the two boxes of point 8, wiring item 1; in S3-T06, the box of point 8, wiring item 2, and the pre-use line of point 2.

If either task lacks any of these criteria, the lead reports the missing criterion to the owner and ticks neither box. Decision 0166 item 7 states the same joint condition. S2-T26's third box keeps its own rule: its World Development Indicators part is recorded as moved, not proved (point 1), and is never ticked on this record. The gate record lists every moved identity as moved and never as met.

## Sources

- The owner's word of 2026-12-09 01:12, answering the lead's grouped question of 2026-12-08 23:38, relayed by the observer at 01:12 and recorded by the advisor at 01:13.
- The counted reader of 2026-12-08 23:33 (Codex), APPROVED, whose wording notes are applied here.
- Lead rulings L-4334, L-4349, L-4350, L-4351 and L-4357.
- docs/gate/S2-T26-1-METADATA-INDEX.md; `custodian/publicdata/review/trade_publisher_readings.yaml`; `custodian/publicdata/benchmarks.yaml`; `custodian/publicdata/sources.yaml`, all at d546fd2a.
- [Decision 0155](0155-s2-t23-selected-comtrade-stage-moved-to-s3.md), [decision 0159](0159-s2-t26-box-3-three-benchmark-readings-moved-to-s7-t25.md) and [decision 0161](0161-wdi-access-confirmation-g8-kept-in-s2.md).
