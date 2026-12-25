# Decision 0211: The credits of released sources without a view move with their first view

| | |
|---|---|
| Status | Ordered by lead 1 in rulings L-7285 and L-7286, 2026-12-23. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-23 |
| Owner | Lead 1 |
| Amends | [TASKS.md](../../TASKS.md): one line in S3-T24 after the line of decision 0173, and one box in each of S6-T02, S6-T10, S7-T07, S7-T08, S7-T09, S7-T10, S7-T11 and S7-T12. [docs/README.md](../README.md): one index row |
| Does not amend | The words or state of any existing box; the first carried box of S3-T24 (decision 0154); decisions 0154, 0173 and 0198; the allow-list, any pin, any registry row, any publisher's words, the imagery rule; any code or test |
| Purpose | Send the visitor's credit of the 62 released sources that no page shows yet to the task that owes it with their first view |
| Read first | TASKS.md S3-T24, the lines of decisions 0154 and 0173; [decision 0154](0154-s2-t21-visible-credit-moved-to-s3.md) items 3 to 5; [decision 0173](0173-s2-t19-display-constituent-moved-to-s3-t24.md); [decision 0040](0040-public-trade-sources-and-held-tables-in-use.md), the audit table; [decision 0098](0098-s2-sources-follow-their-first-field-reader.md) item 5 and row N6 |

**Authority.** The owner's words of 23 December 2026, relayed by the observer: "i told you any rule can be changes or enhamced for the better of the work and developlemnt if i give a rule and you know thee is something better it can be changed and inform me only" and "the only thing you dont control is adding credit , resets and secutry". On them the advisor and the observer chose the carry, and lead 1 ruled it (L-7285). The receiving tasks of `coverage_ext` and `utilities_ext` are lead 1's ruling L-7286.

## Context

S3-T24 carries S2-T19's display constituent (decision 0173): every released source of S2-T19 shows the visitor its credit. A credit stands beside a figure. For 63 of the 73 released sources of S2-T19 no page shows a figure, so there is nowhere for the credit to stand and no browser run can prove it. Decision 0198 gives one of the 63, the weekly residential unit sales, its own view. This record is about the other 62, in 13 release tables.

The approved scope draft of the box (S3L2-T24B9SCOPE.b1k, checked again at `1ccc0520f4b1`) found no product read and no page for any of the 62. The same search on main at `ec2505433d3a` finds none.

## Decision

1. **What moves.** For the 62 sources of the tables below, exactly the constituent that S3-T24 holds under decision 0173 item 1. It moves unticked and word for word, each source to one receiving task. Nothing is cut.
2. **How a receiving task was chosen.** From accepted words: the task's own text in TASKS.md, or a decision that names the task for the source. For `coverage_ext` and `utilities_ext` those words alone did not settle it, so L-7286 chose between the tasks they name (item 4). Where several tasks use a family of datasets, the receiver is the task whose words take in the whole family.
3. **The credit goes with the first view, whoever builds it.** Other tasks may show some of these sources earlier: S6-T12 (district cooling), S7-T01 (`hotel_ext`, `survey_ext` and price indices), S7-T02 (`trade_ext`), S7-T12 (`utilities_ext`), S6-T14 (a forecast series) and any map layer of `coverage_ext`. The change that first shows a source to a visitor owes that source's credit, evidence and plants in the same change. The receiving task then cites that evidence for the source.
4. **Two families whose exact use is still unresolved.** For `coverage_ext` (seven sources) and `utilities_ext` (four), this record settles only who owes the visitor's credit. Where and how a page uses them stays unresolved, as row N6 of decision 0098 and the line N6 of OPEN_ITEMS.md say, and S2-T19's fourteenth box is not changed.
5. **What each receiving box says.** The box of item 1, for its own sources. The credit is that of decision 0154 item 3: publisher, basis of use, the publisher's terms in its own words, and the date they were read, from the mounted release's own `source_registry` row.
6. **The gate.** At the slice S3 gate the 62 are moved criteria under PLN-32 and TST-280, for this constituent and these sources only. The gate record lists them as moved, never as met. In slices S6 and S7 the new boxes are ordinary criteria of their tasks.
7. **Figures split by sex, nationality or municipality.** They stay Public facts in the source's own categories and on its own geography, with source and year, and are never joined to a synthetic record (rule 10).
8. **What still holds S3-T24's box open.** This record's acceptance, and the credit proofs of the sources that do have a view. This record ticks nothing.

## The credit wording

Every word below is the registry's, unchanged. The three texts differ in the publisher's words, the basis or the date.

**T1** — basis `dataset`, terms read on 2026-11-15:

> The Open Data License outlines the terms and conditions governing the use, reuse, and sharing of datasets published through the State of Qatar's Open Data Platform.
>
> The license is based on the Creative Commons Attribution 4.0 International (CC BY 4.0) license, allowing users to access, download, analyze, modify, and reuse open data for both commercial and non-commercial purposes, provided that proper attribution to the data source is maintained.
>
> Except as otherwise provided, the contents of this website shall not be reproduced, republished, uploaded, posted, transmitted or otherwise distributed in any way, without the prior written permission of National Planning Council.

**T2** — basis `owner_decision`, terms read on 2026-11-14:

> If not stated otherwise, it must not reproduce, republish, upload, send, distribute or publicly display or edit the contents of this website without the prior written consent of through the Ministry of Finance

**T3** — basis `portal_terms`, terms read on 2026-11-15:

> The license is based on the Creative Commons Attribution 4.0 International (CC BY 4.0) license, allowing users to access, download, analyze, modify, and reuse open data for both commercial and non-commercial purposes, provided that proper attribution to the data source is maintained.

If a registry row has changed by the time its view is built, the view shows the row of the release that is mounted then.

## The 62 sources that move

### S6-T02: the network-coverage context of the site answer (journey D2)

Binding words: Ruling L-7286 item 2. Its basis: decision 0040's audit row for `coverage_ext` names S6-T02 for "D2 source-grain network-coverage context"; document 03 gives "coverage context in D2" as the use of `pub_coverage_ext`. S3-T12, the other task of that audit row, shows no figure of the family.

| Source key | Publisher | Terms |
|---|---|---|
| `coverage_ext/electricity-network-coverage` | KAHRAMAA | T1 |
| `coverage_ext/electricity-network-coverage-by-municipality` | KAHRAMAA | T1 |
| `coverage_ext/proportion-of-mobile-network-coverage-at-least-2g-and-at-least-3g-by-gender` | Communications Regulatory Authority | T1 |
| `coverage_ext/proportion-of-mobile-network-coverage-at-least-2g-and-at-least-3g-by-gender-and-municipality` | Communications Regulatory Authority | T1 |
| `coverage_ext/sdg-9-c-1-proportion-of-population-covered-by-a-mobile-network-by-technology` | National Planning Council | T1 |
| `coverage_ext/water-supply-coverage` | KAHRAMAA | T1 |
| `coverage_ext/water-supply-coverage-by-municipality` | KAHRAMAA | T1 |

### S6-T10: the bank credit beside the property-price trend (card C41, the `price_measures` card)

Binding words: S6-T10, amendment of decision 0023 item A8: "the growth of bank credit by sector beside the sector's growth"; amendment of decision 0045: "the property-price trend sits beside bank credit by activity". Decision 0098 item 5 names S6-T10 for `pub_bank_credit`.

| Source key | Publisher | Terms |
|---|---|---|
| `bank_credit_act/local-banks-credit-by-economic-activity` | National Planning Council | T1 |

### S7-T07: the hotel context among the Public customer segments of the customer finder

Binding words: S7-T07, sub-step **held size and population questions**: "confirmed hotel_ext to their source-grain context classes".

| Source key | Publisher | Terms |
|---|---|---|
| `hotel_ext/number-of-hotel-beds-by-hotel-class` | National Planning Council | T1 |
| `hotel_ext/number-of-hotel-guests-and-nights-of-stay-by-month` | National Planning Council | T1 |
| `hotel_ext/number-of-hotel-guests-and-nights-of-stay-by-nationality` | National Planning Council | T1 |
| `hotel_ext/number-of-hotel-rooms-by-hotel-class` | National Planning Council | T1 |
| `hotel_ext/number-of-hotels-by-hotel-class` | National Planning Council | T1 |
| `hotel_ext/number-of-hotels-rooms-and-beds-by-hotel-type` | National Planning Council | T1 |

### S7-T08: the graduate, trainee and jobseeker context of the labour-market view

Binding words: S7-T08, sub-step **held labour-table questions**, names `talent_ext` and `jobseekers`.

| Source key | Publisher | Terms |
|---|---|---|
| `talent_ext/education-statistics-number-of-graduates-of-private-colleges-and-universities-by-educational` | National Planning Council | T1 |
| `talent_ext/education-statistics-number-of-graduates-of-public-colleges-and-universities-by-academic-degree` | National Planning Council | T1 |
| `talent_ext/education-statistics-number-of-graduates-of-public-colleges-and-universities-by-educational` | National Planning Council | T1 |
| `talent_ext/education-statistics-number-of-graduates-on-scholarships-abroad-by-field-of-study-and-gender` | National Planning Council | T1 |
| `talent_ext/total-students-on-scholarships-at-home-and-abroad-by-degree-and-gender` | National Planning Council | T1 |
| `talent_ext/trainees-at-the-private-training-centers-by-employment-status-gender-nationality-and-field-of` | National Planning Council | T1 |
| `talent_ext/trainees-at-the-private-training-centers-by-field-of-training-gender-nationality-and-age-groups` | National Planning Council | T1 |
| `jobseekers/qatari-unemployed-15-by-gender-and-willingness-to-work-quarterly` | National Planning Council | T1 |
| `jobseekers/qatari-unemployed-15-not-willing-to-work-by-reason-quarterly` | National Planning Council | T1 |
| `jobseekers/qatari-unemployed-15-with-secondary-education-and-training-quarterly` | National Planning Council | T1 |
| `jobseekers/unemployed-qataris-15-years-and-above-by-gender-and-whether-offered-work-in-private-sector` | National Planning Council | T1 |
| `jobseekers/unemployed-qataris-15-years-and-above-by-gender-and-willingness-to-work-in-private-sector` | National Planning Council | T1 |
| `jobseekers/unemployed-qataris-15-years-and-above-with-secondary-education-who-attended-training-programs-by` | National Planning Council | T1 |
| `jobseekers/unemployed-qataris-less-than-secondary-by-gender-and-readiness-to-train-for-craft-work0` | National Planning Council | T1 |
| `jobseekers/unemployed-qataris-not-willing-to-work-in-the-private-sector-by-gender-and-reasons` | National Planning Council | T1 |
| `jobseekers/unemployed-qataris-with-secondary-education-and-training-courses-refusing-work-in-private-sector-by` | National Planning Council | T1 |

### S7-T09: the public tenders of the partner and supplier finder

Binding words: S7-T09, first box: "tenders from the visitor-readable public portal confirmed in S2-T13 are shown in full whatever its terms".

| Source key | Publisher | Terms |
|---|---|---|
| `tenders_pub` | Ministry of Finance | T2 |

### S7-T10: the physical-growth context and the construction pipeline of "Where to grow"

Binding words: S7-T10: "building permits and completion certificates show the construction pipeline by municipality", and its amendment of decision 0045, which names district cooling and completions. Decision 0098 (**Box carry ledger**, row Cooling) and decision 0040's audit bind `dcool_capacity` and `completions_ext` to S7-T10. For `utilities_ext`, ruling L-7286 item 1. Its basis: decision 0040's audit row names S7-T10 for "D1/D6 utilities/capacity context"; document 04 gives "utility context by area in D6"; the amendment of decision 0045 places zone electricity and district cooling beside one another.

| Source key | Publisher | Terms |
|---|---|---|
| `dcool_capacity/design-cooling-capacity-by-status-municipality-and-sector-tr` | National Planning Council | T1 |
| `utilities_ext/operational-peak-district-cooling-load` | KAHRAMAA | T1 |
| `utilities_ext/sectoral-electricity-consumption-mwh` | KAHRAMAA | T1 |
| `utilities_ext/total-electricity-consumption-by-sectors` | KAHRAMAA | T1 |
| `utilities_ext/total-water-consumption-by-sectors` | KAHRAMAA | T1 |
| `completions_ext/building-completion-certificates-issued-by-type-of-certificate-and-month` | National Planning Council | T1 |
| `completions_ext/building-completion-certificates-issued-by-type-of-certificate-and-month-al-daayen-municipality` | National Planning Council | T1 |
| `completions_ext/building-completion-certificates-issued-by-type-of-certificate-and-month-al-khor-and-al-thakhira` | National Planning Council | T1 |
| `completions_ext/building-completion-certificates-issued-by-type-of-certificate-and-month-al-rayyan-municipality` | National Planning Council | T1 |
| `completions_ext/building-completion-certificates-issued-by-type-of-certificate-and-month-al-shahhaniya-municipality` | National Planning Council | T1 |
| `completions_ext/building-completion-certificates-issued-by-type-of-certificate-and-month-al-shamal-municipality` | National Planning Council | T1 |
| `completions_ext/building-completion-certificates-issued-by-type-of-certificate-and-month-al-wakrah-municipality` | National Planning Council | T1 |
| `completions_ext/building-completion-certificates-issued-by-type-of-certificate-and-month-doha-municipality` | National Planning Council | T1 |
| `completions_ext/building-completion-certificates-issued-by-type-of-certificate-and-month-umm-slal-municipality0` | National Planning Council | T1 |

### S7-T11: the import and export context of "Serving the region" (card C13)

Binding words: Decision 0040's audit row for `trade_ext` names S7-T11 first; document 07, **Public trade and benchmark method inputs — decision 0040**, puts `trade_ext` in card C13 of S7-T11; S7-T11 itself asks for "the import context".

| Source key | Publisher | Terms |
|---|---|---|
| `trade_ext/imports-by-nature-of-items-and-year` | National Planning Council | T1 |
| `trade_ext/imports-by-utilization-of-items-and-year` | National Planning Council | T1 |
| `trade_ext/qatar-export-statistics-2019-2024` | National Planning Council | T1 |
| `trade_ext/qatar-imports-2014-2018` | National Planning Council | T1 |

### S7-T12: the national benchmark context of the market entry pack

Binding words: S7-T12, sub-step **national benchmark context**, names `fdi_stats`, `survey_ext` and `price_ext`.

| Source key | Publisher | Terms |
|---|---|---|
| `survey_ext/hotels-and-restaurants-statistics-production-value-by-type-of-revenue-and-main-economic-activity` | National Planning Council | T1 |
| `survey_ext/hotels-and-restaurants-statistics-transformational-revenues-by-revenue-item-and-main-activity` | National Planning Council | T1 |
| `survey_ext/hotels-and-restaurants-statistics-transformational-revenues-by-revenue-item-and-main-activity0` | National Planning Council | T1 |
| `survey_ext/production-value-hotels-and-restaurants-type-of-revenue-and-main-economic-activity-less-10-employees` | National Planning Council | T1 |
| `survey_ext/production-value-of-hotels-and-restaurants-type-revenue-economic-activity-10-employees-and-more` | National Planning Council | T1 |
| `survey_ext/revenues-hotels-restaurants-current-activity-by-revenue-item-and-main-activity-10-employees-and-more` | National Planning Council | T1 |
| `survey_ext/revenues-of-current-activity-by-revenue-item-and-main-activity-hotels-and-restaurants` | National Planning Council | T1 |
| `survey_ext/transformational-revenues-by-revenue-item-and-main-activity-establishments-with-10-employees-or-more` | National Planning Council | T1 |
| `price_ext/machinery-and-equipment-price-index-mepi` | National Planning Council | T1 |
| `price_ext/producer-price-index-ppi` | National Planning Council | T3 |
| `price_ext/producer-price-index-ppi-by-activity-monthly` | National Planning Council | T1 |
| `fdi_stats/foreign-direct-investment` | National Planning Council | T1 |
| `fdi_stats/sdg-17-3-1-foreign-direct-investment-inflows` | National Planning Council | T1 |

One key needs a word of explanation. Decision 0040 says that the "earlier 2014–2018 imports have no confirmed source id/table and remain outside version 1". Its row for `trade_ext` left that confirmation to S2-T19. S2-T19 has since registered `trade_ext/qatar-imports-2014-2018` with the table `pub_trade_ext`, so the row's task applies to it.


## The evidence each receiving task owes

One browser run, on the built page and a mounted invented release that holds the task's source keys. For **every** key in the task's table it opens the source chain from the figure and reads the four credit fields against that key's own registry row, through the two projections decision 0154 item 3 names. English and Arabic are both run.

The plants are those of decision 0154 item 5. Each is red with the fault and green without it. Each is planted on at least one key of every release table the task receives, except P5, which is one guard for the whole product.

| Plant | The fault at the receiving view |
|---|---|
| P1 | The key's credit is removed while its figure stays |
| P2 | `retrieved_on` is shown as the date the terms were read |
| P3 | The credit fields come from another source's row |
| P4 | The family's name (the part before the slash) is credited in place of the released key |
| P5 | The product reads the custodian registry for a credit |
| P6 | The source is hidden, cut short or limited because of its terms or basis |
| P7 | An unknown credit property enters the projection |
| P8 | A `terms to be read` or `pending` literal is shown as a date |

`tenders_pub` has no family above it, so P4 cannot be planted on it; S7-T09 owes the other seven. P6 matters most there, because its basis is `owner_decision`. In S7-T12, P6 is also planted on `price_ext/producer-price-index-ppi`, whose basis is `portal_terms`.

## Consequences

- S3-T24 no longer waits for 13 tables of figures that no S3 task shows.
- Until its view is built, no visitor sees a figure of any of the 62, and so none is shown without its credit.
- A reader who later sees S3-T24's box ticked must read its line of this record to know which credits were not yet built.

## What would change this decision

A page of slice S3 that is found to show a figure of one of the 62. That source then returns to S3-T24.

## Sources

- L-7285 items 1 to 6 and L-7286 items 1 to 6, 2026-12-23.
- Decisions 0023 (items A8 and A10), 0040, 0045, 0098, 0154, 0173 and 0198.
- `custodian/publicdata/sources.yaml` for the publisher, basis, words and date of each key, and for its release table.
- TASKS.md, S3-T12, S3-T24, S6-T02, S6-T10, S6-T12, S6-T14, S7-T01, S7-T02 and S7-T07 to S7-T12; document 03, the rows of `pub_coverage_ext` and `pub_utilities_ext`; document 04, the rows of the two families and PUB-108; document 07, **Public trade and benchmark method inputs — decision 0040**; document 12, TST-165, TST-168 and TST-280; document 14, PLN-32; OPEN_ITEMS.md, the line that begins "N6 — BOUND within scope".
- The scope draft S3L2-T24B9SCOPE.b1k. The search before writing covered the hosted pull requests, main, the local clones, the knowledge base and the held data index, and found no earlier record for these sources.
