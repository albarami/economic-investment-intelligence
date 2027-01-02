# Decision 0194: Accident evidence reads the frame binding

| | |
|---|---|
| Status | Proposed, 2026-12-21. Not accepted; acceptance is the owner's alone (rule 46). |
| Date | 2026-12-21 |
| Scope | [Decision 0189](0189-accident-zone-evidence-run-in-rule-44.md) items 3 and 4; [TASKS.md](../../TASKS.md) S2-T29 box 11 and S3-T12 box 11 |
| Amends | [Decision 0189](0189-accident-zone-evidence-run-in-rule-44.md) items 3 and 4, on acceptance |
| Purpose | Admit, to the existing lead-shell accident zone evidence command, the persisted frame-step binding and the read inputs of the unchanged start check and binding check, and add the start check's five-field object to that command's output. The command text of decision 0189 item 1 stays as written |
| Read first | [decision 0189](0189-accident-zone-evidence-run-in-rule-44.md) items 1 to 8; [decision 0102](0102-register-projection-run-in-rule-44.md); [decision 0147](0147-register-handoff-run-in-rule-44.md); AGENTS.md rules 44 and 46 |

## Context and evidence

Decision 0189 admits one offline lead-shell command that writes the minimal screened accident zone evidence. Its item 3 names what that command reads. Its item 4 names what that command writes. At this tree, item 3 still reads the frame's `zone_code` list through the existing verified frame reader, and it admits nothing else. This amendment keeps that `zone_code` read: after the binding read through `read_frame_binding`, the list is read only from frame bytes whose SHA-256 equals the digest that reader returned. A mismatch refuses as `frame_binding_stale`, and nothing is written.

The frame step's own digest is the binding this command needs. The corrected statement 3 of the T29 item 11 proof keeps three artefacts distinct, in these words:

- The original frame binding is the digest of the frame step itself, the one the draw path binds in memory. It is still not persisted at B. Ruling L-6862 item 2 stands, and so does its operational gap.
- The candidate digest is the release producer's `files["assembly/frame.json"]`, in assembly/release_candidate.json and then in assembly/release.json. It is the digest of the frame read at candidate preparation, not a persisted copy of the frame step's binding.
- The register bundle's `frame_sha256` binds the grid-cell ownership set. It does not bind zone_code or the bytes of frame.json (decisions 0102 and 0147).

A structural read of `assembly/frame.json` can hash the bytes now on disk. It cannot recover the frame step's own binding, because that digest is not persisted at B. Using the candidate digest, or the register bundle's `frame_sha256`, would bind a different artefact.

The Part A carry, commit `b6cf33ee64c6`, a single parent of this tree and not yet merged, persists that frame-step digest and adds the reader. An independent read approved Part A. The carry's lines, as they stand in that diff:

- `custodian/src/eii_custodian/publicdata/assembly_adapters.py`: `Production.frame` writes the binding with `write_record(self.cache, FRAME_BINDING_NAME, frame_binding(outputs[FRAME_NAME]))`, updates `self.files`, and returns both file digests.
- `custodian/src/eii_custodian/publicdata/assembly_inventory.py`: the `frame` inventory item's outputs become `("assembly/frame.json", "assembly/frame_binding.json")`.
- `custodian/src/eii_custodian/publicdata/assembly_io.py`: `FRAME_NAME = "assembly/frame.json"` and `FRAME_BINDING_NAME = "assembly/frame_binding.json"`; `frame_binding(digest)` returns `method` `public-assembly.frame_binding`, `method_version` `"1"`, and `frame` holding `name` `FRAME_NAME` and `sha256`; `read_frame_binding(root)` returns the persisted digest only after checking the file, and refuses with `frame_binding_missing`, `frame_binding_invalid`, `frame_missing` or `frame_binding_stale`. The reader compares the current frame's hash against the persisted digest. It does not take a self-hash of the frame as the expected value.

Part A is not on this tree. This record takes effect only after Part A lands and the owner accepts this record. Until then, decision 0189 items 3 and 4 stay as accepted.

The evidence command also needs the blocking start check before it reads the accident table, and the binding check that the producer bound the same identity, digest and years. Decision 0189 item 7 leaves `accident_start_check` unchanged. Item 3 as accepted does not name the files those two functions read. This amendment names those reads and leaves both functions unchanged.

## Decision

Decision 0189 items 3 and 4, as accepted, read:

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

On acceptance, after Part A has landed, those two items read:

3. **What it reads.**
   - The selected `accident` snapshot only, under `reviewed_selections(CACHE_DIR)["accident"]`, through the existing `read_snapshot` with its receipt checks.
   - The frame step's persisted binding, `assembly/frame_binding.json`, through `read_frame_binding` (`custodian/src/eii_custodian/publicdata/assembly_io.py`). That reader returns the frame step's persisted digest only after checking the binding file against the current `assembly/frame.json`, and refuses with `frame_binding_missing`, `frame_binding_invalid`, `frame_missing` or `frame_binding_stale`.
   - Then the frame's `zone_code` list, through the existing verified frame reader, read only from frame bytes whose SHA-256 equals the digest `read_frame_binding` returned. A mismatch refuses as `frame_binding_stale`, and nothing is written.
   - The read inputs of the unchanged `accident_start_check` (`custodian/src/eii_custodian/publicdata/accident_start.py`): the review spans, `accident_spans`, through `load_partition_spans`; the selection, through `reviewed_selections`; the selected snapshot, through `read_snapshot`; the assembly selection record `assembly/reviewed_selections.json`; the assembly audit `assembly/final_audit.json`; and the build run `build-run.json`.
   - The read input of the unchanged `binding_agrees` (`custodian/src/eii_custodian/publicdata/accident_producer.py`): the accident phase binding `assembly/accident_zones.json`.
   - Nothing else. No other key, no network, no environment setting. The candidate digest in `assembly/release_candidate.json` or `assembly/release.json`, and the register bundle's `frame_sha256`, are not inputs.

4. **What it writes,** one JSON file at `OUTPUT`, holding only:
   - (a) the selection identity and the verified body digest;
   - (b) the sorted distinct values of the source `zone` field, with no count per zone;
   - (c) the observed field names, and the type, minimum and maximum of `total`;
   - (d) the number of (`zone`, year of `accident_year`) keys that occur more than once;
   - (e) the publisher's own description of `total` and `zone` if the retrieved catalogue response holds one, otherwise the closed value `publisher_description_not_captured`;
   - (f) the frame's sorted `zone_code` list;
   - (g) the exact object `accident_start_check` returns: the five fields `state`, `identity`, `sha256`, `retrieved_utc` and `years`.
   It writes no street, time, weather, person, vehicle or coordinate value (rule 10). It writes nothing into the repository, `CACHE_DIR` or any release. On success it prints only the output's byte hash and the counts of (b) and (f). On a refusal it prints only a fixed reason code.

This amendment admits exactly those three things: the frame-binding input through `read_frame_binding`, with decision 0189's own `zone_code` read kept after that binding and only from bytes matching that digest, the named read inputs of the unchanged start check and binding check, and the five-field object as one more output field. It admits nothing more.

## What does not change

- Decision 0189 item 1's command text stays as written. AGENTS.md and CLAUDE.md rule 44 therefore keep that command text. This record does not amend rule 44.
- Decision 0189 item 2 stays: the lead's own shell only, after a different maker's approval of the producer; never a worker tool, a test, a gate or continuous integration. Tests use invented snapshots, invented frames and temporary folders only.
- Decision 0189 item 6's refusals stay. The binding reader's own four refusal codes, `frame_binding_missing`, `frame_binding_invalid`, `frame_missing` and `frame_binding_stale`, add to that set. A refusal still ends the run and is never worked around.
- Decision 0189 item 7's forbidden list stays: decision 0098 item 4, decision 0144, the accident fetch and its receipts; `accident_zone_rows`, `accident_start_check` and the release build; the rule that no accident figure is released before the live public build evidence of OI-275 holds. No other form of the command is admitted.
- The disclosure, output-location and stdout limits of item 4 stay: no street, time, weather, person, vehicle or coordinate value; nothing written into the repository, `CACHE_DIR` or any release; on success only the output's byte hash and the counts of (b) and (f); on a refusal only a fixed reason code. `OUTPUT` remains a new file outside the repository and outside `CACHE_DIR`.

## Alternative considered

Reading the release producer's candidate digest of `assembly/frame.json` instead of the frame-step binding. The corrected statement 3 rules that out: the candidate digest is the digest of the frame read at candidate preparation, not a persisted copy of the frame step's binding. The register bundle's `frame_sha256` is likewise a different artefact: it binds the grid-cell ownership set, and it does not bind `zone_code` or the bytes of `frame.json`.

## Consequences and limits

This record is a proposal. Acceptance is the owner's alone (rule 46). It takes effect only after Part A lands and the owner accepts.

The later emitter change, which reads the binding through `read_frame_binding` before the existing `zone_code` read and writes the five-field object, follows only after that acceptance and after Part A has merged. That change is not this record.

The binding exists only after an assembly rebuild on code that holds Part A. An old frame cannot be bound after the fact. Item 11 section 2 therefore needs an assembly rebuild on code holding Part A. It cannot be filled from an earlier release or cache that lacks `assembly/frame_binding.json`.

This record ticks no box. S2-T29 box 11 and S3-T12 box 11 stay open. Decision 0189 item 8 still names the merged F1 and F2 change, the merged emitter, the lead's actual run, the tracked review, the F3 browser layer, and the normal review and gate evidence. Each needs its own receipt.

## Sources

- [Decision 0189](0189-accident-zone-evidence-run-in-rule-44.md), items 1 to 8, including the accepted items 3 and 4 quoted above.
- [Decision 0102](0102-register-projection-run-in-rule-44.md) and [decision 0147](0147-register-handoff-run-in-rule-44.md), for the register bundle's `frame_sha256`.
- The corrected statement 3 of the T29 item 11 proof, quoted in **Context and evidence**.
- The Part A carry, commit `b6cf33ee64c6`, and the independent read that approved it.
- `custodian/src/eii_custodian/publicdata/assembly_adapters.py` (`Production.frame`), as changed by that carry.
- `custodian/src/eii_custodian/publicdata/assembly_inventory.py` (the `frame` inventory item), as changed by that carry.
- `custodian/src/eii_custodian/publicdata/assembly_io.py` (`FRAME_NAME`, `FRAME_BINDING_NAME`, `frame_binding`, `read_frame_binding`), as changed by that carry.
- `custodian/src/eii_custodian/publicdata/accident_start.py` (`accident_start_check` and its returned fields `state`, `identity`, `sha256`, `retrieved_utc` and `years`).
- `custodian/src/eii_custodian/publicdata/accident_producer.py` (`binding_agrees`, `PHASE_RECORD`).
- `custodian/src/eii_custodian/publicdata/fetch/partitions.py` (`load_partition_spans`, `accident_spans`).
- `custodian/src/eii_custodian/publicdata/fetch/resume.py` (`RUN_NAME`, `build-run.json`).
- `custodian/src/eii_custodian/publicdata/fetch/snapshots.py` (`reviewed_selections`, `read_snapshot`).
