# Decision 0298: The typical day of the first presence run

| | |
|---|---|
| Status | Items 1 to 3, 5 and 6 agreed by the main advisor in writing on 2026-12-29, 05:55, for building on invented fixtures, after an independent read by another maker. Item 1 was adopted on 2026-12-31 for question Q21 of document 05, as a stated assumption, by the main advisor and the observer. Item 4 carries the advisor's corrected words and waits for its own read and for the sign-off of the Arabic. The record allows no presence run on the invented world, no real run and no release |
| Date | 2026-12-29 |
| Owner | Lead 1 |
| Scope | Where a person who works outside the private sector is during working hours, and which days the simulated presence and flows tell apart |
| Amends | Document 05, question Q21 and the day types of section 12.1, by the words of items 1 to 3 |
| Does not amend | The data contracts and their day types; the hour situations; the summer switch; the three event days; the season of the visitors; any privacy rule, minimum or tolerance |
| Purpose | Settle the two questions that task S4-T04 asks for before the presence cube is run |
| Read first | Document 05, sections 12.1 to 12.5 and Q21; document 03, section 6.5; the amendment of S4-T04 of 2026-12-25 |

## Context

The invented world holds employment records of the private sector alone (decision 0023 item 12). A person of the employer sector `other` has no record and no place of work, and the model places jobs only at the registered cells of register companies. `other` is every sector but the private one: government, government companies, the oil and gas company, households and more. The census table by employer sector counts people where they live, not where they work, and the pack holds no table of such jobs by place of work.

The day types are `weekday`, `friday` and `saturday` and the event days. The task asks whether Thursday is a day of its own and whether a month is a dimension.

## Decision

1. **A person of the sector `other` stays in the home zone during the government working hours of section 12.5, on the days they apply.** The person makes no trip to work and none from work, and no job is placed for the person anywhere. Outside these hours the person behaves like every other working resident. The rule is one named function (SYN-49), and one test shows it on an invented person. **Nobody is lost and nobody is counted twice:** a second test on an invented world adds up, for every hour of every day type and season, the people who are in their home zone, at work, on a trip or elsewhere, and finds the same total each time, the people of this item among them.
2. **Thursday is no day type of its own.** `weekday` stays Sunday to Thursday.
3. **The month is no dimension of presence or flow.** The summer switch stays the only season. The visitors keep their season factors as they are.
4. **The limits are said where the figures stand.** The catalogue holds these three sentences, each for its own card or layer, in English and in Arabic after the sign-off of the Arabic:
   - "People who work outside the private sector are kept in their home zone during working hours. The published sources used here do not locate these jobs. Their trips to and from work are missing. So areas with many homes can look too full in working hours, and areas with many such jobs too empty."
   - "The weekday profile covers Sunday to Thursday. It does not tell Thursday evening apart."
   - "A typical day of the season, not of a named month."
5. **Everything else stays complete.** The first run holds every hour situation, the three event days, the summer switch and every day type that the contract names. None is left out, merged or marked as done because of items 1 to 3, and the limits that the cards already carry stay beside the three new sentences.
6. **The search for a better source stays open.** The record finds no table of these jobs by zone of work in the pack that was looked through; that is no proof that none exists. No place of work is inferred for these people from any other figure in the meantime.

## Consequences

- During working hours the areas where people live look fuller than they are, and areas with public offices, or with industrial sites outside the private sector, look emptier. Evenings, Fridays, Saturdays, workers of private companies and visitors do not change by item 1.
- The flows of the morning and the afternoon lack the work trips of these people, and so do the vehicles and the trips by public transport that are counted from them. The congestion check of the slice S4 gate names this beside its result.
- How many people item 1 concerns is read from the table of all residents (decision 0243 item 7) and stands in the method text before the first run.
- The contracts, the tables and the tests of the day types stay as they are.

## Alternatives

- **Send these people to private companies.** Rejected: it says something false about real companies.
- **Leave them out during working hours.** Rejected: people would vanish in the morning and come back in the afternoon.
- **Send them to zones with public offices.** Better than item 1, and not possible without a published count of such jobs by zone of work.
- **Thursday as a seventh day type.** Wanted later: somebody who plans a cafe asks for Thursday evening. It needs a new value in the contracts, the released tables and the hour situations, and the privacy checks must hold its figures apart from the weekday profile.
- **Twelve months.** Rejected for the first version: about six times the rows of the two seasons, near-equal figures side by side, and no published monthly count for an area to test them.

## Change triggers and rollback

- A published count of jobs outside the private sector by zone of work replaces item 1.
- A published count by weekday for a road or a station reopens item 2, and one by month for an area reopens item 3.
- Going back is a new record. A run made under this record names it in its method.

## Sources

- Document 05, sections 3.1, 12.1 to 12.5 and Q21; document 03, section 6.5; document 04, the row on station and hourly ridership.
- Decisions 0023 and 0243, the items named above.
