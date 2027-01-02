# Decision 0345: One table of place groups for the simulated trips

| | |
|---|---|
| Status | The groups of the table are accepted by the main advisor on 2027-01-01 at 17:46 and 17:59, as assumed weights of the simulation. Nothing uses them yet: the program that reads the table, its tests and an independent read come first |
| Date | 2027-01-01 |
| Owner | Lead 2 |
| Decided by | The main advisor, on 2027-01-01; the observer agreed the same day |
| Would amend | [Document 05](../05_SYNTHETIC_WORLD_AND_SIMULATION.md), section 12.4: it asks for a reviewed mapping of the place categories and does not name the file |
| Does not amend | The ten groups and their values in `mob.category_attraction`; SYN-47, SYN-48 and SYN-86; the class list of the places build; any box of TASKS.md |
| Purpose | Say which of the ten groups each place category and each venue group of the busyness source belongs to, and who decided it |
| Read first | Document 05 section 12.4 and SYN-86; decision 0031 |

## Context

The simulation sends leisure trips to squares with public places. Each place counts with the weight of its group, and there are ten groups. Two lists need a group for each of their names: the 215 categories of the open places data that are held for Qatar, and the 25 groups of the venue list of the busyness source. No table gave it. So the attraction of places could not be built, and the pooled hours of the venues refuse the list of today.

## How the groups were found

Two models of different makers sorted the same 239 names by the same written rule. Neither saw the answer of the other. Each could name one group, two groups, or none.

| Basis in the table | Names | What it means |
|---|---|---|
| `both_sorters` | 211 | both named the same one group |
| `one_common_group` | 17 | one named one group, the other named two, and that one is among them; the common group is taken |
| `advisor_disposition` | 11 | no common single group; the main advisor chose one and gave the reason in the table |
| `advisor_disposition` | 1 | `science_attraction` was missing in the sorted list, because the class list of the places build does not hold it; one place carries it, an observatory |

The answers of both sorters stand in the table beside the choice, also where they differ.

## Decision

1. **The table** is `custodian/publicdata/review/place_category_groups.csv`: 240 rows, 215 of the kind `place_category` and 25 of the kind `venue_group`. Each name has exactly one of the ten groups.
2. **What a group is.** An assumed weight of the simulation. It is no finding about a place, no measured behaviour, no kind of building and no sign of a faith. A general place of worship goes to `other`; only the category that names a mosque goes to `mosque`.
3. **A place without a category** is counted on its own and named in the coverage. 1,250 of the 26,383 held places have none. It is not given a group in the table, and no new name gets one by itself. Section 12.4 says that such a place has the weight of `other`; that stays, and its number is shown. The readers of the movement refuse an empty category, and that stays too: the step that stages the places writes the closed word `no_category` for each of them. The word stands in no table, so these places are counted among the unlisted ones and never pass unseen.
4. **A name that is not in the table stops the build.** So does a name that the table holds and neither list holds, a name twice, or a group outside the ten.
5. **Changes.** A row changes only with a reason in the table and a read by another maker.

## What another choice would do

Counted on the held places, with the values of today. A square is a hundredth of a degree wide and high. "Moved" is the part of the whole attraction that would stand in another square.

| Another choice | Places | Moved |
|---|---|---|
| `food_and_drink` to cafe | 43 | 0.04 % |
| `food_service` to restaurant | 65 | 0.27 % |
| `arts_and_entertainment` to culture | 114 | 0.10 % |
| `campground` to other | 19 | 0.07 % |
| `pier` to park | 5 | 0.02 % |
| `market` to grocery | 10 | 0.05 % |
| `winery` to entertainment | 1 | 0.01 % |
| `place_of_worship` to mosque | 6 | 0.04 % |
| the other group for each of the 16 place names of `one_common_group` | 663 | 0.82 % |
| all of these at once | 927 | 1.00 % |
| places without a category left out | 1,250 | 0.54 % |

The place hardly changes; the group can. With the other group for those 16 names, the part of `mall` in the whole attraction goes from 2.1 to 6.0 percent and that of `retail` from 25.4 to 23.2, because the category `shopping` would move. The hours of a day follow the group, so this is the choice to look at again when the hours are known.

Of the 2,594 listed venues, `mosque` has none under this table and would have 12 with the other choice for `place_of_worship`. Every other group has at least 15. A listed venue is not yet a venue with a published figure, so these numbers are an upper end for the least number of venues.

## Alternatives

- **Send every doubtful name to `other`.** Refused: it hides a doubt and takes weight away from food, culture and shopping.
- **Sort all names a second time.** Refused: both answers are kept, and the choices above move one percent at most.

## Not checked

Whether a category of the open places data fits the place that carries it. Whether people go to a group as often as its value says: the values are assumed.

## Sources

The open places data `places_ovt`, as held on 2026-12-05 and named in document 04. The venue list of the busyness source, `custodian/publicdata/review/busy_besttime_venues.csv`.
