# S2-T21 box 1 — production credit trace

Inspected base: `fea8b6a085051274e62d48872e3a365e188973a2`.
Builder: principal data-lineage and product engineer (OpenAI Codex).
Self-review lens: strict-reviewer; no independent approval is claimed.

## Criterion and boundary

The criterion inventory remains `TASKS.md`, **S2-T21**, first acceptance
checkbox, with the existing census at
`docs/gate/S2-BOX-CENSUS-2026-11-30.md`, **S2-T21**. This note is a consumer
trace of the handoff's seven GIS sources and ten collected families, plus the
three parent-writer dispositions supplied with that handoff. It is not a new
source inventory or proof of all registry coverage. The registry remains
`custodian/publicdata/sources.yaml`. Family notation below means each retained
registry entry with that `source_id`, using its actual `entry.key`; it is not
a new literal key or permission to substitute the parent for a child.

Requirements: `docs/03_DATA_CONTRACTS.md`, **DAT-85**, **DAT-105**, **DAT-106**
and the **source_registry** row; `docs/09_AI_ASSISTANT.md`, **6. Catalogue binding and the validator**
and **AI-33**. The implementation plan names S2-T21 as a dependency under
**S2-T23** and **S2-T24**, not as a separately specified task; TASKS.md owns
the full criterion. Terms metadata is not evidence that a visitor sees a credit.

## Consumer evidence and missing calls

All `none` entries below share this directly inspected negative witness:
`web/src/main.tsx:12` mounts `App`; `web/src/app/App.tsx:2` returns only an
empty `main`. The sole catalogue component is `foundation_note`, with no props,
at `product/assistant/catalogue/components.yaml:3`. The API factory
`product/src/eii_product/api/app.py:22` registers tiles, structured addresses
and imagery only. Searches for `credit`, `attribution`, `publisher`, `licence`
and `source_registry` covered `product/src/eii_product/api/` and `web/src/`;
both web source files and all API modules were inspected. No non-imagery
visitor credit renderer or general released-source credit reader exists there.

In the table, **render credit** is a missing operation, not an existing
function: a fixed product read must resolve the named release table's own
lineage to its released source metadata, then an application-owned component
mounted by `App` must render publisher, licence basis and `terms_read_on`,
with the publisher's terms. Retrieval date must not replace terms-read date.
This operation must use each contributing source key, not an arbitrary receipt.

| Source key / existing family selector | Release table | Visitor consumer showing credit | Exact missing call and HEAD evidence |
|---|---|---|---|
| `gis_address` | `pub_address_point` | none | Mount a structured-address result credit in `web/src/app/App.tsx:2`, render credit from the selected address source, and supply its actual terms date. Base observation (`46aebfd8`; see **S2-T21 terms handoff follow-up**): `StoredAddressSearch.search`, `product/src/eii_product/api/address_search.py:194`, accepts publisher/basis/terms words but excludes `terms_read_on`; `AddressRow` defaults that date to `pending` at :70; `structured` returns JSON at :238, not a rendered credit. Writer binding: `custodian/src/eii_custodian/publicdata/assembly_layers.py:75` and :115. |
| `gis_parcels` | `pub_parcel` | none | Read this table's lineage and render credit in the mounted source component; parser/table binding at `custodian/src/eii_custodian/publicdata/assembly_layers.py:79`, write at :115. No reader for this table is registered by `product/src/eii_product/api/app.py:22`; missing mounted consumer at `web/src/app/App.tsx:2`. |
| `gis_zoning` | `pub_zoning` | none | Read this table's lineage and render credit; binding at `custodian/src/eii_custodian/publicdata/assembly_layers.py:80`, write at :115; missing mounted consumer at `web/src/app/App.tsx:2`. |
| `gis_rail` | `pub_rail_plan` | none | Read this table's lineage and render credit; binding at `custodian/src/eii_custodian/publicdata/assembly_layers.py:81`, write at :115; missing mounted consumer at `web/src/app/App.tsx:2`. |
| `gis_phcc` | `pub_health_centre` | none | Read this table's lineage and render credit; binding at `custodian/src/eii_custodian/publicdata/assembly_layers.py:82`, write at :115; missing mounted consumer at `web/src/app/App.tsx:2`. |
| `gis_poi_comm` | `pub_poi_comm` | none | Read this table's lineage and render credit; binding at `custodian/src/eii_custodian/publicdata/assembly_layers.py:90`, write at :115; missing mounted consumer at `web/src/app/App.tsx:2`. |
| `gis_land_price` | `pub_land_price` | none | Read this table's lineage and render credit; actual table call at `custodian/src/eii_custodian/publicdata/assembly_layers.py:127`; missing mounted consumer at `web/src/app/App.tsx:2`. |
| `completions_ext` family entries | `pub_completions_ext` | none | Read each contributing cell's `source_key` and render credit; family membership at `custodian/tests/test_s2_t19_family_tables.py:268`, key/receipt binding at :307; production parser at `custodian/src/eii_custodian/publicdata/assembly_layers.py:179`, writer at :243; missing mounted consumer at `web/src/app/App.tsx:2`. |
| `coverage_ext` family entries | `pub_coverage_ext` | none | Read each contributing cell's `source_key` and render credit; membership at `custodian/tests/test_s2_t19_family_tables.py:269`, binding at :307; production writer `custodian/src/eii_custodian/publicdata/assembly_layers.py:243`; missing mounted consumer at `web/src/app/App.tsx:2`. |
| `fdi_stats` family entries | `pub_fdi_stats` | none | Read each contributing cell's `source_key` and render credit; membership at `custodian/tests/test_s2_t19_family_tables.py:270`, binding at :307; production writer `custodian/src/eii_custodian/publicdata/assembly_layers.py:243`; missing mounted consumer at `web/src/app/App.tsx:2`. |
| `hotel_ext` family entries | `pub_hotel_ext` | none | Read each contributing cell's `source_key` and render credit; membership at `custodian/tests/test_s2_t19_family_tables.py:271`, binding at :307; production writer `custodian/src/eii_custodian/publicdata/assembly_layers.py:243`; missing mounted consumer at `web/src/app/App.tsx:2`. |
| `jobseekers` family entries | `pub_jobseekers` | none | Read each contributing cell's `source_key` and render credit; membership at `custodian/tests/test_s2_t19_family_tables.py:272`, binding at :307; production writer `custodian/src/eii_custodian/publicdata/assembly_layers.py:243`; missing mounted consumer at `web/src/app/App.tsx:2`. |
| `price_ext` family entries | `pub_price_ext` | none | Read each contributing cell's `source_key` and render credit; membership at `custodian/tests/test_s2_t19_family_tables.py:273`, binding at :307; production writer `custodian/src/eii_custodian/publicdata/assembly_layers.py:243`; missing mounted consumer at `web/src/app/App.tsx:2`. |
| `survey_ext` family entries | `pub_survey_ext` | none | Read each contributing cell's `source_key` and render credit; membership at `custodian/tests/test_s2_t19_family_tables.py:274`, binding at :307; production writer `custodian/src/eii_custodian/publicdata/assembly_layers.py:243`; missing mounted consumer at `web/src/app/App.tsx:2`. |
| `talent_ext` family entries | `pub_talent_ext` | none | Read each contributing cell's `source_key` and render credit; membership at `custodian/tests/test_s2_t19_family_tables.py:275`, binding at :307; production writer `custodian/src/eii_custodian/publicdata/assembly_layers.py:243`; missing mounted consumer at `web/src/app/App.tsx:2`. |
| `trade_ext` family entries | `pub_trade_ext` | none | Read each contributing cell's `source_key` and render credit; membership at `custodian/tests/test_s2_t19_family_tables.py:276`, binding at :307; production writer `custodian/src/eii_custodian/publicdata/assembly_layers.py:243`; missing mounted consumer at `web/src/app/App.tsx:2`. |
| `utilities_ext` family entries | `pub_utilities_ext` | none | Read each contributing cell's `source_key` and render credit; membership at `custodian/tests/test_s2_t19_family_tables.py:277`, binding at :307; production writer `custodian/src/eii_custodian/publicdata/assembly_layers.py:243`; missing mounted consumer at `web/src/app/App.tsx:2`. |
| `ntl_blackmarble` parent; selected file children retain their own keys | `pub_night_lights` (parent declaration, not parent-writer proof) | none | Render credit for actual released child keys, not the parent. `custodian/src/eii_custodian/publicdata/grids/build.py:41` names the table; :67 excludes the parent. The frame adapter binds only returned source identities at `custodian/src/eii_custodian/publicdata/assembly_adapters.py:548`. Missing mounted consumer at `web/src/app/App.tsx:2`. |
| `worldpop_qat_agesex` parent; selected file children retain their own keys | `pub_pop_agesex_grid` (parent declaration, not parent-writer proof) | none | Render credit for actual released child keys, not the parent. `custodian/src/eii_custodian/publicdata/grids/build.py:42` names the table; :67 excludes the parent. Frame binding is `custodian/src/eii_custodian/publicdata/assembly_adapters.py:548`; missing mounted consumer at `web/src/app/App.tsx:2`. |
| `places_fsq` parent; writer selects `places_fsq/copy` | `pub_place_fsq` (child writer only) | none | Read the copy child's released lineage/attribution and render credit. `custodian/src/eii_custodian/publicdata/places_fsq/constants.py:6` fixes the child; `Production.fsq` selects it at `custodian/src/eii_custodian/publicdata/assembly_adapters.py:851` and writes its key at :895. Missing mounted consumer at `web/src/app/App.tsx:2`. |

The family table names above come from `family_table_name` at
`custodian/src/eii_custodian/publicdata/singles/families.py:39`; cells carry
source key, publisher and basis at :25 and :32, but no terms date in that
dataclass. Base observation (`46aebfd8`; see **S2-T21 terms handoff follow-up**):
Assembly `record` copies a fixed source-chain field set at
`custodian/src/eii_custodian/publicdata/assembly_adapters.py:184`, also without
terms words/date. The future read therefore must obtain truthful released
terms metadata; neither record alone proves the complete credit is available.

Imagery is the handoff's sole existing credit witness, cited once and excluded
from the table: `credit`, `product/src/eii_product/api/gis_imagery.py:141`,
returns released sources; `product/tests/test_released_imagery.py:25` checks
publisher and :26 checks basis. This is an API/test witness, not evidence of
a mounted browser credit: the empty `App` still applies. No imagery trace is
repeated here.

## Earlier dispositions rechecked

The complete supplied `sl2-card.md`, `S2-T21LIN.d4.RETURN.md` and
`t21-writer-supplement.tsv` were read. Their parent `writer_unproven`
dispositions still hold on inspected paths: parent skips remain at
`custodian/publicdata/sources.yaml:5513`, :5541 and :5569; the slash filter
and exact-copy selector cited above still prevent treating a family parent
as the writer. Earlier invented child controls are retained evidence only;
they were not rerun and establish no real-cache coverage here.

The card's sole-component and absent non-imagery display observations still
hold. Its proposed test-only closing job is insufficient: adding a test cannot
make `web/src/app/App.tsx:2` render a credit. The change at this HEAD relative
to the card's main baseline is lineage evidence in
`custodian/tests/test_assembly_layers.py:172` (seven GIS branches, assertions
at :198) and `custodian/tests/test_s2_t19_family_tables.py:282` (ten families,
assertions at :307). The change covers those two base test files,
`custodian/tests/test_assembly_layers.py` and
`custodian/tests/test_s2_t19_family_tables.py`, and this note,
`docs/gate/S2-T21-1-CREDIT-TRACE.md`. There is no production display change to cite.

## Remaining change and limits

The remaining change is **production integration of released source credits**,
not a licence gate or another inventory: implement a fixed released-lineage
credit read under `product/src/eii_product/api/`, register it in
`product/src/eii_product/api/app.py`, and mount an application-owned renderer
from `web/src/app/App.tsx`, with a closed catalogue entry where assistant
selection is used (`product/assistant/catalogue/components.yaml`). Preserve
each source's publisher, basis, publisher words and terms-read date through
that path, including the missing address terms date. Add the subsequent
release-to-visible-credit proof using the existing lineage tests as inputs.
Base observation (`46aebfd8`; see **S2-T21 terms handoff follow-up**):
The current `source_registry` contract holds publisher words/date in document
04, rather than separate released terms-word/date columns; any required
release-contract change belongs in that integration, not an invented runtime
field or a product read of the custodian registry.
These are proposed edit locations, not existing function names or code written
by this records job.

This identifies the display work needed for the traced handoff; it cannot by
itself certify the entire box. Full closure additionally needs the existing
criterion inventory reconciled against the actual selected release, technical
absences retained with their reasons, and visitor-rendered evidence for every
retained source. Selected-release and real-cache confirmation is **LEAD-ONLY**.
No real cache, acquisition, network, activation, seat integration, approval,
box tick, or whole-product display was exercised or established here.

Skills applied: project-orientation reused the exhibits and candidate lineage;
task-standards fixed the engineer and reviewer lenses; sanad-provenance tied
claims to HEAD code locations; spec-to-code-compliance equivalent compared
the criterion with actual readers/renderers (the separate slash-command
workflow is unavailable); verification-before-completion equivalent records
the required actual exits in the return; strict-reviewer rejected API metadata
as browser-display proof; muhasabah-gate retained the coverage and closure
limits. No code or tests changed, so no TDD or guard plant is applicable.


## S2-T21 terms handoff follow-up

The S2 assembly handoff now preserves `terms_words` and `terms_read_on` from
each selected source's own verified receipt in `Production.record`'s
`source_chain` for source-bearing phase records, including
`gis_property_singles.json`. The frozen `draw.json` and `draw_values.json`
envelopes keep their historical source-chain field set without the terms
fields; `draw_review_values.json` also stays byte-identical (L-3753 item 3).
Terms reach the handoff through the phase record rather than a draw envelope;
`Production.table` retains the actual contributing child keys.
The structured-address reader accepts the optional released `terms_read_on`
and validates it before iterating results, including an empty result. Legacy
lineage without that field retains `pending`. Document 03's `source_registry`
row now defines both final-release fields; DAT-85 distinguishes the assembly
handoff from the final-release write owned by S3. These changes update the
missing-field observations above; they provide no final release serialization,
mounted transport integration or visible source credit. S2-T21 box one remains
open; the S3 ownership and selected-release coverage limits above still apply.

## Box 1 constituent map (2026-12-07)

Base: `5db144463ba012f8dca66329b31daea4de5b8e4a`. This section maps each constituent that decision 0154 item 2 keeps in slice S2 to the merged evidence on this base and records an honest state for it. It is a draft for two readers of other makers; it ticks nothing and gives no verdict on the box. Every earlier section of this trace stands as dated.

The box's words, exactly as TASKS.md has them, are shown as a fenced block so that the decision link inside them is text here and no link of this file:

```text
every visitor-readable source is used and shown in full whatever its reuse terms; each source records the publisher's terms in its own words with the date read and the basis of use in document 04; the registry records the stated open licence with `licence_basis: dataset` or portal terms with `portal_terms`, `provider_terms` for a provider's interface used under that provider's own terms (PUB-95 and PUB-97), and every other source with no open licence covering the use has `owner_decision` on the owner's decision for a personal, local project ([decision 0026](docs/decisions/0026-public-sources-used-in-full-locally.md)); no source needs a separate decision record; `busy_besttime` values stay in the uncommitted public cache, never in a test fixture, and the source stays out of the nightly live fetch
```

| Constituent | Placed by decision 0154 | Merged evidence on this base | State | What remains and who owns it |
|---|---|---|---|---|
| D — “shown in full” | Item 1: moved to S3-T24, with render parts in S3-T09, S3-T12 and S3-T14 and the release write in S3-T02. | No evidence is weighed for the display constituent in this entry. | MOVED — not counted here and not recorded as met | The named S3 tasks own their parts; no S2 evidence or display claim is supplied here. |
| U-a — “used ... in full whatever its reuse terms”: release-boundary tests on invented values | Item 2: stays in S2. | `test_every_admitted_registry_slot_reaches_assembly_whatever_terms`, `test_actual_producer_rows_and_terms_survive_through_final_reports`, `test_technical_absence_reaches_final_report_with_exact_reason_and_caveat` and `test_absence_without_caveat_or_based_on_terms_still_fails_the_report`; PROGRESS.md **S2-P10 release-boundary terms proof**. The record expressly limits these tests to invented inputs and denies live-source or complete-release proof. Decision 0059 items 1 and 2 keep pending terms as records and malformed values as refusals. | OPEN | The selected-release evidence required by the constituent is not established by invented tests; the lead owns the confirmation at U-c. |
| U-b — the recorded technical reason of an absence | Item 2: stays in S2. | `assembly_refusal_policy.NAMED_REASONS`, `test_w1_register_word_keeps_exception_and_traceback` and `test_w4_missing_bundle_file_keeps_error_and_build_exit`; PROGRESS.md **S2-T21REGWORD.b2 — closed register refusal words; blocked plant wording**; merge `5db144463ba012f8dca66329b31daea4de5b8e4a`. On an invented missing bundle, the exact `register_bundle_missing` reason survives the direct refusal, staged log and build failure. | EVIDENCE MERGED | Two readers must confirm this narrow absence-reason evidence; it does not establish all-source selected-release coverage. Owner: the S2 gate owner. |
| U-c — every visitor-readable source in the selected release or absent with its technical reason | Item 2: stays in S2; its selected-release and real-cache confirmation is expressly lead-only. | The search over PROGRESS.md and docs/gate found only this trace's **Remaining change and limits**, which marks that confirmation LEAD-ONLY, not a merged confirmation. The lead's read-only reconciliation of 2026-12-07 02:10 in its own shell, exhibit sha256 `41c7d8c10c95dd4a4dcbf9ec7a6a1dc51d6d9b402c0cf30f2148fb400dceef94`, called the repository's `load_registry()` against the cache's reviewed selections, read no payload and did not reverify body hashes; its exit was 0. That run reported 907 registry rows, 869 reviewed selection keys, 867 selected, 24 absent with registry `skip_reason`, and 16 absent with no recorded reason; selection keys with no registry row were `fdi_projects/evidence` and `investqa_pages/evidence` (evidence sidecars). Absent with no recorded reason, grouped by the exhibit's kind: `citation_only` — `ref_min_wage`, `ref_wps_report`, `ref_expansion_method`, `ref_gov_hours`, `ref_friday_closure`, `ref_transit_hours`, `ref_summer_work`, `ref_truck_hours`, `ref_ramadan_public_hours`, `ref_ramadan_private_hours`, `ref_ramadan_transit_hours`, `ref_traffic_index`; `besttime` — `busy_besttime`; `paged_cards` — `tenders_pub`; `https_file` — `atlas_complexity`; `company_web` — `company_web`. | OPEN | Each of the rows absent with no recorded reason needs a selection or a recorded technical reason; none is narrowed here; body verification stays with the assembly at build time. Owner: the lead. |
| T — publisher terms in their own words, date read and basis of use in document 04 | Item 2: stays in S2. | `terms_words_absent_from_pack`, `test_terms_words_other_than_the_marker_are_in_document_04`, `test_terms_words_absent_from_document_04_fail_the_guard` and `test_terms_words_parity_normalises_whitespace_only` compare every non-marker terms string with document 04 after whitespace normalization only. PROGRESS.md **S2-T21G2** records the two venue-key gap closures; **S2-T21G1REC.b1** records the business-register reading; **Train S2-81** and merge `7970183ae6b8fa47c87d7ae4aabfc63cd38a5e57` carry both. No generic tracked comparison of every key's `terms_read_on` and `licence_basis` with document 04 was found. | OPEN | A per-key record or tracked comparison covering terms-read dates and bases, including pending markers, and binding each quotation to its own key. Owner: the lead; the S2 gate owner then presents it to the two readers. |
| L — the four `licence_basis` values and their record binding | Item 2: stays in S2. | `load_registry` and `_entry`; `test_committed_registry_follows_decision_0026`, `test_none_stated_basis_is_refused`, `test_missing_basis_loads_as_pending_and_unknown_basis_refuses`, `test_owner_decision_rejects_an_old_or_empty_record` and `test_dataset_row_rejects_a_decision_record`; PROGRESS.md **Train C: merge record**; merge `4f05fb6407a7b76c993fcf71e37eecb1ab73d5d6`. The base load counts 907 entries: 781 `dataset`, 116 `owner_decision`, five `portal_terms` and five `provider_terms`; none is outside those four. | EVIDENCE MERGED | The two readers must confirm the loader rule and the base counts. Owner: the S2 gate owner. |
| N — “no source needs a separate decision record” | Item 2: stays in S2. | `_entry` requires the common record 0026 for `owner_decision`; a completed basis other than `owner_decision` refuses a non-empty decision record, while the pending basis loads with an empty record or with 0026 (decision 0059). `test_invented_owner_decision_with_record_0026_loads` admits an arbitrary invented source under that common record; `test_dataset_row_rejects_a_decision_record` plants an unnecessary record. PROGRESS.md **Train C: merge record**; merge `4f05fb6407a7b76c993fcf71e37eecb1ab73d5d6`. | EVIDENCE MERGED | The two readers must confirm that this is per-source independence, not merely a renamed allow-list. The readers also confirm the pending case as described. Owner: the S2 gate owner. |
| B-a — `busy_besttime` values stay in the uncommitted public cache | Item 2: stays in S2. | The row has `commit_allowed: false`; `test_cache_path_is_gitignored` and `test_besttime_registry_guards_before_request` cover the ignored cache and refuse a planted committable row before a request. PROGRESS.md **Train C: merge record** and **TST-165, the tasks of the slice**, S2-T16 row; merges `4f05fb6407a7b76c993fcf71e37eecb1ab73d5d6` and `d66d742c3736168560278d717da257fdaa34aac5`. | EVIDENCE MERGED | The two readers must confirm both the ignore rule and the pre-request refusal. Owner: the S2 gate owner. |
| B-b — `busy_besttime` values never occur in a test fixture | Item 2: stays in S2. | `non_python_files_naming_busy`, `test_no_non_python_test_file_names_busy_besttime`, `test_planted_json_naming_busy_besttime_fails_the_scan` and `test_planted_binary_fixture_naming_busy_besttime_fails_the_scan` scan non-Python files under `custodian/tests` as bytes, report a file holding the source id's bytes, and use two plants in a temporary folder for text and binary violations. Python test files and test folders outside `custodian/tests` are outside the scan. PROGRESS.md **Train C: merge record** and **TST-165, the tasks of the slice**, S2-T16 row; merges `4f05fb6407a7b76c993fcf71e37eecb1ab73d5d6` and `d66d742c3736168560278d717da257fdaa34aac5`. `sentinel_hits` returns the names of files whose bytes hold its sentinel. `test_besttime_temporary_cache_sentinel_and_planted_fixture` makes that sentinel from the fixed invented prefix `SYN-busyness-` and a random UUID part, writes it to a temporary public-cache file, runs `git ls-files -z --cached --others --exclude-standard` at the repository root, reads every listed tracked or non-ignored untracked file of every suffix, and asserts no hit; it then adds `planted-fixture.json` holding the sentinel as `busyness_index` and asserts exactly that entry. TST-237 asks for that temporary-cache sentinel test and planted fixture; merge `d66d742c3736168560278d717da257fdaa34aac5` brought the test file to main. The sentinel is an invented value in a temporary folder, not a tracked-file comparison with a real-cache value. This round's tracked-file inventory found 30 files under test or fixture folders holding `busy_besttime`, `besttime` or `busyness`: 24 under `custodian/tests`, three under `product/tests` and three under `scripts/tests`. Every listed file is Python; the non-Python listing and the test-like token-path listing outside those folders were empty. `day_raw` or `week_raw` occurs nine times in `custodian/tests/test_publicdata_besttime_parse.py` and three times in `custodian/tests/test_publicdata_besttime_build.py`. The parse test computes `(day + hour) % 101` under `SYN-venue-a` and `Invented cafe` and writes invented boundary values under that identity; the build test writes invented values into those answers and expects stored figures for `SYN-place-0` and `SYN-place-1`. `busyness_index` occurs four times in the build test as the stored column with those figures, once in `custodian/tests/test_publicdata_besttime_sinks.py` as the sentinel key, once in `custodian/tests/test_assembly_producers.py` as a figure-id suffix with no literal figure, twice in `product/tests/test_catalogue_brief_survivors.py`, once in `product/tests/test_catalogue_fix.py` and three times in `product/tests/test_catalogue_foundations.py` as a metric key with no figure. Every file with a figure key or stored column is in the 30-file inventory. | EVIDENCE MERGED | The two readers must confirm the sentinel test's reach and this inventory. A token-and-key search cannot show a figure copied with neither a key nor the source's name, and no tracked file was compared with a real-cache value; TST-237 sets the sentinel test and planted fixture as the acceptance. Owner: the S2 gate owner. |
| B-c — `busy_besttime` stays out of the nightly live fetch | Item 2: stays in S2. | The row has `nightly_live_fetch: false`; `nightly_blocked` returns the selected names whose matching row has the flag false, and `test_nightly_selection_rejects_the_excluded_sources` asserts that returned tuple. Its tracked callers are test files, and no tracked workflow file names a nightly run. PROGRESS.md **Train C: merge record**; merge `4f05fb6407a7b76c993fcf71e37eecb1ab73d5d6`. The tracked workflows are `.github/workflows/ci.yml`, `.github/workflows/docs.yml`, `.github/workflows/mutation-pilot.yml` and `.github/workflows/sandbox.yml`; their triggers are `pull_request`, `push` and, for the pilot alone, `workflow_dispatch`. The workflow search for `schedule:` or `cron` and the tracked-path search for `cron`, `.timer` or `.service` each found nothing. The tracked command-and-configuration search finds `nightly` only in `pyproject.toml`: the default `not nightly` deselection and the marker description `nightly: not part of the pull-request run`. The three tracked `mark.nightly` hits stand inside strings that tests write into temporary files. `check_workflow_files` admits `ci.yml`, `docs.yml` and `sandbox.yml`, with `mutation-pilot.yml` separately admitted, and reports any other workflow file. `check_no_weakeners` searches the text of the three required workflows for `continue-on-error`, `retry:`, `needs:`, `workflow_dispatch`, `schedule:`, `paths:` and `paths-ignore:`. `check_pilot_workflow` requires exactly `workflow_dispatch` as the pilot trigger. `test_real_files_pass` asserts that validation of the real workflow folder returns no problems. In `test_one_plant_per_rule`, `workflow-files` plants an added `extra.yml` and `no-weakeners` plants `continue-on-error: true`; no tracked test plants `schedule:` itself. `test_unknown_extra_workflow_still_refused` asserts the exact refusal `unexpected workflow files: extra.yml`; `test_pilot_refusals_reach_named_lines` plants `push:` in place of `workflow_dispatch:`. The hosted `ci.yml` suite matrix includes `python-guards` and runs `./eii test --seed` with the selected suite; `scripts/run_tests.py` maps `python-guards` to pytest over `scripts/tests`, so these tests reach the hosted checks. Merge `889e09bbc724b4738ca1b2981bd805dc11ac991f` brought the workflow-rules file to main; PROGRESS.md **S0-T07 — Continuous integration** records that work. On this base no nightly live fetch is configured in the tracked files, so the exclusion has no running path to apply to; what holds it for a later nightly job is the registry flag, the helper with its test, and the workflow guards named here. | EVIDENCE MERGED | The two readers must confirm this disposition and the guards it rests on. It is a statement about tracked files only; a schedule kept outside the repository is not visible from them. The `no-weakeners` plant uses `continue-on-error: true`, and `schedule:` itself is not planted. A later task that adds a nightly job has to apply the helper before any fetch, as TST-52 asks with its planted nightly job. Owner: the S2 gate owner. |
| H — part B, the terms handoff | Item 2: stays in S2. | `Production.record`, `Production.table`, `test_terms_handoff_and_existing_draw_bytes_together`, `test_phase_terms_reach_structured_address_consumer` and `test_stored_terms_date_preserved_even_without_hits`; this trace's **S2-T21 terms handoff follow-up** and PROGRESS.md **Train S2-67 — S2-T21 box 1 part B, terms handoff with frozen draw bytes**; merge `e76d39499feb9d8a4ca81a19b04d51882e57441e`. The ledger records one APPROVED with no finding and one APPROVED with three non-blocking notes, OI-463. | EVIDENCE MERGED | OI-460 and OI-463 remain non-blocking follow-ups owned by the lead through a later S2-T21 round; the two gate readers must still confirm this row. Owner: the S2 gate owner for the read. |

Still owed in slice S2 under decision 0154 item 2:

- The pull request 245 prerequisite is satisfied on this base: `git log --first-parent --format='%H %s' -n 1 e76d39499feb9d8a4ca81a19b04d51882e57441e` prints its train S2-67 subject and `git merge-base --is-ancestor e76d39499feb9d8a4ca81a19b04d51882e57441e HEAD` exits 0. This is the merge fact only.
- The selected-release and real-cache confirmation remains OPEN at U-c and is owned by the lead; the reconciliation recorded there is a count of selection presence that leaves rows without a selection or a recorded reason.
- The gate record entry read clause by clause by two readers of other makers is not yet done. This section is its draft and records no reader verdict.

Open items, with no closure proposed:

- OI-164 — its own `TYPE` field states **PENDING (was OPEN)**; its own **2026-11-15 UPDATE** states **PENDING, not closed**; its own **2026-11-20 UPDATE** states **LEFT OPEN through OI-211**; the **S2 records reconciliation — 2026-11-20** states **CARRIED — GATE HOLD**; and its own **2026-12-01 CARRIED record** states that decision 0146 item 4 carries it to **S3-T11** before the slice S3 gate. These records use different state words and this section chooses none of them; the release-half evidence they leave outstanding bears on U-a and U-c.
- OI-211 — its own `TYPE` field states **OPEN**; its own **2026-11-20 UPDATE** states **LEFT OPEN**; the **S2 records reconciliation — 2026-11-20** states **CARRIED — GATE HOLD**; and its own **2026-12-01 CARRIED record** states that decision 0146 item 4 carries it to **S3-T11** before the slice S3 gate. These records use different state words and this section chooses none of them; its required release-boundary proof for every admitted source and every actual technical absence bears on U-a and U-c.
- OI-460 — **OPEN**, non-blocking: a later S2-T21 round owns the no-read refusal check and the empty-rows assertion cleanup; it bears on H.
- OI-463 — **OPEN**, non-blocking: a later S2-T21 round owns the retained frozen-byte, restoration-comparison and plant-line evidence; it bears on H.
- The search for other rows naming S2-T21 box 1 found no additional currently open row: OI-437 has a later CLOSED record and the register-word plant record has a later RESOLVED record.

Checks of this section:

- Count command: `UV_OFFLINE=1 uv run --locked python -`, with an inline read-only script calling the repository's `load_registry`, counting `licence_basis`, the exact pending literals `terms to be read` and `pending`, and non-empty `skip_reason`; loader path `custodian/src/eii_custodian/publicdata/fetch/registry.py`. It printed 907 entries, the four counts in row L, `outside_four=False`, 41 pending terms-word records, one pending terms date, 41 records pending in either field, and 24 skip reasons; exit 0.
- `python3 scripts/check_docs.py` — exit 0; printed `checked 1545 text files, 210 Markdown files: OK`.
- `python3 scripts/check_tree.py` — exit 0; printed `checked 8 rules: OK`.
- `git grep -n 'non_python_files_naming_busy(' HEAD -- .` — exit 0; `git grep -l -w 'nightly_blocked' HEAD -- .` — exit 0; `git grep -n -i 'nightly' HEAD -- .github` — exit 1, no output.
- Fourth-round inventory commands: `git grep -l -i -E 'busy_besttime|besttime|busyness' HEAD -- ':(glob)**/tests/**' ':(glob)**/fixtures/**' | sed 's/^HEAD://' | sort` — exit 0; `git grep -l -i -E 'busy_besttime|besttime|busyness' HEAD -- ':(glob)**/tests/**' ':(glob)**/fixtures/**' | sed 's/^HEAD://' | awk -F/ '{print $1"/"$2}' | sort | uniq -c` — exit 0; `git grep -l -i -E 'busy_besttime|besttime|busyness' HEAD -- ':(glob)**/tests/**' ':(glob)**/fixtures/**' | grep -v '\.py$'` — exit 1, no output; `git grep -l -i -E 'busy_besttime|besttime|busyness' HEAD -- . | sed 's/^HEAD://' | awk -F/ '{print $1}' | sort | uniq -c` — exit 0; `git grep -l -i -E 'busy_besttime|besttime|busyness' HEAD -- . | sed 's/^HEAD://' | grep -i -E '(^|/)(tests?|fixtures?|testdata)(/|$)|(^|/)test_|\.test\.|\.spec\.' | grep -v -E '/tests/|/fixtures/'` — exit 1, no output; `git grep -c -E 'day_raw|week_raw' HEAD -- ':(glob)**/tests/**' ':(glob)**/fixtures/**' | sed 's/^HEAD://'` — exit 0; `git grep -c 'busyness_index' HEAD -- ':(glob)**/tests/**' ':(glob)**/fixtures/**' | sed 's/^HEAD://'` — exit 0; `git grep -h -o -E '"venue_(id|name)": *"[^"]*"' HEAD -- ':(glob)**/tests/**' ':(glob)**/fixtures/**' | sort | uniq -c` — exit 0; `git grep -n -E 'day_raw|week_raw' HEAD -- custodian/src/eii_custodian/publicdata/busyness/parse.py | sed 's/^HEAD://' | cut -c1-120 | head -n 6` — exit 0; `git grep -n -E 'def (sentinel_hits|test_besttime_temporary_cache_sentinel_and_planted_fixture)|ls-files' HEAD -- custodian/tests/test_publicdata_besttime_sinks.py | sed 's/^HEAD://'` — exit 0.
- Fourth-round configuration commands: `git ls-files .github` — exit 0; `git grep -n -E 'schedule:|cron' HEAD -- .github` — exit 1, no output; `for f in $(git ls-files .github/workflows); do echo "-- $f"; git show HEAD:$f | sed -n '1,8p' | grep -n -E '^on:|^  [a-z_]+:'; done` — exit 0; `git ls-files | grep -i -E 'cron|\.timer$|\.service$'` — exit 1, no output; `git grep -n -i 'nightly' HEAD -- eii scripts/commands pyproject.toml .pre-commit-config.yaml | sed 's/^HEAD://' | cut -c1-140` — exit 0; `git grep -n 'mark.nightly' HEAD -- . | sed 's/^HEAD://' | cut -c1-140` — exit 0; `git grep -n -E 'FORBIDDEN_TOKENS|def check_(workflow_files|no_weakeners|pilot_workflow)|"schedule:"' HEAD -- scripts/tests/ci_workflow_rules.py | sed 's/^HEAD://' | cut -c1-160` — exit 0; `git grep -n -E 'def test_(real_files_pass|one_plant_per_rule|unknown_extra_workflow_still_refused|pilot_refusals_reach_named_lines)' HEAD -- scripts/tests/test_ci_workflows.py | sed 's/^HEAD://'` — exit 0; `git grep -n 'schedule' HEAD -- scripts/tests | sed 's/^HEAD://' | cut -c1-160` — exit 0; `git grep -l -w 'nightly_blocked' HEAD -- custodian scripts core product | sed 's/^HEAD://'` — exit 0; `git grep -n -E 'unittest discover|scripts/tests' HEAD -- .github/workflows | sed 's/^HEAD://' | cut -c1-170 | head -n 8` — exit 0, no output; `git grep -n -E 'eii test|scripts' HEAD -- .github/workflows/ci.yml` — exit 0; `git log --first-parent --diff-filter=A --format='%H %s' -- scripts/tests/ci_workflow_rules.py` — exit 0; `git grep -n 'ci_workflow_rules' HEAD -- PROGRESS.md` — exit 0; `git grep -n -i 'nightly' HEAD -- .github` — exit 1, no output.
- This is a records-only change: no guard or test was added or changed, so red first does not apply.

An earlier draft of this section showed the box's words as a Markdown quotation; the documentation check then failed on the decision link inside them, which is why they are a fenced block. A later draft was corrected after one independent read: the evidence wording of row N was false for the pending basis, and the evidence of rows B-b and B-c covered part of each constituent, so both are OPEN. A fourth round added to rows B-b and B-c the test-file inventory and the configuration disposition that the reader of the third round's delta named as their smallest completing evidence.

What this section does not establish: no box is ticked and no box verdict is given; the moved display constituent is not weighed; the counts in row U-c come from the lead's own shell run; the rounds that wrote this section read no cache, receipt, build log or selected release and made no request, only that run's value-free exhibit; no test suite or test function was run in this round, only the registry count script and the checks named here; and every EVIDENCE MERGED row still waits for the two readers of other makers. The fourth round ran `git` listing and search commands and the two documentation checks only, ran no test, and compared no tracked file with a value of the real cache.
