# Decision 0324: The unit of the published visitor tables is arrivals

| | |
|---|---|
| Status | Accepted as a design by the main advisor on 2027-01-01, on the text whose SHA-256 begins with `422c141d1a3c`, after a read by a maker other than its writer. It names a unit and nothing else: arrivals are not people present. It takes effect when this change is on the base branch. A passage of another document that it names is changed by a change of its own. The acceptance claims no code, no value, no box and no passed check |
| Date | 2026-12-31 |
| Owner | Lead 1 |
| Scope | The three arrival tables of the source `visitors_markets` in `pub_visitor_markets`: `arrivals_by_mode`, `arrivals_by_region`, `arrival_trends` |
| Amends | When accepted: the row `pub_visitor_markets` of [document 03](../03_DATA_CONTRACTS.md) and the row `visitors_markets` of [document 04](../04_PUBLIC_DATA_PACK.md), each by the sentence under "Passages" |
| Does not amend | PUB-90, SYN-89 and [decision 0023](0023-ten-additions-and-the-data-rule.md) item 16; the settings of the movement; the fourth table of the same source, `hotel_guests` |
| Purpose | Name the unit that the publishers themselves name, and show beside it what they leave open |
| Read first | The two rows named above; `custodian/src/eii_custodian/publicdata/additions/splits.py`; `admit_arrivals_anchor` in `custodian/src/eii_custodian/mobility/inputs.py` |

## Context

The release build writes the unit of these three tables as `to_be_confirmed`. The reader of the movement's anchor accepts one unit only, `arrivals`. Nobody had written down whether the publishers use that word for these numbers. Their own descriptions were read to settle it.

## What the publishers write

Each text stands in the catalogue of the national open data portal. It was read on 2026-12-07 and is kept as a dated file; the last column gives the first twelve characters of its SHA-256.

| Table | Publisher, dataset, page | Words of the publisher | Dataset changed on | Kept file |
|---|---|---|---|---|
| `arrival_trends` | Qatar Tourism, "Visitor Arrivals Trends by Mode of Transport (Air, Land, Sea)", [page](https://www.data.gov.qa/explore/dataset/visitor-arrivals-trends-by-mode-of-transport-air-land-sea/) | Of the field `arrivals`: "The number of arrivals via the specified transportation mode for that year." | 2026-10-19 | `8475578a7405` |
| `arrivals_by_mode` | National Planning Council, "Visitor Arrivals by Mode of Entry", [page](https://www.data.gov.qa/explore/dataset/visitor-arrivals-by-mode-of-entry/) | Of the dataset: "This dataset provides the number of visitor arrivals to Qatar categorized by mode of entry, including air, land, and sea routes." Of a month field: "Value for June 2024" | 2026-11-04 | `8d0edfc9d4ba` |
| `arrivals_by_region` | National Planning Council, "Visitor Arrivals by Region", [page](https://www.data.gov.qa/explore/dataset/visitor-arrivals-by-region/) | Of the dataset: "This dataset presents the number of visitor arrivals to Qatar, disaggregated by region of origin and month." Of the field `region`: "Visitor's region of origin in English" | 2026-11-04 | `9cded1411c81` |

For `arrival_trends` the unit is named at the number itself. For the other two it is named for the whole dataset, and the month fields say only "Value"; that the month values are those arrivals is read from the two texts together.

## Decision

1. **The unit.** The unit of the three tables is `arrivals`: the number of visitor arrivals as the publisher counts them, by month or by year.
2. **What it is not.** It is not `persons` and not `count`. No text says that two arrivals are two people. No page, claim or method turns arrivals into people, into people present on a day, or into guests of hotels.
3. **The open question goes with the number.** Wherever such a number is shown or used, the open question of the next section is one step away: in the evidence panel of the figure, and in the source record of the anchor.
4. **The hotel table keeps `to_be_confirmed`.** The dataset of hotel guests describes itself as "Number of hotel guests and nights of stay in the State of Qatar during the period 2020–2022" (kept file `059fcc771dc2`), and its fields `metric` and `number` have no text. Guests and nights are two units in one column. That needs its own decision.
5. **No change of use.** This record opens no key, no anchor, no card and no fact. A program that writes `arrivals` in these tables, and the list of units that the product can show, are separate steps with their own tests and their own read. Until then the tables keep `to_be_confirmed`, and what is refused today stays refused.
6. **A new edition.** If a publisher changes one of the words quoted here, the unit of that table goes back to `to_be_confirmed` until the new words are read.

## Open question: who counts as a visitor

None of the texts read answers it. It is shown as open, and no answer is assumed.

| Question | What the texts say |
|---|---|
| Is a person who stays for a day without a night counted? | Nothing |
| Is a person in transit counted, or only one who passes the border? | Nothing |
| Are residents who come home, or citizens of the Gulf states at the land border, counted? | Nothing. The word "visitor" suggests that residents are left out; that is a reading and no evidence |
| Does a person who comes twice in one month count twice? | Nothing. The word "arrivals" suggests it; that is a reading and no evidence |
| Do the two publishers count in the same way? | Nothing. So a number of one is not added to a number of the other, nor compared with it as if they were one series |

The page of Qatar Tourism refers to its tourism reports under "sector statistics". A definition may stand there. It was not read for this record.

Proposed sentence for the evidence panel: "Arrivals as the publisher counts them. The publisher's page does not say who counts as a visitor, or whether a person who comes twice is counted twice."

## Passages

To be added in the same change that writes the unit, not before:

- Document 03, row `pub_visitor_markets`: "The unit of the three arrival tables is `arrivals` (decision 0324); the hotel table keeps `to_be_confirmed`."
- Document 04, row `visitors_markets`: "The publishers name the number of visitor arrivals; who counts as a visitor is not stated (decision 0324)."

## Tests that the later change needs

| Check | Planted fault that must turn it red |
|---|---|
| Each of the three arrival tables carries `arrivals`, the hotel table does not | The unit is written for the hotel table as well |
| A number of arrivals never appears with the unit of persons | The unit of a fact is changed to `persons` |
| The open question is in the evidence of each shown number | The sentence is taken out |
| A row "Total Visitor Arrivals" of the table by mode is never added to the rows by mode | A sum over all rows |

## Alternatives

- **Write `persons`.** Refused: no text says that people, and not arrivals, are counted.
- **Write `count`.** Refused: it hides the one thing that the publishers do say.
- **Wait for a definition of a visitor.** Not proposed: the unit and the definition are two questions. The first is answered in the publishers' own words; the second stays open beside it.

## Consequences

The movement's reader of an arrivals anchor asks for the unit `arrivals`, and a cited source for that word now exists. It asks for more than the unit, and this record does not say that the rest is met.

## Not checked

The live pages on the day of this record; the reports of Qatar Tourism; the Arabic descriptions word for word against the English; whether a newer edition of the three datasets exists.

## Sources

National Planning Council and Qatar Tourism, by the pages linked above, licence CC BY 4.0, read 2026-12-07.
