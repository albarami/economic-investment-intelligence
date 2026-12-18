# Decision 0189: The lead-shell accident zone evidence for the accident review in rule 44

| | |
|---|---|
| Status | Proposed, 2026-12-18. Not accepted; nothing under it runs before the owner accepts it |
| Date | 2026-12-18 |
| Scope | AGENTS.md and CLAUDE.md rule 44; [TASKS.md](../../TASKS.md) S3-T12 (the decision 0047 item A29 amendment) and S2-T29 box 11; [document 03](../03_DATA_CONTRACTS.md) `pub_accident_zone` |
| Amends | AGENTS.md and CLAUDE.md rule 44 and their Status row, on acceptance |
| Purpose | Admit one offline lead-shell command that writes, from the selected accident snapshot, the minimal screened evidence the lead needs to confirm the accident measure and build the exact source-zone crosswalk. It is permission to run a reviewed tool. It is not a new source, not a new check and not a release input |
| Read first | [decision 0098](0098-s2-sources-follow-their-first-field-reader.md) item 4; [decision 0047](0047-eiis-own-decision-backlog-and-acceptance-targets.md) item A29; [decision 0144](0144-accident-byte-bound-from-observed-export-sizes.md); [decision 0147](0147-register-handoff-run-in-rule-44.md); AGENTS.md rules 3, 5, 7, 10, 13, 14, 15, 44 and 46 |

## Context and evidence

`pub_accident_zone` is built by `accident_zone_rows` (`custodian/src/eii_custodian/publicdata/accidents.py`). That builder takes a lead-reviewed `AccidentReview`: a confirmation that the published `total` counts accidents and that rows are disjoint, and an exact crosswalk from the source's own `zone` number to `zone.zone_code`. With no confirmed measure, every row is `measure_unconfirmed`. A source zone with no exact reviewed match is `geography_missing`. Neither carries a count.

No existing reviewed output gives the lead what that review needs:
- the accident fetch receipt (`fetch/partitions.py`, `request_receipt`) keeps only each response's address, hash, byte count and row count;
- the reviewed year spans of decision 0144 (`custodian/publicdata/review/s2_t29_sources.yaml`, `accident_spans`) are byte spans per year;
- the blocking start check (`accident_start.py`, `accident_start_check`) returns only the selection identity, hash, retrieval time, years and state.

Nothing exposes the set of source zone numbers or any evidence for the measure. A worker may not read the real snapshot (rule 13). Guessing a crosswalk from zone numbers is forbidden (rule 8). So the lead needs one more lead-shell form. A change to rule 44 needs a decision record (rule 46).

## Proposed decision

1. **The command.** From the repository root, in the lead's own shell:

   ```
   uv run --locked python -m eii_custodian.publicdata.accident_evidence CACHE_DIR OUTPUT
   ```

   `CACHE_DIR` is an existing public cache holding the reviewed accident selection and the verified frame. `OUTPUT` is a new file outside the repository and outside `CACHE_DIR`. Neither value is committed anywhere.

2. **Who may run it.** The lead's own shell only, after a different maker's approval of the producer. Never a worker tool, a test, a gate or continuous integration. Tests use invented snapshots, invented frames and temporary folders only.

3. **What it reads.**
   - The selected `accident` snapshot only, under `reviewed_selections(CACHE_DIR)["accident"]`, through the existing `read_snapshot` with its receipt checks.
   - The frame's `zone_code` list, through the existing verified frame reader.
   - Nothing else. No other key, no network, no environment setting.

4. **What it writes,** one JSON file at `OUTPUT`, holding only:
   - (a) the selection identity and the verified body digest;
   - (b) the sorted distinct values of the source `zone` field, with no count per zone;
   - (c) the observed field names, and the type, minimum and maximum of `total`;
   - (d) the number of (`zone`, year of `accident_year`) keys that occur more than once;
   - (e) the publisher's own description of `total` and `zone` if the retrieved catalogue response holds one, otherwise the closed value `publisher_description_not_captured`;
   - (f) the frame's sorted `zone_code` list.
   It writes no street, time, weather, person, vehicle or coordinate value (rule 10). It writes nothing into the repository, `CACHE_DIR` or any release. On success it prints only the output's byte hash and the counts of (b) and (f). On a refusal it prints only a fixed reason code.

5. **Its use.** The lead reads `OUTPUT` and writes the tracked accident review file that the S3-T12 box 11 F1 and F2 change defines. That file carries the same selection identity and body digest as (a). The release build refuses a review whose identity or digest differs from the selection, and releases no count without a confirmed measure and an exact reviewed crosswalk. A source zone with no exact match stays unmatched; nothing is inferred from zone numbers.

6. **Refusals.** A missing selection, a receipt that fails its checks, a missing field, a non-integer `zone` or `total`, an absent or unverified frame, and an `OUTPUT` that exists, lies inside the repository or lies inside `CACHE_DIR` each refuse with their own named reason. A refusal ends the run and is never worked around.

7. **What stays forbidden.** This record does not change:
   - decision 0098 item 4, decision 0144, the accident fetch and its receipts;
   - `accident_zone_rows`, `accident_start_check` and the release build;
   - the rule that no accident figure is released before the live public build evidence of OI-275 holds.
   No other form of the command is admitted, and no admission policy, test, gate or continuous integration changes.

8. **Boxes.** This record clears only the records precondition of the lead's accident review. S2-T29 box 11 and the S3-T12 A29 amendment still need the merged F1 and F2 change, the merged emitter, the lead's actual run, the tracked review, the F3 browser layer, and the normal review and gate evidence. Each needs its own receipt, and nothing is ticked by a run.

## Alternative considered

Folding the evidence into `./eii build-public` would change an approved command's behaviour for every source. Reading the snapshot by hand would break rule 44's closed command list and leave no reviewed, repeatable trace. The separate lead-shell form changes nothing that already runs.

## Consequences and limits

On acceptance, the command text of item 1 is appended to rule 44 of AGENTS.md and CLAUDE.md in one change. The two files stay byte-identical and their Status row names this decision. The producer merges after that, under its own approval and hosted checks. Any change to the command's form, inputs or outputs needs a new decision under rule 46.

## Sources

- `custodian/src/eii_custodian/publicdata/accidents.py` (`AccidentReview`, `accident_zone_rows`).
- `custodian/src/eii_custodian/publicdata/accident_start.py` (`accident_start_check`, its returned fields).
- `custodian/src/eii_custodian/publicdata/fetch/partitions.py` (`partition_export`, `request_receipt`).
- `custodian/publicdata/review/s2_t29_sources.yaml` (`accident_spans`).
- [Document 03](../03_DATA_CONTRACTS.md), `pub_accident_zone` and the `accident_count` metric.
- [TASKS.md](../../TASKS.md), S3-T12 and S2-T29.
