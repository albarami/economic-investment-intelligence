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
