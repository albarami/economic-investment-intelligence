# Decision 0335: The held venue answers of 14 November may give the pooled hourly shape, and nothing else

| | |
|---|---|
| Status | Proposed, 2027-01-01. It takes effect only when the main advisor accepts it and a maker other than its writer has read it. Until then nobody uses the answers. It claims no code, run or passed check |
| Date | 2027-01-01 |
| Owner | Lead 3 |
| Decided by | Open: the main advisor. The observer agreed to the writing of this proposal under the two conditions of item 3 |
| Amends | For one use only: [decision 0031](0031-venue-busyness-from-a-provider-interface.md), item 1 (the figure is read inside `./eii build-public` only) and the sentence of its Evidence on the update dates ("Those dates are not reused"); [decision 0169](0169-besttime-card-after-go-live.md), item 2 ("No old cache" and "no verified BestTime receipt") |
| Does not amend | S2-T16 boxes 13 and 14, card C37, OI-495; decision 0031 items 2 to 11; SYN-76, SYN-86, PUB-12 and PUB-101; the smallest number of venues; any gate, test or tolerance |
| Purpose | Give the first full world a source for the hour-of-day shape by kind of place, without a new request and without a venue of its own on any screen |
| Read first | Decision 0031 items 5, 6 and 11 and its Evidence; decision 0169 items 2 and 3; document 05, SYN-86 and F21; TASKS.md, S4-T09 |

## Context

S4-T09 needs the relative busyness of named venues, pooled by kind of place. Decision 0169 moved the keyed fetch behind the opening of the site, so the public cache holds none. S4-T09 boxes 1 and 3 therefore have no source.

The coverage test of 14 November 2026 asked the provider once for each of 40 venues. Decision 0031 records it. Its answers are still held on the build machine, outside the repository. They were a test and have no fetch receipt.

## Decision

1. **One use.** The held answers may give `mob.hourly_shape_by_category`, the shape pooled by group, through the reader and the pooling function that exist. They give no Public fact, no card, no claim, no chip and no row of a release. No venue's own value, level, shape or name leaves the pooling step (SYN-76). A group below `mob.hourly_shape_min_venues` keeps the flat shape.
2. **No request.** Nothing is asked from the provider for this use, and no key is read.
3. **The paper is called what it is.** For each answer a record is written with the hash of its bytes, the day on which the record was written, and the time of retrieval with its evidence. It says in its first line that it is a record made later of bytes held since the test, and never the receipt of the fetch. The code keeps it apart from a fetch receipt by a kind of its own; the ordinary reader of the cache refuses that kind for every use but this one.
4. **The time of retrieval** is 14 November 2026, between 18:54 and 18:56 Qatar time. The evidence is the file times of the 40 answers. The entry that the run's log carries at 18:59 of that evening agrees: it gives 18:54 to 18:58 for the whole test, which includes the later read-back of the update dates. A later time is never written.
5. **The update date.** The provider's update date of each venue, read back in the same test, is kept with its answer. It is used for the lineage of the pooled shape alone. The ban of decision 0031 stands for every other use.
6. **The venue is the one asked for.** Before use a reviewer confirms in memory, for each answer that carries figures, that the matched venue is the one asked for, and gives its group. The result is a review file outside the repository with the reviewer's role and the day. An answer without that confirmation is left out and counted.
7. **What is refused.** The build refuses these answers when a hash differs, a confirmation is missing for an answer in use, the retrieval day is another one, or the entry is asked for by any reader but the pooled shape. It names a closed reason and no venue and no value.
8. **The end of this use.** When the capped fetch of decision 0169 has a verified receipt, its answers replace these, by a change of the entry in a new build. The two are never mixed in one shape.
9. **No box is ticked by this record.** S4-T09 box 1 needs the entry in the manifest and box 3 the comparison with F21, whose tolerance is written before the run.

## Evidence

- Decision 0031, Evidence: 40 venues, one request each, 22 with an hourly forecast, 15 found without one, 3 not found. In all 22 the matched venue has the name asked for and lies inside the country. The test is not the confirmation that item 6 asks for; it makes a match likely.
- Counted again on 1 January 2027 with the reader on main, `parse_forecast`, read only: it takes all 40 answers without a change; 22 hold seven days of 24 values; 18 hold no figure; no venue comes twice. An update date is held for each of the 22.
- With figures, by place type of the test: restaurant 5, shopping mall 4, museum, library and culture 4; park 2, hypermarket and grocery 2; one each of traditional market, entertainment, sport, transport and convention centre. If the reviewed groups follow the place types, three groups reach the minimum of 3. That is an expectation; item 6 decides it.
- The provider's terms, as decision 0031 read them on 14 November 2026: they state nothing on storing, and the provider's questions page says that values may be stored. They bar redistribution "as a standalone product or on a data marketplace". A pooled shape inside a generator is neither.

## Alternatives

- **Wait for the capped fetch.** It is owed with card C37 after the opening. Boxes 1 and 3 would then wait for it.
- **Ask the provider again now.** It needs a new charged request, which decision 0169 item 3 does not authorise.
- **Use the answers without a record.** Refused: no one could later tell a test from a fetch.
- **Flat hours for every group.** SYN-86 gives flat hours to a group with too few venues. Whether a build may start with no source at all for this shape is not settled here; it needs a word of its own if this proposal is not accepted.

## Consequences

- After acceptance: one small change of code for items 3, 5 and 7, with a planted case for each refusal of item 7 and one for a venue's own shape that leaves the pooling step. Another maker reads it.
- The pooled shape rests on few venues, all in Greater Doha, from one week of the provider's figures, and on forecasts that the provider last updated between 11 April and 11 October 2026 (decision 0031, Evidence). The manifest entry says both beside its number of venues.

## For the reviewer

Is every clause of decisions 0031 and 0169 that this use touches named in "Amends"? Can an answer of the test reach a card, a claim or a release by any reading of items 1 to 8? Does item 3 let anyone take the later record for a fetch receipt?

## Not checked

Whether the provider's terms have changed since 14 November 2026. Whether each matched venue is the right one: item 6. The effect of the shape on any figure. What the build does when this source is missing altogether.

## Sources

Decisions 0031 and 0169; document 05, SYN-76, SYN-86 and F21; TASKS.md, S2-T16 and S4-T09; the run's log of 14 November 2026, 18:59 (project record, outside the repository).
