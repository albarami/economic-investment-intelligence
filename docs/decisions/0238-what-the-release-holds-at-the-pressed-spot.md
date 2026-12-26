# Decision 0238: What the release holds at the pressed spot

| | |
|---|---|
| Status | Proposed, 2026-12-25. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-25 |
| Owner | Lead 1 |
| Amends | Decision 0218 items 8 and 10, for the direct answer of one pressed spot; documents 03, 07 and 08 at the headings that decision 0218 names |
| Does not amend | Privacy, provenance, forbidden claims, accounting, seating, provider switches, storage, classes, baselines, review or release rules, any gate, S6-T01, or any accepted decision |
| Purpose | Let a visitor who presses one spot read what the release holds there, finest first, without a new input and without moving a published figure off its own geography |
| Read first | Decision 0218 items 8 and 10; document 07 **Point reads on the map**; document 08 **6.2 Tool contracts** |

## Context

Decision 0218 item 8 starts the direct answer with health centres, planned rail and zone electricity. A press in a business district then shows one figure of the whole zone. The release holds listed places, land parcels, zoning, guide land prices, recorded sales, residents, business licences and permits at that spot. S6-T01 keeps the drawn areas, the apportioned values and everything protected.

## Decision

1. **One call.** `point_context` still takes one `area_id`. The server finds everything from the exact decoded point. It never takes a geometry, a name or a building key from the page.

2. **The part `here`.** The answer gains `payload.here` beside the present slots, which stay as they are. It holds `building`, `plot`, `zoning`, `places`, `district`, `municipality` and `order`. `order` is the closed list `building`, `plot`, `zoning`, `places`, `district`, `nearest`, `station`, `municipality`, `multiple`, finest first. Each slot has a `state` (`covered`, `none_here`, `no_coverage`, `preparing`), a closed `reason`, the feature keys, the Fact ids and its own sources. None here and no coverage stay two things, as in decision 0218.

3. **Building.** The released outline that holds the point, or `none_here` with `no_outline_here`. The slot carries the outline key and the listed places whose published position lies inside it, with the caveat `listed_by_published_position`. It carries no height, no floor count, no estimate, no share, no score and no company or worker figure.

4. **Plot and zoning.** Every parcel and every zoning polygon that holds the point, boundary included, with parts and holes. The parcel gives its published area as a Fact and its dates; its number is a join key inside the build and is never sent. The zoning gives the published designation, the permitted uses and the height and setback rules as the source's own words. A small index of key, bounding box and digest is made once for each serving process, in a worker thread, from one verified read of the two tables. A press takes candidates from the index, reads those rows by key, compares each digest and runs the exact test. Until the index is ready the two slots say `preparing` with `index_preparing`. A failed making is a refusal and is tried again at the next press.

5. **Listed places.** Those inside the chosen reach, by kind, nearest first, with names, at most fifty rows and the full count of each table beside them. The two place tables are never added together. The rows that the map withholds stay withheld.

6. **District and municipality.** Guide land price by use in the newest year, recorded sales of the newest year that has any, and residents, each on the district's own geography. Where the district has no census row, `pub_census_zone` is used on the zone's own geography. The price is the fact of the land price layer: per square metre first, with the published price per square foot beside it ([decision 0250](0250-prices-of-land-per-square-metre-first.md)). A published range ([decision 0239](0239-a-published-range-of-guide-prices-is-released-as-a-range.md)) is never shown as one price: its use is left out here until a range has facts of its own. A district without a price row, or with ranges only, gives `no_single_price_here` and no number. Municipality figures are of the whole municipality: active licences, building permits and completion certificates, and residents.

7. **No statistic is moved.** A published figure stays on its own geography. Nothing is apportioned, averaged or divided. Every number is a Fact with its chain, bound by `prepare_point`, and its source opens for the same session only.

8. **Words for the source panel.** For each Fact of this tool the chain answer also carries `method_key` from the closed list `published_figure`, `straight_line_distance`, `places_in_reach`, `centres_in_radius`, `zone_electricity`. Each source still carries publisher, dataset title and retrieval date. The code names stay in the lineage as they are. A chain of a layer keeps its five keys.

9. **S6-T01.** Drawn areas, apportioned values and every protected table stay with S6-T01. This record adds none of them.

## Consequences

A press can show what the release holds at that spot. The page part writes the cards. This record claims no page, no real-release timing and no passed gate.
