# Decision 0254: A home in the plan for seventeen map and evidence requests, and for held sources without a use

| | |
|---|---|
| Status | Proposed. It takes effect when it merges after an independent read by a maker other than its writer. It ticks no box and builds nothing |
| Date | 2026-12-25 |
| Owner | The owner |
| Decided by | The owner's approval of 2026-12-25 of a change of the plan, in documents only, relayed by lead 1, under AGENTS.md rule 46 |
| Amends | TASKS.md: S6-T04, S6-T37, S6-T38, S6-T39, S7-T02, S7-T09, S7-T10, S7-T11, S7-T12 and S7-T28 (one criterion line each) and the new task S7-T36; document 14 section 6 (one row); the Decision records table of docs/README.md |
| Purpose | Give each request a task, a slice, its data, the rule that limits it and the check that proves it, and give a use to each held source that has none |
| Read first | Decisions 0022, 0023 (items 3 and 12), 0026 (item 7), 0045 (items 2, 5 and 7), 0065, 0211 and 0244 (item 3); document 04 PUB-14, PUB-44 and PUB-87; document 03 DAT-164; TASKS.md, the tasks named above |

## Context

Seventeen requests for the map and its evidence were compared on 2026-12-25 with the whole plan, the numbered documents and the decision records. Whole task entries were read, amendments included. Two requests need no new words (9 and 10). One meets an existing rule (12). Three have no registered source (3, 5 and 14). The other eleven are planned in part.

The comparison also looked at the sources that the project has registered and that no task of slices S3 to S11 uses. Three hold data and not only a citation: the insurance regulator's tables, the industrial-zone tariff page and the street centre lines.

## Decision

1. **One line in an existing task wherever a task already covers the subject.** A new task is made only for the search for sources (item 3). No existing criterion is changed or removed.

2. **The homes.**

   | No. | Request | What the plan has | What this record adds | Task |
   |---|---|---|---|---|
   | 1 | Food prices by product, origin and month | the calculated import unit value (S7-T02); the published price index in the release | the series by origin and month | S7-T02 |
   | 2 | Industrial firms and investment by sector and place | licensed capacity, announced projects, register companies | the three beside each other for one industry | S7-T09 |
   | 3 | Professional registrations | nothing; no source is registered | a search for a source; counts only | S7-T36, then S7-T12 |
   | 4 | Licences that are active, inactive or close to their end | active and cancelled licences by municipality | the state of the register companies' licences on the date of the capture | S7-T10 |
   | 5 | Published copyright counts | nothing; no source is registered | a search for a source; national context only | S7-T36, then S7-T12 |
   | 6 | Filters for ownership, capital and licence status | the three fields on the company card | the filters on the map | S6-T39 |
   | 7 | Ten years of openings and closures as points | counts by area and month | openings as points by year of registration; closures stay counts until snapshots show them | S7-T10 |
   | 8 | Shading by country of the investor and by capital | announced projects as points, with both fields | two lenses, one for each measure | S6-T39 |
   | 9 | Residents for each business of a type, by area | card C1 (S7-T04); card C12 (S5-T14, S6-T13); S7-T24 for health and schools | nothing | as planned |
   | 10 | Company card with legal form, branches, expiry and street | the company card of S3-T12, with every field that the register publishes; the rows come with a release that holds the register | nothing | as planned |
   | 11 | Card for a pressed parcel or building | the land-and-price lens of S6-T37; zoning for site fit in S6-T12 | zoning at the pressed place, and the building number | S6-T37 |
   | 12 | Search by parcel number | the address search of S3-T03; PUB-14 drops the parcel number | a plain sentence and the way to the address search | S6-T38 |
   | 13 | Directions step by step | route, length and drive time | the steps in words | S7-T28 |
   | 14 | Areas where foreigners may own or lease property | nothing; no source is registered | a search for a source; a dated quotation, never legal advice | S7-T36, then S7-T12 |
   | 15 | Cards for free, industrial and logistics zones | travel time to the free zones | the published tariff and the zoning at the place; an outline only from a source | S7-T11; the outline S7-T36 |
   | 16 | Places of licensing offices with their function | public places with a category | a reviewed list from the offices' own pages | S7-T36, then S7-T12 |
   | 17 | Description of a place, and a button for directions | name, category and source; announced projects have a published description | the button; no description where no source publishes one | S7-T28, S6-T37 |

   Imagery with its history and the swipe (S2-T19, S3-T16, S7-T31), drawing and radius (S3-T13), the measuring, download, share, go-to and phone tools (S7-T29, S7-T30, S7-T32 to S7-T34) and print (S10-T08) are planned already. This record adds nothing to them.

3. **New task S7-T36** looks for a published source for five subjects: ownership and lease areas, licensing offices with their function, professional registrations, copyright counts, and the outlines of the free, industrial and logistics zones. Each search ends in a registered source or in a dated sentence that none was found in the pages looked at. That sentence never says that no source exists.

4. **Held sources get a use.**
   - The insurance regulator's tables (`insurance_tables`) are national context of S7-T12, in the publisher's own categories and periods. They answer nothing about an area or a company.
   - The industrial-zone tariff page (`manateq_tariffs`) is read by S7-T11 for the zone cards of request 15.
   - The street centre lines (`gis_context`) give S7-T28 the names of streets, where a reviewed rule ties a name to a link of the routing graph.
   - The registration of a source is no proof that it is held. Before each of the three tasks starts, the lead checks the receipt and the terms. Without a receipt the part answers `NO_DATA` with its reason. For `insurance_tables` and `manateq_tariffs` this is the work of open item OI-309, whose byte bound is not confirmed. For `gis_context` no licence is confirmed; OI-417 was closed on 2026-12-13 under decisions 0034 and 0059, which let a source be used while its terms are pending.

5. **Limits that stay.**
   - A company whose licence has lapsed is not closed (decision 0244 item 3).
   - Announced capital, licensed investment and registered capital are three measures and are never added.
   - A national figure is never drawn on an area.
   - The parcel number stays out of the release (PUB-14). A search by it needs a decision of its own that changes PUB-14.
   - No attribute is invented for a named place (AGENTS.md rule 8). No person is listed or looked up (rule 24).

6. **New questions.** Each request opens a question that joined data can answer. They enter the question catalogue through S6-T04 and the list of the conversation test lab through a change of that list with its tests, in English and Arabic. Neither list is edited by this record. A question whose data are not in a release is recorded as a gap and offers no answer.

   | From request | Question |
   |---|---|
   | 1 | Which origin became dearer for my main ingredients while the food price index stood still? |
   | 2 | For my industry: how much licensed investment is there, which projects are announced, and which register companies are near this site? |
   | 3 | How many registrations does my profession have here, and in which year? |
   | 4 | In which municipality do many licences of my activity end soon, beside the cancellations of the last years? |
   | 5 | How did published copyright counts move beside new licences for publishers and studios? |
   | 6 | Which companies in my sector with a foreign establishment nationality and capital above my own floor can I reach from this site in my chosen time? |
   | 7 | Where did businesses of my kind register in the last ten years, and are they still in the register? |
   | 8 | From which countries does announced investment in my sector come, and where do companies of the same countries stand? |
   | 9 | Which areas have few places of my type for the people who can reach them, and how is their pay spread by band? |
   | 10 | Which suppliers of my kind are nearest, with their branches and the date of their licence? |
   | 11 | What does the zoning permit on this parcel, what stands beside it, and what do people who work nearby earn? |
   | 12 | How do I get from my plot's address to its zoning and its guide price? |
   | 13 | Which part of the trip to my customers takes the most time at my chosen hour? |
   | 14 | Which areas does the published decision name for my kind of ownership, what does land cost there, and who lives and works around them? |
   | 15 | How do the zones compare on published tariff, travel time to the port at my hour, and workers within reach? |
   | 16 | Which office handles my licence, and which one is nearest to my site? |
   | 17 | How long do guests need from this hotel to my door at my chosen hour? |
   | Item 4, insurance | How large is each published class of insurance, and how did it move beside the number of employees? |

   Two of these questions ask for more than the planned parts give, and each is recorded as a gap for that part. Question 13 asks for the time of each part of a trip: S7-T28 gives a step its turn, road class and length, and no time. The insurance question compares with the number of employees: this record names no released table for that half. No criterion is widened for either.

   Nothing about pay, workers or homes is answered before a protected release holds it under document 06.

## Consequences

- The slice S7 follow-up task picks up S7-T36 through its dependency on every other task of the slice. No gate sentence changes.
- S7-T36 needs no other task of slice S7. It may start when its own dependencies are merged, so that a source found is known before S7-T11 and S7-T12 are built.
- S7-T12 gains the dependency S7-T36; S7-T11 gains it for the outline only.
- Request 12 stays limited, and the page says so.

## Open items

No new one. OI-309 stays open for two of the held sources of item 4. Each subject without a source is a criterion of S7-T36.

## Sources

The numbered documents, the task list and the decision records named above. No publisher's page was read for this record.
