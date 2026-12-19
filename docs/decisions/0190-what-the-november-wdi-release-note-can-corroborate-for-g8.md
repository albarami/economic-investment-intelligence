# Decision 0190 (provisional) — What the November WDI release note can corroborate for G8

| | |
|---|---|
| Status | Proposed |
| Date | 2026-12-19 |
| Owner | Lead proposal for review. No ruling has been issued by this draft. |
| Amends | On adoption, add evidence notes to S3-T06, OI-483 and document 04, S2-T26 pending benchmark mappings. |
| Does not amend | Decision 0165 points 1, 2 and 6, the candidate pages in decision 0161 item 3, rule 44, any acceptance criterion, host, pin, policy or gate. |
| Purpose | Let the counted reader identify the November release while preserving the requirement for express access wording about the selected bulk file. |
| Read first | Decision 0159 item 2, proposed decision 0161 items 2 and 3, proposed decision 0162 Context items 1 and 2, decision 0165 points 1 to 6 and decision 0167 items 2 and 4. |

## Context and evidence

1. Decision 0161 names the WDI DataBank page, catalogue readings and dataset terms. They hold the dataset title, distribution, licence, Public classification and free access wording. None states whether the selected ZIP requires sign-in. Decision 0165 keeps this question open at S3-T06. The earlier counted correction stands.
2. The World Bank catalogue distribution `wdi_catalog_r1204` identifies `https://datacatalogfiles.worldbank.org/ddh-published/0037712/DR0095335/WDI_CSV_2026_11_11.zip`. The registry ceiling and both policy bounds are exactly `282495540` bytes. The lead's first read on 2026-12-04 UTC has SHA-256 `dba33648d6f453a635b076a62b91db5939f5e640c8dcfeabd094219210533100`. G3 records no publisher checksum. An anonymous response and a capture attempt cannot establish the publisher's access rule.
3. The same registry row names `https://datatopics.worldbank.org/world-development-indicators/release-note/nov-2026.html`. K3 records two reads on 2026-12-05 Qatar time with body SHA-256 `c1fdaf1f8c94f15433a249b18ed4afc8b1fbfd03319b969a163ab40c048eb90b`. Under “WDI Update: November 2026” (`custodian/publicdata/review/trade_publisher_readings.yaml:799`) the held text reads “On November 11, 2026, the World Development Indicators (WDI) database was updated” (`custodian/publicdata/review/trade_publisher_readings.yaml:799`). The policy uses the title as its version label. The catalogue supplies the link to the file. Its version and metadata and CSV dates stay separate.
4. The proposed Help Desk article on downloads by unregistered users has no tracked URL, exact words, reading date or body hash. The article list mentioned in proposed decision 0162 supplies none of them. Its identified Help Desk article covers the Indicators API. The Microdata licence concerns a different service. Neither can supply the ZIP sentence.

## Options

- **A (proposed).** Admit the held November note solely to corroborate release identity. Record the missing download wording and reserve any new page for a separate decision.
- **B.** Keep only the existing page list for every purpose. This leaves the version evidence in the policy without an explicit instruction to the counted reader. G8 remains open under either option.

## Decision proposed under option A

1. **One corroborating page.** The reader may use only the additional page in Context item 3, at that URL and body hash, for the release label and update date of the distribution in item 2. The note says nothing in the held text about signing in. No Help Desk page gains admission. The file-route closing candidates remain those of decision 0161 item 3 under decision 0165 point 6(a).
2. **Missing reading.** Only the lead's own shell could supply the missing words. First identify and verify the precise World Bank download article URL. A separate rule 44 decision and reviewed implementation would have to fix that one URL, a page-specific byte ceiling and a time limit before any request. The smallest form is one bounded, evidence-only GET of that page with redirects disabled, no credentials, no retry and no cache read or write. No search, linked page, ZIP, API, acquisition or resume is part of it. No such command is authorised here.
3. **Receipt and review.** Keep only an evidence receipt giving publisher, exact requested page, actual UTC reading time, response status, byte count, completeness, body SHA-256 and the exact relevant passage with its scope, or an explicit absence or refusal. Bind the assessment to the unchanged URL, size and lead hash in item 2 of Context. Never transfer a hash from another read. A general DataBank download statement alone leaves the file condition unresolved. A separate adopted amendment to the candidate list in decision 0165 point 6(a) would be needed before a new page could count for closure.
4. **What would change the outcome.** For the file route require an eligible, dated and hashed publisher or catalogue sentence expressly covering sign-in for this bulk file and a counted reader of a maker other than Anthropic returning CONFIRMED on its applicability. A REFUTED or ambiguous link leaves the hold in place. If sign-in is required, record the obstacle for the owner and reopen the visitor assumption. Keep `NO_DATA` with its reason and no silent fallback. Review of this proposal cannot confirm missing publisher words.

## Proposed lead ruling • for review only

For G8, admit the World Bank November release note identified in Context item 3 only as corroboration of the release label and update date for the exact ZIP in Context item 2. Keep decision 0161 item 3 as the closing page list under decision 0165 point 6(a). The unregistered-download article and its applicability remain unverified. Authorise no fetch. Keep every pin, host, hold and box unchanged. Record the gap against OI-483 and S3-T06.

## Consequences and limits

The reader can check release identity now. Access remains the outstanding question. The registry keeps `benchmark_metadata_unconfirmed`, `wb_wdi` stays `confirmed: false` and the mappings stay inactive. No typed WDI fact, `pub_wdi_benchmark` row or live build follows. Later confirmation, the ordinary receipt and the lead's measurement remain owed. S2-T26 box 3 remains moved and unproved. The API proposal stays on hold. Withdrawal would remove only the corroborating use by a subsequent record.

## Sources

- `custodian/publicdata/review/trade_publisher_readings.yaml`, `sources.wb_wdi`, especially `facts.export_file`, the first read, G2, G3, G8 and K1 to K5. `custodian/publicdata/sources.yaml` and `custodian/publicdata/benchmarks.yaml`, `wb_wdi`.
- Decision 0040 item 3, decision 0064 item 22, the records under Read first, S2-T26 entries E31, E39 and E40, S3-T06 pre-use boundary, OI-483, document 04 S2-T26 pending benchmark mappings and rule 44.

---

## Review references outside the proposed record

The provisional number follows 0188 at `d1bc10e09d6a20d1fd0b1c22dbfd098537dfd6be` (`.overnight/OUT/step0-head.log:1`, `.overnight/OUT/decision-index.log:1`, `docs/decisions/0188-lead-shell-history-scan-of-the-geocoded-register-file.md:1`). Recheck the number before filing.

- **Scope and correction** · `docs/decisions/0040-public-trade-sources-and-held-tables-in-use.md:21`, `docs/decisions/0064-the-narrowing-rows-decided.md:116-120`, `docs/decisions/0159-s2-t26-box-3-three-benchmark-readings-moved-to-s7-t25.md:61-68`, `PROGRESS.md:60605-60606`, `docs/decisions/0161-wdi-access-confirmation-g8-kept-in-s2.md:30-31`, `docs/decisions/0165-s2-t26-g8-and-box-1-selected-exports-carried.md:11-26`, `docs/decisions/0165-s2-t26-g8-and-box-1-selected-exports-carried.md:37-43`.
- **Distribution and update** · `custodian/publicdata/review/trade_publisher_readings.yaml:714-724`, `custodian/publicdata/review/trade_publisher_readings.yaml:779-780`, `custodian/publicdata/review/trade_publisher_readings.yaml:793-802`, `custodian/publicdata/sources.yaml:28874-28885`, `custodian/publicdata/sources.yaml:28907`, `custodian/publicdata/benchmarks.yaml:4-8`, `custodian/publicdata/benchmarks.yaml:19-22`, `custodian/publicdata/benchmarks.yaml:410-417`, `PROGRESS.md:61973-61976`.
- **Missing page and command** · `docs/decisions/0162-wdi-benchmark-indicators-on-the-api-route-for-g8.md:15-26`, `.overnight/OUT/wording.log:17-34`, `AGENTS.md:89`, `scripts/commands/build_public.py:111-117`, `.overnight/IN/rulings/L-6949.md:5-8`, `.overnight/IN/rulings/L-6949.md:12-15`, `.overnight/BRIEF.md:23-26`.
- **Proposed `records.diff`** · Add an evidence note after the WDI live-build criterion (`TASKS.md:1204-1206`), append to OI-483 (`OPEN_ITEMS.md:8518-8524`), and add a WDI note after the export-address reading (`docs/04_PUBLIC_DATA_PACK.md:2775-2778`). The S2 dispositions stand (`TASKS.md:632-635`, `TASKS.md:641`, `TASKS.md:644-645`, `docs/decisions/0167-s2-t26-box-10-item-22-parts-moved-to-s3-t06-and-s7-t25.md:90-96`, `docs/decisions/0167-s2-t26-box-10-item-22-parts-moved-to-s3-t06-and-s7-t25.md:101-103`).
