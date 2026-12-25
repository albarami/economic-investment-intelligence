# Decision 0257: One offline replay assembly for each Public release whose data code changed

| | |
|---|---|
| Status | Proposed by lead 1, 2026-12-25. It takes effect when this record merges after an independent read by a maker other than its writer |
| Date | 2026-12-25 |
| Owner | Lead 1, who runs it |
| Amends | [Decision 0204](0204-one-offline-replay-assembly-for-the-next-public-release.md) items 1, 3, 5 and 6, as said below; AGENTS.md and CLAUDE.md rule 44 and their Status row; document 13, **S3-T28 Public assembly producer** |
| Does not amend | Any check of the replay, of the build, of the release, of privacy or of accounting; decision 0204 items 2, 4, 7 and 8, its section on the profile and the accident layer; `scripts/release_replay.py`, which stays as it is; `scripts/acq38_retained.py`, which stays without authority |
| Purpose | Let a later Public release be assembled from the inputs that are already held when a change of the code changes its tables, with no request to any source |
| Read first | Decision 0204; [decision 0239](0239-a-published-range-of-guide-prices-is-released-as-a-range.md); document 13, **S3-T28 Public assembly producer** |

## Context

Decision 0204 gave one run of the offline replay to one release. That run completed on 2026-12-23, so its authority has ended. The releases after it used the same assembly, because no difference of the code changed one of its tables.

The next release differs. Decision 0239 releases a published range of guide prices with both of its bounds, and the table `pub_land_price` gets two columns. The assembly on hand does not hold them, and the release build refuses a table without its columns. The inputs have not changed: the same held files, the same selection, the same seed.

Two other ways were looked at. A new fetch could change numbers and would need every review of the selections again. Adding the two columns to the finished assembly by a separate script would make rows that no assembly made and no audit saw.

## Decision

1. **One completed assembly for one release.** A Public release may be assembled by one offline replay with `scripts/release_replay.py` when the difference between its commit and the commit of the assembly on hand touches code that the assembly uses: `custodian/src/eii_custodian/publicdata/`, `custodian/src/eii_custodian/release/`, `custodian/src/eii_custodian/conformance/` or `core/src/eii_core/`. The authority for that release ends when its run completes an assembly. A run that refuses or is stopped has made no assembly: its log is kept, its cause is written down, and it may be started again on the same inputs file. When no such code changed, the assembly on hand stands and no replay is run.
2. **The same inputs.** The replay uses the held files, the selection, the seed, the profile `full` with its empty list, and the recorded outcome of the fetch that decision 0204 names. Of the inputs file only the commit, the folder of the evidence and, where a held part has moved, its place may differ. The hash of the new file is recorded before the run. It names decision 0204 and ruling L-7276, as the program demands, and the record of the run names the hash of the inputs file. Lead 1 writes in the run log that the run stands on this decision. Another input, a new capture or another selection is outside this record.
3. **What need not be repeated.** The forms `source` and `select` made the source folder and the selection once. When both are still in place, they are not run again. Instead lead 1 proves before the run that every file which a pinned key names, the two kept records of decision 0204 item 4 and the derived file still have their recorded hashes, that the selection file has its recorded hash, and that the two reissue checks and the offline award replay exit 0. The proof is written to a folder of its own before the run. One difference stops the run.
4. **The assembly on hand is kept.** Before the run its records are moved, not deleted, to a folder of their own with a list of their hashes. They stay there until the new release has been public for a day. The folders of the finished releases are not touched, because the running services read them.
5. **The expected change is written down first.** Before the run lead 1 records the tables and stages that the change of the code is to change. For the first use they are `pub_land_price` with its coverage lines in the stage `gis_property_singles`, and what the stages `final_audit`, `draw` and `reports` say about it.
6. **The proof after the run.** `compare` runs as decision 0204 item 6 says. That program compares with one folder only, the records of the first release. In addition lead 1 compares the new records with those of the assembly on hand (the moved folder of item 4), table by table, by a script whose output is kept with the evidence. Every table outside the written list must be equal in all its rows, apart from times of the run. Another difference is reported by stage, table and field without values, and the assembly is not used until the difference is explained in writing. For the first use the number of released price rows, of ranges, of uses without a price and of districts without a source row is counted from the held source and must equal the coverage lines.
7. **The rest stays.** Merged code only, alone on the machine, every network connection refused, `snapshot_pins.json` out of the release cache before the build, and no accident table in the release. A candidate of the release is read by another maker as before.

## Rule 44

In AGENTS.md and CLAUDE.md the sentence of decision 0204 reads from now on:

> `uv run --locked --offline --all-packages --group engine python -I scripts/release_replay.py FORM --inputs FILE --expect-inputs-sha256 HEX`, with FORM one of `source`, `select`, `run` and `compare`, is the offline replay assembly of a Public release under decisions 0204 and 0257: the lead's own shell only, after a different maker's approval, on merged code, in the order of those records, with every network connection refused; never a worker, a test, a gate or CI on a real cache; for one release it ends with the one completed assembly, from the held inputs that decision 0204 names, and any other use needs a new decision record.

## Limits

- The second folder of records needs about 21 GB of disk until it may go.
- A source that changed since the fetch is not seen by a replay. Its date stays the date of the capture, and the page shows it.
- This record says nothing about a refresh of the sources. That has its own schedule.
