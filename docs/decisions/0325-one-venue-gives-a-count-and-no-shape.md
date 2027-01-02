# Decision 0325: One venue gives a count and no shape, and the smallest number of venues has its range

| | |
|---|---|
| Status | Accepted as a design by the main advisor on 2027-01-01, on the text whose SHA-256 begins with `f803c49adfac`, after a read by a maker other than its writer. It takes effect when this change is on the base branch. A passage of another document that it names is changed by a change of its own. The acceptance claims no code, no value, no box and no passed check |
| Date | 2026-12-31 |
| Owner | Lead 1 |
| Decided by | The main advisor and the observer answered both points on 2026-12-31 (items 1 and 2). They asked for item 1 as a reviewed amendment, not as a silent change of accepted text |
| Would amend | [Decision 0313](0313-an-entry-computed-at-build-time-names-its-function.md) item 11, the sentence for SYN-86, and its open point B. [Document 05](../05_SYNTHETIC_WORLD_AND_SIMULATION.md) SYN-86 in the words of item 1; its row `mob.hourly_shape_min_venues` in the words of item 2, and only at the time that item 3 gives |
| Does not amend | SYN-08, SYN-76, SYN-83; the value 3 of [decision 0031](0031-venue-busyness-from-a-provider-interface.md) item 6; the method of the pooled shape; any tolerance, any other item of decision 0313, any box of TASKS.md |
| Purpose | Keep the shape of a single named venue inside the function that reads the file, and give the smallest number of venues the range and the sweep that SYN-08 asks for |
| Read first | Document 05, SYN-08, SYN-76, SYN-83 and SYN-86; decision 0313 item 11 and point B |

## Context

Decision 0313 item 11 splits one function into two steps. The first reads the file and returns "the pooled shape of each group with its number of venues". The second applies the smallest number of venues.

Taken word for word, the first step would also return a shape for a group with one venue. That shape is not pooled: it is the shape of that one named venue. SYN-86 says that no venue's own shape enters a generator, and SYN-76 that no simulated figure takes its level from a named place. Before the split this could not happen, because the one function gave such a group the flat shape at once.

Point B of decision 0313 left open which range and which sweep the smallest number gets.

## Decision, if accepted

1. **Below two venues the first step gives the number alone.** In decision 0313 item 11 the sentence that is added to SYN-86 becomes:

   > "This is done in two steps (decisions 0313 and 0325): the function that reads the file returns, for each group and day type, its number of venues and, from two venues on, their pooled shape; with one venue or none it returns the number and no shape, because the shape of one venue is that venue's own. It does not read `mob.hourly_shape_min_venues`; a derived calculation then applies that number and gives a group below it the flat shape."

   The two is not a setting. It is the smallest number of venues that can be pooled.
2. **The smallest number of venues: 3, range 3 to 5, sweep 3, 4 and 5.** Decision 0031 item 6 sets the value. The lower end is 3 because the leave-one-out rule of decision 0062 section 8 needs three. The upper end, 5, is a limit chosen for the test of sensitivity. It was not observed, and no source gives it. The entry says so in its rule.
3. **The row in document 05 changes together with the entry.** The row says today "range and sweep fixed at slice S1", and a test compares that text with the closed list of entries that are not written yet. So the row, the list and the entry in the manifest change in one piece of work. That piece comes after the cache reader gives the first step for itself and another maker has confirmed that change. This record writes no entry.
4. **What a test must show.** For groups with 0, 1, 2 and 3 venues: the right number, no shape at 0 and 1, the exact pooled shape at 2 and 3. At each of the numbers 3, 4 and 5: a group with exactly that number has its pooled shape, and a group with one venue fewer is flat. With the number 3 every result is the same as before the split. The result of the first step is refused by the function that makes the weights of the generator.

## Consequences

- No shape and no weight of the simulated world changes with this record.
- A group with one or two venues stays flat, as today.
- A run of the sweep with 4 or 5 can turn a group from pooled to flat. SYN-08 asks for one rebuild for each value of the sweep; the report states the change and calls it no effect of the real world.

## Alternatives

- **Return the shape of one venue and trust the second step to drop it.** The shape of a named venue would then stand in a result that others can read.
- **Let the first step refuse a group with one venue.** One small group would stop the build, though the rule for it is known.
- **A range from 2.** Decision 0062 section 8 cannot work out its tolerance with two venues.

## Not checked

- How many groups of the real file have three, four or five venues was not looked at. The range was chosen without it.

## Sources

Document 05; decisions 0031, 0062 and 0313 of this repository; `custodian/src/eii_custodian/mobility/hourly.py`; `custodian/tests/test_mobility_settings_named.py`; the answers of the main advisor and the observer of 2026-12-31. No external source is used.
