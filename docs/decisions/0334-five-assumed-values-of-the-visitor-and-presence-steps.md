# Decision 0334: Five assumed values of the visitor and presence steps

| | |
|---|---|
| Status | The five values are accepted as assumptions by the main advisor on 2027-01-01 at 15:24. Proposed 2026-12-31; approved by a reader of another maker than its writer on 2027-01-01 at 00:46. The values came onto the base branch with pull request 569 at 12:31, which is before the acceptance; this record had asked for the acceptance first. Nothing was built with them in between, and none was changed. The acceptance claims no measurement, no arrival and no box |
| Date | 2026-12-31 |
| Owner | Lead 1 |
| Decided by | The main advisor, on 2027-01-01 at 15:24. Until then the decision was open: the values were the writer's proposal and were put to the reader and the main advisor as such |
| Would amend | [Document 05](../05_SYNTHETIC_WORLD_AND_SIMULATION.md): five rows of its parameter table that say "fixed at slice S1", and its open question 15, which names four of them; the row of the age bands is the fifth |
| Does not amend | SYN-08, SYN-76, SYN-77, SYN-86 and SYN-89; `mob.panel_penetration`; `mob.hotel_occupancy`; [decision 0330](0330-the-stay-of-a-visitor-and-two-forms-of-a-computed-entry.md); any tolerance; any box of TASKS.md |
| Purpose | Give five entries that the programs ask for a value, a range and a sweep, and say for each what stands behind it |
| Read first | Document 05 sections 3.1, 12.8 and 13, open question 15; decisions 0031, 0062 and 0325 |

## Context

Document 05 lists five movement entries as ASSUMED and says that slice S1 fixes them. Slice S1 closed without them, and the manifest does not hold them. The program that spreads visitors refuses without the first two. The other three set when a venue group has a shape, how ages are grouped, and how wide a presence range is.

Two public tables of the registry say something about the first two entries. Neither was used for them so far.

## What the public tables show

All three were read on 2026-12-31 from the files of the registry; the last column gives the first twelve characters of the SHA-256 of the file. All are CC BY 4.0.

| Table | Publisher | What it shows here | File |
|---|---|---|---|
| [Accommodation data by segment](https://www.data.gov.qa/explore/dataset/accommodation-data-by-segment-date-and-key-metrics-supply-demand-occupancy-adr-revpar/), key `hotel_segment` | Qatar Tourism | Row "Qatar+", census columns, April 2024 to March 2025: the rooms of the twelve months add up to 480,153 and the properties to 2,366, which is 202.9 rooms for each property. Over all 135 months from January 2014 the monthly quotient lies between 202.1 and 237.7. By class, in the same twelve months, it lies between 58 and 286 | `c0c4b44042b4` |
| [Hotels, rooms and beds by hotel type](https://www.data.gov.qa/explore/dataset/number-of-hotels-rooms-and-beds-by-hotel-type/), of `hotel_ext` | National Planning Council | Beds for each room, all classes together, 2015 to 2022: between 1.37 and 1.55; 1.38 in 2022 | `6106ea832f21` |
| [Hotel guests and nights of stay by month](https://www.data.gov.qa/explore/dataset/number-of-hotel-guests-and-nights-of-stay-by-month/), of `hotel_ext` | National Planning Council | Its nights, divided by the rooms sold of the first table, move from 0.71 in 2020 to 1.24 in 2023. These ratios leave open whether the two tables count alike. So it gives no number of guests in a room | `d151765dcb08` |

The row "Qatar+" is taken as it is published, not a sum of the classes.

## Decision

1. **The values.** All five are ASSUMED.

| Manifest entry | Value | Range | Sweep | Ground |
|---|---|---|---|---|
| `mob.rooms_per_hotel_facility` | 203 | 180 to 240 | 180, 203, 240 | The value is the quotient above, rounded to a whole room. The upper end holds the highest month of the series. The lower end is the writer's |
| `mob.guests_per_occupied_room` | 1.4 | 1.0 to 2.0 | 1.0, 1.4, 2.0 | The lower end is a limit of arithmetic: a room in use has one guest at least. The value is close to the beds for each room, which is a capacity and no count of guests. The upper end has no source |
| `mob.hourly_shape_min_venues` | 3 | 3 to 5 | 3, 4, 5 | The value stands in [decision 0031](0031-venue-busyness-from-a-provider-interface.md) item 6. It is also the lower end: the tolerance of check F21 leaves one venue out and needs three ([decision 0062](0062-the-tolerances-of-the-calibration-fit.md)) |
| `mob.movement_age_bands` | `six_bands_from_15` | the same word | the same word | One choice alone. The word names the closed list `15-24`, `25-34`, `35-44`, `45-54`, `55-64`, `65+` of document 05; ages below 15 are `other` |
| `mob.range_multiple` | 2 | 1 to 3 | 1, 2, 3 | A rule for showing, not a finding. No source |

2. **Why the first entry stays ASSUMED although a table stands behind it.** The program multiplies the facilities of each municipality by one national number. The table says nothing on a municipality, and hotels differ much by class. That the number holds in each municipality is the assumption. Its source is named in the rule of the entry.
3. **SYN-76 stays as it is.** It lets hotel supply into a generator only as facility counts by municipality. The public table grounds one assumed number of the whole country here; none of its rows enters a generator. If the reader finds that SYN-76 forbids this too, the value stays and its ground is struck out.
4. **What the range multiple does.** With a panel of 10 people in 100 each device stands for ten. An estimate of 1,000 people then has a spread of 100, the square root of 1,000 times 10. With the multiple 2 the range runs from 800 to 1,200, before it is rounded outward. It describes sampling only. It is never called a probability or a confidence level (SYN-77).
5. **The age word and the code must agree.** The bands stand in the code as a closed list already. A test must compare that list with the list the word names. The manifest does not hold a second copy.
6. **Fixed before a simulated row is read.** None of the five is changed after a look at a result. `mob.range_multiple` freezes together with `mob.panel_penetration`, as SYN-77 asks.

## Tests, in the change that builds it

- By hand: 480,153 divided by 2,366, rounded to a whole number, is 203; the example of item 4 gives 800 and 1,200.
- Each of the five missing: the step that needs it refuses. A value outside its range, or not in its sweep: refused.
- The programs refuse these keys today while they are unwritten. The change takes exactly these five out of that list and leaves `name.min_edit_distance` and the event entries in it.
- Planted: rooms and guests exchanged; a minimum of two venues; one age band split in two; a default put into the code. Each must be red.
- The sweep of the first two moves the people present in cells with hotels and leaves workers and residents as they were.

## Limits, said wherever the visitors are explained

- Visitors who stay with family or in a private flat are not in a hotel room. These values say nothing about them.
- Between the outer corners of the first two entries the number of hotel guests moves by a factor of 2.7. The proof page must show it.
- One number of rooms for all municipalities gives too many guests to a place with small hotels and too few to one with large ones.

## Consequences

- The visitor step has every number that it asks for, except the occupancy, which the build computes.
- Box 1 of S4-T05 needs more than this record: nine entries without a value are computed in the build and wait for their functions.
- Of the entries that open question 15 lists, `name.min_edit_distance` and the event entries stay open.

## Alternatives

- **The rooms by class, weighted for each municipality.** No table gives the classes by municipality.
- **The guests from the table of guests and nights.** Refused for the reason above and in decision 0330.
- **A minimum of two venues.** Two venues give a shape ([decision 0325](0325-one-venue-gives-a-count-and-no-shape.md)) but no tolerance for check F21.

## Sources

- The three tables above, with their files.
- Document 05 sections 3.1, 12.8 and 13; decisions 0031, 0062, 0325 and 0330; `custodian/src/eii_custodian/mobility/visitors.py` and `models.py` on the main branch.
