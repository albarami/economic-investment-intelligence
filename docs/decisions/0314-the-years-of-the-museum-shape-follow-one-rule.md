# Decision 0314: The years that form the monthly shape of museum visits follow one rule, fixed before any run

| | |
|---|---|
| Status | Accepted as a design by the main advisor on 2027-01-01, on the text whose SHA-256 begins with `c60f25004316`, after a read by a maker other than its writer. The owner gave the rule on 2026-12-30 (ruling L-7330 item 1). The main advisor confirmed the reading of "complete" on that day, before any year was looked at. No count was opened for this record and no number was computed. It takes effect when this change is on the base branch. A passage of another document that it names is changed by a change of its own. The acceptance claims no code, no value, no box and no passed check |
| Date | 2026-12-30 |
| Owner | Lead 1 |
| Scope | Which years of `visits_museum` form `mob.visitor_month_shape` and the tolerance of check F19 (S4-T07) |
| Amends | [Decision 0062](0062-the-tolerances-of-the-calibration-fit.md): open point 1 and item 7, V5, where the owner was to pick the years after seeing the tolerance with and without each one; document 05, open question Q3, which closes |
| Does not amend | The method of the tolerance, its test against a flat shape and its gap `UNSUPPORTED_COVERAGE`; the approval of the number before it is written into the scorecard (SYN-60); SYN-76: no venue's level enters a generator |
| Purpose | Choose the years by a rule that nobody can bend after seeing the result |
| Read first | Decision 0062 item 7; document 05 sections 3.1 and 12.8 and Q3; document 04, the entry of `visits_museum` |

## Context

The shape of the year for simulated visitors comes from the published monthly visits of museums and exhibitions. Decision 0062 left the years open: a run was to show the tolerance with and without each unusual year, and the owner was to pick. A choice made after the result is seen can be bent towards it.

The rule is now decided (ruling L-7330 item 1): only complete years count, 2022 and each year with a documented closure stay out, and fewer than three years give no shape.

Document 04 records of this source that cells hold a mark in place of a count: two forms of a dash in 86 cells, and nine notes that say a place was closed, closed for renovation, or open to official visitors only. All are missing values and never nought. It also has no rows for 2016.

## Decision

1. **A complete year** has all twelve months. Each venue that has any row in the year has a count in each of its twelve months, so a venue that opens or ends within the year makes that year incomplete. A venue is a key of the reviewed venue crosswalk, used as written: a label is not a venue of its own, and an alias under the same key is not counted twice. Where one museum is proved to stand under two keys, the crosswalk is mended in its own change, not this rule. A dash is no count, a missing row is no count, and neither is filled in or read as nought. A published nought is a count.
2. **2022 is out**, because of the World Cup, whatever its rows hold.
3. **A documented closure year is out.** It is a year in which a cited public page, or a note of the source itself, says that a venue of the series was closed, closed for renovation, or not open to the public, for a day or longer, and names the year. A page that says a museum opened its doors again after works is taken as evidence that it was closed; where the page does not say so itself, the evidence names this as an inference. A museum that stays open with some of its galleries shut is not closed. The evidence is written down for each such year: publisher, page, date read, venue, and what fixes the year. A low number is no evidence of a closure.
4. **The evidence is gathered before any run** and stands in a reviewed file of its own, `custodian/worldgen/visitor_years.yaml`. Where the search finds nothing for a year, the record says where it was searched. A closure found later changes the list by a new decision and not by hand.
5. **At least three years.** With fewer, the shape and check F19 are the gap `UNSUPPORTED_COVERAGE`, shown as not covered. No year is taken back in to reach three.
6. **The sensitivity is shown and changes nothing.** The tested code gives the tolerance on the admitted years, and again with each of them left out in turn and with each excluded complete year added. No year goes in or out because of these figures.
7. **Code picks the years.** One tested function takes the monthly counts, the year 2022 and the list of closures, and gives the admitted years with one closed reason for each year that is out: `INCOMPLETE`, `EXCLUDED_YEAR`, `CLOSURE`. A year with more than one reason names all of them. It reads every row of the source, also a row without a count, because the ordinary table of visits leaves those rows out and a venue that was shut all year would not be seen. A text in place of a count that is not a dash is a closure note of the source. The list of years in the calibration manifest must equal its answer, or the check refuses.

## Tests

- By hand, on invented venues: a whole year; a year with a dash, with a missing row, with a venue that opens in May; a published nought; 2022 with whole rows; a closure from the note of the source and one from a cited page; a year with two reasons.
- Three admitted years pass, two give the gap.
- Planted faults, each red: a dash read as nought; a closure without its citation; 2022 let in; a third year taken back to reach three; a manifest with a year more or less than the function gives.
- The sensitivity changes neither the list nor the tolerance.

## Evidence of closures, gathered before any run

Read on 2026-12-30. The words are the publisher's own.

| Year | Venues of the series | What the page says | Publisher and page |
|---|---|---|---|
| 2020 | National Museum of Qatar, Museum of Islamic Art, Museum of Arab Art, Fire Station and the heritage sites | "all museums and heritage sites under Qatar Museums are closed to visitors until further notice" (17 March 2020); reopening of several on 1 July | Marhaba, [Cancelled events and closures triggered by COVID-19](https://marhaba.qa/cancelled-events-and-closures-triggered-by-covid-19/) and [Qatar Museums to reopen museums and heritage sites on 1 July](https://marhaba.qa/qatar-museums-to-reopen-museums-and-heritage-sites-on-1-july/) |
| 2021 | All public museums | "Closing public museums and libraries", from 9 April 2021 "until further notice"; reopening of three on 28 May | Qatar Living, [Cabinet announces stricter COVID-19 restrictions](https://www.qatarliving.com/en/article/cabinet-announces-stricter-covid-19-restrictions-effective-april-9) and [Qatar Museums announces re-opening timings](https://www.qatarliving.com/en/article/qatar-museums-announces-re-opening-timings) |
| 2021, 2022 | Museum of Islamic Art | "The museum has been closed since April 2021"; "will reopen to the public on 5 October 2022" | The Art Newspaper, [31 August 2022](https://www.theartnewspaper.com/2022/08/31/revamped-museum-of-islamic-art-in-doha-to-reopen-with-more-than-1000-new-objects); Qatar Museums, [press release of 30 August 2022](https://qm.org.qa/en/press/press-releases/qatars-iconic-museum-of-islamic-art-to-reopen-5-october-2022/) |
| 2017 | Museum of Arab Art | "has officially re-opened its doors for the Fall season following a major update of its permanent collection galleries"; no first day is given, and that the museum was closed is an inference from the reopening | Qatar News Agency, [September 2017](https://www.qna.org.qa/en/News-Area/News/2017-09/14/mathaf-gives-a-new-glimpse-into-its-permanent-collection) (the year stands in the address of the page) |

Limits. The web search of 2026-12-30 for closures in 2013 to 2015, 2018, 2019, 2023 and 2024 found none. That is no proof that there was none. One search result names a closure of three galleries of the National Museum of Qatar for eight weeks in 2019; its page could not be opened, and by item 3 galleries alone do not close a museum. Several newspapers and the government's own page refuse automated reading, and nobody went round that. The years of the source's own nine closure notes are not known here: the tested function reads them from the file in the run.

## Consequences

- By the evidence below, 2017 (by inference from a reopening), 2020 and 2021 are out beside 2022, and 2016 has no rows. The years 2013, 2014, 2015, 2018, 2019, 2023 and 2024 are left to the test of item 1.
- The rule may leave fewer than three years. Then the shape stays uncovered, and that is said openly.
- The run on the held public file, its hash and the number come after this record, and the owner approves the number as before.
- Box 8 of S4-T07 stays open until then.
- The gate over the calibration manifest has no field for a list of years today. The field comes with the run, in a change of its own; the gate is not loosened here.

## Alternatives

- **Add up whatever venues have a count in a month.** A venue without a count would make that month look quiet. Not chosen.
- **Leave out only the venue with the gap and keep the year.** Each year would then stand on another set of venues. Not chosen here; it would be the next thing to put to the owner if the rule leaves too few years.

## Sources

- The owner's answer of 2026-12-30, ruling L-7330 item 1.
- Document 04, the entry of `visits_museum`: publisher National Planning Council, licence CC BY 4.0, retrieved 2026-11-19, with the count of its missing cells.
