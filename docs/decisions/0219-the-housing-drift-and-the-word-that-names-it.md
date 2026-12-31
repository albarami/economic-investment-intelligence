# Decision 0219: The housing drift is an assumed value, and how it moves the housing margins

| | |
|---|---|
| Status | Proposed. Lead 1 accepted its content as a proposal on 2026-12-23. It takes effect when this record merges after an independent read by a maker other than its writer. It claims no generator, test or passed check |
| Date | 2026-12-24 |
| Owner | Lead 1 |
| Amends | [Decision 0050](0050-the-homes-of-the-generated-workers.md) item 2, last point, for one word on one entry. [Document 05](../05_SYNTHETIC_WORLD_AND_SIMULATION.md): the row `pop.housing_split_drift` of section 3.1 and one paragraph of section 9. [TASKS.md](../../TASKS.md): one amendment line each under S4-T03 and S4-T12. The [decision index](../README.md) by one row |
| Does not amend | Check F3, which stays exact; any tolerance, range, sweep or default; `pop.housing_split`, `pop.municipal_total` and `pop.occupation_by_zone`; every value of [decision 0062](0062-the-tolerances-of-the-calibration-fit.md); any privacy rule; AGENTS.md and CLAUDE.md |
| Purpose | Settle, before anything is built, five points of the drift that no document sets, and remove a contradiction between two texts |
| Read first | Document 05 sections 3, 3.1, 5 and 9 (SYN-08, SYN-34, SYN-69, SYN-83); decision 0050 item 2; decision 0062, binding conditions 1 and 6 |

## Context

F3 compares the housing classes of each municipality with the 2020 shares on the 2025 totals, "plus drift". The drift is one entry of the calibration manifest: 0 points by default, from minus 5 to plus 5, with the sweep -5, 0 and +5. Two things stand in the way of building it.

**No text says how the drift works.** Document 05 gives its size. It does not say which class moves, what gives way, what happens below zero, how whole people are rounded, or which people are counted.

**Two texts name its status differently.** Document 05 section 3.1 calls it ASSUMED. Decision 0050 item 2 says that `pop.housing_split`, `pop.housing_split_drift` and `pop.occupation_by_zone` "stay ANCHORED". One entry has exactly one status (SYN-69), and no published figure gives a split after 2020.

## Decision

1. **The word.** `pop.housing_split_drift` is ASSUMED, as document 05 has it. `pop.housing_split`, the 2020 split, stays ANCHORED. In decision 0050 item 2 the drift leaves the list of anchored entries; the rest of that sentence holds. The housing margin of 2025 is worked out from the split, the drift and the 2025 total. It is a derived value and never an entry of the manifest (SYN-83). It still governs over `res.labour_accommodation_share.*`, as decision 0050 orders.
2. **The class.** The drift is a number of percentage points. It is divided by 100 once and added to the share of `labour_accommodation` in every municipality.
3. **What gives way.** The same points are taken from `family_housing`. `institution` keeps its share. The shares still add up to one, so every municipality keeps its total.
4. **No share outside zero to one.** If the drift would bring a share of any municipality below zero or above one, the run is refused with the reason `housing_share_out_of_range`. Nothing is cut to zero. A sweep run that is refused stands in the report of SYN-08 as refused.
5. **Whole people.** Each municipality is rounded once. Share times total gives the exact number for each class; the whole part is taken first; the people left over go to the classes with the largest remainders. At equal remainders the order is `family_housing`, `labour_accommodation`, `institution`.
6. **Who is counted.** The 2020 shares are taken over every person that the census table counts in the municipality. The level is every resident of 2025; in a sweep run at a reduced scale it is every resident of that run. It is never the number of residence rows, which exist only for the persons of the employment feed. F3 reads the people table before SYN-33 gives anyone the class `unknown`.

## Reasons

- **The class (2):** document 05 speaks of the share that was 60.0% in 2015 and 46.6% in 2020. That is the labour-camp share, as decision 0050 item 2 names it.
- **What gives way (3):** a drift added to every class would change the total of the municipality. Public housing and institutions together accounted for 2,853 people in 2020, too few to give up points.
- **The refusal (4):** a cut would change the assumed drift without a word. Decision 0050 item 1 treats refused sweep runs in the same way.
- **Rounding (5):** document 05 section 9 asks for exact margins in whole people. By this rule no class is off by a whole person, and the total holds.
- **The count (6):** people of class `unknown` would otherwise be missing from all three exact margins.

An invented example: a municipality has 1,000 residents, 600, 300 and 100 in the order of item 5. At +5 points the margins are 550, 350 and 100; at -5 points 650, 250 and 100. Five residents in two equal halves become 3, 2 and 0.

## Consequences

- **F3 proves the arithmetic only.** Its target comes from the table that also sets the margins, so it is no independent check of the split.
- **S4-T03** builds the margins by items 2 to 6 and writes the entries `pop.housing_split`, `pop.housing_split_drift` and `pop.municipal_total` into the manifest. It also builds the people table of all residents. S4-T12 keeps the sole right to write the values of decision 0062.
- **S4-T12** works out the target of F3 again from the same summed file.
- **A sweep end can be refused.** In a municipality with less than 5% in labour accommodation, or in family housing, at least one end of the sweep is outside the range. The report then says so for the whole run.
- **F3 stays withheld** until lead 1 has confirmed the fields, the enumerated-person counts, the household types and the places of the census table in a dated note. This record confirms none of them.

## Not decided here

- **Residence or presence.** Whether the table's place is where people live or where they were on census night is open. If it is presence, F3 stays withheld until a further record accepts that.
- **The grouping** of public housing with institutions stays the assumption that document 05 names.

## Rejected

- **Drop the drift until a new split is published.** The share moved by more than 13 points in five years, so the sweep has a use.
- **Call the drift ANCHORED.** No source gives it.

## Change triggers and rollback

A published split after 2020, or another default, range or sweep, needs a new decision record. To roll back, revert this record and its four amendments in one reviewed pull request.

## Addition of 2026-12-31: what the census table counts

This is the dated note that the Consequences of this record ask for. It confirms the table and the four points that the record asks for, from the publisher's titles, the source registry and the reader of the table. It changes no value, tolerance, item or box, and it does not make F3 pass.

1. **The table.** `census_hh_type_2020`, "Population by type of household, gender and place of residence on the census night, December 2020", National Planning Council, CC BY 4.0. It feeds `pub_census_night_people`.
2. **The fields.** Year, place, household type, gender and value; the place, the type and the gender each stand in Arabic and in English. The two rows for women and men are added up before a row is kept, and no split goes further.
3. **What is counted.** Persons who were counted on the census night, not households and not dwellings. Only the years 2015 and 2020 are loaded; the other years repeat one of these, and 2014 is left out because the source does not explain it.
4. **The household types.** There are three: households, labour camps, and public housing. They stand for `family_housing`, `labour_accommodation` and `institution`. That public housing stands for institutions stays the assumption named under "Not decided here".
5. **The places.** The municipalities of the census. The publisher calls the field the place of residence on the census night. That is where a person was counted that night. It is not shown that this is the usual home.

Point 5 leaves the first question under "Not decided here" open, so F3 stays withheld until a further record accepts the count of that night as the base of the 2020 shares. The two zone tables of the same census, `census_zone_hh` and `census_zone_lab`, are not covered by this note: their unit is not stated by the source, and they give no number of persons.

## Sources

- The plan S4L2-T12HHFITFIX.p2, section 3, approved by S4L2-T12HHFITFIXRD.rv1 on 2026-12-23 (project records held outside this repository), and lead 1's answers to its questions of the same day.
- Document 05 sections 3.1, 5, 8 and 9; decisions 0050 and 0062.
- The public figures are those of document 05 section 3.1, source [S5]. No held data was read for this record.
