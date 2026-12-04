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

Gravity quotations below are sentences on page `gravity_documentation` in `custodian/publicdata/review/trade_publisher_readings.yaml`, source `cepii_gravity`. That page's url is `https://www.cepii.fr/DATA_DOWNLOAD/gravity/doc/Gravity_documentation.pdf`, `read_on` is `2026-11-29`, and `body_sha256` is `98af30f5d5a76a1cf2aca7fd6c796e69d88314df35caf5095337de7ae0c20b53`. L-3627 item 2 names the readers' section locators and assigns each Gravity cell its mark. The Gravity rows use its three marks (publisher words, Observed, Inferred), where publisher words is the same kind as RETAINED in the Atlas rows. Appendix A.3 is named as a locator and none of its words are quoted.

| Source | Field | What is stated, and of what kind | Where the repository records it | State |
|---|---|---|---|---|
| Gravity | HS revision | Inferred: L-3627 item 2 (a). The publisher states none for the Gravity variables. HS appears only as BACI's nomenclature in section 8.3. `not_applicable` is the lead's Inferred reading. | `gravity.yaml` key `hs_revision` is `not_applicable`. `HS_DETAIL` in `gravity.parse` is "recorded marker; no revision inferred". The gravity README says "No HS revision is inferred." Fact key: none. The readings pending bullet records the absence. | Inferred |
| Gravity | Country key (scheme and the Qatar row) | Observed: L-3627 item 2 (b); L-3813. The `country_id` scheme and its construction, the `_o`/`_d` suffixes and the Qatar row (`country_id` QAT and iso3 QAT) are Observed in the lead's shell. Quotation evidence at section 1 and section 3: fact `country_id_scheme` quotes "associates each country_id with the corresponding ISO3 country codes", and fact `country_id_construction` quotes "which combines a country's alphabetic ISO3 code with a number identifying potential territorial transformations of the country". These quotations are evidence for the Observed cell and not a separate mark. | `gravity.yaml` maps `country_id` to `country_code`, `country_id_o` to `origin_code` and `country_id_d` to `destination_code`, and `qatar_key` is `QAT`, while `publisher_mapping` is `pending`. Those maps are not in the retained sentence. The registry `basis_note` for `cepii_gravity` quotes the documentation page, its hash and its sentences. The pending bullet no longer says that country keys as a whole remain unverified; it still says the Qatar row is observed and is not a publisher sentence. | Observed |
| Gravity | Units of each released measure | Publisher words: L-3627 item 2 (c). Fact `distance_unit` quotes "in km" (section 4.2). Fact `distance_rounding` quotes "rounded to the nearest km" (section 4.4.4). Fact `gdp_unit` quotes "current thousands US$" (variable list and section 6.1). Observed: applying the unit to both `_o` and `_d` is Observed (L-3627 item 2 (c)). | `gravity.yaml` `measures`: `distance` unit `km`; `gdp_origin` and `gdp_destination` unit `current thousands US$`. Document 03, **Gravity and Atlas columns and source chain (S2-T25)**, and the gravity README use those same words. | publisher words; Observed |
| Gravity | Missing coverage | Publisher words: L-3627 item 2 (d). Fact `missing_country` quotes "set to missing" (section 1). Fact `geodist_missing` quotes "Some countries are missing from Geodist and therefore have missing values for the corresponding variables." (section 5.3). Appendix A.3 is a locator and none of its words are quoted. Observed: the dummy column names `country_exists_o` and `country_exists_d` are Observed, and empty fields seen in the lead's shell are Observed (L-3627 item 2 (d)). Inferred: The publisher names no token. (L-3627 item 2 (d)) | The facts above, and that coverage construction. Document 04, **Gravity pending identity and coverage (S2-T25)**, and the gravity README say missing partners are recorded and are not zeros; `gravity.parse` records `missing_partners` and `missing_cells` "absence is not zero". The pending bullet says the publisher does not name a missing-cell token, and still leaves schema, rows, members, year selection, digits and bounds unverified. | publisher words; Observed; no token named |
| Atlas | HS revision | RETAINED. Page `atlas_hs92_dictionary`, read 2026-11-29, body SHA-256 `c8cbf90b676b3f9417d265751dde6f8e8c7f698f56ca521f038e5ebd91a331a1`, sentence "Product code using HS 1992". The same sentence is on page `atlas_classification_dictionary`, read 2026-11-29, body SHA-256 `3116dbe1bd202c8d57132174de26e52a454393b0af1a5ca3fcfc2381cc9363b9`. Separate retained histories, not a selected-file revision: page `atlas`, sentences "HS 1992: data available from 1995 onward", "HS 2012: data available from 2012 onward" and "HS 2022: data available from 2022 onward". | Fact `hs_revision`, sentence "Product code using HS 1992", page `atlas_hs92_dictionary`. `atlas.yaml` key `hs_revision` is empty. `atlas.parse` `HS_DETAIL` is "configured revision only; no concordance inferred". | RETAINED (sentence); the column gloss is in section 3 |
| Atlas | Country key (scheme and the Qatar row) | RETAINED on `atlas_hs92_dictionary`: "Augmented version of UN M49 codes." and "Augmented version of ISO 3166-1 alpha-3 codes." The classification dictionary repeats both. The partner sentence on the HS92 dictionary is "Augmented version of UN M49 codes. Values correspond to identical countries as country ID field." That sentence does not name partner keys. RETAINED on `atlas_country_dictionary`, body SHA-256 `e855d6bd3790234bf66cb20b5de0fec179e58d19623a77d652f9e53ac2216ddc`: "country_id,country_iso3_code,country_name,country_name_short,in_rankings,former_country" and "634,QAT,Qatar,Qatar,True,False". | Facts `country_key_numeric`, `country_key_iso3`, `partner_key_identity` and `qatar_country_key`. `atlas.yaml` key `qatar_key` is empty. | RETAINED (those sentences); partner-key binding and the joined Qatar value are in section 3 |
| Atlas | Units of each released measure | RETAINED. "Export value in current USD" and "Import value in current USD" on `atlas_hs92_dictionary`. `global_market_share`: no unit sentence on either dictionary page, and none on page `atlas`. The page `atlas` sentence "Atlas trade values are reported in U.S. dollars (USD)." does not name `global_market_share`. | Facts `export_value_unit` and `import_value_unit`. No `global_market_share` fact. `atlas.yaml` `measures` is empty. `Measure.load` refuses an empty unit with `measure_unit`. Decision 0150 status table: `global_market_share` stays withheld until a unit reading exists. | RETAINED (`export_value`, `import_value`); `global_market_share` not named |
| Atlas | Missing coverage | INFERRED absence, recorded as not stated. No sentence of `atlas_hs92_dictionary` or `atlas_classification_dictionary` states a missing-coverage rule. The pending bullet says the two dictionaries state no rule and that missing country, product or year rows and empty values are not recorded and not inferred. | That pending bullet. `test_missing_coverage_is_recorded_as_not_stated` requires it and requires no fact key containing "coverage". | RECORDED AS NOT STATED |

## 3. Gravity readings, and inferred detail found

L-3627 item 2 names the readers' section locators and assigns each Gravity cell its mark. The sentences themselves are the readings file.

1. Gravity, HS revision. Inferred, L-3627 item 2 (a): the publisher states none for the Gravity variables. HS appears only as BACI's nomenclature in section 8.3. `not_applicable` is the lead's Inferred reading. Page `gravity_documentation` stores "in the first revision of the SITC product nomenclature", and no fact quotes that sentence. There is no fact for the HS revision.
2. Gravity, country key. Observed: L-3627 item 2 (b); L-3813. The `country_id` scheme and its construction, the `_o`/`_d` suffixes and the Qatar row (`country_id` QAT and iso3 QAT) are Observed in the lead's shell. Quotation evidence at section 1 and section 3: fact `country_id_scheme` quotes "associates each country_id with the corresponding ISO3 country codes", and fact `country_id_construction` quotes "which combines a country's alphabetic ISO3 code with a number identifying potential territorial transformations of the country". These quotations are evidence for the Observed cell and not a separate mark.
3. Gravity, units. Publisher words, L-3627 item 2 (c): fact `distance_unit` quotes "in km" (section 4.2); fact `distance_rounding` quotes "rounded to the nearest km" (section 4.4.4); fact `gdp_unit` quotes "current thousands US$" (variable list and section 6.1). Observed: applying the unit to both `_o` and `_d` is Observed (L-3627 item 2 (c)). The page also stores "GDP (current thousands US$)" and "gdp: GDP, in current thousands US$ (source WDI / Barbieri), unilateral". `gravity.yaml` uses `current thousands US$` for `gdp_origin` and `gdp_destination`.
4. Gravity, missing coverage. Publisher words, L-3627 item 2 (d): fact `missing_country` quotes "set to missing" (section 1). Fact `geodist_missing` quotes "Some countries are missing from Geodist and therefore have missing values for the corresponding variables." (section 5.3). Appendix A.3 is a locator and none of its words are quoted. Observed: the dummy column names `country_exists_o` and `country_exists_d` are Observed, and empty fields seen in the lead's shell are Observed (L-3627 item 2 (d)). Inferred: The publisher names no token. (L-3627 item 2 (d))

### Inferred detail found

These strings state a revision, scheme, unit, scope, identity or column binding that no retained sentence states word for word. This note does not replace them.

- `gravity.yaml` key `hs_revision`, value `not_applicable`. Inferred, L-3627 item 2 (a), section 8.3: the publisher states none for the Gravity variables. No sentence on page `gravity_documentation` says that an HS revision is not applicable. The stored sentence "in the first revision of the SITC product nomenclature" does not state a Gravity HS revision.
- `gravity.yaml` key `qatar_key`, value `QAT`, and the column maps `country_id` to `country_code`, `country_id_o` to `origin_code` and `country_id_d` to `destination_code`. The Qatar row and the `_o`/`_d` suffixes are Observed (L-3627 item 2 (b); L-3813). No publisher sentence states the mapping to `country_code`, `origin_code` or `destination_code`. Fact `country_id_scheme` quotes "associates each country_id with the corresponding ISO3 country codes". That sentence does not name those column bindings.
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
- The same section names Atlas column `partner_code`. No sentence of the two dictionary pages contains that token.
- The same section names dictionary column `source_name`. No sentence of the two dictionary pages contains that token.
- The same section names dictionary column `source_description`. No sentence of the two dictionary pages contains that token.

**Stated on another retained page, not on the two dictionary pages**

One bullet for each Atlas fact whose page is neither `atlas_hs92_dictionary` nor `atlas_classification_dictionary`, other than the facts already listed above. Neither dictionary page states that claim, scope or year span.

- Fact `licence`, page `atlas_dataverse`, sentence "CC0 1.0". Neither dictionary page states that claim, scope or year span.
- Fact `legacy_grains`, page `atlas_index`, sentence "The files are split into unilateral (country_product_year) and bilateral (country_partner_product_year) data at the four digit level. Since the bilateral data is much larger, it is split into years." Neither dictionary page states that claim, scope or year span.
- Fact `legacy_classifications`, page `atlas_index`, sentence "The data is also provided in two different classification systems, HS representing the Harmonized System (revision 1992) and SITC representing the Standardized International Trade Classification (revision 2)." Neither dictionary page states that claim, scope or year span.
- Fact `legacy_published_size`, page `atlas_index`, sentence "country_hsproduct4digit_year.zip (412.14 MB)". Neither dictionary page states that claim, scope or year span.
- Fact `hs_1992_history`, page `atlas`, sentence "HS 1992: data available from 1995 onward". Neither dictionary page states that claim, scope or year span.
- Fact `hs_2012_history`, page `atlas`, sentence "HS 2012: data available from 2012 onward". Neither dictionary page states that claim, scope or year span.
- Fact `hs_2022_history`, page `atlas`, sentence "HS 2022: data available from 2022 onward". Neither dictionary page states that claim, scope or year span.

**Outcome of every Atlas fact**

No Atlas fact has the outcome stated on a dictionary page. Each fact whose sentence is on `atlas_hs92_dictionary` or `atlas_classification_dictionary` is inferred above, because its recorded value adds a column name or a scope the sentence does not state. Facts already inferred above stay inferred. The other facts are stated on another retained page. Each fact key appears once.

| Fact | Outcome |
|---|---|
| `licence` | stated on another retained page |
| `visitor_access` | inferred |
| `value_unit` | inferred |
| `legacy_grains` | stated on another retained page |
| `legacy_classifications` | stated on another retained page |
| `legacy_published_size` | stated on another retained page |
| `hs_1992_history` | stated on another retained page |
| `hs_2012_history` | stated on another retained page |
| `hs_2022_history` | stated on another retained page |
| `access_statement` | inferred |
| `citation` | inferred |
| `hs_revision` | inferred |
| `country_key_numeric` | inferred |
| `country_key_iso3` | inferred |
| `partner_key_identity` | inferred |
| `product_id_scope` | inferred |
| `export_value_unit` | inferred |
| `import_value_unit` | inferred |
| `qatar_country_key` | inferred |

## Claim map

One row for every claim in a section 2 cell, and one row for every numbered item and every bullet of section 3. A row has one kind. Gravity rows use publisher words, Observed, Inferred, or APPLICATION for what tracked configuration or code does.

| Claim | Kind | Evidence |
|---|---|---|
| No sentence on page gravity_documentation states an HS revision for the Gravity variables, and not_applicable is the lead's Inferred reading. HS appears only as BACI's nomenclature in section 8.3. | Inferred | L-3627 item 2 (a). The page's sentences are in trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation. None states a Gravity HS revision. The SITC sentence is a different nomenclature. gravity.yaml key hs_revision. |
| the readings file stores this literal sentence on page gravity_documentation | APPLICATION | trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, sentences. Sentence: "in the first revision of the SITC product nomenclature". |
| Fact country_id_scheme quotes "associates each country_id with the corresponding ISO3 country codes". | Observed | trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact country_id_scheme. Sentence: "associates each country_id with the corresponding ISO3 country codes". L-3627 item 2 (b). L-3813. section 1 and section 3 (gravity_locators.md, section "2. Country key"). |
| Fact country_id_construction quotes "which combines a country's alphabetic ISO3 code with a number identifying potential territorial transformations of the country". | Observed | trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact country_id_construction. Sentence: "which combines a country's alphabetic ISO3 code with a number identifying potential territorial transformations of the country". L-3627 item 2 (b). L-3813. section 1 and section 3 (gravity_locators.md, section "2. Country key"). |
| The Qatar row has country_id QAT and iso3 QAT. | Observed | gravity_locators.md, section "2. Country key", reading time 2026-12-04 01:2x Qatar. L-3627 item 2 (b). L-3813. Not a publisher sentence. |
| gravity.yaml maps country_id to country_code, country_id_o to origin_code and country_id_d to destination_code, and qatar_key is QAT. | APPLICATION | gravity.yaml keys qatar_key, publisher_mapping, and the member column maps. |
| Fact distance_unit quotes the harmonic-mean sentence that says "in km, bilateral". | publisher words | L-3627 item 2 (c), section 4.2. trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact distance_unit. Sentence: "population-weighted average distance between the most populated cities of each country, harmonic mean, in km, bilateral". |
| Fact distance_rounding quotes "All final distance measures are rounded to the nearest km." | publisher words | L-3627 item 2 (c), section 4.4.4. trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact distance_rounding. Sentence: "All final distance measures are rounded to the nearest km." |
| The variable list of section 1 gives no unit for distw_harmonic. | Observed | gravity_locators.md, section "3. Units", reading time 2026-12-04 01:2x Qatar. |
| Fact gdp_unit quotes "current thousands US$". | publisher words | L-3627 item 2 (c), variable list and section 6.1. trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact gdp_unit. Sentence: "current thousands US$". |
| the readings file stores this literal sentence on page gravity_documentation | APPLICATION | trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, sentences. Sentence: "GDP (current thousands US$)". |
| the readings file stores this literal sentence on page gravity_documentation | APPLICATION | trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, sentences. Sentence: "gdp: GDP, in current thousands US$ (source WDI / Barbieri), unilateral". |
| gravity.yaml uses km and current thousands US$ for the released measures. | APPLICATION | gravity.yaml measures distance, gdp_origin and gdp_destination; the same words in document 03, Gravity and Atlas columns and source chain (S2-T25), and the gravity README. |
| Fact missing_country quotes the sentence that variables are set to missing. | publisher words | L-3627 item 2 (d), section 1. trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact missing_country. Sentence: "when either the destination or the origin country do not exist, variables are set to missing, and dummy variables allow to easily identify these observations". |
| Fact geodist_missing quotes "Some countries are missing from Geodist and therefore have missing values for the corresponding variables." | publisher words | L-3627 item 2 (d), section 5.3. trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact geodist_missing. Sentence: "Some countries are missing from Geodist and therefore have missing values for the corresponding variables." |
| No retained sentence names a missing-cell token. The publisher names no token. | Inferred | L-3627 item 2 (d). Page gravity_documentation's sentences name no such token. The pending bullet records that absence. |
| A missing cell in the lead's shell is an empty field. | Observed | gravity_locators.md, section "4. Missing coverage", reading time 2026-12-04 01:2x Qatar. L-3627 item 2 (d). |
| Missing partners are recorded and are not zeros. | APPLICATION | Document 04, Gravity pending identity and coverage (S2-T25); gravity README; gravity.parse keys missing_partners and missing_cells "absence is not zero". |
| The `_o`/`_d` suffixes are Observed in the lead's shell and are not publisher sentences. | Observed | L-3627 item 2 (b). L-3813. |
| Applying the unit to both `_o` and `_d` is Observed. | Observed | L-3627 item 2 (c). |
| Appendix A.3 is a locator and none of its words are quoted. | Inferred | L-3627 item 2 (d). No stored sentence of page gravity_documentation quotes Appendix A.3. |
| The dummy column names country_exists_o and country_exists_d are Observed. | Observed | L-3627 item 2 (d). |
| Fact hs_revision quotes "Product code using HS 1992". | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas_hs92_dictionary, fact hs_revision. Sentence: "Product code using HS 1992". |
| the readings file stores this literal sentence on page atlas_classification_dictionary | APPLICATION | trade_publisher_readings.yaml, source atlas_complexity, page atlas_classification_dictionary, sentences. Sentence: "Product code using HS 1992". |
| Fact hs_1992_history quotes "HS 1992: data available from 1995 onward". | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas, fact hs_1992_history. Sentence: "HS 1992: data available from 1995 onward". |
| Fact hs_2012_history quotes "HS 2012: data available from 2012 onward". | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas, fact hs_2012_history. Sentence: "HS 2012: data available from 2012 onward". |
| Fact hs_2022_history quotes "HS 2022: data available from 2022 onward". | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas, fact hs_2022_history. Sentence: "HS 2022: data available from 2022 onward". |
| The three HS year-history sentences are not a selected-file revision. | INFERRED | atlas.yaml key hs_revision is empty. Each history sentence is its own fact on page atlas. |
| Fact country_key_numeric quotes "Augmented version of UN M49 codes." | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas_hs92_dictionary, fact country_key_numeric. Sentence: "Augmented version of UN M49 codes." |
| Fact country_key_iso3 quotes "Augmented version of ISO 3166-1 alpha-3 codes." | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas_hs92_dictionary, fact country_key_iso3. Sentence: "Augmented version of ISO 3166-1 alpha-3 codes." |
| the readings file stores this literal sentence on page atlas_classification_dictionary | APPLICATION | trade_publisher_readings.yaml, source atlas_complexity, page atlas_classification_dictionary, sentences. Sentence: "Augmented version of UN M49 codes." |
| the readings file stores this literal sentence on page atlas_classification_dictionary | APPLICATION | trade_publisher_readings.yaml, source atlas_complexity, page atlas_classification_dictionary, sentences. Sentence: "Augmented version of ISO 3166-1 alpha-3 codes." |
| Fact partner_key_identity quotes "Augmented version of UN M49 codes. Values correspond to identical countries as country ID field." | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas_hs92_dictionary, fact partner_key_identity. Sentence: "Augmented version of UN M49 codes. Values correspond to identical countries as country ID field." |
| the readings file stores this literal sentence on page atlas_country_dictionary | APPLICATION | trade_publisher_readings.yaml, source atlas_complexity, page atlas_country_dictionary, sentences. Sentence: "country_id,country_iso3_code,country_name,country_name_short,in_rankings,former_country". |
| Fact qatar_country_key quotes "634,QAT,Qatar,Qatar,True,False". | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas_country_dictionary, fact qatar_country_key. Sentence: "634,QAT,Qatar,Qatar,True,False". |
| Fact export_value_unit quotes "Export value in current USD". | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas_hs92_dictionary, fact export_value_unit. Sentence: "Export value in current USD". |
| Fact import_value_unit quotes "Import value in current USD". | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas_hs92_dictionary, fact import_value_unit. Sentence: "Import value in current USD". |
| global_market_share has no unit sentence on the retained Atlas pages. | INFERRED | Neither dictionary page, nor page atlas, has a sentence that names global_market_share. Decision 0150 withholds it. atlas.yaml measures is empty. |
| The two dictionary pages state no missing-coverage rule. | INFERRED | Their sentences were compared; none states such a rule. The pending bullet records that absence. Test test_missing_coverage_is_recorded_as_not_stated. |
| Section 3 item 1: not_applicable is an Inferred reading, section 8.3, and no sentence states a Gravity HS revision. | Inferred | L-3627 item 2 (a). Same evidence as the HS cell. No fact key. The SITC sentence is the APPLICATION row above, and it is not this claim. Page gravity_documentation. |
| Section 3 item 2: fact country_id_scheme quotes "associates each country_id with the corresponding ISO3 country codes". | Observed | trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact country_id_scheme. Sentence: "associates each country_id with the corresponding ISO3 country codes". L-3627 item 2 (b). L-3813. section 1 and section 3 (gravity_locators.md, section "2. Country key"). |
| Section 3 item 2, construction half: fact country_id_construction quotes "which combines a country's alphabetic ISO3 code with a number identifying potential territorial transformations of the country". | Observed | trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact country_id_construction. Sentence: "which combines a country's alphabetic ISO3 code with a number identifying potential territorial transformations of the country". L-3627 item 2 (b). L-3813. section 1 and section 3 (gravity_locators.md, section "2. Country key"). |
| Section 3 item 2, Qatar and suffixes: the Qatar row and the `_o`/`_d` suffixes are Observed. | Observed | L-3627 item 2 (b). L-3813. gravity_locators.md, section "2. Country key", reading time 2026-12-04 01:2x Qatar. |
| Section 3 item 3, distance: fact distance_unit, section 4.2. | publisher words | L-3627 item 2 (c). trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact distance_unit. Sentence: "population-weighted average distance between the most populated cities of each country, harmonic mean, in km, bilateral". |
| Section 3 item 3, rounding: fact distance_rounding, section 4.4.4. | publisher words | L-3627 item 2 (c). trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact distance_rounding. Sentence: "All final distance measures are rounded to the nearest km." |
| Section 3 item 3, GDP: fact gdp_unit, variable list and section 6.1. | publisher words | L-3627 item 2 (c). trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact gdp_unit. Sentence: "current thousands US$". |
| Section 3 item 3, observed half: applying the unit to both `_o` and `_d` is Observed. | Observed | L-3627 item 2 (c). |
| Section 3 item 3, configuration half: gdp_origin and gdp_destination use current thousands US$. | APPLICATION | gravity.yaml measures. |
| Section 3 item 4: fact missing_country, section 1. | publisher words | L-3627 item 2 (d). trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact missing_country. Sentence: "when either the destination or the origin country do not exist, variables are set to missing, and dummy variables allow to easily identify these observations". |
| Section 3 item 4, Geodist half: fact geodist_missing, section 5.3. | publisher words | L-3627 item 2 (d). trade_publisher_readings.yaml, source cepii_gravity, page gravity_documentation, fact geodist_missing. Sentence: "Some countries are missing from Geodist and therefore have missing values for the corresponding variables." |
| Section 3 item 4, token half: the publisher names no token. | Inferred | L-3627 item 2 (d). Page gravity_documentation. |
| Section 3 item 4, dummies: the dummy column names are Observed. | Observed | L-3627 item 2 (d). |
| Section 3 item 4, empty-field half: the empty field is the lead's observation. | Observed | L-3627 item 2 (d). gravity_locators.md, section "4. Missing coverage", reading time 2026-12-04 01:2x Qatar. |
| Section 3 bullet, hs_revision: not_applicable is the lead's Inferred reading, section 8.3. | Inferred | L-3627 item 2 (a). gravity.yaml key hs_revision. No sentence says not_applicable. |
| Section 3 bullet, qatar_key: the Qatar row and the `_o`/`_d` suffixes are Observed. | Observed | L-3627 item 2 (b). L-3813. |
| Section 3 bullet, column maps: no publisher sentence states the mapping to country_code, origin_code or destination_code. | Inferred | L-3627 item 2 (b). Sentence of fact country_id_scheme does not name those bindings. gravity.yaml column maps. |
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
| Document 03 names partner_code, and no dictionary sentence contains that token. | INFERRED | Section 3 bullet. Same two pages. |
| Document 03 names source_name, and no dictionary sentence contains that token. | INFERRED | Section 3 bullet. Same two pages. |
| Document 03 names source_description, and no dictionary sentence contains that token. | INFERRED | Section 3 bullet. Same two pages. |
| Stated on another retained page: fact licence quotes "CC0 1.0". | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas_dataverse, fact licence. Sentence: "CC0 1.0". |
| Stated on another retained page: fact legacy_grains quotes "The files are split into unilateral (country_product_year) and bilateral (country_partner_product_year) data at the four digit level. Since the bilateral data is much larger, it is split into years." | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas_index, fact legacy_grains. Sentence: "The files are split into unilateral (country_product_year) and bilateral (country_partner_product_year) data at the four digit level. Since the bilateral data is much larger, it is split into years." |
| Stated on another retained page: fact legacy_classifications quotes "The data is also provided in two different classification systems, HS representing the Harmonized System (revision 1992) and SITC representing the Standardized International Trade Classification (revision 2)." | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas_index, fact legacy_classifications. Sentence: "The data is also provided in two different classification systems, HS representing the Harmonized System (revision 1992) and SITC representing the Standardized International Trade Classification (revision 2)." |
| Stated on another retained page: fact legacy_published_size quotes "country_hsproduct4digit_year.zip (412.14 MB)". | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas_index, fact legacy_published_size. Sentence: "country_hsproduct4digit_year.zip (412.14 MB)". |
| Stated on another retained page: fact hs_1992_history quotes "HS 1992: data available from 1995 onward". | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas, fact hs_1992_history. Sentence: "HS 1992: data available from 1995 onward". |
| Stated on another retained page: fact hs_2012_history quotes "HS 2012: data available from 2012 onward". | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas, fact hs_2012_history. Sentence: "HS 2012: data available from 2012 onward". |
| Stated on another retained page: fact hs_2022_history quotes "HS 2022: data available from 2022 onward". | RETAINED | trade_publisher_readings.yaml, source atlas_complexity, page atlas, fact hs_2022_history. Sentence: "HS 2022: data available from 2022 onward". |

## Result

The box stays open. This note does not tick it.

Cells of box #6:

- Gravity, HS revision: open. The mark is Inferred (L-3627 item 2 (a)). The publisher states none for the Gravity variables. HS appears only as BACI's nomenclature in section 8.3. The inferred detail that is left is the `not_applicable` reading. The readings file stores "in the first revision of the SITC product nomenclature" on page `gravity_documentation`, and no fact quotes that sentence.
- Gravity, country key: open. The mark is Observed (L-3627 item 2 (b); L-3813). Facts `country_id_scheme` and `country_id_construction` quote stored sentences as quotation evidence for that cell. The Qatar row and the `_o`/`_d` suffixes are Observed and are not publisher sentences. The inferred detail that is left is the column maps: no publisher sentence states the mapping to `country_code`, `origin_code` or `destination_code`.
- Gravity, units: the marks are publisher words and Observed (L-3627 item 2 (c)). Facts `distance_unit`, `distance_rounding` and `gdp_unit` quote "in km" (section 4.2), "rounded to the nearest km" (section 4.4.4) and "current thousands US$" (variable list and section 6.1). Applying the unit to both `_o` and `_d` is Observed. The two longer GDP sentences are stored on page `gravity_documentation`, and neither is a fact's sentence.
- Gravity, missing coverage: open. The marks are publisher words and Observed (L-3627 item 2 (d)), and the publisher names no token. Facts `missing_country` and `geodist_missing` quote stored sentences, at section 1 and section 5.3. Appendix A.3 is a locator and none of its words are quoted. The dummy column names and empty fields seen in the lead's shell are Observed.
- Atlas, HS revision: open. Fact `hs_revision` quotes "Product code using HS 1992" on page `atlas_hs92_dictionary`. The same sentence is stored on page `atlas_classification_dictionary`, and no fact cites that page for it. The fact value adds `product_hs92_code`, which the sentence does not state. Facts `hs_1992_history`, `hs_2012_history` and `hs_2022_history` quote their sentences on page `atlas`, not on the two dictionary pages. Those histories are not a selected-file revision.
- Atlas, country key: open. Facts `country_key_numeric`, `country_key_iso3` and `partner_key_identity` quote their sentences on page `atlas_hs92_dictionary`. The classification dictionary stores the M49 and ISO sentences, and no fact cites that page for them. Fact `qatar_country_key` quotes "634,QAT,Qatar,Qatar,True,False". The header sentence is stored on page `atlas_country_dictionary`, and no fact quotes it. The partner-key binding, the column glosses and the joined Qatar value are inferred.
- Atlas, units: open. Facts `export_value_unit` and `import_value_unit` quote their sentences on page `atlas_hs92_dictionary`. Their values add column names the sentences do not state. `global_market_share` is not named by a sentence on either dictionary page. Fact `value_unit` adds a vintage-specific mapping the retained sentence does not state.
- Atlas, missing coverage: recorded as not stated. The two dictionary pages state no missing-coverage rule. This cell is not what keeps the box open by itself.

Also recorded, and not a close of those cells: facts `licence`, `legacy_grains`, `legacy_classifications` and `legacy_published_size` are stated on another retained page, not on the two dictionary pages. Facts `visitor_access`, `access_statement` and `citation` are inferred in section 3.

The box is not met.

## 5. What this round changes, and what it does not

No acceptance box is ticked. TASKS.md and PROGRESS.md are unchanged.

Round 6 changes only this comparison record. Each RETAINED claim-map row is one fact and one sentence, with evidence naming `trade_publisher_readings.yaml`, the source key, the page id and the fact key. A page sentence that no fact quotes is an APPLICATION row: the readings file stores that literal sentence on that page. Joined rows are split, including the M49 and ISO sentences, the three HS year histories, the country-dictionary header and Qatar row, the export and import sentences, and section 3 item 3. Fact `partner_key_identity` has its own RETAINED row. The inferred partner-key binding stays inferred.

Atlas facts whose page is neither dictionary page, and which were not already inferred above, are listed as stated on another retained page. The outcome names every Atlas fact once: inferred, or stated on another retained page. No Atlas fact is only stated on a dictionary page, because each dictionary-page fact's value adds a column name or a scope the sentence does not state. Document 03's Atlas column `partner_code` is named with the other columns: no sentence of the two dictionary pages contains that token.

Round 6 does not change the readings file, `gravity.yaml`, `atlas.yaml`, the registry, a test or any other document. It adds no new figure, row count or cell value; a quotation is a sentence the readings file already stores. Atlas stays inactive (`confirmed: false`, `measures` empty). `global_market_share` stays withheld. No unit, revision or coverage is decided here beyond the retained sentences and the lists above.

Round 7 changes the readings file's Gravity facts and first pending bullet, the Gravity test, and the Gravity parts of this record. It does not change Atlas rows and facts, `gravity.yaml`, `atlas.yaml`, the registry, TASKS.md, PROGRESS.md or OPEN_ITEMS.md. It adds no new figure, row count or cell value. It ticks no box.
