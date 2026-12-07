# Decision 0162: Read the three World Development Indicators benchmark series on the publisher's API route, where its no-authentication sentence applies, keeping the file route as fallback

| | |
|---|---|
| Status | Proposed (draft for review; not adopted, not merged) |
| Date | 2026-12-07 |
| Owner | The owner; proposal drafted by the lead under the advisor's note of 2026-12-07 06:46 Qatar, without adopted authority |
| Amends | When adopted: decision 0161 item 2, by naming a second candidate route for its closing proposition; decision 0161 item 3, by extending its candidate page identities solely with the help desk article named in Context item 2, while keeping its rule that a hash belonging to another read is not silently assigned; S2-T26 box 2's host set, by proposing one host for review. Until adopted, nothing changes. |
| Does not amend | Decision 0159 items 1 to 6; decision 0161 items 1, 4 and 5; decision 0064 items 21 and 22; decision 0040 item 3; the words of every S2-T26 box; TASKS.md; document 12 TST-168 or TST-280; any test, plant, bound or tolerance |
| Purpose | Give G8 a route on which the publisher's own sentence states the sign-in condition. The draft names what has to be proved, with existing holdings, before any change to access. |
| Read first | [Decision 0161](0161-wdi-access-confirmation-g8-kept-in-s2.md), Decision items 2 and 3; [benchmarks.yaml](../../custodian/publicdata/benchmarks.yaml), `wb_wdi`; [sources.yaml](../../custodian/publicdata/sources.yaml), row `wb_wdi`; `custodian/tests/test_wdi_reviewed_urls.py`; [TASKS.md](../../TASKS.md), S2-T26 |

## Context and evidence

1. **The selected route has no closing sentence.** Decision 0161 item 2 requires a publisher or catalogue sentence that expressly establishes that WDI data on the selected route can be read or downloaded without sign-in or registration. The selected route is the bulk export file on the data catalogue file host (`sources.yaml` row `wb_wdi`, `fetch_host`).

   On 2026-12-07 the lead read these pages and found no such sentence for that route:
   - the WDI DataBank page;
   - the catalogue dataset page;
   - the dataset terms;
   - the publisher's data help desk article list, with its download, access and API articles;
   - the catalogue FAQ and licence page;
   - the WDI topic home page and user guide.

   The licence page's sentence "Datasets classified as “Direct access” may be downloaded immediately, while those classified as “Public use” require user registration." sits under the Microdata Research License. It speaks of the Microdata Library's access methods, so it is not a sentence about WDI.
2. **The API route has a publisher sentence.** The publisher's help desk article "About the Indicators API Documentation" (`https://datahelpdesk.worldbank.org/knowledgebase/articles/889392-about-the-indicators-api-documentation`, read 2026-12-07 00:42:10 UTC, HTTP 200, body SHA-256 `ae82aa945bc6e610d0258d39ed86c8f613ba401f7b86b410a3fb576d0c4dffbd`) states: "API keys and other authentication methods are no longer necessary to access the API." An earlier independent check refuted this sentence as a closing reading for the file-host route only. This record does not reopen that refutation.
3. **The benchmark needs only a small slice of the file.** `benchmarks.yaml` `wb_wdi` selects:
   - country `QAT`;
   - indicators `NY.GDP.MKTP.CD`, `NY.GDP.PCAP.CD` and `IC.BUS.NDNS.ZS`;
   - dimension `total`;
   - units "current US$" and "Share (proportion) [SHARE]";
   - periods 1960 to 2025;
   - `selected_rows` 198 out of 26,298,888 raw rows.
4. **The API host is refused today.** `custodian/tests/test_wdi_reviewed_urls.py` refuses the API host (`host_refused`). S2-T26 box 2 is ticked on entry E31 with the file host and the release-note host only. Any new host is a change to a ticked box's host set, and only a reviewed decision may make it.
5. **The API's version marker matches the held file.** The publisher readings of 2026-12-04 hold the API source record `https://api.worldbank.org/v2/sources/2?format=json` with `"lastupdated":"2026-11-11"`, and the held export file is `WDI_CSV_2026_11_11.zip`. Matching dates are not proof that the values are identical; item 4 of the Decision requires that proof.

## Decision (proposed)

1. **Route.** The three indicators of Context item 3 are read from the publisher's Indicators API, one request per indicator for country `QAT` and source 2, with the JSON format and a page size that returns every period in one page. The exact request addresses, the page size and the host are fixed in the registry row by the build task that implements this record. No address is invented here.
2. **Box 2 host set.** The API host `api.worldbank.org` is proposed for S2-T26 box 2's allow-list. It enters only through that task's own change, with its exact-set test changed and a direct refusal kept for every other named host. Box 2 stays ticked on its existing evidence until then. The host addition needs its own confirmation by a reader of another maker; it is not credited by this record.
3. **Registry row and table.**
   - The registry row `wb_wdi` keeps its key, licence, terms words and release table `pub_wdi_benchmark`.
   - Its fetch kind, address, byte bound, columns and row bounds change to the API route's, recorded from a lead-shell first read with receipts.
   - The release table's grain, columns and the 198-row selection are unchanged.
   - Provenance names the publisher, the API source record with its `lastupdated` value as the version, the request addresses, the retrieval date and the body hashes.
4. **Reproducing the required result.** Before any change to access, a lead-shell, value-free comparison must show that the 198 selected values agree exactly. One side is the held export file (`WDI_CSV_2026_11_11.zip`, SHA-256 `dba33648d6f453a635b076a62b91db5939f5e640c8dcfeabd094219210533100`). The other is the API answers, read at the same `lastupdated` date. The comparison counts each country, indicator, period and value cell, and an empty cell must match an empty cell. Any difference, or a different `lastupdated` value, holds the route change, and that comparison is recorded. Units are confirmed from the API's own indicator records and must equal Context item 3's units.
5. **File-route fallback.** The file route and its registry facts stay recorded as the fallback. If the API answers with refusal, change or difference, the build reports it with a closed reason and does not fall back silently. G8 for the file route stays open under decision 0161.
6. **G8 on the API route.** The closing proposition of decision 0161 item 2 is read against the API route only after items 2 to 4 are done. The reading quotes Context item 2's sentence with its receipt in `trade_publisher_readings.yaml`. A counted reader of another maker returns CONFIRMED or REFUTED on that sentence, the route, and box 2's host change separately. Only then may the lead's gate entry credit the WDI part of S2-T26 box 3 on its own evidence.

## What remains to prove with existing holdings

- The value equality of Decision item 4, done offline against the held file and one API read, which is held thereafter.
- The units of Decision item 4, done from the API indicator records.
- The exact request addresses and the byte bound of each answer, done from the lead-shell first read.

## What does not change

Every S2-T26 box keeps its words and present state. G8 stays open until Decision item 6 is complete. No source activation, host permission, scope or box credit follows from this draft. The moved readings of decision 0159 stay with S7-T25.

## Independent check

A counted reader of a maker other than this draft's builder returns CONFIRMED or REFUTED for each statement of Context items 1 to 5 and Decision items 1 to 6. The reader checks them against the main commit named in the review packet and the receipts the packet lists.

## Sources

- [Decision 0161](0161-wdi-access-confirmation-g8-kept-in-s2.md), Decision items 2 to 5; [decision 0159](0159-s2-t26-box-3-three-benchmark-readings-moved-to-s7-t25.md), item 2.
- [benchmarks.yaml](../../custodian/publicdata/benchmarks.yaml), `wb_wdi`; [sources.yaml](../../custodian/publicdata/sources.yaml), row `wb_wdi`; [trade_publisher_readings.yaml](../../custodian/publicdata/review/trade_publisher_readings.yaml), `sources.wb_wdi`.
- `custodian/tests/test_wdi_reviewed_urls.py`, the reviewed-host and refusal cases.
- [TASKS.md](../../TASKS.md), S2-T26, its status line for entry E31; [PROGRESS.md](../../PROGRESS.md), entry E31.
- The publisher's help desk article named in Context item 2, with its retrieval time and body hash.
