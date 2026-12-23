# Decision 0200: One Fact unit for Atlas trade in whole current US dollars

| | |
|---|---|
| Status | Accepted, 2026-12-23, on the independent acceptance read S3L2-ATLASUNITRD.k1 (APPROVED, no findings). The text was drafted in S3L2-T06ATLASDEC.p2c and read once by another maker (S3L2-T06ATLASDECRD.rv1g, APPROVED). It approves no conversion, read, query activation or display. |
| Date | 2026-12-22 |
| Scope | [TASKS.md](../../TASKS.md) S3-T06, public-source fact bindings. Only the four Atlas measure keys in item 3. |
| Amends | Nothing by itself. After independent acceptance, a separate build would add one unit to [document 03](../03_DATA_CONTRACTS.md) section 9 and narrow PUB-07 only for these four keys. |
| Does not amend | Decisions 0150 and 0195, their existing bindings and locks, source configuration, parser, precision, year selection, data, display rules, tests or gates. |
| Purpose | Give both Atlas grains one unit at the publisher’s exact scale while keeping each table and measure independently locked. |
| Read first | [Decision 0150](0150-atlas-source-measures-in-one-finished-measure.md), option B. [Decision 0195](0195-five-exact-fact-units-for-the-public-trade-measures.md), items 1–3, 5 and 8–10. Document 03, “Gravity and Atlas columns and source chain (S2-T25)”. The Atlas configuration under `measures` and `downloads`. |

## Context

Decision 0150 records “Export value in current USD” and “Import value in current USD”. Its accepted option B keeps one row per source measure. Document 03 says “A measure with no configured unit has no released row.” The country-product download withholds `global_market_share`. Neither that field nor a dictionary entry gains a unit here.

Decision 0195 distinguishes `thousand USD` from `current thousands US$`. Neither expresses the scale of `current USD`. Its nine entries cover BACI, Gravity and customs. Its change rule requires a new decision for any further unit. The Atlas configuration and document 03 also describe two different stages of decimal handling. Item 4 makes that distinction explicit.

## Decision

1. **One proposed Fact unit.** `usd_current` means whole current US dollars. One source unit is one current US dollar. Pass the stored value unchanged, including its sign. Never convert, rescale, round, average, substitute a column or pass through a float. Keep `trade_reporter_measure` as the numeric metric.

2. **Exact lookup.** Use decision 0195 item 2’s key `(table, source_key, source_version, revision, measure, source_unit)`, compared in full. Use the exact release table and the verified registry key for the row’s `source_id`. The remaining parts come from `source_version`, `hs_revision`, `measure_key` and `measure_unit`, respectively. Version `"18"` is text. Match `current USD` literally, including case and the single space. An Atlas lookup outside item 3 returns `trade_unit_unmapped` and no Fact. No trimming, aliases, wildcards, defaults or fallback by unit text.

3. **Four independent locks.** These are the entire proposed Atlas set. The last column is the outcome, outside the six-part key.

   | Lock | `table` | `source_key` | `source_version` | `revision` | `measure` | `source_unit` | Fact unit |
   |---|---|---|---|---|---|---|---|
   | A | `pub_atlas_country_product_year` | `atlas_complexity` | `"18"` | `HS92` | `export_value` | `current USD` | `usd_current` |
   | B | `pub_atlas_country_product_year` | `atlas_complexity` | `"18"` | `HS92` | `import_value` | `current USD` | `usd_current` |
   | C | `pub_atlas_country_partner_product_year` | `atlas_complexity` | `"18"` | `HS92` | `export_value` | `current USD` | `usd_current` |
   | D | `pub_atlas_country_partner_product_year` | `atlas_complexity` | `"18"` | `HS92` | `import_value` | `current USD` | `usd_current` |

   At Fact validation require the matched lock’s own table lineage. A and B each require `lin_pub_atlas_country_product_year`. C and D each require `lin_pub_atlas_country_partner_product_year`. A Fact presented with the token against another table must fail with `trade_unit_table`, even if the other table has a valid lock of its own. Retain `measure_key` and the full row identity, including year, product and either country or distinct reporter and partner. Sharing a unit never authorises a different row.

4. **Two bounds, unchanged.** This record only names the stage that each bound governs.

   **Publisher input (12/0).** `custodian/publicdata/atlas.yaml`, `measures`, gives both source fields the same limits.

   ```yaml
   measures:
     - name: export_value
       total_digits: 12
       fractional_digits: 0
       signed: true
       missing: []
       unit: current USD
     - name: import_value
       total_digits: 12
       fractional_digits: 0
       signed: true
       missing: []
       unit: current USD
   ```

   These are configured bounds on the publisher files. The configuration says “Measure digits, sign and missing tokens are Observed on the verified held files” and describes the publisher’s type as integer. The width comes from that observation. In `custodian/src/eii_custodian/publicdata/atlas/parse.py`, `_parse_grain` calls `_measure(row[measure.name], measure)`. `_measure` calls `read_measure` with `total_digits=measure.total_digits` and `fractional_digits=measure.fractional_digits`. For selected rows `_parse_grain` passes `values` to `_write_records`, which writes `"measure_key": measure.name`, `"finished_measure": text`, `"measure_unit": measure.unit` and `"measure_status": status`.

   **Finished representation (12/6).** Document 03, “Gravity and Atlas columns and source chain (S2-T25)”, says

   > The Atlas finished measure retains `total_digits: 12` and
   > `fractional_digits: 6` and may be signed with an optional leading minus.

   Six is the maximum fractional digit count within the twelve total digits of that representation. It grants no extra fractional places at input and requires no zero padding. Accepted whole-dollar text already fits. The parser, decimal limits, stored text and rounding prohibition stay unchanged.

5. **Coverage and provenance.** Preserve the exact selected years. The configuration gives `period_first: 1995`, `period_last: 2023` and `year_selection: narrower`. Document 03 says “A narrower year selection records the excluded years” and prohibits filling them. Enable no year here. Keep the measure’s source year as its period. Keep a null period for yearless classification text.

   Each future Public Fact must resolve through its exact table and member to `eii_custodian.publicdata.atlas.parse.parse_files@v1`, then `atlas_complexity` and its verified publisher, page, licence, retrieval date and selected manifest hash. Keep the observed `member_sha256` of the supplying plain file distinct from the manifest hash. Preserve separate trade version 18 and classification version 12 provenance. A dictionary keeps its own table and file hash. No measure supplies a dictionary’s date or lineage.

6. **Labels and display.** The proposed English `unit.usd_current` label is **Current US dollars**, subject to independent review. Arabic `unit.usd_current` is **pending native review**. The owner assigns native review. No Arabic wording is approved here. Withhold display until both languages have reviewed labels. No label is installed by this record.

7. **Separate build.** After acceptance, the reviewed unit build would admit only this token and these locks, keeping the existing unit catalogues aligned for this addition. Preserve all five units, nine entries and locks of decision 0195 and the separate Comtrade lookup. A generic stored-unit entry can never authorise an Atlas Fact. Keep `publisher_mapping: pending`. No parser or data change, mapping decision, query activation, display or release follows from this proposal.

## Alternatives considered

- Reusing `usd_thousand`, `usd_current_thousand` or `usd_million` would change scale. The existing `fdi_estimates` lock also excludes the million unit from trade.
- Separate tokens per flow or grain would duplicate one denomination. The four exact keys preserve those distinctions.
- Applying the finished bound at input would admit fractions the configuration refuses. Padding a whole value would change the stored text.

## Consequences and limits

The four bindings remain proposals. A separate decision pull request must follow the reviewed prior merge order and receive its own independent acceptance before the measure build. Any further table, unit, key or lock needs its own decision. No inferred country mapping, HS concordance, cross-source join, new year, derived comparator or new data is authorised. This record grants no read while `publisher_mapping` is pending and closes no S3-T06 criterion.

## Open items

The lead answered the draft's open questions on 2026-12-22. The existing year bounds and exclusions stay, and no year is added. The points below are out of this record. Each is a line of [OPEN_ITEMS.md](../../OPEN_ITEMS.md), and nothing is inferred for any of them.

- `OI-526`: the reviewed English wording and the native Arabic wording of the unit label.
- `OI-527`: shared or table-specific text metrics for the two dictionaries.
- `OI-528`: the dictionary row's source version and its selected chain.
- `OI-529`: any country mapping from Atlas to BACI.
- `OI-530`: any product concordance from HS92 to HS17.
- `OI-531`: the refusals of any later crosswalk.

## Sources

- `TASKS.md`, S3-T06, “Bind new public source tables to typed returned facts and complete source chains”.
- `docs/decisions/0150-atlas-source-measures-in-one-finished-measure.md`, Status, Context, option B “one release row per source measure column”, and “Limits whichever option is chosen”.
- `docs/decisions/0195-five-exact-fact-units-for-the-public-trade-measures.md`, Decision items 1–3, 5–6 and 8–10, “Consequences and limits” and “Sources”. The exact-key rule says “There is no wildcard, default or fallback entry.”
- `docs/03_DATA_CONTRACTS.md`, “Gravity and Atlas columns and source chain (S2-T25)”, especially `measure_key`, `member_sha256`, the quoted finished bound and `source_registry`. “Units and the HS revision come from configuration. No concordance is inferred.”
- `custodian/publicdata/atlas.yaml`, `publisher: Harvard Growth Lab`, `first_read_datasets`, `first_read_files`, `source_version: "18"`, `hs_revision: "HS92"`, `publisher_mapping: pending`, `measures` and `downloads`. “International Trade Data (HS, 92)” (`doi:10.7910/DVN/T4CHWJ`, version 18) supplies the two grains. “Classifications Data” (`doi:10.7910/DVN/3BAL1O`, version 12) supplies `location_country.csv` and `product_hs92.csv`. Both record `licence_words: CC0 1.0`. The cited files record `retrieved_on: "2026-11-29"` and their own `observed_sha256`. These are first-read records. A later Fact must use its selected source chain.
- `custodian/src/eii_custodian/publicdata/atlas/config.py`, `SOURCE_ID = "atlas_complexity"`, `FINISHED`, `TABLES`, `GRAIN_TABLES`, `MEASURE_NAMES` and `SCHEMAS` (country `country_code` or the pair `reporter_code`, `partner_code`). The bindings `"country_product_year": TABLES[0]` and `"country_partner_product_year": TABLES[3]` give the two exact table names in item 3. Both download shapes carry `export_value: export_value, import_value: import_value` in the configuration.
- `custodian/src/eii_custodian/publicdata/atlas/parse.py`, `_parse_grain`, `_measure` and `_write_records` in item 4, including `"member_sha256": member_hash`. In `custodian/src/eii_custodian/publicdata/fetch/decimals.py`, `read_measure` uses `exact_decimal`, which specifies “Accept fixed-point ASCII and return the same characters.”
- `core/src/eii_core/facts.py`, `UNITS` and `METRIC_KEYS`. `product/src/eii_product/assistant/catalogue/schema.py`, `FACT_UNITS`. `product/src/eii_product/tools/sector_facts.py`, `TRADE_UNITS`, `trade_unit` and `FDI_LOCKED_UNITS`. `product/src/eii_product/tools/fact_builder.py`, `STORED_UNITS` and `"trade_reporter_measure"` (“Reported trade measure”).
