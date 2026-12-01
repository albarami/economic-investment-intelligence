# Decision 0147: The lead-shell register handoff to the award match in rule 44

| | |
|---|---|
| Status | Accepted, 2026-12-01, by the owner (relayed at 23:52:44 Doha): "I accept decision 0147 as written on PR 215 at the reviewed head 799a9409. This covers the single lead-shell register handoff command and the rule 44 addition in AGENTS.md and CLAUDE.md. Nothing else is accepted, and nothing wider." Accepted with the one condition in **Acceptance condition** below; another maker approved this record's text at 799a9409 |
| Date | 2026-12-01 |
| Scope | AGENTS.md and CLAUDE.md rule 44; [TASKS.md](../../TASKS.md) S2-T29 (the award match report box); `custodian/src/eii_custodian/publicdata/registers/README.md` **Award register handoff**; [document 03](../03_DATA_CONTRACTS.md), the awards intake manifest |
| Amends | AGENTS.md and CLAUDE.md rule 44 and their Status row, on acceptance |
| Purpose | Admit one lead-shell command that publishes the pinned register projection as archived register selections for the existing award match, so the match can run on the ordinary path; it is permission to run a reviewed tool, not a new check and not a new data source |
| Read first | [decision 0102](0102-register-projection-run-in-rule-44.md) items 1 to 6; [decision 0022](0022-real-register-companies-with-a-synthetic-world.md) items 1 and 8; [decision 0131](0131-the-public-company-register-and-its-remaining-gaps.md); AGENTS.md rules 3, 8, 13, 14, 44 and 46 |

## Context and evidence

S2-T29 has an open box: "a match report joins the awards to the company registers by registration number only after the independent name-consistency check used elsewhere, keeps and counts unmatched rows and never joins by name alone". The match reader already exists. It takes its register side from the awards intake manifest, whose `register_selections` each name an archived public register key and identity, a JSON-records or CSV-records format, and the registration and name columns ([document 03](../03_DATA_CONTRACTS.md), the awards intake manifest). No inline register rows are accepted.

What is missing is the archived register selection itself. Something must write a hash-indexed snapshot of the register cards, with a build-written sidecar, under `biz_register/` and `fc_register/` in the public cache. Of the rule-44 forms:

- `./eii build-public` writes the cache, but its fetch pass, where the award match runs, has no verified frame to load the register bundle with;
- the decision 0102 projection command writes only its own output folder, and its approved outputs must stay unchanged.

So the match needs one more lead-shell form. A change to rule 44 needs a decision record (rule 46). The producer is already built and reviewed on its own branch: the S2-T29 box 16 change, commit `a495d17f`, adds the module `custodian/src/eii_custodian/publicdata/registers/handoff.py`, its tests, a README section and one sentence of document 03. Another maker approved that commit with no blocking finding. It merges only after this record is accepted.

## Proposed decision

1. **The command.** From the repository root, in the lead's own shell:

   ```
   uv run --locked python -m eii_custodian.publicdata.registers.handoff \
       --bundle BUNDLE_DIR \
       --pin PIN_JSON \
       --frame-cells FRAME_CELLS_JSON \
       --frame-sha256 FRAME_SHA256 \
       --cache CACHE_DIR
   ```

   Every value is a placeholder the lead supplies. `BUNDLE_DIR` and `PIN_JSON` are the staged `register_bundle/` and its `register_bundle_pin.json` of decision 0102 item 4. `FRAME_CELLS_JSON` and `FRAME_SHA256` are the same frame-cells file and byte hash that decision 0102 item 1 names. `CACHE_DIR` is an existing public cache directory. No real value, path or hash is committed here.

2. **Who may run it.** The lead's own shell only; never a worker tool, a test, a gate or continuous integration. Automated tests keep invented stand-in bundles; no test reads a real bundle or cache.

3. **What it reads.** Only the frame-cells file, checked against its hash, and the pinned bundle, through the existing `load_bundle` with its pin, manifest, receipt-chain and frame-ownership checks. It reads no register file, sibling index or environment setting, and fetches nothing.

4. **What it writes.** Under `CACHE_DIR` it publishes, through the existing snapshot writer, one JSON-records snapshot for each of `biz_register/projection` and `fc_register/projection`. Each snapshot holds every card of that source in bundle order, with its registration and one stored name: the English name when it is not blank, otherwise the Arabic name. No card is dropped or deduplicated. Each sidecar copies the current source receipt's attribution fields, and keeps that receipt's hash and the projection manifest's hash. On success it prints only the two register selections (key, identity, format and the two column names). On a refusal it prints only a fixed reason code. The lead places the printed selections into the awards intake manifest by hand.

5. **Refusals.** A blank name or registration, a missing or repeated current source receipt, and a missing, non-directory or symbolic-link cache each refuse with their own named reason. Every argument, frame, pinned-bundle and snapshot check keeps its existing refusal. A refusal ends the run and is never worked around.

6. **What stays forbidden.** This record does not change: decision 0102 and its command's form, inputs and outputs; `read_registers`, `match_register` and `load_bundle`; the rule that no register byte or value enters the repository, a fixture, a log, a brief, a model request or a worker's or reviewer's view (decision 0022 item 8; rules 3, 13, 14 and 15); and the rule that the release assembly never reads a register file. No other form of the command is admitted. No admission policy, test, gate or continuous integration changes.

7. **Boxes.** This record and its rule-44 amendment clear only the records precondition of the S2-T29 match-report box. The box then needs the merged producer, the lead's actual run, the awards intake manifest naming the published selections, the match report itself and the normal review and gate evidence. It stays unproven until each has its own receipt.

## Alternative considered

Giving the build-public fetch pass a verified frame so it could load the bundle itself. That would move frame work into the fetch pass and change an approved command's behaviour for every source. The separate lead-shell form changes nothing that already runs.

## Consequences and limits

On acceptance, the command text of item 1 is appended to rule 44 of AGENTS.md and CLAUDE.md in one change; the two files stay byte-identical and their Status row names this decision. The producer commit merges after that, under its own approval and hosted checks. A successful run ticks no box by itself. Any change to the command's form, inputs or outputs needs a new decision under rule 46.

## Acceptance condition

The owner accepted this record with one condition, in the owner's words: "The reader's finding (b) goes into the acceptance record and the operator handoff, with the lead as owner. A refusal on the second register source can leave the first snapshot in place. Nobody may treat a partial run as a finished one."

- The finding. The command publishes the two sources one after the other. A refusal on the second source ends the run after the first source's snapshot is already published, so that snapshot stays in the cache.
- The rule. A run is finished only when it prints both register selections. A run that refused, or printed fewer than two selections, is a partial run. Its printed reason code is recorded, no selection from it enters the awards intake manifest, and no box is claimed on it.
- The operator handoff. Rule 44 of AGENTS.md and CLAUDE.md carries the same sentence beside the command.
- Owner: the lead.

## Sources

- S2-T29 box 16 change, commit `a495d17f`: `custodian/src/eii_custodian/publicdata/registers/handoff.py` (its `main` argument list) and `custodian/src/eii_custodian/publicdata/registers/README.md` **Award register handoff**.
- [Document 03](../03_DATA_CONTRACTS.md), the awards intake manifest (`register_selections`).
- [TASKS.md](../../TASKS.md), task S2-T29 (the match-report box).
- [Decision 0102](0102-register-projection-run-in-rule-44.md) items 1 to 6 (the projection command and the staged, pinned bundle).
- [Decision 0022](0022-real-register-companies-with-a-synthetic-world.md) items 1 and 8 (the lead's own shell; no register value outside it).
