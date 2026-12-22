# Decision 0195: Five exact Fact units for the public trade measures

| | |
|---|---|
| Status | Accepted, 2026-12-22, by the advisor (Codex) on the acceptance path of lead ruling L-7168, with the observer's concurrence of 2026-12-22; proposed 2026-12-21 on the lead's ruling of the S3-T06 unit-map questions and read once (APPROVED). Item 9 carries the wording that lead ruling L-7183 item 3 ordered. It approves no conversion, new fact, query activation or display. |
| Date | 2026-12-21 |
| Scope | [Document 03](../03_DATA_CONTRACTS.md) section 9 (the fact object and its `unit` list) and the PUB-07 open question; [TASKS.md](../../TASKS.md) S3-T06 |
| Amends | On acceptance, through the separate unit build of item 9: the `unit` list of document 03 section 9 and the PUB-07 open question of document 03 "Open questions and assumptions" |
| Does not amend | Decisions 0017, 0040, 0150 and 0167; [document 07](../07_ECONOMIC_METHODS.md); any existing Fact unit or its locks; `contracts/`; any gate, test, tolerance or display rule; AGENTS.md and CLAUDE.md |
| Purpose | Name one exact Fact unit for each reviewed public trade measure whose configured source unit the Fact unit list lacks, with the full source key each entry stands for and the one table each new unit is locked to, so that a measure leaves its withheld state only by exact identity, never by conversion or substitution. |
| Read first | Document 03 section 9, "BACI columns and source chain (S2-T24)", "Gravity and Atlas columns and source chain (S2-T25)" and section 7.3 (`pub_customs_import`); document 07 C5; [document 04](../04_PUBLIC_DATA_PACK.md) rows `cus_imp_2025` and `cus_imp_2019`; [decision 0040](0040-public-trade-sources-and-held-tables-in-use.md) items 3 and 4 and "Open questions and change control" |

## Context

1. S3-T06 brings the BACI, Gravity and customs import tables into the sector facts tool (`product/src/eii_product/tools/sector_facts.py`). The tool refuses a trade measure whose unit has no reviewed entry with `trade_unit_unmapped`. The S3-T06 P3 to P5 change on the task branch therefore withholds every BACI and Gravity measure and the customs weight and quantity, and passes only the customs value, unchanged, as the existing unit `qar`.
2. The configured source units are:
   - BACI (registry key `cepii_baci`; `custodian/publicdata/baci.yaml`, `source_version` `'202601'`, `hs_revision` `HS17`): `value_unit: thousand USD` and `quantity_unit: metric tons`.
   - Gravity (registry key `cepii_gravity`; `custodian/publicdata/gravity.yaml`, `source_version` `'202211'`, `hs_revision` `not_applicable`): measure `distance` with unit `km`, and measures `gdp_origin` and `gdp_destination` with unit `current thousands US$`.
   - Customs imports (registry keys `cus_imp_2025` and `cus_imp_2019` in `custodian/publicdata/sources.yaml`): document 07 C5 fixes the value in QAR and the weight in kg. Neither registry row configures a `source_version`. The `quantity` column carries a per-row `quantity_unit` with no reviewed list, and document 04 records that quantity units are not all kg.
3. The `unit` list of document 03 section 9 holds no unit that names `thousand USD`, `metric tons`, `km`, `current thousands US$` or `kg` at the same scale:
   - `usd_million` is a different scale, and its capex facts require `fdi_estimates` (document 03 "Fixed Public route reads (S3-T22)");
   - `metres` would need a conversion;
   - `tonnage` does not name the metric ton and is not a core unit.
   Document 03 says the BACI units are configured from the source, never inferred or converted, and that the Gravity units come from configuration (their source-chain sections). PUB-07 says missing Public units join the list when a source's columns are confirmed.
4. The reviewed S3-T06 unit-map plan read every unit list in the repository (core, document 03, web, both language files, the catalogue and the stored-unit map) and proposed the identities below. Two independent reads by makers other than its builder approved it, and the lead ruled its seven questions on 2026-12-21. This record carries those answers.

## Decision

1. **Five new Fact units.** Each names its configured source text exactly, at the same scale:

   | Fact unit | Configured source text | Measures |
   |---|---|---|
   | `usd_thousand` | `thousand USD` | BACI `value` |
   | `metric_tons` | `metric tons` | BACI `quantity` |
   | `kilometres` | `km` | Gravity `distance` |
   | `usd_current_thousand` | `current thousands US$` | Gravity `gdp_origin` and `gdp_destination` |
   | `kilograms` | `kg` | customs `weight_kg` |

   - No stored value is converted, rescaled or rounded, and no unit stands in for another.
   - `usd_thousand` and `usd_current_thousand` stay distinct, because only the Gravity text says current.
   - `kilometres` is already in the web unit list; this record admits it to the core and contract lists.

2. **The exact key.** A public trade measure maps to a Fact unit only through the six-part key (`table`, `source_key`, `source_version`, `revision`, `measure`, `source_unit`), compared in full.
   - `source_version` is null only for the two customs sources, which configure none.
   - A key that differs in any one part, including a one-character difference in the source text, maps to nothing and is refused with `trade_unit_unmapped`.
   - There is no wildcard, default or fallback entry. This map is separate from the existing Comtrade map, which stays unchanged.

3. **The nine entries.** After acceptance and the build, the map holds exactly these nine, and no others:

   | `table` | `source_key` | `source_version` | `revision` | `measure` | `source_unit` | Fact unit |
   |---|---|---|---|---|---|---|
   | `pub_baci_trade` | `cepii_baci` | `202601` | `HS17` | `value` | `thousand USD` | `usd_thousand` |
   | `pub_baci_trade` | `cepii_baci` | `202601` | `HS17` | `quantity` | `metric tons` | `metric_tons` |
   | `pub_gravity_bilateral` | `cepii_gravity` | `202211` | `not_applicable` | `distance` | `km` | `kilometres` |
   | `pub_gravity_bilateral` | `cepii_gravity` | `202211` | `not_applicable` | `gdp_origin` | `current thousands US$` | `usd_current_thousand` |
   | `pub_gravity_bilateral` | `cepii_gravity` | `202211` | `not_applicable` | `gdp_destination` | `current thousands US$` | `usd_current_thousand` |
   | `pub_customs_import` | `cus_imp_2025` | null | item 4 | `value_qar` | `QAR` | `qar` |
   | `pub_customs_import` | `cus_imp_2019` | null | item 4 | `value_qar` | `QAR` | `qar` |
   | `pub_customs_import` | `cus_imp_2025` | null | item 4 | `weight_kg` | `kg` | `kilograms` |
   | `pub_customs_import` | `cus_imp_2019` | null | item 4 | `weight_kg` | `kg` | `kilograms` |

   - The two `value_qar` rows record the existing `qar` mapping that the P3 to P5 change already uses. They add no unit.
   - Customs `quantity` has no entry (item 7).

4. **Open for acceptance: the customs `revision` part.** No configuration names a revision for the customs sources.
   - Each customs source key fixes one tariff-line form: twelve-digit lines in `cus_imp_2025` and eight-digit lines in `cus_imp_2019` (document 04).
   - The release key of `pub_customs_import` has no revision column (document 03 section 7.3).
   - This draft proposes `not_applicable`, the token the Gravity configuration already uses for a source with no HS revision. The record's reader and the acceptance confirm it or replace it.
   - The build enters no customs row until this token is accepted.

5. **Table locks.** Core fact validation refuses each new unit outside its one lineage table, with the reason `trade_unit_table`:
   - `usd_thousand` and `metric_tons`: `lin_pub_baci_trade` only;
   - `kilometres` and `usd_current_thousand`: `lin_pub_gravity_bilateral` only;
   - `kilograms`: `lin_pub_customs_import` only.

   The existing locks stay as they are:
   - `usd_million` and `announced_jobs` keep their `fdi_estimates` lock and are never trade units;
   - a building geography still requires `metres`;
   - `qar` keeps only the generic numeric checks.

6. **Existing units unchanged.** `tonnage` stays distinct from `metric_tons`. No existing unit is renamed, merged or reconciled.

7. **Customs quantity stays withheld** until a separate reviewed record lists the `quantity_unit` values the source carries. That record is not this one.

8. **Display waits for reviewed labels.**
   - The four units without a label (`usd_thousand`, `metric_tons`, `usd_current_thousand` and `kilograms`) need English and Arabic `unit.*` labels.
   - Native review of the Arabic labels is the owner's to assign, and no model approves Arabic (rule 28).
   - Until a reviewed label exists in both languages, no fact in any of the five units is displayed.
   - The unit build changes no display while this stays open.

9. **The unit build.** A separate job, after acceptance, adds:
   - the five units to the core fact validation, document 03 section 9, the web unit list and the assistant catalogue;
   - no label: the four trade unit labels are not added by this build; they join the reviewed labels of item 8 and wait with them;
   - the nine map entries, and the five configured source texts to the stored-unit map;
   - the five table locks.

   Its tests are red first, as the unit-map plan sets them out: a parity test of every unit list, the full-key lookups, the one-character near miss, stored decimals passed unchanged, the unmapped refusal and the wrong-table refusal, each with its own plant. The build:
   - works on the final approved P3 to P5 inputs and does not join the P3 to P5 change;
   - changes no display while item 8 is open;
   - ticks no box without its own review and gate evidence.

10. **PUB-07 narrowed.** When the build merges, the PUB-07 open question of document 03 is narrowed in the same change. It records that these five units have joined for their named tables, and that customs quantity and every other added table's missing units stay open.

11. **Not in this record.**
    - `contracts/fact.v1.schema.json` is left to its own TST-226 task ([document 12](../12_TESTING_AND_QUALITY.md)).
    - Document 07 needs no amendment: no calculation or conversion is added, and C5 already fixes customs value in QAR and weight in kg.
    - Decisions 0017, 0040, 0150 and 0167 need no text amendment:
      - this record cites decision 0040 items 3 and 4 without editing them;
      - the `usd_million` lock of decision 0017 stays intact;
      - the unitless measures of decision 0150 stay withheld;
      - decision 0167 chooses no unit.

      If the reader finds otherwise, this record names the amendment before acceptance.

12. **Release order.** Neither this record nor the unit build gates the first live release.

## Alternatives considered

- **BACI value as `usd_million`, divided by a thousand:** refused. It is a conversion, and `usd_million` keeps its `fdi_estimates` lock.
- **Gravity distance as `metres`, multiplied by a thousand:** refused. It is a conversion.
- **BACI quantity as `tonnage`:** refused. It does not name the metric ton, and it is not a core unit.
- **One `usd_thousand` for both BACI value and Gravity GDP:** refused. The Gravity text says current and the BACI text does not.
- **Leave every measure withheld:** this is the safe state, and it stays in force until acceptance and the build merge. It would leave the reviewed source units unused for good.

## Consequences and limits

- Until the unit build merges, every BACI and Gravity measure and the customs weight and quantity stay withheld exactly as now.
- After it merges, a measure is still withheld unless its row matches one of the nine entries in full, and no fact in a new unit is displayed while item 8 is open.
- Any further unit, a change to a key, entry or lock, or a further table for one of these units needs a new decision under rule 46.

## Open items

- The Arabic labels of the four new units await native review, which the owner assigns (item 8).
- The customs `revision` token is settled at acceptance (item 4).
- A reviewed record of the customs `quantity_unit` values (item 7).

## Sources

- `custodian/publicdata/baci.yaml` (`source_version`, `hs_revision`, `value_unit`, `quantity_unit`, `missing_quantity`).
- `custodian/publicdata/gravity.yaml` (`source_version`, `hs_revision`, `measures`).
- `custodian/publicdata/sources.yaml`, the rows `cepii_baci`, `cepii_gravity`, `cus_imp_2025` and `cus_imp_2019`.
- `custodian/publicdata/review/trade_publisher_readings.yaml` (the reviewed Gravity readings).
- `core/src/eii_core/facts.py` (`UNITS` and the unit locks); `core/src/eii_core/manifest.py` (the catalogue keys of the three tables).
- `product/src/eii_product/tools/sector_facts.py` (`TRADE_UNITS`, `FDI_LOCKED_UNITS`, `trade_unit_unmapped`); `product/src/eii_product/tools/fact_builder.py` (`STORED_UNITS`).
- `web/src/facts/formatters.ts` (`NUMERIC_UNITS`); `web/src/i18n/en.json` and `web/src/i18n/ar.json` (`unit.*`); `product/src/eii_product/assistant/catalogue/schema.py` (`FACT_UNITS`).
- [Document 03](../03_DATA_CONTRACTS.md) section 9, section 7.3, the BACI and Gravity source-chain sections and PUB-07; [document 07](../07_ECONOMIC_METHODS.md) C5; [document 04](../04_PUBLIC_DATA_PACK.md); [decision 0040](0040-public-trade-sources-and-held-tables-in-use.md), [decision 0017](0017-public-data-additions-and-public-splits.md), [decision 0150](0150-atlas-source-measures-in-one-finished-measure.md) and [decision 0167](0167-s2-t26-box-10-item-22-parts-moved-to-s3-t06-and-s7-t25.md).
