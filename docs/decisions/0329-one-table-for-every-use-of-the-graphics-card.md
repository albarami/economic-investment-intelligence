# Decision 0329: One table for every use of the graphics card, and four experiments that had no place in the plan

| | |
|---|---|
| Status | Proposed, 2026-12-31. It takes effect when it merges after an independent read by a maker other than its writer. It claims no code, run, measurement or passed check. [Decision 0331](0331-each-trial-has-a-comparison-a-user-and-a-delivery.md) item 3 adds the proof that the card was used |
| Date | 2026-12-31 |
| Owner | Lead 1 |
| Decided by | The owner's direction of 31 December 2026: use the graphics card wherever it helps, and add to the plan the items that were missing from it. The conditions, the homes and the two early trials are the lead's proposal |
| Amends | [Decision 0038](0038-advanced-methods-are-measured-spikes.md): item 3 for two early trials only, item 5 row R15, the inventory rows 8, 11, 14 and 15, and the rejection of gradient-boosted global forecasters for one experiment only. [Decision 0291](0291-the-map-the-conversation-and-the-interface-are-one.md): the card condition of row Q14, and the rows "A second ordering of what was found" and "Dated pictures from above". [TASKS.md](../../TASKS.md): S6-T17, S6-T27, S6-T29, S6-T30, S6-T31, S6-T37, S7-T31, S8-T01 and S8-T10. Documents [01](../01_PROJECT_BRIEF.md), [02](../02_ARCHITECTURE.md), [07](../07_ECONOMIC_METHODS.md) and [14](../14_IMPLEMENTATION_PLAN.md), where they repeat the old condition. The [decision index](../README.md) by one entry |
| Does not amend | Decision 0038 row R5 and its other rejections; the paper, the inputs and the split of row Q14; any privacy, source or release rule; any gate, review, test, limit or tolerance |
| Purpose | Let a prepared offline experiment use the graphics card without first missing a CPU limit, and give each such use exactly one place |
| Read first | Decision 0038 items 1 to 3, 5 and 7; decision 0291 row Q14 and item 11; AGENTS.md rules 10, 12, 16 to 18, 25 and 42 |

## Context

Decision 0038 let three methods use the graphics card (GPU), and only after a CPU run had missed its time limit. Decision 0291 kept that condition. The machine has a suitable card, so the condition only delays experiments that are ready.

Four wished experiments had no full place in the plan: a second-pass ranking model, two kinds of boosted trees, and the detection of change between dated pictures.

## Decision

1. **The table below is the whole list.** An offline use of the card that is not in it needs a record of its own. No task ID is added. The browser that draws the map on a visitor's or the stage machine's card is not meant here.
2. **The missed CPU limit is no longer a condition.** An experiment of the table may use the card when its inputs, its evaluation protocol and its independent review are ready. The CPU reference runs beside it. These conditions hold for every row:
   - Serving and all required tests run on the CPU. No test, gate, command or release needs a card.
   - No random draw made on the card is a figure of record.
   - A card result is evidence of an experiment only. Every released output is reproduced on the CPU and is byte-identical, whatever the number of workers.
   - The assignment step of S4-T18 gets no card exception. Decision 0038 row R5 stands. So does its rejection of shortest paths on the card.
   - A download of model weights or a training run starts only under a named-artifact record (item 3).
   - The record of a run gives the whole duration, the throughput, the peak memory of the card and of the machine, the correctness and the quality on held-out data. A bad result is kept, and the adoption or rejection is written down. A task that does not use the card says why.
3. **The named-artifact record.** It exists before the download or the training. It names the artifact with its version, checksum, origin and licence; the disk budget; a closed list of the inputs; the hardware limits; the evaluation protocol; the responsible role and the reviewer; the end condition; and the cleanup. An approved artifact that is already held is used first. This record approves no artifact, download, training or spending.
4. **Pass marks.** Where the table says "fixed before the run", no source gives a number. The lead fixes the mark and records it before the run, as decision 0038 item 7 has it. Without it the run does not start.
5. **Second-pass ranking model.** S6-T30 measures it together with the encoder. S8-T01 alone uses it, and only after it has passed. It orders closed keys. It writes nothing and supplies no figure.
6. **Boosted trees.** XGBoost and CatBoost are one shared experiment with one protocol, in S6-T27 for series and S6-T17 for demand. For this experiment alone, and on the owner's direction of 31 December 2026, this replaces the line of decision 0038 that rejects gradient-boosted global forecasters. The rejection of Moirai 2.0 stands. The S6-T17 half needs a named observed target from a Public source. Without that target it does not start, and the S6-T27 half goes on alone. The estimate of S6-T17 itself does not change.
7. **Change between dated pictures.** It is a separate sub-step of S7-T31 and replaces the later decision that decision 0291 asked for. Training starts only when both of these exist:
   - a record of its own that admits a source of dated pictures, at least two dates of the same area, with the right of use and the storage place;
   - labelled changes between those dates.

   The lead of slice S7 is responsible for getting both. The swipe of S7-T31 still stores no tile and does not wait for this sub-step. If a prerequisite is missing, the sub-step records that and stops, and no gate waits for it. An adopted result may later appear in the inspector of S6-T37, only as an Inferred fact on an `area` with both dates. It is never a fact about a named building or business, and a picture alone shows neither building work nor use.
8. **Speech.** S8-T10 serves on the CPU. The card is used there for an offline measurement only, and nothing of it starts before the final go-live, by the owner's direction of 29 December 2026. If speech on the CPU misses its limit, a card for serving needs a record of its own.
9. **Two early offline trials.** Each is a named sub-step of its task. Both run beside slice S4 and the open release work, never ahead of them, and off the live page.

   | | Encoder trial, S6-T30 | Zero-shot forecast trial, S6-T27 |
   |---|---|---|
   | Inputs | Phrases written by the team, and Public catalogue text | Public series that are already loaded, and no others |
   | Baselines in the same run | The plain word search and the typed parser | Seasonal naive and the statistical ensemble |
   | Wait lifted for the trial alone | S6-T10 | S6-T14 and S6-T25 |
   | First step | Check the phrases and labels: number, language, origin | Check the number and length of the series; a series that is too short is left out and named |

   - For these two trials alone the order of the slices is lifted too. The order for the real S6-T27 and S6-T30 stays, with all their boxes and the comparison with the coded neighbours.
   - Items 2 to 4 hold for both. The held-out part is fixed before the run.
   - No result of a trial is used, shown or released before its slice. It ticks no box, and it does not replace the run of the slice.
   - No visitor's words, no synthetic record and no protected figure is an input.

## Every use of the card

"Card" says whether the experiment may run on it. The CPU reference always runs.

| Use | Task | Baseline | Split | Pass mark | Card | Prerequisites |
|---|---|---|---|---|---|---|
| Traffic and demand by area and hour (0038 method 11) | S6-T29 | Historical mean and a simple network (MLP) | By area and by future hours | Fixed before the run, in the reviewed paper of row Q14 | Yes | S6-T08, S6-T17, S4-T17; the hourly series of S4-T04, S4-T08 and S4-T17; the paper |
| Zero-shot forecast, Chronos-2 and then TimesFM 2.5 (method 14) | S6-T27 | The statistical ensemble; seasonal naive, drift and simple exponential smoothing stay | Rolling origin in time, by family | Beats the ensemble out of sample, CPU determinism checked; the coverage level of each family is fixed before the run | Yes | S6-T14's approved commit, S6-T25 and the source inputs of S6-T27; early trial: item 9 |
| Encoder for Arabic and English (method 15) | S6-T30 | Code-based neighbours, the plain word search, and the typed parser for the catalogue | Unseen families, by language | Precision at ten, fixed before the run; for the catalogue, fewer router misses | Yes | S6-T10; about 300 labelled pairs; early trial: item 9 |
| Second-pass ranking model (added) | S6-T30, used by S8-T01 | The same list in the encoder's order, without the second pass | The unseen families of the encoder, by language | Fixed before the run: relevant evidence at the top, wrong places, answers held back, time and memory | Yes | The encoder's list from the same S6-T30 run |
| Matching of names across scripts (method 8) | S6-T31 | The reviewed matching of today, frozen before the run | Held-out pairs of the gold set; no company or place on both sides | Precision and recall, fixed before the run; uncertain pairs are never merged | Yes, for the embedding step | S6-T10; reviewed source mappings; about 500 labelled pairs |
| XGBoost and CatBoost, series half (added) | S6-T27 | Seasonal naive and the statistical ensemble | The rolling origins of the zero-shot forecast | Beats the ensemble out of sample; the coverage level of each family is fixed before the run | Yes | As for the zero-shot forecast, without the early trial |
| XGBoost and CatBoost, demand half (added) | S6-T17 | The mean of the training part and a simple linear model | By area, and by future period where the target has one | Fixed before the run | Yes | S6-T17's own estimate; a named observed target from a Public source |
| Change between dated pictures (added) | S7-T31, sub-step; S6-T37 for a later display | "No change" everywhere, and the plain difference of the two pictures | By areas that lie apart | Fixed before the run: missed and false changes, by kind of change | Yes | Item 7: the record that admits the pictures, and the labelled changes |
| Speech to text and voice | S8-T10 | The same models on the CPU | Held-out phrases of the team, by language | Fixed before the run | Offline measurement only | The final go-live; S8-T01, S8-T03 and S8-T06 |

## Consequences

- No box is ticked, no task is added, and no gate or release waits for an experiment.
- A failed experiment keeps its baseline, as decision 0038 has it.
- The training of a model on questions stays with S8-T05 under decision 0291 and gets no permission here.
- Undo: revert the one change. No data and no code depend on it.

## Alternatives

- **Keep the missed CPU limit.** It protects nothing that item 2 does not protect, and it delays work that is ready.
- **Give each added experiment a task of its own.** S6-T17, S6-T27, S6-T30 and S7-T31 already hold the baselines or the views it needs.
- **Leave picture change detection to a later decision.** The owner's direction puts it in the plan. The missing pictures and labels are prerequisites instead.

## For the reviewer

1. The direction received for the early forecast trial named only the wait on S6-T14. Lifting S6-T25 as well is the lead's proposal: S6-T25 waits for tasks of slice S4, so the trial would otherwise wait too.
2. Item 9 also lifts the order of the slices for the two trials. Without that, document 14 would allow neither, because a task is built ahead only inside its own slice.
3. The coded neighbours come from S6-T10. The encoder trial runs before that task and so cannot use them as its baseline. It takes the plain word search and the typed parser.
4. No source names a baseline or a split for the change between pictures and for the demand half of the boosted trees, nor a split for the matching of names, nor any measure for speech. Those cells of the table are the lead's proposal.
5. Decision 0038 row R15 named methods 11, 14 and 15 only. The table also admits method 8, the four added uses and speech.
6. S8-T11 and S8-T16 still name S8-T10 as a dependency, although it starts after the final go-live. This record does not settle that.

## Not checked

- No run was made, no library documentation was read and no model was fetched. Which of these libraries can use the card is confirmed under rule 42 by the task that uses it.

## Sources

Decisions 0038, 0266 and 0291, documents 01, 02, 07 and 14, and TASKS.md at the commit under this record; the owner's directions of 29 and 31 December 2026, held by the lead. No external source is used.
