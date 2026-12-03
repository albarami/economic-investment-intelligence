# S2-T25 box 6 — criterion-by-field records comparison (Gravity and the Atlas)

Records only. This note does not tick S2-T25 box 6.

## 1. Criterion, basis commit, records read

Criterion, verbatim, from TASKS.md, **S2-T25 — Gravity and finished Atlas downloads**:

> HS revision, country keys, units and missing coverage recorded without inferred detail

Basis commit: `46aebfd88caab7b291472c585f534213e0c05174`.

Records read, by stable anchor:

- TASKS.md, **S2-T25 — Gravity and finished Atlas downloads** (the box is unticked).
- [Decision 0150](../decisions/0150-atlas-source-measures-in-one-finished-measure.md), status table and **Limits whichever option is chosen**. It cites decision 0040 items 3 and 4 and the `atlas_complexity` row, document 07 rows C30 and C46, and the Atlas configuration and publisher-reading keys named in its **Read first** row. Those consumers do not state an HS revision, a country scheme, a unit or a missing-coverage rule for this box.
- Document 03, **Gravity and Atlas columns and source chain (S2-T25)** and **Gravity and Atlas table contracts (S2-T25)**.
- Document 04, **Gravity pending identity and coverage (S2-T25)**, **Atlas pending identity and coverage (S2-T25)** and **Publisher metadata readings (S2-P18)**.
- PROGRESS.md, **S2-T25B6.b1 — Atlas dictionary publisher readings**; **Train S2-58 records — 2026-12-02** (the Atlas dictionary row; the box is not ticked); **S2-T25B6Q.b1 — publisher country dictionary Qatar key metadata**; **Train S2-60 records — 2026-12-03** (the Atlas country-key row; the box is not ticked); **S2-T25 measure key records — 2026-12-03** (decision 0150 option B and the measure-binding deadline fix; no box is ticked).
- `custodian/publicdata/gravity.yaml` (keys `hs_revision`, `qatar_key`, `publisher_mapping`, `measures`, member `Countries_V202211.csv` and member `Gravity_V202211.csv`).
- `custodian/publicdata/atlas.yaml` (keys `hs_revision`, `qatar_key`, `measures`, `confirmed`, `first_read_files`).
- `custodian/publicdata/review/trade_publisher_readings.yaml`, sources `cepii_gravity` and `atlas_complexity` (pages, facts, pending).
- `custodian/publicdata/sources.yaml`, registry rows `cepii_gravity` and `atlas_complexity`, key `basis_note`.
- Gravity reader: `eii_custodian.publicdata.gravity.config` (`MEASURE_FIELDS`), `eii_custodian.publicdata.gravity.parse` (constant `HS_DETAIL`), and `custodian/src/eii_custodian/publicdata/gravity/README.md`.
- Atlas reader: `eii_custodian.publicdata.atlas.config` (`Measure.load`, reason `measure_unit`), `eii_custodian.publicdata.atlas.parse` (constant `HS_DETAIL`).
- Tests: `custodian/tests/test_atlas_dictionary_readings.py` (`test_dictionary_facts_quote_the_hs92_dictionary`, `test_missing_coverage_is_recorded_as_not_stated`, `test_qatar_key_quotes_one_dictionary_row`, `test_country_key_leaves_activation_coverage_and_measure_open`); `custodian/tests/test_atlas.py` (`test_source_measure_pending_still_empty`, `test_source_measure_unit_refused`); `custodian/tests/test_gravity.py` (`test_gravity_decimal_limits`, on the invented fixture); `custodian/tests/test_trade_publisher_readings.py` (`test_gravity_documentation_facts_quote_retained_sentences`).

A retained publisher sentence is a `sentences` entry on a readings page, with that page's `body_sha256` and `read_on`. A configuration string with no such sentence is not a publisher quotation.

## 2. Field comparison

Released Gravity measures are the three names in `MEASURE_FIELDS`: `distance` (source column `distw_harmonic`), `gdp_origin` (`gdp_o`) and `gdp_destination` (`gdp_d`), as document 03, **Gravity and Atlas columns and source chain (S2-T25)**, lists them. Released Atlas measure tokens are the closed list in that same section under decision 0150 option B: `export_value` and `import_value` on both grains, and `global_market_share` on the country-product grain only. `atlas.yaml` key `measures` is empty and `confirmed` is false, so no Atlas measure row is configured. The unit cell still accounts for each contract token.

Gravity quotations below are sentences on page `gravity_documentation` in `custodian/publicdata/review/trade_publisher_readings.yaml`, source `cepii_gravity`. That page's url is `https://www.cepii.fr/DATA_DOWNLOAD/gravity/doc/Gravity_documentation.pdf`, `read_on` is `2026-11-29`, and `body_sha256` is `98af30f5d5a76a1cf2aca7fd6c796e69d88314df35caf5095337de7ae0c20b53`. L-3627 item 2 is only the name of who read that page. The locator file does not quote an origin/destination suffix rule or an Appendix A.3 rule inside quotation marks, so this note does not state either as a publisher sentence.

| Source | Field | What is stated, and of what kind | Where the repository records it | State |
|---|---|---|---|---|
| Gravity | HS revision | INFERRED. No sentence on page `gravity_documentation` states an HS revision for the Gravity variables. The page does retain "in the first revision of the SITC product nomenclature", which names a SITC nomenclature, not a Gravity HS revision. `not_applicable` is an inferred reading of that absence. | `gravity.yaml` key `hs_revision` is `not_applicable`. `HS_DETAIL` in `gravity.parse` is "recorded marker; no revision inferred". The gravity README says "No HS revision is inferred." Fact key: none. The readings pending bullet records the absence. | INFERRED |
| Gravity | Country key (scheme and the Qatar row) | RETAINED, fact `country_id_scheme`, sentence "associates each country_id with the corresponding ISO3 country codes". The same page also retains "which combines a country's alphabetic ISO3 code with a number identifying potential territorial transformations of the country". OBSERVED: the Qatar row, country_id QAT and iso3 QAT, in the sealed exhibit `gravity_locators.md`, section "2. Country key", reading time 2026-12-04 01:2x Qatar. APPLICATION: `gravity.yaml` maps `country_id` to `country_code`, `country_id_o` to `origin_code` and `country_id_d` to `destination_code`, and `qatar_key` is `QAT`, while `publisher_mapping` is `pending`. Those maps are not in the retained sentence. | Those keys in `gravity.yaml`. The registry `basis_note` for `cepii_gravity` quotes the documentation page, its hash and its sentences. The pending bullet no longer says that country keys as a whole remain unverified; it still says the Qatar row is observed and is not a publisher sentence. | RETAINED (scheme); OBSERVED (Qatar row); APPLICATION (column maps) |
| Gravity | Units of each released measure | RETAINED. Fact `distance_unit`, sentence "population-weighted average distance between the most populated cities of each country, harmonic mean, in km, bilateral". The same page also retains "All final distance measures are rounded to the nearest km." OBSERVED: the variable list of section 1 gives no unit for `distw_harmonic`, exhibit section "3. Units", same reading time. RETAINED, fact `gdp_unit`, sentence "current thousands US$". The same page also retains "GDP (current thousands US$)" and "gdp: GDP, in current thousands US$ (source WDI / Barbieri), unilateral". | `gravity.yaml` `measures`: `distance` unit `km`; `gdp_origin` and `gdp_destination` unit `current thousands US$`. Document 03, **Gravity and Atlas columns and source chain (S2-T25)**, and the gravity README use those same words. | RETAINED; OBSERVED (variable list gives no unit) |
| Gravity | Missing coverage | RETAINED, fact `missing_country`, sentence "when either the destination or the origin country do not exist, variables are set to missing, and dummy variables allow to easily identify these observations". The same page also retains "Some countries are missing from Geodist and therefore have missing values for the corresponding variables." INFERRED: no retained sentence names a missing-cell token. OBSERVED: in the lead's shell a missing cell is an empty field, exhibit section "4. Missing coverage", same reading time. APPLICATION: document 04, **Gravity pending identity and coverage (S2-T25)**, and the gravity README say missing partners are recorded and are not zeros; `gravity.parse` records `missing_partners` and `missing_cells` "absence is not zero". | The fact above, and that coverage construction. The pending bullet says the publisher does not name a missing-cell token, and still leaves schema, rows, members, year selection, digits and bounds unverified. | RETAINED (missing-country rule); INFERRED (no token); OBSERVED (empty field); APPLICATION (missing partners are not zeros) |
| Atlas | HS revision | RETAINED. Page `atlas_hs92_dictionary`, read 2026-11-29, body SHA-256 `c8cbf90b676b3f9417d265751dde6f8e8c7f698f56ca521f038e5ebd91a331a1`, sentence "Product code using HS 1992". The same sentence is on page `atlas_classification_dictionary`, read 2026-11-29, body SHA-256 `3116dbe1bd202c8d57132174de26e52a454393b0af1a5ca3fcfc2381cc9363b9`. Separate retained histories, not a selected-file revision: page `atlas`, sentences "HS 1992: data available from 1995 onward", "HS 2012: data available from 2012 onward" and "HS 2022: data available from 2022 onward". | Fact `hs_revision`, sentence "Product code using HS 1992", page `atlas_hs92_dictionary`. `atlas.yaml` key `hs_revision` is empty. `atlas.parse` `HS_DETAIL` is "configured revision only; no concordance inferred". | RETAINED (sentence); the column gloss is in section 3 |
| Atlas | Country key (scheme and the Qatar row) | RETAINED on `atlas_hs92_dictionary`: "Augmented version of UN M49 codes." and "Augmented version of ISO 3166-1 alpha-3 codes." The classification dictionary repeats both. The partner sentence on the HS92 dictionary is "Augmented version of UN M49 codes. Values correspond to identical countries as country ID field." That sentence does not name partner keys. RETAINED on `atlas_country_dictionary`, body SHA-256 `e855d6bd3790234bf66cb20b5de0fec179e58d19623a77d652f9e53ac2216ddc`: "country_id,country_iso3_code,country_name,country_name_short,in_rankings,former_country" and "634,QAT,Qatar,Qatar,True,False". | Facts `country_key_numeric`, `country_key_iso3`, `partner_key_identity` and `qatar_country_key`. `atlas.yaml` key `qatar_key` is empty. | RETAINED (those sentences); partner-key binding and the joined Qatar value are in section 3 |
| Atlas | Units of each released measure | RETAINED. "Export value in current USD" and "Import value in current USD" on `atlas_hs92_dictionary`. `global_market_share`: no unit sentence on either dictionary page, and none on page `atlas`. The page `atlas` sentence "Atlas trade values are reported in U.S. dollars (USD)." does not name `global_market_share`. | Facts `export_value_unit` and `import_value_unit`. No `global_market_share` fact. `atlas.yaml` `measures` is empty. `Measure.load` refuses an empty unit with `measure_unit`. Decision 0150 status table: `global_market_share` stays withheld until a unit reading exists. | RETAINED (`export_value`, `import_value`); `global_market_share` not named |
| Atlas | Missing coverage | INFERRED absence, recorded as not stated. No sentence of `atlas_hs92_dictionary` or `atlas_classification_dictionary` states a missing-coverage rule. The pending bullet says the two dictionaries state no rule and that missing country, product or year rows and empty values are not recorded and not inferred. | That pending bullet. `test_missing_coverage_is_recorded_as_not_stated` requires it and requires no fact key containing "coverage". | RECORDED AS NOT STATED |

## 3. Gravity readings, and inferred detail found

L-3627 item 2 names who read the documentation page. The sentences themselves are the readings file.

1. Gravity, HS revision. Page `gravity_documentation` retains "in the first revision of the SITC product nomenclature" and retains no sentence that states an HS revision for the Gravity variables. `gravity.yaml` key `hs_revision`, value `not_applicable`, is an inferred absence. There is no fact for the HS revision.
2. Gravity, country key. Fact `country_id_scheme` quotes "associates each country_id with the corresponding ISO3 country codes". The page also retains "which combines a country's alphabetic ISO3 code with a number identifying potential territorial transformations of the country". The Qatar row is observed in `gravity_locators.md`, section "2. Country key", reading time 2026-12-04 01:2x Qatar: country_id QAT and iso3 QAT. It is not a publisher sentence.
3. Gravity, units. Fact `distance_unit` quotes "population-weighted average distance between the most populated cities of each country, harmonic mean, in km, bilateral". The page also retains "All final distance measures are rounded to the nearest km." The variable list gives no unit for this variable: observed in section "3. Units" of the same exhibit. Fact `gdp_unit` quotes "current thousands US$". The page also retains "GDP (current thousands US$)" and "gdp: GDP, in current thousands US$ (source WDI / Barbieri), unilateral". `gravity.yaml` now uses `current thousands US$` for `gdp_origin` and `gdp_destination`.
4. Gravity, missing coverage. Fact `missing_country` quotes "when either the destination or the origin country do not exist, variables are set to missing, and dummy variables allow to easily identify these observations". The page also retains "Some countries are missing from Geodist and therefore have missing values for the corresponding variables." No retained sentence names a missing-cell token. The empty field is the lead's observation in section "4. Missing coverage" of the same exhibit, not a publisher sentence.

### Inferred detail found

These strings state a revision, scheme, unit, scope, identity or column binding that no retained sentence states word for word. This note does not replace them.

- `gravity.yaml` key `hs_revision`, value `not_applicable`. No sentence on page `gravity_documentation` says that an HS revision is not applicable. The retained SITC sentence does not state a Gravity HS revision.
- `gravity.yaml` key `qatar_key`, value `QAT`, and the column maps `country_id` to `country_code`, `country_id_o` to `origin_code` and `country_id_d` to `destination_code`. Fact `country_id_scheme` quotes "associates each country_id with the corresponding ISO3 country codes". That sentence does not name QAT or those column bindings.
- `atlas_complexity.facts.partner_key_identity.value` is "partner keys name the same countries as the country keys". The retained sentence is "Augmented version of UN M49 codes. Values correspond to identical countries as country ID field." That sentence does not name partner keys or the partner-key column, including document 03's `partner_code`.
- `atlas_complexity.facts.country_key_numeric.value` includes "Growth Lab code" and begins `country_id:`. The retained sentence is only "Augmented version of UN M49 codes." The column name is not in that sentence.
- `atlas_complexity.facts.hs_revision.value` is "HS 1992, product_hs92_code". The retained sentence is "Product code using HS 1992". The column name is not in that sentence. `atlas.yaml` says each observed header describes the held copy and is not a publisher value.
- `atlas_complexity.facts.country_key_iso3.value` begins `country_iso3_code:`. The retained sentence is "Augmented version of ISO 3166-1 alpha-3 codes." The column name is not in that sentence.
- `atlas_complexity.facts.export_value_unit.value` begins `export_value:`. The retained sentence is "Export value in current USD". The column name is not in that sentence.
- `atlas_complexity.facts.import_value_unit.value` begins `import_value:`. The retained sentence is "Import value in current USD". The column name is not in that sentence.
- `atlas_complexity.facts.product_id_scope.value` names the column `product_id`. The retained sentence is "Product IDs are valid only within their classification. The same product IDs are used in different classifications to refer to different products." The column name is not in that sentence.
- `atlas_complexity.facts.qatar_country_key.value` is "Qatar: country_id 634, country_iso3_code QAT". The retained row sentence is "634,QAT,Qatar,Qatar,True,False". That sentence does not name `country_id` or `country_iso3_code`. The header sentence names those columns and does not contain 634 or QAT. The joined binding is not one sentence.
- `atlas_complexity.facts.value_unit.value` is "USD; vintage-specific current/constant mapping pending". The retained sentence is "Atlas trade values are reported in U.S. dollars (USD)." That sentence does not state a vintage-specific current/constant mapping. "Export value in current USD" and "Import value in current USD" do not state it either.
- `atlas_complexity.facts.visitor_access.value` adds "no registration, no key, no paid tier" and "the guestbook is a form of the web interface only, not met on the anonymous API path". The retained sentence is "The Atlas of Economic Complexity is a freely available public resource. Its data and tools are widely used in research, policy analysis, and applied projects. We encourage reuse and adaptation, provided that users cite the Atlas and underlying data sources appropriately." That sentence does not state those access conditions.
- `atlas_complexity.facts.access_statement.value` adds "individual file access not exercised". The retained sentence is "The Atlas of Economic Complexity is a freely available public resource." That sentence does not state that clause.
- `atlas_complexity.facts.citation.value` is "download-specific citation requirements". The retained sentence is "Each downloadable data file includes specific citation requirements." That sentence does not say "download-specific".
- `global_market_share` is named by document 03 and by this note. No sentence on `atlas_hs92_dictionary` or `atlas_classification_dictionary` names it or a unit for it.
- Document 03, **Gravity and Atlas columns and source chain (S2-T25)**, names Atlas column `source_version`. No sentence of the two dictionary pages contains that token.
- The same section names Atlas column `grain`. No sentence of the two dictionary pages contains that token. Dictionary rows in that section also record `grain`, and no dictionary sentence names it.
- The same section names Atlas column `year`. No sentence of the two dictionary pages contains that token.
- The same section names Atlas column `country_code`. No sentence of the two dictionary pages contains that token.
- The same section names Atlas column `product_code`. The retained sentence "Product code using HS 1992" does not name the column token `product_code`.
- The same section names Atlas column `measure_key`. No sentence of the two dictionary pages contains that token.
- The same section names Atlas column `finished_measure`. No sentence of the two dictionary pages contains that token.
- The same section names Atlas column `measure_unit`. No sentence of the two dictionary pages contains that token.
- The same section names Atlas column `measure_status`. No sentence of the two dictionary pages contains that token.
- The same section names Atlas column `hs_revision`. The retained sentence "Product code using HS 1992" does not name the column token `hs_revision`.
- The same section names Atlas column `hs_detail`. No sentence of the two dictionary pages contains that token.
- The same section names Atlas column `source_id`. No sentence of the two dictionary pages contains that token.
- The same section names Atlas column `member_sha256`. No sentence of the two dictionary pages contains that token.
- The same section names Atlas column `reporter_code`. No sentence of the two dictionary pages contains that token.
- The same section names dictionary column `source_name`. No sentence of the two dictionary pages contains that token.
- The same section names dictionary column `source_description`. No sentence of the two dictionary pages contains that token.

Facts compared and not listed above, because a retained sentence states the claim: `licence` ("CC0 1.0"); `legacy_grains`, `legacy_classifications` and `legacy_published_size` (page `atlas_index`); `hs_1992_history`, `hs_2012_history` and `hs_2022_history` (page `atlas`). Those legacy and history sentences are not on the two dictionary pages.

## Claim map

One row for every claim in a section 2 cell, and one row for every numbered item and every bullet of section 3. A row has one kind.

| Claim | Kind | Evidence |
|---|---|---|
| No sentence on page gravity_documentation states an HS revision for the Gravity variables, and not_applicable is an inferred reading of that absence. | INFERRED | The page's sentences are in trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation. None states a Gravity HS revision. The SITC sentence is a different nomenclature. gravity.yaml key hs_revision. |
| The page retains "in the first revision of the SITC product nomenclature". | RETAINED | trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation. Sentence: "in the first revision of the SITC product nomenclature". No fact key. |
| Fact country_id_scheme quotes "associates each country_id with the corresponding ISO3 country codes". | RETAINED | trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact country_id_scheme. Sentence: "associates each country_id with the corresponding ISO3 country codes". |
| The page retains "which combines a country's alphabetic ISO3 code with a number identifying potential territorial transformations of the country". | RETAINED | trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation. Sentence: "which combines a country's alphabetic ISO3 code with a number identifying potential territorial transformations of the country". |
| The Qatar row has country_id QAT and iso3 QAT. | OBSERVED | gravity_locators.md, section "2. Country key", reading time 2026-12-04 01:2x Qatar. Not a publisher sentence. |
| gravity.yaml maps country_id to country_code, country_id_o to origin_code and country_id_d to destination_code, and qatar_key is QAT. | APPLICATION | gravity.yaml keys qatar_key, publisher_mapping, and the member column maps. |
| Fact distance_unit quotes the harmonic-mean sentence that says "in km, bilateral". | RETAINED | trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact distance_unit. Sentence: "population-weighted average distance between the most populated cities of each country, harmonic mean, in km, bilateral". |
| The page retains "All final distance measures are rounded to the nearest km." | RETAINED | trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation. Sentence: "All final distance measures are rounded to the nearest km." |
| The variable list of section 1 gives no unit for distw_harmonic. | OBSERVED | gravity_locators.md, section "3. Units", reading time 2026-12-04 01:2x Qatar. |
| Fact gdp_unit quotes "current thousands US$". | RETAINED | trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact gdp_unit. Sentence: "current thousands US$". |
| The page retains "GDP (current thousands US$)". | RETAINED | trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation. Sentence: "GDP (current thousands US$)". |
| The page retains "gdp: GDP, in current thousands US$ (source WDI / Barbieri), unilateral". | RETAINED | trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation. Sentence: "gdp: GDP, in current thousands US$ (source WDI / Barbieri), unilateral". |
| gravity.yaml uses km and current thousands US$ for the released measures. | APPLICATION | gravity.yaml measures distance, gdp_origin and gdp_destination; the same words in document 03, Gravity and Atlas columns and source chain (S2-T25), and the gravity README. |
| Fact missing_country quotes the sentence that variables are set to missing. | RETAINED | trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact missing_country. Sentence: "when either the destination or the origin country do not exist, variables are set to missing, and dummy variables allow to easily identify these observations". |
| The page retains "Some countries are missing from Geodist and therefore have missing values for the corresponding variables." | RETAINED | trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation. Sentence: "Some countries are missing from Geodist and therefore have missing values for the corresponding variables." |
| No retained sentence names a missing-cell token. | INFERRED | Page gravity_documentation's sentences name no such token. The pending bullet records that absence. |
| A missing cell in the lead's shell is an empty field. | OBSERVED | gravity_locators.md, section "4. Missing coverage", reading time 2026-12-04 01:2x Qatar. |
| Missing partners are recorded and are not zeros. | APPLICATION | Document 04, Gravity pending identity and coverage (S2-T25); gravity README; gravity.parse keys missing_partners and missing_cells "absence is not zero". |
| "Product code using HS 1992" is the retained HS sentence on both dictionary pages. | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, pages atlas_hs92_dictionary and atlas_classification_dictionary, fact hs_revision. Sentence: "Product code using HS 1992". |
| The page atlas retains the three HS year-history sentences, and they are not a selected-file revision. | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas. Sentences: "HS 1992: data available from 1995 onward", "HS 2012: data available from 2012 onward", "HS 2022: data available from 2022 onward". |
| "Augmented version of UN M49 codes." and "Augmented version of ISO 3166-1 alpha-3 codes." are retained. | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, pages atlas_hs92_dictionary and atlas_classification_dictionary. Facts country_key_numeric and country_key_iso3 use the HS92 copies. |
| The country dictionary retains its header sentence and the Qatar row sentence. | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas_country_dictionary. Sentences: "country_id,country_iso3_code,country_name,country_name_short,in_rankings,former_country" and "634,QAT,Qatar,Qatar,True,False". Fact qatar_country_key quotes the row. |
| "Export value in current USD" and "Import value in current USD" are retained. | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas_hs92_dictionary, facts export_value_unit and import_value_unit. |
| global_market_share has no unit sentence on the retained Atlas pages. | INFERRED | Neither dictionary page, nor page atlas, has a sentence that names global_market_share. Decision 0150 withholds it. atlas.yaml measures is empty. |
| The two dictionary pages state no missing-coverage rule. | INFERRED | Their sentences were compared; none states such a rule. The pending bullet records that absence. Test test_missing_coverage_is_recorded_as_not_stated. |
| Section 3 item 1: not_applicable is an inferred absence, and no sentence states a Gravity HS revision. | INFERRED | Same evidence as the HS cell. No fact key. The SITC sentence is the retained row above, and it is not this claim. |
| Section 3 item 2: fact country_id_scheme quotes "associates each country_id with the corresponding ISO3 country codes". | RETAINED | Fact country_id_scheme, page gravity_documentation. The Qatar half of this item is the next row. |
| Section 3 item 2, Qatar half: country_id QAT and iso3 QAT are observed. | OBSERVED | gravity_locators.md, section "2. Country key", reading time 2026-12-04 01:2x Qatar. |
| Section 3 item 3: the km sentence and "current thousands US$" are retained. | RETAINED | Facts distance_unit and gdp_unit, page gravity_documentation. The configuration half is the next row. |
| Section 3 item 3, configuration half: gdp_origin and gdp_destination use current thousands US$. | APPLICATION | gravity.yaml measures. |
| Section 3 item 4: fact missing_country quotes the sentence that variables are set to missing. | RETAINED | Fact missing_country, page gravity_documentation. The token and the empty field are the next two rows. |
| Section 3 item 4, token half: no retained sentence names a missing-cell token. | INFERRED | Page gravity_documentation, as above. |
| Section 3 item 4, empty-field half: the empty field is the lead's observation. | OBSERVED | gravity_locators.md, section "4. Missing coverage", reading time 2026-12-04 01:2x Qatar. |
| hs_revision value not_applicable is not a publisher sentence. | INFERRED | Section 3 bullet. gravity.yaml key hs_revision. No sentence says not_applicable. |
| qatar_key QAT and the three column maps are not in the country_id sentence. | INFERRED | Section 3 bullet. Sentence of fact country_id_scheme does not name QAT or those bindings. The QAT characters themselves are the observed row above. |
| partner_key_identity says partner keys name the same countries as the country keys. | INFERRED | Section 3 bullet. Sentence: "Augmented version of UN M49 codes. Values correspond to identical countries as country ID field." It does not name partner keys or partner_code. |
| country_key_numeric adds "Growth Lab code" and country_id:. | INFERRED | Section 3 bullet. Sentence: "Augmented version of UN M49 codes." |
| hs_revision fact value adds product_hs92_code. | INFERRED | Section 3 bullet. Sentence: "Product code using HS 1992". |
| country_key_iso3 begins country_iso3_code:. | INFERRED | Section 3 bullet. Sentence: "Augmented version of ISO 3166-1 alpha-3 codes." |
| export_value_unit begins export_value:. | INFERRED | Section 3 bullet. Sentence: "Export value in current USD". |
| import_value_unit begins import_value:. | INFERRED | Section 3 bullet. Sentence: "Import value in current USD". |
| product_id_scope names the column product_id. | INFERRED | Section 3 bullet. The product-IDs sentence does not name that column. |
| qatar_country_key joins the header and the row into one value. | INFERRED | Section 3 bullet. Neither sentence alone states "country_id 634" or "country_iso3_code QAT". |
| value_unit adds a vintage-specific current/constant mapping. | INFERRED | Section 3 bullet. Sentence: "Atlas trade values are reported in U.S. dollars (USD)." |
| visitor_access adds registration, key, tier and guestbook conditions. | INFERRED | Section 3 bullet. The free-resource sentence does not state those conditions. |
| access_statement adds "individual file access not exercised". | INFERRED | Section 3 bullet. Sentence: "The Atlas of Economic Complexity is a freely available public resource." |
| citation value says "download-specific", which the sentence does not say. | INFERRED | Section 3 bullet. Sentence: "Each downloadable data file includes specific citation requirements." |
| global_market_share is not named by a dictionary sentence. | INFERRED | Section 3 bullet. No sentence on the two dictionary pages names it. |
| Document 03 names source_version, and no dictionary sentence contains that token. | INFERRED | Section 3 bullet. Pages atlas_hs92_dictionary and atlas_classification_dictionary. |
| Document 03 names grain, and no dictionary sentence contains that token. | INFERRED | Section 3 bullet. Same two pages. |
| Document 03 names year, and no dictionary sentence contains that token. | INFERRED | Section 3 bullet. Same two pages. |
| Document 03 names country_code, and no dictionary sentence contains that token. | INFERRED | Section 3 bullet. Same two pages. |
| Document 03 names product_code, and "Product code using HS 1992" does not name that token. | INFERRED | Section 3 bullet. Page atlas_hs92_dictionary. |
| Document 03 names measure_key, and no dictionary sentence contains that token. | INFERRED | Section 3 bullet. Same two pages. |
| Document 03 names finished_measure, and no dictionary sentence contains that token. | INFERRED | Section 3 bullet. Same two pages. |
| Document 03 names measure_unit, and no dictionary sentence contains that token. | INFERRED | Section 3 bullet. Same two pages. |
| Document 03 names measure_status, and no dictionary sentence contains that token. | INFERRED | Section 3 bullet. Same two pages. |
| Document 03 names hs_revision, and "Product code using HS 1992" does not name that token. | INFERRED | Section 3 bullet. Page atlas_hs92_dictionary. |
| Document 03 names hs_detail, and no dictionary sentence contains that token. | INFERRED | Section 3 bullet. Same two pages. |
| Document 03 names source_id, and no dictionary sentence contains that token. | INFERRED | Section 3 bullet. Same two pages. |
| Document 03 names member_sha256, and no dictionary sentence contains that token. | INFERRED | Section 3 bullet. Same two pages. |
| Document 03 names reporter_code, and no dictionary sentence contains that token. | INFERRED | Section 3 bullet. Same two pages. |
| Document 03 names source_name, and no dictionary sentence contains that token. | INFERRED | Section 3 bullet. Same two pages. |
| Document 03 names source_description, and no dictionary sentence contains that token. | INFERRED | Section 3 bullet. Same two pages. |

## Result

The box stays open. This note does not tick it.

Still open: Gravity HS revision, because `not_applicable` is inferred. Gravity country key, for the Qatar row, which is observed and is not a publisher sentence, and for the column maps, which the retained sentence does not name. Gravity missing coverage, for the missing-cell token, which no sentence names, and for the empty-field observation. Atlas HS revision, country key and units, for the column glosses in section 3, including the partner-key binding and `global_market_share`, which no sentence names.

Not what keeps the box open by itself: the Gravity country_id scheme, the Gravity distance and GDP units, and the Gravity missing-country rule, which are retained sentences. Atlas export and import units are retained sentences. Atlas missing coverage is recorded as not stated.

The box is not met.

## 5. What this round changes, and what it does not

No acceptance box is ticked. TASKS.md and PROGRESS.md are unchanged.

This round adds page `gravity_documentation` and four facts to the Gravity readings, narrows the Gravity pending bullet, quotes that page in the `cepii_gravity` basis note, and sets the GDP unit string to `current thousands US$` in `gravity.yaml`, the gravity README and document 03. It adds the assumption note under OI-309. Atlas stays inactive (`confirmed: false`, `measures` empty). `global_market_share` stays withheld. No data figure is copied from a row. No unit, revision or coverage is decided here beyond the retained sentences and the inferred list above.
