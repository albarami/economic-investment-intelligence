# Decision 0150: Atlas source measures in one finished measure

| | |
|---|---|
| Status | Accepted, 2026-12-03, option B, by the advisor and the observer under the owner's delegation of 2026-12-02 (the observer's written disposition of 2026-12-03, 05:35 Doha); options A and C are not taken; acceptance authorises only the later documents change to document 03 named in **Consequences**; Atlas stays inactive (`confirmed: false` and `publisher_mapping: pending` remain), `global_market_share` stays withheld until a unit reading exists, and the C46 comparator gap stays open; a reader of another maker approved the proposal on 2026-12-03; proposed 2026-12-03 |
| Date | 2026-12-03 |
| Owner | The owner |
| Amends | Nothing until accepted. Every option would amend document 03 section "Gravity and Atlas columns and source chain (S2-T25)". Option A would clarify the source-column binding in the release-table rows `pub_atlas_country_product_year` and `pub_atlas_country_partner_product_year`; option B would add measure identity to their grains and keys; option C would replace those rows with source-measure-specific table rows. |
| Purpose | Propose how source measure columns enter `finished_measure`, without choosing a publisher measure by its header name or activating Atlas. |
| Read first | Document 03, the Atlas release-table rows and "Gravity and Atlas columns and source chain (S2-T25)"; decision 0040 items 3 and 4 and its `atlas_complexity` row; document 07 rows C30 and C46; TASKS.md S2-T25 and S2-T26; document 04 "Atlas pending identity and coverage (S2-T25)"; `custodian/publicdata/atlas.yaml`; `custodian/publicdata/review/trade_publisher_readings.yaml`, source `atlas_complexity` |

## Context

Document 03, **Gravity and Atlas columns and source chain (S2-T25)**, says:

> Atlas country-product rows hold `source_version`, `grain`, `year`, `country_code`, `product_code`, `finished_measure`, `measure_unit`, `measure_status`, `hs_revision`, `hs_detail`, `source_id` and `member_sha256`.

It continues:

> Atlas country-partner-product rows hold `reporter_code` and `partner_code` in place of `country_code`, with the same measure and lineage columns.

The release-table rows key `pub_atlas_country_product_year` by source version,
HS revision, year, country and product, and
`pub_atlas_country_partner_product_year` by source version, HS revision, year,
reporter, partner and product. Neither key names a source measure. The quoted
column contract has one `finished_measure` but does not say which source
column supplies it.

In `custodian/publicdata/atlas.yaml`, `first_read_files[*].grain` and
`first_read_files[*].observed_header` record these source measure columns:

- `country_product_year`: `export_value`, `import_value`, `global_market_share`.
- `country_partner_product_year`: `export_value`, `import_value`.

The publisher reading in
`custodian/publicdata/review/trade_publisher_readings.yaml`,
`sources.atlas_complexity.facts.export_value_unit` and `import_value_unit`,
quotes "Export value in current USD" and "Import value in current USD".
There is no unit reading there for `global_market_share`. These are header
and unit observations, not an activated mapping: `atlas.yaml` has an empty
`measures` configuration, `publisher_mapping: pending`, `confirmed: false`
and `bound_origin: pending`.

The document 03 release-table rows say "no live source activated, decision
0040 items 3 and 4". Document 04, **Atlas pending identity and coverage
(S2-T25)**, retains `atlas_metadata_unconfirmed` and `commit_allowed: false`;
the publisher reading sets `sources.atlas_complexity.activation: false`.
TASKS.md S2-T25 still owes the release-table contract in box 1 and "HS
revision, country keys, units and missing coverage recorded without inferred
detail" in box 6. This proposal is evidence towards that work, not its closure.

## Consumers

- **The release tables.** The document 03 quotations in Context bind both
  `pub_atlas_country_product_year` and
  `pub_atlas_country_partner_product_year`. Their use cells say "S2-T26
  receives the separate series". They require `finished_measure`, unit,
  status and lineage, but select no source measure column. Their current keys
  cannot distinguish source measures at otherwise identical dimensions.
- **Decision 0040 item 3 and its `atlas_complexity` row.** Item 3 says
  "Use BACI and Comtrade first for exports/partners, Gravity and Atlas next
  for models, then benchmarks" and "Atlas uses finished downloads only,
  never a rebuild." The row's intended use is "Finished files only,
  product/country relatedness comparison and RCA". Neither specifies
  `export_value`, `import_value` or `global_market_share`. Export values are
  a candidate input for the RCA use, not a mandated Atlas formula or a
  finished relatedness measure; the C46 review below must determine suitability.
- **Decision 0040 item 4 with S2-T26.** Item 4 says "Compare the portal's own
  import tables, Comtrade reporter and partner-mirror series and BACI" and
  "Never merge them into a single figure." TASKS.md S2-T26 asks for "portal
  imports, Comtrade reporter/mirror and BACI compared by partner/year with
  each published figure separate, gap and known causes recorded, unknowns
  explicit". Neither mandates an Atlas measure, including `import_value`.
  Receiving separate Atlas series in document 03 does not add Atlas to that
  comparison requirement.
- **Document 07 C30, S6-T27.** "Audit portal imports/trade/certificates and
  Comtrade/BACI/finished Atlas histories independently." It also says
  "Confirm real history length, frequency, product classification and
  release-table binding before closed-list admission." This needs finished
  histories with an explicit binding, but names no particular source column.
  Export and import histories are candidates for that audit, not admissions
  granted by this proposal.
- **Document 07 C46, S7-T22.** "Comtrade/BACI product-country relationships
  and RCA, finished Atlas complexity/relatedness comparator and Gravity
  covariates where compatible." Its prior requirement is "First specify and
  review exact RCA/relatedness formula, denominator, HS-version mapping and
  missing-cell refusal." No pinned measure header carries the required
  complexity/relatedness comparator. None of `export_value`, `import_value`
  or `global_market_share` may be relabelled as that comparator. The quoted
  prior requirement comes first; this record does not settle it or claim
  any option supplies the missing comparator.

## Options

### Option A: one configured source column per release table

Propose `export_value` for both release tables, configured explicitly rather
than selected by position or header discovery. This is a proposed narrow
choice for decision 0040's RCA/model use, subject to C46's prior formula and
mapping review; no cited consumer mandates this choice. Imports are not
required by decision 0040 item 4's Atlas-free comparison, and C30 does not
select a measure. Those limits are the reasons to consider export-only,
not evidence that the other columns are redundant.

Amend document 03's section to state the binding and the release-table rows
to identify the export-only series. Existing dimensional keys stay. Each
row retains `finished_measure`, `measure_unit`, `measure_status` and lineage.
`import_value` and `global_market_share` are not released. The release-table
consumer receives only export histories; item 3 gets a candidate model input;
item 4/S2-T26's mandated comparison is unchanged; C30 can audit only those
export histories; C46 still lacks its comparator and awaits its prior review.
This loses import histories and any later unit-qualified market-share series
from these releases. If C30's binding review or C46's specification needs an
omitted measure, that requirement must be resolved by another contract change
before use; option A does not silently satisfy it.

### Option B: one release row per source measure column (recommended)

Add `measure_key` to both release-table grains, keys and column lists. Its
proposed closed configured tokens are the source column names:
`export_value`, `import_value` and, for `country_product_year` only,
`global_market_share`. These are proposed tokens, not entries already present
in the empty `measures` configuration. Each eligible source column supplies
its own row's `finished_measure`, `measure_unit` and `measure_status`, with
the existing dimensional and lineage fields retained. A column lacking a unit
reading has no released row until that reading exists.

Amend document 03's section and both release-table rows to state that mapping,
the token scope by grain and the unit gate. The release-table consumer can
identify export and import series separately; item 3 retains candidate model
inputs without declaring an RCA formula; item 4/S2-T26's mandated comparison
is unchanged; C30 can audit separately identified export and import histories;
C46 still lacks the comparator and awaits its prior review. Market share
remains withheld under Limits. This adds measure identity and separate rows,
with no averaging, conversion or substitution among columns. It preserves
unit-qualified histories that option A omits, while requiring consumers to
select `measure_key` explicitly.

### Option C: one release table per source measure

Replace each existing Atlas release-table row with measure-specific rows:
`pub_atlas_country_product_year_export_value`,
`pub_atlas_country_product_year_import_value`,
`pub_atlas_country_product_year_global_market_share`,
`pub_atlas_country_partner_product_year_export_value` and
`pub_atlas_country_partner_product_year_import_value`. These are proposed
contract names, not existing tables. The market-share table remains unreleased
until its unit reading exists.

Amend document 03's section to bind each table to its named source column,
retaining each original dimensional key and the measure, unit, status and
lineage columns. Replace the original release-table rows rather than treating
their names as ambiguous aliases. The release-table consumer and C30 receive
separate unit-qualified export and import histories through new bindings;
item 3 retains the same candidate model inputs as option B; item 4/S2-T26's
mandated comparison is unchanged; C46 still lacks its comparator and awaits
its prior review. This adds table contracts and requires the C30 binding audit
to use their names. It loses the existing table-name bindings, but drops no
unit-qualified source column and adds no derived comparator.

## Limits whichever option is chosen

Document 03 says "Units and the HS revision come from configuration. No
concordance is inferred." `global_market_share` has no unit reading in the
committed Atlas publisher reading: a column without a unit reading is not
released until one exists. Its name supplies neither a unit nor permission
to treat it as complexity or relatedness.

`atlas.yaml` leaves `hs_revision` unset. A header name does not fill that
configuration or infer a concordance. Document 03 says "A narrower year
selection records the excluded years; it does not fill them." Document 04's
**Atlas pending identity and coverage (S2-T25)** retains that coverage limit.
The publisher reading's `sources.atlas_complexity.pending` says the publisher
dictionaries state no rule for missing coverage; missing country, product or
year rows and empty values are not recorded and not inferred. Missing
coverage must be recorded, never filled; no option invents a missingness rule.
All other decimal, status and source-chain requirements of document 03 stay.

## Recommendation

Option B is proposed. The document 03 contract retains a single
`finished_measure` per row while gaining the identity needed to distinguish
source columns. C30's explicit release-table-binding audit can identify each
unit-qualified history without option A's export-only restriction. Decision
0040 item 3's model use remains possible without claiming that exports alone
meet C46, whose prior review and absent comparator stay explicit. Unlike
option C, this keeps the existing release-table names that document 03 binds
to S2-T26. These are contract-design reasons, not a publisher requirement or
a decision taken by this record.

## Consequences

Acceptance would authorize a later documents change amending document 03's
**Gravity and Atlas columns and source chain (S2-T25)** section and the
release-table rows as the chosen option specifies. The reader and its tests
would then be built to that contract under S2-T25. No document 03 text,
configuration, registry, code or test changes in this proposal.

No acceptance box is ticked and no source is activated. `confirmed: false`
and `publisher_mapping: pending` remain until their own checks pass, alongside
the inactive anchors in Context. The owner chooses; this record decides
nothing.

## Sources and limits

The independent input reading, **Source columns**, **Mandated measures**,
**HS revision and coverage**, **Activation** and **Unresolved**, supplied the
question and citations. Each carried citation was checked against the named
repository anchor above: document 03's release-table rows and column section;
decision 0040 items 3 and 4 and its `atlas_complexity` row; document 07 rows C30
and C46; TASKS.md S2-T25 and S2-T26; document 04's Atlas pending section; and
the named Atlas configuration and publisher-reading keys. Options and the
recommendation are proposals derived from those contracts, not observations
of source values. No source figure, count or year range is reproduced here.
