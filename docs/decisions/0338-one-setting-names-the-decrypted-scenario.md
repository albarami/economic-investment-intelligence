# Decision 0338: One setting names the decrypted scenario of a world build

| | |
|---|---|
| Status | Proposed, 2027-01-01. The observer of the build set the terms of item 2 and the main advisor agreed that the code is built on invented scenarios. It takes effect when it is accepted and on the base branch, after a read by a maker other than its writer |
| Date | 2027-01-01 |
| Owner | Lead 3 |
| Scope | How `./eii build-world` learns where the decrypted scenario lies; S4-T01, S4-T05 |
| Amends | ARC-97 in document 02, by one setting of the world build's launcher |
| Does not amend | SYN-39 to SYN-44: who writes a scenario, who holds the key, the commitment and the refusal of another file; decision 0241; decision 0323; any privacy rule, gate, minimum or tolerance |
| Purpose | Give the accepted in-memory path of SYN-41 one way into the command |
| Read first | SYN-39 to SYN-41 of document 05; ARC-97; OI-31; OI-615 |

## Context

- SYN-41 says that the owner decrypts the scenario to a temporary in-memory path for the build. No rule says how the command learns that path.
- The command compares the file with its commitment, hands both steps one verified copy in memory and removes that copy. Until now a caller had to hand the path over, and the command itself had no way to get it.

## Decision

1. **One setting.** `EII_SCENARIO_FILE` names the decrypted file. It is a setting of the launcher of the world build only. The product never reads it.
2. **Its terms.**
   - It is set only in the shell of the person who starts the build. It stands in no settings file, and never in a packet, a log or the repository.
   - It is looked up last, once, when no start condition is missing and the commitment is the one of the frozen commit.
   - It is an absolute path with no step upwards. The file lies in the memory of the machine, outside the repository, under one name and behind no link. The kernel says of the opened file that its file system is one in memory; the same is asked of the file of the verified copy. Without that answer no byte is read or written.
   - The file is checked against its committed SHA-256 before use. Both sandboxed steps get a read-only bind of the verified copy, never of the named file, and no step gets the setting.
   - No output repeats the name, the path or any content. A refusal says only which condition failed.
3. **The closed words.** `scenario_not_named`, `scenario_name_form`, `scenario_inside_repository`, `scenario_not_in_memory`, `scenario_unreadable`, and then the words of the commitment check.
4. **It opens no build.** The command goes on naming `scenario_custody_undecided`. That condition goes only when OI-31 holds evidence of an independent writer and of the owner's custody of the key, and when both points of OI-615 are closed.

## Tests required

- Each refusal of item 3, with no call of a step and no part of the setting in the message.
- A missing start condition and a changed commitment stop before the setting is looked up, and a whole build takes its value once.
- A scenario on a disk is refused unread, also when the place of the copy is on the same disk; a copy on a disk is refused unwritten.
- No step receives the setting.
- The command still names the custody condition when nothing else is missing.

All of them use invented scenarios.

## Consequences

- The way in is ready before the first real scenario, and it is read by another maker without one.
- A person who decrypts to a disk by mistake gets a refusal. That file is still on the disk, and the person removes it.

## Alternatives

- *An argument of the command.* It would stand in the list of running programs and in the shell's history.
- *A fixed place in memory.* Another program could put a file there first, and two builds would share it.

## Not checked

- No real scenario, key or commitment was used. `evals/sealed/commitments.json` is not in the repository yet.
- Swap is not looked at: a file in memory can be written to a swap area by the system.

## Sources

- [Document 05](../05_SYNTHETIC_WORLD_AND_SIMULATION.md), SYN-39 to SYN-44; [document 02](../02_ARCHITECTURE.md), ARC-97; [decision 0241](0241-what-the-world-build-may-read-of-the-owners-calibration-set.md) item 1; [OPEN_ITEMS.md](../../OPEN_ITEMS.md), OI-31 and OI-615.
- `scripts/operations/world.py` and `scripts/tests/test_build_world.py`.
