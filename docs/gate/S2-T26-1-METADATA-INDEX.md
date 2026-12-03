# S2-T26 box 1 · Retained benchmark metadata index

Records narrowing only, prepared against `7945b16bd71751cc909b9be4494148d9eab1e4d3`.
Builder persona: principal public-data provenance engineer. Review lens: strict evidence and criterion reviewer; independent review by another maker remains pending. This note is not approval or box closure.

## Scope and reading key

Requirement anchors: TASKS.md, **S2-T26 — Benchmark sources and trade mirror reconciliation**, first acceptance clause; document 14, **10. slice S2 — Public pack, frame, spine, places and investment sources**, S2-T26; document 04, **2.3 Trade and benchmark source plan — decision 0040**, **Publisher metadata readings (S2-P18)** and **S2-T26 pending benchmark mappings**; document 03, **S2-T26 offline benchmark contract**; document 07, **Public trade and benchmark method inputs — decision 0040**. Source-chain requirements also remain AGENTS.md rules 5, 7 and 19.

Evidence locators below use repository file and line at the stated base; requirements use stable anchors. `R` means `custodian/publicdata/review/trade_publisher_readings.yaml`; `P` means `custodian/src/eii_custodian/publicdata/benchmarks/config.py`; `C` means the adjacent `contracts.py`.

Classification: **Established** means recorded in the named retained record, not independently re-fetched or raw-body rehashed here. **Technical only** means an implementation contract or invented-response coverage, not publisher evidence. **Unsupported** means this inventory has no retained selected-source proof. A recorded response-body hash authenticates a reported observation; it is not publisher-stated metadata or a selected export hash.

The earlier [Retained catalogue evidence](S2-T26-10-CATALOGUE-EVIDENCE-2026-12-02.md), opening source inventory and **Collection controls**, already records the catalogue/export distinction and collection limits. This index cites those findings without restating catalogue entries. Its merged commit is `7a4dd13ae0797f7e2a4a301e3663d3e29425ed4c`; the prior train is `b8d801dfaf57ac232f0f40890f0e2c2b27a6b66b`. Both are ancestors of this base; their subjects match the supplied closing card. The trade-comparison work of that train is outside this index.

## WDI — wb_wdi

- **Publisher — Established, metadata:** World Bank, R:442; dataset identification R:485–490.
- **Dataset/page — Established, metadata:** named WDI page and catalogue URL, R:444–454. **Unsupported, selected export:** those page identities do not bind an export; R:513–517.
- **Licence words — Established, metadata:** catalogue wording at R:461–463; dataset terms and third-party caveat at R:471–476, with fact-to-page bindings R:501–512. **Unsupported:** applicability to the eventual selected indicators; no blanket reuse conclusion is drawn.
- **Retrieval date — Established, recorded page read:** `read_on` at R:446,455,466; the denied Qatar page has its own date at R:479. **Unsupported:** selected-export retrieval date.
- **Version — Established, catalogue only:** R:491–500 explicitly separates catalogue metadata version from selected-file vintage. **Unsupported:** export vintage, R:516–517.
- **Hash — Established, recorded page bodies:** R:449,458,469; the error-body hash at R:482 is not a data hash. **Unsupported:** selected input/output/receipt hash.
- **Schema — Unsupported, native export:** Qatar key, indicators/history, status boundaries and units remain unverified at R:514–515. **Technical only:** shared mapping contract below.
- **Count bounds — Unsupported, selected export:** R:516–517; catalogue findings remain in the earlier exhibit's WDI entry. No observed catalogue count is promoted to a selected row or byte bound.
- **Typed release contract — Technical only:** `pub_wdi_benchmark`, C:9; shared Benchmark contract below. No successful ordinary release is established by this inventory.

## UNCTAD FDI — unctad_fdi

- **Publisher — Established, metadata:** UNCTAD, R:520.
- **Dataset/page — Established, portal metadata:** URLs at R:523,533,545,557. **Unsupported:** selected FDI dataset and Qatar coverage, R:590–594; portal identity is not selected-export identity.
- **Licence words — Established, portal metadata:** exact terms and attribution sentences R:540–543, fact bindings R:565–577. **Unsupported:** selected-export applicability; the portal-access statement at R:578–582 does not establish coverage.
- **Retrieval date — Established, recorded page reads:** R:524,534,546,558. **Unsupported:** selected-export retrieval date.
- **Version — Unsupported, selected dataset:** R:591–592; no catalogue or export version is inferred from a page date.
- **Hash — Established, recorded page bodies:** R:527,537,549,561. The last record is `no_relevant_fact` (R:562), not selected FDI proof. **Unsupported:** selected input/output/receipt hash.
- **Schema — Unsupported, native export:** R:591–594 leaves dimensions, periods/status and units unverified; the flow definition at R:583–589 is not a column mapping. **Technical only:** shared mapping contract below.
- **Count bounds — Unsupported, selected export:** R:591–592; see the earlier exhibit's UNCTAD entry for catalogue evidence limits.
- **Typed release contract — Technical only:** `pub_unctad_fdi_benchmark`, C:10; shared contract below. No successful ordinary release is established here.

## IMF WEO — imf_weo

- **Publisher — Unsupported by the first-read block:** R:597 labels its identity an unverified lead. For later catalogue identity evidence, cite the earlier exhibit's IMF entry; this note does not reconcile workbook origin or hosts.
- **Dataset/page — Established as attempted addresses only:** R:600,608 and their error readings R:605,613. Later catalogue clues belong to the earlier exhibit. Selected workbook origin/host reconciliation belongs to the separate box 2 job.
- **Licence words — Unsupported:** empty facts R:615 and pending terms R:618–619; no error response supplies licence evidence.
- **Retrieval date — Established, recorded attempts:** R:601,609. **Unsupported:** selected-export successful retrieval date.
- **Version — Unsupported, selected vintage:** R:618–619. A vintage-shaped URL is not version proof.
- **Hash — Established, recorded error bodies only:** R:604,612. **Unsupported:** selected workbook/output/receipt hash.
- **Schema — Unsupported, native export:** R:618–619. **Technical only:** shared mapping contract below.
- **Count bounds — Unsupported, selected export:** R:619; later catalogue limits are in the earlier exhibit's IMF entry.
- **Typed release contract — Technical only:** `pub_weo_benchmark`, C:11; shared contract below. No successful ordinary release is established here.

The supplied open-jobs exhibit records the box 2 reconciliation as returned with its independent read pending. That pending work is not adopted as approved evidence, duplicated, or used to activate this source.

## ILOSTAT Qatar — ilostat_qat

- **Publisher — Unsupported by first read:** R:622 explicitly labels an unverified identity lead; later catalogue clues are scoped by the earlier exhibit's ILOSTAT entry.
- **Dataset/page — Established as attempts only:** R:625,633,641; R:650–653 leaves identity and Qatar availability unverified. **Unsupported:** selected labour-series export.
- **Licence words — Unsupported:** empty facts R:648 and pending terms R:652–653.
- **Retrieval date — Established, recorded attempts:** R:626,634,642. **Unsupported:** successful selected-export retrieval date.
- **Version — Unsupported:** vintage remains unverified, R:652–653.
- **Hash — Established, recorded error bodies:** R:629,637. R:643–647 explicitly records an incomplete attempt with empty digest, not a held complete page. **Unsupported:** selected input/output/receipt hash.
- **Schema — Unsupported, native export:** indicators and schema unverified, R:652–653. **Technical only:** shared mapping contract below.
- **Count bounds — Unsupported, selected export:** R:652–653; catalogue counts remain scoped by the earlier exhibit's ILOSTAT entry, not selected-export bounds.
- **Typed release contract — Technical only:** `pub_ilostat_benchmark`, C:12; shared contract below. Unavailable without substitution, R:653; no successful ordinary release is established here.

## Shared technical evidence, not source confirmation

All four policies have `confirmed: false` in `custodian/publicdata/benchmarks.yaml:1–13`. P:106–108 refuses pending URLs and returns before confirmed-policy checks. P:109–143 requires confirmed metadata, page hash, access class, admitted format and bounds; P:172–225 defines optional native-column/status/last-period mappings. Those requirements do not supply missing publisher values.

Document 03, **S2-T26 offline benchmark contract**, records inactive technical release tables and source-chain slots (document file:2666–2684). C:18–38 defines the typed row, including source/version, source geography, dimensional fields, status-specific nullable exact-text values, receipt hash and source row key; C:41–69 validates row shape/hash/status. C:72–87 confines use to source-geography context and historical reads. This establishes the contract for each table above, not a verified native schema, held selected export, or successful ordinary release. Document 04, **S2-T26 pending benchmark mappings** (file:2376–2382), distinguishes the recorded-terms fingerprint from a terms-page digest.

Read-only test evidence in `custodian/tests/test_benchmark_access.py`:

- `test_access_owner_record` (:19–38): invented access classes refuse transport and produce source/evidence-bound obstacle fields with unknown price. It proves no real source's tier or price.
- `test_redirect_secrecy` (:53–96): invented metadata/stream destinations refuse unsafe or unreviewed destinations without exposing the planted secret or creating a manifest. It proves no successful real redirect chain or publisher metadata.
- `test_inner_fetch_preconditions` (:193–220): pending, absent-entry, skipped-entry and registration cases refuse before acquisition with the specified reason and no manifest. It proves no real acquisition or export completeness.

These tests were inspected, not rerun; no fresh passing-suite claim is made.

## One remaining full-box evidence obligation

Obtain and independently review a source-specific selected-export evidence bundle for each benchmark, binding the nine clauses above to the selected vintage and release contract. Required input kinds: publisher page/terms/version/coverage readings and retained bodies with retrieval timestamps and hashes; selected-file identity and redirect/access evidence; native schema/dimension/unit/status mappings; publisher-supported row/count and byte-bound evidence; selected raw bytes and complete acquisition/selection receipts linking the typed release rows to their sources. External pages, held bodies, cache exports and live-build receipts are **LEAD-ONLY**; none is read or acquired here. This stops the external-input part of the job, not the records narrowing. Implementation or activation requires a separately scoped task after those inputs are supplied.

Source-specific unsupported subfields remain: WDI selected vintage, Qatar/indicator histories, selected terms applicability, native mapping and bounds (R:471–476,513–517); UNCTAD selected FDI identity/version, Qatar/years/units/status mapping and bounds (R:590–594); WEO terms/tier, selected vintage/coverage/status/schema/bounds (R:616–619), with origin/host review left to box 2; ILOSTAT confirmed identity/availability, selected indicators/vintage/terms/tier/schema/bounds (R:649–653). Selected-export hashes/dates and successful ordinary release chains are not established for any of them by these retained readings. Catalogue entries remain those of the earlier exhibit. No box tick, source refusal, inactive setting, registry, test, policy or guard changes in this job.
