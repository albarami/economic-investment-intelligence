# Decision 0243: The homes of the invented workers: who has moved, which price, which land use and which grid

| | |
|---|---|
| Status | Accepted. It takes effect when it merges after an independent read by a maker other than its writer. It ticks no box |
| Date | 2026-12-25 |
| Owner | The owner |
| Decided by | The lead's answers of 2026-12-25 to the plan of the homes of task S4-T03, under AGENTS.md rule 46 |
| Amends | Document 05 section 3.1 (the rows `pop.within_zone_weight_source` and `res.address_staleness`), section 5 (the paragraph on housing classes), section 7.1 (the row Residence) and section 8 (SYN-31 to SYN-33); question Q10 of document 05; the S4-T03 amendment line of TASKS.md; OI-167; the Decision records table of docs/README.md |
| Reads | Decision 0050 item 2, in the three readings of item 6. Decision 0219 items 1 to 6 are followed and not changed |
| Purpose | Settle six choices that the plan of the homes could not take from the pack. |
| Read first | Decisions 0030 (items 7 and 9), 0050, 0062 (values 6 and 15), 0137 and 0219; document 05 sections 3.1, 5, 7.1, 8 and 9; TASKS.md S4-T03 |

## Context

Task S4-T03 gives every person of the employment feed one home cell and one housing class. Decision 0050 fixed the shares. The accepted plan found six places where the pack is silent or speaks with two voices: section 7.1 says that nobody moves while SYN-33 speaks of residents who moved; the published sale prices hold several values for one district; no list says which land use is "industrial or mixed"; the grid for family homes was never chosen; the plan was written before decision 0219, which gives the table of all residents to S4-T03; and decision 0050 leaves two cases of its shares open. This record settles them. It changes documents only and claims no built generator, feed or passed gate.

## Decision items

1. **Who has moved.** A mover is a person in labour accommodation who changes employer inside the window. Each qualifying employer changer is counted once, using the last two employers. The sites or cells of the two may coincide: several employers can share one site and several sites one cell. A share `res.address_staleness` of the movers, rounded half to even, is selected and keeps the previous cell; everybody else has the cell of the last employer. The selection is recorded inside the build, coincident cells are counted separately, and selection is never inferred from the equality of two cells. F14 and the December margins are checked again after the assignment. Everybody has one home cell in all months, as section 7.1 asks: the present one, or for a stale record the previous one. The share counts movers and not all residents (decision 0062 value 15). December alone has no movers, so the check of this share stays a named gap there.

2. **Which price.** SYN-32 uses the calculated 2025 residential median per square metre of `pub_property_sale` (`median_price_per_m2`, `property_type` `residential`, `period` 2025). No other year and no other type stands in. The source publishes the sales; the median of a district is a calculation of this project. It is never identified as supplied by the publisher.
   - F15 remains `UNSUPPORTED_COVERAGE` unless the source publishes the qualifying district median, or an explicit amendment to decision 0062 value 6 and its evidence check admits this calculated statistic. This record makes no such amendment.
   - The type `residential` holds land as well as buildings, as the reviewed use map of the sale records assigns them. The price is therefore an order of districts for the sorting, and no statement about the price of a home.
   - A district without this median gives no price. The persons who live there stay in their random order, enter no pair of F15, and are counted in the report. No neighbour's price is used (decision 0030 item 9; OI-167).

3. **Which land use.** Accommodation sites go to cells whose published zoning stands as eligible in one small reviewed file.
   - Each `(source_layer, zoning_code)` is reviewed against its published designation and available use fields. The builder proposes, and a named reader of another maker checks it before the merge. Each row holds the layer, the code, the published designation, the published source that gives it, one of the three words `eligible`, `not_eligible` and `unclassified`, the proposer, the reader and the date.
   - `Zoning` publishes codes without use text, and some areas of `Khor_Wakra_Zoning` carry blank codes. A bare code is no evidence of its meaning. The names of the codes of `Zoning` stand in the publisher's own description of that layer: its legend in Arabic and its code list in English, read on 2026-12-25. That description is fetched through the ordinary fetch and kept with its receipt before a value of a real build rests on it. The names say the kind of a zone. That a zone named industrial or mixed can hold a labour site is an inference of this project, and the file marks it as one; the publisher names no permitted use there and says nothing of homes for workers. Unsupported classifications are refused: a code whose designation no published source gives, a blank code among them, stands in the file as `unclassified` and never as eligible or not eligible by likeness. A cell whose centre lies in such an area receives no site and is counted apart as unclassified, so that the report shows how much of the map nobody could read.
   - The file names every pair of the published table. A pair outside the file stops the build with `homes_land_use_unknown`.
   - The zoning area that holds the centre of a cell decides whether the cell is eligible. Uncovered centres are counted as ineligible. Conflicting centre matches, shared boundaries included, stop the build with `homes_land_use_conflict`; two areas that agree count once.
   - A zone with a positive weight and without an eligible cell stops the build with `homes_zone_no_cell`. A zone with the weight zero receives no site. All-zero weights refuse with `homes_zone_weight_zero` when there are persons to place. With nobody to place, no site is created. No site moves to another zone (SYN-10).

4. **The labour gatherings.** The build uses the receipted `census_zone_lab` fields only after a reviewed source mapping confirms their units and identifies disjoint small and large gathering counts. It refuses unconfirmed units or overlap with `homes_gatherings_mapping`. It multiplies each available count by its corresponding manifest factor and preserves published zeros.
   - *What the held layer shows* (a count over its 91 rows, 2026-12-25, no zone named): 88 rows hold both counts and 3 hold neither. In 77 of the 88, `labor_gathering` is smaller than `Small_gathering`. It can therefore not be the total of all gatherings, and adding the two does not weigh the small ones twice by that way.
   - *What stays an inference:* that `labor_gathering` counts the large gatherings, that the two counts overlap in no other way, and that each counts gatherings and not persons. The publisher does not say so. The mapping writes this down as an inference with its evidence, and its reader accepts or refuses it by name. No text states it as published.
   - *Missing counts.* A zone with one of its two counts empty takes its weight from the other. A zone with both empty, and a zone of the frame that the layer does not hold, has the weight 0 and gets no site. An empty count is not a published zero: the report states the number of zones of each case apart. A negative non-null gathering count stops the build with `homes_gatherings_mapping` before weighting.
   - *Too little room.* If persons in labour accommodation fit no weighted zone although the national total has room, the build stops with `homes_labour_margin`.

5. **Which grid.** `pop.within_zone_weight_source` is `agesex_collapsed`, ASSUMED. Its choices stay `constrained_2020` and `agesex_collapsed`. The sweep over `constrained_2020` needs a reader that does not exist yet. Until it exists, the sweep report names that run as not made; it never counts as passed. This answers Q10 with a default and does not say that one grid is better. The selector is admitted and hashed in the homes reader, and the corresponding sibling keys are admitted in the population reader, in one change; both are tested against the same manifest. SYN-08 remains incomplete until the constrained-grid run exists.

6. **Three readings of decision 0050 item 2.**
   - *The capacities.* They follow decision 0219 items 1 to 6. The December capacities of the municipalities come from the anchored totals and the 2020 split, with the ASSUMED `pop.housing_split_drift` added in points to the labour share of each municipality and taken from its household share; the institution share stays. A share below zero or above one refuses the run with `housing_share_out_of_range`, and nothing is cut to zero. Each municipality is rounded once in whole people, and equal remainders go in the order of decision 0219 item 5. Earlier-only persons are kept separate.
   - *The denominator.* The share of a group counts all its persons in the feed, those with the class `unknown` included. The persons housed in labour accommodation are taken from those whose class is known. If they are too few, the build stops with `homes_class_infeasible`.
   - *The anchored total governs.* If the shares ask for more persons in labour accommodation than `pop.municipal_total` with `pop.housing_split` and `pop.housing_split_drift` holds, the count of the shares yields, in proportion to the groups, and these persons take a family home. The number that yielded always stands in the report, also when it is 0. If the family homes are then above their own anchored total, the build stops with `homes_family_margin`. Nothing is drawn again. Every yield stands in the internal run report and never in the fit report, and every mismatch against the original manifest targets is retained: a count that yielded can fail the fit check against its own target, and that is no fault of the check.

7. **The table of all residents is a piece of its own.** Section 9 of document 05 describes it (F1 to F5, F7 and F8). The homes of this task place workers only and cannot make those checks exact. S4-T03 builds it, as counts and never as rows of persons (decision 0219), before the gate of slice S4. The homes read its zone totals once it exists; until then those checks stay named gaps and are never passed.

## What does not change

No privacy rule, minimum count, tolerance, range, contract field or gate changes. DAT-50 to DAT-54, F14 and F15 stay as they are. The shares and sweeps of decision 0050 stay, and 3% and 8% unknown stay refused runs. A home is a base cell; no row holds an address, a place, a site, a gender or a nationality. No number of this record describes a real person or a real accommodation. The box of decision 0050 in TASKS.md is ticked only when the full window is built.

## Tests that must exist

Each with its planted violation (AGENTS.md rule 37):

- the count of stale homes comes from the movers, and a build that counts all residents fails; a mover whose two employers share one cell is not counted as stale by that; December without movers changes no home;
- another year or another type taken as a stand-in fails; a calculated median handed to F15 as a published one fails; a district without a median, and a cell without a district (OI-167), give no price and are counted;
- a pair of layer and code outside the reviewed file stops the build, and one code with two meanings on two layers is kept apart; two areas over one centre that do not agree stop it; a cell in an unclassified area receives no site and is counted apart; a positive-weight zone without an eligible cell refuses, a zero-weight zone receives no site; all-zero weights refuse when there are persons to place, and with nobody to place no site is created; a cell that an eligible area only touches, with its centre in another area, is not eligible;
- one empty count, both counts empty, a zone that the layer does not hold and a published zero each give their own result; an unconfirmed gathering mapping refuses, and so does a negative count; persons who fit no weighted zone refuse with `homes_labour_margin`, although the national total has room;
- the selector is known to both closed readers, and taking it out of one of them fails;
- a drift that takes the share of a municipality below zero or above one refuses, and a share that is cut to zero in its place fails;
- a share that counts the known persons only fails; at a share of 90% the count yields to the anchored total and the report holds the number.

## Consequences

- The parts of the homes that read prices, land use and gatherings merge after this record is accepted. The parts that work on values handed in may be built before.
- The reviewed land-use file joins the sources of the world build with its hash.
- The run at 90% can reach the anchored total. For orientation, from public figures only: 90% of 1,712,998 private-sector workers (2023) is about 1,541,700, and 1,326,300 of the 2,846,118 persons counted on census night 2020, applied to 3,219,982 residents (2025), is about 1,500,500. At the default shares the count stays below. The national calculation illustrates simultaneous upper shares only; it shows nothing about a municipality or about a sweep of one key.
- Another maker reviews this record before those parts merge.

## Open items

- A reader for `constrained_2020` and the sweep run over it (item 5).
- The fetch and the receipt of the publisher's description of `Zoning`, which names its codes, and the reading of the blank codes of `Khor_Wakra_Zoning` (item 3). Before the receipt no value of a real build rests on those names.
- The reviewed mapping of the two gathering counts (item 4).
- F15 for the calculated median (item 2).
- How many districts have a residential median for 2025, and whether every zone with a weight has an eligible cell. Only a run on the held public files can tell.
- The table of all residents (item 7) is not built. Its box stands under S4-T03 (decision 0219), and S4-T12 judges it by F1 to F5, F7 and F8. A search of the slice's own map and of the carried code of S4-T10 to S4-T12 found the checks and no code that builds the table.

## Amended passages

- **Document 05 section 3.1:** the row `pop.within_zone_weight_source` holds the default of item 5; the row `res.address_staleness` and its manifest description say "the national share of qualifying movers" (item 1).
- **Document 05 section 5:** the paragraph on housing classes names the reviewed file of item 3 and the rule of item 4.
- **Document 05 section 7.1, row Residence:** the assumption names the movers of item 1.
- **Document 05 section 8:** SYN-31 cites item 6, SYN-32 item 2 and SYN-33 item 1. Q10 points to item 5.
- **Document 05, the limitations table and the assumptions:** the residential-moves limitation and assumption 20 describe the employer-change proxy and the single recorded cell across all months; the selector leaves the pending list of assumption 15.
- **TASKS.md S4-T03:** one amendment line that names this record. No box is ticked.
- **OPEN_ITEMS.md OI-167:** names task S4-T03 as its owner. **docs/README.md:** this record in the Decision records table.

## Sources

- The accepted plan of the homes of S4-T03 and the lead's eight answers to it, 2026-12-25 (project records held outside this repository).
- [Decision 0030](0030-frame-grid-by-index-ownership-and-two-nullable-keys.md) items 7 and 9; [decision 0050](0050-the-homes-of-the-generated-workers.md) items 1 and 2; [decision 0062](0062-the-tolerances-of-the-calibration-fit.md) values 6 and 15.
- [05_SYNTHETIC_WORLD_AND_SIMULATION.md](../05_SYNTHETIC_WORLD_AND_SIMULATION.md) sections 3.1, 5, 7.1, 8 and 9, with its public sources [S1], [S5], [S6], [S12] and [S13]; [03_DATA_CONTRACTS.md](../03_DATA_CONTRACTS.md) DAT-50 to DAT-54, the rows `pub_property_sale` and `pub_zoning`.
- The count over the held layer `census_zone_lab` and the list of the published zoning codes, both made in the lead's shell on 2026-12-25 (project records held outside this repository).
- No calibration table and no real record was read for this draft.
