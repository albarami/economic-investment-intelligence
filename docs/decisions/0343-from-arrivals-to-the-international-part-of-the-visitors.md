# Decision 0343: From arrivals to the international part of the simulated visitors

| | |
|---|---|
| Status | Proposed, 2027-01-01; approved by a reader of another maker. Nothing here is in force, and no entry is switched on. The arithmetic of items 1 to 3 and 7 to 11 is written in `custodian/src/eii_custodian/mobility/arrival_ratio.py`; no program calls it |
| Date | 2027-01-01 |
| Owner | Lead 2 |
| Decided by | Question A of decision 0313: the main advisor and the observer together, 2027-01-01, for the row 2024 and as 2024 only; an earlier word for the row 2025 was withdrawn the same day. All else is open; the assumed stay is the writer's proposal |
| Would amend | Row M3 of [decision 0313](0313-an-entry-computed-at-build-time-names-its-function.md); [document 05](../05_SYNTHETIC_WORLD_AND_SIMULATION.md): one row in section 3.1 and one sentence in section 12.8 |
| Does not amend | SYN-76, SYN-83 and SYN-89; decisions [0324](0324-the-unit-of-the-published-visitor-tables-is-arrivals.md) and [0330](0330-the-stay-of-a-visitor-and-two-forms-of-a-computed-entry.md); every trip rate and day factor; any tolerance or box of TASKS.md; row M4, the group of a visitor who is not international |
| Purpose | Say how a published number of arrivals becomes a part of the visitors whom the simulation already holds, with as few assumptions as possible and with a refusal where the two do not fit |
| Read first | Decision 0313, rows M1 to M5; decisions 0324, 0330 and 0334; document 05 sections 12.4 and 12.8 |

## Context

SYN-89 anchors the share of international visitors on a public number of arrivals. Arrivals are events in a period. The simulation holds people present in an hour and trips on a day. Decision 0313 asks for three conversions, each an assumption of its own: an area, a length of stay, and trips for each arrival. Today's program asks for an assumed share for every cell.

Two of the three are not needed. The simulation already decides where its visitors are and how many trips they make. A second, free number for either could contradict the first.

## What the public table holds

Qatar Tourism, "Visitor Arrivals Trends by Mode of Transport (Air, Land, Sea)", CC BY 4.0, fetched 2026-12-05. SHA-256 of the data begins with `64d28c94ddd8`; the description is a file of its own, `8475578a7405`.

| Year in the table | Air, land and sea | Sum | What the publisher says elsewhere |
|---|---|---|---|
| 2024 | all three | 5,050,811 | 5,076,640 for the year, with 56, 37 and 7 percent by air, land and sea, which are the shares of this row |
| 2025 | all three | 1,502,956 | 5.1 million for the year; "over 1.5 million" for January to March, with 51, 34 and 15 percent by air, land and sea, which are the shares of this row |

So the row "2025" is most probably the first quarter. The table does not say so, and neither the row nor a multiple of it is used. The row 2024 is 25,829 below the publisher's total, which is 0.509 percent of that total; the cause is not stated.

The writer found no newer whole year in a table that a program can read. The look was on 2027-01-01, and it left no dated copy with a hash, so nothing in this record rests on this paragraph. The table had the same 20 rows then. The two tables of the National Planning Council by mode and by region were changed on 2026-12-23 and 2026-12-27; they are now one row for each month and still hold June to November 2024 only. Its quarterly table by port of entry ends in 2023 and counts arriving travellers of every nationality, Qatar's own among them, not visitors. The whole year 2025 stands in a report of Qatar Tourism, as 5.1 million and rounded shares. Taken as a year, the row 2025 would make the result about a quarter of its size. Neither the reader of the arrivals table nor the comparison of the visitors by municipality (F20) asks whether a row covers its whole year.

## Decision, if accepted

1. **The year is 2024, and it stands for 2024 alone.** The row 2025 is not used, nor a multiple of any row. The year 2024 lies inside the reference period (SYN-12). The three modes are added once each. No other publisher's number is added to it or put in its place.
2. **A period needs words and a comparison; neither is enough alone.**
   - The words: the declaration names the first and the last day that the number covers, and the publisher's text that shows it, with page, date and hash. For 2024 that is the field's own description, "for that year", and the publisher's release on the year 2024 with its total and its three shares.
   - The comparison: where the publisher gives a total for the whole year, a row that differs from it by more than five percent is refused as a whole year. The five percent are a rule of this record without a source.
   - The row 2025 shows why both are asked for: the same words stand at it, and its sum is 29 percent of the publisher's year. And a row that comes close to a total is not proved whole by that.
3. **One national ratio.** For one period:

   > mean international visitors present = arrivals × length of stay ÷ nights of the period
   >
   > ratio = mean international visitors present ÷ mean visitors present in the simulation (section 12.8, all municipalities)

   It is worked out exactly and never rounded on the way.
4. **Place: the simulation's own.** The ratio applies to the visitors of every cell alike. So the international part lies over the municipalities as `mob.visitor_share_by_municipality` lays the visitors, and inside a municipality as the generator lays them. It is not evidence of its own: that the two patterns agree follows from this rule and is never reported as a passed check.
5. **Trips: the simulation's own.** The ratio applies to the visitors' trips of every flow alike. Both parts then make the trips of `mob.trip_rate.visitor`, with the same factors for Friday, Saturday, summer and National Day. The factors stand on both sides and cancel. No entry for trips of an arrival is written. Trips of an arrival, where someone asks, are the daily rate times the days of the stay, summed over the kinds of day; that is a derived number and no input.
6. **Season: the simulation's own.** The arrivals of a year are spread over the months as `mob.visitor_month_shape` spreads the visitors. That is an assumption, and the lineage says so.
7. **Length of stay.** With a valid anchor of decision 0330 it is the derived length of that record. Without one it is a new entry:

   > `mob.visitor_stay_assumed` | ASSUMED | 2 days (1 to 4; sweep 1/2/4) | no public source for arrivals

   Two days is close to the 1.8 nights of the table that decision 0330 reads; the ends are a factor of two down and up, as in that record, and hold the 3.5 nights of the annual report. They are no bounds that anyone observed. The writer had seen the table of the next section before proposing them; the reader is asked to judge the value with that in mind. Only one of the two forms is in use at a time.
8. **Above one, it refuses.** A ratio above one means more international visitors than visitors. The declaration refuses with one closed word. Nothing is cut down to one, nobody is added, and no other value is tried in its place.
9. **Zero stays zero.** A cell or flow without visitors has no international part. A country without simulated visitors has no ratio, and the declaration refuses.
10. **Two sums, apart; rounding last.** The ratio is applied to exact counts; whole people are made once, at the end, by the division that the program has already, and a cell can then differ from the exact part by less than one person. Over all cells of an hour the international part is the ratio times the visitors present. Over all flows of a day it is the ratio times the visitors' trips. Neither is worked out from the other, and the length of stay enters once, in the ratio.
11. **The sweep shows refusals.** Every combination of the sweeps of stay, rooms and guests is run. A refused one is listed as refused and never left out. The central one must not refuse.

## Why one national check is enough

Let R be the ratio, v the simulated visitors of a cell in an hour, and f the visitors' trips of a flow on a day.

- Laying the international visitors over the home cells as the generator lays its visitors gives R times the visitors of each home cell, for both use the same shares.
- What follows, the hour, the kind of day, the season, the trip rate and the choice of a destination, multiplies both by the same numbers. So the international part of a cell is R × v and of a flow R × f.
- Where v or f is zero, both are zero, and no division by v or f is made.
- R × v is above v exactly when R is above one and v is above zero. So the check of every cell and the one national check give the same answer, as long as any visitor is simulated.

A program of the lead worked both ways over 4,000 invented countries with one to six cells, cells and flows without visitors, four kinds of day, several hours and different destinations: 3,121 fitted, 206 refused, 673 had no visitor at all; no difference in exact numbers, and after rounding by the project's own `allocate` at most half a person in a cell.

This holds only while the area, the trips and the season follow the generator. An area of its own for the arrivals would need the check in each cell again.

## What the figures say today

A calculation of the lead for this decision, no result of the product: 196 hotels and hotel apartments of 2024, occupancy 0.67943 (shown elsewhere as 0.68) from April 2024 to March 2025, arrivals of 2024 over 366 days.

| Rooms and guests (decision 0334) | Simulated visitors on a mean day | Ratio at 1, 2 and 4 days | Ratio is one at |
|---|---|---|---|
| 180 and 1.0 | 23,970 | 0.58, 1.15, 2.30 | 1.7 days |
| 203 and 1.4 | 37,846 | 0.36, 0.73, 1.46 | 2.7 days |
| 240 and 2.0 | 63,921 | 0.22, 0.43, 0.86 | 4.6 days |

Three of these nine refuse. Qatar Tourism's annual report of 2025 gives on page 9, beside the room nights sold, "ALOS YTD" 3.5 nights. The main advisor opened it on 2027-01-01; the writer of this record did not. It is a number of the hotels and not of all arrivals. The table of guests and nights that decision 0330 reads gives 1.8 for 2023. The two differ by a factor of two, and at 3.5 the central row refuses as well (1.28). So the length of stay decides whether this declaration can be used at all, and no value is chosen for the reason that it passes. The reason lies in what is counted: the simulated visitors sleep in hotels, while arrivals may also hold people who stay with family or leave the same day. The publisher does not say (decision 0324).

The simulated visitors in this table rest on rooms and on an assumed number of guests in a room. So the table says how sensitive the ratio is. It is no limit for the nights that arrivals spend outside hotels.

## What a test must show

| Check | Planted fault that must turn it red |
|---|---|
| One small country by hand: two municipalities, three cells, two flows, a ratio of 2/5 | The ratio is rounded |
| The sum over cells and the sum over flows, each against an oracle in whole numbers | The stay is multiplied into the flow once more |
| A ratio just above one refuses, exactly one passes | It is cut down to one |
| A cell without visitors, a country without visitors | A zero is replaced by an equal share |
| Friday, Saturday, summer and National Day give the same ratio | A day factor is put on one side only |
| A row of a quarter, called a year, refuses; so does a row close to the total without the publisher's words for its days | The days of a whole year are taken; the closeness alone is taken as proof |
| Each mode is added once; a row "total" refuses | A total is added to the three |
| Each value of each sweep reaches the presence, and a refused one is listed | The refused one is left out of the report |
| No text calls the municipal pattern a passed check | The pattern is added to the scorecard as a fit |

## Not settled here

- Which group a simulated visitor has who is not international. Today `splits.py` gives every simulated visitor the group `international_visitors`. That is row M4 of decision 0313.
- Whether an arrival is a person who stays a night. Decision 0324 keeps the question open beside the number.
- The program: the assumed share for each cell falls away, and the wiring is row M5.

## Alternatives

- **An assumed share for every cell, as the program has it.** Not proposed: thousands of numbers without a source.
- **A free number of trips for each arrival.** Not proposed: it can contradict the trip rate of the same people.
- **Cut the ratio at one.** Refused: it would hide that the two publics differ.
- **Raise the simulated visitors until they fit.** Refused: their level has its own source and its own check.
- **The year 2025, as a quarter or made up to a year.** Refused: the table gives no days for it, and a year made from a part is an estimate.

## Sources

Qatar Tourism, the dataset page named in decision 0324, and its press releases on the year 2024 ("2024: year of milestones for Qatar Tourism"), on the first quarter of 2025 ("Qatar welcomes over 1.5m visitors in Q1 2025") and on the whole year 2025 ("Qatar Tourism marks 2025 as a year of global milestones"), read 2027-01-01; dated copies with their hash are still to be kept before the entry is switched on. The annual report of 2025, page 9, as said above. Hotels by municipality `b1fd34c065ac` and accommodation data by segment `c0c4b44042b4`, both in the registry, CC BY 4.0.
