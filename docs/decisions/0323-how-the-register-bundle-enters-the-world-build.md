# Decision 0323: How the register bundle enters the closed world build

| | |
|---|---|
| Status | Accepted by the main advisor and the observer of the build on 2026-12-31, item 11 included. It takes effect when this change is on the base branch. The code was built on invented stand-ins and is on the base branch; its security reads by a maker other than its writer are APPROVED, and the hosted sandbox proof passed (OI-185). No real register file is opened by this acceptance |
| Date | 2026-12-31 |
| Owner | Lead 3 |
| Scope | The read-only places of `build-world` for the register bundle, its pin and the sealed register snapshot; how the set of map cells and the activity map are bound; S4-T02 |
| Amends | Decision 0102 item 4, by one addition: for the world build the lead stages the same output and its pin a second time, outside the public cache (item 2); proposed decision 0033 item 9, for the register part that decision 0241 item 7 left open; ARC-09 and ARC-97 in document 02; Q11 of document 05; OI-185 |
| Does not amend | The rest of decision 0102 and all of decision 0147: their commands, inputs, outputs and items 6, and the staging for the release assembly; decision 0241, whose item 7 stays with the calibration set alone; decision 0240; rules 3 and 13; `build-release`; any privacy rule, gate, minimum or tolerance |
| Purpose | Give the closed build the register companies without a second way to them |
| Read first | Decision 0240 item 1; decision 0241 item 7; ARC-09; OI-185 |

## Context

- The world build takes its companies from the checked register bundle, bound to its pin (decision 0240 item 1). The build stops today with `WORLD_MOUNT_ROLES_OI185`, because no place inside the sandbox is decided for the bundle.
- The bundle holds `manifest.json` and two tables, `pub_register_company` and `pub_register_snapshot`. Each table covers both registers under one pin. So the financial centre has no file of its own.
- Two facts of the present launcher matter here. It binds the public cache as one folder, in every step and in both profiles; decisions 0102 and 0147 stage the bundle in an allowed assembly cache. And it binds the vault of the build as one writable folder. So a bundle inside the bound cache, or a snapshot inside the bound vault, would have a second way in, whatever place it also gets.
- No register file, bundle, pin or snapshot was opened for this record. It rests on the code, its tests and the accepted records.

## Decision

1. **Three roles, each file bound singly.** No folder of the bundle or of the snapshot is bound. The launcher makes the empty folders inside and seals them after the last bind.

   | Role | Places inside | Who gets it |
   |---|---|---|
   | Register bundle | `/register/bundle/manifest.json`, `/register/bundle/tables/pub_register_company.parquet`, `/register/bundle/tables/pub_register_snapshot.parquet` | The second step of `build-world` alone |
   | Register pin | `/register/register.pin.json` | The same step alone |
   | Sealed snapshot | `/register/snapshot/feed_manifest.json`, `coverage.json`, `legal_entity.csv`, `establishment.csv` and `establishment_activity.csv` in the same folder | Only a step that starts after the sealing |

   Every bind is read-only. The first step, `build-release`, a probe and every other operation get none. The bundle and its pin come together or not at all. A step that holds the sealed snapshot holds neither the bundle nor the pin.

2. **Where the launcher takes them.** A setting of the launcher of the world build only, `EII_REGISTER_BUNDLE`, names the folder that holds `register_bundle/` and `register_bundle_pin.json`, in the form of decision 0102 item 4. This is a second staging of the same files for the world build alone; the staging in the assembly cache stays as decision 0102 has it. The product never reads the setting. No argument, search or other setting names a file. The world build still reads neither `EII_REGISTER_FILE` nor `EII_FC_REGISTER_FILE`.

3. **Opened once, checked, then handed over.** The launcher opens each file as in decision 0241 item 7 step 2 and hands its descriptor to the sandbox. A path is never looked up a second time.
   - Before a file is opened: `WORLD_INPUT_OPERATION` for another operation or step, `WORLD_INPUT_SETTING` for an absent setting, `WORLD_INPUT_MODE` for a writable mode, `WORLD_INPUT_MEMBER` for a missing file or for one more name beside the closed list, in the bundle, in its `tables` folder or in the snapshot.
   - On the open descriptor: `WORLD_INPUT_KIND`, `WORLD_INPUT_LINK` and `WORLD_INPUT_ALIAS`, with the meanings of decision 0241.
   - A refusal hands over no descriptor, and the launcher closes each one that it opened.

4. **No second way in.** Before the sandbox starts, the launcher compares the identity of each file of item 1 with every folder that it binds. `WORLD_INPUT_ALIAS` refuses the start when:
   - the bound public cache holds the bundle, its pin or the folder of the setting, or lies inside that folder;
   - a writable folder of the step holds the bundle, the pin or the sealed snapshot, or lies inside one of their folders.

   So the bundle of the setting stands outside the cache that the world build binds. The two projections that decision 0147 item 4 publishes into a public cache are not changed; the world build opens neither.

5. **The sums, before a row is read.** The second step calls `load_bundle` as it is. It compares the manifest with the pin and the cells with the manifest before it opens a table, and it compares the bytes of each table with the manifest before it reads a row of that table. The digest of the pin goes into the signed input record of SYN-03, beside the digests that decision 0241 item 8 names. As the package README says, the pin is the root of trust: a bundle exchanged together with its pin is seen only against that record. The lead therefore hands the launcher the reviewed digest of the pin (item 9), and the launcher refuses another pin with `digest`, before the second step starts.

6. **The map cells.** They get no place of their own. The set is the column `cell` of the `grid_cell` table of the same run, read in the verified public cache that the sandbox already holds. It is no file handed over beside it.
   - The binding is exact: `load_bundle` compares the digest of the whole sorted set with `frame_sha256` of the pinned manifest. A missing, a changed and an additional cell each refuse with `frame_hash_mismatch`, before a table of the register is opened.
   - A grid table that is absent, or whose bytes differ from the manifest of the public cache, refuses with the present code of the cache check, before the set is formed.

7. **The activity map.** It is a public file of the repository, never a file of the register's folder. It is the reviewed map of decision 0240 item 7, and it does not exist yet.
   - It is bound singly and read-only at `/register/activity_map.json`, in the second step alone, from the code root. This is a place for a file of the repository and no fourth role for a private input.
   - The repository holds its digest beside it. The launcher compares the bytes of the open descriptor with that digest before it hands the file over. A missing map refuses with `WORLD_INPUT_MEMBER`, a changed one with `digest`. The second step compares again what it read, and the input record keeps the digest.
   - A second map, also one that lies in the folder of the setting, is an additional name and refuses with `WORLD_INPUT_MEMBER`.

8. **The snapshot.** The second step writes it, checks it and seals it, as today. It has no place under `/register/snapshot` in that step. The sealing step returns the digest of `feed_manifest.json` through the private channel of decision 0241 item 7. A later step receives that digest the same way and refuses another one with `digest`; the sums of the tables stand in that manifest.
   - The launcher gives a later step a writable folder that does not hold the snapshot (item 4). A write to the snapshot, and a write to the bundle or its pin, must fail with `EROFS`.

9. **What never leaves.** No name, number, count, sum, path or setting of the register's files stands in an argument that a process list shows, a child's environment, an answer, an error, a log or a review packet. An error names a role and a closed code, nothing else. The reviewed digest of the pin reaches the launcher through a private file descriptor, not as a word of the command line.

10. **No other input.** A further file needs its own record. This record names no place for the company workbook, a monthly register file, the licence numbers or the published projections of decision 0147.

11. **What it allows, and when.** On invented stand-ins the code may be built now. No real register file or bundle is opened, named or bound, no real world is built and no box is ticked before this record is accepted, the security review is approved and the sandbox proof passes. Until then `WORLD_MOUNT_ROLES_OI185` stays, and so does OI-185.

## Tests required

Each case is one fault with every other input valid, each has a planted fault of its own, and each plant turns its test red at the intended assertion. All files are invented.

| The one fault | Exact answer |
|---|---|
| Another operation, the first step, `build-release` or a probe asks for a register role | `WORLD_INPUT_OPERATION` |
| The setting is absent | `WORLD_INPUT_SETTING` |
| A writable bind, for each role | `WORLD_INPUT_MODE`, and the policy names it |
| The bundle without its pin; the pin without the bundle; each of the three files missing; one more name in the bundle, in `tables` and in the snapshot | `WORLD_INPUT_MEMBER`, each |
| A folder in place of a file; a symbolic link, also as `register_bundle` or `tables`; a file with a second name; a file exchanged between the look and the bind | `WORLD_INPUT_KIND`; `WORLD_INPUT_LINK`; `WORLD_INPUT_LINK`; `WORLD_INPUT_ALIAS` |
| The bundle or its pin inside the bound cache; the bundle or its pin inside the writable vault of the second step; the snapshot inside a writable folder of the later step; each also the other way round | `WORLD_INPUT_ALIAS`, each |
| Another pin than the reviewed one | `digest` |
| The manifest changed; one table changed | `register_bundle_pin`; `register_bundle_table`, no row read |
| One cell missing, one changed, one more | `frame_hash_mismatch`, no table opened |
| The activity map missing; changed; a second one | `WORLD_INPUT_MEMBER`; `digest`; `WORLD_INPUT_MEMBER` |
| The snapshot of another sealing in the later step | `digest` |
| A write to each file of the three roles and to the map, inside the real sandbox | `EROFS` |
| A refused start | no descriptor stays open |
| An invented name, number, path and sum as sentinels in every input | none of them in an argument, the environment, an answer, an error or a log |

These must pass: the complete invented bundle with its pin in the second step; the same run with the sealed snapshot in a later step; a run of the first step without any place under `/register`; and `build-release`, whose mounts do not change.

## Consequences

- The lead stages the bundle for the world build in a folder of its own, outside the public cache of that build. That is one more copy step for the lead (an addition to decision 0102 item 4), and the launcher refuses when it is forgotten.
- A new setting enters ARC-97 as a setting of the launcher only.
- The later step needs a writable folder of its own beside the sealed snapshot. The build has one vault folder today; the split belongs to the code of this record.

## Alternatives

- *A role of its own for the financial centre.* It would need a new form of the bundle, a second pin and a changed reader, and it would protect nothing more: the one pin covers both registers.
- *Leave the bundle in the bound public cache.* No new place would be needed. But the first step and `build-release` bind that cache too, so both would hold the companies without a role.
- *A file of the map cells as a fourth role.* The run already holds the set in its own grid table. A second copy could differ from the first and would need a check that they agree.

## Not checked

- No sandbox was started for this record. The two facts about the cache and the vault are read from the code of the launcher.
- Whether the reviewed activity map will have the form that the reader takes today. The map is not written.

## Sources

- [Decision 0102](0102-register-projection-run-in-rule-44.md) items 1, 4 and 6; [decision 0147](0147-register-handoff-run-in-rule-44.md) items 1, 4 and 6; [decision 0240](0240-the-companies-of-the-invented-world.md) items 1 and 7; [decision 0241](0241-what-the-world-build-may-read-of-the-owners-calibration-set.md) items 7 and 8.
- `scripts/sandbox_launch.py` and `scripts/sandbox_profiles.py`; `custodian/src/eii_custodian/publicdata/registers/bundle.py` and its `README.md`; `custodian/src/eii_custodian/worldgen/register/reader.py` and `snapshot.py`; [OPEN_ITEMS.md](../../OPEN_ITEMS.md), OI-185.
