# S2 box census at the slice gate — 2026-11-30

Date: 2026-11-30. Base: `b6c283d572e1` (main). Audited commit of the gate record: `fdf33afe`.
Written by the lead (Anthropic, Claude Opus 5.5) from two read-only census passes by other makers:
a first pass by OpenAI GPT-6.1 through Codex, and an independent second pass by Google Gemini 3.1 Pro
through Factory Droid, which agreed on 129 of the 150 rows. The lane of every row was then settled
against the accepted decision records named in its entry. This document ticks nothing by itself and
grants no slice-gate approval; a lane never closes a box.

## Scope and rule

The 150 boxes are every unticked acceptance box under the S2 task headings of TASKS.md at the base,
in 37 tasks. Each is sorted by the S2 lane rule recorded in decision 0084 and decision 0098: a box an
S3 task needs, or that a kept box needs, stays on the path; a box only a later slice needs runs in the
background, ordered by the earliest slice that needs it; a box no slice needs moves to the
enhancements after the final go-live. Nothing is dropped. Every background and after-go-live
placement below already stands in an accepted record (decision 0079, 0084, 0098 or 0131), so this
census defers no new scope. The criterion of each entry is the full wording of TASKS.md, continuation
lines included; its links are rewritten relative to this folder. One exception: the criterion of S2-T50#3
holds expected public figure values, so its entry points to TASKS.md instead of copying them.

## Counts

| Lane | Boxes |
|---|---|
| path (needed by S3 or by a box S3 needs) | 89 |
| background (earliest consuming slice named) | 27 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 3 |
| proven by receipt, ticked in this change | 7 |
| total | 150 |

### Superseding open-box placement, 2026-12-10, decision 0169

The original 2026-11-30 rows below remain as historical evidence. On main
`5ea2c32a`, 14 boxes remained on the S2 path. Decision 0169 moves only
S2-T16#13 and #14, still unticked, to after the final go-live, with S3-T14
C37 as their first consumer. The current placement is 12 path, 30 background,
26 after-go-live, 82 proven, total 150. Nothing is newly proved or ticked.
The 12 path boxes are T06#4, T06#5, T06#9; T10#1, T10#2, T10#3, T10#4;
T19#1; T21#1; T25#10; T29#19; T35#1. Ten of them wait on a
public-build pass; T29#19 waits on its route records.
T35#1 awaits gate credit for its remaining S2 cases; its C12 part was already
carried to S6-T13 by the owner's 2026-11-21 decision, and H2 moved by
decision 0153. A different maker must confirm this
recount before decision 0169 merges.

For T16#13 and T16#14, the new lane is after the final go-live, with the
enhancements; first consumer S3-T14 C37. Their original criteria below remain
unticked and unchanged.

## Boxes by task

### S2-T03

- **S2-T03#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 Depends: S2-T07, outputs from eii_core.calc and worked examples still pass; decision 0098 item 6 retains S2 findings
  Criterion: section 9 regressions pass
### S2-T11

- **S2-T11#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T02 loads decision 0017 Public tables; decision 0098 item 1 retains all added portal datasets
  Criterion: each of the 77 slugs has its registry row with publisher, licence, rows, coverage and latest period as document 04 records them, and the fetcher records them again at every fetch
- **S2-T11#3** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T02 loads decision 0017 Public tables; decision 0098 item 1 retains all added portal datasets
  Criterion: museum venue names are normalised through a committed, reviewed crosswalk, and no value is edited by hand
- **S2-T11#7** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T02 loads decision 0017 Public tables; decision 0098 item 1 retains all added portal datasets
  Criterion: every figure carries its source, its reference year or month and its retrieval date. (re-opened: train S2-11 records audit; NEEDED: S2-T11#5: Refuse a movement_split table outside the closed DAT-169 set and a _KIND_BY_TABLE worker, residence or company name declared under another kind in split_policy.py::_movement, with salary_record and worker_split plants refused and presence_split_hourly admitted in test_additions_split_policy.py, shown red on today’s code.)
### S2-T04

- **S2-T04#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T03 Depends: S2-T04; resolve Public activities and retain unmapped codes
  Criterion: largest 200 codes, all food-service codes and all playbook codes are reviewed
- **S2-T04#2** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T03 Depends: S2-T04; resolve Public activities and retain unmapped codes
  Criterion: every admitted mapping has sign-off under decision 0075
- **S2-T04#5** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T03 Depends: S2-T04; resolve Public activities and retain unmapped codes
  Criterion: part B restores to the register snapshot the financial-centre companies and the rows without a registration number, and fills the activity code, establishment nationality, statuses and licence dates wherever the register publishes them, with the activity-code check proved by a planted mismatch (OI-186, OI-187, OI-190, OI-192, OI-193); a field the register leaves empty stays empty and no value is invented for a real company (rule 8).
### S2-T06

- **S2-T06#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T03 Depends: S2-T06; S3-T05 verified Public places; S3-T12 real business points
  Criterion: every `pub_place` row carries `source_provider`, `licence` and `confidence`
- **S2-T06#2** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T03 Depends: S2-T06; S3-T05 verified Public places; S3-T12 real business points
  Criterion: `pub_place_verification` is keyed to `pub_place` and stores check date, reviewer role, verification link and status
- **S2-T06#3** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T03 Depends: S2-T06; S3-T05 verified Public places; S3-T12 real business points
  Criterion: verification statuses are stored
- **S2-T06#4** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T03 Depends: S2-T06; S3-T05 verified Public places; S3-T12 real business points
  Criterion: the recorded candidate data check determines the flagship
- **S2-T06#5** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T03 Depends: S2-T06; S3-T05 verified Public places; S3-T12 real business points
  Criterion: all flagship checks pass
- **S2-T06#6** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T03 Depends: S2-T06; S3-T05 verified Public places; S3-T12 real business points
  Criterion: incomplete-listing caveat remains attached
- **S2-T06#7** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T03 Depends: S2-T06; S3-T05 verified Public places; S3-T12 real business points
  Criterion: the map's real business points come only from the public places data and public listings that document 04 registers, each with its source and licence, among them the places of `places_fsq`, with the date of the release used, and `pub_place` points pass the display threshold
- **S2-T06#8** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T03 Depends: S2-T06; S3-T05 verified Public places; S3-T12 real business points
  Criterion: every showcase area and candidate flagship is resolvable (moved from task S2-T02, word for word, by the lead's ruling of 2026-11-14, recorded in `PROGRESS.md` by the ledger of merge train A).
- **S2-T06#9** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T03 Depends: S2-T06; S3-T05 verified Public places; S3-T12 real business points
  Criterion: the live run of part B is finished, so that the real places of the flagship story are fetched with their receipts and built under this task's criteria above; this line ticks none of them.
### S2-T07

- **S2-T07#2** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 Depends: S2-T07, outputs from eii_core.calc and worked examples still pass; decision 0098 item 6 retains S2 findings
  Criterion: each implemented worked example has arithmetic and data tests
### S2-T13

- **S2-T13#1** — proven by receipt, ticked in this change. Placed by: E9 of the S2 gate record in PROGRESS.md: every clause checked against the full audit on `fdf33afe` and confirmed by the independent reader of this change (first settled on the path: 0098 complete box inventory explicitly retains this whole criterion on the path.)
  Criterion: the tender portal's visitor-readable public pages are registered, fetched by `./eii build-public` and shown in full, or the registry records their absence for an access or technical reason; its terms are read and recorded, never as a condition of fetching or showing; no tender is shown only while no visitor-readable public source is recorded, with `NO_DATA` and its caveat (PUB-93)
- **S2-T13#5** — proven by receipt, ticked in this change. Placed by: E3 of the S2 gate record in PROGRESS.md: the full audit's final record holds S2-T12's and S2-T13's confirmations in state `recorded`, with the C-09 line completed in the same record.
  Criterion: both confirmations are recorded in the slice S2 gate evidence.
- **S2-T13#6** — background (earliest consuming slice named). Placed by: 0098 box carry ledger, items 3, 4, 8, 9: background S7 / S7-T09
  Criterion: the public source of tenders confirmed here is fetched and registered by S2-T19, by buying entity and category, with the portal's terms read and recorded, never as a condition of fetching or showing.
- **S2-T13#7** — background (earliest consuming slice named). Placed by: 0098 box carry ledger, items 3, 4, 8, 9: background S7 / S7-T09
  Criterion: tender evidence combines the dated awards workbook with the portal lists; the awarded list alone is read newest first to the first page wholly on or before the latest parsed workbook award date, then exactly two continuity pages or the list end if sooner; the other five lists remain full reads, and an absent or refused intake means a full awarded-list read with its reason recorded.
- **S2-T13#8** — path (needed by S3 or by a box S3 needs). Placed by: 0084 items 2 and 7 explicitly retain these ordinary-build safeguards for S2.
  Criterion: the ordinary build-public run logs `own_run` for `tenders_pub` and makes no list, page or terms request for it, while other same-host sources keep their behaviour
- **S2-T13#9** — proven by receipt, ticked in this change. Placed by: E9 of the S2 gate record in PROGRESS.md: every clause checked against the full audit on `fdf33afe` and confirmed by the independent reader of this change (first settled on the path: 0084 items 2 and 7 explicitly retain these ordinary-build safeguards for S2.)
  Criterion: with no tender pin, assembly records one `NO_DATA` row, reason `own_run_pending`, caveat `tender_fetch_own_run`, and builds no `pub_tender`, no tender layer and no source-table edge; every other missing pin still refuses with `snapshot_selection_invalid`
- **S2-T13#10** — path (needed by S3 or by a box S3 needs). Placed by: 0084 items 2 and 7 explicitly retain these ordinary-build safeguards for S2.
  Criterion: any tender pin in the main cache refuses with `own_run_pickup_unbuilt` and never becomes pending
- **S2-T13#11** — proven by receipt, ticked in this change. Placed by: E9 of the S2 gate record in PROGRESS.md: every clause checked against the full audit on `fdf33afe` and confirmed by the independent reader of this change (first settled on the path: 0098 complete box inventory explicitly retains this whole criterion on the path.)
  Criterion: the gate report's S2-T13 row records that absence by the technical-reason branch of checklist row C-09 (decision 0085 item 9). The own run, its pinned pick-up and the review binding stay open in OI-370, before S7-T09.
### S2-T14

- **S2-T14#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T02 loads pub_night_lights/pub_pop_agesex_grid; S3-T12 and S3-T14 require those layers/cards
  Criterion: `./eii build-public` fetches `ntl_blackmarble` (NASA Black Marble VNP46A3, monthly) with `EARTHDATA_API_KEY` read from the environment only, aggregates it to the frame by whole cells and builds `pub_night_lights` (frame cell, month, radiance; whole pixels, none split), where a frame-cell value is the mean of the kept pixel values whose centre lies in the cell, fill values and pixels flagged poor are left out, no pixel is split, and `NO_DATA` is returned rather than zero where no value exists, with the MTH-109 fixture regression, and with NASA acknowledged as the source and the product DOI cited
- **S2-T14#2** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T02 loads pub_night_lights/pub_pop_agesex_grid; S3-T12 and S3-T14 require those layers/cards
  Criterion: `worldpop_qat_agesex` (100 m grids, CC BY 4.0) loads into `pub_pop_agesex_grid` (grid cell, age band, sex, people, year) with its source, year, licence and DOI, and enters only Public tables through its registry entry
- **S2-T14#3** — background (earliest consuming slice named). Placed by: 0098 box carry ledger, items 3, 4, 8, 9: background S4 / S4-T09
  Criterion: `weather_openmeteo` is fetched into the public cache as a hashed file with the attribution the publisher asks for, and is a generator input and no release table
- **S2-T14#4** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T02 loads pub_night_lights/pub_pop_agesex_grid; S3-T12 and S3-T14 require those layers/cards
  Criterion: each registry row records publisher, licence or terms as read, retrieval date and hash, and the host of each fetcher is fixed by this task and added to PUB-03 by a reviewed registry change
- **S2-T14#9** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T02 loads pub_night_lights/pub_pop_agesex_grid; S3-T12 and S3-T14 require those layers/cards
  Criterion: the lead runs the keyed fetch of `ntl_blackmarble` from the lead's own shell now that the key exists, and registers each month after November 2026 as it is published, each with its receipt and hash; no test, gate or command needs the key (rule 27; OI-103).
- **S2-T14#10** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T02 loads pub_night_lights/pub_pop_agesex_grid; S3-T12 and S3-T14 require those layers/cards
  Criterion: the 40 waiting registry rows are confirmed and `pub_pop_agesex_grid` is loaded, each criterion above proved on the live files.
### S2-T15

- **S2-T15#2** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T12 requires pub_place_fsq with the release date; S3-T02 loads it with parity
  Criterion: `./eii build-public` fetches it from the public copy `https://data.source.coop/fused/fsq-os-places/` (geospatially partitioned GeoParquet, read without an account), the host `data.source.coop` is added to the allow-list of PUB-03 by a reviewed registry change, and no host outside the allow-list is contacted
- **S2-T15#3** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T12 requires pub_place_fsq with the release date; S3-T02 loads it with parity
  Criterion: only the files that cover Qatar are fetched (`ASSUMPTION`: found through the dataset's own metadata file, confirmed by this task), and no variable is added for this source
- **S2-T15#7** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T12 requires pub_place_fsq with the release date; S3-T02 loads it with parity
  Criterion: a reviewed, committed category mapping places its categories on the place categories, with no value edited by hand
### S2-T16

- **S2-T16#13** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T14 Depends: S2-T16; named-venue relative-busyness card
  Criterion: the lead's keyed run stays within the owner's monthly credit cap; the cap's number, the plan's name and price and every account detail stay out of the repository.
- **S2-T16#14** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T14 Depends: S2-T16; named-venue relative-busyness card
  Criterion: the lead's capped keyed run is made from the lead's own shell inside the free credits the owner has already decided, and is then refreshed by a scheduled keyed run from the lead's own shell; the source stays out of the nightly live fetch, its values stay in the uncommitted cache, and each value is shown as relative busyness, never as a count of people (rules 4 and 24).
### S2-T17

- **S2-T17#7** — background (earliest consuming slice named). Placed by: 0098 box carry ledger, items 3, 4, 8, 9: background S6 / S6-T14
  Criterion: the list also holds the quarterly median price per square foot of card C41 by district and use, each quarter with its deal count, from `prop_sales` and `prop_resi_units` through `pub_property_quarter`: a series of its own unit and period, never joined to the annual medians per square metre of the property-price series of card C14; its entry stays open, with that reason, until S2-T19 fetches its sources and sets its period, frequency and number of past values (PUB-103, PUB-107, DAT-167).
### S2-T19

- **S2-T19#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T12 Depends: S2-T19; published GIS layers; decision 0098 item 6 retains Arabic mapping/C14 pins
  Criterion: every source of the task has its registry row with publisher, dataset or service, licence or documented basis of use and retrieval date and hash; every source records the publisher's terms in its own words with the date read and the basis of use; `licence_basis: owner_decision` on the owner's decision for a personal, local project applies wherever no open licence covers the use, except a provider's interface used under that provider's own terms with `provider_terms` (PUB-95 and PUB-97) ([decision 0026](../../docs/decisions/0026-public-sources-used-in-full-locally.md)); a planted registry row with no basis of use (`licence_basis`) is recorded with basis `pending`, stays in use and is refused for commit ([decision 0059](../../docs/decisions/0059-publisher-terms-are-a-record-not-a-gate.md)); a planted source whose terms are not yet recorded stays in use and is listed as 'terms to be read', with the date checked; planted fixtures with absent or prohibitive terms remain in use with those terms recorded truthfully in the registry; every visitor-readable source is used and shown in full whatever its reuse terms
- **S2-T19#3** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T12 Depends: S2-T19; published GIS layers; decision 0098 item 6 retains Arabic mapping/C14 pins
  Criterion: each layer of the GIS centre is read with no sign-in, and a planted layer that answers with a sign-in or token demand is recorded as unavailable and loads nothing
- **S2-T19#6** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T12 Depends: S2-T19; published GIS layers; decision 0098 item 6 retains Arabic mapping/C14 pins
  Criterion: the property type and use of both sales bulletins are read from the Arabic label and the usage field through a reviewed, committed mapping table, the English label is never used, and a planted unmapped label fails the build
- **S2-T19#8** — background (earliest consuming slice named). Placed by: 0098 box carry ledger, items 3, 4, 8, 9: background S6 / S6-T14 (metadata handoff before S6-T10)
  Criterion: the entry of the quarterly price series of card C41 in the forecast-series record of S2-T17 gets its period, frequency and number of past values here (PUB-103)
- **S2-T19#14** — path (needed by S3 or by a box S3 needs). Placed by: 0098 complete box inventory explicitly retains this whole criterion on the path.
  Criterion: each of the ten open-data families has its Public table, with its contract, receipt and hash.
- **S2-T19#15** — background (earliest consuming slice named). Placed by: 0098 box carry ledger, items 3, 4, 8, 9: background S7 / S7-T09
  Criterion: `tenders_pub` derives its awarded-list cut-off from the verified workbook intake at build time, records the workbook hash, cut-off, pages read, stop page, actual continuity-page count and last page read, refuses newer-after-older ordering across the margin and any margin card newer than the cut-off, and leaves the other five lists unchanged; an unavailable intake records its closed reason and reads the awarded list in full.
### S2-T20

- **S2-T20#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T16 Depends: S2-T20; buildings use own heights and fallback errors
  Criterion: the order is applied building by building and the source of each height is kept with it, and a planted building that holds both a recorded height and a 3D-GloBFP height keeps the recorded one
- **S2-T20#8** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T16 Depends: S2-T20; buildings use own heights and fallback errors
  Criterion: the hand list of landmark heights is built, each height with its cited source; GlobalBuildingAtlas is measured against the recorded heights, its terms read as a record (decision 0059), and its measured error recorded for its place in the height order (OI-310); the heights step cannot be skipped, with a planted skip refused. Offline evidence 2026-11-20 (package P21 fix 3; fixture-only; the box stays open: the committed hand list is pending with no production rows under the lead's ruling L-1268; GBA acquisition and schema stay unconfirmed with `direct_url_unconfirmed`; OI-310 is open): `test_the_committed_landmark_hand_list_is_pending_without_entries`; each landmark citation binds to its registry row and to a page snapshot verified by the snapshot verifier, whose receipt names the row's source and key, the cited URL, publisher, licence basis, retrieval day and page hash, with missing or altered page bytes, unrelated metadata and incomplete or foreign receipts each refused as `landmark_heights_citation` with its own detail (`test_a_verified_landmark_page_snapshot_binds_the_citation` and the receipt plants beside it); `test_the_manifest_records_the_committed_hand_list_hash`; stale height outputs are removed outside the producer and a no-op producer is refused on the fetch path (`test_a_planted_omitted_heights_step_refuses_the_build`, `test_a_planted_omitted_heights_step_refuses_when_outputs_already_exist`) and on the assembly path (`test_a_noop_height_producer_over_earlier_valid_outputs_refuses`, `assembly_heights_incomplete`); a missing building table refuses as `building_table_absent` on both paths without a NO_DATA swallow; GBA parity runs raw identical pairs through `gba_calibration` and `fallback_errors` with explicit overall and by-class metrics and half-up and sub-precision boundaries (`test_gba_calibration_equals_fallback_errors_on_identical_raw_pairs`); each planted hand-list, class-field and class-column defect asserts its exact named refusal and detail over otherwise-valid dependencies, and each of 43 production guards was removed alone, turned its deciding test red and was restored green; OI-310 remains open for the owner's order placement only (`order_status` `pending_owner_decision`).
### S2-T21

- **S2-T21#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T02 Public release load and source chains; S3-T12/S3-T17 full investment display; decision 0098 shared path obligations
  Criterion: every visitor-readable source is used and shown in full whatever its reuse terms; each source records the publisher's terms in its own words with the date read and the basis of use in document 04; the registry records the stated open licence with `licence_basis: dataset` or portal terms with `portal_terms`, `provider_terms` for a provider's interface used under that provider's own terms (PUB-95 and PUB-97), and every other source with no open licence covering the use has `owner_decision` on the owner's decision for a personal, local project ([decision 0026](../../docs/decisions/0026-public-sources-used-in-full-locally.md)); no source needs a separate decision record; `busy_besttime` values stay in the uncommitted public cache, never in a test fixture, and the source stays out of the nightly live fetch
- **S2-T21#2** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T02 Public release load and source chains; S3-T12/S3-T17 full investment display; decision 0098 shared path obligations
  Criterion: for every source the registry records the publisher's terms in its own words with the date read and the basis of use; changed terms update document 17, DHA-102, where permission or a licence is needed for real use, and never switch off a visitor-readable source or limit its release or display; unfetched sources, unconfirmed files, addresses or schemas, failed checks and sources that cannot be read as a visitor still remain absent with `NO_DATA` and their caveat, with the actual reason recorded.
### S2-T23

- **S2-T23#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 public-source fact bindings and Depends explicitly name S2-T23
  Criterion: publisher, dataset/page, licence words, retrieval date, version, hash, schema, count bounds and release-table contracts are recorded
- **S2-T23#2** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 public-source fact bindings and Depends explicitly name S2-T23
  Criterion: reviewed source and redirect hosts enter the allow-list
- **S2-T23#4** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 public-source fact bindings and Depends explicitly name S2-T23
  Criterion: free daily/per-call budgets recorded without keys
- **S2-T23#11** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 public-source fact bindings and Depends explicitly name S2-T23
  Criterion: unmet free-plan coverage records gap size and plan price for the owner
### S2-T24

- **S2-T24#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 public-source fact bindings and Depends explicitly name S2-T24
  Criterion: publisher, dataset/page, licence words, retrieval date, version, hash, schema, count bounds and release-table contracts are recorded
- **S2-T24#4** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 public-source fact bindings and Depends explicitly name S2-T24
  Criterion: HS revision, units, coverage and reporter reconciliation recorded
- **S2-T24#9** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 public-source fact bindings and Depends explicitly name S2-T24
  Criterion: the lead confirms the URL and byte bound of BACI from the publisher's metadata, no bound invented, and the live build reads it (OI-309).
### S2-T25

- **S2-T25#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 public-source fact bindings and Depends explicitly name S2-T25
  Criterion: publisher, dataset/page, licence words, retrieval date, version, hash, schema, count bounds and release-table contracts are recorded
- **S2-T25#6** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 public-source fact bindings and Depends explicitly name S2-T25
  Criterion: HS revision, country keys, units and missing coverage recorded without inferred detail
- **S2-T25#10** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 public-source fact bindings and Depends explicitly name S2-T25
  Criterion: the lead confirms the URL and byte bound of Gravity and of the Atlas of complexity from the publisher's metadata, no bound invented, and the live build reads them (OI-309).
### S2-T26

- **S2-T26#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 public-source fact bindings and Depends explicitly name S2-T26
  Criterion: publisher, dataset/page, licence words, retrieval date, version, hash, schema, count bounds and release-table contracts are recorded
- **S2-T26#2** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 public-source fact bindings and Depends explicitly name S2-T26
  Criterion: reviewed source and redirect hosts enter the allow-list
- **S2-T26#3** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 public-source fact bindings and Depends explicitly name S2-T26
  Criterion: read each source page independently and confirm Qatar coverage, historical versus forecast fields, version, licence and tier
- **S2-T26#5** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 public-source fact bindings and Depends explicitly name S2-T26
  Criterion: portal imports, Comtrade reporter/mirror and BACI compared by partner/year with each published figure separate, gap and known causes recorded, unknowns explicit
- **S2-T26#10** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 public-source fact bindings and Depends explicitly name S2-T26
  Criterion: the lead confirms the URL and byte bound of Comtrade, World Development Indicators, UNCTAD FDI, IMF WEO and ILOSTAT from the publisher's metadata, no bound invented, and the live build reads them (OI-309); the cross-country comparison card of S7-T25 waits on these benchmarks (item 21).
### S2-T30

- **S2-T30#3** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live project-evidence audit seat (with S2-T08#12)
  Criterion: make every retained row, revision and absence visible to S2-T08's registry completeness and fetch audit with its exact Public status, with a planted registry entry without an archived source and a failed retrieval presented as closure each failing.
### S2-T32

- **S2-T32#2** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live mutation receiving team (decision 0055)
  Criterion: part D1: answer the Comtrade assembly survivors, with each kill or explanation confirmed by another maker
- **S2-T32#3** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live mutation receiving team (decision 0055)
  Criterion: part D2: answer the Gravity, Comtrade fetch, BACI and Atlas survivors on the same terms
- **S2-T32#4** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live mutation receiving team (decision 0055)
  Criterion: part C: answer the transport and listing survivors on the same terms
- **S2-T32#5** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live mutation receiving team (decision 0055)
  Criterion: part B: answer the checks and kinds survivors on the same terms
- **S2-T32#6** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live mutation receiving team (decision 0055)
  Criterion: part R: answer the registry survivors on the same terms
- **S2-T32#7** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live mutation receiving team (decision 0055)
  Criterion: part A: answer the fetch/build re-cut survivors on the same terms
- **S2-T32#8** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live mutation receiving team (decision 0055)
  Criterion: after go live, record full campaigns on each accepted module hash and each timeout replay alone at normal load, retaining partial campaigns and unresolved survivors in the handoff
- **S2-T32#9** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live mutation receiving team (decision 0055)
  Criterion: a confirmed wrong number or refusal is explicitly recorded for the handoff and addressed through its own reviewed fix task, with no claim that deferral fixes it.
### S2-T08

- **S2-T08#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T01 Depends: S2-T08; S3-T02 loads Public tables with complete provenance; decision 0098 shared criteria retain original obligations
  Criterion: Include S2-T23 to S2-T26 receipts, their lawful-access gaps and the reconciliation record in source completeness; no successful fetch is inferred from a registry row. Additional input dependencies: S2-T23, S2-T24, S2-T25, S2-T26. Existing scope extends only to this source wiring; all original acceptance criteria, gates and reviews remain.
- **S2-T08#2** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T01 Depends: S2-T08; S3-T02 loads Public tables with complete provenance; decision 0098 shared criteria retain original obligations
  Criterion: source completeness passes for every Public input required by the pack, the 77 added portal datasets, the two investment sources and the sources of decision 0019 among them
- **S2-T08#3** — proven by receipt, ticked in this change. Placed by: E3 of the S2 gate record in PROGRESS.md: the full real-data audit on `fdf33afe` records 890 terms rows, each field it lacks recorded as `pending` (decision 0059).
  Criterion: every Public source in the release records the publisher's terms in its own words with the date read and the basis of use, or records each field it lacks as pending, which fails nothing ([decision 0059](../../docs/decisions/0059-publisher-terms-are-a-record-not-a-gate.md)); no terms-based exclusion under [decision 0026](../../docs/decisions/0026-public-sources-used-in-full-locally.md)
- **S2-T08#4** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T01 Depends: S2-T08; S3-T02 loads Public tables with complete provenance; decision 0098 shared criteria retain original obligations
  Criterion: the coverage bar uses and names the finest geography available from a visitor-readable source (PUB-82)
- **S2-T08#6** — proven by receipt, ticked in this change. Placed by: E4 of the S2 gate record in PROGRESS.md: a different-maker reviewer rebuilt twenty drawn figures from the public sources; `scripts/figures_review.py` exit 0, 20 of 20 match.
  Criterion: a different-maker reviewer checks twenty random figures
- **S2-T08#7** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 worked examples still pass; S3-T02 released input integrity; S3-T01 Depends: S2-T08
  Criterion: every regression and licence check passes
- **S2-T08#8** — proven by receipt, ticked in this change. Placed by: E3 of the S2 gate record in PROGRESS.md: the full audit's final record holds the confirmations of S2-T12, S2-T13, S2-T15 and S2-T17 in state `recorded`.
  Criterion: the confirmations of S2-T12, S2-T13, S2-T15 and S2-T17 are recorded.
- **S2-T08#9** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T01 Depends: S2-T08; S3-T02 loads Public tables with complete provenance; decision 0098 shared criteria retain original obligations
  Criterion: source completeness also passes for every source of S2-T19 and S2-T20, the ten open-data families among them, and the confirmations of S2-T19 and S2-T20 are recorded.
- **S2-T08#11** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T01 Depends: S2-T08; S3-T02 loads Public tables with complete provenance; decision 0098 shared criteria retain original obligations
  Criterion: source completeness includes the twelve S2-T28 rows and every S2-T29 source, with their receipts, hashes, dated snapshots and recorded access failures; no registry row alone is evidence of a successful fetch.
- **S2-T08#12** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live project-evidence audit seat (with S2-T30#3)
  Criterion: the S2 evidence bundle includes every S2-T30 announcement revision and independently sourced milestone with its archived input, separation from observed investment and exact missing-evidence state; a planted registry-only milestone, overwritten revision or announcement presented as observed investment fails.
- **S2-T08#14** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T01 Depends: S2-T08; S3-T02 loads Public tables with complete provenance; decision 0098 shared criteria retain original obligations
  Criterion: source completeness also covers the sources and tables of S2-T36, S2-T37, S2-T38 and S2-T39, with their receipts, hashes and dated snapshots.
### S2-T09

- **S2-T09#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 outputs use calculation layer and worked examples; Depends: S2-T07; decision 0098 item 6 keeps C14 pins on S2 path
  Criterion: `./eii build-public` produces the unpinned inputs listed by MTH-03, including the riyal medians of the property-price method card
- **S2-T09#2** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 outputs use calculation layer and worked examples; Depends: S2-T07; decision 0098 item 6 keeps C14 pins on S2 path
  Criterion: the reviewer checks each against its source before it is written
- **S2-T09#3** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 outputs use calculation layer and worked examples; Depends: S2-T07; decision 0098 item 6 keeps C14 pins on S2 path
  Criterion: only checked values are written into the method cards
- **S2-T09#4** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 outputs use calculation layer and worked examples; Depends: S2-T07; decision 0098 item 6 keeps C14 pins on S2 path
  Criterion: a value the source check cannot pin stays unpinned and is recorded in OPEN_ITEMS.md. (re-opened: train S2-11 records audit; NEEDED: S2-T09#4: Run the source check of boxes 1 to 3, then add a test_method_card_pins.py test requiring every non-empty unpinned_reason row of s2_t09_source_checks.yaml to name its pin under an OPEN item of OPEN_ITEMS.md, with a copy missing one pin refused.)
### S2-T27

- **S2-T27#9** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. Decision 0098 Reader evidence N2: ref_min_wage to pub_wage_table to TASKS.md S3-T02/S3-T06
  Criterion: each of the 13 citation-only registry rows (twelve reference pages and the national GIS locator) is archived as a dated, hashed snapshot, each host added by a reviewed registry change (rule 5).
- **S2-T27#10** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live owner/lead archive-preservation seat
  Criterion: the snapshot archive is copied to a drive the owner holds, with no network integration, and the copy is checked by hash; this answers the open question below.
### S2-T28

- **S2-T28#22** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T12 amendment: from S2-T28 dated accident table, supported geography and period; decision 0098 accident start check
  Criterion: the lead confirms the byte bound of the accident table from the publisher's metadata, no bound invented, and the live build reads it, activated through S2-T29's amendment of 2026-11-16 (OI-309).
### S2-T29

- **S2-T29#1** — background (earliest consuming slice named). Placed by: 0098 box carry ledger, items 3, 4, 8, 9: background S4 / S4-T08
  Criterion: the insurance tables, Visit Qatar and Qatar National Convention Centre event calendars, Tawteen supplier page, Manateq tariff page, Monaqasat classified list and education ministry private-school directory each receive a normal-seam registry row with publisher, dataset or page, licence or documented basis of use, terms read with their date, retrieval date and SHA-256; reviewed source and redirect hosts join the allow-list, and a planted off-host request or missing receipt fails, and a planted missing basis is recorded with basis `pending`, stays in use and is refused for commit ([decision 0059](../../docs/decisions/0059-publisher-terms-are-a-record-not-a-gate.md))
- **S2-T29#2** — background (earliest consuming slice named). Placed by: 0098 box carry ledger, items 3, 4, 8, 9: background S4 / S4-T08
  Criterion: each calendar or list page is parsed into a dated Public table snapshot in S2-T27's immutable archive, with its page hash and snapshot date carried into lineage; a planted latest-file fallback, overwritten snapshot, changed hash or missing "as of" fails (PUB-01, PUB-04, PUB-07, PUB-16, PUB-19, PUB-86)
- **S2-T29#4** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. Decision 0098 item 6: ordinary awards dispatcher check_all_awards/sample_from_links/match_register feeds workbook identity/cut-off needed by TASKS.md S3-T02 via S2-T08
  Criterion: TLS verification remains enabled everywhere, with a planted disabled-verification setting refused; for the leaf-only chains of Monaqasat and the education ministry, host-scoped SHA-256 pins identify each issuing intermediate certificate, another-maker security review covers the pin contract, and planted wrong-pin, other-host and unpinned-chain cases fail without fetching
- **S2-T29#5** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T02 loads pub_pop_agesex_grid; S3-T14 whole-cell population card
  Criterion: the existing `worldpop_qat_agesex` row and S2-T14 fetcher are extended to the confirmed age-and-sex file folder, with no second WorldPop source ID or reader, and its Public split, whole-cell sum and cache guards remain (PUB-90, PUB-97, PUB-99)
- **S2-T29#11** — background (earliest consuming slice named). Placed by: 0098 accident correction and box carry ledger. Background S3, ready before S3-T12#11 and the S3 gate. Keep the full bounded-reader and over-span refusal proof.
  Criterion: the `accident` row of S2-T28 is activated: each year partition is read through the shared bounded reader of S2-T25 with the byte span the lead read live and recorded in document 04, and S2-T28's offline plan, receipt and refusals stay whole; a planted page over its span is refused and no bound is invented
- **S2-T29#12** — background (earliest consuming slice named). Placed by: 0098 box carry ledger, items 3, 4, 8, 9: background S7 / S7-T09
  Criterion: the Monaqasat server omits its intermediate certificate (the advisor's reading of 2026-11-16): the host-scoped pin of that intermediate opens it with verification on; the record count is taken after the first fetch and no helper-reported count is used
- **S2-T29#13** — background (earliest consuming slice named). Placed by: 0098 box carry ledger, items 3, 4, 8, 9: background S7 / S7-T24
  Criterion: the private-school directory resets the connection with verification on or off (the same reading): the fetch tries a normal browser user agent, then a browser-driven capture through the same receipt seam; if neither opens, the row records the access failure with its date (a planted connection reset asserts the failure is recorded with its date) and the lead tells the advisor in one line, and no figure stands in for the directory; the press-reported seat figure is no feed: no press-reported capacity or seat figure is registered, fetched or shown
- **S2-T29#14** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. Decision 0098 item 6 requires verified workbook identity/cut-off on ordinary path; TASKS.md S3-T02 consumes S2-T08 assembly
  Criterion: the state procurement awards workbook is registered as `awards_owner_scrape`: "owner scrape of public award reports, retrieved 2026-11-03", Public under decision 0026 and never called an official table; builder tools receive only the advisor's aggregate profile of the workbook, never a row of it; `./eii build-public` takes the owner's file from a documented uncommitted intake folder with its SHA-256 and receipt; the original column names are kept and each row's `report_url` is its proof link; the day/month/year text dates are normalised with the count of rows that do not parse reported; the row count, the count of dated rows and their date range are recorded, completeness is unknown and no total is stated as all state awards; blank cells stay blank, never zero
- **S2-T29#15** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. Decision 0098 item 6: ordinary awards dispatcher check_all_awards/sample_from_links/match_register feeds workbook identity/cut-off needed by TASKS.md S3-T02 via S2-T08
  Criterion: a seeded random sample of 30 `report_url` links is re-fetched through the normal seam and its company, registration number and approved value compared with the row; the match rate is recorded in the registry as the check on the scrape, with a planted mismatch counted
- **S2-T29#16** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. Decision 0098 item 6: ordinary awards dispatcher check_all_awards/sample_from_links/match_register feeds workbook identity/cut-off needed by TASKS.md S3-T02 via S2-T08
  Criterion: a match report joins the awards to the company registers by registration number only after the independent name-consistency check used elsewhere, keeps and counts unmatched rows and never joins by name alone
- **S2-T29#19** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. Decision 0098 item 6: ordinary awards dispatcher check_all_awards/sample_from_links/match_register feeds workbook identity/cut-off needed by TASKS.md S3-T02 via S2-T08
  Criterion: every source that refuses automated reading is tried by the browser-capture route through the receipt seam before any dated skip stands; where a login is required, the account is a set-up or spend choice the lead lists for the owner, and nothing is read behind a login until the owner holds it.
- **S2-T29#20** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. Decision 0098 item 6: ordinary awards dispatcher check_all_awards/sample_from_links/match_register feeds workbook identity/cut-off needed by TASKS.md S3-T02 via S2-T08
  Criterion: every `report_url` link is re-checked in the background, not only the seeded sample of 30, with the match rate recorded; spaces are normalised before names are compared, with a planted pair differing by a double space (OI-277); the join by registration number and the name-consistency check are unchanged.
- **S2-T29#21** — background (earliest consuming slice named). Placed by: 0098 box carry ledger, items 3, 4, 8, 9: background S7 / S7-T24
  Criterion: the private-school directory is read by the route above, and its school-level count fields are taken as published; the director, telephone and e-mail fields are kept out as personal data, with a planted personal field refused; no capacity is estimated (decision 0023 item 12). Offline part 2026-11-20 (package P22): `students_n` and `staff_num` join `SCHOOL_FIELDS` and the reviewed shape as published nullable integers; `test_school_personal_field_refused` plants `director`, `phone` and `email`; the box stays open for the lead's live directory read.
- **S2-T29#22** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. Decision 0098 item 6: ordinary awards dispatcher check_all_awards/sample_from_links/match_register feeds workbook identity/cut-off needed by TASKS.md S3-T02 via S2-T08
  Criterion: `awards_owner_scrape` takes the existing workbook as is from the documented intake with hash and receipt, reads only `Awarded Contracts `, keeps original columns and blank values, records stored-date cells separately under the lead's explicit swapped-day/month assumption and lists unparsed physical row numbers; the workbook and portal lists are complementary dated snapshots; a keep-updated mechanism belongs to deployment and remains open. The sample and background proof-check criteria of decision 0064 item 41 remain unchanged.
### S2-T35

- **S2-T35#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 Depends: S2-T07, outputs from eii_core.calc and worked examples still pass; decision 0098 item 6 retains S2 findings
  Criterion: each expected value or numeric finding of a source without an open licence that no committed test pins (the findings of PUB-71 among them; OI-195, OI-276) is checked by a test under `custodian/data_tests/` that reads the uncommitted public cache
### S2-T36

- **S2-T36#1** — background (earliest consuming slice named). Placed by: 0098 box carry ledger, items 3, 4, 8, 9: background S4 / S4-T05
  Criterion: the register has a registry row with its publisher, page, retrieval date and hash, and the publisher's terms in its own words with the date read and the basis of use, kept as a record and never a gate (decision 0059)
- **S2-T36#2** — background (earliest consuming slice named). Placed by: 0098 box carry ledger, items 3, 4, 8, 9: background S4 / S4-T05
  Criterion: `./eii build-public` fetches it with its receipt, its host added to the allow-list by a reviewed registry change, and no host outside the allow-list is contacted; where it refuses automated reading, S2-T29's route is tried and the failure recorded with its date
### S2-T37

- **S2-T37#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T12 requires pub_place_fsq with the release date; S3-T02 loads it with parity
  Criterion: at each refresh the newest dated release of the copy is found through the dataset's own metadata and fetched without an account from the host already on the allow-list
- **S2-T37#2** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T12 requires pub_place_fsq with the release date; S3-T02 loads it with parity
  Criterion: the release date used is recorded in the registry and carried on every eligible place, so that S3-T12 shows it beside the places
- **S2-T37#4** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T12 requires pub_place_fsq with the release date; S3-T02 loads it with parity
  Criterion: the de-duplication against `pub_place`, the reviewed category mapping and the inventory of real names of S2-T15 run on each new release, with a planted unmapped category refused
### S2-T39

- **S2-T39#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T12 full FDI fields/geography; S3-T17 agency full-page quotation; Depends includes S2-T12
  Criterion: the agency's Arabic pages are listed and read through the normal seam, each quoted in full and unchanged with the date read, so that each language shows the agency's own text (rule 21; OI-181)
- **S2-T39#3** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T12 full FDI fields/geography; S3-T17 agency full-page quotation; Depends includes S2-T12
  Criterion: the crosswalks that fill `source_country_iso3`, `municipality_code` and `place_key` of `fdi_projects` are kept in the uncommitted cache review folder after the lead's review (decision 0108), with no name matching and no value edited by hand, a planted key derived by name matching refused (OI-182)
### S2-T41

- **S2-T41#3** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live optional-cache source/security seat
  Criterion: reviewed, closed OAuth/Process transport runs only in explicit lead-shell mode
- **S2-T41#4** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live optional-cache source/security seat
  Criterion: Qatar tiles target about 22 km at 10 m, with code-derived edges at most 2500 px and least-cloudy selection, cloud/no-data policy and contributing dates recorded
- **S2-T41#5** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live optional-cache source/security seat
  Criterion: tested code sizes bulk fetch inside the provider's recorded free allowance
- **S2-T41#8** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live optional-cache source/security seat
  Criterion: every guard has an offline planted violation, with real red/green exits
- **S2-T41#9** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live optional-cache source/security seat
  Criterion: default commands, gates and guided story work without the pair or the asset
- **S2-T41#10** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live optional-cache source/security seat
  Criterion: normal plan/build, two review lenses and train, no running job stopped. (re-opened: train S2-11 records audit; NEEDED: S2-T41#8: Add a planted map-adapter or web read of satellite_cdse_backup or data/public_cache refused by the guard in test_cdse_isolation.py or a web test, record each plant’s own exit 1 rather than a collection error, and tick only after the guards of boxes 3 to 5 and 7 exist.) (re-opened: train S2-11 records audit; NEEDED: S2-T41#9: Test ./eii preflight, plain ./eii build-public and ./eii test with the CDSE pair unset and no satellite_cdse_backup cache, asserting default exits, and keep the gate and guided-story clauses open until the S2 gate has run and the story exists.) (re-opened: train S2-11 records audit; NEEDED: S2-T41#10: Append a PROGRESS row for PR 97 (b4ca3324) with six hosted-check results and the lead’s exact-result ./eii test --seed N exit and counts, record that no running job was stopped, and settle whether a single-task PR meets train or keep the box open until the remaining work merges.)
### S2-T44

- **S2-T44#1** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live performance-diagnosis seat (conditional decision 0085 item 2); 0085 item 2 conditional trigger and its existing open items
  Criterion: normal and controlled CPU-load phase measurements identify the cause (moved, unticked and word for word, with the NEEDED text below and with OI-319, OI-341 and PO-S2-129, each still open, to document 14 **ENHANCEMENT BACKLOG**, "Slow work moved by decision 0085", by [decision 0085](../../docs/decisions/0085-the-slice-s2-gate-wording-under-the-slow-work-rule.md) item 2; release: after go-live; it is not ticked and not closed here)
### S2-T51

- **S2-T51#5** — open: proof still owed before any placement. Placed by: Open proof for parity, final checks and approval. Decisions 0079 item 3 and 0131 item 5 require approval before the background operation. Neither record defers these boxes until after launch. No new scope move.
  Criterion: both-store live parity is confirmed
- **S2-T51#6** — open: proof still owed before any placement. Placed by: Open proof for parity, final checks and approval. Decisions 0079 item 3 and 0131 item 5 require approval before the background operation. Neither record defers these boxes until after launch. No new scope move.
  Criterion: all required documentation/tree, lint/type and whole-test checks are green
- **S2-T51#7** — open: proof still owed before any placement. Placed by: Open proof for parity, final checks and approval. Decisions 0079 item 3 and 0131 item 5 require approval before the background operation. Neither record defers these boxes until after launch. No new scope move.
  Criterion: different-maker APPROVED, normal merge checks and approval to start are recorded
- **S2-T51#8** — background (earliest consuming slice named). Placed by: 0079 item 3 (i) to (vi), 0098 item 8. Lead-owned background snapshot after implementation approval and capacity checks. The two final-launch exceptions are different work.
  Criterion: the lead runs the fetch with disk/reserve evidence, reports measured first-hour throughput/bytes/failures and both filesystems to the outbox, and records all-date completeness or explicit gaps. The fetch box stays unticked until real acquisition; fixtures establish no real coverage.
### S2-T52

- **S2-T52#1** — background (earliest consuming slice named). Placed by: Decision 0131 item 3(a) and TASKS.md S2-T52 Scope explicitly assign advisor background collection outside the gate. Preserve the existing handoff, access and review conditions. No new collection or data-absence finding.
  Criterion: the advisor collects the missing establishments under the owner’s note of 13 November, slowly from public pages as a visitor’s browser receives them and without sign-in
- **S2-T52#2** — background (earliest consuming slice named). Placed by: Decision 0131 item 3(a) and TASKS.md S2-T52 Scope explicitly assign advisor background collection outside the gate. Preserve the existing handoff, access and review conditions. No new collection or data-absence finding.
  Criterion: collection lands only in the private register folder, and the build reads only what lands there under the unchanged permitted read conditions
- **S2-T52#3** — background (earliest consuming slice named). Placed by: Decision 0131 item 3(a) and TASKS.md S2-T52 Scope explicitly assign advisor background collection outside the gate. Preserve the existing handoff, access and review conditions. No new collection or data-absence finding.
  Criterion: counts remain beside the files outside the repository, with no register value, count, company name or private file or folder name copied into repository documents, briefs or fixtures
- **S2-T52#4** — background (earliest consuming slice named). Placed by: Decision 0131 item 3(a) and TASKS.md S2-T52 Scope explicitly assign advisor background collection outside the gate. Preserve the existing handoff, access and review conditions. No new collection or data-absence finding.
  Criterion: the existing register staging work consumes the collection under its normal reviewed checks, with invented stand-ins only in tests
- **S2-T52#5** — background (earliest consuming slice named). Placed by: Decision 0131 item 3(a) and TASKS.md S2-T52 Scope explicitly assign advisor background collection outside the gate. Preserve the existing handoff, access and review conditions. No new collection or data-absence finding.
  Criterion: the collection status and remaining gaps are recorded without claiming completion before collection.
### S2-T10

- **S2-T10#1** — path (needed by S3 or by a box S3 needs). Placed by: 0098 complete box inventory explicitly retains this whole criterion on the path.
  Criterion: each item of the slice is closed by a fix or by one line saying why it is not valid or is out of scope under REV-42
- **S2-T10#2** — path (needed by S3 or by a box S3 needs). Placed by: 0098 complete box inventory explicitly retains this whole criterion on the path.
  Criterion: the reviewer checks every closure
- **S2-T10#3** — path (needed by S3 or by a box S3 needs). Placed by: 0098 complete box inventory explicitly retains this whole criterion on the path.
  Criterion: no item is deferred out of this task
- **S2-T10#4** — path (needed by S3 or by a box S3 needs). Placed by: 0098 complete box inventory explicitly retains this whole criterion on the path.
  Criterion: no item of the slice is left open
- **S2-T10#7** — path (needed by S3 or by a box S3 needs). Placed by: 0098 complete box inventory explicitly retains this whole criterion on the path.
  Criterion: PO-S2-36 (the later column orders of the file format), PO-S2-44 (the break pass of S2-T05, by the thin break pass the item names and no mutation campaign under decision 0055), PO-S2-48 (card C8's replay) and PO-S2-59 (the calculation module outside the purity guard) are each closed by a fix before the slice S2 gate, not by a line saying they are out of scope; the closure rule of every other item is unchanged.
### S2-T46

- **S2-T46#1** — background (earliest consuming slice named). Placed by: 0084 items 1 to 6; 0098 items 3 and 8. Tender own run, first consumer S7-T09; keep previous approved start and pickup.
  Criterion: (0070 E) the lead's live fetch records prior slice S2 gate approval and one completed historical acquisition, while offline tests use invented pages and a planted pre-gate acquisition is refused
- **S2-T46#2** — background (earliest consuming slice named). Placed by: 0084 items 1 to 6; 0098 items 3 and 8. Tender own run, first consumer S7-T09; keep previous approved start and pickup.
  Criterion: (0070 E) every fetched page uses S2-T19/S2-T29's reviewed source path and S2-T27's dated hash-pinned snapshot and receipt, with planted missing chain, tampered hash and overwritten snapshot refused
- **S2-T46#3** — background (earliest consuming slice named). Placed by: 0084 items 1 to 6; 0098 items 3 and 8. Tender own run, first consumer S7-T09; keep previous approved start and pickup.
  Criterion: (0070 E) the workbook join uses tender id, preserving source dates, source hashes, fetched coverage, unmatched items and conflicting ids, with planted guessed matches and hidden conflicts refused
- **S2-T46#4** — background (earliest consuming slice named). Placed by: 0084 items 1 to 6; 0098 items 3 and 8. Tender own run, first consumer S7-T09; keep previous approved start and pickup.
  Criterion: (0070 E) S7-T35 can consume the reviewed cached enrichment without a new historical fetch, and planted automatic recrawl and network use in a test fail
- **S2-T46#5** — background (earliest consuming slice named). Placed by: 0084 items 1 to 6; 0098 items 3 and 8. Tender own run, first consumer S7-T09; keep previous approved start and pickup.
  Criterion: (0070 E) no cached row becomes turnover, sales, certification or a claim of complete awards coverage, with a planted claim of each refused and real red/green evidence for every guard.
- **S2-T46#6** — background (earliest consuming slice named). Placed by: 0084 items 1 to 6; 0098 items 3 and 8. Tender own run, first consumer S7-T09; keep previous approved start and pickup.
  Criterion: the older pages are fetched only for value shown by the join test result: the category, tender type and company size they add for tenders the workbook covers, and the awarded tenders the workbook lacks, counted in the evidence
- **S2-T46#7** — background (earliest consuming slice named). Placed by: 0084 items 1 to 6; 0098 items 3 and 8. Tender own run, first consumer S7-T09; keep previous approved start and pickup.
  Criterion: the historical fetch adds no more than two hours to any one live run, shown by a measured paced time in the evidence; when the measure exceeds two hours the fetch resumes across runs, so no page is dropped and no run adds more than two hours, with an offline test on invented pages proving the resume and the per-run bound.
### S2-T48

- **S2-T48#1** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live company-web field-review seat
  Criterion: a command-line web search runs per company by company name and Qatar
- **S2-T48#2** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live company-web field-review seat
  Criterion: each fetched page is stored in the public cache with source address, retrieval date and SHA-256 and a provenance receipt
- **S2-T48#3** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live company-web field-review seat
  Criterion: extracted fields are company-level only (never a person, job title or salary)
- **S2-T48#4** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live company-web field-review seat
  Criterion: a field is kept only when another maker's review accepts it
- **S2-T48#6** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live company-web field-review seat
  Criterion: every other guard has its planted test: the search runs on invented search results with no network; a fetched page without its hash or retrieval date is refused; a planted person, job-title and salary field are each refused; a planted field without another maker's review is refused; planted fields of exactly eight and of exactly eleven digits are refused
- **S2-T48#8** — after the final go-live, with the enhancements. Placed by: 0098 box carry ledger, items 3, 4, 8, 9: after go-live / after-go-live company-web field-review seat
  Criterion: counts are reported in the evidence.
### S2-T49

- **S2-T49#1** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S2-T49 Depends qualification: both register tables/receipts required before S3-T02/S3-T12/S3-T17
  Criterion: every card field document 03 section 7.2 defines is loaded with person names excluded and `registered_cell` resolved through the slice S2 frame
- **S2-T49#2** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S2-T49 Depends qualification: both register tables/receipts required before S3-T02/S3-T12/S3-T17
  Criterion: monthly snapshots beside each file build `pub_register_snapshot` rows under DAT-164 with no invented opening or closure month
- **S2-T49#3** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S2-T49 Depends qualification: both register tables/receipts required before S3-T02/S3-T12/S3-T17
  Criterion: registry rows for both registers record publisher, terms as read and basis of use without blocking fetch
### S2-T50

- **S2-T50#3** — path (needed by S3 or by a box S3 needs). Placed by: Keep on path without changing scope or completion. TASKS.md S3-T06 Depends: S2-T07, outputs from eii_core.calc and worked examples still pass; decision 0098 item 6 retains S2 findings
  Criterion: the full wording of TASKS.md, task S2-T50, box 3. It holds expected public figure values, so this census does not copy it (see "Scope and rule").
- **S2-T50#4** — path (needed by S3 or by a box S3 needs). Placed by: 0098 complete box inventory explicitly retains this whole criterion on the path.
  Criterion: another-maker reviewer independently recomputes the nine months from the lead's 125 national monthly totals.

## Addition, 2026-11-30: entry E10

Entry E10 of the slice S2 gate record (PROGRESS.md, **Addition to the slice S2 gate record — 2026-11-30: entry E10 and the knowledge-base renewal row**) proves 26 boxes, each confirmed clause by clause by
two readers of other makers on the same frozen packet. For these boxes the lane of their entry above is superseded by
"proven by receipt, ticked on E10": S2-T06#1, #2, #3, #6; S2-T08#1, #2, #9, #11; S2-T09#3, #4; S2-T11#3; S2-T14#1, #2; S2-T15#2, #7; S2-T19#6; S2-T20#1; S2-T24#1, #9; S2-T29#4, #5; S2-T37#1, #2, #4; S2-T51#6, #7. The 24 of them on the path and S2-T51#6 and #7 from the open lane move;
every other entry keeps its lane.

| Lane | Boxes after E10 |
|---|---|
| path (needed by S3 or by a box S3 needs) | 65 |
| background (earliest consuming slice named) | 27 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 1 |
| proven by receipt | 33 |
| total | 150 |

## Addition, 2026-11-30: entry E11

Entry E11 of the slice S2 gate record (PROGRESS.md, **Addition to the slice S2 gate record — 2026-11-30: entry E11, 15 boxes of the second packet**) proves 15 boxes, each confirmed clause by clause by
two readers of other makers on the same frozen packet. For these boxes the lane of their entry above is superseded by
"proven by receipt, ticked on E11": S2-T06#8; S2-T08#14; S2-T09#2; S2-T11#1; S2-T13#8; S2-T14#4, #10; S2-T15#3; S2-T19#14; S2-T21#2; S2-T29#14, #20; S2-T39#1; S2-T49#1, #3. All 15 move from the path; every other entry keeps its lane.

| Lane | Boxes after E11 |
|---|---|
| path (needed by S3 or by a box S3 needs) | 50 |
| background (earliest consuming slice named) | 27 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 1 |
| proven by receipt | 48 |
| total | 150 |

## Addition, 2026-11-30: decision 0113 accepted

Decision 0113, accepted by the owner on 2026-11-30, puts the carry lines of S2-T04#1 and S2-T04#2 in TASKS.md into effect ("background S3; consumer S3-T03"). For these two boxes the lane of their entry above is superseded by "background (earliest consuming slice S3, consumer S3-T03), carried under decision 0113". Their criteria, tests and audit obligations travel with the carry unchanged. Every other entry keeps its lane.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 48 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 1 |
| proven by receipt | 48 |
| total | 150 |

## Addition, 2026-11-30: entry E12

Entry E12 of the slice S2 gate record in PROGRESS.md proves S2-T04#5 and S2-T23#11, each on two APPROVED verdicts by readers of other makers. Both move from the path to proven by receipt. Every other entry keeps its lane.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 46 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 1 |
| proven by receipt | 50 |
| total | 150 |

## Addition, 2026-11-30: entry E13

Entry E13 of the slice S2 gate record in PROGRESS.md proves S2-T03#1, S2-T07#2, S2-T08#7, S2-T11#7 and S2-T09#1. Each has three APPROVED verdicts by readers of other makers. All five move from the path to proven by receipt. S2-T07#2 and S2-T08#7 carry the class-C2 replay under decision 0113 item 1, and S2-T09#1 carries its six pending pins under decision 0094 items 1, 2 and 4 and decision 0125 item 1. Every other entry keeps its lane.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 41 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 1 |
| proven by receipt | 55 |
| total | 150 |

## Addition, 2026-11-30: entry E14

Entry E14 of the slice S2 gate record in PROGRESS.md proves S2-T51#5 by the lead's live parity run and two APPROVED verdicts by readers of other makers. It moves from open to proven by receipt. Every other entry keeps its lane.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 41 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 56 |
| total | 150 |

## Addition, 2026-11-30: entry E15

Entry E15 of the slice S2 gate record in PROGRESS.md proves S2-T29#22 by the lead's value-free receipt and two APPROVED verdicts by readers of other makers. It moves from the path to proven by receipt. Every other entry keeps its lane.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 40 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 57 |
| total | 150 |

## Addition, 2026-11-30: entry E16

Entry E16 of the slice S2 gate record in PROGRESS.md proves S2-T50#3 and S2-T50#4 by the lead's receipts and two APPROVED verdicts by readers of other makers. Both move from the path to proven by receipt. Every other entry keeps its lane.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 38 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 59 |
| total | 150 |

## Addition, 2026-12-01: entry E17

Entry E17 of the slice S2 gate record in PROGRESS.md proves S2-T39#3 by the lead's receipts, the review binding of decision 0108 item 3 and two APPROVED verdicts by readers of other makers. It moves from the path to proven by receipt. Every other entry keeps its lane.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 37 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 60 |
| total | 150 |

## Addition, 2026-12-01: entry E18

Entry E18 of the slice S2 gate record in PROGRESS.md proves S2-T29#15 by the lead's reading of decision 0088 items 1, 4 and 5, the real sample counts of the full S2 audit of 30 Nov and two APPROVED verdicts by readers of other makers. It moves from the path to proven by receipt. Every other entry keeps its lane.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 36 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 61 |
| total | 150 |

## Addition, 2026-12-01: entry E19

Entry E19 of the slice S2 gate record in PROGRESS.md proves S2-T10#7 and S2-T14#9 by the lead's receipts and two APPROVED verdicts for each box by readers of other makers. Both move from the path to proven by receipt. Every other entry keeps its lane.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 34 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 63 |
| total | 150 |

## Addition, 2026-12-01: entry E20

Entry E20 of the slice S2 gate record in PROGRESS.md proves S2-T06#7 by the lead's receipts and two APPROVED verdicts by readers of other makers. It moves from the path to proven by receipt. Every other entry keeps its lane.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 33 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 64 |
| total | 150 |

## Addition, 2026-12-01: decision 0108 accepted

Decision 0108, accepted by the owner on 2026-12-01, is the authority of the criterion of S2-T39#3, which entry E17 proved by receipt. The entry for S2-T39#3 keeps the lane that the entry E17 addition gave it, and every other entry keeps its lane.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 33 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 64 |
| total | 150 |

## Addition, 2026-12-01: entry E22

Entry E22 of the slice S2 gate record in PROGRESS.md proves S2-T13#10 and S2-T28#22, each by two APPROVED verdicts of readers of other makers on the change that meets its amended words. Both move from the path to proven by receipt. Every other entry keeps its lane.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 31 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 66 |
| total | 150 |

## Addition, 2026-12-01: entry E23

Entry E23 of the slice S2 gate record in PROGRESS.md proves S2-T08#4 by two APPROVED verdicts of readers of other makers on the change and by the lead's real-data coverage reading on merged main. It moves from the path to proven by receipt. Every other entry keeps its lane.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 30 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 67 |
| total | 150 |

## Addition, 2026-12-01: entry E24

Entry E24 of the slice S2 gate record in PROGRESS.md proves S2-T19#3 by two confirmations of readers of other makers on merged main, with the lead's real read of the zone boundary layer and the dated payloads of the other paged layers. It moves from the path to proven by receipt. Every other entry keeps its lane.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 29 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 68 |
| total | 150 |

## Addition, 2026-12-01: entry E25

Entry E25 of the slice S2 gate record in PROGRESS.md proves S2-T49#2 by two confirmations of readers of other makers on the lead's value-free attestations of the kept November snapshot of each register file. It moves from the path to proven by receipt. Every other entry keeps its lane.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 28 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 69 |
| total | 150 |

## Addition, 2026-12-02: entry E26

Entry E26 of the slice S2 gate record in PROGRESS.md proves S2-T20#8 by the approvals of two readers of other makers on the lead's value-free records of the landmark hand list, the measured heights step and the non-skip plants. It moves from the path to proven by receipt. Every other entry keeps its lane.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 27 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 70 |
| total | 150 |

## Addition for S2-T23 criterion 2

The evidence in PROGRESS.md, **S2-T23 criterion 2 at the S2 gate**, moves S2-T23#2 from the path to proven by receipt. The other boxes retain their recorded lanes.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 26 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 71 |
| total | 150 |

## Addition, 2026-12-04: entry E28

Entry E28 of the slice S2 gate record in PROGRESS.md proves S2-T23#4 by the free budgets already recorded, the narrowing record of its three unresolved fields under the owner's decisions of 2026-12-04 item 3, and the approvals of two readers of other makers on the marker-path record-limit round `62a3e815`. It moves from the path to proven by receipt. Every other entry keeps its lane.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 25 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 72 |
| total | 150 |

## Addition, 2026-12-04: entry E29

Entry E29 of the slice S2 gate record in PROGRESS.md proves S2-T25#6 by the joined field comparison for Gravity and the Atlas, the cells record of its five open cells under the observer's decision for the owner of 2026-12-04, 16:47 Qatar, and the approvals of readers of other makers on both halves. It moves from the path to proven by receipt. Every other entry keeps its lane. The table counts entry E28 (S2-T23#4, train S2-71), which merges before this addition.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 24 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 73 |
| total | 150 |

## Addition, 2026-12-05: entry E31

Entry E31 of the slice S2 gate record in PROGRESS.md proves S2-T26#2 by the host evidence of [the S2-T26 box 2 record](S2-T26-2-HOSTS-2026-12-05.md): the one selected export origin is in the allow-list with no redirect host, and the other sources have no reviewed origin. The census holds S2-T26#2 on the path. It moves from the path to proven by receipt. Every other entry keeps its lane. The table is counted from the table of entry E29, the last addition of this file before E31. Entry E30 (pull request 261, S2-T29#16) carries no census table here; its census move follows in its own records step, and nothing is counted for it.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 23 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 74 |
| total | 150 |

## Addition, 2026-12-05: entry E32

Entry E32 of the slice S2 gate record in PROGRESS.md proves S2-T23#1 on the publisher and held-read stage, under decision 0155 item 3 and the owner's A-wide choice, with the version recorded as not stated and the approval of a reader of another maker. It moves from the path to proven by receipt. Every other entry keeps its lane. The table is counted from the table of entry E31, the last addition of this file before E32. Entry E30 (pull request 261, S2-T29#16) carries no census table here; nothing is counted for it. The moved selected stage is not counted as met: it is a criterion of S3-T11 and S3-T06.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 22 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 75 |
| total | 150 |

## Addition, 2026-12-05: entry E33

Entry E33 of the slice S2 gate record in PROGRESS.md proves S2-T25#1 on the Gravity first read of 2026-11-29 and the Atlas records round S2L2-ATLASREC (train S2-82, pull request 266), with the approval of a reader of another maker. It moves from the path to proven by receipt. Every other entry keeps its lane. The table is counted from the table of entry E32, the last addition of this file before E33. The Atlas activation and the live build's read are not counted as met: they stay with S2-T25#10 and the decision 0064 item 22 amendment box.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 21 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 76 |
| total | 150 |

## Addition, 2026-12-05: entry E34

Entry E34 of the slice S2 gate record in PROGRESS.md proves S2-T27#9 (decision 0064 item 24) on the lead's ordinary live build of 2026-12-05 on main `ddd2f03b40403310ea4c7a715f5d203d5c930934`: all 13 citation-only rows have dated, hashed snapshots, and each host came from a reviewed train. It moves from the path to proven by receipt. Every other entry keeps its lane. The table is counted from the table of entry E33, the last addition of this file before E34. The same run's assembly stop is not counted: it stays with S2-T21#1.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 20 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 77 |
| total | 150 |

## Addition, 2026-12-06: census move of entry E30

Entry E30 of the slice S2 gate record in PROGRESS.md, **Addition to the slice S2 gate record — 2026-12-05: entry E30, box S2-T29#16** (pull request 261), proves S2-T29#16 by receipt and ticks it with a dated line in TASKS.md. The census holds S2-T29#16 on the path. The additions for entries E31 and E32 say that E30 carries no census table here and that its census move follows in its own records step; the additions for entries E33 and E34 count from those tables. This addition is that step. S2-T29#16 moves from the path to proven by receipt. Every other entry keeps its lane. The table is counted from the table of entry E34, the last addition of this file before this one. No box is ticked again, and no table above is changed.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 19 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 78 |
| total | 150 |

## Addition, 2026-12-07: entry E37

Entry E37 of the slice S2 gate record in PROGRESS.md proves S2-T24#4 on the offline read of the retained pairs (decision 0158), the comparison input and its run, and the recorded `reconciliation` field of `custodian/publicdata/baci.yaml` (pull request 289). The box moves from the path to proven by receipt. Every other entry keeps its lane. The table below is counted from the table of the census move of entry E30.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 18 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 79 |
| total | 150 |

## Addition, 2026-12-08: entry E38

Entry E38 of the slice S2 gate record in PROGRESS.md proves S2-T26#5 on run 3, attempt a5, of the trade comparison. It ran on main `3b8cd101` (decision 0163, pull request 297), and lane 2's intake passed it. The box moves from the path to proven by receipt. Every other entry keeps its lane. The table below is counted from the table of the addition for entry E37.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 17 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 80 |
| total | 150 |

## Addition, 2026-12-09: entry E39

Entry E39 of the slice S2 gate record in PROGRESS.md proves S2-T26#1 on the fields slice S2 holds only, under decision 0165 point 8, wiring item 4, in the form of decision 0155 item 3, with the approval of one counted reader of a maker other than Anthropic (lead ruling L-4382 items 2 and 7). The box moves from the path to proven by receipt. Every other entry keeps its lane. The table below is counted from the table of the addition for entry E38. The moved parts are not counted as met: the selected-export fields of all four benchmarks and the IMF WEO and ILOSTAT publisher identities are criteria of S7-T25 and S3-T06 (decision 0165 point 8, wiring items 1 to 3).

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 16 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 81 |
| total | 150 |

## Addition, 2026-12-09: entry E40

Entry E40 of the slice S2 gate record in PROGRESS.md proves S2-T26#10 on the World Development Indicators URL and byte bound only, under decision 0167 items 2 and 9, with the approval of one counted reader of a maker other than Anthropic (lead ruling L-4396 item 3; lead ruling L-4382 item 2). The box moves from the path to proven by receipt. Every other entry keeps its lane. The table below is counted from the table of the addition for entry E38. The moved parts are not counted as met: the Comtrade part and the World Development Indicators live-build read are criteria of S3-T06, and the UNCTAD FDI, IMF WEO and ILOSTAT parts are criteria of S7-T25 (decision 0167 items 1 and 3 to 5).

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 15 |
| background (earliest consuming slice named) | 29 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 82 |
| total | 150 |

Correction (rule 38; lead ruling L-4432 item 4; lead ruling L-4434 item 1): the addition for entry E40 says its table is counted from the table of the addition for entry E38; it is counted from the table of the addition for entry E39 (E39: path 16, proven 81; E40: path 15, proven 82). The E40 counts are unchanged, and no earlier line is edited.

## Addition, 2026-12-09: decision 0165 accepted

Decision 0165, accepted by the owner on 2026-12-09 and merged and confirmed on main `b74ef1ff` (pull request 303; lead ruling L-4379 items 1 and 2), sends the World Development Indicators part of S2-T26#3, with gap G8, to the census lane "background (earliest consuming slice named)", with S3 named as the earliest consuming slice (point 1). Decision 0159 items 1 and 3 moved the UNCTAD FDI, IMF WEO and ILOSTAT parts of the same box to S7-T25. No constituent of the box is left to prove in slice S2 (lead ruling L-4433 item 2). For this box the lane of its entry above is superseded by "background (earliest consuming slice S3; dependent: the line "Pre-use boundary (decision 0165 item 2)" of S3-T06, public-source fact bindings), carried under decision 0165 point 1", in the form of the addition for decision 0113. No box is ticked: the box is recorded as moved, not proved (decision 0165 point 1). The moved constituent, G8 and OI-483 are not recorded as closed (decision 0165 point 7). Every other entry keeps its lane. The table below is counted from the table of the addition for entry E40.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 14 |
| background (earliest consuming slice named) | 30 |
| after the final go-live, with the enhancements | 24 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 82 |
| total | 150 |

## Addition, 2026-12-10: decision 0169 accepted

Decision 0169 moves S2-T16#13 and S2-T16#14 from the path to after the final
go-live, with S3-T14 C37 as their first consumer. Both original criteria stay
unticked; this is a timing placement, not proof or gate credit. Every other
entry keeps its lane. This table is counted from the addition for decision
0165 above.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 12 |
| background (earliest consuming slice named) | 30 |
| after the final go-live, with the enhancements | 26 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 82 |
| total | 150 |

## Addition, 2026-12-10: entry E41

Entry E41 of the slice S2 gate record in PROGRESS.md proves S2-T35#1 for its slice S2 part only, the eleven cases of `custodian/data_tests/restricted_cases.py` with owner `S2-T35` and status `ready`, with the approval of one counted reader of a maker other than Anthropic (the lead's record of 2026-12-10). The box moves from the path to proven by receipt. Every other entry keeps its lane. The table below is counted from the table of the addition for decision 0169 accepted. The moved cases are not counted as met: the card C12 part, case `C12-MTH-46`, is a criterion of S6-T13, and the case `H2` moved after go-live by decision 0153 items 1 and 2, where it keeps failing.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 11 |
| background (earliest consuming slice named) | 30 |
| after the final go-live, with the enhancements | 26 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 83 |
| total | 150 |

## Addition, 2026-12-11: entry E42

Entry E42 of the slice S2 gate record in PROGRESS.md proves S2-T29#19 on its World Development Indicators part, met on its capture receipt, with decision 0166 items 2(a) and 2(b) recorded and the lead's written confirmation of 11 Dec at 01:28 (decision 0172 item 4). The box moves from the path to proven by receipt. Every other entry keeps its lane. The table below is counted from the table of entry E41. The carried parts are carried, never proven: the Tawteen supplier part is a criterion of S7-T09 (decision 0172 item 1), the private-school directory part is a criterion of S7-T24 (decision 0172 item 2), and the IMF WEO and ILOSTAT parts are carried to S7-T25 (decision 0166 item 1).

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 10 |
| background (earliest consuming slice named) | 30 |
| after the final go-live, with the enhancements | 26 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 84 |
| total | 150 |

## Addition, 2026-12-11: entry E43

Entry E43 of the slice S2 gate record in PROGRESS.md proves S2-T25#10, the box of decision 0064 item 22: the URL and byte bound of Gravity and of the Atlas of complexity are confirmed from the publisher's metadata with no bound invented, and the final live build, run BPMAIN-ACQ30, reads both. The box moves from the path to proven by receipt. Every other entry keeps its lane. The table below is counted from the table of entry E42.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 9 |
| background (earliest consuming slice named) | 30 |
| after the final go-live, with the enhancements | 26 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 85 |
| total | 150 |

## Addition, 2026-12-12: entry E44

Entry E44 of the slice S2 gate record in PROGRESS.md proves S2-T06#4: the places build of the final live build, run BPMAIN-ACQ32, recorded the candidate data check of PUB-57, and one candidate passes all five checks; under PUB-58 and PUB-59 no flagship is chosen in S2, and OI-497 holds the later choice. The box moves from the path to proven by receipt. Every other entry keeps its lane. The table below is counted from the table of entry E43.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 8 |
| background (earliest consuming slice named) | 30 |
| after the final go-live, with the enhancements | 26 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 86 |
| total | 150 |

## Addition, 2026-12-12: entry E45

Entry E45 of the slice S2 gate record in PROGRESS.md proves S2-T19#1: run BPMAIN-ACQ32, the final live build, accounts for all 78 ruled keys (76 PASS cells carry receipt hashes and retrieval times; the two keys no ordinary run dates, `tenders_pub` and `gis_imagery_history`, carry their registered SKIP reasons and records-only statements), and one counted reader of another maker approved the filled entry. The box moves from the path to proven by receipt. Every other entry keeps its lane. The table below counts from the table of entry E44.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 7 |
| background (earliest consuming slice named) | 30 |
| after the final go-live, with the enhancements | 26 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 87 |
| total | 150 |

## Addition, 2026-12-12: entry E35

Entry E35 of the slice S2 gate record in PROGRESS.md proves S2-T21#1 on its S2 constituents under decision 0154 item 2: run BPMAIN-ACQ32, the final live build, selects every visitor-readable registry row or records its technical absence reason, its 12 `ref_*` citation pages are selected with their receipts, and one counted reader of another maker approved the filled entry. The box moves from the path to proven by receipt. Its display constituent is carried to S3-T24 by decision 0154 item 1 and is not proven here. Every other entry keeps its lane. The table below is counted from the table of entry E45.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 6 |
| background (earliest consuming slice named) | 30 |
| after the final go-live, with the enhancements | 26 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 88 |
| total | 150 |

## Addition, 2026-12-12: entry E46

Entry E46 of the slice S2 gate record in PROGRESS.md proves S2-T06#9 (decision 0064 item 27): run BPMAIN-ACQ32, the final live build, is the finished live run of part B, its places keys fetched with their receipts and its places outputs built on the task's merged builders, and one counted reader of another maker approved the filled kit. The box moves from the path to proven by receipt. It ticks none of S2-T06's boxes 1 to 8; the proofs of the precondition that are not words of the box stay with OI-218 and OI-302, carried to S3-T11 by decision 0146. Every other entry keeps its lane. The table below is counted from the table of entry E35.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 5 |
| background (earliest consuming slice named) | 30 |
| after the final go-live, with the enhancements | 26 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 89 |
| total | 150 |

## Addition, 2026-12-12: entry E47

Entry E47 of the slice S2 gate record in PROGRESS.md proves S2-T06#5 ("all flagship checks pass"), read under L-4618 item 2 (A5) as L-4821 item 1 reads box 5: on the recorded PUB-57 check of run BPMAIN-ACQ32, the candidate `building:7` is true on all five checks with the provider given, and its two counts meet the PUB-57 thresholds; two counted readers of two makers other than the builders approved it. No flagship is chosen in S2 (PUB-58, PUB-59), and the choice follows the slice S5 survival report. The box moves from the path to proven by receipt. Every other entry keeps its lane. The table below is counted from the table of entry E46.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 4 |
| background (earliest consuming slice named) | 30 |
| after the final go-live, with the enhancements | 26 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 90 |
| total | 150 |

## Addition, 2026-12-12: entry E48

Entry E48 of the slice S2 gate record in PROGRESS.md proves S2-T10#1 to S2-T10#4: every item of the slice is closed by a fix or by a REV-42 line, or carried by a named decision under decision 0098 items 3 to 8, decisions 0079 item 3, 0085 item 2, 0153 item 9, 0154 item 7 and 0155 item 7, decision 0146 or decision 0178 with its condition met; every closure is bound to its counted reader in the closing-review binding sections: the three sections **S2-T10 closing-review bindings for gate entry E48** (parts 1 to 3) already on main at the entry's base, part 4 (**S2-T10 closing-review bindings for gate entry E48, part 4: OI-498**) added by the change that adds the entry, and the records section **S2-T10 records: B6 to B8, B11 and OI-286**; OI-498 is closed by its merged fix; and one counted reader of a maker other than Anthropic approved the entry. The four boxes move from the path to proven by receipt. Every other entry keeps its lane. The table below counts from the table of entry E47.

| Lane | Boxes after this addition |
|---|---|
| path (needed by S3 or by a box S3 needs) | 0 |
| background (earliest consuming slice named) | 30 |
| after the final go-live, with the enhancements | 26 |
| open: proof still owed before any placement | 0 |
| proven by receipt | 94 |
| total | 150 |
