# Decision 0330: The length of a visitor's stay, and two forms that a computed entry still lacks

| | |
|---|---|
| Status | Accepted as a design by the main advisor on 2027-01-01, on the text whose SHA-256 begins with `ddf73b4e4810`, after a read by a maker other than its writer; the heading of one point was then changed to the words that reader gave. Nothing is switched on by it: the length of stay stays off until the meaning of the published nights is settled. It takes effect when this change is on the base branch. A passage of another document that it names is changed by a change of its own. The acceptance claims no code, no value, no box and no passed check |
| Date | 2026-12-31 |
| Owner | Lead 2 |
| Decided by | Open. Lead 1 answered items 5 and 6 on 2026-12-31, each with the condition that stands there. The main advisor agreed on 2026-12-31 that items 1 to 4 go to an independent read, on the conditions written into items 3 and 4 |
| Would amend | [Document 04](../04_PUBLIC_DATA_PACK.md), the use of `hotel_ext`, and [document 05](../05_SYNTHETIC_WORLD_AND_SIMULATION.md) section 3.1, one row, in the words of items 1 and 2. [Decision 0313](0313-an-entry-computed-at-build-time-names-its-function.md): the length of stay in its row M3 (item 4), its item 3 (item 5) and its items 1 and 2 (item 6) |
| Does not amend | SYN-06, SYN-08, SYN-76, SYN-83 and SYN-89; [decision 0324](0324-the-unit-of-the-published-visitor-tables-is-arrivals.md); the arrivals anchor; the area assumption and the trips for each arrival of row M3; rows M1, M2, M4 and M5; any tolerance or box of TASKS.md |
| Purpose | Let the public table of hotel guests and nights give the length of stay, without saying more than it counts; and close two gaps in the form of decision 0313 that a build has met |
| Read first | Decision 0313, items 1 to 5 and the section on the arrivals anchor; decision 0324; document 05, SYN-83, SYN-86 and SYN-89 |

## Context

**The stay.** To turn arrivals into people present, `declare_international_visitors` multiplies them by a length of stay. Decision 0313, row M3, calls that length an ASSUMED entry and says that no source was found. One stands in the registry: `hotel_ext/number-of-hotel-guests-and-nights-of-stay-by-month`, of the National Planning Council. A function that divides its nights by its guests is built, tested on invented tables and read by another maker, and so is a row for it that is switched off. Two things keep it off. Document 04 lets `hotel_ext` into the simulation only if document 05 lists it, and document 05 does not. And the publisher's words for this table do not settle whether it counts the nights of guests or the nights of rooms; the next section shows them.

**The form.** Decision 0313 lets a function read one kind of reviewed list, and asks for a number for each member of a shape. The hourly shape of the venue groups fits neither. Its reader needs two reviewed lists, and a group with fewer than two venues has a count and no shape ([decision 0325](0325-one-venue-gives-a-count-and-no-shape.md) item 1).

## What the publisher writes

Both texts stand in the catalogue of the national open data portal and were read on 2026-12-31. The last column gives the first twelve characters of the SHA-256 of the answer.

| Table of the National Planning Council | Words of the publisher | Changed on | Answer |
|---|---|---|---|
| [Number of Hotel Guests and Nights of Stay by Month](https://www.data.gov.qa/explore/dataset/number-of-hotel-guests-and-nights-of-stay-by-month/), the table of this record | Of the dataset: "Statistical data on the number of hotel guests and total nights of stay in hotels in Qatar from 2015 to 2022." Of the field `year`: "Reporting year". The field `value` has no text | 2026-11-04 | `f3c1af59eb64` |
| [Number of Hotel Guests and Nights of Stay by Nationality](https://www.data.gov.qa/explore/dataset/number-of-hotel-guests-and-nights-of-stay-by-nationality/), another table | Of the field `foreign_nationalities_nights`: "Number of nights stayed by foreign nationalities" | 2026-04-26 | `c9799249e6be` |

- **Guest or room.** "Total nights of stay" can mean either. The other table counts nights stayed by people, which speaks for guests. It is another table, and no text says that the two count alike. So the question stays open.
- **One year speaks against guests.** The table itself was read on 2026-12-31 (answer `d151765dcb08`). In all twelve months of 2019, and in January 2020, it has fewer nights than guests; in no later month up to December 2023. A person who stays the night counts at least one night. So for 2019 the two columns cannot be guests who stayed and the nights of those guests. Either the nights are those of something else, such as rooms, or the guests include people who did not stay the night. Whether the way of counting changed after that is not said.
- **The cited passage of the publisher's manual does not settle it.** The [Manual of Statistical Definitions, Concepts and Terms](https://beta.npc.qa/EN/statistics/Pages/Manual_Statistical.aspx), read on 2026-12-31 (answer `9ad276a26655`), gives for "Hotel Room Nights Sold": "The number of rooms sold in a specified time period (excluding complimentary rooms)". The passage cited here does not define the nights in this table.
- **The years do not agree.** The description says 2015 to 2022. The registry row of the held file runs from "2019 Guests" to "2023 Nights". Which years are final is not said.

## Decision, if accepted

1. **One new ANCHORED row in document 05, section 3.1:**

   > `mob.visitor_stay_nights` | ANCHORED | nights of hotel guests divided by hotel guests, each summed over the twelve months of the latest complete year of the table; nights for each hotel guest, never a number of visitors and never a statement about arrivals | `hotel_ext`, the table of guests and nights by month (decision 0330)

2. **The use of `hotel_ext` in document 04** gains one sentence: "One table enters the simulation: guests and nights of stay by month, only as nights for each guest (`mob.visitor_stay_nights`, decision 0330)." Every other table of the source stays outside.
3. **What must be there before the entry is switched on.** A reviewed list in the repository holds the twelve month labels and the two labels of the measures, as the table writes them, and beside them the publisher's own words for what is counted, with page, date and file hash. A maker other than its writer reads it. If the words do not say that the nights are those of guests, the entry stays off and the length of stay stays ASSUMED, as decision 0313 has it. The labels "Guests" and "Nights" alone are not such words, and neither are those of another table. A size that fits proves nothing: from more nights than guests nothing is concluded. The other way round it refuses. While any complete year of the file has fewer nights than guests, the entry is refused, unless words of the publisher say from which year on the nights are those of guests; then only years from there on are taken, and none of them may have fewer nights than guests. The function that is built looks at the latest year alone, so this check is still to be built. The same list names the years of the file and the years of the description, and says how the difference was settled; until it is, no latest year is taken.
4. **From hotel guests to arrivals is an assumption, and it is written as one.** The table counts guests of hotels. Whether residents of Qatar are among them is not said. The publisher does not say either whom the table leaves out; people who stay with family and people who leave the same day are possible gaps. Its latest year may differ from the year of the arrivals; the two are compared once both are settled. So the length that the declaration takes is a derived calculation (SYN-83): `mob.visitor_stay_nights` times a new ASSUMED entry `mob.visitor_stay_transfer`, the stay of an arrival over the stay of a hotel guest, a number without a unit. Its value is 1, its range 1/2 to 2, its sweep 1/2, 1 and 2. The lineage names both entries. The result is never called ANCHORED, measured or published.

   The two ends are a stress test by a factor of two, the same factor down and up. They are not bounds that anybody observed, and no source gives them. The rule of the entry says so. They are not chosen or changed after a look at the result; what the sweep does to the presence is reported apart from this reason.

   Without a valid anchor there is no product. Then the length of stay stays the one ASSUMED entry of decision 0313, row M3, and the transfer entry is not written: the assumption is never multiplied in twice.

   The product is exact. Today the declaration takes the length as a decimal number, and a quotient of two counts often has no exact one. So the declaration takes the exact fraction; nothing is rounded on the way.

   Nights and days fit: a period of thirty days has thirty nights, and arrivals times nights for each, divided by the nights of the period, is the mean number who stay the night, on one more assumption: the nights that visitors carry into the period from before are as many as those they carry out of it. An arrival on the last evening counts nights that lie after the period. The lineage says so. It is not the number present at noon.
5. **A function gets one reviewed list; a check may stand in front of it.** Decision 0313 item 3 names one list today, that of the years. It is to read: "a reviewed public list in the repository that its row names". For the hourly shape this is the list that gives each venue its group. That each venue is matched with its place is checked before the call, together with the projection and its receipt, where the program checks it today. If one venue is not matched, or the receipt does not hold, the entry is refused and nothing is computed.
6. **A member may have no shape, in one closed word, and its count decides.** A third kind of result stands beside the number and the shape of decision 0313: for each member of a closed index a count, with its unit, and either a shape over a second closed index or the word `no_shape`. Only a row that declares this kind may use the word; every other row refuses it. The row also names the smallest count with which a member has a shape. Below it a shape refuses, for it would show too few; from it on the word refuses. Every member carries its count, for the second step needs it. The word, the count and that smallest number are part of the digest. The runner never turns the word into a zero or into the flat shape; for the hourly shape the smallest count is two, as decision 0325 item 1 gives it, and only the second step of decision 0313 item 11 gives the flat shape.

## What a test must show

| Check | Planted fault that must turn it red |
|---|---|
| The entry is refused while the reviewed list is missing | The program takes the entry without the list, with labels of its own |
| The entry is refused while the list holds the labels and no words of the publisher for what a night counts | The labels alone are taken as enough |
| The entry is refused when an earlier complete year has fewer nights than guests, the latest has more, and no words of the publisher name a first year | Only the latest year is looked at |
| The entry is refused while the list does not say how the years were settled | The latest year of the file is taken |
| The derived stay is ASSUMED, and its lineage names both entries | The stay of a hotel guest goes into the declaration alone, as ANCHORED |
| Without the anchor the transfer entry is not read, it is not in the lineage, and the length is the assumed one, unchanged; shown with a transfer of 2 | The factor is applied to the assumed length as well; with a transfer of 1 nobody would see it |
| Each value of the sweep reaches the presence of a cell | One value is used for all |
| A stay such as 10 nights for 3 guests goes through exactly | It is rounded to a decimal number first |
| The stay changes presence and no flow | It is multiplied into the trips |
| One venue without a match, and a receipt that does not hold, each refuse, and the function is not called | The check comes after the call |
| The count 1 with a shape refuses, and so does the count 2 with the word | The count is carried and not compared |
| A member without a count refuses | The missing count is taken as 0 |
| A row that does not allow `no_shape` refuses it | The word is let through for every row |
| `no_shape` leaves the runner as the word with its count | It becomes 0, or 1 in every hour |
| The digest equals one worked out apart, from the word, the count and the smallest count | One of the three is left out |

## Open questions

- **Guest nights or room nights**, for the table by month, in the publisher's own words. Neither the catalogue nor the statistics page that it names gives a definition, and the passage of the manual cited above does not define the nights in this table. The answer must also explain 2019, the year with fewer nights than guests.
- **The years**: 2015 to 2022 in the description, 2019 to 2023 in the file.

Until both are answered the entry stays off.

## Alternatives

- **Use nights for each hotel guest as the stay of every arrival, ANCHORED.** Refused: a public number would then vouch for something that it does not count.
- **Keep the length of stay wholly ASSUMED.** It remains the way if item 3 fails. Where a public figure exists, a value without one is the weaker choice.
- **Hand a function several lists.** Not proposed: the runner stays with one form, and the check of the matches exists already.
- **Give a group without a shape the flat shape at once.** Refused: that is a number filled in where none was computed, and it hides the group from the second step.

## Consequences

- No value, weight or shape of the simulated world changes with this record.
- The family of international visitors stays a named gap until all rows of decision 0313, M1 to M5, are closed. This record closes a part of M3 only.
- After it come three small builds, each with its own read: the reviewed list with the row switched on; the derived stay; the word `no_shape` in the runner.

## Not checked

- The yearbooks of the National Planning Council and the reports of Qatar Tourism were not read. A definition may stand there.

## Sources

Decisions 0313, 0324 and 0325; documents 04 and 05; in `custodian/src/eii_custodian/`: `publicdata/series/stay_length.py`, `worldgen/calibration/visitor_stay.py`, `worldgen/computed_run.py`, `mobility/declarations.py`, `mobility/hourly.py`. National Planning Council, table "number of hotel guests and nights of stay by month", CC BY 4.0, by its registry row and the catalogue text above.
