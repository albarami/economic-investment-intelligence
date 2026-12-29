# Decision 0242: The monthly wage numbers: seven manifest keys and the rules of a wage month

| | |
|---|---|
| Status | Proposed. It stays proposed until the source evidence of item 2 is complete. It ticks no box |
| Date | 2026-12-25 |
| Owner | The owner |
| Decided by | The lead's answers of 2026-12-25 to the plan of task S4-T03 Part B, under AGENTS.md rule 46 |
| Amends | Document 05 section 3.1 (seven new `wage.*` rows; the rows `wage.minimum`, `wage.heap_at_minimum`, `wage.allowance_ratio` and `wage.within_cell_sigma`), section 7 (SYN-25, SYN-27 and SYN-29) and section 7.1 (the row Wages); decision 0051 item 2 for employers without December staff, and item 7 for the salary-file identifiers; the S4-T03 amendment line of TASKS.md; the Decision records table of docs/README.md |
| Purpose | Give every number of the monthly wage rows one manifest key with its status, and write down the rules that the plan had to choose. |
| Read first | Decision 0023 item 12; decision 0035 item 3; decision 0050; decision 0051; document 03 section 6.3 (DAT-40 to DAT-47); document 05 sections 3, 3.1, 7 and 7.1; TASKS.md S4-T03 |

## Context

Task S4-T03 Part B makes the monthly wage rows of the invented workers. Decision 0051 fixed their December level and left the monthly parts open. The accepted plan of Part B found four numbers that the rows need and that no manifest entry holds: the size of a drawn deduction, its reason code, the hours of a month and the premium of overtime. Three more numbers stand only inside the text of other rows: the housing amount of QAR 500, the food amount of QAR 300 and the line of QAR 1,300 below which a basic may heap. SYN-02 allows no such number in the code, SYN-06 wants one entry for each, and SYN-07 stops a generator whose key is missing. The plan also met places where two rules of the pack disagree. This record settles both. It changes documents only and claims no built generator, feed or passed gate.

## Decision items

1. **Seven keys enter document 05 section 3.1.**

   | Key | Status | Value (range; sweep) | Source or reason |
   |---|---|---|---|
   | `wage.minimum_housing_allowance` | ANCHORED | QAR 500 a month when the employer provides no housing | Law No. 17 of 2020, as the pack already carries it [S10]; the value leaves the text of `wage.minimum` and gets its own key |
   | `wage.minimum_food_allowance` | ANCHORED | QAR 300 a month when the employer provides no food | the same [S10] |
   | `wage.heap_below` | ASSUMED | QAR 1,300 (1,100 to 1,500; sweep 1,100/1,300/1,500) | the value stands today in the text of `wage.heap_at_minimum`; range and sweep are new and are an ASSUMPTION of this record; not published |
   | `wage.deduction_share_of_basic` | ASSUMED | 5% (1% to 10%; sweep 1/5/10) of basic, for a month in which a deduction is drawn | not published; an ASSUMPTION of this record |
   | `wage.deduction_reason_code` | ASSUMED | The ASSUMED default is the string `99`, and both range and sweep contain the five strings `01`, `02`, `03`, `04`, `99` | one enumerated choice of the wage contract. The pack does not hold the meaning of the five codes, so the choice states no reason for a deduction. The field is never released (document 03 section 6.3) |
   | `wage.overtime_monthly_hours` | ANCHORED | 208 hours a month | the legal **maximum** of 48 ordinary hours a week, Law No. 14 of 2004 article 73, brought to a month by a single-source conversion of this pack with 52 weeks and 12 months, two structural calendar numbers that the row declares; see item 2. Not a measured working time |
   | `wage.overtime_premium` | ANCHORED | 1.25 times the basic wage of an hour | the legal **minimum** for ordinary overtime, the basic wage and 25 percent on top, Law No. 14 of 2004 article 74; the key holds the whole factor 1.25 and not 0.25; see item 2. Not a measured premium |

   `wage.minimum` keeps its value, QAR 1,000 basic a month, and holds no other number (SYN-06). `wage.heap_at_minimum` keeps its share, its range and its sweep; its text points to `wage.heap_below` for the line and to `wage.minimum` for the heaped amount, so that neither number stands in two places.

2. **Hours and premium come from the law and from nothing else.** The source is Law No. 14 of 2004, the Labour Law, in an English copy of the International Center for Not-for-Profit Law, read on 2026-12-25 (address under Sources). The copy is not marked official.
   - *Hours.* Article 73: "The maximum ordinary working hours shall be forty-eight hours per week, at the rate of eight hours per day". This is a limit of the law and not a measured working time. The pack annualises the 48-hour weekly maximum using its declared convention of 52 weeks and 12 months, giving 208 hours per month. **The convention is an ASSUMPTION of this record and not a figure of the law;** the row says so.
   - *Premium.* Article 74 asks for the basic wage of the additional hours and not less than 25 percent of it on top. This is a floor of the law and not a measured premium.
   - *What the two limits do.* The overtime pay of a drawn month is `wage.overtime_share_of_basic` of the basic, and neither key moves it. The two keys give the **hours** that belong to this pay: the share times 208 divided by 1.25. At the default share of 10% that is 16.64 hours. The resulting 16.64 hours are model-equivalent hours under the ordinary minimum premium. They establish no lawful maximum for an individual month or shift: a job with a single day in the month can carry the same hours. The rows and the run report say that the hours are worked out from two limits of the law and are not measured.
   - *What is left out.* The shorter week of Ramadan (at most 36 hours, article 73), the limit of ten working hours a day (article 74), the higher premium of night work (not less than 50 percent, shift workers excepted, article 74) and the pay of the weekly rest day (article 75) are not used, because the generator draws no days, shifts or nights. The copy describes these rules; no row claims that they do not exist or that the drawn hours keep to them.
   - *Before W4,* the part that reads the manifest: complete the independent text comparison and the check for later amendments, register the admitted labour-law source with publisher, dataset, URL, licence, retrieval date, verified payload hash and receipt, and bind both entries to that source ID. Test the single-source conversion and refuse missing evidence with `MANIFEST_SOURCE_CHAIN`. A citation in a document admits neither entry. Until this is done the record stays Proposed.

3. **Decision 0051 governs the level.** `wage.allowance_ratio` and `wage.within_cell_sigma` are no source of any pay level (decision 0051 items 3 and 4). Both entries stay in the manifest and say that the wage generator does not read them.

4. **Standing parts.** Let the gap be reference net minus shaped 2025 basic. The standing allowance is the greater of the gap and the applicable allowance floor: zero for labour accommodation, and housing plus food otherwise. The standing deduction is the allowance minus the gap. Both can be positive, and both remain fixed throughout the spell. Example: a reference net of QAR 3,000 and a basic of QAR 2,400 give an allowance of QAR 800 and a deduction of QAR 200. The employer effect, the flat scale, the minimum, the heaping and the allowance floor move the basic and the standing parts, never the net of the December reference. A standing deduction can therefore appear more often than `wage.deduction_incidence` says; that key counts drawn deductions only. The run report states the number of jobs with a standing deduction.

5. **An earlier year.** The basic of 2024 is the basic of 2025 divided by one plus `wage.nominal_drift`, rounded to the cent and never below `wage.minimum`. The standing parts do not move. Before monthly draws, the 2024 net input is reference net plus 2024 basic minus shaped 2025 basic. The monthly draws are applied to that year's basic, with item 8 governing delayed months.

6. **The class `unknown` takes the allowance floor.** SYN-27 names family-housing workers. A worker whose housing class is `unknown` or `institution` is treated in the same way, so that the legal minimum is never missed. Only `labour_accommodation` counts as housed and fed by the employer.

7. **Working days** are the calendar days of the month that lie inside the job, the first and the last day included. No pay is cut in proportion, because no rule of the pack says so. The eligibility rules of document 03 section 6.3 for a short month are unchanged.

8. **A zero-pay month** (SYN-29) keeps basic, standing allowance and working days, has no overtime, and carries deductions equal to basic plus allowance, so that its net is 0.00. Its `payment_type` is `delayed`: this mark is the arrears pattern that SYN-29 asks for. No later payment row is written, because a second row would break SYN-25 or SYN-26.

9. **Late filing** leaves out whole employer files of December 2025 and of no other month. SYN-25 asks for a record in every open month; SYN-29 governs for that one month. The coverage declaration marks December 2025 `incomplete` in every run, and DAT-45 keeps it out of every release window.

10. **Jobs that ended before December 2025** take the pair of net and basic of one December job of the same activity, occupation group and size class, drawn by a stream of its own. If no such job exists the build stops with `WAGE_LEVEL_UNAVAILABLE`; no neighbouring class and no wider group stands in. An employer without December staff has the size class of its last month with staff; decision 0051 item 2 stays as it is for every other employer. The ended spell is excluded from the December margins. A person is excluded only when present exclusively before December 2025 (SYN-74). A mover with a December job counts under that job's own reference.

11. **One person has one record at one employer in one month.** For generated monthly payroll alone, a duplicate person, establishment and month stops the build with `WAGE_MONTH_REPEATED`. DAT-32, DAT-42 and DAT-44 are preserved for source conformance and linkage. Section 7.1 lets a person who changes employer start the new job in the next month, so two employers in one month do not arise from the flows; if a source ever holds them, there is one record at each.

12. **The salary files take their identifiers.** Part B uses the existing `SYN-F-` kind (DAT-12) through its own collision-free stream, which is not written into the December files. Decision 0051 item 7 authorised none for its own part.

13. **An empty overtime amount in the feed means no overtime.** ASSUMPTION `WAGE_FEED_EMPTY_OVERTIME` of this record: the feed writer alone turns an `overtime_allowance` of zero into an empty field when `extra_hours` of the same record is zero, because DAT-07 refuses a zero in a field that may be empty and asks for a reason beside a blank; the required `extra_hours` of 0.00 is that reason, and a reader that adds or averages overtime takes such a blank as zero and never as unknown. A zero overtime amount beside hours above zero, and a zero housing, food or transport amount, refuse the feed. The monthly rows inside the world keep the number zero.

## What does not change

The December stock and both December CSVs keep their bytes. Only `input_hashes.manifest` changes in canonical `pay_reference.json`, and it must match the new manifest. The exact medians, DAT-40 to DAT-47, the minimum count, every privacy rule, every check and every tolerance stay as they are. No gender, nationality, age or worksite enters a wage row. No wage row is made for a job outside the private sector or in `pop.coverage_exclusions` (SYN-14). No number of this record describes a real employer, and none comes from the owner's calibration tables.

## Tests that must exist

Each with its planted violation (AGENTS.md rule 37): every new key equal to its row of document 05, and a refusal by name for each missing key; the pay-setting expressions, the numeric strings and the former heap constants checked for duplicated parameter values, with independent validation and fit thresholds told apart, and each handed parameter, when changed, changing the intended result; all five reason codes accepted by the manifest reader; a reference pair that needs a standing allowance and a standing deduction at once; the standing parts equal in 2024 and 2025; the floor for `unknown` and `institution`; the days of a job that starts or ends inside a month; the zero-pay month; December left out only by late filing, with every other month and the December reference unchanged; the stop without a donor; a person whose old job ends in November and whose new job starts in December, who counts in the December margins under the new job; the repeated record; the labour-law entries refused without their source evidence. The stock and both December CSVs remain byte-identical: verify `input_hashes.manifest` against the new manifest and compare the canonical `pay_reference.json` after masking only that field, with a planted change of an unrelated metadata field.

## Consequences

- The part of S4-T03 that reads the manifest starts when this record is accepted. The parts that work on values handed in do not wait for it.
- That part also removes the two amounts for the heaping from the constants of the generator: the line is read from `wage.heap_below` and the amount from `wage.minimum`.
- Each ASSUMED key joins the sensitivity sweep of SYN-08. The fit of the resulting pay belongs to S4-T12 (decision 0051 item 6).
- Another maker reviews this record before the part that reads the manifest is built.

## Open items

- The comparison of articles 73 and 74 with a second copy or the official text, and the check for later amendments of the law (item 2).
- The meaning of the five reason codes, until the published layout is read. A later choice changes one manifest value.
- Range and sweep of `wage.heap_below`, and value, range and sweep of `wage.deduction_share_of_basic`: no published figure is known; the fit report of S4-T12 shows their effect.
- How many earlier jobs have no December donor on the full world. Only a full run can tell; the build stops and does not choose.

## Amended passages

- **Document 05, source list, and the source registry:** one entry for the labour law, admitted as item 2 says, with its own retrieval date beside the date of the starting table.
- **Document 05 section 3:** the example entry identifies `wage.within_cell_sigma` as unused.
- **Document 05 section 3.1:** the seven rows of item 1 after `wage.minimum`; `wage.minimum` loses the two allowances from its value; `wage.heap_at_minimum` points to its two keys; `wage.allowance_ratio` and `wage.within_cell_sigma` say that they are not read (item 3).
- **Document 05 section 7:** the introduction is qualified by the December filing exception and uses `salary_month`; SYN-25 names the exception of item 9; SYN-27 names the classes of item 6; SYN-29 names the mark of item 8.
- **Document 05 section 7.1, row Wages:** the standing parts, the earlier year and the donor of items 4, 5 and 10.
- **The earlier statements of unchanged scope** (document 05, the Part A2 paragraph; TASKS.md S4-T03, the amendment of decision 0051) apply to decision 0051 before decisions 0242 and 0243, and say so.
- **TASKS.md S4-T03:** one amendment line that names this record. No box is ticked.
- **docs/README.md:** this record in the Decision records table.

## Sources

- The accepted plan of S4-T03 Part B and the lead's eight answers to it, 2026-12-25 (project records held outside this repository).
- [Decision 0051](0051-the-december-pay-reference.md) items 2, 3, 4, 6 and 7; [decision 0050](0050-the-homes-of-the-generated-workers.md); [decision 0023](0023-ten-additions-and-the-data-rule.md) item 12.
- [03_DATA_CONTRACTS.md](../03_DATA_CONTRACTS.md) section 6.3, DAT-40 to DAT-47; [05_SYNTHETIC_WORLD_AND_SIMULATION.md](../05_SYNTHETIC_WORLD_AND_SIMULATION.md) SYN-02, SYN-06 to SYN-08, SYN-14, SYN-25 to SYN-29 and SYN-74, sections 3.1 and 7.1.
- Law No. 17 of 2020 as the pack carries it [S10]. 
- Law No. 14 of 2004 on the promulgation of Labour Law, articles 73, 74 and 75, English copy, International Center for Not-for-Profit Law, digital legal library, https://www.icnl.org/research/library/qatar_19_qatar_laborlaw_2004/, read 2026-12-25. The sentence of article 73 on the hours is quoted; the percentages of article 74 and the rules left out are given in the words of the reader.
- No calibration table and no real record was read for this draft.
